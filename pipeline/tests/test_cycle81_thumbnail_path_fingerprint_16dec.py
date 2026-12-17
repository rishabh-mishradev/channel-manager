"""Cycle81 apply (16 Dec 2026): thumbnail_path poster ko jata hai
(generation_jobs _thumb fallback -> posting custom thumbnail upload)
par approval fingerprint ke teeno formula mein nahi tha — approve
hua thumbnail dusri file se badalne par fingerprint same, approval
valid rehta tha.
Fix: "thumbnail_path" channel_manifest._APPROVAL_FIELDS,
approval_core.FIELDS_FOR_FINGERPRINT aur app.js approvalFingerprint
(deploy twin) teeno mein, privacy fields ke baad ek kram se.
Purane approval stale (fail-closed). Asal post kuch nahi.
Chalao: python3 pipeline/tests/test_cycle81_thumbnail_path_fingerprint_16dec.py"""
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


thumb_a = os.path.join(tempfile.gettempdir(), "cycle81_thumbA.jpg")
thumb_b = os.path.join(tempfile.gettempdir(), "cycle81_thumbB.jpg")
for path, data in ((thumb_a, b"thumb-a"), (thumb_b, b"thumb-b")):
    with open(path, "wb") as fh:
        fh.write(data)


def valid_post(pid="p1", sched="2026-12-17"):
    dests = ("youtube", "instagram")
    post = {"id": pid, "channel": "snap", "platform": "",
            "destinations": list(dests),
            "status": "APPROVED", "scheduleDate": sched,
            "scheduleTime": "19:00", "title": "Reel kahani",
            "caption": "cap #tag", "generation_kind": "reel",
            "kind": "reel", "youtube_privacy": "private",
            "thumbnail_path": thumb_a,
            "media_url": "https://example.com/a.mp4",
            "asset_sha256": cm.asset_sha(b"video-bytes")}
    post["approval_fingerprint"] = cm.approval_sha(post)
    post["approval_records"] = {
        f"snap:{p}": {"approved": True,
                      "fingerprint": post["approval_fingerprint"]}
        for p in dests}
    return post


f = os.path.join(tempfile.gettempdir(), "cycle81_video.mp4")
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


# 1) teeno formula ki field list ek jaisi, thumbnail_path ant mein
chk("python dono list barabar",
    list(cm._APPROVAL_FIELDS) == list(ac.FIELDS_FOR_FINGERPRINT))
chk("thumbnail_path list ke ant mein",
    cm._APPROVAL_FIELDS[-1] == "thumbnail_path")
root = os.path.join(os.path.dirname(__file__), "..", "..")
for rel in ("app.js", os.path.join("deploy", "app.js")):
    src = open(os.path.join(root, rel), encoding="utf-8").read()
    chk(f"{rel} mein thumbnail_path kram se",
        "p.visibility,p.thumbnail_path,_fpUrl(resolved.video)" in src)
chk("app.js deploy twin identical",
    open(os.path.join(root, "app.js"), encoding="utf-8").read()
    == open(os.path.join(root, "deploy", "app.js"), encoding="utf-8").read())

# 2) thumbnail_path tamper par dono python fingerprint badle
post = valid_post()
base_cm, base_ac = cm.approval_sha(post), ac.approval_fingerprint(post)
for mut in ({"thumbnail_path": thumb_b},
            {"thumbnail_path": ""},
            {"thumbnail_path": None}):
    tampered = dict(post, **mut)
    chk(f"tamper {mut} cm fp badla",
        cm.approval_sha(tampered) != base_cm)
    chk(f"tamper {mut} ac fp badla",
        ac.approval_fingerprint(tampered) != base_ac)

# 3) approved thumbA -> thumbB: posting blocked, poster zero
calls.clear()
post = valid_post()
post["thumbnail_path"] = thumb_b
plans = run(state(post))
chk("thumbnail tamper posting blocked",
    len(plans) == 1 and plans[0]["status"] == "blocked"
    and calls == [] and post["status"] == "APPROVED", plans)

# 4) bina tamper barkarar — poster ko wahi thumbnail_path gaya
calls.clear()
yt_kwargs.clear()
plans = run(state(valid_post()))
chk("thumbnail approval barkarar POSTED",
    plans[0]["status"] == "posted" and calls == ["yt", "ig"], plans)
chk("poster ko approved thumbnail_path gaya",
    yt_kwargs and yt_kwargs[0].get("thumbnail_path") == thumb_a,
    yt_kwargs)

# 5) thumbnail_path absent, approval usi state par — barkarar
calls.clear()
yt_kwargs.clear()
post = valid_post()
del post["thumbnail_path"]
post["approval_fingerprint"] = cm.approval_sha(post)
for rec in post["approval_records"].values():
    rec["fingerprint"] = post["approval_fingerprint"]
plans = run(state(post))
chk("thumbnail absent approval barkarar",
    plans[0]["status"] == "posted" and calls == ["yt", "ig"], plans)
chk("poster ko thumbnail None gaya",
    yt_kwargs and yt_kwargs[0].get("thumbnail_path") is None,
    yt_kwargs)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
