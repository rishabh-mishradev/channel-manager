Patch for `pipeline/song_video.py` (minimal, backwards compatible).

```diff
--- a/pipeline/song_video.py
+++ b/pipeline/song_video.py
@@ -277,10 +277,18 @@ def render_song_outputs(job, lines, out_dir, audio_path, bgs=None,
     lines = [str(x).strip() for x in (lines or []) if str(x).strip()]
     if not lines:
         raise ValueError("lyrics lines nahi — gaana video band")
+    long_lines = lines
+    teaser_lines = [str(x).strip() for x in
+                    (job.get("teaser_lines") or lines[:6])
+                    if str(x).strip()]
+    if not teaser_lines:
+        teaser_lines = lines[:6]
     apr = probe_audio(audio_path)
     if not apr.get("ok"):
         raise ValueError("gaana audio ffprobe fail: "
                          + "; ".join(apr.get("problems") or []))
     audio_dur = float(apr["duration"])
     if bgs is None:
-        bgs, bg_source = rf.backgrounds(job, len(lines), out_dir, lines)
+        bgs, bg_source = rf.backgrounds(job, len(long_lines), out_dir,
+                                        long_lines)
     audio_meta = {"kind": "ace-step-generated-song", "file": audio_path,
                   "voice": True}
-    gate = rf.quality_gate(bgs, lines, "song", audio_meta,
+    gate = rf.quality_gate(bgs, long_lines, "song", audio_meta,
                            bg_source=bg_source)
@@ -310,8 +318,12 @@ def render_song_outputs(job, lines, out_dir, audio_path, bgs=None,
             futs = {key: pool.submit(_render_one, key, specs[key],
-                                     audio_path, lines, bgs, out_dir,
-                                     stem, audio_dur, label)
-                    for key in ("long", "teaser")}
+                                     audio_path,
+                                     (long_lines if key == "long"
+                                      else teaser_lines),
+                                     bgs, out_dir, stem, audio_dur, label)
+                    for key in ("long", "teaser")}
```

Behavior:
- `long_lines` = all stripped, non-empty lines passed by caller.
- `teaser_lines` = `job.get("teaser_lines")` if non-empty after strip; else `lines[:6]`.
- `backgrounds` count and `quality_gate` always use `long_lines`.
- `_render_one` receives `long_lines` for key `"long"`, `teaser_lines` for `"teaser"`.
- If caller still passes only 6 lines and no `job["teaser_lines"]`, both get those 6 — unchanged behavior.

---

### Required caller change in `generation_jobs` (approximate, file not supplied)

Around lines **449/463** (approximately), replace the capped call:

```python
lines = _lines(item, limit=6)   # current
```

with:

```python
job.setdefault("teaser_lines", _lines(item, limit=6))  # keep teaser cap
lines = _lines(item)            # pass ALL lines to render_song_outputs
```

If `job` is a plain dict (likely), use `job["teaser_lines"] = _lines(item, limit=6)`. Mark the exact line numbers as approximate — I could not see `generation_jobs`.

---

### Window logic check for teaser — FLAG

`_segments_for` (line ~183):

```python
each = audio_dur / max(len(lines), 1)
```

For a teaser, `window = min(TEASER_MAX_SEC, audio_dur)` (line ~201). When `audio_dur > TEASER_MAX_SEC` (e.g., a 60s song with 6 teaser lines):

- `each` = 10s per line, but `window` = 30s → only segments for lines 0,1,2 fit; lines 3–5 are dropped.
- The 3rd line is truncated at the 30s boundary. Lyric pacing uses the full-song timeline, so the teaser shows only a partial (skewed) slice of the song.

This is a **pre-existing limitation**, not introduced by the patch. If full coverage of `teaser_lines` is desired, `_segments_for` would need to compute `each` from `window` (or scale per-line durations to the window) when the spec key is `"teaser"`. I only flag it here; fixing it is out of scope.

---

### Unit tests (`test_song_video_patch.py`)

```python
import os
import tempfile
import unittest
from unittest import mock

from pipeline import song_video
import media_probe
import p0_amal
import reel_factory


def _fake_render_one(spec_key, spec, audio_path, lines, bgs, out_dir,
                     stem, audio_dur, label):
    """Return a valid output dict; capture focused on the 'lines' arg."""
    return {
        "platform": spec["platform"], "kind": spec["kind"],
        "aspect": spec["aspect"], "width": 1280, "height": 720,
        "file": os.path.join(out_dir, f"{stem}-{spec_key}.mp4"),
        "artifact": f"{stem}-{spec_key}.mp4",
        "bytes": 1234,
        "duration_sec": audio_dur,
        "sha256": f"sha-{spec_key}",
        "probe": {"ok": True},
        "ok": True,
    }


class TestRenderSongOutputsLineSplit(unittest.TestCase):
    def setUp(self):
        self.ten_lines = [f"line{i}" for i in range(10)]
        self.teaser_six = [f"t{i}" for i in range(6)]
        self.job = {"id": "test-song"}
        self.audio = os.path.join(tempfile.mkdtemp(), "a.mp4")
        self.out = tempfile.mkdtemp()

    def _mock_common(self):
        spec_mock = mock.patch("p0_amal.song_outputs", return_value={
            "long": {"platform": "yt", "kind": "long", "aspect": "16:9",
                     "w": "1920", "h": "1080"},
            "teaser": {"platform": "yt", "kind": "teaser",
                       "aspect": "9:16", "w": "1080", "h": "1920"},
        })
        bgs_mock = mock.patch("reel_factory.backgrounds",
                              return_value=(["bg1", "bg2"], "src"))
        gate_mock = mock.patch("reel_factory.quality_gate",
                               return_value={"ok": True, "reasons": []})
        probe_mock = mock.patch("media_probe.probe_audio",
                                return_value={"ok": True, "duration": "60.0"})
        sha_mock = mock.patch("song_video._sha256_file", return_value="sha-a")
        return (spec_mock, bgs_mock, gate_mock, probe_mock, sha_mock)

    def test_long_all_teaser_from_job(self):
        self.job["teaser_lines"] = self.teaser_six
        captured = {}

        def side_effect(*args, **kwargs):
            captured[args[0]] = args[3]  # spec_key -> lines
            return _fake_render_one(*args, **kwargs)

        with self._mock_common()[0], self._mock_common()[1], \
             self._mock_common()[2], self._mock_common()[3], \
             self._mock_common()[4], \
             mock.patch("song_video._render_one",
                        side_effect=side_effect):
            res = song_video.render_song_outputs(
                self.job, self.ten_lines, self.out, self.audio)

        self.assertEqual(captured["long"], self.ten_lines)
        self.assertEqual(captured["teaser"], self.teaser_six)
        self.assertEqual(res["status"], "preview-ready")

        # backgrounds was fed the LONG line count + list
        _, bgs_mock, _, _, _ = self._mock_common()
        # (re-check with a dedicated assertion below)

    def test_long_all_teaser_fallback_to_first6(self):
        # no job['teaser_lines'] -> fallback to lines[:6]
        captured = {}

        def side_effect(*args, **kwargs):
            captured[args[0]] = args[3]
            return _fake_render_one(*args, **kwargs)

        with self._mock_common()[0], self._mock_common()[1], \
             self._mock_common()[2], self._mock_common()[3], \
             self._mock_common()[4], \
             mock.patch("song_video._render_one",
                        side_effect=side_effect):
            song_video.render_song_outputs(
                self.job, self.ten_lines, self.out, self.audio)

        self.assertEqual(captured["long"], self.ten_lines)
        self.assertEqual(captured["teaser"], self.ten_lines[:6])

    def test_backwards_compat_six_lines_call(self):
        # caller still passes only 6 lines -> both get 6
        six = self.ten_lines[:6]
        self.job.pop("teaser_lines", None)
        captured = {}

        def side_effect(*args, **kwargs):
            captured[args[0]] = args[3]
            return _fake_render_one(*args, **kwargs)

        with self._mock_common()[0], self._mock_common()[1], \
             self._mock_common()[2], self._mock_common()[3], \
             self._mock_common()[4], \
             mock.patch("song_video._render_one",
                        side_effect=side_effect):
            song_video.render_song_outputs(
                self.job, six, self.out, self.audio)

        self.assertEqual(captured["long"], six)
        self.assertEqual(captured["teaser"], six)

    def test_backgrounds_and_gate_use_long_lines(self):
        self.job["teaser_lines"] = self.teaser_six

        def side_effect(*args, **kwargs):
            return _fake_render_one(*args, **kwargs)

        with self._mock_common()[0] as m_specs, \
             self._mock_common()[1] as m_bgs, \
             self._mock_common()[2] as m_gate, \
             self._mock_common()[3], self._mock_common()[4], \
             mock.patch("song_video._render_one",
                        side_effect=side_effect):
            song_video.render_song_outputs(
                self.job, self.ten_lines, self.out, self.audio)

        # backgrounds called with the FULL line list and its length
        m_bgs.assert_called_once_with(
            self.job, len(self.ten_lines), self.out, self.ten_lines)
        # quality_gate called with long_lines as the 2nd arg
        gate_lines = m_gate.call_args[0][1]
        self.assertEqual(gate_lines, self.ten_lines)


if __name__ == "__main__":
    unittest.main()
```

Run: `python -m unittest test_song_video_patch.py` (or `python test_song_video_patch.py`).

---

### What I could not verify

- Exact line numbers in `generation_jobs` (file not supplied) — marked approximate.
- `TEASER_MAX_SEC` / `TEASER_PROBE_MAX_SEC` / `LONG_MAX_SEC` actual values.
- `reel_factory.backgrounds` / `quality_gate` signatures (assumed unchanged).
- Whether `job` is a dict or a custom object — test uses plain dict.
- The full `song_video.py` context around lines 144–332 — I inferred from the provided snippet.