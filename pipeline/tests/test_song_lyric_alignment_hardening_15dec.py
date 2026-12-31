# pipeline/tests/test_song_lyric_alignment_hardening_15dec.py
import os
import sys
import unittest
import socket

# Prevent any network access during tests
def _block_network(*args, **kwargs):
    raise OSError("network access disabled in tests")

# Ensure we can import the module
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import song_lyric_alignment as align


class TestHardening(unittest.TestCase):

    def setUp(self):
        self._orig_socket = socket.socket
        socket.socket = _block_network
        self.addCleanup(setattr, socket, "socket", self._orig_socket)

    # ---------- Hole 1: empty lines ----------
    def test_empty_lines_returns_waiting(self):
        result = align.align_reference_lyrics([], [], 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("no lines", " ".join(result["problems"]))

    def test_all_blank_lines_waiting(self):
        result = align.align_reference_lyrics(["   ", "!!!"], [], 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertTrue(any("no alignable words" in p for p in result["problems"]))

    # ---------- Hole 2: non-finite timestamps/duration ----------
    def test_nan_word_start_problem(self):
        words = [{"word": "hello", "start": float("nan"), "end": 1.0}]
        result = align.align_reference_lyrics(["hello"], words, 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("unmatched", " ".join(result["problems"]))  # 17Dec: invalid shabd gira, line unmatched par ruki

    def test_inf_audio_duration_problem(self):
        result = align.align_reference_lyrics(["hello"], [], float("inf"))
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("audio_duration", " ".join(result["problems"]))

    def test_bool_audio_duration_problem(self):
        result = align.align_reference_lyrics(["hello"], [], True)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("audio_duration", " ".join(result["problems"]))

    def test_bool_word_timestamp_problem(self):
        words = [{"word": "hello", "start": True, "end": 1.0}]
        result = align.align_reference_lyrics(["hello"], words, 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("unmatched", " ".join(result["problems"]))  # 17Dec: invalid shabd gira, line unmatched par ruki

    # ---------- Hole 3: whitespace/punct-only observed words ----------
    def test_whitespace_only_observed_word_problem(self):
        words = [{"word": "   ", "start": 0, "end": 1}]
        result = align.align_reference_lyrics(["hello"], words, 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("unmatched", " ".join(result["problems"]))  # 17Dec: punct-only shabd gira, line unmatched par ruki

    def test_punct_only_observed_word_problem(self):
        words = [{"word": "!!!", "start": 0, "end": 1}]
        result = align.align_reference_lyrics(["hello"], words, 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("unmatched", " ".join(result["problems"]))  # 17Dec: punct-only shabd gira, line unmatched par ruki

    # ---------- Hole 4: extra words between matches ----------
    def test_extra_words_between_matches_problem(self):
        words = [{"word": "hello", "start": 0, "end": 1}]
        for i in range(50):
            words.append({"word": f"junk{i}", "start": 1+i*0.1, "end": 1.1+i*0.1})
        words.append({"word": "world", "start": 52, "end": 53})
        result = align.align_reference_lyrics(["hello world"], words, 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        # 17Dec: talaash seemit window mein hai — 50 junk ke baad
        # wala world line ka match nahi banta, line 2/3 se kam par
        # WAITING rehti hai (pehle skipped-words problem aata tha).
        self.assertTrue(any("mile shabd bahut kam" in p or
                            "too many skipped words" in p
                            for p in result["problems"]))

    def test_line_span_too_long_problem(self):
        words = [
            {"word": "hello", "start": 0, "end": 1},
            {"word": "world", "start": 50, "end": 51},
        ]
        result = align.align_reference_lyrics(["hello world"], words, 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertTrue(any("span exceeds" in p for p in result["problems"]))

    # ---------- Hole 5: validate_word_timestamps robustness ----------
    def test_validate_word_timestamps_non_dict(self):
        problems = align.validate_word_timestamps("x", 60)
        self.assertEqual(problems, ["alignment must be a dict"])

    def test_validate_word_timestamps_nan_timestamp(self):
        alignment = {"lines": [{"start": 0, "end": 1, "words": [
            {"start": float("nan"), "end": 1}
        ]}]}
        problems = align.validate_word_timestamps(alignment, 60)
        self.assertIn("word timestamp must be finite", problems)

    def test_validate_word_timestamps_line_start_end_mismatch(self):
        alignment = {"lines": [{"start": 0, "end": 50, "words": [
            {"start": 10, "end": 11}
        ]}]}
        problems = align.validate_word_timestamps(alignment, 60)
        self.assertTrue(any("line start" in p for p in problems))
        self.assertTrue(any("line end" in p for p in problems))

    def test_validate_word_timestamps_line_with_no_words(self):
        alignment = {"lines": [{"start": 0, "end": 10, "words": []}]}
        problems = align.validate_word_timestamps(alignment, 60)
        self.assertIn("line has timestamps but no words", problems)

    def test_validate_word_timestamps_words_out_of_order(self):
        alignment = {"lines": [{"start": 0, "end": 20, "words": [
            {"start": 5, "end": 6},
            {"start": 1, "end": 2},
        ]}]}
        problems = align.validate_word_timestamps(alignment, 60)
        self.assertIn("word overlap", problems)

    def test_validate_word_timestamps_empty_lines(self):
        alignment = {"lines": []}
        problems = align.validate_word_timestamps(alignment, 60)
        self.assertEqual(problems, ["no lines to validate"])

    # ---------- Hole 6: caption_segments fixes ----------
    def test_caption_segments_status_waiting_returns_empty(self):
        alignment = {"status": "WAITING_FOR_LYRIC_ALIGNMENT", "lines": [
            {"start": 0, "end": 1, "display_text": "hello"}
        ]}
        self.assertEqual(align.caption_segments(alignment), [])

    def test_caption_segments_nan_window_start_returns_empty(self):
        alignment = {"status": "ALIGNED", "lines": [
            {"start": 0, "end": 1, "display_text": "hello"}
        ]}
        self.assertEqual(align.caption_segments(alignment, window_start=float("nan")), [])

    def test_caption_segments_bool_line_start_skipped(self):
        alignment = {"status": "ALIGNED", "lines": [
            {"start": True, "end": 1, "display_text": "hello"}
        ]}
        self.assertEqual(align.caption_segments(alignment), [])

    def test_caption_segments_inf_line_end_skipped(self):
        alignment = {"status": "ALIGNED", "lines": [
            {"start": 0, "end": float("inf"), "display_text": "hello"}
        ]}
        self.assertEqual(align.caption_segments(alignment), [])

    def test_caption_segments_negative_start_skipped(self):
        alignment = {"status": "ALIGNED", "lines": [
            {"start": -1, "end": 1, "display_text": "hello"}
        ]}
        self.assertEqual(align.caption_segments(alignment), [])

    def test_caption_segments_blank_display_text_skipped(self):
        alignment = {"status": "ALIGNED", "lines": [
            {"start": 0, "end": 1, "display_text": "   "}
        ]}
        self.assertEqual(align.caption_segments(alignment), [])

    def test_caption_segments_end_le_start_skipped(self):
        alignment = {"status": "ALIGNED", "lines": [
            {"start": 1, "end": 1, "display_text": "hello"}
        ]}
        self.assertEqual(align.caption_segments(alignment), [])

    def test_caption_segments_sorted_by_start(self):
        alignment = {"status": "ALIGNED", "lines": [
            {"start": 2, "end": 3, "display_text": "second"},
            {"start": 0, "end": 1, "display_text": "first"},
        ]}
        segs = align.caption_segments(alignment)
        self.assertEqual([s["start"] for s in segs], [0.0, 2.0])

    # ---------- Hole 7: transcribe_sung_lyrics validation ----------
    def test_transcribe_env_non_dict_error(self):
        result = align.transcribe_sung_lyrics("audio.mp3", env="nope")
        self.assertIn("error", result)
        self.assertEqual(result["error"], "env must be a dict")

    def test_transcribe_env_key_non_str_error(self):
        result = align.transcribe_sung_lyrics("audio.mp3", env={1: "x"})
        self.assertIn("error", result)
        self.assertEqual(result["error"], "env keys and values must be strings")

    def test_transcribe_env_value_non_str_error(self):
        result = align.transcribe_sung_lyrics("audio.mp3", env={"A": 1})
        self.assertIn("error", result)
        self.assertEqual(result["error"], "env keys and values must be strings")

    def test_transcribe_audio_path_invalid_error(self):
        result = align.transcribe_sung_lyrics(123)
        self.assertIn("error", result)
        self.assertEqual(result["error"], "audio_path invalid")

    def test_transcribe_audio_path_int_with_transcriber_error(self):
        def fake_transcriber(path):
            self.fail("transcriber should not be called")
        result = align.transcribe_sung_lyrics(123, transcriber=fake_transcriber)
        self.assertEqual(result["error"], "audio_path invalid")

    def test_transcribe_transcriber_exception_error(self):
        def bad_transcriber(path):
            raise RuntimeError("boom")
        result = align.transcribe_sung_lyrics("audio.mp3", transcriber=bad_transcriber)
        self.assertEqual(result["error"], "transcriber raised")

    # ---------- Hole 8: DoS caps ----------
    def test_levenshtein_dos_cap_long_tokens_exact_match(self):
        # Two long tokens that differ by one char should NOT match via edit distance
        a = "x" * 100 + "a"
        b = "x" * 100 + "b"
        self.assertFalse(align._token_eq(a, b))
        # Exact match still works
        self.assertTrue(align._token_eq(a, a))

    def test_lines_count_cap(self):
        lines = ["line"] * 2001  # 1 Jan: cap 500 -> 2000
        result = align.align_reference_lyrics(lines, [], 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("too many lines", " ".join(result["problems"]))

    def test_words_count_cap(self):
        words = [{"word": "w", "start": i, "end": i+1} for i in range(20001)]
        result = align.align_reference_lyrics(["hello"], words, 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("too many words", " ".join(result["problems"]))

    def test_observed_word_normalized_length_cap(self):
        words = [{"word": "x" * 100, "start": 0, "end": 1}]
        result = align.align_reference_lyrics(["hello"], words, 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("unmatched", " ".join(result["problems"]))  # 17Dec: invalid shabd gira, line unmatched par ruki

    # ---------- Hole 9: confidence validation and carry ----------
    def test_confidence_invalid_problem(self):
        words = [{"word": "hello", "start": 0, "end": 1, "confidence": 1.5}]
        result = align.align_reference_lyrics(["hello"], words, 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("unmatched", " ".join(result["problems"]))  # 17Dec: invalid shabd gira, line unmatched par ruki

    def test_confidence_valid_carried(self):
        words = [{"word": "hello", "start": 0, "end": 1, "confidence": 0.9}]
        result = align.align_reference_lyrics(["hello"], words, 60)
        self.assertEqual(result["status"], "ALIGNED")
        self.assertEqual(result["lines"][0]["words"][0]["confidence"], 0.9)

    # ---------- Preserved good behavior ----------
    def test_preserved_exact_alignment(self):
        words = [
            {"word": "hello", "start": 0, "end": 1},
            {"word": "world", "start": 1, "end": 2},
        ]
        result = align.align_reference_lyrics(["hello world"], words, 60)
        self.assertEqual(result["status"], "ALIGNED")
        self.assertEqual(result["lines"][0]["start"], 0)
        self.assertEqual(result["lines"][0]["end"], 2)

    def test_preserved_repeated_chorus(self):
        words = [
            {"word": "la", "start": 0, "end": 1},
            {"word": "la", "start": 1, "end": 2},
            {"word": "la", "start": 2, "end": 3},
            {"word": "la", "start": 3, "end": 4},
        ]
        result = align.align_reference_lyrics(["la la", "la la"], words, 60)
        self.assertEqual(result["status"], "ALIGNED")
        self.assertEqual(len(result["lines"]), 2)
        self.assertEqual(result["lines"][1]["start"], 2)

    def test_preserved_missing_word(self):
        words = [{"word": "hello", "start": 0, "end": 1}]
        result = align.align_reference_lyrics(["hello world"], words, 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertTrue(any("unmatched" in p for p in result["problems"]))

    def test_preserved_caption_crop(self):
        alignment = {"status": "ALIGNED", "lines": [
            {"start": 0, "end": 3, "display_text": "hello"},
            {"start": 3, "end": 6, "display_text": "world"},
        ]}
        segs = align.caption_segments(alignment, window_start=1.5, window_end=4.5)
        self.assertEqual(len(segs), 2)
        self.assertGreaterEqual(segs[0]["start"], 0)
        self.assertLessEqual(segs[-1]["end"], 3)

    def test_preserved_validate_bad_word(self):
        alignment = {"lines": [{"start": 0, "end": 1, "words": [
            {"start": 1, "end": 0}
        ]}]}
        problems = align.validate_word_timestamps(alignment, 60)
        self.assertTrue(any("out of range" in p for p in problems))

    def test_preserved_edit_distance_1_match(self):
        words = [{"word": "helo", "start": 0, "end": 1}]
        result = align.align_reference_lyrics(["hello"], words, 60)
        self.assertEqual(result["status"], "ALIGNED")

    def test_preserved_overlapping_words(self):
        words = [
            {"word": "a", "start": 0, "end": 2},
            {"word": "b", "start": 1, "end": 3},
        ]
        result = align.align_reference_lyrics(["a b"], words, 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("overlapping word timestamps", " ".join(result["problems"]))

    def test_preserved_deterministic_sorted_problems(self):
        words = [
            {"word": "b", "start": 0, "end": 1},
            {"word": "a", "start": 1, "end": 2},
        ]
        result1 = align.align_reference_lyrics(["a b"], words, 60)
        result2 = align.align_reference_lyrics(["a b"], words, 60)
        self.assertEqual(result1["problems"], result2["problems"])
        self.assertEqual(result1["problems"], sorted(result1["problems"]))

    def test_preserved_no_mutation(self):
        lines = ["hello world"]
        words = [
            {"word": "hello", "start": 0, "end": 1},
            {"word": "world", "start": 1, "end": 2},
        ]
        lines_copy = lines.copy()
        words_copy = [w.copy() for w in words]
        align.align_reference_lyrics(lines, words, 60)
        self.assertEqual(lines, lines_copy)
        self.assertEqual(words, words_copy)


if __name__ == "__main__":
    unittest.main()
