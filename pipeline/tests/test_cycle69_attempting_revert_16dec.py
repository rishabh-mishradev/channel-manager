"""Cycle69 apply (16 Dec 2026): attempting-persist fail par poster
ZERO chalta hai, par ledger in-memory "attempting" reh jata tha.
Final persist ya caller (nightly_run) ka final upsert safal hote hi
attempting save ho jata tha aur agli har run already-attempting
duplicate-rok par hamesha atki rehti thi — post kabhi try hi nahi
hua tha. Fix: attempting-persist fail par un ledger entries ko
"failed" par revert karo (poster zero, duplicate risk nahi; persist
aadha likh kar fail hua ho toh baad wala upsert failed se overwrite
karega). Attempting-persist safal + poster chala ho toh attempting
duplicate-rok barkarar. Asal post kuch nahi.
Chalao: python3 pipeline/tests/test_cycle69_attempting_revert_16dec.py"""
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


img = os.path.join(tempfile.gettempdir(), "cycle69_photo.jpg")
with open(img, "wb") as fh:
    fh.write(b"photo-bytes")

os.environ.update(POSTING_ENABLED="true", POSTING_NOT_BEFORE="2026-12-17")
TODAY = datetime.datetime(2026, 12, 17, 19, 30)
calls = []


def ok(*a, **k):
    calls.append("ig")
    return {"dry_run": False, "media_id": "12345678901"}


def run(st, persist):
    return gj.posting_plans(st, local_files={"p1": img}, today=TODAY,
                            poster={"ig_photo": ok}, persist=persist)


# 1) attempting-persist fail, final persist safal (transient):
#    poster zero, status blocked, persisted ledger failed (attempting nahi)
calls.clear()
st = plan_state()
saved = []
n = [0]


def transient(s):
    n[0] += 1
    if n[0] == 1:
        raise RuntimeError("disk full")
    saved.append(copy.deepcopy(s))


plans = run(st, transient)
chk("transient status blocked", plans[0]["status"] == "blocked", plans)
chk("transient poster zero", calls == [], calls)
chk("transient ledger failed revert",
    st["postingLedger"][0]["status"] == "failed", st.get("postingLedger"))
chk("persisted ledger attempting nahi",
    saved and saved[-1]["postingLedger"][0]["status"] == "failed",
    saved[-1].get("postingLedger") if saved else None)

# 2) agli run wahi state se: already-attempting rok nahi, poster chalta hai
calls.clear()
plans = run(st, lambda s: None)
chk("agli run poster chala", calls == ["ig"], calls)
chk("agli run posted", plans[0]["status"] == "posted", plans)

# 3) attempting-persist hamesha fail: ledger failed, poster zero, blocked
calls.clear()
st = plan_state()


def always_bad(s):
    raise RuntimeError("disk full")


plans = run(st, always_bad)
chk("always-fail blocked", plans[0]["status"] == "blocked", plans)
chk("always-fail poster zero", calls == [], calls)
chk("always-fail ledger failed",
    st["postingLedger"][0]["status"] == "failed", st.get("postingLedger"))

# 4) happy path barkarar: persist safal, poster, posted
calls.clear()
st = plan_state()
plans = run(st, lambda s: None)
chk("happy posted", plans[0]["status"] == "posted", plans)
chk("happy ledger posted",
    st["postingLedger"][0]["status"] == "posted", st.get("postingLedger"))

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
