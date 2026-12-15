#!/usr/bin/env python3
"""
Tirchi Tirchi reel V5 — Rishabh feedback sudhaar:
- Lyrics text BILKUL NAHI (asal lyrics pakke nahi the, Whisper wale gadbad/
  overlap ho rahe the — gadbad text kabhi nahi). Sirf gaana + visual.
  Title "तिरछी तिरछी" sirf ek baar shuruaat mein, brand neeche ek baar.
- Visual: asal Indian photo (Pexels free stock, 1600px vertical) — saree/kurta,
  asal mahaul, anime bilkul nahi. Sharp Full HD.
Output: output/system_v5/tirchi_tirchi_real_reel.mp4
"""
import os as _os_guard
from legacy_guard import require_legacy_optin as _require_legacy_optin
_require_legacy_optin(_os_guard.path.basename(__file__))
import math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

W, H, FPS = 1080, 1920, 24
TOTAL = 30.0
BASE = os.path.expanduser("~/workspace/management_app/output/system_v5")
ASSETS = os.path.join(BASE, "assets")
AUDIO = os.path.expanduser(
    "~/workspace/management_app/output/system_v3/assets/tirchi_tirchi.mp3")
SERIF_B = "/usr/share/fonts/truetype/noto/NotoSerifDevanagari-Bold.ttf"
LAT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

# 8 asal Indian photo (Pexels IDs), sab vertical 1600px
SHOT_IDS = [17657652, 35228242, 15698617, 11254167,
            5759522, 14311014, 32212931, 8565495]

def clamp(v, a=0.0, b=1.0): return max(a, min(b, v))
def ease(t): t = clamp(t); return t * t * (3 - 2 * t)

def load_shot(pid):
    im = Image.open(os.path.join(ASSETS, f"pexels_{pid}.jpg")).convert("RGB")
    # halka warm grade + tez kinare, asal photo jaisa hi rahe
    im = ImageEnhance.Color(im).enhance(1.06)
    im = ImageEnhance.Contrast(im).enhance(1.04)
    im = im.filter(ImageFilter.UnsharpMask(radius=2, percent=70, threshold=2))
    return im

SHOTS = [load_shot(i) for i in SHOT_IDS]
SHOT_DUR = TOTAL / len(SHOTS)

# neeche halki shade sirf brand padhne ke liye
_yy = np.linspace(0, 1, H)[:, None]
_alpha = np.clip((_yy - 0.82) / 0.18, 0, 1) ** 1.5 * 150
_top = np.clip((0.14 - _yy) / 0.14, 0, 1) * 110
SHADE = Image.fromarray(
    np.repeat(np.maximum(_alpha, _top).astype(np.uint8), W, axis=1), "L")
BLACK = Image.new("RGB", (W, H), (8, 5, 4))

def ken_burns(im, prog, idx):
    # 9:16 crop, dheema zoom 1.0->1.07 ya ulta, halka pan
    target_ratio = W / H
    cw = int(im.height * target_ratio)
    if cw > im.width:
        cw = im.width
    ch = int(cw / target_ratio)
    zoom = 1.0 + 0.07 * (prog if idx % 2 == 0 else 1 - prog)
    cw2, ch2 = int(cw / zoom), int(ch / zoom)
    cx = 0.5 + (prog - 0.5) * 0.05 * (1 if idx % 2 == 0 else -1)
    cy = 0.42 + (prog - 0.5) * 0.03
    x = int(clamp(cx, 0, 1) * (im.width - cw2))
    y = int(clamp(cy, 0, 1) * (im.height - ch2))
    return im.crop((x, y, x + cw2, y + ch2)).resize((W, H), Image.LANCZOS)

def frame(t):
    idx = min(len(SHOTS) - 1, int(t / SHOT_DUR))
    local = t - idx * SHOT_DUR
    prog = clamp(local / SHOT_DUR)
    fr = ken_burns(SHOTS[idx], prog, idx)
    if idx > 0 and local < 0.5:  # naram crossfade, koi light-leak gadbad nahi
        prev = ken_burns(SHOTS[idx - 1], 1.0, idx - 1)
        fr = Image.blend(prev, fr, ease(local / 0.5))
    fr = Image.composite(BLACK, fr, SHADE)
    d = ImageDraw.Draw(fr, "RGBA")
    # title sirf ek baar, pehle 3.4 sec
    if t < 3.4:
        a = ease(clamp(t / 0.5)) * (1 - ease(clamp((t - 2.9) / 0.5)))
        f = ImageFont.truetype(SERIF_B, 110)
        txt = "तिरछी तिरछी"
        tw = d.textlength(txt, font=f)
        d.text(((W - tw) / 2, 200), txt, font=f,
               fill=(255, 230, 170, int(255 * a)),
               stroke_width=3, stroke_fill=(25, 10, 0, int(255 * a)))
        f2 = ImageFont.truetype(LAT_B, 50)
        txt2 = "SnapBakchod"
        tw2 = d.textlength(txt2, font=f2)
        d.text(((W - tw2) / 2, 355), txt2, font=f2,
               fill=(255, 255, 255, int(235 * a)),
               stroke_width=2, stroke_fill=(0, 0, 0, int(235 * a)))
    # brand neeche, ek hi jagah, ek hi baar
    fb = ImageFont.truetype(LAT_B, 42)
    txt = "@snapbakchod"
    tw = d.textlength(txt, font=fb)
    d.text(((W - tw) / 2, H - 96), txt, font=fb,
           fill=(255, 255, 255, 220),
           stroke_width=2, stroke_fill=(0, 0, 0, 200))
    return fr

def main():
    out = os.path.join(BASE, "tirchi_tirchi_real_reel.mp4")
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-ss", "0", "-t", str(TOTAL), "-i", AUDIO,
           "-filter_complex",
           f"[1:a]aresample=44100,afade=t=out:st={TOTAL-1.2}:d=1.2,"
           "alimiter=limit=0.95[aout]",
           "-map", "0:v", "-map", "[aout]",
           "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p",
           "-vf", "scale=in_range=pc:out_range=tv,format=yuv420p",
           "-color_range", "tv", "-color_primaries", "bt709",
           "-color_trc", "bt709", "-colorspace", "bt709",
           "-r", str(FPS), "-crf", "17", "-preset", "medium",
           "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2",
           "-t", str(TOTAL), "-movflags", "+faststart", out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = int(TOTAL * FPS)
    for fi in range(n):
        proc.stdin.write(frame(fi / FPS).tobytes())
        if fi % 240 == 0:
            print(f"frame {fi}/{n}", flush=True)
    proc.stdin.close()
    if proc.wait() != 0:
        sys.exit("ffmpeg fail")
    print(f"OK {out} {os.path.getsize(out)/1048576:.2f} MB")

if __name__ == "__main__":
    main()
