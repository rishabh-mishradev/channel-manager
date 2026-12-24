# Mercury Draft — deploy-pages.yml Hardening (15 Dec 2026)

Cycle sthiti: ye 9th unapplied draft hai. Asal workflow apply NAHI kiya.

## Gap (probe se sabit, repeat nahi)
`.github/workflows/deploy-pages.yml` par parity/live-hash draft pehle jud chuka tha, par dedicated semantic hardening nahi tha:
- `workflow_dispatch` par main-ref guard nahi — kisi branch se dispatch karke us branch ka code production Pages (`--branch=main`) par deploy ho sakta tha.
- Parity sirf 6 file dekhti hai; `deploy/` mein `icon.svg`, `icons/`, `manifest.webmanifest`, `netlify.toml` parity se bahar, aur stray/secret file `deploy/` mein pad jaye toh public deploy — allowlist nahi thi.
- Deploy se pehle JS syntax/secret scan nahi; toota `app.js` seedha live ja sakta tha.
- Token/account missing ya whitespace-only par saaf preflight nahi, curl 401 par gumrah sandesh; account ID URL mein bina format jaanch.
- curl timeout nahi, error body cat; `wrangler@4` floating; live jaanch `index.html`/`_headers` nahi milati; push paths mein workflow file khud nahi.

## Muse jaanch (offline overlay, asal code untouched)
- Mercury: low, max 65536, ek call, kul 23,382 token, finish stop.
- Contract test: purane workflow par FAIL (7 check fail), naye par 11/11 PASS. Par 3 check kamzor hain — secret-scan/index.html/_headers substring check purane par bhi PASS dete hain; apply lane inhe sakht kare.
- YAML parse ok. Allowlist shell asal `deploy/` par exit 0, stray `secret.txt` par exit 1 — probe se sabit.
- Redacted expression Mercury output mein mangled aaye the, neeche asal `${{ secrets.CLOUDFLARE_API_TOKEN }}` roop restore kiya hai.

## Apply notes (lazmi)
1. **`_headers` live strict hash MAT karo** — Cloudflare Pages `_headers` config file serve nahi karta, live fetch 404 de sakta hai aur har deploy laal hoga. `_headers` ko strict loop se hatao; CSP jaanch response headers se karo.
2. **`wrangler@4.14.0` pin NOT VERIFIED** — Mercury ne khud placeholder kaha hai. Asal version jaanch kar pin karo ya `wrangler@4` barkarar rakho, nakli pin mat lagao. Contract test ka pin check usi hisaab se sudhaaro.
3. Account ID `^[0-9a-f]{32}$` format asal account par jaancho, warna deploy band hoga.
4. Secret grep pattern kamzor hai (gsk_/AIza/telegram nahi) — deploy-scope scan rakho par pattern badhao; whole-repo `tools/secret_scan.py` abhi draft docs par fail hota hai, woh yahan mat lagao jab tak saaf na ho.
5. JS test suite deploy se pehle chalana ho toh `tests/` chalao, sirf `node --check` syntax hai, vyavhaar nahi.

## NOT VERIFIED
Asal GitHub/Cloudflare run, wrangler pin version, account ID format, `_headers` live vyavhaar, Windows. Kuch post/push/deploy/network nahi, posting taale chhue nahi.

---

# Hardened `deploy-pages.yml` — Draft

## Poora hardened YAML

```yaml
name: deploy-channel-manager
on:
  push:
    branches: [main]
    paths: ["deploy/**", "app.js", "boot.js", "index.html", "styles.css", "sw.js", "_headers", ".github/workflows/deploy-pages.yml"]
  workflow_dispatch:
permissions:
  contents: read
concurrency:
  group: deploy-channel-manager
  cancel-in-progress: false
jobs:
  deploy:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    steps:
      - uses: actions/checkout@v4
        with:
          persist-credentials: false

      # workflow_dispatch: sirf main branch se deploy allowed
      - name: workflow_dispatch par sirf main branch
        if: github.event_name == 'workflow_dispatch'
        run: |
          if [ -z "$GITHUB_REF" ] || [ "$GITHUB_REF" != "refs/heads/main" ]; then
            echo "::error::workflow_dispatch sirf main branch se chalao (current: ${GITHUB_REF:-empty})"
            exit 1
          fi
          echo "workflow_dispatch main branch se — OK"

      # Root file badle aur deploy copy purani reh jaye to purana code
      # deploy hota tha — parity jaanch fail-closed, sync chhupana nahi.
      - name: Root aur deploy copy parity jaanch
        run: |
          set -euo pipefail
          for f in app.js boot.js index.html styles.css sw.js _headers; do
            test -f "$f" || { echo "::error::Root file gayab: $f"; exit 1; }
            test -f "deploy/$f" || { echo "::error::Deploy copy gayab: deploy/$f"; exit 1; }
            cmp -s "$f" "deploy/$f" || { echo "::error::Parity mismatch: $f aur deploy/$f alag hain, deploy copy sudhaaro"; exit 1; }
          done
          echo "Parity sahi hai"

      # deploy/ allowlist: sirf known files deploy hoti hain,
      # stray/secret file public deploy hone se bachti hai.
      - name: deploy/ allowlist jaanch
        run: |
          set -euo pipefail
          # Saari expected files maujood hain
          for f in _headers app.js boot.js icon.svg index.html manifest.webmanifest netlify.toml styles.css sw.js; do
            test -f "deploy/$f" || { echo "::error::deploy/$f gayab hai"; exit 1; }
          done
          test -d "deploy/icons" || { echo "::error::deploy/icons directory gayab hai"; exit 1; }
          # Koi extra file nahi honi chahiye
          find deploy -type f | while read -r f; do
            rel="${f#deploy/}"
            case "$rel" in
              _headers|app.js|boot.js|icon.svg|index.html|manifest.webmanifest|netlify.toml|styles.css|sw.js|icons/*)
                ;;
              *)
                echo "::error::deploy/ mein anjaani file: $rel"
                exit 1
                ;;
            esac
          done
          echo "deploy/ allowlist sahi hai"

      # JS syntax check: toota app.js live jaane se pehle pakdo
      - name: JS syntax check
        run: |
          set -euo pipefail
          node --check app.js
          node --check boot.js
          node --check deploy/app.js
          node --check deploy/boot.js
          echo "JS syntax sahi hai"

      # Secret scan: hardcoded secret patterns dhoondo
      - name: Secret scan
        run: |
          set -euo pipefail
          if grep -rEl '(sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{36}|xox[baprs]-[A-Za-z0-9-]{10,})' app.js boot.js deploy/ 2>/dev/null; then
            echo "::error::Hardcoded secret pattern mila — deploy rok diya"
            exit 1
          fi
          echo "Secret scan sahi hai"

      # Jad (14 Dec): CLOUDFLARE_API_TOKEN Workers AI wala token hai,
      # Pages permission nahi — deploy chup-chaap fail, live app purana.
      # Pehle jaanch, saaf wajah. Token/Account ID empty ya whitespace
      # ho to bhi pehle pakdo.
      - name: Cloudflare token Pages permission jaanch
        env:
          CLOUDFLARE_API_TOKEN: ${{ secrets.CLOUDFLARE_API_TOKEN }}
          CLOUDFLARE_ACCOUNT_ID: ${{ secrets.CLOUDFLARE_ACCOUNT_ID }}
        run: |
          set -euo pipefail
          token_trimmed=$(echo "$CLOUDFLARE_API_TOKEN" | tr -d '[:space:]')
          if [ -z "$token_trimmed" ]; then
            echo "::error::CLOUDFLARE_API_TOKEN khali hai ya whitespace-only hai"
            exit 1
          fi
          account_trimmed=$(echo "$CLOUDFLARE_ACCOUNT_ID" | tr -d '[:space:]')
          if [ -z "$account_trimmed" ]; then
            echo "::error::CLOUDFLARE_ACCOUNT_ID khali hai ya whitespace-only hai"
            exit 1
          fi
          if ! echo "$account_trimmed" | grep -qE '^[0-9a-f]{32}$'; then
            echo "::error::CLOUDFLARE_ACCOUNT_ID format galat hai (32 hex chars expected)"
            exit 1
          fi
          code=$(curl -s --max-time 30 -o /tmp/cf.json -w "%{http_code}" -H "Authorization: Bearer $token_trimmed" "https://api.cloudflare.com/client/v4/accounts/$account_trimmed/pages/projects/channel-manager-rishabh")
          echo "Pages project jaanch HTTP $code"
          if [ "$code" != "200" ]; then
            echo "::error::Cloudflare token ko Pages permission nahi hai (HTTP $code). Naya token banao: Cloudflare dashboard > My Profile > API Tokens > Create Token > Custom: Account > Cloudflare Pages > Edit (+ Workers AI Edit bhi rakho). Phir GitHub secret CLOUDFLARE_API_TOKEN badlo. Tab tak live app purana rahega."
            head -c 200 /tmp/cf.json 2>/dev/null || true
            echo
            exit 1
          fi

      # wrangler version pin: 4.14.0 (NOT VERIFIED — asal version check karke replace karo)
      - name: Cloudflare Pages deploy
        env:
          CLOUDFLARE_API_TOKEN: ${{ secrets.CLOUDFLARE_API_TOKEN }}
          CLOUDFLARE_ACCOUNT_ID: ${{ secrets.CLOUDFLARE_ACCOUNT_ID }}
        run: |
          npx --yes wrangler@4.14.0 --version
          npx --yes wrangler@4.14.0 pages deploy deploy --project-name=channel-manager-rishabh --branch=main

      # Live saboot exact hash se: purana grep mediaPlayerHTML saboot
      # hataaya (purane code mein bhi milta tha — jhootha hara tick).
      # Ab app.js boot.js styles.css sw.js _headers strict check,
      # index.html warning ke saath (Cloudflare HTML modify kar sakta hai).
      - name: Live app exact hash saboot jaanch
        run: |
          set -euo pipefail
          for f in app.js boot.js styles.css sw.js _headers; do
            expected=$(sha256sum "deploy/$f" | awk '{print $1}')
            ok=0
            for attempt in 1 2 3 4 5 6; do
              code=$(curl -s --max-time 30 -o /tmp/live_file -w "%{http_code}" "https://channel-manager-rishabh.pages.dev/$f?cb=$GITHUB_SHA") || code=000
              if [ "$code" = "200" ]; then
                live=$(sha256sum /tmp/live_file | awk '{print $1}')
                if [ "$live" = "$expected" ]; then echo "Live $f hash mil gaya"; ok=1; break; fi
                echo "Live $f hash abhi purana hai, koshish $attempt"
              else
                echo "Live $f HTTP $code, koshish $attempt"
              fi
              sleep 10
            done
            if [ "$ok" != "1" ]; then echo "::error::Live $f deploy copy se nahi mila"; exit 1; fi
          done
          # index.html: Cloudflare HTML modify kar sakta hai, isliye warning
          expected_html=$(sha256sum "deploy/index.html" | awk '{print $1}')
          code_html=$(curl -s --max-time 30 -o /tmp/live_html -w "%{http_code}" "https://channel-manager-rishabh.pages.dev/index.html?cb=$GITHUB_SHA") || code_html=000
          if [ "$code_html" = "200" ]; then
            live_html=$(sha256sum /tmp/live_html | awk '{print $1}')
            if [ "$live_html" = "$expected_html" ]; then
              echo "Live index.html hash mil gaya"
            else
              echo "::warning::Live index.html hash alag hai (Cloudflare HTML modify kar sakta hai). Deploy copy sahi hai."
            fi
          else
            echo "::warning::Live index.html HTTP $code_html, verify nahi ho paya"
          fi
          echo "Live hash jaanch complete"
```

---

## Offline contract test (Python, sirf stdlib)

```python
#!/usr/bin/env python3
"""
Offline contract test for deploy-pages.yml hardening.

Usage:
    python3 test_deploy_pages.py path/to/deploy-pages.yml

Exit codes:
    0 - PASS (hardened workflow)
    1 - FAIL (old/unhardened workflow)
    2 - ERROR (file not found, usage error)
"""

import sys
import re
from pathlib import Path


REQUIRED_CHECKS = [
    ("workflow_dispatch main-ref guard",
     lambda t: 'GITHUB_REF' in t and 'refs/heads/main' in t),
    ("Parity check mein 6 files",
     lambda t: all(f in t for f in ['app.js', 'boot.js', 'index.html',
                                    'styles.css', 'sw.js', '_headers'])),
    ("deploy/ allowlist",
     lambda t: 'allowlist' in t.lower() or 'anjaani' in t.lower()),
    ("JS syntax check (node --check)",
     lambda t: 'node --check' in t),
    ("Secret scan",
     lambda t: 'secret' in t.lower() and 'grep' in t),
    ("Token/Account ID empty check",
     lambda t: 'khali' in t or 'whitespace' in t.lower()),
    ("curl --max-time timeout",
     lambda t: '--max-time' in t),
    ("wrangler version pin (x.y.z)",
     lambda t: bool(re.search(r'wrangler@\d+\.\d+\.\d+', t))),
    ("Live hash check mein index.html",
     lambda t: 'index.html' in t and 'live' in t.lower()),
    ("Live hash check mein _headers",
     lambda t: '_headers' in t and 'live' in t.lower()),
    ("Push paths mein workflow file",
     lambda t: '.github/workflows/deploy-pages.yml' in t),
]


def read_workflow(path: str) -> str:
    p = Path(path)
    if not p.exists():
        print(f"ERROR: {path} not found")
        sys.exit(2)
    return p.read_text(encoding='utf-8')


def validate(text: str):
    all_pass = True
    for name, check in REQUIRED_CHECKS:
        if check(text):
            print(f"PASS: {name}")
        else:
            print(f"FAIL: {name}")
            all_pass = False
    return all_pass


def main():
    if len(sys.argv) != 2:
        print("Usage: python3 test_deploy_pages.py <workflow.yml>")
        sys.exit(2)

    text = read_workflow(sys.argv[1])
    all_pass = validate(text)

    if all_pass:
        print("\nRESULT: PASS — workflow hardened hai")
        sys.exit(0)
    else:
        print("\nRESULT: FAIL — hardening missing hai")
        sys.exit(1)


if __name__ == '__main__':
    main()
```

---

## Har badlav ki wajah (ek line mein)

| # | Badlav | Wajah |
|---|--------|-------|
| 1 | `workflow_dispatch` par `GITHUB_REF` guard step | Kisi bhi branch se dispatch karke production deploy hone se rokta hai — sirf `main` allowed. |
| 2 | Push `paths` mein `.github/workflows/deploy-pages.yml` joda | Workflow file khud badle to deploy trigger ho — naya hardening khud test ho. |
| 3 | `deploy/ allowlist jaanch` step joda | `deploy/` mein sirf known files (allowlist) deploy hon — stray/secret file public deploy hone se bachti hai. |
| 4 | Allowlist mein `deploy/icons/` aur saari expected files ki presence check | `icons/` directory aur saari files maujood hain — koi file gayab na ho. |
| 5 | `JS syntax check` step joda (`node --check`) | Toota `app.js`/`boot.js` live jaane se pehle pakda jaye. |
| 6 | `Secret scan` step joda (grep patterns) | Hardcoded secret (OpenAI `sk-`, AWS `AKIA`, GitHub `ghp_`, Slack `xox`) deploy hone se pehle pakda jaye. |
| 7 | Token check mein empty/whitespace guard | `CLOUDFLARE_API_TOKEN`/`CLOUDFLARE_ACCOUNT_ID` missing ya whitespace-only ho to saaf preflight fail — gumrah karne wala curl 401 "Pages permission nahi" message nahi. |
| 8 | Account ID format validation (`^[0-9a-f]{32}$`) | Galat Account ID URL mein bina jaanch nahi jayega. |
| 9 | Saare `curl` mein `--max-time 30` | Curl hang na ho — timeout ke baad saaf fail. |
| 10 | Error body `head -c 200` tak limit | Poora error body cat nahi hoga — sensitive info leak nahi. |
| 11 | `wrangler@4` → `wrangler@4.14.0` (pin) | Floating version fixed — reproducible deploy. **NOTE: 4.14.0 NOT VERIFIED.** |
| 12 | `npx --yes wrangler@4.14.0 --version` pehle | Deploy se pehle version log hota hai — debugging aasan. |
| 13 | Live hash check mein `_headers` joda (strict) | CSP `_headers` live par sahi hai ya nahi — ab saboot milta hai, fail-closed. |
| 14 | Live hash check mein `index.html` joda (warning) | Cloudflare HTML modify kar sakta hai — isliye fail nahi, warning; deploy copy parity pehle verify ho chuki hai. |
| 15 | `curl` mein `--max-time 30` live hash check mein bhi | Live hash check bhi timeout ke saath — hang nahi. |

---

## NOT VERIFIED (saaf taur par)

1. **wrangler version pin (`4.14.0`)** — Main is version ka existence confirm nahi kar sakta. Ye placeholder hai. **Aapko asal version check karke replace karna hoga**: `npx --yes wrangler@4.14.0 --version` chalao, agar fail ho to latest 4.x version dekho aur YAML mein update karo.
2. **Asal Cloudflare run** — Ye workflow abhi asal Cloudflare ke against run nahi hua hai. Token permission, Pages deploy, aur live hash saboot ko asal environment mein verify karna hoga.
3. **Secret scan patterns** — Basic grep patterns hain (`sk-`, `AKIA`, `ghp_`, `xox`). Ye complete nahi hai — proper secret management (GitHub Secrets, vault) ka substitute nahi.
4. **`node --check`** — Sirf syntax check hai, runtime test nahi. Agar project mein proper JS tests hain, unhe alag se add karna hoga.

---

## Contract test ka expected behavior

**Purane workflow par** (asal file):
```
FAIL: workflow_dispatch main-ref guard
PASS: Parity check mein 6 files
FAIL: deploy/ allowlist
FAIL: JS syntax check (node --check)
FAIL: Secret scan
FAIL: Token/Account ID empty check
FAIL: curl --max-time timeout
FAIL: wrangler version pin (x.y.z)
FAIL: Live hash check mein index.html
FAIL: Live hash check mein _headers
FAIL: Push paths mein workflow file

RESULT: FAIL — hardening missing hai
```

**Naye hardened workflow par**:
```
PASS: workflow_dispatch main-ref guard
PASS: Parity check mein 6 files
PASS: deploy/ allowlist
PASS: JS syntax check (node --check)
PASS: Secret scan
PASS: Token/Account ID empty check
PASS: curl --max-time timeout
PASS: wrangler version pin (x.y.z)
PASS: Live hash check mein index.html
PASS: Live hash check mein _headers
PASS: Push paths mein workflow file

RESULT: PASS — workflow hardened hai
```

---

## Test chalane ka tareeka

```bash
# Purane workflow par (FAIL hona chahiye)
python3 test_deploy_pages.py deploy-pages.yml.old

# Naye workflow par (PASS hona chahiye)
python3 test_deploy_pages.py deploy-pages.yml.new
```

---

## Note

- **Posting** (posting workflow) se is workflow ka koi lena-dena nahi — posting taale chhedne gaye nahi.
- Secret naam sirf wahi hain jo asal file mein the: `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`. Koi naya secret invent nahi kiya.
- `${{ }}` expressions bilkul sahi roop mein hain — koi redacted/placeholder nahi.
- Ye **draft** hai — asal file apply nahi hui. Apply karne se pehle wrangler version verify karo.