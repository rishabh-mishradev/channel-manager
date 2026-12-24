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
import re
import time as _time

_MISSING = object()
DEFAULT_TTL = 900  # seconds
MAX_TTL = 86400   # 24h cap
MAX_TOKEN_LEN = 10000
MAX_ID_LEN = 128   # cap for owner and job_id
MAX_UPDATES_KEYS = 1000
MAX_KEY_LEN = 256
MAX_UPDATE_DEPTH = 10
MAX_UPDATE_NODES = 10000

# Unicode control / bidi / zero-width ranges to reject.
_CONTROL_CHARS = set(range(0x00, 0x20)) | {0x7F}
_BIDI_CONTROLS = {
    0x061C,  # Arabic Letter Mark
    0x200E,  # LRM
    0x200F,  # RLM
    0x202A, 0x202B, 0x202C, 0x202D, 0x202E,  # LRE/RLE/PDF/LRO/RLO
    0x2066, 0x2067, 0x2068, 0x2069,  # LRI/RLI/FSI/PDI
}
_ZERO_WIDTH_ALLOWED = {0x200C, 0x200D}  # ZWNJ, ZWJ
_ZERO_WIDTH_REJECTED = {
    0x200B,  # ZWSP
    0xFEFF,  # BOM
    0x2060,  # WJ
    0x180E,  # Mongolian vowel separator
}

# Boundary + minimum length: "task-123" jaisa aam naam secret nahi
# mana jayega; asal token lambe hote hain. AKIA case-sensitive hai.
_SECRET_PATTERN = re.compile(
    r'(?<![A-Za-z0-9_])('
    r'gsk_[A-Za-z0-9_-]{6,}'
    r'|sk-[A-Za-z0-9_-]{8,}'
    r'|pk-[A-Za-z0-9_-]{8,}'
    r'|hf_[A-Za-z0-9]{8,}'
    r'|xox[bpars]-[A-Za-z0-9-]{8,}'
    r'|ghp_[A-Za-z0-9]{8,}'
    r'|github_pat_[A-Za-z0-9_]{8,}'
    r'|AKIA[0-9A-Z]{16}'
    r'|-----BEGIN [A-Z ]+PRIVATE KEY-----'
    r')'
)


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


def _safe_get(obj: Any, key: str, default: Any = None) -> Any:
    """Safely fetch a key from a dict, tolerating hostile subclasses."""
    if not isinstance(obj, dict):
        return default
    try:
        return obj.get(key, default)
    except Exception:
        return default


def _safe_set(obj: Any, key: str, value: Any) -> bool:
    """Safely set a key, tolerating hostile dict subclasses."""
    try:
        obj[key] = value
        return True
    except Exception:
        return False


def _safe_eq(a: Any, b: Any) -> bool:
    try:
        return bool(a == b)
    except Exception:
        return False


def _has_unsafe_chars(s: str, allow_newline_tab: bool = False) -> bool:
    """Return True if s contains control, bidi, or disallowed zero-width chars."""
    for ch in s:
        cp = ord(ch)
        if allow_newline_tab and cp in (0x09, 0x0A, 0x0D):
            continue
        if cp < 0x20 or cp == 0x7F:
            return True
        if cp in _BIDI_CONTROLS:
            return True
        if cp in _ZERO_WIDTH_REJECTED:
            return True
        # Any other Cf category (format) that isn't explicitly allowed.
        if 0x200B <= cp <= 0x206F and cp not in _ZERO_WIDTH_ALLOWED:
            return True
    return False


def _looks_like_secret(s: str) -> bool:
    return bool(_SECRET_PATTERN.search(s))


def _is_safe_token(s: str) -> bool:
    """Validate a string used as owner or job id."""
    if not isinstance(s, str):
        return False
    if s != s.strip():
        return False
    if not s:
        return False
    if len(s) > MAX_ID_LEN:  # changed from MAX_TOKEN_LEN
        return False
    if _has_unsafe_chars(s):
        return False
    if _looks_like_secret(s):
        return False
    return True


def _is_safe_stored_owner(owner: Any) -> bool:
    """Validate a stored lease_owner. Allows surrounding whitespace but rejects security hazards."""
    if not isinstance(owner, str):
        return False
    stripped = owner.strip()
    if not stripped:
        return False
    if len(stripped) > MAX_ID_LEN:  # changed from MAX_TOKEN_LEN
        return False
    if _has_unsafe_chars(owner):
        return False
    if _looks_like_secret(stripped):
        return False
    return True


def _normalize_stored_owner(owner: Any) -> Optional[str]:
    """Normalize a stored owner for comparison. Returns None if unsafe."""
    if not _is_safe_stored_owner(owner):
        return None
    return owner.strip()


def _normalize_owner(owner: Any) -> Optional[str]:
    if _is_safe_token(owner):
        return owner
    return None


def _is_safe_string_value(s: Any) -> bool:
    """Validate a string value in updates. Allows whitespace but checks security."""
    if not isinstance(s, str):
        return False
    if len(s) > MAX_TOKEN_LEN:
        return False
    if _has_unsafe_chars(s, allow_newline_tab=True):
        return False
    if _looks_like_secret(s):
        return False
    return True


def _valid_job_id(job_id: Any) -> bool:
    # Asal intended vyavhaar (worker_router test_38): job id ke aas-paas
    # space preserved rehta hai, exact match hota hai — isliye owner se
    # alag, yahan surrounding whitespace jaayaz hai. Bidi/zero-width/
    # control/secret-like/lambai par sakhti barkarar hai.
    if not isinstance(job_id, str):
        return False
    stripped = job_id.strip()
    if not stripped or len(job_id) > MAX_ID_LEN:
        return False
    if _has_unsafe_chars(job_id):
        return False
    if _looks_like_secret(stripped):
        return False
    return True


def _safe_list_snapshot(obj: Any) -> Optional[List[Any]]:
    """
    Convert a list/tuple to a plain list, tolerating hostile subclasses.
    Returns None if iteration fails.
    """
    if isinstance(obj, (list, tuple)):
        try:
            return list(obj)
        except Exception:
            return None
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
        jobs = _safe_get(state, key)
        if not isinstance(jobs, (list, tuple)):
            continue
        snapshot = _safe_list_snapshot(jobs)
        if snapshot is None:
            # unsafe iteration → fail-closed
            return None, "invalid"
        for job in snapshot:
            if not isinstance(job, dict):
                continue
            if _safe_eq(_safe_get(job, "id"), job_id) or _safe_eq(_safe_get(job, "job_id"), job_id):
                if id(job) not in seen_ids:
                    seen_ids.add(id(job))
                    found.append(job)
    if len(found) == 0:
        return None, "missing"
    if len(found) > 1:
        return None, "duplicate"
    return found[0], "ok"


def _lease_malformed(job: Dict[str, Any],
                     now: Optional[float] = None,
                     allow_none_exp: bool = False) -> bool:
    """True if lease fields are inconsistent / malformed."""
    owner = _safe_get(job, "lease_owner")
    exp = _safe_get(job, "lease_expires_at")
    if owner is None and exp is None:
        return False
    if owner is None and _is_real_number(exp) and exp == 0:
        return False
    if owner is None and _is_real_number(exp) and _valid_now(now) \
            and exp <= now:
        return False
    if owner is None and exp is not None:
        return True
    if not _is_safe_stored_owner(owner):
        return True
    if exp is None:
        if allow_none_exp:
            return False
        return True
    if not _is_real_number(exp):
        return True
    return False


def _bump_version(job: Dict[str, Any]) -> bool:
    """Increment job version. Returns False if existing version is malformed."""
    version = _safe_get(job, "version")
    if version is None:
        return _safe_set(job, "version", 1)
    if _valid_version(version):
        return _safe_set(job, "version", version + 1)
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

    current_owner = _safe_get(job, "lease_owner")
    expires_at = _safe_get(job, "lease_expires_at")
    stored_norm = _normalize_stored_owner(current_owner)

    if current_owner is not None and _is_real_number(expires_at) and expires_at > now:
        # Active lease
        if stored_norm != norm_owner:
            return None
        if not _valid_version(_safe_get(job, "version")):
            return None
        new_exp = now + ttl_seconds
        if not _is_real_number(new_exp):
            return None
        # Never shrink existing lease expiry.
        if _is_real_number(expires_at):
            new_exp = max(new_exp, expires_at)
        if not _safe_set(job, "lease_owner", norm_owner):
            return None
        if not _safe_set(job, "lease_expires_at", new_exp):
            return None
        return job

    # Acquire new lease
    new_exp = now + ttl_seconds
    if not _is_real_number(new_exp):
        return None
    if not _bump_version(job):
        return None
    if not _safe_set(job, "lease_owner", norm_owner):
        return None
    if not _safe_set(job, "lease_expires_at", new_exp):
        return None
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
    if _normalize_stored_owner(_safe_get(job, "lease_owner")) != norm_owner:
        return None
    if expected_version is not None and _safe_get(job, "version") != expected_version:
        return None
    if not _valid_version(_safe_get(job, "version")):
        return None
    expires_at = _safe_get(job, "lease_expires_at")
    if not _is_real_number(expires_at) or expires_at <= now:
        return None
    new_exp = now + ttl_seconds
    if not _is_real_number(new_exp):
        return None
    # Never shrink the lease.
    new_exp = max(new_exp, expires_at)
    if not _safe_set(job, "lease_expires_at", new_exp):
        return None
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
    # Fail-closed: if lease fields are malformed, do nothing.
    if _lease_malformed(job, allow_none_exp=True):
        return False
    # Reject malformed stored version (e.g. version="bad").
    version = _safe_get(job, "version")
    if version is not None and not _valid_version(version):
        return False
    if _normalize_stored_owner(_safe_get(job, "lease_owner")) != norm_owner:
        return False
    if expected_version is not None and _safe_get(job, "version") != expected_version:
        return False
    if not _safe_set(job, "lease_owner", None):
        return False
    if not _safe_set(job, "lease_expires_at", None):
        return False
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

    # Collect all jobs first to avoid partial modifications on unsafe iteration.
    all_jobs = []
    for key in ("generation_jobs", "posts"):
        jobs = _safe_get(state, key)
        if not isinstance(jobs, (list, tuple)):
            continue
        snapshot = _safe_list_snapshot(jobs)
        if snapshot is None:
            return 0  # fail-closed, no changes
        for job in snapshot:
            if isinstance(job, dict):
                all_jobs.append(job)

    expired = 0
    seen_job_ids = set()
    for job in all_jobs:
        if id(job) in seen_job_ids:
            continue
        seen_job_ids.add(id(job))
        owner = _safe_get(job, "lease_owner")
        exp = _safe_get(job, "lease_expires_at")
        if (
            owner is not None
            and _is_safe_stored_owner(owner)
            and _is_real_number(exp)
            and exp <= now
        ):
            if _safe_set(job, "lease_owner", None) and \
                    _safe_set(job, "lease_expires_at", None):
                expired += 1
    return expired


def _validate_updates_recursive(
    value: Any,
    depth: int,
    node_count: List[int],
    protected_keys: set,
) -> bool:
    """Recursively validate updates structure. Returns True if valid."""
    if depth > MAX_UPDATE_DEPTH:
        return False
    if node_count[0] > MAX_UPDATE_NODES:
        return False

    if isinstance(value, dict):
        try:
            items = list(value.items())
        except Exception:
            return False
        for k, v in items:
            node_count[0] += 1
            if node_count[0] > MAX_UPDATE_NODES:
                return False
            if not isinstance(k, str):
                return False
            stripped_key = k.strip()
            if not stripped_key or k != stripped_key:
                return False
            if len(stripped_key) > MAX_KEY_LEN:
                return False
            lowered = stripped_key.lower()
            if lowered in protected_keys:
                return False
            if _has_unsafe_chars(k):
                return False
            if _looks_like_secret(stripped_key):
                return False
            if not _validate_updates_recursive(v, depth + 1, node_count, protected_keys):
                return False
    elif isinstance(value, (list, tuple)):
        snapshot = _safe_list_snapshot(value)
        if snapshot is None:
            return False
        for item in snapshot:
            node_count[0] += 1
            if node_count[0] > MAX_UPDATE_NODES:
                return False
            if not _validate_updates_recursive(item, depth + 1, node_count, protected_keys):
                return False
    elif isinstance(value, str):
        if not _is_safe_string_value(value):
            return False
    elif isinstance(value, bool):
        pass  # bools are fine
    elif isinstance(value, (int, float)):
        if not _is_real_number(value):
            return False
    elif value is None:
        pass
    else:
        return False

    return True


def _validate_updates(updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Validate updates. Returns a clean plain dict or None if invalid."""
    if not isinstance(updates, dict):
        return None
    try:
        # Detect evil subclasses: get(), items(), keys() must all work.
        _ = updates.get("__nonexistent_key__", None)
        _ = list(updates.items())
        clean = dict(updates)
        if len(clean) == 0 or len(clean) > MAX_UPDATES_KEYS:
            return None
    except Exception:
        return None

    protected = {"id", "job_id", "version", "lease_owner", "lease_expires_at"}
    node_count = [0]
    if not _validate_updates_recursive(clean, 0, node_count, protected):
        return None
    return clean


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
    clean_updates = _validate_updates(updates)
    if clean_updates is None:
        return False
    if now is None:
        now = _now()
    elif not _valid_now(now):
        return False
    if _lease_malformed(job, now):
        return False
    if _normalize_stored_owner(_safe_get(job, "lease_owner")) != norm_owner:
        return False
    if _safe_get(job, "version") != expected_version:
        return False
    if not _valid_version(_safe_get(job, "version")):
        return False
    expires_at = _safe_get(job, "lease_expires_at")
    if not _is_real_number(expires_at) or expires_at <= now:
        return False
    previous = {}
    for k, v in clean_updates.items():
        previous[k] = _safe_get(job, k, _MISSING)
        if not _safe_set(job, k, v):
            for rk, rv in previous.items():
                if rv is _MISSING:
                    try:
                        del job[rk]
                    except Exception:
                        pass  # C49:ROLLBACK
                else:
                    _safe_set(job, rk, rv)
            return False
    if not _safe_set(job, "version", expected_version + 1):
        return False
    return True

