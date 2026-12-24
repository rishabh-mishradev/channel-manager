# Apply Batch 11 — Phase 6 splice (15 Dec 2026)

VM copy (`~/workspace/management_app`) mein plan order se splice hua.
Laptop repo chhua NAHI, koi live provider/network/post/deploy/push/
secrets/migration NAHI. Posting taale band: 17 Dec 2026 IST se pehle
nahi, sirf Rishabh final OK par. Saare naye flag default OFF, exact
lowercase `"true"` par hi on. Jhootha done nahi — bacha saaf neeche.

## Kya splice hua (plan Step 1–6)

- **1 Module (naye file):** `pipeline/weekly_queue.py` (bulk3 corrected),
  `pipeline/provider_quota.py` + `pipeline/worker_router.py` (bulk1
  corrected), `pipeline/worker_lease.py` + `pipeline/nightly_report.py`
  (bulk2 corrected). Bare import, network import koi nahi.
  - Draft chook sudhaari: worker_router asal shape nahi samajhta tha
    (`job_id`/`status` maangta tha, asal `id`/`generation_status` hai) —
    flag ON par sab job ruk jaate; ab dono shape chalte hain. Lease
    fail par bhi select ho raha tha — ab fail-closed conflict.
    Env non-dict / state malformed par crash ki jagah disabled/error.
  - nightly_report `generation_status` bhi padhta hai (pehle sirf
    `status`, asal job ginati mein aata hi nahi).
- **2 generation_jobs:** `WAITING_FOR_LYRICS` ALLOWED mein batch10 se
  pehle se tha (duplicate nahi joda). Explicit skip guard joda:
  `generation_status`/`status`/`song_wait_status` ==
  `WAITING_FOR_LYRICS` ho toh summary row + continue, runner zero call
  (find_queued_jobs pehle hi rokta hai, ye dusri deewaar hai).
- **3 supabase_sync lifecycle:** batch10 se pehle se tha
  (`lifecycle_of` WAITING_FOR_LYRICS passthrough, `resume_waiting`
  auto-resume nahi karta) — jaanch kar chhoda, duplicate nahi.
- **4 app.js + deploy/app.js (identical):** WaitingForLyrics label
  batch10 se tha. `queueGeneration` active list mein
  WaitingForLyrics + WaitingForVocalReview + WaitingForLyricAlignment
  jode (duplicate song job band). `resumeWaitingJob` badlav NAHI —
  WaitingForLyrics resume nahi hota, test se pakka.
- **5 nightly_run anchor:** bare `import weekly_queue`; merge_pack ke
  baad aur pehle `client.upsert` se PEHLE
  `summary["weekly_queue_applied"] = apply_weekly_plan(state, env)`.
  Flag OFF par 0 aur state untouched; seeded posts usi upsert mein
  persist hote hain (test se pakka), song_master WAITING skip guard se
  rukta hai, ensure_song_reel_job baad mein aata hai.
- **6 Wiring flags OFF:**
  - `WORKER_ROUTER_ENABLED=true` par hi run_queued_jobs router se
    quota/lease selection karta hai (quota
    `channel_manifest.nightly_quota(env)` se), na chune job summary
    mein queued wajah ke saath, lease job ke baad release. Router
    fail ho toh fail-closed (koi job nahi chalta). OFF par zero
    behaviour change.
  - `NIGHTLY_REPORT_ENABLED=true` par hi nightly summary mein
    scrubbed `phase6_report` text judta hai. OFF par kuch nahi.
  - `provider_quota` module joda par caller wiring NAHI ki — wajah
    neeche sach mein hai.

## Tests (sab offline, network-zero)

- Naya `pipeline/tests/test_phase6_apply_batch_15dec.py`: **8/8 PASS**
  (flag exact True/TRUE/1/space/absent off, empty plan exactly 20
  snap 3+4+1/editing 6/ramtech 6 + derivatives top-level + dusri
  apply 0 idempotent, WAITING skip runner zero, lifecycle/resume,
  router OFF disabled + ON real-shape select/lease/WAITING skip +
  dusre owner ki live lease par select nahi, lease/report/quota
  strict-True, nightly flag OFF 0 + report absent / ON 20 seed pehle
  upsert mein + song runner tak nahi, app label/active/identical/
  resume guard).
- Poora Python suite **60/60 file PASS** (batch1–10 sahit, posting
  18/18 suite ke andar).
- JS suite **7/7 file PASS**, `node --check app.js` ok,
  `cmp app.js deploy/app.js` identical.
- Duplicate top-level def koi nahi (7 file jaanchi).

## Bacha kya, kyun (sach)

- **Schema SQL live nahi** — Rishabh ka SQL-editor kadam. Order:
  code flag OFF → migration verify (`WAITING_FOR_LYRICS` constraint,
  `docs/PHASE5-SQL-DRAFT-15DEC.sql` mein pehle se hai, schema.sql mein
  bhi) → tabhi `WEEKLY_QUEUE_ENABLED=true`. Flag pehle on ho toh
  WAITING job ledger upsert constraint par fail karega.
- **provider_quota caller wiring nahi** — uska song route order
  kaggle-first hai, execution HF-first hai aur provider order ka
  faisla Rishabh ka baaki hai (batch10 note). Bina haan ke order
  badalna mana hai, isliye module rakha, wiring roki. Faisla aate hi
  flag ke andar jud jayega.
- Weekly seeded post mein script/title nahi hota — flag ON par woh
  queued job novelty/creative gate par ruk sakta hai; asal content
  bharna (research/ideation se script) Phase 8 / agla kaam hai,
  is batch mein nakli script nahi bhara.
- Router quota aur purani nightly seema (total/per-channel/song_cap)
  dono lagti hain — router ON par sakht wali seema chalegi.
- **Laptop copy + laptop tests + commit (Rishabh naam) + Rishabh ka
  push + exact-SHA CI** baaki. Push ka ishara Muse dega, pehle nahi.
- Phase 6 accepted NAHI jab tak laptop CI + flag ON asal nightly
  saboot na mile. Rollback: flag OFF sabse pehle, phir anchor/guard/
  label/module revert; seeded job state mein rahenge, cleanup
  owner-approved alag kadam.

## Rishabh kadam (abhi push NAHI)

1. Abhi kuch nahi — pehle laptop copy/tests/commit tayyar hoga,
   phir Muse saaf bolega "Bhai, ab git push karo".
2. Schema migration uske baad alag se SQL editor mein (batch10 wala
   order), verify ke baad hi `WEEKLY_QUEUE_ENABLED=true`.
3. Provider order faisla: kaggle-first ya HF-first — provider_quota
   wiring usi par atki hai.

## Laptop copy list

Code (naye):
- `pipeline/weekly_queue.py`
- `pipeline/provider_quota.py`
- `pipeline/worker_router.py`
- `pipeline/worker_lease.py`
- `pipeline/nightly_report.py`

Code (badle):
- `pipeline/generation_jobs.py`
- `pipeline/nightly_run.py`
- `app.js`
- `deploy/app.js`

Tests:
- `pipeline/tests/test_phase6_apply_batch_15dec.py` (naya)

Docs:
- `docs/APPLY-BATCH11-PHASE6-15DEC.md`

(Batch1–10 ki copy list unke report mein hai; agar woh copy nahi hui
toh pehle woh, phir ye.)
