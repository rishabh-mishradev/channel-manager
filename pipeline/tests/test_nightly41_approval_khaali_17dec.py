"""Nightly #41 jad: SUCCESS par Approval khaali.
Waiting gaana media bana par upload nahi hota tha (run_job early
return), owner vocal review sun hi nahi sakta tha. Ab preview
upload + MP3, preview_only nishan, READY nahi. READY gate fail
wajah saaf. Gate wajah mein Approval/preview ginati."""
import os
import sys
import tempfile
import wave
import struct

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import generation_jobs as gj
import supabase_sync as ss
import nightly_run as nr


def _wav(path):
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100)
        frames = b"".join(struct.pack("<h", int(8000 * ((i % 100) / 100)))
                           for i in range(44100 * 2))
        w.writeframes(frames)


def main():
    with tempfile.TemporaryDirectory() as td:
        wav = os.path.join(td, "gaana.wav"); _wav(wav)
        uploads = []

        def uploader(path, object_path, bucket=None):
            uploads.append(object_path)
            return {"url": "https://example.supabase.co/storage/v1/object/sign/"
                           + object_path + "?token=x",
                    "bucket": bucket or "media-temp",
                    "object_path": object_path,
                    "remote_verified": True,
                    "remote_size": os.path.getsize(path)}

        def runner(item, out_dir, env):
            return {"generation_status": "waiting",
                    "song_wait_status": "WAITING_FOR_VOCAL_REVIEW",
                    "generation_error": "vocal jaanch pass nahi: lyric_score=0.70",
                    "file": wav, "artifact": "gaana.wav", "kind": "reel"}

        item = {"id": "snap-song-2026-W51", "channel": "snap",
                "generation_kind": "song_reel", "post_id": "post-1"}
        r = gj.run_job(item, td, env={}, runners={"reel": runner},
                       uploader=uploader)
        assert r["generation_status"] == "waiting", r
        assert r["preview_only"] is True, r
        assert r["media_url"].startswith("https://"), r
        assert r["audio_url"].endswith(".mp3?token=x"), r
        assert r["song_outputs"]["mp3"]["upload_status"] == "uploaded", r
        assert r["song_outputs"]["mp3"]["media_url"], r
        assert "approval_pending" not in r, r
        assert len(uploads) == 2, uploads
        print("PASS waiting gaana preview upload + MP3, READY nahi")

        state = {"posts": [{"id": "post-1", "channel": "snap",
                            "status": "MAKING", "title": "Gaana"}],
                 "generation_jobs": [{"id": "snap-song-2026-W51",
                                      "post_id": "post-1",
                                      "channel": "snap"}]}
        ss.apply_job_result(state, "snap-song-2026-W51", r)
        post = state["posts"][0]
        assert post["status"] == "MAKING", post
        assert post["preview_only"] is True, post
        assert post["audio_url"].endswith(".mp3?token=x"), post
        assert post["song_outputs"]["mp3"]["media_url"], post
        print("PASS apply: post MAKING + preview media Approval review ke liye")

        # Blocked preview media saaf nahi hoga, READY bhi nahi
        state2 = {"posts": [{"id": "post-1", "channel": "snap",
                             "status": "READY", "title": "Gaana",
                             "media_url": "https://old/x.mp4"}],
                  "generation_jobs": []}
        ss.apply_job_result(state2, "post-1", {
            "generation_status": "blocked", "kind": "reel",
            "preview_only": True,
            "media_url": "https://example.supabase.co/new.mp4",
            "video_url": "https://example.supabase.co/new.mp4",
            "generation_error": "visual review missing"})
        p2 = state2["posts"][0]
        assert p2["status"] == "MAKING", p2
        assert p2["media_url"].endswith("new.mp4"), p2
        assert p2["package_ready"] is False, p2
        print("PASS blocked preview media bacha, READY hata")

        # Done par proof adhoora -> ready_blocked_wajah saaf
        state3 = {"posts": [{"id": "post-1", "channel": "snap",
                             "status": "MAKING", "title": "Reel"}],
                  "generation_jobs": []}
        res3 = {"generation_status": "done", "kind": "reel",
                "media_url": "https://example.supabase.co/x.mp4",
                "video_url": "https://example.supabase.co/x.mp4"}
        ss.apply_job_result(state3, "post-1", res3)
        assert state3["posts"][0]["status"] == "MAKING", state3
        assert "remote_verified" in res3["ready_blocked_wajah"], res3
        assert "media_sha256" in res3["ready_blocked_wajah"], res3
        print("PASS READY gate fail wajah saaf:", res3["ready_blocked_wajah"])

        g = nr.gate_verdict({"generation_jobs": [
            {"generation_status": "waiting", "kind": "reel",
             "song_wait_status": "WAITING_FOR_VOCAL_REVIEW",
             "preview_only": True,
             "media_url": "https://example.supabase.co/x.mp3"}]},
            event="workflow_dispatch")
        assert g["exit_code"] == 0 and g["verdict"] == "waiting", g
        assert g["approval_ready"] == 0 and g["preview_ready"] == 1, g
        assert "Approval READY 0" in g["wajah"], g
        print("PASS gate wajah Approval/preview ginati:", g["wajah"])
    root = os.path.join(os.path.dirname(__file__), "..", "..")
    for rel in ("app.js", os.path.join("deploy", "app.js")):
        app = open(os.path.join(root, rel), encoding="utf-8").read()
        assert "isPreviewReview" in app, rel
        assert "p.preview_only===true" in app, rel
        assert "Preview review" in app, rel
    print("PASS app Approval preview card + approve hard-block")
    print("ALL PASS nightly41 approval khaali jad")


if __name__ == "__main__":
    main()
