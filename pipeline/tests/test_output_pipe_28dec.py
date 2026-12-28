"""Output-pipe jaanch 28 Dec — ACE se Approval tak ke loophole.

Kasauti dheeli nahi: sahi gaana galat wajah se ruke ye band,
galat gaana pass nahi. Har fix ke saath ulta case.
"""
import json
import math
import os
import struct
import sys
import tempfile
import time
import unittest
import wave
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import generation_jobs as gj
import kaggle_api
import song_factory as sf
import song_vocal_quality as svq
import whisper_captions as wc

LINES = ["Abhi shok ke liye likhta hu",
         "Kabhi jarurat ban jayegi",
         "Aaj lafzon mein bayaan karta hoon",
         "Kal yehi mohabbat ban jayegi"]


def _wav(path, seconds=6, sr=44100):
    frames = []
    for i in range(int(sr * seconds)):
        t = i / sr
        v = int(12000 * math.sin(2 * math.pi * (220 + 30 * math.sin(t)) * t))
        r = int(6000 * math.sin(2 * math.pi * 110 * t))
        frames.append(struct.pack("<hh", v, r))
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(b"".join(frames))
    return path


def _run_song_seed(winner_sha):
    rec = sf.canonical_lyrics_record(LINES, "Gaana")
    item = {"id": "snap-song-op", "channel": "snap", "kind": "song",
            "lines": LINES, "title": "Gaana",
            "song_winner": {"seed": 123456789,
                            "lyrics_sha256": winner_sha(rec)}}
    with tempfile.TemporaryDirectory() as td:
        out = gj._run_song(item, td, {})
        with open(out["file"], encoding="utf-8") as fh:
            return json.load(fh)["jobs"][0]["seed"]


class WinnerSeedSha(unittest.TestCase):
    """Jeeta seed store display-sha, parkha singing-sha se jata
    tha — winner kabhi reuse hi nahi hota tha."""

    def test_singing_sha_winner_chuna_gaya(self):
        self.assertEqual(
            _run_song_seed(lambda r: r["singing_lyrics_sha256"]),
            123456789)

    def test_purana_display_sha_winner_bhi_chala(self):
        # Pehle se persisted winner display sha rakhta hai.
        self.assertEqual(
            _run_song_seed(lambda r: r["display_lyrics_sha256"]),
            123456789)

    def test_lyrics_badli_toh_purana_seed_nahi(self):
        self.assertNotEqual(_run_song_seed(lambda r: "0" * 64),
                            123456789)


class AsrBudget(unittest.TestCase):
    def test_budget_khatm_groq_call_nahi(self):
        with tempfile.TemporaryDirectory() as td:
            path = _wav(os.path.join(td, "a.wav"))
            calls = []
            env = {"GROQ_API_KEY": "test-key",
                   "_WHISPER_DEADLINE_MONO": repr(time.monotonic() - 1)}
            result, err = wc._groq_words(
                path, env, opener=lambda *a: calls.append(a))
            self.assertIsNone(result)
            self.assertIn("budget paar", err)
            self.assertEqual(calls, [])

    def test_halki_copy_budget_khatm(self):
        env = {"_WHISPER_DEADLINE_MONO": repr(time.monotonic() - 1)}
        self.assertEqual(wc._halki_copy("/nonexistent.wav", env),
                         (None, False))

    def test_verify_teen_request_ek_budget(self):
        # Pehli request 6s khaaye, budget 10s — retry ko bacha
        # samay hi milega, poora 10s dobara nahi; kul budget
        # paar par saaf infra wajah, attempt nahi jalta.
        budgets = []

        def fake_transcribe(path, env=None):
            budgets.append(float(env["WHISPER_TOTAL_BUDGET_S"]))
            time.sleep(8)
            return {"error": "HTTP 503 upstream"}

        with tempfile.TemporaryDirectory() as td:
            path = _wav(os.path.join(td, "a.wav"))
            legacy = {"voiced_ratio": 0.8,
                      "sustained_note_ratio": 0.6,
                      "avg_jitter_st": 0.5, "movement_ratio": 0.4,
                      "f0_std_semitones": 3.0}
            with mock.patch.object(wc, "transcribe_words",
                                   side_effect=fake_transcribe), \
                    mock.patch.object(svq, "_analyze_pitch",
                                      return_value=dict(legacy)):
                out = gj._verify_song_vocals(
                    path, LINES, {"WHISPER_TOTAL_BUDGET_S": "12"})
        self.assertEqual(len(budgets), 1)
        self.assertLessEqual(budgets[0], 12.0)
        self.assertFalse(out["vocal_verified"])
        self.assertIn("budget paar", str(out.get("wajah") or
                                         out.get("error") or out))


class DownloadCap(unittest.TestCase):
    def test_best_of_batch_64mb_se_bada_zip_chala(self):
        body = b"x" * (70 * 1024 * 1024)

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n=-1):
                return body[:n] if n and n > 0 else body

        got = kaggle_api._download_signed(
            "https://storage.googleapis.com/x/ace_out.zip",
            opener=lambda req, timeout=None: Resp())
        self.assertEqual(len(got), len(body))

    def test_cap_asal_batch_hisaab_se_upar(self):
        # 8 take x 76s s16 stereo 48kHz raw hisaab.
        self.assertGreater(kaggle_api.MAX_SIGNED_DOWNLOAD,
                           8 * 76 * 48000 * 2 * 2)


class RerenderDeadlinePlan(unittest.TestCase):
    def test_derivative_wajah_par_rerender_plan(self):
        plan = gj._song_package_rerender_plan(
            ["derivative verify: long duration mismatch"], 0)
        self.assertIsNotNone(plan)

    def test_vocal_wajah_par_rerender_nahi(self):
        # Ulta case: vocal wajah re-render se nahi sudhregi.
        self.assertIsNone(gj._song_package_rerender_plan(
            ["vocal report VOCAL_OK nahi"], 0))


class LegacyAnalyzerStamp(unittest.TestCase):
    def test_legacy_fallback_saboot_mein_dikha(self):
        legacy = {"voiced_ratio": 0.8, "sustained_note_ratio": 0.6,
                  "avg_jitter_st": 0.5, "movement_ratio": 0.4,
                  "f0_std_semitones": 3.0}
        words = []
        t = 0.5
        for line in LINES:
            for w in line.split():
                words.append({"word": w, "start": t, "end": t + 0.4})
                t += 0.5
        with tempfile.TemporaryDirectory() as td:
            path = _wav(os.path.join(td, "a.wav"), seconds=12)
            with mock.patch.object(svq, "_analyze_pitch",
                                   return_value=dict(legacy)):
                out = svq.validate_song_vocals(
                    path, expected_lines=LINES,
                    transcriber=lambda p: {"words": words})
        self.assertEqual(out["pitch"].get("analyzer"),
                         "legacy-fullmix")
        self.assertTrue(any("legacy pitch analyzer" in w
                            for w in out["warnings"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
