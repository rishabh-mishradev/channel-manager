"""Run #87 jad / run #88 fix (26 Dec 2026): song auto chain.

1) Caption freeze: failed lines style/caption mein nahi, persisted
   purani failed-line addition bhi ignore, har koshish wahi recipe.
2) Seed variety + winner reuse: 7702/7703 hardcode khatm; lyrics hash
   + kul attempt se naya pakka seed, jeeta hua seed pehle.
3) ASR honesty: local base/small Whisper transcript gate ka saboot
   nahi — WAITING_FOR_FREE_QUOTA, vocal fail nahi, attempt nahi jalta.
4) Lyrics freeze: is hafte ke tay lyrics LLM overwrite nahi kar sakta;
   frozen lyrics par doosri lyrics CONFLICT.
5) Attempt log: seed, style-hash, lyrics-hash, whisper route, transcript
   tukda, duration record + annotation mein.
"""
import copy
import hashlib
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import generation_jobs as gj  # noqa: E402
import nightly_run as nr  # noqa: E402
import reel_factory as rf  # noqa: E402
import song_factory as sf  # noqa: E402
import song_vocal_quality as svq  # noqa: E402


class CaptionFreeze(unittest.TestCase):
    def test_failed_lines_style_mein_nahi(self):
        voc = {"reason": "lyric match too low (0.20)",
               "vocal_report": {"lyric_match": {"line_matches": [
                   {"line": "अभी शौक के लिए लिखता हूँ",
                    "matched_words": 1, "expected_words": 6}]}}}
        imp1 = gj._song_improvement_from_vocal(voc, attempt=1)
        imp2 = gj._song_improvement_from_vocal(voc, attempt=2)
        for imp in (imp1, imp2):
            self.assertNotIn("pay special attention",
                             imp["style_addition"])
            self.assertNotIn("अभी शौक", imp["style_addition"])
            self.assertIn("dry upfront male lead vocal",
                          imp["style_addition"])
        self.assertEqual(imp1["style_addition"], imp2["style_addition"])
        self.assertEqual(imp1["style_sha256"], imp2["style_sha256"])
        self.assertEqual(len(imp1["style_sha256"]), 64)
        self.assertEqual(imp1["failed_lines"],
                         ["अभी शौक के लिए लिखता हूँ"])

    def test_persisted_poison_style_ignore(self):
        poison = copy.deepcopy(gj._song_improvement_from_vocal({},
                                                               attempt=1))
        poison["style_addition"] = (
            "pay special attention to clearly singing: अभी शौक")
        style = gj._song_style_with_improvement(rf.ACE_STYLE, poison)
        self.assertNotIn("pay special attention", style)
        self.assertNotIn("अभी शौक", style)
        self.assertIn(gj.SONG_VOCAL_STYLE_ADDITION, style)
        self.assertEqual(
            style,
            gj._song_style_with_improvement(
                rf.ACE_STYLE, gj._song_improvement_from_vocal({},
                                                              attempt=1)))

    def test_ace_style_vocal_forward(self):
        low = rf.ACE_STYLE.lower()
        for part in ("dry upfront male lead vocal", "sparse",
                     "no reverb", "no backing vocals", "no heavy drums"):
            self.assertIn(part, low)


class SeedVariety(unittest.TestCase):
    def test_seed_lyrics_hash_aur_attempt_se_badle(self):
        a = gj._song_improvement_from_vocal(
            {}, attempt=1, lyrics_sha256="a" * 64, attempt_total=1)
        b = gj._song_improvement_from_vocal(
            {}, attempt=1, lyrics_sha256="a" * 64, attempt_total=2)
        c = gj._song_improvement_from_vocal(
            {}, attempt=1, lyrics_sha256="b" * 64, attempt_total=1)
        self.assertNotEqual(a["escalation"]["seed"],
                            b["escalation"]["seed"])
        self.assertNotEqual(a["escalation"]["seed"],
                            c["escalation"]["seed"])
        self.assertIsInstance(a["escalation"]["seed"], int)
        self.assertNotIn(a["escalation"]["seed"], (7702, 7703))

    def test_winner_seed_pehle(self):
        w = gj._song_improvement_from_vocal(
            {}, attempt=1, lyrics_sha256="a" * 64, attempt_total=5,
            winner_seed=123456789)
        self.assertEqual(w["escalation"]["seed"], 123456789)
        nxt = gj._song_improvement_from_vocal(
            {}, attempt=2, lyrics_sha256="a" * 64, attempt_total=5,
            winner_seed=123456789)
        self.assertNotEqual(nxt["escalation"]["seed"], 123456789)

    def test_run_song_payload_frozen_style_aur_winner_seed(self):
        lines = ["अभी शौक के लिए लिखता हूँ",
                 "कभी ज़रूरत बन जाएगी"]
        rec = sf.canonical_lyrics_record(lines, "गाना")
        item = {"id": "snap-song-test", "channel": "snap",
                "kind": "song", "lines": lines, "title": "गाना",
                "song_winner": {
                    "seed": 123456789,
                    "lyrics_sha256": rec["singing_lyrics_sha256"]}}
        with tempfile.TemporaryDirectory() as td:
            out = gj._run_song(item, td, {})
            jf = out.get("file") or ""
            self.assertTrue(jf.endswith("." + "json"))
            with open(jf, encoding="utf-8") as fh:
                job = json.load(fh)["jobs"][0]
            self.assertEqual(job["seed"], 123456789)
            # Guarantee3-Model: caption dedupe hokar 512 seema ke
            # andar (pehle 524 thi, vocal tail kat jata tha);
            # dohraaye phrase ek baar, shift turbo 3.0 job mein.
            self.assertLessEqual(len(job["style"]), 512)
            self.assertEqual(
                job["style"].lower().count(
                    "dry upfront male lead vocal"), 1)
            self.assertIn("clear Hindi pronunciation", job["style"])
            self.assertEqual(job["shift"], 3.0)
            self.assertNotIn("pay special attention", job["style"])


class BestOfN(unittest.TestCase):
    LINES = ["अभी शौक के लिए लिखता हूँ",
             "कभी ज़रूरत बन जाएगी"]

    def test_kjob_mein_6_alag_seed_ek_batch(self):
        import kaggle_api
        captured = []

        def fake_run(kjob, out_dir, env=None, **kw):
            captured.append(dict(kjob))
            return {"status": "error", "error": "HTTP 500"}

        env = {"ACE_ROUTE": "kaggle", "KAGGLE_USERNAME": "u",
               "KAGGLE_KEY": "k"}
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.object(kaggle_api, "configured",
                                  return_value=True), \
                mock.patch.object(kaggle_api, "run_song_job",
                                  side_effect=fake_run):
            gj._run_song(
                {"id": "song88b", "channel": "snap", "kind": "song",
                 "lines": self.LINES}, td, env)
            seeds = captured[0].get("batch_seeds")
            self.assertEqual(len(seeds), 6)
            self.assertEqual(len(set(seeds)), 6)
            self.assertEqual(captured[0]["seed"], seeds[0])
            self.assertIn("अभी शौक", captured[0]["lyrics"])
            env2 = dict(env, ACE_BEST_OF="1")
            gj._run_song(
                {"id": "song88b2", "channel": "snap", "kind": "song",
                 "lines": self.LINES}, td, env2)
            self.assertNotIn("batch_seeds", captured[1])

    def test_takes_best_of_se_output(self):
        import kaggle_api
        import song_audio_quality as saq
        with tempfile.TemporaryDirectory() as td:
            files = []
            for i in range(3):
                p = os.path.join(td, f"t{i}.wav")
                with open(p, "wb") as fh:
                    fh.write(b"RIFF" + b"\x00" * 100)
                files.append(p)
            takes = [{"status": "audio-ready", "audio_file": p,
                      "seed": 100 + i, "job_id": f"x-s{i + 1}"}
                     for i, p in enumerate(files)]
            env = {"ACE_ROUTE": "kaggle", "KAGGLE_USERNAME": "u",
                   "KAGGLE_KEY": "k"}
            with mock.patch.object(kaggle_api, "configured",
                                   return_value=True), \
                    mock.patch.object(
                        kaggle_api, "run_song_job",
                        return_value={"status": "audio-ready",
                                      "audio_file": files[0],
                                      "seed": 100, "takes": takes}), \
                    mock.patch.object(
                        saq, "inspect_song_audio",
                        return_value={"ok": True,
                                      "duration_seconds": 40,
                                      "codec": "wav", "channels": 1,
                                      "audio_sha256": "a" * 64}):
                out = gj._run_song(
                    {"id": "song88t", "channel": "snap",
                     "kind": "song", "lines": self.LINES}, td, env)
        self.assertEqual(out.get("generation_status"), "done")
        got = out.get("takes") or []
        self.assertEqual(len(got), 3)
        self.assertEqual([t.get("seed") for t in got], [100, 101, 102])

    def test_run_reel_batch_best_take_chunta_hai(self):
        calls = []
        orig_run, orig_ver = gj._run_song, gj._verify_song_vocals
        with tempfile.TemporaryDirectory() as td:
            files = []
            for i in range(3):
                p = os.path.join(td, f"take{i}.wav")
                with open(p, "wb") as fh:
                    fh.write(b"RIFF" + b"\x00" * 100)
                files.append(p)
            takes = [{"generation_status": "done", "file": files[i],
                      "seed": 10 * (i + 1),
                      "style_sha256": "s" * 64,
                      "lyrics_sha256": "l" * 64,
                      "audio_report": {"duration_seconds": 40.0 + i}}
                     for i in range(3)]

            def fake_song(item, out_dir, env):
                calls.append(dict(item))
                out = dict(takes[0])
                out["takes"] = takes
                return out

            scores = {}

            def fake_verify(path, lines, env, audio_report=None):
                idx = files.index(path)
                score, missing = [(0.5, 2), (0.9, 1), (0.7, 1)][idx]
                scores[path] = score
                return {"voice": True, "vocal_verified": False,
                        "lyric_alignment_verified": False,
                        "status": "WAITING_FOR_VOCAL_REVIEW",
                        "reason": f"score {score}",
                        "vocal_report": {
                            "status": "WAITING_FOR_VOCAL_REVIEW",
                            "lyric_match": {
                                "score": score, "matched_words": 5,
                                "expected_words": 10,
                                "missing_lines": ["x"] * missing},
                            "whisper_route": "groq-whisper"},
                        "alignment": {}}

            gj._run_song, gj._verify_song_vocals = fake_song, fake_verify
            try:
                out = gj._run_reel(
                    {"id": "song88bt", "channel": "snap",
                     "kind": "song", "reel_kind": "song",
                     "lines": self.LINES}, td, {"SONG_DETERMINISTIC_FALLBACK": "false"})
            finally:
                gj._run_song, gj._verify_song_vocals = orig_run, orig_ver
        # Guarantee-C 28 Dec: best-of fail par usi run escalation
        # batch (doosra push, 3 take) — kul 2 batch call.
        self.assertEqual(len(calls), 2)
        self.assertEqual(out.get("generation_status"),
                         "WAITING_FOR_VOCAL_REVIEW")
        self.assertEqual(out.get("file"), files[1])
        self.assertEqual(
            out["vocal_report"]["lyric_match"]["score"], 0.9)
        log = out.get("song_attempt_log") or []
        self.assertEqual(len(log), 6)
        self.assertEqual([x["seed"] for x in log],
                         [10, 20, 30, 10, 20, 30])
        self.assertEqual(out.get("vocal_attempts_total"), 6)

    def test_kaggle_api_batch_notebook_aur_extract(self):
        import kaggle_api as ka
        base = {"id": "ace-song", "lyrics": "अभी शौक",
                "style": "sad ballad", "bpm": 84, "duration": 30,
                "vocal_language": "hi", "seed": 11,
                "batch_seeds": [11, 22, 33]}
        pushes = []

        def fake_push(env, job, opener=None):
            pushes.append(job)
            return {"versionNumber": 5}

        with mock.patch.object(ka, "configured", return_value=True), \
                mock.patch.object(ka, "push_kernel", side_effect=fake_push), \
                mock.patch.object(
                    ka, "kernel_status_detail",
                    return_value={"status": "complete", "detail": ""}), \
                mock.patch.object(ka, "download_output",
                                  return_value=b"zipbytes"), \
                mock.patch.object(
                    ka, "extract_audio",
                    side_effect=lambda zb, out_dir, job_id=None,
                    expected_lyrics_sha256=None, expected_seed=None: {
                        "status": "audio-ready", "job_id": job_id,
                        "seed": expected_seed,
                        "audio_file": f"{job_id}.wav"}):
            res = ka.run_song_job(
                base, tempfile.gettempdir(),
                env={"KAGGLE_USERNAME": "u", "KAGGLE_KEY": "k"},
                sleep=lambda s: None)
            nb = ka.build_notebook(pushes[0],
                                   env={"KAGGLE_USERNAME": "u"})
        self.assertEqual(len(pushes), 1)
        self.assertEqual(len(pushes[0].get("batch_jobs") or []), 3)
        self.assertIn("ace-song-s1", nb)
        self.assertIn("ace-song-s3", nb)
        self.assertEqual(res.get("status"), "audio-ready")
        self.assertEqual([t["seed"] for t in res["takes"]],
                         [11, 22, 33])


class AsrHonesty(unittest.TestCase):
    def _run_verify(self, tr_result, status="WAITING_FOR_VOCAL_REVIEW"):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "g.wav")
            with open(p, "wb") as fh:
                fh.write(b"RIFF" + b"\x00" * 100)
            seen = {}

            def fake_validate(path, *, expected_lines=None,
                              transcriber=None, audio_report=None):
                tr = transcriber(path)
                seen["tr"] = tr
                return {"status": status, "singing_confidence": 0.6,
                        "lyric_match": {"score": 0.3,
                                        "matched_words": 1,
                                        "expected_words": 5,
                                        "missing_lines": ["x"]},
                        "reasons": ["lyric match too low (0.30)"],
                        "warnings": []}

            with mock.patch.object(svq, "validate_song_vocals",
                                   fake_validate), \
                    mock.patch("whisper_captions.transcribe_words",
                               return_value=tr_result):
                out = gj._verify_song_vocals(
                    p, ["अभी शौक के लिए लिखता हूँ"], {})
        return out, seen

    def test_local_fallback_quota_wait_vocal_fail_nahi(self):
        tr = {"words": [{"word": "अ", "start": 0.0, "end": 0.5}],
              "text": "अ", "route": "faster-whisper-local",
              "model": "base", "local_fallback": True,
              "fallback_model": "base"}
        out, seen = self._run_verify(tr)
        self.assertEqual(out["status"], "WAITING_FOR_FREE_QUOTA")
        self.assertEqual(out.get("reason_code"), "QUOTA_WAIT")
        self.assertTrue(out.get("asr_local_fallback") is True)
        vr = out.get("vocal_report") or {}
        self.assertTrue(vr.get("whisper_local_fallback") is True)
        self.assertEqual(vr.get("whisper_route"), "faster-whisper-local")
        self.assertEqual(vr.get("whisper_model"), "base")
        self.assertIn("whisper_transcript_snippet", vr)

    def test_asr_quota_error_quota_wait(self):
        out, _ = self._run_verify(
            {"error": "Groq Whisper HTTP 429 daily limit exceeded"})
        self.assertEqual(out["status"], "WAITING_FOR_FREE_QUOTA")

    def test_local_fallback_vocal_ok_bhi_gate_pass_nahi(self):
        tr = {"words": [{"word": "अ", "start": 0.0, "end": 0.5}],
              "route": "faster-whisper-local", "model": "base",
              "local_fallback": True}
        out, _ = self._run_verify(tr, status="VOCAL_OK")
        self.assertEqual(out["status"], "WAITING_FOR_FREE_QUOTA")
        self.assertFalse(out.get("vocal_verified"))

    def test_run_reel_asr_wait_attempt_nahi_jalta(self):
        calls = []
        orig_run, orig_ver = gj._run_song, gj._verify_song_vocals
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "g.wav")
            with open(p, "wb") as fh:
                fh.write(b"RIFF" + b"\x00" * 100)

            def fake_song(item, out_dir, env):
                calls.append(dict(item))
                return {"generation_status": "done", "file": p,
                        "seed": 4242, "style_sha256": "s" * 64,
                        "lyrics_sha256": "l" * 64,
                        "audio_report": {"duration_seconds": 41.0}}

            def fake_verify(path, lines, env, audio_report=None):
                return {"voice": False, "vocal_verified": False,
                        "lyric_alignment_verified": False,
                        "status": "WAITING_FOR_FREE_QUOTA",
                        "asr_local_fallback": True,
                        "reason_code": "QUOTA_WAIT",
                        "reason": "ASR free quota/route wait",
                        "vocal_report": {
                            "status": "WAITING_FOR_VOCAL_REVIEW",
                            "whisper_route": "faster-whisper-local",
                            "whisper_local_fallback": True},
                        "alignment": {}}

            gj._run_song, gj._verify_song_vocals = fake_song, fake_verify
            try:
                item = {"id": "song88", "channel": "snap", "kind": "song",
                        "reel_kind": "song",
                        "lines": ["अभी शौक के लिए लिखता हूँ",
                                  "कभी ज़रूरत बन जाएगी"]}
                out = gj._run_reel(item, td, {"SONG_DETERMINISTIC_FALLBACK": "false"})
            finally:
                gj._run_song, gj._verify_song_vocals = orig_run, orig_ver
        self.assertEqual(len(calls), 1)
        self.assertEqual(out.get("generation_status"),
                         "WAITING_FOR_FREE_QUOTA")
        self.assertEqual(out.get("vocal_attempts"), 0)
        self.assertEqual(len(out.get("song_attempt_log") or []), 1)
        log = out["song_attempt_log"][0]
        self.assertEqual(log["seed"], 4242)
        self.assertEqual(log["style_sha256"], "s" * 64)
        self.assertEqual(log["whisper_route"], "faster-whisper-local")
        self.assertEqual(log["duration_sec"], 41.0)


class AttemptLog(unittest.TestCase):
    def test_teen_fail_log_mein_seed_style_route_sab(self):
        calls = []
        orig_run, orig_ver = gj._run_song, gj._verify_song_vocals
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "g.wav")
            with open(p, "wb") as fh:
                fh.write(b"RIFF" + b"\x00" * 100)

            def fake_song(item, out_dir, env):
                calls.append(dict(item))
                imp = item.get("song_improvement") or {}
                seed = (imp.get("escalation") or {}).get("seed") or 111
                return {"generation_status": "done", "file": p,
                        "seed": seed, "style_sha256": "c" * 64,
                        "lyrics_sha256": "d" * 64,
                        "audio_report": {"duration_seconds": 44.0}}

            def fake_verify(path, lines, env, audio_report=None):
                return {"voice": True, "vocal_verified": False,
                        "lyric_alignment_verified": False,
                        "status": "WAITING_FOR_VOCAL_REVIEW",
                        "reason": "lyric match too low (0.50)",
                        "vocal_report": {
                            "status": "WAITING_FOR_VOCAL_REVIEW",
                            "singing_confidence": 0.4,
                            "lyric_match": {
                                "score": 0.50, "matched_words": 5,
                                "expected_words": 10,
                                "missing_lines": ["कभी ज़रूरत बन जाएगी"]},
                            "whisper_route": "groq-whisper",
                            "whisper_model": "whisper-large-v3-turbo",
                            "whisper_transcript_snippet": "अभी शौक",
                            "whisper_local_fallback": False},
                        "alignment": {}}

            gj._run_song, gj._verify_song_vocals = fake_song, fake_verify
            try:
                item = {"id": "song88f", "channel": "snap",
                        "kind": "song", "reel_kind": "song",
                        "lines": ["अभी शौक के लिए लिखता हूँ",
                                  "कभी ज़रूरत बन जाएगी"]}
                out = gj._run_reel(item, td, {"SONG_DETERMINISTIC_FALLBACK": "false"})
            finally:
                gj._run_song, gj._verify_song_vocals = orig_run, orig_ver
        self.assertEqual(len(calls), 3)
        self.assertEqual(out.get("generation_status"),
                         "WAITING_FOR_VOCAL_REVIEW")
        log = out.get("song_attempt_log") or []
        self.assertEqual(len(log), 3)
        self.assertEqual(log[0]["seed"], 111)
        self.assertNotEqual(log[0]["seed"], log[1]["seed"])
        self.assertNotEqual(log[1]["seed"], log[2]["seed"])
        for entry in log:
            self.assertEqual(entry["style_sha256"], "c" * 64)
            self.assertEqual(entry["lyrics_sha256"], "d" * 64)
            self.assertEqual(entry["whisper_route"], "groq-whisper")
            self.assertEqual(entry["whisper_model"],
                             "whisper-large-v3-turbo")
            self.assertEqual(entry["transcript_snippet"], "अभी शौक")
            self.assertEqual(entry["score"], 0.5)
            self.assertEqual(entry["missing_lines"], 1)
            self.assertEqual(entry["duration_sec"], 44.0)
        self.assertEqual(out.get("vocal_attempts"), 3)
        self.assertEqual(out.get("vocal_attempts_total"), 3)


class LyricsFreeze(unittest.TestCase):
    def test_weekly_buffer_existing_lyrics_overwrite_nahi(self):
        moment = __import__("datetime").datetime(
            2026, 12, 26, 2, 0,
            tzinfo=__import__("datetime").timezone(
                __import__("datetime").timedelta(hours=5, minutes=30)))
        week_id = sf.weekly_song_id(moment)
        lines = ["अभी शौक के लिए लिखता हूँ",
                 "कभी ज़रूरत बन जाएगी",
                 "आज लफ़्ज़ों में बयान करता हूँ",
                 "कल यही मोहब्बत बन जाएगी"]
        item = {"id": week_id, "channel": "snap", "kind": "song_master",
                "reel_kind": "song", "generation_kind": "song_reel",
                "lines": lines, "lyrics": "\n".join(lines),
                "script": "\n".join(lines), "title": "गाना",
                "generation_status": "WAITING_FOR_LYRICS",
                "status": "waiting"}
        state = {"posts": [dict(item)],
                 "generation_jobs": [dict(item)]}
        boom = mock.Mock(side_effect=AssertionError("LLM overwrite hua"))
        with mock.patch("dynamic_prompt_engine._llm", boom):
            out = nr.ensure_weekly_song_buffer(
                state, {"WEEKLY_QUEUE_ENABLED": "true"}, moment)
        self.assertEqual(boom.call_count, 0)
        self.assertTrue(out.get("lyrics_frozen"))
        self.assertIn("overwrite band", out.get("wajah", ""))
        for it in state["posts"] + state["generation_jobs"]:
            self.assertEqual(it["lines"], lines)
            self.assertTrue(it.get("lyrics_frozen") is True)
            self.assertEqual(len(it.get("lyrics_sha256") or ""), 64)

    def test_frozen_lyrics_par_doosri_lyrics_conflict(self):
        a = sf.canonical_lyrics_record(
            ["अभी शौक के लिए लिखता हूँ", "कभी ज़रूरत बन जाएगी"], "गाना")
        b = sf.canonical_lyrics_record(
            ["दिल की बात है पुरानी", "रात भर जागा तन्हा"], "गाना")
        state = {}
        r1 = sf.ensure_weekly_song_job(state, a)
        self.assertTrue(r1["seeded"])
        for it in state["posts"] + state["generation_jobs"]:
            it["generation_status"] = "blocked"
        r2 = sf.ensure_weekly_song_job(state, b)
        self.assertEqual(r2["status"], "CONFLICT")
        self.assertIn("overwrite band", r2.get("wajah", ""))
        for it in state["posts"] + state["generation_jobs"]:
            self.assertEqual(it["lines"],
                             ["अभी शौक के लिए लिखता हूँ",
                              "कभी ज़रूरत बन जाएगी"])


class CompactQa(unittest.TestCase):
    def test_route_aur_transcript_compact(self):
        c = gj._compact_vocal_qa({
            "status": "WAITING_FOR_VOCAL_REVIEW",
            "whisper_route": "groq-whisper",
            "whisper_model": "whisper-large-v3-turbo",
            "whisper_language": "hi",
            "whisper_transcript_snippet": "अभी शौक के लिए",
            "whisper_transcript_words": 5,
            "whisper_local_fallback": False})
        self.assertEqual(c["whisper_route"], "groq-whisper")
        self.assertEqual(c["whisper_language"], "hi")
        self.assertEqual(c["whisper_transcript_snippet"],
                         "अभी शौक के लिए")
        self.assertEqual(c["whisper_transcript_words"], 5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
