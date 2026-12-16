"""Cycle63 apply (16 Dec 2026): attempting-persist fail par har
platform persist_blocked, poster ZERO, par overall status
"attempted" jhooth tha; ab "blocked". Mixed already-posted +
persist_blocked purana partial counting rakhta hai; genuine poster
fail attempted barkarar. Asal post kuch nahi.
Chalao: python3 pipeline/tests/test_cycle63_persist_blocked_16dec.py"""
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


def plan_state(kind="photo_post", dests=("instagram",), ledger=None,
               media="https://example.com/a.jpg"):
    post = {"id": "p1", "channel": "snap", "platform": "",
            "destinations": list(dests),
            "status": "APPROVED", "scheduleDate": "2026-12-17",
            "scheduleTime": "19:00", "title": "Photo kahani",
            "caption": "cap #tag", "generation_kind": kind,
            "media_url": media,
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


img = os.path.join(tempfile.gettempdir(), "cycle63_photo.jpg")
with open(img, "wb") as fh:
    fh.write(b"photo-bytes")

os.environ.update(POSTING_ENABLED="true", POSTING_NOT_BEFORE="2026-12-17")
TODAY = datetime.datetime(2026, 12, 17, 19, 30)


def bad_persist(s):
    raise RuntimeError("disk full")


def run(st, poster, persist=lambda s: None):
    return gj.posting_plans(st, local_files={"p1": img}, today=TODAY,
                            poster=poster, persist=persist)


# photo IG persist fail: blocked, poster zero, ledger attempting barkarar
calls = []
st = plan_state()
plans = run(st, {"ig_photo": lambda *a, **k: calls.append("ig") or {}},
            persist=bad_persist)
chk("persist fail status blocked", plans[0]["status"] == "blocked", plans)
chk("instagram persist_blocked barkarar",
    plans[0]["instagram"].get("persist_blocked") is True, plans)
chk("poster zero", calls == [], calls)
# Cycle69 sudhaar: poster zero chala tha, isliye ledger attempting
# chhodna galat tha — baad wala persist/upsert use save karke agli
# run hamesha already-attempting par atka deta tha. Ab failed revert.
chk("ledger failed revert (poster zero, Cycle69)",
    st["postingLedger"][0]["status"] == "failed",
    st.get("postingLedger"))

# reel dono platform persist fail: blocked, dono poster zero
calls = []
st = plan_state(kind="reel", dests=("youtube", "instagram"),
                media="https://example.com/a.mp4")
plans = run(st, {"yt": lambda *a, **k: calls.append("yt") or {},
                 "ig": lambda *a, **k: calls.append("ig") or {}},
            persist=bad_persist)
chk("reel dono persist fail blocked",
    plans[0]["status"] == "blocked", plans)
chk("reel poster zero", calls == [], calls)

# mixed: YT already-posted + IG persist fail -> partial barkarar
calls = []
led = [{"post_id": "p1", "platform": "youtube", "status": "posted",
        "posted_url": "https://example.com/watch/1"}]
st = plan_state(kind="reel", dests=("youtube", "instagram"),
                ledger=led, media="https://example.com/a.mp4")
plans = run(st, {"yt": lambda *a, **k: calls.append("yt") or {},
                 "ig": lambda *a, **k: calls.append("ig") or {}},
            persist=bad_persist)
chk("mixed already-posted+persist_blocked partial",
    plans[0]["status"] == "partial", plans)
chk("mixed poster zero", calls == [], calls)

# genuine IG poster fail: attempted barkarar
st = plan_state()
plans = run(st, {"ig_photo": lambda *a, **k: {"error": "boom"}})
chk("genuine fail attempted", plans[0]["status"] == "attempted", plans)

# dry-run barkarar
for k in ("POSTING_ENABLED", "POSTING_NOT_BEFORE"):
    os.environ.pop(k, None)
st = plan_state()
st["postingFinalOk"] = False
plans = run(st, {}, persist=bad_persist)
chk("dry-run barkarar", plans[0]["status"] == "dry-run", plans)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
