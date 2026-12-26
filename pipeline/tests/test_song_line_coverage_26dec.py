"""26 Dec 2026 line-coverage jad (run #86) + permanent fix saboot.

Run #86 asal hisaab: gaana lyric 0.90 (35/39 shabd) +
confidence 0.55 pass tha, par ek 5-shabd line mein 3 mile
(2 ASR galti) toh purana per-line 2/3 niyam poora gaana
WAITING_FOR_VOCAL_REVIEW kar gaya, song video bani hi nahi.
Wahi 2/3 niyam vocal gate aur alignment gate dono mein copy
tha — ek theek karo toh dusra agli parat bankar atkta.

Fix: ek shared line_is_sung niyam dono gate mein — line tabhi
missing jab mile shabd max(2, ceil(count/2)) se kam hon.
Global lyric >=0.85 aur extra-shabd gate barkarar hai; asal
chhooti line (0-1 shabd) ab bhi rukti hai. Kasauti dheeli
nahi, asal ASR galti-dar se calibrated hai.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from song_lyric_alignment import align_reference_lyrics, line_is_sung
from song_vocal_quality import _lyric_match

# 8 line, kul 39 shabd (run #86 jaisi ginati), har shabd alag
# taaki DP milan saaf gine.
_WORDS = (
    "abhi shok liye likhta kabhi jarurat banjayegi aaj lafzon "
    "bayaan karta kal yehi mohabbat dil mera tera saath chale "
    "raat bhar yaad aaye subah nayi roshni laaye geet purana "
    "dhun meethi awaaz goonje mann khile phool khushboo hawa chali"
).split()
assert len(_WORDS) == 39, len(_WORDS)
_COUNTS = [5, 5, 5, 5, 5, 5, 5, 4]
LINES = []
_i = 0
for _c in _COUNTS:
    LINES.append(" ".join(_WORDS[_i:_i + _c]))
    _i += _c


def _timed(tokens):
    return [{"word": w, "start": i * 1.0, "end": i * 1.0 + 0.8}
            for i, w in enumerate(tokens)]


def _drop(tokens, *indices):
    drop = set(indices)
    return [w for i, w in enumerate(tokens) if i not in drop]


class LineIsSungRule(unittest.TestCase):
    def test_table(self):
        cases = [
            ((3, 5), True), ((2, 5), False),    # run #86 wali line
            ((2, 4), True), ((1, 4), False),
            ((3, 6), True), ((2, 6), False),
            ((2, 3), True), ((1, 3), False),
            ((2, 2), True), ((1, 2), False),
            ((1, 1), True), ((0, 1), False),
            ((0, 5), False), ((5, 5), True),
            ((0, 0), False), ((True, 5), False),
        ]
        for (matched, count), want in cases:
            self.assertEqual(line_is_sung(matched, count), want,
                             (matched, count))


class Run86Case(unittest.TestCase):
    def test_35_of_39_one_line_3_of_5_passes_both_gates(self):
        # Pehli line 3/5 (2 galti), do aur line mein 1-1 galti:
        # kul 35/39 = 0.897, run #86 jaisa hisaab.
        tokens = _drop(_WORDS, 0, 1, 7, 22)
        m = _lyric_match(LINES, _timed(tokens))
        self.assertEqual(m["matched_words"], 35)
        self.assertEqual(m["expected_words"], 39)
        self.assertGreaterEqual(m["score"], 0.85)
        self.assertEqual(m["missing_lines"], [], m)
        a = align_reference_lyrics(LINES, _timed(tokens), 120.0)
        self.assertEqual(a["status"], "ALIGNED", a["problems"])

    def test_whole_line_missing_still_waits_both_gates(self):
        # Ek poori 5-shabd line chhooti: global 34/39 = 0.87
        # pass hone par bhi gaana rukega — kasauti barkarar.
        tokens = _drop(_WORDS, 5, 6, 7, 8, 9)
        m = _lyric_match(LINES, _timed(tokens))
        self.assertGreaterEqual(m["score"], 0.85)
        self.assertEqual(m["missing_lines"], [LINES[1]], m)
        a = align_reference_lyrics(LINES, _timed(tokens), 120.0)
        self.assertEqual(a["status"], "WAITING_FOR_LYRIC_ALIGNMENT")

    def test_line_2_of_5_still_missing(self):
        tokens = _drop(_WORDS, 0, 1, 2)
        m = _lyric_match(LINES, _timed(tokens))
        self.assertEqual(m["missing_lines"], [LINES[0]], m)
        a = align_reference_lyrics(LINES, _timed(tokens), 120.0)
        self.assertEqual(a["status"], "WAITING_FOR_LYRIC_ALIGNMENT")

    def test_galat_gaana_reject(self):
        tokens = ("tere bina zindagi shikwa nahi koi bhi aur "
                  "kuchh bilkul alag shabd yahan wahan").split()
        m = _lyric_match(LINES, _timed(tokens))
        self.assertLess(m["score"], 0.85)
        self.assertTrue(m["missing_lines"])
        a = align_reference_lyrics(LINES, _timed(tokens), 120.0)
        self.assertEqual(a["status"], "WAITING_FOR_LYRIC_ALIGNMENT")

    def test_both_gates_agree(self):
        # Ek hi niyam, ek hi sach — koi parat baaki nahi.
        scenarios = [
            _WORDS,                       # perfect
            _drop(_WORDS, 0, 1, 7, 22),   # run #86
            _drop(_WORDS, 5, 6, 7, 8, 9),  # poori line gayab
            _drop(_WORDS, 0, 1, 2),       # line 2/5
            [],                           # khaali
        ]
        for tokens in scenarios:
            m = _lyric_match(LINES, _timed(tokens))
            a = align_reference_lyrics(LINES, _timed(tokens), 120.0)
            self.assertEqual(
                not m["missing_lines"],
                a["status"] == "ALIGNED",
                (tokens[:3], m["missing_lines"], a["problems"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
