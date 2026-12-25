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
    # Boundary koi bhi non-alnum hai — [REDACTED]/[SCRUBBED] jaise
    # bracket-wale placeholder bhi pehchane jayein.
    r'(?:^|[^A-Za-z0-9])'
    r'(?:placeholder|example|sample|dummy|fake|test|testing|your|xxx+|'
    r'changeme|redacted|scrubbed|todo|fixme)'
    r'(?:$|[^A-Za-z0-9])'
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
        # Push hook GIT_DIR set karta hai (khaas kar worktree mein) — woh
        # scanner ko dusre repo ki tracked list de deta tha, asal root
        # scan hi nahi hota tha. GIT_* saaf karke chalao.
        env = {k: v for k, v in os.environ.items()
               if not k.startswith("GIT_")}
        result = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z"],
            capture_output=True, text=False, timeout=10, env=env,
        )
        if result.returncode == 0:
            names = result.stdout.decode("utf-8", errors="replace").split("\x00")
            names = [n for n in names if n]
            if names:
                return [root / n for n in names]
            # Khaali list = git repo asal nahi (nakli .git) — walk fallback,
            # warna scanner khaali haath pass de deta hai (fail-open).
    except (subprocess.SubprocessError, FileNotFoundError):
        pass  # C49:FALLBACK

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


def _env_assignment_is_code(key, value):
    """True jab UPPER_SNAKE = ... line asal mein code hai, env nahi.

    Regex-constant (AUTHORIZATION_RE = re.compile(...)) env_assignment
    false positive tha. Code-shape: key _RE/_REGEX/_PATTERN par khatm,
    ya value mein call/quote/bracket — env value mein ye nahi hote
    (base64/hex/token shape mein paren/quote nahi aata).
    """
    if re.search(r'(?:_RE|_REGEX|_PATTERN)$', key):
        return True
    return any(ch in value for ch in "()[]{}'\"`")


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
        if ENV_SECRET_KEY_RE.search(key) and len(value) >= 16 \
                and not _env_assignment_is_code(key, value):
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


# Binary/oversize file mein sirf high-confidence named pattern
# (credit_card/binary digits par false positive dega, isliye bahar).
_BINARY_PATTERNS = [(n, p) for n, p in SECRET_PATTERNS
                    if n != "credit_card"]


def scan_binary_file(path, rel_path, fixture_file=False):
    """Binary/oversize file ke bytes mein secret-shape dhundho.

    17 Dec Copilot har-line 2: pehle binary file poori skip hoti
    thi — secret binary mein chhup sakta tha. Ab chunk-wise scan
    (overlap ke saath, taaki chunk kinare par kata pattern bhi
    pakda jaye), sirf file:line+pattern naam, value kabhi nahi."""
    findings = []
    seen = set()
    overlap = 4096
    offset = 0
    tail = b""
    try:
        with open(path, "rb") as fh:
            while True:
                chunk = fh.read(1_000_000)
                if not chunk:
                    break
                data = tail + chunk
                text = data.decode("latin-1")
                base = offset - len(tail)
                for name, pattern in _BINARY_PATTERNS:
                    for m in pattern.finditer(text):
                        matched = m.group(0)
                        if "FAKE" in matched and fixture_file:
                            continue
                        if is_allowed_value(matched):
                            continue
                        pos = base + m.start()
                        if (name, pos) in seen:
                            continue
                        seen.add((name, pos))
                        lineno = text.count("\n", 0, m.start()) + 1
                        findings.append((lineno, name + " (binary)"))
                offset += len(chunk)
                tail = chunk[-overlap:]
    except OSError as e:
        raise RuntimeError(f"cannot read {rel_path}: {e}")
    return findings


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
                elif is_md and (re.search(r'\s', val) or
                                (val.islower() and '-' in val)):
                    # Markdown prose / code-span paar ka match: space
                    # wala value credential nahi hota.
                    pass
                else:
                    line_findings.append(("generic_assignment", val))

        # Env-style unquoted assignment.
        env_m = ENV_ASSIGN_RE.match(line)
        if env_m:
            key, raw_value = env_m.group(1), env_m.group(2)
            value = raw_value.strip('"\'`')
            if ENV_SECRET_KEY_RE.search(key) and len(value) >= 16 \
                    and not _env_assignment_is_code(key, value):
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
    binary_scanned = []
    oversize_scanned = []

    for path in files:
        try:
            rel_path = path.relative_to(root)
        except ValueError:
            rel_path = path

        rel_str = str(rel_path).replace("\\", "/")
        # Scanner aur uska guard test jaan-boojh kar secret-shape
        # rakhte hain (concat/PEM aadi) — poori chhoot sirf in do
        # file ko; baaki fixture par sirf FAKE-shape chhoot hai.
        if rel_str in ALLOWLIST_FILES:
            continue
        fixture_file = is_fixture_file(rel_str)

        try:
            size = path.stat().st_size
        except OSError:
            continue

        # Binary/oversize skip nahi hota (secret chhupne ka raasta
        # band) — bytes scan hota hai aur summary mein ginati
        # wajah ke saath dikhti hai, chhupa kuch nahi.
        try:
            if size > MAX_FILE_SIZE:
                oversize_scanned.append(rel_str)
                findings = scan_binary_file(
                    path, rel_path, fixture_file=fixture_file)
            elif is_binary(path):
                binary_scanned.append(rel_str)
                findings = scan_binary_file(
                    path, rel_path, fixture_file=fixture_file)
            else:
                findings = scan_file(
                    path, rel_path, fixture_file=fixture_file)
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

    if binary_scanned:
        print(f"secret-scan: {len(binary_scanned)} binary file "
              f"bytes-scan hui (skip nahi): "
              + ", ".join(sorted(binary_scanned)[:20])
              + (" ..." if len(binary_scanned) > 20 else ""),
              file=sys.stderr)
    if oversize_scanned:
        print(f"secret-scan: {len(oversize_scanned)} oversize file "
              f"(>{MAX_FILE_SIZE} bytes) chunk-scan hui (skip nahi): "
              + ", ".join(sorted(oversize_scanned)[:20])
              + (" ..." if len(oversize_scanned) > 20 else ""),
              file=sys.stderr)

    if all_findings:
        return 1
    if errors and len(errors) >= len(files):
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
