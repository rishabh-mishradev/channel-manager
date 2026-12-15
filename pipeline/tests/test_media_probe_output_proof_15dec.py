"""Offline tests for hardened media_probe.py.

Mocks only existing seams: _run_ffprobe, _run_volumedetect, shutil.which.
No network, no real ffmpeg/ffprobe required.
"""
import os
import sys
import unittest
from unittest.mock import patch, MagicMock

# Ensure pipeline module is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import media_probe as mp


def _make_base_probe():
    """Return a valid ffprobe JSON dict for a 15s 1080x1920 h264/aac file."""
    return {
        "format": {
            "duration": "15.0",
            "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
        },
        "streams": [
            {
                "codec_type": "video",
                "codec_name": "h264",
                "width": 1080,
                "height": 1920,
                "pix_fmt": "yuv420p",
                "avg_frame_rate": "30/1",
                "r_frame_rate": "30/1",
                "profile": "High",
                "level": 40,
                "nb_frames": "450",
                "duration": "15.0",
                "start_time": "0.0",
                "tags": {"rotate": "0"},
                "side_data_list": [],
            },
            {
                "codec_type": "audio",
                "codec_name": "aac",
                "sample_rate": "44100",
                "channels": 2,
                "duration": "15.0",
                "start_time": "0.0",
            },
        ],
    }


class TestProbeMedia(unittest.TestCase):
    def setUp(self):
        # Create a dummy file path that passes file checks
        self.path = "/tmp/fake_media.mp4"
        self.size = 20000
        patcher = patch("os.path.isfile", return_value=True)
        self.addCleanup(patcher.stop)
        patcher.start()
        patcher2 = patch("os.path.islink", return_value=False)
        self.addCleanup(patcher2.stop)
        patcher2.start()
        patcher3 = patch("os.path.isdir", return_value=False)
        self.addCleanup(patcher3.stop)
        patcher3.start()
        patcher4 = patch("os.path.getsize", return_value=self.size)
        self.addCleanup(patcher4.stop)
        patcher4.start()

    def _run_probe(self, data, vol_result=(0.0, -20.0)):
        with patch.object(mp, "_run_ffprobe", return_value=(data, [])), \
             patch.object(mp, "_run_volumedetect", return_value=vol_result):
            return mp.probe_media(self.path)

    def test_baseline_pass(self):
        data = _make_base_probe()
        result = self._run_probe(data)
        self.assertTrue(result["ok"], result["problems"])
        self.assertEqual(result["width"], 1080)
        self.assertEqual(result["height"], 1920)
        self.assertEqual(result["video_codec"], "h264")
        self.assertEqual(result["audio_codec"], "aac")
        self.assertEqual(result["duration"], 15.0)
        self.assertEqual(result["fps"], 30.0)
        self.assertEqual(result["max_volume_db"], 0.0)
        self.assertEqual(result["mean_volume_db"], -20.0)

    def test_format_name_substring_fails(self):
        data = _make_base_probe()
        data["format"]["format_name"] = "evilmp4xyz"
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("MP4/MOV family" in p for p in result["problems"]))

    def test_format_name_real_passes(self):
        data = _make_base_probe()
        # Already uses real value; just ensure it passes
        result = self._run_probe(data)
        self.assertTrue(result["ok"], result["problems"])

    def test_codec_type_missing_extra_stream_fails(self):
        data = _make_base_probe()
        data["streams"].append({"codec_name": "unknown"})
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("codec_type missing" in p for p in result["problems"]))

    def test_attached_pic_string_fails(self):
        data = _make_base_probe()
        # Add an extra video stream with attached_pic string "1"
        data["streams"].append({
            "codec_type": "video",
            "disposition": {"attached_pic": "1"},
            "codec_name": "mjpeg",
            "width": 100,
            "height": 100,
            "pix_fmt": "yuvj420p",
            "avg_frame_rate": "0/0",
            "r_frame_rate": "0/0",
            "profile": "Baseline",
            "level": 10,
            "nb_frames": "1",
            "duration": "0.1",
            "start_time": "0.0",
        })
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("attached_pic" in p for p in result["problems"]))

    def test_rotation_malformed_tags_fails(self):
        data = _make_base_probe()
        data["streams"][0]["tags"] = {"rotate": "abc"}
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("rotation tags malformed" in p for p in result["problems"]))

    def test_rotation_malformed_side_data_fails(self):
        data = _make_base_probe()
        data["streams"][0]["side_data_list"] = [{"rotation": "sideways"}]
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("rotation side_data malformed" in p for p in result["problems"]))

    def test_rotation_360_passes(self):
        data = _make_base_probe()
        data["streams"][0]["tags"] = {"rotate": "360"}
        data["streams"][0]["side_data_list"] = [{"rotation": -360}]
        result = self._run_probe(data)
        self.assertTrue(result["ok"], result["problems"])

    def test_nb_frames_one_fails(self):
        data = _make_base_probe()
        data["streams"][0]["nb_frames"] = "1"
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("nb_frames" in p for p in result["problems"]))

    def test_nb_frames_missing_fails(self):
        data = _make_base_probe()
        del data["streams"][0]["nb_frames"]
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("nb_frames missing" in p for p in result["problems"]))

    def test_audio_channels_8_fails(self):
        data = _make_base_probe()
        data["streams"][1]["channels"] = 8
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("channels" in p for p in result["problems"]))

    def test_audio_sample_rate_999999_fails(self):
        data = _make_base_probe()
        data["streams"][1]["sample_rate"] = "999999"
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("sample rate" in p for p in result["problems"]))

    def test_audio_start_time_late_fails(self):
        data = _make_base_probe()
        data["streams"][1]["start_time"] = "10.0"
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("start_time" in p for p in result["problems"]))

    def test_profile_high_444_predictive_fails(self):
        data = _make_base_probe()
        data["streams"][0]["profile"] = "High 4:4:4 Predictive"
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("profile" in p for p in result["problems"]))

    def test_level_62_fails(self):
        data = _make_base_probe()
        data["streams"][0]["level"] = 62
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("level" in p for p in result["problems"]))

    def test_stream_durations_missing_fails(self):
        data = _make_base_probe()
        del data["streams"][0]["duration"]
        del data["streams"][1]["duration"]
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("duration missing" in p for p in result["problems"]))

    def test_click_only_silence_fails(self):
        data = _make_base_probe()
        # max_volume high but mean very low -> click-only silence
        result = self._run_probe(data, vol_result=(-1.0, -70.0))
        self.assertFalse(result["ok"])
        self.assertTrue(any("mean" in p for p in result["problems"]))


class TestValidateAudioSignal(unittest.TestCase):
    def setUp(self):
        self.path = "/tmp/fake_audio.mp3"
        self.size = 20000
        patcher = patch("os.path.isfile", return_value=True)
        self.addCleanup(patcher.stop)
        patcher.start()
        patcher2 = patch("os.path.islink", return_value=False)
        self.addCleanup(patcher2.stop)
        patcher2.start()
        patcher3 = patch("os.path.isdir", return_value=False)
        self.addCleanup(patcher3.stop)
        patcher3.start()
        patcher4 = patch("os.path.getsize", return_value=self.size)
        self.addCleanup(patcher4.stop)
        patcher4.start()

    def test_normal_signal_passes(self):
        with patch.object(mp, "_run_volumedetect", return_value=(0.0, -20.0)):
            result = mp.validate_audio_signal(self.path)
        self.assertTrue(result["ok"], result["problems"])

    def test_click_only_silence_fails(self):
        with patch.object(mp, "_run_volumedetect", return_value=(-1.0, -70.0)):
            result = mp.validate_audio_signal(self.path)
        self.assertFalse(result["ok"])
        self.assertTrue(any("mean" in p for p in result["problems"]))


if __name__ == "__main__":
    unittest.main()
