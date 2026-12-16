"""Cycle131: apply_job_result status + _now_iso malformed laundering.

status=["done"]/123 verbatim store hokar job hamesha atka/invisible
rehta tha (na queued na done, lifecycle "['done']", post kabhi
READY nahi), status="DONE" par finished_at/READY kabhi nahi banta
tha. now=12345/list/garbage/datetime verbatim finished_at/
generated_at/updatedAt mein likh jata tha (datetime par JSON crash).
"""
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from supabase_sync import _now_iso, apply_job_result  # noqa: E402

PASS = []


def check(name, cond):
    PASS.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name)


def state():
    return {"generation_jobs": [{"id": "j1", "post_id": "p1",
                                 "generation_status": "queued"}],
            "posts": [{"id": "p1", "status": "SCRIPT",
                       "generation_status": "queued"}]}


# 1-3. malformed status -> blocked, string hi store, lifecycle saaf
for bad in (["done"], 123, {"s": "done"}, True, b"done", "   "):
    st = state()
    t = apply_job_result(st, "j1", {"generation_status": bad})
    j = st["generation_jobs"][0]
    check("status %r -> blocked" % (bad,),
          t == 2 and j["generation_status"] == "blocked"
          and j["generation_lifecycle"] == "blocked"
          and st["posts"][0]["generation_status"] == "blocked")

# 4-5. "DONE"/" Done " canonical: finished_at + post READY
for raw in ("DONE", " Done "):
    st = state()
    apply_job_result(st, "j1", {"generation_status": raw,
                                "media_url": "https://x/v.mp4",
                                "kind": "reel",
                                "media_sha256": "sha256-" + "a" * 64,
                                "media_bytes": 12345,
                                "remote_verified": True,
                                "approval_pending": {"status": "pending",
                                                     "probe_ok": True}})
    j, p = st["generation_jobs"][0], st["posts"][0]
    check("status %r -> done+READY" % (raw,),
          j["generation_status"] == "done" and j.get("finished_at")
          and p["status"] == "READY")

# 6. WAITING lowercase -> canonical upper barkarar
st = state()
apply_job_result(st, "j1",
                 {"generation_status": "waiting_for_free_quota"})
check("waiting canonical upper",
      st["generation_jobs"][0]["generation_status"]
      == "WAITING_FOR_FREE_QUOTA")

# 7. ajnabi string status waisi hi (forward compat)
st = state()
apply_job_result(st, "j1", {"generation_status": "hold"})
check("unknown status preserved",
      st["generation_jobs"][0]["generation_status"] == "hold")

# 8-10. malformed now -> asal ISO string, JSON serialisable
for bad in (12345, ["2026-12-16"], "kal-parso", True, {"t": 1}):
    st = state()
    apply_job_result(st, "j1", {"generation_status": "done"}, now=bad)
    j = st["generation_jobs"][0]
    ok = (isinstance(j["finished_at"], str)
          and j["finished_at"].endswith("Z")
          and isinstance(st["updatedAt"], str))
    try:
        json.dumps(st)
    except (TypeError, ValueError):
        ok = False
    check("now %r -> ISO string" % (bad,), ok)

# 11. datetime now -> UTC ISO string (IST badal kar)
ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
st = state()
apply_job_result(st, "j1", {"generation_status": "done"},
                 now=datetime.datetime(2026, 12, 16, 10, 35,
                                       tzinfo=ist))
check("datetime now -> 05:05Z",
      st["generation_jobs"][0]["finished_at"]
      == "2026-12-16T05:05:00Z")

# 12. sahi ISO string now waisi hi (simulated clock barkarar)
check("iso string passthrough",
      _now_iso("2026-12-16T10:35:00Z") == "2026-12-16T10:35:00Z")
# 13. naive string par Z judta hai, date-only poori ISO banti hai
check("naive string gets Z",
      _now_iso("2026-12-16T10:35:00") == "2026-12-16T10:35:00Z")
check("date-only full iso",
      _now_iso("2026-12-16") == "2026-12-16T00:00:00Z")
# 14. normal done pehle jaisa
st = state()
apply_job_result(st, "j1", {"generation_status": "done",
                            "media_url": "https://x/v.mp4",
                            "kind": "reel",
                            "media_sha256": "sha256-" + "a" * 64,
                            "media_bytes": 12345,
                            "remote_verified": True,
                            "approval_pending": {"status": "pending",
                                                 "probe_ok": True}})
check("normal done READY", st["posts"][0]["status"] == "READY")

print("%d/%d PASS" % (sum(PASS), len(PASS)))
sys.exit(0 if all(PASS) else 1)
