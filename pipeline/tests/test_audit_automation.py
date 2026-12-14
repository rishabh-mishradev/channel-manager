import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dynamic_prompt_engine import generate, local_generate
from channel_formats import check_format, editing_before_after, ramtech_demo_reel
from storage_archive import route_for

class AuditAutomation(unittest.TestCase):
    def test_photo_only_snap_painting_ban(self):
        # Rishabh 14 Dec: painting nahi, photos chahiye — painting ab
        # Snap par bhi BAN, photo_realistic chalega
        self.assertTrue(check_format("snap", "photo_realistic"))
        with self.assertRaises(ValueError):
            check_format("snap", "painting")
        with self.assertRaises(ValueError):
            check_format("ramtech", "painting")
        with self.assertRaises(ValueError):
            check_format("editing", "fake_ai_demo")

    def test_dynamic_prompt_channel_rules(self):
        r = local_generate("ramtech", "cafe QR", seed=1)
        self.assertIn("painting BAN", r["prompt"])
        e = local_generate("editing", "wedding", seed=1)
        self.assertIn("before/after", e["prompt"])
        s = generate("snap", "intezaar", use_llm=False, seed=1)
        self.assertEqual(s["source"], "local-dynamic-engine")

    def test_anti_repeat(self):
        a = local_generate("snap", "yaad", seed=7)
        b = local_generate("snap", "yaad", history=[a["hash"]], seed=7)
        self.assertTrue(b["repeat_90d"])

    def test_storage_routes(self):
        self.assertEqual(route_for("script.md")[0], "text")
        self.assertEqual(route_for("reel.mp4")[0], "video_final")
        self.assertIn("50MB", route_for("reel.mp4")[1])

    def test_ffmpeg_templates(self):
        with tempfile.TemporaryDirectory() as d:
            import subprocess
            imgs = []
            for i, color in enumerate(("red", "blue")):
                p = os.path.join(d, f"{i}.png")
                subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i",
                                f"color={color}:s=800x1200", "-frames:v", "1", p],
                               check=True, capture_output=True)
                imgs.append(p)
            out1 = editing_before_after(imgs[0], imgs[1], os.path.join(d, "ba.mp4"), 2)
            out2 = ramtech_demo_reel(imgs, os.path.join(d, "demo.mp4"), 1)
            self.assertGreater(os.path.getsize(out1), 3000)  # solid rang = chhoti file, asal jaanch duration
            self.assertGreater(os.path.getsize(out2), 3000)

if __name__ == "__main__":
    unittest.main()
