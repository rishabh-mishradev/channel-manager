# Mercury legacy_guard hardening draft — 15 Dec 2026

Status: DRAFT ONLY. Asal pipeline apply NAHI kiya. Posting taale band.

## Gap (probe se sabit, asal code par)
- `require_legacy_optin` koi bhi naam accept karta tha (`anything.py`, whitespace-only, newline wala naam log-spoof) — LEGACY_SCRIPTS membership jaanch hi nahi thi.
- `safe_fetch` HTML error page ko image/MP3 bana kar save kar deta tha (Content-Type/magic jaanch nahi); purani kharab cache file >min_size hamesha return, kabhi refresh nahi.
- Parent directory symlink se write bahar ja sakta tha (sirf path symlink check tha).
- Directory path par pehle fetch, phir generic fail. `min_size > MAX_BYTES` up-front reject nahi. Response str/None generic write-fail. URL fragment accept.

## Mercury rounds (low, max 65536, ek-ek call)
- Round 1 (28,408 token): 48/48 test PASS, par CRITICAL chook Muse ne pakdi — `safe_fetch` sirf image nahi, `translate.google.com` se Hindi TTS MP3 bhi laata hai (make_snapbakchod_* `tts_hi`); image-only magic asal caller tod deta.
- Corrected round (34,442 token): host-aware validation — pexels=image magic+CT, translate=MP3 magic (ID3/frame-sync)+audio CT, cache bhi host-rule se. Naya test 55/55 PASS, Muse probe MP3 happy + HTML-TTS block PASS, network-zero.

## Maujooda test overlay
`tests/test_legacy_guard.py` draft par 15/18 PASS; 3 ERROR sirf purane fixture ke hain, asal caller nahi tootta:
- `test_require_legacy_optin_correct_no_error` nakli naam `script.py` use karta hai (asal 21 caller sab `basename(__file__)` jo LEGACY_SCRIPTS mein hai) — fixture asal naam karein.
- `test_safe_fetch_cache_hit_no_opener` cache mein `b"x"*6000` (magic nahi) — fixture MP3 magic karein.
- `test_safe_fetch_atomic_write_creates_file` data `b"content"*1000` translate host par — fixture MP3 magic karein.

## Behaviour badlav owner ko batana hai
- Opt-in sirf LEGACY_SCRIPTS ke 21 naam par; HTML/kharab cache ab refetch hoga; parent-symlink path block; fragment URL block.

## Apply-ready
Haan, sharton ke saath: poori file replacement + naya test file `pipeline/tests/test_legacy_guard_hardening.py` + upar wale 3 fixture sudhaar + poori suite (Windows laptop samet) + laptop copy/commit/push/CI. Live pexels/translate fetch NOT VERIFIED (network nahi chalaya).

## Draft code — pipeline/legacy_guard.py
```python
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
    if os.path.normcase(os.path.realpath(parent)) != os.path.normcase(os.path.abspath(parent)):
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
```

## Draft test — pipeline/tests/test_legacy_guard_hardening.py
```python
import os
import shutil
import tempfile
import unittest

import legacy_guard
from legacy_guard import (
    ALLOWED_HOSTS,
    LEGACY_SCRIPTS,
    MAX_BYTES,
    require_legacy_optin,
    safe_fetch,
)


class FakeResponse:
    def __init__(self, data, status=200, content_type=None):
        self.data = data
        self.status = status
        self.headers = {}
        if content_type is not None:
            self.headers["Content-Type"] = content_type
        self.closed = False

    def read(self, n=-1):
        if n == -1:
            return self.data
        return self.data[:n]

    def close(self):
        self.closed = True


class FakeOpener:
    def __init__(self, response):
        self.response = response
        self.called = False
        self.last_timeout = None

    def __call__(self, request, timeout=None):
        self.called = True
        self.last_timeout = timeout
        return self.response


def jpeg_bytes(size=100):
    return b'\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00' + b'\x00' * (size - 14)


def png_bytes(size=100):
    return b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR' + b'\x00' * (size - 16)


def webp_bytes(size=100):
    return b'RIFF\x00\x00\x00\x00WEBPVP8 ' + b'\x00' * (size - 16)


def gif_bytes(size=100):
    return b'GIF89a\x00\x00\x00\x00\x00\x00' + b'\x00' * (size - 14)


def mp3_id3_bytes(size=100):
    return b'ID3\x04\x00\x00\x00\x00\x00\x00' + b'\x00' * (size - 10)


def mp3_frame_sync_bytes(size=100):
    return b'\xff\xfb\x90\x64' + b'\x00' * (size - 4)


class TestRequireLegacyOptin(unittest.TestCase):
    def test_requires_env_flag(self):
        with self.assertRaises(RuntimeError):
            require_legacy_optin("make_v4.py", env={})

    def test_passes_with_env_flag(self):
        for name in LEGACY_SCRIPTS:
            require_legacy_optin(name, env={"CM_ALLOW_LEGACY_MAKE": "1"})

    def test_non_member_rejected(self):
        with self.assertRaises(RuntimeError):
            require_legacy_optin("evil.py", env={"CM_ALLOW_LEGACY_MAKE": "1"})

    def test_whitespace_name_rejected(self):
        with self.assertRaises(RuntimeError):
            require_legacy_optin("   ", env={"CM_ALLOW_LEGACY_MAKE": "1"})

    def test_newline_name_rejected(self):
        with self.assertRaises(RuntimeError):
            require_legacy_optin("make_v4.py\n", env={"CM_ALLOW_LEGACY_MAKE": "1"})

    def test_non_string_rejected(self):
        with self.assertRaises(RuntimeError):
            require_legacy_optin(123, env={"CM_ALLOW_LEGACY_MAKE": "1"})

    def test_env_must_be_mapping(self):
        with self.assertRaises(RuntimeError):
            require_legacy_optin("make_v4.py", env="not-a-mapping")


class TestSafeFetch(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.mkdtemp(prefix="legacy_guard_test_")
        self.addCleanup(shutil.rmtree, self.tempdir, ignore_errors=True)

    def _path(self, name="image.jpg"):
        return os.path.join(self.tempdir, name)

    def _fake(self, data, status=200, content_type=None):
        return FakeOpener(FakeResponse(data, status=status, content_type=content_type))

    # --- happy paths ---

    def test_happy_path_jpeg(self):
        path = self._path()
        data = jpeg_bytes()
        fake = self._fake(data, content_type="image/jpeg")
        result = safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)
        self.assertEqual(result, path)
        self.assertTrue(fake.called)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), data)

    def test_happy_path_png(self):
        path = self._path()
        data = png_bytes()
        fake = self._fake(data, content_type="image/png")
        result = safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)
        self.assertEqual(result, path)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), data)

    def test_happy_path_webp(self):
        path = self._path()
        data = webp_bytes()
        fake = self._fake(data, content_type="image/webp")
        result = safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)
        self.assertEqual(result, path)

    def test_happy_path_gif(self):
        path = self._path()
        data = gif_bytes()
        fake = self._fake(data, content_type="image/gif")
        result = safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)
        self.assertEqual(result, path)

    def test_missing_content_type_allowed_for_image_magic(self):
        path = self._path()
        data = jpeg_bytes()
        fake = self._fake(data, content_type=None)
        result = safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)
        self.assertEqual(result, path)

    # --- MP3 happy paths ---

    def test_mp3_id3_happy(self):
        path = self._path("audio.mp3")
        data = mp3_id3_bytes()
        fake = self._fake(data, content_type="audio/mpeg")
        result = safe_fetch("https://translate.google.com/translate_tts", path, min_size=10, opener=fake)
        self.assertEqual(result, path)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), data)

    def test_mp3_frame_sync_happy(self):
        path = self._path("audio.mp3")
        data = mp3_frame_sync_bytes()
        fake = self._fake(data, content_type="audio/mp3")
        result = safe_fetch("https://translate.google.com/translate_tts", path, min_size=10, opener=fake)
        self.assertEqual(result, path)

    # --- cache behavior ---

    def test_cache_valid_reuse(self):
        path = self._path()
        data = jpeg_bytes()
        with open(path, "wb") as f:
            f.write(data)
        fake = self._fake(jpeg_bytes(), content_type="image/jpeg")
        result = safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)
        self.assertEqual(result, path)
        self.assertFalse(fake.called)

    def test_mp3_cache_reuse(self):
        path = self._path("audio.mp3")
        data = mp3_id3_bytes()
        with open(path, "wb") as f:
            f.write(data)
        fake = self._fake(mp3_id3_bytes(), content_type="audio/mpeg")
        result = safe_fetch("https://translate.google.com/translate_tts", path, min_size=10, opener=fake)
        self.assertEqual(result, path)
        self.assertFalse(fake.called)

    def test_cache_html_refetch(self):
        path = self._path()
        html = b"<html>error</html>"
        with open(path, "wb") as f:
            f.write(html)
        data = jpeg_bytes()
        fake = self._fake(data, content_type="image/jpeg")
        result = safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)
        self.assertEqual(result, path)
        self.assertTrue(fake.called)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), data)

    def test_html_cache_at_mp3_path_refetched(self):
        path = self._path("audio.mp3")
        html = b"<html>error</html>"
        with open(path, "wb") as f:
            f.write(html)
        data = mp3_id3_bytes()
        fake = self._fake(data, content_type="audio/mpeg")
        result = safe_fetch("https://translate.google.com/translate_tts", path, min_size=10, opener=fake)
        self.assertEqual(result, path)
        self.assertTrue(fake.called)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), data)

    def test_cache_corrupt_refetch(self):
        path = self._path()
        corrupt = b"this is a large corrupt file that is not an image" + b"\x00" * 100
        with open(path, "wb") as f:
            f.write(corrupt)
        fresh = jpeg_bytes(size=300)
        fake = self._fake(fresh, content_type="image/jpeg")
        result = safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)
        self.assertTrue(fake.called)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), fresh)

    def test_cache_too_small_refetch(self):
        path = self._path()
        cached = jpeg_bytes(size=50)
        with open(path, "wb") as f:
            f.write(cached)
        fresh = jpeg_bytes(size=300)
        fake = self._fake(fresh, content_type="image/jpeg")
        result = safe_fetch("https://images.pexels.com/photo", path, min_size=100, opener=fake)
        self.assertTrue(fake.called)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), fresh)

    # --- path validation ---

    def test_directory_path_rejected(self):
        path = os.path.join(self.tempdir, "subdir")
        os.makedirs(path)
        fake = self._fake(jpeg_bytes(), content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)

    def test_missing_parent_rejected(self):
        path = os.path.join(self.tempdir, "nonexistent", "image.jpg")
        fake = self._fake(jpeg_bytes(), content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)

    def test_parent_symlink_rejected(self):
        real_dir = os.path.join(self.tempdir, "real")
        os.makedirs(real_dir)
        link_dir = os.path.join(self.tempdir, "link")
        try:
            os.symlink(real_dir, link_dir)
        except (OSError, NotImplementedError):
            self.skipTest("symlink not supported")
        path = os.path.join(link_dir, "image.jpg")
        fake = self._fake(jpeg_bytes(), content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)

    def test_path_symlink_rejected(self):
        real_file = os.path.join(self.tempdir, "real.jpg")
        with open(real_file, "wb") as f:
            f.write(jpeg_bytes())
        link_file = os.path.join(self.tempdir, "link.jpg")
        try:
            os.symlink(real_file, link_file)
        except (OSError, NotImplementedError):
            self.skipTest("symlink not supported")
        fake = self._fake(jpeg_bytes(), content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", link_file, min_size=10, opener=fake)

    def test_empty_path_rejected(self):
        fake = self._fake(jpeg_bytes(), content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", "", min_size=10, opener=fake)

    # --- min_size validation ---

    def test_min_size_exceeds_max_rejected(self):
        path = self._path()
        fake = self._fake(jpeg_bytes(), content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", path, min_size=MAX_BYTES + 1, opener=fake)

    def test_min_size_negative_rejected(self):
        path = self._path()
        fake = self._fake(jpeg_bytes(), content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", path, min_size=-1, opener=fake)

    def test_min_size_bool_rejected(self):
        path = self._path()
        fake = self._fake(jpeg_bytes(), content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", path, min_size=True, opener=fake)

    # --- URL validation ---

    def test_fragment_rejected(self):
        path = self._path()
        fake = self._fake(jpeg_bytes(), content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo#frag", path, min_size=10, opener=fake)

    def test_credentials_rejected(self):
        path = self._path()
        fake = self._fake(jpeg_bytes(), content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://user:pass@images.pexels.com/photo", path, min_size=10, opener=fake)

    def test_wrong_port_rejected(self):
        path = self._path()
        fake = self._fake(jpeg_bytes(), content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com:8080/photo", path, min_size=10, opener=fake)

    def test_wrong_scheme_rejected(self):
        path = self._path()
        fake = self._fake(jpeg_bytes(), content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("http://images.pexels.com/photo", path, min_size=10, opener=fake)

    def test_disallowed_host_rejected(self):
        path = self._path()
        fake = self._fake(jpeg_bytes(), content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://example.com/photo", path, min_size=10, opener=fake)

    def test_whitespace_url_rejected(self):
        path = self._path()
        fake = self._fake(jpeg_bytes(), content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/ph oto", path, min_size=10, opener=fake)

    def test_trailing_dot_host_rejected(self):
        path = self._path()
        fake = self._fake(jpeg_bytes(), content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com./photo", path, min_size=10, opener=fake)

    # --- timeout validation ---

    def test_timeout_zero_rejected(self):
        path = self._path()
        fake = self._fake(jpeg_bytes(), content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake, timeout=0)

    def test_timeout_bool_rejected(self):
        path = self._path()
        fake = self._fake(jpeg_bytes(), content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake, timeout=True)

    def test_timeout_string_rejected(self):
        path = self._path()
        fake = self._fake(jpeg_bytes(), content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake, timeout="60")

    # --- response validation ---

    def test_status_not_200_rejected(self):
        path = self._path()
        fake = self._fake(jpeg_bytes(), status=404, content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)

    def test_status_string_rejected(self):
        path = self._path()
        fake = self._fake(jpeg_bytes(), status="200", content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)

    def test_status_bool_rejected(self):
        path = self._path()
        fake = self._fake(jpeg_bytes(), status=True, content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)

    def test_str_data_rejected(self):
        class StrResponse(FakeResponse):
            def read(self, n=-1):
                return "this is a string"

        path = self._path()
        fake = FakeOpener(StrResponse("data", status=200, content_type="image/jpeg"))
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)

    def test_none_data_rejected(self):
        class NoneResponse(FakeResponse):
            def read(self, n=-1):
                return None

        path = self._path()
        fake = FakeOpener(NoneResponse(None, status=200, content_type="image/jpeg"))
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)

    def test_html_data_with_image_content_type_rejected(self):
        path = self._path()
        html = b"<html><body>error</body></html>"
        fake = self._fake(html, content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)

    def test_jpeg_data_with_text_html_content_type_rejected(self):
        path = self._path()
        data = jpeg_bytes()
        fake = self._fake(data, content_type="text/html")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)

    def test_html_from_translate_rejected(self):
        path = self._path("audio.mp3")
        html = b"<html><body>error</body></html>"
        fake = self._fake(html, content_type="text/html")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://translate.google.com/translate_tts", path, min_size=10, opener=fake)

    def test_jpeg_from_translate_rejected(self):
        path = self._path("audio.mp3")
        data = jpeg_bytes()
        fake = self._fake(data, content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://translate.google.com/translate_tts", path, min_size=10, opener=fake)

    def test_mp3_from_pexels_rejected(self):
        path = self._path("image.jpg")
        data = mp3_id3_bytes()
        fake = self._fake(data, content_type="audio/mpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)

    def test_response_too_small_rejected(self):
        path = self._path()
        data = jpeg_bytes(size=20)
        fake = self._fake(data, content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", path, min_size=100, opener=fake)

    def test_response_too_large_rejected(self):
        path = self._path()
        data = b'\xff\xd8\xff' + b'\x00' * (MAX_BYTES + 1)
        fake = self._fake(data, content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)

    def test_invalid_image_data_rejected(self):
        path = self._path()
        data = b"this is not an image at all, just text"
        fake = self._fake(data, content_type="image/jpeg")
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)

    # --- error handling ---

    def test_opener_exception(self):
        class FailingOpener:
            def __call__(self, request, timeout=None):
                raise OSError("network error")

        path = self._path()
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=FailingOpener())

    def test_read_exception(self):
        class FailingReadResponse(FakeResponse):
            def read(self, n=-1):
                raise OSError("read error")

        path = self._path()
        fake = FakeOpener(FailingReadResponse(b"", status=200, content_type="image/jpeg"))
        with self.assertRaises(RuntimeError):
            safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)

    def test_getcode_status(self):
        class GetCodeResponse(FakeResponse):
            def __init__(self, data, code=200, content_type=None):
                super().__init__(data, status=None, content_type=content_type)
                self._code = code

            def getcode(self):
                return self._code

        path = self._path()
        data = jpeg_bytes()
        resp = GetCodeResponse(data, code=200, content_type="image/jpeg")
        fake = FakeOpener(resp)
        result = safe_fetch("https://images.pexels.com/photo", path, min_size=10, opener=fake)
        self.assertEqual(result, path)

    def test_no_redirect_handler(self):
        handler = legacy_guard._NoRedirectHandler()
        result = handler.redirect_request(None, None, 302, None, None, "https://example.com")
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
```
