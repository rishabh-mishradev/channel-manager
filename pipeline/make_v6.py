#!/usr/bin/env python3
"""
System V6 — do kaam:
1. Shayari V6: research-based delivery.
   - Taht-ul-lafz + tarannum ke beech wala andaaz (mushaira "third voice")
   - Misra saans ke tukdon mein bola jata hai, har tukde ki apni speed/pitch:
     pehla misra uthaan (sawal), doosra giraav (jawab/punch)
   - Misron ke beech ~1.05s khamoshi, sheron ke beech ~1.9s — khamoshi hi punch hai
   - Radif ("मैंने") sabse dheema, sabse gehra, thehra hua
   - Peeche bahut halki saaf pad dhun (-28dB ke aas-paas), awaaz par duck hoti hai,
     khamoshi mein halki ubharti hai. Sar-sar bilkul nahi (sine pad, koi noise nahi)
   - Ek hi line, shabd awaaz ke saath judta hai, beech mein centered
2. FrameWala channel taaza sample: before-after + process + wedding montage + booking hook,
   Hinglish voiceover ke saath.
Output: output/system_v6/
"""
import os as _os_guard
from legacy_guard import require_legacy_optin as _require_legacy_optin
_require_legacy_optin(_os_guard.path.basename(__file__))
import os, subprocess, sys, math
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

W, H, FPS, SR = 1080, 1920, 24, 44100
BASE = os.path.expanduser("~/workspace/management_app/output/system_v6")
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
def duration(p):
    return float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", p]))

def synth(text, out_mp3, rate, pitch, voice="hi-IN-MadhurNeural"):
    if not os.path.exists(out_mp3) or os.path.getsize(out_mp3) < 2000:
        import time
        for attempt in range(5):
            try:
                subprocess.check_call([PY, TUNNEL, text, voice, out_mp3, rate, pitch],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if os.path.getsize(out_mp3) > 2000:
                    break
            except Exception:
                time.sleep(2 + attempt * 2)
        else:
            raise RuntimeError(f"TTS fail: {text}")
    return out_mp3

def to_wav(mp3, wav, chain):
    subprocess.check_call(["ffmpeg", "-y", "-v", "error", "-i", mp3,
                           "-af", chain, "-ar", str(SR), "-ac", "1", wav])
    return wav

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

# ================= SHAYARI V6 =================
# Har misra = saans ke tukde: (text, rate, pitch, tukde ke baad khamoshi sec)
# Pehla misra uthaan, doosra giraav; radif sabse dheema-gehra.
SHER = [
    [("रात भर जागकर,", "-10%", "+0Hz", 0.38),
     ("सपनों को सींचा है,", "-16%", "+4Hz", 0.48),
     ("मैंने।", "-34%", "-3Hz", 1.05)],                      # sher 1, misra 1
    [("थककर भी हार का नाम,", "-14%", "+2Hz", 0.42),
     ("नहीं लिया,", "-22%", "-3Hz", 0.52),
     ("मैंने।", "-36%", "-9Hz", 1.90)],                      # sher 1, misra 2 (punch)
    [("माँ की दुआएँ साथ हैं,", "-12%", "+1Hz", 0.40),
     ("हर कदम मेरे।", "-20%", "+5Hz", 1.05)],               # sher 2, misra 1
    [("तभी तो गिरकर भी,", "-16%", "+2Hz", 0.44),
     ("खुद को संभाला है,", "-24%", "-4Hz", 0.55),
     ("मैंने।", "-38%", "-11Hz", 0.0)],                      # sher 2, misra 2 (haasil)
]
MISRE = ["रात भर जागकर सपनों को सींचा है मैंने",
         "थककर भी हार का नाम नहीं लिया मैंने",
         "माँ की दुआएँ साथ हैं हर कदम मेरे",
         "तभी तो गिरकर भी खुद को संभाला है मैंने"]
BG_IDS = [33940743, 3910587, 8887172, 22893941]

VOICE_CHAIN = ("aresample=44100,highpass=f=70,"
               "acompressor=threshold=-20dB:ratio=2.0:attack=6:release=160,"
               "aecho=0.8:0.28:52:0.13")  # halki mehfil goonj, sar-sar nahi

phrases = []   # dict: misra idx, words, start, dur
tcur = 1.0     # pehla second sirf mahaul, phir awaaz (hook jaldi)
voice_parts = []
for mi, tukde in enumerate(SHER):
    for ti, (text, rate, pitch, pause) in enumerate(tukde):
        mp3 = os.path.join(ASSETS, f"sh6_m{mi}_t{ti}.mp3")
        wav = os.path.join(ASSETS, f"sh6_m{mi}_t{ti}.wav")
        synth(text, mp3, rate, pitch)
        to_wav(mp3, wav, VOICE_CHAIN)
        x = read_wav(wav)
        # kinare ki khamoshi kaato taaki timing pakki rahe
        idx = np.where(np.abs(x) > 0.012)[0]
        if len(idx):
            x = x[max(0, idx[0] - 900): idx[-1] + 1600]
        d = len(x) / SR
        words = text.replace(",", "").replace("।", "").split()
        phrases.append(dict(misra=mi, words=words, start=tcur, dur=d))
        voice_parts.append((tcur, x))
        print(f"misra{mi} tukda{ti} @{tcur:.2f} +{d:.2f} {text}", flush=True)
        tcur += d + pause
TOTAL = tcur + 2.8
print(f"shayari total {TOTAL:.1f}s", flush=True)

# awaaz mix + halki pad dhun (duck ke saath)
n = int(TOTAL * SR)
voice = np.zeros(n, dtype=np.float32)
for s, x in voice_parts:
    a = int(s * SR); b = min(n, a + len(x))
    voice[a:b] += x[:b - a]
# pad: Am - F - C - G, sine + halka harmonic, koi noise nahi
chords = [(110.0, 164.81, 261.63), (87.31, 130.81, 174.61),
          (130.81, 164.81, 196.0), (98.0, 146.83, 196.0)]
tt = np.arange(n) / SR
pad = np.zeros(n, dtype=np.float64)
seg = TOTAL / 4.0
for ci, chord in enumerate(chords):
    env = np.zeros(n)
    a, b = ci * seg - 1.5, (ci + 1) * seg + 1.5
    m = (tt >= a) & (tt <= b)
    env[m] = np.sin(np.pi * clamp((tt[m] - a) / (b - a))) ** 1.5 if False else \
        np.sin(np.pi * np.clip((tt[m] - a) / (b - a), 0, 1)) ** 1.5
    for f in chord:
        pad += env * (np.sin(2 * np.pi * f * tt) +
                      0.28 * np.sin(2 * np.pi * 2 * f * tt)) / 3.0
pad *= 0.011 * (0.85 + 0.15 * np.sin(2 * np.pi * 0.07 * tt))  # awaaz se ~25dB neeche
# duck: awaaz ke samay pad 35%, khamoshi mein poora
duck = np.ones(n)
for s, x in voice_parts:
    a = max(0, int((s - 0.15) * SR)); b = min(n, int((s + len(x) / SR + 0.25) * SR))
    duck[a:b] = 0.35
k = int(0.35 * SR)
duck = np.convolve(duck, np.ones(k) / k, mode="same")
fade = np.minimum(1, np.minimum(tt / 1.2, (TOTAL - tt) / 2.2))
mix = voice + (pad * duck * fade).astype(np.float32)
peak = np.max(np.abs(mix))
mix *= 0.88 / peak  # awaaz poori sunai de, phone speaker par bhi
shayari_wav = os.path.join(ASSETS, "shayari6_mix.wav")
write_wav(shayari_wav, mix)
# khamoshi wale hisse ka noise floor naapo (sar-sar jaanch)
s0 = int((phrases[2]["start"] + phrases[2]["dur"] + 0.45) * SR)
segx = mix[s0:s0 + int(0.5 * SR)]
print(f"pause RMS dB: {20*np.log10(np.sqrt(np.mean(segx**2))+1e-9):.1f}", flush=True)

# ---- visual ----
def load_bg(pid):
    im = Image.open(os.path.join(V5A, f"bg_{pid}.jpg")).convert("RGB")
    im = ImageEnhance.Color(im).enhance(1.06)
    im = ImageEnhance.Brightness(im).enhance(0.78)
    return im
BGS = [load_bg(i) for i in BG_IDS]
misra_start = [min(p["start"] for p in phrases if p["misra"] == i) for i in range(4)]

_yy = np.linspace(0, 1, H)[:, None]
_alpha = np.clip((_yy - 0.42) / 0.58, 0, 1) ** 1.35 * 195
_top = np.clip((0.14 - _yy) / 0.14, 0, 1) * 100
SHADE = Image.fromarray(np.repeat(np.maximum(_alpha, _top).astype(np.uint8), W, axis=1), "L")
BLACK = Image.new("RGB", (W, H), (6, 5, 10))
# vignette
_yx, _xx = np.mgrid[0:H, 0:W]
_r = np.sqrt(((_xx - W/2) / (W*0.72)) ** 2 + ((_yy * H - H*0.46) / (H*0.62)) ** 2)
VIG = Image.fromarray((np.clip(_r - 0.55, 0, 1) ** 1.6 * 150).astype(np.uint8), "L")

def ken_burns(im, prog, idx):
    ratio = W / H
    cw = int(im.height * ratio)
    if cw > im.width: cw = im.width
    ch = int(cw / ratio)
    zoom = 1.0 + 0.055 * prog
    cw2, ch2 = int(cw / zoom), int(ch / zoom)
    cx = 0.5 + (prog - 0.5) * 0.035 * (1 if idx % 2 == 0 else -1)
    x = int(clamp(cx) * (im.width - cw2)); y = int(0.45 * (im.height - ch2))
    return im.crop((x, y, x + cw2, y + ch2)).resize((W, H), Image.LANCZOS)

def bg_at(t):
    idx = 0
    for i, s in enumerate(misra_start):
        if t >= s - 1.1: idx = i
    seg_start = (misra_start[idx] - 1.1) if idx > 0 else 0.0
    seg_end = (misra_start[idx + 1] - 1.1) if idx < 3 else TOTAL
    prog = clamp((t - seg_start) / max(0.1, seg_end - seg_start))
    fr = ken_burns(BGS[idx], prog, idx)
    if idx > 0 and t < misra_start[idx] + 0.3:
        prev = ken_burns(BGS[idx - 1], 1.0, idx - 1)
        fr = Image.blend(prev, fr, ease(clamp((t - (misra_start[idx] - 1.1)) / 1.4)))
    return fr

def frame(t):
    fr = Image.composite(BLACK, bg_at(t), SHADE)
    fr = Image.composite(BLACK, fr, VIG)
    d = ImageDraw.Draw(fr, "RGBA")
    for mi in range(4):
        s = misra_start[mi]
        hold = (misra_start[mi + 1] - 0.7) if mi < 3 else TOTAL - 0.5
        if not (s - 0.2 <= t <= hold):
            continue
        fade = ease(clamp((t - (s - 0.2)) / 0.45)) * (1 - ease(clamp((t - (hold - 0.6)) / 0.6)))
        line = MISRE[mi]; words = line.split()
        size = 74
        while size > 44:
            f = ImageFont.truetype(SERIF_B, size)
            if d.textlength(line, font=f) <= 960: break
            size -= 2
        widths = [d.textlength(w, font=f) for w in words]
        gap = 30
        # har shabd ka samay asal tukde ki timing se
        wtime = []
        for p in [p for p in phrases if p["misra"] == mi]:
            ws = p["words"]; wts = [max(2, len(w)) for w in ws]
            acc = 0.0
            for w, wt in zip(ws, wts):
                wtime.append((p["start"] + p["dur"] * acc / sum(wts),
                              p["start"] + p["dur"] * (acc + wt) / sum(wts)))
                acc += wt
        shown = []
        for wi, (ws_, we_) in enumerate(wtime):
            a = clamp((t - ws_) / max(0.12, we_ - ws_))
            if a > 0: shown.append((wi, a))
        if shown:
            tot = sum(widths[wi] for wi, _ in shown) + gap * (len(shown) - 1)
            x = (W - tot) / 2; y = 1330
            for wi, a in shown:
                cur = a < 1
                col = (255, 209, 64) if cur else (255, 248, 230)
                alpha = int(255 * fade * (0.30 + 0.70 * a))
                # naram chamak
                for dx, dy in [(0, 3), (0, -2)]:
                    d.text((x + dx, y + dy), words[wi], font=f,
                           fill=(255, 190, 60, int(alpha * 0.18)))
                d.text((x, y), words[wi], font=f, fill=col + (alpha,),
                       stroke_width=2, stroke_fill=(0, 0, 0, int(alpha * 0.9)))
                x += widths[wi] + gap
            prog = clamp((t - s) / max(0.1, (wtime[-1][1] - s)))
            full = sum(widths) + gap * (len(words) - 1)
            lx0 = (W - full) / 2
            d.line([lx0, y + size + 46, lx0 + full * prog, y + size + 46],
                   fill=(255, 209, 64, int(210 * fade)), width=4)
        break
    fb = ImageFont.truetype(LAT_B, 42)
    tw = d.textlength("@snapbakchod", font=fb)
    d.text(((W - tw) / 2, H - 96), "@snapbakchod", font=fb,
           fill=(255, 255, 255, 215), stroke_width=2, stroke_fill=(0, 0, 0, 200))
    return fr

def render_shayari():
    out = os.path.join(BASE, "snapbakchod_shayari_v6.mp4")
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
    if proc.wait() != 0: sys.exit("ffmpeg fail shayari")
    print(f"OK {out} {os.path.getsize(out)/1048576:.2f} MB {TOTAL:.1f}s", flush=True)
    return out

# ================= FRAMEWALA CHANNEL SAMPLE =================
HOME = os.path.expanduser("~")
R1 = os.path.join(HOME, "workspace/your_files/Rishi-Aanchal-Reel1-HD.mp4")
R5 = os.path.join(HOME, "workspace/your_files/Rishi-Aanchal-Reel5-HD.mp4")
R6 = os.path.join(HOME, "workspace/your_files/Rishi-Aanchal-Reel6-HD.mp4")
MUSIC = os.path.join(HOME, "workspace/management_app/output/batch2/assets/music_beat.wav")
FONT = LAT_B
# (file, start, dur)
SEG = [(R6, 16.2, 3.4),   # 0 BEFORE groom portrait dull (seedha frame)
       (R6, 16.2, 3.4),   # 1 AFTER vivid wipe
       (R6, 20.2, 3.6),   # 2 process split family
       (R6, 4.2, 1.7),    # 3 puja ritual (seedha frame)
       (R6, 12.2, 1.7),   # 4 griha pravesh (seedha)
       (R6, 0.2, 1.7),    # 5 sherwani detail (seedha)
       (R6, 16.2, 3.0)]   # 6 end card bg
TRANS = [("wipeleft", 0.8), ("fade", 0.4), ("slideup", 0.35),
         ("slideright", 0.35), ("fade", 0.35), ("fadeblack", 0.5)]
NORM = "fps=30,scale=1080:1920:flags=lanczos,setsar=1"
DULL = "eq=saturation=0.20:contrast=0.80:brightness=-0.05:gamma=1.05,gblur=sigma=1.5"
VIVID = ("eq=saturation=1.45:contrast=1.12:brightness=0.02,"
         "vibrance=intensity=0.32,unsharp=5:5:0.6:5:5:0.0")

def dtext(txt, size, y, color="white", box="black@0.55", x="(w-text_w)/2", border=24):
    txt = txt.replace(":", r"\:").replace("'", r"\'")
    return (f"drawtext=fontfile={FONT}:text='{txt}':fontsize={size}:fontcolor={color}"
            f":x={x}:y={y}:box=1:boxcolor={box}:boxborderw={border}"
            f":shadowcolor=black@0.6:shadowx=3:shadowy=3")

def render_editing():
    # voiceover lines, segment ke hisaab se samay
    lines = [("Ye photo dull lag rahi hai?", "+4%", "+2Hz"),
             ("Ab dekho, colour ka kamaal!", "+4%", "+4Hz"),
             ("Colour, beat, text, sab kuch ek saath.", "+2%", "+2Hz"),
             ("Wedding, birthday, couple reel, sab banegi.", "+2%", "+2Hz"),
             ("Comment karo EDIT!", "+0%", "+5Hz")]
    vclips = []
    for i, (text, rate, pitch) in enumerate(lines):
        mp3 = os.path.join(ASSETS, f"edit6_v{i}.mp3")
        wav = os.path.join(ASSETS, f"edit6_v{i}.wav")
        synth(text, mp3, rate, pitch)
        to_wav(mp3, wav, "aresample=44100,highpass=f=75,atempo=1.28,"
                         "acompressor=threshold=-18dB:ratio=2.2:attack=5:release=140")
        x = read_wav(wav)
        idx = np.where(np.abs(x) > 0.012)[0]
        if len(idx):
            x = x[max(0, idx[0] - 700): idx[-1] + 1200]
            write_wav(wav, x)
        vclips.append((wav, duration(wav)))
        print(f"edit voice {i} {vclips[-1][1]:.2f}s {text}", flush=True)
    # segment shuruaat ka samay (xfade hisaab)
    starts = [0.0]; total = SEG[0][2]
    for i, (name, dur) in enumerate(TRANS, start=1):
        starts.append(total - dur)
        total = total + SEG[i][2] - dur
    vstarts = [starts[0] + 0.25, starts[1] + 0.35, starts[2] + 0.3,
               starts[3] + 0.2, starts[6] + 0.7]
    print("edit starts", [round(s, 2) for s in starts], "total", round(total, 2), flush=True)

    f = []
    f.append(f"[0:v]{NORM},{DULL}," + dtext("BEFORE", 150, 110) + "," +
             dtext("Ye photo dull hai?", 68, 1560, color="yellow") + "[s0]")
    f.append(f"[1:v]{NORM},{VIVID}," + dtext("AFTER", 150, 110, color="yellow") + "," +
             dtext("Colour ka kamaal!", 64, 1560) + "[s1]")
    f.append(f"[2:v]{NORM},split[2a][2b]")
    f.append(f"[2a]{DULL},crop=540:1920:0:0[left]")
    f.append(f"[2b]{VIVID},crop=540:1920:540:0[right]")
    f.append("[left][right]hstack=inputs=2,"
             "drawbox=x=535:y=0:w=10:h=1920:color=white:t=fill," +
             dtext("BEFORE", 58, 110, x="28", border=16) + "," +
             dtext("AFTER", 58, 110, color="yellow", x="w-text_w-28", border=16) + "," +
             dtext("Colour + Beat + Text", 62, 1640) + "[s2]")
    for i, lab in [(3, "Wedding Ritual"), (4, "Griha Pravesh"), (5, "Outfit Detail")]:
        f.append(f"[{i}:v]{NORM},{VIVID}," + dtext(lab, 64, 1640, color="yellow") + f"[s{i}]")
    f.append(f"[6:v]{NORM},{VIVID},gblur=sigma=7,"
             "drawbox=x=0:y=0:w=1080:h=1920:color=black@0.48:t=fill," +
             dtext("Apni photo ko", 86, 500, box="black@0.0", border=0) + "," +
             dtext("reel banana hai?", 86, 620, box="black@0.0", border=0) + "," +
             dtext("Comment EDIT", 116, 900, color="black", box="yellow", border=38) + "," +
             dtext("Wedding - Birthday - Couple", 52, 1200, box="black@0.0", border=0) + "[s6]")
    prev = "s0"
    for i, (name, dur) in enumerate(TRANS, start=1):
        out = "vout" if i == len(TRANS) else f"x{i}"
        f.append(f"[{prev}][s{i}]xfade=transition={name}:duration={dur}:offset={starts[i]:.2f}[{out}]")
        prev = out
    f.append("[vout]format=yuv420p[vfinal]")
    # audio: music neeche + voice upar
    mi = len(SEG)
    f.append(f"[{mi}:a]atrim=0:{total:.2f},asetpts=PTS-STARTPTS,volume=0.16,"
             f"afade=t=in:st=0:d=0.2,afade=t=out:st={total-1.0:.2f}:d=1.0,"
             "pan=stereo|c0=c0|c1=c0[mus]")
    labels = ["[mus]"]
    for j, ((wav, d), vs) in enumerate(zip(vclips, vstarts)):
        ii = mi + 1 + j
        f.append(f"[{ii}:a]aresample=44100,adelay={int(vs*1000)}|{int(vs*1000)},"
                 "pan=stereo|c0=c0|c1=c0" + f"[vo{j}]")
        labels.append(f"[vo{j}]")
    f.append("".join(labels) +
             f"amix=inputs={len(labels)}:duration=first:dropout_transition=0:normalize=0,"
             f"atrim=0:{total:.2f},volume=1.7,alimiter=limit=0.95[afinal]")

    out = os.path.join(BASE, "editing_channel_sample_v6.mp4")
    cmd = ["ffmpeg", "-y", "-v", "error", "-nostats"]
    for path, ss, dur in SEG:
        cmd += ["-ss", str(ss), "-t", str(dur), "-i", path]
    cmd += ["-stream_loop", "3", "-i", MUSIC]
    for wav, d in vclips:
        cmd += ["-i", wav]
    cmd += ["-filter_complex", ";".join(f), "-map", "[vfinal]", "-map", "[afinal]",
            "-c:v", "libx264", "-profile:v", "high", "-preset", "veryfast",
            "-crf", "20", "-maxrate", "7000k", "-bufsize", "14000k",
            "-r", "30", "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2",
            "-movflags", "+faststart", "-t", f"{total:.2f}", out]
    subprocess.run(cmd, check=True)
    print(f"OK {out} {os.path.getsize(out)/1048576:.2f} MB {total:.1f}s", flush=True)
    return out

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "editing":
        render_editing()
    elif len(sys.argv) > 1 and sys.argv[1] == "shayari":
        render_shayari()
    else:
        render_shayari()
        render_editing()
