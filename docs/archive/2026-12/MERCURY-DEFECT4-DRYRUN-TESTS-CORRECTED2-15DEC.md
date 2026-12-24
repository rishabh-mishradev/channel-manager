# Mercury Defect4 dry_run probe_media tests corrected-2 (15 Dec 05:25 IST)

Mercury 6,635 token. Sirf corrected test file manga gaya, function frozen.

## Muse jaanch (asal exec, corrected2 function + import re, jaisa aaya)
- 15/15 test PASS (pichla round 12/15 tha).
- ffprobe mock ab asal shape ka hai: {streams:[video{width,height,codec_name}, audio], format:{duration:"10.000000" string}}; has_audio=False par audio stream gayab.
- Fail-case ab sahi wajah se pass: "wrong resolution" / "no audio" / "duration" / "size" problem-substring asserts, mean-missing par ffmpeg call_count==2, loud pass par max=-12.0/mean=-25.0/duration=10.0/codec=h264 exact asserts.
- assertRaises kahin nahi, mock stdout/stderr sab str.
- Test file apply-ready hai (function draft ke saath, `import re` zaroor). Asal pipeline mein apply abhi nahi hua, kuch post nahi hua, posting taale band.

## Mercury test file (jaisa aaya)
```python
import json
import os
import subprocess
import tempfile
import types
import unittest
from unittest import mock

from dry_run import probe_media


class TestProbeMedia(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.small_path = os.path.join(self.tmpdir.name, "small.mp4")
        with open(self.small_path, "wb") as f:
            f.write(b"0" * 1024)  # 1 KB

        patcher = mock.patch("dry_run.subprocess.run", autospec=True)
        self.mock_run = patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.tmpdir.cleanup()

    # Helper to create a valid ffprobe JSON dict (real shape)
    def _probe_info(self, width=1080, height=1920, duration=10.0,
                    codec="h264", has_audio=True):
        streams = [
            {"codec_type": "video", "codec_name": codec, "width": width,
             "height": height}
        ]
        if has_audio:
            streams.append({"codec_type": "audio", "codec_name": "aac"})
        return {
            "streams": streams,
            "format": {"duration": f"{duration:.6f}"}
        }

    # Helper to build ffmpeg volumedetect stderr
    def _volume_stderr(self, max_vol=None, mean_vol=None):
        lines = []
        if max_vol is not None:
            lines.append(f"[Parsed_volumedetect_0 @ 0x55] max_volume: {max_vol} dB")
        if mean_vol is not None:
            lines.append(f"[Parsed_volumedetect_0 @ 0x55] mean_volume: {mean_vol} dB")
        return "\n".join(lines) + "\n"

    def _set_mock(self, probe_info=None, ffprobe_rc=0,
                  volume_max=None, volume_mean=None, ffmpeg_rc=0,
                  include_volume=True):
        """Configure mock side_effect."""
        def side_effect(cmd, **kwargs):
            if cmd[0] == "ffprobe":
                if ffprobe_rc != 0:
                    return types.SimpleNamespace(returncode=ffprobe_rc,
                                                stdout="", stderr="error")
                stdout = json.dumps(probe_info) if probe_info else "{}"
                return types.SimpleNamespace(returncode=0, stdout=stdout,
                                             stderr="")
            elif cmd[0] == "ffmpeg":
                stderr = self._volume_stderr(volume_max, volume_mean) if include_volume else ""
                return types.SimpleNamespace(returncode=ffmpeg_rc,
                                             stdout="", stderr=stderr)
            else:
                raise AssertionError(f"Unexpected command: {cmd}")
        self.mock_run.side_effect = side_effect

    def test_loud_pass(self):
        probe = self._probe_info()
        self._set_mock(probe, volume_max=-12.0, volume_mean=-25.0)
        result = probe_media(self.small_path)
        self.assertIs(result["ok"], True)
        self.assertEqual(result["problems"], [])
        self.assertEqual(result["width"], 1080)
        self.assertEqual(result["height"], 1920)
        self.assertIsInstance(result["duration_s"], float)
        self.assertIsInstance(result["size_mb"], float)
        self.assertEqual(result["has_audio"], True)
        self.assertIsInstance(result["max_volume_db"], float)
        self.assertIsInstance(result["mean_volume_db"], float)
        # Extra assertions required by the fix
        self.assertEqual(result["max_volume_db"], -12.0)
        self.assertEqual(result["mean_volume_db"], -25.0)
        self.assertEqual(result["duration_s"], 10.0)
        self.assertEqual(result["codec"], "h264")
        # Two calls: ffprobe + ffmpeg
        self.assertEqual(self.mock_run.call_count, 2)

    def test_volume_minus91_fails(self):
        probe = self._probe_info()
        self._set_mock(probe, volume_max=-91.0, volume_mean=-50.0)
        result = probe_media(self.small_path)
        self.assertIs(result["ok"], False)
        self.assertTrue(result["problems"])

    def test_volume_minusinf_fails(self):
        probe = self._probe_info()
        self._set_mock(probe, volume_max="-inf", volume_mean="-inf")
        result = probe_media(self.small_path)
        self.assertIs(result["ok"], False)
        self.assertTrue(result["problems"])

    def test_volume_exact_minus40_passes(self):
        probe = self._probe_info()
        self._set_mock(probe, volume_max=-40.0, volume_mean=-50.0)
        result = probe_media(self.small_path)
        self.assertIs(result["ok"], True)
        self.assertEqual(result["problems"], [])

    def test_volume_mean_missing_fails(self):
        probe = self._probe_info()
        # Only max_volume in stderr, no mean_volume
        self._set_mock(probe, volume_max=-10.0, volume_mean=None,
                       include_volume=True)
        result = probe_media(self.small_path)
        self.assertIs(result["ok"], False)
        self.assertTrue(result["problems"])
        # ffmpeg should have been called (ffprobe + ffmpeg = 2 calls)
        self.assertEqual(self.mock_run.call_count, 2)

    def test_wrong_resolution_fails_no_ffmpeg(self):
        probe = self._probe_info(width=100, height=100)
        self._set_mock(probe, volume_max=-10.0, volume_mean=-20.0)
        result = probe_media(self.small_path)
        self.assertIs(result["ok"], False)
        self.assertTrue(any("wrong resolution" in p.lower() for p in result["problems"]))
        # Only ffprobe should be called
        self.assertEqual(self.mock_run.call_count, 1)

    def test_no_audio_fails_no_ffmpeg(self):
        probe = self._probe_info(has_audio=False)
        self._set_mock(probe, volume_max=-10.0, volume_mean=-20.0)
        result = probe_media(self.small_path)
        self.assertIs(result["ok"], False)
        self.assertTrue(any("no audio" in p.lower() for p in result["problems"]))
        self.assertEqual(self.mock_run.call_count, 1)

    def test_sparse_301mb_fails_no_ffmpeg(self):
        # Create sparse file >300MB
        large_path = os.path.join(self.tmpdir.name, "large.mp4")
        with open(large_path, "wb") as f:
            f.seek(301 * 1024 * 1024)
            f.write(b"\0")
        # Probe info from small size (format.size not used)
        probe = self._probe_info()
        self._set_mock(probe, volume_max=-10.0, volume_mean=-20.0)
        result = probe_media(large_path)
        self.assertIs(result["ok"], False)
        self.assertTrue(any("size" in p.lower() for p in result["problems"]))
        self.assertEqual(self.mock_run.call_count, 1)

    def test_path_none_fails(self):
        self._set_mock()
        result = probe_media(None)
        self.assertIs(result["ok"], False)
        self.assertTrue(result["problems"])
        self.assertIsNone(result["max_volume_db"])
        self.assertIsNone(result["mean_volume_db"])

    def test_path_empty_string_fails(self):
        self._set_mock()
        result = probe_media("")
        self.assertIs(result["ok"], False)
        self.assertTrue(result["problems"])
        self.assertIsNone(result["max_volume_db"])
        self.assertIsNone(result["mean_volume_db"])

    def test_missing_file_fails(self):
        self._set_mock()
        missing = os.path.join(self.tmpdir.name, "does_not_exist.mp4")
        result = probe_media(missing)
        self.assertIs(result["ok"], False)
        self.assertTrue(result["problems"])
        self.assertIsNone(result["max_volume_db"])
        self.assertIsNone(result["mean_volume_db"])

    def test_ffprobe_nonzero_rc_fails(self):
        self._set_mock(ffprobe_rc=1)
        result = probe_media(self.small_path)
        self.assertIs(result["ok"], False)
        self.assertTrue(result["problems"])
        self.assertIsNone(result["max_volume_db"])
        self.assertIsNone(result["mean_volume_db"])
        self.assertEqual(self.mock_run.call_count, 1)

    def test_ffprobe_invalid_json_fails(self):
        # Directly set stdout to invalid JSON
        def side_effect(cmd, **kwargs):
            if cmd[0] == "ffprobe":
                return types.SimpleNamespace(returncode=0,
                                            stdout="not json",
                                            stderr="")
            raise AssertionError("Should not reach ffmpeg")
        self.mock_run.side_effect = side_effect
        result = probe_media(self.small_path)
        self.assertIs(result["ok"], False)
        self.assertTrue(result["problems"])

    def test_ffmpeg_nonzero_rc_fails(self):
        probe = self._probe_info()
        self._set_mock(probe, volume_max=-10.0, volume_mean=-20.0,
                       ffmpeg_rc=1)
        result = probe_media(self.small_path)
        self.assertIs(result["ok"], False)
        self.assertTrue(result["problems"])

    def test_duration_too_short_fails_no_ffmpeg(self):
        probe = self._probe_info(duration=1.0)
        self._set_mock(probe, volume_max=-10.0, volume_mean=-20.0)
        result = probe_media(self.small_path)
        self.assertIs(result["ok"], False)
        self.assertTrue(any("duration" in p.lower() for p in result["problems"]))
        self.assertEqual(self.mock_run.call_count, 1)


if __name__ == "__main__":
    unittest.main()
```
