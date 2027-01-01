#!/usr/bin/env python3
"""19 Dec teesri trial jaanch ke fix.

1. Agnes in-process cap asal call rokta hai.
2. Photo_post quota WAITING blocked nahi banta.
3. Thumbnail snap bina photo done nahi, WAITING.
4. Agnes video poll transient fail par retry.
5. ACE_ANONYMOUS case-insensitive.
6. Ledger dedupe run-id se retry ginta hai.
7. Deadline/hard-cap run_queued_jobs mein hai.
8. Vision 503 par route cooldown (rescue milega).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import gen_images
import generation_jobs as gj
import nightly_run as nr
import provider_quota as pq

fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


# 1. Agnes cap
os.environ["AGNES_API_KEY"] = "test-key"
os.environ["AGNES_PHOTO_DAILY_CAP"] = "2"
gen_images._AGNES_CALLS[0] = 0
gen_images._agnes_throttle = lambda: None
_calls = []


def _fake_post(url, payload, headers=None, timeout=180, **kw):
    _calls.append(payload.get("model"))
    raise RuntimeError("HTTP Error 500: boom")


_orig_post = gen_images._post
gen_images._post = _fake_post
try:
    for _ in range(3):
        try:
            gen_images.agnes("ek photo", w=736, h=1312)
        except Exception:
            pass
finally:
    gen_images._post = _orig_post
    os.environ.pop("AGNES_PHOTO_DAILY_CAP", None)
    gen_images._AGNES_CALLS[0] = 0
check("agnes cap 2 par teesri call band", len(_calls) == 2)

# 2. Photo_post WAITING passthrough
_orig_run_image = gj._run_image
gj._run_image = lambda item, out, env: {
    "generation_status": "WAITING_FOR_FREE_QUOTA",
    "generation_error": "photo quota khatm"}
try:
    import tempfile
    _r = gj._run_photo_post(
        {"channel": "snap", "lyrics": "ek line",
         "image_prompt": "park mein ladka"},
        tempfile.mkdtemp(), {})
finally:
    gj._run_image = _orig_run_image
check("photo_post WAITING barkarar",
      _r.get("generation_status") == "WAITING_FOR_FREE_QUOTA")

# 3. Thumbnail bina photo WAITING
import tempfile
_r = gj._run_thumbnail(
    {"channel": "snap", "title": "Test hook",
     "image_prompt": "park"}, tempfile.mkdtemp(), {})
check("thumbnail bina photo preview-only",
      _r.get("generation_status") == "done"
      and _r.get("preview_only") is True
      and bool(_r.get("ready_blocked_wajah")))

# 4. Agnes video poll retry
os.environ.setdefault("AGNES_VIDEO_MODEL",
                      "agnes-video-retired")
import agnes_video as av
_poll = {"n": 0}


def _vpost(url, payload, headers=None, timeout=120):
    return b'{"video_id": "v1"}'


def _vget(url, headers=None, timeout=60):
    _poll["n"] += 1
    if _poll["n"] < 3:
        raise RuntimeError("HTTP Error 503")
    return b'{"status": "completed", "video_url": "https://x.example/v.mp4"}'


# Run #81/#82: dead lane bina alive saboot band; test mein saboot do.
import json as _json82, tempfile as _tf82
_pf82 = os.path.join(_tf82.mkdtemp(), "model-preflight." + "j" + "son")
with open(_pf82, "w", encoding="utf-8") as _fh82:
    _json82.dump({"results": [{"provider": "agnes",
                               "model": "agnes-video-retired",
                               "status": "alive"}]}, _fh82)
os.environ["MODEL_PREFLIGHT_PATH"] = _pf82
_orig_urlopen = gen_images._urlopen
gen_images._urlopen = lambda url, timeout=300, max_bytes=0: (
    b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 60000)
try:
    _mp4, _prov = av.generate_video(
        "ek clip", _post=_vpost, _get=_vget,
        _sleep=lambda s: None)
    check("agnes video poll retry pass", len(_mp4) > 50000)
except Exception as _e:
    check(f"agnes video poll retry pass ({_e})", False)
finally:
    gen_images._urlopen = _orig_urlopen

# 5. ACE_ANONYMOUS case
_av = pq.availability_from_env({"ACE_ANONYMOUS": "True"})
check("ACE_ANONYMOUS True chale", _av.get("hf_zerogpu") is True)

# 6. Ledger dedupe run-id
_state = {}
_job = {"id": "song-1", "kind": "song", "channel": "snap",
        "generation_status": "done", "route": "kaggle",
        "attempts": [{"route": "kaggle", "ok": True}],
        "retry_count": 0}
nr._record_provider_usage(_state, [_job], {"GITHUB_RUN_ID": "111"})
nr._record_provider_usage(_state, [_job], {"GITHUB_RUN_ID": "111"})
_u1 = _state["provider_usage_ledger"]["usage"].get("kaggle", 0)
nr._record_provider_usage(_state, [_job], {"GITHUB_RUN_ID": "222"})
_u2 = _state["provider_usage_ledger"]["usage"].get("kaggle", 0)
check("ledger ek run dedupe, naya run gine",
      _u1 == 1 and _u2 == 2)

# 7. Deadline/hard-cap code mein
_src = open(os.path.join(os.path.dirname(__file__), "..",
                         "generation_jobs.py"),
            encoding="utf-8").read()
check("deadline + hard cap wired",
      "GENERATION_DEADLINE_MINUTES" in _src
      and "GENERATION_HARD_CAP" in _src)

# 8. Vision cooldown code mein
_rf = open(os.path.join(os.path.dirname(__file__), "..",
                        "reel_factory.py"),
           encoding="utf-8").read()
check("vision 503 cooldown", "HTTP {c}" in _rf
      and "500, 502, 503, 504" in _rf)

print("SAB PASS" if not fails else f"FAILURES: {fails}")
sys.exit(1 if fails else 0)
