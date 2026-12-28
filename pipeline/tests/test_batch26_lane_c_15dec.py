"""Batch26 lane C (15 Dec 2026): weekly seed script/title + song structure.

Drafts docs/archive/2026-12/MERCURY-WEEKLY-SEED-CONTENT-15DEC.md aur
docs/archive/2026-12/MERCURY-SONG-FULL-STRUCTURE-15DEC.md asal code se verify karke:
  * Seed script/title khaali nahi, par saaf SEED PENDING placeholder —
    nakli shayari/comedy/lyrics ka daava nahi, repeat nahi,
    FrameWala final display naam.
  * Song duration default chup-chaap 60 -> 171 NAHI hota; structure
    plan sirf explicit target par, teaser alag variant, pronunciation
    aur arrange()/ace_payload_contract barkarar.
Posting locks untouched: seed/plan koi post nahi karta.
"""
import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import song_factory as sf
import weekly_queue as w

ENV = {"WEEKLY_QUEUE_ENABLED": "true"}
NOW = datetime.datetime(2026, 12, 15, 10, 0,
                        tzinfo=datetime.timezone.utc)
NEXT_WEEK = NOW + datetime.timedelta(days=7)


def plan(now=NOW):
    return w.compute_weekly_plan({"posts": [], "generation_jobs": []},
                                 ENV, now)


class WeeklySeedContentTests(unittest.TestCase):
    def test_every_seed_has_nonempty_script_and_title(self):
        jobs = plan()
        self.assertEqual(len(jobs), 4)  # Mangal: 3 video + 1 post
        for job in jobs:
            self.assertTrue(job["title"].strip(), job["id"])
            self.assertTrue(job["script"].strip(), job["id"])
            self.assertIs(job["seed_placeholder"], True, job["id"])

    def test_placeholder_honest_no_fake_content_claim(self):
        for job in plan():
            self.assertTrue(job["title"].startswith("[Seed] "), job)
            self.assertTrue(job["script"].startswith("SEED PENDING"), job)
            self.assertIn("placeholder", job["script"], job)
        sat = datetime.datetime(2026, 12, 19, 10, 0,
                                tzinfo=datetime.timezone.utc)
        song = [j for j in plan(sat) if j["kind"] == "song_master"]
        self.assertEqual(len(song), 1)
        self.assertEqual(song[0]["generation_status"], "WAITING_FOR_LYRICS")
        self.assertIn("placeholder lyrics nahi hai", song[0]["script"])
        self.assertEqual(song[0]["derivatives"],
                         ["song_teaser_ig", "song_long_yt"])

    def test_framewala_final_display_name(self):
        editing = [j for j in plan() if j["channel"] == "editing"]
        self.assertEqual(len(editing), 1)
        for job in editing:
            self.assertIn("FrameWala", job["title"])
            self.assertIn("FrameWala", job["script"])
        self.assertTrue(any("SnapBakchod" in j["title"] for j in plan()))
        self.assertTrue(any("RamTech Labs" in j["title"] for j in plan()))

    def test_no_repeat_within_or_across_weeks(self):
        titles = [j["title"] for j in plan()]
        scripts = [j["script"] for j in plan()]
        self.assertEqual(len(set(titles)), len(titles))
        self.assertEqual(len(set(scripts)), len(scripts))
        next_titles = {j["title"] for j in plan(NEXT_WEEK)}
        self.assertTrue(set(titles).isdisjoint(next_titles))

    def test_deterministic_and_idempotent_apply(self):
        self.assertEqual(plan(), plan())
        state = {"posts": [], "generation_jobs": []}
        self.assertEqual(w.apply_weekly_plan(state, ENV, NOW), 4)
        snapshot = [dict(p) for p in state["posts"]]
        self.assertEqual(w.apply_weekly_plan(state, ENV, NOW), 0)
        self.assertEqual(state["posts"], snapshot)

    def test_existing_post_not_backfilled_or_overwritten(self):
        # Purana khaali/owner post chheda nahi jata (backfill nahi hai).
        old = {"id": "owner-1", "channel": "snap", "reel_kind": "shayari",
               "requested_at": "2026-12-15", "generation_status": "done",
               "status": "done", "title": "", "script": ""}
        state = {"posts": [old], "generation_jobs": []}
        w.apply_weekly_plan(state, ENV, NOW)
        self.assertEqual(state["posts"][0]["title"], "")
        self.assertEqual(state["posts"][0]["script"], "")

    def test_seed_helper_rejects_bad_inputs(self):
        for args in [("snap", "reels", "2026-W51", 0),
                     ("editing", "shayari", "2026-W51", 0),
                     ("snap", "shayari", "2026-W51", True),
                     ("snap", "shayari", "2026-W51", -1),
                     ("snap", "shayari", "W51", 0),
                     ("snap", "shayari", "2026-W51\u202e", 0)]:
            with self.assertRaises(ValueError, msg=str(args)):
                w._seed_script_title(*args)

    def test_seed_does_not_post(self):
        for job in plan():
            self.assertNotIn("posted_at", job)
            self.assertIn(job["generation_status"],
                          ("queued", "WAITING_FOR_LYRICS"))


class SongStructurePlanTests(unittest.TestCase):
    def test_explicit_target_required_no_default(self):
        with self.assertRaises(TypeError):
            sf.song_structure_plan()
        for bad in (None, True, "165", 165.0, 9, 601):
            with self.assertRaises(ValueError, msg=repr(bad)):
                sf.song_structure_plan(bad)

    def test_full_plan_sections_sum_to_bars_near_target(self):
        p = sf.song_structure_plan(165, bpm=84, variant="full")
        self.assertEqual(p["target_duration_seconds"], 165)
        self.assertEqual(p["ace_duration_seconds"], 165)
        self.assertEqual(p["duration_source"], "explicit_target")
        self.assertIs(p["default_applied"], False)
        self.assertEqual([s["name"] for s in p["sections"]],
                         ["intro", "mukhda", "antara", "chorus",
                          "bridge", "chorus_repeat", "outro"])
        self.assertEqual(sum(s["bars"] for s in p["sections"]),
                         p["total_bars"])
        self.assertLessEqual(
            abs(p["estimated_duration_seconds"] - 165),
            p["seconds_per_bar"])
        self.assertIs(p["chorus_repeat"], True)

    def test_60_stays_60_not_silently_171(self):
        p = sf.song_structure_plan(60, bpm=84)
        self.assertEqual(p["ace_duration_seconds"], 60)
        self.assertEqual(p["estimated_duration_seconds"], 60)

    def test_teaser_alag_structure(self):
        p = sf.song_structure_plan(30, bpm=84, variant="teaser")
        self.assertEqual([s["name"] for s in p["sections"]],
                         ["mukhda", "chorus"])
        self.assertIs(p["chorus_repeat"], False)
        self.assertEqual(p["ace_duration_seconds"], 30)
        full = sf.song_structure_plan(30, bpm=84, variant="full")
        self.assertNotEqual([s["name"] for s in full["sections"]],
                            [s["name"] for s in p["sections"]])

    def test_bpm_and_variant_validation(self):
        for kwargs in ({"bpm": True}, {"bpm": 39}, {"bpm": 241},
                       {"bpm": "84"}, {"variant": "long"},
                       {"variant": None}):
            with self.assertRaises(ValueError, msg=str(kwargs)):
                sf.song_structure_plan(60, **kwargs)

    def test_tiny_target_keeps_mukhda_chorus(self):
        p = sf.song_structure_plan(10, bpm=40, variant="full")
        self.assertEqual([s["name"] for s in p["sections"]],
                         ["mukhda", "chorus"])
        self.assertEqual(sum(s["bars"] for s in p["sections"]),
                         p["total_bars"])

    def test_ace_contract_unchanged_no_auto_duration(self):
        payload = {"instrumental": False, "vocal_language": "hi",
                   "model": sf.ACE_MODEL, "bpm": 84,
                   "lyrics": "[Verse]\nline one"}
        problems = sf.ace_payload_contract(payload)
        self.assertTrue(any("duration" in x for x in problems))
        self.assertNotIn("duration", payload)  # validator mutate nahi karta
        ok = dict(payload, duration=60, chorus_repeat=False, shift=3.0)
        self.assertEqual(sf.ace_payload_contract(ok), [])
        # Draft ka chorus_repeat=2/1 invented tha: asal contract bool maangta hai.
        bad = dict(payload, duration=30, chorus_repeat=1)
        self.assertTrue(any("chorus_repeat" in x
                            for x in sf.ace_payload_contract(bad)))

    def test_plan_duration_fits_ace_contract(self):
        for target, variant in ((165, "full"), (30, "teaser")):
            p = sf.song_structure_plan(target, variant=variant)
            payload = {"instrumental": False, "vocal_language": "hi",
                       "model": sf.ACE_MODEL, "bpm": p["bpm"],
                       "duration": p["ace_duration_seconds"],
                       "lyrics": "[Verse]\nline one\n[Chorus]\nline two",
                       "chorus_repeat": p["chorus_repeat"], "shift": 3.0}
            self.assertEqual(sf.ace_payload_contract(payload), [])

    def test_arrange_and_pronunciation_barkarar(self):
        self.assertEqual(sf.arrange(["line one"]), "[Verse]\nline one")
        self.assertEqual(sf.WORD_PRONUNCIATION["shok"], "शौक")
        self.assertEqual(
            sf.LINE_PRONUNCIATION["abhi shok ke liye likhta hu"],
            "अभी शौक के लिए लिखता हूँ")
        record = sf.canonical_lyrics_record(
            ["abhi shok ke liye likhta hu"], title="Test")
        self.assertEqual(record["lines"][0]["singing_text"],
                         "अभी शौक के लिए लिखता हूँ")


if __name__ == "__main__":
    unittest.main()
