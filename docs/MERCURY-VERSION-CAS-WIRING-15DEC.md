# Mercury — version-column CAS wiring design (15 Dec 2026)

Draft only. Asal pipeline apply nahi kiya, SQL migration live nahi chalaya.
Koi deploy/post/push/network/secrets nahi. Posting taale band,
`POSTING_ENABLED=false` barkarar.

## Asal sthiti (code se verify)

- `public.app_state(id text pk, data jsonb, updated_at timestamptz)`,
  RLS own-row, legacy `id='rishabh'` authenticated ke liye read-only,
  service_role nightly ke liye RLS bypass.
- App `app.js::syncOnce` aur nightly `pipeline/supabase_sync.py::SupabaseState`
  dono ab `updated_at=eq.<padha token>` atomic PATCH CAS + zero-row par
  pinned refetch + three-way rebase + max 3 retry karte hain. Row gayab
  ho toh app `conflict=true`, nightly `SupabaseConflictError` — dobara
  insert kabhi nahi. (supabase_sync docstring ka "app blind upsert"
  wala hissa purana hai, app-side CAS lag chuka hai.)
- Kami: token client ghadi hai. Ghadi aage wale device ka token
  bhavishya mein jaakar `prev+1` chain se wahi rehta hai. Clobber nahi
  hota, par token asal samay par wapas nahi aata.

## Migration SQL (Rishabh ka SQL-editor kadam, abhi nahi chalana)

Pehle backup (SQL editor mein hi, pg_dump ka raasta nahi hai):

```sql
create table if not exists public.app_state_backup_20261215
  as select * from public.app_state;
alter table public.app_state_backup_20261215 enable row level security;
revoke all on public.app_state_backup_20261215 from anon, authenticated;
select (select count(*) from public.app_state) as live_rows,
       (select count(*) from public.app_state_backup_20261215) as backup_rows;
```

Backup par RLS enable + koi policy nahi = anon/authenticated ke liye
band; service_role/postgres se recovery. RLS disable kabhi nahi.

Phir migration (idempotent, dobara chalana safe):

```sql
begin;
alter table public.app_state add column if not exists version bigint;
update public.app_state set version = 1 where version is null;
alter table public.app_state alter column version set default 1;
alter table public.app_state alter column version set not null;
create or replace function public.app_state_bump()
returns trigger language plpgsql set search_path = pg_catalog as $$
begin
  new.version := old.version + 1;
  new.updated_at := now();
  return new;
end; $$;
drop trigger if exists app_state_bump_trg on public.app_state;
create trigger app_state_bump_trg before update on public.app_state
  for each row execute function public.app_state_bump();
notify pgrst, 'reload schema';
commit;
```

- INSERT par version default 1, insert trigger nahi chahiye.
- `alter table` ACCESS EXCLUSIVE lock leta hai — migration ke beech
  concurrent insert null version ke saath ghus nahi sakta, isliye
  backfill ke baad NOT NULL fail nahi hoga. Dobara chalane par backfill
  0 row match karta hai (trigger pehle se hai, par koi null nahi).
- `notify pgrst` transaction commit par schema cache reload karta hai.

Verification (SQL editor, data badle bina):

```sql
select column_name, data_type, is_nullable, column_default
  from information_schema.columns
 where table_schema='public' and table_name='app_state'
   and column_name='version';
select tgname from pg_trigger
 where not tgisinternal and tgrelid='public.app_state'::regclass;
select id, version, updated_at from public.app_state order by id;
-- trigger asal mein fire hota hai ya nahi (rollback, kuch save nahi):
begin;
insert into public.app_state (id, data) values ('__cas_verify__', '{}'::jsonb);
update public.app_state set data = data where id='__cas_verify__';
select version from public.app_state where id='__cas_verify__'; -- 2 aana chahiye
rollback;
```

## Rollout kram — SQL pehle, code baad mein, purana client chalta rahega

Migration ke baad purana app/nightly bina badlaav chalta hai: PATCH
filter `updated_at=eq.<token>` WHERE mein pehle match hota hai, trigger
uske baad `updated_at=now()` aur `version+1` karta hai, representation
mein server token wapas aata hai aur dono purane client wahi adopt
karte hain (app `pushedToken=wrote[0].updated_at||pushedToken`, nightly
`_fetched_updated_at=row.get("updated_at") or token`). Ghadi-aage wala
device bhi pehli safal likhai par server samay par aa jata hai.

Mixed old/new writer dono disha safe hain, kyunki trigger version aur
updated_at ek hi UPDATE mein badalta hai: jo pehle likhe, dusre ka
filter (token ya version) zero-row dega, woh refetch+rebase karega.
Probe mein prove hai (neeche).

## app.js wiring (apply batch ke liye design)

Anchor: `syncOnce`, `restFetch`, `base`, `rowId`, `userRow`,
`setBaseSnap`, `baseSnap`, `casRebase`, `casNextToken`. `deploy/app.js`
par wahi patch dohrana hai.

1. Alag probe request nahi. Pehla GET hi probe hai:
   `select=data,updated_at,version`; 400 aaye toh `select=data,updated_at`
   dobara aur `versionMode=false` (token CAS purana raasta). Faisla
   module-level variable mein cache, localStorage mein nahi — schema
   cache stale ho toh agle page-load par phir probe hoga. 400 ke alawa
   koi error fallback nahi, asal error raasta chalega (restFetch throw
   nahi karta, response deta hai — status jaanchna hai).
2. `versionMode` ho toh `userRow.version` sakht jaancho:
   `Number.isInteger(v) && v>=1`, warna likhai roko (token na milne
   wala hi fail-closed raasta). Garbage version par PATCH/POST bilkul nahi.
3. CAS loop filter: version mode mein
   `id=eq.<rowId>&version=eq.<padha version>`, warna purana
   `updated_at=eq.<token>`. Body mein `version` kabhi mat bhejo —
   trigger hi badhayega. Body `{data, updated_at: casNextToken(token)}`
   barkarar (trigger use server samay se badal dega).
4. Safal representation se `version` aur `updated_at` dono adopt karo.
   Version mode mein returned version `padha+1` na ho toh trigger
   missing hai: ye likhai ho chuki hai, par aage version CAS bekaar
   hoga (version kabhi badhega hi nahi, filter hamesha match karega =
   blind overwrite). Isliye turant `versionMode=false` karke token mode
   par giro aur console warn do; agla sync token CAS se surakshit rahega.
5. Insert-if-absent waisa hi, body mein version nahi (default 1),
   representation se version adopt + jaanch. Race-insert zero-row par
   purana refetch+rebase.
6. Conflict refetch select mein version shamil (mode ke hisaab se),
   fresh version jaanch kar agla retry usi par.
7. `setBaseSnap(rowId, token, data, version)` — snapshot
   `{rowId, token, version, data}`. Purana snapshot (version nahi) par
   rebase faisla token compare se, naya ho toh
   `baseSnap.version !== userRow.version` se. `mgmtSyncBaseline`
   (`data.updatedAt` compare) untouched.
8. Legacy row read mein version irrelevant hai, select mode ke hisaab
   se hi rakho taaki ek hi select string rahe.
9. Auth `token` (syncOnce upar) aur CAS loop ka `let token` alag block
   scope mein hain (loop wala `try` ke andar) — apply samay anchor
   dobara padh kar pakka karna, naam badalna ho toh sirf loop wala.

## supabase_sync.py wiring

Anchor: `SupabaseState.__init__`, `_get_rows(params)`, `_resolve_row`,
`_refetch_pinned`, `upsert`, `_fetched_updated_at`, `_row_exists`,
`_cas_now_iso`, `urllib.parse.quote`, `self._headers(extra)` method hai.

1. `__init__` mein `self._fetched_version = None`,
   `self._version_mode = None` (None=ajaanch, True/False=faisla).
2. `_resolve_row` pehle `select=id,data,updated_at,version` maange;
   `_get_rows` non-200 par RuntimeError deta hai — 400 aur jawab mein
   `version` column ka zikr ho toh ek baar legacy select se retry aur
   `_version_mode=False`. Baaki error asal raaste par. Env-row aur
   list-row dono raaston par yahi.
3. Version mode mein padha version sakht jaancho
   (`isinstance int, bool nahi, >=1`), warna SupabaseConflictError
   jaisa fail-closed, likhai nahi.
4. `upsert` PATCH filter version mode mein
   `id=eq.<qid>&version=eq.<self._fetched_version>`, warna purana token
   filter. Body `{id, data, updated_at: _cas_now_iso(...)}`, version
   body mein nahi. Representation se `_fetched_version` aur
   `_fetched_updated_at` adopt; returned version `padha+1` na ho toh
   trigger missing — `_version_mode=False` + note, aage token CAS.
5. `_refetch_pinned` ka 3-tuple `(data, updated_at, exists)` barkarar,
   version side-channel `self._fetched_version` mein — caller arity
   nahi tootegi. Select mode ke hisaab se.
6. Insert-if-absent waisa hi, representation se version adopt.
   Row gayab par SupabaseConflictError barkarar, dobara insert nahi.

## Failure mode

- Column hai, trigger nahi: upar wala returned-version jaanch pakadta
  hai, token mode par girna lazmi hai, warna CAS bekaar hai. Code
  deploy se pehle verification query mein version 2 aana pakka karo.
- Trigger hai, column nahi: sambhav nahi, function column maangta hai.
- Schema cache stale: pehla GET 400 dega, token mode chalega; agle
  page-load/nightly run par phir probe. Sync tootta nahi.
- Version null/garbage: fail-closed, koi likhai nahi.
- Insert race: dono version 1, ignore-duplicates se ek jeetega,
  dusra zero-row par refetch+rebase.
- Version overflow: bigint, asal mein kabhi nahi.
- Rollback kram: pehle code rollback ya dual-mode pakka karo, phir
  `drop trigger`, phir `drop function`, tab `drop column`. Column
  pehle giraya toh trigger function har UPDATE par fail karega.

## Offline probe (asal run, /tmp fake PostgREST + trigger semantics)

JS probe **7/7 PASS**: version mode +1, server updated_at adopt
(bhavishya wala client token feka gaya), column na ho toh token
fallback, column-ho-trigger-na-ho detection, purana writer trigger se
version badhata hai, naye writer ka stale version conflict, garbage
version fail-closed bina likhai.

Python probe **4/4 PASS**: version ok, token fallback, trigger-missing
detection, mixed old→new conflict.

Ye probe design logic ke hain, asal app.js/supabase_sync splice ke nahi —
apply batch mein asal code par fake opener/PostgREST test likhne honge
(`tests/app-cas.test.js` aur `pipeline/tests/test_supabase_cas_15dec.py`
badhakar).

## Mercury chook jo pakdi

- Round 1 (12,742 token): row-delete par POST insert (asal conflict/
  error hai), column-ho-trigger-na-ho ko safe kaha (CAS bekaar ho
  jata), pg_dump backup (Rishabh ke paas sirf SQL editor hai),
  probe fetch bina auth/base ke invent, Python signature invent
  (`_get_rows(url)`, `self._headers` property, `_VersionMissing`).
- Corrected round (3,534 token) bhi kamzor: `rowId=eq.` invent (asal
  `id=eq.`), JS mein `self._headers()`/`SupabaseSchemaError` invent,
  body mein `version=fetched+1` bhejna galat, verification insert mein
  `id` pk gayab, backup par RLS disable khatarnak. Upar ka design
  Muse splice hai, probe asal run hai.

## Apply-ready?

Design haan, code nahi. Kram: (1) Rishabh backup + migration +
verification SQL editor mein, version 2 wala saboot; (2) app.js +
deploy/app.js + supabase_sync.py dual-mode wiring ek apply batch mein;
(3) asal-code fake test; (4) ek nightly + ek app sync dekh kar token
mode fallback band hua ya nahi. Migration se pehle code deploy ho toh
bhi dual-mode token par chalega, isliye kram ulta bhi surakshit hai —
par trigger verification bina version mode par bharosa nahi.

Rishabh kadam: abhi koi nahi. Jab apply batch tayyar ho, tab backup +
migration + verification ek saath SQL editor mein chalana hai, usse
pehle nahi.

Agla gap: dual-mode wiring apply batch, ya agla untouched gap.
