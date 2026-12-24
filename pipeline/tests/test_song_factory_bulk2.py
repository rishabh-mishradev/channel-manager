# pipeline/tests/test_song_factory_bulk2.py
"""Offline tests for package 7-11 bulk draft.

No network.  ffmpeg/ffprobe required for some fixtures; if missing, tests are
skipped.
"""
from __future__ import annotations

import array
import math
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import song_audio_quality as audio_q
import song_vocal_quality as vocal_q
import song_lyric_alignment as align
import song_photo_gate as photo_gate
import song_derivative_verify as derivative_verify


def _has_ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None


class _NoNetworkMixin:
    def setUp(self):
        self._socket_patch = patch("socket.socket", side_effect=RuntimeError("network disabled"))
        self._socket_patch.start()
        self.addCleanup(self._socket_patch.stop)


class TestAudioQuality(_NoNetworkMixin, unittest.TestCase):
    def test_silent_reject(self):
        if not _has_ffmpeg():
            self.skipTest("ffmpeg not available")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "silence.wav")
            subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-f", "lavfi",
                    "-i", "anullsrc=r=16000:cl=mono:d=3",
                    "-y", p,
                ],
                check=True,
            )
            r = audio_q.inspect_song_audio(p, min_duration=1)
            self.assertIn(r["status"], ("QA_FAILED", "BLOCKED"))
            self.assertFalse(r["ok"])
            self.assertIsInstance(r["rms_dbfs"], float)
            self.assertIsInstance(r["peak_dbfs"], float)
            self.assertTrue(r["silence_ratio"] > 0.9)

    def test_clipped_fail(self):
        if not _has_ffmpeg():
            self.skipTest("ffmpeg not available")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "clip.wav")
            subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-f", "lavfi",
                    "-i", "sine=frequency=1000:duration=2",
                    "-af", "volume=200dB", "-ar", "16000", "-ac", "1",
                    "-y", p,
                ],
                check=True,
            )
            r = audio_q.inspect_song_audio(p, min_duration=1)
            self.assertIsInstance(r["clipping_ratio"], float)
            self.assertTrue(r["clipping_ratio"] > 0)

    def test_lufs_fields_honest(self):
        if not _has_ffmpeg():
            self.skipTest("ffmpeg not available")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "noise.wav")
            subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-f", "lavfi",
                    "-i", "anoisesrc=d=2:c=pink:a=0.3",
                    "-ar", "16000", "-ac", "1", "-y", p,
                ],
                check=True,
            )
            r = audio_q.inspect_song_audio(p, min_duration=1)
            if r["integrated_lufs"] is not None:
                self.assertIsInstance(r["integrated_lufs"], float)
            if r["true_peak_dbfs"] is not None:
                self.assertIsInstance(r["true_peak_dbfs"], float)


class TestVocalQuality(_NoNetworkMixin, unittest.TestCase):
    def test_pure_sine_reject(self):
        if not _has_ffmpeg():
            self.skipTest("ffmpeg not available")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "tone.wav")
            subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-f", "lavfi",
                    "-i", "sine=frequency=440:duration=6",
                    "-ar", "16000", "-ac", "1", "-y", p,
                ],
                check=True,
            )
            r = vocal_q.validate_song_vocals(p, expected_lines=["hello"], transcriber=lambda p: {"words": []})
            self.assertEqual(r["status"], "REJECT")

    def test_silent_reject(self):
        if not _has_ffmpeg():
            self.skipTest("ffmpeg not available")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "silent.wav")
            subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-f", "lavfi",
                    "-i", "anullsrc=r=16000:cl=mono:d=6", "-y", p,
                ],
                check=True,
            )
            r = vocal_q.validate_song_vocals(p)
            self.assertEqual(r["status"], "REJECT")

    def test_missing_transcriber_waiting(self):
        if not _has_ffmpeg():
            self.skipTest("ffmpeg not available")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "noise.wav")
            subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-f", "lavfi",
                    "-i", "aevalsrc=0.4*sin(2*PI*(220+110*sin(2*PI*0.5*t))*t):s=16000:d=6",
                    "-ar", "16000", "-ac", "1", "-y", p,
                ],
                check=True,
            )
            r = vocal_q.validate_song_vocals(p, expected_lines=["x"])
            self.assertTrue(r["status"].startswith("WAITING"))


class TestLyricAlignment(_NoNetworkMixin, unittest.TestCase):
    def test_exact_alignment(self):
        lines = ["hello world", "foo bar"]
        words = [
            {"word": "Hello", "start": 0.0, "end": 0.5},
            {"word": "world", "start": 0.6, "end": 1.0},
            {"word": "foo", "start": 2.0, "end": 2.5},
            {"word": "bar", "start": 2.6, "end": 3.0},
        ]
        r = align.align_reference_lyrics(lines, words, 10.0)
        self.assertEqual(r["status"], "ALIGNED")
        self.assertEqual(r["lines"][0]["start"], 0.0)
        self.assertEqual(r["lines"][1]["start"], 2.0)

    def test_repeated_chorus(self):
        lines = ["la la", "la la"]
        words = [
            {"word": "la", "start": 0.0, "end": 0.2},
            {"word": "la", "start": 0.3, "end": 0.5},
            {"word": "la", "start": 2.0, "end": 2.2},
            {"word": "la", "start": 2.3, "end": 2.5},
        ]
        r = align.align_reference_lyrics(lines, words, 10.0)
        self.assertEqual(r["status"], "ALIGNED")
        self.assertAlmostEqual(r["lines"][1]["start"], 2.0)

    def test_missing_word_fail_closed(self):
        # 17 Dec 2/3 niyam (b559fdc): line ke kam se kam 2/3 shabd
        # milein toh pass — gaane ki shuruaat ke dabey shabd par poori
        # jaanch nahi rukegi. 3 mein 1 missing = 2/3 mile, ALIGNED.
        lines = ["hello brave world"]
        words = [
            {"word": "hello", "start": 0.0, "end": 0.5},
            {"word": "world", "start": 1.0, "end": 1.5},
        ]
        r = align.align_reference_lyrics(lines, words, 10.0)
        self.assertEqual(r["status"], "ALIGNED")
        # 2/3 se kam milein toh ab bhi fail-closed, wajah ke saath
        r2 = align.align_reference_lyrics(
            lines, [{"word": "hello", "start": 0.0, "end": 0.5}], 10.0)
        self.assertEqual(r2["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertTrue(any("unmatched" in p for p in r2["problems"]))

    def test_caption_crop(self):
        lines = ["one", "two", "three"]
        words = [
            {"word": "one", "start": 0.0, "end": 1.0},
            {"word": "two", "start": 2.0, "end": 3.0},
            {"word": "three", "start": 4.0, "end": 5.0},
        ]
        r = align.align_reference_lyrics(lines, words, 10.0)
        segs = align.caption_segments(r, window_start=1.5, window_end=4.5)
        self.assertTrue(segs)
        for s in segs:
            self.assertGreaterEqual(s["start"], 0.0)
            self.assertLessEqual(s["end"], 3.0)

    def test_validate_word_timestamps(self):
        alignment = {
            "lines": [
                {"words": [{"word": "a", "start": 2.0, "end": 0.5}]},
            ]
        }
        problems = align.validate_word_timestamps(alignment, 10.0)
        self.assertTrue(problems)


class TestPhotoGate(_NoNetworkMixin, unittest.TestCase):
    def _make_img(self, path, color):
        from PIL import Image
        im = Image.new("RGB", (600, 800), color)
        im.save(path, "PNG")

    def setUp(self):
        super().setUp()
        photo_gate.PHOTO_QUALITY_ROUTES = frozenset({"cloudflare"})
        photo_gate._REAL_PHOTO_CHECK = (
            lambda text: False,
            lambda text: True,
        )

    def test_route_rejection(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.png")
            self._make_img(p, "red")
            manifest = [
                {
                    "line_id": 0,
                    "prompt": "photo",
                    "route": "pollinations",
                    "path": p,
                }
            ]
            r = photo_gate.validate_song_photos(manifest, ["line"])
            self.assertEqual(r["status"], "HOLD")
            self.assertTrue(any("route" in x for x in r["problems"]))

    def test_duplicate_sha(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "same.png")
            self._make_img(p, "blue")
            manifest = [
                {"line_id": 0, "prompt": "p", "route": "cloudflare", "path": p},
                {"line_id": 1, "prompt": "p", "route": "cloudflare", "path": p},
            ]
            r = photo_gate.validate_song_photos(manifest, ["a", "b"])
            self.assertEqual(r["status"], "HOLD")
            self.assertTrue(any("duplicate" in x for x in r["problems"]))

    def test_missing_occurrence(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "ok.png")
            self._make_img(p, "green")
            manifest = [{"line_id": 0, "prompt": "p", "route": "cloudflare", "path": p}]
            r = photo_gate.validate_song_photos(manifest, ["a", "b"])
            self.assertEqual(r["status"], "HOLD")

    def test_prompt_rejection(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "p.png")
            self._make_img(p, "black")
            photo_gate._REAL_PHOTO_CHECK = (
                lambda text: True,  # banned style
                lambda text: False,
            )
            manifest = [{"line_id": 0, "prompt": "p", "route": "cloudflare", "path": p}]
            r = photo_gate.validate_song_photos(manifest, ["a"])
            self.assertEqual(r["status"], "HOLD")


class TestDerivativeVerify(_NoNetworkMixin, unittest.TestCase):
    def _make_mp4(self, path, w, h):
        subprocess.run(
            [
                "ffmpeg", "-v", "error", "-f", "lavfi",
                "-i", f"testsrc=size={w}x{h}:rate=24:duration=4",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
                "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-shortest", "-y", path,
            ],
            check=True,
        )

    def test_ready_with_reports(self):
        if not _has_ffmpeg():
            self.skipTest("ffmpeg not available")
        with tempfile.TemporaryDirectory() as d:
            long_p = os.path.join(d, "long.mp4")
            teaser_p = os.path.join(d, "teaser.mp4")
            self._make_mp4(long_p, 1920, 1080)
            self._make_mp4(teaser_p, 1080, 1920)
            audio_p = os.path.join(d, "audio.wav")
            subprocess.run(
                ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=220:duration=3", "-y", audio_p],
                check=True,
            )
            import hashlib
            audio_sha = hashlib.sha256(open(audio_p, "rb").read()).hexdigest()
            render = {
                "status": "preview-ready",
                "audio_sha256": audio_sha,
                "audio_duration_sec": 4.0,
                "duration_sec": 4.0,
                "outputs": {
                    "long": {"file": long_p, "sha256": hashlib.sha256(open(long_p, "rb").read()).hexdigest()},
                    "teaser": {"file": teaser_p, "sha256": hashlib.sha256(open(teaser_p, "rb").read()).hexdigest()},
                },
            }
            # C13: report isi audio ke sha se bandha ho — bina
            # bandhan doosre gaane ki report pass ho jati thi.
            r = derivative_verify.verify_song_derivatives(
                render,
                audio_path=audio_p,
                song_master_id="m1",
                alignment={"status": "ALIGNED",
                           "audio_sha256": audio_sha},
                photo_report={"status": "PASS"},
                vocal_report={"status": "VOCAL_OK",
                              "audio_sha256": audio_sha},
            )
            self.assertEqual(r["status"], "READY_FOR_OWNER_REVIEW")
            self.assertFalse(r["publishing_permission"])

    def test_missing_vocal__old(self):
        if not _has_ffmpeg():
            self.skipTest("ffmpeg not available")
        with tempfile.TemporaryDirectory() as d:
            long_p = os.path.join(d, "long.mp4")
            teaser_p = os.path.join(d, "teaser.mp4")
            self._make_mp4(long_p, 1920, 1080)
            self._make_mp4(teaser_p, 1080, 1920)
            audio_p = os.path.join(d, "audio.wav")
            subprocess.run(
                ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=220:duration=3", "-y", audio_p],
                check=True,
            )
            import hashlib
            audio_sha = hashlib.sha256(open(audio_p, "rb").read()).hexdigest()
            render = {
                "status": "preview-ready",
                "audio_sha256": audio_sha,
                "audio_duration_sec": 4.0,
                "outputs": {
                    "long": {"file": long_p, "sha256": hashlib.sha256(open(long_p, "rb").read()).hexdigest()},
                    "teaser": {"file": teaser_p, "sha256": hashlib.sha256(open(teaser_p, "rb").read()).hexdigest()},
                },
            }
            r = derivative_verify.verify_song_derivatives(
                render,
                audio_path=audio_p,
                song_master_id="m1",
                alignment={"status": "ALIGNED",
                           "audio_sha256": audio_sha},
                photo_report={"status": "PASS"},
            )
            self.assertEqual(r["status"], "HOLD")

    def test_same_sha_rejected(self):
        if not _has_ffmpeg():
            self.skipTest("ffmpeg not available")
        with tempfile.TemporaryDirectory() as d:
            long_p = os.path.join(d, "same.mp4")
            self._make_mp4(long_p, 1920, 1080)
            audio_p = os.path.join(d, "audio.wav")
            subprocess.run(
                ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=220:duration=3", "-y", audio_p],
                check=True,
            )
            import hashlib
            audio_sha = hashlib.sha256(open(audio_p, "rb").read()).hexdigest()
            sha = hashlib.sha256(open(long_p, "rb").read()).hexdigest()
            render = {
                "status": "preview-ready",
                "audio_sha256": audio_sha,
                "audio_duration_sec": 4.0,
                "outputs": {
                    "long": {"file": long_p, "sha256": sha},
                    "teaser": {"file": long_p, "sha256": sha},
                },
            }
            r = derivative_verify.verify_song_derivatives(
                render,
                audio_path=audio_p,
                song_master_id="m1",
                alignment={"status": "ALIGNED",
                           "audio_sha256": audio_sha},
                photo_report={"status": "PASS"},
                vocal_report={"status": "VOCAL_OK",
                              "audio_sha256": audio_sha},
            )
            self.assertEqual(r["status"], "HOLD")
            self.assertTrue(any("sha256" in p for p in r["problems"]))


if __name__ == "__main__":
    unittest.main()

