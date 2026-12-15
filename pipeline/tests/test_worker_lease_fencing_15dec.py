"""Worker lease fencing tests (15 Dec 2026, lane D)."""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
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
