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
import os
import re
import tempfile
import urllib.parse
from types import MappingProxyType

from PIL import Image, ImageDraw, ImageFont, ImageOps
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


def _canonical_topic(topic):
    """Normalize topic: lowercase, collapse whitespace, strip bidi/zero-width."""
    if not isinstance(topic, str):
        raise TypeError("topic string hona chahiye")
    # Remove bidi control chars and zero-width chars
    topic = re.sub(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]", "", topic)
    # Control chars to space, then collapse
    topic = _CONTROL_RE.sub(" ", topic)
    topic = " ".join(topic.split())
    canon = topic.lower().strip(" !?.,;:")
    if not canon:
        # "!!!"/sirf bidi-zero-width wala topic: khaali query plan na bane
        raise ValueError("topic mein asal akshar nahi hai")
    return canon


def _canonical_url_key(url):
    """Canonical URL for dedup: lowercase host, strip UTM/tracking params,
    strip trailing slash."""
    if not isinstance(url, str) or not url.strip():
        return None
    try:
        p = urllib.parse.urlsplit(url.strip())
    except ValueError:
        return url.strip()
    host = (p.hostname or "").lower()
    if not host:
        return url.strip()
    # Filter query params: drop tracking/utm
    keep = []
    if p.query:
        for pair in p.query.split("&"):
            if "=" in pair:
                k, v = pair.split("=", 1)
            else:
                k, v = pair, ""
            kl = k.lower()
            if kl in ("utm_source", "utm_medium", "utm_campaign", "utm_term",
                      "utm_content", "utm_id", "fbclid", "gclid", "mc_cid",
                      "mc_eid", "igshid", "ref", "ref_src", "ref_url",
                      "source", "src", "campaign", "term", "content"):
                continue
            if pair:
                keep.append(pair)
    # param order se wahi clip dobara na aaye
    query = "&".join(sorted(keep))
    path = p.path
    # strip trailing slashes (except root)
    if len(path) > 1:
        path = path.rstrip("/") or "/"
    # rebuild; fragment server tak jata hi nahi, dedup mein nahi ginna
    try:
        port = p.port
    except ValueError:
        return url.strip()
    netloc = host
    if port:
        netloc = f"{host}:{port}"
    new_url = urllib.parse.urlunsplit((p.scheme.lower(), netloc, path, query, ""))
    return new_url


def _strict_int_positive(value, name="value"):
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} integer hona chahiye")
    if value <= 0:
        raise ValueError(f"{name} positive hona chahiye")
    return value


def _scrub_for_render(text, limit, name="text", empty_ok=False):
    """Scrub secrets, control chars, collapse whitespace, truncate."""
    if not isinstance(text, str):
        raise TypeError(f"{name} string hona chahiye")
    s = _scrub_text(text)
    s = _CONTROL_RE.sub(" ", s)
    s = " ".join(s.split())
    if len(s) > limit:
        s = s[:limit]
    if not empty_ok and not s:
        raise ValueError(f"{name} khaali nahi ho sakta")
    return s


def _variant_rank(width, height, size, tiebreak):
    """9:16 reel ke liye variant rank (chhota = behtar).

    Asal usable chaudaai crop ke baad ki hai: min(width, height*9/16).
    Isi se 1080x240 landscape (usable 135) 720x1280 portrait (usable
    720) se haar jata hai — sirf width-1080 closeness se woh jeet
    jata tha. 1080 se zyada usable par extra fayda nahi, phir portrait,
    width closeness aur chhota size dekha jata hai."""
    usable = min(width, height * 9 // 16)
    return (-min(usable, 1080),
            0 if height >= width else 1,
            abs(width - 1080),
            size if size is not None else float("inf"),
            tiebreak)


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
            pass  # C49:CLEANUP
        raise


def _load_image_rgb(path):
    _validate_input_file(path, "screenshot")
    try:
        with Image.open(path) as probe:
            probe.verify()
    except Exception as e:
        raise ValueError("image khol nahi paya") from e
    try:
        with Image.open(path) as img:
            # Animated GIF/WebP guard
            if getattr(img, "is_animated", False):
                raise ValueError("animated image nahi chalega (GIF/WebP)")
            # pixel cap transpose/convert se pehle (badi image allocate na ho)
            if img.width * img.height > 50_000_000:
                raise ValueError("image bahut badi hai")
            # EXIF orientation saare 8 case (mirror wale bhi) PIL se
            img = ImageOps.exif_transpose(img)
            return img.convert("RGB")
    except ValueError:
        raise
    except Exception as e:
        raise ValueError("image khol nahi paya") from e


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
    canon_topic = _canonical_topic(topic)
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 10:
        raise ValueError("count 1..10 integer hona chahiye")
    hist = _normalize_history(history)
    seeds = QUERY_SEEDS[channel]
    # Deterministic seed from canonical topic
    digest = hashlib.sha256((channel + canon_topic).encode()).hexdigest()
    start = int(digest[:4], 16)
    # Build a shuffled seed order (deterministic, no repeats until exhausted)
    seed_order = list(range(len(seeds)))
    # Fisher-Yates with digest-derived randomness
    for i in range(len(seed_order) - 1, 0, -1):
        j = (start + i) % (i + 1)
        seed_order[i], seed_order[j] = seed_order[j], seed_order[i]
    queries = []
    for i in range(count):
        seed_idx = seed_order[i % len(seed_order)]
        # If we loop past all seeds, add a suffix to avoid exact repetition
        suffix = "" if i < len(seed_order) else f" (variant {i // len(seed_order) + 1})"
        queries.append(f"{canon_topic} {seeds[seed_idx]}{suffix}")
    return {"channel": channel, "topic": canon_topic, "queries": queries,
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
        # Strict int dims
        try:
            width = _strict_int_positive(v.get("width"), "width")
            height = _strict_int_positive(v.get("height"), "height")
        except (TypeError, ValueError):
            continue
        size = None
        if v.get("size") is not None:
            try:
                size = _strict_int_positive(v.get("size"), "size")
            except (TypeError, ValueError):
                continue
            if size > max_bytes:
                continue
        # Reject tiny dimensions (< 100px either side)
        if width < 100 or height < 100:
            continue
        cands.append({"variant": str(name), "url": url, "width": width,
                      "height": height, "size": size})
    if not cands:
        return None
    cands.sort(key=lambda c: _variant_rank(
        c["width"], c["height"], c["size"], c["variant"]))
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
        try:
            width = _strict_int_positive(f.get("width"), "width")
            height = _strict_int_positive(f.get("height"), "height")
        except (TypeError, ValueError):
            continue
        size = None
        if f.get("size") is not None:
            try:
                size = _strict_int_positive(f.get("size"), "size")
            except (TypeError, ValueError):
                continue
            if size > max_bytes:
                continue
        if width < 100 or height < 100:
            continue
        cands.append({"url": link, "width": width, "height": height,
                      "size": size})
    if not cands:
        return None
    cands.sort(key=lambda f: _variant_rank(
        f["width"], f["height"], f["size"], f["url"]))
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
    if len(clips) > 1000:
        raise ValueError("clips 1000 se zyada nahi ho sakte")
    hist = _normalize_history(history)
    # Canonicalize history entries too
    seen = set()
    for h in hist:
        canon = _canonical_url_key(h)
        if canon:
            seen.add(canon)
    out = []
    for c in clips:
        if not isinstance(c, dict):
            continue
        raw_key = c.get("url") or c.get("page")
        if not isinstance(raw_key, str) or not raw_key.strip():
            continue
        key = _canonical_url_key(raw_key)
        if not key:
            continue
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
    caption = _scrub_for_render(caption, 60, empty_ok=True, name="caption")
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
    url_label = _scrub_for_render(url_label, 50, empty_ok=True, name="url_label")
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
        title = _scrub_for_render(title, 200, name="title")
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
    1. Pixabay/Pexels asal clip (plan ki har query, dedup ke saath);
       clip tabhi accept hoga jab source+credit+width/height sab ho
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
            # STRICT: source + credit + width/height required
            src = clip.get("source", "")
            if not isinstance(src, str) or not src.strip():
                _append_wajah(wajah, f"{url[:60]}...: source missing — skip")
                continue
            cred = clip.get("credit", "")
            if not isinstance(cred, str) or not cred.strip():
                _append_wajah(wajah, f"{url[:60]}...: credit missing — skip")
                continue
            try:
                w = _strict_int_positive(clip.get("width"), "width")
                h = _strict_int_positive(clip.get("height"), "height")
            except (TypeError, ValueError) as e:
                _append_wajah(wajah, f"{url[:60]}...: {e} — skip")
                continue
            clip["width"] = w
            clip["height"] = h
            if clip.get("size") is not None:
                try:
                    clip["size"] = _strict_int_positive(clip["size"], "size")
                except (TypeError, ValueError) as e:
                    _append_wajah(wajah, f"{url[:60]}...: {e} — skip")
                    continue
            if "variant" in clip and not isinstance(clip["variant"], str):
                del clip["variant"]
            clip["source"] = _scrub_cap(src, 100)
            page = clip.get("page", "")
            clip["page"] = page if _valid_https_url(page) else ""
            clip["credit"] = _scrub_cap(cred, 200)
            candidates.append(clip)
        if len(candidates) > 1000:
            # dedup_clips >1000 par ValueError deta hai; resolve kabhi
            # crash na kare, pehle 1000 jaancho aur wajah likho
            _append_wajah(wajah, "1000 se zyada candidate — pehle 1000 jaanche")
            candidates = candidates[:1000]
        clips = dedup_clips(candidates, history=hist)
        if clips:
            top = clips[0]
            return {"kind": "clip", "source": top.get("source"),
                    "url": top["url"], "credit": top.get("credit", ""),
                    "query": query, "clip": top, "wajah": wajah}
        for e in error_strings:
            _append_wajah(wajah, e)
    slug = hashlib.sha256((channel + topic).encode()).hexdigest()[:8]
    if screenshot and channel != "ramtech":
        _append_wajah(wajah, "screenshot sirf ramtech mockup ke liye hai — "
                             "is channel par fallback card lagega")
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
