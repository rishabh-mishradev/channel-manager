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
    report["status"] = "PASS" if not report["problems"] else "QA_FAILED"
    report["ok"] = report["status"] == "PASS"
    return report

