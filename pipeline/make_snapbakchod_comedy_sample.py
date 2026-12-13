#!/usr/bin/env python3
"""
SnapBakchod dusri sample reel — comedy/situation (hostel + mummy-phone), bina kisi paid AI ke.
- Asal stock photo background (Pexels portrait), Ken Burns movement + scene crossfade
- Bolti Hindi awaaz: Google Translate TTS (gTTS endpoint, free), pitch natural (koi shift nahi)
- Shabd-dar-shabd karaoke caption highlight (har line ki apni voice clip => timing sync)
- Halka synth music (piano-arpeggio + pad), voice ke neeche
- Hook pehle 2 sec bada, phir top banner ban jata hai
- Full HD 1080x1920, H.264 High / yuv420p / limited / faststart, WhatsApp layak size

Chalao:
  python3 make_snapbakchod_sample.py
  python3 make_snapbakchod_sample.py --out /path/reel.mp4   # shayari neeche LINES mein badlo
Assets output ke paas assets/ mein cache hote hain (dobara chalane par download nahi).
"""
import argparse, math, os, subprocess, sys, urllib.parse, urllib.request
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter

W, H, FPS = 1080, 1920, 30
DEV_B = "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf"
DEV_XB = "/usr/share/fonts/truetype/noto/NotoSansDevanagari-ExtraBold.ttf"
LAT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

HOOK = "मम्मी का\nफोन आया!"
HOOK_SUB = "और मैं हॉस्टल में सो रहा था..."
BRAND = "@snapbakchod"

# 4 line student-life shayari (funny + halki emotional) + har line ka scene (Pexels photo id)
LINES = [
    ("मम्मी बोलीं — बेटा, खाना खा लिया?", 699122),        # phone par Hello
    ("मैं नींद में बोला — हाँ मम्मी, दाल-रोटी खाई!", 3771069),  # hostel mein sota student
    ("सच ये था — मैगी भी उधार की थी,", 1907228),          # noodles ka bowl
    ("और वो भी रूममेट खा गया था!", 1231230),              # hanste dost (punch line)
]
GAP = 0.38          # lines ke beech saans
LEAD = 0.45         # pehli awaaz se pehle hook ka pal
TAIL = 1.6          # aakhri line ke baad brand/end card ka pal
FADE = 0.45         # scene crossfade

def clamp(v, a=0.0, b=1.0): return max(a, min(b, v))
def ease(t): t = clamp(t); return t * t * (3 - 2 * t)
def font(p, s): return ImageFont.truetype(p, s)

def fetch(url, path, min_size=5000):
    if os.path.exists(path) and os.path.getsize(path) > min_size:
        return path
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    data = urllib.request.urlopen(req, timeout=60).read()
    if len(data) <= min_size:
        raise RuntimeError(f"download chhota aaya: {url} ({len(data)} bytes)")
    open(path, "wb").write(data)
    return path

def tts_hi(text, path):
    """gTTS wala free endpoint; pitch natural rakha hai, koi shift nahi."""
    q = urllib.parse.quote(text)
    return fetch(f"https://translate.google.com/translate_tts?ie=UTF-8&client=tw-ob&tl=hi&q={q}",
                 path, min_size=3000)

def bg_photo(pid, assets):
    return fetch(
        f"https://images.pexels.com/photos/{pid}/pexels-photo-{pid}.jpeg"
        f"?auto=compress&cs=tinysrgb&w=1440&h=2560&fit=crop",
        os.path.join(assets, f"bg_{pid}_portrait.jpg"))

def duration(path):
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path])
    return float(out)

# ---------------- music synth (halka, copyright-free) ----------------
def make_music(path, dur):
    sr = 44100
    n = int(dur * sr)
    t = np.arange(n) / sr
    sig = np.zeros(n)
    # Am - F - C - G pad + piano jaisi arpeggio
    chords = [[261.63, 329.63, 392.0], [196.0, 246.94, 293.66],
              [220.0, 261.63, 329.63], [174.61, 220.0, 261.63]]
    bar = dur / 4.0
    for ci, ch in enumerate(chords):
        s = int(ci * bar * sr); m = min(int(bar * sr), n - s)
        seg = np.arange(m) / sr
        env = np.minimum(1, seg * 1.5) * np.minimum(1, (bar - seg) * 1.5)
        for f in ch:
            sig[s:s+m] += np.sin(2*np.pi*f*seg) * env * 0.045
        sig[s:s+m] += np.sin(2*np.pi*ch[0]/2*seg) * env * 0.05
        # arpeggio notes
        arp = [ch[0]*2, ch[1]*2, ch[2]*2, ch[1]*2]
        step = bar / 8
        for i in range(8):
            ss = s + int(i * step * sr)
            mm = min(int(0.55 * sr), n - ss)
            if mm <= 0: continue
            seg2 = np.arange(mm) / sr
            f = arp[i % 4]
            tone = (np.sin(2*np.pi*f*seg2) + 0.35*np.sin(2*np.pi*f*2*seg2)
                    + 0.12*np.sin(2*np.pi*f*3*seg2)) * np.exp(-seg2 * 6) * 0.11
            sig[ss:ss+mm] += tone
    fade = int(0.8 * sr)
    sig[-fade:] *= np.linspace(1, 0, fade)
    sig[:int(0.3*sr)] *= np.linspace(0, 1, int(0.3*sr))
    import wave
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(sig, -1, 1) * 32767).astype(np.int16).tobytes())
    return path

# ---------------- frame banana ----------------
def prepare_scene(path):
    im = Image.open(path).convert("RGB")
    # portrait 1080x1920 ke hisaab se cover-crop, Ken Burns ke liye 22% extra bada rakho
    tw, th = int(W * 1.22), int(H * 1.22)
    scale = max(tw / im.width, th / im.height)
    im = im.resize((int(im.width * scale) + 1, int(im.height * scale) + 1), Image.LANCZOS)
    x = (im.width - tw) // 2; y = (im.height - th) // 2
    im = im.crop((x, y, x + tw, y + th))
    im = ImageEnhance.Color(im).enhance(1.12)
    im = ImageEnhance.Contrast(im).enhance(1.06)
    im = ImageEnhance.Brightness(im).enhance(0.92)
    return im

def ken_burns(scene, prog, idx):
    """prog 0..1 scene ke andar; baari-baari zoom-in / zoom-out + halka pan."""
    sw, sh = scene.size
    if idx % 2 == 0:      # zoom in
        z = 1.0 + 0.16 * ease(prog)
        cx = 0.5 + 0.04 * (prog - 0.5)
        cy = 0.46 - 0.03 * prog
    else:                 # zoom out
        z = 1.16 - 0.16 * ease(prog)
        cx = 0.5 - 0.04 * (prog - 0.5)
        cy = 0.44 + 0.03 * prog
    cw, ch = int(W * 1.22 / z), int(H * 1.22 / z)
    x = int(clamp(cx * sw - cw / 2, 0, sw - cw))
    y = int(clamp(cy * sh - ch / 2, 0, sh - ch))
    return scene.crop((x, y, x + cw, y + ch)).resize((W, H), Image.BILINEAR)

def shade_overlay():
    """Upar-neeche dark gradient taaki text saaf padhe, beech mein photo dikhe."""
    ov = Image.new("L", (1, H), 0)
    px = []
    for y in range(H):
        top = max(0.0, 1 - y / 620) ** 1.6 * 165
        bot = max(0.0, (y - (H - 980)) / 980) ** 1.5 * 205
        px.append(int(min(215, top + bot)))
    ov.putdata(px)
    ov = ov.resize((W, H))
    black = Image.new("RGB", (W, H), (5, 6, 18))
    return black, ov

SHADE_BLACK, SHADE_MASK = shade_overlay()

def draw_center(d, text, f, y, fill, stroke=0, sfill=(0, 0, 0), lh=1.28):
    for ln in text.split("\n"):
        w = d.textlength(ln, font=f)
        d.text(((W - w) / 2, y), ln, font=f, fill=fill, stroke_width=stroke, stroke_fill=sfill)
        y += f.size * lh
    return y

def karaoke(img, words, word_prog, y_center):
    """Current line ke shabd; bola gaya shabd peela+bada pill, baaki safed/halke."""
    d = ImageDraw.Draw(img, "RGBA")
    f = font(DEV_B, 66)
    # wrap into visual lines (max 880px)
    lines, cur = [], []
    for i, wd in enumerate(words):
        trial = " ".join(w for _, w in cur + [(i, wd)])
        if d.textlength(trial, font=f) > 880 and cur:
            lines.append(cur); cur = []
        cur.append((i, wd))
    if cur: lines.append(cur)
    lh = 66 * 1.55
    y = y_center - lh * len(lines) / 2
    cur_idx = min(len(words) - 1, int(word_prog * len(words))) if word_prog < 1 else len(words) - 1
    for line in lines:
        widths = [d.textlength(w, font=f) for _, w in line]
        total = sum(widths) + 30 * (len(line) - 1)
        x = (W - total) / 2
        d.rounded_rectangle([x - 36, y - 18, x + total + 36, y + 66 + 34], 44, fill=(8, 8, 24, 158))
        for (i, wd), ww in zip(line, widths):
            if i == cur_idx and word_prog < 1:
                # highlight pill + peela shabd, halka pop
                d.rounded_rectangle([x - 14, y - 8, x + ww + 14, y + 66 + 24], 30, fill=(255, 196, 0, 235))
                d.text((x, y), wd, font=f, fill=(24, 16, 0, 255))
            elif i < cur_idx or word_prog >= 1:
                d.text((x, y), wd, font=f, fill=(255, 255, 255, 255))
            else:
                d.text((x, y), wd, font=f, fill=(255, 255, 255, 165))
            x += ww + 30
        y += lh

def render(out, assets):
    os.makedirs(assets, exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)

    # voice clips har line ki alag => karaoke timing pakki
    clips, durs = [], []
    for i, (text, pid) in enumerate(LINES):
        p = tts_hi(text, os.path.join(assets, f"comedy_voice_line{i+1}.mp3"))
        clips.append(p); durs.append(duration(p))
        print(f"line {i+1}: {durs[-1]:.2f}s  {text}")
    starts, tcur = [], LEAD
    for d_ in durs:
        starts.append(tcur); tcur += d_ + GAP
    total = tcur - GAP + TAIL
    print(f"total duration ~ {total:.2f}s")

    scenes = [prepare_scene(bg_photo(pid, assets)) for _, pid in LINES]
    music = make_music(os.path.join(assets, "comedy_music.wav"), total)

    # ---- audio: voice clips sahi samay par + halka music neeche ----
    inputs = []
    for c in clips: inputs += ["-i", c]
    inputs += ["-i", music]
    fc = []
    for i, s in enumerate(starts):  # input 0 = rawvideo, awaaz 1 se shuru
        fc.append(f"[{i+1}:a]aresample=44100,adelay={int(s*1000)}|{int(s*1000)},volume=1.15[v{i}]")
    fc.append(f"[{len(clips)+1}:a]aresample=44100,volume=0.55[mus]")
    mix_in = "".join(f"[v{i}]" for i in range(len(clips))) + "[mus]"
    fc.append(f"{mix_in}amix=inputs={len(clips)+1}:duration=first:dropout_transition=0,"
              f"alimiter=limit=0.95[aout]")
    # duration=first galat hoga (pehli clip chhoti) -> longest + trim
    fc[-1] = (f"{mix_in}amix=inputs={len(clips)+1}:duration=longest:dropout_transition=0:normalize=0,"
              f"atrim=0:{total:.3f},alimiter=limit=0.95[aout]")

    cmd = (["ffmpeg", "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
           + inputs
           + ["-filter_complex", ";".join(fc),
              "-map", "0:v", "-map", "[aout]",
              "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p",
              "-vf", "scale=in_range=pc:out_range=tv,format=yuv420p",
              "-color_range", "tv", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-r", str(FPS), "-crf", "20", "-preset", "medium",
              "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2",
              "-t", f"{total:.3f}", "-movflags", "+faststart", out])
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    nframes = int(total * FPS)
    for fi in range(nframes):
        t = fi / FPS
        # kaunsi line chal rahi hai / scene
        li = 0
        for i, s in enumerate(starts):
            if t >= s - FADE: li = i
        s_start = starts[li]
        s_end = (starts[li + 1] if li + 1 < len(starts) else total)
        prog = clamp((t - (s_start - FADE)) / max(0.1, (s_end - s_start + FADE)))
        frame = ken_burns(scenes[li], prog, li)
        # pichle scene se crossfade
        if li > 0 and t < s_start + FADE * 0.4:
            a = clamp((t - (s_start - FADE)) / (FADE * 1.4))
            prev = ken_burns(scenes[li - 1], 1.0, li - 1)
            frame = Image.blend(prev, frame, ease(a))
        frame = Image.composite(SHADE_BLACK, frame, SHADE_MASK)
        d = ImageDraw.Draw(frame, "RGBA")

        # progress bar
        d.rectangle([0, 0, W, 10], fill=(255, 255, 255, 60))
        d.rectangle([0, 0, W * t / total, 10], fill=(255, 196, 0, 255))

        # hook: pehle 2 sec bada pop, phir chhota top banner
        if t < 2.3:
            pop = ease(clamp(t / 0.35))
            size = int(96 * (0.72 + 0.28 * pop))
            fh = font(DEV_XB, size)
            y = draw_center(d, HOOK, fh, 250, (255, 209, 64, 255), stroke=3, sfill=(10, 8, 0, 255))
            draw_center(d, HOOK_SUB, font(DEV_B, 52), y + 26, (255, 255, 255, 255),
                        stroke=2, sfill=(0, 0, 0, 255))
        else:
            fb = font(DEV_B, 44)
            txt = "मम्मी का फोन आया!"
            tw = d.textlength(txt, font=fb)
            d.rounded_rectangle([(W-tw)/2 - 34, 64, (W+tw)/2 + 34, 64 + 84], 42, fill=(8, 8, 24, 150))
            d.text(((W - tw) / 2, 80), txt, font=fb, fill=(255, 209, 64, 255))

        # karaoke: current line (awaaz ke saath), gap mein pichli line poori safed
        cur = None
        for i, s in enumerate(starts):
            if s - 0.05 <= t <= s + durs[i] + GAP:
                cur = i
        if cur is not None and t < starts[-1] + durs[-1] + 0.15:
            words = []
            for tok in LINES[cur][0].split():
                if tok == "—" and words: words[-1] += " —"   # dash alag shabd na bane
                else: words.append(tok)
            # shabd timing: akshar-bhaar se (lambe shabd ko zyada samay)
            weights = [max(2, len(w.strip(",!?।—"))) for w in words]
            elapsed = clamp((t - starts[cur]) / durs[cur]) * sum(weights)
            acc, wprog = 0, 1.0
            for wi, wt in enumerate(weights):
                if elapsed < acc + wt:
                    wprog = (wi + (elapsed - acc) / wt) / len(words)
                    break
                acc += wt
            karaoke(frame, words, wprog, 1420)
            # line dots
            for i in range(len(LINES)):
                cx = W/2 + (i - (len(LINES)-1)/2) * 46
                col = (255, 196, 0, 255) if i == cur else (255, 255, 255, 110)
                d.ellipse([cx-11, 1628, cx+11, 1650], fill=col)
        elif t >= starts[-1] + durs[-1] + 0.15:
            # end card: punch line dobara + brand bada
            a = ease(clamp((t - (starts[-1] + durs[-1])) / 0.5))
            draw_center(d, "हॉस्टल वाला सच!\nमम्मी को कौन बताए?", font(DEV_XB, 80), 1180,
                        (255, 209, 64, int(255 * a)), stroke=3, sfill=(10, 8, 0, int(255 * a)))

        # brand watermark
        fbr = font(LAT_B, 46)
        bw = d.textlength(BRAND, font=fbr)
        d.rounded_rectangle([(W-bw)/2 - 30, H-168, (W+bw)/2 + 30, H-88], 40, fill=(0, 0, 0, 130))
        d.text(((W - bw) / 2, H - 152), BRAND, font=fbr, fill=(255, 255, 255, 240))

        proc.stdin.write(frame.tobytes())
        if fi % 90 == 0:
            print(f"frame {fi}/{nframes} ({t:.1f}s)")
    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        sys.exit(f"ffmpeg fail rc={rc}")
    print(f"OK {out}  {os.path.getsize(out)/1048576:.2f} MB  ~{total:.1f}s")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.expanduser(
        "~/workspace/management_app/output/system_v1/snapbakchod_comedy_sample.mp4"))
    a = ap.parse_args()
    assets = os.path.join(os.path.dirname(os.path.abspath(a.out)), "assets")
    render(a.out, assets)
