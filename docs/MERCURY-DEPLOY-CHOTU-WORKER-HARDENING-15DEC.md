# Mercury Draft — deploy-chotu-worker Workflow Hardening (15 Dec 2026)

Draft hai, asal `.github/workflows/deploy-chotu-worker.yml` apply **nahi** kiya. Ab **7 unapplied draft** hain (6 pehle + ye); 10 wala limit nahi aaya, repeat gap nahi.

## Gap (probe se sabit, repeat nahi)
`.github/workflows/deploy-chotu-worker.yml` par dedicated semantic hardening draft pehle nahi tha (worker code hardening alag ho chuka; deploy workflow bacha tha).
- `workflow_dispatch` par main-ref guard nahi tha — manual dispatch kisi branch se production Worker deploy kar sakta tha.
- Lazmi secret missing ho toh sirf warning; phir bhi deploy green ho sakta tha, jabki `CHOTU_OWNER_EMAIL`/Supabase bina Worker kaam nahi karega.
- Whitespace-only secret `[ -n "$val" ]` pass karke invalid secret set ho sakta tha.
- Cloudflare token/account preflight nahi tha; kami par beech mein fail aur partial secret mutation ka risk tha.
- Deploy se pehle worker syntax/test/secret-scan nahi chalta tha; tests workflow alag hai, deploy uspar nirbhar nahi.
- `worker/wrangler.toml` name/main/workers_dev assert nahi hota tha; galat rename/main se doosra Worker ya galat entry deploy ho sakta tha.
- Job-level env se secrets har step ko milte the; aakhiri step sirf echo tha, deployed Worker ka smoke saboot nahi.

## Mercury
Low, max 65536, ek-ek call, 4 round kul **124,234 token**.
- R1 output 0 (finish length, saara budget reasoning mein gaya).
- R2 kaam ka draft aaya par wrangler.toml root path, job-level secrets, provider whitespace aur Supabase trailing-slash chook thi.
- R3 as-is reject — invented `WORKER_SECRET_1/2`, preflight gayab.
- R4 iraada liya, as-is nahi: Supabase origin jaanch `https://` ke slash par hamesha fail karti thi, aur Cloudflare token/account ko Worker secret bana diya tha. Dono sudhaare; redaction-mangled secret expressions asal `${{ secrets.NAME }}` roop mein restore kiye (value koi nahi).

## Jaanch (offline /tmp overlay, asal code untouched, network-zero)
- Hardened YAML parse ok; job guard `github.ref == 'refs/heads/main'`.
- Naya contract test **17 check PASS** hardened overlay par; purane workflow par FAIL (exit 1).
- Preflight shell asal extract karke 8 case: valid PASS; missing owner, whitespace owner, whitespace provider, no provider, Supabase path, Supabase userinfo, bad email — sab exit 1.
- Asal worker `node --check` PASS; `node --test tests/chotu-worker-hardening-15dec.test.mjs` **40/40 PASS**.
- Poora repo secret scan abhi exit 1 hai — 3 purane Mercury draft docs ke nakli secret-shape par. Is draft ke workflow mein whole-repo scan lagega toh scan saaf hone tak deploy fail-closed rahega; apply lane pehle woh saaf kare ya scan scope ka faisla owner se le, gate chup-chaap dheela na kare.

## Behaviour owner ko batana hai
- Manual dispatch sirf main se; doosri branch par job skip hoga, deploy nahi.
- Cloudflare token/account, owner email, Supabase URL/anon lazmi aur whitespace-free; kam se kam ek provider lazmi, present provider whitespace wala ho toh fail.
- Supabase URL sirf https origin (optional trailing slash); path/query/fragment/userinfo fail.
- Worker test + secret scan pass hue bina koi secret mutation/deploy nahi.
- `wrangler.toml` exact 4 key; compatibility_date badalna ho toh workflow + test saath badalna hoga.
- Cloudflare token/account Worker secret nahi bante, sirf wrangler auth env mein rehte hain.
- Provider GitHub secret hata dene se purana Worker secret apne aap delete nahi hota — stale key reh sakti hai. Delete command ka asal syntax jaanch kar apply lane stale-secret safaai jode ya owner faisla le; is draft mein nakli command nahi likha.

## NOT VERIFIED
Asal GitHub run, asal Cloudflare secret-put/deploy, deployed Worker URL/smoke, `actions/checkout@v4` aur `wrangler@4` floating pin, secret-put sequential non-atomic vyavhaar, stale provider secret delete syntax. Kuch post/push/deploy/network nahi, posting taale is workflow mein hain hi nahi aur chhue nahi gaye.

---

# 1. Hardened `.github/workflows/deploy-chotu-worker.yml` (full file)

```yaml
# Chotu instant Worker deploy — sirf main se, preflight ke baad.
# Secrets GitHub se Worker secrets mein jate hain, value kabhi print nahi.
# CHOTU_OWNER_EMAIL + Supabase lazmi; missing/whitespace par deploy fail-closed.
# Cloudflare token/account sirf wrangler auth ke liye, Worker secret nahi bante.
name: deploy-chotu-worker

on:
  push:
    branches:
      - main
    paths:
      - 'worker/**'
      - '.github/workflows/deploy-chotu-worker.yml'
  workflow_dispatch:

permissions:
  contents: read

concurrency:
  group: deploy-chotu-worker
  cancel-in-progress: false

jobs:
  deploy:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    if: github.ref == 'refs/heads/main'

    steps:
      - name: Checkout
        uses: actions/checkout@v4
        with:
          persist-credentials: false

      - name: Preflight secrets
        env:
          CLOUDFLARE_API_TOKEN: ${{ secrets.CLOUDFLARE_API_TOKEN }}
          CLOUDFLARE_ACCOUNT_ID: ${{ secrets.CLOUDFLARE_ACCOUNT_ID }}
          NVIDIA_API_KEY: ${{ secrets.NVIDIA_API_KEY }}
          GROQ_API_KEY: ${{ secrets.GROQ_API_KEY }}
          GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
          SUPABASE_URL: ${{ secrets.SUPABASE_URL }}
          SUPABASE_ANON_KEY: ${{ secrets.SUPABASE_ANON_KEY }}
          CHOTU_OWNER_EMAIL: ${{ secrets.CHOTU_OWNER_EMAIL }}
        run: |
          set -euo pipefail

          # Required: non-blank and whitespace-free
          for var in CLOUDFLARE_API_TOKEN CLOUDFLARE_ACCOUNT_ID CHOTU_OWNER_EMAIL SUPABASE_URL SUPABASE_ANON_KEY; do
            val="${!var}"
            if [ -z "$val" ]; then
              echo "::error::$var is empty"
              exit 1
            fi
            if [[ "$val" =~ [[:space:]] ]]; then
              echo "::error::$var contains whitespace"
              exit 1
            fi
          done

          # Providers: at least one present, all present whitespace-free
          provider_count=0
          for var in NVIDIA_API_KEY GROQ_API_KEY GEMINI_API_KEY; do
            val="${!var:-}"
            if [ -n "$val" ]; then
              provider_count=$((provider_count + 1))
              if [[ "$val" =~ [[:space:]] ]]; then
                echo "::error::$var contains whitespace"
                exit 1
              fi
            fi
          done
          if [ "$provider_count" -eq 0 ]; then
            echo "::error::At least one provider API key required"
            exit 1
          fi

          # Owner email basic regex
          if ! [[ "$CHOTU_OWNER_EMAIL" =~ ^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$ ]]; then
            echo "::error::CHOTU_OWNER_EMAIL invalid"
            exit 1
          fi

          # SUPABASE_URL: https origin only, optional trailing slash
          if [[ "$SUPABASE_URL" != https://* ]]; then
            echo "::error::SUPABASE_URL must be https"
            exit 1
          fi
          url_host="${SUPABASE_URL#https://}"
          url_host="${url_host%/}"
          if [[ -z "$url_host" || "$url_host" =~ [@/?#[:space:]] ]]; then
            echo "::error::SUPABASE_URL must be origin only (https://host)"
            exit 1
          fi

      - name: Validate wrangler config
        run: |
          python3 - <<'EOF'
          import tomllib
          with open('worker/wrangler.toml', 'rb') as f:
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
          assert not extra, f"extra keys: {extra}"
          EOF

      - name: Syntax check worker
        run: node --check worker/chotu-worker.js

      - name: Run worker tests
        run: node --test tests/chotu-worker-hardening-15dec.test.mjs

      - name: Secret scan
        run: python3 tools/secret_scan.py --root .

      - name: Set worker secrets
        working-directory: worker
        env:
          CLOUDFLARE_API_TOKEN: ${{ secrets.CLOUDFLARE_API_TOKEN }}
          CLOUDFLARE_ACCOUNT_ID: ${{ secrets.CLOUDFLARE_ACCOUNT_ID }}
          NVIDIA_API_KEY: ${{ secrets.NVIDIA_API_KEY }}
          GROQ_API_KEY: ${{ secrets.GROQ_API_KEY }}
          GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
          SUPABASE_URL: ${{ secrets.SUPABASE_URL }}
          SUPABASE_ANON_KEY: ${{ secrets.SUPABASE_ANON_KEY }}
          CHOTU_OWNER_EMAIL: ${{ secrets.CHOTU_OWNER_EMAIL }}
        run: |
          set -euo pipefail
          printf '%s' "$CHOTU_OWNER_EMAIL" | npx --yes wrangler@4 secret put CHOTU_OWNER_EMAIL
          printf '%s' "$SUPABASE_URL" | npx --yes wrangler@4 secret put SUPABASE_URL
          printf '%s' "$SUPABASE_ANON_KEY" | npx --yes wrangler@4 secret put SUPABASE_ANON_KEY
          for var in NVIDIA_API_KEY GROQ_API_KEY GEMINI_API_KEY; do
            if [ -n "${!var:-}" ]; then
              printf '%s' "${!var}" | npx --yes wrangler@4 secret put "$var"
            else
              echo "warning: $var not set, skipping"
            fi
          done

      - name: Deploy worker
        working-directory: worker
        env:
          CLOUDFLARE_API_TOKEN: ${{ secrets.CLOUDFLARE_API_TOKEN }}
          CLOUDFLARE_ACCOUNT_ID: ${{ secrets.CLOUDFLARE_ACCOUNT_ID }}
        run: |
          set -euo pipefail
          npx --yes wrangler@4 deploy

      - name: Done
        run: echo "Deploy ho gaya"
```

# 2. Naya test `pipeline/tests/test_deploy_chotu_workflow_hardening_15dec.py` (full file)

```python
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
    assert "actions/checkout@v4" in text, "checkout@v4 missing"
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
    assert "python3 tools/secret_scan.py --root ." in text, "Secret scan missing"


def check_validation_steps_no_env(text: str) -> None:
    start = text.index("Validate wrangler config")
    end = text.index("Set worker secrets")
    segment = text[start:end]
    assert "env:" not in segment, "Validation steps must not have env"


def check_order(text: str) -> None:
    validate_idx = text.index("Validate wrangler config")
    secret_put_idx = text.index("Set worker secrets")
    deploy_idx = text.index("Deploy worker")
    assert validate_idx < secret_put_idx, "Validation must precede secret-put"
    assert secret_put_idx < deploy_idx, "Secret-put must precede deploy"


def check_secret_put_step(text: str) -> None:
    start = text.index("Set worker secrets")
    end = text.index("Deploy worker")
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
    start = text.index("Deploy worker")
    rest = text[start:]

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
```
