# pipeline/novelty_lifecycle.py
"""
DRAFT implementation of novelty lifecycle management.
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
    "REJECTED": {"CANDIDATE", "PUBLISHED"},
    "PUBLISHED": set(),
    "RECHECK_REQUIRED": {"CHECKING", "CANDIDATE", "HOLD"},
}

def validate_transition(old: str, new: str) -> bool:
    return old in TRANSITIONS and new in TRANSITIONS[old]

def _parse_iso(s: str) -> datetime:
    s = s.strip()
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

def _validate_state_for_mutation(state: Dict[str, Any]) -> bool:
    if not isinstance(state, dict):
        return False
    for key in ("noveltyReservations", "noveltyEvents"):
        if key not in state:
            state[key] = []  # Muse splice: missing key = empty, malformed blocks
        if not isinstance(state[key], list):
            return False
        for item in state[key]:
            if not isinstance(item, dict):
                return False
    return True

def _find_reservation(state: Dict[str, Any], reservation_id: str) -> Optional[Dict[str, Any]]:
    for r in state.get("noveltyReservations", []):
        if r.get("reservation_id") == reservation_id:
            return r
    return None

def _is_active(r: Dict[str, Any], now_iso: str) -> bool:
    if r.get("status") not in ("RESERVED", "GENERATING"):
        return False
    try:
        return _parse_iso(r["expires_at"]) > _parse_iso(now_iso)
    except Exception:
        return False

def _available_values(fp: Dict[str, Any]) -> Set[str]:
    vals = set()
    for item in fp.values():
        if isinstance(item, dict) and item.get("value") != "NOT_AVAILABLE":
            vals.add(item["value"])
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
    events = state["noveltyEvents"]
    for ev in events:
        if ev.get("idempotency_key") == idempotency_key:
            return ev

    seq = max((int(ev.get("seq", 0)) for ev in events), default=0) + 1
    prior_event_id = events[-1]["event_id"] if events else None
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
    # Basic validation
    if channel not in ("snap", "editing", "ramtech") or not isinstance(job_id, str) or not job_id:  # Muse splice
        return _blocked("NOVELTY_CHECK_BLOCKED", "channel/job_id must be non-empty strings")
    if not isinstance(candidate_fp, dict) or not _available_values(candidate_fp):
        return _blocked("NOVELTY_CHECK_BLOCKED", "candidate_fp must be dict with >=1 available fingerprint value")
    if not _validate_state_for_mutation(state):
        return _blocked("NOVELTY_CHECK_BLOCKED", "malformed state: noveltyReservations/noveltyEvents must be lists of dicts")

    reservations = state["noveltyReservations"]

    # Idempotent active reservation same job+channel
    for r in reservations:
        if r.get("job_id") == job_id and r.get("channel") == channel and _is_active(r, now_iso):
            return {"ok": True, "duplicate": True, "reservation": r}

    # Conflict: same channel, different job, shared available fingerprint value
    cand_vals = _available_values(candidate_fp)
    for r in reservations:
        if (r.get("channel") == channel and r.get("job_id") != job_id and _is_active(r, now_iso)):
            other_vals = _available_values(r.get("candidate_fingerprint", {}))
            if cand_vals & other_vals:
                return _blocked("NOVELTY_RESERVED_CONFLICT", "active reservation conflict on shared fingerprint value")

    # Create reservation
    reservation_id = uuid.uuid4().hex
    creative_id = uuid.uuid4().hex
    new_r = {
        "reservation_id": reservation_id,
        "creative_id": creative_id,
        "job_id": job_id,
        "channel": channel,
        "candidate_fingerprint": candidate_fp,
        "status": "RESERVED",
        "created_at": now_iso,
        "expires_at": _format_iso(_parse_iso(now_iso) + timedelta(seconds=ttl_seconds)),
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
    if not _validate_state_for_mutation(state):
        return _blocked("MALFORMED_STATE", "malformed state")
    r = _find_reservation(state, reservation_id)
    if r is None:
        return _blocked("RESERVATION_NOT_FOUND", "reservation not found")
    if r.get("status") != "RESERVED":
        return _blocked("INVALID_STATUS", f"status is {r.get('status')}, expected RESERVED")
    if r.get("lease_version") != int(lease_version):
        return _blocked("LEASE_VERSION_MISMATCH", "lease_version mismatch")
    try:
        if _parse_iso(r["expires_at"]) <= _parse_iso(now_iso):
            return _blocked("RESERVATION_EXPIRED", "reservation expired")
    except Exception:
        return _blocked("MALFORMED_RESERVATION", "invalid expires_at")
    r["status"] = "GENERATING"
    _append_event(state, "GENERATION_STARTED", r["channel"], r["job_id"],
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
    if not _validate_state_for_mutation(state):
        return _blocked("MALFORMED_STATE", "malformed state")
    r = _find_reservation(state, reservation_id)
    if r is None:
        return _blocked("RESERVATION_NOT_FOUND", "reservation not found")
    if r.get("status") == "GENERATED" and r.get("asset_sha") == asset_sha:
        return {"ok": True, "duplicate": True, "reservation": r}  # Muse splice: idempotent retry
    if r.get("status") not in ("GENERATING", "RESERVED"):
        return _blocked("INVALID_STATUS", f"status is {r.get('status')}, expected GENERATING or RESERVED")
    if r.get("lease_version") != int(lease_version):
        return _blocked("LEASE_VERSION_MISMATCH", "lease_version mismatch")
    if not re.fullmatch(r"sha256-[0-9a-f]{64}", asset_sha):
        return _blocked("INVALID_ASSET_SHA", "asset_sha must match ^sha256-[0-9a-f]{64}$")
    r["status"] = "GENERATED"
    r["asset_sha"] = asset_sha
    _append_event(state, "GENERATION_SUCCEEDED", r["channel"], r["job_id"],
                  reservation_id=reservation_id, creative_id=r.get("creative_id"),
                  now_iso=now_iso, idempotency_key=f"{reservation_id}:GENERATION_SUCCEEDED")
    return {"ok": True, "reservation": r}

def release(state: Dict[str, Any], reservation_id: str, reason: Optional[str], now_iso: str) -> Dict[str, Any]:
    if not _validate_state_for_mutation(state):
        return _blocked("MALFORMED_STATE", "malformed state")
    r = _find_reservation(state, reservation_id)
    if r is None:
        return _blocked("RESERVATION_NOT_FOUND", "reservation not found")
    if r.get("status") == "RELEASED":
        return {"ok": True, "duplicate": True, "reservation": r}
    if r.get("status") not in ("RESERVED", "GENERATING"):
        return _blocked("INVALID_STATUS", f"cannot release from status {r.get('status')}")
    r["status"] = "RELEASED"
    _append_event(state, "RESERVATION_RELEASED", r["channel"], r["job_id"],
                  reservation_id=reservation_id, creative_id=r.get("creative_id"),
                  reason=reason, now_iso=now_iso,
                  idempotency_key=f"{reservation_id}:RESERVATION_RELEASED")
    return {"ok": True, "reservation": r}

def expire(state: Dict[str, Any], now_iso: str) -> Dict[str, Any]:
    if not _validate_state_for_mutation(state):
        return _blocked("MALFORMED_STATE", "malformed state")
    count = 0
    for r in state["noveltyReservations"]:
        if r.get("status") in ("RESERVED", "GENERATING"):
            try:
                if _parse_iso(r["expires_at"]) <= _parse_iso(now_iso):
                    r["status"] = "EXPIRED"
                    _append_event(state, "EXPIRED", r["channel"], r["job_id"],
                                  reservation_id=r["reservation_id"], creative_id=r.get("creative_id"),
                                  now_iso=now_iso, idempotency_key=f"{r['reservation_id']}:EXPIRED")
                    count += 1
            except Exception:
                return _blocked("MALFORMED_RESERVATION", "invalid expires_at")
    return {"ok": True, "count": count}

