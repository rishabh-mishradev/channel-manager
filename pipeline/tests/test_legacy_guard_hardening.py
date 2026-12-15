import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), ".."))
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
