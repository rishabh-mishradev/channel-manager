"""Cycle80 apply (16 Dec 2026): youtube_privacy/privacy/visibility
teeno approval fingerprint formula mein nahi the — private approve
karke public karne par fingerprint same rehta tha, approval valid,
_resolve_yt_privacy public de deta tha.
Fix: teeno field channel_manifest._APPROVAL_FIELDS,
approval_core.FIELDS_FOR_FINGERPRINT aur app.js approvalFingerprint
(deploy twin) teeno mein, kind ke baad ek kram se. Purane approval
stale (fail-closed). Asal post kuch nahi.
Chalao: python3 pipeline/tests/test_cycle80_privacy_fingerprint_16dec.py"""
import datetime
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import approval_core as ac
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
            "kind": "reel", "youtube_privacy": "private",
            "media_url": "https://example.com/a.mp4",
            "asset_sha256": cm.asset_sha(b"video-bytes")}
    post["approval_fingerprint"] = cm.approval_sha(post)
    post["approval_records"] = {
        f"snap:{p}": {"approved": True,
                      "fingerprint": post["approval_fingerprint"]}
        for p in dests}
    return post


f = os.path.join(tempfile.gettempdir(), "cycle80_video.mp4")
with open(f, "wb") as fh:
    fh.write(b"video-bytes")

os.environ.update(POSTING_ENABLED="true", POSTING_NOT_BEFORE="2026-12-17")
TODAY = datetime.datetime(2026, 12, 17, 19, 30)
calls = []
yt_kwargs = []


def yt(*a, **k):
    calls.append("yt")
    yt_kwargs.append(k)
    return {"dry_run": False, "video_id": "abcdefghijk",
            "url": "https://youtu.be/abcdefghijk"}


def ig(*a, **k):
    calls.append("ig")
    return {"dry_run": False, "media_id": "12345678901"}


def run(st):
    return gj.posting_plans(st, local_files={"p1": f}, today=TODAY,
                            poster={"yt": yt, "ig": ig, "ig_photo": ig},
                            persist=lambda s: None)


def state(post):
    return {"posts": [post], "postingFinalOk": True,
            "postingLedger": []}


# 1) teeno formula ki field list ek jaisi (kram samet)
chk("python dono list barabar",
    list(cm._APPROVAL_FIELDS) == list(ac.FIELDS_FOR_FINGERPRINT))
chk("privacy teeno field list ke ant mein kram se",
    list(cm._APPROVAL_FIELDS[-4:-1])
    == ["youtube_privacy", "privacy", "visibility"])
root = os.path.join(os.path.dirname(__file__), "..", "..")
for rel in ("app.js", os.path.join("deploy", "app.js")):
    src = open(os.path.join(root, rel), encoding="utf-8").read()
    chk(f"{rel} mein privacy fields kram se",
        "p.kind,p.youtube_privacy,p.privacy,p.visibility,"
        "p.thumbnail_path,_fpUrl(resolved.video)" in src)

# 2) har fallback field tamper par dono python fingerprint badle
post = valid_post()
base_cm, base_ac = cm.approval_sha(post), ac.approval_fingerprint(post)
for mut in ({"youtube_privacy": "public"},
            {"youtube_privacy": "", "privacy": "public"},
            {"youtube_privacy": None, "visibility": "public"},
            {"youtube_privacy": "unlisted"},
            {"privacy": "public"},
            {"visibility": "public"}):
    tampered = dict(post, **mut)
    chk(f"tamper {mut} cm fp badla",
        cm.approval_sha(tampered) != base_cm)
    chk(f"tamper {mut} ac fp badla",
        ac.approval_fingerprint(tampered) != base_ac)

# 3) approved private -> public: posting blocked, poster zero
calls.clear()
post = valid_post()
post["youtube_privacy"] = "public"
plans = run(state(post))
chk("privacy tamper posting blocked",
    len(plans) == 1 and plans[0]["status"] == "blocked"
    and calls == [] and post["status"] == "APPROVED", plans)

# 4) bina tamper private barkarar — poster ko privacy=private
calls.clear()
yt_kwargs.clear()
plans = run(state(valid_post()))
chk("private approval barkarar POSTED",
    plans[0]["status"] == "posted" and calls == ["yt", "ig"], plans)
chk("poster ko privacy private gaya",
    yt_kwargs and yt_kwargs[0].get("privacy") == "private",
    yt_kwargs)

# 5) privacy field absent, approval usi state par — barkarar
calls.clear()
yt_kwargs.clear()
post = valid_post()
del post["youtube_privacy"]
post["approval_fingerprint"] = cm.approval_sha(post)
for rec in post["approval_records"].values():
    rec["fingerprint"] = post["approval_fingerprint"]
plans = run(state(post))
chk("privacy absent approval barkarar",
    plans[0]["status"] == "posted" and calls == ["yt", "ig"], plans)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
