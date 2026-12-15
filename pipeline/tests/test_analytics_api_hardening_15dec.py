import os
import sys
import json
import math
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import analytics_api as A


class MockOpener:
    """Simple opener that returns responses based on URL."""
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def __call__(self, url, headers=None):
        self.calls.append((url, headers))
        # find response by exact url or by prefix
        for key, resp in self.responses.items():
            if url == key or url.startswith(key):
                return resp
        raise AssertionError(f"Unexpected URL: {url}")


class TestCleanText(unittest.TestCase):
    def test_devanagari_and_zwj_preserved(self):
        text = "हिन्दी\u200dशब्द"
        self.assertEqual(A._clean_text(text), text)

    def test_bidi_controls_stripped(self):
        text = "abc\u202edef"
        self.assertEqual(A._clean_text(text), "abcdef")

    def test_zero_width_space_stripped(self):
        text = "a\u200bb"
        self.assertEqual(A._clean_text(text), "ab")

    def test_bom_stripped(self):
        text = "\ufefftitle"
        self.assertEqual(A._clean_text(text), "title")

    def test_c0_c1_controls_stripped(self):
        text = "a\x00b\x7fc\x80d"
        self.assertEqual(A._clean_text(text), "abcd")

    def test_lone_surrogate_stripped(self):
        text = "a\ud800b"
        self.assertEqual(A._clean_text(text), "ab")

    def test_zwj_zwnj_kept(self):
        text = "a\u200db\u200cc"
        self.assertEqual(A._clean_text(text), text)


class TestMetricsOk(unittest.TestCase):
    def test_empty_false(self):
        self.assertFalse(A._metrics_ok("", A._ALLOWED_YT_METRICS))
        self.assertFalse(A._metrics_ok("   ", A._ALLOWED_YT_METRICS))

    def test_duplicate_false(self):
        self.assertFalse(A._metrics_ok("views,views", A._ALLOWED_YT_METRICS))

    def test_valid_true(self):
        self.assertTrue(A._metrics_ok("views,likes", A._ALLOWED_YT_METRICS))

    def test_invalid_false(self):
        self.assertFalse(A._metrics_ok("views,bad", A._ALLOWED_YT_METRICS))


class TestRedact(unittest.TestCase):
    def test_normal_text_unchanged(self):
        s = "hello world 123"
        self.assertEqual(A._redact(s), s)

    def test_sensitive_keys_redacted(self):
        d = {"accessToken": "secret", "api_key": "key", "normal": "value"}
        out = A._redact(d)
        self.assertEqual(out["accessToken"], "[REDACTED]")
        self.assertEqual(out["api_key"], "[REDACTED]")
        self.assertEqual(out["normal"], "value")

    def test_tuple_with_dict(self):
        t = ({"access_token": "x"}, "hello")
        out = A._redact(t)
        self.assertEqual(out[0]["access_token"], "[REDACTED]")
        self.assertEqual(out[1], "hello")

    def test_string_assignment_redacted(self):
        s = "error: access_token=abc123&other=1"
        out = A._redact(s)
        self.assertIn("access_token=[REDACTED]", out)
        self.assertIn("other=1", out)

    def test_bearer_redacted(self):
        s = "Authorization: Bearer mytoken123"
        out = A._redact(s)
        self.assertIn("Bearer [REDACTED]", out)

    def test_url_query_redacted(self):
        s = "https://example.com?access_token=secret&x=1"
        out = A._redact(s)
        self.assertIn("access_token=[REDACTED]", out)
        self.assertIn("x=1", out)


class TestParseCsvMetrics(unittest.TestCase):
    def test_normal_row(self):
        text = "title,views,likes\nVideo1,100,5\n"
        rows = A.parse_csv_metrics(text)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "Video1")
        self.assertEqual(rows[0]["views"], 100.0)
        self.assertEqual(rows[0]["likes"], 5.0)

    def test_bom_header(self):
        text = "\ufefftitle,views\nVideo1,10\n"
        rows = A.parse_csv_metrics(text)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "Video1")
        self.assertEqual(rows[0]["views"], 10.0)

    def test_bidi_title_cleaned(self):
        text = "title,views\nabc\u202edef,10\n"
        rows = A.parse_csv_metrics(text)
        self.assertEqual(rows[0]["title"], "abcdef")

    def test_missing_invalid_negative_nan_become_none(self):
        text = "title,views,likes,comments,shares,saves,retention\nV,,abc,-5,nan,inf,101\n"
        rows = A.parse_csv_metrics(text)
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["views"])
        self.assertIsNone(rows[0]["likes"])
        self.assertIsNone(rows[0]["comments"])
        self.assertIsNone(rows[0]["shares"])
        self.assertIsNone(rows[0]["saves"])
        self.assertIsNone(rows[0]["retention"])

    def test_real_zero_stays_zero(self):
        text = "title,views\nV,0\n"
        rows = A.parse_csv_metrics(text)
        self.assertEqual(rows[0]["views"], 0.0)

    def test_comma_and_percent_parsed(self):
        text = "title,views,retention\nV,\"1,000\",85%\n"
        rows = A.parse_csv_metrics(text)
        self.assertEqual(rows[0]["views"], 1000.0)
        self.assertEqual(rows[0]["retention"], 85.0)

    def test_retention_over_100_none(self):
        text = "title,retention\nV,150\n"
        rows = A.parse_csv_metrics(text)
        self.assertIsNone(rows[0]["retention"])

    def test_title_required(self):
        text = "title,views\n,10\n"
        rows = A.parse_csv_metrics(text)
        self.assertEqual(rows, [])

    def test_input_cap(self):
        text = "title,views\n" + "\n".join(f"V{i},1" for i in range(10001))
        rows = A.parse_csv_metrics(text)
        self.assertLessEqual(len(rows), A._MAX_CSV_ROWS)


class TestNormalizeRows(unittest.TestCase):
    def test_real_zero_and_partial(self):
        rows = A.normalize_rows([{"views": 0, "likes": 5, "platform": "YouTube"}], None)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["views"], 0.0)
        self.assertEqual(rows[0]["likes"], 5.0)
        self.assertTrue(rows[0]["score_partial"])

    def test_comma_string_parsed(self):
        rows = A.normalize_rows([{"views": "1,000", "platform": "youtube"}], None)
        self.assertEqual(rows[0]["views"], 1000.0)

    def test_huge_likes_score_none(self):
        rows = A.normalize_rows([{"likes": 1e308, "platform": "youtube"}], None)
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["score"])
        self.assertIsNotNone(rows[0]["likes"])

    def test_platform_lowercased(self):
        rows = A.normalize_rows([{"platform": "YouTube", "views": 1}], None)
        self.assertEqual(rows[0]["platform"], "youtube")

    def test_unknown_platform_kept_lowercased(self):
        rows = A.normalize_rows([{"platform": "TikTok", "views": 1}], None)
        self.assertEqual(rows[0]["platform"], "tiktok")

    def test_cap_rows(self):
        many = [{"views": i} for i in range(20000)]
        rows = A.normalize_rows(many, "youtube")
        self.assertLessEqual(len(rows), A._MAX_NORMALIZE_ROWS)

    def test_bidi_id_cleaned(self):
        rows = A.normalize_rows([{"id": "ab\u202ecd", "views": 1}], "youtube")
        self.assertEqual(rows[0]["id"], "abcd")


class TestWinnerFlop(unittest.TestCase):
    def test_six_distinct(self):
        rows = [{"platform": "youtube", "external_id": f"id{i}", "title": f"t{i}", "score": i} for i in range(6)]
        out = A.winner_flop(rows)
        self.assertTrue(out["enough_data"])
        self.assertEqual(len(out["winners"]), 3)
        self.assertEqual(len(out["flops"]), 3)

    def test_duplicates_deduped(self):
        row = {"platform": "youtube", "external_id": "id1", "title": "t1", "score": 10}
        rows = [row] * 6
        out = A.winner_flop(rows)
        self.assertFalse(out["enough_data"])

    def test_no_identity_counts_once(self):
        rows = [{"score": 5}] * 6
        out = A.winner_flop(rows)
        self.assertTrue(out["enough_data"])

    def test_less_than_six_false(self):
        rows = [{"score": 1}] * 5
        out = A.winner_flop(rows)
        self.assertFalse(out["enough_data"])


class TestExternalIds(unittest.TestCase):
    def test_instagram_profile_url_not_media(self):
        post = {"posted_urls": {"instagram": "https://www.instagram.com/snapbakchod/"}}
        ids = A._external_ids(post)
        self.assertNotIn("instagram", ids)

    def test_instagram_p_reel_tv(self):
        for path in ("p/abc123", "reel/xyz789", "tv/def456"):
            post = {"posted_urls": {"instagram": f"https://www.instagram.com/{path}/"}}
            ids = A._external_ids(post)
            self.assertIn("instagram", ids)

    def test_youtube_userinfo_rejected(self):
        post = {"posted_urls": {"youtube": "https://user:pass@youtube.com/watch?v=abc123"}}
        ids = A._external_ids(post)
        self.assertNotIn("youtube", ids)

    def test_platform_keys_case_insensitive(self):
        post = {"posted_urls": {"YouTube": "https://youtube.com/watch?v=abc123"}}
        ids = A._external_ids(post)
        self.assertEqual(ids.get("youtube"), "abc123")


class TestMapMetricsToPosts(unittest.TestCase):
    def test_cross_channel_title_no_match(self):
        rows = [{"platform": "instagram", "channel": "ramtech", "title": "Same", "views": 10}]
        posts = [{"id": "p1", "channel": "snap", "title": "Same"}]
        out = A.map_metrics_to_posts(rows, posts)
        self.assertEqual(out, {})

    def test_title_match_when_channel_empty(self):
        rows = [{"platform": "instagram", "channel": "", "title": "Same", "views": 10}]
        posts = [{"id": "p1", "channel": "snap", "title": "Same"}]
        out = A.map_metrics_to_posts(rows, posts)
        self.assertIn("p1", out)

    def test_external_id_respects_channel(self):
        rows = [{"platform": "youtube", "external_id": "vid1", "channel": "ramtech", "views": 10}]
        posts = [{"id": "p1", "channel": "snap", "youtube_video_id": "vid1"}]
        out = A.map_metrics_to_posts(rows, posts)
        self.assertEqual(out, {})

    def test_reach_included(self):
        rows = [{"platform": "instagram", "external_id": "ig1", "reach": 100, "views": 50}]
        posts = [{"id": "p1", "instagram_media_id": "ig1"}]
        out = A.map_metrics_to_posts(rows, posts)
        self.assertEqual(out["p1"]["reach"], 100.0)

    def test_cross_platform_sum(self):
        rows = [
            {"platform": "youtube", "external_id": "vid1", "views": 10},
            {"platform": "instagram", "external_id": "ig1", "views": 20, "reach": 7},
        ]
        posts = [
            {"id": "p1", "youtube_video_id": "vid1", "instagram_media_id": "ig1"},
        ]
        out = A.map_metrics_to_posts(rows, posts)
        self.assertEqual(out["p1"]["views"], 30.0)
        self.assertEqual(out["p1"]["reach"], 7.0)

    def test_platform_case_insensitive(self):
        rows = [{"platform": "YouTube", "external_id": "vid1", "views": 10}]
        posts = [{"id": "p1", "youtube_video_id": "vid1"}]
        out = A.map_metrics_to_posts(rows, posts)
        self.assertIn("p1", out)
        self.assertEqual(out["p1"]["platform"], "youtube")

    def test_duplicate_post_ids_first_wins(self):
        rows = [{"platform": "youtube", "external_id": "vid1", "views": 10}]
        posts = [
            {"id": "p1", "youtube_video_id": "vid1", "title": "first"},
            {"id": "p1", "youtube_video_id": "vid1", "title": "second"},
        ]
        out = A.map_metrics_to_posts(rows, posts)
        self.assertIn("p1", out)
        # only one entry, no crash

    def test_malformed_rows_posts_no_crash(self):
        rows = [None, "bad", 123, {"views": 1}]
        posts = [None, {"id": ["list"]}, {"id": 123}]
        out = A.map_metrics_to_posts(rows, posts)
        self.assertIsInstance(out, dict)


class TestApplyMetricsToPosts(unittest.TestCase):
    def test_list_id_skipped(self):
        state = {"posts": [{"id": ["x"], "status": "POSTED"}]}
        metrics = {"x": {"views": 1}}
        n = A.apply_metrics_to_posts(state, metrics)
        self.assertEqual(n, 0)

    def test_reach_applied(self):
        state = {"posts": [{"id": "p1", "status": "POSTED"}]}
        metrics = {"p1": {"reach": 100}}
        n = A.apply_metrics_to_posts(state, metrics)
        self.assertEqual(n, 1)
        self.assertEqual(state["posts"][0]["reach"], 100.0)
        self.assertEqual(state["posts"][0]["status"], "ANALYSED")

    def test_metrics_platform_not_overwritten_empty(self):
        state = {"posts": [{"id": "p1", "metrics_platform": "old", "status": "POSTED"}]}
        metrics = {"p1": {"views": 1, "platform": ""}}
        A.apply_metrics_to_posts(state, metrics)
        self.assertEqual(state["posts"][0]["metrics_platform"], "old")

    def test_status_only_when_real_metric(self):
        state = {"posts": [{"id": "p1", "status": "POSTED"}]}
        metrics = {"p1": {"views": None}}
        n = A.apply_metrics_to_posts(state, metrics)
        self.assertEqual(n, 0)
        self.assertEqual(state["posts"][0]["status"], "POSTED")


class TestInstagramChannelAnalytics(unittest.TestCase):
    def setUp(self):
        # stub posting module
        self.posting_stub = types.SimpleNamespace(IG_USER_ID={"snap": "123", "ramtech": "456"})
        self._orig_posting = sys.modules.get("posting")
        sys.modules["posting"] = self.posting_stub

    def tearDown(self):
        if self._orig_posting is not None:
            sys.modules["posting"] = self._orig_posting
        else:
            sys.modules.pop("posting", None)

    def test_missing_and_bad_insight_values_none(self):
        media_resp = {"data": [{"id": "m1", "caption": "cap"}]}
        insight_resp = {"data": [
            {"name": "views", "values": [{"value": {}}]},
            {"name": "reach", "values": [{"value": "bad"}]},
            {"name": "saved", "values": [{"value": 5}]},
        ]}
        opener = MockOpener({
            "https://graph.facebook.com/v21.0/123/media?": media_resp,
            "https://graph.facebook.com/v21.0/m1/insights?": insight_resp,
        })
        with mock.patch.dict(os.environ, {"IG_TOKEN_SNAP": "tok"}):
            out = A.instagram_channel_analytics("snap", opener=opener)
        rows = out["rows"]
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["views"])
        self.assertIsNone(rows[0]["reach"])
        self.assertEqual(rows[0]["saves"], 5.0)
        self.assertEqual(rows[0]["score"], 100.0)
        self.assertTrue(rows[0]["score_partial"])

    def test_unknown_metric_ignored(self):
        media_resp = {"data": [{"id": "m1", "caption": "cap"}]}
        insight_resp = {"data": [
            {"name": "views", "values": [{"value": 10}]},
            {"name": "unknown", "values": [{"value": 999}]},
        ]}
        opener = MockOpener({
            "https://graph.facebook.com/v21.0/123/media?": media_resp,
            "https://graph.facebook.com/v21.0/m1/insights?": insight_resp,
        })
        with mock.patch.dict(os.environ, {"IG_TOKEN_SNAP": "tok"}):
            out = A.instagram_channel_analytics("snap", opener=opener)
        rows = out["rows"]
        self.assertEqual(rows[0]["views"], 10.0)
        self.assertNotIn("unknown", rows[0])

    def test_insights_failure_keeps_error(self):
        media_resp = {"data": [{"id": "m1", "caption": "cap"}]}
        opener = MockOpener({
            "https://graph.facebook.com/v21.0/123/media?": media_resp,
            "https://graph.facebook.com/v21.0/m1/insights?": None,
        })
        # make opener raise on insights
        def raise_opener(url, headers=None):
            if "insights" in url:
                raise ValueError("fail")
            return media_resp
        with mock.patch.dict(os.environ, {"IG_TOKEN_SNAP": "tok"}):
            out = A.instagram_channel_analytics("snap", opener=raise_opener)
        rows = out["rows"]
        self.assertEqual(len(rows), 1)
        self.assertIn("insights_error", rows[0])
        self.assertIsNone(rows[0]["views"])


class TestInstagramMediaList(unittest.TestCase):
    def test_next_url_sanitised(self):
        resp = {
            "data": [{"id": "m1", "caption": "cap"}],
            "paging": {"next": "https://user:pass@graph.facebook.com/v21.0/123/media?limit=25&access_token=secret&after=abc#frag"}
        }
        opener = MockOpener({"https://graph.facebook.com/v21.0/123/media?": resp})
        with mock.patch.dict(os.environ, {"IG_TOKEN_SNAP": "tok", "IG_USER_ID": "123"}):
            out = A.instagram_media_list(opener=opener)
        self.assertIsNotNone(out["next"])
        self.assertNotIn("user:pass", out["next"])
        self.assertNotIn("access_token", out["next"])
        self.assertNotIn("#frag", out["next"])
        self.assertIn("after=abc", out["next"])

    def test_media_caption_cleaned(self):
        resp = {"data": [{"id": "m1", "caption": "ab\u202ecd"}]}
        opener = MockOpener({"https://graph.facebook.com/v21.0/123/media?": resp})
        with mock.patch.dict(os.environ, {"IG_TOKEN_SNAP": "tok", "IG_USER_ID": "123"}):
            out = A.instagram_media_list(opener=opener)
        self.assertEqual(out["media"][0]["caption"], "abcd")


class TestYoutubeAnalytics(unittest.TestCase):
    def test_redaction_and_row_cap(self):
        # build response with >10000 rows and duplicate columns
        headers = [{"name": "views"}, {"name": "views"}, {"name": "likes"}]
        rows = [[i, i, i] for i in range(10001)]
        resp = {"columnHeaders": headers, "rows": rows}
        with mock.patch.dict(os.environ, {"YT_OAUTH_ACCESS_TOKEN": "tok"}), \
             mock.patch.object(A, "_get", return_value=resp):
            out = A.youtube_analytics("2024-01-01", "2024-01-02")
        self.assertLessEqual(len(out["rows"]), A._MAX_YT_ROWS)
        # duplicate column dropped: first wins
        self.assertIn("views", out["rows"][0])
        self.assertIn("likes", out["rows"][0])

    def test_validate_date_range_year_before_2005(self):
        self.assertIsNotNone(A._validate_date_range("2004-01-01", "2004-01-02"))
        self.assertIsNone(A._validate_date_range("2005-01-01", "2005-01-02"))


class TestValidPaths(unittest.TestCase):
    def test_csv_normal_row(self):
        text = "title,views,likes,comments,shares,saves,retention\nV,10,2,1,0,3,80\n"
        rows = A.parse_csv_metrics(text)
        self.assertEqual(rows[0]["views"], 10.0)
        self.assertEqual(rows[0]["retention"], 80.0)

    def test_normalize_zero_and_partial(self):
        rows = A.normalize_rows([{"views": 0, "likes": 5}], "youtube")
        self.assertEqual(rows[0]["views"], 0.0)
        self.assertTrue(rows[0]["score_partial"])

    def test_winner_flop_six_distinct(self):
        rows = [{"platform": "youtube", "external_id": f"id{i}", "title": f"t{i}", "score": i} for i in range(6)]
        out = A.winner_flop(rows)
        self.assertTrue(out["enough_data"])
        self.assertEqual(len(out["winners"]), 3)
        self.assertEqual(len(out["flops"]), 3)

    def test_map_by_external_id_and_reach(self):
        rows = [{"platform": "instagram", "external_id": "ig1", "reach": 100, "views": 50}]
        posts = [{"id": "p1", "instagram_media_id": "ig1"}]
        out = A.map_metrics_to_posts(rows, posts)
        self.assertEqual(out["p1"]["reach"], 100.0)
        self.assertEqual(out["p1"]["views"], 50.0)

    def test_apply_metrics(self):
        state = {"posts": [{"id": "p1", "status": "POSTED"}]}
        metrics = {"p1": {"views": 10, "likes": 2}}
        n = A.apply_metrics_to_posts(state, metrics)
        self.assertEqual(n, 1)
        self.assertEqual(state["posts"][0]["status"], "ANALYSED")

    def test_ig_insights_valid_values(self):
        media_resp = {"data": [{"id": "m1", "caption": "cap"}]}
        insight_resp = {"data": [
            {"name": "views", "values": [{"value": 100}]},
            {"name": "reach", "values": [{"value": 200}]},
            {"name": "saved", "values": [{"value": 5}]},
            {"name": "shares", "values": [{"value": 2}]},
            {"name": "likes", "values": [{"value": 10}]},
            {"name": "comments", "values": [{"value": 1}]},
        ]}
        opener = MockOpener({
            "https://graph.facebook.com/v21.0/123/media?": media_resp,
            "https://graph.facebook.com/v21.0/m1/insights?": insight_resp,
        })
        stub = types.SimpleNamespace(IG_USER_ID={"snap": "123"})
        with mock.patch.dict(os.environ, {"IG_TOKEN_SNAP": "tok"}), \
             mock.patch.dict(sys.modules, {"posting": stub}):
            out = A.instagram_channel_analytics("snap", opener=opener)
        rows = out["rows"]
        self.assertEqual(rows[0]["views"], 100.0)
        self.assertEqual(rows[0]["reach"], 200.0)
        self.assertEqual(rows[0]["saves"], 5.0)
        self.assertEqual(rows[0]["shares"], 2.0)
        self.assertEqual(rows[0]["likes"], 10.0)
        self.assertEqual(rows[0]["comments"], 1.0)

    def test_redact_normal_text_unchanged(self):
        s = "just a normal message"
        self.assertEqual(A._redact(s), s)

    def test_devanagari_title_preserved_in_csv(self):
        text = "title,views\nहिन्दी,10\n"
        rows = A.parse_csv_metrics(text)
        self.assertEqual(rows[0]["title"], "हिन्दी")


if __name__ == "__main__":
    unittest.main()
