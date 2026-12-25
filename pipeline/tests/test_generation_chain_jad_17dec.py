"""17 Dec generation chain jad-fix: topic se Approval tak mock chain.

Quota nahi jalti: photo route, uploader, song runner sab fixture.
Saboot: photo READY (Cloudflare-only, 6 lyric line), gaana teaser+long
MP4 + MP3 READY package, flaky upload retry, MP3 gayab = READY nahi,
blocked photo dobara queue, render idempotent, nightly gate waiting
par laal nahi, song signed URL renew.
Posting taale band — yahan kuch post/approve nahi hota.
"""
import hashlib
import io
import os
import random
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

LINES6 = "\n".join([
    "Abhi shok ke liye likhta hu", "Kabhi jarurat ban jayegi",
    "Aaj lafzon mein bayaan karta hoon",
    "Kal yehi mohabbat ban jayegi",
    "Teri yaadon ka sahara hai", "Dil ko yehi kinara hai"])


def _photo_bytes(seed, w=768, h=1344):
    from PIL import Image, ImageDraw
    random.seed(seed)
    # Structured scene (aasmaan/zameen/aakritiyan) — pure noise ka
    # average gray hokar solid fingerprint ban jata tha.
    im = Image.new("RGB", (w, h), (90, 140, 200))
    d = ImageDraw.Draw(im)
    d.rectangle([0, h * 0.6, w, h], fill=(60, 110, 50))
    d.ellipse([w * 0.65, h * 0.08, w * 0.9, h * 0.22],
              fill=(250, 210, 80))
    for _ in range(60):
        x, y = random.randint(0, w - 80), random.randint(0, h - 80)
        d.rectangle([x, y, x + random.randint(20, 90),
                     y + random.randint(20, 90)],
                    fill=(random.randint(0, 255),
                          random.randint(0, 255),
                          random.randint(0, 255)))
    d.rectangle([w * 0.4, h * 0.35, w * 0.6, h * 0.75],
                fill=(40, 30, 60))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=90)
    return buf.getvalue()


def _uploader_factory(flaky=0):
    calls = {"n": 0}

    def uploader(path, object_path, bucket=None):
        calls["n"] += 1
        if calls["n"] <= flaky:
            return {"error": "storage HTTP 503 transient"}
        return {"url": "https://example.supabase.co/storage/v1/object/"
                       "sign/media-temp/" + object_path + "?token=x",
                "bucket": bucket or "media-temp",
                "object_path": object_path, "remote_verified": True,
                "remote_size": os.path.getsize(path)}
    return uploader, calls


def _mp4(path, w, h, color):
    src = (f"testsrc2=s={w}x{h}:r=24:d=3.5" if color == "navy"
           else f"mandelbrot=s={w}x{h}:r=24")
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", src,
         "-t", "3.5",
         "-f", "lavfi", "-i", "anoisesrc=color=pink:duration=3.5:amplitude=0.4",
         "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-c:a", "aac", path],
        check=True, capture_output=True, timeout=120)


def main():
    import channel_formats
    import gen_images
    import generation_jobs as gj
    import nightly_run
    import supabase_sync

    env = {"CLOUDFLARE_ACCOUNT_ID": "test-account",
           "CLOUDFLARE_API_TOKEN": "test-token-12345678",
           "PHOTO_RETRY_SLEEP_SECONDS": "0",
           "UPLOAD_RETRY_SLEEP_SECONDS": "0",
           "POSTING_ENABLED": "false",
           "POSTING_NOT_BEFORE": "2026-12-17"}

    # --- 1. Cloudflare-only photo, 6 lyric line -> READY ---
    # 17 Dec faisla: photo sirf Cloudflare. 6 line caption
    # 4-line seema par blocked wala fix barkarar.
    orig_routes = gen_images.ROUTES
    gen_images.ROUTES = [("cloudflare", lambda scene, w=768, h=1344, seed=42:
                          _photo_bytes(seed, w, h))]
    import reel_factory as _rf_mock
    _orig_produce_mock = _rf_mock.produce_visual_reviews_detailed
    _rf_mock.produce_visual_reviews_detailed = lambda *a, **k: ([{
        "line_id": 0, "line": a[1][0], "image_sha256": "a" * 64,
        "subject_match": True, "photorealistic": True,
        "face_status": "uncropped", "detail_ok": True, "natural_appearance": True, "anatomy_ok": True, "text_free": True,
        "natural_appearance": True, "anatomy_ok": True,
        "text_free": True,
        "route": "gemini", "reason": ""}], "")
    try:
        with tempfile.TemporaryDirectory() as td:
            state = {
                "posts": [{
                    "id": "post-photo-jad", "channel": "snap",
                    "status": "SCRIPT", "generation_status": "queued",
                    "kind": "photo_post",
                    "generation_kind": "photo_post",
                    "title": "Yaadon wali photo", "lyrics": LINES6,
                    "image_prompt": "young Indian man at rainy bus "
                                    "stop, real-life photograph"}],
                "generation_jobs": [], "noveltyLedger": [],
                "mediaFingerprints": [], "assetRegistry": []}
            uploader, _ = _uploader_factory(flaky=1)  # pehla upload fail
            out = gj.run_queued_jobs(state, td, env=env,
                                     uploader=uploader)
            assert out[0]["generation_status"] == "done", out
            post = state["posts"][0]
            assert post["status"] == "READY", post
            assert post["image_route"] == "cloudflare", post
            assert post["image_model"] == "flux-2-klein-4b", post
            assert 1 <= len(post["photo_caption_lines"]) <= 4, post
            assert post["approval_pending"]["probe_ok"] is True, post
            print("PASS cloudflare photo 6-line lyrics READY, model proof,",
                  "flaky upload retry")
    finally:
        gen_images.ROUTES = orig_routes
        _rf_mock.produce_visual_reviews_detailed = _orig_produce_mock

    # --- 2. Gaana package: teaser+long MP4 + MP3 -> READY ---
    with tempfile.TemporaryDirectory() as td:
        teaser = os.path.join(td, "teaser.mp4")
        long_ = os.path.join(td, "long.mp4")
        mp3 = os.path.join(td, "gaana.mp3")
        _mp4(teaser, 1080, 1920, "navy")
        _mp4(long_, 1920, 1080, "maroon")
        _visual = os.path.join(td, "line-photo.jpg")
        open(_visual, "wb").write(_photo_bytes(99))
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                        "-i", "anoisesrc=color=brown:duration=3.5:amplitude=0.4",
                        "-codec:a", "libmp3lame", mp3],
                       check=True, capture_output=True, timeout=60)

        def song_runner(item, out_dir, env_):
            def entry(path, kind):
                data = open(path, "rb").read()
                return {"file": path, "artifact": os.path.basename(path),
                        "kind": kind, "platform": "approval",
                        "sha256": hashlib.sha256(data).hexdigest(),
                        "bytes": len(data), "duration_sec": 3.5,
                        "probe": {"ok": True}}
            return {"generation_status": "done", "file": teaser,
                    "artifact": "teaser.mp4", "route": "ace-kaggle",
                    "probe": {"ok": True}, "audio_file": mp3,
                    "photo_manifest": [{"path": _visual, "line_id": 0,
                                        "route": "cloudflare",
                                        "status": "ready"}],
                    "song_package": {"song_master_id": item["id"],
                                     "publishing_permission": False},
                    "song_outputs": {
                        "teaser": entry(teaser, "song_teaser"),
                        "long": entry(long_, "song_long"),
                        "mp3": entry(mp3, "song_mp3")}}

        state = {
            "posts": [{
                "id": "post-song-jad", "channel": "snap",
                "status": "SCRIPT", "generation_status": "queued",
                "kind": "reel", "generation_kind": "reel",
                "reel_kind": "song", "title": "Yaadon wala gaana",
                "script": LINES6, "lyrics": LINES6}],
            "generation_jobs": [], "noveltyLedger": [],
            "mediaFingerprints": [], "assetRegistry": []}
        uploader, calls = _uploader_factory(flaky=2)
        out = gj.run_queued_jobs(state, td, env=env,
                                 runners={"reel": song_runner},
                                 uploader=uploader)
        assert out[0]["generation_status"] == "done", out
        post = state["posts"][0]
        assert post["status"] == "READY", post
        assert post.get("package_ready") is True, post
        for key in ("teaser", "long", "mp3"):
            o = post["song_outputs"][key]
            assert o["media_url"].startswith("https://"), (key, o)
            assert o["upload_status"] == "uploaded", (key, o)
            assert o["remote_verified"] is True, (key, o)
        assert post["approval_pending"]["package_ready"] is True, post
        print("PASS gaana teaser+long+MP3 READY package, upload calls",
              calls["n"])

        # --- 3. MP3 gayab -> audio master se derivative, package READY ---
        def no_mp3_runner(item, out_dir, env_):
            r = song_runner(item, out_dir, env_)
            del r["song_outputs"]["mp3"]
            return r
        state2 = {
            "posts": [{
                "id": "post-song-nomp3", "channel": "snap",
                "status": "SCRIPT", "generation_status": "queued",
                "kind": "reel", "generation_kind": "reel",
                "reel_kind": "song", "title": "Adhoora gaana dusra",
                "script": "bilkul alag shabd yahan hain dost",
                "lyrics": "bilkul alag shabd yahan hain dost"}],
            "generation_jobs": [], "noveltyLedger": [],
            "mediaFingerprints": [], "assetRegistry": []}
        uploader2, _ = _uploader_factory()
        # Nayi per-night seema (ACE_SONGS_PER_NIGHT=1) ginati env
        # mein _SONGS_RUN_CARRY se rakhti hai taaki ek hi raat ke
        # doosre pass (nightly_run same env dobara deta hai) mein
        # cap reset hokar doosra gaana quota na jalaye. Upar wala
        # gaana isiliye carry=1 chhod gaya — ginati sahi hai.
        assert env.get("_SONGS_RUN_CARRY") == "1", env
        # state2 alag scenario/raat hai, doosra pass nahi — carry
        # saaf karke taaza env do, warna seema sahi taur par
        # is gaane ko queued rakhegi.
        env2 = {k: v for k, v in env.items()
                if not k.startswith("_")}
        out2 = gj.run_queued_jobs(state2, td, env=env2,
                                  runners={"reel": no_mp3_runner},
                                  uploader=uploader2)
        post2 = state2["posts"][0]
        assert out2[0]["generation_status"] == "done", out2
        assert post2["status"] == "READY", post2
        assert post2["package_ready"] is True, post2
        mp3 = post2["song_outputs"]["mp3"]
        assert mp3["upload_status"] == "uploaded", mp3
        assert mp3["remote_verified"] is True, mp3
        assert mp3["media_url"].startswith("https://"), mp3
        print("PASS missing MP3 rebuilt from master; package READY")

    # --- 4. Blocked photo (novelty commit) dobara queue, post par bhi ---
    state = {"posts": [{
        "id": "post-photo-blocked", "channel": "snap",
        "status": "SCRIPT", "generation_status": "blocked",
        "kind": "photo_post", "generation_kind": "photo_post",
        "generation_error": "novelty commit fail: record failed",
        "retry_count": 0, "title": "Blocked photo",
        "lyrics": LINES6, "image_prompt": "real photo bus stop"}],
        "generation_jobs": []}
    queued = supabase_sync.find_queued_jobs(state)
    assert queued and queued[0]["item"]["id"] == "post-photo-blocked", queued
    print("PASS blocked photo post dobara queue (novelty commit wajah)")

    # --- 5. Render idempotent: apna render dobara reject nahi ---
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, "src.jpg")
        open(src, "wb").write(_photo_bytes(7))
        r1 = channel_formats.render_photo_post(
            photo_path=src, caption="Abhi shok ke liye likhta hu",
            channel="snap", output_dir=td,
            source_prompt="real-life photograph bus stop",
            seen_hashes=[])
        assert r1["status"] == "ok", r1
        r2 = channel_formats.render_photo_post(
            photo_path=src, caption="Abhi shok ke liye likhta hu",
            channel="snap", output_dir=td,
            source_prompt="real-life photograph bus stop",
            seen_hashes=[])
        assert r2["status"] == "ok", r2
        assert r2["output_path"] == r1["output_path"], (r1, r2)
        print("PASS render retry idempotent, duplicate blocked nahi")

    # --- 6. Nightly gate: waiting laal nahi, blocked-only laal ---
    # 4th trial C5 ka naya sach: done job Approval tak pahuncha
    # ho (approval_pending) tabhi pass — done par Approval/
    # preview dono khaali = jhootha green, gate fail. Isliye
    # fixture photo done ke saath approval_pending deta hai.
    # 24 Dec A11: approval_ready ke liye https media_url bhi
    # lazmi hai (bina media READY ginati jhoothi thi).
    g = nightly_run.gate_verdict({"generation_jobs": [
        {"generation_status": "WAITING_FOR_LYRIC_ALIGNMENT",
         "kind": "song", "song_wait_status": "WAITING_FOR_LYRIC_ALIGNMENT"},
        {"generation_status": "done", "artifact": "photo.jpg",
         "approval_pending": True, "package_ready": True,
         "remote_verified": True,
         "media_url": "https://cdn.example/photo.jpg"}]})
    assert g["exit_code"] == 0 and g["mp4_required"] is False, g
    g = nightly_run.gate_verdict({"generation_jobs": [
        {"generation_status": "waiting", "kind": "song"}]},
        event="workflow_dispatch")
    assert g["exit_code"] == 0 and g["verdict"] == "waiting", g
    g = nightly_run.gate_verdict({"generation_jobs": [
        {"generation_status": "blocked", "kind": "photo_post"}]})
    assert g["exit_code"] == 1, g
    print("PASS nightly gate waiting=pass, blocked-only=fail")

    # --- 7. Song signed URL renew (long+MP3 player zinda) ---
    state = {"posts": [{
        "id": "post-renew", "media_url": "https://example.supabase.co/"
        "storage/v1/object/sign/media-temp/generation/x/teaser.mp4"
        "?token=old",
        "media_bucket": "media-temp",
        "media_path": "generation/x/teaser.mp4",
        "media_expires_at": "2020-01-01T00:00:00+00:00",
        "song_outputs": {
            "long": {"media_url": "https://old/long?token=old",
                     "media_bucket": "media-temp",
                     "media_path": "generation/x/long.mp4"},
            "mp3": {"media_url": "https://old/mp3?token=old",
                    "media_bucket": "media-temp",
                    "media_path": "generation/x/gaana.mp3"}}}],
        "generation_jobs": []}

    def signer(bucket, path):
        return {"url": "https://example.supabase.co/storage/v1/object/"
                       f"sign/{bucket}/{path}?token=new"}
    out = supabase_sync.renew_signed_urls(state, signer)
    post = state["posts"][0]
    assert "token=new" in post["media_url"], post
    assert "token=new" in post["song_outputs"]["long"]["media_url"], post
    assert "token=new" in post["song_outputs"]["mp3"]["media_url"], post
    print("PASS song long+MP3 signed URL renew", out)

    # --- 8. Upload quota par retry nahi ---
    calls = {"n": 0}

    def quota_uploader(path, object_path, bucket=None):
        calls["n"] += 1
        return {"error": "HTTP 429 quota khatm"}
    with tempfile.TemporaryDirectory() as td:
        f = os.path.join(td, "x.mp3")
        open(f, "wb").write(b"x" * 100)
        up = gj._upload_with_retry(quota_uploader, f, "generation/x/x.mp3",
                                   None, env)
        assert calls["n"] == 1 and "429" in up["error"], (calls, up)
    print("PASS quota upload retry nahi, intezaar")

    print("SAB PASS — chain topic se Approval tak mock mein chali")


if __name__ == "__main__":
    main()
