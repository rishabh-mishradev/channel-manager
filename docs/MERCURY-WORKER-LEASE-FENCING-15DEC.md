# Mercury draft — worker lease fencing/commit hijack (15 Dec 2026)

**Gap (probe-proven asal code par):** `pipeline/worker_lease.py` mein `commit_job_update` lease expiry check hi nahi karta tha (expires_at=100 par baad mein commit True), updates se `id`/`version`/`lease_owner`/`lease_expires_at` overwrite karke hijack ho jata tha, aur version bump na hone se wahi expected_version replay baar-baar chal jata tha. `acquire_lease` owner="" aur version=-5 accept karta tha, malformed expiry (`"bad"`) par dusra owner lease chura leta tha, duplicate id (generation_jobs+posts) par sirf pehla job lease hota tha, aur now=1e308+ttl=1e308 se expiry=inf (lease kabhi expire nahi).

**Mercury rounds (low, max 65536, ek-ek call):** round1 18,605 token — poora replacement + 48 test, apne test 48/48 PASS, Muse adversarial probe bhi lagbhag saaf; ek chook mili: stored legacy owner `" a "` normalize nahi hota tha, wahi owner acquire/release se band. Corrected round 22,821 token — stored-owner normalization sab jagah + boundary test, kul 66 test.

**Final design:** commit sirf active lease par, protected key (id/job_id/version/lease_owner/lease_expires_at) par poora update reject bina partial mutation, safal commit version+1 (replay band); owner non-empty stripped, version int>=0 (bool nahi), ttl cap 86400, now negative/bool/NaN reject, expiry inf nahi; malformed/orphan lease state par acquire/renew/commit fail-closed bina mutation, matching owner release karke saaf kar sakta hai; duplicate identity fail-closed (wahi dict object do jagah = ek); `expire_expired_leases` sirf valid expired saaf karta hai, malformed manual repair ke liye chhodta hai; release wall-clock expiry nahi dekhta (phase6 test acquire now=100 phir release barkarar).

**Test (offline /tmp, asal pipeline apply NAHI):** Mercury test **66/66 PASS**; phase6 apply-batch test draft overlay ke saath **8/8 PASS**; Muse spot probe — legacy `" a "` acquire normalize PASS, expired commit False, hijack False, replay dusri baar False. Network-zero (pure functions).

**Apply-ready:** Haan, draft ke roop mein — poori file replacement + test file `pipeline/tests/` mein, phir poori suite. Behaviour badlav owner ko batana hai: safal commit ab version badhayega (caller ko naya version padhna hoga), ttl>86400 ab reject hoga, malformed lease wala job manual repair bina aage nahi badhega. Caller abhi sirf worker_router acquire + generation_jobs release use karta hai, commit_job_update ka koi caller nahi — isliye fencing abhi wiring baaki hai, ye draft sirf lease module theek karta hai. Kuch post/deploy/push/network/secrets/migration nahi, posting taale band.

**Agla gap:** commit_job_update caller wiring (router/nightly result commit fencing ke saath) ya agla untouched gap.

---

## Replacement `pipeline/worker_lease.py`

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


def _lease_malformed(job: Dict[str, Any]) -> bool:
    """True if lease fields are inconsistent / malformed."""
    owner = job.get("lease_owner")
    exp = job.get("lease_expires_at")
    if owner is None and exp is None:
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
    if _lease_malformed(job):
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
    if _lease_malformed(job):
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
    if _lease_malformed(job):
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
```

## Test file (apply par `pipeline/tests/test_worker_lease_fencing_15dec.py`)

```python
# ===== test_worker_lease.py =====
import unittest
import worker_lease


class TestWorkerLease(unittest.TestCase):
    def setUp(self):
        self.state = {
            "generation_jobs": [
                {"id": "j1", "version": 1},
                {"id": "j2", "version": 2},
            ],
            "posts": [
                {"job_id": "p1", "version": 1},
            ],
        }

    def get_job(self, job_id):
        for key in ("generation_jobs", "posts"):
            for job in self.state.get(key, []):
                if job.get("id") == job_id or job.get("job_id") == job_id:
                    return job
        return None

    # ---------- acquire ----------
    def test_acquire_new_lease_sets_version_and_owner(self):
        job = self.get_job("j1")
        result = worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        self.assertIs(result, job)
        self.assertEqual(job["lease_owner"], "alice")
        self.assertEqual(job["lease_expires_at"], 110.0)
        self.assertEqual(job["version"], 2)  # bumped from 1

    def test_acquire_rejects_empty_owner(self):
        before = dict(self.get_job("j1"))
        result = worker_lease.acquire_lease(self.state, "j1", "", now=100.0)
        self.assertIsNone(result)
        self.assertEqual(self.get_job("j1"), before)

    def test_acquire_rejects_whitespace_owner(self):
        before = dict(self.get_job("j1"))
        result = worker_lease.acquire_lease(self.state, "j1", "   ", now=100.0)
        self.assertIsNone(result)
        self.assertEqual(self.get_job("j1"), before)

    def test_acquire_rejects_negative_version(self):
        job = self.get_job("j1")
        job["version"] = -5
        before = dict(job)
        result = worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0)
        self.assertIsNone(result)
        self.assertEqual(job, before)

    def test_acquire_rejects_bool_version(self):
        job = self.get_job("j1")
        job["version"] = True
        before = dict(job)
        result = worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0)
        self.assertIsNone(result)
        self.assertEqual(job, before)

    def test_acquire_rejects_invalid_ttl_bool(self):
        before = dict(self.get_job("j1"))
        result = worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=True)
        self.assertIsNone(result)
        self.assertEqual(self.get_job("j1"), before)

    def test_acquire_rejects_huge_ttl(self):
        before = dict(self.get_job("j1"))
        result = worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=1e308)
        self.assertIsNone(result)
        self.assertEqual(self.get_job("j1"), before)

    def test_acquire_rejects_negative_now(self):
        before = dict(self.get_job("j1"))
        result = worker_lease.acquire_lease(self.state, "j1", "alice", now=-1.0)
        self.assertIsNone(result)
        self.assertEqual(self.get_job("j1"), before)

    def test_acquire_rejects_non_finite_now(self):
        before = dict(self.get_job("j1"))
        result = worker_lease.acquire_lease(self.state, "j1", "alice", now=float("inf"))
        self.assertIsNone(result)
        self.assertEqual(self.get_job("j1"), before)

    def test_acquire_same_owner_refreshes_without_version_bump(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        version_before = job["version"]
        result = worker_lease.acquire_lease(self.state, "j1", "alice", now=105.0, ttl_seconds=10)
        self.assertIs(result, job)
        self.assertEqual(job["lease_expires_at"], 115.0)
        self.assertEqual(job["version"], version_before)

    def test_acquire_same_owner_refresh_fails_on_malformed_version(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        job["version"] = "bad"
        before = dict(job)
        result = worker_lease.acquire_lease(self.state, "j1", "alice", now=105.0, ttl_seconds=10)
        self.assertIsNone(result)
        self.assertEqual(job, before)

    def test_acquire_other_owner_fails_on_active_lease(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        before = dict(job)
        result = worker_lease.acquire_lease(self.state, "j1", "bob", now=105.0)
        self.assertIsNone(result)
        self.assertEqual(job, before)

    def test_acquire_expired_lease_allows_new_owner_and_bumps_version(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        version_before = job["version"]
        result = worker_lease.acquire_lease(self.state, "j1", "bob", now=200.0, ttl_seconds=10)
        self.assertIs(result, job)
        self.assertEqual(job["lease_owner"], "bob")
        self.assertEqual(job["lease_expires_at"], 210.0)
        self.assertEqual(job["version"], version_before + 1)

    def test_acquire_fails_on_malformed_lease_owner_string_expiry(self):
        job = self.get_job("j1")
        job["lease_owner"] = "a"
        job["lease_expires_at"] = "bad"
        before = dict(job)
        result = worker_lease.acquire_lease(self.state, "j1", "bob", now=100.0)
        self.assertIsNone(result)
        self.assertEqual(job, before)

    def test_acquire_fails_on_malformed_lease_nonstr_owner(self):
        job = self.get_job("j1")
        job["lease_owner"] = 123
        job["lease_expires_at"] = 100.0
        before = dict(job)
        result = worker_lease.acquire_lease(self.state, "j1", "bob", now=100.0)
        self.assertIsNone(result)
        self.assertEqual(job, before)

    def test_acquire_fails_on_malformed_lease_bool_expiry(self):
        job = self.get_job("j1")
        job["lease_owner"] = "a"
        job["lease_expires_at"] = True
        before = dict(job)
        result = worker_lease.acquire_lease(self.state, "j1", "bob", now=100.0)
        self.assertIsNone(result)
        self.assertEqual(job, before)

    def test_acquire_fails_on_malformed_lease_nan_expiry(self):
        job = self.get_job("j1")
        job["lease_owner"] = "a"
        job["lease_expires_at"] = float("nan")
        before = dict(job)
        result = worker_lease.acquire_lease(self.state, "j1", "bob", now=100.0)
        self.assertIsNone(result)
        self.assertEqual(job, before)

    def test_acquire_fails_on_malformed_lease_inf_expiry(self):
        job = self.get_job("j1")
        job["lease_owner"] = "a"
        job["lease_expires_at"] = float("inf")
        before = dict(job)
        result = worker_lease.acquire_lease(self.state, "j1", "bob", now=100.0)
        self.assertIsNone(result)
        self.assertEqual(job, before)

    def test_acquire_fails_on_duplicate_job_id(self):
        self.state["posts"].append({"id": "j1", "version": 1})
        before = [dict(j) for j in self.state["generation_jobs"] + self.state["posts"]]
        result = worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0)
        self.assertIsNone(result)
        after = [dict(j) for j in self.state["generation_jobs"] + self.state["posts"]]
        self.assertEqual(before, after)

    def test_acquire_fails_on_empty_job_id(self):
        before = dict(self.get_job("j1"))
        result = worker_lease.acquire_lease(self.state, "", "alice", now=100.0)
        self.assertIsNone(result)
        self.assertEqual(self.get_job("j1"), before)

    # ---------- renew ----------
    def test_renew_renews_active_lease(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        result = worker_lease.renew_lease(self.state, "j1", "alice", expected_version=2, now=105.0, ttl_seconds=10)
        self.assertIs(result, job)
        self.assertEqual(job["lease_expires_at"], 115.0)

    def test_renew_fails_wrong_owner(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        before = dict(job)
        result = worker_lease.renew_lease(self.state, "j1", "bob", now=105.0)
        self.assertIsNone(result)
        self.assertEqual(job, before)

    def test_renew_fails_wrong_version(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        before = dict(job)
        result = worker_lease.renew_lease(self.state, "j1", "alice", expected_version=99, now=105.0)
        self.assertIsNone(result)
        self.assertEqual(job, before)

    def test_renew_fails_expired_lease(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        before = dict(job)
        result = worker_lease.renew_lease(self.state, "j1", "alice", now=200.0)
        self.assertIsNone(result)
        self.assertEqual(job, before)

    def test_renew_fails_malformed_lease(self):
        job = self.get_job("j1")
        job["lease_owner"] = "alice"
        job["lease_expires_at"] = "bad"
        before = dict(job)
        result = worker_lease.renew_lease(self.state, "j1", "alice", now=100.0)
        self.assertIsNone(result)
        self.assertEqual(job, before)

    def test_renew_fails_negative_expected_version(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        before = dict(job)
        result = worker_lease.renew_lease(self.state, "j1", "alice", expected_version=-1, now=105.0)
        self.assertIsNone(result)
        self.assertEqual(job, before)

    # ---------- release ----------
    def test_release_releases_matching_owner(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        result = worker_lease.release_lease(self.state, "j1", "alice")
        self.assertTrue(result)
        self.assertIsNone(job["lease_owner"])
        self.assertIsNone(job["lease_expires_at"])

    def test_release_fails_wrong_owner(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        before = dict(job)
        result = worker_lease.release_lease(self.state, "j1", "bob")
        self.assertFalse(result)
        self.assertEqual(job, before)

    def test_release_fails_wrong_version(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        before = dict(job)
        result = worker_lease.release_lease(self.state, "j1", "alice", expected_version=99)
        self.assertFalse(result)
        self.assertEqual(job, before)

    def test_release_allows_release_without_checking_expiry(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        # Real wall clock is far past expiry; release should still succeed.
        result = worker_lease.release_lease(self.state, "j1", "alice")
        self.assertTrue(result)
        self.assertIsNone(job["lease_owner"])

    def test_release_fails_on_duplicate_job_id(self):
        self.state["posts"].append({"id": "j1", "version": 1})
        result = worker_lease.release_lease(self.state, "j1", "alice")
        self.assertFalse(result)

    # ---------- expire_expired_leases ----------
    def test_expire_expired_leases_clears_valid_expired(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        count = worker_lease.expire_expired_leases(self.state, now=200.0)
        self.assertEqual(count, 1)
        self.assertIsNone(job["lease_owner"])
        self.assertIsNone(job["lease_expires_at"])

    def test_expire_expired_leases_ignores_malformed_orphan_expiry(self):
        job = self.get_job("j1")
        job["lease_owner"] = None
        job["lease_expires_at"] = 50.0
        count = worker_lease.expire_expired_leases(self.state, now=200.0)
        self.assertEqual(count, 0)
        self.assertEqual(job["lease_expires_at"], 50.0)

    def test_expire_expired_leases_ignores_future_expiry(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        count = worker_lease.expire_expired_leases(self.state, now=105.0)
        self.assertEqual(count, 0)
        self.assertEqual(job["lease_owner"], "alice")

    def test_expire_expired_leases_ignores_invalid_now(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        count = worker_lease.expire_expired_leases(self.state, now=-1.0)
        self.assertEqual(count, 0)
        self.assertEqual(job["lease_owner"], "alice")

    # ---------- commit ----------
    def test_commit_success_bumps_version(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        result = worker_lease.commit_job_update(self.state, "j1", "alice", 2, {"status": "done"}, now=105.0)
        self.assertTrue(result)
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["version"], 3)

    def test_commit_fails_after_expiry(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        before = dict(job)
        result = worker_lease.commit_job_update(self.state, "j1", "alice", 2, {"status": "done"}, now=200.0)
        self.assertFalse(result)
        self.assertEqual(job, before)

    def test_commit_rejects_protected_fields(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        before = dict(job)
        result = worker_lease.commit_job_update(self.state, "j1", "alice", 2, {"id": "hack"}, now=105.0)
        self.assertFalse(result)
        self.assertEqual(job, before)

    def test_commit_replay_fails_after_success(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        self.assertTrue(worker_lease.commit_job_update(self.state, "j1", "alice", 2, {"status": "done"}, now=105.0))
        result = worker_lease.commit_job_update(self.state, "j1", "alice", 2, {"status": "again"}, now=106.0)
        self.assertFalse(result)

    def test_commit_fails_empty_updates(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        before = dict(job)
        result = worker_lease.commit_job_update(self.state, "j1", "alice", 2, {}, now=105.0)
        self.assertFalse(result)
        self.assertEqual(job, before)

    def test_commit_fails_non_string_key(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        before = dict(job)
        result = worker_lease.commit_job_update(self.state, "j1", "alice", 2, {1: "x"}, now=105.0)
        self.assertFalse(result)
        self.assertEqual(job, before)

    def test_commit_fails_wrong_owner(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        before = dict(job)
        result = worker_lease.commit_job_update(self.state, "j1", "bob", 2, {"status": "done"}, now=105.0)
        self.assertFalse(result)
        self.assertEqual(job, before)

    def test_commit_fails_wrong_version(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        before = dict(job)
        result = worker_lease.commit_job_update(self.state, "j1", "alice", 99, {"status": "done"}, now=105.0)
        self.assertFalse(result)
        self.assertEqual(job, before)

    def test_commit_fails_malformed_lease(self):
        job = self.get_job("j1")
        job["lease_owner"] = "alice"
        job["lease_expires_at"] = "bad"
        before = dict(job)
        result = worker_lease.commit_job_update(self.state, "j1", "alice", 1, {"status": "done"}, now=105.0)
        self.assertFalse(result)
        self.assertEqual(job, before)

    def test_commit_fails_on_duplicate_job_id(self):
        self.state["posts"].append({"id": "j1", "version": 1})
        result = worker_lease.commit_job_update(self.state, "j1", "alice", 1, {"status": "done"}, now=105.0)
        self.assertFalse(result)

    def test_commit_fails_negative_expected_version(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        before = dict(job)
        result = worker_lease.commit_job_update(self.state, "j1", "alice", -1, {"status": "done"}, now=105.0)
        self.assertFalse(result)
        self.assertEqual(job, before)

    def test_commit_no_mutation_on_failure(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        before = dict(job)
        # Wrong owner
        worker_lease.commit_job_update(self.state, "j1", "bob", 2, {"status": "x"}, now=105.0)
        self.assertEqual(job, before)
        # Wrong version
        worker_lease.commit_job_update(self.state, "j1", "alice", 99, {"status": "x"}, now=105.0)
        self.assertEqual(job, before)
        # Expired
        worker_lease.commit_job_update(self.state, "j1", "alice", 2, {"status": "x"}, now=200.0)
        self.assertEqual(job, before)

    # ---------- preserved phase6 behavior ----------
    def test_preserve_phase6_acquire_then_release_without_now(self):
        job = self.get_job("j1")
        result = worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        self.assertIsNotNone(result)
        # release without now must still succeed even though real wall clock is past expiry
        self.assertTrue(worker_lease.release_lease(self.state, "j1", "alice"))
        self.assertIsNone(job["lease_owner"])

    # ---------- new boundary tests ----------
    def test_acquire_normalizes_stored_owner_whitespace_on_refresh(self):
        job = self.get_job("j1")
        job["lease_owner"] = " alice "
        job["lease_expires_at"] = 110.0
        job["version"] = 2
        result = worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        self.assertIs(result, job)
        self.assertEqual(job["lease_owner"], "alice")
        self.assertEqual(job["lease_expires_at"], 110.0)
        self.assertEqual(job["version"], 2)

    def test_release_normalizes_stored_owner_whitespace(self):
        job = self.get_job("j1")
        job["lease_owner"] = " alice "
        job["lease_expires_at"] = 110.0
        job["version"] = 2
        result = worker_lease.release_lease(self.state, "j1", "alice")
        self.assertTrue(result)
        self.assertIsNone(job["lease_owner"])
        self.assertIsNone(job["lease_expires_at"])

    def test_renew_normalizes_stored_owner_whitespace(self):
        job = self.get_job("j1")
        job["lease_owner"] = " alice "
        job["lease_expires_at"] = 110.0
        job["version"] = 2
        result = worker_lease.renew_lease(self.state, "j1", "alice", expected_version=2, now=100.0, ttl_seconds=10)
        self.assertIs(result, job)
        self.assertEqual(job["lease_expires_at"], 110.0)
        # owner is not rewritten in renew, but comparison succeeded
        self.assertEqual(job["lease_owner"], " alice ")

    def test_commit_normalizes_stored_owner_whitespace(self):
        job = self.get_job("j1")
        job["lease_owner"] = " alice "
        job["lease_expires_at"] = 110.0
        job["version"] = 2
        result = worker_lease.commit_job_update(self.state, "j1", "alice", 2, {"status": "done"}, now=100.0)
        self.assertTrue(result)
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["version"], 3)
        # owner remains as stored; comparison was normalized
        self.assertEqual(job["lease_owner"], " alice ")

    def test_expire_expired_leases_with_stored_owner_whitespace(self):
        job = self.get_job("j1")
        job["lease_owner"] = " alice "
        job["lease_expires_at"] = 50.0
        job["version"] = 1
        count = worker_lease.expire_expired_leases(self.state, now=100.0)
        self.assertEqual(count, 1)
        self.assertIsNone(job["lease_owner"])
        self.assertIsNone(job["lease_expires_at"])

    def test_commit_fails_at_exact_expiry(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        before = dict(job)
        result = worker_lease.commit_job_update(self.state, "j1", "alice", 2, {"status": "done"}, now=110.0)
        self.assertFalse(result)
        self.assertEqual(job, before)

    def test_renew_fails_at_exact_expiry(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        before = dict(job)
        result = worker_lease.renew_lease(self.state, "j1", "alice", expected_version=2, now=110.0)
        self.assertIsNone(result)
        self.assertEqual(job, before)

    def test_acquire_other_succeeds_at_exact_expiry(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        version_before = job["version"]
        result = worker_lease.acquire_lease(self.state, "j1", "bob", now=110.0, ttl_seconds=10)
        self.assertIs(result, job)
        self.assertEqual(job["lease_owner"], "bob")
        self.assertEqual(job["lease_expires_at"], 120.0)
        self.assertEqual(job["version"], version_before + 1)

    def test_ttl_86400_ok(self):
        job = self.get_job("j1")
        result = worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=86400)
        self.assertIs(result, job)
        self.assertEqual(job["lease_expires_at"], 86500.0)

    def test_ttl_86400_point1_fails_no_mutation(self):
        job = self.get_job("j1")
        before = dict(job)
        result = worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=86400.1)
        self.assertIsNone(result)
        self.assertEqual(job, before)

    def test_now_true_fails(self):
        before = dict(self.get_job("j1"))
        result = worker_lease.acquire_lease(self.state, "j1", "alice", now=True)
        self.assertIsNone(result)
        self.assertEqual(self.get_job("j1"), before)

    def test_now_nan_fails(self):
        before = dict(self.get_job("j1"))
        result = worker_lease.acquire_lease(self.state, "j1", "alice", now=float("nan"))
        self.assertIsNone(result)
        self.assertEqual(self.get_job("j1"), before)

    def test_orphan_future_expiry_acquire_fails(self):
        job = self.get_job("j1")
        job["lease_owner"] = None
        job["lease_expires_at"] = 200.0
        before = dict(job)
        result = worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0)
        self.assertIsNone(result)
        self.assertEqual(job, before)

    def test_owner_without_expiry_release_succeeds(self):
        job = self.get_job("j1")
        job["lease_owner"] = "alice"
        job["lease_expires_at"] = None
        result = worker_lease.release_lease(self.state, "j1", "alice")
        self.assertTrue(result)
        self.assertIsNone(job["lease_owner"])
        self.assertIsNone(job["lease_expires_at"])

    def test_owner_without_expiry_acquire_other_fails(self):
        job = self.get_job("j1")
        job["lease_owner"] = "alice"
        job["lease_expires_at"] = None
        before = dict(job)
        result = worker_lease.acquire_lease(self.state, "j1", "bob", now=100.0)
        self.assertIsNone(result)
        self.assertEqual(job, before)

    def test_same_dict_object_in_both_lists_counts_once(self):
        job = {"id": "dup", "version": 1}
        self.state["generation_jobs"].append(job)
        self.state["posts"].append(job)
        result = worker_lease.acquire_lease(self.state, "dup", "alice", now=100.0, ttl_seconds=10)
        self.assertIs(result, job)
        self.assertEqual(job["lease_owner"], "alice")
        self.assertEqual(job["version"], 2)

    def test_commit_empty_updates_no_version_bump(self):
        job = self.get_job("j1")
        worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        version_before = job["version"]
        result = worker_lease.commit_job_update(self.state, "j1", "alice", 2, {}, now=105.0)
        self.assertFalse(result)
        self.assertEqual(job["version"], version_before)

    def test_version_zero_acquire_bumps_to_one(self):
        job = self.get_job("j1")
        job["version"] = 0
        result = worker_lease.acquire_lease(self.state, "j1", "alice", now=100.0, ttl_seconds=10)
        self.assertIs(result, job)
        self.assertEqual(job["version"], 1)


if __name__ == "__main__":
    unittest.main()
```
