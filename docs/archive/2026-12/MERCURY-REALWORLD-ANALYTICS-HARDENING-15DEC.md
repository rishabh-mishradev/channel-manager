# MERCURY REALWORLD-ANALYTICS HARDENING — 15 Dec 2026 (DRAFT, apply NAHI)

10va unapplied draft is cycle ka (9 pehle + ye). Iske baad Mercury rukega; pehle saare 10 draft apply honge, phir naye gap (Rishabh ka 10-draft niyam).

## Gap (probe se sabit, repeat nahi)
`pipeline/realworld_analytics.py` par dedicated semantic hardening draft pehle nahi tha (sirf WP4 asal draft tha; baaki realworld module — creative QA, brand setup, learning cycle, owner report — is cycle mein hardening ho chuke).
- Fractional count (views=10.5), retention=5, avg_percentage_viewed=9999 accept hote the.
- Duplicate header column chup-chaap overwrite, unknown column accept.
- file_sha256="notsha", file_name path-traversal, secret-like source_id, imported_at export se pehle — sab accept.
- Title mein newline/control/bidi se findings/markdown mein nakli heading inject; error raw title/value echo karta tha.
- channel_deep_analysis: NaN/inf/negative/bool views par "Top performer" finding, string views/missing title par crash, garbage platform accept, ek hi record x10 par confidence "stronger", timezone-aware date par crash.
- Experiments thumbnail/posting-time/content-length par evidence daava karte the jab woh field record mein hai hi nahi.
- write_outputs: secret-like content bina redact, symlink target se bahar/sibling file overwrite, NaN JSON dump.

## Mercury rounds
Low, max 65536, ek-ek call. R1 70,244 token (summary+code+test), R2 23,830 (corrected test), R3 22,118 (string-views record rejection + test import line confirm). Kul 116,192 token.

## Muse jaanch (offline /tmp overlay, asal code untouched)
- Naya test 97/97 PASS (R2 test mein `_sys` import typo tha; Mercury R3 ne sahi line confirm ki, neeche test mein wohi sudhaari line hai — apply lane dhyaan de).
- Probe dobara: Devanagari title record 1, duplicate x10 -> count 1, confidence LOW_SAMPLE, duplicates_excluded 9; string views ValueError; bad numeric CSV rejected; timezone ok; experiments insufficient_evidence=True; symlink write blocked, victim barkarar.
- Purani suite overlay par 31 mein 10 error — saare sirf purane fixture `file_sha256="abc123"` par (naya gate 64-hex). Apply lane fixture ko 64-hex kare, gate dheela na kare.

## Behaviour (apply par owner ko batana hai)
- Counts integral lazmi ("100"/"100.0" chalega, 10.5 nahi), retention 0-1, avg_percentage_viewed 0-100.
- Duplicate/unknown CSV column reject; source metadata sakht (sha256 64-hex format-only, file_name basename .csv, source_id safe token, imported_at >= export_end).
- Title control/bidi reject, Devanagari ZWJ/ZWNJ barkarar; error raw value echo nahi.
- Deep analysis malformed record par ValueError (crash nahi), duplicate sample/confidence nahi badhayega, string numeric record reject.
- Experiments hamesha IDEA_ONLY + insufficient_evidence jab tak asal supporting field na ho.
- write_outputs secret redact, symlink/hardlink refuse, atomic, NaN JSON reject; regular own output overwrite allowed (rerun).

## NOT VERIFIED
Asal YouTube/Instagram export shape/units (avg_percentage_viewed 0-1 ya 0-100, retention unit), file_sha256 ka asal file se match, platform metric definitions. Kuch post/push/deploy/network nahi, posting taale band.

---

## A. Mercury summary (R1)
```python
# =====================================================================
# A. SUMMARY OF BEHAVIOUR CHANGES + APPLY-LANE NOTES
# =====================================================================
"""
BEHAVIOUR CHANGES (hardening patch for pipeline/realworld_analytics.py):

1. CSV numeric validation tightened:
   - Count fields (views/reach/likes/comments/shares/saves) must be integral >= 0.
     Accepts "100" and "100.0" (integer-valued float strings); rejects 10.5,
     bool, NaN, inf, negative, and values > 10**15.
   - retention must be in [0, 1] inclusive (was unbounded).
   - avg_percentage_viewed must be in [0, 100] inclusive (was unbounded).
     Unit ambiguity (0-1 vs 0-100) documented as NOT VERIFIED in metrics_dictionary.
   - Derived rates (views_per_day, engagement_by_views, comment_rate, share_rate)
     are None when denominator missing/zero, otherwise finite.

2. Header handling:
   - Duplicate column names after normalization (strip + BOM removal) are rejected.
   - Unknown columns (not in EXPECTED_COLUMNS) are rejected fail-closed.
   - No case-folding or alias invention.

3. Source metadata validation (parse_csv_metrics_strict):
   - source_id: must be 1-128 chars of [A-Za-z0-9._-], no secret-like patterns.
   - file_name: basename only, must end with .csv, no path separators,
     control chars, or bidi controls.
   - file_sha256: must be exactly 64 lowercase/uppercase hex chars.
     FORMAT ONLY — NOT VERIFIED that it matches file bytes.
   - imported_at must be >= export_end (timezone-aware normalized).
   - export_start <= export_end enforced; both must be valid ISO datetimes.

4. Title validation:
   - Rejects C0/C1 control characters, bidi controls (U+202A-202E,
     U+2066-2069), lone surrogates, secret-like content, and titles > 500 chars.
   - Preserves Devanagari, ZWJ (U+200D), ZWNJ (U+200C), and normal emoji.
   - Error messages never echo raw title or raw invalid values.

5. Input text validation:
   - Non-str input raises ValueError.
   - NUL bytes and lone surrogates raise ValueError.
   - Size caps: 1,000,000 chars and 2,000,000 UTF-8 bytes.
   - Empty text raises ValueError. Header-only CSV returns zero records
     plus one error entry ("no data rows") — never confidence from nothing.

6. channel_deep_analysis hardening:
   - records must be a list of dicts; each record is fully validated
     (title, platform, channel, export_end, numeric fields).
   - Malformed records raise ValueError with the record index; no KeyError /
     TypeError leaks for malformed data.
   - Timezone-aware dates are normalized to naive UTC before comparison.
   - Duplicates (same platform + normalized title, or exact same source_id +
     title) are deduped BEFORE sample/confidence calculation. A new
     "duplicates_excluded" key is added to the analysis result.
   - views=None is allowed; such records are excluded from median/top/weak
     calculations and counted in missing_metric_count. Never treated as 0.
   - Invalid export_end raises ValueError instead of silently skipping.

7. Findings/experiments honesty:
   - All three experiments (thumbnail_style, posting_time, content_length) are
     IDEA_ONLY with insufficient_evidence=True because no supporting fields
     exist in records. Hypothesis wording avoids causation claims.
   - supporting_record_ids are deduped and secret-like ids are redacted.
   - Format comparison only includes allowed platforms; avg/median are finite
     or None.

8. render_channel_report_md:
   - Validates analysis shape; malformed analysis raises ValueError (no KeyError).
   - Escapes markdown injection (newlines → spaces, leading # escaped).
   - Redacts secret-like strings in all rendered text.
   - Manifest shape unchanged.

9. write_outputs:
   - Validates findings/experiments are lists of JSON-serializable dicts with
     finite numbers (NaN/inf rejected before dumping).
   - markdown must be a str.
   - Redacts secret-like content before writing.
   - Refuses symlink and hardlink (st_nlink > 1) targets.
   - Atomic write via temp file + os.replace; no partial set on failure
     (everything is validated and serialized before any file is written).
   - out_dir must not be a file.
   - Overwriting a regular existing output file is allowed (rerun).

10. metrics_dictionary:
    - Clarifies units: retention 0-1, avg_percentage_viewed 0-100
      (unit ambiguity NOT VERIFIED), counts integral.
    - Derived metrics list accurate "requires" fields.

APPLY-LANE NOTES:
- Existing test fixture uses file_sha256="abc123". This patch tightens
  sha256 validation to 64 hex chars, so the fixture MUST be updated to a
  64-hex string (e.g. "a"*64). Do NOT loosen the gate.
- avg_percentage_viewed=0.6 remains valid (0-100 inclusive).
- The new test file pipeline/tests/test_realworld_analytics_hardening_15dec.py
  covers every gap; run it offline with unittest.
"""
```

## B. Full replacement pipeline/realworld_analytics.py (R3 final)
```python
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
```

## C. Full new test pipeline/tests/test_realworld_analytics_hardening_15dec.py (R2, import line sudhaari)
```python
"""
Tests for realworld_analytics.py hardening patch.
Offline, stdlib only.

Covers every gap from the hardening spec:
  1. CSV numeric validation (fractional counts, retention, avg_percentage_viewed)
  2. Duplicate/unknown headers rejected
  3. Source metadata validation
  4. Title validation (controls, bidi, surrogates, secrets; Devanagari preserved)
  5. Input text validation (non-str, NUL, lone surrogate, empty/header-only)
  6. channel_deep_analysis validation (malformed records, duplicates, timezone)
  7. Findings/experiments honesty (IDEA_ONLY, insufficient_evidence)
  8. render_channel_report_md validation + markdown escaping + redaction
  9. write_outputs validation (symlink/hardlink refusal, atomic write, JSON)
 10. metrics_dictionary units clarification
"""

import unittest
import json
import math
import sys, os as _os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, _os.path.join(_os.path.dirname(__file__), "..", ".."))

from pipeline.realworld_analytics import (
    parse_csv_metrics_strict,
    metrics_dictionary,
    channel_deep_analysis,
    render_channel_report_md,
    write_outputs,
    ALLOWED_CHANNELS,
    ALLOWED_PLATFORMS,
    CONFIDENCE_LOW,
    CONFIDENCE_PRELIMINARY,
    CONFIDENCE_STRONG,
    CONFIDENCE_NO_DATA,
)


VALID_SHA = "a" * 64


def _base_kwargs(**overrides):
    kwargs = {
        "channel": "snapbakchod",
        "platform": "youtube",
        "source_id": "src1",
        "file_name": "test.csv",
        "file_sha256": VALID_SHA,
        "export_start": "2025-11-01",
        "export_end": "2025-11-30",
        "imported_at": "2025-12-01T00:00:00",
    }
    kwargs.update(overrides)
    return kwargs


HEADER = ("title,views,reach,likes,comments,shares,saves,"
          "retention,avg_percentage_viewed\n")


# =====================================================================
# Gap 1: CSV numeric validation
# =====================================================================
class TestGap1_CSVNumericValidation(unittest.TestCase):

    def setUp(self):
        self.kwargs = _base_kwargs()

    def test_fractional_views_rejected(self):
        csv_text = HEADER + "A,10.5,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertEqual(len(result["errors"]), 1)
        self.assertIn("integer", result["errors"][0]["error"])

    def test_fractional_likes_rejected(self):
        csv_text = HEADER + "A,100,10,1.5,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("integer", result["errors"][0]["error"])

    def test_retention_5_rejected(self):
        csv_text = HEADER + "A,100,10,1,1,1,1,5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("between 0 and 1", result["errors"][0]["error"])

    def test_retention_negative_rejected(self):
        csv_text = HEADER + "A,100,10,1,1,1,1,-0.1,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("negative value", result["errors"][0]["error"])

    def test_avg_percentage_viewed_9999_rejected(self):
        csv_text = HEADER + "A,100,10,1,1,1,1,0.5,9999\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("between 0 and 100", result["errors"][0]["error"])

    def test_avg_percentage_viewed_0_6_accepted(self):
        csv_text = HEADER + "A,100,10,1,1,1,1,0.5,0.6\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 1)
        self.assertAlmostEqual(result["records"][0]["avg_percentage_viewed"], 0.6)

    def test_integer_float_string_accepted(self):
        csv_text = HEADER + "A,100.0,10.0,1.0,1.0,1.0,1.0,0.5,50.0\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 1)
        rec = result["records"][0]
        self.assertEqual(rec["views"], 100)
        self.assertEqual(rec["reach"], 10)
        self.assertEqual(rec["likes"], 1)

    def test_nan_rejected(self):
        csv_text = HEADER + "A,NaN,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("NaN", result["errors"][0]["error"])

    def test_inf_rejected(self):
        csv_text = HEADER + "A,inf,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("infinity", result["errors"][0]["error"])

    def test_negative_views_rejected(self):
        csv_text = HEADER + "A,-5,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("negative", result["errors"][0]["error"])

    def test_huge_count_rejected(self):
        csv_text = HEADER + f"A,{10**16},10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("too large", result["errors"][0]["error"])

    def test_zero_views_accepted(self):
        csv_text = HEADER + "A,0,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 1)
        self.assertEqual(result["records"][0]["views"], 0)

    def test_error_message_does_not_echo_raw_value(self):
        csv_text = HEADER + "A,notanumber,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["errors"]), 1)
        self.assertNotIn("notanumber", result["errors"][0]["error"])

    def test_derived_rates_finite_or_none(self):
        csv_text = HEADER + "A,100,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        rec = result["records"][0]
        for key in ["views_per_day", "engagement_by_views", "comment_rate", "share_rate"]:
            val = rec[key]
            if val is not None:
                self.assertTrue(math.isfinite(val), f"{key} must be finite")


# =====================================================================
# Gap 2: Duplicate / unknown headers
# =====================================================================
class TestGap2_HeaderValidation(unittest.TestCase):

    def setUp(self):
        self.kwargs = _base_kwargs()

    def test_duplicate_header_rejected(self):
        csv_text = "title,views,views,likes,comments,shares,saves,retention,avg_percentage_viewed\nA,1,2,1,1,1,1,0.5,50\n"
        with self.assertRaises(ValueError) as ctx:
            parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertIn("duplicate column", str(ctx.exception))

    def test_unknown_column_rejected(self):
        csv_text = HEADER.replace("avg_percentage_viewed", "avg_percentage_viewed,extra") + "A,1,2,1,1,1,1,0.5,50,99\n"
        with self.assertRaises(ValueError) as ctx:
            parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertIn("unknown columns", str(ctx.exception))

    def test_header_strip_and_bom_only(self):
        csv_text = "\ufeff" + HEADER + "A,100,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 1)

    def test_case_sensitive_header(self):
        # "Title" is not "title" — should be rejected as unknown
        csv_text = "Title,views,reach,likes,comments,shares,saves,retention,avg_percentage_viewed\nA,1,2,1,1,1,1,0.5,50\n"
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(csv_text, **self.kwargs)


# =====================================================================
# Gap 3: Source metadata validation
# =====================================================================
class TestGap3_SourceMetadataValidation(unittest.TestCase):

    def test_invalid_sha256_rejected(self):
        with self.assertRaises(ValueError) as ctx:
            parse_csv_metrics_strict(HEADER, **_base_kwargs(file_sha256="abc123"))
        self.assertIn("64 hex", str(ctx.exception))

    def test_sha256_non_hex_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(HEADER, **_base_kwargs(file_sha256="z" * 64))

    def test_file_name_path_traversal_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(HEADER, **_base_kwargs(file_name="../../etc/passwd"))

    def test_file_name_not_csv_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(HEADER, **_base_kwargs(file_name="data.txt"))

    def test_file_name_control_char_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(HEADER, **_base_kwargs(file_name="bad\n.csv"))

    def test_secret_like_source_id_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(HEADER, **_base_kwargs(source_id="ghp_" "1234567890abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ012345"))

    def test_source_id_invalid_chars_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(HEADER, **_base_kwargs(source_id="src id!"))

    def test_source_id_too_long_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(HEADER, **_base_kwargs(source_id="x" * 129))

    def test_imported_at_before_export_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(
                HEADER,
                **_base_kwargs(imported_at="2025-11-15T00:00:00"))

    def test_export_end_before_start_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(
                HEADER,
                **_base_kwargs(export_start="2025-11-30", export_end="2025-11-01"))

    def test_timezone_aware_dates_accepted(self):
        kwargs = _base_kwargs(
            export_start="2025-11-01T00:00:00+05:30",
            export_end="2025-11-30T00:00:00+05:30",
            imported_at="2025-12-01T00:00:00+05:30",
        )
        result = parse_csv_metrics_strict(HEADER + "A,100,10,1,1,1,1,0.5,50\n", **kwargs)
        self.assertEqual(len(result["records"]), 1)


# =====================================================================
# Gap 4: Title validation
# =====================================================================
class TestGap4_TitleValidation(unittest.TestCase):

    def setUp(self):
        self.kwargs = _base_kwargs()

    def test_title_with_newline_rejected(self):
        csv_text = HEADER + '"A\nB",100,10,1,1,1,1,0.5,50\n'
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("control", result["errors"][0]["error"])

    def test_title_with_bidi_rejected(self):
        csv_text = HEADER + '"A\u202eB",100,10,1,1,1,1,0.5,50\n'
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("bidirectional", result["errors"][0]["error"])

    def test_title_with_lone_surrogate_rejected(self):
        csv_text = HEADER + '"A\ud800B",100,10,1,1,1,1,0.5,50\n'
        with self.assertRaises(ValueError) as ctx:
            parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertIn("lone surrogate", str(ctx.exception))

    def test_title_with_secret_rejected(self):
        csv_text = HEADER + '"ghp_' '1234567890abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ012345",100,10,1,1,1,1,0.5,50\n'
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("secret", result["errors"][0]["error"])

    def test_title_too_long_rejected(self):
        long_title = "x" * 501
        csv_text = HEADER + f'"{long_title}",100,10,1,1,1,1,0.5,50\n'
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("too long", result["errors"][0]["error"])

    def test_devanagari_title_preserved(self):
        csv_text = HEADER + "वीडियो,100,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 1)
        self.assertEqual(result["records"][0]["title"], "वीडियो")

    def test_devanagari_zwj_preserved(self):
        title = "क\u200dष"  # ZWJ U+200D
        csv_text = HEADER + f"{title},100,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 1)
        self.assertEqual(result["records"][0]["title"], title)

    def test_devanagari_zwnj_preserved(self):
        title = "क\u200cष"  # ZWNJ U+200C
        csv_text = HEADER + f"{title},100,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 1)
        self.assertEqual(result["records"][0]["title"], title)

    def test_emoji_title_preserved(self):
        csv_text = HEADER + "🎉 Video,100,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 1)
        self.assertEqual(result["records"][0]["title"], "🎉 Video")

    def test_error_message_does_not_echo_title(self):
        csv_text = HEADER + '"Bad\u202eTitle",100,10,1,1,1,1,0.5,50\n'
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["errors"]), 1)
        self.assertNotIn("Bad", result["errors"][0]["error"])
        self.assertNotIn("\u202e", result["errors"][0]["error"])


# =====================================================================
# Gap 5: Input text validation
# =====================================================================
class TestGap5_InputTextValidation(unittest.TestCase):

    def setUp(self):
        self.kwargs = _base_kwargs()

    def test_non_str_input_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(12345, **self.kwargs)

    def test_nul_input_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict("A\x00B", **self.kwargs)

    def test_lone_surrogate_input_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict("A\ud800B", **self.kwargs)

    def test_empty_text_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict("", **self.kwargs)

    def test_whitespace_only_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict("   \n  ", **self.kwargs)

    def test_header_only_returns_zero_records_with_error(self):
        result = parse_csv_metrics_strict(HEADER, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertEqual(len(result["errors"]), 1)
        self.assertIn("no data rows", result["errors"][0]["error"])
        self.assertEqual(result["source"]["record_count"], 0)

    def test_size_cap_chars(self):
        big = "x" * (1_000_001)
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(big, **self.kwargs)

    def test_size_cap_bytes(self):
        # 1M chars of 4-byte UTF-8 = 4MB > 2MB byte cap
        big = "\U0001F600" * 600_000
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(big, **self.kwargs)


# =====================================================================
# Gap 6: channel_deep_analysis validation
# =====================================================================
def _make_record(title="A", views=100, channel="snapbakchod", platform="youtube",
                 export_end="2025-11-30", source_id="src1", **overrides):
    rec = {
        "title": title,
        "views": views,
        "reach": 10,
        "likes": 1,
        "comments": 1,
        "shares": 1,
        "saves": 1,
        "retention": 0.5,
        "avg_percentage_viewed": 50,
        "channel": channel,
        "platform": platform,
        "source_id": source_id,
        "export_end": export_end,
    }
    if isinstance(views, (int, float)) and not isinstance(views, bool):
        rec["views_per_day"] = views / 29 if views is not None else None
        rec["engagement_by_views"] = 3 / views if views else None
        rec["comment_rate"] = 1 / views if views else None
        rec["share_rate"] = 1 / views if views else None
    else:
        rec["views_per_day"] = None
        rec["engagement_by_views"] = None
        rec["comment_rate"] = None
        rec["share_rate"] = None
    rec.update(overrides)
    return rec


class TestGap6_ChannelDeepAnalysisValidation(unittest.TestCase):

    def test_records_must_be_list(self):
        with self.assertRaises(ValueError):
            channel_deep_analysis({"title": "A"}, "snapbakchod", today="2025-12-01")

    def test_non_dict_record_rejected(self):
        with self.assertRaises(ValueError) as ctx:
            channel_deep_analysis(["not a dict"], "snapbakchod", today="2025-12-01")
        self.assertIn("0", str(ctx.exception))

    def test_nan_views_rejected(self):
        rec = _make_record(views=float("nan"))
        with self.assertRaises(ValueError):
            channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")

    def test_inf_views_rejected(self):
        rec = _make_record(views=float("inf"))
        with self.assertRaises(ValueError):
            channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")

    def test_negative_views_rejected(self):
        rec = _make_record(views=-100)
        with self.assertRaises(ValueError):
            channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")

    def test_bool_views_rejected(self):
        rec = _make_record(views=True)
        with self.assertRaises(ValueError):
            channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")

    def test_string_views_rejected(self):
        rec = _make_record(views="100")
        with self.assertRaises(ValueError):
            channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")

    def test_missing_title_rejected(self):
        rec = _make_record()
        del rec["title"]
        with self.assertRaises(ValueError):
            channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")

    def test_garbage_platform_rejected(self):
        rec = _make_record(platform="tiktok")
        with self.assertRaises(ValueError):
            channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")

    def test_invalid_export_end_rejected(self):
        rec = _make_record(export_end="not-a-date")
        with self.assertRaises(ValueError):
            channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")

    def test_duplicate_records_deduped(self):
        recs = [_make_record(title="A", source_id="src1") for _ in range(10)]
        analysis = channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")
        self.assertEqual(analysis["duplicates_excluded"], 9)
        self.assertEqual(analysis["primary_28d"]["count"], 1)
        self.assertEqual(analysis["primary_28d"]["confidence"], CONFIDENCE_LOW)

    def test_timezone_aware_export_end_vs_naive_today(self):
        rec = _make_record(export_end="2025-11-30T00:00:00+05:30")
        analysis = channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")
        self.assertEqual(analysis["primary_28d"]["count"], 1)

    def test_naive_export_end_vs_timezone_aware_today(self):
        rec = _make_record(export_end="2025-11-30")
        analysis = channel_deep_analysis(
            [rec], "snapbakchod", today="2025-12-01T00:00:00+05:30")
        self.assertEqual(analysis["primary_28d"]["count"], 1)

    def test_views_none_excluded_from_median_top_weak(self):
        recs = [
            _make_record(title="A", views=None, views_per_day=None),
            _make_record(title="B", views=100),
            _make_record(title="C", views=200),
            _make_record(title="D", views=300),
        ]
        analysis = channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")
        self.assertEqual(analysis["primary_28d"]["count"], 4)
        self.assertEqual(analysis["primary_28d"]["median_views"], 200)
        self.assertEqual(len(analysis["primary_28d"]["top3"]), 3)
        self.assertEqual(analysis["primary_28d"]["top3"][0]["title"], "D")
        # Missing views counted in findings
        missing = [f for f in analysis["findings"] if f.get("missing_metric_count", 0) > 0]
        self.assertTrue(missing)

    def test_missing_optional_metrics_allowed(self):
        rec = _make_record(likes=None, comments=None, shares=None, saves=None,
                           engagement_by_views=None, comment_rate=None, share_rate=None)
        analysis = channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")
        self.assertEqual(analysis["primary_28d"]["count"], 1)

    def test_mixed_channel_records_raise(self):
        recs = [_make_record(title="A"), _make_record(title="B", channel="ramtech")]
        with self.assertRaises(ValueError):
            channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")

    def test_future_record_excluded(self):
        rec = _make_record(export_end="2026-01-15")
        analysis = channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")
        self.assertEqual(analysis["primary_28d"]["count"], 0)
        self.assertEqual(analysis["secondary_90d"]["count"], 0)
        self.assertEqual(analysis["primary_28d"]["confidence"], CONFIDENCE_NO_DATA)

    def test_weak3_weakest_first(self):
        recs = [_make_record(title=f"V{i}", views=100 * (i + 1)) for i in range(6)]
        analysis = channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")
        self.assertEqual(analysis["primary_28d"]["weak3"][0]["title"], "V0")
        self.assertEqual(analysis["primary_28d"]["top3"][0]["title"], "V5")


# =====================================================================
# Gap 7: Findings/experiments honesty
# =====================================================================
class TestGap7_FindingsExperimentsHonesty(unittest.TestCase):

    def test_all_experiments_idea_only_insufficient_evidence(self):
        recs = [_make_record(title=f"V{i}", views=100 * (i + 1)) for i in range(10)]
        analysis = channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")
        self.assertEqual(len(analysis["experiments"]), 3)
        for exp in analysis["experiments"]:
            self.assertEqual(exp["type"], "IDEA_ONLY")
            self.assertTrue(exp["insufficient_evidence"])
            self.assertNotIn("will increase", exp["hypothesis"].lower())
            self.assertNotIn("will affect", exp["hypothesis"].lower())

    def test_supporting_record_ids_deduped(self):
        recs = [_make_record(title=f"V{i}", views=100 * (i + 1), source_id="same") for i in range(5)]
        analysis = channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")
        for f in analysis["findings"]:
            ids = f.get("supporting_record_ids", [])
            self.assertEqual(len(ids), len(set(ids)), f"duplicate ids in finding: {f}")

    def test_supporting_record_ids_no_secrets(self):
        recs = [_make_record(title=f"V{i}", views=100 * (i + 1), source_id="ghp_" "1234567890abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ012345") for i in range(5)]
        analysis = channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")
        for f in analysis["findings"]:
            for sid in f.get("supporting_record_ids", []):
                self.assertNotIn("ghp_", sid)

    def test_format_comparison_only_allowed_platforms(self):
        recs = [
            _make_record(title="A", views=100, platform="youtube"),
            _make_record(title="B", views=200, platform="instagram"),
        ]
        analysis = channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")
        for p in analysis["primary_28d"]["format_comparison"]:
            self.assertIn(p, ALLOWED_PLATFORMS)

    def test_format_comparison_finite_or_none(self):
        recs = [_make_record(title=f"V{i}", views=100 * (i + 1)) for i in range(5)]
        analysis = channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")
        for p, data in analysis["primary_28d"]["format_comparison"].items():
            if data["avg_views"] is not None:
                self.assertTrue(math.isfinite(data["avg_views"]))
            if data["median_views"] is not None:
                self.assertTrue(math.isfinite(data["median_views"]))


# =====================================================================
# Gap 8: render_channel_report_md validation + escaping
# =====================================================================
class TestGap8_RenderReport(unittest.TestCase):

    def _minimal_analysis(self):
        return {
            "channel": "snapbakchod",
            "today": "2025-12-01",
            "primary_28d": {
                "records": [],
                "count": 0,
                "confidence": CONFIDENCE_NO_DATA,
                "top3": [],
                "weak3": [],
                "median_views": None,
                "format_comparison": {},
            },
            "secondary_90d": {"records": [], "count": 0},
            "findings": [{
                "finding": "No data",
                "supporting_record_ids": [],
                "sample_size": 0,
                "data_period": "28d",
                "missing_metric_count": 0,
                "confidence": CONFIDENCE_NO_DATA,
                "limitations": ["none"],
                "recommended_action": "collect data",
            }],
            "experiments": [],
        }

    def test_malformed_analysis_raises_valueerror(self):
        with self.assertRaises(ValueError):
            render_channel_report_md("not a dict")
        with self.assertRaises(ValueError):
            render_channel_report_md({"channel": "snapbakchod"})
        with self.assertRaises(ValueError):
            render_channel_report_md({"channel": "snapbakchod", "primary_28d": {}, "secondary_90d": {}, "findings": [], "experiments": []})

    def test_markdown_injection_neutralized(self):
        analysis = self._minimal_analysis()
        analysis["findings"] = [{
            "finding": "Top performer: A\n## Fake Heading\n# Another",
            "supporting_record_ids": [],
            "sample_size": 1,
            "data_period": "28d",
            "missing_metric_count": 0,
            "confidence": CONFIDENCE_LOW,
            "limitations": ["none"],
            "recommended_action": "act",
        }]
        md, _ = render_channel_report_md(analysis)
        self.assertNotIn("\n## Fake Heading", md)
        self.assertNotIn("\n# Another", md)

    def test_secrets_redacted_in_markdown(self):
        analysis = self._minimal_analysis()
        analysis["findings"] = [{
            "finding": "Token: ghp_" "1234567890abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ012345",
            "supporting_record_ids": [],
            "sample_size": 1,
            "data_period": "28d",
            "missing_metric_count": 0,
            "confidence": CONFIDENCE_LOW,
            "limitations": ["none"],
            "recommended_action": "act",
        }]
        md, _ = render_channel_report_md(analysis)
        self.assertNotIn("ghp_1234567890", md)
        self.assertIn("[REDACTED]", md)

    def test_manifest_shape_unchanged(self):
        analysis = self._minimal_analysis()
        md, manifest = render_channel_report_md(analysis)
        self.assertEqual(manifest["output_dir"], "output/realworld-bulk-1/analytics/snapbakchod")
        self.assertEqual(len(manifest["files"]), 3)
        self.assertEqual(manifest["files"][0]["name"], "snapbakchod_report.md")
        self.assertEqual(manifest["files"][1]["name"], "snapbakchod_findings.json")
        self.assertEqual(manifest["files"][2]["name"], "snapbakchod_experiments.json")


# =====================================================================
# Gap 9: write_outputs validation
# =====================================================================
class TestGap9_WriteOutputs(unittest.TestCase):

    def _valid_analysis(self):
        return {
            "channel": "snapbakchod",
            "findings": [{"finding": "test", "sample_size": 1}],
            "experiments": [{"id": "exp1", "type": "IDEA_ONLY"}],
        }

    def test_write_outputs_creates_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            write_outputs(tmpdir, self._valid_analysis(), "# Report")
            base = Path(tmpdir)
            self.assertTrue((base / "snapbakchod_report.md").exists())
            self.assertTrue((base / "snapbakchod_findings.json").exists())
            self.assertTrue((base / "snapbakchod_experiments.json").exists())

    def test_non_finite_number_rejected(self):
        analysis = self._valid_analysis()
        analysis["findings"] = [{"finding": "test", "value": float("nan")}]
        with self.assertRaises(ValueError):
            write_outputs(tempfile.mkdtemp(), analysis, "# Report")

    def test_non_json_serializable_rejected(self):
        analysis = self._valid_analysis()
        analysis["findings"] = [{"finding": "test", "value": object()}]
        with self.assertRaises(ValueError):
            write_outputs(tempfile.mkdtemp(), analysis, "# Report")

    def test_markdown_must_be_str(self):
        with self.assertRaises(TypeError):
            write_outputs(tempfile.mkdtemp(), self._valid_analysis(), 123)

    def test_out_dir_must_not_be_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            f = Path(tmpdir) / "afile"
            f.write_text("x")
            with self.assertRaises(ValueError):
                write_outputs(str(f), self._valid_analysis(), "# Report")

    def test_refuses_symlink(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "target.txt"
            target.write_text("data")
            link = Path(tmpdir) / "snapbakchod_report.md"
            link.symlink_to(target)
            with self.assertRaises(ValueError):
                write_outputs(tmpdir, self._valid_analysis(), "# Report")

    def test_refuses_hardlink(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "target.txt"
            target.write_text("data")
            link = Path(tmpdir) / "snapbakchod_report.md"
            _os.link(target, link)
            with self.assertRaises(ValueError):
                write_outputs(tmpdir, self._valid_analysis(), "# Report")

    def test_secrets_redacted_before_write(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            analysis = self._valid_analysis()
            analysis["findings"] = [{"finding": "ghp_" "1234567890abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ012345"}]
            write_outputs(tmpdir, analysis, "# Report")
            content = (Path(tmpdir) / "snapbakchod_findings.json").read_text()
            self.assertNotIn("ghp_1234567890", content)
            self.assertIn("[REDACTED]", content)

    def test_atomic_write_no_partial_on_failure(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            # Force failure by making findings non-serializable
            analysis = self._valid_analysis()
            analysis["findings"] = [{"finding": "test", "value": object()}]
            with self.assertRaises(ValueError):
                write_outputs(tmpdir, analysis, "# Report")
            # No files should exist
            base = Path(tmpdir)
            self.assertFalse((base / "snapbakchod_report.md").exists())
            self.assertFalse((base / "snapbakchod_findings.json").exists())
            self.assertFalse((base / "snapbakchod_experiments.json").exists())

    def test_overwrite_regular_file_allowed(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            write_outputs(tmpdir, self._valid_analysis(), "# Report v1")
            write_outputs(tmpdir, self._valid_analysis(), "# Report v2")
            content = (Path(tmpdir) / "snapbakchod_report.md").read_text()
            self.assertIn("v2", content)


# =====================================================================
# Gap 10: metrics_dictionary units
# =====================================================================
class TestGap10_MetricsDictionary(unittest.TestCase):

    def test_units_clarified(self):
        d = metrics_dictionary()
        self.assertEqual(d["views"]["units"], "count")
        self.assertEqual(d["views"]["type"], "integer")
        self.assertEqual(d["retention"]["units"], "0-1")
        self.assertEqual(d["avg_percentage_viewed"]["units"], "0-100 percent")
        self.assertIn("unit_ambiguity", d["avg_percentage_viewed"])
        self.assertIn("NOT VERIFIED", d["avg_percentage_viewed"]["unit_ambiguity"])

    def test_derived_requires_accurate(self):
        d = metrics_dictionary()
        self.assertEqual(d["engagement_by_views"]["requires"], ["views", "likes", "comments", "shares"])
        self.assertEqual(d["views_per_day"]["requires"], ["views", "export_start", "export_end"])
        self.assertEqual(d["comment_rate"]["requires"], ["views", "comments"])
        self.assertEqual(d["share_rate"]["requires"], ["views", "shares"])


# =====================================================================
# Regression: existing behaviour preserved
# =====================================================================
class TestRegression_PreservedBehaviour(unittest.TestCase):

    def setUp(self):
        self.kwargs = _base_kwargs()

    def test_valid_parse(self):
        csv_text = HEADER + (
            "Video A,1000,500,50,10,5,20,0.5,0.6\n"
            "Video B,2000,800,100,20,10,30,0.6,0.7\n"
            "Video C,3000,1200,150,30,15,40,0.7,0.8\n"
        )
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 3)
        self.assertEqual(len(result["errors"]), 0)
        rec = result["records"][0]
        self.assertAlmostEqual(rec["views_per_day"], 1000 / 29, places=5)
        self.assertAlmostEqual(rec["engagement_by_views"], 0.065, places=5)

    def test_duplicate_dedupe_with_real_row_number(self):
        csv_text = (
            HEADER
            + "Bad,-1,1,1,1,1,1,0.5,50\n"
            + "A,100,200,1,1,1,1,0.5,50\n"
            + "A,100,200,1,1,1,1,0.5,50\n"
        )
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        dup = [e for e in result["errors"] if "duplicate" in e["error"]]
        self.assertEqual(dup[0]["row"], 4)
        self.assertNotIn("_row", result["records"][0])

    def test_wrong_channel_raises(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(HEADER, **_base_kwargs(channel="invalid"))

    def test_wrong_platform_raises(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(HEADER, **_base_kwargs(platform="tiktok"))

    def test_views_reach_separate(self):
        csv_text = HEADER + "A,100,200,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        rec = result["records"][0]
        self.assertEqual(rec["views"], 100)
        self.assertEqual(rec["reach"], 200)
        self.assertNotEqual(rec["views"], rec["reach"])

    def test_max_rows(self):
        lines = [HEADER.rstrip("\n")]
        for i in range(10001):
            lines.append(f"Video{i},{i},0,0,0,0,0,0,0")
        csv_text = "\n".join(lines)
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 10000)
        self.assertGreaterEqual(len(result["errors"]), 1)

    def test_short_row_errors_not_crashes(self):
        result = parse_csv_metrics_strict(HEADER + "OnlyTitle\n", **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertEqual(len(result["errors"]), 1)

    def test_no_data_confidence(self):
        analysis = channel_deep_analysis([], "snapbakchod", today="2025-12-01")
        self.assertEqual(analysis["primary_28d"]["confidence"], CONFIDENCE_NO_DATA)
        self.assertEqual(len(analysis["findings"]), 1)

    def test_low_sample_confidence(self):
        recs = [_make_record(title=f"V{i}", views=100 * (i + 1)) for i in range(4)]
        analysis = channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")
        self.assertEqual(analysis["primary_28d"]["confidence"], CONFIDENCE_LOW)

    def test_preliminary_confidence(self):
        recs = [_make_record(title=f"V{i}", views=100 * (i + 1)) for i in range(7)]
        analysis = channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")
        self.assertEqual(analysis["primary_28d"]["confidence"], CONFIDENCE_PRELIMINARY)

    def test_strong_confidence(self):
        recs = [_make_record(title=f"V{i}", views=100 * (i + 1)) for i in range(10)]
        analysis = channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")
        self.assertEqual(analysis["primary_28d"]["confidence"], CONFIDENCE_STRONG)


if __name__ == "__main__":
    unittest.main()
```

## D. NOT VERIFIED (Mercury R1)
Asal platform export shape/units NOT VERIFIED; avg_percentage_viewed unit ambiguity; file_sha256 format-only, match NOT VERIFIED; retention 0-1 assumption NOT VERIFIED; platform/channel allowlist project spec se hai.
