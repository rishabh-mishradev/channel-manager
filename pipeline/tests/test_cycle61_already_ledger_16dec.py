"""Cycle61 apply (16 Dec 2026): already-posted/already-attempting
duplicate-rok entry final ledger loop mein untouched — entry blocked
nahi banti, ledger attempting->failed nahi hota, poster zero.
Asal post kuch nahi.
Chalao: python3 pipeline/tests/test_cycle61_already_ledger_16dec.py"""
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


def plan_state(kind="photo_post", ledger=None, media="https://example.com/a.jpg"):
    post = {"id": "p1", "channel": "snap", "platform": "",
            "destinations": ["youtube", "instagram"],
            "status": "APPROVED", "scheduleDate": "2026-12-17",
            "scheduleTime": "19:00", "title": "Photo kahani",
            "caption": "cap #tag", "generation_kind": kind,
            "media_url": media,
            "asset_sha256": cm.asset_sha(b"photo-bytes")}
    post["approval_fingerprint"] = cm.approval_sha(post)
    post["approval_records"] = {
        "snap:youtube": {"approved": True,
                         "fingerprint": post["approval_fingerprint"]},
        "snap:instagram": {"approved": True,
                           "fingerprint": post["approval_fingerprint"]}}
    st = {"posts": [post], "postingFinalOk": True}
    if ledger is not None:
        st["postingLedger"] = ledger
    return st


img = os.path.join(tempfile.gettempdir(), "cycle61_photo.jpg")
with open(img, "wb") as fh:
    fh.write(b"photo-bytes")

os.environ.update(POSTING_ENABLED="true", POSTING_NOT_BEFORE="2026-12-17")
TODAY = datetime.datetime(2026, 12, 17, 19, 30)


def run(st, poster):
    return gj.posting_plans(st, local_files={"p1": img}, today=TODAY,
                            poster=poster, persist=lambda s: None)


# photo IG already-attempting (crash leftover): entry + ledger barkarar
calls = []
led = [{"post_id": "p1", "platform": "instagram", "status": "attempting"}]
st = plan_state(ledger=led)
plans = run(st, {"ig_photo": lambda *a, **k: calls.append("ig") or {},
                 "yt": lambda *a, **k: calls.append("yt") or {}})
chk("already-attempting entry barkarar",
    plans[0]["instagram"]["status"] == "already-attempting", plans)
chk("ledger attempting failed nahi hua",
    led[0]["status"] == "attempting", led)
chk("poster zero", calls == [], calls)
chk("status posted nahi (unknown)",
    plans[0]["status"] == "attempted", plans)

# photo IG already-posted: success count, entry barkarar
calls = []
led = [{"post_id": "p1", "platform": "instagram", "status": "posted",
        "posted_url": "https://example.com/post/1"}]
st = plan_state(ledger=led)
plans = run(st, {"ig_photo": lambda *a, **k: calls.append("ig") or {},
                 "yt": lambda *a, **k: calls.append("yt") or {}})
chk("already-posted entry barkarar",
    plans[0]["instagram"]["status"] == "already-posted", plans)
chk("already-posted -> status posted",
    plans[0]["status"] == "posted", plans)
chk("ledger posted barkarar", led[0]["status"] == "posted", led)
chk("poster zero (already-posted)", calls == [], calls)

# reel mixed: YT already-posted + IG success -> posted, yt poster zero
calls = []
led = [{"post_id": "p1", "platform": "youtube", "status": "posted",
        "posted_url": "https://example.com/watch/1"}]
st = plan_state(kind="reel", ledger=led, media="https://example.com/a.mp4")
plans = run(st, {"ig": lambda *a, **k: {"dry_run": False,
                                        "media_id": "17912345678901234"},
                 "yt": lambda *a, **k: calls.append("yt") or {}})
chk("mixed YT already-posted barkarar",
    plans[0]["youtube"]["status"] == "already-posted", plans)
chk("mixed status posted", plans[0]["status"] == "posted", plans)
chk("yt poster zero (mixed)", calls == [], calls)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
