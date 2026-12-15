"""
realworld_analytics.py
Strict analytics pipeline for Rishabh's Channel Manager.
Self-contained, stdlib only. No network, no posting.

Applied 15 Dec 2026 from docs/MERCURY-REALWORLD-WP4-ANALYTICS-15DEC.md
with apply-lane fixes: wrong/mixed-channel records now raise ValueError
(draft test_wrong_channel FAIL), write_outputs validates channel and uses
Path.is_relative_to (draft startswith prefix guard was bypassable via a
sibling dir), short CSV rows error instead of crashing on None title,
export dates validated, future-dated records excluded from windows,
weak3 ordered weakest-first, dedupe reports the real CSV row number.
NOT VERIFIED: no real platform analytics export has been parsed yet.
"""

from __future__ import annotations

import csv
import hashlib
import io
import math
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# ----------------------------------------------------------------------
# Constants
# ----------------------------------------------------------------------
ALLOWED_CHANNELS = {"snapbakchod", "framewala", "ramtech"}
ALLOWED_PLATFORMS = {"youtube", "instagram"}

MAX_TEXT_SIZE = 1_000_000  # 1 MB
MAX_ROWS = 10_000

EXPECTED_COLUMNS = [
    "title", "views", "reach", "likes", "comments",
    "shares", "saves", "retention", "avg_percentage_viewed",
]

# Confidence levels
CONFIDENCE_LOW = "LOW_SAMPLE"
CONFIDENCE_PRELIMINARY = "preliminary"
CONFIDENCE_STRONG = "stronger"
CONFIDENCE_NO_DATA = "DATA_NOT_PROVIDED"

# ----------------------------------------------------------------------
# Helper functions
# ----------------------------------------------------------------------
def _safe_float(value: Any) -> Tuple[Optional[float], Optional[str]]:
    """
    Convert value to float. Returns (float, None) on success,
    (None, error_message) on failure.
    Empty string, missing, invalid, negative, NaN, inf -> None + error.
    Actual 0 stays 0.
    """
    if value is None or isinstance(value, bool):
        return None, "missing value" if value is None else "boolean is not a number"
    if isinstance(value, str):
        s = value.strip()
        if s == "":
            return None, "empty string"
        try:
            f = float(s)
        except ValueError:
            return None, f"invalid number: {value!r}"
    elif isinstance(value, (int, float)):
        f = float(value)
    else:
        return None, f"unsupported type: {type(value).__name__}"

    if math.isnan(f):
        return None, "NaN"
    if math.isinf(f):
        return None, "infinity"
    if f < 0:
        return None, f"negative value: {f}"
    return f, None

def _validate_row(row: Dict[str, str], row_num: int) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """
    Validate a single CSV row. Returns (record, error) or (None, error).
    """
    # Check required columns present
    missing_cols = [c for c in EXPECTED_COLUMNS if c not in row]
    if missing_cols:
        return None, f"row {row_num}: missing columns {missing_cols}"

    if None in row:
        return None, f"row {row_num}: too many fields"
    raw_title = row.get("title")
    title = raw_title.strip() if isinstance(raw_title, str) else ""
    if not title:
        return None, f"row {row_num}: empty title"

    record: Dict[str, Any] = {
        "title": title,
        "views": None,
        "reach": None,
        "likes": None,
        "comments": None,
        "shares": None,
        "saves": None,
        "retention": None,
        "avg_percentage_viewed": None,
    }

    # Numeric fields
    for field in ["views", "reach", "likes", "comments", "shares", "saves", "retention", "avg_percentage_viewed"]:
        val, err = _safe_float(row.get(field))
        if err:
            # For views/reach we require valid; for others we can set None but still error
            record[field] = None
            # We'll collect error but continue? Requirement: missing/invalid -> None + error entry.
            # We'll return error immediately? Better to collect all errors? We'll return first error.
            # But we want to record error entry. We'll return error and discard row.
            # Actually we need to add error to errors list, not fail whole parse.
            # So we'll return (None, error) and caller adds to errors.
            return None, f"row {row_num}: field '{field}' error: {err}"
        record[field] = val

    # Ensure views and reach are separate; no substitution.
    # If views is None, row already rejected. So no need to check.

    return record, None

def _dedupe_records(records: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Dedupe by title. Returns (unique_records, duplicate_error_list).
    """
    seen = set()
    unique = []
    dup_errors = []
    for idx, rec in enumerate(records):
        title = rec["title"]
        if title in seen:
            dup_errors.append({
                "row": rec.get("_row", idx + 2),
                "error": f"duplicate title: {title}"
            })
        else:
            seen.add(title)
            unique.append(rec)
    return unique, dup_errors

def _compute_derived_metrics(record: Dict[str, Any], export_start: str, export_end: str) -> Dict[str, Any]:
    """
    Compute derived metrics for a single record.
    Only when denominator present >0 and all components present.
    Missing component -> None.
    """
    derived = {
        "engagement_by_views": None,
        "views_per_day": None,
        "comment_rate": None,
        "share_rate": None,
    }

    views = record.get("views")
    reach = record.get("reach")
    likes = record.get("likes")
    comments = record.get("comments")
    shares = record.get("shares")

    # views_per_day
    if views is not None and views > 0:
        # Need date range
        try:
            start = datetime.fromisoformat(export_start)
            end = datetime.fromisoformat(export_end)
            days = (end - start).days
            if days > 0:
                derived["views_per_day"] = views / days
        except (ValueError, TypeError):
            pass

    # engagement_by_views = (likes + comments + shares) / views
    if views is not None and views > 0 and likes is not None and comments is not None and shares is not None:
        derived["engagement_by_views"] = (likes + comments + shares) / views

    # comment_rate = comments / views
    if views is not None and views > 0 and comments is not None:
        derived["comment_rate"] = comments / views

    # share_rate = shares / views
    if views is not None and views > 0 and shares is not None:
        derived["share_rate"] = shares / views

    return derived

# ----------------------------------------------------------------------
# Public API
# ----------------------------------------------------------------------
def parse_csv_metrics_strict(
    text: str,
    *,
    channel: str,
    platform: str,
    source_id: str,
    file_name: str,
    file_sha256: str,
    export_start: str,
    export_end: str,
    imported_at: str,
) -> Dict[str, Any]:
    """
    Strictly parse CSV metrics text.

    Returns dict with keys:
      - source: metadata dict
      - records: list of valid records (each includes derived metrics)
      - errors: list of error dicts
    """
    # Validate channel/platform
    if channel not in ALLOWED_CHANNELS:
        raise ValueError(f"unsupported channel: {channel}")
    if platform not in ALLOWED_PLATFORMS:
        raise ValueError(f"unsupported platform: {platform}")

    try:
        _start = datetime.fromisoformat(export_start)
        _end = datetime.fromisoformat(export_end)
        datetime.fromisoformat(imported_at)
    except (ValueError, TypeError) as e:
        raise ValueError(f"invalid export/import date: {e}")
    if _end < _start:
        raise ValueError("export_end before export_start")

    # Input size caps
    if len(text) > MAX_TEXT_SIZE:
        raise ValueError("input text exceeds 1 MB limit")

    # Parse CSV
    try:
        reader = csv.DictReader(io.StringIO(text))
    except Exception as e:
        raise ValueError(f"CSV parsing failed: {e}")

    # Check header
    if not reader.fieldnames:
        raise ValueError("CSV has no header")

    reader.fieldnames = [str(c).strip().lstrip("\ufeff") for c in reader.fieldnames]

    # Validate header contains required columns
    missing = [c for c in EXPECTED_COLUMNS if c not in reader.fieldnames]
    if missing:
        raise ValueError(f"missing required columns: {missing}")

    records = []
    errors = []

    for row_num, row in enumerate(reader, start=2):  # start at 2 (1-indexed, header is 1)
        if row_num - 2 >= MAX_ROWS:
            errors.append({"row": row_num, "error": "max rows exceeded"})
            break

        rec, err = _validate_row(row, row_num)
        if err:
            errors.append({"row": row_num, "error": err})
            continue

        rec["_row"] = row_num  # temporary, removed after dedupe
        # Add metadata to record
        rec["channel"] = channel
        rec["platform"] = platform
        rec["source_id"] = source_id
        rec["file_name"] = file_name
        rec["file_sha256"] = file_sha256
        rec["export_start"] = export_start
        rec["export_end"] = export_end
        rec["imported_at"] = imported_at

        # Compute derived metrics
        derived = _compute_derived_metrics(rec, export_start, export_end)
        rec.update(derived)

        records.append(rec)

    # Dedupe
    unique_records, dup_errors = _dedupe_records(records)
    errors.extend(dup_errors)
    for rec in unique_records:
        rec.pop("_row", None)

    # Build source record
    source = {
        "source_id": source_id,
        "file_name": file_name,
        "file_sha256": file_sha256,
        "channel": channel,
        "platform": platform,
        "export_start": export_start,
        "export_end": export_end,
        "imported_at": imported_at,
        "record_count": len(unique_records),
        "error_count": len(errors),
    }

    return {
        "source": source,
        "records": unique_records,
        "errors": errors,
    }

def metrics_dictionary() -> Dict[str, Dict[str, Any]]:
    """
    Return definitions for all metrics, including derived ones.
    """
    return {
        "views": {
            "description": "Number of views",
            "type": "integer",
            "source": "platform export",
        },
        "reach": {
            "description": "Number of unique users reached",
            "type": "integer",
            "source": "platform export",
        },
        "likes": {
            "description": "Number of likes",
            "type": "integer",
            "source": "platform export",
        },
        "comments": {
            "description": "Number of comments",
            "type": "integer",
            "source": "platform export",
        },
        "shares": {
            "description": "Number of shares",
            "type": "integer",
            "source": "platform export",
        },
        "saves": {
            "description": "Number of saves",
            "type": "integer",
            "source": "platform export",
        },
        "retention": {
            "description": "Average retention rate (0-1)",
            "type": "float",
            "source": "platform export",
        },
        "avg_percentage_viewed": {
            "description": "Average percentage of video viewed",
            "type": "float",
            "source": "platform export",
        },
        "engagement_by_views": {
            "description": "(likes + comments + shares) / views",
            "type": "float",
            "formula": "(likes + comments + shares) / views",
            "source": "derived",
            "requires": ["views", "likes", "comments", "shares"],
        },
        "views_per_day": {
            "description": "views / number of days in export window",
            "type": "float",
            "formula": "views / days",
            "source": "derived",
            "requires": ["views", "export_start", "export_end"],
        },
        "comment_rate": {
            "description": "comments / views",
            "type": "float",
            "formula": "comments / views",
            "source": "derived",
            "requires": ["views", "comments"],
        },
        "share_rate": {
            "description": "shares / views",
            "type": "float",
            "formula": "shares / views",
            "source": "derived",
            "requires": ["views", "shares"],
        },
    }

def channel_deep_analysis(
    records: List[Dict[str, Any]],
    channel: str,
    *,
    today: str,
) -> Dict[str, Any]:
    """
    Perform deep analysis for a channel.

    Records must be from parse_csv_metrics_strict (or at least have required fields).
    """
    if channel not in ALLOWED_CHANNELS:
        raise ValueError(f"unsupported channel: {channel}")

    # Wrong/mixed-channel input is a caller bug: fail closed, never
    # silently filter another channel's records into an empty analysis.
    mismatched = sorted({str(r.get("channel")) for r in records
                         if not isinstance(r, dict) or r.get("channel") != channel})
    if mismatched:
        raise ValueError(
            f"records contain channel(s) {mismatched}, expected only {channel!r}")
    channel_records = list(records)

    # Split into windows based on export_end date relative to today
    today_dt = datetime.fromisoformat(today)

    # We'll use export_end as the record's date
    def record_date(rec: Dict[str, Any]) -> Optional[datetime]:
        try:
            return datetime.fromisoformat(rec["export_end"])
        except (KeyError, ValueError):
            return None

    # 28d primary: records with export_end within last 28 days
    # 90d secondary: within last 90 days
    primary_28d = []
    secondary_90d = []
    for rec in channel_records:
        d = record_date(rec)
        if d is None:
            continue
        age_days = (today_dt - d).days
        if 0 <= age_days <= 28:
            primary_28d.append(rec)
        if 0 <= age_days <= 90:
            secondary_90d.append(rec)

    # Sample confidence
    n = len(primary_28d)
    if n == 0:
        confidence = CONFIDENCE_NO_DATA
    elif n < 5:
        confidence = CONFIDENCE_LOW
    elif n < 10:
        confidence = CONFIDENCE_PRELIMINARY
    else:
        confidence = CONFIDENCE_STRONG

    # Helper to compute views_per_day for a record (fallback to None)
    def vpd(rec: Dict[str, Any]) -> Optional[float]:
        return rec.get("views_per_day")

    # Top3 / weak3 based on views_per_day (if available) else views
    # But we must not compare raw views when ages differ; we use views_per_day.
    def sort_key(rec: Dict[str, Any]) -> Tuple[float, float]:
        v = vpd(rec)
        if v is None:
            # fallback to views but flag
            return (rec.get("views") or 0.0), 0.0
        return v, (rec.get("views") or 0.0)

    sorted_records = sorted(primary_28d, key=sort_key, reverse=True)
    top3 = sorted_records[:3]
    weak3 = list(reversed(sorted_records[-3:])) if len(sorted_records) >= 3 else list(reversed(sorted_records))

    # Median views
    views_list = [r.get("views") for r in primary_28d if r.get("views") is not None]
    if views_list:
        views_list.sort()
        mid = len(views_list) // 2
        if len(views_list) % 2 == 0:
            median_views = (views_list[mid-1] + views_list[mid]) / 2
        else:
            median_views = views_list[mid]
    else:
        median_views = None

    # Format comparison: group by platform
    platforms = set(r.get("platform") for r in primary_28d)
    format_comparison = {}
    for p in platforms:
        p_recs = [r for r in primary_28d if r.get("platform") == p]
        p_views = [r.get("views") for r in p_recs if r.get("views") is not None]
        format_comparison[p] = {
            "count": len(p_recs),
            "avg_views": sum(p_views)/len(p_views) if p_views else None,
            "median_views": (sorted(p_views)[len(p_views)//2] if len(p_views) % 2
                             else (sorted(p_views)[len(p_views)//2 - 1] + sorted(p_views)[len(p_views)//2]) / 2)
                            if p_views else None,
        }

    # Generate findings
    findings = []

    # Finding: sample size
    if n == 0:
        findings.append({
            "finding": "No data provided for 28d window.",
            "supporting_record_ids": [],
            "sample_size": 0,
            "data_period": "28d",
            "missing_metric_count": 0,
            "confidence": CONFIDENCE_NO_DATA,
            "limitations": ["No records in window."],
            "recommended_action": "Provide data or extend window.",
        })
    else:
        # Top performer
        if top3:
            top = top3[0]
            findings.append({
                "finding": f"Top performer: {top['title']} with {top.get('views')} views and {vpd(top)} views/day.",
                "supporting_record_ids": [top.get("source_id", "")],
                "sample_size": n,
                "data_period": "28d",
                "missing_metric_count": sum(1 for k in ["views","reach","likes","comments","shares"] if top.get(k) is None),
                "confidence": confidence,
                "limitations": ["Uses views_per_day to normalize for age."],
                "recommended_action": "Analyze why this content performed well.",
            })

        # Weak performer
        if weak3:
            weak = weak3[0]
            findings.append({
                "finding": f"Weak performer: {weak['title']} with {weak.get('views')} views and {vpd(weak)} views/day.",
                "supporting_record_ids": [weak.get("source_id", "")],
                "sample_size": n,
                "data_period": "28d",
                "missing_metric_count": sum(1 for k in ["views","reach","likes","comments","shares"] if weak.get(k) is None),
                "confidence": confidence,
                "limitations": ["Uses views_per_day to normalize for age."],
                "recommended_action": "Review content quality or promotion.",
            })

        # Median views
        if median_views is not None:
            findings.append({
                "finding": f"Median views in 28d: {median_views}.",
                "supporting_record_ids": [r.get("source_id","") for r in primary_28d],
                "sample_size": n,
                "data_period": "28d",
                "missing_metric_count": sum(1 for r in primary_28d if r.get("views") is None),
                "confidence": confidence,
                "limitations": ["Median is robust to outliers."],
                "recommended_action": "Use as baseline for future targets.",
            })

        # Format comparison
        if len(format_comparison) > 1:
            # Compare platforms
            best_platform = max(format_comparison, key=lambda p: format_comparison[p]["avg_views"] or 0)
            findings.append({
                "finding": f"Platform {best_platform} has highest average views.",
                "supporting_record_ids": [r.get("source_id","") for r in primary_28d if r.get("platform") == best_platform],
                "sample_size": n,
                "data_period": "28d",
                "missing_metric_count": 0,
                "confidence": confidence,
                "limitations": ["Averages can be skewed by outliers."],
                "recommended_action": "Focus more on this platform if goal is reach.",
            })

    # Experiments (max 3)
    experiments = _generate_experiments(channel, primary_28d, confidence)

    # Build result
    analysis = {
        "channel": channel,
        "today": today,
        "primary_28d": {
            "records": primary_28d,
            "count": n,
            "confidence": confidence,
            "top3": top3,
            "weak3": weak3,
            "median_views": median_views,
            "format_comparison": format_comparison,
        },
        "secondary_90d": {
            "records": secondary_90d,
            "count": len(secondary_90d),
        },
        "findings": findings,
        "experiments": experiments,
    }
    return analysis

def _generate_experiments(channel: str, records: List[Dict[str, Any]], confidence: str) -> List[Dict[str, Any]]:
    """
    Generate up to 3 experiments, all IDEA_ONLY, one variable each.
    Evidence-linked or explicitly insufficient evidence.
    """
    experiments = []
    n = len(records)

    # Experiment 1: Thumbnail testing (if enough data)
    if n >= 5:
        experiments.append({
            "id": f"{channel}_exp1",
            "type": "IDEA_ONLY",
            "variable": "thumbnail_style",
            "hypothesis": "Changing thumbnail style will increase click-through rate and views.",
            "evidence": "Based on top performer analysis (if available).",
            "insufficient_evidence": False,
            "recommended_action": "A/B test two thumbnail styles.",
        })
    else:
        experiments.append({
            "id": f"{channel}_exp1",
            "type": "IDEA_ONLY",
            "variable": "thumbnail_style",
            "hypothesis": "Changing thumbnail style may affect views.",
            "evidence": "Insufficient data to link to performance.",
            "insufficient_evidence": True,
            "recommended_action": "Collect more data before testing.",
        })

    # Experiment 2: Posting time
    if n >= 10:
        experiments.append({
            "id": f"{channel}_exp2",
            "type": "IDEA_ONLY",
            "variable": "posting_time",
            "hypothesis": "Posting at different times may affect engagement.",
            "evidence": "Based on median views and platform comparison.",
            "insufficient_evidence": False,
            "recommended_action": "Test two different time slots.",
        })
    else:
        experiments.append({
            "id": f"{channel}_exp2",
            "type": "IDEA_ONLY",
            "variable": "posting_time",
            "hypothesis": "Posting time might influence reach.",
            "evidence": "Insufficient data to link.",
            "insufficient_evidence": True,
            "recommended_action": "Gather more data.",
        })

    # Experiment 3: Content format (short vs long)
    if n >= 10:
        experiments.append({
            "id": f"{channel}_exp3",
            "type": "IDEA_ONLY",
            "variable": "content_length",
            "hypothesis": "Shorter videos may have higher completion rates.",
            "evidence": "Based on retention and avg_percentage_viewed.",
            "insufficient_evidence": False,
            "recommended_action": "Create two versions of same topic.",
        })
    else:
        experiments.append({
            "id": f"{channel}_exp3",
            "type": "IDEA_ONLY",
            "variable": "content_length",
            "hypothesis": "Content length might affect retention.",
            "evidence": "Insufficient data to link.",
            "insufficient_evidence": True,
            "recommended_action": "Collect more data.",
        })

    return experiments[:3]  # max 3

def render_channel_report_md(analysis: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    """
    Render a Hinglish markdown report for the channel analysis.
    Returns (markdown_string, manifest_dict).
    """
    channel = analysis["channel"]
    primary = analysis["primary_28d"]
    secondary = analysis["secondary_90d"]
    findings = analysis["findings"]
    experiments = analysis["experiments"]

    lines = []
    lines.append(f"# Channel Analysis: {channel}")
    lines.append("")
    lines.append(f"**Today:** {analysis['today']}")
    lines.append(f"**Primary window (28d):** {primary['count']} records, confidence: {primary['confidence']}")
    lines.append(f"**Secondary window (90d):** {secondary['count']} records")
    lines.append("")

    # Findings
    lines.append("## Findings")
    lines.append("")
    for i, f in enumerate(findings, 1):
        lines.append(f"### Finding {i}")
        lines.append(f"- **Finding:** {f['finding']}")
        lines.append(f"- **Sample size:** {f['sample_size']}")
        lines.append(f"- **Confidence:** {f['confidence']}")
        lines.append(f"- **Missing metrics:** {f['missing_metric_count']}")
        lines.append(f"- **Limitations:** {', '.join(f['limitations'])}")
        lines.append(f"- **Recommended action:** {f['recommended_action']}")
        lines.append("")

    # Experiments
    lines.append("## Experiments (IDEA_ONLY)")
    lines.append("")
    for exp in experiments:
        lines.append(f"- **{exp['id']}**: variable={exp['variable']}, hypothesis={exp['hypothesis']}")
        lines.append(f"  - Evidence: {exp['evidence']}")
        lines.append(f"  - Insufficient evidence: {exp['insufficient_evidence']}")
        lines.append("")

    # Deliverable manifest
    manifest = {
        "output_dir": f"output/realworld-bulk-1/analytics/{channel}",
        "files": [
            {
                "name": f"{channel}_report.md",
                "description": "Channel deep analysis report",
                "format": "markdown",
            },
            {
                "name": f"{channel}_findings.json",
                "description": "Structured findings",
                "format": "json",
            },
            {
                "name": f"{channel}_experiments.json",
                "description": "Proposed experiments",
                "format": "json",
            },
        ],
    }

    return "\n".join(lines), manifest

def write_outputs(out_dir: str, analysis: Dict[str, Any], markdown: str) -> None:
    """
    Write report and structured outputs to out_dir.
    Includes path traversal guard.
    """
    if not isinstance(analysis, dict):
        raise TypeError("analysis must be a dict")
    channel = analysis.get("channel")
    if channel not in ALLOWED_CHANNELS:
        raise ValueError(f"unsupported channel: {channel}")
    if "findings" not in analysis or "experiments" not in analysis:
        raise ValueError("analysis missing findings/experiments")

    base = Path(out_dir).resolve()
    base.mkdir(parents=True, exist_ok=True)

    # Define file paths
    report_path = base / f"{channel}_report.md"
    findings_path = base / f"{channel}_findings.json"
    experiments_path = base / f"{channel}_experiments.json"

    # Guard: ensure all paths are within base
    for p in [report_path, findings_path, experiments_path]:
        if not p.resolve().is_relative_to(base):
            raise ValueError("path traversal attempt blocked")

    # Write markdown
    report_path.write_text(markdown, encoding="utf-8")

    # Write structured outputs (using json module)
    import json
    findings_path.write_text(json.dumps(analysis["findings"], indent=2, default=str), encoding="utf-8")
    experiments_path.write_text(json.dumps(analysis["experiments"], indent=2, default=str), encoding="utf-8")
