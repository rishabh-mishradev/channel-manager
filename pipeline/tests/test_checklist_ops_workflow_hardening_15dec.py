"""Contract test: checklist-ops workflow hardening (15 Dec 2026, batch23).
Purani workflow/module par FAIL, hardened par PASS. Structural + asal run.
Network zero: gates band ya secret-missing dry-run raaste hi chalte hain."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "checklist-ops.yml"
CLEAN = ("SUPABASE_URL", "SUPABASE_ANON_KEY", "SUPABASE_SERVICE_ROLE_KEY",
         "SUPABASE_SERVICE_KEY", "META_TOKEN_ISSUED_AT",
         "META_TOKEN_ISSUED_AT_SNAP", "META_TOKEN_ISSUED_AT_RAMTECH",
         "META_TOKEN_ISSUED_AT_EDITING", "TELEGRAM_BOT_TOKEN",
         "TELEGRAM_CHAT_ID", "TG_ARCHIVE_CHAT_ID",
         "IG_TOKEN_SNAP", "IG_TOKEN_RAMTECH", "IG_TOKEN_EDITING",
         "META_APP_ID", "META_APP_SECRET", "GITHUB_STEP_SUMMARY",
         "CHECKLIST_REPORT_FILE")


class TestChecklistOpsWorkflowHardening(unittest.TestCase):
    def _run_ops(self, env_extra=None, report_file=None):
        env = {k: v for k, v in os.environ.items() if k not in CLEAN}
        env["CHECKLIST_ALLOW_NETWORK"] = "false"
        env["TELEGRAM_ALERTS_ENABLED"] = "false"
        if report_file is not None:
            env["CHECKLIST_REPORT_FILE"] = str(report_file)
        if env_extra:
            env.update(env_extra)
        return subprocess.run([sys.executable, "pipeline/checklist_ops.py"],
                              cwd=REPO_ROOT, env=env, capture_output=True,
                              text=True, timeout=90)

    def test_workflow_main_guard_preflight_locks(self):
        lines = [l for l in WORKFLOW.read_text(encoding="utf-8").splitlines()
                 if not l.strip().startswith("#")]
        text = "\n".join(lines)
        self.assertIn("refs/heads/main", text)
        self.assertIn("workflow_dispatch", text)
        self.assertIn("Secret preflight", text)
        self.assertIn('POSTING_ENABLED: "false"', text)
        self.assertIn('POSTING_NOT_BEFORE: "2026-12-17"', text)
        self.assertIn('TELEGRAM_ALERTS_ENABLED: "false"', text)
        self.assertIn('CHECKLIST_ALLOW_NETWORK: "false"', text)
        self.assertNotIn("SUPABASE_SERVICE_ROLE_KEY", text)
        self.assertNotIn("CHECKLIST_SUMMARY_FILE", text)  # invented env nahi
        self.assertIn("upload-artifact", text)
        self.assertIn("checklist-report.json", text)
        # preflight mandatory sirf asal istemal wale; META_APP_* lazmi nahi
        preflight = text.split("Secret preflight")[1].split(
            "Checklist ops report")[0]
        self.assertIn("IG_TOKEN_SNAP IG_TOKEN_RAMTECH IG_TOKEN_EDITING; do",
                      preflight)
        # 17 Dec: issued-date missing = warning, preflight laal nahi
        self.assertIn("::warning::META_TOKEN_ISSUED_AT", preflight)
        self.assertNotIn("META_APP_SECRET", preflight)
        self.assertIn('CHECKLIST_ALLOW_NETWORK}" == "true"', preflight)

    def test_yaml_parses(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML nahi hai")
        doc = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
        self.assertEqual(doc["name"], "checklist-ops")
        steps = doc["jobs"]["ops"]["steps"]
        report = [s for s in steps if s.get("name") == "Checklist ops report"]
        self.assertEqual(report[0]["env"]["POSTING_ENABLED"], "false")
        self.assertEqual(report[0]["env"]["POSTING_NOT_BEFORE"], "2026-12-17")

    def test_report_has_real_keys_not_subsystems(self):
        with tempfile.TemporaryDirectory() as tmp:
            rf = Path(tmp) / "report.json"
            proc = self._run_ops(report_file=rf)
            self.assertTrue(rf.exists(), proc.stderr)
            raw = rf.read_text(encoding="utf-8")
            report = json.loads(raw)
            for key in ("supabase_keepalive", "meta_refresh",
                        "morning_alert", "self_improvement", "plans"):
                self.assertIn(key, report)
            self.assertNotIn("subsystems", report)
            self.assertGreater(len(raw), 4000)  # truncate nahi

    def test_meta_refresh_missing_is_setup_warning(self):
        # 17 Dec jad: secret missing par poora checklist laal + report
        # artifact gayab. Ab warning, exit 0, report banta hai.
        proc = self._run_ops()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("meta_refresh: WARNING setup pending", proc.stdout)

    def test_meta_refresh_malformed_exits_1(self):
        proc = self._run_ops({"META_TOKEN_ISSUED_AT": "garbage-date"})
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("meta_refresh: FAIL", proc.stdout)

    def test_meta_mixed_malformed_not_setup_pending(self):
        # Ek channel sahi, ek malformed, ek missing — setup pending
        # nahi, asal fail. Mercury audit 17 Dec wala mixed case.
        sys.path.insert(0, str(REPO_ROOT / "pipeline"))
        import checklist_ops
        env = {"IG_TOKEN_SNAP": "dummy-snap-token-123456",
               "IG_TOKEN_RAMTECH": "dummy-ramtech-token-123456",
               "IG_TOKEN_EDITING": "dummy-editing-token-123456",
               "META_TOKEN_ISSUED_AT_SNAP": "2026-12-13",
               "META_TOKEN_ISSUED_AT_RAMTECH": "garbage-date"}
        st = checklist_ops.meta_refresh_status(env)
        self.assertFalse(st.get("ok"))
        self.assertFalse(st.get("setup_pending"))

    def test_disabled_show_skipped_pacing_not_exit_cause(self):
        proc = self._run_ops({"META_TOKEN_ISSUED_AT": "2026-12-13"})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("supabase_keepalive: SKIPPED", proc.stdout)
        self.assertIn("morning_alert: SKIPPED", proc.stdout)
        self.assertIn("pacing_NOT_VERIFIED=3", proc.stdout)

    def test_network_enabled_keepalive_down_exits_1(self):
        proc = self._run_ops({"META_TOKEN_ISSUED_AT": "2026-12-13",
                              "CHECKLIST_ALLOW_NETWORK": "true"})
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("supabase_keepalive", proc.stdout)

    def test_telegram_enabled_alert_not_sent_exits_1(self):
        # send_alert dry-run/fail par bhi ok/sent True bolta hai —
        # status.ok jaanch hi nakli hara rokta hai
        proc = self._run_ops({"META_TOKEN_ISSUED_AT": "2026-12-13",
                              "TELEGRAM_ALERTS_ENABLED": "true"})
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("morning_alert: FAIL", proc.stdout)

    def test_no_secret_shape_in_summary(self):
        proc = self._run_ops({"META_TOKEN_ISSUED_AT": "2026-12-13"})
        for pat in ("sk-", "bearer ", "api_key="):
            self.assertNotIn(pat, proc.stdout.lower())


if __name__ == "__main__":
    unittest.main()
