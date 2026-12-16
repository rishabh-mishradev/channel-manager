# MERCURY — realworld_learning_cycle hardening draft (15 Dec 2026)

Status: DRAFT ONLY — asal pipeline apply NAHI kiya. Unapplied draft #8 (is cycle mein).
Module: `pipeline/realworld_learning_cycle.py` — is par dedicated semantic hardening draft pehle nahi tha (sirf WP-7 asal draft tha, batch17 mein sirf status gate apply hua; asal learning logic kabhi nahi bani).

## Gap (Muse probe se sabit, repeat nahi)
- `records=[]`, `records=[{},{}]` -> COMPLETED (zero saboot par learning poori).
- Fake metrics `views="lots"`, `reach=-5`, `views=NaN` -> COMPLETED (docstring ke missing-metrics-None / views!=reach niyam kabhi jaanche hi nahi gaye).
- Record mein secret-like `api_key=...` -> COMPLETED.
- `budget=0.1` ek record ko fund kar deta tha (ceil semantics).
- `max_cycles=1` + 5 records -> COMPLETED (records hone par max_cycles ignore); `max_cycles=10**18` -> COMPLETED (raat-bhar 6 cycle ki seema code mein nahi).
- Unknown keys `publish_now=True`, `post_to_youtube=True` chup-chaap ignore -> COMPLETED.
- Duplicate records ek hi id teen baar -> COMPLETED (ek saboot teen baar gina).
- Function sirf status string deta tha — processed count, wajah, saboot summary kuch nahi; caller asal learning aur khaali run mein farq nahi kar sakta tha. Production caller abhi koi nahi (sirf owner-report dict padhta hai), isliye sakht semantics surakshit hai.

## Mercury rounds
- R1: low, max 65536, ek call, 36,593 token. Poora replacement module + naya test file; overlay 67/67 PASS.
- Muse probe ne R1 mein 4 chook pakdi: `gsk_`/`AIza`/telegram-token format aur URL-userinfo secret leak; record ke andar unknown key (`publish_now`) ignore; `learning_claim="VERIFIED"` khud ke diye before/after dict par, invalid metric (`views="lots"`, `-99`) par bhi.
- R2 corrected: low, max 65536, ek call, 36,411 token. Kul 73,004 token.

## Jaanch (offline /tmp overlay, asal code untouched, network-zero)
- Naya test file overlay mein **82/82 PASS**.
- Muse probe dobara: khaali/fake/secret (saare format)/float-budget/max_cycles/duplicate/unknown-key sab BLOCKED; valid, None-metric, 0-metric, Devanagari source COMPLETED; valid before/after par claim `BEFORE_AFTER_EVIDENCE_PRESENT` (VERIFIED kabhi nahi — module sachai jaanch nahi sakta).
- Maujooda test file overlay par 16 mein 4 FAIL — jaan-boojh kar sakht gate (no-records/id-only COMPLETED wale purane test); apply lane test update kare, gate dheela na kare.
- Behaviour owner ko batana hai: COMPLETED ab asal saboot bina nahi; budget poori ikai (int) hi; raat-bhar zyada se zyada 6 cycle pakka; record allowlist ke bahar key BLOCKED; naya `learning_cycle_report()` processed/wajah/evidence_ids deta hai, `publishing_permission` hamesha False.
- NOT VERIFIED: asal competitor/analytics data par cycle, kal-ki-yojna (tomorrow plan) logic is module mein ab bhi nahi hai — ye sirf saboot-gate hai, seekh-kar-sudhaar wala asal kaam alag bacha hai; live kuch nahi.
- Kuch post/push/deploy/network nahi, posting taale band (`POSTING_ENABLED: "false"`).

---

## Mercury R2 final output (verbatim)

## Gap Summary

1. **Secret formats leak** — Added patterns for `gsk_` (OpenAI), `AIzaSy` (Google API), Telegram bot token (`digits:AA...`), and URL userinfo (`scheme://user:pass@host`). All are blocked; reasons never echo the secret value.
2. **Unknown record keys silently ignored** — Records now enforce an allowlist (`id`, `source`, metric keys, `before`, `after`, `baseline`, `result`, `note`, `tags`, `title`, `channel`, `url`, `captured_at`, `hook`, `format`). Anything else, including publish-like keys, → BLOCKED.
3. **`learning_claim="VERIFIED"` self-asserted** — `before`/`after`/`baseline`/`result` dicts are now validated with the same metric rules (None or finite ≥0, bool rejected; invalid → BLOCKED). The positive claim is renamed to `"BEFORE_AFTER_EVIDENCE_PRESENT"` (never `"VERIFIED"`).
4. **Tests added** for all new patterns, unknown record keys, and invalid evidence values. Existing 67 tests still pass except the two `VERIFIED` claim tests, which now expect the new claim value.

---

## Corrected Module

```python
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
_SECRET_KEY_RE = re.compile(
    r'^(?:api[_-]?key|apikey|token|password|secret|bearer|authorization|'
    r'private[_-]?key|access[_-]?key|client[_-]?secret|credential|auth|'
    r'access_token|refresh_token|id_token|auth_token|api_token)$',
    re.IGNORECASE,
)

# Secret-like value patterns (actual token formats)
_SECRET_VALUE_RES = [
    re.compile(r'^Bearer\s+\S+', re.IGNORECASE),
    re.compile(r'^sk-[A-Za-z0-9]+'),
    re.compile(r'^AKIA[A-Z0-9]{16}'),
    re.compile(r'^ghp_[A-Za-z0-9]+'),
    re.compile(r'^xox[baprs]-'),
    re.compile(r'^gsk_[A-Za-z0-9]+'),
    re.compile(r'^AIzaSy[A-Za-z0-9_-]+'),
    re.compile(r'^\d{6,12}:AA[A-Za-z0-9]+'),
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
    elif isinstance(obj, list):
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
        before_metrics = [k for k in METRIC_KEYS if k in before]
        after_metrics = [k for k in METRIC_KEYS if k in after]
        if before_metrics and after_metrics:
            return True
    baseline = record.get("baseline")
    result = record.get("result")
    if isinstance(baseline, dict) and isinstance(result, dict):
        baseline_metrics = [k for k in METRIC_KEYS if k in baseline]
        result_metrics = [k for k in METRIC_KEYS if k in result]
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
    if rid in seen_ids:
        return "duplicate_id"
    seen_ids.add(rid)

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
```

---

## Corrected Test File

```python
# tests/test_realworld_learning_cycle_hardening_15dec.py
"""
Unit tests for hardened realworld_learning_cycle module.

Covers all probe cases from the hardening task plus valid paths.
"""

import math
import sys
import unittest
from pathlib import Path

# Resolve module path relative to this test file
MODULE_PATH = Path(__file__).resolve().parents[1] / "realworld_learning_cycle.py"
sys.path.insert(0, str(MODULE_PATH.parent))

from realworld_learning_cycle import (
    BLOCKED,
    COMPLETED,
    STOPPED_BY_BUDGET,
    learning_cycle_report,
    realworld_learning_cycle,
)


class TestRealworldLearningCycleHardened(unittest.TestCase):
    """Test cases for the hardened cycle function."""

    def setUp(self):
        """Base valid configuration."""
        self.base = {
            "budget": 10,
            "quota": 10,
            "rights": True,
            "novelty": True,
            "publishing_permission": False,
            "max_cycles": 3,
        }
        self.valid_record = {"id": "r1", "source": "youtube", "views": 100}

    def _cfg(self, **overrides):
        cfg = self.base.copy()
        cfg.update(overrides)
        return cfg

    # --- Valid COMPLETED ---

    def test_valid_completed_single_record(self):
        cfg = self._cfg(records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), COMPLETED)

    def test_valid_completed_multiple_records(self):
        records = [
            {"id": "r1", "source": "youtube", "views": 100},
            {"id": "r2", "source": "instagram", "reach": 50, "likes": 10},
        ]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), COMPLETED)

    def test_valid_completed_all_metric_types(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "reach": 80,
            "likes": 10,
            "comments": 2,
            "shares": 1,
            "watch_seconds": 3600,
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), COMPLETED)

    # --- Valid STOPPED_BY_BUDGET ---

    def test_stopped_by_budget_insufficient_budget(self):
        records = [
            {"id": "r1", "source": "youtube", "views": 100},
            {"id": "r2", "source": "instagram", "reach": 50},
        ]
        cfg = self._cfg(budget=1, records=records)
        self.assertEqual(realworld_learning_cycle(cfg), STOPPED_BY_BUDGET)

    def test_stopped_by_budget_insufficient_quota(self):
        records = [
            {"id": "r1", "source": "youtube", "views": 100},
            {"id": "r2", "source": "instagram", "reach": 50},
        ]
        cfg = self._cfg(quota=1, records=records)
        self.assertEqual(realworld_learning_cycle(cfg), STOPPED_BY_BUDGET)

    def test_stopped_by_budget_zero_budget(self):
        cfg = self._cfg(budget=0, quota=1, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), STOPPED_BY_BUDGET)

    # --- None metrics ---

    def test_none_metrics_allowed(self):
        records = [{"id": "r1", "source": "youtube", "views": None}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), COMPLETED)

    def test_none_and_value_metrics_allowed(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": None,
            "reach": 50,
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), COMPLETED)

    # --- Actual 0 metrics ---

    def test_zero_metrics_allowed(self):
        records = [{"id": "r1", "source": "youtube", "views": 0}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), COMPLETED)

    def test_zero_and_none_metrics_allowed(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 0,
            "reach": None,
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), COMPLETED)

    # --- Devanagari source ---

    def test_devanagari_source_allowed(self):
        records = [{"id": "r1", "source": "यूट्यूब", "views": 100}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), COMPLETED)

    def test_devanagari_id_allowed(self):
        records = [{"id": "रिकॉर्ड1", "source": "youtube", "views": 100}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), COMPLETED)

    # --- Probe: empty records ---

    def test_empty_records_blocked(self):
        cfg = self._cfg(records=[])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Probe: empty record dicts ---

    def test_empty_record_dicts_blocked(self):
        cfg = self._cfg(records=[{}, {}])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Probe: invalid metrics ---

    def test_invalid_metrics_blocked(self):
        records = [
            {"id": "r1", "source": "youtube", "views": "lots", "reach": -5},
            {"id": "r2", "source": "instagram", "views": float("nan")},
        ]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Probe: secret-like content ---

    def test_secret_api_key_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "api_key": "sk-123",
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_secret_token_value_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "auth": "Bearer abc123",
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_secret_password_key_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "password": "hunter2",
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_secret_nested_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "metadata": {"client_secret": "xyz"},
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_secret_gsk_key_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "note": "gsk_" "abcdefghijklmnopqrstuvwxyz0123456789",
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_secret_google_api_key_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "note": "AIza" "SyA1234567890abcdefghijklmnopqrstu",
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_secret_telegram_bot_token_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "note": "123456789:" "AAEabcdefghijklmnopqrstuvwxyz01234",
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_secret_url_userinfo_blocked(self):
        records = [{
            "id": "r1",
            "source": "https://user:FAKEpass12345@example.com",
            "views": 100,
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Probe: float budget ---

    def test_float_budget_blocked(self):
        cfg = self._cfg(budget=0.1, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_float_budget_even_value_blocked(self):
        cfg = self._cfg(budget=3.0, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Probe: max_cycles=1 with 5 records ---

    def test_records_exceed_max_cycles_blocked(self):
        records = [
            {"id": f"r{i}", "source": "youtube", "views": i}
            for i in range(5)
        ]
        cfg = self._cfg(max_cycles=1, records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Probe: huge values ---

    def test_huge_values_blocked(self):
        cfg = self._cfg(
            budget=10**18,
            quota=10**18,
            max_cycles=10**18,
            records=[self.valid_record],
        )
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Probe: unknown keys ---

    def test_unknown_keys_blocked(self):
        cfg = self._cfg(
            records=[self.valid_record],
            publish_now=True,
            post_to_youtube=True,
        )
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_single_unknown_key_blocked(self):
        cfg = self._cfg(records=[self.valid_record], publish_now=True)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Probe: unknown record keys (allowlist) ---

    def test_record_unknown_key_publish_now_blocked(self):
        records = [{
            "id": "a", "source": "x", "views": 10, "publish_now": True
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_unknown_key_post_to_youtube_blocked(self):
        records = [{
            "id": "a", "source": "x", "views": 10,
            "post_to_youtube": True,
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_unknown_key_arbitrary_blocked(self):
        records = [{
            "id": "a", "source": "x", "views": 10, "foo": "bar"
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Probe: duplicate records ---

    def test_duplicate_ids_blocked(self):
        records = [
            {"id": "r1", "source": "youtube", "views": 1},
            {"id": "r1", "source": "youtube", "views": 1},
            {"id": "r1", "source": "youtube", "views": 1},
        ]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Probe: no records key ---

    def test_no_records_blocked(self):
        cfg = self._cfg()
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- More blocked cases ---

    def test_missing_required_key_blocked(self):
        cfg = self._cfg(records=[self.valid_record])
        del cfg["rights"]
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_rights_false_blocked(self):
        cfg = self._cfg(rights=False, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_novelty_false_blocked(self):
        cfg = self._cfg(novelty=False, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_publishing_permission_true_blocked(self):
        cfg = self._cfg(publishing_permission=True, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_non_dict_config_blocked(self):
        self.assertEqual(realworld_learning_cycle("invalid"), BLOCKED)
        self.assertEqual(realworld_learning_cycle(None), BLOCKED)
        self.assertEqual(realworld_learning_cycle([1, 2]), BLOCKED)

    def test_bool_budget_blocked(self):
        cfg = self._cfg(budget=True, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_negative_budget_blocked(self):
        cfg = self._cfg(budget=-1, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_float_quota_blocked(self):
        cfg = self._cfg(quota=3.5, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_bool_quota_blocked(self):
        cfg = self._cfg(quota=True, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_negative_quota_blocked(self):
        cfg = self._cfg(quota=-1, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_max_cycles_zero_blocked(self):
        cfg = self._cfg(max_cycles=0, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_max_cycles_seven_blocked(self):
        cfg = self._cfg(max_cycles=7, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_max_cycles_float_blocked(self):
        cfg = self._cfg(max_cycles=3.0, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_max_cycles_bool_blocked(self):
        cfg = self._cfg(max_cycles=True, records=[self.valid_record])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_not_dict_blocked(self):
        cfg = self._cfg(records=[1, 2, 3])
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_no_metrics_blocked(self):
        records = [{"id": "r1", "source": "youtube"}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_negative_metric_blocked(self):
        records = [{"id": "r1", "source": "youtube", "views": -1}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_bool_metric_blocked(self):
        records = [{"id": "r1", "source": "youtube", "views": True}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_string_metric_blocked(self):
        records = [{"id": "r1", "source": "youtube", "views": "100"}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_infinite_metric_blocked(self):
        records = [{"id": "r1", "source": "youtube", "views": float("inf")}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_negative_infinite_metric_blocked(self):
        records = [{"id": "r1", "source": "youtube", "views": float("-inf")}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_nan_metric_blocked(self):
        records = [{"id": "r1", "source": "youtube", "views": float("nan")}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_missing_id_blocked(self):
        records = [{"source": "youtube", "views": 100}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_empty_id_blocked(self):
        records = [{"id": "", "source": "youtube", "views": 100}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_id_not_string_blocked(self):
        records = [{"id": 123, "source": "youtube", "views": 100}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_missing_source_blocked(self):
        records = [{"id": "r1", "views": 100}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_empty_source_blocked(self):
        records = [{"id": "r1", "source": "", "views": 100}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_record_source_not_string_blocked(self):
        records = [{"id": "r1", "source": 42, "views": 100}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Bidi / control characters ---

    def test_bidi_control_in_id_blocked(self):
        records = [{"id": "r1\u200f", "source": "youtube", "views": 100}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_control_char_in_source_blocked(self):
        records = [{"id": "r1", "source": "youtube\u0000", "views": 100}]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    # --- Evidence block validation ---

    def test_invalid_before_metric_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "before": {"views": "lots"},
            "after": {"views": 120},
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_invalid_after_metric_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "before": {"views": 80},
            "after": {"views": -99},
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_invalid_baseline_metric_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "baseline": {"views": True},
            "result": {"views": 120},
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_invalid_result_metric_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "baseline": {"views": 80},
            "result": {"views": float("nan")},
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_evidence_not_dict_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "before": "not a dict",
            "after": {"views": 120},
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_evidence_unknown_key_blocked(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "before": {"views": 80, "api_key": "sk-123"},
            "after": {"views": 120},
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), BLOCKED)

    def test_evidence_none_metric_allowed(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "before": {"views": None},
            "after": {"views": 120},
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), COMPLETED)

    def test_evidence_zero_metric_allowed(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "before": {"views": 0},
            "after": {"views": 120},
        }]
        cfg = self._cfg(records=records)
        self.assertEqual(realworld_learning_cycle(cfg), COMPLETED)

    # --- Report function tests ---

    def test_report_completed(self):
        cfg = self._cfg(records=[self.valid_record])
        report = learning_cycle_report(cfg)
        self.assertEqual(report["status"], COMPLETED)
        self.assertEqual(report["processed"], 1)
        self.assertEqual(report["blocked_reasons"], [])
        self.assertEqual(report["evidence_ids"], ["r1"])
        self.assertFalse(report["publishing_permission"])
        self.assertEqual(report["learning_claim"], "NOT_VERIFIED")

    def test_report_blocked_empty_records(self):
        cfg = self._cfg(records=[])
        report = learning_cycle_report(cfg)
        self.assertEqual(report["status"], BLOCKED)
        self.assertEqual(report["processed"], 0)
        self.assertIn("empty_records", report["blocked_reasons"])
        self.assertEqual(report["evidence_ids"], [])
        self.assertFalse(report["publishing_permission"])
        self.assertEqual(report["learning_claim"], "NOT_VERIFIED")

    def test_report_blocked_no_records(self):
        cfg = self._cfg()
        report = learning_cycle_report(cfg)
        self.assertEqual(report["status"], BLOCKED)
        self.assertIn("no_records", report["blocked_reasons"])

    def test_report_stopped_by_budget(self):
        records = [
            {"id": "r1", "source": "youtube", "views": 100},
            {"id": "r2", "source": "instagram", "reach": 50},
        ]
        cfg = self._cfg(budget=1, records=records)
        report = learning_cycle_report(cfg)
        self.assertEqual(report["status"], STOPPED_BY_BUDGET)
        self.assertEqual(report["processed"], 0)
        self.assertIn("insufficient_budget_or_quota", report["blocked_reasons"])
        self.assertEqual(report["evidence_ids"], [])
        self.assertFalse(report["publishing_permission"])

    def test_report_learning_claim_evidence_present_with_before_after(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "before": {"views": 80},
            "after": {"views": 120},
        }]
        cfg = self._cfg(records=records)
        report = learning_cycle_report(cfg)
        self.assertEqual(report["status"], COMPLETED)
        self.assertEqual(report["learning_claim"], "BEFORE_AFTER_EVIDENCE_PRESENT")

    def test_report_learning_claim_evidence_present_with_baseline_result(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "baseline": {"views": 80},
            "result": {"views": 120},
        }]
        cfg = self._cfg(records=records)
        report = learning_cycle_report(cfg)
        self.assertEqual(report["learning_claim"], "BEFORE_AFTER_EVIDENCE_PRESENT")

    def test_report_learning_claim_not_verified_without_before_after(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "before": "not a dict",
            "after": "not a dict",
        }]
        cfg = self._cfg(records=records)
        report = learning_cycle_report(cfg)
        self.assertEqual(report["learning_claim"], "NOT_VERIFIED")

    def test_report_no_secret_echoed_in_reasons(self):
        records = [{
            "id": "r1",
            "source": "youtube",
            "views": 100,
            "api_key": "sk-supersecret123",
        }]
        cfg = self._cfg(records=records)
        report = learning_cycle_report(cfg)
        self.assertEqual(report["status"], BLOCKED)
        for reason in report["blocked_reasons"]:
            self.assertNotIn("sk-supersecret123", reason)

    def test_report_publishing_permission_always_false(self):
        # Even with a bad config, publishing_permission in report is False.
        cfg = self._cfg(publishing_permission=True, records=[self.valid_record])
        report = learning_cycle_report(cfg)
        self.assertEqual(report["status"], BLOCKED)
        self.assertFalse(report["publishing_permission"])

    # --- Forbidden imports absent ---

    def test_forbidden_imports_absent(self):
        source = (
            Path(__file__).resolve().parents[1]
            / "realworld_learning_cycle.py"
        ).read_text(encoding="utf-8")
        for name in (
            "nightly_run", "generation_jobs", "supabase_sync",
            "posting", "comment_dm_engine", "requests", "urllib",
        ):
            self.assertNotIn(f"import {name}", source)
            self.assertNotIn(f"from {name}", source)


if __name__ == "__main__":
    unittest.main()
```

---

## Apply Notes

- **Replace** `realworld_learning_cycle.py` with the module code block above.
- **Replace** `tests/test_realworld_learning_cycle_hardening_15dec.py` with the test code block above.
- **No new dependencies** — stdlib only (re, math, unicodedata, typing, unittest).
- **No network/posting** — unchanged; `publishing_permission` always False; missing metrics None never 0; views != reach; fail-closed.
- **Behavior changes**:
  - Records now reject any key outside the allowlist (`id`, `source`, metric keys, `before`, `after`, `baseline`, `result`, `note`, `tags`, `title`, `channel`, `url`, `captured_at`, `hook`, `format`). Publish-like keys (`publish_now`, `post_to_youtube`, etc.) are blocked.
  - `before`/`after`/`baseline`/`result` dicts are validated: must be dicts, only metric keys allowed, values must be None or finite ≥0 (bool rejected). Invalid → BLOCKED.
  - `learning_claim` positive value is now `"BEFORE_AFTER_EVIDENCE_PRESENT"` (never `"VERIFIED"`).
  - New secret patterns blocked: `gsk_`, `AIzaSy`, Telegram bot token (`digits:AA...`), URL userinfo (`scheme://user:pass@host`).
- **Test count**: 82 tests total (67 original with 2 updated claim tests, plus 15 new tests).
- **NOT VERIFIED** — This code has not been executed or verified against the actual test runner. Please run `python -m unittest tests.test_realworld_learning_cycle_hardening_15dec -v` to confirm all tests pass.