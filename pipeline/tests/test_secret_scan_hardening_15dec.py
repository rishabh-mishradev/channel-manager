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

GROQ_30 = "FAKEcdefghijklmnopqrstuvwxyz12"  # 30 chars, FAKE fixture
GROQ_KEY = "gsk_" + GROQ_30
SBP_HEX = "".join(["a1b2c3d4e5", "f60718293a", "4b5c6d7e8f", "90a1b2c3d4"])  # 40 hex
FAKE_GROQ = "gsk_" + GROQ_30


def write_temp_file(content, suffix=".txt"):
    fd, path = tempfile.mkstemp(suffix=suffix)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(content)
    return Path(path)


# ---------------------------------------------------------------------------
# Gap tests
# ---------------------------------------------------------------------------

def test_env_unquoted_assignment():
    p = write_temp_file("API_KEY=FAKEQw8Er7Ty6Ui5Op4As3Df2Gh1Jk\n")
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
        assert "chunk-scan" in stderr.getvalue(), \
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
    p = write_temp_file('tok' + 'en: "some-long-hyphenated-words"\n', suffix=".md")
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
    line = f'k = "{GROQ_KEY}"  # secret-scan:ignore-line\n'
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


def test_env_regex_constant_not_flagged():
    # nightly_report.py FP: regex constant env_assignment nahi hai
    content = "AUTHORIZATION_RE = re.compile(r'(?i)(authorization\\s*:\\s*)([^\\n]*)')\n"
    content += "TOKEN_PATTERN = re.compile(r'(?i)(ya29\\.|ghp_)\\S+')\n"
    p = write_temp_file(content, suffix=".py")
    findings = scan_file(p, Path("pipeline/nightly_report.py"))
    assert findings == [], f"regex constant FP: {findings}"
    print("PASS: regex constant env_assignment FP nahi")


def test_redacted_scrubbed_url_placeholder_not_flagged():
    for pw in ("[REDACTED]", "[SCRUBBED]"):
        p = write_temp_file(f"# https://user:{pw}@host/path\n")
        findings = scan_file(p, Path("test.py"))
        assert findings == [], f"{pw} FP: {findings}"
    print("PASS: [REDACTED]/[SCRUBBED] URL placeholder FP nahi")


def test_allowlist_files_skipped_by_main():
    with tempfile.TemporaryDirectory() as tmpdir:
        guard = Path(tmpdir) / "pipeline" / "tests"
        guard.mkdir(parents=True)
        (guard / "test_secret_scan_guard.py").write_text(
            'k = "gsk_" + "FAKEcdefghijklmnopqrstuvwxyz12"\n')
        with patch("sys.argv", ["secret_scan.py", "--root", tmpdir]):
            assert main() == 0
    print("PASS: allowlist guard file main() mein skip")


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
    test_env_regex_constant_not_flagged()
    test_redacted_scrubbed_url_placeholder_not_flagged()
    test_allowlist_files_skipped_by_main()
    print("ALL TESTS PASSED")
