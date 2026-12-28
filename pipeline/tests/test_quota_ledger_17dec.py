"""17 Dec 2026 lane A: usage ledger asal — record caller har kind,
90% warning, 100% route switch/stop wajah, posting taale band.
Run: python -m pytest pipeline/tests/test_quota_ledger_17dec.py -q
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                ".."))

import nightly_run as nr
import provider_quota as pq

CF = {"CLOUDFLARE_ACCOUNT_ID": "a", "CLOUDFLARE_API_TOKEN": "t",
      "ZHIPU_API_KEY": "k"}
KAGGLE = {"KAGGLE_USERNAME": "u", "KAGGLE_KEY": "k"}


class TestGateWithLedger(unittest.TestCase):
    def test_100_switches_route_with_wajah(self):
        # 17 Dec: image ka ek hi route Cloudflare — 100% par
        # switch nahi, WAITING wajah ke saath (paid band).
        d = pq.gate_with_ledger("image", CF, {"cloudflare_flux": 25})
        self.assertEqual(d["status"], "WAITING_FOR_FREE_QUOTA")
        self.assertIsNone(d["route"])
        self.assertIn("quota_100", d["wajah"])
        # Switch mechanism script kind par barkarar hai.
        d = pq.gate_with_ledger(
            "script", {"GROQ_API_KEY": "g", "GEMINI_API_KEY": "m"},
            {"gemini": 100})
        self.assertEqual(d["status"], "ready")
        self.assertEqual(d["route"], "groq")
        self.assertEqual(d["switched_from"], "gemini")
        self.assertIn("100%", d["wajah"])

    def test_all_100_stops_quota100(self):
        d = pq.gate_with_ledger(
            "image", CF, {"cloudflare_flux": 25})
        self.assertEqual(d["status"], "WAITING_FOR_FREE_QUOTA")
        self.assertIn("quota_100", d["wajah"])

    def test_song_100_waits_for_gpu(self):
        d = pq.gate_with_ledger("song", KAGGLE,
                                {"kaggle": 4, "hf_zerogpu": 4})
        self.assertEqual(d["status"], "WAITING_FOR_FREE_GPU")
        self.assertIn("quota_100", d["wajah"])

    def test_reel_local_cap_stop_and_script_switch(self):
        d = pq.gate_with_ledger("reel", {}, {"local": 40})
        self.assertEqual(d["status"], "WAITING_FOR_FREE_QUOTA")
        env = {"GROQ_API_KEY": "g", "GEMINI_API_KEY": "g"}
        d = pq.gate_with_ledger("script", env, {"gemini": 100})
        self.assertEqual((d["route"], d["switched_from"]),
                         ("groq", "gemini"))

    def test_90_warning_in_gate_and_summary_list(self):
        d = pq.gate_with_ledger(
            "script", {"GROQ_API_KEY": "g", "GEMINI_API_KEY": "m"},
            {"gemini": 92})
        self.assertEqual(d["status"], "ready")
        self.assertIn("90%", d["warning"])
        w = pq.quota_warnings({"groq": 92, "gemini": 100})
        self.assertEqual({x["route"]: x["level"] for x in w},
                         {"groq": "warning", "gemini": "exhausted"})

    def test_corrupt_ledger_fail_closed(self):
        for bad in ("x", {"groq": "x"}, {"GROQ": 1}):
            d = pq.gate_with_ledger("script", {"GROQ_API_KEY": "g"}, bad)
            self.assertNotEqual(d["status"], "ready")
        led = {"GROQ": 1}
        r = pq.record_kind_usage(led, "script", {"GROQ_API_KEY": "g"})
        self.assertFalse(r["recorded"])
        self.assertEqual(led, {"GROQ": 1})  # mutation nahi

    def test_cap_override_zero_exhausted_garbage_default(self):
        self.assertEqual(pq.route_cap("groq", {"QUOTA_CAP_GROQ": "0"}), 0)
        self.assertEqual(
            pq.route_cap("groq", {"QUOTA_CAP_GROQ": "junk"}), 100)
        self.assertEqual(pq.route_cap("groq", {"QUOTA_CAP_GROQ": "7"}), 7)
        self.assertEqual(pq.route_cap("paid_route", {}), 0)


class TestRecordKindUsage(unittest.TestCase):
    def test_every_kind_records(self):
        led = {}
        env = dict(CF, **KAGGLE, GROQ_API_KEY="g")
        for kind in ("image", "song", "reel", "script", "thumbnail",
                     "photo_post", "template", "voice"):
            r = pq.record_kind_usage(led, kind, env)
            self.assertTrue(r["recorded"], (kind, r))
        self.assertEqual(led["cloudflare_flux"], 3)  # image+thumb+post
        self.assertEqual(led["kaggle"], 1)
        self.assertEqual(led["local"], 2)  # reel+template
        self.assertEqual(led["groq"], 1)
        self.assertEqual(led["edge_tts"], 1)

    def test_record_at_90_warns(self):
        led = {"groq": 89}
        r = pq.record_kind_usage(led, "script", {"GROQ_API_KEY": "g"})
        self.assertEqual((r["used"], r["level"]), (90, "warning"))
        self.assertIn("warning", r)

    def test_daily_ledger_reset(self):
        raw = {"date": "2026-12-16", "usage": {"groq": 99},
               "recorded_ids": ["x:script"]}
        fresh = pq.daily_ledger(raw, "2026-12-17")
        self.assertEqual(fresh, {"date": "2026-12-17", "usage": {},
                                 "recorded_ids": []})
        same = pq.daily_ledger(raw, "2026-12-16")
        self.assertEqual(same["usage"], {"groq": 99})


class TestNightlyWiring(unittest.TestCase):
    def _state(self, usage):
        return {"provider_usage_ledger": {
                    "date": nr._ist_today(), "usage": usage,
                    "recorded_ids": []},
                "generation_jobs": [
                    {"id": "s1", "generation_kind": "song",
                     "generation_status": "queued"},
                    {"id": "r1", "generation_kind": "reel",
                     "generation_status": "queued"},
                    {"id": "i1", "generation_kind": "image",
                     "generation_status": "queued"}]}

    def test_cap_stop_all_kinds_wajah(self):
        state = self._state({"kaggle": 4, "hf_zerogpu": 4,
                             "local": 40, "cloudflare_flux": 25})
        decisions = nr._provider_quota_gate(state, dict(CF, **KAGGLE))
        by_id = {j["id"]: j for j in state["generation_jobs"]}
        self.assertEqual(by_id["s1"]["generation_status"],
                         "WAITING_FOR_FREE_GPU")
        self.assertEqual(by_id["r1"]["generation_status"],
                         "WAITING_FOR_FREE_QUOTA")
        self.assertEqual(by_id["i1"]["generation_status"],
                         "WAITING_FOR_FREE_QUOTA")
        for j in by_id.values():
            self.assertIn("quota_100", j["generation_error"])
            self.assertIn("paid route band", j["generation_error"])
        self.assertEqual({d["id"] for d in decisions},
                         {"s1", "r1", "i1"})

    def test_switch_keeps_queued(self):
        # 17 Dec: image ek hi route — cap khatm toh image WAITING,
        # baaki job queued barkarar (run rukta nahi).
        state = self._state({"cloudflare_flux": 25})
        # Guarantee2-C: song key (Kaggle) bina gaana WAITING hoga,
        # isliye switch parkhne ke liye Kaggle key saath hai.
        decisions = nr._provider_quota_gate(
            state, dict(CF, **KAGGLE))
        img = [d for d in decisions if d["id"] == "i1"][0]
        self.assertEqual(img["status"], "WAITING_FOR_FREE_QUOTA")
        by_id = {j["id"]: j for j in state["generation_jobs"]}
        self.assertEqual(by_id["i1"]["generation_status"],
                         "WAITING_FOR_FREE_QUOTA")
        self.assertEqual(by_id["s1"]["generation_status"], "queued")
        self.assertEqual(by_id["r1"]["generation_status"], "queued")

    def test_record_usage_dedupe_and_warnings(self):
        state = self._state({"groq": 95})
        jobs = [{"id": "r1", "generation_kind": "reel",
                 "generation_status": "done", "script": "line"},
                {"id": "i1", "generation_kind": "image",
                 "generation_status": "done"},
                {"id": "s1", "generation_kind": "song",
                 "generation_status": "waiting"}]
        out = nr._record_provider_usage(state, jobs, dict(CF, **KAGGLE))
        kinds = {r["kind"] for r in out["recorded"]}
        self.assertEqual(kinds, {"reel", "script", "image"})
        self.assertTrue(any(w["route"] == "groq"
                            for w in out["warnings"]))
        again = nr._record_provider_usage(state, jobs, dict(CF, **KAGGLE))
        self.assertEqual(again["recorded"], [])  # double ginati nahi
        usage = state["provider_usage_ledger"]["usage"]
        self.assertEqual(usage["local"], 1)
        self.assertEqual(usage["cloudflare_flux"], 1)

    def test_posting_locks_still_false(self):
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "..", "..")
        for wf in ("nightly.yml", "checklist-ops.yml"):
            with open(os.path.join(root, ".github", "workflows", wf),
                      encoding="utf-8") as fh:
                text = fh.read()
            self.assertIn('POSTING_ENABLED: "false"', text, wf)
            self.assertNotIn('POSTING_ENABLED: "true"', text, wf)


if __name__ == "__main__":
    unittest.main()
