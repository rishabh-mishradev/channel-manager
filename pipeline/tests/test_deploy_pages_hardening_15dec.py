"""Contract test: deploy-pages.yml hardening (15 Dec 2026, batch23).
Purane workflow par FAIL, hardened par PASS. Structural, sakht check —
substring-only kamzor check nahi. Network/deploy bilkul nahi."""
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "deploy-pages.yml"
TEXT = WORKFLOW.read_text(encoding="utf-8")
# comment hata kar asal structure
CODE = "\n".join(l for l in TEXT.splitlines()
                 if not l.strip().startswith("#"))


class TestDeployPagesHardening(unittest.TestCase):
    def test_dispatch_main_guard(self):
        self.assertIn("if: github.event_name == 'workflow_dispatch'", CODE)
        self.assertIn('"$GITHUB_REF" != "refs/heads/main"', CODE)

    def test_push_paths_workflow_and_mirrors(self):
        for p in ('".github/workflows/deploy-pages.yml"', '"icon.svg"',
                  '"manifest.webmanifest"', '"icons/**"'):
            self.assertIn(p, CODE)

    def test_parity_covers_all_deploy_files(self):
        m = re.search(r"for f in ([^;]+); do\s*\n\s*test -f \"\$f\"", CODE)
        self.assertIsNotNone(m, "parity loop nahi mila")
        parity = m.group(1).split()
        deploy_files = sorted(
            p.relative_to(REPO_ROOT / "deploy").as_posix()
            for p in (REPO_ROOT / "deploy").rglob("*") if p.is_file())
        self.assertEqual(sorted(parity), deploy_files)
        for f in deploy_files:  # asal parity abhi bhi sahi hai
            self.assertEqual((REPO_ROOT / f).read_bytes(),
                             (REPO_ROOT / "deploy" / f).read_bytes(), f)

    def test_allowlist_exact_no_wildcard_icons(self):
        self.assertIn("deploy/ allowlist jaanch", CODE)
        self.assertIn("anjaani file", CODE)
        self.assertNotIn("icons/*)", CODE)  # icons/ ke andar stray na ghuse
        for icon in ("apple-touch-icon.png", "favicon-32.png",
                     "icon-192.png", "icon-512.png",
                     "icon-maskable-512.png"):
            self.assertIn(f"icons/{icon}", CODE)
        self.assertIn("find deploy -type l", CODE)  # symlink rok

    def test_js_syntax_and_secret_scan_patterns(self):
        for f in ("app.js", "boot.js", "sw.js",
                  "deploy/app.js", "deploy/boot.js", "deploy/sw.js"):
            self.assertIn(f"node --check {f}", CODE)
        # kamzor purana pattern nahi — asal provider shape sab
        for pat in ("gsk_", "AIza", "github_pat_", "nvapi-",
                    "[0-9]{8,}:[A-Za-z0-9_-]{30,}", "PRIVATE KEY"):
            self.assertIn(pat, CODE)

    def test_token_preflight_and_curl_timeout(self):
        self.assertIn("whitespace-only", CODE)
        self.assertIn("^[0-9a-fA-F]{32}$", CODE)
        self.assertGreaterEqual(CODE.count("--max-time 30"), 4)
        self.assertIn("head -c 200", CODE)
        self.assertNotIn("head -c 400", CODE)

    def test_wrangler_no_invented_pin(self):
        self.assertIn("wrangler@4 --version", CODE)
        self.assertIn("wrangler@4 pages deploy deploy", CODE)
        self.assertNotRegex(CODE, r"wrangler@\d+\.\d+\.\d+")

    def test_live_hash_no_headers_strict_csp_via_response(self):
        # _headers strict live loop mein NAHI (Pages serve nahi karta)
        self.assertIn("for f in app.js boot.js styles.css sw.js; do", CODE)
        self.assertNotIn("styles.css sw.js _headers; do", CODE)
        self.assertIn("^content-security-policy:", CODE)
        self.assertIn("x-content-type-options", CODE)
        self.assertIn("::warning::Live index.html", CODE)

    def test_secret_names_unchanged(self):
        names = set(re.findall(r"secrets\.([A-Z_]+)", CODE))
        self.assertEqual(names, {"CLOUDFLARE_API_TOKEN",
                                 "CLOUDFLARE_ACCOUNT_ID"})

    def test_yaml_parses(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML nahi hai")
        doc = yaml.safe_load(TEXT)
        self.assertEqual(doc["name"], "deploy-channel-manager")
        self.assertEqual(doc["permissions"], {"contents": "read"})


if __name__ == "__main__":
    unittest.main()
