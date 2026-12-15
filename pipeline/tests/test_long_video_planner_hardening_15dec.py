# test_long_video_planner_hardening_15dec.py
import sys
import os
import unittest
from datetime import datetime, timezone, timedelta

# Insert pipeline directory (parent of tests/) into sys.path.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import long_video_planner as lvp

IST = timezone(timedelta(hours=5, minutes=30))


class TestMonthlyLongPlan(unittest.TestCase):

    def setUp(self):
        self.env = {lvp.FLAG: "true"}
        self.now = datetime(2026, 12, 15, 10, 0, tzinfo=IST)
        self.month_key = "2026-12"

    def test_basic_plan(self):
        state = {}
        plan = lvp.monthly_long_plan(state, now=self.now, env=self.env)
        self.assertNotIn("error", plan)
        self.assertEqual(plan["month_key"], self.month_key)
        self.assertEqual(plan["total_slots"], 16)
        self.assertEqual(plan["total_missing"], 16)
        self.assertFalse(plan["publishing_permission"])

    def test_evil_state_get_raises(self):
        class EvilMapping(dict):
            def get(self, key, default=None):
                raise RuntimeError("boom")
        state = EvilMapping()
        plan = lvp.monthly_long_plan(state, now=self.now, env=self.env)
        self.assertIn("error", plan)
        self.assertEqual(plan["error"], "malformed_state")
        self.assertNotIn("boom", str(plan))

    def test_evil_item_get_raises(self):
        class EvilItem(dict):
            def get(self, key, default=None):
                raise RuntimeError("item boom")
        state = {"posts": [EvilItem()]}
        plan = lvp.monthly_long_plan(state, now=self.now, env=self.env)
        # Evil item should be skipped, plan still valid.
        self.assertNotIn("error", plan)
        self.assertEqual(plan["total_missing"], 16)

    def test_duplicate_no_id_items_not_existing(self):
        item = {"channel": "snap", "format": "long", "status": "idea",
                "month_key": self.month_key}
        state = {"posts": [item, item, item, item]}
        plan = lvp.monthly_long_plan(state, now=self.now, env=self.env)
        self.assertEqual(plan["channels"]["snap"]["existing_regular"], 0)
        self.assertEqual(plan["channels"]["snap"]["all_time_long"], 4)
        self.assertEqual(plan["total_existing"], 0)

    def test_legacy_no_status_with_id_counts(self):
        item = {"id": "abc", "channel": "snap", "format": "long",
                "month_key": self.month_key}
        state = {"posts": [item]}
        plan = lvp.monthly_long_plan(state, now=self.now, env=self.env)
        self.assertEqual(plan["channels"]["snap"]["existing_regular"], 1)
        self.assertEqual(plan["total_existing"], 1)

    def test_public_constant_tamper_ignored(self):
        lvp.REGULAR_PER_CHANNEL = 100
        lvp.SPECIAL_TOTAL = 100
        try:
            state = {}
            plan = lvp.monthly_long_plan(state, now=self.now, env=self.env)
            self.assertEqual(plan["total_slots"], 16)
            self.assertEqual(plan["total_missing"], 16)
            self.assertEqual(plan["channels"]["snap"]["regular_target"], 4)
        finally:
            lvp.REGULAR_PER_CHANNEL = 4
            lvp.SPECIAL_TOTAL = 4

    def test_apply_atomic_on_append_failure(self):
        class ExplodingList(list):
            def append(self, item):
                if len(self) >= 2:
                    raise RuntimeError("append failed")
                super().append(item)
        state = {"posts": ExplodingList()}
        result = lvp.apply_monthly_long_plan(state, now=self.now, env=self.env)
        self.assertFalse(result["applied"])
        self.assertEqual(result["reason"], "append_failed")
        self.assertEqual(len(state["posts"]), 0)  # rolled back

    def test_absurd_year_rejected(self):
        bad_now = datetime(1, 1, 1, tzinfo=IST)
        plan = lvp.monthly_long_plan({}, now=bad_now, env=self.env)
        self.assertIn("error", plan)
        self.assertEqual(plan["error"], "malformed_or_naive_now")

    def test_bool_id_not_counted(self):
        state = {"posts": [{"id": True, "channel": "snap", "format": "long",
                            "month_key": self.month_key}]}
        plan = lvp.monthly_long_plan(state, now=self.now, env=self.env)
        self.assertEqual(plan["channels"]["snap"]["existing_regular"], 0)
        self.assertEqual(plan["total_existing"], 0)

    def test_int_str_id_dedupe(self):
        state = {"posts": [
            {"id": 1, "channel": "snap", "format": "long",
             "month_key": self.month_key},
            {"id": "1", "channel": "snap", "format": "long",
             "month_key": self.month_key},
            {"id": True, "channel": "snap", "format": "long",
             "month_key": self.month_key},
        ]}
        plan = lvp.monthly_long_plan(state, now=self.now, env=self.env)
        self.assertEqual(plan["channels"]["snap"]["existing_regular"], 1)

    def test_hindi_preserved(self):
        item = {"id": "hindi", "channel": "snap", "format": "long",
                "title": "हिन्दी", "month_key": self.month_key}
        state = {"posts": [item]}
        plan = lvp.monthly_long_plan(state, now=self.now, env=self.env)
        self.assertEqual(plan["channels"]["snap"]["existing_regular"], 1)
        # Hindi text preserved in state
        self.assertEqual(state["posts"][0]["title"], "हिन्दी")


    # --- batch22 apply-lane extra kinare ---
    def test_empty_id_not_existing_and_not_deduped(self):
        item = {"id": "  ", "channel": "snap", "format": "long",
                "month_key": self.month_key}
        plan = lvp.monthly_long_plan({"posts": [item, dict(item)]},
                                     now=self.now, env=self.env)
        self.assertEqual(plan["channels"]["snap"]["existing_regular"], 0)
        self.assertEqual(plan["channels"]["snap"]["all_time_long"], 2)

    def test_zero_id_counts(self):
        item = {"id": 0, "channel": "snap", "format": "long",
                "month_key": self.month_key}
        plan = lvp.monthly_long_plan({"posts": [item]}, now=self.now, env=self.env)
        self.assertEqual(plan["channels"]["snap"]["existing_regular"], 1)

    def test_channels_flag_tamper_ignored(self):
        old_ch, old_flag = lvp.CHANNELS, lvp.FLAG
        lvp.CHANNELS, lvp.FLAG = ("evil",), "EVIL_FLAG"
        try:
            plan = lvp.monthly_long_plan({}, now=self.now, env=self.env)
            self.assertTrue(plan["enabled"])
            self.assertEqual(sorted(plan["channels"]),
                             ["editing", "ramtech", "snap"])
            self.assertEqual(plan["total_missing"], 16)
        finally:
            lvp.CHANNELS, lvp.FLAG = old_ch, old_flag

    def test_evil_env_and_flag_exact_true(self):
        class EvilEnv(dict):
            def get(self, key, default=None):
                raise RuntimeError("env boom")
        plan = lvp.monthly_long_plan({}, now=self.now, env=EvilEnv())
        self.assertEqual(plan["error"], "malformed_env")
        self.assertNotIn("env boom", str(plan))
        for val in ("True", "TRUE", " true", "1"):
            r = lvp.apply_monthly_long_plan({"posts": []}, now=self.now,
                                            env={lvp.FLAG: val})
            self.assertEqual(r["reason"], "flag_off", val)

    def test_year_bounds_and_report(self):
        for year in (1999, 2101):
            plan = lvp.monthly_long_plan(
                {}, now=datetime(year, 1, 1, tzinfo=IST), env=self.env)
            self.assertEqual(plan["error"], "malformed_or_naive_now", year)
        self.assertIn("2026-12", lvp.monthly_long_report(
            {}, now=self.now, env=self.env))


if __name__ == "__main__":
    unittest.main()
