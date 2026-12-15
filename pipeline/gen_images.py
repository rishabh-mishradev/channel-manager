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


def _check_geometry(data, w, h):
    """PIL decode + orientation jaanch, fail-closed. Square tasveer
    portrait maang par pass nahi hogi."""
    try:
        from PIL import Image
        import io as _io
        with Image.open(_io.BytesIO(data)) as im:
            im.verify()
        with Image.open(_io.BytesIO(data)) as im:
            iw, ih = im.size
    except Exception as exc:
        raise ValueError("image decode/geometry jaanch fail") from exc
    if w < h and not iw < ih:
        raise ValueError(f"geometry portrait chahiye, mila {iw}x{ih}")
    if w > h and not iw > ih:
        raise ValueError(f"geometry landscape chahiye, mila {iw}x{ih}")
    if w == h and iw != ih:
        raise ValueError(f"geometry square chahiye, mila {iw}x{ih}")
    return iw, ih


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
        _check_geometry(img, w, h)
        return img
    except Exception:
        # Fallback: flux-1-schnell (JSON)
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


def _route_provenance_model(name, fn):
    """WP2e: model hardcode nahi — route fn ka asal model ya unknown."""
    model = getattr(fn, "_provenance_model", None)
    if model is None:
        model = getattr(fn, "_MODEL", None)
    if isinstance(model, str) and model.strip():
        return model.strip()
    return "unknown"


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
    sidecar_path = out_path + ".json"

    for name, fn in ROUTES:
        # WP2a: draft route (pollinations/ovh) default band — asal
        # photo sirf cloudflare/zhipu se; draft sirf jaan-boojh kar
        if name in ("pollinations", "ovh-sdxl") and \
                os.environ.get("REEL_FACTORY_DRAFT_ROUTES") != "1":
            errors.append(f"{name}: draft route band "
                          "(REEL_FACTORY_DRAFT_ROUTES=1 bina nahi)")
            continue
        if name in _dead_routes:
            errors.append(f"{name}: skipped (permanent failure this run)")
            continue

        try:
            data = fn(prompt, seed=seed)
            _check_image(data)
            # WP2e provenance sidecar — image/route ke saath ek
            # backup/rollback unit; fail par teeno purane barkarar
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
            _payload = {
                "version": 1, "route": name,
                "model": _route_provenance_model(name, fn),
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
