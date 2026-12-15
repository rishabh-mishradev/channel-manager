"""Batch16 wiring: approval ambiguous guard, novelty canon/shingle,
reserve TTL, nightly shadow/report, worker-lease fencing,
song linkage bina-visual blocked. Network/post/deploy zero."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import approval_core as ac
import channel_manifest as cm
import generation_jobs as gj
import nightly_report
import novelty_integration as ni
import novelty_registry as nr
import shadow_day_runner as sdr
from song_asset_linkage import register_song_package

SHA = "a" * 64
SCRIPT = ("dil ka dard shabdon mein bayaan karna mushkil hai har raat "
          "neend nahi aati yaadon mein kho jata hoon main")


def _post(**kw):
    p = {"title": "Reel", "script": "s", "channel": "snap",
         "destinations": ["youtube"], "asset_sha256": SHA}
    p.update(kw)
    return p


class ApprovalAmbiguousTests(unittest.TestCase):
    def test_normal_twin_barkarar(self):
        p = _post()
        self.assertTrue(cm.approval_sha(p))
        self.assertEqual(cm.approval_sha(p), ac.approval_fingerprint(p))

    def test_ambiguous_field_blocked(self):
        for bad in ("null", "123", '["a"]', "true", "a\x00b"):
            self.assertEqual(cm.approval_sha(_post(title=bad)), "", bad)
        self.assertEqual(cm.approval_sha(_post(destinations=[123])), "")


class NoveltyCanonTests(unittest.TestCase):
    def test_near_duplicate_real_gate_path(self):
        # Real path: asal job state mein hai, gate history canon
        # wahi se banata hai; ledger mein raw script store nahi.
        state = {"noveltyLedger": [], "noveltyEvents": [],
                 "generation_jobs": [{"id": "j1", "script": SCRIPT,
                                      "hook_line": "dil ka dard",
                                      "topic": "intezaar"}],
                 "posts": []}
        r = nr.record(state, "snap", job_id="j1", script=SCRIPT,
                      hook="dil ka dard", topic="intezaar")
        self.assertTrue(r["ok"], r)
        entry = state["noveltyLedger"][0]
        self.assertNotIn("script_canon", entry["_fp"])
        self.assertNotIn("mushkil", str(state["noveltyLedger"]))
        self.assertNotIn("mushkil", str(state["noveltyEvents"]))
        self.assertTrue(entry["_fp"]["script_fingerprint"]
                        ["shingle_hashes"])
        near = SCRIPT.replace("mushkil", "aasan")
        g = nr.gate(state, "snap", script=near, hook="alag hook",
                    topic="dusra")
        self.assertFalse(g["ok"], g)
        self.assertEqual(g["verdict"], "NEAR_DUPLICATE")

    def test_shingle_only_history_fallback(self):
        # Purani entry: canon nahi, sirf shingle_hashes.
        state = {"noveltyLedger": [], "noveltyEvents": []}
        nr.record(state, "snap", job_id="j1", script=SCRIPT,
                  hook="dil ka dard", topic="intezaar")
        assert "script_canon" not in state["noveltyLedger"][0]["_fp"]
        # Shingle-only history par score banta hai (NO_TEXT nahi);
        # 1 shabd badlav par shingle Jaccard token se kam hota hai,
        # isiliye gate block ka daava yahan nahi — canon wali nayi
        # entry hi asal near-duplicate pakadti hai (upar wala test).
        from novelty_similarity import dimension_similarity
        cand = nr.candidate(script=SCRIPT.replace("mushkil", "aasan"),
                            hook="alag hook", topic="dusra")
        score, how, _ = dimension_similarity(
            cand["_fp"], state["noveltyLedger"][0]["_fp"], "script")
        self.assertEqual(how, "SHINGLE_JACCARD")
        self.assertGreater(score, 0.6)

    def test_reserve_ttl_bada_pass_hota_hai(self):
        seen = {}
        orig = ni.reserve_before_generation

        def fake(state, item, channel, job_id, now_iso, ttl_seconds=3600):
            seen["ttl"] = ttl_seconds
            return {"ok": False, "message": "test rok"}

        ni.reserve_before_generation = fake
        try:
            state = {"posts": [], "noveltyLedger": [],
                     "generation_jobs": [{
                         "id": "j1", "channel": "snap",
                         "generation_kind": "thumbnail",
                         "generation_status": "queued",
                         "title": "Thumb", "script": SCRIPT,
                         "hook_line": "dil", "topic": "intezaar"}]}
            with tempfile.TemporaryDirectory() as td:
                out = gj.run_queued_jobs(state, td, env={})
            self.assertEqual(seen.get("ttl"), 21600)
            self.assertEqual(out[0]["generation_status"], "blocked")
        finally:
            ni.reserve_before_generation = orig


class NightlyWiringTests(unittest.TestCase):
    def test_shadow_plan_flag_exact_1(self):
        state = {"generation_jobs": [], "posts": [],
                 "noveltyLedger": []}
        off = sdr.run_shadow_plan(state, env={"SHADOW_RUN_ENABLED": "true"})
        self.assertEqual(off["verdict"], "NOT_EXECUTED")
        on = sdr.run_shadow_plan(state, env={"SHADOW_RUN_ENABLED": "1"})
        self.assertNotEqual(on["verdict"], "NOT_EXECUTED")
        self.assertEqual(on["posting_attempts"], 0)
        self.assertIs(on["publishing_permission"], False)

    def test_nightly_report_router_quotas_conflicts(self):
        summary = nightly_report.build_summary(
            {"generation_jobs": []},
            selections={"quotas": {"total": 7},
                        "conflicts": [{"job_id": "j1",
                                       "reason": "lease_failed"}]},
            env={})
        self.assertEqual(summary["quota_status"], {"total": 7})
        self.assertEqual(summary["lease_conflicts"][0]["job_id"], "j1")
        text = nightly_report.build_text_report(summary)
        self.assertIn("lease_failed", text)


class NightlyRunIntegrationTests(unittest.TestCase):
    def test_shadow_plan_and_report_wiring(self):
        import nightly_run as nr

        class Client:
            ready = True
            state_id = "x"
            row_source = "test"
            url = "https://x.test"
            _key = "k"

            def __init__(self, state):
                self.state = state

            def fetch(self):
                return self.state

            def upsert(self, state):
                self.state = state
                return {}

            def upload_media(self, *a, **k):
                raise AssertionError("upload nahi hona chahiye")

            def upsert_generation_job(self, j):
                return {"ok": True}

            def missing(self):
                return []

        state = {"posts": [], "generation_jobs": [],
                 "noveltyLedger": [],
                 "nightlyRouterSelections": {
                     "quotas": {"total": 7},
                     "conflicts": [{"job_id": "j1",
                                    "reason": "lease_failed"}]}}
        pack = {"built": True, "prompts": [], "replyDrafts": [],
                "promptHistory": [], "hookHistory": {}}
        client = Client(state)
        with tempfile.TemporaryDirectory() as td:
            summary = nr.run(
                env={"SHADOW_RUN_ENABLED": "1",
                     "NIGHTLY_REPORT_ENABLED": "true"},
                pack=pack, client=client, out_dir=td,
                pack_path=os.path.join(td, "p.json"),
                summary_path=os.path.join(td, "s.json"))
        self.assertIn("shadow_plan", summary)
        self.assertEqual(summary["shadow_plan"]["posting_attempts"], 0)
        self.assertIs(summary["shadow_plan"]
                      ["publishing_permission"], False)
        self.assertTrue(client.state.get("nightlyShadowPlan"))
        self.assertIn("lease_failed", summary["phase6_report"])
        self.assertIn("total", summary["phase6_report"])


class LeaseFencingTests(unittest.TestCase):
    def _state(self):
        return {"posts": [], "noveltyLedger": [],
                "generation_jobs": [{
                    "id": "j1", "channel": "snap",
                    "generation_kind": "thumbnail",
                    "generation_status": "queued", "version": 1,
                    "title": "Thumb", "script": SCRIPT,
                    "hook_line": "dil ka dard", "topic": "intezaar"}]}

    def test_lease_chori_par_result_commit_band(self):
        state = self._state()

        def steal(item, out_dir, env):
            job = state["generation_jobs"][0]
            job["lease_owner"] = "dusra"
            job["version"] = (job.get("version") or 0) + 1
            return {"generation_status": "blocked",
                    "generation_error": "runner blocked"}

        with tempfile.TemporaryDirectory() as td:
            out = gj.run_queued_jobs(
                state, td, env={"WORKER_ROUTER_ENABLED": "true"},
                runners={"thumbnail": steal})
        self.assertEqual(out[0]["generation_status"], "blocked")
        self.assertIn("fencing", out[0].get("error") or
                      out[0].get("note") or "")
        # Purana result state par nahi chadha: job running hi raha,
        # runner wala blocked apply nahi hua.
        self.assertEqual(state["generation_jobs"][0]
                         ["generation_status"], "running")
        sel = state.get("nightlyRouterSelections") or {}
        self.assertIn("quotas", sel)
        self.assertIn("conflicts", sel)

    def test_lease_sahi_par_result_commit(self):
        state = self._state()

        def ok_runner(item, out_dir, env):
            return {"generation_status": "blocked",
                    "generation_error": "runner blocked"}

        with tempfile.TemporaryDirectory() as td:
            out = gj.run_queued_jobs(
                state, td, env={"WORKER_ROUTER_ENABLED": "true"},
                runners={"thumbnail": ok_runner})
        self.assertEqual(out[0]["generation_status"], "blocked")
        self.assertEqual(state["generation_jobs"][0]
                         ["generation_status"], "blocked")


class SongLinkageVisualTests(unittest.TestCase):
    def test_bina_visual_blocked_barkarar(self):
        asset = {"path": "/nope.mp3", "sha256": "sha256-" + SHA,
                 "source": "x", "rights": "own"}
        r = register_song_package(
            {"assetRegistry": []}, song_master_id="s1", job_id="j1",
            channel="snap", master_audio=asset, long_video=asset,
            teaser_video=asset, visual_assets=[])
        self.assertFalse(r["ok"])
        self.assertTrue(any("visual" in p for p in r["problems"]))


if __name__ == "__main__":
    unittest.main()
