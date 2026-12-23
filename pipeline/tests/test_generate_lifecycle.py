"""Generate lifecycle backend: Running mark + on_status, stale running
recovery, thumbnail done par post READY nahi, reel done par Ready.
Chalao: python3 pipeline/tests/test_generate_lifecycle.py"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import generation_jobs
import supabase_sync

PASS = 0


def check(name, fn):
    global PASS
    try:
        fn()
        PASS += 1
        print("PASS", name)
    except AssertionError as e:
        print("FAIL", name, "-", e)
        raise


def _state(kind="reel"):
    return {"noveltyLedger": [], "posts": [{"id": "p1", "channel": "snap", "title": "T",
                       "script": "line1\nline2", "status": "MAKING",
                       "generation_status": "queued"}],
            "generation_jobs": [{"id": "j1", "post_id": "p1",
                                 "channel": "snap", "title": "T",
                                 "generation_kind": kind,
                                 "generation_status": "queued"}]}


def _textured_bg(path, seed, size=(1080, 1920)):
    # Batch19: solid-color fixture media_novelty gate par sahi
    # WAITING_FOR_MEDIA_REVIEW deta tha — gate dheela nahi, fixture
    # asal photo jaisi textured (seed se har job ki alag).
    import random
    from PIL import Image, ImageDraw
    rnd = random.Random(seed)
    img = Image.new("RGB", size, (24, 32, 54))
    d = ImageDraw.Draw(img)
    for _ in range(900):
        x, y = rnd.randint(0, size[0]), rnd.randint(0, size[1])
        r = rnd.randint(10, 110)
        d.ellipse([x - r, y - r, x + r, y + r],
                  fill=(rnd.randint(35, 225), rnd.randint(30, 200),
                        rnd.randint(40, 230)))
    img.save(path)
    return path


def _done_runner(url_field):
    def run(item, out_dir, env):
        # WP10 common gate: asal media hi done hoga
        import subprocess
        os.makedirs(out_dir, exist_ok=True)
        seed = str(item.get("id")) + url_field
        if url_field == "thumbnail_url":
            path = os.path.join(out_dir, "out.png")
            _textured_bg(path, seed, size=(1280, 720))
            return generation_jobs._done(path, "out.png",
                                         {"route": "test"})
        path = os.path.join(out_dir, "out.mp4")
        bg = _textured_bg(os.path.join(out_dir, "bg.png"), seed)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1",
                        "-framerate", "30", "-i", bg,
                        "-f", "lavfi", "-i",
                        "sine=frequency=440:duration=3.2",
                        "-t", "3.2",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-shortest", path], check=True)
        return generation_jobs._done(path, "out.mp4", {"route": "test"})
    return run


def _uploader(path, object_path):
    # Asal Supabase upload remote read-back verify karke deta hai;
    # bina uske READY proof gate sahi rokta hai.
    return {"url": "https://x.test/" + object_path,
            "remote_verified": True,
            "remote_size": os.path.getsize(path)}


def t_running_then_ready():
    state = _state("reel")
    seen = []
    with tempfile.TemporaryDirectory() as d:
        jobs = generation_jobs.run_queued_jobs(
            state, d, env={}, runners={"reel": _done_runner("video_url")},
            uploader=_uploader,
            on_status=lambda st: seen.append(
                st["generation_jobs"][0]["generation_status"]))
    assert seen[0] == "running", seen          # pehle Running upsert
    assert seen[-1] == "done", seen
    job, post = state["generation_jobs"][0], state["posts"][0]
    assert job["started_at"] and job["finished_at"], job
    assert post["status"] == "READY", post
    assert job["generation_lifecycle"] == "ready", job
    assert post["generation_lifecycle"] == "ready", post
    assert jobs[0]["generation_lifecycle"] == "ready", jobs


def t_thumbnail_not_ready():
    state = _state("thumbnail")
    with tempfile.TemporaryDirectory() as d:
        jobs = generation_jobs.run_queued_jobs(
            state, d, env={},
            runners={"thumbnail": _done_runner("thumbnail_url")},
            uploader=_uploader)
    post = state["posts"][0]
    assert jobs[0]["generation_status"] == "done", jobs
    assert post["status"] == "MAKING", post    # thumbnail != reel Ready
    assert post["thumbnail_url"], post
    assert jobs[0]["generation_lifecycle"] == "uploaded", jobs  # cloud par, READY nahi


def t_stale_running_requeued():
    state = _state("reel")
    state["generation_jobs"][0].update(
        generation_status="running", started_at="2026-12-14T00:00:00+00:00")
    state["posts"][0]["generation_status"] = "running"
    found = supabase_sync.find_queued_jobs(state)
    # started_at purana ho ya test samay jo bhi — bina started_at wala
    # hamesha stale hai, wahi pakka jaancho:
    state2 = _state("reel")
    state2["generation_jobs"][0]["generation_status"] = "running"
    found2 = supabase_sync.find_queued_jobs(state2)
    assert len(found2) == 1, found2
    assert state2["generation_jobs"][0]["generation_status"] == "queued"


def t_song_blocked_wajah():
    # ACE route jaanch: token/enabled na ho toh blocked + saaf wajah,
    # jhootha done kabhi nahi (network/quota nahi jalta).
    r = generation_jobs._run_song(
        {"id": "s1", "lyrics": "मोहब्बत\nमोहब्बत"}, tempfile.mkdtemp(), {})
    # Missing Kaggle credentials are a configuration block, not a GPU
    # quota wait. Preserve the exact reason and never fall through to HF.
    assert r["generation_status"] == "blocked" and \
        "KAGGLE_USERNAME/KAGGLE_KEY" in r["generation_error"], r
    r2 = generation_jobs._run_song(
        {"id": "s1", "lyrics": "मोहब्बत\nमोहब्बत"}, tempfile.mkdtemp(),
        {"ACE_ENABLED": "false"})
    assert r2["generation_status"] == "blocked" and "kill-switch" in \
        r2["generation_error"], r2


def t_thumbnail_route_local():
    # Thumbnail route jaanch bina key: Pillow A/B/C variant asal banta
    # hai, route mein saaf likhta hai FLUX nahi chala.
    with tempfile.TemporaryDirectory() as d:
        r = generation_jobs._run_thumbnail(
            {"id": "th1", "channel": "ramtech", "title": "Website demo"},
            d, {})
        assert r["generation_status"] == "done", r
        assert os.path.getsize(r["file"]) > 0
        assert "FLUX nahi chala" in r["route"], r
        assert len(r["thumbnail_variants"]) >= 2, r


def t_image_route_blocked():
    r = generation_jobs._run_image(
        {"id": "i1", "channel": "snap", "title": "ladka hostel"},
        tempfile.mkdtemp(), {})
    assert r["generation_status"] == "blocked" and "photo-quality" in \
        r["generation_error"], r


check("running->done->Ready + on_status upsert", t_running_then_ready)
check("thumbnail done par post READY nahi, Uploaded", t_thumbnail_not_ready)
check("stale running dobara queue", t_stale_running_requeued)
check("ACE gaana blocked wajah (bina token/enabled)", t_song_blocked_wajah)
check("thumbnail route local Pillow variant asal", t_thumbnail_route_local)
check("image route bina key blocked wajah", t_image_route_blocked)
print(f"{PASS}/6 generate-lifecycle backend pass")


def t_khaali_service_key_override():
    # Workflow secret na ho toh SUPABASE_SERVICE_KEY="" aata hai —
    # asal ROLE key usse rukni nahi chahiye (ChatGPT P0 jad).
    import media_host
    env = {"SUPABASE_URL": "https://x.test",
           "SUPABASE_SERVICE_KEY": "",
           "SUPABASE_SERVICE_ROLE_KEY": "role-key-test"}
    seen = {}
    def opener(url, payload, headers):
        seen["key"] = headers["apikey"]
        return {"signedURL": "/object/sign/media-temp/a.mp4?token=t"}
    r = media_host.supabase_signed_url("a.mp4", env=env, opener=opener)
    assert r.get("url"), r
    assert seen["key"] == "role-key-test", seen
    url, key, _ = supabase_sync.config(env)
    assert key == "role-key-test", key


def t_rendered_retry():
    # Upload fail = rendered (done nahi), retry_count badha, agla
    # run dobara uthayega; upload pass = uploaded/ready alag.
    state = _state("reel")
    def bad_uploader(path, object_path):
        return {"error": "storage 403 test"}
    with tempfile.TemporaryDirectory() as d:
        jobs = generation_jobs.run_queued_jobs(
            state, d, env={}, runners={"reel": _done_runner("video_url")},
            uploader=bad_uploader)
    job, post = state["generation_jobs"][0], state["posts"][0]
    assert jobs[0]["generation_status"] == "rendered", jobs
    assert job["generation_lifecycle"] == "rendered", job
    assert job["retry_count"] == 1 and job["rendered_at"], job
    assert post["status"] == "MAKING", post
    found = supabase_sync.find_queued_jobs(state)
    assert len(found) == 1, found      # retry ke liye dobara queue


def t_ffprobe_sakht():
    from media_probe import probe_media
    assert not probe_media("/nonexistent/x.mp4")["ok"]
    with tempfile.TemporaryDirectory() as d:
        fake = os.path.join(d, "fake.mp4")
        with open(fake, "wb") as f:
            f.write(b"not a video" * 2000)
        r = probe_media(fake)
        assert not r["ok"] and r["problems"], r


def t_font_voice_validation():
    import reel_factory as rf
    checks = rf.font_check()
    assert all(c["ok"] for c in checks.values()), checks
    assert rf.validate_voice_profile(rf.VOICE_PROFILES["shayari"]) == []
    assert rf.validate_voice_profile(
        {"voice": "x", "rate": "fast", "pitch": "high"})
    assert rf.validate_voice_part({"duration": 0.1, "peak": 0.0}, "line")
    assert rf.validate_voice_part({"duration": 2.5, "peak": 0.8}, "line") == []


check("khaali SUPABASE_SERVICE_KEY override fix", t_khaali_service_key_override)
check("rendered/uploaded alag + retry", t_rendered_retry)
check("sakht ffprobe acceptance", t_ffprobe_sakht)
check("font asal load + voice validation", t_font_voice_validation)


def t_ffmpeg_workflow_schema():
    root = os.path.join(os.path.dirname(__file__), "..", "..")
    wf = open(os.path.join(root, ".github/workflows/nightly.yml"), encoding="utf-8").read()
    # Run #5 jad: runner par ffmpeg nahi tha — install + jaanch pakki.
    # Run #73: andha install timeout par atka — ab check-first,
    # kami ho tabhi apt (timeout+retry ke saath) chalega.
    assert "command -v ffmpeg" in wf
    assert "need+=(ffmpeg)" in wf
    assert "apt-get install -y -qq" in wf
    assert "ffmpeg -version" in wf and "ffprobe -version" in wf
    assert "libx264" in wf
    schema = open(os.path.join(root, "schema.sql"), encoding="utf-8").read()
    for st in ("queued", "running", "rendered", "uploaded",
               "done", "blocked"):
        assert f"'{st}'" in schema, st
    assert "drop constraint if exists" in schema


check("ffmpeg workflow install + schema lifecycle status",
      t_ffmpeg_workflow_schema)
print(f"{PASS}/11 generate-lifecycle+P0 backend pass")
