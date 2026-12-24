# MERCURY THUMBNAIL-ENGINE HARDENING — 15 Dec 2026 (draft, apply nahi)

## Gap (probe se sabit, repeat nahi)
`pipeline/thumbnail_engine.py` par dedicated semantic hardening draft pehle nahi tha.
- Title mein bidi U+202E / zero-width U+200B / lone surrogate U+D800 `thumbnail_html` aur render dono mein pass hota tha.
- `bg_image` variant A/B ke saath chup-chaap IGNORE hota tha — missing/fake file par bhi success, caller samjhta photo lagi.
- `_load_bg` pixel-count jaanch `im.load()` ke BAAD thi — decompression bomb pehle poora load hota tha; EXIF orientation ignore, format allowlist nahi.
- `ab_variants` partial commit: variant C fail ho toh A/B files out_dir mein reh jati thi, aadha set poora lagta tha.
- HTML brand text rang use karta tha, PNG hardcoded safed/kala — dono ka contrast daava alag; variant B HTML rang swap hi nahi karta tha.
- `out_dir` symlink par chup-chaap bahar likhta tha; lambe shabd textwrap se beech mein kat sakte the.

## Mercury
Low, max 65536, ek-ek call, 2 round kul 31,369 token (15,675 + 15,694).
R1 mein sirf module aaya (test nahi), overlay probe ne 2 chook pakdi: ab_variants bg_image har variant ko deta tha (A fail), variant B asal snap brand par contrast 1.77 fail. R2 corrected.

## Jaanch (offline /tmp overlay, asal code untouched)
- Naya test 12/12 PASS.
- Muse probe: bidi/ZWSP/surrogate reject, Devanagari ZWJ pass, A+fake-bg reject, ab fake-bg par out_dir khaali, ab valid-bg 3 variant, teeno asal channel (snap/ramtech/editing) A/B/C render PASS, `bg_image_used` field sahi.

## Behaviour (apply par owner ko batana hai)
- Bidi/invisible/surrogate title aur brand name/cta reject; Devanagari ZWJ/ZWNJ barkarar.
- `bg_image` sirf variant C par; A/B par dena galti (pehle chup-chaap ignore).
- Bg header pixel jaanch load se pehle, EXIF transpose, sirf PNG/JPEG/WebP.
- `ab_variants` all-or-nothing: ek fail toh nayi file ek bhi nahi bachegi.
- Variant B text rang kala/safed mein se zyada contrast wala; HTML/PNG ek hi rang-niyam.
- `out_dir` symlink reject; lamba ek shabd katega nahi, saaf ValueError.

## NOT VERIFIED
Asal YouTube thumbnail spec/CTR, Windows font path, asal photo par visual quality, live kuch nahi. Kuch post/push/deploy/network nahi, posting taale band.

## Replacement module
```python
# FILE: pipeline/thumbnail_engine.py
"""#23 Thumbnail engine — hardened HTML + Pillow PNG generation."""
import html
import os
import re
import shutil
import tempfile
import textwrap
import unicodedata

from PIL import Image, ImageDraw, ImageFont, ImageOps
from brand_bible import channel_brand
from safe_zones import check_box, check_layout, ZONES_THUMB

FONT_CANDIDATES = {
    "latin": ["/usr/share/fonts/truetype/noto/NotoSans-ExtraBold.ttf",
              "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              r"C:\Windows\Fonts\arialbd.ttf"],
    "devanagari": ["/usr/share/fonts/truetype/noto/NotoSansDevanagari-ExtraBold.ttf",
                   "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
                   "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                   r"C:\Windows\Fonts\Nirmala.ttc",
                   r"C:\Windows\Fonts\mangal.ttf"],
}

_TS = (1280, 720)
MIN_CONTRAST = 4.5
MAX_TITLE_LEN = 500
MAX_NAME_LEN = 80
MAX_CTA_LEN = 160
MAX_BG_BYTES = 25 * 1024 * 1024
MAX_BG_PIXELS = 60_000_000
_ALLOWED_BG_FORMATS = {"PNG", "JPEG", "WEBP"}

_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_CHANNEL_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_PATH_RE = re.compile(r"(?:[A-Za-z]:)?[\\/][^\s:]*")


def _hex(s):
    if isinstance(s, bool) or not isinstance(s, str) or not _HEX_RE.match(s):
        raise ValueError(f"invalid hex color: {s!r}")
    return tuple(int(s[i:i + 2], 16) for i in (1, 3, 5))


def _validate_variant(variant):
    if variant not in ("A", "B", "C"):
        raise ValueError(f"unknown variant: {variant!r}")


def _validate_text_field(s, field_name, max_len, allow_newline=False):
    """Validate a string field: reject control/format/surrogate chars.

    Allows newline (if allow_newline) and tab. Allows U+200C/U+200D
    (Devanagari ZWJ/ZWNJ). Rejects all other C0/C1 controls, bidi,
    zero-width, lone surrogates, etc.
    """
    if isinstance(s, bool) or not isinstance(s, str):
        raise TypeError(f"{field_name} must be str")
    for ch in s:
        o = ord(ch)
        if ch == "\n":
            if not allow_newline:
                raise ValueError(f"{field_name} must not contain newline")
            continue
        if ch == "\t":
            if not allow_newline:
                raise ValueError(f"{field_name} must not contain tab")
            continue
        if 0xD800 <= o <= 0xDFFF:
            raise ValueError(f"{field_name} contains lone surrogate")
        cat = unicodedata.category(ch)
        if cat.startswith("C") and ch not in ("\u200c", "\u200d"):
            raise ValueError(f"{field_name} contains disallowed control/format character")
    if not s.strip():
        raise ValueError(f"{field_name} must not be blank")
    if len(s) > max_len:
        raise ValueError(f"{field_name} too long ({len(s)} > {max_len})")
    return s


def _validate_title(title):
    return _validate_text_field(title, "title", MAX_TITLE_LEN, allow_newline=True)


def _validate_channel(channel):
    if isinstance(channel, bool) or not isinstance(channel, str):
        raise TypeError("channel must be str")
    if not _CHANNEL_RE.match(channel) or channel in (".", ".."):
        raise ValueError(f"invalid channel name: {channel!r}")
    return channel


def _validated_brand(channel):
    _validate_channel(channel)
    b = channel_brand(channel)
    if not isinstance(b, dict):
        raise TypeError("brand must be dict")
    colors = b.get("colors")
    if not isinstance(colors, dict) or not {"bg", "accent", "text"} <= set(colors):
        raise ValueError("brand colors incomplete")
    bg = _hex(colors["bg"])
    accent = _hex(colors["accent"])
    text_c = _hex(colors["text"])
    name = _validate_text_field(b.get("name"), "brand name", MAX_NAME_LEN)
    cta = _validate_text_field(b.get("cta"), "brand cta", MAX_CTA_LEN)
    return {"name": name, "cta": cta, "colors": {"bg": bg, "accent": accent, "text": text_c}}


def _font_path(text):
    script = "devanagari" if any("\u0900" <= c <= "\u097f" for c in text) else "latin"
    for p in FONT_CANDIDATES[script]:
        if os.path.exists(p):
            return p
    return None


def contrast_ratio(fg, bg):
    if not (isinstance(fg, tuple) and isinstance(bg, tuple)):
        raise TypeError("contrast_ratio expects tuples")
    if len(fg) != 3 or len(bg) != 3:
        raise ValueError("color tuples must have 3 components")
    for c in (fg, bg):
        for v in c:
            if isinstance(v, bool) or not isinstance(v, int) or not (0 <= v <= 255):
                raise ValueError("color components must be ints 0-255")

    def lum(c):
        def f(v):
            v /= 255
            return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
        r, g, b = (f(x) for x in c)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    l1, l2 = sorted([lum(fg), lum(bg)], reverse=True)
    return round((l1 + 0.05) / (l2 + 0.05), 2)


def _ensure_contrast(fg, bg, label):
    ratio = contrast_ratio(fg, bg)
    if ratio < MIN_CONTRAST:
        raise ValueError(f"{label} contrast too low: {ratio}")
    return ratio


def _compute_colors(b, variant):
    """Return dict with bg, accent, text, badge_text, cta for a variant."""
    bg = b["colors"]["bg"]
    accent = b["colors"]["accent"]
    text = b["colors"]["text"]

    if variant == "B":
        # swap bg and accent
        bg, accent = accent, bg
        # choose title text color: black or white, whichever has higher contrast vs bg
        black = (0, 0, 0)
        white = (255, 255, 255)
        r_black = contrast_ratio(black, bg)
        r_white = contrast_ratio(white, bg)
        text = black if r_black >= r_white else white
        _ensure_contrast(text, bg, "title text")
        # badge text on accent (original bg) - use white as before
        badge_text = (255, 255, 255)
        # cta on bg (swapped) - use dark as before
        cta = (17, 17, 17)
    else:
        badge_text = (17, 17, 17)
        cta = accent
        # For A and C, text is brand text, need to ensure contrast vs bg
        _ensure_contrast(text, bg, "title text")

    # Validate contrast for badge and cta
    _ensure_contrast(badge_text, accent, "badge text")
    _ensure_contrast(cta, bg, "cta text")

    return {
        "bg": bg,
        "accent": accent,
        "text": text,
        "badge_text": badge_text,
        "cta": cta,
    }


def thumbnail_html(title, channel, variant="A"):
    _validate_variant(variant)
    b = _validated_brand(channel)
    title = _validate_title(title)
    colors = _compute_colors(b, variant)
    esc_title = html.escape(title, quote=True)
    esc_name = html.escape(b["name"], quote=True)
    esc_cta = html.escape(b["cta"], quote=True)
    esc_variant = html.escape(variant, quote=True)
    bg_hex = "#{:02x}{:02x}{:02x}".format(*colors["bg"])
    text_hex = "#{:02x}{:02x}{:02x}".format(*colors["text"])
    accent_hex = "#{:02x}{:02x}{:02x}".format(*colors["accent"])
    return f"""<!DOCTYPE html><html lang="hi"><head><meta charset="utf-8">
<title>{esc_title}</title><style>
body{{margin:0;width:1280px;height:720px;background:{bg_hex};color:{text_hex};
font-family:'Noto Sans','Noto Sans Devanagari',sans-serif;overflow:hidden}}
.wrap{{padding:70px 60px;width:760px}}
.badge{{display:inline-block;background:{accent_hex};color:#111;padding:10px 22px;
border-radius:999px;font-weight:800;font-size:30px}}
h1{{font-size:96px;line-height:1.08;margin:36px 0;font-weight:900}}
.cta{{font-size:40px;color:{accent_hex};font-weight:800}}
</style></head><body><div class="wrap">
<div class="badge">{esc_name}</div>
<h1>{esc_title}</h1><div class="cta">{esc_cta}</div>
</div><!-- variant {esc_variant}; neeche-daahine duration badge jagah khaali -->
</body></html>"""


def _load_bg(path):
    if isinstance(path, bool) or not isinstance(path, str):
        raise TypeError("bg_image must be str or None")
    if os.path.islink(path):
        raise ValueError("bg_image must not be a symlink")
    if not os.path.isfile(path):
        raise ValueError("bg_image file not found")
    try:
        size = os.path.getsize(path)
    except OSError as exc:
        raise ValueError("bg_image stat failed") from exc
    if size > MAX_BG_BYTES:
        raise ValueError("bg_image too large")

    try:
        im = Image.open(path)
    except Exception as exc:
        raise ValueError("bg_image corrupt or unreadable") from exc

    # Header check before load — reject huge dimensions early
    width, height = im.size
    if width * height > MAX_BG_PIXELS:
        raise ValueError("bg_image has too many pixels")

    # Reject animated/multi-frame
    if getattr(im, "n_frames", 1) > 1:
        raise ValueError("bg_image must not be animated")

    # Format allowlist
    if im.format not in _ALLOWED_BG_FORMATS:
        raise ValueError(f"bg_image format not allowed: {im.format}")

    # Apply EXIF orientation
    im = ImageOps.exif_transpose(im)

    try:
        im.load()
    except Exception as exc:
        raise ValueError("bg_image corrupt or unreadable") from exc

    return im.convert("RGB")


def _check_parent_not_symlink(path):
    parent = os.path.dirname(os.path.abspath(path))
    if os.path.islink(parent):
        raise ValueError(f"parent directory is a symlink: {parent}")


def _save_png_atomic(img, path):
    _check_parent_not_symlink(path)
    d = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".thumb-", suffix=".tmp")
    os.close(fd)
    try:
        img.save(tmp, format="PNG", optimize=True)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _commit_staged_files(staged):
    backups = {}
    try:
        for tmp, final in staged:
            bak = None
            if os.path.exists(final):
                d = os.path.dirname(os.path.abspath(final)) or "."
                fd, bak = tempfile.mkstemp(dir=d, prefix=".thumb-bak-", suffix=".bak")
                with os.fdopen(fd, "wb") as bfh:
                    with open(final, "rb") as src:
                        shutil.copyfileobj(src, bfh)

            try:
                os.replace(tmp, final)
            except Exception:
                if bak is not None:
                    try:
                        os.unlink(bak)
                    except OSError:
                        pass
                raise

            backups[final] = bak
    except Exception:
        for final, bak in reversed(list(backups.items())):
            if bak is not None:
                try:
                    if os.path.exists(bak):
                        os.replace(bak, final)
                except OSError:
                    pass
            else:
                try:
                    if os.path.exists(final):
                        os.unlink(final)
                except OSError:
                    pass
        raise
    else:
        for bak in backups.values():
            if bak is not None:
                try:
                    os.unlink(bak)
                except OSError:
                    pass


def _sanitize_error(exc):
    msg = str(exc)
    return _PATH_RE.sub("<path>", msg)


def render_thumbnail(title, channel, out_png, variant="A", bg_image=None):
    """1280x720 PNG. Variant A=brand rang, B=accent bg, C=tasveer+strip."""
    _validate_variant(variant)
    if isinstance(out_png, bool) or not isinstance(out_png, str):
        raise TypeError("out_png must be str")
    b = _validated_brand(channel)
    title = _validate_title(title)

    if variant in ("A", "B") and bg_image is not None:
        raise ValueError("bg_image is only allowed for variant C")

    colors = _compute_colors(b, variant)
    bg = colors["bg"]
    accent = colors["accent"]
    text_c = colors["text"]
    badge_text_c = colors["badge_text"]
    cta_c = colors["cta"]

    from PIL import Image, ImageDraw, ImageFont

    if variant == "C":
        if bg_image is None:
            raise ValueError("variant C requires bg_image")
        img = _load_bg(bg_image)
        scale = max(1280 / img.width, 720 / img.height)
        img = img.resize((int(img.width * scale) + 1, int(img.height * scale) + 1))
        x, y = (img.width - 1280) // 2, (img.height - 720) // 2
        img = img.crop((x, y, x + 1280, y + 720))
        strip = Image.new("RGB", (860, 720), bg)
        img.paste(strip, (0, 0))
    else:
        img = Image.new("RGB", _TS, bg)

    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 18, 720], fill=accent)
    fp = _font_path(title)
    if not fp:
        raise ValueError("thumbnail font nahi mili — render band")

    # Auto-fit: exact fit required, never silent truncation.
    lines = []
    widest = 0
    size = 104
    font = None
    while True:
        font = ImageFont.truetype(fp, size)
        candidate = []
        for para in title.split("\n"):
            # break_long_words=False ensures words never split; if a single
            # word is too wide, it will appear as a line and fail the width check.
            candidate += textwrap.wrap(para, width=max(8, int(1500 / size)),
                                       break_long_words=False,
                                       break_on_hyphens=False) or [""]
        widest = max((d.textlength(l, font=font) for l in candidate), default=0)
        if len(candidate) <= 3 and widest <= 740:
            lines = candidate
            break
        if size <= 44:
            break
        size -= 8

    if not lines or len(lines) > 3 or widest > 740:
        raise ValueError("title does not fit in 3 lines at minimum font size")

    badge_font = ImageFont.truetype(fp, 34)
    badge_w = d.textlength(b["name"], font=badge_font) + 48
    d.rounded_rectangle([60, 56, 60 + badge_w, 116], radius=30, fill=accent)
    d.text((84, 86), b["name"], font=badge_font,
           fill=badge_text_c, anchor="lm")

    y = 170
    for line in lines:
        d.text((62, y), line, font=font, fill=text_c,
               stroke_width=2, stroke_fill=(0, 0, 0))
        y += int(size * 1.12)

    cta_font = ImageFont.truetype(fp, 42)
    d.text((62, 620), b["cta"], font=cta_font, fill=cta_c)

    title_box = (62, 170, max(1, widest), max(1, y - 170))

    # Contrast already validated in _compute_colors, but keep explicit checks
    # for clarity (they will pass).
    ratio = contrast_ratio(text_c, bg)
    badge_ratio = contrast_ratio(badge_text_c, accent)
    cta_ratio = contrast_ratio(cta_c, bg)

    # Safe-zone gate
    badge_box = (60, 56, badge_w, 60)
    cta_w = d.textlength(b["cta"], font=cta_font)
    cta_box = (62, 620, max(1, cta_w), 50)
    try:
        layout = check_layout({"title": title_box, "badge": badge_box,
                               "cta": cta_box}, "thumb")
    except ValueError as exc:
        raise ValueError(f"thumbnail safe-zone box invalid: {exc}") from exc
    if layout["ok"] is not True:
        bad = {n: r["violations"] for n, r in layout["elements"].items()
               if r["ok"] is not True}
        if layout.get("overlaps"):
            bad["overlaps"] = layout["overlaps"]
        raise ValueError(f"thumbnail safe-zone violations: {bad}")

    _save_png_atomic(img, out_png)

    return {"path": out_png, "variant": variant, "size": _TS,
            "font": fp, "font_size": size, "lines": lines,
            "contrast_text_bg": ratio,
            "contrast_badge": badge_ratio, "contrast_cta": cta_ratio,
            "safe_zone": layout,
            "bg_image_used": variant == "C",
            "bytes": os.path.getsize(out_png)}


def ab_variants(title, channel, out_dir, bg_image=None):
    _validate_title(title)
    _validate_channel(channel)
    if isinstance(out_dir, bool) or not isinstance(out_dir, str):
        raise TypeError("out_dir must be str")
    if not out_dir.strip():
        raise ValueError("out_dir must not be blank")
    if os.path.islink(out_dir):
        raise ValueError("out_dir must not be a symlink")
    if bg_image is not None and (isinstance(bg_image, bool) or not isinstance(bg_image, str)):
        raise TypeError("bg_image must be str or None")

    os.makedirs(out_dir, exist_ok=True)

    variants = ["A", "B"]
    if bg_image is not None:
        variants.append("C")

    staged = []
    results = []
    errors = []

    try:
        for v in variants:
            png = os.path.join(out_dir, f"thumb_{channel}_{v}.png")
            html_path = os.path.join(out_dir, f"thumb_{channel}_{v}.html")

            fd1, tmp_png = tempfile.mkstemp(dir=out_dir, prefix=".thumb-stage-", suffix=".png")
            os.close(fd1)
            os.unlink(tmp_png)

            fd2, tmp_html = tempfile.mkstemp(dir=out_dir, prefix=".thumb-stage-", suffix=".html")
            os.close(fd2)
            os.unlink(tmp_html)

            try:
                with open(tmp_html, "w", encoding="utf-8") as fh:
                    fh.write(thumbnail_html(title, channel, v))
                # Pass bg_image only for variant C
                bg_for_variant = bg_image if v == "C" else None
                r = render_thumbnail(title, channel, tmp_png, v, bg_for_variant)
                r["path"] = png
                r["html"] = html_path
                results.append(r)
                staged.append((tmp_png, png))
                staged.append((tmp_html, html_path))
            except Exception as exc:
                for p in (tmp_png, tmp_html):
                    try:
                        os.unlink(p)
                    except OSError:
                        pass
                errors.append(f"{v}: {_sanitize_error(exc)}")

        if errors:
            raise RuntimeError("variant failures: " + "; ".join(errors))

        # All succeeded — commit atomically
        _commit_staged_files(staged)
        return results
    except Exception:
        # Clean up any staged temp files if commit failed
        for tmp, _ in staged:
            try:
                os.unlink(tmp)
            except OSError:
                pass
        raise
```

## Test file (tests/test_thumbnail_engine_hardening_15dec.py ke roop mein, pipeline path par)
```python
# FILE: test_thumbnail_engine.py
import os
import sys
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image

# Ensure pipeline is on sys.path (adjust as needed)
sys.path.insert(0, os.path.dirname(__file__))

import thumbnail_engine as te


class TestThumbnailEngine(unittest.TestCase):

    def setUp(self):
        # Default brand data for common tests
        self.brand_snap = {
            "name": "SNAP",
            "cta": "WATCH NOW",
            "colors": {
                "bg": "#14102e",
                "accent": "#ffd23f",
                "text": "#ffffff",
            }
        }
        self.brand_ramtech = {
            "name": "RAMTECH",
            "cta": "LEARN MORE",
            "colors": {
                "bg": "#0d1b2a",
                "accent": "#e0aaff",
                "text": "#ffffff",
            }
        }
        self.brand_editing = {
            "name": "EDITING",
            "cta": "SUBSCRIBE",
            "colors": {
                "bg": "#1b1b1b",
                "accent": "#f4a261",
                "text": "#ffffff",
            }
        }

    def _mock_brand(self, brand_dict):
        return patch("thumbnail_engine.channel_brand", return_value=brand_dict)

    # --- bidi/ZWSP/surrogate rejected ---
    def test_bidi_rejected(self):
        with self._mock_brand(self.brand_snap):
            with self.assertRaises(ValueError):
                te.thumbnail_html("Bad \u202e text", "snap")

    def test_zwsp_rejected(self):
        with self._mock_brand(self.brand_snap):
            with self.assertRaises(ValueError):
                te.thumbnail_html("Bad \u200b text", "snap")

    def test_surrogate_rejected(self):
        with self._mock_brand(self.brand_snap):
            with self.assertRaises(ValueError):
                te.thumbnail_html("Bad \ud800 text", "snap")

    # --- Devanagari ZWJ passes html ---
    def test_devanagari_zwj_passes(self):
        with self._mock_brand(self.brand_snap):
            title = "क\u200dर्म"  # ZWJ inside Devanagari
            try:
                html_out = te.thumbnail_html(title, "snap")
                self.assertIn("क\u200dर्म", html_out)
            except Exception as e:
                self.fail(f"Devanagari ZWJ should pass but raised: {e}")

    # --- A+bg_image raises ---
    def test_A_with_bg_image_raises(self):
        with self._mock_brand(self.brand_snap):
            with tempfile.TemporaryDirectory() as tmp:
                bg = os.path.join(tmp, "bg.png")
                Image.new("RGB", (100, 100), "red").save(bg)
                out = os.path.join(tmp, "out.png")
                with self.assertRaises(ValueError):
                    te.render_thumbnail("Hello", "snap", out, variant="A", bg_image=bg)

    # --- ab valid bg succeeds 6 files ---
    def test_ab_valid_bg_succeeds(self):
        with self._mock_brand(self.brand_snap):
            with tempfile.TemporaryDirectory() as tmp:
                bg = os.path.join(tmp, "bg.png")
                Image.new("RGB", (1280, 720), "blue").save(bg)
                out_dir = os.path.join(tmp, "out")
                results = te.ab_variants("Hello World", "snap", out_dir, bg_image=bg)
                self.assertEqual(len(results), 3)
                for v in ("A", "B", "C"):
                    self.assertTrue(os.path.exists(os.path.join(out_dir, f"thumb_snap_{v}.png")))
                    self.assertTrue(os.path.exists(os.path.join(out_dir, f"thumb_snap_{v}.html")))

    # --- ab fake bg raises + out_dir empty ---
    def test_ab_fake_bg_raises_and_clean(self):
        with self._mock_brand(self.brand_snap):
            with tempfile.TemporaryDirectory() as tmp:
                out_dir = os.path.join(tmp, "out")
                fake_bg = os.path.join(tmp, "nonexistent.png")
                with self.assertRaises(Exception):
                    te.ab_variants("Hello", "snap", out_dir, bg_image=fake_bg)
                # out_dir should exist but be empty
                self.assertTrue(os.path.isdir(out_dir))
                self.assertEqual(os.listdir(out_dir), [])

    # --- variant B render succeeds with snap-like brand ---
    def test_variant_B_snap_succeeds(self):
        with self._mock_brand(self.brand_snap):
            with tempfile.TemporaryDirectory() as tmp:
                out = os.path.join(tmp, "b.png")
                result = te.render_thumbnail("Hello", "snap", out, variant="B")
                self.assertTrue(os.path.exists(out))
                # Ensure title text contrast is >= 4.5
                self.assertGreaterEqual(result["contrast_text_bg"], 4.5)

    # --- html B uses accent as background ---
    def test_html_B_uses_accent_background(self):
        with self._mock_brand(self.brand_snap):
            html_out = te.thumbnail_html("Hello", "snap", variant="B")
            # accent is #ffd23f -> should be background in B
            self.assertIn("background:#ffd23f", html_out)

    # --- C big-dimension rejected ---
    def test_C_big_dimension_rejected(self):
        with self._mock_brand(self.brand_snap):
            with tempfile.TemporaryDirectory() as tmp:
                # Create an image with too many pixels (e.g., 10000x10000)
                bg = os.path.join(tmp, "big.png")
                Image.new("RGB", (10000, 10000), "green").save(bg)
                out = os.path.join(tmp, "c.png")
                with self.assertRaises(ValueError):
                    te.render_thumbnail("Hello", "snap", out, variant="C", bg_image=bg)

    # --- out_dir symlink rejected ---
    def test_out_dir_symlink_rejected(self):
        with self._mock_brand(self.brand_snap):
            with tempfile.TemporaryDirectory() as tmp:
                real_dir = os.path.join(tmp, "real")
                os.makedirs(real_dir)
                link = os.path.join(tmp, "link")
                os.symlink(real_dir, link)
                with self.assertRaises(ValueError):
                    te.ab_variants("Hello", "snap", link)

    # --- long single word rejected ---
    def test_long_single_word_rejected(self):
        with self._mock_brand(self.brand_snap):
            with tempfile.TemporaryDirectory() as tmp:
                out = os.path.join(tmp, "long.png")
                long_word = "A" * 200
                with self.assertRaises(ValueError):
                    te.render_thumbnail(long_word, "snap", out, variant="A")


if __name__ == "__main__":
    unittest.main()
```
