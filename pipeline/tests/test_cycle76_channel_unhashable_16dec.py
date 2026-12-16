"""Cycle76 apply (16 Dec 2026): channel list/dict (malformed state)
ho toh CHANNEL_NAMES dict-membership TypeError unhashable se poora
posting_plans crash ho jata tha — baaki valid APPROVED post bhi
bina plan. Fix: non-str channel fail-closed blocked + continue,
unknown string channel silent skip barkarar, future post skip
barkarar. Asal post kuch nahi.
Chalao: python3 pipeline/tests/test_cycle76_channel_unhashable_16dec.py"""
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


def valid_post(pid="p1", channel="snap", sched="2026-12-17"):
    dests = ("youtube", "instagram")
    post = {"id": pid, "channel": channel, "platform": "",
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


f = os.path.join(tempfile.gettempdir(), "cycle76_reel.mp4")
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


# 1) list channel wala malformed pehle, valid baad mein:
#    crash nahi, malformed blocked, valid POSTED
calls.clear()
st = {"posts": [valid_post("bad", ["snap"]), valid_post()],
      "postingFinalOk": True}
plans = run(st)
chk("list channel crash nahi blocked",
    len(plans) == 2 and plans[0]["status"] == "blocked"
    and "channel" in plans[0]["error"], plans)
chk("list channel ke baad valid POSTED",
    plans[1]["status"] == "posted"
    and st["posts"][1]["status"] == "POSTED"
    and calls == ["yt", "ig"], plans)

# 2) dict/None/int/bool channel sab blocked, poster zero
for bad_ch in ({"x": 1}, None, 123, True):
    calls.clear()
    st = {"posts": [valid_post("bad", bad_ch)], "postingFinalOk": True}
    plans = run(st)
    chk(f"galat channel {bad_ch!r} blocked",
        len(plans) == 1 and plans[0]["status"] == "blocked"
        and calls == []
        and st["posts"][0]["status"] == "APPROVED", plans)

# 3) unknown string channel: purana silent skip barkarar
calls.clear()
st = {"posts": [valid_post("u1", "koi-aur")], "postingFinalOk": True}
plans = run(st)
chk("unknown string channel silent skip",
    plans == [] and calls == [], plans)

# 4) future malformed channel: future skip barkarar (koi plan nahi)
calls.clear()
st = {"posts": [valid_post("fut", ["snap"], sched="2026-12-20")],
      "postingFinalOk": True}
plans = run(st)
chk("future malformed channel skip barkarar",
    plans == [] and calls == [], plans)

# 5) genuine valid akela barkarar
calls.clear()
st = {"posts": [valid_post()], "postingFinalOk": True}
plans = run(st)
chk("genuine valid barkarar",
    plans[0]["status"] == "posted"
    and st["posts"][0]["status"] == "POSTED", plans)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
