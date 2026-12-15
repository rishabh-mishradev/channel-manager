"""
Tests for hardened realworld_creative_qa.py.

Run from repo root:
    python3 pipeline/tests/test_realworld_creative_qa_hardening_15dec.py

Run from pipeline/tests:
    python3 test_realworld_creative_qa_hardening_15dec.py
"""

import json
import math
import os
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

# Ensure pipeline directory is on sys.path (flat sibling imports).
PIPELINE_DIR = Path(__file__).resolve().parent.parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

import realworld_creative_qa as qa


def _valid_video(**overrides):
    video = {
        "title": "How to Make a Perfect Cup of Coffee",
        "channel": "BrewMaster",
        "duration": 300,
    }
    video.update(overrides)
    return video


def _valid_variants():
    return [
        {"title": "How to Make Coffee", "channel": "BrewMaster"},
        {"title": "Latte Art Basics", "channel": "BrewMaster"},
        {"title": "Cold Brew at Home", "channel": "BrewMaster"},
    ]


def _valid_contrast_fn(fg, bg):
    return 10.5  # above 4.5, within [1, 21]


def _valid_safe_zone_fn(meta):
    return True


def _write_dummy_audio(tmp: Path, name: str) -> Path:
    """Write a dummy non-symlink file to serve as audio_path."""
    p = tmp / name
    p.write_bytes(b"dummy audio bytes for hash testing")
    return p


def _identical_png_bytes() -> bytes:
    """Return a valid 1x1 PNG with identical content (for duplicate-SHA tests)."""
    raw = b"\x00" + bytes([10, 20, 30, 255])

    def chunk(tag: bytes, data: bytes) -> bytes:
        c = struct.pack(">I", len(data)) + tag + data
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return c + struct.pack(">I", crc)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw))
    png += chunk(b"IEND", b"")
    return png


class TestHookPackageHardening(unittest.TestCase):

    def test_nan_duration_rejected(self):
        with self.assertRaises(ValueError):
            qa.hook_package(_valid_video(duration=float("nan")))

    def test_inf_duration_rejected(self):
        with self.assertRaises(ValueError):
            qa.hook_package(_valid_video(duration=float("inf")))

    def test_negative_duration_rejected(self):
        with self.assertRaises(ValueError):
            qa.hook_package(_valid_video(duration=-5))

    def test_zero_duration_rejected(self):
        with self.assertRaises(ValueError):
            qa.hook_package(_valid_video(duration=0))

    def test_absurd_duration_rejected(self):
        with self.assertRaises(ValueError):
            qa.hook_package(_valid_video(duration=100000))  # > 24h

    def test_control_chars_title_rejected(self):
        with self.assertRaises(ValueError):
            qa.hook_package(_valid_video(title="Bad\x00Title"))

    def test_bidi_chars_title_rejected(self):
        with self.assertRaises(ValueError):
            qa.hook_package(_valid_video(title="Bad\u202ETitle"))

    def test_secret_like_title_rejected(self):
        with self.assertRaises(ValueError):
            qa.hook_package(_valid_video(title="sk-" "abcdefghijklmnopqrstuvwxyz123456"))

    def test_secret_like_channel_rejected(self):
        with self.assertRaises(ValueError):
            qa.hook_package(_valid_video(channel="AKIA" "ABCDEFGHIJKLMNOP"))

    def test_no_clickbait_generated(self):
        result = qa.hook_package(_valid_video())
        for variant in result["variants"]:
            lower = variant["title"].lower()
            self.assertNotIn("you won't believe", lower)
            self.assertNotIn("guaranteed", lower)
            self.assertNotIn("shocking", lower)
            self.assertNotIn("best ever", lower)

    def test_honest_evidence_labels_without_evidence(self):
        result = qa.hook_package(_valid_video())
        for variant in result["variants"]:
            self.assertEqual(variant["evidence_label"], "CREATIVE_HYPOTHESIS")

    def test_evidence_labels_with_owner_analytics(self):
        video = _valid_video(owner_analytics={"views": 1000})
        result = qa.hook_package(video)
        labels = {v["evidence_label"] for v in result["variants"]}
        self.assertIn("OWNER_ANALYTICS", labels)

    def test_evidence_labels_with_competitor_analysis(self):
        video = _valid_video(competitor_analysis={"top_hooks": ["x"]})
        result = qa.hook_package(video)
        labels = {v["evidence_label"] for v in result["variants"]}
        self.assertIn("COMPETITOR", labels)

    def test_promise_not_verified(self):
        result = qa.hook_package(_valid_video())
        self.assertIsNone(result["promise_fulfilled"])
        self.assertFalse(result["promise_verified"])

    def test_scores_labeled_heuristic(self):
        result = qa.hook_package(_valid_video())
        self.assertEqual(result["hook_score_basis"], "heuristic_not_measured")
        for variant in result["variants"]:
            self.assertEqual(variant["score_basis"], "heuristic_not_measured")

    def test_valid_video_works(self):
        result = qa.hook_package(_valid_video())
        self.assertEqual(len(result["variants"]), 3)
        self.assertIn(result["selected"], range(3))
        self.assertEqual(len(result["rejected"]), 2)


class TestThumbnailManifestHardening(unittest.TestCase):

    def test_dummy_manifest_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "thumbnails"
            result = qa.thumbnail_manifest(
                _valid_variants(),
                contrast_fn=_valid_contrast_fn,
                safe_zone_fn=_valid_safe_zone_fn,
                out_dir=out,
            )
            self.assertEqual(result["status"], "FAIL")
            self.assertTrue(result["errors"])
            # rendering_verified must be False (dummy PNGs)
            self.assertFalse(result["rendering_verified"])
            # Every entry must have rendering_verified=False
            for entry in result["manifest"]:
                self.assertFalse(entry["rendering_verified"])
                self.assertFalse(entry["dimensions_match_spec"])

    def test_duplicate_variants_fail_report(self):
        variants = [
            {"title": "Same Title", "channel": "SameChannel"},
            {"title": "Same Title", "channel": "SameChannel"},
            {"title": "Different", "channel": "Other"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            result = qa.thumbnail_manifest(
                variants,
                contrast_fn=_valid_contrast_fn,
                safe_zone_fn=_valid_safe_zone_fn,
                out_dir=Path(tmp) / "out",
            )
            self.assertEqual(result["status"], "FAIL")
            self.assertTrue(
                any("duplicate" in e.lower() for e in result["errors"])
            )

    def test_duplicate_sha_fails(self):
        # Mock _write_dummy_png to produce identical valid PNGs.
        original_writer = qa._write_dummy_png
        identical_png = _identical_png_bytes()

        def identical_png_writer(path, seed):
            path.write_bytes(identical_png)

        qa._write_dummy_png = identical_png_writer
        try:
            with tempfile.TemporaryDirectory() as tmp:
                result = qa.thumbnail_manifest(
                    _valid_variants(),
                    contrast_fn=_valid_contrast_fn,
                    safe_zone_fn=_valid_safe_zone_fn,
                    out_dir=Path(tmp) / "out",
                )
                self.assertEqual(result["status"], "FAIL")
                self.assertTrue(
                    any("Duplicate" in e for e in result["errors"])
                )
        finally:
            qa._write_dummy_png = original_writer

    def test_nan_contrast_fails(self):
        def nan_contrast(fg, bg):
            return float("nan")

        with tempfile.TemporaryDirectory() as tmp:
            result = qa.thumbnail_manifest(
                _valid_variants(),
                contrast_fn=nan_contrast,
                safe_zone_fn=_valid_safe_zone_fn,
                out_dir=Path(tmp) / "out",
            )
            self.assertEqual(result["status"], "FAIL")
            self.assertTrue(any("Contrast" in e for e in result["errors"]))

    def test_inf_contrast_fails(self):
        def inf_contrast(fg, bg):
            return float("inf")

        with tempfile.TemporaryDirectory() as tmp:
            result = qa.thumbnail_manifest(
                _valid_variants(),
                contrast_fn=inf_contrast,
                safe_zone_fn=_valid_safe_zone_fn,
                out_dir=Path(tmp) / "out",
            )
            self.assertEqual(result["status"], "FAIL")

    def test_contrast_out_of_sane_range_fails(self):
        def huge_contrast(fg, bg):
            return 1000.0

        with tempfile.TemporaryDirectory() as tmp:
            result = qa.thumbnail_manifest(
                _valid_variants(),
                contrast_fn=huge_contrast,
                safe_zone_fn=_valid_safe_zone_fn,
                out_dir=Path(tmp) / "out",
            )
            self.assertEqual(result["status"], "FAIL")

    def test_safe_zone_not_exactly_true_fails(self):
        def not_true_safe_zone(meta):
            return "yes"  # truthy but not exactly True

        with tempfile.TemporaryDirectory() as tmp:
            result = qa.thumbnail_manifest(
                _valid_variants(),
                contrast_fn=_valid_contrast_fn,
                safe_zone_fn=not_true_safe_zone,
                out_dir=Path(tmp) / "out",
            )
            self.assertEqual(result["status"], "FAIL")

    def test_symlink_outdir_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            real_dir = Path(tmp) / "real"
            real_dir.mkdir()
            link = Path(tmp) / "link"
            link.symlink_to(real_dir, target_is_directory=True)
            with self.assertRaises(OSError):
                qa.thumbnail_manifest(
                    _valid_variants(),
                    contrast_fn=_valid_contrast_fn,
                    safe_zone_fn=_valid_safe_zone_fn,
                    out_dir=link,
                )

    def test_existing_file_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            out.mkdir()
            # Pre-create one of the target PNGs
            (out / "vertical_v1_s1.png").write_bytes(b"existing")
            result = qa.thumbnail_manifest(
                _valid_variants(),
                contrast_fn=_valid_contrast_fn,
                safe_zone_fn=_valid_safe_zone_fn,
                out_dir=out,
            )
            self.assertEqual(result["status"], "FAIL")
            self.assertTrue(
                any("overwrite" in e.lower() for e in result["errors"])
            )
            # File must not have been overwritten
            self.assertEqual((out / "vertical_v1_s1.png").read_bytes(), b"existing")

    def test_invalid_variant_type_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises((TypeError, ValueError)):
                qa.thumbnail_manifest(
                    [{"title": "A", "channel": "B"}, 42, {"title": "C", "channel": "D"}],
                    contrast_fn=_valid_contrast_fn,
                    safe_zone_fn=_valid_safe_zone_fn,
                    out_dir=Path(tmp) / "out",
                )

    def test_injected_fn_exception_fails_not_crash(self):
        def boom_contrast(fg, bg):
            raise RuntimeError("boom")

        with tempfile.TemporaryDirectory() as tmp:
            result = qa.thumbnail_manifest(
                _valid_variants(),
                contrast_fn=boom_contrast,
                safe_zone_fn=_valid_safe_zone_fn,
                out_dir=Path(tmp) / "out",
            )
            self.assertEqual(result["status"], "FAIL")
            self.assertTrue(any("Contrast" in e for e in result["errors"]))

    def test_control_chars_in_variant_rejected(self):
        variants = [
            {"title": "Bad\x00Title", "channel": "Ch"},
            {"title": "OK", "channel": "Ch2"},
            {"title": "OK2", "channel": "Ch3"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                qa.thumbnail_manifest(
                    variants,
                    contrast_fn=_valid_contrast_fn,
                    safe_zone_fn=_valid_safe_zone_fn,
                    out_dir=Path(tmp) / "out",
                )

    def test_png_dimensions_validates_crc(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad.png"
            # Write a PNG with a corrupted CRC
            raw = b"\x00" + bytes([1, 2, 3, 4])

            def chunk(tag, data):
                c = struct.pack(">I", len(data)) + tag + data
                crc = zlib.crc32(tag + data) & 0xFFFFFFFF
                # Corrupt the CRC
                crc ^= 0xFF
                return c + struct.pack(">I", crc)

            png = b"\x89PNG\r\n\x1a\n"
            png += chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0))
            png += chunk(b"IDAT", zlib.compress(raw))
            png += chunk(b"IEND", b"")
            p.write_bytes(png)
            with self.assertRaises(ValueError):
                qa._png_dimensions(p)


class TestRetentionQaHardening(unittest.TestCase):

    def test_nan_segment_rejected(self):
        segments = [{"start": float("nan"), "end": 10}]
        with self.assertRaises(ValueError):
            qa.retention_qa(_valid_video(), segments)

    def test_inf_segment_rejected(self):
        segments = [{"start": 0, "end": float("inf")}]
        with self.assertRaises(ValueError):
            qa.retention_qa(_valid_video(), segments)

    def test_string_false_metadata_rejected(self):
        segments = [{"start": 0, "end": 10, "dead_air": "false"}]
        with self.assertRaises(ValueError):
            qa.retention_qa(_valid_video(), segments)

    def test_no_evidence_not_verified(self):
        segments = [{"start": 0, "end": 10}, {"start": 10, "end": 20}]
        result = qa.retention_qa(_valid_video(), segments)
        self.assertEqual(result["verdict"], "NOT_VERIFIED")
        self.assertIsNone(result["predicted_risk"])
        self.assertEqual(result["evidence_completeness"], 0.0)

    def test_overlap_rejected(self):
        segments = [
            {"start": 0, "end": 15},
            {"start": 10, "end": 20},
        ]
        with self.assertRaises(ValueError):
            qa.retention_qa(_valid_video(), segments)

    def test_unsorted_rejected(self):
        segments = [
            {"start": 10, "end": 20},
            {"start": 0, "end": 5},
        ]
        with self.assertRaises(ValueError):
            qa.retention_qa(_valid_video(), segments)

    def test_out_of_duration_rejected(self):
        segments = [{"start": 0, "end": 400}]  # video duration is 300
        with self.assertRaises(ValueError):
            qa.retention_qa(_valid_video(), segments)

    def test_negative_start_rejected(self):
        segments = [{"start": -1, "end": 10}]
        with self.assertRaises(ValueError):
            qa.retention_qa(_valid_video(), segments)

    def test_gaps_reported(self):
        segments = [
            {"start": 0, "end": 10},
            {"start": 20, "end": 30},
        ]
        result = qa.retention_qa(_valid_video(), segments)
        self.assertEqual(len(result["gaps"]), 1)
        gap = result["gaps"][0]
        self.assertEqual(gap["start"], 10)
        self.assertEqual(gap["end"], 20)
        self.assertEqual(gap["duration"], 10)

    def test_full_metadata_works(self):
        segments = [
            {"start": 0, "end": 10, "dead_air": False, "repeated": False},
            {"start": 10, "end": 20, "dead_air": True},
        ]
        result = qa.retention_qa(_valid_video(), segments)
        self.assertEqual(result["verdict"], "VERIFIED")
        self.assertIsNotNone(result["predicted_risk"])
        self.assertEqual(result["evidence_completeness"], 1.0)
        self.assertIn("dead_air", result["media_qa"])

    def test_empty_analytics_source_rejected(self):
        segments = [{"start": 0, "end": 10}]
        with self.assertRaises(ValueError):
            qa.retention_qa(_valid_video(), segments, analytics_source="")

    def test_measured_retention_stays_none(self):
        segments = [{"start": 0, "end": 10}]
        result = qa.retention_qa(
            _valid_video(), segments, analytics_source="youtube_analytics"
        )
        self.assertIsNone(result["measured_retention"])


class TestBgmVariationReportHardening(unittest.TestCase):

    def _make_runs(self, tmp, n_seeds=2, runs_per_seed=2, **run_overrides):
        runs = []
        for seed in range(n_seeds):
            for r in range(runs_per_seed):
                audio = _write_dummy_audio(tmp, f"audio_seed{seed}_run{r}.wav")
                run = {
                    "seed": seed,
                    "audio_path": str(audio),
                    "license_documented": True,
                    "voice_intelligibility": True,
                    "clipping": False,
                }
                run.update(run_overrides)
                runs.append(run)
        return runs

    def test_nan_similarity_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._make_runs(Path(tmp))
            result = qa.bgm_variation_report(
                runs, similarity_fn=lambda a, b: float("nan")
            )
            self.assertEqual(result["status"], "FAIL")

    def test_similarity_out_of_range_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._make_runs(Path(tmp))
            result = qa.bgm_variation_report(
                runs, similarity_fn=lambda a, b: 1.5
            )
            self.assertEqual(result["status"], "FAIL")

    def test_single_run_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            audio = _write_dummy_audio(Path(tmp), "single.wav")
            runs = [{
                "seed": 1,
                "audio_path": str(audio),
                "license_documented": True,
                "voice_intelligibility": True,
                "clipping": False,
            }]
            result = qa.bgm_variation_report(
                runs, similarity_fn=lambda a, b: 0.5
            )
            self.assertEqual(result["status"], "FAIL")
            self.assertTrue(any("fewer than 2" in e for e in result["errors"]))

    def test_single_seed_multiple_runs_fails_variation(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._make_runs(Path(tmp), n_seeds=1, runs_per_seed=2)
            result = qa.bgm_variation_report(
                runs, similarity_fn=lambda a, b: 0.5
            )
            self.assertEqual(result["status"], "FAIL")
            self.assertTrue(
                any("fewer than 2 distinct seeds" in e for e in result["errors"])
            )

    def test_missing_license_metadata_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._make_runs(Path(tmp))
            del runs[0]["license_documented"]
            result = qa.bgm_variation_report(
                runs, similarity_fn=lambda a, b: 0.5
            )
            self.assertEqual(result["status"], "FAIL")
            self.assertTrue(any("license" in e.lower() for e in result["errors"]))

    def test_missing_voice_metadata_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._make_runs(Path(tmp))
            del runs[0]["voice_intelligibility"]
            result = qa.bgm_variation_report(
                runs, similarity_fn=lambda a, b: 0.5
            )
            self.assertEqual(result["status"], "FAIL")

    def test_missing_clipping_metadata_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._make_runs(Path(tmp))
            del runs[0]["clipping"]
            result = qa.bgm_variation_report(
                runs, similarity_fn=lambda a, b: 0.5
            )
            self.assertEqual(result["status"], "FAIL")

    def test_all_seed_pairs_compared(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._make_runs(Path(tmp), n_seeds=3, runs_per_seed=1)
            # 3 seeds, 1 run each: reproducibility fails, but all pairs should be compared
            compared = []

            def sim_fn(a, b):
                compared.append((a, b))
                return 0.5

            result = qa.bgm_variation_report(runs, similarity_fn=sim_fn)
            # 3 seeds -> 3 pairs
            self.assertEqual(len(compared), 3)

    def test_valid_two_seeds_two_runs_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._make_runs(Path(tmp))
            result = qa.bgm_variation_report(
                runs, similarity_fn=lambda a, b: 0.5
            )
            self.assertEqual(result["status"], "PASS")
            self.assertTrue(result["same_seed_reproducible"])
            self.assertIsNotNone(result["different_seed_similarity"])
            self.assertTrue(result["licensing_documented"])
            self.assertTrue(result["voice_intelligibility"])
            self.assertFalse(result["clipping_detected"])

    def test_symlink_audio_path_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            real = _write_dummy_audio(tmp, "real.wav")
            link = tmp / "link.wav"
            link.symlink_to(real)
            runs = [{
                "seed": 1,
                "audio_path": str(link),
                "license_documented": True,
                "voice_intelligibility": True,
                "clipping": False,
            }]
            with self.assertRaises(ValueError):
                qa.bgm_variation_report(runs, similarity_fn=lambda a, b: 0.5)

    def test_hash_fn_exception_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._make_runs(Path(tmp))

            def bad_hash(path):
                raise RuntimeError("hash failed")

            result = qa.bgm_variation_report(runs, hash_fn=bad_hash,
                                             similarity_fn=lambda a, b: 0.5)
            self.assertEqual(result["status"], "FAIL")
            self.assertTrue(any("hash_fn" in e for e in result["errors"]))

    def test_hash_fn_returns_empty_string_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._make_runs(Path(tmp))

            def empty_hash(path):
                return ""

            result = qa.bgm_variation_report(runs, hash_fn=empty_hash,
                                             similarity_fn=lambda a, b: 0.5)
            self.assertEqual(result["status"], "FAIL")


class TestWriteOutputsHardening(unittest.TestCase):

    def test_nan_in_report_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = {"status": "PASS", "score": float("nan")}
            with self.assertRaises(ValueError):
                qa.write_outputs(report, out_dir=Path(tmp) / "out")

    def test_inf_in_manifest_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = {"status": "PASS"}
            manifest = {"value": float("inf")}
            with self.assertRaises(ValueError):
                qa.write_outputs(report, out_dir=Path(tmp) / "out", manifest=manifest)

    def test_secrets_redacted(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = {
                "status": "PASS",
                "api_key": "sk-" "abcdefghijklmnopqrstuvwxyz123456",
                "nested": {"password": "hunter2"},
                "normal": "hello",
            }
            result = qa.write_outputs(report, out_dir=Path(tmp) / "out")
            report_path = Path(result["report_file"])
            written = report_path.read_text(encoding="utf-8")
            self.assertNotIn("sk-" "abcdefghijklmnopqrstuvwxyz123456", written)
            self.assertNotIn("hunter2", written)
            self.assertIn("[REDACTED]", written)
            self.assertIn("hello", written)

    def test_symlink_outdir_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            real = Path(tmp) / "real"
            real.mkdir()
            link = Path(tmp) / "link"
            link.symlink_to(real, target_is_directory=True)
            with self.assertRaises(OSError):
                qa.write_outputs({"status": "PASS"}, out_dir=link)

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            out.mkdir()
            # Pre-create a file with the same name pattern
            # We can't predict the timestamp, so just verify that a second call
            # with the same report produces different filenames.
            r1 = qa.write_outputs({"status": "PASS"}, out_dir=out)
            r2 = qa.write_outputs({"status": "PASS"}, out_dir=out)
            self.assertNotEqual(r1["report_file"], r2["report_file"])
            self.assertTrue(Path(r1["report_file"]).exists())
            self.assertTrue(Path(r2["report_file"]).exists())

    def test_valid_case_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            report = {"status": "PASS", "note": "test"}
            manifest = {"status": "PASS", "manifest": []}
            result = qa.write_outputs(report, out_dir=out, manifest=manifest)
            self.assertIn("report_file", result)
            self.assertIn("manifest_file", result)
            self.assertIn("summary_file", result)
            self.assertTrue(Path(result["report_file"]).exists())
            self.assertTrue(Path(result["manifest_file"]).exists())
            self.assertTrue(Path(result["summary_file"]).exists())

    def test_non_dict_report_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(TypeError):
                qa.write_outputs("not a dict", out_dir=Path(tmp) / "out")

    def test_non_dict_manifest_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(TypeError):
                qa.write_outputs(
                    {"status": "PASS"},
                    out_dir=Path(tmp) / "out",
                    manifest="not a dict",
                )

    def test_summary_status_allowlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            result = qa.write_outputs({"status": "WEIRD"}, out_dir=out)
            summary_path = Path(result["summary_file"])
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "UNKNOWN")

    def test_no_partial_files_on_validation_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            report = {"status": "PASS", "bad": float("nan")}
            with self.assertRaises(ValueError):
                qa.write_outputs(report, out_dir=out)
            # No files should have been written
            self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
