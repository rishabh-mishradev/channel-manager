"""Hardening tests for nightly_run.py — offline, network-zero, mocks only."""
import json
import datetime
import os
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch, call

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import nightly_run


class TestRamtechWeeklySeedSummary(unittest.TestCase):
    def test_id_list_is_reported_as_seeded(self):
        result = nightly_run._ramtech_weekly_seed_summary(
            ["ramtech-2026w51-1-crm-yt", "ramtech-2026w51-1-crm-ig"])
        self.assertEqual(result["status"], "seeded")
        self.assertEqual(result["seeded_count"], 2)
        self.assertEqual(len(result["job_ids"]), 2)

    def test_empty_list_is_not_an_error(self):
        self.assertEqual(nightly_run._ramtech_weekly_seed_summary([]), {
            "status": "no_new_ideas", "seeded_count": 0, "job_ids": []})

    def test_existing_dict_contract_is_preserved(self):
        value = {"applied": False, "reason": "flag_off"}
        self.assertEqual(nightly_run._ramtech_weekly_seed_summary(value), value)

    def test_malformed_return_is_reported(self):
        result = nightly_run._ramtech_weekly_seed_summary(None)
        self.assertEqual(result["error"], "unexpected weekly_seed return")
        self.assertEqual(result["return_type"], "NoneType")


class TestValidThumbnailUrl(unittest.TestCase):
    def test_public_url_passes(self):
        self.assertTrue(nightly_run._valid_thumbnail_url(
            "https://example.com/image.png"))
        self.assertTrue(nightly_run._valid_thumbnail_url(
            "https://cdn.example.com/a/b/c.png?x=1"))

    def test_private_ip_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://10.0.0.1/x.png"))
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://192.168.1.1/x.png"))
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://172.16.0.1/x.png"))

    def test_loopback_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://127.0.0.1/x.png"))
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://[::1]/x.png"))

    def test_link_local_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://169.254.169.254/x.png"))

    def test_reserved_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://0.0.0.0/x.png"))

    def test_localhost_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://localhost/x.png"))
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://foo.local/x.png"))

    def test_invalid_port_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://example.com:99999/x.png"))
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://example.com:0/x.png"))

    def test_bidi_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://\u202Eexample.com/x.png"))

    def test_zero_width_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://example.com/\u200Bx.png"))

    def test_control_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://example.com/\x00x.png"))

    def test_fragment_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://example.com/x.png#frag"))

    def test_userinfo_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://user:pass@example.com/x.png"))

    def test_whitespace_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://example.com/x png"))

    def test_http_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "http://example.com/x.png"))


class TestNightlyThumbnails(unittest.TestCase):
    def _make_pack(self, prompts):
        return {"prompts": prompts}

    def test_unknown_channel_blocked_no_runner(self):
        runner = MagicMock()
        pack = self._make_pack([{"channel": "evil", "prompt": "hi"}])
        env = {"THUMBNAIL_NIGHTLY": "true"}
        results = nightly_run._nightly_thumbnails(
            pack, env, None, "out", runner=runner)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["generation_status"], "blocked")
        self.assertIn("unknown channel", results[0]["note"])
        runner.assert_not_called()

    def test_duplicate_prompts_deduped(self):
        runner = MagicMock(return_value={
            "channel": "snap", "generation_status": "done",
            "thumbnail_url": "https://example.com/t.png",
            "artifact": "t.png", "route": "flux"})
        prompts = [
            {"channel": "snap", "prompt": "same"},
            {"channel": "snap", "prompt": "same"},
            {"channel": "snap", "prompt": "different"},
        ]
        pack = self._make_pack(prompts)
        env = {"THUMBNAIL_NIGHTLY": "true"}
        results = nightly_run._nightly_thumbnails(
            pack, env, None, "out", runner=runner)
        self.assertEqual(runner.call_count, 2)
        self.assertEqual(len(results), 2)

    def test_duplicate_prompts_copy_thumbnail_url(self):
        runner = MagicMock(return_value={
            "channel": "snap", "generation_status": "done",
            "thumbnail_url": "https://example.com/t.png",
            "artifact": "t.png", "route": "flux"})
        prompts = [
            {"channel": "snap", "prompt": "same"},
            {"channel": "snap", "prompt": "same"},
        ]
        pack = self._make_pack(prompts)
        env = {"THUMBNAIL_NIGHTLY": "true"}
        results = nightly_run._nightly_thumbnails(
            pack, env, None, "out", runner=runner)
        self.assertEqual(runner.call_count, 1)
        self.assertEqual(len(results), 1)
        self.assertEqual(prompts[0].get("thumbnail_url"),
                         "https://example.com/t.png")
        self.assertEqual(prompts[1].get("thumbnail_url"),
                         "https://example.com/t.png")

    def test_cap_total_attempts(self):
        runner = MagicMock(return_value={
            "channel": "snap", "generation_status": "done",
            "thumbnail_url": "https://example.com/t.png",
            "artifact": "t.png", "route": "flux"})
        prompts = [
            {"channel": "snap", "prompt": f"p{i}"}
            for i in range(20)
        ]
        pack = self._make_pack(prompts)
        env = {"THUMBNAIL_NIGHTLY": "true"}
        results = nightly_run._nightly_thumbnails(
            pack, env, None, "out", runner=runner)
        self.assertLessEqual(runner.call_count, 12)
        self.assertLessEqual(len(results), 12)

    def test_result_channel_forced_to_prompt_channel(self):
        runner = MagicMock(return_value={
            "channel": "editing", "generation_status": "done",
            "thumbnail_url": "https://example.com/t.png",
            "artifact": "t.png", "route": "flux"})
        pack = self._make_pack([{"channel": "snap", "prompt": "hi"}])
        env = {"THUMBNAIL_NIGHTLY": "true"}
        results = nightly_run._nightly_thumbnails(
            pack, env, None, "out", runner=runner)
        self.assertEqual(results[0]["channel"], "snap")

    def test_private_url_not_written_to_pack(self):
        runner = MagicMock(return_value={
            "channel": "snap", "generation_status": "done",
            "thumbnail_url": "https://127.0.0.1/t.png",
            "artifact": "t.png", "route": "flux"})
        pack = self._make_pack([{"channel": "snap", "prompt": "hi"}])
        env = {"THUMBNAIL_NIGHTLY": "true"}
        results = nightly_run._nightly_thumbnails(
            pack, env, None, "out", runner=runner)
        self.assertEqual(results[0]["thumbnail_url"], "")
        self.assertNotIn("thumbnail_url", pack["prompts"][0])

    def test_public_url_written_to_pack(self):
        runner = MagicMock(return_value={
            "channel": "snap", "generation_status": "done",
            "thumbnail_url": "https://example.com/t.png",
            "artifact": "t.png", "route": "flux"})
        pack = self._make_pack([{"channel": "snap", "prompt": "hi"}])
        env = {"THUMBNAIL_NIGHTLY": "true"}
        results = nightly_run._nightly_thumbnails(
            pack, env, None, "out", runner=runner)
        self.assertEqual(pack["prompts"][0]["thumbnail_url"],
                         "https://example.com/t.png")

    def test_flag_off_no_runner(self):
        runner = MagicMock()
        pack = self._make_pack([{"channel": "snap", "prompt": "hi"}])
        env = {"THUMBNAIL_NIGHTLY": "false"}
        results = nightly_run._nightly_thumbnails(
            pack, env, None, "out", runner=runner)
        self.assertEqual(results, [])
        runner.assert_not_called()


class TestEnsureReelJob(unittest.TestCase):
    def test_existing_queued_not_overwritten(self):
        state = {"posts": [{
            "id": "test-reel-20260101", "generation_status": "queued",
            "channel": "snap", "title": "old"}]}
        env = {"ENSURE_REEL_JOB": "true"}
        with patch("datetime.datetime") as mock_dt:
            mock_dt.now.return_value.date.return_value.isoformat.return_value = "2026-01-01"
            result = nightly_run.ensure_reel_job(state, env)
        self.assertFalse(result["seeded"])
        self.assertEqual(state["posts"][0]["title"], "old")

    def test_existing_running_not_overwritten(self):
        state = {"posts": [{
            "id": "test-reel-20260101", "generation_status": "running",
            "channel": "snap", "title": "old"}]}
        env = {"ENSURE_REEL_JOB": "true"}
        with patch("datetime.datetime") as mock_dt:
            mock_dt.now.return_value.date.return_value.isoformat.return_value = "2026-01-01"
            result = nightly_run.ensure_reel_job(state, env)
        self.assertFalse(result["seeded"])
        self.assertEqual(state["posts"][0]["title"], "old")

    def test_existing_done_not_reseeded_even_force(self):
        # Proof verified wala done dobara nahi chalega; proof-less
        # done run #83 niyam se dobara queue hoga (alag test).
        _proof = [{"line_id": i, "status": "ready",
                   "provider": "cloudflare-workers-ai",
                   "model": "flux-2-klein-4b",
                   "sha256": "a" * 64,
                   "prompt_sha256": "a" * 64} for i in range(4)]
        state = {"posts": [{
            "id": "test-reel-20260101", "generation_status": "done",
            "channel": "snap", "title": "old",
            "photo_proof": _proof}]}
        env = {"ENSURE_REEL_JOB": "true"}
        with patch("datetime.datetime") as mock_dt:
            mock_dt.now.return_value.date.return_value.isoformat.return_value = "2026-01-01"
            result = nightly_run.ensure_reel_job(state, env, force=True)
        self.assertFalse(result["seeded"])
        self.assertEqual(state["posts"][0]["title"], "old")

    def test_blocked_force_retries(self):
        state = {"posts": [{
            "id": "test-reel-20260101", "generation_status": "blocked",
            "channel": "snap", "title": "old"}]}
        env = {"ENSURE_REEL_JOB": "true"}
        with patch("datetime.datetime") as mock_dt:
            mock_dt.now.return_value.date.return_value.isoformat.return_value = "2026-01-01"
            result = nightly_run.ensure_reel_job(state, env, force=True)
        self.assertTrue(result["seeded"])
        self.assertEqual(state["posts"][0]["generation_status"], "queued")

    def test_blocked_no_force_not_retried(self):
        state = {"posts": [{
            "id": "test-reel-20260101", "generation_status": "blocked",
            "channel": "snap", "title": "old"}]}
        env = {"ENSURE_REEL_JOB": "true"}
        with patch("datetime.datetime") as mock_dt:
            mock_dt.now.return_value.date.return_value.isoformat.return_value = "2026-01-01"
            result = nightly_run.ensure_reel_job(state, env)
        self.assertFalse(result["seeded"])

    def test_rights_is_yellow_not_green(self):
        state = {"posts": []}
        env = {"ENSURE_REEL_JOB": "true"}
        with patch("datetime.datetime") as mock_dt:
            mock_dt.now.return_value.date.return_value.isoformat.return_value = "2026-01-01"
            result = nightly_run.ensure_reel_job(state, env)
        self.assertTrue(result["seeded"])
        self.assertEqual(state["posts"][0]["rights"], "yellow")

    def test_ist_date_used(self):
        state = {"posts": []}
        env = {"ENSURE_REEL_JOB": "true"}
        import datetime as dt
        # Compute the expected IST date using the real datetime with IST timezone
        ist_now = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30)))
        expected_id = "test-reel-" + ist_now.strftime("%Y%m%d")
        result = nightly_run.ensure_reel_job(state, env)
        self.assertTrue(result["seeded"])
        self.assertEqual(state["posts"][0]["id"], expected_id)

    def test_evil_env_get_raises(self):
        class EvilEnv(dict):
            def get(self, key, default=None):
                raise RuntimeError("secret gsk_abcdefghijklmnop")
        state = {"posts": []}
        result = nightly_run.ensure_reel_job(state, EvilEnv())
        self.assertIsNone(result)


class TestEnsureSongReelJob(unittest.TestCase):
    def _mock_song_factory(self):
        patcher = patch.dict(sys.modules, {
            "song_factory": MagicMock(
                weekly_song_id=MagicMock(return_value="snap-song-2026-W01"),
                canonical_lyrics_record=MagicMock(return_value={"status": "ok"}),
                ensure_weekly_song_job=MagicMock(
                    return_value={"seeded": True, "status": "queued"}),
            )
        })
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_normal_lyrics_work(self):
        self._mock_song_factory()
        state = {}
        env = {"ENSURE_REEL_JOB": "true",
               "ACE_LYRICS": "line1\nline2",
               "SONG_TITLE": "Test Song"}
        result = nightly_run.ensure_song_reel_job(state, env)
        self.assertTrue(result["seeded"])

    def test_devanagari_zwj_lyrics_pass(self):
        self._mock_song_factory()
        state = {}
        env = {"ENSURE_REEL_JOB": "true",
               "ACE_LYRICS": "मैं हूँ\u200D तुम्हारा\nतुम हो मेरी",
               "SONG_TITLE": "गाना"}
        result = nightly_run.ensure_song_reel_job(state, env)
        self.assertTrue(result["seeded"])

    def test_bidi_lyrics_rejected(self):
        self._mock_song_factory()
        state = {}
        env = {"ENSURE_REEL_JOB": "true",
               "ACE_LYRICS": "normal\n\u202Eevil\u202C",
               "SONG_TITLE": "Test"}
        result = nightly_run.ensure_song_reel_job(state, env)
        self.assertEqual(result["status"], "blocked")

    def test_secret_like_lyrics_rejected(self):
        self._mock_song_factory()
        state = {}
        env = {"ENSURE_REEL_JOB": "true",
               "ACE_LYRICS": "normal\ngsk_abcdefghijklmnop",
               "SONG_TITLE": "Test"}
        result = nightly_run.ensure_song_reel_job(state, env)
        self.assertEqual(result["status"], "blocked")

    def test_too_many_lines_capped(self):
        self._mock_song_factory()
        state = {}
        lines = "\n".join(f"line{i}" for i in range(50))
        env = {"ENSURE_REEL_JOB": "true",
               "ACE_LYRICS": lines,
               "SONG_TITLE": "Test"}
        result = nightly_run.ensure_song_reel_job(state, env)
        # Should not crash; either blocked or seeded
        self.assertIn(result["status"], ("blocked", "queued", "waiting"))

    def test_too_long_line_rejected(self):
        self._mock_song_factory()
        state = {}
        env = {"ENSURE_REEL_JOB": "true",
               "ACE_LYRICS": "x" * 600,
               "SONG_TITLE": "Test"}
        result = nightly_run.ensure_song_reel_job(state, env)
        self.assertEqual(result["status"], "blocked")

    def test_waiting_for_lyrics_preserved(self):
        self._mock_song_factory()
        state = {}
        env = {"ENSURE_REEL_JOB": "true",
               "ACE_LYRICS": ""}
        result = nightly_run.ensure_song_reel_job(state, env)
        self.assertEqual(result["song_wait_status"], "WAITING_FOR_LYRICS")
        self.assertEqual(result["status"], "WAITING_FOR_LYRICS")  # A46


class TestWeeklySongBuffer(unittest.TestCase):
    def setUp(self):
        self.env = {"WEEKLY_QUEUE_ENABLED": "true"}
        # Fixed tareekh (20 Dec 2026) agle hafte purani ho jati thi:
        # buffer W52 seed karta, run_queued current hafta dekh kar
        # old-week veto kar deta. Ab pichhla Sunday IST se banta hai,
        # target Monday current IST hafta ka hota hai — har din sahi.
        _ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
        _today_ist = datetime.datetime.now(_ist).date()
        _monday = _today_ist - datetime.timedelta(days=_today_ist.weekday())
        self.monday = _monday
        _iso = _monday.isocalendar()
        self.week_key = f"{int(_iso[0])}-W{int(_iso[1]):02d}"
        self.sunday = datetime.datetime(
            _monday.year, _monday.month, _monday.day, 2, 0,
            tzinfo=_ist) - datetime.timedelta(days=1)
        self.lyrics = {
            "title": "सपनों की राह",
            "lines": [
                "नीली सुबह में नई किरण जागे",
                "सूनी राहों पर कदम फिर भागे",
                "दिल की खिड़की खुलकर मुस्काए",
                "दूर सितारे अपना गीत सुनाए",
                "बूँदों से धरती खुशबू पाए",
                "मन का पंछी नभ में उड़ जाए",
                "कल की चिंता आज मिटाएँ",
                "मिलकर अपना दीप जलाएँ",
            ],
        }

    def test_sunday_seeds_next_week_once_with_original_lyrics(self):
        state = {"posts": [], "generation_jobs": []}
        with patch("dynamic_prompt_engine._llm",
                   return_value=("groq", json.dumps(
                       self.lyrics, ensure_ascii=False))) as llm:
            result = nightly_run.ensure_weekly_song_buffer(
                state, self.env, self.sunday)
            again = nightly_run.ensure_weekly_song_buffer(
                state, self.env, self.sunday)

        self.assertTrue(result["seeded"])
        self.assertEqual(result["week_key"], self.week_key)
        self.assertEqual(result["buffer_days_before_saturday"], 6)
        self.assertEqual(again["status"], "EXISTS")
        self.assertEqual(llm.call_count, 1)
        self.assertEqual(len(state["generation_jobs"]), 1)
        job = state["generation_jobs"][0]
        self.assertEqual(job["kind"], "song_master")
        self.assertEqual(job["generation_status"], "queued")
        self.assertEqual(job["requested_at"], self.monday.isoformat())
        self.assertEqual(job["lyrics_provider"], "groq")
        self.assertEqual(job["lyrics_record"]["lines"][0]["display_text"],
                         self.lyrics["lines"][0])

    def test_sunday_buffer_reaches_song_runner_before_saturday(self):
        state = {"posts": [], "generation_jobs": []}
        with patch("dynamic_prompt_engine._llm",
                   return_value=("groq", json.dumps(
                       self.lyrics, ensure_ascii=False))):
            buffered = nightly_run.ensure_weekly_song_buffer(
                state, self.env, self.sunday)

        calls = []

        def waiting_song_runner(item, out_dir, env):
            calls.append(item)
            return {
                "generation_status": "WAITING_FOR_FREE_GPU",
                "generation_error": "Kaggle free GPU unavailable",
            }

        with tempfile.TemporaryDirectory() as out_dir, \
                patch("novelty_integration.reserve_before_generation",
                      return_value={"ok": True, "reservation_id": "test",
                                    "lease_version": 1, "candidate": {}}), \
                patch("novelty_integration.release_on_failure"):
            result = nightly_run.generation_jobs.run_queued_jobs(
                state, out_dir,
                env={"ACE_SONGS_PER_NIGHT": "1",
                     "GENERATION_JOBS_LIMIT": "3"},
                runners={"reel": waiting_song_runner})

        self.assertTrue(buffered["seeded"])
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["requested_at"], self.monday.isoformat())
        self.assertTrue(calls[0]["song_buffer"])
        self.assertEqual(result[0]["generation_status"],
                         "WAITING_FOR_FREE_GPU")

    def test_duplicate_generated_line_is_rejected_and_bounded(self):
        state = {"posts": [], "generation_jobs": []}
        duplicate = dict(self.lyrics)
        duplicate["lines"] = list(self.lyrics["lines"])
        duplicate["lines"][-1] = duplicate["lines"][0]
        with patch("dynamic_prompt_engine._llm",
                   return_value=("gemini", json.dumps(
                       duplicate, ensure_ascii=False))):
            first = nightly_run.ensure_weekly_song_buffer(
                state, self.env, self.sunday)
            second = nightly_run.ensure_weekly_song_buffer(
                state, self.env, self.sunday)
            third = nightly_run.ensure_weekly_song_buffer(
                state, self.env, self.sunday)
            fourth = nightly_run.ensure_weekly_song_buffer(
                state, self.env, self.sunday)

        self.assertEqual(first["status"], "RETRY_NEXT_NIGHT")
        self.assertEqual(second["status"], "RETRY_NEXT_NIGHT")
        # Guarantee2-C: 3 LLM fail par owner-review hamesha ki
        # bandish nahi — local fallback lyrics se seed hoga.
        self.assertTrue(third["seeded"], third)
        self.assertNotEqual(fourth["status"],
                            "WAITING_FOR_OWNER_REVIEW")

    def test_kaggle_wait_requeue_attempts_nahi_khata(self):
        # Run #51 nayi sach (2ed06aa): quota/GPU wait infra ka
        # intezaar hai, gaane ki koshish nahi -- requeue par
        # song_buffer_attempts nahi badhega aur 3 attempts par
        # bhi gaana owner-review mein nahi atkega. 7 din se
        # zyada wait par naya cycle requeue hoga (Guarantee2-C).
        job_id = "snap-song-2026-W52"
        state = {
            "posts": [{"id": job_id, "generation_status":
                       "WAITING_FOR_FREE_QUOTA",
                       "song_buffer_attempts": 1}],
            "generation_jobs": [{"id": job_id, "generation_status":
                                 "WAITING_FOR_FREE_QUOTA",
                                 "song_buffer_attempts": 1}],
        }
        monday = datetime.datetime(
            2026, 12, 21, 2, 0,
            tzinfo=datetime.timezone(datetime.timedelta(hours=5, minutes=30)))
        result = nightly_run.ensure_weekly_song_buffer(
            state, self.env, monday)
        self.assertEqual(result["status"], "REQUEUED")
        self.assertEqual(result["attempts"], 1)
        self.assertEqual(state["generation_jobs"][0]["status"], "queued")
        self.assertEqual(
            state["generation_jobs"][0]["song_buffer_attempts"], 1)

        for item in state["posts"] + state["generation_jobs"]:
            item["generation_status"] = "WAITING_FOR_FREE_QUOTA"
            item["song_buffer_attempts"] = 3
        still = nightly_run.ensure_weekly_song_buffer(
            state, self.env, monday)
        self.assertEqual(still["status"], "REQUEUED")
        self.assertEqual(
            state["generation_jobs"][0]["song_buffer_attempts"], 3)
        self.assertFalse(
            state["generation_jobs"][0]["song_buffer_exhausted"])

        for item in state["posts"] + state["generation_jobs"]:
            item["generation_status"] = "WAITING_FOR_FREE_QUOTA"
            item["waiting_since"] = "2026-12-12T20:30:00+00:00"
        exhausted = nightly_run.ensure_weekly_song_buffer(
            state, self.env, monday)
        # Guarantee2-C: 7 din quota wait = cycle requeue,
        # owner-review hamesha ki bandish nahi.
        self.assertEqual(exhausted["status"], "REQUEUED")
        self.assertFalse(
            state["generation_jobs"][0]["song_buffer_exhausted"])
        self.assertEqual(
            state["generation_jobs"][0]["generation_status"],
            "queued")


class TestWriteFunction(unittest.TestCase):
    def test_nan_writes_fallback(self):
        # Batch24: NaN sirf apni field null karega, poori summary nahi
        # gayab hogi; scrub ginati dikhegi, write_error nahi.
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "summary.json")
            nightly_run._write(path, {"x": float("nan"), "y": 3,
                                      "z": [float("inf")]})
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.assertNotIn("write_error", data)
            self.assertIsNone(data["x"])
            self.assertEqual(data["y"], 3)
            self.assertEqual(data["z"], [None])
            self.assertEqual(data["data_scrubbed"], 2)

    def test_secrets_scrubbed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "summary.json")
            nightly_run._write(path, {"key": "gsk_abcdefghijklmnop"})
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.assertNotIn("gsk_", data["key"])
            self.assertIn("[REDACTED]", data["key"])

    def test_symlink_file_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "target.json")
            with open(target, "w", encoding="utf-8") as f:
                f.write("{}")
            link = os.path.join(tmp, "link.json")
            os.symlink(target, link)
            nightly_run._write(link, {"a": 1})
            with open(target, "r", encoding="utf-8") as f:
                self.assertEqual(json.load(f), {})

    def test_symlink_parent_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            real_dir = os.path.join(tmp, "real")
            os.makedirs(real_dir)
            link_dir = os.path.join(tmp, "linkdir")
            os.symlink(real_dir, link_dir)
            path = os.path.join(link_dir, "summary.json")
            nightly_run._write(path, {"a": 1})
            self.assertFalse(os.path.exists(
                os.path.join(real_dir, "summary.json")))

    def test_atomic_replace(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "summary.json")
            nightly_run._write(path, {"a": 1})
            nightly_run._write(path, {"a": 2})
            with open(path, "r", encoding="utf-8") as f:
                self.assertEqual(json.load(f), {"a": 2})


class TestPackBuiltCoercion(unittest.TestCase):
    def test_string_false_is_false(self):
        client = MagicMock()
        client.ready = True
        client.fetch.return_value = {}
        client.upsert = MagicMock()
        with patch("nightly_run.supabase_sync.merge_pack_into_state",
                   return_value=({}, {})):
            with patch("nightly_run.weekly_queue.apply_weekly_plan",
                       return_value=0):
                with patch("long_video_planner.apply_monthly_long_plan",
                           return_value={"applied": False, "added": []}):
                    with patch("nightly_run.supabase_sync.renew_signed_urls",
                               return_value={"renewed": 0, "failed": [],
                                             "skipped_no_path": 0}):
                        with patch("ramtech_p0.weekly_seed",
                                   return_value={"applied": False}):
                            with patch("nightly_run.generation_jobs.run_queued_jobs",
                                       return_value=[]):
                                with patch("nightly_run.generation_jobs.posting_plans",
                                           return_value=[]):
                                    with patch("asset_registry.sync_state_remote",
                                               return_value={"ok": 0, "existing": 0,
                                                             "errors": []}):
                                        with patch("telegram_alert.send_alert",
                                                   return_value={}):
                                            with patch("comment_dm_engine.process_approved_replies",
                                                       return_value=[]):
                                                result = nightly_run.run(
                                                    env={}, client=client,
                                                    pack={"built": "false"})
        self.assertFalse(result["pack_built"])

    def test_timestamp_built_is_true(self):
        # Asal build_pack built=timestamp deta hai; summary
        # pack_built hamesha False aata tha (run #39 saboot).
        client = MagicMock()
        client.ready = False
        client.missing.return_value = []
        with patch("telegram_alert.send_alert", return_value={}):
            result = nightly_run.run(
                env={}, client=client,
                pack={"built": "2026-12-17T07:14:40+00:00"})
        self.assertTrue(result["pack_built"])

    def test_true_is_true(self):
        client = MagicMock()
        client.ready = True
        client.fetch.return_value = {}
        client.upsert = MagicMock()
        with patch("nightly_run.supabase_sync.merge_pack_into_state",
                   return_value=({}, {})):
            with patch("nightly_run.weekly_queue.apply_weekly_plan",
                       return_value=0):
                with patch("long_video_planner.apply_monthly_long_plan",
                           return_value={"applied": False, "added": []}):
                    with patch("nightly_run.supabase_sync.renew_signed_urls",
                               return_value={"renewed": 0, "failed": [],
                                             "skipped_no_path": 0}):
                        with patch("ramtech_p0.weekly_seed",
                                   return_value={"applied": False}):
                            with patch("nightly_run.generation_jobs.run_queued_jobs",
                                       return_value=[]):
                                with patch("nightly_run.generation_jobs.posting_plans",
                                           return_value=[]):
                                    with patch("asset_registry.sync_state_remote",
                                               return_value={"ok": 0, "existing": 0,
                                                             "errors": []}):
                                        with patch("telegram_alert.send_alert",
                                                   return_value={}):
                                            with patch("comment_dm_engine.process_approved_replies",
                                                       return_value=[]):
                                                result = nightly_run.run(
                                                    env={}, client=client,
                                                    pack={"built": True})
        self.assertTrue(result["pack_built"])


class TestCorruptFetch(unittest.TestCase):
    def test_fetch_non_dict_fails_closed(self):
        client = MagicMock()
        client.ready = True
        client.fetch.return_value = ["corrupt"]
        client.upsert = MagicMock()
        result = nightly_run.run(env={}, client=client, pack={})
        self.assertFalse(result["supabase"]["synced"])
        client.upsert.assert_not_called()

    def test_fetch_non_dict_pack_none_fails_closed(self):
        client = MagicMock()
        client.ready = True
        client.fetch.return_value = ["corrupt"]
        client.upsert = MagicMock()
        mock_pack = MagicMock()
        mock_pack.build_pack.return_value = {}
        with patch.dict(sys.modules, {"nightly_pack": mock_pack}):
            result = nightly_run.run(env={}, client=client)
        self.assertFalse(result["supabase"]["synced"])
        client.upsert.assert_not_called()

    def test_merge_raises_fails_closed(self):
        client = MagicMock()
        client.ready = True
        client.fetch.return_value = {}
        client.upsert = MagicMock()
        with patch("nightly_run.supabase_sync.merge_pack_into_state",
                   side_effect=Exception("boom")):
            result = nightly_run.run(env={}, client=client, pack={})
        self.assertFalse(result["supabase"]["synced"])
        client.upsert.assert_not_called()

    def test_merge_returns_non_dict_fails_closed(self):
        client = MagicMock()
        client.ready = True
        client.fetch.return_value = {}
        client.upsert = MagicMock()
        with patch("nightly_run.supabase_sync.merge_pack_into_state",
                   return_value=(["not", "dict"], {})):
            result = nightly_run.run(env={}, client=client, pack={})
        self.assertFalse(result["supabase"]["synced"])
        client.upsert.assert_not_called()


class TestFirstUpsertFailure(unittest.TestCase):
    def test_posting_plans_skipped_on_first_upsert_fail(self):
        client = MagicMock()
        client.ready = True
        client.fetch.return_value = {}
        client.upsert = MagicMock(side_effect=Exception("upsert boom"))
        with patch("nightly_run.supabase_sync.merge_pack_into_state",
                   return_value=({}, {})):
            with patch("nightly_run.weekly_queue.apply_weekly_plan",
                       return_value=0):
                with patch("long_video_planner.apply_monthly_long_plan",
                           return_value={"applied": False, "added": []}):
                    with patch("nightly_run.supabase_sync.renew_signed_urls",
                               return_value={"renewed": 0, "failed": [],
                                             "skipped_no_path": 0}):
                        with patch("ramtech_p0.weekly_seed",
                                   return_value={"applied": False}):
                            with patch("nightly_run.generation_jobs.run_queued_jobs",
                                       return_value=[]):
                                with patch("asset_registry.sync_state_remote",
                                           return_value={"ok": 0, "existing": 0,
                                                         "errors": []}):
                                    with patch("telegram_alert.send_alert",
                                               return_value={}):
                                        with patch("comment_dm_engine.process_approved_replies",
                                                   return_value=[]):
                                            with patch("nightly_run.generation_jobs.posting_plans",
                                                       return_value=[{"id": "p1"}]):
                                                result = nightly_run.run(
                                                    env={}, client=client,
                                                    pack={})
        self.assertTrue(result.get("posting_skipped", False))
        self.assertEqual(result["reply_sends"][0]["status"], "skipped")
        self.assertIn("first upsert failed",
                      result["posting_plans"][0]["error"])


class TestRunQueuedJobsNonList(unittest.TestCase):
    def test_non_list_return_blocked(self):
        client = MagicMock()
        client.ready = True
        client.fetch.return_value = {}
        client.upsert = MagicMock()
        with patch("nightly_run.supabase_sync.merge_pack_into_state",
                   return_value=({}, {})):
            with patch("nightly_run.weekly_queue.apply_weekly_plan",
                       return_value=0):
                with patch("long_video_planner.apply_monthly_long_plan",
                           return_value={"applied": False, "added": []}):
                    with patch("nightly_run.supabase_sync.renew_signed_urls",
                               return_value={"renewed": 0, "failed": [],
                                             "skipped_no_path": 0}):
                        with patch("ramtech_p0.weekly_seed",
                                   return_value={"applied": False}):
                            with patch("nightly_run.generation_jobs.run_queued_jobs",
                                       return_value={"not": "list"}):
                                with patch("nightly_run.generation_jobs.posting_plans",
                                           return_value=[]):
                                    with patch("asset_registry.sync_state_remote",
                                               return_value={"ok": 0, "existing": 0,
                                                             "errors": []}):
                                        with patch("telegram_alert.send_alert",
                                                   return_value={}):
                                            with patch("comment_dm_engine.process_approved_replies",
                                                       return_value=[]):
                                                result = nightly_run.run(
                                                    env={}, client=client,
                                                    pack={})
        self.assertEqual(result["generation_jobs"][0]["generation_status"],
                         "blocked")
        self.assertIn("non-list", result["generation_jobs"][0]["note"])


class TestLocalFilesSymlink(unittest.TestCase):
    def test_symlinked_artifact_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = tmp
            job_dir = os.path.join(out_dir, "job1")
            os.makedirs(job_dir)
            # Create a real file outside and symlink inside
            outside = os.path.join(out_dir, "outside.mp4")
            with open(outside, "w", encoding="utf-8") as f:
                f.write("data")
            os.symlink(outside, os.path.join(job_dir, "art.mp4"))
            jobs = [{"id": "job1", "generation_status": "done",
                     "artifact": "art.mp4"}]
            # Can't easily test local_files directly since it's inside run()
            # Instead verify via run() with mocked generation
            client = MagicMock()
            client.ready = True
            client.fetch.return_value = {}
            client.upsert = MagicMock()
            with patch("nightly_run.supabase_sync.merge_pack_into_state",
                       return_value=({}, {})):
                with patch("nightly_run.weekly_queue.apply_weekly_plan",
                           return_value=0):
                    with patch("long_video_planner.apply_monthly_long_plan",
                               return_value={"applied": False, "added": []}):
                        with patch("nightly_run.supabase_sync.renew_signed_urls",
                                   return_value={"renewed": 0, "failed": [],
                                                 "skipped_no_path": 0}):
                            with patch("ramtech_p0.weekly_seed",
                                       return_value={"applied": False}):
                                with patch("nightly_run.generation_jobs.run_queued_jobs",
                                           return_value=jobs):
                                    with patch("nightly_run.generation_jobs.posting_plans",
                                               return_value=[]) as mock_plans:
                                        with patch("asset_registry.sync_state_remote",
                                                   return_value={"ok": 0, "existing": 0,
                                                                 "errors": []}):
                                            with patch("telegram_alert.send_alert",
                                                       return_value={}):
                                                with patch("comment_dm_engine.process_approved_replies",
                                                           return_value=[]):
                                                    nightly_run.run(
                                                        env={}, client=client,
                                                        pack={}, out_dir=out_dir)
            # posting_plans should have been called with empty local_files
            call_args = mock_plans.call_args
            self.assertIsNotNone(call_args)
            local_files_arg = call_args.kwargs.get("local_files", {})
            self.assertEqual(local_files_arg, {})


class TestPostingAllowedAcrossPlans(unittest.TestCase):
    def test_posting_allowed_any_plan(self):
        # This is tested via the telegram alert text in run()
        client = MagicMock()
        client.ready = True
        client.fetch.return_value = {}
        client.upsert = MagicMock()
        plans = [
            {"id": "p1", "posting_allowed": False},
            {"id": "p2", "posting_allowed": True},
        ]
        with patch("nightly_run.supabase_sync.merge_pack_into_state",
                   return_value=({}, {})):
            with patch("nightly_run.weekly_queue.apply_weekly_plan",
                       return_value=0):
                with patch("long_video_planner.apply_monthly_long_plan",
                           return_value={"applied": False, "added": []}):
                    with patch("nightly_run.supabase_sync.renew_signed_urls",
                               return_value={"renewed": 0, "failed": [],
                                             "skipped_no_path": 0}):
                        with patch("ramtech_p0.weekly_seed",
                                   return_value={"applied": False}):
                            with patch("nightly_run.generation_jobs.run_queued_jobs",
                                       return_value=[]):
                                with patch("nightly_run.generation_jobs.posting_plans",
                                           return_value=plans):
                                    with patch("asset_registry.sync_state_remote",
                                               return_value={"ok": 0, "existing": 0,
                                                             "errors": []}):
                                        with patch("telegram_alert.send_alert",
                                                   return_value={}) as mock_alert:
                                            with patch("comment_dm_engine.process_approved_replies",
                                                       return_value=[]):
                                                result = nightly_run.run(
                                                    env={}, client=client,
                                                    pack={})
        # Verify alert text says "asal" (not dry-run)
        alert_text = mock_alert.call_args[0][0]
        self.assertIn("asal", alert_text)


class TestEvilEnv(unittest.TestCase):
    def test_env_get_raises_no_crash(self):
        class EvilEnv(dict):
            def get(self, key, default=None):
                raise RuntimeError("secret gsk_abcdefghijklmnop")
        client = MagicMock()
        client.ready = True
        client.fetch.return_value = {}
        client.upsert = MagicMock()
        with patch("nightly_run.supabase_sync.merge_pack_into_state",
                   return_value=({}, {})):
            with patch("nightly_run.weekly_queue.apply_weekly_plan",
                       return_value=0):
                with patch("long_video_planner.apply_monthly_long_plan",
                           return_value={"applied": False, "added": []}):
                    with patch("nightly_run.supabase_sync.renew_signed_urls",
                               return_value={"renewed": 0, "failed": [],
                                             "skipped_no_path": 0}):
                        with patch("ramtech_p0.weekly_seed",
                                   return_value={"applied": False}):
                            with patch("nightly_run.generation_jobs.run_queued_jobs",
                                       return_value=[]):
                                with patch("nightly_run.generation_jobs.posting_plans",
                                           return_value=[]):
                                    with patch("asset_registry.sync_state_remote",
                                               return_value={"ok": 0, "existing": 0,
                                                             "errors": []}):
                                        with patch("telegram_alert.send_alert",
                                                   return_value={}):
                                            with patch("comment_dm_engine.process_approved_replies",
                                                       return_value=[]):
                                                result = nightly_run.run(
                                                    env=EvilEnv(), client=client,
                                                    pack={})
        # Should not crash; summary should not contain the secret
        summary_str = json.dumps(result, default=str)
        self.assertNotIn("gsk_", summary_str)


class TestPostingLocks(unittest.TestCase):
    def test_posting_locks_untouched(self):
        module_path = os.path.join(os.path.dirname(nightly_run.__file__),
                                   "nightly_run.py")
        with open(module_path, "r", encoding="utf-8") as f:
            source = f.read()
        self.assertNotIn("POSTING_ENABLED=true", source)
        self.assertNotIn("POSTING_ENABLED = True", source)


class TestDevanagariPrompt(unittest.TestCase):
    def test_devanagari_prompt_thumbnails(self):
        runner = MagicMock(return_value={
            "channel": "snap", "generation_status": "done",
            "thumbnail_url": "https://example.com/t.png",
            "artifact": "t.png", "route": "flux"})
        pack = {"prompts": [{
            "channel": "snap",
            "prompt": "मैं हूँ\u200D तुम्हारा"}]}
        env = {"THUMBNAIL_NIGHTLY": "true"}
        results = nightly_run._nightly_thumbnails(
            pack, env, None, "out", runner=runner)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["generation_status"], "done")


class TestSecretScrubbing(unittest.TestCase):
    def test_scrub_secrets_patterns(self):
        self.assertIn("[REDACTED]",
                      nightly_run._scrub_secrets("gsk_abcdefghijklmnop"))
        self.assertIn("[REDACTED]",
                      nightly_run._scrub_secrets("ghp_abcdefghijklmnopqrst"))
        self.assertIn("[REDACTED]",
                      nightly_run._scrub_secrets("AIzaFAKEefghijklmnopqrstuv"))
        self.assertIn("[REDACTED]",
                      nightly_run._scrub_secrets("Bearer abcdefghijklmnop"))
        self.assertIn("[REDACTED]",
                      nightly_run._scrub_secrets("https://user:pass@example.com"))
        self.assertIn("[REDACTED]",
                      nightly_run._scrub_secrets("api_key=abcdFAKEijklmnop"))

    def test_scrub_recursive_caps_length(self):
        result = nightly_run._scrub_recursive("x" * 2000)
        self.assertLessEqual(len(result), 1000 + len("...[truncated]"))



class Batch22RealCodeAdaptation(unittest.TestCase):
    def test_numeric_and_single_label_hosts_rejected(self):
        for url in ("https://2130706433/x.png",
                    "https://0x7f000001/x.png",
                    "https://0177.0.0.1/x.png",
                    "https://localhost./x.png"):
            self.assertFalse(nightly_run._valid_thumbnail_url(url), url)
        self.assertTrue(nightly_run._valid_thumbnail_url(
            "https://abc.supabase.co/storage/v1/x.png"))

    def test_blocked_prompt_no_runner(self):
        runner = MagicMock()
        pack = {"prompts": [{"channel": "snap", "topic": "t",
                             "status": "blocked", "hook": {}}]}
        results = nightly_run._nightly_thumbnails(
            pack, {"THUMBNAIL_NIGHTLY": "true"}, None, "out",
            runner=runner)
        runner.assert_not_called()
        self.assertEqual(results[0]["generation_status"], "blocked")

    def test_dedup_by_topic_when_no_prompt_key(self):
        runner = MagicMock(return_value={
            "channel": "snap", "generation_status": "done",
            "thumbnail_url": "https://example.com/t.png",
            "artifact": "t.png", "route": "flux"})
        pack = {"prompts": [{"channel": "snap", "topic": "same"},
                            {"channel": "snap", "topic": "same"},
                            {"channel": "snap", "topic": "alag"}]}
        nightly_run._nightly_thumbnails(
            pack, {"THUMBNAIL_NIGHTLY": "true"}, None, "out",
            runner=runner)
        self.assertEqual(runner.call_count, 2)

    def test_lyrics_over_40_blocked_not_truncated(self):
        with patch.dict(sys.modules, {"song_factory": MagicMock(
                weekly_song_id=MagicMock(
                    return_value="snap-song-2026-W01"),
                canonical_lyrics_record=MagicMock(
                    return_value={"status": "ok"}),
                ensure_weekly_song_job=MagicMock(
                    return_value={"seeded": True}))}):
            env = {"ENSURE_REEL_JOB": "true",
                   "ACE_LYRICS": "\n".join(f"line{i}" for i in range(41))}
            result = nightly_run.ensure_song_reel_job({}, env)
        self.assertEqual(result["status"], "blocked")
        self.assertFalse(result["seeded"])

    def test_c1_control_lyric_rejected(self):
        self.assertFalse(nightly_run._valid_lyric_line("a\u0085b"))

    def test_unknown_status_same_id_not_duplicated(self):
        import datetime as dt
        ist = dt.timezone(dt.timedelta(hours=5, minutes=30))
        tid = "test-reel-" + dt.datetime.now(ist).strftime("%Y%m%d")
        state = {"posts": [{"id": tid, "title": "old"}]}
        result = nightly_run.ensure_reel_job(
            state, {"ENSURE_REEL_JOB": "true"}, force=True)
        self.assertFalse(result["seeded"])
        self.assertEqual(len(state["posts"]), 1)

    def test_scrub_new_secret_shapes(self):
        for raw in ("sk-1234567890abcdef", "123456789:AA" + "x" * 33):
            self.assertIn("[REDACTED]",
                          nightly_run._scrub_secrets(raw))

if __name__ == "__main__":
    unittest.main()

