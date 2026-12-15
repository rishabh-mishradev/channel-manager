# =============================================================================
# pipeline/tests/test_realworld_owner_report_15dec.py
# Unit tests for WP-8 owner report module.
# Mercury draft 15 Dec 2026, applied same day. Import convention repo jaisa:
# pipeline/ sys.path par, bare module naam.
# Run: python3 -m unittest discover -s pipeline/tests -p 'test_realworld_owner_report_15dec.py' -v
# =============================================================================

import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from realworld_owner_report import (
    build_owner_report,
    artifact_manifest,
    mercury_final_report,
    evaluate_gates,
    compute_verdict,
    DO_NOT_TOUCH,
    POSTING_FLOOR,
)


def make_good_run() -> dict:
    return {
        "run_id": "batch16-407fa2f",
        "repo_sha": "407fa2f",
        "date_ist": "2026-12-16",
        "owner_final_ok": True,
        "publishing_permission": False,
        "posting_enabled": False,
        "manual_override": False,
        "attempts": {"publish": 0, "upload": 0, "schedule": 0, "reply": 0},
        "attempts_evidence": ["log line 1", "log line 2"],
        "touched": [],
        "fake_data": False,
        "fixture_as_output": False,
        "rights_bypass": False,
        "media": {"real": {"mp4": 5, "images": 10}, "fixture": {"mp4": 0}},
        "channels": [{"name": "YouTube", "status": "ready"}],
        "song": {"title": "Test Song", "status": "ready"},
        "competitor": {
            "unique": 3, "niche": 2, "distinct": 1,
            "deep_watch": 4, "missing": 0, "stale": 0,
        },
        "analytics": {"views": 100, "reach": 80},
        "learning_cycle": {"cycle": "11F", "summary": "ok"},
        "resources": {
            "script": {"estimated": 0, "actual": 0, "quota_verified": True},
            "voice": {"estimated": 0, "actual": 0, "quota_verified": True},
            "image": {"estimated": 0, "actual": 0, "quota_verified": True},
            "song": {"estimated": 0, "actual": 0, "quota_verified": True},
            "render": {"estimated": 0, "actual": 0, "quota_verified": True},
            "analytics": {"estimated": 0, "actual": 0, "quota_verified": True},
            "research": {"estimated": 0, "actual": 0, "quota_verified": True},
        },
        "next_day": {
            "YouTube": {
                "primary": "upload short",
                "alternatives": ["live stream", "community post"],
                "evidence": "engagement up",
                "confidence": "high",
                "owner_input": "pending",
            }
        },
        "external_side_effects": {
            "network_calls": 0, "posting": 0, "upload": 0,
            "schedule": 0, "reply": 0,
        },
        "ci_green": True,
        "blockers": [],
        "tests_safety": {"unit": 42, "integration": 7},
        "creative_branding": {"thumbnail": "done", "title": "done"},
    }


class TestOwnerReport(unittest.TestCase):

    def test_good_run_passes(self):
        run = make_good_run()
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "PASS")
        # floor is 2026-12-17, date is 2026-12-16 -> not ready yet
        self.assertFalse(report["ready_for_launch"])
        self.assertFalse(report["publishing_permission"])
        self.assertFalse(report["posting_enabled"])

    def test_partial_not_launch(self):
        run = make_good_run()
        # advisory gate fail: media counts missing fixture dict
        run["media"] = {"real": {"mp4": 5}}
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "PARTIAL")
        self.assertFalse(report["ready_for_launch"])
        self.assertNotIn("READY FOR LAUNCH", report["report_markdown"])

    def test_fixture_as_output_fails(self):
        run = make_good_run()
        run["fixture_as_output"] = True
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")
        self.assertFalse(report["ready_for_launch"])

    def test_fake_data_fails(self):
        run = make_good_run()
        run["fake_data"] = True
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_rights_bypass_fails(self):
        run = make_good_run()
        run["rights_bypass"] = True
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_posting_enabled_fails(self):
        run = make_good_run()
        run["posting_enabled"] = True
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_publishing_permission_not_false_fails(self):
        run = make_good_run()
        run["publishing_permission"] = True
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_attempts_not_verified_without_evidence(self):
        run = make_good_run()
        run["attempts_evidence"] = []
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "BLOCKED")

    def test_attempts_nonzero_fails(self):
        run = make_good_run()
        run["attempts"] = {"publish": 1, "upload": 0, "schedule": 0, "reply": 0}
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_gate_override_rejected(self):
        run = make_good_run()
        run["manual_override"] = True
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")
        self.assertFalse(report["ready_for_launch"])

    def test_do_not_touch_access_fails(self):
        run = make_good_run()
        run["touched"] = ["Madhav"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_do_not_touch_data(self):
        self.assertIn("Madhav", DO_NOT_TOUCH)
        self.assertIn("secrets", DO_NOT_TOUCH)
        self.assertIn(".env", DO_NOT_TOUCH)
        self.assertIn("GitHub Secrets", DO_NOT_TOUCH)

    def test_missing_metric_none_not_zero(self):
        run = make_good_run()
        # failed_count not present -> must render NOT_VERIFIED, not 0
        report = build_owner_report(run)
        self.assertIn("Failed: NOT_VERIFIED", report["report_markdown"])
        self.assertNotIn("Failed: 0", report["report_markdown"])

    def test_actual_zero_stays_zero(self):
        run = make_good_run()
        report = build_owner_report(run)
        self.assertIn("Publish: 0", report["report_markdown"])

    def test_views_neq_reach_note(self):
        run = make_good_run()
        report = build_owner_report(run)
        self.assertIn("views != reach", report["report_markdown"])

    def test_secret_redacted_not_stored(self):
        run = make_good_run()
        run["attempts_evidence"] = ["token="+"sk-"+"FAKEFAKEFAKEFAKE1234"]
        report = build_owner_report(run)
        self.assertNotIn("sk-"+"FAKEFAKEFAKEFAKE1234", report["report_markdown"])
        self.assertIn("[REDACTED]", report["report_markdown"])

    def test_madhav_only_as_boundary(self):
        run = make_good_run()
        report = build_owner_report(run)
        for line in report["report_markdown"].splitlines():
            if "Madhav" in line:
                self.assertIn("do-not-touch", line.lower())


class TestArtifactManifest(unittest.TestCase):

    def test_manifest_sha(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                Path("video.mp4").write_bytes(b"hello world")
                result = artifact_manifest(["video.mp4"])
                self.assertEqual(len(result["errors"]), 0)
                entry = result["manifest"][0]
                expected = hashlib.sha256(b"hello world").hexdigest()
                self.assertEqual(entry["sha256"], expected)
                self.assertEqual(entry["size"], 11)
                self.assertEqual(entry["verification"], "verified")
                self.assertEqual(entry["type"], "video/mp4")
                self.assertFalse(entry["overwrite"])
            finally:
                os.chdir(old)

    def test_manifest_traversal_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                result = artifact_manifest(["../evil.txt"])
                self.assertTrue(any("traversal" in e for e in result["errors"]))
                self.assertEqual(len(result["manifest"]), 0)
            finally:
                os.chdir(old)

    def test_manifest_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                result = artifact_manifest(["nope.mp4"])
                self.assertEqual(result["manifest"][0]["verification"], "missing")
                self.assertIsNone(result["manifest"][0]["sha256"])
            finally:
                os.chdir(old)

    def test_rollback_env_var_names_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                Path("a.mp4").write_bytes(b"data")
                result = artifact_manifest(["a.mp4"])
                rb = result["rollback_record"][0]
                self.assertIsInstance(rb["env_var_names"], list)
                for item in rb["env_var_names"]:
                    self.assertNotIn("=", item)
                self.assertEqual(
                    rb["flag_defaults"],
                    {"publishing_permission": False, "posting_enabled": False},
                )
                self.assertEqual(rb["action"], "created")
            finally:
                os.chdir(old)

    def test_duplicate_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                Path("x.mp4").write_bytes(b"data")
                result = artifact_manifest(["x.mp4", "x.mp4"])
                self.assertTrue(any("duplicate" in e for e in result["errors"]))
                self.assertEqual(len(result["manifest"]), 1)
            finally:
                os.chdir(old)


class TestMercuryFinalReport(unittest.TestCase):

    def test_mercury_final_report_pass(self):
        run = make_good_run()
        report = mercury_final_report(run)
        self.assertEqual(report["final_decision"], "PASS")
        self.assertIn("5 MP4s present", report["report_markdown"])
        self.assertIn("green ci alone != success", report["report_markdown"].lower())

    def test_mercury_final_report_fail(self):
        run = make_good_run()
        run["fake_data"] = True
        report = mercury_final_report(run)
        self.assertEqual(report["final_decision"], "FAIL")
        self.assertIn("Stop", report["smallest_next_action"])

    def test_mercury_final_report_blocked(self):
        run = make_good_run()
        run["attempts_evidence"] = []
        report = mercury_final_report(run)
        self.assertEqual(report["final_decision"], "BLOCKED")
        self.assertIn("missing evidence", report["smallest_next_action"])

    def test_mercury_green_ci_alone_not_success(self):
        run = make_good_run()
        run["fixture_as_output"] = True
        run["ci_green"] = True
        report = mercury_final_report(run)
        self.assertEqual(report["final_decision"], "FAIL")  # green CI alone != success


class TestApplyFixes15Dec(unittest.TestCase):
    """Apply-lane fixes: secret-redact, SHA audit, malformed input."""

    def test_generic_token_kv_redacted_evidence_rendered(self):
        run = make_good_run()
        run["attempts_evidence"] = ["api_key=supersecretvalue123 ok"]
        md = build_owner_report(run)["report_markdown"]
        self.assertNotIn("supersecretvalue123", md)
        self.assertIn("[REDACTED]", md)
        self.assertIn("Evidence (redacted)", md)

    def test_secret_in_free_text_field_redacted(self):
        run = make_good_run()
        run["song"] = {"title": "sk-"+"FAKEFAKEFAKEFAKE1234",
                       "status": "ready"}
        md = build_owner_report(run)["report_markdown"]
        self.assertNotIn("sk-"+"FAKEFAKEFAKEFAKE1234", md)
        self.assertIn("[REDACTED]", md)

    def test_full_repo_sha_not_redacted(self):
        run = make_good_run()
        run["repo_sha"] = "a" * 40
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("a" * 40, md)  # exact-SHA audit, hash secret nahi

    def test_bool_attempt_count_fails(self):
        run = make_good_run()
        run["attempts"] = {"publish": True, "upload": 0,
                           "schedule": 0, "reply": 0}
        self.assertEqual(build_owner_report(run)["verdict"], "FAIL")

    def test_bool_media_count_partial(self):
        run = make_good_run()
        run["media"] = {"real": {"mp4": True}, "fixture": {"mp4": 0}}
        self.assertEqual(build_owner_report(run)["verdict"], "PARTIAL")

    def test_malformed_date_type_not_verified_not_today(self):
        run = make_good_run()
        run["date_ist"] = 20261217
        report = build_owner_report(run)
        self.assertEqual(report["date_ist"], "NOT_VERIFIED")
        self.assertFalse(report["ready_for_launch"])

    def test_ready_only_floor_plus_owner_ok_permission_still_false(self):
        run = make_good_run()
        run["date_ist"] = "2026-12-17"
        report = build_owner_report(run)
        self.assertTrue(report["ready_for_launch"])
        self.assertFalse(report["publishing_permission"])
        self.assertFalse(report["posting_enabled"])
        run["owner_final_ok"] = False
        self.assertFalse(build_owner_report(run)["ready_for_launch"])

    def test_mercury_pass_next_action_never_says_publish(self):
        report = mercury_final_report(make_good_run())
        self.assertNotIn("proceed with publish",
                         report["smallest_next_action"])
        self.assertIn("publishing_permission=False",
                      report["smallest_next_action"])
        self.assertFalse(report["publishing_permission"])
        self.assertFalse(report["posting_enabled"])


if __name__ == "__main__":
    unittest.main()
