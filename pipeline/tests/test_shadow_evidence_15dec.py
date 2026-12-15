"""Shadow evidence tests (15 Dec 2026, lane D)."""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import unittest
import shadow_evidence as E


class ShadowEvidenceProbe(unittest.TestCase):
    def test_probe(self):
        import shadow_evidence as E
        def check(name, cond, extra=''):
            assert cond, (name, extra)
        sha = "a" * 64
        def ev(i, verdict="PASS", date=None):
            return E.build_daily_evidence(i, date or f"2026-12-{10+i:02d}", verdict,
                {"items":3,"ready":3,"script":"SECRET RAW"}, {"groq":2}, 0, 0, "",
                {"ready":3,"checked":3,"missing":0}, [])
        c = E.EvidenceChain()
        for i in range(7): c.append(ev(i))
        check("chain valid 7", c.verify()["valid"])
        check("raw script event mein nahi", "SECRET" not in str(c.blocks))
        c2 = E.EvidenceChain()
        for i in range(7): c2.append(ev(i))
        c2.blocks[3]["payload"]["repeat"] = 9
        check("tamper pakda", not c2.verify()["valid"])
        c3 = E.EvidenceChain()
        for i in range(7): c3.append(ev(i))
        c3.blocks[2], c3.blocks[3] = c3.blocks[3], c3.blocks[2]
        check("reorder pakda", not c3.verify()["valid"])
        c4 = E.EvidenceChain()
        for i in range(7): c4.append(ev(i))
        del c4.blocks[4]
        check("delete pakda", not c4.verify()["valid"])
        c5 = E.EvidenceChain(); c5.append(ev(0))
        try:
            c5.append(ev(0, date="2026-12-11"))
            check("duplicate day append par ValueError", False)
        except ValueError:
            check("duplicate day append par ValueError", True)
        try:
            E.build_daily_evidence(True, "2026-12-10", "PASS", {}, {}, 0, 0, "", {}, [])
            check("bool day reject", False)
        except ValueError:
            check("bool day reject", True)
        try:
            E.build_daily_evidence(0, "2026-02-31", "PASS", {}, {}, 0, 0, "", {}, [])
            check("galat date reject", False)
        except ValueError:
            check("galat date reject", True)
        led = {}
        q = E.simulate_quota("script", {"groq": True}, 5, led)
        check("quota ready 5 asal pick_route", q["ready"] == 5 and led.get("groq") == 5)
        q2 = E.simulate_quota("script", {"groq": 1}, 3)
        check("quota strict True bina WAIT", q2["waiting"] == 3 and q2["ready"] == 0)
        q3 = E.simulate_quota("short", {"groq": True}, 2)
        check("quota galat kind blocked", q3["blocked"] == 2)
        r = E.classify_retry(429, {"retry-after": "30"})
        check("classify 429 dict", r["is_quota_exhausted"] and r["retry_after"] == 30)
        check("classify malformed", E.classify_retry("x")["reason"] == "malformed")
        check("approval ok", E.check_approval_proof({"player_checked": True, "fingerprint": sha})[0])
        check("approval truthy reject", not E.check_approval_proof({"player_checked": 1, "fingerprint": sha})[0])
        check("approval fp reject", not E.check_approval_proof({"player_checked": True, "fingerprint": "xyz"})[0])
        items = [{"status":"ready","player_checked":True,
                  "fingerprint":format(i, "064x")} for i in range(21)]
        ok = E.evaluate_pass_fail(c, {"short":20,"long_song":1}, 0, 0, items)
        check("pass weekly 20+1", ok["verdict"] == "PASS" and ok["ready_for_owner_final_ok"])
        check("permission hamesha False", ok["publishing_permission"] is False)
        bad = E.evaluate_pass_fail(c, {"short":140,"long_song":7}, 0, 0, items)
        check("daily cadence galat FAIL", bad["verdict"] == "FAIL")
        bad2 = E.evaluate_pass_fail(c, {"short":20,"long_song":1}, 1, 0, items)
        check("repeat FAIL", bad2["verdict"] == "FAIL")
        bad3 = E.evaluate_pass_fail(c, {"short":20,"long_song":1}, 0, 1, items)
        check("posting attempt FAIL", bad3["verdict"] == "FAIL")
        bad4 = E.evaluate_pass_fail(c, {"short":20,"long_song":1}, 0, 0, [{"status":"ready"}])
        check("approval missing FAIL", bad4["verdict"] == "FAIL")
        check("daily report", "Posting attempts: 0" in E.daily_report(c.blocks[0]))
        check("final report", "Publishing permission: False" in E.final_report(c, ok))
        check("malformed report", "NOT VERIFIED" in E.daily_report(None))
        check("malformed chain", E.evaluate_pass_fail(None, None, None, None, None)["verdict"] == "FAIL")


if __name__ == "__main__":
    unittest.main()
