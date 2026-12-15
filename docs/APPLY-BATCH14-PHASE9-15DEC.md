# Apply Batch 14 — Phase 9 shadow harness splice (15 Dec 2026)

VM copy (`~/workspace/management_app`) mein splice hua. Laptop repo
chhua NAHI, koi asal post/upload/schedule/deploy/push/network/secrets
NAHI. Posting taale band. **Asal 7-din shadow run NAHI chala** —
ye sirf harness hai, saboot nahi. Jhootha done nahi.

## Kya splice hua

- **1 `pipeline/shadow_run.py` (naya, Mercury draft se sudhaar kar):**
  `run_shadow(7, day_runner, history, env, state, start_date)` —
  manifest `weekly_counts` se kul 20 short + 1 long ginati,
  script/visual/audio canonical repeat rok, photo/media sha repeat
  rok, history last-60 takraav FAIL (history ke andar ka purana
  duplicate FAIL nahi), posted/uploaded status turant FAIL,
  failed/blocked par verdict zyada se zyada PARTIAL, quota dict jod
  (negative/bool FAIL), har din asal `posting_allowed` se lock
  jaanch (khula mile toh warning, shadow phir bhi
  posting_attempts=0), malformed/unhashable bina crash FAIL,
  `shadow_report_text` Hinglish report.
  `publishing_permission` hamesha False.
- **Draft sudhaar (asal code se milakar):** history mein raw script
  store nahi hota (privacy), sirf `*_sig`/`_fp` — draft ka raw-only
  milan history repeat kabhi pakad hi nahi pata. Ab naya item raw
  text se wahi legacy sig + fp bana kar history se milta hai
  (sig-only history repeat test PASS). Canonical novelty wala
  Hindi-safe `canonicalize_text` use hua, draft ka lower/split nahi.
- **2 Caller wiring helpers (usi module mein):**
  `shadow_enabled(env)` — flag sirf exact `SHADOW_RUN_ENABLED=1`,
  default OFF. `map_job(job)` — generation_jobs summary row ko
  shadow item shape mein (kind song_long_yt→long_song, status
  done→ready/waiting*/blocked/QA_FAILED/failed, uploaded barkarar
  taaki harness FAIL kare, snap_plan lines, song_outputs long sha).
  `history_from_state(state)` — noveltyLedger se per-channel
  last-60, sirf sig/fp, raw nahi. `shadow_status(env, jobs)` —
  nightly metadata, verdict hamesha NOT_EXECUTED.
- **3 Nightly wiring flag OFF (`nightly_run.py`):** summary mein
  `shadow_run` metadata judta hai — default OFF par
  enabled:false + NOT_EXECUTED; flag ON par bhi asal run nahi,
  sirf aaj ke mapped item ginati. State mein kuch nahi likha,
  day_runner nightly se kabhi khud nahi chalega.

## Tests (sab offline, network-zero)

- Naya `pipeline/tests/test_phase9_apply_batch14_15dec.py`:
  **32/32 PASS** (perfect 20+1 PASS, 6-din/bool FAIL, canonical
  repeat, photo sha repeat, history raw + sig-only repeat FAIL,
  history internal dup PASS, posted/uploaded FAIL, khaali FAIL,
  unhashable/malformed FAIL bina crash, runner crash FAIL baaki
  din chale, failed/blocked PARTIAL, quota negative/bool FAIL,
  lock khula 7 warning + posting 0, lock band warning nahi,
  flag OFF/ON, map_job, history last-60).
- Poora Python suite **63/63 file PASS** (62 suite mein +
  song-two-MP4 alag rerun PASS; batch1–13 sahit).
- JS suite **7/7 file PASS**, app.js/deploy identical (app chhua
  nahi is batch mein).

## Bacha kya, kyun (sach)

- **Asal 7-din shadow run NOT EXECUTED** — harness tayyar hai,
  saboot nahi. PASS tabhi maana jayega jab asal nightly 7 din
  isse guzre; woh chalana Rishabh ka faisla hai, flag ON karne se
  bhi nightly khud run nahi karega (jaan-boojh kar).
- **Caller day_runner asal wiring baaki:** nightly ko 7 din
  day_runner banana aur har din ke asal job ko map karke jama
  karna apply nahi hua — abhi sirf map_job/history helper +
  metadata hai. Job row mein raw script/visual/audio nahi hota,
  isliye snap_plan lines ke bina harness khaali-dimension FAIL
  dega; asal run se pehle caller ko sig/fp ya lines dene honge.
- **Per-channel sakht ginati nahi** (snap 8/ramtech 6/editing 6) —
  sirf kul 20+1; FrameWala/RamTech 6-total vs 6-per-platform
  owner faisla baaki hai.
- **Laptop copy + laptop tests + commit (Rishabh naam) + Rishabh
  ka push + exact-SHA CI** baaki. Push ka ishara Muse dega.
- Phase 9 accepted NAHI jab tak laptop CI + asal 7-din shadow
  saboot na mile. Rollback: flag OFF (pehle se), nightly metadata
  block revert, module delete — state/data par koi asar nahi.

## Rishabh kadam (abhi push NAHI)

1. Abhi kuch nahi — laptop copy/tests/commit tayyar hone par
   Muse saaf bolega "Bhai, ab git push karo".
2. Baad mein: asal 7-din shadow run kab shuru karna hai aur
   FrameWala/RamTech 6-total vs 6-per-platform faisla.

## Laptop copy list

Code (naya):
- `pipeline/shadow_run.py`

Code (badle):
- `pipeline/nightly_run.py`

Tests:
- `pipeline/tests/test_phase9_apply_batch14_15dec.py` (naya)

Docs:
- `docs/APPLY-BATCH14-PHASE9-15DEC.md`

(Batch1–13 ki copy list unke report mein hai; agar woh copy nahi
hui toh pehle woh, phir ye.)
