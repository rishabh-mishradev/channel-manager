"""Weekly queue refill slot-collision tests (15 Dec 2026, lane D)."""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import datetime
import unittest

import weekly_queue as w

ENV = {"WEEKLY_QUEUE_ENABLED": "true"}
# Din-wise seed (16 Dec): Somvaar = shayari+editing+ramtech, kul 3
NOW = datetime.datetime(2026, 12, 14, 10, 0, tzinfo=datetime.timezone.utc)


def shayari_plan(state):
    return [j for j in w.compute_weekly_plan(state, ENV, NOW)
            if j["channel"] == "snap" and j["kind"] == "shayari"]


def manual(iid, status="done", when="2026-12-14"):
    item = {"channel": "snap", "reel_kind": "shayari",
            "requested_at": when, "generation_status": status,
            "status": status}
    if iid is not Ellipsis:
        item["id"] = iid
    return item


class WeeklyQueueRefillTests(unittest.TestCase):
    def seeded(self):
        state = {"posts": [], "generation_jobs": []}
        self.assertEqual(w.apply_weekly_plan(state, ENV, NOW), 4)
        return state

    def test_seed_din_wise_3(self):
        # Hafta bhar ke 20 ek saath nahi, sirf Somvaar ke 3
        self.assertEqual(len(self.seeded()["posts"]), 4)

    def test_idempotent(self):
        state = self.seeded()
        self.assertEqual(w.apply_weekly_plan(state, ENV, NOW), 0)
        self.assertEqual(w.compute_weekly_plan(state, ENV, NOW), [])

    def test_blocked_refill_slot3(self):
        state = self.seeded()
        for p in state["posts"]:
            if p["id"] == "snap-shayari-2026-W51-0":
                p["generation_status"] = "blocked"
        self.assertEqual([j["id"] for j in shayari_plan(state)],
                         ["snap-shayari-2026-W51-3"])
        self.assertEqual(w.apply_weekly_plan(state, ENV, NOW), 1)
        self.assertEqual(w.apply_weekly_plan(state, ENV, NOW), 0)

    def test_refill_blocked_then_slot4(self):
        state = self.seeded()
        for p in state["posts"]:
            if p["id"] in ("snap-shayari-2026-W51-0",):
                p["generation_status"] = "blocked"
        w.apply_weekly_plan(state, ENV, NOW)
        for p in state["posts"]:
            if p["id"] == "snap-shayari-2026-W51-3":
                p["generation_status"] = "failed"
        self.assertEqual([j["id"] for j in shayari_plan(state)],
                         ["snap-shayari-2026-W51-4"])

    def test_failed_error_retry_refill(self):
        for status in ("failed", "error", "retry"):
            state = self.seeded()
            for p in state["posts"]:
                if p["id"] == "editing-reels-2026-W51-0":
                    p["generation_status"] = status
            plan = [j["id"] for j in w.compute_weekly_plan(state, ENV, NOW)]
            self.assertEqual(plan, ["editing-reels-2026-W51-6"], status)

    def test_manual_slot0_collision(self):
        state = {"posts": [manual("snap-shayari-2026-W51-0"), manual("m2")],
                 "generation_jobs": []}
        self.assertEqual(shayari_plan(state), [])
        self.assertEqual(w.apply_weekly_plan(state, ENV, NOW), 3)

    def test_manual_count(self):
        state = {"posts": [manual("a"), manual("b")], "generation_jobs": []}
        self.assertEqual(len(w.compute_weekly_plan(state, ENV, NOW)), 3)
        self.assertEqual(len(shayari_plan(state)), 0)

    def test_unhashable_id_no_crash_not_counted(self):
        state = {"posts": [manual(["x"])],
                 "generation_jobs": [{"id": {"a": 1}}]}
        self.assertEqual(w.apply_weekly_plan(state, ENV, NOW), 4)

    def test_int_id_dedupe_and_none_id_ignored(self):
        # Hardened (batch22): bina valid id wala item existing nahi gina
        # jata — int 7 dedupe = 1 existing (aaj ka shayari pura).
        state = {"posts": [manual(7), manual(7), manual(Ellipsis)],
                 "generation_jobs": []}
        self.assertEqual(len(shayari_plan(state)), 0)

    def test_other_week_id_reserved(self):
        state = {"posts": [manual("snap-shayari-2026-W51-0",
                                   when="2026-12-07")],
                 "generation_jobs": []}
        self.assertEqual([j["id"] for j in shayari_plan(state)],
                         ["snap-shayari-2026-W51-3"])

    def test_generation_jobs_blocked_id_reserved(self):
        state = {"posts": [],
                 "generation_jobs": [manual("snap-shayari-2026-W51-0",
                                            status="blocked")]}
        self.assertEqual([j["id"] for j in shayari_plan(state)],
                         ["snap-shayari-2026-W51-3"])

    def test_flag_exact_true_only(self):
        for flag in ("True", "TRUE", " true", ""):
            self.assertEqual(w.compute_weekly_plan(
                {"posts": []}, {"WEEKLY_QUEUE_ENABLED": flag}, NOW), [])

    def test_song_waiting_derivatives(self):
        # Song din Shanivaar (19 Dec), Somvaar nahi
        sat = datetime.datetime(2026, 12, 19, 10, 0,
                                tzinfo=datetime.timezone.utc)
        song = [j for j in w.compute_weekly_plan({"posts": []}, ENV, sat)
                if j["kind"] == "song_master"][0]
        self.assertEqual(song["generation_status"], "WAITING_FOR_LYRICS")
        self.assertEqual(song["derivatives"],
                         ["song_teaser_ig", "song_long_yt"])

    def test_over_target_no_plan(self):
        state = {"posts": [manual(str(i)) for i in range(5)],
                 "generation_jobs": []}
        self.assertEqual(shayari_plan(state), [])

    def test_plan_ids_unique(self):
        plan = w.compute_weekly_plan({"posts": []}, ENV, NOW)
        self.assertEqual(len({j["id"] for j in plan}), 4)

    def test_targets_shape(self):
        plan = w.compute_weekly_plan({"posts": []}, ENV, NOW)
        kinds = {}
        for j in plan:
            kinds[(j["channel"], j["kind"])] = \
                kinds.get((j["channel"], j["kind"]), 0) + 1
        # Somvaar ka din-wise hisaab, hafta bhar ka nahi
        self.assertEqual(kinds, {("snap", "shayari"): 1,
                                 ("editing", "reels"): 1,
                                 ("ramtech", "reels"): 1,
                                 ("ramtech", "photo_post"): 1})


if __name__ == "__main__":
    unittest.main()
