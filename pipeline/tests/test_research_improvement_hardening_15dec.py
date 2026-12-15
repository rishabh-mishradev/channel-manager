import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import unittest
from datetime import date, datetime, timedelta
import research_improvement as RI

class TestHardening(unittest.TestCase):

    def test_channel_invalid(self):
        with self.assertRaises(ValueError):
            RI.build_research_brief("invalid")
        with self.assertRaises(ValueError):
            RI.build_research_brief(123)
        with self.assertRaises(ValueError):
            RI.build_research_brief(None)

    def test_today_default(self):
        brief = RI.build_research_brief("snap", today=None)
        self.assertEqual(brief["generated_on"], date.today().isoformat())

    def test_today_invalid(self):
        with self.assertRaises(ValueError):
            RI.build_research_brief("snap", today="not-a-date")

    def test_max_topics_clamp(self):
        for bad in [True, False, None, "abc", -5, 100, 2.7]:
            brief = RI.build_research_brief("snap", max_topics=bad)
            self.assertLessEqual(len(brief["topic_candidates"]), 5)
            self.assertGreaterEqual(len(brief["topic_candidates"]), 0)
        brief = RI.build_research_brief("snap", max_topics=3)
        self.assertLessEqual(len(brief["topic_candidates"]), 3)

    def test_non_list_inputs_treated_empty(self):
        brief = RI.build_research_brief("snap", trends="abc", competitor_rows=123,
                                        analytics_rows={"a":1}, history_topics=5)
        self.assertEqual(brief["source_status"]["trends"]["total"], 0)
        self.assertEqual(brief["source_status"]["competitors"]["total"], 0)
        self.assertEqual(brief["source_status"]["analytics"]["total"], 0)
        self.assertEqual(brief["source_status"]["history_topics"]["total"], 0)
        self.assertIn("trends: no data available", brief["data_gaps"])
        self.assertIn("competitors: no data available", brief["data_gaps"])
        self.assertIn("analytics: no data available", brief["data_gaps"])
        self.assertIn("history_topics: no data available", brief["data_gaps"])

    def test_own_lessons_invalid_channel(self):
        res = RI.own_lessons([], 123)
        self.assertEqual(res["sample_size"], 0)
        self.assertEqual(res["confidence"], 0.0)
        self.assertEqual(res["winners"], [])
        self.assertEqual(res["flops"], [])

    def test_own_lessons_non_list_rows(self):
        res = RI.own_lessons("not-list", "snap")
        self.assertEqual(res["sample_size"], 0)

    def test_rank_non_list_rows(self):
        self.assertEqual(RI.rank_competitor_signals("abc"), [])
        self.assertEqual(RI.rank_competitor_signals(123), [])
        self.assertEqual(RI.rank_competitor_signals(None), [])

    def test_future_competitor_not_fresh(self):
        today = date.today()
        future = (today + timedelta(days=5)).isoformat()
        rows = [{"title":"Future video","views":1000,"published_at":future,"source":"youtube-data-api"}]
        ranked = RI.rank_competitor_signals(rows, today=today)
        self.assertEqual(len(ranked), 1)
        self.assertEqual(ranked[0]["freshness"], "future")
        self.assertIsNone(ranked[0]["age_days"])
        self.assertIsNone(ranked[0]["views_per_day"])
        self.assertNotIn("age_decay", ranked[0]["score_parts"])
        self.assertNotIn("views_per_day", ranked[0]["score_parts"])
        # collection freshness unknown
        brief = RI.build_research_brief("snap", competitor_rows=rows, today=today)
        self.assertEqual(brief["freshness"]["competitors"], "unknown")

    def test_negative_counts_dropped(self):
        rows = [{"title":"Neg","views":-5,"likes":-1,"comments":-2,"source":"youtube-data-api"}]
        ranked = RI.rank_competitor_signals(rows)
        self.assertEqual(len(ranked), 1)
        self.assertNotIn("views", ranked[0])
        self.assertNotIn("likes", ranked[0])
        self.assertNotIn("comments", ranked[0])

    def test_huge_counts_capped(self):
        rows = [{"title":"Huge","views":"1e30","source":"youtube-data-api"}]
        ranked = RI.rank_competitor_signals(rows)
        self.assertEqual(ranked[0]["views"], 10**12)

    def test_analytics_whitelist(self):
        # Need at least 6 scored rows for winners to exist.
        base = {"channel":"snap","platform":"youtube","title":"My video",
                "views":100,"likes":10,"comments":2,"shares":1,"saves":0,
                "subscribers":5,"retention":50.0,"avg_percentage_viewed":0.5,
                "watch_time_hours":1.5,"published_at":"2024-01-01","score":0.8,
                "note":"secret","api_key":"sk-" + "12345678901234567890"}
        rows = []
        for i in range(1, 7):
            row = dict(base)
            row["id"] = i
            row["title"] = f"My video {i}"
            rows.append(row)
        res = RI.own_lessons(rows, "snap")
        self.assertEqual(res["sample_size"], 6)
        winner = res["winners"][0]
        self.assertNotIn("note", winner)
        self.assertNotIn("api_key", winner)
        self.assertIn("title", winner)
        self.assertIn("views", winner)

    def test_analytics_missing_id_skip(self):
        row = {"channel":"snap","title":"No id","views":100}
        res = RI.own_lessons([row], "snap")
        self.assertEqual(res["sample_size"], 0)

    def test_analytics_id_bool_skip(self):
        row = {"id":True,"channel":"snap","title":"Bool id","views":100}
        res = RI.own_lessons([row], "snap")
        self.assertEqual(res["sample_size"], 0)

    def test_analytics_retention_range(self):
        rows = [
            {"id":1,"channel":"snap","title":"A","views":100,"retention":150},
            {"id":2,"channel":"snap","title":"B","views":100,"retention":-10},
            {"id":3,"channel":"snap","title":"C","views":100,"retention":50},
        ]
        res = RI.own_lessons(rows, "snap")
        self.assertEqual(res["sample_size"], 3)
        # only valid retention kept
        for r in res["winners"] + res["flops"]:
            self.assertNotIn("retention", r)

    def test_analytics_watch_time_negative_drop(self):
        # Need at least 6 scored rows for winners to exist.
        rows = []
        for i in range(1, 7):
            rows.append({"id":i,"channel":"snap","title":f"Video {i}","views":100})
        # Make the first row have negative watch_time_hours.
        rows[0]["watch_time_hours"] = -5
        res = RI.own_lessons(rows, "snap")
        self.assertEqual(res["sample_size"], 6)
        self.assertNotIn("watch_time_hours", res["winners"][0])

    def test_duplicate_competitors_dedupe(self):
        rows = [
            {"title":"Same","video_id":"v1","views":100,"source":"youtube-data-api"},
            {"title":"Same","video_id":"v1","views":200,"source":"youtube-data-api"},
            {"title":"Same","video_id":"v1","views":50,"source":"youtube-data-api"},
        ]
        ranked = RI.rank_competitor_signals(rows)
        self.assertEqual(len(ranked), 1)
        self.assertEqual(ranked[0]["views"], 200)

    def test_duplicate_competitors_no_video_id(self):
        rows = [
            {"title":"Same","channel":"chan","published_at":"2024-01-01","views":100,"source":"youtube-data-api"},
            {"title":"Same","channel":"chan","published_at":"2024-01-01","views":150,"source":"youtube-data-api"},
        ]
        ranked = RI.rank_competitor_signals(rows)
        self.assertEqual(len(ranked), 1)
        self.assertEqual(ranked[0]["views"], 150)

    def test_data_gap_history_wording(self):
        brief = RI.build_research_brief("snap", history_topics=[])
        self.assertIn("history_topics: no data available", brief["data_gaps"])

    def test_topic_similarity_non_str(self):
        self.assertEqual(RI.topic_similarity(123, "abc"), 0.0)
        self.assertEqual(RI.topic_similarity("abc", None), 0.0)

    def test_valid_regression_basic(self):
        trends = [{"source":"google-trends-rss","topic":"shayari love","channel":"snap"}]
        comp = [{"title":"Best shayari","views":1000,"likes":100,"comments":10,
                 "published_at":"2024-01-01","source":"youtube-data-api"}]
        analytics = [{"id":1,"channel":"snap","title":"My video","views":500,
                      "likes":50,"comments":5,"shares":2,"saves":1,"subscribers":10,
                      "retention":60.0,"watch_time_hours":2.0}]
        hist = [{"topic":"old shayari","published_at":"2023-12-01"}]
        brief = RI.build_research_brief("snap", trends=trends, competitor_rows=comp,
                                        analytics_rows=analytics, history_topics=hist)
        self.assertEqual(brief["status"], "IDEA_ONLY")
        self.assertFalse(brief["publishing_permission"])
        self.assertGreater(len(brief["topic_candidates"]), 0)
        self.assertEqual(brief["source_status"]["trends"]["ok"], 1)
        self.assertEqual(brief["source_status"]["competitors"]["ok"], 1)
        self.assertEqual(brief["source_status"]["analytics"]["ok"], 1)
        self.assertEqual(brief["source_status"]["history_topics"]["ok"], 1)

    def test_build_all_briefs_non_dict_inputs(self):
        out = RI.build_all_briefs(competitor_by_channel="x", history_by_channel=123,
                                  analytics_rows="y")
        self.assertEqual(set(out.keys()), set(RI.CHANNELS))
        for ch in RI.CHANNELS:
            self.assertEqual(out[ch]["source_status"]["competitors"]["total"], 0)
            self.assertEqual(out[ch]["source_status"]["history_topics"]["total"], 0)
            self.assertEqual(out[ch]["source_status"]["analytics"]["total"], 0)

    def test_publishing_permission_always_false(self):
        brief = RI.build_research_brief("snap")
        self.assertFalse(brief["publishing_permission"])
        self.assertEqual(brief["status"], "IDEA_ONLY")


if __name__ == "__main__":
    unittest.main()
