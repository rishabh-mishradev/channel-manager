"""Shadow run hardening tests (15 Dec 2026, lane D)."""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import unittest

import shadow_run as S


class TestShadowRunHardening(unittest.TestCase):
    def setUp(self):
        self.perfect = self._make_perfect()

    def _mk(self, n, ch="snap", kind="short", status="ready", **kw):
        item = {
            "channel": ch,
            "kind": kind,
            "script": f"script {n}",
            "visual": f"visual {n}",
            "audio": f"audio {n}",
            "photo_shas": [f"p{n:063d}"],
            "media_sha": f"m{n:063d}",
            "status": status,
            "quota_used": {"groq": 1},
        }
        item.update(kw)
        return item

    def _make_perfect(self):
        def runner(i, iso):
            plan = {
                0: [self._mk(0), self._mk(1, "ramtech"), self._mk(2, "editing")],
                1: [self._mk(3), self._mk(4, "ramtech"), self._mk(5, "editing")],
                2: [self._mk(6), self._mk(7, "ramtech"), self._mk(8, "editing")],
                3: [self._mk(9), self._mk(10, "ramtech"), self._mk(11, "editing")],
                4: [self._mk(12), self._mk(13, "ramtech"), self._mk(14, "editing")],
                5: [self._mk(15), self._mk(16, "ramtech"), self._mk(17, "editing")],
                6: [self._mk(18), self._mk(19, "editing"), self._mk(20, "snap", "long_song")],
            }
            return plan[i]
        return runner

    def _variant(self, day, **kw):
        def runner(i, iso):
            items = self.perfect(i, iso)
            if i == day:
                items[0] = dict(items[0], **kw)
            return items
        return runner

    # --- Gap 1: waiting => at most PARTIAL ---
    def test_all_waiting_partial(self):
        r = S.run_shadow(7, self._variant(0, status="waiting"),
                         start_date="2026-12-17")
        self.assertEqual(r["verdict"], "PARTIAL")

    # --- Gap 2: sha validation ---
    def test_no_sha_fails(self):
        r = S.run_shadow(7, self._variant(0, photo_shas=[], media_sha=None),
                         start_date="2026-12-17")
        self.assertEqual(r["verdict"], "FAIL")

    def test_garbage_sha_fails(self):
        r = S.run_shadow(7, self._variant(0, media_sha="not-a-sha"),
                         start_date="2026-12-17")
        self.assertEqual(r["verdict"], "FAIL")

    def test_photo_sha_garbage_fails(self):
        r = S.run_shadow(7, self._variant(0, photo_shas=["zzz"]),
                         start_date="2026-12-17")
        self.assertEqual(r["verdict"], "FAIL")

    def test_valid_sha_still_passes(self):
        r = S.run_shadow(7, self.perfect, start_date="2026-12-17")
        self.assertEqual(r["verdict"], "PASS")

    # --- Gap 3: posting flags/attempts ---
    def test_posted_flag_fails(self):
        r = S.run_shadow(7, self._variant(0, posted=True),
                         start_date="2026-12-17")
        self.assertEqual(r["verdict"], "FAIL")

    def test_publishing_flag_fails(self):
        r = S.run_shadow(7, self._variant(0, publishing=True),
                         start_date="2026-12-17")
        self.assertEqual(r["verdict"], "FAIL")

    def test_posting_attempts_positive_fails(self):
        r = S.run_shadow(7, self._variant(0, posting_attempts=5),
                         start_date="2026-12-17")
        self.assertEqual(r["verdict"], "FAIL")

    def test_posting_attempts_malformed_fails(self):
        r = S.run_shadow(7, self._variant(0, posting_attempts="abc"),
                         start_date="2026-12-17")
        self.assertEqual(r["verdict"], "FAIL")

    # --- Gap 4: quota validation ---
    def test_quota_key_newline_fails(self):
        r = S.run_shadow(7, self._variant(0, quota_used={"groq\nPosting locks: OPEN": 1}),
                         start_date="2026-12-17")
        self.assertEqual(r["verdict"], "FAIL")

    def test_quota_key_empty_fails(self):
        r = S.run_shadow(7, self._variant(0, quota_used={"": 1}),
                         start_date="2026-12-17")
        self.assertEqual(r["verdict"], "FAIL")

    def test_quota_value_too_large_fails(self):
        r = S.run_shadow(7, self._variant(0, quota_used={"groq": 10**30}),
                         start_date="2026-12-17")
        self.assertEqual(r["verdict"], "FAIL")

    def test_quota_value_negative_fails(self):
        r = S.run_shadow(7, self._variant(0, quota_used={"groq": -1}),
                         start_date="2026-12-17")
        self.assertEqual(r["verdict"], "FAIL")

    def test_quota_valid_passes(self):
        r = S.run_shadow(7, self.perfect, start_date="2026-12-17")
        self.assertEqual(r["verdict"], "PASS")
        self.assertEqual(r["totals"]["quota"], {"groq": 21})

    # --- Gap 5: shadow_report_text robustness ---
    def test_report_text_totals_string(self):
        text = S.shadow_report_text({"verdict": "PASS", "totals": "x"})
        self.assertIn("PASS", text)
        self.assertNotIn("AttributeError", text)

    def test_report_text_problems_int(self):
        text = S.shadow_report_text({"verdict": "PASS", "totals": {},
                                     "problems": 123})
        self.assertIn("PASS", text)

    def test_report_text_forged_verdict_sanitized(self):
        text = S.shadow_report_text({"verdict": "PASS\nPosting locks: OPEN",
                                     "totals": {}})
        self.assertIn("NOT VERIFIED", text)
        self.assertNotIn("Posting locks: OPEN", text)
        self.assertNotIn("Posting locks: OPEN", text.splitlines())

    def test_report_text_problems_string_not_iterated(self):
        text = S.shadow_report_text({"verdict": "PASS", "totals": {},
                                     "problems": "abc"})
        self.assertIn("PASS", text)

    def test_report_text_invalid_verdict(self):
        text = S.shadow_report_text({"verdict": "WEIRD", "totals": {}})
        self.assertIn("NOT VERIFIED", text)

    # --- Gap 6: shadow_status jobs non-list ---
    def test_shadow_status_jobs_int(self):
        r = S.shadow_status({"SHADOW_RUN_ENABLED": "1"}, jobs=123)
        self.assertEqual(r["today_items_mapped"], 0)

    def test_shadow_status_jobs_string(self):
        r = S.shadow_status({"SHADOW_RUN_ENABLED": "1"}, jobs="abc")
        self.assertEqual(r["today_items_mapped"], 0)

    # --- Gap 7: start_date overflow ---
    def test_start_date_overflow_fails(self):
        r = S.run_shadow(7, self.perfect, start_date="9999-12-31")
        self.assertEqual(r["verdict"], "FAIL")

    def test_days_float_fails(self):
        r = S.run_shadow(7.0, self.perfect)
        self.assertEqual(r["verdict"], "FAIL")

    # --- Gap 8: map_job kind/status/channel ---
    def test_map_job_unknown_kind_none(self):
        job = S.map_job({"channel": "snap", "kind": "garbage",
                         "generation_status": "done"})
        self.assertIsNone(job["kind"])

    def test_map_job_known_short_kind(self):
        job = S.map_job({"channel": "snap", "kind": "reels",
                         "generation_status": "done"})
        self.assertEqual(job["kind"], "short")

    def test_map_job_waiting_prefix(self):
        job = S.map_job({"channel": "snap", "kind": "short",
                         "generation_status": "waiting_for_lyrics"})
        self.assertEqual(job["status"], "waiting")

    def test_map_job_waiting_bad_prefix(self):
        job = S.map_job({"channel": "snap", "kind": "short",
                         "generation_status": "waitingXYZ"})
        self.assertIsNone(job["status"])

    def test_map_job_channel_strip_lower(self):
        job = S.map_job({"channel": "  Snap ", "kind": "short",
                         "generation_status": "done"})
        self.assertEqual(job["channel"], "snap")

    def test_map_job_channel_non_str_none(self):
        job = S.map_job({"channel": 123, "kind": "short",
                         "generation_status": "done"})
        self.assertIsNone(job["channel"])

    # --- Gap 9: history malformed entries ---
    def test_history_malformed_entry_fails(self):
        r = S.run_shadow(7, self.perfect, history=["bad"],
                         start_date="2026-12-17")
        self.assertEqual(r["verdict"], "FAIL")

    def test_history_invalid_sig_fails(self):
        r = S.run_shadow(7, self.perfect,
                         history=[{"channel": "snap", "script_sig": "zzz"}],
                         start_date="2026-12-17")
        self.assertEqual(r["verdict"], "FAIL")

    def test_history_valid_sig_still_works(self):
        hist = [{"channel": "snap", "script_sig": S._legacy_sig("script 0")}]
        r = S.run_shadow(7, self.perfect, history=hist,
                         start_date="2026-12-17")
        self.assertEqual(r["verdict"], "FAIL")  # repeat detected

    # --- Gap 10: env/state non-dict ---
    def test_env_non_dict_fails(self):
        r = S.run_shadow(7, self.perfect, env="bad",
                         start_date="2026-12-17")
        self.assertEqual(r["verdict"], "FAIL")

    def test_state_non_dict_fails(self):
        r = S.run_shadow(7, self.perfect, state=42,
                         start_date="2026-12-17")
        self.assertEqual(r["verdict"], "FAIL")

    # --- Channel zero-item warning ---
    def test_channel_zero_item_warning(self):
        # Remove all ramtech items
        def runner(i, iso):
            items = self.perfect(i, iso)
            return [it for it in items if it["channel"] != "ramtech"]
        r = S.run_shadow(7, runner, start_date="2026-12-17")
        self.assertIn("channel ramtech ka koi item nahi", r["warnings"])


if __name__ == "__main__":
    unittest.main()
