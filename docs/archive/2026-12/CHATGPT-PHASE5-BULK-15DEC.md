# ChatGPT Phase 5 Bulk Assignment — 15 Dec 2026

Source: ChatGPT nayi Think-mode chat https://chatgpt.com/c/6b20d825-9598-83ec-92eb-86f80bda7a6b
Think mode pehle active/pressed verify karke prompt bheja gaya, jawab ek hi baar mein aaya (Worked for 2m 26s), CONTINUE nahi laga. Ant mein [PHASE5 BULK COMPLETE].

---

Current main ko dobara inspect kiya hai. Phase 5 mein sabse important baat hogi: har hafte Rishabh ke original lyrics par ek genuine sung full song bane, usi master se long video aur teaser nikle, aur silent/instrumental/TTS output kabhi READY na bane.

Verified repository baseline: Branch main; Commit 1896f9902602930a19cdef396c4ebeb4d7dea708; Repository files 225; Audit type Read-only. Phase 4 ka final implementation/merge is current SHA par NOT VERIFIED. Mercury must re-check the baseline before implementation.

# PHASE 5 — SONG FACTORY
## Complete Bulk Implementation Assignment for Mercury

Project: Channel Manager. Primary channel: SnapBakchod. Production target: One original full song per IST week. Primary author: Rishabh. Repository: https://github.com/rishabh-mishradev/channel-manager. Inspected baseline: 1896f9902602930a19cdef396c4ebeb4d7dea708.

## 1. Mission and completion definition

Build a complete Song Factory capable of independently managing: (1) receive Rishabh's original lyrics; (2) validate ownership, completeness and originality; (3) prepare singing pronunciation without changing display spelling; (4) create an ACE-Step generation job; (5) select an eligible free generation provider; (6) generate a genuinely sung Hindi/Hinglish song; (7) verify vocals, lyrics, intelligibility and instrumental quality; (8) produce individual real-life photographic visuals for every lyric occurrence; (9) align actual sung lyrics with real timestamps; (10) create a complete 16:9 YouTube song video; (11) create a 9:16 Instagram teaser from the exact same song master; (12) validate and register every actual output independently; (13) pass novelty, privacy, quality and approval checks; (14) make the complete package available for Rishabh's final review.

One weekly song means one actual song master, not one generation request, one MP3 file or one instrumental track. A master song can produce two derivatives: Full song — YouTube — 1920×1080; Teaser — Instagram — 1080×1920. Both belong to the same creative master but require separate artifact hashes, validation and asset identities. Do not create a second song merely to generate the second video format. The system must prefer WAIT over fake success.

## 2. Current repository audit — verified findings

### A. Lyrics and ACE generation — pipeline/reel_factory.py
Verified functions: LYRICS, current_lyrics(), ace_lyrics_pronunciation(), ace_payload(), ace_gradio_data(), _ace_fn_index(), _ace_call(), is_audio_bytes(), is_audio_file(), ace_submit(). Existing behaviour: Roman Hinglish lyrics in LYRICS; some pronunciation corrections mapped to Devanagari; ACE-Step 1.5 Turbo payload; Hindi language hi; official HF Space Gradio queue; MP3/audio downloaded and saved on success.

Problems: (1) current_lyrics() returns old LYRICS when no new lyrics supplied — unsafe as permanent weekly fallback. (2) ace_payload() duplicates same lyrics into Verse and Chorus — must become intentional structured arrangement. (3) _ace_fn_index() hardcoded fallback index 77 when config discovery fails — must not silently assume endpoint compatibility. (4) ace_submit() checks format/magic/size, does not prove vocals sung. (5) Pronunciation mappings cover only selected words/lines.

### B. Kaggle integration
pipeline/kaggle_api.py verified: configured(), _auth(), build_notebook(), _call(), push_kernel(), kernel_status(), download_output(), extract_audio(), run_song_job(). pipeline/ace_kaggle/ace_kaggle_generate.py verified: load_jobs(), check_env(), ensure_torchaudio_stub(), patch_pre_ampere(), ensure_repo(), generate(), main(). pipeline/ace_kaggle/ace_spaces.py verified: space_data(), _fn_index(), call_space(), _is_audio(), submit_with_fallback().

Important verified defect: kaggle_api.extract_audio() looks for manifest key `takes`, but ace_kaggle_generate.generate() produces manifest containing `jobs`. Submitted Kaggle job can generate actual audio while API integration fails to extract it. Also extract_audio() selects first eligible WAV rather than reliably selecting artifact identified by job manifest. Mandatory P0 fix. kaggle_api.push_kernel() sends POST to Kaggle to upload/update notebook — real external side effect; never invoke during implementation/test phase.

### C. Song video rendering — pipeline/song_video.py
Verified: _sha256_file(), _frame(), _word_layout(), _drawtext_chain(), _segments_for(), _render_one(), render_song_outputs(). Two-output rendering implemented. However: (1) _segments_for() divides audio duration across lines proportionally to count, not actual sung timestamps. (2) _drawtext_chain() uses reel_factory.word_timings() estimated timings, not actual singing. (3) Quality metadata uses voice=True without independently establishing genuine sung vocal. (4) Image provenance partly via bg_source labels. (5) Correctly named Cloudflare route is not proof every image is authentic real-life photograph. Improve two-MP4 architecture, do not discard.

### D. Media and asset validation
pipeline/media_probe.py: probe_media(), probe_audio(). pipeline/asset_registry.py: sha_of_file(), register(), insert_remote(), sync_state_remote(). pipeline/channel_manifest.py: approval_sha(), approval_valid(), novelty_gate(), novelty_record(), quota_route(). Audio probe establishes stream/codec/sample rate/duration, not audible vocals, sung words or lyric correctness.

### E. Weekly job orchestration
pipeline/nightly_run.py: SONG_LYRICS, ensure_song_reel_job(), run(). pipeline/generation_jobs.py: _run_song(), _run_reel(), run_job(), run_queued_jobs(). channel_manifest contains one weekly Snap song teaser target, one weekly Snap long-song target, global target one long song. But ensure_song_reel_job() creates date-specific job ID and only runs when ENSURE_REEL_JOB=true; current nightly workflow passes that only for manual dispatch; scheduled nightly does not automatically seed song job. Actual idempotent weekly Song Factory NOT VERIFIED.

### F. Legacy song prototypes
Inspected make_voice_song_v10/v11/v12, make_lyrics_v8, polish_voice_song_v9 — standalone scripts with local paths. Do not call from nightly production. Reuse tested algorithms only; scripts are not weekly production architecture.

## 3. Weekly Song Factory — original lyrics first

### 3.1 Canonical Rishabh lyrics record
Introduce structured lyric record (proposed contract, not existing schema): lyrics_id, author=Rishabh, channel=snap, title, display_language=roman-hinglish, singing_language=hi, display_lyrics_sha256, singing_lyrics_sha256, status=approved-lyrics, created_at, updated_at. Each line independent: line_id, section_id, display_text, singing_text, display_order, language, pronunciation_status. Example display_text "Abhi shok ke liye likhta hu", singing_text "अभी शौक के लिए लिखता हूँ". Display text is Rishabh's original spelling; singing text only pronunciation representation; never overwrite display with pronunciation.

### 3.2 Original lyrics must remain original
Rishabh's supplied lyrics are source of truth. No automatic LLM rewriting, grammar correction, rhyme-fit word changes, silent shortening, deleting repeated words, replacing lines, translating unless explicitly requested, or silently inserting new lines. Section arrangement may be proposed separately, preserve author wording, owner-visible. AI arrangement may contain Intro/Verse 1/Pre-chorus/Chorus/Verse 2/Bridge/Final chorus/Outro; must not invent lyrical content.

### 3.3 Weekly song selection
IST-based weekly master identity, suggested ID snap-song-YYYY-Www, Asia/Kolkata week key, one unique master per week. Requirements: one master/week; one long MP4; one teaser MP4; same master not seeded twice; retries preserve lyrics_id and master identity; failed provider must not substitute new song; same lyrics in earlier master requires explicit owner-authorized new version; missing lyrics must not regenerate yesterday/last week lyrics. Use existing queue and canonical Phase 3 identity. Missing valid lyric submission → WAITING_FOR_LYRICS, not default generation; add lifecycle state to app/schema contracts before production activation. Do not enable new GitHub schedule/automatic weekly execution during assignment. Implement and locally validate weekly seeding logic, external generation disabled until owner authorizes. channel_manifest.MANIFEST remains weekly target source; one-song-master interpretation consistent across derivatives.

### 3.4 Current default lyrics
reel_factory.LYRICS and nightly_run.SONG_LYRICS must not become indefinite song factory; legacy sample/default inputs. Preserve as explicitly identified initial sample; every subsequent weekly song needs distinct owner-authored lyrics record.

## 4. ACE-Step and free-provider integration

### 4.1 Main ACE generator
Use reel_factory.ace_payload(), ace_gradio_data(), ace_submit(), _ace_call(), generation_jobs._run_song(). Keep ACE-Step 1.5 Turbo subject to actual model/API compatibility checks. Required parameters: model, lyrics, instrumental=false, vocal_language=hi, bpm, duration, style, seed, thinking, batch_size. Do not accept request as successful sung song merely because fields supplied. ACE guidance documents Hindi supported vocal language and structured lyric tags, does not guarantee accurate Hindi pronunciation or vocal rendering every request. References: https://github.com/ACE-Music/ACE-Step-1.5/blob/main/docs/en/ace_step_musicians_guide.md and https://github.com/ace-step/ACE-Step-1.5/blob/main/acestep/constants.py

### 4.2 Hugging Face official route
Existing official route ACE-Music/Ace-Step-v1.5. Use dynamic API config discovery, validated endpoint selection, correct queue/session handling, exact output extraction, structured error classification, safe timeout, free-quota tracking. HF documentation: unauthenticated 2 min/day, free account 5 min/day, PRO 40 min/day included ZeroGPU; quota resets 24h after first GPU use; paid credits never. Source https://huggingface.co/docs/hub/en/spaces-api-endpoints. Must not hardcode assumption several public HF Spaces provide several independent daily free quotas.

### 4.3 Third-party HF Spaces
Existing pipeline/ace_kaggle/ace_spaces.py adapters openvoicelabs, tk-ace-step, yfc-demo; FALLBACK_ORDER places two Hindi-language-aware routes ahead of route lacking explicit language parameter. Preserve language capability checks; do not send private information; do not try every Space after confirmed shared ZeroGPU quota exhaustion; do not treat alternative Space as additional independent account quota; verify endpoint compatibility dynamically; changed endpoint → controlled WAIT/BLOCK.

### 4.4 Kaggle GPU route
Existing pipeline/kaggle_api.py run_song_job(), push_kernel(), kernel_status(), download_output(), extract_audio(); generation pipeline/ace_kaggle/ace_kaggle_generate.py. Workflow must use same approved lyrics master, same ACE model/settings, check GPU, ensure model init, generate audio, validate audio, return exact job artifact, stop compute session under verified timeout policy.

Mandatory Kaggle extraction fix: manifest uses jobs, extract_audio() looks for takes; reconcile contracts. Extraction must locate manifest.jobs[] → requested job ID → status==audio-ready → files[] → exact audio artifact path. Must not select arbitrary first WAV. Verify selected artifact belongs to exact requested job. Remote execution restriction: push_kernel() is actual Kaggle notebook upload; do not call directly or indirectly during implementation/testing. Kaggle docs weekly GPU quota 30h or sometimes higher depending verification; actual limits checked on account page. Source https://www.kaggle.com/docs/efficient-gpu-usage. Phone-verification, account eligibility, no-card status checked separately; NOT VERIFIED by repo inspection.

### 4.5 Colab
Not verified integrated production route. Free GPU dynamic/unpublished, max runtime up to 12h possible not guaranteed. Source https://research.google.com/colaboratory/faq.html. Optional separately verified manual route, not assumed guaranteed automatic backend.

### 4.6 One authoritative provider router
One source of truth for provider order. Current channel_manifest.MANIFEST["quota"]["song"] and generation_jobs._run_song() use different ordering; resolve inconsistency. Suggested selection: check eligibility; check free quota explicitly known; prefer eligible provider with enough remaining free quota for complete job; use Kaggle only if independent free capacity and account eligibility verified; otherwise waiting. Record all provider attempts without tokens/sensitive response content. Provider statuses: PROVIDER_READY, WAITING_FOR_FREE_QUOTA, WAITING_FOR_FREE_GPU, PROVIDER_UNAVAILABLE, PROVIDER_ELIGIBILITY_UNVERIFIED. No paid route.

## 5. Genuine sung-vocal verification — critical P0

Successful download is not proof of song. MP3 is not proof. Non-silent MP3 is not proof. AAC stream is not proof. Human voice waveform is not proof of singing. TTS reading lyrics is not proof of sung performance.

### 5.1 Mandatory vocal validation
Dedicated vocal analysis layer, suggested pipeline/song_vocal_quality.py: inspect_audio(), extract_vocal_stem(), detect_vocal_presence(), measure_vocal_activity(), measure_pitch_contour(), distinguish_singing_from_speech(), validate_song_vocals(). Only add algorithms/dependencies whose implementation and offline behaviour verified. Quality report: vocal_present, vocal_duration, instrumental_duration, vocal_to_music_ratio, vocal_activity_segments, pitch_contour_status, singing_confidence, tts_risk, lyric_match_score, loudness, clipping, silence_ratio, validation_status, rejection_reasons.

### 5.2 What must be rejected
Full instrumental no voice REJECT; completely silent REJECT; near-silent vocal REJECT; TTS reading REJECT; narration over music REJECT; spoken poetry REJECT; sung vocals with instrumental eligible; genuine sung chorus missing verses REJECT or REVIEW; sung lyrics major incorrect words REJECT; correct sung lyrics unacceptable crackle REJECT. Do not use make_music_bed() to substitute actual sung master.

### 5.3 Singing versus speech
Multiple checks: vocal-source separation where locally available; vocal activity; pitch contour/sustained-note; singing-specific acoustic characteristics; speech-to-text comparison against lyric reference; manual listening. Classifier/pitch detector alone insufficient. If automated analysis cannot distinguish singing from spoken TTS reliably → WAITING_FOR_VOCAL_REVIEW; new lifecycle state needs schema/app compatibility, do not execute live migration. Human review mandatory first real generated master and any uncertain classification. Rishabh must listen and be able to reject before approval-eligible.

### 5.4 Instrumental verification
Music bed distinguishable from vocals. Check piano/guitar/main instruments, bass/rhythmic foundation, background harmony, vocal clarity, intro/outro, no distortion/harsh noise, no abrupt cuts. Don't claim instrument present merely because in prompt; confirm audible characteristics where possible.

## 6. Pronunciation versus display spelling
Two separate layers: display original author text (Abhi shok ke liye likhta hu); singing pronunciation (अभी शौक के लिए लिखता हूँ). Display spelling never changes automatically; pronunciation corrections preserve meaning; Hindi transliteration checked ambiguity; Urdu-origin words accurate pronunciation; singing engine receives complete pronunciation mapping; unknown words marked review not silently guessed; repeated words remain repeated; line order exact; no line disappears; lyric SHA represents original approved author text not converted singing text. Tests existing mappings shok→शौक, jarurat→ज़रूरत, lafzon→लफ़्ज़ों, bayaan→बयान, mohabbat→मोहब्बत — initial cases not complete dictionary. Every approved pronunciation mapping change versioned separately.

## 7. Song arrangement and full-song generation
Current default ACE payload duration 60s; do not automatically treat 60s as full song. Configurable full-song target, initial design proposal 120–180s, 150s starting point where lyrics support — design proposal not verified product requirement. Full composition actual musical progression; intro not most of song; verse/chorus distinguishable; bridge/variation where appropriate; repeated chorus matches authored arrangement; outro resolves; no arbitrary empty padding; no looping same 20s audio; no slowing/stretching teaser. Do not truncate lyrics due output-duration limit. Validate model supported lyric length before request; ACE inference docs warn excessively long lyrics may exceed model limits; exact limits verified deployed model version.

## 8. Lyric alignment and captions
Current song_video._segments_for() allocates by line count; replace for production captions. Implement pipeline/song_lyric_alignment.py: normalize_alignment_text(), extract_song_vocals(), transcribe_sung_lyrics(), align_reference_lyrics(), validate_word_timestamps().

### 8.1 Alignment requirements
Every lyric occurrence actual timing: line_id, word_id, display_word, pronunciation_word, start_seconds, end_seconds, confidence, alignment_source. No equal-duration-per-line approximation final captions; no overlapping timestamps; no impossible sequence; no timestamps outside song; no duplicated lyrics; no words before sung; chorus repetition aligned separately; no missing verse screen text; no auto-generated spelling replacing author spelling. Use local transcription/verified local alignment default; do not silently use unverified paid provider. whisper_captions.transcribe_words() output observed transcription, not guaranteed perfect. If cannot align reliably → WAITING_FOR_LYRIC_ALIGNMENT. Do not produce apparently synchronized final video using estimated timestamps.

### 8.2 Caption appearance
One short readable lyric phrase or word-level highlight at time; correct Devanagari/Roman; high contrast; mobile-safe; proper wrapping; no duplicate captions; no clipping; no incorrect line order. Long and teaser same verified lyric timeline cropped respective durations.

## 9. Per-line real-photo visuals — no painting
Use real_photo_rules.py, gen_images.py, reel_factory.LINE_SCENES, line_prompt(), backgrounds(), pacing.py. Painting banned, stock banned Snap, drawn fallback banned. Every lyric occurrence: distinct meaningful scene; subject/narrative continuity; real-life photographic appearance; source/provider metadata; image SHA-256; decoded image bytes validated; duplicate/near-duplicate checks; dimensions/orientation; placement against lyric timing; actual image-to-line mapping. Do not reuse one hero photo all lines; idx % len(LINE_SCENES) unlimited generator; borrow another reel photo; route-unknown images; drawings when generation fails; accept Pollinations/OVH merely returned bytes; label procedural test pattern real generated photograph. Production photography only configured verified approved routes; gen_images.generate() fallback must not bypass restriction. Provider fails/image unverified → WAITING_FOR_FREE_QUOTA or visual-quality HOLD. Long/teaser share same source scene manifest; never independently generate different scenes.

## 10. Audio quality and mastering
Extend media_probe.py or dedicated pipeline/song_audio_quality.py. Mandatory: decodability entire audio; duration approved target; sample rate; channels stereo where intended; loudness consistent; true peak no clipping; noise no objectionable crackle; silence no unexplained long section; vocals actual sung; instrumental present/balanced; outro fade/resolution; audio/video sync. Provide audio_sha256, sample_rate, channels, codec, duration_seconds, integrated_lufs, true_peak_dbfs, rms_dbfs, silence_ratio, clipping_samples, vocal_duration, instrumental_duration, quality_status, warnings, rejection_reasons. Configurable thresholds calibrated known-good samples. Existing code must not invent passing score merely valid header. Generated MP3/WAV preserved authoritative song master; MP4 AAC derivative.

## 11. Long song and teaser generation
Preserve two-output architecture. Main renderer pipeline/song_video.py render_song_outputs(job, lines, out_dir, audio_path, bgs=None, bg_source=""). Use p0_amal.song_outputs() format contract unless verified Phase 4 renderer contract supersedes.

### 11.1 Full song
YouTube master 1920×1080 16:9 H.264 YUV420P AAC 24–60 FPS full-song audio complete approved lyric presentation. Entire audio retained; every lyric section; scenes correct order; actual duration; no early cutoff; no unintended black frames; no silence padding; no missing vocal sections.

### 11.2 Teaser
Instagram derivative 1080×1920 9:16 H.264 YUV420P AAC maximum approximately 30s. Use actual song master exact selected source window; preserve pitch/tempo; do not speed/slow; lyric captions matching selected segment; actual song visuals; mobile-safe text; no false music/lyric replacement.

### 11.3 Derivative verification
Both unique file hashes, unique asset identities, same song_master_id, same audio_master_sha256, own ffprobe reports, independent visual/audio validation, independently registered asset registry. One passing file cannot make other READY.

## 12. Phase 3 and Phase 4 integration
Do not create second novelty registry, approval system or rendering engine.

### 12.1 Novelty
Existing interfaces channel_manifest.novelty_gate(), novelty_record(), novelty_registry.gate(), record(); shared last-60 check/record. Phase 3 transactional reservation/CAS NOT VERIFIED inspected main SHA; re-inspect before implementation integrate actual API when available. Reserve song creative identity before expensive generation; check original lyrics, visual concept/scene plan, music/audio recipe; prevent duplicate weekly master; retries no extra novelty records; record canonical creative once not per derivative; link both outputs same master; Phase 3 persistence/reservation unavailable → block generation. Teaser/long not two independent new songs.

### 12.2 Privacy
Lyrics owner-authored; no private personal information song prompts; never expose provider tokens; never print private model responses containing credentials; do not upload personal voice recordings automatic fallback; do not implement voice cloning; RVC/Applio/Vocal2BGM separate future project explicit authorization and rights/privacy review. AI-generated ACE vocals never presented as Rishabh's own recorded voice.

### 12.3 Asset registry
Use pipeline/asset_registry.py register song_master_audio, song_long, song_teaser, song_visual_assets. Preserve exact SHA-256, source, rights, channel, creative/job ID, audio master hash, related asset IDs, metadata fingerprint. Do not register placeholder/empty file.

### 12.4 Approval
Two derivatives shown separately Approval interface. Rishabh inspect full-song playback, teaser playback, original lyric text, singing pronunciation, vocal report, lyric alignment report, photo scenes, audio quality report, asset hashes. No provider/renderer automatically grant publishing permission. Any change lyrics/audio/video/captions/posting metadata after approval invalidates exact-file approval fingerprint.

## 13. State and lifecycle
Use existing states queued, running, WAITING_FOR_FREE_QUOTA, WAITING_FOR_FREE_GPU, rendered, uploaded, done, blocked. Propose additional explicit states only schema/app contracts updated consistently: WAITING_FOR_LYRICS, WAITING_FOR_VOCAL_REVIEW, WAITING_FOR_LYRIC_ALIGNMENT, QA_FAILED. schema.sql restricts generation-job statuses enumerated values; include separately reviewed additive schema migration if new statuses needed, ensure supabase_sync.lifecycle_of() and frontend understand. Do not execute migration. Failure preserve exact song master, lyric ID, provider report; never create new master merely retry needed.

## 14. Proposed implementation work packages
Follow order: 1 reel_factory.py canonical lyric/singing pronunciation contract; 2 nightly_run.py IST weekly job identity/idempotent queue seeding; 3 channel_manifest.py one authoritative song quota route policy; 4 generation_jobs.py song dispatch/failure-state propagation; 5 reel_factory.py, ace_spaces.py ACE/HF provider compatibility/safe quota routing; 6 kaggle_api.py, ace_kaggle_generate.py manifest extraction correction/exact job retrieval; 7 song_vocal_quality.py genuine sung-vocal validation; 8 song_audio_quality.py full audio inspection/mastering; 9 song_lyric_alignment.py actual sung-lyric timestamps; 10 reel_factory.py, gen_images.py per-line real-photo enforcement; 11 song_video.py long/teaser derivative renderer; 12 media_probe.py strict independent media acceptance; 13 asset_registry.py, supabase_sync.py master/derivative linkage; 14 p0_amal.py correct two-output contract; 15 app.js, deploy/app.js truthful Song Factory status/Approval presentation; 16 schema.sql additive lifecycle compatibility migration not executed; 17 pipeline/tests/ complete offline suite. New module names proposed only; reuse existing equivalent instead duplicates.

## 15. Offline testing and fault injection
All implementation tests without external API request, cloud upload, Kaggle push or real ACE generation. Use injected network clients and local fixtures.

### 15.1 Lyrics tests
Original Rishabh text preserved exactly; pronunciation conversion separate; duplicate lyrics rejected new weekly master; repeated chorus retained explicitly included; no accidental truncation; empty lyric list waits owner input; invalid lyric record blocked; weekly ID uses IST; two calls same weekly period never two masters; retry preserves exact lyrics SHA.

### 15.2 Provider tests
HF: token missing, anonymous free route, quota remaining, quota exhausted, transient 429, 401/403, API config changed, queue timeout, no completion event, invalid response payload, invalid audio download. Kaggle: missing credentials, free quota unknown/exhausted, GPU unavailable, model init fails, generation timeout, kernel still running after client timeout, API output ZIP missing, nested ZIP missing, manifest with jobs, missing manifest, job ID mismatch, multiple WAVs, correct exact output selection. Critical regression manifest.jobs[] accepted correctly; requested job WAV selected rather unrelated first file. Every provider test prove push_kernel_calls=0, HF_generation_calls=0, external_download_calls=0.

### 15.3 Vocal tests
Controlled local fixtures: pure sine, pure instrumental, silent WAV, instrumental MP3, spoken Hindi TTS, spoken voice with music, actual known-good singing fixture when owner-authorized available, singing incorrect lyrics, missing chorus, incorrect language/pronunciation, vocal separation failure, clipped vocal, distorted recording, corrupt MP3. Pure tones/generated speech never qualify genuine sung-song acceptance. Do not invent real ACE result synthetic fixture.

### 15.4 Alignment tests
Words wrong order, missing lyric, repeated chorus, duplicate words, incorrect timestamps, overlapping timestamps, out-of-range timestamps, Roman/Devanagari mismatch, incomplete sung transcript, caption beyond audio duration. All fail closed.

### 15.5 Photo tests
Every lyric occurrence own prompt and verified source image; repeated scene detection; stock rejection; painting rejection; anime/cartoon/illustration rejection; missing line photo; unknown route; invalid JPEG; wrong geometry; missing provenance; borrowed hero fallback rejection. Mock image label must not turn synthetic fixture genuine real-photo test.

### 15.6 Renderer tests
Local FFmpeg test videos: 16:9 full-song MP4, 9:16 teaser MP4, unique hashes, shared source-song hash, correct duration/codecs/AAC/sample rate, actual lyric timestamps, no early cutoff/black screen/visual freeze/missing caption/caption clipping/silent output, corrupt audio failure, interrupted rendering, missing font, disk write failure.

### 15.7 Integration tests
One weekly seed one job; same seed twice one job; provider WAIT preserves job; provider retry does not change lyrics; one song master exactly two derivatives; two assets independent SHA; both register same master; failed long prevents overall acceptance; failed teaser prevents overall acceptance; novelty failure prevents provider execution; privacy failure prevents provider execution; Rishabh approval required separately; posting remains blocked.

## 16. Acceptance gates
Not complete until every applicable gate evidence: P5-A original lyric ownership exact approved record/SHA; P5-B weekly uniqueness IST seed tests; P5-C ACE provider compatibility offline payload/config tests; P5-D Kaggle extraction fix manifest/jobs exact-artifact test; P5-E free-quota WAIT/fault-injection; P5-F pronunciation original/singing comparison; P5-G genuine sung vocal actual audio analysis/review; P5-H instrumental quality actual report; P5-I lyric alignment actual transcript/timestamps; P5-J per-line real photographs provenance/duplicate; P5-K full-song master actual MP3/WAV + playback; P5-L full YouTube video actual 1920×1080 MP4 + ffprobe; P5-M Instagram teaser actual 1080×1920 MP4 + ffprobe; P5-N master/derivative independent SHA/shared master ID; P5-O novelty/privacy canonical Phase 3 evidence; P5-P asset registry both derivatives; P5-Q approval exact-artifact owner-review readiness; P5-R offline regression full tests/fault injection; P5-S no external side effects network-zero proof.

Actual song acceptance demonstrate: actual sung audio not only MP3; correct audible Hindi vocals; original intended lyrics; correct pronunciation; no spoken-TTS substitution; proper instrument balance; acceptable audio quality; real photographic scenes; actual lyric alignment; complete full-song duration; genuine long MP4 playback; genuine teaser playback; separate output hashes; common song-master identity. Unit-test success cannot substitute actual-song evidence. Where real provider execution prohibited report REAL ACE GENERATION: NOT EXECUTED. Where no genuine sung sample available report REAL VOCAL ACCEPTANCE: NOT VERIFIED. Do not manufacture evidence.

## 17. Rollback and recovery
Keep original working routes explicit configuration. Suggested feature switches SONG_FACTORY_ENABLED=false, SONG_PROVIDER_EXECUTION_ENABLED=false, SONG_KAGGLE_ROUTE_ENABLED=false, SONG_AUTO_SEED_ENABLED=false remain disabled during assignment. Rollback conditions provider adapter fails, Kaggle wrong artifact, audio validation unreliable, lyrics change unexpectedly, voice missing, photo authenticity questionable, alignment fails, long/teaser hashes/timing inconsistent, Phase 3 persistence unavailable, owner approval invalidated. Rollback preserve original lyrics, lyric SHA, previous valid audio master, previous validated outputs, asset manifest, job ID, provider error report. Do not overwrite previous successful song master new failed retry. Keep each attempt separately identified.

## 18. DO NOT TOUCH / NEVER DO
Money ₹0 only; payment card never require/enter; paid API prohibited; paid fallback prohibited; Madhav credentials completely untouched; secrets never print/fetch inspection/expose/commit values; git push prohibited; git merge prohibited; deployment prohibited; live provider generation do not execute; Kaggle notebook push prohibited; HF generation call prohibited; cloud download/upload prohibited; Supabase storage upload prohibited; artifact upload prohibited; workflow schedule creation prohibited; YouTube upload prohibited; Instagram upload prohibited; publishing prohibited; posting prohibited; comment/DM prohibited; posting authorization must remain disabled.

Posting controls POSTING_ENABLED=false, POSTING_NOT_BEFORE=2026-12-17. Hard floor 17 December 2026 IST immutable; no environment override move backward. Even from 17 December onward no publishing without Rishabh explicit final OK and exact destination approval. Do not change posting switch Song Factory testing. No workflow including Kaggle push/HF generation manually executed. Tests mock network clients/local media only.

## 19. Mercury's final report format
One consolidated report, not multiple CONTINUE messages: PHASE 5 — SONG FACTORY FINAL IMPLEMENTATION REPORT. A Baseline starting/final SHA, branch, files added/changed, repository status. B Original lyrics/weekly factory canonical contract, preservation, pronunciation, weekly IST identity, one-master uniqueness, duplicate protection, missing-lyrics WAIT. C ACE-Step model/version, official HF route, API compatibility, payload validation, vocal-language result, generation status, actual generation NOT EXECUTED/VERIFIED. D Kaggle manifest mismatch fix, job-ID matching, exact WAV extraction, timeout/kernel status, provider eligibility, free quota VERIFIED/NOT VERIFIED, remote push MUST BE NO. E Free-provider routing canonical order, HF/Kaggle quota, third-party HF limits, Colab status, unknown quota, WAIT, paid fallback NONE. F Genuine vocals presence evidence, singing-vs-TTS, instrumental rejection, vocal-source report, lyric correctness, listening verification, NOT VERIFIED. G Pronunciation/captions display/singing spelling, dictionary, actual alignment, word timestamps, repeated chorus, caption correctness. H Photo visuals lyric occurrences, verified individual photos, provider, image SHA list, provenance, painting/stock rejection, duplicate/missing checks. I Song master/outputs master audio filename/format/duration/SHA/vocal QA/audio QA; full song filename/dimensions/codec/duration/SHA/ffprobe/playback; teaser same. J Phase 3/4 integration novelty gate, master/derivative identity, asset registry, privacy, approval fingerprint, READY-for-owner-review, outstanding dependencies. K Testing total/passed/failed/skipped, provider fault injection, Kaggle extraction, silent-audio, TTS rejection, lyric alignment, dual-MP4, network-zero, posting-zero. L Safety Madhav keys NO, secrets NO, paid NONE, HF live NOT EXECUTED, Kaggle push NOT EXECUTED, cloud upload NOT EXECUTED, deploy NOT EXECUTED, publish/post/schedule NOT EXECUTED, POSTING_ENABLED FALSE. M Final verdict ACCEPTED/PARTIAL/NOT ACCEPTED, failed/unverified gates, actual-song evidence, remaining defects, rollback status, exact next owner authorization.

## 20. Final execution direction
Implement one cohesive Song Factory workstream. Do not create another song-generation prototype bypassing actual application queue. Do not confuse successful model response with successful song, WAV with vocal performance, spoken lyrics with singing, rendered MP4 with aligned song video, teaser/long as two weekly songs. Most importantly: One original Rishabh lyric master → one genuinely sung song → verified vocals → genuine per-line real-life photographs → actual lyric alignment → full 16:9 song → 9:16 teaser → Rishabh review. If essential component unavailable keep weekly master waiting; never substitute fake song.

[END OF ASSIGNMENT — PHASE 5 SONG FACTORY]

Current provider references: Hugging Face free ZeroGPU quota 5 minutes/day free accounts; Kaggle weekly GPU quota 30 hours or sometimes higher depending verification status. ACE-Step documentation lists Hindi supported vocal languages, actual Hindi singing quality requires audio verification.

[PHASE5 BULK COMPLETE]
