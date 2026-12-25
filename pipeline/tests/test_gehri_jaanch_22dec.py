"""Gehri jaanch 22 Dec 2026 — paanch jad-fix ke regression test.

1. Kaggle poll-timeout par HF backup (test_backend_abc mein bhi).
2. BGM cross-role bareek kasauti (jhootha sim=1.0 block band).
3. Gate approval_ready ginati sakht (fail-proof dict ginna band).
4. ACE done branch mein MP3 lazmi (workflow marker).
5. Chotu 90s timer har koshish ka alag (app.js marker).
+ Scheduled run band: kisi workflow mein schedule trigger nahi.
"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def _fp(level, n=20):
    return {"kind": "audio", "version": "an-v1",
            "duration_sec": (n - 1) * 0.25 + 0.5,
            "tokens": [[level] * 8 for _ in range(n)]}


class TestGehriJaanch22Dec(unittest.TestCase):
    def test_bgm_cross_role_jhootha_block_nahi(self):
        import audio_novelty as an
        # Coarse kasauti par ye jodi sim=1.0 hai (har band +-1),
        # bareek MAD=1.0 > 0.375 par sim=0 — alag BGM hai.
        self.assertEqual(an.similarity(_fp(4), _fp(3)), 1.0)
        self.assertEqual(an.similarity_fine(_fp(4), _fp(3)), 0.0)
        state = {"mediaFingerprints": [
            {"kind": "audio", "channel": "snap",
             "job_id": "snap-song-2026-W52", "role": "song_master",
             "fp": _fp(3)}]}
        out = an.check_and_register(
            state, _fp(4), "editing-short-1", "editing", "bgm",
            env={})
        self.assertTrue(out["ok"], out)

    def test_bgm_asal_repeat_phir_bhi_block(self):
        import audio_novelty as an
        state = {"mediaFingerprints": [
            {"kind": "audio", "channel": "snap",
             "job_id": "snap-song-2026-W52", "role": "song_master",
             "fp": _fp(3)}]}
        out = an.check_and_register(
            state, _fp(3), "editing-short-2", "editing", "bgm",
            env={})
        self.assertFalse(out["ok"], out)

    def test_gate_approval_ready_sakht_ginati(self):
        import nightly_run as nr
        bad = {"id": "a", "generation_status": "done",
               "approval_pending": {"status": "pending",
                                    "probe_ok": False,
                                    "remote_verified": True,
                                    "package_ready": True}}
        good = {"id": "b", "generation_status": "done",
                "media_url": "https://example.supabase.co/b.mp4",
                "package_ready": True, "remote_verified": True,
                "approval_pending": {"status": "pending",
                                     "probe_ok": True,
                                     "remote_verified": True,
                                     "package_ready": True}}
        out = nr.gate_verdict({"generation_jobs": [bad, good]})
        self.assertEqual(out["approval_ready"], 1, out)

    def test_ace_mp3_lazmi_marker(self):
        yml = open(os.path.join(
            ROOT, ".github", "workflows", "nightly.yml"),
            encoding="utf-8").read()
        self.assertIn("sirf MP4 copy hua", yml)
        self.assertIn('c.lower().endswith(".mp3")', yml)

    def test_chotu_timer_har_koshish_alag(self):
        for name in ("app.js", os.path.join("deploy", "app.js")):
            src = open(os.path.join(ROOT, name),
                       encoding="utf-8").read()
            i = src.index("const _askBackend=async(force)=>{")
            seg = src[i:i + 600]
            self.assertIn("new AbortController()", seg, name)
            self.assertIn("setTimeout(()=>ctrl.abort(),90000)", seg,
                          name)

    def test_kaggle_poll_timeout_marker(self):
        src = open(os.path.join(
            ROOT, "pipeline", "generation_jobs.py"),
            encoding="utf-8").read()
        self.assertIn("kaggle_poll_timeout", src)
        self.assertIn("HF backup try hoga", src)

    def test_koi_scheduled_run_nahi(self):
        wf = os.path.join(ROOT, ".github", "workflows")
        for name in sorted(os.listdir(wf)):
            if not name.endswith((".yml", ".yaml")):
                continue
            text = open(os.path.join(wf, name),
                        encoding="utf-8").read()
            for line in text.splitlines():
                stripped = line.strip()
                if stripped.startswith("#"):
                    continue
                self.assertIsNone(
                    re.match(r"schedule\s*:", stripped),
                    f"{name}: schedule trigger mila — scheduled "
                    "run band hai (22 Dec aadesh)")
                self.assertIsNone(
                    re.match(r"-\s*cron\s*:", stripped),
                    f"{name}: cron mila — scheduled run band hai")


if __name__ == "__main__":
    unittest.main()
