"""Cycle71 apply (16 Dec 2026): poster None lautaye toh final loop
ki koi branch nahi chalti thi (isinstance dict nahi, elif res is
not None bhi nahi) — ledger "attempting" atka, entry[platform]
None, agli har run already-attempting duplicate-rok, poster zero,
post kabhi POSTED nahi. Non-dict/exception/error par failed+retry
pehle se hai; None bhi wahi policy. Fix: elif -> else, None par
blocked + ledger failed. Asal post kuch nahi.
Chalao: python3 pipeline/tests/test_cycle71_poster_none_16dec.py"""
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
            "destinations": ["youtube", "instagram"],
            "status": "APPROVED", "scheduleDate": "2026-12-17",
            "scheduleTime": "19:00", "title": "Reel kahani",
            "caption": "cap #tag", "generation_kind": "reel",
            "media_url": "https://example.com/a.mp4",
            "asset_sha256": cm.asset_sha(b"reel-bytes")}
    post["approval_fingerprint"] = cm.approval_sha(post)
    post["approval_records"] = {
        f"snap:{p}": {"approved": True,
                      "fingerprint": post["approval_fingerprint"]}
        for p in post["destinations"]}
    return {"posts": [post], "postingFinalOk": True}


f = os.path.join(tempfile.gettempdir(), "cycle71_reel.mp4")
with open(f, "wb") as fh:
    fh.write(b"reel-bytes")

os.environ.update(POSTING_ENABLED="true", POSTING_NOT_BEFORE="2026-12-17")
TODAY = datetime.datetime(2026, 12, 17, 19, 30)
calls = []
yt_mode = ["none"]  # none | ok | string
ig_mode = ["ok"]


def yt(*a, **k):
    calls.append("yt")
    if yt_mode[0] == "none":
        return None
    if yt_mode[0] == "string":
        return "posted?"
    return {"dry_run": False, "video_id": "abcdefghijk",
            "url": "https://youtu.be/abcdefghijk"}


def ig(*a, **k):
    calls.append("ig")
    if ig_mode[0] == "none":
        return None
    return {"dry_run": False, "media_id": "12345678901"}


def run(st):
    return gj.posting_plans(st, local_files={"p1": f}, today=TODAY,
                            poster={"yt": yt, "ig": ig,
                                    "ig_photo": ig},
                            persist=lambda s: None)


def led(st, plat):
    return [e for e in st.get("postingLedger", [])
            if e.get("platform") == plat][0]


# 1) YT None + IG posted: partial, YT blocked+failed, post APPROVED
calls.clear(); yt_mode[0] = "none"; ig_mode[0] = "ok"
st = plan_state()
plans = run(st)
chk("run1 partial", plans[0]["status"] == "partial", plans)
chk("run1 yt blocked dict",
    isinstance(plans[0].get("youtube"), dict)
    and plans[0]["youtube"].get("status") == "blocked", plans)
chk("run1 yt ledger failed",
    led(st, "youtube")["status"] == "failed", st.get("postingLedger"))
chk("run1 post APPROVED",
    st["posts"][0]["status"] == "APPROVED", st["posts"][0])

# 2) agli run: YT retry chale, IG already-posted rok, phir POSTED
calls.clear(); yt_mode[0] = "ok"
plans = run(st)
chk("run2 sirf yt retry", calls == ["yt"], calls)
chk("run2 posted", plans[0]["status"] == "posted", plans)
chk("run2 post POSTED",
    st["posts"][0]["status"] == "POSTED", st["posts"][0])

# 3) dono None: attempted, dono ledger failed, retry dono chalein
calls.clear(); yt_mode[0] = "none"; ig_mode[0] = "none"
st = plan_state()
plans = run(st)
chk("dono none attempted", plans[0]["status"] == "attempted", plans)
chk("dono none ledger failed",
    led(st, "youtube")["status"] == "failed"
    and led(st, "instagram")["status"] == "failed",
    st.get("postingLedger"))
calls.clear(); yt_mode[0] = "ok"; ig_mode[0] = "ok"
plans = run(st)
chk("dono none retry dono", calls == ["yt", "ig"], calls)
chk("dono none retry posted", plans[0]["status"] == "posted", plans)

# 4) non-dict string barkarar: blocked + failed + retry
calls.clear(); yt_mode[0] = "string"; ig_mode[0] = "ok"
st = plan_state()
plans = run(st)
chk("string yt blocked",
    isinstance(plans[0].get("youtube"), dict)
    and plans[0]["youtube"].get("status") == "blocked", plans)
chk("string yt ledger failed",
    led(st, "youtube")["status"] == "failed", st.get("postingLedger"))

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
