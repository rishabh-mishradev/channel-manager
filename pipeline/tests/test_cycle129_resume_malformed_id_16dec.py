"""Cycle129: resume_waiting malformed-id / non-dict state band.

Cycle128 ke baad resume bacha hua id-raasta tha: state=None/list par
AttributeError crash; id=["a"] job_id=["a"] se resume hokar queued
orphan banta tha (find_queued use kabhi uthayega nahi, ok True
jhooth); id=1 wala job job_id=True se galat resume ho jata tha.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from supabase_sync import resume_waiting  # noqa: E402

PASS = []
ENV = {"GROQ_API_KEY": "x"}


def check(name, cond):
    PASS.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name)


def waiting(jid):
    return {"generation_jobs": [
        {"id": jid, "generation_status": "WAITING_FOR_FREE_QUOTA"}]}


# 1-2. non-dict state crash nahi
check("state None no crash",
      resume_waiting(None, "j1", env=ENV)["ok"] is False)
check("state list no crash",
      resume_waiting([], "j1", env=ENV)["ok"] is False)

# 3. malformed list id resume nahi, state untouched
st = waiting(["a"])
r = resume_waiting(st, ["a"], env=ENV)
check("list id not resumed, untouched",
      r["ok"] is False and r["resumed"] is False
      and st["generation_jobs"][0]["generation_status"]
      == "WAITING_FOR_FREE_QUOTA")

# 4. bool/int takraav: id=1, job_id=True resume nahi
st = waiting(1)
r = resume_waiting(st, True, env=ENV)
check("int id + bool job_id not resumed",
      r["resumed"] is False
      and st["generation_jobs"][0]["generation_status"]
      == "WAITING_FOR_FREE_QUOTA")

# 5. khaali/None job_id resume nahi
check("empty job_id not resumed",
      resume_waiting(waiting("j1"), "", env=ENV)["resumed"] is False)
check("None job_id not resumed",
      resume_waiting(waiting("j1"), None, env=ENV)["resumed"] is False)

# 6. normal string id + provider ready = resume (barkarar)
st = waiting("j1")
r = resume_waiting(st, "j1", env=ENV)
check("normal resume works",
      r == {"ok": True, "resumed": True}
      and st["generation_jobs"][0]["generation_status"] == "queued"
      and st["generation_jobs"][0]["generation_lifecycle"] == "queued")

# 7. provider na ho toh WAITING hi rahe (barkarar)
st = waiting("j1")
r = resume_waiting(st, "j1", env={})
check("no provider stays waiting",
      r["ok"] is False and r["resumed"] is False
      and st["generation_jobs"][0]["generation_status"]
      == "WAITING_FOR_FREE_QUOTA")

# 8. dobara resume duplicate nahi (barkarar)
r = resume_waiting(waiting("j1"), "nope", env=ENV)
check("unknown job not found", r["ok"] is False and r["resumed"] is False)

print(f"\n{sum(PASS)}/{len(PASS)} PASS")
sys.exit(0 if all(PASS) else 1)
