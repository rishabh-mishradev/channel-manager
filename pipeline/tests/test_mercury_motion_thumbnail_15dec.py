# Mercury SONG-VIDEO-MOTION + THUMBNAIL-VISUAL-QUALITY drafts
# (15 Dec 2026) — asal code par verified hisse hi apply hue.
# Draft ke galat hisse (safe-zone box format, alignment structure,
# title loosening) yahan gate-preserved test se band hain.
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import song_video as sv
import thumbnail_engine as te
from PIL import Image


def _alignment():
    return {"status": "ALIGNED", "lines": [
        {"display_text": "pehli line hai", "start": 2.0, "end": 5.0,
         "words": [{"display_word": w, "start": s, "end": e}
                   for w, s, e in [("pehli", 2, 3), ("line", 3, 4),
                                   ("hai", 4, 5)]]},
        {"display_text": "dusri line", "start": 8.0, "end": 10.0,
         "words": [{"display_word": "dusri", "start": 8, "end": 9},
                   {"display_word": "line", "start": 9, "end": 10}]}]}


LINES = ["pehli line hai", "dusri line"]


class TestSongMotion(unittest.TestCase):
    def test_xfade_dissolve_no_fadeblack(self):
        filt, total = sv._xfade_filter([4.0, 5.0, 3.0])
        self.assertIn("transition=dissolve", filt)
        self.assertNotIn("fadeblack", filt)
        self.assertEqual(total, 11.4)
        self.assertIn("offset=3.70", filt)
        self.assertIn("offset=8.40", filt)

    def test_xfade_single_segment(self):
        filt, total = sv._xfade_filter([7.5])
        self.assertEqual(total, 7.5)
        self.assertNotIn("xfade", filt)

    def test_xfade_rejects_short_segment(self):
        with self.assertRaises(ValueError):
            sv._xfade_filter([4.0, sv.XFADE])
        with self.assertRaises(ValueError):
            sv._xfade_filter([0.1, 4.0])
        with self.assertRaises(ValueError):
            sv._xfade_filter([])
        with self.assertRaises(ValueError):
            sv._xfade_filter([4.0, float("nan")])

    def test_pan_has_vertical_component_half_amplitude(self):
        for n in range(4):
            x, y = sv._pan_expressions(n, 4.0)
            self.assertIn("(iw-ow)", x)
            self.assertIn("(ih-oh)", y)
            self.assertNotEqual(y, "(ih-oh)/2")
            # aadhi amplitude: 0.25..0.75, poora 0..1 nahi
            self.assertTrue("0.25+0.5" in y or "0.75-0.5" in y)
        # direction segment ke saath badalti hai
        self.assertNotEqual(sv._pan_expressions(0, 4.0),
                            sv._pan_expressions(1, 4.0))
        self.assertNotEqual(sv._pan_expressions(0, 4.0)[1],
                            sv._pan_expressions(2, 4.0)[1])

    def test_pan_rejects_bad_duration(self):
        for bad in (0, -1, float("inf"), "4", True):
            with self.assertRaises(ValueError):
                sv._pan_expressions(0, bad)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg nahi")
    def test_ffmpeg_dissolve_and_diagonal_pan_render(self):
        # Asal ffmpeg par dissolve + diagonal crop expression chalti hai
        pan_x, pan_y = sv._pan_expressions(0, 1.0)
        filt, _ = sv._xfade_filter([1.0, 1.0])
        cmd = ["ffmpeg", "-y", "-v", "error",
               "-f", "lavfi", "-i", "color=red:s=176x176:d=1:r=24",
               "-f", "lavfi", "-i", "color=blue:s=176x176:d=1:r=24",
               "-filter_complex",
               f"[0:v]crop=160:160:x='{pan_x}':y='{pan_y}'[a];"
               f"[1:v]crop=160:160:x='{pan_x}':y='{pan_y}'[b];"
               + filt.replace("[0:v]", "[a]").replace("[1:v]", "[b]"),
               "-map", "[vout]", "-f", "null", "-"]
        subprocess.run(cmd, check=True, timeout=60)

    def test_word_layout_safe_margins_already(self):
        # Draft ka 'safe zone missing' galat tha: max_w=0.86w,
        # caption zone 0.76h par — boxes kinaro se andar rehte hain
        for w, h in ((1080, 1920), (1920, 1080)):
            boxes, size = sv._word_layout(
                "yeh ek lambi si lyric line hai doston ke liye", w, h)
            for b in boxes:
                self.assertGreaterEqual(b["x"], int(w * 0.05))
                self.assertLessEqual(b["y"] + size, int(h * 0.88))


class TestAlignmentWiring(unittest.TestCase):
    def test_aligned_segments_use_real_times(self):
        segs, total, words = sv._aligned_segments(
            LINES, _alignment(), 12.0, 12.0)
        # pehla segment intro (0..2) samet agli line tak, dusra ant tak
        self.assertEqual(segs, [(0, 8.0), (1, 4.0)])
        self.assertEqual(total, 12.0)
        # shabd asal samay par, segment-local
        self.assertEqual(words[0][0], {"start": 2.0, "end": 3.0})
        self.assertEqual(words[1][0], {"start": 0.0, "end": 1.0})

    def test_aligned_segments_teaser_window_clips(self):
        segs, total, words = sv._aligned_segments(
            LINES, _alignment(), 12.0, 9.0)
        self.assertEqual(segs, [(0, 8.0), (1, 1.0)])
        # window ke bahar wala shabd segment ke ant par bandha
        self.assertEqual(words[1][1], {"start": 1.0, "end": 1.0})

    def test_unusable_alignment_returns_none(self):
        # Draft ka assumed {idx:{start}} structure asal nahi hai
        self.assertIsNone(sv._aligned_segments(
            LINES, {0: {"start": 0, "end": 5}}, 12.0, 12.0))
        # sirf status ka daava, lines nahi
        self.assertIsNone(sv._aligned_segments(
            LINES, {"status": "ALIGNED"}, 12.0, 12.0))
        bad = _alignment()
        bad["status"] = "WAITING_FOR_LYRIC_ALIGNMENT"
        self.assertIsNone(sv._aligned_segments(LINES, bad, 12.0, 12.0))
        bad = _alignment()
        bad["lines"][0]["display_text"] = "koi aur line"
        self.assertIsNone(sv._aligned_segments(LINES, bad, 12.0, 12.0))
        bad = _alignment()
        bad["lines"][0]["words"] = bad["lines"][0]["words"][:2]
        self.assertIsNone(sv._aligned_segments(LINES, bad, 12.0, 12.0))
        bad = _alignment()
        bad["lines"][1]["start"] = 4.0  # overlap
        bad["lines"][1]["words"][0]["start"] = 4.0
        self.assertIsNone(sv._aligned_segments(LINES, bad, 12.0, 12.0))
        self.assertIsNone(sv._aligned_segments(LINES, None, 12.0, 12.0))

    def test_drawtext_uses_supplied_word_timings(self):
        with tempfile.TemporaryDirectory() as tmp:
            chain = sv._drawtext_chain(
                "pehli line", 8.0, tmp, 1080, 1920,
                word_timings=[{"start": 2.0, "end": 3.0},
                              {"start": 3.0, "end": 4.0}])
            self.assertIn("between(t,2.0,3.0)", chain)
            self.assertIn("between(t,4.0,8.0)", chain)
            with self.assertRaises(ValueError):
                sv._drawtext_chain(
                    "pehli line", 8.0, tmp, 1080, 1920,
                    word_timings=[{"start": 9.0, "end": 10.0},
                                  {"start": 3.0, "end": 4.0}])


class TestThumbnailVisual(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _out(self, name):
        return os.path.join(self.tmp, name)

    def test_boxes_are_xywh_and_cover_ink(self):
        r = te.render_thumbnail("Tenu Yaad Aaya", "snap",
                                self._out("a.png"), "A")
        self.assertTrue(r["safe_zone"]["ok"])
        badge = r["boxes"]["badge"]
        # (x,y,w,h): asal badge [60,56] se badge_w x 60 — draft ka
        # (x1,y1,x2,y2) wala 'inverted' daava galat tha
        self.assertEqual(badge[:2], (60, 56))
        self.assertEqual(badge[3], 60)
        self.assertGreater(badge[2], 100)
        cta = r["boxes"]["cta"]
        self.assertGreater(cta[2], 0)
        self.assertGreater(cta[3], 0)
        # CTA ink asal mein ~675 tak jata hai (font metric OS par
        # 667-675); box use dhakta hai
        self.assertGreaterEqual(cta[1] + cta[3], 665)
        self.assertLessEqual(cta[1] + cta[3], 680)  # safe bottom
        title = r["boxes"]["title"]
        self.assertGreaterEqual(title[0], 40)
        self.assertLessEqual(title[0] + title[2], 1240)

    def test_stroke_opposite_of_text(self):
        self.assertEqual(te._stroke_for((255, 255, 255)), (0, 0, 0))
        self.assertEqual(te._stroke_for((0, 0, 0)), (255, 255, 255))
        self.assertEqual(te._stroke_for((20, 16, 46)), (255, 255, 255))

    def test_cover_crop_biases_up(self):
        box = te._cover_crop_box(1281, 2000)
        self.assertEqual(box[2] - box[0], 1280)
        self.assertEqual(box[3] - box[1], 720)
        self.assertLess(box[1], (2000 - 720) // 2)  # centre se upar
        self.assertEqual(te._cover_crop_box(1280, 720), (0, 0, 1280, 720))

    def test_flat_bg_rejected_noisy_bg_passes(self):
        flat = self._out("flat.png")
        Image.new("RGB", (2000, 1200), (255, 0, 0)).save(flat)
        with self.assertRaises(ValueError):
            te.render_thumbnail("Test", "snap", self._out("c.png"),
                                "C", flat)
        random.seed(1)
        noisy = Image.new("RGB", (800, 600))
        noisy.putdata([(random.randrange(256), random.randrange(256),
                        random.randrange(256))
                       for _ in range(800 * 600)])
        noisy_path = self._out("noise.png")
        noisy.save(noisy_path)
        r = te.render_thumbnail("Test Title", "snap",
                                self._out("c2.png"), "C", noisy_path)
        self.assertTrue(r["bg_image_used"])
        self.assertTrue(r["safe_zone"]["ok"])

    def test_long_title_still_fails_closed(self):
        # Ek hi vishaal shabd kata/split nahi chalega — fail-closed.
        with self.assertRaises(ValueError):
            te.render_thumbnail("X" * 300, "snap",
                                self._out("long.png"), "A")
        # Nightly #18 naya contract: lambe multi-shabd title shabd
        # gira kar chhote honge ("…" + title_truncated record),
        # thumbnail generation nahi rukegi, font min 44 rahega.
        r = te.render_thumbnail(" ".join(["shabd"] * 60), "snap",
                                self._out("long2.png"), "A")
        self.assertTrue(r["title_truncated"])
        self.assertGreaterEqual(r["font_size"], 44)
        self.assertLessEqual(len(r["lines"]), 4)

    def test_variants_ab_still_render(self):
        for variant in ("A", "B"):
            r = te.render_thumbnail("Roz Nayi Reel", "snap",
                                    self._out(variant + ".png"), variant)
            self.assertEqual(r["size"], (1280, 720))
            self.assertTrue(r["safe_zone"]["ok"])


if __name__ == "__main__":
    unittest.main()
