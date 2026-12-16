"""Cycle70 apply (16 Dec 2026): _save_publish_result pehle platform
success par hi post POSTED kar deta tha. Reel YT posted + IG fail
par entry partial par post POSTED, agli run sirf APPROVED dekhti
hai — IG kabhi retry nahi hota tha. Fix: saare effective platform
success (posted/already-posted) na hon toh post APPROVED rahe;
succeeded already-posted rok se dobara nahi, failed retry hoga.
already-attempting ka duplicate-rok ledger mein hai, status se
nahi. Asal post kuch nahi.
Chalao: python3 pipeline/tests/test_cycle70_partial_posted_16dec.py"""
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


def plan_state(kind="reel", dests=("youtube", "instagram")):
    post = {"id": "p1", "channel": "snap", "platform": "",
            "destinations": list(dests),
            "status": "APPROVED", "scheduleDate": "2026-12-17",
            "scheduleTime": "19:00", "title": "Reel kahani",
            "caption": "cap #tag", "generation_kind": kind,
            "media_url": "https://example.com/a.mp4",
            "asset_sha256": cm.asset_sha(b"reel-bytes")}
    post["approval_fingerprint"] = cm.approval_sha(post)
    post["approval_records"] = {
        f"snap:{p}": {"approved": True,
                      "fingerprint": post["approval_fingerprint"]}
        for p in dests}
    return {"posts": [post], "postingFinalOk": True}


f = os.path.join(tempfile.gettempdir(), "cycle70_reel.mp4")
with open(f, "wb") as fh:
    fh.write(b"reel-bytes")

os.environ.update(POSTING_ENABLED="true", POSTING_NOT_BEFORE="2026-12-17")
TODAY = datetime.datetime(2026, 12, 17, 19, 30)
calls = []
ig_fail = [True]


def yt(*a, **k):
    calls.append("yt")
    return {"dry_run": False, "video_id": "abcdefghijk",
            "url": "https://youtu.be/abcdefghijk"}


def ig(*a, **k):
    calls.append("ig")
    if ig_fail[0]:
        return {"error": "ig fail"}
    return {"dry_run": False, "media_id": "12345678901"}


def run(st):
    return gj.posting_plans(st, local_files={"p1": f}, today=TODAY,
                            poster={"yt": yt, "ig": ig,
                                    "ig_photo": ig},
                            persist=lambda s: None)


# 1) YT posted + IG fail: partial, post APPROVED (POSTED nahi)
calls.clear(); ig_fail[0] = True
st = plan_state()
plans = run(st)
chk("run1 partial", plans[0]["status"] == "partial", plans)
chk("run1 post APPROVED raha",
    st["posts"][0]["status"] == "APPROVED", st["posts"][0])
chk("run1 dono poster chale", calls == ["yt", "ig"], calls)

# 2) agli run: sirf IG retry, YT already-posted rok, phir POSTED
calls.clear(); ig_fail[0] = False
plans = run(st)
chk("run2 sirf ig retry", calls == ["ig"], calls)
chk("run2 posted", plans[0]["status"] == "posted", plans)
chk("run2 post POSTED", st["posts"][0]["status"] == "POSTED",
    st["posts"][0])

# 3) dono success ek saath: POSTED barkarar
calls.clear(); ig_fail[0] = False
st = plan_state()
plans = run(st)
chk("dono success posted", plans[0]["status"] == "posted", plans)
chk("dono success POSTED", st["posts"][0]["status"] == "POSTED",
    st["posts"][0])

# 4) YT posted + IG already-attempting: APPROVED, IG poster zero
calls.clear(); ig_fail[0] = False
st = plan_state()
st["postingLedger"] = [{"post_id": "p1", "platform": "instagram",
                        "status": "attempting"}]
plans = run(st)
chk("attempting mix partial", plans[0]["status"] == "partial", plans)
chk("attempting mix APPROVED",
    st["posts"][0]["status"] == "APPROVED", st["posts"][0])
chk("attempting ig poster zero", calls == ["yt"], calls)
calls.clear()
plans = run(st)
chk("attempting agli run bhi poster zero", calls == [], calls)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
