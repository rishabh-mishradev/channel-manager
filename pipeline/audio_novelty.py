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
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")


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
    try:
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
    if not isinstance(fp, dict) or fp.get("kind") != "audio" \
            or fp.get("version") != FP_VERSION:
        return False
    toks = fp.get("tokens")
    if not isinstance(toks, list) or not toks or len(toks) > MAX_TOKENS:
        return False
    for t in toks:
        if t == -1:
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
    reg = state.get("mediaFingerprints")
    if reg is None:
        reg = state["mediaFingerprints"] = []
    if not isinstance(reg, list):
        return _blocked("mediaFingerprints list nahi")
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
    _env = os.environ if env is None else env
    shadow = (hasattr(_env, "get")
              and _env.get("MEDIA_NOVELTY_SHADOW") == "1")
    worst, worst_job = 0.0, None
    for entry in reg:
        if not isinstance(entry, dict):
            return _blocked("registry entry malformed")
        if entry.get("kind") != "audio":
            continue            # photo/video entry, is gate ka kaam nahi
        if not _valid_fp(entry.get("fp")) \
                or not isinstance(entry.get("job_id"), str):
            return _blocked("audio registry entry malformed")
        if entry["job_id"] == job_id:
            continue            # same-job long/teaser/retry allowed
        # BGM-BGM jodi par bareek kasauti (seeded bed asal mein alag
        # hota hai, moti kasauti use bhi repeat maan leti thi); baaki
        # har role/jodi par purani kasauti barkarar.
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
    reg.append({"kind": "audio", "channel": channel, "job_id": job_id,
                "role": role, "fp": fp})
    out = {"ok": True, "similarity": round(worst, 3)}
    if shadow and worst >= SIM_WAIT:
        out["shadow_warning"] = f"sim={worst:.3f} job={worst_job}"
    return out
