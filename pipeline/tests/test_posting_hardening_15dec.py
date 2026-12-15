"""posting.py hardening jaanch (15 Dec 2026, batch23).

Mercury draft test adapted: asal import pattern
(sys.path.insert + import posting), asal signature
(_ig_sanitize_status(text, token), _posting_scrub(obj, secrets)),
missing-file par raise nahi — dict error mein sirf basename.
Network bilkul nahi, posting taale chhue nahi.
"""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import posting

JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 8
GIF = b"GIF89a" + b"\x00" * 8


class TestThumbnailPlan(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmpdir, ignore_errors=True)

    def _write(self, name, content):
        path = os.path.join(self.tmpdir, name)
        with open(path, "wb") as f:
            f.write(content)
        return path

    def test_missing_file_error_no_path_leak(self):
        result = posting._thumbnail_plan(
            "/home/secretuser/private/thumb.jpg")
        self.assertEqual(result["status"], "error")
        self.assertNotIn("/home/secretuser", result["error"])
        self.assertIn("thumb.jpg", result["error"])

    def test_plain_text_jpg_rejected(self):
        result = posting._thumbnail_plan(
            self._write("thumb.jpg", b"this is not a jpeg"))
        self.assertEqual(result["status"], "error")
        self.assertIn("JPEG", result["error"])

    def test_jpeg_bytes_png_extension_rejected(self):
        result = posting._thumbnail_plan(self._write("thumb.png", JPEG))
        self.assertEqual(result["status"], "error")
        self.assertIn("PNG", result["error"])

    def test_valid_jpeg_png_gif_planned(self):
        for name, blob, mime in (("a.jpg", JPEG, "image/jpeg"),
                                 ("b.png", PNG, "image/png"),
                                 ("c.gif", GIF, "image/gif")):
            result = posting._thumbnail_plan(self._write(name, blob))
            self.assertEqual(result["status"], "planned", name)
            self.assertEqual(result["content_type"], mime)
            self.assertEqual(result["bytes"], len(blob))

    def test_symlink_refused(self):
        real = self._write("real.jpg", JPEG)
        link = os.path.join(self.tmpdir, "link.jpg")
        try:
            os.symlink(real, link)
        except (OSError, NotImplementedError):
            self.skipTest("symlink is platform par nahi banta")
        result = posting._thumbnail_plan(link)
        self.assertEqual(result["status"], "error")
        self.assertIn("symlink", result["error"])

    def test_hardlink_refused(self):
        real = self._write("real.jpg", JPEG)
        hard = os.path.join(self.tmpdir, "hard.jpg")
        try:
            os.link(real, hard)
        except (OSError, NotImplementedError):
            self.skipTest("hardlink is platform par nahi banta")
        if os.stat(hard).st_nlink <= 1:
            self.skipTest("st_nlink hardlink nahi dikhata (Windows?)")
        result = posting._thumbnail_plan(hard)
        self.assertEqual(result["status"], "error")
        self.assertIn("hardlink", result["error"])

    def test_zero_byte_and_too_large_rejected(self):
        result = posting._thumbnail_plan(self._write("empty.jpg", b""))
        self.assertEqual(result["status"], "error")
        self.assertIn("khaali", result["error"])
        big = os.path.join(self.tmpdir, "big.jpg")
        with open(big, "wb") as f:
            f.write(JPEG)
            f.seek(posting.MAX_THUMBNAIL_BYTES)
            f.write(b"\x00")
        result = posting._thumbnail_plan(big)
        self.assertEqual(result["status"], "error")
        self.assertIn("2 MB", result["error"])


class TestIgSanitizeStatus(unittest.TestCase):
    def test_gsk_and_ghp_redacted(self):
        out = posting._ig_sanitize_status(
            "key gsk_FAKE23def456ghi789jkl012")
        self.assertNotIn("gsk_", out)
        out = posting._ig_sanitize_status(
            "ghp_" + "a" * 36)
        self.assertNotIn("ghp_", out)

    def test_google_api_key_prefix_samet_redacted(self):
        # AIza + 35 char = asal Google key aakar
        key = "AIza" + "Sy" + "A" * 33
        self.assertEqual(len(key), 39)
        out = posting._ig_sanitize_status("key " + key + " end")
        self.assertNotIn("AIza", out)
        self.assertNotIn(key, out)

    def test_telegram_bot_token_redacted(self):
        out = posting._ig_sanitize_status(
            "bot 123456789:FAKE4x5y6z7w8v9u0t1s2r3q4p5o6n7m8l9k0j")
        self.assertNotIn("123456789", out)
        self.assertIn("[REDACTED]", out)

    def test_url_userinfo_redacted(self):
        out = posting._ig_sanitize_status(
            "https://user:pass123@example.com/path")
        self.assertNotIn("user:pass123", out)
        self.assertIn("[REDACTED]@", out)

    def test_explicit_token_param_barkarar(self):
        out = posting._ig_sanitize_status("fail xyz-secret-xyz", "xyz-secret-xyz")
        self.assertNotIn("xyz-secret-xyz", out)

    def test_bidi_removed_zwj_zwnj_kept(self):
        out = posting._ig_sanitize_status(
            "a\u200bb\u200ec\u200fd\u202ee\u200df\u200cg")
        for ch in ("\u200b", "\u200e", "\u200f", "\u202e"):
            self.assertNotIn(ch, out)
        self.assertIn("\u200d", out)
        self.assertIn("\u200c", out)

    def test_lone_surrogate_replaced(self):
        out = posting._ig_sanitize_status("bad\ud800char")
        self.assertNotIn("\ud800", out)
        self.assertIn("\ufffd", out)

    def test_hindi_preserved(self):
        s = "नमस्ते दुनिया"
        self.assertEqual(posting._ig_sanitize_status(s), s)


class TestPostingScrub(unittest.TestCase):
    def test_bytes_set_frozenset_scrubbed(self):
        self.assertEqual(
            posting._posting_scrub(b"token abc", ["token"]),
            b"[REDACTED] abc")
        out = posting._posting_scrub({"secret value", "other"}, ["secret"])
        self.assertIn("[REDACTED] value", out)
        out = posting._posting_scrub(
            frozenset(["secret value", "other"]), ["secret"])
        self.assertIsInstance(out, frozenset)
        self.assertIn("[REDACTED] value", out)

    def test_access_token_key_poori_drop(self):
        out = posting._posting_scrub(
            {"status": "ok", "access_token": "supersecret",
             "nested": {"access_token": "inner", "keep": "value"}},
            ["supersecret"])
        self.assertNotIn("access_token", out)
        self.assertNotIn("access_token", out["nested"])
        self.assertEqual(out["nested"]["keep"], "value")

    def test_depth_cap_and_cycle_no_crash(self):
        obj = []
        for _ in range(30):
            obj = [obj]
        self.assertIn("[MAX_DEPTH]",
                      str(posting._posting_scrub(obj, ["x"])))
        cyc = []
        cyc.append(cyc)
        self.assertIn("[CYCLE]", str(posting._posting_scrub(cyc, ["x"])))

    def test_shared_substructure_cycle_nahi(self):
        shared = ["secret"]
        out = posting._posting_scrub([shared, shared], ["secret"])
        self.assertEqual(out, [["[REDACTED]"], ["[REDACTED]"]])

    def test_tuple_list_banta_hai_dict_scrub(self):
        out = posting._posting_scrub(
            {"key": "token abc", "t": ("token",), 1: "token"}, ["token"])
        self.assertEqual(out["key"], "[REDACTED] abc")
        self.assertEqual(out["t"], ["[REDACTED]"])
        self.assertEqual(out[1], "[REDACTED]")


class TestPostingValidDateString(unittest.TestCase):
    def test_year_seema(self):
        self.assertFalse(posting._posting_valid_date_string("9999-12-31"))
        self.assertFalse(posting._posting_valid_date_string("0001-01-01"))
        self.assertFalse(posting._posting_valid_date_string("1999-12-31"))
        self.assertFalse(posting._posting_valid_date_string("2101-01-01"))
        self.assertTrue(posting._posting_valid_date_string("2000-01-01"))
        self.assertTrue(posting._posting_valid_date_string("2026-12-15"))
        self.assertTrue(posting._posting_valid_date_string("2100-12-31"))

    def test_malformed(self):
        for bad in ("2024-13-01", "2024-01-32", "2024/01/01",
                    "2024-1-1", None, 20241201):
            self.assertFalse(posting._posting_valid_date_string(bad))


if __name__ == "__main__":
    unittest.main()
