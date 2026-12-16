"""Cycle62 apply (16 Dec 2026): photo_post destinations sirf
["youtube"] -> effective plats khaali, koi poster nahi chala,
status "attempted" jhooth tha; ab "blocked". Dry-run aur
photo IG+YT / reel raste untouched. Asal post kuch nahi.
Chalao: python3 pipeline/tests/test_cycle62_photo_yt_only_16dec.py"""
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


def plan_state(kind="photo_post", dests=("youtube",),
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
    return {"posts": [post], "postingFinalOk": True}


img = os.path.join(tempfile.gettempdir(), "cycle62_photo.jpg")
with open(img, "wb") as fh:
    fh.write(b"photo-bytes")

os.environ.update(POSTING_ENABLED="true", POSTING_NOT_BEFORE="2026-12-17")
TODAY = datetime.datetime(2026, 12, 17, 19, 30)


def run(st, poster):
    return gj.posting_plans(st, local_files={"p1": img}, today=TODAY,
                            poster=poster, persist=lambda s: None)


# photo yt-only allowed: blocked, poster zero, ledger khaali
calls = []
st = plan_state()
plans = run(st, {"ig_photo": lambda *a, **k: calls.append("ig") or {},
                 "yt": lambda *a, **k: calls.append("yt") or {}})
chk("photo yt-only status blocked", plans[0]["status"] == "blocked", plans)
chk("photo yt-only youtube entry blocked",
    plans[0]["youtube"]["status"] == "blocked", plans)
chk("poster zero", calls == [], calls)
chk("ledger mein attempting nahi",
    not st.get("postingLedger"), st.get("postingLedger"))

# photo ig+yt IG success: posted (Cycle60 barkarar)
st = plan_state(dests=("youtube", "instagram"))
plans = run(st, {"ig_photo": lambda *a, **k: {
                     "dry_run": False, "media_id": "17912345678901234"},
                 "yt": lambda *a, **k: calls.append("yt") or {}})
chk("photo ig+yt success posted", plans[0]["status"] == "posted", plans)

# photo ig fail: attempted barkarar
st = plan_state(dests=("instagram",))
plans = run(st, {"ig_photo": lambda *a, **k: {"error": "boom"}})
chk("photo ig fail attempted", plans[0]["status"] == "attempted", plans)

# reel yt success: posted barkarar
st = plan_state(kind="reel", dests=("youtube",),
                media="https://example.com/a.mp4")
plans = run(st, {"yt": lambda *a, **k: {
                     "dry_run": False,
                     "video_id": "dQw4w9WgXcQ",
                     "url": "https://youtu.be/dQw4w9WgXcQ"}})
chk("reel yt success posted", plans[0]["status"] == "posted", plans)

# dry-run: taala band, photo yt-only status dry-run hi
for k in ("POSTING_ENABLED", "POSTING_NOT_BEFORE"):
    os.environ.pop(k, None)
st = plan_state()
st["postingFinalOk"] = False
plans = run(st, {})
chk("photo yt-only dry-run", plans[0]["status"] == "dry-run", plans)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
