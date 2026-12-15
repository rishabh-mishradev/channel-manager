#!/usr/bin/env python3
"""
Shayari V7 — V6 ki galtiyon ka ilaaj.
V6 galti: misra 11 tukdon mein toda, radif "maine" alag se -38% speed/-11Hz
pitch par kheench kar bola -> irritating, ajeeb. Upar se echo + pad dhun.
V7 niyam (research: taht-ul-lafz, Faraz wala restraint):
- Poora misra EK saans mein, jaise asal insaan bolta hai. Tukde bilkul nahi.
- Radif normal — line ke andar hi, koi alag zor nahi.
- Rate sirf -8%, pitch 0 — natural awaaz, zor-zabardasti nahi.
- Rukna sirf misron ke beech (~0.75s) aur sheron ke beech (~1.25s).
- Koi echo nahi, koi background music nahi — sirf saaf awaaz, sar-sar zero.
- Awaaz ur-IN-Salman (Urdu lehja), Urdu script se (Devanagari par fail hota hai).
- Visual: peeche mahaul picture, ek hi line, shabd awaaz ke saath badhta hai.
Output: output/system_v7/
"""
import os as _os_guard
from legacy_guard import require_legacy_optin as _require_legacy_optin
_require_legacy_optin(_os_guard.path.basename(__file__))
import os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

W, H, FPS, SR = 1080, 1920, 24, 44100
BASE = os.path.expanduser("~/workspace/management_app/output/system_v7")
ASSETS = os.path.join(BASE, "assets")
V5A = os.path.expanduser("~/workspace/management_app/output/system_v5/assets")
TUNNEL = os.path.expanduser("~/workspace/management_app/pipeline/edge_tts_tunnel.py")
PY = "/tmp/ttsvenv/bin/python"
SERIF_B = "/usr/share/fonts/truetype/noto/NotoSerifDevanagari-Bold.ttf"
LAT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
os.makedirs(ASSETS, exist_ok=True)
os.makedirs(os.path.join(BASE, "frames"), exist_ok=True)

def clamp(v, a=0.0, b=1.0): return max(a, min(b, v))
def ease(t): t = clamp(t); return t * t * (3 - 2 * t)

# (Devanagari display, Urdu script bolne ke liye, iske baad khamoshi sec)
MISRE = [
    ("रात भर जागकर सपनों को सींचा है मैंने",
     "رات بھر جاگ کر سپنوں کو سینچا ہے میں نے۔", 0.75),
    ("थककर भी हार का नाम नहीं लिया मैंने",
     "تھک کر بھی ہار کا نام نہیں لیا میں نے۔", 1.25),
    ("माँ की दुआएँ साथ हैं हर कदम मेरे",
     "ماں کی دعائیں ساتھ ہیں ہر قدم میرے۔", 0.75),
    ("तभी तो गिरकर भी खुद को संभाला है मैंने",
     "تبھی تو گر کر بھی خود کو سنبھالا ہے میں نے۔", 0.0),
]
BG_IDS = [33940743, 3910587, 8887172, 22893941]
VOICE = "ur-IN-SalmanNeural"
RATE, PITCH = "-8%", "+0Hz"
# saaf awaaz: halka compressor, koi echo nahi
CHAIN = ("aresample=44100,highpass=f=65,"
         "acompressor=threshold=-20dB:ratio=1.8:attack=8:release=180")

def synth(text, out_mp3):
    if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 2000:
        return
    import time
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

phrases = []
voice_parts = []
tcur = 0.8
for mi, (disp, urdu, pause) in enumerate(MISRE):
    mp3 = os.path.join(ASSETS, f"sh7_m{mi}.mp3")
    wav = os.path.join(ASSETS, f"sh7_m{mi}.wav")
    synth(urdu, mp3)
    subprocess.check_call(["ffmpeg", "-y", "-v", "error", "-i", mp3,
                           "-af", CHAIN, "-ar", str(SR), "-ac", "1", wav])
    x = read_wav(wav)
    idx = np.where(np.abs(x) > 0.012)[0]
    if len(idx):
        x = x[max(0, idx[0] - 900): idx[-1] + 1600]
    # kinaron par halka fade, click na aaye
    f = int(0.02 * SR)
    x[:f] *= np.linspace(0, 1, f); x[-f:] *= np.linspace(1, 0, f)
    d = len(x) / SR
    phrases.append(dict(misra=mi, words=disp.split(), start=tcur, dur=d))
    voice_parts.append((tcur, x))
    print(f"misra{mi} @{tcur:.2f} +{d:.2f}s pause {pause} {disp}", flush=True)
    tcur += d + pause
TOTAL = tcur + 2.0
print(f"total {TOTAL:.1f}s", flush=True)

n = int(TOTAL * SR)
mix = np.zeros(n, dtype=np.float32)
for s, x in voice_parts:
    a = int(s * SR); b = min(n, a + len(x))
    mix[a:b] += x[:b - a]
peak = np.max(np.abs(mix))
mix *= 0.88 / peak
shayari_wav = os.path.join(ASSETS, "shayari7_mix.wav")
write_wav(shayari_wav, mix)
# khamoshi noise floor jaanch
s0 = int((phrases[0]["start"] + phrases[0]["dur"] + 0.2) * SR)
segx = mix[s0:s0 + int(0.4 * SR)]
print(f"pause RMS dB: {20*np.log10(np.sqrt(np.mean(segx**2))+1e-9):.1f}", flush=True)

# ---- visual (V6 jaisa mahaul, par text saaf ek line) ----
def load_bg(pid):
    im = Image.open(os.path.join(V5A, f"bg_{pid}.jpg")).convert("RGB")
    im = ImageEnhance.Color(im).enhance(1.06)
    im = ImageEnhance.Brightness(im).enhance(0.78)
    return im
BGS = [load_bg(i) for i in BG_IDS]
misra_start = [p["start"] for p in phrases]

_yy = np.linspace(0, 1, H)[:, None]
_alpha = np.clip((_yy - 0.42) / 0.58, 0, 1) ** 1.35 * 195
_top = np.clip((0.14 - _yy) / 0.14, 0, 1) * 100
SHADE = Image.fromarray(np.repeat(np.maximum(_alpha, _top).astype(np.uint8), W, axis=1), "L")
BLACK = Image.new("RGB", (W, H), (6, 5, 10))
_yx, _xx = np.mgrid[0:H, 0:W]
_r = np.sqrt(((_xx - W/2) / (W*0.72)) ** 2 + ((_yy * H - H*0.46) / (H*0.62)) ** 2)
VIG = Image.fromarray((np.clip(_r - 0.55, 0, 1) ** 1.6 * 150).astype(np.uint8), "L")

def ken_burns(im, prog, idx):
    ratio = W / H
    cw = int(im.height * ratio)
    if cw > im.width: cw = im.width
    ch = int(cw / ratio)
    zoom = 1.0 + 0.05 * prog
    cw2, ch2 = int(cw / zoom), int(ch / zoom)
    cx = 0.5 + (prog - 0.5) * 0.03 * (1 if idx % 2 == 0 else -1)
    x = int(clamp(cx) * (im.width - cw2)); y = int(0.45 * (im.height - ch2))
    return im.crop((x, y, x + cw2, y + ch2)).resize((W, H), Image.LANCZOS)

def bg_at(t):
    idx = 0
    for i, s in enumerate(misra_start):
        if t >= s - 1.0: idx = i
    seg_start = (misra_start[idx] - 1.0) if idx > 0 else 0.0
    seg_end = (misra_start[idx + 1] - 1.0) if idx < 3 else TOTAL
    prog = clamp((t - seg_start) / max(0.1, seg_end - seg_start))
    fr = ken_burns(BGS[idx], prog, idx)
    if idx > 0 and t < misra_start[idx] + 0.3:
        prev = ken_burns(BGS[idx - 1], 1.0, idx - 1)
        fr = Image.blend(prev, fr, ease(clamp((t - (misra_start[idx] - 1.0)) / 1.3)))
    return fr

def frame(t):
    fr = Image.composite(BLACK, bg_at(t), SHADE)
    fr = Image.composite(BLACK, fr, VIG)
    d = ImageDraw.Draw(fr, "RGBA")
    for mi, p in enumerate(phrases):
        s = p["start"]
        hold = (misra_start[mi + 1] - 0.6) if mi < 3 else TOTAL - 0.4
        if not (s - 0.15 <= t <= hold):
            continue
        fade = ease(clamp((t - (s - 0.15)) / 0.4)) * (1 - ease(clamp((t - (hold - 0.5)) / 0.5)))
        words = p["words"]; line = " ".join(words)
        size = 72
        while size > 44:
            f = ImageFont.truetype(SERIF_B, size)
            if d.textlength(line, font=f) <= 960: break
            size -= 2
        widths = [d.textlength(w, font=f) for w in words]
        gap = 28
        # shabd ka samay: misra ki asal duration mein lambai ke hisaab se
        wts = [max(2, len(w)) for w in words]
        wtime, acc = [], 0.0
        for wt in wts:
            wtime.append((s + p["dur"] * acc / sum(wts),
                          s + p["dur"] * (acc + wt) / sum(wts)))
            acc += wt
        shown = []
        for wi, (ws_, we_) in enumerate(wtime):
            a = clamp((t - ws_) / max(0.15, we_ - ws_))
            if a > 0: shown.append((wi, a))
        if shown:
            tot = sum(widths[wi] for wi, _ in shown) + gap * (len(shown) - 1)
            x = (W - tot) / 2; y = 1340
            for wi, a in shown:
                cur = a < 1
                col = (255, 214, 110) if cur else (255, 248, 230)
                alpha = int(255 * fade * (0.35 + 0.65 * a))
                d.text((x, y), words[wi], font=f, fill=col + (alpha,),
                       stroke_width=2, stroke_fill=(0, 0, 0, int(alpha * 0.9)))
                x += widths[wi] + gap
        break
    fb = ImageFont.truetype(LAT_B, 42)
    tw = d.textlength("@snapbakchod", font=fb)
    d.text(((W - tw) / 2, H - 96), "@snapbakchod", font=fb,
           fill=(255, 255, 255, 215), stroke_width=2, stroke_fill=(0, 0, 0, 200))
    return fr

def render():
    out = os.path.join(BASE, "snapbakchod_shayari_v7.mp4")
    cmd = (["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", shayari_wav,
            "-map", "0:v", "-map", "1:a",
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
        if fi % 240 == 0: print(f"frame {fi}/{n}", flush=True)
    proc.stdin.close()
    if proc.wait() != 0: sys.exit("ffmpeg fail")
    print(f"OK {out} {os.path.getsize(out)/1048576:.2f} MB {TOTAL:.1f}s", flush=True)

if __name__ == "__main__":
    render()
