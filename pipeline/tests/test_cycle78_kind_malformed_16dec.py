"""Cycle78 apply (16 Dec 2026): generation_kind ["photo_post"]
(list, malformed state) ho toh _is_photo False ho jata tha aur
photo_post YouTube par bhi post ho jata tha (photo sirf IG).
generation_kind/kind alag-alag hon toh bhi pehchan pakki nahi.
Fix: maujood kind field str ho aur dono normalized barabar hon,
warna fail-closed blocked; absent/khaali/sirf-ek barkarar.
Asal post kuch nahi.
Chalao: python3 pipeline/tests/test_cycle78_kind_malformed_16dec.py"""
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
            "scheduleTime": "19:00", "title": "Photo kahani",
            "caption": "cap #tag", "generation_kind": "photo_post",
            "media_url": "https://example.com/a.jpg",
            "asset_sha256": cm.asset_sha(b"photo-bytes")}
    post["approval_fingerprint"] = cm.approval_sha(post)
    post["approval_records"] = {
        f"snap:{p}": {"approved": True,
                      "fingerprint": post["approval_fingerprint"]}
        for p in dests}
    return post


def reapprove(post):
    # Cycle79: kind fingerprint mein hai — kind-shape case approval
    # usi exact state par diya gaya mana jayega.
    post["approval_fingerprint"] = cm.approval_sha(post)
    for rec in post["approval_records"].values():
        rec["fingerprint"] = post["approval_fingerprint"]
    return post


f = os.path.join(tempfile.gettempdir(), "cycle78_photo.jpg")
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


# 1) malformed/alag kind ke saare roop blocked, poster zero
for mut in ({"generation_kind": ["photo_post"]},
            {"generation_kind": {"k": "photo_post"}},
            {"generation_kind": 123},
            {"generation_kind": "photo_post", "kind": "reel"},
            {"generation_kind": "reel", "kind": "photo_post"},
            {"generation_kind": "", "kind": ["photo_post"]}):
    calls.clear()
    post = valid_post()
    post.update(mut)
    plans = run(state(post))
    chk(f"galat kind {mut!r:.50} blocked",
        len(plans) == 1 and plans[0]["status"] == "blocked"
        and "generation_kind" in plans[0]["error"]
        and calls == []
        and post["status"] == "APPROVED", plans)

# 2) photo_post as-is barkarar — sirf IG, YT nahi
calls.clear()
plans = run(state(valid_post()))
chk("photo_post sirf IG POSTED",
    plans[0]["status"] == "posted" and calls == ["ig"], plans)

# 3) sirf kind=photo_post (generation_kind absent) barkarar
calls.clear()
post = valid_post()
del post["generation_kind"]
post["kind"] = "photo_post"
plans = run(state(reapprove(post)))
chk("sirf kind photo_post sirf IG",
    plans[0]["status"] == "posted" and calls == ["ig"], plans)

# 4) dono barabar (case/space variant) barkarar
calls.clear()
post = valid_post()
post["generation_kind"] = " Photo_Post "
post["kind"] = "photo_post"
plans = run(state(reapprove(post)))
chk("dono kind barabar barkarar",
    plans[0]["status"] == "posted" and calls == ["ig"], plans)

# 5) kind absent dono (purana reel default) barkarar — dono platform
calls.clear()
post = valid_post()
del post["generation_kind"]
plans = run(state(reapprove(post)))
chk("kind absent reel default dono",
    plans[0]["status"] == "posted" and calls == ["yt", "ig"], plans)

# 6) future post + galat kind: future skip barkarar
calls.clear()
post = valid_post(sched="2026-12-20")
post["generation_kind"] = ["photo_post"]
plans = run(state(post))
chk("future post skip barkarar", plans == [] and calls == [], plans)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
