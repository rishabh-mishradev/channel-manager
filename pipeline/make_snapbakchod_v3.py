#!/usr/bin/env python3
"""
SnapBakchod sample V2 — Rishabh ki shikayat par sudhaar:
  Comedy: "funny lag hi nahi rahi, bolne ka lehja script reading hai"
  Shayari: "shayari lag hi nahi rahi"

Awaaz ka raasta (free mein sabse natural jo is machine par chala):
  - Edge TTS (hi-IN-Madhur/Swara) proxy par websocket band hai, local neural
    TTS ke liye RAM kam hai -> Google Hindi TTS hi uplabdh hai.
  - Script-reading lehja todne ke liye: poori line ek saans mein nahi,
    chhote bol-chal wale tukde alag-alag bolwaye, har tukde par apni
    speed + pitch (ffmpeg asetrate/atempo), beech mein asal pause,
    punchline se pehle lamba beat + music band + drum sting.
  - Shayari: dheemi speed, gehri pitch, har misre ke baad lamba rukna,
    halki goonj (aecho), tanpura drone + bansuri-jaisi dhun neeche.

Chalao: python3 make_snapbakchod_v2.py [comedy|shayari|both]
Output: ~/workspace/management_app/output/system_v2/
"""
import math, os, random, subprocess, sys, urllib.parse, urllib.request, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

W, H, FPS = 1080, 1920, 30
DEV_B = "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf"
DEV_XB = "/usr/share/fonts/truetype/noto/NotoSansDevanagari-ExtraBold.ttf"
SERIF_B = "/usr/share/fonts/truetype/noto/NotoSerifDevanagari-Bold.ttf"
SERIF_M = "/usr/share/fonts/truetype/noto/NotoSerifDevanagari-Medium.ttf"
LAT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
OUTDIR = os.path.expanduser("~/workspace/management_app/output/system_v3")
BG_ASSETS = os.path.expanduser("~/workspace/management_app/output/system_v2/assets")
ASSETS = os.path.join(OUTDIR, "assets")
BRAND = "@snapbakchod"
SR = 44100

def clamp(v, a=0.0, b=1.0): return max(a, min(b, v))
def ease(t): t = clamp(t); return t * t * (3 - 2 * t)
def font(p, s): return ImageFont.truetype(p, s)

def fetch(url, path, min_size=3000):
    if os.path.exists(path) and os.path.getsize(path) > min_size:
        return path
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    data = urllib.request.urlopen(req, timeout=60).read()
    if len(data) <= min_size:
        raise RuntimeError(f"download chhota: {url} ({len(data)})")
    open(path, "wb").write(data)
    return path

def tts_hi(text, path):
    q = urllib.parse.quote(text)
    return fetch(f"https://translate.google.com/translate_tts?ie=UTF-8&client=tw-ob&tl=hi&q={q}", path)


def edge_tts(text, path, voice="hi-IN-MadhurNeural", rate="+0%", pitch="+0Hz"):
    """Edge neural Hindi awaaz (Madhur/Swara) — proxy surang se, pipeline/edge_tts_tunnel.py.
    Google TTS se kahin natural; lehja rate/pitch se."""
    if os.path.exists(path) and os.path.getsize(path) > 3000:
        return path
    script = os.path.expanduser("~/workspace/management_app/pipeline/edge_tts_tunnel.py")
    import time as _time
    for _try in range(4):
        try:
            subprocess.check_call(["/tmp/ttsvenv/bin/python", script, text, voice, path, rate, pitch])
            break
        except subprocess.CalledProcessError:
            if _try == 3: raise
            _time.sleep(3)
    if not (os.path.exists(path) and os.path.getsize(path) > 3000):
        raise RuntimeError(f"edge tts fail: {text}")
    return path

def duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
                                   "format=duration", "-of", "csv=p=0", path])
    return float(out)

def process_voice(src, dst, pitch=0.87, tempo=1.0, volume=1.15, echo=False):
    """pitch: asetrate se (1 se kam = gehri awaaz), tempo: bolne ki raftaar.
    Dono alag control => lehja badalta hai, shabd saaf rehte hain."""
    chain = [f"aresample={SR}", f"asetrate={SR}*{pitch}", f"aresample={SR}",
             f"atempo={tempo/pitch:.4f}"]
    if echo:
        chain.append("aecho=0.85:0.72:55|110:0.22|0.13")
    chain += ["highpass=f=70", "acompressor=threshold=-18dB:ratio=3:attack=5:release=120",
              f"volume={volume}"]
    subprocess.check_call(["ffmpeg", "-y", "-v", "error", "-i", src,
                           "-af", ",".join(chain), "-ar", str(SR), "-ac", "1", dst])
    return dst

def write_wav(path, sig):
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(sig, -1, 1) * 32767).astype(np.int16).tobytes())
    return path

# ---------------- music / SFX synth ----------------
def comedy_music(path, dur, stop_at, resume_at):
    """Halki pluck dhun; punchline se pehle band (beat), phir wapas — comedy timing."""
    n = int(dur * SR); sig = np.zeros(n)
    chords = [[220.0, 261.63, 329.63], [174.61, 220.0, 261.63],
              [261.63, 329.63, 392.0], [196.0, 246.94, 293.66]]
    step = 0.42
    t = 0.15; i = 0
    while t < dur - 0.3:
        if not (stop_at <= t < resume_at):     # beat par music band
            ch = chords[(i // 4) % 4]
            f = ch[i % 3] * 2
            s = int(t * SR); m = min(int(0.4 * SR), n - s)
            seg = np.arange(m) / SR
            sig[s:s+m] += (np.sin(2*np.pi*f*seg) + 0.3*np.sin(2*np.pi*f*2*seg)) \
                          * np.exp(-seg * 9) * 0.075
            if i % 4 == 0:                      # bass note
                sig[s:s+m] += np.sin(2*np.pi*ch[0]/2*seg) * np.exp(-seg * 5) * 0.09
        t += step; i += 1
    # phone ring shuru mein (hook ke saath), halki
    for start in (0.05, 0.75):
        s = int(start * SR); m = int(0.45 * SR)
        seg = np.arange(m) / SR
        ring = (np.sin(2*np.pi*1046*seg) + np.sin(2*np.pi*1318*seg)) * 0.5
        ring *= (np.sin(2*np.pi*22*seg) > 0) * np.minimum(1, seg * 30) * np.minimum(1, (0.45-seg)*30)
        sig[s:s+m] += ring * 0.05
    fade = int(0.7 * SR)
    sig[-fade:] *= np.linspace(1, 0, fade)
    return write_wav(path, sig)

def sting(path):
    """Punchline drum sting: neeche girti tom + halki crash."""
    dur = 0.9; n = int(dur * SR); t = np.arange(n) / SR
    freq = 320 * np.exp(-t * 6) + 70
    phase = 2 * np.pi * np.cumsum(freq) / SR
    sig = np.sin(phase) * np.exp(-t * 7) * 0.5
    rng = np.random.default_rng(7)
    noise = rng.standard_normal(n) * np.exp(-t * 14) * 0.12
    return write_wav(path, sig + noise)

def shayari_music(path, dur):
    """Tanpura drone (Sa-Pa-Sa) + dheemi bansuri-jaisi dhun + naram pad. Bahut neeche."""
    n = int(dur * SR); t = np.arange(n) / SR; sig = np.zeros(n)
    sa = 146.83  # D3
    for f, a in [(sa, 0.055), (sa*1.5, 0.032), (sa*2, 0.04), (sa*3, 0.014)]:
        sig += np.sin(2*np.pi*f*t) * a * (0.85 + 0.15*np.sin(2*np.pi*0.11*t + f))
    # bansuri dhun: raag-jaisi dheemi line, vibrato + halki saans
    notes = [(293.66, 3.2), (329.63, 2.6), (392.0, 3.4), (369.99, 2.4),
             (329.63, 3.0), (293.66, 3.6), (261.63, 2.8), (293.66, 4.2)]
    cur = 0.6
    rng = np.random.default_rng(3)
    for f, d in notes:
        if cur >= dur - 0.5: break
        s = int(cur * SR); m = min(int(d * SR), n - s)
        seg = np.arange(m) / SR
        vib = 1 + 0.006 * np.sin(2*np.pi*5.2*seg) * np.minimum(1, seg * 1.2)
        tone = np.sin(2*np.pi*f*vib*seg) + 0.18*np.sin(2*np.pi*f*2*vib*seg)
        env = np.minimum(1, seg * 2.2) ** 1.5 * np.minimum(1, (d - seg) * 1.6) ** 1.5
        breath = rng.standard_normal(m) * 0.012 * env
        sig[s:s+m] += tone * env * 0.05 + breath
        cur += d * 0.92
    fade = int(1.6 * SR)
    sig[-fade:] *= np.linspace(1, 0, fade)
    sig[:int(1.0*SR)] *= np.linspace(0, 1, int(1.0*SR))
    return write_wav(path, sig)

# ---------------- frame helpers ----------------
def prepare_scene(path, bright=0.92):
    im = Image.open(path).convert("RGB")
    tw, th = int(W * 1.22), int(H * 1.22)
    scale = max(tw / im.width, th / im.height)
    im = im.resize((int(im.width*scale)+1, int(im.height*scale)+1), Image.LANCZOS)
    x = (im.width - tw)//2; y = (im.height - th)//2
    im = im.crop((x, y, x+tw, y+th))
    im = ImageEnhance.Color(im).enhance(1.12)
    im = ImageEnhance.Contrast(im).enhance(1.06)
    im = ImageEnhance.Brightness(im).enhance(bright)
    return im

def ken_burns(scene, prog, idx, zoom=0.16):
    sw, sh = scene.size
    if idx % 2 == 0:
        z = 1.0 + zoom * ease(prog); cx = 0.5 + 0.04*(prog-0.5); cy = 0.46 - 0.03*prog
    else:
        z = 1.0 + zoom - zoom * ease(prog); cx = 0.5 - 0.04*(prog-0.5); cy = 0.44 + 0.03*prog
    cw, ch = int(W*1.22/z), int(H*1.22/z)
    x = int(clamp(cx*sw - cw/2, 0, sw-cw)); y = int(clamp(cy*sh - ch/2, 0, sh-ch))
    return scene.crop((x, y, x+cw, y+ch)).resize((W, H), Image.BILINEAR)

def shade(top_a=165, bot_a=205):
    ov = Image.new("L", (1, H), 0); px = []
    for y in range(H):
        top = max(0.0, 1 - y/620) ** 1.6 * top_a
        bot = max(0.0, (y - (H-980))/980) ** 1.5 * bot_a
        px.append(int(min(225, top+bot)))
    ov.putdata(px); ov = ov.resize((W, H))
    return Image.new("RGB", (W, H), (5, 6, 18)), ov

SHADE_BLACK, SHADE_MASK = shade()

def draw_center(d, text, f, y, fill, stroke=0, sfill=(0,0,0), lh=1.28):
    for ln in text.split("\n"):
        w = d.textlength(ln, font=f)
        d.text(((W-w)/2, y), ln, font=f, fill=fill, stroke_width=stroke, stroke_fill=sfill)
        y += f.size * lh
    return y

def brand(d):
    fbr = font(LAT_B, 46); bw = d.textlength(BRAND, font=fbr)
    d.rounded_rectangle([(W-bw)/2-30, H-168, (W+bw)/2+30, H-88], 40, fill=(0,0,0,130))
    d.text(((W-bw)/2, H-152), BRAND, font=fbr, fill=(255,255,255,240))

def encode(out, total, audio_inputs, filter_complex, frame_fn):
    cmd = (["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
           + audio_inputs
           + ["-filter_complex", filter_complex, "-map", "0:v", "-map", "[aout]",
              "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p",
              "-vf", "scale=in_range=pc:out_range=tv,format=yuv420p",
              "-color_range", "tv", "-color_primaries", "bt709", "-color_trc", "bt709",
              "-colorspace", "bt709", "-r", str(FPS), "-crf", "20", "-preset", "medium",
              "-c:a", "aac", "-b:a", "160k", "-ar", str(SR), "-ac", "2",
              "-t", f"{total:.3f}", "-movflags", "+faststart", out])
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    nframes = int(total * FPS)
    for fi in range(nframes):
        proc.stdin.write(frame_fn(fi / FPS).tobytes())
        if fi % 150 == 0: print(f"  frame {fi}/{nframes}")
    proc.stdin.close()
    if proc.wait() != 0: sys.exit("ffmpeg fail")
    print(f"OK {out}  {os.path.getsize(out)/1048576:.2f} MB  ~{total:.1f}s")

def build_timeline(chunks, tag, echo=False):
    """chunks: dict(text, pitch, tempo, pause_after, scene, emph[list], vol)
    Har tukda alag TTS + prosody. Returns (clips, starts, durs, total_voice_end)."""
    clips, starts, durs = [], [], []
    tcur = chunks[0].get("lead", 0.9)
    for i, c in enumerate(chunks):
        raw = edge_tts(c["text"], os.path.join(ASSETS, f"{tag}_edge{i}.mp3"),
                       voice=c.get("voice", "hi-IN-MadhurNeural"),
                       rate=c.get("rate", "+0%"), pitch=c.get("epitch", "+0Hz"))
        dst = os.path.join(ASSETS, f"{tag}_v{i}.wav")
        chain = ["aresample=44100", "highpass=f=70",
                 "acompressor=threshold=-18dB:ratio=2.5:attack=5:release=120"]
        if echo:
            chain.append("aecho=0.85:0.72:55|110:0.14|0.08")
        chain.append(f"volume={c.get('vol', 1.15)}")
        subprocess.check_call(["ffmpeg","-y","-v","error","-i",raw,"-af",",".join(chain),
                               "-ar","44100","-ac","1",dst])
        d = duration(dst)
        clips.append(dst); starts.append(tcur); durs.append(d)
        print(f"  [{i}] {tcur:5.2f}s +{d:.2f}s voice={c.get('voice','Madhur')} rate={c.get('rate','+0%')}  {c['text']}")
        tcur += d + c.get("pause_after", 0.3)
    return clips, starts, durs, tcur - chunks[-1].get("pause_after", 0.3)

def audio_mix(clips, starts, extra, total):
    """extra: list of (path, start, volume). Input 0 = rawvideo."""
    inputs, fc, labels = [], [], []
    idx = 1
    for c, s in zip(clips, starts):
        inputs += ["-i", c]
        fc.append(f"[{idx}:a]aresample={SR},adelay={int(s*1000)}|{int(s*1000)}[v{idx}]")
        labels.append(f"[v{idx}]"); idx += 1
    for path, s, vol in extra:
        inputs += ["-i", path]
        fc.append(f"[{idx}:a]aresample={SR},adelay={int(s*1000)}|{int(s*1000)},volume={vol}[v{idx}]")
        labels.append(f"[v{idx}]"); idx += 1
    fc.append("".join(labels) + f"amix=inputs={len(labels)}:duration=longest:"
              f"dropout_transition=0:normalize=0,atrim=0:{total:.3f},alimiter=limit=0.95[aout]")
    return inputs, ";".join(fc)

# ================= COMEDY =================
def comedy():
    print("== COMEDY V3 (Edge awaaz) ==")
    # Bol-chal wale tukde: chhote, ruk-ruk kar, punchline par beat.
    # pitch 0.87 = gehri (ladke jaisi), mummy wali line unchi pitch mein.
    chunks = [
        dict(text="अरे भाई, सुनो तो!", rate="+12%", epitch="+2Hz", pause_after=0.28,
             scene=699122, emph=["भाई,"], lead=1.15),
        dict(text="कल रात... मम्मी का फोन आया।", rate="+2%", pause_after=0.42,
             scene=699122, emph=["मम्मी", "फोन"]),
        dict(text="बेटा, खाना खा लिया?", voice="hi-IN-SwaraNeural", rate="-2%", epitch="+4Hz", pause_after=0.5,
             scene=3771069, emph=["खाना"]),
        dict(text="मैं नींद में था... फिर भी बोल दिया —", rate="-8%", epitch="-2Hz", pause_after=0.22,
             scene=3771069, emph=["नींद"]),
        dict(text="हाँ मम्मी! दाल-रोटी खाई है!", rate="+10%", epitch="+3Hz", pause_after=0.95,
             scene=3771069, emph=["दाल-रोटी"], vol=1.3),
        dict(text="सच ये था भाई...", rate="-14%", epitch="-3Hz", pause_after=0.45,
             scene=1907228, emph=["सच"]),
        dict(text="मैगी भी उधार की थी।", rate="-6%", pause_after=0.65,
             scene=1907228, emph=["उधार"]),
        dict(text="और वो भी... रूममेट खा गया था!", rate="+4%", epitch="+2Hz", pause_after=0.3,
             scene=1231230, emph=["रूममेट"], vol=1.3),
    ]
    clips, starts, durs, voice_end = build_timeline(chunks, "comedy3")
    total = voice_end + 2.0
    beat_start = starts[5] - 0.55          # "सच ये था" se pehle music band
    music = comedy_music(os.path.join(ASSETS, "comedy3_music.wav"), total,
                         stop_at=beat_start, resume_at=starts[7] + durs[7] * 0.55)
    st = sting(os.path.join(ASSETS, "sting.wav"))
    inputs, fc = audio_mix(clips, starts,
                           [(music, 0, 0.9), (st, starts[7] + durs[7] - 0.05, 0.8)], total)
    scenes = {}
    for c in chunks:
        if c["scene"] not in scenes:
            scenes[c["scene"]] = prepare_scene(os.path.join(BG_ASSETS, f"bg_{c['scene']}_portrait.jpg"))

    def frame(t):
        li = 0
        for i, s in enumerate(starts):
            if t >= s - 0.35: li = i
        s0 = starts[li]
        s1 = starts[li+1] if li+1 < len(starts) else total
        prog = clamp((t - (s0 - 0.35)) / max(0.1, s1 - s0 + 0.35))
        # punchline par zoom punch-in
        zoom = 0.16
        if li == 7:
            zoom = 0.16 + 0.22 * ease(clamp((t - s0) / 0.28))
        fr = ken_burns(scenes[chunks[li]["scene"]], prog, li, zoom=zoom)
        if li > 0 and chunks[li]["scene"] != chunks[li-1]["scene"] and t < s0 + 0.15:
            a = ease(clamp((t - (s0 - 0.35)) / 0.5))
            fr = Image.blend(ken_burns(scenes[chunks[li-1]["scene"]], 1.0, li-1), fr, a)
        fr = Image.composite(SHADE_BLACK, fr, SHADE_MASK)
        d = ImageDraw.Draw(fr, "RGBA")
        d.rectangle([0, 0, W, 10], fill=(255,255,255,60))
        d.rectangle([0, 0, W*t/total, 10], fill=(255,196,0,255))

        # hook pehle ~1.6 sec bada pop (ring ke saath)
        if t < 1.7:
            pop = ease(clamp(t/0.3))
            fh = font(DEV_XB, int(118*(0.7+0.3*pop)))
            y = draw_center(d, "मम्मी का\nफोन आया!", fh, 300, (255,209,64,255),
                            stroke=4, sfill=(10,8,0,255))
            draw_center(d, "और मैं सो रहा था...", font(DEV_B, 56), y+30,
                        (255,255,255,255), stroke=2, sfill=(0,0,0,255))
        else:
            fb = font(DEV_B, 44); txt = "मम्मी का फोन आया!"
            tw = d.textlength(txt, font=fb)
            d.rounded_rectangle([(W-tw)/2-34, 64, (W+tw)/2+34, 148], 42, fill=(8,8,24,150))
            d.text(((W-tw)/2, 80), txt, font=fb, fill=(255,209,64,255))

        # caption: shabd ek-ek karke pop, zor wala shabd peela bada
        cur = None
        for i, s in enumerate(starts):
            if s - 0.05 <= t <= s + durs[i] + chunks[i].get("pause_after", 0.3):
                cur = i
        if cur is not None and t < voice_end + 0.1:
            words = chunks[cur]["text"].replace("—", " ").split()
            emph = chunks[cur].get("emph", [])
            weights = [max(2, len(w.strip(",!?।."))) for w in words]
            elapsed = clamp((t - starts[cur]) / durs[cur]) * sum(weights)
            shown, acc = 0, 0
            for wi, wt in enumerate(weights):
                if elapsed >= acc: shown = wi + 1
                acc += wt
            f = font(DEV_XB, 74)
            lines, line = [], []
            for wi, wd in enumerate(words):
                trial = " ".join(w for _, w in line + [(wi, wd)])
                if d.textlength(trial, font=f) > 900 and line:
                    lines.append(line); line = []
                line.append((wi, wd))
            if line: lines.append(line)
            lh = 74 * 1.5
            y = 1400 - lh * len(lines) / 2
            for ln in lines:
                widths = [d.textlength(w, font=f) for _, w in ln]
                tot = sum(widths) + 34 * (len(ln)-1)
                x = (W - tot) / 2
                if any(wi < shown for wi, _ in ln):
                    d.rounded_rectangle([x-38, y-20, x+tot+38, y+74+36], 46, fill=(8,8,24,165))
                for (wi, wd), ww in zip(ln, widths):
                    if wi < shown:
                        is_emph = any(e in wd for e in emph)
                        col = (255,209,64,255) if is_emph else (255,255,255,255)
                        d.text((x, y), wd, font=f, fill=col, stroke_width=2,
                               stroke_fill=(0,0,0,220))
                    x += ww + 34
                y += lh
        elif t >= voice_end + 0.1:
            a = ease(clamp((t - voice_end) / 0.45))
            draw_center(d, "हॉस्टल वाला सच!\nमम्मी को कौन बताए?", font(DEV_XB, 84), 1150,
                        (255,209,64,int(255*a)), stroke=3, sfill=(10,8,0,int(255*a)))
        brand(d)
        return fr

    encode(os.path.join(OUTDIR, "snapbakchod_comedy_v3.mp4"), total, inputs, fc, frame)

# ================= SHAYARI =================
def shayari():
    print("== SHAYARI V3 (saaf background, Edge awaaz) ==")
    # Asal shayari: radif "मैंने", har misra dheere, dil se, lamba rukna.
    misre = [
        "रात भर जागकर सपनों को सींचा है मैंने,",
        "थककर भी हार का नाम नहीं लिया मैंने।",
        "माँ की दुआएँ साथ हैं हर कदम मेरे,",
        "तभी तो गिरकर भी खुद को संभाला है मैंने।",
    ]
    chunks = [dict(text=m, rate="-18%", epitch="-4Hz", pause_after=1.15,
                   lead=1.6, vol=1.12) for m in misre]
    chunks[-1]["pause_after"] = 0.4
    clips, starts, durs, voice_end = build_timeline(chunks, "shayari3", echo=True)
    total = voice_end + 2.6
    music = shayari_music(os.path.join(ASSETS, "shayari3_music.wav"), total)
    inputs, fc = audio_mix(clips, starts, [(music, 0, 0.85)], total)
    # SAAF background (Rishabh feedback: ajeeb background se awaaz aa rahi thi,
    # bilkul acceptable nahi) — koi stock photo nahi, sirf gehri garam gradient,
    # neeche halki diye jaisi roshni, beech mein shayari saaf padhe.
    import numpy as _np
    _yy = _np.linspace(0, 1, H)[:, None]
    _top = _np.array([16, 14, 30]); _mid = _np.array([38, 26, 44]); _bot = _np.array([24, 16, 20])
    _grad = _np.where(_yy < 0.55, _top + (_mid-_top)*(_yy/0.55), _mid + (_bot-_mid)*((_yy-0.55)/0.45))
    _arr = _np.repeat(_grad[:, None, :], W, axis=1).astype(_np.uint8)
    scene = Image.fromarray(_arr, "RGB")
    _glow = Image.new("L", (W, H), 0)
    _gd = ImageDraw.Draw(_glow)
    _gd.ellipse([W*0.18, H*0.62, W*0.82, H*1.08], fill=70)
    from PIL import ImageFilter as _IF
    _glow = _glow.filter(_IF.GaussianBlur(160))
    scene = Image.composite(Image.new("RGB", (W, H), (122, 76, 34)), scene, _glow)
    # kinare par halki sunehri rekha — saaf, sajawat bas itni
    _bd = ImageDraw.Draw(scene)
    _bd.rounded_rectangle([46, 46, W-46, H-46], 28, outline=(198, 158, 92), width=3)

    def frame(t):
        fr = scene.copy()   # saaf sthir background, koi harkat nahi — shayari hi bole
        d = ImageDraw.Draw(fr, "RGBA")
        # upar chhota sa unwaan
        ft = font(SERIF_M, 46); txt = "— थका हूँ, पर रुका नहीं —"
        tw_ = d.textlength(txt, font=ft)
        d.text(((W-tw_)/2, 150), txt, font=ft, fill=(255, 226, 160, 215))

        # misre mushaira andaaz mein: purane upar halke, chal raha bada serif
        cur = -1
        for i, s in enumerate(starts):
            if t >= s - 0.4: cur = i
        base_y = 760
        for i, m in enumerate(misre):
            if i > cur: break
            s = starts[i]
            fade = ease(clamp((t - (s - 0.4)) / 1.1))
            if i == cur:
                f = font(SERIF_B, 72)
                # shabd dheere-dheere ujagar (awaaz ke saath)
                words = m.split()
                weights = [max(2, len(w.strip(",।"))) for w in words]
                elapsed = clamp((t - s) / durs[i]) * sum(weights)
                # do panktio mein baanto
                lines, line = [], []
                for wi, wd in enumerate(words):
                    trial = " ".join(w for _, w in line + [(wi, wd)])
                    if d.textlength(trial, font=f) > 920 and line:
                        lines.append(line); line = []
                    line.append((wi, wd))
                if line: lines.append(line)
                y = base_y + i * 150 - (len(lines)-1) * 55
                acc = 0; alphas = []
                for wt in weights:
                    alphas.append(clamp((elapsed - acc) / wt))
                    acc += wt
                for ln in lines:
                    widths = [d.textlength(w, font=f) for _, w in ln]
                    tot = sum(widths) + 30 * (len(ln)-1)
                    x = (W - tot) / 2
                    for (wi, wd), ww in zip(ln, widths):
                        a = int(255 * fade * (0.18 + 0.82 * alphas[wi]))
                        d.text((x, y), wd, font=f, fill=(255, 244, 214, a),
                               stroke_width=2, stroke_fill=(0, 0, 10, int(a*0.8)))
                        x += ww + 30
                    y += 112
                # sunehri lakeer misre ke neeche, awaaz ke saath badhti
                lw = max(14.0, 420 * clamp((t - s) / durs[i]))
                d.rounded_rectangle([(W-lw)/2, base_y + i*150 + 118, (W+lw)/2,
                                     base_y + i*150 + 124], 3, fill=(255, 196, 64, 200))
            else:
                f = font(SERIF_M, 54)
                w_ = d.textlength(m, font=f)
                d.text(((W-w_)/2, base_y + i*150), m, font=f, fill=(235, 228, 210, 130))
        if t >= voice_end + 0.2:
            a = ease(clamp((t - voice_end - 0.2) / 0.8))
            draw_center(d, "माँ की दुआएँ साथ हैं...", font(SERIF_B, 64), 1560,
                        (255, 226, 160, int(255*a)), stroke=2, sfill=(0,0,10,int(200*a)))
        brand(d)
        return fr

    encode(os.path.join(OUTDIR, "snapbakchod_shayari_v3.mp4"), total, inputs, fc, frame)

if __name__ == "__main__":
    os.makedirs(ASSETS, exist_ok=True)
    which = sys.argv[1] if len(sys.argv) > 1 else "both"
    if which in ("comedy", "both"): comedy()
    if which in ("shayari", "both"): shayari()
