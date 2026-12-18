"""Apply batch 11 Phase6 gate — offline, network/posting zero."""
import copy, datetime, os, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import generation_jobs as gj
import nightly_run as nr
import nightly_report
import provider_quota
import supabase_sync as ss
import weekly_queue as wq
import worker_lease
import worker_router

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")


class Batch11(unittest.TestCase):
    def setUp(self):
        self.p = [mock.patch("socket.socket.connect",
                             side_effect=AssertionError("network")),
                  mock.patch("socket.create_connection",
                             side_effect=AssertionError("network"))]
        [x.start() for x in self.p]

    def tearDown(self):
        [x.stop() for x in self.p]

    def test_flag_exact(self):
        for v in ("True", "TRUE", "1", " true", None):
            env = {} if v is None else {"WEEKLY_QUEUE_ENABLED": v}
            self.assertEqual(wq.compute_weekly_plan({}, env), [], v)
            st = {"posts": []}
            self.assertEqual(wq.apply_weekly_plan(st, env), 0, v)
            self.assertEqual(st, {"posts": []}, v)

    def test_din_wise_seed_hafta_hisaab(self):
        # Din-wise (16 Dec 13:15): ek din mein sirf aaj ke slot,
        # poora hafta roz apply karne par 19 job.
        env = {"WEEKLY_QUEUE_ENABLED": "true"}
        mon = datetime.datetime(2026, 12, 14, 4, 0,
                                tzinfo=datetime.timezone.utc)
        plan = wq.compute_weekly_plan({}, env, mon)
        # Somvaar: 3 reel + RamTech post (18 Dec post cadence)
        self.assertEqual(len(plan), 4)
        st = {"posts": [], "generation_jobs": []}
        for day in range(14, 21):
            now = datetime.datetime(2026, 12, day, 4, 0,
                                    tzinfo=datetime.timezone.utc)
            wq.apply_weekly_plan(st, env, now)
        # 19 video + 6 photo_post (har channel hafte 2)
        self.assertEqual(len(st["posts"]), 25)
        from collections import Counter
        c = Counter((j["channel"], j["kind"]) for j in st["posts"])
        self.assertEqual(c[("snap", "shayari")], 3)
        self.assertEqual(c[("snap", "comedy")], 3)
        self.assertEqual(c[("snap", "song_master")], 1)
        self.assertEqual(c[("editing", "reels")], 6)
        self.assertEqual(c[("ramtech", "reels")], 6)
        self.assertEqual(c[("snap", "photo_post")], 2)
        self.assertEqual(c[("editing", "photo_post")], 2)
        self.assertEqual(c[("ramtech", "photo_post")], 2)
        song = [j for j in st["posts"] if j["kind"] == "song_master"][0]
        self.assertEqual(song["generation_status"], "WAITING_FOR_LYRICS")
        self.assertEqual(song["derivatives"],
                         ["song_teaser_ig", "song_long_yt"])
        st2 = {"posts": [], "generation_jobs": []}
        self.assertEqual(wq.apply_weekly_plan(st2, env, mon), 4)
        self.assertEqual(wq.apply_weekly_plan(st2, env, mon), 0)
        self.assertEqual(len(st2["posts"]), 4)

    def test_waiting_skip_guard_runner_zero(self):
        item = {"id": "snap-song_master-x-0", "channel": "snap",
                "generation_kind": "song_reel", "reel_kind": "song",
                "generation_status": "WAITING_FOR_LYRICS"}
        st = {"posts": [dict(item)], "generation_jobs": []}
        calls = []
        with mock.patch.object(
                ss, "find_queued_jobs",
                return_value=[{"container": "posts", "item": st["posts"][0]}]), \
             mock.patch.object(gj, "run_job",
                               side_effect=lambda *a, **k: calls.append(1)):
            with tempfile.TemporaryDirectory() as d:
                out = gj.run_queued_jobs(st, d, env={})
        self.assertEqual(calls, [])
        self.assertEqual(out[0]["generation_status"], "WAITING_FOR_LYRICS")

    def test_lifecycle_and_resume(self):
        self.assertEqual(ss.lifecycle_of("waiting_for_lyrics"),
                         "WAITING_FOR_LYRICS")
        st = {"generation_jobs": [{"id": "j1",
                "generation_status": "WAITING_FOR_LYRICS"}]}
        ss.resume_waiting(st, "j1", env={})
        self.assertEqual(st["generation_jobs"][0]["generation_status"],
                         "WAITING_FOR_LYRICS")

    def test_router_flag_off_and_on_real_shape(self):
        quota = {"per_channel": {"snap": 1, "editing": 1, "ramtech": 1},
                 "total": 2, "song_cap": 1}
        def mk():
            return {"generation_jobs": [
                {"id": "a1", "channel": "snap", "generation_kind": "reel",
                 "generation_status": "queued"},
                {"id": "a2", "channel": "snap", "generation_kind": "reel",
                 "generation_status": "queued"},
                {"id": "b1", "channel": "editing",
                 "generation_kind": "reel", "generation_status": "queued"},
                {"id": "s1", "channel": "snap",
                 "generation_kind": "song_reel",
                 "generation_status": "WAITING_FOR_LYRICS"}],
                "posts": []}
        sel, skip, meta = worker_router.select_jobs_for_night(
            mk(), quota, env={}, now=1000.0)
        self.assertEqual((sel, skip), ([], []))
        self.assertTrue(meta["disabled"])
        st = mk()
        sel, skip, meta = worker_router.select_jobs_for_night(
            st, quota, env={"WORKER_ROUTER_ENABLED": "true"},
            workers=["nightly"], now=1000.0)
        self.assertEqual([j["id"] for j in sel], ["a1", "b1"])
        self.assertEqual(st["generation_jobs"][0]["lease_owner"], "nightly")
        self.assertIn({"job_id": "s1", "reason": "WAITING_FOR_LYRICS"}, skip)
        # lease fail-closed: dusra owner live lease par select nahi
        st2 = mk()
        st2["generation_jobs"][0]["lease_owner"] = "other"
        st2["generation_jobs"][0]["lease_expires_at"] = 9999.0
        sel2, _, meta2 = worker_router.select_jobs_for_night(
            st2, quota, env={"WORKER_ROUTER_ENABLED": "true"},
            workers=["nightly"], now=1000.0)
        self.assertNotIn("a1", [j["id"] for j in sel2])

    def test_lease_and_report_and_quota(self):
        st = {"generation_jobs": [{"id": "j1", "channel": "snap",
                "generation_status": "WAITING_FOR_LYRICS"}], "posts": []}
        self.assertIsNotNone(worker_lease.acquire_lease(
            st, "j1", "nightly", now=100.0))
        self.assertTrue(worker_lease.release_lease(st, "j1", "nightly"))
        summ = nightly_report.build_summary(st, env={})
        self.assertEqual(summ["per_channel_counts"]["snap"]
                         ["WAITING_FOR_LYRICS"], 1)
        self.assertTrue(summ["posting_locked"])
        self.assertIn("WAITING_FOR_LYRICS",
                      nightly_report.build_text_report(summ))
        self.assertEqual(nightly_report.build_summary(None)["posting_locked"],
                         True)
        # provider_quota strict True, paid kabhi nahi
        self.assertEqual(provider_quota.pick_route(
            "image", {"cloudflare_flux": 1})["status"],
            "WAITING_FOR_FREE_QUOTA")
        self.assertEqual(provider_quota.pick_route(
            "image", {"cloudflare_flux": True})["route"], "cloudflare_flux")

    def test_nightly_flag_off_zero_change_and_on_seeds(self):
        class Client:
            ready = True
            def __init__(self): self.upserts = []
            def fetch(self): return {"posts": [], "generation_jobs": []}
            def upsert(self, state):
                self.upserts.append(copy.deepcopy(state)); return {"ok": True}
            def upload_media(self, *a, **k): return None
            def upsert_generation_job(self, j): return {"ok": True}
        with tempfile.TemporaryDirectory() as d:
            c = Client()
            out = nr.run(env={}, pack={"posts": []}, client=c, runners={},
                         out_dir=d, summary_path=os.path.join(d, "s.json"))
            self.assertEqual(out["weekly_queue_applied"], 0)
            self.assertNotIn("phase6_report", out)
            c2 = Client()
            # Asal render test mein nahi: fake runner, seed hisaab
            # hi jaanchna hai (din-wise job ab gate paar karke
            # render tak jaata hai, test ghanton atkega).
            fake = {"reel": lambda item, out_dir, env: {
                "generation_status": "blocked",
                "generation_error": "test fake runner"}}
            out2 = nr.run(env={"WEEKLY_QUEUE_ENABLED": "true",
                               "NIGHTLY_REPORT_ENABLED": "true"},
                          pack={"posts": []}, client=c2, runners=fake,
                          out_dir=d, summary_path=os.path.join(d, "s2.json"))
            # Din-wise + post cadence: Ravi 1, baaki 3 reel + post din 4
            self.assertIn(out2["weekly_queue_applied"], (1, 3, 4))
            self.assertIn("phase6_report", out2)
            # pehle upsert mein hi seeded posts persist hue
            self.assertEqual(len(c2.upserts[0]["posts"]),
                             out2["weekly_queue_applied"])
            # WAITING song runner tak nahi gaya
            song_rows = [j for j in out2["generation_jobs"]
                         if "song_master" in str(j.get("id"))]
            self.assertEqual(song_rows, [])

    def test_app_label_active_and_identical(self):
        with open(os.path.join(ROOT, "app.js"), encoding="utf-8") as f:
            app = f.read()
        with open(os.path.join(ROOT, "deploy", "app.js"),
                  encoding="utf-8") as f:
            dep = f.read()
        self.assertEqual(app, dep)
        self.assertIn('return "WaitingForLyrics"', app)
        self.assertIn('"WaitingForLyrics","WaitingForVocalReview"', app)
        # resumeWaitingJob WaitingForLyrics resume nahi karta
        seg = app[app.index("function resumeWaitingJob"):]
        seg = seg[:seg.index("window.resumeWaitingJob")]
        self.assertNotIn("WaitingForLyrics", seg)


if __name__ == "__main__":
    unittest.main(verbosity=2)
