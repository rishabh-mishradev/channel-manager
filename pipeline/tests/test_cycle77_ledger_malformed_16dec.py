"""Cycle77 apply (16 Dec 2026): postingLedger list na ho (corrupt
state) toh _ledger use chup-chaap [] se badal deta tha, duplicate
rok gayab — pehle post hua content dobara post ho sakta tha.
Fix: ledger maujood par galat (non-list/None/non-dict entry) =
fail-closed blocked; absent ledger aur sahi list barkarar,
future post skip barkarar. Asal post kuch nahi.
Chalao: python3 pipeline/tests/test_cycle77_ledger_malformed_16dec.py"""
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


def valid_post(pid="p1", sched="2026-12-17"):
    dests = ("youtube", "instagram")
    post = {"id": pid, "channel": "snap", "platform": "",
            "destinations": list(dests),
            "status": "APPROVED", "scheduleDate": sched,
            "scheduleTime": "19:00", "title": "Reel kahani",
            "caption": "cap #tag", "generation_kind": "reel",
            "media_url": "https://example.com/a.mp4",
            "asset_sha256": cm.asset_sha(b"reel-bytes")}
    post["approval_fingerprint"] = cm.approval_sha(post)
    post["approval_records"] = {
        f"snap:{p}": {"approved": True,
                      "fingerprint": post["approval_fingerprint"]}
        for p in dests}
    return post


f = os.path.join(tempfile.gettempdir(), "cycle77_reel.mp4")
with open(f, "wb") as fh:
    fh.write(b"reel-bytes")

os.environ.update(POSTING_ENABLED="true", POSTING_NOT_BEFORE="2026-12-17")
TODAY = datetime.datetime(2026, 12, 17, 19, 30)
calls = []


def yt(*a, **k):
    calls.append("yt")
    return {"dry_run": False, "video_id": "abcdefghijk",
            "url": "https://youtu.be/abcdefghijk"}


def ig(*a, **k):
    calls.append("ig")
    return {"dry_run": False, "media_id": "12345678901"}


def run(st):
    return gj.posting_plans(st, local_files={"p1": f}, today=TODAY,
                            poster={"yt": yt, "ig": ig, "ig_photo": ig},
                            persist=lambda s: None)


# 1) galat ledger ke saare roop blocked, poster zero, ledger reset nahi
for bad in ("str", 123, None, {"x": 1}, ["garbage"], [123],
            [{"post_id": "p1", "platform": "youtube",
              "status": "failed"}, "garbage"]):
    calls.clear()
    st = {"posts": [valid_post()], "postingFinalOk": True,
          "postingLedger": bad}
    plans = run(st)
    chk(f"galat ledger {bad!r:.40} blocked",
        len(plans) == 1 and plans[0]["status"] == "blocked"
        and "postingLedger" in plans[0]["error"]
        and calls == []
        and st["posts"][0]["status"] == "APPROVED"
        and st["postingLedger"] is bad, plans)

# 2) ledger absent (nayi state) barkarar — POSTED
calls.clear()
st = {"posts": [valid_post()], "postingFinalOk": True}
plans = run(st)
chk("ledger absent barkarar POSTED",
    plans[0]["status"] == "posted" and calls == ["yt", "ig"], plans)

# 3) sahi khaali list barkarar — POSTED
calls.clear()
st = {"posts": [valid_post()], "postingFinalOk": True,
      "postingLedger": []}
plans = run(st)
chk("sahi khaali ledger barkarar POSTED",
    plans[0]["status"] == "posted" and calls == ["yt", "ig"], plans)

# 4) future post + galat ledger: future skip barkarar (koi plan nahi)
calls.clear()
st = {"posts": [valid_post(sched="2026-12-20")],
      "postingFinalOk": True, "postingLedger": "str"}
plans = run(st)
chk("future post skip barkarar",
    plans == [] and calls == [], plans)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
