## Proven bugs (ranked)

### 1. Silent dropping of BEFORE/AFTER labels when no font exists — `clip_engine._vertical()`
**Lines 212–216**
```python
font = _font()
if label and font:
    vf += (f",drawtext=...")
```
If `_font()` returns `None`, the label is simply omitted; `_segment()` still succeeds and the final reel is produced **without any BEFORE/AFTER marker** — silent presentation data loss.

- **Failing scenario**: Container/image where `NotoSansDevanagari-Bold.ttf` / `DejaVuSans-Bold.ttf` / Windows fonts are absent (e.g., minimal Alpine image, or run on a machine without those paths). `before_after_reel()` returns a valid MP4, but the viewer sees two unlabelled clips; nothing warns “label could not be rendered.”

### 2. Crash on malformed analytics — `dynamic_prompt_engine.analytics_weight()`
**Lines 60–62**
```python
best = max(analytics, key=lambda a: (a.get("views", 0) + 20 * a.get("shares", 0)
                                     + 20 * a.get("saves", 0)))
```
If any analytics entry has explicit `None` values (e.g., `{"views": None, "shares": None, "saves": None}`), `20 * None` raises `TypeError`, crashing the whole prompt generation.

- **Failing scenario**: An analytics source returns nullable fields (common with partial DB rows): `local_generate()` → `analytics_weight()` → `TypeError: unsupported operand type(s) for +: 'NoneType' and 'int'`. This is plausible input, not a theoretical edge.

### 3. Long-title text truncation with no warning — `thumbnail_engine.render_thumbnail()`
**Lines 89–107**
The auto-fit loop only guarantees `widest <= 740 and len(lines) <= 3` at the break point. If that condition is never met after `size` drops to 44, the loop exits anyway and the code draws `lines[:3]` (line 104), silently cutting the remaining lines.

- **Failing scenario**: A 200-character Hinglish title that cannot fit into 3 lines at 44px → the produced PNG shows only the first 3 wrapped lines; the rest of the title is silently lost. The returned dict still reports `"lines": lines[:3]`, so no indication of truncation is given.

### 4. Zero-division crash — `clip_engine.ken_burns_clip()`
**Lines 22–23**
```python
frames = int(seconds * 30)
z = f"min(zoom+{0.12/frames:.6f},1.12)" ...
```
Calling with `seconds=0` (or negative) triggers `ZeroDivisionError` on `0.12/0` before ffmpeg is even invoked. The template path masks `0` via `float(kw.get("seconds") or 4)`, but any direct caller or non-template path can hit this.

- **Failing scenario**: `ken_burns_clip(image, "out.mp4", seconds=0)` → immediate crash, not a graceful error.

### 5. `concat_clips()` uses `probe()` fallback duration silently — `clip_engine.concat_clips()`
**Lines 244–245**
```python
dur = probe(c)["duration"] or 3.0
```
If `ffprobe` is missing or the source clip probe fails, the fallback `3.0` is used silently, producing a wrong-length segment. This is more of a silent-behaviour risk than a crash.

- **Failing scenario**: Machine with `ffmpeg` but no `ffprobe` (or a corrupted/unsupported clip): a 30-second source is silently truncated to a 3-second segment without any user-visible error.

---

## Claims I am NOT sure of

- **FFmpeg filter-path escaping on Windows**: `_ff_path()` (`\` → `/`, `:` → `\:`) and the `subtitles='...'` escaping in `whisper_captions.caption_video()` (line 198) are commonly cited patterns, but I cannot verify that they work across all ffmpeg versions / Windows temp paths with spaces.
- **Groq `whisper-large-v3-turbo` + `timestamp_granularities[]=word`**: The multipart construction (lines 90–100) looks plausible, but I can't verify the API contract without docs.
- **`faster-whisper` local fallback**: `model.transcribe(path, language=None)` behaviour on unpresent environments is assumed.
- **`brand_bible` fallback**: The `try/except` around `load_bible` silently falls back to `_FALLBACK_BRAND_BIBLE`; a misconfigured brand-bible file could mask channel-specific visual rules without warning. Not proven here.
- **Remotion dry-run**: `_tpl_remotion()` treats `dry_run` as an error; I can't confirm that's the intended business logic.

---

## Potential unexpected spend / publishing side-effects

- **LLM cascade in `dynamic_prompt_engine._llm()`** (lines 103–136): tries Groq → Gemini → NVIDIA, each consuming API quota. If GROQ key is missing but GEMINI/NVIDIA present, credits are spent without operator visibility.
- **`broll_search()`** (lines 59–94): hits Pixabay and Pexels with stored keys; no batching/rate-limit awareness beyond 429 handling.
- **`_groq_words()`** (lines 75–80): files >25MB are transcoded and sent to Groq; this is a real external API spend on every call.

No posting-gate bypass was found: nothing in these files writes to any channel platform; they only produce files and call APIs.