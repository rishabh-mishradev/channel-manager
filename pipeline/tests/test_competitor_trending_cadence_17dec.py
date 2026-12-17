"""17 Dec lane saboot: competitor refresh/level/partial-fail,
trending derived+velocity, cadence exact, no-repeat ledger,
analysis compare/directives, profile pack. Fixture data hi hai,
live API nahi — live saboot alag se chahiye."""
import datetime
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import analytics_learning as al
import competitor_engine as ce
import growth_pack as gp
import official_trends as ot
import research_improvement as ri
import weekly_queue as wq

NOW = datetime.datetime(2026, 12, 17, tzinfo=datetime.timezone.utc)


def cand(cid, subs, views, videos=100):
    return {"channel_id": cid, "title": cid, "subscribers": subs,
            "views": views, "videos": videos,
            "views_per_video": views / videos, "platform": "youtube"}


class CompetitorTest(unittest.TestCase):
    def test_level_band_zero_and_growth(self):
        self.assertEqual(ce.level_band(0), (50, 50000))
        lo, hi = ce.level_band(100000)
        self.assertEqual((lo, hi), (30000, 3000000))

    def test_mega_channel_zero_level_top_nahi(self):
        mega = cand("mega", 50_000_000, 5_000_000_000, 1000)
        small = cand("small", 5000, 2_000_000, 100)
        out = ce.select_competitors([], [mega, small], 0, 0, now=NOW)
        self.assertEqual(out["competitors"][0]["channel_id"], "small")

    def test_self_excluded_and_surpassed_dropped(self):
        out = ce.select_competitors(
            [cand("self1", 10, 10)], [cand("self1", 10, 10),
                                      cand("peer", 5000, 900000)],
            1000, 50000, now=NOW, exclude_ids=["self1"])
        ids = [c["channel_id"] for c in out["competitors"]]
        self.assertNotIn("self1", ids)
        self.assertIn("peer", ids)

    def test_inactive_drop_fires_when_not_rediscovered(self):
        old = cand("gone", 5000, 900000)
        old["last_seen_at"] = "2026-01-01T00:00:00+00:00"
        out = ce.select_competitors(
            [old], [cand("peer", 6000, 800000)], 0, 0, now=NOW)
        ids = [c["channel_id"] for c in out["competitors"]]
        self.assertNotIn("gone", ids)

    def test_refresh_fail_purani_list_untouched_quota_gina(self):
        state = {"competitors": {"snap": [cand("old", 5000, 9)]},
                 "channel_metrics": {}}
        summary = ce.update_competitors(state, env={}, now=NOW)
        self.assertEqual(len(state["competitors"]["snap"]), 1)
        self.assertEqual(summary["channels"]["snap"]["status"],
                         "kept_old")
        self.assertIn("competitors_summary", state)
        self.assertIn("snap", state["competitors_status"])

    def test_empty_candidates_list_shrink_nahi(self):
        old = cand("old", 5000, 900000)
        old["last_seen_at"] = "2020-01-01T00:00:00+00:00"
        state = {"competitors": {"snap": [old]}}
        orig = ce.discover_candidates
        ce.discover_candidates = lambda ch, env=None, opener=None: (
            [], 201, "")
        try:
            summary = ce.update_competitors(state, now=NOW)
        finally:
            ce.discover_candidates = orig
        self.assertEqual(len(state["competitors"]["snap"]), 1)
        self.assertEqual(summary["quota_units"], 603)
        self.assertEqual(
            summary["channels"]["snap"]["quota_units"], 201)

    def test_partial_failure_candidates_bache(self):
        calls = {"n": 0}

        class Resp:
            def __init__(self, payload):
                self.payload = payload

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n):
                return json.dumps(self.payload).encode()

        def opener(req, timeout=None):
            calls["n"] += 1
            url = req.full_url
            if "search" in url and calls["n"] <= 2:
                raise ConnectionError("jhatka")
            if "search" in url:
                return Resp({"items": [{"snippet": {
                    "channelId": "UCpeer"}}]})
            return Resp({"items": [{
                "id": "UCpeer",
                "snippet": {"title": "Peer"},
                "statistics": {"subscriberCount": "5000",
                               "viewCount": "900000",
                               "videoCount": "100"}}]})

        cands, quota, err = ce.discover_candidates(
            "snap", env={"YOUTUBE_API_KEY": "x"}, opener=opener)
        self.assertEqual(len(cands), 1)
        self.assertTrue(err)  # partial note
        self.assertGreaterEqual(quota, 201)  # fail query bhi gini


class TrendingTest(unittest.TestCase):
    def test_derived_topic_copy_nahi(self):
        d = ot.derived_topic(
            "Dil Toota Shayari 💔 #shayari #sad", "snap")
        self.assertNotIn("#", d)
        self.assertIn("nayi rachna", d)

    def test_rank_velocity_dedupe_used(self):
        today = datetime.date(2026, 12, 17)
        rows = [
            {"title": "cafe qr ordering demo hindi",
             "niche_channel": "ramtech", "views": 10000,
             "published_at": "2026-12-07", "source": "yt"},
            {"title": "cafe qr ordering demo hindi full",
             "niche_channel": "ramtech", "views": 9000,
             "published_at": "2026-12-07", "source": "yt"},
            {"title": "billing software dukaan ke liye",
             "niche_channel": "ramtech", "views": 50000,
             "published_at": "2026-12-16", "source": "yt"},
            {"title": "purana used topic", "niche_channel": "ramtech",
             "views": 99999, "published_at": "2026-12-16",
             "source": "yt"},
        ]
        out = ot.rank_trending(rows, "ramtech",
                               used_keys={"purana used topic"},
                               today=today)
        titles = [c["title"] for c in out]
        self.assertEqual(titles[0],
                         "billing software dukaan ke liye")
        self.assertNotIn("purana used topic", titles)
        self.assertLessEqual(len(out), 2)  # near-dup hata
        self.assertTrue(all(c["derived_topic"] for c in out))

    def test_research_candidate_derived(self):
        brief = ri.build_research_brief(
            "ramtech",
            trends=[{"source": "youtube-data-api",
                     "topic": "cafe qr ordering demo",
                     "derived_topic": "cafe qr ordering — apna "
                                      "asal demo angle",
                     "niche_channel": "ramtech",
                     "views_per_day": 5000}],
            competitor_rows=[{"title": "Peer Channel",
                              "subscribers": 5000,
                              "views_per_video": 9000,
                              "views": 900000}],
            today="2026-12-17")
        topics = [c["topic"] for c in brief["topic_candidates"]]
        self.assertTrue(any("apna" in t for t in topics))
        self.assertTrue(brief["competitor_signals"])


class CadenceTest(unittest.TestCase):
    ENV = {"WEEKLY_QUEUE_ENABLED": "true"}

    def plan_on(self, day):
        # 2026-12-14 Somvaar hai (jaanch: 17 Dec Guruvaar)
        dt = datetime.datetime(2026, 12, day, 10, 0,
                               tzinfo=datetime.timezone.utc)
        return wq.compute_weekly_plan({}, env=self.ENV, now=dt)

    def test_har_din_exact_cadence(self):
        # Som-Shukra: roz 3 video + 1 photo_post = 4 job
        # (18 Dec post cadence)
        for day in (14, 15, 16, 17, 18):
            self.assertEqual(len(self.plan_on(day)), 4, day)
        sat = self.plan_on(19)
        kinds = sorted((j["channel"], j["kind"]) for j in sat)
        self.assertEqual(kinds, [("editing", "photo_post"),
                                 ("editing", "reels"),
                                 ("ramtech", "reels"),
                                 ("snap", "song_master")])
        song = [j for j in sat if j["kind"] == "song_master"][0]
        self.assertEqual(song["outputs"],
                         ["song_long_yt", "song_teaser_ig"])
        sun = self.plan_on(20)
        self.assertEqual([(j["channel"], j["kind"]) for j in sun],
                         [("snap", "comedy")])

    def test_snap_shayari_comedy_din(self):
        mon = self.plan_on(14)
        self.assertIn(("snap", "shayari"),
                      [(j["channel"], j["kind"]) for j in mon])
        tue = self.plan_on(15)
        self.assertIn(("snap", "comedy"),
                      [(j["channel"], j["kind"]) for j in tue])

    def test_framewala_ramtech_topic_repeat_nahi(self):
        state = {"posts": []}
        topics = []
        for week in range(6):
            for day_offset in range(6):
                dt = datetime.datetime(
                    2026, 12, 14, 10, 0,
                    tzinfo=datetime.timezone.utc) + \
                    datetime.timedelta(days=week * 7 + day_offset)
                wq.apply_weekly_plan(state, env=self.ENV, now=dt)
        fw = [p["topic"] for p in state["posts"]
              if p["channel"] == "editing"]
        rt = [p["topic"] for p in state["posts"]
              if p["channel"] == "ramtech"]
        self.assertEqual(len(fw), len(set(fw)), fw)
        self.assertEqual(len(rt), len(set(rt)), rt)
        self.assertGreaterEqual(len(fw), 30)

    def test_cadence_summary(self):
        dt = datetime.datetime(2026, 12, 19, 10, 0,
                               tzinfo=datetime.timezone.utc)
        s = wq.cadence_summary({}, env=self.ENV, now=dt)
        self.assertEqual(s["today_total_videos"], 4)
        self.assertEqual(s["week"]["editing/reels"]["target"], 6)
        s2 = wq.cadence_summary({}, env={}, now=dt)
        self.assertEqual(s2["status"], "flag_off")


class AnalysisTest(unittest.TestCase):
    def posts(self):
        rows = []
        for i in range(8):
            rows.append({"channel": "snap", "format": "shayari",
                         "hook": "sawaal",
                         "metrics": {"views": 1000 + i * 100,
                                     "retention": 30,
                                     "shares": 1, "saves": 1,
                                     "comments": 1}})
        return rows

    def test_competitor_compare_fixture(self):
        comp = {"snap": [cand("a", 5000, 900000),
                         cand("b", 6000, 800000),
                         cand("c", 7000, 700000)]}
        out = al.competitor_compare(self.posts(), comp)
        self.assertTrue(out["snap"]["claim_allowed"])
        self.assertGreater(
            out["snap"]["gap_ratio_competitor_over_own"], 1)
        self.assertFalse(out["ramtech"]["claim_allowed"])

    def test_learning_directives_fixture(self):
        out = al.learning_directives(self.posts())
        self.assertTrue(out["directives"])
        self.assertFalse(out["publishing_permission"])
        empty = al.learning_directives([])
        self.assertEqual(empty["directives"], [])

    def test_dashboard_mein_compare_directives(self):
        dash = al.dashboard_report(
            self.posts(),
            competitors_by_channel={"snap": [cand("a", 1, 9000)]})
        self.assertIn("competitor_compare", dash)
        self.assertIn("learning_directives", dash)


class ProfileTest(unittest.TestCase):
    def test_teeno_profile_pack(self):
        for ch in ("snap", "ramtech", "editing"):
            pack = gp.profile_pack(ch)
            self.assertLessEqual(pack["instagram"]["bio_chars"], 150)
            self.assertFalse(pack["publishing_permission"])
            self.assertTrue(pack["youtube"]["channel_keywords"])
        self.assertEqual(gp.profile_pack("editing")["name"],
                         "FrameWala")


if __name__ == "__main__":
    unittest.main()
