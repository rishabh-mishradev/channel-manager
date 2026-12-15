# Apply Batch 18 — 10 Mercury draft asal code mein (15 Dec 2026)

Rishabh niyam: 10 draft ho gaye, pehle apply, phir naya gap. Is lane mein
laptop copy/commit/push/deploy/post/network/secrets/migration **nahi** hua.
Posting taale band: workflows mein `POSTING_ENABLED: "false"`,
`POSTING_NOT_BEFORE` default `2026-12-17` (IST floor, final OK alag).

## Test nateeja (VM, offline)

- Python **129/129 file PASS**, JS **13/13 file PASS**.
- Parallel run (4 worker) mein 126/129 + JS 13/13; 3 fail mein:
  - `test_laneE_reel_generation_15dec` aur `test_song_two_mp4` parallel
    mein 300s timeout — sequential dobara PASS (laneE 20/20, 67s;
    song-two-mp4 PASS, 213s, CI 300s seema ke andar).
  - `test_song_video` asal fail tha (neeche sudhaar 1), sudhaar ke baad PASS.
- Secret scan `tools/secret_scan.py --root .` **exit 0** (pehle naye
  telegram test/draft ke nakli token fixture par laal tha; fixture ko
  `AA-fake-…` roop diya, lambai wahi, test phir PASS).
- `app.js`/`index.html`/`styles.css` deploy mirror byte-identical.
- Badle hue saare Python module compile PASS.

## Kya juda (10 draft)

1. **Chotu co-pilot** (`pipeline/chotu_brain.py` naya, `nightly_pack.py`,
   `app.js`+deploy, `index.html`/`styles.css`+deploy): asal
   `_llm(prompt) -> (provider, text)` signature splice, prompt mein sawal +
   evidence saar (ginati/READY title, private text nahi, phone/email scrub),
   dedupe sawal-normalize par, `aiAnswers` list DONE/PARTIAL/FAILED,
   ek raat max 20 naye sawal. `nightly_pack.build_pack(ai_queue=...)`
   diye toh `aiAnswers` pack mein; **na diye toh SKIPPED — code-ready,
   flag-off, quota nahi jalta**. UI chain asal route Groq → Gemini →
   NVIDIA Nemotron (GLM/OpenRouter jhootha naam hata). Awaaz browser
   `speechSynthesis` (phone/laptop storage-zero, local LLM nahi), Hindi
   voice pehle, likha jawab poora, toggle + `chotu_voice` flag
   (record/rollback/kill-switch), default chalu.
2. **Guardrails** (`pipeline/guardrails.py`): malformed counts key/log par
   ledger broken + quarantine, cap reset nahi; kill galat type fail-closed;
   `record_publish` lockfile (10s timeout fail-closed, 300s stale),
   concurrent lost-update band; title email/phone/token/bidi redact.
3. **Legacy paths** (`pipeline/legacy_paths.py`): unsafe output/font naam,
   non-python `CM_TTS_PYTHON`, non-mapping env → RuntimeError; nested
   relative allowed; caller naam barkarar.
4. **Broll/mockup** (`pipeline/broll_mockup.py`): canonical topic, count=10
   par query repeat nahi, portrait usable-width ranking, canonical dedup,
   >1000 clips ValueError, bina source/credit/dims clip skip, animated
   reject, EXIF saare 8 orientation, caption/title scrub. Maujooda fixture
   mein dims jode, code dheela nahi.
5. **Telegram chat-id** (`pipeline/telegram_chat_id.py`): id `0`/bahut badi
   reject, naam mein nakli `TELEGRAM_CHAT_ID=` line be-asar, username
   niyam, ajnabee type `?`, date seema, token sirf ASCII.
6. **Media host** (`pipeline/media_host.py`, `supabase_sync.py` sirf
   `upload_media` bucket env): numeric/encoded/reserved IP host band,
   signedURL host+bucket+path+token milan lazmi, hashtag >30 aur
   location_id >20 digit band, litterbox fname cap.
7. **Asset registry** (`pipeline/asset_registry.py`): SHA normalize, junk
   entry fail-closed, khaali job_id blocked, meta secret redact, 2000+ meta
   blocked, asset_id sha-derived, insert response poori row verify,
   SUPABASE_URL sirf saaf https origin. 2 maujooda mock poori row wale.
8. **Song factory** (`pipeline/song_factory.py`): bare-string/section-only/
   blank-singing lyrics reject, malformed/duplicate/divergent weekly state
   aur forged record CONFLICT bina mutation, done gaana resurrect nahi,
   provider malformed par wait, ACE fn_index/unknown-key/huge-lyrics reject.
9. **Telegram alert** (`pipeline/telegram_alert.py`): token/chat_id ASCII,
   space wala canonical, text se token/chat_id redact + bidi saaf,
   dry-run payload chat_id `<chat-id-redacted>` (koi caller asal chat_id
   dry payload se nahi padhta — jaancha), truncate poori 4096, JSON 429
   par bhi ek retry, retry_after 30s clamp, bad env crash nahi.
10. **Whisper captions** (`pipeline/whisper_captions.py`): bool/string
    timestamp aur >15s ek shabd drop, bidi/ASS override saaf (ZWNJ/ZWJ
    barkarar — Devanagari shaping), symlink audio reject, Groq text
    seemit + words milan, galat `WHISPER_MODEL` par route fail.

## Poori suite se pakde asal sudhaar (draft se aage)

1. **Song mirror status** (`song_factory.ensure_weekly_song_job`):
   posts copy `blocked` aur generation_jobs copy `queued` ho toh pehle
   CONFLICT aata tha, blocked gaana retry hi nahi hota tha
   (`test_song_video` fail). Ab same lyrics par blocked+queued = retry
   dono copy queued; done/rendered/running/waiting_for_* wali copy
   jeetegi, done resurrect nahi. 2 regression test jode (63/63).
2. **Asset media_ref locator** (`asset_registry.register`): wahi asset
   pehle media_url se, phir song package ref se register hota hai
   (generation_jobs → song_asset_linkage); media_ref badlav par metadata
   conflict se gaana blocked ho raha tha (`test_song_two_mp4` fail).
   media_ref locator hai, pehchan nahi — alag ref conflict nahi, purani
   entry sach; rights/source/content_type/thumbnail/audio sha par
   conflict barkarar. Regression test joda (55/55).
3. Mercury chookein har jode mein theek ki: invented `_llm` signature,
   broll portrait ranking ka jhootha daava, telegram test ka khaali-pass
   HTTP test (import gayab), asset bare-hex audio_sha par har gaana block,
   song asal persisted status par CONFLICT, ZWNJ/ZWJ hatane se Devanagari
   shaping tootna, guardrails env fail-open, media overflow numeric host.

## Behaviour badlav (owner ko batana hai)

- Chotu ke jawab awaaz mein bhi aayenge (toggle se band); UI mein
  GLM/OpenRouter nahi, NVIDIA Nemotron dikhega; backend ko sawal ke saath
  evidence saar jayega (private text nahi).
- Kharab ledger quarantine hoga, cap reset nahi; kill galat type = ON;
  lockfile banega; title redact hoga.
- Unsafe legacy naam / non-python TTS / non-mapping env → RuntimeError.
- Broll topic canonical lowercase; zyada count par query mein
  `"(variant N)"` suffix asal search mein jayega; caption/title truncate.
- Chat id `0`/bahut badi list mein nahi; ajnabee type `?`; chhota
  username khaali. Numeric/reserved IP media URL band; signed URL
  bucket/path na mile toh error; 31+ hashtag payload nahi banega;
  `SUPABASE_URL` mein path ho toh error.
- Khaali job_id register blocked; supplied rights/source conflict blocked
  (media_ref alag chalega); lambi meta/title/lyrics caps ke bahar reject;
  secret/phone/email meta redact; insert response mismatch error.
- Malformed/divergent weekly song state CONFLICT bina mutation; done/
  queued/running/rendered/waiting_* EXISTS, blocked/waiting/failed/
  qa_failed retry.
- Unicode/0 chat-id aur unicode token dry-run; space wala credential
  chalega; lamba Telegram alert 4096 tak; 429 clamp + JSON retry.
- Boolean/string timestamp aur >15s wala ek shabd caption se drop;
  symlink audio reject (words na diye hon toh symlink video bhi
  transcribe raaste par reject); galat/khaali `WHISPER_MODEL` par Groq
  route fail (workflow mein var set nahi, abhi asar nahi).

## NOT VERIFIED / sach

- **Chotu backend Worker deploy nahi, code bhi nahi bana** — client body
  evidence-ready hai, URL/flag bina rasta band. **Queue sync nahi**:
  `mgmtAIQueue` device-local hai, nightly tak queue pahunchane ka rasta
  nahi joda, tab tak nightly `aiAnswers` SKIPPED rahega. Live LLM jawab
  aur phone par Hindi awaaz quality verify nahi.
- Live Telegram/Meta/Litterbox/Supabase/Groq-Whisper/ACE/Kaggle/Pixabay
  (key park) kuch nahi chala; asal gaana/reel quality, caption 15s cap aur
  text-milan calibration, Windows laptop suite — sab NOT VERIFIED.
- Symlink escape (legacy dir ke andar symlink bahar), Windows reserved
  naam, asal multi-process/Windows lock, DNS rebinding, production state
  ke purane junk/divergent record — verify nahi.
- Draft doc files ab bhi "DRAFT ONLY" kehte hain; applied mark nahi kiya.

## Owner faisle baaki

1. Chotu: route kram Groq-pehle rakha hai (NVIDIA-pehle + naye route
   key/deploy faisla); queue sync + nightly wiring ki haan; backend
   Worker deploy ki haan + Settings URL; awaaz default chalu rakhein ya band.
2. Broll `"(variant N)"` query suffix aur caption truncate manzoor?
   `CM_TTS_PYTHON` mein `py.exe` jaise naam reject rahen ya allow?
3. Asset: additive meta (purani khaali value par nayi jaankari store nahi
   hoti), junk purani entry par poora check blocked, `media_ref` 2000+
   char blocked, `channel_manifest.asset_check` bare-hex wrapper sudhaar,
   ACE duration bound (10–600 banam reel_factory 5–300), `javascript:`
   media_ref block karna hai ya nahi, lyrics caps (title 200/line 2000/
   500 line).
4. Whisper 15s cap/text-milan calibration pehle asal run par; symlink
   video side-effect; `WHISPER_MODEL` khaali par fail ya default.
5. Telegram date seema 2033 ke baad badhani padegi; hashtag gin-ti URL
   ke `#` bhi gin sakti hai.

## Laptop copy list (agla kadam, is lane mein nahi hua)

Naye (12): `pipeline/chotu_brain.py`,
`pipeline/tests/test_{chotu_brain,guardrails_hardening,legacy_paths_hardening,broll_mockup_hardening,telegram_chat_id_hardening,media_host_hardening,asset_registry_hardening,song_factory_hardening,telegram_alert_hardening,whisper_captions_hardening}_15dec.py`,
`tests/chotu-copilot-15dec.test.js`.
Badle (21): `app.js`, `deploy/app.js`, `index.html`, `deploy/index.html`,
`styles.css`, `deploy/styles.css`, `pipeline/{guardrails,legacy_paths,broll_mockup,telegram_chat_id,media_host,supabase_sync,asset_registry,song_factory,telegram_alert,whisper_captions,nightly_pack}.py`,
`pipeline/tests/test_asset_registry_supabase.py`,
`pipeline/tests/test_upload_telegram_broll.py`, `tests/chotu.test.js`,
ye report. Mercury draft docs pichle pattern se repo mein nahi jate.
Uske baad laptop test/commit, Rishabh ka push, exact-SHA CI.
