import os
import subprocess
import sys
import glob

fails = []
total = 0
d = r"C:\Users\Rishabh Mishra\channel-manager\pipeline\tests"
log = open(r"C:\Users\Rishabh Mishra\channel-manager\pipeline\_sweep.log",
           "w", encoding="utf-8")
for f in sorted(glob.glob(os.path.join(d, "test_*.py"))):
    total += 1
    name = os.path.basename(f)
    log.write(f"== {name}\n")
    log.flush()
    try:
        r = subprocess.run([sys.executable, f], capture_output=True,
                           text=True, timeout=180)
        if r.returncode != 0:
            fails.append((name, r.returncode,
                          (r.stdout + r.stderr)[-1200:]))
            log.write(f"FAIL rc={r.returncode}\n")
        else:
            log.write("PASS\n")
    except subprocess.TimeoutExpired:
        fails.append((name, "timeout", ""))
        log.write("TIMEOUT\n")
log.write(f"\nTOTAL {total} FAIL {len(fails)}\n")
for n, rc, out in fails:
    log.write(f"\n========= {n} rc={rc}\n{out}\n")
log.close()
print("TOTAL", total, "FAIL", len(fails))
for n, rc, out in fails:
    print(n, rc)