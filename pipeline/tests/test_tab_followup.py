import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from analytics_api import parse_csv_metrics, youtube_analytics
from channel_formats import check_format
from clip_engine import (editing_intake, ken_burns_clip, ramtech_five_angles,
                         word_captions_ass)
from storage_archive import route_for

class TabFollowup(unittest.TestCase):
    def test_hybrid_storage_size_routing(self):
        self.assertEqual(route_for("reel.mp4", 20 * 1048576)[0], "video_final")
        self.assertEqual(route_for("long.mp4", 200 * 1048576)[0], "assets")
        self.assertEqual(route_for("script.md")[0], "text")
        self.assertIn("50MB", route_for("reel.mp4", 20 * 1048576)[1])

    def test_channel_clip_formats(self):
        self.assertTrue(check_format("snap", "ken_burns"))
        self.assertTrue(check_format("ramtech", "motion_graphics"))
        self.assertTrue(check_format("ramtech", "broll_real"))
        with self.assertRaises(ValueError):
            check_format("ramtech", "painting")
        with self.assertRaises(ValueError):
            check_format("editing", "fake_ai_demo")

    def test_ramtech_five_angles(self):
        angles = ramtech_five_angles("Ram Cafe QR")
        self.assertEqual(len(angles), 5)
        self.assertTrue(all(a["cta"] == "Comment DEMO" for a in angles))

    def test_csv_analytics_and_api_skip(self):
        rows = parse_csv_metrics("Title,Views,Likes\nMeri Reel,1000,50\n")
        self.assertEqual(rows[0]["views"], 1000)
        os.environ.pop("YT_OAUTH_ACCESS_TOKEN", None)
        self.assertIn("error", youtube_analytics("2026-12-01", "2026-12-13"))

    def test_word_captions_one_line(self):
        with tempfile.TemporaryDirectory() as d:
            out = word_captions_ass(
                [{"word": "Tenu", "start": 0.0, "end": 0.5},
                 {"word": "yaad", "start": 0.5, "end": 1.0}],
                os.path.join(d, "cap.ass"))
            text = open(out, encoding="utf-8").read()
            self.assertEqual(text.count("Dialogue:"), 2)

    def test_editing_intake_and_ken_burns(self):
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "raw1.jpg"), "wb").write(b"raw")
            open(os.path.join(d, "edited1.jpg"), "wb").write(b"edited")
            self.assertTrue(editing_intake(d)["ready"])
            import subprocess
            img = os.path.join(d, "scene.png")
            subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i",
                            "color=navy:s=800x1400", "-frames:v", "1", img],
                           check=True, capture_output=True)
            out = ken_burns_clip(img, os.path.join(d, "kb.mp4"), seconds=1)
            self.assertGreater(os.path.getsize(out), 3000)

if __name__ == "__main__":
    unittest.main()
