"""29 Dec: 6/36 cap sirf auto weekly short par; bada/user gaana
cap se katega nahi, section-wise plan, stitch nahi, gate wahi."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import song_permanent as sp  # noqa: E402


class LongSongPlanTest(unittest.TestCase):
    def test_auto_short_cap_enforced_no_truncation(self):
        lines = [f"line {i} hai ye" for i in range(8)]
        res = sp.lyrics_plan(lines, source="auto_weekly_short")
        self.assertIn("error", res)

    def test_auto_short_within_cap_ok(self):
        res = sp.lyrics_plan(["dil ki baat hai"] * 6,
                             source="auto_weekly_short")
        self.assertTrue(res["cap_applied"])
        self.assertEqual(res["lines"], 6)

    def test_long_user_song_not_capped(self):
        lines = (["[Verse]"] + [f"verse line {i} hai ye"
                                for i in range(16)]
                 + ["[Chorus]"] + [f"chorus line {i} hai"
                                   for i in range(4)])
        res = sp.lyrics_plan(lines, source="user")
        self.assertEqual(res["kind"], "long")
        self.assertFalse(res["cap_applied"])
        self.assertEqual(res["lines"], 20)
        self.assertFalse(res["stitch"])
        self.assertEqual(res["generation"],
                         "whole-song-one-ace-call")
        # Har section ACE-friendly size mein, kul lines poori.
        self.assertEqual(sum(s["lines"] for s in res["sections"]), 20)
        for s in res["sections"]:
            self.assertLessEqual(s["lines"], 6)
            self.assertLessEqual(s["words"], 36)

    def test_no_stitch_code(self):
        # Vyavhaar jaanch, source-grep nahi (C48 ratchet jad):
        # module mein stitch naam ka koi callable hai hi nahi.
        self.assertFalse(hasattr(sp, "stitch_audio"))
        self.assertEqual(
            [n for n in vars(sp) if "stitch" in n.lower()], [])

    def test_safety_ceiling_40_blocked_not_truncated(self):
        res = sp.lyrics_plan([f"line {i} hai" for i in range(41)],
                             source="user")
        self.assertIn("error", res)
        self.assertIn("40", res["error"])
        ok = sp.lyrics_plan([f"line {i} hai" for i in range(40)],
                            source="long")
        self.assertNotIn("error", ok)
        self.assertEqual(ok["lines"], 40)

    def test_empty_and_unknown_source_blocked(self):
        self.assertIn("error", sp.lyrics_plan([], source="user"))
        self.assertIn("error", sp.lyrics_plan(
            ["[Verse]", "[Chorus]"], source="user"))
        self.assertIn("error", sp.lyrics_plan(
            ["dil hai"], source="kuchbhi"))

    def test_duration_grows_with_words_same_floor(self):
        short = sp.lyrics_plan(["dil ki baat hai"] * 6,
                               source="auto_weekly_short")
        long = sp.lyrics_plan(
            [f"verse line {i} hai ye dil se" for i in range(20)],
            source="user")
        self.assertGreaterEqual(short["duration_seconds"], 30)
        self.assertGreater(long["duration_seconds"],
                           short["duration_seconds"])
        self.assertLessEqual(long["duration_seconds"], 300)

    def test_oversize_single_line_flagged_not_cut(self):
        res = sp.lyrics_plan([" ".join(["shabd"] * 60)],
                             source="user")
        self.assertNotIn("error", res)
        self.assertEqual(res["oversize_lines"], [0])
        self.assertEqual(res["words"], 60)


if __name__ == "__main__":
    unittest.main()
