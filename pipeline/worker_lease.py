# ===== worker_lease.py =====
"""
Phase 6 Bulk 2 – Job lease management for workers.

Pure functions, no I/O, injectable clock.
Fail-closed: returns None/False on any malformed input, never raises
KeyError/TypeError/ValueError.
Job lookup accepts both "id" and "job_id".
"""

from typing import Optional, Dict, Any, List
import math
import time as _time

DEFAULT_TTL = 900  # seconds


def _now() -> float:
    return _time.time()


def _is_real_number(x: Any) -> bool:
    """True if x is an int/float (not bool) and finite."""
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _valid_ttl(ttl: Any) -> bool:
    return _is_real_number(ttl) and ttl > 0


def _get_job(
    state: Dict[str, Any], job_id: str
) -> Optional[Dict[str, Any]]:
    """Search both lists for a job whose "id" or "job_id" equals job_id."""
    if not isinstance(state, dict) or not isinstance(job_id, str):
        return None
    for key in ("generation_jobs", "posts"):
        jobs = state.get(key)
        if not isinstance(jobs, (list, tuple)):
            continue
        for job in jobs:
            if isinstance(job, dict):
                if job.get("id") == job_id or job.get("job_id") == job_id:
                    return job
    return None


def _bump_version(job: Dict[str, Any]) -> bool:
    """Increment job version. Returns False if existing version is malformed."""
    version = job.get("version")
    if version is None:
        job["version"] = 1
        return True
    if isinstance(version, int) and not isinstance(version, bool):
        job["version"] = version + 1
        return True
    return False


def acquire_lease(
    state: Dict[str, Any],
    job_id: str,
    owner: str,
    now: Optional[float] = None,
    ttl_seconds: int = DEFAULT_TTL,
) -> Optional[Dict[str, Any]]:
    """
    Attempt to acquire a lease for job_id.

    Returns the job dict on success, None on failure.
    Fail-closed: malformed state / job / ttl / owner → None.
    Idempotent: if lease is held by the same owner and not expired,
    refresh the expiration without bumping version.
    """
    if not isinstance(state, dict) or not isinstance(owner, str):
        return None
    job = _get_job(state, job_id)
    if job is None:
        return None
    if not _valid_ttl(ttl_seconds):
        return None
    if now is None:
        now = _now()
    elif not _is_real_number(now):
        return None

    current_owner = job.get("lease_owner")
    expires_at = job.get("lease_expires_at")

    # Only consider lease active if expires_at is a valid finite number.
    if current_owner is not None and _is_real_number(expires_at) and expires_at > now:
        if current_owner != owner:
            return None
        job["lease_expires_at"] = now + ttl_seconds
        return job

    # Acquire new lease
    if not _bump_version(job):
        return None  # malformed version -> fail closed
    job["lease_owner"] = owner
    job["lease_expires_at"] = now + ttl_seconds
    return job


def renew_lease(
    state: Dict[str, Any],
    job_id: str,
    owner: str,
    expected_version: Optional[int] = None,
    now: Optional[float] = None,
    ttl_seconds: int = DEFAULT_TTL,
) -> Optional[Dict[str, Any]]:
    """Renew an active lease if owner and version match."""
    if not isinstance(state, dict) or not isinstance(owner, str):
        return None
    job = _get_job(state, job_id)
    if job is None:
        return None
    if not _valid_ttl(ttl_seconds):
        return None
    if expected_version is not None and (not isinstance(expected_version, int) or isinstance(expected_version, bool)):
        return None
    if job.get("lease_owner") != owner:
        return None
    if expected_version is not None and job.get("version") != expected_version:
        return None
    if now is None:
        now = _now()
    elif not _is_real_number(now):
        return None

    expires_at = job.get("lease_expires_at")
    if not _is_real_number(expires_at) or expires_at <= now:
        return None  # expired or malformed
    job["lease_expires_at"] = now + ttl_seconds
    return job


def release_lease(
    state: Dict[str, Any],
    job_id: str,
    owner: str,
    expected_version: Optional[int] = None,
) -> bool:
    """Release lease if owner and version match. Returns True on success."""
    if not isinstance(state, dict) or not isinstance(owner, str):
        return False
    job = _get_job(state, job_id)
    if job is None:
        return False
    if expected_version is not None and (not isinstance(expected_version, int) or isinstance(expected_version, bool)):
        return False
    if job.get("lease_owner") != owner:
        return False
    if expected_version is not None and job.get("version") != expected_version:
        return False
    job["lease_owner"] = None
    job["lease_expires_at"] = None
    return True


def expire_expired_leases(
    state: Dict[str, Any], now: Optional[float] = None
) -> int:
    """Clear any expired leases in all job lists. Returns count expired."""
    if not isinstance(state, dict):
        return 0
    if now is None:
        now = _now()
    elif not _is_real_number(now):
        return 0

    expired = 0
    for key in ("generation_jobs", "posts"):
        jobs = state.get(key)
        if not isinstance(jobs, (list, tuple)):
            continue
        for job in jobs:
            if not isinstance(job, dict):
                continue
            exp = job.get("lease_expires_at")
            if _is_real_number(exp) and exp <= now:
                job["lease_owner"] = None
                job["lease_expires_at"] = None
                expired += 1
    return expired


def commit_job_update(
    state: Dict[str, Any],
    job_id: str,
    owner: str,
    expected_version: int,
    updates: Dict[str, Any],
) -> bool:
    """
    Perform a conditional update. Returns True if updated, False otherwise.
    Stale owner or version → False.
    """
    if not isinstance(state, dict) or not isinstance(owner, str):
        return False
    job = _get_job(state, job_id)
    if job is None:
        return False
    if not isinstance(expected_version, int) or isinstance(expected_version, bool):
        return False
    if job.get("lease_owner") != owner:
        return False
    version = job.get("version")
    if not isinstance(version, int) or isinstance(version, bool):
        return False
    if version != expected_version:
        return False
    if not isinstance(updates, dict):
        return False
    job.update(updates)
    return True
