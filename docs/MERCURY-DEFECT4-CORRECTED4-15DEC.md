```python
import re

def probe_audio(path, min_duration=5, max_duration=600):
    """ACE gaana acceptance: asal audio stream, duration, codec.
    File naam/size par pass nahi — ffprobe saboot chahiye."""
    out = {"path": path, "ok": False, "problems": [], "duration": 0,
           "audio_codec": "", "sample_rate": 0, "bytes": 0,
           "max_volume_db": None, "mean_volume_db": None}
    if not path or not os.path.isfile(path):
        out["problems"].append(f"audio file nahi mili: {path}")
        return out
    out["bytes"] = os.path.getsize(path)
    if out["bytes"] <= 10_000:
        out["problems"].append(f"audio bahut chhota: {out['bytes']} bytes")
    if not shutil.which("ffprobe"):
        out["problems"].append("ffprobe nahi mila — saboot bina pass nahi")
        return out
    try:
        raw = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_format", "-show_streams",
             "-of", "json", path], timeout=60)
        data = json.loads(raw)
    except Exception as e:
        out["problems"].append(f"ffprobe fail: {e}")
        return out
    fmt = data.get("format") or {}
    try:
        out["duration"] = float(fmt.get("duration") or 0)
    except (TypeError, ValueError):
        out["duration"] = 0
    audio = next((s for s in data.get("streams") or []
                  if s.get("codec_type") == "audio"), None)
    if not audio:
        out["problems"].append("audio stream nahi hai — gaana nahi hai")
    else:
        out["audio_codec"] = str(audio.get("codec_name") or "")
        try:
            out["sample_rate"] = int(audio.get("sample_rate") or 0)
        except (TypeError, ValueError):
            out["sample_rate"] = 0
        if out["audio_codec"] not in ("mp3", "aac", "opus", "vorbis",
                                       "flac", "pcm_s16le"):
            out["problems"].append(
                f"audio codec {out['audio_codec']!r} ajeeb hai")
        if out["sample_rate"] < 16000:
            out["problems"].append(
                f"sample rate {out['sample_rate']} kam hai")
    if not (min_duration <= out["duration"] <= max_duration):
        out["problems"].append(
            f"duration {out['duration']}s hai, "
            f"{min_duration}-{max_duration}s chahiye")

    # Silence check — fail-closed if not conclusive.
    if not out["problems"]:
        if not shutil.which("ffmpeg"):
            out["problems"].append("ffmpeg nahi mila — silence check fail")
        else:
            try:
                res = subprocess.run(
                    ["ffmpeg", "-i", path, "-af", "volumedetect",
                     "-f", "null", "-"],
                    capture_output=True, text=True, timeout=120)
            except Exception as e:
                out["problems"].append(f"ffmpeg volumedetect fail: {e}")
            else:
                if res.returncode != 0:
                    out["problems"].append(
                        f"ffmpeg exit {res.returncode} — silence check fail")
                else:
                    stderr = res.stderr or ""
                    max_match = re.search(r"max_volume:\s+([^\s]+)\s+dB",
                                          stderr)
                    if not max_match:
                        out["problems"].append(
                            "volumedetect output me max_volume nahi mila")
                    else:
                        max_txt = max_match.group(1)
                        try:
                            max_v = (float("-inf") if max_txt == "-inf"
                                     else float(max_txt))
                        except ValueError:
                            out["problems"].append(
                                "volumedetect max_volume parse nahi hua")
                        else:
                            out["max_volume_db"] = max_v
                            mean_match = re.search(
                                r"mean_volume:\s+([^\s]+)\s+dB", stderr)
                            if not mean_match:
                                out["problems"].append(
                                    "mean_volume line nahi mili")
                            else:
                                mean_txt = mean_match.group(1)
                                try:
                                    mean_v = (
                                        float("-inf") if mean_txt == "-inf"
                                        else float(mean_txt))
                                except ValueError:
                                    out["problems"].append(
                                        "mean_volume parse nahi hua")
                                    # mean_volume_db remains None (default)
                                else:
                                    out["mean_volume_db"] = mean_v
                            if max_v < -40:
                                out["problems"].append(
                                    f"audio khaamosh hai (max {max_v} dB)")

    out["ok"] = not out["problems"]
    return out
```

```python
import os
import sys
import json
import subprocess
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import media_probe

VALID_JSON = json.dumps({
    "format": {"duration": "60.0"},
    "streams": [{
        "codec_type": "audio",
        "codec_name": "mp3",
        "sample_rate": "44100",
    }],
}).encode()

def loud_stderr():
    return "max_volume: -3.0 dB\nmean_volume: -18.0 dB\n"

def silent_stderr():
    return "max_volume: -91.0 dB\nmean_volume: -95.0 dB\n"

class ProbeAudioSilenceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(delete=False)
        self.tmp.write(b"0" * 10001)
        self.tmp.close()
        self.path = self.tmp.name

    def tearDown(self):
        os.unlink(self.path)

    def _which_fake(self, cmd):
        if cmd == "ffprobe":
            return "/usr/bin/ffprobe"
        if cmd == "ffmpeg":
            return "/usr/bin/ffmpeg"
        return None

    def test_loud_audio_passes(self):
        with mock.patch.object(media_probe.shutil, "which",
                               side_effect=self._which_fake), \
             mock.patch.object(media_probe.subprocess, "check_output",
                               return_value=VALID_JSON), \
             mock.patch.object(media_probe.subprocess, "run",
                               return_value=mock.MagicMock(
                                   stderr=loud_stderr(), returncode=0)):
            out = media_probe.probe_audio(self.path)
            self.assertTrue(out["ok"])
            self.assertEqual(out["max_volume_db"], -3.0)
            self.assertEqual(out["mean_volume_db"], -18.0)
            self.assertEqual(out["problems"], [])

    def test_silent_fails(self):
        with mock.patch.object(media_probe.shutil, "which",
                               side_effect=self._which_fake), \
             mock.patch.object(media_probe.subprocess, "check_output",
                               return_value=VALID_JSON), \
             mock.patch.object(media_probe.subprocess, "run",
                               return_value=mock.MagicMock(
                                   stderr=silent_stderr(), returncode=0)):
            out = media_probe.probe_audio(self.path)
            self.assertFalse(out["ok"])
            self.assertEqual(out["max_volume_db"], -91.0)
            self.assertTrue(any("khaamosh" in p for p in out["problems"]))

    def test_negative_inf_fails(self):
        stderr = "max_volume: -inf dB\nmean_volume: -inf dB\n"
        with mock.patch.object(media_probe.shutil, "which",
                               side_effect=self._which_fake), \
             mock.patch.object(media_probe.subprocess, "check_output",
                               return_value=VALID_JSON), \
             mock.patch.object(media_probe.subprocess, "run",
                               return_value=mock.MagicMock(
                                   stderr=stderr, returncode=0)):
            out = media_probe.probe_audio(self.path)
            self.assertFalse(out["ok"])
            self.assertEqual(out["max_volume_db"], float("-inf"))
            self.assertTrue(any("khaamosh" in p for p in out["problems"]))

    def test_ffmpeg_missing_fails_closed(self):
        def which_fake_no_ffmpeg(cmd):
            if cmd == "ffprobe":
                return "/usr/bin/ffprobe"
            return None
        with mock.patch.object(media_probe.shutil, "which",
                               side_effect=which_fake_no_ffmpeg), \
             mock.patch.object(media_probe.subprocess, "check_output",
                               return_value=VALID_JSON), \
             mock.patch.object(media_probe.subprocess, "run") as mock_run:
            out = media_probe.probe_audio(self.path)
            self.assertFalse(out["ok"])
            self.assertTrue(any("ffmpeg" in p for p in out["problems"]))
            mock_run.assert_not_called()

    def test_volumedetect_timeout_fails_closed(self):
        with mock.patch.object(media_probe.shutil, "which",
                               side_effect=self._which_fake), \
             mock.patch.object(media_probe.subprocess, "check_output",
                               return_value=VALID_JSON), \
             mock.patch.object(media_probe.subprocess, "run",
                               side_effect=subprocess.TimeoutExpired(
                                   "cmd", 120)):
            out = media_probe.probe_audio(self.path)
            self.assertFalse(out["ok"])
            self.assertTrue(any("fail" in p or "timeout" in p
                                for p in out["problems"]))

    def test_unparseable_stderr_fails_closed(self):
        with mock.patch.object(media_probe.shutil, "which",
                               side_effect=self._which_fake), \
             mock.patch.object(media_probe.subprocess, "check_output",
                               return_value=VALID_JSON), \
             mock.patch.object(media_probe.subprocess, "run",
                               return_value=mock.MagicMock(
                                   stderr="no volume lines here",
                                   returncode=0)):
            out = media_probe.probe_audio(self.path)
            self.assertFalse(out["ok"])
            self.assertTrue(any("max_volume" in p for p in out["problems"]))

    def test_missing_file_early_return_has_keys(self):
        out = media_probe.probe_audio("/nonexistent/file.mp3")
        self.assertFalse(out["ok"])
        self.assertIsNone(out["max_volume_db"])
        self.assertIsNone(out["mean_volume_db"])

    def test_ffmpeg_returncode_nonzero_fails_closed(self):
        with mock.patch.object(media_probe.shutil, "which",
                               side_effect=self._which_fake), \
             mock.patch.object(media_probe.subprocess, "check_output",
                               return_value=VALID_JSON), \
             mock.patch.object(media_probe.subprocess, "run",
                               return_value=mock.MagicMock(
                                   stderr=loud_stderr(), returncode=1)):
            out = media_probe.probe_audio(self.path)
            self.assertFalse(out["ok"])
            self.assertTrue(any("exit" in p for p in out["problems"]))
            self.assertIsNone(out["max_volume_db"])
            self.assertIsNone(out["mean_volume_db"])

    def test_stderr_none_no_crash_fails_closed(self):
        with mock.patch.object(media_probe.shutil, "which",
                               side_effect=self._which_fake), \
             mock.patch.object(media_probe.subprocess, "check_output",
                               return_value=VALID_JSON), \
             mock.patch.object(media_probe.subprocess, "run",
                               return_value=mock.MagicMock(
                                   stderr=None, returncode=0)):
            out = media_probe.probe_audio(self.path)
            self.assertFalse(out["ok"])
            self.assertTrue(any("max_volume" in p for p in out["problems"]))
            self.assertIsNone(out["max_volume_db"])
            self.assertIsNone(out["mean_volume_db"])

    def test_mean_parse_failure(self):
        stderr = "max_volume: -3.0 dB\nmean_volume: abc dB\n"
        with mock.patch.object(media_probe.shutil, "which",
                               side_effect=self._which_fake), \
             mock.patch.object(media_probe.subprocess, "check_output",
                               return_value=VALID_JSON), \
             mock.patch.object(media_probe.subprocess, "run",
                               return_value=mock.MagicMock(
                                   stderr=stderr, returncode=0)):
            out = media_probe.probe_audio(self.path)
            self.assertFalse(out["ok"])
            self.assertEqual(out["max_volume_db"], -3.0)
            self.assertIsNone(out["mean_volume_db"])
            self.assertTrue(any("mean_volume" in p for p in out["problems"]))

    def test_mean_line_missing(self):
        stderr = "max_volume: -3.0 dB\n"
        with mock.patch.object(media_probe.shutil, "which",
                               side_effect=self._which_fake), \
             mock.patch.object(media_probe.subprocess, "check_output",
                               return_value=VALID_JSON), \
             mock.patch.object(media_probe.subprocess, "run",
                               return_value=mock.MagicMock(
                                   stderr=stderr, returncode=0)):
            out = media_probe.probe_audio(self.path)
            self.assertFalse(out["ok"])
            self.assertEqual(out["max_volume_db"], -3.0)
            self.assertIsNone(out["mean_volume_db"])
            self.assertTrue(any("mean_volume" in p for p in out["problems"]))

    def test_max_parse_failure(self):
        stderr = "max_volume: abc dB\nmean_volume: -18.0 dB\n"
        with mock.patch.object(media_probe.shutil, "which",
                               side_effect=self._which_fake), \
             mock.patch.object(media_probe.subprocess, "check_output",
                               return_value=VALID_JSON), \
             mock.patch.object(media_probe.subprocess, "run",
                               return_value=mock.MagicMock(
                                   stderr=stderr, returncode=0)):
            out = media_probe.probe_audio(self.path)
            self.assertFalse(out["ok"])
            self.assertIsNone(out["max_volume_db"])
            self.assertIsNone(out["mean_volume_db"])
            self.assertTrue(any("max_volume" in p for p in out["problems"]))

if __name__ == "__main__":
    unittest.main()
```

Fixed separate parsing for max/mean volume, added fail-closed errors for missing mean line and parse failures, keeping max_volume_db intact on mean failure and None on max failure. Added three tests covering these cases while preserving all existing behavior.