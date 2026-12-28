"""28 Dec 2026 guarantee chunk A (ASR/vocal/buffer) regression.

Rishabh guarantee: gaana sahi wajah bina na ruke.
1. Groq 401/403/empty-words/alt-language quota = infra wait,
   attempt na jale; alt error record ho.
2. Local Whisper transcript cache zeher band.
3. Buffer attempts>=3 owner-review vs vocal cycle-reset takraav:
   naya cycle shuru ho sake.
4. Extra-gate filler pattern lalala/hmmmmm/aah/oho filler mane.
5. 1-2 shabd line global score>=0.85 par missing na mani jaye
   (chhota gaana savdhaan).
Gate dheela nahi: galat transcript/extra asal shabd/chhota
gaana ab bhi rukta hai — har fix ke saath ulta case bhi hai.
"""
import datetime
import json
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import generation_jobs as gj
import nightly_run as nr
import song_vocal_quality
import whisper_captions as wc
from song_lyric_alignment import align_reference_lyrics, short_line_exempt
from song_vocal_quality import _is_filler_word, _lyric_match

POOL = (
    "dil raat subah shaam geet dhun awaaz yaad khushboo hawa phool "
    "mann khile goonje meethi purana roshni nayi laaye bhar chale "
    "saath tera mera mohabbat yehi kal karta bayaan lafzon aaj "
    "jayegi ban jarurat kabhi likhta liye shok abhi chandni sitara "
    "nadiya kinara safar manzil raasta umeed sapna aankhein zindagi"
).split()
assert len(POOL) == len(set(POOL)) >= 48


def _lines(counts):
    lines, i = [], 0
    for c in counts:
        lines.append(" ".join(POOL[i:i + c]))
        i += c
    return lines


def _timed(tokens):
    return [{"word": w, "start": i * 1.0, "end": i * 1.0 + 0.8}
            for i, w in enumerate(tokens)]


def _drop_ranges(tokens, ranges):
    drop = set()
    for a, b in ranges:
        drop.update(range(a, b))
    return [w for i, w in enumerate(tokens) if i not in drop]


class AsrInfraWait(unittest.TestCase):
    def test_label_table(self):
        for err in ("Groq Whisper HTTP 401 (key galat/revoke): x",
                    "Groq Whisper HTTP 403 (permission): x",
                    "Groq Whisper HTTP 429 (quota/rate limit): x",
                    "Whisper ne shabd-timing nahi di (awaaz saaf hai?)",
                    "local Whisper ne shabd nahi diye",
                    # Guarantee2-A: malformed ASR response bhi
                    # infra hai, attempt nahi jalega.
                    "text aur words ka milan nahi hai",
                    "Groq Whisper fail: ValueError: invalid JSON",
                    "Groq Whisper HTTP 503: service unavailable",
                    "GROQ_API_KEY env mein nahi"):
            self.assertIsNotNone(gj._asr_infra_wait_label(err), err)
        for err in ("", None, "lyric match too low (0.40)"):
            self.assertIsNone(gj._asr_infra_wait_label(err), err)

    def _verify(self, fake):
        orig_tr = wc.transcribe_words
        orig_run = song_vocal_quality.subprocess.run
        orig_pitch = song_vocal_quality._analyze_pitch
        lines = _lines([5, 5, 5, 5])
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
                "movement_ratio": 0.8}
            return gj._verify_song_vocals(
                audio, lines, {},
                audio_report={"status": "PASS", "rms_dbfs": -14.0,
                              "problems": [],
                              "duration_seconds": 30.0})
        finally:
            wc.transcribe_words = orig_tr
            song_vocal_quality.subprocess.run = orig_run
            song_vocal_quality._analyze_pitch = orig_pitch
            if "audio" in locals():
                os.unlink(audio)

    def test_401_403_empty_infra_wait_attempt_na_jale(self):
        for err in ("Groq Whisper HTTP 401 (key galat/revoke): x",
                    "Groq Whisper HTTP 403 (permission): x"):
            r = self._verify(lambda *a, **k: {"error": err})
            self.assertEqual(r["status"], "WAITING_FOR_FREE_QUOTA", r)
            self.assertFalse(r["vocal_verified"])
            self.assertIn("asr_infra_wait", r)
        r = self._verify(lambda *a, **k: {
            "words": [], "text": "", "route": "groq-whisper"})
        self.assertEqual(r["status"], "WAITING_FOR_FREE_QUOTA", r)

    def test_alt_language_quota_infra_wait_aur_error_record(self):
        gibberish = "the quick brown fox jumps over lazy dog runs"

        def fake(path, env=None, opener=None):
            if (env or {}).get("WHISPER_LANGUAGE") == "hi":
                return {"error": "Groq Whisper HTTP 429 "
                                  "(quota/rate limit): slow down"}
            return {"words": _timed(gibberish.split()),
                    "text": gibberish, "route": "groq-whisper"}

        r = self._verify(fake)
        self.assertEqual(r["status"], "WAITING_FOR_FREE_QUOTA", r)
        self.assertIn("alt-language error", r["reason"])
        self.assertIn("429",
                      r["vocal_report"]["asr_alt_language_error"])

    def test_galat_transcript_ab_bhi_vocal_review(self):
        gibberish = "the quick brown fox jumps over lazy dog runs away"
        r = self._verify(lambda *a, **k: {
            "words": _timed(gibberish.split()), "text": gibberish,
            "route": "groq-whisper"})
        self.assertEqual(r["status"], "WAITING_FOR_VOCAL_REVIEW", r)


class LocalCacheZeher(unittest.TestCase):
    def _audio(self, td):
        p = os.path.join(td, "gaana.mp3")
        with open(p, "wb") as f:
            f.write(b"fake-audio-bytes")
        return p

    def test_local_store_band(self):
        with tempfile.TemporaryDirectory() as td:
            ok, wajah = wc._cache_store(
                os.path.join(td, "c.json"), "k" * 64,
                {"words": _timed(["hello"]), "text": "hello",
                 "route": "faster-whisper-local", "model": "base",
                 "local_fallback": True})
            self.assertFalse(ok)
            self.assertIn("local", wajah)
            self.assertFalse(os.path.exists(os.path.join(td, "c.json")))

    def test_purana_local_cache_hit_nahi_groq_dobara(self):
        with tempfile.TemporaryDirectory() as td:
            p, calls = self._audio(td), []

            def opener(url, body, headers):
                calls.append(1)
                return {"text": "hello world", "words": [
                    {"word": "hello", "start": 0.0, "end": 0.5},
                    {"word": "world", "start": 0.5, "end": 1.0}]}

            env = {"GROQ_API_KEY": "testkey123"}
            r1 = wc.transcribe_words(p, env=dict(env), opener=opener)
            self.assertEqual(r1["cache"], "miss-stored")
            # Cache ko local zeher transcript se badal do (purana
            # run Groq quota par local gira tha, wahi cache hua).
            cache_dir = os.path.join(td, ".whisper-cache")
            for name in os.listdir(cache_dir):
                fp = os.path.join(cache_dir, name)
                with open(fp) as fh:
                    data = json.load(fh)
                data["route"] = "faster-whisper-local"
                data["model"] = "base"
                data["words"] = [{"word": "zeher", "start": 0.0,
                                  "end": 0.5}]
                data["text"] = "zeher"
                with open(fp, "w") as fh:
                    json.dump(data, fh)
            r2 = wc.transcribe_words(p, env=dict(env), opener=opener)
            self.assertEqual(len(calls), 2)  # Groq dobara chala
            self.assertNotIn("zeher", [w["word"] for w in r2["words"]])
            self.assertIn("local", r2["cache_wajah"])


class BufferCycleReset(unittest.TestCase):
    def _state(self, status, attempts, cycles=None):
        now = datetime.datetime(2026, 12, 19, 6, 0,
                                tzinfo=datetime.timezone.utc)
        week = f"{now.isocalendar()[0]}-W{now.isocalendar()[1]:02d}"
        item = {"id": "song-week", "channel": "snap",
                "kind": "song_master", "reel_kind": "song",
                "generation_kind": "song_reel", "week_key": week,
                "generation_status": status,
                "vocal_attempts": attempts,
                "song_buffer_exhausted": True}
        if cycles is not None:
            item["song_buffer_cycles"] = cycles
        return now, {"posts": [item], "generation_jobs": []}

    def test_vocal_attempts_3_owner_review_nahi_naya_cycle(self):
        now, state = self._state("WAITING_FOR_VOCAL_REVIEW", 3)
        out = nr.ensure_weekly_song_buffer(
            state, {"WEEKLY_QUEUE_ENABLED": "true"}, moment=now)
        self.assertEqual(out["status"], "REQUEUED", out)
        self.assertTrue(out["cycle_reset"])
        item = state["posts"][0]
        self.assertEqual(item["generation_status"], "queued")
        self.assertEqual(item["vocal_attempts"], 0)
        self.assertEqual(item["song_buffer_cycles"], 1)
        self.assertFalse(item["song_buffer_exhausted"])

    def test_alignment_wait_aur_dusra_cycle_bhi(self):
        now, state = self._state("WAITING_FOR_LYRIC_ALIGNMENT", 3,
                                 cycles=1)
        out = nr.ensure_weekly_song_buffer(
            state, {"WEEKLY_QUEUE_ENABLED": "true"}, moment=now)
        self.assertEqual(out["status"], "REQUEUED", out)
        self.assertEqual(state["posts"][0]["song_buffer_cycles"], 2)

    def test_attempts_kam_hon_toh_aam_requeue(self):
        now, state = self._state("WAITING_FOR_VOCAL_REVIEW", 1)
        out = nr.ensure_weekly_song_buffer(
            state, {"WEEKLY_QUEUE_ENABLED": "true"}, moment=now)
        self.assertEqual(out["status"], "REQUEUED", out)
        self.assertNotIn("cycle_reset", out)
        self.assertEqual(state["posts"][0]["vocal_attempts"], 1)


class ExtraGateFiller(unittest.TestCase):
    def test_pattern_table(self):
        for w in ("lalala", "lala", "hmmmmm", "hmm", "aah", "oho",
                  "ohho", "nana", "haha", "heyy", "aa", "hoho",
                  "yeahyeah", "laaa"):
            self.assertTrue(_is_filler_word(w), w)
        for w in ("hawa", "mama", "jana", "dil", "mohabbat",
                  "nadiya", "aaj", "kal", "geet"):
            self.assertFalse(_is_filler_word(w), w)

    def test_filler_extra_gate_pass_asal_extra_fail(self):
        lines = _lines([5, 5])
        good = _timed(POOL[:10])
        filler = good + _timed(
            ["lalala", "hmmmmm", "aah", "oho", "nana", "lalala",
             "hmmmmm", "oho"])
        r = _lyric_match(lines, filler)
        self.assertEqual(r["extra_words"], 0, r)
        self.assertTrue(r["extra_gate_pass"])
        asal = good + _timed(POOL[20:26])
        r2 = _lyric_match(lines, asal)
        self.assertEqual(r2["extra_words"], 6, r2)
        self.assertFalse(r2["extra_gate_pass"])


class ShortLineExempt(unittest.TestCase):
    def test_helper_savdhaan(self):
        self.assertTrue(short_line_exempt(2, 0.85, 20, 0))
        self.assertFalse(short_line_exempt(2, 0.85, 19, 0))   # chhota
        self.assertFalse(short_line_exempt(2, 0.84, 40, 0))   # score
        self.assertFalse(short_line_exempt(3, 0.95, 40, 0))   # lambi
        self.assertFalse(short_line_exempt(2, 0.95, 40, 4))   # cap
        self.assertFalse(short_line_exempt(2, True, 40, 0))

    def test_bada_gaana_chhoti_line_missing_nahi_dono_gate(self):
        counts = [5, 5, 2, 5, 5, 5]           # kul 27, short beech mein
        lines = _lines(counts)
        tokens = _drop_ranges(POOL[:27], [(10, 12)])
        m = _lyric_match(lines, _timed(tokens))
        self.assertGreaterEqual(m["score"], 0.85)
        self.assertEqual(m["missing_lines"], [], m)
        self.assertEqual(m["short_line_exempt_lines"], [lines[2]])
        a = align_reference_lyrics(lines, _timed(tokens), 60.0)
        self.assertEqual(a["status"], "ALIGNED", a["problems"])
        short = a["lines"][2]
        self.assertTrue(short["short_line_exempt"])
        self.assertLess(short["start"], short["end"])
        self.assertTrue(all(w["matched"] is False
                            for w in short["words"]))

    def test_chhota_gaana_chhoot_nahi(self):
        counts = [6, 2, 6]                    # kul 14, score .857
        lines = _lines(counts)
        tokens = _drop_ranges(POOL[:14], [(6, 8)])
        m = _lyric_match(lines, _timed(tokens))
        self.assertGreaterEqual(m["score"], 0.85)
        self.assertEqual(m["missing_lines"], [lines[1]], m)
        a = align_reference_lyrics(lines, _timed(tokens), 60.0)
        self.assertEqual(a["status"], "WAITING_FOR_LYRIC_ALIGNMENT")

    def test_score_kam_toh_chhoot_nahi(self):
        counts = [5, 2, 5, 5, 5]              # kul 22
        lines = _lines(counts)
        tokens = _drop_ranges(POOL[:22], [(5, 7), (10, 12)])
        m = _lyric_match(lines, _timed(tokens))
        self.assertLess(m["score"], 0.85)
        self.assertIn(lines[1], m["missing_lines"], m)

    def test_cap_teesri_chhoti_line_missing(self):
        counts = [6, 2, 6, 2, 6, 2, 6, 6, 4]  # kul 40, score .85
        lines = _lines(counts)
        tokens = _drop_ranges(POOL[:40], [(6, 8), (14, 16), (22, 24)])
        m = _lyric_match(lines, _timed(tokens))
        self.assertEqual(m["score"], 0.85)
        self.assertEqual(m["missing_lines"], [lines[5]], m)
        self.assertEqual(len(m["short_line_exempt_lines"]), 2)
        a = align_reference_lyrics(lines, _timed(tokens), 90.0)
        self.assertEqual(a["status"], "WAITING_FOR_LYRIC_ALIGNMENT")


if __name__ == "__main__":
    unittest.main(verbosity=2)
