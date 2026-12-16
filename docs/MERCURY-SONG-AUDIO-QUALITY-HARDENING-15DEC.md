# Mercury draft — song_audio_quality hardening (15 Dec 2026)

Status: DRAFT ONLY. Asal pipeline apply NAHI kiya. Posting taale band.
Gap: `pipeline/song_audio_quality.py` Phase 5 bulk ke baad alag hardening
nahi hua tha (memory mein is module ka alag draft nahi).

## Probe-proven gaps (asal code, offline monkeypatch probe)
- `min_duration=NaN` PASS, `max_duration=inf` PASS.
- probed `warnings=123` par TypeError CRASH; `problems="bad"` akshar-akshar
  problems ban jaate the.
- Malformed facts PASS: duration="six", bytes=-5, audio_codec=123,
  sample_rate="x".
- Duration mismatch PASS: probed 600s, PCM 6s.
- Leading silence 5s + music 6s par jhootha "long silent gap in middle"
  (comment leading/trailing pad allow karta tha, code nahi).
- loudnorm None/None chup PASS; true_peak +3.0 dBFS PASS.
- channels None (ffprobe fail ya >2) chup PASS.
- `_decode_pcm` capture_output unbounded stdout pehle memory mein, cap baad
  mein; loudnorm stderr bhi unbounded.
- Success-path `_sha256_file` unguarded crash sambhav.

## Mercury rounds (low, max 65536, ek-ek call)
- Round 1: 16,886 token. Poora module, Muse probe pass (normal PASS,
  NaN/inf BLOCKED, malformed QA_FAILED, mismatch/TP/channels/bytes
  QA_FAILED, leading/trailing PASS, middle QA_FAILED, silent/DC QA_FAILED,
  odd PCM BLOCKED). Chook: (1) test file gayab, (2) `_run_capped`
  selectors/os.read pipe par — Windows laptop par nahi chalega.
  Note: constant-10000 PCM fixture DC offset se fail hua, woh sahi tha,
  fixture galat tha; alternating fixture se normal PASS.
- Corrected round: 9,944 token. `_run_capped` threading wala sahi;
  test file REJECT — `analyze_audio` invent, report keys/shape galat,
  `_load_probe` return shape galat.
- Final splice (Muse): round-1 module + threading `_run_capped` +
  race guard (process jaldi khatm ho toh cap-exceeded error gayab ho
  jaata tha, probe mein pakda) + Muse test file.

## Test (offline, /tmp tree, network-zero socket guard)
- Naya test file: 13/13 PASS.
- Maujooda `test_song_factory_bulk2.TestAudioQuality` overlay: 3/3 PASS
  (asal ffmpeg silent/clipped/noise fixtures).
- Real song master / threshold calibration NOT VERIFIED.

## Behaviour badlav (owner ko batana hai, apply se pehle)
- channels unknown ya >2 ab QA_FAILED (pehle chup PASS).
- true_peak > 0 dBFS aur integrated LUFS > 0 ab QA_FAILED; loudnorm
  na mile toh PASS + warning (chup nahi).
- |DC offset| > 0.1 aur silence_ratio > 0.9 ab problem (provisional
  threshold, asal gaano par calibration baaki).
- duration_seconds ab PCM-measured hai, probed nahi; mismatch
  max(1s, 2%) se zyada QA_FAILED.
- max_duration hard cap 3600s; bytes file-size se match lazmi.

## Apply-ready
Haan, draft ke roop mein: poori file replacement
`pipeline/song_audio_quality.py` + naya test file, phir poori suite
(Windows laptop par bhi, threading _run_capped wahi ke liye hai).
Apply is lane mein nahi kiya.

## Replacement: pipeline/song_audio_quality.py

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
import threading
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

# Calibration constants.  These are deliberately provisional; they need to be
# checked against a library of known-good mastered songs before production.
_MIN_DURATION_DEFAULT = 5.0
_MAX_DURATION_DEFAULT = 900.0
_MAX_DURATION_ABSOLUTE = 3600.0  # hard cap for max_duration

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
_MAX_DC_OFFSET = 0.1
_MAX_SILENCE_RATIO = 0.9

# Sanitization limits
_MAX_WARNINGS = 100
_MAX_WARNING_LENGTH = 200
_MAX_PROBLEMS = 100
_MAX_PROBLEM_LENGTH = 200

# Sample rate bounds
_MIN_SAMPLE_RATE = 8000
_MAX_SAMPLE_RATE = 192000

# Loudness thresholds (provisional)
_MAX_TRUE_PEAK_DBFS = 0.0
_MAX_INTEGRATED_LUFS = 0.0
_MIN_INTEGRATED_LUFS = -70.0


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


def _clean_text(s: Any, max_len: int = 200) -> str:
    """Convert to str, strip, remove control chars, cap length."""
    if s is None:
        return ""
    text = str(s)
    # Remove control characters (including NUL)
    text = "".join(ch for ch in text if ord(ch) >= 32)
    text = text.strip()
    if len(text) > max_len:
        text = text[:max_len]
    return text


def _sanitize_list(value: Any, max_items: int, max_len: int) -> Optional[List[str]]:
    """Return a sanitized list of strings, or None if input is not a list."""
    if not isinstance(value, list):
        return None
    result = []
    for item in value[:max_items]:
        result.append(_clean_text(item, max_len))
    return result


def _load_probe() -> Optional[Any]:
    try:
        from media_probe import probe_audio  # type: ignore
        return probe_audio
    except Exception:
        return None


def _sha256_file(path: str) -> Optional[str]:
    """Compute SHA-256 of file. Returns None on any error."""
    try:
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return None


def _run_capped(cmd, timeout, max_stdout=None, max_stderr=None):
    """
    Run a command with capped stdout/stderr capture, safe on Windows and POSIX.
    Returns (returncode|None, stdout bytes, stderr bytes, error|None).
    """
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
        )
    except OSError:
        return None, b"", b"", "exec failed"

    stdout_data = bytearray()
    stderr_data = bytearray()
    stdout_exceeded = threading.Event()
    stderr_exceeded = threading.Event()

    def reader(pipe, storage, cap, exceeded_event):
        try:
            while True:
                chunk = pipe.read(4096)
                if not chunk:
                    break
                if cap is not None:
                    remaining = cap + 1 - len(storage)
                    if remaining > 0:
                        storage.extend(chunk[:remaining])
                    if len(storage) >= cap + 1:
                        exceeded_event.set()
                else:
                    storage.extend(chunk)
        except Exception:
            pass
        finally:
            pipe.close()

    t_out = threading.Thread(target=reader, args=(proc.stdout, stdout_data, max_stdout, stdout_exceeded))
    t_err = threading.Thread(target=reader, args=(proc.stderr, stderr_data, max_stderr, stderr_exceeded))
    t_out.daemon = True
    t_err.daemon = True
    t_out.start()
    t_err.start()

    error = None
    returncode = None
    start = time.monotonic()

    try:
        while True:
            if timeout is not None and time.monotonic() - start > timeout:
                error = "timeout"
                proc.kill()
                break
            if max_stdout is not None and stdout_exceeded.is_set():
                error = "stdout exceeded cap"
                proc.kill()
                break
            if max_stderr is not None and stderr_exceeded.is_set():
                error = "stderr exceeded cap"
                proc.kill()
                break
            try:
                returncode = proc.wait(timeout=0.05)
                break
            except subprocess.TimeoutExpired:
                continue
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        t_out.join(timeout=1.0)
        t_err.join(timeout=1.0)

    # Race guard: process may finish before the poll loop sees the event.
    if error is None and max_stdout is not None and stdout_exceeded.is_set():
        error = "stdout exceeded cap"
        returncode = None
    if error is None and max_stderr is not None and stderr_exceeded.is_set():
        error = "stderr exceeded cap"
        returncode = None
    return returncode, bytes(stdout_data), bytes(stderr_data), error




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
    returncode, stdout, stderr, err = _run_capped(
        cmd, timeout=120, max_stdout=max_bytes + 1, max_stderr=65536
    )
    if err is not None:
        return None, "PCM decode failed"
    if returncode != 0:
        return None, "PCM decode failed"
    if len(stdout) > max_bytes:
        return None, "PCM decode exceeded byte cap"
    if not stdout:
        return None, "PCM decode produced empty output"
    return bytes(stdout), None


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


def _silence_stats(
    samples: array.array,
) -> Tuple[float, float, float]:
    """Return (silence_ratio, longest_silence_seconds, longest_middle_silence_seconds)."""
    win = max(1, int(_PCM_RATE * _SILENCE_WINDOW_SEC))
    n_windows = max(1, len(samples) // win)
    silent_windows = 0
    longest_run = 0
    longest_middle_run = 0

    i = 0
    while i < n_windows:
        start = i * win
        end = min(len(samples), start + win)
        silent = True
        for j in range(start, end):
            if abs(int(samples[j])) >= _SILENCE_AMPLITUDE:
                silent = False
                break
        if silent:
            # Start of a silent run
            run_start = i
            while i < n_windows:
                start = i * win
                end = min(len(samples), start + win)
                silent = True
                for j in range(start, end):
                    if abs(int(samples[j])) >= _SILENCE_AMPLITUDE:
                        silent = False
                        break
                if not silent:
                    break
                i += 1
            run_end = i - 1  # inclusive
            run_len = run_end - run_start + 1
            if run_len > longest_run:
                longest_run = run_len
            # Middle run: does not touch first or last window
            if run_start > 0 and run_end < n_windows - 1:
                if run_len > longest_middle_run:
                    longest_middle_run = run_len
            silent_windows += run_len
        else:
            i += 1

    ratio = silent_windows / n_windows
    seconds = longest_run * _SILENCE_WINDOW_SEC
    middle_seconds = longest_middle_run * _SILENCE_WINDOW_SEC
    return ratio, seconds, middle_seconds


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
    returncode, _stdout, stderr, err = _run_capped(
        cmd, timeout=180, max_stdout=4096, max_stderr=1_048_576
    )
    if err is not None or returncode != 0:
        return None, None
    txt = stderr.decode("utf-8", "replace")
    start = txt.find("{")
    end = txt.rfind("}")
    if start < 0 or end <= start:
        return None, None
    try:
        data = json.loads(txt[start : end + 1])
    except Exception:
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


def _ffprobe_channels(path: str, ffprobe: str) -> Optional[int]:
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-select_streams",
        "a:0",
        "-show_entries",
        "stream=channels",
        "-of",
        "csv=p=0",
        path,
    ]
    returncode, stdout, _stderr, err = _run_capped(
        cmd, timeout=60, max_stdout=1024, max_stderr=65536
    )
    if err is not None or returncode != 0:
        return None
    try:
        val = int(stdout.decode("utf-8", "replace").strip())
    except (ValueError, TypeError):
        return None
    return val if val > 0 else None


def _validate_probed(
    probed: Dict[str, Any],
    path: str,
    min_duration: float,
    max_duration: float,
) -> Tuple[bool, List[str], Dict[str, Any]]:
    """Validate probed fields. Returns (valid, problems, sanitized_fields)."""
    problems: List[str] = []
    fields: Dict[str, Any] = {
        "duration": None,
        "bytes": None,
        "codec": None,
        "sample_rate": None,
    }

    # Check required keys
    required = ("ok", "duration", "bytes", "audio_codec", "sample_rate")
    for key in required:
        if key not in probed:
            problems.append(f"media_probe missing field: {key}")
            return False, problems, fields

    # ok must be True
    if probed.get("ok") is not True:
        problems.append("media_probe ok is not True")
        return False, problems, fields

    # duration: finite number within [min, max]
    dur = probed.get("duration")
    if not _is_number(dur) or not math.isfinite(float(dur)):
        problems.append("malformed duration")
    else:
        dur_f = float(dur)
        if dur_f < min_duration or dur_f > max_duration:
            problems.append("duration outside allowed range")
        else:
            fields["duration"] = dur_f

    # bytes: int >0 and matches file size
    b = probed.get("bytes")
    if not isinstance(b, int) or isinstance(b, bool) or b <= 0:
        problems.append("malformed bytes")
    else:
        try:
            actual_size = os.path.getsize(path)
        except Exception:
            actual_size = -1
        if actual_size != b:
            problems.append("bytes mismatch with file size")
        else:
            fields["bytes"] = b

    # audio_codec: non-empty clean string
    codec = probed.get("audio_codec")
    if not isinstance(codec, str) or not codec.strip():
        problems.append("malformed audio_codec")
    else:
        cleaned = _clean_text(codec, 100)
        if not cleaned:
            problems.append("malformed audio_codec")
        else:
            fields["codec"] = cleaned

    # sample_rate: int in sane range
    sr = probed.get("sample_rate")
    if not isinstance(sr, int) or isinstance(sr, bool) or not (_MIN_SAMPLE_RATE <= sr <= _MAX_SAMPLE_RATE):
        problems.append("malformed sample_rate")
    else:
        fields["sample_rate"] = sr

    valid = not problems
    return valid, problems, fields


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
    # --- Validate parameters ---
    if not _is_number(min_duration) or not _is_number(max_duration):
        return _bad_input("min_duration/max_duration must be numbers")
    if not math.isfinite(float(min_duration)) or not math.isfinite(float(max_duration)):
        return _bad_input("min_duration/max_duration must be finite")
    if min_duration <= 0 or max_duration <= min_duration:
        return _bad_input("invalid duration range")
    if max_duration > _MAX_DURATION_ABSOLUTE:
        return _bad_input(f"max_duration exceeds absolute cap {_MAX_DURATION_ABSOLUTE}")

    if not isinstance(ffmpeg, str) or not isinstance(ffprobe, str):
        return _bad_input("ffmpeg/ffprobe must be strings")
    for name, val in (("ffmpeg", ffmpeg), ("ffprobe", ffprobe)):
        if not val.strip() or any(ord(ch) < 32 for ch in val):
            return _bad_input(f"{name} must be non-empty and control-free")

    # --- Validate path ---
    try:
        path = os.fspath(path)
    except Exception:
        return _bad_input("path must be a file path")
    if not isinstance(path, str) or "\x00" in path:
        return _bad_input("path must be a string without NUL")
    if not os.path.isfile(path):
        return _bad_input("audio file does not exist")
    try:
        if os.path.getsize(path) == 0:
            return _bad_input("audio file is empty")
    except Exception:
        return _bad_input("cannot stat audio file")

    report = _bad_input("pending")
    report["problems"] = []
    warnings: List[str] = []

    # --- Probe ---
    probe = _load_probe()
    if probe is None:
        report["problems"] = ["media_probe unavailable"]
        report["status"] = "BLOCKED"
        return report

    try:
        probed = probe(path, min_duration=min_duration, max_duration=max_duration)
    except Exception:
        report["problems"] = ["media_probe failed"]
        report["status"] = "BLOCKED"
        return report

    if not isinstance(probed, dict):
        report["problems"] = ["media_probe returned malformed report"]
        report["status"] = "BLOCKED"
        return report

    # --- Sanitize warnings and problems from probe ---
    probe_warnings = _sanitize_list(probed.get("warnings"), _MAX_WARNINGS, _MAX_WARNING_LENGTH)
    probe_problems = _sanitize_list(probed.get("problems"), _MAX_PROBLEMS, _MAX_PROBLEM_LENGTH)
    if probe_warnings is None:
        report["problems"].append("malformed probe warnings")
        probe_warnings = []
    if probe_problems is None:
        report["problems"].append("malformed probe problems")
        probe_problems = []
    warnings.extend(probe_warnings)

    # --- Validate core facts ---
    valid_facts, fact_problems, fields = _validate_probed(
        probed, path, min_duration, max_duration
    )
    if fact_problems:
        report["problems"].extend(fact_problems)

    # Determine if we can proceed with full analysis
    facts_failed = (not valid_facts) or bool(probe_problems) or (probed.get("ok") is not True)

    # Always try to get channels (needed for both paths)
    channels = _ffprobe_channels(path, ffprobe)
    if channels is None or channels not in (1, 2):
        report["problems"].append("channel count unknown/unsupported")
        channels = None  # sanitize to None

    # Fill report fields with sanitized values
    report["channels"] = channels
    report["bytes"] = fields["bytes"]
    report["codec"] = fields["codec"]
    report["sample_rate"] = fields["sample_rate"]
    report["duration_seconds"] = fields["duration"]  # will be overwritten by PCM later if possible

    # --- Compute SHA-256 (guarded) ---
    sha = _sha256_file(path)
    if sha is None:
        report["problems"].append("failed to compute audio SHA-256")
        facts_failed = True
    else:
        report["audio_sha256"] = sha

    # --- Decode PCM (guarded) ---
    raw, decode_err = _decode_pcm(path, ffmpeg, _PCM_BYTE_CAP)
    if decode_err is not None:
        report["problems"].append(decode_err)
        report["status"] = "BLOCKED"
        return report

    # Check even length
    if len(raw) % 2 != 0:
        report["problems"].append("PCM decode produced odd-length data")
        report["status"] = "BLOCKED"
        return report

    try:
        samples = array.array("h", raw)
    except Exception:
        report["problems"].append("PCM decode produced non-s16 data")
        report["status"] = "BLOCKED"
        return report

    if len(samples) == 0:
        report["problems"].append("PCM decode produced no samples")
        report["status"] = "BLOCKED"
        return report

    # --- Compute PCM metrics ---
    n = len(samples)
    pcm_duration = n / float(_PCM_RATE)
    report["duration_seconds"] = pcm_duration

    report["rms_dbfs"] = _rms_dbfs(samples)
    report["peak_dbfs"] = _peak_dbfs(samples)

    silence_ratio, longest_silence, middle_silence = _silence_stats(samples)
    report["silence_ratio"] = silence_ratio
    report["longest_silence_seconds"] = longest_silence

    clipping = sum(1 for s in samples if abs(int(s)) >= _CLIP_AMPLITUDE)
    report["clipping_samples"] = clipping
    report["clipping_ratio"] = clipping / float(n)

    mean = sum(int(s) for s in samples) / float(n)
    report["dc_offset"] = mean / 32767.0

    # --- Loudness ---
    integrated, tp = _parse_loudnorm(path, ffmpeg)
    report["integrated_lufs"] = integrated
    report["true_peak_dbfs"] = tp

    if integrated is None or tp is None:
        warnings.append("loudness measurement unavailable")
    else:
        if tp > _MAX_TRUE_PEAK_DBFS:
            report["problems"].append("true peak above 0 dBFS")
        if integrated > _MAX_INTEGRATED_LUFS:
            report["problems"].append("integrated LUFS above 0 dBFS")
        elif integrated < _MIN_INTEGRATED_LUFS:
            warnings.append("integrated LUFS very quiet")

    # --- Duration cross-check (if probe duration valid) ---
    if fields["duration"] is not None:
        probed_dur = fields["duration"]
        tolerance = max(1.0, 0.02 * probed_dur)
        if abs(pcm_duration - probed_dur) > tolerance:
            report["problems"].append("duration mismatch between probe and PCM")

    # --- Duration range check (based on PCM) ---
    if pcm_duration < min_duration or pcm_duration > max_duration:
        report["problems"].append("duration outside allowed range")

    # --- Quality checks ---
    if report["rms_dbfs"] < _NEAR_SILENT_RMS_DBFS:
        report["problems"].append("near-silent audio")
    if report["clipping_ratio"] > _MAX_CLIP_RATIO:
        report["problems"].append("excessive clipping")
    if abs(report["dc_offset"]) > _MAX_DC_OFFSET:
        report["problems"].append("excessive DC offset")
    if report["silence_ratio"] > _MAX_SILENCE_RATIO:
        report["problems"].append("high silence ratio")
    if middle_silence > _MAX_MIDDLE_SILENCE_SEC:
        report["problems"].append("long silent gap in middle of audio")

    # --- Finalize ---
    report["warnings"] = warnings[:_MAX_WARNINGS]
    report["problems"] = sorted(set(report["problems"]))
    report["status"] = "PASS" if not report["problems"] else "QA_FAILED"
    report["ok"] = report["status"] == "PASS"
    return report

```

## Naya test: pipeline/tests/test_song_audio_quality_hardening_15dec.py

```python
# pipeline/tests/test_song_audio_quality_hardening_15dec.py
"""Offline hardening tests for song_audio_quality (15 Dec draft).

No network. Internal probe/decode/loudnorm/channels are monkeypatched;
_run_capped is exercised with sys.executable only.
"""
from __future__ import annotations

import array
import os
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import song_audio_quality as q

KEYS = {
    "ok", "status", "problems", "audio_sha256", "bytes", "codec",
    "sample_rate", "channels", "duration_seconds", "integrated_lufs",
    "true_peak_dbfs", "rms_dbfs", "peak_dbfs", "silence_ratio",
    "longest_silence_seconds", "clipping_samples", "clipping_ratio",
    "dc_offset", "warnings",
}


def _alt(seconds, value=10000):
    n = int(16000 * seconds)
    return array.array("h", [value, -value] * (n // 2))


class TestSongAudioQualityHardening(unittest.TestCase):
    def setUp(self):
        self._sock = patch("socket.socket",
                           side_effect=RuntimeError("network disabled"))
        self._sock.start()
        self.addCleanup(self._sock.stop)
        fd, self.path = tempfile.mkstemp(suffix=".wav")
        os.write(fd, b"x" * 100)
        os.close(fd)
        self.addCleanup(os.unlink, self.path)
        self.probed = {
            "ok": True, "duration": 6, "bytes": 100,
            "audio_codec": "pcm_s16le", "sample_rate": 44100,
            "problems": [], "warnings": [],
        }
        self.raw = _alt(6).tobytes()
        self.loud = (-14.0, -1.0)
        self.channels = 2
        for name, fn in [
            ("_load_probe", lambda: (lambda p, min_duration, max_duration:
                                     self.probed)),
            ("_decode_pcm", lambda p, ffmpeg, cap: (self.raw, None)),
            ("_parse_loudnorm", lambda p, ffmpeg: self.loud),
            ("_ffprobe_channels", lambda p, ff: self.channels),
        ]:
            p = patch.object(q, name, fn)
            p.start()
            self.addCleanup(p.stop)

    def run_qa(self, **kw):
        return q.inspect_song_audio(self.path, **kw)

    def test_normal_pass_keys_exact(self):
        r = self.run_qa()
        self.assertEqual(set(r), KEYS)
        self.assertEqual(r["status"], "PASS")
        self.assertIs(r["ok"], True)
        self.assertEqual(r["duration_seconds"], 6.0)

    def test_nan_inf_bool_duration_blocked(self):
        for kw in ({"min_duration": float("nan")},
                   {"max_duration": float("inf")},
                   {"min_duration": True},
                   {"min_duration": "5"},
                   {"max_duration": 99999}):
            r = self.run_qa(**kw)
            self.assertEqual(r["status"], "BLOCKED", kw)
            self.assertFalse(r["ok"])

    def test_warnings_problems_malformed_no_crash(self):
        self.probed = dict(self.probed, warnings=123)
        r = self.run_qa()
        self.assertEqual(r["status"], "QA_FAILED")
        self.assertIsInstance(r["warnings"], list)
        self.probed = dict(self.probed, warnings=[], problems="bad")
        r = self.run_qa()
        self.assertEqual(r["status"], "QA_FAILED")
        self.assertNotIn("b", r["problems"])

    def test_malformed_facts_sanitized(self):
        self.probed = dict(self.probed, duration="six", bytes=-5,
                           audio_codec=123, sample_rate="x")
        r = self.run_qa()
        self.assertEqual(r["status"], "QA_FAILED")
        self.assertIsNone(r["codec"])
        self.assertIsNone(r["sample_rate"])

    def test_duration_mismatch_and_bytes_mismatch(self):
        self.probed = dict(self.probed, duration=600)
        self.assertEqual(self.run_qa()["status"], "QA_FAILED")
        self.probed = dict(self.probed, duration=6, bytes=999)
        self.assertEqual(self.run_qa()["status"], "QA_FAILED")

    def test_true_peak_positive_fails_loudnorm_none_warns(self):
        self.loud = (0.0, 3.0)
        self.assertEqual(self.run_qa()["status"], "QA_FAILED")
        self.loud = (None, None)
        r = self.run_qa()
        self.assertEqual(r["status"], "PASS")
        self.assertTrue(any("loudness" in w for w in r["warnings"]))

    def test_channels_unknown_or_unsupported(self):
        for ch in (None, 6, 0):
            self.channels = ch
            self.assertEqual(self.run_qa()["status"], "QA_FAILED", ch)

    def test_leading_trailing_silence_pass_middle_fails(self):
        zero5 = array.array("h", [0] * 16000 * 5)
        for samp, exp in [
            (zero5 + _alt(6), "PASS"),
            (_alt(6) + zero5, "PASS"),
            (_alt(3) + zero5 + _alt(3), "QA_FAILED"),
        ]:
            self.raw = samp.tobytes()
            self.probed = dict(self.probed, duration=len(samp) / 16000)
            self.assertEqual(self.run_qa()["status"], exp)

    def test_silent_and_dc_fail(self):
        self.raw = array.array("h", [0] * 16000 * 6).tobytes()
        self.assertEqual(self.run_qa()["status"], "QA_FAILED")
        self.raw = array.array("h", [10000] * 16000 * 6).tobytes()
        r = self.run_qa()
        self.assertEqual(r["status"], "QA_FAILED")
        self.assertTrue(any("DC" in p for p in r["problems"]))

    def test_odd_pcm_and_ffmpeg_empty_and_missing(self):
        self.raw = b"\x01\x02\x03"
        self.assertEqual(self.run_qa()["status"], "BLOCKED")
        self.raw = _alt(6).tobytes()
        self.assertEqual(self.run_qa(ffmpeg="  ")["status"], "BLOCKED")
        r = q.inspect_song_audio(self.path + ".missing")
        self.assertEqual(r["status"], "BLOCKED")

    def test_run_capped_stdout_cap(self):
        rc, out, err, error = q._run_capped(
            [sys.executable, "-c", "print('x' * 100000)"],
            timeout=10, max_stdout=1000, max_stderr=1000)
        self.assertEqual(error, "stdout exceeded cap")
        self.assertLessEqual(len(out), 1001)

    def test_run_capped_timeout(self):
        rc, out, err, error = q._run_capped(
            [sys.executable, "-c", "import time; time.sleep(5)"],
            timeout=0.3, max_stdout=1000, max_stderr=1000)
        self.assertEqual(error, "timeout")

    def test_run_capped_stderr_flood_no_deadlock(self):
        rc, out, err, error = q._run_capped(
            [sys.executable, "-c",
             "import sys; sys.stderr.write('e' * 200000); print('ok')"],
            timeout=10, max_stdout=1000, max_stderr=500000)
        self.assertIsNone(error)
        self.assertIn(b"ok", out)


if __name__ == "__main__":
    unittest.main()

```

Agla gap: song_vocal_quality / song_lyric_alignment hardening, ya apply lane.
