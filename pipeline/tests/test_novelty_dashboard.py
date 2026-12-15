# pipeline/tests/test_novelty_dashboard.py
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

for _mod in ("novelty_integration", "novelty_registry", "novelty_lifecycle"):
    if _mod not in sys.modules:
        sys.modules[_mod] = types.ModuleType(_mod)

from novelty_dashboard import (
    report,
    candidate_explanation,
    export_json,
    export_csv,
    record_override,
)

NOW = "2026-12-17T10:00:00+00:00"
T_OLD = "2026-12-17T09:30:00+00:00"


def _base_state():
    events = [
        {"event_id": "e1", "channel": "snap", "creative_id": "c1",
         "event_type": "NOVELTY_CHECKED", "reason_code": "EXACT_MATCH",
         "created_at": T_OLD, "job_id": "j1", "reservation_id": "",
         "idempotency_key": ""},
        {"event_id": "e2", "channel": "snap", "creative_id": "c2",
         "event_type": "NOVELTY_RESERVED", "reason_code": "NEAR_DUP",
         "created_at": T_OLD, "job_id": "j2", "reservation_id": "r2",
         "idempotency_key": ""},
        {"event_id": "e3", "channel": "snap", "creative_id": "c3",
         "event_type": "NOVELTY_CHECKED", "reason_code": "CLEAR",
         "created_at": T_OLD, "job_id": "j3", "reservation_id": "",
         "idempotency_key": ""},
        {"event_id": "e4", "channel": "snap", "creative_id": "c4",
         "event_type": "GENERATION_FAILED", "reason_code": "",
         "created_at": T_OLD, "job_id": "j4", "reservation_id": "r4",
         "idempotency_key": ""},
        {"event_id": "e5", "channel": "snap", "creative_id": "c5",
         "event_type": "RESERVATION_EXPIRED", "reason_code": "",
         "created_at": T_OLD, "job_id": "", "reservation_id": "r5",
         "idempotency_key": ""},
        {"event_id": "e6", "channel": "snap", "creative_id": "c6",
         "event_type": "NOVELTY_CHECKED", "reason_code": "CAS_CONFLICT",
         "created_at": T_OLD, "job_id": "", "reservation_id": "",
         "idempotency_key": ""},
        {"event_id": "e7", "channel": "snap", "creative_id": "c7",
         "event_type": "NOVELTY_CHECKED", "reason_code": "RECHECK_REQUIRED",
         "created_at": T_OLD, "job_id": "", "reservation_id": "",
         "idempotency_key": ""},
    ]
    reservations = [
        {"reservation_id": "r1", "channel": "snap", "creative_id": "c1",
         "job_id": "j1", "status": "RESERVED", "candidate_fingerprint": "fp",
         "created_at": T_OLD, "expires_at": T_OLD, "lease_owner": "o",
         "lease_version": 1, "policy_version": "v1", "asset_sha": ""},
        {"reservation_id": "r2", "channel": "snap", "creative_id": "c2",
         "job_id": "j2", "status": "GENERATING",
         "candidate_fingerprint": "fp", "created_at": T_OLD,
         "expires_at": T_OLD, "lease_owner": "o", "lease_version": 1,
         "policy_version": "v1", "asset_sha": ""},
        {"reservation_id": "rx", "channel": "ramtech", "creative_id": "c9",
         "job_id": "", "status": "RELEASED", "candidate_fingerprint": "fp",
         "created_at": T_OLD, "expires_at": T_OLD, "lease_owner": "",
         "lease_version": 0, "policy_version": "", "asset_sha": ""},
    ]
    ledger = [
        {"channel": "snap", "job_id": "j1", "seq": 1,
         "creative_id": "c1", "kind": "original", "candidate_id": "cand1",
         "script_sig": "a" * 16, "hook_sig": "b" * 16,
         "visual_sig": "c" * 16, "audio_sig": "d" * 16,
         "_fp": {
             "script_fingerprint": {
                 "version": 1, "value": "f" * 32,
                 "shingle_hashes": ["h1", "h2"], "minhash": ["m1"],
             },
             "hook_fingerprint": {"value": "g" * 32},
             "topic_fingerprint": {"value": "h" * 32},
             "metadata_fingerprint": {"value": "i" * 32},
             "visual_fingerprint": {"value": "j" * 32},
             "audio_fingerprint": {"value": "k" * 32},
             "structure_fingerprint": {"value": "l" * 32},
         }},
        {"channel": "ramtech", "job_id": "j9", "seq": 9,
         "creative_id": "c9", "kind": "legacy", "candidate_id": "cand9",
         "script_sig": "e" * 16, "topic_sig": "t" * 16,
         "demo_sig": "d" * 16, "cta_sig": "c" * 16},
    ]
    return {"noveltyEvents": events, "noveltyReservations": reservations,
            "noveltyLedger": ledger}


class TestReport(unittest.TestCase):
    def test_counts_per_channel(self):
        out = report(_base_state(), now_iso=NOW)
        self.assertTrue(out["ok"], out)
        snap = out["channels"]["snap"]
        self.assertEqual(snap["active_reservations"], 2)
        self.assertEqual(snap["exact_blocked"], 1)
        self.assertEqual(snap["near_held"], 1)
        self.assertEqual(snap["cleared"], 1)
        self.assertEqual(snap["generation_failures"], 1)
        self.assertEqual(snap["expired_reservations"], 1)
        self.assertEqual(snap["cas_conflicts"], 1)
        self.assertEqual(snap["recheck_required"], 1)
        self.assertEqual(snap["legacy_unverified"], 0)
        self.assertEqual(snap["last60_coverage"], 1)  # Muse splice: ledger-based coverage
        self.assertEqual(out["channels"]["ramtech"]["legacy_unverified"], 1)
        self.assertEqual(out["generated_at"], NOW)

    def test_malformed_state_blocked(self):
        st = _base_state()
        st["noveltyEvents"] = {}
        out = report(st, now_iso=NOW)
        self.assertFalse(out["ok"])
        self.assertEqual(out["status"], "blocked")

    def test_missing_keys_empty_not_malformed(self):
        out = report({}, now_iso=NOW)
        self.assertTrue(out["ok"])
        self.assertEqual(set(out["channels"]), {"snap","editing","ramtech"})  # Muse splice
        self.assertEqual(out["generated_at"], NOW)

    def test_malformed_ledger(self):
        st = _base_state()
        st["noveltyLedger"] = [{"x": 1}]
        out = report(st, now_iso=NOW)
        self.assertFalse(out["ok"])

    def test_malformed_reservations(self):
        st = _base_state()
        st["noveltyReservations"] = [42]
        out = report(st, now_iso=NOW)
        self.assertFalse(out["ok"])


class TestExport(unittest.TestCase):
    def test_export_no_script(self):
        st = _base_state()
        st["noveltyLedger"][0]["raw_script"] = (
            "RAW SCRIPT SECRET LEAK TEXT"
        )
        j = export_json(st)
        self.assertNotIn("RAW SCRIPT SECRET LEAK TEXT", j)
        c = export_csv(st)
        self.assertNotIn("RAW SCRIPT SECRET LEAK TEXT", c)

    def test_export_no_shingle_words(self):
        st = _base_state()
        st["noveltyLedger"][0]["_fp"]["script_fingerprint"]["shingle_hashes"] = [
            "word_one", "word_two",
        ]
        j = export_json(st)
        self.assertNotIn("word_one", j)
        self.assertNotIn("word_two", j)
        c = export_csv(st)
        self.assertNotIn("word_one", c)

    def test_export_malformed_blocked(self):
        st = {"noveltyEvents": "nope"}
        self.assertIn("blocked", export_json(st))
        self.assertIn("blocked", export_csv(st))


class TestOverride(unittest.TestCase):
    def test_override_requires_reason(self):
        out = record_override(_base_state(), "cand1", "old1", "", "owner",
                              NOW)
        self.assertFalse(out["ok"])
        self.assertEqual(out["status"], "blocked")

    def test_override_requires_owner(self):
        out = record_override(_base_state(), "cand1", "old1", "why", "",
                              NOW)
        self.assertFalse(out["ok"])

    def test_override_cannot_clear_blocked_codes(self):
        for code in ("PRIVACY", "CORRUPT_LEDGER", "POSTING_LOCK",
                     "INVALID_ASSET", "NOVELTY_CHECK_BLOCKED"):
            out = record_override(_base_state(), "cand1", "old1", "why",
                                  "owner", NOW, blocked_reason_code=code)
            self.assertFalse(out["ok"], code)

    def test_override_records_event(self):
        st = _base_state()
        out = record_override(st, "cand1", "old1", "user override", "owner",
                              NOW)
        self.assertTrue(out["ok"])
        self.assertEqual(out["status"], "recorded")
        ev = st["noveltyEvents"][-1]
        self.assertEqual(ev["event_type"], "OWNER_OVERRIDE")
        self.assertTrue(ev["idempotency_key"])

    def test_override_idempotency_key_stable(self):
        out1 = record_override(_base_state(), "cand1", "old1", "why",
                               "owner", NOW)
        out2 = record_override(_base_state(), "cand1", "old1", "why",
                               "owner", NOW)
        self.assertEqual(out1["idempotency_key"], out2["idempotency_key"])


class TestExplanation(unittest.TestCase):
    def test_shape(self):
        verdict = {
            "verdict": "EXACT", "allowed": False,
            "matched_creative_id": "old1", "similarity": 0.97,
            "dimension_scores": {"script": 0.99, "hook": 0.95},
            "reasons": ["identical script fingerprint"], "policy_version": "v3",
        }
        ex = candidate_explanation(verdict)
        self.assertEqual(ex["verdict"], "EXACT")
        self.assertFalse(ex["allowed"])
        self.assertEqual(ex["matched_creative_id"], "old1")
        self.assertEqual(ex["similarity"], 0.97)
        self.assertIsInstance(ex["dimension_scores"], dict)
        self.assertIsInstance(ex["reasons"], list)
        self.assertIn("Exact", ex["summary_hi"])

    def test_invalid_verdict_does_not_crash(self):
        ex = candidate_explanation(None)
        self.assertEqual(ex["verdict"], "INVALID")
        self.assertIn("summary_hi", ex)


if __name__ == "__main__":
    unittest.main()
