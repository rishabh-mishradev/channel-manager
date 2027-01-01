"""Guarantee2-C orchestration/quota/deadline/verdict (28 Dec), offline.

Jad jo parkhe jaate hain:
1) Blocked/failed weekly gaana owner-review mein hamesha nahi atkega;
   agle din badli cycle se requeue (veto wala ab bhi rukega).
2) Lyrics LLM 3 baar fail = local fallback seed, owner-review nahi.
3) Quota wait 7 din se zyada = cycle requeue, hamesha band nahi.
4) Song quota gate photo route bhi parkhe — saare photo route
   khatm/keyless hon toh Kaggle jalne se pehle WAITING.
5) CF quota par Agnes backup tabhi jab Agnes ledger cap bacha ho.
6) Verdict sach: done+gayab channel/waiting gaana = partial_pass,
   approval_ready duplicate id dobara nahi ginta, waiting wajah
   annotation mein aati hai.
7) Deadline andar bhi: vocal retry/escalation/render-regen deadline
   paar nahi ghumega, ASR budget deadline se bandha hai.
8) Preflight song/ASR route sach + purani file stale sach.
9) Auto-resume song cycle reset (quota wait hamesha band nahi).
Network zero, posting band untouched.
"""
import datetime
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.abspath(__file__)), ".."))

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
MONDAY = datetime.datetime(2026, 12, 21, 2, 0, tzinfo=IST)  # W52
WEEK = "2026-W52"
SONG_ID = "snap-song-2026-W52"


def _song_state(status, **extra):
    item = {"id": SONG_ID, "channel": "snap", "kind": "song_master",
            "reel_kind": "song", "generation_kind": "song_reel",
            "week_key": WEEK, "generation_status": status,
            "status": status,
            "lines": ["अधूरा दिल दिखा सुहाना"] * 8,
            "lyrics": "\n".join(["अधूरा दिल दिखा सुहाना"] * 8)}
    item.update(extra)
    return {"posts": [dict(item)], "generation_jobs": [item]}


class BufferBlockedRetry(unittest.TestCase):
    ENV = {"WEEKLY_QUEUE_ENABLED": "true"}

    def test_blocked_gaana_agla_din_requeue(self):
        import nightly_run as nr
        state = _song_state(
            "blocked", generation_error="photo gate fail: dup",
            finished_at="2026-12-19T20:00:00+00:00",
            song_buffer_attempts=1)
        out = nr.ensure_weekly_song_buffer(state, self.ENV, MONDAY)
        self.assertEqual(out["status"], "REQUEUED", out)
        self.assertEqual(
            state["generation_jobs"][0]["generation_status"], "queued")

    def test_blocked_gaana_usi_din_dobara_nahi(self):
        import nightly_run as nr
        state = _song_state(
            "blocked", generation_error="photo gate fail",
            finished_at="2026-12-21T01:00:00+05:30",
            song_buffer_attempts=1)
        out = nr.ensure_weekly_song_buffer(state, self.ENV, MONDAY)
        self.assertNotEqual(out["status"], "REQUEUED", out)
        self.assertEqual(
            state["generation_jobs"][0]["generation_status"], "blocked")

    def test_blocked_veto_owner_review_barkarar(self):
        import nightly_run as nr
        state = _song_state(
            "blocked", generation_error="rights red — owner review",
            rights="red", finished_at="2026-12-20T20:00:00+00:00")
        out = nr.ensure_weekly_song_buffer(state, self.ENV, MONDAY)
        self.assertEqual(out["status"], "WAITING_FOR_OWNER_REVIEW", out)
        self.assertEqual(
            state["generation_jobs"][0]["generation_status"], "blocked")

    def test_quota_wait_7din_cycle_requeue(self):
        import nightly_run as nr
        state = _song_state(
            "WAITING_FOR_FREE_QUOTA", song_buffer_attempts=1,
            waiting_since="2026-12-10T20:30:00+00:00")
        out = nr.ensure_weekly_song_buffer(state, self.ENV, MONDAY)
        self.assertEqual(out["status"], "REQUEUED", out)
        self.assertEqual(
            state["generation_jobs"][0]["generation_status"], "queued")
        self.assertIn("7 din", out.get("wajah") or "")

    def test_lyrics_llm_fail_fallback_seed(self):
        import nightly_run as nr
        state = {"posts": [], "generation_jobs": []}
        sunday = datetime.datetime(2026, 12, 20, 2, 0, tzinfo=IST)
        with mock.patch("dynamic_prompt_engine._llm",
                        side_effect=RuntimeError("quota")):
            outs = [nr.ensure_weekly_song_buffer(
                state, self.ENV, sunday) for _ in range(4)]
        # 3 fail ke baad local fallback se seed — owner-review nahi
        self.assertTrue(any(o.get("seeded") for o in outs), outs)
        self.assertNotEqual(outs[-1]["status"],
                            "WAITING_FOR_OWNER_REVIEW", outs)


class QuotaGatePhoto(unittest.TestCase):
    def _state(self):
        return {"posts": [], "generation_jobs": [{
            "id": SONG_ID, "channel": "snap", "kind": "song_master",
            "reel_kind": "song", "generation_kind": "song_reel",
            "generation_status": "queued",
            "lines": ["line"] * 8}]}

    def test_photo_route_sab_khatm_song_waiting_kaggle_se_pehle(self):
        import nightly_run as nr
        state = self._state()
        state["provider_usage_ledger"] = {
            "date": nr._ist_today(),
            "usage": {"cloudflare_flux": 25, "agnes": 120,
                      "pixabay": 200},
            "recorded_ids": []}
        env = {"KAGGLE_USERNAME": "u", "KAGGLE_KEY": "k",
               "HF_TOKEN": "hf_x", "CLOUDFLARE_ACCOUNT_ID": "a",
               "CLOUDFLARE_API_TOKEN": "t", "AGNES_API_KEY": "k",
               "PIXABAY_API_KEY": "p"}
        decisions = nr._provider_quota_gate(state, env)
        item = state["generation_jobs"][0]
        self.assertEqual(item["generation_status"],
                         "WAITING_FOR_FREE_QUOTA", decisions)
        self.assertIn("photo", item["generation_error"].lower())

    def test_photo_route_bacha_song_chalega(self):
        import nightly_run as nr
        state = self._state()
        env = {"KAGGLE_USERNAME": "u", "KAGGLE_KEY": "k",
               "CLOUDFLARE_ACCOUNT_ID": "a",
               "CLOUDFLARE_API_TOKEN": "t"}
        nr._provider_quota_gate(state, env)
        item = state["generation_jobs"][0]
        self.assertEqual(item["generation_status"], "queued")
        self.assertTrue(item.get("quota_photo_route"))

    def test_song_key_hi_nahi_waiting_blocked_nahi(self):
        import nightly_run as nr
        state = self._state()
        decisions = nr._provider_quota_gate(state, {})
        item = state["generation_jobs"][0]
        self.assertEqual(item["generation_status"],
                         "WAITING_FOR_FREE_GPU", decisions)

    def test_cf_quota_agnes_cap_khatm_backup_jhooth_nahi(self):
        import nightly_run as nr
        state = self._state()
        state["provider_usage_ledger"] = {
            "date": nr._ist_today(), "usage": {"agnes": 120},
            "recorded_ids": []}
        with tempfile.TemporaryDirectory() as td:
            pf = os.path.join(td, "model-preflight.json")
            with open(pf, "w", encoding="utf-8") as fh:
                json.dump({"results": [{
                    "provider": "cloudflare",
                    "model": "@cf/black-forest-labs/flux-1-schnell",
                    "status": "dead", "http": 429,
                    "wajah": "neurons quota khatm"}],
                    "vision_alive": True}, fh)
            env = {"MODEL_PREFLIGHT_PATH": pf, "AGNES_API_KEY": "k"}
            out = nr._apply_cloudflare_quota_stop(state, env)
        self.assertTrue(out["exhausted"], out)
        self.assertEqual(len(out["waiting"]), 1, out)


class VerdictSach(unittest.TestCase):
    def _ready(self, jid, channel="snap", kind="reel"):
        return {"id": jid, "channel": channel, "kind": kind,
                "generation_status": "done", "artifact": "a.mp4",
                "approval_pending": True, "package_ready": True,
                "remote_verified": True,
                "media_url": "https://example.com/a.mp4"}

    def test_done_gayab_channel_partial_pass(self):
        import nightly_run as nr
        gate = nr.gate_verdict(
            {"generation_jobs": [self._ready("r1")]}, event="schedule")
        self.assertEqual(gate["verdict"], "partial_pass", gate)
        self.assertEqual(gate["exit_code"], 0, gate)
        self.assertIn("gayab", gate["wajah"])
        ann = nr._gate_annotations(gate)
        self.assertTrue(any("gayab" in a for a in ann), ann)

    def test_done_waiting_gaana_partial_pass(self):
        import nightly_run as nr
        jobs = [self._ready("r1"), self._ready("r2", "editing"),
                self._ready("r3", "ramtech"),
                {"id": SONG_ID, "channel": "snap", "kind": "song",
                 "generation_status": "WAITING_FOR_FREE_QUOTA",
                 "error": "quota khatm reset 5:30"}]
        gate = nr.gate_verdict({"generation_jobs": jobs},
                               event="schedule")
        self.assertEqual(gate["verdict"], "partial_pass", gate)
        self.assertIn("quota khatm", gate["wajah"])

    def test_approval_ready_duplicate_id_ek_baar(self):
        import nightly_run as nr
        jobs = [self._ready("r1"), dict(self._ready("r1")),
                self._ready("r2", "editing"),
                self._ready("r3", "ramtech")]
        gate = nr.gate_verdict({"generation_jobs": jobs},
                               event="schedule")
        self.assertEqual(gate["approval_ready"], 3, gate)

    def test_waiting_wajah_annotation_mein(self):
        import nightly_run as nr
        jobs = [{"id": SONG_ID, "channel": "snap", "kind": "song",
                 "generation_status": "queued",
                 "error": "generation deadline poora"}]
        gate = nr.gate_verdict({"generation_jobs": jobs},
                               event="schedule")
        self.assertEqual(gate["verdict"], "waiting", gate)
        self.assertIn("deadline", gate["wajah"])
        ann = nr._gate_annotations(gate)
        self.assertTrue(any("deadline" in a for a in ann), ann)

    def test_state_jobs_khaali_ready_daava_fail(self):
        import nightly_run as nr
        gate = nr.gate_verdict(
            {"generation_jobs": [self._ready("r1")],
             "state_jobs": []}, event="schedule")
        self.assertEqual(gate["verdict"], "fail", gate)


class DeadlineAndar(unittest.TestCase):
    LINES = ["अधूरा दिल दिखा सुहाना", "भीगी रात में चाँदनी"]

    def _song_item(self):
        return {"id": "song-dl", "channel": "snap", "kind": "song",
                "reel_kind": "song", "lines": self.LINES}

    def test_vocal_retry_deadline_paar_nahi(self):
        # Single-take fail par dusra Kaggle push deadline ke andar
        # na samaaye toh WAITING, step-kill nahi.
        import generation_jobs as gj
        calls = []
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "take.wav")
            with open(p, "wb") as fh:
                fh.write(b"RIFF" + b"\x00" * 100)

            def fake_song(item, out_dir, env_):
                calls.append(1)
                time.sleep(0.05)
                return {"generation_status": "done", "file": p,
                        "seed": 1, "audio_report": {}}

            def fake_verify(path, lines, env_, audio_report=None):
                return {"voice": True, "vocal_verified": False,
                        "lyric_alignment_verified": False,
                        "status": "WAITING_FOR_VOCAL_REVIEW",
                        "reason": "score kam",
                        "vocal_report": {"lyric_match": {
                            "score": 0.5, "missing_lines": ["x"]}},
                        "alignment": {}}
            env = {"GENERATION_DEADLINE_EPOCH":
                   str(time.time() + 20 * 60),
                   "SONG_DETERMINISTIC_FALLBACK": "false"}
            with mock.patch.object(gj, "_run_song", fake_song), \
                    mock.patch.object(gj, "_verify_song_vocals",
                                      fake_verify):
                out = gj._run_reel(self._song_item(), td, env)
        self.assertEqual(len(calls), 1, out)
        self.assertEqual(out["generation_status"],
                         "WAITING_FOR_VOCAL_REVIEW", out)
        self.assertIn("deadline", str(out.get("generation_error")
                                      or out.get("error") or ""))

    def test_escalation_guard_buffer_sach(self):
        import generation_jobs as gj
        # 50 min bache: kaggle 35 + vocal/photo/render buffer —
        # purana guard (35+12=47) haan bolta tha, asal nahi samaata.
        env = {"GENERATION_DEADLINE_EPOCH": str(time.time() + 50 * 60),
               "KAGGLE_POLL_MAX_SECONDS": "2100",
               "ACE_ENABLED": "true", "HF_TOKEN": "x"}
        ok, wajah = gj._song_escalation_guard(env, {})
        self.assertFalse(ok, wajah)
        env2 = {"GENERATION_DEADLINE_EPOCH":
                str(time.time() + 90 * 60),
                "KAGGLE_POLL_MAX_SECONDS": "2100",
                "ACE_ENABLED": "true", "HF_TOKEN": "x"}
        ok2, _ = gj._song_escalation_guard(env2, {})
        self.assertTrue(ok2)

    def test_asr_budget_deadline_bandha(self):
        import generation_jobs as gj
        remaining = gj._deadline_remaining_minutes(
            {"GENERATION_DEADLINE_EPOCH": str(time.time() + 1800)})
        self.assertTrue(29 < remaining <= 30, remaining)
        self.assertIsNone(gj._deadline_remaining_minutes({}))


class PreflightSach(unittest.TestCase):
    def _report(self, rows, env_extra=None, generated_at=None):
        import nightly_run as nr
        with tempfile.TemporaryDirectory() as td:
            pf = os.path.join(td, "model-preflight.json")
            data = {"results": rows, "vision_alive": True}
            if generated_at:
                data["generated_at"] = generated_at
            with open(pf, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            env = {"MODEL_PREFLIGHT_PATH": pf,
                   "CLOUDFLARE_ACCOUNT_ID": "a",
                   "CLOUDFLARE_API_TOKEN": "t"}
            env.update(env_extra or {})
            return nr._live_preflight_report(env)

    def test_song_route_key_nahi_sach(self):
        rows = [{"provider": "cloudflare",
                 "model": "@cf/black-forest-labs/flux-1-schnell",
                 "status": "alive", "http": 200},
                {"provider": "gemini", "model": "gemini-x",
                 "status": "alive", "http": 200}]
        rep = self._report(rows)
        self.assertFalse(rep["song_route_ok"], rep)
        self.assertTrue(any("kaggle" in w.lower()
                            for w in rep["warnings"]), rep)

    def test_purani_preflight_stale_unknown(self):
        rows = [{"provider": "gemini", "model": "gemini-x",
                 "status": "dead", "http": 404}]
        old = (datetime.datetime.now(datetime.timezone.utc)
               - datetime.timedelta(hours=30)).isoformat()
        rep = self._report(rows, generated_at=old)
        self.assertEqual(rep["status"], "unknown", rep)
        self.assertFalse(rep["blocked"], rep)


class AutoResumeCycle(unittest.TestCase):
    def test_song_resume_seema_cycle_reset(self):
        import supabase_sync as ss
        old = (datetime.datetime.now(datetime.timezone.utc)
               - datetime.timedelta(hours=13)).isoformat()
        state = {"generation_jobs": [{
            "id": SONG_ID, "generation_kind": "song_reel",
            "kind": "song_master", "reel_kind": "song",
            "generation_status": "WAITING_FOR_FREE_GPU",
            "waiting_since": old, "resume_count": 3}], "posts": []}
        out = ss.auto_resume_waiting(
            state, env={"KAGGLE_USERNAME": "u", "KAGGLE_KEY": "k"})
        self.assertEqual(out["resumed"], [SONG_ID], out)
        job = state["generation_jobs"][0]
        self.assertEqual(job["generation_status"], "queued")
        self.assertEqual(job.get("resume_cycles"), 1)


if __name__ == "__main__":
    unittest.main()


class PriorityCarry(unittest.TestCase):
    def test_deadline_epoch_env_mein_wapas(self):
        import generation_jobs as gj
        env = {"GENERATION_DEADLINE_MINUTES": "100"}
        with tempfile.TemporaryDirectory() as td:
            gj.run_queued_jobs(
                {"posts": [], "generation_jobs": []}, td, env=env)
        # Pass-2 naya clock nahi banayega — epoch asal env mein hai
        self.assertIn("GENERATION_DEADLINE_EPOCH", env)
        self.assertGreater(
            float(env["GENERATION_DEADLINE_EPOCH"]), time.time())
