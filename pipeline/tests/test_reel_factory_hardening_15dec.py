"""batch22 pair4: MERCURY-REEL-FACTORY-HARDENING-15DEC apply.
bed_peak missing = not measured (skip), present ho toh [-60,-24]."""
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import reel_factory as rf


class TestHardening(unittest.TestCase):
    def setUp(self):
        self.img = rf._fallback_scene("editing", 0, 1)
        patcher = patch.object(rf, "layout_boxes", return_value=[
            {"x": 100, "y": 300, "w": 200, "h": 50}])
        self.addCleanup(patcher.stop)
        patcher.start()

    def visual_review(self):
        return [{"line_id": 0, "image_sha256": rf.photo_review_key(self.img),
                 "subject_match": True, "photorealistic": True,
                 "face_status": "not_present", "detail_ok": True, "natural_appearance": True, "anatomy_ok": True, "text_free": True}]

    def shayari(self, meta):
        return rf.quality_gate([self.img], ["dil ki baat"], "shayari",
                               audio_meta=meta,
                               visual_reviews=self.visual_review())

    def test_empty_aur_blank_fail(self):
        r = rf.quality_gate([], [], "editing")
        self.assertFalse(r["ok"])
        self.assertIn("empty bg_images or lines", r["reasons"])
        r = rf.quality_gate([self.img], ["   "], "editing")
        self.assertFalse(r["ok"])
        self.assertIn("blank line", r["reasons"])
        self.assertEqual(r["words_timed"], 0)

    def test_boxes(self):
        self.assertFalse(rf.boxes_in_safe_zone([]))
        self.assertFalse(rf.boxes_in_safe_zone(None))
        self.assertFalse(rf.boxes_in_safe_zone(
            [{"x": 200, "y": 300, "w": -100, "h": -100}]))
        self.assertFalse(rf.boxes_in_safe_zone(
            [{"x": float("nan"), "y": 300, "w": 100, "h": 100}]))
        self.assertFalse(rf.boxes_in_safe_zone(
            [{"x": True, "y": 300, "w": 100, "h": 100}]))
        self.assertFalse(rf.boxes_in_safe_zone([{"x": 100, "y": 300}]))
        self.assertTrue(rf.boxes_in_safe_zone(
            [{"x": 100, "y": 300, "w": 200, "h": 50}]))

    def test_voice_window(self):
        with self.assertRaises(ValueError):
            rf.word_timings("a b", 3.0, voice_start=2.5, voice_dur=10)
        out = rf.word_timings("a b", 5.0, voice_start=1.0, voice_dur=3.0)
        self.assertLessEqual(out[-1]["end"], 5.0)
        # asal caller shape: dur = VOICE_LEAD + voice + pause
        out = rf.word_timings("ek do", rf.VOICE_LEAD + 2.0 + 0.75,
                              rf.VOICE_LEAD, 2.0)
        self.assertEqual(len(out), 2)

    def test_bidi_aur_secret_fail_bina_leak(self):
        r = rf.quality_gate([self.img], ["hello\u202eworld"], "editing")
        self.assertFalse(r["ok"])
        self.assertTrue(any("bidi" in x for x in r["reasons"]))
        fake = "gsk_" + "A" * 20
        r = rf.quality_gate([self.img], [f"api_key={fake}"], "editing")
        self.assertFalse(r["ok"])
        self.assertTrue(any("secret-like" in x for x in r["reasons"]))
        self.assertFalse(any(fake in x or "gsk_" in x
                             for x in r["reasons"]))

    def test_absurd_peaks_fail(self):
        r = self.shayari({"voice": True, "voice_line_durations": [2.0],
                          "voice_offsets": [0.0], "mix_peak": -999,
                          "bed_peak_dbfs": -9999})
        self.assertFalse(r["ok"])
        self.assertTrue(any("out of range" in x for x in r["reasons"]))

    def test_missing_bed_peak_pass_present_galat_fail(self):
        base = {"voice": True, "voice_line_durations": [2.0],
                "voice_offsets": [0.0], "mix_peak": 0.5}
        self.assertTrue(self.shayari(base)["ok"],
                        self.shayari(base)["reasons"])
        self.assertTrue(self.shayari({**base, "bed_peak_dbfs": -25.9})["ok"])
        self.assertFalse(self.shayari({**base, "bed_peak_dbfs": -99})["ok"])
        self.assertFalse(self.shayari({**base, "bed_peak_dbfs": -10})["ok"])

    def test_normal_passes(self):
        self.assertTrue(rf.quality_gate(
            [self.img], ["ek normal line"], "editing",
            visual_reviews=self.visual_review())["ok"])
        self.assertTrue(rf.quality_gate(
            [self.img], ["कर्म\u200dण्येवाधिकारस्ते"], "editing",
            visual_reviews=self.visual_review())["ok"])
        self.assertTrue(rf.quality_gate(
            [self.img], ["gaana line"], "song",
            audio_meta={"voice": True, "vocal_verified": True,
                        "lyric_alignment_verified": True},
            visual_reviews=self.visual_review())["ok"])

    def test_visual_review_is_required_and_image_bound(self):
        image = self.img.copy()
        line = "Portrait mein naya glow"
        review = {"line_id": 0, "image_sha256": rf.photo_review_key(image),
                  "subject_match": True, "photorealistic": True,
                  "face_status": "uncropped", "detail_ok": True, "natural_appearance": True, "anatomy_ok": True, "text_free": True}
        good = rf.quality_gate([image], [line], "editing",
                               visual_reviews=[review])
        self.assertTrue(good["ok"], good["reasons"])

        for field, value in (("subject_match", False),
                             ("photorealistic", False),
                             ("face_status", "cropped"),
                             ("detail_ok", False)):
            bad = dict(review, **{field: value})
            gate = rf.quality_gate([image], [line], "editing",
                                   visual_reviews=[bad])
            self.assertFalse(gate["ok"], field)

        changed = image.copy()
        changed.putpixel((0, 0), (255, 0, 0))
        stale = rf.quality_gate([changed], [line], "editing",
                                visual_reviews=[review])
        self.assertFalse(stale["ok"])
        self.assertTrue(any("another image" in r for r in stale["reasons"]))

    def test_generated_photo_manifest_links_exact_line_and_approved_route(self):
        line = "Kal yehi mohabbat ban jayegi"
        _prompt = rf.line_prompt("song", 0, line)
        import hashlib as _hl
        import gen_images as _gi
        good = {"line_id": 0, "line": line, "status": "ready",
                "route": "cloudflare",
                "provider": "cloudflare-workers-ai",
                "model": "flux-2-klein-4b",
                "sha256": "a" * 64,
                "prompt_sha256": _hl.sha256(
                    _gi._subject_lock_prompt(_prompt).encode(
                        "utf-8")).hexdigest(),
                "prompt": _prompt}
        self.assertEqual(rf._photo_manifest_problems([good], [line]), [])
        wrong_line = dict(good, line="different scene")
        self.assertTrue(rf._photo_manifest_problems(
            [wrong_line], [line]))
        draft = dict(good, route="pollinations")
        self.assertTrue(rf._photo_manifest_problems([draft], [line]))

    def test_framewala_without_real_before_after_stops(self):
        import tempfile
        job = {"id": "framewala-test", "kind": "editing"}
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError, "actual before/after"):
                rf.backgrounds(job, 1, d, ["Portrait mein naya glow"])

    def test_framewala_pill_is_inside_reel_safe_zone(self):
        import safe_zones
        from PIL import Image, ImageDraw, ImageFont

        frame = rf._overlay_pill(Image.new("RGB", (1080, 1920)),
                                 {"channel": "editing", "kind": "editing"},
                                 0, 1)
        font = ImageFont.truetype(rf.SANS, 40)
        label = "FrameWala  ·  Editing"
        width = int(ImageDraw.Draw(Image.new("RGB", (10, 10))).textlength(
            label, font=font)) + 96
        self.assertTrue(safe_zones.check_box(
            (rf.SAFE["x0"], rf.SAFE["y0"], width, 72), "9x16")["ok"])
        self.assertEqual(frame.size, (1080, 1920))


if __name__ == "__main__":
    unittest.main()
