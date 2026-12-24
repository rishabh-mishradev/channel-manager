"""Audio novelty hardening (Mercury R3 draft, 15 Dec) — offline.

Plain: python3 pipeline/tests/test_audio_novelty_hardening_15dec.py
No network. ffmpeg-dependent tests skip if ffmpeg is unavailable.
"""
import copy
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import audio_novelty as an


def _make_fp(n_tokens=100, duration_sec=None, version=an.FP_VERSION,
             extra_keys=None, silence_as_float=False, bad_duration=False,
             bad_token_type=False):
    """Build a valid fingerprint by default; tweak for invalid cases."""
    if duration_sec is None:
        duration_sec = round((n_tokens - 1) * 0.25 + 0.5, 3)
    if bad_duration:
        duration_sec = 99999.0
    tokens = []
    for i in range(n_tokens):
        if i % 10 == 0:
            tokens.append(-1.0 if silence_as_float else -1)
        else:
            tokens.append([(i + j) % an.QUANT_LEVELS for j in range(an.NUM_BANDS)])
    if bad_token_type:
        tokens[1] = [-1] * an.NUM_BANDS  # invalid band value
    fp = {"kind": "audio", "version": version, "duration_sec": duration_sec,
          "tokens": tokens}
    if extra_keys:
        fp.update(extra_keys)
    return fp


def _make_distinct_fp(n_tokens, seed, duration_sec=None):
    """Build a valid fp with random non-periodic tokens (distinct per seed)."""
    rng = np.random.default_rng(seed)
    tokens = []
    for i in range(n_tokens):
        if i % 10 == 0:
            tokens.append(-1)
        else:
            tokens.append([int(rng.integers(0, an.QUANT_LEVELS))
                           for _ in range(an.NUM_BANDS)])
    if duration_sec is None:
        duration_sec = round((n_tokens - 1) * 0.25 + 0.5, 3)
    return {"kind": "audio", "version": an.FP_VERSION,
            "duration_sec": duration_sec, "tokens": tokens}


def _random_token(rng):
    return [int(rng.integers(0, an.QUANT_LEVELS)) for _ in range(an.NUM_BANDS)]


def _make_state(entries=None):
    if entries is None:
        entries = []
    return {"mediaFingerprints": list(entries)}


def _make_entry(fp, job_id="job1", channel="snap", role="song_long"):
    return {"kind": "audio", "channel": channel, "job_id": job_id,
            "role": role, "fp": fp}


def _make_tone_wav(path, duration=2.0, freq=440.0, sample_rate=8000):
    """Write a real tone wav using only stdlib (wave module)."""
    import wave
    n = int(duration * sample_rate)
    t = np.arange(n) / sample_rate
    samples = (0.3 * np.sin(2 * np.pi * freq * t) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(samples.tobytes())


def _have_ffmpeg():
    try:
        subprocess.run(["ffmpeg", "-version"], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=5)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


class TestValidFpStrict(unittest.TestCase):
    """Gap 1: strict fingerprint validation."""

    def test_accepts_valid_fp(self):
        fp = _make_fp()
        self.assertTrue(an._valid_fp(fp))

    def test_rejects_forged_duration(self):
        fp = _make_fp(bad_duration=True)
        self.assertFalse(an._valid_fp(fp))

    def test_rejects_extra_keys(self):
        fp = _make_fp(extra_keys={"hack": "x"})
        self.assertFalse(an._valid_fp(fp))

    def test_rejects_float_silence_token(self):
        fp = _make_fp(silence_as_float=True)
        self.assertFalse(an._valid_fp(fp))

    def test_rejects_negative_band_values(self):
        fp = _make_fp(bad_token_type=True)
        self.assertFalse(an._valid_fp(fp))

    def test_rejects_bool_duration(self):
        fp = _make_fp()
        fp["duration_sec"] = True
        self.assertFalse(an._valid_fp(fp))

    def test_rejects_nonfinite_duration(self):
        fp = _make_fp()
        fp["duration_sec"] = float("inf")
        self.assertFalse(an._valid_fp(fp))

    def test_rejects_duration_inconsistent_with_tokens(self):
        fp = _make_fp()
        fp["duration_sec"] = fp["duration_sec"] + 1.0
        self.assertFalse(an._valid_fp(fp))

    def test_accepts_duration_small_rounding_tolerance(self):
        fp = _make_fp()
        fp["duration_sec"] = round(fp["duration_sec"] + 0.04, 3)
        self.assertTrue(an._valid_fp(fp))

    def test_accepts_duration_tail_within_one_hop(self):
        # Asal fingerprint: duration expected..expected+0.25 ke beech
        # hota hai (aakhri hop se chhota tail token nahi banta).
        fp = _make_fp()
        fp["duration_sec"] = round(fp["duration_sec"] + 0.2, 3)
        self.assertTrue(an._valid_fp(fp))

    def test_rejects_duration_beyond_one_hop_tail(self):
        fp = _make_fp()
        fp["duration_sec"] = round(fp["duration_sec"] + 0.3, 3)
        self.assertFalse(an._valid_fp(fp))

    def test_rejects_missing_keys(self):
        fp = _make_fp()
        del fp["tokens"]
        self.assertFalse(an._valid_fp(fp))

    def test_rejects_extra_nested_keys(self):
        fp = _make_fp()
        fp["tokens"][1] = [1] * an.NUM_BANDS + [2]
        self.assertFalse(an._valid_fp(fp))


class TestNoStateMutationOnBlocked(unittest.TestCase):
    """Gap 2: blocked/waiting calls must not mutate state."""

    def test_malformed_fp_does_not_create_registry(self):
        state = {}
        fp = _make_fp(bad_duration=True)
        result = an.check_and_register(state, fp, "job1", "snap", "song_long")
        self.assertFalse(result["ok"])
        self.assertNotIn("mediaFingerprints", state)

    def test_malformed_job_id_does_not_create_registry(self):
        state = {}
        fp = _make_fp()
        result = an.check_and_register(state, fp, "../../etc", "snap", "song_long")
        self.assertFalse(result["ok"])
        self.assertNotIn("mediaFingerprints", state)

    def test_malformed_channel_does_not_create_registry(self):
        state = {}
        fp = _make_fp()
        result = an.check_and_register(state, fp, "job1", "HACK", "song_long")
        self.assertFalse(result["ok"])
        self.assertNotIn("mediaFingerprints", state)

    def test_waiting_does_not_create_registry(self):
        state = {}
        fp = _make_fp(n_tokens=5)  # too short -> waiting
        result = an.check_and_register(state, fp, "job1", "snap", "song_long")
        self.assertEqual(result["status"], "WAITING_FOR_MEDIA_REVIEW")  # A46
        self.assertNotIn("mediaFingerprints", state)

    def test_duplicate_blocked_does_not_mutate_existing(self):
        fp = _make_fp()
        entry = _make_entry(fp, job_id="other")
        state = _make_state([entry])
        before = copy.deepcopy(state)
        result = an.check_and_register(state, fp, "job1", "snap", "song_long")
        self.assertFalse(result["ok"])
        self.assertEqual(state, before)


class TestMalformedRegistryEntriesFailClosed(unittest.TestCase):
    """Gap 3: malformed audio registry entries fail closed."""

    def test_malformed_channel_in_registry_blocks(self):
        fp = _make_fp()
        entry = _make_entry(fp, job_id="other")
        entry["channel"] = "HACK"
        state = _make_state([entry])
        result = an.check_and_register(state, fp, "job1", "snap", "song_long")
        self.assertFalse(result["ok"])
        self.assertIn("channel/role", result["wajah"])

    def test_malformed_role_in_registry_blocks(self):
        fp = _make_fp()
        entry = _make_entry(fp, job_id="other")
        entry["role"] = "HACK"
        state = _make_state([entry])
        result = an.check_and_register(state, fp, "job1", "snap", "song_long")
        self.assertFalse(result["ok"])
        self.assertIn("channel/role", result["wajah"])

    def test_malformed_job_id_in_registry_blocks(self):
        fp = _make_fp()
        entry = _make_entry(fp, job_id="../../etc")
        state = _make_state([entry])
        result = an.check_and_register(state, fp, "job1", "snap", "song_long")
        self.assertFalse(result["ok"])
        self.assertIn("job_id", result["wajah"])

    def test_malformed_fp_in_registry_blocks(self):
        bad_fp = _make_fp(bad_duration=True)
        entry = _make_entry(bad_fp, job_id="other")
        state = _make_state([entry])
        fp = _make_fp()
        result = an.check_and_register(state, fp, "job1", "snap", "song_long")
        self.assertFalse(result["ok"])
        self.assertIn("malformed", result["wajah"])

    def test_photo_video_entries_skipped_untouched(self):
        fp = _make_fp()
        photo_entry = {"kind": "photo", "job_id": "photo1", "fp": {"x": 1}}
        video_entry = {"kind": "video", "job_id": "video1", "fp": {"y": 2}}
        state = _make_state([photo_entry, video_entry])
        result = an.check_and_register(state, fp, "job1", "snap", "song_long")
        self.assertTrue(result["ok"])
        self.assertEqual(len(state["mediaFingerprints"]), 3)  # +1 appended

    def test_shadow_mode_does_not_append_malformed_registry(self):
        fp = _make_fp()
        entry = _make_entry(fp, job_id="other")
        entry["channel"] = "HACK"
        state = _make_state([entry])
        env = {"MEDIA_NOVELTY_SHADOW": "1"}
        result = an.check_and_register(state, fp, "job1", "snap", "song_long",
                                       env=env)
        self.assertFalse(result["ok"])
        self.assertEqual(len(state["mediaFingerprints"]), 1)


class TestIdempotencyAndCap(unittest.TestCase):
    """Gap 4: idempotent same-job re-registration + registry caps."""

    def test_same_job_role_identical_fp_idempotent(self):
        fp = _make_fp()
        state = _make_state()
        r1 = an.check_and_register(state, fp, "job1", "snap", "song_long")
        self.assertTrue(r1["ok"])
        r2 = an.check_and_register(state, fp, "job1", "snap", "song_long")
        self.assertTrue(r2["ok"])
        self.assertEqual(len(state["mediaFingerprints"]), 1)

    def test_same_job_different_role_allowed(self):
        fp = _make_fp()
        state = _make_state()
        r1 = an.check_and_register(state, fp, "job1", "snap", "song_long")
        self.assertTrue(r1["ok"])
        r2 = an.check_and_register(state, fp, "job1", "snap", "song_teaser")
        self.assertTrue(r2["ok"])
        self.assertEqual(len(state["mediaFingerprints"]), 2)

    def test_registry_cap_fails_closed(self):
        state = _make_state()
        for i in range(an.MAX_AUDIO_ENTRIES_PER_JOB_ROLE):
            fp = _make_distinct_fp(n_tokens=50 + i * 10, seed=100 + i)
            r = an.check_and_register(state, fp, "job1", "snap", "song_long")
            self.assertTrue(r["ok"], r.get("wajah"))
        self.assertEqual(len(state["mediaFingerprints"]),
                         an.MAX_AUDIO_ENTRIES_PER_JOB_ROLE)
        # Different fp same job+role -> cap blocked
        fp2 = _make_distinct_fp(n_tokens=200, seed=999)
        r5 = an.check_and_register(state, fp2, "job1", "snap", "song_long")
        self.assertFalse(r5["ok"])
        self.assertEqual(r5["status"], "WAITING_FOR_MEDIA_REVIEW")  # A46
        self.assertIn("cap", r5["wajah"])
        self.assertEqual(len(state["mediaFingerprints"]),
                         an.MAX_AUDIO_ENTRIES_PER_JOB_ROLE)

    def test_cap_does_not_evict_old_entries(self):
        state = _make_state()
        for i in range(an.MAX_AUDIO_ENTRIES_PER_JOB_ROLE):
            fp = _make_distinct_fp(n_tokens=50 + i * 10, seed=200 + i)
            r = an.check_and_register(state, fp, f"job{i}", "snap", "song_long")
            self.assertTrue(r["ok"], r.get("wajah"))
        self.assertEqual(len(state["mediaFingerprints"]),
                         an.MAX_AUDIO_ENTRIES_PER_JOB_ROLE)
        # All old entries still present
        job_ids = {e["job_id"] for e in state["mediaFingerprints"]}
        self.assertEqual(job_ids, {"job0", "job1", "job2"})

    def test_total_registry_cap_fails_closed(self):
        # Prefill state registry directly with small valid distinct entries
        # (20-30 tokens) — avoids the O(n*m) similarity blowup of filling
        # via check_and_register. Mock the total cap to a small value.
        small_cap = 5
        state = _make_state()
        for i in range(small_cap):
            fp = _make_distinct_fp(n_tokens=20 + i * 2, seed=400 + i)
            state["mediaFingerprints"].append(
                {"kind": "audio", "channel": "snap", "job_id": f"job{i}",
                 "role": "song_long", "fp": fp})
        with mock.patch.object(an, "MAX_AUDIO_REGISTRY_ENTRIES", small_cap):
            # Next distinct fp -> total cap blocked (waiting, no eviction)
            fp_new = _make_distinct_fp(n_tokens=30, seed=9999)
            r = an.check_and_register(state, fp_new, "newjob", "snap",
                                       "song_long")
            self.assertFalse(r["ok"])
            self.assertEqual(r["status"], "WAITING_FOR_MEDIA_REVIEW")  # A46
            self.assertIn("cap", r["wajah"])
            self.assertEqual(len(state["mediaFingerprints"]), small_cap)

    def test_idempotent_identical_ok_at_cap(self):
        # Prefill directly, mock cap to small value. Re-registering an
        # existing identical fp must succeed (idempotent early return)
        # without appending, even at the total cap.
        small_cap = 5
        state = _make_state()
        fps = []
        for i in range(small_cap):
            fp = _make_distinct_fp(n_tokens=20 + i * 2, seed=600 + i)
            fps.append(fp)
            state["mediaFingerprints"].append(
                {"kind": "audio", "channel": "snap", "job_id": f"job{i}",
                 "role": "song_long", "fp": fp})
        with mock.patch.object(an, "MAX_AUDIO_REGISTRY_ENTRIES", small_cap):
            # Re-register an existing identical fp -> ok, no append
            r = an.check_and_register(state, fps[0], "job0", "snap",
                                       "song_long")
            self.assertTrue(r["ok"])
            self.assertEqual(len(state["mediaFingerprints"]), small_cap)


class TestEnvFailureFailsClosed(unittest.TestCase):
    """Gap 5: env.get raising must fail closed to non-shadow."""

    def test_env_get_raises_does_not_crash(self):
        class BadEnv:
            def get(self, key, default=None):
                raise RuntimeError("boom")
        fp = _make_fp()
        state = _make_state()
        # No crash, enforcement ON -> duplicate blocked
        entry = _make_entry(fp, job_id="other")
        state["mediaFingerprints"].append(entry)
        result = an.check_and_register(state, fp, "job1", "snap", "song_long",
                                       env=BadEnv())
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "blocked")
        self.assertIn("duplicate", result["wajah"])

    def test_env_get_raises_shadow_never_enabled(self):
        class BadEnv:
            def get(self, key, default=None):
                raise RuntimeError("boom")
        fp = _make_fp()
        state = _make_state()
        # If shadow were enabled, this would return ok+warning, not blocked
        entry = _make_entry(fp, job_id="other")
        state["mediaFingerprints"].append(entry)
        result = an.check_and_register(state, fp, "job1", "snap", "song_long",
                                       env=BadEnv())
        self.assertFalse(result["ok"])
        self.assertNotIn("shadow_warning", result)

    def test_env_missing_get_fails_closed(self):
        class NoGetEnv:
            pass
        fp = _make_fp()
        state = _make_state()
        entry = _make_entry(fp, job_id="other")
        state["mediaFingerprints"].append(entry)
        result = an.check_and_register(state, fp, "job1", "snap", "song_long",
                                       env=NoGetEnv())
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "blocked")


class TestFingerprintAudioPathSymlink(unittest.TestCase):
    """Gap 6: reject symlinks and non-regular files."""

    def test_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            real = os.path.join(d, "real.wav")
            _make_tone_wav(real)
            link = os.path.join(d, "link.wav")
            os.symlink(real, link)
            result = an.fingerprint_audio_path(link)
            self.assertFalse(result["ok"])
            self.assertIn("symlink", result["wajah"])

    def test_nonregular_file_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            fifo = os.path.join(d, "fifo")
            try:
                os.mkfifo(fifo)
            except (AttributeError, OSError):
                self.skipTest("mkfifo not available")
            result = an.fingerprint_audio_path(fifo)
            self.assertFalse(result["ok"])
            self.assertIn("regular", result["wajah"])

    def test_regular_file_accepted(self):
        if not _have_ffmpeg():
            self.skipTest("ffmpeg not available")
        with tempfile.TemporaryDirectory() as d:
            wav = os.path.join(d, "tone.wav")
            _make_tone_wav(wav)
            result = an.fingerprint_audio_path(wav)
            self.assertEqual(result["kind"], "audio")
            self.assertEqual(result["version"], an.FP_VERSION)
            self.assertIn("tokens", result)
            self.assertIsInstance(result["tokens"], list)
            self.assertTrue(result["tokens"])


class TestRealFingerprintSelfValid(unittest.TestCase):
    def test_non_hop_duration_wav_fp_valid(self):
        if not _have_ffmpeg():
            self.skipTest("ffmpeg not available")
        with tempfile.TemporaryDirectory() as d:
            wav = os.path.join(d, "tone.wav")
            _make_tone_wav(wav, duration=2.13, freq=440.0)
            fp = an.fingerprint_audio_path(wav)
            self.assertEqual(fp.get("kind"), "audio", fp)
            self.assertTrue(an._valid_fp(fp), fp.get("duration_sec"))


class TestShadowModeDoesNotAppendDuplicate(unittest.TestCase):
    """Gap 7: shadow mode must not append entries that would be blocked."""

    def test_shadow_duplicate_returns_ok_warning_no_append(self):
        fp = _make_fp()
        entry = _make_entry(fp, job_id="other")
        state = _make_state([entry])
        env = {"MEDIA_NOVELTY_SHADOW": "1"}
        result = an.check_and_register(state, fp, "job1", "snap", "song_long",
                                       env=env)
        self.assertTrue(result["ok"])
        self.assertIn("shadow_warning", result)
        self.assertEqual(len(state["mediaFingerprints"]), 1)  # no append

    def test_shadow_borderline_returns_ok_warning_no_append(self):
        rng = np.random.default_rng(123)
        tokens_a = [_random_token(rng) for _ in range(100)]
        tokens_b = []
        for i in range(100):
            if i < 65:
                tokens_b.append(list(tokens_a[i]))
            else:
                tokens_b.append(_random_token(rng))
        dur = round((100 - 1) * 0.25 + 0.5, 3)
        fp_a = {"kind": "audio", "version": an.FP_VERSION,
                "duration_sec": dur, "tokens": tokens_a}
        fp_b = {"kind": "audio", "version": an.FP_VERSION,
                "duration_sec": dur, "tokens": tokens_b}
        sim = an.similarity(fp_a, fp_b)
        self.assertGreaterEqual(sim, an.SIM_WAIT)
        self.assertLess(sim, an.SIM_BLOCK)
        entry = _make_entry(fp_b, job_id="other")
        state = _make_state([entry])
        env = {"MEDIA_NOVELTY_SHADOW": "1"}
        result = an.check_and_register(state, fp_a, "job1", "snap", "song_long",
                                       env=env)
        self.assertTrue(result["ok"])
        self.assertIn("shadow_warning", result)
        self.assertEqual(len(state["mediaFingerprints"]), 1)

    def test_shadow_clean_append_allowed(self):
        fp = _make_fp()
        state = _make_state()
        env = {"MEDIA_NOVELTY_SHADOW": "1"}
        result = an.check_and_register(state, fp, "job1", "snap", "song_long",
                                       env=env)
        self.assertTrue(result["ok"])
        self.assertNotIn("shadow_warning", result)
        self.assertEqual(len(state["mediaFingerprints"]), 1)


class TestRegressionExistingBehaviour(unittest.TestCase):
    """KEEP: existing behaviour regression tests."""

    def test_identical_audio_different_job_blocked(self):
        fp = _make_fp()
        entry = _make_entry(fp, job_id="other")
        state = _make_state([entry])
        result = an.check_and_register(state, fp, "job1", "snap", "song_long")
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "blocked")
        self.assertIn("duplicate", result["wajah"])

    def test_borderline_waiting(self):
        rng = np.random.default_rng(42)
        tokens_a = [_random_token(rng) for _ in range(100)]
        tokens_b = []
        for i in range(100):
            if i < 65:
                tokens_b.append(list(tokens_a[i]))
            else:
                tokens_b.append(_random_token(rng))
        dur = round((100 - 1) * 0.25 + 0.5, 3)
        fp_a = {"kind": "audio", "version": an.FP_VERSION,
                "duration_sec": dur, "tokens": tokens_a}
        fp_b = {"kind": "audio", "version": an.FP_VERSION,
                "duration_sec": dur, "tokens": tokens_b}
        sim = an.similarity(fp_a, fp_b)
        self.assertGreaterEqual(sim, an.SIM_WAIT)
        self.assertLess(sim, an.SIM_BLOCK)
        entry = _make_entry(fp_b, job_id="other")
        state = _make_state([entry])
        result = an.check_and_register(state, fp_a, "job1", "snap", "song_long")
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "WAITING_FOR_MEDIA_REVIEW")  # A46
        self.assertIn("borderline", result["wajah"])

    def test_silence_short_waiting(self):
        fp = _make_fp(n_tokens=5)
        state = _make_state()
        result = an.check_and_register(state, fp, "job1", "snap", "song_long")
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "WAITING_FOR_MEDIA_REVIEW")  # A46

    def test_same_job_teaser_allowed(self):
        fp_long = _make_fp(n_tokens=200)
        fp_teaser = _make_fp(n_tokens=80)
        # teaser is a prefix of long
        fp_teaser["tokens"] = fp_long["tokens"][:80]
        fp_teaser["duration_sec"] = round((80 - 1) * 0.25 + 0.5, 3)
        state = _make_state()
        r1 = an.check_and_register(state, fp_long, "job1", "snap", "song_long")
        self.assertTrue(r1["ok"])
        r2 = an.check_and_register(state, fp_teaser, "job1", "snap",
                                   "song_teaser")
        self.assertTrue(r2["ok"])
        self.assertEqual(len(state["mediaFingerprints"]), 2)

    def test_bgm_fine_vs_voiceover_coarse(self):
        # BGM-BGM uses fine similarity; voiceover uses coarse.
        # Perturb 4 bands by +1 (silence-safe): mad=0.5 -> fine fails,
        # coarse 8/8 diff<=1 passes.
        rng = np.random.default_rng(7)
        tokens1 = []
        tokens2 = []
        for i in range(100):
            if i % 10 == 0:
                tokens1.append(-1)
                tokens2.append(-1)
            else:
                tok = _random_token(rng)
                tokens1.append(tok)
                tok2 = list(tok)
                for j in range(4):
                    if tok[j] < an.QUANT_LEVELS - 1:
                        tok2[j] = tok[j] + 1
                    else:
                        tok2[j] = tok[j] - 1
                tokens2.append(tok2)
        dur = round((100 - 1) * 0.25 + 0.5, 3)
        fp_bgm1 = {"kind": "audio", "version": an.FP_VERSION,
                   "duration_sec": dur, "tokens": tokens1}
        fp_bgm2 = {"kind": "audio", "version": an.FP_VERSION,
                   "duration_sec": dur, "tokens": tokens2}
        fine = an.similarity_fine(fp_bgm1, fp_bgm2)
        coarse = an.similarity(fp_bgm1, fp_bgm2)
        self.assertLess(fine, coarse)
        self.assertLess(fine, an.SIM_WAIT)
        self.assertGreaterEqual(coarse, an.SIM_BLOCK)
        # BGM-BGM with fine below block but coarse above -> allowed
        entry = _make_entry(fp_bgm2, job_id="other", role="bgm")
        state = _make_state([entry])
        result = an.check_and_register(state, fp_bgm1, "job1", "snap", "bgm")
        self.assertTrue(result["ok"])
        # Voiceover-Voiceover uses coarse: blocked
        entry = _make_entry(fp_bgm2, job_id="other", role="voiceover")
        state = _make_state([entry])
        result = an.check_and_register(state, fp_bgm1, "job1", "snap",
                                       "voiceover")
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "blocked")

    def test_invalid_fp_blocked_in_shadow_too(self):
        fp = _make_fp(bad_duration=True)
        state = {}
        env = {"MEDIA_NOVELTY_SHADOW": "1"}
        result = an.check_and_register(state, fp, "job1", "snap", "song_long",
                                       env=env)
        self.assertFalse(result["ok"])
        self.assertNotIn("mediaFingerprints", state)

    def test_photo_video_registry_entries_skipped(self):
        fp = _make_fp()
        photo_entry = {"kind": "photo", "job_id": "photo1", "fp": {"x": 1}}
        video_entry = {"kind": "video", "job_id": "video1", "fp": {"y": 2}}
        state = _make_state([photo_entry, video_entry])
        result = an.check_and_register(state, fp, "job1", "snap", "song_long")
        self.assertTrue(result["ok"])
        self.assertEqual(len(state["mediaFingerprints"]), 3)

    @unittest.skipUnless(_have_ffmpeg(), "ffmpeg not available")
    def test_real_tone_fingerprint_and_volume_change_similar(self):
        with tempfile.TemporaryDirectory() as d:
            wav1 = os.path.join(d, "tone1.wav")
            wav2 = os.path.join(d, "tone2.wav")
            _make_tone_wav(wav1, duration=3.0, freq=440.0)
            _make_tone_wav(wav2, duration=3.0, freq=440.0)
            # Volume change: write second file at half amplitude
            import wave
            with wave.open(str(wav1), "rb") as w:
                frames = w.readframes(w.getnframes())
            samples = np.frombuffer(frames, dtype=np.int16).astype(np.float32)
            samples = (samples * 0.5).astype(np.int16)
            with wave.open(str(wav2), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(8000)
                w.writeframes(samples.tobytes())
            fp1 = an.fingerprint_audio_path(wav1)
            fp2 = an.fingerprint_audio_path(wav2)
            self.assertEqual(fp1["kind"], "audio", fp1.get("wajah"))
            self.assertEqual(fp2["kind"], "audio", fp2.get("wajah"))
            sim = an.similarity(fp1, fp2)
            self.assertGreaterEqual(sim, an.SIM_BLOCK)

    @unittest.skipUnless(_have_ffmpeg(), "ffmpeg not available")
    def test_real_tone_reencode_still_similar(self):
        with tempfile.TemporaryDirectory() as d:
            wav = os.path.join(d, "tone.wav")
            _make_tone_wav(wav, duration=3.0, freq=440.0)
            fp1 = an.fingerprint_audio_path(wav)
            self.assertEqual(fp1["kind"], "audio", fp1.get("wajah"))
            # Re-encode to mp3 if possible
            mp3 = os.path.join(d, "tone.mp3")
            proc = subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-i", str(wav),
                 "-codec:a", "libmp3lame", str(mp3)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
            if proc.returncode != 0 or not os.path.exists(mp3):
                self.skipTest("mp3 encoding not available")
            fp2 = an.fingerprint_audio_path(mp3)
            self.assertEqual(fp2["kind"], "audio", fp2.get("wajah"))
            sim = an.similarity(fp1, fp2)
            self.assertGreaterEqual(sim, an.SIM_BLOCK)


if __name__ == "__main__":
    unittest.main()
