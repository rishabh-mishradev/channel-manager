# Mercury Defect4 apply_loudnorm corrected (nan/inf) (15 Dec 05:35 IST)

Mercury 10,952 token. 05:30 wali ek chook par corrected round: max/mean_volume nan/inf token pass ho jata tha.

## Muse jaanch (asal exec)
- Diff pichle function se sirf finite-check block ka hai (self-contained, math import nahi chahiye — clip_engine mein math hai bhi nahi). Baaki vyavhaar frozen.
- Mercury 10/10 unittest asal clip_engine copy par jaisa aaya waisa PASS (loud, exact -40.0, -91, max nan/inf/-inf, mean nan/inf/-inf, garbage; har block par _run nahi chala).
- Muse extra probe: NaN/+inf/Infinity token aur mean Infinity sab BLOCK (_run nahi), -40.0/-39.9 PASS.
- Function+test draft apply-ready, asal pipeline mein apply abhi nahi hua. Kuch post nahi hua, posting taale band.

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

    # Self-contained finite check; no math import needed.
    for name, value in (("max_volume", max_volume), ("mean_volume", mean_volume)):
        try:
            is_finite = value == value and value != float('inf') and value != float('-inf')
        except Exception:
            is_finite = False
        if not is_finite:
            raise ValueError(f"{name} must be a finite number, got {value!r}")

    if max_volume < -40.0:
        raise ValueError(f"audio is too silent (max_volume {max_volume} dB < -40 dB)")

    _run(["ffmpeg", "-y", "-v", "error", "-i", video, "-c:v", "copy",
          "-af", loudnorm_filter(), "-c:a", "aac", "-b:a", "160k",
          "-ar", "48000", "-movflags", "+faststart", out_mp4])
    return out_mp4
```

```python
import os
import tempfile
import unittest
from unittest.mock import Mock, patch

from clip_engine import apply_loudnorm, loudnorm_filter


class FakeCompletedProcess:
    def __init__(self, stderr, returncode=0):
        self.stderr = stderr
        self.returncode = returncode


def volumedetect_stderr(max_volume="-12.0", mean_volume="-15.0"):
    line = "[Parsed_volumedetect_0 @ 0x55] {}: {} dB"
    return (
        line.format("max_volume", max_volume) + "\n" +
        line.format("mean_volume", mean_volume) + "\n"
    )


class ApplyLoudnormTests(unittest.TestCase):
    def setUp(self):
        fd, path = tempfile.mkstemp(suffix=".mp4")
        with os.fdopen(fd, "wb") as f:
            f.write(b"\x00\x00\x00\x18ftypmp42")
        self.video_path = path
        self.out_mp4 = path + ".out.mp4"
        self.addCleanup(os.remove, self.video_path)
        self.addCleanup(lambda: os.path.exists(self.out_mp4) and os.remove(self.out_mp4))

    def _run_loudnorm(self, stderr, probe_info=None, run_returncode=0):
        if probe_info is None:
            probe_info = {"has_audio": True}
        fake_run = Mock(return_value=FakeCompletedProcess(stderr, run_returncode))
        fake_probe = Mock(return_value=probe_info)
        fake__run = Mock()
        with patch("clip_engine.probe", fake_probe), \
             patch("clip_engine.subprocess.run", fake_run), \
             patch("clip_engine._run", fake__run):
            try:
                result = apply_loudnorm(self.video_path, self.out_mp4)
            except Exception as exc:
                return None, exc, fake_probe, fake_run, fake__run
        return result, None, fake_probe, fake_run, fake__run

    def _assert_blocked(self, stderr, pattern=None):
        _, exc, _, _, fake__run = self._run_loudnorm(stderr)
        self.assertIsInstance(exc, ValueError)
        if pattern is not None:
            self.assertRegex(str(exc), pattern)
        fake__run.assert_not_called()

    def test_loud_pass(self):
        stderr = volumedetect_stderr(-12.0, -15.0)
        result, exc, _, _, fake__run = self._run_loudnorm(stderr)
        self.assertIsNone(exc)
        self.assertEqual(result, self.out_mp4)
        fake__run.assert_called_once()
        expected_cmd = [
            "ffmpeg", "-y", "-v", "error", "-i", self.video_path,
            "-c:v", "copy", "-af", loudnorm_filter(), "-c:a", "aac",
            "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart",
            self.out_mp4,
        ]
        fake__run.assert_called_once_with(expected_cmd)

    def test_exact_minus_40_pass(self):
        stderr = volumedetect_stderr(-40.0, -50.0)
        result, exc, _, _, fake__run = self._run_loudnorm(stderr)
        self.assertIsNone(exc)
        self.assertEqual(result, self.out_mp4)
        fake__run.assert_called_once()

    def test_minus_91_block(self):
        stderr = volumedetect_stderr(-91.0, -95.0)
        self._assert_blocked(stderr, pattern="too silent")

    def test_max_nan_block(self):
        stderr = volumedetect_stderr("nan", "-20.0")
        self._assert_blocked(stderr, pattern="finite")

    def test_max_inf_block(self):
        stderr = volumedetect_stderr("inf", "-20.0")
        self._assert_blocked(stderr, pattern="finite")

    def test_max_minus_inf_block(self):
        stderr = volumedetect_stderr("-inf", "-20.0")
        self._assert_blocked(stderr, pattern="finite")

    def test_mean_nan_block(self):
        stderr = volumedetect_stderr("-12.0", "nan")
        self._assert_blocked(stderr, pattern="finite")

    def test_mean_inf_block(self):
        stderr = volumedetect_stderr("-12.0", "inf")
        self._assert_blocked(stderr, pattern="finite")

    def test_mean_minus_inf_block(self):
        stderr = volumedetect_stderr("-12.0", "-inf")
        self._assert_blocked(stderr, pattern="finite")

    def test_garbage_token_block(self):
        stderr = volumedetect_stderr("not_a_number", "-12.0")
        self._assert_blocked(stderr, pattern="could not parse")


if __name__ == "__main__":
    unittest.main()
```
