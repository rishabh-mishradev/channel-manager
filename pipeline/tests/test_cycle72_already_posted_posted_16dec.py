"""Cycle72 apply (16 Dec 2026): saare effective platform pehle se
already-posted hon toh entry "posted", poster zero (duplicate rok
sahi) — par post APPROVED hi atka rehta tha, kyunki POSTED sirf
_save_publish_result (genuine poster success) karta hai aur
already-posted final loop mein continue hota hai. Har run re-plan,
post queue se kabhi bahar nahi. Fix: final loop ke baad saare
effective success (posted/already-posted) hon toh post POSTED,
posted_url khaali ho toh already-posted entry se bharo.
already-attempting success nahi. Asal post kuch nahi.
Chalao: python3 pipeline/tests/test_cycle72_already_posted_posted_16dec.py"""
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


def plan_state(kind="reel", dests=("youtube", "instagram"),
               media_url="https://example.com/a.mp4"):
    post = {"id": "p1", "channel": "snap", "platform": "",
            "destinations": list(dests),
            "status": "APPROVED", "scheduleDate": "2026-12-17",
            "scheduleTime": "19:00", "title": "Reel kahani",
            "caption": "cap #tag", "generation_kind": kind,
            "media_url": media_url,
            "asset_sha256": cm.asset_sha(b"reel-bytes")}
    post["approval_fingerprint"] = cm.approval_sha(post)
    post["approval_records"] = {
        f"snap:{p}": {"approved": True,
                      "fingerprint": post["approval_fingerprint"]}
        for p in dests}
    return {"posts": [post], "postingFinalOk": True}


f = os.path.join(tempfile.gettempdir(), "cycle72_reel.mp4")
with open(f, "wb") as fh:
    fh.write(b"reel-bytes")

os.environ.update(POSTING_ENABLED="true", POSTING_NOT_BEFORE="2026-12-17")
TODAY = datetime.datetime(2026, 12, 17, 19, 30)
calls = []
yt_mode = ["ok"]   # ok | fake | fail
ig_mode = ["ok"]


def yt(*a, **k):
    calls.append("yt")
    if yt_mode[0] == "fake":
        return {"dry_run": False, "url": "https://evil.example/x"}
    if yt_mode[0] == "fail":
        return {"error": "yt fail"}
    return {"dry_run": False, "video_id": "abcdefghijk",
            "url": "https://youtu.be/abcdefghijk"}


def ig(*a, **k):
    calls.append("ig")
    if ig_mode[0] == "fail":
        return {"error": "ig fail"}
    return {"dry_run": False, "media_id": "12345678901"}


def run(st):
    return gj.posting_plans(st, local_files={"p1": f}, today=TODAY,
                            poster={"yt": yt, "ig": ig,
                                    "ig_photo": ig},
                            persist=lambda s: None)


def led(st, plat, status, url=""):
    st.setdefault("postingLedger", []).append(
        {"post_id": "p1", "platform": plat, "status": status,
         "posted_url": url})


YT_URL = "https://youtu.be/abcdefghijk"
IG_URL = "https://www.instagram.com/reel/12345678901/"

# 1) dono already-posted: entry posted, poster zero, post POSTED,
#    posted_url bhara; agli run plan khaali (queue se bahar)
calls.clear(); yt_mode[0] = "ok"; ig_mode[0] = "ok"
st = plan_state()
led(st, "youtube", "posted", YT_URL)
led(st, "instagram", "posted", IG_URL)
plans = run(st)
chk("dono already entry posted", plans[0]["status"] == "posted", plans)
chk("dono already poster zero", calls == [], calls)
chk("dono already post POSTED",
    st["posts"][0]["status"] == "POSTED", st["posts"][0])
chk("dono already posted_url bhara",
    bool(st["posts"][0].get("posted_url")), st["posts"][0])
plans = run(st)
chk("agli run plan khaali", plans == [], plans)

# 2) ek already-posted + dusra genuine success: POSTED barkarar
calls.clear()
st = plan_state()
led(st, "youtube", "posted", YT_URL)
plans = run(st)
chk("already+success sirf ig chala", calls == ["ig"], calls)
chk("already+success POSTED",
    plans[0]["status"] == "posted"
    and st["posts"][0]["status"] == "POSTED", plans)

# 3) ek already-posted + dusra fail: partial, post APPROVED
calls.clear(); ig_mode[0] = "fail"
st = plan_state()
led(st, "youtube", "posted", YT_URL)
plans = run(st)
chk("already+fail partial APPROVED",
    plans[0]["status"] == "partial"
    and st["posts"][0]["status"] == "APPROVED", plans)
ig_mode[0] = "ok"

# 4) ek already-posted + dusra already-attempting: APPROVED,
#    poster zero, duplicate-rok barkarar
calls.clear()
st = plan_state()
led(st, "youtube", "posted", YT_URL)
led(st, "instagram", "attempting")
plans = run(st)
chk("already+attempting APPROVED poster zero",
    st["posts"][0]["status"] == "APPROVED" and calls == [], plans)

# 5) nakli url (_save reject) + already-posted: entry blocked,
#    post APPROVED — fix galti se POSTED nahi kare
calls.clear(); yt_mode[0] = "fake"
st = plan_state()
led(st, "instagram", "posted", IG_URL)
plans = run(st)
chk("fake url blocked APPROVED",
    plans[0]["youtube"].get("status") == "blocked"
    and st["posts"][0]["status"] == "APPROVED", plans)
yt_mode[0] = "ok"

# 6) photo_post: effective sirf instagram, already-posted -> POSTED
calls.clear()
st = plan_state(kind="photo_post",
                media_url="https://example.com/a.jpg")
led(st, "instagram", "posted", IG_URL)
plans = run(st)
chk("photo already POSTED poster zero",
    st["posts"][0]["status"] == "POSTED" and calls == [], plans)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
