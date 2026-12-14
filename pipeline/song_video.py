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
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

TEASER_MAX_SEC = 30.0
# container rounding ki chhoot — render -t 30 par hi rukta hai
TEASER_PROBE_MAX_SEC = 30.5
LONG_MAX_SEC = 900.0
XFADE = 0.30


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return "sha256-" + h.hexdigest()


def _cover(img, w, h):
    from PIL import Image
    scale = max(w / img.width, h / img.height)
    big = img.resize((int(img.width * scale) + 1,
                      int(img.height * scale) + 1), Image.LANCZOS)
    x = (big.width - w) // 2
    y = (big.height - h) // 2
    return big.crop((x, y, x + w, y + h))


def _frame(img, w, h):
    """Ek background ko target frame mein. Portrait photo -> 16:9 mein
    blurred fill + beech mein poori photo; 9:16 mein seedha cover.
    Neeche dark scrim taaki lyrics padhe jayein."""
    from PIL import Image, ImageDraw, ImageFilter, ImageOps
    img = ImageOps.exif_transpose(img).convert("RGB")  # EXIF ghumav sahi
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


def _pill(frame, label):
    import reel_factory as rf
    from PIL import ImageDraw, ImageFont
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
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    max_w = int(w * 0.86)
    base = 82 if h > w else 64
    for size in range(base, 40, -4):
        font = ImageFont.truetype(rf.SERIF, size)
        space = probe.textlength(" ", font=font)
        rows, cur, cur_w = [], [], 0.0
        for word in line.split():
            ww = probe.textlength(word, font=font)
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
    boxes, size = _word_layout(line, w, h)
    timings = rf.word_timings(line, duration)
    parts = []
    for i, (box, tm) in enumerate(zip(boxes, timings)):
        tf = os.path.join(tmp, f"w{w}x{h}_{i}.txt")
        with open(tf, "w", encoding="utf-8") as f:
            f.write(box["word"])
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


def _segments_for(lines, audio_dur, window_sec):
    """(line_idx, duration) list window ke andar. Line ka hissa
    window se bahar ho toh kata hua hissa hi chalega."""
    each = audio_dur / max(len(lines), 1)
    segs, acc = [], 0.0
    for i in range(len(lines)):
        start, end = i * each, (i + 1) * each
        if start >= window_sec:
            break
        dur = min(end, window_sec) - start
        if dur > 0.4:
            segs.append((i, round(dur, 3)))
            acc += dur
    return segs, round(acc, 3)


def _render_one(spec_key, spec, audio_path, lines, bgs, out_dir, stem,
                audio_dur, label):
    w, h = int(spec["w"]), int(spec["h"])
    window = (min(TEASER_MAX_SEC, audio_dur) if spec_key == "teaser"
              else audio_dur)
    segs, total = _segments_for(lines, audio_dur, window)
    if not segs or total < 3:
        raise ValueError(f"{spec_key}: gaana bahut chhota "
                         f"({audio_dur}s) — MP4 nahi banega")
    tmp = tempfile.mkdtemp(prefix=f"song_{spec_key}_")
    seg_files, durations = [], []
    for n, (idx, dur) in enumerate(segs):
        frame = _pill(_frame(bgs[idx % len(bgs)], w, h), label)
        # Ken Burns pan: frame 1.1x bada rakho, crop khidki dheere
        # sarke — zoompan har frame lanczos resize karke nightly ko
        # dugna samay khata tha (naapa hua), pan wahi motion deta hai.
        from PIL import Image
        big = frame.resize((int(w * 1.1), int(h * 1.1)),
                           Image.LANCZOS)
        png = os.path.join(out_dir, f"{stem}-{spec_key}-{idx}.png")
        big.save(png)
        seg = os.path.join(tmp, f"seg{n}.mp4")
        pan = "(iw-ow)*t/{d}" if n % 2 == 0 else "(iw-ow)*(1-t/{d})"
        vf = (f"crop={w}:{h}:x='{pan.format(d=dur)}':y='(ih-oh)/2',"
              + _drawtext_chain(lines[idx], dur, tmp, w, h)
              + ",unsharp=5:5:0.55:5:5:0.0,"
                "eq=saturation=1.06:contrast=1.02,format=yuv420p")
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-loop", "1",
             "-framerate", "24", "-t", str(dur), "-i", png, "-vf", vf,
             "-c:v", "libx264", "-crf", "17",
             "-preset", "superfast", seg], check=True, cwd=tmp)
        seg_files.append(seg)
        durations.append(dur)
    # crossfade chain (reel_factory jaisa fadeblack dip)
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
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", *inputs, "-i", audio_path,
         "-filter_complex", filt,
         "-map", "[vout]", "-map", f"{len(seg_files)}:a",
         "-c:v", "libx264", "-crf", "17", "-preset", "superfast",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
         "-af", af, "-t", f"{total:.2f}",
         "-map_metadata", "-1", "-r", "24",
         "-movflags", "+faststart", mp4], check=True)
    from media_probe import probe_media
    probe = probe_media(
        mp4, width=w, height=h, min_duration=3,
        max_duration=(TEASER_PROBE_MAX_SEC if spec_key == "teaser"
                      else LONG_MAX_SEC))
    return {"platform": spec["platform"], "kind": spec["kind"],
            "aspect": spec["aspect"], "width": w, "height": h,
            "file": mp4, "artifact": os.path.basename(mp4),
            "bytes": os.path.getsize(mp4) if os.path.isfile(mp4) else 0,
            "duration_sec": probe.get("duration") or total,
            "sha256": _sha256_file(mp4) if os.path.isfile(mp4) else "",
            "probe": probe, "ok": bool(probe.get("ok"))}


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
    os.makedirs(out_dir, exist_ok=True)
    lines = [str(x).strip() for x in (lines or []) if str(x).strip()]
    if not lines:
        raise ValueError("lyrics lines nahi — gaana video band")
    apr = probe_audio(audio_path)
    if not apr.get("ok"):
        raise ValueError("gaana audio ffprobe fail: "
                         + "; ".join(apr.get("problems") or []))
    audio_dur = float(apr["duration"])
    if bgs is None:
        bgs, bg_source = rf.backgrounds(job, len(lines), out_dir, lines)
    audio_meta = {"kind": "ace-step-generated-song", "file": audio_path,
                  "voice": True}
    gate = rf.quality_gate(bgs, lines, "song", audio_meta,
                           bg_source=bg_source)
    stem = str(job.get("id") or "song")
    label = (f"{rf.CHANNEL_NAMES.get(job.get('channel'), 'SnapBakchod')}"
             f"  ·  {rf.KIND_LABELS.get('song', 'Gaana')}")
    specs = p0_amal.song_outputs()
    # Dono render saath-saath (ffmpeg alag process) — ek ke baad ek
    # chalane se nightly dugna samay khata tha.
    from concurrent.futures import ThreadPoolExecutor
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            futs = {key: pool.submit(_render_one, key, specs[key],
                                     audio_path, lines, bgs, out_dir,
                                     stem, audio_dur, label)
                    for key in ("long", "teaser")}
            outputs = {key: fut.result()
                       for key, fut in futs.items()}
    except Exception:
        # aadha kaam safal file chhodkar nahi jayega (fail-closed)
        for key in ("long", "teaser"):
            try:
                os.remove(os.path.join(out_dir, f"{stem}-{key}.mp4"))
            except OSError:
                pass
        raise
    # Alag file hona pakka — ek hi bytes dono jagah = fail
    same = (outputs["long"]["sha256"]
            and outputs["long"]["sha256"] == outputs["teaser"]["sha256"])
    ok = bool(gate["ok"] and outputs["long"]["ok"]
              and outputs["teaser"]["ok"] and not same)
    reasons = list(gate.get("reasons") or [])
    for key in ("long", "teaser"):
        if not outputs[key]["ok"]:
            reasons.append(f"{key} ffprobe fail: "
                           + "; ".join(outputs[key]["probe"]
                                       .get("problems") or []))
    if same:
        reasons.append("long aur teaser ek hi file nikli — alag "
                       "MP4 shart fail")
    return {"status": "preview-ready" if ok
            else "preview-blocked-quality",
            "outputs": outputs, "quality": gate, "reasons": reasons,
            "background_source": bg_source,
            "audio_sha256": _sha256_file(audio_path),
            "audio_duration_sec": audio_dur,
            "duration_sec": outputs["teaser"]["duration_sec"]}
