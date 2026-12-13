#!/usr/bin/env python3
"""Local reel pipeline — bina kisi AI limit ke reel banao.
Shayari/text reel: gradient background, line-by-line text animation,
1080x1920 Full HD, H.264. Music file do toh lagega, nahi toh silent
(post karte samay Instagram/YouTube library music lagana surakshit hai).

Use:
  python3 make_reel.py --text "line1\\nline2" --hook "Hook line" --out reel.mp4
  python3 make_reel.py --batch batch.json --outdir output/batch1
"""
import argparse, json, os, subprocess, sys, textwrap
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, DUR = 1080, 1920, 30, 12
FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
]
PALETTES = [((16,24,64),(88,28,135)), ((8,47,73),(14,116,144)), ((69,10,10),(154,52,18)),
            ((5,46,22),(22,101,52)), ((49,10,101),(157,23,77)), ((12,20,36),(30,58,95)),
            ((60,30,5),(146,64,14))]

def font(size):
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()

def gradient(c1, c2):
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(c1[i] + (c2[i]-c1[i])*t) for i in range(3)))
    return img

def wrap(draw, text, fnt, max_w):
    lines = []
    for para in text.split("\n"):
        words, cur = para.split(), ""
        for w in words:
            trial = (cur + " " + w).strip()
            if draw.textlength(trial, font=fnt) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur); cur = w
        if cur: lines.append(cur)
    return lines

def frame(base, hook, lines, shown, brand="@snapbakchod"):
    img = base.copy(); d = ImageDraw.Draw(img)
    hf, bf, sf = font(64), font(72), font(44)
    y = 300
    for ln in wrap(d, hook, hf, W-160):
        d.text(((W-d.textlength(ln, font=hf))/2, y), ln, font=hf, fill=(255, 209, 102))
        y += 84
    y += 140
    for ln in lines[:shown]:
        for sub in wrap(d, ln, bf, W-160):
            d.text(((W-d.textlength(sub, font=bf))/2, y), sub, font=bf, fill=(255,255,255))
            y += 96
        y += 30
    d.text(((W-d.textlength(brand, font=sf))/2, H-220), brand, font=sf, fill=(220,220,230))
    return img

def make_reel(hook, text, out, music=None, palette=0, brand="@snapbakchod"):
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    base = gradient(*PALETTES[palette % len(PALETTES)])
    tmpdir = out + ".frames"; os.makedirs(tmpdir, exist_ok=True)
    # Sirf keyframe banao (har shown-state ek), ffmpeg duration se jodega — tez hai
    states = list(range(len(lines) + 1))
    seg = DUR / len(states)
    with open(f"{tmpdir}/list.txt", "w") as lf:
        for s in states:
            p = os.path.abspath(f"{tmpdir}/k{s}.png")
            frame(base, hook, lines, s, brand).save(p)
            lf.write(f"file '{p}'\nduration {seg:.3f}\n")
        lf.write(f"file '{os.path.abspath(tmpdir)}/k{states[-1]}.png'\n")
    cmd = ["ffmpeg","-y","-f","concat","-safe","0","-i",f"{tmpdir}/list.txt"]
    if music and os.path.exists(music):
        cmd += ["-i", music, "-shortest"]
    cmd += ["-c:v","libx264","-profile:v","high","-pix_fmt","yuv420p","-r",str(FPS),
            "-t",str(DUR),"-movflags","+faststart", out]
    r = subprocess.run(cmd, capture_output=True, text=True)
    for f in os.listdir(tmpdir): os.remove(os.path.join(tmpdir, f))
    os.rmdir(tmpdir)
    if r.returncode != 0:
        print(r.stderr[-2000:]); sys.exit(1)
    print("OK", out, f"{os.path.getsize(out)//1024} KB")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--text"); ap.add_argument("--hook", default="")
    ap.add_argument("--out", default="reel.mp4"); ap.add_argument("--music")
    ap.add_argument("--batch"); ap.add_argument("--outdir", default="output/batch1")
    a = ap.parse_args()
    if a.batch:
        data = json.load(open(a.batch))
        os.makedirs(a.outdir, exist_ok=True)
        for i, r in enumerate(data["reels"], 1):
            make_reel(r.get("hook",""), r["shayari_hing"],
                      os.path.join(a.outdir, f"reel{i:02d}.mp4"), palette=i-1)
    else:
        make_reel(a.hook, a.text or "", a.out, a.music)
