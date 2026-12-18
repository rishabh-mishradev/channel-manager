"""Pre-push jaanch bandobast ka test (18 Dec 2026).

Push ke baad CI fail wali rukawat dobara na aaye: script + hook maujood
hon, scan-only mode chale, aur skip sirf env se ho.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_script_aur_hook_maujood():
    assert (ROOT / "tools" / "prepush_check.py").is_file()
    hook = ROOT / ".githooks" / "pre-push"
    assert hook.is_file()
    assert "prepush_check.py" in hook.read_text(encoding="utf-8")


def test_scan_only_chalta_hai():
    r = subprocess.run(
        [sys.executable, "tools/prepush_check.py", "--scan-only"],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "secret scan PASS" in r.stdout


def test_skip_sirf_env_se():
    env = dict(os.environ, CM_SKIP_PREPUSH="1")
    r = subprocess.run(
        [sys.executable, "tools/prepush_check.py"],
        cwd=ROOT, capture_output=True, text=True, timeout=60, env=env)
    assert r.returncode == 0
    assert "skip" in r.stdout


if __name__ == "__main__":
    test_script_aur_hook_maujood()
    test_scan_only_chalta_hai()
    test_skip_sirf_env_se()
    print("test_prepush_check_18dec: 3/3 PASS")
