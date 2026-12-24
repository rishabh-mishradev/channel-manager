# pipeline/tests/test_song_audio_quality_hardening_15dec.py
"""Offline hardening tests for song_audio_quality (15 Dec draft).

No network. Internal probe/decode/loudnorm/channels are monkeypatched;
_run_capped is exercised with sys.executable only.
"""
from __future__ import annotations

import array
import os
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import song_audio_quality as q

KEYS = {
    "ok", "status", "problems", "audio_sha256", "bytes", "codec",
    "sample_rate", "channels", "duration_seconds", "integrated_lufs",
    "true_peak_dbfs", "rms_dbfs", "peak_dbfs", "silence_ratio",
    "longest_silence_seconds", "clipping_samples", "clipping_ratio",
    "dc_offset", "warnings",
}


def _alt(seconds, value=10000):
    n = int(16000 * seconds)
    return array.array("h", [value, -value] * (n // 2))


class TestSongAudioQualityHardening(unittest.TestCase):
    def setUp(self):
        self._sock = patch("socket.socket",
                           side_effect=RuntimeError("network disabled"))
        self._sock.start()
        self.addCleanup(self._sock.stop)
        fd, self.path = tempfile.mkstemp(suffix=".wav")
        os.write(fd, b"x" * 100)
        os.close(fd)
        self.addCleanup(os.unlink, self.path)
        self.probed = {
            "ok": True, "duration": 6, "bytes": 100,
            "audio_codec": "pcm_s16le", "sample_rate": 44100,
            "problems": [], "warnings": [],
        }
        self.raw = _alt(6).tobytes()
        self.loud = (-14.0, -1.0)
        self.channels = 2
        for name, fn in [
            ("_load_probe", lambda: (lambda p, min_duration, max_duration:
                                     self.probed)),
            ("_decode_pcm", lambda p, ffmpeg, cap: (self.raw, None)),
            ("_parse_loudnorm", lambda p, ffmpeg: self.loud),
            ("_ffprobe_channels", lambda p, ff: self.channels),
        ]:
            p = patch.object(q, name, fn)
            p.start()
            self.addCleanup(p.stop)

    def run_qa(self, **kw):
        return q.inspect_song_audio(self.path, **kw)

    def test_normal_pass_keys_exact(self):
        r = self.run_qa()
        self.assertEqual(set(r), KEYS)
        self.assertEqual(r["status"], "PASS")
        self.assertIs(r["ok"], True)
        self.assertEqual(r["duration_seconds"], 6.0)

    def test_nan_inf_bool_duration_blocked(self):
        for kw in ({"min_duration": float("nan")},
                   {"max_duration": float("inf")},
                   {"min_duration": True},
                   {"min_duration": "5"},
                   {"max_duration": 99999}):
            r = self.run_qa(**kw)
            self.assertEqual(r["status"], "BLOCKED", kw)
            self.assertFalse(r["ok"])

    def test_warnings_problems_malformed_no_crash(self):
        self.probed = dict(self.probed, warnings=123)
        r = self.run_qa()
        self.assertEqual(r["status"], "QA_FAILED")
        self.assertIsInstance(r["warnings"], list)
        self.probed = dict(self.probed, warnings=[], problems="bad")
        r = self.run_qa()
        self.assertEqual(r["status"], "QA_FAILED")
        self.assertNotIn("b", r["problems"])

    def test_probe_without_warnings_key_passes(self):
        # Asal media_probe.probe_audio "warnings" key nahi deta; absent
        # key malformed nahi hai (bulk2 vocal tests isi par atke the).
        self.probed = {k: v for k, v in self.probed.items()
                       if k != "warnings"}
        r = self.run_qa()
        self.assertEqual(r["status"], "PASS")
        self.assertEqual(r["warnings"], [])

    def test_malformed_facts_sanitized(self):
        self.probed = dict(self.probed, duration="six", bytes=-5,
                           audio_codec=123, sample_rate="x")
        r = self.run_qa()
        self.assertEqual(r["status"], "QA_FAILED")
        self.assertIsNone(r["codec"])
        self.assertIsNone(r["sample_rate"])

    def test_duration_mismatch_and_bytes_mismatch(self):
        self.probed = dict(self.probed, duration=600)
        self.assertEqual(self.run_qa()["status"], "QA_FAILED")
        self.probed = dict(self.probed, duration=6, bytes=999)
        self.assertEqual(self.run_qa()["status"], "QA_FAILED")

    def test_true_peak_positive_fails_loudnorm_none_warns(self):
        self.loud = (0.0, 3.0)
        self.assertEqual(self.run_qa()["status"], "QA_FAILED")
        self.loud = (None, None)
        r = self.run_qa()
        self.assertEqual(r["status"], "PASS")
        self.assertTrue(any("loudness" in w for w in r["warnings"]))

    def test_channels_unknown_or_unsupported(self):
        # Reason-class: pata nahi (ffprobe fail) = BLOCKED;
        # pata hai par 1/2 nahi (audio ka dosh) = QA_FAILED.
        # Dono fail-closed, sha/bytes saboot saath.
        self.channels = None
        r = self.run_qa()
        self.assertEqual(r["status"], "BLOCKED")
        self.assertFalse(r["ok"])
        self.assertIsNone(r["channels"])
        self.assertTrue(r["audio_sha256"])
        for ch in (6, 0):
            self.channels = ch
            r = self.run_qa()
            self.assertEqual(r["status"], "QA_FAILED", ch)
            self.assertFalse(r["ok"], ch)
            self.assertEqual(r["channels"], ch)
            self.assertTrue(r["audio_sha256"], ch)

    def test_leading_trailing_silence_pass_middle_fails(self):
        zero5 = array.array("h", [0] * 16000 * 5)
        for samp, exp in [
            (zero5 + _alt(6), "PASS"),
            (_alt(6) + zero5, "PASS"),
            (_alt(3) + zero5 + _alt(3), "QA_FAILED"),
        ]:
            self.raw = samp.tobytes()
            self.probed = dict(self.probed, duration=len(samp) / 16000)
            self.assertEqual(self.run_qa()["status"], exp)

    def test_silent_and_dc_fail(self):
        self.raw = array.array("h", [0] * 16000 * 6).tobytes()
        self.assertEqual(self.run_qa()["status"], "QA_FAILED")
        self.raw = array.array("h", [10000] * 16000 * 6).tobytes()
        r = self.run_qa()
        self.assertEqual(r["status"], "QA_FAILED")
        self.assertTrue(any("DC" in p for p in r["problems"]))

    def test_odd_pcm_and_ffmpeg_empty_and_missing(self):
        self.raw = b"\x01\x02\x03"
        self.assertEqual(self.run_qa()["status"], "BLOCKED")
        self.raw = _alt(6).tobytes()
        self.assertEqual(self.run_qa(ffmpeg="  ")["status"], "BLOCKED")
        r = q.inspect_song_audio(self.path + ".missing")
        self.assertEqual(r["status"], "BLOCKED")

    def test_run_capped_stdout_cap(self):
        rc, out, err, error = q._run_capped(
            [sys.executable, "-c", "print('x' * 100000)"],
            timeout=10, max_stdout=1000, max_stderr=1000)
        self.assertEqual(error, "stdout exceeded cap")
        self.assertLessEqual(len(out), 1001)

    def test_run_capped_timeout(self):
        rc, out, err, error = q._run_capped(
            [sys.executable, "-c", "import time; time.sleep(5)"],
            timeout=0.3, max_stdout=1000, max_stderr=1000)
        self.assertEqual(error, "timeout")

    def test_run_capped_stderr_flood_no_deadlock(self):
        rc, out, err, error = q._run_capped(
            [sys.executable, "-c",
             "import sys; sys.stderr.write('e' * 200000); print('ok')"],
            timeout=10, max_stdout=1000, max_stderr=500000)
        self.assertIsNone(error)
        self.assertIn(b"ok", out)


if __name__ == "__main__":
    unittest.main()

