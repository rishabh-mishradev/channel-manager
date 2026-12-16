# Mercury Defect-4 gate — gen_images.py + thumbnail_engine.py (15 Dec 2026)

Status: APPLY-READY DRAFT ONLY. Asal pipeline mein apply nahi hua (apply worker alag chal raha hai). Posting locks band, kuch post/deploy/push nahi hua.

Mercury tokens: pehla round 24,580 + corrected round 35,542 = 60,122.
Pehla draft independent probe mein fail hua: noncanonical IP 0177.0.0.1 block nahi, control prompt clean hokar route tak gaya, error mein secret scrub nahi, failure par pre-existing out/.route delete. Corrected round mein chaaro band.
Muse verification (isolated /tmp copy, asal real_photo_rules/brand_bible/safe_zones ke saath, stub route, koi social/posting nahi): probe 30/31 PASS — ek FAIL probe ki galti thi (channel 'framewala' asal mein 'editing' hai; editing render PASS). Extra: snap/ramtech/editing variant C bg ke saath 1280x720 PASS, corrupt bg loud ValueError, symlink out atomic replace se target file preserve. Long title loud fail, C bina bg loud fail, contrast/safe-zone enforce, secret scrub, failure par purani cache preserve, 401 substring se route permanent nahi.
Agla gap: reel_factory.py + song_video.py full gate (loud-block drafts pehle hain, poori file gate baaki).

## Mercury corrected draft

```python
# FILE: pipeline/gen_images.py
"""Free image generation router — no card, no paisa.

Hardened version. Preserves public interface:
cloudflare/zhipu/ovh/pollinations/generate/scene_prompt/
PHOTO_QUALITY_ROUTES/ROUTES/PHOTO_STYLE.
"""
import base64
import json
import math
import os
import re
import secrets
import shutil
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import ipaddress

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from real_photo_rules import (
    REAL_LIFE_STYLE,
    ensure_real_photo_prompt,
    validate_real_photo_prompt,
)

MAX_JSON_BYTES = 16 * 1024 * 1024
MAX_IMAGE_BYTES = 25 * 1024 * 1024
MIN_IMAGE_BYTES = 5000
MAX_PROMPT_LEN = 2000
MIN_DIM = 64
MAX_DIM = 4096
MAX_RETRY = 90
DEFAULT_THROTTLE = 46.0

_last_pollinations = 0.0
_dead_routes = set()
_opener = None


class _ConfigError(RuntimeError):
    """Missing or invalid configuration; treated as permanent route failure."""


def _reject_control(prompt):
    for ch in prompt:
        o = ord(ch)
        if o < 32 or o == 127:
            raise ValueError("prompt contains control characters")
    return prompt


def _validate_common(prompt, w, h, seed):
    if isinstance(prompt, bool) or not isinstance(prompt, str):
        raise TypeError("prompt must be str")
    _reject_control(prompt)
    if not prompt.strip():
        raise ValueError("prompt must not be blank")
    if len(prompt) > MAX_PROMPT_LEN:
        raise ValueError(f"prompt too long ({len(prompt)} > {MAX_PROMPT_LEN})")
    if isinstance(w, bool) or not isinstance(w, int):
        raise TypeError("w must be int")
    if isinstance(h, bool) or not isinstance(h, int):
        raise TypeError("h must be int")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise TypeError("seed must be int")
    if not (MIN_DIM <= w <= MAX_DIM) or not (MIN_DIM <= h <= MAX_DIM):
        raise ValueError(f"w/h must be within {MIN_DIM}-{MAX_DIM}")
    return prompt


def _blocked_ip(ip):
    for attr in (
        "is_private",
        "is_loopback",
        "is_link_local",
        "is_reserved",
        "is_multicast",
        "is_unspecified",
        "is_testnet",
    ):
        if getattr(ip, attr, False):
            return True
    return False


def _host_blocked(host):
    h = host.lower().rstrip(".")
    if not h:
        return True
    if h in ("localhost", "localhost.localdomain") or h.endswith(".localhost"):
        return True

    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        pass
    else:
        return _blocked_ip(ip)

    # Noncanonical numeric forms: all are treated as disallowed.
    if re.fullmatch(r"[0-9]+", h):
        return True
    if re.fullmatch(r"0[xX][0-9a-fA-F]+", h):
        return True
    if re.fullmatch(
        r"(?:0[xX][0-9a-fA-F]{1,2}|[0-9]{1,3})"
        r"(?:\.(?:0[xX][0-9a-fA-F]{1,2}|[0-9]{1,3})){1,3}",
        h,
    ):
        return True
    if re.fullmatch(r"[0-9.]+", h):
        return True
    return False


def _verify_url(url_str):
    try:
        parts = urllib.parse.urlsplit(url_str)
    except Exception as exc:
        raise ValueError("malformed URL") from exc
    if parts.scheme != "https":
        raise ValueError("URL must be https")
    if parts.username is not None or parts.password is not None:
        raise ValueError("URL userinfo not allowed")
    host = parts.hostname
    if not host:
        raise ValueError("URL has no host")
    if _host_blocked(host):
        raise ValueError("URL host is blocked/private")
    return parts


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new_req = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_req is not None:
            _verify_url(new_req.full_url)
        return new_req


def _opener_build():
    global _opener
    if _opener is None:
        _opener = urllib.request.build_opener(_SafeRedirectHandler())
    return _opener


def _read_limited(resp, limit):
    chunks = []
    total = 0
    while True:
        want = min(65536, limit - total + 1)
        chunk = resp.read(want)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise ValueError("response too large")
        chunks.append(chunk)
    return b"".join(chunks)


def _urlopen(url, data=None, headers=None, timeout=180, max_bytes=MAX_JSON_BYTES):
    _verify_url(url)
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with _opener_build().open(req, timeout=timeout) as resp:
        return _read_limited(resp, max_bytes)


def _post(url, payload, headers=None, timeout=180, max_bytes=MAX_JSON_BYTES):
    if not isinstance(payload, dict):
        raise TypeError("payload must be dict")
    body = json.dumps(payload).encode("utf-8")
    hdrs = {"Content-Type": "application/json", **(headers or {})}
    return _urlopen(url, data=body, headers=hdrs, timeout=timeout, max_bytes=max_bytes)


def _b64_strict(s):
    if not isinstance(s, str):
        raise TypeError("base64 value must be str")
    if not s:
        raise ValueError("empty base64")
    try:
        return base64.b64decode(s, validate=True)
    except Exception as exc:
        raise ValueError("invalid base64 image") from exc


def _is_image(data):
    if not isinstance(data, (bytes, bytearray)):
        return False
    return (
        data[:3] == b"\xff\xd8\xff"
        or data[:8] == b"\x89PNG\r\n\x1a\n"
        or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")
    )


def _check_image(data):
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("image data must be bytes")
    if len(data) < MIN_IMAGE_BYTES or len(data) > MAX_IMAGE_BYTES:
        raise ValueError(f"bad image size {len(data)}")
    if not _is_image(data):
        raise ValueError("unknown image format")


def _parse_json_object(data):
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("JSON response must be bytes")
    try:
        obj = json.loads(data.decode("utf-8"))
    except Exception as exc:
        raise ValueError("invalid JSON response") from exc
    if not isinstance(obj, dict):
        raise ValueError("JSON response must be object")
    return obj


def _multipart_form(fields):
    boundary = secrets.token_hex(16)
    while any(boundary in str(v) for _, v in fields):
        boundary = secrets.token_hex(16)
    parts = []
    for k, v in fields:
        if isinstance(v, str):
            v = v.replace("\r", " ").replace("\n", " ")
        parts.append(
            f"--{boundary}\r\n"
            f"Content-Disposition: form-data; name={k!r}\r\n"
            f"\r\n{v}\r\n"
        )
    parts.append(f"--{boundary}--\r\n")
    return "".join(parts).encode("utf-8"), boundary


def _retry_seconds(value, default=DEFAULT_THROTTLE):
    if value is None:
        return default
    try:
        v = float(str(value).strip())
    except (ValueError, TypeError):
        return default
    if not math.isfinite(v):
        return MAX_RETRY
    if v < 0:
        return 0.0
    return min(v, float(MAX_RETRY))


def _write_atomic(path, data):
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("atomic write requires bytes")
    d = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".mercury-", suffix=".tmp")
    clean_tmp = tmp
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)
        clean_tmp = None
    finally:
        if clean_tmp is not None:
            try:
                os.unlink(clean_tmp)
            except OSError:
                pass


def _scrub_secrets(text):
    if not isinstance(text, str):
        text = str(text)

    values = set()
    for key, value in os.environ.items():
        upper = key.upper()
        if any(token in upper for token in (
            "TOKEN", "KEY", "SECRET", "PASSWORD", "CREDENTIAL", "ACCOUNT_ID"
        )):
            if value:
                values.add(value)

    for value in sorted(values, key=len, reverse=True):
        text = text.replace(value, "[REDACTED]")

    text = re.sub(
        r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+",
        r"\1[REDACTED]",
        text,
    )
    text = re.sub(
        r"(?i)(api[_-]?key|access[_-]?token|auth[_-]?token|secret|password)=([^&\s]+)",
        r"\1=[REDACTED]",
        text,
    )
    return text


def _redact_exc(exc):
    return _scrub_secrets(str(exc) or exc.__class__.__name__)


def _backup_file(path):
    d = os.path.dirname(os.path.abspath(path)) or "."
    fd, bak = tempfile.mkstemp(dir=d, prefix=".mercury-bak-", suffix=".bak")
    with os.fdopen(fd, "wb") as bfh:
        with open(path, "rb") as src:
            shutil.copyfileobj(src, bfh)
    return bak


def _rollback_backups(backups):
    for path, bak in reversed(list(backups.items())):
        if bak is not None:
            try:
                if os.path.exists(bak):
                    os.replace(bak, path)
            except OSError:
                pass
        else:
            try:
                if os.path.exists(path):
                    os.unlink(path)
            except OSError:
                pass


def _replace_with_backup(path, data, backups):
    d = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".mercury-", suffix=".tmp")
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)

    existed = os.path.exists(path)
    bak = _backup_file(path) if existed else None

    try:
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        if bak is not None:
            try:
                os.unlink(bak)
            except OSError:
                pass
        _rollback_backups(backups)
        raise

    backups[path] = bak


def cloudflare(prompt, w=768, h=1344, seed=42):
    """Asal photo route: FLUX.2 klein-4b with safe multipart + fallback."""
    prompt = _validate_common(prompt, w, h, seed)
    acc = os.environ.get("CLOUDFLARE_ACCOUNT_ID") or os.environ.get("CF_ACCOUNT_ID")
    tok = os.environ.get("CLOUDFLARE_API_TOKEN") or os.environ.get("CF_API_TOKEN")
    if not acc or not tok:
        raise _ConfigError("cloudflare: credentials missing")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", acc):
        raise _ConfigError("cloudflare: invalid account id")
    base = f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/"
    auth = {"Authorization": f"Bearer {tok}"}

    # Primary: flux-2-klein-4b multipart
    try:
        body, boundary = _multipart_form(
            [("prompt", prompt), ("width", str(w)),
             ("height", str(h)), ("seed", str(seed))]
        )
        url = base + "@cf/black-forest-labs/flux-2-klein-4b"
        data = _urlopen(
            url,
            data=body,
            headers={
                "Authorization": f"Bearer {tok}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
            },
            max_bytes=MAX_JSON_BYTES,
        )
        obj = _parse_json_object(data)
        try:
            img_b64 = obj["result"]["image"]
        except (KeyError, TypeError) as exc:
            raise ValueError("CF response missing result.image") from exc
        img = _b64_strict(img_b64)
        _check_image(img)
        return img
    except Exception:
        # Fallback: flux-1-schnell (JSON)
        payload = {"prompt": prompt, "steps": 8, "seed": seed}
        try:
            data = _post(
                base + "@cf/black-forest-labs/flux-1-schnell",
                payload,
                headers=auth,
            )
            obj = _parse_json_object(data)
            img = _b64_strict(obj["result"]["image"])
            _check_image(img)
            return img
        except Exception as exc:
            raise RuntimeError("cloudflare: primary and fallback failed") from exc


def zhipu(prompt, w=768, h=1344, seed=42):
    prompt = _validate_common(prompt, w, h, seed)
    key = os.environ.get("ZHIPU_API_KEY")
    if not key:
        raise _ConfigError("zhipu: credentials missing")
    data = _post(
        "https://open.bigmodel.cn/api/paas/v4/images/generations",
        {"model": "cogview-3-flash", "prompt": prompt, "size": f"{w}x{h}"},
        headers={"Authorization": f"Bearer {key}"},
    )
    obj = _parse_json_object(data)
    try:
        url = obj["data"][0]["url"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError("zhipu: unexpected JSON shape") from exc
    if not isinstance(url, str):
        raise ValueError("zhipu: image URL must be str")
    _verify_url(url)
    img = _urlopen(url, timeout=120, max_bytes=MAX_IMAGE_BYTES)
    _check_image(img)
    return img


def ovh(prompt, w=1024, h=1536, seed=42):
    prompt = _validate_common(prompt, w, h, seed)
    data = _post(
        "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1/images/generations",
        {"model": "stable-diffusion-xl-base-v10", "prompt": prompt,
         "n": 1, "size": "1024x1536"},
    )
    obj = _parse_json_object(data)
    try:
        item = obj["data"][0]
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError("ovh: unexpected JSON shape") from exc
    if not isinstance(item, dict):
        raise ValueError("ovh: data item must be object")
    if item.get("b64_json"):
        img = _b64_strict(item["b64_json"])
        _check_image(img)
        return img
    url = item.get("url")
    if not isinstance(url, str):
        raise ValueError("ovh: no b64_json or url")
    _verify_url(url)
    img = _urlopen(url, timeout=120, max_bytes=MAX_IMAGE_BYTES)
    _check_image(img)
    return img


def pollinations(prompt, w=768, h=1344, seed=42):
    global _last_pollinations
    prompt = _validate_common(prompt, w, h, seed)
    quote = urllib.parse.quote(prompt, safe="")
    url = (
        "https://image.pollinations.ai/prompt/" + quote
        + f"?width={w}&height={h}&seed={seed}&model=flux"
    )
    for attempt in range(2):
        wait = DEFAULT_THROTTLE - (time.time() - _last_pollinations)
        if wait > 0:
            time.sleep(wait)
        try:
            data = _urlopen(
                url,
                data=None,
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=180,
                max_bytes=MAX_IMAGE_BYTES,
            )
            _check_image(data)
            _last_pollinations = time.time()
            return data
        except urllib.error.HTTPError as exc:
            _last_pollinations = time.time()
            if exc.code == 402 and attempt == 0:
                retry = exc.headers.get("Retry-After") if exc.headers else None
                secs = _retry_seconds(retry)
                time.sleep(min(secs, float(MAX_RETRY)))
                _last_pollinations = 0.0
                continue
            raise
        except Exception:
            # non-HTTP errors are not temporary pacing failures
            raise


def _is_permanent(exc):
    if isinstance(exc, _ConfigError):
        return True
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code in (401, 402, 403)
    return False


PHOTO_QUALITY_ROUTES = {"cloudflare", "zhipu"}


def generate(prompt, out_path, seed=42):
    """Try each free route in order; save first success. Returns route name."""
    if isinstance(prompt, bool) or not isinstance(prompt, str):
        raise TypeError("prompt must be str")
    if not prompt.strip():
        raise ValueError("prompt must not be blank")
    _reject_control(prompt)
    if isinstance(out_path, bool) or not isinstance(out_path, str):
        raise TypeError("out_path must be str")
    if not out_path.strip():
        raise ValueError("out_path must not be blank")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise TypeError("seed must be int")

    prompt = ensure_real_photo_prompt(prompt)
    _reject_control(prompt)

    errors = []
    backups = {}
    route_path = out_path + ".route"

    for name, fn in ROUTES:
        if name in _dead_routes:
            errors.append(f"{name}: skipped (permanent failure this run)")
            continue

        try:
            data = fn(prompt, seed=seed)
            _check_image(data)
            _replace_with_backup(out_path, data, backups)
            _replace_with_backup(route_path, name.encode("utf-8"), backups)
        except Exception as exc:
            _rollback_backups(backups)
            errors.append(f"{name}: {_redact_exc(exc)}")
            if _is_permanent(exc):
                _dead_routes.add(name)
            continue

        for bak in backups.values():
            if bak is not None:
                try:
                    os.unlink(bak)
                except OSError:
                    pass
        return name

    raise RuntimeError("all routes failed: " + " | ".join(errors))


ROUTES = [("cloudflare", cloudflare), ("zhipu", zhipu),
          ("pollinations", pollinations), ("ovh-sdxl", ovh)]

PHOTO_STYLE = REAL_LIFE_STYLE


def scene_prompt(line_scene):
    if isinstance(line_scene, bool) or not isinstance(line_scene, str):
        raise TypeError("scene_prompt requires str")
    if not line_scene.strip():
        raise ValueError("scene_prompt must not be blank")
    _reject_control(line_scene)
    return ensure_real_photo_prompt(line_scene)


if __name__ == "__main__":
    print(generate(scene_prompt(sys.argv[1]), sys.argv[2],
                   seed=int(sys.argv[3]) if len(sys.argv) > 3 else 42))
```

```python
# FILE: pipeline/thumbnail_engine.py
"""#23 Thumbnail engine — hardened HTML + Pillow PNG generation."""
import html
import os
import re
import shutil
import tempfile
import textwrap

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

    # Auto-fit: exact fit required, never silent truncation.
    lines = []
    widest = 0
    size = 104
    font = None
    while True:
        font = ImageFont.truetype(fp, size) if fp else ImageFont.load_default()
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

    badge_font = ImageFont.truetype(fp, 34) if fp else ImageFont.load_default()
    badge_w = d.textlength(b["name"], font=badge_font) + 48
    d.rounded_rectangle([60, 56, 60 + badge_w, 116], radius=30, fill=accent)
    d.text((84, 86), b["name"], font=badge_font,
           fill=(17, 17, 17) if variant != "B" else (255, 255, 255), anchor="lm")

    y = 170
    for line in lines:
        d.text((62, y), line, font=font, fill=text_c,
               stroke_width=2, stroke_fill=(0, 0, 0))
        y += int(size * 1.12)

    cta_font = ImageFont.truetype(fp, 42) if fp else ImageFont.load_default()
    d.text((62, 620), b["cta"], font=cta_font,
           fill=accent if variant != "B" else (17, 17, 17))

    title_box = (60, 170, 740, min(430, y - 170))

    ratio = contrast_ratio(text_c, bg)
    if ratio < MIN_CONTRAST:
        raise ValueError(f"text/background contrast too low: {ratio}")

    if not check_box(title_box, "thumb"):
        raise ValueError("title box intersects safe zone")

    _save_png_atomic(img, out_png)

    return {"path": out_png, "variant": variant, "size": _TS,
            "font": fp, "font_size": size, "lines": lines,
            "contrast_text_bg": ratio,
            "safe_zone": check_box(title_box, "thumb"),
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
```

TEST NOTES:
- gen_images now rejects control characters in `generate`, `scene_prompt`, and every route before `ensure_real_photo_prompt`/route dispatch.
- Host blocking covers `localhost`, trailing-dot localhost/private, canonical private/reserved/loopback IPs, leading-zero IPv4, decimal integer IPs, hex IPs, octal/short dotted numeric forms, and IPv4/IPv6 special ranges.
- All collected/raised error strings are scrubbed for env secrets/tokens/keys/account IDs plus `Bearer`/`api_key=`-style token patterns.
- `generate` no longer deletes pre-existing `out_path`/`.route`. Writes use staged temp files plus backups; on any failure, prior cache is restored and only files created by this attempt are removed.
- Thumbnail `ab_variants` stages PNG/HTML into temp files and commits final files transactionally; failures never delete pre-existing outputs, and partial temp files are cleaned.
- Long titles loud-fail instead of truncating; variant C without `bg_image` raises; contrast < 4.5 and safe-zone violations raise.
- No real network is used in tests.
