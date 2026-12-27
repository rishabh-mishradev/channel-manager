"""Audio clarity (27 Dec 2026) — MP3 derivative loudness behavior.

Pehle Approval ka MP3 raw ACE WAV ka transcode tha (koi loudnorm nahi),
jabki video -14 LUFS par normalize hota tha — ek hi gaana MP3 mein
dheema/tez aur video mein theek lagta tha. Ab MP3 par bhi wahi
loudnorm chain lagti hai (44.1k / 192k MP3).
"""
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

import generation_jobs as gj  # noqa: E402


def _lufs(path):
    """ffmpeg loudnorm se integrated LUFS + true peak naapo."""
    p = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", path, "-af",
         "loudnorm=I=-23:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, timeout=120)
    m = re.search(r"\{\s*\"input_i\".*?\}", p.stderr, re.S)
    if not m:
        raise AssertionError("loudnorm JSON nahi mila: " + p.stderr[-200:])
    d = json.loads(m.group(0))
    return float(d["input_i"]), float(d["input_tp"])


class TestMp3Clarity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.td = tempfile.mkdtemp(prefix="audio_clarity_")
        cls.wav = os.path.join(cls.td, "quiet-master.wav")
        # Dheemi (-30 dBFS jaisi) 8s tone-mix master
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
             "aevalsrc=0.03*sin(2*PI*220*t)+0.02*sin(2*PI*440*t):s=48000:d=8",
             "-c:a", "pcm_s16le", cls.wav], check=True, timeout=120)

    def test_mp3_loudness_video_jaisi_hai(self):
        in_lufs, _ = _lufs(self.wav)
        self.assertLess(in_lufs, -20.0, "fixture dheema hona chahiye")
        res = gj._make_mp3_derivative(self.wav, self.td, "clarity-test")
        self.assertFalse(res.get("error"), res)
        out_lufs, out_tp = _lufs(res["file"])
        self.assertTrue(math.isfinite(out_lufs))
        self.assertGreater(out_lufs, in_lufs + 6.0,
                           f"MP3 normalize nahi hua: {in_lufs} -> {out_lufs}")
        self.assertLessEqual(out_tp, 0.0, f"true peak clip: {out_tp}")
        self.assertGreater(res["duration_sec"], 7.0)


if __name__ == "__main__":
    unittest.main()
