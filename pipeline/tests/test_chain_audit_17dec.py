# Chain audit 17 Dec regression — har gali jo band ki, uska saboot.
import json, os, sys
import io
import urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import generation_jobs as gj
import nightly_run as nr
import reel_factory as rf
import song_factory as sf
from PIL import Image

def test_section_header_lines_stripped():
    assert gj._lines({"lines": ["[Verse]", "a", "[Chorus]", "b"]},
                     limit=None) == ["a", "b"]
    assert sf.arrange(["[Verse]", "one", "[Chorus]", "two"]) == \
        "[Verse]\none\ntwo"

def test_gate_sync_fail_and_dispatch_empty():
    assert nr.gate_verdict({"generation_jobs": [],
        "supabase": {"synced": False}})["exit_code"] == 1
    assert nr.gate_verdict({"generation_jobs": []},
        event="workflow_dispatch")["exit_code"] == 1

def test_package_ready_non_song_sach():
    assert gj._package_ready({"media_url": "x"}) is False
    assert gj._package_ready({"media_url": "x",
        "upload_status": "uploaded",
        "remote_verified": True}) is True
    verified = {
        key: {"media_url": f"https://media/{key}",
              "upload_status": "uploaded", "remote_verified": True}
        for key in ("teaser", "long", "mp3")
    }
    assert gj._package_ready({
        "kind": "song", "media_url": "https://media/master.wav",
        "upload_status": "uploaded", "remote_verified": True,
        "song_outputs": {"mp3": verified["mp3"]},
    }) is False
    assert gj._package_ready({
        "media_url": "https://media/master.wav",
        "upload_status": "uploaded", "remote_verified": True,
    }, {"kind": "reel", "reel_kind": "song"}) is False
    assert gj._package_ready({
        "kind": "song", "song_outputs": verified,
    }) is True

def test_verdict_normalize():
    v = rf._parse_vision_verdict(json.dumps({
        "subject_match": "true", "photorealistic": True,
        "detail_ok": True, "natural_appearance": True, "anatomy_ok": True, "text_free": True,
        "anatomy_ok": True, "text_free": True,
        "face_status": "Uncropped",
        "reason": "ok"}))
    assert v["subject_match"] is True and v["face_status"] == "uncropped"

def test_negative_second_opinion():
    img = Image.new("RGB", (64, 64), (10, 20, 30))
    calls = []
    def opener(req, timeout):
        url = req.full_url
        calls.append(url)
        neg = {"subject_match": False, "photorealistic": True,
               "detail_ok": True, "natural_appearance": True, "anatomy_ok": True, "text_free": True,
               "anatomy_ok": True, "text_free": True,
               "face_status": "not_present",
               "reason": "galat subject"}
        pos = dict(neg, subject_match=True, reason="sahi")
        if "generativelanguage" in url:
            body = {"candidates": [{"finishReason": "STOP",
                "content": {"parts": [{"text": json.dumps(neg)}]}}]}
        else:
            body = {"choices": [{"message":
                {"content": json.dumps(pos)}}]}
        return json.dumps(body).encode()
    env = {"GEMINI_API_KEY": "x", "NVIDIA_API_KEY": "y"}
    review, wajah = rf._vision_review_one_detailed(
        img, "line", "shayari", env, opener, dead_routes=set())
    assert review is not None and review["subject_match"] is True
    assert len(calls) >= 2

def test_visual_auth_fail_skips_same_provider_routes():
    img = Image.new("RGB", (64, 64), (10, 20, 30))
    calls = []

    def opener(req, timeout):
        calls.append(req.full_url)
        raise urllib.error.HTTPError(
            req.full_url, 401, "unauthorized", {},
            io.BytesIO(b'{"error":"invalid credential"}'))

    dead = set()
    review, _ = rf._vision_review_one_detailed(
        img, "line", "shayari",
        {"GEMINI_API_KEY": "test", "NVIDIA_API_KEY": "test"},
        opener, dead_routes=dead)
    assert review is None
    assert len(calls) == 2
    # Zhipu vision backup bhi chain mein hai (17 Dec): key na
    # ho toh woh bhi dead, bekaar retry nahi.
    assert dead == {"gemini", "gemini-lite", "nvidia",
                    "nvidia-llama-vision", "zhipu-vision"}

def test_cleanup_default_off():
    src = open(os.path.join(os.path.dirname(__file__), "..",
               "nightly_run.py"), encoding="utf-8").read()
    assert 'STORAGE_CLEANUP_EXECUTE") == "1"' in src

if __name__ == "__main__":
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_"):
            fn(); print("PASS", name)
