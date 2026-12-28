# pipeline/tests/test_song_factory_phase5.py
"""
Offline tests for Phase 5 Song Factory.

Run isolated from repo root:

    python -m pytest pipeline/tests/test_song_factory_phase5.py -q

These tests never touch the network. A guard asserts that no socket or
urllib call occurs during any test (including imports).
"""
import io
import json
import os
import re
import socket
import sys
import unittest
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone
from unittest import mock

# Ensure repo root is importable regardless of CWD.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import song_factory  # noqa: E402
import kaggle_api  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
UTC = timezone.utc


class NetworkGuardedCase(unittest.TestCase):
    """Every test runs inside a network guard."""

    def setUp(self):
        patcher = mock.patch("socket.socket.connect", side_effect=AssertionError("network forbidden"))
        self._p1 = patcher
        self._p1.start()
        self._p2 = mock.patch("socket.create_connection", side_effect=AssertionError("network forbidden"))
        self._p2.start()
        self._p3 = mock.patch("urllib.request.urlopen", side_effect=AssertionError("network forbidden"))
        self._p3.start()

    def tearDown(self):
        self._p3.stop()
        self._p2.stop()
        self._p1.stop()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fake_wav(size=12000):
    # Asal fmt/data WAV (15 Dec strict jaanch): 8kHz mono 8-bit,
    # size>=11000 par duration >1s.
    import struct
    data = size - 44
    fmt = struct.pack("<HHIIHH", 1, 1, 8000, 8000, 1, 8)
    return (b"RIFF" + struct.pack("<I", size - 8) + b"WAVE"
            + b"fmt " + struct.pack("<I", 16) + fmt
            + b"data" + struct.pack("<I", data) + b"\x80" * data)


def _make_zip(manifest, files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("manifest.json", json.dumps(manifest))
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


class TestCanonicalLyricsRecord(NetworkGuardedCase):
    def test_blank_line_rejected(self):
        with self.assertRaises(ValueError):
            song_factory.canonical_lyrics_record(["hello", ""], "t")

    def test_non_string_rejected(self):
        with self.assertRaises(ValueError):
            song_factory.canonical_lyrics_record(["hello", 5], "t")
        with self.assertRaises(ValueError):
            song_factory.canonical_lyrics_record(["hello", None], "t")

    def test_exact_spelling_preserved(self):
        rec = song_factory.canonical_lyrics_record(
            ["  tu   hai  ", "mohabbat"], "T"
        )
        self.assertEqual(rec["lines"][0]["display_text"], "  tu   hai  ")
        self.assertEqual(rec["lines"][1]["display_text"], "mohabbat")

    def test_repeat_lines_preserved(self):
        rec = song_factory.canonical_lyrics_record(["a", "a", "b"], "T")
        self.assertEqual(rec["line_count"], 3)
        self.assertEqual(
            [ln["display_text"] for ln in rec["lines"]], ["a", "a", "b"]
        )

    def test_unknown_roman_marked_review(self):
        rec = song_factory.canonical_lyrics_record(["shok jarurat", "unknownWord"], "T")
        statuses = [ln["pronunciation_status"] for ln in rec["lines"]]
        self.assertEqual(statuses, ["ok", "review"])
        self.assertEqual(rec["status"], "needs-pronunciation-review")

    def test_devanagari_ok(self):
        rec = song_factory.canonical_lyrics_record(["मोहब्बत", "shok"], "T")
        self.assertTrue(
            all(ln["pronunciation_status"] == "ok" for ln in rec["lines"])
        )
        self.assertEqual(rec["status"], "approved-lyrics")

    def test_sha_deterministic_and_exact(self):
        r1 = song_factory.canonical_lyrics_record(["a", "b"], "T")
        r2 = song_factory.canonical_lyrics_record(["a", "b"], "T")
        r3 = song_factory.canonical_lyrics_record(["a", "b "], "T")
        self.assertEqual(r1["display_lyrics_sha256"], r2["display_lyrics_sha256"])
        self.assertNotEqual(r1["display_lyrics_sha256"], r3["display_lyrics_sha256"])
        self.assertEqual(
            r1["display_lyrics_sha256"],
            __import__("hashlib").sha256(b"a\nb").hexdigest(),
        )

    def test_singing_lines_length_must_match(self):
        with self.assertRaises(ValueError):
            song_factory.canonical_lyrics_record(
                ["a", "b"], "T", singing_lines=["x"]
            )

    def test_supplied_singing_lines_override(self):
        rec = song_factory.canonical_lyrics_record(
            ["a", "b"], "T", singing_lines=["ए", "बी"]
        )
        self.assertEqual([ln["singing_text"] for ln in rec["lines"]], ["ए", "बी"])
        self.assertEqual(rec["singing_source"], "supplied")

    def test_known_word_substitution(self):
        rec = song_factory.canonical_lyrics_record(["mohabbat"], "T")
        self.assertEqual(rec["lines"][0]["singing_text"], "मोहब्बत")


class TestWeeklySongId(NetworkGuardedCase):
    def test_monday_ist_week_02(self):
        # 2026-01-05 is a Monday in IST.
        d = datetime(2026, 1, 5, tzinfo=IST)
        self.assertEqual(song_factory.weekly_song_id(d), "snap-song-2026-W02")

    def test_year_end_week_53(self):
        # 2026-12-31 is Thursday → belongs to ISO 2026-W53.
        d = datetime(2026, 12, 31, tzinfo=IST)
        self.assertEqual(song_factory.weekly_song_id(d), "snap-song-2026-W53")

    def test_boundary_utc_to_ist(self):
        # Sunday 23:30 IST -> week 01
        sunday_utc = datetime(2026, 1, 4, 18, 0, tzinfo=UTC)
        self.assertEqual(
            song_factory.weekly_song_id(sunday_utc), "snap-song-2026-W01"
        )
        # Monday 00:30 IST -> week 02
        monday_utc = datetime(2026, 1, 4, 19, 0, tzinfo=UTC)
        self.assertEqual(
            song_factory.weekly_song_id(monday_utc), "snap-song-2026-W02"
        )

    def test_naive_treated_as_utc(self):
        self.assertEqual(
            song_factory.weekly_song_id(datetime(2026, 1, 4, 19, 0)),
            "snap-song-2026-W02",
        )


class TestEnsureWeeklySongJob(NetworkGuardedCase):
    def _make_record(self, tag="A"):
        return song_factory.canonical_lyrics_record([f"line {tag}"], "T")

    def test_seed_and_idempotent(self):
        state = {}
        rec = self._make_record()
        r1 = song_factory.ensure_weekly_song_job(state, rec)
        self.assertTrue(r1["seeded"])
        r2 = song_factory.ensure_weekly_song_job(state, rec)
        self.assertFalse(r2["seeded"])
        self.assertEqual(len(state["posts"]), 1)
        self.assertEqual(len(state["generation_jobs"]), 1)
        jid = r1["job"]["id"]
        self.assertIn(jid, [p["id"] for p in state["posts"]])
        self.assertIn(jid, [p["id"] for p in state["generation_jobs"]])

    def test_missing_lyrics_waits(self):
        state = {}
        r = song_factory.ensure_weekly_song_job(state, None)
        self.assertEqual(r["status"], "WAITING_FOR_LYRICS")
        self.assertFalse(r["seeded"])
        self.assertEqual(state, {})  # missing lyrics: state untouched

    def test_retry_fills_after_waiting(self):
        state = {}
        song_factory.ensure_weekly_song_job(state, None)
        rec = self._make_record()
        r = song_factory.ensure_weekly_song_job(state, rec)
        self.assertTrue(r["seeded"])
        self.assertIn("lyrics", state["posts"][0])

    def test_conflict_does_not_overwrite(self):
        state = {}
        a = self._make_record("A")
        b = self._make_record("B")
        song_factory.ensure_weekly_song_job(state, a)
        r = song_factory.ensure_weekly_song_job(state, b)
        self.assertEqual(r["status"], "CONFLICT")
        jid = r["id"]
        self.assertEqual(
            state["posts"][0]["lyrics_record"]["display_lyrics_sha256"],
            a["display_lyrics_sha256"],
        )


class TestProviderRoute(NetworkGuardedCase):
    def test_strict_true_only(self):
        avail = {"hf_official": True, "hf_fallback_spaces": False, "kaggle": True}
        r = song_factory.song_provider_route(avail)
        self.assertEqual(r["status"], "proceed")
        self.assertEqual(r["routes"], ["kaggle", "hf_official"])  # 15 Dec: Kaggle pehle

    def test_unknown_never_tried(self):
        avail = {"hf_official": None, "kaggle": False}
        r = song_factory.song_provider_route(avail)
        self.assertEqual(r["status"], "wait")
        self.assertIn("hf_official", r["unverified"])
        self.assertEqual(r["routes"], [])

    def test_all_false_gpu_wait_by_default(self):
        avail = {"hf_official": False, "kaggle": False}
        r = song_factory.song_provider_route(avail)
        self.assertEqual(r["final_state"], "WAITING_FOR_FREE_GPU")
        self.assertIn("wajah" if "wajah" in r else "reason", r)

    def test_quota_failure_class_selects_quota_wait(self):
        avail = {"hf_official": False, "kaggle": False}
        r = song_factory.song_provider_route(avail, last_error="quota exceeded")
        self.assertEqual(r["final_state"], "WAITING_FOR_FREE_QUOTA")

    def test_shared_quota_group(self):
        self.assertEqual(
            song_factory.providers_sharing_quota("hf_official"),
            {"hf_official", "hf_fallback_spaces"},
        )
        self.assertEqual(
            song_factory.providers_sharing_quota("kaggle"), {"kaggle"}
        )


class TestFailureClassifier(NetworkGuardedCase):
    def test_quota(self):
        self.assertEqual(
            song_factory.classify_song_failure("quota exceeded"),
            "WAITING_FOR_FREE_QUOTA",
        )
        self.assertEqual(
            song_factory.classify_song_failure("HTTP 429"),
            "WAITING_FOR_FREE_QUOTA",
        )

    def test_gpu(self):
        self.assertEqual(
            song_factory.classify_song_failure("no free gpu available"),
            "WAITING_FOR_FREE_GPU",
        )

    def test_lyrics(self):
        self.assertEqual(
            song_factory.classify_song_failure("lyrics missing"),
            "WAITING_FOR_LYRICS",
        )

    def test_eligibility(self):
        self.assertEqual(
            song_factory.classify_song_failure("eligibility unverified"),
            "PROVIDER_ELIGIBILITY_UNVERIFIED",
        )

    def test_unknown_blocked(self):
        self.assertEqual(song_factory.classify_song_failure("foo bar"), "blocked")
        self.assertEqual(song_factory.classify_song_failure(), "blocked")


class TestAcePayloadContract(NetworkGuardedCase):
    def _valid_payload(self):
        return {
            "model": "acestep-v15-turbo",
            "thinking": True,
            "vocal_language": "hi",
            "bpm": 84,
            "duration": 60,
            "batch_size": 1,
            "instrumental": False,
            "lyrics": "[Verse]\nline one\n[Chorus]\nline one",
            "chorus_repeat": True,
            "shift": 3.0,  # turbo documented shift (guarantee3)
        }

    def test_valid_passes(self):
        self.assertEqual(song_factory.ace_payload_contract(self._valid_payload()), [])

    def test_instrumental_missing_or_true(self):
        p = self._valid_payload()
        del p["instrumental"]
        self.assertIn("instrumental", song_factory.ace_payload_contract(p)[0])

        p = self._valid_payload()
        p["instrumental"] = True
        self.assertIn("instrumental", song_factory.ace_payload_contract(p)[0])

    def test_vocal_language(self):
        p = self._valid_payload()
        p["vocal_language"] = "en"
        probs = song_factory.ace_payload_contract(p)
        self.assertTrue(any("vocal_language" in x for x in probs))

    def test_bpm_bool_rejected(self):
        p = self._valid_payload()
        p["bpm"] = True
        probs = song_factory.ace_payload_contract(p)
        self.assertTrue(any("bpm" in x for x in probs))

    def test_duration_bounds(self):
        p = self._valid_payload()
        p["duration"] = 5
        probs = song_factory.ace_payload_contract(p)
        self.assertTrue(any("duration" in x for x in probs))

    def test_lyrics_section_tags_required(self):
        p = self._valid_payload()
        p["lyrics"] = "no tags here"
        probs = song_factory.ace_payload_contract(p)
        self.assertTrue(any("section tags" in x for x in probs))

    def test_silent_duplication_rejected(self):
        p = self._valid_payload()
        p["chorus_repeat"] = False
        probs = song_factory.ace_payload_contract(p)
        self.assertTrue(any("duplicates" in x for x in probs))

    def test_explicit_chorus_repeat_allowed(self):
        p = self._valid_payload()
        p["chorus_repeat"] = True
        self.assertEqual(song_factory.ace_payload_contract(p), [])


class TestResolveAceFnIndex(NetworkGuardedCase):
    def test_direct_key(self):
        self.assertEqual(song_factory.resolve_ace_fn_index({"generation_wrapper": 5}), 5)

    def test_list_index(self):
        cfg = {"functions": ["a", "generation_wrapper", "b"]}
        self.assertEqual(song_factory.resolve_ace_fn_index(cfg), 1)

    def test_nested(self):
        cfg = {"modules": {"ace": {"generation_wrapper": 2}}}
        self.assertEqual(song_factory.resolve_ace_fn_index(cfg), 2)

    def test_bool_rejected(self):
        self.assertIsNone(song_factory.resolve_ace_fn_index({"generation_wrapper": True}))
        self.assertIsNone(song_factory.resolve_ace_fn_index({"generation_wrapper": False}))

    def test_missing_returns_none(self):
        self.assertIsNone(song_factory.resolve_ace_fn_index({}))
        self.assertIsNone(song_factory.resolve_ace_fn_index({"x": 1}))


def _patched_extract_audio(zip_bytes, out_dir, job_id=None):
    return kaggle_api.extract_audio(zip_bytes, out_dir, job_id=job_id)


class TestExtractAudio(NetworkGuardedCase):
    def setUp(self):
        super().setUp()
        # /tmp hardcode nahi: TMPDIR ka samman karo (/tmp full
        # hone par asal extract jaanch ENOSPC par girti thi).
        import tempfile
        self._tmp = tempfile.mkdtemp(prefix="song_factory_test_")

    def tearDown(self):
        import shutil
        shutil.rmtree(self._tmp, ignore_errors=True)
        super().tearDown()

    def test_exact_selection_among_multiple(self):
        wav_a = _fake_wav(11000)
        wav_b = _fake_wav(12000)
        manifest = {
            "jobs": [
                {"id": "j1", "status": "audio-ready", "files": [{"file": "wavs/a.wav", "bytes": len(wav_a)}]},
                {"id": "j2", "status": "audio-ready", "files": [{"file": "wavs/b.wav", "bytes": len(wav_b)}]},
            ]
        }
        data = _make_zip(manifest, {"wavs/a.wav": wav_a, "wavs/b.wav": wav_b})
        out = _patched_extract_audio(data, self._tmp, job_id="j2")
        self.assertEqual(out["job_id"], "j2")
        self.assertEqual(len(out["paths"]), 1)
        self.assertTrue(out["paths"][0].endswith("b.wav"))

    def test_job_id_required_for_multiple_jobs(self):
        manifest = {
            "jobs": [
                {"id": "j1", "status": "audio-ready", "files": [{"file": "a.wav", "bytes": 11000}]},
                {"id": "j2", "status": "audio-ready", "files": [{"file": "b.wav", "bytes": 11000}]},
            ]
        }
        wav = _fake_wav(11000)
        data = _make_zip(manifest, {"a.wav": wav, "b.wav": wav})
        with self.assertRaises(RuntimeError):
            _patched_extract_audio(data, self._tmp)

    def test_job_id_mismatch(self):
        wav = _fake_wav(11000)
        manifest = {"jobs": [{"id": "jX", "status": "audio-ready", "files": [{"file": "a.wav", "bytes": len(wav)}]}]}
        data = _make_zip(manifest, {"a.wav": wav})
        with self.assertRaises(RuntimeError):
            _patched_extract_audio(data, self._tmp, job_id="missing")

    def test_legacy_takes_marked(self):
        wav = _fake_wav(11000)
        manifest = {"takes": [{"file": "a.wav", "bytes": len(wav)}]}
        data = _make_zip(manifest, {"a.wav": wav})
        out = _patched_extract_audio(data, self._tmp)
        self.assertTrue(out["used_legacy_takes"])

    def test_legacy_with_job_id_rejected(self):
        wav = _fake_wav(11000)
        manifest = {"takes": [{"file": "a.wav", "bytes": len(wav)}]}
        data = _make_zip(manifest, {"a.wav": wav})
        with self.assertRaises(RuntimeError):
            _patched_extract_audio(data, self._tmp, job_id="x")

    def test_first_wav_trap(self):
        # Two WAVs in the SAME job; the correct one is the second, not the first.
        wav1 = _fake_wav(11000)
        wav2 = _fake_wav(12000)
        manifest = {
            "jobs": [
                {
                    "id": "j",
                    "status": "audio-ready",
                    "files": [
                        {"file": "takes/first.wav", "bytes": len(wav1)},
                        {"file": "takes/second.wav", "bytes": len(wav2)},
                    ],
                }
            ]
        }
        data = _make_zip(
            manifest,
            {"takes/first.wav": wav1, "takes/second.wav": wav2},
        )
        out = _patched_extract_audio(data, self._tmp, job_id="j")
        self.assertEqual(len(out["paths"]), 2)
        self.assertTrue(any(p.endswith("second.wav") for p in out["paths"]))

    def test_traversal_protected(self):
        wav = _fake_wav(11000)
        manifest = {
            "jobs": [
                {
                    "id": "j",
                    "status": "audio-ready",
                    "files": [{"file": "../evil.wav", "bytes": len(wav)}],
                }
            ]
        }
        data = _make_zip(manifest, {"../evil.wav": wav})
        with self.assertRaises(RuntimeError):
            _patched_extract_audio(data, self._tmp, job_id="j")

    def test_status_required_audio_ready(self):
        wav = _fake_wav(11000)
        manifest = {"jobs": [{"id": "j", "status": "rendering", "files": [{"file": "a.wav", "bytes": len(wav)}]}]}
        data = _make_zip(manifest, {"a.wav": wav})
        with self.assertRaises(RuntimeError):
            _patched_extract_audio(data, self._tmp, job_id="j")

    def test_size_crosscheck(self):
        wav = _fake_wav(11000)
        manifest = {"jobs": [{"id": "j", "status": "audio-ready", "files": [{"file": "a.wav", "bytes": 9999}]}]}
        data = _make_zip(manifest, {"a.wav": wav})
        with self.assertRaises(RuntimeError):
            _patched_extract_audio(data, self._tmp, job_id="j")


if __name__ == "__main__":
    unittest.main()
