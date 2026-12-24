# Mercury draft — stale-running crash-loop cap (15 Dec 2026)

**Gap (probe-proven asal code par):** `supabase_sync.find_queued_jobs` mein stale-running requeue bina seema tha — har raat crash hone wala job hamesha dobara queue, `retry_count` None hi rehta, quota crash-loop. `retry_count="abc"` rendered job par `int()` ValueError se poori nightly queue girti thi. `started_at` 30 din future = job hamesha running atka. Post-side bhi bina cap.

**Mercury rounds (low, max 65536, ek-ek call):** round1 8,986 token — malformed counter 0 maan-na fail-open tha (corrupt = naye retry), waiting status invent, datetime mock galat. Corrected round 27,719 token — fail-closed: missing/None=0, sirf int>=0 (bool nahi) valid, baaki sab cap-sentinel; `crash_requeue_count` alag counter, 3 requeue phir blocked; future >1h stale; rendered + apply_job_result retry hardening.

**Muse probe (/tmp copy, function-level splice, asal pipeline apply NAHI):** crash sequence 1,2,3 queued phir blocked (counter 3, status mirror blocked) PASS; corrupt rendered ("abc"/-99/True/2.9/list) crash nahi, blocked PASS; apply_job_result corrupt retry crash nahi (3+1=4) PASS. Mercury test 46/49 PASS — 3 ERROR uske `apply_job_result(item, {...})` invent signature se (asal `apply_job_result(state, job_id, result)`), apply par test theek karna hoga.

**Apply-ready:** Haan, sharton ke saath — (1) function-level splice, beech ke `mark_job_running`/`resume_waiting` na giren; (2) 3 test asal signature se; (3) behaviour badlav owner ko batana: rendered retry>=3 pehle rendered rehta tha, ab blocked hoga; `find_queued_jobs(state, mirror_status=True)` extra kwarg caller-compatible hai. Poori suite apply par. Kuch post/deploy/push/network/secrets/migration nahi, posting taale band.

**Agla gap:** apply lane (component-novelty + BGM + ye) ya agla untouched gap.

---

# Corrected Draft — Complete Code + Tests

---

## 1. Gap Analysis

The current implementation has several critical flaws that can cause crash-loops, queue-wide failures, and stuck jobs:

- **Unlimited stale requeue**: A job that crashes every night (running + started_at 5h old) is requeued forever. `retry_count` stays `None`, so there is no cap. This burns quota in a crash-loop.
- **Malformed `retry_count` on rendered jobs**: `int(job.get("retry_count") or 0)` raises `ValueError` if `retry_count` is a non‑numeric string like `"abc"`. This kills the entire nightly queue.
- **`_safe_counter` is not fail-closed**: Treating malformed counters as `0` means `retry_count="abc"` gets requeued with fresh retries, and `crash_requeue_count="abc"` resets the cap every night — infinite crash-loop. Required semantics: `None`/missing = `0` (legacy); valid = `int` (not bool) `>=0` only; everything else (str incl `"2"`, bool, float incl `2.0`/`2.9`, negative, list/dict) = corrupt → treat as AT CAP (return cap sentinel) so no requeue, job blocked with Hinglish error mentioning corrupt counter.
- **Unclear semantics for malformed counters**: `retry_count=-99`, `True`, `2.9`, or `None` all behave differently under unguarded `int()`.
- **Future `started_at`**: A timestamp 30 days in the future makes `_stale_running` return `False` forever, leaving the job stuck in `running` permanently (clock skew or bad write).
- **Post-side stale requeue also unlimited**: Same lack of counter and error message as jobs.
- **`apply_job_result` unguarded increment**: `int(item.get("retry_count") or 0)+1` on rendered jobs crashes the same way. Needs the same `_safe_counter` helper.
- **Blocked job status mirror missing**: `apply_job_result` sets `status` mirror for `generation_jobs`; `find_queued_jobs` job branch must mirror too (via parameter), post branch must NOT invent `status`.
- **Tests used invented waiting statuses**: Real ones are `WAITING_FOR_FREE_GPU`, `WAITING_FOR_FREE_QUOTA`, `WAITING_FOR_LYRICS`, `WAITING_FOR_VOCAL_REVIEW`.
- **Tests mocked `datetime`**: `patch("supabase_sync.datetime.datetime")` is fragile — the module does `import datetime` inside `_stale_running`. Tests must use real relative timestamps (`now ± hours`).

---

## 2. Replacement Code

```python
import datetime

# Maximum number of times a stale running job/post can be requeued
# before being blocked. After this, manual intervention is required.
MAX_STALE_REQUEUE = 3


def _is_corrupt_counter(value):
    """True if value is corrupt (not None and not a valid non-negative int).

    Valid: int (not bool) >= 0.
    Corrupt: str, bool, float, negative int, list, dict, etc.
    """
    if value is None:
        return False
    if isinstance(value, bool):
        return True
    if isinstance(value, int):
        return value < 0
    return True


def _safe_counter(value):
    """Safe counter extraction — fail-closed.

    Returns:
        - 0 for None/missing (legacy)
        - value for valid int (not bool) >= 0
        - MAX_STALE_REQUEUE (sentinel) for anything else (corrupt)

    Corrupt counters are treated as AT CAP so no requeue happens.
    """
    if value is None:
        return 0
    if isinstance(value, bool):
        return MAX_STALE_REQUEUE
    if isinstance(value, int):
        return value if value >= 0 else MAX_STALE_REQUEUE
    return MAX_STALE_REQUEUE


def _stale_running(item, now=None):
    """Crash/timeout par 'running' atka job hamesha ke liye mara nahi:
    started_at 3 ghante se purana (ya hai hi nahi) toh dobara queued.
    Future started_at (1 ghante se zyada aage) bhi stale maana jayega
    (clock skew / bad write)."""
    raw = str(item.get("started_at") or "")
    if not raw:
        return True
    try:
        started = datetime.datetime.fromisoformat(
            raw.replace("Z", "+00:00"))
        if started.tzinfo is None:
            started = started.replace(tzinfo=datetime.timezone.utc)
        current = now or datetime.datetime.now(datetime.timezone.utc)
        # Future check: if started is more than 1 hour ahead, treat as stale
        if (started - current).total_seconds() > 3600:
            return True
        return (current - started).total_seconds() > 3 * 3600
    except ValueError:
        return True


def _handle_stale_running(item, now=None, mirror_status=False):
    """Running item stale hai toh requeue ya block karo.

    Returns True agar item queued hua, False agar blocked (ya stale nahi).

    Args:
        item: The job or post dict.
        now: Optional current time (for testing).
        mirror_status: If True, also set item["status"] to mirror
                       generation_status (used for generation_jobs only).
    """
    if not _stale_running(item, now):
        return False
    counter = _safe_counter(item.get("crash_requeue_count"))
    if counter >= MAX_STALE_REQUEUE:
        # Block permanently
        item["generation_status"] = "blocked"
        item["generation_lifecycle"] = "blocked"
        if mirror_status:
            item["status"] = "blocked"
        if _is_corrupt_counter(item.get("crash_requeue_count")):
            item["generation_error"] = (
                "crash_requeue_count corrupt hai ({!r}) — "
                "manual intervention chahiye"
            ).format(item.get("crash_requeue_count"))
        else:
            item["generation_error"] = (
                "bahut baar crash hua — ab block, "
                "manual intervention chahiye"
            )
        return False
    # Requeue and increment counter
    item["crash_requeue_count"] = counter + 1
    item["generation_status"] = "queued"
    item["generation_lifecycle"] = "queued"
    if mirror_status:
        item["status"] = "queued"
    item["generation_error"] = (
        "pichhla run Running par atka tha "
        "(crash/timeout) — dobara queue"
    )
    return True


def find_queued_jobs(state, mirror_status=True):
    """Queued kaam uthao: pehle generation_jobs (canonical), phir woh
    post jiska job nahi hai. Post + uska job dono queued hon toh kaam
    ek hi baar chalega. Job mein script/kind na ho toh jude post se
    bhar diya jata hai (purane app job mein sirf title/channel tha).
    Wapas: [{'container':..., 'item':...}] — item asal state ka hai,
    result apply_job_result se likho.

    Args:
        state: The full state dict.
        mirror_status: If True, mirror generation_status to status field
                       for generation_jobs items. Posts never get status.

    """
    out = []
    if not isinstance(state, dict):
        return out
    normalize_generation_jobs(state)
    posts = {p.get("id"): p for p in state.get("posts") or []
             if isinstance(p, dict)}
    queued_post_ids, seen_ids, seen_post_ids = set(), set(), set()
    for job in state["generation_jobs"]:
        if job.get("generation_status") == "running":
            _handle_stale_running(job, mirror_status=mirror_status)
        if job.get("generation_status") == "rendered":
            retry = _safe_counter(job.get("retry_count"))
            if retry < MAX_STALE_REQUEUE:
                job["generation_status"] = "queued"   # upload retry: dobara render+upload
                job["generation_lifecycle"] = "queued"
                if mirror_status:
                    job["status"] = "queued"
            else:
                # At cap or corrupt — block
                job["generation_status"] = "blocked"
                job["generation_lifecycle"] = "blocked"
                if mirror_status:
                    job["status"] = "blocked"
                if _is_corrupt_counter(job.get("retry_count")):
                    job["generation_error"] = (
                        "retry_count corrupt hai ({!r}) — "
                        "manual intervention chahiye"
                    ).format(job.get("retry_count"))
                else:
                    job["generation_error"] = (
                        "bahut baar retry hua — ab block, "
                        "manual intervention chahiye"
                    )
        # WAITING_* auto-requeue BAND: quota/GPU pakka khula ho tab
        # explicit resume (status queued) par hi chalega — har nightly
        # uthakar quota jalana band.
        if job.get("generation_status") != "queued":
            continue
        if job.get("id") in seen_ids:
            continue
        if job.get("post_id") and job.get("post_id") in seen_post_ids:
            continue  # ek post ka dusra queued job = duplicate, band
        seen_ids.add(job.get("id"))
        if job.get("post_id"):
            seen_post_ids.add(job.get("post_id"))
        post = posts.get(job.get("post_id"))
        if post is not None:
            queued_post_ids.add(post.get("id"))
            for field in ("title", "script", "description", "caption",
                          "channel", "generation_kind", "lyrics", "lines",
                          "topic", "hook_line", "hook_id",
                          "thumbnail_title", "image_prompt", "reel_kind"):
                if not job.get(field) and post.get(field):
                    job[field] = post[field]
        out.append({"container": "generation_jobs", "item": job})
    for post in state.get("posts") or []:
        if not isinstance(post, dict):
            continue
        if post.get("generation_status") == "running":
            _handle_stale_running(post, mirror_status=False)
        # WAITING_* post bhi auto-requeue nahi hoga (upar wala niyam).
        if post.get("generation_status") != "queued":
            continue
        if post.get("id") in queued_post_ids or post.get("id") in seen_ids:
            continue                    # iska job pehle hi uth chuka hai
        seen_ids.add(post.get("id"))
        out.append({"container": "posts", "item": post})
    return out


# --- apply_job_result hardening (one-line change) ---
# Inside apply_job_result, replace:
#     item["retry_count"] = int(item.get("retry_count") or 0) + 1
# with:
#     item["retry_count"] = _safe_counter(item.get("retry_count")) + 1
#
# This prevents ValueError on malformed retry_count. If the value is
# corrupt, _safe_counter returns MAX_STALE_REQUEUE (3), so retry_count
# becomes 4 — above the cap, so the job will be blocked on the next
# find_queued_jobs pass.
```

---

## 3. Complete Unit Test File

```python
import unittest
import datetime
from supabase_sync import (
    _stale_running,
    _safe_counter,
    _is_corrupt_counter,
    _handle_stale_running,
    find_queued_jobs,
    apply_job_result,
    MAX_STALE_REQUEUE,
)


class TestStaleRunning(unittest.TestCase):
    """Uses real relative timestamps — no datetime mocking."""

    def _now(self):
        return datetime.datetime.now(datetime.timezone.utc)

    def _hours_ago(self, hours):
        return self._now() - datetime.timedelta(hours=hours)

    def _hours_ahead(self, hours):
        return self._now() + datetime.timedelta(hours=hours)

    def test_missing_started_at_is_stale(self):
        self.assertTrue(_stale_running({}))

    def test_unparseable_started_at_is_stale(self):
        self.assertTrue(_stale_running({"started_at": "garbage"}))

    def test_old_started_at_is_stale(self):
        item = {"started_at": self._hours_ago(4).isoformat()}
        self.assertTrue(_stale_running(item))

    def test_fresh_started_at_not_stale(self):
        item = {"started_at": self._hours_ago(1).isoformat()}
        self.assertFalse(_stale_running(item))

    def test_future_within_tolerance_not_stale(self):
        item = {"started_at": self._hours_ahead(0.5).isoformat()}
        self.assertFalse(_stale_running(item))

    def test_future_beyond_tolerance_is_stale(self):
        item = {"started_at": self._hours_ahead(2).isoformat()}
        self.assertTrue(_stale_running(item))


class TestSafeCounter(unittest.TestCase):
    """Fail-closed semantics: None=0, valid int>=0, everything else=cap."""

    def test_none_returns_zero(self):
        self.assertEqual(_safe_counter(None), 0)

    def test_missing_returns_zero(self):
        self.assertEqual(_safe_counter({}.get("x")), 0)

    def test_valid_int(self):
        self.assertEqual(_safe_counter(5), 5)
        self.assertEqual(_safe_counter(0), 0)

    def test_bool_is_corrupt(self):
        self.assertEqual(_safe_counter(True), MAX_STALE_REQUEUE)
        self.assertEqual(_safe_counter(False), MAX_STALE_REQUEUE)

    def test_negative_is_corrupt(self):
        self.assertEqual(_safe_counter(-5), MAX_STALE_REQUEUE)
        self.assertEqual(_safe_counter(-1), MAX_STALE_REQUEUE)

    def test_float_is_corrupt(self):
        self.assertEqual(_safe_counter(2.0), MAX_STALE_REQUEUE)
        self.assertEqual(_safe_counter(2.9), MAX_STALE_REQUEUE)
        self.assertEqual(_safe_counter(0.5), MAX_STALE_REQUEUE)

    def test_string_is_corrupt(self):
        self.assertEqual(_safe_counter("2"), MAX_STALE_REQUEUE)
        self.assertEqual(_safe_counter("abc"), MAX_STALE_REQUEUE)

    def test_list_dict_is_corrupt(self):
        self.assertEqual(_safe_counter([1, 2]), MAX_STALE_REQUEUE)
        self.assertEqual(_safe_counter({"a": 1}), MAX_STALE_REQUEUE)


class TestIsCorruptCounter(unittest.TestCase):
    def test_none_not_corrupt(self):
        self.assertFalse(_is_corrupt_counter(None))

    def test_valid_int_not_corrupt(self):
        self.assertFalse(_is_corrupt_counter(0))
        self.assertFalse(_is_corrupt_counter(5))

    def test_bool_corrupt(self):
        self.assertTrue(_is_corrupt_counter(True))
        self.assertTrue(_is_corrupt_counter(False))

    def test_negative_corrupt(self):
        self.assertTrue(_is_corrupt_counter(-1))

    def test_float_corrupt(self):
        self.assertTrue(_is_corrupt_counter(2.0))
        self.assertTrue(_is_corrupt_counter(2.9))

    def test_string_corrupt(self):
        self.assertTrue(_is_corrupt_counter("2"))
        self.assertTrue(_is_corrupt_counter("abc"))

    def test_list_dict_corrupt(self):
        self.assertTrue(_is_corrupt_counter([1]))
        self.assertTrue(_is_corrupt_counter({"a": 1}))


class TestHandleStaleRunning(unittest.TestCase):
    def _now(self):
        return datetime.datetime.now(datetime.timezone.utc)

    def _hours_ago(self, hours):
        return self._now() - datetime.timedelta(hours=hours)

    def test_fresh_running_untouched(self):
        item = {
            "started_at": self._hours_ago(1).isoformat(),
            "generation_status": "running",
        }
        result = _handle_stale_running(item)
        self.assertFalse(result)
        self.assertEqual(item["generation_status"], "running")

    def test_stale_running_requeues_and_increments(self):
        item = {
            "started_at": self._hours_ago(4).isoformat(),
            "generation_status": "running",
        }
        result = _handle_stale_running(item)
        self.assertTrue(result)
        self.assertEqual(item["generation_status"], "queued")
        self.assertEqual(item["crash_requeue_count"], 1)
        self.assertIn("crash/timeout", item["generation_error"])

    def test_stale_running_blocked_after_cap(self):
        item = {
            "started_at": self._hours_ago(4).isoformat(),
            "generation_status": "running",
            "crash_requeue_count": MAX_STALE_REQUEUE,
        }
        result = _handle_stale_running(item)
        self.assertFalse(result)
        self.assertEqual(item["generation_status"], "blocked")
        self.assertEqual(item["generation_lifecycle"], "blocked")
        self.assertIn("manual intervention", item["generation_error"])

    def test_malformed_counter_blocked_not_requeued(self):
        """Corrupt counters must NOT be treated as 0 — they block."""
        for bad in ["abc", "2", True, False, -5, 2.0, 2.9, [1], {"a": 1}]:
            item = {
                "started_at": self._hours_ago(4).isoformat(),
                "generation_status": "running",
                "crash_requeue_count": bad,
            }
            result = _handle_stale_running(item)
            self.assertFalse(result, f"should block for {bad!r}")
            self.assertEqual(item["generation_status"], "blocked")
            self.assertIn("corrupt", item["generation_error"].lower())

    def test_mirror_status_when_enabled(self):
        item = {
            "started_at": self._hours_ago(4).isoformat(),
            "generation_status": "running",
            "crash_requeue_count": MAX_STALE_REQUEUE,
        }
        _handle_stale_running(item, mirror_status=True)
        self.assertEqual(item["status"], "blocked")

    def test_no_mirror_status_when_disabled(self):
        item = {
            "started_at": self._hours_ago(4).isoformat(),
            "generation_status": "running",
            "crash_requeue_count": MAX_STALE_REQUEUE,
        }
        _handle_stale_running(item, mirror_status=False)
        self.assertNotIn("status", item)


class TestFindQueuedJobs(unittest.TestCase):
    def _now(self):
        return datetime.datetime.now(datetime.timezone.utc)

    def _hours_ago(self, hours):
        return self._now() - datetime.timedelta(hours=hours)

    def _make_state(self, jobs=None, posts=None):
        return {
            "generation_jobs": jobs or [],
            "posts": posts or [],
        }

    def test_normal_queued_job_returned(self):
        state = self._make_state(jobs=[{"id": "j1", "generation_status": "queued"}])
        out = find_queued_jobs(state)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["item"]["id"], "j1")

    def test_fresh_running_not_requeued(self):
        state = self._make_state(jobs=[{
            "id": "j1",
            "generation_status": "running",
            "started_at": self._hours_ago(1).isoformat(),
        }])
        out = find_queued_jobs(state)
        self.assertEqual(out, [])
        self.assertEqual(state["generation_jobs"][0]["generation_status"], "running")

    def test_stale_running_requeued_with_counter(self):
        state = self._make_state(jobs=[{
            "id": "j1",
            "generation_status": "running",
            "started_at": self._hours_ago(4).isoformat(),
        }])
        out = find_queued_jobs(state)
        self.assertEqual(len(out), 1)
        job = state["generation_jobs"][0]
        self.assertEqual(job["generation_status"], "queued")
        self.assertEqual(job["crash_requeue_count"], 1)

    def test_crash_loop_sequence_1_2_3_queued_then_blocked(self):
        """Prove: 1st, 2nd, 3rd stale occurrences requeue; 4th blocks."""
        # 1st stale occurrence
        state = self._make_state(jobs=[{
            "id": "j1",
            "generation_status": "running",
            "started_at": self._hours_ago(4).isoformat(),
        }])
        out = find_queued_jobs(state)
        self.assertEqual(len(out), 1)
        job = state["generation_jobs"][0]
        self.assertEqual(job["generation_status"], "queued")
        self.assertEqual(job["crash_requeue_count"], 1)

        # Simulate job runs again and crashes: 2nd stale occurrence
        job["generation_status"] = "running"
        job["started_at"] = self._hours_ago(4).isoformat()
        out = find_queued_jobs(state)
        self.assertEqual(len(out), 1)
        self.assertEqual(job["generation_status"], "queued")
        self.assertEqual(job["crash_requeue_count"], 2)

        # 3rd stale occurrence
        job["generation_status"] = "running"
        job["started_at"] = self._hours_ago(4).isoformat()
        out = find_queued_jobs(state)
        self.assertEqual(len(out), 1)
        self.assertEqual(job["generation_status"], "queued")
        self.assertEqual(job["crash_requeue_count"], 3)

        # 4th stale occurrence → blocked
        job["generation_status"] = "running"
        job["started_at"] = self._hours_ago(4).isoformat()
        out = find_queued_jobs(state)
        self.assertEqual(out, [])
        self.assertEqual(job["generation_status"], "blocked")
        self.assertIn("manual intervention", job["generation_error"])

    def test_corrupt_crash_counter_blocked(self):
        state = self._make_state(jobs=[{
            "id": "j1",
            "generation_status": "running",
            "started_at": self._hours_ago(4).isoformat(),
            "crash_requeue_count": "abc",
        }])
        out = find_queued_jobs(state)
        self.assertEqual(out, [])
        job = state["generation_jobs"][0]
        self.assertEqual(job["generation_status"], "blocked")
        self.assertIn("corrupt", job["generation_error"].lower())

    def test_blocked_job_not_returned(self):
        state = self._make_state(jobs=[{
            "id": "j1",
            "generation_status": "blocked",
        }])
        out = find_queued_jobs(state)
        self.assertEqual(out, [])

    def test_missing_started_at_capped(self):
        state = self._make_state(jobs=[{
            "id": "j1",
            "generation_status": "running",
        }])
        out = find_queued_jobs(state)
        self.assertEqual(len(out), 1)
        job = state["generation_jobs"][0]
        self.assertEqual(job["crash_requeue_count"], 1)

    def test_future_far_is_stale_and_capped(self):
        future = self._now() + datetime.timedelta(hours=24)
        state = self._make_state(jobs=[{
            "id": "j1",
            "generation_status": "running",
            "started_at": future.isoformat(),
        }])
        out = find_queued_jobs(state)
        self.assertEqual(len(out), 1)
        job = state["generation_jobs"][0]
        self.assertEqual(job["crash_requeue_count"], 1)

    def test_future_near_not_stale(self):
        future = self._now() + datetime.timedelta(minutes=30)
        state = self._make_state(jobs=[{
            "id": "j1",
            "generation_status": "running",
            "started_at": future.isoformat(),
        }])
        out = find_queued_jobs(state)
        self.assertEqual(out, [])
        self.assertEqual(state["generation_jobs"][0]["generation_status"], "running")

    def test_rendered_malformed_retry_count_blocked_not_requeued(self):
        """Corrupt retry_count → blocked, NOT requeued with fresh retries."""
        for bad in ["abc", "2", True, False, -5, 2.0, 2.9, [1], {"a": 1}]:
            state = self._make_state(jobs=[{
                "id": "j1",
                "generation_status": "rendered",
                "retry_count": bad,
            }])
            out = find_queued_jobs(state)
            self.assertEqual(out, [], f"should block for {bad!r}")
            job = state["generation_jobs"][0]
            self.assertEqual(job["generation_status"], "blocked")
            self.assertIn("corrupt", job["generation_error"].lower())

    def test_rendered_cap_preserved(self):
        state = self._make_state(jobs=[{
            "id": "j1",
            "generation_status": "rendered",
            "retry_count": 3,
        }])
        out = find_queued_jobs(state)
        self.assertEqual(out, [])
        self.assertEqual(state["generation_jobs"][0]["generation_status"], "blocked")

    def test_rendered_valid_retry_requeued(self):
        state = self._make_state(jobs=[{
            "id": "j1",
            "generation_status": "rendered",
            "retry_count": 2,
        }])
        out = find_queued_jobs(state)
        self.assertEqual(len(out), 1)
        self.assertEqual(state["generation_jobs"][0]["generation_status"], "queued")

    def test_post_side_stale_requeue_capped(self):
        state = self._make_state(posts=[{
            "id": "p1",
            "generation_status": "running",
            "started_at": self._hours_ago(4).isoformat(),
        }])
        out = find_queued_jobs(state)
        self.assertEqual(len(out), 1)
        post = state["posts"][0]
        self.assertEqual(post["generation_status"], "queued")
        self.assertEqual(post["crash_requeue_count"], 1)

    def test_post_side_blocked_after_cap(self):
        state = self._make_state(posts=[{
            "id": "p1",
            "generation_status": "running",
            "started_at": self._hours_ago(4).isoformat(),
            "crash_requeue_count": 3,
        }])
        out = find_queued_jobs(state)
        self.assertEqual(out, [])
        self.assertEqual(state["posts"][0]["generation_status"], "blocked")

    def test_post_side_no_status_mirror(self):
        """Posts must never get a status field invented by find_queued_jobs."""
        state = self._make_state(posts=[{
            "id": "p1",
            "generation_status": "running",
            "started_at": self._hours_ago(4).isoformat(),
            "crash_requeue_count": 3,
        }])
        find_queued_jobs(state, mirror_status=True)
        self.assertNotIn("status", state["posts"][0])

    def test_real_waiting_statuses_not_requeued(self):
        for status in [
            "WAITING_FOR_FREE_GPU",
            "WAITING_FOR_FREE_QUOTA",
            "WAITING_FOR_LYRICS",
            "WAITING_FOR_VOCAL_REVIEW",
        ]:
            state = self._make_state(jobs=[{
                "id": "j1",
                "generation_status": status,
            }])
            out = find_queued_jobs(state)
            self.assertEqual(out, [], f"{status} should not be requeued")

    def test_queued_dedupe_unchanged(self):
        state = self._make_state(
            jobs=[{"id": "j1", "generation_status": "queued", "post_id": "p1"}],
            posts=[{"id": "p1", "generation_status": "queued"}]
        )
        out = find_queued_jobs(state)
        self.assertEqual(len(out), 1)

    def test_mirror_status_on_job(self):
        state = self._make_state(jobs=[{
            "id": "j1",
            "generation_status": "running",
            "started_at": self._hours_ago(4).isoformat(),
            "crash_requeue_count": 3,
        }])
        find_queued_jobs(state, mirror_status=True)
        job = state["generation_jobs"][0]
        self.assertEqual(job["status"], "blocked")

    def test_no_mirror_status_when_disabled(self):
        state = self._make_state(jobs=[{
            "id": "j1",
            "generation_status": "running",
            "started_at": self._hours_ago(4).isoformat(),
            "crash_requeue_count": 3,
        }])
        find_queued_jobs(state, mirror_status=False)
        job = state["generation_jobs"][0]
        self.assertNotIn("status", job)


class TestApplyJobResult(unittest.TestCase):
    """Test note: apply_job_result must use _safe_counter for retry_count
    increment — unguarded int(item.get("retry_count") or 0)+1 crashes on
    malformed values. The one-line hardening is:
        item["retry_count"] = _safe_counter(item.get("retry_count")) + 1
    """

    def test_rendered_retry_count_hardened(self):
        """apply_job_result must not crash on malformed retry_count."""
        for bad in ["abc", "2", True, False, -5, 2.0, 2.9, [1], {"a": 1}]:
            item = {
                "id": "j1",
                "generation_status": "rendered",
                "retry_count": bad,
            }
            # Should not raise
            apply_job_result(item, {"status": "success"})
            # retry_count should be a valid int (safe_counter(bad) + 1)
            self.assertIsInstance(item["retry_count"], int)
            self.assertGreaterEqual(item["retry_count"], 0)

    def test_rendered_valid_retry_increments(self):
        item = {
            "id": "j1",
            "generation_status": "rendered",
            "retry_count": 2,
        }
        apply_job_result(item, {"status": "success"})
        self.assertEqual(item["retry_count"], 3)

    def test_rendered_none_retry_starts_at_one(self):
        item = {
            "id": "j1",
            "generation_status": "rendered",
            "retry_count": None,
        }
        apply_job_result(item, {"status": "success"})
        self.assertEqual(item["retry_count"], 1)


if __name__ == "__main__":
    unittest.main()
```

---

## 4. Apply Steps and Risks

### Apply Steps
1. **Backup** the current `supabase_sync.py` file.
2. **Replace** the existing `_stale_running` and `find_queued_jobs` functions with the new code above. Add the `MAX_STALE_REQUEUE` constant and the `_safe_counter`, `_is_corrupt_counter`, and `_handle_stale_running` helpers.
3. **Apply the one-line hardening** in `apply_job_result`: replace `int(item.get("retry_count") or 0) + 1` with `_safe_counter(item.get("retry_count")) + 1`.
4. **Run the test suite** to verify all cases pass.
5. **Deploy** the updated module to the pipeline environment.
6. **Monitor** the nightly runs for any unexpected behavior, especially around blocked jobs and error messages.

### Risks
- **Behavior change for future timestamps**: Jobs with `started_at` more than 1 hour in the future will now be treated as stale and requeued. This is intentional to prevent stuck jobs, but could affect systems with legitimate clock skew. The 1‑hour tolerance should be sufficient for normal operations.
- **Blocked jobs require manual intervention**: Once a job hits the cap of 3 stale requeues (or has a corrupt counter), it becomes `blocked`. This is a deliberate safety mechanism, but operations teams must be prepared to manually unblock or reset such jobs.
- **Counter persistence**: The new `crash_requeue_count` field is stored in the state dict. If the state is reset or recreated, the counter resets, potentially allowing more retries. This is acceptable as state resets are rare and usually manual.
- **Rendered retry count hardening**: Corrupt `retry_count` values now cause the job to be blocked (not requeued with fresh retries). This is fail-closed and intentional.
- **No changes to WAITING_* auto-requeue**: As required, these remain disabled. Ensure no other code accidentally re-enables them.
- **`mirror_status` parameter**: Defaults to `True` for `find_queued_jobs`, which mirrors `generation_status` to `status` for `generation_jobs` items. Posts never get `status` invented. Callers that relied on no mirroring should pass `mirror_status=False`.

The patch is self-contained and does not alter any other module behavior. It introduces no network calls, secrets, or lock changes.