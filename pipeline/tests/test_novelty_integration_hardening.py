import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import novelty_integration as N

class T(unittest.TestCase):
    def test_nd_malformed_blocked(self):
        for bag, st, ch in [({}, "x", "snap"), ("x", {"noveltyLedger": []}, "snap"),
                            ({"_fp": "x"}, {"noveltyLedger": []}, "snap"),
                            ({"_fp": {}}, {"noveltyLedger": []}, ["snap"]),
                            ({"_fp": {}}, {"noveltyLedger": ["junk"]}, "snap"),
                            ({"_fp": {}}, {"noveltyLedger": [{"channel": "snap"}]}, "snap"),
                            ({"_fp": {}}, {"noveltyLedger": [{"channel": "snap", "_fp": "x"}]}, "snap")]:
            self.assertFalse(N.near_duplicate_check(bag, st, ch)["allowed"])
    def test_nd_empty_distinct(self):
        r = N.near_duplicate_check({"_fp": {}}, {"noveltyLedger": []}, "snap")
        self.assertTrue(r["allowed"]); self.assertEqual(r["verdict"], "DISTINCT")
        self.assertEqual(r["policy_version"], "novelty-v1")
    def test_helpers_no_crash(self):
        self.assertEqual(N.shingle_hashes(123), []); self.assertEqual(len(N.minhash_list(123)), 64)
        self.assertEqual(N.shingle_jaccard([["a"]], [["a"]]), 0.0)
        d = {}; d["self"] = d; self.assertEqual(N._coerce_str(d), "")
    def test_attach_coerce(self):
        bag = N.attach_shingles({"_fp": {}}, 123, None, demo=456)
        self.assertIn("script_fingerprint", bag["_fp"])
        with self.assertRaises(ValueError): N.attach_shingles("x", "a", "b")
    def test_build_guards(self):
        with self.assertRaises(ValueError): N.build_candidate("x", "snap")
        with self.assertRaises(ValueError): N.build_candidate({}, "")
        cand = N.build_candidate({"script": "hello world foo bar baz", "hook_line": "hi there you"}, "snap")
        self.assertIn("_fp", cand)
    def test_reserve_commit_happy_and_expired(self):
        st = {"noveltyLedger": [], "noveltyReservations": [
            {"job_id": "old", "channel": "snap", "status": "RESERVED",
             "reservation_id": "r-old", "lease_version": 1,
             "expires_at": "2020-01-01T00:00:00Z"}]}
        r = N.reserve_before_generation(st, {"script": "brand new moonlight river shayari lines",
            "hook_line": "chaandni raat"}, "snap", "old", "2026-12-15T00:00:00Z")
        self.assertTrue(r["ok"]); self.assertNotEqual(r["reservation_id"], "r-old")
        c = N.commit_after_generation(st, r["reservation_id"], r["lease_version"],
            "sha256-" + "b" * 64, "2026-12-15T00:30:00Z", "snap", "old", r["candidate"], candidate_kwargs={"script": "brand new moonlight river shayari lines", "hook": "chaandni raat"})
        self.assertTrue(c["ok"])
        nd = N.near_duplicate_check(r["candidate"], st, "snap")
        self.assertFalse(nd["allowed"])
    def test_reserve_malformed(self):
        self.assertFalse(N.reserve_before_generation("x", {}, "snap", "j", "2026-12-15T00:00:00Z")["ok"])
        self.assertFalse(N.commit_after_generation("x", "r", 1, "a"*64,
            "2026-12-15T00:00:00Z", "snap", "j", {})["ok"])
    def test_legacy_id_only_same_post_retry_does_not_match_its_own_ledger(self):
        import novelty_registry as R
        script = "same post ka naya visual caption nahin"
        hook = "ek alag visual hook"
        state = {"noveltyLedger": [], "noveltyReservations": [],
                 "noveltyEvents": []}
        recorded = R.record(
            state, "snap", job_id="photo-old", post_id="photo-stable-id",
            script=script, hook=hook, kind="photo_post")
        self.assertTrue(recorded["ok"], recorded)

        # Old queued rows sometimes store only id, not post_id. The exact
        # stable id is enough to resume the same job; unrelated posts block.
        same = N.reserve_before_generation(
            state, {"id": "photo-stable-id", "kind": "photo_post",
                    "script": script, "hook_line": hook},
            "snap", "photo-stable-id", "2026-12-16T12:00:00Z")
        self.assertTrue(same["ok"], same)

        other = N.reserve_before_generation(
            state, {"id": "photo-other-id", "kind": "photo_post",
                    "script": script, "hook_line": hook},
            "snap", "photo-other-id", "2026-12-16T12:00:00Z")
        self.assertFalse(other["ok"], other)

    def test_ramtech(self):
        self.assertFalse(N.ramtech_ledger_check("x", topic="hi")["ok"])
        st = {}
        self.assertTrue(N.ramtech_ledger_record(st, topic="crm demo topic",
            hook="hook words", job_id="rj1")["ok"])
        self.assertFalse(N.ramtech_ledger_check(st, topic="crm demo topic")["ok"])

class TestApplySpliceRegistryCap(unittest.TestCase):
    def test_gate_huge_script_blocked_not_crash(self):
        # fingerprints canonicalize cap (200k) ValueError deta hai; registry
        # gate use blocked verdict mein badle, crash nahi.
        import novelty_registry as R
        r = R.gate({"noveltyLedger": []}, "snap", script="shabd " * 50000, hook="hook")
        self.assertFalse(r["ok"]); self.assertFalse(r["allowed"])

    def test_reserve_ttl_passthrough(self):
        st = {"noveltyLedger": [], "noveltyReservations": []}
        r = N.reserve_before_generation(st, {"script": "ttl wala alag script shabdon ke saath",
            "hook_line": "ttl hook"}, "snap", "ttljob", "2026-12-15T00:00:00Z",
            ttl_seconds=7200)
        self.assertTrue(r["ok"])
        self.assertEqual(st["noveltyReservations"][-1]["expires_at"],
                         "2026-12-15T02:00:00+00:00")
        bad = N.reserve_before_generation({"noveltyLedger": [], "noveltyReservations": []},
            {"script": "ttl wala alag script shabdon ke saath", "hook_line": "ttl hook"},
            "snap", "ttljob2", "2026-12-15T00:00:00Z", ttl_seconds=0)
        self.assertFalse(bad["ok"])

if __name__ == "__main__":
    unittest.main()
