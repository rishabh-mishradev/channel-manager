"""Hardening tests for .github/workflows/nightly.yml (15 Dec 2026).

Reads the actual workflow file and asserts the hardening contracts:
- posting gate locked (POSTING_ENABLED=false, POSTING_NOT_BEFORE=2026-12-17)
- dispatch ref guard (main + exact proof branch only)
- artifact allowlists (media ext only, poori directory nahi)
- nightly-pack requires files (error, not warn)
- required secret preflight (SUPABASE_URL / SERVICE_ROLE)
- step-level timeout budget
- ACE step: no continue-on-error, scrubbed output
- numpy pin preflight
"""

import unittest
from pathlib import Path

try:
    import yaml
except ImportError:  # laptop par PyYAML na ho toh skip, CI mein install hota hai
    yaml = None

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "nightly.yml"


@unittest.skipIf(yaml is None, "PyYAML nahi hai")
class TestNightlyWorkflowHardening(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wf = yaml.safe_load(WORKFLOW_PATH.read_text(encoding="utf-8"))
        cls.job = cls.wf["jobs"]["trends-and-prompts"]
        cls.steps = cls.job["steps"]

    def _step_by_name(self, prefix):
        for s in self.steps:
            if s.get("name", "").startswith(prefix):
                return s
        self.fail(f"no step starts with {prefix!r}")

    # --- posting gate ---

    def test_posting_gate_locked(self):
        nightly = self._step_by_name("Nightly chakkar")
        env = nightly["env"]
        self.assertEqual(env["POSTING_ENABLED"], "false")
        self.assertEqual(env["POSTING_NOT_BEFORE"], "2026-12-17")

    def test_no_scheduled_run_manual_only(self):
        # 22 Dec 2026 Rishabh aadesh: bina uski presence koi
        # scheduled run nahi — sirf manual workflow_dispatch.
        on = self.wf.get("on", self.wf.get(True))  # yaml 1.1: on -> True
        self.assertNotIn("schedule", on)
        self.assertIn("workflow_dispatch", on)

    def test_ensure_reel_job_only_dispatch(self):
        nightly = self._step_by_name("Nightly chakkar")
        self.assertEqual(
            nightly["env"]["ENSURE_REEL_JOB"],
            "${{ github.event_name == 'workflow_dispatch' }}",
        )

    # --- ref guard ---

    def test_dispatch_ref_guard(self):
        guard = self._step_by_name("Guard")
        cond = guard.get("if", "")
        self.assertIn("github.event_name == 'workflow_dispatch'", cond)
        self.assertIn("github.ref != 'refs/heads/main'", cond)
        # A51 (24 Dec): QA branch darwaza band — purana code asal
        # state par nahi chalega, dispatch sirf main se.
        self.assertNotIn("generation-proof", cond)
        self.assertIn("exit 1", guard.get("run", ""))

    # --- preflight ---

    def test_secret_preflight(self):
        pre = self._step_by_name("Preflight — lazmi secrets")
        env = pre.get("env", {})
        self.assertIn("SUPABASE_URL", env)
        self.assertIn("SUPABASE_SERVICE_ROLE_KEY", env)
        self.assertIn("exit 1", pre.get("run", ""))

    def test_numpy_preflight(self):
        pre = self._step_by_name("Preflight — numpy")
        run = pre.get("run", "")
        self.assertIn("grep", run)
        self.assertIn("numpy==", run)

    def test_numpy_actually_pinned(self):
        # Gate tabhi sahi jab pin asal file mein ho — warna nightly band
        # (15 Dec apply shart). Version asal local env se liya gaya hai.
        req = (REPO_ROOT / "requirements-render.txt").read_text(encoding="utf-8")
        self.assertRegex(req, r"(?m)^numpy==[0-9]+\.[0-9]+\.[0-9]+")

    def test_probe_dispatch_strict_schedule_tolerant(self):
        probe = self._step_by_name("MP4 saboot")
        # 17 Dec chain-audit: main step fail ho tab bhi probe chale
        # (if: always) — schedule + failure dono par saboot mile.
        self.assertEqual(probe.get("if"), "always()")
        run = probe.get("run", "")
        # A17: ek niyam media_probe.probe_decision (dispatch sakht,
        # schedule naram wahi module mein, test_media_probe mein parkha)
        self.assertIn("probe_decision", run)
        self.assertIn("EVENT_NAME", run)

    def test_secret_names_preserved(self):
        import re
        text = WORKFLOW_PATH.read_text(encoding="utf-8")
        found = set(re.findall(r"secrets\.([A-Z0-9_]+)", text))
        expected = {
            "SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY",
            "SUPABASE_STATE_ROW_ID", "GROQ_API_KEY", "GEMINI_API_KEY",
            "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN",
            "ZHIPU_API_KEY", "KAGGLE_USERNAME", "KAGGLE_KEY",
            "PIXABAY_API_KEY", "TELEGRAM_BOT_TOKEN", "YOUTUBE_API_KEY",
            "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "YT_REFRESH_SNAP",
            "YT_REFRESH_RAMTECH", "YT_REFRESH_EDITING", "IG_TOKEN_SNAP",
            "IG_TOKEN_RAMTECH", "IG_TOKEN_EDITING", "NVIDIA_API_KEY",
            "TELEGRAM_CHAT_ID", "TG_ARCHIVE_CHAT_ID", "HF_TOKEN",
            "OPENROUTER_API_KEY",
            # 18 Dec: Pexels wire hua (key_health jad) aur IG
            # token umar jaanch ke liye META_TOKEN_ISSUED_AT.
            "PEXELS_API_KEY", "META_TOKEN_ISSUED_AT",
            # 19 Dec: Agnes photo backup route secret.
            "AGNES_API_KEY",
        }
        self.assertEqual(found, expected)
        # 17 Dec Rishabh faisla: HF Spaces backup Kaggle fail par
        # credential-gated chalega, isliye HF_TOKEN nightly mein hai.
        # 17 Dec Rishabh faisla: HF Spaces backup Kaggle fail par
        # credential-gated chalega, isliye HF_TOKEN nightly mein hai.

    # --- artifacts ---

    def test_generation_media_allowlist(self):
        gen = next(s for s in self.steps
                   if s.get("with", {}).get("name") == "generation-media")
        path = gen["with"]["path"]
        self.assertIn("output/generation/**/*.mp4", path)
        self.assertIn("output/generation/**/*.mp3", path)
        self.assertNotIn("output/generation/\n", path + "\n")

    def test_ace_song_allowlist(self):
        ace = next(s for s in self.steps
                   if s.get("with", {}).get("name") == "ace-song")
        path = ace["with"]["path"]
        self.assertIn("ace-out/**/*.mp3", path)
        # 17 Dec artifact bloat: WAV artifact band, saboot MP4+MP3+JSON
        self.assertNotIn("ace-out/**/*.wav", path)

    def test_nightly_pack_requires_files(self):
        pack = next(s for s in self.steps
                    if s.get("with", {}).get("name") == "nightly-pack")
        self.assertEqual(pack["with"].get("if-no-files-found"), "error")

    # --- timeout budget ---

    def test_job_timeout_at_least_60(self):
        self.assertGreaterEqual(self.job.get("timeout-minutes", 0), 60)

    def test_step_timeouts_explicit(self):
        nightly = self._step_by_name("Nightly chakkar")
        self.assertIn("timeout-minutes", nightly)
        # 16 Dec: Kaggle poll 2400s + ACE budget ke liye main step 70m
        # 31 Dec: run96 mein 100 min deadline par 3 jobs queued reh
        # gaye — main step 145 (job 260, step yog 251).
        self.assertLessEqual(nightly["timeout-minutes"], 150)
        ace = self._step_by_name("ACE-Step")
        self.assertIn("timeout-minutes", ace)
        probe = self._step_by_name("MP4 saboot")
        self.assertIn("timeout-minutes", probe)

    # --- ACE hardening ---

    def test_ace_no_continue_on_error(self):
        ace = self._step_by_name("ACE-Step")
        self.assertNotIn("continue-on-error", ace)

    def test_ace_output_scrubbed(self):
        # 16 Dec naya contract: asal wajah (error/route) scrub karke
        # dikhao, secret kabhi nahi. Pehle wajah hi masked thi.
        ace = self._step_by_name("ACE-Step")
        run = ace.get("run", "")
        self.assertIn("def scrub(", run)
        self.assertIn("[REDACTED]", run)
        # data wale print scrub se jayein (multi-line samet)
        self.assertIn('scrub(j.get("id"))', run)
        self.assertIn("scrub(wajah)", run)
        self.assertIn("scrub(json.dumps(seed", run)
        self.assertNotIn('print("ace status:", status)', run)


if __name__ == "__main__":
    unittest.main()
