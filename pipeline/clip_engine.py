"""Clip + editing-studio engine — har channel ka alag raasta (Tab follow-up).

SnapBakchod: Cloudflare FLUX scene art (gen_images) -> Ken Burns motion clip;
  asal moving clip Wan 2.2 Kaggle par sirf hero/batch prayog (neeche note).
RamTech: asal demo + motion-graphics explainer + asal B-roll (Pexels/Pixabay)
  + 1 demo = 5 angle + mini-mockup recording. Painting BAN rahega.
Editing: raw + edited input folder -> before/after studio template.
Studio: Whisper shabd-timing -> ASS word caption; FFmpeg loudnorm -14 LUFS.
Remotion note: free license sirf <=3 logo ki team tak (RamTech 2 bhai = theek),
par Node/Chromium render bhaari hai — pehle yahi ffmpeg template chalega,
Remotion sirf khaas motion-graphics ke liye local, GH Actions minute bachakar.
"""
import json, os, subprocess, urllib.parse, urllib.request
from channel_formats import check_format

def _run(cmd):
    subprocess.run(cmd, check=True, capture_output=True, text=True)

def ken_burns_clip(image, out_mp4, seconds=4, zoom_in=True):
    """Scene photo -> smooth zoom/pan HD clip 1080x1920 (SnapBakchod)."""
    check_format("snap", "ken_burns")
    frames = int(seconds * 30)
    z = f"min(zoom+{0.12/frames:.6f},1.12)" if zoom_in else f"max(1.12-{0.12/frames:.6f}*on,1.0)"
    vf = (f"scale=1620:2880:force_original_aspect_ratio=increase,crop=1620:2880,"
          f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
          f":d={frames}:s=1080x1920:fps=30,format=yuv420p")
    _run(["ffmpeg", "-y", "-loop", "1", "-i", image, "-vf", vf,
          "-t", str(seconds), "-c:v", "libx264", "-crf", "18",
          "-movflags", "+faststart", out_mp4])
    return out_mp4

RAMTECH_ANGLES = [
    ("customer_pov", "Customer ki nazar se: bina intezaar, ek tap mein kaam"),
    ("owner_pov", "Owner ki nazar se: panel par sab saaf, galti kam"),
    ("paisa_roi", "Paisa angle: parchi/waiter loss vs system ka kharcha — asal number hi, nakli nahi"),
    ("city_hook", "Sheher hook: Gonda/Lucknow/Ayodhya ke business ke liye"),
    ("myth_buster", "Myth-buster: website/system mehenga nahi, starter se shuru — rate Rishabh ke pakke hisaab se"),
]

def ramtech_five_angles(demo_name):
    """1 live demo = 5 alag reel ka plan (6-8 demo -> 30-40 reel)."""
    check_format("ramtech", "ui_demo")
    return [{"demo": demo_name, "angle": a, "hook": h,
             "format": "asal demo screen-record + motion-graphics card + Hinglish caption",
             "cta": "Comment DEMO"} for a, h in RAMTECH_ANGLES]

def broll_search(query, per_page=5, opener=None):
    """Asal business B-roll. Pexels nayi API key abhi paused hai (Nov 2026
    jaanch) — Pixabay pehla raasta, Pexels key ho toh woh bhi. Credit/link
    caption mein rakho; logo/chehra endorsement jaisa mat dikhao.
    Ek source fail (key nahi / rate-limit 429 / network / khaali jawab)
    ho toh dusra chalta hai; dono fail toh error dict — caller
    broll_mockup.resolve_broll se fallback card/mockup lega, reel
    rukegi nahi. Key error mein kabhi nahi aati (Pixabay key URL mein
    hoti hai, isliye exception seedha kabhi nahi chipkate)."""
    out, wajah = [], []
    fetch = opener or (lambda req: json.loads(
        urllib.request.urlopen(req, timeout=60).read()))
    pix = os.environ.get("PIXABAY_API_KEY")
    if pix:
        q = urllib.parse.urlencode({"key": pix, "q": query, "video_type": "film",
                                    "per_page": per_page, "safesearch": "true"})
        try:
            d = fetch(f"https://pixabay.com/api/videos/?{q}")
            from broll_mockup import pick_pixabay_variant
            hits = [v for v in (pick_pixabay_variant(h)
                                for h in d.get("hits", [])) if v]
            out += hits
            if not hits:
                wajah.append("pixabay: is query par clip nahi mila")
        except Exception as e:
            code = getattr(e, "code", None)
            wajah.append(f"pixabay: {'HTTP ' + str(code) if code else 'network fail'}"
                         + (" (rate-limit — kal dobara)" if code == 429 else ""))
    else:
        wajah.append("pixabay: PIXABAY_API_KEY env mein nahi")
    pex = os.environ.get("PEXELS_API_KEY")
    if pex:
        q = urllib.parse.urlencode({"query": query, "per_page": per_page})
        req = urllib.request.Request(f"https://api.pexels.com/videos/search?{q}",
                                     headers={"Authorization": pex})
        try:
            d = fetch(req)
            from broll_mockup import pick_pexels_variant
            hits = [v for v in (pick_pexels_variant(v)
                                for v in d.get("videos", [])) if v]
            out += hits
            if not hits:
                wajah.append("pexels: is query par clip nahi mila")
        except Exception as e:
            code = getattr(e, "code", None)
            wajah.append(f"pexels: {'HTTP ' + str(code) if code else 'network fail'}")
    else:
        wajah.append("pexels: PEXELS_API_KEY env mein nahi")
    if not out:
        out = [{"error": "; ".join(wajah) + " — scraping nahi hogi, "
                                            "fallback card/mockup lagega"}]
    return out

def editing_intake(folder):
    """Editing input: raw + edited jodi dhoondho (Drive folder ka local roop)."""
    check_format("editing", "before_after")
    files = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
    raw = [f for f in files if f.lower().startswith("raw")]
    edited = [f for f in files if f.lower().startswith(("edited", "final"))]
    return {"folder": folder, "raw": raw, "edited": edited,
            "ready": bool(raw and edited),
            "note": "jodi mile tabhi before/after reel; personal photo par Rishabh ki haan pakki"}

def _ass_time(sec):
    h, m = int(sec // 3600), int(sec % 3600 // 60)
    return f"{h}:{m:02d}:{sec % 60:05.2f}"

def word_captions_ass(words, out_ass):
    """Whisper shabd-timing [{word,start,end}] -> ek-line word-by-word ASS.
    Ek samay par ek shabd highlight — lyrics do baar/overlap kabhi nahi."""
    lines = ["[Script Info]", "ScriptType: v4.00+", "PlayResX: 1080", "PlayResY: 1920", "",
             "[V4+ Styles]",
             "Format: Name, Fontname, Fontsize, PrimaryColour, Alignment, MarginV",
             # Noto Sans Devanagari: Hindi shabd bhi saaf dikhenge (Arial
             # runner par hota hi nahi tha, fallback gadbad hota tha)
             "Style: Word,Noto Sans Devanagari,84,&H00FFFFFF,2,420", "", "[Events]",
             "Format: Layer, Start, End, Style, Text"]
    prev_end = 0.0
    for w in sorted(words, key=lambda x: float(x["start"])):
        text = (str(w["word"]).strip().replace("{", "").replace("}", "")
                .replace("\n", " ").replace("\r", " "))
        start, end = float(w["start"]), float(w["end"])
        if start < prev_end:            # overlap kata — ek samay ek shabd
            start = prev_end
        if end <= start:
            end = start + 0.08
        if text:
            lines.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Word,{text}")
            prev_end = end
    with open(out_ass, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return out_ass

def loudnorm_filter():
    """Studio volume: -14 LUFS (YouTube/IG ke aas-paas), awaaz dabegi nahi."""
    return "loudnorm=I=-14:TP=-1.5:LRA=11"

WAN_NOTE = ("Wan 2.2 TI2V-5B Apache-2.0 hai, par official 720p ke liye 24GB VRAM "
            "chahiye; Kaggle T4 16GB hai aur 2xT4 ki VRAM judti nahi. Quantized/"
            "offload se chal sakta hai par dheema hoga (RTX 4090 par bhi ~9 min/clip) "
            "— roz ka engine nahi, hafte ka 1-2 hero clip batch prayog. "
            "Roz ka raasta FLUX scene + Ken Burns hi hai.")

# ---------------- asal FFmpeg template wiring (14 Dec, backend d) ----------------
# Upar wale ken_burns/ASS/loudnorm-string akele kahin jude nahi the.
# Neeche: probe, before/after (photo+video dono), clip jodna, loudnorm
# asal mein lagana, hook card, aur ek registry jisse generation_jobs
# kind="template" chalata hai. Remotion alag hai (remotion_render.py) —
# bhaari hai, sirf khaas motion-graphics; roz ka template yahi FFmpeg hai.

import shutil, tempfile

_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    # Windows (Rishabh ka laptop) — Devanagari wale pehle
    r"C:\Windows\Fonts\Nirmala.ttc",
    
    
    
    r"C:\Windows\Fonts\arialbd.ttf",
)
_IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp", ".bmp")


def _font():
    for f in _FONT_CANDIDATES:
        if os.path.isfile(f):
            return f
    return None


def _ff_path(p):
    """drawtext ke andar path — Windows C:\\ ko C\\:/ banana padta hai."""
    return str(p).replace("\\", "/").replace(":", "\\:")


def probe(path):
    """ffprobe se {duration, width, height, has_audio, has_video}.
    ffprobe na ho/file galat ho toh khaali hisaab, exception nahi."""
    out = {"duration": 0.0, "width": 0, "height": 0,
           "has_audio": False, "has_video": False}
    if not path or not os.path.isfile(path) or not shutil.which("ffprobe"):
        return out
    try:
        raw = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_format", "-show_streams",
             "-of", "json", path], text=True, timeout=60)
        d = json.loads(raw)
    except Exception:
        return out
    out["duration"] = float((d.get("format") or {}).get("duration") or 0)
    for s in d.get("streams") or []:
        if s.get("codec_type") == "video" and not out["has_video"]:
            out.update(has_video=True, width=int(s.get("width") or 0),
                       height=int(s.get("height") or 0))
        if s.get("codec_type") == "audio":
            out["has_audio"] = True
    return out


def _vertical(label=None):
    """1080x1920 bhara hua frame + chaaho toh upar label strip."""
    vf = ("scale=1080:1920:force_original_aspect_ratio=increase,"
          "crop=1080:1920,setsar=1,fps=30")
    font = _font()
    if label and font:
        vf += (f",drawtext=fontfile='{_ff_path(font)}':text='{label}'"
               ":fontsize=72:fontcolor=white:borderw=3:bordercolor=black"
               ":x=(w-text_w)/2:y=300")
    return vf + ",format=yuv420p"


def _segment(src, out_mp4, seconds, label=None):
    """Photo ya video -> pakki lambai ka vertical hissa (bina awaaz)."""
    if not os.path.isfile(src):
        raise FileNotFoundError(f"file nahi mili: {src}")
    cmd = ["ffmpeg", "-y", "-v", "error"]
    if os.path.splitext(src)[1].lower() in _IMAGE_EXT:
        cmd += ["-loop", "1", "-t", str(seconds), "-i", src]
    else:
        cmd += ["-stream_loop", "-1", "-t", str(seconds), "-i", src]
    cmd += ["-vf", _vertical(label), "-an", "-c:v", "libx264",
            "-crf", "18", "-preset", "medium", out_mp4]
    _run(cmd)
    return out_mp4


def concat_clips(clips, out_mp4, audio_path=None):
    """Hisse jodo (sab pehle vertical normalize) + chaaho toh awaaz
    loudnorm ke saath. Ek clip ho toh bhi normalize hokar niklega."""
    clips = [c for c in clips or [] if c and os.path.isfile(c)]
    if not clips:
        raise ValueError("jodne ke liye ek bhi clip file nahi mili")
    with tempfile.TemporaryDirectory(prefix="concat-") as td:
        parts = []
        for i, c in enumerate(clips):
            dur = probe(c)["duration"] or 3.0
            parts.append(_segment(c, os.path.join(td, f"p{i}.mp4"), dur))
        lst = os.path.join(td, "list.txt")
        with open(lst, "w", encoding="utf-8") as f:
            for p in parts:
                f.write(f"file '{p}'\n")
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
               "-i", lst]
        if audio_path and os.path.isfile(audio_path):
            cmd += ["-i", audio_path, "-map", "0:v", "-map", "1:a",
                    "-af", loudnorm_filter(), "-c:a", "aac", "-b:a", "160k",
                    "-ar", "48000", "-shortest"]
        else:
            cmd += ["-an"]
        cmd += ["-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", out_mp4]
        _run(cmd)
    return out_mp4


def before_after_reel(raw, edited, out_mp4, raw_seconds=2.5,
                      edited_seconds=3.5, audio_path=None):
    """Editing template asal: BEFORE hissa -> AFTER hissa, label ke saath.
    Photo/video dono chalte hain. Personal photo par Rishabh ki haan
    caller ki zimmedari (editing_intake wahi yaad dilata hai)."""
    check_format("editing", "before_after")
    with tempfile.TemporaryDirectory(prefix="ba-") as td:
        a = _segment(raw, os.path.join(td, "before.mp4"), raw_seconds,
                     label="BEFORE")
        b = _segment(edited, os.path.join(td, "after.mp4"), edited_seconds,
                     label="AFTER")
        return concat_clips([a, b], out_mp4, audio_path=audio_path)


def apply_loudnorm(video, out_mp4):
    """-14 LUFS asal mein lagao (pehle sirf string thi). Awaaz na ho
    toh saaf error — chupchaap copy ko loudnorm nahi kahenge."""
    if not probe(video)["has_audio"]:
        raise ValueError("video mein awaaz hi nahi — loudnorm nahi lagega")
    _run(["ffmpeg", "-y", "-v", "error", "-i", video, "-c:v", "copy",
          "-af", loudnorm_filter(), "-c:a", "aac", "-b:a", "160k",
          "-ar", "48000", "-movflags", "+faststart", out_mp4])
    return out_mp4


def hook_card(title, out_mp4, subtitle="", seconds=3, channel="snap"):
    """FFmpeg hook card (Remotion ke bina roz wala) — pehle 3 second.
    Text textfile se jata hai taaki Hindi/quote escape ka jhanjhat na ho."""
    if not str(title or "").strip():
        raise ValueError("hook title khaali hai")
    font = _font()
    if not font:
        raise RuntimeError("font nahi mila (Noto Devanagari/DejaVu) — "
                           "hook card nahi banega")
    with tempfile.TemporaryDirectory(prefix="hook-") as td:
        tf = os.path.join(td, "title.txt")
        with open(tf, "w", encoding="utf-8") as f:
            f.write(str(title).strip())
        vf = (f"drawtext=fontfile='{_ff_path(font)}':textfile='{_ff_path(tf)}':fontsize=84"
              ":fontcolor=white:x=(w-text_w)/2:y=(h-text_h)/2-120"
              ":line_spacing=16")
        if subtitle:
            sf = os.path.join(td, "sub.txt")
            with open(sf, "w", encoding="utf-8") as f:
                f.write(str(subtitle).strip())
            vf += (f",drawtext=fontfile='{_ff_path(font)}':textfile='{_ff_path(sf)}'"
                   ":fontsize=48:fontcolor=0xc9d4ff"
                   ":x=(w-text_w)/2:y=(h/2)+160")
        _run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
              "-i", f"color=c=0x0b1020:s=1080x1920:r=30:d={seconds}",
              "-vf", vf + ",format=yuv420p", "-an", "-c:v", "libx264",
              "-crf", "18", "-movflags", "+faststart", out_mp4])
    return out_mp4


def template_status(env=None):
    """Kaunsa template asal mein chal sakta hai — hisaab, daava nahi."""
    env = env if env is not None else os.environ
    st = {"ffmpeg": bool(shutil.which("ffmpeg")),
          "ffprobe": bool(shutil.which("ffprobe")),
          "font": _font(),
          "templates": sorted(TEMPLATES)}
    try:
        import whisper_captions
        st["whisper"] = whisper_captions.status(env)
    except Exception as e:
        st["whisper"] = {"error": str(e)[:160]}
    try:
        import remotion_render
        st["remotion"] = remotion_render.status(env)
    except Exception as e:
        st["remotion"] = {"error": str(e)[:160]}
    return st


def _tpl_ken_burns(kw, out):
    return ken_burns_clip(kw["image"], out,
                          seconds=float(kw.get("seconds") or 4))


def _tpl_before_after(kw, out):
    return before_after_reel(kw["raw"], kw["edited"], out,
                             audio_path=kw.get("audio_path"))


def _tpl_hook_card(kw, out):
    return hook_card(kw["title"], out, subtitle=kw.get("subtitle") or "",
                     seconds=float(kw.get("seconds") or 3))


def _tpl_concat(kw, out):
    return concat_clips(kw["clips"], out, audio_path=kw.get("audio_path"))


def _tpl_caption(kw, out):
    import whisper_captions
    r = whisper_captions.caption_video(
        kw["video"], out, audio_path=kw.get("audio_path"),
        words=kw.get("words"))
    if r.get("error"):
        raise RuntimeError(r["error"])
    return out


def _tpl_loudnorm(kw, out):
    return apply_loudnorm(kw["video"], out)


def _tpl_ramtech_demo(kw, out):
    from channel_formats import ramtech_demo_reel
    return ramtech_demo_reel(kw["screenshots"], out)


def _tpl_remotion(kw, out):
    import remotion_render
    r = remotion_render.render(kw.get("composition") or "HookCard",
                               kw.get("props") or {}, out)
    if r.get("error") or r.get("dry_run"):
        raise RuntimeError(r.get("error") or r.get("note") or
                           "Remotion dry-run mein hai")
    return out


TEMPLATES = {
    "ken_burns": _tpl_ken_burns,
    "before_after": _tpl_before_after,
    "hook_card": _tpl_hook_card,
    "concat": _tpl_concat,
    "word_caption": _tpl_caption,
    "loudnorm": _tpl_loudnorm,
    "ramtech_demo": _tpl_ramtech_demo,
    "remotion": _tpl_remotion,
}


def render_template(name, out_mp4, **kw):
    """Ek naam se template chalao. Galat naam/param par saaf error,
    aadhi file par 'done' kabhi nahi (caller size jaanche)."""
    fn = TEMPLATES.get(str(name or "").strip().lower())
    if fn is None:
        raise ValueError(f"template {name!r} nahi hai — "
                         f"{sorted(TEMPLATES)} mein se chuno")
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg is machine par nahi hai")
    os.makedirs(os.path.dirname(os.path.abspath(out_mp4)), exist_ok=True)
    fn(kw, out_mp4)
    if not os.path.isfile(out_mp4) or os.path.getsize(out_mp4) == 0:
        raise RuntimeError(f"template {name} se file bani hi nahi")
    return {"file": out_mp4, "template": name,
            "bytes": os.path.getsize(out_mp4), "probe": probe(out_mp4)}
