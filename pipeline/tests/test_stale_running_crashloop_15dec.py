"""Batch16: stale-running crash-loop cap (Mercury draft apply).

Behaviour: crash requeue sirf 3 baar, phir blocked; corrupt counter
fail-closed blocked; future started_at >1h stale; rendered
retry>=3/corrupt blocked. Network bilkul nahi."""
import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import supabase_sync as ss


def _iso(hours):
    now = datetime.datetime.now(datetime.timezone.utc)
    return (now + datetime.timedelta(hours=hours)).isoformat()


class StaleRunningTests(unittest.TestCase):
    def test_stale_fresh_future(self):
        self.assertTrue(ss._stale_running({}))
        self.assertTrue(ss._stale_running({"started_at": "garbage"}))
        self.assertTrue(ss._stale_running({"started_at": _iso(-4)}))
        self.assertFalse(ss._stale_running({"started_at": _iso(-1)}))
        self.assertFalse(ss._stale_running({"started_at": _iso(0.5)}))
        self.assertTrue(ss._stale_running({"started_at": _iso(2)}))
        self.assertTrue(ss._stale_running({"started_at": _iso(24 * 30)}))

    def test_counter_fail_closed(self):
        self.assertEqual(ss._safe_counter(None), 0)
        self.assertEqual(ss._safe_counter(2), 2)
        for bad in ("abc", "2", True, False, -1, 2.0, 2.9, [1], {"a": 1}):
            self.assertEqual(ss._safe_counter(bad), ss.MAX_STALE_REQUEUE, bad)
            self.assertTrue(ss._is_corrupt_counter(bad), bad)

    def test_crash_loop_1_2_3_then_blocked(self):
        state = {"generation_jobs": [{
            "id": "j1", "generation_status": "running",
            "started_at": _iso(-4)}], "posts": []}
        for want in (1, 2, 3):
            out = ss.find_queued_jobs(state)
            self.assertEqual(len(out), 1)
            job = state["generation_jobs"][0]
            self.assertEqual(job["crash_requeue_count"], want)
            job["generation_status"] = "running"
            job["started_at"] = _iso(-4)
        self.assertEqual(ss.find_queued_jobs(state), [])
        job = state["generation_jobs"][0]
        self.assertEqual(job["generation_status"], "blocked")
        self.assertIn("manual intervention", job["generation_error"])

    def test_corrupt_crash_counter_blocked(self):
        state = {"generation_jobs": [{
            "id": "j1", "generation_status": "running",
            "started_at": _iso(-4), "crash_requeue_count": "abc"}],
            "posts": []}
        self.assertEqual(ss.find_queued_jobs(state), [])
        job = state["generation_jobs"][0]
        self.assertEqual(job["generation_status"], "blocked")
        self.assertIn("corrupt", job["generation_error"])

    def test_fresh_running_untouched(self):
        state = {"generation_jobs": [{
            "id": "j1", "generation_status": "running",
            "started_at": _iso(-1)}], "posts": []}
        self.assertEqual(ss.find_queued_jobs(state), [])
        self.assertEqual(state["generation_jobs"][0]["generation_status"],
                         "running")

    def test_rendered_retry_cap_and_corrupt_blocked(self):
        for retry in (3, 5, "abc", True, -99, 2.9, [1]):
            state = {"generation_jobs": [{
                "id": "j1", "generation_status": "rendered",
                "retry_count": retry}], "posts": []}
            self.assertEqual(ss.find_queued_jobs(state), [], retry)
            self.assertEqual(state["generation_jobs"][0]
                             ["generation_status"], "blocked", retry)
        state = {"generation_jobs": [{
            "id": "j1", "generation_status": "rendered",
            "retry_count": 2}], "posts": []}
        self.assertEqual(len(ss.find_queued_jobs(state)), 1)

    def test_post_side_cap_no_status_invented(self):
        state = {"generation_jobs": [], "posts": [{
            "id": "p1", "generation_status": "running",
            "started_at": _iso(-4), "crash_requeue_count": 3}]}
        self.assertEqual(ss.find_queued_jobs(state), [])
        post = state["posts"][0]
        self.assertEqual(post["generation_status"], "blocked")
        self.assertNotIn("status", post)

    def test_apply_job_result_corrupt_retry_no_crash(self):
        # Asal signature: apply_job_result(state, job_id, result)
        for bad in ("abc", True, -5, 2.9, [1]):
            state = {"generation_jobs": [{
                "id": "j1", "generation_status": "running",
                "retry_count": bad}], "posts": []}
            ss.apply_job_result(state, "j1",
                                {"generation_status": "rendered"})
            self.assertEqual(state["generation_jobs"][0]["retry_count"],
                             ss.MAX_STALE_REQUEUE + 1, bad)
        state = {"generation_jobs": [{
            "id": "j1", "generation_status": "running",
            "retry_count": None}], "posts": []}
        ss.apply_job_result(state, "j1", {"generation_status": "rendered"})
        self.assertEqual(state["generation_jobs"][0]["retry_count"], 1)


if __name__ == "__main__":
    unittest.main()
