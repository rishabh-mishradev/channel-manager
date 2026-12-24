# FILE: pipeline/thumbnail_engine.py
"""#23 Thumbnail engine — hardened HTML + Pillow PNG generation."""
import html
import os
import re
import shutil
import tempfile
import textwrap
import unicodedata

from brand_bible import channel_brand
from safe_zones import check_box, check_layout, ZONES_THUMB

FONT_CANDIDATES = {
    "latin": ["/usr/share/fonts/truetype/noto/NotoSans-ExtraBold.ttf",
              "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              r"C:\Windows\Fonts\arialbd.ttf"],
    # DejaVu has no Devanagari glyphs; never fall back to tofu boxes.
    "devanagari": [
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-ExtraBold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
        "/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf",
        r"C:\Windows\Fonts\Nirmala.ttc",
        r"C:\Windows\Fonts\mangal.ttf",
    ],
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
    badge_hex = "#{:02x}{:02x}{:02x}".format(*colors["badge_text"])
    cta_hex = "#{:02x}{:02x}{:02x}".format(*colors["cta"])
    return f"""<!DOCTYPE html><html lang="hi"><head><meta charset="utf-8">
<title>{esc_title}</title><style>
body{{margin:0;width:1280px;height:720px;background:{bg_hex};color:{text_hex};
font-family:'Noto Sans','Noto Sans Devanagari',sans-serif;overflow:hidden}}
.wrap{{padding:70px 60px;width:760px}}
.badge{{display:inline-block;background:{accent_hex};color:{badge_hex};padding:10px 22px;
border-radius:999px;font-weight:800;font-size:30px}}
h1{{font-size:96px;line-height:1.08;margin:36px 0;font-weight:900}}
.cta{{font-size:40px;color:{cta_hex};font-weight:800}}
</style></head><body><div class="wrap">
<div class="badge">{esc_name}</div>
<h1>{esc_title}</h1><div class="cta">{esc_cta}</div>
</div><!-- variant {esc_variant}; neeche-daahine duration badge jagah khaali -->
</body></html>"""


def _stroke_for(text_c):
    """Title stroke text ke opposite rang ka — Mercury draft ka
    contrast(text,bg)<3 wala hisaab ulta tha (gate pehle hi
    >=4.5 pakka karta hai, aur safed text par safed stroke
    akshar ghula deta). Halke text par kaala, gehre par safed."""
    black, white = (0, 0, 0), (255, 255, 255)
    return (black if contrast_ratio(text_c, black)
            >= contrast_ratio(text_c, white) else white)


def _cover_crop_box(img_w, img_h):
    """1280x720 cover-crop box, upar ki taraf bias — chehre
    aam taur par frame ke upari hisse mein hote hain, centre
    crop portrait photo mein sir kaat deta tha. Ye face
    detection NAHI hai (cv2 uplabdh nahi), sirf bias hai."""
    x = max(0, (img_w - 1280) // 2)
    y = max(0, (img_h - 720) // 3)
    return (x, y, x + 1280, y + 720)


# Flat/blank background gate: downscale sample mein itne se kam
# unique rang = asal photo nahi (solid/flat illustration).
# Ye cartoon detector NAHI hai — JPEG cartoon mein artifacts
# se hazaaron rang aa jate hain, woh isse nahi pakda jayega;
# asal rok prompt-side real-photo rules + owner review hai.
_FLAT_MAX_UNIQUE_COLORS = 64


def _reject_flat_bg(img):
    sample = img.resize((256, 144))
    colors = sample.getcolors(maxcolors=256 * 144)
    if colors is not None and len(colors) < _FLAT_MAX_UNIQUE_COLORS:
        raise ValueError(
            "bg_image flat/blank lagti hai — asal photo chahiye, "
            "flat illustration/cartoon nahi")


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

    from PIL import Image, ImageOps
    try:
        im = Image.open(path)
    except Exception as exc:
        raise ValueError("bg_image corrupt or unreadable") from exc

    try:
        # Header check before load — reject huge dimensions early
        width, height = im.size
        if width * height > MAX_BG_PIXELS:
            raise ValueError("bg_image has too many pixels")
        if getattr(im, "n_frames", 1) > 1:
            raise ValueError("bg_image must not be animated")
        if im.format not in _ALLOWED_BG_FORMATS:
            raise ValueError(f"bg_image format not allowed: {im.format}")
        # Apply EXIF orientation
        im2 = ImageOps.exif_transpose(im)
        try:
            im2.load()
            rgb = im2.convert("RGB")
            _reject_flat_bg(rgb)
            return rgb
        finally:
            if im2 is not im:
                im2.close()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("bg_image corrupt or unreadable") from exc
    finally:
        try:
            im.close()
        except Exception:
            pass  # C49:CLEANUP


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
            pass  # C49:CLEANUP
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
                        pass  # C49:CLEANUP
                raise

            backups[final] = bak
    except Exception:
        for final, bak in reversed(list(backups.items())):
            if bak is not None:
                try:
                    if os.path.exists(bak):
                        os.replace(bak, final)
                except OSError:
                    pass  # C49:STAT-GUARD
            else:
                try:
                    if os.path.exists(final):
                        os.unlink(final)
                except OSError:
                    pass  # C49:CLEANUP
        raise
    else:
        for bak in backups.values():
            if bak is not None:
                try:
                    os.unlink(bak)
                except OSError:
                    pass  # C49:CLEANUP


def _sanitize_error(exc):
    msg = str(exc)
    return _PATH_RE.sub("<path>", msg)


def validate_thumbnail_lines(lines, font_size):
    """Validator: 1-4 line, min font 44 (ChatGPT Generation Fix)."""
    return (isinstance(lines, list) and 1 <= len(lines) <= 4
            and all(isinstance(x, str) and x.strip() for x in lines)
            and isinstance(font_size, (int, float))
            and not isinstance(font_size, bool) and font_size >= 44)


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
        img = img.crop(_cover_crop_box(img.width, img.height))
        strip = Image.new("RGB", (860, 720), bg)
        img.paste(strip, (0, 0))
    else:
        img = Image.new("RGB", _TS, bg)

    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 18, 720], fill=accent)
    fp = _font_path(title)
    if not fp:
        raise ValueError("thumbnail font nahi mili — render band")

    # Auto-fit (nightly #18 jad): size 104 se 8-8 ghatne par 48 ke
    # baad 40 aa jata tha, gate min 44 hai — snap "font_size chhota"
    # se rukta tha. Sizes pakki suchi, min 44, kabhi neeche nahi.
    # Lambe title 44 par bhi 3 line mein na aayein toh shabd gira
    # kar chhota karo ("…" ke saath, title_truncated record mein —
    # chup-chaap truncation nahi), thumbnail generation na ruke.
    # ChatGPT Generation Fix: akshar-ginti andaaza band — asal
    # textlength se greedy wrap, max 4 line, min font 44.
    def _wrap_actual(text, fnt, max_w=740):
        cand = []
        for para in text.split("\n"):
            words = para.split()
            if not words:
                cand.append("")
                continue
            cur = words[0]
            if d.textlength(cur, font=fnt) > max_w:
                return None
            for w in words[1:]:
                trial = cur + " " + w
                if d.textlength(trial, font=fnt) <= max_w:
                    cur = trial
                else:
                    if d.textlength(w, font=fnt) > max_w:
                        return None
                    cand.append(cur)
                    cur = w
            cand.append(cur)
        return cand

    def _fit(text):
        for sz in (104, 96, 88, 80, 72, 64, 56, 48, 44):
            fnt = ImageFont.truetype(fp, sz)
            cand = _wrap_actual(text, fnt)
            if cand is None:
                continue
            wide = max((d.textlength(l, font=fnt) for l in cand),
                       default=0)
            if 1 <= len(cand) <= 4 and wide <= 740:
                return cand, wide, sz, fnt
        return [], 0, 44, ImageFont.truetype(fp, 44)

    title_used = title
    title_truncated = False
    lines, widest, size, font = _fit(title_used)
    while not lines:
        words = title_used.replace("\n", " ").split()
        if len(words) <= 3:
            break
        title_used = " ".join(words[:-1]).rstrip(" ,:;-") + "…"
        title_truncated = True
        lines, widest, size, font = _fit(title_used)

    if not validate_thumbnail_lines(lines, size) or widest > 740:
        raise ValueError("title does not fit in 4 lines at minimum font size")

    badge_font = ImageFont.truetype(fp, 34)
    badge_w = d.textlength(b["name"], font=badge_font) + 48
    d.rounded_rectangle([60, 56, 60 + badge_w, 116], radius=30, fill=accent)
    d.text((84, 86), b["name"], font=badge_font,
           fill=badge_text_c, anchor="lm")

    y = 170
    title_ink = None
    for line in lines:
        d.text((62, y), line, font=font, fill=text_c,
               stroke_width=2, stroke_fill=_stroke_for(text_c))
        ink = d.textbbox((62, y), line, font=font, stroke_width=2)
        title_ink = ink if title_ink is None else (
            min(title_ink[0], ink[0]), min(title_ink[1], ink[1]),
            max(title_ink[2], ink[2]), max(title_ink[3], ink[3]))
        y += int(size * 1.12)

    cta_font = ImageFont.truetype(fp, 42)
    d.text((62, 620), b["cta"], font=cta_font, fill=cta_c)
    cta_ink = d.textbbox((62, 620), b["cta"], font=cta_font)

    # Safe-zone boxes (x, y, w, h) hain — safe_zones._validate_box
    # ka yahi format hai. Mercury draft ne inhe (x1,y1,x2,y2)
    # samajh kar 'inverted/critical' kaha tha, woh galat tha:
    # badge box asal badge se exact milta tha. Title/CTA box ab
    # andaze (widest/50px) ki jagah asal ink bbox se bante hain
    # (CTA ink 675 tak jata tha, purana box 670 par rukta tha).
    title_box = (title_ink[0], title_ink[1],
                 max(1, title_ink[2] - title_ink[0]),
                 max(1, title_ink[3] - title_ink[1]))

    # Contrast already validated in _compute_colors, but keep explicit checks
    # for clarity (they will pass).
    ratio = contrast_ratio(text_c, bg)
    badge_ratio = contrast_ratio(badge_text_c, accent)
    cta_ratio = contrast_ratio(cta_c, bg)

    # Safe-zone gate — boxes (x, y, w, h)
    badge_box = (60, 56, badge_w, 60)
    cta_box = (cta_ink[0], cta_ink[1],
               max(1, cta_ink[2] - cta_ink[0]),
               max(1, cta_ink[3] - cta_ink[1]))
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
            "title_used": title_used,
            "title_truncated": title_truncated,
            "contrast_text_bg": ratio,
            "contrast_badge": badge_ratio, "contrast_cta": cta_ratio,
            "safe_zone": layout,
            "boxes": {"title": title_box, "badge": badge_box,
                      "cta": cta_box},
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
                        pass  # C49:CLEANUP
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
                pass  # C49:CLEANUP
        raise
