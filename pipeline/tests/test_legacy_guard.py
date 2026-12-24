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
        self.assertEqual(len(legacy_guard.LEGACY_SCRIPTS), 0)  # dead katauti 24Dec
        self.assertNotIn("make_reel.py", legacy_guard.LEGACY_SCRIPTS)

    # ---------- require_legacy_optin ----------

    def test_require_legacy_optin_not_mapping_raises(self):
        with self.assertRaises(RuntimeError):
            legacy_guard.require_legacy_optin("make_v4.py", env=None)

    def test_require_legacy_optin_wrong_env_raises(self):
        with self.assertRaises(RuntimeError):
            legacy_guard.require_legacy_optin("make_v4.py", env={})

    def test_require_legacy_optin_correct_no_error(self):
        # dead katauti 24Dec: koi legacy script bacha nahi, sab reject
        with self.assertRaises(RuntimeError):
            legacy_guard.require_legacy_optin(
                "make_v4.py", env={"CM_ALLOW_LEGACY_MAKE": "1"}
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
            f.write(b"ID3" + b"x" * 5997)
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
        opener = FakeOpener(data=b"ID3" + b"content" * 1000)
        legacy_guard.safe_fetch(
            "https://translate.google.com/x", self.path, min_size=10, opener=opener
        )
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), b"ID3" + b"content" * 1000)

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
