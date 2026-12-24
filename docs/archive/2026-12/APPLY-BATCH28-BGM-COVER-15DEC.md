# APPLY BATCH28 (BGM+cover lane) — 15 Dec 2026

Drafts: `MERCURY-BGM-MOOD-MATCH-15DEC.md`, `MERCURY-COVER-FRAME-SELECT-15DEC.md`
(Note: `test_apply_batch28_15dec.py` naam dusri lane — retention/schedule —
le chuki thi, isliye is lane ka test `test_apply_batch28_bgm_cover_15dec.py` hai.)

## Kya juda (asal code)

### BGM mood — `pipeline/reel_factory.py`
- `make_music_bed(..., mood=None)`: `mood=None` legacy **byte-identical**
  (apply se pehle naapa hash test mein bandha hai, legacy + seeded dono).
- `MOOD_PROFILES` sad/comedy/romantic: gain ceiling (sirf **neeche** clamp,
  meta `bed_mood`/`mood_gain_clamped`), `arp_beat_factor` (asal tempo lever),
  `pluck_factor`, third bias (`_mood_chords`: sad=minor third, comedy=major
  third, romantic=third waisa hi). Legacy + seeded dono raaston par laagu.
- Galat mood (angry/123/True/""/"SAD") = `ValueError`, chup fallback nahi.
- Wiring: `render_with_meta` sirf job ka saaf `bed_mood` deta hai;
  kind se mood guess NAHI. Galat `bed_mood` = render fail-closed.

### Cover frame — `pipeline/media_novelty.py`
- `select_cover_frame(path, runner=None)`: 9 fractions par ffmpeg frame,
  solid skip (`fingerprint_image_path`), PIL+numpy scoring
  (sharpness Laplacian-variance 0.6 + caption-band text-safe 0.4),
  `COVER_MIN_TOTAL=0.30` se kam = blocked, 9:16 crop (center-x, upar-bias-y,
  upscale kabhi nahi), PNG bytes + scores + selected_frac.
- Fail-closed: symlink/missing/corrupt/badi/khaali file, ffmpeg/ffprobe
  na mile, frame extract/read fail, saare solid, chhota frame, numpy/Pillow
  na mile — sab `{ok:False, status, wajah}`.

## Kya reject hua (saboot ke saath)
- **BPM tempo_range**: synthesis mein BPM grid hai hi nahi; asal lever
  arpeggio beat (legacy 0.62/0.78s, seeded family `arp_beat`) hai.
- **Romantic maj7**: `CHORDS` sirf triad hain, seeded voicing 3-note
  maanti hai — chautha note dono raaste todta.
- **Dynamic ducking envelope/duck_db**: `make_music_bed` ke paas
  voice-activity map aata hi nahi; asal ducking `BED_GAIN_WITH_VOICE=0.07`
  static gain + `mix_voice_and_bed` hai.
- **cv2/Haar face score**: cv2 na installed, na `requirements-render.txt`
  mein; `thumbnail_engine` khud kehta hai "cv2 uplabdh nahi". Nakli face
  daava nahi — weights 0.6/0.4 dobara baante.
- **`select_cover_frame(path, duration)`**: caller ka duration
  bharosemand nahi; asal pattern (`fingerprint_video_path`) ffprobe se
  khud duration leta hai, runner injectable.
- Draft return shape mein `status` nahi tha — module ke
  `_blocked/{ok,status,wajah}` se milaya.

## Test nateeja
- `pipeline/tests/test_apply_batch28_bgm_cover_15dec.py`: **38/38 PASS**
  (asal ffmpeg video: sharp aadha chuna, solid/corrupt/symlink blocked).
- Regression: `test_reel_factory`, `test_reel_factory_hardening_15dec`,
  `test_laneE_reel_generation_15dec`, `test_media_novelty_hardening_15dec`
  — chaaron exit 0.
- Secret scan (`tools/secret_scan.py --root .`): exit 0, saaf.
- Posting taale band: nightly + checklist-ops mein
  `POSTING_ENABLED="false"`, `POSTING_NOT_BEFORE="2026-12-17"` (test bandha).
- Laptop/push/deploy/post/network: kuch nahi hua.

## NOT VERIFIED
- `COVER_MIN_TOTAL=0.30` + text-safe heuristic asal reel frames par
  calibrate NAHI hue (synthetic video par hi jaancha).
- Cover ka consumer (posting/IG cover/thumbnail) wired NAHI — koi asal
  caller code mein hai hi nahi; wiring Rishabh ke faisle par.
- Mood ka sunaai dene wala asar (sad dheema/comedy tez) kaan se NAHI
  jaancha — sirf byte-farak + chord/beat hisaab sabit hai.
- `bed_mood` job mein kaun bharega (app/nightly) — abhi koi nahi bharta,
  isliye maujooda render bilkul waisa hi hai.
