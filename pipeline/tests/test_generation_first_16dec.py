"""Generation-first jaanch fix test (16 Dec 2026).

Rishabh order: Channel Manager ka asal kaam generation hai.
Fix: (1) nightly mein WEEKLY_QUEUE_ENABLED on, (2) weekly seed ke
saath asal rotating topic, (3) placeholder script render band,
(4) trending title nightly topic bane, (5) niche tag collect par.
"""
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import datetime

import weekly_queue
import generation_jobs


def week_plan():
    """Din-wise seed: poora hafta roz ke plan jod kar (14-20 Dec)."""
    plan = []
    state = {}
    for day in range(14, 21):
        now = datetime.datetime(2026, 12, day, 4, 0,
                                tzinfo=datetime.timezone.utc)
        weekly_queue.apply_weekly_plan(
            state, {"WEEKLY_QUEUE_ENABLED": "true"}, now)
    return state["posts"]


class TestWeeklySeedTopic(unittest.TestCase):
    def test_quota_cadence_16dec(self):
        self.assertEqual(weekly_queue._WEEKLY_TARGETS["editing"],
                         {"reels": 6, "photo_post": 2})
        self.assertEqual(weekly_queue._WEEKLY_TARGETS["ramtech"],
                         {"reels": 6, "photo_post": 2})
        self.assertEqual(weekly_queue._WEEKLY_TARGETS["snap"],
                         {"shayari": 3, "comedy": 3, "song_master": 1, "photo_post": 2})

    def test_seed_has_real_rotating_topic(self):
        plan = week_plan()
        # 19 video job + 6 photo_post = 25
        self.assertEqual(len(plan), 25)
        for job in plan:
            self.assertTrue(job["topic"].strip(), job["id"])
            self.assertNotIn("SEED PENDING", job["topic"])
        editing_topics = [j["topic"] for j in plan
                          if j["channel"] == "editing" and j["kind"] == "reels"]
        self.assertEqual(len(set(editing_topics)), 6)


class TestCadenceDays16Dec(unittest.TestCase):
    """Rishabh 16 Dec 13:15: Som-Shukra kul 3, Shanivaar kul 4
    (song long + IG short, Snap YT short nahi), Ravivaar sirf
    Snap short."""

    def test_cadence_days(self):
        plan = week_plan()
        snap_short = [j for j in plan if j["channel"] == "snap"
                      and j["kind"] in ("shayari", "comedy")]
        self.assertEqual(len(snap_short), 6)
        self.assertEqual(
            sorted(j["scheduled_weekday"] for j in snap_short),
            [0, 1, 2, 3, 4, 6])  # Shanivaar short nahi
        song = [j for j in plan if j["kind"] == "song_master"]
        self.assertEqual(len(song), 1)
        self.assertEqual(song[0]["scheduled_weekday"], 5)  # Shanivaar
        for ch in ("editing", "ramtech"):
            days = sorted(j["scheduled_weekday"] for j in plan
                          if j["channel"] == ch
                          and j["kind"] == "reels")
            self.assertEqual(days, [0, 1, 2, 3, 4, 5], ch)  # Sun rest


class TestPlaceholderNeverRenders(unittest.TestCase):
    def test_seed_placeholder_lines_cleared(self):
        item = {
            "id": "editing-reels-2026-W51-0", "channel": "editing",
            "generation_kind": "reel", "reel_kind": "editing",
            "seed_placeholder": True,
            "topic": "portrait photo colour grade before after",
            "script": "SEED PENDING — asal reels script abhi bana "
                      "nahi hai",
        }
        captured = {}

        def fake_script_lines(job, history=None, hook=None):
            captured["topic"] = job.get("topic")
            captured["lines"] = job.get("lines")
            return (["Ye thi raw photo", "Ye hai edited wali",
                     "Farak saaf dikh raha hai"], "test")

        def fake_render(job, lines, out_dir, audio_path=None):
            captured["render_lines"] = list(lines)
            return {"status": "blocked-quality",
                    "quality": {"reasons": ["test-stop"]},
                    "file": ""}

        with patch("reel_factory.script_lines", fake_script_lines), \
                patch("reel_factory.render_with_meta", fake_render):
            out = generation_jobs._run_reel(item, "/tmp", {})
        self.assertEqual(captured["topic"],
                         "portrait photo colour grade before after")
        self.assertFalse(captured["lines"])
        for ln in captured["render_lines"]:
            self.assertNotIn("SEED PENDING", ln)
        self.assertEqual(out["generation_status"], "blocked")


class TestReelRenderRetry(unittest.TestCase):
    def test_quality_gate_failure_regenerates_and_recovers(self):
        # Run #50 jad fix: quality fail par regeneration 3 koshish tak,
        # dusri koshish preview-ready ho toh reel done banta hai.
        import tempfile
        calls = []

        with tempfile.TemporaryDirectory() as td:
            mp4 = os.path.join(td, "reel.mp4")
            with open(mp4, "wb") as handle:
                handle.write(b"test render")

            def fake_render(job, lines, out_dir, audio_path=None):
                calls.append(1)
                if len(calls) == 1:
                    # 24 Dec B25: regen sirf visual/photo fail par
                    # hota hai (ghair-visual fail par photo dobara
                    # jalana band); fixture asal visual fail deta hai.
                    return {"status": "preview-blocked-quality",
                            "quality": {"reasons": [
                                "visual review: photo photorealistic "
                                "nahi, face detail fail"]}}
                return {"status": "preview-ready", "file": mp4,
                        "quality": {"reasons": []}}

            with patch("reel_factory.script_lines",
                       return_value=(["Test hook", "Test payoff"], "test")), \
                    patch("reel_factory.render_with_meta",
                          side_effect=fake_render), \
                    patch("media_probe.probe_media", return_value={
                        "ok": True, "width": 1080, "height": 1920,
                        "duration": 3.0}):
                out = generation_jobs._run_reel(
                    {"id": "retry-quality", "channel": "editing",
                     "topic": "test"}, td, {})

        self.assertEqual(len(calls), 2)
        self.assertEqual(out["generation_status"], "done")

    def test_two_render_failures_keep_each_reason(self):
        import tempfile
        calls = []

        def fake_render(job, lines, out_dir, audio_path=None):
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("ffmpeg temporary failure")
            # B25 ke baad regen visual fail par hi hota hai;
            # font/caption jaisi ghair-visual wajah par band hai.
            return {"status": "preview-blocked-quality",
                    "quality": {"reasons": [
                        "visual review: photo subject_match fail"]}}

        with tempfile.TemporaryDirectory() as td:
            with patch("reel_factory.script_lines",
                       return_value=(["Test hook", "Test payoff"], "test")), \
                    patch("reel_factory.render_with_meta",
                          side_effect=fake_render):
                out = generation_jobs._run_reel(
                    {"id": "retry-failed", "channel": "editing",
                     "topic": "test"}, td, {})

        # Crash + quality fail ke baad teesri regeneration koshish bhi
        # hoti hai; teeno wajah gate error mein rehti hain.
        self.assertEqual(len(calls), 3)
        self.assertEqual(out["generation_status"], "blocked")
        self.assertIn("ffmpeg temporary failure",
                      out["generation_error"])
        self.assertIn("subject_match fail", out["generation_error"])
        self.assertIn("after 3 attempts", out["generation_error"])


class TestSongRenderRetry(unittest.TestCase):
    def test_song_quality_gate_failure_regenerates_and_recovers(self):
        # 19 Dec chauthi jaanch (4th trial A6) ka naya sach:
        # gaane mein quality-gate fail par render rukta nahi —
        # bigdi photo wajah-sudhaar (_force_regen_photo + naya
        # seed salt) ke saath dobara banti hai, kul 2 koshish
        # (generation_jobs._run_reel song loop). Purana test
        # 1 render + blocked maangta tha, woh sach khatm.
        import tempfile
        import song_video
        calls = []

        with tempfile.TemporaryDirectory() as td:
            audio = os.path.join(td, "master.wav")
            teaser = os.path.join(td, "teaser.mp4")
            long_video = os.path.join(td, "long.mp4")
            for path in (teaser, long_video):
                with open(path, "wb") as handle:
                    handle.write(b"test media")
            # MP3 derivative asal encode hota hai — master asal WAV ho
            import subprocess as _sp
            _sp.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                     "-i", "sine=frequency=330:duration=3", audio],
                    check=True, capture_output=True, timeout=60)

            # Run #79: khaali photo manifest PASS nahi — asal portrait
            # photos ka manifest banao (do alag patterns, unique sha).
            from PIL import Image as _SI
            import real_photo_rules as _rpr
            _photos = []
            for _li in range(2):
                _p = os.path.join(td, f"line{_li}.jpg")
                _im = _SI.new("RGB", (600, 900), (200, 180, 150))
                _px = _im.load()
                if _li == 1:
                    for _y in range(0, 900, 30):
                        for _x in range(0, 600, 30):
                            if ((_x // 30) + (_y // 30)) % 2 == 0:
                                for _yy in range(_y, min(_y + 30, 900)):
                                    for _xx in range(_x, min(_x + 30, 600)):
                                        _px[_xx, _yy] = (20, 30, 40)
                _im.save(_p, format="JPEG", quality=90)
                _photos.append(_p)
            import gen_images as _gi
            _prompt = _rpr.REAL_LIFE_STYLE
            _psha = __import__("hashlib").sha256(
                _gi.canonical_prompt(_prompt).encode("utf-8")).hexdigest()
            _manifest = [
                {"line_id": _i, "path": _p, "route": "cloudflare",
                 "status": "ready", "prompt": _prompt,
                 "prompt_sha256": _psha}
                for _i, _p in enumerate(_photos)]

            def fake_render(*args, **kwargs):
                # job ka snapshot: doosri koshish par wajah-sudhaar
                # ke nishan (_force_regen_photo/seed salt) parkho
                calls.append(dict(args[0]) if args else {})
                if len(calls) == 1:
                    return {"status": "preview-blocked-quality",
                            "quality": {"reasons": ["transient ffprobe fail"]}}
                return {
                    "status": "preview-ready",
                    "photo_manifest": _manifest,
                    "outputs": {
                        "teaser": {"file": teaser, "artifact": "teaser.mp4",
                                   "probe": {"ok": True},
                                   "sha256": "a" * 64},
                        "long": {"file": long_video, "artifact": "long.mp4",
                                 "probe": {"ok": True},
                                 "sha256": "b" * 64},
                    },
                    "quality": {"reasons": []},
                    "duration_sec": 30,
                    "audio_sha256": "c" * 64,
                }

            vocals = {
                "voice": True, "vocal_verified": True,
                "lyric_alignment_verified": True,
                "vocal_report": {"status": "VOCAL_OK"},
                "alignment": {"status": "ALIGNED"},
            }
            with patch("generation_jobs._run_song", return_value={
                       "generation_status": "done", "file": audio}), \
                    patch("generation_jobs._verify_song_vocals",
                          return_value=vocals), \
                    patch.object(song_video, "render_song_outputs",
                                 side_effect=fake_render), \
                    patch("song_derivative_verify.verify_song_derivatives",
                          return_value={"status": "READY_FOR_OWNER_REVIEW",
                                        "problems": []}), \
                    patch("song_media_acceptance.accept_song_master_audio",
                          return_value={"ok": True, "problems": []}), \
                    patch("song_media_acceptance.accept_song_long",
                          return_value={"ok": True, "problems": []}), \
                    patch("song_media_acceptance.accept_song_teaser",
                          return_value={"ok": True, "problems": []}):
                out = generation_jobs._run_reel(
                    {"id": "song-retry", "channel": "snap",
                     "generation_kind": "song_video", "reel_kind": "song",
                     "lyrics": ["Pehli line", "Doosri line"]},
                    td, {})

        self.assertEqual(len(calls), 2)
        self.assertTrue(calls[1].get("_force_regen_photo"))
        self.assertIn("song-regen-1",
                      str(calls[1].get("_photo_seed_salt") or ""))
        self.assertEqual(out["generation_status"], "done")


class TestGenerationLimitSkipsInvalidQueueRows(unittest.TestCase):
    def test_invalid_jobs_do_not_consume_generation_limit(self):
        state = {"generation_jobs": [
            {"id": "bad-1", "generation_status": "queued",
             "generation_kind": "unknown", "channel": "snap"},
            {"id": "bad-2", "generation_status": "queued",
             "generation_kind": "unknown", "channel": "snap"},
            {"id": "bad-3", "generation_status": "queued",
             "generation_kind": "unknown", "channel": "snap"},
            {"id": "valid-1", "generation_status": "queued",
             "generation_kind": "reel", "channel": "snap"},
        ], "posts": []}
        run_ids = []

        def fake_run_job(item, job_dir, env=None, runners=None,
                         uploader=None):
            run_ids.append(item["id"])
            return generation_jobs._blocked("expected test stop")

        with patch("generation_jobs.run_job", side_effect=fake_run_job), \
                patch("novelty_integration.reserve_before_generation",
                      return_value={"ok": True, "reservation_id": "test",
                                    "lease_version": 1,
                                    "candidate": {}}), \
                patch("novelty_integration.release_on_failure"):
            result = generation_jobs.run_queued_jobs(
                state, ".", env={"GENERATION_JOBS_LIMIT": "1"})

        self.assertEqual(run_ids, ["valid-1"])
        self.assertTrue(any(row["id"] == "valid-1"
                            and row["generation_status"] == "blocked"
                            for row in result))


class TestNightlyWorkflowFlags(unittest.TestCase):
    def test_weekly_and_research_flags_on(self):
        path = os.path.join(os.path.dirname(__file__), "..", "..",
                            ".github", "workflows", "nightly.yml")
        with open(path, encoding="utf-8") as f:
            yml = f.read()
        self.assertIn('WEEKLY_QUEUE_ENABLED: "true"', yml)
        self.assertIn('RESEARCH_LOOP_ENABLED: "1"', yml)
        self.assertIn('POSTING_ENABLED: "false"', yml)


class TestTrendingTopicFeed(unittest.TestCase):
    def test_niche_tag_and_topic(self):
        import official_trends
        rows = [{"source": "youtube-data-api", "topic": "Viral Shayari",
                 "views": 1000}]
        with patch.object(official_trends, "google_trends_in",
                          return_value=[]), \
                patch.object(official_trends, "youtube_search",
                             return_value=[dict(r) for r in rows]), \
                patch.object(official_trends, "saved_links",
                             return_value=[]):
            out = official_trends.collect(
                queries=("hindi shayari reel",))
        tagged = [r for r in out if r.get("niche_channel") == "snap"]
        self.assertEqual(len(tagged), 1)
        self.assertEqual(tagged[0]["topic"], "Viral Shayari")


if __name__ == "__main__":
    unittest.main()
