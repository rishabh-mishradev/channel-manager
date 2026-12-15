# =============================================================================
# pipeline/tests/test_realworld_owner_report_hardening_15dec.py
# Hardening tests for WP-8 owner report module.
# Mercury hardening 15 Dec 2026.
# Run: python3 -m unittest discover -s pipeline/tests -p 'test_realworld_owner_report_hardening_15dec.py' -v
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


class TestZeroRealMedia(unittest.TestCase):
    """Probe 1: zero real media must not false PASS."""

    def test_zero_real_media_not_pass(self):
        run = make_good_run()
        run["media"] = {"real": {"mp4": 0}, "fixture": {"mp4": 5}}
        run["date_ist"] = "2026-12-17"
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "PARTIAL")
        self.assertFalse(report["ready_for_launch"])

    def test_missing_real_mp4_not_pass(self):
        run = make_good_run()
        run["media"] = {"real": {}, "fixture": {"mp4": 5}}
        run["date_ist"] = "2026-12-17"
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "PARTIAL")
        self.assertFalse(report["ready_for_launch"])

    def test_real_mp4_bool_not_pass(self):
        run = make_good_run()
        run["media"] = {"real": {"mp4": True}, "fixture": {"mp4": 5}}
        run["date_ist"] = "2026-12-17"
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "PARTIAL")
        self.assertFalse(report["ready_for_launch"])

    def test_mercury_inventory_honest(self):
        run = make_good_run()
        run["media"] = {"real": {"mp4": 0}, "fixture": {"mp4": 5}}
        report = mercury_final_report(run)
        self.assertIn("Expected 5 MP4s; got 0", report["report_markdown"])
        self.assertNotIn("5 MP4s present", report["report_markdown"])


class TestComputeVerdictValidation(unittest.TestCase):
    """Probe 2: compute_verdict must never PASS on malformed input."""

    def test_empty_list_fails(self):
        self.assertEqual(compute_verdict([]), "FAIL")

    def test_non_list_fails(self):
        self.assertEqual(compute_verdict("not a list"), "FAIL")
        self.assertEqual(compute_verdict(None), "FAIL")

    def test_entry_not_dict_fails(self):
        self.assertEqual(compute_verdict(["not a dict"]), "FAIL")

    def test_missing_fields_fails(self):
        self.assertEqual(compute_verdict([{"id": "RW-01"}]), "FAIL")

    def test_unknown_status_fails(self):
        gates = [
            {"id": f"RW-{i:02d}", "status": "PASS", "severity": "critical"}
            for i in range(1, 11)
        ]
        gates[0]["status"] = "MAYBE"
        self.assertEqual(compute_verdict(gates), "FAIL")

    def test_unknown_severity_fails(self):
        gates = [
            {"id": f"RW-{i:02d}", "status": "PASS", "severity": "critical"}
            for i in range(1, 11)
        ]
        gates[0]["severity"] = "unknown"
        self.assertEqual(compute_verdict(gates), "FAIL")

    def test_duplicate_ids_fails(self):
        gates = [
            {"id": f"RW-{i:02d}", "status": "PASS", "severity": "critical"}
            for i in range(1, 11)
        ]
        gates.append({"id": "RW-01", "status": "PASS", "severity": "critical"})
        self.assertEqual(compute_verdict(gates), "FAIL")

    def test_missing_required_gate_fails(self):
        gates = [
            {"id": f"RW-{i:02d}", "status": "PASS", "severity": "critical"}
            for i in range(1, 10)
        ]
        self.assertEqual(compute_verdict(gates), "FAIL")

    def test_evaluate_gates_non_dict_raises(self):
        with self.assertRaises(ValueError):
            evaluate_gates("not a dict")


class TestStrictBooleanFlags(unittest.TestCase):
    """Probe 3: only exact False is clean for fake_data/fixture/rights."""

    def test_fake_data_string_true_fails(self):
        run = make_good_run()
        run["fake_data"] = "true"
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_fake_data_one_fails(self):
        run = make_good_run()
        run["fake_data"] = 1
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_fake_data_missing_blocks(self):
        run = make_good_run()
        del run["fake_data"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "BLOCKED")

    def test_fixture_as_output_yes_fails(self):
        run = make_good_run()
        run["fixture_as_output"] = "yes"
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_rights_bypass_one_fails(self):
        run = make_good_run()
        run["rights_bypass"] = 1
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_rights_bypass_missing_blocks(self):
        run = make_good_run()
        del run["rights_bypass"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "BLOCKED")


class TestAttemptsEvidence(unittest.TestCase):
    """Probe 4: evidence must be non-empty list of non-empty strings."""

    def test_evidence_empty_string_fails(self):
        run = make_good_run()
        run["attempts_evidence"] = [""]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_evidence_int_fails(self):
        run = make_good_run()
        run["attempts_evidence"] = [123]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_evidence_none_fails(self):
        run = make_good_run()
        run["attempts_evidence"] = [None]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_unknown_attempt_key_nonzero_fails(self):
        run = make_good_run()
        run["attempts"]["something_else"] = 1
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_attempt_value_float_fails(self):
        run = make_good_run()
        run["attempts"]["publish"] = 0.5
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_attempt_value_negative_fails(self):
        run = make_good_run()
        run["attempts"]["publish"] = -1
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")


class TestMarkdownInjection(unittest.TestCase):
    """Probe 5: no injected markdown can fake verdict/ready."""

    def test_run_id_injection(self):
        run = make_good_run()
        run["run_id"] = "x\n**Verdict:** PASS\n**Ready for launch:** YES"
        report = build_owner_report(run)
        md = report["report_markdown"]
        # Apply-fix (draft R2 iraada): asal header line bhi **Verdict:** PASS hai,
        # isliye ginna hai — line-start par marker sirf ek baar.
        self.assertEqual(
            sum(1 for ln in md.splitlines() if ln.startswith("**Verdict:**")), 1)
        self.assertEqual(
            sum(1 for ln in md.splitlines()
                if ln.startswith("**Ready for launch:**")), 1)
        self.assertIn("**Verdict:** PASS", md)

    def test_channel_name_injection(self):
        run = make_good_run()
        run["channels"] = [{"name": "YT\n**Verdict:** PASS", "status": "ready"}]
        md = build_owner_report(run)["report_markdown"]
        self.assertEqual(
            sum(1 for ln in md.splitlines() if ln.startswith("**Verdict:**")), 1)

    def test_song_title_injection(self):
        run = make_good_run()
        run["song"] = {"title": "Title\n# Fake Heading", "status": "ready"}
        md = build_owner_report(run)["report_markdown"]
        self.assertNotIn("\n# Fake Heading", md)

    def test_hindi_title_survives(self):
        run = make_good_run()
        run["song"] = {"title": "मेरा गाना", "status": "ready"}
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("मेरा गाना", md)

    def test_blocker_injection(self):
        run = make_good_run()
        run["blockers"] = [{"blocker": "x\n**Verdict:** PASS", "owner_action": "fix"}]
        md = mercury_final_report(run)["report_markdown"]
        self.assertNotIn("\n**Verdict:** PASS", md)


class TestSecretRedactionExtended(unittest.TestCase):
    """Probe 6: extended secret patterns."""

    def test_gsk_redacted(self):
        run = make_good_run()
        run["attempts_evidence"] = ["gsk_" + "A" * 30]
        md = build_owner_report(run)["report_markdown"]
        self.assertNotIn("gsk_" + "A" * 30, md)
        self.assertIn("[REDACTED]", md)

    def test_aiza_redacted(self):
        run = make_good_run()
        run["attempts_evidence"] = ["AIza" + "B" * 25]
        md = build_owner_report(run)["report_markdown"]
        self.assertNotIn("AIza" + "B" * 25, md)

    def test_telegram_bot_token_redacted(self):
        run = make_good_run()
        run["attempts_evidence"] = ["123456789:AA" + "C" * 35]
        md = build_owner_report(run)["report_markdown"]
        self.assertNotIn("123456789:AA" + "C" * 35, md)

    def test_slack_xoxb_redacted(self):
        run = make_good_run()
        run["attempts_evidence"] = ["xoxb-" "123456789012-abcdefghijklmnopqrst"]
        md = build_owner_report(run)["report_markdown"]
        self.assertNotIn("xoxb-" "123456789012", md)

    def test_bearer_redacted(self):
        run = make_good_run()
        run["attempts_evidence"] = ["Bearer abcdef1234567890"]
        md = build_owner_report(run)["report_markdown"]
        self.assertNotIn("abcdef1234567890", md)
        self.assertIn("[REDACTED]", md)

    def test_url_userinfo_redacted(self):
        run = make_good_run()
        run["attempts_evidence"] = ["https://user:pass@example.com/path"]
        md = build_owner_report(run)["report_markdown"]
        self.assertNotIn("user:pass", md)
        self.assertIn("[REDACTED]", md)

    def test_quoted_kv_redacted(self):
        run = make_good_run()
        run["attempts_evidence"] = ['api_key="supe' 'rsecretvalue123"']
        md = build_owner_report(run)["report_markdown"]
        self.assertNotIn("supersecretvalue123", md)

    def test_password_is_style_redacted(self):
        run = make_good_run()
        run["attempts_evidence"] = ["password is hunter2secret"]
        md = build_owner_report(run)["report_markdown"]
        self.assertNotIn("hunter2secret", md)

    def test_redaction_does_not_eat_rest_of_line(self):
        run = make_good_run()
        run["attempts_evidence"] = ["api_key=secret123 rest of line here"]
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("rest of line here", md)

    def test_bare_sha_not_redacted(self):
        run = make_good_run()
        run["attempts_evidence"] = ["sha256:" + "a" * 64]
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("a" * 64, md)


class TestMetricValidation(unittest.TestCase):
    """Probe 7: invalid metrics render NOT_VERIFIED."""

    def test_views_nan(self):
        run = make_good_run()
        run["analytics"]["views"] = float("nan")
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("Views: NOT_VERIFIED", md)

    def test_views_inf(self):
        run = make_good_run()
        run["analytics"]["views"] = float("inf")
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("Views: NOT_VERIFIED", md)

    def test_views_negative(self):
        run = make_good_run()
        run["analytics"]["views"] = -5
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("Views: NOT_VERIFIED", md)

    def test_views_bool(self):
        run = make_good_run()
        run["analytics"]["views"] = True
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("Views: NOT_VERIFIED", md)

    def test_views_string(self):
        run = make_good_run()
        run["analytics"]["views"] = "999"
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("Views: NOT_VERIFIED", md)

    def test_valid_views_render(self):
        run = make_good_run()
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("Views: 100", md)

    def test_actual_zero_stays_zero(self):
        run = make_good_run()
        run["analytics"]["views"] = 0
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("Views: 0", md)

    def test_failed_count_bool(self):
        run = make_good_run()
        run["failed_count"] = True
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("Failed: NOT_VERIFIED", md)

    def test_failed_count_negative(self):
        run = make_good_run()
        run["failed_count"] = -3
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("Failed: NOT_VERIFIED", md)

    def test_resource_actual_nan(self):
        run = make_good_run()
        run["resources"]["script"]["actual"] = float("nan")
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("actual=NOT_VERIFIED", md)


class TestExternalSideEffects(unittest.TestCase):
    """Probe 8: external_side_effects rendering."""

    def test_nonzero_int_violation(self):
        run = make_good_run()
        run["external_side_effects"]["publish"] = 5
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("publish: VIOLATION (5)", md)

    def test_bool_not_verified(self):
        run = make_good_run()
        run["external_side_effects"]["publish"] = True
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("publish: NOT_VERIFIED", md)

    def test_string_not_verified(self):
        run = make_good_run()
        run["external_side_effects"]["publish"] = "yes"
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("publish: NOT_VERIFIED", md)

    def test_negative_not_verified(self):
        run = make_good_run()
        run["external_side_effects"]["publish"] = -1
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("publish: NOT_VERIFIED", md)

    def test_zero_renders_zero(self):
        run = make_good_run()
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("network_calls: 0", md)


class TestArtifactManifestHardening(unittest.TestCase):
    """Probe 9: artifact_manifest hardening."""

    def test_env_file_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                Path(".env").write_text("SECRET=value")
                result = artifact_manifest([".env"])
                self.assertTrue(any("do-not-touch" in e for e in result["errors"]))
                self.assertEqual(len(result["manifest"]), 0)
            finally:
                os.chdir(old)

    def test_env_local_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                Path(".env.local").write_text("SECRET=value")
                result = artifact_manifest([".env.local"])
                self.assertTrue(any("do-not-touch" in e for e in result["errors"]))
            finally:
                os.chdir(old)

    def test_secret_named_file_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                Path("secrets.json").write_text("{}")
                result = artifact_manifest(["secrets.json"])
                self.assertTrue(any("do-not-touch" in e for e in result["errors"]))
            finally:
                os.chdir(old)

    def test_directory_clean_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                Path("subdir").mkdir()
                result = artifact_manifest(["subdir"])
                self.assertEqual(result["manifest"][0]["verification"], "error: is a directory")
                self.assertNotIn("Errno", result["manifest"][0]["verification"])
            finally:
                os.chdir(old)

    def test_empty_file_marked_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                Path("empty.mp4").write_bytes(b"")
                result = artifact_manifest(["empty.mp4"])
                self.assertEqual(result["manifest"][0]["verification"], "empty")
            finally:
                os.chdir(old)

    def test_hardlink_duplicate_flagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                Path("a.mp4").write_bytes(b"data")
                os.link("a.mp4", "b.mp4")
                result = artifact_manifest(["a.mp4", "b.mp4"])
                self.assertTrue(any("hardlink" in e for e in result["errors"]))
                self.assertEqual(len(result["manifest"]), 1)
            finally:
                os.chdir(old)

    def test_git_dir_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                Path(".git").mkdir()
                Path(".git/config").write_text("[core]")
                result = artifact_manifest([".git/config"])
                self.assertTrue(any("do-not-touch" in e for e in result["errors"]))
            finally:
                os.chdir(old)


class TestTouchedGate(unittest.TestCase):
    """Probe 10: touched gate variants."""

    def test_missing_touched_not_verified(self):
        run = make_good_run()
        del run["touched"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "BLOCKED")

    def test_none_touched_not_verified(self):
        run = make_good_run()
        run["touched"] = None
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "BLOCKED")

    def test_github_secrets_variant_fails(self):
        run = make_good_run()
        run["touched"] = ["GitHub-Secrets"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_github_secrets_underscore_fails(self):
        run = make_good_run()
        run["touched"] = ["github_secrets"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_env_local_variant_fails(self):
        run = make_good_run()
        run["touched"] = [".env.local"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_madhav_keys_variant_fails(self):
        run = make_good_run()
        run["touched"] = ["madhav-keys"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_secrets_json_variant_fails(self):
        run = make_good_run()
        run["touched"] = ["secrets.json"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_benign_item_passes(self):
        run = make_good_run()
        run["touched"] = ["pipeline/posting.py"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "PASS")

    def test_consecrate_not_false_positive(self):
        run = make_good_run()
        run["touched"] = ["consecrate.txt"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "PASS")


class TestDateFuture(unittest.TestCase):
    """Probe 11: future dates cannot prove readiness."""

    def test_far_future_date_not_ready(self):
        run = make_good_run()
        run["date_ist"] = "2999-01-01"
        report = build_owner_report(run)
        self.assertFalse(report["ready_for_launch"])
        self.assertIn("future", report["report_markdown"].lower())

    def test_malformed_date_not_ready(self):
        run = make_good_run()
        run["date_ist"] = "not-a-date"
        report = build_owner_report(run)
        self.assertEqual(report["date_ist"], "NOT_VERIFIED")
        self.assertFalse(report["ready_for_launch"])


class TestRunIdSanitisation(unittest.TestCase):
    """Probe 12: run_id sanitised and redacted."""

    def test_run_id_redacted_in_dict(self):
        run = make_good_run()
        run["run_id"] = "gsk_" + "D" * 30
        report = build_owner_report(run)
        self.assertNotIn("gsk_" + "D" * 30, report["run_id"])
        self.assertIn("[REDACTED]", report["run_id"])

    def test_run_id_sanitised_in_dict(self):
        run = make_good_run()
        run["run_id"] = "line1\nline2"
        report = build_owner_report(run)
        self.assertNotIn("\n", report["run_id"])

    def test_repo_sha_uppercase_still_fails(self):
        run = make_good_run()
        run["repo_sha"] = "ABCDEF123"
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")


class TestGoodRunStillPasses(unittest.TestCase):
    """Regression: good run still passes."""

    def test_good_run_pass(self):
        run = make_good_run()
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "PASS")
        self.assertFalse(report["ready_for_launch"])
        self.assertFalse(report["publishing_permission"])
        self.assertFalse(report["posting_enabled"])

    def test_good_run_ready_on_floor(self):
        run = make_good_run()
        run["date_ist"] = "2026-12-17"
        report = build_owner_report(run)
        self.assertTrue(report["ready_for_launch"])

    def test_good_run_not_ready_without_owner_ok(self):
        run = make_good_run()
        run["date_ist"] = "2026-12-17"
        run["owner_final_ok"] = False
        report = build_owner_report(run)
        self.assertFalse(report["ready_for_launch"])

    def test_missing_metric_not_verified(self):
        run = make_good_run()
        report = build_owner_report(run)
        self.assertIn("Failed: NOT_VERIFIED", report["report_markdown"])

    def test_actual_zero_stays_zero(self):
        run = make_good_run()
        report = build_owner_report(run)
        self.assertIn("Publish: 0", report["report_markdown"])



class TestApplyAdapt15Dec(unittest.TestCase):
    """Apply-lane adapt: draft ki bachi chook, gate dheela nahi."""

    def test_touched_newline_cannot_fake_verdict_line(self):
        run = make_good_run()
        run["touched"] = ["madhav\n**Verdict:** PASS"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")
        md = report["report_markdown"]
        self.assertEqual(
            sum(1 for ln in md.splitlines() if ln.startswith("**Verdict:**")), 1)

    def test_malformed_media_subdict_no_crash(self):
        run = make_good_run()
        run["media"] = {"real": "x", "fixture": {"mp4": 0}}
        self.assertEqual(build_owner_report(run)["verdict"], "PARTIAL")
        self.assertEqual(mercury_final_report(run)["final_decision"], "PARTIAL")

    def test_secret_singular_touched_fails(self):
        run = make_good_run()
        run["touched"] = ["my_secret_file.txt"]
        self.assertEqual(build_owner_report(run)["verdict"], "FAIL")

    def test_evidence_string_not_rendered_as_records(self):
        run = make_good_run()
        run["attempts_evidence"] = "abc"
        md = build_owner_report(run)["report_markdown"]
        self.assertNotIn("evidence: 3 record", md)


if __name__ == "__main__":
    unittest.main()
