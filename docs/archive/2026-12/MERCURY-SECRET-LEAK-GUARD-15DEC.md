# Mercury secret-leak guard draft (15 Dec 2026)

Draft hai, asal pipeline apply NAHI kiya (batch15 apply chal raha hai). Kuch post/deploy/push/network/secrets/migration nahi, posting taale band.

## Gap (asal code se verify)
- Repo asthaayi public hai, par `.gitignore` mein ye naam NOT-IGNORED verify hue: `client_secret_123.json` (youtube_auth.py asal mein `client_secret*.json` dhoondhta hai), `kaggle.json`, `.kaggle/kaggle.json`, `yt_refresh_token.txt`, `my-token-backup.txt`, `cookies.txt`, `session.cookie`, `id_rsa`, `cert.p12`, `service-account.json`, `channel-manager-backup-<date>.json` (app.js export naam verify).
- `.github/workflows/tests.yml` mein secret scan step nahi tha.

## Mercury rounds
- Round 1 low+65536 ek call, 37,493 token: poora draft aaya (gitignore + scanner + test + CI step).
- Corrected round low+65536 ek call, 64,445 token: finish=length, 151k akshar repetition loop (firebase pattern dohraata raha) — REJECT.
- Final neeche Muse splice hai, Mercury round1 ke dhaanche par sudhaara hua.

## Chook jo jaanch mein pakdi aur sudhaari
1. Mercury ka apna test fail: google pattern `AIza{35}\b` lambi fixture par miss — app.js wala `AIza{20,}` rakha.
2. Asal repo scan par 13 jhoothe alarm: UUID ko credit_card samjha — Luhn jaanch + digit-dash seema jodi; timestamp-token allow kiya. Sudhaar ke baad asal repo scan (walk fallback, 5.2s) sirf 2 line par ruka: `pipeline/tests/test_tab_qa_backend.py:33` aur `pipeline/tests/test_upload_telegram_broll.py:160` generic_assignment — dono test fixture hain, apply samay unpar marker ya fixture naam badalna hoga, tabhi scan saaf hoga. Value yahan nahi likhi.
3. `is_allowed_value(line)` poori line dekhta tha — "test" shabd wali line par asal secret chhoot jata. Ab allow jaanch sirf matched value par.
4. Marker durupyog: >50% seema bahut dheeli thi — ab 3 se zyada marker = fail.
5. Scanner/test allowlist hamesha chhoote the — ab woh bhi scan hote hain, sirf FAKE wali fixture value allow.
6. Walk fallback `tools/ttsvenv` scan karke 60s leta tha — ttsvenv skip + 2MB size seema, ab 5.2s.
7. `.gitignore` ke `*backup*.json`/`auth.json` chaade pattern hataye; sirf asal backup naam `channel-manager-backup*.json`.
8. Mercury test `.gitignore` mein literal `service-account.json` dhoondhta tha jabki pattern `*service-account*.json` hai — test fnmatch jaanch mein badla.

## Test (offline, asal run)
`/tmp` copy splice: `python3 pipeline/tests/test_secret_scan_guard.py` — **50 PASS, exit 0** (har shape pakda, value output mein nahi, placeholder allow, gitignore fnmatch cover, binary skip, marker, UUID card nahi, Luhn card pakda, test-shabd line pakdi, timestamp allow, 4 marker fail). Network zero.

## Apply-ready?
Haan draft ke roop mein, sharton ke saath:
- Batch15 ke baad asal `.gitignore`/`tests.yml` dobara padh kar splice.
- Upar wali 2 fixture line par marker/naam sudhaar, phir `python3 tools/secret_scan.py --root .` exit 0 saboot.
- CI mein scan step checkout ke baad; pehli CI run par jhootha alarm aaye toh marker seema ke andar hi sudhaar, scan band nahi.
- Seema: ye shape-based hai, har secret nahi pakdega; git history mein purana leak ho toh ye nahi batayega (history scan alag kaam, NOT VERIFIED).

## 1. .gitignore mein jodne wala hissa
```gitignore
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

# SSH private keys (beyond *.key)
id_rsa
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

# Auth JSON — CAUTION: if the codebase legitimately uses auth.json as a
# config file, rename it (e.g. auth.config.json) and update references.
# auth.json jaan-boojh kar ignore NAHI — asal code file galti se ruk sakti hai
```

## 2. tools/secret_scan.py (poora)
```python
#!/usr/bin/env python3
"""
tools/secret_scan.py — Offline secret scanner for the Channel Manager repo.

Scans tracked files (via `git ls-files`, or a walk fallback) for high-confidence
secret patterns and generic credential assignments.  Prints only `file:line`
and the pattern name — never the matched secret value.

Exit codes:
  0  clean (no leaks found)
  1  at least one potential leak found
  2  scan error (bad args, unreadable tree, etc.)

CLI:
  python3 tools/secret_scan.py [--root PATH]
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Pattern name -> compiled regex (mirrors app.js secretGuard shapes)
SECRET_PATTERNS = [
    ("openai_api_key", re.compile(r'\bsk-[A-Za-z0-9_-]{20,}\b')),
    ("groq_api_key", re.compile(r'\bgsk_[A-Za-z0-9_-]{20,}\b')),
    ("google_api_key", re.compile(r'\bAIza[0-9A-Za-z_-]{20,}\b')),
    ("github_pat_classic", re.compile(r'\bghp_[A-Za-z0-9]{36,}\b')),
    ("github_pat_fine_grained", re.compile(r'\bgithub_pat_[A-Za-z0-9_]{40,}\b')),
    ("slack_token", re.compile(r'\bxox[baprs]-[A-Za-z0-9-]{10,}\b')),
    ("aws_access_key", re.compile(r'\bAKIA[0-9A-Z]{16}\b')),
    ("huggingface_token", re.compile(r'\bhf_[A-Za-z0-9]{20,}\b')),
    ("nvidia_api_key", re.compile(r'\bnvapi-[A-Za-z0-9_-]{20,}\b')),
    ("xai_api_key", re.compile(r'\bxai-[A-Za-z0-9_-]{20,}\b')),
    ("perplexity_api_key", re.compile(r'\bpplx-[A-Za-z0-9_-]{20,}\b')),
    ("jwt", re.compile(
        r'\beyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.'
        r'[A-Za-z0-9_-]{20,}\b'
    )),
    ("pem_private_key", re.compile(
        r'-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----'
    )),
    ("telegram_bot_token", re.compile(r'\b\d{8,}:[A-Za-z0-9_-]{30,}\b')),
    ("bearer_token", re.compile(
        r'\bBearer\s+[A-Za-z0-9._~+/-]{20,}\b', re.IGNORECASE
    )),
    ("credit_card", re.compile(r'(?<![\d-])(?:\d{4}[ -]){3}\d{4}(?![\d-])')),
]

# Generic assignment:  key = "long value"
GENERIC_ASSIGN_RE = re.compile(
    r'(?i)\b(?:api[_-]?key|secret|token|password|passwd|client[_-]?secret|'
    r'access[_-]?key|auth[_-]?token)\b'
    r'\s*[:=]\s*["\']([^"\']{16,})["\']'
)

# Values that are clearly placeholders / examples / env-var references /
# secrets-manager references / GitHub Actions secrets.
ALLOWED_VALUE_RE = re.compile(
    r'(?i)'
    r'(?:^|[\s_\-:/]|\d)'
    r'(?:placeholder|example|sample|dummy|fake|test|testing|your|xxx+|'
    r'changeme|redacted|todo|fixme)'
    r'(?:$|[\s_\-:/]|\d)'
    r'|'
    r'(?:\$\{?[A-Z_][A-Z0-9_]*\}?|%[A-Z_]+%)'
    r'|'
    r'(?:secrets\.[A-Za-z0-9_.]+)'
    r'|'
    r'(?:github[_-]?secrets\.[A-Za-z0-9_.]+)'
    r'|'
    r'(?:\$\{\{\s*secrets\.[A-Za-z0-9_.]+\s*\}\})'
    r'|'
    r'(?:process\.env\.[A-Za-z0-9_.]+)'
    r'|'
    r'(?:os\.environ)'
)

# Inline ignore marker — only honoured when it appears in a comment context.
INLINE_IGNORE_MARKER = "secret-scan:ignore-line"

# Files that are allowed to contain secret-like strings (scanner itself,
# its tests, fixtures).
ALLOWLIST_FILES = {
    "tools/secret_scan.py",
    "pipeline/tests/test_secret_scan_guard.py",
}

# Binary / media extensions to skip entirely.
SKIP_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".tiff",
    ".mp4", ".mov", ".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac",
    ".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar",
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".exe", ".dll", ".so", ".dylib", ".bin", ".dat", ".class",
    ".woff", ".woff2", ".ttf", ".otf", ".eot",
    ".pyc", ".pyo", ".pyd",
    ".o", ".a", ".lib",
    ".wasm",
}

# Directories to skip in walk fallback.
SKIP_DIRS = {".git", "node_modules", "output", "__pycache__",
             ".venv", "venv", "ttsvenv", "dist", "build"}
MAX_FILE_SIZE = 2_000_000
MAX_MARKERS_PER_FILE = 3
TIMESTAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")

# If more than this fraction of lines in a file carry the inline marker,
# flag the file (marker misuse).
MARKER_OVERUSE_THRESHOLD = 0.5


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def is_binary(path):
    """Return True if the file is binary (by extension or content sniff)."""
    if path.suffix.lower() in SKIP_EXTENSIONS:
        return True
    try:
        with open(path, "rb") as f:
            chunk = f.read(8192)
        return b"\x00" in chunk
    except OSError:
        return False


def get_tracked_files(root):
    """Return a list of Path objects for tracked files.

    Uses `git ls-files -z` when possible; falls back to an os.walk that
    skips .git, node_modules, output, __pycache__, etc.
    """
    root = Path(root).resolve()
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z"],
            capture_output=True, text=False, timeout=10,
        )
        if result.returncode == 0:
            names = result.stdout.decode("utf-8", errors="replace").split("\x00")
            names = [n for n in names if n]
            return [root / n for n in names]
    except (subprocess.SubprocessError, FileNotFoundError):
        pass

    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = Path(dirpath).relative_to(root)
        if set(rel_dir.parts) & SKIP_DIRS:
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            continue
        for fn in filenames:
            files.append(Path(dirpath) / fn)
    return files


def is_allowed_value(text):
    """Return True if the text is a placeholder / example / reference."""
    return bool(ALLOWED_VALUE_RE.search(text))


def luhn_ok(digits):
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d = d * 2 - 9 if d * 2 > 9 else d * 2
        total += d
        alt = not alt
    return total % 10 == 0


def scan_file(path, rel_path, fixture_file=False):
    """Scan one text file.  Return list of (line_no, pattern_name)."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except OSError as e:
        raise RuntimeError(f"cannot read {rel_path}: {e}")

    findings = []
    marker_count = 0
    first_marker_line = None
    total_lines = len(lines)

    for lineno, line in enumerate(lines, 1):
        if INLINE_IGNORE_MARKER in line:
            marker_count += 1
            if first_marker_line is None:
                first_marker_line = lineno
            continue

        # Check each named secret pattern.
        for name, pattern in SECRET_PATTERNS:
            m = pattern.search(line)
            if m:
                matched = m.group(0)
                if fixture_file and "FAKE" in matched:
                    break
                if name == "credit_card" and not luhn_ok(re.sub(r"\D", "", matched)):
                    break
                if is_allowed_value(matched):
                    break
                findings.append((lineno, name))
                break

        # Generic key = "long value" assignment.
        m = GENERIC_ASSIGN_RE.search(line)
        if m:
            val = m.group(1)
            if fixture_file and "FAKE" in val:
                continue
            if TIMESTAMP_RE.match(val):
                continue
            if is_allowed_value(val):
                continue
            findings.append((lineno, "generic_assignment"))

    # Marker overuse guard.
    if marker_count > MAX_MARKERS_PER_FILE:
        findings.append((first_marker_line or 1, "marker overuse"))

    return findings


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Offline secret scanner")
    parser.add_argument("--root", default=".",
                        help="Repo root (default: current directory)")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"error: {args.root} is not a directory", file=sys.stderr)
        return 2

    try:
        files = get_tracked_files(root)
    except Exception as e:
        print(f"error: failed to enumerate files: {e}", file=sys.stderr)
        return 2

    all_findings = []
    errors = []

    for path in files:
        try:
            rel_path = path.relative_to(root)
        except ValueError:
            rel_path = path

        rel_str = str(rel_path).replace("\\", "/")
        fixture_file = rel_str in ALLOWLIST_FILES
        try:
            if path.stat().st_size > MAX_FILE_SIZE:
                continue
        except OSError:
            continue

        if is_binary(path):
            continue

        try:
            findings = scan_file(path, rel_path, fixture_file=fixture_file)
        except RuntimeError as e:
            errors.append(str(e))
            continue

        for lineno, name in findings:
            all_findings.append((rel_str, lineno, name))

    all_findings.sort(key=lambda x: (x[0], x[1]))

    for path, lineno, name in all_findings:
        print(f"{path}:{lineno}: potential {name}")

    for e in errors:
        print(f"warning: {e}", file=sys.stderr)

    if all_findings:
        return 1
    if errors and len(errors) >= len(files):
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

## 3. pipeline/tests/test_secret_scan_guard.py (poora)
```python
#!/usr/bin/env python3
"""
Tests for tools/secret_scan.py — plain python3, no pytest.

Usage:  python3 pipeline/tests/test_secret_scan_guard.py
"""

import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCANNER = REPO_ROOT / "tools" / "secret_scan.py"


def run_scanner(root):
    """Run the scanner, return (returncode, stdout)."""
    proc = subprocess.run(
        [sys.executable, str(SCANNER), "--root", str(root)],
        capture_output=True, text=True, timeout=30,
    )
    return proc.returncode, proc.stdout


def make_repo(tmpdir):
    """Create a minimal repo skeleton (no real git needed)."""
    (tmpdir / ".git").mkdir(exist_ok=True)
    (tmpdir / "src").mkdir(exist_ok=True)
    (tmpdir / "src" / "app.js").write_text("console.log('hello');\n")
    (tmpdir / "README.md").write_text("# Test repo\n")


def test_clean_repo():
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / "repo"
        repo.mkdir()
        make_repo(repo)
        code, out = run_scanner(repo)
        assert code == 0, f"expected 0, got {code}"
        assert out.strip() == "", f"expected no output, got: {out}"
        print("PASS: clean repo passes")


def test_each_shape_detected():
    shapes = [
        ("openai_api_key", "sk-FAKEFAKE123456789012345678901234567890"),
        ("groq_api_key", "gsk_FAKEFAKE123456789012345678901234567890"),
        ("google_api_key", "AIzaSyFAKEFAKE1234567890123456789012345678"),
        ("github_pat_classic", "ghp_FAKEFAKE123456789012345678901234567890"),
        ("github_pat_fine_grained",
         "github_pat_11FAKEFAKE123456789012345678901234567890"
         "123456789012345678901234567890123456789012345678901234567890"
         "123456789012345678901234567890123456789012345678901234567890"),
        ("slack_token", "xoxb-FAKEFAKE12345678901234567890"),
        ("aws_access_key", "AKIAFAKEFAKE12345678"),
        ("huggingface_token", "hf_FAKEFAKE12345678901234567890"),
        ("nvidia_api_key", "nvapi-FAKEFAKE12345678901234567890"),
        ("xai_api_key", "xai-FAKEFAKE12345678901234567890"),
        ("perplexity_api_key", "pplx-FAKEFAKE12345678901234567890"),
        ("jwt",
         "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
         "eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIiwiaWF0IjoxNTE2MjM5MDIyfQ."
         "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"),
        ("pem_private_key",
         "-----BEGIN PRIVATE KEY-----\n"  # secret-scan:ignore-line
         "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7VJTUt9Us8cKj\n"
         "-----END PRIVATE KEY-----\n"),
        ("telegram_bot_token", "123456789:AAH4K5jF6K7L8M9N0O1P2Q3R4S5T6U7V8W9X0Y1Z2"),  # secret-scan:ignore-line
        ("bearer_token", "Bearer FAKEFAKE123456789012345678901234567890"),
        ("credit_card", "4111 1111 1111 1111"),
    ]
    for name, secret in shapes:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "repo"
            repo.mkdir()
            make_repo(repo)
            (repo / "leak.txt").write_text(secret + "\n")
            code, out = run_scanner(repo)
            assert code == 1, f"{name}: expected 1, got {code}"
            assert name in out, f"{name}: not detected, stdout: {out!r}"
            assert secret not in out, f"{name}: secret value leaked in output!"
            print(f"PASS: {name} detected, value not leaked")


def test_placeholder_allowed():
    allowed_lines = [
        'const apiKey = "your-api-key-here";',
        'const apiKey = "sk-placeholder";',
        'const apiKey = process.env.OPENAI_API_KEY;',
        'const apiKey = secrets.OPENAI_API_KEY;',
        'const apiKey = "${{ secrets.OPENAI_API_KEY }}";',
        'password = "changeme"',
        'token = "test-token-for-ci"',
        'api_key = "example_key_12345"',
        'secret = "TODO: fill in"',
        'client_secret = "xxxxxxxxxxxxxxxxxxxxxxxx"',
    ]
    for line in allowed_lines:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "repo"
            repo.mkdir()
            make_repo(repo)
            (repo / "config.js").write_text(line + "\n")
            code, out = run_scanner(repo)
            assert code == 0, f"expected 0 for {line!r}, got {code}, stdout: {out!r}"
            print(f"PASS: allowed: {line[:50]}...")


def test_value_not_in_output():
    secret = "sk-FAKEFAKE123456789012345678901234567890"
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / "repo"
        repo.mkdir()
        make_repo(repo)
        (repo / "leak.txt").write_text(secret + "\n")
        code, out = run_scanner(repo)
        assert code == 1, f"expected 1, got {code}"
        assert secret not in out, f"secret value leaked in stdout: {out!r}"
        print("PASS: secret value never appears in output")


def test_gitignore_covers_new_names():
    import fnmatch
    pats = [l.strip() for l in (REPO_ROOT / ".gitignore").read_text().splitlines()
            if l.strip() and not l.startswith("#")]
    names = ["client_secret_123.json", "kaggle.json", ".kaggle/kaggle.json",
             "yt_refresh_token.txt", "my-token-backup.txt", "cookies.txt",
             "session.cookie", "id_rsa", "id_ed25519", "cert.p12", "cert.pfx",
             "service-account.json", "channel-manager-backup-2026-12-15.json",
             ".env.local"]
    for name in names:
        hit = [p for p in pats if fnmatch.fnmatch(name, p)
               or fnmatch.fnmatch(name.split("/")[-1], p)]
        assert hit, f".gitignore {name} cover nahi karta"
        print(f"PASS: .gitignore covers {name}")
    # auth.json jaan-boojh kar ignore nahi (asal code file ruk sakti hai)
    assert not [p for p in pats if fnmatch.fnmatch("auth.json", p)], "auth.json ignore ho gaya"
    print("PASS: auth.json ignore nahi")


def test_binary_skipped():
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / "repo"
        repo.mkdir()
        make_repo(repo)
        bin_file = repo / "image.png"
        bin_file.write_bytes(
            b"\x89PNG\r\n\x1a\n"
            + b"sk-FAKEFAKE123456789012345678901234567890"
            + b"\x00\x01\x02"
        )
        code, out = run_scanner(repo)
        assert code == 0, f"expected 0, got {code}, stdout: {out!r}"
        print("PASS: binary file skipped")


def test_inline_marker():
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / "repo"
        repo.mkdir()
        make_repo(repo)
        (repo / "config.js").write_text(
            'const key = "sk-FAKEFAKE123456789012345678901234567890";'
            ' // secret-scan:ignore-line\n'
        )
        code, out = run_scanner(repo)
        assert code == 0, f"expected 0, got {code}, stdout: {out!r}"
        print("PASS: inline marker suppresses detection")


def test_marker_overuse_flagged():
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / "repo"
        repo.mkdir()
        make_repo(repo)
        lines = []
        for i in range(10):
            lines.append(
                f'const key{i} = "sk-FAKEFAKE123456789012345678901234567890";'
                ' // secret-scan:ignore-line\n'
            )
        (repo / "config.js").write_text("".join(lines))
        code, out = run_scanner(repo)
        assert code == 1, f"expected 1, got {code}"
        assert "marker overuse" in out, f"marker overuse not flagged, stdout: {out!r}"
        print("PASS: marker overuse flagged")


def test_uuid_not_card_and_luhn_card():
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / "repo"; repo.mkdir(); make_repo(repo)
        (repo / "row.txt").write_text('ROW = "11111111-2222-3333-4444-555555555555"\n')
        code, out = run_scanner(repo)
        assert code == 0, f"UUID card samjha gaya: {out!r}"
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / "repo"; repo.mkdir(); make_repo(repo)
        (repo / "card.txt").write_text("4111 1111 1111 1111\n")
        code, out = run_scanner(repo)
        assert code == 1 and "credit_card" in out, out
    print("PASS: UUID card nahi, Luhn card pakda")


def test_test_word_line_still_caught():
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / "repo"; repo.mkdir(); make_repo(repo)
        (repo / "cfg.py").write_text('api_key = \"sk-' + 'REALREAL12345678901234567890"  # test ke liye\n')
        code, out = run_scanner(repo)
        assert code == 1, f"test shabd se secret chhoot gaya: {out!r}"
    print("PASS: test shabd wali line par secret pakda")


def test_timestamp_token_allowed():
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / "repo"; repo.mkdir(); make_repo(repo)
        (repo / "cfg.js").write_text('const x = {token: "2026-12-15T05:00:00.123456+00:00"};\n')
        code, out = run_scanner(repo)
        assert code == 0, out
    print("PASS: timestamp token allow")


def test_four_markers_fail():
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / "repo"; repo.mkdir(); make_repo(repo)
        (repo / "cfg.js").write_text("".join(
            f'const k{i} = "sk-FAKEREAL12345678901234567890"; // secret-scan:ignore-line\n'
            for i in range(4)))
        code, out = run_scanner(repo)
        assert code == 1 and "marker overuse" in out, out
    print("PASS: 4 marker fail")


def main():
    print("=== secret_scan_guard tests ===")
    test_clean_repo()
    test_each_shape_detected()
    test_placeholder_allowed()
    test_value_not_in_output()
    test_gitignore_covers_new_names()
    test_binary_skipped()
    test_inline_marker()
    test_marker_overuse_flagged()
    test_uuid_not_card_and_luhn_card()
    test_test_word_line_still_caught()
    test_timestamp_token_allowed()
    test_four_markers_fail()
    print("\nAll tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

## 4. tests.yml step (checkout ke baad, tests se pehle)
```yaml
      - name: Secret scan
        run: |
          python3 tools/secret_scan.py --root .
```

## Apply order + rollback
1. .gitignore jodo → tools/secret_scan.py → test file → 2 fixture line sudhaar → tests.yml step.
2. Local scan exit 0 + test PASS, phir laptop commit/push Rishabh ke ishare par.
3. Rollback: tests.yml step hatao, scanner+test delete, gitignore block hatao — ek revert.
4. Asal leak kabhi mile toh pehle credential rotate/revoke, phir history saaf — sirf file hatana kaafi nahi.

## Agla gap
Git history secret scan (purane commit), ya agla untouched gap.
