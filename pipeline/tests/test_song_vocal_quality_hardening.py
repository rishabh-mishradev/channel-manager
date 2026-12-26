import unittest
from unittest.mock import patch, MagicMock
import tempfile
import os
import array
import math
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from song_vocal_quality import (
    validate_song_vocals,
    _lyric_match,
    _normalize_word,
    _bad,
)
import generation_jobs
from generation_jobs import _compact_vocal_qa


class TestValidateSongVocals(unittest.TestCase):
    """Tests for validate_song_vocals."""

    def _make_audio_report(self, status="PASS", rms=-20.0, problems=None):
        return {
            "status": status,
            "rms_dbfs": rms,
            "problems": problems or [],
        }

    def _make_file(self, content=b"fake"):
        f = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
        f.write(content)
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    def _make_pcm(self, seconds=2.0, freq=100.0, amp=10000):
        """Generate a sine wave PCM stream (16kHz, 16-bit mono)."""
        n = int(seconds * 16000)
        samples = []
        for i in range(n):
            v = int(amp * math.sin(2 * math.pi * freq * i / 16000))
            samples.append(v)
        return array.array("h", samples).tobytes()

    def test_compact_vocal_qa_preserves_failure_metrics(self):
        summary = _compact_vocal_qa({
            "status": "WAITING_FOR_VOCAL_REVIEW",
            "singing_confidence": 0.91,
            "reasons": ["singing confidence 0.62 is below 0.75"],
            "lyric_match": {
                "score": 0.42,
                "matched_words": 6,
                "expected_words": 14,
                "missing_lines": ["Kal yehi mohabbat ban jayegi"],
                "line_matches": [{
                    "line": "Kal yehi mohabbat ban jayegi",
                    "matched_words": 2, "expected_words": 5,
                }],
            },
        }, {"status": "NOT_ALIGNED", "problems": ["not persisted"]})

        self.assertEqual(summary["status"], "WAITING_FOR_VOCAL_REVIEW")
        self.assertEqual(summary["singing_confidence"], 0.91)
        self.assertEqual(summary["reasons"],
                         ["singing confidence 0.62 is below 0.75"])
        self.assertEqual(summary["lyric_match"]["score"], 0.42)
        self.assertEqual(summary["lyric_match"]["matched_words"], 6)
        self.assertEqual(summary["lyric_match"]["expected_words"], 14)
        self.assertEqual(summary["lyric_match"]["missing_lines"],
                         ["Kal yehi mohabbat ban jayegi"])
        self.assertEqual(summary["lyric_match"]["line_matches"][0][
            "matched_words"], 2)
        self.assertEqual(summary["alignment_status"], "NOT_ALIGNED")
        self.assertEqual(_compact_vocal_qa({"status": "bad"}, None),
                         {"status": "bad"})

    def test_medium_singing_score_calibrated_pass_lyric_unverified(self):
        # 26 Dec calibration: asal gaane naye naap par 0.385-0.586,
        # isliye HIGH seema 0.75 se 0.55 hui. 0.582 ab confidence
        # pass hai; bina lyric jaanch ke phir bhi WAITING rahega.
        path = self._make_file()
        pitch = {
            "voiced_ratio": 0.7806666666666666,
            "median_f0_hz": 102.56410256410257,
            "f0_std_semitones": 9.030483864998182,
            "sustained_note_ratio": 0.730999146029035,
            "frame_count": 1500,
            "avg_jitter_st": 1.8332066356621053,
            "movement_ratio": 0.1452991452991453,
        }
        with patch("song_vocal_quality._analyze_pitch", return_value=pitch), \
                patch("song_vocal_quality.subprocess.run",
                      return_value=MagicMock(returncode=0, stdout=self._make_pcm())):
            result = validate_song_vocals(
                path, audio_report=self._make_audio_report())
        self.assertEqual(result["status"], "WAITING_FOR_VOCAL_REVIEW")
        self.assertTrue(result["vocal_present"])
        self.assertAlmostEqual(result["singing_confidence"], 0.5820, places=3)
        self.assertFalse(any("is below" in r for r in result["reasons"]),
                         result["reasons"])
        self.assertTrue(any("lyric match not verified" in r
                            for r in result["reasons"]), result["reasons"])

    def test_high_global_score_cannot_hide_undercovered_lyric_line(self):
        path = self._make_file()
        pitch = {
            "voiced_ratio": 0.8, "median_f0_hz": 180.0,
            "f0_std_semitones": 2.0, "sustained_note_ratio": 0.8,
            "frame_count": 1500, "avg_jitter_st": 1.0,
            "movement_ratio": 0.5,
        }
        # 26 Dec line_is_sung calibration: 3/6 wali line ab gayi
        # hui mani jati hai (run #86), isliye asal chhooti line
        # 2/6 se parkho — global score phir bhi 0.85 se upar hai,
        # par missing line gaana rokegi. Kasauti barkarar.
        lines = [
            "Abhi shok ke liye likhta hu",
            "Kabhi jarurat ban jayegi",
            "Aaj lafzon mein bayaan karta hoon",
            "Kal yehi mohabbat ban jayegi",
            "Dil mera tera saath chale raat",
            "Subah nayi roshni laaye geet",
        ]
        transcript = (
            "likhta hu kabhi jarurat ban jayegi "
            "aaj lafzon mein bayaan karta hoon "
            "kal yehi mohabbat ban jayegi "
            "dil mera tera saath chale raat "
            "subah nayi roshni laaye geet"
        )
        words = [{"word": token} for token in transcript.split()]
        with patch("song_vocal_quality._analyze_pitch", return_value=pitch), \
                patch("song_vocal_quality.subprocess.run",
                      return_value=MagicMock(
                          returncode=0, stdout=self._make_pcm())):
            result = validate_song_vocals(
                path, expected_lines=lines,
                transcriber=lambda _: {"words": words},
                audio_report=self._make_audio_report())

        self.assertAlmostEqual(result["lyric_match"]["score"], 28 / 32)
        self.assertEqual(result["lyric_match"]["missing_lines"], [lines[0]])
        self.assertEqual(
            result["lyric_match"]["line_matches"][0],
            {"line": lines[0], "matched_words": 2, "expected_words": 6})
        self.assertEqual(result["status"], "WAITING_FOR_VOCAL_REVIEW")
        self.assertTrue(any("line coverage kam" in reason
                            for reason in result["reasons"]))

    def test_waiting_song_summary_includes_vocal_qa(self):
        state = {
            "noveltyLedger": [], "noveltyEvents": [],
            "noveltyReservations": [],
            "posts": [{
                "id": "p1", "channel": "snap", "title": "T",
                "script": "Abhi shok ke liye likhta hu",
                "status": "MAKING", "generation_status": "queued",
            }],
            "generation_jobs": [{
                "id": "j1", "post_id": "p1", "channel": "snap",
                "title": "T", "script": "Abhi shok ke liye likhta hu",
                "lyrics": ["Abhi shok ke liye likhta hu"],
                "generation_kind": "song", "generation_status": "queued",
            }],
        }

        def waiting_runner(item, out_dir, env):
            return {
                "generation_status": "WAITING_FOR_VOCAL_REVIEW",
                "generation_error": "lyrics gate wait",
                "vocal_report": {
                    "status": "WAITING_FOR_VOCAL_REVIEW",
                    "singing_confidence": 0.91,
                    "lyric_match": {
                        "score": 0.42, "matched_words": 6,
                        "expected_words": 14, "missing_lines": ["line"],
                    },
                },
                "alignment": {"status": "NOT_ALIGNED"},
            }

        with tempfile.TemporaryDirectory() as out_dir:
            summary = generation_jobs.run_queued_jobs(
                state, out_dir, env={}, runners={"song": waiting_runner})

        qa = summary[0]["vocal_qa"]
        self.assertEqual(summary[0]["generation_status"],
                         "WAITING_FOR_VOCAL_REVIEW")
        self.assertEqual(qa["lyric_match"]["score"], 0.42)
        self.assertEqual(qa["lyric_match"]["matched_words"], 6)
        self.assertEqual(qa["alignment_status"], "NOT_ALIGNED")

    # --- Audio quality gate tests ---

    def test_silent_reject_qa_failed(self):
        """Silent audio with QA_FAILED status should be REJECTed."""
        path = self._make_file()
        report = self._make_audio_report(status="QA_FAILED", rms=-60.0, problems=["silent audio"])
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "REJECT")
        self.assertFalse(result["vocal_present"])
        self.assertEqual(result["singing_confidence"], 0.0)
        self.assertIn("silent or near-silent audio", result["reasons"][0])

    def test_silent_reject_blocked(self):
        """Silent audio with BLOCKED status should be REJECTed."""
        path = self._make_file()
        report = self._make_audio_report(status="BLOCKED", rms=-60.0, problems=["silent audio"])
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "REJECT")
        self.assertFalse(result["vocal_present"])

    def test_loudness_reject_qa_failed(self):
        """Loudness problem with QA_FAILED status should be REJECTed."""
        path = self._make_file()
        report = self._make_audio_report(status="QA_FAILED", rms=-5.0, problems=["loudness clipping"])
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "REJECT")

    def test_max_volume_reject_qa_failed(self):
        """max_volume problem with QA_FAILED status should be REJECTed."""
        path = self._make_file()
        report = self._make_audio_report(status="QA_FAILED", rms=-10.0, problems=["max_volume exceeded"])
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "REJECT")

    def test_qa_failed_other_problem_fails_closed(self):
        """QA_FAILED with non-silent problems should fail closed as BLOCKED."""
        path = self._make_file()
        report = self._make_audio_report(status="QA_FAILED", rms=-20.0, problems=["clipping detected"])
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("audio blocked by audio quality gate", result["reasons"])

    def test_blocked_other_problem_fails_closed(self):
        """BLOCKED with non-silent problems should fail closed as BLOCKED."""
        path = self._make_file()
        report = self._make_audio_report(status="BLOCKED", rms=-20.0, problems=["clipping detected"])
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("audio blocked by audio quality gate", result["reasons"])

    def test_blocked_no_problems_fails_closed(self):
        """BLOCKED with no problems should fail closed as BLOCKED."""
        path = self._make_file()
        report = self._make_audio_report(status="BLOCKED", rms=-20.0, problems=[])
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "BLOCKED")

    def test_unknown_status_fails_closed(self):
        """Unknown status should fail closed."""
        path = self._make_file()
        report = self._make_audio_report(status="UNKNOWN")
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("audio_report status", result["reasons"][0])

    def test_lowercase_status_fails_closed(self):
        """Lowercase status should fail closed."""
        path = self._make_file()
        report = self._make_audio_report(status="pass")
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "BLOCKED")

    def test_missing_status_fails_closed(self):
        """Missing status should fail closed."""
        path = self._make_file()
        report = {"rms_dbfs": -20.0}
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "BLOCKED")

    def test_rms_below_minus45_rejects(self):
        """RMS below -45 dBFS should reject even with PASS status."""
        path = self._make_file()
        report = self._make_audio_report(status="PASS", rms=-50.0)
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "REJECT")
        self.assertIn("near-silent audio", result["reasons"][0])

    def test_pass_status_proceeds_to_pitch_analysis(self):
        """PASS status should proceed to pitch analysis."""
        path = self._make_file()
        report = self._make_audio_report(status="PASS", rms=-20.0)
        pcm = self._make_pcm()

        with patch("song_vocal_quality.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout=pcm)
            result = validate_song_vocals(path, audio_report=report)

        self.assertNotEqual(result["status"], "BLOCKED")
        self.assertIn(result["status"], ("VOCAL_OK", "WAITING_FOR_VOCAL_REVIEW", "REJECT"))

    def test_inspect_song_audio_called_when_report_none(self):
        """inspect_song_audio should be called when audio_report is None."""
        path = self._make_file()
        report = self._make_audio_report(status="PASS", rms=-20.0)
        pcm = self._make_pcm()

        with patch("song_vocal_quality.inspect_song_audio", return_value=report) as mock_inspect, \
             patch("song_vocal_quality.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout=pcm)
            result = validate_song_vocals(path)

        mock_inspect.assert_called_once_with(path)

    def test_inspect_returns_qa_failed_silent_rejects(self):
        """When inspect_song_audio returns QA_FAILED silent, should REJECT."""
        path = self._make_file()
        report = self._make_audio_report(status="QA_FAILED", rms=-60.0, problems=["silent audio"])

        with patch("song_vocal_quality.inspect_song_audio", return_value=report):
            result = validate_song_vocals(path)

        self.assertEqual(result["status"], "REJECT")

    # --- Input validation tests ---

    def test_invalid_audio_report_type(self):
        """Non-dict audio_report should fail closed."""
        path = self._make_file()
        result = validate_song_vocals(path, audio_report="not a dict")
        self.assertEqual(result["status"], "BLOCKED")

    def test_invalid_problems_type(self):
        """Non-list problems should fail closed."""
        path = self._make_file()
        report = self._make_audio_report(status="PASS", problems="not a list")
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "BLOCKED")

    def test_invalid_problems_element_type(self):
        """Non-string problem elements should fail closed."""
        path = self._make_file()
        report = self._make_audio_report(status="PASS", problems=[123])
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "BLOCKED")

    def test_invalid_rms_type(self):
        """Non-numeric rms should fail closed."""
        path = self._make_file()
        report = self._make_audio_report(status="PASS", rms="not a number")
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "BLOCKED")

    def test_invalid_rms_nonfinite(self):
        """Non-finite rms should fail closed."""
        path = self._make_file()
        report = self._make_audio_report(status="PASS", rms=float("inf"))
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "BLOCKED")

    def test_path_not_exists(self):
        """Non-existent path should fail closed."""
        result = validate_song_vocals("/nonexistent/file.wav")
        self.assertEqual(result["status"], "BLOCKED")

    def test_invalid_expected_lines(self):
        """Invalid expected_lines should fail closed."""
        path = self._make_file()
        result = validate_song_vocals(path, expected_lines="not a list")
        self.assertEqual(result["status"], "BLOCKED")

    def test_invalid_transcriber(self):
        """Invalid transcriber should fail closed."""
        path = self._make_file()
        result = validate_song_vocals(path, transcriber="not callable")
        self.assertEqual(result["status"], "BLOCKED")


class TestLyricMatch(unittest.TestCase):
    """Tests for _lyric_match."""

    def test_exact_match_score_1(self):
        """Exact match should give score 1.0."""
        expected = ["hello world", "this is a test"]
        words = [{"word": "hello"}, {"word": "world"}, {"word": "this"},
                 {"word": "is"}, {"word": "a"}, {"word": "test"}]
        result = _lyric_match(expected, words)
        self.assertEqual(result["score"], 1.0)
        self.assertEqual(result["matched_words"], 6)
        self.assertEqual(result["expected_words"], 6)
        self.assertEqual(result["missing_lines"], [])

    def test_no_match_score_0(self):
        """No match should give score 0.0."""
        expected = ["hello world"]
        words = [{"word": "foo"}, {"word": "bar"}]
        result = _lyric_match(expected, words)
        self.assertEqual(result["score"], 0.0)

    def test_shuffled_5_word_lcs_3_score_06(self):
        """5-word shuffle with LCS=3 gives score 0.6 (correct sequence behaviour)."""
        expected = ["hello world this is test"]
        words = [{"word": "world"}, {"word": "hello"}, {"word": "is"},
                 {"word": "this"}, {"word": "test"}]
        result = _lyric_match(expected, words)
        self.assertIsNotNone(result["score"])
        # LCS of shuffled 5-word is 3, score = 3/5 = 0.6
        self.assertAlmostEqual(result["score"], 0.6, places=2)
        # Below 0.85 pass threshold
        self.assertLess(result["score"], 0.85)

    def test_reversed_8_word_score_below_05(self):
        """Reversed 8-word order should give score < 0.5."""
        expected = [" ".join(f"word{i}" for i in range(8))]
        words = [{"word": f"word{i}"} for i in reversed(range(8))]
        result = _lyric_match(expected, words)
        self.assertIsNotNone(result["score"])
        self.assertLess(result["score"], 0.5)

    def test_partial_match_between_thresholds(self):
        """Partial match should give score between 0.6 and 0.85."""
        expected = ["one two three four five six seven eight"]
        # Match 5 of 8 words in order
        words = [{"word": "one"}, {"word": "two"}, {"word": "three"},
                 {"word": "four"}, {"word": "five"}, {"word": "x"},
                 {"word": "y"}, {"word": "z"}]
        result = _lyric_match(expected, words)
        self.assertIsNotNone(result["score"])
        self.assertGreaterEqual(result["score"], 0.6)
        self.assertLess(result["score"], 0.85)

    def test_malformed_input_fails_closed(self):
        """Malformed input should return score None."""
        # expected_lines not a list
        result = _lyric_match("not a list", [])
        self.assertIsNone(result["score"])

        # words not a list
        result = _lyric_match(["hello"], "not a list")
        self.assertIsNone(result["score"])

        # expected_lines contains non-string
        result = _lyric_match([123], [])
        self.assertIsNone(result["score"])

        # words contains non-dict
        result = _lyric_match(["hello"], ["not a dict"])
        self.assertIsNone(result["score"])

        # words dict missing 'word' key
        result = _lyric_match(["hello"], [{"not_word": "x"}])
        self.assertIsNone(result["score"])

    def test_empty_expected_lines(self):
        """Empty expected_lines should give score 0.0."""
        result = _lyric_match([], [{"word": "hello"}])
        self.assertEqual(result["score"], 0.0)

    def test_normalization(self):
        """Words should be normalized before matching."""
        expected = ["Hello World"]
        words = [{"word": "hello"}, {"word": "world"}]
        result = _lyric_match(expected, words)
        self.assertEqual(result["score"], 1.0)


class TestNormalizeWord(unittest.TestCase):
    """Tests for _normalize_word."""

    def test_lowercase(self):
        self.assertEqual(_normalize_word("Hello"), "hello")

    def test_strip_punctuation(self):
        self.assertEqual(_normalize_word("hello!"), "hello")

    def test_unicode_normalization(self):
        self.assertEqual(_normalize_word("café"), "café")

    def test_numbers(self):
        self.assertEqual(_normalize_word("123"), "123")


if __name__ == "__main__":
    unittest.main()
