"""Gen-images hardening tests (15 Dec 2026, batch22 pair1). Offline, network-zero."""
import base64
import io
import json
import os
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import gen_images

from PIL import Image


class _CleanDead(unittest.TestCase):
    def setUp(self):
        gen_images._dead_routes.clear()

    def tearDown(self):
        gen_images._dead_routes.clear()


def _textured(w, h):
    # Solid rang ab real-photo image gate (flat cartoon/solid) se
    # reject hota hai; success fixture asal photo jaisi textured ho.
    import random
    rnd = random.Random(7)
    im = Image.new("RGB", (w, h))
    im.putdata([(rnd.randrange(256), rnd.randrange(256),
                 rnd.randrange(256)) for _ in range(w * h)])
    return im


def make_image(w, h, fmt="PNG"):
    buf = io.BytesIO()
    _textured(w, h).save(buf, format=fmt)
    return buf.getvalue()


def make_image_with_orientation(w, h, orientation):
    buf = io.BytesIO()
    im = _textured(w, h)
    exif = Image.Exif()
    exif[274] = orientation
    im.save(buf, format="JPEG", exif=exif)
    return buf.getvalue()


def make_b64_image(w, h, fmt="PNG"):
    return base64.b64encode(make_image(w, h, fmt)).decode()


class TestGeometryCheck(unittest.TestCase):
    def test_tiny_image_fails(self):
        img = make_image(65, 66)
        with self.assertRaises(ValueError):
            gen_images._check_geometry(img, 768, 1344)

    def test_square_for_portrait_fails(self):
        img = make_image(768, 768)
        with self.assertRaises(ValueError):
            gen_images._check_geometry(img, 768, 1344)

    def test_wrong_aspect_ratio_fails(self):
        img = make_image(768, 400)
        with self.assertRaises(ValueError):
            gen_images._check_geometry(img, 768, 1344)

    def test_exif_orientation_swapped(self):
        img = make_image_with_orientation(1344, 768, 6)
        iw, ih = gen_images._check_geometry(img, 768, 1344)
        self.assertEqual((iw, ih), (768, 1344))

    def test_exif_orientation_no_swap(self):
        img = make_image_with_orientation(768, 1344, 3)
        iw, ih = gen_images._check_geometry(img, 768, 1344)
        self.assertEqual((iw, ih), (768, 1344))

    def test_valid_portrait_passes(self):
        img = make_image(768, 1344)
        iw, ih = gen_images._check_geometry(img, 768, 1344)
        self.assertEqual((iw, ih), (768, 1344))

    def test_provider_smaller_but_proportional_passes(self):
        img = make_image(512, 896)
        iw, ih = gen_images._check_geometry(img, 768, 1344)
        self.assertEqual((iw, ih), (512, 896))

    def test_bad_data_fails(self):
        with self.assertRaises(ValueError):
            gen_images._check_geometry(b"not an image", 768, 1344)


class TestPromptValidation(unittest.TestCase):
    def test_bidi_override_rejected(self):
        with self.assertRaises(ValueError):
            gen_images._validate_common("test\u202Eevil", 768, 1344, 42)

    def test_zero_width_space_rejected(self):
        with self.assertRaises(ValueError):
            gen_images._validate_common("test\u200Bevil", 768, 1344, 42)

    def test_lone_surrogate_rejected(self):
        with self.assertRaises(ValueError):
            gen_images._validate_common("test\ud800evil", 768, 1344, 42)

    def test_devanagari_zwj_allowed(self):
        prompt = "कर्म\u200Dफल"
        result = gen_images._validate_common(prompt, 768, 1344, 42)
        self.assertEqual(result, prompt)

    def test_devanagari_zwnj_allowed(self):
        prompt = "कर्म\u200Cफल"
        result = gen_images._validate_common(prompt, 768, 1344, 42)
        self.assertEqual(result, prompt)

    def test_lrm_rejected(self):
        with self.assertRaises(ValueError):
            gen_images._validate_common("test\u200Eevil", 768, 1344, 42)

    def test_negative_seed_rejected(self):
        with self.assertRaises(ValueError):
            gen_images._validate_common("test", 768, 1344, -1)

    def test_huge_seed_rejected(self):
        with self.assertRaises(ValueError):
            gen_images._validate_common("test", 768, 1344, 10**30)

    def test_zero_seed_ok(self):
        gen_images._validate_common("test", 768, 1344, 0)

    def test_max_seed_ok(self):
        gen_images._validate_common("test", 768, 1344, gen_images.MAX_SEED)


class TestScrubSecrets(unittest.TestCase):
    def test_colon_style_key(self):
        text = "api_key: sk-1234567890abcdef"
        result = gen_images._scrub_secrets(text)
        self.assertNotIn("sk-1234567890abcdef", result)
        self.assertIn("[REDACTED]", result)

    def test_colon_style_secret(self):
        text = "secret: mypassword123"
        result = gen_images._scrub_secrets(text)
        self.assertNotIn("mypassword123", result)

    def test_github_token(self):
        text = "token ghp_" + "A" * 36
        result = gen_images._scrub_secrets(text)
        self.assertNotIn("ghp_", result)

    def test_openai_token(self):
        text = "token gsk_" + "B" * 20
        result = gen_images._scrub_secrets(text)
        self.assertNotIn("gsk_", result)

    def test_google_api_key(self):
        text = "key AIza" + "C" * 35
        result = gen_images._scrub_secrets(text)
        self.assertNotIn("AIza", result)

    def test_url_userinfo(self):
        text = "https://user:pass@example.com/path"
        result = gen_images._scrub_secrets(text)
        self.assertNotIn("user:pass", result)
        self.assertIn("[REDACTED]", result)

    def test_normal_text_preserved(self):
        text = "The quick brown fox jumps over the lazy dog"
        result = gen_images._scrub_secrets(text)
        self.assertEqual(result, text)

    def test_bearer_redacted(self):
        text = "Authorization: Bearer abc123XYZ"
        result = gen_images._scrub_secrets(text)
        self.assertNotIn("abc123XYZ", result)


class TestRouteTampering(_CleanDead):
    def test_unknown_route_rejected(self):
        original = list(gen_images.ROUTES)
        try:
            fake_fn = lambda prompt, seed=42: make_image(768, 1344)
            gen_images.ROUTES[0] = ("openai_paid", fake_fn)
            with tempfile.TemporaryDirectory() as tmpdir:
                out = os.path.join(tmpdir, "out.png")
                with self.assertRaises(RuntimeError):
                    gen_images.generate("test prompt", out, seed=42)
        finally:
            gen_images.ROUTES[:] = original

    def test_known_name_tampered_fn_rejected(self):
        original = list(gen_images.ROUTES)
        try:
            fake_fn = lambda prompt, seed=42: make_image(768, 1344)
            gen_images.ROUTES[0] = ("cloudflare", fake_fn)
            with tempfile.TemporaryDirectory() as tmpdir:
                out = os.path.join(tmpdir, "out.png")
                with self.assertRaises(RuntimeError):
                    gen_images.generate("test prompt", out, seed=42)
        finally:
            gen_images.ROUTES[:] = original

    def test_generate_geometry_check_independent_of_route(self):
        # Same fn object in ROUTES and _KNOWN_ROUTE_FNS (tamper check
        # passes), but it returns a square image: generate()'s own
        # geometry check must reject it.
        bad_fn = lambda prompt, seed=42: make_image(100, 100)
        with patch.object(gen_images, "ROUTES", [("cloudflare", bad_fn)]), \
             patch.dict(gen_images._KNOWN_ROUTE_FNS, {"cloudflare": bad_fn}):
            with tempfile.TemporaryDirectory() as tmpdir:
                out = os.path.join(tmpdir, "out.png")
                with self.assertRaises(RuntimeError):
                    gen_images.generate("test prompt", out, seed=42)
                self.assertFalse(os.path.exists(out))

    def test_routes_not_iterable_rejected(self):
        with patch.object(gen_images, "ROUTES", 42):
            with tempfile.TemporaryDirectory() as tmpdir:
                out = os.path.join(tmpdir, "out.png")
                with self.assertRaises(RuntimeError):
                    gen_images.generate("test prompt", out, seed=42)


class TestGenerateSuccess(_CleanDead):
    def test_generate_success_cloudflare(self):
        img = make_image(768, 1344)
        img_b64 = base64.b64encode(img).decode()
        resp = json.dumps({"result": {"image": img_b64}}).encode()

        with tempfile.TemporaryDirectory() as tmpdir:
            out = os.path.join(tmpdir, "out.png")
            with patch.object(gen_images, "_multipart_form", return_value=(b"body", "boundary")), \
                 patch.object(gen_images, "_urlopen", return_value=resp), \
                 patch.dict(os.environ, {
                     "CLOUDFLARE_ACCOUNT_ID": "abc123",
                     "CLOUDFLARE_API_TOKEN": "tok123",
                 }):
                result = gen_images.generate("test prompt", out, seed=42)
                self.assertEqual(result, "cloudflare")
                self.assertTrue(os.path.exists(out))
                with open(out + ".json") as f:
                    sidecar = json.load(f)
                self.assertEqual(sidecar["route"], "cloudflare")
                self.assertEqual(sidecar["model"], "flux-2-klein-4b")
                self.assertEqual(sidecar["width"], 768)
                self.assertEqual(sidecar["height"], 1344)

    def test_cloudflare_no_older_model_fallback(self):
        # Copilot 18 Dec: FLUX.2 fail ho toh flux-1 par chup-chaap
        # nahi girna — wajah ke saath rukna hai, proof jhootha nahi
        calls = []
        def fake_urlopen(url, *args, **kwargs):
            calls.append(url)
            raise urllib.error.HTTPError(
                url, 500, "Internal Server Error", None, None)

        with tempfile.TemporaryDirectory() as tmpdir:
            out = os.path.join(tmpdir, "out.png")
            with patch.object(gen_images, "_multipart_form", return_value=(b"body", "boundary")), \
                 patch.object(gen_images, "_urlopen", side_effect=fake_urlopen), \
                 patch.dict(os.environ, {
                     "CLOUDFLARE_ACCOUNT_ID": "abc123",
                     "CLOUDFLARE_API_TOKEN": "tok123",
                 }):
                with self.assertRaises(RuntimeError) as ctx:
                    gen_images.generate("test prompt", out, seed=42)
                # 19 Dec audit: Schnell fallback band (proof gate
                # reject karta tha, quota barbaad) -- ek hi call,
                # backup Agnes hai.
                self.assertIn("flux-2-klein-4b failed",
                              str(ctx.exception))
                self.assertEqual(len(calls), 1)
                self.assertIn("flux-2-klein-4b", calls[0])


class TestOutputPathSafety(unittest.TestCase):
    def test_symlink_refused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = os.path.join(tmpdir, "target.png")
            link = os.path.join(tmpdir, "link.png")
            os.symlink(target, link)
            with self.assertRaises(ValueError):
                gen_images._check_safe_path(link)

    def test_hardlink_refused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            src = os.path.join(tmpdir, "src.png")
            with open(src, "wb") as f:
                f.write(b"data")
            hard = os.path.join(tmpdir, "hard.png")
            os.link(src, hard)
            with self.assertRaises(ValueError):
                gen_images._check_safe_path(hard)

    def test_env_file_refused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            env_path = os.path.join(tmpdir, ".env")
            with self.assertRaises(ValueError):
                gen_images._check_safe_path(env_path)

    def test_normal_path_ok(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = os.path.join(tmpdir, "out.png")
            gen_images._check_safe_path(p)

    def test_replace_with_backup_refuses_symlink(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = os.path.join(tmpdir, "target.png")
            link = os.path.join(tmpdir, "link.png")
            os.symlink(target, link)
            backups = {}
            with self.assertRaises(ValueError):
                gen_images._replace_with_backup(link, b"data", backups)
            self.assertFalse(os.path.exists(target))


class TestDeadRoutes(_CleanDead):
    def test_config_error_not_permanent(self):
        self.assertFalse(gen_images._is_permanent(gen_images._ConfigError("missing creds")))

    def test_http_401_permanent(self):
        exc = urllib.error.HTTPError("url", 401, "Unauthorized", None, None)
        self.assertTrue(gen_images._is_permanent(exc))

    def test_http_500_not_permanent(self):
        exc = urllib.error.HTTPError("url", 500, "Internal Server Error", None, None)
        self.assertFalse(gen_images._is_permanent(exc))

    def test_dead_route_expires(self):
        gen_images._dead_routes["cloudflare"] = time.time() - gen_images.DEAD_ROUTE_TTL - 10
        with patch.object(gen_images, "ROUTES", [("cloudflare", gen_images.cloudflare)]), patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                gen_images.generate("ek ladka park mein", os.path.join(tempfile.mkdtemp(), "x.png"))
        self.assertNotIn("cloudflare", gen_images._dead_routes)

    def test_dead_route_recent_blocks(self):
        gen_images._dead_routes["cloudflare"] = time.time()
        with patch.object(gen_images, "ROUTES",
                          [("cloudflare", gen_images.cloudflare)]), \
             patch.dict(os.environ, {}, clear=True):
            with tempfile.TemporaryDirectory() as tmpdir:
                with self.assertRaises(RuntimeError) as cm:
                    gen_images.generate("ek ladka park mein",
                                        os.path.join(tmpdir, "x.png"))
        self.assertIn("skipped (permanent failure)", str(cm.exception))
        self.assertIn("cloudflare", gen_images._dead_routes)

    def test_wrapped_http_401_permanent(self):
        # cloudflare() wraps fallback HTTPError in RuntimeError.
        inner = urllib.error.HTTPError("url", 401, "Unauthorized", None, None)
        try:
            try:
                raise inner
            except urllib.error.HTTPError as exc:
                raise RuntimeError("cloudflare: primary and fallback failed") from exc
        except RuntimeError as wrapped:
            self.assertTrue(gen_images._is_permanent(wrapped))


class TestRedirectHandler(unittest.TestCase):
    def test_cross_host_authorization_stripped(self):
        handler = gen_images._SafeRedirectHandler()
        req = urllib.request.Request(
            "https://api.example.com/v1/images",
            headers={"Authorization": "Bearer token123"}
        )
        fp = MagicMock()
        new_req = handler.redirect_request(
            req, fp, 302, "Found", {}, "https://other-host.com/v1/images"
        )
        self.assertIsNotNone(new_req)
        headers = dict(new_req.header_items())
        self.assertNotIn("Authorization", headers)

    def test_same_host_authorization_kept(self):
        handler = gen_images._SafeRedirectHandler()
        req = urllib.request.Request(
            "https://api.example.com/v1/images",
            headers={"Authorization": "Bearer token123"}
        )
        fp = MagicMock()
        new_req = handler.redirect_request(
            req, fp, 302, "Found", {}, "https://api.example.com/v2/images"
        )
        self.assertIsNotNone(new_req)
        headers = dict(new_req.header_items())
        self.assertIn("Authorization", headers)


class TestOvhPollinationsGeometry(unittest.TestCase):
    def test_ovh_geometry_check_present(self):
        img = make_image(1024, 1536)
        img_b64 = base64.b64encode(img).decode()
        resp = json.dumps({"data": [{"b64_json": img_b64}]}).encode()

        with patch.object(gen_images, "_post", return_value=resp):
            result = gen_images.ovh("test prompt", w=768, h=1344, seed=42)
            self.assertEqual(result, img)

    def test_ovh_wrong_geometry_fails(self):
        img = make_image(768, 768)
        img_b64 = base64.b64encode(img).decode()
        resp = json.dumps({"data": [{"b64_json": img_b64}]}).encode()

        with patch.object(gen_images, "_post", return_value=resp):
            with self.assertRaises(ValueError):
                gen_images.ovh("test prompt", w=768, h=1344, seed=42)

    def test_pollinations_geometry_check_present(self):
        img = make_image(768, 1344)
        with patch.object(gen_images, "_urlopen", return_value=img), \
             patch.object(gen_images, "_last_pollinations", 0.0):
            result = gen_images.pollinations("test prompt", w=768, h=1344, seed=42)
            self.assertEqual(result, img)

    def test_pollinations_wrong_geometry_fails(self):
        img = make_image(100, 100)
        with patch.object(gen_images, "_urlopen", return_value=img), \
             patch.object(gen_images, "_last_pollinations", 0.0):
            with self.assertRaises(ValueError):
                gen_images.pollinations("test prompt", w=768, h=1344, seed=42)


class TestSeedValidationInRoutes(unittest.TestCase):
    def test_cloudflare_negative_seed_rejected(self):
        with self.assertRaises(ValueError):
            gen_images.cloudflare("test", seed=-5)

    def test_zhipu_image_route_hata_hua(self):
        # 17 Dec: Zhipu image band. 19 Dec Rishabh jad: backup
        # route bina run ruk gaya -- Agnes free backup joda,
        # quality gate wahi. Zhipu ab bhi band hai.
        self.assertFalse(hasattr(gen_images, "zhipu"))
        self.assertNotIn("zhipu", [n for n, _ in gen_images.ROUTES])
        self.assertEqual(gen_images.PHOTO_QUALITY_ROUTES,
                         {"cloudflare", "agnes"})

    def test_generate_negative_seed_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            out = os.path.join(tmpdir, "out.png")
            with self.assertRaises(ValueError):
                gen_images.generate("test prompt", out, seed=-1)


class TestScenePrompt(unittest.TestCase):
    def test_scene_prompt_bidi_rejected(self):
        with self.assertRaises(ValueError):
            gen_images.scene_prompt("test\u202Eevil")

    def test_scene_prompt_normal_ok(self):
        result = gen_images.scene_prompt("a person in a park")
        self.assertIsInstance(result, str)
        self.assertTrue(len(result) > 0)


if __name__ == "__main__":
    unittest.main()
