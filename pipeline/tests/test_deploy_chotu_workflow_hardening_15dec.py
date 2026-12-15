# pipeline/tests/test_deploy_chotu_workflow_hardening_15dec.py
#!/usr/bin/env python3
"""
Offline test for hardened deploy-chotu-worker workflow.

Verifies that .github/workflows/deploy-chotu-worker.yml meets the hardening
contract. Pure Python stdlib only — no PyYAML, no network.

Run from anywhere:
    python3 pipeline/tests/test_deploy_chotu_workflow_hardening_15dec.py
"""

import pathlib
import re
import sys
import tomllib

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOW_PATH = REPO_ROOT / ".github/workflows/deploy-chotu-worker.yml"
WRANGLER_PATH = REPO_ROOT / "worker/wrangler.toml"

ALLOWED_SECRETS = frozenset({
    "CLOUDFLARE_API_TOKEN",
    "CLOUDFLARE_ACCOUNT_ID",
    "NVIDIA_API_KEY",
    "GROQ_API_KEY",
    "GEMINI_API_KEY",
    "SUPABASE_URL",
    "SUPABASE_ANON_KEY",
    "CHOTU_OWNER_EMAIL",
})

CLOUDFLARE_SECRETS = frozenset({
    "CLOUDFLARE_API_TOKEN",
    "CLOUDFLARE_ACCOUNT_ID",
})

REQUIRED_PREFLIGHT_VARS = (
    "CLOUDFLARE_API_TOKEN",
    "CLOUDFLARE_ACCOUNT_ID",
    "CHOTU_OWNER_EMAIL",
    "SUPABASE_URL",
    "SUPABASE_ANON_KEY",
)

PROVIDER_VARS = (
    "NVIDIA_API_KEY",
    "GROQ_API_KEY",
    "GEMINI_API_KEY",
)


def read_workflow() -> str:
    assert WORKFLOW_PATH.is_file(), f"Workflow not found: {WORKFLOW_PATH}"
    return WORKFLOW_PATH.read_text(encoding="utf-8")


def check_name_and_triggers(text: str) -> None:
    assert "name: deploy-chotu-worker" in text, "Workflow name missing"
    assert "push:" in text, "Push trigger missing"
    assert "branches:" in text, "Branches missing"
    assert "- main" in text, "Main branch missing"
    assert "paths:" in text, "Paths filter missing"
    assert "worker/**" in text, "worker/** path filter missing"
    assert ".github/workflows/deploy-chotu-worker.yml" in text, "Workflow path filter missing"
    assert "workflow_dispatch:" in text, "workflow_dispatch missing"


def check_permissions_concurrency(text: str) -> None:
    assert "permissions:" in text, "Permissions missing"
    assert "contents: read" in text, "contents: read missing"
    assert "concurrency:" in text, "Concurrency missing"
    assert "group: deploy-chotu-worker" in text, "Concurrency group wrong"
    assert "cancel-in-progress: false" in text, "cancel-in-progress must be false"


def check_job_settings(text: str) -> None:
    assert "runs-on: ubuntu-latest" in text, "runs-on wrong"
    assert "timeout-minutes: 15" in text, "timeout-minutes wrong"
    assert "if: github.ref == 'refs/heads/main'" in text, "Main branch guard missing"


def check_no_job_level_env(text: str) -> None:
    jobs_idx = text.index("jobs:")
    deploy_idx = text.index("deploy:", jobs_idx)
    steps_idx = text.index("steps:", deploy_idx)
    segment = text[deploy_idx:steps_idx]
    assert "env:" not in segment, "Job-level env found"


def check_checkout(text: str) -> None:
    assert "actions/checkout@v5" in text, "checkout@v4 missing"
    assert "persist-credentials: false" in text, "persist-credentials must be false"


def check_secret_expressions(text: str) -> None:
    found = set(re.findall(r'\$\{\{\s*secrets\.([A-Z0-9_]+)\s*\}\}', text))
    assert found == set(ALLOWED_SECRETS), (
        f"Secret names mismatch: found={sorted(found)}, "
        f"expected={sorted(ALLOWED_SECRETS)}"
    )


def check_all_expressions_are_secrets(text: str) -> None:
    expressions = re.findall(r'\$\{\{[^}]+\}\}', text)
    for expr in expressions:
        assert re.match(r'^\$\{\{\s*secrets\.[A-Z0-9_]+\s*\}\}$', expr), \
            f"Non-secret expression found: {expr}"


def check_env_values_are_expressions(text: str) -> None:
    for line in text.splitlines():
        m = re.match(r'^\s+([A-Z][A-Z0-9_]*):\s*(.*)$', line)
        if m and m.group(1) in ALLOWED_SECRETS:
            value = m.group(2).strip()
            assert re.fullmatch(r'\$\{\{\s*secrets\.[A-Z0-9_]+\s*\}\}', value), \
                f"Env value not a GitHub secret expression: {m.group(1)}"

def check_preflight_step(text: str) -> None:
    assert "Preflight secrets" in text, "Preflight step missing"

    start = text.index("Preflight secrets")
    end = text.index("Validate wrangler config")
    preflight = text[start:end]

    for var in REQUIRED_PREFLIGHT_VARS:
        assert var in preflight, f"Missing {var} in preflight checks"
    assert "[[:space:]]" in preflight, "Whitespace check missing"
    assert "is empty" in preflight, "Empty check missing"

    for var in PROVIDER_VARS:
        assert var in preflight, f"Missing {var} in preflight provider checks"
    assert "provider_count" in preflight, "Provider count logic missing"
    assert "At least one provider" in preflight, "Provider minimum check missing"

    assert "CHOTU_OWNER_EMAIL" in preflight, "Owner email check missing"
    assert "^[^@[:space:]]+@[^@[:space:]]+" in preflight, "Email regex missing"

    assert "https://*" in preflight, "Supabase https check missing"
    assert "origin" in preflight, "Supabase origin check missing"
    assert "url_host" in preflight, "Supabase host handling missing"

    assert 'echo "$' not in preflight, "Secret value echoed in preflight"
    assert "print(" not in preflight, "Secret value printed in preflight"


def check_validation_steps(text: str) -> None:
    assert "Validate wrangler config" in text, "Wrangler validation step missing"
    assert "tomllib" in text, "tomllib not used"
    assert "channel-manager-chotu" in text, "Worker name check missing"
    assert "chotu-worker.js" in text, "Main file check missing"
    assert "2026-12-15" in text, "Compatibility date check missing"
    assert "workers_dev" in text, "workers_dev check missing"
    assert "node --check worker/chotu-worker.js" in text, "Node syntax check missing"
    assert "node --test tests/chotu-worker-hardening-15dec.test.mjs" in text, "Node tests missing"
    # Deploy-surface scan (15 Dec apply): poora-repo scan 3 purane draft
    # docs ki nakli shape par fail hai, isliye scope worker+workflows hai
    # aur wajah workflow header mein likhi hai — gate chup-chaap dheela nahi.
    assert "python3 tools/secret_scan.py --root worker" in text, "Worker secret scan missing"
    assert "python3 tools/secret_scan.py --root .github/workflows" in text, "Workflow secret scan missing"


def check_validation_steps_no_env(text: str) -> None:
    start = text.index("Validate wrangler config")
    # 16 Dec fix: deploy step secrets se pehle hai; validation segment
    # deploy step par khatm hota hai (deploy/secrets dono ke paas env hai).
    end = text.index("- name: Deploy worker")
    segment = text[start:end]
    assert "env:" not in segment, "Validation steps must not have env"


def check_order(text: str) -> None:
    # 16 Dec fix: pehle deploy, phir secrets. `wrangler secret put`
    # us Worker par fail hota hai jo abhi bana hi nahi (pehla deploy:
    # Cloudflare "No access to the specified resource"), isliye purana
    # secrets-pehle order deploy ko kabhi chalne hi nahi deta tha.
    # Beech ke pal Worker bina secret fail-closed hai (503).
    validate_idx = text.index("Validate wrangler config")
    deploy_idx = text.index("- name: Deploy worker")
    secret_put_idx = text.index("- name: Set worker secrets")
    assert validate_idx < deploy_idx, "Validation must precede deploy"
    assert deploy_idx < secret_put_idx, "Deploy must precede secret-put"


def check_secret_put_step(text: str) -> None:
    start = text.index("- name: Set worker secrets")
    end = text.index("- name: Done")
    step = text[start:end]

    assert "working-directory: worker" in step, "Secret-put working directory wrong"
    assert "wrangler@4 secret put" in step, "wrangler secret put command missing"
    assert "printf '%s'" in step, "printf pipe pattern missing"
    assert "--name" not in step, "No --name flag allowed"
    assert "set -x" not in step, "No set -x allowed"
    assert 'echo "$' not in step, "Secret value echoed in secret-put"

    for secret in ALLOWED_SECRETS:
        assert f"secrets.{secret}" in step, f"Missing {secret} in secret-put env"

    assert "warning:" in step, "Provider warning missing"
    assert "secret put CLOUDFLARE_API_TOKEN" not in step
    assert "secret put CLOUDFLARE_ACCOUNT_ID" not in step


def check_deploy_step(text: str) -> None:
    start = text.index("- name: Deploy worker")
    end = text.index("- name: Set worker secrets")
    rest = text[start:end]

    assert "working-directory: worker" in rest, "Deploy working directory wrong"
    assert "npx --yes wrangler@4 deploy" in rest, "Deploy command wrong"

    env_match = re.search(r'env:\n(.*?)run:', rest, re.DOTALL)
    assert env_match, "Deploy step must have env block"
    env_block = env_match.group(1)
    for secret in CLOUDFLARE_SECRETS:
        assert f"secrets.{secret}" in env_block, f"Missing {secret} in deploy env"
    for secret in ALLOWED_SECRETS - CLOUDFLARE_SECRETS:
        assert f"secrets.{secret}" not in env_block, f"Deploy env must not contain {secret}"


def check_final_echo(text: str) -> None:
    done_idx = text.index("Done")
    done_block = text[done_idx:]
    assert "Deploy ho gaya" in done_block, "Final success message missing"
    assert "workers.dev" not in done_block, "URL invented in final echo"
    assert "https://" not in done_block, "URL invented in final echo"
    assert "http://" not in done_block, "URL invented in final echo"


def check_no_placeholder(text: str) -> None:
    assert "WORKER_SECRET" not in text, "Placeholder WORKER_SECRET found"
    assert "your-secret" not in text.lower(), "Placeholder secret found"
    assert "changeme" not in text.lower(), "Placeholder secret found"


def check_wrangler_config() -> None:
    assert WRANGLER_PATH.is_file(), f"wrangler.toml not found: {WRANGLER_PATH}"
    with open(WRANGLER_PATH, "rb") as f:
        cfg = tomllib.load(f)
    expected = {
        "name": "channel-manager-chotu",
        "main": "chotu-worker.js",
        "compatibility_date": "2026-12-15",
        "workers_dev": True,
    }
    for key, val in expected.items():
        assert cfg.get(key) == val, f"{key} mismatch: {cfg.get(key)!r} != {val!r}"
    extra = set(cfg.keys()) - set(expected.keys())
    assert not extra, f"Extra keys in wrangler.toml: {extra}"


def main() -> int:
    text = read_workflow()
    check_name_and_triggers(text)
    check_permissions_concurrency(text)
    check_job_settings(text)
    check_no_job_level_env(text)
    check_checkout(text)
    check_secret_expressions(text)
    check_all_expressions_are_secrets(text)
    check_env_values_are_expressions(text)
    check_preflight_step(text)
    check_validation_steps(text)
    check_validation_steps_no_env(text)
    check_order(text)
    check_secret_put_step(text)
    check_deploy_step(text)
    check_final_echo(text)
    check_no_placeholder(text)
    check_wrangler_config()
    print("All checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
