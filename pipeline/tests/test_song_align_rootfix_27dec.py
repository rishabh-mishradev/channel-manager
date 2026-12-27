"""Run #88 asal jad / run #89 fix (27 Dec 2026): lyric alignment.

Run #88 ka best take vocal/lyric score mein pass tha (MP3 uploaded),
par alignment gate ne 3 problems diye:
    line 4 overlaps previous line;
    line end does not match last word end;
    line start does not match first word start

Jad: `_dp_assign` ek observed shabd ko do expected shabdon se jod
sakta hai (`_merge` / `_pair`), aur woh dono shabd do alag lines ke
ho sakte hain. Aisa word line boundary par mid se bantta hai, par
line ka start/end raw observed word se liya jata tha — isliye line
apne hi assigned words se mismatch karti thi aur overlap problem
aati thi. Sahi gaana bhi isliye WAITING mein marta tha.

Fix: line start/end apne assigned shabdon (min start, max end) se.
Gate dheela nahi — line_is_sung, span/skipped seema aur
validate_word_timestamps recheck sab waisa hi hai.
"""
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from song_lyric_alignment import (  # noqa: E402
    align_reference_lyrics,
    validate_word_timestamps,
)


def _words(tokens, gap=0.0):
    out = []
    t = 0.0
    for w in tokens:
        out.append({"word": w, "start": t, "end": t + 0.5})
        t += 0.5 + gap
    return out


class CrossLineWordSplit(unittest.TestCase):
    def test_run88_cross_line_merge_aligns_clean(self):
        lines = ["पहली पंक्ति के शब्द यहाँ", "दूसरी पंक्ति के शब्द यहाँ"]
        # ASR ne line 0 ka aakhri shabd + line 1 ka pehla shabd ek
        # word mein jod diya (run #88 jaisi merge).
        words = [
            {"word": "पहली", "start": 0.0, "end": 0.5},
            {"word": "पंक्ति", "start": 0.5, "end": 1.0},
            {"word": "के", "start": 1.0, "end": 1.2},
            {"word": "शब्द", "start": 1.2, "end": 1.5},
            {"word": "यहाँदूसरी", "start": 1.5, "end": 2.2},
            {"word": "पंक्ति", "start": 2.2, "end": 2.8},
            {"word": "के", "start": 2.8, "end": 3.0},
            {"word": "शब्द", "start": 3.0, "end": 3.4},
            {"word": "यहाँ", "start": 3.4, "end": 4.0},
        ]
        out = align_reference_lyrics(lines, words, 10.0)
        self.assertEqual(out["status"], "ALIGNED", out["problems"])
        self.assertEqual(out["problems"], [])
        self.assertEqual(validate_word_timestamps(out, 10.0), [])
        l0, l1 = out["lines"]
        # Line timestamps apne assigned words se milte hain (exact).
        self.assertEqual(l0["start"], min(w["start"] for w in l0["words"]))
        self.assertEqual(l0["end"], max(w["end"] for w in l0["words"]))
        self.assertEqual(l1["start"], min(w["start"] for w in l1["words"]))
        self.assertEqual(l1["end"], max(w["end"] for w in l1["words"]))
        # Shared word mid par banta hai: line 0 khatm, line 1 shuru —
        # overlap nahi, ek hi word dono line ko poora nahi milta.
        self.assertAlmostEqual(l0["end"], 1.85)
        self.assertAlmostEqual(l1["start"], 1.85)
        self.assertLessEqual(l0["end"], l1["start"])

    def test_merge_at_other_line_boundaries_aligns(self):
        lines = [
            "kalam se likha ek git",
            "kitab mein rakh diya sapna",
            "dariya ne suni ek baat",
            "sitara bhi muskaya raat",
        ]
        flat = [w for line in lines for w in line.split()]
        # Har line boundary par merge banao (har word ka apna
        # phonetic roop saaf hai, isliye DP merge pakka karta hai).
        for boundary in (1, 2, 3):
            left = flat[boundary - 1]
            right = flat[boundary]
            obs = []
            i = 0
            while i < len(flat):
                if i == boundary - 1:
                    obs.append(left + right)
                    i += 2
                    continue
                obs.append(flat[i])
                i += 1
            out = align_reference_lyrics(lines, _words(obs), 60.0)
            self.assertEqual(out["status"], "ALIGNED",
                             (boundary, out["problems"]))
            self.assertEqual(validate_word_timestamps(out, 60.0), [],
                             (boundary, out["lines"]))
            prev_end = None
            for line in out["lines"]:
                if line["start"] is None:
                    continue
                self.assertEqual(line["start"],
                                 min(w["start"] for w in line["words"]))
                self.assertEqual(line["end"],
                                 max(w["end"] for w in line["words"]))
                if prev_end is not None:
                    self.assertGreaterEqual(line["start"], prev_end)
                prev_end = line["end"]

    def test_real_chhooti_line_ab_bhi_rukti_hai(self):
        # Kasauti dheeli nahi: ek poori line gayab = ALIGNED nahi.
        lines = ["kalam se likha ek git", "kitab mein rakh diya sapna"]
        obs = "kalam se likha ek git".split()
        out = align_reference_lyrics(lines, _words(obs), 30.0)
        self.assertEqual(out["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertTrue(out["problems"])

    def test_galat_gaana_ab_bhi_ruktur_hai(self):
        lines = ["kalam se likha ek git", "kitab mein rakh diya sapna"]
        obs = "bilkul alag shabd yahan koi nahi".split()
        out = align_reference_lyrics(lines, _words(obs), 30.0)
        self.assertEqual(out["status"], "WAITING_FOR_LYRIC_ALIGNMENT")


class Mp4ProbeNoFalseError(unittest.TestCase):
    def test_no_mp4_par_false_error_annotation_nahi(self):
        # Run #87 mein MP4 probe skip hone par bhi workflow annotation
        # "generation fail" error dikh raha tha. Ab subprocess saaf
        # message deta hai; skip/pass/fail level wrapper tay karta hai.
        root = os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))))
        script = os.path.join(root, "pipeline", "media_probe.py")
        with tempfile.TemporaryDirectory() as td:
            r = subprocess.run([sys.executable, script], cwd=td,
                               capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("::error::", r.stdout + r.stderr)
        self.assertIn("koi MP4 file nahi mili", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
