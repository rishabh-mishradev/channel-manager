"""#23 Thumbnail engine — HTML template + Pillow PNG, crisp Hinglish.

HTML template file banti hai (design ka sach, browser mein khulegi),
PNG Pillow se render hota hai taaki GitHub Actions/VM par Chromium
ke bina bhi crisp nikle. Font: Noto Sans Bold (Hinglish) /
Noto Sans Devanagari ExtraBold (Hindi) — jo script, wahi font.
A/B variants: 3 layout/rang, safe-zone (duration badge) khaali,
text auto-fit, contrast jaanch. Badi file nahi: PNG 1280x720.
"""
import html, os, textwrap
from brand_bible import channel_brand
from safe_zones import check_box, ZONES_THUMB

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

def _font_path(text):
    script = "devanagari" if any("\u0900" <= c <= "\u097f" for c in text) else "latin"
    for p in FONT_CANDIDATES[script]:
        if os.path.exists(p):
            return p
    return None

def _hex(s):
    return tuple(int(s[i:i+2], 16) for i in (1, 3, 5))

def contrast_ratio(fg, bg):
    def lum(c):
        def f(v):
            v /= 255
            return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
        r, g, b = (f(x) for x in c)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    l1, l2 = sorted([lum(fg), lum(bg)], reverse=True)
    return round((l1 + 0.05) / (l2 + 0.05), 2)

def thumbnail_html(title, channel, variant="A"):
    b = channel_brand(channel)
    c = b["colors"]
    return f"""<!DOCTYPE html><html lang="hi"><head><meta charset="utf-8">
<title>{html.escape(title)}</title><style>
body{{margin:0;width:1280px;height:720px;background:{c['bg']};color:{c['text']};
font-family:'Noto Sans','Noto Sans Devanagari',sans-serif;overflow:hidden}}
.wrap{{padding:70px 60px;width:760px}}
.badge{{display:inline-block;background:{c['accent']};color:#111;padding:10px 22px;
border-radius:999px;font-weight:800;font-size:30px}}
h1{{font-size:96px;line-height:1.08;margin:36px 0;font-weight:900}}
.cta{{font-size:40px;color:{c['accent']};font-weight:800}}
</style></head><body><div class="wrap">
<div class="badge">{html.escape(b['name'])}</div>
<h1>{html.escape(title)}</h1><div class="cta">{html.escape(b['cta'])}</div>
</div><!-- variant {variant}; neeche-daahine duration badge jagah khaali -->
</body></html>"""

def render_thumbnail(title, channel, out_png, variant="A", bg_image=None):
    """1280x720 PNG. Variant A=brand rang, B=accent bg, C=tasveer+strip."""
    from PIL import Image, ImageDraw, ImageFont
    b = channel_brand(channel)
    bg, accent, text_c = _hex(b["colors"]["bg"]), _hex(b["colors"]["accent"]), (255, 255, 255)
    if variant == "B":
        bg, accent = accent, bg
        text_c = (17, 17, 17)  # accent bg par safed text contrast fail hota hai
    if bg_image and variant == "C":
        img = Image.open(bg_image).convert("RGB")
        scale = max(1280 / img.width, 720 / img.height)
        img = img.resize((int(img.width * scale) + 1, int(img.height * scale) + 1))
        x, y = (img.width - 1280) // 2, (img.height - 720) // 2
        img = img.crop((x, y, x + 1280, y + 720))
        strip = Image.new("RGB", (860, 720), bg)
        img.paste(strip, (0, 0))
    else:
        img = Image.new("RGB", (1280, 720), bg)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 18, 720], fill=accent)
    fp = _font_path(title)
    # auto-fit: font ghatao jab tak 3 line mein 740px chaudaai mein aaye
    size = 104
    while size > 44:
        font = ImageFont.truetype(fp, size) if fp else ImageFont.load_default()
        lines = []
        for para in title.split("\n"):
            lines += textwrap.wrap(para, width=max(8, int(1500 / size))) or [""]
        widest = max((d.textlength(l, font=font) for l in lines), default=0)
        if widest <= 740 and len(lines) <= 3:
            break
        size -= 8
    badge_font = ImageFont.truetype(fp, 34) if fp else ImageFont.load_default()
    d.rounded_rectangle([60, 56, 60 + d.textlength(b["name"], font=badge_font) + 48, 116],
                        radius=30, fill=accent)
    d.text((84, 86), b["name"], font=badge_font,
           fill=(17, 17, 17) if variant != "B" else (255, 255, 255), anchor="lm")
    y = 170
    for line in lines[:3]:
        d.text((62, y), line, font=font, fill=text_c,
               stroke_width=2, stroke_fill=(0, 0, 0))
        y += int(size * 1.12)
    cta_font = ImageFont.truetype(fp, 42) if fp else ImageFont.load_default()
    d.text((62, 620), b["cta"], font=cta_font, fill=accent if variant != "B" else (17, 17, 17))
    img.save(out_png, optimize=True)
    # Title box duration badge se takraye nahi — jaanch pakki
    title_box = (60, 170, 740, min(430, y - 170))
    return {"path": out_png, "variant": variant, "size": (1280, 720),
            "font": fp, "font_size": size, "lines": lines[:3],
            "contrast_text_bg": contrast_ratio(text_c, bg),
            "safe_zone": check_box(title_box, "thumb"),
            "bytes": os.path.getsize(out_png)}

def ab_variants(title, channel, out_dir, bg_image=None):
    os.makedirs(out_dir, exist_ok=True)
    results = []
    for v in ("A", "B", "C"):
        if v == "C" and not bg_image:
            continue
        png = os.path.join(out_dir, f"thumb_{channel}_{v}.png")
        html_path = os.path.join(out_dir, f"thumb_{channel}_{v}.html")
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(thumbnail_html(title, channel, v))
        r = render_thumbnail(title, channel, png, v, bg_image)
        r["html"] = html_path
        results.append(r)
    return results
