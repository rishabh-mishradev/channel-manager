"""Cycle52 apply (16 Dec 2026): Mercury v12 photo-post seen-hashes
draft asal code mein — migrate/casRebase (app.js, JS test alag),
apply_job_result append, _rebase_state union-merge.
Muse-verify sudhaar: present-None malformed-skip, non-string
novelty_hash par crash nahi; draft mein missing Python rebase
union bhi juda.
Chalao: python3 pipeline/tests/test_apply_cycle52_photo_post_seen_hashes_16dec.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import supabase_sync as ss

fails = []


def chk(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name
          + (f" {extra}" if extra and not cond else ""))
    if not cond:
        fails.append(name)


A, B, C = "a" * 64, "b" * 64, "c" * 64

# apply_job_result: absent key par nayi list
st = {}
ss.apply_job_result(st, "job1", {"generation_status": "done",
                                 "novelty_hash": A})
chk("absent-key nayi list", st.get("photoPostSeenHashes") == [A], st)

# append + dedupe
ss.apply_job_result(st, "job2", {"generation_status": "done",
                                 "novelty_hash": B})
ss.apply_job_result(st, "job3", {"generation_status": "done",
                                 "novelty_hash": B})
chk("append+dedupe", st["photoPostSeenHashes"] == [A, B], st)

# uppercase / galat hash reject
st2 = {}
ss.apply_job_result(st2, "j", {"generation_status": "done",
                               "novelty_hash": "A" * 64})
chk("uppercase reject, key nahi bani",
    "photoPostSeenHashes" not in st2, st2)

# blocked par nahi judta
st3 = {}
ss.apply_job_result(st3, "j", {"generation_status": "blocked",
                               "novelty_hash": A})
chk("blocked par nahi", "photoPostSeenHashes" not in st3, st3)

# present-malformed (string / None) haath nahi lagta
for bad in ("not-a-list", None, {"x": 1}):
    st4 = {"photoPostSeenHashes": bad}
    ss.apply_job_result(st4, "j", {"generation_status": "done",
                                   "novelty_hash": A})
    chk(f"malformed {type(bad).__name__} untouched",
        st4["photoPostSeenHashes"] is bad, st4)

# non-string novelty_hash crash nahi
for bad in (123, [A], None, {"h": A}):
    st5 = {}
    ss.apply_job_result(st5, "j", {"generation_status": "done",
                                   "novelty_hash": bad})
    chk(f"non-string novelty {type(bad).__name__} ignore",
        "photoPostSeenHashes" not in st5, st5)

# list ke andar galat entry saaf, sahi bache, cap 1000
st6 = {"photoPostSeenHashes": [A, "galat", 5, B]}
ss.apply_job_result(st6, "j", {"generation_status": "done",
                               "novelty_hash": C})
chk("andar ki galat entry saaf", st6["photoPostSeenHashes"] == [A, B, C], st6)
st7 = {"photoPostSeenHashes": [f"{i:064x}" for i in range(1000)]}
ss.apply_job_result(st7, "j", {"generation_status": "done",
                               "novelty_hash": "f" * 64})
chk("cap 1000", len(st7["photoPostSeenHashes"]) == 1000
    and st7["photoPostSeenHashes"][-1] == "f" * 64, len(st7["photoPostSeenHashes"]))

# _rebase_state union: dono taraf ke hash bachein
notes = []
r = ss._rebase_state({"photoPostSeenHashes": [A]},
                     {"photoPostSeenHashes": [A, B]},
                     {"photoPostSeenHashes": [A, C]}, notes)
chk("rebase union", sorted(r["photoPostSeenHashes"]) == sorted([A, B, C]), r)

# absent everywhere: key nahi judti
r2 = ss._rebase_state({}, {}, {}, [])
chk("rebase absent-everywhere key nahi", "photoPostSeenHashes" not in r2, r2)

# malformed rebase fail-closed
for bad in ("not-a-list", None, ["XYZ"], [123]):
    try:
        ss._rebase_state({}, {"photoPostSeenHashes": bad}, {}, [])
        chk(f"rebase malformed {bad!r} fail-closed", False, "no raise")
    except ss.SupabaseConflictError:
        chk(f"rebase malformed {type(bad).__name__} fail-closed", True)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
