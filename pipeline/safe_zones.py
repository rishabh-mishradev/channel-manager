"""#25 Safe-zone lock template — caption/hook/CTA kabhi UI ke neeche na dabe.

1080x1920 reel ke liye pakke zone (IG Reels + YT Shorts dono ka
conservative overlap): upar profile/search strip, neeche caption +
progress bar, daahine like/comment/share rail. Element box is module
se validate ho tabhi render/publish aage badhe — niyam yaad par nahi,
code par lock.
"""
import math
import os
import re
import stat
import tempfile
from types import MappingProxyType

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

# Public zones — tamper-resistant read-only views.
ZONES_9X16 = MappingProxyType(dict(_DEFAULT_ZONES_9X16))
ZONES_THUMB = MappingProxyType(dict(_DEFAULT_ZONES_THUMB))
FORBIDDEN_9X16 = ("top_ui", "right_rail", "bottom_ui")

# Internal canonical copies used by all functions (tamper-proof).
_ZONES_9X16 = {k: tuple(v) for k, v in _DEFAULT_ZONES_9X16.items()}
_ZONES_THUMB = {k: tuple(v) for k, v in _DEFAULT_ZONES_THUMB.items()}
_FORBIDDEN_9X16 = tuple(FORBIDDEN_9X16)

# Minimum element size (w>=24, h>=16)
_MIN_W = 24
_MIN_H = 16

# Max elements in check_layout (fail closed)
_MAX_ELEMENTS = 64

# Max fraction of safe area a single element may cover (9x16 only)
_AREA_LIMIT = 0.30

# Characters that are not allowed in element names: bidi, zero-width, control.
_FORBIDDEN_NAME_CHARS = set()
for _cp in range(0x202A, 0x202E + 1):  # bidi LRE/RLE/PDF/LRO/RLO
    _FORBIDDEN_NAME_CHARS.add(_cp)
for _cp in range(0x2066, 0x2069 + 1):  # bidi isolates
    _FORBIDDEN_NAME_CHARS.add(_cp)
for _cp in range(0x200B, 0x200D + 1):  # zero-width (ZWJ/ZWNJ special-case)
    _FORBIDDEN_NAME_CHARS.add(_cp)
_FORBIDDEN_NAME_CHARS.add(0xFEFF)  # BOM
_FORBIDDEN_NAME_CHARS.add(0x2060)  # word joiner
_FORBIDDEN_NAME_CHARS.add(0x00AD)  # soft hyphen
_FORBIDDEN_NAME_CHARS.add(0x061C)  # Arabic letter mark
_FORBIDDEN_NAME_CHARS.add(0x180E)  # Mongolian vowel separator
_FORBIDDEN_NAME_CHARS.add(0x200E)  # LRM
_FORBIDDEN_NAME_CHARS.add(0x200F)  # RLM
# Lone surrogates (0xD800-0xDFFF) bhi naam jaanch mein band hain.

# Secret-like name patterns (never echo the actual name in errors)
_SECRET_PATTERNS = [
    re.compile(r"(?i)(api_key|password|token|secret)\s*="),
    re.compile(r"(?i)(gsk_|ghp_|AIza)"),
    re.compile(r"://[^/@]+@"),
]


def _is_finite_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _validate_box(box):
    """Return integer (x,y,w,h) after strict validation.

    Fractional pixels outward round hote hain (x/y floor, kinara ceil)
    taaki jaancha gaya box asal box se kabhi chhota na ho — PIL
    textlength wale fractional caller (thumbnail_engine) bhi chalte
    hain aur gate dheela nahi hota.
    """
    if not isinstance(box, (tuple, list)):
        raise ValueError("box format galat hai")
    if len(box) != 4:
        raise ValueError("box maap galat hai")
    x, y, w, h = box
    if not all(_is_finite_number(v) for v in (x, y, w, h)):
        raise ValueError("box mein galat number hai")
    if w <= 0 or h <= 0:
        raise ValueError("box ki width/height positive honi chahiye")
    x0, y0 = math.floor(x), math.floor(y)
    x1, y1 = math.ceil(x + w), math.ceil(y + h)
    return x0, y0, x1 - x0, y1 - y0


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


def _is_devanagari(ch):
    return 0x0900 <= ord(ch) <= 0x097F


def _valid_element_name(name):
    """Check element name: non-empty after strip, no forbidden chars.
    ZWJ/ZWNJ allowed only between Devanagari letters."""
    if not isinstance(name, str):
        return False
    stripped = name.strip()
    if not stripped:
        return False
    if len(stripped) > 100:
        return False
    for i, ch in enumerate(stripped):
        cp = ord(ch)
        if cp < 32:
            return False
        if 0xD800 <= cp <= 0xDFFF:  # lone surrogate
            return False
        if cp in _FORBIDDEN_NAME_CHARS:
            if cp in (0x200C, 0x200D):
                if i == 0 or i == len(stripped) - 1:
                    return False
                if not (_is_devanagari(stripped[i - 1])
                        and _is_devanagari(stripped[i + 1])):
                    return False
                continue
            return False
    return True


def _looks_secret(name):
    return any(p.search(name) for p in _SECRET_PATTERNS)


def check_box(box, kind="9x16"):
    """box=(x,y,w,h) -> {ok, violations:[zone...]}"""
    if not isinstance(kind, str) or kind not in ("9x16", "thumb"):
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
        # Area fraction limit (9x16 only) — poori safe jagah gherna band
        if (w * h) / (safe[2] * safe[3]) > _AREA_LIMIT:
            violations.append("area_too_large")
    else:
        if _overlap((x, y, w, h), badge):
            violations.append("duration_badge")
        if not _inside_zone((x, y, w, h), safe) and "duration_badge" not in violations:
            violations.append("outside_safe")

    # Minimum size check
    if w < _MIN_W or h < _MIN_H:
        violations.append("too_small")

    return {"ok": not violations, "violations": violations}


# Named zones for 9x16: naam wala element apni zone ke andar hi ho.
# Thumb title zone jaan-boojh kar enforce nahi (asal caller 760 se
# chauda title rakhta hai) — thumb par sirf safe/badge niyam.
_NAMED_ZONES_9X16 = {
    "caption": "caption",
    "cta": "cta",
    "hook_title": "hook_title",
    "title": "hook_title",  # alias
    "hook": "hook_title",   # alias
}


def check_layout(elements, kind="9x16"):
    """elements: {naam: box}. Saare pass tabhi ok."""
    if not isinstance(kind, str) or kind not in ("9x16", "thumb"):
        raise ValueError("kind sirf '9x16' ya 'thumb' ho sakta hai")
    if not isinstance(elements, dict) or not elements:
        raise ValueError("elements dict hona chahiye aur khaali nahi")
    if len(elements) > _MAX_ELEMENTS:
        raise ValueError(
            f"elements ki sankhya {_MAX_ELEMENTS} se zyada nahi ho sakti")
    results = {}
    boxes = {}
    seen_canonical = set()
    for name, box in elements.items():
        if not _valid_element_name(name):
            raise ValueError("element naam galat hai")
        if _looks_secret(name):
            raise ValueError("element naam galat hai")  # no echo
        canonical = name.strip()
        if canonical in seen_canonical:
            raise ValueError("duplicate element name after strip")
        seen_canonical.add(canonical)
        res = check_box(box, kind)
        if kind == "9x16" and canonical in _NAMED_ZONES_9X16:
            zone = _ZONES_9X16[_NAMED_ZONES_9X16[canonical]]
            if not _inside_zone(_validate_box(box), zone):
                res["violations"].append("wrong_zone:" + canonical)
                res["ok"] = False
        results[name] = res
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


def _has_symlink_ancestor(path):
    """Return True if path ya uska koi ancestor directory symlink hai."""
    current = path
    while True:
        if os.path.islink(current):
            return True
        parent = os.path.dirname(current)
        if parent == current:
            return False
        current = parent


def render_overlay_png(out_path, size=(1080, 1920)):
    """Safe-zone lock template PNG — kisi bhi frame par chipka kar dekho."""
    if isinstance(size, bool) or not isinstance(size, (tuple, list)) or len(size) != 2:
        raise ValueError("size tuple/list aur 2 numbers hone chahiye")
    w, h = size
    if isinstance(w, bool) or isinstance(h, bool) or not isinstance(w, int) or not isinstance(h, int):
        raise ValueError("size integers hone chahiye")
    if not (16 <= w <= 4096 and 16 <= h <= 4096):
        raise ValueError("size 16 se 4096 ke beech hona chahiye")

    # Aspect ratio check: asal 9:16 = 0.5625, tolerance 0.005
    ratio = w / h if h else 0
    if abs(ratio - 9 / 16) > 0.005:
        raise ValueError("size ka aspect ratio 9:16 ke paas hona chahiye")

    if not isinstance(out_path, (str, os.PathLike)):
        raise ValueError("out_path galat hai")
    dest = os.fspath(out_path)
    if not dest:
        raise ValueError("out_path khaali nahi ho sakta")
    if not dest.lower().endswith(".png"):
        raise ValueError("out_path .png hona chahiye")

    dest_abs = os.path.abspath(dest)
    parent = os.path.dirname(dest_abs)
    if not os.path.isdir(parent):
        raise ValueError("parent directory exist nahi karti")
    if _has_symlink_ancestor(parent):
        raise ValueError("parent directory ya uske ancestors symlink nahi ho sakte")
    if os.path.islink(dest_abs):
        raise ValueError("out_path symlink nahi ho sakta")
    if os.path.exists(dest_abs):
        if os.path.isdir(dest_abs):
            raise ValueError("out_path directory nahi ho sakti")
        st = os.stat(dest_abs)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError("out_path regular file nahi hai (FIFO/device etc.)")
        if st.st_nlink > 1:
            raise ValueError("out_path hardlink hai, overwrite nahi kar sakte")
        # Regular .png overwrite allowed hai (overlay regeneration)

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
        os.replace(tmp_path, dest_abs)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass  # C49:CLEANUP
        raise
    return out_path
