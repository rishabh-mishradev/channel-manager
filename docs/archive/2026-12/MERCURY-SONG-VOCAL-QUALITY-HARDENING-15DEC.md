# Mercury song_vocal_quality hardening draft (15 Dec 2026)

Apply NAHI hua — draft hai. Asal pipeline file untouched, posting taale band.

## Gap (probe se sabit, asal code par)
- `_lyric_match` order-insensitive: ulta lyric (tha kasur ka mohabbat) score **1.0** — galat kram wala gaana VOCAL_OK ki taraf ja sakta tha.
- `words` items string hon toh AttributeError crash; expected_lines non-str (123/None) chup-chaap gin liye jaate the.
- `audio_report.rms_dbfs="loud"` TypeError crash; `rms_dbfs=NaN` near-silent jaanch chup pass; status lowercase/missing chup ignore (nakli PASS report bypass).
- ffmpeg decode bina `-t` cap: poori badi file memory mein decode, truncate baad mein.
- `allow_unverified_lyrics="false"` (string) truthy — bina lyric jaanch aage badh sakta tha.
- `_HOP_N` comment 320 galat (asal 640); sustained threshold ab samples se banta hai.

## Mercury rounds (low, max 65536, ek-ek call)
- Round 1 (43,189 token): sequence-aware matching (difflib), fail-closed validation, `-t` cap, `is True` — par status sirf PASS/BLOCKED maana; asal `inspect_song_audio` QA_FAILED bhi deta hai, silent audio REJECT ki jagah BLOCKED ho gaya (bulk2 test_silent_reject FAIL). Apna shuffled test bhi galat ummeed (<0.5, asal LCS 0.6).
- Corrected round (35,009 token): PASS/QA_FAILED/BLOCKED teeno, QA_FAILED+silent/loudness/max_volume = REJECT, baaki QA_FAILED = BLOCKED fail-closed. Test import `pipeline.` invent chook Muse splice se theek.

## Test (offline asal run, /tmp copy)
- Mercury test splice: **34/34 PASS** (reversed score 0.25, shuffled <0.85, malformed sab fail-closed, ffmpeg `-t` cap mock-verify).
- Maujooda bulk2 suite overlay: **18/18 PASS** (silent REJECT wapas sahi).
- Network-zero probe PASS: rms str/NaN/lowercase BLOCKED, QA_FAILED silent REJECT, words-str score None, koi crash nahi.

## Behaviour badlav (owner ko batana)
- Ulta/shuffled lyric ab score gira dega — sahi kram + chhoti ASR chook ab bhi high (1 shabd galat/8 = 0.875).
- QA_FAILED (clipping aadi) ab pitch jaanch tak nahi jayega, BLOCKED — pehle aage badh sakta tha.
- Transcriber word dict bina string `word` key = score None (WAITING), pehle chup skip hota tha.

## Apply-ready
Haan, draft ke roop mein — splice `pipeline/song_vocal_quality.py` + naya test file `pipeline/tests/test_song_vocal_quality_hardening.py` (import asal flat style), phir poori suite. Threshold calibration aur asal gaane par vocal faisla NOT VERIFIED.

## Draft module

```python
# pipeline/song_vocal_quality.py
"""Package 7: vocal/singing-quality gate for song masters.

This module is intentionally honest.  It does not claim source separation.
It uses a simple autocorrelation pitch tracker as DSP evidence and a set of
documented heuristic weights to produce ``singing_confidence``.
"""
from __future__ import annotations

import array
import difflib
import math
import os
import re
import subprocess
import unicodedata
from typing import Any, Callable, Dict, List, Optional

from song_audio_quality import inspect_song_audio

_PCM_RATE = 16000
_FRAME_SEC = 0.040
_HOP_SEC = 0.040
_FRAME_N = int(_PCM_RATE * _FRAME_SEC)          # 640
_HOP_N = int(_PCM_RATE * _HOP_SEC)              # 640
_MIN_F0 = 70.0
_MAX_F0 = 500.0
_MIN_LAG = int(_PCM_RATE / _MAX_F0)
_MAX_LAG = int(_PCM_RATE / _MIN_F0)
_VOICING_CORR = 0.62
_RMS_GATE_DBFS = -40.0
_ANALYZE_MAX_SEC = 90.0
_ANALYZE_MAX_FRAMES = 7000
_SUSTAIN_MIN_SEC = 0.25
_SUSTAIN_THRESHOLD_FRAMES = int(_SUSTAIN_MIN_SEC * _PCM_RATE / _HOP_N)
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
            if run_len >= _SUSTAIN_THRESHOLD_FRAMES:
                if max(run_st) - min(run_st) <= 2.0:
                    sustained_runs += run_len
            run_len = 1
            run_st = [st(f0v)]
    if run_len >= _SUSTAIN_THRESHOLD_FRAMES and max(run_st) - min(run_st) <= 2.0:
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
    w = unicodedata.normalize("NFKC", str(w)).lower()
    return "".join(ch for ch in w if ch.isalnum() or ch.isspace()).strip()


def _lyric_match(expected_lines: List[str], words: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Sequence-aware lyric matching.

    Returns a dict with keys: score, matched_words, expected_words, missing_lines.
    Fail-closed: returns score=None for malformed input.
    """
    if not isinstance(expected_lines, list) or not isinstance(words, list):
        return {"score": None, "matched_words": None, "expected_words": None, "missing_lines": []}

    if not all(isinstance(line, str) for line in expected_lines):
        return {"score": None, "matched_words": None, "expected_words": None, "missing_lines": []}

    for w in words:
        if not isinstance(w, dict) or not isinstance(w.get("word"), str):
            return {"score": None, "matched_words": None, "expected_words": None, "missing_lines": []}

    expected_words: List[str] = []
    line_word_counts: List[int] = []
    for line in expected_lines:
        line_words = _normalize_word(line).split()
        expected_words.extend(line_words)
        line_word_counts.append(len(line_words))

    observed_words = [_normalize_word(w["word"]) for w in words if w["word"].strip()]

    if not expected_words:
        return {"score": 0.0, "matched_words": 0, "expected_words": 0, "missing_lines": list(expected_lines)}

    matcher = difflib.SequenceMatcher(None, expected_words, observed_words, autojunk=False)
    matched_expected_indices = set()
    for block in matcher.get_matching_blocks():
        for i in range(block.a, block.a + block.size):
            matched_expected_indices.add(i)

    matched_total = len(matched_expected_indices)
    score = matched_total / len(expected_words)

    missing_lines = []
    idx = 0
    for line, count in zip(expected_lines, line_word_counts):
        if count == 0:
            continue
        line_matched = sum(1 for i in range(idx, idx + count) if i in matched_expected_indices)
        if line_matched / count < 0.5:
            missing_lines.append(line)
        idx += count

    return {
        "score": score,
        "matched_words": matched_total,
        "expected_words": len(expected_words),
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
    if expected_lines is not None:
        if not isinstance(expected_lines, list):
            return _bad("expected_lines must be a list or None")
        if not all(isinstance(line, str) for line in expected_lines):
            return _bad("expected_lines must contain only strings")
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

    # Validate audio_report structure (fail-closed on malformed reports).
    if not isinstance(audio_report, dict):
        return _bad("audio_report must be a dict")

    status = audio_report.get("status")
    if status not in ("PASS", "QA_FAILED", "BLOCKED"):
        return _bad("audio_report status must be PASS, QA_FAILED, or BLOCKED")

    rms = audio_report.get("rms_dbfs")
    if rms is not None:
        if not _is_number(rms) or not math.isfinite(rms):
            return _bad("audio_report rms_dbfs must be a finite number")

    problems = audio_report.get("problems")
    if problems is not None:
        if not isinstance(problems, list) or not all(isinstance(p, str) for p in problems):
            return _bad("audio blocked by audio quality gate")

    if status in ("BLOCKED", "QA_FAILED"):
        probs = " ".join(problems or [])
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

    if rms is not None and rms < -45.0:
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
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        path,
        "-t",
        str(_ANALYZE_MAX_SEC),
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
    elif expected_lines is None and allow_unverified_lyrics is not True:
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
```

## Draft test

```python
import unittest
from unittest.mock import patch, MagicMock
import tempfile
import os
import array
import math

from song_vocal_quality import (
    validate_song_vocals,
    _lyric_match,
    _normalize_word,
    _bad,
)


class TestValidateSongVocals(unittest.TestCase):
    """Tests for validate_song_vocals."""

    def _make_audio_report(self, status="PASS", rms=-20.0, problems=None):
        return {
            "status": status,
            "rms_dbfs": rms,
            "problems": problems or [],
        }

    def _make_file(self, content=b"fake"):
        f = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
        f.write(content)
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    def _make_pcm(self, seconds=2.0, freq=100.0, amp=10000):
        """Generate a sine wave PCM stream (16kHz, 16-bit mono)."""
        n = int(seconds * 16000)
        samples = []
        for i in range(n):
            v = int(amp * math.sin(2 * math.pi * freq * i / 16000))
            samples.append(v)
        return array.array("h", samples).tobytes()

    # --- Audio quality gate tests ---

    def test_silent_reject_qa_failed(self):
        """Silent audio with QA_FAILED status should be REJECTed."""
        path = self._make_file()
        report = self._make_audio_report(status="QA_FAILED", rms=-60.0, problems=["silent audio"])
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "REJECT")
        self.assertFalse(result["vocal_present"])
        self.assertEqual(result["singing_confidence"], 0.0)
        self.assertIn("silent or near-silent audio", result["reasons"][0])

    def test_silent_reject_blocked(self):
        """Silent audio with BLOCKED status should be REJECTed."""
        path = self._make_file()
        report = self._make_audio_report(status="BLOCKED", rms=-60.0, problems=["silent audio"])
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "REJECT")
        self.assertFalse(result["vocal_present"])

    def test_loudness_reject_qa_failed(self):
        """Loudness problem with QA_FAILED status should be REJECTed."""
        path = self._make_file()
        report = self._make_audio_report(status="QA_FAILED", rms=-5.0, problems=["loudness clipping"])
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "REJECT")

    def test_max_volume_reject_qa_failed(self):
        """max_volume problem with QA_FAILED status should be REJECTed."""
        path = self._make_file()
        report = self._make_audio_report(status="QA_FAILED", rms=-10.0, problems=["max_volume exceeded"])
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "REJECT")

    def test_qa_failed_other_problem_fails_closed(self):
        """QA_FAILED with non-silent problems should fail closed as BLOCKED."""
        path = self._make_file()
        report = self._make_audio_report(status="QA_FAILED", rms=-20.0, problems=["clipping detected"])
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("audio blocked by audio quality gate", result["reasons"])

    def test_blocked_other_problem_fails_closed(self):
        """BLOCKED with non-silent problems should fail closed as BLOCKED."""
        path = self._make_file()
        report = self._make_audio_report(status="BLOCKED", rms=-20.0, problems=["clipping detected"])
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("audio blocked by audio quality gate", result["reasons"])

    def test_blocked_no_problems_fails_closed(self):
        """BLOCKED with no problems should fail closed as BLOCKED."""
        path = self._make_file()
        report = self._make_audio_report(status="BLOCKED", rms=-20.0, problems=[])
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "BLOCKED")

    def test_unknown_status_fails_closed(self):
        """Unknown status should fail closed."""
        path = self._make_file()
        report = self._make_audio_report(status="UNKNOWN")
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("audio_report status", result["reasons"][0])

    def test_lowercase_status_fails_closed(self):
        """Lowercase status should fail closed."""
        path = self._make_file()
        report = self._make_audio_report(status="pass")
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "BLOCKED")

    def test_missing_status_fails_closed(self):
        """Missing status should fail closed."""
        path = self._make_file()
        report = {"rms_dbfs": -20.0}
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "BLOCKED")

    def test_rms_below_minus45_rejects(self):
        """RMS below -45 dBFS should reject even with PASS status."""
        path = self._make_file()
        report = self._make_audio_report(status="PASS", rms=-50.0)
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "REJECT")
        self.assertIn("near-silent audio", result["reasons"][0])

    def test_pass_status_proceeds_to_pitch_analysis(self):
        """PASS status should proceed to pitch analysis."""
        path = self._make_file()
        report = self._make_audio_report(status="PASS", rms=-20.0)
        pcm = self._make_pcm()

        with patch("song_vocal_quality.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout=pcm)
            result = validate_song_vocals(path, audio_report=report)

        self.assertNotEqual(result["status"], "BLOCKED")
        self.assertIn(result["status"], ("VOCAL_OK", "WAITING_FOR_VOCAL_REVIEW", "REJECT"))

    def test_inspect_song_audio_called_when_report_none(self):
        """inspect_song_audio should be called when audio_report is None."""
        path = self._make_file()
        report = self._make_audio_report(status="PASS", rms=-20.0)
        pcm = self._make_pcm()

        with patch("song_vocal_quality.inspect_song_audio", return_value=report) as mock_inspect, \
             patch("song_vocal_quality.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout=pcm)
            result = validate_song_vocals(path)

        mock_inspect.assert_called_once_with(path)

    def test_inspect_returns_qa_failed_silent_rejects(self):
        """When inspect_song_audio returns QA_FAILED silent, should REJECT."""
        path = self._make_file()
        report = self._make_audio_report(status="QA_FAILED", rms=-60.0, problems=["silent audio"])

        with patch("song_vocal_quality.inspect_song_audio", return_value=report):
            result = validate_song_vocals(path)

        self.assertEqual(result["status"], "REJECT")

    # --- Input validation tests ---

    def test_invalid_audio_report_type(self):
        """Non-dict audio_report should fail closed."""
        path = self._make_file()
        result = validate_song_vocals(path, audio_report="not a dict")
        self.assertEqual(result["status"], "BLOCKED")

    def test_invalid_problems_type(self):
        """Non-list problems should fail closed."""
        path = self._make_file()
        report = self._make_audio_report(status="PASS", problems="not a list")
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "BLOCKED")

    def test_invalid_problems_element_type(self):
        """Non-string problem elements should fail closed."""
        path = self._make_file()
        report = self._make_audio_report(status="PASS", problems=[123])
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "BLOCKED")

    def test_invalid_rms_type(self):
        """Non-numeric rms should fail closed."""
        path = self._make_file()
        report = self._make_audio_report(status="PASS", rms="not a number")
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "BLOCKED")

    def test_invalid_rms_nonfinite(self):
        """Non-finite rms should fail closed."""
        path = self._make_file()
        report = self._make_audio_report(status="PASS", rms=float("inf"))
        result = validate_song_vocals(path, audio_report=report)
        self.assertEqual(result["status"], "BLOCKED")

    def test_path_not_exists(self):
        """Non-existent path should fail closed."""
        result = validate_song_vocals("/nonexistent/file.wav")
        self.assertEqual(result["status"], "BLOCKED")

    def test_invalid_expected_lines(self):
        """Invalid expected_lines should fail closed."""
        path = self._make_file()
        result = validate_song_vocals(path, expected_lines="not a list")
        self.assertEqual(result["status"], "BLOCKED")

    def test_invalid_transcriber(self):
        """Invalid transcriber should fail closed."""
        path = self._make_file()
        result = validate_song_vocals(path, transcriber="not callable")
        self.assertEqual(result["status"], "BLOCKED")


class TestLyricMatch(unittest.TestCase):
    """Tests for _lyric_match."""

    def test_exact_match_score_1(self):
        """Exact match should give score 1.0."""
        expected = ["hello world", "this is a test"]
        words = [{"word": "hello"}, {"word": "world"}, {"word": "this"},
                 {"word": "is"}, {"word": "a"}, {"word": "test"}]
        result = _lyric_match(expected, words)
        self.assertEqual(result["score"], 1.0)
        self.assertEqual(result["matched_words"], 6)
        self.assertEqual(result["expected_words"], 6)
        self.assertEqual(result["missing_lines"], [])

    def test_no_match_score_0(self):
        """No match should give score 0.0."""
        expected = ["hello world"]
        words = [{"word": "foo"}, {"word": "bar"}]
        result = _lyric_match(expected, words)
        self.assertEqual(result["score"], 0.0)

    def test_shuffled_5_word_lcs_3_score_06(self):
        """5-word shuffle with LCS=3 gives score 0.6 (correct sequence behaviour)."""
        expected = ["hello world this is test"]
        words = [{"word": "world"}, {"word": "hello"}, {"word": "is"},
                 {"word": "this"}, {"word": "test"}]
        result = _lyric_match(expected, words)
        self.assertIsNotNone(result["score"])
        # LCS of shuffled 5-word is 3, score = 3/5 = 0.6
        self.assertAlmostEqual(result["score"], 0.6, places=2)
        # Below 0.85 pass threshold
        self.assertLess(result["score"], 0.85)

    def test_reversed_8_word_score_below_05(self):
        """Reversed 8-word order should give score < 0.5."""
        expected = [" ".join(f"word{i}" for i in range(8))]
        words = [{"word": f"word{i}"} for i in reversed(range(8))]
        result = _lyric_match(expected, words)
        self.assertIsNotNone(result["score"])
        self.assertLess(result["score"], 0.5)

    def test_partial_match_between_thresholds(self):
        """Partial match should give score between 0.6 and 0.85."""
        expected = ["one two three four five six seven eight"]
        # Match 5 of 8 words in order
        words = [{"word": "one"}, {"word": "two"}, {"word": "three"},
                 {"word": "four"}, {"word": "five"}, {"word": "x"},
                 {"word": "y"}, {"word": "z"}]
        result = _lyric_match(expected, words)
        self.assertIsNotNone(result["score"])
        self.assertGreaterEqual(result["score"], 0.6)
        self.assertLess(result["score"], 0.85)

    def test_malformed_input_fails_closed(self):
        """Malformed input should return score None."""
        # expected_lines not a list
        result = _lyric_match("not a list", [])
        self.assertIsNone(result["score"])

        # words not a list
        result = _lyric_match(["hello"], "not a list")
        self.assertIsNone(result["score"])

        # expected_lines contains non-string
        result = _lyric_match([123], [])
        self.assertIsNone(result["score"])

        # words contains non-dict
        result = _lyric_match(["hello"], ["not a dict"])
        self.assertIsNone(result["score"])

        # words dict missing 'word' key
        result = _lyric_match(["hello"], [{"not_word": "x"}])
        self.assertIsNone(result["score"])

    def test_empty_expected_lines(self):
        """Empty expected_lines should give score 0.0."""
        result = _lyric_match([], [{"word": "hello"}])
        self.assertEqual(result["score"], 0.0)

    def test_normalization(self):
        """Words should be normalized before matching."""
        expected = ["Hello World"]
        words = [{"word": "hello"}, {"word": "world"}]
        result = _lyric_match(expected, words)
        self.assertEqual(result["score"], 1.0)


class TestNormalizeWord(unittest.TestCase):
    """Tests for _normalize_word."""

    def test_lowercase(self):
        self.assertEqual(_normalize_word("Hello"), "hello")

    def test_strip_punctuation(self):
        self.assertEqual(_normalize_word("hello!"), "hello")

    def test_unicode_normalization(self):
        self.assertEqual(_normalize_word("café"), "café")

    def test_numbers(self):
        self.assertEqual(_normalize_word("123"), "123")


if __name__ == "__main__":
    unittest.main()
```
