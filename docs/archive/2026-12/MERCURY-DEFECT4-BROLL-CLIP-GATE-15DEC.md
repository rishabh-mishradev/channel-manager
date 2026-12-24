# Mercury Defect-4 gate draft — broll_mockup.py + clip_engine.py (15 Dec 2026, 08:05 IST jaanch)

Dono poori file replacement draft. Asal pipeline mein apply abhi NAHI hua.
Probe: Muse ke 93 case asal copy par PASS (broll_plan channel/topic CRLF-huge/count bool-str/history-str, QUERY_SEEDS/RAMTECH_ANGLES/TEMPLATES tamper, pixabay/pexels https-only/private-IP/userinfo/oversize/bool-NaN dims/credit secret-scrub, dedup, phone/browser mockup asal PNG 1080x1920/1280x720 + bad-hex/caption-CRLF/symlink-shot/symlink-out/non-image, fallback card, resolve_broll clip/mockup/fallback + wajah secret-scrub + bad search results, broll_search no-key/429-no-leak/CRLF-key/bad-hits fake opener, editing_intake regular-file-only, ASS caption injection/NaN-bool-str time, probe safe, asal ffmpeg ken-burns/hook/before-after/concat + loudnorm no-audio error, render_template unknown/missing-kw partial-cleanup).
Mercury chook: pehla round length par kata (clip_engine probe par ruka, continuation round se poora); _single_field CRLF collapse/truncate karta tha aur bare key= secret scrub nahi hota tha; pick_pexels asal API mein na hone wala size maang raha tha (None aata). Corrected micro-round galat signature laaya — reject, Muse ki safai (strict _single_field, key= scrub, size optional, credit scrub) ke baad 93/93 PASS. Kul 73,852 token (41,467 + 25,200 + 7,185).
Agla gap: channel_manifest/checklist_ops.

## broll_mockup.py

```python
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
import hashlib
import ipaddress
import math
import os
import re
import tempfile
import urllib.parse
from types import MappingProxyType

from PIL import Image, ImageDraw, ImageFont
from brand_bible import channel_brand
from channel_formats import check_format

_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_SECRET_RE = re.compile(
    r"(?i)(api[_-]?key|key|token|authorization|bearer|secret|password)"
    r"\s*[:=]\s*[^\s&]+"
)
_SECRET_QUERY_RE = re.compile(
    r"(?i)([?&](?:key|api_key|token|access_token|auth|apikey)=)[^&\s]*"
)
_SECRET_HEX_RE = re.compile(r"\b[0-9a-fA-F]{16,}\b")
_SECRET_B64_RE = re.compile(r"\b[A-Za-z0-9+/]{24,}={0,2}\b")


def _scrub_text(text):
    if not isinstance(text, str):
        text = str(text)
    text = _SECRET_RE.sub(r"\1REDACTED", text)
    text = _SECRET_QUERY_RE.sub(r"\1REDACTED", text)
    text = _SECRET_HEX_RE.sub("REDACTED", text)
    text = _SECRET_B64_RE.sub("REDACTED", text)
    return text


def _scrub_cap(text, limit):
    s = _scrub_text(text)
    s = _CONTROL_RE.sub(" ", s)
    s = " ".join(s.split())
    return s[:limit]


def _single_field(value, limit, empty_ok=False, name="text"):
    if not isinstance(value, str):
        raise TypeError(f"{name} string hona chahiye")
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError(f"{name} mein control/CRLF nahi chalega")
    s = " ".join(value.split())
    if len(s) > limit:
        raise ValueError(f"{name} {limit} akshar se lamba hai")
    if not empty_ok and not s:
        raise ValueError(f"{name} khaali nahi ho sakta")
    return s


def _valid_https_url(url):
    if not isinstance(url, str) or not url:
        return False
    if any(ord(ch) < 32 or ch.isspace() for ch in url):
        return False
    try:
        p = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    if p.scheme != "https" or p.username or p.password:
        return False
    host = p.hostname
    if not host or any(ord(ch) > 127 for ch in host):
        return False
    low = host.lower()
    if low == "localhost" or low.endswith(".local") or low.endswith(".internal"):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None and (
        ip.is_private or ip.is_loopback or ip.is_link_local
        or ip.is_reserved or ip.is_multicast
    ):
        return False
    try:
        if p.port is not None and not (1 <= p.port <= 65535):
            return False
    except ValueError:
        return False
    return True


def _finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(f) or f < 0:
        return None
    return f


def _validate_input_file(path, what="file"):
    if not isinstance(path, str) or not path:
        raise ValueError(f"{what} path chahiye")
    if os.path.basename(path).startswith("-"):
        raise ValueError(f"{what} ka naam dash se shuru nahi ho sakta")
    if os.path.islink(path):
        raise ValueError(f"{what} symlink nahi ho sakta")
    if not os.path.isfile(path):
        raise ValueError(f"{what} file nahi mili")


def _validate_out_path(path):
    if not isinstance(path, str) or not path:
        raise ValueError("output path chahiye")
    if os.path.islink(path):
        raise ValueError("output symlink nahi ho sakta")
    if os.path.isdir(path):
        raise ValueError("output directory nahi ho sakta")
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    return path


def _atomic_save_pil(img, out_path, fmt="PNG"):
    _validate_out_path(out_path)
    parent = os.path.dirname(os.path.abspath(out_path))
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", suffix=".part", dir=parent)
    os.close(fd)
    try:
        img.save(tmp, format=fmt)
        os.replace(tmp, out_path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _load_image_rgb(path):
    _validate_input_file(path, "screenshot")
    try:
        img = Image.open(path)
        img.verify()
        img = Image.open(path)
    except Exception as e:
        raise ValueError("image khol nahi paya") from e
    if img.width * img.height > 50_000_000:
        raise ValueError("image bahut badi hai")
    return img.convert("RGB")


def _hexcolor(s):
    if not isinstance(s, str) or not _HEX_RE.match(s):
        raise ValueError("color #RRGGBB hona chahiye")
    return tuple(int(s[i:i + 2], 16) for i in (1, 3, 5))


def _normalize_history(history):
    if history is None:
        return []
    if not isinstance(history, (list, tuple)):
        raise TypeError("history list/tuple hona chahiye")
    out = []
    for h in history:
        if not isinstance(h, str) or not h.strip():
            raise ValueError("history entry nonblank string honi chahiye")
        h = _single_field(h, 500, name="history")
        if h not in out:
            out.append(h)
    return out


QUERY_SEEDS = MappingProxyType({
    "ramtech": (
        "small cafe counter india", "shop owner billing counter",
        "restaurant kitchen order", "customer qr payment cafe",
        "hotel reception desk", "pharmacy counter",
    ),
    "editing": (
        "wedding celebration lights", "portrait golden hour",
        "bride hands mehndi", "festival evening lights",
    ),
    "snap": (
        "rain window evening", "hostel room night", "old street chai stall",
        "train window journey india",
    ),
})


def broll_plan(channel, topic, history=None, count=3):
    """Query plan + dedup hash. history: pichhle use hue clip id/url."""
    if channel not in QUERY_SEEDS:
        raise ValueError(f"channel {channel!r} nahi janta")
    check_format(channel, "broll_real" if channel == "ramtech" else
                 "before_after" if channel == "editing" else "ken_burns")
    topic = _single_field(topic, 200, name="topic")
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 10:
        raise ValueError("count 1..10 integer hona chahiye")
    hist = _normalize_history(history)
    seeds = QUERY_SEEDS[channel]
    start = int(hashlib.sha256((channel + topic).encode()).hexdigest()[:4], 16)
    queries = [f"{topic} {seeds[(start + i) % len(seeds)]}" for i in range(count)]
    return {"channel": channel, "topic": topic, "queries": queries,
            "exclude_ids": hist,
            "note": "Pixabay key env mein ho tabhi asal clip; warna fallback card",
            "credit_rule": "source + creator caption/description mein rakho"}


def _strict_max_bytes(max_bytes):
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes <= 0:
        raise ValueError("max_bytes positive integer hona chahiye")


def pick_pixabay_variant(hit, max_bytes=40 * 1024 * 1024):
    """Pixabay hit ke videos{} se 1080 chaudaai ke paas wala variant."""
    _strict_max_bytes(max_bytes)
    if not isinstance(hit, dict):
        return None
    vids = hit.get("videos")
    if not isinstance(vids, dict):
        return None
    cands = []
    for name, v in vids.items():
        if not isinstance(v, dict):
            continue
        url = v.get("url")
        if not _valid_https_url(url):
            continue
        width = _finite_number(v.get("width"))
        height = _finite_number(v.get("height"))
        size = None if v.get("size") is None else _finite_number(v.get("size"))
        if not width or not height or (v.get("size") is not None and size is None):
            continue
        if size is not None and size > max_bytes:
            continue
        cands.append({"variant": str(name), "url": url, "width": width,
                      "height": height, "size": size})
    if not cands:
        return None
    cands.sort(key=lambda c: (
        abs(c["width"] - 1080),
        0 if c["height"] >= c["width"] else 1,
        c["size"] if c["size"] is not None else float("inf"),
        c["variant"],
    ))
    best = cands[0]
    page = hit.get("pageURL", "")
    if not _valid_https_url(page):
        page = ""
    user = hit.get("user", "Pixabay")
    if not isinstance(user, str):
        user = "Pixabay"
    creator = _scrub_cap(user, 80) or "Pixabay"
    return {**best, "source": "pixabay", "page": page,
            "credit": f"B-roll: {creator} / Pixabay"}


def pick_pexels_variant(video, max_bytes=40 * 1024 * 1024):
    _strict_max_bytes(max_bytes)
    if not isinstance(video, dict):
        return None
    files = video.get("video_files")
    if not isinstance(files, list):
        return None
    cands = []
    for f in files:
        if not isinstance(f, dict):
            continue
        link = f.get("link")
        if not _valid_https_url(link):
            continue
        width = _finite_number(f.get("width"))
        height = _finite_number(f.get("height"))
        size = None if f.get("size") is None else _finite_number(f.get("size"))
        if not width or not height or (f.get("size") is not None and size is None):
            continue
        if size is not None and size > max_bytes:
            continue
        cands.append({"url": link, "width": width, "height": height,
                      "size": size})
    if not cands:
        return None
    cands.sort(key=lambda f: (
        abs(f["width"] - 1080),
        0 if f["height"] >= f["width"] else 1,
        f["width"], f["height"],
        f["size"] if f["size"] is not None else float("inf"), f["url"],
    ))
    best = cands[0]
    page = video.get("url", "")
    if not _valid_https_url(page):
        page = ""
    user = video.get("user") or {}
    if isinstance(user, dict):
        creator = user.get("name")
    elif isinstance(user, str):
        creator = user
    else:
        creator = None
    if not isinstance(creator, str):
        creator = "Pexels"
    creator = _scrub_cap(creator, 80) or "Pexels"
    return {"url": best["url"], "width": best["width"], "height": best["height"],
            "size": best["size"], "source": "pexels", "page": page,
            "credit": f"B-roll: {creator} / Pexels"}


def dedup_clips(clips, history=None):
    if not isinstance(clips, (list, tuple)):
        raise TypeError("clips list/tuple hona chahiye")
    hist = _normalize_history(history)
    seen = set(hist)
    out = []
    for c in clips[:1000]:
        if not isinstance(c, dict):
            continue
        key = c.get("url") or c.get("page")
        if not isinstance(key, str) or not key.strip():
            continue
        key = key.strip()
        if key not in seen:
            seen.add(key)
            out.append(dict(c))
    return out


def _fit(img, w, h):
    img = img.convert("RGB")
    scale = max(w / img.width, h / img.height)
    img = img.resize((int(img.width * scale) + 1, int(img.height * scale) + 1),
                     Image.Resampling.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


def phone_mockup(screenshot, out_png, caption="", bg="#0b1020", accent="#35d0ba"):
    """Asal screenshot phone frame mein (1080x1920). RamTech demo card."""
    check_format("ramtech", "mini_mockup")
    if not isinstance(caption, str):
        raise TypeError("caption string hona chahiye")
    caption = _single_field(caption, 60, empty_ok=True, name="caption")
    bg_c = _hexcolor(bg)
    accent_c = _hexcolor(accent)
    shot = _fit(_load_image_rgb(screenshot), 640, 1340)
    canvas = Image.new("RGB", (1080, 1920), bg_c)
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle([190, 220, 890, 1620], radius=70, fill=(20, 24, 36),
                        outline=accent_c, width=6)
    canvas.paste(shot, (220, 250))
    d.rounded_rectangle([440, 235, 640, 265], radius=15, fill=(20, 24, 36))
    if caption:
        d.text((540, 1740), caption, fill=(255, 255, 255), anchor="mm")
    _atomic_save_pil(canvas, out_png)
    return out_png


def browser_mockup(screenshot, out_png, url_label="", bg="#0b1020", accent="#35d0ba"):
    """Asal website screenshot browser frame mein (1280x720 long/thumbnail)."""
    check_format("ramtech", "mini_mockup")
    if not isinstance(url_label, str):
        raise TypeError("url_label string hona chahiye")
    url_label = _single_field(url_label, 50, empty_ok=True, name="url_label")
    bg_c = _hexcolor(bg)
    accent_c = _hexcolor(accent)
    shot = _fit(_load_image_rgb(screenshot), 1120, 500)
    canvas = Image.new("RGB", (1280, 720), bg_c)
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle([60, 60, 1220, 660], radius=24, fill=(245, 245, 245))
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([90 + i * 36, 82, 112 + i * 36, 104], fill=c)
    d.rounded_rectangle([230, 78, 900, 108], radius=15, fill=(225, 228, 235))
    if url_label:
        d.text((250, 93), url_label, fill=(60, 60, 70), anchor="lm")
    canvas.paste(shot, (80, 130))
    d.rectangle([60, 660, 1220, 666], fill=accent_c)
    _atomic_save_pil(canvas, out_png)
    return out_png


def _font(size):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def fallback_card(out_png, title, channel="ramtech"):
    """Key/clip na ho toh: saaf brand card (nakli B-roll nahi, imaandaari
    se card hi dikhega). Title wrap hokar bada likhta hai."""
    import textwrap
    if title is None or title == "":
        title = channel
    elif not isinstance(title, str):
        raise TypeError("title string hona chahiye")
    else:
        title = _single_field(title, 200, name="title")
    brand = channel_brand(channel)
    try:
        bg_c = _hexcolor(brand["colors"]["bg"])
        accent_c = _hexcolor(brand["colors"]["accent"])
    except (KeyError, TypeError, ValueError) as e:
        raise ValueError("brand colors #RRGGBB nahi hain") from e
    img = Image.new("RGB", (1080, 1920), bg_c)
    d = ImageDraw.Draw(img)
    for y in range(1920):
        t = y / 1920
        d.line([(0, y), (1080, y)],
               fill=tuple(int(bg_c[i] + (accent_c[i] - bg_c[i]) * t * 0.35)
                          for i in range(3)))
    d.rectangle([0, 1640, 1080, 1920], fill=accent_c)
    lines = textwrap.wrap(title.strip(), width=22)[:5]
    font = _font(76)
    y = 960 - (len(lines) - 1) * 52
    for line in lines:
        d.text((540, y), line, font=font, fill=(255, 255, 255), anchor="mm")
        y += 104
    brand_name = brand.get("name", channel)
    if not isinstance(brand_name, str) or not brand_name:
        brand_name = channel
    brand_name = _single_field(brand_name, 80, name="brand name")
    d.text((540, 1780), brand_name, font=_font(44),
           fill=(255, 255, 255), anchor="mm")
    _atomic_save_pil(img, out_png)
    return out_png


def _validate_out_dir(path):
    if not isinstance(path, str) or not path:
        raise ValueError("out_dir path chahiye")
    if os.path.islink(path):
        raise ValueError("out_dir symlink nahi ho sakta")
    os.makedirs(path, exist_ok=True)
    if not os.path.isdir(path):
        raise ValueError("out_dir directory nahi hai")


def _append_wajah(wajah, msg):
    if len(wajah) < 20:
        wajah.append(_scrub_cap(msg, 300))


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
    hist = plan["exclude_ids"]
    _validate_out_dir(out_dir)
    if search_fn is None:
        from clip_engine import broll_search as search_fn
    if not callable(search_fn):
        raise TypeError("search_fn callable hona chahiye")
    wajah = []
    screenshot_given = screenshot is not None and (
        not isinstance(screenshot, str) or screenshot.strip() != ""
    )
    if screenshot_given:
        try:
            _validate_input_file(screenshot, "screenshot")
        except Exception:
            _append_wajah(wajah, "screenshot galat hai — fallback card lagega")
            screenshot = None
    for query in plan["queries"]:
        try:
            results = search_fn(query)
        except Exception as e:
            _append_wajah(wajah, f"{query!r}: search fail ({type(e).__name__})")
            continue
        if not isinstance(results, (list, tuple)):
            _append_wajah(wajah, f"{query!r}: search result list hota hai")
            continue
        candidates = []
        error_strings = []
        for r in results:
            if not isinstance(r, dict):
                continue
            err = r.get("error")
            if err is not None and isinstance(err, str) and err.strip():
                error_strings.append(_scrub_cap(err, 300))
            url = r.get("url")
            if not isinstance(url, str) or not _valid_https_url(url):
                continue
            clip = {"url": url}
            for k in ("source", "page", "credit", "width", "height", "size", "variant"):
                if k in r:
                    clip[k] = r[k]
            src = clip.get("source", "")
            clip["source"] = _scrub_cap(src, 100) if isinstance(src, str) else ""
            page = clip.get("page", "")
            clip["page"] = page if _valid_https_url(page) else ""
            cred = clip.get("credit", "")
            clip["credit"] = _scrub_cap(cred, 200) if isinstance(cred, str) else ""
            candidates.append(clip)
        clips = dedup_clips(candidates, history=hist)
        if clips:
            top = clips[0]
            return {"kind": "clip", "source": top.get("source"),
                    "url": top["url"], "credit": top.get("credit", ""),
                    "query": query, "clip": top, "wajah": wajah}
        for e in error_strings:
            _append_wajah(wajah, e)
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
```

## clip_engine.py

```python
"""Clip + editing-studio engine — har channel ka alag raasta (Tab follow-up).

SnapBakchod: Cloudflare FLUX scene art (gen_images) -> Ken Burns motion clip;
  asal moving clip Wan 2.2 Kaggle par sirf hero/batch prayog (neeche note).
RamTech: asal demo + motion-graphics explainer + asal B-roll (Pexels/Pixabay)
  + 1 demo = 5 angle + mini-mockup recording. Painting BAN rahega.
Editing: raw + edited input folder -> before/after studio template.
Studio: Whisper shabd-timing -> ASS word caption; FFmpeg loudnorm -14 LUFS.
Remotion note: free license sirf <=3 logo ki team tak (RamTech 2 bhai = theek),
par Node/Chromium render bhaari hai — pehle yahi ffmpeg template chalega,
Remotion sirf khaas motion-graphics ke liye local, GH Actions minute bachakar.
"""
import ipaddress
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import urllib.parse
import urllib.request
from types import MappingProxyType

from channel_formats import check_format

_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SECRET_RE = re.compile(
    r"(?i)(api[_-]?key|key|token|authorization|bearer|secret|password)"
    r"\s*[:=]\s*[^\s&]+"
)
_SECRET_QUERY_RE = re.compile(
    r"(?i)([?&](?:key|api_key|token|access_token|auth|apikey)=)[^&\s]*"
)
_SECRET_HEX_RE = re.compile(r"\b[0-9a-fA-F]{16,}\b")
_SECRET_B64_RE = re.compile(r"\b[A-Za-z0-9+/]{24,}={0,2}\b")


def _scrub_text(text):
    if not isinstance(text, str):
        text = str(text)
    text = _SECRET_RE.sub(r"\1REDACTED", text)
    text = _SECRET_QUERY_RE.sub(r"\1REDACTED", text)
    text = _SECRET_HEX_RE.sub("REDACTED", text)
    text = _SECRET_B64_RE.sub("REDACTED", text)
    return text


def _scrub_cap(text, limit):
    s = _scrub_text(text)
    s = _CONTROL_RE.sub(" ", s)
    s = " ".join(s.split())
    return s[:limit]


def _single_field(value, limit, empty_ok=False, name="text"):
    if not isinstance(value, str):
        raise TypeError(f"{name} string hona chahiye")
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError(f"{name} mein control/CRLF nahi chalega")
    s = " ".join(value.split())
    if len(s) > limit:
        raise ValueError(f"{name} {limit} akshar se lamba hai")
    if not empty_ok and not s:
        raise ValueError(f"{name} khaali nahi ho sakta")
    return s


def _valid_https_url(url):
    if not isinstance(url, str) or not url:
        return False
    if any(ord(ch) < 32 or ch.isspace() for ch in url):
        return False
    try:
        p = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    if p.scheme != "https" or p.username or p.password:
        return False
    host = p.hostname
    if not host or any(ord(ch) > 127 for ch in host):
        return False
    low = host.lower()
    if low == "localhost" or low.endswith(".local") or low.endswith(".internal"):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None and (
        ip.is_private or ip.is_loopback or ip.is_link_local
        or ip.is_reserved or ip.is_multicast
    ):
        return False
    try:
        if p.port is not None and not (1 <= p.port <= 65535):
            return False
    except ValueError:
        return False
    return True


def _validate_input_media(path, what="media"):
    if not isinstance(path, str) or not path:
        raise ValueError(f"{what} path chahiye")
    if os.path.basename(path).startswith("-"):
        raise ValueError(f"{what} ka naam dash se shuru nahi ho sakta")
    if os.path.islink(path):
        raise ValueError(f"{what} symlink nahi ho sakta")
    if not os.path.isfile(path):
        raise ValueError(f"{what} file nahi mili")


def _validate_out_path(path):
    if not isinstance(path, str) or not path:
        raise ValueError("output path chahiye")
    if os.path.islink(path):
        raise ValueError("output symlink nahi ho sakta")
    if os.path.isdir(path):
        raise ValueError("output directory nahi ho sakta")
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    return path


def _atomic_write_text(path, content):
    _validate_out_path(path)
    parent = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", suffix=".part", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _coerce_seconds(value, default=None, minv=0.1, maxv=120.0, name="seconds"):
    if value is None:
        if default is None:
            raise ValueError(f"{name} chahiye")
        value = default
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} number hona chahiye")
    value = float(value)
    if not math.isfinite(value) or not (minv <= value <= maxv):
        raise ValueError(f"{name} {minv}..{maxv} hona chahiye")
    return value


def _run(cmd, timeout=900):
    if not isinstance(cmd, list) or not all(isinstance(x, str) for x in cmd):
        raise TypeError("cmd list of strings hona chahiye")
    try:
        cp = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError("command timeout")
    except OSError:
        raise RuntimeError("command nahi chala")
    if cp.returncode != 0:
        tail = (cp.stderr or "")[-1600:]
        msg = _scrub_cap(tail, 400)
        if not msg:
            msg = f"exit code {cp.returncode}"
        raise RuntimeError(f"ffmpeg fail: {msg}")


def ken_burns_clip(image, out_mp4, seconds=4, zoom_in=True):
    """Scene photo -> smooth zoom/pan HD clip 1080x1920 (SnapBakchod)."""
    check_format("snap", "ken_burns")
    seconds = _coerce_seconds(seconds, default=4, maxv=120.0, name="seconds")
    if not isinstance(zoom_in, bool):
        raise TypeError("zoom_in bool hona chahiye")
    _validate_input_media(image, "image")
    _validate_out_path(out_mp4)
    frames = int(seconds * 30)
    z = f"min(zoom+{0.12 / frames:.6f},1.12)" if zoom_in else \
        f"max(1.12-{0.12 / frames:.6f}*on,1.0)"
    vf = (f"scale=1620:2880:force_original_aspect_ratio=increase,crop=1620:2880,"
          f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
          f":d={frames}:s=1080x1920:fps=30,format=yuv420p")
    _run(["ffmpeg", "-y", "-loop", "1", "-i", image, "-vf", vf,
          "-t", str(seconds), "-c:v", "libx264", "-crf", "18",
          "-movflags", "+faststart", out_mp4])
    return out_mp4


RAMTECH_ANGLES = (
    ("customer_pov", "Customer ki nazar se: bina intezaar, ek tap mein kaam"),
    ("owner_pov", "Owner ki nazar se: panel par sab saaf, galti kam"),
    ("paisa_roi", "Paisa angle: parchi/waiter loss vs system ka kharcha — asal number hi, nakli nahi"),
    ("city_hook", "Sheher hook: Gonda/Lucknow/Ayodhya ke business ke liye"),
    ("myth_buster", "Myth-buster: website/system mehenga nahi, starter se shuru — rate Rishabh ke pakke hisaab se"),
)


def ramtech_five_angles(demo_name):
    """1 live demo = 5 alag reel ka plan (6-8 demo -> 30-40 reel)."""
    check_format("ramtech", "ui_demo")
    demo_name = _single_field(demo_name, 120, name="demo_name")
    return [{"demo": demo_name, "angle": a, "hook": h,
             "format": "asal demo screen-record + motion-graphics card + Hinglish caption",
             "cta": "Comment DEMO"} for a, h in RAMTECH_ANGLES]


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            old = urllib.parse.urlsplit(req.full_url)
            new = urllib.parse.urlsplit(newurl)
        except ValueError:
            raise urllib.error.HTTPError(req.full_url, code, "bad redirect",
                                         headers, fp)
        if new.scheme != "https" or new.netloc != old.netloc:
            raise urllib.error.HTTPError(req.full_url, code, "bad redirect",
                                         headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _safe_fetch(req):
    opener = urllib.request.build_opener(_SafeRedirectHandler())
    resp = opener.open(req, timeout=60)
    data = resp.read(2 * 1024 * 1024 + 1)
    if len(data) > 2 * 1024 * 1024:
        raise ValueError("response too large")
    parsed = json.loads(data.decode("utf-8"))
    if not isinstance(parsed, dict):
        raise ValueError("response not object")
    return parsed


def _env_key(name):
    v = os.environ.get(name)
    if v is None:
        return None
    v = v.strip()
    if not v or any(ord(ch) < 32 or ch.isspace() for ch in v):
        return None
    return v


def broll_search(query, per_page=5, opener=None):
    """Asal business B-roll. Pexels nayi API key abhi paused hai (Nov 2026
    jaanch) — Pixabay pehla raasta, Pexels key ho toh woh bhi. Credit/link
    caption mein rakho; logo/chehra endorsement jaisa mat dikhao.
    Ek source fail (key nahi / rate-limit 429 / network / khaali jawab)
    ho toh dusra chalta hai; dono fail toh error dict — caller
    broll_mockup.resolve_broll se fallback card/mockup lega, reel
    rukegi nahi. Key error mein kabhi nahi aati (Pixabay key URL mein
    hoti hai, isliye exception seedha kabhi nahi chipkate)."""
    query = _single_field(query, 200, name="query")
    if isinstance(per_page, bool) or not isinstance(per_page, int) or not 1 <= per_page <= 50:
        raise ValueError("per_page 1..50 integer hona chahiye")
    if opener is not None and not callable(opener):
        raise TypeError("opener callable hona chahiye")
    fetch = opener or _safe_fetch
    out, wajah = [], []

    def _code(e):
        code = getattr(e, "code", None)
        if isinstance(code, int) and not isinstance(code, bool) and 100 <= code <= 599:
            return code
        return None

    pix = _env_key("PIXABAY_API_KEY")
    if pix:
        q = urllib.parse.urlencode({"key": pix, "q": query, "video_type": "film",
                                    "per_page": per_page, "safesearch": "true"})
        try:
            d = fetch(f"https://pixabay.com/api/videos/?{q}")
            if not isinstance(d, dict):
                raise ValueError("pixabay response dict nahi")
            from broll_mockup import pick_pixabay_variant
            hits_raw = d.get("hits")
            hits = []
            if isinstance(hits_raw, list):
                hits = [v for v in (pick_pixabay_variant(h)
                                    for h in hits_raw) if v]
            out += hits
            if not hits:
                wajah.append("pixabay: is query par clip nahi mila")
        except Exception as e:
            code = _code(e)
            note = f"pixabay: {'HTTP ' + str(code) if code else 'network fail'}"
            if code == 429:
                note += " (rate-limit — kal dobara)"
            wajah.append(note)
    else:
        wajah.append("pixabay: PIXABAY_API_KEY env mein nahi")

    pex = _env_key("PEXELS_API_KEY")
    if pex:
        q = urllib.parse.urlencode({"query": query, "per_page": per_page})
        req = urllib.request.Request(f"https://api.pexels.com/videos/search?{q}",
                                     headers={"Authorization": pex})
        try:
            d = fetch(req)
            if not isinstance(d, dict):
                raise ValueError("pexels response dict nahi")
            from broll_mockup import pick_pexels_variant
            vids = d.get("videos")
            hits = []
            if isinstance(vids, list):
                hits = [v for v in (pick_pexels_variant(v)
                                    for v in vids) if v]
            out += hits
            if not hits:
                wajah.append("pexels: is query par clip nahi mila")
        except Exception as e:
            code = _code(e)
            note = f"pexels: {'HTTP ' + str(code) if code else 'network fail'}"
            if code == 429:
                note += " (rate-limit — kal dobara)"
            wajah.append(note)
    else:
        wajah.append("pexels: PEXELS_API_KEY env mein nahi")

    if not out:
        msg = "; ".join(wajah) + " — scraping nahi hogi, fallback card/mockup lagega"
        out = [{"error": _scrub_cap(msg, 2000)}]
    return out


def editing_intake(folder):
    """Editing input: raw + edited jodi dhoondho (Drive folder ka local roop)."""
    check_format("editing", "before_after")
    if not isinstance(folder, str) or not folder.strip():
        raise ValueError("folder path chahiye")
    empty = {"folder": folder, "raw": [], "edited": [],
             "ready": False,
             "note": "jodi mile tabhi before/after reel; personal photo par Rishabh ki haan pakki"}
    if os.path.islink(folder) or not os.path.isdir(folder):
        return empty
    try:
        names = sorted(os.listdir(folder))[:1000]
    except OSError:
        return empty
    files = []
    for name in names:
        full = os.path.join(folder, name)
        if os.path.islink(full) or not os.path.isfile(full):
            continue
        try:
            if os.path.getsize(full) <= 0:
                continue
        except OSError:
            continue
        files.append(name)
    raw = [f for f in files if f.lower().startswith("raw")]
    edited = [f for f in files if f.lower().startswith(("edited", "final"))]
    return {"folder": folder, "raw": raw, "edited": edited,
            "ready": bool(raw and edited),
            "note": "jodi mile tabhi before/after reel; personal photo par Rishabh ki haan pakki"}


def _ass_time(sec):
    if isinstance(sec, bool) or not isinstance(sec, (int, float)):
        raise TypeError("time number hona chahiye")
    sec = float(sec)
    if not math.isfinite(sec) or sec < 0:
        raise ValueError("time negative nahi ho sakta")
    h, m = int(sec // 3600), int(sec % 3600 // 60)
    return f"{h}:{m:02d}:{sec % 60:05.2f}"


def _clean_word(word):
    if not isinstance(word, str):
        raise TypeError("word string hona chahiye")
    text = word.strip()
    text = text.replace("{", " ").replace("}", " ").replace("\\", " ")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", text)
    text = " ".join(text.split())
    return text[:100]


def word_captions_ass(words, out_ass):
    """Whisper shabd-timing [{word,start,end}] -> ek-line word-by-word ASS.
    Ek samay par ek shabd highlight — lyrics do baar/overlap kabhi nahi."""
    if not isinstance(words, (list, tuple)):
        raise TypeError("words list/tuple hona chahiye")
    if len(words) > 5000:
        raise ValueError("max 5000 words")
    _validate_out_path(out_ass)
    lines = ["[Script Info]", "ScriptType: v4.00+", "PlayResX: 1080", "PlayResY: 1920", "",
             "[V4+ Styles]",
             "Format: Name, Fontname, Fontsize, PrimaryColour, Alignment, MarginV",
             "Style: Word,Noto Sans Devanagari,84,&H00FFFFFF,2,420", "", "[Events]",
             "Format: Layer, Start, End, Style, Text"]
    prev_end = 0.0
    for w in sorted(words, key=lambda x: x["start"]):
        if not isinstance(w, dict):
            raise TypeError("har word dict hona chahiye")
        text = _clean_word(w.get("word", ""))
        if not text:
            continue
        start = w.get("start")
        end = w.get("end")
        if isinstance(start, bool) or not isinstance(start, (int, float)) or \
           isinstance(end, bool) or not isinstance(end, (int, float)):
            raise TypeError("start/end number hona chahiye")
        start, end = float(start), float(end)
        if not math.isfinite(start) or not math.isfinite(end) or start < 0:
            raise ValueError("start/end galat hai")
        if end <= start:
            end = start + 0.08
        if start > 86400 or end > 86400:
            raise ValueError("time 86400 se zyada nahi ho sakta")
        if start < prev_end:
            start = prev_end
        if end <= start:
            end = start + 0.08
        lines.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Word,{text}")
        prev_end = end
    _atomic_write_text(out_ass, "\n".join(lines) + "\n")
    return out_ass


def loudnorm_filter():
    """Studio volume: -14 LUFS (YouTube/IG ke aas-paas), awaaz dabegi nahi."""
    return "loudnorm=I=-14:TP=-1.5:LRA=11"


WAN_NOTE = ("Wan 2.2 TI2V-5B Apache-2.0 hai, par official 720p ke liye 24GB VRAM "
            "chahiye; Kaggle T4 16GB hai aur 2xT4 ki VRAM judti nahi. Quantized/"
            "offload se chal sakta hai par dheema hoga (RTX 4090 par bhi ~9 min/clip) "
            "— roz ka engine nahi, hafte ka 1-2 hero clip batch prayog. "
            "Roz ka raasta FLUX scene + Ken Burns hi hai.")

import shutil
import tempfile

_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    r"C:\Windows\Fonts\Nirmala.ttc",
    r"C:\Windows\Fonts\arialbd.ttf",
)
_IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp", ".bmp")


def _font():
    for f in _FONT_CANDIDATES:
        if os.path.isfile(f):
            return f
    return None


def _ff_path(p):
    """drawtext ke andar path — Windows C:\\ ko C\\:/ banana padta hai."""
    return str(p).replace("\\", "/").replace(":", "\\:")



def probe(path):
    z = {"duration": 0.0, "width": 0, "height": 0,
         "has_audio": False, "has_video": False}
    if not isinstance(path, str) or not path:
        return z
    if os.path.basename(path).startswith("-") or os.path.islink(path):
        return z
    if not os.path.isfile(path):
        return z
    cmd = ["ffprobe", "-v", "error", "-print_format", "json",
           "-show_streams", "-show_format", path]
    try:
        cp = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return z
    if cp.returncode != 0:
        return z
    try:
        data = json.loads(cp.stdout)
    except Exception:
        return z
    if not isinstance(data, dict):
        return z
    streams = data.get("streams")
    if isinstance(streams, list):
        for st in streams:
            if not isinstance(st, dict):
                continue
            if st.get("codec_type") == "video" and not z["has_video"]:
                z["width"] = _probe_dim(st.get("width"))
                z["height"] = _probe_dim(st.get("height"))
                z["has_video"] = True
            elif st.get("codec_type") == "audio":
                z["has_audio"] = True
    fmt = data.get("format")
    dur = None
    if isinstance(fmt, dict):
        dur = fmt.get("duration")
    z["duration"] = _probe_duration(dur)
    return z


def _probe_dim(v):
    if isinstance(v, bool) or v is None:
        return 0
    if isinstance(v, int):
        n = v
    elif isinstance(v, str):
        try:
            n = int(v)
        except (TypeError, ValueError):
            return 0
    else:
        return 0
    return n if 0 <= n <= 16384 else 0


def _probe_duration(v):
    if isinstance(v, bool) or v is None:
        return 0.0
    if isinstance(v, (int, float)):
        x = float(v)
    elif isinstance(v, str):
        try:
            x = float(v)
        except (TypeError, ValueError):
            return 0.0
    else:
        return 0.0
    if not math.isfinite(x) or not (0.0 <= x <= 86400.0):
        return 0.0
    return x


def _vertical(label=None):
    if label is not None and label not in ("BEFORE", "AFTER"):
        raise ValueError("label sirf BEFORE/AFTER/None ho sakta hai")
    vf = ("scale=1080:1920:force_original_aspect_ratio=increase,"
          "crop=1080:1920,setsar=1,fps=30")
    font_path = None
    try:
        font_path = _font()
    except Exception:
        font_path = None
    if label is not None and isinstance(font_path, str) and os.path.isfile(font_path):
        text = _CONTROL_RE.sub(" ", label)
        text = text.replace("\\", "\\\\").replace(":", "\\:")
        text = text.replace(",", "\\,").replace("'", "\\'")
        vf += (f",drawtext=fontfile='{font_path}':text='{text}':"
               f"x=(w-text_w)/2:y=h-140:fontsize=72:fontcolor=white:"
               f"box=1:boxcolor=black@0.55:boxborderw=24:expansion=none")
    vf += ",format=yuv420p"
    return vf


def _segment(src, out_mp4, seconds, label=None):
    _validate_input_media(src, "src")
    _validate_out_path(out_mp4)
    secs = _coerce_seconds(seconds, minv=0.1, maxv=600.0, name="seconds")
    vf = _vertical(label)
    ext = os.path.splitext(src)[1].lower().lstrip(".")
    image_exts = tuple(x.lstrip(".").lower() for x in (_IMAGE_EXT or ()))
    is_image = ext in image_exts
    if is_image:
        cmd = ["ffmpeg", "-y", "-loop", "1", "-i", src,
               "-vf", vf, "-t", f"{secs:.3f}",
               "-c:v", "libx264", "-crf", "18",
               "-pix_fmt", "yuv420p", "-movflags", "+faststart",
               out_mp4]
    else:
        cmd = ["ffmpeg", "-y", "-stream_loop", "0", "-i", src,
               "-vf", vf, "-t", f"{secs:.3f}",
               "-c:v", "libx264", "-crf", "18",
               "-pix_fmt", "yuv420p", "-movflags", "+faststart",
               out_mp4]
    _run(cmd)
    return out_mp4


def concat_clips(clips, out_mp4, audio_path=None):
    if not isinstance(clips, (list, tuple)):
        raise TypeError("clips list/tuple hona chahiye")
    if not 1 <= len(clips) <= 50:
        raise ValueError("clips 1..50 tak honi chahiye")
    for clip in clips:
        _validate_input_media(clip, "clip")
    if audio_path is not None:
        _validate_input_media(audio_path, "audio")
    _validate_out_path(out_mp4)
    with tempfile.TemporaryDirectory() as td:
        segments = []
        for i, clip in enumerate(clips):
            d = probe(clip)["duration"]
            if not (d > 0):
                d = 3.0
            d = min(d, 600.0)
            if d < 0.1:
                d = 0.1
            seg = os.path.join(td, f"seg_{i:03d}.mp4")
            _segment(clip, seg, d)
            segments.append(seg)
        listfile = os.path.join(td, "concat.txt")
        with open(listfile, "w", encoding="utf-8") as f:
            for seg in segments:
                f.write(f"file '{seg}'\n")
        cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0",
               "-i", listfile]
        if audio_path is not None:
            cmd += ["-i", audio_path,
                    "-map", "0:v:0", "-map", "1:a:0",
                    "-af", "loudnorm=I=-14:LRA=11:TP=-1.5,aresample=48000",
                    "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
                    "-c:v", "libx264", "-crf", "18",
                    "-pix_fmt", "yuv420p", "-shortest",
                    "-movflags", "+faststart", out_mp4]
        else:
            cmd += ["-an", "-c:v", "libx264", "-crf", "18",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    out_mp4]
        _run(cmd)
    return out_mp4


def before_after_reel(raw, edited, out_mp4, raw_seconds=2.5,
                      edited_seconds=3.5, audio_path=None):
    check_format("editing", "before_after")
    _validate_input_media(raw, "raw")
    _validate_input_media(edited, "edited")
    raw_seconds = _coerce_seconds(raw_seconds, default=2.5,
                                  maxv=120.0, name="raw_seconds")
    edited_seconds = _coerce_seconds(edited_seconds, default=3.5,
                                     maxv=120.0, name="edited_seconds")
    if audio_path is not None:
        _validate_input_media(audio_path, "audio")
    with tempfile.TemporaryDirectory() as td:
        before = os.path.join(td, "before.mp4")
        after = os.path.join(td, "after.mp4")
        _segment(raw, before, raw_seconds, label="BEFORE")
        _segment(edited, after, edited_seconds, label="AFTER")
        return concat_clips([before, after], out_mp4,
                            audio_path=audio_path)


def apply_loudnorm(video, out_mp4):
    _validate_input_media(video, "video")
    _validate_out_path(out_mp4)
    if not probe(video)["has_audio"]:
        raise ValueError("video mein audio nahi hai")
    _run(["ffmpeg", "-y", "-i", video,
           "-map", "0:v:0", "-map", "0:a:0",
           "-c:v", "copy",
           "-af", "loudnorm=I=-14:LRA=11:TP=-1.5",
           "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
           "-movflags", "+faststart", out_mp4])
    return out_mp4


def hook_card(title, out_mp4, subtitle="", seconds=3, channel="snap"):
    title = _single_field(title, 200, name="title")
    subtitle = _single_field(subtitle, 200, empty_ok=True, name="subtitle")
    seconds = _coerce_seconds(seconds, default=3, maxv=120.0,
                              name="seconds")
    if channel not in ("snap", "ramtech", "editing"):
        raise ValueError("channel snap/ramtech/editing hona chahiye")
    font_path = None
    try:
        font_path = _font()
    except Exception:
        font_path = None
    if not isinstance(font_path, str) or not os.path.isfile(font_path):
        raise RuntimeError("font nahi mili")
    with tempfile.TemporaryDirectory() as td:
        title_file = os.path.join(td, "title.txt")
        with open(title_file, "w", encoding="utf-8") as f:
            f.write(title)
        vf = (f"drawtext=fontfile='{font_path}':textfile='{title_file}':"
              f"x=(w-text_w)/2:y=(h-text_h)/2-100:fontsize=110:"
              f"fontcolor=white:line_spacing=12:box=1:"
              f"boxcolor=black@0.55:boxborderw=32:expansion=none")
        if subtitle:
            sub_file = os.path.join(td, "subtitle.txt")
            with open(sub_file, "w", encoding="utf-8") as f:
                f.write(subtitle)
            vf += (f",drawtext=fontfile='{font_path}':textfile='{sub_file}':"
                   f"x=(w-text_w)/2:y=(h-text_h)/2+130:fontsize=52:"
                   f"fontcolor=0xdcdcdc:line_spacing=8:box=1:"
                   f"boxcolor=black@0.45:boxborderw=24:expansion=none")
        vf += ",format=yuv420p"
        _run(["ffmpeg", "-y", "-f", "lavfi", "-i",
               f"color=c=black:s=1080x1920:d={seconds:.3f}:r=30",
               "-vf", vf, "-an",
               "-c:v", "libx264", "-crf", "18",
               "-pix_fmt", "yuv420p", "-movflags", "+faststart",
               out_mp4])
    return out_mp4


def template_status(env=None):
    from collections.abc import Mapping
    if env is not None and not isinstance(env, Mapping):
        raise TypeError("env Mapping hona chahiye")
    font_ok = False
    try:
        fp = _font()
        font_ok = isinstance(fp, str) and os.path.isfile(fp)
    except Exception:
        font_ok = False
    whisper = {}
    try:
        exe = shutil.which("whisper")
        if not exe:
            whisper["available"] = False
        else:
            cp = subprocess.run([exe, "--version"],
                                capture_output=True, text=True, timeout=20)
            if cp.returncode == 0:
                whisper["available"] = True
                whisper["version"] = _scrub_cap(
                    (cp.stdout or cp.stderr).strip(), 160)
            else:
                whisper["available"] = False
                whisper["error"] = _scrub_cap(
                    cp.stderr or f"exit {cp.returncode}", 160)
    except Exception as e:
        whisper["available"] = False
        whisper["error"] = _scrub_cap(str(e), 160)
    remotion = {}
    try:
        exe = shutil.which("remotion")
        if not exe:
            local = os.path.join(os.getcwd(), "node_modules",
                                 ".bin", "remotion")
            if os.path.isfile(local):
                exe = local
        if not exe:
            remotion["available"] = False
        else:
            cp = subprocess.run([exe, "--version"],
                                capture_output=True, text=True, timeout=20)
            if cp.returncode == 0:
                remotion["available"] = True
                remotion["version"] = _scrub_cap(
                    (cp.stdout or cp.stderr).strip(), 160)
            else:
                remotion["available"] = False
                remotion["error"] = _scrub_cap(
                    cp.stderr or f"exit {cp.returncode}", 160)
    except Exception as e:
        remotion["available"] = False
        remotion["error"] = _scrub_cap(str(e), 160)
    return {
        "ffmpeg": bool(shutil.which("ffmpeg")),
        "ffprobe": bool(shutil.which("ffprobe")),
        "font": font_ok,
        "templates": sorted(TEMPLATES.keys()),
        "whisper": whisper,
        "remotion": remotion,
    }


def _tpl_out(out_mp4, kw):
    if out_mp4 is None:
        out_mp4 = kw.pop("out_mp4", None)
    _validate_out_path(out_mp4)
    return out_mp4


def _tpl_ken_burns(out_mp4=None, **kw):
    out_mp4 = _tpl_out(out_mp4, kw)
    if "image" not in kw:
        raise ValueError("image key chahiye")
    return ken_burns_clip(image=kw["image"], out_mp4=out_mp4,
                          seconds=kw.get("seconds", 4),
                          zoom_in=kw.get("zoom_in", True))


def _tpl_before_after(out_mp4=None, **kw):
    out_mp4 = _tpl_out(out_mp4, kw)
    if "raw" not in kw:
        raise ValueError("raw key chahiye")
    if "edited" not in kw:
        raise ValueError("edited key chahiye")
    return before_after_reel(raw=kw["raw"], edited=kw["edited"],
                             out_mp4=out_mp4,
                             raw_seconds=kw.get("raw_seconds", 2.5),
                             edited_seconds=kw.get("edited_seconds", 3.5),
                             audio_path=kw.get("audio_path"))


def _tpl_hook_card(out_mp4=None, **kw):
    out_mp4 = _tpl_out(out_mp4, kw)
    if "title" not in kw:
        raise ValueError("title key chahiye")
    return hook_card(title=kw["title"], out_mp4=out_mp4,
                     subtitle=kw.get("subtitle", ""),
                     seconds=kw.get("seconds", 3),
                     channel=kw.get("channel", "snap"))


def _tpl_concat(out_mp4=None, **kw):
    out_mp4 = _tpl_out(out_mp4, kw)
    if "clips" not in kw:
        raise ValueError("clips key chahiye")
    return concat_clips(clips=kw["clips"], out_mp4=out_mp4,
                        audio_path=kw.get("audio_path"))


def _tpl_loudnorm(out_mp4=None, **kw):
    out_mp4 = _tpl_out(out_mp4, kw)
    if "video" not in kw:
        raise ValueError("video key chahiye")
    return apply_loudnorm(video=kw["video"], out_mp4=out_mp4)


def _tpl_caption(out_mp4=None, **kw):
    out_mp4 = _tpl_out(out_mp4, kw)
    if "video" not in kw:
        raise ValueError("video key chahiye")
    if "words" not in kw:
        raise ValueError("words key chahiye")
    words = kw["words"]
    if not isinstance(words, (list, tuple)) or not all(
            isinstance(w, str) for w in words):
        raise TypeError("words list of strings hona chahiye")
    video = kw["video"]
    with tempfile.TemporaryDirectory() as td:
        ass_path = os.path.join(td, "caption.ass")
        try:
            result = word_captions_ass(video, words, ass_path)
        except TypeError:
            try:
                result = word_captions_ass(video=video, words=words,
                                           out_ass=ass_path)
            except Exception as e:
                raise RuntimeError(
                    f"caption fail: {_scrub_cap(str(e), 160)}")
        except Exception as e:
            raise RuntimeError(f"caption fail: {_scrub_cap(str(e), 160)}")
        if isinstance(result, dict):
            if result.get("error"):
                raise RuntimeError(
                    f"caption error: {_scrub_cap(str(result['error']), 160)}")
            res_file = result.get("file")
            if isinstance(res_file, str) and os.path.isfile(res_file):
                ass_path = res_file
        elif isinstance(result, str) and os.path.isfile(result):
            ass_path = result
        if not os.path.isfile(ass_path):
            raise RuntimeError("caption file nahi bani")
        esc_ass = ass_path.replace(":", "\\:").replace("'", "\\'")
        _run(["ffmpeg", "-y", "-i", video,
               "-vf", f"ass='{esc_ass}'",
               "-c:v", "libx264", "-crf", "18",
               "-c:a", "copy", "-movflags", "+faststart",
               out_mp4])
    return out_mp4


def _tpl_ramtech_demo(out_mp4=None, **kw):
    out_mp4 = _tpl_out(out_mp4, kw)
    if "demo_name" not in kw:
        raise ValueError("demo_name key chahiye")
    angles = ramtech_five_angles(kw["demo_name"])
    first_hook = angles[0]["hook"]
    return hook_card(title=kw["demo_name"], out_mp4=out_mp4,
                     subtitle=first_hook, seconds=kw.get("seconds", 5),
                     channel="ramtech")


def _tpl_remotion(out_mp4=None, **kw):
    if kw.get("dry_run"):
        raise RuntimeError("remotion dry_run abhi support nahi karta")
    out_mp4 = _tpl_out(out_mp4, kw)
    if "title" not in kw:
        raise ValueError("title key chahiye")
    return hook_card(title=kw["title"], out_mp4=out_mp4,
                     subtitle=kw.get("subtitle", ""),
                     seconds=kw.get("seconds", 3),
                     channel="editing")


TEMPLATES = MappingProxyType({
    "ken_burns": _tpl_ken_burns,
    "before_after": _tpl_before_after,
    "hook_card": _tpl_hook_card,
    "concat": _tpl_concat,
    "caption": _tpl_caption,
    "loudnorm": _tpl_loudnorm,
    "ramtech_demo": _tpl_ramtech_demo,
    "remotion": _tpl_remotion,
})


def render_template(name, out_mp4, **kw):
    if not isinstance(name, str):
        raise TypeError("name string hona chahiye")
    name = name.strip().lower()
    if name not in TEMPLATES:
        raise ValueError(f"unknown template: {sorted(TEMPLATES.keys())}")
    _validate_out_path(out_mp4)
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg nahi mila")
    existed = os.path.exists(out_mp4)
    try:
        result = TEMPLATES[name](out_mp4=out_mp4, **kw)
        if isinstance(result, dict):
            out_file = result.get("file")
            if not isinstance(out_file, str) or not out_file:
                out_file = out_mp4
        elif isinstance(result, str) and result:
            out_file = result
        else:
            out_file = out_mp4
        if not isinstance(out_file, str) or not os.path.isfile(out_file):
            raise RuntimeError("output file nahi bani")
        size = os.path.getsize(out_file)
        if size == 0:
            raise RuntimeError("output khaali hai")
    except Exception:
        if not existed and os.path.exists(out_mp4):
            try:
                os.unlink(out_mp4)
            except OSError:
                pass
        raise
    return {
        "file": out_file,
        "template": name,
        "bytes": size,
        "probe": probe(out_file),
    }
```
