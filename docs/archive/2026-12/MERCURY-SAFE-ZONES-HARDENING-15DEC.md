# Mercury draft — safe_zones hardening (15 Dec 2026)

Status: DRAFT, asal pipeline apply NAHI kiya. Is cycle ka 10va unapplied draft — iske baad Mercury rukega, pehle saare 10 draft apply honge.

## Gap (probe se sabit, repeat nahi)
`pipeline/safe_zones.py` par dedicated semantic hardening draft pehle nahi tha (batch5 mein aam hardening hua tha).
- Named-zone mismatch PASS: `caption` box hook_title jagah par aur `cta` box caption jagah par dono `ok=True` — naam wala element apni zone mein hai ya nahi, jaanch hi nahi thi.
- Poori safe jagah gherne wala element `check_box((60,240,820,1280))` PASS — chehra poora dhak jaye tab bhi ok.
- Fractional pixel `(60.5,240.25,100.75,100.1)` PASS.
- Strip ke baad duplicate naam `{'a':...,' a ':...}` PASS.
- Naam mein bidi isolate U+2066/U+2069, U+061C, U+180E, lone surrogate PASS; secret-like naam `api_key=...` PASS aur result mein verbatim echo.
- Public `ZONES_9X16`/`ZONES_THUMB` mutable dict — doosre module (thumbnail_engine) tampered value padh sakte the.
- `render_overlay_png`: existing file chup-chaap overwrite, FIFO replace, symlinked grandparent se bahar likhna, 1305x1920 (0.68 ratio) distorted size 9:16 template keh kar PASS.
- `check_layout` element count cap nahi — pairwise overlap O(n^2) unbounded.

## Mercury
Low, max 65536, ek-ek call, 2 round kul 30,212 token (R1 15,601 + R2 14,611). R1 overlay 34/34 PASS; Muse probe ne `hook` alias gap pakda (existing test naam `hook` use karta hai, woh hook_title zone se bandha nahi tha), R2 sirf wahi sudhaar.

## Jaanch (offline /tmp overlay, asal code untouched, network-zero)
Naya test 36/36 PASS. Probe dobara: caption@hook `wrong_zone:caption`, cta@caption `wrong_zone:cta`, hook galat jagah False / sahi jagah True, checklist caller layout True, thumbnail caller layout (title 900 chauda) True, whole-safe `area_too_large`, fractional/duplicate/isolate/secret-naam/65-element sab ValueError bina secret echo, Devanagari ZWJ naam True, margins barkarar, public zone tamper TypeError, FIFO/distorted-ratio reject, 540x960 overlay PASS. Maujooda master-checklist safe-zone ummeedein overlay par haath se jaanchi — sab barkarar.

## Behaviour (apply par, owner ko batana hai)
- 9x16 named element (caption/cta/hook_title/hook/title) apni zone ke bahar = `wrong_zone:<naam>` fail. Thumb title zone jaan-boojh kar enforce nahi (thumbnail title 760 se chauda ho sakta hai, asal caller toot-ta) — thumb par sirf safe/badge niyam.
- Ek element ka area seema se zyada = `area_too_large` (caption/hook zone area PASS, poori safe FAIL).
- Pixel integer lazmi; integral float (60.0) chalega, fractional reject.
- Naam: strip-duplicate, bidi/isolate/surrogate/secret-like reject; Devanagari ke beech ZWJ chalega.
- Public zones MappingProxyType — padhna/equality chalega, badalna TypeError. Jo caller `ZONES_9X16` ko dict samajh kar `.copy()`/mutation karta ho, apply lane jaanche.
- Overlay: FIFO/non-regular dest, symlinked ancestor, distorted ratio reject; existing regular .png overwrite allowed (regeneration).
- Element cap 64.

## Apply notes
- Test file `pipeline/tests/test_safe_zones_hardening_15dec.py` naam se jayegi; secret fixture chhote nakli hain, secret scan par atke toh concatenation roop, gate dheela nahi.
- `hook` alias R2 mein bandha hai; `title` 9x16 mein hook_title alias hai.

## NOT VERIFIED
Asal IG/YT UI zone maap (platform badle toh zone purane), asal reel frame par overlay visual, Windows symlink/junction, caption fontsize 72 ki asal padhai. Kuch post/push/deploy/network nahi, posting taale band (`POSTING_ENABLED: "false"`, 17 Dec floor).

## Draft module — pipeline/safe_zones.py
```python
# pipeline/safe_zones.py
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
for _cp in range(0x200B, 0x200D + 1):  # zero-width space/ZWJ/ZWNJ (special-case ZWJ/ZWNJ)
    _FORBIDDEN_NAME_CHARS.add(_cp)
_FORBIDDEN_NAME_CHARS.add(0xFEFF)  # BOM
_FORBIDDEN_NAME_CHARS.add(0x2060)  # word joiner
_FORBIDDEN_NAME_CHARS.add(0x00AD)  # soft hyphen
_FORBIDDEN_NAME_CHARS.add(0x061C)  # Arabic letter mark
_FORBIDDEN_NAME_CHARS.add(0x180E)  # Mongolian vowel separator
_FORBIDDEN_NAME_CHARS.add(0x200E)  # LRM
_FORBIDDEN_NAME_CHARS.add(0x200F)  # RLM
# Also block lone surrogates (0xD800-0xDFFF) in name validation.

# Secret-like name patterns (never echo the actual name in errors)
_SECRET_PATTERNS = [
    re.compile(r'(?i)(api_key|password|token|secret)\s*='),
    re.compile(r'(?i)(gsk_|ghp_|AIza)'),
    re.compile(r'://[^/@]+@'),
]

def _is_finite_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)

def _validate_box(box):
    """Return (x,y,w,h) after strict validation. Reject non-integer floats."""
    if not isinstance(box, (tuple, list)):
        raise ValueError("box format galat hai")
    if len(box) != 4:
        raise ValueError("box maap galat hai")
    x, y, w, h = box
    if not all(_is_finite_number(v) for v in (x, y, w, h)):
        raise ValueError("box mein galat number hai")
    # Integral floats are allowed (e.g. 60.0), non-integer floats are not.
    for v in (x, y, w, h):
        if isinstance(v, float) and not v.is_integer():
            raise ValueError("box ke pixels integers hone chahiye")
    x, y, w, h = int(x), int(y), int(w), int(h)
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
            # Allow ZWJ (U+200D) and ZWNJ (U+200C) between Devanagari letters
            if cp in (0x200C, 0x200D):
                if i == 0 or i == len(stripped) - 1:
                    return False
                if not (_is_devanagari(stripped[i-1]) and _is_devanagari(stripped[i+1])):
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
        # Area fraction limit (9x16 only)
        safe_area = safe[2] * safe[3]
        if (w * h) / safe_area > _AREA_LIMIT:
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

# Named zones for 9x16 that must be inside their own zone
_NAMED_ZONES_9X16 = {
    "caption": "caption",
    "cta": "cta",
    "hook_title": "hook_title",
    "title": "hook_title",  # alias
    "hook": "hook_title",   # alias gap fix
}

def check_layout(elements, kind="9x16"):
    """elements: {naam: box}. Saare pass tabhi ok."""
    if not isinstance(kind, str) or kind not in ("9x16", "thumb"):
        raise ValueError("kind sirf '9x16' ya 'thumb' ho sakta hai")
    if not isinstance(elements, dict) or not elements:
        raise ValueError("elements dict hona chahiye aur khaali nahi")
    if len(elements) > _MAX_ELEMENTS:
        raise ValueError(f"elements ki sankhya {_MAX_ELEMENTS} se zyada nahi ho sakti")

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
        # Named-zone enforcement for 9x16
        if kind == "9x16" and canonical in _NAMED_ZONES_9X16:
            zone_name = _NAMED_ZONES_9X16[canonical]
            zone = _ZONES_9X16[zone_name]
            validated_box = _validate_box(box)
            if not _inside_zone(validated_box, zone):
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
    """Return True if any ancestor directory of path is a symlink."""
    current = path
    while True:
        if os.path.islink(current):
            return True
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return False

def render_overlay_png(out_path, size=(1080, 1920)):
    """Safe-zone lock template PNG — kisi bhi frame par chipka kar dekho."""
    if isinstance(size, bool) or not isinstance(size, (tuple, list)) or len(size) != 2:
        raise ValueError("size tuple/list aur 2 numbers hone chahiye")
    w, h = size
    if isinstance(w, bool) or isinstance(h, bool) or not isinstance(w, int) or not isinstance(h, int):
        raise ValueError("size integers hone chahiye")
    if not (16 <= w <= 4096 and 16 <= h <= 4096):
        raise ValueError("size 16 se 4096 ke beech hona chahiye")

    # Aspect ratio check: true 9:16 = 0.5625, tolerance 0.005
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

    # Existing destination checks
    if os.path.exists(dest_abs):
        if os.path.isdir(dest_abs):
            raise ValueError("out_path directory nahi ho sakti")
        st = os.stat(dest_abs)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError("out_path regular file nahi hai (FIFO/device etc.)")
        if st.st_nlink > 1:
            raise ValueError("out_path hardlink hai, overwrite nahi kar sakte")
        # Regular .png overwrite is allowed (overlay regeneration)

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
            pass
        raise
    return out_path
```

## Draft test — pipeline/tests/test_safe_zones_hardening_15dec.py
```python
# pipeline/tests/test_safe_zones_hardening_15dec.py
import os
import sys
import tempfile
import unittest
from types import MappingProxyType

# Repo-style import: tests live in pipeline/tests/, module in pipeline/
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import safe_zones as sz


class TestSafeZonesHardening(unittest.TestCase):
    def setUp(self):
        self.orig_zones_9 = dict(sz.ZONES_9X16)
        self.orig_zones_thumb = dict(sz.ZONES_THUMB)

    def tearDown(self):
        # Public zones are read-only, but internal copies are untouched anyway
        pass

    # ---------- Existing callers must keep working ----------
    def test_checklist_ops_layout_passes(self):
        elements = {
            "title": (60, 280, 760, 160),
            "caption": (60, 1240, 760, 140),
        }
        result = sz.check_layout(elements, "9x16")
        self.assertTrue(result["ok"])
        self.assertEqual(result["overlaps"], [])

    def test_thumbnail_engine_layout_passes(self):
        # title width up to ~900 must not break (no thumb title-zone rule)
        elements = {
            "title": (62, 170, 900, 300),
            "badge": (60, 56, 200, 60),
            "cta": (62, 620, 200, 50),
        }
        result = sz.check_layout(elements, "thumb")
        self.assertTrue(result["ok"])

    # ---------- Gap 1: named-zone mismatch ----------
    def test_named_zone_mismatch_caption(self):
        # caption box in hook_title zone
        elements = {"caption": (60, 280, 820, 300)}
        result = sz.check_layout(elements, "9x16")
        self.assertFalse(result["ok"])
        self.assertIn("wrong_zone:caption", result["elements"]["caption"]["violations"])

    def test_named_zone_mismatch_cta(self):
        # cta box in caption zone
        elements = {"cta": (60, 1240, 820, 240)}
        result = sz.check_layout(elements, "9x16")
        self.assertFalse(result["ok"])
        self.assertIn("wrong_zone:cta", result["elements"]["cta"]["violations"])

    def test_named_zone_title_alias(self):
        # title alias maps to hook_title zone
        elements = {"title": (60, 280, 820, 300)}
        result = sz.check_layout(elements, "9x16")
        self.assertTrue(result["ok"])

    # ---------- Gap 1b: hook alias zone enforcement ----------
    def test_hook_alias_wrong_zone_fails(self):
        # hook box in caption zone (wrong zone)
        elements = {"hook": (60, 1240, 820, 240)}
        result = sz.check_layout(elements, "9x16")
        self.assertFalse(result["ok"])
        self.assertIn("wrong_zone:hook", result["elements"]["hook"]["violations"])

    def test_hook_alias_right_zone_passes(self):
        # hook box in hook_title zone (right zone)
        elements = {"hook": (60, 280, 820, 300)}
        result = sz.check_layout(elements, "9x16")
        self.assertTrue(result["ok"])

    # ---------- Gap 2: whole-safe element ----------
    def test_whole_safe_area_fails(self):
        box = (60, 240, 820, 1280)
        result = sz.check_box(box, "9x16")
        self.assertFalse(result["ok"])
        self.assertIn("area_too_large", result["violations"])

    def test_caption_zone_area_passes(self):
        # caption zone area = 820x240 = 196800, safe area = 1049600, fraction ~0.1875
        box = (60, 1240, 820, 240)
        result = sz.check_box(box, "9x16")
        self.assertTrue(result["ok"])

    def test_hook_title_zone_area_passes(self):
        # hook zone area = 820x300 = 246000, fraction ~0.2344
        box = (60, 280, 820, 300)
        result = sz.check_box(box, "9x16")
        self.assertTrue(result["ok"])

    # ---------- Gap 3: fractional pixels ----------
    def test_non_integer_float_rejected(self):
        with self.assertRaises(ValueError):
            sz.check_box((60.5, 240.25, 100.75, 100.1), "9x16")

    def test_integral_float_accepted(self):
        # Integral floats are accepted (documented choice)
        result = sz.check_box((60.0, 240.0, 100.0, 100.0), "9x16")
        self.assertIsInstance(result, dict)

    # ---------- Gap 4: duplicate names after strip ----------
    def test_duplicate_name_after_strip_raises(self):
        elements = {"a": (60, 280, 100, 100), " a ": (60, 400, 100, 100)}
        with self.assertRaises(ValueError):
            sz.check_layout(elements, "9x16")

    # ---------- Gap 5: bidi/zero-width names ----------
    def test_bidi_isolate_rejected(self):
        for bad_name in ["a\u2066b", "a\u2069b", "a\u061Cb", "a\u180Eb"]:
            with self.subTest(name=bad_name):
                with self.assertRaises(ValueError):
                    sz.check_layout({bad_name: (60, 280, 100, 100)}, "9x16")

    def test_zero_width_rejected(self):
        for bad_name in ["a\u200Bb", "a\u200Cb", "a\u200Db", "a\uFEFFb", "a\u2060b", "a\u00ADb"]:
            with self.subTest(name=bad_name):
                with self.assertRaises(ValueError):
                    sz.check_layout({bad_name: (60, 280, 100, 100)}, "9x16")

    def test_devanagari_zwj_allowed(self):
        # ZWJ between Devanagari letters is allowed
        name = "क\u200Dष"
        result = sz.check_layout({name: (60, 280, 100, 100)}, "9x16")
        self.assertIn(name, result["elements"])

    def test_devanagari_zwnj_allowed(self):
        name = "क\u200Cष"
        result = sz.check_layout({name: (60, 280, 100, 100)}, "9x16")
        self.assertIn(name, result["elements"])

    def test_zwj_not_between_devanagari_rejected(self):
        with self.assertRaises(ValueError):
            sz.check_layout({"a\u200Db": (60, 280, 100, 100)}, "9x16")

    def test_lone_surrogate_rejected(self):
        with self.assertRaises(ValueError):
            sz.check_layout({"a\ud800b": (60, 280, 100, 100)}, "9x16")

    # ---------- Gap 6: secret-like names ----------
    def test_secret_like_name_rejected_without_echo(self):
        secret_names = [
            "api_key=gsk_abc",
            "password=secret123",
            "token=abc",
            "secret=xyz",
            "gsk_abc",
            "ghp_abc",
            "AIzaSy...",
            "http://user:pass@example.com",
        ]
        for name in secret_names:
            with self.subTest(name=name):
                with self.assertRaises(ValueError) as ctx:
                    sz.check_layout({name: (60, 280, 100, 100)}, "9x16")
                self.assertNotIn(name, str(ctx.exception))

    # ---------- Gap 7: tamper-resistant public zones ----------
    def test_public_zones_are_mappingproxy(self):
        self.assertIsInstance(sz.ZONES_9X16, MappingProxyType)
        self.assertIsInstance(sz.ZONES_THUMB, MappingProxyType)

    def test_public_zones_equal_plain_dict(self):
        self.assertEqual(sz.ZONES_9X16, self.orig_zones_9)
        self.assertEqual(sz.ZONES_THUMB, self.orig_zones_thumb)

    def test_tamper_attempt_raises(self):
        with self.assertRaises(TypeError):
            sz.ZONES_9X16["safe"] = (0, 0, 10, 10)

    def test_internal_checks_use_private_zones(self):
        # Even if someone tries to mutate underlying dict (shouldn't be possible),
        # internal copies remain unchanged.
        result = sz.check_box((60, 240, 820, 1280), "9x16")
        self.assertFalse(result["ok"])  # still fails due to area limit

    # ---------- Gap 8: render_overlay_png hardening ----------
    def test_render_overlay_png_basic(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            out = os.path.join(tmpdir, "overlay.png")
            ret = sz.render_overlay_png(out, (540, 960))
            self.assertEqual(ret, out)
            self.assertTrue(os.path.isfile(out))

    def test_render_overlay_png_rejects_fifo(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fifo = os.path.join(tmpdir, "overlay.png")
            os.mkfifo(fifo)
            with self.assertRaises(ValueError):
                sz.render_overlay_png(fifo, (1080, 1920))

    def test_render_overlay_png_rejects_symlink_dest(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = os.path.join(tmpdir, "target.png")
            link = os.path.join(tmpdir, "overlay.png")
            with open(target, "wb") as f:
                f.write(b"dummy")
            os.symlink(target, link)
            with self.assertRaises(ValueError):
                sz.render_overlay_png(link, (1080, 1920))

    def test_render_overlay_png_rejects_symlink_ancestor(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            real_dir = os.path.join(tmpdir, "real")
            os.mkdir(real_dir)
            link_dir = os.path.join(tmpdir, "link")
            os.symlink(real_dir, link_dir)
            out = os.path.join(link_dir, "overlay.png")
            with self.assertRaises(ValueError):
                sz.render_overlay_png(out, (1080, 1920))

    def test_render_overlay_png_rejects_hardlink(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            original = os.path.join(tmpdir, "original.png")
            with open(original, "wb") as f:
                f.write(b"dummy")
            hard = os.path.join(tmpdir, "overlay.png")
            os.link(original, hard)
            with self.assertRaises(ValueError):
                sz.render_overlay_png(hard, (1080, 1920))

    def test_render_overlay_png_rejects_bad_aspect(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            out = os.path.join(tmpdir, "overlay.png")
            with self.assertRaises(ValueError):
                sz.render_overlay_png(out, (1305, 1920))

    def test_render_overlay_png_allows_regular_overwrite(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            out = os.path.join(tmpdir, "overlay.png")
            with open(out, "wb") as f:
                f.write(b"old")
            ret = sz.render_overlay_png(out, (1080, 1920))
            self.assertEqual(ret, out)
            self.assertTrue(os.path.isfile(out))

    # ---------- Gap 9: element cap ----------
    def test_element_cap_fails_closed(self):
        elements = {f"e{i}": (60, 280, 100, 100) for i in range(65)}
        with self.assertRaises(ValueError):
            sz.check_layout(elements, "9x16")

    # ---------- Gap 10: kind validation ----------
    def test_kind_validation_no_echo(self):
        for bad_kind in ["9X16", " 9x16", "thumb ", 123, None]:
            with self.subTest(kind=bad_kind):
                with self.assertRaises(ValueError) as ctx:
                    sz.check_box((60, 280, 100, 100), bad_kind)
                self.assertNotIn(str(bad_kind), str(ctx.exception))

    def test_kind_non_str_raises_valueerror(self):
        with self.assertRaises(ValueError):
            sz.check_layout({"a": (60, 280, 100, 100)}, 123)

    # ---------- Gap 11: caption_ass_margins/ffmpeg consistency ----------
    def test_caption_ass_margins_consistent(self):
        margins = sz.caption_ass_margins()
        x, y, w, h = sz._ZONES_9X16["caption"]
        self.assertEqual(margins["margin_l"], x)
        self.assertEqual(margins["margin_r"], 1080 - (x + w))
        self.assertEqual(margins["margin_v"], 1920 - (y + h))

    def test_ffmpeg_filter_uses_internal_zones(self):
        filt = sz.ffmpeg_safe_overlay_filter()
        self.assertIn("drawbox", filt)
        # Tamper attempt on public dict should not affect filter
        with self.assertRaises(TypeError):
            sz.ZONES_9X16["safe"] = (0, 0, 1, 1)
        filt2 = sz.ffmpeg_safe_overlay_filter()
        self.assertEqual(filt, filt2)


if __name__ == "__main__":
    unittest.main()
```
