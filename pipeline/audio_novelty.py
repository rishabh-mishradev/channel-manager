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
    # Tolerance ek hop (0.25s): asal fingerprint mein aakhri hop se
    # chhota tail token nahi banta, isliye duration expected se
    # 0.25s tak zyada hota hai (draft ki 0.05s kasauti apne hi
    # fingerprint ko zyadatar durations par reject kar deti thi).
    # Isse zyada antar = forged/inconsistent, blocked.
    if abs(float(dur) - expected) > 0.25 + 1e-6:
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


def _stale_entry_skip(state, entry, cache, job_id=""):
    """Purani adhoori koshish ki audio entry naye job ko na roke.

    Run #61: snap-song-2026-W51 ki purani (galat reel attempt) voiceover
    entry RamTech ke voiceover ko sim=1.000 par block kar rahi thi.
    Wahi sakht novelty_registry._legacy_entry_stale kasauti — orphan
    ya import fail par skip nahi (fail-closed rok barkarar).
    """
    key = (str(entry.get("job_id") or ""),
           str(entry.get("post_id") or ""))
    if key in cache:
        return cache[key]
    stale = False
    try:
        try:
            from novelty_registry import (
                _legacy_entry_stale, _nonready_song_for_other_job,
                _old_week_entry_stale)
        except ImportError:
            from .novelty_registry import (
                _legacy_entry_stale, _nonready_song_for_other_job,
                _old_week_entry_stale)
        stale = (_legacy_entry_stale(state, entry) is True
                 or _nonready_song_for_other_job(state, entry, job_id)
                 or _old_week_entry_stale(state, entry, job_id) is True)
    except Exception:
        stale = False
    cache[key] = stale
    return stale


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
    _stale_cache = {}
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
        if _stale_entry_skip(state, entry, _stale_cache, job_id):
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
