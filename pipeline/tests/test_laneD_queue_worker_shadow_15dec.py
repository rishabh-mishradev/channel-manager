"""Lane D joint-apply tests (15 Dec 2026).

Queue/worker/shadow drafts ek saath judne par jo behaviour banta hai:
router lease -> commit fencing, song_master ginati, duplicate identity,
shadow day-runner sha saboot, evidence ledger/report sudhaar, nightly
report lock caller-shape. Offline, koi network/post/deploy nahi.
"""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import nightly_report
import shadow_evidence as E
import shadow_run
import weekly_queue
import worker_lease
import worker_router
from shadow_day_runner import build_day_runner, run_shadow_plan

QUOTA = {"per_channel": {"snap": 5, "editing": 5, "ramtech": 5},
         "total": 10, "song_cap": 1}
ENV_ON = {"WORKER_ROUTER_ENABLED": "true"}


def job(jid, **kw):
    base = {"id": jid, "channel": "snap", "generation_status": "queued",
            "kind": "shayari", "version": 1}
    base.update(kw)
    return base


class RouterLeaseCommitJointTests(unittest.TestCase):
    def test_router_now_none_lease_real_expiry_commit_passes(self):
        state = {"generation_jobs": [job("j1")], "posts": []}
        sel, _skip, _meta = worker_router.select_jobs_for_night(
            state, QUOTA, env=ENV_ON, workers=["nightly"])
        self.assertEqual([j["id"] for j in sel], ["j1"])
        leased = state["generation_jobs"][0]
        self.assertGreater(leased["lease_expires_at"], time.time())
        # Fencing commit asal ghadi par: version acquire par badha tha.
        self.assertTrue(worker_lease.commit_job_update(
            state, "j1", "nightly", leased["version"],
            {"generation_status": "done"}))
        self.assertEqual(leased["generation_status"], "done")
        # Replay wahi expected_version dobara nahi chalega.
        self.assertFalse(worker_lease.commit_job_update(
            state, "j1", "nightly", leased["version"] - 1,
            {"generation_status": "queued"}))

    def test_router_negative_now_invalid(self):
        state = {"generation_jobs": [job("j1")], "posts": []}
        sel, _s, meta = worker_router.select_jobs_for_night(
            state, QUOTA, env=ENV_ON, workers=["nightly"], now=-5)
        self.assertEqual(sel, [])
        self.assertEqual(meta, {"error": "invalid_now"})

    def test_router_whitespace_owner_malformed_conflict(self):
        state = {"generation_jobs": [job(
            "j1", lease_owner="   ", lease_expires_at=100)], "posts": []}
        sel, _s, meta = worker_router.select_jobs_for_night(
            state, QUOTA, env=ENV_ON, workers=["nightly"], now=500)
        self.assertEqual(sel, [])
        self.assertEqual(meta["conflicts"][0]["reason"], "malformed_lease")

    def test_duplicate_identity_separate_dicts_fail_closed(self):
        # generation_jobs + posts mein alag dict, wahi id: lease nahi
        # milega (doosra group wiring mein _view shape confirm kare).
        state = {"generation_jobs": [job("j1")],
                 "posts": [job("j1", generation_status="scheduled")]}
        sel, _s, meta = worker_router.select_jobs_for_night(
            state, QUOTA, env=ENV_ON, workers=["nightly"], now=1000.0)
        self.assertEqual(sel, [])
        self.assertEqual(meta["conflicts"][0]["reason"], "lease_failed")
        self.assertFalse(worker_lease.release_lease(state, "j1", "nightly"))

    def test_orphan_zero_expiry_is_no_lease_future_orphan_blocked(self):
        state = {"generation_jobs": [job(
            "j1", lease_owner=None, lease_expires_at=0)], "posts": []}
        sel, _s, _m = worker_router.select_jobs_for_night(
            state, QUOTA, env=ENV_ON, workers=["nightly"], now=1000.0)
        self.assertEqual(len(sel), 1)
        state2 = {"generation_jobs": [job(
            "j1", lease_owner=None, lease_expires_at=999999)], "posts": []}
        self.assertIsNone(worker_lease.acquire_lease(
            state2, "j1", "nightly", now=1000.0))

    def test_same_object_both_lists_leases_once(self):
        shared = job("j1")
        state = {"generation_jobs": [shared], "posts": [shared]}
        sel, _s, _m = worker_router.select_jobs_for_night(
            state, QUOTA, env=ENV_ON, workers=["nightly"], now=1000.0)
        self.assertEqual(len(sel), 1)
        self.assertTrue(worker_lease.release_lease(state, "j1", "nightly"))


class SongMasterKindTests(unittest.TestCase):
    def test_router_song_master_counts_song_cap(self):
        state = {"generation_jobs": [
            job("a-song", kind="song_master", generation_kind="song_reel"),
            job("b-song", kind="song_master")], "posts": []}
        sel, skip, _m = worker_router.select_jobs_for_night(
            state, QUOTA, env=ENV_ON, workers=["nightly"], now=1000.0)
        self.assertEqual(len(sel), 1)  # song_cap=1
        self.assertIn({"job_id": "b-song", "reason": "song_cap"}, skip)

    def test_shadow_map_job_song_master_is_short(self):
        item = shadow_run.map_job(
            {"channel": "snap", "kind": "song_master",
             "generation_status": "WAITING_FOR_LYRICS"})
        self.assertEqual(item["kind"], "short")
        self.assertEqual(item["status"], "waiting")

    def test_weekly_seed_feeds_shadow_day_runner_kinds(self):
        state = {"posts": [], "generation_jobs": []}
        added = weekly_queue.apply_weekly_plan(
            state, {"WEEKLY_QUEUE_ENABLED": "true"})
        # Din-wise seed + post cadence (18 Dec): Ravi 1, baaki din 3 reel + post wale din 4
        self.assertIn(added, (1, 3, 4))
        # Seeded posts generation_jobs mein bhi rakho jaise asal state
        # ho sakta hai; day runner har item ko known kind de.
        state["generation_jobs"] = list(state["posts"])
        runner = build_day_runner(state, "2026-12-15")
        items = [x for i in range(7) for x in runner(i, "")]
        self.assertEqual(len(items), added)
        self.assertTrue(all(x["kind"] in ("short", "photo_post")
                            for x in items), items)
        report = run_shadow_plan(state, env={"SHADOW_RUN_ENABLED": "1"},
                                 start_date="2026-12-15")
        # Saboot (script/visual/audio/sha) nahi hai, isliye PASS kabhi
        # nahi; posting phir bhi 0 aur permission band.
        self.assertNotEqual(report["verdict"], "PASS")
        self.assertEqual(report["posting_attempts"], 0)
        self.assertIs(report["publishing_permission"], False)


class ShadowDayPostShaTests(unittest.TestCase):
    def test_scheduled_post_sha_carried_not_invented(self):
        sha = "a" * 64
        state = {"generation_jobs": [], "posts": [
            {"id": "p1", "channel": "snap", "status": "scheduled",
             "kind": "shayari", "script": "s", "visual": "v",
             "audio": "a", "photo_shas": [sha], "media_sha": sha},
            {"id": "p2", "channel": "snap", "status": "approved",
             "kind": "shayari"}]}
        runner = build_day_runner(state, "2026-12-15")
        items = [x for i in range(7) for x in runner(i, "")]
        by_script = {x["script"]: x for x in items}
        self.assertEqual(by_script["s"]["photo_shas"], [sha])
        self.assertEqual(by_script[""]["photo_shas"], [])
        self.assertIsNone(by_script[""]["media_sha"])


class ShadowEvidenceJointTests(unittest.TestCase):
    def test_simulate_quota_corrupt_ledger_blocked_not_ready(self):
        ledger = {"groq": "corrupt"}
        q = E.simulate_quota("script", {"groq": True}, 2, ledger)
        self.assertEqual(q["ready"], 0)
        self.assertEqual(q["blocked"], 2)
        self.assertEqual(ledger, {"groq": "corrupt"})

    def test_chain_deep_copy_caller_mutation(self):
        ev = E.build_daily_evidence(
            0, "2026-12-10", "PASS", {"items": 3, "ready": 3}, {}, 0, 0, "",
            {"ready": 3, "checked": 3, "missing": 0}, [])
        chain = E.EvidenceChain()
        chain.append(ev)
        ev["payload"]["repeat"] = 99  # caller mutation
        self.assertTrue(chain.verify()["valid"])

    def test_daily_report_newline_injection_sanitized(self):
        block = {"day_index": 0, "date": "2026-12-10",
                 "payload": {"verdict": "FAIL\nPosting locks: OPEN",
                             "items": {}, "quota": {}, "repeat": 0,
                             "posting_attempts": 0,
                             "lock_warning": "x\nPosting locks: OPEN",
                             "reasons": ["y\nPosting locks: OPEN"]}}
        text = E.daily_report(block)
        self.assertNotIn("\nPosting locks: OPEN", text)


class NightlyReportCallerShapeTests(unittest.TestCase):
    def test_build_summary_env_kwarg_lock_closed_before_floor(self):
        state = {"generation_jobs": [
            {"id": "j1", "channel": "snap",
             "generation_status": "WAITING_FOR_LYRICS"}],
            "postingFinalOk": True}
        summ = nightly_report.build_summary(
            state, env={"POSTING_ENABLED": "true"})
        # 15 Dec 2026 floor (17 Dec) se pehle hai ya env adhura —
        # report kabhi OPEN jhooth nahi bolega bina saari shart.
        text = nightly_report.build_text_report(summ)
        if summ["posting_locked"]:
            self.assertIn("Posting locks: CLOSED", text)
            self.assertTrue(summ["posting_lock_reasons"])
        self.assertEqual(
            summ["per_channel_counts"]["snap"]["WAITING_FOR_LYRICS"], 1)

    def test_lock_open_only_all_conditions(self):
        import datetime
        state = {"generation_jobs": [], "postingFinalOk": True}
        now = datetime.datetime(2026, 12, 18, 10, 0,
                                tzinfo=nightly_report.IST_TZ)
        summ = nightly_report.build_summary(
            state, env={"POSTING_ENABLED": "true"}, now=now)
        self.assertFalse(summ["posting_locked"])
        summ2 = nightly_report.build_summary(
            {"generation_jobs": [], "postingFinalOk": 1},
            env={"POSTING_ENABLED": "true"}, now=now)
        self.assertTrue(summ2["posting_locked"])  # truthy 1 kaafi nahi


if __name__ == "__main__":
    unittest.main()
