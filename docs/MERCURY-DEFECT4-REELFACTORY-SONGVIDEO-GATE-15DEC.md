# Mercury Defect4 reel_factory + song_video full gate — 15 Dec 2026

Duplicate check: latest memory + APPLY-BATCH2 padha. Apply batch 2 mein
sirf reel_factory audio loud-block aur song_video probe_audio gate asal
pipeline mein juda tha; ye draft uske baad ka untouched hissa hai.
Asal pipeline mein apply NAHI hua (apply worker alag). Kuch post nahi
hua, posting taale band.

Mercury kul 240,089 token (pehla combined reel length-truncated +
song 75,531; reel A/B/C + song corrected 112,861; reel A corrected
29,345; micro 7,671; corrected-2 12,534; song micro 2,147).

## Muse asal verification
- Pehle asal code probe: unknown kind/idx/env, payload negative,
  script string-lines, timing NaN, quality count mismatch/truthy voice
  fake-pass, render empty crash — sab pakke.
- Splice order probe: original reel_factory -> A -> A-corrected -> B ->
  C -> micro -> corrected-2; song draft -> song corrected ->
  corrected-2 -> song micro.
- Final probe 39/39 PASS + extra 9/9 PASS.
- Asal happy render: reel_factory RamTech 1-line MP4 preview-ready
  (final probe_media pass), song_video long 1920x1080 + teaser
  1080x1920 dono preview-ready, SHA alag.
- Corrected rounds se band chook: reel A clamp/coerce + layout tuple
  crash; ace_payload env Mapping; quality ramtech/editing invalid;
  Snap draft-source rule RamTech/Editing mockup par galat lagna;
  song _cover Image NameError/bool, drawtext int/token-word/spec-kind
  (asal song_long/song_teaser), textfile naam takkar.

## Apply karte waqt dhyaan (andha splice nahi)
1. Order wahi rakho jo upar hai; baad wala round pehle wale ko
   override karta hai. Reel C ka "complete file" note galat hai —
   woh sirf render/run/main hissa hai, poori file replace mat karo.
2. Reel A mein LINE_SCENES/_gradient/_rr/_text duplicate hain; asal
   constants/scene functions se diff karke hi rakho. Reel B mein
   _read_wav_mono do baar hai, ek hi rakho.
3. render_with_meta probe fail par file=None deta hai (partial delete);
   run()/caller archive path is shape ke saath jaanchna.
4. song _segments_for strict_all long mein <=0.4s/line par loud
   ValueError deta hai — lyric line chup-chaap nahi girti, par bahut
   zyada lines wala gaana render se pehle rukega; ye jaan-bujh kar hai.
5. Apply ke baad repo ke asal reel/song tests + naya fail-to-pass test
   chalana; ye draft probe repo test suite ka badal nahi hai.

Agla gap: edge_tts_tunnel.py + remotion_render.py (telegram_alert/
telegram_chat_id/whisper_captions bacha hissa uske baad).

---


## Song draft (pehla)

## 1. Splice / import notes

- Replace `pipeline/song_video.py` entirely with the file below.  
- Added module-level import: `stat` (stdlib) for regular-file checks.  
- No new third-party imports; all existing dependencies (`PIL`, `reel_factory`, `media_probe`, `p0_amal`, `concurrent.futures`) remain.  
- Kept every public function signature identical: `_sha256_file`, `_cover`, `_frame`, `_pill`, `_word_layout`, `_ff_path`, `_drawtext_chain`, `_segments_for`, `_render_one`, `render_song_outputs`.  
- Added internal helpers that are not part of the public surface: `_regular_file_size`, `_clean_lines`, `_safe_stem`, `_validate_bgs`, `_validate_bg_source`, `_validate_label_safe`, `_open_image_strict`, `_cleanup_partial_files`.  
- Changed `_segments_for` to accept an optional keyword argument `strict_all=False`; the original call signature remains valid.  
- `_render_one` now sets an explicit `timeout` on every ffmpeg subprocess and uses `tempfile.TemporaryDirectory` for automatic cleanup.  
- No deployment, posting, network, or secret-access calls are performed.

## 2. Complete code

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
    lowered = label.lower()
    for token in ("password", "passwd", "token", "secret",
                  "api_key", "bearer", "sk-", "ghp_", "akia"):
        if token in lowered:
            raise ValueError(f"{field} contains forbidden token")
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
    if not isinstance(w, int) or not isinstance(h, int) or w <= 0 or h <= 0:
        raise ValueError("layout dimensions invalid")

    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    max_w = int(w * 0.86)
    base = 82 if h > w else 64

    words = line.split()
    if not words:
        raise ValueError("empty lyrics line")

    for size in range(base, 40, -4):
        font = ImageFont.truetype(rf.SERIF, size)
        space = probe.textlength(" ", font=font)
        rows, cur, cur_w = [], [], 0.0
        ok = True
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
        # Accept if we have at most two rows, else try smaller font.
        if len(rows) <= 2:
            break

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
    """ffmpeg filter ke andar path: Windows C: wala colon filter
    parser ko todta hai, escape bhi nahi chalta (laptop ffmpeg 9
    par naapa) — tmp se relative path hi chalega, ffmpeg cwd=tmp
    rakha jata hai. Linux par bhi wahi raasta, koi farak nahi."""
    try:
        rel = os.path.relpath(path, base)
    except ValueError:            # alag drive — asal path hi do
        rel = str(path)
    return rel.replace("\\", "/").replace("'", "\\'")


def _drawtext_chain(line, duration, tmp, w, h):
    """Shabd-dar-shabd: current sunehra, pehle wale cream."""
    import reel_factory as rf

    if not isinstance(duration, float) or duration <= 0:
        raise ValueError("invalid duration for drawtext")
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
        if not isinstance(start, (int, float)) or not isinstance(end, (int, float)):
            raise ValueError("word timing non-numeric")
        start_f, end_f = float(start), float(end)
        if start_f < 0 or end_f > duration or start_f > end_f:
            raise ValueError("word timing out of bounds")

    parts = []
    for i, (box, tm) in enumerate(zip(boxes, timings)):
        tf = os.path.join(tmp, f"w{w}x{h}_{i}.txt")
        try:
            fd = os.open(tf, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(box["word"])
        except OSError:
            raise ValueError("textfile creation failed")

        # Verify textfile is a regular non-symlink file before using it.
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
    s = s.replace("..", "").replace("/", "_").replace("\\", "_")
    s = "".join(ch for ch in s if ch.isalnum() or ch in "-_.")
    s = s[:MAX_STEM_LEN].strip(".")
    return s or "song"


def _validate_bgs(bgs):
    from PIL import Image

    if not isinstance(bgs, list):
        raise ValueError("backgrounds must be a list")
    if not bgs or len(bgs) > MAX_BG_COUNT:
        raise ValueError("background count invalid")

    validated = []
    for item in bgs:
        if isinstance(item, str):
            if not item or os.path.islink(item) or not os.path.isfile(item):
                raise ValueError("background path invalid")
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
    """Remove any MP4/PNG artifacts for both long and teaser."""
    for key in ("long", "teaser"):
        mp4 = os.path.join(out_dir, f"{stem}-{key}.mp4")
        try:
            if os.path.isfile(mp4):
                os.remove(mp4)
        except OSError:
            pass
        # Remove all segment PNGs matching stem-key-*.png
        try:
            for entry in os.listdir(out_dir):
                if entry.startswith(f"{stem}-{key}-") and entry.endswith(".png"):
                    full = os.path.join(out_dir, entry)
                    if os.path.isfile(full):
                        os.remove(full)
        except OSError:
            pass


def _render_one(spec_key, spec, audio_path, lines, bgs, out_dir, stem,
                audio_dur, label):
    w, h = int(spec["w"]), int(spec["h"])
    window = (min(TEASER_MAX_SEC, audio_dur) if spec_key == "teaser"
              else audio_dur)
    segs, total = _segments_for(lines, audio_dur, window,
                                strict_all=(spec_key == "long"))
    if not segs or total < 3:
        raise ValueError(f"{spec_key}: gaana bahut chhota "
                         f"({audio_dur}s) — MP4 nahi banega")

    # Spec validation
    expected_dims = {"long": (1920, 1080), "teaser": (1080, 1920)}
    if spec_key not in expected_dims:
        raise ValueError("unknown spec key")
    if not isinstance(spec, dict):
        raise ValueError("spec must be dict")
    for key in ("w", "h"):
        val = spec.get(key)
        if not isinstance(val, int) or isinstance(val, bool) or val <= 0:
            raise ValueError("spec dimension invalid")
    if (w, h) != expected_dims[spec_key]:
        raise ValueError("spec dimension mismatch")
    for key in ("platform", "kind", "aspect"):
        val = spec.get(key)
        if not isinstance(val, str) or not val:
            raise ValueError("spec string field invalid")
    if spec["kind"] != spec_key:
        raise ValueError("spec kind mismatch")

    if not isinstance(bgs, list) or not bgs:
        raise ValueError("backgrounds list empty")
    if not isinstance(label, str) or not label:
        raise ValueError("label invalid")

    # Temporary directory for intermediate MP4 chunks.
    with tempfile.TemporaryDirectory(prefix=f"song_{spec_key}_") as tmp:
        seg_files, durations = [], []
        created_pngs = []
        try:
            for n, (idx, dur) in enumerate(segs):
                frame = _pill(_frame(bgs[idx % len(bgs)], w, h), label)
                from PIL import Image
                big = frame.resize((int(w * 1.1), int(h * 1.1)),
                                   Image.LANCZOS)
                png = os.path.join(out_dir, f"{stem}-{spec_key}-{idx}.png")
                big.save(png)
                created_pngs.append(png)

                seg = os.path.join(tmp, f"seg{n}.mp4")
                pan = "(iw-ow)*t/{d}" if n % 2 == 0 else "(iw-ow)*(1-t/{d})"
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
            af = ("loudnorm=I=-14:TP=-1.5:LRA=11,"
                  f"afade=t=out:st={max(total - 1.2, 0):.2f}:d=1.2")
            cmd2 = ["ffmpeg", "-y", "-v", "error", *inputs, "-i", audio_path,
                    "-filter_complex", filt,
                    "-map", "[vout]", "-map", f"{len(seg_files)}:a",
                    "-c:v", "libx264", "-crf", "17", "-preset", "superfast",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                    "-af", af, "-t", f"{total:.2f}",
                    "-map_metadata", "-1", "-r", "24",
                    "-movflags", "+faststart", mp4]
            try:
                subprocess.run(cmd2, check=True, timeout=600)
            except subprocess.TimeoutExpired:
                raise ValueError("ffmpeg final render timed out")
            except subprocess.CalledProcessError:
                raise ValueError("ffmpeg final render failed")

            from media_probe import probe_media
            probe = probe_media(
                mp4, width=w, height=h, min_duration=3,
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

            # Ensure file is regular non-symlink before reading size/SHA.
            _regular_file_size(mp4)
            byte_len = os.path.getsize(mp4)
            sha = _sha256_file(mp4)

            return {"platform": spec["platform"], "kind": spec["kind"],
                    "aspect": spec["aspect"], "width": w, "height": h,
                    "file": mp4, "artifact": os.path.basename(mp4),
                    "bytes": byte_len, "duration_sec": pdur_f,
                    "sha256": sha, "probe": probe, "ok": True}

        except Exception:
            # Remove any partially created MP4 for this spec, plus PNGs.
            try:
                mp4 = os.path.join(out_dir, f"{stem}-{spec_key}.mp4")
                if os.path.isfile(mp4):
                    os.remove(mp4)
            except OSError:
                pass
            for png in created_pngs:
                try:
                    if os.path.isfile(png):
                        os.remove(png)
                except OSError:
                    pass
            raise


def render_song_outputs(job, lines, out_dir, audio_path, bgs=None,
                        bg_source=""):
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

    # ── lines validation ──────────────────────────────────────────────
    if not isinstance(lines, list):
        raise ValueError("lines must be a list, not a string or other kind")
    if not lines or len(lines) > MAX_LINES:
        raise ValueError("lyrics line count invalid")
    cleaned_lines = []
    for raw in lines:
        s = str(raw).strip()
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
    if bgs is None:
        bg_result = rf.backgrounds(job, len(lines), out_dir, lines)
        if not isinstance(bg_result, tuple) or len(bg_result) != 2:
            raise ValueError("backgrounds return malformed")
        bgs, bg_source = bg_result

    bgs = _validate_bgs(bgs)
    bg_source = _validate_bg_source(bg_source)

    audio_meta = {"kind": "ace-step-generated-song", "file": audio_path,
                  "voice": True}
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
    reasons = list(gate_reasons)

    # ── spec validation ────────────────────────────────────────────────
    specs = p0_amal.song_outputs()
    if not isinstance(specs, dict):
        raise ValueError("song_outputs malformed")
    for key in ("long", "teaser"):
        if key not in specs or not isinstance(specs[key], dict):
            raise ValueError("song_outputs missing key or malformed")

    # ── stem and label ────────────────────────────────────────────────
    stem = _safe_stem(job.get("id") or "song")
    label = (f"{rf.CHANNEL_NAMES.get(job.get('channel'), 'SnapBakchod')}"
             f"  ·  {rf.KIND_LABELS.get('song', 'Gaana')}")
    label = _validate_label_safe(label, "label")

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
        # Clean both partials regardless of which one failed.
        _cleanup_partial_files(out_dir, stem)
        first = next(iter(errors.values()))
        raise ValueError("song render failed") from first

    # ── validate outputs ───────────────────────────────────────────────
    same = (outputs["long"]["sha256"]
            and outputs["long"]["sha256"] == outputs["teaser"]["sha256"])
    empty_sha = (not outputs["long"]["sha256"] or
                 not outputs["teaser"]["sha256"])

    for key in ("long", "teaser"):
        entry = outputs[key]
        if not isinstance(entry, dict):
            raise ValueError(f"{key} output malformed")
        if entry.get("ok") is not True:
            reasons.append(f"{key} ffprobe fail")
            continue
        # Verify probe is dict and problems list-scrubbed.
        probe = entry.get("probe")
        if not isinstance(probe, dict):
            reasons.append(f"{key} probe result missing")
            continue
        if probe.get("ok") is not True:
            problems = probe.get("problems")
            if isinstance(problems, list):
                reasons.append(f"{key} ffprobe fail: "
                               + "; ".join(str(p) for p in problems))
            else:
                reasons.append(f"{key} ffprobe fail")
        # Ensure file still exists and is regular.
        try:
            _regular_file_size(entry["file"])
        except Exception:
            reasons.append(f"{key} output file missing or invalid")

    if empty_sha:
        reasons.append("sha256 missing for one or both outputs")
    if same:
        reasons.append("long aur teaser ek hi file nikli — alag "
                       "MP4 shart fail")

    ok = bool(ok_flag and not empty_sha and not same
              and outputs["long"].get("ok") is True
              and outputs["teaser"].get("ok") is True)

    # Final strictness: only preview-ready when all probe checks are clean.
    for key in ("long", "teaser"):
        probe = outputs[key].get("probe")
        if not isinstance(probe, dict) or probe.get("ok") is not True:
            ok = False
            break
        if not ok:
            break

    # ── audio sha (already validated, but recompute) ───────────────────
    audio_sha = _sha256_file(audio_path)

    return {"status": "preview-ready" if ok
            else "preview-blocked-quality",
            "outputs": outputs, "quality": gate, "reasons": reasons,
            "background_source": bg_source,
            "audio_sha256": audio_sha,
            "audio_duration_sec": audio_dur,
            "duration_sec": outputs["teaser"]["duration_sec"]}
```

## 3. Compatibility notes

- `render_song_outputs` keeps its original signature, return keys, and status strings.  
- `_segments_for` still accepts the old two-argument invocation; the new optional `strict_all` keyword is only used internally.  
- `_render_one` still returns exactly the same result dictionary keys (`platform`, `kind`, `aspect`, `width`, `height`, `file`, `artifact`, `bytes`, `duration_sec`, `sha256`, `probe`, `ok`).  
- `_sha256_file` now refuses symlinks, non-regular files, and files larger than 1 GiB.  
- Image size / decompression-bomb guard: background and frame images are limited to 50 megapixels.  
- Quality-gate and probe failures are surfaced prominently; preview-ready is emitted only when both probes pass, both SHA256 are distinct/non-empty, and all `ok` flags are exactly `True`.  
- No new network calls, file writes outside `out_dir`/temporary directories, or secret handling are introduced.


## Reel A

```python
# Splice/import note: replace the existing "reel_factory" gate block with
# this module. It relies on globals already defined by the surrounding file
# (SAFE, W, H, LYRICS, SHAYARI, dynamic_prompt_engine, snap_engine,
# framewala_variety, gen_images, ramtech_scene, editing_scene,
# _fallback_scene). Only standard-library imports are added. All original
# public function names and signatures are preserved; behavior is kept
# except where a hardening rule requires a safer outcome.

import json
import math
import os
import re
import socket
import stat
import uuid
from glob import glob as _glob


# ------------------------------------------------------------- general guards

def _clamp_int(value, default, low, high):
    if isinstance(value, bool):
        value = default
    try:
        n = int(value)
    except (TypeError, ValueError, OverflowError):
        n = default
    if not math.isfinite(float(n)):
        n = default
    return min(max(n, low), high)


def _clamp_float(value, default, low, high):
    try:
        f = float(value)
    except (TypeError, ValueError, OverflowError):
        f = default
    if not math.isfinite(f):
        f = default
    return min(max(f, low), high)


def _clean_text(value, max_len=2000):
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value)
    value = "".join(ch for ch in value if ch >= " " or ch == "\t")
    value = re.sub(r"\s+", " ", value).strip()
    return value[:max_len]


def _safe_id(job):
    if isinstance(job, dict):
        raw = job.get("id")
    else:
        raw = None
    if not isinstance(raw, str):
        raw = ""
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", raw)[:64]
    return safe or "reel"


# ------------------------------------------------------------- secret scrub

_TOKEN_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_BEARER_RE = re.compile(r"(?i)(?<=\b)bearer\s+[A-Za-z0-9._\-]{4,}")
_PROVIDER_TOKEN_RE = re.compile(
    r"(?i)\b(?:hf_[A-Za-z0-9]{10,}|ghp_[A-Za-z0-9]{10,}|"
    r"github_pat_[A-Za-z0-9_\-]{20,})\b")
_HEX_RE = re.compile(r"(?i)\b[0-9a-f]{32,}\b")
_UNIX_PATH_RE = re.compile(r"(?i)(/[A-Za-z0-9_\-./@+~]{2,})")
_WIN_PATH_RE = re.compile(r"(?i)[A-Za-z]:\\[^\s\"']*")


def _scrub_secrets(value):
    if value is None:
        return ""
    text = str(value)
    text = _BEARER_RE.sub("<redacted-token>", text)
    text = _PROVIDER_TOKEN_RE.sub("<redacted-token>", text)
    text = _HEX_RE.sub("<redacted-hex>", text)
    text = _UNIX_PATH_RE.sub("<path>", text)
    text = _WIN_PATH_RE.sub("<path>", text)
    return text.strip()


def _valid_token(token):
    if token is None:
        return False
    if not isinstance(token, str):
        return False
    token = token.strip()
    if not token or len(token) > 2048:
        return False
    if "\n" in token or "\r" in token or "\x00" in token:
        return False
    return bool(_TOKEN_RE.match(token))


# ------------------------------------------------------------- font helpers

def _pick_font(*paths):
    for p in paths:
        if os.path.exists(p):
            return p
    return paths[0]


SERIF = _pick_font("/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf",
                   "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
                   "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
                   r"C:\Windows\Fonts\georgiab.ttf",
                   r"C:\Windows\Fonts\timesbd.ttf")
SANS = _pick_font("/usr/share/fonts/truetype/noto/NotoSans-ExtraBold.ttf",
                  "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                  "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
                  r"C:\Windows\Fonts\arialbd.ttf")
SANS_R = _pick_font("/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
                    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
                    r"C:\Windows\Fonts\arialbd.ttf")
DEVANAGARI = _pick_font(
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSerifDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    r"C:\Windows\Fonts\Nirmala.ttc",
    r"C:\Windows\Fonts\Nirmala.ttf",
    r"C:\Windows\Fonts\mangalb.ttf")


def font_check():
    """Font asal mein load hota hai ya sirf path hai — Pillow se khol
    kar jaancho (ChatGPT P0: fonts-noto install + asal load). Wapas
    {naam: {path, ok, wajah}}; workflow ispar fail hoga."""
    from PIL import ImageFont
    out = {}
    for name, path in (("serif", SERIF), ("sans", SANS),
                       ("sans_r", SANS_R), ("devanagari", DEVANAGARI)):
        try:
            f = ImageFont.truetype(path, 42)
            # Devanagari + Latin dono ke akshar naap kar dekho (tofu
            # dabba bhi width deta hai, isliye naam bhi jaancho)
            ok = f.getlength("Mohabbat") > 0 and f.getlength("मोहब्बत") > 0
            out[name] = {"path": path, "ok": bool(ok),
                         "family": f.getname()[0]}
        except Exception as e:  # noqa: BLE001
            out[name] = {"path": path, "ok": False,
                         "wajah": _scrub_secrets(e)}
    return out


ACE_STYLE = ("Emotional Indian Punjabi-Hindi romantic sad acoustic ballad, "
             "soulful male vocal, soft acoustic guitar, warm piano, subtle "
             "tabla, mellow strings, intimate studio mix")

# Snap photo prompts — HAR LINE ki alag photo-realistic photo generate
# hoti hai (Rishabh, 14 Dec: stock band, painting band, photos chahiye,
# har scene/line haathon-haath generate).
# Hero scene sirf fallback hai jab router fail ho. Pollinations route
# 46s/image throttle karta hai isliye 4-line reel mein ~3 min lag sakta
# hai; Cloudflare/Zhipu key hon toh wahi pehle, tez aur bada size.
HERO_SCENES = {
    # 14 Dec jad: dusk + diya + golden hour + haveli + poet jaise scene
    # model ko painting bana dete the. Ab sab normal din, aam jagah,
    # aam kapde — jaise kisi ne phone se asal photo kheenchi ho.
    "song": ("ordinary young Indian man in a plain t-shirt writing in a "
             "notebook at a small table near a window in daytime, "
             "simple room, cup of chai beside him"),
    "shayari": ("ordinary young Indian man in a blue shirt and jeans and "
                "young Indian woman in a green salwar kameez with dupatta "
                "sitting apart on concrete steps beside a river in a "
                "small town in bright daylight, looking away from each "
                "other, sad faces, plain concrete railing and green "
                "trees behind them"),
    "bakchodi": ("ordinary Indian college student in a t-shirt at a "
                 "hostel desk in daytime, stack of books and notes, cup "
                 "of chai, tired funny expression"),
}


def _ensure_real_photo_prompt(text):
    text = _clean_text(text, 2000)
    if not text:
        return HERO_SCENES["song"]
    return text


def hero_prompt(kind):
    if kind not in HERO_SCENES:
        kind = "song"
    return _ensure_real_photo_prompt(HERO_SCENES[kind])


LINE_SCENES = {
    "shayari": [
        "ordinary young Indian man in a blue buttoned shirt and jeans and "
        "young Indian woman in a green salwar kameez with dupatta over "
        "her shoulders, sitting two metres apart on concrete river steps "
        "in bright daylight, looking away from each other, sad faces, "
        "plain railing and trees behind them",
        "ordinary young Indian man in a dark kurta sitting alone on a "
        "plastic chair on a plain rooftop in daytime, head in his "
        "hands, water tank and neighbouring houses behind him",
        "empty concrete steps beside a river in a small Indian town in "
        "bright daylight, a few red rose petals scattered on the steps, "
        "plain railing, green trees, no people",
        "close-up of an ordinary young Indian man in a buttoned shirt "
        "outdoors in morning daylight, hand on his chest, wet eyes, "
        "plain wall and trees behind him",
    ],
    "song": [
        "ordinary young Indian man in a plain t-shirt writing in a "
        "notebook at a small table near a window in daytime, simple "
        "room, cup of chai beside him",
        "ordinary young Indian man sealing a paper envelope at a desk "
        "in daytime, notebook and pen beside him, simple room",
        "open notebook pages on a rooftop parapet in daytime over a "
        "small Indian town, houses and water tanks behind, no people",
        "ordinary young Indian man and woman in everyday clothes "
        "holding hands while walking on a village road in bright "
        "daylight, trees and fields beside the road",
    ],
    "bakchodi": [
        "ordinary Indian college student in a t-shirt at a hostel desk "
        "in daytime, big stack of books, cup of chai, tired funny "
        "expression",
        "ordinary Indian student in a hoodie knocking on a hostel room "
        "door holding an empty notebook, corridor in daytime, funny "
        "pleading expression",
        "ordinary Indian student asleep with his head on open books at "
        "a hostel desk in daytime, empty chai cup beside him",
        "group of ordinary Indian college students laughing outside a "
        "college building in bright morning daylight, holding notebooks",
    ],
}


def line_prompt(kind, idx):
    try:
        idx = int(idx)
    except (TypeError, ValueError, OverflowError):
        idx = 0
    if isinstance(idx, bool):
        idx = 0
    idx = abs(idx)
    scenes = LINE_SCENES.get(kind)
    if not scenes:
        if kind not in HERO_SCENES:
            kind = "song"
        scenes = [HERO_SCENES[kind]]
    idx = idx % len(scenes)
    return _ensure_real_photo_prompt(scenes[idx])


ACE_SPACE = "https://ace-music-ace-step-v1-5.hf.space"
ACE_HOST = __import__("urllib.parse", fromlist=["urlparse"]).urlparse(ACE_SPACE).netloc


def _env_dict(env):
    if env is None:
        return os.environ
    if isinstance(env, dict):
        return env
    return {}


def current_lyrics(env=None):
    """ACE_LYRICS env (workflow input) ho toh wahi naye lyrics,
    warna Rishabh ke diye hue LYRICS. Line alag newline ya '|' se.
    env diya ho toh wahi padho — caller ka gate aur ye ek hi env
    dekhein, warna gate khula aur andar dry-run jaisa mismatch hota
    tha (14 Dec jaanch mein pakda)."""
    env = _env_dict(env)
    raw = env.get("ACE_LYRICS")
    if not isinstance(raw, str):
        raw = ""
    raw = raw.strip()
    if len(raw) > 20000:
        raw = raw[:20000]
    if not raw:
        return list(LYRICS)
    lines = []
    for l in raw.replace("|", "\n").splitlines():
        l = _clean_text(l, 500)
        if l:
            lines.append(l)
        if len(lines) >= 12:
            break
    return lines or list(LYRICS)


_PRONUNCIATION = {
    "abhi shok ke liye likhta hu": "अभी शौक के लिए लिखता हूँ",
    "kabhi jarurat ban jayegi": "कभी ज़रूरत बन जाएगी",
    "aaj lafzon mein bayaan karta hoon": "आज लफ़्ज़ों में बयान करता हूँ",
    "aaj lafzon mein bayaan karta hoon,": "आज लफ़्ज़ों में बयान करता हूँ",
    "kal yehi mohabbat ban jayegi": "कल यही मोहब्बत बन जाएगी",
}
_WORD_PRONUNCIATION = {"shok": "शौक", "jarurat": "ज़रूरत",
    "lafzon": "लफ़्ज़ों", "bayaan": "बयान", "mohabbat": "मोहब्बत"}


def ace_lyrics_pronunciation(lines):
    """ACE ko Devanagari do taaki shok ko shook na bole; screen par
    Rishabh ke asal Roman shabd hi rahenge."""
    out = []
    if lines is None:
        return out
    for line in lines:
        line = _clean_text(line, 500)
        if not line:
            continue
        key = line.strip().lower().rstrip(",")
        if key in _PRONUNCIATION:
            out.append(_PRONUNCIATION[key])
            continue
        words = []
        for w in line.split():
            base = w.lower().strip(",.")
            if base in _WORD_PRONUNCIATION:
                words.append(_WORD_PRONUNCIATION[base])
            else:
                words.append(_clean_text(w, 50))
        out.append(" ".join(words))
    return out


def ace_payload(lyrics_lines, bpm=None, duration=None, style=None,
                env=None):
    env = _env_dict(env)
    sung = ace_lyrics_pronunciation(lyrics_lines)
    base_style = style or env.get("ACE_STYLE") or ACE_STYLE
    base_style = _clean_text(base_style, 1000)
    bpm = _clamp_int(bpm if bpm is not None else env.get("ACE_BPM"),
                      84, 40, 240)
    duration = _clamp_int(duration if duration is not None
                          else env.get("ACE_DURATION"), 60, 5, 300)
    if not sung:
        sung = list(LYRICS)
    return {"model": "acestep-v15-turbo", "thinking": True,
            "vocal_language": "hi",
            "bpm": bpm,
            "steps": 8,
            "duration": duration,
            "batch_size": 1,
            "style": base_style + ", clear Hindi pronunciation, every word clearly sung",
            "lyrics": "[Verse]\n" + "\n".join(sung) + "\n[Chorus]\n"
                      + "\n".join(sung)}


def ace_gradio_data(payload):
    """Space ke generation_wrapper ke 54 inputs, usi kram mein
    (14 Dec 2026 ko /gradio_api/info + /config se jaancha gaya:
    49 API parameters + 5 chhupe gr.State — index 40 aur aakhir ke 4,
    None jaate hain; bina inke handler 'needed: 54, got: 49' deta hai
    aur call-API sirf 'error: null' dikhata hai). Baaki sab Space ke
    apne defaults hain; recipe wale hisse payload se aate hain."""
    model = payload.get("model", "acestep-v15-turbo")
    model = _clean_text(model, 100) or "acestep-v15-turbo"
    style = payload.get("style", "")
    style = _clean_text(style, 2000)
    lyrics = _clean_text(payload.get("lyrics", ""), 20000)
    bpm = _clamp_int(payload.get("bpm", 84), 84, 40, 240)
    steps = _clamp_int(payload.get("steps", 8), 8, 1, 64)
    duration = _clamp_int(payload.get("duration", 60), 60, 5, 300)
    batch = _clamp_int(payload.get("batch_size", 1), 1, 1, 16)
    thinking = bool(payload.get("thinking", True))
    vocal = payload.get("vocal_language", "hi")
    if not isinstance(vocal, str):
        vocal = "hi"
    vocal = _clean_text(vocal, 10) or "hi"
    return [
        model,                     # selected_model
        "custom",                  # generation_mode
        "",                        # simple_query_input
        vocal,                     # simple_vocal_language
        style,                     # Prompt (caption)
        lyrics,                    # Lyrics
        bpm,                       # BPM
        "",                        # Key Signature
        "4",                       # Time Signature
        vocal,                     # Vocal Language
        steps,                     # DiT Inference Steps
        7.0,                       # guidance_scale
        True,                      # Random Seed
        "-1",                      # Seed
        None,                      # Reference Audio
        duration,                  # Audio Duration (s)
        batch,                     # batch size
        None,                      # Source Audio
        "",                        # Audio Codes
        0.0,                       # repainting_start
        -1,                        # repainting_end
        "Fill the audio semantic mask based on the given conditions:",
        1.0,                       # audio_cover_strength
        "text2music",              # task_type
        False,                     # use_adg
        0.0,                       # cfg_interval_start
        1.0,                       # cfg_interval_end
        3.0,                       # shift
        "ode",                     # Inference Method
        "",                        # Custom Timesteps
        "mp3",                     # Audio Format
        0.85,                      # LM Temperature
        thinking,                  # Thinking
        2.0,                       # LM CFG Scale
        0,                         # LM Top-K
        0.9,                       # LM Top-P
        "NO USER INPUT",           # LM Negative Prompt
        True,                      # use_cot_metas
        True,                      # use_cot_caption
        True,                      # use_cot_language
        None,                      # gr.State (chhupa input)
        False,                     # constrained_decoding_debug
        True,                      # allow_lm_batch
        False,                     # Get Scores
        False,                     # Get LRC
        0.5,                       # score_scale
        8,                         # lm_batch_chunk_size
        None,                      # track_name
        [],                        # complete_track_classes
        False,                     # parameter_167
        None, None, None, None,    # 4 gr.State (chhupe)
    ]


def _ace_headers(token):
    h = {"Content-Type": "application/json"}
    if token is None:
        return h
    if not _valid_token(token):
        raise ValueError("invalid token format")
    h["Authorization"] = f"Bearer {token.strip()}"
    return h


def _read_capped(resp, max_bytes):
    chunks = []
    total = 0
    while True:
        room = max_bytes - total + 1
        if room <= 0:
            raise RuntimeError("response too large")
        chunk = resp.read(min(65536, room))
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise RuntimeError("response too large")
        chunks.append(chunk)
    return b"".join(chunks)


class _AceRedirectHandler(urllib.request.HTTPRedirectHandler):
    max_redirections = 3

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            new = urllib.parse.urlparse(newurl)
            old = urllib.parse.urlparse(req.full_url)
        except Exception:
            return None
        if (new.scheme != "https" or new.netloc != old.netloc
                or new.username or new.password or new.port):
            return None
        new_req = urllib.request.Request(newurl, headers=dict(req.headers))
        # Same host only; Authorization is safe to keep, but revalidate.
        if "Authorization" in new_req.headers:
            new_req.headers["Authorization"] = req.headers.get("Authorization")
        return new_req


def _bounded_opener():
    import urllib.request
    return urllib.request.build_opener(
        _AceRedirectHandler(), urllib.request.ProxyHandler({}))


def _urlopen_capped(req, timeout, max_bytes):
    opener = _bounded_opener()
    resp = opener.open(req, timeout=timeout)
    try:
        return _read_capped(resp, max_bytes)
    finally:
        resp.close()


def _ace_fn_index(token):
    """generation_wrapper ka fn_index /config se (Space update par badal
    sakta hai); na mile toh 14 Dec 2026 ko jaancha hua 77."""
    import urllib.request
    try:
        req = urllib.request.Request(ACE_SPACE + "/config",
                                     headers=_ace_headers(token))
        data = _urlopen_capped(req, 30, 2 * 1024 * 1024)
        cfg = json.loads(data.decode("utf-8", "replace"))
        if not isinstance(cfg, dict):
            return 77
        deps = cfg.get("dependencies")
        if not isinstance(deps, list):
            return 77
        for i, dep in enumerate(deps):
            if isinstance(dep, dict) and dep.get("api_name") == "generation_wrapper":
                return i
    except Exception:
        pass
    return 77


def _ace_call(payload, token, env=None):
    """Browser-UI wala queue raasta: queue/join (54 inputs, fn_index,
    session_hash), phir queue/data SSE. Call-API is Space par chhupe
    gr.State inputs ki wajah se sirf 'error: null' deta hai; queue
    raasta asal error message deta hai. Returns output list (55 items:
    0-7 audio, 9 details, 10 status, 11 seed)."""
    import urllib.error
    import urllib.request
    env = _env_dict(env)
    timeout = _clamp_float(env.get("ACE_TIMEOUT"), 900, 30, 3600)
    session = uuid.uuid4().hex
    join_body = json.dumps({
        "data": ace_gradio_data(payload),
        "fn_index": _ace_fn_index(token),
        "session_hash": session,
    }).encode("utf-8")
    req = urllib.request.Request(
        ACE_SPACE + "/gradio_api/queue/join", data=join_body,
        headers=_ace_headers(token))
    try:
        data = _urlopen_capped(req, 60, 1024 * 1024)
        resp = json.loads(data.decode("utf-8", "replace"))
        if not isinstance(resp, dict) or not resp.get("event_id"):
            raise RuntimeError("queue/join response missing event_id")
    except urllib.error.HTTPError as e:
        body = _read_capped(e, 4096).decode("utf-8", "replace")
        raise RuntimeError(f"queue/join HTTP {e.code}: "
                           f"{_scrub_secrets(body)[:600]}")
    req = urllib.request.Request(
        ACE_SPACE + f"/gradio_api/queue/data?session_hash={session}",
        headers=_ace_headers(token))
    seen = []
    total_bytes = 0
    try:
        opener = _bounded_opener()
        r = opener.open(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        body = _read_capped(e, 4096).decode("utf-8", "replace")
        raise RuntimeError(f"queue/data HTTP {e.code}: "
                           f"{_scrub_secrets(body)[:600]}")
    try:
        while True:
            raw = r.readline()
            if not raw:
                break
            total_bytes += len(raw)
            if total_bytes > 100 * 1024 * 1024:
                raise RuntimeError("queue stream too large")
            if len(raw) > 2 * 1024 * 1024:
                raise RuntimeError("queue stream line too large")
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            try:
                msg = json.loads(line[5:])
            except Exception:
                continue
            if not isinstance(msg, dict):
                continue
            kind = msg.get("msg")
            if kind in ("estimation", "process_starts", "progress", "log"):
                seen.append(_scrub_secrets(json.dumps(msg))[:240])
                if len(seen) > 8:
                    seen = seen[-8:]
            elif kind == "process_completed":
                out = msg.get("output")
                if not isinstance(out, dict):
                    out = {}
                if out.get("error"):
                    err = _scrub_secrets(out["error"])[:1100]
                    q = " ; ".join(seen[-4:])[:600]
                    raise RuntimeError(
                        f"Space error: {err} | queue: {q}")
                data_list = out.get("data")
                if not isinstance(data_list, list):
                    raise RuntimeError("Space returned no output list")
                return data_list
            elif kind == "close_stream":
                break
    finally:
        try:
            r.close()
        except Exception:
            pass
    q = " ; ".join(seen[-4:])[:800]
    raise RuntimeError(
        "queue stream bina process_completed band hua | "
        f"queue: {_scrub_secrets(q)}")


def is_audio_bytes(data):
    """Asal audio hai ya error page? MP3 (ID3/frame-sync), WAV, OGG,
    FLAC magic + kam-se-kam 10KB (60s gaana isse kahin bada hota hai).
    Bina iske Space ka error HTML .mp3 bankar 'done' ho sakta tha."""
    if not isinstance(data, (bytes, bytearray, memoryview)):
        return False
    data = bytes(data)
    if len(data) < 10000:
        return False
    return (data[:3] == b"ID3" or data[:2] in (b"\xff\xfb", b"\xff\xf3",
            b"\xff\xf2") or data[:4] == b"RIFF" and data[8:12] == b"WAVE"
            or data[:4] == b"OggS" or data[:4] == b"fLaC")


def is_audio_file(path):
    try:
        with open(path, "rb") as f:
            head = f.read(16)
        return os.path.getsize(path) >= 10000 and is_audio_bytes(
            head + b"\x00" * 10000)
    except OSError:
        return False


def _resolve_audio_url(audio):
    if not isinstance(audio, dict):
        raise RuntimeError("invalid audio object")
    raw = audio.get("url") or audio.get("path") or ""
    if not isinstance(raw, str):
        raw = str(raw)
    if raw.startswith("/"):
        raw = ACE_SPACE + raw
    try:
        parsed = urllib.parse.urlparse(raw)
    except Exception:
        raise RuntimeError("invalid audio URL")
    if parsed.scheme != "https" or parsed.netloc != ACE_HOST:
        raise RuntimeError("invalid audio host")
    if parsed.username or parsed.password or parsed.port:
        raise RuntimeError("invalid audio credentials")
    if not parsed.path.startswith("/gradio_api/file="):
        raise RuntimeError("invalid audio path")
    import ipaddress
    try:
        ipaddress.ip_address(parsed.hostname)
        raise RuntimeError("noncanonical IP host")
    except ValueError:
        pass
    return raw


def _audio_extension(audio):
    name = (audio.get("orig_name") or audio.get("path") or "x.mp3")
    if not isinstance(name, str):
        name = str(name)
    ext = os.path.splitext(name.split("?")[0])[1].lower()
    if ext not in (".mp3", ".wav", ".ogg", ".flac"):
        ext = ".mp3"
    return ext


def _atomic_write_bytes(path, data):
    parent = os.path.dirname(os.path.abspath(path))
    if os.path.islink(path):
        raise RuntimeError("refusing symlink target")
    tmp = f"{path}.tmp{uuid.uuid4().hex[:8]}"
    try:
        with open(tmp, "xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except OSError:
            pass
        raise
    try:
        dfd = os.open(parent, os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    except OSError:
        pass


def ace_submit(payload, out_dir, env=None):
    """HF Space route. ACE_ENABLED=true ke bina dry-run, network nahi.
    Token ho toh token ke saath; bina token sirf tab jab
    ACE_ANONYMOUS=true saaf taur par set ho (ZeroGPU anonymous quota).
    Asal call par audio download karke out_dir mein save hota hai;
    fail ho toh job file mein exact error, jhootha 'submitted' nahi."""
    env = _env_dict(env)
    os.makedirs(out_dir, exist_ok=True)
    job = {"route": "hf-space ACE-Music/Ace-Step-v1.5 /generation_wrapper",
           "payload": payload, "status": "dry-run"}
    token = env.get("HF_TOKEN")
    anonymous = env.get("ACE_ANONYMOUS") == "true"
    if env.get("ACE_ENABLED") == "true" and (token or anonymous):
        job["auth"] = "hf-token" if token else "anonymous"
        try:
            returns = _ace_call(payload, token, env=env)
            job["generation_status"] = (returns[10]
                                        if len(returns) > 10 else None)
            job["seed"] = returns[11] if len(returns) > 11 else None
            job["generation_details"] = (
                _scrub_secrets(returns[9])[:2000]
                if len(returns) > 9 and isinstance(returns[9], str)
                else None)
            audio = next((a for a in returns[:8]
                          if isinstance(a, dict) and (a.get("url")
                                                      or a.get("path"))),
                         None)
            if not audio:
                raise RuntimeError(
                    "Space ne complete kiya par audio khaali: "
                    f"status={job['generation_status']!r}")
            url = _resolve_audio_url(audio)
            ext = _audio_extension(audio)
            dest = os.path.join(out_dir, "ace-song" + ext)
            req = urllib.request.Request(url, headers=_ace_headers(token))
            data = _urlopen_capped(req, 180, 100 * 1024 * 1024)
            if not is_audio_bytes(data):
                raise RuntimeError(
                    f"download asal audio nahi hai ({len(data)} bytes, "
                    f"shuruaat {data[:40]!r}) — gaana nahi bana")
            _atomic_write_bytes(dest, data)
            job.update(status="audio-ready", audio_file=dest,
                       audio_bytes=os.path.getsize(dest))
        except Exception as e:
            job.update(status="error",
                       error=_scrub_secrets(
                           f"{type(e).__name__}: {e}")[:1600])
    path = os.path.join(out_dir, "ace-song-job.json")
    job_bytes = json.dumps(job, ensure_ascii=False, indent=2).encode("utf-8")
    _atomic_write_bytes(path, job_bytes)
    return job


def script_lines(job, history=None, hook=None):
    """history/hook milein toh dynamic engine dedupe + rotation ke
    saath script banata hai (generation queue se aata hai); na milein
    toh purana raasta. Hook line script ki pehli line pakki."""
    if not isinstance(job, dict):
        return ["Empty script"], "local-fallback"
    if job.get("channel") == "snap":
        # SnapBakchod plan: visual mode/comedy engine alag,
        # last-60 script/visual/audio no-repeat.
        import snap_engine
        plan = snap_engine.pick_plan(
            job.get("snap_history"), seed=job.get("id", ""),
            kind=job.get("kind"), topic=job.get("topic", ""))
        job["snap_plan"] = plan
        if not job.get("topic"):
            job["topic"] = (f"SnapBakchod {plan['comedy_engine']} "
                            f"comedy, visual {plan['visual_mode']}, "
                            f"hook {plan['hook']}")
    raw_lines = job.get("lines") or []
    if isinstance(raw_lines, str):
        raw_lines = [raw_lines]
    lines = []
    for line in raw_lines:
        if isinstance(line, str):
            line = _clean_text(line, 500)
        else:
            line = _clean_text(str(line), 500)
        if line and line not in lines:
            lines.append(line)
        if len(lines) >= 8:
            break
    if lines:
        return lines, "rishabh-ke-shabd"

    kind = job.get("kind")
    if kind == "editing":
        import framewala_variety
        hist = list(job.get("variety_history") or []) + list(history or [])
        pick = framewala_variety.pick_next(hist, seed=job.get("id", ""))
        job["variety"] = pick
        job["topic"] = (f"FrameWala {pick['label']} editing, "
                        f"effect {pick['effect']}, reference "
                        f"{pick['reference']}, song {pick['song_mood']}")
    clean_history = [h for h in (history or [])
                     if isinstance(h, str) and len(h) <= 10000]
    clean_hook = _clean_text(hook, 500) if isinstance(hook, str) else None
    try:
        from dynamic_prompt_engine import generate
        g = generate(job.get("channel"), job.get("topic", ""),
                     history=clean_history, hook=clean_hook)
        if g.get("repeat_90d"):
            raise RuntimeError("prompt 90-din repeat hai")
        text = g.get("script") or ""
        dyn_lines = [l.strip(" -*#") for l in text.splitlines()
                     if l.strip()]
        dyn_lines = [_clean_text(l, 500) for l in dyn_lines[:8]]
        dyn_lines = [l for l in dyn_lines if l]
        if len(dyn_lines) >= 3:
            return dyn_lines, g.get("source", "dynamic-engine")
    except Exception:
        pass
    if kind == "editing":
        import framewala_variety
        try:
            pick = framewala_variety.pick_next(
                job.get("variety_history"), seed=job.get("id", ""))
            job["variety"] = pick
            return (list(pick["lines"])[:8],
                    f"framewala-variety:{pick['style']}")
        except Exception:
            pass
    fall = {
        "song": list(LYRICS),
        "shayari": list(SHAYARI),
        "bakchodi": ["Exam kal hai, syllabus aaj khula hai",
                     "Notes dost ke, neend meri gayab hai",
                     "Padhai kam, confidence full hai",
                     "Result jo bhi ho, bakchodi pakki hai"],
        "editing": ["Ye thi raw photo", "Ye hai edited wali",
                    "Farak sirf ek click ka hai",
                    "Apni photo bhejo, reel banao"],
        "ramtech": ["Dukaan hai, website nahi?",
                    "Customer Google par dhoondhta hai",
                    "Site live, demo dekho",
                    "RamTech Labs — pehla kadam aaj"],
    }
    if kind not in fall:
        kind = "song"
    return list(fall[kind])[:8], "local-fallback"


# ---------------------------------------------------------------- timing
def line_duration(line):
    """Pace: shabd zyada toh samay zyada — sar-sar nahi, hold bhi mile."""
    text = _clean_text(line, 500)
    words = [w for w in text.split() if w]
    n = min(len(words), 64)
    return round(min(max(2.8, 0.45 * n + 0.9), 30.0), 2)


def word_timings(line, duration, voice_start=None, voice_dur=None):
    """Shabd-dar-shabd reveal timing. Awaaz ho toh shabd asal bole gaye
    samay mein lambai ke hisaab se bante hain (awaaz ke saath sync);
    bina awaaz pehle 72% samay mein ek-ek karke, phir line hold."""
    duration = _clamp_float(duration, 5.0, 0.1, 120.0)
    text = _clean_text(line, 500)
    words = text.split()[:80]
    if not words:
        return []
    voice_ok = False
    if voice_start is not None and voice_dur is not None:
        try:
            vs = float(voice_start)
            vd = float(voice_dur)
            if math.isfinite(vs) and math.isfinite(vd) and vs >= 0 and vd > 0:
                voice_ok = True
        except (TypeError, ValueError, OverflowError):
            voice_ok = False
    if voice_ok:
        weights = [min(2, len(w)) for w in words]
        total_w = sum(weights) or 1
        out, acc = [], 0
        for w, wt in zip(words, weights):
            start = vs + vd * acc / total_w
            acc += wt
            end = vs + vd * acc / total_w
            start = min(max(start, 0.0), duration)
            end = min(max(end, start + 0.01), duration)
            out.append({"word": w, "start": round(start, 3),
                        "end": round(end, 3)})
        return out
    step = (duration * 0.72) / len(words)
    out = []
    for i, w in enumerate(words):
        start = 0.25 + i * step
        if i + 1 < len(words):
            end = 0.25 + (i + 1) * step
        else:
            end = duration
        start = min(max(start, 0.0), duration)
        end = min(max(end, start + 0.01), duration)
        out.append({"word": w, "start": round(start, 3),
                    "end": round(end, 3)})
    return out


# ---------------------------------------------------------------- layout
def _font(kind, size):
    from PIL import ImageFont
    size = _clamp_int(size, 40, 10, 200)
    if kind in ("song", "shayari"):
        return ImageFont.truetype(SERIF, size)
    return ImageFont.truetype(SANS, size)


def _fit_layout(line, kind):
    from PIL import Image, ImageDraw
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    safe_x0, safe_x1 = SAFE["x0"], SAFE["x1"]
    safe_y0, safe_y1 = SAFE["y0"], SAFE["y1"]
    max_w = safe_x1 - safe_x0 - 40
    text = _clean_text(line, 300)
    words = text.split()[:30]
    if not words:
        words = [""]
    chosen_font = None
    chosen_rows = None
    for size in range(82, 29, -3):
        font = _font(kind, size)
        space = probe.textlength(" ", font=font)
        rows, cur, cur_w = [], [], 0.0
        for w in words:
            ww = probe.textlength(w, font=font)
            add = ww if not cur else cur_w + space + ww
            if cur and add > max_w:
                rows.append((cur, cur_w))
                cur, cur_w = [(w, ww)], ww
            else:
                cur.append((w, ww))
                cur_w = add
        rows.append((cur, cur_w))
        if len(rows) > 2:
            continue
        line_h = int(size * 1.32)
        y0 = safe_y1 - line_h * len(rows)
        if y0 >= safe_y0:
            chosen_font = font
            chosen_rows = rows
            chosen_size = size
            break
    if chosen_font is None:
        size = 30
        chosen_font = _font(kind, size)
        chosen_size = size
        space = probe.textlength(" ", font=chosen_font)
        chosen_rows = [(words[: max(1, int(max_w / (space + 4)))], 0.0)]
    line_h = int(chosen_size * 1.32)
    y = safe_y1 - line_h * len(chosen_rows)
    out = []
    for row, row_w in chosen_rows:
        if not row_w:
            row_w = sum(probe.textlength(w, font=chosen_font)
                        for w in row) + space * (len(row) - 1)
        x = (safe_x0 + safe_x1) / 2 - row_w / 2
        placed = []
        for w in row:
            ww = probe.textlength(w, font=chosen_font)
            placed.append({"word": w, "x": round(x), "y": y,
                           "w": round(ww), "h": line_h})
            x += ww + space
        out.append(placed)
        y += line_h
    return out, chosen_size


def layout_line(line, kind):
    """Wrapped word positions safe zone ke andar. Returns (rows, fontsize)
    rows = [[{word,x,y,w,h}...], ...] centre x=490 (right rail se bacha ke)."""
    rows, size = _fit_layout(line, kind)
    return rows, size


def layout_boxes(line, kind):
    rows, _ = layout_line(line, kind)
    return [b for row in rows for b in row]


def boxes_in_safe_zone(boxes):
    return all(SAFE["x0"] <= b["x"] and b["x"] + b["w"] <= SAFE["x1"]
               and SAFE["y0"] <= b["y"] and b["y"] + b["h"] <= SAFE["y1"]
               for b in boxes)


# ------------------------------------------------------------- backgrounds
_MAX_IMAGE_FILE = 80 * 1024 * 1024


def _safe_image_file(path):
    if not isinstance(path, str):
        return False
    try:
        if os.path.islink(path):
            return False
        if not os.path.isfile(path):
            return False
        return os.path.getsize(path) <= _MAX_IMAGE_FILE
    except OSError:
        return False


def _scrim(img):
    """Neeche dark gradient (text legibility) + upar halka, vignette."""
    import numpy as np
    from PIL import Image
    a = np.asarray(img).astype(np.float32)
    yy = np.linspace(0, 1, H)[:, None]
    dark = np.clip((yy - 0.52) / 0.48, 0, 1) ** 1.4 * 0.82
    top = np.clip((0.20 - yy) / 0.20, 0, 1) * 0.45
    factor = (1 - np.maximum(dark, top))[:, :, None]
    xx = np.linspace(-1, 1, W)[None, :]
    vig = 1 - 0.22 * np.clip(xx ** 2 + (yy * 2 - 1) ** 2 - 0.55, 0, 1)
    a = a * factor * vig[:, :, None]
    return Image.fromarray(np.clip(a, 0, 255).astype("uint8"))


def _hero_variants(hero_path, n, start=0):
    """Ek hero photo se per-line alag crop/pan/grade variants."""
    from PIL import Image, ImageEnhance
    if not _safe_image_file(hero_path):
        raise OSError("unsafe image source")
    try:
        Image.MAX_IMAGE_PIXELS = 90_000_000
    except Exception:
        pass
    src = Image.open(hero_path).convert("RGB")
    # neeche ka route-logo/watermark crop — frame mein nahi aana chahiye
    src = src.crop((0, 0, src.width, int(src.height * 0.94)))
    crops = [(0.00, 0.00, 1.00), (0.07, 0.03, 0.86),
             (0.00, 0.08, 0.88), (0.10, 0.00, 0.84)]
    grades = [(1.00, 1.05), (1.06, 1.12), (0.94, 1.00), (1.03, 1.15)]
    temps = [(1.03, 1.00, 0.95), (1.00, 0.99, 1.03),
             (0.96, 0.98, 1.06), (1.05, 1.00, 0.93)]
    out = []
    for j in range(n):
        i = start + j
        fx, fy, fz = crops[i % len(crops)]
        cw, ch = src.width * fz, src.height * fz
        box = (int(src.width * fx), int(src.height * fy),
               int(src.width * fx + cw), int(src.height * fy + ch))
        img = src.crop(box).resize((W, H), Image.LANCZOS)
        bright, color = grades[i % len(grades)]
        import numpy as np
        mean = float(np.asarray(img.convert("L")).mean())
        if mean < 85:
            bright *= 1.38
            color *= 1.22
            img = ImageEnhance.Contrast(img).enhance(1.18)
        img = ImageEnhance.Brightness(img).enhance(bright)
        img = ImageEnhance.Color(img).enhance(color)
        img = ImageEnhance.Contrast(img).enhance(1.04)
        img = ImageEnhance.Sharpness(img).enhance(1.35)
        r, g, b = img.split()
        tr, tg, tb = temps[i % len(temps)]
        img = Image.merge("RGB", (r.point(lambda v: min(255, int(v * tr))),
                                  g.point(lambda v: min(255, int(v * tg))),
                                  b.point(lambda v: min(255, int(v * tb)))))
        out.append(_scrim(img))
    return out


def _gradient(top, bottom):
    import numpy as np
    from PIL import Image
    t = np.linspace(0, 1, H)[:, None, None]
    a = np.array(top, float)[None, None, :] * (1 - t) \
        + np.array(bottom, float)[None, None, :] * t
    return Image.fromarray(np.repeat(a, W, axis=1).astype("uint8"))


def _rr(d, box, r, **kw):
    d.rounded_rectangle(box, radius=r, **kw)


def _text(d, xy, s, size, fill, font_path=SANS_R, anchor=None):
    from PIL import ImageFont
    d.text(xy, s, font=ImageFont.truetype(font_path, size), fill=fill,
           anchor=anchor)


def _borrowed_hero(job, out_dir):
    """Dusri reel ki asal hero photo — drawn-fallback se behtar.
    Pehle isi out_dir ke assets, phir output/ ke sibling folders.
    snap-song hero ko prathmikta. Sirf photo-cache; purani painting
    cache (bina 'photo' naam wali) kabhi borrow nahi hogi."""
    own = f"{_safe_id(job)}-photo-hero.jpg"
    cands = []
    env = os.environ.get("REEL_FACTORY_HERO_FALLBACK")
    if env:
        cands.append(env)
    cands += sorted(_glob(os.path.join(out_dir, "assets", "*-photo-hero.jpg")))
    parent = os.path.dirname(os.path.abspath(out_dir))
    if os.path.basename(parent) == "output" or \
            os.environ.get("REEL_FACTORY_HERO_SEARCH") == "1":
        cands += _glob(os.path.join(parent, "*", "assets", "*-photo-hero.jpg"))
    ok = [c for c in cands if os.path.basename(c) != own
          and _safe_image_file(c)]
    if not ok:
        return None
    ok.sort(key=lambda c: (os.path.basename(c) != "snap-song-photo-hero.jpg",
                           -os.path.getmtime(c)))
    return ok[0]


def _real_input_images(env_name, *default_dirs):
    """Asal input photo/screenshot folder se (env ya output/inputs/...).
    RamTech = asal software screenshot, Editing = before/after jodi
    (before-1.jpg/after-1.jpg ...). Na mile toh khaali list."""
    dirs = [os.environ.get(env_name)] + list(default_dirs)
    for d in dirs:
        if d and os.path.isdir(d):
            imgs = sorted(_glob(os.path.join(d, "*.jpg")) +
                          _glob(os.path.join(d, "*.png")))
            imgs = [i for i in imgs if _safe_image_file(i)]
            if imgs:
                return imgs[:100]
    return []


def _cover_image(path):
    from PIL import Image
    if not _safe_image_file(path):
        raise OSError("unsafe image source")
    try:
        Image.MAX_IMAGE_PIXELS = 90_000_000
    except Exception:
        pass
    img = Image.open(path).convert("RGB")
    scale = max(W / img.width, H / img.height)
    img = img.resize((int(img.width * scale) + 1,
                      int(img.height * scale) + 1), Image.LANCZOS)
    x = (img.width - W) // 2
    y = (img.height - H) // 2
    return _scrim(img.crop((x, y, x + W, y + H)))


def _before_after_image(before_path, after_path, idx):
    from PIL import Image, ImageDraw
    before, after = _cover_image(before_path), _cover_image(after_path)
    frac = [0.25, 0.55, 0.8, 0.55][idx % 4]
    split = int(W * frac)
    img = after.copy()
    img.paste(before.crop((0, 0, split, H)), (0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    d.line([(split, 0), (split, H)], fill=(255, 255, 255), width=7)
    _rr(d, [40, 300, 300, 375], 18, fill=(20, 20, 26, 205))
    _text(d, (170, 338), "BEFORE", 38, (220, 220, 220), SANS, "mm")
    _rr(d, [W - 300, 300, W - 40, 375], 18, fill=(255, 122, 26, 235))
    _text(d, (W - 170, 338), "AFTER", 38, (255, 255, 255), SANS, "mm")
    return img


def _read_route_safe(path):
    try:
        if os.path.islink(path):
            return None
        if os.path.getsize(path) > 2048:
            return None
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            data = fh.read(2048)
        return _clean_text(data, 256) or None
    except OSError:
        return None


def backgrounds(job, n_lines, out_dir, lines=None):
    """Returns (variant images, source label). Snap = HAR LINE ki alag
    photo-realistic photo gen_images router se (Cloudflare -> Zhipu ->
    Pollinations; stock aur painting style dono BAN). Per line: cached
    line-photo -> router generate -> cached/borrowed hero photo ->
    drawn-fallback. Label mein har line ka source gin kar likha jata
    hai, jhootha daava nahi.
    REEL_FACTORY_FORCE_IMAGE=1 cache chhodkar dobara generate karta hai.
    RamTech/Editing = drawn scene (painting/stock dono BAN, format rule)."""
    n_lines = _clamp_int(n_lines, 4, 1, 24)
    if not isinstance(job, dict):
        job = {}
    kind = job.get("kind")
    if kind == "ramtech":
        shots = _real_input_images(
            "RAMTECH_SCREENSHOTS_DIR",
            os.path.join(out_dir, "inputs", "ramtech"),
            os.path.join(os.path.dirname(os.path.abspath(out_dir)),
                         "inputs", "ramtech"))
        if shots:
            return [_cover_image(shots[i % len(shots)])
                    for i in range(n_lines)], \
                f"asal software screenshot x{len(shots)} (painting BAN)"
        return [ramtech_scene(i, n_lines) for i in range(n_lines)], \
            "drawn-motion-graphics MOCKUP (painting BAN; asal screenshot " \
            "inputs/ramtech mein daalo toh wahi chalega)"
    if kind == "editing":
        imgs = _real_input_images(
            "EDITING_BEFORE_AFTER_DIR",
            os.path.join(out_dir, "inputs", "editing"),
            os.path.join(os.path.dirname(os.path.abspath(out_dir)),
                         "inputs", "editing"))
        befores = [i for i in imgs if "before" in os.path.basename(i).lower()]
        afters = [i for i in imgs if "after" in os.path.basename(i).lower()]
        if befores and afters:
            return [_before_after_image(befores[i % len(befores)],
                                         afters[i % len(afters)], i)
                    for i in range(n_lines)], \
                f"asal before/after jodi x{min(len(befores), len(afters))}"
        style = (job.get("variety") or {}).get("style")
        return [editing_scene(i, n_lines, style)
                for i in range(n_lines)], \
            "drawn-before-after MOCKUP (asal jodi inputs/editing mein " \
            "before-1.jpg/after-1.jpg daalo toh wahi chalegi)"
    safe_job_id = _safe_id(job)
    assets = os.path.join(out_dir, "assets")
    os.makedirs(assets, exist_ok=True)
    force = os.environ.get("REEL_FACTORY_FORCE_IMAGE") == "1"
    no_net = os.environ.get("REEL_FACTORY_NO_NET") == "1"
    hero = os.path.join(assets, f"{safe_job_id}-photo-hero.jpg")
    borrowed = None  # lazy, sirf zaroorat par
    imgs, counts, errs = [], {}, []
    for i in range(n_lines):
        line_path = os.path.join(
            assets, f"{safe_job_id}-photo-line{i + 1}.jpg")
        have = (_safe_image_file(line_path)
                and os.path.getsize(line_path) > 20000)
        src = None
        if have and not force:
            route_file = line_path + ".route"
            route = _read_route_safe(route_file) or "route-unknown"
            src = f"cached-line-photo via {route}"
        elif not no_net:
            try:
                import gen_images
                route = gen_images.generate(
                    line_prompt(kind, i), line_path,
                    seed=200 + i * 17 + len(safe_job_id))
                src = f"generated-line-photo via {route}"
            except Exception as e:
                errs.append(_scrub_secrets(
                    f"line{i + 1}: {type(e).__name__}: {e}")[:300])
        if src is None and have:
            src = "cached-line-photo via route-unknown (router fail)"
        if src is not None:
            try:
                imgs.append(_hero_variants(line_path, 1, start=i)[0])
            except Exception as e:
                errs.append(_scrub_secrets(
                    f"line{i + 1} photo khuli nahi: "
                    f"{type(e).__name__}: {e}")[:300])
                imgs.append(_fallback_scene(kind, i, n_lines))
                src = "drawn-fallback (photo fail)"
        else:
            if _safe_image_file(hero) and os.path.getsize(hero) > 20000:
                imgs.append(_hero_variants(hero, 1, start=i)[0])
                src = "hero-photo (cached fallback)"
            else:
                if borrowed is None:
                    borrowed = _borrowed_hero(job, out_dir) or ""
                if borrowed:
                    imgs.append(_hero_variants(borrowed, 1, start=i)[0])
                    basename = os.path.basename(borrowed)
                    src = (f"hero-photo (borrowed {basename} fallback)")
                else:
                    imgs.append(_fallback_scene(kind, i, n_lines))
                    src = "drawn-fallback"
        counts[src] = counts.get(src, 0) + 1
    label = "per-line photo: " + ", ".join(
        f"{k} x{v}" for k, v in sorted(counts.items()))
    if errs:
        label += " | router errors: " + " ; ".join(errs)[:300]
    return imgs, label


# ------------------------------------------------------------------ audio
# midi note numbers; har kind ka chord progression (sine drone NAHI)
CHORDS = {
    "song": [(57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62)],      # Am F C G
    "shayari": [(57, 60, 64), (53, 57, 60), (50, 53, 57), (52, 56, 59)],   # Am F Dm E
    "bakchodi": [(48, 52, 55), (55, 59, 62), (57, 60, 64), (53, 57, 60)],  # C G Am F
    "editing": [(50, 54, 57), (57, 61, 64), (59, 62, 66), (55, 59, 62)],   # D A Bm G
    "ramtech": [(48, 52, 55), (53, 57, 60), (55, 59, 62), (48, 52, 55)],   # C F G C
}
```


## Reel B

```markdown
## Patch: hardened reel_factory functions

Replace the existing implementations of the listed functions with the code below.  
Add the following imports at the top of the module if not already present:

```python
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import wave
import hashlib
from pathlib import Path
```

New helper functions:

```python
# ---------------------------------------------------------------------------
# Private helpers for robustness
# ---------------------------------------------------------------------------

# Regex to strip absolute paths from error text
_PATH_RE = re.compile(r'(?<![\w.-])(?:/[^\s:]+)+(?![^\s:]*\w)')

def _scrub_error(msg: str) -> str:
    """Replace absolute paths with '<path>' in error strings."""
    return _PATH_RE.sub('<path>', msg)

def _finite_float(value, name):
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be numeric")
    if not math.isfinite(v):
        raise ValueError(f"{name} must be finite")
    return v

def _atomic_write_wav(out_path, channels, sampwidth, framerate, frames):
    """Write WAV atomically, refusing to follow symlinks on out_path."""
    out_path = os.path.abspath(out_path)
    d = os.path.dirname(out_path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(suffix='.wav', dir=d)
    try:
        with os.fdopen(fd, 'wb') as f:
            with wave.open(f, 'wb') as wf:
                wf.setnchannels(channels)
                wf.setsampwidth(sampwidth)
                wf.setframerate(framerate)
                wf.writeframes(frames)
        os.replace(tmp, out_path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise

def _read_wav_mono(path):
    """Decode any audio to mono float32, strict and fast."""
    try:
        proc = subprocess.run(
            ['ffmpeg', '-v', 'error', '-i', path,
             '-f', 'f32le', '-ar', '44100', '-ac', '1', '-'],
            capture_output=True, timeout=30, check=False)
    except subprocess.TimeoutExpired:
        raise RuntimeError('ffmpeg timeout while decoding audio')
    if proc.returncode != 0:
        msg = (proc.stderr or b'').decode('utf-8', errors='replace').strip()
        raise RuntimeError('ffmpeg decode failed: ' + _scrub_error(msg))
    raw = proc.stdout
    if len(raw) % 4 != 0:
        raise RuntimeError('ffmpeg produced invalid sample frame size')
    import numpy as np
    return np.frombuffer(raw, dtype=np.float32).copy()

def _read_wav_stereo(path):
    """Decode any audio to stereo float32 (n,2), strict and fast."""
    try:
        proc = subprocess.run(
            ['ffmpeg', '-v', 'error', '-i', path,
             '-f', 'f32le', '-ar', '44100', '-ac', '2', '-'],
            capture_output=True, timeout=30, check=False)
    except subprocess.TimeoutExpired:
        raise RuntimeError('ffmpeg timeout while decoding audio')
    if proc.returncode != 0:
        msg = (proc.stderr or b'').decode('utf-8', errors='replace').strip()
        raise RuntimeError('ffmpeg decode failed: ' + _scrub_error(msg))
    raw = proc.stdout
    if len(raw) % 8 != 0:
        raise RuntimeError('ffmpeg produced invalid stereo frames')
    import numpy as np
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy()

def _safe_cache_file(path, min_size, max_size=50_000_000):
    """Return True if path exists, is not a symlink, and size in range."""
    if not os.path.exists(path):
        return False
    if os.path.islink(path):
        return False
    try:
        sz = os.path.getsize(path)
    except OSError:
        return False
    return min_size <= sz <= max_size

def _safe_assets_dir(assets_dir):
    if not isinstance(assets_dir, str) or not assets_dir:
        raise ValueError('assets_dir must be a non-empty string')
    return os.path.abspath(assets_dir)
```

### 1. `_hz` (unchanged but guard)

```python
def _hz(midi):
    midi = _finite_float(midi, 'midi')
    return 440.0 * 2 ** ((midi - 69) / 12)
```

### 2. `make_music_bed`

```python
def make_music_bed(kind, durations, out_wav, gain=1.0):
    """Chord-progression pad + bass + halki arpeggio pluck, code se.
    Ye music-bed hai, gaya gaana NAHI (woh ACE-Step se aayega).
    gain<1 awaaz ke neeche duck karne ke liye (peak 0.72*gain)."""
    import numpy as np

    # -- strict input validation -----------------------------------
    if kind not in CHORDS:
        raise ValueError(f"unknown kind: {kind!r}")
    gain = _finite_float(gain, 'gain')
    if gain <= 0 or gain > 10:
        raise ValueError(f"gain out of range: {gain}")

    if isinstance(durations, (str, bytes, dict)) or not hasattr(durations, '__iter__'):
        raise TypeError("durations must be an iterable of numbers")
    durs = []
    for i, d in enumerate(durations):
        try:
            fd = float(d)
        except (TypeError, ValueError):
            raise ValueError(f"duration[{i}] not numeric: {d!r}")
        if not math.isfinite(fd) or fd < 0:
            raise ValueError(f"duration[{i}] invalid: {fd}")
        durs.append(fd)
    if not durs:
        raise ValueError("durations must not be empty")
    total = sum(durs)
    if total <= 0 or total > 3600:
        raise ValueError(f"total duration {total:g} out of range")

    sr = 44100
    chords = CHORDS[kind]
    n = int(total * sr)
    mix = np.zeros((n, 2), dtype=np.float64)
    pos = 0
    for ci, dur in enumerate(durs):
        chord = chords[ci % len(chords)]
        m = int(dur * sr)
        t = np.arange(m) / sr
        env = np.minimum(1, t / 0.45) * np.minimum(1, (dur - t) / 0.55)
        env = np.clip(env, 0, 1) ** 1.3
        seg = np.zeros((m, 2))
        for note in chord:                       # pad, harmonics + chorus
            f = _hz(note)
            for ch, det in enumerate((1.0, 1.0018)):
                seg[:, ch] += (0.30 * np.sin(2 * np.pi * f * det * t)
                               + 0.11 * np.sin(2 * np.pi * f * 2 * det * t)
                               + 0.045 * np.sin(2 * np.pi * f * 3 * det * t))
        bass = 0.34 * np.sin(2 * np.pi * _hz(chord[0] - 12) * t) \
            + 0.08 * np.sin(2 * np.pi * _hz(chord[0] - 12) * 2 * t)
        seg[:, 0] += bass; seg[:, 1] += bass
        beat = 0.62 if kind == "bakchodi" else 0.78
        k = 0
        while k * beat < dur - 0.1:              # arpeggio pluck
            note = chord[k % len(chord)] + 12
            start = int(k * beat * sr)
            ln = min(m - start, int(0.55 * sr))
            tt = np.arange(ln) / sr
            pluck = (np.sin(2 * np.pi * _hz(note) * tt)
                     + 0.35 * np.sin(2 * np.pi * _hz(note) * 2 * tt)) \
                * np.exp(-tt * 5.5) * 0.20
            seg[start:start + ln, k % 2] += pluck
            seg[start:start + ln, 1 - k % 2] += pluck * 0.55
            k += 1
        seg *= env[:, None]
        end = min(n, pos + m)
        mix[pos:end] += seg[:end - pos]
        pos += m

    fade = int(0.4 * sr)
    mix[:fade] *= np.linspace(0, 1, fade)[:, None]
    mix[-fade:] *= np.linspace(1, 0, fade)[:, None]
    peak = np.abs(mix).max() or 1.0
    pcm = (mix / peak * 0.72 * gain * 32767).astype("<i2")
    _atomic_write_wav(out_wav, 2, 2, sr, pcm.tobytes())
    return {"chords": len({c for c in chords}), "kind": "chord-pad-music-bed",
            "bed_gain": gain,
            "bed_peak_dbfs": round(20 * math.log10(0.72 * gain), 1),
            "note": "music-bed hai, gaya gaana nahi"}
```

### 3. `spoken_text`

```python
def spoken_text(line):
    if not isinstance(line, str):
        raise TypeError(f"line must be str, got {type(line).__name__}")
    return SHAYARI_SPOKEN.get(line, line)
```

### 4. `_tts_python`

```python
def _tts_python():
    here = os.path.dirname(os.path.abspath(__file__))
    env = os.environ.get("REEL_FACTORY_TTS_PYTHON")
    cands = []
    if env:
        cands.append(env)
    cands += [
        os.path.join(here, "..", "tools", "ttsvenv", "bin", "python"),
        "/tmp/ttsvenv/bin/python",
        sys.executable,
        "/usr/bin/python3",
        "/usr/bin/python",
    ]
    for c in cands:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return os.path.abspath(c)
    raise RuntimeError("no suitable TTS python executable found")
```

### 5. `_read_wav_mono` (already replaced by helper; keep alias if needed)

```python
def _read_wav_mono(path):
    return _read_wav_mono_helper(path)
```

(We already defined `_read_wav_mono` in the helper block above; keep that block. The above line is just an alias for clarity.)

### 6. `validate_voice_profile`

```python
def validate_voice_profile(prof):
    """Voice naam/rate/pitch jaanch — galat profile par TTS chup-chaap
    fail hone ke bajaye saaf wajah (ChatGPT P0)."""
    problems = []
    if not isinstance(prof, dict):
        return ["voice profile not a dict"]
    voice = prof.get("voice")
    rate = prof.get("rate")
    pitch = prof.get("pitch")
    if not isinstance(voice, str) or not _VOICE_RE.match(voice):
        problems.append(f"voice naam galat: {voice!r} "
                        "(hi-IN-SwaraNeural jaisa chahiye)")
    if not isinstance(rate, str) or not _RATE_RE.match(rate):
        problems.append(f"rate galat: {rate!r} (-8% jaisa)")
    if not isinstance(pitch, str) or not _PITCH_RE.match(pitch):
        problems.append(f"pitch galat: {pitch!r} (+2Hz jaisa)")
    return problems
```

### 7. `validate_voice_part`

```python
def validate_voice_part(part, line):
    """Bani awaaz asal hai: lambai, peak, khamoshi nahi."""
    problems = []
    if not isinstance(part, dict):
        return ["voice part not a dict"]
    try:
        dur = float(part.get("duration") or 0)
    except (TypeError, ValueError):
        dur = float('nan')
    if not math.isfinite(dur) or not (0.4 <= dur <= 20):
        problems.append(f"awaaz lambai {dur!r}s ajeeb hai ({line!r})")
    try:
        peak = float(part.get("peak") or 0)
    except (TypeError, ValueError):
        peak = float('nan')
    if not math.isfinite(peak) or peak < 0.05:
        problems.append(f"awaaz lagbhag khamosh hai ({line!r})")
    return problems
```

### 8. `synth_voice`

```python
def synth_voice(lines, kind, assets_dir):
    """Har line poori EK saans mein Edge TTS se. Returns list of
    {samples(float32 mono), duration, peak, spoken}. Cache assets/voice
    mein — wahi line dobara quota nahi khaati. Fail ho toh exception,
    caller imaandaari se gate block karega."""
    import time
    import numpy as np
    import hashlib

    if kind not in VOICE_PROFILES:
        raise ValueError(f"unknown voice kind: {kind!r}")
    if not isinstance(lines, list) or not lines:
        raise ValueError("lines must be a non-empty list of strings")
    for line in lines:
        if not isinstance(line, str) or not line.strip():
            raise ValueError(f"invalid line: {line!r}")

    assets_dir = _safe_assets_dir(assets_dir)
    prof = VOICE_PROFILES[kind]
    _vp = validate_voice_profile(prof)
    if _vp:
        raise RuntimeError("voice profile galat: " + "; ".join(_vp))

    here = os.path.dirname(os.path.abspath(__file__))
    tunnel = os.path.join(here, "edge_tts_tunnel.py")
    vdir = os.path.join(assets_dir, "voice")
    os.makedirs(vdir, exist_ok=True)

    tts_python = _tts_python()
    parts = []
    for line in lines:
        spoken = spoken_text(line)
        key = hashlib.sha1(
            f"{prof['voice']}|{prof['rate']}|{prof['pitch']}|{spoken}"
            .encode()).hexdigest()[:16]
        mp3 = os.path.join(vdir, f"{kind}-{key}.mp3")
        wav = os.path.join(vdir, f"{kind}-{key}.wav")

        # Generate mp3 if cache missing / invalid / oversize
        if not _safe_cache_file(mp3, 2000):
            last = None
            for attempt in range(3):
                try:
                    _r = subprocess.run(
                        [tts_python, tunnel, spoken, prof["voice"], mp3,
                         prof["rate"], prof["pitch"]],
                        capture_output=True, text=True, timeout=90)
                    if _r.returncode != 0:
                        err = (_r.stderr or _r.stdout or "").strip()[-300:]
                        raise RuntimeError(
                            "edge-tts tunnel fail: "
                            + (_scrub_error(err) or f"exit {_r.returncode}"))
                    if os.path.getsize(mp3) > 2000:
                        break
                    raise RuntimeError("TTS khaali file")
                except Exception as e:
                    last = e
                    time.sleep(2 + attempt * 2)
            else:
                raise RuntimeError(f"TTS fail ({spoken!r}): {last}")
        else:
            # Make sure mp3 is not a symlink and regenerate if it is
            if os.path.islink(mp3):
                os.unlink(mp3)
                return synth_voice(lines, kind, assets_dir)  # retry fresh

        # Convert to wav if missing or invalid
        if not _safe_cache_file(wav, 2000):
            try:
                subprocess.run(
                    ["ffmpeg", "-y", "-v", "error", "-i", mp3,
                     "-af", VOICE_CHAIN, "-ar", "44100", "-ac", "1", wav],
                    capture_output=True, timeout=60, check=True)
            except subprocess.CalledProcessError as e:
                msg = (e.stderr or b"").decode("utf-8", errors="replace").strip()
                raise RuntimeError("ffmpeg voice conversion failed: "
                                   + _scrub_error(msg))

        x = _read_wav_mono(wav)
        idx = np.where(np.abs(x) > 0.012)[0]      # kinare ki khamoshi kaato
        if len(idx):
            x = x[max(0, idx[0] - 900):idx[-1] + 1600]
        f = int(0.02 * 44100)                     # click na aaye
        if len(x) > 2 * f:
            x[:f] *= np.linspace(0, 1, f)
            x[-f:] *= np.linspace(1, 0, f)
        rms = float(np.sqrt(np.mean(x ** 2))) or 1.0
        gain = min(10 ** (-19 / 20) / rms, 0.90 / (np.abs(x).max() or 1))
        x = (x * gain).astype(np.float32)
        part = {"samples": x, "duration": round(len(x) / 44100, 3),
                "peak": round(float(np.abs(x).max()), 3),
                "spoken": spoken}
        _bad = validate_voice_part(part, line)
        if _bad:
            raise RuntimeError("voice validation fail: " + "; ".join(_bad))
        parts.append(part)
    return parts
```

### 9. `mix_voice_and_bed`

```python
def mix_voice_and_bed(parts, offsets, bed_wav, total, out_wav):
    """Voice (centre) + ducked bed ek stereo wav mein. Peak 0.94 se
    upar ho toh poora mix neeche — clipping zero."""
    import numpy as np
    sr = 44100

    # Validate parts
    if not isinstance(parts, list) or not parts:
        raise ValueError("parts must be a non-empty list")
    if not isinstance(offsets, (list, tuple)) or len(offsets) != len(parts):
        raise ValueError("offsets must match parts length")
    for i, off in enumerate(offsets):
        off = _finite_float(off, f"offset[{i}]")
        if off < 0 or off > 3600:
            raise ValueError(f"offset[{i}] out of range: {off}")
    total = _finite_float(total, "total")
    if total <= 0 or total > 3600:
        raise ValueError(f"total out of range: {total}")
    if not os.path.isfile(bed_wav):
        raise ValueError(f"bed_wav not found: {bed_wav}")

    bed = _read_wav_stereo(bed_wav)
    n = int(total * sr)
    mix = np.zeros((n, 2), dtype=np.float32)
    m = min(n, len(bed))
    mix[:m] += bed[:m]

    for part, off in zip(parts, offsets):
        if not isinstance(part, dict) or "samples" not in part:
            raise ValueError("malformed voice part")
        x = part["samples"]
        if not isinstance(x, np.ndarray) or x.dtype != np.float32:
            raise ValueError("voice samples must be float32 ndarray")
        if not np.all(np.isfinite(x)):
            raise ValueError("voice samples contain NaN/inf")
        a = int(off * sr)
        b = min(n, a + len(x))
        if b > a:
            mix[a:b, 0] += x[:b - a]
            mix[a:b, 1] += x[:b - a]
    peak = float(np.abs(mix).max()) or 1.0
    if peak > 0.94:
        mix *= 0.94 / peak
        peak = 0.94
    pcm = (np.clip(mix, -1, 1) * 32767).astype("<i2")
    _atomic_write_wav(out_wav, 2, 2, sr, pcm.tobytes())
    return round(peak, 3)
```

### 10. `image_detail`

```python
def image_detail(img):
    """Blank gradient pakadne ka metric: padosi pixel ka ausat farak.
    Naapa hua: v1 blank gradient 0.94, asal photo variant 1.96-2.35
    (scrim ke baad), drawn scene 3.5+. Threshold beech mein 1.6."""
    import numpy as np
    try:
        a = np.asarray(img.convert("L").resize((270, 480)), dtype=float)
        return float((np.abs(np.diff(a, axis=1)).mean()
                      + np.abs(np.diff(a, axis=0)).mean()) / 2)
    except Exception:
        return 0.0
```

### 11. `quality_gate`

```python
def quality_gate(bg_images, lines, kind, audio_meta=None,
                 bg_source=None):
    """'preview-ready' tabhi jab background asal visual ho (blank nahi),
    har line ka word-timing ho, text safe zone mein fit ho — aur
    shayari mein asal awaaz ho (sirf music-bed = adhuri reel)."""
    reasons, details = [], []

    # Strict type/length checks -----------------------------------------
    if not isinstance(bg_images, list) or not isinstance(lines, list):
        reasons.append("bg_images and lines must be lists")
        return {"ok": False, "reasons": reasons,
                "bg_detail": details, "words_timed": 0}
    if len(bg_images) != len(lines):
        reasons.append(f"bg_images count {len(bg_images)} != lines count {len(lines)}")

    # Validate kind
    if kind not in ("song", "shayari", "bakchodi"):
        reasons.append(f"invalid kind: {kind!r}")

    # bg_source handling: strict fail-closed ----------------------------
    if bg_source is not None:
        if not isinstance(bg_source, str):
            reasons.append("bg_source must be string or None")
        else:
            bad = banned_style_in(bg_source)
            low = bg_source.lower()
            draft = any(k in low for k in (
                "pollinations", "ovh", "route-unknown", "hero-photo",
                "borrowed", "drawn"))
            if bad or draft:
                reasons.append(
                    f"background asal normal photo nahi ({bg_source}) — "
                    "ye draft route ki painting-jaisi tasveer hai; "
                    "Cloudflare/Zhipu se asal photo generate hone par hi "
                    "preview-ready milega")

    # Image detail checks -------------------------------------------------
    for i, img in enumerate(bg_images):
        d = image_detail(img)
        details.append(round(d, 2))
        if not math.isfinite(d):
            reasons.append(f"line {i}: detail non-finite")
        elif d < DETAIL_MIN:
            reasons.append(f"line {i}: background blank/gradient "
                           f"(detail {d:.2f} < {DETAIL_MIN})")

    # Word timing and safe-zone checks ------------------------------------
    words = 0
    for line in lines:
        if not isinstance(line, str):
            reasons.append(f"line not str: {line!r}")
            continue
        timings = word_timings(line, line_duration(line))
        words += len(timings)
        if len(timings) != len(line.split()):
            reasons.append(f"word-timing adhura: {line!r}")
        for t in timings:
            if not isinstance(t, dict) or "start" not in t or "end" not in t:
                reasons.append(f"malformed timing in {line!r}")
                continue
            try:
                s = float(t["start"]); e = float(t["end"])
            except (TypeError, ValueError):
                reasons.append(f"non-numeric timing in {line!r}")
                continue
            if not math.isfinite(s) or not math.isfinite(e) or s >= e:
                reasons.append(f"word-timing ulta: {line!r}")
        if not boxes_in_safe_zone(layout_boxes(line, kind)):
            reasons.append(f"text safe zone se bahar: {line!r}")

    # Audio metadata strictness -------------------------------------------
    if kind == "shayari":
        if not isinstance(audio_meta, dict):
            reasons.append("shayari mein audio_meta missing")
        else:
            voice = audio_meta.get("voice")
            if voice is not True:
                reasons.append("shayari mein awaaz nahi (sirf music-bed) — "
                               "adhuri reel, preview-ready nahi")
            else:
                mix_peak = audio_meta.get("mix_peak", 0)
                bed_peak = audio_meta.get("bed_peak_dbfs", -99)
                if not math.isfinite(mix_peak):
                    reasons.append("mix_peak non-finite")
                elif mix_peak > 0.97:
                    reasons.append(f"audio clipping: peak {mix_peak}")
                if not math.isfinite(bed_peak):
                    reasons.append("bed_peak_dbfs non-finite")
                elif bed_peak > -24:
                    reasons.append(f"music-bed awaaz par bhaari: {bed_peak}dBFS")

    return {"ok": not reasons, "reasons": reasons,
            "bg_detail": details, "words_timed": words}
```

### 12. `_overlay_pill`

```python
def _overlay_pill(img, job, idx, total):
    """Pehle jaisa logo pill (channel + kind), sirf progress
    bindu/dots nahi — Rishabh 14 Dec sudhaar."""
    from PIL import ImageDraw, ImageFont
    if not isinstance(job, dict) or 'channel' not in job or 'kind' not in job:
        raise ValueError("job must be dict with 'channel' and 'kind'")
    try:
        channel_label = CHANNEL_NAMES[job['channel']]
        kind_label = KIND_LABELS.get(job['kind'], job['kind'])
    except (KeyError, TypeError) as e:
        raise ValueError(f"invalid job labels: {e}") from e

    d = ImageDraw.Draw(img, "RGBA")
    label = f"{channel_label}  ·  {kind_label}"
    font = ImageFont.truetype(SANS, 40)
    tw = d.textlength(label, font=font)
    _rr(d, [48, 110, 48 + tw + 96, 182], 36, fill=(8, 10, 24, 165),
        outline=(255, 196, 96, 200), width=2)
    d.ellipse([72, 132, 100, 160], fill=(255, 140, 40, 255))
    d.text((116, 146), label, font=font, fill=(255, 244, 224), anchor="lm")
    return img
```

### 13. `_drawtext_chain`

```python
def _drawtext_chain(job, line, duration, tmp, timings=None):
    """Har shabd apne samay par aata hai (cumulative), current shabd
    sunehra, pehle wale cream — asal word-by-word, daava nahi.
    timings mile toh awaaz-sync wale, warna pace wale."""
    import tempfile
    if not isinstance(job, dict) or 'kind' not in job:
        raise ValueError("job must be dict with 'kind'")

    if not isinstance(duration, (int, float)) or not math.isfinite(duration):
        raise ValueError(f"invalid duration: {duration!r}")
    if duration <= 0 or duration > 600:
        raise ValueError(f"duration out of range: {duration}")

    rows, size = layout_line(line, job["kind"])
    if timings is None:
        timings = word_timings(line, duration)
    flat = [b for row in rows for b in row]
    if len(flat) != len(timings):
        raise ValueError(f"timings count {len(timings)} != words {len(flat)}")

    # Validate timings
    for i, tm in enumerate(timings):
        if not isinstance(tm, dict):
            raise ValueError(f"timing[{i}] not dict")
        try:
            s = float(tm["start"]); e = float(tm["end"])
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"timing[{i}] missing/ bad start/end")
        if not math.isfinite(s) or not math.isfinite(e) or s < 0 or e > duration or s >= e:
            raise ValueError(f"timing[{i}] invalid interval: ({s},{e})")
        if "word" not in tm or tm["word"] != flat[i]["word"]:
            raise ValueError(f"timing[{i}] word mismatch")

    font = SERIF if job["kind"] in ("song", "shayari") else SANS
    parts = []
    for i, (box, tm) in enumerate(zip(flat, timings)):
        tf = os.path.join(tmp, f"w{i}.txt")
        # Write textfile atomically, refusing symlinks
        fd, tmp_tf = tempfile.mkstemp(suffix='.txt', dir=tmp)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(box["word"])
        os.replace(tmp_tf, tf)

        base = (f"drawtext=fontfile={font}:textfile={tf}:fontsize={size}"
                f":x={box['x']}:y={box['y']}:shadowcolor=black@0.85"
                f":shadowx=3:shadowy=4:borderw=2:bordercolor=black@0.45")
        fade = f"min(1\\,(t-{tm['start']})/0.22)"
        parts.append(f"{base}:fontcolor=0xFFC860"
                     f":enable='between(t,{tm['start']},{tm['end']})'"
                     f":alpha='{fade}'")
        if tm["end"] < duration - 1e-9:
            parts.append(f"{base}:fontcolor=0xFFF3DC"
                         f":enable='between(t,{tm['end']},{duration})'"
                         f":alpha='1'")
    return ",".join(parts)
```

**Integration notes:**
- The code assumes `CHANNEL_NAMES` and `KIND_LABELS` exist as global dicts. If they do not, define them or adjust `_overlay_pill` to use `.get()` with fallback.
- The helpers `_read_wav_mono_helper`, `_read_wav_stereo`, `_scrub_error`, `_atomic_write_wav`, `_safe_cache_file`, `_safe_assets_dir` are defined in the helper block and must be placed before any function that uses them.
- `_drawtext_chain` writes temporary text files using `tempfile.mkstemp` then `os.replace` to avoid symlink races. Ensure the `tmp` directory exists and is writable.
- `synth_voice` now strictly rejects symlinked cache files (regenerates) and enforces an oversize limit of 50 MB per cache file.
- All WAV outputs are written via `_atomic_write_wav` (temp + replace), which also prevents symlink attacks on the destination.
- Error messages received from subprocesses are scrubbed of absolute paths to avoid leaking internal paths.
- `image_detail` no longer lets malformed images crash the pipeline; it returns 0.0 to fail the gate safely.
- `quality_gate` now requires `audio_meta["voice"]` to be exactly `True` (boolean) and validates all numeric fields for finiteness.
- `validate_voice_part` now also rejects non-finite values; NaN will fail the `0.4 <= dur <= 20` check because `math.isfinite` is required.
- `mix_voice_and_bed` explicitly checks that samples are `np.float32` and finite, preventing NaN from corrupting output.

All updated functions preserve the original public interfaces and return types. The patch is complete and ready for application.
```


## Reel C

```python
# Splice note: replace the contents of reel_factory.py with this complete file.
# Added imports: math, re, shutil (standard library). All existing helpers are used unchanged.

import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

_MAX_LINE_LENGTH = 2000
_MIN_LINE_SECONDS = 0.1
_MAX_LINE_SECONDS = 300.0
_FFMPEG_TIMEOUT = 600
_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,254}$")


def _is_safe_name(name):
    return isinstance(name, str) and _SAFE_NAME_RE.fullmatch(name) is not None


def _reject_symlinks_in(path):
    current = os.path.abspath(path)
    parts = []
    while True:
        parts.append(current)
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    for part in reversed(parts):
        if os.path.islink(part):
            raise ValueError("symlink in path is not allowed")


def _prepare_out_dir(out_dir):
    if not isinstance(out_dir, str) or not out_dir:
        raise ValueError("invalid output directory")
    _reject_symlinks_in(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    _reject_symlinks_in(out_dir)
    return os.path.abspath(out_dir)


def _safe_output_path(out_dir, name):
    if not _is_safe_name(name):
        raise ValueError("unsafe output filename")
    out_dir = os.path.abspath(out_dir)
    target = os.path.join(out_dir, name)
    target_real = os.path.realpath(target)
    out_real = os.path.realpath(out_dir)
    if os.path.commonpath([out_real, target_real]) != out_real:
        raise ValueError("unsafe output path")
    if os.path.islink(target):
        raise ValueError("output symlink not allowed")
    return target


def _validate_line_seconds(line_seconds):
    if line_seconds is None:
        return None
    if isinstance(line_seconds, bool) or not isinstance(line_seconds, (int, float)):
        raise ValueError("line_seconds must be a finite number")
    value = float(line_seconds)
    if not math.isfinite(value) or value < _MIN_LINE_SECONDS or value > _MAX_LINE_SECONDS:
        raise ValueError("line_seconds is outside the allowed range")
    return value


def _validate_lines(lines):
    if not isinstance(lines, list) or not lines:
        raise ValueError("lines must be a non-empty list")
    result = []
    for i, line in enumerate(lines):
        if not isinstance(line, str):
            raise ValueError(f"line {i} is not text")
        if not line.strip():
            raise ValueError(f"line {i} is empty")
        if len(line) > _MAX_LINE_LENGTH:
            raise ValueError(f"line {i} is too long")
        for ch in line:
            if ord(ch) < 32 or ord(ch) == 127:
                raise ValueError(f"line {i} contains control characters")
        result.append(line)
    return result


def _finite_duration(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a finite number")
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ValueError(f"{label} must be finite and positive")
    return number


def _validate_gate(gate):
    if not isinstance(gate, dict):
        raise ValueError("quality gate is malformed")
    ok = gate.get("ok")
    if not isinstance(ok, bool):
        raise ValueError("quality gate ok must be boolean")
    return gate


def _scrub_text(text):
    s = str(text)
    home = os.path.expanduser("~")
    if home and home != "~":
        s = s.replace(home, "~")
    return s


def _viable_existing_audio(candidate, out_dir):
    if not isinstance(candidate, str) or not candidate:
        return None
    if not os.path.isabs(candidate):
        candidate = os.path.join(out_dir, candidate)
    if os.path.islink(candidate):
        return None
    if not os.path.isfile(candidate):
        return None
    candidate_real = os.path.realpath(candidate)
    out_real = os.path.realpath(out_dir)
    if os.path.commonpath([out_real, candidate_real]) != out_real:
        return None
    return candidate


def _write_json_atomic(path, data):
    out_dir = os.path.dirname(os.path.abspath(path))
    _reject_symlinks_in(out_dir)
    fd, tmp = tempfile.mkstemp(dir=out_dir, prefix=".manifest-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def render_with_meta(job, lines, out_dir, line_seconds=None,
                     audio_path=None, out_name=None):
    """audio_path mile toh wahi asal audio (ACE-Step gaya gaana) reel
    mein lagega. Shayari/bakchodi mein Edge TTS voiceover + ducked
    bed, segment lambai asal boli gayi awaaz se banti hai. Baaki
    chord music-bed. out_name file ka naam badalta hai (v2 jaisi)."""
    if not isinstance(job, dict):
        raise ValueError("job must be a dictionary")
    for key in ("id", "kind", "channel"):
        if key not in job or not isinstance(job[key], str):
            raise ValueError(f"job {key} is malformed")

    stem_candidate = out_name if out_name is not None else job["id"]
    if not _is_safe_name(stem_candidate):
        raise ValueError("unsafe output stem")

    out_dir = _prepare_out_dir(out_dir)
    stem = stem_candidate
    line_seconds = _validate_line_seconds(line_seconds)
    lines = _validate_lines(lines)

    voice_parts, voice_err = None, None
    want_voice = (
        job["kind"] in VOICE_PROFILES
        and audio_path is None
        and line_seconds is None
        and os.environ.get("REEL_FACTORY_NO_VOICE") != "1"
        and os.environ.get("REEL_FACTORY_NO_NET") != "1"
    )
    if want_voice:
        try:
            voice_parts = synth_voice(
                lines, job["kind"], os.path.join(out_dir, "assets"))
        except Exception as exc:
            voice_err = _scrub_text(exc)

    audio_dur = None
    if audio_path is not None:
        if not isinstance(audio_path, str) or not audio_path:
            raise ValueError("invalid audio path")
        if os.path.islink(audio_path):
            raise ValueError("audio path cannot be a symlink")
        if not os.path.isfile(audio_path):
            raise ValueError(f"audio file not found: {os.path.basename(audio_path)}")
        try:
            from media_probe import probe_audio
            probe_result = probe_audio(audio_path)
        except Exception as exc:
            raise ValueError("audio probe failed") from exc
        if not isinstance(probe_result, dict) or probe_result.get("ok") is not True:
            problems = probe_result.get("problems") if isinstance(probe_result, dict) else None
            problem_text = ""
            if isinstance(problems, list):
                problem_text = "; ".join(str(p) for p in problems)
            raise ValueError("invalid audio probe result" + (": " + problem_text if problem_text else ""))
        duration = probe_result.get("duration")
        if duration is None or isinstance(duration, bool):
            raise ValueError("invalid audio duration")
        try:
            audio_dur = float(duration)
        except (TypeError, ValueError):
            raise ValueError("invalid audio duration")
        if not math.isfinite(audio_dur) or audio_dur <= 0:
            raise ValueError("invalid audio duration")

    if audio_dur is not None:
        each = audio_dur / len(lines)
        durations = [round(each + (0.30 if i else 0), 3)
                     for i in range(len(lines))]
    elif voice_parts:
        if len(voice_parts) != len(lines):
            raise ValueError("voice synthesis result mismatch")
        durations = [round(max(2.8, VOICE_LEAD + p["duration"]
                               + (MISRA_PAUSE if i < len(lines) - 1
                                  else LAST_HOLD)), 3)
                     for i, p in enumerate(voice_parts)]
    else:
        durations = []
        for line in lines:
            if line_seconds is not None:
                duration = float(line_seconds)
            else:
                duration = line_duration(line)
            durations.append(round(_finite_duration(duration, "line duration"), 3))

    for i, duration in enumerate(durations):
        durations[i] = round(_finite_duration(duration, f"segment {i} duration"), 3)

    xfade = 0.30
    total = sum(durations) - xfade * (len(durations) - 1)
    if not math.isfinite(total) or total <= 0:
        raise ValueError("total duration must be finite and positive")

    bgs, bg_source = backgrounds(job, len(lines), out_dir, lines)
    if not isinstance(bgs, list) or len(bgs) != len(lines):
        raise ValueError("backgrounds result is malformed")

    tmp = None
    created_outside = []
    try:
        tmp = tempfile.mkdtemp(prefix="reel_factory_")

        if audio_path is not None:
            wav = audio_path
            audio_meta = {"kind": "ace-step-generated-song",
                          "file": audio_path, "voice": True,
                          "note": "ACE-Step se gaya gaana, reel mein laga"}
        else:
            bed_wav = os.path.join(tmp, "bed.wav")
            bed_durs = [d - (xfade if i else 0)
                        for i, d in enumerate(durations)]
            if any(not math.isfinite(b) or b <= 0 for b in bed_durs):
                raise ValueError("segment duration too short for crossfade")
            audio_meta = make_music_bed(
                job["kind"], bed_durs, bed_wav,
                gain=BED_GAIN_WITH_VOICE if voice_parts else 1.0)
            if not isinstance(audio_meta, dict):
                raise ValueError("music bed result is malformed")
            wav = bed_wav
            if voice_parts:
                offsets, acc = [], 0.0
                for i, d in enumerate(durations):
                    offsets.append(round(acc - xfade * i + VOICE_LEAD, 3))
                    acc += d
                wav = os.path.join(tmp, "mix.wav")
                audio_meta.update({
                    "voice": True,
                    "voice_profile": VOICE_PROFILES[job["kind"]],
                    "voice_line_durations": [p["duration"]
                                             for p in voice_parts],
                    "voice_offsets": offsets,
                    "misra_pause_sec": MISRA_PAUSE,
                    "mix_peak": mix_voice_and_bed(voice_parts, offsets,
                                                  bed_wav, total, wav),
                    "note": "asal awaaz + ducked music-bed, echo nahi"})
            else:
                audio_meta["voice"] = False
                if voice_err:
                    audio_meta["voice_error"] = voice_err

        gate = quality_gate(bgs, lines, job["kind"], audio_meta,
                            bg_source=bg_source)
        gate = _validate_gate(gate)

        segments = []
        for i, (line, dur) in enumerate(zip(lines, durations)):
            frame = _overlay_pill(bgs[i].copy(), job, i, len(lines))
            bg_png = _safe_output_path(out_dir, f"{stem}-{i}.png")
            created_outside.append(bg_png)
            frame.save(bg_png)
            seg = os.path.join(tmp, f"seg{i}.mp4")
            frames = int(dur * 30)
            if frames < 1:
                frames = 1
            zoom_in = i % 2 == 0
            z = (f"min(1+{0.11 / frames:.6f}*on,1.11)" if zoom_in
                 else f"max(1.11-{0.11 / frames:.6f}*on,1.0)")
            pan = 46 if i % 2 == 0 else -46
            timings = (word_timings(line, dur, VOICE_LEAD,
                                    voice_parts[i]["duration"])
                       if voice_parts else None)
            vf = (f"scale=1350:2400:flags=lanczos,zoompan=z='{z}'"
                  f":x='iw/2-(iw/zoom/2)+{pan}*(on/{frames}-0.5)'"
                  f":y='ih/2-(ih/zoom/2)-30*(on/{frames}-0.5)'"
                  f":d={frames}:s=1080x1920:fps=30"
                  + "," + _drawtext_chain(job, line, dur, tmp, timings)
                  + ",unsharp=5:5:0.55:5:5:0.0,eq=saturation=1.06:contrast=1.02,format=yuv420p")
            try:
                subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", bg_png,
                                "-vf", vf, "-t", str(dur), "-c:v", "libx264",
                                "-crf", "17", "-preset", "medium", seg],
                               check=True, timeout=_FFMPEG_TIMEOUT)
            except subprocess.TimeoutExpired:
                raise ValueError("ffmpeg timed out during segment render")
            except subprocess.CalledProcessError:
                raise ValueError("ffmpeg failed during segment render")
            segments.append(seg)

        inputs = []
        for seg in segments:
            inputs += ["-i", seg]
        filt, prev, offset = [], "0:v", 0.0
        for i in range(1, len(segments)):
            offset += durations[i - 1] - xfade
            if offset < 0:
                raise ValueError("segment durations too short for crossfade")
            out = f"vx{i}"
            filt.append(f"[{prev}][{i}:v]xfade=transition=fadeblack"
                        f":duration={xfade}:offset={offset:.2f}[{out}]")
            prev = out

        mp4 = _safe_output_path(out_dir, stem + ".mp4")
        if audio_path:
            af = ("loudnorm=I=-14:TP=-1.5:LRA=11,"
                  f"afade=t=out:st={max(total - 1.2, 0):.2f}:d=1.2")
        elif voice_parts:
            af = ("loudnorm=I=-15:TP=-1.5:LRA=7,"
                  f"afade=t=out:st={max(total - 0.9, 0):.2f}:d=0.9")
        else:
            af = "loudnorm=I=-14:TP=-1.5:LRA=11"

        if len(segments) == 1:
            filter_complex = f"[0:v]format=yuv420p[vout]"
        else:
            filter_complex = ";".join(filt) + f";[{prev}]format=yuv420p[vout]"

        created_outside.append(mp4)
        try:
            subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-i", wav,
                            "-filter_complex", filter_complex,
                            "-map", "[vout]", "-map", f"{len(segments)}:a",
                            "-c:v", "libx264", "-crf", "17", "-preset", "medium",
                            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                            "-af", af,
                            "-t", f"{total:.2f}", "-movflags", "+faststart", mp4],
                           check=True, timeout=_FFMPEG_TIMEOUT)
        except subprocess.TimeoutExpired:
            raise ValueError("ffmpeg timed out during final render")
        except subprocess.CalledProcessError:
            raise ValueError("ffmpeg failed during final render")

        probe_ok = False
        try:
            from media_probe import probe_media
            probe = probe_media(mp4)
        except Exception:
            probe = None

        if isinstance(probe, dict) and probe.get("ok") is True:
            width = probe.get("width")
            height = probe.get("height")
            duration = probe.get("duration")
            if (width == 1080 and height == 1920
                    and not isinstance(duration, bool)
                    and isinstance(duration, (int, float))
                    and math.isfinite(duration)
                    and duration > 0
                    and abs(duration - total) <= max(0.5, 0.02 * total)):
                probe_ok = True

        if not probe_ok:
            try:
                os.unlink(mp4)
            except OSError:
                pass
            if mp4 in created_outside:
                created_outside.remove(mp4)

        status = ("preview-ready"
                  if gate["ok"] and probe_ok
                  else "preview-blocked-quality")

        return {"file": mp4 if probe_ok else None,
                "duration_sec": round(total, 2),
                "background_source": bg_source,
                "quality": gate,
                "audio": audio_meta,
                "probe": {"ok": probe_ok, "reason": "ok" if probe_ok else "invalid output media"},
                "status": status}
    except BaseException:
        for path in created_outside:
            try:
                os.unlink(path)
            except OSError:
                pass
        raise
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)


def render(job, lines, out_dir, seconds_per_line=None):
    return render_with_meta(job, lines, out_dir,
                            line_seconds=seconds_per_line)["file"]


def run(out_dir, only=None, out_name=None):
    out_dir = _prepare_out_dir(out_dir)
    if out_name is not None and not _is_safe_name(out_name):
        raise ValueError("unsafe out_name")

    if only is not None:
        found = any(isinstance(q, dict) and q.get("id") == only
                    for q in QUEUE)
        if not found:
            print(f"unknown reel id: {only}", file=sys.stderr)
            raise ValueError("unknown reel id")

    manifest = {"posting": "BAND — 16 Dec taala, final OK ke baad hi",
                "reels": []}

    for job in QUEUE:
        job_id = job.get("id") if isinstance(job, dict) else None
        if only is not None and job_id != only:
            continue

        lines, src = script_lines(job)
        ace_job, audio_path = None, None
        if job["kind"] == "song":
            prev_path = os.path.join(out_dir, "ace-song-job.json")
            if os.path.islink(prev_path):
                raise ValueError("previous ACE job file symlink not allowed")
            if os.path.exists(prev_path):
                try:
                    with open(prev_path, "r", encoding="utf-8") as handle:
                        prev = json.load(handle)
                except Exception:
                    prev = {}
                if not isinstance(prev, dict):
                    prev = {}
                if prev.get("status") == "audio-ready":
                    candidate = prev.get("audio_file")
                    if candidate:
                        viable = _viable_existing_audio(candidate, out_dir)
                        if viable is not None:
                            ace_job, audio_path = prev, viable
                elif prev.get("status") == "error" and \
                        os.environ.get("ACE_ENABLED") != "true":
                    ace_job = prev

            if ace_job is None:
                ace_job = ace_submit(ace_payload(lines), out_dir)
                if not isinstance(ace_job, dict):
                    raise ValueError("ACE job result is malformed")
                if ace_job.get("status") == "audio-ready":
                    audio_path = ace_job.get("audio_file")
                    if audio_path:
                        audio_path = _viable_existing_audio(audio_path, out_dir)
                        if audio_path is None:
                            raise ValueError("ACE audio output is not usable")

        meta = render_with_meta(job, lines, out_dir,
                                audio_path=audio_path,
                                out_name=out_name if only else None)

        entry = {"id": job["id"], "channel": job["channel"],
                 "channel_name": CHANNEL_NAMES[job["channel"]],
                 "kind": job["kind"], "lines": lines, "script_source": src,
                 "file": meta["file"], "status": meta["status"],
                 "duration_sec": meta["duration_sec"],
                 "background_source": meta["background_source"],
                 "quality": meta["quality"], "audio": meta["audio"],
                 "probe": meta.get("probe"),
                 "word_timing": "word-by-word cumulative reveal"}
        if job["kind"] == "song":
            entry["ace"] = ace_job.get("status") if isinstance(ace_job, dict) else "missing"
            entry["note"] = (
                "ACE-Step gaya gaana reel mein laga hai"
                if audio_path else
                "preview chord music-bed par hai; asal gaya gaana "
                "ACE-Step job se aayega (HF token quota) — gaya "
                "gaana hone ka daava nahi")

        if isinstance(meta.get("file"), str) and meta["file"]:
            try:
                from storage_archive import archive_file
                entry["archive"] = archive_file(
                    meta["file"], caption=job["id"],
                    manifest_path=os.path.join(out_dir, "archive-manifest.json"))
            except Exception as exc:
                entry["archive"] = {"status": "archive jaanch fail: " + _scrub_text(exc)[:200]}
        else:
            entry["archive"] = {"status": "skipped-invalid-media"}

        manifest["reels"].append(entry)
        print(job["id"], entry["status"], src, meta["background_source"],
              "detail", meta["quality"].get("bg_detail"))

    _write_json_atomic(os.path.join(out_dir, "manifest.json"), manifest)
    return manifest


def main(argv=None):
    # istemaal: reel_factory.py [out_dir] [--only snap-shayari]
    #           [--out-name snap-shayari-v2] [--force-image]
    args = list(sys.argv[1:] if argv is None else argv)
    only = out_name = None
    if "--force-image" in args:
        os.environ["REEL_FACTORY_FORCE_IMAGE"] = "1"
        args.remove("--force-image")

    for flag in ("--only", "--out-name"):
        if flag in args:
            i = args.index(flag)
            if i + 1 >= len(args):
                raise ValueError(f"{flag} needs a value")
            value = args[i + 1]
            if flag == "--only":
                only = value
            else:
                out_name = value
            del args[i:i + 2]

    if len(args) > 1:
        raise ValueError("too many positional arguments")

    out = args[0] if args else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "output",
        "reel_queue_14dec_v2")
    return run(os.path.abspath(out), only=only, out_name=out_name)


if __name__ == "__main__":
    main()
```


## Song corrected

```python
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


def _validate_label_safe(label, field="label"):
    if not isinstance(label, str):
        raise ValueError(f"{field} must be string")
    if len(label) > MAX_LABEL_LEN:
        raise ValueError(f"{field} too long")
    if any(ord(c) < 32 and c not in "\n\t" for c in label):
        raise ValueError(f"{field} contains control characters")
    return label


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

    for size in range(base, 40, -4):
        font = ImageFont.truetype(rf.SERIF, size)
        space = probe.textlength(" ", font=font)
        rows, cur, cur_w = [], [], 0.0
        ok = True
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


def _drawtext_chain(line, duration, tmp, w, h):
    """Shabd-dar-shabd: current sunehra, pehle wale cream."""
    import reel_factory as rf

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

    parts = []
    for i, (box, tm) in enumerate(zip(boxes, timings)):
        tf = os.path.join(tmp, f"w{w}x{h}_{i}.txt")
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


def _render_one(spec_key, spec, audio_path, lines, bgs, out_dir, stem,
                audio_dur, label):
    expected_dims = {"long": (1920, 1080), "teaser": (1080, 1920)}
    if spec_key not in expected_dims:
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
    if spec["kind"] != spec_key:
        raise ValueError("spec kind mismatch")

    if isinstance(audio_dur, bool) or not isinstance(audio_dur, (int, float)):
        raise ValueError("audio duration invalid")
    audio_dur = float(audio_dur)
    if not (audio_dur > 0 and audio_dur < float("inf")):
        raise ValueError("audio duration invalid")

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
                        bg_source=""):
    """Do MP4 banao + dono ki ffprobe jaanch. Wapas:
    {status, outputs:{long,teaser}, quality, background_source,
     audio_sha256, duration_sec}
    status 'preview-ready' sirf jab dono probe pass + quality gate
    pass; warna 'preview-blocked-quality' + wajah outputs mein."""
    import p0_amal
    import reel_factory as rf
    from media_probe import probe_audio
    import re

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
    if bgs is None:
        bg_result = rf.backgrounds(job, len(lines), out_dir, lines)
        if not isinstance(bg_result, tuple) or len(bg_result) != 2:
            raise ValueError("backgrounds return malformed")
        bgs, bg_source = bg_result

    bgs = _validate_bgs(bgs)
    bg_source = _validate_bg_source(bg_source)

    audio_meta = {"kind": "ace-step-generated-song", "file": audio_path,
                  "voice": True}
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
    label = (f"{rf.CHANNEL_NAMES.get(job.get('channel'), 'SnapBakchod')}"
             f"  ·  {rf.KIND_LABELS.get('song', 'Gaana')}")
    label = _validate_label_safe(label, "label")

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
            "audio_duration_sec": audio_dur,
            "duration_sec": teaser_dur}
```

Splice/import notes:  
- Replace exactly the listed functions with the versions above; keep all other functions unchanged.  
- No module-level imports were added. `_cover` now imports `PIL.Image` locally; `render_song_outputs` imports `re` locally for reason scrubbing.  
- `_render_one` now validates `spec` before touching spec values, writes PNG/MP4 via same-directory temp files + `os.replace`, and cleans only regular non-symlink files.


## Reel A corrected

```python
# Splice note: replace the corresponding function definitions in the draft
# with the versions below.  Keep all functions not listed here unchanged.

import math
import os

# ------------------------------------------------------------- strict guards

def _strict_int(value, name, low=None, high=None):
    """Return an int, rejecting bools, non-ints, NaN/Inf, and out-of-range
    values.  Failure raises TypeError/ValueError and never silently clamps."""
    if isinstance(value, bool):
        raise TypeError(f"{name} must be an integer, not bool")
    if not isinstance(value, int):
        raise TypeError(f"{name} must be an integer, got {type(value).__name__}")
    if low is not None and value < low:
        raise ValueError(f"{name} must be >= {low}")
    if high is not None and value > high:
        raise ValueError(f"{name} must be <= {high}")
    return value


def _strict_float(value, name, low=None, high=None, exclude_zero=False):
    """Return a finite float, rejecting bools, non-numbers, NaN/Inf, and
    out-of-range values."""
    if isinstance(value, bool):
        raise TypeError(f"{name} must be a number, not bool")
    if not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a number, got {type(value).__name__}")
    f = float(value)
    if not math.isfinite(f):
        raise ValueError(f"{name} must be finite")
    if low is not None and f < low:
        raise ValueError(f"{name} must be >= {low}")
    if high is not None and f > high:
        raise ValueError(f"{name} must be <= {high}")
    if exclude_zero and f == 0:
        raise ValueError(f"{name} must not be zero")
    return f


def _strict_nonempty_str(value, name, max_len=None):
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string, got {type(value).__name__}")
    if not value.strip():
        raise ValueError(f"{name} must not be empty")
    if max_len is not None and len(value) > max_len:
        raise ValueError(f"{name} exceeds maximum length {max_len}")
    return value


# ------------------------------------------------------------- hero / line scenes

def hero_prompt(kind):
    _strict_nonempty_str(kind, "kind")
    if kind not in HERO_SCENES:
        raise ValueError("unknown hero scene kind")
    return _ensure_real_photo_prompt(HERO_SCENES[kind])


def line_prompt(kind, idx):
    _strict_nonempty_str(kind, "kind")
    if kind not in LINE_SCENES:
        raise ValueError("unknown line scene kind")
    _strict_int(idx, "idx")
    scenes = LINE_SCENES[kind]
    return _ensure_real_photo_prompt(scenes[idx % len(scenes)])


# ------------------------------------------------------------- lyrics env

def current_lyrics(env=None):
    if env is None:
        env = os.environ
    if not isinstance(env, dict):
        raise TypeError("env must be a dict or None")

    raw = env.get("ACE_LYRICS")
    if raw is None:
        return list(LYRICS)
    if not isinstance(raw, str):
        raise TypeError("ACE_LYRICS must be a string")

    lines = []
    for part in raw.replace("|", "\n").splitlines():
        cleaned = _clean_text(part, 500)
        if cleaned:
            lines.append(cleaned)
        if len(lines) >= 12:
            break
    if not lines:
        raise ValueError("ACE_LYRICS produced no non-empty lyric lines")
    return lines


def ace_lyrics_pronunciation(lines):
    if lines is None:
        return []
    if not isinstance(lines, list):
        raise TypeError("lines must be a list of strings")

    out = []
    for line in lines:
        if not isinstance(line, str):
            raise TypeError("each lyric line must be a string")
        line = _clean_text(line, 500)
        if not line:
            continue
        key = line.strip().lower().rstrip(",")
        if key in _PRONUNCIATION:
            out.append(_PRONUNCIATION[key])
            continue
        words = []
        for word in line.split():
            base = word.lower().strip(",.")
            if base in _WORD_PRONUNCIATION:
                words.append(_WORD_PRONUNCIATION[base])
            else:
                words.append(_clean_text(word, 50))
        out.append(" ".join(words))
    return out


# ------------------------------------------------------------- ACE payload

def ace_payload(lyrics_lines, bpm=None, duration=None, style=None,
                env=None):
    if env is None:
        env = os.environ
    if not isinstance(env, dict):
        raise TypeError("env must be a dict or None")

    if not isinstance(lyrics_lines, list):
        raise TypeError("lyrics_lines must be a list")
    if not lyrics_lines:
        raise ValueError("lyrics_lines must not be empty")

    sung = ace_lyrics_pronunciation(lyrics_lines)
    if not sung:
        raise ValueError("lyrics_lines produced no pronounceable lines")

    if bpm is None:
        bpm = env.get("ACE_BPM", 84)
        if bpm is None:
            bpm = 84
        else:
            bpm = _strict_int(bpm, "ACE_BPM", 40, 240)
    else:
        bpm = _strict_int(bpm, "bpm", 40, 240)

    if duration is None:
        duration = env.get("ACE_DURATION", 60)
        if duration is None:
            duration = 60
        else:
            duration = _strict_int(duration, "ACE_DURATION", 5, 300)
    else:
        duration = _strict_int(duration, "duration", 5, 300)

    if style is None:
        style = env.get("ACE_STYLE", ACE_STYLE)
        if style is None:
            style = ACE_STYLE
        else:
            style = _strict_nonempty_str(style, "ACE_STYLE")
    else:
        style = _strict_nonempty_str(style, "style")

    base_style = _clean_text(style, 1000)

    return {
        "model": "acestep-v15-turbo",
        "thinking": True,
        "vocal_language": "hi",
        "bpm": bpm,
        "steps": 8,
        "duration": duration,
        "batch_size": 1,
        "style": base_style + ", clear Hindi pronunciation, every word clearly sung",
        "lyrics": "[Verse]\n" + "\n".join(sung) + "\n[Chorus]\n"
                  + "\n".join(sung),
    }


def ace_gradio_data(payload):
    if not isinstance(payload, dict):
        raise TypeError("payload must be a dict")

    for key in ("model", "style", "lyrics"):
        if key not in payload:
            raise ValueError(f"payload missing required field: {key}")
        value = payload[key]
        if not isinstance(value, str):
            raise TypeError(f"payload.{key} must be a string")
        if not value.strip():
            raise ValueError(f"payload.{key} must not be empty")

    model = payload["model"]
    style = payload["style"]
    lyrics = payload["lyrics"]

    bpm = _strict_int(payload.get("bpm"), "bpm", 40, 240)
    steps = _strict_int(payload.get("steps"), "steps", 1, 64)
    duration = _strict_int(payload.get("duration"), "duration", 5, 300)
    batch = _strict_int(payload.get("batch_size"), "batch_size", 1, 16)

    thinking = payload.get("thinking", True)
    if not isinstance(thinking, bool):
        raise TypeError("thinking must be a bool")

    vocal = payload.get("vocal_language", "hi")
    if vocal is None:
        vocal = "hi"
    if not isinstance(vocal, str) or not vocal.strip():
        raise ValueError("vocal_language must be a non-empty string")
    vocal = _clean_text(vocal, 10)

    return [
        model,                     # selected_model
        "custom",                  # generation_mode
        "",                        # simple_query_input
        vocal,                     # simple_vocal_language
        style,                     # Prompt (caption)
        lyrics,                    # Lyrics
        bpm,                       # BPM
        "",                        # Key Signature
        "4",                       # Time Signature
        vocal,                     # Vocal Language
        steps,                     # DiT Inference Steps
        7.0,                       # guidance_scale
        True,                      # Random Seed
        "-1",                      # Seed
        None,                      # Reference Audio
        duration,                  # Audio Duration (s)
        batch,                     # batch size
        None,                      # Source Audio
        "",                        # Audio Codes
        0.0,                       # repainting_start
        -1,                        # repainting_end
        "Fill the audio semantic mask based on the given conditions:",
        1.0,                       # audio_cover_strength
        "text2music",              # task_type
        False,                     # use_adg
        0.0,                       # cfg_interval_start
        1.0,                       # cfg_interval_end
        3.0,                       # shift
        "ode",                     # Inference Method
        "",                        # Custom Timesteps
        "mp3",                     # Audio Format
        0.85,                      # LM Temperature
        thinking,                  # Thinking
        2.0,                       # LM CFG Scale
        0,                         # LM Top-K
        0.9,                       # LM Top-P
        "NO USER INPUT",           # LM Negative Prompt
        True,                      # use_cot_metas
        True,                      # use_cot_caption
        True,                      # use_cot_language
        None,                      # gr.State (chhupa input)
        False,                     # constrained_decoding_debug
        True,                      # allow_lm_batch
        False,                     # Get Scores
        False,                     # Get LRC
        0.5,                       # score_scale
        8,                         # lm_batch_chunk_size
        None,                      # track_name
        [],                        # complete_track_classes
        False,                     # parameter_167
        None, None, None, None,    # 4 gr.State (chhupe)
    ]


# ------------------------------------------------------------- script_lines

KNOWN_KINDS = {"song", "shayari", "bakchodi", "editing", "ramtech", "snap"}


def script_lines(job, history=None, hook=None):
    if not isinstance(job, dict):
        raise TypeError("job must be a dict")

    kind = job.get("kind")
    if not isinstance(kind, str) or kind not in KNOWN_KINDS:
        raise ValueError("unknown job kind")

    if history is not None:
        if not isinstance(history, list) or not all(
                isinstance(h, str) for h in history):
            raise TypeError("history must be a list of strings or None")

    if hook is not None and not isinstance(hook, str):
        raise TypeError("hook must be a string or None")

    if job.get("channel") == "snap":
        import snap_engine
        plan = snap_engine.pick_plan(
            job.get("snap_history"), seed=job.get("id", ""),
            kind=kind, topic=job.get("topic", ""))
        job["snap_plan"] = plan
        if not job.get("topic"):
            job["topic"] = (
                f"SnapBakchod {plan['comedy_engine']} comedy, "
                f"visual {plan['visual_mode']}, hook {plan['hook']}")

    raw_lines = job.get("lines")
    if raw_lines is None:
        raise ValueError("job must include 'lines'")
    if not isinstance(raw_lines, list):
        raise TypeError("lines must be a list of strings")

    lines = []
    for line in raw_lines:
        if not isinstance(line, str):
            raise TypeError("each line must be a string")
        cleaned = _clean_text(line, 500)
        if not cleaned:
            raise ValueError("lines must not contain empty strings")
        if cleaned not in lines:
            lines.append(cleaned)
        if len(lines) >= 8:
            break

    if not lines:
        raise ValueError("lines must not be empty")
    return lines, "rishabh-ke-shabd"


# ------------------------------------------------------------- word timings

def word_timings(line, duration, voice_start=None, voice_dur=None):
    if not isinstance(line, str):
        raise TypeError("line must be a string")
    text = line.strip()
    if not text:
        return []

    dur = _strict_float(duration, "duration", low=0.0)
    if dur <= 0:
        raise ValueError("duration must be positive")

    words = text.split()[:80]
    if not words:
        return []

    if (voice_start is None) != (voice_dur is None):
        raise ValueError("voice_start and voice_dur must be provided together")

    if voice_start is not None:
        vs = _strict_float(voice_start, "voice_start", low=0.0)
        vd = _strict_float(voice_dur, "voice_dur", low=0.0,
                            exclude_zero=True)
        weights = [min(2, len(word)) for word in words]
        total_w = sum(weights)
        out, acc = [], 0
        for word, weight in zip(words, weights):
            start = vs + vd * acc / total_w
            acc += weight
            end = vs + vd * acc / total_w
            out.append({
                "word": word,
                "start": round(start, 3),
                "end": round(end, 3),
            })
        return out

    step = (dur * 0.72) / len(words)
    out = []
    for i, word in enumerate(words):
        start = 0.25 + i * step
        end = dur if i + 1 == len(words) else 0.25 + (i + 1) * step
        out.append({
            "word": word,
            "start": round(start, 3),
            "end": round(end, 3),
        })
    return out


# ------------------------------------------------------------- layout

def _font(kind, size):
    from PIL import ImageFont
    size = _strict_int(size, "font size")
    if kind in ("song", "shayari"):
        return ImageFont.truetype(SERIF, size)
    return ImageFont.truetype(SANS, size)


def _fit_layout(line, kind):
    from PIL import Image, ImageDraw

    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    safe_x0, safe_x1 = SAFE["x0"], SAFE["x1"]
    safe_y0, safe_y1 = SAFE["y0"], SAFE["y1"]
    max_w = safe_x1 - safe_x0 - 40

    text = _clean_text(line, 300)
    words = text.split()
    if not words:
        words = [""]

    chosen_font = None
    chosen_rows = None
    chosen_size = None

    for size in range(82, 28, -3):
        font = _font(kind, size)
        space = probe.textlength(" ", font=font)

        rows = []
        cur = []
        cur_w = 0.0

        for word in words:
            word_w = probe.textlength(word, font=font)

            if word_w > max_w:
                # Split a word that is wider than the safe box.
                for ch in word:
                    ch_w = probe.textlength(ch, font=font)
                    if cur and cur_w + space + ch_w > max_w:
                        rows.append((cur, cur_w))
                        cur, cur_w = [ch], ch_w
                    elif cur:
                        cur.append(ch)
                        cur_w += space + ch_w
                    else:
                        cur.append(ch)
                        cur_w = ch_w
                continue

            if cur and cur_w + space + word_w > max_w:
                rows.append((cur, cur_w))
                cur, cur_w = [word], word_w
            elif cur:
                cur.append(word)
                cur_w += space + word_w
            else:
                cur.append(word)
                cur_w = word_w

        if cur:
            rows.append((cur, cur_w))

        rows = [row for row in rows if row[0]]
        if len(rows) > 2:
            continue

        line_h = int(size * 1.32)
        if safe_y1 - line_h * len(rows) >= safe_y0:
            chosen_font = font
            chosen_rows = rows
            chosen_size = size
            break

    if chosen_font is None:
        chosen_size = 30
        chosen_font = _font(kind, chosen_size)
        space = probe.textlength(" ", font=chosen_font)
        rows = []
        cur = []
        cur_w = 0.0

        for word in words:
            word_w = probe.textlength(word, font=chosen_font)
            if word_w > max_w:
                for ch in word:
                    ch_w = probe.textlength(ch, font=chosen_font)
                    if cur and cur_w + space + ch_w > max_w:
                        rows.append((cur, cur_w))
                        cur, cur_w = [ch], ch_w
                    elif cur:
                        cur.append(ch)
                        cur_w += space + ch_w
                    else:
                        cur.append(ch)
                        cur_w = ch_w
                continue

            if cur and cur_w + space + word_w > max_w:
                rows.append((cur, cur_w))
                cur, cur_w = [word], word_w
            elif cur:
                cur.append(word)
                cur_w += space + word_w
            else:
                cur.append(word)
                cur_w = word_w

        if cur:
            rows.append((cur, cur_w))
        chosen_rows = rows or [([""], 0.0)]

    line_h = int(chosen_size * 1.32)
    y = safe_y1 - line_h * len(chosen_rows)
    out = []

    for row, row_w in chosen_rows:
        if not row_w:
            row_w = sum(probe.textlength(word, font=chosen_font)
                        for word in row) + space * (len(row) - 1)
        x = (safe_x0 + safe_x1) / 2 - row_w / 2
        placed = []
        for word in row:
            word_w = probe.textlength(word, font=chosen_font)
            placed.append({
                "word": word,
                "x": round(x),
                "y": y,
                "w": round(word_w),
                "h": line_h,
            })
            x += word_w + space
        out.append(placed)
        y += line_h

    return out, chosen_size


def layout_line(line, kind):
    rows, size = _fit_layout(line, kind)
    return rows, size


# ------------------------------------------------------------- backgrounds

def backgrounds(job, n_lines, out_dir, lines=None):
    n_lines = _strict_int(n_lines, "n_lines", 1, 24)

    if not isinstance(job, dict):
        raise TypeError("job must be a dict")

    kind = job.get("kind")
    if not isinstance(kind, str) or kind not in KNOWN_KINDS:
        raise ValueError("unknown job kind")

    if kind == "ramtech":
        shots = _real_input_images(
            "RAMTECH_SCREENSHOTS_DIR",
            os.path.join(out_dir, "inputs", "ramtech"),
            os.path.join(os.path.dirname(os.path.abspath(out_dir)),
                         "inputs", "ramtech"))
        if shots:
            return [_cover_image(shots[i % len(shots)])
                    for i in range(n_lines)], \
                f"asal software screenshot x{len(shots)} (painting BAN)"
        return [ramtech_scene(i, n_lines) for i in range(n_lines)], \
            "drawn-motion-graphics MOCKUP"

    if kind == "editing":
        imgs = _real_input_images(
            "EDITING_BEFORE_AFTER_DIR",
            os.path.join(out_dir, "inputs", "editing"),
            os.path.join(os.path.dirname(os.path.abspath(out_dir)),
                         "inputs", "editing"))
        befores = [i for i in imgs if "before" in os.path.basename(i).lower()]
        afters = [i for i in imgs if "after" in os.path.basename(i).lower()]
        if befores and afters:
            return [_before_after_image(befores[i % len(befores)],
                                         afters[i % len(afters)], i)
                    for i in range(n_lines)], \
                f"asal before/after jodi x{min(len(befores), len(afters))}"
        style = (job.get("variety") or {}).get("style")
        return [editing_scene(i, n_lines, style)
                for i in range(n_lines)], \
            "drawn-before-after MOCKUP"

    safe_job_id = _safe_id(job)
    assets = os.path.join(out_dir, "assets")
    os.makedirs(assets, exist_ok=True)
    force = os.environ.get("REEL_FACTORY_FORCE_IMAGE") == "1"
    no_net = os.environ.get("REEL_FACTORY_NO_NET") == "1"
    hero = os.path.join(assets, f"{safe_job_id}-photo-hero.jpg")
    borrowed = None

    imgs, counts, errs = [], {}, []

    for i in range(n_lines):
        line_path = os.path.join(
            assets, f"{safe_job_id}-photo-line{i + 1}.jpg")
        have = (_safe_image_file(line_path)
                and os.path.getsize(line_path) > 20000)
        src = None

        if have and not force:
            route_file = line_path + ".route"
            route = _read_route_safe(route_file) or "route-unknown"
            src = f"cached-line-photo via {route}"
        elif not no_net:
            try:
                import gen_images
                route = gen_images.generate(
                    line_prompt(kind, i), line_path,
                    seed=200 + i * 17 + len(safe_job_id))
                src = f"generated-line-photo via {route}"
            except Exception as e:
                errs.append(_scrub_secrets(
                    f"line{i + 1}: {type(e).__name__}: {e}")[:300])

        if src is None and have:
            src = "cached-line-photo via route-unknown (router fail)"

        if src is not None:
            try:
                imgs.append(_hero_variants(line_path, 1, start=i)[0])
            except Exception as e:
                errs.append(_scrub_secrets(
                    f"line{i + 1} photo khuli nahi: "
                    f"{type(e).__name__}: {e}")[:300])
                imgs.append(_fallback_scene(kind, i, n_lines))
                src = "drawn-fallback (photo fail)"
        else:
            if _safe_image_file(hero) and os.path.getsize(hero) > 20000:
                imgs.append(_hero_variants(hero, 1, start=i)[0])
                src = "hero-photo (cached fallback)"
            else:
                if borrowed is None:
                    borrowed = _borrowed_hero(job, out_dir) or ""
                if borrowed:
                    imgs.append(_hero_variants(borrowed, 1, start=i)[0])
                    basename = os.path.basename(borrowed)
                    src = f"hero-photo (borrowed {basename} fallback)"
                else:
                    imgs.append(_fallback_scene(kind, i, n_lines))
                    src = "drawn-fallback"

        counts[src] = counts.get(src, 0) + 1

    label = "per-line photo: " + ", ".join(
        f"{key} x{count}" for key, count in sorted(counts.items()))
    if errs:
        label += " | router errors: " + " ; ".join(errs)[:300]
    return imgs, label
```


## Reel micro

```python
def ace_payload(lyrics_lines, bpm=None, duration=None, style=None,
                env=None):
    from collections.abc import Mapping

    if env is None:
        env = os.environ
    if not isinstance(env, Mapping):
        raise TypeError("env must be a Mapping or None")

    if not isinstance(lyrics_lines, list):
        raise TypeError("lyrics_lines must be a list")
    if not lyrics_lines:
        raise ValueError("lyrics_lines must not be empty")

    sung = ace_lyrics_pronunciation(lyrics_lines)
    if not sung:
        raise ValueError("lyrics_lines produced no pronounceable lines")

    if bpm is None:
        bpm = env.get("ACE_BPM", 84)
        if bpm is None:
            bpm = 84
        else:
            bpm = _strict_int(bpm, "ACE_BPM", 40, 240)
    else:
        bpm = _strict_int(bpm, "bpm", 40, 240)

    if duration is None:
        duration = env.get("ACE_DURATION", 60)
        if duration is None:
            duration = 60
        else:
            duration = _strict_int(duration, "ACE_DURATION", 5, 300)
    else:
        duration = _strict_int(duration, "duration", 5, 300)

    if style is None:
        style = env.get("ACE_STYLE", ACE_STYLE)
        if style is None:
            style = ACE_STYLE
        else:
            style = _strict_nonempty_str(style, "ACE_STYLE")
    else:
        style = _strict_nonempty_str(style, "style")

    base_style = _clean_text(style, 1000)

    return {
        "model": "acestep-v15-turbo",
        "thinking": True,
        "vocal_language": "hi",
        "bpm": bpm,
        "steps": 8,
        "duration": duration,
        "batch_size": 1,
        "style": base_style + ", clear Hindi pronunciation, every word clearly sung",
        "lyrics": "[Verse]\n" + "\n".join(sung) + "\n[Chorus]\n"
                  + "\n".join(sung),
    }


def _fit_layout(line, kind):
    from PIL import Image, ImageDraw

    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    safe_x0, safe_x1 = SAFE["x0"], SAFE["x1"]
    safe_y0, safe_y1 = SAFE["y0"], SAFE["y1"]
    max_w = safe_x1 - safe_x0 - 40

    text = _clean_text(line, 300)
    words = text.split()
    if not words:
        words = [""]

    min_font = _font(kind, 30)
    for word in words:
        if probe.textlength(word, font=min_font) > max_w:
            raise ValueError(
                f"word {word!r} does not fit inside safe zone even at "
                "minimum font size")

    chosen_font = None
    chosen_rows = None
    chosen_size = None

    for size in range(82, 28, -3):
        font = _font(kind, size)
        space = probe.textlength(" ", font=font)

        word_widths = [probe.textlength(word, font=font) for word in words]
        if any(ww > max_w for ww in word_widths):
            continue

        rows = []
        cur = []
        cur_w = 0.0

        for word, word_w in zip(words, word_widths):
            if cur and cur_w + space + word_w > max_w:
                rows.append((cur, cur_w))
                cur, cur_w = [word], word_w
            elif cur:
                cur.append(word)
                cur_w += space + word_w
            else:
                cur.append(word)
                cur_w = word_w

        if cur:
            rows.append((cur, cur_w))

        rows = [row for row in rows if row[0]]
        if len(rows) > 2:
            continue

        line_h = int(size * 1.32)
        if safe_y1 - line_h * len(rows) >= safe_y0:
            chosen_font = font
            chosen_rows = rows
            chosen_size = size
            break

    if chosen_font is None:
        chosen_size = 30
        chosen_font = _font(kind, chosen_size)
        space = probe.textlength(" ", font=chosen_font)
        word_widths = [probe.textlength(word, font=chosen_font)
                       for word in words]
        rows = []
        cur = []
        cur_w = 0.0

        for word, word_w in zip(words, word_widths):
            if cur and cur_w + space + word_w > max_w:
                rows.append((cur, cur_w))
                cur, cur_w = [word], word_w
            elif cur:
                cur.append(word)
                cur_w += space + word_w
            else:
                cur.append(word)
                cur_w = word_w

        if cur:
            rows.append((cur, cur_w))
        chosen_rows = rows or [([""], 0.0)]

    line_h = int(chosen_size * 1.32)
    y = safe_y1 - line_h * len(chosen_rows)
    out = []

    for row, row_w in chosen_rows:
        if not row_w:
            row_w = sum(probe.textlength(word, font=chosen_font)
                        for word in row) + space * (len(row) - 1)
        x = (safe_x0 + safe_x1) / 2 - row_w / 2
        placed = []
        for word in row:
            word_w = probe.textlength(word, font=chosen_font)
            placed.append({
                "word": word,
                "x": round(x),
                "y": y,
                "w": round(word_w),
                "h": line_h,
            })
            x += word_w + space
        out.append(placed)
        y += line_h

    return out, chosen_size


def layout_line(line, kind):
    rows, size = _fit_layout(line, kind)
    return rows, size


def quality_gate(bg_images, lines, kind, audio_meta=None,
                 bg_source=None):
    """'preview-ready' tabhi jab background asal visual ho (blank nahi),
    har line ka word-timing ho, text safe zone mein fit ho — aur
    shayari mein asal awaaz ho (sirf music-bed = adhuri reel)."""
    reasons, details = [], []

    # Strict type/length checks -----------------------------------------
    if not isinstance(bg_images, list) or not isinstance(lines, list):
        reasons.append("bg_images and lines must be lists")
        return {"ok": False, "reasons": reasons,
                "bg_detail": details, "words_timed": 0}
    if len(bg_images) != len(lines):
        reasons.append(f"bg_images count {len(bg_images)} != lines count {len(lines)}")

    # Validate kind
    if kind not in ("song", "shayari", "bakchodi", "editing", "ramtech"):
        reasons.append(f"invalid kind: {kind!r}")

    # bg_source handling: strict fail-closed ----------------------------
    if bg_source is not None:
        if not isinstance(bg_source, str):
            reasons.append("bg_source must be string or None")
        else:
            bad = banned_style_in(bg_source)
            low = bg_source.lower()
            draft = any(k in low for k in (
                "pollinations", "ovh", "route-unknown", "hero-photo",
                "borrowed", "drawn"))
            if bad or draft:
                reasons.append(
                    f"background asal normal photo nahi ({bg_source}) — "
                    "ye draft route ki painting-jaisi tasveer hai; "
                    "Cloudflare/Zhipu se asal photo generate hone par hi "
                    "preview-ready milega")

    # Image detail checks -------------------------------------------------
    for i, img in enumerate(bg_images):
        d = image_detail(img)
        details.append(round(d, 2))
        if not math.isfinite(d):
            reasons.append(f"line {i}: detail non-finite")
        elif d < DETAIL_MIN:
            reasons.append(f"line {i}: background blank/gradient "
                           f"(detail {d:.2f} < {DETAIL_MIN})")

    # Word timing and safe-zone checks ------------------------------------
    words = 0
    for line in lines:
        if not isinstance(line, str):
            reasons.append(f"line not str: {line!r}")
            continue
        timings = word_timings(line, line_duration(line))
        words += len(timings)
        if len(timings) != len(line.split()):
            reasons.append(f"word-timing adhura: {line!r}")
        for t in timings:
            if not isinstance(t, dict) or "start" not in t or "end" not in t:
                reasons.append(f"malformed timing in {line!r}")
                continue
            try:
                s = float(t["start"]); e = float(t["end"])
            except (TypeError, ValueError):
                reasons.append(f"non-numeric timing in {line!r}")
                continue
            if not math.isfinite(s) or not math.isfinite(e) or s >= e:
                reasons.append(f"word-timing ulta: {line!r}")
        if not boxes_in_safe_zone(layout_boxes(line, kind)):
            reasons.append(f"text safe zone se bahar: {line!r}")

    # Audio metadata strictness -------------------------------------------
    if kind == "shayari":
        if not isinstance(audio_meta, dict):
            reasons.append("shayari mein audio_meta missing")
        else:
            voice = audio_meta.get("voice")
            if voice is not True:
                reasons.append("shayari mein awaaz nahi (sirf music-bed) — "
                               "adhuri reel, preview-ready nahi")
            else:
                mix_peak = audio_meta.get("mix_peak", 0)
                bed_peak = audio_meta.get("bed_peak_dbfs", -99)
                if not math.isfinite(mix_peak):
                    reasons.append("mix_peak non-finite")
                elif mix_peak > 0.97:
                    reasons.append(f"audio clipping: peak {mix_peak}")
                if not math.isfinite(bed_peak):
                    reasons.append("bed_peak_dbfs non-finite")
                elif bed_peak > -24:
                    reasons.append(f"music-bed awaaz par bhaari: {bed_peak}dBFS")

    return {"ok": not reasons, "reasons": reasons,
            "bg_detail": details, "words_timed": words}
```


## Corrected-2 quality+song spec

```python
def quality_gate(bg_images, lines, kind, audio_meta=None,
                 bg_source=None):
    """'preview-ready' tabhi jab background asal visual ho (blank nahi),
    har line ka word-timing ho, text safe zone mein fit ho — aur
    shayari mein asal awaaz ho (sirf music-bed = adhuri reel)."""
    reasons, details = [], []

    # Strict type/length checks -----------------------------------------
    if not isinstance(bg_images, list) or not isinstance(lines, list):
        reasons.append("bg_images and lines must be lists")
        return {"ok": False, "reasons": reasons,
                "bg_detail": details, "words_timed": 0}
    if len(bg_images) != len(lines):
        reasons.append(f"bg_images count {len(bg_images)} != lines count {len(lines)}")

    # Validate kind
    if kind not in ("song", "shayari", "bakchodi", "editing", "ramtech"):
        reasons.append(f"invalid kind: {kind!r}")

    # bg_source handling: strict fail-closed ----------------------------
    # Snap photo/draft-route rule applies only to song/shayari/bakchodi.
    # editing/ramtech mockups are allowed to use drawn/motion-graphics bg.
    if bg_source is not None:
        if not isinstance(bg_source, str):
            reasons.append("bg_source must be string or None")
        elif kind in ("song", "shayari", "bakchodi"):
            bad = banned_style_in(bg_source)
            low = bg_source.lower()
            draft = any(k in low for k in (
                "pollinations", "ovh", "route-unknown", "hero-photo",
                "borrowed", "drawn"))
            if bad or draft:
                reasons.append(
                    f"background asal normal photo nahi ({bg_source}) — "
                    "ye draft route ki painting-jaisi tasveer hai; "
                    "Cloudflare/Zhipu se asal photo generate hone par hi "
                    "preview-ready milega")

    # Image detail checks -------------------------------------------------
    for i, img in enumerate(bg_images):
        d = image_detail(img)
        details.append(round(d, 2))
        if not math.isfinite(d):
            reasons.append(f"line {i}: detail non-finite")
        elif d < DETAIL_MIN:
            reasons.append(f"line {i}: background blank/gradient "
                           f"(detail {d:.2f} < {DETAIL_MIN})")

    # Word timing and safe-zone checks ------------------------------------
    words = 0
    for line in lines:
        if not isinstance(line, str):
            reasons.append(f"line not str: {line!r}")
            continue
        timings = word_timings(line, line_duration(line))
        words += len(timings)
        if len(timings) != len(line.split()):
            reasons.append(f"word-timing adhura: {line!r}")
        for t in timings:
            if not isinstance(t, dict) or "start" not in t or "end" not in t:
                reasons.append(f"malformed timing in {line!r}")
                continue
            try:
                s = float(t["start"]); e = float(t["end"])
            except (TypeError, ValueError):
                reasons.append(f"non-numeric timing in {line!r}")
                continue
            if not math.isfinite(s) or not math.isfinite(e) or s >= e:
                reasons.append(f"word-timing ulta: {line!r}")
        if not boxes_in_safe_zone(layout_boxes(line, kind)):
            reasons.append(f"text safe zone se bahar: {line!r}")

    # Audio metadata strictness -------------------------------------------
    if kind == "shayari":
        if not isinstance(audio_meta, dict):
            reasons.append("shayari mein audio_meta missing")
        else:
            voice = audio_meta.get("voice")
            if voice is not True:
                reasons.append("shayari mein awaaz nahi (sirf music-bed) — "
                               "adhuri reel, preview-ready nahi")
            else:
                mix_peak = audio_meta.get("mix_peak", 0)
                bed_peak = audio_meta.get("bed_peak_dbfs", -99)
                if not math.isfinite(mix_peak):
                    reasons.append("mix_peak non-finite")
                elif mix_peak > 0.97:
                    reasons.append(f"audio clipping: peak {mix_peak}")
                if not math.isfinite(bed_peak):
                    reasons.append("bed_peak_dbfs non-finite")
                elif bed_peak > -24:
                    reasons.append(f"music-bed awaaz par bhaari: {bed_peak}dBFS")

    return {"ok": not reasons, "reasons": reasons,
            "bg_detail": details, "words_timed": words}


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
```


## Song micro drawtext

```python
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
```
