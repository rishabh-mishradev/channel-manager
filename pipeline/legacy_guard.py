import os
import tempfile
import collections.abc
import urllib.parse
import urllib.request

LEGACY_SCRIPTS = (
    "make_batch_week1_snap.py",
    "make_editing_reel_week1.py",
    "make_lyrics_v8.py",
    "make_reel.py",
    "make_ramtech_week1.py",
    "make_shayari_v5.py",
    "make_shayari_v7.py",
    "make_shayari_v8.py",
    "make_snapbakchod_comedy_sample.py",
    "make_snapbakchod_sample.py",
    "make_snapbakchod_v2.py",
    "make_snapbakchod_v3.py",
    "make_tirchi_reel.py",
    "make_tirchi_v5.py",
    "make_v4.py",
    "make_v6.py",
    "make_voice_song_v10.py",
    "make_voice_song_v11.py",
    "make_voice_song_v12.py",
    "make_voice_song_v9.py",
    "make_voice_song_v9_dusra.py",
    "polish_voice_song_v9.py",
)

MAX_BYTES = 25 * 1024 * 1024
ALLOWED_HOSTS = frozenset({"translate.google.com", "images.pexels.com"})


def require_legacy_optin(script_name, env=None):
    if env is None:
        env = os.environ
    if not isinstance(env, collections.abc.Mapping):
        raise RuntimeError("env must be a mapping")
    if not isinstance(script_name, str) or script_name not in LEGACY_SCRIPTS:
        raise RuntimeError("script_name must be a known legacy script")
    if env.get("CM_ALLOW_LEGACY_MAKE") != "1":
        raise RuntimeError(
            "Legacy script requires CM_ALLOW_LEGACY_MAKE=1"
        )


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _looks_like_image(data):
    """Return True if data starts with a known image magic byte sequence."""
    if not isinstance(data, bytes):
        return False
    if data[:3] == b'\xff\xd8\xff':
        return True
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return True
    if len(data) >= 12 and data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return True
    if data[:6] in (b'GIF87a', b'GIF89a'):
        return True
    return False


def _looks_like_mp3(data):
    """Return True if data looks like an MP3 file (ID3 or MPEG frame sync)."""
    if not isinstance(data, bytes):
        return False
    if len(data) < 2:
        return False
    if data[:3] == b'ID3':
        return True
    if data[0] == 0xFF and (data[1] & 0xE0) == 0xE0:
        return True
    return False


def _is_valid_for_host(data, hostname):
    """Return True if data magic matches the expected type for the host."""
    if hostname == "images.pexels.com":
        return _looks_like_image(data)
    if hostname == "translate.google.com":
        return _looks_like_mp3(data)
    return False


def _validate_content_type(content_type, hostname):
    """Raise RuntimeError if Content-Type conflicts with the host's expected type."""
    if content_type is None:
        return
    ct = content_type.lower()
    if hostname == "images.pexels.com":
        if not ct.startswith("image/"):
            raise RuntimeError(f"response from {hostname} is not an image")
    elif hostname == "translate.google.com":
        if not ct.startswith("audio/"):
            raise RuntimeError(f"response from {hostname} is not audio")


def _validate_magic(data, hostname):
    """Raise RuntimeError if data magic does not match the host's expected type."""
    if hostname == "images.pexels.com":
        if not _looks_like_image(data):
            raise RuntimeError(f"response from {hostname} is not a valid image")
    elif hostname == "translate.google.com":
        if not _looks_like_mp3(data):
            raise RuntimeError(f"response from {hostname} is not a valid MP3")


def _parent_has_link_component(parent):
    """Parent ke har component mein symlink/junction hai kya.

    Pehle realpath(parent) != abspath(parent) check tha — Windows
    par 8.3 short-name alias (RISHAB~1) realpath mein lambe naam
    mein khul jata hai, isliye asal temp path bhi symlink samajh
    kar reject ho jata tha (17 Dec Copilot har-line 1). Component
    check alias ko link nahi maanta, par asal symlink/junction
    component ab bhi pakda jata hai — guard kamzor nahi hua."""
    current = os.path.abspath(parent)
    while True:
        if os.path.islink(current):
            return True
        is_junction = getattr(os.path, "isjunction", None)
        if is_junction is not None:
            try:
                if is_junction(current):
                    return True
            except OSError:
                return True
        up = os.path.dirname(current)
        if up == current:
            return False
        current = up


def safe_fetch(url, path, min_size=5000, opener=None, timeout=60):
    if not isinstance(path, str) or not path:
        raise RuntimeError("path must be a non-empty string")
    if os.path.islink(path):
        raise RuntimeError("path must not be a symlink")
    if isinstance(min_size, bool) or not isinstance(min_size, int) or min_size < 0:
        raise RuntimeError("min_size must be a non-negative integer")
    if min_size > MAX_BYTES:
        raise RuntimeError("min_size must not exceed MAX_BYTES")
    if not isinstance(url, str):
        raise RuntimeError("url must be a string")
    if any(c.isspace() or ord(c) < 32 for c in url):
        raise RuntimeError("url contains whitespace/control characters")
    try:
        parts = urllib.parse.urlsplit(url)
        port = parts.port
    except Exception:
        raise RuntimeError("invalid URL")
    if parts.scheme != "https":
        raise RuntimeError("URL scheme must be https")
    if parts.fragment:
        raise RuntimeError("URL must not contain a fragment")
    hostname = parts.hostname
    if hostname not in ALLOWED_HOSTS:
        raise RuntimeError(f"host {hostname} not allowed")
    if parts.username is not None or parts.password is not None:
        raise RuntimeError("URL must not contain credentials")
    if port is not None and port != 443:
        raise RuntimeError("URL port must be 443 or unspecified")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not (1 <= timeout <= 120):
        raise RuntimeError("timeout must be numeric between 1 and 120")

    parent = os.path.dirname(os.path.abspath(path))
    if _parent_has_link_component(parent):
        raise RuntimeError("parent directory must not be a symlink")
    if os.path.isdir(path):
        raise RuntimeError("path must not be an existing directory")
    if not os.path.isdir(parent):
        raise RuntimeError("parent directory does not exist")

    if os.path.isfile(path):
        try:
            with open(path, 'rb') as f:
                cached = f.read()
            if len(cached) > min_size and _is_valid_for_host(cached, hostname):
                return path
        except OSError:
            pass

    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})

    try:
        if opener is None:
            build_opener = urllib.request.build_opener(_NoRedirectHandler())
            response = build_opener.open(request, timeout=timeout)
        else:
            response = opener(request, timeout=timeout)

        status = getattr(response, "status", None)
        if status is None and hasattr(response, "getcode") and callable(response.getcode):
            status = response.getcode()
        if status != 200:
            raise RuntimeError(f"request to {hostname} returned status {status}")

        if hasattr(response, "headers") and response.headers is not None:
            get_header = getattr(response.headers, "get", None)
            if get_header is not None:
                content_type = get_header("Content-Type")
                _validate_content_type(content_type, hostname)

        if hasattr(response, "__enter__") and hasattr(response, "__exit__"):
            with response as resp:
                data = resp.read(MAX_BYTES + 1)
        else:
            try:
                data = response.read(MAX_BYTES + 1)
            finally:
                if hasattr(response, "close"):
                    response.close()

        if not isinstance(data, bytes):
            raise RuntimeError(f"response from {hostname} returned non-bytes data")
        if len(data) > MAX_BYTES:
            raise RuntimeError(f"response from {hostname} exceeds maximum size")
        if len(data) <= min_size:
            raise RuntimeError(f"response from {hostname} is too small")
        _validate_magic(data, hostname)
    except RuntimeError:
        raise
    except Exception:
        raise RuntimeError(f"failed to fetch from {hostname}") from None

    tmp_path = None
    try:
        target_dir = os.path.dirname(path) or "."
        with tempfile.NamedTemporaryFile(mode="wb", dir=target_dir, delete=False) as tmp:
            tmp_path = tmp.name
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_path, path)
        tmp_path = None
    except Exception:
        if tmp_path is not None and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        raise RuntimeError(f"failed to write file from {hostname}") from None

    return path
