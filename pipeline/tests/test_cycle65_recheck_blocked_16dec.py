"""Cycle65 apply (16 Dec 2026): per-delivery _recheck fail (approval
ke baad file badli) par poster ZERO chalta hai, par overall status
"attempted" jhooth banta tha; ab recheck_blocked marker se "blocked".
Mixed already-posted + recheck_blocked partial barkarar; genuine
poster raise attempted barkarar (Mercury ka chauda all-blocked patch
nahi liya, warna genuine fail bhi blocked ban jata). Asal post kuch
nahi.
Chalao: python3 pipeline/tests/test_cycle65_recheck_blocked_16dec.py"""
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


def plan_state(dests=("instagram",), ledger=None):
    post = {"id": "p1", "channel": "snap", "platform": "",
            "destinations": list(dests),
            "status": "APPROVED", "scheduleDate": "2026-12-17",
            "scheduleTime": "19:00", "title": "Photo kahani",
            "caption": "cap #tag", "generation_kind": "photo_post",
            "media_url": "https://example.com/a.jpg",
            "asset_sha256": cm.asset_sha(b"photo-bytes")}
    post["approval_fingerprint"] = cm.approval_sha(post)
    post["approval_records"] = {
        f"snap:{d}": {"approved": True,
                      "fingerprint": post["approval_fingerprint"]}
        for d in dests}
    st = {"posts": [post], "postingFinalOk": True}
    if ledger is not None:
        st["postingLedger"] = ledger
    return st


img = os.path.join(tempfile.gettempdir(), "cycle65_photo.jpg")


def fresh_img():
    with open(img, "wb") as fh:
        fh.write(b"photo-bytes")


os.environ.update(POSTING_ENABLED="true", POSTING_NOT_BEFORE="2026-12-17")
TODAY = datetime.datetime(2026, 12, 17, 19, 30)


def tamper_persist(_s):
    # attempting-ledger persist ke baad, _recheck se pehle file badli
    with open(img, "wb") as fh:
        fh.write(b"tampered-after-approval")


# recheck fail: poster zero, overall blocked, ledger failed
fresh_img()
calls = []
st = plan_state()
plans = gj.posting_plans(
    st, local_files={"p1": img}, today=TODAY,
    poster={"ig_photo": lambda *a, **k: calls.append("ig") or {}},
    persist=tamper_persist)
chk("recheck-blocked status blocked",
    plans[0]["status"] == "blocked", plans)
chk("instagram recheck_blocked marker",
    plans[0]["instagram"].get("recheck_blocked") is True, plans)
chk("poster zero", calls == [], calls)
chk("ledger failed (attempting atka nahi)",
    st.get("postingLedger")
    and st["postingLedger"][0]["status"] == "failed",
    st.get("postingLedger"))

# genuine poster raise: attempted barkarar
fresh_img()
def boom(*a, **k):
    raise RuntimeError("poster boom")
st = plan_state()
plans = gj.posting_plans(
    st, local_files={"p1": img}, today=TODAY,
    poster={"ig_photo": boom}, persist=lambda s: None)
chk("genuine poster raise attempted",
    plans[0]["status"] == "attempted", plans)
chk("genuine raise par recheck marker nahi",
    not plans[0]["instagram"].get("recheck_blocked"), plans)

# genuine poster blocked-return: attempted barkarar
fresh_img()
st = plan_state()
plans = gj.posting_plans(
    st, local_files={"p1": img}, today=TODAY,
    poster={"ig_photo": lambda *a, **k: {"status": "blocked",
                                         "error": "ig mana"}},
    persist=lambda s: None)
chk("poster blocked-return attempted",
    plans[0]["status"] == "attempted", plans)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
