# FILE: pipeline/thumbnail_engine.py
"""#23 Thumbnail engine — hardened HTML + Pillow PNG generation."""
import html
import os
import re
import shutil
import tempfile
import textwrap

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

_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_CHANNEL_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _hex(s):
    if isinstance(s, bool) or not isinstance(s, str) or not _HEX_RE.match(s):
        raise ValueError(f"invalid hex color: {s!r}")
    return tuple(int(s[i:i + 2], 16) for i in (1, 3, 5))


def _validate_variant(variant):
    if variant not in ("A", "B", "C"):
        raise ValueError(f"unknown variant: {variant!r}")


def _clean_text(s):
    out = []
    for ch in s:
        o = ord(ch)
        if ch == "\n":
            out.append(ch)
        elif o == 9:
            out.append(" ")
        elif o < 32 or o == 127:
            out.append(" ")
        else:
            out.append(ch)
    return "".join(out)


def _validate_title(title):
    if isinstance(title, bool) or not isinstance(title, str):
        raise TypeError("title must be str")
    title = _clean_text(title)
    if not title.strip():
        raise ValueError("title must not be blank")
    if len(title) > MAX_TITLE_LEN:
        raise ValueError(f"title too long ({len(title)} > {MAX_TITLE_LEN})")
    return title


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
    name = b.get("name")
    cta = b.get("cta")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("brand name invalid")
    if len(name) > MAX_NAME_LEN:
        raise ValueError("brand name too long")
    if not isinstance(cta, str) or not cta.strip():
        raise ValueError("brand cta invalid")
    if len(cta) > MAX_CTA_LEN:
        raise ValueError("brand cta too long")
    return b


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


def thumbnail_html(title, channel, variant="A"):
    _validate_variant(variant)
    b = _validated_brand(channel)
    title = _validate_title(title)
    c = b["colors"]
    esc_title = html.escape(title, quote=True)
    esc_name = html.escape(b["name"], quote=True)
    esc_cta = html.escape(b["cta"], quote=True)
    esc_variant = html.escape(variant, quote=True)
    return f"""<!DOCTYPE html><html lang="hi"><head><meta charset="utf-8">
<title>{esc_title}</title><style>
body{{margin:0;width:1280px;height:720px;background:{c['bg']};color:{c['text']};
font-family:'Noto Sans','Noto Sans Devanagari',sans-serif;overflow:hidden}}
.wrap{{padding:70px 60px;width:760px}}
.badge{{display:inline-block;background:{c['accent']};color:#111;padding:10px 22px;
border-radius:999px;font-weight:800;font-size:30px}}
h1{{font-size:96px;line-height:1.08;margin:36px 0;font-weight:900}}
.cta{{font-size:40px;color:{c['accent']};font-weight:800}}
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
    from PIL import Image
    try:
        im = Image.open(path)
        im.load()
    except Exception as exc:
        raise ValueError("bg_image corrupt or unreadable") from exc
    width, height = im.size
    if width * height > MAX_BG_PIXELS:
        raise ValueError("bg_image has too many pixels")
    return im.convert("RGB")


def _save_png_atomic(img, path):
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


def render_thumbnail(title, channel, out_png, variant="A", bg_image=None):
    """1280x720 PNG. Variant A=brand rang, B=accent bg, C=tasveer+strip."""
    _validate_variant(variant)
    if isinstance(out_png, bool) or not isinstance(out_png, str):
        raise TypeError("out_png must be str")
    b = _validated_brand(channel)
    title = _validate_title(title)

    bg = _hex(b["colors"]["bg"])
    accent = _hex(b["colors"]["accent"])
    text_c = (255, 255, 255)

    if variant == "B":
        bg, accent = accent, bg
        text_c = (17, 17, 17)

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
        # WP8: tiny default font par jhootha thumbnail band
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
            candidate += textwrap.wrap(para, width=max(8, int(1500 / size))) or [""]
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
           fill=(17, 17, 17) if variant != "B" else (255, 255, 255), anchor="lm")

    y = 170
    for line in lines:
        d.text((62, y), line, font=font, fill=text_c,
               stroke_width=2, stroke_fill=(0, 0, 0))
        y += int(size * 1.12)

    cta_font = ImageFont.truetype(fp, 42)
    d.text((62, 620), b["cta"], font=cta_font,
           fill=accent if variant != "B" else (17, 17, 17))

    title_box = (62, 170, max(1, widest), max(1, y - 170))

    ratio = contrast_ratio(text_c, bg)
    if ratio < MIN_CONTRAST:
        raise ValueError(f"text/background contrast too low: {ratio}")
    # WP8: badge/cta asal rangon par bhi contrast >=4.5
    badge_text_c = (17, 17, 17) if variant != "B" else (255, 255, 255)
    badge_ratio = contrast_ratio(badge_text_c, accent)
    if badge_ratio < MIN_CONTRAST:
        raise ValueError(f"badge contrast too low: {badge_ratio}")
    cta_c = accent if variant != "B" else (17, 17, 17)
    cta_ratio = contrast_ratio(cta_c, bg)
    if cta_ratio < MIN_CONTRAST:
        raise ValueError(f"cta contrast too low: {cta_ratio}")

    # Safe-zone gate (15 Dec draft): title+badge+CTA teeno asal box
    # se jaanche jate hain. Purana `if not check_box(...)` dict
    # truthy hone se kabhi fire hi nahi hota tha. Overflow par saaf
    # ValueError — font shrink/chup-chaap kati thumbnail nahi.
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
            "bytes": os.path.getsize(out_png)}


def ab_variants(title, channel, out_dir, bg_image=None):
    _validate_title(title)
    _validate_channel(channel)
    if isinstance(out_dir, bool) or not isinstance(out_dir, str):
        raise TypeError("out_dir must be str")
    if not out_dir.strip():
        raise ValueError("out_dir must not be blank")
    if bg_image is not None and (isinstance(bg_image, bool) or not isinstance(bg_image, str)):
        raise TypeError("bg_image must be str or None")

    os.makedirs(out_dir, exist_ok=True)
    results = []
    errors = []

    for v in ("A", "B", "C"):
        if v == "C" and not bg_image:
            continue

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
            r = render_thumbnail(title, channel, tmp_png, v, bg_image)
            _commit_staged_files([(tmp_png, png), (tmp_html, html_path)])
            r["path"] = png
            r["html"] = html_path
            results.append(r)
        except Exception as exc:
            for p in (tmp_png, tmp_html):
                try:
                    os.unlink(p)
                except OSError:
                    pass
            errors.append(f"{v}: {exc}")

    if errors:
        raise RuntimeError("variant failures: " + "; ".join(errors))
    return results
