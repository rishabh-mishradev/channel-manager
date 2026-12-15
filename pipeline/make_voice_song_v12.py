#!/usr/bin/env python3
"""Gaana-reel V10 — Rishabh ki dusri awaaz, system se sudhaari hui.
Sudhaar (Rishabh feedback):
- ASAL autotune: sur naap kar F-minor scale ke sabse qareebi sur par
  kheenchna (strength 90%, tez retune ~35ms) — sunai dene wala sudhaar.
  Phase-vocoder pitch-shift chunkon mein, crossfade ke saath.
- Instrument SAAF sunai de: piano arpeggio + chord, harmonium pad,
  strings, bass, halki kick/shaker. Ducking sirf 30% (pehle 62% tha,
  isiliye instrument dab gaya tha). Intro mein piano pehle sunega.
- Visual bilkul NAYE photo, har shot alag, purani photo ek bhi nahi:
  beach par haath thaame jodi (silhouette), Kerala dusk, saree-qila,
  chai dil, monsoon khidki, Thar khaali sunset, barf-chaand raat, diye.
  (Openverse/Wikimedia/Flickr CC stock, personal photo nahi.)
Output: output/system_v12/
"""
import os as _os_guard
from legacy_guard import require_legacy_optin as _require_legacy_optin
_require_legacy_optin(_os_guard.path.basename(__file__))
import os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter

W, H, FPS, SR = 1080, 1920, 24, 44100
import legacy_paths as lp
BASE = lp.output_dir("system_v12")
ASSETS = os.path.join(BASE, "assets")
VOICE_SRC = lp.voice_src()
LAT_B = lp.font_path("DejaVuSans-Bold.ttf")
os.makedirs(os.path.join(BASE, "frames"), exist_ok=True)
def clamp(v, a=0., b=1.): return max(a, min(b, v))
def ease(t): t = clamp(t); return t * t * (3 - 2 * t)

SHIFT = -0.25
LINES = [
 ("Tenu main yaad rakhta hu",        1.55, 4.72),
 ("Apni hi baho mein",               5.58, 8.45),
 ("Har pal yahi lagta tha hame",      9.70, 13.45),
 ("Kabhi nahi juda honge",          14.05, 18.20),
 ("Par ye nahi pata tha hame",       18.45, 21.70),
 ("Alag hona kismat mein hai",       22.15, 26.20),
 ("Tenu main yaad rakhta hu",        26.95, 30.20),
 ("Apni hi baho mein",               30.70, 33.90),
]
SHOTS = ["shot8_hands.jpg",    # beach, haath thaame jodi silhouette
         "shot_kerala.jpg",    # Kerala dusk, naav
         "shot1_saree_fort.jpg",  # saree, qile ki gali
         "shot5_chai.jpg",     # chai par dil
         "shot4_monsoon.jpg",  # monsoon khidki
         "alt_thar.jpg",       # khaali Thar sunset (alag hona)
         "shot7_moon.jpg",     # barf aur raat ki roshni
         "shot3_diya.jpg"]     # diye
TOTAL = 35.2

def read_wav(p):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", p, "-f", "f32le",
                                   "-ar", str(SR), "-ac", "1", "-"])
    return np.frombuffer(raw, dtype=np.float32).astype(np.float64)
def write_wav(p, x, ch=1):
    pr = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(SR),
                           "-ac", str(ch), "-i", "-",
                           "-c:a", "pcm_s16le", p], stdin=subprocess.PIPE)
    pr.stdin.write(np.clip(x, -1, 1).astype(np.float32).tobytes())
    pr.stdin.close(); pr.wait()

# ---------- 1) Awaaz repair — phatna JAD se ----------
# Jaanch: phatna original voice note mein hi tha (9.75s, 14s, 15.25s,
# 24.0-24.45s, 31s par mic phata, sample jump 0.97 tak). Purana chunk
# phase-vocoder autotune + afftdn + gate use aur badha raha tha.
# V12: (a) crackle wale hisse pehchan kar median+lowpass se repair,
# (b) afftdn/gate/saturation bilkul nahi, (c) sur sudhaar rubberband se
# har line par ek halka shift, line ke beech khamoshi mein crossfade.
from scipy.signal import medfilt, butter, sosfiltfilt
raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", VOICE_SRC,
                               "-f", "f32le", "-ar", str(SR), "-ac", "1", "-"])
voice = np.frombuffer(raw, dtype=np.float32).astype(np.float64)[int(1.25*SR):]
def astats(name, y):
    d = np.abs(np.diff(y))
    print(f"{name}: peak={np.abs(y).max():.3f} rms={np.sqrt((y**2).mean()):.4f} "
          f"maxdiff={d.max():.4f} diff>0.1:{int((d>0.1).sum())} diff>0.2:{int((d>0.2).sum())}", flush=True)
    return d
astats("asal voice note (trimmed)", voice)
sos_lp = butter(4, 1400, btype="low", fs=SR, output="sos")
repair = 0.65 * sosfiltfilt(sos_lp, voice) + 0.35 * medfilt(voice, 5)
win = int(0.01 * SR); mask = np.zeros(len(voice))
for i in range(len(voice) // win):
    seg = voice[i*win:(i+1)*win]
    if np.abs(np.diff(seg)).max() > 0.14 and np.sqrt((seg**2).mean()) > 0.02:
        mask[i*win:(i+1)*win] = 1
k = int(0.03 * SR)
mask = (np.convolve(mask, np.ones(2*k+1), mode="same") > 0).astype(float)
ek = int(0.015 * SR)
mask = np.clip(np.convolve(mask, np.ones(ek)/ek, mode="same") * 1.4, 0, 1)
print(f"crackle repair coverage {100*(mask>0.5).mean():.2f}% samples", flush=True)
voice = voice * (1 - mask) + repair * mask
voice = sosfiltfilt(butter(2, 8000, btype="low", fs=SR, output="sos"), voice)
voice = sosfiltfilt(butter(2, 70, btype="high", fs=SR, output="sos"), voice)
astats("repair ke baad", voice)
write_wav(os.path.join(ASSETS, "voice_dry.wav"), voice)

# ---------- 2) Halka sur sudhaar — rubberband, har line ek shift ----------
# Naapa gaya per-line median correction (cents, F-minor): halka hi hai,
# isiliye awaaz natural rahegi, phatna paida hi nahi hoga.
LINE_CORR_CENTS = [-20, 1, -4, 1, 0, 22, 14, 17]
bounds = [0.0] + [((LINES[i][2] + LINES[i+1][1]) / 2) - 1.25 for i in range(len(LINES)-1)] + [len(voice)/SR]
tuned = np.zeros_like(voice); wacc = np.zeros_like(voice)
xf = int(0.12 * SR)
for li, cents in enumerate(LINE_CORR_CENTS):
    a = int(bounds[li] * SR); b = int(bounds[li+1] * SR)
    a2 = max(0, a - xf); b2 = min(len(voice), b + xf)
    seg = voice[a2:b2]
    if abs(cents) >= 3:
        seg_wav = os.path.join(ASSETS, f"_line{li}.wav")
        out_wav = os.path.join(ASSETS, f"_line{li}_rb.wav")
        write_wav(seg_wav, seg)
        ratio = 2 ** (cents / 1200)
        subprocess.check_call(["ffmpeg", "-y", "-v", "error", "-i", seg_wav,
                               "-af", f"rubberband=pitch={ratio:.6f}:formant=preserved",
                               "-ar", str(SR), "-ac", "1", out_wav])
        shifted = read_wav(out_wav)
        # rubberband length lagbhag wahi rakhta hai; barabar karo
        if len(shifted) >= len(seg): shifted = shifted[:len(seg)]
        else: shifted = np.pad(shifted, (0, len(seg) - len(shifted)))
        os.remove(seg_wav); os.remove(out_wav)
    else:
        shifted = seg.copy()
    w = np.ones(len(seg))
    if li > 0: w[:xf] = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, xf))
    if li < len(LINE_CORR_CENTS) - 1: w[-xf:] = 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, xf))
    tuned[a2:b2] += shifted * w; wacc[a2:b2] += w
tuned = np.where(wacc > 0.05, tuned / np.maximum(wacc, 0.05), voice)
astats("rubberband sur sudhaar ke baad", tuned)
# halki EQ + naram compressor, phir peak seema — zor wala kuch nahi
tmp_in = os.path.join(ASSETS, "_tuned_in.wav"); tmp_out = os.path.join(ASSETS, "_tuned_out.wav")
write_wav(tmp_in, tuned)
subprocess.check_call(["ffmpeg", "-y", "-v", "error", "-i", tmp_in, "-af",
    "equalizer=f=3200:t=q:w=1:g=1.6,equalizer=f=220:t=q:w=1:g=-1.0,"
    "acompressor=threshold=-18dB:ratio=2.2:attack=8:release=200:makeup=1.5,"
    "alimiter=limit=0.89", "-ar", str(SR), "-ac", "1", tmp_out])
tuned = read_wav(tmp_out); os.remove(tmp_in); os.remove(tmp_out)
if len(tuned) > len(voice): tuned = tuned[:len(voice)]
astats("final voice", tuned)
write_wav(os.path.join(ASSETS, "voice_autotuned.wav"), tuned)

# ---------- 3) Instrument — saaf sunai de ----------
N = int(TOTAL * SR)
vstart = int(1.0 * SR); vend = min(N, vstart + len(tuned)); vlen = vend - vstart
mix = np.zeros((N, 2))
dry = tuned[:vlen] * 0.92
mix[vstart:vend, 0] += dry; mix[vstart:vend, 1] += dry
rng = np.random.default_rng(7); ir_len = int(1.9 * SR)
for ch in range(2):
    ir = rng.standard_normal(ir_len) * np.exp(-np.arange(ir_len) / (0.42 * SR))
    ir = np.convolve(ir, np.ones(90) / 90, mode="same")
    ir /= np.max(np.abs(ir))
    size = 1 << int(np.ceil(np.log2(vlen + ir_len)))
    wet = np.fft.irfft(np.fft.rfft(dry, size) * np.fft.rfft(ir, size), size)[:vlen + ir_len]
    wet *= (np.sqrt(np.mean(dry**2)) / (np.sqrt(np.mean(wet**2)) + 1e-9))
    a = vstart + int(0.035 * SR); b = min(N, a + len(wet))
    mix[a:b, ch] += wet[:b-a] * 0.14
for ch, ms in [(0, 12), (1, 19)]:
    d = int(ms / 1000 * SR); a = vstart + d; b = min(N, a + vlen)
    mix[a:b, ch] += dry[:b-a] * 0.08

chords = [(87.31, [174.61, 207.65, 261.63, 349.23]),    # Fm
          (69.30, [138.59, 174.61, 207.65, 277.18]),    # Db
          (103.83, [207.65, 261.63, 311.13, 415.30]),   # Ab
          (77.78, [155.56, 196.00, 233.08, 311.13])]    # Eb
music = np.zeros((N, 2)); bar = 4.4; t = 0.0; ci = 0
while t < TOTAL:
    bass, notes = chords[ci % 4]
    a = int(t * SR); b = min(N, a + int(bar * SR))
    if a < N:
        tt = np.arange(b - a) / SR
        benv = np.minimum(1, tt / 0.10) * np.exp(-tt * 0.40)
        for ch in range(2):
            music[a:b, ch] += 0.17 * np.sin(2*np.pi*bass*tt) * benv
            music[a:b, ch] += 0.05 * np.sin(2*np.pi*bass*1.5*tt) * benv
        # harmonium pad: reed jaisi harmonics, saaf sunai de
        for f in notes[:3]:
            for ch, det in [(0, 0.9985), (1, 1.0015)]:
                reed = (np.sin(2*np.pi*f*det*tt) + 0.45*np.sin(2*np.pi*f*2*det*tt)
                        + 0.18*np.sin(2*np.pi*f*3*det*tt))
                music[a:b, ch] += 0.030 * reed * np.minimum(1, tt/0.6) * np.exp(-tt*0.22)
        # strings upar
        for f in notes[1:]:
            for ch, det in [(0, 0.997), (1, 1.003)]:
                music[a:b, ch] += 0.016 * np.sin(2*np.pi*f*2*det*tt) * np.minimum(1, tt/1.0) * np.exp(-tt*0.25)
    # piano: chord stab bar ki shuruaat par + arpeggio
    for j, f in enumerate(notes):
        st = t + 0.02; a = int(st * SR); b = min(N, a + int(2.2 * SR))
        if a >= N: break
        tt = np.arange(b - a) / SR
        tone = (np.sin(2*np.pi*f*tt) + 0.35*np.sin(2*np.pi*f*2*tt)
                + 0.12*np.sin(2*np.pi*f*3*tt)) * np.exp(-tt * 1.25)
        music[a:b, 0] += 0.11 * tone; music[a:b, 1] += 0.11 * tone
    seq = [0, 1, 2, 3, 2, 1, 2, 3]
    for j, ni in enumerate(seq):
        st = t + 0.14 + j * 0.55; a = int(st * SR); b = min(N, a + int(2.0 * SR))
        if a >= N: break
        tt = np.arange(b - a) / SR; f = notes[ni] * (2 if j in (3, 7) else 1)
        tone = (np.sin(2*np.pi*f*tt) + 0.32*np.sin(2*np.pi*f*2*tt)
                + 0.10*np.sin(2*np.pi*f*3*tt)) * np.exp(-tt * 1.35)
        pan = 0.30 + 0.4 * (j % 2)
        music[a:b, 0] += 0.17 * tone * (1 - pan)
        music[a:b, 1] += 0.17 * tone * pan
    # halki kick 1 aur 3 par, shaker har 8th par
    for beat in range(8):
        st = t + beat * (bar / 8); a = int(st * SR)
        if a >= N: break
        if beat % 4 == 0:
            b = min(N, a + int(0.22 * SR)); tt = np.arange(b - a) / SR
            kick = np.sin(2*np.pi*(95*np.exp(-tt*14)+42)*tt) * np.exp(-tt*11)
            music[a:b, 0] += 0.13 * kick; music[a:b, 1] += 0.13 * kick
    t += bar; ci += 1
# ducking sirf 30% — instrument dabega nahi, sunai dega
venv = np.zeros(N); venv[vstart:vend] = np.abs(dry)
win = int(0.28 * SR); venv = np.convolve(venv, np.ones(win)/win, mode="same")
duck = 1.0 - 0.30 * np.clip(venv * 7, 0, 1)
music *= duck[:, None] * 0.82
fade = int(0.8 * SR)
music[:fade] *= np.linspace(0, 1, fade)[:, None]
music[-fade:] *= np.linspace(1, 0, fade)[:, None]
def rms_db(x): return 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9)
print(f"music RMS {rms_db(music):.1f} dB, voice RMS {rms_db(dry):.1f} dB, "
      f"intro music RMS {rms_db(music[:SR]):.1f} dB", flush=True)
mix += music
fo = int(1.1 * SR); mix[-fo:] *= np.linspace(1, 0.12, fo)[:, None]
mix *= 0.89 / np.max(np.abs(mix))  # true-peak suraksha, saturation nahi
print(f"mix peak {np.max(np.abs(mix)):.3f} clip {int(np.sum(np.abs(mix)>0.99))} maxdiff {np.max(np.abs(np.diff(mix,axis=0))):.3f}", flush=True)
mix_wav = os.path.join(ASSETS, "song_v12_mix.wav")
write_wav(mix_wav, mix, ch=2)
print("mix taiyaar", mix_wav, flush=True)

# ---------- 4) Visual — naye photo, har shot alag ----------
def load_shot(name):
    im = Image.open(os.path.join(ASSETS, name)).convert("RGB")
    im = ImageEnhance.Color(im).enhance(1.08)
    im = ImageEnhance.Contrast(im).enhance(1.06)
    im = ImageEnhance.Brightness(im).enhance(0.92)
    return im.filter(ImageFilter.UnsharpMask(radius=2, percent=80, threshold=2))
IMGS = [load_shot(s) for s in SHOTS]
starts = [s + SHIFT for _, s, _ in LINES]
_yy = np.linspace(0, 1, H)[:, None]
_alpha = np.clip((_yy - 0.52) / 0.48, 0, 1) ** 1.4 * 205
_top = np.clip((0.13 - _yy) / 0.13, 0, 1) * 110
SHADE = Image.fromarray(np.repeat(np.maximum(_alpha, _top).astype(np.uint8), W, axis=1), "L")
BLACK = Image.new("RGB", (W, H), (6, 5, 10))
def ken(im, prog, idx):
    # poora photo blurred fill ke upar, crop se chehra/mahaul na kate
    scale = max(W / im.width, H / im.height)
    bg = im.resize((int(im.width*scale)+2, int(im.height*scale)+2), Image.LANCZOS)
    x = (bg.width - W)//2; y = (bg.height - H)//2
    bg = bg.crop((x, y, x+W, y+H)).filter(ImageFilter.GaussianBlur(28))
    bg = ImageEnhance.Brightness(bg).enhance(0.55)
    zoom = 1.0 + 0.04 * prog
    fw = int(W * zoom); fh = int(fw * im.height / im.width)
    if fh > int(H * 0.86):
        fh = int(H * 0.86); fw = int(fh * im.width / im.height)
    fg = im.resize((fw, fh), Image.LANCZOS)
    px = (W - fw)//2 + int((prog - 0.5) * 24 * (1 if idx % 2 == 0 else -1))
    py = int(H * 0.40) - fh//2
    bg.paste(fg, (px, py))
    return bg
_ken_cache={}
def ken_cached(idx,prog):
    key=(idx,round(prog*24))
    if key not in _ken_cache:
        _ken_cache[key]=ken(IMGS[idx],key[1]/24,idx)
    return _ken_cache[key].copy()
def bg_at(t):
    idx = 0
    for i, s in enumerate(starts):
        if t >= s - 0.9: idx = i
    seg_start = (starts[idx] - 0.9) if idx > 0 else 0.0
    seg_end = (starts[idx+1] - 0.9) if idx < len(starts)-1 else TOTAL
    prog = clamp((t - seg_start) / max(0.1, seg_end - seg_start))
    fr = ken_cached(idx, prog)
    if idx > 0 and t < starts[idx] + 0.4:
        prev = ken_cached(idx-1, 1.0)
        fr = Image.blend(prev, fr, ease(clamp((t - (starts[idx] - 0.9)) / 1.3)))
    return fr
def frame(t):
    fr = Image.composite(BLACK, bg_at(t), SHADE)
    d = ImageDraw.Draw(fr, "RGBA")
    if t < 2.6:
        a = int(255 * ease(clamp(t/0.6)) * (1 - ease(clamp((t-1.9)/0.7))))
        f = ImageFont.truetype(LAT_B, 58); txt = "Tenu Main Yaad Rakhta Hu"
        tw = d.textlength(txt, font=f)
        d.text(((W-tw)/2, 260), txt, font=f, fill=(255, 240, 210, a),
               stroke_width=2, stroke_fill=(0, 0, 0, int(a*0.85)))
    for mi, (line, s0, e0) in enumerate(LINES):
        s, e = s0 + SHIFT, e0 + SHIFT
        hold = (starts[mi+1] - 0.5) if mi < len(LINES)-1 else TOTAL - 0.5
        if not (s - 0.15 <= t <= hold): continue
        fade = ease(clamp((t-(s-0.15))/0.4)) * (1 - ease(clamp((t-(hold-0.5))/0.5)))
        words = line.split(); size = 68
        while size > 40:
            f = ImageFont.truetype(LAT_B, size)
            if d.textlength(line, font=f) <= 960: break
            size -= 2
        widths = [d.textlength(w, font=f) for w in words]; gap = 24
        wts = [max(2, len(w)) for w in words]; wtime = []; acc = 0.0
        for wt in wts:
            wtime.append((s + (e-s)*acc/sum(wts), s + (e-s)*(acc+wt)/sum(wts))); acc += wt
        shown = []
        for wi, (ws, we) in enumerate(wtime):
            a = clamp((t - ws) / max(0.15, we - ws))
            if a > 0: shown.append((wi, a))
        if shown:
            tot = sum(widths[wi] for wi, _ in shown) + gap * (len(shown) - 1)
            x = (W - tot) / 2; y = 1420
            for wi, a in shown:
                col = (255, 214, 110) if a < 1 else (255, 248, 230)
                alpha = int(255 * fade * (0.35 + 0.65 * a))
                d.text((x, y), words[wi], font=f, fill=col + (alpha,),
                       stroke_width=2, stroke_fill=(0, 0, 0, int(alpha*0.9)))
                x += widths[wi] + gap
        break
    fb = ImageFont.truetype(LAT_B, 42); tw = d.textlength("@snapbakchod", font=fb)
    d.text(((W-tw)/2, H-96), "@snapbakchod", font=fb, fill=(255, 255, 255, 215),
           stroke_width=2, stroke_fill=(0, 0, 0, 200))
    return fr

def render(name, crf):
    out = os.path.join(BASE, name)
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", mix_wav,
           "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-profile:v", "high",
           "-pix_fmt", "yuv420p", "-vf", "scale=in_range=pc:out_range=tv,format=yuv420p",
           "-color_range", "tv", "-color_primaries", "bt709", "-color_trc", "bt709",
           "-colorspace", "bt709", "-r", str(FPS), "-crf", crf, "-preset", "medium",
           "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-ac", "2",
           "-t", f"{TOTAL:.3f}", "-movflags", "+faststart", out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    nfr = int(TOTAL * FPS)
    for fi in range(nfr):
        proc.stdin.write(frame(fi / FPS).tobytes())
        if fi % 240 == 0: print(f"frame {fi}/{nfr}", flush=True)
    proc.stdin.close()
    if proc.wait() != 0: sys.exit("ffmpeg fail")
    print(f"OK {out} {os.path.getsize(out)/1048576:.2f} MB {TOTAL:.1f}s", flush=True)
    return out

if __name__ == "__main__":
    render("snapbakchod_tenu_yaad_v12.mp4", "18")
