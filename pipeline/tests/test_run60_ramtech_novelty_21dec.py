"""Run #60 RamTech novelty (21 Dec 2026).

Jad teen thi: (1) media_novelty.check_media kabhi done/approval
na hue purane job ki entry par bhi exact-sha/perceptual rok
lagata tha — adhoori koshish ke fingerprint nayi koshish ko
hamesha band kar dete the; (2) _component_fingerprints concept
demo ko "asal screenshot nahi" substring se screenshot role de
deta tha; (3) ramtech_scene har job/topic par ek jaisa tha,
isliye concept-demo per-line fingerprint doosre job se pakka
takrata tha.

Fix parkh: stale-skip novelty_registry._legacy_entry_stale
kasauti se (exact-sha bhi skip; orphan/derivative-only/done/
approval/running/queued/preview-bina-media par rok barkarar;
import ya kasauti fail par bhi rok), screenshot role sirf asal
screenshot par, concept demo per_line, scene seed
job-id+novelty_variation+topic se (khaali seed legacy), aur
threshold jyon ke tyon.
Chalao: python3 pipeline/tests/test_run60_ramtech_novelty_21dec.py
"""
import itertools
import os
import sys
import tempfile
import types

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import media_novelty as mn  # noqa: E402
import reel_factory as rf  # noqa: E402

fails = []
checks = 0


def chk(name, cond):
    global checks
    checks += 1
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


OLD = "ramtech-purana-1"
NEW = "ramtech-naya-2"
SHA = "a" * 64


def _fp(sha=SHA, hashes=("0" * 16,)):
    return {"ok": True, "kind": "image", "version": "mn-v1",
            "sha256": sha, "hashes": list(hashes), "solid": False,
            "width": 1080, "height": 1920}


def _entry(fp=None, job_id=OLD, role="per_line"):
    return {"job_id": job_id, "channel": "ramtech", "role": role,
            "fp": _fp() if fp is None else fp}


def _job(**kw):
    base = {"id": OLD, "post_id": OLD, "channel": "ramtech",
            "kind": "ramtech", "generation_kind": "ramtech",
            "topic": "cafe website"}
    base.update(kw)
    return base


def _post(**kw):
    base = {"id": OLD, "channel": "ramtech", "kind": "ramtech",
            "topic": "cafe website"}
    base.update(kw)
    return base


def _state(jobs=(), posts=(), entries=None):
    return {"generation_jobs": list(jobs), "posts": list(posts),
            "mediaFingerprints": [_entry()] if entries is None
            else list(entries)}


def _check(state, fp=None, role="per_line"):
    return mn.check_media(state, _fp() if fp is None else fp,
                          NEW, "ramtech", role)


# ---- threshold barkarar ----
chk("0 threshold nahi badle",
    mn.IMAGE_DUP_DIST == 10 and mn.IMAGE_REVIEW_DIST == 16
    and mn.VIDEO_DUP_MEAN == 8.0 and mn.VIDEO_REVIEW_MEAN == 12.0)

# ---- stale-skip: adhoori koshish rok nahi, exact-sha bhi ----
chk("1 blocked job + MAKING post exact-sha pass",
    _check(_state(
        jobs=[_job(generation_status="blocked", status="blocked")],
        posts=[_post(status="MAKING",
                     generation_status="blocked")])).get("ok")
    is True)
chk("2 QA_FAILED + preview-only media + SCRIPT post pass",
    _check(_state(
        jobs=[_job(generation_status="blocked", status="blocked",
                   song_wait_status="QA_FAILED", preview_only=True,
                   media_url="https://x/preview.mp4",
                   upload_status="uploaded", remote_verified=True)],
        posts=[_post(status="SCRIPT", generation_status="blocked",
                     song_wait_status="QA_FAILED")])).get("ok")
    is True)
chk("3 WAITING_FOR_* koshish pass",
    _check(_state(
        jobs=[_job(generation_status="WAITING_FOR_FREE_GPU",
                   status="WAITING_FOR_FREE_GPU")],
        posts=[_post(status="IDEA")])).get("ok") is True)
# Perceptual (sha alag, hash wahi) aur review-band (distance 13)
# bhi stale entry par nahi rukenge.
_stale = _state(jobs=[_job(generation_status="failed",
                           status="failed")])
chk("4 stale perceptual repeat pass",
    _check(_stale, _fp(sha="b" * 64)).get("ok") is True)
_review_fp = _fp(sha="", hashes=("%016x" % ((1 << 13) - 1),))
chk("5 stale review-band pass",
    _check(_state(jobs=[_job(generation_status="blocked",
                             status="blocked")],
                  entries=[_entry(_fp(sha=""))]),
           _review_fp).get("ok") is True)
# Register bhi stale exact-sha ke bawjud hoga.
_st = _state(jobs=[_job(generation_status="blocked",
                        status="blocked")])
_reg = mn.register_media(_st, _fp(), NEW, "ramtech", "per_line")
chk("6 stale exact-sha register pass",
    _reg.get("ok") is True and _reg.get("registered") is True
    and len(_st["mediaFingerprints"]) == 2)

# ---- sakht rok: stale nahi toh poori taakat ----
for name, jobs, posts in (
    ("7 done", [_job(generation_status="done", status="done")], []),
    ("8 approval_pending",
     [_job(generation_status="blocked", status="blocked",
           approval_pending={"job_id": OLD, "status": "pending"})],
     []),
    ("9 orphan (copy na mile)", [], []),
    ("10 sirf derivative copy, master gayab",
     [{"id": OLD + "-photo", "post_id": OLD, "channel": "ramtech",
       "generation_kind": "photo_post", "kind": "photo_post",
       "generation_status": "done", "status": "done",
       "media_url": "https://x/photo.jpg"}], []),
    ("11 preview-bina media blocked",
     [_job(generation_status="blocked", status="blocked",
           media_url="https://x/final.mp4")], []),
    ("12 running",
     [_job(generation_status="running", status="running")], []),
    ("13 queued",
     [_job(generation_status="queued", status="queued")], []),
    ("14 post READY",
     [_job(generation_status="blocked", status="blocked")],
     [_post(status="READY", generation_status="blocked")]),
    ("15 published",
     [_job(generation_status="blocked", status="blocked",
           published_url="https://youtube.example/watch")], []),
):
    chk(name + " exact-sha rok",
        _check(_state(jobs, posts)).get("ok") is not True)
chk("16 done perceptual rok",
    _check(_state(jobs=[_job(generation_status="done",
                             status="done")]),
           _fp(sha="b" * 64)).get("ok") is not True)
chk("17 done review-band WAITING_FOR_MEDIA_REVIEW",
    _check(_state(jobs=[_job(generation_status="done",
                             status="done")],
                  entries=[_entry(_fp(sha=""))]),
           _review_fp).get("status") == "WAITING_FOR_MEDIA_REVIEW")

# ---- import / kasauti fail: skip nahi, rok barkarar ----
_saved_mod = sys.modules.get("novelty_registry")
try:
    sys.modules["novelty_registry"] = types.ModuleType(
        "novelty_registry")  # _legacy_entry_stale hai hi nahi
    chk("18 import fail par rok",
        _check(_stale).get("ok") is not True)
    _boom = types.ModuleType("novelty_registry")

    def _raise(state, entry):
        raise RuntimeError("kasauti boom")
    _boom._legacy_entry_stale = _raise
    sys.modules["novelty_registry"] = _boom
    chk("19 kasauti exception par rok",
        _check(_stale).get("ok") is not True)
finally:
    if _saved_mod is None:
        sys.modules.pop("novelty_registry", None)
    else:
        sys.modules["novelty_registry"] = _saved_mod
chk("20 asal kasauti wapas stale pass",
    _check(_stale).get("ok") is True)

# ---- component role: screenshot sirf asal, concept per_line ----
from PIL import Image  # noqa: E402

_img = Image.linear_gradient("L").convert("RGB").resize((270, 480))


def _role(job, bg_source):
    comps, err = rf._component_fingerprints(
        job, [_img], bg_source, None, None, tempfile.gettempdir())
    assert err is None, err
    return comps[0]["role"]


_CONCEPT_SRC = "concept demo label motion-graphics (asal screenshot nahi)"
chk("21 concept demo (visual_source samet) per_line",
    _role({"kind": "ramtech", "visual_source": "concept_demo"},
          _CONCEPT_SRC) == "per_line")
chk("22 concept demo sirf bg_source se per_line",
    _role({"kind": "ramtech"}, _CONCEPT_SRC) == "per_line")
chk("23 asal software screenshot role screenshot",
    _role({"kind": "ramtech"},
          "asal software screenshot x2 (painting BAN)")
    == "screenshot")
chk("24 asal screenshot x1 role screenshot",
    _role({"kind": "ramtech"}, "asal screenshot x1") == "screenshot")
chk("25 visual_source concept_demo asal daave par bhi per_line",
    _role({"kind": "ramtech", "visual_source": "concept_demo"},
          "asal software screenshot x2 (painting BAN)")
    == "per_line")
chk("26 non-ramtech screenshot per_line",
    _role({"kind": "shayari"}, "asal screenshot x1") == "per_line")
chk("27 hero-photo role barkarar",
    _role({"kind": "shayari"}, "hero-photo (cached fallback)")
    == "hero")
chk("28 drawn-fallback per_line",
    _role({"kind": "ramtech"}, "drawn-fallback") == "per_line")

# ---- ramtech_scene seed variation, khaali legacy ----
_legacy = rf.ramtech_scene(1, 4, concept_demo=True)
chk("29 khaali seed legacy jyon ka tyon",
    rf.ramtech_scene(1, 4, concept_demo=True,
                     seed="").tobytes() == _legacy.tobytes()
    and rf.ramtech_scene(1, 4, concept_demo=True,
                         seed=None).tobytes() == _legacy.tobytes())
_seed_a = "ramtech-cafe-1|0||cafe website"  # run78 scene_signature seed mein
_a1 = rf.ramtech_scene(1, 4, concept_demo=True, seed=_seed_a)
_a2 = rf.ramtech_scene(1, 4, concept_demo=True, seed=_seed_a)
chk("30 wahi seed wahi scene",
    _a1.tobytes() == _a2.tobytes()
    and _a1.tobytes() != _legacy.tobytes())
chk("31 novelty_variation badla toh scene badla",
    rf.ramtech_scene(1, 4, concept_demo=True,
                     seed="ramtech-cafe-1|1|cafe website").tobytes()
    != _a1.tobytes())
chk("32 topic badla toh scene badla",
    rf.ramtech_scene(1, 4, concept_demo=True,
                     seed="ramtech-cafe-1|0|gym website").tobytes()
    != _a1.tobytes())
_seeds = [_seed_a,
          "ramtech-salon-2|0|salon website",
          "ramtech-kirana-3|0|kirana website",
          "ramtech-bakery-4|0|bakery website",
          "ramtech-cafe-1|1|cafe website",
          "ramtech-cafe-1|0|gym website"]
_fps = {s: mn.fingerprint_image_pil(
    rf.ramtech_scene(1, 4, concept_demo=True, seed=s))
    for s in _seeds}
_dists = [mn._dist(_fps[a]["hashes"], _fps[b]["hashes"])
          for a, b in itertools.combinations(_seeds, 2)]
chk("33 alag seed dup band se bahar (distance > %d, min %d)"
    % (mn.IMAGE_DUP_DIST, min(_dists)),
    min(_dists) > mn.IMAGE_DUP_DIST)
chk("34 cafe banaam salon review band se bhi bahar",
    mn._dist(_fps[_seed_a]["hashes"],
             _fps["ramtech-salon-2|0|salon website"]["hashes"])
    > mn.IMAGE_REVIEW_DIST)
# Done purane job ke scene se naya alag-seed scene pass, wahi
# scene phir bhi rok (seed variation threshold ko dhokha nahi).
_done_state = _state(
    jobs=[_job(generation_status="done", status="done")],
    entries=[_entry(dict(_fps[_seed_a], sha256=SHA))])
chk("35 done scene se alag seed pass",
    mn.check_media(
        _done_state,
        dict(_fps["ramtech-salon-2|0|salon website"], sha256="b" * 64),
        NEW, "ramtech", "per_line").get("ok") is True)
chk("36 done scene wahi ka wahi rok",
    mn.check_media(_done_state, dict(_fps[_seed_a], sha256="b" * 64),
                   NEW, "ramtech", "per_line").get("ok") is not True)

# ---- backgrounds seed wiring: id+novelty_variation+topic ----
_saved_env = os.environ.pop("RAMTECH_SCREENSHOTS_DIR", None)
try:
    with tempfile.TemporaryDirectory() as _td:
        _out = os.path.join(_td, "out")
        _job_a = {"id": "ramtech-cafe-1", "kind": "ramtech",
                  "channel": "ramtech", "topic": "cafe website",
                  "novelty_variation": 0}
        _bgs_a, _src_a = rf.backgrounds(dict(_job_a), 2, _out)
        chk("37 backgrounds concept demo source + label",
            _src_a == _CONCEPT_SRC)
        chk("38 backgrounds seed id|novelty|topic wiring",
            _bgs_a[1].tobytes() == rf.ramtech_scene(
                1, 2, concept_demo=True, seed=_seed_a).tobytes())
        _bgs_a2, _ = rf.backgrounds(dict(_job_a), 2, _out)
        chk("39 backgrounds wahi job wahi scene",
            _bgs_a2[1].tobytes() == _bgs_a[1].tobytes())
        _bgs_b, _ = rf.backgrounds(
            dict(_job_a, id="ramtech-salon-2",
                 topic="salon website"), 2, _out)
        chk("40 backgrounds naya job/topic alag scene",
            _bgs_b[1].tobytes() != _bgs_a[1].tobytes())
        _bgs_c, _ = rf.backgrounds(
            dict(_job_a, novelty_variation=1), 2, _out)
        chk("41 backgrounds novelty_variation alag scene",
            _bgs_c[1].tobytes() != _bgs_a[1].tobytes())
        _bgs_d, _ = rf.backgrounds(
            {"kind": "ramtech", "channel": "ramtech"}, 2, _out)
        chk("42 backgrounds id/topic khaali toh legacy",
            _bgs_d[1].tobytes() == rf.ramtech_scene(
                1, 2, concept_demo=True).tobytes())
finally:
    if _saved_env is not None:
        os.environ["RAMTECH_SCREENSHOTS_DIR"] = _saved_env

print("CHECKS:", checks)
print("FAILURES:", len(fails), fails)
sys.exit(1 if fails else 0)
