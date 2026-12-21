"""Gate (nightly_run.gate_verdict) — qa_failed/failed ko intezaar nahi.

Run: python pipeline/tests/test_gate_failed_not_waiting_21dec.py
(CI: pipeline/tests/test_*.py ko seedha python "$f" se chalata hai.)

Jad: qa_failed/failed sirf wahan "waiting" count hote the jahan koi
done job nahi tha — toh QA-fail song wali raat exit 0 "waiting" pass
ho jaati thi, jabki asal mein kuch bhaari nahi bana. Ab ye terminal
fail hain (blocked ki tarah) — sab kuch failed/waiting par exit 1;
genuine waiting (waiting_for_free_quota etc.) phir bhi exit 0.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import nightly_run as nr  # noqa: E402

passed = failed = 0


def check(name, cond, extra=""):
    global passed, failed
    if cond:
        passed += 1
        print("PASS", name)
    else:
        failed += 1
        print("FAIL", name, extra)


def _summary(jobs):
    return {"generation_jobs": jobs,
            "supabase": {"synced": True, "final_upsert_ok": True},
            "proof_bundle_required": False}


def _qa_song(job_id="snap-song-1"):
    return {"id": job_id, "kind": "song",
            "generation_status": "qa_failed",
            "song_wait_status": "",
            "error": "vocal QA fail"}


def _failed_job(job_id="snap-1"):
    return {"id": job_id, "kind": "reel", "channel": "snap",
            "generation_status": "failed",
            "error": "render crash"}


def _waiting_song(job_id="snap-song-1"):
    return {"id": job_id, "kind": "song",
            "generation_status": "waiting_for_free_quota",
            "song_wait_status": "", "error": ""}


# 1) sirf QA-fail song, kuch done nahi -> fail (exit 1)
v = nr.gate_verdict(_summary([_qa_song()]), event="workflow_dispatch")
check("sirf qa_failed song fail", v["verdict"] == "fail"
      and v["exit_code"] == 1, v)

# 2) sirf failed job, kuch done nahi -> fail
v = nr.gate_verdict(_summary([_failed_job()]), event="workflow_dispatch")
check("sirf failed job fail", v["verdict"] == "fail"
      and v["exit_code"] == 1, v)

# 3) done + qa_failed -> fail (blocked ki tarah hi rule)
v = nr.gate_verdict(_summary([
    {"id": "s1", "kind": "reel", "channel": "snap",
     "generation_status": "done", "artifact": "a.mp4"},
    _qa_song("snap-song-2")]), event="workflow_dispatch")
check("done + qa_failed fail", v["verdict"] == "fail", v)

# 4) genuine waiting (quota) sirf -> waiting exit 0 (baaki raka tune)
v = nr.gate_verdict(_summary([_waiting_song()]), event="workflow_dispatch")
check("genuine waiting phir bhi waiting exit 0",
      v["verdict"] == "waiting" and v["exit_code"] == 0, v)

# 5) waiting_for_lyrics bhi genuine wait
wl = _summary([{"id": "snap-song-1", "kind": "song",
                "generation_status": "waiting_for_lyrics",
                "song_wait_status": "lyrics", "error": ""}])
v = nr.gate_verdict(wl, event="workflow_dispatch")
check("waiting_for_lyrics exit 0", v["verdict"] == "waiting"
      and v["exit_code"] == 0, v)

# 6) schedule par khaali raat phir bhi waiting exit 0 (baaki raka tune)
v = nr.gate_verdict(_summary([]), event="schedule")
check("schedule khaali raat exit 0",
      v["verdict"] == "waiting" and v["exit_code"] == 0, v)

print(f"\n{passed}/{passed + failed} PASS")
sys.exit(1 if failed else 0)