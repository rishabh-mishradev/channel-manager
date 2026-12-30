import hashlib
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tempfile
import unittest
from unittest.mock import patch

import song_derivative_verify as sdv


class TestSongDerivativeHardening(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.audio_path = os.path.join(self.tempdir.name, "audio.mp3")
        self.long_path = os.path.join(self.tempdir.name, "long.mp4")
        self.teaser_path = os.path.join(self.tempdir.name, "teaser.mp4")
        # Create non-empty files with distinct content to avoid sha256 collisions
        with open(self.audio_path, "wb") as f:
            f.write(b"audio content")
        with open(self.long_path, "wb") as f:
            f.write(b"long content")
        with open(self.teaser_path, "wb") as f:
            f.write(b"teaser content")

    def _sha(self, path):
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()

    def _make_render(self, **overrides):
        base = {
            "status": "preview-ready",
            "outputs": {
                "long": {"file": self.long_path, "sha256": self._sha(self.long_path)},
                "teaser": {"file": self.teaser_path, "sha256": self._sha(self.teaser_path)},
            },
            "audio_sha256": self._sha(self.audio_path),
            "audio_duration_sec": 10.0,
        }
        base.update(overrides)
        return base

    def _fake_probe(self, **kwargs):
        def probe(path, width, height, min_duration, max_duration):
            return {
                "ok": True,
                "width": width,
                "height": height,
                "audio_streams": 1,
                "max_volume_db": -10.0,
                "duration": 10.0,
                "problems": [],
            }
        return probe

    def _run(self, render, **kwargs):
        # Pop audio_path and song_master_id from kwargs to avoid duplicates
        audio_path = kwargs.pop('audio_path', self.audio_path)
        song_master_id = kwargs.pop('song_master_id', 'SM-1')
        with patch.object(sdv, "_load_probe", return_value=self._fake_probe()):
            return sdv.verify_song_derivatives(render, audio_path=audio_path,
                                               song_master_id=song_master_id, **kwargs)

    def test_non_dict_render(self):
        result = self._run("not a dict")
        self.assertEqual(result["status"], "HOLD")
        self.assertIn("render_result must be a dict", result["problems"])

    def test_missing_outputs(self):
        render = self._make_render(outputs={})
        result = self._run(render)
        self.assertEqual(result["status"], "HOLD")
        self.assertIn("render_result outputs missing", result["problems"])

    def test_bad_audio_path(self):
        result = self._run(self._make_render(), audio_path="/nonexistent")
        self.assertEqual(result["status"], "HOLD")
        self.assertIn("audio_path is not a file", result["problems"])

    def test_empty_audio_file(self):
        with open(self.audio_path, "wb") as f:
            pass
        result = self._run(self._make_render())
        self.assertEqual(result["status"], "HOLD")
        self.assertIn("audio_path is empty", result["problems"])

    def test_whitespace_song_master_id(self):
        result = self._run(self._make_render(), song_master_id="   ")
        self.assertEqual(result["status"], "HOLD")
        self.assertIn("song_master_id must be a non-empty string", result["problems"])

    def test_probe_unavailable(self):
        with patch.object(sdv, "_load_probe", return_value=None):
            result = sdv.verify_song_derivatives(self._make_render(),
                                                  audio_path=self.audio_path,
                                                  song_master_id="SM-1")
        self.assertEqual(result["status"], "HOLD")
        self.assertIn("media_probe unavailable", result["problems"])

    def test_probe_raises(self):
        def bad_probe(*args, **kwargs):
            raise RuntimeError("boom")
        with patch.object(sdv, "_load_probe", return_value=bad_probe):
            result = sdv.verify_song_derivatives(self._make_render(),
                                                  audio_path=self.audio_path,
                                                  song_master_id="SM-1")
        self.assertTrue(any("long re-probe raised" in x for x in result["problems"]))
        self.assertIsNone(result["long"])

    def test_probe_non_dict(self):
        def bad_probe(*args, **kwargs):
            return "not dict"
        with patch.object(sdv, "_load_probe", return_value=bad_probe):
            result = sdv.verify_song_derivatives(self._make_render(),
                                                  audio_path=self.audio_path,
                                                  song_master_id="SM-1")
        self.assertIn("long re-probe returned non-dict", result["problems"])

    def test_probe_ok_false(self):
        def bad_probe(*args, **kwargs):
            return {"ok": False, "problems": ["x"]}
        with patch.object(sdv, "_load_probe", return_value=bad_probe):
            result = sdv.verify_song_derivatives(self._make_render(),
                                                  audio_path=self.audio_path,
                                                  song_master_id="SM-1")
        self.assertIn("long re-probe failed: x", result["problems"])

    def test_wrong_dimensions(self):
        def bad_probe(path, width, height, min_duration, max_duration):
            return {"ok": True, "width": width + 1, "height": height,
                    "audio_streams": 1, "max_volume_db": -10.0,
                    "duration": 10.0}
        with patch.object(sdv, "_load_probe", return_value=bad_probe):
            result = sdv.verify_song_derivatives(self._make_render(),
                                                  audio_path=self.audio_path,
                                                  song_master_id="SM-1")
        self.assertIn("long wrong dimensions", result["problems"])

    def test_invalid_audio_streams(self):
        def bad_probe(path, width, height, min_duration, max_duration):
            return {"ok": True, "width": width, "height": height,
                    "audio_streams": "1", "max_volume_db": -10.0,
                    "duration": 10.0}
        with patch.object(sdv, "_load_probe", return_value=bad_probe):
            result = sdv.verify_song_derivatives(self._make_render(),
                                                  audio_path=self.audio_path,
                                                  song_master_id="SM-1")
        self.assertIn("long missing audio stream", result["problems"])

    def test_invalid_peak(self):
        def bad_probe(path, width, height, min_duration, max_duration):
            return {"ok": True, "width": width, "height": height,
                    "audio_streams": 1, "max_volume_db": "bad",
                    "duration": 10.0}
        with patch.object(sdv, "_load_probe", return_value=bad_probe):
            result = sdv.verify_song_derivatives(self._make_render(),
                                                  audio_path=self.audio_path,
                                                  song_master_id="SM-1")
        self.assertIn("long loudness out of range", result["problems"])

    def test_peak_above_zero(self):
        def bad_probe(path, width, height, min_duration, max_duration):
            return {"ok": True, "width": width, "height": height,
                    "audio_streams": 1, "max_volume_db": 1.0,
                    "duration": 10.0}
        with patch.object(sdv, "_load_probe", return_value=bad_probe):
            result = sdv.verify_song_derivatives(self._make_render(),
                                                  audio_path=self.audio_path,
                                                  song_master_id="SM-1")
        self.assertIn("long loudness out of range", result["problems"])

    def test_invalid_duration(self):
        def bad_probe(path, width, height, min_duration, max_duration):
            return {"ok": True, "width": width, "height": height,
                    "audio_streams": 1, "max_volume_db": -10.0,
                    "duration": "10"}
        with patch.object(sdv, "_load_probe", return_value=bad_probe):
            result = sdv.verify_song_derivatives(self._make_render(),
                                                  audio_path=self.audio_path,
                                                  song_master_id="SM-1")
        self.assertIn("long duration invalid", result["problems"])

    def test_nan_duration(self):
        import math
        def bad_probe(path, width, height, min_duration, max_duration):
            return {"ok": True, "width": width, "height": height,
                    "audio_streams": 1, "max_volume_db": -10.0,
                    "duration": math.nan}
        with patch.object(sdv, "_load_probe", return_value=bad_probe):
            result = sdv.verify_song_derivatives(self._make_render(),
                                                  audio_path=self.audio_path,
                                                  song_master_id="SM-1")
        self.assertIn("long duration invalid", result["problems"])

    def test_sha_mismatch(self):
        render = self._make_render()
        render["outputs"]["long"]["sha256"] = "deadbeef"
        result = self._run(render)
        self.assertIn("long sha256 mismatch", result["problems"])

    def test_invalid_sha_format(self):
        render = self._make_render()
        render["outputs"]["long"]["sha256"] = "not-a-sha"
        result = self._run(render)
        self.assertIn("long sha256 mismatch", result["problems"])

    def test_same_file_long_teaser(self):
        render = self._make_render()
        render["outputs"]["teaser"]["file"] = self.long_path
        result = self._run(render)
        self.assertIn("long and teaser share sha256", result["problems"])

    def test_audio_sha_same_as_video(self):
        # Make audio file identical to long file
        with open(self.audio_path, "wb") as f:
            with open(self.long_path, "rb") as g:
                f.write(g.read())
        result = self._run(self._make_render())
        self.assertIn("audio file shares sha256 with a video", result["problems"])

    def test_zero_byte_video(self):
        with open(self.long_path, "wb") as f:
            pass
        result = self._run(self._make_render())
        self.assertIn("long output file empty", result["problems"])

    def test_missing_vocal_report_hold(self):
        result = self._run(self._make_render())
        self.assertEqual(result["status"], "HOLD")
        self.assertIn("vocal evidence missing", result["problems"])

    def test_bad_vocal_report_blocked(self):
        render = self._make_render()
        result = self._run(render, vocal_report="bad")
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("vocal report malformed", result["problems"])

    def test_vocal_not_ok_blocked(self):
        render = self._make_render()
        result = self._run(render, vocal_report={"status": "FAIL"})
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("vocal report not VOCAL_OK/deterministic-proof",
                      result["problems"])

    def test_missing_photo_hold(self):
        render = self._make_render()
        result = self._run(render, vocal_report={"status": "VOCAL_OK"})
        self.assertEqual(result["status"], "HOLD")
        self.assertIn("photo evidence missing", result["problems"])

    def test_missing_alignment_hold(self):
        render = self._make_render()
        result = self._run(render, vocal_report={"status": "VOCAL_OK"},
                           photo_report={"status": "PASS"})
        self.assertEqual(result["status"], "HOLD")
        self.assertIn("alignment evidence missing", result["problems"])

    def test_all_good_ready(self):
        render = self._make_render()
        # C13: report audio sha se bandha lazmi hai
        _sha = self._sha(self.audio_path)
        result = self._run(render, vocal_report={
                               "status": "VOCAL_OK", "audio_sha256": _sha},
                           photo_report={"status": "PASS"},
                           alignment={"status": "ALIGNED",
                                      "audio_sha256": _sha})
        self.assertEqual(result["status"], "READY_FOR_OWNER_REVIEW")
        self.assertEqual(result["problems"], [])
        self.assertIsNotNone(result["long"])
        self.assertIsNotNone(result["teaser"])
        self.assertFalse(result["publishing_permission"])

    def test_enriched_only_when_probe_ok(self):
        def bad_probe(*args, **kwargs):
            return {"ok": False, "problems": ["x"]}
        with patch.object(sdv, "_load_probe", return_value=bad_probe):
            result = sdv.verify_song_derivatives(self._make_render(),
                                                  audio_path=self.audio_path,
                                                  song_master_id="SM-1")
        self.assertIsNone(result["long"])
        self.assertIsNone(result["teaser"])

    def test_problems_sorted_unique(self):
        render = self._make_render()
        render["status"] = "bad"
        render["audio_duration_sec"] = "bad"
        result = self._run(render)
        self.assertEqual(result["problems"], sorted(set(result["problems"])))

    def test_audio_duration_missing_problem(self):
        render = self._make_render()
        del render["audio_duration_sec"]
        # C13: report audio sha se bandha lazmi hai
        _sha = self._sha(self.audio_path)
        result = self._run(render, vocal_report={
                               "status": "VOCAL_OK", "audio_sha256": _sha},
                           photo_report={"status": "PASS"},
                           alignment={"status": "ALIGNED",
                                      "audio_sha256": _sha})
        self.assertIn("audio_duration_sec missing", result["problems"])
        self.assertEqual(result["status"], "HOLD")


if __name__ == "__main__":
    unittest.main()
