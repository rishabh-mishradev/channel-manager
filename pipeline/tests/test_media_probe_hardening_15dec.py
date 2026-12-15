#!/usr/bin/env python3
"""Tests for media_probe hardening (15 Dec).

Offline, network-zero. Mocks _run_ffprobe / _run_volumedetect /
_run_capped / subprocess.Popen at the media_probe module level.
"""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import media_probe


def _valid_reel_data():
    return {
        "format": {
            "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
            "duration": "10.0",
        },
        "streams": [
            {
                "codec_type": "video",
                "codec_name": "h264",
                "pix_fmt": "yuv420p",
                "width": 1080,
                "height": 1920,
                "avg_frame_rate": "30/1",
                "r_frame_rate": "30/1",
                "profile": "High",
                "level": 40,
                "nb_frames": "300",
                "start_time": "0.0",
                "duration": "10.0",
                "disposition": {"attached_pic": 0},
                "tags": {},
            },
            {
                "codec_type": "audio",
                "codec_name": "aac",
                "sample_rate": "44100",
                "channels": 2,
                "start_time": "0.0",
                "duration": "10.0",
            },
        ],
    }


def _valid_audio_data():
    return {
        "format": {
            "format_name": "mp3",
            "duration": "60.0",
        },
        "streams": [
            {
                "codec_type": "audio",
                "codec_name": "mp3",
                "sample_rate": "44100",
                "channels": 2,
                "start_time": "0.0",
                "duration": "60.0",
            }
        ],
    }


class TestSecretBidiEcho(unittest.TestCase):
    """Gap 1: secret/bidi strings must not appear verbatim in output."""

    def _make_tmp_file(self, suffix=".mp4"):
        f = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
        f.write(b"x" * 20000)
        f.close()
        return f.name

    def test_secret_in_format_name_scrubbed(self):
        secret = "gsk_FAKEabcdef123456"
        bidi = "\u202e"
        data = _valid_reel_data()
        data["format"]["format_name"] = f"mov,mp4,{secret}{bidi}"
        path = self._make_tmp_file()
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                with patch.object(media_probe, "_run_volumedetect",
                                  return_value=(-20.0, -25.0)):
                    result = media_probe.probe_media(path)
            all_text = json.dumps(result)
            self.assertNotIn(secret, all_text)
            self.assertNotIn(bidi, all_text)
            self.assertIn("[REDACTED]", all_text)
        finally:
            os.unlink(path)

    def test_secret_in_codec_type_scrubbed(self):
        secret = "ghp_FAKExyz789012"
        bidi = "\u202e"
        data = _valid_reel_data()
        data["streams"][0]["codec_type"] = f"{secret}{bidi}"
        path = self._make_tmp_file()
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                result = media_probe.probe_media(path)
            all_text = json.dumps(result)
            self.assertNotIn(secret, all_text)
            self.assertNotIn(bidi, all_text)
        finally:
            os.unlink(path)

    def test_audio_codec_secret_scrubbed(self):
        secret = "sk-FAKEabcdef123456"
        data = _valid_audio_data()
        data["streams"][0]["codec_name"] = secret
        path = self._make_tmp_file(suffix=".mp3")
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                result = media_probe.probe_audio(path)
            all_text = json.dumps(result)
            self.assertNotIn(secret, all_text)
        finally:
            os.unlink(path)


class TestFpsFallback(unittest.TestCase):
    """Gap 2: avg_frame_rate=0/0 should fall back to r_frame_rate."""

    def test_avg_zero_falls_back_to_r_rate(self):
        data = _valid_reel_data()
        data["streams"][0]["avg_frame_rate"] = "0/0"
        data["streams"][0]["r_frame_rate"] = "30/1"
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                with patch.object(media_probe, "_run_volumedetect",
                                  return_value=(-20.0, -25.0)):
                    result = media_probe.probe_media(path)
            self.assertTrue(result["ok"], f"problems: {result['problems']}")
            self.assertEqual(result["fps"], 30.0)
        finally:
            os.unlink(path)

    def test_both_invalid_fails(self):
        data = _valid_reel_data()
        data["streams"][0]["avg_frame_rate"] = "0/0"
        data["streams"][0]["r_frame_rate"] = "0/0"
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                result = media_probe.probe_media(path)
            self.assertFalse(result["ok"])
            self.assertTrue(any("fps" in p for p in result["problems"]))
        finally:
            os.unlink(path)


class TestAudioContainerCheck(unittest.TestCase):
    """Gap 3: probe_audio must reject non-allowlist containers."""

    def test_matroska_webm_rejected(self):
        data = _valid_audio_data()
        data["format"]["format_name"] = "matroska,webm"
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".webm").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                result = media_probe.probe_audio(path)
            self.assertFalse(result["ok"])
            self.assertTrue(any("format" in p for p in result["problems"]))
        finally:
            os.unlink(path)

    def test_aac_in_mp3_container_rejected(self):
        data = _valid_audio_data()
        data["format"]["format_name"] = "mp3"
        data["streams"][0]["codec_name"] = "aac"
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                result = media_probe.probe_audio(path)
            self.assertFalse(result["ok"])
            self.assertTrue(any("mel nahi" in p for p in result["problems"]))
        finally:
            os.unlink(path)

    def test_valid_mp3_passes(self):
        data = _valid_audio_data()
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                with patch.object(media_probe, "_run_volumedetect",
                                  return_value=(-20.0, -25.0)):
                    result = media_probe.probe_audio(path)
            self.assertTrue(result["ok"], f"problems: {result['problems']}")
        finally:
            os.unlink(path)


class TestHardlinkRejected(unittest.TestCase):
    """Gap 4: hardlinks must be refused."""

    @unittest.skipIf(sys.platform == "win32",
                      "hardlink st_nlink NOT VERIFIED on Windows")
    def test_hardlink_rejected_by_probe_media(self):
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp4") as f:
            f.write(b"x" * 20000)
            tmp_path = f.name
        hardlink_path = tmp_path + "_hardlink"
        try:
            os.link(tmp_path, hardlink_path)
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(_valid_reel_data(), [])):
                result = media_probe.probe_media(hardlink_path)
            self.assertFalse(result["ok"])
            self.assertTrue(any("hardlink" in p for p in result["problems"]))
        finally:
            os.unlink(tmp_path)
            if os.path.exists(hardlink_path):
                os.unlink(hardlink_path)

    @unittest.skipIf(sys.platform == "win32",
                      "hardlink st_nlink NOT VERIFIED on Windows")
    def test_hardlink_rejected_by_probe_audio(self):
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as f:
            f.write(b"x" * 20000)
            tmp_path = f.name
        hardlink_path = tmp_path + "_hardlink"
        try:
            os.link(tmp_path, hardlink_path)
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(_valid_audio_data(), [])):
                result = media_probe.probe_audio(hardlink_path)
            self.assertFalse(result["ok"])
            self.assertTrue(any("hardlink" in p for p in result["problems"]))
        finally:
            os.unlink(tmp_path)
            if os.path.exists(hardlink_path):
                os.unlink(hardlink_path)

    @unittest.skipIf(sys.platform == "win32",
                      "hardlink st_nlink NOT VERIFIED on Windows")
    def test_hardlink_rejected_by_validate_audio_signal(self):
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as f:
            f.write(b"x" * 20000)
            tmp_path = f.name
        hardlink_path = tmp_path + "_hardlink"
        try:
            os.link(tmp_path, hardlink_path)
            result = media_probe.validate_audio_signal(hardlink_path)
            self.assertFalse(result["ok"])
            self.assertTrue(any("hardlink" in p for p in result["problems"]))
        finally:
            os.unlink(tmp_path)
            if os.path.exists(hardlink_path):
                os.unlink(hardlink_path)


class TestSubprocessEnvMinimal(unittest.TestCase):
    """Gap 5: child processes must not inherit secret env vars."""

    def test_ffprobe_env_has_no_secrets(self):
        captured_env = {}

        def fake_popen(cmd, **kwargs):
            captured_env.clear()
            captured_env.update(kwargs.get("env", {}))
            proc = MagicMock()
            proc.stdout = io.BytesIO(b"{}")
            proc.stderr = io.BytesIO(b"")
            proc.wait.return_value = 0
            return proc

        with patch.object(media_probe.subprocess, "Popen",
                          side_effect=fake_popen):
            media_probe._run_ffprobe("/tmp/test.mp4")

        self.assertGreater(len(captured_env), 0)
        for key in captured_env:
            lower = key.lower()
            for bad in ("secret", "token", "password", "credential",
                        "auth", "api", "key"):
                self.assertNotIn(bad, lower, f"env var {key} leaks")

    def test_volumedetect_env_has_no_secrets(self):
        captured_env = {}

        def fake_popen(cmd, **kwargs):
            captured_env.clear()
            captured_env.update(kwargs.get("env", {}))
            proc = MagicMock()
            proc.stdout = io.BytesIO(b"")
            proc.stderr = io.BytesIO(
                b"[Parsed_volumedetect_0 @ 0x1234] max_volume: -20.0 dB\n"
                b"[Parsed_volumedetect_0 @ 0x1234] mean_volume: -25.0 dB\n")
            proc.wait.return_value = 0
            return proc

        with patch.object(media_probe.subprocess, "Popen",
                          side_effect=fake_popen):
            problems = []
            media_probe._run_volumedetect("/tmp/test.mp3", problems)

        self.assertGreater(len(captured_env), 0)
        for key in captured_env:
            lower = key.lower()
            for bad in ("secret", "token", "password", "credential",
                        "auth", "api", "key"):
                self.assertNotIn(bad, lower, f"env var {key} leaks")


class TestOutputCaps(unittest.TestCase):
    """Gap 6: unbounded subprocess output must be capped."""

    def test_run_capped_stdout_cap(self):
        code = "print('x' * 100000)"
        returncode, stdout, stderr, out_capped, err_capped = \
            media_probe._run_capped(
                [sys.executable, "-c", code],
                timeout=10,
                max_stdout=1024,
                max_stderr=1024,
            )
        self.assertTrue(out_capped)
        self.assertLessEqual(len(stdout), 4096)

    def test_ffprobe_output_cap_fails_closed(self):
        with patch.object(media_probe, "_run_capped",
                          return_value=(0, b"x" * 5000000, b"",
                                        True, False)):
            data, problems = media_probe._run_ffprobe("/tmp/test.mp4")
        self.assertIsNone(data)
        self.assertTrue(any("bahut badi" in p for p in problems))

    def test_volumedetect_stderr_cap_fails_closed(self):
        with patch.object(media_probe, "_run_capped",
                          return_value=(0, b"", b"x" * 500000,
                                        False, True)):
            problems = []
            max_vol, mean_vol = media_probe._run_volumedetect(
                "/tmp/test.mp3", problems)
        self.assertIsNone(max_vol)
        self.assertIsNone(mean_vol)
        self.assertTrue(any("bahut badi" in p for p in problems))

    def test_ffprobe_timeout_fails_closed(self):
        with patch.object(media_probe, "_run_capped",
                          return_value=(None, b"", b"", True, True)):
            data, problems = media_probe._run_ffprobe("/tmp/test.mp4")
        self.assertIsNone(data)
        self.assertTrue(any("timeout" in p for p in problems))


class TestStreamsCap(unittest.TestCase):
    """Gap 7: >16 streams must fail closed."""

    def test_many_streams_fail(self):
        data = _valid_reel_data()
        # Add 20 extra audio streams
        for i in range(20):
            data["streams"].append({
                "codec_type": "audio",
                "codec_name": "aac",
                "sample_rate": "44100",
                "channels": 2,
                "start_time": "0.0",
                "duration": "10.0",
            })
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                result = media_probe.probe_media(path)
            self.assertFalse(result["ok"])
            self.assertTrue(any("streams" in p for p in result["problems"]))
        finally:
            os.unlink(path)

    def test_many_streams_fail_audio(self):
        data = _valid_audio_data()
        for i in range(20):
            data["streams"].append({
                "codec_type": "audio",
                "codec_name": "mp3",
                "sample_rate": "44100",
                "channels": 2,
                "start_time": "0.0",
                "duration": "60.0",
            })
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                result = media_probe.probe_audio(path)
            self.assertFalse(result["ok"])
            self.assertTrue(any("streams" in p for p in result["problems"]))
        finally:
            os.unlink(path)


class TestValidateAudioSignalSizeCap(unittest.TestCase):
    """Gap 8: validate_audio_signal must enforce file size caps."""

    def test_oversize_file_rejected(self):
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe.os.path, "getsize",
                              return_value=200 * 1024 * 1024):
                result = media_probe.validate_audio_signal(path)
            self.assertFalse(result["ok"])
            self.assertTrue(any("badi" in p for p in result["problems"]))
        finally:
            os.unlink(path)

    def test_absurd_param_rejected(self):
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            result = media_probe.validate_audio_signal(path, min_max_volume_db=-1000)
            self.assertFalse(result["ok"])
            self.assertTrue(any("range" in p for p in result["problems"]))
            result2 = media_probe.validate_audio_signal(path, min_max_volume_db=100)
            self.assertFalse(result2["ok"])
        finally:
            os.unlink(path)

    def test_valid_audio_passes(self):
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_volumedetect",
                              return_value=(-20.0, -25.0)):
                result = media_probe.validate_audio_signal(path)
            self.assertTrue(result["ok"], f"problems: {result['problems']}")
        finally:
            os.unlink(path)


class TestValidMediaPasses(unittest.TestCase):
    """Real valid reel must pass."""

    def test_valid_reel_passes(self):
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(_valid_reel_data(), [])):
                with patch.object(media_probe, "_run_volumedetect",
                                  return_value=(-20.0, -25.0)):
                    result = media_probe.probe_media(path)
            self.assertTrue(result["ok"], f"problems: {result['problems']}")
            self.assertEqual(result["width"], 1080)
            self.assertEqual(result["height"], 1920)
            self.assertEqual(result["video_codec"], "h264")
            self.assertEqual(result["audio_codec"], "aac")
            self.assertEqual(result["fps"], 30.0)
        finally:
            os.unlink(path)


class TestValidAudioPasses(unittest.TestCase):
    """Real valid audio must pass."""

    def test_valid_mp3_passes(self):
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(_valid_audio_data(), [])):
                with patch.object(media_probe, "_run_volumedetect",
                                  return_value=(-20.0, -25.0)):
                    result = media_probe.probe_audio(path)
            self.assertTrue(result["ok"], f"problems: {result['problems']}")
            self.assertEqual(result["audio_codec"], "mp3")
            self.assertEqual(result["sample_rate"], 44100)
        finally:
            os.unlink(path)

    def test_valid_m4a_aac_passes(self):
        data = _valid_audio_data()
        data["format"]["format_name"] = "mov,mp4,m4a,3gp,3g2,mj2"
        data["streams"][0]["codec_name"] = "aac"
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".m4a").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                with patch.object(media_probe, "_run_volumedetect",
                                  return_value=(-20.0, -25.0)):
                    result = media_probe.probe_audio(path)
            self.assertTrue(result["ok"], f"problems: {result['problems']}")
            self.assertEqual(result["audio_codec"], "aac")
        finally:
            os.unlink(path)


class TestAdtsAacContainer(unittest.TestCase):
    def test_adts_aac_passes(self):
        data = _valid_audio_data()
        data["format"]["format_name"] = "aac"
        data["streams"][0]["codec_name"] = "aac"
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".aac").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                with patch.object(media_probe, "_run_volumedetect",
                                  return_value=(-20.0, -25.0)):
                    result = media_probe.probe_audio(path)
            self.assertTrue(result["ok"], f"problems: {result['problems']}")
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
