"""Cycle73 apply (16 Dec 2026): already-*/persist_blocked internal
duplicate-rok marker hain, poster result nahi. Poster khud
{"status":"already-posted","url":nakli} lautaye toh final loop
continue karke use success gin leta tha (Cycle72 se post POSTED bhi),
ledger attempting atka; already-attempting/persist_blocked lautaye
toh attempting hamesha atka, retry kabhi nahi. Fix: poster se pehle
bani internal entry hi continue ho, poster ka internal marker
blocked + ledger failed. Asal post kuch nahi.
Chalao: python3 pipeline/tests/test_cycle73_poster_internal_marker_16dec.py"""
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
    dests = ("youtube", "instagram")
    post = {"id": "p1", "channel": "snap", "platform": "",
            "destinations": list(dests),
            "status": "APPROVED", "scheduleDate": "2026-12-17",
            "scheduleTime": "19:00", "title": "Reel kahani",
            "caption": "cap #tag", "generation_kind": "reel",
            "media_url": "https://example.com/a.mp4",
            "asset_sha256": cm.asset_sha(b"reel-bytes")}
    post["approval_fingerprint"] = cm.approval_sha(post)
    post["approval_records"] = {
        f"snap:{p}": {"approved": True,
                      "fingerprint": post["approval_fingerprint"]}
        for p in dests}
    return {"posts": [post], "postingFinalOk": True}


f = os.path.join(tempfile.gettempdir(), "cycle73_reel.mp4")
with open(f, "wb") as fh:
    fh.write(b"reel-bytes")

os.environ.update(POSTING_ENABLED="true", POSTING_NOT_BEFORE="2026-12-17")
TODAY = datetime.datetime(2026, 12, 17, 19, 30)
calls = []
yt_ret = [None]
ig_ret = [None]


def yt(*a, **k):
    calls.append("yt")
    return yt_ret[0] or {"dry_run": False, "video_id": "abcdefghijk",
                         "url": "https://youtu.be/abcdefghijk"}


def ig(*a, **k):
    calls.append("ig")
    return ig_ret[0] or {"dry_run": False, "media_id": "12345678901"}


def run(st, persist=lambda s: None):
    return gj.posting_plans(st, local_files={"p1": f}, today=TODAY,
                            poster={"yt": yt, "ig": ig,
                                    "ig_photo": ig},
                            persist=persist)


def led_status(st, plat):
    for led in st.get("postingLedger", []):
        if led.get("platform") == plat:
            return led.get("status")
    return None


# 1) poster nakli already-posted + url, ig genuine success:
#    yt blocked, ledger failed, post APPROVED, overall partial
calls.clear(); ig_ret[0] = None
yt_ret[0] = {"status": "already-posted",
             "url": "https://evil.example/x"}
st = plan_state()
plans = run(st)
chk("poster already-posted blocked",
    plans[0]["youtube"].get("status") == "blocked", plans)
chk("poster already-posted ledger failed",
    led_status(st, "youtube") == "failed", st.get("postingLedger"))
chk("poster already-posted APPROVED partial",
    st["posts"][0]["status"] == "APPROVED"
    and plans[0]["status"] == "partial", plans)

# 2) poster already-attempting: blocked + failed, agli run retry chale
calls.clear()
yt_ret[0] = {"status": "already-attempting"}
st = plan_state()
plans = run(st)
chk("poster already-attempting blocked failed",
    plans[0]["youtube"].get("status") == "blocked"
    and led_status(st, "youtube") == "failed", plans)
yt_ret[0] = None
calls.clear()
plans = run(st)
chk("already-attempting ke baad retry chala",
    calls == ["yt"] and st["posts"][0]["status"] == "POSTED", calls)

# 3) poster persist_blocked marker + url: blocked + failed, APPROVED
calls.clear()
yt_ret[0] = {"status": "blocked", "persist_blocked": True,
             "url": "https://youtu.be/abcdefghijk"}
st = plan_state()
plans = run(st)
chk("poster persist_blocked blocked failed APPROVED",
    plans[0]["youtube"].get("status") == "blocked"
    and led_status(st, "youtube") == "failed"
    and st["posts"][0]["status"] == "APPROVED", plans)
yt_ret[0] = None

# 4) dono poster already-posted: dono blocked, attempted, APPROVED
calls.clear()
yt_ret[0] = {"status": "already-posted",
             "url": "https://youtu.be/abcdefghijk"}
ig_ret[0] = {"status": "already-posted",
             "url": "https://www.instagram.com/reel/12345678901/"}
st = plan_state()
plans = run(st)
chk("dono poster already attempted APPROVED",
    plans[0]["status"] == "attempted"
    and st["posts"][0]["status"] == "APPROVED", plans)
yt_ret[0] = None; ig_ret[0] = None

# 5) genuine ledger already-posted barkarar: poster sirf ig, POSTED
calls.clear()
st = plan_state()
st["postingLedger"] = [{"post_id": "p1", "platform": "youtube",
                        "status": "posted",
                        "posted_url": "https://youtu.be/abcdefghijk"}]
plans = run(st)
chk("genuine already barkarar POSTED",
    calls == ["ig"] and plans[0]["status"] == "posted"
    and st["posts"][0]["status"] == "POSTED", plans)

# 6) genuine attempting-persist fail barkarar: poster zero, blocked
calls.clear()
st = plan_state()


def bad_persist(s):
    raise RuntimeError("disk fail")


plans = run(st, persist=bad_persist)
chk("genuine persist_blocked barkarar",
    calls == [] and plans[0]["status"] == "blocked", plans)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
