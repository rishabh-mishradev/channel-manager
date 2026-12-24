"""25 Dec loophole band — teen asal kinare, vyavhaar test.

1. approval_core duplicate placeholder: duplicate post-id par
   ledger view khaali reh jata tha, posted ke baad bhi naya roop
   allowed milta tha.
2. weekly_queue slot-din: cadence-bahar slot ghum kar galat din
   banta tha, aur pichhle din ka manual extra agle din ka
   cadence slot kha jata tha.
3. secret_scrub Bearer: chhota B / colon / quote / chhota token
   kai profile se nikal jata tha, media mein Bearer tha hi nahi.
Posting band barkarar — ye test sirf rok pakki karte hain.
"""
import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import approval_core as ac
import secret_scrub as ss
import weekly_queue as wq

ENV = {"WEEKLY_QUEUE_ENABLED": "true"}


def _post(pid, title):
    return {"id": pid, "title": title, "script": "s",
            "channel": "snap", "platform": "youtube",
            "scheduleDate": "2026-12-20", "scheduleTime": "10:00",
            "asset_sha256": "a" * 64, "destinations": []}


DEST = {"channel": "snap", "platform": "youtube"}


class DuplicatePlaceholder(unittest.TestCase):
    def test_duplicate_id_ke_teeno_roop_ruke(self):
        p1, p2, p3 = _post("1", "a"), _post("1", "b"), _post("1", "c")
        for status in ("posted", "blocked", "failed_retryable"):
            state = {"posts": [p1, p2], "postingLedger": [
                {"post_id": "1", "platform": "youtube",
                 "status": status, "attempts": 1}]}
            view = ac.publish_ledger_view(state)
            self.assertEqual(
                view["__ambiguous__:1:youtube"]["status"],
                "outcome_unknown", status)
            for cand in (p1, p2, p3):
                r = ac.duplicate_check(cand, DEST, state, ledger=view)
                self.assertEqual(r["allowed"], False, (status, cand))
                self.assertEqual(
                    r["wajah"], "duplicate ambiguous post id")

    def test_duplicate_id_ledger_khaali_bhi_ruke(self):
        p1, p2 = _post("1", "a"), _post("1", "b")
        state = {"posts": [p1, p2], "postingLedger": []}
        r = ac.duplicate_check(
            p1, DEST, state, ledger=ac.publish_ledger_view(state))
        self.assertEqual(r["allowed"], False)

    def test_orphan_ledger_entry_ruke(self):
        state = {"posts": [], "postingLedger": [
            {"post_id": "9", "platform": "youtube",
             "status": "posted", "attempts": 1}]}
        view = ac.publish_ledger_view(state)
        self.assertEqual(
            view, {"__ambiguous__:9:youtube": {
                "status": "outcome_unknown",
                "attempts": ac.MAX_ATTEMPTS, "posted_url": ""}})
        r = ac.duplicate_check(_post("9", "x"), DEST, state,
                               ledger=view)
        self.assertEqual(r["allowed"], False)

    def test_ek_jaisi_copy_ambiguous_nahi(self):
        # Cycle75 barkarar: ek jaisi duplicate copy ka pehla roop
        # ledger se faisla payega, dusri copy caller rokta hai.
        p1 = _post("1", "a")
        state = {"posts": [p1, dict(p1)], "postingLedger": []}
        r = ac.duplicate_check(
            p1, DEST, state, ledger=ac.publish_ledger_view(state))
        self.assertEqual((r["allowed"], r["wajah"]), (True, "new"))
        state["postingLedger"] = [
            {"post_id": "1", "platform": "youtube",
             "status": "posted", "attempts": 1}]
        r = ac.duplicate_check(
            p1, DEST, state, ledger=ac.publish_ledger_view(state))
        self.assertEqual(r["allowed"], False)

    def test_normal_naya_post_allowed(self):
        p1 = _post("1", "a")
        state = {"posts": [p1], "postingLedger": []}
        r = ac.duplicate_check(
            p1, DEST, state, ledger=ac.publish_ledger_view(state))
        self.assertEqual((r["allowed"], r["wajah"]), (True, "new"))


def _now(day):
    return datetime.datetime(2026, 12, day, 4, 0,
                             tzinfo=datetime.timezone.utc)


class WeeklySlotDin(unittest.TestCase):
    def test_cadence_bahar_slot_ka_din_date_se(self):
        # 2026-12-23 Budhvaar (2); slot 6/7/12/996 pehle ghum kar
        # Somvaar/Mangalvaar ban jata tha.
        for slot in (6, 7, 12, 996):
            job = wq._generate_job("editing", "reels", "2026-W52",
                                   "2026-12-23", slot)
            self.assertEqual(
                (job["scheduled_weekday"], job["scheduled_day"]),
                (2, "budhvaar"), slot)
        job = wq._generate_job("snap", "shayari", "2026-W52",
                               "2026-12-23", 3)
        self.assertEqual(job["scheduled_day"], "budhvaar")

    def test_cadence_andar_slot_ka_din_barkarar(self):
        job = wq._generate_job("editing", "reels", "2026-W51",
                               "2026-12-14", 5)
        self.assertEqual(
            (job["scheduled_weekday"], job["scheduled_day"]),
            (5, "shanivaar"))

    def test_pichhle_din_manual_extra_agle_din_na_khaye(self):
        state = {}
        wq.apply_weekly_plan(state, ENV, _now(14))  # Somvaar
        state["posts"].append({
            "id": "manual-ramtech-mon", "channel": "ramtech",
            "reel_kind": "ramtech", "generation_status": "queued",
            "requested_at": "2026-12-14", "scheduled_weekday": 0})
        plan = wq.compute_weekly_plan(state, ENV, _now(15))
        self.assertEqual(
            [(p["channel"], p["kind"]) for p in plan],
            [("snap", "comedy"), ("snap", "photo_post"),
             ("editing", "reels"), ("ramtech", "reels")])

    def test_aaj_ka_manual_aaj_ka_seed_roke(self):
        state = {"posts": [{
            "id": "manual-ramtech-tue", "channel": "ramtech",
            "reel_kind": "ramtech", "generation_status": "queued",
            "requested_at": "2026-12-15"}]}
        plan = wq.compute_weekly_plan(state, ENV, _now(15))
        self.assertEqual(
            [(p["channel"], p["kind"]) for p in plan],
            [("snap", "comedy"), ("snap", "photo_post"),
             ("editing", "reels")])


class BearerScrub(unittest.TestCase):
    FORMS = ("Bearer AbC123xYz456", "bearer AbC123xYz456",
             "BEARER AbC123xYz456", "Bearer: AbC123xYz456",
             'Bearer="AbC123xYz456"', "Bearer abc123")

    def test_har_profile_har_roop(self):
        want = {"comment": "Bearer [SCRUBBED]",
                "dry_run": "Bearer [SCRUBBED]",
                "media": "[REDACTED]",
                "chotu": "[REDACTED]",
                "remotion": "Bearer [REDACTED]",
                "manifest": "<secret-scrubbed>",
                "checklist": "<secret-scrubbed>"}
        for profile, expected in want.items():
            for form in self.FORMS:
                self.assertEqual(
                    ss.scrub(form, profile=profile), expected,
                    (profile, form))

    def test_nightly_pack_bearer(self):
        for form in self.FORMS:
            self.assertEqual(
                ss.scrub({"x": form}, [], profile="nightly_pack"),
                {"x": "[redacted]"}, form)

    def test_authorization_shape_barkarar(self):
        self.assertEqual(
            ss.scrub("Authorization: Bearer eyJhbGciOiJIUzI.tok",
                     profile="remotion"),
            "Authorization:[REDACTED] Bearer [REDACTED]")


if __name__ == "__main__":
    unittest.main()
