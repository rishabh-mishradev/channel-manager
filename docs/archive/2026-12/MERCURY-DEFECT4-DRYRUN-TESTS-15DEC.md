# Mercury Defect4 dry_run probe_media tests (15 Dec 05:15 IST)

Mercury kul 10,293 token (pehli koshish 6,403 length-khaali, dusri 3,890 safal).

## Nayi chook (Muse, code jaanch)
- Corrected2 function `re.compile` use karta hai par asal dry_run.py imports (argparse, json, os, subprocess, sys) mein `re` nahi hai. Jaisa hai waisa apply karne par volumedetect stage par NameError crash hoga. Apply ke samay `import re` jodna zaroori hai — isiliye draft ab function+import dono ke saath hi apply-ready hai.

## Muse jaanch (asal exec, corrected function + import re, Mercury test jaisa aaya)
- 14 tests: sirf 3 PASS (-91, -inf, mean-missing), 8 FAIL, 3 ERROR.
- 8 FAIL ki jad: Mercury ne 11 jagah assertRaises(Exception) likha, jabki function ka contract exception nahi, {"ok": False, ...} return hai.
- 3 ERROR ki jad: mock ffprobe stdout/ffmpeg stderr bytes deta hai, function text=True ke saath str maangta hai — TypeError.
- Test file apply-ready nahi; corrected round chahiye: assertRaises hata kar ok False assert, mock str de.
- Asal pipeline mein kuch apply/post nahi hua, posting taale band.

## Mercury test file (jaisa aaya)
```python
import json
import os
import tempfile
import unittest
from unittest.mock import patch, MagicMock

from dry_run import probe_media


class TestProbeMedia(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.file_path = os.path.join(self.tempdir.name, "test.mp4")
        with open(self.file_path, "wb") as f:
            f.write(b"small")

    def make_sparse_file(self, size_mb):
        path = os.path.join(self.tempdir.name, "sparse.mp4")
        with open(path, "wb") as f:
            f.seek(size_mb * 1024 * 1024 - 1)
            f.write(b"\0")
        return path

    def ffprobe_stdout(self, width=1080, height=1920, duration=10,
                        size_bytes=100, audio=True):
        streams = []
        streams.append({"codec_type": "video", "width": width, "height": height})
        if audio:
            streams.append({"codec_type": "audio"})
        data = {
            "streams": streams,
            "format": {
                "duration": str(duration),
                "size": str(size_bytes)
            }
        }
        return json.dumps(data).encode()

    def make_run_mock(self, ffprobe_stdout=None, ffprobe_returncode=0,
                      ffmpeg_stderr=None, ffmpeg_returncode=0,
                      call_ffmpeg=True):
        def run(cmd, *args, **kwargs):
            if cmd[0].endswith("ffprobe"):
                proc = MagicMock()
                proc.returncode = ffprobe_returncode
                proc.stdout = ffprobe_stdout
                proc.stderr = b""
                return proc
            elif cmd[0].endswith("ffmpeg"):
                if not call_ffmpeg:
                    raise AssertionError("ffmpeg should not be called")
                proc = MagicMock()
                proc.returncode = ffmpeg_returncode
                proc.stderr = (ffmpeg_stderr or "").encode()
                proc.stdout = b""
                return proc
            raise AssertionError("Unknown command")
        return run

    def test_loud_pass(self):
        ffprobe_out = self.ffprobe_stdout()
        ffmpeg_err = (
            "[Parsed_volumedetect_0 @ 0x55] n_samples: 1000\n"
            "[Parsed_volumedetect_0 @ 0x55] mean_volume: -15.0 dB\n"
            "[Parsed_volumedetect_0 @ 0x55] max_volume: -12.0 dB\n"
        )
        run_mock = self.make_run_mock(ffprobe_out, 0, ffmpeg_err, 0)
        with patch("dry_run.subprocess.run", side_effect=run_mock) as mocked:
            result = probe_media(self.file_path)
        self.assertIn("max_volume_db", result)
        self.assertIn("mean_volume_db", result)
        self.assertAlmostEqual(result["max_volume_db"], -12.0)
        self.assertAlmostEqual(result["mean_volume_db"], -15.0)

    def test_minus_91_fail(self):
        ffprobe_out = self.ffprobe_stdout()
        ffmpeg_err = (
            "[Parsed_volumedetect_0 @ 0x55] mean_volume: -95.0 dB\n"
            "[Parsed_volumedetect_0 @ 0x55] max_volume: -91.0 dB\n"
        )
        run_mock = self.make_run_mock(ffprobe_out, 0, ffmpeg_err, 0)
        with patch("dry_run.subprocess.run", side_effect=run_mock):
            with self.assertRaises(Exception):
                probe_media(self.file_path)

    def test_minus_inf_fail(self):
        ffprobe_out = self.ffprobe_stdout()
        ffmpeg_err = (
            "[Parsed_volumedetect_0 @ 0x55] mean_volume: -inf dB\n"
            "[Parsed_volumedetect_0 @ 0x55] max_volume: -inf dB\n"
        )
        run_mock = self.make_run_mock(ffprobe_out, 0, ffmpeg_err, 0)
        with patch("dry_run.subprocess.run", side_effect=run_mock):
            with self.assertRaises(Exception):
                probe_media(self.file_path)

    def test_exact_minus_40_pass(self):
        ffprobe_out = self.ffprobe_stdout()
        ffmpeg_err = (
            "[Parsed_volumedetect_0 @ 0x55] mean_volume: -45.0 dB\n"
            "[Parsed_volumedetect_0 @ 0x55] max_volume: -40.0 dB\n"
        )
        run_mock = self.make_run_mock(ffprobe_out, 0, ffmpeg_err, 0)
        with patch("dry_run.subprocess.run", side_effect=run_mock):
            result = probe_media(self.file_path)
        self.assertAlmostEqual(result["max_volume_db"], -40.0)

    def test_mean_missing_fail(self):
        ffprobe_out = self.ffprobe_stdout()
        ffmpeg_err = (
            "[Parsed_volumedetect_0 @ 0x55] max_volume: -20.0 dB\n"
        )
        run_mock = self.make_run_mock(ffprobe_out, 0, ffmpeg_err, 0)
        with patch("dry_run.subprocess.run", side_effect=run_mock):
            with self.assertRaises(Exception):
                probe_media(self.file_path)

    def test_structural_wrong_resolution(self):
        ffprobe_out = self.ffprobe_stdout(width=800, height=600)
        run_mock = self.make_run_mock(ffprobe_out, 0, None, 0,
                                      call_ffmpeg=False)
        with patch("dry_run.subprocess.run", side_effect=run_mock) as mocked:
            with self.assertRaises(Exception):
                probe_media(self.file_path)
        # Ensure ffmpeg was not called
        for arg in mocked.call_args_list:
            self.assertNotIn("ffmpeg", arg[0][0])

    def test_no_audio_fail(self):
        ffprobe_out = self.ffprobe_stdout(audio=False)
        run_mock = self.make_run_mock(ffprobe_out, 0, None, 0,
                                      call_ffmpeg=False)
        with patch("dry_run.subprocess.run", side_effect=run_mock):
            with self.assertRaises(Exception):
                probe_media(self.file_path)

    def test_path_none(self):
        with patch("dry_run.subprocess.run") as mocked:
            with self.assertRaises(Exception):
                probe_media(None)
            mocked.assert_not_called()

    def test_path_empty_string(self):
        with patch("dry_run.subprocess.run") as mocked:
            with self.assertRaises(Exception):
                probe_media("")
            mocked.assert_not_called()

    def test_path_integer(self):
        with patch("dry_run.subprocess.run") as mocked:
            with self.assertRaises(Exception):
                probe_media(123)
            mocked.assert_not_called()

    def test_301mb_sparse_blocked(self):
        large_path = self.make_sparse_file(301)
        ffprobe_out = self.ffprobe_stdout(size_bytes=301 * 1024 * 1024)
        run_mock = self.make_run_mock(ffprobe_out, 0, None, 0,
                                      call_ffmpeg=False)
        with patch("dry_run.subprocess.run", side_effect=run_mock):
            with self.assertRaises(Exception):
                probe_media(large_path)

    def test_ffprobe_returncode_1(self):
        run_mock = self.make_run_mock(None, 1, None, 0)
        with patch("dry_run.subprocess.run", side_effect=run_mock):
            with self.assertRaises(Exception):
                probe_media(self.file_path)

    def test_ffmpeg_returncode_1(self):
        ffprobe_out = self.ffprobe_stdout()
        run_mock = self.make_run_mock(ffprobe_out, 0, "", 1)
        with patch("dry_run.subprocess.run", side_effect=run_mock):
            with self.assertRaises(Exception):
                probe_media(self.file_path)

    def test_keys_in_all_successful_returns(self):
        # This test checks two successful cases: normal and exact -40
        # Normal
        ffprobe_out = self.ffprobe_stdout()
        ffmpeg_err = (
            "[Parsed_volumedetect_0 @ 0x55] mean_volume: -15.0 dB\n"
            "[Parsed_volumedetect_0 @ 0x55] max_volume: -12.0 dB\n"
        )
        run_mock = self.make_run_mock(ffprobe_out, 0, ffmpeg_err, 0)
        with patch("dry_run.subprocess.run", side_effect=run_mock):
            result = probe_media(self.file_path)
        self.assertIn("max_volume_db", result)
        self.assertIn("mean_volume_db", result)

        # Exact -40 (should also pass)
        ffmpeg_err = (
            "[Parsed_volumedetect_0 @ 0x55] mean_volume: -40.0 dB\n"
            "[Parsed_volumedetect_0 @ 0x55] max_volume: -40.0 dB\n"
        )
        run_mock = self.make_run_mock(ffprobe_out, 0, ffmpeg_err, 0)
        with patch("dry_run.subprocess.run", side_effect=run_mock):
            result = probe_media(self.file_path)
        self.assertIn("max_volume_db", result)
        self.assertIn("mean_volume_db", result)


if __name__ == "__main__":
    unittest.main()
```