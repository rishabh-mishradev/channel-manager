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
    """Scene painting -> smooth zoom/pan HD clip 1080x1920 (SnapBakchod)."""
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

def broll_search(query, per_page=5):
    """Asal business B-roll. Pexels nayi API key abhi paused hai (Nov 2026
    jaanch) — Pixabay pehla raasta, Pexels key ho toh woh bhi. Credit/link
    caption mein rakho; logo/chehra endorsement jaisa mat dikhao."""
    out = []
    pix = os.environ.get("PIXABAY_API_KEY")
    if pix:
        q = urllib.parse.urlencode({"key": pix, "q": query, "video_type": "film",
                                    "per_page": per_page, "safesearch": "true"})
        with urllib.request.urlopen(f"https://pixabay.com/api/videos/?{q}", timeout=60) as r:
            d = json.loads(r.read())
        from broll_mockup import pick_pixabay_variant
        out += [v for v in (pick_pixabay_variant(h) for h in d.get("hits", [])) if v]
    pex = os.environ.get("PEXELS_API_KEY")
    if pex:
        q = urllib.parse.urlencode({"query": query, "per_page": per_page})
        req = urllib.request.Request(f"https://api.pexels.com/videos/search?{q}",
                                     headers={"Authorization": pex})
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.loads(r.read())
        from broll_mockup import pick_pexels_variant
        out += [v for v in (pick_pexels_variant(v) for v in d.get("videos", [])) if v]
    if not out:
        out = [{"error": "PIXABAY_API_KEY/PEXELS_API_KEY env mein nahi — B-roll key baaki, scraping nahi hogi"}]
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
             "Style: Word,Arial,72,&H00FFFFFF,2,320", "", "[Events]",
             "Format: Layer, Start, End, Style, Text"]
    for w in words:
        text = str(w["word"]).strip().replace("{", "").replace("}", "")
        if text:
            lines.append(f"Dialogue: 0,{_ass_time(w['start'])},{_ass_time(w['end'])},Word,{text}")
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
