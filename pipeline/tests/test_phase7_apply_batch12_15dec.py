#!/usr/bin/env python3
"""Batch 12 Phase 7 gate tests — offline, network-zero."""
import datetime, os, socket, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
socket.socket.connect = lambda *a, **k: (_ for _ in ()).throw(
    AssertionError("network call hua!"))

PASS = FAIL = 0
def check(name, cond):
    global PASS, FAIL
    if cond:
        PASS += 1; print("  ok", name)
    else:
        FAIL += 1; print("FAIL", name)

import approval_core as ac
import channel_manifest as cm
import generation_jobs as gj
import supabase_sync as ss

NOW = datetime.datetime(2026, 12, 17, 20, 0, tzinfo=ac.IST)
ENV = {"POSTING_ENABLED": "true"}

def mkpost(records=True):
    post = {"id": "p1", "channel": "snap", "platform": "",
            "destinations": ["youtube", "instagram"], "status": "APPROVED",
            "title": "T", "caption": "c #x", "description": "d",
            "scheduleDate": "2026-12-17", "scheduleTime": "19:00",
            "media_url": "https://cdn.example/reel.mp4",
            "asset_sha256": "a" * 64}
    fp = ac.approval_fingerprint(post)
    post["approval_fingerprint"] = fp
    if records:
        post["approval_records"] = {
            "snap:youtube": {"approved": True, "fingerprint": fp},
            "snap:instagram": {"approved": True, "fingerprint": fp}}
    return post

# 1 fingerprint twin cm se milta hai, status badalne se nahi badalta
p = mkpost()
check("fingerprint cm twin", ac.approval_fingerprint(p) == cm.approval_sha(p))
p2 = dict(p, status="READY")
check("status se fingerprint nahi badalta",
      ac.approval_fingerprint(p2) == ac.approval_fingerprint(p))

# 2 sab taale khule + per-destination haan = allowed.
# 24 Dec C36 sach: dry_run tabhi False jab sab gate asal khule
# hon (allowed); band haal mein dry_run True rehta hai — purana
# test all-ok par bhi dry_run True maangta tha, woh jhooth tha.
st = {"posts": [p], "postingFinalOk": True, "postingLedger": []}
d = ac.publish_decision(p, {"channel": "snap", "platform": "youtube"},
                        st, ENV, now=NOW)
check("all-ok allowed dry_run False", d["allowed"] and d["dry_run"] is False)
d_band = ac.publish_decision(
    p, {"channel": "snap", "platform": "youtube"},
    {"posts": [p], "postingFinalOk": False, "postingLedger": []},
    ENV, now=NOW)
check("taala band dry_run True + allowed False",
      not d_band["allowed"] and d_band["dry_run"] is True)

# 3 dusre destination ki haan nahi chalti
p3 = mkpost(); del p3["approval_records"]["snap:instagram"]
st3 = {"posts": [p3], "postingFinalOk": True, "postingLedger": []}
check("per-destination isolation",
      not ac.publish_decision(p3, {"channel": "snap",
                              "platform": "instagram"}, st3, ENV,
                              now=NOW)["allowed"]
      and ac.publish_decision(p3, {"channel": "snap",
                              "platform": "youtube"}, st3, ENV,
                              now=NOW)["allowed"])

# 4 stale approval, purani ek fingerprint se record nahi banta
p4 = mkpost(records=False)
st4 = {"posts": [p4], "postingFinalOk": True, "postingLedger": []}
check("purana APPROVED bina record band",
      not ac.publish_decision(p4, {"channel": "snap",
                              "platform": "youtube"}, st4, ENV,
                              now=NOW)["allowed"])
p4["approval_records"] = {"snap:youtube": {
    "approved": True, "fingerprint": "sha256-" + "b" * 64}}
check("stale approval band",
      not ac.publish_decision(p4, {"channel": "snap",
                              "platform": "youtube"}, st4, ENV,
                              now=NOW)["allowed"])

# 5 taale: 16 Dec, finalOk=1, POSTING_ENABLED band, kill switch
check("16 Dec band", not ac.publish_decision(
    p, {"channel": "snap", "platform": "youtube"}, st, ENV,
    now=datetime.datetime(2026, 12, 16, 20, 0, tzinfo=ac.IST))["allowed"])
check("postingFinalOk=1 band", not ac.publish_decision(
    p, {"channel": "snap", "platform": "youtube"},
    {"posts": [p], "postingFinalOk": 1}, ENV, now=NOW)["allowed"])
check("POSTING_ENABLED band", not ac.publish_decision(
    p, {"channel": "snap", "platform": "youtube"}, st,
    {"POSTING_ENABLED": "false"}, now=NOW)["allowed"])
check("kill switch band", not ac.publish_decision(
    p, {"channel": "snap", "platform": "youtube"}, st,
    {"POSTING_ENABLED": "true", "PUBLISH_KILL_SWITCH": "on"},
    now=NOW)["allowed"])

# 6 duplicate ledger: outcome_unknown/attempting/posted band
for status in ("outcome_unknown", "attempting", "posted"):
    stx = {"posts": [p], "postingFinalOk": True,
           "postingLedger": [{"post_id": "p1", "platform": "youtube",
                              "status": status}]}
    check(f"duplicate {status} band", not ac.publish_decision(
        p, {"channel": "snap", "platform": "youtube"}, stx, ENV,
        now=NOW)["allowed"])

# 7 ledger merge rank + rebase postingFinalOk fresh + legacy note
notes = []
r = ss._rebase_state(
    {"postingLedger": [{"post_id": "p1", "platform": "youtube",
                        "status": "attempting"}], "postingFinalOk": False},
    {"postingLedger": [{"post_id": "p1", "platform": "youtube",
                        "status": "failed"}]},
    {"postingLedger": [{"post_id": "p1", "platform": "youtube",
                        "status": "outcome_unknown"}],
     "postingFinalOk": True,
     "publishLedger": {"snap:youtube:sha256-x": {}}}, notes)
check("ledger merge outcome_unknown jeeta",
      r["postingLedger"][0]["status"] == "outcome_unknown")
check("rebase finalOk fresh + publishLedger store nahi",
      r["postingFinalOk"] is True and "publishLedger" not in r
      and any("legacy" in n for n in notes))

# 8 caller wiring: gate band poster zero, persist fail poster zero
os.environ["POSTING_ENABLED"] = "true"
os.environ.pop("POSTING_NOT_BEFORE", None)
calls = {"yt": 0, "ig": 0}
def yt(*a, **k):
    calls["yt"] += 1; return {"dry_run": False, "video_id": "dQw4w9WgXcQ"}
def ig(*a, **k):
    calls["ig"] += 1; return {"dry_run": False, "media_id": "17900000000000001"}
def dl(url):
    import tempfile
    fd, path = tempfile.mkstemp(suffix=".mp4")
    os.write(fd, b"x" * 20000); os.close(fd); return path

# asal media bytes se asset sha milao taaki approval_valid pass ho
import hashlib
p5 = mkpost()
p5["asset_sha256"] = hashlib.sha256(b"x" * 20000).hexdigest()
fp5 = ac.approval_fingerprint(p5)
p5["approval_fingerprint"] = fp5
p5["approval_records"] = {"snap:youtube": {"approved": True,
                                           "fingerprint": fp5}}
st5 = {"posts": [p5], "postingFinalOk": True, "postingLedger": []}
plans = gj.posting_plans(st5, today=datetime.datetime(2026, 12, 17, 19, 30),
                         poster={"yt": yt, "ig": ig, "download": dl})
check("wiring: youtube chala instagram gate band poster zero",
      calls == {"yt": 1, "ig": 0}
      and plans[0]["instagram"]["status"] == "blocked"
      and "publish_decision" in plans[0]["instagram"]["error"])

p6 = mkpost()
p6["asset_sha256"] = hashlib.sha256(b"x" * 20000).hexdigest()
fp6 = ac.approval_fingerprint(p6)
p6["approval_fingerprint"] = fp6
p6["approval_records"] = {
    "snap:youtube": {"approved": True, "fingerprint": fp6},
    "snap:instagram": {"approved": True, "fingerprint": fp6}}
st6 = {"posts": [p6], "postingFinalOk": True, "postingLedger": []}
calls.update(yt=0, ig=0)
def bad_persist(state):
    raise RuntimeError("persist down")
plans = gj.posting_plans(st6, today=datetime.datetime(2026, 12, 17, 19, 30),
                         poster={"yt": yt, "ig": ig, "download": dl},
                         persist=bad_persist)
# Cycle69 faisla: attempting-persist fail par ledger "failed" revert
# (poster zero, duplicate risk nahi; attempting bacha toh post hamesha atka)
check("persist fail poster zero + ledger failed revert",
      calls == {"yt": 0, "ig": 0}
      and plans[0]["youtube"]["status"] == "blocked"
      and any(e["status"] == "failed"
              for e in st6["postingLedger"])
      and not any(e["status"] == "attempting"
                  for e in st6["postingLedger"]))

# 9 dry-run pehle jaisa: taale band poster zero, ledger attempting nahi
os.environ["POSTING_ENABLED"] = "false"
p7 = mkpost()
st7 = {"posts": [p7], "postingLedger": []}
calls.update(yt=0, ig=0)
plans = gj.posting_plans(
    st7, today=datetime.datetime(2026, 12, 17, 19, 30),
    poster={"yt": lambda *a, **k: {"dry_run": True},
            "ig": lambda *a, **k: {"dry_run": True}})
check("dry-run barkarar, attempting nahi",
      plans[0]["status"] == "dry-run"
      and not st7.get("postingLedger"))

# 10 app shape: approval_records/postingLedger/player/per-destination
root = os.path.join(os.path.dirname(__file__), "..", "..")
app = open(os.path.join(root, "app.js"), encoding="utf-8").read()
dep = open(os.path.join(root, "deploy", "app.js"), encoding="utf-8").read()
check("app+deploy identical", app == dep)
check("app per-destination + ledger + player onerror",
      "cleanApprovalRecords" in app and "approveDestination" in app
      and "rejectDestination" in app and "mergePostingLedger" in app
      and "postingLedger:_objs(d.postingLedger)" in app
      and app.count("data-media-error") >= 3
      and "onerror=" not in app)  # strict CSP: inline handler band

print(f"\n{PASS} pass, {FAIL} fail")
sys.exit(1 if FAIL else 0)
