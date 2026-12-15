# pipeline/song_vocal_quality.py
"""Package 7: vocal/singing-quality gate for song masters.

This module is intentionally honest.  It does not claim source separation.
It uses a simple autocorrelation pitch tracker as DSP evidence and a set of
documented heuristic weights to produce ``singing_confidence``.
"""
from __future__ import annotations

import array
import math
import os
from typing import Any, Callable, Dict, List, Optional, Tuple

from song_audio_quality import inspect_song_audio

_PCM_RATE = 16000
_FRAME_SEC = 0.040
_HOP_SEC = 0.040
_FRAME_N = int(_PCM_RATE * _FRAME_SEC)          # 640
_HOP_N = int(_PCM_RATE * _HOP_SEC)              # 320
_MIN_F0 = 70.0
_MAX_F0 = 500.0
_MIN_LAG = int(_PCM_RATE / _MAX_F0)
_MAX_LAG = int(_PCM_RATE / _MIN_F0)
_VOICING_CORR = 0.62
_RMS_GATE_DBFS = -40.0
_ANALYZE_MAX_SEC = 90.0
_ANALYZE_MAX_FRAMES = 7000
_SUSTAIN_MIN_SEC = 0.25
_MEDIAN_CONFIDENCE_LOW = 0.40
_MEDIAN_CONFIDENCE_HIGH = 0.75
_LYRIC_MATCH_PASS = 0.85
_LYRIC_MATCH_WAIT = 0.60
_ALLOWED_NONE = None  # sentinel


def _is_number(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _bad(reason: str) -> Dict[str, Any]:
    return {
        "status": "BLOCKED",
        "vocal_present": None,
        "singing_confidence": None,
        "tts_risk": "unknown",
        "vocal_activity_ratio": None,
        "pitch": {
            "voiced_ratio": None,
            "median_f0_hz": None,
            "f0_std_semitones": None,
            "sustained_note_ratio": None,
        },
        "lyric_match": None,
        "reasons": [reason],
        "warnings": ["no stem separation was performed"],
    }


def _analyze_pitch(samples: array.array) -> Dict[str, Any]:
    """Median autocorrelation pitch tracking.  Returns summary metrics."""
    n = len(samples)
    if n < _FRAME_N:
        return {
            "voiced_ratio": 0.0,
            "median_f0_hz": None,
            "f0_std_semitones": None,
            "sustained_note_ratio": 0.0,
            "frame_count": 0,
            "avg_jitter_st": 0.0,
            "movement_ratio": 0.0,
        }
    max_frames = _ANALYZE_MAX_FRAMES
    total_frames = 1 + (n - _FRAME_N) // _HOP_N
    total_frames = min(total_frames, max_frames)
    if total_frames <= 0:
        return {
            "voiced_ratio": 0.0,
            "median_f0_hz": None,
            "f0_std_semitones": None,
            "sustained_note_ratio": 0.0,
            "frame_count": 0,
            "avg_jitter_st": 0.0,
            "movement_ratio": 0.0,
        }
    voiced = []
    rms_gate_amp = 10.0 ** (_RMS_GATE_DBFS / 20.0) * 32767.0
    for fi in range(total_frames):
        start = fi * _HOP_N
        end = min(n, start + _FRAME_N)
        frame = samples[start:end]
        # RMS gate
        acc = 0.0
        for v in frame:
            acc += float(v) * float(v)
        rms = math.sqrt(acc / len(frame))
        if rms < rms_gate_amp:
            continue
        # normalized autocorrelation over f0 range, frame decimated x2
        # for speed (pure-Python CPython budget)
        frame = frame[::2]
        best_lag = 0
        best_corr = -1.0
        frame_len = len(frame)
        acc = sum(float(v) * float(v) for v in frame)
        e_root = math.sqrt(acc)
        if e_root <= 0.0:
            continue
        for lag in range(max(2, _MIN_LAG // 2), _MAX_LAG // 2 + 1):
            if lag >= frame_len:
                break
            s = 0.0
            e2 = 0.0
            for i in range(frame_len - lag):
                a = float(frame[i])
                b = float(frame[i + lag])
                s += a * b
                e2 += b * b
            denom = e_root * math.sqrt(max(e2, 1e-12))
            corr = s / denom if denom > 0 else 0.0
            if corr > best_corr:
                best_corr = corr
                best_lag = lag
        if best_corr >= _VOICING_CORR:
            f0 = _PCM_RATE / (2 * best_lag)
            if _MIN_F0 <= f0 <= _MAX_F0:
                voiced.append(f0)
    if not voiced:
        return {
            "voiced_ratio": 0.0,
            "median_f0_hz": None,
            "f0_std_semitones": None,
            "sustained_note_ratio": 0.0,
            "frame_count": total_frames,
            "avg_jitter_st": 0.0,
            "movement_ratio": 0.0,
        }
    voiced_ratio = len(voiced) / total_frames
    voiced_sorted = sorted(voiced)
    median_f0 = voiced_sorted[len(voiced_sorted) // 2]

    def st(f):
        return 12.0 * math.log2(max(f, 1.0) / 440.0)

    sts = [st(f) for f in voiced]
    mean_st = sum(sts) / len(sts)
    f0_std_st = math.sqrt(sum((x - mean_st) ** 2 for x in sts) / len(sts))

    # sustained runs with stable pitch
    sustained_runs = 0.0
    run_len = 0
    run_st = []
    for i, f0v in enumerate(voiced):
        if i == 0 or abs(st(f0v) - st(voiced[i - 1])) <= 1.5:
            run_len += 1
            run_st.append(st(f0v))
        else:
            if run_len >= int(_SUSTAIN_MIN_SEC / _HOP_SEC):
                if max(run_st) - min(run_st) <= 2.0:
                    sustained_runs += run_len
            run_len = 1
            run_st = [st(f0v)]
    if run_len >= int(_SUSTAIN_MIN_SEC / _HOP_SEC) and max(run_st) - min(run_st) <= 2.0:
        sustained_runs += run_len
    sustained_ratio = sustained_runs / len(voiced)

    jitters = []
    movements = 0.0
    for i in range(1, len(voiced)):
        j = abs(sts[i] - sts[i - 1])
        jitters.append(j)
        if j > 1.0:
            movements += 1.0
    avg_jitter = sum(jitters) / len(jitters) if jitters else 0.0
    movement_ratio = movements / len(jitters) if jitters else 0.0
    return {
        "voiced_ratio": voiced_ratio,
        "median_f0_hz": median_f0,
        "f0_std_semitones": f0_std_st,
        "sustained_note_ratio": sustained_ratio,
        "frame_count": total_frames,
        "avg_jitter_st": avg_jitter,
        "movement_ratio": movement_ratio,
    }


def _normalize_word(w: str) -> str:
    import re
    import unicodedata

    w = unicodedata.normalize("NFKC", str(w)).lower()
    return "".join(ch for ch in w if ch.isalnum() or ch.isspace()).strip()


def _lyric_match(expected_lines: List[str], words: List[Dict[str, Any]]) -> Dict[str, Any]:
    expected_words = []
    for line in expected_lines:
        for w in _normalize_word(line).split():
            expected_words.append(w)
    observed_words = [_normalize_word(w.get("word", "")) for w in words if w.get("word")]
    matched = set()
    exp_set = {}
    for i, w in enumerate(expected_words):
        exp_set.setdefault(w, []).append(i)
    for w in observed_words:
        if w in exp_set:
            bucket = exp_set[w]
            assigned = False
            for idx in bucket:
                if idx not in matched:
                    matched.add(idx)
                    assigned = True
                    break
    expected_total = len(expected_words)
    matched_total = len(matched)
    score = matched_total / expected_total if expected_total else 0.0
    missing_lines = []
    for line in expected_lines:
        n = _normalize_word(line).split()
        if n and all(any(_normalize_word(n[i]) == exp_set_keys for exp_set_keys in []) for _ in []):
            pass
        line_matched = 0
        for w in n:
            if w in exp_set:
                # count any expected occurrence that was matched? We can't easily
                # know per-line; simpler: score line as missing if none of its words matched.
                pass
        # crude: mark line missing if none of its normalized token has a global match
        matched_any = any(any(w == o for o in observed_words) for w in n)
        if not matched_any:
            missing_lines.append(line)
    return {
        "score": score,
        "matched_words": matched_total,
        "expected_words": expected_total,
        "missing_lines": missing_lines,
    }


def validate_song_vocals(
    path: Any,
    *,
    expected_lines: Optional[List[str]] = None,
    transcriber: Optional[Callable[[str], Dict[str, Any]]] = None,
    audio_report: Optional[Dict[str, Any]] = None,
    allow_unverified_lyrics: bool = False,
) -> Dict[str, Any]:
    """Validate that a song master contains real singing.

    ``transcriber`` is an injected callable: path -> {words:[...]} or {error}.
    This function never guesses lyric content.
    """
    if expected_lines is not None and not isinstance(expected_lines, list):
        return _bad("expected_lines must be a list or None")
    if transcriber is not None and not callable(transcriber):
        return _bad("transcriber must be callable")
    if audio_report is not None and not isinstance(audio_report, dict):
        return _bad("audio_report must be a dict or None")
    try:
        path = os.fspath(path)
    except Exception:  # noqa: BLE001
        return _bad("path must be a file path")
    if not isinstance(path, str) or not os.path.isfile(path):
        return _bad("audio file does not exist")

    if audio_report is None:
        audio_report = inspect_song_audio(path)
    if audio_report.get("status") == "BLOCKED":
        probs = " ".join(str(p) for p in audio_report.get("problems") or [])
        if "silent" in probs or "loudness" in probs or "max_volume" in probs:
            return {
                "status": "REJECT", "vocal_present": False,
                "singing_confidence": 0.0, "tts_risk": "unknown",
                "vocal_activity_ratio": 0.0,
                "pitch": {"voiced_ratio": 0.0, "median_f0_hz": None,
                          "f0_std_semitones": None,
                          "sustained_note_ratio": 0.0},
                "lyric_match": None,
                "reasons": ["silent or near-silent audio — no vocals"],
                "warnings": ["no stem separation was performed"],
            }
        return _bad("audio blocked by audio quality gate")

    if (audio_report.get("rms_dbfs") is not None
            and audio_report["rms_dbfs"] < -45.0):
        return {
            "status": "REJECT", "vocal_present": False,
            "singing_confidence": 0.0, "tts_risk": "unknown",
            "vocal_activity_ratio": 0.0,
            "pitch": {"voiced_ratio": 0.0, "median_f0_hz": None,
                      "f0_std_semitones": None,
                      "sustained_note_ratio": 0.0},
            "lyric_match": None,
            "reasons": ["near-silent audio — no vocals"],
            "warnings": ["no stem separation was performed"],
        }

    # Decode again for pitch analysis (cap analysis duration).
    import subprocess

    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        path,
        "-f",
        "s16le",
        "-acodec",
        "pcm_s16le",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=120)
    except Exception:  # noqa: BLE001
        return _bad("PCM decode failed")
    if proc.returncode != 0 or not proc.stdout:
        return _bad("PCM decode failed")
    try:
        samples = array.array("h", proc.stdout)
    except Exception:  # noqa: BLE001
        return _bad("PCM decode produced invalid data")
    if not len(samples):
        return _bad("PCM decode produced no samples")

    max_samples = int(_ANALYZE_MAX_SEC * _PCM_RATE)
    if len(samples) > max_samples:
        samples = samples[:max_samples]

    pitch = _analyze_pitch(samples)
    reasons: List[str] = []
    warnings = ["no stem separation was performed"]

    if pitch["voiced_ratio"] == 0.0:
        reasons.append("no voiced frames found (instrumental or silent)")
        if pitch["voiced_ratio"] is not None and pitch["voiced_ratio"] < 0.05:
            reasons.append("voice energy too low")
        return {
            "status": "REJECT",
            "vocal_present": False,
            "singing_confidence": 0.0,
            "tts_risk": "unknown",
            "vocal_activity_ratio": pitch["voiced_ratio"],
            "pitch": pitch,
            "lyric_match": None,
            "reasons": reasons,
            "warnings": warnings,
        }

    voiced_ratio = pitch["voiced_ratio"]
    sustained = pitch["sustained_note_ratio"]
    jitter = pitch["avg_jitter_st"]
    movement = pitch["movement_ratio"]
    f0_std = pitch["f0_std_semitones"] or 0.0

    # singing confidence, documented weights
    voice_score = voiced_ratio
    sustain_score = sustained
    movement_score = min(1.0, movement / 0.5) if movement >= 0 else 0.0
    jitter_penalty = min(1.0, jitter / 3.0)
    confidence = 0.25 * voice_score + 0.35 * sustain_score + 0.25 * movement_score + 0.15 * (1.0 - jitter_penalty)
    confidence = max(0.0, min(1.0, confidence))

    # pure-tone / sustained single note
    pure_tone = False
    if voiced_ratio > 0.95 and f0_std < 0.2 and sustained > 0.7:
        pure_tone = True
        reasons.append("near-constant pitch / pure tone detected")

    # tts risk heuristic
    if voiced_ratio < 0.25 and jitter < 1.0 and f0_std < 2.0:
        tts_risk = "high"
    elif confidence > 0.7:
        tts_risk = "low"
    elif f0_std < 1.5 and voiced_ratio < 0.5:
        tts_risk = "high"
    else:
        tts_risk = "unknown"

    lyric_result = None
    lyric_injected = transcriber is not None
    if transcriber is not None:
        try:
            tr = transcriber(path)
        except Exception:  # noqa: BLE001
            tr = {"error": "transcriber raised"}
        if not isinstance(tr, dict):
            tr = {"error": "transcriber returned non-dict"}
        if "error" in tr or not isinstance(tr.get("words"), list):
            reasons.append("lyric transcription failed")
            lyric_result = {"score": None, "matched_words": None, "expected_words": None, "missing_lines": []}
        else:
            lyric_result = _lyric_match(expected_lines or [], tr["words"])
            if expected_lines is None:
                lyric_result["score"] = None

    if expected_lines is not None and lyric_result is not None and lyric_result.get("score") is not None:
        if lyric_result["score"] < _LYRIC_MATCH_WAIT:
            reasons.append("lyric match too low")
        elif lyric_result["score"] < _LYRIC_MATCH_PASS:
            reasons.append("lyric match not high enough")
    elif expected_lines is not None and not lyric_injected:
        reasons.append("lyric match not verified")

    do_reject = False
    if pure_tone:
        # no lyric match against a single sustained note
        if lyric_result is None or (lyric_result.get("score") or 0.0) < _LYRIC_MATCH_WAIT:
            do_reject = True
            reasons.append("test tone is not a song")
    if confidence < _MEDIAN_CONFIDENCE_LOW and voiced_ratio <= 0.05:
        do_reject = True
        reasons.append("insufficient singing evidence")
    elif confidence < _MEDIAN_CONFIDENCE_LOW:
        reasons.append("singing evidence uncertain on full mix — "
                       "human review needed")

    status = "VOCAL_OK"
    if do_reject:
        status = "REJECT"
    elif confidence < _MEDIAN_CONFIDENCE_HIGH:
        status = "WAITING_FOR_VOCAL_REVIEW"
    elif expected_lines is not None and (lyric_result is None or lyric_result["score"] is None):
        status = "WAITING_FOR_VOCAL_REVIEW"
        reasons.append("lyric match not verified")
    elif lyric_result is not None and lyric_result["score"] is not None and lyric_result["score"] < _LYRIC_MATCH_PASS:
        status = "WAITING_FOR_VOCAL_REVIEW"
    elif expected_lines is None and not allow_unverified_lyrics:
        status = "WAITING_FOR_VOCAL_REVIEW"
        reasons.append("lyric match not verified on first master basis")
    elif status == "VOCAL_OK" and reasons:
        status = "WAITING_FOR_VOCAL_REVIEW"

    if pure_tone:
        confidence = min(confidence, 0.2)
    vocal_present = True if voiced_ratio > 0.1 else False
    return {
        "status": status,
        "vocal_present": vocal_present,
        "singing_confidence": confidence,
        "tts_risk": tts_risk,
        "vocal_activity_ratio": voiced_ratio,
        "pitch": pitch,
        "lyric_match": lyric_result,
        "reasons": reasons,
        "warnings": warnings,
    }

