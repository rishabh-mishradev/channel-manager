"""Cycle79 apply (16 Dec 2026): generation_kind/kind teeno approval
fingerprint formula mein nahi the — approved photo_post ka kind
str->str "reel" karne par fingerprint same rehta tha, approval valid,
photo YouTube par bhi post ho sakta tha (photo sirf IG).
Fix: "generation_kind","kind" channel_manifest._APPROVAL_FIELDS,
approval_core.FIELDS_FOR_FINGERPRINT aur app.js approvalFingerprint
(deploy twin) teeno mein. Purane approval stale (fail-closed).
Asal post kuch nahi.
Chalao: python3 pipeline/tests/test_cycle79_kind_fingerprint_16dec.py"""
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
            "scheduleTime": "19:00", "title": "Photo kahani",
            "caption": "cap #tag", "generation_kind": "photo_post",
            "kind": "photo_post",
            "media_url": "https://example.com/a.jpg",
            "asset_sha256": cm.asset_sha(b"photo-bytes")}
    post["approval_fingerprint"] = cm.approval_sha(post)
    post["approval_records"] = {
        f"snap:{p}": {"approved": True,
                      "fingerprint": post["approval_fingerprint"]}
        for p in dests}
    return post


f = os.path.join(tempfile.gettempdir(), "cycle79_photo.jpg")
with open(f, "wb") as fh:
    fh.write(b"photo-bytes")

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


def state(post):
    return {"posts": [post], "postingFinalOk": True,
            "postingLedger": []}


# 1) teeno formula ki field list ek jaisi (kram samet)
chk("python dono list barabar",
    list(cm._APPROVAL_FIELDS) == list(ac.FIELDS_FOR_FINGERPRINT))
root = os.path.join(os.path.dirname(__file__), "..", "..")
for rel in ("app.js", os.path.join("deploy", "app.js")):
    src = open(os.path.join(root, rel), encoding="utf-8").read()
    chk(f"{rel} mein kind fields kram se",
        # Cycle80: kind ke baad privacy teeno field aaye, kram wahi.
        "p.format,p.generation_kind,p.reel_kind,p.kind,p.youtube_privacy,"
        "p.privacy,p.visibility,p.thumbnail_path,_fpUrl(resolved.video)" in src)

# 2) kind tamper par dono python fingerprint badle
post = valid_post()
base_cm, base_ac = cm.approval_sha(post), ac.approval_fingerprint(post)
for mut in ({"generation_kind": "reel", "kind": "reel"},
            {"generation_kind": "reel"},
            {"kind": "reel"}):
    tampered = dict(post, **mut)
    chk(f"tamper {mut} cm fp badla",
        cm.approval_sha(tampered) != base_cm)
    chk(f"tamper {mut} ac fp badla",
        ac.approval_fingerprint(tampered) != base_ac)

# 3) approved photo_post kind->reel: posting blocked, poster zero
calls.clear()
post = valid_post()
post.update({"generation_kind": "reel", "kind": "reel"})
plans = run(state(post))
chk("kind tamper posting blocked",
    len(plans) == 1 and plans[0]["status"] == "blocked"
    and calls == [] and post["status"] == "APPROVED", plans)

# 4) bina tamper photo_post barkarar — sirf IG
calls.clear()
plans = run(state(valid_post()))
chk("photo_post sirf IG POSTED",
    plans[0]["status"] == "posted" and calls == ["ig"], plans)

# 5) kind absent dono, approval usi state par — barkarar dono platform
calls.clear()
post = valid_post()
del post["generation_kind"], post["kind"]
post["approval_fingerprint"] = cm.approval_sha(post)
for rec in post["approval_records"].values():
    rec["fingerprint"] = post["approval_fingerprint"]
plans = run(state(post))
chk("kind absent approval barkarar",
    plans[0]["status"] == "posted" and calls == ["yt", "ig"], plans)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
