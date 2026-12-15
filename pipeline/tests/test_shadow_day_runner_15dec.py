"""Shadow day runner tests (15 Dec 2026, lane D)."""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import unittest
from shadow_day_runner import build_day_runner, run_shadow_plan, owner_report_text


class ShadowDayRunnerProbe(unittest.TestCase):
    def test_probe(self):
        from shadow_day_runner import build_day_runner, run_shadow_plan, owner_report_text
        ON = {"SHADOW_RUN_ENABLED": "1"}
        # flag off
        r = run_shadow_plan({}, env={}); assert r["verdict"] == "NOT_EXECUTED" and not r["publishing_permission"]
        # khaali state PASS nahi
        r = run_shadow_plan({}, env=ON, start_date="2026-12-15"); assert r["verdict"] != "PASS", r
        # malformed
        r = run_shadow_plan("x", env=ON); assert r["verdict"] == "FAIL"
        r = run_shadow_plan({"generation_jobs": [1, None], "posts": "x"}, env=ON, start_date="2026-12-15")
        assert r["verdict"] != "PASS" and any("malformed" in w for w in r["warnings"]), r
        # deterministic + date baant + window bahar
        jobs = [{"id": str(i), "channel": "snap", "kind": "short", "generation_status": "queued",
                 "scheduleDate": "2026-12-16", "script": f"s{i}", "visual": f"v{i}", "audio": f"a{i}"} for i in range(3)]
        jobs.append({"id": "out", "channel": "snap", "kind": "short", "generation_status": "queued",
                     "scheduleDate": "2027-01-01", "script": "x", "visual": "y", "audio": "z"})
        dr = build_day_runner({"generation_jobs": jobs}, "2026-12-15")
        assert len(dr(1, "2026-12-16")) == 3 and dr(1, "2026-12-16") == dr(1, "2026-12-16")
        assert sum(len(dr(i, "")) for i in range(7)) == 3
        # bina-date slot deterministic
        dr2 = build_day_runner({"generation_jobs": [{"id": str(i), "channel": "snap", "kind": "short",
            "generation_status": "queued", "script": str(i)} for i in range(14)]}, "2026-12-15")
        assert [len(dr2(i, "")) for i in range(7)] == [2]*7
        assert dr2(0, "") == dr2(0, "")
        # purana published post ginati mein nahi, scheduled bina-job waiting, job wala post dedupe
        st = {"generation_jobs": [{"id": "j1", "post_id": "p1", "channel": "snap", "kind": "short",
                "generation_status": "done", "script": "s", "visual": "v", "audio": "a"}],
              "posts": [{"id": "p1", "channel": "snap", "status": "scheduled"},
                        {"id": "p2", "channel": "snap", "status": "posted"},
                        {"id": "p3", "channel": "ramtech", "status": "approved", "script": "t"}]}
        dr3 = build_day_runner(st, "2026-12-15")
        items = [x for i in range(7) for x in dr3(i, "")]
        assert len(items) == 2, items
        assert sorted(x["status"] for x in items) == ["ready", "waiting"]
        # posted job FAIL (nakli chhupana nahi)
        r = run_shadow_plan({"generation_jobs": [{"id": "j", "channel": "snap", "kind": "short",
            "generation_status": "posted", "script": "s", "visual": "v", "audio": "a"}]},
            env=ON, start_date="2026-12-15")
        assert r["verdict"] == "FAIL" and r["posting_attempts"] == 0, r
        # owner text
        assert "kuch post nahi" in owner_report_text(r).lower()
        assert "NOT VERIFIED" in owner_report_text(None)


if __name__ == "__main__":
    unittest.main()
