# Apply Batch 10 — Phase 5 splice (15 Dec 2026)

VM copy (`~/workspace/management_app`) mein plan Step A–J splice hua.
Laptop repo chhua NAHI, koi live HF/Kaggle/network/post/deploy/push/
secrets/migration NAHI. Posting taale band: 17 Dec 2026 IST se pehle
nahi, sirf Rishabh final OK par. Provider order bina Rishabh haan ke
execution preserve: HF official → HF fallback → Kaggle (manifest
kaggle-first order nahi badla). Jhootha done nahi — bacha saaf neeche.

## Kya splice hua (Step A–J)

- **A** `pipeline/song_factory.py` (naya): canonical lyrics/pronunciation
  (shok→शौक, full-line map, supplied singing ok, unknown Roman review),
  IST weekly id `snap-song-YYYY-Www`, list-shape idempotent weekly seed,
  provider route (strict True, shared ZeroGPU pool), failure classify,
  ACE payload contract + `arrange`, `resolve_ace_fn_index`
  (dependencies[].api_name, na mile None, 77 kabhi nahi).
- **B** 5 naye module: `song_audio_quality` (ok-flag chook sudhaari),
  `song_vocal_quality`, `song_lyric_alignment`, `song_photo_gate`,
  `song_derivative_verify` (SHA prefix normalize sudhaar).
- **C** 2 naye module: `song_media_acceptance`, `song_asset_linkage`.
- **D** `p0_amal`: `_SONG_TEASER derivative: True` +
  `validate_song_output_pair`.
- **E** `kaggle_api.extract_audio(zip, out, job_id=None)`: manifest
  `jobs[]` exact selection, legacy `takes[]` sirf marked legacy
  (jobs absent + job_id None; file naam na ho toh sirf ek WAV),
  first-WAV band, traversal/duplicate/atomic barkarar, return
  `status/audio_file/route + paths/job_id/used_legacy_takes`.
  `run_song_job` job_id pass karta hai.
- **F** `reel_factory`: `current_lyrics` default purana gaana nahi
  (`allow_legacy_sample=True` explicit hi; ace-song workflow wahi
  labelled raasta), 12-line cap hata, `ace_payload` Verse/Chorus
  duplicate band + `instrumental: False` + explicit `chorus_repeat`,
  `_ace_fn_index` 77 hata (`AceFnUnresolved` WAIT/BLOCK),
  `backgrounds` photo_manifest side-channel +
  `backgrounds_with_manifest`, tuple shape barkarar.
- **G** `nightly_run.ensure_song_reel_job`: weekly IST identity,
  canonical lyrics env `ACE_LYRICS` se, missing/pronunciation-review
  par `WAITING_FOR_LYRICS` (flag-off `waiting` + `song_wait_status`),
  state untouched, done/queued/running reseed nahi, blocked retry,
  alag lyrics CONFLICT overwrite nahi. Default `SONG_LYRICS` seed band.
- **H** `generation_jobs`: `_run_song` order canonical → route →
  provider → audio QA ek baar (`audio_report` aage pass); explicit
  `ACE_ROUTE=official/fallback` par Kaggle zero call (purana bug
  sudhra); quota par shared-pool fallback band; QA fail `QA_FAILED`.
  `_verify_song_vocals` ek hi jaanch: `validate_song_vocals` +
  asal timestamps alignment; uncertain
  `WAITING_FOR_VOCAL_REVIEW`, alignment adhoora
  `WAITING_FOR_LYRIC_ALIGNMENT`, silent/tone `QA_FAILED`.
  Song-reel package gate: photo manifest gate, derivative verify,
  independent media acceptance — ek fail toh READY nahi.
  `song_video.render_song_outputs(vocal_report=, alignment=)`
  backward-compatible; voice sirf VOCAL_OK par.
  `run_queued_jobs` asset linkage: master+long+teaser+visuals ek
  package register, sha file bytes se verify.
  Status propagation run_job/run_queued/summary (`song_wait_status`).
- **I** `supabase_sync`: `lifecycle_of` naye status passthrough;
  `resume_waiting` review/lyrics wait auto-resume nahi karta;
  `apply_job_result` lyrics_record/vocal/alignment/audio report,
  song_package, song_wait_status state mein rakhta hai.
- **J** `app.js` + `deploy/app.js` identical: genLifecycle
  WaitingForLyrics/VocalReview/LyricAlignment labels, Approval
  song package card (long/teaser alag player, lyrics/pronunciation,
  audio/vocal/alignment report, dono SHA, esc/safeMediaUrl),
  approve guard dono derivative READY + alag SHA + rights ok,
  `_cleanPost` song fields preserve, purana "16 Dec" text
  17 Dec 2026 IST sudhra (alag note: yehi batch mein).
- **Schema**: `schema.sql` additive status + alag draft
  `docs/PHASE5-SQL-DRAFT-15DEC.sql`. Live migration NAHI chali.
  Code naye status `generation_status` mein tabhi likhega jab
  `PHASE5_NEW_STATUSES=true`; tab tak purana safe status
  (`waiting`/`blocked`) + asal naam `song_wait_status` mein.

## Tests (sab offline)

- Bulk1 `test_song_factory_phase5.py`: **50/50 PASS** (network guard).
- Bulk2 `test_song_factory_bulk2.py`: **18/18 PASS**.
- Bulk3 `test_song_factory_bulk3.py`: **14/14 PASS**.
- Naya `test_apply_batch10_phase5_15dec.py`: **9/9 PASS**
  (canonical/review, weekly wait/idempotent, missing lyrics provider
  zero, explicit route Kaggle zero, payload duplicate band,
  fn_index block, p0 pair, lifecycle/resume, posting text).
- Asal take1 probe: audio QA **PASS**, vocal
  **WAITING_FOR_VOCAL_REVIEW** (READY nahi — sahi vyavhaar).
- Poora Python suite 59 file: pehle chakkar 57 PASS, 2 FAIL
  (song_two_mp4 mock signature, tab_qa fixture lyrics) — sudhaar kar
  dobara: tab_qa **47/47 PASS**, song_two_mp4 **PASS**
  (SHA prefix chook sudhaar ke baad; queue wiring dono upload +
  master/long/teaser asset + READY). Kul **59/59 file PASS**.
- JS suite **7/7 file PASS** (app-cas 10, auth 6, chotu 24,
  lifecycle 6, bughunt 18, quality100 110, tab-qa 28).
  `node --check app.js` ok, `cmp app.js deploy/app.js` identical.
- Duplicate top-level def koi nahi. Posting dry-run network-zero
  suite mein pass.

## Bacha kya, kyun (sach)

- **Schema SQL live nahi** — Rishabh ka SQL-editor kadam (neeche).
  Uske verify ke baad hi `PHASE5_NEW_STATUSES=true`.
- **REAL VOCAL ACCEPTANCE: NOT VERIFIED** — take1 vocal review-wait
  hai; Rishabh listening review + lyric transcription baaki.
  faster-whisper route asal gaane par proven nahi.
- **REAL ACE GENERATION: NOT EXECUTED** is batch mein; HF/Kaggle
  quota NOT VERIFIED. Provider order final faisla Rishabh ka
  (manifest kaggle-first vs execution HF-first) — execution preserve.
- Thresholds uncalibrated (audio/vocal/alignment/luma ek sample).
- Photo gate provenance par hai; asal authenticity owner review se.
  Injected-bgs raaste par photo manifest absent note ke saath pass —
  asal snap render mein manifest hamesha banta hai.
- Caption segments alignment se bante hain, render ke andar
  word-timing burn-in abhi estimated segment par hai; READY gate
  alignment verified bina khulta nahi.
- **Laptop copy + laptop tests + commit (Rishabh naam) + Rishabh ka
  push + exact-SHA CI** baaki. Push ka ishara Muse dega, pehle nahi.
- Phase 5 accepted NAHI jab tak laptop CI + asal artifact
  (MP4 Approval player + MP3) saboot na mile.

## Rishabh kadam (abhi push NAHI)

1. Abhi kuch nahi — pehle laptop copy/tests/commit tayyar hoga,
   phir Muse saaf bolega "Bhai, ab git push karo".
2. Schema migration uske baad alag se: Supabase SQL editor mein
   pre-check counts → backup pakka → `docs/PHASE5-SQL-DRAFT-15DEC.sql`
   chalao → constraint definition verify → tabhi
   `PHASE5_NEW_STATUSES=true`. Production par test row nahi.
   Rollback se pehle naye status rows `blocked` karni hongi.
3. Provider order faisla: manifest kaggle-first rakhein ya execution
   HF-first se milayein — bina haan ke execution preserve hai.
4. Take1 vocal review: gaana sunkar shabdon ki pushti.

## Laptop copy list

Code (naye):
- `pipeline/song_factory.py`
- `pipeline/song_audio_quality.py`
- `pipeline/song_vocal_quality.py`
- `pipeline/song_lyric_alignment.py`
- `pipeline/song_photo_gate.py`
- `pipeline/song_derivative_verify.py`
- `pipeline/song_media_acceptance.py`
- `pipeline/song_asset_linkage.py`

Code (badle):
- `pipeline/generation_jobs.py`
- `pipeline/reel_factory.py`
- `pipeline/song_video.py`
- `pipeline/nightly_run.py`
- `pipeline/kaggle_api.py`
- `pipeline/p0_amal.py`
- `pipeline/supabase_sync.py`
- `app.js`
- `deploy/app.js`
- `schema.sql`
- `.github/workflows/ace-song.yml`

Tests:
- `pipeline/tests/test_song_factory_phase5.py` (naya)
- `pipeline/tests/test_song_factory_bulk2.py` (naya)
- `pipeline/tests/test_song_factory_bulk3.py` (naya)
- `pipeline/tests/test_apply_batch10_phase5_15dec.py` (naya)
- `pipeline/tests/test_backend_abc_14dec.py`
- `pipeline/tests/test_generate_lifecycle.py`
- `pipeline/tests/test_defect4_apply_batch2_15dec.py`
- `pipeline/tests/test_song_two_mp4.py`
- `pipeline/tests/test_song_video.py`
- `pipeline/tests/test_reel_factory.py`
- `pipeline/tests/test_apply_batch6_15dec.py`
- `pipeline/tests/test_tab_qa_backend.py`
- `tests/tab-qa-frontend.test.js`

Docs:
- `docs/APPLY-BATCH10-PHASE5-15DEC.md`
- `docs/PHASE5-SQL-DRAFT-15DEC.sql`
