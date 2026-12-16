# Mercury draft — song_media_acceptance hardening (15 Dec 2026)

**Status: DRAFT, asal pipeline apply NAHI. Posting taale band.**

## Gap (probe se sabit, asal code)
Final song acceptance gate fail-open tha:
- `max_volume_db` None/NaN/"loud" -> **ACCEPTED** (awaaz naap hi na ho toh silent-unknown gaana pass) — long/teaser/master teeno.
- luma NaN -> ACCEPTED (black jaanch bypass).
- `max_duration="600"`/None -> TypeError crash; `max_duration=inf` + duration inf -> ACCEPTED; bool bound.
- probe `bytes="99999"` crash; master `sample_rate="abc"`/NaN crash; width 1920.0 pass.
- `_sha256_file` symlink/chunk validation nahi (song_asset_linkage bhi import karta hai).

## Mercury rounds (low, ek-ek call)
- Round 1: 13,930 token. Apne 48 test mein 4 FAIL — luma NaN/inf phir bhi ACCEPTED, dims message substring badla.
- Corrected round: 17,743 token. 48/48 PASS. Muse extra probe: luma str crash, max_duration=100000, streams="1", probe ok="yes" — chaar hole bache.
- Corrected round 2: 19,044 token. **56/56 PASS.**

## Muse jaanch
- Extra probe: happy ACCEPTED; luma str/bool, streams str, ok="yes", maxdb None sab QA_FAILED; max_duration>600 BLOCKED; network-zero guard.
- Bulk3 overlay (asal ffmpeg fixtures, /tmp copy): **14/14 PASS**.
- Behaviour badlav owner ko batana: max_duration cap 600 (caller default hi use karta hai); maxdb bilkul -55.0 ab bhi pass (threshold `< -55`), docstring "at/below" se takraav — owner faisla. Long docstring ≤180s vs default 600 takraav bhi owner faisla, default nahi badla.
- Real media/threshold calibration NOT VERIFIED.

## Apply-ready
Haan draft ke roop mein: module splice + test file `pipeline/tests/test_song_media_acceptance_hardening_15dec.py` + poori suite. Apply abhi nahi kiya.

## Module (poora)
```python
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
max_duration=600 is preserved per caller usage. This conflict is an owner
decision to be resolved separately.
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
    if max_duration > 600:
        return ["max_duration must be <= 600"]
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


def accept_song_long(path: str, max_duration=600):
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

    probe = probe_media(path, width=1080, height=1920,
                        min_duration=1, max_duration=30)
    problems = _probe_problems_human(probe, "teaser")
    problems += _validate_probe_shape(probe, "teaser")
    if not isinstance(probe, dict):
        probe = {}

    problems += _validate_dimensions(probe, 1080, 1920, "teaser")
    problems += _validate_duration(probe, 1, 30, "teaser")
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
    """Accept MASTER AUDIO: probe_audio bounds 5..600 s, sample_rate>0,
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
    problems += _validate_duration(probe, 5, 600, "master_audio")
    problems += _validate_bytes(probe, "master_audio")
    problems += _validate_volume(probe, "master_audio")

    try:
        sha = _sha256_file(path)
    except Exception as e:
        problems.append(f"master_audio: sha256 error {e}")
        sha = None

    return _base_report(problems, sha, probe, ok=not problems)
```

## Test file (poori)
```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests for hardened pipeline/song_media_acceptance.py
Run as plain script: python test_song_media_acceptance_hardening_15dec.py
Uses stdlib unittest, no pytest.
"""

import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

# Insert pipeline dir into sys.path for import
PIPELINE_DIR = Path(__file__).resolve().parent.parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

import song_media_acceptance as sma


class BaseAcceptanceTest(unittest.TestCase):
    """Common helpers for all tests."""

    def setUp(self):
        # Create a temp file with some content
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmpdir.name)
        self.file_path = self.tmp_path / "test.mp4"
        self.file_path.write_bytes(b"x" * 2048)  # > MIN_FILE_BYTES

    def tearDown(self):
        self.tmpdir.cleanup()

    def _make_probe(self, **kwargs):
        """Return a valid probe dict with overrides."""
        probe = {
            "ok": True,
            "width": 1920,
            "height": 1080,
            "duration": 10.0,
            "video_streams": 1,
            "audio_streams": 1,
            "bytes": 2048,
            "max_volume_db": -20.0,
            "sample_rate": 44100,
            "audio_codec": "aac",
            "problems": [],
        }
        probe.update(kwargs)
        return probe

    def _patch_probe_media(self, fake_probe):
        """Monkeypatch probe_media in module namespace."""
        original = sma.probe_media
        sma.probe_media = lambda *args, **kwargs: fake_probe
        self.addCleanup(setattr, sma, "probe_media", original)

    def _patch_probe_audio(self, fake_probe):
        original = sma.probe_audio
        sma.probe_audio = lambda *args, **kwargs: fake_probe
        self.addCleanup(setattr, sma, "probe_audio", original)

    def _patch_average_luma(self, value):
        original = sma._average_luma
        sma._average_luma = lambda *args, **kwargs: value
        self.addCleanup(setattr, sma, "_average_luma", original)


# ----------------------------------------------------------------------------
# Happy path tests
# ----------------------------------------------------------------------------
class TestHappyPaths(BaseAcceptanceTest):
    def test_long_accepted(self):
        probe = self._make_probe()
        self._patch_probe_media(probe)
        self._patch_average_luma(50.0)
        result = sma.accept_song_long(str(self.file_path))
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "ACCEPTED")
        self.assertEqual(result["problems"], [])
        self.assertTrue(result["sha256"].startswith("sha256-"))

    def test_teaser_accepted(self):
        probe = self._make_probe(width=1080, height=1920, duration=15.0)
        self._patch_probe_media(probe)
        self._patch_average_luma(50.0)
        result = sma.accept_song_teaser(str(self.file_path))
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "ACCEPTED")
        self.assertEqual(result["problems"], [])

    def test_master_accepted(self):
        probe = self._make_probe(audio_codec="aac", sample_rate=44100, duration=100.0)
        self._patch_probe_audio(probe)
        result = sma.accept_song_master_audio(str(self.file_path))
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "ACCEPTED")
        self.assertEqual(result["problems"], [])


# ----------------------------------------------------------------------------
# max_volume_db fail-closed tests
# ----------------------------------------------------------------------------
class TestVolumeFailClosed(BaseAcceptanceTest):
    def test_volume_none_rejected(self):
        probe = self._make_probe(max_volume_db=None)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "QA_FAILED")
        self.assertTrue(any("max_volume_db" in p for p in result["problems"]))

    def test_volume_nan_rejected(self):
        probe = self._make_probe(max_volume_db=float("nan"))
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("max_volume_db" in p for p in result["problems"]))

    def test_volume_string_rejected(self):
        probe = self._make_probe(max_volume_db="loud")
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("max_volume_db" in p for p in result["problems"]))

    def test_volume_bool_rejected(self):
        probe = self._make_probe(max_volume_db=True)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("max_volume_db" in p for p in result["problems"]))

    def test_volume_silent_rejected(self):
        probe = self._make_probe(max_volume_db=-60.0)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("silent" in p for p in result["problems"]))

    def test_volume_valid_not_silent_accepted(self):
        probe = self._make_probe(max_volume_db=-20.0)
        self._patch_probe_media(probe)
        self._patch_average_luma(50.0)
        result = sma.accept_song_long(str(self.file_path))
        self.assertTrue(result["ok"])


# ----------------------------------------------------------------------------
# Luma fail-closed tests
# ----------------------------------------------------------------------------
class TestLumaFailClosed(BaseAcceptanceTest):
    def test_luma_nan_rejected(self):
        probe = self._make_probe()
        self._patch_probe_media(probe)
        self._patch_average_luma(float("nan"))
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("luma" in p.lower() for p in result["problems"]))

    def test_luma_inf_rejected(self):
        probe = self._make_probe()
        self._patch_probe_media(probe)
        self._patch_average_luma(float("inf"))
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("luma" in p.lower() for p in result["problems"]))

    def test_luma_none_rejected(self):
        probe = self._make_probe()
        self._patch_probe_media(probe)
        self._patch_average_luma(None)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("luma" in p.lower() for p in result["problems"]))

    def test_luma_black_rejected(self):
        probe = self._make_probe()
        self._patch_probe_media(probe)
        self._patch_average_luma(10.0)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("black" in p for p in result["problems"]))

    def test_luma_string_rejected(self):
        probe = self._make_probe()
        self._patch_probe_media(probe)
        self._patch_average_luma("bright")
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("luma" in p.lower() for p in result["problems"]))

    def test_luma_bool_rejected(self):
        probe = self._make_probe()
        self._patch_probe_media(probe)
        self._patch_average_luma(True)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("luma" in p.lower() for p in result["problems"]))


# ----------------------------------------------------------------------------
# max_duration validation tests
# ----------------------------------------------------------------------------
class TestMaxDurationValidation(BaseAcceptanceTest):
    def test_invalid_string_blocked(self):
        # Should not call probe_media
        def boom(*args, **kwargs):
            raise AssertionError("probe_media should not be called")
        original = sma.probe_media
        sma.probe_media = boom
        self.addCleanup(setattr, sma, "probe_media", original)
        result = sma.accept_song_long(str(self.file_path), max_duration="600")
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["ok"])
        self.assertTrue(any("max_duration" in p for p in result["problems"]))

    def test_none_blocked(self):
        result = sma.accept_song_long(str(self.file_path), max_duration=None)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("max_duration" in p for p in result["problems"]))

    def test_inf_blocked(self):
        result = sma.accept_song_long(str(self.file_path), max_duration=float("inf"))
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("max_duration" in p for p in result["problems"]))

    def test_bool_blocked(self):
        result = sma.accept_song_long(str(self.file_path), max_duration=True)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("max_duration" in p for p in result["problems"]))

    def test_zero_blocked(self):
        result = sma.accept_song_long(str(self.file_path), max_duration=0)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("max_duration" in p for p in result["problems"]))

    def test_above_600_blocked(self):
        result = sma.accept_song_long(str(self.file_path), max_duration=100000)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["ok"])
        self.assertTrue(any("max_duration" in p for p in result["problems"]))

    def test_valid_finite_accepted(self):
        probe = self._make_probe(duration=10.0)
        self._patch_probe_media(probe)
        self._patch_average_luma(50.0)
        result = sma.accept_song_long(str(self.file_path), max_duration=600)
        self.assertTrue(result["ok"])

    def test_duration_inf_rejected(self):
        probe = self._make_probe(duration=float("inf"))
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("duration" in p for p in result["problems"]))


# ----------------------------------------------------------------------------
# Malformed probe fields tests
# ----------------------------------------------------------------------------
class TestMalformedProbeFields(BaseAcceptanceTest):
    def test_bytes_string_no_crash(self):
        probe = self._make_probe(bytes="99999")
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("bytes" in p for p in result["problems"]))

    def test_bytes_float_rejected(self):
        probe = self._make_probe(bytes=2048.0)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("bytes" in p for p in result["problems"]))

    def test_bytes_bool_rejected(self):
        probe = self._make_probe(bytes=True)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("bytes" in p for p in result["problems"]))

    def test_sample_rate_string_rejected_master(self):
        probe = self._make_probe(sample_rate="abc")
        self._patch_probe_audio(probe)
        result = sma.accept_song_master_audio(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("sample_rate" in p for p in result["problems"]))

    def test_sample_rate_nan_rejected_master(self):
        probe = self._make_probe(sample_rate=float("nan"))
        self._patch_probe_audio(probe)
        result = sma.accept_song_master_audio(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("sample_rate" in p for p in result["problems"]))

    def test_sample_rate_bool_rejected_master(self):
        probe = self._make_probe(sample_rate=True)
        self._patch_probe_audio(probe)
        result = sma.accept_song_master_audio(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("sample_rate" in p for p in result["problems"]))

    def test_width_float_rejected(self):
        probe = self._make_probe(width=1920.0)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("width" in p for p in result["problems"]))

    def test_height_float_rejected(self):
        probe = self._make_probe(height=1080.0)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("height" in p for p in result["problems"]))

    def test_duration_nan_rejected(self):
        probe = self._make_probe(duration=float("nan"))
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("duration" in p for p in result["problems"]))

    def test_video_streams_string_rejected(self):
        probe = self._make_probe(video_streams="1")
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("video_streams" in p for p in result["problems"]))

    def test_audio_streams_string_rejected(self):
        probe = self._make_probe(audio_streams="1")
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("audio_streams" in p for p in result["problems"]))

    def test_video_streams_bool_rejected(self):
        probe = self._make_probe(video_streams=True)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("video_streams" in p for p in result["problems"]))

    def test_audio_streams_bool_rejected(self):
        probe = self._make_probe(audio_streams=True)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("audio_streams" in p for p in result["problems"]))


# ----------------------------------------------------------------------------
# Probe non-dict tests
# ----------------------------------------------------------------------------
class TestProbeNonDict(BaseAcceptanceTest):
    def test_probe_none_no_crash(self):
        self._patch_probe_media(None)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "QA_FAILED")
        self.assertTrue(any("non-dict" in p for p in result["problems"]))

    def test_probe_list_no_crash(self):
        self._patch_probe_media([1, 2])
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("non-dict" in p for p in result["problems"]))

    def test_probe_string_no_crash(self):
        self._patch_probe_media("bad")
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("non-dict" in p for p in result["problems"]))


# ----------------------------------------------------------------------------
# Probe problems list handling
# ----------------------------------------------------------------------------
class TestProbeProblemsList(BaseAcceptanceTest):
    def test_problems_non_list(self):
        probe = self._make_probe(ok=False, problems="some error")
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        # Should have a string problem, not crash
        self.assertTrue(all(isinstance(p, str) for p in result["problems"]))

    def test_problems_none(self):
        probe = self._make_probe(ok=False, problems=None)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(all(isinstance(p, str) for p in result["problems"]))

    def test_problems_list_strings(self):
        probe = self._make_probe(ok=False, problems=["err1", "err2"])
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(all(isinstance(p, str) for p in result["problems"]))

    def test_ok_string_fails(self):
        probe = self._make_probe(ok="yes")
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("probe failed" in p for p in result["problems"]))


# ----------------------------------------------------------------------------
# _sha256_file tests
# ----------------------------------------------------------------------------
class TestSha256File(BaseAcceptanceTest):
    def test_invalid_chunk_zero(self):
        with self.assertRaises(ValueError):
            sma._sha256_file(str(self.file_path), chunk=0)

    def test_invalid_chunk_negative(self):
        with self.assertRaises(ValueError):
            sma._sha256_file(str(self.file_path), chunk=-1)

    def test_invalid_chunk_string(self):
        with self.assertRaises(ValueError):
            sma._sha256_file(str(self.file_path), chunk="abc")

    def test_invalid_chunk_bool(self):
        with self.assertRaises(ValueError):
            sma._sha256_file(str(self.file_path), chunk=True)

    def test_symlink_rejected(self):
        link_path = self.tmp_path / "link.mp4"
        os.symlink(self.file_path, link_path)
        with self.assertRaises(ValueError):
            sma._sha256_file(str(link_path))

    def test_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            sma._sha256_file(str(self.tmp_path / "nope.mp4"))

    def test_valid_chunk(self):
        result = sma._sha256_file(str(self.file_path), chunk=1024)
        self.assertTrue(result.startswith("sha256-"))


# ----------------------------------------------------------------------------
# Missing / symlink / wrong dimensions / black tests
# ----------------------------------------------------------------------------
class TestStructuralFailures(BaseAcceptanceTest):
    def test_missing_file_blocked(self):
        result = sma.accept_song_long(str(self.tmp_path / "missing.mp4"))
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["ok"])
        self.assertTrue(any("does not exist" in p for p in result["problems"]))

    def test_symlink_blocked(self):
        link_path = self.tmp_path / "link.mp4"
        os.symlink(self.file_path, link_path)
        result = sma.accept_song_long(str(link_path))
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["ok"])
        self.assertTrue(any("symlink" in p for p in result["problems"]))

    def test_wrong_dimensions_long(self):
        probe = self._make_probe(width=1280, height=720)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("expected 1920x1080" in p for p in result["problems"]))

    def test_wrong_dimensions_teaser(self):
        probe = self._make_probe(width=1920, height=1080)
        self._patch_probe_media(probe)
        result = sma.accept_song_teaser(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("expected 1080x1920" in p for p in result["problems"]))

    def test_black_video(self):
        probe = self._make_probe()
        self._patch_probe_media(probe)
        self._patch_average_luma(5.0)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("black" in p for p in result["problems"]))

    def test_silent_audio(self):
        probe = self._make_probe(max_volume_db=-80.0)
        self._patch_probe_media(probe)
        result = sma.accept_song_long(str(self.file_path))
        self.assertFalse(result["ok"])
        self.assertTrue(any("silent" in p for p in result["problems"]))


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    if result.wasSuccessful():
        print(f"\nPASS count: {result.testsRun}")
        sys.exit(0)
    else:
        print(f"\nFAILURES: {len(result.failures)} ERRORS: {len(result.errors)}")
        sys.exit(1)
```
