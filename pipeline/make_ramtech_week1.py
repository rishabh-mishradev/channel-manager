#!/usr/bin/env python3
"""RamTech pehli 2 reel — system/pipeline se, dono Full HD 1080x1920, alag andaaz.
Reel 1 ramtech_tech.mp4 : dark bento-grid tiles, saari services + kahan serve karte hain.
Reel 2 ramtech_demo.mp4 : warm cafe theme, phone-mockup QR ordering demo walkthrough.
Naram polite Hinglish awaaz (Edge hi-IN-Madhur), caption shabd-dar-shabd,
khaas shabd accent rang mein, aakhir mein Comment DEMO hook.
Nakli number/metrics kahin nahi. Personal photo nahi.
Output: output/batch_week1/
"""
import os as _os_guard
from legacy_guard import require_legacy_optin as _require_legacy_optin
_require_legacy_optin(_os_guard.path.basename(__file__))
import math, os, subprocess, time
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, SR = 1080, 1920, 24, 44100
import legacy_paths as lp
BASE = lp.output_dir("batch_week1")
ASSETS = os.path.join(BASE, "assets")
TUNNEL = lp.tunnel_path()
PY = lp.tts_python()
FB = lp.font_path("NotoSans-Bold.ttf")
FR = lp.font_path("NotoSans-Regular.ttf")
os.makedirs(ASSETS, exist_ok=True)
os.makedirs(os.path.join(BASE, "frames"), exist_ok=True)

_fc = {}
def font(p, s):
    if (p, s) not in _fc: _fc[(p, s)] = ImageFont.truetype(p, s)
    return _fc[(p, s)]
def clamp(v, a=0.0, b=1.0): return max(a, min(b, v))
def ease(t): t = clamp(t); return t * t * (3 - 2 * t)
def back(t):  # halka pop
    t = clamp(t); return 1 + 2.2 * (t - 1) ** 3 + 1.2 * (t - 1) ** 2

VOICE, RATE, PITCH = "hi-IN-MadhurNeural", "-2%", "+0Hz"
CHAIN = ("aresample=44100,highpass=f=65,"
         "acompressor=threshold=-22dB:ratio=1.6:attack=10:release=200,"
         "lowpass=f=8000,volume=0.95")

def synth(text, out_mp3):
    if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 2000:
        return
    for attempt in range(5):
        try:
            subprocess.check_call([PY, TUNNEL, text, VOICE, out_mp3, RATE, PITCH],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if os.path.getsize(out_mp3) > 2000:
                return
        except Exception:
            pass
        time.sleep(2 + attempt * 2)
    raise RuntimeError(f"TTS fail: {text}")

def read_wav(p):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", p,
                                   "-f", "f32le", "-ar", str(SR), "-ac", "1", "-"])
    return np.frombuffer(raw, dtype=np.float32).copy()

def write_wav(p, x):
    proc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "f32le",
                             "-ar", str(SR), "-ac", "1", "-i", "-",
                             "-c:a", "pcm_s16le", p], stdin=subprocess.PIPE)
    proc.stdin.write(np.clip(x, -1, 1).astype(np.float32).tobytes())
    proc.stdin.close(); proc.wait()

def build_audio(tag, lines, chords, bar=2.4):
    """lines: [(voice_text, caption, keywords)] -> segments with timing, mix wav."""
    segs, parts = [], []
    tcur = 0.55
    for i, (vt, cap, kw) in enumerate(lines):
        mp3 = os.path.join(ASSETS, f"{tag}_v{i}.mp3")
        wav = os.path.join(ASSETS, f"{tag}_v{i}.wav")
        synth(vt, mp3)
        subprocess.check_call(["ffmpeg", "-y", "-v", "error", "-i", mp3,
                               "-af", CHAIN, "-ar", str(SR), "-ac", "1", wav])
        x = read_wav(wav)
        idx = np.where(np.abs(x) > 0.012)[0]
        if len(idx):
            x = x[max(0, idx[0] - 700): idx[-1] + 1400]
        f = int(0.02 * SR)
        x[:f] *= np.linspace(0, 1, f); x[-f:] *= np.linspace(1, 0, f)
        d = len(x) / SR
        pause = 0.5 if i < len(lines) - 1 else 1.5
        segs.append(dict(cap=cap, kw=[k.lower() for k in kw], start=tcur, dur=d,
                         end=tcur + d + pause))
        parts.append((tcur, x))
        print(f"[{tag}] seg{i} @{tcur:.2f} +{d:.2f}s  {cap}", flush=True)
        tcur += d + pause
    total = tcur
    n = int(total * SR)
    mix = np.zeros(n, dtype=np.float32)
    venv = np.zeros(n, dtype=np.float32)
    for s, x in parts:
        a = int(s * SR); b = min(n, a + len(x))
        mix[a:b] += x[:b - a] * 0.95
        venv[a:b] = np.maximum(venv[a:b], np.abs(x[:b - a]))
    # halki synth dhun, awaaz ke neeche dabti hui (ducking)
    music = np.zeros(n, dtype=np.float32)
    t = 0.0; ci = 0
    while t < total:
        bass, notes = chords[ci % len(chords)]
        a = int(t * SR); b = min(n, a + int(bar * SR))
        if a < n:
            tt = np.arange(b - a) / SR
            env = np.minimum(1, tt / 0.25) * np.exp(-tt * 0.5)
            music[a:b] += (0.055 * np.sin(2 * np.pi * bass * tt) * env).astype(np.float32)
            for fr in notes:
                music[a:b] += (0.020 * np.sin(2 * np.pi * fr * tt) *
                               np.minimum(1, tt / 0.5) * np.exp(-tt * 0.45)).astype(np.float32)
            for j, fr in enumerate(notes + notes[:1]):
                st = a + int(j * (bar / 4) * SR); pe = min(b, st + int(0.8 * SR))
                if st < pe:
                    pt = np.arange(pe - st) / SR
                    music[st:pe] += (0.030 * np.sin(2 * np.pi * fr * 2 * pt) *
                                     np.exp(-pt * 3.5)).astype(np.float32)
        t += bar; ci += 1
    win = int(0.25 * SR)
    venv = np.convolve(venv, np.ones(win, dtype=np.float32) / win, mode="same")
    music *= (1.0 - 0.6 * np.clip(venv * 6, 0, 1))
    fade = int(1.0 * SR)
    music[:fade] *= np.linspace(0, 1, fade); music[-fade:] *= np.linspace(1, 0, fade)
    mix += music
    peak = np.max(np.abs(mix)); mix *= 0.89 / peak
    out = os.path.join(ASSETS, f"{tag}_mix.wav")
    write_wav(out, mix)
    print(f"[{tag}] total {total:.1f}s", flush=True)
    return segs, total, out

def seg_at(segs, t):
    for i, s in enumerate(segs):
        if t < s["end"]:
            return i, s
    return len(segs) - 1, segs[-1]

def draw_caption(d, seg, t, accent, y_base=1560):
    """Shabd-dar-shabd caption: bola gaya shabd safed/khaas rang, baaki halka."""
    words = seg["cap"].split()
    # shabd ka samay: lambai ke hisaab se awaaz ki avadhi mein baanta
    weights = [len(w) + 1.5 for w in words]
    tot = sum(weights)
    lt = clamp((t - seg["start"]) / max(seg["dur"], 0.01))
    acc, active = 0.0, len(words) - 1
    for i, wgt in enumerate(weights):
        acc += wgt / tot
        if lt <= acc:
            active = i; break
    cf = font(FB, 54)
    # lines mein baanto (max 900px)
    lines, cur = [], []
    for i, w in enumerate(words):
        trial = " ".join([words[j] for j in cur] + [w])
        if d.textlength(trial, font=cf) > 900 and cur:
            lines.append(cur); cur = [i]
        else:
            cur.append(i)
    if cur: lines.append(cur)
    lh = 72
    ph = lh * len(lines) + 40
    py = y_base - ph // 2
    d.rounded_rectangle([48, py, W - 48, py + ph], radius=34,
                        fill=(5, 8, 18, 215), outline=(255, 255, 255, 55), width=2)
    for li, line in enumerate(lines):
        widths = [d.textlength(words[j], font=cf) for j in line]
        space = d.textlength(" ", font=cf)
        x = W / 2 - (sum(widths) + space * (len(line) - 1)) / 2
        y = py + 20 + lh * li + lh / 2
        for j, wd in zip(line, widths):
            w = words[j]
            bare = w.strip("—.,!?").lower()
            is_kw = bare in seg["kw"]
            if j == active and t >= seg["start"]:
                # current shabd: accent pill peeche
                d.rounded_rectangle([x - 10, y - 40, x + wd + 10, y + 40],
                                    radius=18, fill=accent + (255,))
                col = (8, 12, 24)
            elif j < active or t >= seg["start"] + seg["dur"]:
                col = accent if is_kw else (255, 255, 255)
            else:
                col = (150, 162, 190)
            d.text((x, y), w, font=cf, fill=col, anchor="lm")
            x += wd + space

def render(tag, segs, total, mix_wav, frame_fn, out_name):
    silent = os.path.join(ASSETS, f"{tag}_silent.mp4")
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an",
         "-c:v", "libx264", "-preset", "medium", "-crf", "19",
         "-pix_fmt", "yuv420p", silent], stdin=subprocess.PIPE)
    nframes = int(total * FPS)
    for fi in range(nframes):
        t = fi / FPS
        img = frame_fn(t)
        proc.stdin.write(img.convert("RGB").tobytes())
        if fi % (FPS * 10) == 0:
            print(f"[{tag}] frame {fi}/{nframes}", flush=True)
    proc.stdin.close(); proc.wait()
    out = os.path.join(BASE, out_name)
    subprocess.check_call(
        ["ffmpeg", "-y", "-v", "error", "-i", silent, "-i", mix_wav,
         "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac",
         "-b:a", "128k", "-ar", "44100", "-movflags", "+faststart",
         "-t", f"{total:.3f}", out])
    print(f"[{tag}] DONE {out} {total:.1f}s {os.path.getsize(out)/1e6:.2f}MB", flush=True)
    return out

# ================= REEL 1 : bento-grid tiles =================
TILES = [  # (naam, chhoti line, rang, icon)
    ("Website", "business ki pehchan", (56, 189, 248), "globe"),
    ("Mobile App", "phone par business", (167, 139, 250), "phone"),
    ("Online Store", "ghar baithe bikri", (52, 211, 153), "cart"),
    ("QR Ordering", "table se order", (251, 191, 36), "qr"),
    ("Hotel Booking", "room online book", (244, 114, 182), "bed"),
    ("Billing / POS", "bill jhatpat, saaf", (96, 165, 250), "receipt"),
    ("CRM / Admin", "control ek jagah", (45, 212, 191), "chart"),
    ("Lab Software", "report aur record", (251, 146, 60), "flask"),
    ("NFC Review Card", "tap karo, review", (192, 132, 252), "nfc"),
    ("SEO / Google", "Google par upar", (74, 222, 128), "search"),
]
# har segment mein kaun se tile chamkenge
SEG_TILES = [[], [0, 1, 2], [3, 4], [5, 6], [7], [8, 9], [], []]
SERVE = ["Cafe", "Hotel", "Lab / Clinic", "Dukaan", "Business"]
LINES1 = [
    ("आपके business के लिए technology चाहिए? RamTech Labs बनाता है — सब कुछ।",
     "Aapke business ke liye technology chahiye? RamTech Labs banata hai — sab kuch.",
     ["technology", "ramtech"]),
    ("Website हो, mobile app हो, या online store — सब बनता है।",
     "Website ho, mobile app ho, ya online store — sab banta hai.",
     ["website", "app", "store"]),
    ("Cafe के लिए QR ordering, hotel के लिए online booking भी।",
     "Cafe ke liye QR ordering, hotel ke liye online booking bhi.",
     ["qr", "ordering", "booking"]),
    ("Billing और POS, CRM और admin panel — हिसाब आसान हो जाता है।",
     "Billing aur POS, CRM aur admin panel — hisaab aasan ho jata hai.",
     ["billing", "pos", "crm", "admin"]),
    ("Lab और clinic के लिए software — report और record, एक ही जगह।",
     "Lab aur clinic ke liye software — report aur record, ek hi jagah.",
     ["lab", "clinic", "software"]),
    ("NFC review card से Google पर review, और SEO से Google profile मज़बूत।",
     "NFC review card se Google par review, aur SEO se Google profile mazboot.",
     ["nfc", "review", "seo", "google"]),
    ("Cafe, hotel, lab, दुकान — या कोई भी business, हम सबके लिए काम करते हैं।",
     "Cafe, hotel, lab, dukaan — ya koi bhi business, hum sabke liye kaam karte hain.",
     ["cafe", "hotel", "lab", "dukaan", "business"]),
    ("अपने business का demo देखना है? Comment कीजिए — DEMO।",
     "Apne business ka demo dekhna hai? Comment kijiye — DEMO.",
     ["demo", "comment"]),
]

def draw_icon(d, kind, cx, cy, s, col):
    wdt = max(5, int(s * 0.09))
    if kind == "globe":
        d.ellipse([cx - s, cy - s, cx + s, cy + s], outline=col, width=wdt)
        d.ellipse([cx - s * 0.45, cy - s, cx + s * 0.45, cy + s], outline=col, width=wdt - 1)
        d.line([cx - s, cy, cx + s, cy], fill=col, width=wdt - 1)
    elif kind == "phone":
        d.rounded_rectangle([cx - s * 0.55, cy - s, cx + s * 0.55, cy + s], radius=int(s * 0.22), outline=col, width=wdt)
        d.line([cx - s * 0.2, cy + s * 0.72, cx + s * 0.2, cy + s * 0.72], fill=col, width=wdt)
    elif kind == "cart":
        d.line([cx - s, cy - s * 0.7, cx - s * 0.72, cy - s * 0.7, cx - s * 0.45, cy + s * 0.45,
                cx + s * 0.8, cy + s * 0.45, cx + s, cy - s * 0.45, cx - s * 0.6, cy - s * 0.45],
               fill=col, width=wdt, joint="curve")
        for dx in (-0.35, 0.65):
            d.ellipse([cx + dx * s - 9, cy + s * 0.68 - 9, cx + dx * s + 9, cy + s * 0.68 + 9], fill=col)
    elif kind == "qr":
        for dx, dy in [(-0.62, -0.62), (0.62, -0.62), (-0.62, 0.62)]:
            d.rounded_rectangle([cx + dx * s - s * 0.34, cy + dy * s - s * 0.34,
                                 cx + dx * s + s * 0.34, cy + dy * s + s * 0.34],
                                radius=8, outline=col, width=wdt)
            d.rectangle([cx + dx * s - s * 0.13, cy + dy * s - s * 0.13,
                         cx + dx * s + s * 0.13, cy + dy * s + s * 0.13], fill=col)
        for dx, dy in [(0.3, 0.3), (0.75, 0.35), (0.35, 0.78), (0.8, 0.8)]:
            d.rectangle([cx + dx * s - 10, cy + dy * s - 10, cx + dx * s + 10, cy + dy * s + 10], fill=col)
    elif kind == "bed":
        d.line([cx - s, cy + s * 0.55, cx - s, cy - s * 0.75], fill=col, width=wdt)
        d.line([cx - s, cy + s * 0.1, cx + s, cy + s * 0.1, cx + s, cy + s * 0.55], fill=col, width=wdt)
        d.rounded_rectangle([cx - s * 0.85, cy - s * 0.35, cx - s * 0.25, cy + s * 0.05], radius=12, outline=col, width=wdt - 1)
        d.line([cx - s * 0.1, cy - s * 0.12, cx + s, cy - s * 0.12], fill=col, width=wdt - 1)
    elif kind == "receipt":
        d.rounded_rectangle([cx - s * 0.62, cy - s, cx + s * 0.62, cy + s], radius=10, outline=col, width=wdt)
        for i, dy in enumerate((-0.5, -0.12, 0.26)):
            d.line([cx - s * 0.38, cy + dy * s, cx + s * (0.38 - i * 0.14), cy + dy * s], fill=col, width=wdt - 1)
        d.line([cx - s * 0.38, cy + s * 0.66, cx + s * 0.38, cy + s * 0.66], fill=col, width=wdt)
    elif kind == "chart":
        d.line([cx - s * 0.85, cy - s * 0.9, cx - s * 0.85, cy + s * 0.85, cx + s * 0.9, cy + s * 0.85], fill=col, width=wdt)
        for i, hgt in enumerate((0.5, 0.85, 1.25)):
            x = cx - s * 0.45 + i * s * 0.5
            d.rounded_rectangle([x - s * 0.16, cy + s * 0.85 - hgt * s, x + s * 0.16, cy + s * 0.85],
                                radius=8, fill=col)
    elif kind == "flask":
        d.line([cx - s * 0.28, cy - s, cx + s * 0.28, cy - s], fill=col, width=wdt)
        d.line([cx - s * 0.22, cy - s, cx - s * 0.22, cy - s * 0.25, cx - s * 0.8, cy + s * 0.8,
                cx + s * 0.8, cy + s * 0.8, cx + s * 0.22, cy - s * 0.25, cx + s * 0.22, cy - s],
               fill=col, width=wdt, joint="curve")
        d.line([cx - s * 0.48, cy + s * 0.35, cx + s * 0.48, cy + s * 0.35], fill=col, width=wdt - 1)
        d.ellipse([cx - 10, cy + s * 0.55 - 10, cx + 10, cy + s * 0.55 + 10], fill=col)
    elif kind == "nfc":
        d.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], fill=col)
        for r in (0.42, 0.75, 1.05):
            d.arc([cx - r * s, cy - r * s, cx + r * s, cy + r * s], start=-55, end=55, fill=col, width=wdt)
    elif kind == "search":
        d.ellipse([cx - s * 0.85, cy - s * 0.85, cx + s * 0.35, cy + s * 0.35], outline=col, width=wdt)
        d.line([cx + s * 0.22, cy + s * 0.22, cx + s * 0.85, cy + s * 0.85], fill=col, width=wdt + 3)

def reel1():
    chords = [(110.0, [220.0, 261.63, 329.63]), (87.31, [174.61, 220.0, 261.63]),
              (98.0, [196.0, 246.94, 293.66]), (82.41, [164.81, 196.0, 246.94])]
    segs, total, mix = build_audio("tech", LINES1, chords)
    accent = (56, 189, 248)
    # tile geometry: 2 cols x 5 rows
    gx, gy, tw, th, gap = 64, 296, 460, 178, 20
    tile_pos = []
    for i in range(10):
        col_i, row_i = i % 2, i // 2
        tile_pos.append((gx + col_i * (tw + gap), gy + row_i * (th + gap)))

    bg1 = Image.new("RGB", (W, H), (7, 11, 24))
    bd = ImageDraw.Draw(bg1, "RGBA")
    for y in range(0, H, 4):
        k = y / H
        bd.line([(0, y), (W, y)], fill=(7 + int(6 * k), 11 + int(8 * k), 24 + int(20 * (1 - k))))
    for x in range(50, W, 90):
        for y in range(50, H, 90):
            bd.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(70, 90, 140, 60))

    def frame(t):
        si, seg = seg_at(segs, t)
        lt = t - seg["start"]
        img = bg1.copy()
        d = ImageDraw.Draw(img, "RGBA")
        # header
        d.text((W // 2, 118), "RAMTECH LABS", font=font(FB, 84), fill=(255, 255, 255), anchor="mm")
        d.text((W // 2, 196), "TECHNOLOGY  SE  SAB  KUCH  BANTA  HAI", font=font(FB, 40),
               fill=accent, anchor="mm")
        d.line([(W // 2 - 240, 244), (W // 2 + 240, 244)], fill=accent + (170,), width=5)
        active = SEG_TILES[si]
        for i, (name, sub, col, icon) in enumerate(TILES):
            x0, y0 = tile_pos[i]
            # tiles ek-ek karke pop-in (pehle segment mein)
            pop = back((t - 0.25 - i * 0.09) / 0.45)
            if pop <= 0.5:
                continue
            is_act = i in active
            dim = 1.0 if (is_act or si in (0, 6, 7)) else 0.42
            cx, cy = x0 + tw / 2, y0 + th / 2
            sc = pop * (1.045 if is_act else 1.0)
            w2, h2 = tw * sc / 2, th * sc / 2
            if is_act:
                pulse = 0.7 + 0.3 * math.sin(t * 5.0)
                for wdt, al in [(26, 55), (16, 90)]:
                    d.rounded_rectangle([cx - w2 - 8, cy - h2 - 8, cx + w2 + 8, cy + h2 + 8],
                                        radius=40, outline=col + (int(al * pulse),), width=wdt)
            fill = tuple(int(c * dim) for c in (16, 24, 46))
            d.rounded_rectangle([cx - w2, cy - h2 + 8, cx + w2, cy + h2 + 8], radius=36, fill=(0, 0, 0, 120))
            d.rounded_rectangle([cx - w2, cy - h2, cx + w2, cy + h2], radius=36,
                                fill=fill + (255,),
                                outline=tuple(int(c * dim) for c in col) + (255,),
                                width=5 if is_act else 3)
            icol = tuple(int(c * (1.0 if dim == 1 else 0.55)) for c in col)
            draw_icon(d, icon, cx - w2 + 86 * sc, cy, 44 * sc, icol + (255,))
            tcol = (255, 255, 255) if dim == 1 else (140, 152, 180)
            d.text((cx - w2 + 156 * sc, cy - 34 * sc), name,
                   font=font(FB, int(37 * sc)), fill=tcol, anchor="lm")
            d.text((cx - w2 + 156 * sc, cy + 30 * sc), sub,
                   font=font(FR, int(29 * sc)),
                   fill=tuple(int(c * dim) for c in (190, 205, 235)), anchor="lm")
        # serve chips (segment 6)
        if si == 6:
            d.rounded_rectangle([48, 1300, W - 48, 1468], radius=36,
                                fill=(6, 12, 28, 235), outline=accent + (255,), width=4)
            d.text((W // 2, 1352), "HUM KAHAN-KAHAN SERVE KARTE HAIN",
                   font=font(FB, 38), fill=accent, anchor="mm")
            widths = [d.textlength(s, font=font(FB, 40)) + 52 for s in SERVE]
            x = W / 2 - (sum(widths) + 18 * (len(SERVE) - 1)) / 2
            for j, (s, wd) in enumerate(zip(SERVE, widths)):
                k = ease((lt - 0.3 - j * 0.45) / 0.4)
                if k > 0:
                    col = TILES[(j * 2 + 1) % 10][2]
                    d.rounded_rectangle([x, 1396, x + wd, 1452], radius=28,
                                        fill=col + (int(255 * k),))
                    d.text((x + wd / 2, 1424), s, font=font(FB, 40),
                           fill=(8, 12, 24, int(255 * k)), anchor="mm")
                x += wd + 18
        # end hook
        if si == len(segs) - 1:
            k = ease((lt - 0.4) / 0.5)
            if k > 0:
                pw, ph = int(860 * k), int(310 * k)
                px, py = W // 2 - pw // 2, 1330 - ph // 2
                d.rounded_rectangle([px, py, px + pw, py + ph], radius=48,
                                    fill=(6, 12, 28, 238), outline=accent + (255,), width=6)
                if k > 0.85:
                    d.text((W // 2, py + ph // 2 - 62), "Comment", font=font(FB, 74),
                           fill=(255, 255, 255), anchor="mm")
                    d.text((W // 2, py + ph // 2 + 62), "DEMO", font=font(FB, 122),
                           fill=accent, anchor="mm")
        # progress dots
        for i in range(len(segs)):
            dx = W / 2 + (i - (len(segs) - 1) / 2) * 44
            r = 11 if i == si else 7
            d.ellipse([dx - r, 1506 - r, dx + r, 1506 + r],
                      fill=accent + (255,) if i == si else (110, 130, 170, 160))
        draw_caption(d, seg, t, accent, y_base=1700)
        return img
    return render("tech", segs, total, mix, frame, "ramtech_tech.mp4")

# ================= REEL 2 : phone demo walkthrough =================
LINES2 = [
    ("ये देखिए — cafe QR ordering का असली demo, कदम-दर-कदम।",
     "Ye dekhiye — cafe QR ordering ka asal demo, kadam-dar-kadam.",
     ["qr", "ordering", "demo"]),
    ("Customer table पर रखा QR scan करता है, menu खुल जाता है।",
     "Customer table par rakha QR scan karta hai, menu khul jata hai.",
     ["qr", "scan", "menu"]),
    ("पसंद की चीज़ चुनकर order कर देता है — waiter का इंतज़ार नहीं।",
     "Pasand ki cheez chunn kar order kar deta hai — waiter ka intezaar nahi.",
     ["order", "waiter"]),
    ("Order सीधा kitchen और counter के panel पर पहुँच जाता है।",
     "Order seedha kitchen aur counter ke panel par pahunch jata hai.",
     ["order", "kitchen", "panel"]),
    ("Bill भी वहीं तैयार — हिसाब साफ, गलती कम।",
     "Bill bhi wahin taiyaar — hisaab saaf, galti kam.",
     ["bill", "hisaab"]),
    ("ऐसा system आपके cafe या दुकान के लिए चाहिए? Comment कीजिए — DEMO।",
     "Aisa system aapke cafe ya dukaan ke liye chahiye? Comment kijiye — DEMO.",
     ["system", "cafe", "demo", "comment"]),
]
MENU = [("Masala Chai", (251, 146, 60)), ("Cold Coffee", (96, 165, 250)),
        ("Veg Burger", (52, 211, 153)), ("Paneer Sandwich", (244, 114, 182)),
        ("French Fries", (251, 191, 36))]

def reel2():
    chords = [(130.81, [261.63, 329.63, 392.0]), (110.0, [220.0, 261.63, 329.63]),
              (87.31, [174.61, 220.0, 261.63]), (98.0, [196.0, 246.94, 293.66])]
    segs, total, mix = build_audio("demo", LINES2, chords, bar=2.2)
    accent = (251, 146, 60)
    ink = (43, 32, 24)
    # phone geometry
    px0, py0, px1, py1 = 240, 300, 840, 1420
    sx0, sy0, sx1, sy1 = px0 + 26, py0 + 26, px1 - 26, py1 - 26

    def phone_base(d, title):
        d.rounded_rectangle([px0 + 12, py0 + 20, px1 + 12, py1 + 20], radius=72, fill=(0, 0, 0, 110))
        d.rounded_rectangle([px0, py0, px1, py1], radius=72, fill=(30, 26, 24, 255))
        d.rounded_rectangle([sx0, sy0, sx1, sy1], radius=52, fill=(255, 250, 242, 255))
        d.rounded_rectangle([W // 2 - 90, py0 + 12, W // 2 + 90, py0 + 40], radius=14, fill=(30, 26, 24, 255))
        # app header
        d.rounded_rectangle([sx0, sy0, sx1, sy0 + 118], radius=52, fill=(234, 88, 12, 255))
        d.rectangle([sx0, sy0 + 66, sx1, sy0 + 118], fill=(234, 88, 12, 255))
        d.text((W // 2, sy0 + 62), title, font=font(FB, 46), fill=(255, 255, 255), anchor="mm")

    def menu_rows(d, chosen, t, lt):
        y = sy0 + 170
        for i, (name, col) in enumerate(MENU):
            k = ease((lt - i * 0.16) / 0.35)
            if k <= 0:
                y += 128; continue
            xoff = int((1 - k) * 90)
            sel = i in chosen
            d.rounded_rectangle([sx0 + 34 + xoff, y, sx1 - 34 + xoff, y + 104], radius=28,
                                fill=(255, 237, 213, 255) if sel else (255, 255, 255, 255),
                                outline=accent + (255,) if sel else (232, 220, 205, 255),
                                width=4 if sel else 2)
            d.ellipse([sx0 + 62 + xoff, y + 24, sx0 + 118 + xoff, y + 80], fill=col + (255,))
            d.text((sx0 + 138 + xoff, y + 52), name, font=font(FB, 33), fill=ink, anchor="lm")
            bx, by = sx1 - 92 + xoff, y + 52
            if sel:
                d.ellipse([bx - 30, by - 30, bx + 30, by + 30], fill=(22, 163, 74, 255))
                d.line([bx - 14, by, bx - 4, by + 12, bx + 16, by - 13], fill=(255, 255, 255), width=7, joint="curve")
            else:
                d.ellipse([bx - 30, by - 30, bx + 30, by + 30], outline=accent + (255,), width=4)
                d.line([bx - 13, by, bx + 13, by], fill=accent, width=6)
                d.line([bx, by - 13, bx, by + 13], fill=accent, width=6)
            y += 128
        return y

    bg2 = Image.new("RGB", (W, H), (255, 243, 226))
    bd = ImageDraw.Draw(bg2, "RGBA")
    for y in range(0, H, 4):
        k = y / H
        bd.line([(0, y), (W, y)], fill=(255 - int(14 * k), 243 - int(26 * k), 226 - int(40 * k)))
    for (cx, cy, r, col) in [(120, 260, 190, (251, 191, 36, 70)), (980, 520, 230, (251, 146, 60, 60)),
                             (90, 1300, 210, (244, 114, 182, 50)), (1000, 1560, 200, (52, 211, 153, 55))]:
        bd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col)

    def frame(t):
        si, seg = seg_at(segs, t)
        lt = t - seg["start"]
        img = bg2.copy()
        d = ImageDraw.Draw(img, "RGBA")
        d.text((W // 2, 110), "RAMTECH LABS", font=font(FB, 72), fill=ink, anchor="mm")
        d.text((W // 2, 182), "CAFE QR ORDERING — ASAL DEMO", font=font(FB, 42),
               fill=(194, 65, 12), anchor="mm")
        # phone halka sa upar-neeche (jeevant lage)
        bob = int(8 * math.sin(t * 1.6))
        d.save = None
        # (bob ko geometry mein jodne ke bajaye poora phone layer alag banate hain)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        pd = ImageDraw.Draw(layer, "RGBA")
        if si == 0:
            phone_base(pd, "Ram Cafe — Menu")
            menu_rows(pd, [], t, lt + 1.2)
            # QR badge corner par
            k = back(lt / 0.5)
            if k > 0.05:
                s = int(120 * k)
                bx, by = sx1 - 150, sy1 - 190
                pd.rounded_rectangle([bx - s // 2 - 18, by - s // 2 - 18, bx + s // 2 + 18, by + s // 2 + 18],
                                     radius=30, fill=(255, 255, 255, 255), outline=accent + (255,), width=5)
                draw_icon(pd, "qr", bx, by, s // 2, ink + (255,))
            pd.text((W // 2, sy1 - 58), "Table se order, bina waiter",
                    font=font(FB, 34), fill=(120, 90, 60), anchor="mm")
        elif si == 1:
            phone_base(pd, "QR Scan Karo")
            # bada QR + scan line
            cx, cy, s = W // 2, sy0 + 470, 230
            pd.rounded_rectangle([cx - s - 40, cy - s - 40, cx + s + 40, cy + s + 40],
                                 radius=44, fill=(255, 255, 255, 255), outline=(232, 220, 205, 255), width=3)
            draw_icon(pd, "qr", cx, cy, s, ink + (255,))
            # kone ke bracket
            L = 90
            for dx, dy in [(-1, -1), (1, -1), (-1, 1), (1, 1)]:
                x, y = cx + dx * (s + 70), cy + dy * (s + 70)
                pd.line([x, y - dy * L, x, y, x - dx * L, y], fill=accent, width=14, joint="curve")
            scan_y = cy - s + (2 * s) * (0.5 + 0.5 * math.sin(t * 2.6))
            pd.line([cx - s - 30, scan_y, cx + s + 30, scan_y], fill=(22, 163, 74, 230), width=8)
            pd.text((W // 2, cy + s + 150), "Table par rakha QR", font=font(FB, 44), fill=ink, anchor="mm")
            pd.text((W // 2, cy + s + 216), "scan karte hi menu khula",
                    font=font(FR, 38), fill=(120, 90, 60), anchor="mm")
        elif si == 2:
            phone_base(pd, "Ram Cafe — Menu")
            n_chosen = 0
            for j, at in enumerate((0.9, 1.7, 2.5)):
                if lt > at: n_chosen = j + 1
            chosen = [1, 2, 4][:n_chosen]
            y = menu_rows(pd, chosen, t, lt + 1.0)
            # order button
            by0 = sy1 - 170
            press = 1.0
            if n_chosen == 3:
                press = 1 - 0.35 * math.exp(-((lt - 3.3) ** 2) / 0.04)
            col = (22, 163, 74) if n_chosen == 3 else (210, 195, 180)
            pd.rounded_rectangle([sx0 + 40, by0, sx1 - 40, by0 + 104], radius=52,
                                 fill=tuple(int(c * press) for c in col) + (255,))
            label = "Order Karo" if n_chosen < 3 else "Order Bhej Diya!"
            pd.text((W // 2, by0 + 52), label, font=font(FB, 48), fill=(255, 255, 255), anchor="mm")
        elif si == 3:
            phone_base(pd, "Counter Panel")
            # naya order card slide-in
            k = ease(lt / 0.6)
            y0 = sy0 + 170 - int((1 - k) * 160)
            pd.rounded_rectangle([sx0 + 34, y0, sx1 - 34, y0 + 380], radius=32,
                                 fill=(255, 255, 255, 255), outline=accent + (255,), width=5)
            pd.rounded_rectangle([sx0 + 34, y0, sx1 - 34, y0 + 84], radius=32, fill=(255, 237, 213, 255))
            pd.rectangle([sx0 + 34, y0 + 44, sx1 - 34, y0 + 84], fill=(255, 237, 213, 255))
            pd.text((sx0 + 70, y0 + 44), "Naya Order — Table", font=font(FB, 37), fill=ink, anchor="lm")
            pulse = 0.6 + 0.4 * math.sin(t * 6)
            pd.ellipse([sx1 - 104, y0 + 26, sx1 - 68, y0 + 62], fill=(220, 38, 38, int(255 * pulse)))
            items = ["Cold Coffee", "Veg Burger", "French Fries"]
            for i, it in enumerate(items):
                yy = y0 + 140 + i * 76
                kk = ease((lt - 0.5 - i * 0.35) / 0.35)
                if kk > 0:
                    pd.ellipse([sx0 + 78, yy - 10, sx0 + 98, yy + 10], fill=accent + (int(255 * kk),))
                    pd.text((sx0 + 126, yy), it, font=font(FB, 44),
                            fill=ink + (int(255 * kk),), anchor="lm")
            # kitchen tak teer
            kk = ease((lt - 1.8) / 0.6)
            if kk > 0:
                ay = y0 + 470
                pd.line([W // 2, ay, W // 2, ay + int(90 * kk)], fill=(22, 163, 74), width=12)
                if kk > 0.8:
                    pd.polygon([(W // 2 - 30, ay + 78), (W // 2 + 30, ay + 78), (W // 2, ay + 128)],
                               fill=(22, 163, 74, 255))
                pd.rounded_rectangle([sx0 + 90, ay + 150, sx1 - 90, ay + 254], radius=32,
                                     fill=(22, 163, 74, int(255 * kk)))
                pd.text((W // 2, ay + 202), "Kitchen ko mil gaya!", font=font(FB, 42),
                        fill=(255, 255, 255, int(255 * kk)), anchor="mm")
        elif si == 4:
            phone_base(pd, "Bill Taiyaar")
            # receipt print hoti hui
            k = ease(lt / 1.4)
            rx0, rx1 = sx0 + 70, sx1 - 70
            ry0 = sy0 + 180
            rh = int(640 * k)
            if rh > 60:
                pd.rounded_rectangle([rx0, ry0, rx1, ry0 + rh], radius=18,
                                     fill=(255, 255, 255, 255), outline=(232, 220, 205, 255), width=3)
                pd.text((W // 2, ry0 + 62), "RAM CAFE", font=font(FB, 48), fill=ink, anchor="mm")
                pd.line([rx0 + 40, ry0 + 116, rx1 - 40, ry0 + 116], fill=(200, 180, 160), width=3)
                rows = ["Cold Coffee", "Veg Burger", "French Fries"]
                for i, r in enumerate(rows):
                    yy = ry0 + 180 + i * 82
                    if yy < ry0 + rh - 90:
                        pd.text((rx0 + 48, yy), r, font=font(FR, 42), fill=ink, anchor="lm")
                        pd.line([rx0 + 48, yy + 34, rx1 - 48, yy + 34], fill=(238, 228, 214), width=2)
                if rh > 560:
                    pd.line([rx0 + 40, ry0 + 452, rx1 - 40, ry0 + 452], fill=(200, 180, 160), width=3)
                    pd.text((W // 2, ry0 + 516), "Hisaab saaf!", font=font(FB, 50),
                            fill=(22, 163, 74), anchor="mm")
                    pd.text((W // 2, ry0 + 584), "galti ki gunjaish kam",
                            font=font(FR, 38), fill=(120, 90, 60), anchor="mm")
        else:
            phone_base(pd, "RamTech Labs")
            draw_icon(pd, "qr", W // 2, sy0 + 330, 130, accent + (255,))
            pd.text((W // 2, sy0 + 560), "Aisa system", font=font(FB, 62), fill=ink, anchor="mm")
            pd.text((W // 2, sy0 + 644), "aapke cafe / dukaan ke liye", font=font(FR, 36),
                    fill=(120, 90, 60), anchor="mm")
            k = back((lt - 0.5) / 0.55)
            if k > 0.05:
                bw, bh = int(470 * k), int(150 * k)
                bx, by = W // 2 - bw // 2, sy0 + 760 - bh // 2
                pd.rounded_rectangle([bx, by, bx + bw, by + bh], radius=44,
                                     fill=(234, 88, 12, 255))
                if k > 0.85:
                    pd.text((W // 2, sy0 + 760), "Comment DEMO", font=font(FB, 58),
                            fill=(255, 255, 255), anchor="mm")
            pd.text((W // 2, sy1 - 90), "RamTech Labs — Gonda, UP",
                    font=font(FB, 38), fill=(120, 90, 60), anchor="mm")
        img.paste(Image.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, 0)), layer),
                  (0, bob), layer)
        d = ImageDraw.Draw(img, "RGBA")
        # step dots
        for i in range(len(segs)):
            dx = W / 2 + (i - (len(segs) - 1) / 2) * 48
            r = 12 if i == si else 8
            d.ellipse([dx - r, 1496 - r, dx + r, 1496 + r],
                      fill=(234, 88, 12, 255) if i == si else (190, 165, 140, 200))
        d.text((W // 2, 1448), f"Step {si + 1} / {len(segs)}", font=font(FB, 36),
               fill=(150, 110, 75), anchor="mm")
        draw_caption(d, seg, t, (251, 191, 36), y_base=1700)
        return img
    return render("demo", segs, total, mix, frame, "ramtech_demo.mp4")

if __name__ == "__main__":
    import sys
    which = sys.argv[1] if len(sys.argv) > 1 else "both"
    if which in ("both", "tech"):
        reel1()
    if which in ("both", "demo"):
        reel2()
