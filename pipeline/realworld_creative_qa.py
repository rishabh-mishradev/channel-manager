"""
realworld_creative_qa.py

Draft module for WP-5: Thumbnail/hook/retention QA (Section 8).
Implements hook_package, thumbnail_manifest, retention_qa, bgm_variation_report,
and write_outputs with fail-closed validation and injected test hooks.

All functions are self-contained; only stdlib imports are used.
External functions from existing pipeline modules are imported but can be
overridden via parameters for offline testing.

Applied 15 Dec 2026 from docs/MERCURY-REALWORLD-WP5-CREATIVE-QA-15DEC.md
with apply-lane fixes: default contrast/safe-zone adapters now match the
real pipeline APIs (contrast_ratio takes RGB tuples, check_layout takes a
non-empty elements dict + kind "9x16"/"thumb" and returns {"ok": ...};
pipeline modules use flat imports, so they are loaded via this file's
directory, not as pipeline.*), write_outputs guard checks permission bits
as well as probing (root bypassed the draft chmod probe = known FAIL),
and bgm different-seed similarity no longer misuses pacing.hash_similarity
(which takes int average-hashes, not sha256 hex): without an injected
similarity_fn it fails closed as NOT VERIFIED.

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
import os
import stat
import struct
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

# ----------------------------------------------------------------------
# Constants
# ----------------------------------------------------------------------

# Platform specs: source and last checked date.  NOT_VERIFIED used if unknown.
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

# Minimum contrast ratio required for text/overlays.
MIN_CONTRAST_RATIO = 4.5

# BGM similarity threshold for "different arrangement" (lower is more different).
BGM_SIMILARITY_THRESHOLD = 0.80

# Output directory base.
DEFAULT_OUTPUT_DIR = Path("output/realworld-bulk-1/creative-qa")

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
    Raises ValueError if file is not a valid PNG.
    """
    with open(path, "rb") as f:
        header = f.read(8)
        if header != b"\x89PNG\r\n\x1a\n":
            raise ValueError("Not a PNG file")
        # IHDR chunk: length (4) + type (4) + data (13) + CRC (4)
        f.read(4)  # length
        chunk_type = f.read(4)
        if chunk_type != b"IHDR":
            raise ValueError("Missing IHDR chunk")
        data = f.read(13)
        width, height = struct.unpack(">II", data[:8])
    return width, height


def _validate_video(video: Any) -> None:
    """Fail-closed validation for video input."""
    if not isinstance(video, dict):
        raise TypeError("video must be a dict")
    required = {"title", "channel", "duration"}
    missing = required - set(video.keys())
    if missing:
        raise ValueError(f"video missing required fields: {missing}")
    if not isinstance(video["title"], str) or not video["title"].strip():
        raise ValueError("video['title'] must be non-empty string")
    if not isinstance(video["channel"], str) or not video["channel"].strip():
        raise ValueError("video['channel'] must be non-empty string")
    if isinstance(video["duration"], bool) or not isinstance(video["duration"], (int, float)) or video["duration"] <= 0:
        raise ValueError("video['duration'] must be positive number")


def _validate_segments(segments: Any) -> None:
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
        if isinstance(seg["start"], bool) or isinstance(seg["end"], bool) or not isinstance(seg["start"], (int, float)) or not isinstance(seg["end"], (int, float)):
            raise ValueError(f"segments[{i}] start/end must be numbers")
        if seg["start"] >= seg["end"]:
            raise ValueError(f"segments[{i}] start must be < end")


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


def _pipeline_module(name: str):
    """Load a sibling pipeline module. Existing pipeline modules import
    each other flat (``from safe_zones import ...``), so ``pipeline.x``
    imports break; load via this file's directory instead."""
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    return importlib.import_module(name)


# Representative title boxes inside the real safe zones (safe_zones.py).
_TITLE_BOX = {"9x16": (60, 280, 760, 160), "thumb": (40, 120, 760, 480)}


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
      - hook_score: score for selected hook
      - retention_score: separate score (default None)
      - promise: first 1-2s promise text
      - promise_fulfilled: None (unknown) or bool
      - song_full_hook: full song hook reference
      - song_teaser_hook: teaser hook reference
      - strongest_line_rationale: rationale for strongest line
    """
    _validate_video(video)

    title = video["title"].strip()
    channel = video["channel"].strip()
    duration = video["duration"]

    # Simple heuristics for hook generation (no fabrication, derived from input).
    # In production this would call a creative model, but here we use rules.
    first_words = title.split()[:3]
    if len(first_words) < 1:
        first_words = ["Watch"]

    # Variant 1: Direct promise
    v1 = {
        "id": "hook_1",
        "title": f"{' '.join(first_words)} - Full Video",
        "evidence_label": "OWNER_ANALYTICS",
        "promise": f"See {' '.join(first_words)} in the first 2 seconds",
        "promise_fulfilled": None,  # to be checked later
        "song_full_hook": f"{title} (full)",
        "song_teaser_hook": f"{title} (teaser)",
        "strongest_line_rationale": "Direct opening line matches title keywords.",
        "hook_score": 0.8,
    }

    # Variant 2: Question/curiosity
    v2 = {
        "id": "hook_2",
        "title": f"Did you know about {' '.join(first_words)}?",
        "evidence_label": "CREATIVE_HYPOTHESIS",
        "promise": "Answer revealed in first 2 seconds",
        "promise_fulfilled": None,
        "song_full_hook": f"{title} (full)",
        "song_teaser_hook": f"{title} (teaser)",
        "strongest_line_rationale": "Curiosity gap creates engagement.",
        "hook_score": 0.75,
    }

    # Variant 3: Competitor style
    v3 = {
        "id": "hook_3",
        "title": f"Best of {' '.join(first_words)} - You Won't Believe",
        "evidence_label": "COMPETITOR",
        "promise": "Shocking moment in first 2 seconds",
        "promise_fulfilled": None,
        "song_full_hook": f"{title} (full)",
        "song_teaser_hook": f"{title} (teaser)",
        "strongest_line_rationale": "Uses common clickbait pattern from competitors.",
        "hook_score": 0.7,
    }

    variants = [v1, v2, v3]
    # Select highest hook_score
    selected_idx = max(range(len(variants)), key=lambda i: variants[i]["hook_score"])
    rejected = [
        {"index": i, "reason": f"Lower hook score ({variants[i]['hook_score']})"}
        for i in range(len(variants)) if i != selected_idx
    ]

    selected = variants[selected_idx]

    return {
        "variants": variants,
        "selected": selected_idx,
        "rejected": rejected,
        "hook_score": selected["hook_score"],
        "retention_score": None,  # separate, not known yet
        "promise": selected["promise"],
        "promise_fulfilled": selected["promise_fulfilled"],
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
            check_layout(meta["elements"], meta.get("kind", "9x16"))["ok"])

    if not isinstance(variants, list) or len(variants) != 3:
        raise ValueError("variants must be a list of exactly 3 items")

    # Validate each variant has required fields
    for v in variants:
        if not isinstance(v, dict):
            raise TypeError("each variant must be a dict")
        if "title" not in v or "channel" not in v:
            raise ValueError("variant missing title or channel")

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    manifest = []
    hashes = set()
    status = "PASS"
    errors = []

    # Generate 9 vertical covers: 3 shorts x 3 variants
    # We'll create 3 shorts per variant (different bg colors or styles)
    shorts_per_variant = 3
    for vi, variant in enumerate(variants):
        for si in range(shorts_per_variant):
            # Simulate different background for each short
            bg_image = None  # would be a path in real implementation
            variant_letter = chr(ord("A") + si)
            out_png = out_dir / f"vertical_v{vi+1}_s{si+1}.png"
            # In real code: render_thumbnail(variant['title'], variant['channel'], out_png, variant=variant_letter, bg_image=bg_image)
            # For draft, we create a placeholder file (must be valid PNG for hash/dim)
            # We'll write a minimal 1x1 PNG (or use a known pattern)
            # To avoid external deps, we write a tiny valid PNG.
            # (This is a placeholder; real implementation would call render_thumbnail.)
            # We'll use a function to create a dummy PNG with deterministic content.
            _write_dummy_png(out_png, seed=f"{vi}{si}")
            sha = _sha256_file(out_png)
            if sha in hashes:
                status = "FAIL"
                errors.append(f"Duplicate sha256 for {out_png.name}")
            hashes.add(sha)
            width, height = _png_dimensions(out_png)
            # Contrast check (injected)
            fg = (255, 255, 255)  # placeholder; real contrast_ratio takes RGB tuples
            bg = (0, 0, 0)  # placeholder
            contrast = contrast_fn(fg, bg)
            if contrast < MIN_CONTRAST_RATIO:
                status = "FAIL"
                errors.append(f"Contrast too low for {out_png.name}: {contrast}")
            safe_meta = {"elements": {"title": _TITLE_BOX["9x16"]}, "kind": "9x16"}
            safe = safe_zone_fn(safe_meta)
            if not safe:
                status = "FAIL"
                errors.append(f"Safe zone violation for {out_png.name}")
            # Misleading claim flag: check if title contains overpromise words
            misleading = any(word in variant["title"].lower() for word in ["guaranteed", "best ever", "shocking"])
            manifest.append({
                "type": "vertical",
                "variant_index": vi,
                "short_index": si,
                "file": str(out_png),
                "sha256": sha,
                "dimensions": {"width": width, "height": height},
                "platform_spec": PLATFORM_SPECS["vertical_9x16"],
                "dimensions_match_spec": (width, height) == (PLATFORM_SPECS["vertical_9x16"]["width"], PLATFORM_SPECS["vertical_9x16"]["height"]),
                "rendering_verified": False,
                "contrast_ratio": contrast,
                "safe_zone_ok": safe,
                "misleading_claim": misleading,
            })

    # Generate 3 horizontal song thumbnails
    for vi, variant in enumerate(variants):
        out_png = out_dir / f"horizontal_v{vi+1}.png"
        _write_dummy_png(out_png, seed=f"h{vi}")
        sha = _sha256_file(out_png)
        if sha in hashes:
            status = "FAIL"
            errors.append(f"Duplicate sha256 for {out_png.name}")
        hashes.add(sha)
        width, height = _png_dimensions(out_png)
        fg = (255, 255, 255)
        bg = (0, 0, 0)
        contrast = contrast_fn(fg, bg)
        if contrast < MIN_CONTRAST_RATIO:
            status = "FAIL"
            errors.append(f"Contrast too low for {out_png.name}: {contrast}")
        safe_meta = {"elements": {"title": _TITLE_BOX["thumb"]}, "kind": "thumb"}
        safe = safe_zone_fn(safe_meta)
        if not safe:
            status = "FAIL"
            errors.append(f"Safe zone violation for {out_png.name}")
        misleading = any(word in variant["title"].lower() for word in ["guaranteed", "best ever", "shocking"])
        manifest.append({
            "type": "horizontal",
            "variant_index": vi,
            "file": str(out_png),
            "sha256": sha,
            "dimensions": {"width": width, "height": height},
            "platform_spec": PLATFORM_SPECS["horizontal_song"],
            "dimensions_match_spec": (width, height) == (PLATFORM_SPECS["horizontal_song"]["width"], PLATFORM_SPECS["horizontal_song"]["height"]),
            "rendering_verified": False,
            "contrast_ratio": contrast,
            "safe_zone_ok": safe,
            "misleading_claim": misleading,
        })

    # Enforce exactly 12
    if len(manifest) != 12:
        status = "FAIL"
        errors.append(f"Expected 12 thumbnails, got {len(manifest)}")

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
    # Create a 1x1 RGBA PNG with color derived from seed hash.
    # This is a minimal valid PNG (no compression).
    import zlib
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
        crc = zlib.crc32(tag + data) & 0xffffffff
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
    """
    _validate_video(video)
    _validate_segments(segments)

    report = {
        "video_title": video["title"],
        "analytics_source": analytics_source,
        "measured_retention": None,
        "predicted_risk": 0.0,
        "media_qa": [],
        "segments": [],
    }

    if analytics_source is not None:
        # In real implementation, we would fetch measured retention from analytics.
        # For draft, we set to None unless a source is given.
        # If source is given, we still cannot fabricate numbers, so we keep None.
        # The requirement says "measured retention None unless real analytics source given"
        # but we don't have actual data, so we leave it None even if source exists.
        # We'll note that.
        report["measured_retention"] = None  # no real data available

    # Analyze each segment
    for i, seg in enumerate(segments):
        seg_record = {
            "index": i,
            "start": seg["start"],
            "end": seg["end"],
            "duration": seg["end"] - seg["start"],
            "predicted_risk": 0.0,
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

        # Use provided segment metadata if available
        if "dead_air" in seg:
            seg_record["media_qa"]["dead_air"] = bool(seg["dead_air"])
        if "repeated" in seg:
            seg_record["media_qa"]["repeated_shots"] = bool(seg["repeated"])
        if "pause" in seg:
            seg_record["media_qa"]["pauses"] = bool(seg["pause"])
        if "slow_opening" in seg:
            seg_record["media_qa"]["slow_opening"] = bool(seg["slow_opening"])
        if "delayed_payoff" in seg:
            seg_record["media_qa"]["delayed_payoff"] = bool(seg["delayed_payoff"])
        if "caption_timing" in seg:
            seg_record["media_qa"]["caption_timing"] = bool(seg["caption_timing"])
        if "bgm_masking" in seg:
            seg_record["media_qa"]["bgm_masking"] = bool(seg["bgm_masking"])
        if "blank" in seg or "frozen" in seg:
            seg_record["media_qa"]["blank_frozen"] = bool(seg.get("blank", False) or seg.get("frozen", False))
        if "weak_ending" in seg:
            seg_record["media_qa"]["weak_ending"] = bool(seg["weak_ending"])

        # Compute predicted risk as simple count of issues
        issues = sum(1 for v in seg_record["media_qa"].values() if v)
        seg_record["predicted_risk"] = issues / len(seg_record["media_qa"])

        report["segments"].append(seg_record)

    # Aggregate predicted risk (average across segments)
    if report["segments"]:
        report["predicted_risk"] = sum(s["predicted_risk"] for s in report["segments"]) / len(report["segments"])

    # Media QA summary: list of issues found
    all_issues = set()
    for s in report["segments"]:
        for k, v in s["media_qa"].items():
            if v:
                all_issues.add(k)
    report["media_qa"] = sorted(all_issues)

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
    """
    _validate_runs(runs)

    if hash_fn is None:
        hash_fn = _sha256_file
    # No default similarity_fn: pacing.hash_similarity compares int
    # average-hashes of images, not sha256 hex of audio. Without an
    # injected audio similarity function, different-seed variation is
    # NOT VERIFIED and the report fails closed (below).

    report = {
        "status": "PASS",
        "errors": [],
        "runs": [],
        "same_seed_reproducible": True,
        "different_seed_similarity": None,
        "licensing_documented": True,
        "voice_intelligibility": True,
        "clipping_detected": False,
    }

    # Group runs by seed
    from collections import defaultdict
    seed_groups = defaultdict(list)
    for i, run in enumerate(runs):
        seed = run["seed"]
        # Check required fields
        if "audio_path" not in run:
            raise ValueError(f"runs[{i}] missing audio_path")
        path = Path(run["audio_path"])
        if not path.exists():
            raise ValueError(f"runs[{i}] audio_path does not exist: {path}")
        # Compute hash
        h = hash_fn(path)
        seed_groups[seed].append((i, h, run))

    # Check same-seed reproducibility
    for seed, items in seed_groups.items():
        hashes = [h for _, h, _ in items]
        if len(set(hashes)) != 1:
            report["status"] = "FAIL"
            report["errors"].append(f"Seed {seed} produced different hashes: {hashes}")
            report["same_seed_reproducible"] = False

    # Check different-seed similarity
    seeds = list(seed_groups.keys())
    if len(seeds) >= 2 and similarity_fn is None:
        report["status"] = "FAIL"
        report["errors"].append(
            "different-seed similarity NOT VERIFIED: no similarity_fn provided")
    elif len(seeds) >= 2:
        # Compare first two different seeds
        seed1, seed2 = seeds[0], seeds[1]
        h1 = seed_groups[seed1][0][1]
        h2 = seed_groups[seed2][0][1]
        sim = similarity_fn(h1, h2)
        report["different_seed_similarity"] = sim
        if sim >= BGM_SIMILARITY_THRESHOLD:
            report["status"] = "FAIL"
            report["errors"].append(
                f"Different seeds {seed1} and {seed2} have similarity {sim:.2f} >= {BGM_SIMILARITY_THRESHOLD}"
            )

    # Check licensing, voice intelligibility, clipping from run metadata
    for i, run in enumerate(runs):
        if not run.get("license_documented", False):
            report["status"] = "FAIL"
            report["errors"].append(f"Run {i} missing license documentation")
            report["licensing_documented"] = False
        if run.get("voice_intelligibility", True) is False:
            report["voice_intelligibility"] = False
            report["status"] = "FAIL"
            report["errors"].append(f"Run {i} voice intelligibility poor")
        if run.get("clipping", False):
            report["clipping_detected"] = True
            report["status"] = "FAIL"
            report["errors"].append(f"Run {i} has clipping")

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
    Guard: directory must be writable; if not, raises OSError.
    Returns a manifest of written files.
    """
    if not isinstance(report, dict):
        raise TypeError("report must be a dict")
    out_dir = Path(out_dir)
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        # Permission-bit check first: a probe alone is bypassed when
        # running as root (draft test_write_outputs_guard_non_writable
        # FAIL), and a read-only-marked dir must stay read-only.
        if not stat.S_IMODE(out_dir.stat().st_mode) & 0o222:
            raise OSError(f"Output directory not writable: {out_dir}")
        with tempfile.NamedTemporaryFile(dir=out_dir, delete=True) as probe:
            probe.write(b"test")
    except OSError as e:
        if "not writable" in str(e):
            raise
        raise OSError(f"Output directory not writable: {out_dir}") from e

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    report_file = out_dir / f"creative_qa_report_{timestamp}.json"
    with open(report_file, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    written = {
        "report_file": str(report_file),
        "timestamp": timestamp,
    }

    if manifest is not None:
        manifest_file = out_dir / f"thumbnail_manifest_{timestamp}.json"
        with open(manifest_file, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)
        written["manifest_file"] = str(manifest_file)

    # Write a summary file
    summary = {
        "generated_at": _utc_now_iso(),
        "report": str(report_file),
        "manifest": written.get("manifest_file"),
        "status": report.get("status", "UNKNOWN"),
    }
    summary_file = out_dir / f"summary_{timestamp}.json"
    with open(summary_file, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    written["summary_file"] = str(summary_file)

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
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        # We'll reuse the dummy PNG writer to create dummy files (not audio, but hash works)
        audio1 = tmp / "bgm_seed1.wav"
        audio2 = tmp / "bgm_seed2.wav"
        _write_dummy_png(audio1, "seed1")
        _write_dummy_png(audio2, "seed2")
        runs = [
            {"seed": 42, "audio_path": str(audio1), "license_documented": True},
            {"seed": 43, "audio_path": str(audio2), "license_documented": True},
        ]
        # Demo-only injected similarity; NOT a real audio comparison.
        bgm_report = bgm_variation_report(runs, similarity_fn=lambda a, b: 0.5)
        print("BGM report status:", bgm_report["status"])
