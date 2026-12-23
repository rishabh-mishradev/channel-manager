# pipeline/novelty_lifecycle.py
"""
Hardened novelty lifecycle management.
"""
import copy
from datetime import datetime, timedelta, timezone
import re
import threading
import uuid
from typing import Any, Dict, List, Optional, Set, Tuple

_STATE_LOCK = threading.RLock()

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

# ChatGPT Generation Fix (16 Dec): takraav sirf strong pehchan par —
# script/title/hook. Visual route, topic, metadata, structure, audio
# akela kabhi takraav nahi karega (alag script, wahi topic allowed).
# Hook dim title se bhi banta hai (novelty_integration FIELD_MAP),
# title_fingerprint ho toh woh bhi strong hai.
_STRONG_DIMS = ("script_fingerprint", "hook_fingerprint",
                "title_fingerprint")

def _strong_values(fp: Any) -> Dict[str, str]:
    if not isinstance(fp, dict):
        return {}
    out = {}
    for dim in _STRONG_DIMS:
        item = fp.get(dim)
        v = item.get("value") if isinstance(item, dict) else item
        if isinstance(v, str) and v and v != "NOT_AVAILABLE":
            out[dim] = v
    return out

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
    derivative_of: str = "",
) -> Dict[str, Any]:
    # Run #75: do thread ek saath reserve karein toh check-then-append
    # race dono ko winner bana deta tha. Poora check+mutate ek lock mein.
    with _STATE_LOCK:
        return _reserve_unlocked(
            state, channel, job_id, candidate_fp, now_iso,
            ttl_seconds=ttl_seconds, lease_owner=lease_owner,
            derivative_of=derivative_of)


def _reserve_unlocked(
    state: Dict[str, Any],
    channel: str,
    job_id: str,
    candidate_fp: Dict[str, Any],
    now_iso: str,
    ttl_seconds: int = 3600,
    lease_owner: str = "nightly",
    derivative_of: str = "",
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

    cand_strong = _strong_values(candidate_fp)
    # Idempotent active reservation same job+channel: strong pehchan
    # wahi ho toh retry idempotent hai, weak dim badle toh bhi.
    for r in reservations:
        if r.get("job_id") == job_id and r.get("channel") == channel and _safe_is_active(r, now_dt):
            other_strong = _strong_values(r.get("candidate_fingerprint"))
            if other_strong and other_strong == cand_strong:
                return {"ok": True, "duplicate": True, "reservation": r}
            if not other_strong and _available_values(
                    r.get("candidate_fingerprint")) == cand_vals:
                return {"ok": True, "duplicate": True, "reservation": r}
            # Wahi job retry par fingerprint badla (lyrics format/
            # script sudhra) toh purani reservation usi job ki hai —
            # taaza fingerprint lekar aage badho, run mat roko
            # (nightly #17 reservation takraav phir). Dusre job ka
            # hissa mile toh neeche ab bhi block hai.
            try:
                _age = (now_dt - _parse_iso(
                    r.get("created_at"))).total_seconds()
            except Exception:
                _age = None
            if _age is None or _age < 600:
                return _blocked("NOVELTY_RESERVED_CONFLICT",
                                "active reservation with different "
                                "fingerprint values")
            r["candidate_fingerprint"] = copy.deepcopy(candidate_fp)
            return {"ok": True, "duplicate": True, "adopted": True,
                    "reservation": r}

    # Conflict: same channel, different job, wahi strong pehchan
    # (script/title/hook). Adoption alag job ko NAHI (ChatGPT:
    # unsafe — do job ek hi creative chala sakte hain); purani
    # reservation terminal job ki ho toh sweep use pehle saaf
    # karta hai (novelty_integration), active ho toh block sahi hai.
    # Weak dim (visual/topic/metadata) akela takraav nahi.
    for r in reservations:
        if r.get("channel") == channel and r.get("job_id") != job_id and str(r.get("job_id") or "") != str(derivative_of or "") and _safe_is_active(r, now_dt):
            other_strong = _strong_values(r.get("candidate_fingerprint"))
            shared = [d for d, v in cand_strong.items()
                      if other_strong.get(d) == v]
            if not shared and not other_strong:
                # Purana generic fingerprint (strong dim hi nahi):
                # fail-closed, wahi value = takraav.
                if cand_vals & _available_values(
                        r.get("candidate_fingerprint")):
                    shared = ["legacy"]
            if shared:
                return _blocked(
                    "NOVELTY_RESERVED_CONFLICT",
                    "active reservation conflict on strong fingerprint "
                    + ",".join(sorted(shared)))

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
        "candidate_fingerprint": copy.deepcopy(candidate_fp),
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
