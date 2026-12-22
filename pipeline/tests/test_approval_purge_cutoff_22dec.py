import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from approval_purge import plan_purge, run_purge  # noqa: E402

CUT = "2026-06-01T00:00:00Z"
OLD = "2026-01-01T00:00:00Z"
NEW = "2026-12-20T00:00:00Z"
URL = "https://x/storage/v1/object/public/media-temp/generation/%s.mp4"


def state():
    return {
        "posts": [
            {"id": "p1", "status": "READY", "created_at": OLD,
             "media_url": URL % "a"},
            {"id": "p2", "status": "READY", "created_at": NEW,
             "media_url": URL % "b"},
        ],
        "generation_jobs": [
            {"id": "j1", "post_id": "p1", "created_at": OLD,
             "media_url": URL % "c"},
            {"id": "j2", "post_id": "p2", "created_at": NEW,
             "media_url": URL % "d"},
        ],
    }


def ids(plan):
    return {it["id"] for _, it in plan["targets"]}


class Cutoff(unittest.TestCase):
    def test_purana_target_taaza_bacha(self):
        self.assertEqual(ids(plan_purge(state(), before=CUT)),
                         {"p1", "j1"})

    def test_missing_timestamp_bacha(self):
        s = state()
        s["posts"][0]["created_at"] = "garbage"
        s["generation_jobs"][0].pop("created_at")
        self.assertEqual(ids(plan_purge(s, before=CUT)), set())

    def test_bina_cutoff_purana_vyavhaar(self):
        self.assertEqual(ids(plan_purge(state())),
                         {"p1", "p2", "j1", "j2"})

    def test_counterpart_taaza_group_bacha(self):
        s = state()
        s["generation_jobs"][0]["created_at"] = NEW
        self.assertNotIn("p1", ids(plan_purge(s, before=CUT)))
        self.assertNotIn("j1", ids(plan_purge(s, before=CUT)))

    def test_regen_taaza_generated_at_bacha(self):
        s = state()
        s["posts"][0]["generated_at"] = NEW
        self.assertNotIn("p1", ids(plan_purge(s, before=CUT)))

    def test_dry_run_kuch_na_badle(self):
        s = state()
        before_state = copy.deepcopy(s)
        r = run_purge(s, lambda b, p: {"ok": True},
                      execute=False, before=CUT)
        self.assertTrue(r["dry_run"])
        self.assertEqual(s, before_state)
        self.assertEqual(r["approval_visible_before"], 2)

    def test_execute_sirf_purana(self):
        s = state()
        deleted = []
        r = run_purge(
            s, lambda b, p: deleted.append(p) or {"ok": True},
            execute=True, before=CUT)
        self.assertEqual(r["stripped"], 2)
        self.assertEqual(len(deleted), 2)
        self.assertEqual(r["eligible_remaining"], 0)
        self.assertEqual(r["approval_visible_after"], 1)
        self.assertNotIn("media_deleted_at", s["posts"][1])

    def test_galat_before_error(self):
        with self.assertRaises(ValueError):
            plan_purge(state(), before="not-a-date")


if __name__ == "__main__":
    unittest.main()
