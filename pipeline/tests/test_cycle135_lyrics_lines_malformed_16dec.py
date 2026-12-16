"""Cycle135: lyrics_record.lines malformed (int/bool/float) crash band."""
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


def run(lines):
    st = {"generation_jobs": [{"id": "j1", "status": "running"}]}
    n = s.apply_job_result(st, "j1", {
        "generation_status": "done",
        "lyrics_record": {"lyrics_id": "L1", "title": "T", "lines": lines}})
    return n, st["generation_jobs"][0]


for bad in (123, True, 1.5, "abc", {"a": 1}, None):
    n, job = run(bad)
    check(f"malformed {bad!r} no crash, touched", n == 1)
    check(f"malformed {bad!r} empty lines",
          job["lyrics_record"] == {"lyrics_id": "L1", "title": "T",
                                   "lines": []})
    check(f"malformed {bad!r} done recorded",
          job["generation_status"] == "done")

n, job = run([{"display_text": "d1", "singing_text": "s1", "x": 9},
              "junk", 7,
              {"display_text": "d2", "singing_text": "s2"}])
check("valid list unchanged", job["lyrics_record"]["lines"] == [
    {"display_text": "d1", "singing_text": "s1"},
    {"display_text": "d2", "singing_text": "s2"}])
check("valid touched", n == 1)

print(f"{passed}/{passed + failed} PASS")
sys.exit(1 if failed else 0)
