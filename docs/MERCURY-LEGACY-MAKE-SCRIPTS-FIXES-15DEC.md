# Mercury draft — legacy make_* scripts fixes (15 Dec 2026)

Review: docs/MERCURY-LEGACY-MAKE-SCRIPTS-REVIEW-15DEC.md. Muse verification pehle:
21 legacy scripts ka repo mein koi code/workflow/test reference nahi (sirf docs/self
mention); `pipeline/make_reel.py` README mein documented hai, legacy NAHI hai, use
chhuna nahi. Bahari download sirf 3 scripts mein: make_snapbakchod_sample.py,
make_snapbakchod_comedy_sample.py (fetch min_size=5000), make_snapbakchod_v2.py
(fetch min_size=3000) — translate.google.com TTS + images.pexels.com, bina size cap,
bina host jaanch, non-atomic overwrite, error mein poora URL (Hindi text) leak.

Mercury kul 34,419 token (7 round; 2 round length par khaali, snippet ke 2 corrected
round). Ye DRAFT hai, asal pipeline mein apply NAHI kiya (apply workers chal rahe hain).

## Fix 1 — naya module pipeline/legacy_guard.py (poori file)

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
```

## Fix 2 — 3 egress scripts mein fetch() badlo (signature same)

make_snapbakchod_sample.py + make_snapbakchod_comedy_sample.py:
```python
from legacy_guard import safe_fetch

def fetch(url, path, min_size=5000):
    return safe_fetch(url, path, min_size=min_size)
```
make_snapbakchod_v2.py:
```python
from legacy_guard import safe_fetch

def fetch(url, path, min_size=3000):
    return safe_fetch(url, path, min_size=min_size)
```
Import note: `from legacy_guard import ...` dono tareeke chalta hai (repo root se
`python3 pipeline/<script>` aur pipeline/ ke andar se `python3 <script>`), kyunki
script dir sys.path[0] hota hai. Mercury ka pehla `from pipeline.legacy_guard import`
galat tha, corrected round mein theek hua; dusre round mein usne example.com +
optin.txt + sys.exit(0) invent kiya, woh bhi reject karke theek karwaya.

## Fix 3 — 21 legacy scripts ke top par opt-in guard

Module-level render code se PEHLE lagao (kuch scripts import par hi render shuru
kar dete hain):
```python
import os
from legacy_guard import require_legacy_optin

require_legacy_optin(os.path.basename(__file__))
```
Bina CM_ALLOW_LEGACY_MAKE=1 (exact "1") ke script RuntimeError par rukega — job
runner galti se legacy script nahi chala payega. Fail-closed hai, exit(0) nahi.

## Fix 4 — archive plan (NOT EXECUTED, sirf checklist)

Keep-newest candidates: voice-song v12, shayari v8, batch-week1 editing+ramtech.
- [ ] Move se pehle grep: `grep -rn "make_" --exclude-dir=docs --exclude-dir=output .`
- [ ] `git mv pipeline/<script> pipeline/legacy/` (21 scripts, make_reel.py NAHI)
- [ ] Tests chalao, phir commit Rishabh ke naam, push Rishabh khud
- [ ] Rollback: `git mv pipeline/legacy/<script> pipeline/`
- Kabhi delete nahi; archive ka faisla Rishabh ka hai.

## Test file pipeline/tests/test_legacy_guard.py (Mercury draft, 18 test)

```python
import sys
import os
import tempfile
import unittest
from unittest import mock

try:
    from pipeline import legacy_guard
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import legacy_guard


class FakeOpener:
    """Callable that returns a context manager simulating a URL response."""

    def __init__(self, status=200, data=b"", exc=None):
        self.status = status
        self.data = data
        self.exc = exc
        self.calls = 0

    def __call__(self, req, timeout=None):
        self.calls += 1
        return self

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        return False

    def read(self, n=-1):
        if self.exc is not None:
            raise self.exc
        if n == -1 or n >= len(self.data):
            return self.data
        return self.data[:n]


class TestLegacyGuard(unittest.TestCase):

    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.tmp = self.tempdir.name
        self.path = os.path.join(self.tmp, "test.bin")
        self.addCleanup(self.tempdir.cleanup)

    # ---------- LEGACY_SCRIPTS ----------

    def test_legacy_scripts_length_and_make_reel_excluded(self):
        self.assertEqual(len(legacy_guard.LEGACY_SCRIPTS), 21)
        self.assertNotIn("make_reel.py", legacy_guard.LEGACY_SCRIPTS)

    # ---------- require_legacy_optin ----------

    def test_require_legacy_optin_not_mapping_raises(self):
        with self.assertRaises(RuntimeError):
            legacy_guard.require_legacy_optin("script.py", env=None)

    def test_require_legacy_optin_wrong_env_raises(self):
        with self.assertRaises(RuntimeError):
            legacy_guard.require_legacy_optin("script.py", env={})

    def test_require_legacy_optin_correct_no_error(self):
        legacy_guard.require_legacy_optin(
            "script.py", env={"CM_ALLOW_LEGACY_MAKE": "1"}
        )

    # ---------- safe_fetch URL/host/path validation ----------

    def test_safe_fetch_http_scheme_rejected(self):
        opener = FakeOpener()
        with self.assertRaises(RuntimeError):
            legacy_guard.safe_fetch(
                "http://translate.google.com/x", self.path, opener=opener
            )
        self.assertEqual(opener.calls, 0)

    def test_safe_fetch_disallowed_host_rejected(self):
        opener = FakeOpener()
        with self.assertRaises(RuntimeError):
            legacy_guard.safe_fetch(
                "https://example.com/x", self.path, opener=opener
            )
        self.assertEqual(opener.calls, 0)

    def test_safe_fetch_userinfo_rejected(self):
        opener = FakeOpener()
        with self.assertRaises(RuntimeError):
            legacy_guard.safe_fetch(
                "https://user:pass@translate.google.com/x", self.path, opener=opener
            )
        self.assertEqual(opener.calls, 0)

    def test_safe_fetch_bad_port_rejected(self):
        opener = FakeOpener()
        with self.assertRaises(RuntimeError):
            legacy_guard.safe_fetch(
                "https://translate.google.com:99999/x", self.path, opener=opener
            )
        self.assertEqual(opener.calls, 0)

    def test_safe_fetch_crlf_rejected(self):
        opener = FakeOpener()
        with self.assertRaises(RuntimeError):
            legacy_guard.safe_fetch(
                "https://translate.google.com/x\r\nEvil", self.path, opener=opener
            )
        self.assertEqual(opener.calls, 0)

    def test_safe_fetch_symlink_path_rejected(self):
        # Create a symlink pointing to a real file
        real = os.path.join(self.tmp, "real.bin")
        with open(real, "wb") as f:
            f.write(b"real")
        symlink = os.path.join(self.tmp, "link.bin")
        os.symlink(real, symlink)
        opener = FakeOpener()
        with self.assertRaises(RuntimeError):
            legacy_guard.safe_fetch(
                "https://translate.google.com/x", symlink, opener=opener
            )
        self.assertEqual(opener.calls, 0)

    # ---------- safe_fetch cache/min_size ----------

    def test_safe_fetch_cache_hit_no_opener(self):
        # Create existing file with size > min_size (default 5000)
        with open(self.path, "wb") as f:
            f.write(b"x" * 6000)
        opener = FakeOpener()
        # Default min_size=5000, so cache should be hit
        legacy_guard.safe_fetch("https://translate.google.com/x", self.path, opener=opener)
        self.assertEqual(opener.calls, 0)

    def test_safe_fetch_bool_min_size_rejected(self):
        opener = FakeOpener()
        with self.assertRaises(RuntimeError):
            legacy_guard.safe_fetch(
                "https://translate.google.com/x", self.path, min_size=True, opener=opener
            )
        self.assertEqual(opener.calls, 0)

    # ---------- safe_fetch response size/status ----------

    def test_safe_fetch_response_too_large_writes_nothing(self):
        # Monkeypatch MAX_BYTES to a small value
        with mock.patch.object(legacy_guard, "MAX_BYTES", 1000):
            data = b"x" * 1001
            opener = FakeOpener(data=data)
            with self.assertRaises(RuntimeError):
                legacy_guard.safe_fetch(
                    "https://translate.google.com/x", self.path, min_size=10, opener=opener
                )
            self.assertFalse(os.path.exists(self.path))
        self.assertEqual(opener.calls, 1)

    def test_safe_fetch_response_below_min_size_error_host_only(self):
        # URL with query to ensure query is not in error message
        url = "https://images.pexels.com/photo?foo=bar"
        opener = FakeOpener(data=b"small")
        with self.assertRaises(RuntimeError) as cm:
            legacy_guard.safe_fetch(url, self.path, min_size=100, opener=opener)
        self.assertIn("images.pexels.com", str(cm.exception))
        self.assertNotIn("foo=bar", str(cm.exception))
        self.assertEqual(opener.calls, 1)

    def test_safe_fetch_non_200_rejected(self):
        opener = FakeOpener(status=404, data=b"not found")
        with self.assertRaises(RuntimeError):
            legacy_guard.safe_fetch(
                "https://translate.google.com/x", self.path, opener=opener
            )
        self.assertEqual(opener.calls, 1)

    # ---------- safe_fetch atomic write and old file intact ----------

    def test_safe_fetch_atomic_write_creates_file(self):
        opener = FakeOpener(data=b"content" * 1000)
        legacy_guard.safe_fetch(
            "https://translate.google.com/x", self.path, min_size=10, opener=opener
        )
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), b"content" * 1000)

    def test_safe_fetch_failure_leaves_old_file_intact(self):
        old_data = b"old data" * 100
        with open(self.path, "wb") as f:
            f.write(old_data)
        # Use non-200 to cause failure
        opener = FakeOpener(status=500, data=b"error")
        with self.assertRaises(RuntimeError):
            legacy_guard.safe_fetch(
                "https://translate.google.com/x", self.path, opener=opener
            )
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), old_data)

    # ---------- safe_fetch opener exception scrubbing ----------

    def test_safe_fetch_opener_exception_scrubbed(self):
        # Simulate an underlying exception (e.g., connection error)
        opener = FakeOpener(exc=ConnectionError("boom"))
        with self.assertRaises(RuntimeError) as cm:
            legacy_guard.safe_fetch(
                "https://translate.google.com/x", self.path, opener=opener
            )
        self.assertIn("translate.google.com", str(cm.exception))
        self.assertNotIn("boom", str(cm.exception))
        self.assertEqual(opener.calls, 1)


if __name__ == "__main__":
    unittest.main()
```

## Muse verification (asal run, draft copy par)

- Independent probe 36/36 PASS: optin exact "1" pass, missing/true/yes/1/True/" 1"
  block, env non-Mapping block, cache-hit zero network, symlink block, http/evil-host/
  userinfo/port-8443/CRLF/space/subdomain/bad-port sab network se pehle block,
  bool min_size/timeout block, undersize error mein query leak nahi, oversize par
  kuch write nahi, non-200 block, fail par purani file barkarar, opener exception
  scrubbed, plain-object response, temp leftover nahi, redirect handler None.
- Mercury test file draft copy par 18/18 OK (python3 -m unittest).
- Import/guard simulation: root se aur pipeline/ andar se, bina optin exit=1
  RuntimeError, CM_ALLOW_LEGACY_MAKE=1 par chala.
- Asal network run nahi hua (fake opener har jagah); Google/Pexels asal download
  verify nahi hai.

## Apply notes

1. legacy_guard.py + test file naye hain; 3 fetch() replacement aur 21 guard
   snippet chhote patch hain. Guard lagane ke baad purane manual run ke liye
   CM_ALLOW_LEGACY_MAKE=1 chahiye hoga — ye jaan-boojh kar hai.
2. safe_fetch cache-hit se pehle URL validate karta hai (purane fetch se sakht);
   cached file ke saath bhi galat URL block hoga. Callers ke URL sahi hain.
3. Absolute path (/tmp/ttsvenv, fonts, ~/workspace/...) wali kami is draft mein
   nahi sudhri — archive ho jaye toh moot hai; keep-newest scripts ke liye alag kaam.
4. Posting taale band, kuch post/deploy/push nahi hua.
