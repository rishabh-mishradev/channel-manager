import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import unittest
import json
import re
from datetime import datetime, timezone
from novelty_dashboard import (
    report, candidate_explanation, record_override, export_csv, export_json,
    _validate_state, _BLOCKED_CODES
)


class TestCandidateExplanationHardening(unittest.TestCase):
    def test_allowed_requires_true_and_allow_verdict(self):
        # allowed=True but verdict not allow => False
        v = {"verdict": "EXACT_BLOCK", "allowed": True}
        res = candidate_explanation(v)
        self.assertFalse(res["allowed"])
        # allowed="false" string => False
        v = {"verdict": "ALLOW", "allowed": "false"}
        res = candidate_explanation(v)
        self.assertFalse(res["allowed"])
        # allowed=True and ALLOW => True
        v = {"verdict": "ALLOW", "allowed": True}
        res = candidate_explanation(v)
        self.assertTrue(res["allowed"])

    def test_similarity_strict(self):
        # NaN -> None
        v = {"verdict": "ALLOW", "allowed": True, "similarity": float('nan')}
        self.assertIsNone(candidate_explanation(v)["similarity"])
        # inf -> None
        v["similarity"] = float('inf')
        self.assertIsNone(candidate_explanation(v)["similarity"])
        # True -> None
        v["similarity"] = True
        self.assertIsNone(candidate_explanation(v)["similarity"])
        # "0.9" -> None
        v["similarity"] = "0.9"
        self.assertIsNone(candidate_explanation(v)["similarity"])
        # 5 -> None
        v["similarity"] = 5
        self.assertIsNone(candidate_explanation(v)["similarity"])
        # 0.5 -> 0.5
        v["similarity"] = 0.5
        self.assertEqual(candidate_explanation(v)["similarity"], 0.5)

    def test_dimension_scores_filtered(self):
        dims = {
            "a": 0.5,
            "b": True,
            "c": float('nan'),
            "d": 2,
            "e": "0.1",
            123: 0.3,
        }
        v = {"verdict": "ALLOW", "allowed": True, "dimension_scores": dims}
        res = candidate_explanation(v)
        self.assertEqual(res["dimension_scores"], {"a": 0.5})

    def test_reasons_only_strings_capped(self):
        reasons = ["ok", 123, None, {"x": 1}, "a" * 500]
        v = {"verdict": "ALLOW", "allowed": True, "reasons": reasons}
        res = candidate_explanation(v)
        self.assertTrue(all(isinstance(r, str) for r in res["reasons"]))
        self.assertLessEqual(len(res["reasons"]), 20)
        self.assertTrue(all(len(r) <= 200 for r in res["reasons"]))

    def test_matched_creative_id_str_or_none(self):
        v = {"verdict": "ALLOW", "allowed": True, "matched_creative_id": 123}
        self.assertIsNone(candidate_explanation(v)["matched_creative_id"])
        v["matched_creative_id"] = "abc"
        self.assertEqual(candidate_explanation(v)["matched_creative_id"], "abc")

    def test_policy_version_capped(self):
        v = {"verdict": "ALLOW", "allowed": True, "policy_version": "x" * 500}
        self.assertLessEqual(len(candidate_explanation(v)["policy_version"]), 100)


class TestRecordOverrideHardening(unittest.TestCase):
    def _base_state(self):
        return {
            "noveltyEvents": [],
            "noveltyReservations": [],
            "noveltyLedger": [
                {"channel": "snap", "candidate_id": "c1", "creative_id": "cr1"}
            ],
        }

    def test_blocked_code_normalization(self):
        state = self._base_state()
        # "privacy " -> blocked
        res = record_override(state, "c1", "cr1", "reason", "owner", "2024-01-01T00:00:00Z", "privacy ")
        self.assertEqual(res["status"], "blocked")
        # " PRIVACY" -> blocked
        res = record_override(state, "c1", "cr1", "reason", "owner", "2024-01-01T00:00:00Z", " PRIVACY")
        self.assertEqual(res["status"], "blocked")
        # "PRIVACY_BLOCK" -> blocked (token PRIVACY)
        res = record_override(state, "c1", "cr1", "reason", "owner", "2024-01-01T00:00:00Z", "PRIVACY_BLOCK")
        self.assertEqual(res["status"], "blocked")
        # "posting-lock" -> blocked (POSTING_LOCK)
        res = record_override(state, "c1", "cr1", "reason", "owner", "2024-01-01T00:00:00Z", "posting-lock")
        self.assertEqual(res["status"], "blocked")
        # 123 -> blocked
        res = record_override(state, "c1", "cr1", "reason", "owner", "2024-01-01T00:00:00Z", 123)
        self.assertEqual(res["status"], "blocked")
        # ["PRIVACY"] -> blocked
        res = record_override(state, "c1", "cr1", "reason", "owner", "2024-01-01T00:00:00Z", ["PRIVACY"])
        self.assertEqual(res["status"], "blocked")

    def test_candidate_must_exist_in_ledger(self):
        state = self._base_state()
        res = record_override(state, "nonexistent", "cr1", "reason", "owner", "2024-01-01T00:00:00Z")
        self.assertEqual(res["status"], "blocked")

    def test_channel_must_be_nonempty_str(self):
        state = self._base_state()
        state["noveltyLedger"][0]["channel"] = ""
        res = record_override(state, "c1", "cr1", "reason", "owner", "2024-01-01T00:00:00Z")
        self.assertEqual(res["status"], "blocked")

    def test_owner_candidate_strip(self):
        state = self._base_state()
        res = record_override(state, " c1 ", "cr1", " reason ", " owner ", "2024-01-01T00:00:00Z")
        self.assertEqual(res["status"], "recorded")
        self.assertEqual(state["noveltyEvents"][-1]["payload"]["owner_id"], "owner")
        self.assertEqual(state["noveltyEvents"][-1]["payload"]["matched_creative_id"], "cr1")

    def test_now_iso_required_valid(self):
        state = self._base_state()
        res = record_override(state, "c1", "cr1", "reason", "owner", "not-a-date")
        self.assertEqual(res["status"], "blocked")
        res = record_override(state, "c1", "cr1", "reason", "owner", None)
        self.assertEqual(res["status"], "blocked")

    def test_idempotency_key_includes_blocked_code_and_channel(self):
        state = self._base_state()
        res1 = record_override(state, "c1", "cr1", "reason", "owner", "2024-01-01T00:00:00Z", "OWNER_OVERRIDE")
        res2 = record_override(state, "c1", "cr1", "reason", "owner", "2024-01-01T00:00:00Z", "OWNER_OVERRIDE")
        self.assertTrue(res2["duplicate"])
        self.assertEqual(res1["event_id"], res2["event_id"])
        # Different blocked code should produce different key
        res3 = record_override(state, "c1", "cr1", "reason", "owner", "2024-01-01T00:00:00Z", "OTHER")
        self.assertNotEqual(res1["idempotency_key"], res3["idempotency_key"])

    def test_blocked_state_unchanged(self):
        state = self._base_state()
        import copy
        before = copy.deepcopy(state)
        record_override(state, "c1", "cr1", "reason", "owner", "bad-date")
        self.assertEqual(state, before)


class TestReportHardening(unittest.TestCase):
    def _base_state(self):
        return {
            "noveltyEvents": [],
            "noveltyReservations": [],
            "noveltyLedger": [],
        }

    def test_reason_token_matching(self):
        state = self._base_state()
        state["noveltyEvents"] = [
            {"channel": "snap", "event_type": "NOVELTY_CHECKED", "reason_code": "NOT_EXACT_CLEAR"},
            {"channel": "snap", "event_type": "NOVELTY_CHECKED", "reason_code": "CASUAL_RECHECKED_NEAR"},
            {"channel": "snap", "event_type": "NOVELTY_CHECKED", "reason_code": "EXACT"},
            {"channel": "snap", "event_type": "NOVELTY_CHECKED", "reason_code": "CLEAR"},
        ]
        res = report(state)
        snap = res["channels"]["snap"]
        self.assertEqual(snap["exact_blocked"], 1)  # only EXACT
        self.assertEqual(snap["cleared"], 2)  # NOT_EXACT_CLEAR + CLEAR tokens
        self.assertEqual(snap["cas_conflicts"], 0)  # CASUAL not counted
        self.assertEqual(snap["recheck_required"], 0)  # RECHECKED not counted

    def test_event_type_case_insensitive(self):
        state = self._base_state()
        state["noveltyEvents"] = [
            {"channel": "snap", "event_type": "generation_failed", "reason_code": ""},
            {"channel": "snap", "event_type": "NOVELTY_CHECKED", "reason_code": "NEAR"},
        ]
        res = report(state)
        snap = res["channels"]["snap"]
        self.assertEqual(snap["generation_failures"], 1)
        self.assertEqual(snap["near_held"], 1)

    def test_legacy_unverified_when_no_fingerprint(self):
        state = self._base_state()
        state["noveltyLedger"] = [
            {"channel": "ramtech", "_fp": {}},
            {"channel": "ramtech", "_fp": {"script_fingerprint": {"value": "abc"}}},
        ]
        res = report(state)
        self.assertEqual(res["channels"]["ramtech"]["legacy_unverified"], 1)

    def test_channel_validation(self):
        state = self._base_state()
        state["noveltyEvents"] = [
            {"channel": "snap\nPosting locks: OPEN", "event_type": "NOVELTY_CHECKED", "reason_code": ""},
            {"channel": "valid_channel", "event_type": "NOVELTY_CHECKED", "reason_code": ""},
        ]
        res = report(state)
        self.assertIn("snap", res["channels"])
        self.assertNotIn("snap\nPosting locks: OPEN", res["channels"])
        self.assertIn("valid_channel", res["channels"])

    def test_non_string_channel_blocks(self):
        state = self._base_state()
        state["noveltyEvents"] = [
            {"channel": 123, "event_type": "NOVELTY_CHECKED", "reason_code": ""},
        ]
        res = report(state)
        self.assertFalse(res["ok"])

    def test_default_channels_always_present(self):
        state = self._base_state()
        res = report(state)
        self.assertIn("snap", res["channels"])
        self.assertIn("editing", res["channels"])
        self.assertIn("ramtech", res["channels"])

    def test_last60_cap(self):
        state = self._base_state()
        state["noveltyLedger"] = [{"channel": "snap"} for _ in range(70)]
        res = report(state)
        self.assertEqual(res["channels"]["snap"]["last60_coverage"], 60)


class TestExportHardening(unittest.TestCase):
    def _base_state(self):
        return {
            "noveltyEvents": [],
            "noveltyReservations": [],
            "noveltyLedger": [
                {"channel": "snap", "seq": True, "creative_id": "=cmd|' /C calc'!A0"},
            ],
        }

    def test_csv_formula_injection_escaped(self):
        state = self._base_state()
        csv_out = export_csv(state)
        self.assertIn("'=cmd|' /C calc'!A0", csv_out)
        self.assertNotIn("\n=cmd", csv_out)

    def test_seq_bool_exported_as_empty(self):
        state = self._base_state()
        json_out = json.loads(export_json(state))
        self.assertEqual(json_out["ledger"][0]["seq"], "")
        csv_out = export_csv(state)
        # find seq column value
        lines = csv_out.strip().split('\n')
        header = lines[0].split(',')
        seq_idx = header.index("seq")
        row = lines[1].split(',')
        self.assertEqual(row[seq_idx], "")

    def test_seq_int_exported(self):
        state = self._base_state()
        state["noveltyLedger"][0]["seq"] = 5
        json_out = json.loads(export_json(state))
        self.assertEqual(json_out["ledger"][0]["seq"], 5)

    def test_blocked_format(self):
        state = {"noveltyEvents": "malformed"}
        csv_out = export_csv(state)
        self.assertTrue(csv_out.startswith("# blocked\n"))
        json_out = export_json(state)
        self.assertIn('"status": "blocked"', json_out)


class TestValidateStateStricter(unittest.TestCase):
    def test_event_type_channel_must_be_str(self):
        state = {"noveltyEvents": [{"event_type": 1, "channel": "snap"}]}
        self.assertIsNotNone(_validate_state(state))
        state = {"noveltyEvents": [{"event_type": "X", "channel": 1}]}
        self.assertIsNotNone(_validate_state(state))

    def test_reservation_fields_must_be_str(self):
        state = {"noveltyReservations": [{"reservation_id": 1, "status": "RESERVED", "channel": "snap"}]}
        self.assertIsNotNone(_validate_state(state))

    def test_ledger_channel_must_be_str(self):
        state = {"noveltyLedger": [{"channel": 1}]}
        self.assertIsNotNone(_validate_state(state))

    def test_valid_state_passes(self):
        state = {
            "noveltyEvents": [{"event_type": "X", "channel": "snap"}],
            "noveltyReservations": [{"reservation_id": "r", "status": "RESERVED", "channel": "snap"}],
            "noveltyLedger": [{"channel": "snap"}],
        }
        self.assertIsNone(_validate_state(state))


class TestApplySpliceRealVerdicts(unittest.TestCase):
    def test_distinct_allowed_true(self):
        # asal similarity/registry allowed verdict DISTINCT hai
        res = candidate_explanation({"verdict": "DISTINCT", "allowed": True, "similarity": 0.1})
        self.assertTrue(res["allowed"])
        res = candidate_explanation({"verdict": "DISTINCT", "allowed": False})
        self.assertFalse(res["allowed"])
        res = candidate_explanation({"verdict": "EXACT_DUPLICATE", "allowed": True})
        self.assertFalse(res["allowed"])
    def test_dimension_scores_dict_shape(self):
        v = {"verdict": "DISTINCT", "allowed": True,
             "dimension_scores": {"script": {"score": 0.4, "status": "TOKEN_JACCARD"},
                                  "hook": {"score": None, "status": "NO_TEXT"}}}
        res = candidate_explanation(v)
        self.assertEqual(res["dimension_scores"], {"script": 0.4})
        self.assertEqual(res["similarity"], 0.4)
    def test_override_reason_in_payload(self):
        state = {"noveltyEvents": [], "noveltyReservations": [],
                 "noveltyLedger": [{"channel": "snap", "candidate_id": "c1"}]}
        res = record_override(state, "c1", "cr1", "owner ne dekha", "owner",
                              "2024-01-01T00:00:00Z")
        self.assertEqual(res["status"], "recorded")
        self.assertEqual(state["noveltyEvents"][-1]["payload"]["reason"], "owner ne dekha")

if __name__ == "__main__":
    unittest.main()
