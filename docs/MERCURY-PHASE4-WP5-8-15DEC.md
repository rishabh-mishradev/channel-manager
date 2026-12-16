# Mercury Phase 4 WP5–8 Draft — 15 Dec 2026

ChatGPT assignment: `docs/CHATGPT-PHASE4-BULK-15DEC.md`. WP1–4: `docs/MERCURY-PHASE4-WP1-4-15DEC.md`.
Mercury ko WP5–8 bulk ek saath diye: FrameWala actual effect/source, whisper/pacing caption QA,
song/media acceptance, thumbnail quality. Asal pipeline mein apply NAHI kiya. Sudhaare patches
`/tmp` copy par laga kar offline probe chalaya, zero network.

## Mercury rounds aur pakdi kamiyaan

- Round 1: 12,721 token. WP5 quality_gate mockup-block aur WP8 contrast 4.5 sahi. Kamiyaan:
  manifest mein `name/sources` field invent (asal recipe mein category+axes+combo_key hai);
  caption_qa mein prev_end None crash, sparse caption fail, duplicate-word match galat;
  caption_video audio_path hote hue bhi video has_audio maangta (silent intermediate toot-ta);
  song return patch toota, status naam `blocked` invent; validate_audio_signal bakwaas
  (`_run_volumedetect` asal mein tuple return karta hai); thumbnail badge/cta placeholder naam;
  html field `html_artifact` invent (asal `html`); before_after sha poori file memory mein.
- Round 2 (asal code ke saath): 18,992 token. Manifest/thumbnail/before_after behtar, par
  caption_qa import galat module, validate_audio_signal bool return, song `gate_out.alignment_ok`
  invent, _run_thumbnail exact patch nahi. Isliye final patches Mercury draft ko sudhaar kar
  Muse ne copy par splice kiye.

## Asal code par verified sthiti (apply batches ke baad)

Pehle se band, repeat nahi: probe_media/probe_audio volumedetect loud gate; whisper loud-block +
`_clean_words`; `_run_thumbnail` PNG/size/bytes/contrast≥3/safe-zone jaanch; song do MP4 alag
sha + probe; concat loud-audio jaanch.
Bache asal gaps confirm hue: editing/ramtech drawn MOCKUP `quality_gate` pass; before_after
same file/content aur bina-audio silent reel; effect sirf naam chunta hai, manifest nahi;
pacing koi call nahi karta; caption words video se bahar jaanch nahi; song timing estimated
par preview-ready mil sakta tha, `voice=True` daava bina saboot; thumbnail contrast do seema
(4.5 vs 3.0), font missing par tiny default font, badge/cta contrast jaanch nahi, title_box galat.

## Corrected patches — copy par probe PASS (28/28)

1. **WP5** `reel_factory.quality_gate`: editing/ramtech bg_source mein mockup/drawn ho toh
   block — nakli BEFORE/AFTER ya mockup demo preview-ready nahi.
2. **WP5** `clip_engine.before_after_reel(..., require_audio=True)`: same realpath ya same
   sha256 (streaming) reject; bina audio final reel reject. Template caller audio ho tabhi
   require karega (preview template barkarar). Probe: same path/content/audio-bina reject,
   asal jodi+audio render pass.
3. **WP5** `effect_recipe.validate_recipe_manifest(recipe, source_assets)`: recipe_key se
   combo_key milan, source asal non-symlink file lazmi, `applied_effects` manifest wapas.
4. **WP6** `pacing.caption_qa(words, duration, expected_text=None)`: samay jaanch, overlap,
   video-bahar, tez >3.2 shabd/s fail (sparse ok), expected multiset match ≥0.8.
5. **WP6** `whisper_captions.caption_video`: duration hamesha probe, has_audio sirf audio_path
   na ho tab; caption_qa fail = error dict; result mein `caption_qa` + `duration_sec`.
   Probe: silent video + alag audio pass, words bahar error.
6. **WP7** `media_probe.validate_audio_signal(path, min_max_volume_db=-40)`: asal
   `_run_volumedetect` tuple par wrapper, {ok, max/mean, problems}.
7. **WP7** `reel_factory.quality_gate` song: `voice` + `vocal_verified` dono True lazmi.
   `song_video`: `timing_source` estimated/sung-verified, alignment verify bina
   `preview-blocked-quality` (status naam barkarar), `vocal_verified` job se, daava nahi.
8. **WP8** `thumbnail_engine`: font na mile toh raise (tiny default band), badge/cta contrast
   ≥4.5 asal rangon par, title_box (60,170,800,y). Teeno channel A/B render pass.
   `generation_jobs._run_thumbnail`: contrast ≥4.5, font_size≥44 (bool reject), lines 1–3,
   html artifact existence, duplicate variant sha256 reject.

Repo tests patched copy par: `test_framewala_variety` PASS, `test_effect_recipe` PASS,
`test_song_video` PASS print ke baad copy mein `.github/workflows/nightly.yml` na hone se
ruka — patch se sambandh nahi.

## Caller impact — apply se pehle jaancho

- Song ab tab tak preview-ready nahi milega jab tak job mein `vocal_verified` aur
  `lyric_alignment_verified` asal jaanch se True na hon — ye jaan-boojh kar hai, par
  `_run_song`/nightly ko ye flag asal vocal/alignment jaanch se bharne honge, warna
  har gaana blocked rahega. Ye wiring WP7 ka bacha hissa hai, probed nahi.
- Editing/ramtech mockup reel ab quality_gate par rukegi; asal input folder lazmi.
- `before_after_reel` seedha caller bina audio ab raise karega.

## Apply-ready hai ya nahi

Upar wale 8 corrected patches apply-ready hain (copy-probe 28/28), shart: apply workers
saath-saath file badal rahe hon toh apply se pehle asal file dobara padh kar splice karna.
Song vocal/alignment flag wiring abhi design hai, probed nahi.

## Agla hissa

Phase 4 WP9–12: clip/remotion template contract, generation_jobs common gate, nightly
handoff, app status display. Saath mein song vocal/alignment asal jaanch wiring.

Kuch post/deploy/push nahi hua, posting taale band, koi live provider call nahi.
