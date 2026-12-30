# FILE: pipeline/gen_images.py
"""Free image generation router — no card, no paisa.

Hardened version. Preserves public interface:
cloudflare/agnes/generate/scene_prompt/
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
    sanitize_banned_style,
    ensure_real_photo_prompt,
    validate_real_photo_image,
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

_dead_routes = {}  # route name -> timestamp when marked dead
_dead_route_ttls = {}  # route name -> TTL seconds (quota = lamba)
_opener = None
_last_cf_model = "flux-2-klein-4b"
CF_PHOTO_MODEL = "flux-2-klein-4b"
CF_FALLBACK_MODEL = "flux-1-schnell"
_PHOTO_DAY_CALLS = []
# 19 Dec run #54 jad: ek run poora din ka Cloudflare quota
# (10,000 neurons) kha gaya, dusra run quota par mara.
# FLUX.2 klein-4b = 26.05 neurons / 512x512 output tile.
# 768x1344 = 6 tile (~156), 576x1024 = 4 tile (~104).
# Per-run budget guard: ek run aadha din quota se zyada
# nahi jalayega, taaki ek din me 2 proof run chal sakein.
NEURONS_PER_TILE = 26.05
_RUN_NEURONS_USED = [0.0]
_CF_PROMPT_CACHE = {}
_CF_CACHE_MAX = 64


def neuron_estimate(w, h):
    tiles = (-(-int(w) // 512)) * (-(-int(h) // 512))
    return tiles * NEURONS_PER_TILE


def run_neuron_budget():
    # B15: ek hi sach provider_quota mein (code-chhat 4500;
    # workflow main+ACE dono env 1200, kul 2400 < 10000 pool);
    # env sirf kam kar sakta hai.
    try:
        import provider_quota as _pq15
        _cap = int(_pq15.CF_NEURON_PER_PROCESS_BUDGET)
    except Exception:
        _cap = 4500
    try:
        return max(100, min(_cap, int(os.environ.get(
            "PHOTO_RUN_NEURON_BUDGET", str(_cap)))))
    except Exception:
        return _cap


def run_neurons_used():
    return _RUN_NEURONS_USED[0]


def _neuron_budget_check(w, h):
    est = neuron_estimate(w, h)
    if _RUN_NEURONS_USED[0] + est > run_neuron_budget():
        raise RuntimeError(
            "cloudflare FLUX.2 quota budget: is run ka neuron "
            f"budget {run_neuron_budget()} khatm "
            f"(used ~{int(_RUN_NEURONS_USED[0])}, agli photo "
            f"~{int(est)}) -- roz quota ka dusra hissa dusre "
            "run ke liye bachaya, WAITING_FOR_FREE_QUOTA")
    return est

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
    # Photo-only router: direct route caller bhi banned style
    # (painting/cartoon/anime...) model tak nahi bhej sakta.
    validate_real_photo_prompt(prompt)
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
        pass  # C49:PARSE-GUARD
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
            f'Content-Disposition: form-data; name="{k}"\r\n'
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
        pass  # C49:STAT-GUARD
    basename = os.path.basename(path)
    if basename == ".env" or basename.startswith(".env."):
        raise ValueError("refusing to overwrite sensitive file")
    if basename in (".git", ".gitconfig", ".ssh", ".aws", ".npmrc", ".pypirc",
                    "credentials.json", "token.json", ".credentials",
                    "id_rsa", "id_ed25519"):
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
                pass  # C49:CLEANUP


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
    text = re.sub(r"(?i)ghp_[A-Za-z0-9]{20,}", "[REDACTED]", text)
    text = re.sub(r"(?i)github_pat_[A-Za-z0-9_]{20,}", "[REDACTED]", text)
    text = re.sub(r"(?i)gsk_[A-Za-z0-9]{20,}", "[REDACTED]", text)
    text = re.sub(r"(?i)AIza[0-9A-Za-z_-]{35}", "[REDACTED]", text)
    text = re.sub(r"(?i)\bsk-[A-Za-z0-9_-]{20,}", "[REDACTED]", text)
    text = re.sub(r"(?i)xox[baprs]-[A-Za-z0-9-]{10,}", "[REDACTED]", text)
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
                pass  # C49:STAT-GUARD
        else:
            try:
                if os.path.exists(path):
                    os.unlink(path)
            except OSError:
                pass  # C49:CLEANUP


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
            pass  # C49:CLEANUP
        if bak is not None:
            try:
                os.unlink(bak)
            except OSError:
                pass  # C49:CLEANUP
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


_SUBJECT_LOCK_MARKER = "main subject exactly as described:"


def _subject_lock_prompt(prompt):
    """Ensure + validate + subject-lock (15 Dec relevance draft).

    Scene ka pehla hissa lock clause mein dohrata hai taaki model
    subject/place/activity badal na de. Ye prompt-side reinforcement
    hai, semantic verification NAHI (uska koi verified route code
    mein nahi hai). Idempotent: marker pehle se ho to dobara nahi
    lagta (scene_prompt -> generate double-call safe). Final prompt
    MAX_PROMPT_LEN se bada ho jaye to lock chhod kar ensured prompt
    hi jata hai — pehle chalne wala prompt lock ki wajah se fail
    nahi hoga.
    """
    ensured = ensure_real_photo_prompt(prompt)
    validate_real_photo_prompt(ensured)
    if _SUBJECT_LOCK_MARKER in ensured.lower():
        return ensured
    # Run #81: REAL_LIFE_STYLE beech se hataane par double space bach
    # jata tha (prompt,  Alternate...) — canonical_prompt dobara
    # chalane par hash badal jata tha. Ab whitespace ek jaisa.
    scene = re.sub(r"\s+", " ",
                   ensured.replace(REAL_LIFE_STYLE, "")).strip(" ,")
    if not scene:
        return ensured
    excerpt = scene[:180]
    if len(scene) > 180 and " " in excerpt:
        excerpt = excerpt.rsplit(" ", 1)[0]
    locked_scene = (
        f"{scene}, {_SUBJECT_LOCK_MARKER} {excerpt}, "
        "do not substitute a different subject, place or activity"
    )
    try:
        candidate = ensure_real_photo_prompt(locked_scene)
    except ValueError:
        return ensured
    if len(candidate) > MAX_PROMPT_LEN:
        return ensured
    validate_real_photo_prompt(candidate)
    _reject_control(candidate)
    return candidate


def canonical_prompt(prompt):
    """EK canonical prompt (run #81 jad): sanitize + subject-lock —
    wahi roop jo generate() model ko bhejta hai aur sidecar
    prompt_sha256 banata hai. Sidecar verify aur manifest gate sab
    yahin se hash lein; alag-alag roop se hash kabhi match nahi
    karega (regen suffix ka trailing '.' sanitize strip kar deta tha
    aur har regen photo 'prompt mismatch' par gir jaati thi).
    """
    return _subject_lock_prompt(sanitize_banned_style(prompt))


def _check_geometry_or_square(data, w, h):
    """EK kasauti: maanga aspect YA square >=512 (Guarantee2-B).

    Downstream (reel_factory verify, song_photo_gate, photo_post
    render) square >=512 qabool karta hai, par route geometry
    portrait maang par square API jawab ko yahin gira deti thi —
    generate() ki square chhoot tak photo pahunchti hi nahi thi.
    Landscape/chhota square ab bhi fail."""
    try:
        return _check_geometry(data, w, h)
    except ValueError:
        try:
            from PIL import Image
            import io as _io
            with Image.open(_io.BytesIO(data)) as im:
                iw, ih = im.size
        except Exception:
            raise
        if iw == ih and iw >= 512:
            return iw, ih
        raise


def _check_real_photo_image(data, prompt):
    """Output-side gate, fail-closed. Result dict sidecar ke liye."""
    result = validate_real_photo_image(data, prompt)
    if not result["is_real_photo"]:
        raise ValueError(
            "real-photo image gate fail: " + result["reason"])
    return result


def _cf_err_detail(exc):
    """HTTP status + CF error code, secret bina — jad dikhe."""
    code = getattr(exc, "code", None)
    detail = f"http {code}" if code else type(exc).__name__
    try:
        body = exc.read().decode("utf-8", "replace")[:400]
        m = re.search(r'"code"\s*:\s*(\d+)', body)
        if m:
            detail += f" cf-code {m.group(1)}"
        m = re.search(r'"message"\s*:\s*"([^"]{1,120})"', body)
        if m:
            detail += " " + re.sub(r"[^A-Za-z0-9 _.:/-]", "", m.group(1))
    except Exception:
        pass  # C49:OPTIONAL-FEATURE
    return detail


def _crop_to_aspect(img, w, h):
    """Square fallback ko maange aspect par center-crop (PIL)."""
    try:
        from PIL import Image
        import io as _io
        with Image.open(_io.BytesIO(img)) as im:
            iw, ih = im.size
            target = w / h
            if abs(iw / ih - target) / target <= ASPECT_RATIO_TOLERANCE:
                return img
            if iw / ih > target:
                nw = int(ih * target); x = (iw - nw) // 2
                box = (x, 0, x + nw, ih)
            else:
                nh = int(iw / target); y = (ih - nh) // 2
                box = (0, y, iw, y + nh)
            out = _io.BytesIO()
            im.convert("RGB").crop(box).save(out, "JPEG", quality=92)
            return out.getvalue()
    except Exception:
        return img


def cloudflare(prompt, w=576, h=1024, seed=42):
    """Asal photo route: FLUX.2 klein-4b; no older-model fallback."""
    global _last_cf_model
    prompt = _validate_common(prompt, w, h, seed)
    # Exact scene repeat is run me dobara quota nahi jalayega.
    _cache_key = (prompt, w, h, seed)
    if _cache_key in _CF_PROMPT_CACHE:
        _last_cf_model = CF_PHOTO_MODEL
        cloudflare._last_cache_hit = True
        return _CF_PROMPT_CACHE[_cache_key]
    cloudflare._last_cache_hit = False
    # Final jaanch: credential jaanch cap ginati se PEHLE —
    # key hi na ho toh neuron/photo cap jhootha jalta tha.
    acc = (os.environ.get("CLOUDFLARE_ACCOUNT_ID") or os.environ.get("CF_ACCOUNT_ID") or "").strip()
    tok = (os.environ.get("CLOUDFLARE_API_TOKEN") or os.environ.get("CF_API_TOKEN") or "").strip()
    if not acc or not tok:
        raise _ConfigError("cloudflare: credentials missing")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", acc):
        raise _ConfigError("cloudflare: invalid account id")
    if not photo_allow():
        raise RuntimeError(
            f"cloudflare: din photo cap {photo_day_cap()} khatm "
            "-- quota bachaya, WAITING_FOR_FREE_QUOTA")
    _est = _neuron_budget_check(w, h)
    # Attempt = kharch: fail hui call ke neurons bhi asal pool
    # se gaye, ginati pehle badhao (audit 19 Dec point 4).
    _RUN_NEURONS_USED[0] += _est
    photo_record()
    base = f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/"
    auth = {"Authorization": f"Bearer {tok}"}

    try:
        body, boundary = _multipart_form(
            [("prompt", prompt), ("width", str(w)),
             ("height", str(h)), ("seed", str(seed))]
        )
        url = base + "@cf/black-forest-labs/" + CF_PHOTO_MODEL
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
        _check_geometry_or_square(img, w, h)
        _check_real_photo_image(img, prompt)
        _last_cf_model = CF_PHOTO_MODEL
        _CF_PROMPT_CACHE[_cache_key] = img
        while len(_CF_PROMPT_CACHE) > _CF_CACHE_MAX:
            _CF_PROMPT_CACHE.pop(next(iter(_CF_PROMPT_CACHE)))
        return img
    except Exception as primary_exc:
        _primary_detail = _cf_err_detail(primary_exc)
        # Run #51: quota/neurons 429 par Schnell fallback bhi wahi
        # Cloudflare pool hai -- doosri call pakki fail, faltu
        # chakkar band. Saaf quota wajah ke saath turant rukho.
        _low = _primary_detail.lower()
        if getattr(primary_exc, "code", None) == 429 or \
                "neuron" in _low or "quota" in _low:
            _last_cf_model = CF_PHOTO_MODEL
            raise RuntimeError(
                f"cloudflare FLUX.2 {CF_PHOTO_MODEL} quota fail: "
                f"{_primary_detail} -- roz neurons quota khatm, "
                "Schnell fallback bhi wahi pool hai isliye nahi "
                "chalaya") from primary_exc
        # 19 Dec audit: Schnell fallback photo proof gate par
        # reject hoti thi -- quota jala, photo unusable. Fallback
        # band; backup route Agnes hai (generate/_run_image).
        _last_cf_model = CF_PHOTO_MODEL
        raise RuntimeError(
            f"cloudflare FLUX.2 {CF_PHOTO_MODEL} failed: "
            f"{_primary_detail}") from primary_exc



AGNES_PHOTO_MODEL = os.environ.get(
    "AGNES_PHOTO_MODEL", "agnes-image-2.5-flash")
# Rishabh 19 Dec: quality ke liye Agnes photo raftaar
# 1 minute mein 10 photo = har call ke beech 6s antar.
_AGNES_LAST_CALL = [0.0]
# Teesri trial 19 Dec: cap-120 sirf ledger kagaz par tha, asal
# call wali jagah koi rok nahi thi (mock: 130 call bina stop).
# In-process ginati + cap yahi bandho; har asal call (2.5/2.1
# dono) ginegi, cap par WAITING wajah ke saath rukegi.
_AGNES_CALLS = [0]


def agnes_daily_cap():
    try:
        return max(1, int(os.environ.get(
            "AGNES_PHOTO_DAILY_CAP", "120")))
    except Exception:
        return 120


def _agnes_cap_check():
    if _AGNES_CALLS[0] >= agnes_daily_cap():
        raise RuntimeError(
            f"agnes quota cap {agnes_daily_cap()}/din khatm "
            f"(is process mein {_AGNES_CALLS[0]} call) -- "
            "WAITING_FOR_FREE_QUOTA")
    _AGNES_CALLS[0] += 1


def _agnes_throttle():
    try:
        gap = max(0.0, float(os.environ.get(
            "AGNES_PHOTO_MIN_INTERVAL_S", "6")))
    except Exception:
        gap = 6.0
    now = time.monotonic()
    wait = gap - (now - _AGNES_LAST_CALL[0])
    if _AGNES_LAST_CALL[0] and wait > 0:
        time.sleep(wait)
        now = time.monotonic()
    _AGNES_LAST_CALL[0] = now


def agnes(prompt, w=736, h=1312, seed=42):
    """Photo backup route (19 Dec Rishabh jad): Cloudflare quota
    khatm ho toh run ruke nahi. Agnes free, no-card, OpenAI-
    compatible; key channel-manager naam ki alag (AGNES_API_KEY
    secret), Madhav ki key kabhi nahi. Quality gate wahi --
    asal-photo gate pass kare tabhi photo chalegi."""
    prompt = _validate_common(prompt, w, h, seed)
    tok = (os.environ.get("AGNES_API_KEY") or "").strip()
    if not tok:
        raise _ConfigError(
            "agnes: AGNES_API_KEY missing -- platform.agnes-ai.com "
            "par free key bana kar GitHub secret AGNES_API_KEY "
            "mein dalo (owner step)")
    # Agnes 2.5: 9:16 = 736x1312 @1K (research 19 Dec).
    size = ("736x1312" if h > w else "1312x736" if w > h else "1024x1024")  # 4th trial: square par portrait reject hota tha
    # B8: Agnes API seed nahi leta — seed ko prompt variation salt
    # bana kar bhejo, sidecar sach bole (seed_mode=prompt-salt).
    _seed_salt = f"variation {seed}"
    if _seed_salt not in prompt:
        prompt = prompt.rstrip(" ,") + f", {_seed_salt}"
    agnes._seed_mode = "prompt-salt"
    agnes._seed_salt = _seed_salt
    _used_model = AGNES_PHOTO_MODEL
    _agnes_cap_check()
    try:
        _agnes_throttle()
        data = _post(
            "https://apihub.agnes-ai.com/v1/images/generations",
            {"model": AGNES_PHOTO_MODEL, "prompt": prompt,
             "n": 1, "size": size},
            headers={"Authorization": f"Bearer {tok}"},
            timeout=180)
    except Exception as _e25:
        # 19 Dec doosri jaanch: 429/401/403 par doosri call bhi
        # wahi degi -- throttle+samay barbaad, quota aur jalega.
        _msg = str(_e25)
        # B9: timeout par dusri call = dohra kharch, pehli shayad
        # server par ban bhi gayi ho — fallback band, wajah saaf.
        if isinstance(_e25, TimeoutError) or "timed out" in _msg.lower() \
                or "timeout" in _msg.lower():
            raise
        if any(c in _msg for c in ("429", "401", "403")):
            raise
        # 2.5/size na chale toh 2.1 pakka size par ek koshish.
        size = ("768x1024" if h > w else "1024x768" if w > h else "1024x1024")
        _used_model = "agnes-image-2.1-flash"
        _agnes_cap_check()
        _agnes_throttle()
        data = _post(
            "https://apihub.agnes-ai.com/v1/images/generations",
            {"model": "agnes-image-2.1-flash", "prompt": prompt,
             "n": 1, "size": size},
            headers={"Authorization": f"Bearer {tok}"},
            timeout=180)
    obj = _parse_json_object(data)
    if isinstance(obj, dict) and obj.get("error"):
        # 4th trial B4: HTTP 200 + error-JSON par 2.1 fallback
        # chalta hi nahi tha. 429/401/403 chhod kar fallback.
        _emsg = str(obj["error"])
        if _used_model == AGNES_PHOTO_MODEL and not any(
                c in _emsg for c in ("429", "401", "403")):
            size = ("768x1024" if h > w else
                    "1024x768" if w > h else "1024x1024")
            _used_model = "agnes-image-2.1-flash"
            _agnes_cap_check()
            _agnes_throttle()
            data = _post(
                "https://apihub.agnes-ai.com/v1/images/generations",
                {"model": "agnes-image-2.1-flash", "prompt": prompt,
                 "n": 1, "size": size},
                headers={"Authorization": f"Bearer {tok}"},
                timeout=180)
            obj = _parse_json_object(data)
        if isinstance(obj, dict) and obj.get("error"):
            raise RuntimeError(f"agnes API error: {obj['error']}")
    try:
        item = obj["data"][0]
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError("agnes: unexpected JSON shape") from exc
    if not isinstance(item, dict):
        raise ValueError("agnes: data item must be object")
    if item.get("b64_json"):
        img = _b64_strict(item["b64_json"])
    else:
        url = item.get("url")
        if not isinstance(url, str):
            raise ValueError("agnes: no b64_json or url")
        _verify_url(url)
        img = _urlopen(url, timeout=120, max_bytes=MAX_IMAGE_BYTES)
    _check_image(img)
    _ew, _eh = (int(x) for x in size.split("x"))
    _check_geometry_or_square(img, _ew, _eh)
    _check_real_photo_image(img, prompt)
    agnes._provenance_model = _used_model
    return img


agnes._provenance_model = AGNES_PHOTO_MODEL


# Run #81/#82 jad: photo route sirf do the (Cloudflare quota +
# Agnes raftaar) — dono atke toh poori generation photo par ruk
# jaati thi, teesra route tha hi nahi. Teesra route Pixabay asal
# stock photo hai: free, no-card, key pehle se workflow secret
# mein hai (B-roll wali hi), photo asal camera ki hoti hai.
# Gate bilkul wahi: real-photo image gate yahan, exact-image
# vision review aage — subject mel na khaye toh regen/route
# fail, nakli pass kabhi nahi. Kram aakhiri hai: pehle dono
# generated route, ye sirf rescue hai.
PIXABAY_PHOTO_MODEL = "pixabay-photo"
_PIXABAY_CALLS = [0]
_PIXABAY_STOP = {
    "the", "a", "an", "in", "on", "at", "of", "with", "and",
    "or", "to", "for", "his", "her", "he", "she", "same",
    "adult", "indian", "ordinary", "young", "man", "woman",
    "real", "life", "photograph", "exact", "subject", "scene",
    "meaning", "never", "write", "any", "words", "into",
    "photo", "main", "described", "do", "not", "substitute",
    "different", "place", "activity", "consistent", "face",
    "clothing", "wearing", "medium", "shot", "close", "eye",
    "level", "centred", "centered", "slightly", "high",
    "angle", "wide", "left", "frame", "camera", "phone",
    "dslr", "compact", "film", "soft", "bright", "warm",
    "even", "overcast", "light", "morning", "midday",
    "afternoon", "daylight", "hands", "out", "variation",
}


def _pixabay_query(prompt):
    """Scene prompt -> Pixabay search shabd (boilerplate hata kar)."""
    text = str(prompt or "")
    text = text.replace(REAL_LIFE_STYLE, " ")
    # Subject-lock dohra hissa aur scene-meaning line query nahi.
    text = re.split(r"main subject exactly as described:",
                    text, flags=re.IGNORECASE)[0]
    text = re.split(r"scene meaning:", text,
                    flags=re.IGNORECASE)[0]
    words = []
    for w in re.findall(r"[A-Za-z]+", text.lower()):
        if w in _PIXABAY_STOP or len(w) < 3 or w in words:
            continue
        words.append(w)
        if len(words) >= 6:
            break
    return " ".join(words) or "india street"


def pixabay(prompt, w=576, h=1024, seed=42):
    """Teesra photo route: Pixabay asal photo (rescue, aakhiri)."""
    prompt = _validate_common(prompt, w, h, seed)
    tok = (os.environ.get("PIXABAY_API_KEY") or "").strip()
    if not tok:
        raise _ConfigError(
            "pixabay: PIXABAY_API_KEY missing -- teesra photo "
            "route band, Cloudflare/Agnes chalenge")
    try:
        cap = max(1, int(os.environ.get(
            "PIXABAY_PHOTO_DAILY_CAP", "200")))
    except Exception:
        cap = 200
    if _PIXABAY_CALLS[0] >= cap:
        raise RuntimeError(
            f"pixabay quota cap {cap}/din khatm -- "
            "WAITING_FOR_FREE_QUOTA")
    _PIXABAY_CALLS[0] += 1
    orient = ("vertical" if h > w else
              "horizontal" if w > h else "all")
    q = urllib.parse.urlencode({
        "key": tok, "q": _pixabay_query(prompt),
        "image_type": "photo", "orientation": orient,
        "safesearch": "true", "per_page": 40,
        "min_width": 640, "min_height": 640})
    data = _urlopen("https://pixabay.com/api/?" + q,
                    timeout=60, max_bytes=MAX_JSON_BYTES)
    obj = _parse_json_object(data)
    hits = obj.get("hits")
    if not isinstance(hits, list) or not hits:
        raise RuntimeError(
            "pixabay: is scene par asal photo nahi mili")
    usable = []
    for hit in hits:
        if not isinstance(hit, dict):
            continue
        url = hit.get("largeImageURL") or hit.get("webformatURL")
        iw, ih = hit.get("imageWidth"), hit.get("imageHeight")
        if not isinstance(url, str) or not url.startswith("https://"):
            continue
        if isinstance(iw, int) and isinstance(ih, int) \
                and iw > 0 and ih > 0:
            if h > w and ih <= iw:
                continue
            if w > h and iw <= ih:
                continue
        usable.append(url)
    if not usable:
        raise RuntimeError(
            "pixabay: sahi orientation ki asal photo nahi mili")
    # Seed se chunaav: har line/job alag photo, wahi seed wahi
    # photo (cache/novelty sach barkarar). Guarantee2-B: chuni
    # hit download/gate par gire toh agli hit — ek kharab stock
    # photo poora teesra route band nahi karegi. Gate har hit par
    # wahi sakht; hadd 8 hit, sab gire toh wajah ke saath fail.
    _start = seed % len(usable)
    _last_exc = None
    for _off in range(min(8, len(usable))):
        url = usable[(_start + _off) % len(usable)]
        try:
            _verify_url(url)
            img = _urlopen(url, timeout=120,
                           max_bytes=MAX_IMAGE_BYTES)
            _check_image(img)
            img = _crop_to_aspect(img, w, h)
            _check_geometry_or_square(img, w, h)
            _check_real_photo_image(img, prompt)
            return img
        except Exception as _hit_exc:
            _last_exc = _hit_exc
            continue
    raise RuntimeError(
        "pixabay: koi hit gate pass nahi hui: "
        + _redact_exc(_last_exc)) from _last_exc


pixabay._provenance_model = PIXABAY_PHOTO_MODEL


def _is_permanent(exc):
    # Walk the cause chain: cloudflare() wraps the fallback HTTPError in a
    # RuntimeError, so a wrapped 401/402/403 must still mark the route dead.
    seen = set()
    cur = exc
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        if isinstance(cur, urllib.error.HTTPError):
            # Gehri jaanch 17 Dec: 404 mara model, 429 quota —
            # dono har line par dobara jalte the, ab dead-route.
            return cur.code in (401, 402, 403, 404, 429)
        cur = cur.__cause__ or cur.__context__
    return False


# 17 Dec 2026 Rishabh faisla: photo sirf Cloudflare banayega.
# Zhipu image band (international par free image model hai hi
# nahi, balance $0, paid kabhi nahi) — Zhipu ab sirf free
# vision checker backup hai (reel_factory), photo route nahi.
PHOTO_QUALITY_ROUTES = {"cloudflare", "agnes", "pixabay"}

# Approved photo proof (route, provider, model) -- ek hi suchi,
# saare gate yahi parkhenge. Backup photo bhi wahi quality +
# vision gate pass karke hi yahan tak pahunchegi.
APPROVED_PHOTO_PROOFS = {
    ("cloudflare", "cloudflare-workers-ai", "flux-2-klein-4b"),
    ("agnes", "agnes-ai", "agnes-image-2.5-flash"),
    ("agnes", "agnes-ai", "agnes-image-2.1-flash"),
    ("pixabay", "pixabay", "pixabay-photo"),
}
APPROVED_PROVIDER_MODELS = {(p, m) for _r, p, m in
                            APPROVED_PHOTO_PROOFS}


def photo_day_cap():
    # B15: din cap neuron budget ke andar — cap x ek photo ka
    # neuron kharch budget se zyada kabhi nahi.
    _max_by_budget = max(1, int(run_neuron_budget()
                                // neuron_estimate(576, 1024)))
    try:
        return max(1, min(_max_by_budget, int(
            os.environ.get("PHOTO_DAY_CAP", "36"))))
    except Exception:
        return _max_by_budget


def reset_photo_day_count():
    _PHOTO_DAY_CALLS.clear()
    _RUN_NEURONS_USED[0] = 0.0
    _CF_PROMPT_CACHE.clear()
    return 0


def photo_allow(now=None):
    now = time.time() if now is None else now
    day = [t for t in _PHOTO_DAY_CALLS if now - t < 86400]
    return len(day) < photo_day_cap()


def photo_record(now=None):
    _PHOTO_DAY_CALLS.append(time.time() if now is None else now)
    return len(_PHOTO_DAY_CALLS)


def _route_provenance_model(name, fn):
    model = getattr(fn, "_provenance_model", None)
    if model is None:
        model = getattr(fn, "_MODEL", None)
    if isinstance(model, str) and model.strip():
        return model.strip()
    return "unknown"


_KNOWN_ROUTE_FNS = {
    "cloudflare": cloudflare,
    "agnes": agnes,
    "pixabay": pixabay,
}

_ROUTE_DEFAULTS = {
    "cloudflare": (576, 1024),
    "agnes": (736, 1312),
    "pixabay": (576, 1024),
}


def generate(prompt, out_path, seed=42, prefer_route=None,
             exclude_routes=None):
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

    # B5: ek sanitize jagah — generate() har prompt-builder ka
    # aakhiri darwaza hai; direct route fn gate ab bhi reject karega.
    prompt = canonical_prompt(prompt)
    _reject_control(prompt)
    generate._last_cache_hit = False

    errors = []
    backups = {}
    route_path = out_path + ".route"
    sidecar_path = out_path + ".json"
    now = time.time()

    try:
        route_entries = list(ROUTES)
        # Guarantee-C: quota route-switch runner padhe — jis route
        # ka quota 100% khatm (switched_from) woh try hi nahi hoga,
        # pasandeeda (quota_route) sabse pehle chalega.
        _excl = {str(x).strip().lower() for x in (exclude_routes or [])
                 if isinstance(x, str) and x.strip()}
        if _excl:
            route_entries = [e for e in route_entries
                             if not (isinstance(e, (list, tuple))
                                     and e and str(e[0]).lower()
                                     in _excl)]
        if prefer_route:
            route_entries.sort(
                key=lambda e: 0 if e[0] == prefer_route else 1)
    except Exception as exc:
        raise RuntimeError("all routes failed: ROUTES tampered") from exc
    # Quality-gate regenerate ka kul budget: saare route milakar
    # sirf EK extra generation (quota double na ho, Mercury review).
    _quality_regen_budget = [1]
    for entry in route_entries:
        try:
            name, fn = entry
        except Exception:
            errors.append("malformed route entry")
            continue
        if not isinstance(name, str) or not callable(fn):
            errors.append("malformed route entry")
            continue
        if name not in _KNOWN_ROUTE_FNS:
            errors.append(f"{name}: unknown route")
            continue
        if fn is not _KNOWN_ROUTE_FNS[name]:
            errors.append(f"{name}: route function tampered")
            continue
        # B12: draft/mare route band hi hai — env se bhi nahi khulega.
        if name not in PHOTO_QUALITY_ROUTES:
            errors.append(f"{name}: draft route band")
            continue

        if name in _dead_routes:
            _now = time.time()
            _ttl = _dead_route_ttls.get(name, DEAD_ROUTE_TTL)
            if _now - _dead_routes[name] > _ttl:
                del _dead_routes[name]
                _dead_route_ttls.pop(name, None)
            elif name == "agnes" and _ttl <= 90:
                # Run #55 jad: Agnes 429 = per-minute raftaar.
                # 65s dead mark karke har agli line turant fail
                # ho jaati thi, poori reel bina photo reh jaati
                # thi. Cooldown baaki ho toh ruk kar wahi route
                # try karo -- backup route ka matlab yahi hai.
                _wait = _ttl - (_now - _dead_routes[name]) + 1
                if _wait > 0:
                    time.sleep(min(_wait, 70))
                del _dead_routes[name]
                _dead_route_ttls.pop(name, None)
            else:
                errors.append(f"{name}: skipped (permanent failure)")
                continue

        if name == "cloudflare" and not photo_allow():
            errors.append(
                f"cloudflare: din photo cap {photo_day_cap()} khatm "
                "— quota bachaya, draft pass nahi hoga")
            continue
        try:
            # Image quality gate (27 Dec): hard fail (khaali/jali/
            # ek-rang dhundhli) par ek regenerate badle seed se,
            # phir agla route. Soft flag par quota nahi jalega —
            # sirf sidecar mein record hoga (Mercury AND-logic).
            data = None
            quality_gate = None
            _gate_attempts = []
            _soft_best = None
            for _attempt in range(2):
                _seed_try = (seed if _attempt == 0
                             else (seed + 1) % (MAX_SEED + 1))
                data = fn(prompt, seed=_seed_try)
                _check_image(data)
                # Real-photo gate pehle: flat cartoon ki wajah wahi
                # rahegi jo pehle thi, quality gate uske baad.
                image_gate = _check_real_photo_image(data, prompt)
                try:
                    from image_quality_gate import assess_image
                    quality_gate = assess_image(data)
                except Exception as _qexc:
                    # Gate khud toote toh "ok" jhooth nahi — unknown
                    # record hoga, photo real-photo gate se guzregi.
                    quality_gate = {
                        "verdict": "unknown",
                        "reasons": ["quality gate chala nahi: "
                                    + type(_qexc).__name__],
                        "metrics": {}}
                _gate_attempts.append({
                    "seed": _seed_try,
                    "verdict": quality_gate.get("verdict"),
                    "reasons": list(quality_gate.get("reasons") or []),
                })
                _verdict = quality_gate.get("verdict")
                if _verdict == "soft" and _attempt == 0 and \
                        _quality_regen_budget[0] > 0:
                    # 30 Dec jad: soft (dhundhli/jali) photo pehle
                    # chup-chaap reel mein jaati thi. Wahi ek-extra
                    # budget mein ek regen, dono mein se saaf wali
                    # bachegi — quota hadd wahi, quality upar.
                    _soft_best = (data, quality_gate, image_gate)
                    _quality_regen_budget[0] -= 1
                    continue
                if _verdict == "soft" and _soft_best is not None:
                    def _sharp(_g):
                        _m = (_g or {}).get("metrics") or {}
                        return (float(_m.get("blur_variance") or 0)
                                + float(_m.get("detail") or 0) * 10)
                    if _sharp(_soft_best[1]) > _sharp(quality_gate):
                        data, quality_gate, image_gate = _soft_best
                    break
                if _verdict != "hard":
                    break
                if _soft_best is not None:
                    # Dusri koshish hard aayi — pehli soft hi
                    # bachegi, achhi photo phenkna galat hoga.
                    data, quality_gate, image_gate = _soft_best
                    break
                if _attempt == 0 and _quality_regen_budget[0] > 0:
                    _quality_regen_budget[0] -= 1
                    continue
                raise ValueError(
                    "image quality gate hard fail: " + "; ".join(
                        quality_gate.get("reasons") or []))
            dw, dh = _ROUTE_DEFAULTS.get(name, (768, 1344))
            try:
                _check_geometry_or_square(data, dw, dh)
            except ValueError:
                if name != "agnes":
                    raise
                # Agnes 2.1 fallback size 768x1024 ya square
                # 1024x1024 bhi sahi hai (B9 square mel).
                try:
                    _check_geometry(data, 768, 1024)
                except ValueError:
                    _check_geometry(data, 1024, 1024)
            # Real-photo gate upar loop mein ho chuka hai.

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
                "version": 2, "route": name,
                "model": model,
                "provider": ("cloudflare-workers-ai"
                             if name == "cloudflare"
                             else "agnes-ai" if name == "agnes"
                             else "pixabay" if name == "pixabay"
                             else name),
                "width": _w, "height": _h,
                "sha256": _hl.sha256(data).hexdigest(),
                "bytes": len(data),
                "prompt_sha256": _hl.sha256(
                    prompt.encode("utf-8")).hexdigest(),
                "seed": seed,
                "seed_mode": ("prompt-salt" if name == "agnes"
                              else "stock-pick" if name == "pixabay"
                              else "api-seed"),
                "cache_hit": bool(
                    getattr(cloudflare, "_last_cache_hit", False)
                    if name == "cloudflare" else False),
                "image_gate": image_gate,
                "quality_gate": quality_gate,
                "quality_gate_attempts": _gate_attempts,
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
                # Run #51: roz quota (neurons) 5 minute mein wapas
                # nahi aata -- dead TTL lamba, warna lambe run mein
                # har 5 minute wahi 429 dobara jalta tha.
                _msg = str(exc).lower()
                # B11: permanent 401/403/404 lamba dead (300s par
                # har line wahi mari key dobara jalti thi).
                if any(c in _msg for c in ("401", "403", "404")):
                    _dead_route_ttls[name] = 6 * 3600
                elif "neuron" in _msg or "quota" in _msg:
                    _dead_route_ttls[name] = 6 * 3600
                elif name == "agnes" and "429" in _msg:
                    # Agnes 429 per-minute raftaar hai, roz quota
                    # nahi -- 300s dead se saari reel fail hoti thi
                    # (teesri trial mock). 65s cooldown kaafi hai.
                    _dead_route_ttls[name] = 65
            continue

        for bak in backups.values():
            if bak is not None:
                try:
                    os.unlink(bak)
                except OSError:
                    pass  # C49:CLEANUP
        return name

    # Run #55: saare route fail aur Agnes 429 par atka ho toh
    # cooldown ruk kar ek baar aur poori koshish -- warna ek
    # minute ki raftaar-rok poori reel ki photo kha jaati hai.
    if (any("agnes:" in e and "429" in e for e in errors)
            and not getattr(generate, "_agnes_retrying", False)):
        generate._agnes_retrying = True
        try:
            time.sleep(66)
            _dead_routes.pop("agnes", None)
            _dead_route_ttls.pop("agnes", None)
            return generate(prompt, out_path, seed=seed,
                            prefer_route=prefer_route,
                            exclude_routes=exclude_routes)
        finally:
            generate._agnes_retrying = False
    raise RuntimeError("all routes failed: " + " | ".join(errors))


ROUTES = [("cloudflare", cloudflare), ("agnes", agnes),
          ("pixabay", pixabay)]

PHOTO_STYLE = REAL_LIFE_STYLE


def scene_prompt(line_scene):
    if isinstance(line_scene, bool) or not isinstance(line_scene, str):
        raise TypeError("scene_prompt requires str")
    if not line_scene.strip():
        raise ValueError("scene_prompt must not be blank")
    _reject_control(line_scene)
    return canonical_prompt(line_scene)


if __name__ == "__main__":
    print(generate(scene_prompt(sys.argv[1]), sys.argv[2],
                   seed=int(sys.argv[3]) if len(sys.argv) > 3 else 42))
