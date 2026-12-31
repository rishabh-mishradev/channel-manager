#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
HARDENED module — Song Factory Phase 5, Pkg 12
pipeline/song_media_acceptance.py

Strict, independent media acceptance built above media_probe.
No network, no heavy deps (stdlib + subprocess ffmpeg/ffprobe).

Report shape:
    {"ok": bool,
     "status": "ACCEPTED"|"QA_FAILED"|"BLOCKED",
     "problems": [str, ...],
     "sha256": "sha256-<64hex>"|None,
     "probe": <probe dict>}

Fail-closed rules applied:
  - symlink -> BLOCKED
  - missing/non-file or zero file -> BLOCKED/QA_FAILED
  - silent media (max_volume_db ≈ -inf) -> QA_FAILED
  - black frame sample (avg luma < threshold) -> QA_FAILED
  - probe problems are expanded into human-readable prefix strings
  - malformed probe fields (non-numeric, NaN, inf, wrong types) -> QA_FAILED
  - invalid max_duration -> BLOCKED (no probe call)
  - _sha256_file rejects symlinks and invalid chunk sizes

Note: The docstring for accept_song_long says ≤180s, but the default
C26 (24 Dec): ek hi seema 300s har gate par (ACE duration
seema wahi hai); 600/900 wale alag gate khatm.
"""
from __future__ import annotations

import hashlib
import math
import os
import subprocess
import sys
from pathlib import Path

_PKG_ROOT = Path(__file__).resolve().parent.parent
if str(_PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(_PKG_ROOT))

from media_probe import probe_media, probe_audio

# ----------------------------------------------------------------------------
# Tunables (draft guesses, safe defaults)
# ----------------------------------------------------------------------------
MIN_FILE_BYTES = 1024
SILENT_MAX_VOLUME_DB = -55.0              # max_volume_db at/below ⇒ silent
BLACK_LUMA_THRESHOLD = 20.0  # black YAVG=16 asal naapa; uncalibrated
LUMA_SAMPLE_FRAMES = 10
LUMA_FRAME_STEP = 30

SHA256_RE_PREFIX = "sha256-"


# ----------------------------------------------------------------------------
# small public helpers
# ----------------------------------------------------------------------------
def _sha256_file(path: str, chunk: int = 1 << 20) -> str:
    """sha256 of file contents, returned as sha256-<64hex>."""
    if not isinstance(path, str) or not path:
        raise ValueError("path must be a non-empty string")
    if os.path.islink(path):
        raise ValueError("symlink rejected")
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    if not isinstance(chunk, int) or isinstance(chunk, bool) or chunk <= 0:
        raise ValueError("chunk must be a positive integer")
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return SHA256_RE_PREFIX + h.hexdigest()


def _probe_problems_human(probe: dict, label: str) -> list[str]:
    """Turn opaque probe['problems'] into readable entries."""
    if not isinstance(probe, dict) or probe.get("ok") is not True:
        raw = probe.get("problems") if isinstance(probe, dict) else None
        if raw is None:
            raw = ["probe returned ok=False"]
        if not isinstance(raw, list):
            raw = [str(raw)]
        return [f"{label}: probe failed -> {raw}"]
    return []


def _strict_float(value, name: str):
    """
    Return (float, None) if value is a real finite number (int/float, not bool).
    Otherwise return (None, error_message).
    """
    if isinstance(value, bool):
        return None, f"{name} must be a real number, not bool"
    if isinstance(value, (int, float)):
        try:
            f = float(value)
        except (TypeError, ValueError):
            return None, f"{name} invalid: {value!r}"
        if not math.isfinite(f):
            return None, f"{name} must be finite"
        return f, None
    # Try conversion for strings? Spec says reject non-numeric, so we reject strings.
    return None, f"{name} must be a real number, got {type(value).__name__}"


def _pull_float(probe: dict, key: str):
    """Return float or None (invalid/missing). Used for duration only."""
    v = probe.get(key)
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(f):
        return None
    return f


def _symlink_or_missing(path: str) -> list[str]:
    if not isinstance(path, str) or not path:
        return ["path is empty/missing"]
    if os.path.islink(path):
        return ["symlink rejected"]
    if not os.path.exists(path):
        return ["file does not exist"]
    if not os.path.isfile(path):
        return ["not a regular file"]
    return []


def _validate_probe_shape(probe, label: str) -> list[str]:
    """Ensure probe is a dict; if not, return problem and replace with {}."""
    if not isinstance(probe, dict):
        return [f"{label}: probe returned non-dict type {type(probe).__name__}"]
    return []


def _validate_dimensions(probe, expected_w: int, expected_h: int, label: str) -> list[str]:
    problems = []
    w = probe.get("width")
    h = probe.get("height")
    if (not isinstance(w, int) or isinstance(w, bool) or w != expected_w) or \
       (not isinstance(h, int) or isinstance(h, bool) or h != expected_h):
        problems.append(f"{label}: expected {expected_w}x{expected_h}, got width={w!r} height={h!r}")
    return problems


def _validate_duration(probe, min_dur: float, max_dur: float, label: str) -> list[str]:
    problems = []
    dur = _pull_float(probe, "duration")
    if dur is None:
        problems.append(f"{label}: duration missing/invalid")
    elif not (min_dur <= dur <= max_dur):
        problems.append(f"{label}: duration {dur} outside {min_dur}..{max_dur} s")
    return problems


def _validate_bytes(probe, label: str) -> list[str]:
    problems = []
    nbytes = probe.get("bytes")
    if not isinstance(nbytes, int) or isinstance(nbytes, bool) or nbytes < 0:
        problems.append(f"{label}: bytes must be non-negative int, got {nbytes!r}")
    elif nbytes < MIN_FILE_BYTES:
        problems.append(f"{label}: file too small ({nbytes} bytes)")
    return problems


def _validate_volume(probe, label: str) -> list[str]:
    problems = []
    raw = probe.get("max_volume_db")
    if raw is None:
        problems.append(f"{label}: max_volume_db missing")
        return problems
    val, err = _strict_float(raw, f"{label} max_volume_db")
    if err is not None:
        problems.append(err)
    else:
        if val < SILENT_MAX_VOLUME_DB:
            problems.append(f"{label}: silent (max_volume_db={val})")
    return problems


def _validate_streams(probe, label: str) -> list[str]:
    problems = []
    vs = probe.get("video_streams")
    as_ = probe.get("audio_streams")
    if not isinstance(vs, int) or isinstance(vs, bool) or vs < 1:
        problems.append(f"{label}: video_streams must be int >=1, got {vs!r}")
    if not isinstance(as_, int) or isinstance(as_, bool) or as_ < 1:
        problems.append(f"{label}: audio_streams must be int >=1, got {as_!r}")
    return problems


def _validate_sample_rate(probe, label: str) -> list[str]:
    problems = []
    sr = probe.get("sample_rate")
    if not isinstance(sr, int) or isinstance(sr, bool) or sr <= 0:
        problems.append(f"{label}: sample_rate must be positive int, got {sr!r}")
    return problems


def _validate_max_duration(max_duration) -> list[str]:
    """Validate max_duration parameter. Returns list of problems (empty if valid)."""
    if isinstance(max_duration, bool):
        return ["max_duration must be a real number, not bool"]
    if not isinstance(max_duration, (int, float)):
        return [f"max_duration must be a real number, got {type(max_duration).__name__}"]
    if not math.isfinite(max_duration):
        return ["max_duration must be finite"]
    if max_duration <= 0:
        return ["max_duration must be positive"]
    if max_duration > 600.5:
        return ["max_duration must be <= 600.5 (ACE 10 min seema + container chhoot)"]
    return []


# ----------------------------------------------------------------------------
# black / luma sample (subprocess ffmpeg signalstats)
# ----------------------------------------------------------------------------
def _average_luma(path: str, samples: int = LUMA_SAMPLE_FRAMES,
                  step: int = LUMA_FRAME_STEP):
    """
    Sample avg luma across file using signalstats metadata print.
    Returns float average, or None if not obtainable.
    Offline only.  NOT VERIFIED on every ffmpeg flavour.
    """
    filt = (
        f"select='mod(n\\,{step})',"
        "signalstats,metadata=print:key=lavfi.signalstats.YAVG"
    )
    cmd = [
        "ffmpeg", "-hide_banner", "-v", "info",  # metadata=print info par aata hai, error par band
        "-i", path,
        "-vf", filt,
        "-frames:v", str(samples),
        "-an", "-f", "null", "-",
    ]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except Exception:
        return None
    vals: list[float] = []
    for line in p.stderr.splitlines():
        if "lavfi.signalstats.YAVG=" not in line:
            continue
        try:
            vals.append(float(line.rsplit("=", 1)[1].strip()))
        except (ValueError, IndexError):
            continue
    if not vals:
        return None
    avg = sum(vals) / len(vals)
    if not isinstance(avg, (int, float)) or isinstance(avg, bool) or not math.isfinite(avg):
        return None
    return avg


# ----------------------------------------------------------------------------
# acceptance implementations
# ----------------------------------------------------------------------------
def _base_report(problems, sha, probe, status=None, ok=False):
    if not status:
        status = "BLOCKED" if not ok and not probe.get("ok", True) else \
                 ("ACCEPTED" if ok else "QA_FAILED")
    return {
        "ok": bool(ok),
        "status": status,
        "problems": list(problems),
        "sha256": sha,
        "probe": probe,
    }


def accept_song_long(path: str, max_duration=300.5):
    """Accept a Song Factory LONG video: 1920x1080, ≥3s, ≤max_duration, audio present,
    not silent, not black, not empty, not symlink."""
    early = _symlink_or_missing(path)
    if early:
        return _base_report(early, None, {}, status="BLOCKED")

    # Validate max_duration before any probe call
    md_problems = _validate_max_duration(max_duration)
    if md_problems:
        return _base_report(md_problems, None, {}, status="BLOCKED")

    probe = probe_media(path, width=1920, height=1080,
                        min_duration=3, max_duration=max_duration)
    problems = _probe_problems_human(probe, "long")
    problems += _validate_probe_shape(probe, "long")
    if not isinstance(probe, dict):
        probe = {}

    # Strict independent dimension check (defence-in-depth)
    problems += _validate_dimensions(probe, 1920, 1080, "long")

    problems += _validate_duration(probe, 3, max_duration, "long")
    problems += _validate_streams(probe, "long")
    problems += _validate_bytes(probe, "long")
    problems += _validate_volume(probe, "long")

    if not problems and probe.get("video_streams"):
        luma = _average_luma(path)
        if luma is None:
            problems.append("luma naap nahi paya — black jaanch adhoori, fail-closed")
        elif not isinstance(luma, (int, float)) or isinstance(luma, bool):
            problems.append("long: luma must be numeric")
        elif not math.isfinite(luma):
            problems.append("long: luma must be finite")
        elif luma < BLACK_LUMA_THRESHOLD:
            problems.append(f"long: black video (avg luma {luma:.1f})")

    try:
        sha = _sha256_file(path)
    except Exception as e:
        problems.append(f"long: sha256 error {e}")
        sha = None

    return _base_report(problems, sha, probe, ok=not problems)


def accept_song_teaser(path: str):
    """Accept TEASER video: 1080x1920 (9:16), ≤30 s, audio present,
    not silent/black/empty/symlink."""
    early = _symlink_or_missing(path)
    if early:
        return _base_report(early, None, {}, status="BLOCKED")

    # Guarantee2-B: EK kasauti — render/derivative container
    # rounding par 30.5 tak qabool karte the, acceptance 30.0 par
    # wahi sahi teaser gira deta tha. Content -t 30 par rukta hai.
    probe = probe_media(path, width=1080, height=1920,
                        min_duration=1, max_duration=30.5)
    problems = _probe_problems_human(probe, "teaser")
    problems += _validate_probe_shape(probe, "teaser")
    if not isinstance(probe, dict):
        probe = {}

    problems += _validate_dimensions(probe, 1080, 1920, "teaser")
    problems += _validate_duration(probe, 1, 30.5, "teaser")
    problems += _validate_streams(probe, "teaser")
    problems += _validate_bytes(probe, "teaser")
    problems += _validate_volume(probe, "teaser")

    if not problems and probe.get("video_streams"):
        luma = _average_luma(path)
        if luma is None:
            problems.append("luma naap nahi paya — black jaanch adhoori, fail-closed")
        elif not isinstance(luma, (int, float)) or isinstance(luma, bool):
            problems.append("teaser: luma must be numeric")
        elif not math.isfinite(luma):
            problems.append("teaser: luma must be finite")
        elif luma < BLACK_LUMA_THRESHOLD:
            problems.append(f"teaser: black video (avg luma {luma:.1f})")

    try:
        sha = _sha256_file(path)
    except Exception as e:
        problems.append(f"teaser: sha256 error {e}")
        sha = None

    return _base_report(problems, sha, probe, ok=not problems)


def accept_song_master_audio(path: str):
    """Accept MASTER AUDIO: probe_audio bounds 5..300 s, sample_rate>0,
    not silent, not empty, not symlink."""
    early = _symlink_or_missing(path)
    if early:
        return _base_report(early, None, {}, status="BLOCKED")

    probe = probe_audio(path, min_duration=5, max_duration=600)
    problems = _probe_problems_human(probe, "master_audio")
    problems += _validate_probe_shape(probe, "master_audio")
    if not isinstance(probe, dict):
        probe = {}

    if not probe.get("audio_codec"):
        problems.append("master_audio: no audio codec")

    problems += _validate_sample_rate(probe, "master_audio")
    problems += _validate_duration(probe, 5, 300, "master_audio")
    problems += _validate_bytes(probe, "master_audio")
    problems += _validate_volume(probe, "master_audio")

    try:
        sha = _sha256_file(path)
    except Exception as e:
        problems.append(f"master_audio: sha256 error {e}")
        sha = None

    return _base_report(problems, sha, probe, ok=not problems)
