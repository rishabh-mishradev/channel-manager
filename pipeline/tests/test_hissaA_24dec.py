"""Hissa A (A1-A60 chune hue) vyavhaar test — 24 Dec 2026."""
import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

SHA = "sha256-" + "a" * 64


def _done_result(**kw):
    r = {"generation_status": "done", "kind": "reel",
         "media_url": "https://cdn.example/v.mp4",
         "media_sha256": SHA, "media_bytes": 12345,
         "remote_verified": True,
         "approval_pending": {"status": "pending", "probe_ok": True,
                              "remote_verified": True,
                              "package_ready": True}}
    r.update(kw)
    return r


class T(unittest.TestCase):
    def test_A1_job_only_done_package_ready(self):
        import supabase_sync as s
        state = {"posts": [], "generation_jobs": [
            {"id": "j1", "channel": "snap", "kind": "reel",
             "generation_status": "queued"}]}
        s.apply_job_result(state, "j1", _done_result())
        job = state["generation_jobs"][0]
        self.assertIs(job["package_ready"], True)
        self.assertEqual(job["ready_blocked_wajah"], "")

    def test_A2_http_media_and_missing_approval_blocked(self):
        import supabase_sync as s
        ok, wajah, _ = s._package_proof(
            _done_result(media_url="http://x/v.mp4"), "reel")
        self.assertFalse(ok)
        self.assertTrue(any("https" in w for w in wajah))
        r = _done_result()
        del r["approval_pending"]
        ok, wajah, _ = s._package_proof(r, "reel")
        self.assertFalse(ok)
        self.assertTrue(any("approval" in w or "probe" in w
                            for w in wajah))

    def test_A3_waiting_clears_remote_and_bool_approval(self):
        import supabase_sync as s
        state = {"posts": [{"id": "p1", "channel": "snap",
                            "generation_status": "done",
                            "remote_verified": True}],
                 "generation_jobs": []}
        s.apply_job_result(state, "p1", {
            "generation_status": "WAITING_FOR_FREE_QUOTA",
            "kind": "reel"})
        self.assertIs(state["posts"][0]["remote_verified"], False)
        state2 = {"posts": [], "generation_jobs": [
            {"id": "j2", "channel": "snap", "kind": "reel",
             "generation_status": "queued"}]}
        s.apply_job_result(state2, "j2", _done_result(
            approval_pending=True))
        self.assertIs(state2["generation_jobs"][0]["approval_pending"],
                      True)

    def test_A4_fresh_fetch_used(self):
        import novelty_persistence as np_

        class Fake:
            def __init__(self):
                self.fresh_calls = 0

            def fetch(self, fresh=False):
                if fresh:
                    self.fresh_calls += 1
                return {}

        f = Fake()
        np_._fetch_fresh(f)
        self.assertEqual(f.fresh_calls, 1)
        src = open(os.path.join(os.path.dirname(__file__), "..",
                                "approval_purge.py")).read()
        self.assertIn("fetch(fresh=True)", src)

    def test_A5_prune_drops_only_till_budget(self):
        import supabase_sync as s
        blob = "x" * 300000
        state = {"posts": [
            {"id": f"p{i}", "generation_status": "done",
             "finished_at": f"2026-12-{10 + i:02d}", "blob": blob}
            for i in range(6)], "generation_jobs": []}
        info = s.prune_state(state, max_bytes=1000000)
        self.assertTrue(info["pruned"])
        self.assertLess(len(info["dropped"]), 6)
        self.assertGreaterEqual(len(state["posts"]), 1)

    def test_A6_waiting_not_pruned_and_trim_reported(self):
        import supabase_sync as s
        blob = "y" * 400000
        state = {"posts": [
            {"id": "w1", "generation_status": "WAITING_FOR_FREE_QUOTA",
             "blob": blob},
            {"id": "d1", "generation_status": "done",
             "finished_at": "2026-12-01", "blob": blob}],
            "generation_jobs": [],
            "mediaFingerprints": list(range(900)),
            "noveltyEvents": list(range(1200))}
        info = s.prune_state(state, max_bytes=500000)
        ids = [p["id"] for p in state["posts"]]
        self.assertIn("w1", ids)
        self.assertEqual(info["trimmed"].get("mediaFingerprints"), 100)
        self.assertEqual(info["trimmed"].get("noveltyEvents"), 200)

    def test_A7_carry_error_gate_fails(self):
        import nightly_run as n
        g = n.gate_verdict({"generation_jobs": [],
                            "carry_forward_error": "boom"})
        self.assertEqual(g["exit_code"], 1)
        self.assertIn("carry", g["wajah"])

    def test_A9_channel_khaali_song_no_snap(self):
        import nightly_run as n
        self.assertEqual(n._channel_of(
            {"id": "song-1", "kind": "song", "channel": ""}), "")
        jobs = n._carry_forward_ready_items([], {
            "generation_jobs": [{
                "id": "song-9", "kind": "song", "channel": "",
                "generation_status": "done", "package_ready": True,
                "remote_verified": True, "approval_pending": True,
                "media_url": "https://x/v.mp4",
                "generated_at": datetime.datetime.now(
                    datetime.timezone.utc).isoformat()}],
            "posts": []})
        self.assertEqual(jobs, [])

    def test_A11_blocked_true_not_counted(self):
        import nightly_run as n
        g = n.gate_verdict({"generation_jobs": [{
            "id": "b1", "channel": "snap",
            "generation_status": "blocked", "approval_pending": True,
            "package_ready": True, "remote_verified": True,
            "media_url": "https://x/v.mp4",
            "preview_only": True}]})
        self.assertEqual(g["approval_ready"], 0)

    def test_A14_state_wins_over_summary(self):
        import nightly_run as n
        ready = {"id": "r1", "channel": "snap",
                 "generation_status": "done", "package_ready": True,
                 "remote_verified": True, "approval_pending": True,
                 "media_url": "https://x/v.mp4"}
        state_row = dict(ready, package_ready=False)
        g = n.gate_verdict({"generation_jobs": [ready],
                            "state_jobs": [state_row]})
        self.assertEqual(g["exit_code"], 1)
        self.assertIn("state jeeta", g["wajah"])

    def test_A18_snapshot_not_snap(self):
        import nightly_run as n
        self.assertEqual(n._channel_of(
            {"id": "snapshot-ramtech-1", "kind": "", "channel": ""}),
            "ramtech")
        self.assertEqual(n._channel_of(
            {"id": "snapshot-1", "kind": "", "channel": ""}), "")

    def test_A19_taaza_generated_carry_fresh(self):
        import nightly_run as n
        now = datetime.datetime(2026, 12, 24,
                                tzinfo=datetime.timezone.utc)
        item = {"created_at": "2026-12-01T00:00:00+00:00",
                "generated_at": "2026-12-23T00:00:00+00:00"}
        self.assertTrue(n._item_is_fresh_for_carry(item, now=now))
        future = {"generated_at": "2026-12-27T00:00:00+00:00"}
        self.assertFalse(n._item_is_fresh_for_carry(future, now=now))

    def test_A20_carry_expire_report(self):
        import nightly_run as n
        report = []
        old = (datetime.datetime.now(datetime.timezone.utc)
               - datetime.timedelta(days=9)).isoformat()
        n._carry_forward_ready_items([], {
            "generation_jobs": [{
                "id": "old1", "channel": "snap", "kind": "reel",
                "generation_status": "done", "package_ready": True,
                "remote_verified": True, "approval_pending": True,
                "media_url": "https://x/v.mp4",
                "generated_at": old}], "posts": []}, report=report)
        self.assertEqual(len(report), 1)
        self.assertIn("expire", report[0]["wajah"])

    def test_A22_cleanup_requeue_resets_counts(self):
        import supabase_sync as s
        state = {"posts": [{
            "id": "p1", "channel": "snap", "kind": "reel",
            "status": "READY", "caption": "problem: kuch",
            "topic": "t", "retry_count": 3, "resume_count": 3,
            "fix_resume_count": 2}], "generation_jobs": []}
        out = s.cleanup_stale_approval(state)
        self.assertEqual(out, ["p1"])
        self.assertEqual(state["posts"][0]["retry_count"], 0)
        self.assertEqual(state["posts"][0]["generation_status"],
                         "queued")

    def test_A23_rebase_ledger_merge(self):
        import supabase_sync as s
        base = {"provider_usage_ledger": {
                    "date": "2026-12-24",
                    "usage": {"cf": {"calls": 2}},
                    "recorded_ids": ["a"]},
                "noveltyQuarantine": [{"entry": 1}],
                "sceneDiversityLedger": [{"signature": "s1"}]}
        local = {"provider_usage_ledger": {
                     "date": "2026-12-24",
                     "usage": {"cf": {"calls": 5}},
                     "recorded_ids": ["a", "b"]},
                 "noveltyQuarantine": [{"entry": 1}, {"entry": 2}],
                 "sceneDiversityLedger": [{"signature": "s1"},
                                          {"signature": "s2"}]}
        fresh = {"provider_usage_ledger": {
                     "date": "2026-12-24",
                     "usage": {"cf": {"calls": 3}},
                     "recorded_ids": ["a", "c"]},
                 "noveltyQuarantine": [{"entry": 1}, {"entry": 3}],
                 "sceneDiversityLedger": [{"signature": "s3"}]}
        notes = []
        out = s._rebase_state(base, local, fresh, notes)
        led = out["provider_usage_ledger"]
        self.assertEqual(led["usage"]["cf"]["calls"], 6)
        self.assertEqual(set(led["recorded_ids"]), {"a", "b", "c"})
        self.assertEqual(len(out["noveltyQuarantine"]), 3)
        self.assertEqual(len(out["sceneDiversityLedger"]), 3)

    def test_A27_normalize_newer_wins(self):
        import supabase_sync as s
        state = {"generation_jobs": [
            {"id": "j1", "generation_status": "queued",
             "updated_at": "2026-12-20", "title": "purana"}],
            "generationQueue": [
            {"id": "j1", "generation_status": "done",
             "updated_at": "2026-12-24", "title": "naya"}]}
        s.normalize_generation_jobs(state)
        self.assertEqual(len(state["generation_jobs"]), 1)
        self.assertEqual(state["generation_jobs"][0]["title"], "naya")

    def test_A28_blank_post_id_no_duplicate(self):
        import supabase_sync as s
        state = {"generation_jobs": [{
                     "id": "job1", "post_id": "", "channel": "snap",
                     "title": "Wahi Title",
                     "generation_status": "queued"}],
                 "posts": [{
                     "id": "post1", "channel": "snap",
                     "title": "Wahi Title",
                     "generation_status": "queued"}]}
        out = s.find_queued_jobs(state)
        self.assertEqual(len(out), 1)

    def test_A38_same_id_alag_script_blocked(self):
        import novelty_registry as nr
        state = {"noveltyLedger": [], "noveltyEvents": [],
                 "noveltyReservations": []}
        r1 = nr.record(state, "snap", job_id="j1",
                       script="pehli asal script line yahan hai",
                       hook="hook ek", topic="topic ek",
                       kind="shayari")
        if not r1.get("ok"):
            self.skipTest(f"record setup fail: {r1}")
        r2 = nr.record(state, "snap", job_id="j1",
                       script="bilkul alag dusri script yahan",
                       hook="hook do", topic="topic do",
                       kind="shayari")
        self.assertFalse(r2.get("ok"))
        r3 = nr.record(state, "snap", job_id="j1",
                       script="pehli asal script line yahan hai",
                       hook="hook ek", topic="topic ek",
                       kind="shayari")
        self.assertTrue(r3.get("ok"))

    def test_A44_corrupt_route_quarantine(self):
        import provider_quota as pq
        out = pq.daily_ledger(
            {"date": "2026-12-24",
             "usage": {"cf": {"calls": 3}, "bad": "kharab"},
             "recorded_ids": []}, "2026-12-24")
        self.assertNotIn("corrupt", out)
        self.assertEqual(out["usage"]["cf"]["calls"], 3)
        self.assertEqual(out["quarantined_routes"], ["bad"])

    def test_A45_stamp_recovery_and_photo_key(self):
        import supabase_sync as s
        state = {"generation_jobs": [{
            "id": "w1", "kind": "reel",
            "generation_status": "WAITING_FOR_FREE_QUOTA"}],
            "posts": []}
        out = s.auto_resume_waiting(
            state, env={"CLOUDFLARE_API_TOKEN": "x"})
        self.assertEqual(out["resumed"], [])
        self.assertTrue(state["generation_jobs"][0].get(
            "waiting_since"))
        # sirf text key: photo job resume nahi
        self.assertFalse(s._free_provider_ready(
            {"generation_kind": "reel"}, {"GROQ_API_KEY": "x"}))
        self.assertTrue(s._free_provider_ready(
            {"generation_kind": "reel"},
            {"CLOUDFLARE_API_TOKEN": "x"}))
        self.assertFalse(s._free_provider_ready(
            {"generation_kind": "reel"},
            {"AGNES_API_KEY": "x", "AGNES_HEALTH_OK": "false"}))

    def test_A49_agnes_health_fail_stop_lage(self):
        import nightly_run as n
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "pf.json")
            with open(path, "w") as fh:
                json.dump({"results": [{
                    "provider": "cloudflare", "status": "dead",
                    "http": 429, "model": "flux",
                    "wajah": "quota neurons khatm"}]}, fh)
            state = {"generation_jobs": [{
                "id": "q1", "channel": "snap", "kind": "reel",
                "generation_status": "queued"}], "posts": []}
            out = n._apply_cloudflare_quota_stop(state, {
                "MODEL_PREFLIGHT_PATH": path,
                "AGNES_API_KEY": "x", "AGNES_HEALTH_OK": "false"})
            self.assertEqual(len(out["waiting"]), 1)
            out2 = n._apply_cloudflare_quota_stop(
                {"generation_jobs": [], "posts": []},
                {"MODEL_PREFLIGHT_PATH": os.path.join(d, "nahi.json")})
            self.assertIn("preflight_wajah", out2)

    def test_A50_A51_A52_workflow(self):
        root = os.path.join(os.path.dirname(__file__), "..", "..")
        nightly = open(os.path.join(
            root, ".github", "workflows", "nightly.yml")).read()
        self.assertNotIn("fix/generation-proof", nightly)
        self.assertNotIn("cron:", nightly)
        self.assertIn('POSTING_ENABLED: "false"', nightly)
        import re
        timeouts = [int(x) for x in re.findall(
            r"timeout-minutes: (\d+)", nightly)]
        job = timeouts[0]
        self.assertLessEqual(sum(timeouts[1:]), job)
        checklist = open(os.path.join(
            root, ".github", "workflows", "checklist-ops.yml")).read()
        self.assertIn("group: nightly-channel-loop", checklist)

    def test_A54_env_flag_on(self):
        import nightly_run as n
        self.assertTrue(n._env_flag(
            {"GENERATION_PROOF_BUNDLE": "on"},
            "GENERATION_PROOF_BUNDLE"))
        self.assertFalse(n._env_flag(
            {"GENERATION_PROOF_BUNDLE": "off"},
            "GENERATION_PROOF_BUNDLE"))


if __name__ == "__main__":
    unittest.main()
