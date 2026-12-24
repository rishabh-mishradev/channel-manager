"""Worker lease hardening tests (15 Dec 2026, batch23).

Draft: docs/archive/2026-12/MERCURY-WORKER-LEASE-HARDENING-15DEC.md — asal code se
mila kar adapted (import path pipeline/, ek hi __main__).
"""
import sys
import os
import unittest
import math

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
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
        result = worker_lease.commit_job_update(state, "job1", "nightly", 2, {"text": "evil\x00"}, now=1000)
        self.assertFalse(result)

    def test_commit_multiline_value_allowed(self):
        # Caption/lyrics jaise asal update mein newline jaayaz hai.
        job = make_job(version=2, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        result = worker_lease.commit_job_update(
            state, "job1", "nightly", 2, {"caption": "line1\nline2"}, now=1000)
        self.assertTrue(result)

    def test_commit_long_key_rejected(self):
        job = make_job(version=2, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        result = worker_lease.commit_job_update(state, "job1", "nightly", 2, {"a" * 257: "x"}, now=1000)
        self.assertFalse(result)

    def test_commit_nested_container_rejected(self):
        job = make_job(version=2, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        result = worker_lease.commit_job_update(state, "job1", "nightly", 2, {"nested": {"secret": "gsk_test123"}}, now=1000)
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


class TestApplyAdaptations(unittest.TestCase):
    def test_common_name_not_secret(self):
        # "task-123" mein "sk-123" hai par ye secret nahi hai.
        job = make_job(version=1)
        state = {"generation_jobs": [job]}
        self.assertIsNotNone(
            worker_lease.acquire_lease(state, "job1", "task-123", now=1000))

    def test_hf_token_owner_rejected(self):
        job = make_job(version=1)
        state = {"generation_jobs": [job]}
        self.assertIsNone(worker_lease.acquire_lease(
            state, "job1", "hf_abcdefgh12345678", now=1000))

    def test_stored_whitespace_owner_release(self):
        job = make_job(version=2, owner=" alice ", exp=1500)
        state = {"generation_jobs": [job]}
        self.assertTrue(worker_lease.release_lease(state, "job1", "alice"))

    def test_owner_without_expiry_release_cleanup(self):
        job = make_job(version=2, owner="alice")
        state = {"generation_jobs": [job]}
        self.assertTrue(worker_lease.release_lease(state, "job1", "alice"))

    def test_nested_qa_commit_ok(self):
        job = make_job(version=2, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        self.assertTrue(worker_lease.commit_job_update(
            state, "job1", "nightly", 2,
            {"qa": {"score": 9, "notes": ["ok", "theek"]}}, now=1000))

    def test_evil_nested_updates_rejected(self):
        class EvilItems(dict):
            def items(self):
                raise RuntimeError("evil items")
        job = make_job(version=2, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        self.assertFalse(worker_lease.commit_job_update(
            state, "job1", "nightly", 2, {"qa": EvilItems({"a": 1})}, now=1000))
        self.assertEqual(job["version"], 2)

    def test_space_key_rejected(self):
        job = make_job(version=2, owner="nightly", exp=1500)
        state = {"generation_jobs": [job]}
        self.assertFalse(worker_lease.commit_job_update(
            state, "job1", "nightly", 2, {" status ": "done"}, now=1000))



    def test_whitespace_job_id_preserved(self):
        # worker_router test_38 ka asal intended vyavhaar.
        job = make_job(job_id=" a1 ", version=1)
        state = {"generation_jobs": [job]}
        self.assertIsNotNone(
            worker_lease.acquire_lease(state, " a1 ", "nightly", now=1000))


if __name__ == '__main__':
    unittest.main()

