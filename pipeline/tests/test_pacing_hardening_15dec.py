# pipeline/tests/test_pacing_hardening_15dec.py
"""Pacing hardening (15 Dec Mercury draft): har shot asal visual lazmi,
>3s bina caption FAIL, hook warning par ok nahi, caption shabd
<0.08s problem, bidi/zero-width/surrogate reject (Devanagari
ZWJ/ZWNJ conjunct barkarar). Network zero, posting band."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pacing


class TestAnalyzePacing(unittest.TestCase):
    def test_good_shots_pass(self):
        shots = [{"start": 0, "end": 2, "visual": "photo a", "words": 4},
                 {"start": 2, "end": 4, "visual": "photo b", "words": 4}]
        result = pacing.analyze_pacing(shots, duration=4)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["score"], 100)

    def test_missing_visual_fails(self):
        shots = [{"start": 0, "end": 4, "words": 5}]
        result = pacing.analyze_pacing(shots, duration=4)
        self.assertFalse(result["ok"])
        self.assertLess(result["score"], 100)
        self.assertTrue(any("visual khaali" in w for w in result["warnings"]))

    def test_whitespace_visual_fails(self):
        shots = [{"start": 0, "end": 4, "visual": "   ", "words": 5}]
        result = pacing.analyze_pacing(shots, duration=4)
        self.assertFalse(result["ok"])
        self.assertTrue(any("visual khaali" in w for w in result["warnings"]))

    def test_empty_visual_fails(self):
        shots = [{"start": 0, "end": 2, "visual": "", "words": 4},
                 {"start": 2, "end": 4, "visual": "photo b", "words": 4}]
        result = pacing.analyze_pacing(shots, duration=4)
        self.assertFalse(result["ok"])
        self.assertTrue(any("visual khaali hai: shot 0" in w
                            for w in result["warnings"]))

    def test_bidi_visual_rejected(self):
        shots = [{"start": 0, "end": 4, "visual": "\u202Etext", "words": 5}]
        with self.assertRaises(ValueError):
            pacing.analyze_pacing(shots, duration=4)

    def test_zero_width_visual_rejected(self):
        shots = [{"start": 0, "end": 4, "visual": "a\u200Bb", "words": 5}]
        with self.assertRaises(ValueError):
            pacing.analyze_pacing(shots, duration=4)

    def test_lone_surrogate_visual_rejected(self):
        shots = [{"start": 0, "end": 4, "visual": "a\ud800b", "words": 5}]
        with self.assertRaises(ValueError):
            pacing.analyze_pacing(shots, duration=4)

    def test_devanagari_zwj_conjunct_allowed(self):
        shots = [{"start": 0, "end": 2, "visual": "क\u200Dष", "words": 4},
                 {"start": 2, "end": 4, "visual": "photo b", "words": 4}]
        result = pacing.analyze_pacing(shots, duration=4)
        self.assertTrue(result["ok"], result)

    def test_devanagari_zwnj_allowed(self):
        shots = [{"start": 0, "end": 2, "visual": "क\u200Cष", "words": 4},
                 {"start": 2, "end": 4, "visual": "photo b", "words": 4}]
        result = pacing.analyze_pacing(shots, duration=4)
        self.assertTrue(result["ok"], result)

    def test_devanagari_visual_passes(self):
        shots = [{"start": 0, "end": 2, "visual": "गाँव की सुबह", "words": 4},
                 {"start": 2, "end": 4, "visual": "खेत का रास्ता", "words": 4}]
        result = pacing.analyze_pacing(shots, duration=4)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["score"], 100)

    def test_no_captions_duration_14_fails(self):
        shots = [
            {"start": 0, "end": 7, "visual": "a", "words": 0},
            {"start": 7, "end": 14, "visual": "b", "words": 0},
        ]
        result = pacing.analyze_pacing(shots, duration=14)
        self.assertFalse(result["ok"])
        self.assertTrue(any("puri video mein caption" in w
                            for w in result["warnings"]))

    def test_missing_words_key_over_3s_fails(self):
        shots = [{"start": 0, "end": 2, "visual": "a"},
                 {"start": 2, "end": 4, "visual": "b"}]
        result = pacing.analyze_pacing(shots, duration=4)
        self.assertFalse(result["ok"])
        self.assertTrue(any("puri video mein caption" in w
                            for w in result["warnings"]))

    def test_single_2_9s_shot_no_words_fails(self):
        shots = [{"start": 0, "end": 2.9, "visual": "a", "words": 0}]
        result = pacing.analyze_pacing(shots, duration=2.9)
        self.assertFalse(result["ok"])
        self.assertTrue(any("hook" in w for w in result["warnings"]))


class TestCaptionQA(unittest.TestCase):
    def test_bidi_word_problem(self):
        words = [{"word": "\u202Ehello", "start": 0, "end": 0.5}]
        result = pacing.caption_qa(words, duration=1)
        self.assertFalse(result["ok"])
        self.assertTrue(any("bidi" in p for p in result["problems"]))

    def test_surrogate_word_problem(self):
        words = [{"word": "a\ud800b", "start": 0, "end": 0.5}]
        result = pacing.caption_qa(words, duration=1)
        self.assertFalse(result["ok"])
        self.assertTrue(any("surrogate" in p for p in result["problems"]))

    def test_short_word_duration_problem(self):
        words = [{"word": "hi", "start": 0, "end": 0.001}]
        result = pacing.caption_qa(words, duration=1)
        self.assertFalse(result["ok"])
        self.assertTrue(any("0.08" in p for p in result["problems"]))

    def test_normal_hindi_caption_ok(self):
        words = [
            {"word": "नमस्ते", "start": 0, "end": 0.5},
            {"word": "दुनिया", "start": 0.5, "end": 1.0},
        ]
        result = pacing.caption_qa(words, duration=1)
        self.assertTrue(result["ok"], result)

    def test_danda_still_normalized(self):
        result = pacing.caption_qa(
            [{"word": "नमस्ते।", "start": 0, "end": 1}], 1,
            expected_text="नमस्ते")
        self.assertEqual(result["match_ratio"], 1.0)
        self.assertTrue(result["ok"], result)

    def test_secret_not_leaked_in_problem(self):
        secret = "ghp_" + "abc123"
        words = [{"word": "\u202E" + secret, "start": 0, "end": 0.5}]
        result = pacing.caption_qa(words, duration=1)
        self.assertFalse(result["ok"])
        for p in result["problems"]:
            self.assertNotIn(secret, p)


if __name__ == "__main__":
    unittest.main()
