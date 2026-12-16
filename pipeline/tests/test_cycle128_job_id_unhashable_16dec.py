"""Cycle128: job/post id unhashable crash + no-id dedupe band.

id=["a"]/{"x":1} par normalize/find_queued/apply TypeError dete
the; bina-id dusra job None-dedupe se gayab; 1/True takrate the.
Cycle123 niyam: asal id sirf non-empty string. Malformed item state
mein bacha rahe, par kaam ke roop mein nahi uthega (result wapas
lag hi nahi sakta — har nightly quota jalega).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from supabase_sync import (  # noqa: E402
    apply_job_result, find_queued_jobs, normalize_generation_jobs,
    resume_waiting)

PASS = []


def check(name, cond):
    PASS.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name)


# 1. normalize: malformed id crash nahi, sab bachein
st = normalize_generation_jobs({"generation_jobs": [
    {"id": ["a"]}, {"id": {"x": 1}}, {"t": 1}, {"t": 2},
    {"id": 1}, {"id": True}, {"id": "j1"}, {"id": "j1", "dup": 1}]})
ids = [j.get("id") for j in st["generation_jobs"]]
check("normalize keeps malformed/no-id, dedupes real dup only",
      ids == [["a"], {"x": 1}, None, None, 1, True, "j1"])

# 2. find_queued: malformed crash nahi, kaam nahi banta, state mein rahe
st = {"generation_jobs": [
        {"id": ["a"], "generation_status": "queued"},
        {"generation_status": "queued", "t": 2},
        {"id": "j1", "post_id": ["p"], "generation_status": "queued"},
        {"id": "j2", "post_id": "p1", "generation_status": "queued"},
        {"id": "j3", "post_id": "p1", "generation_status": "queued"}],
      "posts": [
        {"id": ["p"], "generation_status": "queued"},
        {"id": 1, "generation_status": "queued"},
        {"id": "p1", "generation_status": "queued", "title": "T"},
        {"id": "p2", "generation_status": "queued"}]}
out = find_queued_jobs(st)
got = [(o["container"], o["item"].get("id")) for o in out]
check("find_queued only real-id work, post dup job skipped",
      got == [("generation_jobs", "j1"), ("generation_jobs", "j2"),
              ("posts", "p2")])
check("find_queued malformed items still in state",
      len(st["generation_jobs"]) == 5 and len(st["posts"]) == 4)
check("find_queued linked post fields filled",
      out[1]["item"].get("title") == "T")

# 3. apply: malformed job_id/item/post_id crash nahi
st = {"generation_jobs": [{"id": "j1", "post_id": ["p"]},
                          {"id": ["j2"]}],
      "posts": [{"id": "p"}]}
check("apply malformed job_id touches nothing",
      apply_job_result(st, ["j1"], {"generation_status": "done"}) == 0
      and st["generation_jobs"][0].get("generation_status") is None)
n = apply_job_result(st, "j1", {"generation_status": "done"})
check("apply real job, malformed post_id not linked",
      n == 1 and st["generation_jobs"][0]["generation_status"] == "done"
      and st["posts"][0].get("generation_status") is None)

# 4. apply normal linked job+post dono
st = {"generation_jobs": [{"id": "j1", "post_id": "p1"}],
      "posts": [{"id": "p1"}]}
n = apply_job_result(st, "j1", {"generation_status": "done"})
check("apply linked job+post both touched",
      n == 2 and st["posts"][0]["generation_status"] == "done")

# 5. resume_waiting malformed id crash nahi
r = resume_waiting({"generation_jobs": [
    {"id": ["j"], "generation_status": "WAITING_FOR_FREE_GPU"}]},
    "j", env={})
check("resume malformed id no crash, not found", r["ok"] is False)

print(f"{sum(PASS)}/{len(PASS)} PASS")
sys.exit(0 if all(PASS) else 1)
