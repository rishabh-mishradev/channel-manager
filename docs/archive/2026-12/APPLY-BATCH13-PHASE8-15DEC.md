# Apply Batch 13 — Phase 8 splice (15 Dec 2026)

VM copy (`~/workspace/management_app`) mein splice hua. Laptop repo
chhua NAHI, koi asal post/upload/schedule/deploy/push/network/secrets
NAHI. Posting taale band. Jhootha done nahi — bacha saaf neeche.

## Kya splice hua

- **1 `pipeline/analytics_learning.py` (naya, bulk1 draft se):**
  metric dictionary, `normalize_snapshot` (missing=None, asal 0
  bacha, views/reach alag, stale label), `merge_snapshots`
  None-safe idempotent, per-channel/format/hook `group_learning`
  (chhota sample confidence low, daava nahi), `detect_weaknesses`
  saboot ke saath, ek-variable `improvement_experiments`
  IDEA_ONLY + novelty/owner approval lazmi, `competitor_inputs`
  technique-only, `dashboard_report`. publishing_permission
  hamesha False.
- **2 `pipeline/research_improvement.py` (naya, research-loop
  draft se):** competitor ranking, technique pattern, trend
  relevance teeno channel, own winner/flop + weakness, experiment,
  copy-risk/novelty topic candidates IDEA_ONLY.
- **3 `analytics_api.normalize_rows` null-preserving:** views ab
  reach se NAHI bharta (reach alag field), missing metric None
  (nakli zero band), asal 0 bacha, score sirf maujood number se,
  score na bane toh None + `score_partial` flag. Signature wahi.
- **4 `winner_flop` None-safe:** score None wali row ginati se
  bahar; kam data par daava nahi (pehle jaisa).
  `dynamic_prompt_engine._safe_analytics`: views None wali row
  winner daave se bahar.
- **5 Nightly wiring flag OFF (`nightly_pack.py`):**
  `RESEARCH_LOOP_ENABLED=1` par hi pack mein `analyticsLearning`
  (dashboard) + `researchBriefs` (teeno channel) bharte hain;
  default OFF par sirf enabled:false metadata, prompt/topic par
  koi asar nahi. Owner IDEA acceptance ke bina loop prompt nahi
  badalta.

## Tests (sab offline, network-zero)

- Naya `pipeline/tests/test_phase8_apply_batch13_15dec.py`:
  **15/15 PASS** (views/reach alag, missing None, asal 0, score
  sorting, winner None-safe, snapshot, dashboard, weakness
  IDEA_ONLY, teeno brief, flag OFF/ON).
- Poora Python suite **62/62 file PASS** (batch1–12 sahit;
  song-two-MP4 suite timeout ke baad alag rerun PASS).
- JS suite **7/7 file PASS**, app.js/deploy identical (app chhua
  nahi is batch mein).

## Bacha kya, kyun (sach)

- **App dashboard UI section baaki** — dashboard data pack mein
  hai, app mein dikhawat nahi. Stale warning + confidence dikhana
  lazmi hoga.
- **Asal analytics data par threshold NOT VERIFIED** — weakness
  seemaayein andaaze par hain, asal post data aane par calibration.
- **Real competitor statistics NOT VERIFIED** — collect() ab bhi
  title/channel hi deta hai; statistics ke liye official
  videos.list quota-jaanch alag kadam hai, is batch mein nahi hua.
- Research loop flag OFF hai — on karna Rishabh ka faisla, aur
  on ke baad bhi topic/prompt par asar owner acceptance ke bina
  nahi (abhi sirf metadata).
- **Laptop copy + laptop tests + commit (Rishabh naam) + Rishabh
  ka push + exact-SHA CI** baaki. Push ka ishara Muse dega.
- Phase 8 accepted NAHI jab tak laptop CI + asal data jaanch na
  mile. Rollback: flag OFF (pehle se), phir wiring revert, module
  delete; normalize_rows ka None vyavhaar rollback par purane
  caller 0 expect karte the — backup ke baad hi.

## Rishabh kadam (abhi push NAHI)

1. Abhi kuch nahi — laptop copy/tests/commit tayyar hone par
   Muse saaf bolega "Bhai, ab git push karo".
2. Baad mein: RESEARCH_LOOP_ENABLED on karne ka faisla, asal
   analytics data par threshold jaanch.

## Laptop copy list

Code (naya):
- `pipeline/analytics_learning.py`
- `pipeline/research_improvement.py`

Code (badle):
- `pipeline/analytics_api.py`
- `pipeline/dynamic_prompt_engine.py`
- `pipeline/nightly_pack.py`

Tests:
- `pipeline/tests/test_phase8_apply_batch13_15dec.py` (naya)

Docs:
- `docs/APPLY-BATCH13-PHASE8-15DEC.md`

(Batch1–12 ki copy list unke report mein hai; agar woh copy nahi
hui toh pehle woh, phir ye.)
