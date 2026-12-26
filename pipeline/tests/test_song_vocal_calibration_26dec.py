"""26 Dec 2026 vocal-naap calibration saboot + regression.

Asal saboot (workspace cm-song-calib-26dec, 26 Dec ko naapa gaya):
- Purana full-mix tarazu: asal Bollywood gaane (9 clip) 0.31-0.49,
  ACE gaane 0.43-0.48 — 0.75 threshold kabhi asal gaano par
  calibrate hi nahi hua tha. Run #85 gaana lyric 0.85 pass hokar
  bhi confidence 0.43 (purana floor 0.45) par ruk gaya.
- Naya center-vocal naap: asal gaane 0.385-0.586, ACE 0.572-0.624,
  speech 0.35-0.51, noise 0.00.
Isi saboot par HIGH=0.55, lyric-mazboot floor=0.35. Ye test woh
saboot bandh kar rakhta hai taaki threshold dobara andaze se na bane,
aur run #85 wala case (lyric pass + confidence 0.43) ab pass ho —
par lyric kamzor ho toh wahi confidence ab bhi ruke (kasauti
dheeli nahi hui).
"""
import math
import os
import random
import sys
import tempfile
import unittest
import wave
from unittest.mock import MagicMock, patch
import array

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import song_vocal_quality as svq
from song_vocal_quality import validate_song_vocals

LINES = ["Abhi shok ke liye likhta hu",
         "Kabhi jarurat ban jayegi",
         "Aaj lafzon mein bayaan karta hoon",
         "Kal yehi mohabbat ban jayegi"]
GOOD = ("abhi shok ke liye likhta hu kabhi jarurat ban jayegi "
        "aaj lafzon mein bayaan karta hoon kal yehi mohabbat "
        "ban jayegi").split()
REPORT = {"status": "PASS", "rms_dbfs": -18.0, "problems": []}


def _write_wav(path, stereo_frames, rate=16000):
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(array.array("h", stereo_frames).tobytes())


def _synth_song(path, seconds=8):
    """Center vocal (badalti dhun + vibrato) + side saaz."""
    frames = []
    notes = [220.0, 261.6, 293.7, 329.6, 293.7, 261.6, 246.9, 220.0]
    for i in range(seconds * 16000):
        t = i / 16000.0
        f0 = notes[int(t // 1.0) % len(notes)]
        vib = 1.0 + 0.01 * math.sin(2 * math.pi * 5 * t)
        vocal = 0.45 * math.sin(2 * math.pi * f0 * vib * t)
        vocal += 0.15 * math.sin(2 * math.pi * 2 * f0 * vib * t)
        side = 0.25 * math.sin(2 * math.pi * 110.0 * t)
        left = max(-1.0, min(1.0, vocal + side))
        right = max(-1.0, min(1.0, vocal - side))
        frames.append(int(left * 30000))
        frames.append(int(right * 30000))
    _write_wav(path, frames)


def _noise(path, seconds=4):
    rng = random.Random(42)
    frames = [rng.randint(-12000, 12000)
              for _ in range(seconds * 16000 * 2)]
    _write_wav(path, frames)


class TestCalibrationSaboot(unittest.TestCase):
    def test_thresholds_asal_gaano_se_mile_hain(self):
        cal = svq._CALIBRATION_26DEC
        # Lyric-mazboot floor sabse kam asal gaane se neeche,
        # noise se upar.
        self.assertLessEqual(svq._LYRIC_EVIDENCE_CONF_FLOOR,
                             cal["naya_naap_asal_gaane"][0])
        self.assertGreater(svq._LYRIC_EVIDENCE_CONF_FLOOR,
                           cal["naya_naap_noise"])
        # HIGH seema ACE gaano ke neeche wale sire se neeche,
        # speech ke upar wale sire se upar.
        self.assertLessEqual(svq._MEDIAN_CONFIDENCE_HIGH,
                             cal["naya_naap_ace_gaane"][0])
        self.assertGreater(svq._MEDIAN_CONFIDENCE_HIGH,
                           cal["naya_naap_speech"][1])
        # Purani 0.75 seema asal gaano ki poori range se upar thi —
        # yahi jad thi.
        self.assertGreater(0.75, cal["purana_tarazu_asal_gaane"][1])

    def test_run85_case_lyric_pass_conf043_ab_pass(self):
        # Run #85: lyric 0.85, confidence 0.43. Purana floor 0.45
        # rokta tha; calibrated floor 0.35 par ab VOCAL_OK.
        pitch = {"voiced_ratio": 0.5, "median_f0_hz": 220.0,
                 "f0_std_semitones": 2.5, "sustained_note_ratio": 0.5,
                 "frame_count": 1500, "avg_jitter_st": 0.8,
                 "movement_ratio": 0.3, "confidence": 0.43,
                 "analyzer": "v2-center"}
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            f.write(b"fake")
            path = f.name
        self.addCleanup(os.unlink, path)
        words = [{"word": w} for w in GOOD]
        with patch("song_vocal_quality._analyze_pitch", return_value=pitch), \
                patch("song_vocal_quality.subprocess.run",
                      return_value=MagicMock(
                          returncode=0, stdout=b"\x00\x00" * 32000)):
            r = validate_song_vocals(
                path, expected_lines=LINES, audio_report=dict(REPORT),
                transcriber=lambda _: {"words": words})
        self.assertGreaterEqual(r["lyric_match"]["score"], 0.85, r)
        self.assertEqual(r["status"], "VOCAL_OK", r)

    def test_lyric_kamzor_conf043_ab_bhi_ruke(self):
        # Kasauti dheeli nahi: lyric kamzor ho toh 0.43 confidence
        # akela pass nahi karayega.
        pitch = {"voiced_ratio": 0.5, "median_f0_hz": 220.0,
                 "f0_std_semitones": 2.5, "sustained_note_ratio": 0.5,
                 "frame_count": 1500, "avg_jitter_st": 0.8,
                 "movement_ratio": 0.3, "confidence": 0.43,
                 "analyzer": "v2-center"}
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            f.write(b"fake")
            path = f.name
        self.addCleanup(os.unlink, path)
        words = [{"word": w} for w in
                 "yeh bilkul alag gaana hai kuch aur bola".split()]
        with patch("song_vocal_quality._analyze_pitch", return_value=pitch), \
                patch("song_vocal_quality.subprocess.run",
                      return_value=MagicMock(
                          returncode=0, stdout=b"\x00\x00" * 32000)):
            r = validate_song_vocals(
                path, expected_lines=LINES, audio_report=dict(REPORT),
                transcriber=lambda _: {"words": words})
        self.assertNotEqual(r["status"], "VOCAL_OK", r)


class TestNayaNaapAsalAudio(unittest.TestCase):
    def test_synth_gaana_confidence_floor_se_upar(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "gaana.wav")
            _synth_song(path)
            words = [{"word": w} for w in GOOD]
            r = validate_song_vocals(
                path, expected_lines=LINES, audio_report=dict(REPORT),
                transcriber=lambda _: {"words": words})
        self.assertEqual(r["pitch"].get("analyzer"), "v2-center", r)
        self.assertGreaterEqual(
            r["singing_confidence"], svq._LYRIC_EVIDENCE_CONF_FLOOR, r)
        self.assertEqual(r["status"], "VOCAL_OK", r)

    def test_noise_confidence_floor_se_neeche(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "noise.wav")
            _noise(path)
            words = [{"word": w} for w in GOOD]
            r = validate_song_vocals(
                path, expected_lines=LINES, audio_report=dict(REPORT),
                transcriber=lambda _: {"words": words})
        self.assertLess(r["singing_confidence"],
                        svq._LYRIC_EVIDENCE_CONF_FLOOR, r)
        self.assertNotEqual(r["status"], "VOCAL_OK", r)


if __name__ == "__main__":
    unittest.main()
