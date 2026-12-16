# Mercury — app.js S1/S2 speculative point asal jaanch (15 Dec 2026)

Draft only. Asal pipeline apply nahi kiya (Phase 4 apply batch chal raha hai).
Koi deploy/post/push/network/secrets nahi. Posting taale band.

## S1 — Backend posting gate: VERIFIED band hai

Review ka daava purana tha (16 Dec). Asal code:
- `pipeline/channel_manifest.py::posting_allowed` — owner OK sirf
  `state.postingFinalOk is True` (strict bool) ya env `POSTING_ENABLED`
  string `'true'`; hard floor `MANIFEST["posting"]["not_before"] =
  "2026-12-17"`; env `POSTING_NOT_BEFORE` sirf `max()` se aage badh sakta
  hai, floor gira nahi sakta; malformed env/state/date fail-closed.
- `pipeline/posting.py::posting_gate` yahi bulata hai; default band.
- `checklist-ops.yml` mein `POSTING_NOT_BEFORE=2026-12-16` inconsistency
  hai, par manifest max-floor ki wajah se taala 17 Dec se pehle band hi
  rehta hai (probe mein prove). Date unify draft alag lane mein hai.

Probe (splice-sudhaara test, /tmp mein asal code par chalaya): **9/9 PASS**
— manifest floor 17, 16 Dec final-OK par bhi band, checklist env 16 floor
nahi girata, env aage ki date band rakhti hai, bool `POSTING_ENABLED=True`
band, malformed env/state fail-closed, 17 Dec + final OK khula,
`posting_gate()` default band.

Apply-ready test file (repo style, `pipeline/tests/test_posting_gate_s1_15dec.py`):

```python
import datetime, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import channel_manifest as cm, posting
PASS = FAIL = 0
def check(n, c):
    global PASS, FAIL
    print(("  ok " if c else "  FAIL ") + n); PASS += bool(c); FAIL += not c
D16 = datetime.date(2026, 12, 16); D17 = datetime.date(2026, 12, 17)
check("manifest floor 17", cm.MANIFEST["posting"]["not_before"] == "2026-12-17")
check("16dec finalOK band", not cm.posting_allowed(today=D16, env={}, state={"postingFinalOk": True})[0])
check("checklist env 16 floor nahi girata", not cm.posting_allowed(today=D16, env={"POSTING_NOT_BEFORE": "2026-12-16"}, state={"postingFinalOk": True})[0])
check("env aage date band", not cm.posting_allowed(today=D17, env={"POSTING_NOT_BEFORE": "2026-12-25"}, state={"postingFinalOk": True})[0])
check("bool POSTING_ENABLED band", not cm.posting_allowed(today=D17, env={"POSTING_ENABLED": True}, state={})[0])
check("malformed env fail-closed", not cm.posting_allowed(today=D17, env={"POSTING_NOT_BEFORE": "garbage"}, state={"postingFinalOk": True})[0])
check("malformed state fail-closed", not cm.posting_allowed(today=D17, env={}, state="x")[0])
check("17dec finalOK khula", cm.posting_allowed(today=D17, env={}, state={"postingFinalOk": True})[0])
for k in list(os.environ):
    if k.startswith("POSTING_"): del os.environ[k]
check("posting_gate default band", not posting.posting_gate()[0])
print(PASS, "/", PASS + FAIL); sys.exit(1 if FAIL else 0)
```

## S2 — Clock-skew CAS token: risk asal hai, par clobber nahi hota

Asal `app.js::casNextToken(prev)` = `max(Date.now(), Date.parse(prev)+1)`.
CAS equality (`updated_at=eq.<padha token>`) + three-way rebase hai;
ordering timestamp se nahi hoti, isliye stale device naya kaam kuchal
nahi sakta — conflict par rebase hota hai.

Asal risk sirf itna hai: ek device ki ghadi 5 din aage ho toh token
bhavishya mein chala jata hai aur baaki device `prev+1` karke usi
bhavishya ko aage badhate rehte hain (probe mein prove: future prev →
next = prev+1). Token kabhi asal samay par wapas nahi aata.

Probe (app.js se asal function extract karke): **4/4 PASS** — past prev
monotonic, future prev prev+1, garbage/empty prev valid ISO.

### Guard patch draft (monotonic, contract same)

Clamp-to-now galat hai: token prev se peeche jayega, strict ordering
tootegi, nightly microsecond token aur base-token equality bigdegi.
Sahi guard: token hamesha prev+1 se aage, skew sirf owner ko dikhao.

```js
function casNextToken(prev){ const p=Date.parse(prev||"");
 const now=Date.now();
 if(!Number.isNaN(p) && p-now>5*60*1000)
  console.warn("[cas] clock-skew: token "+Math.round((p-now)/60000)+" min aage hai — device ghadi jaancho");
 const ms=Math.max(now,Number.isNaN(p)?0:p+1);
 return new Date(ms).toISOString(); }
```

`deploy/app.js` par wahi patch apply samay dohrana hai.

### Asal ilaaj — server version column (migration draft, NOT EXECUTED)

`public.app_state(id text pk, data jsonb, updated_at timestamptz)` asal
schema hai. Rishabh ke SQL-editor kadam ke liye draft, khud mat chalao:

```sql
alter table public.app_state
  add column if not exists version bigint not null default 1;
create or replace function public.app_state_bump() returns trigger as $$
begin
  new.version := old.version + 1;
  new.updated_at := now();
  return new;
end; $$ language plpgsql;
drop trigger if exists app_state_bump_trg on public.app_state;
create trigger app_state_bump_trg before update on public.app_state
  for each row execute function public.app_state_bump();
```

Iske baad CAS `version=eq.<padha version>` par hoga aur client ghadi
token ko bhavishya mein le hi nahi ja payegi. Code wiring alag apply
batch hai; migration pehle, phir code, warna purana client tootega.

## Mercury chook jo pakdi

- Round 1 (12,345 token length-khaali; round 2, 5,652 token):
  `MANIFEST_POSTING_FLOOR` invent, `pipeline.*` import galat, Java/line
  daave invent, casNextToken clamp-to-now monotonicity todta tha.
- Corrected round (2,623 token): `pipeline.tests.helpers` invent,
  bool `POSTING_ENABLED=True` ko allow kaha (asal band hai),
  `cm.posting.posting_gate()=="band"` invent, SQL mein `tokens` table
  invent (asal `public.app_state`).
- Upar ke test/guard/SQL Muse splice-sudhaar hain, probe asal run hai.

## Apply-ready?

Haan draft ke roop mein: S1 test file + S2 guard patch. Shartein: Phase 4
batch ke baad asal file dobara padh kar splice, `deploy/app.js` dohrao,
JS+python suite chalao. SQL migration Rishabh ka kadam hai, abhi nahi.

Agla gap: version-column CAS wiring design, ya agla untouched gap.
