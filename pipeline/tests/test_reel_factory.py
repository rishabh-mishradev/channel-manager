import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import reel_factory as rf

class T(unittest.TestCase):
    def test_queue_five(self):
        self.assertEqual(len(rf.QUEUE), 5)
        kinds = [j["kind"] for j in rf.QUEUE]
        self.assertEqual(kinds, ["song", "shayari", "bakchodi", "editing", "ramtech"])
    def test_lyrics_exact(self):
        self.assertIn("Abhi shok ke liye likhta hu", rf.LYRICS)
        self.assertIn("Mohabbat ka khy kasur tha jalim", rf.SHAYARI)
    def test_ace_recipe(self):
        p = rf.ace_payload(rf.LYRICS)
        self.assertEqual((p["bpm"], p["steps"], p["vocal_language"]), (84, 8, "hi"))
        self.assertTrue(p["thinking"])
    def test_ace_dry_run_no_network(self):
        os.environ.pop("ACE_ENABLED", None)
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            job = rf.ace_submit(rf.ace_payload(rf.LYRICS), d)
            self.assertEqual(job["status"], "dry-run")
    def test_fallback_scripts(self):
        for j in rf.QUEUE:
            lines, src = rf.script_lines(j)
            self.assertGreaterEqual(len(lines), 4)

if __name__ == "__main__":
    unittest.main()
