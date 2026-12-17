"""Din-wise seed + seen topic test (Rishabh 16 Dec 13:11 + 13:15 IST).

Jad: weekly seed hafta bhar ke job ek saath queued kar deta tha,
generation seema (snap3+editing2+ramtech2) ek raat mein 7 MP4
banati thi aur RamTech kataar mein sabse peeche kabhi banta nahi
tha. Snap par wahi purani di hui shayari repeat hoti thi.
Cadence: Som-Shukra roz kul 3, Shanivaar kul 4 (song long +
IG short derivative + RamTech + FrameWala, Snap YT short nahi),
Ravivaar sirf Snap short.
"""
import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import weekly_queue as w
import ramtech_p0 as rp

ENV = {"WEEKLY_QUEUE_ENABLED": "true"}


def now_on(day):
    # 2026-12-14 Somvaar ... 2026-12-20 Ravivaar (04 UTC = 09:30 IST)
    return datetime.datetime(2026, 12, day, 4, 0,
                             tzinfo=datetime.timezone.utc)


class TestDinWiseSeed(unittest.TestCase):
    def test_har_din_sirf_aaj_ka_slot(self):
        expected = {
            # 18 Dec post cadence: har channel hafte 2 photo_post
            # (snap Mangal/Shukra, editing Budh/Shani, ramtech Som/Guru)
            14: [("snap", "shayari"), ("editing", "reels"),
                 ("ramtech", "reels"), ("ramtech", "photo_post")],
            15: [("snap", "comedy"), ("snap", "photo_post"),
                 ("editing", "reels"), ("ramtech", "reels")],
            16: [("snap", "shayari"), ("editing", "reels"),
                 ("editing", "photo_post"), ("ramtech", "reels")],
            17: [("snap", "comedy"), ("editing", "reels"),
                 ("ramtech", "reels"), ("ramtech", "photo_post")],
            18: [("snap", "shayari"), ("snap", "photo_post"),
                 ("editing", "reels"), ("ramtech", "reels")],
            # Shanivaar: song master (long+IG short) + 2 short,
            # Snap YouTube short NAHI. Editing post bhi usi din.
            19: [("snap", "song_master"), ("editing", "reels"),
                 ("editing", "photo_post"), ("ramtech", "reels")],
            # Ravivaar: sirf Snap short.
            20: [("snap", "comedy")],
        }
        for day, want in expected.items():
            state = {}
            added = w.apply_weekly_plan(state, ENV, now_on(day))
            got = [(p["channel"], p["kind"]) for p in state["posts"]]
            self.assertEqual(got, want, day)
            self.assertEqual(added, len(want), day)
            for p in state["posts"]:
                self.assertEqual(p["scheduled_weekday"], day - 14, day)

    def test_shanivaar_song_outputs_chaar_video(self):
        state = {}
        w.apply_weekly_plan(state, ENV, now_on(19))
        song = [p for p in state["posts"]
                if p["kind"] == "song_master"][0]
        self.assertEqual(song["outputs"],
                         ["song_long_yt", "song_teaser_ig"])
        self.assertEqual(song["derivatives"],
                         ["song_teaser_ig", "song_long_yt"])
        # 3 video job = 4 video (song master se 2 output);
        # photo_post video nahi, alag ginati.
        videos = sum(len(p.get("outputs") or [1])
                     for p in state["posts"]
                     if p["kind"] != "photo_post")
        self.assertEqual(videos, 4)

    def test_poora_hafta_roz_apply_kul_hisaab(self):
        state = {}
        for day in range(14, 21):
            w.apply_weekly_plan(state, ENV, now_on(day))
        from collections import Counter
        counts = Counter((p["channel"], p["kind"])
                         for p in state["posts"])
        self.assertEqual(counts, Counter({
            ("snap", "shayari"): 3, ("snap", "comedy"): 3,
            ("snap", "song_master"): 1, ("editing", "reels"): 6,
            ("ramtech", "reels"): 6, ("snap", "photo_post"): 2,
            ("editing", "photo_post"): 2,
            ("ramtech", "photo_post"): 2}))
        topics = [p["topic"] for p in state["posts"]]
        self.assertEqual(len(set(topics)), len(topics))

    def test_idempotent_har_din(self):
        for day in range(14, 21):
            state = {}
            first = w.apply_weekly_plan(state, ENV, now_on(day))
            self.assertGreater(first, 0, day)
            self.assertEqual(
                w.apply_weekly_plan(state, ENV, now_on(day)), 0, day)
            self.assertEqual(
                w.compute_weekly_plan(state, ENV, now_on(day)), [], day)

    def test_purana_backlog_park_hota_hai(self):
        # Purane code jaisa state: hafte ke saare job queued.
        state = {"posts": []}
        for channel, kinds in w._WEEKLY_TARGETS.items():
            for kind, target in kinds.items():
                for slot in range(target):
                    state["posts"].append(w._generate_job(
                        channel, kind, "2026-W51", "2026-12-14", slot))
        # Budhvaar apply: sirf Budhvaar ke 4 queued rahenge
        # (3 reel + editing photo_post).
        w.apply_weekly_plan(state, ENV, now_on(16))
        queued = [p["id"] for p in state["posts"]
                  if p["generation_status"] == "queued"]
        self.assertEqual(sorted(queued), [
            "editing-photo_post-2026-W51-0",
            "editing-reels-2026-W51-2", "ramtech-reels-2026-W51-2",
            "snap-shayari-2026-W51-1"])
        # Guruvaar: park kiye Guruvaar wale wapas queued, Budh ke park.
        w.apply_weekly_plan(state, ENV, now_on(17))
        queued = [p["id"] for p in state["posts"]
                  if p["generation_status"] == "queued"]
        self.assertEqual(sorted(queued), [
            "editing-reels-2026-W51-3",
            "ramtech-photo_post-2026-W51-1",
            "ramtech-reels-2026-W51-3",
            "snap-comedy-2026-W51-1"])

    def test_manual_job_park_nahi_hota(self):
        state = {"posts": [{
            "id": "test-reel-20261215", "channel": "snap",
            "reel_kind": "shayari", "generation_status": "queued",
            "scheduled_weekday": 1, "requested_at": "2026-12-15"}]}
        w.apply_weekly_plan(state, ENV, now_on(16))
        self.assertEqual(state["posts"][0]["generation_status"],
                         "queued")

    def test_flag_band_state_untouched(self):
        state = {"posts": [w._generate_job(
            "ramtech", "reels", "2026-W51", "2026-12-14", 0)]}
        self.assertEqual(w.apply_weekly_plan(state, {}, now_on(16)), 0)
        self.assertEqual(state["posts"][0]["generation_status"],
                         "queued")
        self.assertNotIn("usedSeedTopics", state)

    def test_ramtech_seed_bhi_din_wise(self):
        state = {"posts": []}
        seeded = rp.weekly_seed(state, datetime.date(2026, 12, 16))
        self.assertEqual(len(seeded), 2)  # aaj ka topic x 2 platform
        self.assertEqual(
            rp.weekly_seed(state, datetime.date(2026, 12, 16)), [])
        # Ravivaar chhutti
        self.assertEqual(
            rp.weekly_seed({"posts": []},
                           datetime.date(2026, 12, 20)), [])


class TestSeenTopic(unittest.TestCase):
    def test_di_hui_shayari_kabhi_seed_nahi(self):
        for day in range(14, 21):
            plan = w.compute_weekly_plan({}, ENV, now_on(day))
            for job in plan:
                self.assertNotIn("Mohabbat ka khy kasur",
                                 job["topic"] + job["script"])

    def test_istemal_topic_dobara_nahi(self):
        state = {}
        w.apply_weekly_plan(state, ENV, now_on(14))  # Som shayari
        first_topic = [p["topic"] for p in state["posts"]
                       if p["kind"] == "shayari"][0]
        # Ledger state mein persist hua
        self.assertIn(first_topic,
                      [e["topic"] for e in state["usedSeedTopics"]])
        # Agle hafte Somvaar bhi wahi topic nahi aayega
        next_mon = datetime.datetime(2026, 12, 21, 4, 0,
                                     tzinfo=datetime.timezone.utc)
        plan = w.compute_weekly_plan(state, ENV, next_mon)
        self.assertNotIn(first_topic, [j["topic"] for j in plan])

    def test_ledger_se_seen_topic_chhoda_jata_hai(self):
        # Pool ka pehla ghumta topic ledger mein daal do, seed
        # usse alag topic layega.
        topic = w.pick_seed_topic("snap", "shayari", "2026-W51", 0)
        state = {"posts": [], "usedSeedTopics": [
            {"topic": topic, "channel": "snap", "kind": "shayari"}]}
        plan = w.compute_weekly_plan(state, ENV, now_on(14))
        shayari = [j for j in plan if j["kind"] == "shayari"][0]
        self.assertNotEqual(shayari["topic"], topic)

    def test_maujood_post_topic_bhi_seen(self):
        topic = w.pick_seed_topic("snap", "comedy", "2026-W51", 0)
        state = {"posts": [{
            "id": "purana", "channel": "snap", "reel_kind": "bakchodi",
            "topic": topic, "generation_status": "done",
            "requested_at": "2026-12-07"}]}
        plan = w.compute_weekly_plan(state, ENV, now_on(15))
        comedy = [j for j in plan if j["kind"] == "comedy"][0]
        self.assertNotEqual(comedy["topic"], topic)


class TestTestReelSeenTopic(unittest.TestCase):
    def test_test_reel_purani_shayari_nahi(self):
        import nightly_run as nr
        state = {"posts": []}
        result = nr.ensure_reel_job(state, {"ENSURE_REEL_JOB": "true"})
        self.assertTrue(result["seeded"])
        post = state["posts"][0]
        self.assertNotIn("Mohabbat ka khy kasur",
                         (post.get("script") or "")
                         + (post.get("topic") or ""))
        self.assertTrue(post["topic"].strip())
        self.assertEqual(post["source"], "workflow_dispatch test")


if __name__ == "__main__":
    unittest.main()
