# Mercury review — brand_bible/broll_mockup/channel_formats/clip_engine/dynamic_prompt_engine/effect_recipe/framewala_variety/growth_pack/hook_rotation/human_ratio/p0_amal/pacing/real_photo_rules/remotion_render/safe_zones/telegram_chat_id (15 Dec 01:10 IST, 41,206 token)

## Muse verification (code mein jaancha)
- VERIFIED: safe_zones.check_box sirf forbidden-zone overlap jaanchta hai — canvas ke bilkul bahar wala box (9x16 aur thumb dono) ok pass ho jata hai, canvas-bounds jaanch hai hi nahi.
- VERIFIED: clip_engine.word_captions_ass words=None/missing start par crash (sorted+float(x["start"]) bina guard); concat_clips:252 audio_path file na ho toh chup-chaap bina audio video banata hai (silent loss); ken_burns_clip seconds=0 par 0.12/frames ZeroDivision.
- VERIFIED: brand_bible.validate_bible chans[ch] dict na ho toh .get par AttributeError — validator khud crash, controlled error nahi.
- GALAT/AADHA: broll_plan unknown channel par pehle check_format chalta hai jo FORMAT_RULES[channel] par KeyError deta hai — crash pakka par jagah QUERY_SEEDS nahi, check_format hai. hook_rotation write wali baat sahi (113-114, makedirs/atomic nahi) par Mercury ki line 145-158 galat — file kul 115 line hai.
- VERIFIED: channel_formats.check_format allowed-substring pass deta hai ("animation 2d fake" jaisa naam chal jayega), banned jaanch pehle hoti hai isliye painting/anime wala raasta band rehta hai.
- telegram_chat_id sirf test mein wired hai, production caller nahi (getUpdates read-only, token env se). Posting/upload bypass is batch mein nahi mila, secret hardcode nahi.

---
## Code Review Findings (ordered by severity)

### HIGH

1. **`pipeline/safe_zones.py:31-34` — false-pass: thumbnail boxes outside canvas never rejected**  
   `check_box(..., kind="thumb")` only tests overlap against `duration_badge` (line 33). A box that is completely offscreen or partially outside the 1280×720 canvas (e.g., `(1300, 700, 100, 100)`) passes cleanly. This lets malformed layouts bypass the safe-zone lock, contradicting the module’s stated purpose.

2. **`pipeline/clip_engine.py:114-120` — crash on `None`/malformed Whisper output**  
   `word_captions_ass()` expects a list of dicts with numeric `"start"`/`"end"`. If `words` is `None` (Whisper can return empty/None) or any item lacks those keys / has non-numeric values, `float(x["start"])` or `float(w["start"])` raises `TypeError`/`ValueError`/`KeyError`. No guard or empty-input fallback exists.

3. **`pipeline/clip_engine.py:180-188` — silent loss of specified audio track**  
   In `concat_clips`, `if audio_path and os.path.isfile(audio_path)` means a caller-supplied `audio_path` that does not exist is silently ignored; the video is produced without audio, with no warning or error. This is silent data loss for voiceover/music assets.

4. **`pipeline/brand_bible.py:28-34` — crash on malformed channel structure**  
   `validate_bible()` assumes `chans[ch]` is a dict when calling `.get(k)` (line 28) and that `ramtech["forbidden"]` is a list when calling `" ".join(...)` (line 34). A value such as `"channels": {"snap": "oops"}` raises `AttributeError`/`TypeError` instead of a controlled validation error.

### MEDIUM

5. **`pipeline/broll_mockup.py:29-31` — KeyError for unknown channel**  
   `broll_plan()` indexes directly into `QUERY_SEEDS[channel]` before `check_format` can give a friendly error. An invalid channel string causes `KeyError` (e.g., `"snapx"`). Should validate channel before access.

6. **`pipeline/dynamic_prompt_engine.py:104-105` — TypeError when `topic` is `None`/non-string**  
   In `local_generate`, `rng = random.Random(seed ... or _hash(topic + channel))` crashes with `TypeError` if `topic` is `None` or a non-string (e.g., int). No type validation on `topic`.

7. **`pipeline/pacing.py:21-23` — KeyError on missing shot fields**  
   `analyze_pacing()` accesses `s["start"]`, `s["end"]`, `s["visual"]` directly. Any shot missing these keys raises `KeyError`. Should validate shot schema before processing.

8. **`pipeline/growth_pack.py:17-18` — KeyError on missing `"start_s"`**  
   `_chapters()` sorts and accesses `s["start_s"]`; a segment dict without `start_s` (or `title`, line 22) crashes. No validation.

9. **`pipeline/hook_rotation.py:145-158` — write can fail if parent dir missing; no atomicity**  
   `HookState.pick()` writes JSON with `open(self.path, "w")` without ensuring the directory exists. Also, file is overwritten non-atomically; concurrent scheduled runs could interleave and lose history.

### LOW / Minor

10. **`pipeline/channel_formats.py:33-41` — overly permissive substring ``**  
    Allowed formats use `any(a in norm for a in allowed)`, so `"animation_2d_fake"` would pass because `"animation 2d"` is a substring of `"animation 2d fake"`. This is a weak check that may let unintended formats through. (Not currently exploitable, but conceptually false-pass.)

11. **`pipeline/broll_mockup.py:111-114` — `fallback_card` assumes `brand["colors"]` exists**  
    `channel_brand()` returns raw bible entry without verifying `colors`; if a bible omits `colors` (validation only tells `REQUIRED` includes it, but allows empty dict `{}`), `brand["colors"]["bg"]` raises `KeyError`. Edge case.

12. **`pipeline/clip_engine.py:9-11` — `ken_burns_clip` ZeroDivisionError when `seconds=0`**  
    `frames = int(seconds * 30)` yields `0`, then `0.12/frames` crashes. Not reachable via normal params, but no guard.

---

**Verification notes:**  
- No hardcoded secrets found — all API keys/tokens come from environment variables.  
- No shell injection detected — all `subprocess` calls use argument lists.  
- No posting/upload code present in this batch; network calls are limited to read-only API fetches (Pixabay/Pexels/LLM/Telegram `getUpdates`), all gated by env vars.  
- Cross-channel content rules appear distinct per channel; no cross-channel state leaks found in reviewed modules.