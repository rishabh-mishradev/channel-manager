# Run #73 (22 Dec 2026): render-deps step 8-min timeout, generation
# shuru hi nahi hua. Jad: ek step mein bina-cache pip + apt update +
# bhaari fonts-noto-extra, check-first/retry kuch nahi.
# Ye test bandobast pakka karta hai: split step, check-first,
# apt timeout+retry, noto-extra band, pip cache coverage,
# schedule kahin nahi, posting band.
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
WF = os.path.join(ROOT, ".github", "workflows")


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


nightly = _read(".github", "workflows", "nightly.yml")
tests_yml = _read(".github", "workflows", "tests.yml")
req = _read("requirements-render.txt")
rf = _read("pipeline", "reel_factory.py")

checks = []


def chk(name, cond):
    checks.append((name, bool(cond)))


# Split step + apne timeout
chk("pip step alag", "Render deps pip" in nightly)
chk("system step alag", "Render deps system" in nightly)
chk("purana ek-step band", "Render deps (ffmpeg + fonts — runner" not in nightly)

# Check-first dono workflow mein
for label, y in (("nightly", nightly), ("tests", tests_yml)):
    chk(f"{label} ffmpeg check-first", "command -v ffmpeg" in y)
    chk(f"{label} font check-first", "NotoSansDevanagari-Bold" in y
        and "need+=(fonts-noto-core)" in y)
    chk(f"{label} apt skip raasta", "apt skip" in y)
    chk(f"{label} apt retries", "Acquire::Retries=3" in y)
    chk(f"{label} apt http timeout", "Acquire::http::Timeout=30" in y)
    chk(f"{label} dpkg lock timeout", "DPkg::Lock::Timeout=120" in y)
    chk(f"{label} no-install-recommends",
        "--no-install-recommends" in y)
    chk(f"{label} update timeout bandha", "timeout 60 sudo apt-get update" in y)
    chk(f"{label} install timeout bandha",
        "timeout 180 sudo apt-get install" in y)
    chk(f"{label} retry loop", "for attempt in 1 2" in y)
    chk(f"{label} noto-extra band", "fonts-noto-extra" not in y
        or "noto-extra band" in y)
    chk(f"{label} andha apt install band",
        "apt-get install -y -qq ffmpeg" not in y)

# pip cache coverage: faster-whisper requirements mein, workflow
# mein alag pip install nahi
chk("faster-whisper requirements mein", "faster-whisper==1.1.1" in req)
chk("av requirements mein", "av>=12.3,<14" in req)
chk("huggingface-hub requirements mein", "huggingface-hub<1" in req)
chk("nightly alag whisper pip band",
    'pip install --quiet "faster-whisper' not in nightly)
chk("pip timeout/retry", "--timeout 30 --retries 5" in nightly)
chk("pip step 8min (pehla cache-miss)", "Render deps pip" in nightly and "timeout-minutes: 8" in nightly)
chk("system step 12min (apt worst-case 480s + lock margin)", "Render deps system" in nightly and "timeout-minutes: 12" in nightly)

# SANS fallback NotoSans-Bold (noto-extra bina caption font mile)
chk("SANS NotoSans-Bold fallback",
    '"/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"' in rf)

# Verify barkarar: encoder + font_check
chk("libx264 jaanch barkarar", "grep -q libx264" in nightly)
chk("font_check barkarar", "rf.font_check()" in nightly)

# Schedule/cron kahin nahi, posting band
for fn in sorted(os.listdir(WF)):
    if fn.endswith((".yml", ".yaml")):
        y = _read(".github", "workflows", fn)
        chk(f"{fn} schedule nahi",
            not re.search(r"^\s*schedule\s*:", y, re.M)
            and not re.search(r"^\s*-\s*cron\s*:", y, re.M))
chk("POSTING_ENABLED false", 'POSTING_ENABLED: "false"' in nightly)
chk("POSTING_ENABLED true kahin nahi",
    'POSTING_ENABLED: "true"' not in nightly)

# Bash syntax: render-deps run blocks nikalo, bash -n parkho
def _run_blocks(y):
    blocks, cur = [], None
    for line in y.splitlines():
        if re.match(r"^        run: \|$", line):
            cur = []
            continue
        if cur is not None:
            if line.startswith("          ") or not line.strip():
                cur.append(line[10:] if line.startswith("          ")
                           else "")
            else:
                blocks.append("\n".join(cur))
                cur = None
    if cur is not None:
        blocks.append("\n".join(cur))
    return blocks


for label, y in (("nightly", nightly), ("tests", tests_yml)):
    for i, block in enumerate(_run_blocks(y)):
        if "apt-get" not in block and "pip install" not in block:
            continue
        bash = shutil.which("bash")
        if not bash:
            # Windows laptop par bash nahi hota; CI (ubuntu) par
            # ye jaanch chalegi. Skip saaf darj hai, chhupa nahi.
            print(f"SKIP {label} bash syntax block{i} (bash nahi mila)")
            continue
        r = subprocess.run([bash, "-n"], input=block,
                           capture_output=True, text=True)
        chk(f"{label} bash syntax block{i}", r.returncode == 0)

failed = [n for n, ok in checks if not ok]
for n, ok in checks:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(checks) - len(failed)}/{len(checks)} PASS")
sys.exit(1 if failed else 0)
