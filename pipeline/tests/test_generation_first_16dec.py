"""Generation-first jaanch fix test (16 Dec 2026).

Rishabh order: Channel Manager ka asal kaam generation hai.
Fix: (1) nightly mein WEEKLY_QUEUE_ENABLED on, (2) weekly seed ke
saath asal rotating topic, (3) placeholder script render band,
(4) trending title nightly topic bane, (5) niche tag collect par.
"""
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import weekly_queue
import generation_jobs


class TestWeeklySeedTopic(unittest.TestCase):
    def test_quota_6_6_8(self):
        self.assertEqual(weekly_queue._WEEKLY_TARGETS["editing"],
                         {"reels": 6})
        self.assertEqual(weekly_queue._WEEKLY_TARGETS["ramtech"],
                         {"reels": 6})
        self.assertEqual(weekly_queue._WEEKLY_TARGETS["snap"],
                         {"shayari": 3, "comedy": 4, "song_master": 1})

    def test_seed_has_real_rotating_topic(self):
        plan = weekly_queue.compute_weekly_plan(
            {"posts": []}, {"WEEKLY_QUEUE_ENABLED": "true"})
        self.assertEqual(len(plan), 20)  # 8 + 6 + 6
        for job in plan:
            self.assertTrue(job["topic"].strip(), job["id"])
            self.assertNotIn("SEED PENDING", job["topic"])
        editing_topics = [j["topic"] for j in plan
                          if j["channel"] == "editing"]
        self.assertEqual(len(set(editing_topics)), 6)


class TestPlaceholderNeverRenders(unittest.TestCase):
    def test_seed_placeholder_lines_cleared(self):
        item = {
            "id": "editing-reels-2026-W51-0", "channel": "editing",
            "generation_kind": "reel", "reel_kind": "editing",
            "seed_placeholder": True,
            "topic": "portrait photo colour grade before after",
            "script": "SEED PENDING — asal reels script abhi bana "
                      "nahi hai",
        }
        captured = {}

        def fake_script_lines(job, history=None, hook=None):
            captured["topic"] = job.get("topic")
            captured["lines"] = job.get("lines")
            return (["Ye thi raw photo", "Ye hai edited wali",
                     "Farak saaf dikh raha hai"], "test")

        def fake_render(job, lines, out_dir, audio_path=None):
            captured["render_lines"] = list(lines)
            return {"status": "blocked-quality",
                    "quality": {"reasons": ["test-stop"]},
                    "file": ""}

        with patch("reel_factory.script_lines", fake_script_lines), \
                patch("reel_factory.render_with_meta", fake_render):
            out = generation_jobs._run_reel(item, "/tmp", {})
        self.assertEqual(captured["topic"],
                         "portrait photo colour grade before after")
        self.assertFalse(captured["lines"])
        for ln in captured["render_lines"]:
            self.assertNotIn("SEED PENDING", ln)
        self.assertEqual(out["generation_status"], "blocked")


class TestNightlyWorkflowFlags(unittest.TestCase):
    def test_weekly_and_research_flags_on(self):
        path = os.path.join(os.path.dirname(__file__), "..", "..",
                            ".github", "workflows", "nightly.yml")
        with open(path, encoding="utf-8") as f:
            yml = f.read()
        self.assertIn('WEEKLY_QUEUE_ENABLED: "true"', yml)
        self.assertIn('RESEARCH_LOOP_ENABLED: "1"', yml)
        self.assertIn('POSTING_ENABLED: "false"', yml)


class TestTrendingTopicFeed(unittest.TestCase):
    def test_niche_tag_and_topic(self):
        import official_trends
        rows = [{"source": "youtube-data-api", "topic": "Viral Shayari",
                 "views": 1000}]
        with patch.object(official_trends, "google_trends_in",
                          return_value=[]), \
                patch.object(official_trends, "youtube_search",
                             return_value=[dict(r) for r in rows]), \
                patch.object(official_trends, "saved_links",
                             return_value=[]):
            out = official_trends.collect(
                queries=("hindi shayari reel",))
        tagged = [r for r in out if r.get("niche_channel") == "snap"]
        self.assertEqual(len(tagged), 1)
        self.assertEqual(tagged[0]["topic"], "Viral Shayari")


if __name__ == "__main__":
    unittest.main()
