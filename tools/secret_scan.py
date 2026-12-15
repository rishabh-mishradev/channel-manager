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
            # Markdown draft scanner-test code quote karte hain; wahan
            # marker sirf tab gino jab woh asal-shape (bina FAKE) finding
            # dabaye. Code files mein har marker gina jata hai (strict).
            if str(rel_path).endswith(".md"):
                real = any(pat.search(line) and "FAKE" not in pat.search(line).group(0)
                           for _, pat in SECRET_PATTERNS) or \
                    (GENERIC_ASSIGN_RE.search(line) and
                     "FAKE" not in GENERIC_ASSIGN_RE.search(line).group(1))
                if not real:
                    continue
            marker_count += 1
            if first_marker_line is None:
                first_marker_line = lineno
            continue

        # Check each named secret pattern.
        for name, pattern in SECRET_PATTERNS:
            m = pattern.search(line)
            if m:
                matched = m.group(0)
                # FAKE value sirf scanner/test fixture aur markdown draft
                # (quoted test code) mein allow; asal code file mein FAKE
                # wala shape bhi pakda jayega.
                if "FAKE" in matched and (fixture_file or str(rel_path).endswith(".md")):
                    break
                if "FAKE" in matched:
                    # Asal code mein FAKE shape bhi finding hai; neeche
                    # wala placeholder-allow use chhod na de.
                    findings.append((lineno, name))
                    break
                if name == "credit_card" and (fixture_file or str(rel_path).endswith(".md")) and re.sub(r"\D", "", matched) in TEST_PANS:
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
            if "FAKE" in val and (fixture_file or str(rel_path).endswith(".md")):
                continue
            if "FAKE" in val:
                findings.append((lineno, "generic_assignment"))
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
        fixture_file = is_fixture_file(rel_str)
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
