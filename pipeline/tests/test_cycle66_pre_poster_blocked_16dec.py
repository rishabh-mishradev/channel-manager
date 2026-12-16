"""Cycle66 apply (16 Dec 2026): pre-poster blocked case (photo_post
https media_url nahi, temp host fail, poster callable nahi) mein
poster ZERO chalta hai, par overall status "attempted" jhooth banta
tha; ab pre_poster_blocked marker se "blocked". Mixed already-posted
+ pre_poster_blocked partial barkarar; genuine poster raise attempted
barkarar. Mercury ka main case (YT download fail) asal mein pehle
approval-download par hi overall blocked ho jata hai — dusra download
branch unreachable hai, marker sirf consistency ke liye hai. Asal post
kuch nahi.
Chalao: python3 pipeline/tests/test_cycle66_pre_poster_blocked_16dec.py"""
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


def plan_state(kind="photo_post", dests=("instagram",), media="",
               ledger=None):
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


img = os.path.join(tempfile.gettempdir(), "cycle66_photo.jpg")
with open(img, "wb") as fh:
    fh.write(b"photo-bytes")

os.environ.update(POSTING_ENABLED="true", POSTING_NOT_BEFORE="2026-12-17")
TODAY = datetime.datetime(2026, 12, 17, 19, 30)


def run(st, poster):
    return gj.posting_plans(st, local_files={"p1": img}, today=TODAY,
                            poster=poster, persist=lambda s: None)


# photo https media_url nahi: poster zero, overall blocked
calls = []
st = plan_state()
plans = run(st, {"ig_photo": lambda *a, **k: calls.append("ig") or {}})
chk("photo-https-nahi status blocked",
    plans[0]["status"] == "blocked", plans)
chk("instagram pre_poster_blocked marker",
    plans[0]["instagram"].get("pre_poster_blocked") is True, plans)
chk("poster zero", calls == [], calls)

# temp host fail (reel, IG local file, https nahi): blocked
calls = []
st = plan_state(kind="reel")
def host_boom(_p):
    raise RuntimeError("host down")
plans = run(st, {"host": host_boom,
                 "ig": lambda *a, **k: calls.append("ig") or {}})
chk("host-fail status blocked", plans[0]["status"] == "blocked", plans)
chk("host-fail marker",
    plans[0]["instagram"].get("pre_poster_blocked") is True, plans)
chk("host-fail poster zero", calls == [], calls)

# mixed: YT already-posted + IG host fail -> partial barkarar
led = [{"post_id": "p1", "platform": "youtube", "status": "posted",
        "posted_url": "https://example.com/watch/1"}]
st = plan_state(kind="reel", dests=("youtube", "instagram"),
                ledger=led)
plans = run(st, {"host": host_boom,
                 "ig": lambda *a, **k: calls.append("ig") or {}})
chk("mixed already-posted+pre_poster partial",
    plans[0]["status"] == "partial", plans)

# genuine poster raise: attempted barkarar, marker nahi
def boom(*a, **k):
    raise RuntimeError("poster boom")
st = plan_state(media="https://example.com/a.jpg")
plans = run(st, {"ig_photo": boom})
chk("genuine poster raise attempted",
    plans[0]["status"] == "attempted", plans)
chk("genuine raise par marker nahi",
    not plans[0]["instagram"].get("pre_poster_blocked"), plans)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
