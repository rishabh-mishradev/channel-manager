# Mercury Phase 4 Apply-Plan — 15 Dec 2026

Assignment: `docs/MERCURY-PHASE4-ACCEPTANCE-15DEC.md` ke baad WP1–12 + on_status patches
ka exact splice plan. Mercury se plan banwaya (round 1 length-khaali, round 2 plan 6,703
token, corrected round 10,648 token), Muse ne asal anchors grep se verify kiye aur
kamiyaan sudhaari (neeche nishaan). **Asal pipeline apply NAHI kiya** — apply batch 7 chal
raha hai. Kuch post/deploy/push/network/secrets nahi, posting taale band.

## Verified sthiti (grep, 15 Dec)

- **WP1–4 batch 7 se pipeline mein aa rahe hain:** `tests/test_apply_batch7_15dec.py`
  maujood; `generation_jobs._run_reel` mein `snap_history` (~804) aur `snap_plan`
  (932/975/1001/1009, sab `_run_reel` ke return path); `gen_images._check_geometry` (361)
  maujood. Har WP1–4 patch par pehle maujoodgi jaanch lazmi, duplicate splice nahi.
- **WP5–8, WP9–12, on_status marker asal pipeline mein NAHI:** `vocal_verified`,
  `_verify_song_vocals`, `caption_qa`, `validate_audio_signal`,
  `validate_recipe_manifest`, `timing_source`, `lyric_alignment_verified` — grep khaali.
- Anchors: `generation_jobs.py` `_blocked` 86, `_waiting` 91, `_done` 98, `_run_song`
  167, `_run_thumbnail` 533, `_run_reel` 735, `_run_template` 1012, `run_job` 1107,
  `run_queued_jobs` 1318, `_row` nested 1376, `on_status(state)` 1655/1845,
  `summary.append(_row(...))` 1864; `reel_factory.py` `line_prompt` 198, `backgrounds`
  1265, `quality_gate` 1761, `render_with_meta` 1969; `gen_images.py` `generate` 537;
  `ramtech_p0.gate` 95; `clip_engine.py` `before_after_reel` 629, `_tpl_remotion` 937,
  `render_template` 962; `whisper_captions.caption_video` 320; `app.js`/`deploy/app.js`
  `genLifecycle` 165; nightly caller `nightly_run.py:331`
  `on_status=lambda st: client.upsert(st)`. Line apply samay badal sakti hai — def naam
  anchor hai, har file dobara padh kar splice.

## Preconditions

1. Apply batch 7 khatm + `python3 pipeline/tests/test_apply_batch7_15dec.py` pass.
   (Mercury ne pytest likha tha — invent, sudhaara: repo test plain python script hain,
   JS test `node tests/*.test.js`.)
2. Har file dobara padhi, anchor grep se confirm, md5 record; backup pipeline se bahar
   (`/tmp`) taaki galti se commit na ho.
3. Ek samay ek file-owner — parallel apply worker se takkar nahi.
4. Posting taale band: `channel_manifest` floor 17 Dec 2026 + `POSTING_ENABLED=false`,
   jaanch `test_posting.py` offline dry-run se (apply ke turant baad chalega, posting band
   rehte hue). Network zero ka saboot test ke fake/stub hain, koi live call nahi.
   (Mercury ka `.env` grep/nslookup invent tha, sudhaara.)

## Order (batch-kram pehle, batch ke andar file grouping)

Mercury ka "generation_jobs ek baar hi khule" galat tha — woh teen baar khulega:
WP5–8 mein `_run_thumbnail`, WP9–12 mein `_run_template`/`_verify_song_vocals`/`run_job`/
`_row`, phir on_status. Dependency: `_verify_song_vocals` ko `caption_qa` +
`validate_audio_signal` chahiye, isliye WP9–12 WP5–8 ke baad hi.

### Step 0 — WP1–4 maujoodgi jaanch (batch 7 ke baad)

Har patch grep marker se confirm, maujood ho toh skip, na ho toh draft
(`MERCURY-PHASE4-WP1-4-15DEC.md`) se splice: WP1 snap_history/snap_plan; WP2a
`gen_images.generate` draft route default band (`REEL_FACTORY_DRAFT_ROUTES=1` par hi);
WP2b `_check_geometry` + Schnell width/height; WP2c `line_prompt` distinct; WP3
`quality_gate` voice shayari+bakchodi + `voice_line_durations`/`voice_offsets`; WP4
direct RamTech gate hold=`_waiting`, `ramtech_p0.gate` file existence, `quality_gate`
mockup/drawn block. Jaanch: batch7 test + `test_snap_engine.py` + `test_ramtech_p0.py`.

**Design-only, is plan se bahar (apply-ready NAHI):** WP2d `backgrounds`
SnapPhotoUnavailable raise + WAIT mapping; WP2e provenance sidecar; WP1 blocked-path
snap_plan. Alag lane, pehle copy-probe.

### Step 1 — WP5–8 (draft `MERCURY-PHASE4-WP5-8-15DEC.md`, copy-probe 28/28)

| Patch | File / anchor | Splice | Turant jaanch |
|---|---|---|---|
| WP5 | `reel_factory.quality_gate` | editing/ramtech bg_source mockup/drawn block, return `{ok, reasons}` shape mein | probe + `test_reel_factory.py` |
| WP5 | `clip_engine.before_after_reel` | `require_audio=True`, same realpath/sha256 streaming reject | probe asal jodi+audio |
| WP5 | `effect_recipe.validate_recipe_manifest(recipe, source_assets)` naya | combo_key milan, source asal non-symlink file, `applied_effects` manifest | `test_effect_recipe.py`, `test_framewala_variety.py` |
| WP6 | `pacing.caption_qa(words, duration, expected_text=None)` naya | samay/overlap/video-bahar/tez >3.2 shabd/s, expected multiset ≥0.8 | probe |
| WP6 | `whisper_captions.caption_video` | duration probe, has_audio sirf audio_path na ho tab, QA fail = error dict (waiting NAHI), result mein `caption_qa`+`duration_sec` | probe silent video + alag audio |
| WP7 | `media_probe.validate_audio_signal(path, min_max_volume_db=-40)` naya | `_run_volumedetect` tuple wrapper, return `{ok, max/mean, problems}` | probe |
| WP7 | `reel_factory.quality_gate` song | `voice` + `vocal_verified` dono True lazmi | probe |
| WP7 | `song_video` (anchor apply samay confirm) | `timing_source` estimated/sung-verified, alignment bina `preview-blocked-quality`, flag job se | `test_song_video.py`, `test_song_two_mp4.py` |
| WP8 | `thumbnail_engine` (anchor confirm) | font na mile raise, badge/cta contrast ≥4.5, title_box (60,170,800,y) | teeno channel A/B render probe |
| WP8 | `generation_jobs._run_thumbnail` | contrast ≥4.5, font_size≥44 (bool reject), lines 1–3, html exists, duplicate variant sha256 reject | probe |

Caller impact pehle se jaancho: song flag wiring (Step 2) bina har gaana blocked rahega —
ye jaan-boojh kar hai, flag default True kabhi nahi (Mercury ka "flag default set karo"
khatarnak tha, sudhaara); mockup reel quality_gate par rukegi; `before_after_reel` seedha
caller bina audio raise karega.

### Step 2 — WP9–12 (draft `MERCURY-PHASE4-WP9-12-15DEC.md`, copy-probe 11/11 + JS 6/6)

| Patch | File / anchor | Splice | Turant jaanch |
|---|---|---|---|
| WP9 | `clip_engine._tpl_remotion` | asal `remotion_render.render(composition, props, out_mp4, env)`, dry_run/error = RuntimeError, nakli file nahi | probe dry raise |
| WP9 | `clip_engine.render_template` | result `qa` manifest {audio_expected, audio_ok, width, height, duration, final_or_intermediate, status}; silent ramtech_demo = waiting/intermediate, audio fail = blocked | probe |
| WP9 | `generation_jobs._run_template` | silent/concept `_waiting("waiting")`, `demo_name` kw | probe |
| Song | `generation_jobs._verify_song_vocals(audio_path, lines, env)` naya | probe_audio loud + transcribe shabd-milan ≥0.60 = vocal_verified, timing badhta/duration andar = lyric_alignment_verified, fail = dono False + wajah; render se pehle job flag, pass na ho waiting | probe stub; asal gaane par NOT VERIFIED |
| Song | `song_video` + `quality_gate` | audio_meta voice/flag job se, hardcoded True band, dono flag lazmi | `test_song_video.py` |
| WP10 | `generation_jobs.run_job` | common gate: reel/template probe_media ok, song probe_audio, thumbnail/image magic; fail = blocked, file/artifact/probe barkarar | probe silent reel blocked |
| WP10 | `generation_jobs._row` | probe/quality/qa/vocal_verified/lyric_alignment_verified/snap_plan/variety propagation | summary probe |
| WP11 | `nightly_run` (anchor confirm) | waiting_count + waiting_reasons, alert ginati, pehla upsert fail = `synced: False` | probe |
| WP12 | `app.js` + `deploy/app.js` genLifecycle | lowercase bug, Waiting/QA Failed/Hold naam, done bina media Ready nahi; dono file ek saath, diff jaanch | `node tests/generate-lifecycle.test.js` |

Caller impact: silent template waiting rahega (preview alag raasta); gaana transcribe
jaanch bina waiting, wajah ke saath; `run_job` probe har done MP4 par dheema par sachcha.

### Step 3 — on_status patch (acceptance doc, copy-probe 4/4)

1. `_row(..., on_status_error="")` param + dict field `_redact()` se.
2. Job loop local `_on_status_error = ""`; pehla (running-mark, 1655) fail record, job
   aage badhta hai.
3. Final call (1845) ok = error saaf; fail = `Type: message[:200]` redacted record,
   status done barkarar.
4. `summary.append(_row(..., on_status_error=_on_status_error))` (1864).
5. `nightly_run` summary mein `on_status_error` display jodo, warna error sirf row mein.
State dict mein error kabhi NAHI (Supabase app_state gandagi). Jaanch: 4-case probe
(dono fail+secret redacted, pehla fail dusra ok saaf, dono ok, dusra fail).

### Step 4 — fixture sudhaar

`test_real_photo_rules.py` ke 2 test fixture `audio_meta` mein `voice_line_durations`
jodo (asal render audio_meta mein hai), phir woh test chalao.

## Test list

- Naya `pipeline/tests/test_phase4_apply_15dec.py`: WP5–12 + on_status ke probe ek jagah
  (mockup block, before_after audio/same-file, manifest, caption_qa, caption_video error,
  validate_audio_signal, song flag gate, timing_source, thumbnail sakhti, remotion dry
  raise, template qa waiting, _run_template waiting, vocal stub verified/unverified,
  run_job silent blocked, _row propagation, nightly waiting/synced, on_status 4 case).
- Har step ke turant baad upar wali jaanch; ant mein poori offline suite:
  `test_apply_batch7_15dec`, `test_snap_engine`, `test_ramtech_p0`,
  `test_real_photo_rules`, `test_framewala_variety`, `test_effect_recipe`,
  `test_song_video`, `test_song_two_mp4`, `test_reel_factory`,
  `test_generate_lifecycle`, `test_tab_qa_backend`, `test_master_checklist`,
  `test_posting`, baaki apply-batch test, `node tests/*.test.js`. Sab
  `python3 pipeline/tests/test_x.py`, offline, network zero.

## Rollback

- Har batch se pehle chhuti file ka backup `/tmp` mein + md5 record; batch ke baad md5
  dobara.
- Patch fail = us file ka backup wapas; aadha batch fail = us batch ki saari file wapas,
  pichhla batch barkarar; aadha splice kabhi commit nahi.
- `app.js`/`deploy/app.js` jodi hamesha saath rollback, diff asamanata par dono wapas.
- `_row` signature badlav se pehle saare caller grep (summary.append wali jagah).

## Post-patch asal render proof (gate mapping sudhaari hui)

| Proof | Gate |
|---|---|
| Shayari reel + comedy reel asal render (bakchodi voice lazmi jaanch) | P4-B |
| Song long 1920×1080 + teaser 1080×1920, Kaggle take1 audio, alag sha, probe | P4-C |
| Per-line photo provenance record (WP2e bina adhura — design lane) | P4-D adhura |
| RamTech asal demo pass + mockup HOLD saboot | P4-E |
| Before/after asal jodi + audio render | P4-F |
| Voice/audio waveform report har render par | P4-G |
| Caption QA asal render par | P4-H |
| Thumbnail teeno channel A/B | P4-I |
| Template qa manifest + silent waiting saboot; Remotion asal render ya band ghoshna | P4-J |
| Har artifact Approval player mein chalana + Rishabh ko dikhana, sha/probe record | P4-O |

sha/probe record akela koi gate band nahi karta. **Asal vocal/lyric jaanch NOT VERIFIED
rahegi** — faster-whisper installed nahi, Groq network mana hai; Rishabh ka "pehla take
sahi laga" manav jaanch hai. Jhootha pass nahi likhna.

## Khatre

Song waiting (flag wiring), silent template waiting, mockup reel block, `run_job` probe
dheema, `_row` caller tootna, app/deploy asamanata, batch 7 se file takkar. Har ek ka
ilaaj upar step mein hai; koi gate dheela karke aage nahi badhna.

## Checklist (apply worker ek-ek tick kare)

- [ ] Batch 7 khatm, batch7 test pass, backup + md5, posting taale confirm
- [ ] Step 0 WP1–4 maujoodgi jaanch, duplicate splice nahi
- [ ] Step 1 WP5–8 splice + turant jaanch
- [ ] Step 2 WP9–12 splice + turant jaanch, app/deploy diff saaf
- [ ] Step 3 on_status + nightly display, 4-case probe
- [ ] Step 4 fixture sudhaar
- [ ] Naya test file + poori offline suite pass, network zero
- [ ] Design-only lane (WP2d/WP2e/blocked-path) chhui nahi
- [ ] Post-patch asal render proof + Approval player, vocal NOT VERIFIED saaf
- [ ] Laptop copy/commit/push/CI is plan se bahar — sirf Rishabh ke bole par

Kuch post/deploy/push/network/secrets nahi hue, posting taale band hain.
