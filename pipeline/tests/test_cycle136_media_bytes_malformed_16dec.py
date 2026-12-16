"""Cycle136: media_bytes bool/negative malformed overwrite band."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
import supabase_sync as s  # noqa: E402

passed = failed = 0


def check(name, cond):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL", name)


def run(value, old=777):
    st = {"generation_jobs": [{"id": "j1", "status": "running",
                               "media_bytes": old}]}
    n = s.apply_job_result(st, "j1", {
        "generation_status": "done", "media_bytes": value})
    return n, st["generation_jobs"][0]


for bad in (True, False, -5, -1, 1.5, "99", [99], {"b": 1}, None):
    n, job = run(bad)
    check(f"malformed {bad!r} touched", n == 1)
    check(f"malformed {bad!r} old value kept",
          job["media_bytes"] == 777)
    check(f"malformed {bad!r} done recorded",
          job["generation_status"] == "done")

for good in (0, 1, 1234, 10 ** 9):
    n, job = run(good)
    check(f"valid {good} written", job["media_bytes"] == good)
    check(f"valid {good} touched", n == 1)

# Purani value na ho toh malformed par field bane hi nahi
st = {"generation_jobs": [{"id": "j1", "status": "running"}]}
s.apply_job_result(st, "j1", {"generation_status": "done",
                              "media_bytes": -3})
check("no old value, malformed -> no field",
      "media_bytes" not in st["generation_jobs"][0])

print(f"{passed}/{passed + failed} PASS")
sys.exit(1 if failed else 0)
