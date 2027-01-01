#!/usr/bin/env python3
"""Agnes lane 19 Dec: photo 10/min raftaar, video lane, agnes-only."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["AGNES_API_KEY"] = "test-key-12345678"
os.environ["AGNES_PHOTO_MIN_INTERVAL_S"] = "6"
os.environ["AGNES_VIDEO_MIN_INTERVAL_S"] = "60"
os.environ["AGNES_VIDEO_MODEL"] = "agnes-video-retired"

import agnes_video
import gen_images
import generation_jobs as gj

fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


# photo throttle: dusri call par 6s antar ka wait
gen_images._AGNES_LAST_CALL[0] = 1000.0
slept = []
_orig_sleep, _orig_mono = gen_images.time.sleep, gen_images.time.monotonic
gen_images.time.sleep = lambda s: slept.append(s)
gen_images.time.monotonic = lambda: 1002.0
try:
    gen_images._agnes_throttle()
finally:
    gen_images.time.sleep, gen_images.time.monotonic = _orig_sleep, _orig_mono
check("photo raftaar 10/min (6s antar)", slept and abs(slept[0] - 4.0) < 0.01)

# video frames 8n+1
check("video frames 8n+1", agnes_video._frames(5, 24) % 8 == 1)
check("video frames cap 441", agnes_video._frames(18, 30) <= 441)

# video create+poll nakli API se
mp4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 60000
calls = []


def fake_post(url, payload, headers=None, timeout=180):
    calls.append((url, payload))
    assert payload["model"] == "agnes-video-retired"
    assert payload["width"] == 720 and payload["height"] == 1280
    return json.dumps({"video_id": "vid123"}).encode()


def fake_get(url, headers=None, timeout=60):
    assert "video_id=vid123" in url
    return json.dumps({
        "status": "completed",
        "remixed_from_video_id": "https://example.com/v.mp4"}).encode()


# Run #81/#82: dead model lane bina live-alive saboot band hai;
# is test mein alive saboot dekar lane kholo.
import tempfile as _tf
_pf = os.path.join(_tf.mkdtemp(), "model-preflight." + "j" + "son")
with open(_pf, "w", encoding="utf-8") as _fh:
    json.dump({"results": [{"provider": "agnes",
                            "model": "agnes-video-retired",
                            "status": "alive"}]}, _fh)
os.environ["MODEL_PREFLIGHT_PATH"] = _pf
agnes_video._LAST_CREATE[0] = 0.0
_orig_urlopen = agnes_video._gi._urlopen
agnes_video._gi._urlopen = lambda url, **k: mp4
try:
    data, prov = agnes_video.generate_video(
        "Indian street at dawn, cinematic", seconds=5,
        _post=fake_post, _get=fake_get, _sleep=lambda s: None)
finally:
    agnes_video._gi._urlopen = _orig_urlopen
check("video MP4 aaya", data == mp4 and prov["route"] == "agnes-video")

# job kind + runner bandha hai
check("kind agnes_video", gj.job_kind(
    {"generation_kind": "direct_video"}) == "agnes_video")
check("runner bandha", callable(gj._DEFAULT_RUNNERS.get("agnes_video")))

# agnes-only photo: CF key bina blocked nahi (prompt khaali par rukega,
# key wala blocked nahi aana chahiye)
r = gj._run_image({"id": "t1"}, "/tmp/agnes-lane-test",
                  {"AGNES_API_KEY": "test-key-12345678"})
check("agnes-only photo key gate pass",
      "key nahi hai" not in str(r.get("generation_error", "")))

print("FAILURES:", fails or "none")
sys.exit(1 if fails else 0)
