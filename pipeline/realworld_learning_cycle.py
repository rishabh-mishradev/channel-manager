# realworld_learning_cycle.py
"""
Real-world learning cycle module for Channel Manager (hardened).

This module implements a fail-closed cycle that either completes successfully,
stops due to budget/quota exhaustion, or is blocked due to invalid/missing inputs
or unmet rights/novelty requirements.

Status codes:
    - COMPLETED: All records processed within budget, quota, and max_cycles.
    - STOPPED_BY_BUDGET: Budget or quota exhausted before completion.
    - BLOCKED: Input validation failed or rights/novelty/publishing_permission violated.

Hard rules:
    - No network access.
    - No posting/upload/schedule/reply.
    - publishing_permission must always be False.
    - Missing metrics are None, never 0.
    - Actual 0 stays 0.
    - Views != reach.
    - No fabricated data.
    - Fail-closed on malformed input.
    - Standard library only.
    - COMPLETED requires real evidence (non-empty records with valid metrics).
"""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Any, Dict, List, Optional, Set, Tuple

# Status constants
COMPLETED = "COMPLETED"
STOPPED_BY_BUDGET = "STOPPED_BY_BUDGET"
BLOCKED = "BLOCKED"

# Default maximum number of cycles
DEFAULT_MAX_CYCLES = 6
MAX_CYCLES_HARD_CAP = 6

# Allowed top-level config keys
ALLOWED_KEYS = frozenset({
    "budget", "quota", "rights", "novelty",
    "publishing_permission", "max_cycles", "records",
})

# Metric keys that are recognized
METRIC_KEYS = frozenset({
    "views", "reach", "likes", "comments", "shares", "watch_seconds",
})

# Allowed record keys (allowlist)
ALLOWED_RECORD_KEYS = frozenset({
    "id", "source",
    "views", "reach", "likes", "comments", "shares", "watch_seconds",
    "before", "after", "baseline", "result",
    "note", "tags", "title", "channel", "url", "captured_at",
    "hook", "format",
})

# Secret-like key patterns (exact or compound key names)
# apply-adapt: compound naam (my_api_key) bhi; separator-boundary se
# "author"/"tokenizer" galat nahi pakdega.
_SECRET_KEY_RE = re.compile(
    r'(?:^|[_-])(?:api[_-]?key|apikey|token|password|secret|bearer|authorization|'
    r'private[_-]?key|access[_-]?key|client[_-]?secret|credential|auth|'
    r'access_token|refresh_token|id_token|auth_token|api_token)(?:[_-]|$)',
    re.IGNORECASE,
)

# Secret-like value patterns (actual token formats)
# apply-adapt: ^ anchor hataaya — beech-string secret (note/id) bhi leak tha,
# evidence_ids mein id echo hota hai. \b se "task-1" jaisi galat pakad nahi.
_SECRET_VALUE_RES = [
    re.compile(r'\bBearer\s+\S+', re.IGNORECASE),
    re.compile(r'\bsk-[A-Za-z0-9]+'),
    re.compile(r'\bAKIA[A-Z0-9]{16}'),
    re.compile(r'\bghp_[A-Za-z0-9]+'),
    re.compile(r'\bxox[baprs]-'),
    re.compile(r'\bgsk_[A-Za-z0-9]+'),
    re.compile(r'\bAIzaSy[A-Za-z0-9_-]+'),
    re.compile(r'\b\d{6,12}:AA[A-Za-z0-9]+'),
    re.compile(r'https?://[^/\s@]+@'),
]

# Secret assignment pattern in string values
_SECRET_ASSIGNMENT_RE = re.compile(
    r'(api[_-]?key|apikey|token|password|secret|bearer|authorization)\s*[=:]',
    re.IGNORECASE,
)


def _is_finite_number(value: Any) -> bool:
    """Return True if value is a finite number (int or float), not bool."""
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return math.isfinite(float(value))
    return False


def _is_valid_metric(value: Any) -> bool:
    """Metric must be None or a finite number >= 0."""
    if value is None:
        return True
    if not _is_finite_number(value):
        return False
    return value >= 0


def _has_secret_like_content(obj: Any) -> bool:
    """Recursively check for secret-like content in a record."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            if _SECRET_KEY_RE.search(str(key)):
                return True
            if _has_secret_like_content(value):
                return True
    elif isinstance(obj, str):
        for pattern in _SECRET_VALUE_RES:
            if pattern.search(obj):
                return True
        if _SECRET_ASSIGNMENT_RE.search(obj):
            return True
    elif isinstance(obj, (list, tuple, set, frozenset)):
        for item in obj:
            if _has_secret_like_content(item):
                return True
    return False


def _has_bidi_or_control(text: str) -> bool:
    """Check for bidirectional or control characters in text."""
    for ch in text:
        cat = unicodedata.category(ch)
        if cat in ('Cf', 'Cc'):
            return True
    return False


def _has_before_after_evidence(record: Dict[str, Any]) -> bool:
    """Return True if record carries before/after evidence dicts."""
    before = record.get("before")
    after = record.get("after")
    if isinstance(before, dict) and isinstance(after, dict):
        # apply-adapt: sirf None metric = saboot nahi, claim nahi milega
        before_metrics = [k for k in METRIC_KEYS if before.get(k) is not None]
        after_metrics = [k for k in METRIC_KEYS if after.get(k) is not None]
        if before_metrics and after_metrics:
            return True
    baseline = record.get("baseline")
    result = record.get("result")
    if isinstance(baseline, dict) and isinstance(result, dict):
        baseline_metrics = [k for k in METRIC_KEYS if baseline.get(k) is not None]
        result_metrics = [k for k in METRIC_KEYS if result.get(k) is not None]
        if baseline_metrics and result_metrics:
            return True
    return False


def _validate_record(record: Any, seen_ids: Set[str]) -> Optional[str]:
    """
    Validate a single record. Returns an error reason string or None if valid.
    """
    if not isinstance(record, dict):
        return "record_not_dict"

    # Check for secret-like content
    if _has_secret_like_content(record):
        return "secret_like_content"

    # Check for unknown record keys (allowlist enforcement)
    unknown_record_keys = set(record.keys()) - ALLOWED_RECORD_KEYS
    if unknown_record_keys:
        return "unknown_record_keys"

    # id must be non-empty string
    rid = record.get("id")
    if not isinstance(rid, str) or not rid.strip():
        return "invalid_id"
    if _has_bidi_or_control(rid):
        return "bidi_control_in_id"
    if rid.strip() in seen_ids:  # apply-adapt: " r1 " alag saboot nahi
        return "duplicate_id"
    seen_ids.add(rid.strip())

    # source must be non-empty string
    source = record.get("source")
    if not isinstance(source, str) or not source.strip():
        return "invalid_source"
    if _has_bidi_or_control(source):
        return "bidi_control_in_source"

    # Must have at least one metric key
    metric_keys_present = [k for k in METRIC_KEYS if k in record]
    if not metric_keys_present:
        return "no_metrics"

    # Validate metrics
    for key in metric_keys_present:
        if not _is_valid_metric(record[key]):
            return f"invalid_metric_{key}"

    # Validate before/after/baseline/result evidence blocks
    for evidence_key in ("before", "after", "baseline", "result"):
        if evidence_key in record:
            ev = record[evidence_key]
            if not isinstance(ev, dict):
                return f"invalid_{evidence_key}"
            # Evidence dicts may only contain metric keys
            unknown_ev_keys = set(ev.keys()) - METRIC_KEYS
            if unknown_ev_keys:
                return f"invalid_{evidence_key}_keys"
            # Validate metric values with the same rules as record metrics
            for k, v in ev.items():
                if not _is_valid_metric(v):
                    return f"invalid_{evidence_key}_{k}"

    return None


def _validate_config(config: Any) -> Tuple[bool, List[str], Optional[Dict[str, Any]]]:
    """
    Validate the config. Returns (ok, blocked_reasons, normalized_config).
    """
    blocked_reasons: List[str] = []

    if not isinstance(config, dict):
        return False, ["config_not_dict"], None

    # Check for unknown keys
    unknown_keys = set(config.keys()) - ALLOWED_KEYS
    if unknown_keys:
        blocked_reasons.append("unknown_keys")

    # Required keys
    required = ("budget", "quota", "rights", "novelty", "publishing_permission")
    for key in required:
        if key not in config:
            blocked_reasons.append(f"missing_{key}")

    if blocked_reasons:
        return False, blocked_reasons, None

    budget = config["budget"]
    quota = config["quota"]
    rights = config["rights"]
    novelty = config["novelty"]
    pub_perm = config["publishing_permission"]

    # Budget: must be int >= 0, not bool
    if not isinstance(budget, int) or isinstance(budget, bool) or budget < 0:
        blocked_reasons.append("invalid_budget")

    # Quota: must be int >= 0, not bool
    if not isinstance(quota, int) or isinstance(quota, bool) or quota < 0:
        blocked_reasons.append("invalid_quota")

    # Rights: must be exactly True
    if rights is not True:
        blocked_reasons.append("rights_not_true")

    # Novelty: must be exactly True
    if novelty is not True:
        blocked_reasons.append("novelty_not_true")

    # Publishing permission: must be exactly False
    if pub_perm is not False:
        blocked_reasons.append("publishing_permission_not_false")

    # max_cycles
    max_cycles = config.get("max_cycles", DEFAULT_MAX_CYCLES)
    if not isinstance(max_cycles, int) or isinstance(max_cycles, bool):
        blocked_reasons.append("invalid_max_cycles")
    elif max_cycles < 1 or max_cycles > MAX_CYCLES_HARD_CAP:
        blocked_reasons.append("max_cycles_out_of_range")

    # Records
    records = config.get("records", None)
    if records is None:
        blocked_reasons.append("no_records")
    elif not isinstance(records, list):
        blocked_reasons.append("records_not_list")
    elif len(records) == 0:
        blocked_reasons.append("empty_records")

    if blocked_reasons:
        return False, blocked_reasons, None

    # At this point, basic types are validated.
    # Check records length vs max_cycles (hard cap) before iterating,
    # so huge inputs fail fast without hanging.
    if len(records) > max_cycles:
        return False, ["records_exceed_max_cycles"], None

    # Validate each record
    seen_ids: Set[str] = set()
    for i, record in enumerate(records):
        err = _validate_record(record, seen_ids)
        if err:
            return False, [f"record_{i}_{err}"], None

    return True, [], {
        "budget": budget,
        "quota": quota,
        "max_cycles": max_cycles,
        "records": records,
    }


def realworld_learning_cycle(config: Dict[str, Any]) -> str:
    """
    Execute a real-world learning cycle based on the provided configuration.

    Args:
        config: Dictionary with keys:
            - budget (int): Available budget in whole units. Must be >= 0.
            - quota (int): Available quota. Must be >= 0.
            - rights (bool): Must be exactly True.
            - novelty (bool): Must be exactly True.
            - publishing_permission (bool): Must be exactly False.
            - max_cycles (int, optional): Maximum cycles, 1..6. Default 6.
            - records (list): Non-empty list of evidence records.

    Returns:
        str: One of COMPLETED, STOPPED_BY_BUDGET, BLOCKED.

    Raises:
        No exceptions; all errors are converted to BLOCKED.
    """
    try:
        ok, reasons, norm = _validate_config(config)
        if not ok:
            return BLOCKED

        records = norm["records"]
        if len(records) > norm["budget"] or len(records) > norm["quota"]:
            return STOPPED_BY_BUDGET

        return COMPLETED
    except Exception:
        return BLOCKED


def learning_cycle_report(config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Return a detailed report about the learning cycle.

    Returns a dict with:
        - status: COMPLETED / STOPPED_BY_BUDGET / BLOCKED
        - processed: int (number of records processed)
        - blocked_reasons: list of short strings (never echo secret values)
        - evidence_ids: list of record IDs
        - publishing_permission: always False
        - learning_claim: NOT_VERIFIED or BEFORE_AFTER_EVIDENCE_PRESENT
    """
    try:
        ok, reasons, norm = _validate_config(config)
    except Exception:
        return {
            "status": BLOCKED,
            "processed": 0,
            "blocked_reasons": ["internal_error"],
            "evidence_ids": [],
            "publishing_permission": False,
            "learning_claim": "NOT_VERIFIED",
        }

    if not ok:
        return {
            "status": BLOCKED,
            "processed": 0,
            "blocked_reasons": reasons,
            "evidence_ids": [],
            "publishing_permission": False,
            "learning_claim": "NOT_VERIFIED",
        }

    records = norm["records"]

    # Check budget/quota
    if len(records) > norm["budget"] or len(records) > norm["quota"]:
        return {
            "status": STOPPED_BY_BUDGET,
            "processed": 0,
            "blocked_reasons": ["insufficient_budget_or_quota"],
            "evidence_ids": [],
            "publishing_permission": False,
            "learning_claim": "NOT_VERIFIED",
        }

    # Check for before/after evidence
    has_before_after = any(_has_before_after_evidence(r) for r in records)

    evidence_ids = [r["id"] for r in records]

    return {
        "status": COMPLETED,
        "processed": len(records),
        "blocked_reasons": [],
        "evidence_ids": evidence_ids,
        "publishing_permission": False,
        "learning_claim": "BEFORE_AFTER_EVIDENCE_PRESENT" if has_before_after else "NOT_VERIFIED",
    }


if __name__ == "__main__":
    # Quick self-test (not part of unit tests)
    example = {
        "budget": 10,
        "quota": 10,
        "rights": True,
        "novelty": True,
        "publishing_permission": False,
        "max_cycles": 3,
        "records": [
            {"id": "r1", "source": "youtube", "views": 100},
        ],
    }
    print(realworld_learning_cycle(example))  # COMPLETED
    print(learning_cycle_report(example))
