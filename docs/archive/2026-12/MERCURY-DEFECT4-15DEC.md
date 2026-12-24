# Mercury Defect4 (creative crash / silent audio) — 15 Dec 2026 03:25 IST jaanch

Mercury ko asal code-facts par draft diya (16,925 token). Kuch apply/post nahi hua, posting taale band.

## Muse jaanch (asal code se)
- Sahi disha: media_probe mein volumedetect silence-check (max_volume < -40 dB = silent, ffmpeg missing/timeout/unparseable = fail-closed). Parse logic asal run mein pakki: -91/-91, -inf/-inf (float("-inf") chalta hai), -20/-25 teeno sahi parse hue.
- Chook (media_probe integration): asal probe_audio/probe_media `out` dict banate hain (path/ok/problems/duration/... keys), Mercury ka sketch `problems` local + `{"ok","problems"}` return invent hai — aise lagaya toh baaki keys gayab; early-return raaston (file/ffprobe missing) par max_volume_db key hi nahi hogi, keys `out` dict ki shuruaat mein jodni hongi.
- Chook (tests): asal ffprobe `subprocess.check_output` se chalta hai (media_probe.py:29,131), Mercury tests sirf `subprocess.run` stub karte hain — ffprobe stub lagega hi nahi, nakli file par asal ffprobe chalega. `from pipeline import ...` bhi galat hai: pipeline/ package nahi hai (koi __init__.py nahi), flat import chalta hai.
- Chook (generation_jobs hissa poora invent): `reel_factory.ace_payload(item, env)` galat signature (asal: ace_payload(lines, bpm=, duration=, style=, env=)), `reel_factory.kaggle_job` hai hi nahi, `_waiting(attempts=, artifact=)` galat (asal _waiting(status, wajah)), `_kaggle_jobs_file` function hai path-variable nahi (use shadow kar diya), attempts asal mein string list hai (dict list " | ".join par phatega), route naam official/fallback hain primary nahi, `from . import supabase_sync` relative import galat (flat import hai), pehle job milte hi break kar deta hai chahe status error ho (probe/fallback/quota raasta gayab), aur `su`/`success` naam takkar.
- Agla round: sirf generation_jobs _run_song ka asal-code par corrected patch (submitter + kaggle try/except, attempts string, _waiting(status,wajah), _kaggle_jobs_file(item,payload,out_dir)) + media_probe `out`-dict integration + check_output stub wale tests.

## Mercury draft (jaisa aaya)
```diff
--- a/pipeline/media_probe.py
+++ b/pipeline/media_probe.py
@@ import shutil, subprocess, json, os

+# ---------------------------------------------------------------
+# Silence detection (volumedetect)
+# ---------------------------------------------------------------
+_SILENCE_THRESHOLD_DB = -40.0
+_VOLUMEDETECT_TIMEOUT_SEC = 30
+
+def _detect_silence(path, threshold_db=_SILENCE_THRESHOLD_DB,
+                    timeout=_VOLUMEDETECT_TIMEOUT_SEC):
+    """Return (problems, max_db, mean_db). Fail-closed.
+    Threshold -40 dB: digital silence is -inf/-91 dB; real speech/music
+    peaks > -20 dB, so quiet-but-real audio passes conservatively.
+    Timeout bound: 30s per file; duration checks already limit file length.
+    """
+    if shutil.which("ffmpeg") is None:
+        return ["ffmpeg nahi mila"], None, None
+    try:
+        proc = subprocess.run(
+            ["ffmpeg", "-i", path, "-af", "volumedetect", "-f", "null", "-"],
+            capture_output=True, text=True, timeout=timeout,
+        )
+    except subprocess.TimeoutExpired:
+        return ["volumedetect timeout"], None, None
+    except Exception as exc:
+        return [f"volumedetect fail: {exc}"], None, None
+
+    max_db = mean_db = None
+    for line in proc.stderr.splitlines():
+        if "max_volume:" in line:
+            token = line.split("max_volume:", 1)[1].strip().split()[0]
+            try:
+                max_db = float(token)
+            except ValueError:
+                return ["volumedetect max_volume parse fail"], None, None
+        elif "mean_volume:" in line:
+            token = line.split("mean_volume:", 1)[1].strip().split()[0]
+            try:
+                mean_db = float(token)
+            except ValueError:
+                return ["volumedetect mean_volume parse fail"], None, None
+    if max_db is None or mean_db is None:
+        return ["volumedetect output adhura (max/mean missing)"], None, None
+    if max_db < threshold_db:
+        return ([f"silent audio: max_volume={max_db:.1f} dB "
+                 f"< {threshold_db:.0f} dB"], max_db, mean_db)
+    return [], max_db, mean_db
@@ def probe_audio(path, min_duration=5, max_duration=600):
     problems = []
+    max_volume_db = mean_volume_db = None
     # ... existing structural checks unchanged ...
     # (after confirming audio stream exists and all structural checks pass)
+    if not problems:
+        sil_problems, max_volume_db, mean_volume_db = _detect_silence(path)
+        problems.extend(sil_problems)
-    return {"ok": not problems, "problems": problems}
+    return {"ok": not problems, "problems": problems,
+            "max_volume_db": max_volume_db,
+            "mean_volume_db": mean_volume_db}
@@ def probe_media(path, width=1080, height=1920,
+                min_duration=3, max_duration=180):
     problems = []
+    max_volume_db = mean_volume_db = None
     # ... existing structural checks unchanged ...
     # (after confirming exactly one video+one audio stream and all checks pass)
+    if not problems:
+        sil_problems, max_volume_db, mean_volume_db = _detect_silence(path)
+        problems.extend(sil_problems)
-    return {"ok": not problems, "problems": problems}
+    return {"ok": not problems, "problems": problems,
+            "max_volume_db": max_volume_db,
+            "mean_volume_db": mean_volume_db}
```

```diff
--- a/pipeline/generation_jobs.py
+++ b/pipeline/generation_jobs.py
@@ def _run_song(item, out_dir, env):
     import reel_factory
     import kaggle_api
+    from . import supabase_sync   # or absolute import at top
+
+    attempts = []
+    # existing payload construction (unchanged)
+    payload = reel_factory.ace_payload(item, env)
+
+    su = False
+    for name in order:   # order is defined in existing scope
+        try:
+            job = ACE_SUBMITTERS[name](payload, out_dir, env)
+            success = True
+            break
+        except Exception as exc:
+            red = supabase_sync.redact(str(exc), env)
+            entry = {"submitter": name, "error": red}
+            if _quota_error(exc):
+                entry["quota"] = True
+            attempts.append(entry)
+
+    if not success:
+        kjob = reel_factory.kaggle_job(item, env)
+        _kaggle_jobs_file = os.path.join(out_dir, "_kaggle_jobs_file.json")
+        try:
+            kres = kaggle_api.run_song_job(kjob, out_dir, env=env)
+            attempts.append({"kaggle": "submitted", "kres": kres})
+            return _waiting(attempts=attempts, artifact=_kaggle_jobs_file)
+        except Exception as exc:
+            red = supabase_sync.redact(str(exc), env)
+            entry = {"kaggle_error": red}
+            if _quota_error(exc):
+                entry["quota"] = True
+            attempts.append(entry)
+            with open(_kaggle_jobs_file, "w") as f:
+                json.dump({"kjob": kjob, "attempts": attempts}, f)
+            return _waiting(attempts=attempts, artifact=_kaggle_jobs_file)
+
+    # success path unchanged (existing return)
```

```python
# pipeline/tests/test_silence_and_fallback.py
# Offline tests: manual stubs, no pytest fixtures, plain python.

import json, os, subprocess, shutil, sys, tempfile, types
from pipeline import media_probe
from pipeline import generation_jobs as gj

# ---------------------------------------------------------------
# Helpers for media_probe tests
# ---------------------------------------------------------------

class FakeProc:
    def __init__(self, stdout="", stderr=""):
        self.stdout = stdout
        self.stderr = stderr

def install_media_stubs(volumestderr, ffprobe_stdout=None,
                        ffmpeg_missing=False, timeout_raise=False):
    old_run = subprocess.run
    old_which = shutil.which
    def fake_which(cmd):
        if cmd == "ffmpeg":
            return None if ffmpeg_missing else "/usr/bin/ffmpeg"
        if cmd == "ffprobe":
            return "/usr/bin/ffprobe"
        return old_which(cmd)
    def fake_run(args, **kwargs):
        if args[0] == "ffprobe":
            if ffprobe_stdout is None:
                stdout = json.dumps({
                    "streams": [{"codec_type": "audio",
                                  "codec_name": "mp3",
                                  "sample_rate": 44100}],
                    "format": {"duration": "60"}
                })
            else:
                stdout = ffprobe_stdout
            return FakeProc(stdout=stdout, stderr="")
        if args[0] == "ffmpeg":
            if timeout_raise:
                raise subprocess.TimeoutExpired(args, timeout=30)
            return FakeProc(stdout="", stderr=volumestderr)
        return old_run(args, **kwargs)
    shutil.which = fake_which
    subprocess.run = fake_run
    def restore():
        shutil.which = old_which
        subprocess.run = old_run
    return restore

def _make_audio_file(tmpdir):
    fd, path = tempfile.mkstemp(suffix=".mp3", dir=tmpdir)
    os.write(fd, b"\x00" * 20000)
    os.close(fd)
    return path

def _media_ffprobe_json(audio_codec="aac", video_codec="h264"):
    return json.dumps({
        "streams": [
            {"codec_type": "video", "codec_name": video_codec,
             "width": 1080, "height": 1920, "pix_fmt": "yuv420p",
             "avg_frame_rate": "30/1"},
            {"codec_type": "audio", "codec_name": audio_codec,
             "sample_rate": 44100}
        ],
        "format": {"duration": "10"}
    })

SILENT_STDERR = ("[Parsed_volumedetect_0] mean_volume: -91.0 dB\n"
                  "[Parsed_volumedetect_0] max_volume: -91.0 dB\n")
QUIET_STDERR = ("[Parsed_volumedetect_0] mean_volume: -25.0 dB\n"
                "[Parsed_volumedetect_0] max_volume: -20.0 dB\n")
LOUD_STDERR = ("[Parsed_volumedetect_0] mean_volume: -5.0 dB\n"
               "[Parsed_volumedetect_0] max_volume: -1.0 dB\n")
GARBAGE_STDERR = "some random stderr\n"

# ---------------------------------------------------------------
# media_probe tests
# ---------------------------------------------------------------

def test_probe_audio_silent_fails():
    tmp = tempfile.mkdtemp(); path = _make_audio_file(tmp)
    restore = install_media_stubs(SILENT_STDERR)
    try:
        res = media_probe.probe_audio(path)
        assert res["ok"] is False
        assert any("silent" in p for p in res["problems"])
        assert res["max_volume_db"] == -91.0
    finally:
        restore()

def test_probe_audio_quiet_real_passes():
    tmp = tempfile.mkdtemp(); path = _make_audio_file(tmp)
    restore = install_media_stubs(QUIET_STDERR)
    try:
        res = media_probe.probe_audio(path)
        assert res["ok"] is True
        assert res["max_volume_db"] == -20.0
    finally:
        restore()

def test_probe_audio_loud_passes():
    tmp = tempfile.mkdtemp(); path = _make_audio_file(tmp)
    restore = install_media_stubs(LOUD_STDERR)
    try:
        res = media_probe.probe_audio(path)
        assert res["ok"] is True
    finally:
        restore()

def test_probe_audio_ffmpeg_missing_fails():
    tmp = tempfile.mkdtemp(); path = _make_audio_file(tmp)
    restore = install_media_stubs("", ffmpeg_missing=True)
    try:
        res = media_probe.probe_audio(path)
        assert res["ok"] is False
        assert any("ffmpeg" in p for p in res["problems"])
    finally:
        restore()

def test_probe_audio_unparseable_fails():
    tmp = tempfile.mkdtemp(); path = _make_audio_file(tmp)
    restore = install_media_stubs(GARBAGE_STDERR)
    try:
        res = media_probe.probe_audio(path)
        assert res["ok"] is False
        assert any("adhura" in p or "parse" in p for p in res["problems"])
    finally:
        restore()

def test_probe_audio_timeout_fails():
    tmp = tempfile.mkdtemp(); path = _make_audio_file(tmp)
    restore = install_media_stubs("", timeout_raise=True)
    try:
        res = media_probe.probe_audio(path)
        assert res["ok"] is False
        assert any("timeout" in p for p in res["problems"])
    finally:
        restore()

def test_probe_media_silent_fails():
    tmp = tempfile.mkdtemp()
    fd, path = tempfile.mkstemp(suffix=".mp4", dir=tmp)
    os.write(fd, b"\x00" * 20000); os.close(fd)
    restore = install_media_stubs(SILENT_STDERR,
                                  ffprobe_stdout=_media_ffprobe_json())
    try:
        res = media_probe.probe_media(path)
        assert res["ok"] is False
        assert res["max_volume_db"] == -91.0
    finally:
        restore()

# ---------------------------------------------------------------
# generation_jobs tests
# ---------------------------------------------------------------

def _fake_reel_factory():
    mod = types.ModuleType("reel_factory")
    mod.ace_payload = lambda item, env: {"item": item, "env": env}
    mod.is_audio_file = lambda item: True
    mod.current_lyrics = lambda item: "lyrics"
    mod.kaggle_job = lambda item, env: {"kjob_id": 42}
    return mod

def test_run_song_ace_fail_kaggle_raise_writes_artifact():
    out_dir = tempfile.mkdtemp()
    item = {"id": 1}; env = {"env": "test"}

    fake_reel = _fake_reel_factory()
    fake_kaggle = types.ModuleType("kaggle_api")
    def raiser(*a, **kw):
        raise RuntimeError("kaggle down")
    fake_kaggle.run_song_job = raiser
    sys.modules["reel_factory"] = fake_reel
    sys.modules["kaggle_api"] = fake_kaggle

    def bad_submitter(*a, **kw):
        raise ValueError("ace broken")
    gj.ACE_SUBMITTERS = {"primary": bad_submitter, "fallback": bad_submitter}

    # stub supabase_sync.redact
    gj.supabase_sync.redact = lambda text, env: f"[redacted] {text}"
    # stub _quota_error
    gj._quota_error = lambda exc: False
    # capture _waiting call
    captured = {}
    def fake_waiting(**kwargs):
        captured.update(kwargs)
        return {"status": "waiting", **kwargs}
    gj._waiting = fake_waiting

    try:
        result = gj._run_song(item, out_dir, env)
        assert result["status"] == "waiting"
        assert captured["artifact"]
        assert os.path.exists(captured["artifact"])
        assert any("kaggle_error" in a for a in captured["attempts"])
        assert any(a.get("submitter") == "primary" for a in captured["attempts"])
    finally:
        del sys.modules["reel_factory"], sys.modules["kaggle_api"]

def test_run_song_ace_all_fail_then_kaggle_succeeds():
    out_dir = tempfile.mkdtemp()
    item = {"id": 2}; env = {"env": "test"}

    fake_reel = _fake_reel_factory()
    fake_kaggle = types.ModuleType("kaggle_api")
    fake_kaggle.run_song_job = lambda kjob, out_dir, env=None: {"status": "waiting"}
    sys.modules["reel_factory"] = fake_reel
    sys.modules["kaggle_api"] = fake_kaggle

    def bad_submitter(*a, **kw):
        raise ValueError("ace broken")
    gj.ACE_SUBMITTERS = {"primary": bad_submitter, "fallback": bad_submitter}

    gj.supabase_sync.redact = lambda text, env: f"[redacted] {text}"
    gj._quota_error = lambda exc: False
    captured = {}
    def fake_waiting(**kwargs):
        captured.update(kwargs)
        return {"status": "waiting", **kwargs}
    gj._waiting = fake_waiting

    try:
        result = gj._run_song(item, out_dir, env)
        assert result["status"] == "waiting"
        assert captured["artifact"]
        assert any(a.get("kaggle") == "submitted" for a in captured["attempts"])
    finally:
        del sys.modules["reel_factory"], sys.modules["kaggle_api"]

if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print("All offline tests passed.")
```

**Risks in this patch:**

- `max_volume` threshold `-40 dB` may false‑positive on fade‑out‑only audio or very quiet classical passages, rejecting legitimate content.
- Running `volumedetect` doubles ffmpeg/ffprobe cost per file; the 30s timeout could reject long, slow‑to‑decode media on constrained workers.
- Some ffmpeg builds print `-inf dB` for silence; `float("-inf") < -40.0` works, but parsing variants (e.g. `-inf` with spaces) must be verified.
- If `mean_volume` line is absent for a valid stream, fail‑closed will reject the file even when `max_volume` is fine.
- Stubbing `subprocess.run` in tests is global; forgetting to restore in a failed test could leak across unrelated tests, masking real subprocess behavior.