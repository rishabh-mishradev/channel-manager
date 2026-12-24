# Mercury reel component-novelty wiring draft (15 Dec 2026)

Status: DRAFT ONLY. Asal pipeline apply NAHI kiya (laptop copy chal raha
hai). Posting taale band, koi post/deploy/push/network/secrets nahi.

## Gap (asal code se verify)

Batch15 report ka bacha wiring: "reel ke andar per-line PIL photo +
voiceover/BGM gate".

- `reel_factory.backgrounds()`: snap par `job["photo_manifest"]` set
  hota hai; ramtech/editing par sirf PIL `imgs` list return hoti hai
  (screenshot/before-after cyclic `shots[i % len]`, koi manifest nahi).
  Non-snap cached/hero/borrowed/drawn bhi manifest se bahar.
- `render_with_meta()` return: file/duration_sec/background_source/
  quality/audio/probe/status. `photo_manifest` NAHI, component
  fingerprints NAHI. Voice parts `{samples,duration,peak,spoken}`
  (cache mp3/wav `assets/voice/` mein, path return nahi), bed
  `tmp/bed.wav`, mix `tmp/mix.wav` — finally tmp delete. `audio_meta`
  mein bed/mix/voice path nahi.
- `generation_jobs._run_reel` non-song `_done` meta sirf
  route/duration_sec/probe/variety/snap_plan — components gir jaate hain.
- `_media_audio_novelty_gate` sirf result.file, song_outputs.long,
  result.photo_manifest[].path, result.audio_file jaanchta hai. Reel ke
  andar ki photo/screenshot/before-after/voiceover/BGM repeat gate se
  nikal jaate hain; final video fingerprint text badalne par alag ho
  sakta hai.
- Roles pehle se maujood: media `per_line/hero/screenshot/before/after`,
  audio `voiceover/bgm/final_audio`. `fingerprint_image_pil(img)` aur
  `fingerprint_audio_path(path)` maujood, dono dict return karte hain.

## Mercury rounds (low, max 65536, ek-ek call)

- Round1 29,066 token: disha sahi (component_fingerprints, dedupe,
  BGM seed) par chook — fp ko hex string maana (dedupe key dict
  unhashable crash), `check_and_register` tuple + `state.rollback()`
  invent, `self/bg_images/bg_paths/tmp_dir` invent, "hero" kind invent,
  editing alternating before/after (asal composite
  `_before_after_image`), photo_manifest shape invent.
- Corrected round 16,178 token: asal dict contract/anchors diye gaye.
  Final design neeche Muse splice hai, Mercury dhaanche par.

## Final design (apply-ready draft, sharton ke saath)

1. `render_with_meta`: tmp delete se PEHLE component fingerprints banao
   aur return mein `component_fingerprints: [{fp, role, source}]` +
   `photo_manifest` (snap wala asal shape barkarar) jodo.
   - bg PIL images: `fingerprint_image_pil(bgs[i])`; role snap=
     `per_line`, ramtech=`screenshot`, editing=`before` nahi —
     composite hai isliye `per_line` (before/after role tabhi jab
     alag-alag source image fingerprint ho; composite par jhootha
     role nahi). Hero/borrowed fallback par role `hero` sirf jab
     bg_source hero kahe, warna `per_line`.
   - voiceover: voice parts ke samples jod kar tmp mein combined wav
     (asal sample rate synth_voice se confirm karna apply par —
     NOT VERIFIED), `fingerprint_audio_path`, role `voiceover`.
   - BGM: `tmp/bed.wav` fingerprint role `bgm` (neeche faisla).
   - Fingerprint blocked/malformed = fail-closed
     `preview-blocked-quality`, chup pass nahi.
   - Same-job dedupe canonical JSON key `(role, json.dumps(fp,
     sort_keys=True))` par — cyclic screenshot self-block nahi.
2. `_run_reel` non-song `_done` meta mein `photo_manifest` +
   `component_fingerprints` propagate.
3. `_media_audio_novelty_gate`: component loop jodo — image fp
   `media_novelty.check_and_register`, audio fp
   `audio_novelty.check_and_register`, asal dict contract
   `{ok,status,wajah}`; malformed component fail-closed; blocked par
   snapshot rollback barkarar, waiting par reservation barkarar.
4. BGM faisla (imaandaar): `make_music_bed` chord progression
   kind-wise fixed hai, isliye wahi bed dusre job mein role `bgm` par
   rukega (probe se sabit). Sakht gate lagane se pehle bed mein
   job-seed variation lazmi hai (`make_music_bed(..., seed=None)`
   default purane caller na tode; seed se chord order/envelope
   badle). Tab tak bgm component sirf register+report, block nahi —
   ye seema owner ko batani hogi, jhootha no-repeat daava nahi.
   Seed variation ke baad bgm bhi sakht gate par.
5. Voiceover cache faisla: wahi line dusre job mein cache se wahi
   awaaz layegi aur voiceover gate use rokega — ye no-repeat niyam
   se sahi hai; script novelty pehle hi wahi line rokta hai, ye
   dusri suraksha hai. Apply par owner ko batana hai.

## Jaanch (offline, asal run)

`/tmp` probe asal `media_novelty`/`audio_novelty` import karke,
network guard ke saath: **12/12 PASS** — image fp, cyclic same-job
dedupe, cross-job screenshot blocked, snapshot rollback, alag
screenshot ok, audio fp, voiceover pehla ok, voiceover repeat
blocked/waiting, alag voiceover ok, malformed fail-closed, fp gayab
fail-closed, same BGM dusra job rukta hai.

Seema: probe gate-logic ka hai, asal `render_with_meta` splice ka
nahi. Voice sample-rate, bed seed variation ki asal synthesis,
threshold calibration NOT VERIFIED.

## Apply order / rollback

1. `make_music_bed` seed variation (default None) + test.
2. `reel_factory` component fingerprints return.
3. `generation_jobs` propagation + gate component loop.
4. Poori offline suite; bgm sakht gate seed ke baad hi.
Rollback ulta kram: gate loop hatao, phir propagation, phir
fingerprints — registry entries barkarar, delete nahi.

Agla gap: bed seed-variation ka asal synthesis patch, ya agla
untouched gap.
