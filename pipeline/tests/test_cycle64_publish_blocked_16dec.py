"""Cycle64 apply (16 Dec 2026): publish_decision har platform rok de
toh poster ZERO, ledger khaali, par overall status "attempted"
jhooth banta tha; ab publish_blocked marker se "blocked". Mixed
already-posted + publish_blocked partial barkarar; genuine poster
fail attempted barkarar. Asal post kuch nahi.
Chalao: python3 pipeline/tests/test_cycle64_publish_blocked_16dec.py"""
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
               media="https://example.com/a.jpg", approve=True):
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
        for d in dests} if approve else {}
    st = {"posts": [post], "postingFinalOk": True}
    if ledger is not None:
        st["postingLedger"] = ledger
    return st


img = os.path.join(tempfile.gettempdir(), "cycle64_photo.jpg")
with open(img, "wb") as fh:
    fh.write(b"photo-bytes")

os.environ.update(POSTING_ENABLED="true", POSTING_NOT_BEFORE="2026-12-17")
TODAY = datetime.datetime(2026, 12, 17, 19, 30)


def run(st, poster, persist=lambda s: None):
    return gj.posting_plans(st, local_files={"p1": img}, today=TODAY,
                            poster=poster, persist=persist)


# approval nahi: publish_decision blocked, poster zero, overall blocked
calls = []
st = plan_state(approve=False)
plans = run(st, {"ig_photo": lambda *a, **k: calls.append("ig") or {}})
chk("publish-blocked status blocked",
    plans[0]["status"] == "blocked", plans)
chk("instagram publish_blocked marker",
    plans[0]["instagram"].get("publish_blocked") is True, plans)
chk("poster zero", calls == [], calls)
chk("ledger khaali (attempt hua hi nahi)",
    not st.get("postingLedger"), st.get("postingLedger"))

# reel dono platform approval nahi: blocked, dono poster zero
calls = []
st = plan_state(kind="reel", dests=("youtube", "instagram"),
                media="https://example.com/a.mp4", approve=False)
plans = run(st, {"yt": lambda *a, **k: calls.append("yt") or {},
                 "ig": lambda *a, **k: calls.append("ig") or {}})
chk("reel dono publish-blocked blocked",
    plans[0]["status"] == "blocked", plans)
chk("reel poster zero", calls == [], calls)

# mixed: YT already-posted + IG approval nahi -> partial barkarar
calls = []
led = [{"post_id": "p1", "platform": "youtube", "status": "posted",
        "posted_url": "https://example.com/watch/1"}]
st = plan_state(kind="reel", dests=("youtube", "instagram"),
                ledger=led, media="https://example.com/a.mp4")
st["posts"][0]["approval_records"] = {
    "snap:youtube": {"approved": True,
                     "fingerprint":
                     st["posts"][0]["approval_fingerprint"]}}
plans = run(st, {"yt": lambda *a, **k: calls.append("yt") or {},
                 "ig": lambda *a, **k: calls.append("ig") or {}})
chk("mixed already-posted+publish_blocked partial",
    plans[0]["status"] == "partial", plans)
chk("mixed poster zero", calls == [], calls)

# genuine IG poster fail: attempted barkarar
st = plan_state()
plans = run(st, {"ig_photo": lambda *a, **k: {"error": "boom"}})
chk("genuine fail attempted", plans[0]["status"] == "attempted", plans)

# dry-run barkarar
for k in ("POSTING_ENABLED", "POSTING_NOT_BEFORE"):
    os.environ.pop(k, None)
st = plan_state(approve=False)
st["postingFinalOk"] = False
plans = run(st, {})
chk("dry-run barkarar", plans[0]["status"] == "dry-run", plans)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
