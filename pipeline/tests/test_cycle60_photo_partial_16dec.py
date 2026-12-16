"""Cycle60 apply (16 Dec 2026): photo_post youtube not-applicable —
IG success par status posted (partial nahi), youtube ledger entry
nahi, yt poster zero; IG fail par attempted; gate band dry-run +
youtube blocked wajah. Asal post kuch nahi.
Chalao: python3 pipeline/tests/test_cycle60_photo_partial_16dec.py"""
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


def plan_state(sched="2026-12-17"):
    post = {"id": "p1", "channel": "snap", "platform": "",
            "destinations": ["youtube", "instagram"],
            "status": "APPROVED", "scheduleDate": sched,
            "scheduleTime": "19:00", "title": "Photo kahani",
            "caption": "cap #tag", "generation_kind": "photo_post",
            "media_url": "https://example.com/a.jpg",
            "asset_sha256": cm.asset_sha(b"photo-bytes")}
    post["approval_fingerprint"] = cm.approval_sha(post)
    post["approval_records"] = {
        "snap:youtube": {"approved": True,
                         "fingerprint": post["approval_fingerprint"]},
        "snap:instagram": {"approved": True,
                           "fingerprint": post["approval_fingerprint"]}}
    return {"posts": [post], "postingFinalOk": True}


img = os.path.join(tempfile.gettempdir(), "cycle60_photo.jpg")
with open(img, "wb") as fh:
    fh.write(b"photo-bytes")

# gate khula + IG success -> posted, youtube ledger nahi, yt zero
os.environ.update(POSTING_ENABLED="true", POSTING_NOT_BEFORE="2026-12-17")
calls = []
st = plan_state()
plans = gj.posting_plans(
    st, local_files={"p1": img},
    today=datetime.datetime(2026, 12, 17, 19, 30),
    poster={"ig_photo": lambda channel, image_url, caption, today=None,
            state=None: {"dry_run": False, "media_id": "media-photo-1"},
            "yt": lambda *a, **k: calls.append("yt") or {}},
    persist=lambda s: None)
chk("photo IG success -> posted", plans[0]["status"] == "posted", plans)
chk("youtube blocked wajah barkarar",
    plans[0]["youtube"]["status"] == "blocked", plans)
led = st.get("posting_ledger") or st.get("postingLedger") or []
chk("youtube ledger entry nahi",
    not any(isinstance(e, dict) and e.get("platform") == "youtube"
            for e in led), led)
chk("yt poster zero", calls == [], calls)
chk("post POSTED", st["posts"][0]["status"] == "POSTED", st["posts"][0])

# gate khula + IG fail -> attempted
st = plan_state()
plans = gj.posting_plans(
    st, local_files={"p1": img},
    today=datetime.datetime(2026, 12, 17, 19, 30),
    poster={"ig_photo": lambda channel, image_url, caption, today=None,
            state=None: {"error": "ig fail"},
            "yt": lambda *a, **k: calls.append("yt") or {}},
    persist=lambda s: None)
chk("photo IG fail -> attempted", plans[0]["status"] == "attempted", plans)
chk("yt poster ab bhi zero", calls == [], calls)

# gate band -> dry-run + youtube blocked wajah
for k in ("POSTING_ENABLED", "POSTING_NOT_BEFORE"):
    os.environ.pop(k, None)
plans = gj.posting_plans(
    plan_state("2026-12-16"),
    today=datetime.datetime(2026, 12, 16, 19, 30),
    poster={"yt": lambda *a, **k: calls.append("yt") or {}})
chk("gate band dry-run", plans[0]["status"] == "dry-run", plans)
chk("gate band youtube blocked wajah",
    plans[0]["youtube"]["status"] == "blocked", plans)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
