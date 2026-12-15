"""Shadow day runner semantic hardening tests (15 Dec 2026)."""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import unittest
from shadow_day_runner import (
    build_day_runner, run_shadow_plan, owner_report_text,
    _parse_date, _collect, _post_item,
)

ON = {"SHADOW_RUN_ENABLED": "1"}


class ShadowDayRunnerHardening(unittest.TestCase):

    def test_fake_pass_duplicate_job_ids(self):
        # 21 jobs same id/post_id, alag content — fake PASS nahi hona chahiye
        jobs = []
        for i in range(21):
            jobs.append({
                "id": "SAME-ID",
                "post_id": "SAME-POST",
                "channel": "snap",
                "kind": "short" if i < 20 else "long_song",
                "generation_status": "queued",
                "scheduleDate": "2026-12-16",
                "script": f"s{i}",
                "visual": f"v{i}",
                "audio": f"a{i}",
            })
        r = run_shadow_plan({"generation_jobs": jobs}, env=ON, start_date="2026-12-15")
        self.assertNotEqual(r["verdict"], "PASS", r)
        self.assertTrue(any("duplicate" in w.lower() for w in r["warnings"]), r["warnings"])

    def test_duplicate_posts_dedupe(self):
        posts = [{"id": "dup", "channel": "snap", "status": "scheduled",
                  "script": f"s{i}"} for i in range(3)]
        dr = build_day_runner({"posts": posts}, "2026-12-15")
        items = [x for i in range(7) for x in dr(i, "")]
        self.assertEqual(len(items), 1, items)
        r = run_shadow_plan({"posts": posts}, env=ON, start_date="2026-12-15")
        self.assertTrue(any("duplicate" in w.lower() for w in r["warnings"]), r["warnings"])

    def test_garbage_schedule_date_excluded(self):
        jobs = [
            {"id": "g1", "channel": "snap", "kind": "short",
             "generation_status": "queued", "scheduleDate": "garbage",
             "script": "s"},
            {"id": "g2", "channel": "snap", "kind": "short",
             "generation_status": "queued", "scheduleDate": "garbage",
             "script": "s"},
        ]
        dr = build_day_runner({"generation_jobs": jobs}, "2026-12-15")
        items = [x for i in range(7) for x in dr(i, "")]
        self.assertEqual(len(items), 0, items)
        r = run_shadow_plan({"generation_jobs": jobs}, env=ON, start_date="2026-12-15")
        self.assertTrue(any("malformed" in w.lower() for w in r["warnings"]), r["warnings"])

    def test_parse_date_strict(self):
        self.assertIsNone(_parse_date("2026-12-15junk"))
        self.assertIsNone(_parse_date("2026-12-15T25:00"))
        self.assertIsNotNone(_parse_date("2026-12-15"))
        self.assertIsNotNone(_parse_date("2026-12-15T10:30"))

    def test_day_runner_date_mismatch(self):
        jobs = [{"id": "j", "channel": "snap", "kind": "short",
                 "generation_status": "queued", "scheduleDate": "2026-12-16",
                 "script": "s"}]
        dr = build_day_runner({"generation_jobs": jobs}, "2026-12-15")
        self.assertEqual(len(dr(1, "2026-12-16")), 1)
        self.assertEqual(len(dr(1, "2026-12-17")), 0)
        self.assertEqual(len(dr(1, "garbage")), 0)

    def test_deep_copy(self):
        posts = [{"id": "p", "channel": "snap", "status": "scheduled",
                  "script": "s", "photo_shas": ["sha1"]}]
        dr = build_day_runner({"posts": posts}, "2026-12-15")
        items = dr(0, "")
        self.assertEqual(len(items), 1)
        items[0]["photo_shas"].append("hacked")
        items2 = dr(0, "")
        self.assertNotIn("hacked", items2[0]["photo_shas"])

    def test_owner_report_text_sanitization(self):
        # verdict newline injection
        r = {"verdict": "PASS\nDikkat: fake", "totals": {"short": 20, "long_song": 1},
             "repeats": [], "problems": []}
        text = owner_report_text(r)
        self.assertIn("NOT VERIFIED", text)
        self.assertNotIn("Dikkat: fake", text)
        # totals bool
        r2 = {"verdict": "PASS", "totals": {"short": True, "long_song": False},
               "repeats": [], "problems": []}
        text2 = owner_report_text(r2)
        self.assertIn("Short 0/20", text2)
        # repeats string
        r3 = {"verdict": "PASS", "totals": {"short": 20, "long_song": 1},
               "repeats": "abc", "problems": []}
        text3 = owner_report_text(r3)
        self.assertIn("repeat 0", text3)

    def test_quota_used_sanitization(self):
        item = _post_item({"channel": "x", "kind": "short",
                           "quota_used": {"groq": -5, "x": True, "ok": 3}})
        self.assertEqual(item["quota_used"], {"ok": 3})
        item2 = _post_item({"channel": "x", "kind": "short",
                            "quota_used": {"a": -1, "b": True}})
        self.assertIsNone(item2["quota_used"])

    def test_start_date_garbage_warning(self):
        r = run_shadow_plan({}, env=ON, start_date="garbage")
        self.assertTrue(any("start_date malformed" in w for w in r["warnings"]), r["warnings"])

    def test_no_id_items_excluded(self):
        jobs = [{"channel": "snap", "kind": "short",
                 "generation_status": "queued", "script": f"s{i}"}
                for i in range(21)]
        r = run_shadow_plan({"generation_jobs": jobs}, env=ON, start_date="2026-12-15")
        self.assertNotEqual(r["verdict"], "PASS", r)
        self.assertTrue(any("bina id" in w for w in r["warnings"]), r["warnings"])

    def test_int_str_id_same(self):
        jobs = [
            {"id": 5, "channel": "snap", "kind": "short",
             "generation_status": "queued", "script": "s1"},
            {"id": "5", "channel": "snap", "kind": "short",
             "generation_status": "queued", "script": "s2"},
        ]
        r = run_shadow_plan({"generation_jobs": jobs}, env=ON, start_date="2026-12-15")
        self.assertTrue(any("duplicate" in w.lower() for w in r["warnings"]), r["warnings"])

    def test_bool_id_malformed(self):
        jobs = [{"id": True, "channel": "snap", "kind": "short",
                 "generation_status": "queued", "script": "s"}]
        r = run_shadow_plan({"generation_jobs": jobs}, env=ON, start_date="2026-12-15")
        self.assertTrue(any("malformed" in w.lower() for w in r["warnings"]), r["warnings"])

    def test_job_post_id_collision_job_wins(self):
        st = {
            "generation_jobs": [{"id": "j1", "post_id": "p1", "channel": "snap",
                                  "kind": "short", "generation_status": "queued",
                                  "script": "s", "visual": "v", "audio": "a"}],
            "posts": [{"id": "p1", "channel": "snap", "status": "scheduled",
                        "script": "t"}],
        }
        dr = build_day_runner(st, "2026-12-15")
        items = [x for i in range(7) for x in dr(i, "")]
        self.assertEqual(len(items), 1, items)
        self.assertEqual(items[0]["script"], "s")

    def test_collect_shape(self):
        jobs, posts, skipped, warnings = _collect({
            "generation_jobs": [
                {"id": "j1", "channel": "snap", "kind": "short",
                 "generation_status": "queued", "script": "s"},
                {"id": "j1", "channel": "snap", "kind": "short",
                 "generation_status": "queued", "script": "s2"},
                {"channel": "snap", "kind": "short",
                 "generation_status": "queued", "script": "s3"},
            ],
            "posts": [],
        })
        self.assertEqual(len(jobs), 1, jobs)
        self.assertEqual(skipped, 2)
        self.assertTrue(any("duplicate" in w.lower() for w in warnings))
        self.assertTrue(any("bina id" in w for w in warnings))




class ShadowWarningCapSummary(unittest.TestCase):
    """Apply-lane: duplicate warning cap/summary, faisla barkarar."""

    def test_20_duplicate_20_line_nahi_summary(self):
        jobs = [{"id": "SAME", "channel": "snap", "kind": "short",
                 "generation_status": "queued", "script": f"s{i}"}
                for i in range(21)]
        r = run_shadow_plan({"generation_jobs": jobs}, env=ON,
                            start_date="2026-12-15")
        dup = [w for w in r["warnings"] if "duplicate" in w.lower()]
        # 2 example + 1 summary (kul 20), 20 alag line nahi
        self.assertLessEqual(len(dup), 3, r["warnings"])
        self.assertTrue(any("kul 20" in w for w in dup), dup)
        self.assertNotEqual(r["verdict"], "PASS", r)

    def test_bina_id_bhi_summary(self):
        jobs = [{"channel": "snap", "kind": "short",
                 "generation_status": "queued", "script": f"s{i}"}
                for i in range(10)]
        _j, _p, skipped, warnings = _collect({"generation_jobs": jobs})
        self.assertEqual(skipped, 10)
        self.assertLessEqual(len(warnings), 3, warnings)
        self.assertTrue(any("kul 10" in w for w in warnings), warnings)

    def test_khaali_aur_non_scalar_id_malformed(self):
        for bad_id in ("", "   ", ["x"], {"x": 1}, 5.0):
            jobs = [{"id": bad_id, "channel": "snap", "kind": "short",
                     "generation_status": "queued", "script": "s"}]
            kept, _p, skipped, _w = _collect({"generation_jobs": jobs})
            self.assertEqual((len(kept), skipped), (0, 1), bad_id)

    def test_parse_date_basic_week_format_bhi_nahi(self):
        self.assertIsNone(_parse_date("20261215"))
        self.assertIsNone(_parse_date("2026-W51-2"))
        self.assertIsNotNone(_parse_date("2026-12-15T10:30:00Z"))

    def test_owner_problems_newline_aur_string_shape(self):
        r = {"verdict": "FAIL", "totals": {"short": 1, "long_song": 0},
             "repeats": [], "problems": ["asli\nDikkat: nakli PASS"]}
        text = owner_report_text(r)
        self.assertNotIn("\nDikkat: nakli", text)
        r2 = dict(r, problems="abc")
        self.assertNotIn("Dikkat: a", owner_report_text(r2))
if __name__ == "__main__":
    unittest.main()
