import os
import re
import tempfile
import unittest

import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import media_host


class TestHostValidation(unittest.TestCase):
    """validate_public_url host jaanch — numeric IP roop, encoded bypass."""

    def _assert_blocked(self, url):
        result = media_host.validate_public_url(url)
        self.assertFalse(result["ok"], f"expected blocked: {url}")
        self.assertTrue(result["problems"], f"expected problems: {url}")

    def _assert_allowed(self, url):
        result = media_host.validate_public_url(url)
        self.assertTrue(result["ok"], f"expected allowed: {url} -> {result['problems']}")

    # --- asal public IP / naam wala host ---

    def test_public_ip_literal_allowed(self):
        self._assert_allowed("https://8.8.8.8/video.mp4")

    def test_named_host_allowed(self):
        self._assert_allowed("https://example.com/video.mp4")

    def test_litter_catbox_moe_allowed(self):
        self._assert_allowed("https://litter.catbox.moe/video.mp4")

    # --- numeric IP roop ---

    def test_integer_ip_blocked(self):
        self._assert_blocked("https://2130706433/video.mp4")  # 127.0.0.1

    def test_octal_ip_blocked(self):
        self._assert_blocked("https://0177.0.0.1/video.mp4")

    def test_octal_integer_blocked(self):
        self._assert_blocked("https://017700000001/video.mp4")  # 127.0.0.1

    def test_hex_ip_blocked(self):
        self._assert_blocked("https://0x7f000001/video.mp4")

    def test_hex_dotted_ip_blocked(self):
        self._assert_blocked("https://0x7f.0.0.1/video.mp4")

    def test_dotted_short_blocked(self):
        self._assert_blocked("https://127.1/video.mp4")  # 127.0.0.1

    def test_dotted_short_3part_blocked(self):
        self._assert_blocked("https://127.0.1/video.mp4")  # 127.0.0.1

    # --- reserved / special ranges ---

    def test_cgnat_blocked(self):
        self._assert_blocked("https://100.64.0.1/video.mp4")

    def test_multicast_blocked(self):
        self._assert_blocked("https://224.0.0.1/video.mp4")

    def test_reserved_blocked(self):
        self._assert_blocked("https://240.0.0.1/video.mp4")

    def test_unspecified_blocked(self):
        self._assert_blocked("https://0.0.0.1/video.mp4")

    def test_documentation_blocked(self):
        self._assert_blocked("https://192.0.2.1/video.mp4")

    def test_private_blocked(self):
        self._assert_blocked("https://10.0.0.1/video.mp4")

    def test_loopback_blocked(self):
        self._assert_blocked("https://127.0.0.1/video.mp4")

    def test_link_local_blocked(self):
        self._assert_blocked("https://169.254.0.1/video.mp4")

    # --- percent-encoded host ---

    def test_percent_encoded_host_blocked(self):
        self._assert_blocked("https://%31%32%37.0.0.1/video.mp4")  # 127.0.0.1

    def test_percent_encoded_loopback_blocked(self):
        self._assert_blocked("https://%31%32%37%2e%30%2e%30%2e%31/video.mp4")

    def test_percent_encoded_integer_blocked(self):
        self._assert_blocked("https://%32%31%33%30%37%30%36%34%33%33/video.mp4")  # 2130706433

    def test_private_blocked_encoded(self):
        self._assert_blocked("https://%31%30%2e%30%2e%30%2e%31/video.mp4")  # 10.0.0.1

    # --- forbidden host encoded bypass ---

    def test_encoded_dot_forbidden_bypass(self):
        self._assert_blocked("https://evil%2efbcdn.net/video.mp4")

    def test_encoded_forbidden_host(self):
        self._assert_blocked("https://%66%62%63%64%6e%2e%6e%65%74/video.mp4")  # fbcdn.net

    def test_encoded_drive_host(self):
        self._assert_blocked("https://drive%2egoogle%2ecom/video.mp4")

    # --- basic blocks ---

    def test_localhost_blocked(self):
        self._assert_blocked("https://localhost/video.mp4")

    def test_local_suffix_blocked(self):
        self._assert_blocked("https://foo.local/video.mp4")

    def test_drive_blocked(self):
        self._assert_blocked("https://drive.google.com/video.mp4")

    def test_fbcdn_blocked(self):
        self._assert_blocked("https://scontent.fbcdn.net/video.mp4")

    def test_http_blocked(self):
        self._assert_blocked("http://example.com/video.mp4")

    # --- opener mock ---

    def test_opener_content_type_video_ok(self):
        def fake_opener(url):
            return (200, {"Content-Type": "video/mp4"})

        result = media_host.validate_public_url(
            "https://example.com/v.mp4", opener=fake_opener
        )
        self.assertTrue(result["ok"])

    def test_opener_content_type_text_html_blocked(self):
        def fake_opener(url):
            return (200, {"Content-Type": "text/html"})

        result = media_host.validate_public_url(
            "https://example.com/v.mp4", opener=fake_opener
        )
        self.assertFalse(result["ok"])


class TestSupabaseSignedUrl(unittest.TestCase):
    """supabase_signed_url — signedURL verification."""

    BASE = "https://abc123.supabase.co"
    KEY = "test-service-key-123"
    BUCKET = "media-temp"
    OBJECT = "generation/seg/reel.mp4"

    def _env(self, **overrides):
        env = {
            "SUPABASE_URL": self.BASE,
            "SUPABASE_SERVICE_KEY": self.KEY,
            "SUPABASE_MEDIA_BUCKET": self.BUCKET,
        }
        env.update(overrides)
        return env

    def _opener(self, signed_url):
        def fake_opener(url, payload, headers):
            return {"signedURL": signed_url}

        return fake_opener

    def _call(self, signed_url, env=None):
        return media_host.supabase_signed_url(
            self.OBJECT,
            expires_in=7200,
            env=env or self._env(),
            opener=self._opener(signed_url),
        )

    # --- valid forms ---

    def test_valid_absolute_signed_url_ok(self):
        signed = f"{self.BASE}/storage/v1/object/sign/{self.BUCKET}/{self.OBJECT}?token=t123"
        result = self._call(signed)
        self.assertNotIn("error", result)
        self.assertEqual(result["url"], signed)

    def test_relative_object_sign_path_ok(self):
        signed = f"/object/sign/{self.BUCKET}/{self.OBJECT}?token=t123"
        result = self._call(signed)
        self.assertNotIn("error", result)
        self.assertEqual(
            result["url"],
            f"{self.BASE}/storage/v1/object/sign/{self.BUCKET}/{self.OBJECT}?token=t123",
        )

    def test_relative_storage_path_ok(self):
        signed = f"/storage/v1/object/sign/{self.BUCKET}/{self.OBJECT}?token=t123"
        result = self._call(signed)
        self.assertNotIn("error", result)

    def test_simple_object_path_ok(self):
        obj = "a.mp4"
        signed = f"{self.BASE}/storage/v1/object/sign/{self.BUCKET}/{obj}?token=t123"
        result = media_host.supabase_signed_url(
            obj, expires_in=7200, env=self._env(), opener=self._opener(signed)
        )
        self.assertNotIn("error", result)

    def test_role_key_fallback(self):
        env = {
            "SUPABASE_URL": self.BASE,
            "SUPABASE_SERVICE_ROLE_KEY": "role-key-456",
            "SUPABASE_MEDIA_BUCKET": self.BUCKET,
        }
        signed = f"{self.BASE}/storage/v1/object/sign/{self.BUCKET}/{self.OBJECT}?token=t123"
        result = self._call(signed, env=env)
        self.assertNotIn("error", result)

    # --- bucket / object mismatch ---

    def test_wrong_bucket_rejected(self):
        signed = f"{self.BASE}/storage/v1/object/sign/other-bucket/{self.OBJECT}?token=t123"
        result = self._call(signed)
        self.assertIn("error", result)

    def test_wrong_object_path_rejected(self):
        signed = f"{self.BASE}/storage/v1/object/sign/{self.BUCKET}/other.mp4?token=t123"
        result = self._call(signed)
        self.assertIn("error", result)

    def test_traversal_in_object_rejected(self):
        signed = f"{self.BASE}/storage/v1/object/sign/{self.BUCKET}/../secret.mp4?token=t123"
        result = self._call(signed)
        self.assertIn("error", result)

    def test_traversal_encoded_rejected(self):
        signed = f"{self.BASE}/storage/v1/object/sign/{self.BUCKET}/%2e%2e/secret.mp4?token=t123"
        result = self._call(signed)
        self.assertIn("error", result)

    # --- structural issues ---

    def test_fragment_rejected(self):
        signed = f"{self.BASE}/storage/v1/object/sign/{self.BUCKET}/{self.OBJECT}?token=t123#frag"
        result = self._call(signed)
        self.assertIn("error", result)

    def test_missing_token_rejected(self):
        signed = f"{self.BASE}/storage/v1/object/sign/{self.BUCKET}/{self.OBJECT}"
        result = self._call(signed)
        self.assertIn("error", result)

    def test_empty_token_rejected(self):
        signed = f"{self.BASE}/storage/v1/object/sign/{self.BUCKET}/{self.OBJECT}?token="
        result = self._call(signed)
        self.assertIn("error", result)

    def test_userinfo_rejected(self):
        signed = (
            f"https://user:pass@abc123.supabase.co/storage/v1/object/sign/"
            f"{self.BUCKET}/{self.OBJECT}?token=t123"
        )
        result = self._call(signed)
        self.assertIn("error", result)

    def test_different_host_rejected(self):
        signed = f"https://evil.example.com/storage/v1/object/sign/{self.BUCKET}/{self.OBJECT}?token=t123"
        result = self._call(signed)
        self.assertIn("error", result)

    def test_http_signed_url_rejected(self):
        signed = f"http://abc123.supabase.co/storage/v1/object/sign/{self.BUCKET}/{self.OBJECT}?token=t123"
        result = self._call(signed)
        self.assertIn("error", result)

    def test_backslash_rejected(self):
        signed = f"{self.BASE}/storage/v1/object/sign/{self.BUCKET}/{self.OBJECT}?token=t123\\evil"
        result = self._call(signed)
        self.assertIn("error", result)

    # --- env issues ---

    def test_empty_env_error(self):
        result = media_host.supabase_signed_url(
            self.OBJECT, expires_in=7200, env={}, opener=self._opener("")
        )
        self.assertIn("error", result)

    def test_missing_key_error(self):
        env = {"SUPABASE_URL": self.BASE}
        result = media_host.supabase_signed_url(
            self.OBJECT, expires_in=7200, env=env, opener=self._opener("")
        )
        self.assertIn("error", result)

    def test_expires_in_range(self):
        result = media_host.supabase_signed_url(
            self.OBJECT, expires_in=100, env=self._env(), opener=self._opener("")
        )
        self.assertIn("error", result)


class TestIgContainerPayload(unittest.TestCase):
    """ig_container_payload — caption hashtag/location_id limits."""

    def test_valid_payload(self):
        result = media_host.ig_container_payload(
            "123456789", "hello world", video_url="https://example.com/v.mp4"
        )
        self.assertEqual(result["params"]["media_type"], "REELS")
        self.assertEqual(result["params"]["video_url"], "https://example.com/v.mp4")

    def test_30_hashtags_ok(self):
        caption = " ".join(f"#tag{i}" for i in range(30))
        result = media_host.ig_container_payload(
            "123456789", caption, video_url="https://example.com/v.mp4"
        )
        self.assertEqual(result["params"]["caption"], caption)

    def test_31_hashtags_rejected(self):
        caption = " ".join(f"#tag{i}" for i in range(31))
        with self.assertRaises(ValueError):
            media_host.ig_container_payload(
                "123456789", caption, video_url="https://example.com/v.mp4"
            )

    def test_location_id_digit_limit_rejected(self):
        with self.assertRaises(ValueError):
            media_host.ig_container_payload(
                "123456789", "test", video_url="https://example.com/v.mp4",
                location_id="1" * 21,
            )

    def test_location_id_valid(self):
        result = media_host.ig_container_payload(
            "123456789", "test", video_url="https://example.com/v.mp4",
            location_id="123456789012",
        )
        self.assertEqual(result["params"]["location_id"], "123456789012")

    def test_location_id_non_digit_rejected(self):
        with self.assertRaises(ValueError):
            media_host.ig_container_payload(
                "123456789", "test", video_url="https://example.com/v.mp4",
                location_id="abc123",
            )

    def test_ig_user_id_validation(self):
        with self.assertRaises(ValueError):
            media_host.ig_container_payload(
                "123", "test", video_url="https://example.com/v.mp4"
            )

    def test_resumable_no_video_url(self):
        result = media_host.ig_container_payload(
            "123456789", "test", resumable=True
        )
        self.assertEqual(result["params"]["upload_type"], "resumable")
        self.assertNotIn("video_url", result["params"])


class TestLitterboxUpload(unittest.TestCase):
    """litterbox_upload — fname cleanup."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)

    def _make_file(self, name):
        path = os.path.join(self.tmpdir.name, name)
        with open(path, "wb") as f:
            f.write(b"test data")
        return path

    def _capture_fname(self, path):
        captured = {}

        def fake_opener(url, body, headers):
            m = re.search(rb'filename="([^"]*)"', body)
            if m:
                captured["fname"] = m.group(1).decode("utf-8", errors="replace")
            return "https://litter.catbox.moe/abc123.mp4"

        result = media_host.litterbox_upload(path, retention="72h", opener=fake_opener)
        self.assertEqual(result["url"], "https://litter.catbox.moe/abc123.mp4")
        return captured.get("fname", "")

    def test_bidi_chars_removed(self):
        path = self._make_file("test\u202eevil.mp4")
        fname = self._capture_fname(path)
        self.assertNotIn("\u202e", fname)
        self.assertIn("evil", fname)

    @unittest.skipIf(os.name == "nt", "Windows par control-char filename nahi banta")
    def test_control_chars_removed(self):
        path = self._make_file("test\x01evil.mp4")
        fname = self._capture_fname(path)
        self.assertNotIn("\x01", fname)
        self.assertIn("evil", fname)

    def test_length_cap(self):
        path = self._make_file("a" * 200 + ".mp4")
        fname = self._capture_fname(path)
        # stem capped at 80 + ext
        self.assertLessEqual(len(fname), 85)
        self.assertTrue(fname.startswith("a" * 80))

    @unittest.skipIf(os.name == "nt", "Windows par control-char filename nahi banta")
    def test_empty_stem_defaults_to_reel(self):
        path = self._make_file("\x01\x02.mp4")
        fname = self._capture_fname(path)
        self.assertEqual(fname, "reel.mp4")

    def test_normal_fname_preserved(self):
        path = self._make_file("my_video.mp4")
        fname = self._capture_fname(path)
        self.assertEqual(fname, "my_video.mp4")


class TestApplyCorrections(unittest.TestCase):
    """Apply lane mein mili chook: overflow numeric, IPv6 embedded,
    signed port, unicode ank, base path, upload bucket milan."""

    def _blocked(self, url):
        self.assertFalse(media_host.validate_public_url(url)["ok"], url)

    def test_invalid_numeric_overflow_blocked(self):
        for url in ("https://999.0.0.1/video.mp4",
                    "https://127.0.0.999/video.mp4",
                    "https://4294967296/video.mp4",
                    "https://1.2.3.4.5/video.mp4",
                    "https://0x100000000/video.mp4"):
            self._blocked(url)

    def test_unicode_numeric_host_blocked(self):
        self._blocked("https://\u0967\u0968\u096d.0.0.1/video.mp4")

    def test_localhost_subdomain_blocked(self):
        self._blocked("https://foo.localhost/video.mp4")
        self._blocked("https://localhost.localdomain/video.mp4")

    def test_ipv6_embedded_blocked_public_allowed(self):
        for url in ("https://[64:ff9b::a9fe:a9fe]/video.mp4",
                    "https://[::127.0.0.1]/video.mp4",
                    "https://[2001:0:4136:e378:8000:63bf:3fff:fdd2]/video.mp4",
                    "https://[::ffff:127.0.0.1]/video.mp4"):
            self._blocked(url)
        self.assertTrue(media_host.validate_public_url(
            "https://[2606:4700:4700::1111]/video.mp4")["ok"])

    def test_signed_port_mismatch_rejected(self):
        env = {"SUPABASE_URL": "https://abc123.supabase.co",
               "SUPABASE_SERVICE_KEY": "k",
               "SUPABASE_MEDIA_BUCKET": "media-temp"}
        signed = ("https://abc123.supabase.co:8443/storage/v1/object/sign/"
                  "media-temp/a.mp4?token=t123")
        result = media_host.supabase_signed_url(
            "a.mp4", env=env, opener=lambda u, p, h: {"signedURL": signed})
        self.assertIn("error", result)

    def test_base_path_and_nonstring_url_rejected(self):
        for base in ("https://abc123.supabase.co/custom", 12345):
            env = {"SUPABASE_URL": base, "SUPABASE_SERVICE_KEY": "k"}
            result = media_host.supabase_signed_url(
                "a.mp4", env=env,
                opener=lambda u, p, h: {"signedURL": "/object/sign/media-temp/a.mp4?token=t"})
            self.assertIn("error", result, repr(base))

    def test_unicode_digit_ids_rejected(self):
        with self.assertRaises(ValueError):
            media_host.ig_container_payload(
                "\u0967\u0968\u0969\u096a\u096b", "test",
                video_url="https://example.com/v.mp4")
        with self.assertRaises(ValueError):
            media_host.ig_container_payload(
                "123456789", "test", video_url="https://example.com/v.mp4",
                location_id="\u0967\u0968\u0969")

    def test_upload_media_bucket_env_matches_custom_bucket(self):
        import supabase_sync
        seen = {}
        orig = media_host.supabase_signed_url

        def fake_signed(object_path, expires_in=7200, env=None, opener=None):
            seen["bucket"] = (env or {}).get("SUPABASE_MEDIA_BUCKET")
            seen["object_path"] = object_path
            return {"url": "https://x.supabase.co/storage/v1/object/sign/"
                           + seen["bucket"] + "/" + object_path + "?token=t"}

        media_host.supabase_signed_url = fake_signed
        try:
            with tempfile.TemporaryDirectory() as td:
                path = os.path.join(td, "r.mp4")
                with open(path, "wb") as f:
                    f.write(b"x" * 100)
                client = supabase_sync.SupabaseState(
                    env={"SUPABASE_URL": "https://x.supabase.co",
                         "SUPABASE_SERVICE_ROLE_KEY": "k",
                         "SUPABASE_MEDIA_BUCKET": "env-bucket"},
                    opener=lambda m, u, h, b: (
                        (200, b"x" * 100) if m == "GET" else
                        (200, '[{"name":"r.mp4","metadata":{"size":100}}]'
                         if "/object/list/" in u else "{}")))
                out = client.upload_media(path, "generation/p1/r.mp4",
                                          bucket="custom-bucket")
                self.assertEqual(seen["bucket"], "custom-bucket")
                self.assertEqual(out["bucket"], "custom-bucket")
                self.assertIn("/custom-bucket/", out["url"])
                out2 = client.upload_media(path, "generation/p1/r.mp4")
                self.assertEqual(seen["bucket"], "env-bucket")
                self.assertEqual(out2["bucket"], "env-bucket")
        finally:
            media_host.supabase_signed_url = orig


if __name__ == "__main__":
    unittest.main()
