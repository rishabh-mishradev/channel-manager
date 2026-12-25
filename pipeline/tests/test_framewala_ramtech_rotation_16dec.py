"""Rishabh faisla 16 Dec 11:45 IST test.

FrameWala sirf before/after nahi — 17 format ghumte hain, AI photo
par asal edit filter. RamTech occupation/service/problem rotation,
concept demo label ke saath gate pass, bina label HOLD.
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import datetime

import weekly_queue
import ramtech_p0


def _plan():
    # Din-wise seed: poora hafta roz apply karke jodo
    state = {}
    for day in range(14, 21):
        now = datetime.datetime(2026, 12, day, 4, 0,
                                tzinfo=datetime.timezone.utc)
        weekly_queue.apply_weekly_plan(
            state, {"WEEKLY_QUEUE_ENABLED": "true"}, now)
    return state["posts"]


class TestFrameWalaRotation(unittest.TestCase):
    def test_17_formats_six_distinct_in_week(self):
        self.assertEqual(len(weekly_queue.FRAMEWALA_FORMATS), 17)
        ids = [f[0] for f in weekly_queue.FRAMEWALA_FORMATS]
        self.assertIn("ai_before_after", ids)
        for pkg in ("portrait_grade", "bicycle_crop",
                    "architecture_perspective", "night_market_low_light",
                    "monsoon_bw", "sprinter_panning", "macro_marigold",
                    "narmada_panorama", "thali_white_balance",
                    "bhopal_hdr", "bee_falls_nd", "hanle_milky_way",
                    "potter_flash", "cpl_glass_bangles",
                    "aperture_old_delhi", "kite_silhouette"):
            self.assertIn(pkg, ids)
        editing = [j for j in _plan() if j["channel"] == "editing" and j["kind"] == "reels"]
        self.assertEqual(len(editing), 6)
        self.assertEqual(len({j["format"] for j in editing}), 6)
        self.assertEqual(len({j["topic"] for j in editing}), 6)
        for j in editing:
            self.assertEqual(j["visual_source"], "ai_photo_edit_filter")


class TestRamTechRotation(unittest.TestCase):
    def test_occupation_service_problem_distinct(self):
        ram = [j for j in _plan() if j["channel"] == "ramtech" and j["kind"] == "reels"]
        self.assertEqual(len(ram), 6)
        self.assertEqual(len({j["occupation"] for j in ram}), 6)
        for j in ram:
            self.assertTrue(j["service"].strip())
            self.assertTrue(j["problem"].strip())
            self.assertIn(j["occupation"], j["topic"])
            self.assertEqual(j["concept_label"], "concept demo")
            self.assertEqual(j["visual_source"], "concept_demo")

    def test_gate_concept_demo_label_passes(self):
        ram = [j for j in _plan() if j["channel"] == "ramtech" and j["kind"] == "reels"][0]
        g = ramtech_p0.gate(ram)
        self.assertTrue(g["ok"], g)
        self.assertEqual(g["status"], "concept_demo")

    def test_gate_unlabeled_mockup_still_hold(self):
        g = ramtech_p0.gate({"channel": "ramtech", "title": "Cafe demo"})
        self.assertFalse(g["ok"])
        self.assertEqual(g["status"], "hold")
        # label hai par brief nahi — phir bhi HOLD
        g = ramtech_p0.gate({"channel": "ramtech", "title": "Cafe",
                             "visual_source": "concept_demo",
                             "concept_label": "concept demo"})
        self.assertFalse(g["ok"])


class TestEditFilterReal(unittest.TestCase):
    def test_filter_changes_pixels(self):
        from PIL import Image
        import reel_factory as rf
        img = Image.new("RGB", (200, 300), (120, 90, 60))
        # thoda pattern taaki filter ka farak dikhe
        for x in range(0, 200, 20):
            for y in range(0, 300, 20):
                img.putpixel((x, y), (240, 200, 40))
        for fmt, _label, _topic in weekly_queue.FRAMEWALA_FORMATS:
            out = rf.apply_edit_filter(img, fmt)
            self.assertEqual(out.size, img.size, fmt)
            self.assertNotEqual(list(out.getdata()),
                                list(img.getdata()), fmt)

    def test_ai_photo_edit_backgrounds(self):
        from PIL import Image
        import reel_factory as rf
        with tempfile.TemporaryDirectory() as td:
            ai = os.path.join(td, "ai.jpg")
            img = Image.new("RGB", (540, 960), (90, 130, 170))
            for x in range(0, 540, 30):
                for y in range(0, 960, 30):
                    img.putpixel((x, y), (250, 210, 80))
            img.save(ai, quality=92)
            job = {"id": "fw-test", "kind": "editing",
                   "channel": "editing", "format": "monsoon_bw",
                   "format_label": "Monsoon black and white",
                   "topic": "AI monsoon photo par black and white edit",
                   "ai_photo_path": ai}
            imgs, src = rf.backgrounds(job, 4, td)
            self.assertEqual(len(imgs), 4)
            self.assertIn("asal edit filter", src)
            gate = rf.quality_gate(
                imgs, ["line ek", "line do", "line teen", "line chaar"],
                "editing", bg_source=src)
            self.assertFalse(any("mockup" in r for r in gate["reasons"]),
                             gate)

    def test_ramtech_concept_demo_backgrounds(self):
        # Run #81/#82: drawn concept-demo band — asal per-line
        # photo chahiye, network band ho toh saaf missing wajah
        # + manifest, nakli scene kabhi nahi.
        import reel_factory as rf
        with tempfile.TemporaryDirectory() as td:
            job = {"id": "rt-test", "kind": "ramtech",
                   "channel": "ramtech",
                   "visual_source": "concept_demo",
                   "concept_label": "concept demo",
                   "occupation": "cafe", "service": "QR ordering",
                   "problem": "rush mein order deri"}
            _old = os.environ.get("REEL_FACTORY_NO_NET")
            os.environ["REEL_FACTORY_NO_NET"] = "1"
            try:
                with self.assertRaises(rf.SnapPhotoUnavailable):
                    rf.backgrounds(job, 4, td,
                                   lines=["line ek", "line do",
                                          "line teen", "line chaar"])
            finally:
                if _old is None:
                    os.environ.pop("REEL_FACTORY_NO_NET", None)
                else:
                    os.environ["REEL_FACTORY_NO_NET"] = _old
            self.assertEqual(len(job.get("photo_manifest") or []), 4)
            self.assertTrue(all(
                m.get("status") != "ready"
                for m in job["photo_manifest"]))


if __name__ == "__main__":
    unittest.main()
