"""20 Dec 2026 approval-render audit: photo_proof asal lekhak
(_photo_proof_summary) LIST likhta hai; apply_job_result dict
jaanch karta tha, isliye proof state/app tak kabhi pahuncha nahi."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import supabase_sync as ss  # noqa: E402


def _state():
    return {"posts": [{"id": "p1", "channel": "snap", "status": "SCRIPT"}],
            "generation_jobs": [{"id": "job1", "post_id": "p1",
                                 "channel": "snap",
                                 "generation_kind": "reel"}]}


def test_photo_proof_list_state_mein_pahunche():
    st = _state()
    proof = [{"line_id": 0, "status": "ready", "provider": "cloudflare",
              "model": "flux", "sha256": "a" * 64,
              "prompt_sha256": "b" * 64}]
    ss.apply_job_result(st, "job1", {
        "generation_status": "done", "kind": "reel",
        "media_url": "https://x.example/reel.mp4",
        "photo_proof": proof,
        "visual_reviews": [{"line_id": 0, "image_sha256": "a" * 64}]})
    for item in (st["posts"][0], st["generation_jobs"][0]):
        assert item["photo_proof"] == proof
        assert item["visual_reviews"][0]["line_id"] == 0


def test_photo_proof_malformed_fail_soft():
    st = _state()
    ss.apply_job_result(st, "job1", {
        "generation_status": "done", "kind": "reel",
        "media_url": "https://x.example/reel.mp4",
        "photo_proof": [{"line_id": 0}, "garbage", 42]})
    assert st["posts"][0]["photo_proof"] == [{"line_id": 0}]


def test_photo_proof_manifest_se_bane():
    # run_job photo_proof set nahi karta, sirf photo_manifest;
    # saboot wahi se banna chahiye (20 Dec photo-route audit).
    st = _state()
    manifest = [{"line_id": 0, "status": "ready",
                 "provider": "cloudflare", "model": "flux",
                 "sha256": "a" * 64, "prompt_sha256": "b" * 64,
                 "extra": "gira"}]
    ss.apply_job_result(st, "job1", {
        "generation_status": "done", "kind": "reel",
        "media_url": "https://x.example/reel.mp4",
        "photo_manifest": manifest})
    expected = [{k: manifest[0][k] for k in (
        "line_id", "status", "provider", "model", "sha256",
        "prompt_sha256")}]
    for item in (st["posts"][0], st["generation_jobs"][0]):
        assert item["photo_proof"] == expected
