"""Takkar jad run #66 (22 Dec 2026): _nonready_entry_for_other_job
dobara likha — G0-G5.

Jad: producers approval_pending pop karte hain, explicit False
state mein banta hi nahi tha; chhoot sirf song/RamTech par thi,
isliye W51 kind=reel entry W52 candidate ko rok deti thi.
Ab: Tier A explicit False (kind/channel koi bhi), Tier B marker
missing + preview/attempt saboot, G5 purane hafte ki orphan
entry skip; live/published/active/malformed har shape block.

Chalao: python3 pipeline/tests/test_takkar_jad_run66_22dec.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import novelty_registry as nr  # noqa: E402

fails = []
checks = 0


def chk(name, cond):
    global checks
    checks += 1
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


OLD = "snap-song-2026-W51"
NEW = "snap-song-2026-W52"
_MISSING = object()


def _copy(**kw):
    base = {"id": OLD, "post_id": OLD, "channel": "snap",
            "kind": "reel", "generation_kind": "reel"}
    base.update(kw)
    if base.get("approval_pending") is _MISSING:
        base.pop("approval_pending", None)
    return base


def _nonready(copies, candidate=NEW, entry=None, posts=()):
    state = {"generation_jobs": list(copies), "posts": list(posts)}
    if entry is None:
        entry = {"channel": "snap", "kind": "reel",
                 "job_id": OLD, "post_id": OLD}
    return nr._nonready_entry_for_other_job(state, entry, candidate)


# ---- Run66 repro: W51 reel, marker missing, preview shape ----
_run66 = _copy(generation_status="done", status="MAKING",
               preview_only=True, media_url="https://x/preview.mp4",
               package_ready=True, approval_pending=_MISSING)
chk("1a run66 W51 reel preview marker-missing W52 ko nahi rokta",
    _nonready([dict(_run66)], posts=[dict(_run66)]) is True)
chk("1b run66 attempt shape (QA_FAILED+preview) bhi skip",
    _nonready([_copy(generation_status="blocked", status="blocked",
                     song_wait_status="QA_FAILED", preview_only=True,
                     media_url="https://x/preview.mp4",
                     approval_pending=_MISSING)]) is True)
# Gate star par bhi: wahi script_sig takraye toh bhi pass.
_cand = nr.candidate(script="purana gaana ke shabd yahan hain",
                     hook="gaana", kind="reel")
_gate_state = {
    "generation_jobs": [dict(_run66)], "posts": [dict(_run66)],
    "noveltyLedger": [{"channel": "snap", "kind": "reel",
                       "job_id": OLD, "post_id": OLD,
                       "script_sig": _cand["script_sig"]}],
    "noveltyEvents": []}
chk("1c run66 gate par legacy takkar skip",
    nr.gate(_gate_state, "snap",
            script="purana gaana ke shabd yahan hain", hook="gaana",
            kind="reel", self_job_id=NEW,
            self_post_id=NEW).get("ok") is True)

# ---- Tier A: explicit False, snap reel, media/package/READY ----
chk("2a Tier A snap reel done+media+package False skip",
    _nonready([_copy(generation_status="done", status="MAKING",
                     media_url="https://x/r.mp4", package_ready=True,
                     approval_pending=False)]) is True)
chk("2b Tier A READY+False skip (run62 asal roop)",
    _nonready([_copy(kind="song_reel", generation_kind="song_reel",
                     generation_status="done", status="READY",
                     media_url="https://x/gaana.mp4",
                     package_ready=True, remote_verified=True,
                     approval_pending=False)]) is True)
chk("2c Tier A mixed copy: ek False, doosri missing done+media skip",
    _nonready([_copy(generation_status="done", status="READY",
                     media_url="https://x/r.mp4",
                     approval_pending=False)],
              posts=[_copy(generation_status="done", status="MAKING",
                           media_url="https://x/r.mp4",
                           package_ready=True,
                           approval_pending=_MISSING)]) is True)
chk("2d Tier A koi bhi channel/kind (editing template)",
    _nonready([_copy(channel="editing", kind="template",
                     generation_kind="template",
                     generation_status="done", status="MAKING",
                     media_url="https://x/t.mp4",
                     approval_pending=False)],
              entry={"channel": "editing", "kind": "template",
                     "job_id": OLD, "post_id": OLD}) is True)

# ---- Live card: har marker shape block ----
for _name, _marker in (
        ("dict", {"job_id": OLD, "status": "pending"}),
        ("khaali dict", {}), ("True", True), ("1", 1),
        ("khaali list", []), ("pending string", "pending"),
        ("0", 0), ("false string", "false")):
    chk(f"3 approval_pending {_name} live card block",
        _nonready([_copy(generation_status="done", status="READY",
                         media_url="https://x/r.mp4",
                         approval_pending=_marker)]) is False)
for _name, _marker in (
        ("True", True), ("dict", {"status": "pending"}),
        ("khaali dict", {}), ("1", 1), ("pending string", "pending")):
    chk(f"3 approval_ready {_name} False ke bawjud block",
        _nonready([_copy(generation_status="done", status="READY",
                         media_url="https://x/r.mp4",
                         approval_pending=False,
                         approval_ready=_marker)]) is False)
chk("3 READY + marker missing live card block",
    _nonready([_copy(generation_status="done", status="READY",
                     media_url="https://x/r.mp4",
                     approval_pending=_MISSING)]) is False)
chk("3 READY + preview + marker missing bhi block",
    _nonready([_copy(generation_status="done", status="READY",
                     preview_only=True,
                     media_url="https://x/preview.mp4",
                     approval_pending=_MISSING)]) is False)
chk("3 ek copy live marker, doosri False — any-copy block",
    _nonready([_copy(generation_status="done", status="MAKING",
                     approval_pending=False)],
              posts=[_copy(generation_status="done", status="READY",
                           approval_pending={"status": "pending"})])
    is False)

# ---- Published / approved / posted: har shape block ----
for _name, _over in (
        ("published_url", {"published_url": "https://youtube/x"}),
        ("published_at", {"published_at": "2026-12-20T00:00:00Z"}),
        ("published True", {"published": True}),
        ("published None present", {"published": None}),
        ("published 0", {"published": 0}),
        ("published khaali string", {"published": ""}),
        ("published false string", {"published": "false"}),
        ("status POSTED", {"status": "POSTED"}),
        ("status APPROVED", {"status": "APPROVED"}),
        ("generation published", {"generation_status": "published"}),
        ("lifecycle approved", {"generation_lifecycle": "approved"})):
    _item = _copy(generation_status="done", status="MAKING",
                  media_url="https://x/r.mp4", approval_pending=False)
    _item.update(_over)
    chk(f"4 {_name} False ke bawjud block",
        _nonready([_item]) is False)
chk("4 published exactly False maaf, Tier A skip",
    _nonready([_copy(generation_status="done", status="MAKING",
                     media_url="https://x/r.mp4", published=False,
                     approval_pending=False)]) is True)

# ---- Malformed status: chaaron field, crash-free block ----
for _field in ("status", "generation_status", "song_wait_status",
               "generation_lifecycle"):
    for _bad in (["done"], {"s": "done"}, 42, True):
        _item = _copy(generation_status="blocked", status="blocked",
                      preview_only=True,
                      media_url="https://x/preview.mp4",
                      approval_pending=_MISSING)
        _item[_field] = _bad
        chk(f"5 malformed {_field}={type(_bad).__name__} block",
            _nonready([_item]) is False)

# ---- Derivative copy ----
_deriv = {"id": OLD + "-photo", "post_id": OLD, "channel": "snap",
          "kind": "photo_post", "generation_kind": "photo_post",
          "generation_status": "done", "status": "done",
          "media_url": "https://x/photo.jpg"}
_master_attempt = _copy(generation_status="blocked",
                        status="blocked", preview_only=True,
                        media_url="https://x/preview.mp4",
                        approval_pending=_MISSING)
chk("6a derivative done akela master ko nahi rokta",
    _nonready([dict(_master_attempt), dict(_deriv)]) is True)
for _name, _over in (
        ("published_url", {"published_url": "https://youtube/x"}),
        ("published True", {"published": True}),
        ("status APPROVED", {"status": "APPROVED"}),
        ("status READY", {"status": "READY"}),
        ("generation posted", {"generation_status": "posted"}),
        ("marker dict", {"approval_pending": {"status": "pending"}}),
        ("marker True", {"approval_pending": True}),
        ("marker khaali dict", {"approval_pending": {}}),
        ("approval_ready True", {"approval_ready": True})):
    chk(f"6 derivative {_name} block",
        _nonready([dict(_master_attempt), dict(_deriv, **_over)])
        is False)
chk("6b sirf derivative copy, master gayab — block",
    _nonready([dict(_deriv)]) is False)
chk("6c derivative False Tier A nahi banata",
    _nonready([_copy(generation_status="done", status="MAKING",
                     media_url="https://x/r.mp4",
                     approval_pending=_MISSING),
               dict(_deriv, approval_pending=False)]) is False)

# ---- Same-week active block ----
for _name, _over in (
        ("queued", {"generation_status": "queued",
                    "status": "queued"}),
        ("running", {"generation_status": "running",
                     "status": "MAKING"}),
        ("generic waiting", {"generation_status": "waiting",
                             "status": "waiting"})):
    chk(f"7 same-week active {_name} marker missing block",
        _nonready([_copy(id="snap-reel-2026-W52-1",
                         post_id="snap-reel-2026-W52-1",
                         approval_pending=_MISSING, **_over)],
                  candidate="snap-reel-2026-W52-2",
                  entry={"channel": "snap", "kind": "reel",
                         "job_id": "snap-reel-2026-W52-1",
                         "post_id": "snap-reel-2026-W52-1"})
        is False)
    chk(f"7 active {_name} explicit False par bhi block",
        _nonready([_copy(approval_pending=False, **_over)])
        is False)
chk("7 queued + retry saboot marker missing is function mein block",
    _nonready([_copy(generation_status="queued", status="MAKING",
                     retry_count=2,
                     generation_error="weekly retry",
                     approval_pending=_MISSING)]) is False)
chk("7 deferred waiting bina media marker missing skip",
    _nonready([_copy(generation_status="waiting", status="waiting",
                     deferred_seed=True,
                     approval_pending=_MISSING)]) is True)
chk("7 deferred waiting + media bina preview block",
    _nonready([_copy(generation_status="waiting", status="waiting",
                     deferred_seed=True,
                     media_url="https://x/r.mp4",
                     approval_pending=_MISSING)]) is False)
chk("7 ek copy False, doosri queued — block",
    _nonready([_copy(generation_status="done", status="MAKING",
                     approval_pending=False)],
              posts=[_copy(generation_status="queued",
                           status="MAKING",
                           approval_pending=_MISSING)]) is False)

# ---- Tier B shape ----
chk("8a attempt bina media marker missing skip",
    _nonready([_copy(generation_status="failed", status="failed",
                     approval_pending=_MISSING)]) is True)
chk("8b attempt + media bina preview block",
    _nonready([_copy(generation_status="blocked", status="blocked",
                     media_url="https://x/r.mp4",
                     approval_pending=_MISSING)]) is False)
chk("8c attempt + artifact bina preview block",
    _nonready([_copy(generation_status="blocked", status="blocked",
                     generation_artifact="reel.mp4",
                     approval_pending=_MISSING)]) is False)
chk("8d done bina preview marker missing block",
    _nonready([_copy(generation_status="done", status="done",
                     approval_pending=_MISSING)]) is False)
chk("8e package bina preview attempt par bhi block",
    _nonready([_copy(generation_status="blocked", status="blocked",
                     package_ready=True,
                     approval_pending=_MISSING)]) is False)
_complete = {k: {"media_url": "https://x/" + k,
                 "upload_status": "uploaded",
                 "remote_verified": True}
             for k in ("teaser", "long", "mp3")}
chk("8f complete verified package preview ke bawjud Tier B block",
    _nonready([_copy(generation_status="blocked", status="blocked",
                     preview_only=True,
                     media_url="https://x/preview.mp4",
                     song_outputs=_complete,
                     approval_pending=_MISSING)]) is False)
chk("8g MAKING akela bina attempt/preview block",
    _nonready([_copy(status="MAKING",
                     approval_pending=_MISSING)],
              posts=[]) is False)
chk("8h WAITING_FOR_* attempt skip",
    _nonready([_copy(generation_status="WAITING_FOR_FREE_GPU",
                     status="WAITING_FOR_FREE_GPU",
                     approval_pending=_MISSING)]) is True)
chk("8i marker None/empty Tier B preview ke saath skip",
    _nonready([_copy(generation_status="done", status="MAKING",
                     preview_only=True,
                     media_url="https://x/preview.mp4",
                     approval_pending=None)]) is True
    and _nonready([_copy(generation_status="done", status="MAKING",
                         preview_only=True,
                         media_url="https://x/preview.mp4",
                         approval_pending="")]) is True)

# ---- G5 orphan: copy na mile ----
def _orphan(entry, candidate=NEW):
    return nr._nonready_entry_for_other_job(
        {"generation_jobs": [], "posts": []}, entry, candidate)


chk("9a orphan W51 -> W52 skip",
    _orphan({"job_id": OLD, "post_id": OLD}) is True)
chk("9b orphan same week block",
    _orphan({"job_id": "snap-song-2026-W52-a",
             "post_id": "snap-song-2026-W52-a"}) is False)
chk("9c orphan future week block",
    _orphan({"job_id": "snap-song-2027-W01",
             "post_id": "snap-song-2027-W01"}) is False)
chk("9d orphan unparseable entry block",
    _orphan({"job_id": "purana-reel-1",
             "post_id": "purana-reel-1"}) is False)
chk("9e orphan unparseable candidate block",
    _orphan({"job_id": OLD, "post_id": OLD},
            candidate="naya-reel-9") is False)
chk("9f orphan dono id alag week block",
    _orphan({"job_id": OLD,
             "post_id": "snap-song-2026-W50"}) is False)
chk("9g orphan boundary: x2026-W51y token nahi, block",
    _orphan({"job_id": "x2026-W51y",
             "post_id": "x2026-W51y"}) is False)
chk("9h orphan hyphen suffix asal id skip (ramtech W51-0)",
    _orphan({"job_id": "ramtech-reels-2026-W51-0",
             "post_id": "ramtech-reels-2026-W51-0"},
            candidate="ramtech-reels-2026-W52-0") is True)
chk("9i orphan 2025-W53 invalid ISO block",
    _orphan({"job_id": "snap-song-2025-W53",
             "post_id": "snap-song-2025-W53"},
            candidate="snap-song-2026-W01") is False)
chk("9j orphan 2026-W53 valid, 2027-W01 se purana skip",
    _orphan({"job_id": "snap-song-2026-W53",
             "post_id": "snap-song-2026-W53"},
            candidate="snap-song-2027-W01") is True)
chk("9k orphan ek id week, doosra bina week — skip",
    _orphan({"job_id": OLD, "post_id": "purana-post"}) is True)
chk("9l orphan self id block",
    _orphan({"job_id": OLD, "post_id": OLD}, candidate=OLD)
    is False)
chk("9m orphan malformed week ek id mein, valid doosre mein — block",
    _orphan({"job_id": "snap-song-2026-W99",
             "post_id": OLD}) is False)

# ---- Non-string id: crash-free block ----
for _name, _cand in (("list", [NEW]), ("int", 52), ("None", None),
                     ("khaali", ""), ("whitespace", "   "),
                     ("dict", {"id": NEW})):
    chk(f"10 candidate id {_name} crash-free block",
        _nonready([dict(_run66)], candidate=_cand) is False)
for _name, _entry in (
        ("job_id list, post valid",
         {"job_id": [OLD], "post_id": OLD}),
        ("job_id int", {"job_id": 51, "post_id": OLD}),
        ("job_id whitespace", {"job_id": "  ", "post_id": OLD}),
        ("dono khaali", {"job_id": "", "post_id": None}),
        ("entry list", [OLD])):
    chk(f"10 entry {_name} crash-free block",
        _nonready([dict(_run66)], entry=_entry) is False)
chk("10 state item id list mein chhupi copy crash-free block",
    nr._nonready_entry_for_other_job(
        {"generation_jobs": [{"id": [OLD], "post_id": [OLD],
                              "status": "READY",
                              "approval_pending":
                                  {"status": "pending"}}],
         "posts": []},
        {"job_id": OLD, "post_id": OLD}, NEW) is False)
chk("10 self id copy ke saath bhi block",
    _nonready([dict(_run66)], candidate=OLD) is False)

# ---- Purane regression (is file mein dohraaye) ----
_ramtech_old = {"id": "ramtech-purana-1",
                "post_id": "ramtech-purana-1", "channel": "ramtech",
                "kind": "reels", "generation_kind": "reel",
                "status": "MAKING", "generation_status": "done",
                "media_url": "https://x/r.mp4",
                "package_ready": True, "approval_pending": False}
_ramtech_entry = {"channel": "ramtech", "kind": "reels",
                  "job_id": "ramtech-purana-1",
                  "post_id": "ramtech-purana-1"}
chk("11a purana RamTech False skip barkarar",
    nr._nonready_entry_for_other_job(
        {"generation_jobs": [dict(_ramtech_old)],
         "posts": [dict(_ramtech_old)]},
        _ramtech_entry, "ramtech-naya-2") is True)
chk("11b purana RamTech marker missing done+media+package block",
    nr._nonready_entry_for_other_job(
        {"generation_jobs": [{k: v for k, v in _ramtech_old.items()
                              if k != "approval_pending"}],
         "posts": []},
        _ramtech_entry, "ramtech-naya-2") is False)
chk("11c purana queued retry legacy stale raasta barkarar",
    nr._legacy_entry_stale(
        {"generation_jobs": [
            _copy(kind="song_master", generation_kind="song_reel",
                  generation_status="queued", status="MAKING",
                  retry_count=2,
                  generation_error="weekly song retry")],
         "posts": []},
        {"job_id": OLD, "post_id": OLD}) is True)

print(f"\n{checks - len(fails)}/{checks} PASS")
sys.exit(1 if fails else 0)
