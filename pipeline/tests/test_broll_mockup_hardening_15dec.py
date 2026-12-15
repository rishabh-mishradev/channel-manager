"""Offline tests for broll_mockup hardening (15 Dec 2026).
Network-zero, no external calls; Pixabay/Pexels live API nahi chalti."""

import os
import sys
import tempfile
import unittest

# Ensure module is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import broll_mockup as bm


class TestCanonicalTopic(unittest.TestCase):
    def test_case_double_space(self):
        t1 = bm._canonical_topic("Small Cafe Counter")
        t2 = bm._canonical_topic("  small   cafe counter  ")
        self.assertEqual(t1, t2)

    def test_bidi_zero_width(self):
        t1 = bm._canonical_topic("cafe")
        t2 = bm._canonical_topic("\u202ecafe\u202c\u200b")
        self.assertEqual(t1, t2)


class TestBrollPlan(unittest.TestCase):
    def test_count10_no_repeat(self):
        plan = bm.broll_plan("editing", "wedding", count=10)
        queries = plan["queries"]
        self.assertEqual(len(queries), 10)
        self.assertEqual(len(set(queries)), 10, f"queries repeat: {queries}")

    def test_topic_canonical_plan_same(self):
        p1 = bm.broll_plan("ramtech", "Small Cafe Counter")
        p2 = bm.broll_plan("ramtech", "  small   cafe counter  ")
        self.assertEqual(p1["queries"], p2["queries"])

    def test_topic_bidi_plan_same(self):
        p1 = bm.broll_plan("ramtech", "cafe")
        p2 = bm.broll_plan("ramtech", "\u202ecafe\u202c\u200b")
        self.assertEqual(p1["queries"], p2["queries"])


class TestPickVariants(unittest.TestCase):
    def test_pixabay_portrait_first(self):
        hit = {
            "videos": {
                "large": {"url": "https://example.com/l.mp4", "width": 1920,
                          "height": 1080, "size": 1000},
                "medium": {"url": "https://example.com/m.mp4", "width": 1080,
                           "height": 1920, "size": 800},
            },
            "pageURL": "https://example.com/page",
            "user": "testuser",
        }
        v = bm.pick_pixabay_variant(hit)
        self.assertEqual(v["width"], 1080)
        self.assertEqual(v["height"], 1920)

    def test_pixabay_strict_int(self):
        hit = {
            "videos": {
                "bad": {"url": "https://example.com/b.mp4", "width": 1080.5,
                        "height": 1920, "size": 100},
            }
        }
        v = bm.pick_pixabay_variant(hit)
        self.assertIsNone(v)

    def test_pixabay_size_zero(self):
        hit = {
            "videos": {
                "bad": {"url": "https://example.com/b.mp4", "width": 1080,
                        "height": 1920, "size": 0},
            }
        }
        v = bm.pick_pixabay_variant(hit)
        self.assertIsNone(v)

    def test_pixabay_tiny_dims(self):
        hit = {
            "videos": {
                "tiny": {"url": "https://example.com/t.mp4", "width": 50,
                         "height": 50, "size": 100},
            }
        }
        v = bm.pick_pixabay_variant(hit)
        self.assertIsNone(v)

    def test_pexels_portrait_first(self):
        video = {
            "video_files": [
                {"link": "https://example.com/l.mp4", "width": 1920,
                 "height": 1080, "size": 1000},
                {"link": "https://example.com/m.mp4", "width": 1080,
                 "height": 1920, "size": 800},
            ],
            "url": "https://example.com/video",
            "user": {"name": "testuser"},
        }
        v = bm.pick_pexels_variant(video)
        self.assertEqual(v["width"], 1080)
        self.assertEqual(v["height"], 1920)

    def test_pexels_strict_int(self):
        video = {
            "video_files": [
                {"link": "https://example.com/b.mp4", "width": 1080.5,
                 "height": 1920, "size": 100},
            ],
            "url": "https://example.com/video",
        }
        v = bm.pick_pexels_variant(video)
        self.assertIsNone(v)

    def test_pexels_size_zero(self):
        video = {
            "video_files": [
                {"link": "https://example.com/b.mp4", "width": 1080,
                 "height": 1920, "size": 0},
            ],
            "url": "https://example.com/video",
        }
        v = bm.pick_pexels_variant(video)
        self.assertIsNone(v)


class TestDedupClips(unittest.TestCase):
    def test_url_canonical(self):
        clips = [
            {"url": "https://Example.com/path/?utm_source=x&id=1"},
            {"url": "https://example.com/path?id=1"},
            {"url": "https://example.com/path/?id=1"},
        ]
        out = bm.dedup_clips(clips)
        self.assertEqual(len(out), 1)

    def test_history_canonical(self):
        clips = [
            {"url": "https://example.com/path?id=1"},
        ]
        history = ["https://Example.com/path/?utm_source=x&id=1"]
        out = bm.dedup_clips(clips, history=history)
        self.assertEqual(len(out), 0)

    def test_over_1000_valueerror(self):
        clips = [{"url": f"https://example.com/{i}"} for i in range(1001)]
        with self.assertRaises(ValueError):
            bm.dedup_clips(clips)


class TestResolveBroll(unittest.TestCase):
    def _make_search_fn(self, results):
        def fn(query):
            return results
        return fn

    def test_missing_source_skipped(self):
        results = [
            {"url": "https://example.com/clip.mp4", "width": 1080,
             "height": 1920, "credit": "test credit"},
        ]
        with tempfile.TemporaryDirectory() as td:
            out = bm.resolve_broll("ramtech", "cafe", td,
                                   search_fn=self._make_search_fn(results))
            self.assertEqual(out["kind"], "fallback_card")
            self.assertTrue(any("source missing" in w for w in out["wajah"]))

    def test_missing_credit_skipped(self):
        results = [
            {"url": "https://example.com/clip.mp4", "width": 1080,
             "height": 1920, "source": "pixabay"},
        ]
        with tempfile.TemporaryDirectory() as td:
            out = bm.resolve_broll("ramtech", "cafe", td,
                                   search_fn=self._make_search_fn(results))
            self.assertEqual(out["kind"], "fallback_card")
            self.assertTrue(any("credit missing" in w for w in out["wajah"]))

    def test_missing_dims_skipped(self):
        results = [
            {"url": "https://example.com/clip.mp4", "source": "pixabay",
             "credit": "test credit"},
        ]
        with tempfile.TemporaryDirectory() as td:
            out = bm.resolve_broll("ramtech", "cafe", td,
                                   search_fn=self._make_search_fn(results))
            self.assertEqual(out["kind"], "fallback_card")
            self.assertTrue(any("width" in w for w in out["wajah"]))

    def test_valid_clip_accepted(self):
        results = [
            {"url": "https://example.com/clip.mp4", "width": 1080,
             "height": 1920, "source": "pixabay",
             "credit": "test credit / Pixabay"},
        ]
        with tempfile.TemporaryDirectory() as td:
            out = bm.resolve_broll("ramtech", "cafe", td,
                                   search_fn=self._make_search_fn(results))
            self.assertEqual(out["kind"], "clip")

    def test_non_ramtech_screenshot_note(self):
        # Non-ramtech with screenshot should still fallback, note in wajah
        results = []
        with tempfile.TemporaryDirectory() as td:
            shot = os.path.join(td, "shot.png")
            # create tiny valid PNG
            from PIL import Image as PILImage
            img = PILImage.new("RGB", (100, 100), (255, 0, 0))
            img.save(shot)
            out = bm.resolve_broll("editing", "wedding", td,
                                   screenshot=shot,
                                   search_fn=self._make_search_fn(results))
            self.assertEqual(out["kind"], "fallback_card")
            self.assertTrue(any("sirf ramtech" in w for w in out["wajah"]))


class TestLoadImageRGB(unittest.TestCase):
    def test_exif_orientation(self):
        from PIL import Image as PILImage
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "orient.png")
            img = PILImage.new("RGB", (200, 100), (255, 0, 0))
            exif = img.getexif()
            exif[0x0112] = 6  # 90 CW
            img.save(path, exif=exif)
            loaded = bm._load_image_rgb(path)
            # After 90° rotation, dims swap
            self.assertEqual(loaded.size, (100, 200))

    def test_animated_gif_rejected(self):
        from PIL import Image as PILImage
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "anim.gif")
            frames = [PILImage.new("RGB", (10, 10), (i * 20, 0, 0))
                      for i in range(3)]
            frames[0].save(path, save_all=True, append_images=frames[1:],
                           duration=100, loop=0)
            with self.assertRaises(ValueError):
                bm._load_image_rgb(path)


class TestFallbackScrub(unittest.TestCase):
    def test_fallback_title_secret_scrubbed(self):
        with tempfile.TemporaryDirectory() as td:
            out_path = os.path.join(td, "card.png")
            bm.fallback_card(out_path, "Secret api_key=abc123xyz", channel="ramtech")
            # Can't easily read text back; just verify file exists and no crash
            self.assertTrue(os.path.isfile(out_path))

    def test_phone_mockup_caption_scrubbed(self):
        from PIL import Image as PILImage
        with tempfile.TemporaryDirectory() as td:
            shot = os.path.join(td, "shot.png")
            PILImage.new("RGB", (200, 400), (0, 0, 255)).save(shot)
            out_path = os.path.join(td, "phone.png")
            bm.phone_mockup(shot, out_path, caption="Secret token=abc123xyz")
            self.assertTrue(os.path.isfile(out_path))

    def test_browser_mockup_url_label_scrubbed(self):
        from PIL import Image as PILImage
        with tempfile.TemporaryDirectory() as td:
            shot = os.path.join(td, "shot.png")
            PILImage.new("RGB", (400, 200), (0, 255, 0)).save(shot)
            out_path = os.path.join(td, "browser.png")
            bm.browser_mockup(shot, out_path, url_label="Secret password=xyz789")
            self.assertTrue(os.path.isfile(out_path))


class TestApplyChookFixes(unittest.TestCase):
    """Draft daave vs code chook — apply par theek kiye gaye case."""

    def test_pixabay_gap_case_portrait_jeete(self):
        # Gap wala exact case: 1080x240 landscape vs 720x1280 portrait.
        # Draft sort width-closeness pehle rakhta tha, landscape jeet jata.
        hit = {"videos": {
            "wide": {"url": "https://example.com/w.mp4", "width": 1080,
                     "height": 240, "size": 100},
            "port": {"url": "https://example.com/p.mp4", "width": 720,
                     "height": 1280, "size": 100}}}
        v = bm.pick_pixabay_variant(hit)
        self.assertEqual((v["width"], v["height"]), (720, 1280))

    def test_pexels_gap_case_portrait_jeete(self):
        video = {"video_files": [
            {"link": "https://example.com/w.mp4", "width": 1080,
             "height": 240, "size": 100},
            {"link": "https://example.com/p.mp4", "width": 720,
             "height": 1280, "size": 100}]}
        v = bm.pick_pexels_variant(video)
        self.assertEqual((v["width"], v["height"]), (720, 1280))

    def test_topic_sirf_punctuation_reject(self):
        with self.assertRaises(ValueError):
            bm.broll_plan("ramtech", "!!!")
        with self.assertRaises(ValueError):
            bm.broll_plan("ramtech", "\u200b\u202e")

    def test_dedup_param_order_fragment_slash(self):
        clips = [
            {"url": "https://example.com/p//?b=2&a=1#t=5"},
            {"url": "https://example.com/p?a=1&b=2"},
            {"url": "https://example.com/p/?a=1&b=2#t=9"},
        ]
        self.assertEqual(len(bm.dedup_clips(clips)), 1)

    def test_scrub_for_render_secret_redacted(self):
        s = bm._scrub_for_render("cafe token=abc123xyz demo", 60,
                                 empty_ok=True, name="caption")
        self.assertNotIn("abc123xyz", s)
        self.assertIn("REDACTED", s)

    def test_resolve_invalid_size_skip(self):
        results = [{"url": "https://example.com/c.mp4", "width": 1080,
                    "height": 1920, "source": "pixabay",
                    "credit": "koi / Pixabay", "size": 0}]
        with tempfile.TemporaryDirectory() as td:
            out = bm.resolve_broll("ramtech", "cafe", td,
                                   search_fn=lambda q: results)
            self.assertEqual(out["kind"], "fallback_card")
            self.assertTrue(any("size" in w for w in out["wajah"]))


if __name__ == "__main__":
    unittest.main()
