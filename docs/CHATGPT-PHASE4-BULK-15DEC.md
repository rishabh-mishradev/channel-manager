# ChatGPT Phase 4 Bulk Assignment — 15 Dec 2026

Source: ChatGPT nayi Think-mode chat https://chatgpt.com/c/6b20d825-9598-83ec-92eb-86f80bda7a6b
Think mode pehle active/pressed verify karke prompt bheja gaya, jawab ek hi baar mein aaya (Worked for 3m 28s), CONTINUE nahi laga. Ant mein [PHASE4 BULK COMPLETE].

---

Mercury ke liye Phase 4 ka assignment current GitHub main inspect karke taiyaar kiya hai. Ismein existing renderer ke actual gaps, exact integration functions aur proposed implementation/test files alag rakhe hain. Koi repository file change, test execution, upload ya deployment nahi kiya gaya.

PHASE 4 — CREATIVE ENGINES & RENDERERS
Complete Bulk Implementation Assignment — Mercury

Project: Channel Manager
Channels: SnapBakchod, RamTech Labs, FrameWala
Repository: https://github.com/rishabh-mishradev/channel-manager

## 1. Baseline and assignment scope

Current inspected baseline:

- Branch: main
- SHA: 1896f9902602930a19cdef396c4ebeb4d7dea708
- Repository: Public
- Audit mode: Read-only

This assignment builds on the existing creative engines, rendering pipeline and Phase 3 canonical novelty work. Do not repeat the earlier apply batches.

Important distinction: Phase 3 implementation and integration are not independently verified as complete by this inspection. Phase 4 must consume Phase 3's actual canonical novelty API when available, and otherwise fail closed instead of bypassing it.

Mission: Har channel ke liye actual, differentiated creative output generate ho, correct audio/video render ho, aur READY sirf tab mile jab real artifact pass kare.

A renderer returning an MP4 file is not proof that it produced a good reel.

## 2. Current-state audit: verified findings

These are existing repository files and functions verified on the inspected main.

- pipeline/reel_factory.py — script_lines, line_prompt, backgrounds, synth_voice, make_music_bed, quality_gate, render_with_meta
- pipeline/snap_engine.py — pick_plan, signatures, append_history
- pipeline/real_photo_rules.py — banned_style_in, validate_real_photo_prompt, ensure_real_photo_prompt
- pipeline/gen_images.py — cloudflare, zhipu, pollinations, ovh, generate
- pipeline/ramtech_p0.py — gate, privacy_scan, mask_text
- pipeline/broll_mockup.py — phone_mockup, browser_mockup, fallback_card, resolve_broll
- pipeline/framewala_variety.py — pick_next, combo_key
- pipeline/effect_recipe.py — pick_recipe, record_snapshot, append_history
- pipeline/channel_formats.py — check_format, editing_before_after, ramtech_demo_reel
- pipeline/pacing.py — analyze_pacing, check_image_repetition
- pipeline/whisper_captions.py — transcribe_words, _clean_words, caption_video
- pipeline/song_video.py — render_song_outputs, _render_one
- pipeline/thumbnail_engine.py — thumbnail_html, render_thumbnail, ab_variants
- pipeline/clip_engine.py — concat_clips, before_after_reel, hook_card, render_template, template_status
- pipeline/media_probe.py — probe_media, probe_audio
- pipeline/remotion_render.py — status, render
- pipeline/generation_jobs.py — _run_song, _run_image, _run_thumbnail, _run_reel, _run_template, run_job, run_queued_jobs
- pipeline/nightly_run.py — _nightly_thumbnails, ensure_song_reel_job, ensure_reel_job, run

Existing supporting files include:

- pipeline/edge_tts_tunnel.py
- pipeline/brand_bible.py
- pipeline/safe_zones.py
- pipeline/asset_registry.py
- pipeline/dynamic_prompt_engine.py
- pipeline/guardrails.py
- pipeline/make_shayari_v5.py, make_shayari_v7.py, make_shayari_v8.py
- pipeline/make_snapbakchod_comedy_sample.py
- pipeline/make_editing_reel_week1.py
- pipeline/make_ramtech_week1.py
- pipeline/remotion_render.py
- remotion/src/HookCard.tsx, WordCaption.tsx, BeforeAfter.tsx, Root.tsx

The following are confirmed defects or gaps:

### A. Snap engine integration

run_queued_jobs() places snap_history on run_item, but _run_reel() creates a new renderer job without passing that history through. script_lines() therefore may receive no Snap history.

Also, the Snap plan created within script_lines() is not reliably returned through the renderer result. Consequently the later append_history() call may not receive the generated plan.

### B. Photo pipeline

reel_factory.backgrounds() attempts per-line images but can fall back to cached hero images, borrowed images or drawn fallbacks when a line image is unavailable.

gen_images.generate() iterates over all routes, including Pollinations and OVH. Those routes are not in PHOTO_QUALITY_ROUTES, despite being reachable through the general generator.

Cloudflare's Klein-to-Schnell fallback can also change the requested image dimensions.

The existing quality gate relies partly on route labels and image detail. It does not independently establish image provenance.

### C. Voice and audio

VOICE_PROFILES contains profiles for Shayari and Bakchodi, but quality_gate() explicitly requires a voice for Shayari and does not enforce the same condition for comedy.

media_probe.probe_media() requires an AAC audio stream but does not measure whether the audio is actually audible.

probe_audio() checks codec, size and duration, not actual non-silent content or audible vocals.

### D. RamTech and FrameWala

quality_gate() can accept drawn RamTech and editing scenes. Existing tests explicitly expect drawn scenes to pass.

The queued RamTech P0 gate provides protection, but the same concept/mockup rules must apply to every generation route, not only run_queued_jobs().

### E. Templates

clip_engine.hook_card(), some concat_clips() paths and channel_formats.ramtech_demo_reel() can produce video without audio.

generation_jobs._run_template() relies on _done() file validation without applying the complete strict MP4/audio acceptance.

### F. Thumbnail

thumbnail_engine.render_thumbnail() returns contrast and safe-zone information, but _run_thumbnail() does not consistently reject outputs whose returned checks fail.

### G. Remotion

The repository contains three Remotion compositions, but actual real render proof is NOT VERIFIED. Existing dry-run/status checks are not a rendered MP4.

### H. Tests

Existing test files include test_reel_factory.py, test_real_photo_rules.py, test_snap_engine.py, test_song_two_mp4.py, test_framewala_variety.py, test_working_reel_proof.py, test_edge_tts_runner.py and test_backend_def.py.

Some are behavioural tests; some use mocked outputs or synthetic media. Their presence is not proof of real creative quality.

Tests were NOT RUN as part of this audit.

## 3. Target architecture

Implement one creative pipeline with separate channel engines and shared renderer/quality services.

```
Candidate
   |
   v
Phase 3 canonical novelty reservation
   |
   v
Channel creative engine
   |
   +-- Snap: Shayari
   +-- Snap: Comedy
   +-- Snap: Song
   +-- RamTech: Real demo
   +-- FrameWala: Editing
   |
   v
Structured creative manifest
   |
   v
Visual / audio generation
   |
   v
Renderer
   |
   v
Independent artifact QA
   |
   +-- PASS -> READY / owner approval pending
   +-- FAIL -> BLOCKED / QA_FAILED / HOLD
   +-- QUOTA -> WAIT
```

All creative engines must produce a common structured result:

creative_id, job_id, channel, creative_type, engine, engine_version, script, visual_manifest, audio_manifest, metadata, source_asset_ids, novelty_reservation_id, lifecycle_status, warnings, errors

The precise final schema must align with Phase 3's verified API, not a second independent ledger.

## 4. SnapBakchod — three distinct creative engines

### 4.1 Shayari engine

Primary target: original Hindi/Hinglish shayari with emotion, coherent narration and matching visual scenes.

Use: pipeline/snap_engine.py, pipeline/reel_factory.py, pipeline/dynamic_prompt_engine.py, pipeline/real_photo_rules.py, pipeline/edge_tts_tunnel.py

Requirements:

1. Original script with a coherent emotional progression.
2. Hook must connect naturally with the shayari.
3. Preserve Rishabh's exact display spelling.
4. Spoken pronunciation text must be a separate field.
5. Do not silently correct the author's written lyrics.
6. Every line must have its own distinct visual scene.
7. No repeated hero image as a substitute for missing line images.
8. Soft Hindi voice profile; current Swara settings are an initial reference, not an unquestionable quality proof.
9. Each complete misra should be spoken naturally in one breath.
10. Keep a deliberate pause between misras. Existing 0.75-second pause is a starting reference.
11. Music bed must remain below the narration.
12. Actual voice must pass audio checks before READY.

The existing Shayari screen-text versus spoken-text separation must be preserved.

### 4.2 Comedy engine

Use the existing comedy categories from snap_engine.py: Student life, Hostel, Exam panic, Friends/bakchodi, Family situations, Money tension, Phone addiction, Teacher-related situations.

Requirements:

1. Build a real joke structure: setup, escalation, punchline.
2. Avoid repeatedly using the same hook, dialogue structure or final punchline.
3. Use scene changes tied to the comedy beat.
4. Preserve Hindi conversational timing.
5. Use appropriately timed pauses and short comedic sound cues.
6. Use Madhur's current profile as an initial TTS reference, subject to actual listening tests.
7. Comedy must not silently fall back to music-only output.
8. Dialogue must be intelligible and captions must match spoken words.
9. Avoid falsely portraying a real person's identity or imitating a real individual's voice without authorization.

The current animation_2d and two_character plan axes are not reliably connected to the actual renderer.

Resolve this deliberately. Under the current strict real-life visual policy, AI cartoons, illustrations and drawn stand-ins must not receive READY unless the owner explicitly changes that policy.

### 4.3 Song engine

Use: reel_factory.ace_payload(), reel_factory.ace_submit(), generation_jobs._run_song(), song_video.render_song_outputs()

Requirements:

1. Use only the job's own approved lyrics.
2. Do not silently reuse old song lyrics when a new job has no lyrics.
3. Preserve lyric spelling.
4. Use separate pronunciation/transliteration metadata for singing where required.
5. Validate the actual returned audio, not just route status.
6. A music-bed generated from chords is not a song.
7. A spoken TTS track is not a sung vocal performance.
8. No READY status if the result is only an instrumental or silent file when sung vocals are required.
9. Save actual song audio SHA-256 and duration.
10. Song teaser must be a linked derivative of the full-song master.

The existing two-output design remains: Long 1920 × 1080, 16:9; Teaser 1080 × 1920, 9:16, maximum approximately 30 seconds.

One output passing does not make the other output valid.

## 5. RamTech Labs — real demo and concept/mockup separation

Use: pipeline/ramtech_p0.py; pipeline/reel_factory.py: ramtech_scene, backgrounds; pipeline/broll_mockup.py: phone_mockup, browser_mockup; pipeline/channel_formats.py: ramtech_demo_reel; pipeline/generation_jobs.py: _run_reel, run_queued_jobs

Two distinct paths are mandatory.

REAL_DEMO — Accept only actual, owner-authorized software evidence: real application screenshots, real screen recordings, real UI navigation, actual input/output results, real workflow demonstrations. The editing/render engine may put actual screenshots into phone or browser frames, add highlights, zooms, captions and transitions. It must not fabricate actual customer records, dashboard metrics, sales, payments, transactions or software features.

CONCEPT / MOCKUP — A phone mockup, browser frame or generated conceptual scene can be rendered as a design preview. But its status must be CONCEPT / HOLD / NOT_REAL_DEMO. It must never become a real demo merely because an MP4 exists.

Mandatory rules:

1. Privacy scan before storing or rendering sensitive content.
2. Mask PII in screenshots and video frames.
3. Preserve source screenshots separately.
4. Verify any masking on the actual rendered output.
5. No false 72-hour claims.
6. No fake testimonials, business results or product features.
7. Real demo gate must apply to direct calls as well as queued jobs.
8. Missing real footage = HOLD, not an invented demo.

A missing screenshot must not trigger a drawn substitute and receive READY.

## 6. FrameWala — actual editing engines

Use: pipeline/framewala_variety.py, pipeline/effect_recipe.py, pipeline/reel_factory.py: editing_scene, _before_after_image, backgrounds, pipeline/clip_engine.py, pipeline/channel_formats.py, pipeline/broll_mockup.py, pipeline/safe_zones.py

FrameWala must become an actual editing pipeline, not merely an engine that selects a style name.

Implement the following editing capabilities where the required input asset exists: Before/After (real original and edited media, correctly labelled), Color Grade (actual color adjustment and side-by-side proof), Portrait Edit (actual crop, exposure, tone and permitted retouching), Wedding Cinematic (real footage, pacing, transitions and color treatment), Haldi Edit (real footage, color treatment and beat-synchronised cuts), Lyric Typography (actual footage/image plus synchronized text), VN Template (reproducible edit recipe applied to supplied media), Flash/Beat Cut (actual cut points following verified audio timing), Transition Engine (real source clips with a measurable rendered transition), Motion/Mask Engine (actual media manipulation, not a fake generated example).

Important:

- Never invent a BEFORE image or an AFTER image.
- Personal photos/videos require appropriate owner permission.
- Every effect recipe must point to the actual source asset.
- Preserve originals.
- Do not treat pencil_art or animation_2d style labels as permission to generate painterly/cartoon output. If retained, their rendering must comply with owner-approved policy and use authorized actual input.
- If a style cannot be executed, report the reason instead of pretending it was applied.

framewala_variety.pick_next() and effect_recipe.pick_recipe() currently select recipes; they must lead to actual renderer operations.

A selected effect that was not actually applied must not appear in the successful render manifest.

## 7. Per-line real-photo visual pipeline

This is a strict requirement for SnapBakchod photo-based reels, especially Shayari and Song.

Use: pipeline/real_photo_rules.py, pipeline/gen_images.py, pipeline/reel_factory.py: LINE_SCENES, line_prompt, backgrounds, pipeline/generation_jobs.py: _run_image, _run_reel

Required behaviour:

1. Every line gets its own scene prompt.
2. Each prompt is meaningfully different.
3. A four-line job must produce four separate usable photographs.
4. Longer scripts must not silently repeat a four-prompt list using modulo indexing.
5. Use unique deterministic job/line identities for caches.
6. Cache metadata must record provider, model, dimensions, route status and image SHA.
7. Every returned image must be decoded and inspected.
8. Invalid HTML/error responses must never be cached as JPEG.
9. No stock photo for Snap.
10. No painting, painterly, watercolor, oil painting, illustration, anime, cartoon, CGI, 3D render, digital art or sketch.
11. No borrowed hero photo as a substitute for a missing line photograph.
12. No route-unknown cached image receiving READY.
13. If a line image is unavailable, the creative waits.

Provider correction: gen_images.generate() must no longer silently fall through to Pollinations or OVH for photo-quality production. The production photograph route must use only explicitly approved, configured, verified real-photo-quality routes. The existing Cloudflare Klein-to-Schnell fallback must also validate output geometry. A square substitute must not silently pass a portrait requirement.

Pixel-detail metrics alone cannot establish that a photograph looks genuine. Maintain provenance and use owner review for visual quality.

RamTech screenshots and FrameWala input footage must follow their own source-specific pipelines; do not force them through a photograph-generation route.

## 8. Voice, audio, captions and pacing

### 8.1 Voice engine

Use reel_factory.synth_voice(), validate_voice_profile(), validate_voice_part() and mix_voice_and_bed().

Requirements: validate provider availability before starting; verify generated audio bytes; reject truncated or nearly silent TTS; keep the voice profile and exact pronunciation input in the render manifest; keep voice timing tied to actual audio durations; no fallback to only a music bed when voice is required; do not represent a provider failure as a successful TTS result.

Shayari and comedy both require their intended narration to be present and intelligible. If Edge TTS is unavailable or its usage terms/availability cannot be verified, use WAIT/BLOCKED. Do not silently downgrade the reel.

### 8.2 Audio mixing

Create one shared audio-quality layer for every renderer. Check: sample rate, channels, RMS/loudness, true peak/clipping, continuous silence, audio duration versus video duration, audible signal in the expected speaking/music segments, correct voice/music balance, correct fade-in/fade-out. Suggested operational targets should be centrally configurable and calibrated against accepted samples, not copied as unverified magic numbers.

### 8.3 Caption pipeline

Use pipeline/whisper_captions.py: _clean_words(), transcribe_words(), caption_video().

Requirements: use actual audio-derived word timestamps; remove overlaps and incorrect timestamps; do not invent timing when transcription fails; match lyrics or narration to the actual spoken/sung words; preserve Hindi Devanagari and Roman spelling where authored; check caption readability and safe zones; ensure a caption never claims words were spoken when they were not; song lyrics need actual lyric alignment or verified timing, not merely evenly splitting audio across lines.

pipeline/pacing.py must become part of actual render QA: analyze_pacing(), check_image_repetition(). It must check the rendered shot manifest, not just an arbitrary planned shot list. Evaluate hook movement, scene duration, repeated visuals and words per second. A pacing score is advisory; it must not override missing voice, bad visuals or failed audio.

## 9. Unified renderer contracts

All renderers must produce an actual artifact and a structured manifest.

### 9.1 Reel renderer

Primary file: pipeline/reel_factory.py, especially render_with_meta(). Required: 1080 × 1920, H.264, YUV420P, 24–60 FPS, AAC audio, correct duration, no missing or silent audio, real visual sources as required by channel, correct word timing, safe-zone compliance, no incomplete temporary output promoted to READY. Use temporary output files and atomic replacement only after successful validation.

### 9.2 Song renderer

Primary file: pipeline/song_video.py. Keep the two distinct outputs, separate SHA-256, correct dimensions and separate ffprobe checks. Additionally: validate actual source MP3; check audio is non-silent; verify the output carries the correct song; verify teaser timing against the actual first portion of the full song; ensure both outputs reference the same song master; preserve separate asset identities.

### 9.3 Thumbnail renderer

Primary file: pipeline/thumbnail_engine.py. Maintain 1280 × 720. A/B/C outputs must each have correct dimensions, valid PNG decoding, valid font rendering, text-fit validation, sufficient text/background contrast, safe-zone compliance, no accidental clipping or cropped words. _run_thumbnail() must enforce the engine's returned quality results, not simply select C or A and call _done(). For RamTech and FrameWala, use the actual permitted screenshot/footage when an image background is necessary. Do not fabricate product evidence or an editing example.

### 9.4 FFmpeg templates

Use pipeline/clip_engine.py: ken_burns, before_after, hook_card, concat, word_caption, loudnorm, ramtech_demo, remotion. Templates that currently emit silent video need an explicit audio policy. If the final output must contain sound: mix a supplied authorized soundtrack or audio source, validate audio, reject output with missing or silent required audio. A silent intermediate composition is permitted only as an intermediate, not as a final READY reel.

### 9.5 Remotion

Existing compositions: HookCard, WordCaption, BeforeAfter. Existing renderer: pipeline/remotion_render.py. FFmpeg remains the primary dependable renderer. Remotion is optional and must remain disabled unless a real render is proven in the actual runtime. Do not run npm install automatically during generation. A dry-run is not a successful render.

## 10. Silent-audio defect — highest-priority quality correction

media_probe.probe_media() currently checks for an AAC audio stream, but that does not establish audible sound. Implement a separate waveform-based audio validation function. Suggested contract: validate_audio_signal(path, expected_audio_type, minimum_active_ratio, maximum_silence, expected_segments). Exact thresholds must be calibrated against known-good real samples.

Mandatory cases: MP4 with no audio stream — BLOCK; AAC stream containing zero samples — BLOCK; entirely silent AAC — BLOCK; corrupt/undecodable audio — BLOCK; audio shorter than required video — BLOCK; severe clipping — BLOCK; Shayari without spoken voice — BLOCK; comedy without required narration — BLOCK; song with instrumental-only output when vocals are required — BLOCK; proper speech/music mix — eligible after all other gates.

For voice-based reels, the system must verify that expected speech segments actually contain audible signal. For songs, verify that actual sung vocals and expected lyrics exist. A sine-wave test tone must never make a production artifact READY.

## 11. Artifact manifest and READY conditions

Every renderer must return: artifact_id, creative_id, job_id, channel, engine_name, engine_version, source_asset_ids, visual_route, audio_route, renderer, renderer_version, file_path, sha256, mime_type, width, height, duration, video_codec, audio_codec, frame_rate, audio_analysis, caption_analysis, quality_checks, warnings, errors, created_at.

Statuses must distinguish: QUEUED, RUNNING, WAITING_FOR_FREE_QUOTA, WAITING_FOR_FREE_GPU, RENDERED, QA_FAILED, BLOCKED, CONCEPT_HOLD, READY.

READY requires all applicable checks to pass. A successful FFmpeg exit code, nonzero file size or ffprobe audio-stream count alone is insufficient.

## 12. Phase 3 novelty, privacy and approval integration

This is a dependency, not permission to create a new Phase 4 ledger.

Novelty: use Phase 3's actual canonical fingerprint and reservation interface; reserve before expensive generation; pass the same creative/master identity through engine and renderer; record the resulting actual assets against the same creative identity; treat song teaser and long song as derivatives of one master; never use snapHistory, framewalaHistory or other local arrays as independent novelty authorities; if the Phase 3 service or persistence is unavailable, BLOCK/HOLD; no renderer may bypass the canonical gate by calling a lower-level function directly.

Privacy: RamTech privacy scanning applies to every generation path; mask sensitive information before screenshots, recordings or captions enter logs, manifests or render output; never store raw secrets or unnecessary customer identifiers in debug output; keep originals separate from masked preview assets; unclear rights/consent means HOLD.

Approval: generation does not mean approval; READY does not mean publishing permission; media or metadata changes invalidate the relevant approval fingerprint; every destination keeps its own owner approval; never let a renderer update posting permissions.

## 13. Free-provider routing and WAIT behaviour

Cost policy is strict: ₹0/free only, no card, no paid API, no paid fallback, no hidden billing dependency, no provider trial requiring a payment method.

Potential existing routes to audit:

- Local rendering — FFmpeg/Pillow — Primary dependable free renderer
- Image generation — Cloudflare FLUX — Use only verified eligible route/quota
- Image generation — Zhipu CogView — Use only after actual free terms and account availability are verified
- Image fallback — Pollinations/OVH — Do not use as automatic photo-quality production routes
- Song generation — ACE/Hugging Face — Explicit quota and route status
- Song generation — Kaggle API — Independently verify eligibility, free capacity and account policy
- Voice — Edge TTS tunnel — Verify availability/usage conditions, else WAIT
- Captions — Groq Whisper/local faster-whisper — Verify free quota or local installation; no paid substitution
- Motion graphics — Remotion — Optional; license and actual render status NOT VERIFIED

Provider quota and current plan terms are NOT VERIFIED by this repository inspection.

Implement a common provider result contract: provider, model, availability, quota_status, free_tier_verified, card_required, estimated_cost, retry_after, error_code, last_checked_at.

Before selecting a provider, verify it is permitted for this project. If quota is exhausted: WAITING_FOR_FREE_QUOTA. If free GPU access is unavailable: WAITING_FOR_FREE_GPU. If a provider's cost, card requirement or free eligibility is unknown: PROVIDER_ELIGIBILITY_UNVERIFIED. No paid substitution or indefinite retry loop. Do not repeatedly call a route already known to be unavailable. Retry only under a safe, explicit cooldown/backoff policy. Keep local FFmpeg rendering available when it has all required real input assets. Do not invent imagery or audio merely because a provider is unavailable.

## 14. Exact implementation work packages

Mercury must inspect and implement in this order:

1. snap_engine.py, reel_factory.script_lines() — Snap plan/history correctly reaches render and returns to orchestrator
2. real_photo_rules.py, gen_images.py, reel_factory.line_prompt(), backgrounds() — Strict per-line photo-source enforcement
3. reel_factory.synth_voice(), quality_gate(), render_with_meta() — Voice and audio enforcement
4. ramtech_p0.py, broll_mockup.py, channel_formats.py — Real-demo versus concept lifecycle protection
5. framewala_variety.py, effect_recipe.py, clip_engine.py — Actual effect application and source validation
6. whisper_captions.py, pacing.py — Real timestamps, pacing and caption QA
7. song_video.py, media_probe.py — Full-song/teaser and audio acceptance
8. thumbnail_engine.py, generation_jobs._run_thumbnail() — Thumbnail quality enforcement
9. clip_engine.py, remotion_render.py, _run_template() — Common template render/QA contract
10. generation_jobs.py, run_queued_jobs() — Common gate and result propagation
11. nightly_run.py — Correct state/result handoff, quota waits and no hidden side effects
12. app.js, deploy/app.js — Truthful renderer/generation status display, if required

Suggested new modules, only if existing conventions do not provide an equivalent: pipeline/creative_contracts.py, pipeline/audio_quality.py, pipeline/visual_quality.py, pipeline/render_manifest.py. Do not create duplicate modules or competing registries simply to match these suggested names.

## 15. Offline tests and fault injection

All routine tests must run with local fixtures and mocks. No external image API, ACE, Groq, TTS, publishing or cloud upload call in the offline suite.

Snap tests: Shayari with exact Roman display text and separate spoken text; distinct image prompt for every line; more than four lines; no borrowed hero fallback; comedy setup/punchline timing; voice required on both Shayari and comedy; song output must distinguish actual vocal from instrumental; correct Snap history/novelty data propagation.

RamTech tests: real screenshot path; real screen recording path; mockup-only remains CONCEPT/HOLD; missing screenshot remains HOLD; PII detection and actual masking; masked output does not reveal sensitive sample data; direct renderer invocation cannot bypass RamTech P0.

FrameWala tests: actual raw/edited image pairs; actual raw/edited video; no fake BEFORE/AFTER; effects are visible in the rendered output; unsupported/missing source input blocks correctly; recipe history and Phase 3 canonical identity work together.

Photo tests: painting/anime/cartoon/illustration/CGI and stock prompt rejection; one unique photo per line; unknown route is rejected; invalid JPEG, PNG and HTML responses are rejected; square fallback cannot pass a portrait requirement; missing photo returns WAIT/BLOCK, not drawn image; source/provenance survives caching.

Audio tests: truly silent WAV/MP3; near-silent signal; clipped signal; single-channel and stereo media; speech with music; music without speech; instrumental song without vocals; corrupt audio file; voice timestamps beyond the end of the track; captions with wrong words; audio shorter than video.

Renderer tests: actual FFmpeg render using lawful offline fixtures; MP4 with video only; MP4 with audio only; wrong aspect ratio; wrong codec; unsupported pixel format; missing font; Hindi text clipping; output crash during segment rendering; interrupted temporary file; Remotion disabled/dry-run; Remotion rendering error; invalid template name or properties; thumbnail contrast/safe-zone failure.

Fault injection: FFmpeg missing; FFprobe missing; process timeout; disk full/write failure; incomplete image download; corrupt cache; provider HTTP 401/403/402/429/500; quota unknown; provider route unavailable; TTS timeout; Whisper timeout; missing input media; invalid Phase 3 reservation; novelty CAS conflict; RamTech privacy failure; asset SHA calculation failure; crash after render but before state persistence. Each injected failure must produce a truthful BLOCKED/HOLD/WAIT result and preserve recoverable files where possible.

## 16. Acceptance gates

Phase 4 will not be accepted on the basis of source-code checks alone.

- P4-A — Complete engine/caller audit
- P4-B — Snap Shayari and comedy actual render
- P4-C — Real song audio and both MP4 outputs
- P4-D — Per-line image provenance and no banned fallback
- P4-E — RamTech genuine demo versus mockup HOLD
- P4-F — FrameWala actual input-to-edit output
- P4-G — Voice and audio waveform validation
- P4-H — Captions and timing validation
- P4-I — Thumbnail format and safe-zone verification
- P4-J — Template renderer validation
- P4-K — Phase 3 novelty, privacy and lifecycle integration
- P4-L — Provider quota/₹0 routing behaviour
- P4-M — Full offline regression and fault-injection suite
- P4-N — Exact-SHA CI proof
- P4-O — Real-artifact and approval eligibility verification

Mandatory real-artifact proof: a representative artifact per applicable engine must demonstrate actual decoded MP4, correct dimensions and codecs, correct audio stream and audible audio signal, no silence or unacceptable clipping, correct duration, actual image/footage content, actual SHA-256, correct manifest, correct Phase 3 identity and reservation linkage.

For the full song, independently validate: actual MP3 playback, expected sung lyrics, actual long MP4 playback, actual teaser MP4 playback, different asset hashes, correct shared song-master identity.

A synthetic tone, placeholder image or mock uploader is only a unit-test fixture. The actual application Approval player must ultimately play the real artifact. Under this assignment, Mercury does not deploy the application or publish the media.

## 17. Rollback

Before changing the renderer pipeline: preserve current baseline SHA and the previous working files; keep the existing local output artifacts; preserve all asset manifests and hashes; use additive changes rather than destructive rewrites; keep new channel engines behind an explicit selection/configuration boundary; preserve existing valid approval metadata; do not invalidate unrelated historical creative records.

Rollback tests must cover: new renderer disabled; FFmpeg unavailable; TTS unavailable; image provider unavailable; Phase 3 service unavailable; invalid output from a new renderer; old application reading a new renderer result; new application reading legacy artifact metadata. On failure, return to a safe blocked state. Never turn off the existing novelty, privacy or owner-approval gates to make rendering appear successful.

## 18. DO NOT TOUCH / NEVER DO

- Billing — No paid service, card or paid fallback
- Credentials — Never request, print, expose or commit secrets
- Madhav — Never touch Madhav's accounts, keys or credentials
- Git — No push, merge, rebase main, force-push or history rewrite
- Deployment — No Cloudflare Pages deployment
- Media storage — No live cloud upload or production storage write
- Publishing — No YouTube/Instagram upload or publish
- Scheduling — No real schedule creation or execution
- Replies — No real comment/DM transmission
- Posting control — Keep POSTING_ENABLED=false
- Date lock — No posting before 17 December 2026 IST; 16 December remains blocked
- Final approval — Even after 17 December, only Rishabh's explicit final OK
- Destination — Separate owner approval for every destination
- Creative authenticity — No fake photo, fake demo, fake BEFORE/AFTER or fake vocals
- Privacy — No unmasked RamTech customer information
- Acceptance — No READY from merely checking file existence or stream presence

Mercury is authorised for audit, implementation proposals, local code/test work and evidence creation only within the limits given by Rishabh. Muse independently verifies Mercury's work. Rishabh retains owner-level authorization. No live provider calls or cloud uploads should be used to produce a passing offline test. A separately authorized real-provider smoke test, if ever needed, must remain unpublished and must not become a publishing or deployment operation.

## 19. Mercury final report format

Mercury must return one consolidated report:

PHASE 4 — FINAL IMPLEMENTATION REPORT

A. Baseline — Starting SHA; Final implementation SHA; Files changed; Files added; Current branch; Repository status
B. Audit — Exact creative engines; Exact renderer paths; Confirmed defects; NOT VERIFIED findings
C. SnapBakchod — Shayari; Comedy; Song; Voice; Photos; Actual outputs
D. RamTech Labs — Real-demo engine; Mockup HOLD; Privacy validation; Actual outputs
E. FrameWala — Editing styles; Actual transformations; Before/After; Source-asset verification
F. Renderers — Reel; Full song; Teaser; Thumbnail; FFmpeg templates; Remotion; Audio acceptance; Caption alignment
G. Phase 3 integration — Novelty reservation; Lifecycle; Fingerprint/asset linkage; Privacy; Approval invalidation; Remaining dependencies
H. Providers — Each verified free provider; Card requirement; Quota status; Rate limits; WAIT behaviour; NOT VERIFIED providers
I. Test evidence — Total tests; Passed; Failed; Skipped; Audio fault injection; Visual fault injection; Renderer tests; Network-zero proof; Posting-network-zero proof
J. Real artifacts — File names; Dimensions; Codecs; Durations; Audio analysis; Actual MP3 playback; Actual MP4 playback; SHA-256; Approval-player status
K. CI — Exact SHA; Workflow/run identifiers; Job results; Missing evidence
L. Safety — Posting enabled: MUST REMAIN FALSE; Cloud upload: NOT EXECUTED; Deployment: NOT EXECUTED; Madhav credentials: UNTOUCHED; Paid fallback: NONE; Secrets exposed: NONE
M. Final verdict — ACCEPTED / NOT ACCEPTED / PARTIAL; Failed gates; Outstanding defects; NOT VERIFIED items; Next required owner authorization

## 20. Execution order

Mercury should complete this assignment in one consolidated workstream, in the order of the acceptance gates above. It must not wait for repeated CONTINUE instructions for ordinary implementation steps. Any architectural blocker must be documented with evidence and a smallest safe alternative.

Final rule: Actual creative quality, genuine photographs, audible voice/song, decoded MP4s and correct lifecycle evidence matter. Code existence alone is not completion.

Phase 4 implementation completion must not automatically unlock autonomous nightly production, Phase 5, deployment, scheduling or publishing.

[PHASE4 BULK COMPLETE]
