# Apply batch 7 — Phase 4 WP1–4 + legacy guard/paths (15 Dec 2026, VM copy)

Pehle: `APPLY-BATCH6-15DEC.md`, `MERCURY-PHASE4-WP1-4-15DEC.md`,
`MERCURY-LEGACY-MAKE-SCRIPTS-FIXES-15DEC.md`,
`MERCURY-LEGACY-KEEPNEWEST-PATHS-15DEC.md` padhe. Laptop repo chhua
nahi; koi network/post/deploy/push/secrets nahi; naye Mercury draft
nahi bane. Archive/git mv NAHI kiya (Rishabh ka faisla). Posting
taale band: 17 Dec 2026 se pehle kuch nahi, tab bhi final OK par.

## Asal pipeline mein applied (verify karke, andha nahi)

Phase 4 WP1–4 ke 6 corrected patches (asal file dobara padh kar,
batch-6 fixes barkarar):
1. WP1 `generation_jobs._run_reel`: job dict mein `snap_history`
   type-safe copy; snap par lines pehle se hon tab bhi `script_lines`
   chalta hai (plan banta hai); `_done` extra mein `snap_plan`
   (song done + quality/probe blocked path par bhi).
2. WP2a `gen_images.generate`: pollinations/ovh-sdxl default band,
   sirf `REEL_FACTORY_DRAFT_ROUTES=1` par chalenge.
3. WP2b `gen_images._check_geometry`: PIL decode + orientation,
   cloudflare dono path + zhipu; Schnell payload mein width/height.
   PIL/decode fail = fail-closed.
4. WP2c `reel_factory.line_prompt`: scene cycle + deterministic
   composition/camera/light variation — 24 prompt/kind distinct.
5. WP3 `reel_factory.quality_gate`: voice shayari+bakchodi dono
   lazmi; `voice_line_durations` count==lines, har >0;
   `voice_offsets` (ho toh) badhte hue; mix_peak/bed_peak checks
   dono par, non-numeric par crash nahi, reason.
6. WP4 `generation_jobs._run_reel` direct RamTech gate, hold =
   `_waiting("waiting", ...)`; `ramtech_p0.gate` asal
   screenshot/screen-record file existence lazmi (`import os`),
   `real_demo` flag/`visual_source` label akela saboot nahi;
   `quality_gate` ramtech/editing mockup/drawn bg_source block.

Legacy:
- Naya `pipeline/legacy_guard.py` + `pipeline/tests/test_legacy_guard.py`
  (draft se liye, probe/test pass).
- 21 legacy script ke top par opt-in guard (docstring ke baad,
  module-level render se pehle). `make_reel.py` par NAHI.
- Fetch replacement: draft ke 3 script + `make_snapbakchod_v3.py`
  (asal code mein wahi unsafe fetch mila, draft verification chook
  gayi thi — wahi signature, safe_fetch).
- Naya `pipeline/legacy_paths.py` + `pipeline/tests/test_legacy_paths.py`;
  4 keep-newest script header patch (v12, shayari v8, editing week1,
  ramtech week1) — variable naam wahi.

## Draft/asal kamiyaan jo splice par sudhaari
1. `_run_reel` hook dict `script_lines` ko ja raha tha jo string
   maangta hai — hook line string nikaal kar diya.
2. `quality_gate` mix_peak string ho toh `math.isfinite` crash
   karta — type jaanch jodi.
3. `make_snapbakchod_v3.py` ka fetch draft mein choota tha — lagaya.
4. Fixture asal-jaisi ki, sakhti nahi ghataayi:
   `test_real_photo_rules` dono meta mein `voice_line_durations`,
   `test_reel_factory` gate2 meta, `test_ramtech_p0` +
   `test_defect_apply_batch_15dec` ke ok-case mein asal
   `screenshot=__file__`.

## Tests (offline, sab asal run)
- Naya `pipeline/tests/test_apply_batch7_15dec.py`: **54/54 PASS**
  (line_prompt distinct/saaf, draft route band, geometry,
  quality voice/duration/offset/mockup, ramtech gate file/label/
  flag/72h, direct _run_reel waiting, snap history/plan, guard 21,
  safe_fetch 4).
- `test_legacy_guard` 18/18, `test_legacy_paths` 27/27.
- Poori suite `pipeline/tests/test_*.py` (48 files): 47 PASS;
  `test_song_two_mp4` suite mein 240s timeout par kata, alag
  chalaya toh PASS (long+teaser asal render+ffprobe).
- Batch 1–6 test sab PASS. Duplicate top-level def koi nahi.
- Guard asal run: bina optin `make_shayari_v8.py` RuntimeError par
  ruka. legacy_paths probe: output/assets/tunnel/6 font/voice
  purane path hi mile; `tts_python` system python deta hai
  (`/tmp/ttsvenv` nahi hai, edge_tts installed nahi — asal TTS se
  pehle `CM_TTS_PYTHON` set karna hoga). Asal legacy render/network
  run nahi hua.

## Ab bhi draft / baaki
- WP2d backgrounds WAIT mapping, WP2e cache provenance — design hi
  hai, probed nahi (Phase 4 doc ke hisaab se).
- Legacy archive/git mv: nahi kiya, Rishabh ka faisla.
- `make_batch_week1_snap.py` absolute-path pattern baaki.
- Phase 2/3 runtime nahi. Laptop push/CI nahi hua — done nahi hai.

## Laptop copy list (is batch se)
`pipeline/generation_jobs.py`, `pipeline/gen_images.py`,
`pipeline/reel_factory.py`, `pipeline/ramtech_p0.py`,
`pipeline/legacy_guard.py`, `pipeline/legacy_paths.py`,
21 legacy script (`make_batch_week1_snap`, `make_editing_reel_week1`,
`make_lyrics_v8`, `make_ramtech_week1`, `make_shayari_v5/v7/v8`,
`make_snapbakchod_comedy_sample`, `make_snapbakchod_sample`,
`make_snapbakchod_v2/v3`, `make_tirchi_reel`, `make_tirchi_v5`,
`make_v4`, `make_v6`, `make_voice_song_v9/v9_dusra/v10/v11/v12`,
`polish_voice_song_v9`),
`pipeline/tests/test_apply_batch7_15dec.py`,
`pipeline/tests/test_legacy_guard.py`,
`pipeline/tests/test_legacy_paths.py`,
`pipeline/tests/test_real_photo_rules.py`,
`pipeline/tests/test_reel_factory.py`,
`pipeline/tests/test_ramtech_p0.py`,
`pipeline/tests/test_defect_apply_batch_15dec.py`
(+ batch 1–6 files agar copy nahi hui).
Phir laptop tests, Rishabh ke naam commit, Rishabh khud push,
exact-SHA CI. Manual legacy run ke liye `CM_ALLOW_LEGACY_MAKE=1`
chahiye hoga — jaan-boojh kar hai.
