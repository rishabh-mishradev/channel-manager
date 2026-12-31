"""Gaane se DO alag MP4 — system wiring (ChatGPT Gate 6, 14 Dec).

Ek hi asal ACE gaana (audio) + per-line asal photo background se:
  long   = 1920x1080 16:9, poora gaana, YouTube ke liye
  teaser = 1080x1920 9:16, zyada se zyada 30s, Instagram ke liye
Ek file dono jagah kabhi nahi — alag bytes, alag SHA-256, alag
ffprobe jaanch har ek par. Ek bhi fail = status preview-ready nahi,
wajah saaf. Descriptor (p0_amal.song_outputs) saboot nahi hai;
saboot sirf asal MP4 + ffprobe hai.

16:9 frame: portrait photo ko kaat/upscale karke dhundhla karne ke
bajaye wahi photo poori unchai par beech mein, peeche usi ka blurred
bada roop (fill) — photo asal rehti hai, kinare khaali kaale nahi.
Lyrics screen par Rishabh ke Roman shabd, ek line ek samay,
shabd-dar-shabd reveal. Teaser (Batch28): asal alignment ho toh
line-start se shuru hone wala sabse zyada shabd-ghanatva (word
density) wala 30s hissa — audio bhi usi offset se seek hota hai,
lyrics/audio desync nahi. Alignment na ho toh estimated timing par
pehle 30s hi (energy/hook ka jhootha daava nahi), samay jhootha
nahi kheenchta.
"""
import hashlib
import os
import re
import stat
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

TEASER_MAX_SEC = 30.0
# container rounding ki chhoot — render -t 30 par hi rukta hai
TEASER_PROBE_MAX_SEC = 30.5
LONG_MAX_SEC = 600.0  # 1 Jan: ACE ka documented max (10 min)
XFADE = 0.30

# Hardening / safety limits
MAX_LINES = 2000
MAX_LABEL_LEN = 200
MAX_STEM_LEN = 80
MAX_FILE_SIZE = 1 << 30          # 1 GiB
MAX_IMAGE_PIXELS = 50_000_000    # 50 MP
MAX_BG_COUNT = 2000
MAX_BG_SOURCE_LEN = 200

# Bidi / zero-width control characters that are dangerous in labels
# (spoofing / hidden text).  ZWJ (U+200D) and ZWNJ (U+200C) are
# intentionally allowed because they are required for Devanagari
# conjuncts.
_BIDI_CONTROL_CODEPOINTS = frozenset({
    0x200E, 0x200F,          # LRM, RLM
    0x202A, 0x202B, 0x202C, 0x202D, 0x202E,  # LRE, RLE, PDF, LRO, RLO
    0x2066, 0x2067, 0x2068, 0x2069,  # LRI, RLI, FSI, PDI
    0x061C,                   # ALM
})
_ZERO_WIDTH_BANNED = frozenset({0x200B, 0xFEFF, 0x2060})  # ZWSP, BOM, WJ

# Characters that must be escaped inside an ffmpeg filter argument.
_FF_FILTER_SPECIAL = frozenset("':,;[]()%!^|&<>={}$@#`~*?")


def _regular_file_size(path):
    """Return size of a regular, non-symlink file, or raise ValueError."""
    if not isinstance(path, str) or not path:
        raise ValueError("path must be a non-empty string")
    if os.path.islink(path):
        raise ValueError("symlink not allowed")
    try:
        st = os.stat(path)
    except OSError:
        raise ValueError("file unreadable")
    if not stat.S_ISREG(st.st_mode):
        raise ValueError("not a regular file")
    if st.st_size < 0 or st.st_size > MAX_FILE_SIZE:
        raise ValueError("file too large")
    return st.st_size


def _sha256_file(path):
    _regular_file_size(path)
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return "sha256-" + h.hexdigest()


def _cover(img, w, h):
    """Cover-crop image to (w,h) with Lanczos downscale/upscale."""
    from PIL import Image

    if isinstance(w, bool) or isinstance(h, bool):
        raise ValueError("dimensions must be ints")
    if not isinstance(w, int) or not isinstance(h, int):
        raise ValueError("dimensions must be ints")
    if w <= 0 or h <= 0:
        raise ValueError("dimensions must be positive")
    if not hasattr(img, "width") or not hasattr(img, "height"):
        raise ValueError("image object malformed")
    scale = max(w / img.width, h / img.height)
    big = img.resize((int(img.width * scale) + 1,
                      int(img.height * scale) + 1),
                     Image.LANCZOS)
    x = (big.width - w) // 2
    y = (big.height - h) // 2
    return big.crop((x, y, x + w, y + h))


def _frame(img, w, h):
    """Ek background ko target frame mein. Portrait photo -> 16:9 mein
    blurred fill + beech mein poori photo; 9:16 mein seedha cover.
    Neeche dark scrim taaki lyrics padhe jayein."""
    from PIL import Image, ImageDraw, ImageFilter, ImageOps

    if not isinstance(w, int) or not isinstance(h, int) or w <= 0 or h <= 0:
        raise ValueError("frame dimensions invalid")
    if not hasattr(img, "width") or not hasattr(img, "height"):
        raise ValueError("image object malformed")
    if img.width * img.height > MAX_IMAGE_PIXELS:
        raise ValueError("image too large")

    try:
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Exception:
        raise ValueError("EXIF processing failed")

    if w > h and img.height > img.width:
        bg = _cover(img, w, h).filter(ImageFilter.GaussianBlur(48))
        fg_h = h
        fg_w = max(2, int(img.width * fg_h / img.height))
        fg = img.resize((fg_w, fg_h), Image.LANCZOS)
        bg.paste(fg, ((w - fg_w) // 2, 0))
        frame = bg
    else:
        frame = _cover(img, w, h)

    # scrim: neeche ka hissa gehra (lyrics zone), upar halka
    overlay = Image.new("L", (1, h), 0)
    px = overlay.load()
    for y in range(h):
        t = y / max(h - 1, 1)
        px[0, y] = int(215 * max(0.0, (t - 0.45) / 0.55) ** 1.3
                       + 70 * max(0.0, (0.18 - t) / 0.18))
    overlay = overlay.resize((w, h))
    black = Image.new("RGB", (w, h), (4, 4, 10))
    frame = Image.composite(black, frame, overlay)
    return frame


def _validate_label_safe(label, field="label", max_len=MAX_LABEL_LEN):
    if not isinstance(label, str):
        raise ValueError(f"{field} must be string")
    if len(label) > max_len:
        raise ValueError(f"{field} too long")
    if any(ord(c) < 32 and c not in "\n\t" for c in label):
        raise ValueError(f"{field} contains control characters")
    for ch in label:
        o = ord(ch)
        if o in _BIDI_CONTROL_CODEPOINTS or o in _ZERO_WIDTH_BANNED:
            raise ValueError(
                f"{field} contains bidi/zero-width control characters")
        if 0xD800 <= o <= 0xDFFF:
            raise ValueError(f"{field} contains lone surrogate")
    return label


def _pill(frame, label):
    import reel_factory as rf
    from PIL import ImageDraw, ImageFont

    label = _validate_label_safe(label, "pill label")
    if not hasattr(frame, "width") or not hasattr(frame, "height"):
        raise ValueError("frame malformed")

    w, h = int(frame.width), int(frame.height)
    if w <= 0 or h <= 0:
        raise ValueError("frame dimensions invalid")

    d = ImageDraw.Draw(frame, "RGBA")
    size = 40 if h > w else 36
    font = ImageFont.truetype(rf.SANS, size)
    tw = d.textlength(label, font=font)

    if h > w:
        from safe_zones import ZONES_9X16, check_box
        # Canonical 1080x1920 space mein fit check — safety lock.
        zx, zy, zw, zh = ZONES_9X16["safe"]
        if not check_box((zx, zy, tw + 96, size + 32), "9x16")["ok"]:
            raise ValueError("pill label outside safe zone")
        # Frame size ke hisaab se scale (same factor as _word_layout).
        sx, sy = w / 1080, h / 1920
        x0, y0 = round(zx * sx), round(zy * sy)
        pw, ph = int((tw + 96) * sx), int((size + 32) * sy)
    else:
        x0, y0 = 48, 64
        pw, ph = tw + 96, size + 32
        sx, sy = 1.0, 1.0

    dot_r = max(6, int(14 * min(sx, sy)))
    dot_cx, dot_cy = x0 + round(38 * sx), y0 + round(36 * sy)
    rf._rr(d, [x0, y0, x0 + pw, y0 + ph], 36,
           fill=(8, 10, 24, 165), outline=(255, 196, 96, 200),
           width=max(1, int(2 * min(sx, sy))))
    d.ellipse([dot_cx - dot_r, dot_cy - dot_r,
               dot_cx + dot_r, dot_cy + dot_r],
              fill=(255, 140, 40, 255))
    d.text((x0 + round(68 * sx), y0 + ph // 2), label, font=font,
           fill=(255, 244, 224), anchor="lm")
    return frame


def _word_layout(line, w, h):
    """Line ke shabd target frame ke caption zone mein, centre.
    Returns (boxes, fontsize); box = {word,word_index,x,y}.

    Guarantee-B 28 Dec: lambi line par pehle size 42 par ruk kar
    "lyrics line too long" crash hota tha, aur akela lamba shabd
    pehle hi size par "word too long" de deta tha (chhota font
    try hi nahi hota tha). Ab font chhota hota hai (16 tak),
    row caption zone ke andar badhti hai, akela shabd phir bhi
    chauda ho toh tukdo mein split hota hai (word_index se
    timing bandha rahega) — layout crash kabhi nahi.
    """
    import reel_factory as rf
    from PIL import Image, ImageDraw, ImageFont

    if not isinstance(line, str) or not line.strip():
        raise ValueError("empty lyrics line")
    _validate_label_safe(line.strip(), "lyrics line", max_len=2000)
    if isinstance(w, bool) or isinstance(h, bool):
        raise ValueError("layout dimensions invalid")
    if not isinstance(w, int) or not isinstance(h, int) or w <= 0 or h <= 0:
        raise ValueError("layout dimensions invalid")

    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    base = 82 if h > w else 64
    # Devanagari par wahi font jo reel caption use karta hai,
    # warna square (tofu) aata tha.
    font_path = rf._caption_font_path("song", line)

    if h > w:
        from safe_zones import ZONES_9X16
        zx, zy, zw, zh = ZONES_9X16["caption"]
        sx, sy = w / 1080, h / 1920
        zone_x, zone_y = round(zx * sx), round(zy * sy)
        zone_w, zone_h = round(zw * sx), round(zh * sy)
        max_w = int(zone_w * 0.96)
        avail_h = zone_h
    else:
        zone_x, zone_y = 0, 0
        zone_w, zone_h = w, h
        max_w = int(w * 0.86)
        avail_h = int(h * 0.36)

    words = line.split()
    if not words:
        raise ValueError("empty lyrics line")

    chosen = None
    for size in range(base, 15, -2):
        font = ImageFont.truetype(font_path, size)
        space = probe.textlength(" ", font=font)
        tokens = rf._caption_tokens(words, probe, font, max_w,
                                    allow_split=size <= 24)
        if tokens is None:
            continue
        rows = rf._caption_rows(tokens, space, max_w)
        chosen = (size, space, rows)
        line_h = int(size * 1.32)
        if len(rows) <= max(2, avail_h // max(1, line_h)):
            break
    size, space, rows = chosen
    line_h = int(size * 1.32)
    y = (zone_y + (zone_h - line_h * len(rows)) // 2
         if h > w else int(h * 0.76) - line_h * len(rows) // 2)
    # Zone se bahar kabhi nahi: aakhri haal mein upar se chipka do
    # (rows zone se zyada hon toh neeche ka hissa zone ke andar
    # rakhna upar wale se zyada zaroori hai — caption padhna hai).
    if h > w:
        y = max(zone_y, min(y, zone_y + zone_h - line_h * len(rows)))
    else:
        y = max(0, y)
    boxes = []
    for row, row_w in rows:
        x = zone_x + (zone_w - row_w) / 2
        for word, wi, ww in row:
            boxes.append({"word": word, "word_index": wi,
                          "x": round(x), "y": y})
            x += ww + space
        y += line_h
    return boxes, size


def _ff_path(path, base):
    """Escape a path for use inside an ffmpeg filter argument.

    ffmpeg filter grammar treats ``:`` `,`` ``;`` ``[`` ``]`` ``'``
    ``(`` ``)`` ``%`` ``!`` ``^`` ``|`` ``&`` ``<`` ``>`` ``=``
    ``{`` ``}`` ``$`` ``@`` ``#`` `` ` `` ``~`` ``*`` ``?`` as
    special.  Escape all of them so a path like ``x:y,z[0].txt``
    cannot break out of the filter or inject new filter clauses.
    """
    try:
        rel = os.path.relpath(path, base)
    except ValueError:            # alag drive — asal path hi do
        rel = str(path)
    rel = rel.replace("\\", "/")
    return "".join("\\" + ch if ch in _FF_FILTER_SPECIAL else ch
                   for ch in rel)


def _pan_expressions(n, dur):
    """Segment n ke crop pan expressions (x, y) — Mercury motion
    draft (15 Dec) ka sudhra roop. Pehle sirf horizontal pan tha,
    y centre par bandha. Ab diagonal pan: x poori 1.1x chaudaai,
    y aadhi amplitude centre ke aas-paas — poora vertical pan
    (draft wala) pill/chehra upar-neeche kaat deta, isliye y
    (ih-oh) ke 1/4..3/4 ke beech hi chalta hai. Direction har
    segment badalti hai taaki long video ek-ranga na lage."""
    if isinstance(n, bool) or not isinstance(n, int) or n < 0:
        raise ValueError("segment index invalid")
    if isinstance(dur, bool) or not isinstance(dur, (int, float)):
        raise ValueError("segment duration invalid")
    dur = float(dur)
    if not (dur > 0 and dur < float("inf")):
        raise ValueError("segment duration invalid")
    fwd_x = n % 2 == 0
    fwd_y = (n // 2) % 2 == 0
    x = (f"(iw-ow)*t/{dur}" if fwd_x
         else f"(iw-ow)*(1-t/{dur})")
    y = (f"(ih-oh)*(0.25+0.5*t/{dur})" if fwd_y
         else f"(ih-oh)*(0.75-0.5*t/{dur})")
    return x, y


def _xfade_filter(durations):
    """Segment durations -> (filter_complex, total_sec).
    transition=dissolve (fadeblack har boundary par kaala dip
    deta tha). Har duration XFADE se badi honi chahiye warna
    offset/total hisaab galat — fail closed."""
    if not isinstance(durations, list) or not durations:
        raise ValueError("durations must be a non-empty list")
    durs = []
    for i, d in enumerate(durations):
        if isinstance(d, bool) or not isinstance(d, (int, float)):
            raise ValueError(f"segment {i} duration invalid")
        d = float(d)
        if not (d > 0 and d < float("inf")):
            raise ValueError(f"segment {i} duration invalid")
        if len(durations) > 1 and d <= XFADE:
            raise ValueError(
                f"segment {i} duration {d}s must exceed XFADE {XFADE}s")
        durs.append(d)
    if len(durs) == 1:
        return "[0:v]format=yuv420p[vout]", round(durs[0], 3)
    parts, prev, offset = [], "0:v", 0.0
    for i in range(1, len(durs)):
        offset += durs[i - 1] - XFADE
        out = f"vx{i}"
        parts.append(f"[{prev}][{i}:v]xfade=transition=dissolve"
                     f":duration={XFADE}:offset={offset:.2f}[{out}]")
        prev = out
    total = round(sum(durs) - XFADE * (len(durs) - 1), 3)
    return ";".join(parts) + f";[{prev}]format=yuv420p[vout]", total


def _merge_short_segments(raw):
    """<=0.4s segment padosi mein milao (Guarantee-B item 4).

    raw = [(line_idx, dur, word_timings_or_None), ...] kram mein.
    Chhota segment akela xfade (0.30s) ke saath hisaab bigaadta
    tha: strict long par poora gaana ValueError se band, teaser
    par line chup-chaap gayab aur total window se kam (desync).
    Ab lagatar segment tab tak ek group mein judte hain jab tak
    group >0.4s na ho; group ka caption/photo uski aakhri line
    ka hoga aur uske shabd-samay group ke andar sahi offset par
    khiskenge. Aakhir ke bache chhote hisse pichhle segment mein
    milenge. Kul samay jyon ka tyon rehta hai — koi samay gayab
    nahi, koi crash nahi. Return [(idx, dur, timings_or_None)].
    """
    merged, group, group_dur = [], [], 0.0
    for idx, dur, timings in raw:
        if dur <= 0:
            continue
        group.append((idx, dur, timings))
        group_dur += dur
        if group_dur > 0.4:
            last_idx, last_dur, last_timings = group[-1]
            shift = group_dur - last_dur
            if last_timings is not None and shift > 0:
                dur_r = round(group_dur, 3)
                last_timings = [{
                    "start": round(min(max(
                        float(t["start"]) + shift, 0.0), dur_r), 3),
                    "end": round(min(max(
                        float(t["end"]) + shift, 0.0), dur_r), 3),
                } for t in last_timings]
            merged.append((last_idx, round(group_dur, 3),
                           last_timings))
            group, group_dur = [], 0.0
    if group:
        if merged:
            idx, dur, timings = merged[-1]
            merged[-1] = (idx, round(dur + group_dur, 3), timings)
        else:
            last_idx, _last_dur, last_timings = group[-1]
            merged.append((last_idx, round(group_dur, 3),
                           last_timings))
    return merged


def _aligned_segments(lines, alignment, audio_dur, window_sec,
                      strict_all=False, offset_sec=0.0):
    """Asal alignment se segment timing, ya None agar alignment
    istemal-layak nahi. Mercury draft ka assumed structure
    (alignment[idx]['start']) galat tha — asal roop
    song_lyric_alignment ka hai: {status:'ALIGNED', lines:[
    {display_text,start,end,words:[{display_word,start,end}]}]}.
    Segment i line i ke start se agli line ke start tak chalta
    hai (pehla 0 se, aakhri audio ke ant tak) taaki intro/gap
    mein bhi photo+lyrics rahein aur shabd apne asal samay par
    chamkein. Kuch bhi mismatch ho toh None — caller estimated
    timing par jayega aur timing_source sach bolega, jhootha
    'sung-verified' nahi."""
    if isinstance(offset_sec, bool) or \
            not isinstance(offset_sec, (int, float)):
        return None
    offset_sec = float(offset_sec)
    if not (0.0 <= offset_sec < float("inf")):
        return None
    if not isinstance(alignment, dict):
        return None
    if alignment.get("status") != "ALIGNED":
        return None
    alines = alignment.get("lines")
    if not isinstance(alines, list) or len(alines) != len(lines):
        return None
    starts, word_map = [], {}
    prev_end = 0.0
    for i, (line, aline) in enumerate(zip(lines, alines)):
        if not isinstance(aline, dict):
            return None
        _disp = aline.get("display_text")
        if not isinstance(_disp, str) or _disp.strip() != line.strip():
            return None
        start, end = aline.get("start"), aline.get("end")
        for v in (start, end):
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                return None
            if not (0 <= float(v) < float("inf")):
                return None
        start, end = float(start), float(end)
        # Alignment duration (audio_report) aur ffprobe duration
        # mein pal-bhar ka antar ho sakta hai — 1s tak ka antar
        # clamp karo, usse zyada asal mismatch hai, None.
        # Guarantee3: alignment gate 30ms tak line overlap maaf
        # karta hai, render wahi overlap par None de kar sahi
        # gaana quality-gate par gira deta tha — ek hi chhoot
        # yahan bhi, usse zyada overlap ab bhi None.
        if end <= start or end > audio_dur + 1.0 \
                or start < prev_end - 0.03:
            return None
        end = min(end, audio_dur)
        prev_end = max(prev_end, end)
        words = aline.get("words")
        # Guarantee3: standalone viram token ("dil se — baat",
        # "।", "...") alignment ke normalized shabdon mein
        # nahi hota, par line.split() mein hota hai — ginati
        # mismatch par poora alignment None ho jata tha aur
        # ALIGNED gaana estimated timing par gate fail hota
        # tha. Viram token ko padosi shabdon ke beech bandha
        # antar milega (missing-token wala hi niyam); asal
        # shabd ginati mismatch ab bhi None hai.
        _disp_tokens = line.split()
        _sung_idx = [k for k, tok in enumerate(_disp_tokens)
                     if any(c.isalnum() for c in tok)]
        if not isinstance(words, list) \
                or len(words) != len(_sung_idx):
            return None
        _sung_timings = []
        for wd in words:
            if not isinstance(wd, dict):
                return None
            ws, we = wd.get("start"), wd.get("end")
            for v in (ws, we):
                if isinstance(v, bool) \
                        or not isinstance(v, (int, float)):
                    return None
                if not (0 <= float(v) < float("inf")):
                    return None
            ws, we = float(ws), float(we)
            if we < ws or ws < start or we > end + 1.0:
                return None
            we = min(we, end)
            ws = min(ws, we)
            _sung_timings.append((ws, we))
        timings = []
        _si = 0
        for _k in range(len(_disp_tokens)):
            if _k in _sung_idx:
                timings.append(_sung_timings[_si])
                _si += 1
            else:
                _prev_e = (_sung_timings[_si - 1][1]
                           if _si > 0 else start)
                _next_s = (_sung_timings[_si][0]
                           if _si < len(_sung_timings) else end)
                timings.append((min(_prev_e, _next_s),
                                max(_prev_e, _next_s)))
        starts.append(start)
        word_map[i] = timings
    if offset_sec + window_sec > audio_dur + 1e-6:
        return None
    win_start, win_end = offset_sec, offset_sec + window_sec
    raw = []
    for i in range(len(lines)):
        seg_start = 0.0 if i == 0 else starts[i]
        seg_end = starts[i + 1] if i + 1 < len(lines) else audio_dur
        if seg_end <= win_start:
            continue
        if seg_start >= win_end:
            break
        cut_start = max(seg_start, win_start)
        dur = min(seg_end, win_end) - cut_start
        if dur <= 0:
            continue
        dur_r = round(dur, 3)
        raw.append((i, dur, [
            {"start": round(min(max(ws - cut_start, 0.0), dur_r), 3),
             "end": round(min(max(we - cut_start, 0.0), dur_r), 3)}
            for ws, we in word_map[i]]))
    # <=0.4s segment padosi mein milega, poora gaana band nahi
    # hoga (strict_all par bhi) — kul samay aur baaki line ka
    # sync jyon ka tyon rehta hai.
    merged = _merge_short_segments(raw)
    if not merged:
        return None
    segs = [(i, dur) for i, dur, _t in merged]
    seg_words = {i: t for i, _dur, t in merged if t is not None}
    return segs, round(sum(dur for _i, dur in segs), 3), seg_words


def _drawtext_chain(line, duration, tmp, w, h, word_timings=None):
    """Shabd-dar-shabd: current sunehra, pehle wale cream.
    word_timings diya ho toh wahi asal alignment samay, warna
    reel_factory ka estimated hisaab."""
    import reel_factory as rf
    import uuid

    if isinstance(duration, bool) or not isinstance(duration, (int, float)):
        raise ValueError("invalid duration for drawtext")
    duration = float(duration)
    if not (duration > 0 and duration < float("inf")):
        raise ValueError("invalid duration for drawtext")
    if isinstance(w, bool) or isinstance(h, bool):
        raise ValueError("drawtext dimensions invalid")
    if not isinstance(w, int) or not isinstance(h, int) or w <= 0 or h <= 0:
        raise ValueError("drawtext dimensions invalid")

    _san_song = rf.sanitize_caption_lines([line])
    if not _san_song:
        return ""
    if word_timings is None:
        line = _san_song[0]
    boxes, size = _word_layout(line, w, h)
    timings = (word_timings if word_timings is not None
               else rf.word_timings(line, duration))

    # Guarantee-B: split hue lambe shabd ke tukde boxes mein zyada
    # hote hain; timing asal shabd ki hai, box word_index se
    # bandhega. Timings shabd se kam hon (estimated cap) toh
    # bache shabd bache samay mein pace se bandhenge, crash nahi.
    words = line.split()
    if not isinstance(timings, list) or len(timings) > len(words):
        raise ValueError("word timings mismatch")
    if len(timings) < len(words):
        _last_end = 0.25
        if timings and isinstance(timings[-1], dict) and isinstance(
                timings[-1].get("end"), (int, float)):
            _last_end = float(timings[-1]["end"])
        if not timings or _last_end >= duration - 1e-9:
            _step = (duration * 0.72) / len(words)
            timings = [{
                "start": round(0.25 + i * _step, 3),
                "end": round(duration if i + 1 == len(words)
                             else 0.25 + (i + 1) * _step, 3),
            } for i in range(len(words))]
        else:
            _n_pad = len(words) - len(timings)
            _step = (duration - _last_end) / _n_pad
            timings = list(timings) + [{
                "start": round(_last_end + j * _step, 3),
                "end": round(duration if j + 1 == _n_pad
                             else _last_end + (j + 1) * _step, 3),
            } for j in range(_n_pad)]
    for idx, tm in enumerate(timings):
        if not isinstance(tm, dict):
            raise ValueError("word timing malformed")
        start, end = tm.get("start"), tm.get("end")
        if (isinstance(start, bool) or isinstance(end, bool)
                or not isinstance(start, (int, float))
                or not isinstance(end, (int, float))):
            raise ValueError("word timing non-numeric")
        start_f, end_f = float(start), float(end)
        if not (start_f >= 0 and end_f >= 0
                and start_f <= duration and end_f <= duration
                and start_f <= end_f):
            raise ValueError("word timing out of bounds")

    box_timings = []
    for i, box in enumerate(boxes):
        wi = box.get("word_index", i) if isinstance(box, dict) else i
        if isinstance(wi, bool) or not isinstance(wi, int) \
                or not (0 <= wi < len(timings)):
            raise ValueError("box word_index galat hai")
        box_timings.append(timings[wi])

    # Unique run identifier to avoid collisions across segments
    uid = uuid.uuid4().hex
    parts = []
    for i, (box, tm) in enumerate(zip(boxes, box_timings)):
        tf = os.path.join(tmp, f"w{w}x{h}_{uid}_{i}.txt")
        try:
            fd = os.open(tf, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(box["word"])
        except OSError:
            raise ValueError("textfile creation failed")

        _regular_file_size(tf)

        base = (f"drawtext=fontfile="
                f"{_ff_path(rf._caption_font_path('song', line), tmp)}"
                f":textfile={_ff_path(tf, tmp)}"
                f":fontsize={size}:x={box['x']}:y={box['y']}"
                ":shadowcolor=black@0.92:shadowx=0:shadowy=4"
                ":borderw=4:bordercolor=black@0.85")
        _u = f"min(1\\,(t-{tm['start']})/0.20)"
        fade = f"({_u})*({_u})*(3-2*({_u}))"
        parts.append(f"{base}:fontcolor=0xFFD166"
                     f":enable='between(t,{tm['start']},{tm['end']})'"
                     f":alpha='{fade}'")
        if tm["end"] < duration:
            parts.append(f"{base}:fontcolor=0xFFF8EB"
                         f":enable='between(t,{tm['end']},{duration})'"
                         ":alpha='1'")
    return ",".join(parts)


def _segments_for(lines, audio_dur, window_sec, strict_all=False,
                  offset_sec=0.0):
    """(line_idx, duration) list window ke andar. Line ka hissa
    window se bahar ho toh kata hua hissa hi chalega.

    strict_all=True is used for the long video. Guarantee-B:
    <=0.4s segment par poora gaana band nahi hoga — woh padosi
    segment mein mil jayega (_merge_short_segments), kul samay
    jyon ka tyon rahega.
    """
    if not isinstance(lines, list) or not lines:
        raise ValueError("lines must be a non-empty list")
    if not isinstance(audio_dur, (int, float)) or isinstance(audio_dur, bool):
        raise ValueError("audio duration must be numeric")
    audio_dur = float(audio_dur)
    if not (audio_dur > 0 and audio_dur < float("inf")):
        raise ValueError("audio duration must be finite positive")
    if not isinstance(window_sec, (int, float)) or isinstance(window_sec, bool):
        raise ValueError("window must be numeric")
    window_sec = float(window_sec)
    if not (window_sec > 0 and window_sec < float("inf")):
        raise ValueError("window must be finite positive")

    if isinstance(offset_sec, bool) or \
            not isinstance(offset_sec, (int, float)):
        raise ValueError("offset must be numeric")
    offset_sec = float(offset_sec)
    if not (0.0 <= offset_sec < float("inf")):
        raise ValueError("offset must be finite non-negative")
    if offset_sec + window_sec > audio_dur + 1e-6:
        raise ValueError("offset+window audio duration se bahar hai")
    each = audio_dur / len(lines)
    raw = []
    for i in range(len(lines)):
        start, end = i * each, (i + 1) * each
        if end <= offset_sec:
            continue
        if start >= offset_sec + window_sec:
            break
        dur = min(end, offset_sec + window_sec) - max(start, offset_sec)
        if dur > 0:
            raw.append((i, dur, None))
    merged = _merge_short_segments(raw)
    segs = [(i, dur) for i, dur, _t in merged]
    return segs, round(sum(dur for _i, dur in segs), 3)



def _teaser_segments(lines, alignment, audio_dur, window_sec):
    """Teaser ke liye (offset, segs, total, seg_words).

    Batch28 (Mercury TEASER-BEST-SEGMENT draft, asal code se sudhra):
    draft ka alignment.lines[].start object-roop galat tha — asal
    roop dict hai {status:'ALIGNED', lines:[{display_text,start,end,
    words:[{start,end}]}]} (_aligned_segments yahi jaanchta hai).
    Draft ka score=total bhi galat tha: total shabd-sankhya nahi,
    segment avadhi (seconds) hai — har candidate par ~window, isliye
    chunav bekaar hota. Yahan score asal alignment ke un shabdon ki
    sankhya hai jinka start window ke andar hai. Hook/chorus/RMS
    energy ka koi metadata code mein hai hi nahi, isliye uska daava
    nahi — sirf shabd-ghanatva, tie par pehle wala offset.
    Candidate sirf 0 aur line-start hain (line beech se nahi kategi);
    draft ka 1s grid fallback NAHI liya: alignment bina shabd-samay
    hi nahi, grid par score invent karna hota — estimated par
    offset=0 (purana vyavhaar). Koi bhi gadbad -> offset=0 wala
    asal raasta, gate dheela nahi (total<3 caller par ab bhi raise).
    """
    aligned0 = _aligned_segments(lines, alignment, audio_dur, window_sec)
    if aligned0 is None:
        segs, total = _segments_for(lines, audio_dur, window_sec)
        return 0.0, segs, total, {}
    if window_sec >= audio_dur:
        segs, total, seg_words = aligned0
        return 0.0, segs, total, seg_words

    # C29: chorus = dohraayi hui line; teaser wahan se shuru ho
    # jahan chorus/hook hai, sirf shabd-ghanatva se nahi.
    _line_counts = {}
    for _ln in lines:
        _k = str(_ln).strip().lower()
        _line_counts[_k] = _line_counts.get(_k, 0) + 1
    _chorus_starts = [
        float(aline["start"]) for aline in alignment["lines"]
        if _line_counts.get(
            str(aline.get("display_text") or "").strip().lower(), 0) > 1
        and isinstance(aline.get("start"), (int, float))]

    def _score(offset):
        end = offset + window_sec
        base = sum(1 for aline in alignment["lines"]
                   for wd in aline["words"]
                   if offset <= float(wd["start"]) < end)
        chorus_bonus = 1000 if any(
            offset <= cs < end for cs in _chorus_starts) else 0
        return base + chorus_bonus

    best_offset, best = 0.0, aligned0
    best_score = _score(0.0)
    for aline in alignment["lines"]:
        cand = float(aline["start"])
        if cand <= 0.0 or cand + window_sec > audio_dur + 1e-6:
            continue
        try:
            aligned = _aligned_segments(lines, alignment, audio_dur,
                                        window_sec, offset_sec=cand)
        except Exception:
            continue
        if aligned is None or not aligned[0]:
            continue
        score = _score(cand)
        if score > best_score:
            best_offset, best, best_score = cand, aligned, score
    segs, total, seg_words = best
    return best_offset, segs, total, seg_words


def _safe_stem(raw):
    s = str(raw)
    # Append a short digest of the raw value so that distinct inputs
    # (e.g. "a/b" vs "a_b") never map to the same stem.
    digest = hashlib.sha256(s.encode("utf-8", "replace")).hexdigest()[:8]
    s = s.replace("..", "").replace("/", "_").replace("\\", "_")
    s = "".join(ch for ch in s if ch.isalnum() or ch in "-_.")
    s = s[:MAX_STEM_LEN - 9].strip(".")
    return (s or "song") + "_" + digest


def _validate_bgs(bgs):
    from PIL import Image

    if not isinstance(bgs, list):
        raise ValueError("backgrounds must be a list")
    if not bgs or len(bgs) > MAX_BG_COUNT:
        raise ValueError("background count invalid")

    validated = []
    for item in bgs:
        if isinstance(item, str):
            if not item:
                raise ValueError("background path invalid")
            _regular_file_size(item)
            try:
                img = Image.open(item)
                img.load()
            except Exception:
                raise ValueError("background image corrupt or unreadable")
        elif hasattr(item, "width") and hasattr(item, "height"):
            img = item
            try:
                img.load()
            except Exception:
                raise ValueError("background image object unreadable")
        else:
            raise ValueError("background must be PIL Image or path string")

        if img.width <= 0 or img.height <= 0:
            raise ValueError("background image size invalid")
        if img.width * img.height > MAX_IMAGE_PIXELS:
            raise ValueError("background image too large")
        validated.append(img)
    return validated


def _validate_bg_source(src):
    if src is None:
        src = ""
    if not isinstance(src, str):
        raise ValueError("background_source must be a string")
    if len(src) > MAX_BG_SOURCE_LEN:
        raise ValueError("background_source too long")
    if any(ord(c) < 32 and c not in "\t" for c in src):
        raise ValueError("background_source contains control characters")
    _validate_label_safe(src, "background_source")
    return src


def _open_image_strict(path):
    from PIL import Image

    if not isinstance(path, str) or not path:
        raise ValueError("image path invalid")
    if os.path.islink(path) or not os.path.isfile(path):
        raise ValueError("image path must be regular file")
    try:
        img = Image.open(path)
        img.load()
    except Exception:
        raise ValueError("image corrupt or unreadable")
    if img.width <= 0 or img.height <= 0:
        raise ValueError("image size invalid")
    if img.width * img.height > MAX_IMAGE_PIXELS:
        raise ValueError("image too large")
    return img


def _cleanup_partial_files(out_dir, stem):
    """Remove any MP4/PNG artifacts for both long and teaser.
    Only regular, non-symlink files are removed."""
    for key in ("long", "teaser"):
        mp4 = os.path.join(out_dir, f"{stem}-{key}.mp4")
        try:
            st = os.lstat(mp4)
        except FileNotFoundError:
            st = None
        if st is not None and stat.S_ISREG(st.st_mode):
            try:
                os.remove(mp4)
            except OSError:
                pass  # C49:CLEANUP

        try:
            for entry in os.listdir(out_dir):
                starts = (entry.startswith(f"{stem}-{key}-")
                          or entry.startswith(f".{stem}-{key}-"))
                if starts and (entry.endswith(".png") or entry.endswith(".mp4")):
                    full = os.path.join(out_dir, entry)
                    try:
                        st = os.lstat(full)
                    except FileNotFoundError:
                        continue
                    if stat.S_ISREG(st.st_mode):
                        try:
                            os.remove(full)
                        except OSError:
                            pass  # C49:CLEANUP
        except OSError:
            pass  # C49:CLEANUP


def _scrub_reason(text):
    if not isinstance(text, str):
        text = str(text)
    text = re.sub(r'(?i)(bearer\s+)[A-Za-z0-9._~+/-]+',
                  r'\1[REDACTED]', text)
    text = re.sub(r'\b(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b',
                  '[REDACTED]', text)
    text = re.sub(r'\b(AKIA[0-9A-Z]{16})\b',
                  '[REDACTED]', text)
    text = re.sub(r'\b(aws_secret_access_key|secret_access_key)\s*[:=]\s*\S+',
                  r'\1=[REDACTED]', text, flags=re.I)
    text = re.sub(r'\b(sk-[A-Za-z0-9_-]{12,})\b',
                  '[REDACTED]', text)
    text = re.sub(r'\b(gsk_[A-Za-z0-9_-]{20,})\b',
                  '[REDACTED]', text)
    text = re.sub(r'\b(AIza[0-9A-Za-z_-]{20,})\b',
                  '[REDACTED]', text)
    text = re.sub(r'\b(\d{8,10}:[A-Za-z0-9_-]{35})\b',
                  '[REDACTED]', text)
    text = re.sub(r'(?i)\b((?:x-api-key|api[_-]?key|apikey|api_token|'
                  r'access_token|auth_token))\s*[:=]\s*\S+',
                  r'\1=[REDACTED]', text)
    text = re.sub(r'(?i)([a-z][a-z0-9+.-]*://)[^/\s:@]+:[^/\s@]+@',
                  r'\1[REDACTED]:[REDACTED]@', text)
    text = re.sub(r'(?<![\w])/(?:[A-Za-z0-9._~-]+/)+[A-Za-z0-9._~-]+',
                  '[PATH]', text)
    text = re.sub(r'(?i)\b[a-z]:\\[^"\s<>|?*]+',
                  '[PATH]', text)
    text = re.sub(r'-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----',
                  '[REDACTED]', text, flags=re.S)
    text = re.sub(r'\b[A-Za-z0-9+/_-]{40,}\b',
                  '[REDACTED]', text)
    return text


# Batch22 adaptation vs draft, verified against real code:
# reel_factory.backgrounds() manifest entries carry an absolute
# "path" (song_photo_gate opens it) and a "prompt" of ~750-920
# chars.  The draft scrubbed paths to "[PATH]" and capped every
# string at MAX_LABEL_LEN=200, which would have blocked every
# real snap song render.  So: manifest strings get their own
# cap, path/hash values stay verbatim (secret patterns still
# redact them), and sensitive key names redact regardless of
# the value's shape.
MAX_MANIFEST_ENTRIES = 2000
MAX_MANIFEST_STR_LEN = 4000
MAX_MANIFEST_DEPTH = 4
_SENSITIVE_MANIFEST_KEY = re.compile(
    r"(?i)(api[_-]?key|apikey|access[_-]?token|auth[_-]?token|"
    r"secret|password|passwd|credential|private[_-]?key)")
_VERBATIM_MANIFEST_KEYS = frozenset(
    {"path", "sha256", "audio_sha", "audio_sha256", "hash",
     "prompt_sha256", "prompt"})  # C27: sha/prompt verbatim, scrub sirf dikhane par


def _validate_manifest_str(value, path):
    if len(value) > MAX_MANIFEST_STR_LEN:
        raise ValueError(f"{path} too long")
    for ch in value:
        o = ord(ch)
        if o < 32 and ch not in "\n\t":
            raise ValueError(f"{path} contains control characters")
        if o in _BIDI_CONTROL_CODEPOINTS or o in _ZERO_WIDTH_BANNED:
            raise ValueError(
                f"{path} contains bidi/zero-width control characters")
        if 0xD800 <= o <= 0xDFFF:
            raise ValueError(f"{path} contains lone surrogate")
    return value


def _sanitize_manifest_value(value, path, key="", depth=0):
    if depth > MAX_MANIFEST_DEPTH:
        raise ValueError(f"{path} nested too deep")
    if _SENSITIVE_MANIFEST_KEY.search(key or ""):
        return "[REDACTED]"
    if isinstance(value, str):
        _validate_manifest_str(value, path)
        if key in _VERBATIM_MANIFEST_KEYS:
            # Real local paths / sha256 hex stay verbatim; only a
            # secret-shaped value is redacted (generic long-token
            # and [PATH] scrub rules would break the photo gate).
            if re.search(
                    r"(?i)(bearer\s+\S+|ghp_[A-Za-z0-9]{20,}|"
                    r"github_pat_\S+|AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9_-]{12,}|"
                    r"gsk_[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{20,}|"
                    r"\d{8,10}:[A-Za-z0-9_-]{35}|"
                    r"(?:api[_-]?key|access_token)\s*[:=])", value):
                return "[REDACTED]"
            return value
        return _scrub_reason(value)
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            raise ValueError(f"{path} non-finite number")
        return value
    if isinstance(value, list):
        if len(value) > MAX_MANIFEST_ENTRIES:
            raise ValueError(f"{path} too many entries")
        return [_sanitize_manifest_value(v, f"{path}[{i}]", "", depth + 1)
                for i, v in enumerate(value)]
    if isinstance(value, dict):
        if len(value) > 50:
            raise ValueError(f"{path} too many keys")
        clean = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise ValueError(f"{path} key must be string")
            _validate_manifest_str(k, f"{path}.key")
            clean[k] = _sanitize_manifest_value(
                v, f"{path}.{k}", k, depth + 1)
        return clean
    raise ValueError(f"{path} has unsupported type")


def _validate_photo_manifest(manifest):
    if manifest is None:
        return []
    if not isinstance(manifest, list):
        raise ValueError("photo_manifest must be a list")
    if len(manifest) > MAX_MANIFEST_ENTRIES:
        raise ValueError("photo_manifest too many entries")
    result = []
    for i, entry in enumerate(manifest):
        if isinstance(entry, dict):
            result.append(_sanitize_manifest_value(
                entry, f"photo_manifest[{i}]"))
        elif isinstance(entry, str):
            _validate_manifest_str(entry, f"photo_manifest[{i}]")
            result.append(_scrub_reason(entry))
        else:
            raise ValueError(f"photo_manifest[{i}] must be dict or string")
    return result


def _segment_vf(w, h, pan_x, pan_y, caption_chain):
    """Segment ka vf filter — khaali caption chain par bhi sahi.

    Guarantee-B: sanitize ke baad caption khaali ho (hook/meta
    line) toh _drawtext_chain "" deta hai; pehle vf mein
    "crop...,,unsharp..." banta tha aur ffmpeg khaali filter par
    crash hota tha. Ab khaali chain caption-skip hai, baaki
    filter jyon ke tyon chalte hain.
    """
    parts = [f"crop={w}:{h}:x='{pan_x}':y='{pan_y}'"]
    if isinstance(caption_chain, str) and caption_chain.strip():
        parts.append(caption_chain)
    parts.append("unsharp=5:5:0.55:5:5:0.0")
    parts.append("eq=saturation=1.10:contrast=1.05")
    parts.append("format=yuv420p")
    return ",".join(parts)


def _song_motion_vf(w, h, n, seg_dur, caption_chain):
    """Supersampled 30fps smoothstep zoompan for jitter-free song video."""
    frames = max(1, int(round(float(seg_dur) * 30)))
    denom = max(frames - 1, 1)
    t_expr = f"min(1\\,on/{denom})"
    eased = f"({t_expr})*({t_expr})*(3-2*({t_expr}))"
    if n % 2 == 0:
        z = f"1.0+0.09*({eased})"
        direction = 1
    else:
        z = f"1.09-0.09*({eased})"
        direction = -1
    x = f"(iw-iw/zoom)/2+{direction}*0.35*((iw-iw/zoom)/2)*(2*({eased})-1)"
    y = f"(ih-ih/zoom)/2-0.25*((ih-ih/zoom)/2)*(2*({eased})-1)"
    sw, sh = int(round(w * 1.5)), int(round(h * 1.5))
    parts = [
        f"scale={sw}:{sh}:flags=lanczos",
        f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps=30",
    ]
    if isinstance(caption_chain, str) and caption_chain.strip():
        parts.append(caption_chain)
    parts.append("unsharp=5:5:0.55:5:5:0.0")
    parts.append("eq=saturation=1.10:contrast=1.05")
    parts.append("format=yuv420p")
    return ",".join(parts)


def _render_one(spec_key, spec, audio_path, lines, bgs, out_dir, stem,
                audio_dur, label, alignment=None, simple=False,
                title=None, channel=None):
    # Real spec key -> expected exact spec values.
    expected_kinds = {"long": "song_long", "teaser": "song_teaser"}
    expected_dims = {"long": (1920, 1080), "teaser": (1080, 1920)}
    expected_platforms = {"long": "youtube", "teaser": "instagram"}
    expected_aspects = {"long": "16:9", "teaser": "9:16"}

    if spec_key not in expected_kinds:
        raise ValueError("unknown spec key")
    if not isinstance(spec, dict):
        raise ValueError("spec must be dict")

    for key in ("w", "h"):
        val = spec.get(key)
        if isinstance(val, bool) or not isinstance(val, int) or val <= 0:
            raise ValueError("spec dimension invalid")
    w, h = spec["w"], spec["h"]
    if (w, h) != expected_dims[spec_key]:
        raise ValueError("spec dimension mismatch")

    for key in ("platform", "kind", "aspect"):
        val = spec.get(key)
        if not isinstance(val, str) or not val:
            raise ValueError("spec string field invalid")

    if spec["kind"] != expected_kinds[spec_key]:
        raise ValueError("spec kind mismatch")
    if spec["platform"] != expected_platforms[spec_key]:
        raise ValueError("spec platform mismatch")
    if spec["aspect"] != expected_aspects[spec_key]:
        raise ValueError("spec aspect mismatch")
    if spec_key == "teaser" and spec.get("max_sec") != TEASER_MAX_SEC:
        raise ValueError("teaser max_sec mismatch")

    if isinstance(audio_dur, bool) or not isinstance(audio_dur, (int, float)):
        raise ValueError("audio duration invalid")
    audio_dur = float(audio_dur)
    if not (audio_dur > 0 and audio_dur < float("inf")):
        raise ValueError("audio duration invalid")

    # Early rejection: long video must not exceed LONG_MAX_SEC.
    # Without this we would render the whole thing and only then fail
    # the probe — wasting quota and time.
    if spec_key == "long" and audio_dur > LONG_MAX_SEC:
        raise ValueError("audio duration exceeds maximum for long video")

    window = (min(TEASER_MAX_SEC, audio_dur) if spec_key == "teaser"
              else audio_dur)
    offset_sec = 0.0
    if spec_key == "teaser":
        offset_sec, segs, total, seg_words = _teaser_segments(
            lines, alignment, audio_dur, window)
    else:
        aligned = _aligned_segments(lines, alignment, audio_dur, window,
                                    strict_all=True)
        if aligned is not None:
            segs, total, seg_words = aligned
        else:
            segs, total = _segments_for(lines, audio_dur, window,
                                        strict_all=True)
            seg_words = {}
    if not segs or total < 3:
        raise ValueError(f"{spec_key}: gaana bahut chhota "
                         f"({audio_dur}s) — MP4 nahi banega")

    if not isinstance(bgs, list) or not bgs:
        raise ValueError("backgrounds list empty")
    if not isinstance(label, str) or not label:
        raise ValueError("label invalid")

    from PIL import Image

    with tempfile.TemporaryDirectory(prefix=f"song_{spec_key}_") as tmp:
        seg_files, durations = [], []
        created_pngs = []
        mp4_tmp = None
        mp4_replaced = False
        try:
            for n, (idx, dur) in enumerate(segs):
                frame = _pill(_frame(bgs[idx % len(bgs)], w, h), label)
                big = frame.resize((int(w * 1.1), int(h * 1.1)),
                                   Image.LANCZOS)
                png = os.path.join(out_dir, f"{stem}-{spec_key}-{idx}.png")
                png_tmp = None
                try:
                    fd, png_tmp = tempfile.mkstemp(
                        dir=out_dir,
                        prefix=f".{stem}-{spec_key}-{idx}-",
                        suffix=".png")
                    os.close(fd)
                    big.save(png_tmp)

                    try:
                        st = os.lstat(png)
                    except FileNotFoundError:
                        st = None
                    if st is not None and not stat.S_ISREG(st.st_mode):
                        raise ValueError("output png path must be a regular file or absent")

                    os.replace(png_tmp, png)
                    png_tmp = None
                    created_pngs.append(png)
                finally:
                    if png_tmp is not None:
                        try:
                            os.unlink(png_tmp)
                        except OSError:
                            pass  # C49:CLEANUP

                seg = os.path.join(tmp, f"seg{n}.mp4")
                # 4th trial B5: xfade overlap total ghata deta tha,
                # aakhri audio kat jata tha aur har line photo/
                # caption apne audio se pehle aata tha. Har segment
                # (aakhri chhod kar) XFADE lamba banao taaki
                # transition asal line-seema par pade, total wahi.
                seg_dur = dur + (XFADE if n < len(segs) - 1 else 0)
                cap_chain = _drawtext_chain(
                    lines[idx], dur, tmp, w, h,
                    word_timings=seg_words.get(idx))
                if simple:
                    pan_x, pan_y = _pan_expressions(n, seg_dur)
                    vf = _segment_vf(w, h, pan_x, pan_y, cap_chain)
                    cmd = ["ffmpeg", "-y", "-v", "error", "-loop", "1",
                           "-framerate", "24", "-t", str(seg_dur), "-i", png,
                           "-vf", vf, "-c:v", "libx264",
                           "-crf", "23", "-preset", "veryfast", seg]
                else:
                    vf = _song_motion_vf(w, h, n, seg_dur, cap_chain)
                    cmd = ["ffmpeg", "-y", "-v", "error", "-i", png,
                           "-vf", vf, "-t", str(seg_dur), "-c:v", "libx264",
                           "-crf", "17", "-preset", "fast", seg]
                try:
                    subprocess.run(cmd, check=True, cwd=tmp, timeout=300)
                except subprocess.TimeoutExpired:
                    raise ValueError("ffmpeg segment render timed out")
                except subprocess.CalledProcessError:
                    raise ValueError("ffmpeg segment render failed")
                seg_files.append(seg)
                durations.append(seg_dur)

            filt, total = _xfade_filter(durations)
            if not simple:
                from motion_graphics import (accent_for, channel_name,
                                             final_overlay_chain)
                _mg_title = title or ""
                import reel_factory as _rf_font
                _mg_font = _rf_font._caption_font_path(
                    "song", _mg_title or "song")
                _mg = final_overlay_chain(
                    total, w, h, accent_for(channel or label),
                    title=_mg_title,
                    subtitle=channel_name(channel or label),
                    font=_mg_font, text_dir=tmp, kind="song")
                if _mg:
                    filt = filt.replace(
                        "format=yuv420p[vout]",
                        f"{_mg},format=yuv420p[vout]")

            inputs = []
            for s in seg_files:
                inputs += ["-i", s]

            mp4 = os.path.join(out_dir, f"{stem}-{spec_key}.mp4")
            fd, mp4_tmp = tempfile.mkstemp(
                dir=out_dir,
                prefix=f".{stem}-{spec_key}-",
                suffix=".mp4")
            os.close(fd)

            # 27 Dec: teaser beech gaane se kata jata hai — pehle seedha
            # shuru hota tha (click/pop). Halka 0.15s fade-in clarity ke liye.
            af = ("loudnorm=I=-14:TP=-1.5:LRA=11,alimiter=limit=0.89,"
                  + ("afade=t=in:st=0:d=0.15," if offset_sec > 0 else "")
                  + f"afade=t=out:st={max(total - 1.2, 0):.2f}:d=1.2")
            # Teaser offset par audio bhi wahi se seek: sirf segment
            # badalna lyrics/photo ko aage aur audio ko shuru par
            # chhod deta (desync). -ss input se pehle = usi input ka
            # seek, video inputs par asar nahi.
            audio_input = ((["-ss", f"{offset_sec:.3f}", "-i", audio_path]
                            if offset_sec > 0 else ["-i", audio_path]))
            # Teesri trial: 81s+ long 5M par 50MiB bucket seema
            # paar kar jata tha, upload fail, poora gaana dobara.
            # Duration ke hisaab se maxrate ghatao (44MiB lakshya).
            _mr = min(5_000_000, max(800_000, int(
                44 * 1024 * 1024 * 8 / max(total, 1)) - 192_000))
            cmd2 = ["ffmpeg", "-y", "-v", "error", *inputs, *audio_input,
                    "-filter_complex", filt,
                    "-map", "[vout]", "-map", f"{len(seg_files)}:a",
                    "-c:v", "libx264", "-crf", "23" if simple else "19",
                    "-maxrate", str(_mr),
                    "-bufsize", str(_mr * 2),
                    "-preset", "veryfast" if simple else "superfast",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                    "-af", af, "-t", f"{total:.2f}",
                    "-map_metadata", "-1", "-r", "24",
                    "-movflags", "+faststart", mp4_tmp]
            try:
                subprocess.run(cmd2, check=True,
                               timeout=max(600, min(7200, int(total * 10))))
            except subprocess.TimeoutExpired:
                raise ValueError("ffmpeg final render timed out")
            except subprocess.CalledProcessError:
                raise ValueError("ffmpeg final render failed")

            from media_probe import probe_media
            probe = probe_media(
                mp4_tmp, width=w, height=h, min_duration=3,
                max_duration=(TEASER_PROBE_MAX_SEC if spec_key == "teaser"
                              else LONG_MAX_SEC + 0.5))
            if not isinstance(probe, dict):
                raise ValueError("video probe returned non-dict")
            if probe.get("ok") is not True:
                problems = probe.get("problems")
                msg = "video probe failed"
                if isinstance(problems, list):
                    msg += ": " + "; ".join(str(p) for p in problems)
                raise ValueError(msg)

            pdur = probe.get("duration")
            if pdur is None or isinstance(pdur, bool):
                raise ValueError("probe duration invalid")
            try:
                pdur_f = float(pdur)
            except (TypeError, ValueError):
                raise ValueError("probe duration invalid")
            if not (pdur_f > 0 and pdur_f < float("inf")):
                raise ValueError("probe duration invalid")
            if spec_key == "teaser":
                if pdur_f > TEASER_PROBE_MAX_SEC:
                    raise ValueError("teaser duration exceeds limit")
            else:
                # Audio cap LONG_MAX_SEC render se pehle hai;
                # container rounding ki wahi 0.5s chhoot jo
                # teaser/derivative/acceptance par hai (ek kasauti).
                if pdur_f > LONG_MAX_SEC + 0.5:
                    raise ValueError("long duration exceeds limit")

            try:
                st = os.lstat(mp4)
            except FileNotFoundError:
                st = None
            if st is not None and not stat.S_ISREG(st.st_mode):
                raise ValueError("output mp4 path must be a regular file or absent")

            os.replace(mp4_tmp, mp4)
            mp4_tmp = None
            mp4_replaced = True

            _regular_file_size(mp4)
            byte_len = os.path.getsize(mp4)
            sha = _sha256_file(mp4)

            return {"platform": spec["platform"], "kind": spec["kind"],
                    "aspect": spec["aspect"], "width": w, "height": h,
                    "file": mp4, "artifact": os.path.basename(mp4),
                    "bytes": byte_len, "duration_sec": pdur_f,
                    "offset_sec": round(offset_sec, 3),
                    "sha256": sha, "probe": probe, "ok": True}

        except Exception:
            if mp4_replaced:
                try:
                    mp4 = os.path.join(out_dir, f"{stem}-{spec_key}.mp4")
                    st = os.lstat(mp4)
                    if stat.S_ISREG(st.st_mode):
                        os.remove(mp4)
                except OSError:
                    pass  # C49:CLEANUP
            if mp4_tmp is not None:
                try:
                    os.unlink(mp4_tmp)
                except OSError:
                    pass  # C49:CLEANUP
            for png in created_pngs:
                try:
                    st = os.lstat(png)
                except FileNotFoundError:
                    continue
                if stat.S_ISREG(st.st_mode):
                    try:
                        os.remove(png)
                    except OSError:
                        pass  # C49:CLEANUP
            raise


def render_song_outputs(job, lines, out_dir, audio_path, bgs=None,
                        bg_source="", vocal_report=None, alignment=None):
    """Do MP4 banao + dono ki ffprobe jaanch. Wapas:
    {status, outputs:{long,teaser}, quality, background_source,
     audio_sha256, duration_sec}
    status 'preview-ready' sirf jab dono probe pass + quality gate
    pass; warna 'preview-blocked-quality' + wajah outputs mein."""
    import p0_amal
    import reel_factory as rf
    from media_probe import probe_audio

    # ── job validation ────────────────────────────────────────────────
    if not isinstance(job, dict):
        raise ValueError("job must be a dict")
    if "id" in job:
        jid = job["id"]
        if isinstance(jid, bool) or not isinstance(jid, (str, int)):
            raise ValueError("invalid job id")
        jid_str = str(jid)
        if len(jid_str) > 64 or any(c in jid_str for c in "\n\r\t"):
            raise ValueError("invalid job id")
    if "channel" in job:
        ch = job["channel"]
        if not isinstance(ch, str) or not ch:
            raise ValueError("invalid channel")
        _validate_label_safe(ch, "channel")
    else:
        raise ValueError("channel is required")

    # Unknown channel must not silently fall back to SnapBakchod.
    if job["channel"] not in rf.CHANNEL_NAMES:
        raise ValueError(f"unknown channel: {job['channel']}")

    # ── lines validation ──────────────────────────────────────────────
    if not isinstance(lines, list):
        raise ValueError("lines must be a list, not a string or other kind")
    if not lines or len(lines) > MAX_LINES:
        raise ValueError("lyrics line count invalid")
    cleaned_lines = []
    for raw in lines:
        if not isinstance(raw, str):
            raise ValueError("lines must contain only strings")
        s = raw.strip()
        if not s:
            continue
        _validate_label_safe(s, "lyrics line", max_len=2000)
        cleaned_lines.append(s)
    if not cleaned_lines:
        raise ValueError("lyrics lines nahi — gaana video band")
    lines = cleaned_lines

    # ── out_dir validation ────────────────────────────────────────────
    if not isinstance(out_dir, str) or not out_dir:
        raise ValueError("out_dir must be a string")
    if os.path.islink(out_dir):
        raise ValueError("out_dir must not be a symlink")
    try:
        os.makedirs(out_dir, exist_ok=True)
    except OSError:
        raise ValueError("out_dir could not be created")
    if not os.path.isdir(out_dir) or os.path.islink(out_dir):
        raise ValueError("out_dir is not a directory")
    # Output-proof 15 Dec: relative out_dir + ffmpeg cwd=tmp par segment
    # input path toot jata tha (asal render fail). Hamesha absolute rakho.
    out_dir = os.path.abspath(out_dir)

    # ── audio_path validation and probe ────────────────────────────────
    if not isinstance(audio_path, str) or not audio_path:
        raise ValueError("audio path must be a string")
    if os.path.islink(audio_path):
        raise ValueError("audio path must not be a symlink")
    _regular_file_size(audio_path)
    audio_path = os.path.abspath(audio_path)

    try:
        apr = probe_audio(audio_path)
    except Exception as e:
        raise ValueError("probe_audio failed") from e
    if not isinstance(apr, dict):
        raise ValueError("probe_audio returned non-dict")
    if apr.get("ok") is not True:
        problems = apr.get("problems")
        msg = "gaana audio ffprobe fail"
        if isinstance(problems, list):
            msg += ": " + "; ".join(str(p) for p in problems)
        raise ValueError(msg)
    dur = apr.get("duration")
    if dur is None or isinstance(dur, bool):
        raise ValueError("invalid duration")
    try:
        audio_dur = float(dur)
    except (TypeError, ValueError):
        raise ValueError("invalid duration")
    if not (audio_dur > 0 and audio_dur < float("inf")):
        raise ValueError("invalid duration")
    # Batch22: >LONG_MAX_SEC pehle hi reject — backgrounds (photo
    # quota) aur render dono se pehle, sirf probe par nahi.
    if audio_dur > LONG_MAX_SEC:
        raise ValueError("audio duration exceeds maximum for long video")

    # C25: vocal/alignment fail par render/photo kharch 0 — gate
    # render ke BAAD faisla deta tha, dono MP4 + vision kharch ho
    # jata tha. Report diya ho aur fail ho toh yahin rukho.
    # Deterministic fallback (30 Dec run91 jad): shabd TTS
    # construction se pakke, alignment ALIGNED validator se
    # parkha — ye imaandaar label wala raasta hai, VOCAL_OK ka
    # jhootha daava nahi. Gate use tabhi maane jab route, audio
    # sha aur poora lyric match saboot saath ho; aadha saboot
    # fail-closed rahega.
    _det_ok = (
        isinstance(vocal_report, dict)
        and vocal_report.get("status") == "DETERMINISTIC_FALLBACK"
        and vocal_report.get("route") == "deterministic-shayari-song"
        and isinstance(vocal_report.get("audio_sha256"), str)
        and len(vocal_report["audio_sha256"]) == 64
        and isinstance(vocal_report.get("lyric_match"), dict)
        and vocal_report["lyric_match"].get("score") == 1.0
        and vocal_report["lyric_match"].get("missing_lines") == [])
    if isinstance(vocal_report, dict) and \
            vocal_report.get("status") != "VOCAL_OK" and not _det_ok:
        raise ValueError(
            "vocal gate fail — render/photo kharch 0: "
            + str(vocal_report.get("status")))
    if isinstance(alignment, dict) and \
            alignment.get("status") != "ALIGNED":
        raise ValueError(
            "alignment gate fail — render/photo kharch 0: "
            + str(alignment.get("status")))

    # ── backgrounds ───────────────────────────────────────────────────
    _bgs_injected = bgs is not None
    if bgs is None:
        bg_result = rf.backgrounds(job, len(lines), out_dir, lines)
        if not isinstance(bg_result, tuple) or len(bg_result) != 2:
            raise ValueError("backgrounds return malformed")
        bgs, bg_source = bg_result

    bgs = _validate_bgs(bgs)
    bg_source = _validate_bg_source(bg_source)

    # Batch16: injected backgrounds (test/internal raasta) file roop
    # mein save karke background_assets do, taaki generation_jobs
    # inhe visual asset bana kar song linkage ko de sake — bina-visual
    # BLOCKED niyam waisa hi rahega. Asal snap raasta (bgs=None,
    # photo_manifest wala) bilkul nahi badla: wahan manifest hi sach.
    background_assets = []
    if _bgs_injected:
        _bg_dir = os.path.join(out_dir, "assets")
        if os.path.islink(_bg_dir):
            raise ValueError("assets directory must not be a symlink")
        try:
            os.makedirs(_bg_dir, exist_ok=True)
        except OSError:
            raise ValueError("assets directory could not be created")
        if os.path.islink(_bg_dir):
            raise ValueError("assets directory must not be a symlink")
        for _i, _img in enumerate(bgs):
            _p = os.path.join(_bg_dir, f"song-bg-{_i + 1}.jpg")
            if os.path.islink(_p):
                raise ValueError("background asset path must not be a symlink")
            try:
                st = os.lstat(_p)
            except FileNotFoundError:
                st = None
            if st is not None and not stat.S_ISREG(st.st_mode):
                raise ValueError("background asset path must be a regular file or absent")
            fd, _tmp = tempfile.mkstemp(dir=_bg_dir, prefix=".song-bg-",
                                        suffix=".jpg")
            os.close(fd)
            try:
                _img.convert("RGB").save(_tmp, quality=92)
                os.replace(_tmp, _p)
            finally:
                try:
                    os.unlink(_tmp)
                except OSError:
                    pass  # C49:CLEANUP
            background_assets.append({
                "path": _p,
                "source": bg_source or "injected-background",
                "rights": "own-generated"})

    # WP7: hardcoded voice daava band — flags job se, sirf asal
    # jaanch True ho tabhi; timing_source sach bataega
    if isinstance(vocal_report, dict):
        _vocal = vocal_report.get("status") in ("VOCAL_OK", "DETERMINISTIC_FALLBACK")
        _voice = _vocal
    else:
        _voice = job.get("voice") is True
        _vocal = job.get("vocal_verified") is True
    if isinstance(alignment, dict):
        # Sirf status ka daava kaafi nahi — alignment asal mein
        # segment/word timing chala sake tabhi verified. Warna
        # gate fail-closed rahega, estimated par chup-chaap
        # preview-ready nahi banega.
        _align = _aligned_segments(lines, alignment, audio_dur,
                                   audio_dur) is not None
    else:
        _align = job.get("lyric_alignment_verified") is True
    # timing_source asal render ki sachchai: alignment object
    # timing chala raha ho tabhi sung-verified; sirf job flag
    # ho aur alignment na diya ho toh render estimated hai.
    timing_source = ("sung-verified"
                     if isinstance(alignment, dict) and _align
                     else "estimated")
    audio_meta = {"kind": "ace-step-generated-song", "file": audio_path,
                  "voice": _voice, "vocal_verified": _vocal,
                  "lyric_alignment_verified": _align,
                  "timing_source": timing_source}
    # Batch28: visual review producer (reel_factory) — review na
    # hon toh Gemini vision se bharo, fail par gate fail-closed.
    _raw_map = job.get("_raw_review_images") or {}
    _review_bgs = [_raw_map.get(_i, bgs[_i]) for _i in range(len(bgs))]
    rf.ensure_visual_reviews(job, _review_bgs, lines)
    gate = rf.quality_gate(
        _review_bgs, lines, "song", audio_meta, bg_source=bg_source,
        visual_reviews=job.get("visual_reviews"),
        photo_manifest=(job.get("photo_manifest")
                        if job.get("photo_manifest") else None))
    # Producer fail ki saaf wajah gate tak (17 Dec precise lane):
    # reel_factory caller jodta tha, song gate nahi — sirf generic
    # 'exact-image visual review missing' aata tha, asal route/HTTP
    # wajah dab jaati thi. Gate fail-closed barkarar.
    _vr_err = job.get("visual_review_error")
    if isinstance(gate, dict) and isinstance(_vr_err, str) \
            and _vr_err.strip():
        gate = dict(gate)
        gate["ok"] = False
        gate["reasons"] = list(gate.get("reasons") or []) + [
            "visual review producer fail: "
            + rf._scrub_secrets(_vr_err)[:rf.VISUAL_REVIEW_ERROR_MAX]]

    # ── quality gate strictness ────────────────────────────────────────
    if not isinstance(gate, dict):
        raise ValueError("quality gate malformed")
    ok_flag = gate.get("ok")
    if ok_flag is not True and ok_flag is not False:
        raise ValueError("quality gate ok must be boolean")
    gate_reasons = gate.get("reasons")
    if not isinstance(gate_reasons, list) or \
       not all(isinstance(r, str) for r in gate_reasons):
        raise ValueError("quality gate reasons must be list of strings")
    reasons = [_scrub_reason(r) for r in gate_reasons]
    gate_out = dict(gate)
    gate_out["reasons"] = reasons

    # ── spec validation ────────────────────────────────────────────────
    specs = p0_amal.song_outputs()
    if not isinstance(specs, dict):
        raise ValueError("song_outputs malformed")
    for key in ("long", "teaser"):
        if key not in specs or not isinstance(specs[key], dict):
            raise ValueError("song_outputs missing key or malformed")

    # ── stem and label ────────────────────────────────────────────────
    stem = _safe_stem(job.get("id") or "song")
    channel_name = rf.CHANNEL_NAMES[job["channel"]]
    label = f"{channel_name}  ·  {rf.KIND_LABELS.get('song', 'Gaana')}"
    label = _validate_label_safe(label, "label")

    # ── photo_manifest validation ─────────────────────────────────────
    photo_manifest = _validate_photo_manifest(job.get("photo_manifest"))

    # ── render both ───────────────────────────────────────────────────
    from concurrent.futures import ThreadPoolExecutor

    outputs = {}
    errors = {}
    from motion_graphics import clean_text as _mg_clean
    _song_title = _mg_clean(
        job.get("topic") or job.get("title") or "", 64)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = {key: pool.submit(_render_one, key, specs[key],
                                 audio_path, lines, bgs, out_dir,
                                 stem, audio_dur, label,
                                 alignment=alignment,
                                 simple=job.get("_render_simple") is True,
                                 title=_song_title,
                                 channel=job.get("channel"))
                for key in ("long", "teaser")}
        for key, fut in futs.items():
            try:
                outputs[key] = fut.result()
            except Exception as e:
                errors[key] = e

    if errors:
        _cleanup_partial_files(out_dir, stem)
        first = next(iter(errors.values()))
        raise ValueError("song render failed") from first

    # ── validate outputs ───────────────────────────────────────────────
    entry_valid = {"long": False, "teaser": False}
    out_dir_abs = os.path.realpath(out_dir)
    for key in ("long", "teaser"):
        entry = outputs.get(key)
        if not isinstance(entry, dict):
            reasons.append(f"{key} output malformed")
            continue

        valid = True
        if entry.get("ok") is not True:
            reasons.append(f"{key} ffprobe fail")
            valid = False

        for field in ("sha256", "file"):
            val = entry.get(field)
            if not isinstance(val, str) or not val:
                reasons.append(f"{key} {field} missing or invalid")
                valid = False

        if valid:
            try:
                _regular_file_size(entry["file"])
                # File must be inside out_dir.
                file_abs = os.path.realpath(entry["file"])
                if not (file_abs == out_dir_abs
                        or file_abs.startswith(out_dir_abs + os.sep)):
                    reasons.append(f"{key} output file outside out_dir")
                    valid = False
                else:
                    # Recompute sha256 from the actual file — the entry
                    # alone is not proof.
                    actual_sha = _sha256_file(entry["file"])
                    if actual_sha != entry["sha256"]:
                        reasons.append(f"{key} sha256 mismatch")
                        valid = False
            except Exception:
                reasons.append(f"{key} output file missing or invalid")
                valid = False

        probe = entry.get("probe")
        if not isinstance(probe, dict):
            reasons.append(f"{key} probe result missing")
            valid = False
        elif probe.get("ok") is not True:
            problems = probe.get("problems")
            if isinstance(problems, list):
                reasons.append(f"{key} ffprobe fail: "
                               + "; ".join(_scrub_reason(str(p))
                                           for p in problems))
            else:
                reasons.append(f"{key} ffprobe fail")
            valid = False

        if valid:
            entry_valid[key] = True

    long_sha = outputs.get("long", {}).get("sha256")
    teaser_sha = outputs.get("teaser", {}).get("sha256")
    empty_sha = not (isinstance(long_sha, str) and long_sha
                     and isinstance(teaser_sha, str) and teaser_sha)
    same = (isinstance(long_sha, str) and isinstance(teaser_sha, str)
            and long_sha == teaser_sha)

    if empty_sha:
        reasons.append("sha256 missing for one or both outputs")
    if same:
        reasons.append("long aur teaser ek hi file nikli — alag "
                       "MP4 shart fail")

    ok = bool(ok_flag and not empty_sha and not same
              and entry_valid["long"] and entry_valid["teaser"])

    # ── audio sha (already validated, but recompute) ───────────────────
    audio_sha = _sha256_file(audio_path)

    teaser_dur = outputs.get("teaser", {}).get("duration_sec")
    if (isinstance(teaser_dur, bool)
            or not isinstance(teaser_dur, (int, float))
            or not (teaser_dur > 0 and teaser_dur < float("inf"))):
        teaser_dur = outputs.get("long", {}).get("duration_sec")
        if (isinstance(teaser_dur, bool)
                or not isinstance(teaser_dur, (int, float))
                or not (teaser_dur > 0 and teaser_dur < float("inf"))):
            teaser_dur = None

    return {"status": "preview-ready" if ok
            else "preview-blocked-quality",
            "outputs": outputs, "quality": gate_out, "reasons": reasons,
            "background_source": bg_source,
            "audio_sha256": audio_sha,
            "timing_source": timing_source,
            "vocal_verified": _vocal,
            "lyric_alignment_verified": _align,
            "audio_duration_sec": audio_dur,
            "photo_manifest": photo_manifest,
            "background_assets": background_assets,
            "caption_segments": (
                __import__("song_lyric_alignment").caption_segments(alignment)
                if isinstance(alignment, dict) and _align else []),
            "teaser_offset_sec": (outputs.get("teaser") or {}).get(
                "offset_sec"),
            "teaser_wajah": (
                "chorus/hook window se shuru"
                if (outputs.get("teaser") or {}).get("offset_sec")
                else "shuru ka window hi sabse majboot"),
            "duration_sec": teaser_dur}
