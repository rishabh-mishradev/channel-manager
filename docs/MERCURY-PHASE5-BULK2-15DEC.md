# Mercury Phase 5 Bulk 2 — 15 Dec 2026 (DRAFT, NOT APPLIED)
Source assignment: docs/CHATGPT-PHASE5-BULK-15DEC.md (ChatGPT Think chat 6b20d825-9598-83ec-92eb-86f80bda7a6b, [PHASE5 BULK COMPLETE]).
Scope: work packages 7-11 — song_vocal_quality (genuine sung vs TTS/instrumental), song_audio_quality, song_lyric_alignment (actual timestamps), song_photo_gate (per-line real-photo enforcement), song_derivative_verify (long/teaser). No pipeline apply, no live HF/Kaggle generation, no push_kernel, no network/post/deploy/push/secrets. Posting locks band; nothing before 17 Dec 2026 IST + Rishabh final OK. Rs.0 only.

## Muse verification (separate from Mercury output)
- Mercury round1: 32,094 tokens, 68,466 chars, 5 modules + tests + patch notes. Extracted isolated: compile OK, tests 11/18 pass.
- Round1 flaws caught by running: `pipeline.` package imports (repo uses plain imports + sys.path); audio QA on the real owner-liked Kaggle take1 MP3 returned QA_FAILED with problems=[""] (empty string from _bad_input("")), integrated_lufs/true_peak null (loudnorm JSON values are strings, code expected numbers), channels null (probe_audio does not return channels); vocal gate REJECTED the genuine sung take (confidence 0.397 on full mix) instead of WAITING_FOR_VOCAL_REVIEW; pure sine confidence 0.75; silent file BLOCKED instead of REJECT; allow_unverified_lyrics parameter missing; vocal analysis 99s for 60s audio; derivative re-probe problems opaque and same-sha check skipped when probe failed; test fixtures 2-3s vs probe min_duration=5, mpeg4/fps-10 MP4 fixtures, pink-noise fixture for missing-transcriber.
- Mercury corrected round: 29,688 tokens but REJECTED as scope regression — renamed API (assess_song_audio_quality/assess_song_vocal_quality/verify_song_derivative, status VERIFIED), derivative module reduced to audio-file probe, audio module dropped PCM analysis (rms/clipping read from probe fields that do not exist, thresholds lax). Its loudnorm-string/channels fixes were noted; code not used.
- Muse splice fixes in isolated /tmp/p5b2final only, on round1 code: plain imports; empty-problem bug; loudnorm string parse; channels via own ffprobe; silent/near-silent vocal REJECT; low-confidence-but-voiced WAITING not REJECT; pure-tone confidence cap 0.2; allow_unverified_lyrics added; hop 40ms + frame decimation x2 + analyse cap 90s; derivative sha computed regardless of probe + probe problems included + List import; probe min/max duration explicit; audio stats filled even when probe fails; test fixtures 6s vocal, libx264/yuv420p/aac/24fps derivative MP4s, voiced-tone fixture for missing transcriber, sys.path insert.
- Isolated tests after splice: 18/18 PASS (network guard socket patched). Independent probes: repeated-chorus alignment ALIGNED with separate occurrence starts; missing word WAITING_FOR_LYRIC_ALIGNMENT fail-closed; caption crop to teaser window correct.
- Real-song probe (output/kaggle_ace/take1-roman-hi.mp3, 60s, owner-liked): audio QA PASS (LUFS -15.77, true peak -1.52, channels 2, rms -18.7 dBFS, no problems); vocal WAITING_FOR_VOCAL_REVIEW (confidence 0.434, voiced_ratio 0.607, lyric match not verified — no transcriber run). Correct behaviour: not rejected, not auto-passed; Rishabh listening review + lyric transcription still required. REAL VOCAL ACCEPTANCE: NOT VERIFIED. REAL ACE GENERATION: NOT EXECUTED.
- Speed sach: audio inspect ~34s + vocal ~92s for 60s song in pure Python (loudnorm + volumedetect + autocorrelation). Nightly-batch acceptable, interactive nahi. Integration mein audio_report pass karke double inspect bachana hai; thresholds abhi uncalibrated hain (ek hi asal sample par jaancha).
- NOT apply-ready as-is: modules naye hain, caller integration (generation_jobs._run_song order, song_video voice=True hardcode hatana, backgrounds manifest return) sirf patch notes hain, implemented nahi; WAITING_FOR_VOCAL_REVIEW/WAITING_FOR_LYRIC_ALIGNMENT states ko schema.sql/app.js/supabase_sync lifecycle compatibility chahiye; photo gate provenance par hai, asal photo authenticity owner review se hi pakki hogi; bulk1 apply decision ke baad hi ye lagega.
- Next slice: packages 12-17 (media_probe strict acceptance, asset/supabase master-derivative linkage, p0_amal contract, app.js status/Approval, schema lifecycle migration draft, full offline suite) + bulk1+2 apply batch.

---

## Final spliced draft code (Mercury round1 + Muse splice fixes above; NOT in pipeline)


### pipeline/song_audio_quality.py

```python
# pipeline/song_audio_quality.py
"""Package 8: audio quality gate for song masters.

Offline, stdlib + ffmpeg/ffprobe only. Never makes network calls.
All public functions fail closed with structured reports.
"""
from __future__ import annotations

import array
import hashlib
import json
import math
import os
import subprocess
import sys
from typing import Any, Dict, Optional, Tuple

# Calibration constants.  These are deliberately provisional; they need to be
# checked against a library of known-good mastered songs before production.
_MIN_DURATION_DEFAULT = 5.0
_MAX_DURATION_DEFAULT = 900.0

_PCM_RATE = 16000
_PCM_CHANNELS = 1
_PCM_SAMPLE_BYTES = 2
_PCM_BYTE_CAP = 64 * 1024 * 1024  # enough for 900s at 16k mono s16

_SILENCE_DBFS = -50.0
_SILENCE_AMPLITUDE = 10.0 ** (_SILENCE_DBFS / 20.0) * 32767.0
_SILENCE_WINDOW_SEC = 0.05
_MAX_MIDDLE_SILENCE_SEC = 4.0
_NEAR_SILENT_RMS_DBFS = -45.0
_CLIP_AMPLITUDE = 32767
_MAX_CLIP_RATIO = 0.001


def _bad_input(reason: str) -> Dict[str, Any]:
    return {
        "ok": False,
        "status": "BLOCKED",
        "problems": [reason],
        "audio_sha256": None,
        "bytes": None,
        "codec": None,
        "sample_rate": None,
        "channels": None,
        "duration_seconds": None,
        "integrated_lufs": None,
        "true_peak_dbfs": None,
        "rms_dbfs": None,
        "peak_dbfs": None,
        "silence_ratio": None,
        "longest_silence_seconds": None,
        "clipping_samples": None,
        "clipping_ratio": None,
        "dc_offset": None,
        "warnings": [],
    }


def _is_number(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _load_probe() -> Optional[Any]:
    try:
        from media_probe import probe_audio  # type: ignore

        return probe_audio
    except Exception:
        try:
            from media_probe import probe_audio  # type: ignore

            return probe_audio
        except Exception:
            return None


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _decode_pcm(
    path: str, ffmpeg: str, max_bytes: int
) -> Tuple[Optional[bytes], Optional[str]]:
    """Decode to s16le mono 16k in memory.  Returns (bytes, error)."""
    cmd = [
        ffmpeg,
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
    except Exception as exc:  # noqa: BLE001
        return None, "PCM decode exec failed"
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", "replace").strip()
        if len(err) > 500:
            err = err[-500:]
        return None, "PCM decode failed"
    if len(proc.stdout) > max_bytes:
        return None, "PCM decode exceeded byte cap"
    if not proc.stdout:
        return None, "PCM decode produced empty output"
    return proc.stdout, None


def _rms_dbfs(samples: array.array) -> float:
    n = len(samples)
    if n == 0:
        return -120.0
    acc = 0.0
    for s in samples:
        acc += float(s) * float(s)
    rms = math.sqrt(acc / n)
    if rms <= 0.0:
        return -120.0
    return 20.0 * math.log10(rms / 32767.0)


def _peak_dbfs(samples: array.array) -> float:
    if not len(samples):
        return -120.0
    peak = max(abs(int(s)) for s in samples)
    if peak <= 0:
        return -120.0
    return 20.0 * math.log10(peak / 32767.0)


def _silence_stats(samples: array.array) -> Tuple[float, float]:
    win = max(1, int(_PCM_RATE * _SILENCE_WINDOW_SEC))
    n_windows = max(1, len(samples) // win)
    silent_windows = 0
    longest_run = 0
    current_run = 0
    for i in range(n_windows):
        start = i * win
        end = min(len(samples), start + win)
        silent = True
        for j in range(start, end):
            if abs(int(samples[j])) >= _SILENCE_AMPLITUDE:
                silent = False
                break
        if silent:
            silent_windows += 1
            current_run += 1
            if current_run > longest_run:
                longest_run = current_run
        else:
            current_run = 0
    ratio = silent_windows / n_windows
    seconds = longest_run * _SILENCE_WINDOW_SEC
    return ratio, seconds


def _parse_loudnorm(path: str, ffmpeg: str) -> Tuple[Optional[float], Optional[float]]:
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-i",
        path,
        "-af",
        "loudnorm=I=-23:TP=-1.5:LRA=11:print_format=json",
        "-f",
        "null",
        "-",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=180)
    except Exception:  # noqa: BLE001
        return None, None
    if proc.returncode != 0:
        return None, None
    txt = proc.stderr.decode("utf-8", "replace")
    start = txt.find("{")
    end = txt.rfind("}")
    if start < 0 or end <= start:
        return None, None
    try:
        data = json.loads(txt[start : end + 1])
    except Exception:  # noqa: BLE001
        return None, None
    integrated = None
    tp = None
    if isinstance(data, dict):
        for key in ("input_i", "input_tp"):
            v = data.get(key)
            try:
                fv = float(v)
            except (TypeError, ValueError):
                fv = None
            if fv is not None and math.isfinite(fv):
                if key == "input_i":
                    integrated = fv
                else:
                    tp = fv
    return integrated, tp


def _ffprobe_channels(path, ffprobe):
    try:
        proc = subprocess.run(
            [ffprobe, "-v", "error", "-select_streams", "a:0",
             "-show_entries", "stream=channels", "-of", "csv=p=0", path],
            capture_output=True, timeout=60)
        val = int(proc.stdout.decode("utf-8", "replace").strip())
        return val if val in (1, 2) else None
    except Exception:  # noqa: BLE001
        return None


def inspect_song_audio(
    path: Any,
    *,
    min_duration: float = _MIN_DURATION_DEFAULT,
    max_duration: float = _MAX_DURATION_DEFAULT,
    ffmpeg: str = "ffmpeg",
    ffprobe: str = "ffprobe",
) -> Dict[str, Any]:
    """Inspect song audio quality.

    Returns a structured report.  This is an honest check: we only report what
    ffmpeg/ffprobe and our PCM analysis can actually see.
    """
    if not _is_number(min_duration) or not _is_number(max_duration):
        return _bad_input("min_duration/max_duration must be numbers")
    if min_duration <= 0 or max_duration <= min_duration:
        return _bad_input("invalid duration range")
    if not isinstance(ffmpeg, str) or not isinstance(ffprobe, str):
        return _bad_input("ffmpeg/ffprobe must be strings")
    try:
        path = os.fspath(path)
    except Exception:  # noqa: BLE001
        return _bad_input("path must be a file path")
    if not isinstance(path, str) or not os.path.isfile(path):
        return _bad_input("audio file does not exist")

    report = _bad_input("pending")
    report["problems"] = []
    probe = _load_probe()
    if probe is None:
        report["problems"] = ["media_probe unavailable"]
        return report

    try:
        probed = probe(path, min_duration=min_duration, max_duration=max_duration)
    except Exception:  # noqa: BLE001
        report["problems"] = ["media_probe failed"]
        return report
    if not isinstance(probed, dict):
        report["problems"] = ["media_probe returned malformed report"]
        return report

    facts_failed = False
    for key in ("ok", "duration", "bytes", "audio_codec", "sample_rate"):
        if key not in probed:
            facts_failed = True
    probed_problems = probed.get("problems", [])
    if probed_problems:
        facts_failed = True
    if probed.get("ok") is not True:
        facts_failed = True
    if facts_failed:
        report["problems"] = ["media_probe failed"] + [
            str(p) for p in probed_problems if str(p).strip()]
        report["warnings"] = list(probed.get("warnings", []))
        report["bytes"] = probed.get("bytes")
        report["codec"] = probed.get("audio_codec")
        report["sample_rate"] = probed.get("sample_rate")
        report["duration_seconds"] = probed.get("duration")
        report["channels"] = _ffprobe_channels(path, ffprobe)
        try:
            report["audio_sha256"] = _sha256_file(path)
        except Exception:  # noqa: BLE001
            pass
        raw, decode_err = _decode_pcm(path, ffmpeg, _PCM_BYTE_CAP)
        if decode_err is None and raw:
            try:
                samples = array.array("h", raw)
                if len(samples):
                    report["rms_dbfs"] = _rms_dbfs(samples)
                    report["peak_dbfs"] = _peak_dbfs(samples)
                    sr_, ls_ = _silence_stats(samples)
                    report["silence_ratio"] = sr_
                    report["longest_silence_seconds"] = ls_
                    clip = sum(1 for x in samples
                               if abs(int(x)) >= _CLIP_AMPLITUDE)
                    report["clipping_samples"] = clip
                    report["clipping_ratio"] = clip / float(len(samples))
            except Exception:  # noqa: BLE001
                pass
        report["status"] = "QA_FAILED"
        return report

    report["channels"] = _ffprobe_channels(path, ffprobe)
    report["bytes"] = probed.get("bytes")
    report["codec"] = probed.get("audio_codec")
    report["sample_rate"] = probed.get("sample_rate")
    report["duration_seconds"] = probed.get("duration")
    report["audio_sha256"] = _sha256_file(path)
    report["warnings"] = list(probed.get("warnings", []))

    raw, decode_err = _decode_pcm(path, ffmpeg, _PCM_BYTE_CAP)
    if decode_err is not None:
        report["problems"] = [decode_err]
        report["status"] = "BLOCKED"
        return report

    try:
        samples = array.array("h", raw)
    except Exception:  # noqa: BLE001
        report["problems"] = ["PCM decode produced non-s16 data"]
        report["status"] = "BLOCKED"
        return report
    if len(samples) == 0:
        report["problems"] = ["PCM decode produced no samples"]
        report["status"] = "BLOCKED"
        return report

    n = len(samples)
    duration_seconds = n / float(_PCM_RATE)
    if duration_seconds < min_duration or duration_seconds > max_duration:
        report["problems"].append("duration outside allowed range")

    report["rms_dbfs"] = _rms_dbfs(samples)
    report["peak_dbfs"] = _peak_dbfs(samples)

    silence_ratio, longest_silence = _silence_stats(samples)
    report["silence_ratio"] = silence_ratio
    report["longest_silence_seconds"] = longest_silence

    clipping = sum(1 for s in samples if abs(int(s)) >= _CLIP_AMPLITUDE)
    report["clipping_samples"] = clipping
    report["clipping_ratio"] = clipping / float(n)

    mean = sum(int(s) for s in samples) / float(n)
    report["dc_offset"] = mean / 32767.0

    integrated, tp = _parse_loudnorm(path, ffmpeg)
    report["integrated_lufs"] = integrated
    report["true_peak_dbfs"] = tp

    problems = report["problems"]
    if report["rms_dbfs"] < _NEAR_SILENT_RMS_DBFS:
        problems.append("near-silent audio")
    if report["clipping_ratio"] > _MAX_CLIP_RATIO:
        problems.append("excessive clipping")

    # Long silence is only a problem when it is in the middle, i.e. not a
    # deliberate leading/trailing pad.
    if report["longest_silence_seconds"] > _MAX_MIDDLE_SILENCE_SEC:
        total_sec = duration_seconds
        # Reconstruct leading/trailing non-silent status from window runs.
        if total_sec > 0.1 and longest_silence < total_sec - 0.1:
            problems.append("long silent gap in middle of audio")

    report["problems"] = sorted(set(problems))
    report["ok"] = report["status"] == "PASS" and not report["problems"]
    report["status"] = "PASS" if not report["problems"] else "QA_FAILED"
    return report

```

### pipeline/song_vocal_quality.py

```python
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

```

### pipeline/song_lyric_alignment.py

```python
# pipeline/song_lyric_alignment.py
"""Package 9: sequential lyric alignment from transcribed words.

Estimation is never used for production captions.  If a word cannot be aligned
the status stays WAITING_FOR_LYRIC_ALIGNMENT and no invented timing is returned.
"""
from __future__ import annotations

import os
import re
import unicodedata
from typing import Any, Callable, Dict, List, Optional

_MIN_TOKEN_LEN_FOR_EDIT = 4
_MAX_EDIT_DIST = 1


def _bad(reason: str) -> Dict[str, Any]:
    return {
        "status": "WAITING_FOR_LYRIC_ALIGNMENT",
        "lines": [],
        "problems": [reason],
    }


def normalize_alignment_text(text: str) -> str:
    """Normalize text for comparison only (keeps author spelling untouched)."""
    if not isinstance(text, str):
        return ""
    text = unicodedata.normalize("NFKC", text).lower()
    out = []
    for ch in text:
        if ch.isalnum() or ch.isspace():
            out.append(ch)
    return "".join(out)


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _token_eq(a: str, b: str) -> bool:
    na = normalize_alignment_text(a)
    nb = normalize_alignment_text(b)
    if na == nb:
        return True
    if len(na) >= _MIN_TOKEN_LEN_FOR_EDIT and len(nb) >= _MIN_TOKEN_LEN_FOR_EDIT:
        if abs(len(na) - len(nb)) <= 1 and _levenshtein(na, nb) <= _MAX_EDIT_DIST:
            return True
    return False


def _validate_word(word: Dict[str, Any]) -> Optional[str]:
    if not isinstance(word, dict):
        return "word entry is not a dict"
    if not isinstance(word.get("word"), str) or not word["word"]:
        return "word missing/empty"
    for key in ("start", "end"):
        v = word.get(key)
        if not isinstance(v, (int, float)) or isinstance(v, bool):
            return f"{key} must be numeric"
    if word["start"] < 0 or word["end"] <= word["start"]:
        return "invalid word timestamps"
    return None


def _validate_audio_duration(audio_duration: Any) -> Optional[float]:
    if not isinstance(audio_duration, (int, float)) or isinstance(audio_duration, bool):
        return None
    if audio_duration <= 0:
        return None
    return float(audio_duration)


def align_reference_lyrics(
    lines: List[str], words: List[Dict[str, Any]], audio_duration: float
) -> Dict[str, Any]:
    """Align expected lyrics to observed transcribed words."""
    if not isinstance(lines, list) or not all(isinstance(l, str) for l in lines):
        return _bad("lines must be a list of strings")
    if not isinstance(words, list):
        return _bad("words must be a list")
    dur = _validate_audio_duration(audio_duration)
    if dur is None:
        return _bad("audio_duration must be a positive number")

    problems: List[str] = []
    clean_words = []
    for w in words:
        err = _validate_word(w)
        if err:
            problems.append(err)
            continue
        clean_words.append(w)
    clean_words.sort(key=lambda x: (x["start"], x["end"]))
    for i in range(len(clean_words)):
        w = clean_words[i]
        if i > 0 and w["start"] < clean_words[i - 1]["end"]:
            problems.append("overlapping word timestamps")
            break

    line_last_obs: Dict[str, int] = {}
    ptr = 0
    out_lines = []
    saw_missing = False

    for idx, display_text in enumerate(lines):
        tokens = normalize_alignment_text(display_text).split()
        if not tokens:
            problems.append(f"line {idx} has no alignable words")
            out_lines.append(
                {
                    "line_id": idx,
                    "display_text": display_text,
                    "start": None,
                    "end": None,
                    "words": [],
                }
            )
            continue

        start_ptr = max(ptr, line_last_obs.get(display_text, -1) + 1)
        p = start_ptr
        line_hits = []
        missing_in_line = False
        for tok in tokens:
            found = None
            for j in range(p, len(clean_words)):
                if _token_eq(tok, clean_words[j].get("word", "")):
                    found = j
                    break
            if found is None:
                missing_in_line = True
                saw_missing = True
                problems.append(f"unmatched expected word: {tok} (line {idx})")
                break
            line_hits.append(found)
            p = found + 1

        if missing_in_line or not line_hits:
            out_lines.append(
                {
                    "line_id": idx,
                    "display_text": display_text,
                    "start": None,
                    "end": None,
                    "words": [],
                }
            )
            continue

        first_idx = min(line_hits)
        last_idx = max(line_hits)
        start = clean_words[first_idx]["start"]
        end = clean_words[last_idx]["end"]
        assigned_words = []
        for j in line_hits:
            w = clean_words[j]
            assigned_words.append(
                {
                    "display_word": w["word"],
                    "start": w["start"],
                    "end": w["end"],
                    "confidence": None,
                }
            )
        if start < 0 or end > dur:
            problems.append(f"line {idx} timestamps outside audio duration")
        if out_lines and out_lines[-1].get("end") is not None and start < out_lines[-1]["end"]:
            problems.append(f"line {idx} overlaps previous line")
        out_lines.append(
            {
                "line_id": idx,
                "display_text": display_text,
                "start": start,
                "end": end,
                "words": assigned_words,
            }
        )
        line_last_obs[display_text] = last_idx
        ptr = last_idx + 1

    # Independent word timestamp validation
    validation_problems = validate_word_timestamps({"lines": out_lines}, dur)
    problems.extend(validation_problems)
    problems = sorted(set(problems))

    status = "ALIGNED"
    if problems or saw_missing:
        status = "WAITING_FOR_LYRIC_ALIGNMENT"
    return {"status": status, "lines": out_lines, "problems": problems}


def validate_word_timestamps(alignment: Dict[str, Any], audio_duration: float) -> List[str]:
    """Independent recheck, no mutation."""
    problems = []
    dur = _validate_audio_duration(audio_duration)
    if dur is None:
        return ["audio_duration invalid"]
    lines = alignment.get("lines")
    if not isinstance(lines, list):
        return ["alignment has no lines list"]
    prev_end = None
    for line in lines:
        if not isinstance(line, dict):
            problems.append("line entry not a dict")
            continue
        words = line.get("words")
        if not isinstance(words, list):
            problems.append("line words not a list")
            continue
        word_start = None
        word_end = None
        for word in words:
            if not isinstance(word, dict):
                problems.append("word entry not a dict")
                continue
            if not isinstance(word.get("start"), (int, float)) or not isinstance(word.get("end"), (int, float)):
                problems.append("word timestamp type invalid")
                continue
            if word["start"] < 0 or word["end"] <= word["start"] or word["end"] > dur:
                problems.append("word timestamp out of range")
            if word_start is None or word["start"] < word_start:
                word_start = word["start"]
            if word_end is None or word["end"] > word_end:
                word_end = word["end"]
            if prev_end is not None and word["start"] < prev_end:
                problems.append("word overlap")
            prev_end = word["end"]
        if line.get("start") is not None:
            if not isinstance(line.get("start"), (int, float)) or not isinstance(line.get("end"), (int, float)):
                problems.append("line timestamps invalid")
            elif line["start"] < 0 or line["end"] > dur or line["end"] <= line["start"]:
                problems.append("line timestamp out of range")
    return sorted(set(problems))


def caption_segments(
    alignment: Dict[str, Any], window_start: float = 0.0, window_end: Optional[float] = None
) -> List[Dict[str, Any]]:
    if not isinstance(alignment, dict):
        return []
    if not isinstance(window_start, (int, float)) or isinstance(window_start, bool):
        return []
    if window_end is None:
        window_end = float("inf")
    if not isinstance(window_end, (int, float)) or isinstance(window_end, bool):
        return []
    if window_end <= window_start:
        return []

    out = []
    for line in alignment.get("lines", []):
        if not isinstance(line, dict):
            continue
        start = line.get("start")
        end = line.get("end")
        if not isinstance(start, (int, float)) or not isinstance(end, (int, float)):
            continue
        if end <= window_start or start >= window_end:
            continue
        crop_start = max(start, window_start) - window_start
        crop_end = min(end, window_end) - window_start
        seg = {"text": line.get("display_text", ""), "start": crop_start, "end": crop_end}
        if out and out[-1]["text"] == seg["text"] and abs(out[-1]["end"] - seg["start"]) < 1e-6:
            out[-1]["end"] = max(out[-1]["end"], seg["end"])
        else:
            out.append(seg)
    return out


def transcribe_sung_lyrics(
    audio_path: Any,
    *,
    transcriber: Optional[Callable[[str], Dict[str, Any]]] = None,
    env: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Transcribe using injected transcriber or forced-local faster-whisper.

    Never silently uses Groq.  If neither is available, returns an error.
    """
    if transcriber is not None:
        if not callable(transcriber):
            return {"error": "transcriber must be callable"}
        try:
            result = transcriber(os.fspath(audio_path))
        except Exception:  # noqa: BLE001
            return {"error": "transcriber raised"}
        if not isinstance(result, dict):
            return {"error": "transcriber returned non-dict"}
        return result

    try:
        from pipeline.whisper_captions import transcribe_words
    except Exception:  # noqa: BLE001
        return {"error": "local transcriber unavailable"}
    if env is None:
        env = dict(os.environ)
    else:
        env = dict(env)
    env["WHISPER_LOCAL"] = "1"
    try:
        return transcribe_words(os.fspath(audio_path), env=env)
    except Exception as exc:  # noqa: BLE001
        return {"error": f"local transcription failed: {type(exc).__name__}"}

```

### pipeline/song_photo_gate.py

```python
# pipeline/song_photo_gate.py
"""Package 10: song photo gate (vertical real-photo posters).

Only routes in gen_images.PHOTO_QUALITY_ROUTES are acceptable.  Everything else
is a HOLD.  This module deliberately never calls a network.
"""
from __future__ import annotations

import hashlib
import os
from typing import Any, Dict, List, Optional, Tuple

PHOTO_QUALITY_ROUTES: frozenset[str] = frozenset()
_REAL_PHOTO_CHECK = None


def _load_routes() -> frozenset[str]:
    global PHOTO_QUALITY_ROUTES
    if PHOTO_QUALITY_ROUTES:
        return PHOTO_QUALITY_ROUTES
    try:
        from gen_images import PHOTO_QUALITY_ROUTES as _R  # type: ignore

        PHOTO_QUALITY_ROUTES = frozenset(_R)
    except Exception:  # noqa: BLE001
        try:
            from gen_images import PHOTO_QUALITY_ROUTES as _R  # type: ignore

            PHOTO_QUALITY_ROUTES = frozenset(_R)
        except Exception:  # noqa: BLE001
            PHOTO_QUALITY_ROUTES = frozenset()
    return PHOTO_QUALITY_ROUTES


def _load_real_photo_check() -> Optional[Tuple[Any, Any]]:
    global _REAL_PHOTO_CHECK
    if _REAL_PHOTO_CHECK is not None:
        return _REAL_PHOTO_CHECK
    try:
        from real_photo_rules import banned_style_in, validate_real_photo_prompt  # type: ignore

        _REAL_PHOTO_CHECK = (banned_style_in, validate_real_photo_prompt)
    except Exception:  # noqa: BLE001
        try:
            from real_photo_rules import banned_style_in, validate_real_photo_prompt  # type: ignore

            _REAL_PHOTO_CHECK = (banned_style_in, validate_real_photo_prompt)
        except Exception:  # noqa: BLE001
            _REAL_PHOTO_CHECK = (None, None)
    return _REAL_PHOTO_CHECK


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _avg_hash(path: str) -> Optional[bytes]:
    try:
        from PIL import Image  # type: ignore
    except Exception:  # noqa: BLE001
        return None
    try:
        with Image.open(path) as im:
            im = im.convert("L").resize((8, 8), Image.BILINEAR)
            return im.tobytes()
    except Exception:  # noqa: BLE001
        return None


def _hamming(a: bytes, b: bytes) -> int:
    if len(a) != len(b):
        return 99
    return sum(bin(x ^ y).count("1") for x, y in zip(a, b))


def _bad(reason: str) -> Dict[str, Any]:
    return {
        "status": "HOLD",
        "problems": [reason],
        "warnings": [],
        "occurrences": [],
    }


def validate_song_photos(manifest: List[Dict[str, Any]], lines: List[str]) -> Dict[str, Any]:
    allowed_routes = _load_routes()
    if not isinstance(manifest, list):
        return _bad("manifest must be a list")
    if not isinstance(lines, list) or not all(isinstance(l, str) for l in lines):
        return _bad("lines must be a list of strings")
    n = len(lines)
    if len(manifest) != n:
        return _bad("manifest size does not match number of lines")
    try:
        ids = [int(m.get("line_id")) for m in manifest]
    except Exception:  # noqa: BLE001
        return _bad("line_id must be an integer")
    if len(set(ids)) != n or set(ids) != set(range(n)):
        return _bad("line_ids must uniquely cover 0..n-1")

    problems: List[str] = []
    warnings: List[str] = []
    occurrences = []
    hashes_seen = {}
    hashes = []
    quota_requested = False

    banned, validator = _load_real_photo_check()

    for entry, line in zip(manifest, lines):
        occ = {"line_id": int(entry.get("line_id")), "ok": True, "problems": []}
        route = entry.get("route")
        if not isinstance(route, str):
            occ["problems"].append("route missing")
        elif route not in allowed_routes:
            occ["problems"].append(f"route not allowed: {route}")

        if entry.get("status") == "quota":
            quota_requested = True
            occ["problems"].append("quota")

        prompt = entry.get("prompt", "")
        if not isinstance(prompt, str) or not prompt.strip():
            occ["problems"].append("prompt missing")
        elif banned is None or validator is None:
            occ["problems"].append("real-photo prompt validator unavailable")
        else:
            try:
                if not validator(prompt):
                    occ["problems"].append("prompt failed real-photo validation")
                if banned(prompt):
                    occ["problems"].append("banned style in prompt")
            except Exception:  # noqa: BLE001
                occ["problems"].append("real-photo prompt validator error")

        path = entry.get("path")
        if not isinstance(path, str) or not os.path.exists(path):
            occ["problems"].append("file missing")
        else:
            if os.path.islink(path):
                occ["problems"].append("symlink not allowed")
            try:
                from PIL import Image  # type: ignore
            except Exception:  # noqa: BLE001
                occ["problems"].append("PIL unavailable")
                Image = None  # type: ignore[assignment]
            if Image is not None:
                try:
                    with Image.open(path) as im:
                        width, height = im.size
                        im.load()
                    if width < 512 or height < 512:
                        occ["problems"].append("dimensions below 512x512")
                    if width > height:
                        occ["problems"].append("not portrait/square (song visuals vertical)")
                    occ["width"] = width
                    occ["height"] = height
                except Exception:  # noqa: BLE001
                    occ["problems"].append("image decode failed")
            try:
                sha = _sha256_file(path)
            except Exception:  # noqa: BLE001
                occ["problems"].append("cannot hash file")
                sha = None
            occ["sha256"] = sha
            if sha:
                hashes.append(sha)
                if sha in hashes_seen:
                    occ["problems"].append("duplicate photo sha256")
                hashes_seen[sha] = True
            supplied = entry.get("sha256")
            if supplied is not None:
                if not isinstance(supplied, str):
                    occ["problems"].append("sha256 must be string")
                elif sha != supplied.lower():
                    occ["problems"].append("sha256 mismatch")
            near_hashes = [h for h in hashes if h != sha]
            h1 = _avg_hash(path)
            if h1 is not None:
                for h0 in near_hashes:
                    # approximate: get other path hash from previous entries
                    pass
        occ["ok"] = not occ["problems"]
        if occ["problems"]:
            problems.extend(occ["problems"])
        occurrences.append(occ)

    # near-duplicate check among all occurrences (same file or average hash)
    for i in range(len(occurrences)):
        for j in range(i):
            if occurrences[i].get("sha256") and occurrences[i]["sha256"] == occurrences[j].get("sha256"):
                continue
            p_i = manifest[i].get("path")
            p_j = manifest[j].get("path")
            if isinstance(p_i, str) and isinstance(p_j, str):
                ha = _avg_hash(p_i)
                hb = _avg_hash(p_j)
                if ha is not None and hb is not None and _hamming(ha, hb) <= 4:
                    occurrences[i]["problems"].append("near-duplicate photo")
                    occurrences[i]["ok"] = False
                    problems.append("near-duplicate photo")

    if quota_requested:
        status = "WAITING_FOR_FREE_QUOTA"
    elif problems:
        status = "HOLD"
    else:
        status = "PASS"
    return {
        "status": status,
        "problems": sorted(set(problems)),
        "warnings": warnings,
        "occurrences": occurrences,
    }

```

### pipeline/song_derivative_verify.py

```python
# pipeline/song_derivative_verify.py
"""Package 11: verify derivative song videos before owner review.

This is explicitly NOT publishing permission.  All checks are offline.
"""
from __future__ import annotations

import hashlib
import os
from typing import Any, Dict, List, Optional

_LONG_W = 1920
_LONG_H = 1080
_TEASER_W = 1080
_TEASER_H = 1920
_TEASER_MAX_SEC = 30.5
_DURATION_TOLERANCE_SEC = 1.5


def _bad(reason: str) -> Dict[str, Any]:
    return {
        "status": "HOLD",
        "problems": [reason],
        "warnings": [],
        "long": None,
        "teaser": None,
        "audio_sha256": None,
        "song_master_id": None,
        "publishing_permission": False,
    }


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_probe() -> Optional[Any]:
    try:
        from media_probe import probe_media  # type: ignore

        return probe_media
    except Exception:  # noqa: BLE001
        try:
            from media_probe import probe_media  # type: ignore

            return probe_media
        except Exception:  # noqa: BLE001
            return None


def verify_song_derivatives(
    render_result: Dict[str, Any],
    *,
    audio_path: str,
    song_master_id: str,
    alignment: Optional[Dict[str, Any]] = None,
    photo_report: Optional[Dict[str, Any]] = None,
    vocal_report: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if not isinstance(render_result, dict):
        return _bad("render_result must be a dict")
    if not isinstance(audio_path, str) or not os.path.isfile(audio_path):
        return _bad("audio_path is not a file")
    if not isinstance(song_master_id, str):
        return _bad("song_master_id must be a string")
    probe = _load_probe()
    if probe is None:
        return _bad("media_probe unavailable")

    problems: List[str] = []
    warnings: List[str] = []
    outputs = render_result.get("outputs")
    if not isinstance(outputs, dict) or "long" not in outputs or "teaser" not in outputs:
        return _bad("render_result outputs missing")

    status = render_result.get("status")
    if status != "preview-ready":
        problems.append("render status not preview-ready")

    audio_sha = _sha256_file(audio_path)
    expected_audio = render_result.get("audio_sha256")
    if not isinstance(expected_audio, str) or expected_audio.lower() != audio_sha:
        problems.append("audio_sha256 mismatch")

    if not isinstance(song_master_id, str) or not song_master_id:
        problems.append("song_master_id missing")

    long_out = outputs["long"]
    teaser_out = outputs["teaser"]
    enriched_long = None
    enriched_teaser = None
    long_sha = None
    teaser_sha = None
    for entry, key, want_w, want_h in (
        (long_out, "long", _LONG_W, _LONG_H),
        (teaser_out, "teaser", _TEASER_W, _TEASER_H),
    ):
        if not isinstance(entry, dict) or not isinstance(entry.get("file"), str):
            problems.append(f"{key} output missing file")
            continue
        path = entry["file"]
        if not os.path.isfile(path):
            problems.append(f"{key} output file missing")
            continue
        sha = _sha256_file(path)
        if key == "long":
            long_sha = sha
        else:
            teaser_sha = sha
        p = probe(path, width=want_w, height=want_h,
                  min_duration=1, max_duration=900)
        if not isinstance(p, dict) or not p.get("ok"):
            detail = ""
            if isinstance(p, dict) and isinstance(p.get("problems"), list):
                detail = ": " + "; ".join(str(x) for x in p["problems"])
            problems.append(f"{key} re-probe failed{detail}")
            continue
        if entry.get("sha256") != sha:
            problems.append(f"{key} sha256 mismatch")
        if p.get("width") != want_w or p.get("height") != want_h:
            problems.append(f"{key} wrong dimensions")
        if p.get("audio_streams", 0) < 1:
            problems.append(f"{key} missing audio stream")
        peak = p.get("max_volume_db")
        if peak is None or peak < -40.0:
            problems.append(f"{key} loudness too low")
        if p.get("duration") is None:
            problems.append(f"{key} duration unknown")
        enriched = dict(entry)
        enriched.update({"probe": p, "sha256": sha})
        if key == "long":
            enriched_long = enriched
            dur = p.get("duration")
            if dur is not None:
                ref_dur = render_result.get("audio_duration_sec")
                if isinstance(ref_dur, (int, float)) and abs(dur - ref_dur) > _DURATION_TOLERANCE_SEC:
                    problems.append("long duration differs from audio duration")
        else:
            enriched_teaser = enriched
            dur = p.get("duration")
            if dur is not None and dur > _TEASER_MAX_SEC:
                problems.append("teaser exceeds 30.5s")

    if long_sha and teaser_sha and long_sha == teaser_sha:
        problems.append("long and teaser share sha256")

    if vocal_report is None:
        warnings.append("vocal_report missing")
        problems.append("vocal evidence missing")
    elif vocal_report.get("status") != "VOCAL_OK":
        problems.append("vocal report not VOCAL_OK")
    if photo_report is None:
        warnings.append("photo_report missing")
        problems.append("photo evidence missing")
    elif photo_report.get("status") != "PASS":
        problems.append("photo report not PASS")
    if alignment is None:
        warnings.append("alignment missing")
        problems.append("alignment evidence missing")
    elif alignment.get("status") != "ALIGNED":
        problems.append("alignment not ALIGNED")

    if problems:
        final_status = "BLOCKED" if (vocal_report and vocal_report.get("status") not in (None, "VOCAL_OK")) else "HOLD"
    else:
        final_status = "READY_FOR_OWNER_REVIEW"
    return {
        "status": final_status,
        "problems": sorted(set(problems)),
        "warnings": warnings,
        "long": enriched_long,
        "teaser": enriched_teaser,
        "audio_sha256": audio_sha,
        "song_master_id": song_master_id,
        "publishing_permission": False,
    }

```

### pipeline/tests/test_song_factory_bulk2.py

```python
# pipeline/tests/test_song_factory_bulk2.py
"""Offline tests for package 7-11 bulk draft.

No network.  ffmpeg/ffprobe required for some fixtures; if missing, tests are
skipped.
"""
from __future__ import annotations

import array
import math
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import song_audio_quality as audio_q
import song_vocal_quality as vocal_q
import song_lyric_alignment as align
import song_photo_gate as photo_gate
import song_derivative_verify as derivative_verify


def _has_ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None


class _NoNetworkMixin:
    def setUp(self):
        self._socket_patch = patch("socket.socket", side_effect=RuntimeError("network disabled"))
        self._socket_patch.start()
        self.addCleanup(self._socket_patch.stop)


class TestAudioQuality(_NoNetworkMixin, unittest.TestCase):
    def test_silent_reject(self):
        if not _has_ffmpeg():
            self.skipTest("ffmpeg not available")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "silence.wav")
            subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-f", "lavfi",
                    "-i", "anullsrc=r=16000:cl=mono:d=3",
                    "-y", p,
                ],
                check=True,
            )
            r = audio_q.inspect_song_audio(p, min_duration=1)
            self.assertIn(r["status"], ("QA_FAILED", "BLOCKED"))
            self.assertFalse(r["ok"])
            self.assertIsInstance(r["rms_dbfs"], float)
            self.assertIsInstance(r["peak_dbfs"], float)
            self.assertTrue(r["silence_ratio"] > 0.9)

    def test_clipped_fail(self):
        if not _has_ffmpeg():
            self.skipTest("ffmpeg not available")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "clip.wav")
            subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-f", "lavfi",
                    "-i", "sine=frequency=1000:duration=2",
                    "-af", "volume=200dB", "-ar", "16000", "-ac", "1",
                    "-y", p,
                ],
                check=True,
            )
            r = audio_q.inspect_song_audio(p, min_duration=1)
            self.assertIsInstance(r["clipping_ratio"], float)
            self.assertTrue(r["clipping_ratio"] > 0)

    def test_lufs_fields_honest(self):
        if not _has_ffmpeg():
            self.skipTest("ffmpeg not available")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "noise.wav")
            subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-f", "lavfi",
                    "-i", "anoisesrc=d=2:c=pink:a=0.3",
                    "-ar", "16000", "-ac", "1", "-y", p,
                ],
                check=True,
            )
            r = audio_q.inspect_song_audio(p, min_duration=1)
            if r["integrated_lufs"] is not None:
                self.assertIsInstance(r["integrated_lufs"], float)
            if r["true_peak_dbfs"] is not None:
                self.assertIsInstance(r["true_peak_dbfs"], float)


class TestVocalQuality(_NoNetworkMixin, unittest.TestCase):
    def test_pure_sine_reject(self):
        if not _has_ffmpeg():
            self.skipTest("ffmpeg not available")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "tone.wav")
            subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-f", "lavfi",
                    "-i", "sine=frequency=440:duration=6",
                    "-ar", "16000", "-ac", "1", "-y", p,
                ],
                check=True,
            )
            r = vocal_q.validate_song_vocals(p, expected_lines=["hello"], transcriber=lambda p: {"words": []})
            self.assertEqual(r["status"], "REJECT")

    def test_silent_reject(self):
        if not _has_ffmpeg():
            self.skipTest("ffmpeg not available")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "silent.wav")
            subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-f", "lavfi",
                    "-i", "anullsrc=r=16000:cl=mono:d=6", "-y", p,
                ],
                check=True,
            )
            r = vocal_q.validate_song_vocals(p)
            self.assertEqual(r["status"], "REJECT")

    def test_missing_transcriber_waiting(self):
        if not _has_ffmpeg():
            self.skipTest("ffmpeg not available")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "noise.wav")
            subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-f", "lavfi",
                    "-i", "aevalsrc=0.4*sin(2*PI*(220+110*sin(2*PI*0.5*t))*t):s=16000:d=6",
                    "-ar", "16000", "-ac", "1", "-y", p,
                ],
                check=True,
            )
            r = vocal_q.validate_song_vocals(p, expected_lines=["x"])
            self.assertTrue(r["status"].startswith("WAITING"))


class TestLyricAlignment(_NoNetworkMixin, unittest.TestCase):
    def test_exact_alignment(self):
        lines = ["hello world", "foo bar"]
        words = [
            {"word": "Hello", "start": 0.0, "end": 0.5},
            {"word": "world", "start": 0.6, "end": 1.0},
            {"word": "foo", "start": 2.0, "end": 2.5},
            {"word": "bar", "start": 2.6, "end": 3.0},
        ]
        r = align.align_reference_lyrics(lines, words, 10.0)
        self.assertEqual(r["status"], "ALIGNED")
        self.assertEqual(r["lines"][0]["start"], 0.0)
        self.assertEqual(r["lines"][1]["start"], 2.0)

    def test_repeated_chorus(self):
        lines = ["la la", "la la"]
        words = [
            {"word": "la", "start": 0.0, "end": 0.2},
            {"word": "la", "start": 0.3, "end": 0.5},
            {"word": "la", "start": 2.0, "end": 2.2},
            {"word": "la", "start": 2.3, "end": 2.5},
        ]
        r = align.align_reference_lyrics(lines, words, 10.0)
        self.assertEqual(r["status"], "ALIGNED")
        self.assertAlmostEqual(r["lines"][1]["start"], 2.0)

    def test_missing_word_fail_closed(self):
        lines = ["hello brave world"]
        words = [
            {"word": "hello", "start": 0.0, "end": 0.5},
            {"word": "world", "start": 1.0, "end": 1.5},
        ]
        r = align.align_reference_lyrics(lines, words, 10.0)
        self.assertEqual(r["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertTrue(any("unmatched" in p for p in r["problems"]))

    def test_caption_crop(self):
        lines = ["one", "two", "three"]
        words = [
            {"word": "one", "start": 0.0, "end": 1.0},
            {"word": "two", "start": 2.0, "end": 3.0},
            {"word": "three", "start": 4.0, "end": 5.0},
        ]
        r = align.align_reference_lyrics(lines, words, 10.0)
        segs = align.caption_segments(r, window_start=1.5, window_end=4.5)
        self.assertTrue(segs)
        for s in segs:
            self.assertGreaterEqual(s["start"], 0.0)
            self.assertLessEqual(s["end"], 3.0)

    def test_validate_word_timestamps(self):
        alignment = {
            "lines": [
                {"words": [{"word": "a", "start": 2.0, "end": 0.5}]},
            ]
        }
        problems = align.validate_word_timestamps(alignment, 10.0)
        self.assertTrue(problems)


class TestPhotoGate(_NoNetworkMixin, unittest.TestCase):
    def _make_img(self, path, color):
        from PIL import Image
        im = Image.new("RGB", (600, 800), color)
        im.save(path, "PNG")

    def setUp(self):
        super().setUp()
        photo_gate.PHOTO_QUALITY_ROUTES = frozenset({"cloudflare"})
        photo_gate._REAL_PHOTO_CHECK = (
            lambda text: False,
            lambda text: True,
        )

    def test_route_rejection(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.png")
            self._make_img(p, "red")
            manifest = [
                {
                    "line_id": 0,
                    "prompt": "photo",
                    "route": "pollinations",
                    "path": p,
                }
            ]
            r = photo_gate.validate_song_photos(manifest, ["line"])
            self.assertEqual(r["status"], "HOLD")
            self.assertTrue(any("route" in x for x in r["problems"]))

    def test_duplicate_sha(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "same.png")
            self._make_img(p, "blue")
            manifest = [
                {"line_id": 0, "prompt": "p", "route": "cloudflare", "path": p},
                {"line_id": 1, "prompt": "p", "route": "cloudflare", "path": p},
            ]
            r = photo_gate.validate_song_photos(manifest, ["a", "b"])
            self.assertEqual(r["status"], "HOLD")
            self.assertTrue(any("duplicate" in x for x in r["problems"]))

    def test_missing_occurrence(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "ok.png")
            self._make_img(p, "green")
            manifest = [{"line_id": 0, "prompt": "p", "route": "cloudflare", "path": p}]
            r = photo_gate.validate_song_photos(manifest, ["a", "b"])
            self.assertEqual(r["status"], "HOLD")

    def test_prompt_rejection(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "p.png")
            self._make_img(p, "black")
            photo_gate._REAL_PHOTO_CHECK = (
                lambda text: True,  # banned style
                lambda text: False,
            )
            manifest = [{"line_id": 0, "prompt": "p", "route": "cloudflare", "path": p}]
            r = photo_gate.validate_song_photos(manifest, ["a"])
            self.assertEqual(r["status"], "HOLD")


class TestDerivativeVerify(_NoNetworkMixin, unittest.TestCase):
    def _make_mp4(self, path, w, h):
        subprocess.run(
            [
                "ffmpeg", "-v", "error", "-f", "lavfi",
                "-i", f"testsrc=size={w}x{h}:rate=24:duration=4",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
                "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-shortest", "-y", path,
            ],
            check=True,
        )

    def test_ready_with_reports(self):
        if not _has_ffmpeg():
            self.skipTest("ffmpeg not available")
        with tempfile.TemporaryDirectory() as d:
            long_p = os.path.join(d, "long.mp4")
            teaser_p = os.path.join(d, "teaser.mp4")
            self._make_mp4(long_p, 1920, 1080)
            self._make_mp4(teaser_p, 1080, 1920)
            audio_p = os.path.join(d, "audio.wav")
            subprocess.run(
                ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=220:duration=3", "-y", audio_p],
                check=True,
            )
            import hashlib
            audio_sha = hashlib.sha256(open(audio_p, "rb").read()).hexdigest()
            render = {
                "status": "preview-ready",
                "audio_sha256": audio_sha,
                "audio_duration_sec": 4.0,
                "duration_sec": 4.0,
                "outputs": {
                    "long": {"file": long_p, "sha256": hashlib.sha256(open(long_p, "rb").read()).hexdigest()},
                    "teaser": {"file": teaser_p, "sha256": hashlib.sha256(open(teaser_p, "rb").read()).hexdigest()},
                },
            }
            r = derivative_verify.verify_song_derivatives(
                render,
                audio_path=audio_p,
                song_master_id="m1",
                alignment={"status": "ALIGNED"},
                photo_report={"status": "PASS"},
                vocal_report={"status": "VOCAL_OK"},
            )
            self.assertEqual(r["status"], "READY_FOR_OWNER_REVIEW")
            self.assertFalse(r["publishing_permission"])

    def test_missing_vocal__old(self):
        if not _has_ffmpeg():
            self.skipTest("ffmpeg not available")
        with tempfile.TemporaryDirectory() as d:
            long_p = os.path.join(d, "long.mp4")
            teaser_p = os.path.join(d, "teaser.mp4")
            self._make_mp4(long_p, 1920, 1080)
            self._make_mp4(teaser_p, 1080, 1920)
            audio_p = os.path.join(d, "audio.wav")
            subprocess.run(
                ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=220:duration=3", "-y", audio_p],
                check=True,
            )
            import hashlib
            audio_sha = hashlib.sha256(open(audio_p, "rb").read()).hexdigest()
            render = {
                "status": "preview-ready",
                "audio_sha256": audio_sha,
                "audio_duration_sec": 4.0,
                "outputs": {
                    "long": {"file": long_p, "sha256": hashlib.sha256(open(long_p, "rb").read()).hexdigest()},
                    "teaser": {"file": teaser_p, "sha256": hashlib.sha256(open(teaser_p, "rb").read()).hexdigest()},
                },
            }
            r = derivative_verify.verify_song_derivatives(
                render,
                audio_path=audio_p,
                song_master_id="m1",
                alignment={"status": "ALIGNED"},
                photo_report={"status": "PASS"},
            )
            self.assertEqual(r["status"], "HOLD")

    def test_same_sha_rejected(self):
        if not _has_ffmpeg():
            self.skipTest("ffmpeg not available")
        with tempfile.TemporaryDirectory() as d:
            long_p = os.path.join(d, "same.mp4")
            self._make_mp4(long_p, 1920, 1080)
            audio_p = os.path.join(d, "audio.wav")
            subprocess.run(
                ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=220:duration=3", "-y", audio_p],
                check=True,
            )
            import hashlib
            audio_sha = hashlib.sha256(open(audio_p, "rb").read()).hexdigest()
            sha = hashlib.sha256(open(long_p, "rb").read()).hexdigest()
            render = {
                "status": "preview-ready",
                "audio_sha256": audio_sha,
                "audio_duration_sec": 4.0,
                "outputs": {
                    "long": {"file": long_p, "sha256": sha},
                    "teaser": {"file": long_p, "sha256": sha},
                },
            }
            r = derivative_verify.verify_song_derivatives(
                render,
                audio_path=audio_p,
                song_master_id="m1",
                alignment={"status": "ALIGNED"},
                photo_report={"status": "PASS"},
                vocal_report={"status": "VOCAL_OK"},
            )
            self.assertEqual(r["status"], "HOLD")
            self.assertTrue(any("sha256" in p for p in r["problems"]))


if __name__ == "__main__":
    unittest.main()

```

---

## Mercury round1 patch notes + report (verbatim; flaws above supersede)

## Patch notes

```python
# 1. song_video.render_song_outputs
# Replace hardcoded voice=True with a vocal_report parameter.  Quality gate gets
# voice only when vocal status is VOCAL_OK.  If an alignment dict is provided,
# use alignment captions; otherwise block with WAITING_FOR_LYRIC_ALIGNMENT.
# _segments_for remains only for preview-labelled renders, never READY.

def render_song_outputs(
    job, lines, out_dir, audio_path, bgs=None, bg_source="",
    vocal_report=None, alignment=None,
):
    ...
    voice = bool(vocal_report and vocal_report.get("status") == "VOCAL_OK")
    quality = reel_factory.quality_gate(
        bgs, lines, kind, audio_meta={"voice": voice}, bg_source=bg_source,
    )
    if alignment is None:
        return {"status": "preview-blocked-quality",
                "reasons": ["WAITING_FOR_LYRIC_ALIGNMENT"]}
    ...
```

```python
# 2. reel_factory.backgrounds
# For song kind, do not use hero/borrowed/drawn fallback on READY path.
# Return manifest entries with route/status per line so song_photo_gate can
# judge.  Keep label for humans.

def backgrounds(job, n_lines, out_dir, lines=None):
    ...
    manifest = []
    for line in lines:
        if route == "hero-other-job":
            entry = {"route": "borrowed", "status": "hold"}
        else:
            entry = {"route": route, "path": path, "prompt": prompt}
        manifest.append(entry)
    return manifest, label
```

```python
# 3. generation_jobs._run_song integration order
# audio quality -> vocal -> alignment -> photos -> render -> derivative verify.
# Any HOLD/WAITING propagates; no READY is emitted.

def _run_song(job, lines, ...):
    audio_report = inspect_song_audio(audio_path)
    if audio_report["status"] != "PASS":
        return {"status": "HOLD", "reasons": audio_report["problems"]}
    vocal_report = validate_song_vocals(audio_path, expected_lines=lines)
    if vocal_report["status"] not in ("VOCAL_OK",):
        return {"status": vocal_report["status"]}
    alignment = align_reference_lyrics(lines, words, audio_duration)
    if alignment["status"] != "ALIGNED":
        return {"status": alignment["status"]}
    photo_report = validate_song_photos(manifest, lines)
    if photo_report["status"] != "PASS":
        return {"status": photo_report["status"]}
    render = render_song_outputs(..., vocal_report=vocal_report, alignment=alignment)
    verified = verify_song_derivatives(render, ...)
    return verified
```

## Report

Files drafted:
- `pipeline/song_audio_quality.py`
- `pipeline/song_vocal_quality.py`
- `pipeline/song_lyric_alignment.py`
- `pipeline/song_photo_gate.py`
- `pipeline/song_derivative_verify.py`
- `pipeline/tests/test_song_factory_bulk2.py`

What is NOT VERIFIED:
- Real ACE vocal classifier.  Pitch-based confidence is heuristic and uncalibrated.
- Real photo authenticity beyond route/provenance.  We cannot visually verify.
- Loudness/silence/clipping thresholds.  Constants are marked for calibration.
- `integrated_lufs`/`true_peak_dbfs` are only parsed from ffmpeg loudnorm; otherwise returned as `None`.
- The lyric alignment is sequential, not a semantic/multilingual alignment.

Next integration steps:
1. Land these modules behind feature flags; run against a handful of known-good masters and update thresholds.
2. Wire `render_song_outputs` to `vocal_report` and `alignment` per patch note 1.
3. Update `reel_factory.backgrounds` song path to emit photo gate manifest entries.
4. Wire `generation_jobs._run_song` in the exact order listed above.
5. Add a small end-to-end fixture that feeds a real song through all five modules.