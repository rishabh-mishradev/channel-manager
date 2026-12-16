# Mercury — secret_scan.py hardening draft (15 Dec 2026, naya cycle draft 4/10)

Gap: `tools/secret_scan.py` par dedicated semantic hardening pehle nahi tha (sirf secret-leak-guard draft tha); yahi scanner CI mein fail bhi hua tha. Asal pipeline apply **nahi** kiya.

## Probe se sabit chook (asal code, offline, fake shape)
1. Env-style bina-quote assignment miss: `API_KEY=Zx9Qw8Er7Ty6Ui5Op4As3Df2Gh1Jk` -> koi finding nahi.
2. URL userinfo password miss: `https://admin:FAKESecretPass99@example.com/x` -> nahi.
3. Marker string literal ke andar ho toh poori line chhup jati thi (comment-context shart code mein thi hi nahi).
4. Concat `k="gsk_" + "<30>"` aur backtick assignment miss.
5. Amex 4-6-5 aur `sbp_<40 hex>` miss.
6. Ek line mein sirf pehla pattern; allowed pehla match dusra asal secret chhupa sakta tha.
7. >2MB / NUL-wali file main() mein chup-chaap skip, warning nahi.

## Mercury
Low, max 65536, ek-ek call. Pehli call 60,541 token ka draft service restart mein /tmp ke saath gaya; sudhaar-round ka nateeja anjaan raha. Dusri call 58,344 token, finish stop — neeche wahi verbatim hai. False-positive shartein (env-style sirf UPPER_SNAKE line-start, placeholder URL password allow, FAKE per-match) prompt mein pehle se di gayin, kyunki pehla draft asal repo par 200 finding (purana 6) de raha tha.

## Overlay jaanch (asal code untouched, network-zero)
- Draft test 26/26 PASS, 2 test-bug sudhaar ke baad: SBP_HEX 38 akshar tha (regex 40 maangta hai); marker test mein marker alag line par tha, asal vyavhaar same-line suppression hai.
- Muse probe dobara: env/url/marker-string/concat/backtick/amex/sbp40 sab pakde; prose .md nahi, FAKE .md allow + .py flag, test-PAN .md allow — sahi.
- Asal repo scan milan: purana 13 line, naya 49 line. Naye zyadaatar fixture/.md mein quoted shape hain jinke value mein FAKE nahi — naye pattern (url_userinfo/env_assignment) par fixture/.md chhoot apply lane ko badhani hogi, ya fixture FAKE wale karne honge.
- Asal false positive: `pipeline/nightly_report.py` regex-code line env_assignment, aur comment example `user:pass@host` url_userinfo — apply lane env pattern ko code-assignment se alag kare aur `pass` placeholder allow kare.

## Behaviour / apply notes
- Naye pattern naam: env_assignment, url_userinfo_password, supabase_key.
- Marker sirf comment context (#, //, <!--) mein suppress karega.
- main() badi/binary file par stderr warning; exit code contract barkarar.
- Apply se pehle upar wale false-positive sudhaar lazmi, warna CI laal rahegi.

## NOT VERIFIED
Asal CI run, Windows, asal secret shape (jaanch sirf fake shape se). Kuch post/push/deploy/network nahi, posting taale band.

---

## Mercury jawab (verbatim)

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
    # 4-4-4-4 and Amex 4-6-5
    ("credit_card", re.compile(
        r'(?<![\d-])(?:(?:\d{4}[ -]){3}\d{4}|\d{4}[ -]\d{6}[ -]\d{5})(?![\d-])'
    )),
    ("supabase_key", re.compile(r'\bsbp_[0-9a-f]{40}\b')),
]

# Generic assignment:  key = "long value"  (single/double/backtick quotes)
GENERIC_ASSIGN_RE = re.compile(
    r'(?i)\b(?:api[_-]?key|secret|token|password|passwd|client[_-]?secret|'
    r'access[_-]?key|auth[_-]?token)\b'
    r'\s*[:=]\s*'
    r'["\'`]([^"\'`]{16,})["\'`]'
)

# Env-style unquoted assignment:  KEY=value  at line start (optional export)
ENV_ASSIGN_RE = re.compile(
    r'^\s*(?:export\s+)?([A-Z][A-Z0-9_]{2,})\s*=\s*'
    r'([^"\'\s#][^\s#]*)\s*(?:#.*)?$'
)

# Keys that indicate a secret value
ENV_SECRET_KEY_RE = re.compile(
    r'(?:API[_-]?KEY|SECRET|TOKEN|PASSWORD|PASSWD|AUTH|ACCESS[_-]?KEY|'
    r'ACCESS[_-]?TOKEN|CLIENT[_-]?SECRET|PRIVATE[_-]?KEY)',
    re.IGNORECASE
)

# URL userinfo password:  scheme://user:password@host
URL_USERINFO_RE = re.compile(
    r'://[^/\s:@]+:([^@\s]+)@'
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
    r'|'
    r'(?:\bpass\b|\bpassword\b)'
)

# Inline ignore marker — only honoured when it appears in a comment context.
INLINE_IGNORE_MARKER = "secret-scan:ignore-line"

# Files that are allowed to contain secret-like strings (scanner itself,
# its tests, fixtures).
ALLOWLIST_FILES = {
    "tools/secret_scan.py",
    "pipeline/tests/test_secret_scan_guard.py",
}

# Test fixture files: inmein sirf wohi secret-shape allow hai jiske matched
# value mein saaf "FAKE" likha ho (scan_file ki shart). Bina FAKE wala
# shape test file mein bhi pakda jayega, aur asal code file mein FAKE
# wala shape bhi pakda jayega — chhoot sirf nakli fixture tak hai.
FIXTURE_PATH_RE = re.compile(
    r"^(?:pipeline/tests/test_[^/]+\.py|tests/[^/]+\.test\.js)$"
)


def is_fixture_file(rel_str):
    """Return True for scanner/test fixture files (FAKE-only chhoot)."""
    return rel_str in ALLOWLIST_FILES or bool(FIXTURE_PATH_RE.match(rel_str))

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
# Jaane-maane payment test card number (public test PAN, asal card nahi)
TEST_PANS = {"4111111111111111", "4242424242424242", "378282246310005"}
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


def _marker_in_comment(line):
    """Return True if the ignore marker appears in a comment context."""
    idx = line.find(INLINE_IGNORE_MARKER)
    if idx == -1:
        return False

    comment_positions = []
    i = 0
    n = len(line)
    in_single = False
    in_double = False
    in_backtick = False

    while i < n:
        ch = line[i]

        if ch == "'" and not in_double and not in_backtick:
            in_single = not in_single
            i += 1
            continue
        if ch == '"' and not in_single and not in_backtick:
            in_double = not in_double
            i += 1
            continue
        if ch == '`' and not in_single and not in_double:
            in_backtick = not in_backtick
            i += 1
            continue

        if (in_single or in_double) and ch == '\\' and i + 1 < n:
            i += 2
            continue

        if not in_single and not in_double and not in_backtick:
            if ch == '#':
                comment_positions.append((i, n))
                break
            if ch == '/' and i + 1 < n and line[i + 1] == '/':
                comment_positions.append((i, n))
                break
            if ch == '<' and i + 3 < n and line[i:i + 4] == '<!--':
                end = line.find('-->', i + 4)
                if end == -1:
                    end = n
                else:
                    end += 3
                comment_positions.append((i, end))
                i = end
                continue

        i += 1

    for start, end in comment_positions:
        if start <= idx < end:
            return True

    return False


def _line_has_real_secret(line):
    """Return True if the line contains a real (non-FAKE, non-placeholder) secret."""
    for _, pattern in SECRET_PATTERNS:
        for m in pattern.finditer(line):
            matched = m.group(0)
            if "FAKE" not in matched and not is_allowed_value(matched):
                return True

    for m in GENERIC_ASSIGN_RE.finditer(line):
        val = m.group(1)
        if "FAKE" not in val and not is_allowed_value(val) and not TIMESTAMP_RE.match(val):
            return True

    env_m = ENV_ASSIGN_RE.match(line)
    if env_m:
        key, raw_value = env_m.group(1), env_m.group(2)
        value = raw_value.strip('"\'`')
        if ENV_SECRET_KEY_RE.search(key) and len(value) >= 16:
            if not is_allowed_value(value) and not TIMESTAMP_RE.match(value):
                if not any(pattern.search(value) for _, pattern in SECRET_PATTERNS):
                    if "FAKE" not in value:
                        return True

    for um in URL_USERINFO_RE.finditer(line):
        password = um.group(1)
        if len(password) >= 8 and not is_allowed_value(password):
            if "FAKE" not in password:
                return True

    return False


def _extract_concatenations(line):
    """Extract concatenated string literal values from a line."""
    results = []
    tokens = []
    for m in re.finditer(r'["\'`]([^"\'`]{1,})["\'`]', line):
        tokens.append((m.start(), m.end(), m.group(1)))

    i = 0
    while i < len(tokens):
        group = [tokens[i][2]]
        j = i
        while j < len(tokens) - 1:
            between = line[tokens[j][1]:tokens[j + 1][0]]
            if '+' in between:
                group.append(tokens[j + 1][2])
                j += 1
            else:
                break
        if len(group) > 1:
            results.append(''.join(group))
        i = j + 1

    return results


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
    rel_str = str(rel_path).replace("\\", "/")
    is_md = rel_str.endswith(".md")

    for lineno, line in enumerate(lines, 1):
        # Inline ignore marker — only honoured in comment context.
        if _marker_in_comment(line):
            if is_md:
                real = _line_has_real_secret(line)
                if not real:
                    continue
            marker_count += 1
            if first_marker_line is None:
                first_marker_line = lineno
            continue

        line_findings = []

        # Named secret patterns — check ALL matches, not just the first.
        for name, pattern in SECRET_PATTERNS:
            for m in pattern.finditer(line):
                matched = m.group(0)
                if "FAKE" in matched and (fixture_file or is_md):
                    continue
                if "FAKE" in matched:
                    line_findings.append((name, matched))
                    continue
                if name == "credit_card" and (fixture_file or is_md) and \
                        re.sub(r"\D", "", matched) in TEST_PANS:
                    continue
                if name == "credit_card" and not luhn_ok(re.sub(r"\D", "", matched)):
                    continue
                if is_allowed_value(matched):
                    continue
                line_findings.append((name, matched))

        # Generic key = "long value" assignment — check ALL matches.
        for m in GENERIC_ASSIGN_RE.finditer(line):
            val = m.group(1)
            matches_named = any(pattern.search(val) for _, pattern in SECRET_PATTERNS)
            if not matches_named:
                if "FAKE" in val and (fixture_file or is_md):
                    pass
                elif "FAKE" in val:
                    line_findings.append(("generic_assignment", val))
                elif TIMESTAMP_RE.match(val):
                    pass
                elif is_allowed_value(val):
                    pass
                elif is_md and val.islower() and re.search(r'[\s-]', val):
                    pass  # prose-like value in markdown
                else:
                    line_findings.append(("generic_assignment", val))

        # Env-style unquoted assignment.
        env_m = ENV_ASSIGN_RE.match(line)
        if env_m:
            key, raw_value = env_m.group(1), env_m.group(2)
            value = raw_value.strip('"\'`')
            if ENV_SECRET_KEY_RE.search(key) and len(value) >= 16:
                if not is_allowed_value(value) and not TIMESTAMP_RE.match(value):
                    if not any(pattern.search(value) for _, pattern in SECRET_PATTERNS):
                        if not ("FAKE" in value and (fixture_file or is_md)):
                            line_findings.append(("env_assignment", value))

        # URL userinfo password.
        for um in URL_USERINFO_RE.finditer(line):
            password = um.group(1)
            if len(password) >= 8 and not is_allowed_value(password):
                if not ("FAKE" in password and (fixture_file or is_md)):
                    line_findings.append(("url_userinfo_password", password))

        # Concatenated string literals.
        for joined in _extract_concatenations(line):
            for name, pattern in SECRET_PATTERNS:
                if pattern.search(joined):
                    if "FAKE" in joined and (fixture_file or is_md):
                        continue
                    if "FAKE" in joined:
                        line_findings.append((name, joined))
                        continue
                    if name == "credit_card" and (fixture_file or is_md) and \
                            re.sub(r"\D", "", joined) in TEST_PANS:
                        continue
                    if name == "credit_card" and not luhn_ok(re.sub(r"\D", "", joined)):
                        continue
                    if is_allowed_value(joined):
                        continue
                    line_findings.append((name, joined))

        # Deduplicate findings for this line.
        seen = set()
        for name, matched in line_findings:
            if (name, matched) not in seen:
                seen.add((name, matched))
                findings.append((lineno, name))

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
    warned = set()

    for path in files:
        try:
            rel_path = path.relative_to(root)
        except ValueError:
            rel_path = path

        rel_str = str(rel_path).replace("\\", "/")
        fixture_file = is_fixture_file(rel_str)

        try:
            size = path.stat().st_size
            if size > MAX_FILE_SIZE:
                if rel_str not in warned:
                    print(
                        f"warning: skipping {rel_str}: file size {size} "
                        f"exceeds {MAX_FILE_SIZE} bytes",
                        file=sys.stderr,
                    )
                    warned.add(rel_str)
                continue
        except OSError:
            continue

        if is_binary(path):
            if rel_str not in warned:
                print(f"warning: skipping {rel_str}: binary file", file=sys.stderr)
                warned.add(rel_str)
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

---

## (b) Test script

```python
#!/usr/bin/env python3
"""Tests for hardened tools/secret_scan.py."""

import io
import os
import re
import sys
import tempfile
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from tools.secret_scan import (
    is_fixture_file,
    is_binary,
    get_tracked_files,
    is_allowed_value,
    luhn_ok,
    scan_file,
    main,
)

GROQ_30 = "abcdefghijklmnopqrstuvwxyz1234"  # 30 chars
GROQ_KEY = "gsk_" + GROQ_30
SBP_HEX = "a1b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3"
FAKE_GROQ = "gsk_FAKE" + GROQ_30[5:]


def write_temp_file(content, suffix=".txt"):
    fd, path = tempfile.mkstemp(suffix=suffix)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(content)
    return Path(path)


# ---------------------------------------------------------------------------
# Gap tests
# ---------------------------------------------------------------------------

def test_env_unquoted_assignment():
    p = write_temp_file("API_KEY=Zx9Qw8Er7Ty6Ui5Op4As3Df2Gh1Jk\n")
    findings = scan_file(p, Path("test.txt"))
    assert any(name == "env_assignment" for _, name in findings), \
        f"Expected env_assignment finding, got {findings}"
    print("PASS: env-style unquoted assignment detected")


def test_url_userinfo_password():
    p = write_temp_file("https://admin:FAKESecretPass99@example.com/x\n")
    findings = scan_file(p, Path("test.txt"))
    assert any(name == "url_userinfo_password" for _, name in findings), \
        f"Expected url_userinfo_password finding, got {findings}"
    print("PASS: URL userinfo password detected")


def test_marker_in_string_does_not_suppress():
    line = f'x="secret-scan:ignore-line"; k="{GROQ_KEY}"\n'
    p = write_temp_file(line)
    findings = scan_file(p, Path("test.txt"))
    assert any(name == "groq_api_key" for _, name in findings), \
        f"Expected groq_api_key finding, got {findings}"
    print("PASS: marker inside string literal does not suppress line")


def test_concatenation_detected():
    line = f'k = "gsk_" + "{GROQ_30}"\n'
    p = write_temp_file(line)
    findings = scan_file(p, Path("test.txt"))
    assert any(name == "groq_api_key" for _, name in findings), \
        f"Expected groq_api_key finding from concatenation, got {findings}"
    print("PASS: concatenated string literal detected")


def test_backtick_assignment():
    line = "api_key = `FAKEQw8Er7Ty6Ui5Op4As3Df2`\n"
    p = write_temp_file(line)
    findings = scan_file(p, Path("test.txt"))
    assert any(name == "generic_assignment" for _, name in findings), \
        f"Expected generic_assignment finding, got {findings}"
    print("PASS: backtick-quoted assignment detected")


def test_amex_4_6_5():
    p = write_temp_file("3782 822463 10005\n")
    findings = scan_file(p, Path("test.txt"))
    assert any(name == "credit_card" for _, name in findings), \
        f"Expected credit_card finding for Amex 4-6-5, got {findings}"
    print("PASS: Amex 4-6-5 credit card detected")


def test_supabase_key():
    p = write_temp_file(f"sbp_{SBP_HEX}\n")
    findings = scan_file(p, Path("test.txt"))
    assert any(name == "supabase_key" for _, name in findings), \
        f"Expected supabase_key finding, got {findings}"
    print("PASS: Supabase sbp_ key detected")


def test_multiple_patterns_per_line():
    line = f'foo = "placeholder"; bar = "{GROQ_KEY}"\n'
    p = write_temp_file(line)
    findings = scan_file(p, Path("test.txt"))
    names = {name for _, name in findings}
    assert "groq_api_key" in names, f"Expected groq_api_key finding, got {findings}"
    print("PASS: allowed first match does not hide second real secret")


def test_main_warns_on_large_file():
    with tempfile.TemporaryDirectory() as tmpdir:
        large_file = Path(tmpdir) / "large.txt"
        with open(large_file, "w") as f:
            f.write("x" * (2_000_001))
        stderr = io.StringIO()
        with patch("sys.argv", ["secret_scan.py", "--root", tmpdir]):
            with redirect_stderr(stderr):
                exit_code = main()
        assert exit_code == 0, f"Expected exit code 0, got {exit_code}"
        assert "skipping" in stderr.getvalue(), \
            f"Expected warning in stderr, got: {stderr.getvalue()}"
        print("PASS: main() warns on large file skip")


def test_main_warns_on_binary_file():
    with tempfile.TemporaryDirectory() as tmpdir:
        binary_file = Path(tmpdir) / "binary.bin"
        with open(binary_file, "wb") as f:
            f.write(b"\x00\x01\x02\x03")
        stderr = io.StringIO()
        with patch("sys.argv", ["secret_scan.py", "--root", tmpdir]):
            with redirect_stderr(stderr):
                exit_code = main()
        assert exit_code == 0, f"Expected exit code 0, got {exit_code}"
        assert "binary" in stderr.getvalue(), \
            f"Expected warning in stderr, got: {stderr.getvalue()}"
        print("PASS: main() warns on binary file skip")


# ---------------------------------------------------------------------------
# No-false-positive tests
# ---------------------------------------------------------------------------

def test_prose_not_flagged():
    p = write_temp_file('token: "some-long-hyphenated-words"\n', suffix=".md")
    findings = scan_file(p, Path("test.md"))
    assert len(findings) == 0, f"Expected no findings for prose, got {findings}"
    print("PASS: prose in markdown not flagged")


def test_url_without_password_not_flagged():
    p = write_temp_file("https://example.com/x\n")
    findings = scan_file(p, Path("test.txt"))
    assert len(findings) == 0, f"Expected no findings for URL without password, got {findings}"
    print("PASS: URL without password not flagged")


def test_placeholder_password_not_flagged():
    p = write_temp_file("https://admin:password@example.com/x\n")
    findings = scan_file(p, Path("test.txt"))
    assert len(findings) == 0, f"Expected no findings for placeholder password, got {findings}"
    print("PASS: placeholder password not flagged")


def test_env_var_ref_not_flagged():
    p = write_temp_file("API_KEY=${MY_KEY}\n")
    findings = scan_file(p, Path("test.txt"))
    assert len(findings) == 0, f"Expected no findings for ${{VAR}} ref, got {findings}"
    print("PASS: ${VAR} reference not flagged")


def test_secrets_ref_not_flagged():
    p = write_temp_file("API_KEY=secrets.my_key\n")
    findings = scan_file(p, Path("test.txt"))
    assert len(findings) == 0, f"Expected no findings for secrets.X ref, got {findings}"
    print("PASS: secrets.X reference not flagged")


def test_timestamp_not_flagged():
    p = write_temp_file("timestamp=2024-01-15T10:30:00\n")
    findings = scan_file(p, Path("test.txt"))
    assert len(findings) == 0, f"Expected no findings for timestamp, got {findings}"
    print("PASS: timestamp not flagged")


def test_hindi_text_not_flagged():
    p = write_temp_file("कृपया अपनी कुंजी दर्ज करें\n")
    findings = scan_file(p, Path("test.txt"))
    assert len(findings) == 0, f"Expected no findings for Hindi text, got {findings}"
    print("PASS: Hindi/Devanagari text not flagged")


def test_normal_code_not_flagged():
    p = write_temp_file("def foo():\n    return 42\n")
    findings = scan_file(p, Path("test.py"))
    assert len(findings) == 0, f"Expected no findings for normal code, got {findings}"
    print("PASS: normal code not flagged")


def test_marker_in_comment_suppresses():
    line = f"# secret-scan:ignore-line\nk = \"{GROQ_KEY}\"\n"
    p = write_temp_file(line)
    findings = scan_file(p, Path("test.txt"))
    assert len(findings) == 0, f"Expected no findings when marker in comment, got {findings}"
    print("PASS: marker in comment suppresses line")


# ---------------------------------------------------------------------------
# FAKE rule tests
# ---------------------------------------------------------------------------

def test_fake_in_fixture_allowed():
    p = write_temp_file(f'k = "{FAKE_GROQ}"\n')
    findings = scan_file(p, Path("pipeline/tests/test_fixture.py"), fixture_file=True)
    assert len(findings) == 0, f"Expected no findings for FAKE in fixture, got {findings}"
    print("PASS: FAKE shape allowed in fixture file")


def test_fake_in_real_code_flagged():
    p = write_temp_file(f'k = "{FAKE_GROQ}"\n')
    findings = scan_file(p, Path("src/app.py"))
    assert any(name == "groq_api_key" for _, name in findings), \
        f"Expected groq_api_key finding for FAKE in real code, got {findings}"
    print("PASS: FAKE shape flagged in real code")


def test_test_pan_in_fixture_allowed():
    p = write_temp_file("4111 1111 1111 1111\n")
    findings = scan_file(p, Path("pipeline/tests/test_fixture.py"), fixture_file=True)
    assert len(findings) == 0, f"Expected no findings for test PAN in fixture, got {findings}"
    print("PASS: test PAN allowed in fixture file")


def test_test_pan_in_real_code_flagged():
    p = write_temp_file("4111 1111 1111 1111\n")
    findings = scan_file(p, Path("src/app.py"))
    assert any(name == "credit_card" for _, name in findings), \
        f"Expected credit_card finding for test PAN in real code, got {findings}"
    print("PASS: test PAN flagged in real code")


# ---------------------------------------------------------------------------
# Helper function tests
# ---------------------------------------------------------------------------

def test_is_allowed_value():
    assert is_allowed_value("placeholder")
    assert is_allowed_value("example")
    assert is_allowed_value("changeme")
    assert is_allowed_value("your-key-here")
    assert is_allowed_value("pass")
    assert is_allowed_value("password")
    assert is_allowed_value("${MY_KEY}")
    assert is_allowed_value("secrets.my_key")
    assert not is_allowed_value("Zx9Qw8Er7Ty6Ui5Op4As3Df2Gh1Jk")
    assert not is_allowed_value("password123")
    print("PASS: is_allowed_value handles placeholders")


def test_luhn_ok():
    assert luhn_ok("4111111111111111")
    assert luhn_ok("378282246310005")
    assert not luhn_ok("1234567890123456")
    print("PASS: luhn_ok validates card numbers")


def test_is_fixture_file():
    assert is_fixture_file("tools/secret_scan.py")
    assert is_fixture_file("pipeline/tests/test_secret_scan_guard.py")
    assert is_fixture_file("pipeline/tests/test_foo.py")
    assert is_fixture_file("tests/foo.test.js")
    assert not is_fixture_file("src/app.py")
    assert not is_fixture_file("README.md")
    print("PASS: is_fixture_file detects fixture paths")


def test_main_exit_codes():
    # Clean repo -> 0
    with tempfile.TemporaryDirectory() as tmpdir:
        (Path(tmpdir) / "clean.txt").write_text("hello world\n")
        with patch("sys.argv", ["secret_scan.py", "--root", tmpdir]):
            assert main() == 0
    # Repo with findings -> 1
    with tempfile.TemporaryDirectory() as tmpdir:
        (Path(tmpdir) / "leak.txt").write_text(f"k = \"{GROQ_KEY}\"\n")
        with patch("sys.argv", ["secret_scan.py", "--root", tmpdir]):
            assert main() == 1
    # Invalid root -> 2
    with patch("sys.argv", ["secret_scan.py", "--root", "/nonexistent"]):
        assert main() == 2
    print("PASS: main() exit codes 0/1/2")


if __name__ == "__main__":
    test_env_unquoted_assignment()
    test_url_userinfo_password()
    test_marker_in_string_does_not_suppress()
    test_concatenation_detected()
    test_backtick_assignment()
    test_amex_4_6_5()
    test_supabase_key()
    test_multiple_patterns_per_line()
    test_main_warns_on_large_file()
    test_main_warns_on_binary_file()
    test_prose_not_flagged()
    test_url_without_password_not_flagged()
    test_placeholder_password_not_flagged()
    test_env_var_ref_not_flagged()
    test_secrets_ref_not_flagged()
    test_timestamp_not_flagged()
    test_hindi_text_not_flagged()
    test_normal_code_not_flagged()
    test_marker_in_comment_suppresses()
    test_fake_in_fixture_allowed()
    test_fake_in_real_code_flagged()
    test_test_pan_in_fixture_allowed()
    test_test_pan_in_real_code_flagged()
    test_is_allowed_value()
    test_luhn_ok()
    test_is_fixture_file()
    test_main_exit_codes()
    print("ALL TESTS PASSED")
```

---

## (c) Behaviour changes

| # | Change | Rationale |
|---|--------|-----------|
| 1 | **Env-style unquoted assignment detection** — new `ENV_ASSIGN_RE` + `ENV_SECRET_KEY_RE`; flags `API_KEY=Zx9Qw8Er7Ty6Ui5Op4As3Df2Gh1Jk` (key must be UPPER_SNAKE_CASE at line start, optional `export`, value ≥16 chars, not a placeholder, not matching a named pattern). | Gap 1 |
| 2 | **URL userinfo password detection** — new `URL_USERINFO_RE`; flags `https://admin:FAKESecretPass99@example.com/x`. Placeholder passwords (`pass`, `password`, `example`, `xxx`, `changeme`, `your-*`) are allowed via updated `is_allowed_value`. | Gap 2 |
| 3 | **Ignore marker only honoured in comment context** — new `_marker_in_comment()` uses a lightweight string-literal state machine to detect `#`, `//`, `<!--` comments outside quotes. `x="secret-scan:ignore-line"` no longer suppresses the line. | Gap 3 |
| 4 | **Concatenation detection** — new `_extract_concatenations()` joins adjacent string literals separated by `+` and checks the joined value against all named patterns. | Gap 4 |
| 5 | **Backtick-quoted assignment support** — `GENERIC_ASSIGN_RE` now accepts `` ` `` as a quote character. | Gap 4 |
| 6 | **Amex 4-6-5 credit card pattern** — `credit_card` regex extended to match `\d{4}[ -]\d{6}[ -]\d{5}` (Luhn still enforced). | Gap 5 |
| 7 | **Supabase `sbp_` key pattern** — new `supabase_key` pattern: `sbp_[0-9a-f]{40}`. | Gap 5 |
| 8 | **All named patterns checked per line** — replaced `pattern.search()` + `break` with `pattern.finditer()` over all patterns; each match is independently judged (FAKE, placeholder, Luhn, test-PAN). | Gap 6 |
| 9 | **All generic assignments checked per line** — replaced `GENERIC_ASSIGN_RE.search()` with `finditer()` so an allowed first match cannot hide a second real secret. | Gap 6 |
| 10 | **main() warns on stderr for skipped files** — files >2MB or binary are reported via `warning: skipping …` on stderr instead of silently skipped. Exit-code contract unchanged (clean repo still returns 0). | Gap 7 |
| 11 | **Prose guard in markdown** — generic assignment values that are all-lowercase and contain spaces/hyphens are not flagged in `.md` files. | False-positive constraint |
| 12 | **`is_allowed_value` extended** — added `pass` and `password` as standalone placeholder words (word-boundary anchored). | False-positive constraint |
| 13 | **FAKE rules per match** — FAKE shapes are allowed only in fixture files and `.md` drafts; flagged in real code. Test PANs allowed only in fixture/`.md`. Each match judged independently. | False-positive constraint |
| 14 | **Marker overuse guard preserved** — still counts markers (now only comment-context markers) and flags `marker overuse` if >3 per file. | Existing behaviour |

---

## (d) NOT VERIFIED list

- **Real-repo false-positive count** — the previous draft produced 200 findings vs 6 on the real repo; this hardened version has NOT been run against the actual repo. The no-false-positive tests cover the specified cases, but real-repo verification is outstanding.
- **`git ls-files` behaviour** — `get_tracked_files()` still relies on `git ls-files -z`; if the repo has unusual git state (submodules, sparse checkout), enumeration may differ.
- **Multi-line secrets** — secrets split across multiple lines (e.g. PEM keys spanning lines) are not detected; the scanner is line-based.
- **Encrypted/obfuscated secrets** — base64-encoded, hex-encoded, or otherwise transformed secrets are not detected unless they match a named pattern shape.
- **Performance on very large repos** — no benchmarking was performed; scanning remains O(lines × patterns) per file.
- **Windows path handling** — `rel_str` normalises backslashes, but the `FIXTURE_PATH_RE` and `ALLOWLIST_FILES` use forward slashes; behaviour on native Windows paths is untested.
- **`main()` stderr warning deduplication** — the `warned` set prevents duplicate warnings per file, but the exact stderr output format is not asserted beyond substring checks.
- **Marker overuse threshold** — `MARKER_OVERUSE_THRESHOLD` is defined but not used in the final logic (only `MAX_MARKERS_PER_FILE` is enforced); this matches the original behaviour.