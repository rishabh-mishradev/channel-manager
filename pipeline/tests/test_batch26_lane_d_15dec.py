# Batch26 lane D: analytics threshold calibration + competitor research loop.
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), ".."))
import unittest

import analytics_learning as al
import dynamic_prompt_engine as dpe
import official_trends as ot


def snap(channel="snap", age=1.0, stale=False, **metrics):
    base = {m: None for m in al.METRICS}
    base.update(metrics)
    return {"channel": channel, "age_hours": age, "stale": stale,
            "metrics": base}


class TestCalibrate(unittest.TestCase):
    def test_small_sample_no_claim(self):
        r = al.calibrate_channel_thresholds(
            [snap(views=100 * i) for i in range(5)], "snap")
        v = r["metrics"]["views"]
        self.assertIsNone(v["threshold"])
        self.assertEqual(v["confidence"], "low")
        self.assertFalse(v["claim_allowed"])
        self.assertFalse(r["publishing_permission"])

    def test_null_never_zero_real_zero_kept(self):
        rows = [snap(views=None) for _ in range(3)] + \
               [snap(views=0) for _ in range(6)]
        v = al.calibrate_channel_thresholds(rows, "snap")["metrics"]["views"]
        self.assertEqual(v["n"], 6)
        self.assertEqual(v["null_skipped"], 3)
        self.assertEqual(v["threshold"], 0)

    def test_stale_and_age_unknown_excluded(self):
        rows = [snap(views=10) for _ in range(6)] + \
               [snap(views=99999, age=100), snap(views=99999, stale=True),
                snap(views=99999, age=None), snap(views=99999, age=-5)]
        r = al.calibrate_channel_thresholds(rows, "snap")
        self.assertEqual(r["excluded_stale"], 4)
        self.assertEqual(r["metrics"]["views"]["threshold"], 10)

    def test_channels_separate_and_views_reach_separate(self):
        rows = [snap("snap", views=100, reach=5) for _ in range(6)] + \
               [snap("ramtech", views=9000, reach=7) for _ in range(6)]
        s = al.calibrate_channel_thresholds(rows, "snap")
        t = al.calibrate_channel_thresholds(rows, "ramtech")
        self.assertEqual(s["metrics"]["views"]["threshold"], 100)
        self.assertEqual(t["metrics"]["views"]["threshold"], 9000)
        self.assertEqual(s["metrics"]["reach"]["threshold"], 5)
        self.assertEqual(s["excluded_other_channel"], 6)

    def test_confident_sample_and_percentiles(self):
        rows = [snap(views=i * 10) for i in range(30)]
        v = al.calibrate_channel_thresholds(rows, "snap")["metrics"]["views"]
        self.assertEqual(v["confidence"], "ok")
        self.assertTrue(v["claim_allowed"])
        self.assertLess(v["flop_threshold"], v["threshold"])
        self.assertLess(v["threshold"], v["winner_threshold"])

    def test_provisional_between_min_and_confident(self):
        rows = [snap(views=50) for _ in range(10)]
        v = al.calibrate_channel_thresholds(rows, "snap")["metrics"]["views"]
        self.assertEqual(v["threshold"], 50)
        self.assertEqual(v["confidence"], "low")
        self.assertFalse(v["claim_allowed"])

    def test_unknown_channel_and_bad_input(self):
        with self.assertRaises(ValueError):
            al.calibrate_channel_thresholds([], "unknown")
        with self.assertRaises(TypeError):
            al.calibrate_channel_thresholds("nope", "snap")
        r = al.calibrate_channel_thresholds(None, "snap")
        self.assertIsNone(r["metrics"]["views"]["threshold"])

    def test_bool_metric_not_counted(self):
        rows = [snap(views=True) for _ in range(6)]
        v = al.calibrate_channel_thresholds(rows, "snap")["metrics"]["views"]
        self.assertEqual(v["n"], 0)
        self.assertIsNone(v["threshold"])

    def test_dashboard_has_thresholds(self):
        rep = al.dashboard_report([], snapshots=[snap(views=10)] * 6)
        self.assertIn("thresholds", rep)
        self.assertEqual(
            rep["thresholds"]["snap"]["metrics"]["views"]["n"], 6)
        self.assertFalse(rep["publishing_permission"])


class TestResearchDigest(unittest.TestCase):
    def test_empty_no_crash(self):
        d = ot.build_research_digest()
        self.assertEqual(d["topics"], [])
        self.assertEqual(d["competitor_techniques"], [])
        self.assertFalse(d["publishing_permission"])
        self.assertEqual(ot.build_research_digest("x", 5, None)["topics"], [])

    def test_secrets_scrubbed_everywhere(self):
        d = ot.build_research_digest(
            trends=[{"topic": "call 9876543210 api_key=abc123secret"}],
            saved_links=[{"note": "mail me a@b.com nvapi-abc123def456",
                          "url": "https://x.test/?key=secret123"}])
        blob = str(d)
        for secret in ("9876543210", "abc123secret", "a@b.com",
                       "nvapi-abc123def456", "secret123"):
            self.assertNotIn(secret, blob)
        self.assertIn("[REDACTED]", blob)

    def test_competitor_technique_only_no_title_copy(self):
        d = ot.build_research_digest(competitor_videos=[
            {"title": "Kya aapne 5 galtiyan ki? poora title yahi hai",
             "views": 5000, "duration_seconds": 45},
            {"title": "dusra", "views": None, "duration_seconds": None}])
        blob = str(d)
        self.assertNotIn("poora title", blob)
        t = d["competitor_techniques"][0]
        self.assertTrue(t["hook_has_question"])
        self.assertTrue(t["hook_has_number"])
        self.assertEqual(t["duration_bucket"], "short")
        self.assertEqual(t["views"], 5000)
        # Null views/duration kabhi 0 nahi
        self.assertIsNone(d["competitor_techniques"][1]["views"])
        self.assertIsNone(d["competitor_techniques"][1]["duration_bucket"])

    def test_caps_and_dedupe_and_error_rows(self):
        trends = [{"topic": "same"}] * 3 + \
                 [{"topic": f"t{i}"} for i in range(30)] + \
                 [{"error": "boom", "topic": "nahi"}]
        d = ot.build_research_digest(trends=trends)
        self.assertLessEqual(len(d["topics"]), 10)
        self.assertEqual(d["topics"].count("same"), 1)
        self.assertNotIn("nahi", d["topics"])


class TestLearnFromProofs(unittest.TestCase):
    def test_under_100_no_claim(self):
        rows = [{"views": 1000, "hook": "sawaal", "cta": "comment",
                 "duration_seconds": 30}] * 99
        r = dpe._learn_from_proofs(rows)
        self.assertFalse(r["ready"])
        self.assertFalse(r["claim_allowed"])
        self.assertEqual(r["hook_patterns"], [])
        self.assertIsNone(r["best_cta"])

    def test_100_videos_patterns_with_evidence(self):
        rows = [{"views": 10000 - i, "hook": "sawaal", "format": "shayari",
                 "cta": "comment", "duration_seconds": 30 + (i % 10)}
                for i in range(100)]
        r = dpe._learn_from_proofs(rows)
        self.assertTrue(r["ready"])
        self.assertTrue(r["claim_allowed"])
        labels = {p["label"] for p in r["hook_patterns"]}
        self.assertIn("sawaal", labels)
        self.assertEqual(r["best_cta"]["label"], "comment")
        self.assertIsNotNone(r["best_duration_range"])

    def test_missing_fields_not_invented(self):
        rows = [{"views": 100 + i} for i in range(100)]
        r = dpe._learn_from_proofs(rows)
        self.assertTrue(r["ready"])
        self.assertEqual(r["hook_patterns"], [])
        self.assertIsNone(r["best_cta"])
        self.assertIsNone(r["best_duration_range"])
        self.assertFalse(r["claim_allowed"])

    def test_null_views_rows_not_counted(self):
        rows = [{"views": None}] * 100
        self.assertEqual(dpe._learn_from_proofs(rows)["n"], 0)

    def test_null_shares_saves_not_zero(self):
        ana = dpe._safe_analytics([{"views": 10, "title": "x"}])
        self.assertIsNone(ana[0]["shares"])
        self.assertIsNone(ana[0]["saves"])


class TestPromptLoop(unittest.TestCase):
    def test_research_injected_capped_scrubbed(self):
        digest = ot.build_research_digest(
            trends=[{"topic": "baarish shayari 9876543210"}],
            competitor_videos=[{"title": "Kya 5 galti?", "views": 9,
                                "duration_seconds": 30}])
        out = dpe.local_generate("snap", "yaad", seed=1, research=digest)
        self.assertTrue(out["research_used"])
        self.assertIn("baarish shayari", out["prompt"])
        self.assertIn("copy nahi", out["prompt"])
        self.assertNotIn("9876543210", out["prompt"])
        self.assertNotIn("Kya 5 galti", out["prompt"])
        self.assertLessEqual(len(out["prompt"]), dpe._MAX_PROMPT_CHARS)

    def test_huge_research_prompt_cap(self):
        digest = {"topics": ["x" * 5000] * 10,
                  "saved_notes": ["y" * 5000] * 10,
                  "competitor_techniques": [{"hook_has_question": True}] * 10}
        out = dpe.local_generate("snap", "yaad", seed=1, research=digest)
        self.assertLessEqual(len(out["prompt"]), dpe._MAX_PROMPT_CHARS)
        self.assertIn("BAN:", out["prompt"])  # brand niyam kata nahi

    def test_no_research_unchanged_shape(self):
        out = dpe.local_generate("snap", "yaad", seed=1)
        self.assertFalse(out["research_used"])
        self.assertNotIn("Research:", out["prompt"])
        self.assertFalse(out["learnings"]["claim_allowed"])

    def test_generate_with_research_no_llm(self):
        digest = ot.build_research_digest(trends=[{"topic": "hostel raat"}])
        out = dpe.generate("snap", "yaad", seed=2, use_llm=False,
                           research=digest)
        self.assertIn("hostel raat", out["prompt"])

    def test_channel_validation_still(self):
        self.assertEqual(dpe._validate_channel("snap"), "snap")
        with self.assertRaises(ValueError):
            dpe._validate_channel("unknown")

    def test_small_analytics_no_winner_claim(self):
        note = dpe.analytics_weight([{"views": 10, "title": "ek"}])
        self.assertIn("daava nahi", note)
        self.assertNotIn("winner DNA", note)


if __name__ == "__main__":
    unittest.main()
