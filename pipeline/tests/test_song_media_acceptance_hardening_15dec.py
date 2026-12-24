#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests for hardened pipeline/song_media_acceptance.py
Run as plain script: python test_song_media_acceptance_hardening_15dec.py
Uses stdlib unittest, no pytest.
"""

import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

# Insert pipeline dir into sys.path for import
PIPELINE_DIR = Path(__file__).resolve().parent.parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

import song_media_acceptance as sma


class BaseAcceptanceTest(unittest.TestCase):
    """Common helpers for all tests."""

    def setUp(self):
        # Create a temp file with some content
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmpdir.name)
        self.file_path = self.tmp_path / "test.mp4"
        self.file_path.write_bytes(b"x" * 2048)  # > MIN_FILE_BYTES

    def tearDown(self):
        self.tmpdir.cleanup()

    def _make_probe(self, **kwargs):
        """Return a valid probe dict with overrides."""
        probe = {
            "ok": True,
            "width": 1920,
            "height": 1080,
            "duration": 10.0,
            "video_streams": 1,
            "audio_streams": 1,
            "bytes": 2048,
            "max_volume_db": -20.0,
            "sample_rate": 44100,
            "audio_codec": "aac",
            "problems": [],
        }
        probe.update(kwargs)
        return probe

    def _patch_probe_media(self, fake_probe):
        """Monkeypatch probe_media in module namespace."""
        original = sma.probe_media
        sma.probe_media = lambda *args, **kwargs: fake_probe
        self.addCleanup(setattr, sma, "probe_media", original)

    def _patch_probe_audio(self, fake_probe):
        original = sma.probe_audio
        sma.probe_audio = lambda *args, **kwargs: fake_probe
        self.addCleanup(setattr, sma, "probe_audio", original)

    def _patch_average_luma(self, value):
        original = sma._average_luma
        sma._average_luma = lambda *args, **kwargs: value
        self.addCleanup(setattr, sma, "_average_luma", original)


# ----------------------------------------------------------------------------
# Happy path tests
# ----------------------------------------------------------------------------
class TestHappyPaths(BaseAcceptanceTest):
    def test_long_accepted(self):
        probe = self._make_probe()
        self._patch_probe_media(probe)
        self._patch_average_luma(50.0)
        result = sma.accept_song_long(str(self.file_path))
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "ACCEPTED")
        self.assertEqual(result["problems"], [])
        self.assertTrue(result["sha256"].startswith("sha256-"))

    def test_teaser_accepted(self):
        probe = self._make_probe(width=1080, height=1920, duration=15.0)
        self._patch_probe_media(probe)
        self._patch_average_luma(50.0)
        result = sma.accept_song_teaser(str(self.file_path))
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "ACCEPTED")
        self.assertEqual(result["problems"], [])

    def test_master_accepted(self):
        probe = self._make_probe(audio_codec="aac", sample_rate=44100, duration=100.0)
        self._patch_probe_audio(probe)
        result = sma.accept_song_master_audio(str(self.file_path))
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "ACCEPTED")
        self.assertEqual(result["problems"], [])


# ----------------------------------------------------------------------------
# max_volume_db fail-closed tests
# ----------------------------------------------------------------------------
class TestVolumeFailClosed(BaseAcceptanceTest):
    def test_volume_none_rejected(self):
        probe = self._make_probe(max_volume_db=None)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "QA_FAILED")
        self.assertTrue(any("max_volume_db" in p for p in result["problems"]))

    def test_volume_nan_rejected(self):
        probe = self._make_probe(max_volume_db=float("nan"))
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("max_volume_db" in p for p in result["problems"]))

    def test_volume_string_rejected(self):
        probe = self._make_probe(max_volume_db="loud")
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("max_volume_db" in p for p in result["problems"]))

    def test_volume_bool_rejected(self):
        probe = self._make_probe(max_volume_db=True)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("max_volume_db" in p for p in result["problems"]))

    def test_volume_silent_rejected(self):
        probe = self._make_probe(max_volume_db=-60.0)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("silent" in p for p in result["problems"]))

    def test_volume_valid_not_silent_accepted(self):
        probe = self._make_probe(max_volume_db=-20.0)
        self._patch_probe_media(probe)
        self._patch_average_luma(50.0)
        result = sma.accept_song_long(str(self.file_path))
        self.assertTrue(result["ok"])


# ----------------------------------------------------------------------------
# Luma fail-closed tests
# ----------------------------------------------------------------------------
class TestLumaFailClosed(BaseAcceptanceTest):
    def test_luma_nan_rejected(self):
        probe = self._make_probe()
        self._patch_probe_media(probe)
        self._patch_average_luma(float("nan"))
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("luma" in p.lower() for p in result["problems"]))

    def test_luma_inf_rejected(self):
        probe = self._make_probe()
        self._patch_probe_media(probe)
        self._patch_average_luma(float("inf"))
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("luma" in p.lower() for p in result["problems"]))

    def test_luma_none_rejected(self):
        probe = self._make_probe()
        self._patch_probe_media(probe)
        self._patch_average_luma(None)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("luma" in p.lower() for p in result["problems"]))

    def test_luma_black_rejected(self):
        probe = self._make_probe()
        self._patch_probe_media(probe)
        self._patch_average_luma(10.0)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("black" in p for p in result["problems"]))

    def test_luma_string_rejected(self):
        probe = self._make_probe()
        self._patch_probe_media(probe)
        self._patch_average_luma("bright")
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("luma" in p.lower() for p in result["problems"]))

    def test_luma_bool_rejected(self):
        probe = self._make_probe()
        self._patch_probe_media(probe)
        self._patch_average_luma(True)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("luma" in p.lower() for p in result["problems"]))


# ----------------------------------------------------------------------------
# max_duration validation tests
# ----------------------------------------------------------------------------
class TestMaxDurationValidation(BaseAcceptanceTest):
    def test_invalid_string_blocked(self):
        # Should not call probe_media
        def boom(*args, **kwargs):
            raise AssertionError("probe_media should not be called")
        original = sma.probe_media
        sma.probe_media = boom
        self.addCleanup(setattr, sma, "probe_media", original)
        result = sma.accept_song_long(str(self.file_path), max_duration="600")
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["ok"])
        self.assertTrue(any("max_duration" in p for p in result["problems"]))

    def test_none_blocked(self):
        result = sma.accept_song_long(str(self.file_path), max_duration=None)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("max_duration" in p for p in result["problems"]))

    def test_inf_blocked(self):
        result = sma.accept_song_long(str(self.file_path), max_duration=float("inf"))
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("max_duration" in p for p in result["problems"]))

    def test_bool_blocked(self):
        result = sma.accept_song_long(str(self.file_path), max_duration=True)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("max_duration" in p for p in result["problems"]))

    def test_zero_blocked(self):
        result = sma.accept_song_long(str(self.file_path), max_duration=0)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("max_duration" in p for p in result["problems"]))

    def test_above_600_blocked(self):
        result = sma.accept_song_long(str(self.file_path), max_duration=100000)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["ok"])
        self.assertTrue(any("max_duration" in p for p in result["problems"]))

    def test_valid_finite_accepted(self):
        probe = self._make_probe(duration=10.0)
        self._patch_probe_media(probe)
        self._patch_average_luma(50.0)
        # C26: ek seema 300s
        result = sma.accept_song_long(str(self.file_path), max_duration=300)
        self.assertTrue(result["ok"])

    def test_duration_inf_rejected(self):
        probe = self._make_probe(duration=float("inf"))
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("duration" in p for p in result["problems"]))


# ----------------------------------------------------------------------------
# Malformed probe fields tests
# ----------------------------------------------------------------------------
class TestMalformedProbeFields(BaseAcceptanceTest):
    def test_bytes_string_no_crash(self):
        probe = self._make_probe(bytes="99999")
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("bytes" in p for p in result["problems"]))

    def test_bytes_float_rejected(self):
        probe = self._make_probe(bytes=2048.0)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("bytes" in p for p in result["problems"]))

    def test_bytes_bool_rejected(self):
        probe = self._make_probe(bytes=True)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("bytes" in p for p in result["problems"]))

    def test_sample_rate_string_rejected_master(self):
        probe = self._make_probe(sample_rate="abc")
        self._patch_probe_audio(probe)
        result = sma.accept_song_master_audio(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("sample_rate" in p for p in result["problems"]))

    def test_sample_rate_nan_rejected_master(self):
        probe = self._make_probe(sample_rate=float("nan"))
        self._patch_probe_audio(probe)
        result = sma.accept_song_master_audio(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("sample_rate" in p for p in result["problems"]))

    def test_sample_rate_bool_rejected_master(self):
        probe = self._make_probe(sample_rate=True)
        self._patch_probe_audio(probe)
        result = sma.accept_song_master_audio(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("sample_rate" in p for p in result["problems"]))

    def test_width_float_rejected(self):
        probe = self._make_probe(width=1920.0)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("width" in p for p in result["problems"]))

    def test_height_float_rejected(self):
        probe = self._make_probe(height=1080.0)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("height" in p for p in result["problems"]))

    def test_duration_nan_rejected(self):
        probe = self._make_probe(duration=float("nan"))
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("duration" in p for p in result["problems"]))

    def test_video_streams_string_rejected(self):
        probe = self._make_probe(video_streams="1")
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("video_streams" in p for p in result["problems"]))

    def test_audio_streams_string_rejected(self):
        probe = self._make_probe(audio_streams="1")
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("audio_streams" in p for p in result["problems"]))

    def test_video_streams_bool_rejected(self):
        probe = self._make_probe(video_streams=True)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("video_streams" in p for p in result["problems"]))

    def test_audio_streams_bool_rejected(self):
        probe = self._make_probe(audio_streams=True)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("audio_streams" in p for p in result["problems"]))


# ----------------------------------------------------------------------------
# Probe non-dict tests
# ----------------------------------------------------------------------------
class TestProbeNonDict(BaseAcceptanceTest):
    def test_probe_none_no_crash(self):
        self._patch_probe_media(None)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "QA_FAILED")
        self.assertTrue(any("non-dict" in p for p in result["problems"]))

    def test_probe_list_no_crash(self):
        self._patch_probe_media([1, 2])
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("non-dict" in p for p in result["problems"]))

    def test_probe_string_no_crash(self):
        self._patch_probe_media("bad")
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("non-dict" in p for p in result["problems"]))


# ----------------------------------------------------------------------------
# Probe problems list handling
# ----------------------------------------------------------------------------
class TestProbeProblemsList(BaseAcceptanceTest):
    def test_problems_non_list(self):
        probe = self._make_probe(ok=False, problems="some error")
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        # Should have a string problem, not crash
        self.assertTrue(all(isinstance(p, str) for p in result["problems"]))

    def test_problems_none(self):
        probe = self._make_probe(ok=False, problems=None)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(all(isinstance(p, str) for p in result["problems"]))

    def test_problems_list_strings(self):
        probe = self._make_probe(ok=False, problems=["err1", "err2"])
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(all(isinstance(p, str) for p in result["problems"]))

    def test_ok_string_fails(self):
        probe = self._make_probe(ok="yes")
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("probe failed" in p for p in result["problems"]))


# ----------------------------------------------------------------------------
# _sha256_file tests
# ----------------------------------------------------------------------------
class TestSha256File(BaseAcceptanceTest):
    def test_invalid_chunk_zero(self):
        with self.assertRaises(ValueError):
            sma._sha256_file(str(self.file_path), chunk=0)

    def test_invalid_chunk_negative(self):
        with self.assertRaises(ValueError):
            sma._sha256_file(str(self.file_path), chunk=-1)

    def test_invalid_chunk_string(self):
        with self.assertRaises(ValueError):
            sma._sha256_file(str(self.file_path), chunk="abc")

    def test_invalid_chunk_bool(self):
        with self.assertRaises(ValueError):
            sma._sha256_file(str(self.file_path), chunk=True)

    def test_symlink_rejected(self):
        link_path = self.tmp_path / "link.mp4"
        os.symlink(self.file_path, link_path)
        with self.assertRaises(ValueError):
            sma._sha256_file(str(link_path))

    def test_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            sma._sha256_file(str(self.tmp_path / "nope.mp4"))

    def test_valid_chunk(self):
        result = sma._sha256_file(str(self.file_path), chunk=1024)
        self.assertTrue(result.startswith("sha256-"))


# ----------------------------------------------------------------------------
# Missing / symlink / wrong dimensions / black tests
# ----------------------------------------------------------------------------
class TestStructuralFailures(BaseAcceptanceTest):
    def test_missing_file_blocked(self):
        result = sma.accept_song_long(str(self.tmp_path / "missing.mp4"))
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["ok"])
        self.assertTrue(any("does not exist" in p for p in result["problems"]))

    def test_symlink_blocked(self):
        link_path = self.tmp_path / "link.mp4"
        os.symlink(self.file_path, link_path)
        result = sma.accept_song_long(str(link_path))
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["ok"])
        self.assertTrue(any("symlink" in p for p in result["problems"]))

    def test_wrong_dimensions_long(self):
        probe = self._make_probe(width=1280, height=720)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("expected 1920x1080" in p for p in result["problems"]))

    def test_wrong_dimensions_teaser(self):
        probe = self._make_probe(width=1920, height=1080)
        self._patch_probe_media(probe)
        result = sma.accept_song_teaser(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("expected 1080x1920" in p for p in result["problems"]))

    def test_black_video(self):
        probe = self._make_probe()
        self._patch_probe_media(probe)
        self._patch_average_luma(5.0)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("black" in p for p in result["problems"]))

    def test_silent_audio(self):
        probe = self._make_probe(max_volume_db=-80.0)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("silent" in p for p in result["problems"]))


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    if result.wasSuccessful():
        print(f"\nPASS count: {result.testsRun}")
        sys.exit(0)
    else:
        print(f"\nFAILURES: {len(result.failures)} ERRORS: {len(result.errors)}")
        sys.exit(1)
