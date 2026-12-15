# test_analytics_learning.py
import sys
import os
import unittest
from datetime import datetime, timezone, timedelta

# Insert pipeline directory into path
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import analytics_learning as al


class TestPlatformApplicability(unittest.TestCase):
    """Regression tests for the platform applicability fix."""

    def test_youtube_views_present_reach_absent_ok(self):
        row = {
            "platform": "youtube",
            "channel": "snap",
            "views": 100,
            "fetched_at": "2025-01-01T00:00:00Z",
        }
        snap = al.normalize_snapshot(row, now="2025-01-01T01:00:00Z")
        self.assertTrue(snap["ok"])
        self.assertEqual(snap["metrics"]["views"], 100)
        self.assertIsNone(snap["metrics"]["reach"])
        self.assertNotIn("reach: platform youtube par applicable nahi", snap["problems"])

    def test_youtube_reach_present_problem(self):
        row = {
            "platform": "youtube",
            "channel": "snap",
            "views": 100,
            "reach": 50,
            "fetched_at": "2025-01-01T00:00:00Z",
        }
        snap = al.normalize_snapshot(row, now="2025-01-01T01:00:00Z")
        self.assertFalse(snap["ok"])
        self.assertIsNone(snap["metrics"]["reach"])
        self.assertIn("reach: platform youtube par applicable nahi", snap["problems"])

    def test_instagram_watch_time_hours_present_problem(self):
        row = {
            "platform": "instagram",
            "channel": "snap",
            "views": 100,
            "watch_time_hours": 5,
            "fetched_at": "2025-01-01T00:00:00Z",
        }
        snap = al.normalize_snapshot(row, now="2025-01-01T01:00:00Z")
        self.assertFalse(snap["ok"])
        self.assertIsNone(snap["metrics"]["watch_time_hours"])
        self.assertIn("watch_time_hours: platform instagram par applicable nahi", snap["problems"])

    def test_instagram_reach_present_ok(self):
        row = {
            "platform": "instagram",
            "channel": "snap",
            "views": 100,
            "reach": 50,
            "fetched_at": "2025-01-01T00:00:00Z",
        }
        snap = al.normalize_snapshot(row, now="2025-01-01T01:00:00Z")
        self.assertTrue(snap["ok"])
        self.assertEqual(snap["metrics"]["reach"], 50)
        self.assertEqual(snap["metrics"]["views"], 100)

    def test_youtube_watch_time_hours_present_ok(self):
        row = {
            "platform": "youtube",
            "channel": "snap",
            "views": 100,
            "watch_time_hours": 5,
            "fetched_at": "2025-01-01T00:00:00Z",
        }
        snap = al.normalize_snapshot(row, now="2025-01-01T01:00:00Z")
        self.assertTrue(snap["ok"])
        self.assertEqual(snap["metrics"]["watch_time_hours"], 5)

    def test_unknown_platform_no_applicability_check(self):
        row = {
            "platform": "tiktok",
            "channel": "snap",
            "views": 100,
            "reach": 50,
            "fetched_at": "2025-01-01T00:00:00Z",
        }
        snap = al.normalize_snapshot(row, now="2025-01-01T01:00:00Z")
        self.assertFalse(snap["ok"])
        self.assertIsNone(snap["platform"])
        # Both metrics processed normally, no applicability problem
        self.assertEqual(snap["metrics"]["views"], 100)
        self.assertEqual(snap["metrics"]["reach"], 50)
        self.assertNotIn("reach: platform None par applicable nahi", snap["problems"])


class TestNormalizeSnapshotBasics(unittest.TestCase):
    def test_missing_metric_none(self):
        row = {"platform": "youtube", "channel": "snap",
               "fetched_at": "2025-01-01T00:00:00Z"}
        snap = al.normalize_snapshot(row, now="2025-01-01T01:00:00Z")
        self.assertTrue(snap["ok"])
        for m in al.METRICS:
            self.assertIsNone(snap["metrics"][m])

    def test_zero_preserved(self):
        row = {"platform": "youtube", "channel": "snap", "views": 0,
               "fetched_at": "2025-01-01T00:00:00Z"}
        snap = al.normalize_snapshot(row, now="2025-01-01T01:00:00Z")
        self.assertTrue(snap["ok"])
        self.assertEqual(snap["metrics"]["views"], 0)

    def test_alias_handling(self):
        row = {"platform": "youtube", "channel": "snap", "saved": 3,
               "estimatedMinutesWatched": 120,
               "fetched_at": "2025-01-01T00:00:00Z"}
        snap = al.normalize_snapshot(row, now="2025-01-01T01:00:00Z")
        self.assertTrue(snap["ok"])
        self.assertEqual(snap["metrics"]["saves"], 3)
        self.assertEqual(snap["metrics"]["watch_time_hours"], 2.0)

    def test_bad_number_problem(self):
        row = {"platform": "youtube", "channel": "snap", "views": "abc",
               "fetched_at": "2025-01-01T00:00:00Z"}
        snap = al.normalize_snapshot(row, now="2025-01-01T01:00:00Z")
        self.assertFalse(snap["ok"])
        self.assertIsNone(snap["metrics"]["views"])

    def test_stale_future(self):
        row = {"platform": "youtube", "channel": "snap",
               "fetched_at": "2025-01-01T00:00:00Z"}
        snap = al.normalize_snapshot(row, now="2025-01-04T02:00:00Z")
        self.assertTrue(snap["stale"])
        self.assertGreater(snap["age_hours"], 48)

    def test_no_fetched_at_stale(self):
        row = {"platform": "youtube", "channel": "snap"}
        snap = al.normalize_snapshot(row, now="2025-01-01T01:00:00Z")
        self.assertTrue(snap["stale"])
        self.assertIsNone(snap["age_hours"])
        self.assertFalse(snap["ok"])


class TestMergeSnapshots(unittest.TestCase):
    def test_merge_keeps_old_when_new_none(self):
        old = {"metrics": {"views": 100}, "ok": True, "stale": False,
               "problems": []}
        new = {"metrics": {"views": None}, "ok": True, "stale": False,
               "problems": []}
        merged = al.merge_snapshots(old, new)
        self.assertEqual(merged["metrics"]["views"], 100)
        self.assertIn("views", merged["carried_forward"])

    def test_merge_new_overrides(self):
        old = {"metrics": {"views": 100}, "ok": True, "stale": False,
               "problems": []}
        new = {"metrics": {"views": 200}, "ok": True, "stale": False,
               "problems": []}
        merged = al.merge_snapshots(old, new)
        self.assertEqual(merged["metrics"]["views"], 200)
        self.assertEqual(merged["carried_forward"], [])


class TestGroupLearning(unittest.TestCase):
    def test_small_sample_low_confidence(self):
        posts = [{"channel": "snap", "views": 10, "retention": 50}]
        res = al.group_learning(posts)
        self.assertEqual(res["groups"]["channel"]["snap"]["confidence"], "low")
        self.assertFalse(res["groups"]["channel"]["snap"]["claim_allowed"])

    def test_large_sample_ok_confidence(self):
        posts = [{"channel": "snap", "views": 10, "retention": 50}
                 for _ in range(6)]
        res = al.group_learning(posts)
        self.assertEqual(res["groups"]["channel"]["snap"]["confidence"], "ok")
        self.assertTrue(res["groups"]["channel"]["snap"]["claim_allowed"])


class TestWeaknesses(unittest.TestCase):
    def test_retention_low(self):
        posts = [{"views": 100, "retention": 30} for _ in range(6)]
        weaknesses = al.detect_weaknesses(posts)
        codes = [w["code"] for w in weaknesses]
        self.assertIn("retention_low", codes)

    def test_views_without_subscribers(self):
        posts = [{"views": 2000, "subscribers_gained": 0} for _ in range(6)]
        weaknesses = al.detect_weaknesses(posts)
        codes = [w["code"] for w in weaknesses]
        self.assertIn("views_without_subscribers", codes)

    def test_publishing_permission_always_false(self):
        posts = [{"views": 100, "retention": 30} for _ in range(6)]
        weaknesses = al.detect_weaknesses(posts)
        for w in weaknesses:
            self.assertFalse(w["publishing_permission"])


class TestExperiments(unittest.TestCase):
    def test_experiment_fields(self):
        weaknesses = [{"code": "retention_low", "confidence": "ok"}]
        experiments = al.improvement_experiments(weaknesses)
        self.assertEqual(len(experiments), 1)
        exp = experiments[0]
        self.assertEqual(exp["variable"], "hook")
        self.assertEqual(exp["status"], "IDEA_ONLY")
        self.assertFalse(exp["publishing_permission"])
        self.assertTrue(exp["novelty_check_required"])

    def test_duplicate_codes_dropped(self):
        weaknesses = [{"code": "retention_low", "confidence": "ok"},
                      {"code": "retention_low", "confidence": "ok"}]
        experiments = al.improvement_experiments(weaknesses)
        self.assertEqual(len(experiments), 1)


class TestCompetitorInputs(unittest.TestCase):
    def test_competitor_parse(self):
        collect = [{"title": "How to edit", "source": "yt",
                    "channel": "tech", "views": 1000}]
        out = al.competitor_inputs(collect)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["title"], "How to edit")
        self.assertEqual(out[0]["views"], 1000)
        self.assertFalse(out[0]["publishing_permission"])

    def test_competitor_redact_secrets(self):
        collect = [{"title": "api_key=secret123", "source": "yt"}]
        out = al.competitor_inputs(collect)
        self.assertIn("[REDACTED]", out[0]["title"])


class TestDashboardReport(unittest.TestCase):
    def test_dashboard_report_permission_false(self):
        report = al.dashboard_report([])
        self.assertFalse(report["publishing_permission"])
        self.assertEqual(report["total_posts"], 0)
        self.assertEqual(report["stale_snapshots"], 0)


if __name__ == "__main__":
    unittest.main()
