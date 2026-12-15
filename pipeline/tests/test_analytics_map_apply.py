import unittest
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import analytics_api as _A
map_metrics_to_posts=_A.map_metrics_to_posts
apply_metrics_to_posts=_A.apply_metrics_to_posts


class TestMapMetricsToPosts(unittest.TestCase):
    """map_metrics_to_posts ke liye offline tests."""

    def setUp(self):
        self.posts = [
            {"id": "p1", "title": "Video A", "youtube_video_id": "yt1"},
            {"id": "p2", "title": "Video B", "instagram_media_id": "ig1"},
            {"id": "p3", "title": "Video C", "youtube_video_id": "yt2",
             "instagram_media_id": "ig2"},
        ]

    def test_missing_metric_is_none_not_zero(self):
        rows = [{"platform": "youtube", "external_id": "yt1", "views": "100"}]
        result = map_metrics_to_posts(rows, self.posts)
        m = result["p1"]
        self.assertEqual(m["views"], 100.0)
        self.assertIsNone(m["likes"])
        self.assertIsNone(m["comments"])
        self.assertIsNone(m["retention"])
        self.assertIsNone(m["watch_time_hours"])

    def test_actual_zero_stays_zero(self):
        rows = [{"platform": "youtube", "external_id": "yt1", "views": "0"}]
        result = map_metrics_to_posts(rows, self.posts)
        self.assertEqual(result["p1"]["views"], 0.0)

    def test_bool_metric_is_none(self):
        rows = [{"platform": "youtube", "external_id": "yt1", "likes": True}]
        result = map_metrics_to_posts(rows, self.posts)
        self.assertIsNone(result["p1"]["likes"])

    def test_negative_metric_is_none(self):
        rows = [{"platform": "youtube", "external_id": "yt1", "views": "-5"}]
        result = map_metrics_to_posts(rows, self.posts)
        self.assertIsNone(result["p1"]["views"])

    def test_nan_inf_metric_is_none(self):
        for bad in ("nan", "inf", "-inf"):
            rows = [{"platform": "youtube", "external_id": "yt1", "views": bad}]
            result = map_metrics_to_posts(rows, self.posts)
            self.assertIsNone(result["p1"]["views"])

    def test_retention_over_100_is_none_not_clamped(self):
        rows = [{"platform": "youtube", "external_id": "yt1", "retention": "250"}]
        result = map_metrics_to_posts(rows, self.posts)
        self.assertIsNone(result["p1"]["retention"])

    def test_duplicate_same_platform_last_wins(self):
        rows = [
            {"platform": "youtube", "external_id": "yt1", "views": "100"},
            {"platform": "youtube", "external_id": "yt1", "views": "150"},
        ]
        result = map_metrics_to_posts(rows, self.posts)
        self.assertEqual(result["p1"]["views"], 150.0)

    def test_cross_platform_counts_sum(self):
        rows = [
            {"platform": "youtube", "external_id": "yt2", "views": "100"},
            {"platform": "instagram", "external_id": "ig2", "views": "50"},
        ]
        result = map_metrics_to_posts(rows, self.posts)
        self.assertEqual(result["p3"]["views"], 150.0)

    def test_cross_platform_watch_time_sums(self):
        rows = [
            {"platform": "youtube", "external_id": "yt2", "watch_time_hours": "10"},
            {"platform": "instagram", "external_id": "ig2", "watch_time_hours": "5"},
        ]
        result = map_metrics_to_posts(rows, self.posts)
        self.assertEqual(result["p3"]["watch_time_hours"], 15.0)

    def test_retention_views_weighted_average(self):
        rows = [
            {"platform": "youtube", "external_id": "yt2", "views": "100", "retention": "60"},
            {"platform": "instagram", "external_id": "ig2", "views": "300", "retention": "40"},
        ]
        result = map_metrics_to_posts(rows, self.posts)
        # (60*100 + 40*300) / 400 = 45
        self.assertAlmostEqual(result["p3"]["retention"], 45.0)

    def test_retention_only_one_platform_has_it(self):
        rows = [
            {"platform": "youtube", "external_id": "yt2", "views": "100", "retention": "60"},
            {"platform": "instagram", "external_id": "ig2", "views": "300"},
        ]
        result = map_metrics_to_posts(rows, self.posts)
        self.assertEqual(result["p3"]["retention"], 60.0)

    def test_retention_both_missing(self):
        rows = [
            {"platform": "youtube", "external_id": "yt2", "views": "100"},
            {"platform": "instagram", "external_id": "ig2", "views": "300"},
        ]
        result = map_metrics_to_posts(rows, self.posts)
        self.assertIsNone(result["p3"]["retention"])

    def test_title_match_unique(self):
        rows = [{"platform": "youtube", "title": "Video A", "views": "100"}]
        result = map_metrics_to_posts(rows, self.posts)
        self.assertEqual(result["p1"]["views"], 100.0)

    def test_ambiguous_external_id_ignored(self):
        posts = [
            {"id": "p1", "title": "A", "youtube_video_id": "same"},
            {"id": "p2", "title": "B", "youtube_video_id": "same"},
        ]
        rows = [{"platform": "youtube", "external_id": "same", "views": "100"}]
        result = map_metrics_to_posts(rows, posts)
        self.assertEqual(result, {})

    def test_empty_rows_returns_empty(self):
        self.assertEqual(map_metrics_to_posts([], self.posts), {})


class TestApplyMetricsToPosts(unittest.TestCase):
    """apply_metrics_to_posts ke liye offline tests."""

    def test_none_metric_does_not_touch_post(self):
        state = {"posts": [{"id": "p1", "status": "POSTED", "views": 50}]}
        metrics = {"p1": {"views": None, "likes": None}}
        n = apply_metrics_to_posts(state, metrics)
        self.assertEqual(n, 0)
        p = state["posts"][0]
        self.assertEqual(p["views"], 50)
        self.assertEqual(p["status"], "POSTED")
        self.assertNotIn("metrics_platform", p)

    def test_actual_metric_updates_status(self):
        state = {"posts": [{"id": "p1", "status": "POSTED"}]}
        metrics = {"p1": {"views": 100, "platform": "youtube", "external_id": "yt1"}}
        n = apply_metrics_to_posts(state, metrics)
        self.assertEqual(n, 1)
        p = state["posts"][0]
        self.assertEqual(p["views"], 100)
        self.assertEqual(p["status"], "ANALYSED")
        self.assertEqual(p["metrics_platform"], "youtube")
        self.assertEqual(p["metrics_external_id"], "yt1")

    def test_already_analysed_stays_analysed(self):
        state = {"posts": [{"id": "p1", "status": "ANALYSED"}]}
        metrics = {"p1": {"views": 100}}
        n = apply_metrics_to_posts(state, metrics)
        self.assertEqual(n, 1)
        self.assertEqual(state["posts"][0]["status"], "ANALYSED")

    def test_wrong_shape_no_crash(self):
        self.assertEqual(apply_metrics_to_posts("bad", {"p1": {"views": 1}}), 0)
        self.assertEqual(apply_metrics_to_posts({"posts": []}, "bad"), 0)
        self.assertEqual(apply_metrics_to_posts(None, None), 0)

    def test_zero_metric_is_applied(self):
        state = {"posts": [{"id": "p1", "status": "POSTED", "views": 50}]}
        metrics = {"p1": {"views": 0}}
        n = apply_metrics_to_posts(state, metrics)
        self.assertEqual(n, 1)
        self.assertEqual(state["posts"][0]["views"], 0)
        self.assertEqual(state["posts"][0]["status"], "ANALYSED")

    def test_retention_over_100_skipped_in_apply(self):
        state = {"posts": [{"id": "p1", "status": "POSTED"}]}
        metrics = {"p1": {"retention": 250}}
        n = apply_metrics_to_posts(state, metrics)
        self.assertEqual(n, 0)
        self.assertNotIn("retention", state["posts"][0])
        self.assertEqual(state["posts"][0]["status"], "POSTED")

    def test_bool_metric_skipped(self):
        state = {"posts": [{"id": "p1", "status": "POSTED", "likes": 5}]}
        metrics = {"p1": {"likes": True}}
        n = apply_metrics_to_posts(state, metrics)
        self.assertEqual(n, 0)
        self.assertEqual(state["posts"][0]["likes"], 5)
        self.assertEqual(state["posts"][0]["status"], "POSTED")



class TestPlatformsList(unittest.TestCase):
    def test_platforms_list(self):
        posts=[{"id":"p3","title":"C","youtube_video_id":"yt2","instagram_media_id":"ig2"}]
        rows=[{"platform":"youtube","external_id":"yt2","views":100},
              {"platform":"instagram","external_id":"ig2","views":50}]
        m=map_metrics_to_posts(rows,posts)["p3"]
        self.assertEqual(m["platforms"],["youtube","instagram"])

if __name__ == "__main__":
    unittest.main()
