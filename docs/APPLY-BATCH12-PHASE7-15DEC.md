# Apply Batch 12 — Phase 7 splice (15 Dec 2026)

VM copy (`~/workspace/management_app`) mein bulk1+2 splice hua.
Laptop repo chhua NAHI, koi asal post/upload/schedule/deploy/push/
network/secrets NAHI. Posting taale band: 17 Dec 2026 IST se pehle
nahi, sirf Rishabh final OK par. `publish_decision` ka `dry_run`
hamesha True hai. Jhootha done nahi — bacha saaf neeche.

## Kya splice hua (bulk2 apply order)

- **1 `pipeline/approval_core.py` (naya):** exact-file sha256,
  approval fingerprint, per-destination approval, IST schedule
  (17 Dec floor + due), sab-taale `publish_decision` (rights red,
  kill switch, `POSTING_ENABLED=true`, `postingFinalOk` strict
  True, posting_gate, schedule, per-destination record, duplicate
  ledger), duplicate guard, outcome_unknown reconciliation,
  comment/DM approval gate.
  - Draft chook sudhaari: fingerprint gayab field par app-wala
    `""` rakhta tha, backend `approval_valid` canonical JSON
    (`null`) rakhta hai — dono hash alag padte, per-destination
    record hamesha stale lagta. Ab cm twin hai (app post
    `_cleanPost` se saare field string aate hain, isliye app
    fingerprint se bhi milta hai, test se pakka).
  - `publishLedger` dict store NAHI bana — `publish_ledger_view()`
    asal `postingLedger` LIST se dict view banata hai
    (key `channel:platform:fingerprint`); post na mile toh entry
    view mein nahi, jhoothi key nahi. `failed` retryable
    (attempts seema), `blocked` attempt nahi hua isliye allowed.
  - env `Mapping` (os.environ) chalta hai, sirf dict nahi.
    `posting.posting_gate(today, state, env=None)` — env pass
    hota hai warna decision aur gate alag env padhte; today date
    object jata hai (string par gate aaj ki tareekh par girta tha).
- **2 Ledger merge backend (`supabase_sync.py`):**
  `merge_posting_ledger` rank posted > outcome_unknown >
  attempting > failed > blocked; `_rebase_state` mein
  postingLedger/publishLedger key loop se bahar, ant mein
  union-merge, legacy publishLedger key ginati note mein (entry
  nahi banti), `postingFinalOk` fresh niyam barkarar.
- **3 Caller wiring (`generation_jobs.py`, `nightly_run.py`):**
  `posting_plans(..., persist=None)`; allowed raaste par har
  platform poster se pehle `publish_decision` gate — band toh
  poster zero, wajah entry mein. Attempting ledger append ke
  baad `persist(state)`; persist fail toh poster zero aur
  attempting entry barkarar (outcome loop use failed nahi
  karta, duplicate rok zinda). Outcome ke baad phir persist,
  fail par `persist_error` saaf. Nightly ek line:
  `persist=client.upsert`. Dry-run pehle jaisa: payload,
  network zero, ledger attempting nahi.
  - Sakht niyam: dono taale (`POSTING_ENABLED=true` AUR
    `postingFinalOk` strict True) + schedule 17 Dec ya baad +
    per-destination record — purana APPROVED post bina record
    ke band rahega, dobara per-destination approve karna hoga.
- **4 App (`app.js` + `deploy/app.js`, identical):**
  `cleanApprovalRecords` + `_cleanPost.approval_records`,
  seed/migrate `postingLedger`; player video+audio dono ek
  saath, har player `onerror` wajah, SHA dikhta hai, song
  package player par bhi onerror; per-destination
  Approve/Roko row (approved/rejected/stale/baaki haal),
  `approveDestination`/`rejectDestination`,
  `refreshApprovalStatus` (sab approve tabhi APPROVED, ek
  reject sirf wahi band, post READY); `markApproved` saare
  destination ke record likhta hai; `casRebase` mein
  `mergePostingLedger` union-merge + legacy note,
  `publishLedger` result mein kabhi nahi.
  - Destination tay na ho toh Approval mein saaf warning,
    bina destination approval nahi.

## Tests (sab offline, network-zero)

- Naya `pipeline/tests/test_phase7_apply_batch12_15dec.py`:
  **20/20 PASS** (fingerprint cm twin, status se hash nahi
  badalta, all-ok allowed+dry_run True, per-destination
  isolation, purana APPROVED bina record band, stale band,
  16 Dec/finalOk=1/POSTING_ENABLED/kill-switch band,
  duplicate outcome_unknown/attempting/posted band, ledger
  merge + rebase finalOk fresh + legacy note, wiring youtube
  chala instagram gate band poster zero, persist fail poster
  zero + attempting barkarar, dry-run barkarar, app identical
  + shape/player).
- Poora Python suite **61/61 file PASS** (batch1–11 sahit;
  pehla run runtime restart par 54 file ke baad atka, bache
  7 file alag chalaye sab PASS).
- JS suite **7/7 file PASS**, `node --check app.js` ok,
  `cmp app.js deploy/app.js` identical.
- Duplicate top-level def koi nahi (5 file jaanchi).
- Fixture sudhaare (naya contract): `test_posting.py` +
  `test_backend_def.py` allowed-path post mein schedule
  2026-12-17, per-destination record, `postingFinalOk: True`.

## Bacha kya, kyun (sach)

- **Browser mein asal MP4/MP3 chalna NOT VERIFIED** — player
  code + JS test hai, asal Approval tab jaanch laptop/live
  par hogi. Asal upload/reconciliation bhi NOT VERIFIED,
  17 Dec 2026 IST + Rishabh final OK se pehle hoga bhi nahi.
- Purane APPROVED post ko per-destination dobara approve
  karna padega — purani ek fingerprint se jhoothi
  per-destination approval nahi bani. Apply/live par Rishabh
  ko batana hoga.
- Comment/DM approval UI baaki (gate module mein hai, app
  wiring nahi). Schedule bahut purana (due beet gaya)
  allowed hai — kitni der baad stale, owner faisla baaki.
- **Laptop copy + laptop tests + commit (Rishabh naam) +
  Rishabh ka push + exact-SHA CI** baaki. Push ka ishara
  Muse dega, pehle nahi.
- Phase 7 accepted NAHI jab tak laptop CI + browser
  Approval saboot na mile. Rollback: wiring pehle revert,
  phir app patch, ledger data barkarar (approval_records
  naya field purane code mein migrate par udega — rollback
  se pehle backup).

## Rishabh kadam (abhi push NAHI)

1. Abhi kuch nahi — pehle laptop copy/tests/commit tayyar
   hoga, phir Muse saaf bolega "Bhai, ab git push karo".
2. Live jaanch par purane APPROVED post dobara
   per-destination approve karne honge.
3. Schedule stale seema ka faisla (due ke kitne din baad
   post purana maanein) — baad mein, abhi rok nahi hai.

## Laptop copy list

Code (naya):
- `pipeline/approval_core.py`

Code (badle):
- `pipeline/generation_jobs.py`
- `pipeline/nightly_run.py`
- `pipeline/supabase_sync.py`
- `pipeline/posting.py`
- `app.js`
- `deploy/app.js`

Tests:
- `pipeline/tests/test_phase7_apply_batch12_15dec.py` (naya)
- `pipeline/tests/test_posting.py` (fixture)
- `pipeline/tests/test_backend_def.py` (fixture)

Docs:
- `docs/APPLY-BATCH12-PHASE7-15DEC.md`

(Batch1–11 ki copy list unke report mein hai; agar woh copy
nahi hui toh pehle woh, phir ye.)
