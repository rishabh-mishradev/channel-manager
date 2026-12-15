# tests/test_realworld_learning_cycle_hardening_15dec.py
"""
Unit tests for hardened realworld_learning_cycle module.

Covers all probe cases from the hardening task plus valid paths.
"""

import math
import sys
import unittest
from pathlib import Path

# Resolve module path relative to this test file
MODULE_PATH = Path(__file__).resolve().parents[1] / "realworld_learning_cycle.py"
sys.path.insert(0, str(MODULE_PATH.parent))

from realworld_learning_cycle import (
    BLOCKED,
    COMPLETED,
    STOPPED_BY_BUDGET,
    learning_cycle_report,
    realworld_learning_cycle,
)


class TestRealworldLearningCycleHardened(unittest.TestCase):
    """Test cases for the hardened cycle function."""

    def setUp(self):
        """Base valid configuration."""
        self.base = {
            "budget": 10,
            "quota": 10,
            "rights": True,
            "novelty": True,
            "publishing_permission": False,
            "max_cycles": 3,
        }
        self.valid_record = {"id": "r1", "source": "youtube", "views": 100}

    def _cfg(self, **overrides):
        cfg = self.base.copy()
        cfg.update(overrides)
        return cfg

    # --- Valid COMPLETED ---

    def test_valid_completed_single_record(self):
        cfg = self._cfg(records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), COMPLETED)

    def test_valid_completed_multiple_records(self):
        records = [
            {"id": "r1", "source": "youtube", "views": 100},
            {"id": "r2", "source": "instagram", "reach": 50, "likes": 10},
        ]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), COMPLETED)

    def test_valid_completed_all_metric_types(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "reach": 80,
            "likes": 10,
            "comments": 2,
            "shares": 1,
            "watch_seconds": 3600,
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), COMPLETED)

    # --- Valid STOPPED_BY_BUDGET ---

    def test_stopped_by_budget_insufficient_budget(self):
        records = [
            {"id": "r1", "source": "youtube", "views": 100},
            {"id": "r2", "source": "instagram", "reach": 50},
        ]
        cfg = self._cfg(budget=1, records=records)
        self.assertEqual(realworld_learning_cycle(cfg), STOPPED_BY_BUDGET)

    def test_stopped_by_budget_insufficient_quota(self):
        records = [
            {"id": "r1", "source": "youtube", "views": 100},
            {"id": "r2", "source": "instagram", "reach": 50},
        ]
        cfg = self._cfg(quota=1, records=records)
        self.assertEqual(realworld_learning_cycle(cfg), STOPPED_BY_BUDGET)

    def test_stopped_by_budget_zero_budget(self):
        cfg = self._cfg(budget=0, quota=1, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), STOPPED_BY_BUDGET)

    # --- None metrics ---

    def test_none_metrics_allowed(self):
        records = [{"id": "r1", "source": "youtube", "views": None}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), COMPLETED)

    def test_none_and_value_metrics_allowed(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": None,
            "reach": 50,
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), COMPLETED)

    # --- Actual 0 metrics ---

    def test_zero_metrics_allowed(self):
        records = [{"id": "r1", "source": "youtube", "views": 0}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), COMPLETED)

    def test_zero_and_none_metrics_allowed(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 0,
            "reach": None,
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), COMPLETED)

    # --- Devanagari source ---

    def test_devanagari_source_allowed(self):
        records = [{"id": "r1", "source": "यूट्यूब", "views": 100}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), COMPLETED)

    def test_devanagari_id_allowed(self):
        records = [{"id": "रिकॉर्ड1", "source": "youtube", "views": 100}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), COMPLETED)

    # --- Probe: empty records ---

    def test_empty_records_blocked(self):
        cfg = self._cfg(records=[])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Probe: empty record dicts ---

    def test_empty_record_dicts_blocked(self):
        cfg = self._cfg(records=[{}, {}])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Probe: invalid metrics ---

    def test_invalid_metrics_blocked(self):
        records = [
            {"id": "r1", "source": "youtube", "views": "lots", "reach": -5},
            {"id": "r2", "source": "instagram", "views": float("nan")},
        ]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Probe: secret-like content ---

    def test_secret_api_key_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "api_key": "sk-123",
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_secret_token_value_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "auth": "Bearer abc123",
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_secret_password_key_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "password": "hunter2",
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_secret_nested_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "metadata": {"client_secret": "xyz"},
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_secret_gsk_key_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "note": "gsk_" "abcdefghijklmnopqrstuvwxyz0123456789",
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_secret_google_api_key_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "note": "AIza" "SyA1234567890abcdefghijklmnopqrstu",
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_secret_telegram_bot_token_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "note": "123456789:" "AAEabcdefghijklmnopqrstuvwxyz01234",
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_secret_url_userinfo_blocked(self):
        records = [{
            "id": "r1",
            "source": "https://user:FAKEpass12345@example.com",
            "views": 100,
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Probe: float budget ---

    def test_float_budget_blocked(self):
        cfg = self._cfg(budget=0.1, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_float_budget_even_value_blocked(self):
        cfg = self._cfg(budget=3.0, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Probe: max_cycles=1 with 5 records ---

    def test_records_exceed_max_cycles_blocked(self):
        records = [
            {"id": f"r{i}", "source": "youtube", "views": i}
            for i in range(5)
        ]
        cfg = self._cfg(max_cycles=1, records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Probe: huge values ---

    def test_huge_values_blocked(self):
        cfg = self._cfg(
            budget=10**18,
            quota=10**18,
            max_cycles=10**18,
            records=[self.valid_record],
        )
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Probe: unknown keys ---

    def test_unknown_keys_blocked(self):
        cfg = self._cfg(
            records=[self.valid_record],
            publish_now=True,
            post_to_youtube=True,
        )
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_single_unknown_key_blocked(self):
        cfg = self._cfg(records=[self.valid_record], publish_now=True)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Probe: unknown record keys (allowlist) ---

    def test_record_unknown_key_publish_now_blocked(self):
        records = [{
            "id": "a", "source": "x", "views": 10, "publish_now": True
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_unknown_key_post_to_youtube_blocked(self):
        records = [{
            "id": "a", "source": "x", "views": 10,
            "post_to_youtube": True,
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_unknown_key_arbitrary_blocked(self):
        records = [{
            "id": "a", "source": "x", "views": 10, "foo": "bar"
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Probe: duplicate records ---

    def test_duplicate_ids_blocked(self):
        records = [
            {"id": "r1", "source": "youtube", "views": 1},
            {"id": "r1", "source": "youtube", "views": 1},
            {"id": "r1", "source": "youtube", "views": 1},
        ]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Probe: no records key ---

    def test_no_records_blocked(self):
        cfg = self._cfg()
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- More blocked cases ---

    def test_missing_required_key_blocked(self):
        cfg = self._cfg(records=[self.valid_record])
        del cfg["rights"]
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_rights_false_blocked(self):
        cfg = self._cfg(rights=False, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_novelty_false_blocked(self):
        cfg = self._cfg(novelty=False, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_publishing_permission_true_blocked(self):
        cfg = self._cfg(publishing_permission=True, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_non_dict_config_blocked(self):
        self.assertEqual(realworld_learning_cycle("invalid"), BLOCKED)
        self.assertEqual(realworld_learning_cycle(None), BLOCKED)
        self.assertEqual(realworld_learning_cycle([1, 2]), BLOCKED)

    def test_bool_budget_blocked(self):
        cfg = self._cfg(budget=True, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_negative_budget_blocked(self):
        cfg = self._cfg(budget=-1, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_float_quota_blocked(self):
        cfg = self._cfg(quota=3.5, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_bool_quota_blocked(self):
        cfg = self._cfg(quota=True, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_negative_quota_blocked(self):
        cfg = self._cfg(quota=-1, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_max_cycles_zero_blocked(self):
        cfg = self._cfg(max_cycles=0, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_max_cycles_seven_blocked(self):
        cfg = self._cfg(max_cycles=7, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_max_cycles_float_blocked(self):
        cfg = self._cfg(max_cycles=3.0, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_max_cycles_bool_blocked(self):
        cfg = self._cfg(max_cycles=True, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_not_dict_blocked(self):
        cfg = self._cfg(records=[1, 2, 3])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_no_metrics_blocked(self):
        records = [{"id": "r1", "source": "youtube"}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_negative_metric_blocked(self):
        records = [{"id": "r1", "source": "youtube", "views": -1}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_bool_metric_blocked(self):
        records = [{"id": "r1", "source": "youtube", "views": True}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_string_metric_blocked(self):
        records = [{"id": "r1", "source": "youtube", "views": "100"}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_infinite_metric_blocked(self):
        records = [{"id": "r1", "source": "youtube", "views": float("inf")}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_negative_infinite_metric_blocked(self):
        records = [{"id": "r1", "source": "youtube", "views": float("-inf")}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_nan_metric_blocked(self):
        records = [{"id": "r1", "source": "youtube", "views": float("nan")}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_missing_id_blocked(self):
        records = [{"source": "youtube", "views": 100}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_empty_id_blocked(self):
        records = [{"id": "", "source": "youtube", "views": 100}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_id_not_string_blocked(self):
        records = [{"id": 123, "source": "youtube", "views": 100}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_missing_source_blocked(self):
        records = [{"id": "r1", "views": 100}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_empty_source_blocked(self):
        records = [{"id": "r1", "source": "", "views": 100}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_source_not_string_blocked(self):
        records = [{"id": "r1", "source": 42, "views": 100}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Bidi / control characters ---

    def test_bidi_control_in_id_blocked(self):
        records = [{"id": "r1\u200f", "source": "youtube", "views": 100}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_control_char_in_source_blocked(self):
        records = [{"id": "r1", "source": "youtube\u0000", "views": 100}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Evidence block validation ---

    def test_invalid_before_metric_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "before": {"views": "lots"},
            "after": {"views": 120},
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_invalid_after_metric_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "before": {"views": 80},
            "after": {"views": -99},
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_invalid_baseline_metric_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "baseline": {"views": True},
            "result": {"views": 120},
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_invalid_result_metric_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "baseline": {"views": 80},
            "result": {"views": float("nan")},
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_evidence_not_dict_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "before": "not a dict",
            "after": {"views": 120},
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_evidence_unknown_key_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "before": {"views": 80, "api_key": "sk-123"},
            "after": {"views": 120},
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_evidence_none_metric_allowed(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "before": {"views": None},
            "after": {"views": 120},
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), COMPLETED)

    def test_evidence_zero_metric_allowed(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "before": {"views": 0},
            "after": {"views": 120},
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), COMPLETED)

    # --- Report function tests ---

    def test_report_completed(self):
        cfg = self._cfg(records=[self.valid_record])
        report = learning_cycle_report(cfg)
        self.assertEqual(report["status"], COMPLETED)
        self.assertEqual(report["processed"], 1)
        self.assertEqual(report["blocked_reasons"], [])
        self.assertEqual(report["evidence_ids"], ["r1"])
        self.assertFalse(report["publishing_permission"])
        self.assertEqual(report["learning_claim"], "NOT_VERIFIED")

    def test_report_blocked_empty_records(self):
        cfg = self._cfg(records=[])
        report = learning_cycle_report(cfg)
        self.assertEqual(report["status"], BLOCKED)
        self.assertEqual(report["processed"], 0)
        self.assertIn("empty_records", report["blocked_reasons"])
        self.assertEqual(report["evidence_ids"], [])
        self.assertFalse(report["publishing_permission"])
        self.assertEqual(report["learning_claim"], "NOT_VERIFIED")

    def test_report_blocked_no_records(self):
        cfg = self._cfg()
        report = learning_cycle_report(cfg)
        self.assertEqual(report["status"], BLOCKED)
        self.assertIn("no_records", report["blocked_reasons"])

    def test_report_stopped_by_budget(self):
        records = [
            {"id": "r1", "source": "youtube", "views": 100},
            {"id": "r2", "source": "instagram", "reach": 50},
        ]
        cfg = self._cfg(budget=1, records=records)
        report = learning_cycle_report(cfg)
        self.assertEqual(report["status"], STOPPED_BY_BUDGET)
        self.assertEqual(report["processed"], 0)
        self.assertIn("insufficient_budget_or_quota", report["blocked_reasons"])
        self.assertEqual(report["evidence_ids"], [])
        self.assertFalse(report["publishing_permission"])

    def test_report_learning_claim_evidence_present_with_before_after(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "before": {"views": 80},
            "after": {"views": 120},
        }]
        cfg = self._cfg(records=records)
        report = learning_cycle_report(cfg)
        self.assertEqual(report["status"], COMPLETED)
        self.assertEqual(report["learning_claim"], "BEFORE_AFTER_EVIDENCE_PRESENT")

    def test_report_learning_claim_evidence_present_with_baseline_result(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "baseline": {"views": 80},
            "result": {"views": 120},
        }]
        cfg = self._cfg(records=records)
        report = learning_cycle_report(cfg)
        self.assertEqual(report["learning_claim"], "BEFORE_AFTER_EVIDENCE_PRESENT")

    def test_report_learning_claim_not_verified_without_before_after(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "before": "not a dict",
            "after": "not a dict",
        }]
        cfg = self._cfg(records=records)
        report = learning_cycle_report(cfg)
        self.assertEqual(report["learning_claim"], "NOT_VERIFIED")

    def test_report_no_secret_echoed_in_reasons(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "api_key": "sk-supersecret123",
        }]
        cfg = self._cfg(records=records)
        report = learning_cycle_report(cfg)
        self.assertEqual(report["status"], BLOCKED)
        for reason in report["blocked_reasons"]:
            self.assertNotIn("sk-supersecret123", reason)

    def test_report_publishing_permission_always_false(self):
        # Even with a bad config, publishing_permission in report is False.
        cfg = self._cfg(publishing_permission=True, records=[self.valid_record])
        report = learning_cycle_report(cfg)
        self.assertEqual(report["status"], BLOCKED)
        self.assertFalse(report["publishing_permission"])

    # --- Forbidden imports absent ---

    def test_forbidden_imports_absent(self):
        source = (
            Path(__file__).resolve().parents[1]
            / "realworld_learning_cycle.py"
        ).read_text(encoding="utf-8")
        for name in (
            "nightly_run", "generation_jobs", "supabase_sync",
            "posting", "comment_dm_engine", "requests", "urllib",
        ):
            self.assertNotIn(f"import {name}", source)
            self.assertNotIn(f"from {name}", source)



class TestApplyAdapt15Dec(unittest.TestCase):
    """Apply-lane adapt: draft ki bachi chook, gate dheela nahi."""

    def setUp(self):
        self.base = {
            "budget": 10, "quota": 10, "rights": True, "novelty": True,
            "publishing_permission": False, "max_cycles": 3,
        }

    def _cfg(self, records):
        cfg = dict(self.base)
        cfg["records"] = records
        return cfg

    def test_mid_string_secret_in_id_blocked_no_echo(self):
        cfg = self._cfg([{"id": "x gsk_" + "A" * 30,
                          "source": "youtube", "views": 1}])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)
        self.assertEqual(learning_cycle_report(cfg)["evidence_ids"], [])

    def test_mid_string_secret_in_note_blocked(self):
        cfg = self._cfg([{"id": "r1", "source": "youtube", "views": 1,
                          "note": "dekho gsk_" + "A" * 30}])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_tuple_tags_secret_blocked(self):
        cfg = self._cfg([{"id": "r1", "source": "youtube", "views": 1,
                          "tags": ("api_key=FAKEFAKE",)}])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_nested_compound_secret_key_blocked(self):
        cfg = self._cfg([{"id": "r1", "source": "youtube", "views": 1,
                          "tags": {"my_api_key": "FAKE"}}])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_none_only_before_after_no_claim(self):
        cfg = self._cfg([{"id": "r1", "source": "youtube", "views": 1,
                          "before": {"views": None},
                          "after": {"views": None}}])
        report = learning_cycle_report(cfg)
        self.assertEqual(report["status"], COMPLETED)
        self.assertEqual(report["learning_claim"], "NOT_VERIFIED")

    def test_stripped_duplicate_id_blocked(self):
        cfg = self._cfg([
            {"id": "r1", "source": "youtube", "views": 1},
            {"id": " r1 ", "source": "youtube", "views": 2},
        ])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)


if __name__ == "__main__":
    unittest.main()
