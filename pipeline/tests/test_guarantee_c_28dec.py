"""Guarantee-C orchestration regression (28 Dec 2026), offline.

1) Deadline reserve asal worst-case + pre-phase hard cap 8 min.
2) Kaggle queue-dead check-existing ke baad, per-kernel;
   seen_running status naam zyada.
3) Quota route-switch runner padhe (photo + song).
4) Best-of fail par usi run escalation batch, quota/deadline guard.
5) Pronunciation aam shabd + item duration shabd-floor.
Network zero, posting band untouched.
"""
import io
import os
import sys
import tempfile
import time
import unittest
import wave
from unittest import mock

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.abspath(__file__)), ".."))


class DeadlineReserve(unittest.TestCase):
    def test_reserve_worst_case(self):
        import generation_jobs as gj
        nightly = {"KAGGLE_POLL_MAX_SECONDS": "2100",
                   "ACE_ENABLED": "true", "HF_TOKEN": "x",
                   "ACE_FALLBACK_TIMEOUT": "180"}
        # 35 kaggle + 12 HF (4x180s: 3 Space + QA-retry) + 6 vocal + 12 render = 65
        self.assertEqual(gj.song_reserve_minutes(nightly), 65)
        self.assertGreater(gj.song_reserve_minutes(nightly), 55)
        # HF configured na ho toh fallback reserve nahi ghusega
        self.assertEqual(gj.song_reserve_minutes(
            {"KAGGLE_POLL_MAX_SECONDS": "2100"}), 53)
        # Poll cap chhota = reserve bhi chhota (env sach)
        self.assertEqual(gj.song_reserve_minutes(
            dict(nightly, KAGGLE_POLL_MAX_SECONDS="600")), 40)

    def test_prephase_hard_cap_8(self):
        import nightly_run as nr
        env = {"ENSURE_REEL_JOB": "true", "ACE_LYRICS": "a|b"}
        self.assertFalse(nr._prephase_skip(
            {}, env, time.monotonic() - 5 * 60))
        self.assertTrue(nr._prephase_skip(
            {}, env, time.monotonic() - 9 * 60))
        self.assertFalse(nr._prephase_skip(
            {}, {}, time.monotonic() - 30 * 60))


class KaggleQueueDead(unittest.TestCase):
    def setUp(self):
        import kaggle_api as ka
        ka._reset_queue_dead()

    def tearDown(self):
        import kaggle_api as ka
        ka._reset_queue_dead()

    def _env(self, user="u", **extra):
        env = {"KAGGLE_USERNAME": user, "KAGGLE_KEY": "k"}
        env.update(extra)
        return env

    def test_check_existing_queue_dead_se_pehle(self):
        import kaggle_api as ka
        ka._mark_queue_dead(9, env=self._env())
        with mock.patch.object(ka, "push_kernel") as push, \
                mock.patch.object(
                    ka, "check_existing_kernel_output",
                    return_value={"status": "audio-ready",
                                  "audio_file": "x.wav",
                                  "reused_existing": True}):
            out = ka.run_song_job(
                {"id": "t", "lyrics": "x"}, tempfile.mkdtemp(),
                env=self._env(KAGGLE_CHECK_EXISTING_FIRST="1"),
                sleep=lambda s: None, expected_version=9)
        self.assertEqual(out["status"], "audio-ready")
        self.assertEqual(push.call_count, 0)

    def test_existing_na_mile_toh_queue_dead_push_roka(self):
        import kaggle_api as ka
        ka._mark_queue_dead(9, env=self._env())
        with mock.patch.object(ka, "push_kernel") as push, \
                mock.patch.object(
                    ka, "check_existing_kernel_output",
                    return_value={"status": "error",
                                  "existing_state": "mismatch",
                                  "error": "purana output"}):
            out = ka.run_song_job(
                {"id": "t", "lyrics": "x"}, tempfile.mkdtemp(),
                env=self._env(KAGGLE_CHECK_EXISTING_FIRST="1"),
                sleep=lambda s: None, expected_version=9)
        self.assertTrue(out.get("queue_dead_cached"))
        self.assertEqual(out.get("kernel_version"), 9)
        self.assertEqual(push.call_count, 0)

    def test_per_kernel_doosra_account_nahi_ruka(self):
        import kaggle_api as ka
        ka._mark_queue_dead(9, env=self._env("u"))
        sleeps = []
        with mock.patch.object(ka, "push_kernel", return_value={}), \
                mock.patch.object(ka, "push_version", return_value=3), \
                mock.patch.object(
                    ka, "kernel_status_detail",
                    return_value={"status": "queued", "detail": ""}):
            out = ka.run_song_job(
                {"id": "t", "lyrics": "x"}, tempfile.mkdtemp(),
                env=self._env("doosra"), sleep=sleeps.append,
                poll_seconds=60, max_seconds=2100)
        # Push hua (queue timeout aaya), cached rok nahi lagi
        self.assertEqual(out["existing_state"], "queued_timeout")
        self.assertFalse(out.get("queue_dead_cached"))

    def test_seen_running_naam_zyada(self):
        import kaggle_api as ka
        for raw in ("in_progress", "executing", "started",
                    "KernelWorkerStatus.RUNNING"):
            with mock.patch.object(
                    ka, "_rpc_call", return_value={"status": raw}):
                info = ka.kernel_status_detail(self._env())
            self.assertEqual(info["status"], "running", raw)
            self.assertTrue(ka._is_started_status(info["status"]))
        self.assertTrue(ka._is_started_status("cancel_requested"))
        self.assertFalse(ka._is_started_status("queued"))
        self.assertFalse(ka._is_started_status("pending"))

    def test_cancel_requested_queue_dead_nahi(self):
        import kaggle_api as ka
        sleeps = []
        with mock.patch.object(ka, "push_kernel", return_value={}), \
                mock.patch.object(ka, "push_version", return_value=9), \
                mock.patch.object(
                    ka, "kernel_status_detail",
                    return_value={"status": "cancel_requested",
                                  "detail": ""}):
            out = ka.run_song_job(
                {"id": "t", "lyrics": "x"}, tempfile.mkdtemp(),
                env=self._env(KAGGLE_QUEUE_MAX_SECONDS="120"),
                sleep=sleeps.append, poll_seconds=60,
                max_seconds=600)
        self.assertEqual(out["existing_state"], "running_timeout")
        self.assertTrue(out.get("seen_running"))
        self.assertFalse(ka._queue_dead_active(self._env()))


class QuotaRouteSwitch(unittest.TestCase):
    def test_photo_route_kram_aur_band(self):
        import generation_jobs as gj
        routes = [("cloudflare", 1), ("agnes", 2), ("pixabay", 3)]
        got = gj._ordered_photo_routes(
            {"quota_route": "agnes",
             "quota_switched_from": "cloudflare_flux"}, routes)
        self.assertEqual([n for n, _ in got], ["agnes", "pixabay"])
        got2 = gj._ordered_photo_routes(
            {"quota_route": "pixabay",
             "quota_switched_from": "cloudflare_flux"}, routes)
        self.assertEqual([n for n, _ in got2], ["pixabay", "agnes"])

    def test_run_image_switch_route_hi_chale(self):
        import generation_jobs as gj
        import gen_images
        from PIL import Image
        import random
        rng = random.Random(7)
        im = Image.new("RGB", (736, 1312))
        px = im.load()
        for y in range(0, 1312, 4):
            for x in range(0, 736, 4):
                v = rng.randint(0, 255)
                for dy in range(4):
                    for dx in range(4):
                        px[x + dx, y + dy] = (v, 255 - v, v // 2)
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=92)
        data = buf.getvalue()
        self.assertGreater(len(data), 5000)
        calls = []

        def cf(prompt, w=576, h=1024, seed=42):
            calls.append("cloudflare")
            raise RuntimeError("cf quota jalna nahi chahiye tha")

        def ag(prompt, w=736, h=1312, seed=42):
            calls.append("agnes")
            return data
        ag._provenance_model = "agnes-test-model"
        env = {"CLOUDFLARE_ACCOUNT_ID": "a",
               "CLOUDFLARE_API_TOKEN": "t", "AGNES_API_KEY": "k",
               "PHOTO_RETRY_SLEEP_SECONDS": "0"}
        item = {"id": "img1", "channel": "snap",
                "image_prompt": "a real village road at dawn",
                "quota_route": "agnes",
                "quota_switched_from": "cloudflare_flux"}
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.object(
                    gen_images, "ROUTES",
                    [("cloudflare", cf), ("agnes", ag)]):
            out = gj._run_image(item, td, env)
        self.assertEqual(calls, ["agnes"])
        self.assertEqual(out.get("generation_status"), "done")
        self.assertEqual(out.get("image_route"), "agnes")

    def test_run_song_kaggle_switch_hf_seedha(self):
        import generation_jobs as gj
        with tempfile.TemporaryDirectory() as td:
            wav_path = os.path.join(td, "hf.wav")
            with wave.open(wav_path, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(16000)
                import math as _m
                frames = b"".join(
                    int(8000 * _m.sin(2 * _m.pi * 440 * i / 16000))
                    .to_bytes(2, "little", signed=True)
                    for i in range(16000 * 35))
                wf.writeframes(frames)
            fb_calls = []

            def fake_fb(payload, out_dir, env):
                fb_calls.append(payload)
                return {"status": "audio-ready",
                        "audio_file": wav_path, "attempts": []}
            item = {"id": "song-q", "channel": "snap",
                    "lines": ["अधूरा दिल दिखा सुहाना",
                              "भीगी रात में चाँदनी"],
                    "quota_route": "hf_zerogpu",
                    "quota_switched_from": "kaggle"}
            env = {"ACE_ENABLED": "true", "HF_TOKEN": "tok",
                   "KAGGLE_USERNAME": "u", "KAGGLE_KEY": "k"}
            with mock.patch.dict(gj.ACE_SUBMITTERS,
                                 {"fallback": fake_fb}), \
                    mock.patch("kaggle_api.run_song_job") as krun:
                out = gj._run_song(item, td, env)
            self.assertEqual(krun.call_count, 0)
            self.assertEqual(len(fb_calls), 1)
            self.assertEqual(out.get("generation_status"), "done")
            self.assertTrue(any("quota switch" in a
                                for a in out.get("attempts") or []))


class EscalationBatch(unittest.TestCase):
    LINES = ["अधूरा दिल दिखा सुहाना", "भीगी रात में चाँदनी"]

    def _run(self, env, item_extra=None):
        import generation_jobs as gj
        # CI network available: deterministic fallback (Edge-TTS) chal
        # jata tha aur status WAITING ki jagah blocked ho jata tha.
        # Test isolation: fallback band, dono mahaul mein same.
        env = dict(env or {})
        env.setdefault("SONG_DETERMINISTIC_FALLBACK", "false")
        calls = []
        with tempfile.TemporaryDirectory() as td:
            files = []
            for i in range(3):
                p = os.path.join(td, f"take{i}.wav")
                with open(p, "wb") as fh:
                    fh.write(b"RIFF" + b"\x00" * 100)
                files.append(p)
            takes = [{"generation_status": "done", "file": files[i],
                      "seed": 10 * (i + 1), "style_sha256": "s" * 64,
                      "lyrics_sha256": "l" * 64,
                      "audio_report": {"duration_seconds": 40.0}}
                     for i in range(3)]

            def fake_song(item, out_dir, env_):
                calls.append((dict(item), dict(env_)))
                out = dict(takes[0])
                out["takes"] = takes
                return out

            def fake_verify(path, lines, env_, audio_report=None):
                return {"voice": True, "vocal_verified": False,
                        "lyric_alignment_verified": False,
                        "status": "WAITING_FOR_VOCAL_REVIEW",
                        "reason": "score kam",
                        "vocal_report": {
                            "status": "WAITING_FOR_VOCAL_REVIEW",
                            "lyric_match": {
                                "score": 0.5, "matched_words": 2,
                                "expected_words": 10,
                                "missing_lines": ["x"]}},
                        "alignment": {}}
            item = {"id": "song-esc", "channel": "snap",
                    "kind": "song", "reel_kind": "song",
                    "lines": self.LINES,
                    "kaggle_kernel_version": 9}
            item.update(item_extra or {})
            with mock.patch.object(gj, "_run_song", fake_song), \
                    mock.patch.object(gj, "_verify_song_vocals",
                                      fake_verify):
                out = gj._run_reel(item, td, env)
        return out, calls

    def test_bestof_fail_usi_run_escalation_batch(self):
        out, calls = self._run({})
        self.assertEqual(len(calls), 2)
        esc_item, esc_env = calls[1]
        self.assertEqual(esc_env.get("ACE_BEST_OF"), "3")
        self.assertNotIn("kaggle_kernel_version", esc_item)
        imp = esc_item.get("song_improvement") or {}
        self.assertEqual(
            (imp.get("escalation") or {}).get("duration_cap"), 32)
        self.assertEqual(out.get("generation_status"),
                         "WAITING_FOR_VOCAL_REVIEW")
        self.assertTrue(
            (out.get("song_escalation_batch") or {}).get("tried"))
        self.assertEqual(out.get("vocal_attempts_total"), 6)

    def test_deadline_guard_escalation_roka(self):
        env = {"GENERATION_DEADLINE_EPOCH": str(time.time() + 600)}
        out, calls = self._run(env)
        self.assertEqual(len(calls), 1)
        esc = out.get("song_escalation_batch") or {}
        self.assertFalse(esc.get("tried"))
        self.assertIn("deadline", esc.get("wajah") or "")

    def test_quota_guard_escalation_roka(self):
        out, calls = self._run(
            {}, {"quota_escalation_allowed": False})
        self.assertEqual(len(calls), 1)
        esc = out.get("song_escalation_batch") or {}
        self.assertFalse(esc.get("tried"))
        self.assertIn("quota", esc.get("wajah") or "")


class PronunciationDuration(unittest.TestCase):
    def test_aam_shabd_map(self):
        import song_factory as sf
        for w in ("adhoora", "dikha", "suhana", "bheegi",
                  "chandni", "barsaat", "deewana", "muskurayi"):
            self.assertIn(w, sf.WORD_PRONUNCIATION)
        rec = sf.canonical_lyrics_record(
            ["adhoora dil dikha suhana", "bheegi raat mein chandni"],
            "t")
        self.assertEqual(rec["status"], "approved-lyrics")
        self.assertEqual(rec["unknown_words"], [])

    def test_item_duration_shabd_floor(self):
        import reel_factory as rf
        import song_factory as sf
        lines = [" ".join(["दिल"] * 10)] * 8  # 80 shabd
        floor = sf.word_duration_floor(lines)
        self.assertEqual(floor, round(80 / 1.5 + 16 + 6))
        p = rf.ace_payload(lines, duration=20, env={})
        self.assertEqual(p["duration"], floor)
        p2 = rf.ace_payload(lines, env={"ACE_DURATION": 20})
        self.assertEqual(p2["duration"], floor)
        # Badi duration floor se upar waisi hi rahegi
        p3 = rf.ace_payload(lines, duration=120, env={})
        self.assertEqual(p3["duration"], 120)


if __name__ == "__main__":
    unittest.main()
