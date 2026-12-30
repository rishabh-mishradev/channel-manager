#!/usr/bin/env python3
"""Pre-push jaanch — push se pehle wahi sab jo CI tests.yml chalata hai.

18 Dec 2026 ki rukawaton ke baad bana: secret scan mein nakli key aur
4 purane test push ke BAAD CI mein fail hue the. Ab ye script push se
pehle local par hi poori jaanch karti hai:
  1. Secret scan (tools/secret_scan.py --root .) — sabse pehle
  2. Saari pipeline/tests/test_*.py file, ek-ek karke (CI jaisa hi)
  3. Saari tests/*.test.js + tests/*.test.mjs (node se)
Koi bhi fail ho toh exit 1 — .githooks/pre-push push rok dega.

Chalao:  python tools/prepush_check.py
Sirf scan: python tools/prepush_check.py --scan-only
Emergency bypass (sirf asal emergency mein): CM_SKIP_PREPUSH=1 git push
  — wajah .git/prepush-skip.log mein likh jayegi.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TIMEOUT = 300


def run_one(cmd, label):
    t0 = time.time()
    try:
        # Windows cp1252 par Devanagari print crash karta tha
        # (ace test fail); CI ubuntu utf-8 hai, yahan bhi wahi.
        env = dict(os.environ, PYTHONUTF8="1")
        r = subprocess.run(cmd, cwd=ROOT, timeout=TIMEOUT, env=env)
        rc = r.returncode
    except subprocess.TimeoutExpired:
        rc = 124
        print(f"::error::TIMEOUT ({TIMEOUT}s): {label}", flush=True)
    dt = time.time() - t0
    print(f"{'PASS' if rc == 0 else 'FAIL'} ({dt:.1f}s) {label}", flush=True)
    return rc == 0


def main():
    if os.environ.get("CM_SKIP_PREPUSH") == "1":
        log = ROOT / ".git" / "prepush-skip.log"
        try:
            with log.open("a", encoding="utf-8") as fh:
                fh.write(time.strftime("%Y-%m-%d %H:%M:%S") + " prepush skip\n")
        except OSError:
            pass  # C49:BEST-EFFORT-WRITE
        print("CM_SKIP_PREPUSH=1 — pre-push jaanch skip (log likh diya).")
        return 0

    scan_only = "--scan-only" in sys.argv
    failed = []

    print("== 1/3 Secret scan ==", flush=True)
    if not run_one([sys.executable, "tools/secret_scan.py", "--root", "."],
                   "secret_scan"):
        failed.append("secret_scan")
        print("Secret scan fail — aage ki jaanch nahi, pehle ye theek karo.")
        return 1
    if scan_only:
        print("PREPUSH: secret scan PASS")
        return 0

    # ace_kaggle ke test bhi: repaint kernel jaanch yahin hai,
    # glob se bahar rehkar CI/prepush mein kabhi chalti hi nahi thi.
    py_files = sorted((ROOT / "pipeline" / "tests").glob("test_*.py"))
    py_files += sorted(
        (ROOT / "pipeline" / "ace_kaggle").glob("test_*.py"))
    print(f"== 2/3 Pipeline tests: {len(py_files)} file ==", flush=True)
    if not py_files:
        print("::error::pipeline test file mili hi nahi")
        return 1
    py_pass = 0
    for f in py_files:
        rel = f.relative_to(ROOT).as_posix()
        if run_one([sys.executable, rel], rel):
            py_pass += 1
        else:
            failed.append(rel)

    js_files = sorted(list((ROOT / "tests").glob("*.test.js")) +
                      list((ROOT / "tests").glob("*.test.mjs")))
    print(f"== 3/3 JS tests: {len(js_files)} file ==", flush=True)
    js_pass = 0
    for f in js_files:
        rel = f.relative_to(ROOT).as_posix()
        if run_one(["node", rel], rel):
            js_pass += 1
        else:
            failed.append(rel)

    print(f"PREPUSH HISAB: pipeline {py_pass}/{len(py_files)} PASS, "
          f"JS {js_pass}/{len(js_files)} PASS, secret scan PASS")
    if failed:
        print("FAIL FILE:")
        for x in failed:
            print(f"  - {x}")
        print("PREPUSH FAIL — push roka gaya. Pehle ye theek karo.")
        return 1
    print("PREPUSH PASS — push kar sakte ho.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
