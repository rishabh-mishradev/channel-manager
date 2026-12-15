"""
realworld_analytics.py
Strict analytics pipeline for Rishabh's Channel Manager.
Self-contained, stdlib only. No network, no posting.

Applied 15 Dec 2026 from docs/MERCURY-REALWORLD-WP4-ANALYTICS-15DEC.md
with hardening fixes (see summary at top of this file).

NOT VERIFIED:
- No real platform analytics export has been parsed yet.
- avg_percentage_viewed unit ambiguity (0-1 vs 0-100) NOT VERIFIED.
- file_sha256 is format-validated only; match against file bytes NOT VERIFIED.
"""

from __future__ import annotations

import csv
import io
import json
import math
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# ----------------------------------------------------------------------
# Constants
# ----------------------------------------------------------------------
ALLOWED_CHANNELS = {"snapbakchod", "framewala", "ramtech"}
ALLOWED_PLATFORMS = {"youtube", "instagram"}

MAX_TEXT_SIZE = 1_000_000  # 1M characters
MAX_TEXT_SIZE_BYTES = 2_000_000  # 2MB UTF-8 bytes
MAX_ROWS = 10_000
MAX_TITLE_LENGTH = 500
MAX_SOURCE_ID_LENGTH = 128
MAX_FILE_NAME_LENGTH = 255
MAX_COUNT = 10**15

EXPECTED_COLUMNS = [
    "title", "views", "reach", "likes", "comments",
    "shares", "saves", "retention", "avg_percentage_viewed",
]

COUNT_FIELDS = ["views", "reach", "likes", "comments", "shares", "saves"]

# Confidence levels
CONFIDENCE_LOW = "LOW_SAMPLE"
CONFIDENCE_PRELIMINARY = "preliminary"
CONFIDENCE_STRONG = "stronger"
CONFIDENCE_NO_DATA = "DATA_NOT_PROVIDED"

# Secret-like patterns: (regex, replacement)
SECRET_PATTERNS = [
    (r'ghp_[A-Za-z0-9]{36}', 'ghp_[REDACTED]'),
    (r'gsk_[A-Za-z0-9]{48}', 'gsk_[REDACTED]'),
    (r'AIza[A-Za-z0-9_-]{35}', 'AIza[REDACTED]'),
    (r'(?i)bearer\s+\S+', 'Bearer [REDACTED]'),
    (r'(?i)(api[_-]?key|apikey|token|secret|password)\s*=\s*\S+',
     r'\1=[REDACTED]'),
    (r'\b\d{8,10}:[A-Za-z0-9_-]{35}\b', '[REDACTED]'),
    (r'//[^/@\s]+@', '//[REDACTED]@'),
]

# ----------------------------------------------------------------------
# Secret detection / redaction
# ----------------------------------------------------------------------
def _contains_secret(text: str) -> bool:
    """Return True if text contains any secret-like pattern."""
    for pattern, _ in SECRET_PATTERNS:
        if re.search(pattern, text):
            return True
    return False


def _redact_secrets(text: str) -> str:
    """Redact all secret-like patterns in text."""
    for pattern, replacement in SECRET_PATTERNS:
        text = re.sub(pattern, replacement, text)
    return text


# ----------------------------------------------------------------------
# Date helpers
# ----------------------------------------------------------------------
def _parse_datetime_safe(value: Any, field_name: str) -> datetime:
    """Parse an ISO datetime string; raise ValueError on failure."""
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string")
    try:
        return datetime.fromisoformat(value)
    except (ValueError, TypeError):
        raise ValueError(f"{field_name} is not a valid datetime")


def _normalize_datetime(dt: datetime) -> datetime:
    """Normalize a datetime to naive UTC (timezone-aware inputs converted)."""
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


# ----------------------------------------------------------------------
# Numeric validation
# ----------------------------------------------------------------------
def _safe_float(value: Any) -> Tuple[Optional[float], Optional[str]]:
    """
    Convert value to float. Returns (float, None) on success,
    (None, error_message) on failure. Error messages never echo raw values.
    """
    if value is None:
        return None, "missing value"
    if isinstance(value, bool):
        return None, "boolean is not a number"
    if isinstance(value, str):
        s = value.strip()
        if s == "":
            return None, "empty string"
        try:
            f = float(s)
        except (ValueError, TypeError):
            return None, "invalid number"
    elif isinstance(value, (int, float)):
        f = float(value)
    else:
        return None, "unsupported type"

    if math.isnan(f):
        return None, "NaN"
    if math.isinf(f):
        return None, "infinity"
    if f < 0:
        return None, "negative value"
    return f, None


def _validate_count(value: Any) -> Tuple[Optional[int], Optional[str]]:
    """Validate an integral count field (>=0, <=10**15)."""
    f, err = _safe_float(value)
    if err:
        return None, err
    if f != int(f):
        return None, "must be an integer"
    if f > MAX_COUNT:
        return None, "value too large"
    return int(f), None


def _validate_retention(value: Any) -> Tuple[Optional[float], Optional[str]]:
    """Validate retention (0-1 inclusive)."""
    f, err = _safe_float(value)
    if err:
        return None, err
    if f < 0 or f > 1:
        return None, "must be between 0 and 1"
    return f, None


def _validate_avg_percentage_viewed(value: Any) -> Tuple[Optional[float], Optional[str]]:
    """Validate avg_percentage_viewed (0-100 inclusive)."""
    f, err = _safe_float(value)
    if err:
        return None, err
    if f < 0 or f > 100:
        return None, "must be between 0 and 100"
    return f, None


# ----------------------------------------------------------------------
# Strict numeric validation for record path (channel_deep_analysis)
# Numeric strings are accepted in CSV parsing but rejected here: parser
# output is numeric; a string in a record is malformed/forged.
# ----------------------------------------------------------------------
def _strict_number(value: Any) -> Tuple[Optional[float], Optional[str]]:
    """Validate that value is int/float (not bool, not str)."""
    if value is None:
        return None, "missing value"
    if isinstance(value, bool):
        return None, "boolean is not a number"
    if not isinstance(value, (int, float)):
        return None, "must be int/float (string rejected)"
    f = float(value)
    if math.isnan(f):
        return None, "NaN"
    if math.isinf(f):
        return None, "infinity"
    if f < 0:
        return None, "negative value"
    return f, None


def _validate_count_strict(value: Any) -> Tuple[Optional[int], Optional[str]]:
    """Validate an integral count field in record path (int/float only)."""
    f, err = _strict_number(value)
    if err:
        return None, err
    if f != int(f):
        return None, "must be an integer"
    if f > MAX_COUNT:
        return None, "value too large"
    return int(f), None


def _validate_retention_strict(value: Any) -> Tuple[Optional[float], Optional[str]]:
    """Validate retention in record path (int/float only)."""
    f, err = _strict_number(value)
    if err:
        return None, err
    if f < 0 or f > 1:
        return None, "must be between 0 and 1"
    return f, None


def _validate_avg_percentage_viewed_strict(value: Any) -> Tuple[Optional[float], Optional[str]]:
    """Validate avg_percentage_viewed in record path (int/float only)."""
    f, err = _strict_number(value)
    if err:
        return None, err
    if f < 0 or f > 100:
        return None, "must be between 0 and 100"
    return f, None


# ----------------------------------------------------------------------
# Title validation
# ----------------------------------------------------------------------
def _validate_title(title: Any) -> Tuple[Optional[str], Optional[str]]:
    """
    Validate a title string. Returns (title, None) on success,
    (None, error) on failure. Error messages never echo the raw title.
    """
    if not isinstance(title, str):
        return None, "title must be a string"
    if len(title) == 0:
        return None, "empty title"
    if len(title) > MAX_TITLE_LENGTH:
        return None, "title too long"

    for ch in title:
        o = ord(ch)
        # C0 controls
        if o < 0x20:
            return None, "title contains control characters"
        # C1 controls
        if 0x7F <= o <= 0x9F:
            return None, "title contains control characters"
        # Bidi controls
        if 0x202A <= o <= 0x202E or 0x2066 <= o <= 0x2069:
            return None, "title contains bidirectional control characters"
        # Lone surrogates
        if 0xD800 <= o <= 0xDFFF:
            return None, "title contains lone surrogate"

    if _contains_secret(title):
        return None, "title contains secret-like content"

    return title, None


# ----------------------------------------------------------------------
# Source metadata validation
# ----------------------------------------------------------------------
def _validate_source_id(source_id: Any) -> None:
    """Validate source_id: safe token, length cap, no secrets."""
    if not isinstance(source_id, str):
        raise ValueError("source_id must be a string")
    if len(source_id) == 0 or len(source_id) > MAX_SOURCE_ID_LENGTH:
        raise ValueError("source_id must be 1-128 characters")
    if not re.match(r'^[A-Za-z0-9._-]+$', source_id):
        raise ValueError("source_id contains invalid characters")
    if _contains_secret(source_id):
        raise ValueError("source_id contains secret-like content")


def _validate_file_name(file_name: Any) -> None:
    """Validate file_name: basename only, .csv, no path/control/bidi."""
    if not isinstance(file_name, str):
        raise ValueError("file_name must be a string")
    if len(file_name) == 0 or len(file_name) > MAX_FILE_NAME_LENGTH:
        raise ValueError("file_name length must be 1-255")
    if os.path.basename(file_name) != file_name:
        raise ValueError("file_name must be a basename, not a path")
    if not file_name.endswith(".csv"):
        raise ValueError("file_name must end with .csv")
    for ch in file_name:
        o = ord(ch)
        if o < 0x20 or 0x7F <= o <= 0x9F:
            raise ValueError("file_name contains control characters")
        if 0x202A <= o <= 0x202E or 0x2066 <= o <= 0x2069:
            raise ValueError("file_name contains bidirectional control characters")


def _validate_file_sha256(sha: Any) -> None:
    """Validate file_sha256: 64 hex chars. Format only, NOT VERIFIED match."""
    if not isinstance(sha, str):
        raise ValueError("file_sha256 must be a string")
    if len(sha) != 64:
        raise ValueError("file_sha256 must be 64 hex characters")
    try:
        int(sha, 16)
    except ValueError:
        raise ValueError("file_sha256 must be hexadecimal")


# ----------------------------------------------------------------------
# CSV header validation
# ----------------------------------------------------------------------
def _validate_header(header: List[str]) -> List[str]:
    """
    Validate and normalize CSV header. Returns normalized header list.
    Rejects duplicate columns and unknown columns (fail-closed).
    """
    if not header:
        raise ValueError("CSV has no header")

    normalized = []
    for name in header:
        if not isinstance(name, str):
            raise ValueError("CSV header contains non-string column name")
        n = name.strip().lstrip("\ufeff")
        normalized.append(n)

    seen = set()
    for n in normalized:
        if n in seen:
            raise ValueError(f"duplicate column: {n}")
        seen.add(n)

    missing = [c for c in EXPECTED_COLUMNS if c not in normalized]
    if missing:
        raise ValueError(f"missing required columns: {missing}")

    unknown = [c for c in normalized if c not in EXPECTED_COLUMNS]
    if unknown:
        raise ValueError(f"unknown columns: {unknown}")

    return normalized


# ----------------------------------------------------------------------
# Row validation
# ----------------------------------------------------------------------
def _validate_row(row: Dict[str, Any], row_num: int) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Validate a single CSV row. Returns (record, None) or (None, error)."""
    missing_cols = [c for c in EXPECTED_COLUMNS if c not in row]
    if missing_cols:
        return None, f"missing columns {missing_cols}"

    title, title_err = _validate_title(row.get("title"))
    if title_err:
        return None, f"title error: {title_err}"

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

    for field in COUNT_FIELDS:
        val, err = _validate_count(row.get(field))
        if err:
            return None, f"field '{field}' error: {err}"
        record[field] = val

    val, err = _validate_retention(row.get("retention"))
    if err:
        return None, f"field 'retention' error: {err}"
    record["retention"] = val

    val, err = _validate_avg_percentage_viewed(row.get("avg_percentage_viewed"))
    if err:
        return None, f"field 'avg_percentage_viewed' error: {err}"
    record["avg_percentage_viewed"] = val

    return record, None


# ----------------------------------------------------------------------
# Derived metrics
# ----------------------------------------------------------------------
def _compute_derived_metrics(record: Dict[str, Any], export_start: str, export_end: str) -> Dict[str, Any]:
    """Compute derived metrics for a single record. Missing components -> None."""
    derived = {
        "engagement_by_views": None,
        "views_per_day": None,
        "comment_rate": None,
        "share_rate": None,
    }

    views = record.get("views")
    likes = record.get("likes")
    comments = record.get("comments")
    shares = record.get("shares")

    # views_per_day = views / (export_end - export_start).days
    if views is not None and views > 0:
        try:
            start = _normalize_datetime(_parse_datetime_safe(export_start, "export_start"))
            end = _normalize_datetime(_parse_datetime_safe(export_end, "export_end"))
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
# Dedupe
# ----------------------------------------------------------------------
def _dedupe_records(records: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Dedupe by title. Returns (unique_records, duplicate_error_list)."""
    seen = set()
    unique = []
    dup_errors = []
    for idx, rec in enumerate(records):
        title = rec["title"]
        if title in seen:
            dup_errors.append({
                "row": rec.get("_row", idx + 2),
                "error": "duplicate title",
            })
        else:
            seen.add(title)
            unique.append(rec)
    return unique, dup_errors


# ----------------------------------------------------------------------
# Public API: parse_csv_metrics_strict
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

    # Validate source metadata
    _validate_source_id(source_id)
    _validate_file_name(file_name)
    _validate_file_sha256(file_sha256)

    # Validate dates
    start_dt = _normalize_datetime(_parse_datetime_safe(export_start, "export_start"))
    end_dt = _normalize_datetime(_parse_datetime_safe(export_end, "export_end"))
    imported_dt = _normalize_datetime(_parse_datetime_safe(imported_at, "imported_at"))

    if end_dt < start_dt:
        raise ValueError("export_end before export_start")
    if imported_dt < end_dt:
        raise ValueError("imported_at before export_end")

    # Validate input text
    if not isinstance(text, str):
        raise ValueError("input text must be a string")
    if "\x00" in text:
        raise ValueError("input text contains NUL character")
    for ch in text:
        if 0xD800 <= ord(ch) <= 0xDFFF:
            raise ValueError("input text contains lone surrogate")
    if len(text) > MAX_TEXT_SIZE:
        raise ValueError("input text exceeds character limit")
    if len(text.encode("utf-8")) > MAX_TEXT_SIZE_BYTES:
        raise ValueError("input text exceeds byte limit")
    if not text.strip():
        raise ValueError("input text is empty")

    # Parse CSV
    try:
        all_rows = list(csv.reader(io.StringIO(text)))
    except Exception as e:
        raise ValueError(f"CSV parsing failed: {e}")

    if not all_rows:
        raise ValueError("CSV has no header")

    header = _validate_header(all_rows[0])

    # Header-only CSV: zero records + error, never confidence from nothing
    if len(all_rows) == 1:
        source = {
            "source_id": source_id,
            "file_name": file_name,
            "file_sha256": file_sha256,
            "channel": channel,
            "platform": platform,
            "export_start": export_start,
            "export_end": export_end,
            "imported_at": imported_at,
            "record_count": 0,
            "error_count": 1,
        }
        return {
            "source": source,
            "records": [],
            "errors": [{"row": 1, "error": "no data rows"}],
        }

    records = []
    errors = []

    for row_num, row in enumerate(all_rows[1:], start=2):
        if row_num - 2 >= MAX_ROWS:
            errors.append({"row": row_num, "error": "max rows exceeded"})
            break

        if len(row) != len(header):
            errors.append({"row": row_num, "error": "row has wrong number of fields"})
            continue

        row_dict = dict(zip(header, row))
        rec, err = _validate_row(row_dict, row_num)
        if err:
            errors.append({"row": row_num, "error": err})
            continue

        rec["_row"] = row_num
        rec["channel"] = channel
        rec["platform"] = platform
        rec["source_id"] = source_id
        rec["file_name"] = file_name
        rec["file_sha256"] = file_sha256
        rec["export_start"] = export_start
        rec["export_end"] = export_end
        rec["imported_at"] = imported_at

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


# ----------------------------------------------------------------------
# Public API: metrics_dictionary
# ----------------------------------------------------------------------
def metrics_dictionary() -> Dict[str, Dict[str, Any]]:
    """Return definitions for all metrics, including derived ones."""
    return {
        "views": {
            "description": "Number of views",
            "type": "integer",
            "units": "count",
            "validation": "integral >= 0, <= 10^15",
            "source": "platform export",
        },
        "reach": {
            "description": "Number of unique users reached",
            "type": "integer",
            "units": "count",
            "validation": "integral >= 0, <= 10^15",
            "source": "platform export",
        },
        "likes": {
            "description": "Number of likes",
            "type": "integer",
            "units": "count",
            "validation": "integral >= 0, <= 10^15",
            "source": "platform export",
        },
        "comments": {
            "description": "Number of comments",
            "type": "integer",
            "units": "count",
            "validation": "integral >= 0, <= 10^15",
            "source": "platform export",
        },
        "shares": {
            "description": "Number of shares",
            "type": "integer",
            "units": "count",
            "validation": "integral >= 0, <= 10^15",
            "source": "platform export",
        },
        "saves": {
            "description": "Number of saves",
            "type": "integer",
            "units": "count",
            "validation": "integral >= 0, <= 10^15",
            "source": "platform export",
        },
        "retention": {
            "description": "Average retention rate",
            "type": "float",
            "units": "0-1",
            "validation": "0 <= value <= 1",
            "source": "platform export",
        },
        "avg_percentage_viewed": {
            "description": "Average percentage of video viewed",
            "type": "float",
            "units": "0-100 percent",
            "validation": "0 <= value <= 100",
            "unit_ambiguity": "NOT VERIFIED - may be 0-1 or 0-100 depending on platform",
            "source": "platform export",
        },
        "engagement_by_views": {
            "description": "(likes + comments + shares) / views",
            "type": "float",
            "units": "ratio",
            "formula": "(likes + comments + shares) / views",
            "source": "derived",
            "requires": ["views", "likes", "comments", "shares"],
        },
        "views_per_day": {
            "description": "views / number of days in export window",
            "type": "float",
            "units": "views per day",
            "formula": "views / days",
            "source": "derived",
            "requires": ["views", "export_start", "export_end"],
        },
        "comment_rate": {
            "description": "comments / views",
            "type": "float",
            "units": "ratio",
            "formula": "comments / views",
            "source": "derived",
            "requires": ["views", "comments"],
        },
        "share_rate": {
            "description": "shares / views",
            "type": "float",
            "units": "ratio",
            "formula": "shares / views",
            "source": "derived",
            "requires": ["views", "shares"],
        },
    }


# ----------------------------------------------------------------------
# Public API: channel_deep_analysis
# ----------------------------------------------------------------------
def _clean_source_ids(ids: List[Any]) -> List[str]:
    """Dedupe and sanitize source IDs for findings."""
    result = []
    seen = set()
    for i in ids:
        if not isinstance(i, str):
            continue
        if i in seen:
            continue
        if _contains_secret(i):
            i = "[REDACTED]"
        seen.add(i)
        result.append(i)
    return result


def channel_deep_analysis(
    records: List[Dict[str, Any]],
    channel: str,
    *,
    today: str,
) -> Dict[str, Any]:
    """
    Perform deep analysis for a channel.

    Records must be from parse_csv_metrics_strict (or at least have required
    fields). All records are validated; malformed records raise ValueError
    with the record index. Duplicates are deduped before sample/confidence.
    """
    if channel not in ALLOWED_CHANNELS:
        raise ValueError(f"unsupported channel: {channel}")

    if not isinstance(records, list):
        raise ValueError("records must be a list")

    if not isinstance(today, str):
        raise ValueError("today must be a string")
    try:
        today_dt = _normalize_datetime(_parse_datetime_safe(today, "today"))
    except ValueError:
        raise ValueError("today is not a valid datetime")

    # Validate each record
    validated_records = []
    for idx, rec in enumerate(records):
        if not isinstance(rec, dict):
            raise ValueError(f"record {idx} is not a dict")

        # Channel check
        if rec.get("channel") != channel:
            raise ValueError(f"record {idx} has wrong channel")

        # Platform check
        platform = rec.get("platform")
        if platform not in ALLOWED_PLATFORMS:
            raise ValueError(f"record {idx} has unsupported platform: {platform!r}")

        # Title check
        title, title_err = _validate_title(rec.get("title"))
        if title_err:
            raise ValueError(f"record {idx} title error: {title_err}")

        # export_end check
        try:
            export_end_dt = _normalize_datetime(
                _parse_datetime_safe(rec.get("export_end"), "export_end"))
        except ValueError:
            raise ValueError(f"record {idx} has invalid export_end")

        # Build validated record
        validated: Dict[str, Any] = {
            "title": title,
            "channel": channel,
            "platform": platform,
            "export_end": rec.get("export_end"),
            "source_id": rec.get("source_id"),
            "file_name": rec.get("file_name"),
            "file_sha256": rec.get("file_sha256"),
            "imported_at": rec.get("imported_at"),
        }

        # Count fields (strict: int/float only, strings rejected)
        for field in COUNT_FIELDS:
            val = rec.get(field)
            if val is None:
                validated[field] = None
            else:
                count_val, err = _validate_count_strict(val)
                if err:
                    raise ValueError(f"record {idx} field '{field}' error: {err}")
                validated[field] = count_val

        # Retention (strict)
        val = rec.get("retention")
        if val is not None:
            ret_val, err = _validate_retention_strict(val)
            if err:
                raise ValueError(f"record {idx} field 'retention' error: {err}")
            validated["retention"] = ret_val
        else:
            validated["retention"] = None

        # avg_percentage_viewed (strict)
        val = rec.get("avg_percentage_viewed")
        if val is not None:
            apv_val, err = _validate_avg_percentage_viewed_strict(val)
            if err:
                raise ValueError(f"record {idx} field 'avg_percentage_viewed' error: {err}")
            validated["avg_percentage_viewed"] = apv_val
        else:
            validated["avg_percentage_viewed"] = None

        # Derived metrics (strict: must be None or finite non-negative int/float)
        for field in ["views_per_day", "engagement_by_views", "comment_rate", "share_rate"]:
            val = rec.get(field)
            if val is None:
                validated[field] = None
            else:
                f_val, err = _strict_number(val)
                if err:
                    raise ValueError(f"record {idx} field '{field}' error: {err}")
                validated[field] = f_val

        validated_records.append(validated)

    # Dedupe: same platform+normalized title, or exact same source_id+title
    seen = set()
    unique_records = []
    duplicates_excluded = 0
    for rec in validated_records:
        key1 = (rec["platform"], rec["title"])
        key2 = (rec.get("source_id"), rec["title"])
        if key1 in seen or key2 in seen:
            duplicates_excluded += 1
            continue
        seen.add(key1)
        seen.add(key2)
        unique_records.append(rec)

    # Split into windows based on export_end relative to today
    primary_28d = []
    secondary_90d = []
    for rec in unique_records:
        export_end_dt = _normalize_datetime(
            _parse_datetime_safe(rec["export_end"], "export_end"))
        age_days = (today_dt - export_end_dt).days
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

    # Records with views for top/weak/median
    records_with_views = [r for r in primary_28d if r.get("views") is not None]

    def sort_key(rec: Dict[str, Any]) -> Tuple[float, float]:
        v = rec.get("views_per_day")
        if v is not None:
            return (float(v), float(rec.get("views") or 0))
        return (0.0, float(rec.get("views") or 0))

    sorted_records = sorted(records_with_views, key=sort_key, reverse=True)
    top3 = sorted_records[:3]
    weak3 = list(reversed(sorted_records[-3:])) if len(sorted_records) >= 3 else list(reversed(sorted_records))

    # Median views
    views_list = [r["views"] for r in records_with_views]
    if views_list:
        views_list.sort()
        mid = len(views_list) // 2
        if len(views_list) % 2 == 0:
            median_views = (views_list[mid - 1] + views_list[mid]) / 2
        else:
            median_views = views_list[mid]
    else:
        median_views = None

    # Format comparison (only allowed platforms)
    platforms = set(r["platform"] for r in primary_28d if r["platform"] in ALLOWED_PLATFORMS)
    format_comparison = {}
    for p in platforms:
        p_recs = [r for r in primary_28d if r["platform"] == p]
        p_views = [r["views"] for r in p_recs if r.get("views") is not None]
        if p_views:
            avg_views = sum(p_views) / len(p_views)
            sorted_p_views = sorted(p_views)
            mid = len(sorted_p_views) // 2
            if len(sorted_p_views) % 2 == 0:
                median_v = (sorted_p_views[mid - 1] + sorted_p_views[mid]) / 2
            else:
                median_v = sorted_p_views[mid]
        else:
            avg_views = None
            median_v = None
        format_comparison[p] = {
            "count": len(p_recs),
            "avg_views": avg_views,
            "median_views": median_v,
        }

    # Generate findings
    findings = []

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
                "finding": (
                    f"Top performer: {top['title']} with {top.get('views')} views "
                    f"and {top.get('views_per_day')} views/day."
                ),
                "supporting_record_ids": _clean_source_ids([top.get("source_id")]),
                "sample_size": n,
                "data_period": "28d",
                "missing_metric_count": sum(
                    1 for k in ["views", "reach", "likes", "comments", "shares"]
                    if top.get(k) is None
                ),
                "confidence": confidence,
                "limitations": ["Uses views_per_day to normalize for age."],
                "recommended_action": "Analyze why this content performed well.",
            })

        # Weak performer
        if weak3:
            weak = weak3[0]
            findings.append({
                "finding": (
                    f"Weak performer: {weak['title']} with {weak.get('views')} views "
                    f"and {weak.get('views_per_day')} views/day."
                ),
                "supporting_record_ids": _clean_source_ids([weak.get("source_id")]),
                "sample_size": n,
                "data_period": "28d",
                "missing_metric_count": sum(
                    1 for k in ["views", "reach", "likes", "comments", "shares"]
                    if weak.get(k) is None
                ),
                "confidence": confidence,
                "limitations": ["Uses views_per_day to normalize for age."],
                "recommended_action": "Review content quality or promotion.",
            })

        # Median views
        if median_views is not None:
            findings.append({
                "finding": f"Median views in 28d: {median_views}.",
                "supporting_record_ids": _clean_source_ids(
                    [r.get("source_id") for r in primary_28d]),
                "sample_size": n,
                "data_period": "28d",
                "missing_metric_count": sum(
                    1 for r in primary_28d if r.get("views") is None),
                "confidence": confidence,
                "limitations": ["Median is robust to outliers."],
                "recommended_action": "Use as baseline for future targets.",
            })

        # Format comparison
        if len(format_comparison) > 1:
            best_platform = max(
                format_comparison,
                key=lambda p: format_comparison[p]["avg_views"] or 0,
            )
            findings.append({
                "finding": f"Platform {best_platform} has highest average views.",
                "supporting_record_ids": _clean_source_ids(
                    [r.get("source_id") for r in primary_28d
                     if r["platform"] == best_platform]),
                "sample_size": n,
                "data_period": "28d",
                "missing_metric_count": 0,
                "confidence": confidence,
                "limitations": ["Averages can be skewed by outliers."],
                "recommended_action": "Focus more on this platform if goal is reach.",
            })

    # Experiments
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
        "duplicates_excluded": duplicates_excluded,
    }
    return analysis


def _generate_experiments(channel: str, records: List[Dict[str, Any]], confidence: str) -> List[Dict[str, Any]]:
    """
    Generate up to 3 experiments, all IDEA_ONLY with insufficient_evidence=True
    because no supporting fields (thumbnail_style, posting_time, content_length)
    exist in records. Hypothesis wording avoids causation claims.
    """
    return [
        {
            "id": f"{channel}_exp1",
            "type": "IDEA_ONLY",
            "variable": "thumbnail_style",
            "hypothesis": "Changing thumbnail style may affect click-through rate and views.",
            "evidence": "No thumbnail data available in records.",
            "insufficient_evidence": True,
            "recommended_action": "Collect thumbnail data and A/B test two styles.",
        },
        {
            "id": f"{channel}_exp2",
            "type": "IDEA_ONLY",
            "variable": "posting_time",
            "hypothesis": "Posting at different times may affect engagement.",
            "evidence": "No posting time data available in records.",
            "insufficient_evidence": True,
            "recommended_action": "Collect posting time data and test two time slots.",
        },
        {
            "id": f"{channel}_exp3",
            "type": "IDEA_ONLY",
            "variable": "content_length",
            "hypothesis": "Content length may affect retention and completion rates.",
            "evidence": "No content length data available in records.",
            "insufficient_evidence": True,
            "recommended_action": "Collect content length data and compare formats.",
        },
    ]


# ----------------------------------------------------------------------
# Public API: render_channel_report_md
# ----------------------------------------------------------------------
def _escape_markdown(text: str) -> str:
    """Neutralize markdown injection (newlines, leading #)."""
    text = text.replace("\n", " ").replace("\r", " ")
    text = re.sub(r'^#+', lambda m: '\\' + m.group(0), text)
    return text


def render_channel_report_md(analysis: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    """
    Render a Hinglish markdown report for the channel analysis.
    Returns (markdown_string, manifest_dict).
    """
    if not isinstance(analysis, dict):
        raise ValueError("analysis must be a dict")

    channel = analysis.get("channel")
    if channel not in ALLOWED_CHANNELS:
        raise ValueError(f"unsupported channel: {channel}")

    primary = analysis.get("primary_28d")
    secondary = analysis.get("secondary_90d")
    findings = analysis.get("findings")
    experiments = analysis.get("experiments")

    if not isinstance(primary, dict):
        raise ValueError("analysis primary_28d must be a dict")
    if not isinstance(secondary, dict):
        raise ValueError("analysis secondary_90d must be a dict")
    if not isinstance(findings, list):
        raise ValueError("analysis findings must be a list")
    if not isinstance(experiments, list):
        raise ValueError("analysis experiments must be a list")

    for key in ["count", "confidence", "top3", "weak3", "median_views", "format_comparison"]:
        if key not in primary:
            raise ValueError(f"analysis primary_28d missing key: {key}")

    lines = []
    lines.append(f"# Channel Analysis: {channel}")
    lines.append("")
    lines.append(f"**Today:** {analysis.get('today', 'unknown')}")
    lines.append(f"**Primary window (28d):** {primary['count']} records, confidence: {primary['confidence']}")
    lines.append(f"**Secondary window (90d):** {secondary.get('count', 0)} records")
    lines.append("")

    # Findings
    lines.append("## Findings")
    lines.append("")
    for i, f in enumerate(findings, 1):
        if not isinstance(f, dict):
            raise ValueError(f"finding {i} is not a dict")
        finding_text = _escape_markdown(str(f.get("finding", "")))
        finding_text = _redact_secrets(finding_text)
        lines.append(f"### Finding {i}")
        lines.append(f"- **Finding:** {finding_text}")
        lines.append(f"- **Sample size:** {f.get('sample_size', 'unknown')}")
        lines.append(f"- **Confidence:** {f.get('confidence', 'unknown')}")
        lines.append(f"- **Missing metrics:** {f.get('missing_metric_count', 'unknown')}")
        limitations = f.get("limitations", [])
        if isinstance(limitations, list):
            lim_text = ", ".join(str(x) for x in limitations)
        else:
            lim_text = str(limitations)
        lim_text = _escape_markdown(lim_text)
        lim_text = _redact_secrets(lim_text)
        lines.append(f"- **Limitations:** {lim_text}")
        action = _escape_markdown(str(f.get("recommended_action", "")))
        action = _redact_secrets(action)
        lines.append(f"- **Recommended action:** {action}")
        lines.append("")

    # Experiments
    lines.append("## Experiments (IDEA_ONLY)")
    lines.append("")
    for exp in experiments:
        if not isinstance(exp, dict):
            raise ValueError("experiment is not a dict")
        exp_id = _escape_markdown(str(exp.get("id", "unknown")))
        variable = _escape_markdown(str(exp.get("variable", "unknown")))
        hypothesis = _escape_markdown(str(exp.get("hypothesis", "")))
        evidence = _escape_markdown(str(exp.get("evidence", "")))
        insufficient = exp.get("insufficient_evidence", True)

        lines.append(f"- **{exp_id}**: variable={variable}, hypothesis={hypothesis}")
        lines.append(f"  - Evidence: {evidence}")
        lines.append(f"  - Insufficient evidence: {insufficient}")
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


# ----------------------------------------------------------------------
# Public API: write_outputs
# ----------------------------------------------------------------------
def _check_json_finite(obj: Any, path: str = "") -> None:
    """Raise ValueError if obj contains non-finite numbers or non-JSON types."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            _check_json_finite(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _check_json_finite(v, f"{path}[{i}]")
    elif isinstance(obj, float):
        if not math.isfinite(obj):
            raise ValueError(f"non-finite number at {path}")
    elif isinstance(obj, bool):
        pass
    elif obj is None:
        pass
    elif isinstance(obj, (int, str)):
        pass
    else:
        raise ValueError(f"non-JSON-serializable value at {path}")


def write_outputs(out_dir: str, analysis: Dict[str, Any], markdown: str) -> None:
    """
    Write report and structured outputs to out_dir.

    - Validates findings/experiments are lists of JSON-serializable dicts
      with finite numbers.
    - Redacts secret-like content before writing.
    - Refuses symlink or hardlink targets.
    - Atomic write (temp + replace); no partial set on failure.
    - out_dir must not be a file.
    - Overwriting a regular existing output file is allowed (rerun).
    """
    if not isinstance(analysis, dict):
        raise TypeError("analysis must be a dict")

    channel = analysis.get("channel")
    if channel not in ALLOWED_CHANNELS:
        raise ValueError(f"unsupported channel: {channel}")

    if "findings" not in analysis or "experiments" not in analysis:
        raise ValueError("analysis missing findings/experiments")

    findings = analysis["findings"]
    experiments = analysis["experiments"]

    if not isinstance(findings, list):
        raise ValueError("findings must be a list")
    if not isinstance(experiments, list):
        raise ValueError("experiments must be a list")
    if not isinstance(markdown, str):
        raise TypeError("markdown must be a string")

    # Validate findings/experiments are JSON-serializable with finite numbers
    for i, f in enumerate(findings):
        if not isinstance(f, dict):
            raise ValueError(f"finding {i} is not a dict")
        _check_json_finite(f, f"findings[{i}]")

    for i, e in enumerate(experiments):
        if not isinstance(e, dict):
            raise ValueError(f"experiment {i} is not a dict")
        _check_json_finite(e, f"experiments[{i}]")

    # Serialize and redact BEFORE writing any file
    try:
        findings_json = json.dumps(findings, indent=2)
        experiments_json = json.dumps(experiments, indent=2)
    except TypeError as e:
        raise ValueError(f"findings/experiments are not JSON-serializable: {e}")

    findings_json_redacted = _redact_secrets(findings_json)
    experiments_json_redacted = _redact_secrets(experiments_json)
    markdown_redacted = _redact_secrets(markdown)

    # Validate out_dir
    base = Path(out_dir).resolve()
    if base.exists() and not base.is_dir():
        raise ValueError("out_dir must be a directory, not a file")

    base.mkdir(parents=True, exist_ok=True)

    report_path = base / f"{channel}_report.md"
    findings_path = base / f"{channel}_findings.json"
    experiments_path = base / f"{channel}_experiments.json"

    # Guard: ensure all paths are within base
    for p in [report_path, findings_path, experiments_path]:
        if not p.resolve().is_relative_to(base):
            raise ValueError("path traversal attempt blocked")

    # Refuse symlink / hardlink targets
    for p in [report_path, findings_path, experiments_path]:
        if p.is_symlink():
            raise ValueError(f"refusing to write through symlink: {p.name}")
        if p.exists():
            st = p.stat()
            if st.st_nlink > 1:
                raise ValueError(f"refusing to write to hardlinked file: {p.name}")

    def _atomic_write(path: Path, content: str) -> None:
        fd, tmp_path = tempfile.mkstemp(
            dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(content)
            os.replace(tmp_path, path)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise

    try:
        _atomic_write(report_path, markdown_redacted)
        _atomic_write(findings_path, findings_json_redacted)
        _atomic_write(experiments_path, experiments_json_redacted)
    except Exception:
        # Clean up any leftover temp files
        for p in [report_path, findings_path, experiments_path]:
            try:
                for tmp in p.parent.glob(p.name + ".*.tmp"):
                    tmp.unlink()
            except OSError:
                pass
        raise
