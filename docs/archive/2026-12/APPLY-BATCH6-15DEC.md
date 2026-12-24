# Apply batch 6 — reel/song full gate + edge/remotion/telegram/whisper (15 Dec 2026, VM copy)

Pehle batch: `APPLY-BATCH-15DEC.md` se `APPLY-BATCH5-15DEC.md` tak.
Laptop repo chhua nahi; koi network/post/deploy/push/secrets nahi;
naye Mercury draft nahi bane. Posting taale band: 17 Dec 2026 se
pehle kuch nahi, uske baad bhi sirf Rishabh ke final OK par.

## Asal pipeline mein applied (verify karke, andha nahi)
- `pipeline/reel_factory.py` (1772 -> 2967 line): draft doc ke splice
  order se function-level splice — Reel A -> A-corrected -> B -> C ->
  micro -> corrected-2 (quality_gate). Reel C ko poori file NAHI
  maana, sirf render/run/main hissa liya; `main()` CLI contract
  (--only/--out-name/--force-image) barkarar. Reel B ka
  `_read_wav_mono` alias chhoda (helper wala rakha, alias undefined
  `_read_wav_mono_helper` bulata tha). A ke duplicate constants
  (LINE_SCENES/_gradient/_rr/_text) asal code se diff karke dekhe —
  ek jaise the. Saare purane naam/signature barkarar, duplicate
  top-level def koi nahi. Batch-2 loud-block (probe_audio strict,
  missing/silent audio loud fail, music-bed fallback band) aur
  final `probe_media` acceptance barkarar; probe fail par
  `file=None` — caller `generation_jobs._run_reel` aur `run()`
  archive path is shape ke saath jaanche gaye (dono sambhaalte hain).
- `pipeline/song_video.py` (350 -> 928): song draft poori file ->
  song corrected -> corrected-2 `_render_one` -> song micro
  `_drawtext_chain`. `_segments_for` mein sirf optional
  `strict_all=False` juda, purana signature valid. Batch-2
  probe_audio ok/duration gate barkarar.
- `pipeline/edge_tts_tunnel.py` (70 -> 231),
  `pipeline/remotion_render.py` (72 -> 213): poori replacement,
  naam/signature/constants purane se mile hue verify.
- `pipeline/telegram_alert.py` (87 -> 238),
  `pipeline/telegram_chat_id.py` (122 -> 314): poori replacement.
  Madhav alert bot untouched — ye Channel Manager bot hai.
- `pipeline/whisper_captions.py` (270 -> 494): kaam ke dauraan
  apply-ready draft (`MERCURY-DEFECT4-WHISPER-GATE-15DEC.md`) mil
  gaya, woh bhi lagaya; batch-2 loud-block barkarar.

## Draft ki kamiyaan jo splice par sudhaari (andha nahi lagaya)
1. `script_lines` draft mein asal generation/fallback raasta gayab
   tha, diye lines par 8-line cap + dedupe tha — Defect 5 (poori
   lyrics) ulta ho jata aur QUEUE ke lines=None job toot-te.
   Strict jaanch barkarar rakhkar asal raasta wapas joda; diye
   lines cap/dedupe bina, duplicates samet order mein.
2. `_ensure_real_photo_prompt` draft sirf text clean karta tha —
   real-life photo style gayab (test_real_photo_rules ne pakda).
   Asal `real_photo_rules.ensure_real_photo_prompt` se joda.
3. `env` ko sirf `dict` maan-ne wali chook teen jagah:
   `telegram_alert._env` (env=None -> os.environ par hamesha
   dry-run), `telegram_chat_id.main` (token kabhi milta hi nahi),
   `reel_factory.current_lyrics`/`_env_dict`. Sab
   `collections.abc.Mapping` kiye.
4. Plain `import re` chook gaya tha (sirf `_re` alias tha, draft
   code `re.` use karta hai) — joda.
5. Test fixtures asal-jaisi ki, code ki sakhti nahi ghataayi:
   `test_brain_telegram` + `test_backend_def` mein asal-shape
   token; `test_enabled_sends` aur dry-run test mein
   `urllib.request.urlopen` ki jagah `_build_opener` patch —
   warna valid token par asal network ja sakta tha.

## Tests (offline, sab asal run)
- Naya `pipeline/tests/test_apply_batch6_15dec.py`: **26/26 PASS**
  (script_lines generation/cap-dedupe/malformed, ace env Mapping,
  quality truthy-voice/count, word_timings NaN, render missing
  audio, song strict segments, edge proxy/synth validation stub
  deps ke saath, remotion dry-run/secret-props, telegram
  dry/invalid-token/os.environ/kind-injection/429/chat-id,
  whisper clean-words/status).
- Poori suite `pipeline/tests/test_*.py` (45 files): 43 PASS.
  2 FAIL mile aur theek hue — `test_real_photo_rules` (upar #2,
  sudhaar ke baad PASS) aur `test_deploy_guard` (app.js/deploy
  sync usi dauraan doosre kaam se ho gaya, dobara PASS).
- Whisper + sudhaaron ke baad dobara: batch6 26/26, batch2
  17/17, reel_factory 6/6, song_video PASS, brain_telegram 6/6,
  upload_telegram_broll 12/12, backend_def 30/30,
  deploy_guard PASS, real_photo_rules 7/7.
- Suite mein `test_song_two_mp4` bhi PASS (long+teaser asal
  render+ffprobe). Edge TTS asal network run nahi hua
  (websockets/edge_tts VM par nahi, stub se validation jaanchi).

## Ab bhi draft / baaki
- Is batch ke listed drafts mein se koi draft nahi bacha.
- Defect 6 Supabase CAS: is batch ke scope se bahar tha (alag
  kaam chal raha tha, suite mein `test_supabase_cas_15dec` PASS
  dikha par uska hisaab usi kaam ka hai).
- Phase 2/3 runtime: nahi. Laptop push/CI: nahi hua — ye done
  nahi hai.

## Laptop copy list (is batch se)
`pipeline/reel_factory.py`, `pipeline/song_video.py`,
`pipeline/edge_tts_tunnel.py`, `pipeline/remotion_render.py`,
`pipeline/telegram_alert.py`, `pipeline/telegram_chat_id.py`,
`pipeline/whisper_captions.py`,
`pipeline/tests/test_apply_batch6_15dec.py`,
`pipeline/tests/test_brain_telegram.py`,
`pipeline/tests/test_backend_def.py`
(+ batch 1–5 ki files agar abhi tak copy nahi hui).
Phir laptop par upar wale tests, Rishabh ke naam commit, Rishabh
khud push, exact-SHA CI. Posting 17 Dec 2026 se pehle nahi, tab
bhi final OK par hi.
