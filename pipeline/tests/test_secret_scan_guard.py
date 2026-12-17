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
         "-----BEGIN " + "PRIVATE KEY-----\n"
         "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7VJTUt9Us8cKj\n"
         "-----END PRIVATE KEY-----\n"),
        ("telegram_bot_token", "123456789" + ":AAH4K5jF6K7L8M9N0O1P2Q3R4S5T6U7V8W9X0Y1Z2"),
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
    pats = [l.strip() for l in (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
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
    # auth.json ignore hai (15 Dec batch24: koi asal auth.json/reference nahi,
    # secret-shape naam hai); auth.example.json template rukna nahi chahiye.
    assert [p for p in pats if fnmatch.fnmatch("auth.json", p)], "auth.json ignore nahi"
    assert not [p for p in pats if not p.startswith("!")
                and fnmatch.fnmatch("auth.example.json", p)], "auth.example.json ruk gaya"
    print("PASS: auth.json ignore, example template khula")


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
        assert code == 1, f"expected 1, got {code}, stdout: {out!r}"
        assert "image.png" in out
        print("PASS: binary secret pakda gaya (skip band)")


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
            f'const k{i} = "sk-REALREAL12345678901234567890"; // secret-scan:ignore-line\n'
            for i in range(4)))
        code, out = run_scanner(repo)
        assert code == 1 and "marker overuse" in out, out
    print("PASS: 4 marker fail")


def test_fake_fixture_only_in_tests():
    fake = "gsk_" + "FAKE" + "12345678901234567890"
    real_shape = "gsk_" + "abcd1234efgh5678ijkl9012"
    # FAKE wala shape test fixture mein allow
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / "repo"; repo.mkdir(); make_repo(repo)
        d = repo / "pipeline" / "tests"; d.mkdir(parents=True)
        (d / "test_x_15dec.py").write_text(f'X = "{fake}"\n')
        code, out = run_scanner(repo)
        assert code == 0, f"FAKE fixture test mein pakda gaya: {out!r}"
    # bina FAKE wala shape test fixture mein bhi pakda jaye
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / "repo"; repo.mkdir(); make_repo(repo)
        d = repo / "pipeline" / "tests"; d.mkdir(parents=True)
        (d / "test_x_15dec.py").write_text(f'X = "{real_shape}"\n')
        code, out = run_scanner(repo)
        assert code == 1 and "groq_api_key" in out, out
    # FAKE wala shape asal code file mein bhi pakda jaye
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / "repo"; repo.mkdir(); make_repo(repo)
        (repo / "src" / "cfg.py").write_text(f'X = "{fake}"\n')
        code, out = run_scanner(repo)
        assert code == 1 and "groq_api_key" in out, out
    print("PASS: FAKE fixture sirf test file mein, baaki sab pakda")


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
    test_fake_fixture_only_in_tests()
    print("\nAll tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
