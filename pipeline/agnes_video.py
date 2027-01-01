# FILE: pipeline/agnes_video.py
"""Agnes direct-video lane (Rishabh aadesh 19 Dec 2026).

Cloudflare photo na chale toh Agnes photo; kahin-kahin direct
video bhi Agnes se. Model AGNES_VIDEO_MODEL env se (retired default hata diya), async task:
POST /v1/videos -> video_id, GET /agnesapi?video_id= poll,
completed par remixed_from_video_id mein asal MP4 URL.
Free tier video raftaar 1/minute hai -- create call ke beech
60s ka antar bandha hai. Key wahi channel-manager wali
AGNES_API_KEY, Madhav ki key kabhi nahi.
"""
import os
import sys
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_images as _gi

# 1 Jan 2027: purana agnes video model models-list se gayab tha
# (har preflight warning). Route ka dead default hata diya — lane
# sirf tab chalti hai jab owner AGNES_VIDEO_MODEL mein koi zinda
# model (live preflight se verified) de. Warna saaf band.
AGNES_VIDEO_MODEL = (os.environ.get("AGNES_VIDEO_MODEL") or "").strip()
MAX_VIDEO_BYTES = 200 * 1024 * 1024
_LAST_CREATE = [0.0]
_VIDEO_CALLS = [0]


def _min_interval():
    try:
        return max(0.0, float(os.environ.get(
            "AGNES_VIDEO_MIN_INTERVAL_S", "60")))
    except Exception:
        return 60.0


def _throttle(now=None, sleep=time.sleep):
    """Free tier 1 video/minute -- create call bandho."""
    now = time.monotonic() if now is None else now
    wait = _min_interval() - (now - _LAST_CREATE[0])
    if _LAST_CREATE[0] and wait > 0:
        sleep(wait)
        now = time.monotonic()
    _LAST_CREATE[0] = now
    return wait if wait > 0 else 0.0


def _frames(seconds, fps):
    # num_frames 8n+1, <=441 (API niyam)
    n = max(1, round((seconds * fps - 1) / 8))
    return min(441, 8 * n + 1)


def generate_video(prompt, seconds=5, width=720, height=1280,
                   fps=24, poll_s=15, timeout_s=900,
                   _post=None, _get=None, _sleep=time.sleep):
    """Text-to-video MP4 bytes + provenance dict return karo."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("agnes video: prompt khaali hai")
    if not AGNES_VIDEO_MODEL:
        raise RuntimeError(
            "agnes video lane band: AGNES_VIDEO_MODEL set nahi "
            "(purana dead model hata diya gaya) — photo/song lane "
            "chalao, quota nahi jala")
    # B33/B5: sanitize + din cap, ledger ginati provenance mein.
    try:
        from real_photo_rules import sanitize_banned_style
        prompt = sanitize_banned_style(prompt)
    except Exception:
        pass  # C49:OPTIONAL-IMPORT
    try:
        _vcap = max(1, int(os.environ.get(
            "AGNES_VIDEO_DAILY_CAP", "20")))
    except Exception:
        _vcap = 20
    if _VIDEO_CALLS[0] >= _vcap:
        raise RuntimeError(
            f"agnes video quota cap {_vcap}/din khatm — "
            "WAITING_FOR_FREE_QUOTA")
    # Run #81 P0-2: dead model par quota mat jalao — preflight check
    # pehle, phir cap badhao. Lane saaf band ghoshit hoti hai.
    try:
        import vision_models as _vm
        if _vm.lane_band("agnes", AGNES_VIDEO_MODEL):
            raise RuntimeError(
                f"agnes video lane band: model {AGNES_VIDEO_MODEL} "
                "dead hai, live alive saboot nahi — backup route "
                "chalao (quota nahi jala)")
    except ImportError:
        pass  # C49:OPTIONAL-IMPORT
    _VIDEO_CALLS[0] += 1
    tok = (os.environ.get("AGNES_API_KEY") or "").strip()
    if not tok:
        raise RuntimeError(
            "agnes video: AGNES_API_KEY missing -- GitHub secret "
            "AGNES_API_KEY chahiye (owner step)")
    seconds = max(3, min(18, int(seconds)))
    fps = max(8, min(30, int(fps)))
    post = _post or _gi._post
    get = _get or _gi._urlopen
    hdr = {"Authorization": f"Bearer {tok}"}
    _throttle(sleep=_sleep)
    data = post(
        "https://apihub.agnes-ai.com/v1/videos",
        {"model": AGNES_VIDEO_MODEL, "prompt": prompt.strip(),
         "width": int(width), "height": int(height),
         "num_frames": _frames(seconds, fps),
         "frame_rate": fps},
        headers=hdr, timeout=120)
    obj = _gi._parse_json_object(data)
    if obj.get("error"):
        raise RuntimeError(f"agnes video API error: {obj['error']}")
    vid = obj.get("video_id") or obj.get("id")
    if not isinstance(vid, str) or not vid.strip():
        raise RuntimeError("agnes video: video_id nahi aaya")
    poll_url = ("https://apihub.agnes-ai.com/agnesapi?video_id="
                + urllib.parse.quote(vid.strip(), safe=""))
    deadline = time.monotonic() + timeout_s
    _poll_fails = 0
    while True:
        try:
            raw = get(poll_url, headers=hdr, timeout=60)
            st = _gi._parse_json_object(raw)
            _poll_fails = 0
        except Exception:
            # Teesri trial: ek transient 503 par poora video
            # mar jata tha. 3 retry, phir saaf fail.
            _poll_fails += 1
            if _poll_fails >= 3 or time.monotonic() >= deadline:
                raise
            _sleep(poll_s)
            continue
        status = str(st.get("status") or "").lower()
        if status in ("completed", "succeeded", "success", "done"):
            url = (st.get("remixed_from_video_id")
                   or st.get("video_url") or st.get("url"))
            if not isinstance(url, str) or not url.startswith("https://"):
                raise RuntimeError(
                    "agnes video: completed par MP4 URL nahi aaya")
            _gi._verify_url(url)
            mp4 = _gi._urlopen(url, timeout=300,
                               max_bytes=MAX_VIDEO_BYTES)
            if len(mp4) < 50000 or mp4[4:8] != b"ftyp":
                raise RuntimeError(
                    f"agnes video: MP4 sahi nahi ({len(mp4)} bytes)")
            import hashlib as _hl33
            return mp4, {"route": "agnes-video",
                         "frame_sha256": _hl33.sha256(
                             mp4[:262144]).hexdigest(),
                         "prompt_sanitized": True,
                         "model": AGNES_VIDEO_MODEL,
                         "video_id": vid.strip(),
                         "seconds": seconds, "fps": fps,
                         "width": int(width), "height": int(height),
                         "bytes": len(mp4),
                         "ledger_route": "agnes",
                         "ledger_amount": 1,
                         "frame_review": {
                             "status": "unverified",
                             "wajah": "frame vision review nahi "
                             "hua, Approval par Rishabh dekhega",
                             "ledger_route": "agnes",
                             "ledger_amount": 1}}
        if status in ("failed", "error", "cancelled", "canceled"):
            raise RuntimeError(
                f"agnes video fail: {st.get('error') or status}")
        if time.monotonic() >= deadline:
            raise RuntimeError(
                f"agnes video: {timeout_s}s mein taiyaar nahi "
                f"(status={status or 'unknown'}, video_id={vid})")
        _sleep(poll_s)
