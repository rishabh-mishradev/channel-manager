# Mercury thumbnail_engine hardening tests (15 Dec 2026)
import os
import sys
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import thumbnail_engine as te


class TestThumbnailEngine(unittest.TestCase):

    def setUp(self):
        # Default brand data for common tests
        self.brand_snap = {
            "name": "SNAP",
            "cta": "WATCH NOW",
            "colors": {
                "bg": "#14102e",
                "accent": "#ffd23f",
                "text": "#ffffff",
            }
        }
        self.brand_ramtech = {
            "name": "RAMTECH",
            "cta": "LEARN MORE",
            "colors": {
                "bg": "#0d1b2a",
                "accent": "#e0aaff",
                "text": "#ffffff",
            }
        }
        self.brand_editing = {
            "name": "EDITING",
            "cta": "SUBSCRIBE",
            "colors": {
                "bg": "#1b1b1b",
                "accent": "#f4a261",
                "text": "#ffffff",
            }
        }

    def _mock_brand(self, brand_dict):
        return patch("thumbnail_engine.channel_brand", return_value=brand_dict)

    # --- bidi/ZWSP/surrogate rejected ---
    def test_bidi_rejected(self):
        with self._mock_brand(self.brand_snap):
            with self.assertRaises(ValueError):
                te.thumbnail_html("Bad \u202e text", "snap")

    def test_zwsp_rejected(self):
        with self._mock_brand(self.brand_snap):
            with self.assertRaises(ValueError):
                te.thumbnail_html("Bad \u200b text", "snap")

    def test_surrogate_rejected(self):
        with self._mock_brand(self.brand_snap):
            with self.assertRaises(ValueError):
                te.thumbnail_html("Bad \ud800 text", "snap")

    # --- Devanagari ZWJ passes html ---
    def test_devanagari_zwj_passes(self):
        with self._mock_brand(self.brand_snap):
            title = "क\u200dर्म"  # ZWJ inside Devanagari
            try:
                html_out = te.thumbnail_html(title, "snap")
                self.assertIn("क\u200dर्म", html_out)
            except Exception as e:
                self.fail(f"Devanagari ZWJ should pass but raised: {e}")

    def test_devanagari_uses_script_font_not_dejavu_tofu(self):
        paths = te.FONT_CANDIDATES["devanagari"]
        self.assertFalse(any("DejaVuSans" in path for path in paths))
        self.assertTrue(any("NotoSansDevanagari-Regular.ttf" in path
                            for path in paths))
        font_path = te._font_path("दिल्ली की रात")
        self.assertIsNotNone(font_path)
        from PIL import ImageFont
        font = ImageFont.truetype(font_path, 48)
        # Missing Unicode glyph renders .notdef; a real Devanagari font
        # must render the letter as a different glyph mask.
        self.assertNotEqual(bytes(font.getmask("क")),
                            bytes(font.getmask("\U0010FFFF")))

    # --- A+bg_image raises ---
    def test_A_with_bg_image_raises(self):
        with self._mock_brand(self.brand_snap):
            with tempfile.TemporaryDirectory() as tmp:
                bg = os.path.join(tmp, "bg.png")
                Image.new("RGB", (100, 100), "red").save(bg)
                out = os.path.join(tmp, "out.png")
                with self.assertRaises(ValueError):
                    te.render_thumbnail("Hello", "snap", out, variant="A", bg_image=bg)

    # --- ab valid bg succeeds 6 files ---
    def test_ab_valid_bg_succeeds(self):
        with self._mock_brand(self.brand_snap):
            with tempfile.TemporaryDirectory() as tmp:
                bg = os.path.join(tmp, "bg.png")
                # photo-jaisi detail wala bg — flat solid rang ab
                # flat-bg gate par rukta hai (15 Dec motion/thumb)
                import random as _random
                _random.seed(5)
                _img = Image.new("RGB", (1280, 720))
                _img.putdata([(_random.randrange(256),
                               _random.randrange(256),
                               _random.randrange(256))
                              for _ in range(1280 * 720)])
                _img.save(bg)
                out_dir = os.path.join(tmp, "out")
                results = te.ab_variants("Hello World", "snap", out_dir, bg_image=bg)
                self.assertEqual(len(results), 3)
                for v in ("A", "B", "C"):
                    self.assertTrue(os.path.exists(os.path.join(out_dir, f"thumb_snap_{v}.png")))
                    self.assertTrue(os.path.exists(os.path.join(out_dir, f"thumb_snap_{v}.html")))

    # --- ab fake bg raises + out_dir empty ---
    def test_ab_fake_bg_raises_and_clean(self):
        with self._mock_brand(self.brand_snap):
            with tempfile.TemporaryDirectory() as tmp:
                out_dir = os.path.join(tmp, "out")
                fake_bg = os.path.join(tmp, "nonexistent.png")
                with self.assertRaises(Exception):
                    te.ab_variants("Hello", "snap", out_dir, bg_image=fake_bg)
                # out_dir should exist but be empty
                self.assertTrue(os.path.isdir(out_dir))
                self.assertEqual(os.listdir(out_dir), [])

    # --- variant B render succeeds with snap-like brand ---
    def test_variant_B_snap_succeeds(self):
        with self._mock_brand(self.brand_snap):
            with tempfile.TemporaryDirectory() as tmp:
                out = os.path.join(tmp, "b.png")
                result = te.render_thumbnail("Hello", "snap", out, variant="B")
                self.assertTrue(os.path.exists(out))
                # Ensure title text contrast is >= 4.5
                self.assertGreaterEqual(result["contrast_text_bg"], 4.5)

    # --- html B uses accent as background ---
    def test_html_B_uses_accent_background(self):
        with self._mock_brand(self.brand_snap):
            html_out = te.thumbnail_html("Hello", "snap", variant="B")
            # accent is #ffd23f -> should be background in B
            self.assertIn("background:#ffd23f", html_out)

    # --- C big-dimension rejected ---
    def test_C_big_dimension_rejected(self):
        with self._mock_brand(self.brand_snap):
            with tempfile.TemporaryDirectory() as tmp:
                # Create an image with too many pixels (e.g., 10000x10000)
                bg = os.path.join(tmp, "big.png")
                Image.new("RGB", (10000, 10000), "green").save(bg)
                out = os.path.join(tmp, "c.png")
                with self.assertRaises(ValueError):
                    te.render_thumbnail("Hello", "snap", out, variant="C", bg_image=bg)

    # --- out_dir symlink rejected ---
    def test_out_dir_symlink_rejected(self):
        with self._mock_brand(self.brand_snap):
            with tempfile.TemporaryDirectory() as tmp:
                real_dir = os.path.join(tmp, "real")
                os.makedirs(real_dir)
                link = os.path.join(tmp, "link")
                os.symlink(real_dir, link)
                with self.assertRaises(ValueError):
                    te.ab_variants("Hello", "snap", link)

    # --- long single word rejected ---
    def test_long_single_word_rejected(self):
        with self._mock_brand(self.brand_snap):
            with tempfile.TemporaryDirectory() as tmp:
                out = os.path.join(tmp, "long.png")
                long_word = "A" * 200
                with self.assertRaises(ValueError):
                    te.render_thumbnail(long_word, "snap", out, variant="A")



class TestApplyAdded(unittest.TestCase):
    """Apply samay verify par juda: HTML badge rang PNG niyam se (B=safed)."""
    def test_html_B_badge_text_white(self):
        brand = {"name": "SNAP", "cta": "WATCH NOW",
                 "colors": {"bg": "#14102e", "accent": "#ffd23f",
                            "text": "#ffffff"}}
        with patch("thumbnail_engine.channel_brand", return_value=brand):
            out = te.thumbnail_html("Hello", "snap", variant="B")
            self.assertIn("background:#14102e;color:#ffffff", out)


if __name__ == "__main__":
    unittest.main()
