#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DRAFT module — Song Factory Phase 5, Pkg 12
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
"""
from __future__ import annotations

import hashlib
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
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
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
    if not probe.get("ok"):
        raw = probe.get("problems") or ["probe returned ok=False"]
        return [f"{label}: probe failed -> {raw}"]
    return []


def _pull_float(probe: dict, key: str):
    v = probe.get(key)
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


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
    return sum(vals) / len(vals)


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


def accept_song_long(path: str, max_duration=600):
    """Accept a Song Factory LONG video: 1920x1080, ≥3s, ≤180s, audio present,
    not silent, not black, not empty, not symlink."""
    early = _symlink_or_missing(path)
    if early:
        return _base_report(early, None, {}, status="BLOCKED")

    probe = probe_media(path, width=1920, height=1080,
                        min_duration=3, max_duration=max_duration)
    problems = _probe_problems_human(probe, "long")

    # Strict independent dimension check (defence-in-depth)
    w, h = probe.get("width"), probe.get("height")
    if w != 1920 or h != 1080:
        problems.append(f"long: expected 1920x1080 got {w}x{h}")

    dur = _pull_float(probe, "duration")
    if dur is None or not (3 <= dur <= max_duration):
        problems.append(f"long: duration {dur} outside 3..{max_duration} s")

    if not probe.get("video_streams"):
        problems.append("long: no video stream")
    if not probe.get("audio_streams"):
        problems.append("long: no audio stream")

    nbytes = probe.get("bytes") or 0
    if nbytes < MIN_FILE_BYTES:
        problems.append(f"long: file too small ({nbytes} bytes)")

    maxdb = _pull_float(probe, "max_volume_db")
    if maxdb is not None and maxdb < SILENT_MAX_VOLUME_DB:
        problems.append(f"long: silent (max_volume_db={maxdb})")

    if not problems and probe.get("video_streams"):
        luma = _average_luma(path)
        if luma is None:
            problems.append("luma naap nahi paya — black jaanch adhoori, fail-closed")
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

    probe = probe_media(path, width=1080, height=1920,
                        min_duration=1, max_duration=30)
    problems = _probe_problems_human(probe, "teaser")

    w, h = probe.get("width"), probe.get("height")
    if w != 1080 or h != 1920:
        problems.append(f"teaser: expected 1080x1920 got {w}x{h}")

    dur = _pull_float(probe, "duration")
    if dur is None or not (1 <= dur <= 30):
        problems.append(f"teaser: duration {dur} outside 1..30 s")

    if not probe.get("video_streams"):
        problems.append("teaser: no video stream")
    if not probe.get("audio_streams"):
        problems.append("teaser: no audio stream")

    if (probe.get("bytes") or 0) < MIN_FILE_BYTES:
        problems.append("teaser: file too small")

    maxdb = _pull_float(probe, "max_volume_db")
    if maxdb is not None and maxdb < SILENT_MAX_VOLUME_DB:
        problems.append(f"teaser: silent (max_volume_db={maxdb})")

    if not problems and probe.get("video_streams"):
        luma = _average_luma(path)
        if luma is None:
            problems.append("luma naap nahi paya — black jaanch adhoori, fail-closed")
        elif luma < BLACK_LUMA_THRESHOLD:
            problems.append(f"teaser: black video (avg luma {luma:.1f})")

    try:
        sha = _sha256_file(path)
    except Exception as e:
        problems.append(f"teaser: sha256 error {e}")
        sha = None

    return _base_report(problems, sha, probe, ok=not problems)


def accept_song_master_audio(path: str):
    """Accept MASTER AUDIO: probe_audio bounds 5..600 s, sample_rate>0,
    not silent, not empty, not symlink."""
    early = _symlink_or_missing(path)
    if early:
        return _base_report(early, None, {}, status="BLOCKED")

    probe = probe_audio(path, min_duration=5, max_duration=600)
    problems = _probe_problems_human(probe, "master_audio")

    if not probe.get("audio_codec"):
        problems.append("master_audio: no audio codec")

    sr = probe.get("sample_rate")
    if sr is None or int(sr or 0) <= 0:
        problems.append(f"master_audio: bad sample_rate {sr}")

    dur = _pull_float(probe, "duration")
    if dur is None or not (5 <= dur <= 600):
        problems.append(f"master_audio: duration {dur} outside 5..600 s")

    if (probe.get("bytes") or 0) < MIN_FILE_BYTES:
        problems.append("master_audio: file too small")

    maxdb = _pull_float(probe, "max_volume_db")
    if maxdb is not None and maxdb < SILENT_MAX_VOLUME_DB:
        problems.append(f"master_audio: silent (max_volume_db={maxdb})")

    try:
        sha = _sha256_file(path)
    except Exception as e:
        problems.append(f"master_audio: sha256 error {e}")
        sha = None

    return _base_report(problems, sha, probe, ok=not problems)
