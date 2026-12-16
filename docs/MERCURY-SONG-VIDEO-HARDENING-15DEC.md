# Mercury draft — song_video hardening (15 Dec 2026)

Status: DRAFT, apply nahi hua. Mercury low, max 65536, 2 round kul 75,767 token.
R1 module poora aaya, test kata (finish=length). R2 test invented signature wala tha, as-is reject; neeche wala test asal signature par adapted hai, overlay par 14/14 PASS.

## Gap (probe se sabit, dedicated semantic hardening pehle nahi tha; sirf 14 Dec review tha)
- `_validate_label_safe` bidi U+202E / zero-width U+200B pass; lone surrogate par UnicodeEncodeError crash.
- `_safe_stem` collision: "a/b" aur "a_b" dono "a_b" — do job ek output overwrite.
- `_ff_path` colon/comma/bracket escape nahi — ffmpeg filter injection/tootna.
- Long gaana 1000s (LONG_MAX_SEC=900) poora render hone ke baad probe fail.
- `_word_layout` 40 shabd par 6 rows, caption zone overflow phir bhi success.
- `photo_manifest` bina jaanch passthrough; `_scrub_reason` gsk_/AIza/telegram/api_key: leak.
- `background_assets` assets symlink se bahar likh sakta tha.
- Unknown channel chup-chaap SnapBakchod label.
- Output sha file se dobara nahi milta tha; out_dir bahar ki file bhi valid.

## Behaviour (apply par)
- Bidi/zero-width/surrogate label/lyrics par ValueError; Devanagari ZWJ barkarar.
- Stem hash suffix se alag; ff_path escape; long >900s pehle reject; layout rows seema par ValueError.
- Manifest jaanch + secret redact; scrub chauda; assets symlink refuse.
- Channel lazmi aur known hona chahiye (caller generation_jobs channel deta hai — apply lane pakka kare).
- Output file out_dir ke andar + sha dobara mila kar jaanch.

## NOT VERIFIED
Asal ffmpeg render, Windows path, asal ACE gaana, threshold calibration. Kuch post/push/deploy nahi, posting taale band.

## Module (pipeline/song_video.py replacement draft)

```python
"""Gaane se DO alag MP4 — system wiring (ChatGPT Gate 6, 14 Dec).

Ek hi asal ACE gaana (audio) + per-line asal photo background se:
  long   = 1920x1080 16:9, poora gaana, YouTube ke liye
  teaser = 1080x1920 9:16, zyada se zyada 30s, Instagram ke liye
Ek file dono jagah kabhi nahi — alag bytes, alag SHA-256, alag
ffprobe jaanch har ek par. Ek bhi fail = status preview-ready nahi,
wajah saaf. Descriptor (p0_amal.song_outputs) saboot nahi hai;
saboot sirf asal MP4 + ffprobe hai.

16:9 frame: portrait photo ko kaat/upscale karke dhundhla karne ke
bajaye wahi photo poori unchai par beech mein, peeche usi ka blurred
bada roop (fill) — photo asal rehti hai, kinare khaali kaale nahi.
Lyrics screen par Rishabh ke Roman shabd, ek line ek samay,
shabd-dar-shabd reveal. Teaser gaane ke pehle 30s hi hai — jo line
us hisse mein aati hai wahi dikhegi, samay jhootha nahi kheenchta.
"""
import hashlib
import os
import re
import stat
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

TEASER_MAX_SEC = 30.0
# container rounding ki chhoot — render -t 30 par hi rukta hai
TEASER_PROBE_MAX_SEC = 30.5
LONG_MAX_SEC = 900.0
XFADE = 0.30

# Hardening / safety limits
MAX_LINES = 2000
MAX_LABEL_LEN = 200
MAX_STEM_LEN = 80
MAX_FILE_SIZE = 1 << 30          # 1 GiB
MAX_IMAGE_PIXELS = 50_000_000    # 50 MP
MAX_BG_COUNT = 100
MAX_BG_SOURCE_LEN = 200

# Bidi / zero-width control characters that are dangerous in labels
# (spoofing / hidden text).  ZWJ (U+200D) and ZWNJ (U+200C) are
# intentionally allowed because they are required for Devanagari
# conjuncts.
_BIDI_CONTROL_CODEPOINTS = frozenset({
    0x200E, 0x200F,          # LRM, RLM
    0x202A, 0x202B, 0x202C, 0x202D, 0x202E,  # LRE, RLE, PDF, LRO, RLO
    0x2066, 0x2067, 0x2068, 0x2069,  # LRI, RLI, FSI, PDI
    0x061C,                   # ALM
})
_ZERO_WIDTH_BANNED = frozenset({0x200B, 0xFEFF, 0x2060})  # ZWSP, BOM, WJ

# Characters that must be escaped inside an ffmpeg filter argument.
_FF_FILTER_SPECIAL = frozenset("':,;[]()%!^|&<>={}$@#`~*?")


def _regular_file_size(path):
    """Return size of a regular, non-symlink file, or raise ValueError."""
    if not isinstance(path, str) or not path:
        raise ValueError("path must be a non-empty string")
    if os.path.islink(path):
        raise ValueError("symlink not allowed")
    try:
        st = os.stat(path)
    except OSError:
        raise ValueError("file unreadable")
    if not stat.S_ISREG(st.st_mode):
        raise ValueError("not a regular file")
    if st.st_size < 0 or st.st_size > MAX_FILE_SIZE:
        raise ValueError("file too large")
    return st.st_size


def _sha256_file(path):
    _regular_file_size(path)
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return "sha256-" + h.hexdigest()


def _cover(img, w, h):
    """Cover-crop image to (w,h) with Lanczos downscale/upscale."""
    from PIL import Image

    if isinstance(w, bool) or isinstance(h, bool):
        raise ValueError("dimensions must be ints")
    if not isinstance(w, int) or not isinstance(h, int):
        raise ValueError("dimensions must be ints")
    if w <= 0 or h <= 0:
        raise ValueError("dimensions must be positive")
    if not hasattr(img, "width") or not hasattr(img, "height"):
        raise ValueError("image object malformed")
    scale = max(w / img.width, h / img.height)
    big = img.resize((int(img.width * scale) + 1,
                      int(img.height * scale) + 1),
                     Image.LANCZOS)
    x = (big.width - w) // 2
    y = (big.height - h) // 2
    return big.crop((x, y, x + w, y + h))


def _frame(img, w, h):
    """Ek background ko target frame mein. Portrait photo -> 16:9 mein
    blurred fill + beech mein poori photo; 9:16 mein seedha cover.
    Neeche dark scrim taaki lyrics padhe jayein."""
    from PIL import Image, ImageDraw, ImageFilter, ImageOps

    if not isinstance(w, int) or not isinstance(h, int) or w <= 0 or h <= 0:
        raise ValueError("frame dimensions invalid")
    if not hasattr(img, "width") or not hasattr(img, "height"):
        raise ValueError("image object malformed")
    if img.width * img.height > MAX_IMAGE_PIXELS:
        raise ValueError("image too large")

    try:
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Exception:
        raise ValueError("EXIF processing failed")

    if w > h and img.height > img.width:
        bg = _cover(img, w, h).filter(ImageFilter.GaussianBlur(48))
        fg_h = h
        fg_w = max(2, int(img.width * fg_h / img.height))
        fg = img.resize((fg_w, fg_h), Image.LANCZOS)
        bg.paste(fg, ((w - fg_w) // 2, 0))
        frame = bg
    else:
        frame = _cover(img, w, h)

    # scrim: neeche ka hissa gehra (lyrics zone), upar halka
    overlay = Image.new("L", (1, h), 0)
    px = overlay.load()
    for y in range(h):
        t = y / max(h - 1, 1)
        px[0, y] = int(215 * max(0.0, (t - 0.45) / 0.55) ** 1.3
                       + 70 * max(0.0, (0.18 - t) / 0.18))
    overlay = overlay.resize((w, h))
    black = Image.new("RGB", (w, h), (4, 4, 10))
    frame = Image.composite(black, frame, overlay)
    return frame


def _validate_label_safe(label, field="label"):
    if not isinstance(label, str):
        raise ValueError(f"{field} must be string")
    if len(label) > MAX_LABEL_LEN:
        raise ValueError(f"{field} too long")
    if any(ord(c) < 32 and c not in "\n\t" for c in label):
        raise ValueError(f"{field} contains control characters")
    for ch in label:
        o = ord(ch)
        if o in _BIDI_CONTROL_CODEPOINTS or o in _ZERO_WIDTH_BANNED:
            raise ValueError(
                f"{field} contains bidi/zero-width control characters")
        if 0xD800 <= o <= 0xDFFF:
            raise ValueError(f"{field} contains lone surrogate")
    return label


def _pill(frame, label):
    import reel_factory as rf
    from PIL import ImageDraw, ImageFont

    label = _validate_label_safe(label, "pill label")
    if not hasattr(frame, "width") or not hasattr(frame, "height"):
        raise ValueError("frame malformed")

    d = ImageDraw.Draw(frame, "RGBA")
    size = 40 if frame.height > frame.width else 36
    font = ImageFont.truetype(rf.SANS, size)
    tw = d.textlength(label, font=font)
    x0, y0 = 48, 64 if frame.height <= frame.width else 110
    rf._rr(d, [x0, y0, x0 + tw + 96, y0 + size + 32], 36,
           fill=(8, 10, 24, 165), outline=(255, 196, 96, 200), width=2)
    d.ellipse([x0 + 24, y0 + 22, x0 + 52, y0 + 50],
              fill=(255, 140, 40, 255))
    d.text((x0 + 68, y0 + (size + 32) // 2), label, font=font,
           fill=(255, 244, 224), anchor="lm")
    return frame


def _word_layout(line, w, h):
    """Line ke shabd target frame ke caption zone mein, centre.
    Returns (boxes, fontsize); box = {word,x,y}."""
    import reel_factory as rf
    from PIL import Image, ImageDraw, ImageFont

    if not isinstance(line, str) or not line.strip():
        raise ValueError("empty lyrics line")
    _validate_label_safe(line.strip(), "lyrics line")
    if isinstance(w, bool) or isinstance(h, bool):
        raise ValueError("layout dimensions invalid")
    if not isinstance(w, int) or not isinstance(h, int) or w <= 0 or h <= 0:
        raise ValueError("layout dimensions invalid")

    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    max_w = int(w * 0.86)
    base = 82 if h > w else 64

    words = line.split()
    if not words:
        raise ValueError("empty lyrics line")

    rows = None
    for size in range(base, 39, -4):
        font = ImageFont.truetype(rf.SERIF, size)
        space = probe.textlength(" ", font=font)
        rows, cur, cur_w = [], [], 0.0
        for word in words:
            ww = probe.textlength(word, font=font)
            if ww > max_w:
                raise ValueError("word too long for frame")
            add = ww if not cur else cur_w + space + ww
            if cur and add > max_w:
                rows.append((cur, cur_w))
                cur, cur_w = [(word, ww)], ww
            else:
                cur.append((word, ww))
                cur_w = add
        rows.append((cur, cur_w))
        if len(rows) <= 2:
            break
    else:
        raise ValueError("lyrics line too long for caption zone")

    line_h = int(size * 1.32)
    y = int(h * 0.76) - line_h * len(rows) // 2
    boxes = []
    for row, row_w in rows:
        x = (w - row_w) / 2
        for word, ww in row:
            boxes.append({"word": word, "x": round(x), "y": y})
            x += ww + space
        y += line_h
    return boxes, size


def _ff_path(path, base):
    """Escape a path for use inside an ffmpeg filter argument.

    ffmpeg filter grammar treats ``:`` `,`` ``;`` ``[`` ``]`` ``'``
    ``(`` ``)`` ``%`` ``!`` ``^`` ``|`` ``&`` ``<`` ``>`` ``=``
    ``{`` ``}`` ``$`` ``@`` ``#`` `` ` `` ``~`` ``*`` ``?`` as
    special.  Escape all of them so a path like ``x:y,z[0].txt``
    cannot break out of the filter or inject new filter clauses.
    """
    try:
        rel = os.path.relpath(path, base)
    except ValueError:            # alag drive — asal path hi do
        rel = str(path)
    rel = rel.replace("\\", "/")
    return "".join("\\" + ch if ch in _FF_FILTER_SPECIAL else ch
                   for ch in rel)


def _drawtext_chain(line, duration, tmp, w, h):
    """Shabd-dar-shabd: current sunehra, pehle wale cream."""
    import reel_factory as rf
    import uuid

    if isinstance(duration, bool) or not isinstance(duration, (int, float)):
        raise ValueError("invalid duration for drawtext")
    duration = float(duration)
    if not (duration > 0 and duration < float("inf")):
        raise ValueError("invalid duration for drawtext")
    if isinstance(w, bool) or isinstance(h, bool):
        raise ValueError("drawtext dimensions invalid")
    if not isinstance(w, int) or not isinstance(h, int) or w <= 0 or h <= 0:
        raise ValueError("drawtext dimensions invalid")

    boxes, size = _word_layout(line, w, h)
    timings = rf.word_timings(line, duration)

    if not isinstance(timings, list) or len(timings) != len(boxes):
        raise ValueError("word timings mismatch")
    for idx, tm in enumerate(timings):
        if not isinstance(tm, dict):
            raise ValueError("word timing malformed")
        start, end = tm.get("start"), tm.get("end")
        if (isinstance(start, bool) or isinstance(end, bool)
                or not isinstance(start, (int, float))
                or not isinstance(end, (int, float))):
            raise ValueError("word timing non-numeric")
        start_f, end_f = float(start), float(end)
        if not (start_f >= 0 and end_f >= 0
                and start_f <= duration and end_f <= duration
                and start_f <= end_f):
            raise ValueError("word timing out of bounds")

    # Unique run identifier to avoid collisions across segments
    uid = uuid.uuid4().hex
    parts = []
    for i, (box, tm) in enumerate(zip(boxes, timings)):
        tf = os.path.join(tmp, f"w{w}x{h}_{uid}_{i}.txt")
        try:
            fd = os.open(tf, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(box["word"])
        except OSError:
            raise ValueError("textfile creation failed")

        _regular_file_size(tf)

        base = (f"drawtext=fontfile={_ff_path(rf.SERIF, tmp)}"
                f":textfile={_ff_path(tf, tmp)}"
                f":fontsize={size}:x={box['x']}:y={box['y']}"
                ":shadowcolor=black@0.85:shadowx=3:shadowy=4"
                ":borderw=2:bordercolor=black@0.45")
        fade = f"min(1\\,(t-{tm['start']})/0.22)"
        parts.append(f"{base}:fontcolor=0xFFC860"
                     f":enable='between(t,{tm['start']},{tm['end']})'"
                     f":alpha='{fade}'")
        if tm["end"] < duration:
            parts.append(f"{base}:fontcolor=0xFFF3DC"
                         f":enable='between(t,{tm['end']},{duration})'"
                         ":alpha='1'")
    return ",".join(parts)


def _segments_for(lines, audio_dur, window_sec, strict_all=False):
    """(line_idx, duration) list window ke andar. Line ka hissa
    window se bahar ho toh kata hua hissa hi chalega.

    strict_all=True is used for the long video: every lyric line must
    appear even if its computed segment is shorter than 0.4s. In that
    case we raise instead of silently dropping the line.
    """
    if not isinstance(lines, list) or not lines:
        raise ValueError("lines must be a non-empty list")
    if not isinstance(audio_dur, (int, float)) or isinstance(audio_dur, bool):
        raise ValueError("audio duration must be numeric")
    audio_dur = float(audio_dur)
    if not (audio_dur > 0 and audio_dur < float("inf")):
        raise ValueError("audio duration must be finite positive")
    if not isinstance(window_sec, (int, float)) or isinstance(window_sec, bool):
        raise ValueError("window must be numeric")
    window_sec = float(window_sec)
    if not (window_sec > 0 and window_sec < float("inf")):
        raise ValueError("window must be finite positive")

    each = audio_dur / len(lines)
    segs, acc = [], 0.0
    for i in range(len(lines)):
        start, end = i * each, (i + 1) * each
        if start >= window_sec:
            break
        dur = min(end, window_sec) - start
        if strict_all and dur <= 0.4:
            raise ValueError("lyrics line segment too short for long video")
        if dur > 0.4:
            segs.append((i, round(dur, 3)))
            acc += dur
    return segs, round(acc, 3)


def _safe_stem(raw):
    s = str(raw)
    # Append a short digest of the raw value so that distinct inputs
    # (e.g. "a/b" vs "a_b") never map to the same stem.
    digest = hashlib.sha256(s.encode("utf-8", "replace")).hexdigest()[:8]
    s = s.replace("..", "").replace("/", "_").replace("\\", "_")
    s = "".join(ch for ch in s if ch.isalnum() or ch in "-_.")
    s = s[:MAX_STEM_LEN - 9].strip(".")
    return (s or "song") + "_" + digest


def _validate_bgs(bgs):
    from PIL import Image

    if not isinstance(bgs, list):
        raise ValueError("backgrounds must be a list")
    if not bgs or len(bgs) > MAX_BG_COUNT:
        raise ValueError("background count invalid")

    validated = []
    for item in bgs:
        if isinstance(item, str):
            if not item:
                raise ValueError("background path invalid")
            _regular_file_size(item)
            try:
                img = Image.open(item)
                img.load()
            except Exception:
                raise ValueError("background image corrupt or unreadable")
        elif hasattr(item, "width") and hasattr(item, "height"):
            img = item
            try:
                img.load()
            except Exception:
                raise ValueError("background image object unreadable")
        else:
            raise ValueError("background must be PIL Image or path string")

        if img.width <= 0 or img.height <= 0:
            raise ValueError("background image size invalid")
        if img.width * img.height > MAX_IMAGE_PIXELS:
            raise ValueError("background image too large")
        validated.append(img)
    return validated


def _validate_bg_source(src):
    if src is None:
        src = ""
    if not isinstance(src, str):
        raise ValueError("background_source must be a string")
    if len(src) > MAX_BG_SOURCE_LEN:
        raise ValueError("background_source too long")
    if any(ord(c) < 32 and c not in "\t" for c in src):
        raise ValueError("background_source contains control characters")
    _validate_label_safe(src, "background_source")
    return src


def _open_image_strict(path):
    from PIL import Image

    if not isinstance(path, str) or not path:
        raise ValueError("image path invalid")
    if os.path.islink(path) or not os.path.isfile(path):
        raise ValueError("image path must be regular file")
    try:
        img = Image.open(path)
        img.load()
    except Exception:
        raise ValueError("image corrupt or unreadable")
    if img.width <= 0 or img.height <= 0:
        raise ValueError("image size invalid")
    if img.width * img.height > MAX_IMAGE_PIXELS:
        raise ValueError("image too large")
    return img


def _cleanup_partial_files(out_dir, stem):
    """Remove any MP4/PNG artifacts for both long and teaser.
    Only regular, non-symlink files are removed."""
    for key in ("long", "teaser"):
        mp4 = os.path.join(out_dir, f"{stem}-{key}.mp4")
        try:
            st = os.lstat(mp4)
        except FileNotFoundError:
            st = None
        if st is not None and stat.S_ISREG(st.st_mode):
            try:
                os.remove(mp4)
            except OSError:
                pass

        try:
            for entry in os.listdir(out_dir):
                starts = (entry.startswith(f"{stem}-{key}-")
                          or entry.startswith(f".{stem}-{key}-"))
                if starts and (entry.endswith(".png") or entry.endswith(".mp4")):
                    full = os.path.join(out_dir, entry)
                    try:
                        st = os.lstat(full)
                    except FileNotFoundError:
                        continue
                    if stat.S_ISREG(st.st_mode):
                        try:
                            os.remove(full)
                        except OSError:
                            pass
        except OSError:
            pass


def _scrub_reason(text):
    if not isinstance(text, str):
        text = str(text)
    text = re.sub(r'(?i)(bearer\s+)[A-Za-z0-9._~+/-]+',
                  r'\1[REDACTED]', text)
    text = re.sub(r'\b(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b',
                  '[REDACTED]', text)
    text = re.sub(r'\b(AKIA[0-9A-Z]{16})\b',
                  '[REDACTED]', text)
    text = re.sub(r'\b(aws_secret_access_key|secret_access_key)\s*[:=]\s*\S+',
                  r'\1=[REDACTED]', text, flags=re.I)
    text = re.sub(r'\b(sk-[A-Za-z0-9_-]{12,})\b',
                  '[REDACTED]', text)
    text = re.sub(r'\b(gsk_[A-Za-z0-9_-]{20,})\b',
                  '[REDACTED]', text)
    text = re.sub(r'\b(AIza[0-9A-Za-z_-]{20,})\b',
                  '[REDACTED]', text)
    text = re.sub(r'\b(\d{8,10}:[A-Za-z0-9_-]{35})\b',
                  '[REDACTED]', text)
    text = re.sub(r'(?i)\b((?:x-api-key|api[_-]?key|apikey|api_token|'
                  r'access_token|auth_token))\s*[:=]\s*\S+',
                  r'\1=[REDACTED]', text)
    text = re.sub(r'(?i)([a-z][a-z0-9+.-]*://)[^/\s:@]+:[^/\s@]+@',
                  r'\1[REDACTED]:[REDACTED]@', text)
    text = re.sub(r'(?<![\w])/(?:[A-Za-z0-9._~-]+/)+[A-Za-z0-9._~-]+',
                  '[PATH]', text)
    text = re.sub(r'(?i)\b[a-z]:\\[^"\s<>|?*]+',
                  '[PATH]', text)
    text = re.sub(r'-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----',
                  '[REDACTED]', text, flags=re.S)
    text = re.sub(r'\b[A-Za-z0-9+/_-]{40,}\b',
                  '[REDACTED]', text)
    return text


def _sanitize_manifest_value(value, path):
    if isinstance(value, str):
        _validate_label_safe(value, path)
        return _scrub_reason(value)
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, list):
        return [_sanitize_manifest_value(v, f"{path}[{i}]")
                for i, v in enumerate(value)]
    if isinstance(value, dict):
        return {k: _sanitize_manifest_value(v, f"{path}.{k}")
                for k, v in value.items()}
    raise ValueError(f"{path} has unsupported type")


def _validate_photo_manifest(manifest):
    if manifest is None:
        return []
    if not isinstance(manifest, list):
        raise ValueError("photo_manifest must be a list")
    result = []
    for i, entry in enumerate(manifest):
        if isinstance(entry, dict):
            clean = {}
            for k, v in entry.items():
                if not isinstance(k, str):
                    raise ValueError(f"photo_manifest[{i}] key must be string")
                _validate_label_safe(k, f"photo_manifest[{i}].key")
                clean[k] = _sanitize_manifest_value(
                    v, f"photo_manifest[{i}].{k}")
            result.append(clean)
        elif isinstance(entry, str):
            _validate_label_safe(entry, f"photo_manifest[{i}]")
            result.append(_scrub_reason(entry))
        else:
            raise ValueError(f"photo_manifest[{i}] must be dict or string")
    return result


def _render_one(spec_key, spec, audio_path, lines, bgs, out_dir, stem,
                audio_dur, label):
    # Real spec key -> expected exact spec values.
    expected_kinds = {"long": "song_long", "teaser": "song_teaser"}
    expected_dims = {"long": (1920, 1080), "teaser": (1080, 1920)}
    expected_platforms = {"long": "youtube", "teaser": "instagram"}
    expected_aspects = {"long": "16:9", "teaser": "9:16"}

    if spec_key not in expected_kinds:
        raise ValueError("unknown spec key")
    if not isinstance(spec, dict):
        raise ValueError("spec must be dict")

    for key in ("w", "h"):
        val = spec.get(key)
        if isinstance(val, bool) or not isinstance(val, int) or val <= 0:
            raise ValueError("spec dimension invalid")
    w, h = spec["w"], spec["h"]
    if (w, h) != expected_dims[spec_key]:
        raise ValueError("spec dimension mismatch")

    for key in ("platform", "kind", "aspect"):
        val = spec.get(key)
        if not isinstance(val, str) or not val:
            raise ValueError("spec string field invalid")

    if spec["kind"] != expected_kinds[spec_key]:
        raise ValueError("spec kind mismatch")
    if spec["platform"] != expected_platforms[spec_key]:
        raise ValueError("spec platform mismatch")
    if spec["aspect"] != expected_aspects[spec_key]:
        raise ValueError("spec aspect mismatch")
    if spec_key == "teaser" and spec.get("max_sec") != TEASER_MAX_SEC:
        raise ValueError("teaser max_sec mismatch")

    if isinstance(audio_dur, bool) or not isinstance(audio_dur, (int, float)):
        raise ValueError("audio duration invalid")
    audio_dur = float(audio_dur)
    if not (audio_dur > 0 and audio_dur < float("inf")):
        raise ValueError("audio duration invalid")

    # Early rejection: long video must not exceed LONG_MAX_SEC.
    # Without this we would render the whole thing and only then fail
    # the probe — wasting quota and time.
    if spec_key == "long" and audio_dur > LONG_MAX_SEC:
        raise ValueError("audio duration exceeds maximum for long video")

    window = (min(TEASER_MAX_SEC, audio_dur) if spec_key == "teaser"
              else audio_dur)
    segs, total = _segments_for(lines, audio_dur, window,
                                strict_all=(spec_key == "long"))
    if not segs or total < 3:
        raise ValueError(f"{spec_key}: gaana bahut chhota "
                         f"({audio_dur}s) — MP4 nahi banega")

    if not isinstance(bgs, list) or not bgs:
        raise ValueError("backgrounds list empty")
    if not isinstance(label, str) or not label:
        raise ValueError("label invalid")

    from PIL import Image

    with tempfile.TemporaryDirectory(prefix=f"song_{spec_key}_") as tmp:
        seg_files, durations = [], []
        created_pngs = []
        mp4_tmp = None
        mp4_replaced = False
        try:
            for n, (idx, dur) in enumerate(segs):
                frame = _pill(_frame(bgs[idx % len(bgs)], w, h), label)
                big = frame.resize((int(w * 1.1), int(h * 1.1)),
                                   Image.LANCZOS)
                png = os.path.join(out_dir, f"{stem}-{spec_key}-{idx}.png")
                png_tmp = None
                try:
                    fd, png_tmp = tempfile.mkstemp(
                        dir=out_dir,
                        prefix=f".{stem}-{spec_key}-{idx}-",
                        suffix=".png")
                    os.close(fd)
                    big.save(png_tmp)

                    try:
                        st = os.lstat(png)
                    except FileNotFoundError:
                        st = None
                    if st is not None and not stat.S_ISREG(st.st_mode):
                        raise ValueError("output png path must be a regular file or absent")

                    os.replace(png_tmp, png)
                    png_tmp = None
                    created_pngs.append(png)
                finally:
                    if png_tmp is not None:
                        try:
                            os.unlink(png_tmp)
                        except OSError:
                            pass

                seg = os.path.join(tmp, f"seg{n}.mp4")
                pan = ("(iw-ow)*t/{d}" if n % 2 == 0
                       else "(iw-ow)*(1-t/{d})")
                vf = (f"crop={w}:{h}:x='{pan.format(d=dur)}':y='(ih-oh)/2',"
                      + _drawtext_chain(lines[idx], dur, tmp, w, h)
                      + ",unsharp=5:5:0.55:5:5:0.0,"
                        "eq=saturation=1.06:contrast=1.02,format=yuv420p")
                cmd = ["ffmpeg", "-y", "-v", "error", "-loop", "1",
                       "-framerate", "24", "-t", str(dur), "-i", png,
                       "-vf", vf, "-c:v", "libx264", "-crf", "17",
                       "-preset", "superfast", seg]
                try:
                    subprocess.run(cmd, check=True, cwd=tmp, timeout=300)
                except subprocess.TimeoutExpired:
                    raise ValueError("ffmpeg segment render timed out")
                except subprocess.CalledProcessError:
                    raise ValueError("ffmpeg segment render failed")
                seg_files.append(seg)
                durations.append(dur)

            if len(seg_files) > 1:
                total = round(sum(durations) - XFADE * (len(durations) - 1), 3)

            inputs = []
            for s in seg_files:
                inputs += ["-i", s]

            if len(seg_files) == 1:
                filt = "[0:v]format=yuv420p[vout]"
                prev = "0:v"
            else:
                parts, prev, offset = [], "0:v", 0.0
                for i in range(1, len(seg_files)):
                    offset += durations[i - 1] - XFADE
                    out = f"vx{i}"
                    parts.append(f"[{prev}][{i}:v]xfade=transition=fadeblack"
                                 f":duration={XFADE}:offset={offset:.2f}[{out}]")
                    prev = out
                filt = ";".join(parts) + f";[{prev}]format=yuv420p[vout]"

            mp4 = os.path.join(out_dir, f"{stem}-{spec_key}.mp4")
            fd, mp4_tmp = tempfile.mkstemp(
                dir=out_dir,
                prefix=f".{stem}-{spec_key}-",
                suffix=".mp4")
            os.close(fd)

            af = ("loudnorm=I=-14:TP=-1.5:LRA=11,"
                  f"afade=t=out:st={max(total - 1.2, 0):.2f}:d=1.2")
            cmd2 = ["ffmpeg", "-y", "-v", "error", *inputs, "-i", audio_path,
                    "-filter_complex", filt,
                    "-map", "[vout]", "-map", f"{len(seg_files)}:a",
                    "-c:v", "libx264", "-crf", "17", "-preset", "superfast",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                    "-af", af, "-t", f"{total:.2f}",
                    "-map_metadata", "-1", "-r", "24",
                    "-movflags", "+faststart", mp4_tmp]
            try:
                subprocess.run(cmd2, check=True, timeout=600)
            except subprocess.TimeoutExpired:
                raise ValueError("ffmpeg final render timed out")
            except subprocess.CalledProcessError:
                raise ValueError("ffmpeg final render failed")

            from media_probe import probe_media
            probe = probe_media(
                mp4_tmp, width=w, height=h, min_duration=3,
                max_duration=(TEASER_PROBE_MAX_SEC if spec_key == "teaser"
                              else LONG_MAX_SEC))
            if not isinstance(probe, dict):
                raise ValueError("video probe returned non-dict")
            if probe.get("ok") is not True:
                problems = probe.get("problems")
                msg = "video probe failed"
                if isinstance(problems, list):
                    msg += ": " + "; ".join(str(p) for p in problems)
                raise ValueError(msg)

            pdur = probe.get("duration")
            if pdur is None or isinstance(pdur, bool):
                raise ValueError("probe duration invalid")
            try:
                pdur_f = float(pdur)
            except (TypeError, ValueError):
                raise ValueError("probe duration invalid")
            if not (pdur_f > 0 and pdur_f < float("inf")):
                raise ValueError("probe duration invalid")
            if spec_key == "teaser":
                if pdur_f > TEASER_PROBE_MAX_SEC:
                    raise ValueError("teaser duration exceeds limit")
            else:
                if pdur_f > LONG_MAX_SEC:
                    raise ValueError("long duration exceeds limit")

            try:
                st = os.lstat(mp4)
            except FileNotFoundError:
                st = None
            if st is not None and not stat.S_ISREG(st.st_mode):
                raise ValueError("output mp4 path must be a regular file or absent")

            os.replace(mp4_tmp, mp4)
            mp4_tmp = None
            mp4_replaced = True

            _regular_file_size(mp4)
            byte_len = os.path.getsize(mp4)
            sha = _sha256_file(mp4)

            return {"platform": spec["platform"], "kind": spec["kind"],
                    "aspect": spec["aspect"], "width": w, "height": h,
                    "file": mp4, "artifact": os.path.basename(mp4),
                    "bytes": byte_len, "duration_sec": pdur_f,
                    "sha256": sha, "probe": probe, "ok": True}

        except Exception:
            if mp4_replaced:
                try:
                    mp4 = os.path.join(out_dir, f"{stem}-{spec_key}.mp4")
                    st = os.lstat(mp4)
                    if stat.S_ISREG(st.st_mode):
                        os.remove(mp4)
                except OSError:
                    pass
            if mp4_tmp is not None:
                try:
                    os.unlink(mp4_tmp)
                except OSError:
                    pass
            for png in created_pngs:
                try:
                    st = os.lstat(png)
                except FileNotFoundError:
                    continue
                if stat.S_ISREG(st.st_mode):
                    try:
                        os.remove(png)
                    except OSError:
                        pass
            raise


def render_song_outputs(job, lines, out_dir, audio_path, bgs=None,
                        bg_source="", vocal_report=None, alignment=None):
    """Do MP4 banao + dono ki ffprobe jaanch. Wapas:
    {status, outputs:{long,teaser}, quality, background_source,
     audio_sha256, duration_sec}
    status 'preview-ready' sirf jab dono probe pass + quality gate
    pass; warna 'preview-blocked-quality' + wajah outputs mein."""
    import p0_amal
    import reel_factory as rf
    from media_probe import probe_audio

    # ── job validation ────────────────────────────────────────────────
    if not isinstance(job, dict):
        raise ValueError("job must be a dict")
    if "id" in job:
        jid = job["id"]
        if isinstance(jid, bool) or not isinstance(jid, (str, int)):
            raise ValueError("invalid job id")
        jid_str = str(jid)
        if len(jid_str) > 64 or any(c in jid_str for c in "\n\r\t"):
            raise ValueError("invalid job id")
    if "channel" in job:
        ch = job["channel"]
        if not isinstance(ch, str) or not ch:
            raise ValueError("invalid channel")
        _validate_label_safe(ch, "channel")
    else:
        raise ValueError("channel is required")

    # Unknown channel must not silently fall back to SnapBakchod.
    if job["channel"] not in rf.CHANNEL_NAMES:
        raise ValueError(f"unknown channel: {job['channel']}")

    # ── lines validation ──────────────────────────────────────────────
    if not isinstance(lines, list):
        raise ValueError("lines must be a list, not a string or other kind")
    if not lines or len(lines) > MAX_LINES:
        raise ValueError("lyrics line count invalid")
    cleaned_lines = []
    for raw in lines:
        if not isinstance(raw, str):
            raise ValueError("lines must contain only strings")
        s = raw.strip()
        if not s:
            continue
        _validate_label_safe(s, "lyrics line")
        cleaned_lines.append(s)
    if not cleaned_lines:
        raise ValueError("lyrics lines nahi — gaana video band")
    lines = cleaned_lines

    # ── out_dir validation ────────────────────────────────────────────
    if not isinstance(out_dir, str) or not out_dir:
        raise ValueError("out_dir must be a string")
    if os.path.islink(out_dir):
        raise ValueError("out_dir must not be a symlink")
    try:
        os.makedirs(out_dir, exist_ok=True)
    except OSError:
        raise ValueError("out_dir could not be created")
    if not os.path.isdir(out_dir) or os.path.islink(out_dir):
        raise ValueError("out_dir is not a directory")

    # ── audio_path validation and probe ────────────────────────────────
    if not isinstance(audio_path, str) or not audio_path:
        raise ValueError("audio path must be a string")
    if os.path.islink(audio_path):
        raise ValueError("audio path must not be a symlink")
    _regular_file_size(audio_path)

    try:
        apr = probe_audio(audio_path)
    except Exception as e:
        raise ValueError("probe_audio failed") from e
    if not isinstance(apr, dict):
        raise ValueError("probe_audio returned non-dict")
    if apr.get("ok") is not True:
        problems = apr.get("problems")
        msg = "gaana audio ffprobe fail"
        if isinstance(problems, list):
            msg += ": " + "; ".join(str(p) for p in problems)
        raise ValueError(msg)
    dur = apr.get("duration")
    if dur is None or isinstance(dur, bool):
        raise ValueError("invalid duration")
    try:
        audio_dur = float(dur)
    except (TypeError, ValueError):
        raise ValueError("invalid duration")
    if not (audio_dur > 0 and audio_dur < float("inf")):
        raise ValueError("invalid duration")

    # ── backgrounds ───────────────────────────────────────────────────
    _bgs_injected = bgs is not None
    if bgs is None:
        bg_result = rf.backgrounds(job, len(lines), out_dir, lines)
        if not isinstance(bg_result, tuple) or len(bg_result) != 2:
            raise ValueError("backgrounds return malformed")
        bgs, bg_source = bg_result

    bgs = _validate_bgs(bgs)
    bg_source = _validate_bg_source(bg_source)

    # Batch16: injected backgrounds (test/internal raasta) file roop
    # mein save karke background_assets do, taaki generation_jobs
    # inhe visual asset bana kar song linkage ko de sake — bina-visual
    # BLOCKED niyam waisa hi rahega. Asal snap raasta (bgs=None,
    # photo_manifest wala) bilkul nahi badla: wahan manifest hi sach.
    background_assets = []
    if _bgs_injected:
        _bg_dir = os.path.join(out_dir, "assets")
        if os.path.islink(_bg_dir):
            raise ValueError("assets directory must not be a symlink")
        try:
            os.makedirs(_bg_dir, exist_ok=True)
        except OSError:
            raise ValueError("assets directory could not be created")
        if os.path.islink(_bg_dir):
            raise ValueError("assets directory must not be a symlink")
        for _i, _img in enumerate(bgs):
            _p = os.path.join(_bg_dir, f"song-bg-{_i + 1}.jpg")
            if os.path.islink(_p):
                raise ValueError("background asset path must not be a symlink")
            try:
                st = os.lstat(_p)
            except FileNotFoundError:
                st = None
            if st is not None and not stat.S_ISREG(st.st_mode):
                raise ValueError("background asset path must be a regular file or absent")
            fd, _tmp = tempfile.mkstemp(dir=_bg_dir, prefix=".song-bg-",
                                        suffix=".jpg")
            os.close(fd)
            try:
                _img.convert("RGB").save(_tmp, quality=92)
                os.replace(_tmp, _p)
            finally:
                try:
                    os.unlink(_tmp)
                except OSError:
                    pass
            background_assets.append({
                "path": _p,
                "source": bg_source or "injected-background",
                "rights": "own-generated"})

    # WP7: hardcoded voice daava band — flags job se, sirf asal
    # jaanch True ho tabhi; timing_source sach bataega
    if isinstance(vocal_report, dict):
        _vocal = vocal_report.get("status") == "VOCAL_OK"
        _voice = _vocal
    else:
        _voice = job.get("voice") is True
        _vocal = job.get("vocal_verified") is True
    if isinstance(alignment, dict):
        _align = alignment.get("status") == "ALIGNED"
    else:
        _align = job.get("lyric_alignment_verified") is True
    timing_source = "sung-verified" if _align else "estimated"
    audio_meta = {"kind": "ace-step-generated-song", "file": audio_path,
                  "voice": _voice, "vocal_verified": _vocal,
                  "lyric_alignment_verified": _align,
                  "timing_source": timing_source}
    gate = rf.quality_gate(bgs, lines, "song", audio_meta,
                           bg_source=bg_source)

    # ── quality gate strictness ────────────────────────────────────────
    if not isinstance(gate, dict):
        raise ValueError("quality gate malformed")
    ok_flag = gate.get("ok")
    if ok_flag is not True and ok_flag is not False:
        raise ValueError("quality gate ok must be boolean")
    gate_reasons = gate.get("reasons")
    if not isinstance(gate_reasons, list) or \
       not all(isinstance(r, str) for r in gate_reasons):
        raise ValueError("quality gate reasons must be list of strings")
    reasons = [_scrub_reason(r) for r in gate_reasons]
    gate_out = dict(gate)
    gate_out["reasons"] = reasons

    # ── spec validation ────────────────────────────────────────────────
    specs = p0_amal.song_outputs()
    if not isinstance(specs, dict):
        raise ValueError("song_outputs malformed")
    for key in ("long", "teaser"):
        if key not in specs or not isinstance(specs[key], dict):
            raise ValueError("song_outputs missing key or malformed")

    # ── stem and label ────────────────────────────────────────────────
    stem = _safe_stem(job.get("id") or "song")
    channel_name = rf.CHANNEL_NAMES[job["channel"]]
    label = f"{channel_name}  ·  {rf.KIND_LABELS.get('song', 'Gaana')}"
    label = _validate_label_safe(label, "label")

    # ── photo_manifest validation ─────────────────────────────────────
    photo_manifest = _validate_photo_manifest(job.get("photo_manifest"))

    # ── render both ───────────────────────────────────────────────────
    from concurrent.futures import ThreadPoolExecutor

    outputs = {}
    errors = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = {key: pool.submit(_render_one, key, specs[key],
                                 audio_path, lines, bgs, out_dir,
                                 stem, audio_dur, label)
                for key in ("long", "teaser")}
        for key, fut in futs.items():
            try:
                outputs[key] = fut.result()
            except Exception as e:
                errors[key] = e

    if errors:
        _cleanup_partial_files(out_dir, stem)
        first = next(iter(errors.values()))
        raise ValueError("song render failed") from first

    # ── validate outputs ───────────────────────────────────────────────
    entry_valid = {"long": False, "teaser": False}
    out_dir_abs = os.path.abspath(out_dir)
    for key in ("long", "teaser"):
        entry = outputs.get(key)
        if not isinstance(entry, dict):
            reasons.append(f"{key} output malformed")
            continue

        valid = True
        if entry.get("ok") is not True:
            reasons.append(f"{key} ffprobe fail")
            valid = False

        for field in ("sha256", "file"):
            val = entry.get(field)
            if not isinstance(val, str) or not val:
                reasons.append(f"{key} {field} missing or invalid")
                valid = False

        if valid:
            try:
                _regular_file_size(entry["file"])
                # File must be inside out_dir.
                file_abs = os.path.abspath(entry["file"])
                if not (file_abs == out_dir_abs
                        or file_abs.startswith(out_dir_abs + os.sep)):
                    reasons.append(f"{key} output file outside out_dir")
                    valid = False
                else:
                    # Recompute sha256 from the actual file — the entry
                    # alone is not proof.
                    actual_sha = _sha256_file(entry["file"])
                    if actual_sha != entry["sha256"]:
                        reasons.append(f"{key} sha256 mismatch")
                        valid = False
            except Exception:
                reasons.append(f"{key} output file missing or invalid")
                valid = False

        probe = entry.get("probe")
        if not isinstance(probe, dict):
            reasons.append(f"{key} probe result missing")
            valid = False
        elif probe.get("ok") is not True:
            problems = probe.get("problems")
            if isinstance(problems, list):
                reasons.append(f"{key} ffprobe fail: "
                               + "; ".join(_scrub_reason(str(p))
                                           for p in problems))
            else:
                reasons.append(f"{key} ffprobe fail")
            valid = False

        if valid:
            entry_valid[key] = True

    long_sha = outputs.get("long", {}).get("sha256")
    teaser_sha = outputs.get("teaser", {}).get("sha256")
    empty_sha = not (isinstance(long_sha, str) and long_sha
                     and isinstance(teaser_sha, str) and teaser_sha)
    same = (isinstance(long_sha, str) and isinstance(teaser_sha, str)
            and long_sha == teaser_sha)

    if empty_sha:
        reasons.append("sha256 missing for one or both outputs")
    if same:
        reasons.append("long aur teaser ek hi file nikli — alag "
                       "MP4 shart fail")

    ok = bool(ok_flag and not empty_sha and not same
              and entry_valid["long"] and entry_valid["teaser"])

    # ── audio sha (already validated, but recompute) ───────────────────
    audio_sha = _sha256_file(audio_path)

    teaser_dur = outputs.get("teaser", {}).get("duration_sec")
    if (isinstance(teaser_dur, bool)
            or not isinstance(teaser_dur, (int, float))
            or not (teaser_dur > 0 and teaser_dur < float("inf"))):
        teaser_dur = outputs.get("long", {}).get("duration_sec")
        if (isinstance(teaser_dur, bool)
                or not isinstance(teaser_dur, (int, float))
                or not (teaser_dur > 0 and teaser_dur < float("inf"))):
            teaser_dur = None

    return {"status": "preview-ready" if ok
            else "preview-blocked-quality",
            "outputs": outputs, "quality": gate_out, "reasons": reasons,
            "background_source": bg_source,
            "audio_sha256": audio_sha,
            "timing_source": timing_source,
            "vocal_verified": _vocal,
            "lyric_alignment_verified": _align,
            "audio_duration_sec": audio_dur,
            "photo_manifest": photo_manifest,
            "background_assets": background_assets,
            "caption_segments": (
                __import__("song_lyric_alignment").caption_segments(alignment)
                if isinstance(alignment, dict) and _align else []),
            "duration_sec": teaser_dur}
```

## Test (pipeline/tests/test_song_video_hardening_15dec.py draft, adapted)

```python
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import song_video as sv
from PIL import Image

class T(unittest.TestCase):
    def test_bidi(self):
        with self.assertRaises(ValueError): sv._validate_label_safe("a\u202eb")
    def test_zw(self):
        with self.assertRaises(ValueError): sv._validate_label_safe("a\u200bb")
    def test_surrogate(self):
        with self.assertRaises(ValueError): sv._validate_label_safe("a\ud800b")
    def test_zwj_pass(self):
        self.assertEqual(sv._validate_label_safe("क\u200dष"), "क\u200dष")
    def test_stem_collision(self):
        self.assertNotEqual(sv._safe_stem("a/b"), sv._safe_stem("a_b"))
    def test_ff_path(self):
        p = sv._ff_path("/tmp/x:y,z[0].txt", "/tmp")
        self.assertIn("\\:", p); self.assertIn("\\,", p); self.assertIn("\\[", p)
    def test_long_too_long_early(self):
        spec = {"w":1920,"h":1080,"platform":"youtube","kind":"song_long","aspect":"16:9"}
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                sv._render_one("long", spec, os.path.join(td,"a.wav"), ["a"],
                               [Image.new("RGB",(10,10))], td, "s", 1000, "x")
    def test_layout_overflow(self):
        with self.assertRaises(ValueError):
            sv._word_layout(" ".join(["word"]*40), 1080, 1920)
    def test_layout_normal(self):
        boxes, size = sv._word_layout("abhi shok ke liye likhta hu", 1080, 1920)
        self.assertEqual(len(boxes), 6)
    def test_manifest_redact(self):
        out = sv._validate_photo_manifest([{"path":"a.jpg","api_key":"gsk_FAKE5678901234567890"}])
        self.assertNotIn("gsk_", str(out))
    def test_manifest_ok(self):
        m=[{"path":"a.jpg","rights":"own"}]
        self.assertEqual(sv._validate_photo_manifest(m), m)
    def test_manifest_malformed(self):
        with self.assertRaises(ValueError): sv._validate_photo_manifest("x")
        with self.assertRaises(ValueError): sv._validate_photo_manifest([123])
    def test_scrub(self):
        s = sv._scrub_reason("gsk_FAKE5678901234567890 AIzaFAKE345678901234567890123456789012 api_key: hunter2value")
        self.assertNotIn("gsk_", s); self.assertNotIn("AIza", s); self.assertNotIn("hunter2value", s)
    def test_unknown_channel(self):
        with tempfile.TemporaryDirectory() as td:
            p=os.path.join(td,"a.wav"); open(p,"wb").write(b"x"*100)
            with self.assertRaises(ValueError):
                sv.render_song_outputs({"id":"j","channel":"nope"}, ["a"], td, p)

if __name__ == "__main__":
    unittest.main()
```
