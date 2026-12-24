# Mercury — worker_lease hardening draft (15 Dec 2026)

Draft only. Asal `pipeline/worker_lease.py` apply **nahi** kiya gaya.
Cycle sthiti: isse pehle 4 unapplied draft the, ye 5va hai. 10 wala limit nahi aaya, repeat gap nahi.

## Gap (probe se sabit, repeat nahi)
`pipeline/worker_lease.py` par dedicated semantic hardening draft pehle nahi tha (sirf fencing test tha). Probe:
- Evil dict subclass (`.get` raise) state/job par `acquire_lease` RuntimeError crash, exception text leak — module ka "kabhi exception nahi" daava tootta tha.
- Owner mein bidi U+202E, zero-width U+200B, newline, secret-like token, 10000-char naam — sab accept hokar store.
- Job id mein aas-paas space/bidi/newline accept.
- `release_lease` malformed lease (`lease_expires_at="bad"`, `version="bad"`) par bhi True dekar saaf kar deta tha.
- `commit_job_update` updates mein secret-like/bidi value, 10000-char key, `Version`/` lease_owner` jaisi protected-jaisi keys accept.
- Same-owner refresh lease chhota kar deta tha (1000s wali lease 1s par).

## Mercury
Low, max 65536, ek-ek call, 3 round kul **72,406 token** (R1 23,821 + R2 36,248 + R3 12,337).
- R1 overlay 99/106: stored-owner whitespace normalization (purana intended vyavhaar) tooda, owner-bina-expiry release cleanup tooda, evil updates commit True de gaya.
- R2 sudhaar: stored owner strip-normalize barkarar, sakhti sirf naye input par; nested updates recursive jaanch (depth/node cap, har key/value secret-bidi jaanch). Overlay 106/106, par probe mein evil list iteration crash + 10000-char owner pass bacha.
- R3: evil list safe snapshot (expire pehle ikattha, phir badlo — aadha kaam nahi), owner/job-id cap 128. R3 test chhota aaya, draft test = R1 poora test + R3 naye test (import sudhaar ke saath adapted).

## Jaanch (offline /tmp overlay, asal code untouched, network-zero)
- Naya hardening test + purana fencing test kul **116/116 PASS**.
- Probe dobara: evil state/job/list None/0 bina crash, bidi/zero-width/newline/secret/huge owner reject, Devanagari ZWJ owner pass, malformed release False bina badlav, owner-bina-expiry release True, stored " alice " release True, stored bidi owner False, refresh expiry peeche nahi (1100 barkarar), nested qa commit True, nested secret False, `Version`/` lease_owner` False.
- LaneD + phase6 overlay: 23 test, 1 error overlay path artifact (`../../app.js` nahi mila), lease se sambandhit nahi.

## Behaviour owner ko batana hai / apply notes
- Naya input owner/job_id: aas-paas space, bidi, zero-width (ZWJ/ZWNJ chhod kar), control, secret-like, 128 se bada — reject. Stored owner whitespace normalize barkarar; stored bidi/secret/128-se-bada malformed fail-closed.
- Refresh/renew expiry kabhi peeche nahi jayegi.
- Release: malformed expiry/version par False; owner-bina-expiry cleanup True barkarar; expired lease release cleanup allowed.
- Commit updates: recursive jaanch, protected keys strip/case ke baad bhi band, secret/bidi kahin bhi ho toh poora commit False.
- Apply lane caller jaanche: worker naam "nightly" jaisi asal shape, job id lambai 128 ke andar.

## NOT VERIFIED
Asal Supabase state shape, live nightly caller, Windows laptop, asal worker naam/id lambai. Kuch post/push/deploy/network nahi, posting taale band (`POSTING_ENABLED: "false"`, `POSTING_NOT_BEFORE: "2026-12-17"`).

## Draft module — pipeline/worker_lease.py (poora badlav)
```python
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

_SECRET_PATTERN = re.compile(
    r'(?i)('
    r'gsk_[a-z0-9]+'
    r'|sk-[a-z0-9]+'
    r'|pk-[a-z0-9]+'
    r'|xoxb-[a-z0-9-]+'
    r'|ghp_[a-z0-9]+'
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


def _has_unsafe_chars(s: str) -> bool:
    """Return True if s contains control, bidi, or disallowed zero-width chars."""
    for ch in s:
        cp = ord(ch)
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
    if _has_unsafe_chars(s):
        return False
    if _looks_like_secret(s):
        return False
    return True


def _valid_job_id(job_id: Any) -> bool:
    return _is_safe_token(job_id)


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
            if _safe_get(job, "id") == job_id or _safe_get(job, "job_id") == job_id:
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
    for job in all_jobs:
        owner = _safe_get(job, "lease_owner")
        exp = _safe_get(job, "lease_expires_at")
        if (
            owner is not None
            and _is_safe_stored_owner(owner)
            and _is_real_number(exp)
            and exp <= now
        ):
            job["lease_owner"] = None
            job["lease_expires_at"] = None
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
        for k, v in value.items():
            node_count[0] += 1
            if node_count[0] > MAX_UPDATE_NODES:
                return False
            if not isinstance(k, str):
                return False
            stripped_key = k.strip()
            if not stripped_key:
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
        for item in value:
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
    job.update(clean_updates)
    job["version"] = expected_version + 1
    return True

```

## Draft test — pipeline/tests/test_worker_lease_hardening_15dec.py
```python
# ===== test_worker_lease_hardened.py =====
import sys
import os
import unittest
import math

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worker_lease


class EvilDict(dict):
    def get(self, key, default=None):
        raise RuntimeError("evil get")


def make_job(job_id="job1", version=1, owner=None, exp=None):
    job = {"id": job_id, "version": version}
    if owner is not None:
        job["lease_owner"] = owner
    if exp is not None:
        job["lease_expires_at"] = exp
    return job


class TestAcquireLease(unittest.TestCase):
    def test_acquire_new(self):
        job = make_job(version=0)
        state = {"generation_jobs": [job]}
        result = worker_lease.acquire_lease(state, "job1", "nightly", now=1000, ttl_seconds=100)
        self.assertIsNotNone(result)
        self.assertEqual(job["lease_owner"], "nightly")
        self.assertEqual(job["lease_expires_at"], 1100)
        self.assertEqual(job["version"], 1)

    def test_acquire_same_owner_refresh_no_bump_no_shrink(self):
        job = make_job(version=3, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        result = worker_lease.acquire_lease(state, "job1", "nightly", now=1000, ttl_seconds=100)
        self.assertIsNotNone(result)
        self.assertEqual(job["lease_expires_at"], 1500)
        self.assertEqual(job["version"], 3)

    def test_acquire_other_owner_active_fails(self):
        job = make_job(version=1, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        result = worker_lease.acquire_lease(state, "job1", "other", now=1000, ttl_seconds=100)
        self.assertIsNone(result)
        self.assertEqual(job["lease_owner"], "nightly")

    def test_acquire_expired_can_take(self):
        job = make_job(version=1, owner="nightly", exp=900)
        state = {"generation_jobs": [job]}
        result = worker_lease.acquire_lease(state, "job1", "other", now=1000, ttl_seconds=100)
        self.assertIsNotNone(result)
        self.assertEqual(job["lease_owner"], "other")
        self.assertEqual(job["version"], 2)

    def test_acquire_lease_expires_zero_means_no_lease(self):
        job = make_job(version=1, owner=None, exp=0)
        state = {"generation_jobs": [job]}
        result = worker_lease.acquire_lease(state, "job1", "nightly", now=1000, ttl_seconds=100)
        self.assertIsNotNone(result)
        self.assertEqual(job["lease_owner"], "nightly")
        self.assertEqual(job["version"], 2)

    def test_acquire_orphan_expired(self):
        job = make_job(version=1, owner=None, exp=900)
        state = {"generation_jobs": [job]}
        result = worker_lease.acquire_lease(state, "job1", "nightly", now=1000, ttl_seconds=100)
        self.assertIsNotNone(result)
        self.assertEqual(job["lease_owner"], "nightly")

    def test_acquire_duplicate_job_fails_closed(self):
        job1 = make_job(version=1)
        job2 = make_job(version=2)
        state = {"generation_jobs": [job1, job2]}
        result = worker_lease.acquire_lease(state, "job1", "nightly", now=1000)
        self.assertIsNone(result)

    def test_acquire_invalid_owner(self):
        job = make_job(version=1)
        state = {"generation_jobs": [job]}
        bad_owners = [
            "\u202Eevil",      # bidi RLO
            "evil\u200B",      # zero-width space
            "evil\n",          # newline
            "gsk_test123",     # secret-like
            "a" * 10001,       # too long
            " spaced ",         # leading/trailing whitespace
        ]
        for bad in bad_owners:
            result = worker_lease.acquire_lease(state, "job1", bad, now=1000)
            self.assertIsNone(result, f"owner {bad!r} should be rejected")

    def test_acquire_invalid_job_id(self):
        job = make_job(version=1)
        state = {"generation_jobs": [job]}
        bad_ids = [
            " job1 ",
            "\u202Ejob1",
            "job1\n",
            "job1\u200B",
            "gsk_test123",
        ]
        for bad in bad_ids:
            result = worker_lease.acquire_lease(state, bad, "nightly", now=1000)
            self.assertIsNone(result, f"job id {bad!r} should be rejected")

    def test_acquire_devanagari_zwj_ok(self):
        owner = "नाइटली\u200Dकर्मचारी"
        job = make_job(version=1)
        state = {"generation_jobs": [job]}
        result = worker_lease.acquire_lease(state, "job1", owner, now=1000)
        self.assertIsNotNone(result)
        self.assertEqual(job["lease_owner"], owner)

    def test_acquire_devanagari_zwnj_ok(self):
        owner = "नाइटली\u200Cकर्मचारी"
        job = make_job(version=1)
        state = {"generation_jobs": [job]}
        result = worker_lease.acquire_lease(state, "job1", owner, now=1000)
        self.assertIsNotNone(result)
        self.assertEqual(job["lease_owner"], owner)


class TestRenewLease(unittest.TestCase):
    def test_renew_success(self):
        job = make_job(version=2, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        result = worker_lease.renew_lease(state, "job1", "nightly", expected_version=2, now=1000, ttl_seconds=100)
        self.assertIsNotNone(result)
        self.assertEqual(job["lease_expires_at"], 1500)

    def test_renew_shrink_not_allowed(self):
        job = make_job(version=2, owner="nightly", exp=5000)
        state = {"generation_jobs": [job]}
        result = worker_lease.renew_lease(state, "job1", "nightly", expected_version=2, now=1000, ttl_seconds=100)
        self.assertIsNotNone(result)
        self.assertEqual(job["lease_expires_at"], 5000)

    def test_renew_wrong_owner(self):
        job = make_job(version=2, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        result = worker_lease.renew_lease(state, "job1", "other", expected_version=2, now=1000)
        self.assertIsNone(result)

    def test_renew_wrong_version(self):
        job = make_job(version=2, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        result = worker_lease.renew_lease(state, "job1", "nightly", expected_version=3, now=1000)
        self.assertIsNone(result)

    def test_renew_expired(self):
        job = make_job(version=2, owner="nightly", exp=900)
        state = {"generation_jobs": [job]}
        result = worker_lease.renew_lease(state, "job1", "nightly", expected_version=2, now=1000)
        self.assertIsNone(result)


class TestReleaseLease(unittest.TestCase):
    def test_release_success(self):
        job = make_job(version=2, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        result = worker_lease.release_lease(state, "job1", "nightly", expected_version=2)
        self.assertTrue(result)
        self.assertIsNone(job["lease_owner"])
        self.assertIsNone(job["lease_expires_at"])

    def test_release_malformed_lease_fails_closed(self):
        job = make_job(version=2, owner="nightly", exp="bad")
        state = {"generation_jobs": [job]}
        result = worker_lease.release_lease(state, "job1", "nightly", expected_version=2)
        self.assertFalse(result)
        self.assertEqual(job["lease_owner"], "nightly")
        self.assertEqual(job["lease_expires_at"], "bad")

    def test_release_malformed_version_fails_closed(self):
        job = make_job(version="bad", owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        result = worker_lease.release_lease(state, "job1", "nightly", expected_version=2)
        self.assertFalse(result)
        self.assertEqual(job["lease_owner"], "nightly")

    def test_release_expired_lease_ok(self):
        job = make_job(version=2, owner="nightly", exp=900)
        state = {"generation_jobs": [job]}
        result = worker_lease.release_lease(state, "job1", "nightly", expected_version=2)
        self.assertTrue(result)
        self.assertIsNone(job["lease_owner"])

    def test_release_wrong_owner(self):
        job = make_job(version=2, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        result = worker_lease.release_lease(state, "job1", "other", expected_version=2)
        self.assertFalse(result)
        self.assertEqual(job["lease_owner"], "nightly")


class TestExpireExpiredLeases(unittest.TestCase):
    def test_expire_valid(self):
        job = make_job(version=1, owner="nightly", exp=900)
        state = {"generation_jobs": [job]}
        count = worker_lease.expire_expired_leases(state, now=1000)
        self.assertEqual(count, 1)
        self.assertIsNone(job["lease_owner"])
        self.assertIsNone(job["lease_expires_at"])

    def test_expire_ignores_malformed(self):
        job = make_job(version=1, owner="nightly", exp="bad")
        state = {"generation_jobs": [job]}
        count = worker_lease.expire_expired_leases(state, now=1000)
        self.assertEqual(count, 0)
        self.assertEqual(job["lease_expires_at"], "bad")

    def test_expire_ignores_future(self):
        job = make_job(version=1, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        count = worker_lease.expire_expired_leases(state, now=1000)
        self.assertEqual(count, 0)

    def test_expire_ignores_secret_owner(self):
        job = make_job(version=1, owner="gsk_test123", exp=900)
        state = {"generation_jobs": [job]}
        count = worker_lease.expire_expired_leases(state, now=1000)
        self.assertEqual(count, 0)
        self.assertEqual(job["lease_owner"], "gsk_test123")


class TestCommitJobUpdate(unittest.TestCase):
    def test_commit_success(self):
        job = make_job(version=2, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        result = worker_lease.commit_job_update(state, "job1", "nightly", 2, {"status": "done"}, now=1000)
        self.assertTrue(result)
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["version"], 3)

    def test_commit_protected_keys_blocked(self):
        job = make_job(version=2, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        for key in ["version", "Version", " lease_owner ", "LEASE_OWNER", "id", "job_id"]:
            result = worker_lease.commit_job_update(state, "job1", "nightly", 2, {key: "x"}, now=1000)
            self.assertFalse(result, f"key {key!r} should be blocked")
            self.assertEqual(job["version"], 2)

    def test_commit_secret_value_rejected(self):
        job = make_job(version=2, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        result = worker_lease.commit_job_update(state, "job1", "nightly", 2, {"api_key": "gsk_test123"}, now=1000)
        self.assertFalse(result)
        self.assertNotIn("api_key", job)

    def test_commit_bidi_value_rejected(self):
        job = make_job(version=2, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        result = worker_lease.commit_job_update(state, "job1", "nightly", 2, {"text": "\u202Eevil"}, now=1000)
        self.assertFalse(result)

    def test_commit_control_value_rejected(self):
        job = make_job(version=2, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        result = worker_lease.commit_job_update(state, "job1", "nightly", 2, {"text": "evil\n"}, now=1000)
        self.assertFalse(result)

    def test_commit_long_key_rejected(self):
        job = make_job(version=2, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        result = worker_lease.commit_job_update(state, "job1", "nightly", 2, {"a" * 257: "x"}, now=1000)
        self.assertFalse(result)

    def test_commit_nested_container_rejected(self):
        job = make_job(version=2, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        result = worker_lease.commit_job_update(state, "job1", "nightly", 2, {"nested": {"secret": "gsk_x"}}, now=1000)
        self.assertFalse(result)

    def test_commit_empty_updates(self):
        job = make_job(version=2, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        result = worker_lease.commit_job_update(state, "job1", "nightly", 2, {}, now=1000)
        self.assertFalse(result)

    def test_commit_stale_version(self):
        job = make_job(version=2, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        result = worker_lease.commit_job_update(state, "job1", "nightly", 3, {"status": "x"}, now=1000)
        self.assertFalse(result)


class TestEvilDictSafety(unittest.TestCase):
    def test_acquire_evil_state(self):
        state = EvilDict()
        self.assertIsNone(worker_lease.acquire_lease(state, "job1", "nightly"))

    def test_acquire_evil_job(self):
        state = {"generation_jobs": [EvilDict()]}
        self.assertIsNone(worker_lease.acquire_lease(state, "job1", "nightly"))

    def test_release_evil_state(self):
        state = EvilDict()
        self.assertFalse(worker_lease.release_lease(state, "job1", "nightly"))

    def test_commit_evil_state(self):
        job = make_job(version=2, owner="nightly", exp=1500)
        state = EvilDict()
        state["generation_jobs"] = [job]
        self.assertFalse(worker_lease.commit_job_update(state, "job1", "nightly", 2, {"status": "x"}, now=1000))

    def test_expire_evil_state(self):
        state = EvilDict()
        self.assertEqual(worker_lease.expire_expired_leases(state, now=1000), 0)

    def test_commit_evil_updates(self):
        job = make_job(version=2, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        updates = EvilDict({"status": "x"})
        self.assertFalse(worker_lease.commit_job_update(state, "job1", "nightly", 2, updates, now=1000))


if __name__ == "__main__":
    unittest.main()


# --- R3 additions: evil list + owner/job-id cap ---
from worker_lease import acquire_lease, renew_lease, release_lease, expire_expired_leases, commit_job_update, MAX_ID_LEN, _is_safe_token, _is_safe_stored_owner, _safe_list_snapshot, _get_job_unique
class EvilList(list):
    """A list subclass whose __iter__ raises."""
    def __iter__(self):
        raise RuntimeError("evil iteration")

class TestEvilListHandling(unittest.TestCase):
    def test_acquire_with_evil_list_returns_none(self):
        state = {
            "generation_jobs": EvilList([{"id": "job1", "version": 1}]),
            "posts": []
        }
        result = acquire_lease(state, "job1", "owner", now=100, ttl_seconds=10)
        self.assertIsNone(result)

    def test_expire_with_evil_list_returns_zero_no_changes(self):
        job = {"id": "job1", "lease_owner": "owner", "lease_expires_at": 50}
        state = {
            "generation_jobs": EvilList([job]),
            "posts": []
        }
        result = expire_expired_leases(state, now=100)
        self.assertEqual(result, 0)
        # job must remain untouched
        self.assertEqual(job["lease_owner"], "owner")
        self.assertEqual(job["lease_expires_at"], 50)

    def test_commit_with_evil_list_returns_false(self):
        state = {
            "generation_jobs": EvilList([{"id": "job1", "version": 1}]),
            "posts": []
        }
        result = commit_job_update(state, "job1", "owner", 1, {"data": "x"}, now=100)
        self.assertFalse(result)

    def test_get_job_unique_with_evil_list_returns_invalid(self):
        state = {
            "generation_jobs": EvilList([{"id": "job1"}]),
            "posts": []
        }
        job, status = _get_job_unique(state, "job1")
        self.assertIsNone(job)
        self.assertEqual(status, "invalid")

class TestOwnerJobIdCap(unittest.TestCase):
    def test_long_owner_rejected(self):
        long_owner = "a" * (MAX_ID_LEN + 1)
        self.assertFalse(_is_safe_token(long_owner))

    def test_long_job_id_rejected(self):
        long_job_id = "b" * (MAX_ID_LEN + 1)
        self.assertFalse(_is_safe_token(long_job_id))

    def test_stored_owner_too_long_malformed(self):
        long_owner = "c" * (MAX_ID_LEN + 1)
        self.assertFalse(_is_safe_stored_owner(long_owner))

    def test_acquire_with_long_owner_returns_none(self):
        state = {
            "generation_jobs": [{"id": "job1", "version": 1}],
            "posts": []
        }
        long_owner = "d" * (MAX_ID_LEN + 1)
        result = acquire_lease(state, "job1", long_owner, now=100, ttl_seconds=10)
        self.assertIsNone(result)

    def test_commit_with_long_owner_returns_false(self):
        state = {
            "generation_jobs": [{"id": "job1", "version": 1}],
            "posts": []
        }
        long_owner = "e" * (MAX_ID_LEN + 1)
        result = commit_job_update(state, "job1", long_owner, 1, {"data": "x"}, now=100)
        self.assertFalse(result)

    def test_acquire_with_long_job_id_returns_none(self):
        state = {
            "generation_jobs": [{"id": "job1", "version": 1}],
            "posts": []
        }
        long_job_id = "f" * (MAX_ID_LEN + 1)
        result = acquire_lease(state, long_job_id, "owner", now=100, ttl_seconds=10)
        self.assertIsNone(result)

if __name__ == '__main__':
    unittest.main()

```
