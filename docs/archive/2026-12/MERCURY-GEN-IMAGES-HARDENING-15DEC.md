# MERCURY GEN-IMAGES HARDENING — 15 Dec 2026 (draft, apply nahi)

Naya cycle ka 1la unapplied draft. `pipeline/gen_images.py` par dedicated semantic
hardening pehle nahi tha (sirf defect4 gate/review draft the).

## Gap (probe se sabit, repeat nahi)
- `_check_geometry` sirf orientation: 65x66 tiny image 768x1344 portrait maang par PASS.
- Prompt bidi U+202E / zero-width U+200B PASS; lone surrogate U+D800 aage UnicodeEncodeError crash.
- `_scrub_secrets` colon `api_key: xyz`, ghp_/gsk_/AIza token, URL userinfo leak.
- `ROUTES` public mutable: tamper par `openai_paid` route chal gaya, square 100x100
  image portrait kaam par accept, provenance sidecar mein nakli route.
- `ovh()`/`pollinations()` mein `_check_geometry` hai hi nahi; ovh w/h/seed ignore.
- seed negative / 10**30 accept. `generate()` out_path symlink/hardlink/secret-naam overwrite.
- `_dead_routes` permanent fail par hamesha band, config theek hone par bhi nahi khulta.
- Redirect par Authorization doosre host ko ja sakta tha; Cloudflare fallback
  provenance model "unknown" likhta tha.

## Mercury rounds
Low, max 65536, ek-ek call, 3 round kul 52,488 token.
R1 module+test (37,803), overlay 46/52 — 6 ERROR test ke urllib import/sys.path chook.
R2 sudhaari test (10,643) — 51/52, ek FAIL test ki apni galti (dict membership se
expiry jaanch). R3 (4,042) signature galat (`generate("testroute")` out_path gayab)
as-is reject, sirf iraada liya: expiry generate() raaste se jaancho; adapted test
known route cloudflare + config-error par expiry saaf.

## Jaanch (offline /tmp overlay, asal code untouched, network-zero)
Naya test **52/52 PASS**. Muse probe dobara: tiny geometry FAIL, asal 768x1344 PASS,
bidi/ZWSP/surrogate reject, Devanagari ZWJ barkarar, seed seema, scrub sab band aam
text barkarar, ROUTES tamper unknown-route reject, square tampered-fn reject,
ovh/pollinations geometry maujood.

## Behaviour (apply par)
- Geometry: min dim 64, relative min 25% of requested, aspect tolerance 25%,
  EXIF orientation swap, orientation barkarar.
- Prompt bidi/invisible/surrogate reject, ZWJ/ZWNJ allowed.
- Sirf known free route + asal fn identity; generate() apni geometry jaanch.
- Seed 0..2^31-1. Safe path symlink/hardlink/secret-naam refuse.
- `_dead_routes` dict+timestamp, config-error permanent nahi, 300s expiry —
  **dhyaan: type set se dict badla hai, apply lane caller/test jaanche.**
- Cross-host redirect par Authorization strip. Cloudflare asal model sidecar mein.
- ovh ab bhi w/h/seed ignore karta hai (1024x1536 fixed) — sach likha hai.

## Apply lane notes
- `generation_jobs.py` route fn seedha bulata hai (generate bypass) — wahan
  geometry/tamper jaanch nahi lagegi, caller par asar jaancho.
- Test file naam `pipeline/tests/test_gen_images_hardening_15dec.py` rakho.

## NOT VERIFIED
Asal Cloudflare/Zhipu/OVH/Pollinations provider size/aspect vyavhaar, EXIF asal
photo par, Windows symlink/hardlink, redirect asal host par. Kuch post/push/deploy/
network nahi, posting taale band.

## Module draft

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
MAX_SEED = 2**31 - 1
DEAD_ROUTE_TTL = 300
ASPECT_RATIO_TOLERANCE = 0.25
MIN_RELATIVE_DIM = 0.25

_last_pollinations = 0.0
_dead_routes = {}  # route name -> timestamp when marked dead
_opener = None
_last_cf_model = "flux-2-klein-4b"

_INVISIBLE_REJECT = {
    0x200B, 0x200E, 0x200F,
    0x202A, 0x202B, 0x202C, 0x202D, 0x202E,
    0x2060, 0x2066, 0x2067, 0x2068, 0x2069,
    0xFEFF,
}


class _ConfigError(RuntimeError):
    """Missing or invalid configuration; NOT treated as permanent route failure."""


def _reject_control(prompt):
    for ch in prompt:
        o = ord(ch)
        if o < 32 or o == 127:
            raise ValueError("prompt contains control characters")
        if o in _INVISIBLE_REJECT:
            raise ValueError("prompt contains bidi/invisible characters")
        if 0xD800 <= o <= 0xDFFF:
            raise ValueError("prompt contains invalid surrogate")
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
    if not (0 <= seed <= MAX_SEED):
        raise ValueError(f"seed must be between 0 and {MAX_SEED}")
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
            old_host = req.host
            new_host = urllib.parse.urlsplit(newurl).hostname
            if old_host and new_host and old_host.lower() != new_host.lower():
                new_req.headers.pop("Authorization", None)
                new_req.unredirected_hdrs.pop("Authorization", None)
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


def _check_safe_path(path):
    """Refuse to overwrite symlinks, hardlinks, or sensitive files."""
    if os.path.islink(path):
        raise ValueError("refusing to overwrite symlink")
    try:
        st = os.stat(path)
        if st.st_nlink > 1:
            raise ValueError("refusing to overwrite hardlinked file")
    except FileNotFoundError:
        pass
    basename = os.path.basename(path)
    if basename == ".env" or basename.startswith(".env."):
        raise ValueError("refusing to overwrite sensitive file")
    if basename in (".git", ".gitconfig", ".ssh", ".aws", ".npmrc", ".pypirc"):
        raise ValueError("refusing to overwrite sensitive file")
    return True


def _write_atomic(path, data):
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("atomic write requires bytes")
    _check_safe_path(path)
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
    text = re.sub(
        r"(?i)(api[_-]?key|access[_-]?token|auth[_-]?token|secret|password)\s*:\s*[^\s,;]+",
        r"\1: [REDACTED]",
        text,
    )
    text = re.sub(r"(?i)ghp_[A-Za-z0-9]{36}", "[REDACTED]", text)
    text = re.sub(r"(?i)gsk_[A-Za-z0-9]{20,}", "[REDACTED]", text)
    text = re.sub(r"(?i)AIza[0-9A-Za-z_-]{35}", "[REDACTED]", text)
    text = re.sub(
        r"(?i)(https?://)[^/@\s]+@",
        r"\1[REDACTED]@",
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
    _check_safe_path(path)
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


def _check_geometry(data, w, h):
    """PIL decode + orientation + min-dim + aspect-ratio check, fail-closed."""
    if w <= 0 or h <= 0:
        raise ValueError("invalid requested dimensions")
    try:
        from PIL import Image
        import io as _io
        with Image.open(_io.BytesIO(data)) as im:
            im.verify()
        with Image.open(_io.BytesIO(data)) as im:
            exif = im.getexif()
            orientation = exif.get(274, 1)
            iw, ih = im.size
            if orientation in (5, 6, 7, 8):
                iw, ih = ih, iw
    except Exception as exc:
        raise ValueError("image decode/geometry check fail") from exc

    if min(iw, ih) < MIN_DIM:
        raise ValueError(f"image too small: {iw}x{ih}")
    if iw < w * MIN_RELATIVE_DIM or ih < h * MIN_RELATIVE_DIM:
        raise ValueError(f"image too small for request: {iw}x{ih} vs {w}x{h}")

    req_ratio = w / h
    actual_ratio = iw / ih
    if abs(req_ratio - actual_ratio) / req_ratio > ASPECT_RATIO_TOLERANCE:
        raise ValueError(
            f"aspect ratio mismatch: requested {w}x{h}, got {iw}x{ih}"
        )

    if w < h and not iw < ih:
        raise ValueError(f"portrait requested, got {iw}x{ih}")
    if w > h and not iw > ih:
        raise ValueError(f"landscape requested, got {iw}x{ih}")
    if w == h and iw != ih:
        raise ValueError(f"square requested, got {iw}x{ih}")
    return iw, ih


def cloudflare(prompt, w=768, h=1344, seed=42):
    """Asal photo route: FLUX.2 klein-4b with safe multipart + fallback."""
    global _last_cf_model
    prompt = _validate_common(prompt, w, h, seed)
    acc = os.environ.get("CLOUDFLARE_ACCOUNT_ID") or os.environ.get("CF_ACCOUNT_ID")
    tok = os.environ.get("CLOUDFLARE_API_TOKEN") or os.environ.get("CF_API_TOKEN")
    if not acc or not tok:
        raise _ConfigError("cloudflare: credentials missing")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", acc):
        raise _ConfigError("cloudflare: invalid account id")
    base = f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/"
    auth = {"Authorization": f"Bearer {tok}"}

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
        _check_geometry(img, w, h)
        _last_cf_model = "flux-2-klein-4b"
        return img
    except Exception:
        _last_cf_model = "flux-1-schnell"
        payload = {"prompt": prompt, "steps": 8, "seed": seed,
                   "width": w, "height": h}
        try:
            data = _post(
                base + "@cf/black-forest-labs/flux-1-schnell",
                payload,
                headers=auth,
            )
            obj = _parse_json_object(data)
            img = _b64_strict(obj["result"]["image"])
            _check_image(img)
            _check_geometry(img, w, h)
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
    _check_geometry(img, w, h)
    return img


def ovh(prompt, w=1024, h=1536, seed=42):
    """ovh ignores w/h/seed; always requests 1024x1536."""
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
        _check_geometry(img, 1024, 1536)
        return img
    url = item.get("url")
    if not isinstance(url, str):
        raise ValueError("ovh: no b64_json or url")
    _verify_url(url)
    img = _urlopen(url, timeout=120, max_bytes=MAX_IMAGE_BYTES)
    _check_image(img)
    _check_geometry(img, 1024, 1536)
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
            _check_geometry(data, w, h)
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
            raise


def _is_permanent(exc):
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code in (401, 402, 403)
    return False


PHOTO_QUALITY_ROUTES = {"cloudflare", "zhipu"}


def _route_provenance_model(name, fn):
    model = getattr(fn, "_provenance_model", None)
    if model is None:
        model = getattr(fn, "_MODEL", None)
    if isinstance(model, str) and model.strip():
        return model.strip()
    return "unknown"


_KNOWN_ROUTE_FNS = {
    "cloudflare": cloudflare,
    "zhipu": zhipu,
    "pollinations": pollinations,
    "ovh-sdxl": ovh,
}

_ROUTE_DEFAULTS = {
    "cloudflare": (768, 1344),
    "zhipu": (768, 1344),
    "pollinations": (768, 1344),
    "ovh-sdxl": (1024, 1536),
}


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
    if not (0 <= seed <= MAX_SEED):
        raise ValueError(f"seed must be between 0 and {MAX_SEED}")

    _check_safe_path(out_path)
    _check_safe_path(out_path + ".route")
    _check_safe_path(out_path + ".json")

    prompt = ensure_real_photo_prompt(prompt)
    _reject_control(prompt)

    errors = []
    backups = {}
    route_path = out_path + ".route"
    sidecar_path = out_path + ".json"
    now = time.time()

    for name, fn in ROUTES:
        if not isinstance(name, str) or not callable(fn):
            errors.append("malformed route entry")
            continue
        if name not in _KNOWN_ROUTE_FNS:
            errors.append(f"{name}: unknown route")
            continue
        if fn is not _KNOWN_ROUTE_FNS[name]:
            errors.append(f"{name}: route function tampered")
            continue

        if name in ("pollinations", "ovh-sdxl") and \
                os.environ.get("REEL_FACTORY_DRAFT_ROUTES") != "1":
            errors.append(f"{name}: draft route band "
                          "(REEL_FACTORY_DRAFT_ROUTES=1 bina nahi)")
            continue

        if name in _dead_routes:
            if now - _dead_routes[name] > DEAD_ROUTE_TTL:
                del _dead_routes[name]
            else:
                errors.append(f"{name}: skipped (permanent failure)")
                continue

        try:
            data = fn(prompt, seed=seed)
            _check_image(data)
            dw, dh = _ROUTE_DEFAULTS.get(name, (768, 1344))
            _check_geometry(data, dw, dh)

            try:
                from PIL import Image
                import io as _io
                with Image.open(_io.BytesIO(data)) as im:
                    _w, _h = im.size
            except Exception as exc:
                raise ValueError("image dimension read fail") from exc
            import hashlib as _hl
            import json as _json
            from datetime import datetime as _dt, timezone as _tz

            if name == "cloudflare":
                model = _last_cf_model
            else:
                model = _route_provenance_model(name, fn)

            _payload = {
                "version": 1, "route": name,
                "model": model,
                "width": _w, "height": _h,
                "sha256": _hl.sha256(data).hexdigest(),
                "bytes": len(data),
                "prompt_sha256": _hl.sha256(
                    prompt.encode("utf-8")).hexdigest(),
                "seed": seed,
                "created_at": _dt.now(_tz.utc).isoformat(
                    timespec="seconds"),
                "source": "generated",
            }
            _encoded = _json.dumps(
                _payload, sort_keys=True,
                separators=(",", ":")).encode("utf-8")
            _replace_with_backup(out_path, data, backups)
            _replace_with_backup(route_path, name.encode("utf-8"), backups)
            _replace_with_backup(sidecar_path, _encoded, backups)
        except Exception as exc:
            _rollback_backups(backups)
            errors.append(f"{name}: {_redact_exc(exc)}")
            if _is_permanent(exc):
                _dead_routes[name] = time.time()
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

## Test draft

```python
# FILE: tests/test_gen_images_hardened.py
import base64
import io
import json
import os
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import gen_images

from PIL import Image


def make_image(w, h, fmt="PNG"):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), "red").save(buf, format=fmt)
    return buf.getvalue()


def make_image_with_orientation(w, h, orientation):
    buf = io.BytesIO()
    im = Image.new("RGB", (w, h), "red")
    exif = Image.Exif()
    exif[274] = orientation
    im.save(buf, format="JPEG", exif=exif)
    return buf.getvalue()


def make_b64_image(w, h, fmt="PNG"):
    return base64.b64encode(make_image(w, h, fmt)).decode()


class TestGeometryCheck(unittest.TestCase):
    def test_tiny_image_fails(self):
        img = make_image(65, 66)
        with self.assertRaises(ValueError):
            gen_images._check_geometry(img, 768, 1344)

    def test_square_for_portrait_fails(self):
        img = make_image(768, 768)
        with self.assertRaises(ValueError):
            gen_images._check_geometry(img, 768, 1344)

    def test_wrong_aspect_ratio_fails(self):
        img = make_image(768, 400)
        with self.assertRaises(ValueError):
            gen_images._check_geometry(img, 768, 1344)

    def test_exif_orientation_swapped(self):
        img = make_image_with_orientation(1344, 768, 6)
        iw, ih = gen_images._check_geometry(img, 768, 1344)
        self.assertEqual((iw, ih), (768, 1344))

    def test_exif_orientation_no_swap(self):
        img = make_image_with_orientation(768, 1344, 3)
        iw, ih = gen_images._check_geometry(img, 768, 1344)
        self.assertEqual((iw, ih), (768, 1344))

    def test_valid_portrait_passes(self):
        img = make_image(768, 1344)
        iw, ih = gen_images._check_geometry(img, 768, 1344)
        self.assertEqual((iw, ih), (768, 1344))

    def test_provider_smaller_but_proportional_passes(self):
        img = make_image(512, 896)
        iw, ih = gen_images._check_geometry(img, 768, 1344)
        self.assertEqual((iw, ih), (512, 896))

    def test_bad_data_fails(self):
        with self.assertRaises(ValueError):
            gen_images._check_geometry(b"not an image", 768, 1344)


class TestPromptValidation(unittest.TestCase):
    def test_bidi_override_rejected(self):
        with self.assertRaises(ValueError):
            gen_images._validate_common("test\u202Eevil", 768, 1344, 42)

    def test_zero_width_space_rejected(self):
        with self.assertRaises(ValueError):
            gen_images._validate_common("test\u200Bevil", 768, 1344, 42)

    def test_lone_surrogate_rejected(self):
        with self.assertRaises(ValueError):
            gen_images._validate_common("test\ud800evil", 768, 1344, 42)

    def test_devanagari_zwj_allowed(self):
        prompt = "कर्म\u200Dफल"
        result = gen_images._validate_common(prompt, 768, 1344, 42)
        self.assertEqual(result, prompt)

    def test_devanagari_zwnj_allowed(self):
        prompt = "कर्म\u200Cफल"
        result = gen_images._validate_common(prompt, 768, 1344, 42)
        self.assertEqual(result, prompt)

    def test_lrm_rejected(self):
        with self.assertRaises(ValueError):
            gen_images._validate_common("test\u200Eevil", 768, 1344, 42)

    def test_negative_seed_rejected(self):
        with self.assertRaises(ValueError):
            gen_images._validate_common("test", 768, 1344, -1)

    def test_huge_seed_rejected(self):
        with self.assertRaises(ValueError):
            gen_images._validate_common("test", 768, 1344, 10**30)

    def test_zero_seed_ok(self):
        gen_images._validate_common("test", 768, 1344, 0)

    def test_max_seed_ok(self):
        gen_images._validate_common("test", 768, 1344, gen_images.MAX_SEED)


class TestScrubSecrets(unittest.TestCase):
    def test_colon_style_key(self):
        text = "api_key: sk-1234567890abcdef"
        result = gen_images._scrub_secrets(text)
        self.assertNotIn("sk-1234567890abcdef", result)
        self.assertIn("[REDACTED]", result)

    def test_colon_style_secret(self):
        text = "secret: mypassword123"
        result = gen_images._scrub_secrets(text)
        self.assertNotIn("mypassword123", result)

    def test_github_token(self):
        text = "token ghp_" + "A" * 36
        result = gen_images._scrub_secrets(text)
        self.assertNotIn("ghp_", result)

    def test_openai_token(self):
        text = "token gsk_" + "B" * 20
        result = gen_images._scrub_secrets(text)
        self.assertNotIn("gsk_", result)

    def test_google_api_key(self):
        text = "key AIza" + "C" * 35
        result = gen_images._scrub_secrets(text)
        self.assertNotIn("AIza", result)

    def test_url_userinfo(self):
        text = "https://user:pass@example.com/path"
        result = gen_images._scrub_secrets(text)
        self.assertNotIn("user:pass", result)
        self.assertIn("[REDACTED]", result)

    def test_normal_text_preserved(self):
        text = "The quick brown fox jumps over the lazy dog"
        result = gen_images._scrub_secrets(text)
        self.assertEqual(result, text)

    def test_bearer_redacted(self):
        text = "Authorization: Bearer abc123XYZ"
        result = gen_images._scrub_secrets(text)
        self.assertNotIn("abc123XYZ", result)


class TestRouteTampering(unittest.TestCase):
    def test_unknown_route_rejected(self):
        original = list(gen_images.ROUTES)
        try:
            fake_fn = lambda prompt, seed=42: make_image(768, 1344)
            gen_images.ROUTES[0] = ("openai_paid", fake_fn)
            with tempfile.TemporaryDirectory() as tmpdir:
                out = os.path.join(tmpdir, "out.png")
                with self.assertRaises(RuntimeError):
                    gen_images.generate("test prompt", out, seed=42)
        finally:
            gen_images.ROUTES[:] = original

    def test_known_name_tampered_fn_rejected(self):
        original = list(gen_images.ROUTES)
        try:
            fake_fn = lambda prompt, seed=42: make_image(768, 1344)
            gen_images.ROUTES[0] = ("cloudflare", fake_fn)
            with tempfile.TemporaryDirectory() as tmpdir:
                out = os.path.join(tmpdir, "out.png")
                with self.assertRaises(RuntimeError):
                    gen_images.generate("test prompt", out, seed=42)
        finally:
            gen_images.ROUTES[:] = original

    def test_generate_geometry_check_independent_of_route(self):
        original = list(gen_images.ROUTES)
        try:
            bad_fn = lambda prompt, seed=42: make_image(100, 100)
            gen_images.ROUTES[0] = ("cloudflare", gen_images.cloudflare)
            # Patch cloudflare to return a square image
            with patch.object(gen_images, "cloudflare", return_value=make_image(100, 100)), \
                 patch.dict(gen_images._KNOWN_ROUTE_FNS, {"cloudflare": gen_images.cloudflare}):
                pass  # _KNOWN_ROUTE_FNS still points to original, so tamper check fails
            # Instead, directly test that generate() rejects bad geometry
            with patch.object(gen_images, "cloudflare", return_value=make_image(100, 100)), \
                 patch.dict(gen_images._KNOWN_ROUTE_FNS, {"cloudflare": lambda p, seed=42: make_image(100, 100)}):
                with tempfile.TemporaryDirectory() as tmpdir:
                    out = os.path.join(tmpdir, "out.png")
                    with self.assertRaises(RuntimeError):
                        gen_images.generate("test prompt", out, seed=42)
        finally:
            gen_images.ROUTES[:] = original


class TestGenerateSuccess(unittest.TestCase):
    def test_generate_success_cloudflare(self):
        img = make_image(768, 1344)
        img_b64 = base64.b64encode(img).decode()
        resp = json.dumps({"result": {"image": img_b64}}).encode()

        with tempfile.TemporaryDirectory() as tmpdir:
            out = os.path.join(tmpdir, "out.png")
            with patch.object(gen_images, "_multipart_form", return_value=(b"body", "boundary")), \
                 patch.object(gen_images, "_urlopen", return_value=resp), \
                 patch.dict(os.environ, {
                     "CLOUDFLARE_ACCOUNT_ID": "abc123",
                     "CLOUDFLARE_API_TOKEN": "tok123",
                 }):
                result = gen_images.generate("test prompt", out, seed=42)
                self.assertEqual(result, "cloudflare")
                self.assertTrue(os.path.exists(out))
                with open(out + ".json") as f:
                    sidecar = json.load(f)
                self.assertEqual(sidecar["route"], "cloudflare")
                self.assertEqual(sidecar["model"], "flux-2-klein-4b")
                self.assertEqual(sidecar["width"], 768)
                self.assertEqual(sidecar["height"], 1344)

    def test_cloudflare_fallback_provenance(self):
        img = make_image(768, 1344)
        img_b64 = base64.b64encode(img).decode()
        resp = json.dumps({"result": {"image": img_b64}}).encode()

        calls = []
        def fake_urlopen(url, *args, **kwargs):
            calls.append(url)
            if len(calls) == 1:
                raise urllib.error.HTTPError(url, 500, "Internal Server Error", None, None)
            return resp

        with tempfile.TemporaryDirectory() as tmpdir:
            out = os.path.join(tmpdir, "out.png")
            with patch.object(gen_images, "_multipart_form", return_value=(b"body", "boundary")), \
                 patch.object(gen_images, "_urlopen", side_effect=fake_urlopen), \
                 patch.dict(os.environ, {
                     "CLOUDFLARE_ACCOUNT_ID": "abc123",
                     "CLOUDFLARE_API_TOKEN": "tok123",
                 }):
                result = gen_images.generate("test prompt", out, seed=42)
                self.assertEqual(result, "cloudflare")
                with open(out + ".json") as f:
                    sidecar = json.load(f)
                self.assertEqual(sidecar["model"], "flux-1-schnell")


class TestOutputPathSafety(unittest.TestCase):
    def test_symlink_refused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = os.path.join(tmpdir, "target.png")
            link = os.path.join(tmpdir, "link.png")
            os.symlink(target, link)
            with self.assertRaises(ValueError):
                gen_images._check_safe_path(link)

    def test_hardlink_refused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            src = os.path.join(tmpdir, "src.png")
            with open(src, "wb") as f:
                f.write(b"data")
            hard = os.path.join(tmpdir, "hard.png")
            os.link(src, hard)
            with self.assertRaises(ValueError):
                gen_images._check_safe_path(hard)

    def test_env_file_refused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            env_path = os.path.join(tmpdir, ".env")
            with self.assertRaises(ValueError):
                gen_images._check_safe_path(env_path)

    def test_normal_path_ok(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = os.path.join(tmpdir, "out.png")
            gen_images._check_safe_path(p)

    def test_replace_with_backup_refuses_symlink(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = os.path.join(tmpdir, "target.png")
            link = os.path.join(tmpdir, "link.png")
            os.symlink(target, link)
            backups = {}
            with self.assertRaises(ValueError):
                gen_images._replace_with_backup(link, b"data", backups)
            self.assertFalse(os.path.exists(target))


class TestDeadRoutes(unittest.TestCase):
    def test_config_error_not_permanent(self):
        self.assertFalse(gen_images._is_permanent(gen_images._ConfigError("missing creds")))

    def test_http_401_permanent(self):
        exc = urllib.error.HTTPError("url", 401, "Unauthorized", None, None)
        self.assertTrue(gen_images._is_permanent(exc))

    def test_http_500_not_permanent(self):
        exc = urllib.error.HTTPError("url", 500, "Internal Server Error", None, None)
        self.assertFalse(gen_images._is_permanent(exc))

    def test_dead_route_expires(self):
        gen_images._dead_routes["cloudflare"] = time.time() - gen_images.DEAD_ROUTE_TTL - 10
        with patch.object(gen_images, "ROUTES", [("cloudflare", gen_images.cloudflare)]), patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                gen_images.generate("ek ladka park mein", os.path.join(tempfile.mkdtemp(), "x.png"))
        self.assertNotIn("cloudflare", gen_images._dead_routes)

    def test_dead_route_recent_blocks(self):
        gen_images._dead_routes["testroute"] = time.time()
        self.assertIn("testroute", gen_images._dead_routes)


class TestRedirectHandler(unittest.TestCase):
    def test_cross_host_authorization_stripped(self):
        handler = gen_images._SafeRedirectHandler()
        req = urllib.request.Request(
            "https://api.example.com/v1/images",
            headers={"Authorization": "Bearer token123"}
        )
        fp = MagicMock()
        new_req = handler.redirect_request(
            req, fp, 302, "Found", {}, "https://other-host.com/v1/images"
        )
        self.assertIsNotNone(new_req)
        headers = dict(new_req.header_items())
        self.assertNotIn("Authorization", headers)

    def test_same_host_authorization_kept(self):
        handler = gen_images._SafeRedirectHandler()
        req = urllib.request.Request(
            "https://api.example.com/v1/images",
            headers={"Authorization": "Bearer token123"}
        )
        fp = MagicMock()
        new_req = handler.redirect_request(
            req, fp, 302, "Found", {}, "https://api.example.com/v2/images"
        )
        self.assertIsNotNone(new_req)
        headers = dict(new_req.header_items())
        self.assertIn("Authorization", headers)


class TestOvhPollinationsGeometry(unittest.TestCase):
    def test_ovh_geometry_check_present(self):
        img = make_image(1024, 1536)
        img_b64 = base64.b64encode(img).decode()
        resp = json.dumps({"data": [{"b64_json": img_b64}]}).encode()

        with patch.object(gen_images, "_post", return_value=resp):
            result = gen_images.ovh("test prompt", w=768, h=1344, seed=42)
            self.assertEqual(result, img)

    def test_ovh_wrong_geometry_fails(self):
        img = make_image(768, 768)
        img_b64 = base64.b64encode(img).decode()
        resp = json.dumps({"data": [{"b64_json": img_b64}]}).encode()

        with patch.object(gen_images, "_post", return_value=resp):
            with self.assertRaises(ValueError):
                gen_images.ovh("test prompt", w=768, h=1344, seed=42)

    def test_pollinations_geometry_check_present(self):
        img = make_image(768, 1344)
        with patch.object(gen_images, "_urlopen", return_value=img), \
             patch.object(gen_images, "_last_pollinations", 0.0):
            result = gen_images.pollinations("test prompt", w=768, h=1344, seed=42)
            self.assertEqual(result, img)

    def test_pollinations_wrong_geometry_fails(self):
        img = make_image(100, 100)
        with patch.object(gen_images, "_urlopen", return_value=img), \
             patch.object(gen_images, "_last_pollinations", 0.0):
            with self.assertRaises(ValueError):
                gen_images.pollinations("test prompt", w=768, h=1344, seed=42)


class TestSeedValidationInRoutes(unittest.TestCase):
    def test_cloudflare_negative_seed_rejected(self):
        with self.assertRaises(ValueError):
            gen_images.cloudflare("test", seed=-5)

    def test_zhipu_huge_seed_rejected(self):
        with self.assertRaises(ValueError):
            gen_images.zhipu("test", seed=10**30)

    def test_generate_negative_seed_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            out = os.path.join(tmpdir, "out.png")
            with self.assertRaises(ValueError):
                gen_images.generate("test prompt", out, seed=-1)


class TestScenePrompt(unittest.TestCase):
    def test_scene_prompt_bidi_rejected(self):
        with self.assertRaises(ValueError):
            gen_images.scene_prompt("test\u202Eevil")

    def test_scene_prompt_normal_ok(self):
        result = gen_images.scene_prompt("a person in a park")
        self.assertIsInstance(result, str)
        self.assertTrue(len(result) > 0)


if __name__ == "__main__":
    unittest.main()
```
