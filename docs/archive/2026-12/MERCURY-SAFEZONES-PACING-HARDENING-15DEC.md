# Mercury safe-zones + pacing semantic hardening draft (15 Dec 2026)

Apply NAHI hua — asal pipeline untouched. Draft /tmp overlay par jaancha gaya.

## Gap (probe se sabit, duplicate nahi, legacy archive nahi chhua)
- `check_layout` caption+CTA poori overlap par bhi ok=True; 1x1 tiny box ok; bidi U+202E / whitespace-only element naam accept.
- `analyze_pacing` single static 5s bina words ok=True score80; visual variants 'Photo A'/'photo a '/'photo  a' repeat nahi gin-te the score100; 16s timeline gap par ok=True, gap warning hi nahi.
- `caption_qa` ulta kram + extra junk expected 'hello world' par ok match 1.0; ek shabd 60s span ok; Devanagari danda 'नमस्ते।' match 0.0.
- `average_hash` alag solid rang sab all-ones hash similarity 1.0 jhootha duplicate; wahi path do baar apne aap se pair.

## Mercury rounds (low, max 65536, ek-ek call)
- Round 1: 21,312 token. Module zyadatar sahi; chook — test mein `from pipeline.` import invent, single-shot ok exemption (static 5s phir ok), solid similarity 0.92 threshold par atki.
- Corrected round: 15,343 token. Single-shot exemption gayi, mean bucket 16-bit repeat, import theek; par 3 test-ummeed galat (visual variants repeat-na, small-gap bina hook/words ok, solid sim <0.9). Muse test-splice se theek.
- Kul 36,655 token.

## Draft design
- safe_zones: pairwise element overlap => ok False + additive `overlaps` pairs; min size w>=24,h>=16 `too_small`; naam strip/bidi/zero-width reject; render_overlay aspect 0.45..0.68 + hardlink dest reject.
- pacing: canonical visual repeat/consecutive; gap>1s warning/penalty, gap>3s ok False, additive `gaps_s`/`coverage_ratio`; ok ke liye hook_change ya dur<=3; words gayab dur>4 warning.
- caption_qa: sequence-aware match (difflib), danda/zero-width normalize, ek shabd >4s problem, text/expected cap.
- average_hash: EXIF transpose, last 16 bit mean-bucket x2 (hash format badla — purane stored hash se tulna nahi hogi), same-path dedupe.

## Test (offline /tmp overlay, network-zero)
- Naya test 21/21 PASS; Muse probe 15 mein 13 pehle, corrected ke baad static+solid dono theek.
- Overlay master_checklist + phase4 + batch15 laneA 59/59 + batch5 36/36 PASS.

## Apply-ready / shartein
Haan draft ke roop mein — dono poori file replacement + naya test file, phir poori suite Windows laptop samet + laptop copy/commit/push/CI. Behaviour badlav owner ko batana hai: overlap/tiny layout ab fail, static bina-hook ok False, gap>3s fail, ulta caption match girega, average_hash format badla. Threshold/aspect calibration asal reel par NOT VERIFIED. Kuch post/deploy/push/network/secrets/migration nahi, posting taale band.

## Agla gap
Apply lane (pichle saare draft) ya agla untouched gap.


## FILE: pipeline/safe_zones.py

```python
"""
#25 Safe-zone lock template — caption/hook/CTA kabhi UI ke neeche na dabe.

1080x1920 reel ke liye pakke zone (IG Reels + YT Shorts dono ka
conservative overlap): upar profile/search strip, neeche caption +
progress bar, daahine like/comment/share rail. Element box is module
se validate ho tabhi render/publish aage badhe — niyam yaad par nahi,
code par lock.
"""
import math
import os
import tempfile

# (x, y, w, h) 1080x1920 par
_DEFAULT_ZONES_9X16 = {
    "canvas": (0, 0, 1080, 1920),
    "top_ui": (0, 0, 1080, 220),          # profile / search / camera
    "right_rail": (920, 900, 160, 760),   # like/comment/share/save
    "bottom_ui": (0, 1560, 1080, 360),    # caption, audio strip, progress
    "safe": (60, 240, 820, 1280),         # asal kaam ki jagah
    "caption": (60, 1240, 820, 240),      # ek-line word caption yahan
    "hook_title": (60, 280, 820, 300),
    "cta": (60, 1040, 820, 160),
}
_DEFAULT_ZONES_THUMB = {
    "canvas": (0, 0, 1280, 720),
    "duration_badge": (1080, 620, 200, 100),
    "safe": (40, 40, 1200, 640),
    "title": (40, 120, 760, 480),
}

ZONES_9X16 = dict(_DEFAULT_ZONES_9X16)
ZONES_THUMB = dict(_DEFAULT_ZONES_THUMB)
FORBIDDEN_9X16 = ("top_ui", "right_rail", "bottom_ui")

# Internal canonical copies used by all functions (tamper-proof).
_ZONES_9X16 = {k: tuple(v) for k, v in _DEFAULT_ZONES_9X16.items()}
_ZONES_THUMB = {k: tuple(v) for k, v in _DEFAULT_ZONES_THUMB.items()}
_FORBIDDEN_9X16 = tuple(FORBIDDEN_9X16)

# Minimum element size (w>=24, h>=16)
_MIN_W = 24
_MIN_H = 16

# Characters that are not allowed in element names: bidi, zero-width, control.
_FORBIDDEN_NAME_CHARS = set()
for _cp in range(0x202A, 0x202E + 1):  # bidi
    _FORBIDDEN_NAME_CHARS.add(_cp)
for _cp in range(0x200B, 0x200D + 1):  # zero-width
    _FORBIDDEN_NAME_CHARS.add(_cp)
_FORBIDDEN_NAME_CHARS.add(0xFEFF)  # BOM
_FORBIDDEN_NAME_CHARS.add(0x2060)  # word joiner
_FORBIDDEN_NAME_CHARS.add(0x00AD)  # soft hyphen


def _is_finite_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _validate_box(box):
    """Return (x,y,w,h) after strict validation."""
    if not isinstance(box, (tuple, list)):
        raise ValueError("box format galat hai")
    if len(box) != 4:
        raise ValueError("box maap galat hai")
    x, y, w, h = box
    if not all(_is_finite_number(v) for v in (x, y, w, h)):
        raise ValueError("box mein galat number hai")
    if w <= 0 or h <= 0:
        raise ValueError("box ki width/height positive honi chahiye")
    return x, y, w, h


def _inside_canvas(box, canvas):
    x, y, w, h = box
    cx, cy, cw, ch = canvas
    return x >= cx and y >= cy and x + w <= cx + cw and y + h <= cy + ch


def _inside_zone(box, zone):
    x, y, w, h = box
    zx, zy, zw, zh = zone
    return x >= zx and y >= zy and x + w <= zx + zw and y + h <= zy + zh


def _overlap(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah


def _valid_element_name(name):
    """Check element name: non-empty after strip, no forbidden chars."""
    if not isinstance(name, str):
        return False
    stripped = name.strip()
    if not stripped:
        return False
    if len(stripped) > 100:
        return False
    for ch in stripped:
        if ord(ch) < 32 or ord(ch) in _FORBIDDEN_NAME_CHARS:
            return False
    return True


def check_box(box, kind="9x16"):
    """box=(x,y,w,h) -> {ok, violations:[zone...]}"""
    if kind not in ("9x16", "thumb"):
        raise ValueError("kind sirf '9x16' ya 'thumb' ho sakta hai")
    x, y, w, h = _validate_box(box)

    if kind == "thumb":
        canvas = _ZONES_THUMB["canvas"]
        safe = _ZONES_THUMB["safe"]
        badge = _ZONES_THUMB["duration_badge"]
    else:
        canvas = _ZONES_9X16["canvas"]
        safe = _ZONES_9X16["safe"]
        badge = None

    if not _inside_canvas((x, y, w, h), canvas):
        raise ValueError("box canvas ke bahar hai")

    violations = []
    if kind == "9x16":
        for z in _FORBIDDEN_9X16:
            if _overlap((x, y, w, h), _ZONES_9X16[z]):
                violations.append(z)
        if not _inside_zone((x, y, w, h), safe) and not violations:
            violations.append("outside_safe")
    else:
        if _overlap((x, y, w, h), badge):
            violations.append("duration_badge")
        if not _inside_zone((x, y, w, h), safe) and "duration_badge" not in violations:
            violations.append("outside_safe")

    # Minimum size check
    if w < _MIN_W or h < _MIN_H:
        violations.append("too_small")

    return {"ok": not violations, "violations": violations}


def check_layout(elements, kind="9x16"):
    """elements: {naam: box}. Saare pass tabhi ok."""
    if kind not in ("9x16", "thumb"):
        raise ValueError("kind sirf '9x16' ya 'thumb' ho sakta hai")
    if not isinstance(elements, dict) or not elements:
        raise ValueError("elements dict hona chahiye aur khaali nahi")
    results = {}
    boxes = {}
    for name, box in elements.items():
        if not _valid_element_name(name):
            raise ValueError("element naam galat hai")
        results[name] = check_box(box, kind)
        boxes[name] = _validate_box(box)

    # Pairwise overlap
    overlaps = []
    names = list(boxes.keys())
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            if _overlap(boxes[names[i]], boxes[names[j]]):
                overlaps.append([names[i], names[j]])

    ok = all(r["ok"] for r in results.values()) and not overlaps
    return {"ok": ok, "elements": results, "overlaps": overlaps}


def caption_ass_margins():
    """ASS caption ke liye MarginV/MarginL/MarginR (clip_engine ke saath).
    Caption zone ka neeche kinara bottom_ui se upar pakka."""
    x, y, w, h = _ZONES_9X16["caption"]
    canvas_w, canvas_h = _ZONES_9X16["canvas"][2], _ZONES_9X16["canvas"][3]
    return {"margin_l": x, "margin_r": canvas_w - (x + w),
            "margin_v": canvas_h - (y + h), "fontsize": 72, "alignment": 2}


def ffmpeg_safe_overlay_filter():
    """Preview par laal patti dikhane ka drawbox filter (jaanch ke liye,
    final render mein nahi)."""
    parts = []
    for z in _FORBIDDEN_9X16:
        x, y, w, h = _ZONES_9X16[z]
        parts.append(f"drawbox=x={x}:y={y}:w={w}:h={h}:color=red@0.35:t=fill")
    x, y, w, h = _ZONES_9X16["safe"]
    parts.append(f"drawbox=x={x}:y={y}:w={w}:h={h}:color=green@0.9:t=6")
    return ",".join(parts)


def render_overlay_png(out_path, size=(1080, 1920)):
    """Safe-zone lock template PNG — kisi bhi frame par chipka kar dekho."""
    if isinstance(size, bool) or not isinstance(size, (tuple, list)) or len(size) != 2:
        raise ValueError("size tuple/list aur 2 numbers hone chahiye")
    w, h = size
    if isinstance(w, bool) or isinstance(h, bool) or not isinstance(w, int) or not isinstance(h, int):
        raise ValueError("size integers hone chahiye")
    if not (16 <= w <= 4096 and 16 <= h <= 4096):
        raise ValueError("size 16 se 4096 ke beech hona chahiye")

    # Aspect ratio check (9:16 ~ 0.5625, allow 0.45..0.68)
    ratio = w / h if h else 0
    if not (0.45 <= ratio <= 0.68):
        raise ValueError("size ka aspect ratio 9:16 ke paas hona chahiye")

    if not isinstance(out_path, (str, os.PathLike)):
        raise ValueError("out_path galat hai")
    dest = os.fspath(out_path)
    if not dest:
        raise ValueError("out_path khaali nahi ho sakta")
    if not dest.lower().endswith(".png"):
        raise ValueError("out_path .png hona chahiye")

    parent = os.path.dirname(os.path.abspath(dest))
    if not os.path.isdir(parent):
        raise ValueError("parent directory exist nahi karti")
    if os.path.islink(parent):
        raise ValueError("parent directory symlink nahi ho sakti")
    if os.path.islink(dest):
        raise ValueError("out_path symlink nahi ho sakta")
    if os.path.exists(dest) and os.path.isdir(dest):
        raise ValueError("out_path directory nahi ho sakti")
    # Hardlink protection
    if os.path.exists(dest) and os.stat(dest).st_nlink > 1:
        raise ValueError("out_path hardlink hai, overwrite nahi kar sakte")

    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    sx, sy = w / 1080, h / 1920
    for z in _FORBIDDEN_9X16:
        x, y, zw, zh = _ZONES_9X16[z]
        d.rectangle([x * sx, y * sy, (x + zw) * sx, (y + zh) * sy], fill=(255, 0, 0, 90))
        d.text((x * sx + 12, y * sy + 12), z, fill=(255, 255, 255, 255))
    x, y, zw, zh = _ZONES_9X16["safe"]
    d.rectangle([x * sx, y * sy, (x + zw) * sx, (y + zh) * sy], outline=(0, 255, 120, 255), width=6)
    d.text((x * sx + 12, y * sy + 12), "SAFE", fill=(0, 255, 120, 255))

    fd, tmp_path = tempfile.mkstemp(prefix=".overlay_", suffix=".png", dir=parent)
    try:
        with os.fdopen(fd, "wb") as f:
            img.save(f, format="PNG")
        os.replace(tmp_path, dest)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise
    return out_path

```

## FILE: pipeline/pacing.py

```python
"""
#22 Visual pacing / anti-repetition naap — 'lagta hai dheema hai' nahi,
number se faisla.

Shot list [{start,end,visual,words}] par naap:
- cuts/10s, avg shot, sabse lamba static hold
- pehle 3 second mein visual badla ya nahi (hook pakad)
- ek hi visual/hash kitni baar, lagataar do shot kitne milte-julte
- caption shabdon ki raftaar (shabd/second)
Tasveeron ke liye average-hash similarity (Pillow) — wahi photo
baar-baar wali galti pakadne ke liye.
"""
import hashlib
import math
import os
import re
import difflib
from collections import Counter
from PIL import Image, ImageOps

_ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP", "BMP", "GIF"}
_MAX_FILE_BYTES = 50 * 1024 * 1024
_MAX_PIXELS = 40_000_000
_VISUAL_SAFE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")

# Zero-width characters to strip from visual/word tokens
_ZERO_WIDTH_CHARS = set(chr(c) for c in range(0x200B, 0x200D + 1))
_ZERO_WIDTH_CHARS.add("\uFEFF")
_ZERO_WIDTH_CHARS.add("\u2060")
_ZERO_WIDTH_CHARS.add("\u00AD")


def _is_finite_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _path_str(p):
    if not isinstance(p, (str, os.PathLike)):
        raise ValueError("rasta galat hai")
    s = os.fspath(p)
    if not s:
        raise ValueError("rasta khaali nahi ho sakta")
    return s


def _canonical_visual(v):
    """Canonical visual: strip, casefold, collapse spaces, remove zero-width."""
    if not isinstance(v, str):
        return ""
    v = ''.join(ch for ch in v if ch not in _ZERO_WIDTH_CHARS)
    v = v.strip().casefold()
    v = re.sub(r'\s+', ' ', v)
    return v


def average_hash(image_path, size=8):
    """Image ka average hash (uint bits).

    Hash format: size>=4 ke liye pehle size*size-16 bits pixel >= avg se,
    last 16 bits mean bucket (bucket<<8|bucket). Chhote size (2/3) purana
    tareeka. EXIF orientation apply hota hai.
    """
    if isinstance(size, bool) or not isinstance(size, int) or not (2 <= size <= 64):
        raise ValueError("size integer 2..64 hona chahiye")
    s = _path_str(image_path)
    if os.path.islink(s):
        raise ValueError("image symlink nahi ho sakti")
    if not os.path.isfile(s):
        raise ValueError("image file exist nahi karti")
    if os.path.getsize(s) > _MAX_FILE_BYTES:
        raise ValueError("image size 50MB se zyada hai")

    img = None
    try:
        try:
            img = Image.open(s)
            if img.format not in _ALLOWED_FORMATS:
                raise ValueError("image format supported nahi hai")
            w, h = img.size
            if w * h > _MAX_PIXELS:
                raise ValueError("image pixels zyada hain")
            img.seek(0)
            # Apply EXIF orientation
            img = ImageOps.exif_transpose(img)
            img = img.convert("L").resize((size, size))
            px = list(img.getdata())
            avg = sum(px) / len(px)

            if size >= 4:
                # Reserve last 16 bits for mean bucket (repeated twice)
                pixel_bits = size * size - 16
                bits = 0
                for p in px[:pixel_bits]:
                    bits = (bits << 1) | (1 if p >= avg else 0)
                mean_bucket = int(avg) & 0xFF
                bits = (bits << 16) | (mean_bucket << 8) | mean_bucket
            elif size * size >= 8:
                # size == 3: old 8-bit mean bucket
                pixel_bits = size * size - 8
                bits = 0
                for p in px[:pixel_bits]:
                    bits = (bits << 1) | (1 if p >= avg else 0)
                mean_bucket = int(avg) & 0xFF
                bits = (bits << 8) | mean_bucket
            else:
                # size == 2: no mean bucket
                bits = 0
                for p in px:
                    bits = (bits << 1) | (1 if p >= avg else 0)
            return bits
        except ValueError:
            raise
        except Exception:
            raise ValueError("image read/process nahi hui") from None
    finally:
        if img is not None:
            img.close()


def hash_similarity(a, b, size=8):
    """1.0 = bilkul ek jaisi, 0 = poori alag."""
    if isinstance(size, bool) or not isinstance(size, int) or not (2 <= size <= 64):
        raise ValueError("size integer 2..64 hona chahiye")
    max_val = 1 << (size * size)
    if isinstance(a, bool) or isinstance(b, bool) or not isinstance(a, int) or not isinstance(b, int):
        raise ValueError("hash integers hone chahiye")
    if not (0 <= a < max_val and 0 <= b < max_val):
        raise ValueError("hash range se bahar hai")
    diff = bin(a ^ b).count("1")
    return 1 - diff / (size * size)


def analyze_pacing(shots, duration=None):
    """shots: [{start,end,visual,words?}] -> score 0-100 + warnings."""
    if not isinstance(shots, (list, tuple)):
        raise ValueError("shots list/tuple hona chahiye")
    if len(shots) == 0:
        return {"ok": False, "score": 0, "warnings": ["shot list khaali hai"]}
    if len(shots) > 10000:
        raise ValueError("shots 10000 se zyada nahi ho sakte")

    for s in shots:
        if not isinstance(s, dict):
            raise ValueError("har shot dict hona chahiye")
        if "start" not in s or "end" not in s:
            raise ValueError("shot mein start/end zaroori hai")
        start, end = s["start"], s["end"]
        if not _is_finite_number(start) or not _is_finite_number(end):
            raise ValueError("start/end finite numbers hone chahiye")
        if start < 0:
            raise ValueError("start negative nahi ho sakta")
        if end <= start:
            raise ValueError("end start se bada hona chahiye")
        if end > 86400:
            raise ValueError("end 86400 se bada nahi ho sakta")
        if "words" in s:
            w = s["words"]
            if isinstance(w, bool) or not isinstance(w, int) or not (0 <= w <= 100000):
                raise ValueError("words integer 0..100000 hona chahiye")
        if "visual" in s:
            v = s["visual"]
            if not isinstance(v, str):
                raise ValueError("visual string hona chahiye")
            if len(v) > 200 or any(ord(c) < 32 for c in v):
                raise ValueError("visual string galat hai")

    sorted_shots = sorted(shots, key=lambda s: s["start"])
    for i in range(1, len(sorted_shots)):
        if sorted_shots[i]["start"] < sorted_shots[i - 1]["end"]:
            raise ValueError("shots overlap nahi kar sakte")

    max_end = max(s["end"] for s in sorted_shots)
    if duration is not None:
        if not _is_finite_number(duration) or duration <= 0:
            raise ValueError("duration positive finite number hona chahiye")
        if duration < max_end:
            raise ValueError("duration max end se kam nahi ho sakta")
        if duration > 86400:
            raise ValueError("duration 86400 se bada nahi ho sakta")
        dur = duration
    else:
        dur = max_end

    lengths = [max(0.0, s["end"] - s["start"]) for s in sorted_shots]
    cuts_per_10s = (len(sorted_shots) - 1) / dur * 10 if dur else 0
    max_hold = max(lengths)
    hook_change = any(s["start"] <= 3 < s["end"] or (0 < s["start"] <= 3)
                      for s in sorted_shots[1:]) or len(sorted_shots) > 1 and sorted_shots[1]["start"] <= 3
    visuals = [str(s.get("visual", "")) for s in sorted_shots]
    # Canonical visuals for repeat/consecutive detection
    canon_visuals = [_canonical_visual(v) for v in visuals]

    raw_counts = {}
    for v in canon_visuals:
        if v:
            raw_counts[v] = raw_counts.get(v, 0) + 1
    repeats = {}
    for v, cnt in raw_counts.items():
        if cnt > 1:
            key = hashlib.sha256(v.encode()).hexdigest()[:12]
            repeats[key] = cnt

    consecutive_same = sum(1 for a, b in zip(canon_visuals, canon_visuals[1:]) if a and a == b)
    words = sum(s.get("words", 0) for s in sorted_shots)
    wps = words / dur if dur else 0
    warnings, score = [], 100

    # Timeline gaps
    gaps = []
    if sorted_shots:
        gaps.append(sorted_shots[0]["start"])  # leading gap
    for i in range(1, len(sorted_shots)):
        gaps.append(sorted_shots[i]["start"] - sorted_shots[i - 1]["end"])
    gaps.append(dur - max_end)  # trailing gap
    max_gap = max(gaps) if gaps else 0.0
    if max_gap > 1.0:
        warnings.append(f"timeline gap {max_gap:.1f}s hai (>1s) — continuity check karo")
        score -= 10
        if max_gap > 3.0:
            # ok will be False due to this
            pass

    # Missing words on long shots
    for s in sorted_shots:
        shot_len = s["end"] - s["start"]
        if shot_len > 4 and s.get("words", 0) == 0:
            warnings.append("caption gayab: ek shot 4s se lamba hai bina words ke")
            score -= 10
            break

    if max_hold > 6:
        warnings.append(f"ek shot {max_hold:.1f}s ruka hai (>6s) — cut/zoom badlo")
        score -= 20
    if cuts_per_10s < 1.5 and dur > 15:
        warnings.append(f"pacing dheema: {cuts_per_10s:.1f} cut/10s (target >=1.5)")
        score -= 15
    if not hook_change:
        warnings.append("pehle 3 second mein visual nahi badla — hook kamzor")
        score -= 20
    if repeats:
        warnings.append(f"wahi visual repeat: {len(repeats)} visual — naya andaaz lao")
        score -= 15 * len(repeats)
    if consecutive_same:
        warnings.append(f"{consecutive_same} baar lagataar ek hi visual")
        score -= 10 * consecutive_same
    if wps > 3.2:
        warnings.append(f"caption tez: {wps:.1f} shabd/s — padhna mushkil")
        score -= 10
    if 0 < wps < 1.2 and dur > 15:
        warnings.append(f"caption dheema: {wps:.1f} shabd/s")
        score -= 5

    score = max(0, score)
    # ok logic: score>=70, no repeats, no gap>3s, and (hook_change or duration<=3)
    # No single-shot exemption.
    ok = score >= 70 and not repeats and max_gap <= 3.0 and (hook_change or dur <= 3)
    return {"ok": ok, "score": score,
            "duration": dur, "shots": len(sorted_shots),
            "cuts_per_10s": round(cuts_per_10s, 2),
            "avg_shot_s": round(sum(lengths) / len(lengths), 2),
            "max_hold_s": round(max_hold, 2), "hook_change_3s": bool(hook_change),
            "repeated_visuals": repeats, "consecutive_same": consecutive_same,
            "words_per_s": round(wps, 2), "warnings": warnings,
            "gaps_s": round(max_gap, 2),
            "coverage_ratio": round(max_end / dur, 3) if dur else 0.0}


def check_image_repetition(image_paths, threshold=0.92):
    """Tasveer jodiyon mein zyada milti-julta (wahi photo) pakdo."""
    if not isinstance(image_paths, (list, tuple)):
        raise ValueError("image_paths list/tuple hona chahiye")
    if len(image_paths) > 500:
        raise ValueError("image_paths 500 se zyada nahi ho sakte")
    if isinstance(threshold, bool) or not _is_finite_number(threshold) or not (0 <= threshold <= 1):
        raise ValueError("threshold finite number 0..1 hona chahiye")

    # Dedupe identical resolved paths
    unique_paths = []
    seen = set()
    for p in image_paths:
        resolved = os.path.abspath(_path_str(p))
        if resolved not in seen:
            seen.add(resolved)
            unique_paths.append(resolved)

    hashes = [(p, average_hash(p)) for p in unique_paths]
    pairs = []
    for i in range(len(hashes)):
        for j in range(i + 1, len(hashes)):
            sim = hash_similarity(hashes[i][1], hashes[j][1])
            if sim >= threshold:
                pairs.append({"a": hashes[i][0], "b": hashes[j][0],
                              "similarity": round(sim, 3)})
    return {"ok": not pairs, "near_duplicates": pairs}


def _normalize_token(t):
    """Strip punctuation (incl danda), zero-width, lower."""
    t = ''.join(ch for ch in t if ch not in _ZERO_WIDTH_CHARS)
    t = t.strip().lower()
    t = t.strip(".,!?;:|()[]{}\"'।॥")
    return t


def caption_qa(words, duration, expected_text=None):
    """Caption word timing QA (WP6).

    words: [{word,start,end}] (word/text key dono chalega).
    duration: video/audio seconds. expected_text mile toh shabd
    sequence milan >=0.8 lazmi. Sparse caption fail NAHI; tez
    >3.2 shabd/second, overlap, video-bahar samay fail hai.
    Wapas {ok, problems, words, words_per_second, match_ratio}.
    """
    problems = []
    if isinstance(duration, bool) or not isinstance(duration, (int, float)) \
            or not math.isfinite(duration) or duration <= 0:
        return {"ok": False, "problems": ["duration galat hai"],
                "words": 0, "words_per_second": 0.0, "match_ratio": None}
    if not isinstance(words, (list, tuple)) or not words:
        return {"ok": False, "problems": ["caption shabd khaali hain"],
                "words": 0, "words_per_second": 0.0, "match_ratio": None}
    if len(words) > 20000:
        return {"ok": False, "problems": ["caption shabd bahut zyada"],
                "words": len(words), "words_per_second": 0.0,
                "match_ratio": None}
    if expected_text is not None and (not isinstance(expected_text, str) or len(expected_text) > 20000):
        problems.append("expected_text length 20000 se zyada hai")
        expected_text = None

    prev_end = None
    texts = []
    for i, w in enumerate(words):
        if not isinstance(w, dict):
            problems.append(f"word {i}: dict nahi hai")
            continue
        text = w.get("word", w.get("text"))
        if not isinstance(text, str) or not text.strip():
            problems.append(f"word {i}: text khaali hai")
            text = ""
        if len(text) > 200:
            problems.append(f"word {i}: text length 200 se zyada hai")
            text = text[:200]
        texts.append(_normalize_token(text))
        start, end = w.get("start"), w.get("end")
        if not _is_finite_number(start) or not _is_finite_number(end):
            problems.append(f"word {i}: start/end number nahi hai")
            continue
        if start < 0 or end <= start:
            problems.append(f"word {i}: samay ulta hai")
        if end > duration + 0.05:
            problems.append(f"word {i}: video duration se bahar hai")
        if prev_end is not None and start < prev_end - 1e-9:
            problems.append(f"word {i}: pichhle shabd se overlap hai")
        # Single word duration > 4s
        if end - start > 4.0:
            problems.append(f"word {i}: ek shabd 4s se lamba hai")
        prev_end = max(prev_end or 0.0, float(end))
    wps = len(words) / float(duration)
    if wps > 3.2:
        problems.append(f"caption bahut tez hai ({wps:.2f} shabd/second)")
    match_ratio = None
    if expected_text is not None:
        if not expected_text.strip():
            problems.append("expected_text khaali hai")
            match_ratio = 0.0
        else:
            expected_tokens = [_normalize_token(t) for t in expected_text.split()]
            expected_tokens = [t for t in expected_tokens if t]
            got_tokens = [t for t in texts if t]
            if not expected_tokens:
                problems.append("expected_text mein shabd nahi hain")
                match_ratio = 0.0
            else:
                matcher = difflib.SequenceMatcher(None, expected_tokens, got_tokens)
                match_ratio = matcher.ratio()
                if match_ratio < 0.8:
                    problems.append(
                        f"caption shabd-milan kam hai ({match_ratio:.2f} < 0.80)")
    return {"ok": not problems, "problems": problems,
            "words": len(words), "words_per_second": round(wps, 3),
            "match_ratio": match_ratio}

```

## FILE: pipeline/tests/test_safezones_pacing_hardening_15dec.py

```python
import os
import sys
import unittest
import tempfile
import shutil
from PIL import Image

# Ensure parent dir is on sys.path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from safe_zones import check_box, check_layout, render_overlay_png
from pacing import (
    analyze_pacing, average_hash, hash_similarity,
    check_image_repetition, caption_qa
)


class TestSafeZonesHardening(unittest.TestCase):
    def test_check_box_too_small(self):
        result = check_box((0, 0, 10, 10), "9x16")
        self.assertFalse(result["ok"])
        self.assertIn("too_small", result["violations"])

    def test_check_box_min_size_ok(self):
        result = check_box((60, 240, 24, 16), "9x16")
        self.assertNotIn("too_small", result["violations"])

    def test_check_layout_overlap(self):
        elements = {
            "a": (60, 240, 100, 100),
            "b": (100, 280, 100, 100),
        }
        result = check_layout(elements)
        self.assertFalse(result["ok"])
        self.assertTrue(any(set(pair) == {"a", "b"} for pair in result["overlaps"]))

    def test_check_layout_no_overlap(self):
        elements = {
            "a": (60, 240, 100, 100),
            "b": (200, 400, 100, 100),
        }
        result = check_layout(elements)
        self.assertTrue(result["ok"])
        self.assertEqual(result["overlaps"], [])

    def test_check_layout_name_bidi_rejected(self):
        with self.assertRaises(ValueError):
            check_layout({"\u202Eevil": (60, 240, 100, 100)})

    def test_check_layout_name_whitespace_rejected(self):
        with self.assertRaises(ValueError):
            check_layout({"   ": (60, 240, 100, 100)})

    def test_check_layout_name_zero_width_rejected(self):
        with self.assertRaises(ValueError):
            check_layout({"a\u200Bb": (60, 240, 100, 100)})

    def test_check_layout_too_small_violation(self):
        elements = {"a": (60, 240, 10, 10)}
        result = check_layout(elements)
        self.assertFalse(result["ok"])
        self.assertIn("too_small", result["elements"]["a"]["violations"])

    def test_render_overlay_aspect_ratio(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "test.png")
            with self.assertRaises(ValueError):
                render_overlay_png(out, size=(100, 100))
            # valid 9:16
            render_overlay_png(out, size=(1080, 1920))
            self.assertTrue(os.path.exists(out))

    def test_render_overlay_hardlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = os.path.join(tmp, "dest.png")
            # create a dummy png
            Image.new("RGB", (10, 10)).save(dest)
            # create hardlink
            link = os.path.join(tmp, "link.png")
            os.link(dest, link)
            with self.assertRaises(ValueError):
                render_overlay_png(dest, size=(1080, 1920))


class TestPacingHardening(unittest.TestCase):
    def test_single_static_no_words_ok(self):
        shots = [{"start": 0, "end": 5, "visual": "A"}]
        result = analyze_pacing(shots)
        self.assertFalse(result["ok"])
        self.assertEqual(result["score"], 70)
        self.assertTrue(any("hook" in w for w in result["warnings"]))

    def test_visual_variants_repeat(self):
        shots = [
            {"start": 0, "end": 2, "visual": "Photo A"},
            {"start": 2, "end": 4, "visual": "photo a"},
            {"start": 4, "end": 6, "visual": "photo  a"},
        ]
        result = analyze_pacing(shots, duration=6)
        self.assertEqual(list(result["repeated_visuals"].values()), [3])
        self.assertEqual(result["consecutive_same"], 2)
        self.assertFalse(result["ok"])

    def test_timeline_gap_warning_and_fail(self):
        shots = [
            {"start": 0, "end": 4, "visual": "A"},
            {"start": 20, "end": 22, "visual": "B"},
        ]
        result = analyze_pacing(shots, duration=22)
        self.assertFalse(result["ok"])
        self.assertTrue(any("gap" in w for w in result["warnings"]))
        self.assertGreater(result["gaps_s"], 3.0)

    def test_timeline_small_gap_ok(self):
        shots = [
            {"start": 0, "end": 2, "visual": "A", "words": 4},
            {"start": 2.5, "end": 6, "visual": "B", "words": 6},
        ]
        result = analyze_pacing(shots, duration=6)
        self.assertTrue(result["ok"])
        self.assertLessEqual(result["gaps_s"], 1.0)

    def test_missing_words_long_shot_warning(self):
        shots = [
            {"start": 0, "end": 6, "visual": "A"},
        ]
        result = analyze_pacing(shots, duration=6)
        self.assertTrue(any("caption gayab" in w for w in result["warnings"]))

    def test_average_hash_solid_colors_differ(self):
        with tempfile.TemporaryDirectory() as tmp:
            p1 = os.path.join(tmp, "red.png")
            p2 = os.path.join(tmp, "blue.png")
            Image.new("RGB", (10, 10), (255, 0, 0)).save(p1)
            Image.new("RGB", (10, 10), (0, 0, 255)).save(p2)
            h1 = average_hash(p1)
            h2 = average_hash(p2)
            self.assertNotEqual(h1, h2)
            # similarity should be low
            sim = hash_similarity(h1, h2)
            self.assertLess(sim, 0.92)

    def test_check_image_repetition_dedupe(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "img.png")
            Image.new("RGB", (10, 10), (100, 100, 100)).save(p)
            # same path twice should not produce self-pair
            result = check_image_repetition([p, p])
            self.assertTrue(result["ok"])
            self.assertEqual(result["near_duplicates"], [])

    def test_caption_qa_shuffled_extra(self):
        words = [
            {"word": "world", "start": 0, "end": 1},
            {"word": "junk", "start": 1, "end": 2},
            {"word": "hello", "start": 2, "end": 3},
        ]
        result = caption_qa(words, 3, expected_text="hello world")
        self.assertIsNotNone(result["match_ratio"])
        self.assertLess(result["match_ratio"], 0.8)
        self.assertTrue(any("milan" in p for p in result["problems"]))

    def test_caption_qa_danda_stripped(self):
        words = [
            {"word": "नमस्ते।", "start": 0, "end": 1},
        ]
        result = caption_qa(words, 1, expected_text="नमस्ते")
        self.assertEqual(result["match_ratio"], 1.0)
        self.assertEqual(result["problems"], [])

    def test_caption_qa_single_word_long(self):
        words = [
            {"word": "hello", "start": 0, "end": 5},
        ]
        result = caption_qa(words, 5)
        self.assertTrue(any("lamba" in p for p in result["problems"]))

    def test_caption_qa_word_length_cap(self):
        words = [
            {"word": "x" * 250, "start": 0, "end": 1},
        ]
        result = caption_qa(words, 1)
        self.assertTrue(any("200" in p for p in result["problems"]))


if __name__ == "__main__":
    unittest.main()

```
