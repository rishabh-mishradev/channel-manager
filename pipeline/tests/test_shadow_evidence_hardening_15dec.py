"""Shadow evidence hardening tests (15 Dec 2026, lane D)."""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import unittest
import shadow_evidence as E


def _sha(hex_char="a"):
    return hex_char * 64


def _ev(i, verdict="PASS", date=None, items=None, quota=None,
         repeats=0, posting=0, lock="", proofs=None, reasons=None):
    return E.build_daily_evidence(
        i, date or f"2026-12-{10+i:02d}", verdict,
        items if items is not None else {"items": 3, "ready": 3},
        quota if quota is not None else {"groq": 2},
        repeats, posting, lock,
        proofs if proofs is not None else {"ready": 3, "checked": 3, "missing": 0},
        reasons if reasons is not None else [])


def _chain_7():
    c = E.EvidenceChain()
    for i in range(7):
        c.append(_ev(i))
    return c


def _distinct_items(n=21):
    """21 distinct fingerprints (no-repeat rule)."""
    return [{"status": "ready", "player_checked": True,
             "fingerprint": format(i, "064x")} for i in range(n)]


class ShadowEvidenceHardening(unittest.TestCase):

    def test_probe_payload_hides_repeat_posting(self):
        c = E.EvidenceChain()
        for i in range(7):
            c.append(_ev(i, verdict="PARTIAL", repeats=5, posting=2))
        items = _distinct_items()
        ok = E.evaluate_pass_fail(c, {"short": 20, "long_song": 1},
                                  0, 0, items)
        self.assertEqual(ok["verdict"], "FAIL")
        self.assertFalse(ok["ready_for_owner_final_ok"])
        self.assertTrue(any("payload repeat" in p for p in ok["problems"]))
        self.assertTrue(any("payload posting" in p for p in ok["problems"]))

    def test_empty_chain_verify_invalid(self):
        c = E.EvidenceChain()
        v = c.verify()
        self.assertFalse(v["valid"])
        self.assertTrue(any("khali" in p for p in v["problems"]))

    def test_middle_delete_chain_verify_invalid(self):
        c = _chain_7()
        del c.blocks[3]
        self.assertFalse(c.verify()["valid"])

    def test_append_rejects_publishing_permission_true(self):
        c = E.EvidenceChain()
        ev = _ev(0)
        ev["payload"]["publishing_permission"] = True
        with self.assertRaises(ValueError):
            c.append(ev)

    def test_append_rejects_posting_attempts_9(self):
        c = E.EvidenceChain()
        ev = _ev(0)
        ev["payload"]["posting_attempts"] = 9
        with self.assertRaises(ValueError):
            c.append(ev)

    def test_append_rejects_duplicate_day_index(self):
        c = E.EvidenceChain()
        c.append(_ev(0))
        with self.assertRaises(ValueError):
            c.append(_ev(0, date="2026-12-11"))

    def test_append_rejects_out_of_order_day_index(self):
        c = E.EvidenceChain()
        c.append(_ev(0))
        c.append(_ev(1, date="2026-12-11"))
        with self.assertRaises(ValueError):
            c.append(_ev(0, date="2026-12-12"))

    def test_append_rejects_non_json_serializable(self):
        c = E.EvidenceChain()
        ev = _ev(0)
        ev["payload"]["reasons"] = [object()]
        with self.assertRaises(ValueError):
            c.append(ev)

    def test_append_rejects_malformed_event(self):
        c = E.EvidenceChain()
        with self.assertRaises(ValueError):
            c.append({"day_index": 0, "date": "2026-12-10",
                      "type": "daily_summary", "payload": {"verdict": "BAD"}})

    def test_verify_catches_payload_publishing_true(self):
        c = _chain_7()
        c.blocks[0]["payload"]["publishing_permission"] = True
        v = c.verify()
        self.assertFalse(v["valid"])
        self.assertTrue(any("publishing_permission" in p for p in v["problems"]))

    def test_verify_catches_payload_posting_with_pass(self):
        c = _chain_7()
        c.blocks[0]["payload"]["posting_attempts"] = 1
        v = c.verify()
        self.assertFalse(v["valid"])
        self.assertTrue(any("posting" in p for p in v["problems"]))

    def test_verify_catches_malformed_payload(self):
        c = _chain_7()
        c.blocks[0]["payload"] = "not a dict"
        v = c.verify()
        self.assertFalse(v["valid"])

    def test_verify_catches_non_int_payload_values(self):
        c = _chain_7()
        c.blocks[0]["payload"]["repeat"] = "5"
        v = c.verify()
        self.assertFalse(v["valid"])
        self.assertTrue(any("non-int" in p for p in v["problems"]))

    def test_evaluate_catches_non_int_payload_values(self):
        c = _chain_7()
        c.blocks[0]["payload"]["repeat"] = "5"
        items = _distinct_items()
        ok = E.evaluate_pass_fail(c, {"short": 20, "long_song": 1},
                                  0, 0, items)
        self.assertEqual(ok["verdict"], "FAIL")
        self.assertTrue(any("non-int" in p for p in ok["problems"]))

    def test_build_rejects_inconsistent_counts(self):
        with self.assertRaises(ValueError):
            _ev(0, items={"items": 3, "ready": 4})
        with self.assertRaises(ValueError):
            _ev(0, items={"items": 3, "ready": 1, "waiting": 1,
                          "blocked": 1, "failed": 1})

    def test_build_rejects_pass_with_failed_blocked(self):
        with self.assertRaises(ValueError):
            _ev(0, items={"items": 3, "ready": 2, "failed": 1})
        with self.assertRaises(ValueError):
            _ev(0, items={"items": 3, "ready": 2, "blocked": 1})

    def test_build_rejects_secret_quota_keys(self):
        for key in ("api_key", "token", "secret", "password", "API_KEY"):
            with self.assertRaises(ValueError):
                _ev(0, quota={key: 1})

    def test_build_rejects_non_str_quota_keys(self):
        with self.assertRaises(ValueError):
            _ev(0, quota={123: 1})

    def test_build_rejects_oversized_quota_key(self):
        with self.assertRaises(ValueError):
            _ev(0, quota={"x" * 101: 1})

    def test_build_redacts_secret_in_lock_warning(self):
        ev = _ev(0, lock="api_key=AA-fake-value normal")
        self.assertNotIn("AA-fake-value", ev["payload"]["lock_warning"])
        self.assertIn("[REDACTED]", ev["payload"]["lock_warning"])

    def test_build_redacts_secret_in_reasons(self):
        ev = _ev(0, reasons=["password=AA-fake-value", "normal reason"])
        self.assertNotIn("AA-fake-value", str(ev["payload"]["reasons"]))
        self.assertIn("[REDACTED]", str(ev["payload"]["reasons"]))

    def test_build_redacts_token_space_value(self):
        ev = _ev(0, lock="token AA-fake-value rest")
        self.assertNotIn("AA-fake-value", ev["payload"]["lock_warning"])
        self.assertIn("[REDACTED]", ev["payload"]["lock_warning"])

    def test_build_caps_reasons_and_length(self):
        reasons = ["x" * 500] * 50
        ev = _ev(0, reasons=reasons)
        self.assertLessEqual(len(ev["payload"]["reasons"]), 20)
        self.assertTrue(all(len(r) <= 300 for r in ev["payload"]["reasons"]))

    def test_build_rejects_inconsistent_approval_proofs(self):
        with self.assertRaises(ValueError):
            _ev(0, proofs={"ready": 3, "checked": 4, "missing": 0})
        with self.assertRaises(ValueError):
            _ev(0, proofs={"ready": 3, "checked": 1, "missing": 1})

    def test_build_rejects_non_dict_items_quota(self):
        with self.assertRaises(ValueError):
            _ev(0, items="not dict")
        with self.assertRaises(ValueError):
            _ev(0, quota="not dict")

    def test_build_rejects_huge_counts(self):
        with self.assertRaises(ValueError):
            _ev(0, items={"items": 10_000_001, "ready": 10_000_001})
        with self.assertRaises(ValueError):
            _ev(0, quota={"groq": 10_000_001})

    def test_simulate_quota_caps_slots(self):
        q = E.simulate_quota("script", {"groq": True}, 100_000)
        self.assertEqual(q["blocked"], 0)
        self.assertEqual(q["ready"], 0)
        self.assertEqual(q["waiting"], 0)

    def test_classify_retry_clamps_huge(self):
        r = E.classify_retry(429, {"retry-after": "999999999999"})
        self.assertEqual(r["retry_after"], 3600)
        r2 = E.classify_retry(429, {"retry-after": "30"})
        self.assertEqual(r2["retry_after"], 30)

    def test_check_approval_proof_rejects_bool_fingerprint(self):
        ok, msg = E.check_approval_proof(
            {"player_checked": True, "fingerprint": True})
        self.assertFalse(ok)
        self.assertIn("fingerprint", msg)

    def test_evaluate_empty_approval_fails(self):
        c = _chain_7()
        ok = E.evaluate_pass_fail(c, {"short": 20, "long_song": 1},
                                  0, 0, [])
        self.assertEqual(ok["verdict"], "FAIL")
        self.assertTrue(any("khali" in p for p in ok["problems"]))

    def test_evaluate_case_insensitive_status(self):
        c = _chain_7()
        items = [{"status": "READY", "player_checked": True,
                  "fingerprint": format(i, "064x")} for i in range(21)]
        ok = E.evaluate_pass_fail(c, {"short": 20, "long_song": 1},
                                  0, 0, items)
        self.assertEqual(ok["verdict"], "PASS")

    def test_evaluate_duplicate_fingerprints_fail(self):
        c = _chain_7()
        items = [{"status": "ready", "player_checked": True,
                  "fingerprint": _sha()} for _ in range(21)]
        ok = E.evaluate_pass_fail(c, {"short": 20, "long_song": 1},
                                  0, 0, items)
        self.assertEqual(ok["verdict"], "FAIL")
        self.assertTrue(any("duplicate" in p for p in ok["problems"]))

    def test_evaluate_totals_contradict_payloads(self):
        # Payloads DO carry short/long_song keys, so the cross-check runs.
        c = E.EvidenceChain()
        for i in range(7):
            c.append(_ev(i, items={"items": 3, "ready": 3,
                                   "short": 2, "long_song": 0}))
        items = _distinct_items()
        ok = E.evaluate_pass_fail(c, {"short": 21, "long_song": 1},
                                  0, 0, items)
        self.assertEqual(ok["verdict"], "FAIL")
        self.assertTrue(any("totals" in p for p in ok["problems"]))

    def test_evaluate_approval_proofs_in_payload_fail(self):
        c = E.EvidenceChain()
        for i in range(7):
            c.append(_ev(i, verdict="PARTIAL",
                         proofs={"ready": 3, "checked": 2, "missing": 1}))
        items = _distinct_items()
        ok = E.evaluate_pass_fail(c, {"short": 20, "long_song": 1},
                                  0, 0, items)
        self.assertEqual(ok["verdict"], "FAIL")
        self.assertTrue(any("checked" in p for p in ok["problems"]))
        self.assertTrue(any("missing" in p for p in ok["problems"]))

    def test_daily_report_malformed_counts_not_verified(self):
        block = {"day_index": 0, "date": "2026-12-10",
                 "payload": {"verdict": "PASS", "items": "bad",
                             "quota": {}, "repeat": 0,
                             "posting_attempts": 0,
                             "lock_warning": "", "reasons": []}}
        report = E.daily_report(block)
        self.assertIn("NOT VERIFIED", report)

    def test_final_report_malformed_evaluation(self):
        c = _chain_7()
        report = E.final_report(c, None)
        self.assertIn("NOT VERIFIED", report)

    def test_existing_probe_still_passes(self):
        # Mirrors the original probe test (with distinct fingerprints)
        sha = _sha()
        def ev(i, verdict="PASS", date=None):
            return E.build_daily_evidence(
                i, date or f"2026-12-{10+i:02d}", verdict,
                {"items": 3, "ready": 3, "script": "SECRET RAW"},
                {"groq": 2}, 0, 0, "",
                {"ready": 3, "checked": 3, "missing": 0}, [])
        c = E.EvidenceChain()
        for i in range(7):
            c.append(ev(i))
        self.assertTrue(c.verify()["valid"])
        self.assertNotIn("SECRET", str(c.blocks))
        c2 = E.EvidenceChain()
        for i in range(7):
            c2.append(ev(i))
        c2.blocks[3]["payload"]["repeat"] = 9
        self.assertFalse(c2.verify()["valid"])
        c3 = E.EvidenceChain()
        for i in range(7):
            c3.append(ev(i))
        c3.blocks[2], c3.blocks[3] = c3.blocks[3], c3.blocks[2]
        self.assertFalse(c3.verify()["valid"])
        c4 = E.EvidenceChain()
        for i in range(7):
            c4.append(ev(i))
        del c4.blocks[4]
        self.assertFalse(c4.verify()["valid"])
        c5 = E.EvidenceChain()
        c5.append(ev(0))
        with self.assertRaises(ValueError):
            c5.append(ev(0, date="2026-12-11"))
        with self.assertRaises(ValueError):
            E.build_daily_evidence(True, "2026-12-10", "PASS", {}, {},
                                   0, 0, "", {}, [])
        with self.assertRaises(ValueError):
            E.build_daily_evidence(0, "2026-02-31", "PASS", {}, {},
                                   0, 0, "", {}, [])
        led = {}
        q = E.simulate_quota("script", {"groq": True}, 5, led)
        self.assertEqual(q["ready"], 5)
        self.assertEqual(led.get("groq"), 5)
        q2 = E.simulate_quota("script", {"groq": 1}, 3)
        self.assertEqual(q2["waiting"], 3)
        self.assertEqual(q2["ready"], 0)
        q3 = E.simulate_quota("short", {"groq": True}, 2)
        self.assertEqual(q3["blocked"], 2)
        r = E.classify_retry(429, {"retry-after": "30"})
        self.assertTrue(r["is_quota_exhausted"])
        self.assertEqual(r["retry_after"], 30)
        self.assertEqual(E.classify_retry("x")["reason"], "malformed")
        self.assertTrue(E.check_approval_proof(
            {"player_checked": True, "fingerprint": sha})[0])
        self.assertFalse(E.check_approval_proof(
            {"player_checked": 1, "fingerprint": sha})[0])
        self.assertFalse(E.check_approval_proof(
            {"player_checked": True, "fingerprint": "xyz"})[0])
        items = _distinct_items()
        ok = E.evaluate_pass_fail(c, {"short": 20, "long_song": 1},
                                  0, 0, items)
        self.assertEqual(ok["verdict"], "PASS")
        self.assertTrue(ok["ready_for_owner_final_ok"])
        self.assertFalse(ok["publishing_permission"])
        bad = E.evaluate_pass_fail(c, {"short": 140, "long_song": 7},
                                   0, 0, items)
        self.assertEqual(bad["verdict"], "FAIL")
        bad2 = E.evaluate_pass_fail(c, {"short": 20, "long_song": 1},
                                    1, 0, items)
        self.assertEqual(bad2["verdict"], "FAIL")
        bad3 = E.evaluate_pass_fail(c, {"short": 20, "long_song": 1},
                                    0, 1, items)
        self.assertEqual(bad3["verdict"], "FAIL")
        bad4 = E.evaluate_pass_fail(c, {"short": 20, "long_song": 1},
                                    0, 0, [{"status": "ready"}])
        self.assertEqual(bad4["verdict"], "FAIL")
        self.assertIn("Posting attempts: 0", E.daily_report(c.blocks[0]))
        self.assertIn("Publishing permission: False", E.final_report(c, ok))
        self.assertIn("NOT VERIFIED", E.daily_report(None))
        self.assertEqual(E.evaluate_pass_fail(None, None, None, None, None)["verdict"], "FAIL")


if __name__ == "__main__":
    unittest.main()
