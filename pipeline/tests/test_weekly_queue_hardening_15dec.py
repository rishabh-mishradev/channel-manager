"""Weekly-queue hardening tests (15 Dec 2026, batch22 pair1). Offline."""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import datetime
import unittest
from types import MappingProxyType

import weekly_queue as w

ENV = {"WEEKLY_QUEUE_ENABLED": "true"}
# Din-wise seed (16 Dec): Somvaar shayari din, slot 0
NOW = datetime.datetime(2026, 12, 14, 10, 0, tzinfo=datetime.timezone.utc)


def shayari_plan(state):
    return [j for j in w.compute_weekly_plan(state, ENV, NOW)
            if j["channel"] == "snap" and j["kind"] == "shayari"]


def manual(iid, status="done", when="2026-12-14"):
    item = {"channel": "snap", "reel_kind": "shayari",
            "requested_at": when, "generation_status": status,
            "status": status}  # both fields set for consistent fallback
    if iid is not Ellipsis:
        item["id"] = iid
    return item



class WeeklyQueueHardeningTests(unittest.TestCase):

    def test_public_targets_tamper_no_effect(self):
        # Tampering with public WEEKLY_TARGETS must not change plan.
        w.WEEKLY_TARGETS["snap"]["shayari"] = 100
        w.SONG_DERIVATIVES.append("extra")
        try:
            plan = w.compute_weekly_plan({"posts": []}, ENV, NOW)
            kinds = {}
            for j in plan:
                kinds[(j["channel"], j["kind"])] = \
                    kinds.get((j["channel"], j["kind"]), 0) + 1
            self.assertEqual(kinds, {("snap", "shayari"): 1,
                                     ("editing", "reels"): 1,
                                     ("ramtech", "reels"): 1,
                                 ("ramtech", "photo_post"): 1})
            sat = datetime.datetime(2026, 12, 19, 10, 0,
                                    tzinfo=datetime.timezone.utc)
            song = [j for j in w.compute_weekly_plan(
                {"posts": []}, ENV, sat)
                if j["kind"] == "song_master"][0]
            self.assertEqual(song["derivatives"],
                             ["song_teaser_ig", "song_long_yt"])
        finally:
            w.WEEKLY_TARGETS["snap"]["shayari"] = 3
            w.SONG_DERIVATIVES.pop()

    def test_invalid_id_not_counted(self):
        # Whitespace-only id, control char id, bool id, None id -> not counted.
        state = {"posts": [
            manual("   "),
            manual("bad\x00id"),
            manual(True),
            manual(None),
            manual("valid"),
        ], "generation_jobs": []}
        # Only "valid" counts -> aaj ka shayari pura, plan 0.
        self.assertEqual(len(shayari_plan(state)), 0)

    def test_status_whitespace_and_unknown(self):
        # status=" failed " should not count (unknown after strip).
        state = {"posts": [manual("a", status=" failed ")], "generation_jobs": []}
        self.assertEqual(len(shayari_plan(state)), 1)
        # status=123 should not count
        state = {"posts": [manual("b", status=123)], "generation_jobs": []}
        self.assertEqual(len(shayari_plan(state)), 1)
        # status="" should not count
        state = {"posts": [manual("c", status="")], "generation_jobs": []}
        self.assertEqual(len(shayari_plan(state)), 1)
        # generation_status="" falls back to status="done" -> counts
        state = {"posts": [manual("d", status="done", when="2026-12-14")],
                 "generation_jobs": []}
        state["posts"][0]["generation_status"] = ""
        self.assertEqual(len(shayari_plan(state)), 0)
        # unknown non-empty status does not count
        state = {"posts": [manual("e", status="weird")], "generation_jobs": []}
        self.assertEqual(len(shayari_plan(state)), 1)

    def test_future_date_not_counted(self):
        # requested_at tomorrow (2026-12-15) should not count
        state = {"posts": [manual("f", when="2026-12-15")],
                 "generation_jobs": []}
        self.assertEqual(len(shayari_plan(state)), 1)

    def test_dedupe_order_week(self):
        # Same id in old week and current week: current counts, old does not.
        state = {"posts": [
            manual("snap-shayari-2026-W51-0", when="2026-12-07"),
            manual("snap-shayari-2026-W51-0", when="2026-12-14"),
        ], "generation_jobs": []}
        # Current week occurrence counts -> aaj ka shayari pura.
        self.assertEqual(len(shayari_plan(state)), 0)

    def test_evil_mapping_get_raises(self):
        class EvilMapping(dict):
            def get(self, key, default=None):
                raise RuntimeError("boom")
        state = EvilMapping()
        self.assertEqual(w.compute_weekly_plan(state, ENV, NOW), [])
        self.assertEqual(w.apply_weekly_plan(state, ENV, NOW), 0)
        # env raises
        self.assertEqual(w.compute_weekly_plan({"posts": []}, EvilMapping(), NOW), [])

    def test_invalid_now_fail_closed(self):
        for bad_now in (True, float('nan'), float('inf'), 10**18, "2026-12-14"):
            self.assertEqual(w.compute_weekly_plan({"posts": []}, ENV, bad_now), [])
            self.assertEqual(w.apply_weekly_plan({"posts": []}, ENV, bad_now), 0)

    def test_apply_non_list_posts_no_mutate(self):
        state = {"posts": ("tuple",), "generation_jobs": []}
        self.assertEqual(w.apply_weekly_plan(state, ENV, NOW), 0)
        self.assertEqual(state["posts"], ("tuple",))

    def test_apply_immutable_mapping(self):
        inner = {"posts": []}
        state = MappingProxyType(inner)
        # Cannot assign to MappingProxyType, but posts list exists -> append works
        self.assertEqual(w.apply_weekly_plan(state, ENV, NOW), 4)
        self.assertEqual(len(inner["posts"]), 4)
        # Immutable without posts -> return 0
        state2 = MappingProxyType({})
        self.assertEqual(w.apply_weekly_plan(state2, ENV, NOW), 0)

    def test_channel_whitespace_and_bidi(self):
        # Whitespace around channel should be stripped and classified
        state = {"posts": [{"id": "x", "channel": " snap ",
                            "reel_kind": "shayari",
                            "requested_at": "2026-12-14",
                            "generation_status": "done"}],
                 "generation_jobs": []}
        self.assertEqual(len(shayari_plan(state)), 0)
        # Bidi in channel -> rejected, not counted
        state = {"posts": [{"id": "y", "channel": "snap\u200f",
                            "reel_kind": "shayari",
                            "requested_at": "2026-12-14",
                            "generation_status": "done"}],
                 "generation_jobs": []}
        self.assertEqual(len(shayari_plan(state)), 1)

    def test_requested_at_strict_format(self):
        # Non-zero-padded date -> invalid, not counted
        state = {"posts": [manual("z", when="2026-12-5")], "generation_jobs": []}
        self.assertEqual(len(shayari_plan(state)), 1)
        # Invalid date like 2026-13-01 -> invalid
        state = {"posts": [manual("zz", when="2026-13-01")], "generation_jobs": []}
        self.assertEqual(len(shayari_plan(state)), 1)
        # Basic/compact ISO forms fromisoformat would accept -> not counted
        for bad in ("20261215", "2026-W51-2", "2026-12-15 10:00:00"):
            state = {"posts": [manual("zb", when=bad)], "generation_jobs": []}
            self.assertEqual(len(shayari_plan(state)), 1, bad)
        # Proper ISO datetime counts
        state = {"posts": [manual("zg", when="2026-12-14T10:00:00.000Z")],
                 "generation_jobs": []}
        self.assertEqual(len(shayari_plan(state)), 0)

    def test_real_app_statuses_count(self):
        # Verified vs app.js STAGES + generation_jobs allowed set.
        for status in ("waiting", "generated", "MAKING", "READY",
                       "APPROVED", "POSTED", "ANALYSED", "IMPROVE"):
            state = {"posts": [manual("s1", status=status)],
                     "generation_jobs": []}
            self.assertEqual(len(shayari_plan(state)), 0, status)
        # IDEA/SCRIPT still need generation; QA_FAILED is a failure.
        for status in ("IDEA", "SCRIPT", "QA_FAILED", "hold"):
            state = {"posts": [manual("s2", status=status)],
                     "generation_jobs": []}
            self.assertEqual(len(shayari_plan(state)), 1, status)

    def test_unclassifiable_first_duplicate_does_not_block(self):
        bad = manual("dup")
        bad["channel"] = "unknown-channel"
        state = {"posts": [bad, manual("dup")], "generation_jobs": []}
        self.assertEqual(len(shayari_plan(state)), 0)



if __name__ == "__main__":
    unittest.main()
