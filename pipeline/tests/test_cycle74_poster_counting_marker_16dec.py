"""Cycle74 apply (16 Dec 2026): publish_blocked/recheck_blocked/
pre_poster_blocked internal poster-zero counting marker hain,
poster result nahi. Poster khud woh marker lautaye toh counting
all-marker branch overall "blocked" bol deti thi — success+marker
par post POSTED/ledger posted hote hue bhi blocked, blocked+marker
par poster chalte hue bhi poster-zero ka jhooth. Fix: poster return
se sirf ye teen counting marker hatao (copy par), baaki result
waisa hi final loop mein jaye; genuine internal marker barkarar.
Asal post kuch nahi.
Chalao: python3 pipeline/tests/test_cycle74_poster_counting_marker_16dec.py"""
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

# 1) dono poster success + counting marker: POSTED + overall posted
#    (marker poster ka nahi, internal poster-zero sanket hai)
calls.clear()
yt_ret[0] = {"dry_run": False, "video_id": "abcdefghijk",
             "url": "https://youtu.be/abcdefghijk",
             "pre_poster_blocked": True}
ig_ret[0] = {"dry_run": False, "media_id": "12345678901",
             "publish_blocked": True}
st = plan_state()
plans = run(st)
chk("success+marker overall posted",
    plans[0]["status"] == "posted"
    and st["posts"][0]["status"] == "POSTED", plans)
chk("success+marker marker hata",
    not plans[0]["youtube"].get("pre_poster_blocked")
    and not plans[0]["instagram"].get("publish_blocked"), plans)
chk("success+marker ledger posted",
    led_status(st, "youtube") == "posted"
    and led_status(st, "instagram") == "posted",
    st.get("postingLedger"))

# 2) dono poster blocked + counting marker: poster chala tha,
#    overall attempted (blocked = poster-zero jhooth nahi), retry
calls.clear()
yt_ret[0] = {"status": "blocked", "recheck_blocked": True,
             "error": "yt fail"}
ig_ret[0] = {"status": "blocked", "pre_poster_blocked": True,
             "error": "ig fail"}
st = plan_state()
plans = run(st)
chk("blocked+marker overall attempted",
    calls == ["yt", "ig"] and plans[0]["status"] == "attempted",
    plans)
chk("blocked+marker ledger failed APPROVED",
    led_status(st, "youtube") == "failed"
    and led_status(st, "instagram") == "failed"
    and st["posts"][0]["status"] == "APPROVED", plans)
yt_ret[0] = None; ig_ret[0] = None
calls.clear()
plans = run(st)
chk("blocked+marker ke baad retry POSTED",
    calls == ["yt", "ig"] and plans[0]["status"] == "posted"
    and st["posts"][0]["status"] == "POSTED", calls)

# 3) genuine pre-poster blocked barkarar: poster callable nahi
#    -> poster zero, overall blocked, marker entry mein rahe
calls.clear()
st = plan_state()
plans = gj.posting_plans(st, local_files={"p1": f}, today=TODAY,
                         poster={"yt": "x", "ig": "x"},
                         persist=lambda s: None)
chk("genuine pre_poster_blocked barkarar",
    calls == [] and plans[0]["status"] == "blocked"
    and plans[0]["youtube"].get("pre_poster_blocked")
    and plans[0]["instagram"].get("pre_poster_blocked"), plans)

# 4) genuine success bina marker barkarar
calls.clear(); yt_ret[0] = None; ig_ret[0] = None
st = plan_state()
plans = run(st)
chk("genuine success barkarar",
    plans[0]["status"] == "posted"
    and st["posts"][0]["status"] == "POSTED", plans)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
