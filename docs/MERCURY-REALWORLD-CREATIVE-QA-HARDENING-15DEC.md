# Mercury draft — realworld_creative_qa output-proof hardening (15 Dec 2026)

Status: DRAFT ONLY, asal pipeline apply NAHI kiya. Naye cycle ka 1st unapplied draft
(batch19 ke 10 apply ho chuke). 10 draft ya repeat gap par apply lane chalegi.

## Gap (Muse probe se sabit, repeat nahi)
`pipeline/realworld_creative_qa.py` creative output-proof QA hai, par:
- hook_package NaN/inf duration par bhi OWNER_ANALYTICS/COMPETITOR evidence label
  deta tha bina koi evidence diye, fixed score, clickbait "You Won't Believe".
- thumbnail_manifest 3 identical "Guaranteed shocking" variant, NaN contrast,
  safe_zone="yes" par status PASS, errors=[], saare 1x1 dummy,
  dimensions_match_spec=False, misleading_claim=True, rendering_verified=False.
- retention_qa segment -100..9999 (duration 10), bina QA metadata:
  predicted_risk=0.0 perfect score zero evidence par; NaN/inf segment aur
  dead_air="false" string accepted.
- bgm_variation_report NaN similarity par PASS; single run par PASS +
  same_seed_reproducible=True; sirf pehle 2 seed compare; voice/clipping
  metadata missing default pass.
- write_outputs secret verbatim, NaN invalid JSON, manifest crash partial write,
  symlink out_dir, overwrite.

## Mercury rounds
Low, max 65536, ek-ek call. R1 50,288 token (overlay naya test 61/62, test mein
json import chooka; duplicate variant raise karta tha). Corrected R2 50,951 token.
Kul 101,239 token.

## Jaanch (offline /tmp overlay, asal code untouched)
- Naya test 63/63 PASS.
- Muse probe dobara: hook NaN reject + honest CREATIVE_HYPOTHESIS label;
  thumbnail misleading/NaN/safe='yes' FAIL, duplicate variant FAIL report
  (raise nahi); BGM NaN FAIL, single FAIL, valid 3 seed x2 run PASS;
  retention no-evidence NOT_VERIFIED.
- Maujooda test_realworld_creative_qa_15dec overlay par 19/23 PASS;
  4 FAIL jaan-bujh kar gate sakht hone se (dummy thumbnail PASS->FAIL x2,
  BGM missing voice/clipping metadata PASS->FAIL x2) — apply lane ye 4 test
  update kare, gate dheela na kare.

## Behaviour owner ko batana hai (apply par)
- Dummy/unverified thumbnail manifest ab kabhi PASS nahi hoga jab tak asal
  rendering + sahi dimensions na aayein; misleading title FAIL.
- Hook evidence label bina asal analytics/competitor evidence ke
  CREATIVE_HYPOTHESIS rahega, score heuristic likha aayega.
- Retention bina QA evidence ke NOT_VERIFIED, perfect 0.0 risk nahi milega.
- BGM ek run ya missing license/voice/clipping metadata par PASS nahi.
- write_outputs secret redact, NaN reject, purani file overwrite nahi.

## NOT VERIFIED
Asal thumbnail rendering, platform dimension spec, asal audio/BGM similarity,
retention asal analytics, hook quality — sab baaki. Kuch post/push/deploy/
network/secrets/migration nahi, posting taale band.

---

## Summary of changes

1. **test file**: added missing `import json` (fixes `test_summary_status_allowlist` ERROR).
2. **thumbnail_manifest duplicate variants**: no longer raises `ValueError`; instead records `"variants[i] duplicates another variant's title+channel"` errors, sets status `FAIL`, and continues (no crash, no misleading PASS files).
3. **thumbnail_manifest duplicate SHA**: added post-generation check that detects identical `sha256` across manifest entries and reports `"Duplicate sha256 for <file>"` for each duplicate (restores wording expected by `test_duplicate_sha_fails`).
4. All other hardening gates kept unchanged (dummy thumbnail PASS→FAIL, BGM missing voice/clipping metadata PASS→FAIL remain intentional).

===FILE: pipeline/realworld_creative_qa.py===
```python
"""
realworld_creative_qa.py

Hardened draft module for WP-5: Thumbnail/hook/retention QA (Section 8).
Implements hook_package, thumbnail_manifest, retention_qa, bgm_variation_report,
and write_outputs with fail-closed validation and injected test hooks.

All functions are self-contained; only stdlib imports are used.
External functions from existing pipeline modules are imported but can be
overridden via parameters for offline testing.

Hardening applied (15 Dec 2026):
- hook_package: rejects NaN/inf/absurd duration, control/bidi chars, secret-like
  title/channel; no clickbait phrase generation; honest evidence labels;
  promise_verified=False and score_basis="heuristic_not_measured" added.
- thumbnail_manifest: fail-closed gate. Status is FAIL unless rendering is
  verified, dimensions match spec, no misleading claims, contrast is finite and
  in sane range, safe-zone returns exactly True, and variants are unique.
  All variants validated before any file I/O; symlink out_dir refused;
  existing files never overwritten; injected fn exceptions -> FAIL entries.
  Duplicate variants produce FAIL report (errors mention duplicate), no crash.
  Duplicate sha256 across generated files also reported as FAIL.
- retention_qa: finite segment times, 0<=start<end<=duration, sorted
  non-overlapping; metadata values must be bool if present; no-evidence yields
  verdict="NOT_VERIFIED" and predicted_risk=None; gaps reported.
- bgm_variation_report: similarity must be finite in [0,1]; ALL seed pairs
  compared; single-seed/single-run cannot PASS; missing metadata -> FAIL;
  audio_path must be regular non-symlink file; hash_fn result validated;
  injected fn exceptions -> FAIL report.
- write_outputs: pre-validates dicts; rejects NaN/inf; redacts secrets;
  refuses symlink out_dir; exclusive create (no overwrite); summary status
  allowlist.

NOT VERIFIED:
- Actual rendering via thumbnail_engine.render_thumbnail is not exercised here;
  thumbnails are 1x1 dummy PNGs (manifest rendering_verified=False,
  dimensions_match_spec=False) and must not be treated as real covers.
- Platform dimension specs are placeholders; real specs must be verified.
- Listening quality checks (voice intelligibility, clipping) are simulated
  from provided metadata, not from actual audio analysis.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import math
import os
import re
import stat
import struct
import sys
import tempfile
import zlib
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

# ----------------------------------------------------------------------
# Constants
# ----------------------------------------------------------------------

PLATFORM_SPECS = {
    "vertical_9x16": {
        "source": "YouTube Shorts / TikTok / Reels",
        "checked_date": "NOT_VERIFIED",
        "width": 1080,
        "height": 1920,
    },
    "horizontal_song": {
        "source": "YouTube / Spotify Canvas",
        "checked_date": "NOT_VERIFIED",
        "width": 1920,
        "height": 1080,
    },
}

MIN_CONTRAST_RATIO = 4.5
BGM_SIMILARITY_THRESHOLD = 0.80
DEFAULT_OUTPUT_DIR = Path("output/realworld-bulk-1/creative-qa")

MAX_TITLE_LENGTH = 200
MAX_CHANNEL_LENGTH = 100
MAX_DURATION_SECONDS = 86400  # 24h

_CONTRAST_MIN = 1.0
_CONTRAST_MAX = 21.0

_CLICKBAIT_PHRASES = [
    "you won't believe",
    "guaranteed",
    "shocking",
    "best ever",
    "unbelievable",
    "insane",
    "crazy",
    "mind blowing",
]

_SECRET_KEY_PATTERN = re.compile(
    r"(api[_-]?key|secret|password|token|authorization|auth)", re.I
)

_SECRET_VALUE_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),          # OpenAI-style
    re.compile(r"api[_-]?key\s*[=:]\s*\S+", re.I),
    re.compile(r"AKIA[0-9A-Z]{16}"),                # AWS access key
    re.compile(r"ghp_[A-Za-z0-9]{36,}"),            # GitHub PAT
    re.compile(r"[A-Za-z0-9]{40,}"),                # very long alphanumeric
]

_BIDI_CHARS = {
    0x200E, 0x200F,  # LRM, RLM
    0x202A, 0x202B, 0x202C, 0x202D, 0x202E,  # LRE, RLE, PDF, LRO, RLO
    0x2066, 0x2067, 0x2068, 0x2069,  # LRI, RLI, FSI, PDI
}

# Representative title boxes inside the real safe zones (safe_zones.py).
_TITLE_BOX = {"9x16": (60, 280, 760, 160), "thumb": (40, 120, 760, 480)}


# ----------------------------------------------------------------------
# Helper functions (internal)
# ----------------------------------------------------------------------

def _utc_now_iso() -> str:
    """Return current UTC time in ISO format."""
    return datetime.now(timezone.utc).isoformat()


def _sha256_file(path: Path) -> str:
    """Compute SHA-256 of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def _png_dimensions(path: Path) -> Tuple[int, int]:
    """
    Read width and height from a PNG file's IHDR chunk.
    Validates IHDR length (must be 13), CRC, and positive dimensions.
    Raises ValueError if the file is not a valid PNG.
    """
    with open(path, "rb") as f:
        header = f.read(8)
        if header != b"\x89PNG\r\n\x1a\n":
            raise ValueError("Not a PNG file")

        length_bytes = f.read(4)
        if len(length_bytes) != 4:
            raise ValueError("Truncated PNG: missing IHDR length")
        length = struct.unpack(">I", length_bytes)[0]
        if length != 13:
            raise ValueError(f"Invalid IHDR length: {length} (expected 13)")

        chunk_type = f.read(4)
        if chunk_type != b"IHDR":
            raise ValueError("Missing IHDR chunk")

        data = f.read(13)
        if len(data) != 13:
            raise ValueError("Truncated PNG: incomplete IHDR data")

        crc_bytes = f.read(4)
        if len(crc_bytes) != 4:
            raise ValueError("Truncated PNG: missing IHDR CRC")

        expected_crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
        actual_crc = struct.unpack(">I", crc_bytes)[0]
        if actual_crc != expected_crc:
            raise ValueError(
                f"IHDR CRC mismatch: got {actual_crc:#x}, expected {expected_crc:#x}"
            )

        width, height = struct.unpack(">II", data[:8])
        if width <= 0 or height <= 0:
            raise ValueError(f"Invalid PNG dimensions: {width}x{height}")

    return width, height


def _is_finite_number(x: Any) -> bool:
    """True if x is an int or float (not bool) and finite."""
    return (
        not isinstance(x, bool)
        and isinstance(x, (int, float))
        and math.isfinite(float(x))
    )


def _has_control_chars(s: str) -> bool:
    """True if s contains ASCII control characters."""
    return any(ord(c) < 32 or ord(c) == 127 for c in s)


def _has_bidi_chars(s: str) -> bool:
    """True if s contains Unicode bidi control characters."""
    return any(ord(c) in _BIDI_CHARS for c in s)


def _looks_like_secret(s: str) -> bool:
    """True if s looks like a secret/credential."""
    return any(pattern.search(s) for pattern in _SECRET_VALUE_PATTERNS)


def _strip_clickbait(text: str) -> str:
    """Remove clickbait phrases from text (case-insensitive)."""
    result = text
    for phrase in _CLICKBAIT_PHRASES:
        result = re.sub(re.escape(phrase), "", result, flags=re.I)
    return " ".join(result.split())


def _contains_non_finite(obj: Any) -> bool:
    """Recursively check for NaN/inf in nested structures."""
    if isinstance(obj, float):
        return not math.isfinite(obj)
    if isinstance(obj, dict):
        return any(_contains_non_finite(v) for v in obj.values())
    if isinstance(obj, (list, tuple)):
        return any(_contains_non_finite(v) for v in obj)
    return False


def _redact_secrets(obj: Any) -> Any:
    """Recursively redact secret-like keys and values."""
    if isinstance(obj, dict):
        result = {}
        for k, v in obj.items():
            if _SECRET_KEY_PATTERN.search(str(k)):
                result[k] = "[REDACTED]"
            elif isinstance(v, str) and _looks_like_secret(v):
                result[k] = "[REDACTED]"
            else:
                result[k] = _redact_secrets(v)
        return result
    if isinstance(obj, list):
        return [_redact_secrets(v) for v in obj]
    if isinstance(obj, str) and _looks_like_secret(obj):
        return "[REDACTED]"
    return obj


def _check_not_symlink(path: Path) -> None:
    """Raise OSError if path or any ancestor is a symlink."""
    p = Path(path)
    current = p
    while current != current.parent:
        if current.is_symlink():
            raise OSError(f"Path must not contain a symlink: {current}")
        current = current.parent


def _create_exclusive(directory: Path, base_name: str):
    """
    Create a new file exclusively, returning (path, file_object).
    Retries with a numeric suffix if the file already exists.
    """
    for attempt in range(1000):
        suffix = "" if attempt == 0 else f"_{attempt}"
        path = directory / f"{base_name}{suffix}.json"
        try:
            fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
            return path, os.fdopen(fd, "w", encoding="utf-8")
        except FileExistsError:
            continue
    raise OSError(f"Could not create unique file for {base_name}")


def _validate_video(video: Any) -> None:
    """Fail-closed validation for video input."""
    if not isinstance(video, dict):
        raise TypeError("video must be a dict")

    required = {"title", "channel", "duration"}
    missing = required - set(video.keys())
    if missing:
        raise ValueError(f"video missing required fields: {sorted(missing)}")

    title = video["title"]
    channel = video["channel"]
    duration = video["duration"]

    # Title validation
    if not isinstance(title, str) or not title.strip():
        raise ValueError("video['title'] must be non-empty string")
    if len(title) > MAX_TITLE_LENGTH:
        raise ValueError(f"video['title'] exceeds maximum length {MAX_TITLE_LENGTH}")
    if _has_control_chars(title):
        raise ValueError("video['title'] contains control characters")
    if _has_bidi_chars(title):
        raise ValueError("video['title'] contains bidi control characters")
    if _looks_like_secret(title):
        raise ValueError("video['title'] looks like a secret/credential")

    # Channel validation
    if not isinstance(channel, str) or not channel.strip():
        raise ValueError("video['channel'] must be non-empty string")
    if len(channel) > MAX_CHANNEL_LENGTH:
        raise ValueError(f"video['channel'] exceeds maximum length {MAX_CHANNEL_LENGTH}")
    if _has_control_chars(channel):
        raise ValueError("video['channel'] contains control characters")
    if _has_bidi_chars(channel):
        raise ValueError("video['channel'] contains bidi control characters")
    if _looks_like_secret(channel):
        raise ValueError("video['channel'] looks like a secret/credential")

    # Duration validation
    if not _is_finite_number(duration):
        raise ValueError("video['duration'] must be a finite number")
    if duration <= 0:
        raise ValueError("video['duration'] must be positive")
    if duration > MAX_DURATION_SECONDS:
        raise ValueError(
            f"video['duration'] exceeds maximum {MAX_DURATION_SECONDS} seconds"
        )


def _validate_segments(segments: Any, duration: Optional[float] = None) -> None:
    """Fail-closed validation for segments list."""
    if not isinstance(segments, list):
        raise TypeError("segments must be a list")
    if not segments:
        raise ValueError("segments must not be empty")

    for i, seg in enumerate(segments):
        if not isinstance(seg, dict):
            raise TypeError(f"segments[{i}] must be a dict")
        if "start" not in seg or "end" not in seg:
            raise ValueError(f"segments[{i}] missing start/end")

        start = seg["start"]
        end = seg["end"]

        if not _is_finite_number(start) or not _is_finite_number(end):
            raise ValueError(f"segments[{i}] start/end must be finite numbers")
        if start < 0:
            raise ValueError(f"segments[{i}] start must be >= 0")
        if duration is not None and end > duration:
            raise ValueError(f"segments[{i}] end must be <= video duration")
        if start >= end:
            raise ValueError(f"segments[{i}] start must be < end")

        # Metadata values must be bool if present
        for key in (
            "dead_air", "repeated", "pause", "slow_opening",
            "delayed_payoff", "caption_timing", "bgm_masking",
            "blank", "frozen", "weak_ending",
        ):
            if key in seg and not isinstance(seg[key], bool):
                raise ValueError(
                    f"segments[{i}][{key!r}] must be bool if present"
                )

    # Sorted and non-overlapping
    for i in range(len(segments) - 1):
        if segments[i]["start"] > segments[i + 1]["start"]:
            raise ValueError(
                f"segments[{i}] start > segments[{i+1}] start (unsorted)"
            )
        if segments[i]["end"] > segments[i + 1]["start"]:
            raise ValueError(
                f"segments[{i}] end > segments[{i+1}] start (overlap)"
            )


def _validate_runs(runs: Any) -> None:
    """Fail-closed validation for BGM runs."""
    if not isinstance(runs, list):
        raise TypeError("runs must be a list")
    if not runs:
        raise ValueError("runs must not be empty")

    for i, run in enumerate(runs):
        if not isinstance(run, dict):
            raise TypeError(f"runs[{i}] must be a dict")
        if "seed" not in run:
            raise ValueError(f"runs[{i}] missing seed")
        if isinstance(run["seed"], bool) or not isinstance(run["seed"], int):
            raise ValueError(f"runs[{i}] seed must be int")

        if "audio_path" not in run:
            raise ValueError(f"runs[{i}] missing audio_path")
        path = Path(run["audio_path"])
        if not path.exists():
            raise ValueError(f"runs[{i}] audio_path does not exist")
        if not path.is_file():
            raise ValueError(f"runs[{i}] audio_path is not a regular file")
        if path.is_symlink():
            raise ValueError(f"runs[{i}] audio_path must not be a symlink")


def _pipeline_module(name: str):
    """Load a sibling pipeline module. Existing pipeline modules import
    each other flat (``from safe_zones import ...``), so ``pipeline.x``
    imports break; load via this file's directory instead."""
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    return importlib.import_module(name)


# ----------------------------------------------------------------------
# 1. hook_package
# ----------------------------------------------------------------------

def hook_package(video: Dict[str, Any]) -> Dict[str, Any]:
    """
    Generate 3 hook variants, select one, reject two with reasons.
    Returns a dict with:
      - variants: list of 3 variant dicts
      - selected: index (0-2) of selected variant
      - rejected: list of dicts {index, reason}
      - hook_score: heuristic score for selected hook
      - hook_score_basis: "heuristic_not_measured"
      - retention_score: separate score (default None)
      - promise: first 1-2s promise text
      - promise_fulfilled: None (unknown)
      - promise_verified: False
      - song_full_hook: full song hook reference
      - song_teaser_hook: teaser hook reference
      - strongest_line_rationale: rationale for strongest line
    """
    _validate_video(video)

    title = video["title"].strip()
    channel = video["channel"].strip()
    duration = video["duration"]

    # Determine whether real evidence is supplied.
    has_owner_analytics = (
        isinstance(video.get("owner_analytics"), dict)
        and len(video["owner_analytics"]) > 0
    )
    has_competitor_analysis = (
        isinstance(video.get("competitor_analysis"), dict)
        and len(video["competitor_analysis"]) > 0
    )

    # Strip clickbait phrases from the source title before generating variants.
    clean_title = _strip_clickbait(title)
    first_words = clean_title.split()[:3]
    if not first_words:
        first_words = ["Watch"]

    # Variant 1: Direct promise
    v1 = {
        "id": "hook_1",
        "title": f"{' '.join(first_words)} - Full Video",
        "evidence_label": (
            "OWNER_ANALYTICS" if has_owner_analytics else "CREATIVE_HYPOTHESIS"
        ),
        "promise": f"See {' '.join(first_words)} in the first 2 seconds",
        "promise_fulfilled": None,
        "promise_verified": False,
        "song_full_hook": f"{clean_title} (full)",
        "song_teaser_hook": f"{clean_title} (teaser)",
        "strongest_line_rationale": "Direct opening line matches title keywords.",
        "hook_score": 0.8,
        "score_basis": "heuristic_not_measured",
    }

    # Variant 2: Question/curiosity
    v2 = {
        "id": "hook_2",
        "title": f"Did you know about {' '.join(first_words)}?",
        "evidence_label": "CREATIVE_HYPOTHESIS",
        "promise": "Answer revealed in first 2 seconds",
        "promise_fulfilled": None,
        "promise_verified": False,
        "song_full_hook": f"{clean_title} (full)",
        "song_teaser_hook": f"{clean_title} (teaser)",
        "strongest_line_rationale": "Curiosity gap creates engagement.",
        "hook_score": 0.75,
        "score_basis": "heuristic_not_measured",
    }

    # Variant 3: Story / pattern interrupt
    v3 = {
        "id": "hook_3",
        "title": f"The story behind {' '.join(first_words)}",
        "evidence_label": (
            "COMPETITOR" if has_competitor_analysis else "CREATIVE_HYPOTHESIS"
        ),
        "promise": "Unexpected reveal in first 2 seconds",
        "promise_fulfilled": None,
        "promise_verified": False,
        "song_full_hook": f"{clean_title} (full)",
        "song_teaser_hook": f"{clean_title} (teaser)",
        "strongest_line_rationale": "Pattern interrupt creates curiosity.",
        "hook_score": 0.7,
        "score_basis": "heuristic_not_measured",
    }

    variants = [v1, v2, v3]
    selected_idx = max(range(len(variants)), key=lambda i: variants[i]["hook_score"])
    rejected = [
        {
            "index": i,
            "reason": f"Lower heuristic hook score ({variants[i]['hook_score']})",
        }
        for i in range(len(variants))
        if i != selected_idx
    ]

    selected = variants[selected_idx]

    return {
        "variants": variants,
        "selected": selected_idx,
        "rejected": rejected,
        "hook_score": selected["hook_score"],
        "hook_score_basis": "heuristic_not_measured",
        "retention_score": None,
        "promise": selected["promise"],
        "promise_fulfilled": None,
        "promise_verified": False,
        "song_full_hook": selected["song_full_hook"],
        "song_teaser_hook": selected["song_teaser_hook"],
        "strongest_line_rationale": selected["strongest_line_rationale"],
    }


# ----------------------------------------------------------------------
# 2. thumbnail_manifest
# ----------------------------------------------------------------------

def thumbnail_manifest(
    variants: List[Dict[str, Any]],
    contrast_fn: Optional[Callable[[str, str], float]] = None,
    safe_zone_fn: Optional[Callable[[Dict[str, Any]], bool]] = None,
    out_dir: Path = DEFAULT_OUTPUT_DIR,
) -> Dict[str, Any]:
    """
    Generate exactly 12 thumbnails (9 vertical + 3 horizontal) and produce a manifest.
    Uses injected contrast and safe-zone functions for validation.

    Fail-closed: status is FAIL unless rendering is verified, dimensions match
    spec, no misleading claims, contrast is finite and in sane range, safe-zone
    returns exactly True, and variants are unique.

    Parameters:
        variants: list of 3 video variant dicts (from hook_package or similar)
        contrast_fn: callable(fg, bg) -> float contrast ratio
        safe_zone_fn: callable(thumbnail_meta) -> bool safe
        out_dir: directory to write thumbnails

    Returns:
        dict with status, manifest list, and overall result.
    """
    if contrast_fn is None:
        contrast_fn = _pipeline_module("thumbnail_engine").contrast_ratio
    if safe_zone_fn is None:
        check_layout = _pipeline_module("safe_zones").check_layout
        safe_zone_fn = lambda meta: bool(
            check_layout(meta["elements"], meta.get("kind", "9x16"))["ok"]
        )

    # ---- Validate variants fully BEFORE any file I/O ----
    if not isinstance(variants, list) or len(variants) != 3:
        raise ValueError("variants must be a list of exactly 3 items")

    for i, v in enumerate(variants):
        if not isinstance(v, dict):
            raise TypeError(f"variants[{i}] must be a dict")
        if "title" not in v or "channel" not in v:
            raise ValueError(f"variants[{i}] missing title or channel")

        title = v["title"]
        channel = v["channel"]

        if not isinstance(title, str) or not title.strip():
            raise ValueError(f"variants[{i}]['title'] must be non-empty string")
        if not isinstance(channel, str) or not channel.strip():
            raise ValueError(f"variants[{i}]['channel'] must be non-empty string")
        if len(title) > MAX_TITLE_LENGTH:
            raise ValueError(f"variants[{i}]['title'] exceeds maximum length")
        if len(channel) > MAX_CHANNEL_LENGTH:
            raise ValueError(f"variants[{i}]['channel'] exceeds maximum length")
        if _has_control_chars(title) or _has_control_chars(channel):
            raise ValueError(f"variants[{i}] contains control characters")
        if _has_bidi_chars(title) or _has_bidi_chars(channel):
            raise ValueError(f"variants[{i}] contains bidi control characters")
        if _looks_like_secret(title) or _looks_like_secret(channel):
            raise ValueError(f"variants[{i}] looks like a secret/credential")

    # ---- Initialize result state ----
    manifest: List[Dict[str, Any]] = []
    errors: List[str] = []
    status = "PASS"

    def _fail(msg: str) -> None:
        nonlocal status
        status = "FAIL"
        errors.append(msg)

    # ---- Duplicate check (canonical title+channel) ----
    # Duplicates produce FAIL report (errors mention duplicate), no crash.
    seen = set()
    for i, v in enumerate(variants):
        key = (v["title"].strip().lower(), v["channel"].strip().lower())
        if key in seen:
            _fail(f"variants[{i}] duplicates another variant's title+channel")
        else:
            seen.add(key)

    # ---- out_dir checks ----
    _check_not_symlink(out_dir)
    out_dir = Path(out_dir)
    if out_dir.exists() and not out_dir.is_dir():
        raise OSError(f"Output directory path exists and is not a directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)

    # ---- Generate 9 vertical covers: 3 shorts x 3 variants ----
    shorts_per_variant = 3
    for vi, variant in enumerate(variants):
        for si in range(shorts_per_variant):
            out_png = out_dir / f"vertical_v{vi+1}_s{si+1}.png"
            if out_png.exists():
                _fail(f"Refusing to overwrite existing file: {out_png.name}")
                continue

            try:
                _write_dummy_png(out_png, seed=f"{vi}{si}")
                sha = _sha256_file(out_png)
                width, height = _png_dimensions(out_png)

                # Contrast check
                fg = (255, 255, 255)
                bg = (0, 0, 0)
                try:
                    contrast = contrast_fn(fg, bg)
                except Exception as e:
                    contrast = None
                    _fail(f"Contrast function failed for {out_png.name}: {type(e).__name__}")

                if contrast is not None:
                    if not _is_finite_number(contrast):
                        _fail(f"Contrast for {out_png.name} is not a finite number")
                    elif contrast < _CONTRAST_MIN or contrast > _CONTRAST_MAX:
                        _fail(
                            f"Contrast for {out_png.name} out of sane range "
                            f"[{_CONTRAST_MIN}, {_CONTRAST_MAX}]: {contrast}"
                        )
                    elif contrast < MIN_CONTRAST_RATIO:
                        _fail(
                            f"Contrast too low for {out_png.name}: {contrast} "
                            f"(min {MIN_CONTRAST_RATIO})"
                        )

                # Safe zone check
                safe_meta = {"elements": {"title": _TITLE_BOX["9x16"]}, "kind": "9x16"}
                try:
                    safe = safe_zone_fn(safe_meta)
                except Exception as e:
                    safe = None
                    _fail(f"Safe zone function failed for {out_png.name}: {type(e).__name__}")

                if safe is not True:
                    _fail(f"Safe zone not confirmed for {out_png.name}")

                # Misleading claim check
                misleading = any(
                    word in variant["title"].lower()
                    for word in ["guaranteed", "best ever", "shocking", "you won't believe"]
                )

                # Dimensions match spec
                spec = PLATFORM_SPECS["vertical_9x16"]
                dims_match = (width, height) == (spec["width"], spec["height"])

                # Dummy PNGs are never rendering-verified.
                rendering_verified = False

                # Fail-closed gates
                if not rendering_verified:
                    _fail(f"Rendering not verified for {out_png.name}")
                if not dims_match:
                    _fail(
                        f"Dimensions do not match spec for {out_png.name}: "
                        f"{width}x{height}"
                    )
                if misleading:
                    _fail(f"Misleading claim in {out_png.name}")

                manifest.append({
                    "type": "vertical",
                    "variant_index": vi,
                    "short_index": si,
                    "file": str(out_png),
                    "sha256": sha,
                    "dimensions": {"width": width, "height": height},
                    "platform_spec": spec,
                    "dimensions_match_spec": dims_match,
                    "rendering_verified": rendering_verified,
                    "contrast_ratio": contrast,
                    "safe_zone_ok": safe,
                    "misleading_claim": misleading,
                })
            except Exception as e:
                _fail(f"Failed to process {out_png.name}: {type(e).__name__}")

    # ---- Generate 3 horizontal song thumbnails ----
    for vi, variant in enumerate(variants):
        out_png = out_dir / f"horizontal_v{vi+1}.png"
        if out_png.exists():
            _fail(f"Refusing to overwrite existing file: {out_png.name}")
            continue

        try:
            _write_dummy_png(out_png, seed=f"h{vi}")
            sha = _sha256_file(out_png)
            width, height = _png_dimensions(out_png)

            fg = (255, 255, 255)
            bg = (0, 0, 0)
            try:
                contrast = contrast_fn(fg, bg)
            except Exception as e:
                contrast = None
                _fail(f"Contrast function failed for {out_png.name}: {type(e).__name__}")

            if contrast is not None:
                if not _is_finite_number(contrast):
                    _fail(f"Contrast for {out_png.name} is not a finite number")
                elif contrast < _CONTRAST_MIN or contrast > _CONTRAST_MAX:
                    _fail(
                        f"Contrast for {out_png.name} out of sane range "
                        f"[{_CONTRAST_MIN}, {_CONTRAST_MAX}]: {contrast}"
                    )
                elif contrast < MIN_CONTRAST_RATIO:
                    _fail(
                        f"Contrast too low for {out_png.name}: {contrast} "
                        f"(min {MIN_CONTRAST_RATIO})"
                    )

            safe_meta = {"elements": {"title": _TITLE_BOX["thumb"]}, "kind": "thumb"}
            try:
                safe = safe_zone_fn(safe_meta)
            except Exception as e:
                safe = None
                _fail(f"Safe zone function failed for {out_png.name}: {type(e).__name__}")

            if safe is not True:
                _fail(f"Safe zone not confirmed for {out_png.name}")

            misleading = any(
                word in variant["title"].lower()
                for word in ["guaranteed", "best ever", "shocking", "you won't believe"]
            )

            spec = PLATFORM_SPECS["horizontal_song"]
            dims_match = (width, height) == (spec["width"], spec["height"])
            rendering_verified = False

            if not rendering_verified:
                _fail(f"Rendering not verified for {out_png.name}")
            if not dims_match:
                _fail(
                    f"Dimensions do not match spec for {out_png.name}: "
                    f"{width}x{height}"
                )
            if misleading:
                _fail(f"Misleading claim in {out_png.name}")

            manifest.append({
                "type": "horizontal",
                "variant_index": vi,
                "file": str(out_png),
                "sha256": sha,
                "dimensions": {"width": width, "height": height},
                "platform_spec": spec,
                "dimensions_match_spec": dims_match,
                "rendering_verified": rendering_verified,
                "contrast_ratio": contrast,
                "safe_zone_ok": safe,
                "misleading_claim": misleading,
            })
        except Exception as e:
            _fail(f"Failed to process {out_png.name}: {type(e).__name__}")

    # ---- Duplicate sha256 check ----
    sha_to_file: Dict[str, str] = {}
    for entry in manifest:
        sha = entry["sha256"]
        if sha in sha_to_file:
            _fail(f"Duplicate sha256 for {entry['file']}")
            _fail(f"Duplicate sha256 for {sha_to_file[sha]}")
        else:
            sha_to_file[sha] = entry["file"]

    # Enforce exactly 12
    if len(manifest) != 12:
        _fail(f"Expected 12 thumbnails, got {len(manifest)}")

    return {
        "status": status,
        "errors": errors,
        "manifest": manifest,
        "rendering_verified": False,  # dummy 1x1 PNGs, NOT real covers
        "generated_at": _utc_now_iso(),
    }


def _write_dummy_png(path: Path, seed: str) -> None:
    """
    Write a minimal valid PNG file with deterministic content based on seed.
    This is a placeholder for actual rendering; in production, use render_thumbnail.
    """
    seed_hash = int(hashlib.md5(seed.encode()).hexdigest(), 16)
    r = seed_hash & 0xFF
    g = (seed_hash >> 8) & 0xFF
    b = (seed_hash >> 16) & 0xFF
    a = 255
    raw = b"".join([
        b"\x00",  # filter type 0
        bytes([r, g, b, a]),
    ])

    def chunk(tag: bytes, data: bytes) -> bytes:
        c = struct.pack(">I", len(data)) + tag + data
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return c + struct.pack(">I", crc)

    png_data = b"\x89PNG\r\n\x1a\n"
    png_data += chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0))
    png_data += chunk(b"IDAT", zlib.compress(raw))
    png_data += chunk(b"IEND", b"")
    path.write_bytes(png_data)


# ----------------------------------------------------------------------
# 3. retention_qa
# ----------------------------------------------------------------------

def retention_qa(
    video: Dict[str, Any],
    segments: List[Dict[str, Any]],
    analytics_source: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Analyze retention with three evidence types:
      - predicted risk
      - media QA
      - measured retention (None unless analytics_source provided)
    Returns a report with per-segment records.

    No-evidence segments yield verdict="NOT_VERIFIED" and predicted_risk=None.
    """
    _validate_video(video)

    if analytics_source is not None:
        if not isinstance(analytics_source, str) or not analytics_source.strip():
            raise ValueError("analytics_source must be non-empty string if provided")

    _validate_segments(segments, duration=video["duration"])

    report = {
        "video_title": video["title"],
        "analytics_source": analytics_source,
        "measured_retention": None,
        "predicted_risk": None,
        "verdict": "NOT_VERIFIED",
        "evidence_completeness": 0.0,
        "media_qa": [],
        "segments": [],
        "gaps": [],
    }

    qa_metadata_count = 0

    for i, seg in enumerate(segments):
        seg_record = {
            "index": i,
            "start": seg["start"],
            "end": seg["end"],
            "duration": seg["end"] - seg["start"],
            "predicted_risk": None,
            "has_qa_metadata": False,
            "media_qa": {
                "dead_air": False,
                "repeated_shots": False,
                "pauses": False,
                "slow_opening": False,
                "delayed_payoff": False,
                "caption_timing": False,
                "bgm_masking": False,
                "blank_frozen": False,
                "weak_ending": False,
            },
        }

        has_metadata = False

        if "dead_air" in seg:
            seg_record["media_qa"]["dead_air"] = seg["dead_air"]
            has_metadata = True
        if "repeated" in seg:
            seg_record["media_qa"]["repeated_shots"] = seg["repeated"]
            has_metadata = True
        if "pause" in seg:
            seg_record["media_qa"]["pauses"] = seg["pause"]
            has_metadata = True
        if "slow_opening" in seg:
            seg_record["media_qa"]["slow_opening"] = seg["slow_opening"]
            has_metadata = True
        if "delayed_payoff" in seg:
            seg_record["media_qa"]["delayed_payoff"] = seg["delayed_payoff"]
            has_metadata = True
        if "caption_timing" in seg:
            seg_record["media_qa"]["caption_timing"] = seg["caption_timing"]
            has_metadata = True
        if "bgm_masking" in seg:
            seg_record["media_qa"]["bgm_masking"] = seg["bgm_masking"]
            has_metadata = True
        if "blank" in seg or "frozen" in seg:
            seg_record["media_qa"]["blank_frozen"] = bool(
                seg.get("blank", False) or seg.get("frozen", False)
            )
            has_metadata = True
        if "weak_ending" in seg:
            seg_record["media_qa"]["weak_ending"] = seg["weak_ending"]
            has_metadata = True

        seg_record["has_qa_metadata"] = has_metadata
        if has_metadata:
            qa_metadata_count += 1
            issues = sum(1 for v in seg_record["media_qa"].values() if v)
            seg_record["predicted_risk"] = issues / len(seg_record["media_qa"])

        report["segments"].append(seg_record)

    # Evidence completeness
    report["evidence_completeness"] = qa_metadata_count / len(segments)

    # Verdict and aggregate risk
    if qa_metadata_count == 0:
        report["verdict"] = "NOT_VERIFIED"
        report["predicted_risk"] = None
    elif qa_metadata_count < len(segments):
        report["verdict"] = "PARTIALLY_VERIFIED"
        risks = [
            s["predicted_risk"]
            for s in report["segments"]
            if s["predicted_risk"] is not None
        ]
        report["predicted_risk"] = sum(risks) / len(risks) if risks else None
    else:
        report["verdict"] = "VERIFIED"
        risks = [s["predicted_risk"] for s in report["segments"]]
        report["predicted_risk"] = sum(risks) / len(risks)

    # Media QA summary
    all_issues = set()
    for s in report["segments"]:
        for k, v in s["media_qa"].items():
            if v:
                all_issues.add(k)
    report["media_qa"] = sorted(all_issues)

    # Gaps between segments
    sorted_segs = sorted(report["segments"], key=lambda s: s["start"])
    for i in range(len(sorted_segs) - 1):
        gap_start = sorted_segs[i]["end"]
        gap_end = sorted_segs[i + 1]["start"]
        if gap_end > gap_start:
            report["gaps"].append({
                "start": gap_start,
                "end": gap_end,
                "duration": gap_end - gap_start,
            })

    return report


# ----------------------------------------------------------------------
# 4. bgm_variation_report
# ----------------------------------------------------------------------

def bgm_variation_report(
    runs: List[Dict[str, Any]],
    hash_fn: Optional[Callable[[Path], str]] = None,
    similarity_fn: Optional[Callable[[str, str], float]] = None,
) -> Dict[str, Any]:
    """
    Verify BGM seed reproducibility and variation.
    - Same seed must produce identical hash.
    - Different seeds must produce similarity < 0.80.
    - Licensing documented, voice intelligibility, clipping check.

    Fail-closed: similarity must be finite in [0,1]; all seed pairs compared;
    single-seed/single-run cannot PASS; missing metadata -> FAIL.
    """
    _validate_runs(runs)

    if hash_fn is None:
        hash_fn = _sha256_file

    report = {
        "status": "PASS",
        "errors": [],
        "runs": [],
        "same_seed_reproducible": None,
        "different_seed_similarity": None,
        "licensing_documented": None,
        "voice_intelligibility": None,
        "clipping_detected": None,
    }

    def _fail(msg: str) -> None:
        report["status"] = "FAIL"
        report["errors"].append(msg)

    # Group runs by seed
    seed_groups: Dict[int, List[Tuple[int, Optional[str], Dict[str, Any]]]] = defaultdict(list)
    for i, run in enumerate(runs):
        seed = run["seed"]
        audio_path = Path(run["audio_path"])

        # audio_path validated in _validate_runs (regular, non-symlink file)
        try:
            h = hash_fn(audio_path)
        except Exception as e:
            h = None
            _fail(f"hash_fn failed for runs[{i}]: {type(e).__name__}")

        if h is None:
            _fail(f"hash_fn returned None for runs[{i}]")
        elif not isinstance(h, str) or not h:
            _fail(f"hash_fn must return non-empty string for runs[{i}]")

        seed_groups[seed].append((i, h, run))

    # ---- Same-seed reproducibility ----
    if len(runs) < 2:
        _fail("Cannot verify reproducibility with fewer than 2 runs")
        report["same_seed_reproducible"] = None
    else:
        all_reproducible = True
        for seed, items in seed_groups.items():
            if len(items) < 2:
                all_reproducible = False
                _fail(
                    f"Seed {seed} has only {len(items)} run(s); "
                    "need at least 2 for reproducibility"
                )
                continue
            hashes = [h for _, h, _ in items if h is not None]
            if len(hashes) >= 2 and len(set(hashes)) != 1:
                all_reproducible = False
                _fail(f"Seed {seed} produced different hashes")
        report["same_seed_reproducible"] = all_reproducible
        if not all_reproducible:
            _fail("Same-seed reproducibility check failed")

    # ---- Different-seed similarity (ALL pairs) ----
    seeds = list(seed_groups.keys())
    if len(seeds) < 2:
        _fail("Cannot verify variation with fewer than 2 distinct seeds")
        report["different_seed_similarity"] = None
    else:
        if similarity_fn is None:
            _fail("different-seed similarity NOT VERIFIED: no similarity_fn provided")
            report["different_seed_similarity"] = None
        else:
            similarities: List[float] = []
            all_pairs_ok = True

            for i in range(len(seeds)):
                for j in range(i + 1, len(seeds)):
                    seed1, seed2 = seeds[i], seeds[j]
                    h1 = seed_groups[seed1][0][1]
                    h2 = seed_groups[seed2][0][1]

                    if h1 is None or h2 is None:
                        all_pairs_ok = False
                        continue

                    try:
                        sim = similarity_fn(h1, h2)
                    except Exception as e:
                        all_pairs_ok = False
                        _fail(
                            f"similarity_fn failed for seeds {seed1}/{seed2}: "
                            f"{type(e).__name__}"
                        )
                        continue

                    if not _is_finite_number(sim):
                        all_pairs_ok = False
                        _fail(
                            f"similarity_fn returned non-finite value for seeds "
                            f"{seed1}/{seed2}"
                        )
                        continue
                    if sim < 0.0 or sim > 1.0:
                        all_pairs_ok = False
                        _fail(
                            f"similarity out of range [0,1] for seeds "
                            f"{seed1}/{seed2}: {sim}"
                        )
                        continue

                    similarities.append(float(sim))
                    if sim >= BGM_SIMILARITY_THRESHOLD:
                        all_pairs_ok = False
                        _fail(
                            f"Different seeds {seed1} and {seed2} have similarity "
                            f"{sim:.2f} >= {BGM_SIMILARITY_THRESHOLD}"
                        )

            if similarities:
                report["different_seed_similarity"] = max(similarities)
            else:
                report["different_seed_similarity"] = None

            if not all_pairs_ok:
                _fail("Different-seed similarity check failed")

    # ---- Licensing / voice / clipping metadata ----
    licensing_ok = True
    voice_ok = True
    clipping_ok = True

    for i, run in enumerate(runs):
        if "license_documented" not in run:
            licensing_ok = False
            _fail(f"Run {i} missing license documentation")
        elif run["license_documented"] is not True:
            licensing_ok = False
            _fail(f"Run {i} license not documented")

        if "voice_intelligibility" not in run:
            voice_ok = False
            _fail(f"Run {i} missing voice intelligibility metadata")
        elif run["voice_intelligibility"] is not True:
            voice_ok = False
            _fail(f"Run {i} voice intelligibility poor")

        if "clipping" not in run:
            clipping_ok = False
            _fail(f"Run {i} missing clipping metadata")
        elif run["clipping"] is True:
            clipping_ok = False
            _fail(f"Run {i} has clipping")

    report["licensing_documented"] = licensing_ok
    report["voice_intelligibility"] = voice_ok
    report["clipping_detected"] = not clipping_ok

    return report


# ----------------------------------------------------------------------
# 5. write_outputs
# ----------------------------------------------------------------------

def write_outputs(
    report: Dict[str, Any],
    out_dir: Path = DEFAULT_OUTPUT_DIR,
    manifest: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Write report and manifest to output directory.

    Fail-closed:
      - report/manifest must be dicts (validated before any file I/O)
      - NaN/inf rejected anywhere in either structure
      - secret-like strings redacted in written JSON
      - symlink out_dir refused
      - existing files never overwritten (exclusive create)
      - summary status only from allowlist (PASS/FAIL/UNKNOWN)
    """
    # ---- Pre-validation before any file operations ----
    if not isinstance(report, dict):
        raise TypeError("report must be a dict")
    if manifest is not None and not isinstance(manifest, dict):
        raise TypeError("manifest must be a dict if provided")

    if _contains_non_finite(report):
        raise ValueError("report contains non-finite values (NaN/inf)")
    if manifest is not None and _contains_non_finite(manifest):
        raise ValueError("manifest contains non-finite values (NaN/inf)")

    # ---- out_dir checks ----
    _check_not_symlink(out_dir)
    out_dir = Path(out_dir)
    if out_dir.exists() and not out_dir.is_dir():
        raise OSError(f"Output directory path exists and is not a directory: {out_dir}")

    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        if not stat.S_IMODE(out_dir.stat().st_mode) & 0o222:
            raise OSError(f"Output directory not writable: {out_dir}")
        with tempfile.NamedTemporaryFile(dir=out_dir, delete=True) as probe:
            probe.write(b"test")
    except OSError as e:
        if "not writable" in str(e):
            raise
        raise OSError(f"Output directory not writable: {out_dir}") from e

    # ---- Redact secrets ----
    safe_report = _redact_secrets(report)
    safe_manifest = _redact_secrets(manifest) if manifest is not None else None

    # ---- Write files with exclusive create ----
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    written: Dict[str, Any] = {"timestamp": timestamp}

    # Write report
    report_path, report_f = _create_exclusive(out_dir, f"creative_qa_report_{timestamp}")
    try:
        json.dump(safe_report, report_f, indent=2, allow_nan=False)
        report_f.close()
    except Exception:
        report_f.close()
        try:
            report_path.unlink()
        except OSError:
            pass
        raise
    written["report_file"] = str(report_path)

    # Write manifest
    if manifest is not None:
        manifest_path, manifest_f = _create_exclusive(
            out_dir, f"thumbnail_manifest_{timestamp}"
        )
        try:
            json.dump(safe_manifest, manifest_f, indent=2, allow_nan=False)
            manifest_f.close()
        except Exception:
            manifest_f.close()
            try:
                manifest_path.unlink()
            except OSError:
                pass
            raise
        written["manifest_file"] = str(manifest_path)

    # Write summary
    status = report.get("status", "UNKNOWN")
    if status not in ("PASS", "FAIL", "UNKNOWN"):
        status = "UNKNOWN"

    summary = {
        "generated_at": _utc_now_iso(),
        "report": str(report_path),
        "manifest": written.get("manifest_file"),
        "status": status,
    }

    summary_path, summary_f = _create_exclusive(out_dir, f"summary_{timestamp}")
    try:
        json.dump(summary, summary_f, indent=2, allow_nan=False)
        summary_f.close()
    except Exception:
        summary_f.close()
        try:
            summary_path.unlink()
        except OSError:
            pass
        raise
    written["summary_file"] = str(summary_path)

    return written


# ----------------------------------------------------------------------
# Demo / self-test when run directly
# ----------------------------------------------------------------------

if __name__ == "__main__":
    # Simple offline demo
    video = {
        "title": "How to Make a Perfect Cup of Coffee",
        "channel": "BrewMaster",
        "duration": 300,
    }
    hook = hook_package(video)
    print("Hook package:", hook["selected"], hook["hook_score"])

    # Create dummy audio files for BGM test
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        audio1 = tmp / "bgm_seed1.wav"
        audio2 = tmp / "bgm_seed2.wav"
        _write_dummy_png(audio1, "seed1")
        _write_dummy_png(audio2, "seed2")
        runs = [
            {"seed": 42, "audio_path": str(audio1),
             "license_documented": True, "voice_intelligibility": True,
             "clipping": False},
            {"seed": 43, "audio_path": str(audio2),
             "license_documented": True, "voice_intelligibility": True,
             "clipping": False},
        ]
        # Demo-only injected similarity; NOT a real audio comparison.
        bgm_report = bgm_variation_report(runs, similarity_fn=lambda a, b: 0.5)
        print("BGM report status:", bgm_report["status"])
```

===FILE: pipeline/tests/test_realworld_creative_qa_hardening_15dec.py===
```python
"""
Tests for hardened realworld_creative_qa.py.

Run from repo root:
    python3 pipeline/tests/test_realworld_creative_qa_hardening_15dec.py

Run from pipeline/tests:
    python3 test_realworld_creative_qa_hardening_15dec.py
"""

import json
import math
import os
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

# Ensure pipeline directory is on sys.path (flat sibling imports).
PIPELINE_DIR = Path(__file__).resolve().parent.parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

import realworld_creative_qa as qa


def _valid_video(**overrides):
    video = {
        "title": "How to Make a Perfect Cup of Coffee",
        "channel": "BrewMaster",
        "duration": 300,
    }
    video.update(overrides)
    return video


def _valid_variants():
    return [
        {"title": "How to Make Coffee", "channel": "BrewMaster"},
        {"title": "Latte Art Basics", "channel": "BrewMaster"},
        {"title": "Cold Brew at Home", "channel": "BrewMaster"},
    ]


def _valid_contrast_fn(fg, bg):
    return 10.5  # above 4.5, within [1, 21]


def _valid_safe_zone_fn(meta):
    return True


def _write_dummy_audio(tmp: Path, name: str) -> Path:
    """Write a dummy non-symlink file to serve as audio_path."""
    p = tmp / name
    p.write_bytes(b"dummy audio bytes for hash testing")
    return p


def _identical_png_bytes() -> bytes:
    """Return a valid 1x1 PNG with identical content (for duplicate-SHA tests)."""
    raw = b"\x00" + bytes([10, 20, 30, 255])

    def chunk(tag: bytes, data: bytes) -> bytes:
        c = struct.pack(">I", len(data)) + tag + data
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return c + struct.pack(">I", crc)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw))
    png += chunk(b"IEND", b"")
    return png


class TestHookPackageHardening(unittest.TestCase):

    def test_nan_duration_rejected(self):
        with self.assertRaises(ValueError):
            qa.hook_package(_valid_video(duration=float("nan")))

    def test_inf_duration_rejected(self):
        with self.assertRaises(ValueError):
            qa.hook_package(_valid_video(duration=float("inf")))

    def test_negative_duration_rejected(self):
        with self.assertRaises(ValueError):
            qa.hook_package(_valid_video(duration=-5))

    def test_zero_duration_rejected(self):
        with self.assertRaises(ValueError):
            qa.hook_package(_valid_video(duration=0))

    def test_absurd_duration_rejected(self):
        with self.assertRaises(ValueError):
            qa.hook_package(_valid_video(duration=100000))  # > 24h

    def test_control_chars_title_rejected(self):
        with self.assertRaises(ValueError):
            qa.hook_package(_valid_video(title="Bad\x00Title"))

    def test_bidi_chars_title_rejected(self):
        with self.assertRaises(ValueError):
            qa.hook_package(_valid_video(title="Bad\u202ETitle"))

    def test_secret_like_title_rejected(self):
        with self.assertRaises(ValueError):
            qa.hook_package(_valid_video(title="sk-" "abcdefghijklmnopqrstuvwxyz123456"))

    def test_secret_like_channel_rejected(self):
        with self.assertRaises(ValueError):
            qa.hook_package(_valid_video(channel="AKIA" "ABCDEFGHIJKLMNOP"))

    def test_no_clickbait_generated(self):
        result = qa.hook_package(_valid_video())
        for variant in result["variants"]:
            lower = variant["title"].lower()
            self.assertNotIn("you won't believe", lower)
            self.assertNotIn("guaranteed", lower)
            self.assertNotIn("shocking", lower)
            self.assertNotIn("best ever", lower)

    def test_honest_evidence_labels_without_evidence(self):
        result = qa.hook_package(_valid_video())
        for variant in result["variants"]:
            self.assertEqual(variant["evidence_label"], "CREATIVE_HYPOTHESIS")

    def test_evidence_labels_with_owner_analytics(self):
        video = _valid_video(owner_analytics={"views": 1000})
        result = qa.hook_package(video)
        labels = {v["evidence_label"] for v in result["variants"]}
        self.assertIn("OWNER_ANALYTICS", labels)

    def test_evidence_labels_with_competitor_analysis(self):
        video = _valid_video(competitor_analysis={"top_hooks": ["x"]})
        result = qa.hook_package(video)
        labels = {v["evidence_label"] for v in result["variants"]}
        self.assertIn("COMPETITOR", labels)

    def test_promise_not_verified(self):
        result = qa.hook_package(_valid_video())
        self.assertIsNone(result["promise_fulfilled"])
        self.assertFalse(result["promise_verified"])

    def test_scores_labeled_heuristic(self):
        result = qa.hook_package(_valid_video())
        self.assertEqual(result["hook_score_basis"], "heuristic_not_measured")
        for variant in result["variants"]:
            self.assertEqual(variant["score_basis"], "heuristic_not_measured")

    def test_valid_video_works(self):
        result = qa.hook_package(_valid_video())
        self.assertEqual(len(result["variants"]), 3)
        self.assertIn(result["selected"], range(3))
        self.assertEqual(len(result["rejected"]), 2)


class TestThumbnailManifestHardening(unittest.TestCase):

    def test_dummy_manifest_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "thumbnails"
            result = qa.thumbnail_manifest(
                _valid_variants(),
                contrast_fn=_valid_contrast_fn,
                safe_zone_fn=_valid_safe_zone_fn,
                out_dir=out,
            )
            self.assertEqual(result["status"], "FAIL")
            self.assertTrue(result["errors"])
            # rendering_verified must be False (dummy PNGs)
            self.assertFalse(result["rendering_verified"])
            # Every entry must have rendering_verified=False
            for entry in result["manifest"]:
                self.assertFalse(entry["rendering_verified"])
                self.assertFalse(entry["dimensions_match_spec"])

    def test_duplicate_variants_fail_report(self):
        variants = [
            {"title": "Same Title", "channel": "SameChannel"},
            {"title": "Same Title", "channel": "SameChannel"},
            {"title": "Different", "channel": "Other"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            result = qa.thumbnail_manifest(
                variants,
                contrast_fn=_valid_contrast_fn,
                safe_zone_fn=_valid_safe_zone_fn,
                out_dir=Path(tmp) / "out",
            )
            self.assertEqual(result["status"], "FAIL")
            self.assertTrue(
                any("duplicate" in e.lower() for e in result["errors"])
            )

    def test_duplicate_sha_fails(self):
        # Mock _write_dummy_png to produce identical valid PNGs.
        original_writer = qa._write_dummy_png
        identical_png = _identical_png_bytes()

        def identical_png_writer(path, seed):
            path.write_bytes(identical_png)

        qa._write_dummy_png = identical_png_writer
        try:
            with tempfile.TemporaryDirectory() as tmp:
                result = qa.thumbnail_manifest(
                    _valid_variants(),
                    contrast_fn=_valid_contrast_fn,
                    safe_zone_fn=_valid_safe_zone_fn,
                    out_dir=Path(tmp) / "out",
                )
                self.assertEqual(result["status"], "FAIL")
                self.assertTrue(
                    any("Duplicate" in e for e in result["errors"])
                )
        finally:
            qa._write_dummy_png = original_writer

    def test_nan_contrast_fails(self):
        def nan_contrast(fg, bg):
            return float("nan")

        with tempfile.TemporaryDirectory() as tmp:
            result = qa.thumbnail_manifest(
                _valid_variants(),
                contrast_fn=nan_contrast,
                safe_zone_fn=_valid_safe_zone_fn,
                out_dir=Path(tmp) / "out",
            )
            self.assertEqual(result["status"], "FAIL")
            self.assertTrue(any("Contrast" in e for e in result["errors"]))

    def test_inf_contrast_fails(self):
        def inf_contrast(fg, bg):
            return float("inf")

        with tempfile.TemporaryDirectory() as tmp:
            result = qa.thumbnail_manifest(
                _valid_variants(),
                contrast_fn=inf_contrast,
                safe_zone_fn=_valid_safe_zone_fn,
                out_dir=Path(tmp) / "out",
            )
            self.assertEqual(result["status"], "FAIL")

    def test_contrast_out_of_sane_range_fails(self):
        def huge_contrast(fg, bg):
            return 1000.0

        with tempfile.TemporaryDirectory() as tmp:
            result = qa.thumbnail_manifest(
                _valid_variants(),
                contrast_fn=huge_contrast,
                safe_zone_fn=_valid_safe_zone_fn,
                out_dir=Path(tmp) / "out",
            )
            self.assertEqual(result["status"], "FAIL")

    def test_safe_zone_not_exactly_true_fails(self):
        def not_true_safe_zone(meta):
            return "yes"  # truthy but not exactly True

        with tempfile.TemporaryDirectory() as tmp:
            result = qa.thumbnail_manifest(
                _valid_variants(),
                contrast_fn=_valid_contrast_fn,
                safe_zone_fn=not_true_safe_zone,
                out_dir=Path(tmp) / "out",
            )
            self.assertEqual(result["status"], "FAIL")

    def test_symlink_outdir_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            real_dir = Path(tmp) / "real"
            real_dir.mkdir()
            link = Path(tmp) / "link"
            link.symlink_to(real_dir, target_is_directory=True)
            with self.assertRaises(OSError):
                qa.thumbnail_manifest(
                    _valid_variants(),
                    contrast_fn=_valid_contrast_fn,
                    safe_zone_fn=_valid_safe_zone_fn,
                    out_dir=link,
                )

    def test_existing_file_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            out.mkdir()
            # Pre-create one of the target PNGs
            (out / "vertical_v1_s1.png").write_bytes(b"existing")
            result = qa.thumbnail_manifest(
                _valid_variants(),
                contrast_fn=_valid_contrast_fn,
                safe_zone_fn=_valid_safe_zone_fn,
                out_dir=out,
            )
            self.assertEqual(result["status"], "FAIL")
            self.assertTrue(
                any("overwrite" in e.lower() for e in result["errors"])
            )
            # File must not have been overwritten
            self.assertEqual((out / "vertical_v1_s1.png").read_bytes(), b"existing")

    def test_invalid_variant_type_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises((TypeError, ValueError)):
                qa.thumbnail_manifest(
                    [{"title": "A", "channel": "B"}, 42, {"title": "C", "channel": "D"}],
                    contrast_fn=_valid_contrast_fn,
                    safe_zone_fn=_valid_safe_zone_fn,
                    out_dir=Path(tmp) / "out",
                )

    def test_injected_fn_exception_fails_not_crash(self):
        def boom_contrast(fg, bg):
            raise RuntimeError("boom")

        with tempfile.TemporaryDirectory() as tmp:
            result = qa.thumbnail_manifest(
                _valid_variants(),
                contrast_fn=boom_contrast,
                safe_zone_fn=_valid_safe_zone_fn,
                out_dir=Path(tmp) / "out",
            )
            self.assertEqual(result["status"], "FAIL")
            self.assertTrue(any("Contrast" in e for e in result["errors"]))

    def test_control_chars_in_variant_rejected(self):
        variants = [
            {"title": "Bad\x00Title", "channel": "Ch"},
            {"title": "OK", "channel": "Ch2"},
            {"title": "OK2", "channel": "Ch3"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                qa.thumbnail_manifest(
                    variants,
                    contrast_fn=_valid_contrast_fn,
                    safe_zone_fn=_valid_safe_zone_fn,
                    out_dir=Path(tmp) / "out",
                )

    def test_png_dimensions_validates_crc(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad.png"
            # Write a PNG with a corrupted CRC
            raw = b"\x00" + bytes([1, 2, 3, 4])

            def chunk(tag, data):
                c = struct.pack(">I", len(data)) + tag + data
                crc = zlib.crc32(tag + data) & 0xFFFFFFFF
                # Corrupt the CRC
                crc ^= 0xFF
                return c + struct.pack(">I", crc)

            png = b"\x89PNG\r\n\x1a\n"
            png += chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0))
            png += chunk(b"IDAT", zlib.compress(raw))
            png += chunk(b"IEND", b"")
            p.write_bytes(png)
            with self.assertRaises(ValueError):
                qa._png_dimensions(p)


class TestRetentionQaHardening(unittest.TestCase):

    def test_nan_segment_rejected(self):
        segments = [{"start": float("nan"), "end": 10}]
        with self.assertRaises(ValueError):
            qa.retention_qa(_valid_video(), segments)

    def test_inf_segment_rejected(self):
        segments = [{"start": 0, "end": float("inf")}]
        with self.assertRaises(ValueError):
            qa.retention_qa(_valid_video(), segments)

    def test_string_false_metadata_rejected(self):
        segments = [{"start": 0, "end": 10, "dead_air": "false"}]
        with self.assertRaises(ValueError):
            qa.retention_qa(_valid_video(), segments)

    def test_no_evidence_not_verified(self):
        segments = [{"start": 0, "end": 10}, {"start": 10, "end": 20}]
        result = qa.retention_qa(_valid_video(), segments)
        self.assertEqual(result["verdict"], "NOT_VERIFIED")
        self.assertIsNone(result["predicted_risk"])
        self.assertEqual(result["evidence_completeness"], 0.0)

    def test_overlap_rejected(self):
        segments = [
            {"start": 0, "end": 15},
            {"start": 10, "end": 20},
        ]
        with self.assertRaises(ValueError):
            qa.retention_qa(_valid_video(), segments)

    def test_unsorted_rejected(self):
        segments = [
            {"start": 10, "end": 20},
            {"start": 0, "end": 5},
        ]
        with self.assertRaises(ValueError):
            qa.retention_qa(_valid_video(), segments)

    def test_out_of_duration_rejected(self):
        segments = [{"start": 0, "end": 400}]  # video duration is 300
        with self.assertRaises(ValueError):
            qa.retention_qa(_valid_video(), segments)

    def test_negative_start_rejected(self):
        segments = [{"start": -1, "end": 10}]
        with self.assertRaises(ValueError):
            qa.retention_qa(_valid_video(), segments)

    def test_gaps_reported(self):
        segments = [
            {"start": 0, "end": 10},
            {"start": 20, "end": 30},
        ]
        result = qa.retention_qa(_valid_video(), segments)
        self.assertEqual(len(result["gaps"]), 1)
        gap = result["gaps"][0]
        self.assertEqual(gap["start"], 10)
        self.assertEqual(gap["end"], 20)
        self.assertEqual(gap["duration"], 10)

    def test_full_metadata_works(self):
        segments = [
            {"start": 0, "end": 10, "dead_air": False, "repeated": False},
            {"start": 10, "end": 20, "dead_air": True},
        ]
        result = qa.retention_qa(_valid_video(), segments)
        self.assertEqual(result["verdict"], "VERIFIED")
        self.assertIsNotNone(result["predicted_risk"])
        self.assertEqual(result["evidence_completeness"], 1.0)
        self.assertIn("dead_air", result["media_qa"])

    def test_empty_analytics_source_rejected(self):
        segments = [{"start": 0, "end": 10}]
        with self.assertRaises(ValueError):
            qa.retention_qa(_valid_video(), segments, analytics_source="")

    def test_measured_retention_stays_none(self):
        segments = [{"start": 0, "end": 10}]
        result = qa.retention_qa(
            _valid_video(), segments, analytics_source="youtube_analytics"
        )
        self.assertIsNone(result["measured_retention"])


class TestBgmVariationReportHardening(unittest.TestCase):

    def _make_runs(self, tmp, n_seeds=2, runs_per_seed=2, **run_overrides):
        runs = []
        for seed in range(n_seeds):
            for r in range(runs_per_seed):
                audio = _write_dummy_audio(tmp, f"audio_seed{seed}_run{r}.wav")
                run = {
                    "seed": seed,
                    "audio_path": str(audio),
                    "license_documented": True,
                    "voice_intelligibility": True,
                    "clipping": False,
                }
                run.update(run_overrides)
                runs.append(run)
        return runs

    def test_nan_similarity_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._make_runs(Path(tmp))
            result = qa.bgm_variation_report(
                runs, similarity_fn=lambda a, b: float("nan")
            )
            self.assertEqual(result["status"], "FAIL")

    def test_similarity_out_of_range_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._make_runs(Path(tmp))
            result = qa.bgm_variation_report(
                runs, similarity_fn=lambda a, b: 1.5
            )
            self.assertEqual(result["status"], "FAIL")

    def test_single_run_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            audio = _write_dummy_audio(Path(tmp), "single.wav")
            runs = [{
                "seed": 1,
                "audio_path": str(audio),
                "license_documented": True,
                "voice_intelligibility": True,
                "clipping": False,
            }]
            result = qa.bgm_variation_report(
                runs, similarity_fn=lambda a, b: 0.5
            )
            self.assertEqual(result["status"], "FAIL")
            self.assertTrue(any("fewer than 2" in e for e in result["errors"]))

    def test_single_seed_multiple_runs_fails_variation(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._make_runs(Path(tmp), n_seeds=1, runs_per_seed=2)
            result = qa.bgm_variation_report(
                runs, similarity_fn=lambda a, b: 0.5
            )
            self.assertEqual(result["status"], "FAIL")
            self.assertTrue(
                any("fewer than 2 distinct seeds" in e for e in result["errors"])
            )

    def test_missing_license_metadata_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._make_runs(Path(tmp))
            del runs[0]["license_documented"]
            result = qa.bgm_variation_report(
                runs, similarity_fn=lambda a, b: 0.5
            )
            self.assertEqual(result["status"], "FAIL")
            self.assertTrue(any("license" in e.lower() for e in result["errors"]))

    def test_missing_voice_metadata_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._make_runs(Path(tmp))
            del runs[0]["voice_intelligibility"]
            result = qa.bgm_variation_report(
                runs, similarity_fn=lambda a, b: 0.5
            )
            self.assertEqual(result["status"], "FAIL")

    def test_missing_clipping_metadata_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._make_runs(Path(tmp))
            del runs[0]["clipping"]
            result = qa.bgm_variation_report(
                runs, similarity_fn=lambda a, b: 0.5
            )
            self.assertEqual(result["status"], "FAIL")

    def test_all_seed_pairs_compared(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._make_runs(Path(tmp), n_seeds=3, runs_per_seed=1)
            # 3 seeds, 1 run each: reproducibility fails, but all pairs should be compared
            compared = []

            def sim_fn(a, b):
                compared.append((a, b))
                return 0.5

            result = qa.bgm_variation_report(runs, similarity_fn=sim_fn)
            # 3 seeds -> 3 pairs
            self.assertEqual(len(compared), 3)

    def test_valid_two_seeds_two_runs_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._make_runs(Path(tmp))
            result = qa.bgm_variation_report(
                runs, similarity_fn=lambda a, b: 0.5
            )
            self.assertEqual(result["status"], "PASS")
            self.assertTrue(result["same_seed_reproducible"])
            self.assertIsNotNone(result["different_seed_similarity"])
            self.assertTrue(result["licensing_documented"])
            self.assertTrue(result["voice_intelligibility"])
            self.assertFalse(result["clipping_detected"])

    def test_symlink_audio_path_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            real = _write_dummy_audio(tmp, "real.wav")
            link = tmp / "link.wav"
            link.symlink_to(real)
            runs = [{
                "seed": 1,
                "audio_path": str(link),
                "license_documented": True,
                "voice_intelligibility": True,
                "clipping": False,
            }]
            with self.assertRaises(ValueError):
                qa.bgm_variation_report(runs, similarity_fn=lambda a, b: 0.5)

    def test_hash_fn_exception_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._make_runs(Path(tmp))

            def bad_hash(path):
                raise RuntimeError("hash failed")

            result = qa.bgm_variation_report(runs, hash_fn=bad_hash,
                                             similarity_fn=lambda a, b: 0.5)
            self.assertEqual(result["status"], "FAIL")
            self.assertTrue(any("hash_fn" in e for e in result["errors"]))

    def test_hash_fn_returns_empty_string_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._make_runs(Path(tmp))

            def empty_hash(path):
                return ""

            result = qa.bgm_variation_report(runs, hash_fn=empty_hash,
                                             similarity_fn=lambda a, b: 0.5)
            self.assertEqual(result["status"], "FAIL")


class TestWriteOutputsHardening(unittest.TestCase):

    def test_nan_in_report_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = {"status": "PASS", "score": float("nan")}
            with self.assertRaises(ValueError):
                qa.write_outputs(report, out_dir=Path(tmp) / "out")

    def test_inf_in_manifest_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = {"status": "PASS"}
            manifest = {"value": float("inf")}
            with self.assertRaises(ValueError):
                qa.write_outputs(report, out_dir=Path(tmp) / "out", manifest=manifest)

    def test_secrets_redacted(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = {
                "status": "PASS",
                "api_key": "sk-" "abcdefghijklmnopqrstuvwxyz123456",
                "nested": {"password": "hunter2"},
                "normal": "hello",
            }
            result = qa.write_outputs(report, out_dir=Path(tmp) / "out")
            report_path = Path(result["report_file"])
            written = report_path.read_text(encoding="utf-8")
            self.assertNotIn("sk-" "abcdefghijklmnopqrstuvwxyz123456", written)
            self.assertNotIn("hunter2", written)
            self.assertIn("[REDACTED]", written)
            self.assertIn("hello", written)

    def test_symlink_outdir_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            real = Path(tmp) / "real"
            real.mkdir()
            link = Path(tmp) / "link"
            link.symlink_to(real, target_is_directory=True)
            with self.assertRaises(OSError):
                qa.write_outputs({"status": "PASS"}, out_dir=link)

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            out.mkdir()
            # Pre-create a file with the same name pattern
            # We can't predict the timestamp, so just verify that a second call
            # with the same report produces different filenames.
            r1 = qa.write_outputs({"status": "PASS"}, out_dir=out)
            r2 = qa.write_outputs({"status": "PASS"}, out_dir=out)
            self.assertNotEqual(r1["report_file"], r2["report_file"])
            self.assertTrue(Path(r1["report_file"]).exists())
            self.assertTrue(Path(r2["report_file"]).exists())

    def test_valid_case_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            report = {"status": "PASS", "note": "test"}
            manifest = {"status": "PASS", "manifest": []}
            result = qa.write_outputs(report, out_dir=out, manifest=manifest)
            self.assertIn("report_file", result)
            self.assertIn("manifest_file", result)
            self.assertIn("summary_file", result)
            self.assertTrue(Path(result["report_file"]).exists())
            self.assertTrue(Path(result["manifest_file"]).exists())
            self.assertTrue(Path(result["summary_file"]).exists())

    def test_non_dict_report_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(TypeError):
                qa.write_outputs("not a dict", out_dir=Path(tmp) / "out")

    def test_non_dict_manifest_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(TypeError):
                qa.write_outputs(
                    {"status": "PASS"},
                    out_dir=Path(tmp) / "out",
                    manifest="not a dict",
                )

    def test_summary_status_allowlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            result = qa.write_outputs({"status": "WEIRD"}, out_dir=out)
            summary_path = Path(result["summary_file"])
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "UNKNOWN")

    def test_no_partial_files_on_validation_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            report = {"status": "PASS", "bad": float("nan")}
            with self.assertRaises(ValueError):
                qa.write_outputs(report, out_dir=out)
            # No files should have been written
            self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
```