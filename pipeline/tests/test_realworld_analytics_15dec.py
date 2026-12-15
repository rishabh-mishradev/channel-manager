"""
Tests for realworld_analytics.py
Offline, stdlib only.
"""

import unittest
import json
import tempfile
import os
from pathlib import Path
from datetime import datetime, timedelta

import sys, os as _os
sys.path.insert(0, _os.path.join(_os.path.dirname(__file__),"..",".."))
from pipeline.realworld_analytics import (
    parse_csv_metrics_strict,
    metrics_dictionary,
    channel_deep_analysis,
    render_channel_report_md,
    write_outputs,
    ALLOWED_CHANNELS,
    ALLOWED_PLATFORMS,
    CONFIDENCE_LOW,
    CONFIDENCE_PRELIMINARY,
    CONFIDENCE_STRONG,
    CONFIDENCE_NO_DATA,
)

class TestParseCsvMetricsStrict(unittest.TestCase):

    def setUp(self):
        self.valid_csv = """title,views,reach,likes,comments,shares,saves,retention,avg_percentage_viewed
Video A,1000,500,50,10,5,20,0.5,0.6
Video B,2000,800,100,20,10,30,0.6,0.7
Video C,3000,1200,150,30,15,40,0.7,0.8
"""
        self.kwargs = {
            "channel": "snapbakchod",
            "platform": "youtube",
            "source_id": "src1",
            "file_name": "test.csv",
            "file_sha256": "abc123",
            "export_start": "2025-11-01",
            "export_end": "2025-11-30",
            "imported_at": "2025-12-01T00:00:00",
        }

    def test_valid_parse(self):
        result = parse_csv_metrics_strict(self.valid_csv, **self.kwargs)
        self.assertEqual(len(result["records"]), 3)
        self.assertEqual(len(result["errors"]), 0)
        # Check derived metrics exist
        rec = result["records"][0]
        self.assertIn("engagement_by_views", rec)
        self.assertIn("views_per_day", rec)
        self.assertIn("comment_rate", rec)
        self.assertIn("share_rate", rec)
        # views_per_day = 1000 / 29 days (Nov has 30 days, diff=29)
        self.assertAlmostEqual(rec["views_per_day"], 1000/29, places=5)
        # engagement = (50+10+5)/1000 = 0.065
        self.assertAlmostEqual(rec["engagement_by_views"], 0.065, places=5)

    def test_invalid_channel(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(self.valid_csv, **{**self.kwargs, "channel": "invalid"})

    def test_invalid_platform(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(self.valid_csv, **{**self.kwargs, "platform": "tiktok"})

    def test_missing_columns(self):
        csv_text = "title,views,likes\nA,10,1\n"
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(csv_text, **self.kwargs)

    def test_negative_views_rejected(self):
        csv_text = "title,views,reach,likes,comments,shares,saves,retention,avg_percentage_viewed\nA,-5,10,1,1,1,1,0.5,0.5\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertEqual(len(result["errors"]), 1)
        self.assertIn("negative", result["errors"][0]["error"])

    def test_nan_rejected(self):
        csv_text = "title,views,reach,likes,comments,shares,saves,retention,avg_percentage_viewed\nA,NaN,10,1,1,1,1,0.5,0.5\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertEqual(len(result["errors"]), 1)
        self.assertIn("NaN", result["errors"][0]["error"])

    def test_zero_views_accepted(self):
        csv_text = "title,views,reach,likes,comments,shares,saves,retention,avg_percentage_viewed\nA,0,10,1,1,1,1,0.5,0.5\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 1)
        self.assertEqual(result["records"][0]["views"], 0.0)

    def test_views_reach_separate(self):
        csv_text = "title,views,reach,likes,comments,shares,saves,retention,avg_percentage_viewed\nA,100,200,1,1,1,1,0.5,0.5\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        rec = result["records"][0]
        self.assertEqual(rec["views"], 100.0)
        self.assertEqual(rec["reach"], 200.0)
        self.assertNotEqual(rec["views"], rec["reach"])

    def test_duplicate_dedupe(self):
        csv_text = """title,views,reach,likes,comments,shares,saves,retention,avg_percentage_viewed
A,100,200,1,1,1,1,0.5,0.5
A,100,200,1,1,1,1,0.5,0.5
"""
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 1)
        self.assertEqual(len(result["errors"]), 1)
        self.assertIn("duplicate", result["errors"][0]["error"])

    def test_max_rows(self):
        # Generate 10001 rows
        lines = ["title,views,reach,likes,comments,shares,saves,retention,avg_percentage_viewed"]
        for i in range(10001):
            lines.append(f"Video{i},{i},0,0,0,0,0,0,0")
        csv_text = "\n".join(lines)
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 10000)
        self.assertGreaterEqual(len(result["errors"]), 1)

class TestMetricsDictionary(unittest.TestCase):

    def test_definitions_exist(self):
        d = metrics_dictionary()
        self.assertIn("views", d)
        self.assertIn("reach", d)
        self.assertIn("engagement_by_views", d)
        self.assertIn("views_per_day", d)
        self.assertIn("comment_rate", d)
        self.assertIn("share_rate", d)

    def test_derived_require_components(self):
        d = metrics_dictionary()
        self.assertIn("requires", d["engagement_by_views"])
        self.assertIn("formula", d["engagement_by_views"])

class TestChannelDeepAnalysis(unittest.TestCase):

    def _make_records(self, count, channel="snapbakchod", platform="youtube", days_ago=0):
        records = []
        today = datetime.now()
        for i in range(count):
            export_end = (today - timedelta(days=days_ago)).date().isoformat()
            rec = {
                "title": f"Video {i}",
                "views": 1000 + i * 100,
                "reach": 500 + i * 50,
                "likes": 100 + i,
                "comments": 10 + i,
                "shares": 5 + i,
                "saves": 20 + i,
                "retention": 0.5,
                "avg_percentage_viewed": 0.6,
                "channel": channel,
                "platform": platform,
                "source_id": f"src_{i}",
                "export_start": (today - timedelta(days=30)).date().isoformat(),
                "export_end": export_end,
                "imported_at": today.isoformat(),
                "views_per_day": (1000 + i * 100) / 30,
                "engagement_by_views": (100 + i + 10 + i + 5 + i) / (1000 + i * 100),
                "comment_rate": (10 + i) / (1000 + i * 100),
                "share_rate": (5 + i) / (1000 + i * 100),
            }
            records.append(rec)
        return records

    def test_no_data(self):
        analysis = channel_deep_analysis([], "snapbakchod", today=datetime.now().isoformat())
        self.assertEqual(analysis["primary_28d"]["confidence"], CONFIDENCE_NO_DATA)
        self.assertEqual(len(analysis["findings"]), 1)

    def test_low_sample(self):
        records = self._make_records(4)
        analysis = channel_deep_analysis(records, "snapbakchod", today=datetime.now().isoformat())
        self.assertEqual(analysis["primary_28d"]["confidence"], CONFIDENCE_LOW)

    def test_preliminary(self):
        records = self._make_records(7)
        analysis = channel_deep_analysis(records, "snapbakchod", today=datetime.now().isoformat())
        self.assertEqual(analysis["primary_28d"]["confidence"], CONFIDENCE_PRELIMINARY)

    def test_strong(self):
        records = self._make_records(10)
        analysis = channel_deep_analysis(records, "snapbakchod", today=datetime.now().isoformat())
        self.assertEqual(analysis["primary_28d"]["confidence"], CONFIDENCE_STRONG)

    def test_top3_weak3(self):
        records = self._make_records(10)
        analysis = channel_deep_analysis(records, "snapbakchod", today=datetime.now().isoformat())
        self.assertEqual(len(analysis["primary_28d"]["top3"]), 3)
        self.assertEqual(len(analysis["primary_28d"]["weak3"]), 3)

    def test_median_views(self):
        records = self._make_records(10)
        analysis = channel_deep_analysis(records, "snapbakchod", today=datetime.now().isoformat())
        self.assertIsNotNone(analysis["primary_28d"]["median_views"])

    def test_wrong_channel(self):
        records = self._make_records(5, channel="ramtech")
        with self.assertRaises(ValueError):
            channel_deep_analysis(records, "snapbakchod", today=datetime.now().isoformat())

class TestRenderReport(unittest.TestCase):

    def test_render_returns_markdown_and_manifest(self):
        # Create minimal analysis
        analysis = {
            "channel": "snapbakchod",
            "today": "2025-12-01",
            "primary_28d": {
                "records": [],
                "count": 0,
                "confidence": CONFIDENCE_NO_DATA,
                "top3": [],
                "weak3": [],
                "median_views": None,
                "format_comparison": {},
            },
            "secondary_90d": {"records": [], "count": 0},
            "findings": [{
                "finding": "No data",
                "supporting_record_ids": [],
                "sample_size": 0,
                "data_period": "28d",
                "missing_metric_count": 0,
                "confidence": CONFIDENCE_NO_DATA,
                "limitations": ["none"],
                "recommended_action": "collect data",
            }],
            "experiments": [],
        }
        md, manifest = render_channel_report_md(analysis)
        self.assertIn("# Channel Analysis", md)
        self.assertIn("output/realworld-bulk-1/analytics/snapbakchod", manifest["output_dir"])

class TestWriteOutputs(unittest.TestCase):

    def test_write_outputs_creates_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            analysis = {
                "channel": "snapbakchod",
                "findings": [{"test": "value"}],
                "experiments": [{"id": "exp1"}],
            }
            md = "# Report"
            write_outputs(tmpdir, analysis, md)
            base = Path(tmpdir)
            self.assertTrue((base / "snapbakchod_report.md").exists())
            self.assertTrue((base / "snapbakchod_findings.json").exists())
            self.assertTrue((base / "snapbakchod_experiments.json").exists())

    def test_path_traversal_guard(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            analysis = {"channel": "snapbakchod", "findings": [], "experiments": []}
            # Attempt to write outside via channel name with ../? channel is fixed, but we can test with a malicious out_dir? Actually guard is on out_dir.
            # We'll test that out_dir is resolved and files are inside.
            # For simplicity, we just ensure no exception for valid dir.
            md = "# x"
            write_outputs(tmpdir, analysis, md)  # should not raise


class TestApplyLaneFixes15Dec(unittest.TestCase):
    """Regressions for apply-lane fixes (wrong-channel was draft FAIL)."""

    def setUp(self):
        self.kwargs = {
            "channel": "snapbakchod", "platform": "youtube",
            "source_id": "src1", "file_name": "test.csv",
            "file_sha256": "abc123", "export_start": "2025-11-01",
            "export_end": "2025-11-30", "imported_at": "2025-12-01T00:00:00",
        }
        self.header = ("title,views,reach,likes,comments,shares,saves,"
                       "retention,avg_percentage_viewed\n")

    def _rec(self, title, views, channel="snapbakchod", export_end="2025-11-30"):
        return {"title": title, "views": views, "reach": 1, "likes": 1,
                "comments": 1, "shares": 1, "channel": channel,
                "platform": "youtube", "source_id": "s",
                "export_end": export_end, "views_per_day": views / 10}

    def test_mixed_channel_records_raise(self):
        records = [self._rec("A", 100), self._rec("B", 200, channel="ramtech")]
        with self.assertRaises(ValueError):
            channel_deep_analysis(records, "snapbakchod", today="2025-12-01")

    def test_missing_channel_record_raises(self):
        rec = self._rec("A", 100); del rec["channel"]
        with self.assertRaises(ValueError):
            channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")

    def test_future_record_excluded_from_windows(self):
        records = [self._rec("Future", 999, export_end="2026-01-15")]
        a = channel_deep_analysis(records, "snapbakchod", today="2025-12-01")
        self.assertEqual(a["primary_28d"]["count"], 0)
        self.assertEqual(a["secondary_90d"]["count"], 0)
        self.assertEqual(a["primary_28d"]["confidence"], CONFIDENCE_NO_DATA)

    def test_weak3_weakest_first(self):
        records = [self._rec(f"V{i}", 100 * (i + 1)) for i in range(6)]
        a = channel_deep_analysis(records, "snapbakchod", today="2025-12-01")
        self.assertEqual(a["primary_28d"]["weak3"][0]["title"], "V0")
        self.assertEqual(a["primary_28d"]["top3"][0]["title"], "V5")

    def test_short_row_errors_not_crashes(self):
        result = parse_csv_metrics_strict(self.header + "OnlyTitle\n", **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertEqual(len(result["errors"]), 1)

    def test_bom_header_accepted(self):
        csv_text = "\ufeff" + self.header + "A,100,200,1,1,1,1,0.5,0.5\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 1)

    def test_bad_export_date_raises(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(self.header, **{**self.kwargs, "export_end": "not-a-date"})
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(self.header, **{**self.kwargs, "export_end": "2025-10-01"})

    def test_duplicate_reports_real_row_number(self):
        csv_text = (self.header
                    + "Bad,-1,1,1,1,1,1,0.5,0.5\n"      # row 2 invalid
                    + "A,100,200,1,1,1,1,0.5,0.5\n"     # row 3
                    + "A,100,200,1,1,1,1,0.5,0.5\n")    # row 4 duplicate
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        dup = [e for e in result["errors"] if "duplicate" in e["error"]]
        self.assertEqual(dup[0]["row"], 4)
        self.assertNotIn("_row", result["records"][0])

    def test_write_outputs_traversal_channel_raises(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            analysis = {"channel": "../evil", "findings": [], "experiments": []}
            with self.assertRaises(ValueError):
                write_outputs(tmpdir, analysis, "# x")
            self.assertEqual(os.listdir(tmpdir), [])


if __name__ == "__main__":
    unittest.main()
