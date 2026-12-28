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
# Run #70 jad: 8-band an-v1 tokens sirf awaaz/voice ka khaancha pakadte
# the — wahi TTS voice (Swara/Madhur) alag script par bhi 0.94-0.98
# similarity de deta tha aur do alag reel voiceovers duplicate/blocked
# ho jaate the. Ab tokens 32 log-spaced bands + 16 levels ke hain (wahi
# an-v1 version/keys, purane 8-band entries saath chalte hain); legacy_tokens
# purane 8-band tokens alag rakhta hai taaki purane registry entry se
# comparison fail-open na ho. Real calibrated separation (22 Dec): same
# audio volume/mp3/trim 0.98-1.0, same voice alag script 0.43, alag voice
# 0.04.
NUM_BANDS_V2 = 32
QUANT_LEVELS_V2 = 16
_RICH_BANDS_MATCH = (NUM_BANDS_V2 * 7 + 9) // 10   # ceil(0.7*32)=23
_RICH_FINE_MAX_MAD = 0.75
# Sparse spectrum (pure tone test) mein codec noise floor 32 bands ko
# hila deta tha; max energy ke -60dB se neeche wale bands ko floor par
# clamp karo — real TTS/BGM par asar nahi (calibrated 22 Dec: same
# voice alag line 0.044/0.429, same bed mp3 0.984-1.0, tone mp3 1.0).
_RICH_FLOOR_FRAC = 1e-6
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
_FP_RICH_ALLOWED_KEYS = _FP_ALLOWED_KEYS | {"legacy_tokens"}
_V2_BAND_EDGES_HZ = tuple(
    float(x) for x in np.geomspace(60.0, 3901.0, NUM_BANDS_V2 + 1))
_FREQS = np.fft.rfftfreq(WINDOW_SAMPLES, 1.0 / SAMPLE_RATE)


def _blocked(wajah, status="blocked"):
    return {"ok": False, "status": status, "wajah": str(wajah)[:300]}


def _band_token(power, freqs, edges, num_bands, quant,
                floor_frac=0.0):
    energies = []
    for i in range(num_bands):
        mask = (freqs >= edges[i]) & (freqs < edges[i + 1])
        energies.append(float(np.sum(power[mask])))
    arr = np.asarray(energies)
    if floor_frac > 0 and float(arr.max()) > 0:
        arr = np.maximum(arr, float(arr.max()) * floor_frac)
    logs = np.log10(arr + 1e-12)
    centered = logs - np.mean(logs)          # volume-invariant
    std = float(np.std(centered))
    if std > 1e-9:
        centered = centered / std
    q = np.clip(((np.clip(centered, -3, 3) + 3) / 6.0
                 * (quant - 1) + 0.5).astype(int), 0, quant - 1)
    return [int(x) for x in q]


def _token(window):
    if float(np.sqrt(np.mean(window ** 2))) < SILENCE_RMS:
        return -1
    power = np.abs(np.fft.rfft(window * np.hanning(len(window)))) ** 2
    freqs = np.fft.rfftfreq(len(window), 1.0 / SAMPLE_RATE)
    return _band_token(power, freqs, BAND_EDGES_HZ,
                       NUM_BANDS, QUANT_LEVELS)


def _token_pair(window):
    """(legacy 8-band token, rich 32-band token) — ek hi FFT."""
    if float(np.sqrt(np.mean(window ** 2))) < SILENCE_RMS:
        return -1, -1
    power = np.abs(np.fft.rfft(window * np.hanning(len(window)))) ** 2
    legacy = _band_token(power, _FREQS, BAND_EDGES_HZ,
                         NUM_BANDS, QUANT_LEVELS)
    rich = _band_token(power, _FREQS, _V2_BAND_EDGES_HZ,
                       NUM_BANDS_V2, QUANT_LEVELS_V2,
                       floor_frac=_RICH_FLOOR_FRAC)
    return legacy, rich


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
        return _blocked("audio ek window se chhota", status="WAITING_FOR_MEDIA_REVIEW")
    pairs = [_token_pair(audio[s:s + WINDOW_SAMPLES])
             for s in range(0, len(audio) - WINDOW_SAMPLES + 1, HOP_SAMPLES)]
    tokens = [rich for _legacy, rich in pairs]
    legacy_tokens = [legacy for legacy, _rich in pairs]
    if not tokens or len(tokens) > MAX_TOKENS:
        return _blocked("audio token cap ke bahar")
    return {"kind": "audio", "version": FP_VERSION,
            "duration_sec": round(len(audio) / SAMPLE_RATE, 3),
            "tokens": tokens, "legacy_tokens": legacy_tokens}


def _valid_token_list(tokens, width, quant):
    for t in tokens:
        if t == -1:
            if not isinstance(t, int) or isinstance(t, bool):
                return False
            continue
        if not isinstance(t, list) or len(t) != width:
            return False
        if any(not isinstance(x, int) or isinstance(x, bool)
               or x < 0 or x >= quant for x in t):
            return False
    return True


def _valid_fp(fp):
    """Strict fingerprint validation.

    Purane 8-band tokens aur naye 32-band content tokens dono valid hain;
    naye rich fp mein legacy_tokens (8-band) lazmi hai. Exact allowlisted
    keys, duration_sec token count se consistent, silence exactly int -1,
    no extra keys.
    """
    if not isinstance(fp, dict):
        return False
    if fp.get("kind") != "audio" or fp.get("version") != FP_VERSION:
        return False
    has_legacy = "legacy_tokens" in fp
    allowed = _FP_RICH_ALLOWED_KEYS if has_legacy else _FP_ALLOWED_KEYS
    if set(fp.keys()) != allowed:
        return False
    dur = fp.get("duration_sec")
    if isinstance(dur, bool) or not isinstance(dur, (int, float)):
        return False
    if not math.isfinite(float(dur)):
        return False
    toks = fp.get("tokens")
    if not isinstance(toks, list) or not toks or len(toks) > MAX_TOKENS:
        return False
    width = None
    for t in toks:
        if t == -1:
            if not isinstance(t, int) or isinstance(t, bool):
                return False
            continue
        if not isinstance(t, list) or len(t) not in (NUM_BANDS, NUM_BANDS_V2):
            return False
        if width is None:
            width = len(t)
        elif len(t) != width:
            return False
    if has_legacy:
        if width == NUM_BANDS:
            return False
        leg = fp.get("legacy_tokens")
        if not isinstance(leg, list) or len(leg) != len(toks):
            return False
        if not _valid_token_list(leg, NUM_BANDS, QUANT_LEVELS):
            return False
        if width in (None, NUM_BANDS_V2):
            if not _valid_token_list(toks, NUM_BANDS_V2, QUANT_LEVELS_V2):
                return False
    else:
        if width == NUM_BANDS_V2:
            return False
        if not _valid_token_list(toks, NUM_BANDS, QUANT_LEVELS):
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
    try:
        json.dumps(fp)
    except (TypeError, ValueError):
        return False
    return True


def _arr(tokens, width=NUM_BANDS):
    return np.array([[ -9] * width if t == -1 else t for t in tokens],
                    dtype=np.int16)


def _is_rich(fp):
    return isinstance(fp, dict) and "legacy_tokens" in fp


def _legacy_tokens_of(fp):
    return fp["legacy_tokens"] if _is_rich(fp) else fp["tokens"]


def _similarity_legacy_tokens(tokens_a, tokens_b):
    query, target = ((tokens_a, tokens_b)
                     if len(tokens_a) <= len(tokens_b)
                     else (tokens_b, tokens_a))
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


def _similarity_rich_tokens(tokens_a, tokens_b):
    query, target = ((tokens_a, tokens_b)
                     if len(tokens_a) <= len(tokens_b)
                     else (tokens_b, tokens_a))
    q_live = sum(1 for t in query if t != -1)
    if q_live < MIN_MATCH_WINDOWS:
        return 0.0
    qa = _arr(query, NUM_BANDS_V2)
    ta = _arr(target, NUM_BANDS_V2)
    q_live_mask = qa[:, 0] != -9
    best = 0
    for start in range(len(target) - len(query) + 1):
        seg = ta[start:start + len(query)]
        band_ok = (np.abs(qa - seg) <= 1).sum(axis=1) >= _RICH_BANDS_MATCH
        m = int((band_ok & q_live_mask & (seg[:, 0] != -9)).sum())
        if m > best:
            best = m
            if best >= q_live:
                break
    return best / q_live


def similarity(fp_a, fp_b):
    """0..1; chhota fp bade ke andar best alignment par (teaser/trim).

    Rich (32-band) fps content-level match karte hain; purane 8-band fps
    apni purani kasauti par; mixed rich/legacy rich ke legacy_tokens se.
    """
    if not _valid_fp(fp_a) or not _valid_fp(fp_b):
        return 0.0
    if _is_rich(fp_a) and _is_rich(fp_b):
        return _similarity_rich_tokens(fp_a["tokens"], fp_b["tokens"])
    return _similarity_legacy_tokens(_legacy_tokens_of(fp_a),
                                     _legacy_tokens_of(fp_b))


def _similarity_fine_legacy_tokens(tokens_a, tokens_b):
    query, target = ((tokens_a, tokens_b)
                     if len(tokens_a) <= len(tokens_b)
                     else (tokens_b, tokens_a))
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


def _similarity_fine_rich_tokens(tokens_a, tokens_b):
    query, target = ((tokens_a, tokens_b)
                     if len(tokens_a) <= len(tokens_b)
                     else (tokens_b, tokens_a))
    q_live = sum(1 for t in query if t != -1)
    if q_live < MIN_MATCH_WINDOWS:
        return 0.0
    qa = _arr(query, NUM_BANDS_V2)
    ta = _arr(target, NUM_BANDS_V2)
    q_live_mask = qa[:, 0] != -9
    best = 0
    for start in range(len(target) - len(query) + 1):
        seg = ta[start:start + len(query)]
        mad = np.abs(qa.astype(int) - seg.astype(int)).mean(axis=1)
        m = int(((mad <= _RICH_FINE_MAX_MAD) & q_live_mask
                 & (seg[:, 0] != -9)).sum())
        if m > best:
            best = m
            if best >= q_live:
                break
    return best / q_live


def similarity_fine(fp_a, fp_b):
    """BGM ke liye bareek kasauti.

    Purane 8-band: mad<=0.375; naye rich 32-band: mad<=0.75 (alag BGM
    seed par 0.0, same bed mp3 par ~0.96 — calibrated 22 Dec).
    """
    if not _valid_fp(fp_a) or not _valid_fp(fp_b):
        return 0.0
    if _is_rich(fp_a) and _is_rich(fp_b):
        return _similarity_fine_rich_tokens(fp_a["tokens"], fp_b["tokens"])
    return _similarity_fine_legacy_tokens(_legacy_tokens_of(fp_a),
                                          _legacy_tokens_of(fp_b))


def _stale_entry_skip(state, entry, cache, job_id=""):
    """A33: ek stale kasauti (novelty_registry.stale_entry_skip)."""
    key = (str(entry.get("job_id") or ""),
           str(entry.get("post_id") or ""))
    if key in cache:
        return cache[key]
    try:
        try:
            from novelty_registry import stale_entry_skip as _ses
        except ImportError:
            from .novelty_registry import stale_entry_skip as _ses
        stale = _ses(state, entry, job_id) is True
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
                        status="WAITING_FOR_MEDIA_REVIEW")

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
    _bad_audio = []
    for entry in list(reg):
        if not isinstance(entry, dict):
            _bad_audio.append(entry); continue
        if entry.get("kind") != "audio":
            continue
        if not _valid_fp(entry.get("fp")) or not isinstance(
                entry.get("job_id"), str) or not _ID_RE.match(
                entry.get("job_id")) or entry.get(
                "channel") not in CHANNELS or entry.get(
                "role") not in ROLES:
            if entry.get("job_id") == job_id:
                return _blocked("apni audio registry entry malformed")
            _field = ("job_id" if not isinstance(
                          entry.get("job_id"), str) or not _ID_RE.match(
                          entry.get("job_id") or "")
                      else "channel/role" if entry.get("channel")
                      not in CHANNELS or entry.get("role") not in ROLES
                      else "fp")
            # Guarantee-B item 5: apne/anjaan channel ki malformed
            # entry har gaana band nahi karegi — quarantine hogi.
            # Par candidate se milti-julti (duplicate sim) entry
            # quarantine nahi hogi: woh repeat chhupa sakti hai,
            # wahan fail-closed block barkarar hai.
            _efp = entry.get("fp")
            # Malformed duration/kind ke peeche wahi tokens chhupe
            # hon toh bhi duplicate pakda jaye: tokens ka saaf
            # roop bana kar similarity naapo.
            if isinstance(_efp, dict) and isinstance(
                    _efp.get("tokens"), list) and _efp["tokens"]:
                _clean = {"kind": "audio", "version": FP_VERSION,
                          "duration_sec": (len(_efp["tokens"]) - 1)
                          * 0.25 + 0.5,
                          "tokens": _efp["tokens"]}
                if isinstance(_efp.get("legacy_tokens"), list):
                    _clean["legacy_tokens"] = _efp["legacy_tokens"]
                _efp = _clean
            if _valid_fp(_efp):
                try:
                    _sim = (similarity_fine(fp, _efp)
                            if role == "bgm"
                            or entry.get("role") == "bgm"
                            else similarity(fp, _efp))
                except Exception:
                    _sim = 0.0
                if _sim >= SIM_WAIT:
                    return _blocked(
                        f"audio registry entry malformed ({_field})"
                        f" + duplicate audio sim={_sim:.3f}")
            _bad_audio.append(entry); continue
        total_audio_entries += 1
        if entry.get("job_id") == job_id:
            if entry.get("role") == role:
                same_job_role_count += 1
                # Idempotent: identical fp for same job+role -> ok, no append.
                if entry.get("fp") == fp:
                    return {"ok": True, "similarity": 0.0}

    if _bad_audio:
        quar = state.get("noveltyQuarantine")
        if not isinstance(quar, list):
            quar = []
        if len(quar) + len(_bad_audio) > 200:
            return _blocked("quarantine bhara hai — "
                            "owner_clear_quarantine chalao")
        quar.extend({"entry": e, "wajah": "audio entry malformed"}
                    for e in _bad_audio)
        state["noveltyQuarantine"] = quar
        reg = [e for e in reg
               if all(e is not b for b in _bad_audio)]
        state["mediaFingerprints"] = reg
    # Per-job/role cap: fail closed (waiting) instead of unbounded growth.
    if same_job_role_count >= MAX_AUDIO_ENTRIES_PER_JOB_ROLE:
        return _blocked(
            f"registry cap: {MAX_AUDIO_ENTRIES_PER_JOB_ROLE} entries per job/role",
            status="WAITING_FOR_MEDIA_REVIEW")

    # Second pass: similarity against other jobs.
    worst, worst_job = 0.0, None
    try:
        try:
            from novelty_registry import window_entries as _we
        except ImportError:
            from .novelty_registry import window_entries as _we
        _window_ids = set()
        for _ch in {e.get('channel') for e in reg
                    if isinstance(e, dict)}:
            _window_ids |= {id(e) for e in _we(reg, _ch)}
    except Exception:
        _window_ids = {id(e) for e in reg}
    for entry in reg:
        if id(entry) not in _window_ids:
            continue
        if not isinstance(entry, dict):
            continue
        if entry.get("kind") != "audio":
            continue
        # Already validated in first pass; skip same-job.
        if entry["job_id"] == job_id:
            continue
        if _stale_entry_skip(state, entry, _stale_cache, job_id):
            continue
        # Run #70 jad: purani 8-band voiceover entry naye 32-band
        # voiceover ke saath content-compare nahi ho sakti (wahi TTS
        # voice alag script par bhi 0.98 deta tha). Rich candidate ke
        # liye legacy voiceover entry skip; naye rich entries aapas
        # mein content-level compare hote hain.
        if (_is_rich(fp) and not _is_rich(entry.get("fp"))
                and (role == "voiceover"
                     or entry.get("role") == "voiceover")):
            continue
        # Run #71: editing BGM (rich 32-band) purani W51 BGM
        # (legacy 8-band) se sim=1.000 par takra gaya — legacy
        # fp rich candidate se content-compare nahi ho sakta
        # (voiceover jaisi hi jad). Sirf strictly purane hafte
        # ki legacy BGM entry skip; same-week/rich-rich compare
        # aur duplicate gate barkarar.
        if (_is_rich(fp) and not _is_rich(entry.get("fp"))
                and role == "bgm" and entry.get("role") == "bgm"):
            try:
                try:
                    from novelty_registry import (
                        _candidate_week_for_stale, _week_of_id)
                except ImportError:
                    from .novelty_registry import (
                        _candidate_week_for_stale, _week_of_id)
                _cw = _candidate_week_for_stale(state, job_id)
                _ew = _week_of_id(str(entry.get("job_id") or ""))
                if _cw and _ew and _ew < _cw:
                    continue
            except Exception:
                pass  # C49:OPTIONAL-IMPORT
        # Gehri jaanch 22 Dec: BGM candidate vs song_master entry
        # coarse kasauti par jhootha sim=1.0 de sakta tha (legacy
        # 6/8 band). BGM kisi bhi taraf ho toh bareek kasauti —
        # asal repeat phir bhi pakda jayega, gate kamzor nahi.
        if role == "bgm" or entry.get("role") == "bgm":
            sim = similarity_fine(fp, entry["fp"])
        else:
            sim = similarity(fp, entry["fp"])
        if sim > worst:
            worst, worst_job = sim, entry["job_id"]

    if not shadow and worst >= SIM_BLOCK:
        return _blocked(f"duplicate audio sim={worst:.3f} job={worst_job}")
    if not shadow and worst >= SIM_WAIT:
        return _blocked(f"borderline audio sim={worst:.3f} job={worst_job}",
                        status="WAITING_FOR_MEDIA_REVIEW")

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
            status="WAITING_FOR_MEDIA_REVIEW")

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
