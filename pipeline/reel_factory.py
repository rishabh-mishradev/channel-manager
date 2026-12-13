#!/usr/bin/env python3
"""Reel Factory — Channel Manager khud reel banata hai (Muse haath se nahi).
Queue: Snap song+shayari+bakchodi, FrameWala editing, RamTech reel.
Song: ACE-Step 1.5 Turbo recipe (docs/ACE-STEP-PLAN.md) HF Space route;
HF_TOKEN + ACE_ENABLED=true ho tabhi asal call, warna dry-run job file.
Post kabhi nahi — posting.py ke do taale alag hain; ye sirf render karta hai.
"""
import json, os, subprocess, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SHAYARI = ["Mohabbat ka khy kasur tha jalim", "Galtiya toh humse hui thi",
           "Tune hi bana diya ishq ko qaatil",
           "Warna saanson mein bas tu hi thi bas tu hi thi"]
LYRICS = ["Abhi shok ke liye likhta hu", "Kabhi jarurat ban jayegi",
          "Aaj lafzon mein bayaan karta hoon,",
          "Kal yehi mohabbat ban jayegi"]
QUEUE = [
    {"id": "snap-song", "channel": "snap", "kind": "song", "lines": LYRICS,
     "topic": "apne likhe gaane ki pehli jhalak"},
    {"id": "snap-shayari", "channel": "snap", "kind": "shayari", "lines": SHAYARI,
     "topic": "mohabbat shayari"},
    {"id": "snap-bakchodi", "channel": "snap", "kind": "bakchodi", "lines": None,
     "topic": "student life bakchodi, exam ke pehle raat"},
    {"id": "framewala-editing", "channel": "editing", "kind": "editing", "lines": None,
     "topic": "before after editing, ek click mein farak"},
    {"id": "ramtech-reel", "channel": "ramtech", "kind": "ramtech", "lines": None,
     "topic": "chhote business ke liye website, 72 ghante mein live"},
]
COLORS = {"snap": (58, 16, 48), "editing": (64, 36, 8), "ramtech": (8, 28, 58)}
ACE_STYLE = ("Emotional Indian Punjabi-Hindi romantic sad acoustic ballad, "
             "soulful male vocal, soft acoustic guitar, warm piano, subtle "
             "tabla, mellow strings, intimate studio mix")

def ace_payload(lyrics_lines):
    return {"model": "acestep-v15-turbo", "thinking": True,
            "vocal_language": "hi", "bpm": 84, "steps": 8,
            "style": ACE_STYLE,
            "lyrics": "[Verse]\n" + "\n".join(lyrics_lines) + "\n[Chorus]\n"
                      + "\n".join(lyrics_lines)}

def ace_submit(payload, out_dir):
    """HF Space route. Token/enable bina dry-run job file, network nahi."""
    job = {"route": "hf-space ACE-Music/Ace-Step-v1.5", "payload": payload,
           "status": "dry-run"}
    token = os.environ.get("HF_TOKEN")
    if token and os.environ.get("ACE_ENABLED") == "true":
        req = urllib.request.Request(
            "https://ace-music-ace-step-v1-5.hf.space/gradio_api/queue/join",
            data=json.dumps({"data": [json.dumps(payload)]}).encode(),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(req, timeout=120) as r:
            job.update(status="submitted", event=json.loads(r.read()))
    path = os.path.join(out_dir, "ace-song-job.json")
    json.dump(job, open(path, "w"), ensure_ascii=False, indent=2)
    return job

def script_lines(job):
    if job["lines"]:
        return job["lines"], "rishabh-ke-shabd"
    try:
        from dynamic_prompt_engine import generate
        g = generate(job["channel"], job["topic"])
        text = g.get("script") or ""
        lines = [l.strip(" -*#") for l in text.splitlines() if l.strip()][:6]
        if len(lines) >= 3:
            return lines, g.get("source", "dynamic-engine")
    except Exception:
        pass
    fall = {
        "bakchodi": ["Exam kal hai, syllabus aaj khula hai",
                     "Notes dost ke, neend meri gayab hai",
                     "Padhai kam, confidence full hai",
                     "Result jo bhi ho, bakchodi pakki hai"],
        "editing": ["Ye thi raw photo", "Ye hai edited wali",
                    "Farak sirf ek click ka hai",
                    "Apni photo bhejo, reel banao"],
        "ramtech": ["Dukaan hai, website nahi?",
                    "Customer Google par dhoondhta hai",
                    "72 ghante mein site live",
                    "RamTech Labs — pehla kadam aaj"],
    }
    return fall[job["kind"]], "local-fallback"

def render(job, lines, out_dir, seconds_per_line=3.0):
    from PIL import Image, ImageDraw, ImageFont
    W, H = 1080, 1920
    bg = COLORS[job["channel"]]
    font_p = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    frames = []
    for i, line in enumerate(lines):
        img = Image.new("RGB", (W, H), bg)
        d = ImageDraw.Draw(img)
        for y in range(H):  # halka gradient
            d.line([(0, y), (W, y)], fill=tuple(min(255, c + y // 14) for c in bg))
        words, shown = line.split(), ""
        # ek line, shabd-dar-shabd aakhri frame par poori line
        font = ImageFont.truetype(font_p, 64)
        wrapped, cur = [], ""
        for w in words:
            if d.textlength(cur + " " + w, font=font) > W - 160:
                wrapped.append(cur); cur = w
            else:
                cur = (cur + " " + w).strip()
        wrapped.append(cur)
        y = H // 2 - 60 * len(wrapped)
        for wl in wrapped:
            x = (W - d.textlength(wl, font=font)) / 2
            d.text((x, y), wl, font=font, fill=(255, 240, 220)); y += 110
        d.text((60, 80), job["channel"].upper(),
               font=ImageFont.truetype(font_p, 40), fill=(255, 200, 120))
        p = os.path.join(out_dir, f"{job['id']}-{i}.png")
        img.save(p); frames.append(p)
    total = seconds_per_line * len(lines)
    mp4 = os.path.join(out_dir, job["id"] + ".mp4")
    inputs, filt = [], []
    for i, f in enumerate(frames):
        inputs += ["-loop", "1", "-t", str(seconds_per_line), "-i", f]
        filt.append(f"[{i}:v]fps=30,format=yuv420p[v{i}]")
    filt.append("".join(f"[v{i}]" for i in range(len(frames)))
                + f"concat=n={len(frames)}:v=1:a=0[out]")
    # halki music bed (system-generated sine pad) — asal gaana ACE se aayega
    subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs,
                    "-f", "lavfi", "-t", str(total),
                    "-i", "sine=frequency=220:sample_rate=44100",
                    "-filter_complex", ";".join(filt), "-map", "[out]",
                    "-map", f"{len(frames)}:a", "-c:v", "libx264", "-crf", "20",
                    "-c:a", "aac", "-af", "volume=0.08", "-shortest",
                    "-movflags", "+faststart", mp4], check=True)
    return mp4

def run(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    manifest = {"posting": "BAND — 16 Dec taala, final OK ke baad hi",
                "reels": []}
    for job in QUEUE:
        lines, src = script_lines(job)
        mp4 = render(job, lines, out_dir)
        entry = {"id": job["id"], "channel": job["channel"], "kind": job["kind"],
                 "lines": lines, "script_source": src, "file": mp4,
                 "status": "preview-ready"}
        if job["kind"] == "song":
            entry["ace"] = ace_submit(ace_payload(lines), out_dir)["status"]
            entry["note"] = ("preview music-bed par hai; asal gaya gaana "
                             "ACE-Step job se aayega (HF token quota)")
        manifest["reels"].append(entry)
        print(job["id"], entry["status"], src)
    json.dump(manifest, open(os.path.join(out_dir, "manifest.json"), "w"),
              ensure_ascii=False, indent=2)
    return manifest

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "output", "reel_queue_14dec")
    run(os.path.abspath(out))
