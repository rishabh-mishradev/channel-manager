import os
import tempfile
import collections.abc
import urllib.parse
import urllib.request

LEGACY_SCRIPTS = (
    "make_batch_week1_snap.py",
    "make_editing_reel_week1.py",
    "make_lyrics_v8.py",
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
    if not isinstance(script_name, str) or not script_name:
        raise RuntimeError("script_name must be a non-empty string")
    if env.get("CM_ALLOW_LEGACY_MAKE") != "1":
        raise RuntimeError(
            f"Legacy script {script_name} requires CM_ALLOW_LEGACY_MAKE=1"
        )


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def safe_fetch(url, path, min_size=5000, opener=None, timeout=60):
    if not isinstance(path, str) or not path:
        raise RuntimeError("path must be a non-empty string")
    if os.path.islink(path):
        raise RuntimeError("path must not be a symlink")
    if isinstance(min_size, bool) or not isinstance(min_size, int) or min_size < 0:
        raise RuntimeError("min_size must be a non-negative integer")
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
    hostname = parts.hostname
    if hostname not in ALLOWED_HOSTS:
        raise RuntimeError(f"host {hostname} not allowed")
    if parts.username is not None or parts.password is not None:
        raise RuntimeError("URL must not contain credentials")
    if port is not None and port != 443:
        raise RuntimeError("URL port must be 443 or unspecified")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not (1 <= timeout <= 120):
        raise RuntimeError("timeout must be numeric between 1 and 120")

    if os.path.isfile(path) and os.path.getsize(path) > min_size:
        return path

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
        if status is not None and status != 200:
            raise RuntimeError(f"request to {hostname} returned status {status}")

        if hasattr(response, "__enter__") and hasattr(response, "__exit__"):
            with response as resp:
                data = resp.read(MAX_BYTES + 1)
        else:
            try:
                data = response.read(MAX_BYTES + 1)
            finally:
                if hasattr(response, "close"):
                    response.close()

        if len(data) > MAX_BYTES:
            raise RuntimeError(f"response from {hostname} exceeds maximum size")
        if len(data) <= min_size:
            raise RuntimeError(f"response from {hostname} is too small")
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
