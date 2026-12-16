# Mercury Defect4 — safe_zones + pacing gate (15 Dec 2026)
Mercury kul 29,277 token (pehla round 22,154; corrected round 7,123). Muse independent probe 125/125 PASS (valid box/margins/filter/pacing-score/hash purane code se same, kind/box/layout malformed fail-closed, safe-zone ke bahar wala box outside_safe, ZONES tamper isolation, overlay symlink/size/path gate + asal PNG, pacing overlap/words/visual/duration malformed, secret-visual hashed key, corrupt-image generic ValueError bina path echo, hash/threshold gate). Mercury chook jo probe ne pakdi: corrupt image par PIL exception path ke saath bahar, token-jaisa visual naam repeated_visuals mein echo — corrected round se band. Draft apply-ready (dono poori file replacement), asal pipeline mein apply abhi nahi. Posting taale band, kuch post nahi hua. Agla gap: novelty_registry/official_trends.

## FILE1 pipeline/safe_zones.py
```python
"""#25 Safe-zone lock template — caption/hook/CTA kabhi UI ke neeche na dabe.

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

    return {"ok": not violations, "violations": violations}


def check_layout(elements, kind="9x16"):
    """elements: {naam: box}. Saare pass tabhi ok."""
    if kind not in ("9x16", "thumb"):
        raise ValueError("kind sirf '9x16' ya 'thumb' ho sakta hai")
    if not isinstance(elements, dict) or not elements:
        raise ValueError("elements dict hona chahiye aur khaali nahi")
    results = {}
    for name, box in elements.items():
        if not isinstance(name, str) or not name:
            raise ValueError("element naam galat hai")
        if len(name) > 100 or any(ord(c) < 32 for c in name):
            raise ValueError("element naam galat hai")
        results[name] = check_box(box, kind)
    return {"ok": all(r["ok"] for r in results.values()), "elements": results}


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

## FILE2 pipeline/pacing.py
```python
"""#22 Visual pacing / anti-repetition naap — 'lagta hai dheema hai' nahi,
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
from PIL import Image

_ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP", "BMP", "GIF"}
_MAX_FILE_BYTES = 50 * 1024 * 1024
_MAX_PIXELS = 40_000_000
_VISUAL_SAFE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


def _is_finite_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _path_str(p):
    if not isinstance(p, (str, os.PathLike)):
        raise ValueError("rasta galat hai")
    s = os.fspath(p)
    if not s:
        raise ValueError("rasta khaali nahi ho sakta")
    return s


def average_hash(image_path, size=8):
    """Image ka average hash (uint bits)."""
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
            img = img.convert("L").resize((size, size))
            px = list(img.getdata())
            avg = sum(px) / len(px)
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

    raw_counts = {}
    for v in visuals:
        if v:
            raw_counts[v] = raw_counts.get(v, 0) + 1
    repeats = {}
    for v, cnt in raw_counts.items():
        if cnt > 1:
            key = hashlib.sha256(v.encode()).hexdigest()[:12]
            repeats[key] = cnt

    consecutive_same = sum(1 for a, b in zip(visuals, visuals[1:]) if a and a == b)
    words = sum(s.get("words", 0) for s in sorted_shots)
    wps = words / dur if dur else 0
    warnings, score = [], 100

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
    return {"ok": score >= 70 and not repeats, "score": score,
            "duration": dur, "shots": len(sorted_shots),
            "cuts_per_10s": round(cuts_per_10s, 2),
            "avg_shot_s": round(sum(lengths) / len(lengths), 2),
            "max_hold_s": round(max_hold, 2), "hook_change_3s": bool(hook_change),
            "repeated_visuals": repeats, "consecutive_same": consecutive_same,
            "words_per_s": round(wps, 2), "warnings": warnings}


def check_image_repetition(image_paths, threshold=0.92):
    """Tasveer jodiyon mein zyada milti-julti (wahi photo) pakdo."""
    if not isinstance(image_paths, (list, tuple)):
        raise ValueError("image_paths list/tuple hona chahiye")
    if len(image_paths) > 500:
        raise ValueError("image_paths 500 se zyada nahi ho sakte")
    if isinstance(threshold, bool) or not _is_finite_number(threshold) or not (0 <= threshold <= 1):
        raise ValueError("threshold finite number 0..1 hona chahiye")

    hashes = [(p, average_hash(p)) for p in image_paths]
    pairs = []
    for i in range(len(hashes)):
        for j in range(i + 1, len(hashes)):
            sim = hash_similarity(hashes[i][1], hashes[j][1])
            if sim >= threshold:
                pairs.append({"a": hashes[i][0], "b": hashes[j][0],
                              "similarity": round(sim, 3)})
    return {"ok": not pairs, "near_duplicates": pairs}
```
