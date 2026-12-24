"""IMAGE-RELEVANCE + PHOTO-VS-CARTOON-GATE apply tests (15 Dec 2026).

Offline, network-zero. Sabit karta hai: validate call hota hai,
subject-lock lagta hai (idempotent), flat cartoon/solid output
reject hokar agla route try hota hai, textured/B&W/blurry pass,
multi-line prompt pehle se reject hai (per-line caller ka kaam),
banned prompt direct route tak nahi jata.
Semantic/CLIP relevance sabit NAHI karta — woh NOT VERIFIED hai.
"""
import io
import json
import os
import random
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import gen_images
from real_photo_rules import validate_real_photo_image

from PIL import Image, ImageDraw, ImageFilter


def _bytes(im, fmt="JPEG"):
    buf = io.BytesIO()
    im.save(buf, format=fmt, quality=92)
    return buf.getvalue()


def textured(w=768, h=1344, seed=3):
    rnd = random.Random(seed)
    im = Image.new("RGB", (w, h))
    im.putdata([(rnd.randrange(256), rnd.randrange(256),
                 rnd.randrange(256)) for _ in range(w * h)])
    return _bytes(im)


def flat_cartoon(w=768, h=1344):
    im = Image.new("RGB", (w, h), (135, 206, 235))
    d = ImageDraw.Draw(im)
    d.ellipse([200, 200, 568, 700], fill=(255, 220, 180))
    d.rectangle([0, 900, w, h], fill=(60, 180, 75))
    d.ellipse([500, 80, 700, 280], fill=(255, 235, 0))
    return _bytes(im)


def solid(w=768, h=1344):
    return _bytes(Image.new("RGB", (w, h), (200, 30, 30)))


class TestValidateRealPhotoImage(unittest.TestCase):
    def test_solid_reject(self):
        r = validate_real_photo_image(solid())
        self.assertFalse(r["is_real_photo"])
        self.assertIsNone(r["confidence"])  # calibrated daava nahi

    def test_flat_cartoon_reject(self):
        self.assertFalse(
            validate_real_photo_image(flat_cartoon())["is_real_photo"])

    def test_textured_pass(self):
        self.assertTrue(
            validate_real_photo_image(textured())["is_real_photo"])

    def test_bw_textured_pass(self):
        rnd = random.Random(5)
        im = Image.new("L", (768, 1344))
        im.putdata([rnd.randrange(256) for _ in range(768 * 1344)])
        self.assertTrue(validate_real_photo_image(
            _bytes(im.convert("RGB")))["is_real_photo"])

    def test_blurry_textured_pass(self):
        rnd = random.Random(5)
        im = Image.new("RGB", (768, 1344))
        im.putdata([(rnd.randrange(256), rnd.randrange(256),
                     rnd.randrange(256)) for _ in range(768 * 1344)])
        blurred = im.filter(ImageFilter.GaussianBlur(8))
        self.assertTrue(validate_real_photo_image(
            _bytes(blurred))["is_real_photo"])

    def test_corrupt_fail_closed(self):
        self.assertFalse(
            validate_real_photo_image(b"not an image")["is_real_photo"])
        self.assertFalse(validate_real_photo_image(b"")["is_real_photo"])

    def test_non_bytes_type_error(self):
        with self.assertRaises(TypeError):
            validate_real_photo_image("path/to.jpg")

    def test_banned_prompt_reject(self):
        r = validate_real_photo_image(textured(), "anime girl at station")
        self.assertFalse(r["is_real_photo"])


class TestSubjectLockAndValidate(unittest.TestCase):
    def test_scene_prompt_lock_and_style_once(self):
        p = gen_images.scene_prompt("a red bicycle on a wet street")
        self.assertIn("main subject exactly as described:", p)
        self.assertIn("a red bicycle on a wet street", p)
        self.assertIn("real-life photograph of the exact subject", p)
        self.assertEqual(p.count("main subject exactly"), 1)
        # banned shabd prompt mein ghusa nahi (negative-wording nahi)
        for word in ("painting", "cartoon", "anime"):
            self.assertNotIn(word, p.lower())

    def test_lock_idempotent(self):
        p1 = gen_images.scene_prompt("a street dog near a peepal tree")
        self.assertEqual(gen_images.scene_prompt(p1), p1)
        self.assertEqual(gen_images._subject_lock_prompt(p1), p1)

    def test_validate_called_after_ensure(self):
        with patch.object(gen_images, "validate_real_photo_prompt",
                          wraps=gen_images.validate_real_photo_prompt) as v:
            gen_images.scene_prompt("a cat on a sofa")
            self.assertTrue(v.called)

    def test_banned_scene_rejected_before_route(self):
        # 24 Dec run-78 jad sach: scene_prompt prompt-nirman par
        # banned style saaf karta hai (topic/label ka "cartoon"
        # gate crash karata tha, teenon attempt wahi galti).
        # Banned shabd model tak kabhi nahi jata, asal subject
        # bacha rehta hai, aur final prompt validate pass karta
        # hai. Direct route par reject ab bhi sakht hai (neeche).
        p = gen_images.scene_prompt("cartoon dog in a park")
        self.assertNotIn("cartoon", p.lower())
        self.assertIn("dog in a park", p)
        gen_images.validate_real_photo_prompt(p)

    def test_multiline_rejected_not_merged(self):
        # Draft ka _split_scenes nahi liya: newline pehle se control
        # char hai, multi-scene ek image mein merge nahi hota;
        # per-line generation caller (reel_factory) karta hai.
        with self.assertRaises(ValueError):
            gen_images.scene_prompt("Scene 1: a cat\nScene 2: a dog")
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                gen_images.generate("Scene 1: a cat\nScene 2: a dog",
                                    os.path.join(td, "x.jpg"))

    def test_long_prompt_lock_skipped_not_failed(self):
        scene = "a boy in a park " + "with green trees around him " * 45
        p = gen_images._subject_lock_prompt(scene.strip())
        self.assertLessEqual(len(p), gen_images.MAX_PROMPT_LEN)


class TestGenerateGateRetry(unittest.TestCase):
    def setUp(self):
        gen_images._dead_routes.clear()

    def tearDown(self):
        gen_images._dead_routes.clear()

    def _run(self, fns):
        # 17 Dec: photo ek hi quality route Cloudflare — dusri
        # koshish bhi usi route ki agli try hai (sequential fake).
        calls = {"n": 0}
        def sequential(prompt, seed=42):
            fn = fns[min(calls["n"], len(fns) - 1)]
            calls["n"] += 1
            return fn(prompt, seed=seed)
        routes = [("cloudflare", sequential),
                  ("cloudflare", sequential)]
        known = {"cloudflare": sequential}
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        out = os.path.join(td.name, "out.jpg")
        with patch.object(gen_images, "ROUTES", routes), \
                patch.dict(gen_images._KNOWN_ROUTE_FNS, known):
            return gen_images.generate(
                "a red bicycle on a wet street", out), out

    def test_flat_first_route_retries_second(self):
        seen = []
        def flat(prompt, seed=42):
            seen.append(prompt)
            return flat_cartoon()
        def good(prompt, seed=42):
            seen.append(prompt)
            return textured()
        route, out = self._run([flat, good])
        self.assertEqual(route, "cloudflare")
        self.assertTrue(os.path.exists(out))
        self.assertIn("main subject exactly as described:", seen[0])
        with open(out + ".json") as f:
            sidecar = json.load(f)
        self.assertTrue(sidecar["image_gate"]["is_real_photo"])
        self.assertIn("unique_quantized_colours",
                      sidecar["image_gate"]["metrics"])

    def test_all_flat_routes_fail_no_file(self):
        def flat(prompt, seed=42):
            return solid()
        with self.assertRaises(RuntimeError) as cm:
            self._run([flat])
        self.assertIn("real-photo image gate fail", str(cm.exception))

    def test_direct_route_banned_prompt_rejected(self):
        # generation_jobs seedha route bulata hai; banned prompt
        # wahan bhi model tak nahi jayega (network se pehle reject).
        # 24 Dec: ovh/pollinations dead route hata diye gaye hain;
        # asal route cloudflare + agnes hain, dono par wahi sakhti.
        self.assertFalse(hasattr(gen_images, "ovh"))
        self.assertFalse(hasattr(gen_images, "pollinations"))
        with self.assertRaises(ValueError):
            gen_images.cloudflare("anime girl at a station")
        with self.assertRaises(ValueError):
            gen_images.agnes("a painting of a dog")


if __name__ == "__main__":
    unittest.main()
