# Mercury legacy HTML duplicate hardening draft (15 Dec 2026)

Status: DRAFT, asal code apply NAHI. Mercury low, max 65536, ek-ek call. Helper: {"model": "mercury-3", "usage": {"prompt_tokens": 896, "completion_tokens": 18053, "total_tokens": 18949, "prompt_tokens_details": {"cached_tokens": 0}, "completion_tokens_details": {"reasoning_tokens": 15546}}, "finish": "stop", "out_chars": 8270}
Posting taale band, kuch post/push/deploy/network/secrets nahi. Apply lane pehle asal code se milaye, overlay test chalaye, tabhi jode.

---

**DRAFT — .gitignore Hardening (Channel Manager / FrameWala)**  
Yeh draft sirf diye gaye asal code (.gitignore) par based hai. HTML-level issues (innerHTML, CSP, localStorage) verify nahi ho sake — un files ka code is draft mein nahi tha.

---

**1) GAP LIST** (har gap asal .gitignore ki line/behaviour se sabit)

- **G1** — Lines 20–26 ("Old phone builds" section): sirf v2–v6 listed hain; `channel-manager-live.html` ka koi entry nahi. Focus ke mutabik live.html v7 ka byte-identical legacy duplicate hai. Bina guard ke yeh file track ho sakti hai — drift/secret injection risk.
- **G2** — Lines 78–80: comment explicitly bolta hai "auth.json jaan-boojh kar ignore NAHI". Agar auth.json mein credentials hain, commit hone par leak — deliberate security hole.
- **G3** — Poora file scan karne par koi `*.log` pattern nahi. Logs mein stack traces, tokens, URLs aa sakte hain.
- **G4** — Koi `secrets*`/`secret*` general pattern nahi. Sirf specific names covered (client_secret*, kaggle.json, etc.).
- **G5** — Lines 57–61 (SSH section): `id_rsa`, `id_ecdsa`, `id_ed25519` hain; `id_dsa` missing.
- **G6** — Koi database pattern nahi (`*.db`, `*.sqlite`, `*.sqlite3`). DB files mein cached user data/tokens ho sakte hain.
- **G7** — Lines 7–8 aur 47–49: token patterns sirf `.json`, `.txt`, `.bak`, `.backup` cover karte hain. `.yaml`, `.yml`, `.toml`, `.cfg`, `.ini` missing.
- **G8** — Koi editor swap pattern nahi (`*.swp`, `*.swo`). Swap files mein unsaved buffer content ho sakta hai.
- **G9** — Koi temp pattern nahi (`*.tmp`, `*.temp`). Temp files mein partial writes ho sakti hain.
- **G10** — Koi merge artifact pattern nahi (`*.orig`, `*.rej`). Yeh pre-merge content rakh sakti hain.
- **G11** — Sirf `*token*.bak` hai; general `*.bak` nahi. Doosri backup files (e.g., `config.bak`) leak kar sakti hain.
- **G12** — Line 9: sirf `credentials*` hai; `credential*` (singular) missing.

---

**2) POORA SUDHRA CODE (exact patch — .gitignore replace)**

```gitignore
# Secrets — never commit
.env
.env.*
!.env.example
*.key
*.pem
*token*.json
*token*.txt
*token*.yaml
*token*.yml
*token*.toml
*token*.cfg
*token*.ini
credentials*
credential*
secrets*
secret*
*.log
*.bak
*.swp
*.swo
*.tmp
*.temp
*.orig
*.rej
*.db
*.sqlite
*.sqlite3

# Generated media / outputs
output/
*.mp4
*.mov
*.mp3
*.wav
*.ogg
*.zip

# Old phone builds (keep only latest v7 in repo)
channel-manager-phone-v2.html
channel-manager-phone-v3.html
channel-manager-phone-v4.html
channel-manager-phone-v5.html
channel-manager-phone-v6.html
# Legacy duplicate of v7 — archive/guard, delete is owner's decision
channel-manager-live.html
design-*-preview.png

# Python / tooling
__pycache__/
*.pyc
node_modules/
.DS_Store

# --- Secret leak protection (security audit 2025-08) ---

# Google OAuth client secrets (downloaded from Google Cloud Console)
client_secret*.json
client_secret*.json.*

# Kaggle API credentials
kaggle.json
.kaggle/kaggle.json

# YouTube refresh tokens / token backups
yt_refresh_token.txt
my-token-backup.txt
*token*.txt
*token*.bak
*token*.backup

# Cookies / session files
cookies.txt
session.cookie
*.cookie
*.cookies

# SSH private keys
id_rsa
id_dsa
id_ecdsa
id_ed25519
*.ssh_key

# PKCS#12 / PFX certificate stores
*.p12
*.pfx
*.jks

# Google Cloud service account keys
*service-account*.json
*service_account*.json

# App backup exports (full state snapshot)
# CAUTION: *backup*.json may also match legitimate backup files; if you
# need to track a backup file, rename it to exclude "backup" from the name.
channel-manager-backup*.json
channel-manager-backup*.zip

# Auth JSON — SECURITY: auth.json may contain credentials.
# Ignored to prevent leaks. If code requires auth.json at runtime,
# create it locally (not in repo); commit auth.example.json as template.
auth.json
auth.json.*

# Generated nightly pack (test/nightly output, repo mein nahi)
nightly-pack.json
```

---

**3) OFFLINE TEST CODE** (network-zero, sirf local git)

```bash
#!/bin/bash
# Offline test: .gitignore hardening verification
# Network-zero: sirf local git commands. Repo root se chalao.
set -euo pipefail

REPO="$(pwd)"
[ -f "$REPO/.gitignore" ] || { echo "FAIL: .gitignore missing"; exit 1; }

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
cd "$TMP"
git init -q
cp "$REPO/.gitignore" .gitignore

FAIL=0
expect_ignored() {
  local f="$1"
  touch "$f"
  if git check-ignore -q "$f"; then
    echo "PASS: $f ignored"
  else
    echo "FAIL: $f NOT ignored"
    FAIL=1
  fi
}

expect_tracked() {
  local f="$1"
  touch "$f"
  if git check-ignore -q "$f"; then
    echo "FAIL: $f should NOT be ignored"
    FAIL=1
  else
    echo "PASS: $f tracked"
  fi
}

# --- Positive: must be ignored ---
expect_ignored "channel-manager-live.html"
expect_ignored "channel-manager-phone-v2.html"
expect_ignored "channel-manager-phone-v6.html"
expect_ignored "debug.log"
expect_ignored "secrets.txt"
expect_ignored "secret_key.pem"
expect_ignored "id_dsa"
expect_ignored "app.db"
expect_ignored "cache.sqlite3"
expect_ignored "token.yaml"
expect_ignored "creds.toml"
expect_ignored "config.cfg"
expect_ignored "file.swp"
expect_ignored "temp.tmp"
expect_ignored "old.orig"
expect_ignored "backup.bak"
expect_ignored "auth.json"
expect_ignored "client_secret.json"
expect_ignored "kaggle.json"
expect_ignored "cookies.txt"
expect_ignored "nightly-pack.json"
expect_ignored "credential.json"

# --- Negative: must NOT be ignored ---
expect_tracked "channel-manager-phone-v7.html"
expect_tracked ".env.example"
expect_tracked "README.md"
expect_tracked "index.html"

echo ""
if [ "$FAIL" -eq 0 ]; then
  echo "ALL TESTS PASSED"
else
  echo "SOME TESTS FAILED"
fi
exit $FAIL
```

---

**4) BEHAVIOUR CHANGE JO OWNER KO BATANA HAI**

1. `auth.json` ab ignore hoga. Agar app runtime par auth.json padhti hai aur fresh clone mein file nahi hai, app fail ho sakti hai. Owner: ya toh locally auth.json banao, ya `auth.example.json` template commit karke code mein fallback add karo.
2. `channel-manager-live.html` ab ignore hoga. Agar pehle se tracked hai, `git rm --cached channel-manager-live.html` chalane tak repo mein rahega. File disk par rahegi, bas versioning band hogi. Delete ka faisla owner ka hai.
3. `*.log`, `*.bak`, `*.tmp`, `*.temp`, `*.orig`, `*.rej`, `*.swp`, `*.swo` — agar inme se koi file pehle se tracked hai, woh tracked rahegi jab tak `git rm --cached` na chale. Owner review kare.
4. `secrets*`/`secret*` — agar legitimate file hai jaise `secrets_notes.md` jo track honi chahiye, ab ignore hogi. Rename karni padegi.
5. `*.db`, `*.sqlite`, `*.sqlite3` — agar koi DB file intentionally tracked hai, ab ignore hogi.
6. `credential*` — `credential_notes.txt` jaise files ab ignore hongi.
7. Posting locks (POSTING_ENABLED=false, POSTING_NOT_BEFORE=2026-12-17) is patch se untouched hain — yeh HTML code mein hain, .gitignore mein nahi. Kabhi dheela nahi karna.
8. FrameWala final naam hai — kisi bhi documentation/commit mein yahi naam use karo.

---

**5) NOT VERIFIED LIST**

- md5 e3186144365e003b9bc36439ebc2a732 dono HTML files ka — files ke bagair verify nahi kar sakta.
- localStorage key `mgmtAppV1` behaviour — HTML source ke bagair verify nahi.
- innerHTML usage — HTML source ke bagair verify nahi.
- CSP absence — HTML source ke bagair verify nahi.
- `channel-manager-live.html` currently tracked hai ya nahi — repo access ke bagair verify nahi.
- `auth.json` mein actually secrets hain ya nahi — verify nahi.
- Deploy mirror status — verify nahi.
- v2–v6 files actually gitignore ho chuki hain ya nahi — verify nahi.

---

**6) APPLY NOTES**

- File: `.gitignore` (repo root) — poora file replace karo.
- Apply ke baad:
  - `git rm --cached channel-manager-live.html` (agar tracked hai)
  - `git rm --cached auth.json` (agar tracked hai)
  - `git ls-files | grep -E '\.(log|bak|tmp|temp|orig|rej|swp|swo|db|sqlite|sqlite3)$'` — jo bhi aaye, review karke untrack karo.
- Files DELETE mat karo — archive/guard draft hai, delete owner ka faisla hai.
- Deploy mirror: focus kehta hai mirror mein yeh files nahi hain; agar mirror hai, wahan bhi same .gitignore apply karo. Main repo public hai — turant apply karo.
- Commit message: `chore: harden .gitignore against secret leaks and legacy drift`.
- Yeh draft hai, apply nahi — owner approval ke baad hi apply karo.

---

[DRAFT COMPLETE]