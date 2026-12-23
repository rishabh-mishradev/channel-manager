"""Run #72 fixes (22 Dec 2026), offline only.

1) FrameWala _ai_photo_edit_images mein _line_force NameError:
   seed shart ab _force_regen_photo hai — asal execution test
   mock generate ke saath (string-check nahi).
2) Legacy signature W51 takkar: old-week skip ki teen asangati
   (bina-week post_id, derivative done/media, post-stage-only
   copy) + gate wajah mein exact shart ka diagnostic code.
   Published/READY/done/running/media/marker/same-week hard
   block barkarar.
Chalao: PYTHONPATH=pipeline python pipeline/tests/test_run72_fixes_22dec.py
"""
import hashlib
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import gen_images  # noqa: E402
import novelty_registry as nreg  # noqa: E402
import reel_factory as rf  # noqa: E402

PASS = 0
FAIL = []


def chk(name, cond, extra=""):
    global PASS
    if cond:
        PASS += 1
        print("PASS", name)
    else:
        FAIL.append(name)
        print("FAIL", name, extra)


# ---------- 1) FrameWala AI photo execution (mock generate) ----------
os.environ.pop("REEL_FACTORY_NO_NET", None)
_calls = []
_real_generate = gen_images.generate


def _mock_generate(prompt, out_path, seed=None, **kw):
    _calls.append({"prompt": prompt, "seed": seed})
    from PIL import Image
    img = Image.new("RGB", (720, 1280), (90, 120, 160))
    for y in range(0, 1280, 40):
        for x in range(0, 720, 40):
            img.putpixel((x, y), (x % 256, y % 256, 128))
    img.save(out_path, "JPEG", quality=92)
    return "cloudflare"


gen_images.generate = _mock_generate
try:
    with tempfile.TemporaryDirectory() as td:
        job = {"id": "editing-reels-2026-W52-1",
               "format": "ai_before_after",
               "topic": "portrait light edit"}
        imgs, source = rf._ai_photo_edit_images(job, 2, td)
        chk("1 framewala ai photo execution, NameError nahi",
            len(imgs) == 2 and "cloudflare" in source, source)
        _want_seed = int(hashlib.sha256(
            b"editing-reels-2026-W52-1|").hexdigest()[:8], 16) \
            % gen_images.MAX_SEED
        chk("1b bina force seed salt nahi lagta",
            _calls and _calls[-1]["seed"] == _want_seed, _calls)
        chk("1c bina force prompt suffix nahi",
            rf._REGEN_PHOTO_SUFFIX not in _calls[-1]["prompt"])

    with tempfile.TemporaryDirectory() as td:
        job = {"id": "editing-reels-2026-W52-1",
               "format": "ai_before_after",
               "topic": "portrait light edit",
               "_force_regen_photo": True,
               "_photo_seed_salt": "run72"}
        imgs, source = rf._ai_photo_edit_images(job, 2, td)
        _want_seed = int(hashlib.sha256(
            b"editing-reels-2026-W52-1|run72").hexdigest()[:8], 16) \
            % gen_images.MAX_SEED
        chk("1d force regen par seed salt lagta hai",
            _calls[-1]["seed"] == _want_seed, _calls[-1])
        chk("1e force regen par prompt suffix lagta hai",
            rf._REGEN_PHOTO_SUFFIX in _calls[-1]["prompt"])
finally:
    gen_images.generate = _real_generate


# ---------- 2) Old-week legacy signature gate ----------
SCRIPT = "Abhi shok ke liye likhta hu kabhi jarurat ban jayegi aaj lafzon mein"
OLD = "snap-song-2026-W51"
CAND = "snap-song-2026-W52"


def _master(**over):
    item = {"id": OLD, "post_id": OLD, "channel": "snap",
            "kind": "song_master", "generation_kind": "song_reel",
            "reel_kind": "song", "generation_status": "queued",
            "status": "MAKING"}
    item.update(over)
    return item


def _state(copies, entry_over=None, posts=None):
    cand = nreg.candidate(script=SCRIPT, kind="reel")
    entry = dict(cand)
    entry.update({"job_id": OLD, "post_id": OLD,
                  "channel": "snap", "kind": "reel"})
    if entry_over:
        entry.update(entry_over)
    return {"generation_jobs": copies, "posts": posts or [],
            "noveltyLedger": [entry], "mediaFingerprints": []}


def _gate(state):
    return nreg.gate(state, "snap", script=SCRIPT, kind="reel",
                     self_job_id=CAND)


# 2a bina-week post_id (legacy stable post id) skip na giraye
res = _gate(_state([_master(post_id="post-gaana")],
                   entry_over={"post_id": "post-gaana"}))
chk("2a bina-week post_id old-week skip", res.get("ok") is True, res)

# 2b orphan old-week, bina-week post_id, copy kahin nahi
res = _gate(_state([], entry_over={"post_id": "post-gaana"}))
chk("2b orphan old-week bina-week post_id skip",
    res.get("ok") is True, res)

# 2c derivative done+media master ko na roke
_deriv = {"id": "photo-w51", "post_id": OLD, "master_id": OLD,
          "channel": "snap", "kind": "photo_post",
          "generation_status": "done", "status": "READY",
          "media_url": "https://example.com/p.jpg"}
# derivative READY ab bhi rokega — pehle done/media wala roop
_deriv_done = dict(_deriv, status="MAKING")
res = _gate(_state([_master(), _deriv_done]))
chk("2c derivative done/media master ko nahi rokta",
    res.get("ok") is True, res)
res = _gate(_state([_master(), _deriv]))
chk("2c2 derivative READY ab bhi rokta hai",
    res.get("ok") is False, res)

# 2d posts copy sirf SCRIPT stage, generation field khaali
_post = {"id": OLD, "post_id": OLD, "channel": "snap",
         "kind": "song_master", "status": "SCRIPT"}
res = _gate(_state([], posts=[_post]))
chk("2d script-stage-only old copy skip", res.get("ok") is True, res)

# 2d2 MAKING akela ab bhi rokega (run #60 pakka faisla)
res = _gate(_state([], posts=[dict(_post, status="MAKING")]))
chk("2d2 MAKING akela block + diag",
    res.get("ok") is False
    and "copy-attempt-saboot-nahi" in str(res.get("wajah")), res)

# 2e generic waiting + MAKING, deferred nahi — rok barkarar
res = _gate(_state([_master(status="MAKING",
                            generation_status="waiting")]))
chk("2e generic waiting ab bhi rokta hai",
    res.get("ok") is False
    and "copy-attempt-saboot-nahi" in str(res.get("wajah")), res)

# 2f published hard block + diagnostic
res = _gate(_state([_master(
    published_url="https://youtube.example/x")]))
chk("2f published old-week block + diag",
    res.get("ok") is False
    and "copy-published" in str(res.get("wajah")), res)

# 2g same-week entry compare barkarar
res = _gate(_state([_master(id=CAND, post_id=CAND)],
                   entry_over={"job_id": CAND, "post_id": CAND}))
# candidate khud wahi job hai toh self-skip hoga; doosra same-week
# candidate id use karo
res = nreg.gate(_state([_master(id=CAND, post_id=CAND)],
                       entry_over={"job_id": CAND, "post_id": CAND}),
                "snap", script=SCRIPT, kind="reel",
                self_job_id="snap-reels-2026-W52-9")
chk("2g same-week entry ab bhi rokta hai + diag",
    res.get("ok") is False
    and "entry-same-ya-naya-hafta" in str(res.get("wajah")), res)

# 2h done / running / READY master hard block
for _name, _over, _diag in (
        ("done", {"generation_status": "done"}, "copy-done-status"),
        ("running", {"generation_status": "running"}, "copy-running"),
        ("ready", {"status": "READY"}, "copy-hard-ya-ready-status")):
    res = _gate(_state([_master(**_over)]))
    chk(f"2h {_name} master hard block + diag",
        res.get("ok") is False
        and _diag in str(res.get("wajah")), res)

# 2i old-week media bina preview + marker: adhura roop skip (run #75)
res = _gate(_state([_master(media_url="https://example.com/o.mp4",
                            preview_only=False)]))
chk("2i old-week media-bina-preview skip", res.get("ok") is True, res)
res = _gate(_state([_master(approval_pending={"status": "pending"})]))
chk("2j old-week incomplete marker skip", res.get("ok") is True, res)
# 2j2 reviewable old-week copy ab bhi block
res = _gate(_state([_master(
    approval_pending={"status": "pending", "probe_ok": True,
                      "remote_verified": True, "package_ready": True},
    package_ready=True, remote_verified=True,
    media_url="https://example.com/o.mp4")]))
chk("2j2 reviewable old-week block + diag",
    res.get("ok") is False
    and "copy-reviewable-in-approval" in str(res.get("wajah")), res)

# 2k sirf derivative copy, master gayab — rok barkarar
res = _gate(_state([dict(_deriv_done, post_id="photo-w51")]))
chk("2k sirf derivative copy block + diag",
    res.get("ok") is False
    and "sirf-derivative-copy" in str(res.get("wajah")), res)

# 2l malformed week token — rok barkarar
res = _gate(_state([], entry_over={"job_id": "snap-song-2026-W99",
                                   "post_id": "snap-song-2026-W99"}))
chk("2l malformed week block + diag",
    res.get("ok") is False
    and "entry-week-malformed" in str(res.get("wajah")), res)

# ---------- 3) Quota label ke peeche code bug na chhupe ----------
import generation_jobs as gj  # noqa: E402

_fw_job = {"id": "editing-reels-2026-W52-1"}
_out = gj._framewala_photo_wait(
    ValueError("FrameWala render blocked: actual before/after "
               "jodi nahi hai aur AI photo bhi nahi bani — "
               "name '_line_force' is not defined"), _fw_job)
chk("3a NameError quota wait nahi, blocked asal wajah",
    _out["generation_status"] == "blocked"
    and "code bug" in _out["generation_error"], _out)
_out = gj._framewala_photo_wait(
    ValueError("FrameWala render blocked: AI photo chahiye par "
               "network band hai (REEL_FACTORY_NO_NET=1)"), _fw_job)
chk("3b network band quota wait barkarar",
    _out["generation_status"] == "WAITING_FOR_FREE_QUOTA", _out)
_out = gj._framewala_photo_wait(
    ValueError("FrameWala render blocked: AI photo draft route "
               "pollinations se aayi"), _fw_job)
chk("3c draft route quota wait barkarar",
    _out["generation_status"] == "WAITING_FOR_FREE_QUOTA", _out)
_out = gj._framewala_photo_wait(
    ValueError("FrameWala render blocked: kuch anjaan gadbad"),
    _fw_job)
chk("3d anjaan wajah quota label nahi, blocked",
    _out["generation_status"] == "blocked", _out)
chk("3e doosri crash par None (caller retry/blocked)",
    gj._framewala_photo_wait(RuntimeError("boom"), _fw_job) is None)

# ---------- 4) Manifest wrapper self ids aage badhaye ----------
import channel_manifest as cm  # noqa: E402

_res = cm.novelty_gate(
    _state([_master(post_id="post-gaana")],
           entry_over={"post_id": "post-gaana"}),
    "snap", script=SCRIPT, kind="reel", self_job_id=CAND)
chk("4 manifest wrapper se old-week skip chalta hai",
    _res.get("ok") is True, _res)
_res = cm.novelty_gate({}, "snap", script="x", self_job_id=123)
chk("4b manifest wrapper galat self id fail-closed",
    _res.get("ok") is False, _res)

# ---------- 5) Kaggle running_timeout + HF QA-fail version ----------
from unittest.mock import patch  # noqa: E402
import kaggle_api  # noqa: E402


def _hf_bad_audio(payload, out_dir, env):
    path = os.path.join(out_dir, "hf-bad.mp3")
    with open(path, "wb") as fh:
        fh.write(b"ye audio nahi hai" * 64)
    return {"status": "audio-ready", "audio_file": path}


def _hf_good_audio(payload, out_dir, env):
    import subprocess
    path = os.path.join(out_dir, "hf-good.mp3")
    subprocess.check_call(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
         "-i", "sine=frequency=440:duration=6",
         "-codec:a", "libmp3lame", path])
    return {"status": "audio-ready", "audio_file": path}


def _song_case(kaggle_res, hf_fn):
    _old = dict(gj.ACE_SUBMITTERS)
    gj.ACE_SUBMITTERS["fallback"] = hf_fn
    env = {"ACE_ENABLED": "true", "ACE_ROUTE": "kaggle",
           "KAGGLE_USERNAME": "testuser", "KAGGLE_KEY": "testkey123",
           "HF_TOKEN": "test-hf-token"}
    try:
        with tempfile.TemporaryDirectory() as td:
            with patch.object(kaggle_api, "configured",
                              return_value=True), \
                 patch.object(kaggle_api, "run_song_job",
                              return_value=kaggle_res):
                return gj._run_song(
                    {"id": "snap-song-2026-W52",
                     "lyrics": ["मोहब्बत"]}, td, env)
    finally:
        gj.ACE_SUBMITTERS.clear()
        gj.ACE_SUBMITTERS.update(_old)


_res = _song_case(
    {"status": "error", "existing_state": "running_timeout",
     "kernel_version": 7,
     "error": "Kaggle poll budget khatm; kernel running"},
    _hf_bad_audio)
chk("5a running_timeout + HF QA-fail par version judta hai",
    _res.get("generation_status") != "done"
    and _res.get("kaggle_kernel_version") == 7, _res)
_res = _song_case(
    {"status": "error", "kernel_version": 7,
     "error": "Kaggle API: HTTP Error 500"},
    _hf_bad_audio)
chk("5b bina timeout HF QA-fail par version nahi judta",
    _res.get("generation_status") != "done"
    and "kaggle_kernel_version" not in _res, _res)
_res = _song_case(
    {"status": "error", "existing_state": "running_timeout",
     "kernel_version": 7,
     "error": "Kaggle poll budget khatm; kernel running"},
    _hf_good_audio)
chk("5c running_timeout + HF done par version nahi judta",
    _res.get("generation_status") == "done"
    and "kaggle_kernel_version" not in _res, _res)

# ---------- 6) Approval-ready reel gayab na ho ----------
# Rishabh aadesh 22 Dec 21:54: approval_ready=1 wali reel ko
# cleanup/purge/storage koi raasta delete/requeue/strip na kare,
# caption/voice shape kharab dikhe tab bhi.
import copy as _copy  # noqa: E402
import approval_purge as ap  # noqa: E402
import storage_cleanup as sc  # noqa: E402
import supabase_sync as ss  # noqa: E402

_READY_POST = {
    "id": "ramtech-reels-2026-W52-1", "post_id": "post-ramtech-1",
    "channel": "ramtech", "kind": "reel",
    "generation_kind": "reel", "status": "READY",
    "generation_status": "done",
    "caption": "problem: rush", "topic": "clinic",
    "script": "asal script", "audio": {"voice": False},
    "media_url": "https://example.com/storage/v1/object/sign/"
                 "media-temp/generation/ready1.mp4?token=x",
    "video_url": "https://example.com/storage/v1/object/sign/"
                 "media-temp/generation/ready1.mp4?token=x",
    "media_path": "generation/ready1.mp4",
    "package_ready": True, "remote_verified": True,
    "approval_pending": {"status": "pending", "probe_ok": True,
                         "remote_verified": True,
                         "package_ready": True},
    "created_at": "2026-12-20T00:00:00+00:00",
    "generated_at": "2026-12-20T00:00:00+00:00",
    "media_expires_at": "2026-12-01T00:00:00+00:00",
}
_READY_JOB = dict(_READY_POST, id="job-ramtech-1",
                  status="MAKING")
_BAD_POST = {
    "id": "old-bad", "channel": "ramtech", "kind": "reel",
    "status": "READY", "caption": "video #x",
    "script": "SEED PENDING — x", "audio": {"voice": False},
    "media_url": "https://example.com/storage/v1/object/sign/"
                 "media-temp/generation/ready1.mp4?token=x",
    "media_path": "generation/ready1.mp4",
    "created_at": "2026-12-20T00:00:00+00:00",
    "media_expires_at": "2026-12-01T00:00:00+00:00",
}


def _ready_state():
    return {"posts": [_copy.deepcopy(_READY_POST),
                      _copy.deepcopy(_BAD_POST)],
            "generation_jobs": [_copy.deepcopy(_READY_JOB)]}


_st = _ready_state()
_rq = ss.cleanup_stale_approval(_st)
chk("6a cleanup ready reel+counterpart nahi chhuta, kharab requeue",
    _rq == ["old-bad"]
    and _st["posts"][0]["status"] == "READY"
    and _st["posts"][0]["media_url"]
    and _st["generation_jobs"][0]["media_url"], (_rq, _st))

_st = _ready_state()
_plan = ap.plan_purge(_st)
_tids = {str(it.get("id")) for _c, it in _plan["targets"]}
chk("6b purge ready reel target nahi, saajha file bhi surakshit",
    "ramtech-reels-2026-W52-1" not in _tids
    and "job-ramtech-1" not in _tids
    and all(p != "generation/ready1.mp4"
            for _b, p in _plan["objects"]), _plan)
_st = _ready_state()
_res = ap.run_purge(
    _st, lambda b, p: {"ok": True}, execute=True,
    before="2027-01-01T00:00:00+00:00")
chk("6c purge execute par bhi ready reel barkarar",
    _st["posts"][0]["status"] == "READY"
    and _st["posts"][0]["media_url"]
    and _st["posts"][0]["package_ready"] is True, _res)

_st = _ready_state()
_plan = sc.plan_cleanup(_st, now="2027-01-01T00:00:00+00:00")
chk("6d storage expiry ready reel ki file plan mein nahi",
    all(e["object_path"] != "generation/ready1.mp4"
        for e in _plan), _plan)
_st = _ready_state()
_res = sc.run_cleanup(
    _st, lambda b, p: {"ok": True}, execute=True,
    now="2027-01-01T00:00:00+00:00")
chk("6e storage execute par ready reel media_url barkarar",
    bool(_st["posts"][0]["media_url"])
    and bool(_st["generation_jobs"][0]["media_url"]), _res)

print(f"\n{PASS} PASS, {len(FAIL)} FAIL")
sys.exit(1 if FAIL else 0)
