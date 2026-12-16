"""Cycle68 apply (16 Dec 2026): final persist fail par plan status
saaf "posted"/"attempted" banta tha jabki persisted state mein post
APPROVED + ledger attempting atka tha, posted_url kho jata tha
(reproduce kiya gaya). Fix: final persist ek baar retry (upsert
idempotent); phir bhi fail aur attempting bana tha toh
final_persist_failed marker + status par _persist_failed suffix.
Attempting duplicate-rok barkarar — poster dobara nahi chalega.
Asal post kuch nahi.
Chalao: python3 pipeline/tests/test_cycle68_final_persist_16dec.py"""
import copy
import datetime
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import channel_manifest as cm
import generation_jobs as gj

fails = []


def chk(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name
          + (f" {extra}" if extra and not cond else ""))
    if not cond:
        fails.append(name)


def plan_state():
    post = {"id": "p1", "channel": "snap", "platform": "",
            "destinations": ["instagram"],
            "status": "APPROVED", "scheduleDate": "2026-12-17",
            "scheduleTime": "19:00", "title": "Photo kahani",
            "caption": "cap #tag", "generation_kind": "photo_post",
            "media_url": "https://example.com/p.jpg",
            "asset_sha256": cm.asset_sha(b"photo-bytes")}
    post["approval_fingerprint"] = cm.approval_sha(post)
    post["approval_records"] = {
        "snap:instagram": {"approved": True,
                           "fingerprint": post["approval_fingerprint"]}}
    return {"posts": [post], "postingFinalOk": True}


img = os.path.join(tempfile.gettempdir(), "cycle68_photo.jpg")
with open(img, "wb") as fh:
    fh.write(b"photo-bytes")

os.environ.update(POSTING_ENABLED="true", POSTING_NOT_BEFORE="2026-12-17")
TODAY = datetime.datetime(2026, 12, 17, 19, 30)


def ok(*a, **k):
    return {"dry_run": False, "media_id": "12345678901"}


def boom(*a, **k):
    raise RuntimeError("poster down")


def run(st, poster, fail_final_times):
    """persist: pehli (attempting) hamesha safal; final persist
    fail_final_times baar fail, phir safal. Saved snapshots rakho."""
    saved = []
    state = {"n": 0}

    def persist(s):
        state["n"] += 1
        if state["n"] > 1 and state["n"] - 1 <= fail_final_times:
            raise RuntimeError("upsert down")
        saved.append(copy.deepcopy(s))

    plans = gj.posting_plans(st, local_files={"p1": img}, today=TODAY,
                             poster=poster, persist=persist)
    return plans, saved, state["n"]


# final persist ek baar fail, retry safal -> saaf posted, marker nahi
st = plan_state()
plans, saved, n = run(st, {"ig_photo": ok}, fail_final_times=1)
chk("retry-safal status posted", plans[0]["status"] == "posted", plans)
chk("retry-safal marker nahi",
    not plans[0].get("final_persist_failed"), plans)
chk("retry-safal persist 3 call", n == 3, n)
chk("retry-safal saved ledger posted",
    saved[-1]["postingLedger"][0]["status"] == "posted", saved[-1])

# final persist dono baar fail -> posted_persist_failed + marker,
# persisted state attempting/APPROVED (sach dikhta hai)
st = plan_state()
plans, saved, n = run(st, {"ig_photo": ok}, fail_final_times=2)
chk("dono-fail status posted_persist_failed",
    plans[0]["status"] == "posted_persist_failed", plans)
chk("dono-fail marker", plans[0].get("final_persist_failed") is True,
    plans)
chk("dono-fail persist_error hai", bool(plans[0].get("persist_error")),
    plans)
chk("dono-fail persisted attempting/APPROVED",
    saved[-1]["postingLedger"][0]["status"] == "attempting"
    and saved[-1]["posts"][0]["status"] == "APPROVED", saved[-1])

# genuine poster fail + final persist dono fail -> attempted_persist_failed
st = plan_state()
plans, saved, n = run(st, {"ig_photo": boom}, fail_final_times=2)
chk("poster-fail status attempted_persist_failed",
    plans[0]["status"] == "attempted_persist_failed", plans)
chk("poster-fail marker", plans[0].get("final_persist_failed") is True,
    plans)

# genuine poster fail + retry safal -> saaf attempted
st = plan_state()
plans, saved, n = run(st, {"ig_photo": boom}, fail_final_times=1)
chk("poster-fail retry-safal attempted",
    plans[0]["status"] == "attempted", plans)
chk("poster-fail retry-safal saved ledger failed",
    saved[-1]["postingLedger"][0]["status"] == "failed", saved[-1])

# final persist pehli baar safal -> koi badlav nahi (regression)
st = plan_state()
plans, saved, n = run(st, {"ig_photo": ok}, fail_final_times=0)
chk("pehli-safal posted", plans[0]["status"] == "posted", plans)
chk("pehli-safal persist 2 call", n == 2, n)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
