# QUALITY BAAKI KAAM — REPORT WITH PROOF (26 Dec 2026)

Branch: `run88-quality` | Base: `origin/main` `e1f9459` | Song commit: `60c781a` (chhua nahi, upar banaya)
Proof JSON: `docs/archive/2026-12/QUALITY-PROOF-26DEC.json`
Report format: prompt ka Section 8 (8 hisse).

---

## 1. PEHLE KI HAALAT — ASAL AUDIT

**Audit score: NOT MEASURED (koi video nahi dekha ja saka — andaza nahi lagaya).**

- Is machine/project folder mein `output/` folder hi nahi hai. Koi asal generated MP4 / MP3 / image / Approval package local nahi mila (`generated_media_found=0`, `output_dir_exists=false`).
- `pipeline/tests/*.mp4` sirf 10-11 byte ke probe-fail fixtures hain, asal video nahi.
- Root `nightly-summary.json` ek mock test run ka output hai (`<MagicMock` marker, `pack_built=false`, jobs=1 `QUEUE_NON_LIST`); ye asal run ka saboot nahi.
- Live Supabase state / Cloudflare / Kaggle / approval media ke secrets aur live access local nahi hain, isliye run #85-87 ke videos, gaane ka MP3 aur Approval packages khol kar dekhna possible nahi tha.
- Isliye har channel ke liye 100 mein number **nahi diya** — bina media dekhe number likhna jhooth hota. Run #88 ke baad owner/GitHub Actions ke paas jo asal media aayega, usi par channel-wise audit aur number hona chahiye (kahan fail: hook/photo/caption/voice/transition — abhi NOT VERIFIED).

**Pehle kya code-path kamzoriyan thi (root causes Section 3 mein file:line ke saath):** channel-specific prompt recipe nahi thi, learning directives generation tak pahunchti hi nahi thi, owner Final OK/Dobara record nahi hota tha, aur Analysis koi quality faisla nahi deta tha.

---

## 2. REFERENCE ANALYSIS — KYA KHULA, KYA SEEKHA, KAHAN DALA

**Sach: 6/6 links public page text ke roop mein khule; 0/6 video/frames player mein nahi dekhe (`opened_text_only=6`, `videos_watched=0`).** Visual-only details owner ke brief se hain — isliye jahan page text owner layout se match nahi hua wahan saaf likha hai.

| Link | Kya mila (page text) | Kya seekha | System mein kahan daala |
|---|---|---|---|
| `DfaSdEHTgqp` (Snap song, Khat level) | "living Indian miniature painting", per-frame Gemini, clips Google Flow, Hindi lyrics, paper flowers/blue house/letter story | per-line painting image, lyrics image ke andar hand-lettered, recurring story motif, word-by-word timing | `quality_recipes.py:194` `SONG_PAINTING_PLAN`, `:277` `song_painting_prompt()`, `REFERENCE_LEVELS` entry |
| `DgdQoFKO7HN` (Snap anime love-story song) | hand-drawn lyric video, 2 characters, red poppy, 8 shot prompts, AI image -> 5-second clip, word-by-word Hindi lyrics, light leaks at cuts | character sheet lock, per-shot 5-second movement, light-leak transitions, teaser best shot se | `SONG_PAINTING_PLAN` rules + Snap song recipe (`quality_recipes.py:137`) |
| `DcxSO0sBUcF` (Snap kinetic comedy poster) | Page text mein motivational caption mila, owner ke bataye layout se match nahi hua (frames nahi dekhe) | Owner brief: 17.6s, garam deewar, speaker ek taraf, kinetic text dusri taraf, red/cream full-screen card, aakhri vishaal shabd, sticker nahi, voiceover only | `quality_recipes.py:180` `SNAP_KINETIC_POSTER` (render layout switch live proof pending) |
| `Dg1UBFjIu_f` (explainer + voice) | Page text mein sirf "Original audio" aur alt text illustration/clipboard/poster | Owner brief: simple explainer, saaf background, prop cards, highlighted Roman-Hindi captions, soft polite Hinglish voice | RamTech recipe voice/caption + clean workplace photo composition (`quality_recipes.py:55-79`, `:150-164`) |
| `Dfzyvg6Mkxf` (faceless motion-graphics demo) | Page text: paper money channel, faceless, 3-step Claude workflow | motion-graphics demo polish, word-by-word captions, **sirf RamTech system-demo** — Snap comedy nahi | RamTech recipe visual/negative + "system demo/proof" script rule (`quality_recipes.py:57-79`) |
| `DgFmaSWCdC9` (system map/infographic demo) | Page text: "YouTube channel run by 41 AI agents, on one page", poster/map alt | one-page system map clarity, grouped labels, fake claims nahi, concept demo label | RamTech recipe negative ("fake client/price/result band") + clean composition (`quality_recipes.py:57-79`) |

Owner ke haath-bani references (`pucchi`, `kuch_nahi_hua`, `owner_song_lyrics`) `quality_recipes.py:405` `OWNER_REFERENCES` mein exact rules/lyrics ke saath hain.

---

## 3. JAD LIST (file:line, code-path saboot)

1. **Har channel/format ke liye pakki prompt recipe nahi thi** — teeno channel same fixed scene/formula par chal rahe the.
   - Photo: pehle `pipeline/reel_factory.py:349` (hero), `:557` (line prompt), `:3259` (FrameWala AI photo) mein koi channel composition/camera/chehra/caption-jagah recipe nahi thi.
   - Script: pehle `pipeline/dynamic_prompt_engine.py:310` `_make_prompt` sirf common BRAND_BIBLE/BLOCKS jodta tha; LLM `_ask` (`:920`, `:926`) mein bhi channel/format recipe nahi thi.
   - Fix: naya `pipeline/quality_recipes.py:25` `CHANNEL_RECIPES` (snap/ramtech/editing: identity, script structure, hook, visual, negative, voice, caption, thumbnail, reference), `:110` `KIND_RECIPES` (shayari/bakchodi/comedy/snap/song/ramtech/editing), `:219` `visual_suffix`, `:229` `apply_photo_recipe`, `:241` `recipe_photo_suffix`, `:250` `script_brief`. Wire: `reel_factory.py:355` (hero), `:566` (line), `:3279` (editing); `dynamic_prompt_engine.py:315-322` (`_make_prompt` mein `Recipe:`), `:504`, `:856`, `:940-941` (LLM ask).
2. **Learning directives kabhi generation tak pahunchti hi nahi thi.**
   - Pehle `pipeline/nightly_pack.py:616` `generate(...)` bina `research=` ke call hota tha; pehle `pipeline/reel_factory.py:1560` `script_lines` ka `generate` bhi bina research ke; pehle `pipeline/generation_jobs.py:4872` `_prepare_run_item` state se koi quality directive nahi leta tha aur job copy list (`:2724`) mein field hi nahi tha; `pipeline/nightly_run.py` mein generation ke baad/pehle quality ledger update nahi hota tha.
   - Fix: naya `pipeline/quality_learning.py:470` `build_learning` (attempts ledger, winner/avoid formats, owner feedback, analytics honesty, channel decision/directives), `:700` `update_state` (`state["qualityLearning"]` + `state["qualityDirectives"]`), `:715` `directives_for`. Wire: `nightly_run.py:3165` (pack se pehle ledger), `:3437` (analytics ke baad), `:3675` (jobs ke baad final upsert se pehle); `nightly_pack.py:588-600` ledger + `:632-637` `research={"directives": ...}` + `:818` `qualityLearning` pack mein; `reel_factory.py:1567-1576` job directives ko `research` bana kar `generate` tak; `generation_jobs.py:2729` job copy list + `:4898-4907` `_prepare_run_item` directives/next_action; `supabase_sync.py:1817` pack ka qualityLearning state mein.
3. **Owner ka Final OK / Dobara reject record hi nahi hota tha.**
   - Pehle `app.js:1287` `markApproved` sirf approval_records likhta tha; `:1552` `regenItem` naya queued job banata tha par reject feedback record nahi karta tha; `:1927` `renderAnalysis` sirf ginati dikhata tha; `pipeline/supabase_sync.py:3086` `apply_job_result` result ka `owner_feedback` persist nahi karta tha.
   - Fix: `app.js:1302` approve feedback, `:1569/1576/1586` Dobara reject feedback (previous format/topic/kind) job + post par, `:1940-1985` `qualityIntelHTML` (db.qualityLearning se decision, data na mile toh saaf "quality learning abhi nahi aaya"); `deploy/app.js` same-to-same mirror; `supabase_sync.py:3278-3293` `apply_job_result` owner_feedback sanitize karke persist + reject par `rejected_at`; `quality_learning.py:300` `_feedback_records` posts/jobs/approval_records/Dobara source se padhta hai.
4. **Anti-repeat aur channel alag-pan ki jad:** pehle photo prompt har kind mein wahi fixed skeleton tha aur script prompt mein channel ka pakka format/tone nahi tha; ab har channel/kind ka apna script brief + photo composition suffix hai (upar `quality_recipes.py`), aur history hash hit par engine naya combo/seed leta hai (`dynamic_prompt_engine.py:480-504`, `:842-856`, `:900-911`). Isse **channel ke beech** same prompt nahi banta; 24/24 line prompts per kind distinct tests se pakka. 90-din/50-60 reel ka asal live ledger proof run/state par pending hai (jhootha claim nahi).
5. **Views/performance ka sach:** `analytics_api`/`analytics_learning` pehle se the, par naya quality learning unhi numeric rows se banta hai; missing/null metric ko 0 nahi banata — `quality_learning.py:446` `_analytics_winner`, `:470` `build_learning`; data na mile toh `"views/retention data nahi mila — andaze se number nahi"`. Asal numeric rows mile toh median views se directive banta hai (proof mein `shayari` median 1350, n=3).
6. **Song painting (Khat) route:** recipe ready hai (`quality_recipes.py:194`, `:277`) par default photo route **live proof tak switch nahi ki** — status `recipe_ready_default_photo_route_not_switched_until_live_proof`. Isliye gaane ka quality gate/painting raasta pehle jaisa safe hai; run #88 song auto long + teaser code path (`test_song_two_mp4.py`) PASS hai.
7. **Reference videos ke frames nahi dekhe ja sake:** public page text mila, video player frames nahi; isliye visual-only details owner brief se hain aur Dcx par page text mismatch saaf record hai.

---

## 4. KYA THEEK KIYA (permanent, purani shartein barkarar)

- **Naya `pipeline/quality_recipes.py`** — channel/format/kind recipes, photo suffix, script brief, negative lists, owner/kinetic/song painting plan, references sach. Photo suffix strict `real_photo_rules` gate se guzarta hai (banned-style 0); `apply_photo_recipe` har channel/kind par valid, <=2000 chars.
- **Naya `pipeline/quality_learning.py`** — bounded attempts ledger (channel, kind, topic, hook, format, status, failure category, wajah, gate reasons, route, seed), winner/avoid formats, owner feedback, views-based decision sirf asal numeric data par, channel decision + next_action + directives, state persist, pack summary. Posting permission hamesha `False`.
- **Prompt engine wiring** — `reel_factory.py` (hero/line/editing photo + `script_lines` research), `dynamic_prompt_engine.py` (local + LLM script prompt mein channel/kind recipe; research directives capped/scrubbed), `nightly_pack.py` (prompts mein learning research + pack `qualityLearning`), `nightly_run.py` (pehle/analytics ke baad/jobs ke baad ledger update), `generation_jobs.py` (`_prepare_run_item` directives + job copy), `supabase_sync.py` (pack merge + owner_feedback persist).
- **Frontend (sirf quality ke liye minimal change, reason + proof):** `app.js` Final OK/Dobara owner_feedback aur Analysis Channel Intelligence block; `deploy/app.js` mirror; `tests/frontend-quality-learning-26dec.test.js` 4/4 PASS. Frontend v9/v10 ka baaki koi hissa nahi chhua.
- **Naye tests:** `pipeline/tests/test_quality_baaki_26dec.py` 17 PASS (recipes/banned-safe, references sach, fail→seekh→badla prompt, owner reject/approve, views honesty, secret scrub, prepare/job research, nightly pack research, merge/apply persist, anti-repeat chain, song plan) aur JS test 4 PASS.
- **Proof tool:** `tools/quality_proof_26dec.py` → `docs/archive/2026-12/QUALITY-PROOF-26DEC.json`.
- **Repo health budget:** naye grep test + 2 annotated optional-import `except: pass` ke liye wajah ke saath update; `test_c46_c49_repo_health_24dec.py` PASS.
- **Purani shartein / gates:** `POSTING_ENABLED=false`, owner Final OK ka taala, photo proof gate, lyric >=0.85 gate, draft route photo BAN, RamTech bina proof carry band, no cron, no Netlify/paid, no secret touch — sab waise hi. Koi gate dheela nahi kiya. Song chain files/fix (`60c781a`) chhue nahi, sirf upar wiring hui.

---

## 5. PROOF (side-by-side + anti-repeat + learning + tests)

**Full proof JSON:** `docs/archive/2026-12/QUALITY-PROOF-26DEC.json` (old/new prompt poora text, hashes, directives, media audit, refs).

### 5A. Script prompt pehle vs baad (actual `generate(use_llm=False)` code-path; LLM/photo live NOT VERIFIED)

| Channel/kind | Old hash → New hash | Old prompt len → New | Naya asal hissa (`Recipe:`) |
|---|---|---|---|
| Snap shayari | `0361c0ae089bf9d7` → `84193558743c9d8d` | 559 → 1360 | `Recipe: 0-2s pehla frame + hook..., Mushaira/kinetic stage tone: 4-6 chhoti line, sirf Devanagari..., Hook: ..., Voice/Caption/BAN...` |
| Snap bakchodi | `a4ce5ceb29d0eddd` → `54027fa4ae3f7b00` | 560 → 1355 | `Recipe: ... Situation pehle, phir ek ulta punchline, aakhir mein sawal/tag; asli hostel/college/ghar ka specific pal...` |
| RamTech ramtech | `2a5d41a8c607b2d9` → `32eca40145a9213a` | 389 → 1056 | `Recipe: 0-2s ek occupation ka unique dard; 2-8s manual kaam ka asar; 8-15s system demo/proof..., soft polite Hinglish explainer...` |
| Editing editing | `ea09330abfb9e51e` → `a2190e122a727705` | 413 → 983 | `Recipe: 0-2s raw/before shot ya technique hook; 2-8s ek clear editing step; 8-15s after/result..., Har reel nayi technique...` |

(Exact old/new hashes + full prompt strings proof JSON `prompt_before_after.script_prompt` mein hain; char counts wahan se.)

**Photo prompt recipe (code-path valid; asal image generate local nahi hui):**
- Snap shayari: 540 chars valid, suffix `Composition: person one side, empty wall or sky opposite for overlay, eye-level 35mm, face sharp.`
- Snap bakchodi: 707 chars valid, hostel/college real setting, face+hands inside frame, clean background.
- RamTech: 704 chars valid, real small-business workplace, owner/customer/phone clear, medium 35mm daylight, clean background.
- Editing: 627 chars valid, one clear subject, depth, clean background, before/after ke liye frame ready; video motion asal Pillow effect.
- `line_prompt` 24/24 distinct per kind (shayari/bakchodi/ramtech/song), recipe suffix present, shayari lyric prompt 889 <= 900 (e2e test PASS).

### 5B. Anti-repeat proof

- History hit: pehla hash `9ac077a1ece14f1f`, dusra (history=[first]) `06229ef596318d8f`; `hash_changed=true`, `repeat_90d=false`, `dedupe_attempts=2`, naya hash purani history mein nahi.
- 4-generation chain (same topic/seed, history badhti hui): hashes `525f...`, `8412...`, `3215...`, `2186...` — sab 4 distinct, koi repeat_90d nahi; dedupe attempts `1,2,3,5`.
- Kind alag: shayari `e034...`, bakchodi `4320...`, song `2499...` — 3/3 distinct, recipe present.
- **Note:** ye local code-path proof hai; asal 50-60 rendered effect/format live ledger proof run #88/state par pending (jhootha PASS nahi).

### 5C. Fail → seekh → badli generation (asal loop)

Input state: Snap ke 2 blocked jobs (PHOTO_GATE), Editing ka owner reject (`ai_before_after`), RamTech ka 1 done.
- Ledger: `attempts=4`, owner feedback record hua; Snap decision: `'bakchodi/real_photo' band; naya format/angle chuno — ...`; Editing: `'reel/ai_before_after' band ... owner approve=0, reject=1`; RamTech: `'ramtech/real_photo' family par naya topic`.
- Agla prompt (same topic/seed):
  - Snap: directive `"'bakchodi/real_photo' 2 baar fail (PHOTO_GATE) — photo gate fail — scene line se seedha jodo, chehra frame mein, overlay ke liye jagah"` prompt mein juda; hash `f39ce783ff59b085` → `86cba425e5eb937e` (**changed**).
  - Editing: directive `"'reel/ai_before_after' owner ne reject kiya (1 baar) — woh format band karo, naya format/angle lo"`; hash `b171373676c61e2c` → `483324a23191d54a` (**changed**).
  - RamTech: directive `"'ramtech/real_photo' chala (pass x1) — usi family ka naya topic/angle, exact copy nahi"`; hash `a1feaf3bba7345d7` → `988f1332edb148e3` (**changed**).
- Views data: bina metric `"views/retention data nahi mila — andaze se number nahi"`; asal numeric rows par `"views data: 'shayari' median 1350, n=3"` → directive `"views data: 'shayari' aage ..."`. Missing metric ko fake 0 nahi banaya.
- Pack prompt mein bhi `Seekh (pichhle posts se): ...` aaya (`test_nightly_pack_research_aur_quality_learning` PASS).

### 5D. Tests / build checks (actual outputs)

- Focused regression run (targeted files): `test_dynamic_prompt_hardening` 58 OK, `test_reel_factory` 27 OK, `test_song_two_mp4` PASS (long 32.0s/teaser 30.0s), `test_run81_prompt_hash_jad` 15 PASS, `test_nightly_pack_hardening` 65 OK, `test_nightly_run_hardening` 73 OK, `test_run75_parat_kholo` 46 PASS, `test_run78_jad` 24/24, `test_run79_system_fix` 38/38, `test_run81_live_gaps` 37 PASS, `test_run82_generation_jad` 20/20, `test_apply_batch7` 30/30, `test_reel_factory_hardening` 11 OK, `test_laneE_reel_generation` 20 OK, `test_hissaC_24dec` 45 OK, `test_backend_abc_14dec` 20 OK, `test_e2e_mock_23dec` 9 PASS, `test_tab_qa_backend` 47 pass, `test_c46_c49_repo_health_24dec` PASS.
- Naye test: `pipeline/tests/test_quality_baaki_26dec.py` **17/17 PASS**; `tests/frontend-quality-learning-26dec.test.js` **4/4 PASS**.
- **Full prepush (final):** `PREPUSH HISAB: pipeline 357/357 PASS, JS 10/10 PASS, secret scan PASS`.
- **Fresh clone patch apply:** `git clone` + checkout `e1f9459` + `git am run88-song-quality-26dec.patch` → **AM_OK**, dono commits apply; fresh clone mein `test_quality_baaki_26dec.py` 17 OK, `frontend-quality-learning-26dec.test.js` 4 PASS, `test_song_auto_run88_26dec.py` 18 OK (**PASS**).

---

## 6. QUALITY NUMBER — AB KAHAN

- **Asal video quality number: NOT MEASURED (pehle bhi nahi, ab bhi nahi).** Wajah: local koi asal MP4/MP3/image/Approval package nahi hai; run #85-87 media aur run #88 live media owner/GitHub Actions ke paas hai. Isliye 100 mein number ya "80 ho gaya" ka daava **nahi**.
- Jo pakka local result hai (ginati, andaza nahi):
  - References: **6/6 text-only opened, 0/6 video watched** (sach report).
  - Recipes: 3 channels + 5 kind briefs distinct; photo prompts 4/4 strict-gate valid; line prompts 24/24 distinct per kind.
  - Prompt before/after: **4/4 channel samples hash changed**, recipe present.
  - Learning: **3/3 channels ka agla prompt badla** (directive prompt mein), snap/editing/ramtech decision bana; missing views par koi fake number nahi.
  - Anti-repeat: **4/4 chain hashes distinct**, history hit par naya hash, 3/3 kind hashes distinct.
  - Live proofs: **0/3 verified** (Cloudflare FLUX.2 photo Approval, asal MP4+MP3, Chotu live) — NOT VERIFIED.
- Matlab code-path quality engine taiyaar hai, par owner ka 80/100 ka asli kasauti run #88 ke asal media/audit ke bina claim nahi kiya ja sakta. Agla kadam: run #88 chalao → asal media kholo → audit score do; jo bhi fail mile use quality ledger + recipe loop mein daalo.

---

## 7. BAAKI BACHA (kaun karega)

**Owner / live run ke bina possible nahi (NOT VERIFIED):**
1. Run #88 live media: Cloudflare FLUX.2 photo Approval mein dikhe, asal MP4 chale + MP3 baje, Chotu live jawab de — local secrets/state/network nahi, isliye verify nahi hua.
2. Run #85-87 aur run #88 ke asal videos/images/MP3 ka frame-by-frame audit + har channel 100 mein number — media local nahi mila; owner/GitHub Actions run ke baad hi hoga.
3. Reference videos ke frames/transitions/voice player mein dekhna — text-only mila, video frames nahi; owner ya browser access se baaki visual details verify karo (Dcx ka page text owner layout se match nahi hua).
4. Song painting route (Khat-level per-line painting + 5-sec clips) ka live switch: recipe ready + prompt function ready, par default photo route par live proof ke bina nahi bheja; pehle run #88 par painting provider route ka proof chahiye.
5. Snap kinetic poster render layout (one-side speaker, red/cream card, giant last word) aur RamTech system map/demo render polish: recipe codified, asal renderer switch live proof pending.
6. AI/LLM script ka live call proof: yahan `use_llm=False` local code-path proof hai; LLM quota/keys run #88 par.

**Owner ke kadam (system ki kami se alag):**
- FrameWala ka YouTube channel banana (owner).
- Meta RamTech Request review (owner).
- `PIXABAY_API_KEY` secret verify (owner/GitHub Secrets).
- `META_TOKEN_ISSUED_AT` set/verify karna (owner).
- Run #88 chala kar media dekhna aur Final OK dena; posting tab bhi `POSTING_ENABLED=false` + owner Final OK dono ke bina nahi hogi.

---

## 8. PATCH

- Patch file: **`run88-song-quality-26dec.patch`** (project root, untracked; push/post nahi kiya).
- Base: `origin/main` **`e1f9459`**, branch **`run88-quality`**.
- Is patch mein 2 commits: `60c781a` (run #88 song fix — pehle se, chhua nahi) + naya quality commit (prompt recipes, learning loop, anti-repeat, owner feedback, Analysis Channel Intelligence, tests, proof JSON). Agar owner ne purana song patch laga rakha hai toh sirf doosra commit quality changes dega; fresh clone `e1f9459` par poora patch ek saath lagta hai.
- Core quality commit: **15 files changed, +2832 / -22** (app.js + deploy/app.js mirror aur proof JSON dono isi 15 mein); ye report file alag se patch mein add hoti hai (total 16 files).
- Fresh clone apply check: **PASS** (base `e1f9459` + `git am` dono commits; new tests 17/17, JS 4/4, song regression 18/18).
- Push/post: **nahi kiya** — owner/Muse push karega; koi secret/token/.env nahi likha; koi paid/cron/Netlify/Madhav touch nahi.
