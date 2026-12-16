# Mercury Phase 5 Apply Plan — 15 Dec 2026 (PLAN ONLY, NOT APPLIED)

Source drafts: `docs/MERCURY-PHASE5-BULK1-15DEC.md`, `docs/MERCURY-PHASE5-BULK2-15DEC.md`, `docs/MERCURY-PHASE5-BULK3-15DEC.md`.
Scope: bulk1+2+3 modules ka exact splice plan, caller wiring `_run_song` order, app/supabase patch, schema SQL Rishabh kadam, tests, rollback. Asal pipeline apply nahi kiya kyunki Phase 4 apply batch chal raha tha. Koi live HF/Kaggle/network/post/deploy/push/secrets/migration nahi. Posting locks band; 17 Dec 2026 IST + Rishabh final OK se pehle kuch post nahi. Rs.0/free only, Madhav keys untouched.

## Mercury rounds aur Muse verification

- Mercury round 1: 5,713 tokens, plan bana par chook pakdi — test paths galat (`tests/test_song_factory_bulk1.py` invent), `extract_audio` ko DO NOT APPLY kehkar chhod diya, weekly id purana `song-reel-YYYYMMDD`, `current_lyrics` ko canonical record se replace bola, `_run_song` ke andar render/derivative/acceptance/linkage duplicate (W13), app patch sirf `deploy/app.js`, schema test row insert/delete production par, rollback mein seeded weekly job delete.
- Mercury corrected round: 3,251 tokens, **REJECTED** — `resolve_ace_fn_index` ko `p0_amal` mein rakha, invented caller chain `run_song_job(job_id) -> _run_song(job_id) -> _run_reel(...)`, manifest provider order ulta likha, bulk modules splice table se gayab. Uska code/plan istemal nahi hua.
- Neeche final plan Mercury ke dhaanche par Muse ke verified anchors ke saath hai. Line numbers 15 Dec ke hain; Phase 4 batch ke baad apply samay har anchor dobara padhna lazmi hai, line number par andha splice nahi.

## 0. Preconditions aur owner decisions

Apply batch shuru karne se pehle:

1. Phase 4 apply batch complete ho; `pipeline/generation_jobs.py`, `pipeline/reel_factory.py`, `pipeline/song_video.py`, `pipeline/nightly_run.py`, `pipeline/kaggle_api.py`, `pipeline/channel_manifest.py`, `pipeline/p0_amal.py`, `pipeline/supabase_sync.py`, `app.js`, `deploy/app.js`, `schema.sql` dobara padho. Phase 4 ke WP2d/WP2e (`SnapPhotoUnavailable`, provenance sidecar), WP7 vocal flags aur `_verify_song_vocals` already pipeline mein dikh rahe hain — duplicate splice nahi, merge karna hai.
2. Poora batch backup: badalne wali har file ki copy `/tmp` mein md5 ke saath, taaki partial fail par poora batch undo ho. State/asset registry ka snapshot alag; seeded weekly job ya registry row delete nahi hogi.
3. **Provider order owner decision:** `channel_manifest.py` MANIFEST quota song `["kaggle", "hf_zerogpu"]` hai, asal execution HF official → HF fallback spaces → Kaggle hai. Default safe raasta: current execution behaviour preserve karo, manifest ko execution se milana owner haan ke baad hi. Bina haan ke order silently mat badlo. Ek bug har haal mein sudharna hai: `_run_song` mein `ACE_ROUTE=official/fallback` par bhi Kaggle `run_song_job` hamesha try hota hai — route explicit ho toh Kaggle nahi chalega.
4. **Schema timing:** naye status `WAITING_FOR_LYRICS`, `WAITING_FOR_VOCAL_REVIEW`, `WAITING_FOR_LYRIC_ALIGNMENT`, `QA_FAILED` code mein tabhi enable honge jab Rishabh SQL-editor migration verify kar le, ya tab tak feature flag/status mapping se purane status par safe rakho. SQL is plan ka hissa hai, apply batch mein execute nahi hoga.
5. **Lyrics cap decision:** `current_lyrics` abhi 12 line cap karta hai; Defect 5 ke hisaab se full lyrics cap nahi hona chahiye. Weekly canonical path mein cap mat lagao bina owner decision ke; legacy `ACE_LYRICS` reader ka cap alag note karo.
6. Posting locks: `POSTING_ENABLED=false`, floor 2026-12-17 IST, per-destination approval barkarar. Apply tests mein network/posting zero counters lazmi.

## 1. Splice order

Har step ke baad gate test; gate fail toh wahi rukna hai, agla step nahi.

### Step A — Bulk1 module `pipeline/song_factory.py` (naya)

Source: bulk1 final spliced draft (Muse splice fixes wala roop, verbatim Mercury nahi).

- Jodo: `canonical_lyrics_record`, `weekly_song_id`, `ensure_weekly_song_job`, `song_provider_route`/`route_provider`, `classify_song_failure`, `ace_payload_contract`, `resolve_ace_fn_index`.
- Splice sudhaar barkarar: `_TOKEN_RE`, shok→शौक, full-line pronunciation map bhara hua, supplied `singing_lines` par pronunciation ok, record mein `lyrics_id/channel/display_language/singing_language`, `ensure_weekly_song_job` state shape **list** (`posts`/`generation_jobs` lists hain, dict nahi), `generation_kind/reel_kind/platform/status=MAKING/generation_status=queued`, `resolve_ace_fn_index` asal Gradio `dependencies[].api_name` padhe, na mile toh `None`, kabhi 77 nahi.
- Caller abhi nahi jodna; module-only step.
- Gate: `python3 pipeline/tests/test_song_factory_phase5.py` — 50/50 + probes, socket/urllib guard, network zero.

### Step B — Bulk2 modules (naye, caller abhi nahi)

Source: bulk2 final spliced draft.

| Module | Public API | Note |
|---|---|---|
| `pipeline/song_audio_quality.py` | `inspect_song_audio` | loudnorm string parse, channels ffprobe se, `audio_report` aage pass hoga |
| `pipeline/song_vocal_quality.py` | `validate_song_vocals` | silent REJECT, voiced-uncertain `WAITING_FOR_VOCAL_REVIEW`, pure-tone cap, `allow_unverified_lyrics` |
| `pipeline/song_lyric_alignment.py` | `align_reference_lyrics`, `caption_segments` | asal timestamps, estimate READY nahi, missing word `WAITING_FOR_LYRIC_ALIGNMENT` |
| `pipeline/song_photo_gate.py` | `validate_song_photos` | sirf cloudflare/zhipu photo-quality route, provenance par |
| `pipeline/song_derivative_verify.py` | `verify_song_derivatives` | long/teaser alag SHA, `publishing_permission: False` hamesha |

- Plain imports rakho (`pipeline.` package import nahi), repo convention yahi hai.
- Gate: `python3 pipeline/tests/test_song_factory_bulk2.py` — 18/18, network guard. Real take1 probe: audio QA PASS, vocal `WAITING_FOR_VOCAL_REVIEW`, alignment NOT VERIFIED, READY nahi.

### Step C — Bulk3 modules (naye, caller abhi nahi)

Source: bulk3 final spliced draft.

| Module | Public API | Note |
|---|---|---|
| `pipeline/song_media_acceptance.py` | `accept_song_master_audio`, `accept_song_long`, `accept_song_teaser` | luma fail-closed, black threshold 20 uncalibrated note ke saath |
| `pipeline/song_asset_linkage.py` | `register_song_package` | sha file bytes se verify, register `{ok,entry}` sahi padho, rollback asal entry object se, thumbnail_sha sirf ho tab |

- Gate: `python3 pipeline/tests/test_song_factory_bulk3.py` — probe 14/14, socket guard, lavfi fixtures.

### Step D — `pipeline/p0_amal.py` contract

Anchor: `song_outputs()` (~22), `_SONG_LONG`/`_SONG_TEASER`.

- `_SONG_TEASER` mein `"derivative": True` jodo, warna apna hi contract fail hoga.
- Bulk3 `validate_song_output_pair(long_meta, teaser_meta)` jodo: long youtube 1920x1080 16:9 `song_long`, teaser instagram 1080x1920 9:16 `song_teaser` max_sec 30 derivative True, same sha reject.
- Gate: pair probe — sahi pair ok, same sha reject, derivative flag gayab reject.

### Step E — `pipeline/kaggle_api.py` `extract_audio` adapt

Anchor: `extract_audio(zip_bytes, out_dir)` (~240), caller `run_song_job`.

- Draft ko as-is mat lagao; adapt karke lagao: manifest `jobs[]` primary, exact `job_id` + `files[]` selection, legacy `takes[]` sirf marked legacy jab `jobs` absent aur `job_id` None ho, first-WAV selection band, traversal/duplicate/atomic write barkarar.
- Signature `extract_audio(zip_bytes, out_dir, job_id=None)`; `run_song_job` caller `job_id` pass kare.
- Return contract caller ke hisaab se: `status="audio-ready"`, `audio_file`, `route` preserved, saath extra `paths`, `job_id`, `used_legacy_takes`, `manifest`. `_run_song` ka `kres["status"]`/`kres["audio_file"]` raasta toote nahi.
- Gate: bulk1 Kaggle tests — jobs manifest exact file, galat job reject, legacy takes marked, duplicate basename reject, `push_kernel_calls=0`.

### Step F — `pipeline/reel_factory.py` ACE sudhaar

Anchors: `current_lyrics(env=None)` (~228), `ace_payload(...)` (~289), `_ace_fn_index(token)` (~448), `ace_submit` (~584), `backgrounds(job,n_lines,out_dir,lines=None)` (~1414), `quality_gate` (~1974).

1. `current_lyrics`: legacy/env reader hi rakho, canonical record se replace mat karo. Weekly factory path isse default `LYRICS` nahi uthayega; `ACE_LYRICS` absent par weekly mein purana gaana dobara nahi gayega. Legacy sample sirf explicit `allow_legacy_sample` jaise labelled raaste par.
2. `ace_payload`: Verse+Chorus silent duplication band; `ace_payload_contract`/`arrange` se structured lyrics, `chorus_repeat` sirf explicit ho tab, `instrumental: False` explicit, pronunciation display spelling se alag.
3. `_ace_fn_index`: hardcoded 77 hatao; config laakar `resolve_ace_fn_index(config)` delegate karo, `None` par WAIT/BLOCK error, invent index kabhi nahi. `_ace_call` caller is error ko quota/failure classify kare, crash-loop nahi.
4. `backgrounds`: current return `(imgs, label)` aur Phase 4 provenance/`SnapPhotoUnavailable` barkarar rakho. `validate_song_photos` ko manifest entries chahiye — return shape todne ke bajaye manifest side-channel rakho: ya job dict par `photo_manifest` field, ya naya optional helper `backgrounds_with_manifest(...)` jo purane `backgrounds` ko wrap kare. Saare caller pehle grep karke list karo; shape badlo toh har caller usi step mein sudhaaro. RamTech/editing branch untouched.
- Gate: reel_factory/real-photo regression + naya probe — payload duplicate band, fn_index None par block, backgrounds tuple shape barkarar, snap missing photo WAIT.

### Step G — `pipeline/nightly_run.py` weekly seed

Anchor: `ensure_song_reel_job(state, env)` (~112).

- `ENSURE_REEL_JOB == "true"` string check barkarar.
- Date id `song-reel-YYYYMMDD` ki jagah `weekly_song_id` se `snap-song-YYYY-Www` IST identity; ek hafte mein ek master, retry par duplicate nahi.
- Lyrics canonical record se aayein; missing lyrics par `WAITING_FOR_LYRICS` (schema enable ke baad) ya flag-off par safe purana status + wajah, default `SONG_LYRICS` weekly mein nahi.
- State lists shape barkarar; done/queued/running par dobara seed nahi, blocked retry ka niyam explicit.
- Gate: weekly seed probe — IST boundary, idempotent dusri call, missing lyrics wait + state untouched, conflict par overwrite nahi.

### Step H — Caller wiring `pipeline/generation_jobs.py` (sabse bada step, tukdo mein)

Anchors: `_run_song(item,out_dir,env)` (~271), `_run_reel(item,out_dir,env)` (~858) song_reel branch (~907), `_verify_song_vocals` (~141), `run_job` (~1291), `run_queued_jobs` (~1543).

Exact order, duplicate QA bina:

1. **Canonical lyrics:** `_run_song` shuru mein item/env lyrics ko `canonical_lyrics_record` se validate karo; display spelling exact, singing text alag, pronunciation review ho toh WAIT/BLOCK wajah ke saath, purana gaana fallback nahi.
2. **Provider route:** `song_provider_route`/`route_provider` se order lo. Owner decision tak current execution order preserve: HF official → HF fallback spaces (ek hi ZeroGPU pool, quota hit par fallback band) → Kaggle. `ACE_ROUTE=official/fallback` explicit ho toh Kaggle try nahi hoga. Quota unknown/exhausted par `WAITING_FOR_FREE_QUOTA`/`WAITING_FOR_FREE_GPU`, paid fallback kabhi nahi.
3. **Provider attempt:** HF `ACE_SUBMITTERS`, Kaggle `kaggle_api.run_song_job` (Step E contract). Failure `classify_song_failure` se classify karo; attempts list mein wajah scrubbed.
4. **Audio quality:** audio milte hi `inspect_song_audio` ek baar; `audio_report` aage pass karo. Current `probe_audio`-then-`_done` raasta hatao, double inspect nahi. QA fail par `QA_FAILED`/HOLD wajah ke saath, READY nahi.
5. **Vocal:** `validate_song_vocals` ek hi jaanch. Existing Phase 4 `_verify_song_vocals` se merge karo — do vocal jaanch nahi chalegi; jo helper bache usi ka naam/contract rakho, dusra hatao ya delegate karo. `VOCAL_OK` par hi `vocal_verified=True`; uncertain par `WAITING_FOR_VOCAL_REVIEW`; silent/instrumental/TTS par REJECT/QA_FAILED.
6. **Alignment:** `align_reference_lyrics` asal word timestamps se; `ALIGNED` par hi `lyric_alignment_verified=True` aur `caption_segments`; warna `WAITING_FOR_LYRIC_ALIGNMENT`. Estimated `_segments_for` sirf preview-labelled render ke liye, READY ke liye nahi.
7. **Photos:** `_run_reel` song_reel branch mein `backgrounds` manifest (Step F side-channel) par `validate_song_photos`; missing/draft-route/route-unknown par `SnapPhotoUnavailable` WAIT barkarar, hero/borrowed/drawn fallback READY path par nahi.
8. **Render:** `song_video.render_song_outputs(job, lines, out_dir, audio_path, vocal_report=..., alignment=...)` — naye parameter optional/backward-compatible rakho, job flags wala purana raasta toote nahi. `voice=True` hardcode kahin bache toh hatao; quality gate ko voice sirf `VOCAL_OK` par mile.
9. **Derivative verify:** render ke baad `verify_song_derivatives` — long/teaser alag SHA, dims, probe, shared master id, `publishing_permission: False`.
10. **Media acceptance:** `accept_song_master_audio/long/teaser` independent; ek fail toh package READY nahi, wajah state mein.
11. **Asset linkage:** `register_song_package` — master audio + long + teaser + visuals, sha bytes se verify, same-job idempotent, dusra job same file blocked bina aadha register.
12. **State propagation:** `WAITING_*`/`HOLD`/`QA_FAILED` result `run_job`/`run_queued_jobs`/nightly summary tak jaye, summary mein waiting ginati + wajah dikhe. READY sirf tab jab audio+vocal+alignment+photos+render+derivative+acceptance+linkage sab pass hon; approval/posting uske baad bhi alag taala hai.

Har sub-step ka gate: mock provider counters (`push_kernel=0`, HF calls mock), real take1 fixture par audio PASS → vocal WAITING par rukna, silent fixture REJECT, missing lyrics WAIT, explicit route par Kaggle zero call.

### Step I — `pipeline/supabase_sync.py` lifecycle

Anchors: `lifecycle_of(status, item=None)` (~1294), `resume_waiting(state, job_id, env=None)` (~1358).

- `lifecycle_of` mein `WAITING_FOR_LYRICS`, `WAITING_FOR_VOCAL_REVIEW`, `WAITING_FOR_LYRIC_ALIGNMENT`, `QA_FAILED` uppercase passthrough, `WAITING_FOR_FREE_*` ke saath.
- `resume_waiting` sirf quota/GPU wait resume kare; lyrics/vocal/alignment review wait auto-resume nahi honge, woh owner/review kadam hain.
- Gate: lifecycle probe har naye status par, resume probe review status untouched.

### Step J — App patch `app.js` + `deploy/app.js` (dono identical)

Anchors: `genLifecycle(x,post)` (~165) if-chain, `renderApproval()` (~517), `mediaPlayerHTML`, `approvalFingerprint`/`markApproved`, `esc`/`safeMediaUrl`.

- `genLifecycle` if-chain mein naye label: `WaitingForLyrics`, `WaitingForVocalReview`, `WaitingForLyricAlignment`; `QAFailed` already hai, verify karo. Resume button review waits par nahi.
- `renderApproval` mein songPackage: long aur teaser alag card/player, original lyrics, pronunciation, vocal report, alignment report, audio report, dono hash. Har text `esc()`, har media URL `safeMediaUrl()`.
- Approve guard: dono derivative READY + exact fingerprint + rights ok ho tabhi approve; ek bhi missing toh band wajah ke saath.
- Dono file par wahi patch, ant mein `cmp app.js deploy/app.js` identical.
- Note: app mein purana "16 Dec" text alag known issue hai; is batch mein chhuo toh 17 Dec 2026 IST sahi karke alag note karo, chup-chaap mix mat karo.
- Gate: JS tests + naya lifecycle/approval probe, dono file diff zero.

## 2. Schema SQL — Rishabh ka kadam (apply batch mein execute nahi)

Bulk3 SQL draft additive hai: purane 10 status + `WAITING_FOR_LYRICS`, `WAITING_FOR_VOCAL_REVIEW`, `WAITING_FOR_LYRIC_ALIGNMENT`, `QA_FAILED`, constraint naam `generation_jobs_generation_status_check` asal hai.

Rishabh ke liye order:

1. Pre-check (sirf read): `SELECT generation_status, count(*) FROM public.generation_jobs GROUP BY 1 ORDER BY 1;` aur constraint definition query se current check dekho.
2. Backup: Supabase backup/snapshot pakka karo, bina backup migration nahi.
3. SQL editor mein additive migration chalao (drop constraint if exists + add constraint naye status ke saath). Production par test row insert/delete mat karo.
4. Verify: constraint definition query mein chaaro naye status dikhein; app/nightly ek dry status likhkar nahi, sirf definition se verify karo.
5. Tabhi code mein naye status enable karo (Step G/H/I/J ka status hissa). Usse pehle flag/status mapping safe rakho taaki DB reject na kare.
6. Rollback warning: constraint purana karne se pehle naye status wali rows ko `blocked` mein badalna hoga, warna rollback fail hoga. Rows delete nahi karni.

## 3. Tests

Sab offline, plain `python3`, pytest nahi. Network-zero aur posting-zero har suite mein:

- `python3 pipeline/tests/test_song_factory_phase5.py` — bulk1 50/50 + probes, socket/urllib guard.
- `python3 pipeline/tests/test_song_factory_bulk2.py` — bulk2 18/18, network guard.
- `python3 pipeline/tests/test_song_factory_bulk3.py` — bulk3 probe 14/14, lavfi fixtures.
- `python3 pipeline/tests/test_song_two_mp4.py` aur `python3 pipeline/tests/test_song_video.py` — regression, long/teaser alag SHA.
- JS: `tests/*.test.js` saare, app/deploy identical check.
- Provider counters: `push_kernel_calls=0`, HF generation calls mock/0, socket connect blocked, `POSTING_ENABLED=false` assert.
- Real take1 (`output/kaggle_ace/take1-roman-hi.mp3`) probe: audio QA PASS, vocal `WAITING_FOR_VOCAL_REVIEW`, alignment NOT VERIFIED, final READY nahi. Ye expected hai, fail nahi.
- Speed note: audio ~34s + vocal ~92s per 60s song pure Python mein; nightly batch ke liye theek, interactive nahi. `audio_report` pass karke double inspect bachana lazmi hai.
- Regression: batch1-8 ke relevant test, posting dry-run network-zero, master checklist, tab QA. Poori suite ant mein ek baar.

Acceptance gates: canonical lyrics exact, weekly idempotent, provider route owner order, Kaggle jobs extraction exact, audio/vocal/alignment/photo gate, derivative alag SHA, acceptance independent, linkage idempotent, app approval dono card, schema verify, network/posting zero. Ek bhi gate fail toh Phase 5 accepted nahi.

## 4. Rollback

- Har step se pehle file copy backup; partial batch fail par poora batch file-copy undo, aadha splice nahi chhodna.
- Caller wiring pehle revert, phir naye module delete; ulta order import tod dega.
- Feature flag/status enable band karna pehla kadam; seeded weekly job, state, asset registry rows preserve, delete nahi.
- Schema rollback sirf Rishabh karega, naye status rows pehle `blocked` karke; backup bina nahi.
- App rollback `app.js` + `deploy/app.js` jodi saath, ek file purani ek nayi nahi.
- Rollback ke baad bhi exact duplicate/novelty/posting taale band nahi honge; purana `_run_song` raasta wapas aaye toh bhi posting floor barkarar.

## 5. NOT VERIFIED aur owner decisions

- Provider order final: manifest kaggle-first vs execution HF-first — Rishabh ka faisla, bina haan ke execution preserve.
- REAL VOCAL ACCEPTANCE: NOT VERIFIED. Real take1 vocal WAITING hai; Rishabh listening review + lyric transcription baaki.
- REAL ACE GENERATION: NOT EXECUTED is plan mein; Kaggle/HF quota NOT VERIFIED.
- Thresholds uncalibrated: audio/vocal/alignment/luma ek hi asal sample par jaanche hain.
- Photo authenticity provenance se aage owner review se hi pakki hogi.
- Lyrics cap 12 ka faisla, backgrounds manifest side-channel vs return shape — apply samay caller list dekhkar tay karo, shape todna ho toh owner ko batao.
- Schema migration Rishabh ka SQL-editor kadam hai; code enable uske verify ke baad.

## 6. Agla kadam

Phase 4 apply batch complete hote hi is plan ke Step A se apply batch shuru karo, har step gate test ke saath. Schema SQL Rishabh ko alag se dena hai, code status enable uske baad. Ant mein laptop tests, Rishabh ke naam commit, Rishabh khud push, exact-SHA CI — push ke liye use saaf bolna hai, pehle nahi.
