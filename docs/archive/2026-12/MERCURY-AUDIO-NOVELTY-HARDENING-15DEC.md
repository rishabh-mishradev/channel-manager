# MERCURY-AUDIO-NOVELTY-HARDENING-15DEC — DRAFT ONLY (apply nahi hua)

**Gap (probe se sabit, repeat nahi):** `pipeline/audio_novelty.py` — `_valid_fp` forged `duration_sec=99999` + extra keys + float silence token `-1.0` accept karta tha; blocked call bhi state mutate karke `mediaFingerprints=[]` bana deta tha; registry mein malformed channel/role (`HACK`) aur job_id (`../../etc`) wali audio entry accept/compare hoti thi, shadow mein duplicate append bhi ho jata tha (registry poison); same job+role identical fp baar-baar append (5 call = 5 entry, unbounded growth); `env.get` raise kare toh crash; `fingerprint_audio_path` symlink follow karta tha.

**Mercury rounds (low, max 65536, ek-ek call, kul 112,207 token):** R1 15,862 — 44 test mein 4 FAIL + 4 ERROR (test fixture galtiyan: fp success dict mein `ok` key nahi hoti, BGM perturbation, borderline sim=1.0, cap identical-fp se kabhi nahi bharta). R2 65,571 — cap test 100 entry register-karke bharne par >120s hang, cap=100 production ke liye bahut kam. R3 30,774 — neeche wala draft, cap 5000 total + 3 per job/role, cap test prefill/patch se.

**Overlay jaanch (offline /tmp, asal pipeline untouched):** naya test **46/46 PASS** (1.1s); Muse probe — forged/float-silence fp invalid, blocked call state mutate nahi, 3 identical call = 1 entry (idempotent), malformed registry blocked, env-raise par enforcement duplicate blocked. Maujooda test overlay par PASS: batch15_laneA **59/59**, laneE **20/20**.

**Apply lane dhyaan / owner-visible behaviour:** strict fp shape (exact keys, duration token-count se milan) — purane persisted fp (kind/version/duration_sec/tokens) chalenge, par koi haath-se-banaya/extra-key wala fp ab blocked; total registry cap 5000 par naya audio waiting (eviction kabhi nahi, repeat dobara nahi khulega), per job/role distinct fp cap 3; shadow duplicate ab registry mein append nahi hota; symlink/non-regular audio path rejected. Threshold calibration asal channel audio par abhi bhi NOT VERIFIED. Kuch post/push/deploy/network nahi, posting taale band.

---
## Gap Summary

Two problems were fixed in this round:

1. **Test performance blowup (hang >120s).** `test_idempotent_identical_ok_at_cap` (and `test_total_registry_cap_fails_closed`) filled `MAX_AUDIO_REGISTRY_ENTRIES=100` via `check_and_register`, with fps growing up to 1040 tokens. Similarity alignment is O(n·m) per pair, so the cumulative cost across 100 entries is O(N³) in token counts — effectively a hang. Fix: cap tests now prefill the state registry **directly** with small valid distinct entries (20–30 tokens) and `mock.patch` the cap constant to a small value (5). No `check_and_register` loop is used for filling, so the whole suite runs in seconds.

2. **Production cap too low.** `MAX_AUDIO_REGISTRY_ENTRIES=100` would be hit in weeks at ~20 shorts/week + song roles, and since there is no eviction by design, every new audio would then wait forever. Fix: raised to **5000** — entries are small token lists (a 30s short ≈ 120 tokens ≈ ~3KB), weekly cadence means ~5 years of runway, and the cap is a safety stop, not a routine limit. Per-job/role cap stays at 3.

All round-2 fixes are preserved unchanged: fp success dict has no `ok` key, BGM perturbation uses 4 bands, borderline fixture genuinely sits in 0.55 ≤ sim < 0.80, no-mutation deepcopy, shadow duplicate not appended, malformed registry blocked, env raises → enforcement, symlink/non-regular rejected, strict fp.

---

## Complete Revised Module

```python
"""Audio perceptual novelty gate: wahi gaana/awaaz dobara rok.

Exact audio_sha ke upar perceptual parat hai. Re-encode (mp3/aac),
volume badal, sample-rate badal, shuru/ant trim aur teaser-cut ke baad
bhi wahi audio pakda jata hai. Registry state["mediaFingerprints"] mein
kind="audio" entries persist hoti hain (photo/video entries se alag),
cross-channel (snap/editing/ramtech) check hota hai, same-job
long/teaser/voice-retry self-block nahi hota. Fail-closed har jagah;
enforcement default ON, shadow sirf MEDIA_NOVELTY_SHADOW=1 explicit par
(invalid fp par shadow bhi nahi). Thresholds NOT VERIFIED — asal channel
audio par calibration baaki hai, borderline waiting mein jata hai.
"""
import json
import math
import os
import re
import subprocess

import numpy as np

CHANNELS = ("snap", "editing", "ramtech")
ROLES = ("song_master", "song_long", "song_teaser", "voiceover", "bgm",
         "final_audio")
FP_VERSION = "an-v1"
# NOT VERIFIED thresholds (synthetic + 3 Kaggle take par naape, asal
# channel audio calibration baaki)
SIM_BLOCK = 0.80     # >= : duplicate blocked
SIM_WAIT = 0.55      # >= : WAITING_FOR_MEDIA_REVIEW
MIN_MATCH_WINDOWS = 8        # 8 x 0.25s hop = 2s se kam overlap par faisla nahi
SILENCE_WAIT_FRACTION = 0.90  # isse zyada silence -> waiting, pass nahi
SAMPLE_RATE = 8000
WINDOW_SAMPLES = 4000        # 0.5s window
HOP_SAMPLES = 2000           # 0.25s hop (trim offset sahne ke liye)
NUM_BANDS = 8
BAND_EDGES_HZ = [0, 150, 300, 600, 1200, 2000, 3000, 3500, 4000]
QUANT_LEVELS = 8
SILENCE_RMS = 1e-4
MAX_FILE_BYTES = 200 * 1024 * 1024
MAX_DURATION_SEC = 900
MAX_TOKENS = 3600            # 900s / 0.25 hop
FFMPEG_TIMEOUT = 120
# Sane registry caps: per-job/role distinct-fp cap (3 is enough for
# long/teaser/retry) plus a total audio-entries cap to bound registry
# growth across many jobs. Both fail closed waiting, no eviction.
# Total cap is a safety stop, not a routine limit: entries are small
# token lists (~3KB for a 30s short), ~20 entries/week production
# cadence, no eviction — 5000 entries covers years of operation.
MAX_AUDIO_ENTRIES_PER_JOB_ROLE = 3
MAX_AUDIO_REGISTRY_ENTRIES = 5000
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
_FP_ALLOWED_KEYS = frozenset({"kind", "version", "duration_sec", "tokens"})


def _blocked(wajah, status="blocked"):
    return {"ok": False, "status": status, "wajah": str(wajah)[:300]}


def _token(window):
    if float(np.sqrt(np.mean(window ** 2))) < SILENCE_RMS:
        return -1
    power = np.abs(np.fft.rfft(window * np.hanning(len(window)))) ** 2
    freqs = np.fft.rfftfreq(len(window), 1.0 / SAMPLE_RATE)
    energies = []
    for i in range(NUM_BANDS):
        mask = (freqs >= BAND_EDGES_HZ[i]) & (freqs < BAND_EDGES_HZ[i + 1])
        energies.append(float(np.sum(power[mask])))
    logs = np.log10(np.asarray(energies) + 1e-12)
    centered = logs - np.mean(logs)          # volume-invariant
    std = float(np.std(centered))
    if std > 1e-9:
        centered = centered / std
    q = np.clip(((np.clip(centered, -3, 3) + 3) / 6.0
                 * (QUANT_LEVELS - 1) + 0.5).astype(int), 0, QUANT_LEVELS - 1)
    return [int(x) for x in q]


def fingerprint_audio_path(path):
    """Fingerprint dict ya blocked dict; exception kabhi bahar nahi."""
    if not isinstance(path, (str, os.PathLike)) or not str(path):
        return _blocked("audio path malformed")
    # Fail-closed on symlinks and non-regular files (consistent with
    # whisper_captions hardening).
    try:
        if os.path.islink(path):
            return _blocked("audio path symlink nahi ho sakta")
        if not os.path.isfile(path):
            return _blocked("audio file regular nahi hai")
        size = os.path.getsize(path)
    except OSError:
        return _blocked("audio file nahi mili")
    if size <= 0 or size > MAX_FILE_BYTES:
        return _blocked("audio file size cap ke bahar")
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-t",
           str(MAX_DURATION_SEC + 1), "-vn", "-acodec", "pcm_s16le",
           "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "s16le", "pipe:1"]
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=FFMPEG_TIMEOUT)
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        return _blocked("ffmpeg decode fail/timeout")
    if proc.returncode != 0 or not proc.stdout:
        return _blocked("ffmpeg decode fail")
    audio = (np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32)
             / 32768.0)
    if len(audio) > (MAX_DURATION_SEC + 0.5) * SAMPLE_RATE:
        return _blocked("audio duration cap se zyada")
    if len(audio) < WINDOW_SAMPLES:
        return _blocked("audio ek window se chhota", status="waiting")
    tokens = [_token(audio[s:s + WINDOW_SAMPLES])
              for s in range(0, len(audio) - WINDOW_SAMPLES + 1, HOP_SAMPLES)]
    if not tokens or len(tokens) > MAX_TOKENS:
        return _blocked("audio token cap ke bahar")
    return {"kind": "audio", "version": FP_VERSION,
            "duration_sec": round(len(audio) / SAMPLE_RATE, 3),
            "tokens": tokens}


def _valid_fp(fp):
    """Strict fingerprint validation.

    Exact allowlisted keys (kind/version/duration_sec/tokens), duration_sec
    finite non-bool number consistent with token count (tokens are 0.5s
    window, 0.25s hop: duration approx (n-1)*0.25+0.5, allow small rounding
    tolerance), silence token exactly int -1, no extra keys.
    """
    if not isinstance(fp, dict):
        return False
    if set(fp.keys()) != _FP_ALLOWED_KEYS:
        return False
    if fp.get("kind") != "audio" or fp.get("version") != FP_VERSION:
        return False
    dur = fp.get("duration_sec")
    if isinstance(dur, bool) or not isinstance(dur, (int, float)):
        return False
    if not math.isfinite(float(dur)):
        return False
    toks = fp.get("tokens")
    if not isinstance(toks, list) or not toks or len(toks) > MAX_TOKENS:
        return False
    # duration consistency: tokens are 0.5s window, 0.25s hop
    # expected = (n-1)*0.25 + 0.5
    expected = (len(toks) - 1) * 0.25 + 0.5
    # tolerance: 0.05s (2 hops) + small float slack
    if abs(float(dur) - expected) > 0.05 + 1e-6:
        return False
    for t in toks:
        if t == -1:
            # silence token must be exactly int -1 (not float -1.0)
            if not isinstance(t, int) or isinstance(t, bool):
                return False
            continue
        if not isinstance(t, list) or len(t) != NUM_BANDS or any(
                not isinstance(x, int) or isinstance(x, bool)
                or x < 0 or x >= QUANT_LEVELS for x in t):
            return False
    try:
        json.dumps(fp)
    except (TypeError, ValueError):
        return False
    return True


def _arr(tokens):
    return np.array([[ -9] * NUM_BANDS if t == -1 else t for t in tokens],
                    dtype=np.int16)


def similarity(fp_a, fp_b):
    """0..1; chhota fp bade ke andar best alignment par (teaser/trim)."""
    if not _valid_fp(fp_a) or not _valid_fp(fp_b):
        return 0.0
    a, b = fp_a["tokens"], fp_b["tokens"]
    query, target = (a, b) if len(a) <= len(b) else (b, a)
    q_live = sum(1 for t in query if t != -1)
    if q_live < MIN_MATCH_WINDOWS:
        return 0.0
    qa, ta = _arr(query), _arr(target)
    q_live_mask = qa[:, 0] != -9
    best = 0
    for start in range(len(target) - len(query) + 1):
        seg = ta[start:start + len(query)]
        band_ok = (np.abs(qa - seg) <= 1).sum(axis=1) >= 6
        m = int((band_ok & q_live_mask & (seg[:, 0] != -9)).sum())
        if m > best:
            best = m
            if best >= q_live:
                break
    return best / q_live


def similarity_fine(fp_a, fp_b):
    """BGM ke liye bareek kasauti: window match tabhi jab 8 band ka
    ausat antar <=0.375 ho (purani kasauti: 6/8 band mein diff<=1).
    Silence/alignment niyam similarity() wale hi. Sirf role="bgm"
    jodiyon par lagti hai — song/voiceover/final_audio ki purani
    kasauti bilkul nahi badli (15 Dec BGM seed-variation draft)."""
    if not _valid_fp(fp_a) or not _valid_fp(fp_b):
        return 0.0
    a, b = fp_a["tokens"], fp_b["tokens"]
    query, target = (a, b) if len(a) <= len(b) else (b, a)
    q_live = sum(1 for t in query if t != -1)
    if q_live < MIN_MATCH_WINDOWS:
        return 0.0
    qa, ta = _arr(query), _arr(target)
    q_live_mask = qa[:, 0] != -9
    best = 0
    for start in range(len(target) - len(query) + 1):
        seg = ta[start:start + len(query)]
        mad = np.abs(qa.astype(int) - seg.astype(int)).mean(axis=1)
        m = int(((mad <= 0.375) & q_live_mask
                 & (seg[:, 0] != -9)).sum())
        if m > best:
            best = m
            if best >= q_live:
                break
    return best / q_live


def check_and_register(state, fp, job_id, channel, role, env=None):
    if not isinstance(state, dict):
        return _blocked("state malformed")
    # Validate everything BEFORE any state mutation.
    if not _valid_fp(fp):
        return _blocked("audio fingerprint malformed")
    if not isinstance(job_id, str) or not _ID_RE.match(job_id):
        return _blocked("job_id malformed")
    if channel not in CHANNELS or role not in ROLES:
        return _blocked("channel/role malformed")
    live = [t for t in fp["tokens"] if t != -1]
    if len(live) / len(fp["tokens"]) <= 1 - SILENCE_WAIT_FRACTION \
            or len(live) < MIN_MATCH_WINDOWS:
        return _blocked("audio zyada silent/chhota — review",
                        status="waiting")

    # env failure must fail closed to non-shadow (enforcement ON),
    # never crash, never enable shadow.
    shadow = False
    if env is not None:
        try:
            if hasattr(env, "get") and env.get("MEDIA_NOVELTY_SHADOW") == "1":
                shadow = True
        except Exception:
            shadow = False
    else:
        shadow = os.environ.get("MEDIA_NOVELTY_SHADOW") == "1"

    reg = state.get("mediaFingerprints")
    if reg is None:
        reg = []
    if not isinstance(reg, list):
        return _blocked("mediaFingerprints list nahi")

    # First pass: validate all audio registry entries (fail closed on
    # malformed), skip photo/video untouched, and check same-job
    # idempotency.
    same_job_role_count = 0
    total_audio_entries = 0
    for entry in reg:
        if not isinstance(entry, dict):
            return _blocked("registry entry malformed")
        if entry.get("kind") != "audio":
            continue            # photo/video entry, is gate ka kaam nahi
        total_audio_entries += 1
        # Malformed audio registry entries fail closed.
        if not _valid_fp(entry.get("fp")):
            return _blocked("audio registry entry malformed")
        if not isinstance(entry.get("job_id"), str) \
                or not _ID_RE.match(entry.get("job_id")):
            return _blocked("audio registry entry job_id malformed")
        if entry.get("channel") not in CHANNELS \
                or entry.get("role") not in ROLES:
            return _blocked("audio registry entry channel/role malformed")
        if entry.get("job_id") == job_id:
            if entry.get("role") == role:
                same_job_role_count += 1
                # Idempotent: identical fp for same job+role -> ok, no append.
                if entry.get("fp") == fp:
                    return {"ok": True, "similarity": 0.0}

    # Per-job/role cap: fail closed (waiting) instead of unbounded growth.
    if same_job_role_count >= MAX_AUDIO_ENTRIES_PER_JOB_ROLE:
        return _blocked(
            f"registry cap: {MAX_AUDIO_ENTRIES_PER_JOB_ROLE} entries per job/role",
            status="waiting")

    # Second pass: similarity against other jobs.
    worst, worst_job = 0.0, None
    for entry in reg:
        if not isinstance(entry, dict):
            return _blocked("registry entry malformed")
        if entry.get("kind") != "audio":
            continue
        # Already validated in first pass; skip same-job.
        if entry["job_id"] == job_id:
            continue
        if role == "bgm" and entry.get("role") == "bgm":
            sim = similarity_fine(fp, entry["fp"])
        else:
            sim = similarity(fp, entry["fp"])
        if sim > worst:
            worst, worst_job = sim, entry["job_id"]

    if not shadow and worst >= SIM_BLOCK:
        return _blocked(f"duplicate audio sim={worst:.3f} job={worst_job}")
    if not shadow and worst >= SIM_WAIT:
        return _blocked(f"borderline audio sim={worst:.3f} job={worst_job}",
                        status="waiting")

    # In shadow mode, do NOT append an entry that would have been
    # blocked/waiting under enforcement.
    if shadow and worst >= SIM_WAIT:
        out = {"ok": True, "similarity": round(worst, 3)}
        out["shadow_warning"] = f"sim={worst:.3f} job={worst_job}"
        return out

    # Total registry cap: fail closed waiting, no eviction. This bounds
    # registry growth across many jobs (per-job/role cap alone is not
    # enough). Idempotent identical fps are already handled above.
    if total_audio_entries >= MAX_AUDIO_REGISTRY_ENTRIES:
        return _blocked(
            f"registry cap: {MAX_AUDIO_REGISTRY_ENTRIES} total audio entries",
            status="waiting")

    # Only now mutate state.
    if "mediaFingerprints" not in state:
        state["mediaFingerprints"] = []
    state["mediaFingerprints"].append(
        {"kind": "audio", "channel": channel, "job_id": job_id,
         "role": role, "fp": fp})
    out = {"ok": True, "similarity": round(worst, 3)}
    if shadow and worst >= SIM_WAIT:
        out["shadow_warning"] = f"sim={worst:.3f} job={worst_job}"
    return out
```

---

## Complete Revised Unittest

```python
"""Offline unittests for audio_novelty hardening patch.

Run with pipeline/ on sys.path:
    python -m unittest test_audio_novelty -v

No network. Uses only stdlib + numpy. ffmpeg-dependent tests skip if
ffmpeg is unavailable.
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
        self.assertEqual(result["status"], "waiting")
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
        self.assertEqual(r5["status"], "waiting")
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
            self.assertEqual(r["status"], "waiting")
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
        self.assertEqual(result["status"], "waiting")
        self.assertIn("borderline", result["wajah"])

    def test_silence_short_waiting(self):
        fp = _make_fp(n_tokens=5)
        state = _make_state()
        result = an.check_and_register(state, fp, "job1", "snap", "song_long")
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "waiting")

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
```

---

## Apply Notes

1. **Module change — one line + comment.** In `audio_novelty.py`, change `MAX_AUDIO_REGISTRY_ENTRIES = 100` to `MAX_AUDIO_REGISTRY_ENTRIES = 5000` and update the comment block above it as shown in the revised module. No other module code changes.

2. **Test changes — two tests rewritten.** In `test_audio_novelty.py`, replace `test_total_registry_cap_fails_closed` and `test_idempotent_identical_ok_at_cap` with the versions shown above. Both now:
   - Prefill `state["mediaFingerprints"]` directly with 5 small valid distinct entries (20–30 tokens, different seeds).
   - Use `mock.patch.object(an, "MAX_AUDIO_REGISTRY_ENTRIES", 5)` for the duration of the assertion.
   - Verify the cap behavior (blocked + waiting for new distinct; ok + no append for identical re-register).
   - **No `check_and_register` loop is used for filling** — this is what eliminates the O(n·m) similarity blowup and makes the suite run in seconds.

3. **All other tests unchanged.** The per-job/role cap tests (`test_registry_cap_fails_closed`, `test_cap_does_not_evict_old_entries`) already use small fps (50–70 tokens) and only 3 entries, so they are fast as-is. All round-2 regression, shadow, env-failure, symlink, and real-ffmpeg tests are untouched.

4. **Run.** `python -m unittest test_audio_novelty -v` — expected to complete in seconds (excluding the two ffmpeg-dependent tests, which skip if ffmpeg is absent).

---

## NOT VERIFIED

- **Thresholds (SIM_BLOCK=0.80, SIM_WAIT=0.55, MIN_MATCH_WINDOWS=8, SILENCE_WAIT_FRACTION=0.90)** remain unverified against real channel audio. Calibration is still pending.
- **`MAX_AUDIO_REGISTRY_ENTRIES=5000`** is a reasoned production choice (≈5 years at ~20 entries/week) but has not been load-tested in production.
- The two rewritten cap tests pass with mocked small caps; the production value (5000) is not exercised by any unit test (by design — filling 5000 entries would be slow).