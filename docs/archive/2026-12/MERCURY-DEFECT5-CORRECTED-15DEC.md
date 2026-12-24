```diff
--- a/generation_jobs.py
+++ b/generation_jobs.py
@@ -459,9 +459,8 @@ def _run_job(item, out_dir, env):
         if song["generation_status"] != "done":
             return song          # gaana nahi toh song-reel bhi nahi
         audio_path = song["file"]
-        if not lines:
-            lines = _lines(item, limit=6)
+        lines = _lines(item, limit=None)  # full lines for long video
         # Gaana = DO alag MP4 (Gate 6): full 16:9 YouTube +
         # teaser 9:16 <=30s Instagram, dono ffprobe jaanch ke saath.
         # Ek 9:16 poora-gaana render purana raasta tha — woh na
--- a/song_video.py
+++ b/song_video.py
@@ -167,10 +167,12 @@ def _sha256_file(path):
     return sha.hexdigest()
 
 
-def _segments_for(lines, audio_dur, window_sec):
+def _segments_for(lines, audio_dur, window_sec, total_count=None):
     """(line_idx, duration) list window ke andar. Line ka hissa
     window se bahar ho toh kata hua hissa hi chalega."""
-    each = audio_dur / max(len(lines), 1)
+    # For teaser we need the true per-line duration based on the full song
+    # line count, not just the teaser lines passed in.
+    each = audio_dur / max(total_count or len(lines), 1)
     segs, acc = [], 0.0
     for i in range(len(lines)):
         start, end = i * each, (i + 1) * each
@@ -183,8 +185,9 @@ def _segments_for(lines, audio_dur, window_sec):
     return segs, round(acc, 3)
 
 
 def _render_one(spec_key, spec, audio_path, lines, bgs, out_dir, stem,
-                audio_dur, label):
+                audio_dur, label, total_count=None):
     w, h = int(spec["w"]), int(spec["h"])
     window = (min(TEASER_MAX_SEC, audio_dur) if spec_key == "teaser"
               else audio_dur)
-    segs, total = _segments_for(lines, audio_dur, window)
+    segs, total = _segments_for(lines, audio_dur, window, total_count)
     if not segs or total < 3:
         raise ValueError(f"{spec_key}: gaana bahut chhota "
                          f"({audio_dur}s) — MP4 nahi banega")
@@ -278,9 +281,9 @@ def render_song_outputs(job, lines, out_dir, audio_path, bgs=None,
     if not apr.get("ok"):
         raise ValueError("gaana audio ffprobe fail: "
                          + "; ".join(apr.get("problems") or []))
     audio_dur = float(apr["duration"])
+    full_lines = lines
+    teaser_lines = job.get("teaser_lines") or full_lines[:6]
     if bgs is None:
-        bgs, bg_source = rf.backgrounds(job, len(lines), out_dir, lines)
+        bgs, bg_source = rf.backgrounds(job, len(full_lines), out_dir, full_lines)
     audio_meta = {"kind": "ace-step-generated-song", "file": audio_path,
                   "voice": True}
-    gate = rf.quality_gate(bgs, lines, "song", audio_meta,
+    gate = rf.quality_gate(bgs, full_lines, "song", audio_meta,
                            bg_source=bg_source)
     stem = str(job.get("id") or "song")
     label = (f"{rf.CHANNEL_NAMES.get(job.get('channel'), 'SnapBakchod')}"
@@ -295,9 +298,9 @@ def render_song_outputs(job, lines, out_dir, audio_path, bgs=None,
         with ThreadPoolExecutor(max_workers=2) as pool:
             futs = {key: pool.submit(_render_one, key, specs[key],
-                                     audio_path, lines, bgs, out_dir,
-                                     stem, audio_dur, label)
+                                     audio_path,
+                                     full_lines if key == "long" else teaser_lines,
+                                     bgs, out_dir, stem, audio_dur, label,
+                                     total_count=len(full_lines) if key == "teaser" else None)
                     for key in ("long", "teaser")}
             outputs = {key: fut.result()
                        for key, fut in futs.items()}
--- a/test_defect5.py
+++ b/test_defect5.py
@@ -0,0 +1,76 @@
+import os
+import sys
+import unittest
+
+sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
+import generation_jobs
+import song_video
+
+
+class TestDefect5Lines(unittest.TestCase):
+    """Tests for the 6-line cap and teaser timing fix."""
+
+    def test_lines_default_limit_six(self):
+        # Default _lines() still caps at 6 (unchanged behaviour).
+        item = {"lines": [str(i) for i in range(1, 13)]}
+        self.assertEqual(len(generation_jobs._lines(item)), 6)
+
+    def test_lines_no_limit_full(self):
+        # Passing limit=None returns every line (needed for long video).
+        item = {"lines": [str(i) for i in range(1, 13)]}
+        self.assertEqual(len(generation_jobs._lines(item, limit=None)), 12)
+
+
+class TestDefect5Segmentation(unittest.TestCase):
+    """Check teaser segmentation uses the full song line count."""
+
+    def test_teaser_uses_full_count(self):
+        # 12 lines, 60s audio -> each line = 5s.
+        # Teaser window is 30s, so first 6 lines should appear with 5s each.
+        lines = [str(i) for i in range(1, 13)]
+        segs, total = song_video._segments_for(
+            lines, 60.0, 30.0, total_count=12
+        )
+        self.assertEqual(len(segs), 6)
+        self.assertEqual(segs[0], (0, 5.0))
+        self.assertEqual(segs[5], (5, 5.0))
+        self.assertAlmostEqual(total, 30.0)
+
+    def test_teaser_small_song_unchanged(self):
+        # For <=6 lines the total_count == len(lines), so old behaviour.
+        lines = [str(i) for i in range(1, 7)]  # 6 lines
+        segs, _ = song_video._segments_for(
+            lines, 30.0, 30.0, total_count=6
+        )
+        self.assertEqual(len(segs), 6)
+        self.assertEqual(segs[0], (0, 5.0))
+        self.assertEqual(segs[5], (5, 5.0))
+
+    def test_teaser_without_total_count_still_old(self):
+        # Backwards compatibility: no total_count means len(lines).
+        lines = [str(i) for i in range(1, 7)]  # 6 lines
+        segs, total = song_video._segments_for(lines, 30.0, 30.0)
+        self.assertEqual(len(segs), 6)
+        self.assertEqual(segs[0], (0, 5.0))
+        self.assertEqual(segs[5], (5, 5.0))
+        self.assertAlmostEqual(total, 30.0)
+
+    def test_teaser_with_total_count_shorter_lines(self):
+        # Even if only 6 lines are passed, total_count=12 gives 5s each.
+        lines = [str(i) for i in range(1, 7)]  # 6 teaser lines
+        segs, total = song_video._segments_for(
+            lines, 60.0, 30.0, total_count=12
+        )
+        self.assertEqual(len(segs), 6)
+        self.assertEqual(segs[0], (0, 5.0))
+        self.assertEqual(segs[5], (5, 5.0))
+        self.assertAlmostEqual(total, 30.0)
+
+
+if __name__ == "__main__":
+    unittest.main()
```

**Uncertainties / notes**:
- The patch changes `generation_jobs.py` to always call `_lines(item, limit=None)` for songs. If a song genuinely has more than 40 lines, the long video will display all of them; no explicit cap is added, matching the “full lines” requirement.
- `teaser_lines` defaults to `full_lines[:6]` unless `job["teaser_lines"]` exists. If the job has a `teaser_lines` key it is assumed to be a list of strings (already sanitized by `render_song_outputs`).
- Tests rely on `_segments_for` and `_lines`; they do not exercise the full `render_song_outputs` pipeline because mocking `p0_amal`, `reel_factory`, and ffprobe would be heavy. The segmentation tests directly verify the core timing fix.
- We did not add a test for the non-song path because the only change in `generation_jobs.py` is inside the `kind == "song"` branch; that branch is only entered when `kind` is `"song"`. The existing default `_lines(item)` limit of 6 remains for non-song paths.