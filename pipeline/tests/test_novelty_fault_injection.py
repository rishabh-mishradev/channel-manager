# pipeline/tests/test_novelty_fault_injection.py
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

for _mod in ("novelty_integration", "novelty_registry", "novelty_lifecycle"):
    if _mod not in sys.modules:
        sys.modules[_mod] = types.ModuleType(_mod)

from novelty_dashboard import report, record_override, export_json, export_csv

NOW = "2026-12-17T10:00:00+00:00"
T = "2026-12-17T09:30:00+00:00"


class SupabaseConflictError(Exception):
    pass


class FakeConflictClient:
    def reserve_with_cas(self, *args, **kwargs):
        raise SupabaseConflictError("row conflict")


def _state_with_events(events, reservations=None, ledger=None):
    return {
        "noveltyEvents": events or [],
        "noveltyReservations": reservations or [],
        "noveltyLedger": ledger or [],
    }


def _ev(etype, ch="snap", rc="", rid="", cid="c", job="j"):
    return {
        "event_id": "id", "channel": ch, "creative_id": cid,
        "event_type": etype, "reason_code": rc, "job_id": job,
        "reservation_id": rid, "created_at": T, "idempotency_key": "",
    }


def _res(status, rid="r", ch="snap"):
    return {
        "reservation_id": rid, "channel": ch, "creative_id": "c",
        "job_id": "j", "status": status, "candidate_fingerprint": "fp",
        "created_at": T, "expires_at": T, "lease_owner": "o",
        "lease_version": 1, "policy_version": "v1", "asset_sha": "",
    }


class TestFaultInjection(unittest.TestCase):
    def test_malformed_ledger_blocked(self):
        st = _state_with_events([], ledger=[{"x": 1}])
        out = report(st, now_iso=NOW)
        self.assertFalse(out["ok"])
        self.assertEqual(out["status"], "blocked")

    def test_malformed_reservations_blocked(self):
        st = _state_with_events([], reservations="oops")
        out = report(st, now_iso=NOW)
        self.assertFalse(out["ok"])

    def test_malformed_events_blocked(self):
        st = _state_with_events([17])
        out = report(st, now_iso=NOW)
        self.assertFalse(out["ok"])

    def test_expired_reservation_counted(self):
        events = [
            _ev("RESERVATION_EXPIRED", rid="r_old"),
            _ev("NOVELTY_RESERVED", rid="r_live"),
        ]
        reservations = [_res("EXPIRED", "r_old"), _res("RESERVED", "r_live")]
        out = report(_state_with_events(events, reservations), now_iso=NOW)
        self.assertTrue(out["ok"])
        self.assertEqual(out["channels"]["snap"]["expired_reservations"], 1)
        self.assertEqual(out["channels"]["snap"]["active_reservations"], 1)

    def test_cas_conflict_hold(self):
        client = FakeConflictClient()
        with self.assertRaises(SupabaseConflictError):
            client.reserve_with_cas(
                {"reservation_id": "r1", "lease_version": 1}
            )
        events = [_ev("NOVELTY_CHECKED", rc="CAS_CONFLICT")]
        out = report(_state_with_events(events), now_iso=NOW)
        self.assertTrue(out["ok"])
        self.assertEqual(out["channels"]["snap"]["cas_conflicts"], 1)

    def test_failed_generation_releases(self):
        events = [
            _ev("NOVELTY_RESERVED", rid="r1"),
            _ev("GENERATION_FAILED", rid="r1"),
            _ev("RESERVATION_RELEASED", rid="r1"),
        ]
        reservations = [_res("RELEASED", "r1")]
        out = report(_state_with_events(events, reservations), now_iso=NOW)
        self.assertTrue(out["ok"])
        snap = out["channels"]["snap"]
        self.assertEqual(snap["active_reservations"], 0)
        self.assertEqual(snap["generation_failures"], 1)

    def test_derivative_does_not_consume_slot(self):
        events = [_ev("RESERVATION_RELEASED", rid="r1")]
        reservations = [_res("RELEASED", "r1")]
        ledger = [{
            "channel": "snap", "job_id": "jD", "seq": 2,
            "creative_id": "cD", "kind": "derivative",
            "candidate_id": "candD", "script_sig": "a" * 16,
            "_fp": {"script_fingerprint": {"value": "f" * 32,
                                           "shingle_hashes": []}},
        }]
        out = report(
            _state_with_events(events, reservations, ledger), now_iso=NOW
        )
        self.assertTrue(out["ok"])
        self.assertEqual(out["channels"]["snap"]["active_reservations"], 0)
        self.assertEqual(out["channels"]["snap"]["legacy_unverified"], 0)

    def test_duplicate_idempotency_key_events_kept(self):
        # record_override candidate ko ledger mein dhoondhta hai —
        # cand1 entry bina override blocked hota hai (fixture sudhaar).
        st = _state_with_events([], ledger=[{
            "channel": "snap", "job_id": "j1", "seq": 1,
            "creative_id": "cand1", "candidate_id": "cand1",
            "script_sig": "a" * 16,
            "_fp": {"script_fingerprint": {"value": "f" * 32,
                                           "shingle_hashes": []}},
        }])
        a = record_override(st, "cand1", "old1", "why", "owner", NOW)
        b = record_override(st, "cand1", "old1", "why", "owner", NOW)
        self.assertEqual(a["idempotency_key"], b["idempotency_key"])
        self.assertEqual(a["event_id"], b["event_id"])  # Muse splice: idempotent
        self.assertEqual(len(st["noveltyEvents"]), 1)

    def test_override_on_malformed_state_blocked(self):
        st = {"noveltyEvents": "malformed"}  # Muse splice: missing keys = empty per spec
        out = record_override(st, "c", "m", "reason", "owner", NOW)
        self.assertFalse(out["ok"])

    def test_zero_network(self):
        st = _state_with_events(
            [_ev("NOVELTY_CHECKED", rc="CLEAR")], [_res("RESERVED")]
        )
        with mock.patch("socket.socket",
                        side_effect=AssertionError("network")), \
             mock.patch("urllib.request.urlopen",
                        side_effect=AssertionError("network")):
            out = report(st, now_iso=NOW)
            self.assertTrue(out["ok"])
            self.assertIsInstance(export_json(st), str)
            self.assertIsInstance(export_csv(st), str)


if __name__ == "__main__":
    unittest.main()
