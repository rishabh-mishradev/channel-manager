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
MAX_TTL = 86400   # 24h cap


def _now() -> float:
    return _time.time()


def _is_real_number(x: Any) -> bool:
    """True if x is an int/float (not bool) and finite."""
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _valid_ttl(ttl: Any) -> bool:
    return _is_real_number(ttl) and ttl > 0 and ttl <= MAX_TTL


def _valid_now(now: Any) -> bool:
    return _is_real_number(now) and now >= 0


def _valid_version(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def _valid_job_id(job_id: Any) -> bool:
    return isinstance(job_id, str) and job_id.strip() != ""


def _normalize_owner(owner: Any) -> Optional[str]:
    if isinstance(owner, str) and owner.strip() != "":
        return owner.strip()
    return None


def _get_job_unique(
    state: Dict[str, Any], job_id: str
) -> tuple:
    """Return (job, status). status in {'ok','missing','duplicate','invalid'}."""
    if not isinstance(state, dict) or not _valid_job_id(job_id):
        return None, "invalid"
    found = []
    seen_ids = set()
    for key in ("generation_jobs", "posts"):
        jobs = state.get(key)
        if not isinstance(jobs, (list, tuple)):
            continue
        for job in jobs:
            if not isinstance(job, dict):
                continue
            if job.get("id") == job_id or job.get("job_id") == job_id:
                if id(job) not in seen_ids:
                    seen_ids.add(id(job))
                    found.append(job)
    if len(found) == 0:
        return None, "missing"
    if len(found) > 1:
        return None, "duplicate"
    return found[0], "ok"


def _lease_malformed(job: Dict[str, Any],
                     now: Optional[float] = None) -> bool:
    """True if lease fields are inconsistent / malformed."""
    owner = job.get("lease_owner")
    exp = job.get("lease_expires_at")
    if owner is None and exp is None:
        return False
    if owner is None and _is_real_number(exp) and exp == 0:
        # Asal job shape mein lease_expires_at=0 default "koi lease
        # nahi" hai (worker_router test/caller shape).
        return False
    if owner is None and _is_real_number(exp) and _valid_now(now) \
            and exp <= now:
        # Guzri hui orphan expiry: lease khatm ho chuka, owner record
        # khoya ho toh bhi chori ka risk nahi. Aane wali orphan
        # expiry malformed fail-closed rahegi (neeche).
        return False
    if owner is None and exp is not None:
        return True
    # owner is not None
    if not isinstance(owner, str) or owner.strip() == "":
        return True
    if exp is None or not _is_real_number(exp):
        return True
    return False


def _bump_version(job: Dict[str, Any]) -> bool:
    """Increment job version. Returns False if existing version is malformed."""
    version = job.get("version")
    if version is None:
        job["version"] = 1
        return True
    if _valid_version(version):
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
    if not isinstance(state, dict):
        return None
    norm_owner = _normalize_owner(owner)
    if norm_owner is None:
        return None
    job, status = _get_job_unique(state, job_id)
    if status != "ok":
        return None
    if not _valid_ttl(ttl_seconds):
        return None
    if now is None:
        now = _now()
    elif not _valid_now(now):
        return None
    if _lease_malformed(job, now):
        return None

    current_owner = job.get("lease_owner")
    expires_at = job.get("lease_expires_at")
    stored_norm = _normalize_owner(current_owner)

    if current_owner is not None and _is_real_number(expires_at) and expires_at > now:
        # Active lease
        if stored_norm != norm_owner:
            return None
        if not _valid_version(job.get("version")):
            return None
        new_exp = now + ttl_seconds
        if not _is_real_number(new_exp):
            return None
        # Rewrite stored owner to normalized form on successful refresh.
        job["lease_owner"] = norm_owner
        job["lease_expires_at"] = new_exp
        return job

    # Acquire new lease
    new_exp = now + ttl_seconds
    if not _is_real_number(new_exp):
        return None
    if not _bump_version(job):
        return None
    job["lease_owner"] = norm_owner
    job["lease_expires_at"] = new_exp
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
    if not isinstance(state, dict):
        return None
    norm_owner = _normalize_owner(owner)
    if norm_owner is None:
        return None
    job, status = _get_job_unique(state, job_id)
    if status != "ok":
        return None
    if not _valid_ttl(ttl_seconds):
        return None
    if expected_version is not None and not _valid_version(expected_version):
        return None
    if now is None:
        now = _now()
    elif not _valid_now(now):
        return None
    if _lease_malformed(job, now):
        return None
    if _normalize_owner(job.get("lease_owner")) != norm_owner:
        return None
    if expected_version is not None and job.get("version") != expected_version:
        return None
    if not _valid_version(job.get("version")):
        return None
    expires_at = job.get("lease_expires_at")
    if not _is_real_number(expires_at) or expires_at <= now:
        return None
    new_exp = now + ttl_seconds
    if not _is_real_number(new_exp):
        return None
    job["lease_expires_at"] = new_exp
    return job


def release_lease(
    state: Dict[str, Any],
    job_id: str,
    owner: str,
    expected_version: Optional[int] = None,
) -> bool:
    """Release lease if owner and version match. Returns True on success."""
    if not isinstance(state, dict):
        return False
    norm_owner = _normalize_owner(owner)
    if norm_owner is None:
        return False
    job, status = _get_job_unique(state, job_id)
    if status != "ok":
        return False
    if expected_version is not None and not _valid_version(expected_version):
        return False
    if _normalize_owner(job.get("lease_owner")) != norm_owner:
        return False
    if expected_version is not None and job.get("version") != expected_version:
        return False
    job["lease_owner"] = None
    job["lease_expires_at"] = None
    return True


def expire_expired_leases(
    state: Dict[str, Any], now: Optional[float] = None
) -> int:
    """Clear any valid expired leases in all job lists. Returns count expired."""
    if not isinstance(state, dict):
        return 0
    if now is None:
        now = _now()
    elif not _valid_now(now):
        return 0

    expired = 0
    for key in ("generation_jobs", "posts"):
        jobs = state.get(key)
        if not isinstance(jobs, (list, tuple)):
            continue
        for job in jobs:
            if not isinstance(job, dict):
                continue
            owner = job.get("lease_owner")
            exp = job.get("lease_expires_at")
            if (
                owner is not None
                and isinstance(owner, str)
                and owner.strip() != ""
                and _is_real_number(exp)
                and exp <= now
            ):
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
    now: Optional[float] = None,
) -> bool:
    """
    Perform a conditional update. Returns True if updated, False otherwise.
    Stale owner or version → False.
    Successful commit bumps the version by 1 (fencing token).
    """
    if not isinstance(state, dict):
        return False
    norm_owner = _normalize_owner(owner)
    if norm_owner is None:
        return False
    job, status = _get_job_unique(state, job_id)
    if status != "ok":
        return False
    if not _valid_version(expected_version):
        return False
    if not isinstance(updates, dict) or len(updates) == 0:
        return False
    if not all(isinstance(k, str) for k in updates.keys()):
        return False
    protected = {"id", "job_id", "version", "lease_owner", "lease_expires_at"}
    if protected.intersection(updates.keys()):
        return False
    if now is None:
        now = _now()
    elif not _valid_now(now):
        return False
    if _lease_malformed(job, now):
        return False
    if _normalize_owner(job.get("lease_owner")) != norm_owner:
        return False
    if job.get("version") != expected_version:
        return False
    if not _valid_version(job.get("version")):
        return False
    expires_at = job.get("lease_expires_at")
    if not _is_real_number(expires_at) or expires_at <= now:
        return False
    job.update(updates)
    job["version"] = expected_version + 1
    return True
