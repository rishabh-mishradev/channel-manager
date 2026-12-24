# Apply Batch 9 — Phase 4 splice (15 Dec 2026)

VM copy (`~/workspace/management_app`) mein splice hua. Laptop repo
chhua NAHI, koi live provider/network/post/deploy/push/secrets NAHI.
Posting taale band ke band. Jhootha done nahi — neeche bacha hua saaf.

## Kya splice hua

### WP5–8
- `clip_engine.before_after_reel`: `require_audio=True` default,
  same realpath / same SHA-256 (streaming) jodi reject, bina audio
  final reject. Template caller audio ho tabhi require (preview chalega).
- `effect_recipe.validate_recipe_manifest(recipe, source_assets)`:
  combo_key = recipe_key milan, asal non-symlink source lazmi,
  manifest mein `applied_effects`.
- `pacing.caption_qa(words, duration, expected_text=None)`: timing,
  overlap, video-bahar, >3.2 shabd/second, expected multiset ≥0.8.
  Sparse caption fail nahi.
- `whisper_captions.caption_video`: duration hamesha probe, has_audio
  sirf `audio_path` na ho tab, QA fail = error dict (waiting nahi),
  result mein `caption_qa` + `duration_sec`.
- `media_probe.validate_audio_signal(path, min_max_volume_db=-40)`:
  asal `_run_volumedetect` par wrapper, fail-closed.
- `reel_factory.quality_gate` song: `voice is True` +
  `vocal_verified is True` + `lyric_alignment_verified is True` lazmi.
  Mockup block pehle se tha, duplicate nahi kiya.
- `song_video.render_song_outputs`: hardcoded `"voice": True` hata,
  flags job se, `timing_source` estimated/sung-verified, bina verified
  alignment `preview-blocked-quality` hi.
- `thumbnail_engine`: font na mile toh raise (tiny default band),
  badge/CTA contrast ≥4.5 asal rangon par, `title_box` width 800.
- `generation_jobs._run_thumbnail`: contrast ≥4.5 (3.0 hata),
  `font_size>=44` (bool reject), lines 1–3, HTML artifact lazmi,
  duplicate variant SHA-256 reject.

### WP9–12
- `clip_engine._tpl_remotion`: asal `remotion_render.render(...)`;
  dry-run/error par wajah ke saath RuntimeError, nakli hook-card kabhi nahi.
- `clip_engine.render_template`: `qa` manifest (audio_expected/ok,
  width/height/duration, final_or_intermediate, status).
- `generation_jobs._run_template`: silent/concept = waiting/intermediate
  (done nahi), `demo_name`/`channel` forward, remotion ko env.
- `generation_jobs._verify_song_vocals`: probe_audio loud gate +
  Whisper transcript milan ≥0.60 = vocal_verified, badhti timing
  duration ke andar = alignment verified. Song reel render se pehle
  jaanch, fail = waiting + wajah.
- `generation_jobs.run_job` common gate: done se pehle reel/template
  MP4 `probe_media`, song audio `probe_audio`, thumbnail/image
  PNG/JPG magic. Fail = blocked, file/artifact/probe barkarar.
- Summary `_row`: probe/quality/qa/vocal flags/snap_plan/variety aage.
- `nightly_run`: `waiting_count`, `waiting_reasons`, Telegram alert
  mein waiting ginati, pehla upsert fail = `synced: False` pakka
  (final safal alag `final_upsert_ok` mein).
- `app.js` + `deploy/app.js` `genLifecycle`: lowercase bug sudhra,
  Waiting/QAFailed/Hold naam, done bina media Ready nahi (QAFailed).
  Dono file barabar (md5 `6720f14e...`).

### on_status + nightly error display
- Pehla running-mark `on_status` fail record, job chalta raha.
- Final `on_status` safal = error saaf; fail = redacted
  `Type: message[:200]` summary row `on_status_error` mein, done
  status barkarar. State dict mein kabhi nahi (upsert hota hai).
- Nightly summary mein `on_status_errors` list.

### WP2d/WP2e (snap per-line asal photo)
- `reel_factory.SnapPhotoUnavailable` (kind, sorted missing,
  `lineN:` wajah, quota_like). Snap kinds: song/shayari/bakchodi/snap.
- `backgrounds()`: snap par hero/borrowed/drawn fallback band, saari
  line jaanch ke baad raise. Cached draft route
  (pollinations/ovh-sdxl/route-unknown) hard fail. RamTech/editing
  branch waisi ki waisi. Per-line source ginati snap mein bhi.
- `gen_images.generate()`: provenance sidecar `out_path + ".json"`
  (version 1, route, model asal/unknown, width/height, poora SHA-256,
  bytes, prompt SHA-256, seed, created_at, source generated).
  Image + `.route` + sidecar ek backup/rollback unit.
- Cached verify: non-symlink sidecar ≤128KB, valid JSON, version
  non-bool 1, route milan + photo-quality, source generated/
  legacy-route-file, SHA/dims/bytes asal file se milan, portrait lazmi.
- Legacy Cloudflare/Zhipu bina sidecar = backfill
  (`legacy-route-file`, prompt/seed null). Kharab sidecar hard fail,
  overwrite kabhi nahi. Generated sidecar turant verify.

### Blocked-path snap_plan
- `_with_snap_plan(out, job)` non-mutating copy. Seed sirf snap +
  dict plan par. `_run_reel` ke saare blocked/waiting/not-done return
  wrap; RamTech gate par plan nahi; song not-done copy.
- `_snap_wait_response` dono catch jagah (song-video + render_with_meta)
  se `WAITING_FOR_FREE_QUOTA` + plan barkarar.
- History append done-only hi raha — duplicate history nahi.

### Fixture sudhaar (nakli done band hone par)
- `test_song_two_mp4`: jaanch flags + `_verify_song_vocals` fixture
  (asal pipeline mein Whisper jaanch).
- Common gate se toote nakli-runner fixture asal chhote MP4/PNG par:
  batch8, frontend-backend-milan, generate-lifecycle, tab-qa-backend,
  working-reel-proof. Silent template expectation waiting (backend_def).
  Real-photo fake route asal JPEG. JS lifecycle fixture media ke saath.

## Tests (sab offline)
- Naya `pipeline/tests/test_phase4_apply_15dec.py`: **14/14 PASS**
  (caption QA, audio signal, effect manifest, before/after sakhti,
  thumbnail, song gate flags, snap photo WAIT asal draft-route par,
  sidecar verify/backfill, gen_images sidecar, template waiting +
  remotion band, common gate, vocal fail-closed, snap_plan
  non-mutating, app lifecycle).
- Poora Python suite: **55/55 file PASS** (pehle chakkar mein 47 pass,
  8 fixture-fail — sab sudhaar kar dobara pass; song-two-MP4 alag
  rerun PASS, do MP4 render+ffprobe+queue wiring).
- JS suite: **7/7 file PASS** (app-cas 10/10, auth 6, chotu 24,
  generate-lifecycle 6/6, mercury-bughunt 18, quality100 110,
  tab-qa-frontend 28/28). `node --check app.js` ok.

## Bacha kya, kyun (sach)
- **Laptop copy + laptop tests + commit + Rishabh ka push + exact-SHA
  CI** — abhi baaki, VM copy hi hai. Push ka ishara Muse dega.
- **Asal Kaggle gaane par vocal/alignment jaanch NOT VERIFIED** —
  faster-whisper installed nahi, Groq network is jaanch ke liye
  authorized nahi tha. Code fail-closed hai: jaanch bina gaana
  waiting rahega, preview-ready nahi banega. Ye asal vyavhaar hai,
  par pehla asal gaana tabhi aage badhega jab Whisper route chalega.
- `_done` file-missing path par snap_plan wrap nahi (draft scope se
  bahar tha) — `_done` ke caller wrap karte hain, par seedha `_done`
  fail par plan nahi jata. Chhota bacha hua.
- Phase 4 acceptance ab bhi **NOT ACCEPTED** jab tak laptop par
  exact-SHA CI + asal artifact saboot na mile. Test pass ≠ system
  complete-working.

## Laptop copy list
Code:
- `pipeline/reel_factory.py`
- `pipeline/clip_engine.py`
- `pipeline/effect_recipe.py`
- `pipeline/pacing.py`
- `pipeline/whisper_captions.py`
- `pipeline/media_probe.py`
- `pipeline/song_video.py`
- `pipeline/thumbnail_engine.py`
- `pipeline/generation_jobs.py`
- `pipeline/nightly_run.py`
- `pipeline/gen_images.py`
- `app.js`
- `deploy/app.js`

Tests:
- `pipeline/tests/test_phase4_apply_15dec.py` (naya)
- `pipeline/tests/test_song_two_mp4.py`
- `pipeline/tests/test_apply_batch8_15dec.py`
- `pipeline/tests/test_frontend_backend_milan.py`
- `pipeline/tests/test_generate_lifecycle.py`
- `pipeline/tests/test_tab_qa_backend.py`
- `pipeline/tests/test_working_reel_proof.py`
- `pipeline/tests/test_real_photo_rules.py`
- `pipeline/tests/test_backend_def.py`
- `tests/generate-lifecycle.test.js`

Report:
- `docs/APPLY-BATCH9-PHASE4-15DEC.md`
