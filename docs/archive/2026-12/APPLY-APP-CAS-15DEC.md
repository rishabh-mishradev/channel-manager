# App-side Supabase CAS — applied (15 Dec 2026, VM copy)

Pehle: `APPLY-DEFECT6-CAS-15DEC.md` (nightly CAS; bachi kami thi app
ka blind upsert). Laptop repo chhua nahi; koi asal
Supabase/network/post/deploy/push/secrets nahi; batch-6 pipeline
files chhui nahi. Posting taale band: 17 Dec 2026 se pehle kuch
nahi, tab bhi sirf Rishabh ke final OK par.

## Bina schema migration ke sachcha CAS — haan, saboot ke saath
- `schema.sql`: `app_state(id text PK, data jsonb, updated_at
  timestamptz not null)`, authenticated ko select/insert/update/
  delete grant, RLS own-row update policy (`id = auth.uid()::text`).
  Isliye app apni user-id row par nightly wala hi atomic CAS kar
  sakta hai: PATCH `app_state?id=eq.<row>&updated_at=eq.<padha-token>`
  ek hi `UPDATE ... WHERE` hai. Version column/RPC lazmi nahi.
- Blind `resolution=merge-duplicates` POST hat gaya. Row na ho toh
  insert-if-absent (`ignore-duplicates` + representation); race
  insert kuchla nahi jata. Row khaali `{}` ho tab bhi token ke saath
  PATCH. Token bina row mile toh likhai fail-closed.
- Naya token padhe token se sakht aage (millisecond par bhi), taaki
  ek hi pal ki do likhaiyon ka token takraye nahi. Nightly ka
  microsecond token isse alag rehta hai.

## Conflict par fresh fold/rebase
- Zero-row PATCH/POST = doosra writer (nightly/dusra device).
  Pinned row dobara padho → three-way rebase → retry, zyada se
  zyada 3 retry, phir takraav toast aur likhai ruki. Andha
  overwrite kabhi nahi; pinned row gayab ho toh chup-chaap dobara
  nahi banti; malformed jawab fail-closed.
- Base = pichhle sync ka cloud snapshot (`mgmtSyncBase`, logout par
  saaf). Dono taraf badlaav ho aur base ho toh cloud adopt karke
  local kaam dabta nahi — dono jod kar push hota hai. Base na ho
  (pehla CAS sync) toh purana latest-wins + backup, phir base ban
  jata hai.
- Rebase niyam (nightly `_rebase_state` ka app-side roop):
  `postingFinalOk` owner wala hamesha — is device par toggle badla
  ho toh local, warna cloud wala; id-list item+field merge,
  nightly field (`generation_*`, media/video/audio/thumbnail URL,
  `posted_url`) takkar par cloud, owner field takkar par is device;
  `usage` delta merge; `nightly*` key takkar par cloud;
  delete-vs-edit par edit bache; `generationQueue` teeno taraf se
  `generation_jobs` mein fold. Takkar par note + purani local copy
  `mgmtSyncBackup` mein — chup-chaap kuch nahi udta.
- Cloud ke anjaan key (nightly ke naye key) push mein bachte hain;
  pehle `migrate()` whitelist se udte the.
- Jaanch mein mili kami sudhaari: `migrate()` `postingFinalOk` gira
  deta tha (reload/adopt par owner Final OK ud jata). Ab sirf sakht
  `true` bachta hai, truthy `1` nahi.
- Sync ke beech user edit kare toh woh dabta nahi; baseline aise
  rehta hai ki agla sync use push kare.

## Files badli (VM copy)
- `app.js` + `deploy/app.js` (dono ek jaise): `casRebase` parivaar,
  CAS loop, base snapshot, `migrate` postingFinalOk, SYNC_WARN
  sachcha shabdon mein.
- Naya `tests/app-cas.test.js` (10 test, fake PostgREST asal CAS
  vyavhaar ke saath).
- Fixture sudhaar (sakhti ghataayi nahi, asal PostgREST jawab):
  `tests/auth-refresh.test.js` insert representation,
  `tests/tab-qa-frontend.test.js` row `updated_at` + representation
  + khaali-row migration ab CAS PATCH jaanchta hai.

## Tests (offline, sab asal run)
- Naya app-CAS **10/10 PASS**: token filter, race rebase (owner
  title + nightly status/media/analytics + Final OK), persistent
  takraav 1+3 + cloud surakshit, insert-if-absent + race insert,
  dono-badlaav rebase, Final OK dono disha, anjaan key, malformed
  fail-closed, row gayab, rebase unit (usage/delete-vs-edit/queue).
- JS regression sab PASS: auth-refresh 6/6, chotu 24/24,
  generate-lifecycle 6/6, mercury-bughunt 18/18, quality100
  110/110, tab-qa-frontend 28/28.
- Python regression: milan 15/15, tab-qa-backend 47/47, nightly
  CAS 23/23, deploy guard PASS.

## Bachi kami (sach)
- Token timestamp hai, version counter nahi: koi writer jaan-boojh
  kar purana token wapas likh de toh CAS nahi pakdega. Poora ilaaj
  version column + trigger/RPC hai — schema migration Rishabh ka
  SQL-editor kadam hai, abhi lazmi nahi, zabardasti nahi lagaya.
- Base snapshot localStorage mein ek aur copy hai; storage bhara ho
  toh purana base rehta hai (merge phir bhi sahi, takkar zyada).
- Asal Supabase par live jaanch nahi hui (offline fake PostgREST hi
  saboot hai); laptop copy/commit/push/CI aur app deploy baaki hai
  — ye "done" nahi hai. Rishabh ka kadam abhi koi nahi; push ke
  samay use bolna hai.

## Laptop copy list (is lane se)
`app.js`, `deploy/app.js`, `tests/app-cas.test.js`,
`tests/auth-refresh.test.js`, `tests/tab-qa-frontend.test.js`
(+ batch 1–6/CAS files agar copy nahi hui). Phir laptop tests,
Rishabh ke naam commit, Rishabh khud push, exact-SHA CI.
