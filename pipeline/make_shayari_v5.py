#!/usr/bin/env python3
"""
Shayari reel V5 — Rishabh feedback sudhaar:
- Peeche mahaul wali asal pictures (Pexels): raat padhai, chaand, diya/dua,
  subah ki sadak — har misre par picture badalti hai, dheema zoom.
- EK HI line aati hai (do line/duplication bilkul nahi), jaise-jaise shabd
  bola jata hai waise-waise shabd judta jata hai, chal raha shabd sunehra.
- Pace shayari wala: misron ke beech 1.5 sec rukna, shuruaat/akhir mein saans.
- Awaaz saaf, background mein sar-sar/music kuch nahi.
Output: output/system_v5/snapbakchod_shayari_v5.mp4
"""
import os as _os_guard
from legacy_guard import require_legacy_optin as _require_legacy_optin
_require_legacy_optin(_os_guard.path.basename(__file__))
import os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

W, H, FPS = 1080, 1920, 24
BASE = os.path.expanduser("~/workspace/management_app/output/system_v5")
ASSETS = os.path.join(BASE, "assets")
V3A = os.path.expanduser("~/workspace/management_app/output/system_v3/assets")
SERIF_B = "/usr/share/fonts/truetype/noto/NotoSerifDevanagari-Bold.ttf"
LAT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SR = 44100

MISRE = [
    "रात भर जागकर सपनों को सींचा है मैंने,",
    "थककर भी हार का नाम नहीं लिया मैंने।",
    "माँ की दुआएँ साथ हैं हर कदम मेरे,",
    "तभी तो गिरकर भी खुद को संभाला है मैंने।",
]
BG_IDS = [33940743, 3910587, 8887172, 22893941]  # padhai, chaand, diya, subah

def clamp(v, a=0.0, b=1.0): return max(a, min(b, v))
def ease(t): t = clamp(t); return t * t * (3 - 2 * t)
def duration(p):
    return float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", p]))

# ---- awaaz: saaf clips, pace ke saath ----
clips, starts, durs = [], [], []
tcur = 1.6
for i in range(4):
    raw = os.path.join(V3A, f"shayari3_edge{i}.mp3")
    dst = os.path.join(ASSETS, f"shayari5_v{i}.wav")
    chain = ("aresample=44100,highpass=f=75,afftdn=nf=-28,"
             "acompressor=threshold=-18dB:ratio=2.2:attack=5:release=140,"
             "loudnorm=I=-16:TP=-1.5:LRA=9")
    subprocess.check_call(["ffmpeg", "-y", "-v", "error", "-i", raw,
                           "-af", chain, "-ar", "44100", "-ac", "1", dst])
    d = duration(dst)
    clips.append(dst); starts.append(tcur); durs.append(d)
    print(f"[{i}] {tcur:.2f}s +{d:.2f}s {MISRE[i]}", flush=True)
    tcur += d + 1.5  # shayari wala pace — misre ke baad rukna
TOTAL = starts[-1] + durs[-1] + 2.6
print(f"total {TOTAL:.1f}s", flush=True)

# ---- background pictures ----
def load_bg(pid):
    im = Image.open(os.path.join(ASSETS, f"bg_{pid}.jpg")).convert("RGB")
    im = ImageEnhance.Color(im).enhance(1.05)
    im = ImageEnhance.Brightness(im).enhance(0.82)  # text saaf padhe
    return im

BGS = [load_bg(i) for i in BG_IDS]

# neeche + beech halki shade text ke liye
_yy = np.linspace(0, 1, H)[:, None]
_alpha = np.clip((_yy - 0.45) / 0.55, 0, 1) ** 1.4 * 185
_top = np.clip((0.12 - _yy) / 0.12, 0, 1) * 90
SHADE = Image.fromarray(
    np.repeat(np.maximum(_alpha, _top).astype(np.uint8), W, axis=1), "L")
BLACK = Image.new("RGB", (W, H), (6, 5, 10))

def ken_burns(im, prog, idx):
    ratio = W / H
    cw = int(im.height * ratio)
    if cw > im.width:
        cw = im.width
    ch = int(cw / ratio)
    zoom = 1.0 + 0.08 * prog
    cw2, ch2 = int(cw / zoom), int(ch / zoom)
    cx = 0.5 + (prog - 0.5) * 0.04 * (1 if idx % 2 == 0 else -1)
    cy = 0.45
    x = int(clamp(cx, 0, 1) * (im.width - cw2))
    y = int(clamp(cy, 0, 1) * (im.height - ch2))
    return im.crop((x, y, x + cw2, y + ch2)).resize((W, H), Image.LANCZOS)

def bg_at(t):
    # kaunsi picture: misra shuru hone se 0.8s pehle badlav shuru
    idx = 0
    for i, s in enumerate(starts):
        if t >= s - 0.8:
            idx = i
    seg_start = (starts[idx] - 0.8) if idx > 0 else 0.0
    seg_end = (starts[idx + 1] - 0.8) if idx < 3 else TOTAL
    prog = clamp((t - seg_start) / max(0.1, seg_end - seg_start))
    fr = ken_burns(BGS[idx], prog, idx)
    if idx > 0 and t < starts[idx] + 0.2:  # naram crossfade
        prev = ken_burns(BGS[idx - 1], 1.0, idx - 1)
        fr = Image.blend(prev, fr, ease(clamp((t - (starts[idx] - 0.8)) / 1.0)))
    return fr

def frame(t):
    fr = Image.composite(BLACK, bg_at(t), SHADE)
    d = ImageDraw.Draw(fr, "RGBA")
    # EK HI line: chal raha misra, shabd-dar-shabd badhta hua
    for i, (s, dur, line) in enumerate(zip(starts, durs, MISRE)):
        end = s + dur
        hold_until = (starts[i + 1] - 0.6) if i < 3 else TOTAL - 0.4
        if s - 0.15 <= t <= hold_until:
            fade = ease(clamp((t - (s - 0.15)) / 0.4)) * \
                   (1 - ease(clamp((t - (hold_until - 0.5)) / 0.5)))
            words = line.split()
            weights = [max(2, len(w.strip(",।"))) for w in words]
            elapsed = clamp((t - s) / dur) * sum(weights)
            # font itna ki poori line EK pankti mein aa jaye
            size = 64
            while size > 40:
                f = ImageFont.truetype(SERIF_B, size)
                if d.textlength(line, font=f) <= 950:
                    break
                size -= 2
            widths = [d.textlength(w, font=f) for w in words]
            gap = 26
            tot = sum(widths) + gap * (len(words) - 1)
            x = (W - tot) / 2
            y = 1400
            acc = 0.0
            for wi, (wd, ww) in enumerate(zip(words, widths)):
                a = clamp((elapsed - acc) / weights[wi])
                acc += weights[wi]
                if a <= 0:
                    x += ww + gap
                    continue  # shabd abhi bola nahi gaya, dikhega bhi nahi
                col = (255, 209, 64) if a < 1 else (255, 246, 220)
                alpha = int(255 * fade * (0.35 + 0.65 * a))
                d.text((x, y), wd, font=f, fill=col + (alpha,),
                       stroke_width=2, stroke_fill=(0, 0, 0, int(alpha * 0.9)))
                x += ww + gap
            # neeche patli sunehri lakeer, boli gayi lambai ke hisaab se
            prog = clamp((t - s) / dur)
            lx0, lx1 = (W - tot) / 2, (W + tot) / 2
            d.line([lx0, y + size + 42, lx0 + (lx1 - lx0) * prog,
                    y + size + 42],
                   fill=(255, 209, 64, int(220 * fade)), width=4)
            break
    fb = ImageFont.truetype(LAT_B, 42)
    txt = "@snapbakchod"
    tw = d.textlength(txt, font=fb)
    d.text(((W - tw) / 2, H - 96), txt, font=fb,
           fill=(255, 255, 255, 220),
           stroke_width=2, stroke_fill=(0, 0, 0, 200))
    return fr

def main():
    out = os.path.join(BASE, "snapbakchod_shayari_v5.mp4")
    inputs, fc, labels = [], [], []
    for idx, (c, s) in enumerate(zip(clips, starts), start=1):
        inputs += ["-i", c]
        fc.append(f"[{idx}:a]aresample={SR},adelay={int(s*1000)}|{int(s*1000)}[v{idx}]")
        labels.append(f"[v{idx}]")
    fc.append("".join(labels) +
              f"amix=inputs={len(labels)}:duration=longest:"
              f"dropout_transition=0:normalize=0,atrim=0:{TOTAL:.3f},"
              "alimiter=limit=0.95[aout]")
    cmd = (["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"] + inputs +
           ["-filter_complex", ";".join(fc), "-map", "0:v", "-map", "[aout]",
            "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p",
            "-vf", "scale=in_range=pc:out_range=tv,format=yuv420p",
            "-color_range", "tv", "-color_primaries", "bt709",
            "-color_trc", "bt709", "-colorspace", "bt709",
            "-r", str(FPS), "-crf", "17", "-preset", "medium",
            "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-ac", "2",
            "-t", f"{TOTAL:.3f}", "-movflags", "+faststart", out])
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = int(TOTAL * FPS)
    for fi in range(n):
        proc.stdin.write(frame(fi / FPS).tobytes())
        if fi % 240 == 0:
            print(f"frame {fi}/{n}", flush=True)
    proc.stdin.close()
    if proc.wait() != 0:
        sys.exit("ffmpeg fail")
    print(f"OK {out} {os.path.getsize(out)/1048576:.2f} MB ~{TOTAL:.1f}s")

if __name__ == "__main__":
    main()
