"""Hardening tests for whisper_captions (15 Dec).
Network-zero: sab Groq calls opener stub se. Koi asal key nahi."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import whisper_captions as wc


class TestCleanWordsHardening(unittest.TestCase):
    def test_rejects_bool_times(self):
        raw = [{"word": "hi", "start": True, "end": 1.0}]
        self.assertEqual(wc._clean_words(raw), [])

    def test_rejects_string_times(self):
        raw = [{"word": "hi", "start": "1.5", "end": "2.0"}]
        self.assertEqual(wc._clean_words(raw), [])

    def test_rejects_zero_duration_after_rounding(self):
        raw = [{"word": "hi", "start": 0.0004, "end": 0.00049}]
        self.assertEqual(wc._clean_words(raw), [])

    def test_rejects_absurd_word_duration(self):
        raw = [{"word": "hi", "start": 0.0, "end": 14400.0}]
        self.assertEqual(wc._clean_words(raw), [])

    def test_strips_bidi_zero_width_ass(self):
        raw = [
            {"word": "he\u202Ello", "start": 0.0, "end": 0.5},
            {"word": "\u200b", "start": 0.0, "end": 0.5},
            {"word": "{\\an8}evil", "start": 0.0, "end": 0.5},
        ]
        words = wc._clean_words(raw)
        self.assertEqual([w["word"] for w in words], ["hello", "evil"])

    def test_dedup_identical_triples(self):
        raw = [
            {"word": "hello", "start": 0.0, "end": 0.5},
            {"word": "hello", "start": 0.0, "end": 0.5},
            {"word": "hello", "start": 0.0, "end": 0.5},
        ]
        words = wc._clean_words(raw)
        self.assertEqual(len(words), 1)

    def test_no_float_dust_in_overlap_chain(self):
        raw = [
            {"word": "a", "start": 0.0, "end": 1.16},
            {"word": "b", "start": 1.1599999, "end": 2.0},
            {"word": "c", "start": 2.0000001, "end": 3.0},
        ]
        words = wc._clean_words(raw)
        for w in words:
            self.assertEqual(round(w["start"], 3), w["start"])
            self.assertEqual(round(w["end"], 3), w["end"])
        for i in range(1, len(words)):
            self.assertGreaterEqual(words[i]["start"], words[i - 1]["end"])

    def test_overlap_cut_normal(self):
        raw = [
            {"word": "a", "start": 0.0, "end": 1.0},
            {"word": "b", "start": 0.5, "end": 1.5},
        ]
        words = wc._clean_words(raw)
        self.assertEqual(words[0], {"word": "a", "start": 0.0, "end": 1.0})
        self.assertEqual(words[1], {"word": "b", "start": 1.0, "end": 1.5})

    def test_overlap_push_end_extension(self):
        raw = [
            {"word": "a", "start": 0.0, "end": 1.0},
            {"word": "b", "start": 0.9, "end": 0.95},
        ]
        words = wc._clean_words(raw)
        self.assertEqual(words[1]["start"], 1.0)
        self.assertEqual(words[1]["end"], 1.08)

    def test_devanagari_preserved(self):
        raw = [{"word": "नमस्ते", "start": 0.0, "end": 0.5}]
        words = wc._clean_words(raw)
        self.assertEqual(words[0]["word"], "नमस्ते")

    def test_zwj_preserved_for_devanagari(self):
        raw = [{"word": "क्\u200dष", "start": 0.0, "end": 0.5}]
        words = wc._clean_words(raw)
        self.assertEqual(words[0]["word"], "क्\u200dष")

    def test_status_bad_env_no_crash(self):
        class Bad(dict):
            def get(self, key, default=None):
                raise RuntimeError("boom")
        st = wc.status(Bad())
        self.assertFalse(st["groq_key"])


class TestTranscribeSymlink(unittest.TestCase):
    def test_rejects_symlink_audio(self):
        with tempfile.TemporaryDirectory() as td:
            secret = os.path.join(td, "secret.txt")
            with open(secret, "w") as f:
                f.write("TOP SECRET")
            link = os.path.join(td, "audio.mp3")
            os.symlink(secret, link)

            def opener(*args):
                raise AssertionError("opener should not be called")

            result = wc.transcribe_words(
                link, env={"GROQ_API_KEY": "testkey123"}, opener=opener)
            self.assertIn("error", result)
            self.assertIn("symlink", result["error"])


class TestGroqWordsHardening(unittest.TestCase):
    @staticmethod
    def _make_audio(td):
        p = os.path.join(td, "audio.mp3")
        with open(p, "wb") as f:
            f.write(b"\x00" * 100)
        return p

    def test_bounds_huge_text(self):
        with tempfile.TemporaryDirectory() as td:
            p = self._make_audio(td)

            def opener(url, body, headers):
                return {"text": "hello " * 100000,
                        "words": [{"word": "hello", "start": 0.0,
                                   "end": 0.5}]}

            result, err = wc._groq_words(
                p, {"GROQ_API_KEY": "testkey123"}, opener=opener)
            self.assertIsNone(err)
            self.assertLessEqual(len(result["text"]), 1000)

    def test_rejects_text_words_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            p = self._make_audio(td)

            def opener(url, body, headers):
                return {"text": "A" * 1000,
                        "words": [{"word": "hello", "start": 0.0,
                                   "end": 0.5}]}

            result, err = wc._groq_words(
                p, {"GROQ_API_KEY": "testkey123"}, opener=opener)
            self.assertIsNone(result)
            self.assertIn("milan", err)

    def test_transcribe_words_groq_route_with_opener(self):
        with tempfile.TemporaryDirectory() as td:
            p = self._make_audio(td)

            def opener(url, body, headers):
                return {"text": "hello world",
                        "words": [{"word": "hello", "start": 0.0,
                                   "end": 0.5},
                                  {"word": "world", "start": 0.5,
                                   "end": 1.0}]}

            result = wc.transcribe_words(
                p, env={"GROQ_API_KEY": "testkey123"}, opener=opener)
            self.assertIn("words", result)
            self.assertEqual(result["route"], "groq-whisper")
            self.assertEqual(result["model"], wc.GROQ_MODEL)


class TestModelResolution(unittest.TestCase):
    def test_strips_whitespace_in_model(self):
        model, err = wc._resolve_groq_model(
            {"WHISPER_MODEL": " whisper-large "})
        self.assertIsNone(err)
        self.assertEqual(model, "whisper-large")

    def test_rejects_invalid_model(self):
        model, err = wc._resolve_groq_model(
            {"WHISPER_MODEL": " bad model!"})
        self.assertIsNone(model)
        self.assertIsNotNone(err)

    def test_status_consistent(self):
        env = {"GROQ_API_KEY": "testkey123",
               "WHISPER_MODEL": " whisper-large "}
        st = wc.status(env)
        self.assertEqual(st["groq_model"], "whisper-large")
        self.assertNotIn("groq_model_invalid", st)

        env2 = {"GROQ_API_KEY": "testkey123",
                "WHISPER_MODEL": " bad model!"}
        st2 = wc.status(env2)
        self.assertIsNone(st2["groq_model"])
        self.assertTrue(st2.get("groq_model_invalid"))

    def test_groq_words_rejects_invalid_model(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "audio.mp3")
            with open(p, "wb") as f:
                f.write(b"\x00" * 100)

            def opener(*args):
                raise AssertionError("opener should not be called")

            result, err = wc._groq_words(
                p,
                {"GROQ_API_KEY": "testkey123",
                 "WHISPER_MODEL": " bad model!"},
                opener=opener)
            self.assertIsNone(result)
            self.assertIn("WHISPER_MODEL", err)

    def test_groq_words_uses_stripped_model(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "audio.mp3")
            with open(p, "wb") as f:
                f.write(b"\x00" * 100)
            captured = {}

            def opener(url, body, headers):
                captured["body"] = body
                return {"text": "hello",
                        "words": [{"word": "hello", "start": 0.0,
                                   "end": 0.5}]}

            result, err = wc._groq_words(
                p,
                {"GROQ_API_KEY": "testkey123",
                 "WHISPER_MODEL": " whisper-large "},
                opener=opener)
            self.assertIsNone(err)
            self.assertEqual(result["model"], "whisper-large")
            body_str = captured["body"].decode("utf-8", "ignore")
            self.assertIn('name="model"\r\n\r\nwhisper-large', body_str)
            self.assertNotIn('name="model"\r\n\r\n whisper-large', body_str)


if __name__ == "__main__":
    unittest.main()
