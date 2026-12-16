# tests/test_novelty_lifecycle.py
import unittest
import copy
import sys
import os

# Ensure pipeline dir is on path (tests insert it)
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import novelty_lifecycle as L


class TestNoveltyLifecycle(unittest.TestCase):

    def setUp(self):
        self.state = {}
        self.now = "2025-01-01T00:00:00+00:00"
        self.fp = {"a": {"value": "v1"}}
        self.fp2 = {"a": {"value": "v2"}}

    # ---------- Bug 1: ttl_seconds validation ----------
    def test_reserve_ttl_invalid(self):
        for bad in [-10, 0, True, "x", float('nan'), 10**18]:
            with self.subTest(bad=bad):
                state = {}
                res = L.reserve(state, "snap", "job1", self.fp, self.now, ttl_seconds=bad)
                self.assertFalse(res["ok"])
                self.assertEqual(res["status"], "blocked")
                self.assertEqual(state, {})  # no mutation

    def test_reserve_ttl_valid(self):
        res = L.reserve(self.state, "snap", "job1", self.fp, self.now, ttl_seconds=60)
        self.assertTrue(res["ok"])

    # ---------- Bug 2: malformed now_iso ----------
    def test_reserve_malformed_now(self):
        state = {}
        res = L.reserve(state, "snap", "job1", self.fp, "notdate")
        self.assertFalse(res["ok"])
        self.assertEqual(state, {})

    def test_start_generation_malformed_now(self):
        state = {}
        res = L.start_generation(state, "id", 1, "bad")
        self.assertFalse(res["ok"])
        self.assertEqual(state, {})

    def test_commit_malformed_now(self):
        state = {}
        res = L.commit_generated(state, "id", 1, "sha256-" + "a"*64, "bad")
        self.assertFalse(res["ok"])
        self.assertEqual(state, {})

    def test_release_malformed_now(self):
        state = {}
        res = L.release(state, "id", None, "bad")
        self.assertFalse(res["ok"])
        self.assertEqual(state, {})

    def test_expire_malformed_now(self):
        state = {}
        res = L.expire(state, "bad")
        self.assertFalse(res["ok"])
        self.assertEqual(state, {})

    # ---------- Bug 3: lease_version validation ----------
    def test_start_generation_lease_version_invalid(self):
        state = {}
        # First create a valid reservation
        res = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res["reservation"]["reservation_id"]
        for bad in ["x", True, 0, -1]:
            with self.subTest(bad=bad):
                state_copy = copy.deepcopy(state)
                r = L.start_generation(state_copy, rid, bad, self.now)
                self.assertFalse(r["ok"])
                self.assertEqual(state_copy, state)  # no mutation

    def test_start_generation_stored_lease_version_malformed(self):
        state = {}
        res = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res["reservation"]["reservation_id"]
        state["noveltyReservations"][0]["lease_version"] = "x"
        r = L.start_generation(state, rid, 1, self.now)
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "MALFORMED_RESERVATION")

    # ---------- Bug 4: commit expiry check ----------
    def test_commit_after_expiry_blocked(self):
        state = {}
        res = L.reserve(state, "snap", "job1", self.fp, self.now, ttl_seconds=1)
        rid = res["reservation"]["reservation_id"]
        # Simulate time passing
        later = "2026-01-01T00:00:00+00:00"
        r = L.commit_generated(state, rid, 1, "sha256-" + "a"*64, later)
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "RESERVATION_EXPIRED")
        self.assertEqual(state["noveltyReservations"][0]["status"], "RESERVED")  # unchanged

    def test_commit_malformed_expires_at_blocked(self):
        state = {}
        res = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res["reservation"]["reservation_id"]
        state["noveltyReservations"][0]["expires_at"] = "garbage"
        r = L.commit_generated(state, rid, 1, "sha256-" + "a"*64, self.now)
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "MALFORMED_RESERVATION")

    # ---------- Bug 5: asset_sha type ----------
    def test_commit_asset_sha_non_string(self):
        state = {}
        res = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res["reservation"]["reservation_id"]
        r = L.commit_generated(state, rid, 1, 123, self.now)
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "INVALID_ASSET_SHA")

    # ---------- Bug 6: candidate_fp malformed handling ----------
    def test_reserve_candidate_fp_list_value(self):
        state = {}
        fp = {"a": {"value": ["v1"]}}
        res = L.reserve(state, "snap", "job1", fp, self.now)
        self.assertFalse(res["ok"])  # zero available values

    def test_reserve_candidate_fp_missing_value_key(self):
        state = {}
        fp = {"a": {"other": "x"}}
        res = L.reserve(state, "snap", "job1", fp, self.now)
        self.assertFalse(res["ok"])

    def test_conflict_scan_malformed_stored_fp(self):
        state = {}
        # Create first reservation with valid fp
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        # Corrupt stored fp
        state["noveltyReservations"][0]["candidate_fingerprint"] = "not a dict"
        # Second reservation with different job but overlapping value should not crash
        res2 = L.reserve(state, "snap", "job2", self.fp, self.now)
        # Should be allowed because stored fp malformed -> no conflict
        self.assertTrue(res2["ok"])

    # ---------- Bug 7: _append_event robustness ----------
    def test_append_event_malformed_seq(self):
        state = {"noveltyReservations": [], "noveltyEvents": [{"seq": "x", "event_id": "e1"}]}
        res = L.reserve(state, "snap", "job1", self.fp, self.now)
        self.assertTrue(res["ok"])
        events = state["noveltyEvents"]
        self.assertEqual(len(events), 2)
        self.assertEqual(events[1]["seq"], 1)  # max valid seq 0 +1

    def test_append_event_idempotency_non_string(self):
        state = {"noveltyReservations": [], "noveltyEvents": []}
        # Manually add event with non-string idempotency_key
        L._append_event(state, "X", "snap", "job1", idempotency_key=123)
        self.assertEqual(len(state["noveltyEvents"]), 1)
        # Second call with same non-string should not match, creates new
        L._append_event(state, "X", "snap", "job1", idempotency_key=123)
        self.assertEqual(len(state["noveltyEvents"]), 2)

    # ---------- Bug 8: expire partial mutation ----------
    def test_expire_malformed_second_reservation_no_mutation(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now, ttl_seconds=1)
        res2 = L.reserve(state, "snap", "job2", self.fp2, self.now, ttl_seconds=1)
        # Ensure we have two distinct reservations
        self.assertEqual(len(state["noveltyReservations"]), 2)
        # Corrupt second reservation expires_at
        state["noveltyReservations"][1]["expires_at"] = "bad"
        before = copy.deepcopy(state)
        later = "2026-01-01T00:00:00+00:00"
        r = L.expire(state, later)
        self.assertFalse(r["ok"])
        self.assertEqual(state, before)  # unchanged

    # ---------- Bug 9: TRANSITIONS fix ----------
    def test_transition_rejected_to_published_forbidden(self):
        self.assertFalse(L.validate_transition("REJECTED", "PUBLISHED"))
        self.assertTrue(L.validate_transition("REJECTED", "CANDIDATE"))

    def test_terminal_states_no_outgoing(self):
        for s in ["BLOCKED", "FAILED", "EXPIRED", "RELEASED", "PUBLISHED"]:
            self.assertEqual(L.TRANSITIONS[s], set())

    # ---------- Bug 10: job_id and lease_owner validation ----------
    def test_reserve_job_id_whitespace(self):
        state = {}
        res = L.reserve(state, "snap", "   ", self.fp, self.now)
        self.assertFalse(res["ok"])

    def test_reserve_lease_owner_non_string(self):
        state = {}
        res = L.reserve(state, "snap", "job1", self.fp, self.now, lease_owner=123)
        self.assertFalse(res["ok"])

    # ---------- Bug 11: deepcopy candidate_fp ----------
    def test_reserve_deepcopy_fp(self):
        state = {}
        fp = {"a": {"value": "v1"}}
        res = L.reserve(state, "snap", "job1", fp, self.now)
        # Mutate original fp
        fp["a"]["value"] = "changed"
        stored = state["noveltyReservations"][0]["candidate_fingerprint"]
        self.assertEqual(stored["a"]["value"], "v1")

    # ---------- Bug 12: same job+channel different fp conflict ----------
    def test_reserve_same_job_channel_different_fp_conflict(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        res2 = L.reserve(state, "snap", "job1", self.fp2, self.now)
        self.assertFalse(res2["ok"])
        self.assertEqual(res2["verdict"], "NOVELTY_RESERVED_CONFLICT")

    def test_reserve_same_job_channel_same_fp_duplicate(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        res2 = L.reserve(state, "snap", "job1", self.fp, self.now)
        self.assertTrue(res2["ok"])
        self.assertTrue(res2["duplicate"])

    # ---------- Bug 13: duplicate reservation_id rows ----------
    def test_start_generation_duplicate_reservation_id(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res1["reservation"]["reservation_id"]
        # Add duplicate row
        state["noveltyReservations"].append(copy.deepcopy(state["noveltyReservations"][0]))
        r = L.start_generation(state, rid, 1, self.now)
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "MALFORMED_STATE")

    def test_reservation_id_non_string(self):
        state = {}
        res = L.start_generation(state, 123, 1, self.now)
        self.assertFalse(res["ok"])

    # ---------- Bug 14: release reason type and missing keys ----------
    def test_release_reason_list_blocked(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res1["reservation"]["reservation_id"]
        r = L.release(state, rid, ["reason"], self.now)
        self.assertFalse(r["ok"])
        self.assertEqual(state["noveltyReservations"][0]["status"], "RESERVED")

    def test_release_missing_channel_job_id_no_crash(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res1["reservation"]["reservation_id"]
        del state["noveltyReservations"][0]["channel"]
        del state["noveltyReservations"][0]["job_id"]
        r = L.release(state, rid, None, self.now)
        self.assertTrue(r["ok"])

    # ---------- Bug 15: no mutation on blocked ----------
    def test_reserve_blocked_no_mutation(self):
        state = {"noveltyReservations": [], "noveltyEvents": []}
        before = copy.deepcopy(state)
        res = L.reserve(state, "bad_channel", "job1", self.fp, self.now)
        self.assertFalse(res["ok"])
        self.assertEqual(state, before)

    def test_start_generation_blocked_no_mutation(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res1["reservation"]["reservation_id"]
        before = copy.deepcopy(state)
        r = L.start_generation(state, rid, 2, self.now)  # wrong lease_version
        self.assertFalse(r["ok"])
        self.assertEqual(state, before)

    def test_commit_blocked_no_mutation(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res1["reservation"]["reservation_id"]
        before = copy.deepcopy(state)
        r = L.commit_generated(state, rid, 1, "badsha", self.now)
        self.assertFalse(r["ok"])
        self.assertEqual(state, before)

    def test_release_blocked_no_mutation(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res1["reservation"]["reservation_id"]
        # Change status to GENERATED to make release invalid
        state["noveltyReservations"][0]["status"] = "GENERATED"
        before = copy.deepcopy(state)
        r = L.release(state, rid, None, self.now)
        self.assertFalse(r["ok"])
        self.assertEqual(state, before)

    # ---------- Bug 16: validate_transition type safety ----------
    def test_validate_transition_non_string(self):
        self.assertFalse(L.validate_transition(["x"], "Y"))
        self.assertFalse(L.validate_transition("X", ["Y"]))
        self.assertFalse(L.validate_transition(123, "Y"))

    # ---------- Bug 17: expire idempotent and only active ----------
    def test_expire_idempotent(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now, ttl_seconds=1)
        later = "2026-01-01T00:00:00+00:00"
        r1 = L.expire(state, later)
        self.assertTrue(r1["ok"])
        self.assertEqual(r1["count"], 1)
        r2 = L.expire(state, later)
        self.assertTrue(r2["ok"])
        self.assertEqual(r2["count"], 0)

    def test_expire_only_active(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now, ttl_seconds=1)
        # Manually set status to RELEASED
        state["noveltyReservations"][0]["status"] = "RELEASED"
        later = "2026-01-01T00:00:00+00:00"
        r = L.expire(state, later)
        self.assertTrue(r["ok"])
        self.assertEqual(r["count"], 0)

    # ---------- Bug 18: commit idempotent duplicate ----------
    def test_commit_duplicate_same_sha(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res1["reservation"]["reservation_id"]
        sha = "sha256-" + "a"*64
        r1 = L.commit_generated(state, rid, 1, sha, self.now)
        self.assertTrue(r1["ok"])
        r2 = L.commit_generated(state, rid, 1, sha, self.now)
        self.assertTrue(r2["ok"])
        self.assertTrue(r2["duplicate"])

    def test_commit_duplicate_different_sha_blocked(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res1["reservation"]["reservation_id"]
        sha1 = "sha256-" + "a"*64
        sha2 = "sha256-" + "b"*64
        r1 = L.commit_generated(state, rid, 1, sha1, self.now)
        self.assertTrue(r1["ok"])
        r2 = L.commit_generated(state, rid, 1, sha2, self.now)
        self.assertFalse(r2["ok"])
        self.assertEqual(r2["verdict"], "INVALID_STATUS")

    # ---------- Happy path ----------
    def test_happy_path_reserve_start_commit(self):
        state = {}
        res = L.reserve(state, "snap", "job1", self.fp, self.now)
        self.assertTrue(res["ok"])
        rid = res["reservation"]["reservation_id"]
        r = L.start_generation(state, rid, 1, self.now)
        self.assertTrue(r["ok"])
        self.assertEqual(state["noveltyReservations"][0]["status"], "GENERATING")
        sha = "sha256-" + "a"*64
        r = L.commit_generated(state, rid, 1, sha, self.now)
        self.assertTrue(r["ok"])
        self.assertEqual(state["noveltyReservations"][0]["status"], "GENERATED")
        self.assertEqual(state["noveltyReservations"][0]["asset_sha"], sha)

    def test_release_happy(self):
        state = {}
        res = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res["reservation"]["reservation_id"]
        r = L.release(state, rid, "manual", self.now)
        self.assertTrue(r["ok"])
        self.assertEqual(state["noveltyReservations"][0]["status"], "RELEASED")

    def test_expire_happy(self):
        state = {}
        res = L.reserve(state, "snap", "job1", self.fp, self.now, ttl_seconds=1)
        later = "2026-01-01T00:00:00+00:00"
        r = L.expire(state, later)
        self.assertTrue(r["ok"])
        self.assertEqual(r["count"], 1)
        self.assertEqual(state["noveltyReservations"][0]["status"], "EXPIRED")

    def test_reserve_conflict_different_job(self):
        # Naya adopted vyavhaar (16 Dec): wahi creative naya job id
        # lekar aaye toh reservation saunp do, run mat roko.
        # Hissa mile par fingerprint alag ho toh ab bhi block.
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        # Turant dusra job = takraav (concurrency ek hi jeetega);
        # 10 min se purani atki reservation adopted hogi.
        res2 = L.reserve(state, "snap", "job2", self.fp, self.now)
        self.assertFalse(res2["ok"])
        import datetime as _dt
        _later = (_dt.datetime.fromisoformat(
            self.now.replace("Z", "+00:00"))
            + _dt.timedelta(minutes=30)).isoformat()
        # ChatGPT Generation Fix: alag job same script adoption
        # unsafe — purani reservation par bhi block.
        res2 = L.reserve(state, "snap", "job2", self.fp, _later)
        self.assertFalse(res2["ok"])
        fp2 = dict(self.fp)
        fp2["script_fingerprint"] = {"value": "v1"}
        res3 = L.reserve(state, "snap", "job3", fp2, _later)
        self.assertFalse(res3["ok"])
        self.assertEqual(res3["verdict"], "NOVELTY_RESERVED_CONFLICT")

    def test_state_keys_added_on_success(self):
        state = {}
        res = L.reserve(state, "snap", "job1", self.fp, self.now)
        self.assertIn("noveltyReservations", state)
        self.assertIn("noveltyEvents", state)


if __name__ == "__main__":
    unittest.main()
