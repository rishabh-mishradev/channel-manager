"""Run #53 jad fix test (19 Dec 2026).

Jad: MP4 bane, gaana WAV bana QA pass, phir bhi gate fail
approval_ready=2 preview_ready=0, ace-song artifact 356 bytes.
- nightly.yml ACE copy shart audio-ext thi, song primary teaser
  MP4 hai -- WAV/MP3/long copy hi nahi; upload pattern mein .wav
  tha hi nahi.
- CRF17 encode: 60s song long ~46-72MB, bucket 50MB limit paar,
  upload fail, rendered, READY kabhi nahi.
- _preview_upload file missing par chup-chaap return, wajah kahin
  nahi; rendered (upload fail) par preview mauka hi nahi tha.
- MP3 derivative sirf WAV primary par; teaser primary par nahi.
- Gate wajah mein kaun si shart atki, ye dikhta hi nahi tha.
"""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import generation_jobs as gj
import nightly_run as nr
import supabase_sync as ss
from unittest.mock import patch

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
SHA = "a" * 64


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def test_ace_artifact_wav_pattern_aur_copy():
    yml = _read(".github/workflows/nightly.yml")
    assert "ace-out/**/*.mp3" in yml
    assert "ace-out/**/*.mp4" in yml
    # 17 Dec bloat faisla: WAV artifact band, saboot MP4+MP3+JSON
    assert "ace-out/**/*.wav" not in yml
    # copy logic song_outputs + job-dir MP3 dono uthaye
    assert 'j.get("song_outputs")' in yml
    assert '"*.mp3"' in yml
    assert '".mp4", ".mp3"' in yml


def test_final_encode_bitrate_cap():
    # Teesri trial: song maxrate duration hisaab se (44MiB
    # lakshya, upar seema 5M) — purana sthir "5M" wala daava gaya.
    src = _read("pipeline/song_video.py")
    assert '"-maxrate", str(_mr)' in src
    assert "5_000_000" in src
    src = _read("pipeline/reel_factory.py")
    assert '"-maxrate", str(_mr)' in src
    assert "5_000_000" in src


def test_preview_file_missing_wajah_likhi():
    result = {"generation_status": "blocked",
              "generation_error": "quality gate fail",
              "file": "/nahi/hai/video.mp4"}
    out = gj._preview_upload(result, {"id": "x1"}, "reel",
                             tempfile.mkdtemp(), {},
                             lambda p, o, bucket=None: {"url": "https://e.com/x"})
    assert "preview media nahi bani" in out["generation_error"], out
    assert out["preview_upload_error"], out


def test_rendered_upload_fail_preview_doosra_mauka():
    # Primary upload 3 retry fail, preview upload safal -- media
    # Approval card tak pahunche, package pura ho toh done.
    with tempfile.TemporaryDirectory() as td:
        fpath = os.path.join(td, "video.mp4")
        with open(fpath, "wb") as fh:
            fh.write(b"\x00" * 2048)
        calls = {"n": 0}

        def uploader(path, object_path, bucket=None):
            calls["n"] += 1
            if calls["n"] <= 3:
                return {"error": "transient network fail"}
            return {"url": "https://example.com/video.mp4",
                    "bucket": "media-temp",
                    "object_path": object_path,
                    "remote_verified": True,
                    "remote_size": os.path.getsize(path)}

        def runner(item, out_dir, env):
            return {"generation_status": "done", "file": fpath,
                    "artifact": "video.mp4",
                    "probe": {"ok": True}}

        # media_probe asal file maangega -- probe gate bypass ke
        # liye kind thumbnail rakho (image magic jaanch hai).
        with open(fpath, "wb") as fh:
            fh.write(b"\xff\xd8\xff" + b"\x00" * 2048)
        item = {"id": "test-reel-snap", "channel": "snap",
                "generation_kind": "thumbnail"}
        out = gj.run_job(item, td, env={},
                         runners={"thumbnail": runner},
                         uploader=uploader)
        assert out["generation_status"] == "done", out
        assert out["media_url"].startswith("https://"), out
        assert out.get("approval_pending"), out


def test_bucket_limit_se_badi_file_saaf_wajah():
    client = ss.SupabaseState.__new__(ss.SupabaseState)
    client.env = {}
    client.url = "https://example.supabase.co"
    client._key = "test"
    with tempfile.TemporaryDirectory() as td:
        big = os.path.join(td, "long.mp4")
        with open(big, "wb") as fh:
            fh.seek(51 * 1024 * 1024)
            fh.write(b"\x00")
        out = client.upload_media(big, "generation/x/long.mp4")
        assert "bucket limit" in out["error"], out
        assert "50MB" in out["error"], out


def test_gate_wajah_mein_shart_haal():
    jobs = [
        {"channel": "snap", "kind": "reel",
         "generation_status": "rendered", "approval_pending": False,
         "package_ready": False, "remote_verified": False,
         "media_url": "", "error": "upload fail",
         "preview_upload_error": "preview file missing"},
        {"channel": "snap", "kind": "song",
         "generation_status": "rendered", "approval_pending": False,
         "package_ready": False, "error": "long upload fail",
         "song_outputs": {
             "teaser": {"upload_status": "uploaded"},
             "long": {"upload_status": "failed"},
             "mp3": {"upload_status": "uploaded"}}},
    ]
    v = nr.gate_verdict({"proof_bundle_required": True,
                         "generation_jobs": jobs,
                         "supabase": {"synced": True}})
    assert v["verdict"] == "fail", v
    assert "approval_pending=False" in v["wajah"], v
    assert "media_url=nahi" in v["wajah"], v
    assert "preview_error=preview file missing" in v["wajah"], v
    assert "outputs=teaser:uploaded,long:failed,mp3:uploaded" \
        in v["wajah"], v


def test_mp3_derivative_teaser_primary_par_bhi():
    src = _read("pipeline/generation_jobs.py")
    assert 'result.get("audio_file")' in src
    assert "_audio_master" in src


def test_novelty_rejected_media_approval_preview_bani_rahe():
    import media_probe

    with tempfile.TemporaryDirectory() as td:
        media = os.path.join(td, "reel.mp4")
        with open(media, "wb") as fh:
            fh.write(b"\x00" * 2048)
        state = {
            "noveltyLedger": [],
            "posts": [{
                "id": "post-1", "channel": "editing", "status": "READY",
                "generation_status": "queued", "generation_kind": "reel",
                "media_url": "https://old.example/reel.mp4",
            }],
            "generation_jobs": [{
                "id": "job-1", "post_id": "post-1", "channel": "editing",
                "generation_status": "queued", "generation_kind": "reel",
                "title": "Fresh reel",
            }],
        }

        def runner(item, out_dir, env):
            return {"generation_status": "done", "file": media,
                    "artifact": "reel.mp4", "probe": {"ok": True}}

        def uploader(path, object_path, bucket=None):
            return {"url": "https://example.com/reel.mp4",
                    "bucket": "media-temp", "object_path": object_path,
                    "remote_verified": True,
                    "remote_size": os.path.getsize(path)}

        with patch("novelty_integration.reserve_before_generation",
                   return_value={"ok": True, "reservation_id": "r1",
                                 "lease_version": 1, "candidate": {}}), \
                patch.object(gj, "_media_audio_novelty_gate",
                             return_value={"ok": False, "status": "waiting",
                                           "wajah": "media too similar"}), \
                patch.object(media_probe, "probe_media",
                             return_value={"ok": True, "duration": 4.0}):
            rows = gj.run_queued_jobs(
                state, td, env={}, runners={"reel": runner},
                uploader=uploader)

        post = state["posts"][0]
        job = state["generation_jobs"][0]
        # novelty regen ke baad queued resume, preview surakshit
        assert rows[0]["generation_status"] == "queued", rows
        assert rows[0]["preview_only"] is True, rows
        assert rows[0]["approval_pending"] is False, rows
        assert post["status"] == "MAKING", post
        assert post["preview_only"] is True, post
        assert post["media_url"] == "https://example.com/reel.mp4", post
        assert "approval_pending" not in post, post
        assert job["preview_only"] is True, job
        assert job["media_url"] == post["media_url"], job


if __name__ == "__main__":
    fns = [(k, v) for k, v in sorted(globals().items())
           if k.startswith("test_") and callable(v)]
    for name, fn in fns:
        fn()
        print("PASS", name)
    print(f"{len(fns)}/{len(fns)} pass")
