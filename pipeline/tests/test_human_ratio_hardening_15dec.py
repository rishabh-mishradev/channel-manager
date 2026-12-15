import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), ".."))
# test_human_ratio_hardening_15dec.py
import datetime
import json
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

from human_ratio import HumanLog, ratio, HUMAN_KINDS, ALL_KINDS


class TestRatioDedup(unittest.TestCase):
    def setUp(self):
        self.today = datetime.date(2026, 12, 15)
        self.channel = "snap"

    def test_ratio_deduplicates_identical_entries(self):
        # 10 copies of same face entry + 1 ai_only
        entries = []
        face_entry = {
            "channel": self.channel,
            "date": "2026-12-14",
            "kinds": ["face"],
            "title": "same",
        }
        for _ in range(10):
            entries.append(face_entry)
        entries.append({
            "channel": self.channel,
            "date": "2026-12-14",
            "kinds": ["ai_only"],
            "title": "ai",
        })
        result = ratio(entries, self.channel, today=self.today)
        self.assertEqual(result["posts"], 2)
        self.assertEqual(result["human_posts"], 1)
        self.assertEqual(result["ratio"], 0.5)
        self.assertTrue(result["ok"])

    def test_ratio_kinds_order_duplicate_counts_once(self):
        entries = [
            {"channel": self.channel, "date": "2026-12-14",
             "kinds": ["face", "own_voice"], "title": "post"},
            {"channel": self.channel, "date": "2026-12-14",
             "kinds": ["own_voice", "face"], "title": "post"},
        ]
        result = ratio(entries, self.channel, today=self.today)
        self.assertEqual(result["posts"], 1)
        self.assertEqual(result["human_posts"], 1)

    def test_ratio_different_kinds_sets_are_separate(self):
        entries = [
            {"channel": self.channel, "date": "2026-12-14",
             "kinds": ["own_voice"], "title": ""},
            {"channel": self.channel, "date": "2026-12-14",
             "kinds": ["face"], "title": ""},
        ]
        result = ratio(entries, self.channel, today=self.today)
        self.assertEqual(result["posts"], 2)
        self.assertEqual(result["human_posts"], 2)


class TestHumanLogAdd(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.log_path = os.path.join(self.temp_dir, "log.json")
        self.log = HumanLog(self.log_path)
        self.channel = "ramtech"
        self.date = "2026-12-13"  # fixed past date

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_add_rejects_kinds_order_duplicate(self):
        self.log.add(self.channel, ["face", "own_voice"], date=self.date, title="x")
        with self.assertRaises(ValueError):
            self.log.add(self.channel, ["own_voice", "face"], date=self.date, title="x")

    def test_add_exact_duplicate_still_rejected(self):
        self.log.add(self.channel, ["face"], date=self.date, title="x")
        with self.assertRaises(ValueError):
            self.log.add(self.channel, ["face"], date=self.date, title="x")

    def test_add_rollback_on_save_failure(self):
        # Add one valid entry first
        self.log.add(self.channel, ["face"], date=self.date, title="first")
        original_entries = list(self.log.entries)

        # Remove the parent directory to force write failure
        shutil.rmtree(self.temp_dir)
        with self.assertRaises(ValueError):
            self.log.add(self.channel, ["face"], date=self.date, title="second")

        # Memory must be unchanged
        self.assertEqual(self.log.entries, original_entries)

    def test_add_saves_to_disk_and_memory(self):
        self.log.add(self.channel, ["own_voice"], date=self.date, title="hello")
        with open(self.log_path, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["title"], "hello")
        self.assertEqual(len(self.log.entries), 1)


class TestNeedCalculation(unittest.TestCase):
    def setUp(self):
        self.today = datetime.date(2026, 12, 15)
        self.channel = "snap"

    def test_need_exact_no_cap(self):
        entries = [
            {"channel": self.channel, "date": "2026-12-14",
             "kinds": ["ai_only"], "title": f"ai{i}"}
            for i in range(1000)
        ]
        with patch("human_ratio.channel_brand", return_value={"human_target_ratio": 0.3}):
            result = ratio(entries, self.channel, today=self.today)
        self.assertEqual(result["human_posts_needed"], 429)
        self.assertIn("429", result["note"])

    def test_need_none_when_target_one_impossible(self):
        entries = [
            {"channel": self.channel, "date": "2026-12-14",
             "kinds": ["ai_only"], "title": "ai"}
        ]
        with patch("human_ratio.channel_brand", return_value={"human_target_ratio": 1.0}):
            result = ratio(entries, self.channel, today=self.today)
        self.assertIsNone(result["human_posts_needed"])
        self.assertIn("poora nahi ho sakta", result["note"])

    def test_need_zero_when_ratio_meets_target(self):
        entries = [
            {"channel": self.channel, "date": "2026-12-14",
             "kinds": ["face"], "title": "f"},
            {"channel": self.channel, "date": "2026-12-14",
             "kinds": ["ai_only"], "title": "a"},
        ]
        result = ratio(entries, self.channel, today=self.today)
        self.assertEqual(result["human_posts_needed"], 0)
        self.assertEqual(result["ok"], True)


class TestFutureAndWindow(unittest.TestCase):
    def setUp(self):
        self.today = datetime.date(2026, 12, 15)
        self.channel = "editing"

    def test_ratio_raises_on_future_date(self):
        entries = [
            {"channel": self.channel, "date": "2026-12-16",
             "kinds": ["face"], "title": "future"}
        ]
        with self.assertRaises(ValueError):
            ratio(entries, self.channel, today=self.today)

    def test_ratio_ignores_future_entries_from_other_channels(self):
        entries = [
            {"channel": "snap", "date": "2026-12-16",
             "kinds": ["face"], "title": "future-other"},
            {"channel": self.channel, "date": "2026-12-14",
             "kinds": ["face"], "title": "current"},
        ]
        result = ratio(entries, self.channel, today=self.today)
        self.assertEqual(result["posts"], 1)
        self.assertEqual(result["human_posts"], 1)

    def test_ratio_ignores_old_and_other_channel_entries(self):
        entries = [
            {"channel": self.channel, "date": "2026-11-01",
             "kinds": ["face"], "title": "old"},
            {"channel": "snap", "date": "2026-12-14",
             "kinds": ["face"], "title": "other"},
            {"channel": self.channel, "date": "2026-12-14",
             "kinds": ["face"], "title": "current"},
        ]
        result = ratio(entries, self.channel, today=self.today)
        self.assertEqual(result["posts"], 1)
        self.assertEqual(result["human_posts"], 1)


class TestRegressionValidations(unittest.TestCase):
    def setUp(self):
        self.today = datetime.date(2026, 12, 15)
        self.channel = "snap"

    def test_invalid_channel(self):
        with self.assertRaises(ValueError):
            ratio([], "invalid", today=self.today)

    def test_invalid_days(self):
        with self.assertRaises(ValueError):
            ratio([], self.channel, days=0, today=self.today)

    def test_invalid_kinds(self):
        entries = [{"channel": self.channel, "date": "2026-12-14",
                    "kinds": ["bogus"], "title": "x"}]
        with self.assertRaises(ValueError):
            ratio(entries, self.channel, today=self.today)

    def test_invalid_title_type(self):
        entries = [{"channel": self.channel, "date": "2026-12-14",
                    "kinds": ["face"], "title": 123}]
        with self.assertRaises(ValueError):
            ratio(entries, self.channel, today=self.today)

    def test_invalid_date_format(self):
        entries = [{"channel": self.channel, "date": "14-12-2026",
                    "kinds": ["face"], "title": "x"}]
        with self.assertRaises(ValueError):
            ratio(entries, self.channel, today=self.today)

    def test_invalid_target(self):
        with patch("human_ratio.channel_brand", return_value={"human_target_ratio": 0}):
            with self.assertRaises(ValueError):
                ratio([], self.channel, today=self.today)

    def test_humanlog_symlink_rejected(self):
        temp_dir = tempfile.mkdtemp()
        try:
            target = os.path.join(temp_dir, "target.json")
            link = os.path.join(temp_dir, "link.json")
            with open(target, "w") as f:
                json.dump([], f)
            os.symlink(target, link)
            with self.assertRaises(ValueError):
                HumanLog(link)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_humanlog_corrupt_rejected(self):
        temp_dir = tempfile.mkdtemp()
        try:
            path = os.path.join(temp_dir, "log.json")
            with open(path, "w") as f:
                f.write("{not json")
            with self.assertRaises(ValueError):
                HumanLog(path)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)


class TestHumanLogReport(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.log_path = os.path.join(self.temp_dir, "log.json")
        self.log = HumanLog(self.log_path)
        self.channel = "snap"
        self.today = datetime.date(2026, 12, 15)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_report_deduplicates_log_file_duplicates(self):
        # Manually write duplicate entries to the log file
        entries = [
            {"channel": self.channel, "date": "2026-12-13",
             "kinds": ["face"], "title": "same"},
            {"channel": self.channel, "date": "2026-12-13",
             "kinds": ["face"], "title": "same"},
        ]
        with open(self.log_path, "w", encoding="utf-8") as f:
            json.dump(entries, f)
        log = HumanLog(self.log_path)
        result = log.report(self.channel, today=self.today)
        self.assertEqual(result["posts"], 1)
        self.assertEqual(result["human_posts"], 1)


if __name__ == "__main__":
    unittest.main()
