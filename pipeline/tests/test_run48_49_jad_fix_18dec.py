"""Run #48/#49 jad fix test (18 Dec 2026)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import nightly_run as nr
import reel_factory as rf
import weekly_queue as wq
import ramtech_p0

SHA = "a" * 64
REVIEW = {"line_id": 0, "image_sha256": SHA, "subject_match": True,
          "photorealistic": True, "detail_ok": True,
          "natural_appearance": True, "anatomy_ok": True,
          "text_free": True, "face_status": "not_present"}
PROOF = [{"line_id": 0, "status": "ready",
          "provider": "cloudflare-workers-ai",
          "model": "flux-2-klein-4b", "sha256": SHA,
          "prompt_sha256": SHA}]

def _job(channel, kind="reel"):
    return {"channel": channel, "kind": kind,
            "generation_status": "done", "package_ready": True,
            "remote_verified": True, "approval_pending": True,
            "media_url": "https://example.com/x.mp4",
            "artifact": "x.mp4", "photo_proof": PROOF,
            "visual_reviews": [REVIEW]}

def _summary(jobs):
    return {"proof_bundle_required": True, "generation_jobs": jobs,
            "supabase": {"synced": True}}

def test_editing_bina_proof_gate_fail():
    jobs = [_job("snap"), _job("ramtech"),
            {**_job("editing"), "photo_proof": [],
             "visual_reviews": []},
            {**_job("snap", "song"),
             "song_outputs": {k: {"upload_status": "uploaded",
                                  "remote_verified": True,
                                  "media_url": "https://e.com/x"}
                              for k in ("teaser", "long", "mp3")}}]
    v = nr.gate_verdict(_summary(jobs))
    # Partial-pass niyam: editing STUCK wajah ke saath, ready
    # package Approval tak, run pass.
    assert v["verdict"] == "partial_pass" and \
        v["packages"]["editing"]["status"] == "STUCK" and \
        "editing" in v["wajah"], v

def test_photo_post_short_ko_na_hataye():
    jobs = [_job("snap"), _job("editing"), _job("ramtech"),
            {**_job("ramtech", "photo_post"),
             "package_ready": False},
            {**_job("snap", "song"),
             "song_outputs": {k: {"upload_status": "uploaded",
                                  "remote_verified": True,
                                  "media_url": "https://e.com/x"}
                              for k in ("teaser", "long", "mp3")}}]
    v = nr.gate_verdict(_summary(jobs))
    assert v["verdict"] == "pass", v

def test_seed_ramtech_gate_pass():
    state = {"posts": []}
    r = nr.ensure_reel_job(state, {"ENSURE_REEL_JOB":"true","ENSURE_REEL_CHANNEL":"ramtech"}, force=True)
    assert r["seeded"], r
    post = state["posts"][0]
    assert ramtech_p0.gate(post)["ok"] is True, post

def test_seed_editing_format():
    state = {"posts": []}
    r = nr.ensure_reel_job(state, {"ENSURE_REEL_JOB":"true","ENSURE_REEL_CHANNEL":"editing"}, force=True)
    assert r["seeded"], r
    post = state["posts"][0]
    assert post.get("format") and post.get("visual_source"), post

def test_shayari_devanagari_awaaz_band_nahi():
    assert rf.pronunciation_missing(
        ["\u092e\u094b\u0939\u092c\u094d\u092c\u0924 "
         "\u0915\u093e \u0915\u094d\u092f\u093e "
         "\u0915\u0938\u0942\u0930 \u0925\u093e"]) == []
    assert rf.pronunciation_missing(["nayi roman line"]) == \
        ["nayi roman line"]

def test_editing_prompt_pills():
    p = rf._vision_prompt("before after", "editing")
    assert "BEFORE/AFTER" in p and "text_free" in p

if __name__ == "__main__":
    fns = [(n, f) for n, f in sorted(globals().items())
           if n.startswith("test_")]
    for n, f in fns:
        f(); print("PASS", n)
    print(f"{len(fns)}/{len(fns)} pass")
