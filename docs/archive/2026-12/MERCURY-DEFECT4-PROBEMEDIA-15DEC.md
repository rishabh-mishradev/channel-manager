# Mercury Defect4 probe_media silence draft (15 Dec 03:50 IST)

- ChatGPT Phase 3 novelty-ledger atka (koi active task nahi, duplicate prompt nahi bheja). Mercury ko Defect4 ka bacha hissa diya: probe_media (video) silent-audio check, shared _volumedetect helper ke saath (18,312 token).
- Verify: helper+integration ka code sahi disha mein — max/mean keys shuruaat mein None, volumedetect sirf structural pass par, ffmpeg missing/returncode!=0/stderr-None fail-closed, -40.0 pass, -91/-inf silent fail. Muse ne code haath se copy par jod kar Mercury ke 7/7 test asal run mein PASS kiye (+ -inf aur stderr-None probe sahi).
- Chook: Mercury ka diff malformed hai (hunk count galat, `patch` line 52 par fail) — seedha apply nahi hoga, code haath se jodna padega. Dusri chook: probe_audio call-site 'purana block badlo' kaha, par asal probe_audio mein volumedetect abhi hai hi nahi (corrected4 draft apply nahi hua) — dono jagah helper pehli baar judega.
- Kuch apply/post nahi hua, posting taale band.

---
DRAFT PATCH — not applied.

```diff
diff --git a/pipeline/media_probe.py b/pipeline/media_probe.py
--- a/pipeline/media_probe.py
+++ b/pipeline/media_probe.py
@@ -8,6 +8,47 @@ import subprocess
 
 
+def _volumedetect(path):
+    """Return (max_db, mean_db, problem) from ffmpeg volumedetect.
+
+    Mirrors probe_audio's verified silence spec:
+    - ffmpeg missing, timeout, unparseable output, non-zero returncode,
+      or empty stderr -> fail-closed problem (no crash).
+    - max and mean parsed independently; missing/unparseable mean keeps max
+      but is fail-closed; max unparseable -> max=None and fail-closed.
+    - max < -40.0 dB -> silent problem; exactly -40.0 passes; -inf parses.
+    """
+    max_db = None
+    mean_db = None
+    if not shutil.which("ffmpeg"):
+        return max_db, mean_db, "ffmpeg nahi mila - loudness check fail"
+    try:
+        proc = subprocess.run(
+            ["ffmpeg", "-hide_banner", "-i", path, "-af",
+             "volumedetect", "-f", "null", "-"],
+            capture_output=True, text=True, timeout=60)
+    except (subprocess.SubprocessError, OSError) as e:
+        return max_db, mean_db, f"ffmpeg fail: {e}"
+    if proc.returncode != 0:
+        stderr_text = proc.stderr.strip() if proc.stderr else "no stderr"
+        return max_db, mean_db, (
+            f"volumedetect returncode {proc.returncode}: {stderr_text}")
+    if not proc.stderr:
+        return max_db, mean_db, "volumedetect stderr khali hai"
+    for line in proc.stderr.splitlines():
+        if "max_volume:" in line:
+            try:
+                max_db = float(
+                    line.split("max_volume:", 1)[1].strip().split()[0])
+            except (ValueError, IndexError):
+                max_db = None
+        elif "mean_volume:" in line:
+            try:
+                mean_db = float(
+                    line.split("mean_volume:", 1)[1].strip().split()[0])
+            except (ValueError, IndexError):
+                mean_db = None
+    if max_db is None:
+        return max_db, mean_db, "volumedetect max_volume parse nahi hui"
+    if mean_db is None:
+        return max_db, mean_db, "volumedetect mean_volume parse nahi hui"
+    if max_db < -40.0:
+        return max_db, mean_db, (
+            f"silent: max volume {max_db:.1f} dB hai, -40 dB se kam")
+    return max_db, mean_db, None
+
+
 def probe_media(path, width=1080, height=1920, min_duration=3,
                 max_duration=180):
@@ -26,6 +67,7 @@ def probe_media(path, width=1080, height=1920, min_duration=3,
     out = {"path": path, "ok": False, "problems": [], "duration": 0,
            "width": 0, "height": 0, "video_codec": "", "audio_codec": "",
            "pix_fmt": "", "fps": 0, "bytes": 0, "video_streams": 0,
-           "audio_streams": 0}
+           "audio_streams": 0, "max_volume_db": None,
+           "mean_volume_db": None}
@@ -106,6 +148,14 @@ def probe_media(path, width=1080, height=1920, min_duration=3,
     if not (min_duration <= out["duration"] <= max_duration):
         out["problems"].append(
             f"duration {out['duration']}s hai, "
             f"{min_duration}-{max_duration}s chahiye")
+    if not out["problems"]:
+        max_db, mean_db, volume_problem = _volumedetect(path)
+        out["max_volume_db"] = max_db
+        out["mean_volume_db"] = mean_db
+        if volume_problem:
+            out["problems"].append(volume_problem)
     out["ok"] = not out["problems"]
     return out
```

probe_audio call-site replacement (old duplicated volumedetect parsing block removed):

```diff
+    max_volume_db, mean_volume_db, volume_problem = _volumedetect(path)
+    out["max_volume_db"], out["mean_volume_db"] = max_volume_db, mean_volume_db
+    if volume_problem: out["problems"].append(volume_problem)
```

Runnable pytest tests for probe_media only:

```python
import json
import os
import shutil
import subprocess
import sys

import pytest

# Assumption: repo-root tests import pipeline modules like this.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import media_probe


class FakeRunResult:
    def __init__(self, returncode, stderr):
        self.returncode = returncode
        self.stderr = stderr


def ffprobe_json(width=1080, height=1920, fps="30/1", duration=15):
    data = {
        "format": {"duration": str(duration)},
        "streams": [
            {"codec_type": "video", "codec_name": "h264",
             "width": width, "height": height,
             "pix_fmt": "yuv420p", "avg_frame_rate": fps},
            {"codec_type": "audio", "codec_name": "aac"},
        ],
    }
    return json.dumps(data).encode()


def make_tool_which(ffmpeg=True):
    def _which(name):
        if name == "ffprobe":
            return "/usr/bin/ffprobe"
        if name == "ffmpeg":
            return "/usr/bin/ffmpeg" if ffmpeg else None
        return None
    return _which


@pytest.fixture
def media_file(tmp_path):
    p = tmp_path / "test.mp4"
    p.write_bytes(b"\0" * 15000)
    return str(p)


@pytest.fixture
def install_tools(monkeypatch):
    def _install(ffmpeg=True, run=None, check_output=None):
        monkeypatch.setattr(shutil, "which", make_tool_which(ffmpeg))
        if check_output is None:
            check_output = lambda cmd, **kw: ffprobe_json()
        monkeypatch.setattr(subprocess, "check_output", check_output)
        if run is not None:
            monkeypatch.setattr(subprocess, "run", run)
    return _install


def test_loud_passes(media_file, install_tools):
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        return FakeRunResult(0, "max_volume: -20.0 dB\nmean_volume: -35.0 dB\n")

    install_tools(run=run)
    r = media_probe.probe_media(media_file)
    assert r["ok"] is True
    assert r["max_volume_db"] == -20.0
    assert r["mean_volume_db"] == -35.0
    assert calls


def test_silent_fails(media_file, install_tools):
    def run(cmd, **kw):
        return FakeRunResult(0, "max_volume: -91.0 dB\nmean_volume: -95.0 dB\n")

    install_tools(run=run)
    r = media_probe.probe_media(media_file)
    assert r["ok"] is False
    assert r["max_volume_db"] == -91.0
    assert any("silent" in p for p in r["problems"])


def test_exact_minus_40_passes(media_file, install_tools):
    def run(cmd, **kw):
        return FakeRunResult(0, "max_volume: -40.0 dB\nmean_volume: -50.0 dB\n")

    install_tools(run=run)
    r = media_probe.probe_media(media_file)
    assert r["ok"] is True
    assert r["max_volume_db"] == -40.0


def test_ffmpeg_missing_fail_closed(media_file, install_tools):
    def run(cmd, **kw):
        raise AssertionError("volumedetect should not run")

    install_tools(ffmpeg=False, run=run)
    r = media_probe.probe_media(media_file)
    assert r["ok"] is False
    assert r["max_volume_db"] is None
    assert r["mean_volume_db"] is None
    assert any("ffmpeg" in p for p in r["problems"])


def test_returncode_nonzero_fail_closed(media_file, install_tools):
    def run(cmd, **kw):
        return FakeRunResult(1, "max_volume: -20.0 dB\nmean_volume: -30.0 dB\n")

    install_tools(run=run)
    r = media_probe.probe_media(media_file)
    assert r["ok"] is False
    assert r["max_volume_db"] is None
    assert r["mean_volume_db"] is None
    assert any("returncode" in p for p in r["problems"])


def test_structural_problem_skips_volumedetect(media_file, install_tools):
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        return FakeRunResult(0, "max_volume: -20.0 dB\nmean_volume: -30.0 dB\n")

    def bad_check_output(cmd, **kw):
        return ffprobe_json(width=640, height=480)

    install_tools(run=run, check_output=bad_check_output)
    r = media_probe.probe_media(media_file)
    assert r["ok"] is False
    assert r["max_volume_db"] is None
    assert r["mean_volume_db"] is None
    assert calls == []


def test_missing_file_keys_none(tmp_path):
    p = str(tmp_path / "missing.mp4")
    r = media_probe.probe_media(p)
    assert r["ok"] is False
    assert r["max_volume_db"] is None
    assert r["mean_volume_db"] is None
    assert any("file nahi mili" in x for x in r["problems"])
```

Risks / still needs applying manually:

- This is a draft only; it has not been applied.
- Apply the diff to `pipeline/media_probe.py`, then replace `probe_audio`'s old volumedetect parsing block with the 3-line call shown above. Confirm `probe_audio`’s initial `out` dict already contains `max_volume_db: None` and `mean_volume_db: None`.
- Run the existing 12 probe_audio tests plus these new probe_media tests.
- The helper assumes English ffmpeg stderr labels (`max_volume:` / `mean_volume:`). If any deployment uses localized stderr, consider wrapping the ffmpeg command in `LC_ALL=C`.
- Posting gates are untouched.