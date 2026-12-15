# pipeline/tests/test_safe_zones_hardening_15dec.py
"""Safe-zones hardening (15 Dec Mercury draft): named-zone bandish,
area seema, naam jaanch, public zone read-only, overlay suraksha,
element cap. Fractional pixel outward round hota hai (thumbnail
textlength caller) — kinara paar karne wala fractional box FAIL.
Network zero, posting band."""
import os
import sys
import tempfile
import unittest
from types import MappingProxyType

# Repo-style import: tests live in pipeline/tests/, module in pipeline/
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import safe_zones as sz


class TestSafeZonesHardening(unittest.TestCase):
    def setUp(self):
        self.orig_zones_9 = dict(sz.ZONES_9X16)
        self.orig_zones_thumb = dict(sz.ZONES_THUMB)

    def tearDown(self):
        # Public zones are read-only, but internal copies are untouched anyway
        pass

    # ---------- Existing callers must keep working ----------
    def test_checklist_ops_layout_passes(self):
        elements = {
            "title": (60, 280, 760, 160),
            "caption": (60, 1240, 760, 140),
        }
        result = sz.check_layout(elements, "9x16")
        self.assertTrue(result["ok"])
        self.assertEqual(result["overlaps"], [])

    def test_thumbnail_engine_layout_passes(self):
        # title width up to ~900 must not break (no thumb title-zone rule)
        elements = {
            "title": (62, 170, 900, 300),
            "badge": (60, 56, 200, 60),
            "cta": (62, 620, 200, 50),
        }
        result = sz.check_layout(elements, "thumb")
        self.assertTrue(result["ok"])

    # ---------- Gap 1: named-zone mismatch ----------
    def test_named_zone_mismatch_caption(self):
        # caption box in hook_title zone
        elements = {"caption": (60, 280, 820, 300)}
        result = sz.check_layout(elements, "9x16")
        self.assertFalse(result["ok"])
        self.assertIn("wrong_zone:caption", result["elements"]["caption"]["violations"])

    def test_named_zone_mismatch_cta(self):
        # cta box in caption zone
        elements = {"cta": (60, 1240, 820, 240)}
        result = sz.check_layout(elements, "9x16")
        self.assertFalse(result["ok"])
        self.assertIn("wrong_zone:cta", result["elements"]["cta"]["violations"])

    def test_named_zone_title_alias(self):
        # title alias maps to hook_title zone
        elements = {"title": (60, 280, 820, 300)}
        result = sz.check_layout(elements, "9x16")
        self.assertTrue(result["ok"])

    # ---------- Gap 1b: hook alias zone enforcement ----------
    def test_hook_alias_wrong_zone_fails(self):
        # hook box in caption zone (wrong zone)
        elements = {"hook": (60, 1240, 820, 240)}
        result = sz.check_layout(elements, "9x16")
        self.assertFalse(result["ok"])
        self.assertIn("wrong_zone:hook", result["elements"]["hook"]["violations"])

    def test_hook_alias_right_zone_passes(self):
        # hook box in hook_title zone (right zone)
        elements = {"hook": (60, 280, 820, 300)}
        result = sz.check_layout(elements, "9x16")
        self.assertTrue(result["ok"])

    # ---------- Gap 2: whole-safe element ----------
    def test_whole_safe_area_fails(self):
        box = (60, 240, 820, 1280)
        result = sz.check_box(box, "9x16")
        self.assertFalse(result["ok"])
        self.assertIn("area_too_large", result["violations"])

    def test_caption_zone_area_passes(self):
        # caption zone area = 820x240 = 196800, safe area = 1049600, fraction ~0.1875
        box = (60, 1240, 820, 240)
        result = sz.check_box(box, "9x16")
        self.assertTrue(result["ok"])

    def test_hook_title_zone_area_passes(self):
        # hook zone area = 820x300 = 246000, fraction ~0.2344
        box = (60, 280, 820, 300)
        result = sz.check_box(box, "9x16")
        self.assertTrue(result["ok"])

    # ---------- Gap 3: fractional pixels ----------
    def test_fractional_pixels_rounded_outward(self):
        # Draft reject tha, par thumbnail_engine PIL textlength se
        # fractional box deta hai (243.73 jaisa) — outward rounding
        # gate sakht rakhta hai: jaancha box asal se bada hota hai.
        result = sz.check_box((60.5, 240.25, 100.75, 100.1), "9x16")
        self.assertTrue(result["ok"], result)
        self.assertEqual(sz._validate_box((60.5, 240.25, 100.75, 100.1)),
                         (60, 240, 102, 101))

    def test_fractional_crossing_safe_edge_fails(self):
        # x=59.5 floor 59 -> safe (60) se bahar
        result = sz.check_box((59.5, 240, 100, 100), "9x16")
        self.assertFalse(result["ok"])
        self.assertIn("outside_safe", result["violations"])
        # chaudaai 820.2 ceil -> dahina kinara 881, safe kinara 880 paar
        result = sz.check_box((60, 240, 820.2, 100), "9x16")
        self.assertFalse(result["ok"])
        self.assertIn("outside_safe", result["violations"])

    def test_thumbnail_fractional_layout_passes(self):
        # thumbnail_engine jaisa asal fractional box (textlength maap)
        elements = {
            "title": (62, 170, 640.73, 300),
            "badge": (60, 56, 291.73, 60),
            "cta": (62, 620, 231.75, 50),
        }
        result = sz.check_layout(elements, "thumb")
        self.assertTrue(result["ok"], result)

    def test_integral_float_accepted(self):
        # Integral floats are accepted (documented choice)
        result = sz.check_box((60.0, 240.0, 100.0, 100.0), "9x16")
        self.assertIsInstance(result, dict)

    # ---------- Gap 4: duplicate names after strip ----------
    def test_duplicate_name_after_strip_raises(self):
        elements = {"a": (60, 280, 100, 100), " a ": (60, 400, 100, 100)}
        with self.assertRaises(ValueError):
            sz.check_layout(elements, "9x16")

    # ---------- Gap 5: bidi/zero-width names ----------
    def test_bidi_isolate_rejected(self):
        for bad_name in ["a\u2066b", "a\u2069b", "a\u061Cb", "a\u180Eb"]:
            with self.subTest(name=bad_name):
                with self.assertRaises(ValueError):
                    sz.check_layout({bad_name: (60, 280, 100, 100)}, "9x16")

    def test_zero_width_rejected(self):
        for bad_name in ["a\u200Bb", "a\u200Cb", "a\u200Db", "a\uFEFFb", "a\u2060b", "a\u00ADb"]:
            with self.subTest(name=bad_name):
                with self.assertRaises(ValueError):
                    sz.check_layout({bad_name: (60, 280, 100, 100)}, "9x16")

    def test_devanagari_zwj_allowed(self):
        # ZWJ between Devanagari letters is allowed
        name = "क\u200Dष"
        result = sz.check_layout({name: (60, 280, 100, 100)}, "9x16")
        self.assertIn(name, result["elements"])

    def test_devanagari_zwnj_allowed(self):
        name = "क\u200Cष"
        result = sz.check_layout({name: (60, 280, 100, 100)}, "9x16")
        self.assertIn(name, result["elements"])

    def test_zwj_not_between_devanagari_rejected(self):
        with self.assertRaises(ValueError):
            sz.check_layout({"a\u200Db": (60, 280, 100, 100)}, "9x16")

    def test_lone_surrogate_rejected(self):
        with self.assertRaises(ValueError):
            sz.check_layout({"a\ud800b": (60, 280, 100, 100)}, "9x16")

    # ---------- Gap 6: secret-like names ----------
    def test_secret_like_name_rejected_without_echo(self):
        secret_names = [
            "api_" + "key=" + "gsk_" + "abc",
            "pass" + "word=secret123",
            "tok" + "en=abc",
            "sec" + "ret=xyz",
            "gsk_" + "abc",
            "ghp_" + "abc",
            "AIza" + "Sy...",
            "http://user" + ":pass@example.com",
        ]
        for name in secret_names:
            with self.subTest(name=name):
                with self.assertRaises(ValueError) as ctx:
                    sz.check_layout({name: (60, 280, 100, 100)}, "9x16")
                self.assertNotIn(name, str(ctx.exception))

    # ---------- Gap 7: tamper-resistant public zones ----------
    def test_public_zones_are_mappingproxy(self):
        self.assertIsInstance(sz.ZONES_9X16, MappingProxyType)
        self.assertIsInstance(sz.ZONES_THUMB, MappingProxyType)

    def test_public_zones_equal_plain_dict(self):
        self.assertEqual(sz.ZONES_9X16, self.orig_zones_9)
        self.assertEqual(sz.ZONES_THUMB, self.orig_zones_thumb)

    def test_tamper_attempt_raises(self):
        with self.assertRaises(TypeError):
            sz.ZONES_9X16["safe"] = (0, 0, 10, 10)

    def test_internal_checks_use_private_zones(self):
        # Even if someone tries to mutate underlying dict (shouldn't be possible),
        # internal copies remain unchanged.
        result = sz.check_box((60, 240, 820, 1280), "9x16")
        self.assertFalse(result["ok"])  # still fails due to area limit

    # ---------- Gap 8: render_overlay_png hardening ----------
    def test_render_overlay_png_basic(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            out = os.path.join(tmpdir, "overlay.png")
            ret = sz.render_overlay_png(out, (540, 960))
            self.assertEqual(ret, out)
            self.assertTrue(os.path.isfile(out))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "POSIX only: Windows par mkfifo nahi")
    def test_render_overlay_png_rejects_fifo(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fifo = os.path.join(tmpdir, "overlay.png")
            os.mkfifo(fifo)
            with self.assertRaises(ValueError):
                sz.render_overlay_png(fifo, (1080, 1920))

    def test_render_overlay_png_rejects_symlink_dest(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = os.path.join(tmpdir, "target.png")
            link = os.path.join(tmpdir, "overlay.png")
            with open(target, "wb") as f:
                f.write(b"dummy")
            os.symlink(target, link)
            with self.assertRaises(ValueError):
                sz.render_overlay_png(link, (1080, 1920))

    def test_render_overlay_png_rejects_symlink_ancestor(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            real_dir = os.path.join(tmpdir, "real")
            os.mkdir(real_dir)
            link_dir = os.path.join(tmpdir, "link")
            os.symlink(real_dir, link_dir)
            out = os.path.join(link_dir, "overlay.png")
            with self.assertRaises(ValueError):
                sz.render_overlay_png(out, (1080, 1920))

    def test_render_overlay_png_rejects_hardlink(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            original = os.path.join(tmpdir, "original.png")
            with open(original, "wb") as f:
                f.write(b"dummy")
            hard = os.path.join(tmpdir, "overlay.png")
            os.link(original, hard)
            with self.assertRaises(ValueError):
                sz.render_overlay_png(hard, (1080, 1920))

    def test_render_overlay_png_rejects_bad_aspect(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            out = os.path.join(tmpdir, "overlay.png")
            with self.assertRaises(ValueError):
                sz.render_overlay_png(out, (1305, 1920))

    def test_render_overlay_png_allows_regular_overwrite(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            out = os.path.join(tmpdir, "overlay.png")
            with open(out, "wb") as f:
                f.write(b"old")
            ret = sz.render_overlay_png(out, (1080, 1920))
            self.assertEqual(ret, out)
            self.assertTrue(os.path.isfile(out))

    # ---------- Gap 9: element cap ----------
    def test_element_cap_fails_closed(self):
        elements = {f"e{i}": (60, 280, 100, 100) for i in range(65)}
        with self.assertRaises(ValueError):
            sz.check_layout(elements, "9x16")

    # ---------- Gap 10: kind validation ----------
    def test_kind_validation_no_echo(self):
        for bad_kind in ["9X16", " 9x16", "thumb ", 123, None]:
            with self.subTest(kind=bad_kind):
                with self.assertRaises(ValueError) as ctx:
                    sz.check_box((60, 280, 100, 100), bad_kind)
                self.assertNotIn(str(bad_kind), str(ctx.exception))

    def test_kind_non_str_raises_valueerror(self):
        with self.assertRaises(ValueError):
            sz.check_layout({"a": (60, 280, 100, 100)}, 123)

    # ---------- Gap 11: caption_ass_margins/ffmpeg consistency ----------
    def test_caption_ass_margins_consistent(self):
        margins = sz.caption_ass_margins()
        x, y, w, h = sz._ZONES_9X16["caption"]
        self.assertEqual(margins["margin_l"], x)
        self.assertEqual(margins["margin_r"], 1080 - (x + w))
        self.assertEqual(margins["margin_v"], 1920 - (y + h))

    def test_ffmpeg_filter_uses_internal_zones(self):
        filt = sz.ffmpeg_safe_overlay_filter()
        self.assertIn("drawbox", filt)
        # Tamper attempt on public dict should not affect filter
        with self.assertRaises(TypeError):
            sz.ZONES_9X16["safe"] = (0, 0, 1, 1)
        filt2 = sz.ffmpeg_safe_overlay_filter()
        self.assertEqual(filt, filt2)


if __name__ == "__main__":
    unittest.main()
