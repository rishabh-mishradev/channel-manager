# Mercury novelty_lifecycle hardening draft — 15 Dec 2026

Status: DRAFT ONLY. Asal pipeline apply nahi kiya. Posting taale band, kuch post/deploy/push/network/secrets/migration nahi.

## Gap (probe se sabit, asal code par)
- `reserve` ttl -10/0/True accept (pehle se expired reservation ok); ttl 'x'/NaN/10**18 crash. now_iso malformed crash.
- `start_generation`/`commit_generated` lease_version 'x' crash, True == 1 pass.
- `commit_generated` mein expiry check hi nahi — expires_at ke ek saal baad commit GENERATED. asset_sha=123 crash.
- candidate_fp list-value unhashable crash, bina 'value' key KeyError crash.
- `_append_event` seq='x' crash. `expire()` partial mutation: pehla EXPIRED+event, dusra malformed par blocked par pehla mutation bacha raha.
- TRANSITIONS mein REJECTED -> PUBLISHED allowed tha — rejected creative publish raasta.
- job_id sirf spaces, lease_owner=123 accept. candidate_fp aliasing: caller baad mein badle toh stored reservation badal jaata tha.
- Same job+channel alag fingerprint par chup duplicate ok. Duplicate reservation_id par pehla row chup chun liya jaata tha. Blocked return par bhi state mein missing keys jud jaate the (mutation).

## Mercury rounds (low, max 65536, ek-ek call)
- Round 1: 17,757 token. Module Muse probe 50/50 PASS; apne test 42/43 (expire test mein duplicate reserve se dusra reservation bana hi nahi, IndexError — test ki galti).
- Corrected round (sirf test file): 9,782 token. Test 43/43 PASS.
- Kul 27,539 token.

## Test (offline asal run, /tmp overlay, network-zero)
- Naya hardening test 43/43 PASS, Muse probe 50/50 PASS (blocked par state deep-compare unchanged samet).
- Maujooda novelty overlay: dashboard 15/15, fault-injection 10/10, fingerprints 21/21, registry 13/13, similarity 9/9, schedule-resume 2/2 PASS.

## Behaviour badlav (owner ko batana hai)
- ttl sirf exact int 1..86400 (bool/float/str reject). lease_version exact int >=1.
- REJECTED -> PUBLISHED band. Same job alag fingerprint ab conflict blocked, duplicate nahi.
- Expired reservation commit blocked. Har blocked return par state bilkul unchanged.
- Duplicate reservation_id malformed blocked. job_id/lease_owner whitespace/non-str blocked.

## Apply-ready
Haan, draft ke roop mein — poori file replacement `pipeline/novelty_lifecycle.py` + naya test `pipeline/tests/test_novelty_lifecycle_hardening.py`, phir poori suite (Windows laptop samet) + laptop copy/commit/push/CI. Live reservation run NOT VERIFIED.

## Draft module
```python
# pipeline/novelty_lifecycle.py
"""
Hardened novelty lifecycle management.
"""
from datetime import datetime, timedelta, timezone
import re
import uuid
from typing import Any, Dict, List, Optional, Set, Tuple

STATES: Tuple[str, ...] = (
    "CANDIDATE", "CHECKING", "BLOCKED", "HOLD", "RESERVED",
    "GENERATING", "GENERATED", "FAILED", "EXPIRED", "RELEASED",
    "APPROVAL_PENDING", "APPROVED", "REJECTED", "PUBLISHED",
    "RECHECK_REQUIRED",
)

TRANSITIONS: Dict[str, Set[str]] = {
    "CANDIDATE": {"CHECKING", "HOLD"},
    "CHECKING": {"RESERVED", "BLOCKED", "HOLD", "RECHECK_REQUIRED"},
    "BLOCKED": set(),
    "HOLD": {"CHECKING", "CANDIDATE", "RELEASED"},
    "RESERVED": {"GENERATING", "RELEASED", "EXPIRED", "HOLD", "BLOCKED"},
    "GENERATING": {"GENERATED", "FAILED", "RELEASED", "EXPIRED", "HOLD"},
    "GENERATED": {"APPROVAL_PENDING", "RELEASED", "FAILED", "HOLD"},
    "FAILED": set(),
    "EXPIRED": set(),
    "RELEASED": set(),
    "APPROVAL_PENDING": {"APPROVED", "REJECTED", "RECHECK_REQUIRED", "HOLD"},
    "APPROVED": {"PUBLISHED", "RELEASED", "HOLD"},
    "REJECTED": {"CANDIDATE"},  # removed PUBLISHED
    "PUBLISHED": set(),
    "RECHECK_REQUIRED": {"CHECKING", "CANDIDATE", "HOLD"},
}

def validate_transition(old: str, new: str) -> bool:
    """Return True if transition is allowed, False otherwise (never raises)."""
    if not isinstance(old, str) or not isinstance(new, str):
        return False
    return old in TRANSITIONS and new in TRANSITIONS[old]

def _parse_iso(s: str) -> datetime:
    """Parse ISO string to aware UTC datetime. Raises ValueError on malformed."""
    if not isinstance(s, str):
        raise ValueError("not a string")
    s = s.strip()
    if not s:
        raise ValueError("empty string")
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)

def _format_iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()

def _blocked(verdict: str, message: str) -> Dict[str, Any]:
    return {"ok": False, "status": "blocked", "verdict": verdict, "message": message}

def _state_is_valid(state: Any) -> bool:
    """Check state structure without mutating. Returns True if state is a dict
    and any present keys are lists of dicts."""
    if not isinstance(state, dict):
        return False
    for key in ("noveltyReservations", "noveltyEvents"):
        if key in state:
            val = state[key]
            if not isinstance(val, list):
                return False
            for item in val:
                if not isinstance(item, dict):
                    return False
    return True

def _ensure_state_keys(state: Dict[str, Any]) -> None:
    """Add missing keys as empty lists. Call only on success path."""
    for key in ("noveltyReservations", "noveltyEvents"):
        if key not in state:
            state[key] = []

def _find_reservations(state: Dict[str, Any], reservation_id: str) -> List[Dict[str, Any]]:
    """Return all reservations matching reservation_id."""
    return [r for r in state.get("noveltyReservations", []) if r.get("reservation_id") == reservation_id]

def _safe_is_active(r: Dict[str, Any], now_dt: datetime) -> bool:
    """Return True if reservation is active (RESERVED/GENERATING) and not expired.
    Never raises; malformed expires_at -> False."""
    if r.get("status") not in ("RESERVED", "GENERATING"):
        return False
    try:
        exp = _parse_iso(r["expires_at"])
        return exp > now_dt
    except Exception:
        return False

def _available_values(fp: Any) -> Set[str]:
    """Extract set of available fingerprint values. Robust to malformed input."""
    if not isinstance(fp, dict):
        return set()
    vals = set()
    for item in fp.values():
        if isinstance(item, dict):
            v = item.get("value")
            if isinstance(v, str) and v and v != "NOT_AVAILABLE":
                vals.add(v)
    return vals

def _append_event(
    state: Dict[str, Any],
    event_type: str,
    channel: str,
    job_id: str,
    reservation_id: Optional[str] = None,
    creative_id: Optional[str] = None,
    reason: Optional[str] = None,
    now_iso: str = "",
    idempotency_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Append event, handling malformed existing events. Returns the event."""
    events = state["noveltyEvents"]

    # Idempotency: only match if key is non-empty string
    if isinstance(idempotency_key, str) and idempotency_key:
        for ev in events:
            if ev.get("idempotency_key") == idempotency_key:
                return ev

    # Compute max valid seq
    max_seq = 0
    for ev in events:
        seq = ev.get("seq")
        if isinstance(seq, int) and not isinstance(seq, bool) and seq >= 0:
            if seq > max_seq:
                max_seq = seq
    seq = max_seq + 1

    prior_event_id = None
    if events:
        last = events[-1]
        if isinstance(last, dict):
            prior_event_id = last.get("event_id")

    new_event = {
        "seq": seq,
        "event_id": uuid.uuid4().hex,
        "event_type": event_type,
        "channel": channel,
        "job_id": job_id,
        "reservation_id": reservation_id,
        "creative_id": creative_id,
        "reason": reason,
        "timestamp": now_iso,
        "idempotency_key": idempotency_key,
        "prior_event_id": prior_event_id,
    }
    events.append(new_event)
    return new_event

def reserve(
    state: Dict[str, Any],
    channel: str,
    job_id: str,
    candidate_fp: Dict[str, Any],
    now_iso: str,
    ttl_seconds: int = 3600,
    lease_owner: str = "nightly",
) -> Dict[str, Any]:
    # Validate channel
    if channel not in ("snap", "editing", "ramtech"):
        return _blocked("NOVELTY_CHECK_BLOCKED", "channel must be snap/editing/ramtech")
    # Validate job_id
    if not isinstance(job_id, str) or not job_id.strip():
        return _blocked("NOVELTY_CHECK_BLOCKED", "job_id must be non-empty string")
    # Validate lease_owner
    if not isinstance(lease_owner, str) or not lease_owner.strip():
        return _blocked("NOVELTY_CHECK_BLOCKED", "lease_owner must be non-empty string")
    # Validate ttl_seconds
    if not isinstance(ttl_seconds, int) or isinstance(ttl_seconds, bool) or not (1 <= ttl_seconds <= 86400):
        return _blocked("NOVELTY_CHECK_BLOCKED", "ttl_seconds must be int in 1..86400")
    # Validate now_iso
    try:
        now_dt = _parse_iso(now_iso)
    except Exception:
        return _blocked("NOVELTY_CHECK_BLOCKED", "malformed now_iso")
    # Validate state structure (no mutation)
    if not _state_is_valid(state):
        return _blocked("NOVELTY_CHECK_BLOCKED", "malformed state")
    # Validate candidate_fp
    if not isinstance(candidate_fp, dict):
        return _blocked("NOVELTY_CHECK_BLOCKED", "candidate_fp must be dict")
    cand_vals = _available_values(candidate_fp)
    if not cand_vals:
        return _blocked("NOVELTY_CHECK_BLOCKED", "candidate_fp must have at least one available value")

    reservations = state.get("noveltyReservations", [])

    # Idempotent active reservation same job+channel
    for r in reservations:
        if r.get("job_id") == job_id and r.get("channel") == channel and _safe_is_active(r, now_dt):
            other_vals = _available_values(r.get("candidate_fingerprint"))
            if other_vals == cand_vals:
                # Duplicate with same fingerprint values -> ok
                return {"ok": True, "duplicate": True, "reservation": r}
            else:
                return _blocked("NOVELTY_RESERVED_CONFLICT", "active reservation with different fingerprint values")

    # Conflict: same channel, different job, shared available fingerprint value
    for r in reservations:
        if r.get("channel") == channel and r.get("job_id") != job_id and _safe_is_active(r, now_dt):
            other_vals = _available_values(r.get("candidate_fingerprint"))
            if cand_vals & other_vals:
                return _blocked("NOVELTY_RESERVED_CONFLICT", "active reservation conflict on shared fingerprint value")

    # All checks passed -> now mutate
    _ensure_state_keys(state)
    reservations = state["noveltyReservations"]

    reservation_id = uuid.uuid4().hex
    creative_id = uuid.uuid4().hex
    new_r = {
        "reservation_id": reservation_id,
        "creative_id": creative_id,
        "job_id": job_id,
        "channel": channel,
        "candidate_fingerprint": __import__("copy").deepcopy(candidate_fp),
        "status": "RESERVED",
        "created_at": now_iso,
        "expires_at": _format_iso(now_dt + timedelta(seconds=ttl_seconds)),
        "lease_owner": lease_owner,
        "lease_version": 1,
        "policy_version": "novelty-v1",
    }
    reservations.append(new_r)
    _append_event(state, "NOVELTY_RESERVED", channel, job_id,
                  reservation_id=reservation_id, creative_id=creative_id,
                  now_iso=now_iso, idempotency_key=f"{reservation_id}:NOVELTY_RESERVED")
    return {"ok": True, "reservation": new_r}

def start_generation(
    state: Dict[str, Any],
    reservation_id: str,
    lease_version: int,
    now_iso: str,
) -> Dict[str, Any]:
    # Validate reservation_id
    if not isinstance(reservation_id, str) or not reservation_id.strip():
        return _blocked("MALFORMED_STATE", "reservation_id must be non-empty string")
    # Validate lease_version
    if not isinstance(lease_version, int) or isinstance(lease_version, bool) or lease_version < 1:
        return _blocked("LEASE_VERSION_MISMATCH", "lease_version must be int >=1")
    # Validate now_iso
    try:
        now_dt = _parse_iso(now_iso)
    except Exception:
        return _blocked("MALFORMED_STATE", "malformed now_iso")
    # Validate state
    if not _state_is_valid(state):
        return _blocked("MALFORMED_STATE", "malformed state")

    matches = _find_reservations(state, reservation_id)
    if len(matches) > 1:
        return _blocked("MALFORMED_STATE", "duplicate reservation_id")
    if not matches:
        return _blocked("RESERVATION_NOT_FOUND", "reservation not found")
    r = matches[0]

    if r.get("status") != "RESERVED":
        return _blocked("INVALID_STATUS", f"status is {r.get('status')}, expected RESERVED")

    # Validate stored lease_version
    stored_lv = r.get("lease_version")
    if not isinstance(stored_lv, int) or isinstance(stored_lv, bool) or stored_lv < 1:
        return _blocked("MALFORMED_RESERVATION", "stored lease_version malformed")
    if stored_lv != lease_version:
        return _blocked("LEASE_VERSION_MISMATCH", "lease_version mismatch")

    # Check expiry
    try:
        exp = _parse_iso(r["expires_at"])
        if exp <= now_dt:
            return _blocked("RESERVATION_EXPIRED", "reservation expired")
    except Exception:
        return _blocked("MALFORMED_RESERVATION", "invalid expires_at")

    # Mutate
    _ensure_state_keys(state)
    r["status"] = "GENERATING"
    _append_event(state, "GENERATION_STARTED", r.get("channel", ""), r.get("job_id", ""),
                  reservation_id=reservation_id, creative_id=r.get("creative_id"),
                  now_iso=now_iso, idempotency_key=f"{reservation_id}:GENERATION_STARTED")
    return {"ok": True, "reservation": r}

def commit_generated(
    state: Dict[str, Any],
    reservation_id: str,
    lease_version: int,
    asset_sha: str,
    now_iso: str,
) -> Dict[str, Any]:
    # Validate reservation_id
    if not isinstance(reservation_id, str) or not reservation_id.strip():
        return _blocked("MALFORMED_STATE", "reservation_id must be non-empty string")
    # Validate lease_version
    if not isinstance(lease_version, int) or isinstance(lease_version, bool) or lease_version < 1:
        return _blocked("LEASE_VERSION_MISMATCH", "lease_version must be int >=1")
    # Validate asset_sha
    if not isinstance(asset_sha, str):
        return _blocked("INVALID_ASSET_SHA", "asset_sha must be string")
    if not re.fullmatch(r"sha256-[0-9a-f]{64}", asset_sha):
        return _blocked("INVALID_ASSET_SHA", "asset_sha must match ^sha256-[0-9a-f]{64}$")
    # Validate now_iso
    try:
        now_dt = _parse_iso(now_iso)
    except Exception:
        return _blocked("MALFORMED_STATE", "malformed now_iso")
    # Validate state
    if not _state_is_valid(state):
        return _blocked("MALFORMED_STATE", "malformed state")

    matches = _find_reservations(state, reservation_id)
    if len(matches) > 1:
        return _blocked("MALFORMED_STATE", "duplicate reservation_id")
    if not matches:
        return _blocked("RESERVATION_NOT_FOUND", "reservation not found")
    r = matches[0]

    # Idempotent duplicate: already GENERATED with same sha
    if r.get("status") == "GENERATED" and r.get("asset_sha") == asset_sha:
        return {"ok": True, "duplicate": True, "reservation": r}
    if r.get("status") == "GENERATED" and r.get("asset_sha") != asset_sha:
        return _blocked("INVALID_STATUS", "already GENERATED with different sha")

    if r.get("status") not in ("GENERATING", "RESERVED"):
        return _blocked("INVALID_STATUS", f"status is {r.get('status')}, expected GENERATING or RESERVED")

    # Validate stored lease_version
    stored_lv = r.get("lease_version")
    if not isinstance(stored_lv, int) or isinstance(stored_lv, bool) or stored_lv < 1:
        return _blocked("MALFORMED_RESERVATION", "stored lease_version malformed")
    if stored_lv != lease_version:
        return _blocked("LEASE_VERSION_MISMATCH", "lease_version mismatch")

    # Check expiry
    try:
        exp = _parse_iso(r["expires_at"])
        if exp <= now_dt:
            return _blocked("RESERVATION_EXPIRED", "reservation expired")
    except Exception:
        return _blocked("MALFORMED_RESERVATION", "invalid expires_at")

    # Mutate
    _ensure_state_keys(state)
    r["status"] = "GENERATED"
    r["asset_sha"] = asset_sha
    _append_event(state, "GENERATION_SUCCEEDED", r.get("channel", ""), r.get("job_id", ""),
                  reservation_id=reservation_id, creative_id=r.get("creative_id"),
                  now_iso=now_iso, idempotency_key=f"{reservation_id}:GENERATION_SUCCEEDED")
    return {"ok": True, "reservation": r}

def release(state: Dict[str, Any], reservation_id: str, reason: Optional[str], now_iso: str) -> Dict[str, Any]:
    # Validate reservation_id
    if not isinstance(reservation_id, str) or not reservation_id.strip():
        return _blocked("MALFORMED_STATE", "reservation_id must be non-empty string")
    # Validate reason
    if reason is not None and not isinstance(reason, str):
        return _blocked("MALFORMED_STATE", "reason must be None or string")
    # Validate now_iso
    try:
        now_dt = _parse_iso(now_iso)
    except Exception:
        return _blocked("MALFORMED_STATE", "malformed now_iso")
    # Validate state
    if not _state_is_valid(state):
        return _blocked("MALFORMED_STATE", "malformed state")

    matches = _find_reservations(state, reservation_id)
    if len(matches) > 1:
        return _blocked("MALFORMED_STATE", "duplicate reservation_id")
    if not matches:
        return _blocked("RESERVATION_NOT_FOUND", "reservation not found")
    r = matches[0]

    if r.get("status") == "RELEASED":
        return {"ok": True, "duplicate": True, "reservation": r}
    if r.get("status") not in ("RESERVED", "GENERATING"):
        return _blocked("INVALID_STATUS", f"cannot release from status {r.get('status')}")

    # Mutate
    _ensure_state_keys(state)
    r["status"] = "RELEASED"
    _append_event(state, "RESERVATION_RELEASED", r.get("channel", ""), r.get("job_id", ""),
                  reservation_id=reservation_id, creative_id=r.get("creative_id"),
                  reason=reason, now_iso=now_iso,
                  idempotency_key=f"{reservation_id}:RESERVATION_RELEASED")
    return {"ok": True, "reservation": r}

def expire(state: Dict[str, Any], now_iso: str) -> Dict[str, Any]:
    # Validate now_iso
    try:
        now_dt = _parse_iso(now_iso)
    except Exception:
        return _blocked("MALFORMED_STATE", "malformed now_iso")
    # Validate state
    if not _state_is_valid(state):
        return _blocked("MALFORMED_STATE", "malformed state")

    reservations = state.get("noveltyReservations", [])

    # Pre-validate all active reservations for malformed expires_at
    for r in reservations:
        if r.get("status") in ("RESERVED", "GENERATING"):
            try:
                _parse_iso(r["expires_at"])
            except Exception:
                return _blocked("MALFORMED_RESERVATION", "invalid expires_at")

    # Mutate
    _ensure_state_keys(state)
    reservations = state["noveltyReservations"]
    count = 0
    for r in reservations:
        if r.get("status") in ("RESERVED", "GENERATING"):
            exp = _parse_iso(r["expires_at"])  # already validated
            if exp <= now_dt:
                r["status"] = "EXPIRED"
                _append_event(state, "EXPIRED", r.get("channel", ""), r.get("job_id", ""),
                              reservation_id=r.get("reservation_id"), creative_id=r.get("creative_id"),
                              now_iso=now_iso, idempotency_key=f"{r.get('reservation_id')}:EXPIRED")
                count += 1
    return {"ok": True, "count": count}
```

## Draft test
```python
# tests/test_novelty_lifecycle.py
import unittest
import copy
import sys
import os

# Ensure pipeline dir is on path (tests insert it)
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import novelty_lifecycle as L


class TestNoveltyLifecycle(unittest.TestCase):

    def setUp(self):
        self.state = {}
        self.now = "2025-01-01T00:00:00+00:00"
        self.fp = {"a": {"value": "v1"}}
        self.fp2 = {"a": {"value": "v2"}}

    # ---------- Bug 1: ttl_seconds validation ----------
    def test_reserve_ttl_invalid(self):
        for bad in [-10, 0, True, "x", float('nan'), 10**18]:
            with self.subTest(bad=bad):
                state = {}
                res = L.reserve(state, "snap", "job1", self.fp, self.now, ttl_seconds=bad)
                self.assertFalse(res["ok"])
                self.assertEqual(res["status"], "blocked")
                self.assertEqual(state, {})  # no mutation

    def test_reserve_ttl_valid(self):
        res = L.reserve(self.state, "snap", "job1", self.fp, self.now, ttl_seconds=60)
        self.assertTrue(res["ok"])

    # ---------- Bug 2: malformed now_iso ----------
    def test_reserve_malformed_now(self):
        state = {}
        res = L.reserve(state, "snap", "job1", self.fp, "notdate")
        self.assertFalse(res["ok"])
        self.assertEqual(state, {})

    def test_start_generation_malformed_now(self):
        state = {}
        res = L.start_generation(state, "id", 1, "bad")
        self.assertFalse(res["ok"])
        self.assertEqual(state, {})

    def test_commit_malformed_now(self):
        state = {}
        res = L.commit_generated(state, "id", 1, "sha256-" + "a"*64, "bad")
        self.assertFalse(res["ok"])
        self.assertEqual(state, {})

    def test_release_malformed_now(self):
        state = {}
        res = L.release(state, "id", None, "bad")
        self.assertFalse(res["ok"])
        self.assertEqual(state, {})

    def test_expire_malformed_now(self):
        state = {}
        res = L.expire(state, "bad")
        self.assertFalse(res["ok"])
        self.assertEqual(state, {})

    # ---------- Bug 3: lease_version validation ----------
    def test_start_generation_lease_version_invalid(self):
        state = {}
        # First create a valid reservation
        res = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res["reservation"]["reservation_id"]
        for bad in ["x", True, 0, -1]:
            with self.subTest(bad=bad):
                state_copy = copy.deepcopy(state)
                r = L.start_generation(state_copy, rid, bad, self.now)
                self.assertFalse(r["ok"])
                self.assertEqual(state_copy, state)  # no mutation

    def test_start_generation_stored_lease_version_malformed(self):
        state = {}
        res = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res["reservation"]["reservation_id"]
        state["noveltyReservations"][0]["lease_version"] = "x"
        r = L.start_generation(state, rid, 1, self.now)
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "MALFORMED_RESERVATION")

    # ---------- Bug 4: commit expiry check ----------
    def test_commit_after_expiry_blocked(self):
        state = {}
        res = L.reserve(state, "snap", "job1", self.fp, self.now, ttl_seconds=1)
        rid = res["reservation"]["reservation_id"]
        # Simulate time passing
        later = "2026-01-01T00:00:00+00:00"
        r = L.commit_generated(state, rid, 1, "sha256-" + "a"*64, later)
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "RESERVATION_EXPIRED")
        self.assertEqual(state["noveltyReservations"][0]["status"], "RESERVED")  # unchanged

    def test_commit_malformed_expires_at_blocked(self):
        state = {}
        res = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res["reservation"]["reservation_id"]
        state["noveltyReservations"][0]["expires_at"] = "garbage"
        r = L.commit_generated(state, rid, 1, "sha256-" + "a"*64, self.now)
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "MALFORMED_RESERVATION")

    # ---------- Bug 5: asset_sha type ----------
    def test_commit_asset_sha_non_string(self):
        state = {}
        res = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res["reservation"]["reservation_id"]
        r = L.commit_generated(state, rid, 1, 123, self.now)
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "INVALID_ASSET_SHA")

    # ---------- Bug 6: candidate_fp malformed handling ----------
    def test_reserve_candidate_fp_list_value(self):
        state = {}
        fp = {"a": {"value": ["v1"]}}
        res = L.reserve(state, "snap", "job1", fp, self.now)
        self.assertFalse(res["ok"])  # zero available values

    def test_reserve_candidate_fp_missing_value_key(self):
        state = {}
        fp = {"a": {"other": "x"}}
        res = L.reserve(state, "snap", "job1", fp, self.now)
        self.assertFalse(res["ok"])

    def test_conflict_scan_malformed_stored_fp(self):
        state = {}
        # Create first reservation with valid fp
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        # Corrupt stored fp
        state["noveltyReservations"][0]["candidate_fingerprint"] = "not a dict"
        # Second reservation with different job but overlapping value should not crash
        res2 = L.reserve(state, "snap", "job2", self.fp, self.now)
        # Should be allowed because stored fp malformed -> no conflict
        self.assertTrue(res2["ok"])

    # ---------- Bug 7: _append_event robustness ----------
    def test_append_event_malformed_seq(self):
        state = {"noveltyReservations": [], "noveltyEvents": [{"seq": "x", "event_id": "e1"}]}
        res = L.reserve(state, "snap", "job1", self.fp, self.now)
        self.assertTrue(res["ok"])
        events = state["noveltyEvents"]
        self.assertEqual(len(events), 2)
        self.assertEqual(events[1]["seq"], 1)  # max valid seq 0 +1

    def test_append_event_idempotency_non_string(self):
        state = {"noveltyReservations": [], "noveltyEvents": []}
        # Manually add event with non-string idempotency_key
        L._append_event(state, "X", "snap", "job1", idempotency_key=123)
        self.assertEqual(len(state["noveltyEvents"]), 1)
        # Second call with same non-string should not match, creates new
        L._append_event(state, "X", "snap", "job1", idempotency_key=123)
        self.assertEqual(len(state["noveltyEvents"]), 2)

    # ---------- Bug 8: expire partial mutation ----------
    def test_expire_malformed_second_reservation_no_mutation(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now, ttl_seconds=1)
        res2 = L.reserve(state, "snap", "job2", self.fp2, self.now, ttl_seconds=1)
        # Ensure we have two distinct reservations
        self.assertEqual(len(state["noveltyReservations"]), 2)
        # Corrupt second reservation expires_at
        state["noveltyReservations"][1]["expires_at"] = "bad"
        before = copy.deepcopy(state)
        later = "2026-01-01T00:00:00+00:00"
        r = L.expire(state, later)
        self.assertFalse(r["ok"])
        self.assertEqual(state, before)  # unchanged

    # ---------- Bug 9: TRANSITIONS fix ----------
    def test_transition_rejected_to_published_forbidden(self):
        self.assertFalse(L.validate_transition("REJECTED", "PUBLISHED"))
        self.assertTrue(L.validate_transition("REJECTED", "CANDIDATE"))

    def test_terminal_states_no_outgoing(self):
        for s in ["BLOCKED", "FAILED", "EXPIRED", "RELEASED", "PUBLISHED"]:
            self.assertEqual(L.TRANSITIONS[s], set())

    # ---------- Bug 10: job_id and lease_owner validation ----------
    def test_reserve_job_id_whitespace(self):
        state = {}
        res = L.reserve(state, "snap", "   ", self.fp, self.now)
        self.assertFalse(res["ok"])

    def test_reserve_lease_owner_non_string(self):
        state = {}
        res = L.reserve(state, "snap", "job1", self.fp, self.now, lease_owner=123)
        self.assertFalse(res["ok"])

    # ---------- Bug 11: deepcopy candidate_fp ----------
    def test_reserve_deepcopy_fp(self):
        state = {}
        fp = {"a": {"value": "v1"}}
        res = L.reserve(state, "snap", "job1", fp, self.now)
        # Mutate original fp
        fp["a"]["value"] = "changed"
        stored = state["noveltyReservations"][0]["candidate_fingerprint"]
        self.assertEqual(stored["a"]["value"], "v1")

    # ---------- Bug 12: same job+channel different fp conflict ----------
    def test_reserve_same_job_channel_different_fp_conflict(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        res2 = L.reserve(state, "snap", "job1", self.fp2, self.now)
        self.assertFalse(res2["ok"])
        self.assertEqual(res2["verdict"], "NOVELTY_RESERVED_CONFLICT")

    def test_reserve_same_job_channel_same_fp_duplicate(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        res2 = L.reserve(state, "snap", "job1", self.fp, self.now)
        self.assertTrue(res2["ok"])
        self.assertTrue(res2["duplicate"])

    # ---------- Bug 13: duplicate reservation_id rows ----------
    def test_start_generation_duplicate_reservation_id(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res1["reservation"]["reservation_id"]
        # Add duplicate row
        state["noveltyReservations"].append(copy.deepcopy(state["noveltyReservations"][0]))
        r = L.start_generation(state, rid, 1, self.now)
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "MALFORMED_STATE")

    def test_reservation_id_non_string(self):
        state = {}
        res = L.start_generation(state, 123, 1, self.now)
        self.assertFalse(res["ok"])

    # ---------- Bug 14: release reason type and missing keys ----------
    def test_release_reason_list_blocked(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res1["reservation"]["reservation_id"]
        r = L.release(state, rid, ["reason"], self.now)
        self.assertFalse(r["ok"])
        self.assertEqual(state["noveltyReservations"][0]["status"], "RESERVED")

    def test_release_missing_channel_job_id_no_crash(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res1["reservation"]["reservation_id"]
        del state["noveltyReservations"][0]["channel"]
        del state["noveltyReservations"][0]["job_id"]
        r = L.release(state, rid, None, self.now)
        self.assertTrue(r["ok"])

    # ---------- Bug 15: no mutation on blocked ----------
    def test_reserve_blocked_no_mutation(self):
        state = {"noveltyReservations": [], "noveltyEvents": []}
        before = copy.deepcopy(state)
        res = L.reserve(state, "bad_channel", "job1", self.fp, self.now)
        self.assertFalse(res["ok"])
        self.assertEqual(state, before)

    def test_start_generation_blocked_no_mutation(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res1["reservation"]["reservation_id"]
        before = copy.deepcopy(state)
        r = L.start_generation(state, rid, 2, self.now)  # wrong lease_version
        self.assertFalse(r["ok"])
        self.assertEqual(state, before)

    def test_commit_blocked_no_mutation(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res1["reservation"]["reservation_id"]
        before = copy.deepcopy(state)
        r = L.commit_generated(state, rid, 1, "badsha", self.now)
        self.assertFalse(r["ok"])
        self.assertEqual(state, before)

    def test_release_blocked_no_mutation(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res1["reservation"]["reservation_id"]
        # Change status to GENERATED to make release invalid
        state["noveltyReservations"][0]["status"] = "GENERATED"
        before = copy.deepcopy(state)
        r = L.release(state, rid, None, self.now)
        self.assertFalse(r["ok"])
        self.assertEqual(state, before)

    # ---------- Bug 16: validate_transition type safety ----------
    def test_validate_transition_non_string(self):
        self.assertFalse(L.validate_transition(["x"], "Y"))
        self.assertFalse(L.validate_transition("X", ["Y"]))
        self.assertFalse(L.validate_transition(123, "Y"))

    # ---------- Bug 17: expire idempotent and only active ----------
    def test_expire_idempotent(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now, ttl_seconds=1)
        later = "2026-01-01T00:00:00+00:00"
        r1 = L.expire(state, later)
        self.assertTrue(r1["ok"])
        self.assertEqual(r1["count"], 1)
        r2 = L.expire(state, later)
        self.assertTrue(r2["ok"])
        self.assertEqual(r2["count"], 0)

    def test_expire_only_active(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now, ttl_seconds=1)
        # Manually set status to RELEASED
        state["noveltyReservations"][0]["status"] = "RELEASED"
        later = "2026-01-01T00:00:00+00:00"
        r = L.expire(state, later)
        self.assertTrue(r["ok"])
        self.assertEqual(r["count"], 0)

    # ---------- Bug 18: commit idempotent duplicate ----------
    def test_commit_duplicate_same_sha(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res1["reservation"]["reservation_id"]
        sha = "sha256-" + "a"*64
        r1 = L.commit_generated(state, rid, 1, sha, self.now)
        self.assertTrue(r1["ok"])
        r2 = L.commit_generated(state, rid, 1, sha, self.now)
        self.assertTrue(r2["ok"])
        self.assertTrue(r2["duplicate"])

    def test_commit_duplicate_different_sha_blocked(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res1["reservation"]["reservation_id"]
        sha1 = "sha256-" + "a"*64
        sha2 = "sha256-" + "b"*64
        r1 = L.commit_generated(state, rid, 1, sha1, self.now)
        self.assertTrue(r1["ok"])
        r2 = L.commit_generated(state, rid, 1, sha2, self.now)
        self.assertFalse(r2["ok"])
        self.assertEqual(r2["verdict"], "INVALID_STATUS")

    # ---------- Happy path ----------
    def test_happy_path_reserve_start_commit(self):
        state = {}
        res = L.reserve(state, "snap", "job1", self.fp, self.now)
        self.assertTrue(res["ok"])
        rid = res["reservation"]["reservation_id"]
        r = L.start_generation(state, rid, 1, self.now)
        self.assertTrue(r["ok"])
        self.assertEqual(state["noveltyReservations"][0]["status"], "GENERATING")
        sha = "sha256-" + "a"*64
        r = L.commit_generated(state, rid, 1, sha, self.now)
        self.assertTrue(r["ok"])
        self.assertEqual(state["noveltyReservations"][0]["status"], "GENERATED")
        self.assertEqual(state["noveltyReservations"][0]["asset_sha"], sha)

    def test_release_happy(self):
        state = {}
        res = L.reserve(state, "snap", "job1", self.fp, self.now)
        rid = res["reservation"]["reservation_id"]
        r = L.release(state, rid, "manual", self.now)
        self.assertTrue(r["ok"])
        self.assertEqual(state["noveltyReservations"][0]["status"], "RELEASED")

    def test_expire_happy(self):
        state = {}
        res = L.reserve(state, "snap", "job1", self.fp, self.now, ttl_seconds=1)
        later = "2026-01-01T00:00:00+00:00"
        r = L.expire(state, later)
        self.assertTrue(r["ok"])
        self.assertEqual(r["count"], 1)
        self.assertEqual(state["noveltyReservations"][0]["status"], "EXPIRED")

    def test_reserve_conflict_different_job(self):
        state = {}
        res1 = L.reserve(state, "snap", "job1", self.fp, self.now)
        res2 = L.reserve(state, "snap", "job2", self.fp, self.now)
        self.assertFalse(res2["ok"])
        self.assertEqual(res2["verdict"], "NOVELTY_RESERVED_CONFLICT")

    def test_state_keys_added_on_success(self):
        state = {}
        res = L.reserve(state, "snap", "job1", self.fp, self.now)
        self.assertIn("noveltyReservations", state)
        self.assertIn("noveltyEvents", state)


if __name__ == "__main__":
    unittest.main()
```
