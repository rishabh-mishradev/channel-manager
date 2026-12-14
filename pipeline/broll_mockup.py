"""#18 B-roll + mockup engine (clip_engine ka bacha hua hissa).

clip_engine mein search/ken-burns/before-after pehle se hai; yahan:
- B-roll query plan per channel + dedup (wahi clip dobara nahi)
- Pixabay/Pexels jawab se sahi download variant chuno (1080x1920 ke
  paas, zyada bhaari nahi) + credit line
- Mockup engine: asal screenshot -> phone-frame / browser-frame PNG
  (RamTech demo ke liye; painting nahi, asal UI hi dikhega)
- Key na ho toh saaf fallback plan (gradient card + asal screenshot),
  scraping kabhi nahi
"""
import hashlib, json, os
from channel_formats import check_format

QUERY_SEEDS = {
    "ramtech": ["small cafe counter india", "shop owner billing counter",
                "restaurant kitchen order", "customer qr payment cafe",
                "hotel reception desk", "pharmacy counter"],
    "editing": ["wedding celebration lights", "portrait golden hour",
                "bride hands mehndi", "festival evening lights"],
    "snap": ["rain window evening", "hostel room night", "old street chai stall",
             "train window journey india"],
}

def broll_plan(channel, topic, history=None, count=3):
    """Query plan + dedup hash. history: pichhle use hue clip id/url."""
    check_format(channel, "broll_real" if channel == "ramtech" else
                 "before_after" if channel == "editing" else "ken_burns")
    seeds = QUERY_SEEDS[channel]
    start = int(hashlib.sha256((channel + topic).encode()).hexdigest()[:4], 16)
    queries = [f"{topic} {seeds[(start + i) % len(seeds)]}" for i in range(count)]
    return {"channel": channel, "topic": topic, "queries": queries,
            "exclude_ids": list(history or []),
            "note": "Pixabay key env mein ho tabhi asal clip; warna fallback card",
            "credit_rule": "source + creator caption/description mein rakho"}

def pick_pixabay_variant(hit, max_bytes=40 * 1024 * 1024):
    """Pixabay hit ke videos{} se 1080 chaudaai ke paas wala variant."""
    vids = hit.get("videos") or {}
    cands = []
    for name, v in vids.items():
        if v.get("url"):
            cands.append({"variant": name, "url": v["url"],
                          "width": v.get("width", 0), "height": v.get("height", 0),
                          "size": v.get("size", 0)})
    cands = [c for c in cands if not c["size"] or c["size"] <= max_bytes] or cands
    if not cands:
        return None
    cands.sort(key=lambda c: abs(c["width"] - 1080))
    best = cands[0]
    return {**best, "source": "pixabay", "page": hit.get("pageURL", ""),
            "credit": f"B-roll: {hit.get('user','Pixabay')} / Pixabay"}

def pick_pexels_variant(video, max_bytes=40 * 1024 * 1024):
    files = [f for f in video.get("video_files", []) if f.get("link")]
    if not files:
        return None
    files.sort(key=lambda f: (abs((f.get("width") or 0) - 1080),
                              0 if (f.get("height") or 0) >= (f.get("width") or 0) else 1))
    f = files[0]
    return {"url": f["link"], "width": f.get("width"), "height": f.get("height"),
            "source": "pexels", "page": video.get("url", ""),
            "credit": f"B-roll: {(video.get('user') or {}).get('name','Pexels')} / Pexels"}

def dedup_clips(clips, history=None):
    seen = set(history or [])
    out = []
    for c in clips:
        key = c.get("url") or c.get("page")
        if key and key not in seen:
            seen.add(key)
            out.append(c)
    return out

def _fit(img, w, h):
    from PIL import Image
    img = img.convert("RGB")
    scale = max(w / img.width, h / img.height)
    img = img.resize((int(img.width * scale) + 1, int(img.height * scale) + 1))
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))

def phone_mockup(screenshot, out_png, caption="", bg="#0b1020", accent="#35d0ba"):
    """Asal screenshot phone frame mein (1080x1920). RamTech demo card."""
    check_format("ramtech", "mini_mockup")
    from PIL import Image, ImageDraw
    def hexcol(s): return tuple(int(s[i:i+2], 16) for i in (1, 3, 5))
    canvas = Image.new("RGB", (1080, 1920), hexcol(bg))
    d = ImageDraw.Draw(canvas)
    # phone body
    d.rounded_rectangle([190, 220, 890, 1620], radius=70, fill=(20, 24, 36),
                        outline=hexcol(accent), width=6)
    shot = _fit(Image.open(screenshot), 640, 1340)
    canvas.paste(shot, (220, 250))
    d.rounded_rectangle([440, 235, 640, 265], radius=15, fill=(20, 24, 36))
    if caption:
        d.text((540, 1740), caption[:60], fill=(255, 255, 255), anchor="mm")
    canvas.save(out_png)
    return out_png

def browser_mockup(screenshot, out_png, url_label="", bg="#0b1020", accent="#35d0ba"):
    """Asal website screenshot browser frame mein (1280x720 long/thumbnail)."""
    check_format("ramtech", "mini_mockup")
    from PIL import Image, ImageDraw
    def hexcol(s): return tuple(int(s[i:i+2], 16) for i in (1, 3, 5))
    canvas = Image.new("RGB", (1280, 720), hexcol(bg))
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle([60, 60, 1220, 660], radius=24, fill=(245, 245, 245))
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([90 + i * 36, 82, 112 + i * 36, 104], fill=c)
    d.rounded_rectangle([230, 78, 900, 108], radius=15, fill=(225, 228, 235))
    if url_label:
        d.text((250, 93), url_label[:50], fill=(60, 60, 70), anchor="lm")
    shot = _fit(Image.open(screenshot), 1120, 500)
    canvas.paste(shot, (80, 130))
    d.rectangle([60, 660, 1220, 666], fill=hexcol(accent))
    canvas.save(out_png)
    return out_png

def _font(size):
    from PIL import ImageFont
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def fallback_card(out_png, title, channel="ramtech"):
    """Key/clip na ho toh: saaf brand card (nakli B-roll nahi, imaandaari
    se card hi dikhega). Title wrap hokar bada likhta hai."""
    import textwrap
    from PIL import Image, ImageDraw
    from brand_bible import channel_brand
    brand = channel_brand(channel)
    def hexcol(s): return tuple(int(s[i:i+2], 16) for i in (1, 3, 5))
    bg, accent = hexcol(brand["colors"]["bg"]), hexcol(brand["colors"]["accent"])
    img = Image.new("RGB", (1080, 1920), bg)
    d = ImageDraw.Draw(img)
    for y in range(1920):                      # halka gradient, khaali nahi
        t = y / 1920
        d.line([(0, y), (1080, y)],
               fill=tuple(int(bg[i] + (accent[i] - bg[i]) * t * 0.35)
                          for i in range(3)))
    d.rectangle([0, 1640, 1080, 1920], fill=accent)
    lines = textwrap.wrap((title or channel).strip(), width=22)[:5]
    font = _font(76)
    y = 960 - (len(lines) - 1) * 52
    for line in lines:
        d.text((540, y), line, font=font, fill=(255, 255, 255), anchor="mm")
        y += 104
    d.text((540, 1780), brand.get("name", channel), font=_font(44),
           fill=(255, 255, 255), anchor="mm")
    parent = os.path.dirname(os.path.abspath(out_png))
    os.makedirs(parent, exist_ok=True)
    img.save(out_png)
    return out_png


def resolve_broll(channel, topic, out_dir, history=None, screenshot=None,
                  search_fn=None):
    """B-roll pakka milega — raasta jo bhi ho, reel rukegi nahi:
    1. Pixabay/Pexels asal clip (plan ki har query, dedup ke saath)
    2. RamTech + asal screenshot ho toh phone mockup (asal UI)
    3. Warna brand fallback card
    Wapas: {kind: clip|mockup|fallback_card, source, path|url, credit,
    wajah} — wajah mein saaf likha ki clip kyun nahi mila (key/429/khaali),
    taaki report mein nakli "B-roll lag gaya" na bane."""
    plan = broll_plan(channel, topic, history=history)
    if search_fn is None:
        from clip_engine import broll_search as search_fn
    wajah = []
    for query in plan["queries"]:
        try:
            results = search_fn(query)
        except Exception as e:                 # search_fn bhi gir sakta hai
            wajah.append(f"{query!r}: search fail ({type(e).__name__})")
            continue
        clips = dedup_clips([r for r in results if r.get("url")],
                            history=history)
        if clips:
            return {"kind": "clip", "source": clips[0].get("source"),
                    "url": clips[0]["url"], "credit": clips[0].get("credit", ""),
                    "query": query, "clip": clips[0], "wajah": wajah}
        wajah += [r["error"] for r in results if r.get("error")]
    os.makedirs(out_dir, exist_ok=True)
    slug = hashlib.sha256((channel + topic).encode()).hexdigest()[:8]
    if channel == "ramtech" and screenshot and os.path.isfile(screenshot):
        path = phone_mockup(screenshot,
                            os.path.join(out_dir, f"broll-mockup-{slug}.png"),
                            caption=topic[:60])
        return {"kind": "mockup", "source": "asal-screenshot", "path": path,
                "credit": "", "wajah": wajah,
                "note": "clip nahi mila — asal screenshot mockup laga"}
    path = fallback_card(os.path.join(out_dir, f"broll-fallback-{slug}.png"),
                         topic, channel=channel)
    return {"kind": "fallback_card", "source": "brand-card", "path": path,
            "credit": "", "wajah": wajah,
            "note": "clip nahi mila — brand card laga, nakli B-roll nahi"}
