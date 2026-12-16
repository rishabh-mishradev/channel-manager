# Mercury Defect4 apply_loudnorm silent-track loud-block (15 Dec 05:30 IST)

Mercury 6,379 token. Defect4 ka agla caller: clip_engine.apply_loudnorm — audio track hai par silent (-91/-inf) ho toh pehle loudnorm success bolta tha.

## Muse jaanch (asal exec)
- Mercury function asal clip_engine copy mein jod kar uske 17/17 unittest jaisa aaya waisa PASS (loud pass + exact loudnorm cmd, exact -40.0 pass, -91/-inf/mean-missing/max-missing/rc!=0/subprocess-raise/stderr-None/has_audio False-1/probe-raise/probe-non-dict/None/missing/zero-byte/directory sab block, har block par _run nahi chala). Koi naya import nahi (re bina parse).
- Asal ffmpeg saboot: anullsrc silent-track video BLOCK (max_volume -91.0 dB), sine loud video pass, output mein video+audio stream ffprobe se pakka.
- Chhoti chook: max_volume `nan` ya `inf` token pass ho jata hai (float parse ho jata hai, nan < -40 False hai) — asal ffmpeg aisa token deta nahi, par fail-closed sakhti ke liye math.isfinite jaanch corrected round mein chahiye. Garbage token sahi block hota hai.
- Draft lagbhag apply-ready, asal pipeline mein apply abhi nahi hua. Kuch post nahi hua, posting taale band.

## Mercury draft (jaisa aaya)
```python
def apply_loudnorm(video, out_mp4):
    if not isinstance(video, str) or video == "":
        raise ValueError("video must be a non-empty string path")
    if not os.path.exists(video):
        raise ValueError(f"video file not found: {video}")
    if os.path.isdir(video):
        raise ValueError(f"video path is a directory: {video}")
    try:
        size = os.path.getsize(video)
    except OSError as e:
        raise ValueError(f"cannot access video file {video}: {e}") from e
    if size == 0:
        raise ValueError(f"video file is zero-byte: {video}")
    try:
        info = probe(video)
    except Exception as e:
        raise ValueError(f"probe failed: {e}") from e
    if not isinstance(info, dict) or info.get("has_audio") is not True:
        raise ValueError("has_audio must be exactly True")

    try:
        result = subprocess.run(
            ["ffmpeg", "-i", video, "-af", "volumedetect", "-f", "null", "-"],
            capture_output=True,
            text=True,
            timeout=60,
        )
    except Exception as e:
        raise ValueError(f"volumedetect failed: {e}") from e

    if result.returncode != 0:
        raise ValueError(f"volumedetect returned nonzero: {result.returncode}")
    if not isinstance(result.stderr, str) or result.stderr == "":
        raise ValueError("volumedetect produced no stderr output")

    stderr = result.stderr

    def _parse(label, text):
        marker = label + ": "
        idx = text.find(marker)
        if idx == -1:
            return None
        start = idx + len(marker)
        end = text.find(" ", start)
        if end == -1:
            end = len(text)
        token = text[start:end].strip()
        try:
            return float(token)
        except ValueError:
            return None

    max_volume = _parse("max_volume", stderr)
    mean_volume = _parse("mean_volume", stderr)
    if max_volume is None or mean_volume is None:
        raise ValueError("volumedetect could not parse volume levels")

    if max_volume < -40.0:
        raise ValueError(f"audio is too silent (max_volume {max_volume} dB < -40 dB)")

    _run(["ffmpeg", "-y", "-v", "error", "-i", video, "-c:v", "copy",
          "-af", loudnorm_filter(), "-c:a", "aac", "-b:a", "160k",
          "-ar", "48000", "-movflags", "+faststart", out_mp4])
    return out_mp4
```

```python
import os
import shutil
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from clip_engine import apply_loudnorm


class TestApplyLoudnorm(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.mkdtemp()
        self.video_path = os.path.join(self._tmpdir, "video.mp4")
        with open(self.video_path, "wb") as f:
            f.write(b"fake-video-bytes")

    def tearDown(self):
        shutil.rmtree(self._tmpdir, ignore_errors=True)

    def _make_empty_file(self):
        p = os.path.join(self._tmpdir, "empty.mp4")
        open(p, "wb").close()
        return p

    def _make_dir(self):
        p = os.path.join(self._tmpdir, "dir")
        os.makedirs(p, exist_ok=True)
        return p

    def _stderr_for(self, max_v=" -12.0 dB", mean_v=" -25.0 dB"):
        return (
            "[Parsed_volumedetect_0 @ 0x55] max_volume:" + max_v + "\n"
            "[Parsed_volumedetect_0 @ 0x55] mean_volume:" + mean_v + "\n"
        )

    @mock.patch("clip_engine.subprocess.run")
    @mock.patch("clip_engine._run")
    @mock.patch("clip_engine.probe")
    def test_loud_audio_passes(self, mock_probe, mock_run, mock_sub_run):
        mock_probe.return_value = {"has_audio": True}
        mock_sub_run.return_value = SimpleNamespace(
            returncode=0, stdout="", stderr=self._stderr_for()
        )
        result = apply_loudnorm(self.video_path, "out.mp4")
        self.assertEqual(result, "out.mp4")
        mock_run.assert_called_once()
        cmd = mock_run.call_args[0][0]
        self.assertIn("-af", cmd)
        self.assertIn("loudnorm=I=-14:TP=-1.5:LRA=11", cmd)
        mock_sub_run.assert_called_once()

    @mock.patch("clip_engine.subprocess.run")
    @mock.patch("clip_engine._run")
    @mock.patch("clip_engine.probe")
    def test_exact_minus_40_passes(self, mock_probe, mock_run, mock_sub_run):
        mock_probe.return_value = {"has_audio": True}
        mock_sub_run.return_value = SimpleNamespace(
            returncode=0,
            stdout="",
            stderr=self._stderr_for(max_v=" -40.0 dB", mean_v=" -50.0 dB"),
        )
        result = apply_loudnorm(self.video_path, "out.mp4")
        self.assertEqual(result, "out.mp4")
        mock_run.assert_called_once()

    @mock.patch("clip_engine.subprocess.run")
    @mock.patch("clip_engine._run")
    @mock.patch("clip_engine.probe")
    def test_minus_91_blocks(self, mock_probe, mock_run, mock_sub_run):
        mock_probe.return_value = {"has_audio": True}
        mock_sub_run.return_value = SimpleNamespace(
            returncode=0,
            stdout="",
            stderr=self._stderr_for(max_v=" -91.0 dB", mean_v=" -95.0 dB"),
        )
        with self.assertRaises(ValueError):
            apply_loudnorm(self.video_path, "out.mp4")
        mock_run.assert_not_called()

    @mock.patch("clip_engine.subprocess.run")
    @mock.patch("clip_engine._run")
    @mock.patch("clip_engine.probe")
    def test_minus_inf_blocks(self, mock_probe, mock_run, mock_sub_run):
        mock_probe.return_value = {"has_audio": True}
        mock_sub_run.return_value = SimpleNamespace(
            returncode=0, stdout="", stderr=self._stderr_for(max_v=" -inf dB", mean_v=" -inf dB")
        )
        with self.assertRaises(ValueError):
            apply_loudnorm(self.video_path, "out.mp4")
        mock_run.assert_not_called()

    @mock.patch("clip_engine.subprocess.run")
    @mock.patch("clip_engine._run")
    @mock.patch("clip_engine.probe")
    def test_mean_missing_blocks(self, mock_probe, mock_run, mock_sub_run):
        mock_probe.return_value = {"has_audio": True}
        stderr = "[Parsed_volumedetect_0 @ 0x55] max_volume: -12.0 dB\n"
        mock_sub_run.return_value = SimpleNamespace(returncode=0, stdout="", stderr=stderr)
        with self.assertRaises(ValueError):
            apply_loudnorm(self.video_path, "out.mp4")
        mock_run.assert_not_called()

    @mock.patch("clip_engine.subprocess.run")
    @mock.patch("clip_engine._run")
    @mock.patch("clip_engine.probe")
    def test_max_missing_blocks(self, mock_probe, mock_run, mock_sub_run):
        mock_probe.return_value = {"has_audio": True}
        stderr = "[Parsed_volumedetect_0 @ 0x55] mean_volume: -25.0 dB\n"
        mock_sub_run.return_value = SimpleNamespace(returncode=0, stdout="", stderr=stderr)
        with self.assertRaises(ValueError):
            apply_loudnorm(self.video_path, "out.mp4")
        mock_run.assert_not_called()

    @mock.patch("clip_engine.subprocess.run")
    @mock.patch("clip_engine._run")
    @mock.patch("clip_engine.probe")
    def test_ffmpeg_returncode_nonzero_blocks(self, mock_probe, mock_run, mock_sub_run):
        mock_probe.return_value = {"has_audio": True}
        mock_sub_run.return_value = SimpleNamespace(returncode=1, stdout="", stderr=self._stderr_for())
        with self.assertRaises(ValueError):
            apply_loudnorm(self.video_path, "out.mp4")
        mock_run.assert_not_called()

    @mock.patch("clip_engine.subprocess.run")
    @mock.patch("clip_engine._run")
    @mock.patch("clip_engine.probe")
    def test_subprocess_raises_blocks(self, mock_probe, mock_run, mock_sub_run):
        mock_probe.return_value = {"has_audio": True}
        mock_sub_run.side_effect = RuntimeError("boom")
        with self.assertRaises(ValueError):
            apply_loudnorm(self.video_path, "out.mp4")
        mock_run.assert_not_called()

    @mock.patch("clip_engine.subprocess.run")
    @mock.patch("clip_engine._run")
    @mock.patch("clip_engine.probe")
    def test_stderr_none_blocks(self, mock_probe, mock_run, mock_sub_run):
        mock_probe.return_value = {"has_audio": True}
        mock_sub_run.return_value = SimpleNamespace(returncode=0, stdout="", stderr=None)
        with self.assertRaises(ValueError):
            apply_loudnorm(self.video_path, "out.mp4")
        mock_run.assert_not_called()

    @mock.patch("clip_engine.subprocess.run")
    @mock.patch("clip_engine._run")
    @mock.patch("clip_engine.probe")
    def test_has_audio_false_blocks(self, mock_probe, mock_run, mock_sub_run):
        mock_probe.return_value = {"has_audio": False}
        with self.assertRaises(ValueError):
            apply_loudnorm(self.video_path, "out.mp4")
        mock_run.assert_not_called()

    @mock.patch("clip_engine.subprocess.run")
    @mock.patch("clip_engine._run")
    @mock.patch("clip_engine.probe")
    def test_has_audio_int_1_blocks(self, mock_probe, mock_run, mock_sub_run):
        mock_probe.return_value = {"has_audio": 1}
        with self.assertRaises(ValueError):
            apply_loudnorm(self.video_path, "out.mp4")
        mock_run.assert_not_called()

    @mock.patch("clip_engine.subprocess.run")
    @mock.patch("clip_engine._run")
    @mock.patch("clip_engine.probe")
    def test_probe_raises_blocks(self, mock_probe, mock_run, mock_sub_run):
        mock_probe.side_effect = RuntimeError("ffprobe failed")
        with self.assertRaises(ValueError):
            apply_loudnorm(self.video_path, "out.mp4")
        mock_run.assert_not_called()

    @mock.patch("clip_engine.subprocess.run")
    @mock.patch("clip_engine._run")
    @mock.patch("clip_engine.probe")
    def test_probe_non_dict_blocks(self, mock_probe, mock_run, mock_sub_run):
        mock_probe.return_value = ["has_audio"]
        with self.assertRaises(ValueError):
            apply_loudnorm(self.video_path, "out.mp4")
        mock_run.assert_not_called()

    @mock.patch("clip_engine.subprocess.run")
    @mock.patch("clip_engine._run")
    @mock.patch("clip_engine.probe")
    def test_video_none_blocks(self, mock_probe, mock_run, mock_sub_run):
        with self.assertRaises(ValueError):
            apply_loudnorm(None, "out.mp4")
        mock_probe.assert_not_called()
        mock_run.assert_not_called()

    @mock.patch("clip_engine.subprocess.run")
    @mock.patch("clip_engine._run")
    @mock.patch("clip_engine.probe")
    def test_video_missing_blocks(self, mock_probe, mock_run, mock_sub_run):
        missing = os.path.join(self._tmpdir, "missing.mp4")
        with self.assertRaises(ValueError):
            apply_loudnorm(missing, "out.mp4")
        mock_probe.assert_not_called()
        mock_run.assert_not_called()

    @mock.patch("clip_engine.subprocess.run")
    @mock.patch("clip_engine._run")
    @mock.patch("clip_engine.probe")
    def test_zero_byte_blocks(self, mock_probe, mock_run, mock_sub_run):
        empty = self._make_empty_file()
        with self.assertRaises(ValueError):
            apply_loudnorm(empty, "out.mp4")
        mock_probe.assert_not_called()
        mock_run.assert_not_called()

    @mock.patch("clip_engine.subprocess.run")
    @mock.patch("clip_engine._run")
    @mock.patch("clip_engine.probe")
    def test_directory_blocks(self, mock_probe, mock_run, mock_sub_run):
        d = self._make_dir()
        with self.assertRaises(ValueError):
            apply_loudnorm(d, "out.mp4")
        mock_probe.assert_not_called()
        mock_run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
```