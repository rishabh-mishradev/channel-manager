import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

class T(unittest.TestCase):
    def test_meta_atomic(self):
        import meta_token_refresh as m
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "env")
            open(path, "w").write("purana\n")
            m.write_env_file({"_new_token": "x"*30, "issued_at": "2026-12-24"}, path)
            txt = open(path).read()
            self.assertIn("META_TOKEN_ISSUED_AT=2026-12-24", txt)
            self.assertEqual(os.listdir(d), ["env"])  # temp bacha nahi
            if os.name != "nt":  # Windows par POSIX mode nahi hota (666 dikhta hai)
                self.assertEqual(oct(os.stat(path).st_mode)[-3:], "600")
    def test_lyric_line(self):
        import generation_jobs as g
        self.assertEqual(g._lines({"lyric_line": "pehli line\ndusri line"}, limit=None),
                         ["pehli line", "dusri line"])
        self.assertEqual(g._lines({"lyric_line": "[Chorus]"}, limit=None), [])
    def test_reel_kind_fingerprint(self):
        import channel_manifest as c
        self.assertIn("reel_kind", c._APPROVAL_FIELDS)
        self.assertIn("generation_kind", c._APPROVAL_FIELDS)
    def test_ace_gate(self):
        import nightly_run as n
        base = {"ENSURE_REEL_JOB": "true", "ACE_LYRICS": "line ek"}
        out = n.ensure_song_reel_job({}, {**base, "ACE_ENABLED": "false"})
        self.assertEqual(out["status"], "blocked"); self.assertIn("ACE_ENABLED", out["wajah"])
        out = n.ensure_song_reel_job({}, {**base, "ACE_ROUTE": "official"})
        self.assertEqual(out["status"], "blocked"); self.assertIn("ACE_ROUTE", out["wajah"])
    def test_ffprobe_first(self):
        import song_audio_quality as s
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            f.write(b"not audio"); path = f.name
        try:
            r = s.inspect_song_audio(path, ffprobe="ffprobe-nahi-hai-xyz")
            self.assertFalse(r["ok"]); self.assertIn("ffprobe", " ".join(r["problems"]))
        finally:
            os.unlink(path)

if __name__ == "__main__":
    unittest.main()
