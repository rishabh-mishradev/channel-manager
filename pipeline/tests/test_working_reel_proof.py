"""Asal MP4 saboot raasta (14 Dec): seed -> render -> upload ->
state media_url + post READY (Approval player). Network nahi —
runner/uploader nakli, par raasta asal code ka hai."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import generation_jobs
import nightly_run
import supabase_sync


def _textured_reel(path, seed):
    # Batch19: solid-color fixture media_novelty gate par sahi
    # WAITING_FOR_MEDIA_REVIEW deta tha — gate dheela nahi, fixture
    # asal photo jaisi textured (seed se har job ki alag).
    import random
    import subprocess as _sp
    from PIL import Image, ImageDraw
    rnd = random.Random(seed)
    img = Image.new("RGB", (1080, 1920), (24, 32, 54))
    d = ImageDraw.Draw(img)
    for _ in range(900):
        x, y = rnd.randint(0, 1080), rnd.randint(0, 1920)
        r = rnd.randint(10, 110)
        d.ellipse([x - r, y - r, x + r, y + r],
                  fill=(rnd.randint(35, 225), rnd.randint(30, 200),
                        rnd.randint(40, 230)))
    bg = os.path.join(os.path.dirname(path), "bg.png")
    img.save(bg)
    _sp.run(["ffmpeg", "-y", "-v", "error", "-loop", "1",
             "-framerate", "30", "-i", bg,
             "-f", "lavfi", "-i", "sine=frequency=440:duration=3.2",
             "-t", "3.2",
             "-c:v", "libx264", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-shortest", path], check=True)
    return path


def test_seed_only_on_dispatch_and_once():
    state = {"noveltyLedger": [], "posts": [], "generation_jobs": []}
    assert nightly_run.ensure_reel_job(state, {}) is None
    r = nightly_run.ensure_reel_job(state, {"ENSURE_REEL_JOB": "true"})
    assert r["seeded"] is True
    post = state["posts"][0]
    assert post["generation_status"] == "queued"
    assert post["lines"] is None and post["topic"].strip()  # purani shayari repeat nahi (16 Dec)
    r2 = nightly_run.ensure_reel_job(state, {"ENSURE_REEL_JOB": "true"})
    # Batch22: queued same-id dobara seed/overwrite nahi, ek hi post
    assert r2["seeded"] is False
    assert len([p for p in state["posts"]
                if p["id"].startswith("test-reel-")]) == 1


def test_test_reel_first_despite_old_queue():
    # Run #3 jad: purane queued reel job limit kha jate the.
    import tempfile; tmp_path = tempfile.mkdtemp()
    state = {"noveltyLedger": [], "posts": [{"id": f"old{i}", "channel": "snap",
                        "status": "MAKING",
                        "generation_status": "queued",
                        "generation_kind": "reel"} for i in range(3)],
             "generation_jobs": []}
    nightly_run.ensure_reel_job(state, {"ENSURE_REEL_JOB": "true"})
    order = []
    def fake(item, out_dir, env):
        order.append(item["id"])
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, "r.mp4")
        _textured_reel(path, str(item.get("id")))
        return generation_jobs._done(path, "r.mp4", {"route": "t"})
    generation_jobs.run_queued_jobs(
        state, tmp_path, env={"GENERATION_JOBS_LIMIT": "1"},
        runners={"reel": fake})
    assert order[0].startswith("test-reel-"), order


def test_done_job_moves_post_ready_with_media():
    import tempfile; tmp_path=tempfile.mkdtemp()
    state = {"noveltyLedger": [], "posts": [], "generation_jobs": []}
    nightly_run.ensure_reel_job(state, {"ENSURE_REEL_JOB": "true"})

    def fake_reel(item, out_dir, env):
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, "reel.mp4")
        _textured_reel(path, str(item.get("id")))
        return generation_jobs._done(path, "reel.mp4",
                                     {"route": "test"})

    def fake_upload(path, object_path):
        return {"url": "https://example.supabase.co/storage/v1/object/"
                       "sign/media-temp/" + object_path + "?token=x",
                "bucket": "media-temp", "object_path": object_path,
                "remote_verified": True,
                "remote_size": os.path.getsize(path)}

    jobs = generation_jobs.run_queued_jobs(
        state, tmp_path, env={}, runners={"reel": fake_reel},
        uploader=fake_upload)
    assert jobs[0]["generation_status"] == "done"
    post = state["posts"][0]
    assert post["status"] == "READY"          # Approval player mein
    assert post["video_url"].startswith("https://")
    assert post["media_url"] == post["video_url"]


def test_blocked_job_never_ready():
    import tempfile; tmp_path=tempfile.mkdtemp()
    state = {"noveltyLedger": [], "posts": [{"id": "p1", "channel": "snap", "status": "MAKING",
                        "generation_status": "queued",
                        "generation_kind": "reel"}],
             "generation_jobs": []}
    jobs = generation_jobs.run_queued_jobs(
        state, tmp_path, env={},
        runners={"reel": lambda i, o, e: generation_jobs._blocked("x")})
    assert jobs[0]["generation_status"] == "blocked"
    assert state["posts"][0]["status"] == "MAKING"


def test_upload_creates_missing_bucket_and_retries():
    import tempfile; tmp_path=tempfile.mkdtemp()
    calls = []

    def opener(method, url, headers, body):
        calls.append(url)
        if method == "GET":
            return 200, b"\x00" * 1000
        if url.endswith("/storage/v1/bucket"):
            return 201, "{}"
        if "/object/list/" in url:
            return 200, '[{"name":"r.mp4","metadata":{"size":1000}}]'
        if len([c for c in calls if "/object/" in c]) == 1:
            return 404, '{"error":"Bucket not found"}'
        return 200, "{}"

    client = supabase_sync.SupabaseState(
        env={"SUPABASE_URL": "https://x.supabase.co",
             "SUPABASE_SERVICE_ROLE_KEY": "k"}, opener=opener)
    f = os.path.join(tmp_path, "r.mp4")
    open(f,"wb").write(b"\x00"*1000)
    import media_host
    orig = media_host.supabase_signed_url
    media_host.supabase_signed_url = lambda *a, **k: {
        "url": "https://x.supabase.co/storage/v1/object/sign/"
               "media-temp/generation/p1/r.mp4?token=t"}
    try:
        out = client.upload_media(f, "generation/p1/r.mp4")
    finally:
        media_host.supabase_signed_url = orig
    assert out["url"] == (
        "https://x.supabase.co/storage/v1/object/sign/"
        "media-temp/generation/p1/r.mp4?token=t")
    assert any(c.endswith("/storage/v1/bucket") for c in calls)

if __name__ == "__main__":
    test_seed_only_on_dispatch_and_once()
    test_test_reel_first_despite_old_queue()
    test_done_job_moves_post_ready_with_media()
    test_blocked_job_never_ready()
    test_upload_creates_missing_bucket_and_retries()
    print("working-reel-proof 5/5 PASS")
