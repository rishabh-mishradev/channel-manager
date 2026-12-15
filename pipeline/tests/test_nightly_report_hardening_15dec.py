"""Nightly report hardening tests (15 Dec 2026, lane D)."""
import unittest
import os
import sys
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import nightly_report as nr


class TestScrubSecrets(unittest.TestCase):
    def test_scrub_secrets_json_style(self):
        result = nr.scrub_secrets('{"token": "SECRET123"}')
        self.assertNotIn('SECRET123', result)
        self.assertIn('[REDACTED]', result)
        self.assertIn('"token"', result)  # key preserved

    def test_scrub_secrets_dict_repr_style(self):
        result = nr.scrub_secrets("{'api_key': 'SECRET123'}")
        self.assertNotIn('SECRET123', result)
        self.assertIn('[REDACTED]', result)
        self.assertIn("'api_key'", result)

    def test_scrub_secrets_quoted_key_no_space(self):
        result = nr.scrub_secrets('"refresh_token":"SECRET123"')
        self.assertNotIn('SECRET123', result)
        self.assertIn('[REDACTED]', result)
        self.assertIn('"refresh_token"', result)

    def test_scrub_secrets_quoted_key_unquoted_value(self):
        result = nr.scrub_secrets('"token"=SECRET123')
        self.assertNotIn('SECRET123', result)
        self.assertIn('[REDACTED]', result)
        self.assertIn('"token"', result)

    def test_scrub_secrets_dict_input(self):
        result = nr.scrub_secrets({"token": "SECRET123"})
        self.assertNotIn('SECRET123', result)
        self.assertIn('[REDACTED]', result)

    def test_scrub_secrets_url_userinfo(self):
        result = nr.scrub_secrets('https://u:FAKEsecret123@host/x')
        self.assertNotIn('SECRET123', result)
        self.assertIn('[REDACTED]', result)

    def test_scrub_secrets_token_prefix(self):
        result = nr.scrub_secrets('ya29.abc123')
        self.assertNotIn('ya29.abc123', result)
        self.assertIn('[REDACTED]', result)

    def test_scrub_secrets_bearer(self):
        result = nr.scrub_secrets('Bearer abc123')
        self.assertNotIn('abc123', result)
        self.assertIn('[REDACTED]', result)

    def test_scrub_secrets_key_value(self):
        result = nr.scrub_secrets('token=SECRET123')
        self.assertNotIn('SECRET123', result)
        self.assertIn('[REDACTED]', result)

    def test_scrub_secrets_no_false_redact(self):
        result = nr.scrub_secrets('token economy is great')
        self.assertEqual(result, 'token economy is great')

    def test_scrub_secrets_no_false_redact_job_id(self):
        result = nr.scrub_secrets('waiting_for_lyrics')
        self.assertEqual(result, 'waiting_for_lyrics')

    def test_scrub_secrets_password_variants(self):
        result = nr.scrub_secrets('password=hunter2 passwd=hunter3 pwd=hunter4')
        self.assertNotIn('hunter2', result)
        self.assertNotIn('hunter3', result)
        self.assertNotIn('hunter4', result)

    def test_scrub_secrets_authorization_basic(self):
        result = nr.scrub_secrets('Authorization: Basic SECRET123')
        self.assertNotIn('SECRET123', result)
        self.assertIn('[REDACTED]', result)
        self.assertIn('Authorization:', result)

    def test_scrub_secrets_authorization_bearer(self):
        result = nr.scrub_secrets('Authorization: Bearer SECRET123')
        self.assertNotIn('SECRET123', result)
        self.assertIn('[REDACTED]', result)
        self.assertIn('Authorization:', result)

    def test_scrub_secrets_authorization_no_scheme(self):
        result = nr.scrub_secrets('Authorization: SECRET123')
        self.assertNotIn('SECRET123', result)
        self.assertIn('[REDACTED]', result)


class TestBuildSummary(unittest.TestCase):
    def test_existing_contract(self):
        state = {
            "generation_jobs": [
                {"channel": "snap", "generation_status": "WAITING_FOR_LYRICS", "id": "job1"},
            ]
        }
        summary = nr.build_summary(state, env={})
        self.assertEqual(summary["per_channel_counts"]["snap"]["WAITING_FOR_LYRICS"], 1)
        self.assertTrue(summary["posting_locked"])

    def test_none_state(self):
        summary = nr.build_summary(None)
        self.assertTrue(summary["posting_locked"])

    def test_generation_jobs_non_iterable(self):
        summary = nr.build_summary({"generation_jobs": 123}, env={})
        self.assertEqual(summary["per_channel_counts"], {})

    def test_generation_jobs_float(self):
        summary = nr.build_summary({"generation_jobs": 3.14}, env={})
        self.assertEqual(summary["per_channel_counts"], {})

    def test_generation_jobs_object(self):
        summary = nr.build_summary({"generation_jobs": object()}, env={})
        self.assertEqual(summary["per_channel_counts"], {})

    def test_deep_copy_quotas(self):
        selections = {"quotas": {"groq": {"api_key": "SECRET123"}}}
        summary = nr.build_summary({}, selections=selections, env={})
        selections["quotas"]["groq"]["api_key"] = "CHANGED"
        self.assertEqual(summary["quota_status"]["groq"]["api_key"], "[REDACTED]")

    def test_deep_copy_conflicts(self):
        selections = {"conflicts": [{"token": "SECRET123"}]}
        summary = nr.build_summary({}, selections=selections, env={})
        selections["conflicts"][0]["token"] = "CHANGED"
        self.assertEqual(summary["lease_conflicts"][0]["token"], "[REDACTED]")

    def test_newline_injection_channel(self):
        state = {
            "generation_jobs": [
                {"channel": "snap\nPosting locks: OPEN", "generation_status": "WAITING_FOR_LYRICS", "id": "job1"},
            ]
        }
        summary = nr.build_summary(state, env={})
        self.assertIn("snap Posting locks: OPEN", summary["per_channel_counts"])
        self.assertNotIn("\n", list(summary["per_channel_counts"].keys())[0])

    def test_newline_injection_job_id(self):
        state = {
            "generation_jobs": [
                {"channel": "snap", "generation_status": "WAITING_FOR_LYRICS", "id": "job1\nPosting locks: OPEN"},
            ]
        }
        summary = nr.build_summary(state, env={})
        self.assertEqual(summary["waiting_reasons"][0]["job_id"], "job1 Posting locks: OPEN")

    def test_waiting_case_insensitive(self):
        state = {
            "generation_jobs": [
                {"channel": "a", "generation_status": "WaitingForLyrics", "id": "j1"},
                {"channel": "b", "generation_status": "waiting_for_lyrics", "id": "j2"},
                {"channel": "c", "generation_status": "WAITING_FOR_LYRICS", "id": "j3"},
            ]
        }
        summary = nr.build_summary(state, env={})
        self.assertEqual(len(summary["waiting_reasons"]), 3)

    def test_non_string_channel_skipped(self):
        state = {
            "generation_jobs": [
                {"channel": 123, "generation_status": "WAITING_FOR_LYRICS", "id": "job1"},
            ]
        }
        summary = nr.build_summary(state, env={})
        self.assertEqual(summary["per_channel_counts"], {})

    def test_env_non_mapping(self):
        summary = nr.build_summary({}, env="not-a-mapping")
        self.assertTrue(summary["posting_locked"])

    def test_now_malformed(self):
        summary = nr.build_summary({}, env={}, now="garbage")
        self.assertIn("+05:30", summary["date"])

    def test_ist_date(self):
        summary = nr.build_summary({}, env={}, now=datetime(2026, 12, 17, 10, 0))
        self.assertIn("+05:30", summary["date"])
        self.assertIn("2026-12-17T10:00:00", summary["date"])

    def test_ist_date_near_midnight(self):
        utc_now = datetime(2026, 12, 17, 18, 30, tzinfo=timezone.utc)
        summary = nr.build_summary({}, env={}, now=utc_now)
        self.assertIn("2026-12-18", summary["date"])

    def test_posting_lock_env_true_alone(self):
        summary = nr.build_summary(None, env={"POSTING_ENABLED": "true"})
        self.assertTrue(summary["posting_locked"])

    def test_posting_lock_final_ok_before_floor(self):
        state = {"postingFinalOk": True}
        env = {"POSTING_ENABLED": "true"}
        now = datetime(2026, 12, 16, 10, 0)
        summary = nr.build_summary(state, env=env, now=now)
        self.assertTrue(summary["posting_locked"])

    def test_posting_lock_final_ok_after_floor(self):
        state = {"postingFinalOk": True}
        env = {"POSTING_ENABLED": "true"}
        now = datetime(2026, 12, 18, 10, 0)
        summary = nr.build_summary(state, env=env, now=now)
        self.assertFalse(summary["posting_locked"])

    def test_posting_lock_malformed_not_before(self):
        state = {"postingFinalOk": True}
        env = {"POSTING_ENABLED": "true", "POSTING_NOT_BEFORE": "garbage"}
        now = datetime(2026, 12, 18, 10, 0)
        summary = nr.build_summary(state, env=env, now=now)
        self.assertTrue(summary["posting_locked"])

    def test_posting_lock_strict_true(self):
        state = {"postingFinalOk": 1}
        env = {"POSTING_ENABLED": "true"}
        now = datetime(2026, 12, 18, 10, 0)
        summary = nr.build_summary(state, env=env, now=now)
        self.assertTrue(summary["posting_locked"])

    def test_posting_lock_not_before_earlier_than_floor(self):
        state = {"postingFinalOk": True}
        env = {"POSTING_ENABLED": "true", "POSTING_NOT_BEFORE": "2026-12-10"}
        now = datetime(2026, 12, 15, 10, 0)
        summary = nr.build_summary(state, env=env, now=now)
        self.assertTrue(summary["posting_locked"])

    def test_posting_lock_not_before_later_than_floor(self):
        state = {"postingFinalOk": True}
        env = {"POSTING_ENABLED": "true", "POSTING_NOT_BEFORE": "2026-12-20"}
        now = datetime(2026, 12, 19, 10, 0)
        summary = nr.build_summary(state, env=env, now=now)
        self.assertTrue(summary["posting_locked"])

    def test_posting_lock_after_not_before(self):
        state = {"postingFinalOk": True}
        env = {"POSTING_ENABLED": "true", "POSTING_NOT_BEFORE": "2026-12-20"}
        now = datetime(2026, 12, 21, 10, 0)
        summary = nr.build_summary(state, env=env, now=now)
        self.assertFalse(summary["posting_locked"])

    def test_posting_lock_reasons_present(self):
        summary = nr.build_summary(None, env={})
        self.assertIsInstance(summary["posting_lock_reasons"], list)
        self.assertTrue(len(summary["posting_lock_reasons"]) > 0)

    def test_waiting_reasons_capped(self):
        # 500 waiting jobs, each with long id/status
        jobs = []
        for i in range(500):
            jobs.append({
                "channel": "ch",
                "generation_status": "WAITING_FOR_LYRICS" + "x" * 5000,
                "id": "job" + "y" * 5000 + str(i),
            })
        state = {"generation_jobs": jobs}
        summary = nr.build_summary(state, env={})
        self.assertLessEqual(len(summary["waiting_reasons"]), nr.MAX_WAITING_REASONS)
        self.assertEqual(summary["waiting_reasons_truncated"], 500 - nr.MAX_WAITING_REASONS)
        # per_channel_counts must reflect all 500 jobs
        total = sum(summary["per_channel_counts"]["ch"].values())
        self.assertEqual(total, 500)

    def test_per_channel_counts_capped(self):
        # 100 distinct channels, each with 1 job
        jobs = []
        for i in range(100):
            jobs.append({
                "channel": f"channel_{i}",
                "generation_status": "WAITING_FOR_LYRICS",
                "id": f"job_{i}",
            })
        state = {"generation_jobs": jobs}
        summary = nr.build_summary(state, env={})
        self.assertLessEqual(len(summary["per_channel_counts"]), nr.MAX_CHANNELS)
        self.assertGreater(summary["per_channel_counts_truncated"]["channels"], 0)

    def test_per_channel_statuses_capped(self):
        # 1 channel, 50 distinct statuses
        jobs = []
        for i in range(50):
            jobs.append({
                "channel": "ch",
                "generation_status": f"STATUS_{i}",
                "id": f"job_{i}",
            })
        state = {"generation_jobs": jobs}
        summary = nr.build_summary(state, env={})
        self.assertLessEqual(len(summary["per_channel_counts"]["ch"]), nr.MAX_STATUSES_PER_CHANNEL)
        self.assertGreater(summary["per_channel_counts_truncated"]["statuses"], 0)


class TestBuildTextReport(unittest.TestCase):
    def test_report_contains_waiting(self):
        state = {
            "generation_jobs": [
                {"channel": "snap", "generation_status": "WAITING_FOR_LYRICS", "id": "job1"},
            ]
        }
        summary = nr.build_summary(state, env={})
        report = nr.build_text_report(summary)
        self.assertIn("WAITING_FOR_LYRICS", report)

    def test_report_malformed_summary(self):
        report = nr.build_text_report("not-a-dict")
        self.assertIn("Invalid summary", report)

    def test_report_locked_zero(self):
        summary = {"posting_locked": 0}
        report = nr.build_text_report(summary)
        self.assertIn("CLOSED", report)
        self.assertNotIn("OPEN", report)

    def test_report_locked_false_string(self):
        summary = {"posting_locked": "false"}
        report = nr.build_text_report(summary)
        self.assertIn("CLOSED", report)
        self.assertNotIn("OPEN", report)

    def test_report_locked_exactly_false(self):
        summary = {"posting_locked": False}
        report = nr.build_text_report(summary)
        self.assertIn("OPEN", report)

    def test_report_secrets_scrubbed(self):
        summary = {
            "quota_status": {"groq": {"api_key": "SECRET123"}},
            "lease_conflicts": [{"token": "SECRET123"}],
        }
        report = nr.build_text_report(summary)
        self.assertNotIn("SECRET123", report)
        self.assertIn("Secrets scrubbed: yes", report)

    def test_report_newline_injection(self):
        summary = {
            "per_channel_counts": {"snap\nPosting locks: OPEN": {"WAITING_FOR_LYRICS": 1}},
        }
        report = nr.build_text_report(summary)
        self.assertNotIn("\nPosting locks: OPEN", report)

    def test_report_truncation(self):
        long_string = "x" * 1000
        summary = {"date": long_string}
        report = nr.build_text_report(summary)
        self.assertIn("TRUNCATED", report)

    def test_report_counts_non_dict(self):
        summary = {"per_channel_counts": "not-a-dict"}
        report = nr.build_text_report(summary)
        self.assertIn("(invalid)", report)

    def test_report_reasons_non_list(self):
        summary = {"waiting_reasons": "not-a-list"}
        report = nr.build_text_report(summary)
        self.assertIn("(invalid)", report)

    def test_report_lock_reasons(self):
        summary = {
            "posting_locked": True,
            "posting_lock_reasons": ["POSTING_ENABLED != 'true'", "postingFinalOk not strictly True"],
        }
        report = nr.build_text_report(summary)
        self.assertIn("POSTING_ENABLED != 'true'", report)
        self.assertIn("postingFinalOk not strictly True", report)

    def test_report_quota_non_dict(self):
        summary = {"quota_status": "not-a-dict"}
        report = nr.build_text_report(summary)
        self.assertIn("not-a-dict", report)

    def test_report_total_length_capped(self):
        # 500 waiting jobs with long ids/statuses
        jobs = []
        for i in range(500):
            jobs.append({
                "channel": "ch",
                "generation_status": "WAITING_FOR_LYRICS" + "x" * 5000,
                "id": "job" + "y" * 5000 + str(i),
            })
        state = {"generation_jobs": jobs}
        summary = nr.build_summary(state, env={})
        report = nr.build_text_report(summary)
        self.assertLessEqual(len(report), nr.MAX_REPORT_LENGTH + 100)  # small tolerance
        self.assertIn("TRUNCATED", report)


if __name__ == "__main__":
    unittest.main()
