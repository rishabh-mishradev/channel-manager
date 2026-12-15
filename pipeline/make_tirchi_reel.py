#!/usr/bin/env python3
"""
Tirchi Tirchi gaana-reel — aansh.ai wale anime style mein, Rishabh ke apne gaane par.
Gaana: @snapbakchod YouTube se asal audio (assets/tirchi_tirchi.mp3, 101s),
pehle 30 second (hook). Lyrics Whisper se sune hue, samay ke saath —
Rishabh asal lyrics se sudhaar sakta hai.
Visual: 8 AI anime shot (Pollinations, ek hi character jodi — ladka kaala suit,
ladki safed dress), har shot Ken Burns movement, beat par cut, cut par light leak,
lyrics shabd-dar-shabd sunehre highlight ke saath.
Output: output/system_v3/tirchi_tirchi_anime_reel.mp4 (1080x1920 Full HD)
"""
import os as _os_guard
from legacy_guard import require_legacy_optin as _require_legacy_optin
_require_legacy_optin(_os_guard.path.basename(__file__))
import math, os, random, subprocess, sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 24
TOTAL = 30.0
BASE = os.path.expanduser("~/workspace/management_app/output/system_v3")
ASSETS = os.path.join(BASE, "assets")
DEV_B = "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf"
DEV_XB = "/usr/share/fonts/truetype/noto/NotoSansDevanagari-ExtraBold.ttf"
SERIF_B = "/usr/share/fonts/truetype/noto/NotoSerifDevanagari-Bold.ttf"
LAT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

# (start, end, line) — Whisper timing, shabd samay ke hisaab se ujagar
LINES = [
    (0.4, 7.2, "हम तो पुराने हैं, दिल के दीवाने हैं, अब भी… अब भी"),
    (9.2, 16.9, "मैं दिल में जब भी मिले, नज़रें तो अब भी मिले, तिरछी… तिरछी"),
    (19.3, 24.0, "बातों में कुछ भी नहीं, फिर भी बहुत कुछ कहे"),
    (24.0, 29.2, "चुपके से दिल ये मेरा, तुझको ही देखता रहे"),
]

def clamp(v, a=0.0, b=1.0): return max(a, min(b, v))
def ease(t): t = clamp(t); return t * t * (3 - 2 * t)
def font(p, s): return ImageFont.truetype(p, s)

def load_shot(n):
    im = Image.open(os.path.join(ASSETS, f"shot{n}.jpg")).convert("RGB")
    # neeche ka watermark hissa kaato, phir 1080x1920 se bada rakho zoom ke liye
    im = im.crop((0, 0, im.width, int(im.height * 0.93)))
    scale = max(1188 / im.width, 2112 / im.height)
    return im.resize((int(im.width * scale), int(im.height * scale)), Image.LANCZOS)

SHOTS = [load_shot(i) for i in range(1, 9)]
SHOT_DUR = TOTAL / 8

# neeche shade mask (lyrics padhne ke liye)
import numpy as np
_yy = np.linspace(0, 1, H)[:, None]
_alpha = np.clip((_yy - 0.58) / 0.42, 0, 1) ** 1.6 * 190
_top = np.clip((0.16 - _yy) / 0.16, 0, 1) * 120
SHADE = Image.fromarray(np.repeat(np.maximum(_alpha, _top).astype(np.uint8), W, axis=1), "L")
BLACK = Image.new("RGB", (W, H), (5, 4, 12))

# light leak overlay (cut par garam roshni)
_leak = Image.new("RGB", (W, H), (0, 0, 0))
_ld = ImageDraw.Draw(_leak)
_ld.ellipse([-W*0.4, -H*0.25, W*0.75, H*0.45], fill=(255, 140, 40))
_ld.ellipse([W*0.45, H*0.55, W*1.4, H*1.2], fill=(200, 60, 90))
LEAK = _leak.filter(ImageFilter.GaussianBlur(180))

rng = random.Random(5)
PARTS = [(rng.random(), rng.random(), rng.uniform(2, 5), rng.uniform(0.01, 0.035),
          rng.uniform(0, 6.28)) for _ in range(70)]

def ken_burns(im, prog, idx):
    zoom = 1.0 + 0.09 * prog
    cw, ch = int(W / zoom * 1.1), int(H / zoom * 1.1)
    cw, ch = min(cw, im.width), min(ch, im.height)
    # pan disha shot ke hisaab se badle
    dirs = [(0.3, 0.4), (0.6, 0.3), (0.5, 0.55), (0.35, 0.45),
            (0.6, 0.4), (0.45, 0.35), (0.55, 0.5), (0.5, 0.42)]
    cx, cy = dirs[idx % 8]
    x = int(clamp(cx + (prog - 0.5) * 0.06, 0, 1) * (im.width - cw))
    y = int(clamp(cy + (prog - 0.5) * 0.04, 0, 1) * (im.height - ch))
    return im.crop((x, y, x + cw, y + ch)).resize((W, H), Image.LANCZOS)

def draw_center(d, text, f, y, fill, stroke=0, sfill=(0, 0, 0)):
    for ln in text.split("\n"):
        tw = d.textlength(ln, font=f)
        d.text(((W - tw) / 2, y), ln, font=f, fill=fill,
               stroke_width=stroke, stroke_fill=sfill)
        y += f.size * 1.3
    return y

def frame(t):
    idx = min(7, int(t / SHOT_DUR))
    local = t - idx * SHOT_DUR
    prog = clamp(local / SHOT_DUR)
    fr = ken_burns(SHOTS[idx], prog, idx)
    # cut par crossfade + light leak (beat cut)
    if idx > 0 and local < 0.45:
        prev = ken_burns(SHOTS[idx - 1], 1.0, idx - 1)
        fr = Image.blend(prev, fr, ease(local / 0.45))
        leak_a = (1 - local / 0.45) * 0.38
        fr = Image.blend(fr, Image.blend(fr, LEAK, 0.55), leak_a)
    fr = Image.composite(BLACK, fr, SHADE)
    d = ImageDraw.Draw(fr, "RGBA")
    # udte roshni kann
    for px, py, r, sp, ph in PARTS:
        yy = (py - t * sp) % 1.0
        a = int(110 * (0.4 + 0.6 * abs(math.sin(t * 0.8 + ph))))
        d.ellipse([px*W-r, yy*H-r, px*W+r, yy*H+r], fill=(255, 214, 150, a))
    # unwaan pehle 3.2 sec
    if t < 3.4:
        a = ease(clamp(t / 0.5)) * (1 - ease(clamp((t - 2.9) / 0.5)))
        draw_center(d, "तिरछी तिरछी", font(SERIF_B, 104), 210,
                    (255, 226, 160, int(255 * a)), stroke=3, sfill=(20, 8, 0, int(255 * a)))
        draw_center(d, "SnapBakchod", font(LAT_B, 52), 360,
                    (255, 255, 255, int(230 * a)), stroke=2, sfill=(0, 0, 0, int(230 * a)))
    # lyrics shabd-dar-shabd
    for (s0, s1, line) in LINES:
        if s0 - 0.2 <= t <= s1 + 0.9:
            fade = ease(clamp((t - (s0 - 0.2)) / 0.5)) * (1 - ease(clamp((t - s1 - 0.3) / 0.6)))
            words = line.split()
            weights = [max(2, len(w.strip(",।…"))) for w in words]
            elapsed = clamp((t - s0) / (s1 - s0)) * sum(weights)
            f = font(DEV_XB, 66)
            lines, cur = [], []
            for wi, wd in enumerate(words):
                trial = " ".join(w for _, w in cur + [(wi, wd)])
                if d.textlength(trial, font=f) > 920 and cur:
                    lines.append(cur); cur = []
                cur.append((wi, wd))
            if cur: lines.append(cur)
            lh = 104
            y = 1560 - lh * len(lines) / 2
            acc = 0; alphas = []
            for wt in weights:
                alphas.append(clamp((elapsed - acc) / wt)); acc += wt
            for ln in lines:
                widths = [d.textlength(w, font=f) for _, w in ln]
                tot = sum(widths) + 30 * (len(ln) - 1)
                x = (W - tot) / 2
                for (wi, wd), ww in zip(ln, widths):
                    a = alphas[wi]
                    col = (255, 209, 64) if a >= 1 else (255, 255, 255)
                    alpha = int(255 * fade * (0.25 + 0.75 * a))
                    d.text((x, y), wd, font=f, fill=col + (alpha,),
                           stroke_width=2, stroke_fill=(0, 0, 0, int(alpha * 0.85)))
                    x += ww + 30
                y += lh
    # brand
    fb = font(LAT_B, 40); txt = "@snapbakchod"
    tw = d.textlength(txt, font=fb)
    d.text(((W - tw) / 2, H - 92), txt, font=fb, fill=(255, 255, 255, 215),
           stroke_width=2, stroke_fill=(0, 0, 0, 200))
    return fr

def main():
    out = os.path.join(BASE, "tirchi_tirchi_anime_reel.mp4")
    audio = os.path.join(ASSETS, "tirchi_tirchi.mp3")
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-ss", "0", "-t", str(TOTAL), "-i", audio,
           "-filter_complex",
           f"[1:a]aresample=44100,afade=t=out:st={TOTAL-1.2}:d=1.2,alimiter=limit=0.95[aout]",
           "-map", "0:v", "-map", "[aout]",
           "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p",
           "-vf", "scale=in_range=pc:out_range=tv,format=yuv420p",
           "-color_range", "tv", "-color_primaries", "bt709", "-color_trc", "bt709",
           "-colorspace", "bt709", "-r", str(FPS), "-crf", "20", "-preset", "medium",
           "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2",
           "-t", str(TOTAL), "-movflags", "+faststart", out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = int(TOTAL * FPS)
    for fi in range(n):
        proc.stdin.write(frame(fi / FPS).tobytes())
        if fi % 120 == 0: print(f"frame {fi}/{n}", flush=True)
    proc.stdin.close()
    if proc.wait() != 0: sys.exit("ffmpeg fail")
    print(f"OK {out} {os.path.getsize(out)/1048576:.2f} MB")

if __name__ == "__main__":
    main()
