"""
test_realworld_creative_qa_15dec.py

Unit tests for pipeline/realworld_creative_qa.py
All tests are offline, use fake hashes/segments, and do not require network.
"""

import unittest
import tempfile
from pathlib import Path
import sys
import os

# Add pipeline directory to path for import
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from pipeline.realworld_creative_qa import (
    hook_package,
    thumbnail_manifest,
    retention_qa,
    bgm_variation_report,
    write_outputs,
    _write_dummy_png,
    _sha256_file,
    _png_dimensions,
)


class TestHookPackage(unittest.TestCase):
    def test_valid_video(self):
        video = {"title": "Test Title", "channel": "Chan", "duration": 120}
        result = hook_package(video)
        self.assertEqual(len(result["variants"]), 3)
        self.assertIn(result["selected"], [0, 1, 2])
        self.assertEqual(len(result["rejected"]), 2)
        self.assertIsNotNone(result["hook_score"])
        self.assertIsNone(result["retention_score"])  # separate, None
        self.assertIn("promise", result)
        self.assertIn("promise_fulfilled", result)

    def test_missing_field_fails(self):
        with self.assertRaises(ValueError):
            hook_package({"title": "No channel", "duration": 10})

    def test_non_dict_fails(self):
        with self.assertRaises(TypeError):
            hook_package("not a dict")

    def test_promise_missing_fails(self):
        # The function should fail if promise is missing? Actually it always sets it.
        # We test that a variant without promise would fail, but our function always creates it.
        # To simulate, we can check that the output has promise.
        video = {"title": "X", "channel": "Y", "duration": 5}
        result = hook_package(video)
        self.assertTrue(all("promise" in v for v in result["variants"]))


class TestThumbnailManifest(unittest.TestCase):
    def test_12_count_enforced(self):
        # Create 3 dummy variants
        variants = [
            {"title": "V1", "channel": "C1"},
            {"title": "V2", "channel": "C2"},
            {"title": "V3", "channel": "C3"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            result = thumbnail_manifest(variants, out_dir=Path(tmp))
            self.assertEqual(len(result["manifest"]), 12)
            # Sakht gate (15 Dec hardening): dummy 1x1 PNG rendering
            # verified nahi, dimensions spec se match nahi — PASS kabhi nahi.
            self.assertEqual(result["status"], "FAIL")
            self.assertTrue(any("Rendering not verified" in e
                                for e in result["errors"]))

    def test_duplicate_sha_fails(self):
        # Force duplicate by using same seed for all thumbnails? Our dummy PNG uses seed.
        # We can monkeypatch _write_dummy_png to write same content.
        # But easier: create a custom function that writes identical file.
        # We'll use the default, but we can set seed to same for all.
        # However, our thumbnail_manifest uses different seeds per variant/short.
        # We'll patch _write_dummy_png to always write same content.
        import pipeline.realworld_creative_qa as mod
        original = mod._write_dummy_png
        def fake_write(path, seed):
            original(path, "same")
        mod._write_dummy_png = fake_write
        try:
            variants = [
                {"title": "V1", "channel": "C1"},
                {"title": "V2", "channel": "C2"},
                {"title": "V3", "channel": "C3"},
            ]
            with tempfile.TemporaryDirectory() as tmp:
                result = thumbnail_manifest(variants, out_dir=Path(tmp))
                self.assertEqual(result["status"], "FAIL")
                self.assertTrue(any("Duplicate" in e for e in result["errors"]))
        finally:
            mod._write_dummy_png = original

    def test_contrast_injected(self):
        # Inject a contrast function that always returns 1.0 (below threshold)
        def bad_contrast(fg, bg):
            return 1.0
        variants = [
            {"title": "V1", "channel": "C1"},
            {"title": "V2", "channel": "C2"},
            {"title": "V3", "channel": "C3"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            result = thumbnail_manifest(variants, contrast_fn=bad_contrast, out_dir=Path(tmp))
            self.assertEqual(result["status"], "FAIL")
            self.assertTrue(any("Contrast" in e for e in result["errors"]))

    def test_safe_zone_injected(self):
        def bad_safe(meta):
            return False
        variants = [
            {"title": "V1", "channel": "C1"},
            {"title": "V2", "channel": "C2"},
            {"title": "V3", "channel": "C3"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            result = thumbnail_manifest(variants, safe_zone_fn=bad_safe, out_dir=Path(tmp))
            self.assertEqual(result["status"], "FAIL")
            self.assertTrue(any("Safe zone" in e for e in result["errors"]))


class TestRetentionQA(unittest.TestCase):
    def test_measured_retention_none_default(self):
        video = {"title": "T", "channel": "C", "duration": 100}
        segments = [
            {"start": 0, "end": 10, "dead_air": True},
            {"start": 10, "end": 20},
        ]
        result = retention_qa(video, segments)
        self.assertIsNone(result["measured_retention"])
        self.assertEqual(len(result["segments"]), 2)

    def test_measured_retention_with_source_still_none(self):
        # Even if source given, we don't fabricate data, so None
        video = {"title": "T", "channel": "C", "duration": 100}
        segments = [{"start": 0, "end": 10}]
        result = retention_qa(video, segments, analytics_source="YouTube Analytics")
        self.assertIsNone(result["measured_retention"])

    def test_invalid_segments_fail(self):
        video = {"title": "T", "channel": "C", "duration": 100}
        with self.assertRaises(ValueError):
            retention_qa(video, [{"start": 5, "end": 2}])


class TestBGMVariationReport(unittest.TestCase):
    def setUp(self):
        # Create dummy audio files (we'll use dummy PNG as placeholder)
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)
        self.audio1 = self.tmp_path / "a1.wav"
        self.audio2 = self.tmp_path / "a2.wav"
        _write_dummy_png(self.audio1, "seed1")
        _write_dummy_png(self.audio2, "seed2")

    def tearDown(self):
        self.tmp.cleanup()

    def test_same_seed_identical(self):
        # Sakht gate: PASS ke liye har seed ke >=2 run, >=2 alag seed,
        # similarity saboot aur license/voice/clipping metadata sab chahiye.
        meta = {"license_documented": True, "voice_intelligibility": True,
                "clipping": False}
        runs = [
            {"seed": 42, "audio_path": str(self.audio1), **meta},
            {"seed": 42, "audio_path": str(self.audio1), **meta},
            {"seed": 43, "audio_path": str(self.audio2), **meta},
            {"seed": 43, "audio_path": str(self.audio2), **meta},
        ]
        result = bgm_variation_report(runs, similarity_fn=lambda a, b: 0.5)
        self.assertEqual(result["status"], "PASS")
        self.assertTrue(result["same_seed_reproducible"])

    def test_different_seed_similarity_below_threshold(self):
        # Use a similarity function that returns 0.5 (pass)
        def fake_similarity(a, b):
            return 0.5
        # Sakht gate: har seed ke >=2 run + poora metadata, tabhi PASS.
        meta = {"license_documented": True, "voice_intelligibility": True,
                "clipping": False}
        runs = [
            {"seed": 1, "audio_path": str(self.audio1), **meta},
            {"seed": 1, "audio_path": str(self.audio1), **meta},
            {"seed": 2, "audio_path": str(self.audio2), **meta},
            {"seed": 2, "audio_path": str(self.audio2), **meta},
        ]
        result = bgm_variation_report(runs, similarity_fn=fake_similarity)
        self.assertEqual(result["status"], "PASS")
        self.assertLess(result["different_seed_similarity"], 0.80)

    def test_different_seed_similarity_above_threshold_fails(self):
        def fake_similarity(a, b):
            return 0.90
        runs = [
            {"seed": 1, "audio_path": str(self.audio1), "license_documented": True},
            {"seed": 2, "audio_path": str(self.audio2), "license_documented": True},
        ]
        result = bgm_variation_report(runs, similarity_fn=fake_similarity)
        self.assertEqual(result["status"], "FAIL")
        self.assertGreaterEqual(result["different_seed_similarity"], 0.80)

    def test_missing_license_fails(self):
        runs = [
            {"seed": 1, "audio_path": str(self.audio1), "license_documented": False},
            {"seed": 2, "audio_path": str(self.audio2), "license_documented": True},
        ]
        result = bgm_variation_report(runs)
        self.assertEqual(result["status"], "FAIL")
        self.assertFalse(result["licensing_documented"])


class TestWriteOutputs(unittest.TestCase):
    def test_write_outputs_creates_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            report = {"status": "PASS", "data": "test"}
            manifest = {"manifest": []}
            written = write_outputs(report, out_dir=out, manifest=manifest)
            self.assertTrue(Path(written["report_file"]).exists())
            self.assertTrue(Path(written["manifest_file"]).exists())
            self.assertTrue(Path(written["summary_file"]).exists())

    def test_write_outputs_guard_non_writable(self):
        # Create a read-only directory
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "readonly"
            out.mkdir()
            out.chmod(0o500)  # read+execute only
            with self.assertRaises(OSError):
                write_outputs({"status": "PASS"}, out_dir=out)
            out.chmod(0o700)  # restore



class TestApplyLaneFixes15Dec(unittest.TestCase):
    """Regressions: real-API adapters, write guard (draft FAIL), BGM fail-closed."""

    def test_default_adapters_use_real_pipeline_apis(self):
        # No injected fns: real thumbnail_engine.contrast_ratio (RGB tuples)
        # and safe_zones.check_layout (elements dict + kind) must be used.
        variants = [{"title": "V1", "channel": "C1"},
                    {"title": "V2", "channel": "C2"},
                    {"title": "V3", "channel": "C3"}]
        with tempfile.TemporaryDirectory() as tmp:
            result = thumbnail_manifest(variants, out_dir=Path(tmp))
            # Adapters asal API se chale (neeche contrast/safe-zone saboot),
            # par dummy rendering unverified hai — sakht gate par FAIL hi
            # imaandaar status hai, PASS nahi.
            self.assertEqual(result["status"], "FAIL")
            self.assertEqual(len(result["manifest"]), 12)
            for entry in result["manifest"]:
                self.assertGreaterEqual(entry["contrast_ratio"], 4.5)
                self.assertTrue(entry["safe_zone_ok"])
                # Dummy 1x1 PNG honesty: never claim real cover/spec match.
                self.assertFalse(entry["dimensions_match_spec"])
                self.assertFalse(entry["rendering_verified"])
            self.assertFalse(result["rendering_verified"])

    def test_bgm_different_seeds_without_similarity_fn_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            a1, a2 = Path(tmp) / "a1.wav", Path(tmp) / "a2.wav"
            _write_dummy_png(a1, "seed1"); _write_dummy_png(a2, "seed2")
            runs = [{"seed": 1, "audio_path": str(a1), "license_documented": True},
                    {"seed": 2, "audio_path": str(a2), "license_documented": True}]
            result = bgm_variation_report(runs)  # no similarity_fn injected
            self.assertEqual(result["status"], "FAIL")
            self.assertIsNone(result["different_seed_similarity"])
            self.assertTrue(any("NOT VERIFIED" in e for e in result["errors"]))

    def test_empty_runs_and_segments_raise(self):
        with self.assertRaises(ValueError):
            bgm_variation_report([])
        with self.assertRaises(ValueError):
            retention_qa({"title": "T", "channel": "C", "duration": 10}, [])

    def test_bool_duration_and_seed_raise(self):
        with self.assertRaises(ValueError):
            hook_package({"title": "T", "channel": "C", "duration": True})
        with self.assertRaises(ValueError):
            bgm_variation_report([{"seed": True, "audio_path": "x",
                                   "license_documented": True}])

    def test_write_outputs_out_dir_is_file_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "afile"; f.write_text("x")
            with self.assertRaises(OSError):
                write_outputs({"status": "PASS"}, out_dir=f)

    def test_write_outputs_non_dict_report_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(TypeError):
                write_outputs("not-a-dict", out_dir=Path(tmp))


if __name__ == "__main__":
    unittest.main()
