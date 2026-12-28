"""28 Dec 2026 guarantee2 chunk A (generation/ASR/gate) regression.

Har fix ke saath ulta case: sahi gaana galat wajah se na ruke,
galat gaana ab bhi ruke. Gate (0.85) dheela nahi hua.
Network zero, posting band untouched.
"""
import datetime
import math
import os
import sys
import tempfile
import unittest
import wave
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import generation_jobs as gj
import nightly_run as nr
import song_factory as sf
import song_vocal_quality
import whisper_captions as wc
from song_lyric_alignment import align_reference_lyrics, _token_eq
from song_vocal_quality import _lyric_match

POOL = (
    "dil raat subah shaam geet dhun awaaz yaad khushboo hawa phool "
    "mann khile goonje meethi purana roshni nayi laaye bhar chale "
    "saath tera mera mohabbat yehi kal karta bayaan lafzon aaj "
    "jayegi ban jarurat kabhi likhta liye shok abhi chandni sitara "
    "nadiya kinara safar manzil raasta umeed sapna aankhein zindagi"
).split()


def _lines(counts):
    lines, i = [], 0
    for c in counts:
        lines.append(" ".join(POOL[i:i + c]))
        i += c
    return lines


def _timed(tokens, start=0.0):
    return [{"word": w, "start": start + i * 1.0,
             "end": start + i * 1.0 + 0.8}
            for i, w in enumerate(tokens)]


def _sine_wav(path, seconds=10, silent=False):
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        frames = b"".join(
            (0 if silent else int(
                8000 * math.sin(2 * math.pi * 440 * i / 16000)))
            .to_bytes(2, "little", signed=True)
            for i in range(16000 * seconds))
        wf.writeframes(frames)
    return path


class TranscriptShapes(unittest.TestCase):
    def test_multiword_entry_gate_pass(self):
        lines = _lines([5, 5])
        words = [{"word": " ".join(POOL[:2]), "start": 0.0,
                  "end": 1.8}] + _timed(POOL[2:10], start=2.0)
        m = _lyric_match(lines, words)
        self.assertEqual(m["score"], 1.0, m)
        a = align_reference_lyrics(lines, words, 30.0)
        self.assertEqual(a["status"], "ALIGNED", a["problems"])
        cleaned = wc._clean_words(
            [{"word": "dil se", "start": 0.0, "end": 2.0}])
        self.assertEqual([w["word"] for w in cleaned], ["dil", "se"])
        self.assertLess(cleaned[0]["end"], cleaned[1]["end"])

    def test_zero_long_negative_word_bacha_dust_absurd_reject(self):
        words = wc._clean_words([
            {"word": "dil", "start": -0.2, "end": 0.5},
            {"word": "se", "start": 1.0, "end": 1.0},
            {"word": "mohabbat", "start": 2.0, "end": 22.0}])
        self.assertEqual([w["word"] for w in words],
                         ["dil", "se", "mohabbat"])
        self.assertEqual(words[0]["start"], 0.0)
        self.assertGreater(words[1]["end"], words[1]["start"])
        self.assertEqual(words[2]["end"], 17.0)  # 15s clamp
        self.assertEqual(wc._clean_words(
            [{"word": "hi", "start": 0.0004, "end": 0.00049}]), [])
        self.assertEqual(wc._clean_words(
            [{"word": "hi", "start": 0.0, "end": 14400.0}]), [])
        self.assertEqual(wc._clean_words(
            [{"word": "hi", "start": -5.0, "end": 1.0}]), [])

    def test_tail_overlap_word_alignment_pass_bada_overshoot_fail(self):
        words = wc._clean_words([
            {"word": "dil", "start": 59.0, "end": 60.0},
            {"word": "se", "start": 59.5, "end": 59.9}])
        a = align_reference_lyrics(["dil se"], words, 60.0)
        self.assertEqual(a["status"], "ALIGNED", a["problems"])
        bad = _timed(["dil", "se"], start=58.0)
        bad[1]["start"], bad[1]["end"] = 59.5, 65.0
        a2 = align_reference_lyrics(["dil se"], bad, 60.0)
        self.assertEqual(a2["status"], "WAITING_FOR_LYRIC_ALIGNMENT")

    def test_section_header_problem_nahi_khaali_gaana_fail(self):
        lines = ["[Verse]"] + _lines([5, 5])
        a = align_reference_lyrics(lines, _timed(POOL[:10]), 30.0)
        self.assertEqual(a["status"], "ALIGNED", a["problems"])
        a2 = align_reference_lyrics(["[Verse]", "[Chorus]"],
                                    _timed(POOL[:4]), 30.0)
        self.assertEqual(a2["status"], "WAITING_FOR_LYRIC_ALIGNMENT")

    def test_ank_devanagari_ank_kyun_sapna(self):
        for a, b in (("do", "2"), ("chaar", "4"), ("sau", "100"),
                     ("ek", "१"), ("teen", "३"), ("kyun", "क्यूँ"),
                     ("sapna", "स्वप्न"), ("das", "10")):
            self.assertTrue(_token_eq(a, b), (a, b))
        for a, b in (("do", "3"), ("chaar", "5"), ("dil", "din"),
                     ("kal", "kam")):
            self.assertFalse(_token_eq(a, b), (a, b))

    def test_extra_folded_chorus_pass_ajnabee_fail(self):
        lines = _lines([5, 5])
        good = _timed(POOL[:10])
        repeat = good + _timed(["mohabat"] * 6, start=20.0)
        # mohabbat lines mein nahi hai yahan; apni line ka shabd
        # alag spelling mein dohrao:
        lines2 = ["mohabbat dil mein basi hai",
                  "raat chaand se mili hai"]
        obs = _timed(lines2[0].split() + lines2[1].split()) \
            + _timed(["mohabat"] * 6, start=20.0)
        m = _lyric_match(lines2, obs)
        self.assertEqual(m["extra_words"], 0, m)
        self.assertTrue(m["extra_gate_pass"])
        asal = _timed(lines2[0].split() + lines2[1].split()) \
            + _timed(POOL[20:26], start=20.0)
        m2 = _lyric_match(lines2, asal)
        self.assertFalse(m2["extra_gate_pass"], m2)
        self.assertEqual(_lyric_match(lines, repeat)["score"], 1.0)


class AsrInfraAlt(unittest.TestCase):
    def _verify(self, fake, lines=None):
        orig_tr = wc.transcribe_words
        orig_run = song_vocal_quality.subprocess.run
        orig_pitch = song_vocal_quality._analyze_pitch
        lines = lines or _lines([5, 5, 5, 5])
        try:
            with tempfile.NamedTemporaryFile(
                    suffix=".wav", delete=False) as f:
                f.write(b"RIFF" + b"\x00" * 100)
                audio = f.name
            wc.transcribe_words = fake
            song_vocal_quality.subprocess.run = lambda *a, **k: \
                SimpleNamespace(returncode=0,
                                stdout=b"\x00\x00" * 16000)
            song_vocal_quality._analyze_pitch = lambda s, channels=1: {
                "voiced_ratio": 0.95, "median_f0_hz": 220.0,
                "f0_std_semitones": 2.0, "sustained_note_ratio": 0.9,
                "frame_count": 100, "avg_jitter_st": 0.2,
                "movement_ratio": 0.8, "confidence": 0.9}
            return gj._verify_song_vocals(
                audio, lines, {},
                audio_report={"status": "PASS", "rms_dbfs": -14.0,
                              "problems": [],
                              "duration_seconds": 60.0})
        finally:
            wc.transcribe_words = orig_tr
            song_vocal_quality.subprocess.run = orig_run
            song_vocal_quality._analyze_pitch = orig_pitch
            if "audio" in locals():
                os.unlink(audio)

    def test_5xx_timeout_malformed_infra_wait(self):
        for err in ("Groq Whisper HTTP 503: service unavailable",
                    "Groq Whisper fail: URLError: timed out",
                    "text aur words ka milan nahi hai"):
            # alt bhi wahi error de toh infra wait, attempt na jale
            r = self._verify(lambda *a, **k: {"error": err})
            self.assertEqual(r["status"], "WAITING_FOR_FREE_QUOTA",
                             (err, r))
        self.assertIsNone(gj._asr_infra_wait_label(
            "lyric match too low (0.40)"))

    def test_score_pass_missing_line_alt_saaf_jeeta(self):
        # Primary: 18/20 = 0.90 par ek 5-shabd line ke sirf 3 mile
        # (missing). Alt: 17/20 = 0.85, koi missing nahi.
        lines = _lines([5, 5, 5, 5])
        primary = POOL[:3] + POOL[5:20]          # 18 shabd
        alt = [w for i, w in enumerate(POOL[:20])
               if i not in (0, 6, 12)]           # 17, har line >=4

        def fake(path, env=None, opener=None):
            if (env or {}).get("WHISPER_LANGUAGE") == "hi":
                return {"words": _timed(alt),
                        "text": " ".join(alt), "route": "groq-whisper"}
            return {"words": _timed(primary),
                    "text": " ".join(primary), "route": "groq-whisper"}

        r = self._verify(fake, lines=lines)
        self.assertEqual(r["status"], "VOCAL_OK", r.get("reason"))
        self.assertTrue(r["lyric_alignment_verified"])

    def test_primary_error_alt_transcript_bachaye(self):
        lines = _lines([5, 5])

        def fake(path, env=None, opener=None):
            if (env or {}).get("WHISPER_LANGUAGE") == "hi":
                return {"words": _timed(POOL[:10]),
                        "text": " ".join(POOL[:10]),
                        "route": "groq-whisper"}
            return {"error": "text aur words ka milan nahi hai"}

        r = self._verify(fake, lines=lines)
        self.assertEqual(r["status"], "VOCAL_OK", r.get("reason"))

    def test_galat_transcript_dono_bhasha_fail(self):
        gib = "the quick brown fox jumps over lazy dog runs away"
        r = self._verify(lambda *a, **k: {
            "words": _timed(gib.split()), "text": gib,
            "route": "groq-whisper"})
        self.assertEqual(r["status"], "WAITING_FOR_VOCAL_REVIEW", r)


class GenerationFallback(unittest.TestCase):
    ENV = {"ACE_ENABLED": "true", "ACE_ROUTE": "kaggle",
           "KAGGLE_USERNAME": "testuser", "KAGGLE_KEY": "testkey123",
           "HF_TOKEN": "test-hf-token"}
    ITEM = {"id": "s-g2", "lyrics": ["मोहब्बत दिल में बसी है",
                                     "रात चाँद से मिली है"]}

    def test_kaggle_audio_ready_file_missing_hf_chale(self):
        import kaggle_api
        with tempfile.TemporaryDirectory() as td:
            good = _sine_wav(os.path.join(td, "hf.wav"))
            fb = mock.Mock(return_value={
                "status": "audio-ready", "audio_file": good,
                "space": "openvoicelabs", "attempts": []})
            with mock.patch.object(kaggle_api, "configured",
                                   return_value=True), \
                    mock.patch.object(
                        kaggle_api, "run_song_job",
                        return_value={"status": "audio-ready",
                                      "audio_file": "/nope/x.wav"}), \
                    mock.patch.dict(gj.ACE_SUBMITTERS,
                                    {"fallback": fb}):
                out = gj._run_song(dict(self.ITEM), td, dict(self.ENV))
            self.assertEqual(out["generation_status"], "done", out)
            self.assertEqual(fb.call_count, 1)
            self.assertTrue(any("missing/empty" in a
                                for a in out.get("attempts") or []))

    def test_hf_qa_fail_agle_space_naye_seed_retry(self):
        import kaggle_api
        with tempfile.TemporaryDirectory() as td:
            silent = _sine_wav(os.path.join(td, "silent.wav"),
                               silent=True)
            good = _sine_wav(os.path.join(td, "good.wav"))
            calls = []

            def fb(payload, out_dir, env):
                calls.append(dict(payload))
                if len(calls) == 1:
                    return {"status": "audio-ready",
                            "audio_file": silent,
                            "space": "tk-ace-step", "attempts": []}
                return {"status": "audio-ready", "audio_file": good,
                        "space": "openvoicelabs", "attempts": []}

            with mock.patch.object(kaggle_api, "configured",
                                   return_value=True), \
                    mock.patch.object(
                        kaggle_api, "run_song_job",
                        return_value={"status": "error",
                                      "error": "kaggle down"}), \
                    mock.patch.dict(gj.ACE_SUBMITTERS,
                                    {"fallback": fb}):
                out = gj._run_song(dict(self.ITEM), td, dict(self.ENV))
            self.assertEqual(out["generation_status"], "done", out)
            self.assertEqual(len(calls), 2)
            # Input-pipe (28 Dec): poori recipe wala tk pehle,
            # QA fail par agla openvoicelabs.
            self.assertEqual(calls[1].get("_fallback_order"),
                             ["openvoicelabs"])
            self.assertNotEqual(calls[0].get("seed"),
                                calls[1].get("seed"))
            self.assertTrue(any("agle Space" in a
                                for a in out.get("attempts") or []))

    def test_hf_dono_qa_fail_qa_sach_dono_wajah(self):
        import kaggle_api
        with tempfile.TemporaryDirectory() as td:
            silent = _sine_wav(os.path.join(td, "silent.wav"),
                               silent=True)
            fb = mock.Mock(return_value={
                "status": "audio-ready", "audio_file": silent,
                "space": "openvoicelabs", "attempts": []})
            with mock.patch.object(kaggle_api, "configured",
                                   return_value=True), \
                    mock.patch.object(
                        kaggle_api, "run_song_job",
                        return_value={"status": "error",
                                      "error": "kaggle down"}), \
                    mock.patch.dict(gj.ACE_SUBMITTERS,
                                    {"fallback": fb}):
                out = gj._run_song(dict(self.ITEM), td, dict(self.ENV))
            self.assertNotEqual(out["generation_status"], "done")
            self.assertEqual(fb.call_count, 2)
            self.assertIn("pehli HF koshish",
                          out.get("generation_error") or "")

    def test_bestof_seed_har_batch_naye(self):
        # Seed formula: base badle toh saare best-of seed badlein.
        def seeds(base):
            return [sf.deterministic_seed(
                "lyr", "style", 80, 35, "bestof", str(base), str(i))
                for i in range(1, 6)]
        self.assertTrue(set(seeds(111)).isdisjoint(seeds(222)))
        self.assertEqual(seeds(111), seeds(111))

    def test_ace_spaces_exceeded_par_baaki_space_chalein(self):
        sys.path.insert(0, os.path.join(
            os.path.dirname(__file__), "..", "ace_kaggle"))
        import ace_spaces
        calls = []

        def fake_call(name, payload, token=None, timeout=None,
                      env=None):
            calls.append(name)
            if name == "tk-ace-step":
                raise RuntimeError("max duration exceeded")
            raise RuntimeError("quota exceeded for zerogpu")

        with tempfile.TemporaryDirectory() as td, \
                mock.patch.object(ace_spaces, "call_space",
                                  fake_call):
            out = ace_spaces.submit_with_fallback(
                {"style": "s", "lyrics": "[Verse]\nदिल है",
                 "vocal_language": "hi", "bpm": 84, "duration": 30,
                 "thinking": True, "seed": 1, "shift": 3.0}, td,
                env={"ACE_ENABLED": "true", "HF_TOKEN": "t"})
        # pehla exceeded par ruka nahi, dusra quota par ruk gaya
        self.assertEqual(calls, ["tk-ace-step", "openvoicelabs"])
        self.assertEqual(out["status"], "error")


class TakeLoopAsrWait(unittest.TestCase):
    def test_asr_wait_take_baad_cached_take_pass(self):
        with tempfile.TemporaryDirectory() as td:
            files = []
            for i in range(2):
                p = os.path.join(td, f"take{i}.wav")
                with open(p, "wb") as fh:
                    fh.write(b"RIFF" + b"\x00" * 100)
                files.append(p)
            takes = [{"generation_status": "done", "file": files[i],
                      "seed": i + 1, "style_sha256": "s" * 64,
                      "lyrics_sha256": "l" * 64,
                      "audio_report": {"duration_seconds": 40.0}}
                     for i in range(2)]

            def fake_song(item, out_dir, env_):
                out = dict(takes[0])
                out["takes"] = takes
                return out

            def fake_verify(path, lines, env_, audio_report=None):
                if path == files[0]:
                    return {"voice": False, "vocal_verified": False,
                            "lyric_alignment_verified": False,
                            "status": "WAITING_FOR_FREE_QUOTA",
                            "asr_infra_wait": "Groq quota",
                            "reason": "quota",
                            "vocal_report": {"status": "WAITING"},
                            "alignment": {}}
                return {"voice": True, "vocal_verified": True,
                        "lyric_alignment_verified": True,
                        "status": "VOCAL_OK", "reason": "",
                        "vocal_report": {
                            "status": "VOCAL_OK",
                            "singing_confidence": 0.9,
                            "lyric_match": {
                                "score": 0.95, "matched_words": 19,
                                "expected_words": 20,
                                "extra_words": 0,
                                "missing_lines": []}},
                        "alignment": {"status": "ALIGNED",
                                      "problems": []}}

            item = {"id": "song-g2", "channel": "snap",
                    "kind": "song", "reel_kind": "song",
                    "lines": ["अधूरा दिल दिखा सुहाना",
                              "भीगी रात में चाँदनी"]}
            # render aage na badhe: MP3/render mock se roko, sirf
            # take chunav parkho — vocal pass ke baad ka raasta
            # purana hai. _make_mp3_derivative fail bhi chalega,
            # bas WAITING_FOR_FREE_QUOTA nahi aana chahiye.
            with mock.patch.object(gj, "_run_song", fake_song), \
                    mock.patch.object(gj, "_verify_song_vocals",
                                      fake_verify), \
                    mock.patch.object(
                        gj, "_make_mp3_derivative",
                        return_value={"error": "test stop"}):
                try:
                    out = gj._run_reel(item, td, {})
                except Exception:
                    out = {"generation_status": "render-stage"}
            self.assertNotEqual(out.get("generation_status"),
                                "WAITING_FOR_FREE_QUOTA", out)


class BufferFrozen(unittest.TestCase):
    def test_llm_teesri_fail_local_fallback_seed(self):
        now = datetime.datetime(2026, 12, 19, 6, 0,
                                tzinfo=datetime.timezone.utc)
        week_id = sf.weekly_song_id(now)
        state = {"posts": [], "generation_jobs": [],
                 "weeklySongBufferAttempts": {week_id: 2}}
        env = {"WEEKLY_QUEUE_ENABLED": "true"}
        with mock.patch(
                "dynamic_prompt_engine._llm",
                side_effect=RuntimeError("provider down")):
            out = nr.ensure_weekly_song_buffer(state, env, moment=now)
        self.assertTrue(out.get("seeded"), out)
        self.assertEqual(out.get("provider"),
                         "local-original-fallback")
        self.assertTrue(state["posts"])

    def test_llm_pehli_fail_retry_fallback_nahi(self):
        now = datetime.datetime(2026, 12, 19, 6, 0,
                                tzinfo=datetime.timezone.utc)
        state = {"posts": [], "generation_jobs": []}
        env = {"WEEKLY_QUEUE_ENABLED": "true"}
        with mock.patch(
                "dynamic_prompt_engine._llm",
                side_effect=RuntimeError("provider down")):
            out = nr.ensure_weekly_song_buffer(state, env, moment=now)
        self.assertEqual(out.get("status"), "RETRY_NEXT_NIGHT", out)
        self.assertFalse(state["posts"])

    def test_frozen_manual_replace_done_nahi(self):
        now = datetime.datetime(2026, 12, 19, 6, 0,
                                tzinfo=datetime.timezone.utc)
        old = sf.canonical_lyrics_record(
            ["dil raat subah shaam", "geet dhun awaaz yaad"], "purana")
        new = sf.canonical_lyrics_record(
            ["nadiya kinara safar manzil", "raasta umeed sapna aankhein"],
            "naya")
        state = {"posts": [], "generation_jobs": []}
        r1 = sf.ensure_weekly_song_job(state, old, moment=now)
        self.assertTrue(r1["seeded"])
        job = state["posts"][0]
        job["generation_status"] = "waiting_for_lyrics"
        job["vocal_attempts"] = 3
        job["song_improvement"] = {"escalation": {"seed": 5}}
        # Bina manual haan: freeze barkarar
        r2 = sf.ensure_weekly_song_job(state, new, moment=now)
        self.assertEqual(r2["status"], "CONFLICT", r2)
        # Manual replace: kharab freeze badle, purane nishan saaf
        r3 = sf.ensure_weekly_song_job(
            state, new, moment=now, replace_frozen=True)
        self.assertTrue(r3["seeded"], r3)
        self.assertEqual(job["lyrics_id"],
                         new["display_lyrics_sha256"])
        self.assertEqual(job["vocal_attempts"], 0)
        self.assertNotIn("song_improvement", job)
        # Done/ready gaana manual se bhi overwrite nahi
        job["generation_status"] = "done"
        job["package_ready"] = True
        r4 = sf.ensure_weekly_song_job(
            state, old, moment=now, replace_frozen=True)
        self.assertIn(r4["status"], ("CONFLICT", "EXISTS"), r4)
        self.assertEqual(job["lyrics_id"],
                         new["display_lyrics_sha256"])


class LogSaboot(unittest.TestCase):
    def test_compact_qa_saari_line_extra_alignment(self):
        report = {
            "status": "WAITING_FOR_VOCAL_REVIEW",
            "singing_confidence": 0.42,
            "asr_infra_wait": "Groq quota",
            "lyric_match": {
                "score": 0.9, "matched_words": 36,
                "expected_words": 40, "extra_words": 7,
                "extra_ratio": 0.175, "missing_lines": ["line 8"],
                "line_matches": [
                    {"line": f"line {i}", "matched_words": 4,
                     "expected_words": 5} for i in range(8)]},
        }
        compact = gj._compact_vocal_qa(
            report, {"status": "WAITING_FOR_LYRIC_ALIGNMENT",
                     "problems": ["line 7 span zyada"]})
        self.assertEqual(
            len(compact["lyric_match"]["line_matches"]), 8)
        self.assertEqual(compact["lyric_match"]["extra_words"], 7)
        self.assertEqual(compact["alignment_problems"],
                         ["line 7 span zyada"])
        self.assertEqual(compact["asr_infra_wait"], "Groq quota")


if __name__ == "__main__":
    unittest.main(verbosity=2)
