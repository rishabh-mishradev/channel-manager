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
Output: output/system_v11/
"""
import os as _os_guard
from legacy_guard import require_legacy_optin as _require_legacy_optin
_require_legacy_optin(_os_guard.path.basename(__file__))
import os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter

W, H, FPS, SR = 1080, 1920, 24, 44100
BASE = os.path.expanduser("~/workspace/management_app/output/system_v11")
ASSETS = os.path.join(BASE, "assets")
VOICE_SRC = os.path.expanduser("~/workspace/user/files/upload-8a92f3b5.ogg")
LAT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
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

# ---------- 1) Awaaz saaf ----------
clean = os.path.join(ASSETS, "voice_dry.wav")
chain = ("atrim=start=1.25,asetpts=PTS-STARTPTS,"
         "highpass=f=75,afftdn=nf=-30:tn=1,"
         "equalizer=f=220:t=q:w=1:g=-1.5,equalizer=f=900:t=q:w=1.2:g=1.2,"
         "equalizer=f=3200:t=q:w=1:g=2.8,equalizer=f=7500:t=q:w=1:g=1.2,"
         "deesser=i=0.35,"
         "acompressor=threshold=-19dB:ratio=2.6:attack=5:release=170:makeup=2")
subprocess.check_call(["ffmpeg", "-y", "-v", "error", "-i", VOICE_SRC, "-af", chain,
                       "-ar", str(SR), "-ac", "1", clean])
voice = read_wav(clean)
win = int(0.08 * SR)
env = np.convolve(np.abs(voice), np.ones(win) / win, mode="same")
gate = np.clip((env - 0.006) / 0.025, 0.12, 1.0)
gate = np.convolve(gate, np.ones(int(0.05 * SR)) / int(0.05 * SR), mode="same")
voice *= gate
print(f"voice {len(voice)/SR:.1f}s", flush=True)

# ---------- 2) Sur naapo + autotune ----------
def f0_track(x):
    win = int(0.046 * SR); hop = int(0.01 * SR)
    nfr = 1 + (len(x) - win) // hop
    f0 = np.zeros(nfr); conf = np.zeros(nfr); rms = np.zeros(nfr)
    for i in range(nfr):
        seg = x[i*hop:i*hop+win].copy(); seg -= seg.mean()
        rms[i] = np.sqrt(np.mean(seg ** 2))
        if rms[i] < 0.015: continue
        corr = np.correlate(seg, seg, mode="full")[len(seg)-1:]
        if corr[0] <= 0: continue
        corr /= corr[0]
        lo, hi = int(SR/420), int(SR/70)
        lag = lo + int(np.argmax(corr[lo:hi]))
        conf[i] = corr[lag]
        if corr[lag] < 0.5: continue
        a, b, c = corr[lag-1], corr[lag], corr[lag+1]
        shift = 0.5 * (a - c) / (a - 2*b + c + 1e-9)
        f0[i] = SR / (lag + shift)
    return f0, conf, rms, hop

SCALE = {5, 7, 8, 10, 0, 1, 3}  # F minor: F G Ab Bb C Db Eb
def nearest_scale(midi):
    cands = [m for m in range(int(np.floor(midi)) - 2, int(np.ceil(midi)) + 3)
             if m % 12 in SCALE]
    return min(cands, key=lambda m: abs(m - midi))

f0, conf, rms, hop = f0_track(voice)
voiced = f0 > 0
midi = np.where(voiced, 69 + 12 * np.log2(np.maximum(f0, 1) / 440), 0)
# median smoothing (5 frame) sirf voiced par
midi_s = midi.copy()
for i in range(len(midi)):
    seg = midi[max(0, i-2):i+3]; seg = seg[seg > 0]
    if len(seg): midi_s[i] = np.median(seg)
corr_semi = np.zeros(len(midi))
dev_before = []
for i in range(len(midi)):
    if voiced[i]:
        target = nearest_scale(midi_s[i])
        dev_before.append(abs(midi_s[i] - target) * 100)
        corr_semi[i] = np.clip((target - midi_s[i]) * 0.85, -0.8, 0.8)
# tez retune smoothing (tau 35ms) — step sunai de, par jhatka nahi
alpha = 1 - np.exp(-0.01 / 0.060)
corr_smooth = np.zeros_like(corr_semi); acc = 0.0
for i in range(len(corr_semi)):
    goal = corr_semi[i] if voiced[i] else acc  # khamoshi mein wahi rakho
    acc += alpha * (goal - acc)
    corr_smooth[i] = acc
print(f"sur deviation pehle: median {np.median(dev_before):.0f} cents, "
      f"mean {np.mean(dev_before):.0f} cents, voiced frames {voiced.sum()}", flush=True)

def pv_stretch(x, factor):
    N, Hh = 2048, 512
    win = np.hanning(N)
    frames = [np.fft.rfft(x[s:s+N] * win) for s in range(0, max(1, len(x) - N), Hh)]
    S = np.array(frames).T
    nfreq, ntime = S.shape
    out_time = max(2, int(ntime * factor))
    Y = np.zeros((nfreq, out_time), dtype=complex)
    phase_acc = np.angle(S[:, 0]); Y[:, 0] = S[:, 0]
    expected = 2 * np.pi * Hh * np.arange(nfreq) / N
    for t in range(1, out_time):
        pos = t / factor; i = int(np.floor(pos)); frac = pos - i
        if i >= ntime - 1:
            Y[:, t] = np.abs(S[:, -1]) * np.exp(1j * phase_acc); continue
        mag = (1 - frac) * np.abs(S[:, i]) + frac * np.abs(S[:, i+1])
        delta = np.angle(S[:, i+1]) - np.angle(S[:, i]) - expected
        delta -= 2 * np.pi * np.round(delta / (2 * np.pi))
        phase_acc = phase_acc + expected + delta
        Y[:, t] = mag * np.exp(1j * phase_acc)
    y = np.zeros((out_time - 1) * Hh + N); wsum = np.zeros_like(y)
    for t in range(out_time):
        y[t*Hh:t*Hh+N] += np.fft.irfft(Y[:, t], n=N) * win
        wsum[t*Hh:t*Hh+N] += win ** 2
    wsum[wsum < 1e-8] = 1
    return y / wsum

def pitch_shift(x, ratio):
    if abs(ratio - 1) < 0.003: return x.copy()
    stretched = pv_stretch(x, ratio)
    idx = np.clip(np.arange(len(x)) * ratio, 0, len(stretched) - 1)
    return np.interp(idx, np.arange(len(stretched)), stretched)

# chunkon mein autotune, halka crossfade overlap-add (flat window, kinare taper)
tuned = np.zeros_like(voice); wacc = np.zeros_like(voice)
chunk = int(0.24 * SR); step = int(0.06 * SR)
cwin = np.hanning(chunk)
for start in range(0, len(voice), step):
    end = min(len(voice), start + chunk)
    seg = voice[start:end]
    if len(seg) < 4096:
        tuned[start:end] += seg; wacc[start:end] += 1; continue
    mid_frame = min(len(corr_smooth) - 1, int((start + step // 2) / hop))
    lo = max(0, mid_frame - 3); hi = min(len(corr_smooth), mid_frame + 3)
    semi = float(np.median(corr_smooth[lo:hi]))
    ratio = 2 ** (semi / 12)
    shifted = pitch_shift(seg, ratio)
    w = cwin[:len(seg)] if len(seg) == chunk else np.hanning(len(seg))
    tuned[start:end] += shifted * w
    wacc[start:end] += w
safe = wacc > 0.35
tuned[safe] /= wacc[safe]
tuned[~safe] = voice[~safe]
edge = int(0.12 * SR)
ramp = np.linspace(0, 1, edge)
tuned[:edge] = voice[:edge]*(1-ramp) + tuned[:edge]*ramp
tuned[-edge:] = tuned[-edge:]*(1-ramp) + voice[-edge:]*ramp
# declick PEHLE, phir RMS, phir peak ceiling — kram ulta tha toh awaaz dab gayi thi
def declick(x, thr=0.30):
    x = x.copy()
    for _ in range(4):
        bad = np.where(np.abs(np.diff(x)) > thr)[0]
        if len(bad) == 0: break
        for bi in bad:
            a = max(0, bi - 33); b = min(len(x) - 1, bi + 34)
            x[a:b+1] = np.linspace(x[a], x[b], b - a + 1)
    return x
tuned = declick(tuned)
target_rms = np.sqrt(np.mean(voice**2))
for _ in range(3):
    tuned *= target_rms / (np.sqrt(np.mean(tuned**2)) + 1e-9)
    tuned = declick(tuned, thr=0.34)
    pk = np.max(np.abs(tuned))
    if pk > 0.88: tuned *= 0.88 / pk
print(f"autotuned peak {np.max(np.abs(tuned)):.3f} rms {np.sqrt(np.mean(tuned**2)):.3f} "
      f"(asal {target_rms:.3f}) clip {int(np.sum(np.abs(tuned)>0.99))} "
      f"maxdiff {np.max(np.abs(np.diff(tuned))):.3f}", flush=True)
write_wav(os.path.join(ASSETS, "voice_autotuned.wav"), tuned)

f0b, _, _, _ = f0_track(tuned)
vb = f0b > 0
midi_b = 69 + 12 * np.log2(np.maximum(f0b[vb], 1) / 440)
dev_after = [abs(m - nearest_scale(m)) * 100 for m in midi_b]
print(f"sur deviation autotune ke baad: median {np.median(dev_after):.0f} cents, "
      f"mean {np.mean(dev_after):.0f} cents", flush=True)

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
            music[a:b, 0] += 0.20 * kick; music[a:b, 1] += 0.20 * kick
        b = min(N, a + int(0.07 * SR)); tt = np.arange(b - a) / SR
        sh = rng.standard_normal(b - a)
        if len(sh) > 70:
            sh = np.convolve(sh, np.ones(6)/6, mode="same") - np.convolve(sh, np.ones(60)/60, mode="same")
        sh *= np.exp(-tt * 45) * (0.030 if beat % 2 else 0.016)
        music[a:b, 0] += sh; music[a:b, 1] += sh * 0.8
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
mix_wav = os.path.join(ASSETS, "song_v11_mix.wav")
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
    render("snapbakchod_tenu_yaad_v11.mp4", "18")
