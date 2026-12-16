# Mercury Defect4 clip_engine.concat_clips loud-block — 15 Dec 2026 04:35 IST jaanch

Mercury ko asal code-facts par draft diya (7,711 token). Kuch apply/post nahi hua, posting taale band.

## Muse jaanch (asal run)
- Draft ka tark sahi: diya gaya audio_path missing/directory/zero-byte/probe-raise/None/ok=False/problems non-list/non-string item — sab par render se pehle ValueError, _run nahi chalta; missing clip naam ke saath ValueError (pehle chup-chaap drop hota tha); audio_path None par -an barkarar; valid audio par 1:a mux barkarar.
- Mercury ke 11 unittest asal module copy par PASS — par ek test mein typo tha (`concatatips`), woh theek karke chalaya; bina theek kiye woh test fail hota.
- Chook 1: patch jaisa aaya waisa apply NAHI hota — hunk header galat hai (`@@ -41,33` jabki function ~238 line par hai, counts bhi mel nahi khate, `patch` unexpected-EOF deta hai). Function haath se jod kar jaancha; apply se pehle sahi diff banana hoga.
- Chook 2 (chhoti): `ok` ki jaanch `not probed.get("ok")` hai, `is not True` nahi — ok=1/"yes" pass ho jata hai, aur ok=True ke saath problems non-empty ho toh bhi mux chal jata hai (Muse extra probe mein pakka). Asal probe_audio hamesha asal bool + mel khaati problems deta hai, isliye vyavhaar mein jokhim kam, par spec se dheela hai.
- audio_path=123 (non-string) par bhi saaf ValueError aata hai, crash nahi.

## Mercury draft (jaisa aaya)
```diff
--- a/pipeline/clip_engine.py
+++ b/pipeline/clip_engine.py
@@ -41,33 +41,69 @@ def concat_clips(clips, out_mp4, audio_path=None):
-    clips = [c for c in clips or [] if c and os.path.isfile(c)]
-    if not clips:
-        raise ValueError("jodne ke liye ek bhi clip file nahi mili")
+    add_audio = False
+    if audio_path is not None and audio_path != "":
+        if not os.path.exists(audio_path) or not os.path.isfile(audio_path) or os.path.getsize(audio_path) == 0:
+            raise ValueError(f"audio file sahi nahi hai: {audio_path}")
+        from media_probe import probe_audio
+        try:
+            probed = probe_audio(audio_path)
+        except Exception as e:
+            raise ValueError(f"audio probe mein masla: {e}")
+        if not isinstance(probed, dict) or not probed.get("ok"):
+            problems = probed.get("problems") if isinstance(probed, dict) else []
+            if not isinstance(problems, list):
+                problems = [problems] if problems is not None else []
+            cleaned = []
+            for p in problems:
+                if isinstance(p, str):
+                    cleaned.append(p)
+                else:
+                    try:
+                        cleaned.append(str(p))
+                    except Exception:
+                        cleaned.append("<unprintable>")
+            reason = "; ".join(cleaned) if cleaned else "audio check fail hua"
+            raise ValueError(f"audio pasand nahi: {reason}")
+        add_audio = True
+    valid_clips = []
+    for c in clips or []:
+        if not c:
+            continue
+        if not os.path.isfile(c):
+            raise ValueError(f"clip file nahi mili: {c}")
+        valid_clips.append(c)
+    if not valid_clips:
+        raise ValueError("jodne ke liye ek bhi clip file nahi mili")
     with tempfile.TemporaryDirectory(prefix="concat-") as td:
         parts = []
-        for i, c in enumerate(clips):
+        for i, c in enumerate(valid_clips):
             dur = probe(c)["duration"] or 3.0
             parts.append(_segment(c, os.path.join(td, f"p{i}.mp4"), dur))
         lst = os.path.join(td, "list.txt")
         with open(lst, "w", encoding="utf-8") as f:
             for p in parts:
                 f.write(f"file '{p}'\n")
         cmd = ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
                "-i", lst]
-        if audio_path and os.path.isfile(audio_path):
+        if add_audio:
             cmd += ["-i", audio_path, "-map", "0:v", "-map", "1:a",
                     "-af", loudnorm_filter(), "-c:a", "aac", "-b:a", "160k",
                     "-ar", "48000", "-shortest"]
         else:
             cmd += ["-an"]
         cmd += ["-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                 "-movflags", "+faststart", out_mp4]
         _run(cmd)
     return out_mp4
```

```python
import importlib.util
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

MODULE_PATH = "pipeline/clip_engine.py"

def _load_module():
    # stub channel_formats to avoid import errors
    fake_channel = types.ModuleType("channel_formats")
    fake_channel.check_format = lambda *a, **k: True
    sys.modules["channel_formats"] = fake_channel

    spec = importlib.util.spec_from_file_location("clip_engine", MODULE_PATH)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["clip_engine"] = mod
    spec.loader.exec_module(mod)
    return mod

class TestConcatClips(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)

        # sample clip files
        self.clip1 = os.path.join(self.tmpdir.name, "clip1.mp4")
        self.clip2 = os.path.join(self.tmpdir.name, "clip2.mp4")
        for path in (self.clip1, self.clip2):
            with open(path, "wb") as f:
                f.write(b"dummy video bytes")

        # sample audio file
        self.valid_audio = os.path.join(self.tmpdir.name, "audio.m4a")
        with open(self.valid_audio, "wb") as f:
            f.write(b"dummy audio bytes")

        # zero-byte audio
        self.zero_audio = os.path.join(self.tmpdir.name, "zero.m4a")
        with open(self.zero_audio, "wb") as f:
            pass

        # directory path
        self.dir_audio = os.path.join(self.tmpdir.name, "audio_dir")
        os.mkdir(self.dir_audio)

        self.module = _load_module()

        # stubs
        self.module.probe = mock.Mock(return_value={"duration": 2.0})
        self.module._segment = mock.Mock(side_effect=lambda src, out, sec: out)
        self.module._run = mock.Mock()

        # media_probe stub
        fake_media = types.ModuleType("media_probe")
        self.probe_audio = mock.Mock(return_value={"ok": True})
        fake_media.probe_audio = self.probe_audio
        sys.modules["media_probe"] = fake_media

    def test_missing_audio(self):
        with self.assertRaises(ValueError) as ctx:
            self.module.concatatips([self.clip1], "out.mp4", audio_path="/nonexistent/a.m4a")
        self.assertIn("audio file sahi nahi hai", str(ctx.exception))
        self.module._run.assert_not_called()

    def test_directory_audio(self):
        with self.assertRaises(ValueError) as ctx:
            self.module.concat_clips([self.clip1], "out.mp4", audio_path=self.dir_audio)
        self.assertIn("audio file sahi nahi hai", str(ctx.exception))
        self.module._run.assert_not_called()

    def test_zero_byte_audio(self):
        with self.assertRaises(ValueError) as ctx:
            self.module.concat_clips([self.clip1], "out.mp4", audio_path=self.zero_audio)
        self.assertIn("audio file sahi nahi hai", str(ctx.exception))
        self.module._run.assert_not_called()

    def test_probe_raises(self):
        self.probe_audio.side_effect = RuntimeError("boom")
        with self.assertRaises(ValueError) as ctx:
            self.module.concat_clips([self.clip1], "out.mp4", audio_path=self.valid_audio)
        self.assertIn("audio probe mein masla", str(ctx.exception))
        self.module._run.assert_not_called()

    def test_probe_none(self):
        self.probe_audio.return_value = None
        with self.assertRaises(ValueError) as ctx:
            self.module.concat_clips([self.clip1], "out.mp4", audio_path=self.valid_audio)
        self.assertIn("audio pasand nahi", str(ctx.exception))
        self.module._run.assert_not_called()

    def test_probe_ok_false(self):
        self.probe_audio.return_value = {"ok": False, "problems": ["too quiet"]}
        with self.assertRaises(ValueError) as ctx:
            self.module.concat_clips([self.clip1], "out.mp4", audio_path=self.valid_audio)
        self.assertIn("too quiet", str(ctx.exception))
        self.module._run.assert_not_called()

    def test_problems_non_list(self):
        self.probe_audio.return_value = {"ok": False, "problems": "bad"}
        with self.assertRaises(ValueError) as ctx:
            self.module.concat_clips([self.clip1], "out.mp4", audio_path=self.valid_audio)
        self.assertIn("bad", str(ctx.exception))
        self.module._run.assert_not_called()

    def test_problems_non_string_item(self):
        self.probe_audio.return_value = {"ok": False, "problems": [123]}
        with self.assertRaises(ValueError) as ctx:
            self.module.concat_clips([self.clip1], "out.mp4", audio_path=self.valid_audio)
        self.assertIn("123", str(ctx.exception))
        self.module._run.assert_not_called()

    def test_missing_clip(self):
        missing = os.path.join(self.tmpdir.name, "missing.mp4")
        with self.assertRaises(ValueError) as ctx:
            self.module.concat_clips([self.clip1, missing], "out.mp4", audio_path=self.valid_audio)
        self.assertIn(missing, str(ctx.exception))
        self.module._run.assert_not_called()
        self.module._segment.assert_not_called()

    def test_no_audio_still_an(self):
        self.module.concat_clips([self.clip1], "out.mp4", audio_path=None)
        self.module._run.assert_called_once()
        call = self.module._run.call_args[0][0]
        self.assertIn("-an", call)
        self.assertNotIn("-map", call)

    def test_valid_audio_mux_maps_1a(self):
        self.module.concat_clips([self.clip1], "out.mp4", audio_path=self.valid_audio)
        self.module._run.assert_called_once()
        call = self.module._run.call_args[0][0]
        self.assertIn("-map", call)
        self.assertIn("1:a", call)

if __name__ == "__main__":
    unittest.main()
```