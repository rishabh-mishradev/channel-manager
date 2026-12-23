"""Run #60 blocker: Snap legacy takkar snap-song-2026-W51 phir
— purani koshish QA_FAILED/WAITING_FOR_* + preview-only media +
thumbnail + partial song_outputs + song artifact + post
IDEA/SCRIPT/MAKING + derivative photo copy ke saath atki thi,
stale v1 use kabhi stale maanta hi nahi tha.

Stale v2: kabhi done/approval/published nahi hua toh rok nahi;
done/rendered/running/queued/generic waiting/READY/APPROVED/
POSTED, approval_pending/package_ready, published, preview-
bina media, complete verified song package, non-song
artifact, copy-na-mile — sab sakht rok. Reserve mein wahi
script wali purani queued/QA/WAITING copy blocked+superseded,
reservation chhodegi, reserve fail toh restore. Sweep dono
copy alag dekhega.
Chalao: python3 pipeline/tests/test_run60_legacy_stale_21dec.py
"""
import copy
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import novelty_integration as ni  # noqa: E402
import novelty_registry as nr  # noqa: E402

LYRICS = "abhi shok ke liye likhta hu kabhi jarurat ban jayegi"
OLD = "snap-song-2026-W51"
NEW = "snap-song-2026-W52"
NOW = "2026-12-21T06:00:00+00:00"
fails = []
checks = 0


def chk(name, cond):
    global checks
    checks += 1
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def _entry(job_id=OLD, post_id=OLD):
    cand = nr.candidate(script=LYRICS, hook="gaana", kind="reel")
    return {"channel": "snap", "kind": "reel", "job_id": job_id,
            "post_id": post_id, "script_sig": cand["script_sig"],
            "_fp": nr.strip_canon_fp(cand["_fp"])}


def _state(jobs=(), posts=(), entries=None, reservations=()):
    return {"generation_jobs": list(jobs), "posts": list(posts),
            "noveltyLedger": [_entry()] if entries is None
            else list(entries),
            "noveltyEvents": [],
            "noveltyReservations": list(reservations)}


def _gate(state):
    return nr.gate(state, "snap", script=LYRICS, hook="gaana",
                   kind="reel", self_job_id=NEW, self_post_id=NEW)


def _job(**kw):
    base = {"id": OLD, "post_id": OLD, "channel": "snap",
            "kind": "reel", "generation_kind": "song_reel",
            "reel_kind": "song", "script": LYRICS,
            "lyrics": LYRICS}
    base.update(kw)
    return base


def _post(**kw):
    base = {"id": OLD, "channel": "snap", "kind": "reel",
            "generation_kind": "song_reel", "script": LYRICS}
    base.update(kw)
    return base


ITEM = {"id": NEW, "post_id": NEW, "channel": "snap",
        "kind": "song_master", "generation_kind": "song_reel",
        "reel_kind": "song", "lyrics": LYRICS, "lines": [LYRICS],
        "script": LYRICS, "title": "gaana", "topic": "gaana"}


def _reservation(job_id):
    """Asal reserve se bani reservation ki copy, job_id badal kar."""
    clean = _state(entries=[])
    res = ni.reserve_before_generation(
        clean, dict(ITEM), "snap", job_id, NOW, ttl_seconds=21600)
    assert res.get("ok"), res
    return copy.deepcopy(clean["noveltyReservations"][-1])


# ---- stale pass: adhoori koshish rok nahi ----
# 1) Run60 asal roop ek saath: QA_FAILED (phase5-off shape) +
#    preview-only media uploaded/verified + thumbnail +
#    partial song_outputs (sirf mp3) + song artifact + post
#    SCRIPT + derivative photo copy done.
st1 = _state(
    jobs=[_job(generation_status="blocked", status="blocked",
               song_wait_status="QA_FAILED", preview_only=True,
               media_url="https://x/preview.mp4",
               thumbnail_url="https://x/thumb.jpg",
               upload_status="uploaded", remote_verified=True,
               generation_artifact="gaana.mp3",
               song_outputs={"mp3": {
                   "media_url": "https://x/gaana.mp3",
                   "upload_status": "uploaded",
                   "remote_verified": True,
                   "artifact": "gaana.mp3"}}),
          {"id": OLD + "-photo", "post_id": OLD,
           "channel": "snap", "generation_kind": "photo_post",
           "kind": "photo_post", "generation_status": "done",
           "status": "done", "media_url": "https://x/photo.jpg"}],
    posts=[_post(generation_status="blocked", status="SCRIPT",
                 song_wait_status="QA_FAILED", preview_only=True,
                 thumbnail_url="https://x/thumb.jpg")])
chk("1 QA+preview+thumb+partial+artifact+SCRIPT+derivative pass",
    _gate(st1).get("ok") is True)

for name, jobs, posts in (
    ("2 WAITING_FOR_FREE_GPU + post IDEA",
     [_job(generation_status="WAITING_FOR_FREE_GPU",
           status="WAITING_FOR_FREE_GPU")],
     [_post(status="IDEA")]),
    ("3 generic waiting + song_wait WAITING_FOR_LYRICS",
     [_job(generation_status="waiting", status="waiting",
           song_wait_status="WAITING_FOR_LYRICS")],
     [_post(status="IDEA",
            song_wait_status="WAITING_FOR_LYRICS")]),
    ("4 failed + preview-only media uploaded/verified",
     [_job(generation_status="failed", status="failed",
           preview_only=True, media_url="https://x/p.mp4",
           upload_status="uploaded", remote_verified=True)], []),
    ("5 partial song_outputs teaser+long, mp3 verify nahi",
     [_job(generation_status="blocked", status="blocked",
           song_outputs={
               "teaser": {"media_url": "https://x/t.mp4",
                          "upload_status": "uploaded",
                          "remote_verified": True},
               "long": {"media_url": "https://x/l.mp4",
                        "upload_status": "uploaded",
                        "remote_verified": True},
               "mp3": {"media_url": "https://x/g.mp3",
                       "upload_status": "failed",
                       "remote_verified": False}})], []),
    ("6 song artifact akela (kind=reel, generation song_reel)",
     [_job(generation_status="blocked", status="blocked",
           generation_artifact="snap-song-teaser.mp4")], []),
    ("7 derivative thumbnail copy done, master blocked",
     [_job(generation_status="blocked", status="blocked"),
      {"id": OLD + "-thumb", "post_id": OLD, "channel": "snap",
       "generation_kind": "thumbnail", "kind": "thumbnail",
       "generation_status": "done", "status": "done",
       "media_url": "https://x/thumb.jpg"}], []),
    ("8 post MAKING + WAITING_FOR_VOCAL_REVIEW koshish",
     [_job(generation_status="waiting", status="waiting",
           song_wait_status="WAITING_FOR_VOCAL_REVIEW")],
     [_post(status="MAKING", generation_status="waiting",
            song_wait_status="WAITING_FOR_VOCAL_REVIEW")]),
):
    chk(name + " pass",
        _gate(_state(jobs, posts)).get("ok") is True)

# Run #71: queued old-week copy park hai (kabhi chalegi nahi),
# gate par stale-skip; running ab bhi rok (case 11).
chk("26 ek copy blocked, doosri queued old-week stale-skip",
    _gate(_state(
        [_job(generation_status="blocked", status="blocked")],
        [_post(status="MAKING",
               generation_status="queued")])).get("ok") is True)
chk("12 queued old-week gate stale-skip",
    _gate(_state([_job(generation_status="queued",
                       status="queued")])).get("ok") is True)

# ---- sakht rok: stale nahi, gate block ----
_complete = {k: {"media_url": "https://x/" + k,
                 "upload_status": "uploaded",
                 "remote_verified": True}
             for k in ("teaser", "long", "mp3")}
for name, jobs, posts, entries in (
    ("9 done", [_job(generation_status="done", status="done")],
     [], None),
    ("10 rendered",
     [_job(generation_status="rendered", status="rendered")],
     [], None),
    ("11 running",
     [_job(generation_status="running", status="running")],
     [], None),
    ("13 generic waiting bina song_wait",
     [_job(generation_status="waiting", status="waiting")],
     [], None),
    ("14 post READY",
     [_job(generation_status="blocked", status="blocked")],
     [_post(status="READY", generation_status="blocked")], None),
    ("15 post APPROVED",
     [_job(generation_status="blocked", status="blocked")],
     [_post(status="APPROVED", generation_status="blocked")],
     None),
    ("16 POSTED + published_url",
     [_job(generation_status="blocked", status="blocked",
           published_url="https://youtube.example/watch")],
     [_post(status="POSTED", generation_status="blocked")], None),
    ("17 reviewable package + media + marker",
     [_job(generation_status="blocked", status="blocked",
           approval_pending=True, package_ready=True,
           remote_verified=True, media_url="https://x/v.mp4")],
     [], None),
    ("20 complete verified package preview nishan ke bawjud",
     [_job(generation_status="blocked", status="blocked",
           preview_only=True, media_url="https://x/t.mp4",
           song_outputs=_complete)], [], None),
    ("21 non-song artifact",
     [{"id": "purani-reel-1", "post_id": "purani-reel-1",
       "channel": "snap", "kind": "reel",
       "generation_kind": "reel", "script": LYRICS,
       "generation_status": "blocked", "status": "blocked",
       "generation_artifact": "reel.mp4"}], [],
     [_entry("purani-reel-1", "purani-reel-1")]),
    ("22b copy-na-mile same-hafta orphan",
     [], [], [_entry("snap-song-2026-W52-purana",
                      "snap-song-2026-W52-purana")]),
    ("23 sirf derivative copy, master gayab",
     [{"id": OLD + "-photo", "post_id": OLD, "channel": "snap",
       "generation_kind": "photo_post", "kind": "photo_post",
       "generation_status": "done", "status": "done",
       "media_url": "https://x/photo.jpg"}], [], None),
    ("25 MAKING akela bina attempt saboot", [],
     [_post(status="MAKING")], None),
):
    chk(name + " rok",
        _gate(_state(jobs, posts, entries)).get("ok") is not True)

# Run #75 niyam: purane hafte ke adhure marker/package_ready/media-bina-
# preview/khaali dict stale hain — naye hafte ka content nahi rukta.
for name, job in (
    ("approval_pending dict adhura",
     _job(generation_status="blocked", status="blocked",
          approval_pending={"job_id": OLD, "status": "pending"})),
    ("package_ready akela",
     _job(generation_status="blocked", status="blocked",
          package_ready=True)),
    ("preview-bina media",
     _job(generation_status="blocked", status="blocked",
          media_url="https://x/v.mp4")),
    ("approval_pending khaali dict",
     _job(generation_status="blocked", status="blocked",
          approval_pending={})),
):
    chk("17b old-week adhura skip: " + name,
        _gate(_state([job], [], None)).get("ok") is True)

# ---- reserve supersede ----
def _reserve(state):
    return ni.reserve_before_generation(
        state, dict(ITEM), "snap", NEW, NOW, ttl_seconds=21600)


# 27) Queued purani copy + active reservation: supersede hokar
#     reserve pass, dono copy blocked+superseded, purani
#     reservation RELEASED.
st = _state(
    jobs=[_job(generation_status="queued", status="queued")],
    posts=[_post(status="MAKING", generation_status="queued")],
    reservations=[_reservation(OLD)])
res = _reserve(st)
chk("27a queued supersede reserve pass",
    res.get("ok") is True and OLD in (res.get("superseded") or []))
chk("27b dono copy blocked+superseded",
    st["generation_jobs"][0].get("generation_status") == "blocked"
    and st["generation_jobs"][0].get("superseded") is True
    and st["posts"][0].get("generation_status") == "blocked"
    and st["posts"][0].get("superseded") is True
    and st["posts"][0].get("status") == "MAKING")
chk("27c purani reservation chhooti, nayi bani",
    st["noveltyReservations"][0].get("status") == "RELEASED"
    and any(r.get("job_id") == NEW
            and r.get("status") == "RESERVED"
            for r in st["noveltyReservations"]))

# 28) QA_FAILED purani copy reservation takraav par supersede.
st = _state(
    jobs=[_job(generation_status="blocked", status="blocked",
               song_wait_status="QA_FAILED", preview_only=True,
               media_url="https://x/preview.mp4")],
    posts=[_post(status="SCRIPT", generation_status="blocked",
                 song_wait_status="QA_FAILED")],
    reservations=[_reservation(OLD)])
res = _reserve(st)
chk("28 QA supersede reserve pass",
    res.get("ok") is True
    and st["generation_jobs"][0].get("superseded") is True
    and st["noveltyReservations"][0].get("status") == "RELEASED")

# 29) WAITING_FOR purani copy supersede.
st = _state(
    jobs=[_job(generation_status="WAITING_FOR_FREE_GPU",
               status="WAITING_FOR_FREE_GPU")],
    posts=[_post(status="IDEA")],
    reservations=[_reservation(OLD)])
res = _reserve(st)
chk("29 WAITING_FOR supersede reserve pass",
    res.get("ok") is True
    and st["generation_jobs"][0].get("superseded") is True)

# 30) Queued par approval_pending: supersede kabhi nahi, reserve
#     fail, purani copy jyon ki tyon.
st = _state(
    jobs=[_job(generation_status="queued", status="queued",
               approval_pending={"job_id": OLD,
                                 "status": "pending"})],
    posts=[_post(status="READY", generation_status="queued")],
    reservations=[_reservation(OLD)])
res = _reserve(st)
chk("30 approval wali queued supersede nahi",
    res.get("ok") is not True
    and st["generation_jobs"][0].get("generation_status")
    == "queued"
    and not st["generation_jobs"][0].get("superseded"))

# 31) Ledger sig takraya par copy ka script badal chuka:
#     supersede nahi (alag content), gate rok, copy barkarar.
st = _state(
    jobs=[_job(generation_status="queued", status="queued",
               script="bilkul alag nayi kahani ke shabd",
               lyrics="bilkul alag nayi kahani ke shabd")],
    posts=[_post(status="MAKING", generation_status="queued",
                 script="bilkul alag nayi kahani ke shabd")],
    reservations=[_reservation(OLD)])
res = _reserve(st)
chk("31 script badli copy supersede nahi",
    res.get("ok") is not True
    and st["generation_jobs"][0].get("generation_status")
    == "queued"
    and not st["generation_jobs"][0].get("superseded"))

# 32) Reserve fail (done entry gate rok) toh supersede restore:
#     purani queued copy + reservation wapas asal haal mein.
done_job = {"id": "done-gaana-1", "post_id": "done-gaana-1",
            "channel": "snap", "kind": "reel",
            "generation_kind": "song_reel", "script": LYRICS,
            "generation_status": "done", "status": "done",
            "media_url": "https://x/done.mp4"}
st = _state(
    jobs=[_job(generation_status="queued", status="queued"),
          done_job],
    posts=[_post(status="MAKING", generation_status="queued")],
    entries=[_entry(), _entry("done-gaana-1", "done-gaana-1")],
    reservations=[_reservation(OLD)])
res = _reserve(st)
chk("32 gate fail par supersede restore",
    res.get("ok") is not True
    and st["generation_jobs"][0].get("generation_status")
    == "queued"
    and not st["generation_jobs"][0].get("superseded")
    and st["posts"][0].get("generation_status") == "queued"
    and st["noveltyReservations"][0].get("status") == "RESERVED")

# 33) Lifecycle reserve fail (teesre running job ki reservation
#     takraav) toh bhi restore.
st = _state(
    jobs=[_job(generation_status="queued", status="queued"),
          {"id": "running-gaana-1", "post_id": "running-gaana-1",
           "channel": "snap", "kind": "reel",
           "generation_kind": "song_reel",
           "script": "teesri alag kahani",
           "generation_status": "running", "status": "running"}],
    posts=[_post(status="MAKING", generation_status="queued")],
    reservations=[_reservation(OLD),
                  _reservation("running-gaana-1")])
res = _reserve(st)
chk("33 lifecycle fail par supersede restore",
    res.get("ok") is not True
    and st["generation_jobs"][0].get("generation_status")
    == "queued"
    and not st["generation_jobs"][0].get("superseded")
    and st["noveltyReservations"][0].get("status") == "RESERVED"
    and st["noveltyReservations"][1].get("status") == "RESERVED")

# ---- sweep dono copy alag ----
OTHER = {"id": "naya-reel-9", "post_id": "naya-reel-9",
         "channel": "snap", "kind": "reel",
         "script": "sweep jaanch ke bilkul naye shabd yahan",
         "title": "naya", "topic": "naya"}

# 34) Blocked job + MAKING posts copy (posts par generation_
#     status nahi): reservation sweep se chhoote.
st = _state(
    jobs=[_job(generation_status="blocked", status="blocked",
               script="purani sweep kahani", lyrics="")],
    posts=[_post(status="MAKING", script="purani sweep kahani")],
    entries=[], reservations=[_reservation(OLD)])
res = ni.reserve_before_generation(
    st, dict(OTHER), "snap", "naya-reel-9", NOW,
    ttl_seconds=21600)
chk("34 sweep blocked+MAKING reservation chhooti",
    res.get("ok") is True
    and st["noveltyReservations"][0].get("status") == "RELEASED")

# 35) Queued job + blocked posts copy: reservation NAHI
#     chhoote (queued copy active hai).
st = _state(
    jobs=[_job(generation_status="queued", status="queued",
               script="purani sweep kahani", lyrics="")],
    posts=[_post(status="blocked", generation_status="blocked",
                 script="purani sweep kahani")],
    entries=[], reservations=[_reservation(OLD)])
res = ni.reserve_before_generation(
    st, dict(OTHER), "snap", "naya-reel-9", NOW,
    ttl_seconds=21600)
chk("35 sweep queued+blocked reservation barkarar",
    res.get("ok") is True
    and st["noveltyReservations"][0].get("status") == "RESERVED")

# 36) Blocked job + READY posts copy: reservation NAHI chhoote.
st = _state(
    jobs=[_job(generation_status="blocked", status="blocked",
               script="purani sweep kahani", lyrics="")],
    posts=[_post(status="READY", generation_status="blocked",
                 script="purani sweep kahani")],
    entries=[], reservations=[_reservation(OLD)])
res = ni.reserve_before_generation(
    st, dict(OTHER), "snap", "naya-reel-9", NOW,
    ttl_seconds=21600)
chk("36 sweep blocked+READY reservation barkarar",
    res.get("ok") is True
    and st["noveltyReservations"][0].get("status") == "RESERVED")

# 37) Near-duplicate doosri jaanch bhi v2 stale nahi rokegi.
bag = ni.build_candidate(dict(ITEM), "snap")
chk("37 near-dup v2 stale pass",
    ni.near_duplicate_check(bag, st1, "snap").get("allowed")
    is True)

print("CHECKS:", checks)
print("FAILURES:", len(fails), fails)
sys.exit(1 if fails else 0)
