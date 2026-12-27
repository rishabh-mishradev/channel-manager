"""Gehri jaanch fix (17 Dec shaam, dusra push = aakhri push):
1. Atke blocked/vocal/alignment job fix ke baad khud dobara queue
   (seema + din mein ek baar; duplicate/legacy kabhi nahi).
2. MP3 Approval kadi: blocked preview mein MP3 audio_url bache,
   audio-only song READY nahi bane, signed URL renewal MP3 player
   ko WAV se overwrite na kare.
3. Model preflight: mara model models-list se pehle pakda jaye.
4. Photo dead-route 404/429 + CF auth/quota par flux-1 quota na
   jale; Whisper 404 par large-v3 fallback.
Chalao: python pipeline/tests/test_gehri_jaanch_17dec.py"""
import os
import sys
import unittest
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import gen_images
import model_preflight
import supabase_sync as ss


def _state(job):
    return {"posts": [], "generation_jobs": [job]}


class BlockedResumeTest(unittest.TestCase):
    def test_42_song_vocal_blocked_resume(self):
        # Run68 niyam: purana hafta resume nahi; isliye job
        # current week ka rakha hai (W51/W52 hardcode nahi).
        import datetime as _dt
        # Hafta IST se banta hai; UTC date Somvaar 00:00-05:30 IST
        # mein pichhla hafta deti hai (28 Dec 2026 jad).
        _ist = _dt.datetime.now(
            _dt.timezone(_dt.timedelta(hours=5, minutes=30)))
        _iso = _ist.isocalendar()
        _wk = f"{int(_iso[0])}-W{int(_iso[1]):02d}"
        job = {"id": f"snap-song-{_wk}", "kind": "song",
               "generation_kind": "song", "generation_status": "blocked",
               "generation_error": "gaana 3 baar vocal/lyric jaanch "
               "fail — line 0 mein mile shabd bahut kam (3/6)"}
        out = ss.find_queued_jobs(_state(job))
        self.assertEqual([o["item"]["id"] for o in out],
                         [f"snap-song-{_wk}"])
        self.assertEqual(job["fix_resume_count"], 1)

    def test_reel_visual_review_404_resume(self):
        job = {"id": "r1", "generation_kind": "reel",
               "generation_status": "blocked",
               "generation_error": "render failed after 2 attempts: "
               "quality gate: exact-image visual review missing; "
               "gemini HTTP 404"}
        self.assertEqual(len(ss.find_queued_jobs(_state(job))), 1)

    def test_legacy_signature_kabhi_resume_nahi(self):
        job = {"id": "p1", "generation_kind": "photo_post",
               "generation_status": "blocked",
               "generation_error": "legacy signature match: script+hook "
               "purane job x se takraya"}
        self.assertEqual(ss.find_queued_jobs(_state(job)), [])
        self.assertEqual(job["generation_status"], "blocked")

    def test_waiting_alignment_resume_lyrics_nahi(self):
        job = {"id": "s1", "generation_kind": "song",
               "generation_status": "WAITING_FOR_LYRIC_ALIGNMENT",
               "generation_error": ""}
        self.assertEqual(len(ss.find_queued_jobs(_state(job))), 1)
        job2 = {"id": "s2", "generation_kind": "song",
                "generation_status": "WAITING_FOR_LYRICS",
                "generation_error": "lyrics nahi"}
        self.assertEqual(ss.find_queued_jobs(_state(job2)), [])

    def test_seema_aur_din_mein_ek_baar(self):
        job = {"id": "s3", "generation_kind": "song",
               "generation_status": "blocked",
               "generation_error": "vocal jaanch fail",
               "fix_resume_count": 2}
        self.assertEqual(ss.find_queued_jobs(_state(job)), [])
        job["fix_resume_count"] = 1
        job["fix_resumed_on"] = ss._now_iso()[:10]
        self.assertEqual(ss.find_queued_jobs(_state(job)), [])


class Mp3ApprovalTest(unittest.TestCase):
    def test_blocked_preview_mp3_audio_url_bache(self):
        state = {"posts": [{"id": "post1", "status": "SCRIPT",
                            "generation_kind": "song"}],
                 "generation_jobs": [{"id": "job1", "post_id": "post1",
                                      "generation_kind": "song"}]}
        ss.apply_job_result(state, "job1", {
            "kind": "song", "generation_status": "blocked",
            "preview_only": True,
            "generation_error": "vocal jaanch fail",
            "song_outputs": {"mp3": {
                "artifact": "gaana.mp3",
                "media_url": "https://x.example/gaana.mp3?token=1",
                "upload_status": "uploaded",
                "remote_verified": True}}})
        post = state["posts"][0]
        self.assertEqual(post["audio_url"],
                         "https://x.example/gaana.mp3?token=1")
        self.assertTrue(post["preview_only"])
        self.assertNotEqual(post["status"], "READY")

    def test_audio_only_song_ready_nahi(self):
        sha = "sha256-" + "a" * 64
        state = {"posts": [{"id": "post1", "status": "MAKING",
                            "generation_kind": "song"}],
                 "generation_jobs": [{"id": "job1", "post_id": "post1",
                                      "generation_kind": "song"}]}
        ss.apply_job_result(state, "job1", {
            "kind": "song", "generation_status": "done",
            "media_url": "https://x.example/gaana.mp3?token=1",
            "audio_url": "https://x.example/gaana.mp3?token=1",
            "media_sha256": sha, "media_bytes": 100,
            "remote_verified": True,
            "approval_pending": {"status": "pending",
                                 "probe_ok": True},
            "song_outputs": {"mp3": {
                "artifact": "gaana.mp3",
                "media_url": "https://x.example/gaana.mp3?token=1",
                "upload_status": "uploaded",
                "remote_verified": True}}})
        self.assertNotEqual(state["posts"][0]["status"], "READY")
        self.assertIn("song package",
                      state["posts"][0]["ready_blocked_wajah"])

    def test_signed_url_mp3_wav_se_overwrite_nahi(self):
        item = {"id": "job1",
                "media_bucket": "media-temp",
                "media_path": "generation/s1/gaana.wav",
                "media_url": "https://h.example/media-temp/generation/"
                             "s1/gaana.wav?token=old",
                "audio_url": "https://h.example/media-temp/generation/"
                             "s1/gaana.mp3?token=old",
                "video_url": "https://h.example/media-temp/generation/"
                             "s1/long.mp4?token=old",
                "media_expires_at": "2020-01-01T00:00:00+00:00",
                "song_outputs": {
                    "mp3": {"media_bucket": "media-temp",
                            "media_path": "generation/s1/gaana.mp3",
                            "media_url": "https://h.example/media-temp/"
                                         "generation/s1/gaana.mp3"
                                         "?token=old"},
                    "long": {"media_bucket": "media-temp",
                             "media_path": "generation/s1/long.mp4",
                             "media_url": "https://h.example/media-temp/"
                                          "generation/s1/long.mp4"
                                          "?token=old"}}}
        state = {"posts": [], "generation_jobs": [item]}

        def signer(bucket, path):
            return {"url": f"https://h.example/{bucket}/{path}"
                           "?token=new"}

        # _validate_url_host asal host jaanchta hai — test mein
        # example host ko guzarne do, renewal tark hi parakh hai.
        orig = ss._validate_url_host
        ss._validate_url_host = lambda u: True
        try:
            out = ss.renew_signed_urls(state, signer)
        finally:
            ss._validate_url_host = orig
        self.assertGreaterEqual(out["renewed"], 1)
        self.assertIn("gaana.mp3?token=new", item["audio_url"])
        self.assertIn("long.mp4?token=new", item["video_url"])
        self.assertIn("gaana.wav?token=new", item["media_url"])


class PreflightTest(unittest.TestCase):
    def test_mara_model_missing_pakda(self):
        names = model_preflight.extract_names(
            "gemini", {"models": [{"name": "models/gemini-3.5-flash-lite"}]})
        out = model_preflight.check_names(
            "gemini", ["gemini-3.5-flash-lite", "gemini-2.5-flash"],
            names)
        self.assertEqual(out[0]["status"], "ok")
        self.assertEqual(out[1]["status"], "missing")

    def test_bina_key_unverified_crash_nahi(self):
        # 18 Dec model-health: bina key models-list unverified,
        # live-call row dead + wajah; OpenRouter list public hai
        # isliye ok/missing aa sakta hai. Koi route alive sabit
        # nahi hona chahiye, crash bhi nahi.
        out = model_preflight.run({})
        self.assertTrue(out)
        for r in out:
            if r["provider"] == "openrouter" and "verified" not in r:
                self.assertIn(r["status"],
                              ("unverified", "ok", "missing"), r)
            elif "verified" in r:
                self.assertEqual(r["status"], "dead", r)
                self.assertIsNot(r.get("verified"), True, r)
                self.assertTrue(r.get("wajah"), r)
            elif r["provider"] == "groq" and \
                    r["provider"] == "groq" and "http" in r:
                self.assertEqual(r["status"], "dead", r)
            else:
                self.assertEqual(r["status"], "unverified", r)


class DeadRouteTest(unittest.TestCase):
    def test_404_429_permanent(self):
        for code in (401, 402, 403, 404, 429):
            exc = urllib.error.HTTPError("https://x", code, "x", {}, None)
            self.assertTrue(gen_images._is_permanent(exc), code)
        exc = urllib.error.HTTPError("https://x", 500, "x", {}, None)
        self.assertFalse(gen_images._is_permanent(exc))

    def test_whisper_404_fallback_source(self):
        src = open(os.path.join(os.path.dirname(__file__), "..",
                                "whisper_captions.py"),
                   encoding="utf-8").read()
        self.assertIn("e.code in (400, 403, 404)", src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
