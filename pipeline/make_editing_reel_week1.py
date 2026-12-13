#!/usr/bin/env python3
"""Editing channel pehli reel (Week 1) — Full HD 1080x1920.
Andaaz (naya, kisi example ki copy nahi): "Photo achhi, phir edit sasta kyun?
3 galtiyan" — har galti visual proof ke saath dikhayi jaati hai:
  1) hadd se zyada filter (skin natural nahi)
  2) galat crop (sir/haath kate)
  3) dull colour (jaan nahi)
Phir sahi natural edit (slider before/after) aur aakhir mein Comment EDIT hook.
Visual: sirf Pexels stock Indian wedding portraits (ijazat wala), personal
photo bilkul nahi. Awaaz: naram polite Hinglish (hi-IN-Madhur, dheemi lay),
caption shabd-dar-shabd, peeche halka music ducking ke saath, sar-sar nahi.
Output: output/batch_week1/editing_reel.mp4
"""
import os, subprocess, sys, json
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter

W, H, FPS, SR = 1080, 1920, 30, 44100
HOME = os.path.expanduser("~")
BASE = os.path.join(HOME, "workspace/management_app/output/batch_week1")
ASSETS = os.path.join(BASE, "assets_editing")
STOCK = os.path.join(HOME, "workspace/management_app/output/system_v5/assets")
TUNNEL = os.path.join(HOME, "workspace/management_app/pipeline/edge_tts_tunnel.py")
PY = "/tmp/ttsvenv/bin/python"
FONT_B = "/usr/share/fonts/truetype/noto/NotoSans-ExtraBold.ttf"
FONT_BLK = "/usr/share/fonts/truetype/noto/NotoSans-Black.ttf"
OUT = os.path.join(BASE, "editing_reel.mp4")
os.makedirs(ASSETS, exist_ok=True)

# (TTS Devanagari, caption Roman Hinglish)
LINES = [
    ("दोस्तों, फोटो अच्छी होने पर भी एडिट सस्ता क्यों लगता है?",
     "Doston, photo achhi hone par bhi edit sasta kyun lagta hai?"),
    ("पहली गलती, हद से ज़्यादा फ़िल्टर। स्किन नैचुरल नहीं रहती।",
     "Pehli galti, hadd se zyada filter. Skin natural nahi rehti."),
    ("दूसरी गलती, गलत क्रॉप। सिर और हाथ कट जाते हैं।",
     "Dusri galti, galat crop. Sir aur haath kat jaate hain."),
    ("तीसरी गलती, डल कलर। फोटो में जान ही नहीं आती।",
     "Teesri galti, dull colour. Photo mein jaan hi nahi aati."),
    ("सही एडिट में स्किन नैचुरल, क्रॉप साफ़, और कलर ज़िंदा होता है।",
     "Sahi edit mein skin natural, crop saaf, aur colour zinda hota hai."),
    ("अपनी वेडिंग या पोर्ट्रेट फोटो ऐसी करवानी है, तो कमेंट में EDIT लिखिए।",
     "Apni wedding ya portrait photo aisi karwani hai, toh comment mein EDIT likhiye."),
]
VOICE, RATE, PITCH = "hi-IN-MadhurNeural", "-6%", "-2Hz"
PAUSE = 0.45
INTRO = 0.35

HERO = "pexels_5759522.jpg"     # bright outdoor couple, faces clear
IMG2 = "pexels_17657652.jpg"    # couple garden
IMG3 = "pexels_36806841.jpg"    # couple portrait close
IMG4 = "pexels_33318112.jpg"    # wedding couple night
IMG5 = "pexels_32212931.jpg"    # wedding couple bokeh


def clamp(v, a=0., b=1.): return max(a, min(b, v))
def ease(t): t = clamp(t); return t * t * (3 - 2 * t)


def dur_of(p):
    return float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", p]))


# ---------- Awaaz ----------
def synth_all():
    wavs, durs = [], []
    for i, (tts, _cap) in enumerate(LINES):
        mp3 = os.path.join(ASSETS, f"voice_{i}.mp3")
        wav = os.path.join(ASSETS, f"voice_{i}.wav")
        if not (os.path.exists(mp3) and os.path.getsize(mp3) > 4000):
            import time
            for attempt in range(5):
                try:
                    subprocess.check_call([PY, TUNNEL, tts, VOICE, mp3, RATE, PITCH],
                                          stdout=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL, timeout=90)
                    if os.path.exists(mp3) and os.path.getsize(mp3) > 4000:
                        break
                except Exception:
                    if os.path.exists(mp3): os.remove(mp3)
                    time.sleep(3 + attempt * 3)
            else:
                sys.exit(f"TTS fail line {i}")
        # saaf chain: halki EQ + compressor, koi sar-sar nahi
        chain = ("aresample=44100,highpass=f=70,"
                 "equalizer=f=250:t=q:w=1:g=-1.5,equalizer=f=3500:t=q:w=1:g=2,"
                 "acompressor=threshold=-18dB:ratio=2.2:attack=6:release=160,"
                 "loudnorm=I=-16:TP=-1.5:LRA=11")
        subprocess.check_call(["ffmpeg", "-y", "-v", "error", "-i", mp3,
                               "-af", chain, "-ar", str(SR), "-ac", "1", wav])
        wavs.append(wav); durs.append(dur_of(wav))
        print(f"line {i}: {durs[-1]:.2f}s", flush=True)
    return wavs, durs


def read_wav(p):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", p,
                                   "-f", "f32le", "-ar", str(SR), "-ac", "1", "-"])
    return np.frombuffer(raw, dtype=np.float32).copy()


def write_wav(p, x):
    pr = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "f32le",
                           "-ar", str(SR), "-ac", "1", "-i", "-",
                           "-c:a", "pcm_s16le", p], stdin=subprocess.PIPE)
    pr.stdin.write(np.clip(x, -1, 1).astype(np.float32).tobytes())
    pr.stdin.close(); pr.wait()


def build_audio(wavs, starts, total):
    n = int(total * SR)
    mix = np.zeros(n, dtype=np.float32)
    venv = np.zeros(n, dtype=np.float32)
    for wav, s in zip(wavs, starts):
        v = read_wav(wav)
        a = int(s * SR); b = min(n, a + len(v))
        mix[a:b] += v[:b - a] * 0.95
        venv[a:b] = np.maximum(venv[a:b], np.abs(v[:b - a]))
    # halka garam music bed (apna banaya, loop-seam nahi): C - G - Am - F
    chords = [(130.81, [261.63, 329.63, 392.00]),
              (98.00,  [246.94, 293.66, 392.00]),
              (110.00, [220.00, 261.63, 329.63]),
              (87.31,  [174.61, 220.00, 261.63])]
    music = np.zeros(n, dtype=np.float32)
    bar, t, ci = 3.6, 0.0, 0
    while t < total:
        bass, notes = chords[ci % 4]
        a = int(t * SR); b = min(n, a + int(bar * SR))
        if a < n:
            tt = np.arange(b - a) / SR
            env = np.minimum(1, tt / 0.2) * np.exp(-tt * 0.5)
            music[a:b] += (0.085 * np.sin(2 * np.pi * bass * tt) * env).astype(np.float32)
            for f in notes:
                music[a:b] += (0.014 * np.sin(2 * np.pi * f * tt) *
                               np.minimum(1, tt / 0.9) * np.exp(-tt * 0.32)).astype(np.float32)
        for j, ni in enumerate([0, 1, 2, 1]):
            st = t + 0.2 + j * 0.9
            a = int(st * SR); b = min(n, a + int(1.6 * SR))
            if a >= n: break
            tt = np.arange(b - a) / SR; f = notes[ni] * 2
            tone = (np.sin(2 * np.pi * f * tt) + 0.25 * np.sin(2 * np.pi * f * 2 * tt)) * np.exp(-tt * 1.7)
            music[a:b] += (0.045 * tone).astype(np.float32)
        t += bar; ci += 1
    win = int(0.25 * SR)
    venv = np.convolve(venv, np.ones(win, dtype=np.float32) / win, mode="same")
    music *= (1.0 - 0.6 * np.clip(venv * 6, 0, 1))   # awaaz par music dab jaye
    fi, fo = int(0.5 * SR), int(1.4 * SR)
    music[:fi] *= np.linspace(0, 1, fi); music[-fo:] *= np.linspace(1, 0, fo)
    mix += music
    mix[-fo:] *= np.linspace(1, 0.2, fo)
    peak = np.max(np.abs(mix)); mix *= 0.89 / peak
    p = os.path.join(ASSETS, "mix.wav"); write_wav(p, mix)
    return p


# ---------- Visual ----------
_LOAD_CACHE = {}
def load(name):
    if name not in _LOAD_CACHE:
        _LOAD_CACHE[name] = Image.open(os.path.join(STOCK, name)).convert("RGB")
    return _LOAD_CACHE[name]


_COVER_CACHE = {}
def cover(im, zoom=1.0, cx=0.5, cy=0.42):
    key = (id(im), round(zoom, 2), round(cx, 2), round(cy, 2))
    if key in _COVER_CACHE:
        return _COVER_CACHE[key].copy()
    out = _cover(im, zoom, cx, cy)
    if len(_COVER_CACHE) < 400:
        _COVER_CACHE[key] = out
    return out.copy()

def _cover(im, zoom=1.0, cx=0.5, cy=0.42):
    """1080x1920 cover crop; zoom>1 = aur paas, cx/cy = kendra (0..1)."""
    ratio = W / H
    cw = min(im.width, int(im.height * ratio)); ch = int(cw / ratio)
    if ch > im.height: ch = im.height; cw = int(ch * ratio)
    cw2, ch2 = int(cw / zoom), int(ch / zoom)
    x = int(clamp(cx) * (im.width - cw2)); y = int(clamp(cy) * (im.height - ch2))
    return im.crop((x, y, x + cw2, y + ch2)).resize((W, H), Image.LANCZOS)


def grade(im, sat=1.0, con=1.0, bri=1.0, sharp=0, blur=0):
    im = ImageEnhance.Color(im).enhance(sat)
    im = ImageEnhance.Contrast(im).enhance(con)
    im = ImageEnhance.Brightness(im).enhance(bri)
    if blur: im = im.filter(ImageFilter.GaussianBlur(blur))
    if sharp: im = im.filter(ImageFilter.UnsharpMask(radius=2, percent=sharp, threshold=2))
    return im


_yy = np.linspace(0, 1, H)[:, None]
_alpha = np.clip((_yy - 0.55) / 0.45, 0, 1) ** 1.35 * 215
_top = np.clip((0.16 - _yy) / 0.16, 0, 1) * 150
SHADE = Image.fromarray(np.repeat(np.maximum(_alpha, _top).astype(np.uint8), W, axis=1), "L")
BLACK = Image.new("RGB", (W, H), (8, 6, 10))


def shade(im):
    return Image.composite(BLACK, im, SHADE)


def chip(d, cx, y, text, bg, fg=(255, 255, 255), size=54, alpha=255):
    f = ImageFont.truetype(FONT_B, size)
    tw = d.textlength(text, font=f)
    pad_x, pad_y = 34, 16
    x0, x1 = cx - tw / 2 - pad_x, cx + tw / 2 + pad_x
    d.rounded_rectangle([x0, y, x1, y + size + pad_y * 2], radius=28,
                        fill=bg + (alpha,))
    d.text((cx - tw / 2, y + pad_y - 4), text, font=f, fill=fg + (alpha,))
    return y + size + pad_y * 2


def big_text(d, y, lines, size=104, color=(255, 255, 255), alpha=255, lh=1.12):
    f = ImageFont.truetype(FONT_BLK, size)
    for ln in lines:
        tw = d.textlength(ln, font=f)
        d.text(((W - tw) / 2, y), ln, font=f, fill=color + (alpha,),
               stroke_width=3, stroke_fill=(0, 0, 0, int(alpha * 0.9)))
        y += int(size * lh)
    return y


def scene_frame(idx, prog, t):
    """prog = scene ke andar 0..1"""
    hero = load(HERO)
    if idx == 0:
        # Hook: dull photo, slider wipe se vibrant reveal
        dull = grade(cover(hero, 1.0 + 0.04 * prog), sat=0.25, con=0.82, bri=0.92)
        vivid = grade(cover(hero, 1.0 + 0.04 * prog), sat=1.18, con=1.08, bri=1.02, sharp=70)
        fr = dull.copy()
        wipe = ease(clamp((prog - 0.25) / 0.55))
        x = int(W * wipe)
        if x > 0:
            fr.paste(vivid.crop((0, 0, x, H)), (0, 0))
            d0 = ImageDraw.Draw(fr, "RGBA")
            d0.rectangle([x - 5, 0, x + 5, H], fill=(255, 214, 110, 255))
            d0.ellipse([x - 46, H // 2 - 46, x + 46, H // 2 + 46], fill=(255, 214, 110, 255))
            d0.text((x - 30, H // 2 - 34), "<>", font=ImageFont.truetype(FONT_BLK, 52),
                    fill=(20, 16, 8, 255))
        fr = shade(fr); d = ImageDraw.Draw(fr, "RGBA")
        a = int(255 * ease(clamp(prog / 0.12)))
        big_text(d, 150, ["PHOTO ACHHI,", "EDIT SASTA KYUN?"], 96,
                 color=(255, 226, 150), alpha=a)
        if wipe > 0.05:
            chip(d, 190, 470, "BEFORE", (20, 20, 24), size=44, alpha=235)
        if wipe > 0.75:
            chip(d, W - 190, 470, "AFTER", (214, 140, 20), size=44, alpha=255)
        return fr
    if idx == 1:
        # Galti 1: hadd se zyada filter — oversaturated + plastic skin blur
        im = grade(cover(load(IMG3), 1.05 + 0.05 * prog), sat=2.1, con=1.25, bri=1.10, blur=2.2)
        fr = shade(im); d = ImageDraw.Draw(fr, "RGBA")
        a = int(255 * ease(clamp(prog / 0.15)))
        chip(d, W / 2, 150, "GALTI 1", (196, 38, 38), size=62, alpha=a)
        big_text(d, 300, ["HADD SE ZYADA", "FILTER"], 92, alpha=a)
        chip(d, W / 2, 560, "Skin natural nahi rehti", (20, 20, 24), size=50,
             alpha=int(235 * ease(clamp((prog - 0.35) / 0.2))))
        return fr
    if idx == 2:
        # Galti 2: galat crop — pehle sir kata hua zoom, phir sahi crop reveal
        src = load(IMG2)
        bad = grade(cover(src, 1.9, cx=0.5, cy=0.55), sat=1.05, con=1.05)
        good = grade(cover(src, 1.0), sat=1.15, con=1.07, sharp=60)
        k = ease(clamp((prog - 0.45) / 0.4))
        fr = Image.blend(bad, good, k) if k > 0 else bad
        fr = shade(fr); d = ImageDraw.Draw(fr, "RGBA")
        a = int(255 * ease(clamp(prog / 0.15)))
        chip(d, W / 2, 150, "GALTI 2", (196, 38, 38), size=62, alpha=a)
        big_text(d, 300, ["GALAT CROP"], 100, alpha=a)
        if k < 0.25:
            # kata hua hissa dikhao: upar laal patti
            d.rectangle([0, 0, W, 90], fill=(196, 38, 38, int(200 * (1 - k * 2))))
            chip(d, W / 2, 470, "Sir aur haath kat gaye", (20, 20, 24), size=50, alpha=235)
        else:
            chip(d, W / 2, 470, "Sahi crop: poora frame", (22, 130, 60), size=50, alpha=255)
        return fr
    if idx == 3:
        # Galti 3: dull colour, aakhir mein colour pop
        src = load(IMG4)
        dull = grade(cover(src, 1.03 + 0.04 * prog), sat=0.18, con=0.80, bri=0.90)
        vivid = grade(cover(src, 1.03 + 0.04 * prog), sat=1.22, con=1.10, bri=1.03, sharp=70)
        k = ease(clamp((prog - 0.5) / 0.35))
        fr = Image.blend(dull, vivid, k) if k > 0 else dull
        fr = shade(fr); d = ImageDraw.Draw(fr, "RGBA")
        a = int(255 * ease(clamp(prog / 0.15)))
        chip(d, W / 2, 150, "GALTI 3", (196, 38, 38), size=62, alpha=a)
        big_text(d, 300, ["DULL COLOUR"], 100, alpha=a)
        if k > 0.6:
            chip(d, W / 2, 470, "Colour zinda = photo zinda", (22, 130, 60), size=48, alpha=255)
        return fr
    if idx == 4:
        # Sahi edit: 3 portrait montage + checklist
        imgs = [IMG5, HERO, IMG3]
        seg = min(2, int(prog * 3)); local = prog * 3 - seg
        im = grade(cover(load(imgs[seg]), 1.02 + 0.06 * local), sat=1.16, con=1.08, bri=1.02, sharp=70)
        fr = shade(im); d = ImageDraw.Draw(fr, "RGBA")
        a = int(255 * ease(clamp(prog / 0.1)))
        chip(d, W / 2, 140, "SAHI EDIT", (22, 130, 60), size=62, alpha=a)
        items = ["Skin natural", "Crop saaf", "Colour zinda"]
        y = 290
        for i, it in enumerate(items):
            aa = int(255 * ease(clamp((prog - 0.12 - i * 0.22) / 0.15)))
            if aa > 0:
                chip(d, W / 2, y, it, (16, 60, 34), size=56, alpha=aa)
            y += 128
        return fr
    # idx 5: end card — hero vibrant + Comment EDIT hook
    im = grade(cover(hero, 1.06 + 0.03 * prog), sat=1.18, con=1.08, bri=1.0, sharp=60)
    im = im.filter(ImageFilter.GaussianBlur(1.2))
    fr = shade(im); d = ImageDraw.Draw(fr, "RGBA")
    d.rectangle([0, 0, W, H], fill=(6, 5, 12, 90))
    a = int(255 * ease(clamp(prog / 0.15)))
    big_text(d, 330, ["APNI PHOTO KO", "AISI REEL"], 92, alpha=a)
    big_text(d, 560, ["BANWANI HAI?"], 92, color=(255, 226, 150), alpha=a)
    pulse = 1.0 + 0.03 * np.sin(t * 5.0)
    size = int(104 * pulse)
    chip(d, W / 2, 1210, "Comment EDIT", (255, 196, 40), fg=(24, 18, 6), size=size, alpha=255)
    chip(d, W / 2, 705, "Wedding  •  Portrait  •  Couple", (20, 20, 24), size=50, alpha=235)
    return fr


def draw_caption(d, cap, s, e, t):
    """Ek hi line, shabd-dar-shabd; current shabd peela, bole hue safed."""
    words = cap.split()
    size = 62
    while size > 38:
        f = ImageFont.truetype(FONT_B, size)
        # do line mein baant kar naapo
        lines, cur = [], []
        for w in words:
            if d.textlength(" ".join(cur + [w]), font=f) <= 940 or not cur:
                cur.append(w)
            else:
                lines.append(cur); cur = [w]
        lines.append(cur)
        if len(lines) <= 2: break
        size -= 3
    f = ImageFont.truetype(FONT_B, size)
    wts = [max(2, len(w)) for w in words]
    total_wt = sum(wts); acc = 0; spans = []
    for wt in wts:
        spans.append((s + (e - s) * acc / total_wt, s + (e - s) * (acc + wt) / total_wt))
        acc += wt
    gap = 20; y = 1460
    wi = 0
    # peeche halki kaali patti taaki caption har frame par saaf padhe
    d.rounded_rectangle([40, y - 26, W - 40, y + len(lines) * int(size * 1.35) + 18],
                        radius=30, fill=(0, 0, 0, 120))
    for line in lines:
        widths = [d.textlength(w, font=f) for w in line]
        x = (W - (sum(widths) + gap * (len(line) - 1))) / 2
        for j, w in enumerate(line):
            ws, we = spans[wi]
            if t >= ws:
                cur = ws <= t < we
                col = (255, 214, 110, 255) if cur else (255, 248, 235, 255)
                d.text((x, y), w, font=f, fill=col, stroke_width=2,
                       stroke_fill=(0, 0, 0, 230))
            x += widths[j] + gap; wi += 1
        y += int(size * 1.35)


def main():
    wavs, durs = synth_all()
    starts, tcur = [], INTRO
    for d_ in durs:
        starts.append(tcur); tcur += d_ + PAUSE
    total = tcur - PAUSE + 1.6
    print(f"total {total:.2f}s starts={[round(s,2) for s in starts]}", flush=True)
    mix = build_audio(wavs, starts, total)
    json.dump({"starts": starts, "durs": durs, "total": total},
              open(os.path.join(ASSETS, "timing.json"), "w"))

    # scene boundaries: har line apna scene, aakhri scene end tak
    bounds = [0.0] + [s - PAUSE / 2 for s in starts[1:]] + [total]
    cache = {}
    def frame(t):
        idx = 0
        for i in range(len(LINES)):
            if t >= bounds[i]: idx = i
        seg_s, seg_e = bounds[idx], bounds[idx + 1]
        prog = clamp((t - seg_s) / max(0.1, seg_e - seg_s))
        fr = scene_frame(idx, prog, t)
        # scene badalte waqt halka crossfade
        if idx > 0 and t < seg_s + 0.18:
            prev = scene_frame(idx - 1, 1.0, t)
            fr = Image.blend(prev, fr, ease((t - seg_s) / 0.18))
        d = ImageDraw.Draw(fr, "RGBA")
        for i, (_tts, cap) in enumerate(LINES):
            s, e = starts[i], starts[i] + durs[i]
            hold = starts[i + 1] - 0.15 if i < len(LINES) - 1 else total - 0.4
            if s - 0.1 <= t <= hold:
                draw_caption(d, cap, s, e, t)
                break
        fb = ImageFont.truetype(FONT_B, 40)
        tw = d.textlength("Photo Editing • Reel Editing", font=fb)
        d.text(((W - tw) / 2, H - 92), "Photo Editing • Reel Editing", font=fb,
               fill=(255, 255, 255, 200), stroke_width=2, stroke_fill=(0, 0, 0, 200))
        return fr

    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", mix,
           "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-profile:v", "high",
           "-pix_fmt", "yuv420p", "-vf", "scale=in_range=pc:out_range=tv,format=yuv420p",
           "-color_range", "tv", "-color_primaries", "bt709", "-color_trc", "bt709",
           "-colorspace", "bt709", "-r", str(FPS), "-crf", "19", "-preset", "medium",
           "-maxrate", "7000k", "-bufsize", "14000k",
           "-c:a", "aac", "-b:a", "160k", "-ar", str(SR), "-ac", "2",
           "-t", f"{total:.3f}", "-movflags", "+faststart", OUT]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    nfr = int(total * FPS)
    for fi in range(nfr):
        proc.stdin.write(frame(fi / FPS).tobytes())
        if fi % 300 == 0: print(f"frame {fi}/{nfr}", flush=True)
    proc.stdin.close()
    if proc.wait() != 0: sys.exit("ffmpeg fail")
    print(f"OK {OUT} {os.path.getsize(OUT)/1048576:.2f} MB {total:.1f}s", flush=True)
    subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                    "stream=codec_name,width,height,r_frame_rate,pix_fmt",
                    "-show_entries", "format=duration,size",
                    "-of", "default=noprint_wrappers=1", OUT], check=True)


if __name__ == "__main__":
    main()
