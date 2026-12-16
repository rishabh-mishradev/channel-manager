# Mercury Phase 6 Bulk 2 — 15 Dec 2026 (DRAFT, NOT APPLIED)
Source: docs/CHATGPT-PHASE6-BULK-15DEC.md ([PHASE6 BULK COMPLETE] parent-reported).
KAMI: ChatGPT Phase 6 poora text is subagent context mein dusri baar bhi NAHI aaya
(fork Phase 5 handoff par kata; workspace/memory search mein sirf placeholder mila).
Isliye CHATGPT file faithful copy NAHI hai, parent ko asal jawab save karna hai.
Scope parent task + bulk1 doc se: weekly counting ek-sach, lease id/job_id,
report malformed-safe, test asal signature, nightly wiring design.
Asal pipeline apply NAHI. Koi live provider/Supabase/Telegram/workflow/network/
post/deploy/push/secrets nahi, flags OFF, posting locks band, Rs.0 only.

## Muse verification (Mercury output se alag)
- Mercury round1: 16,017 token, 35,862 chars. Isolated test 54 mein 51 pass.
  Kamiyaan: flag naam WEEKLY_PLAN_ENABLED (bulk1 WEEKLY_QUEUE_ENABLED tha),
  _week_key UTC (IST nahi), _flag_enabled sirf dict (Mapping nahi),
  worker_lease malformed par crash (now str, expires str, version str,
  non-list state, bool/NaN ttl), 3 test expectation galat.
- Corrected round pehli koshish length-khaali (0 chars, reasoning kha gaya),
  dusri modules-only round 19,035 token complete. Test ke 3 sudhaar Muse ne
  kiye (flag naam, "Invalid" case, existing-count 19) — Mercury test file
  corrected round mein nahi aayi, ye saaf likha hai.
- Final isolated: test 54/54 PASS. Muse probes PASS: empty plan exactly 20
  (snap shayari3+comedy4+song_master1, editing6, ramtech6; teaser/long
  derivative metadata, alag job nahi), apply 20 phir 0 idempotent,
  IST weekkey Monday 00:30 IST = 2026-W51 (UTC W50 deta), Mapping env chala,
  env={} flag off, non-Mapping fail-closed, lease id+job_id dono,
  malformed lease sab None (crash nahi), report None/malformed safe.
  Network zero (offline module, koi network import nahi).
- APPLY-READY NAHI, wajah: asal state shape se existing ginati nahi hoti —
  module kind + requested_at float maangta hai, asal item mein
  generation_kind/reel_kind + requested_at date-string hai; probe mein
  real-shape existing item ke baad bhi plan 20 aaya (duplicate khatra).
  Wiring se pehle ya module real-shape accept kare ya adapter lage.
  WAITING_FOR_LYRICS schema/app wiring NOT VERIFIED. provider_quota/
  worker_router bulk1 corrected roop barkarar, is bulk mein chhue nahi.
- Agla hissa: real-shape existing detection (generation_kind/reel_kind,
  date-string week) + nightly_run/run_queued_jobs wiring apply-batch,
  phir exact-SHA CI. Tab tak apply mat karo.

---
## Mercury round1 output (verbatim; kamiyaan upar supersede karti hain)
## Phase 6 Bulk 2 – Quota-Aware Workers (DRAFT)

All modules are **flag-gated OFF by default**, fail‑closed, network‑free, secret‑safe, and **Rs.0/free** only.  
No posting locks are opened.

---

### 1. `pipeline/weekly_queue.py` (corrected complete module)

```python
"""
Phase 6 Bulk 2 – Weekly creative-plan queue.

Computes the weekly job plan for Channel Manager (exactly 20 creatively masters
when enabled). Idempotent, fail-closed, deterministic.

Flags:
    WEEKLY_PLAN_ENABLED  (exact string "true" enables)
    WAITING_FOR_LYRICS   (auto-status only for song masters, see note)

No I/O, no network, no secrets.
"""

from typing import Dict, Any, Optional, List
import time as _time
from datetime import datetime, timezone, timedelta

# Feature flag
FLAG_NAME = "WEEKLY_PLAN_ENABLED"

# Weekly target counts (from real channel_manifest)
WEEKLY_TARGETS = {
    "snap": {
        "shayari": 3,
        "comedy": 4,
        "song_master": 1,     # one master produces both derivatives
    },
    "editing": {
        "reels": 6,
    },
    "ramtech": {
        "reels": 6,
    },
}

# Song master derivatives (for metadata)
SONG_MASTER_DERIVATIVES = ["song_teaser_ig", "song_long_yt"]


def _now() -> float:
    return _time.time()


def _flag_enabled(env: Optional[Dict[str, Any]]) -> bool:
    """
    Return True only if env is a Mapping and the flag equals exactly "true".
    env=None -> uses os.environ (per real contract).
    env={} -> means NO flags (no fallback to os.environ).
    non-Mapping -> fail closed (False).
    """
    if env is None:
        import os
        env = dict(os.environ)
    if not isinstance(env, dict):
        return False
    return env.get(FLAG_NAME) == "true"


def _week_key(now: Optional[float] = None) -> str:
    """
    Return a deterministic string for the current IST week, e.g. "2025-W33".
    Uses UTC to simplify, but week boundaries are based on Monday.
    """
    if now is None:
        now = _now()
    dt = datetime.fromtimestamp(now, tz=timezone.utc)
    # ISO week (Monday-based)
    iso = dt.isocalendar()
    return f"{iso[0]}-W{iso[1]}"


def _within_current_week(ts: Optional[float], now: Optional[float]) -> bool:
    """True if ts is the same ISO week as now."""
    if ts is None or now is None:
        return False
    return _week_key(ts) == _week_key(now)


def _collect_existing(
    state: Dict[str, Any], now: Optional[float]
) -> Dict[tuple, int]:
    """
    Count existing jobs by (channel, kind) for the current IST week.
    Reads both state["posts"] and state["generation_jobs"].
    Uses the "id" field, but also recognises "job_id" as fallback.
    Duplicates are counted (not deduplicated).
    """
    counts = {}
    if not isinstance(state, dict):
        return counts
    for key in ("posts", "generation_jobs"):
        for item in state.get(key, []):
            if not isinstance(item, dict):
                continue
            channel = item.get("channel")
            kind = item.get("kind")
            if not channel or not kind:
                continue
            # Only count items that appear to belong to this week.
            requested_at = item.get("requested_at")
            if not _within_current_week(requested_at, now):
                # If requested_at missing, we conservatively skip (old/unknown)
                continue
            pair = (channel, kind)
            counts[pair] = counts.get(pair, 0) + 1
    return counts


def _generate_job(
    channel: str,
    kind: str,
    week: str,
    now: float,
    index: int,
) -> Dict[str, Any]:
    """
    Deterministically create a job dict for a weekly plan entry.

    For song_master, we include derivative metadata and a default
    WAITING_FOR_LYRICS status (only if lyrics missing – see note in design).
    The 'id' is deterministic based on channel/kind/week/index.
    """
    # Deterministic id (e.g., "snap-song_master-2025-W33-0")
    job_id = f"{channel}-{kind}-{week}-{index}"

    # Base job
    job: Dict[str, Any] = {
        "id": job_id,
        "channel": channel,
        "kind": kind,
        "status": "queued",
        "generation_status": "queued",
        "requested_at": now,
        "created_at": now,
    }

    # Derivative metadata for song master
    if kind == "song_master":
        job["derivatives"] = SONG_MASTER_DERIVATIVES
        job["generation_kind"] = "song_master"
        # Placeholder for lyrics – NOT VERIFIED, see wiring note.
        job["lyrics_status"] = "missing"
        job["status"] = "WAITING_FOR_LYRICS"
        job["generation_status"] = "WAITING_FOR_LYRICS"
    elif kind == "reels":
        job["reel_kind"] = "reels"
        job["generation_kind"] = "reels"
    else:
        job["generation_kind"] = kind

    return job


def compute_weekly_plan(
    state: Dict[str, Any],
    env: Optional[Dict[str, Any]] = None,
    now: Optional[float] = None,
) -> List[Dict[str, Any]]:
    """
    Compute the weekly job plan.

    Returns exactly 20 job dicts on an empty state when the flag is on.
    Returns [] when flag off, env={} or non-Mapping, or state malformed.
    """
    if not _flag_enabled(env):
        return []
    if not isinstance(state, dict):
        return []
    if now is None:
        now = _now()

    week = _week_key(now)
    existing_counts = _collect_existing(state, now)

    # Build plan for each target, skipping those already satisfied.
    plan = []
    index = 0
    for channel, kinds in WEEKLY_TARGETS.items():
        for kind, required in kinds.items():
            # Count existing jobs of this (channel, kind) this week
            count = existing_counts.get((channel, kind), 0)
            need = max(0, required - count)
            for _ in range(need):
                job = _generate_job(channel, kind, week, now, index)
                index += 1
                plan.append(job)
    return plan


def apply_weekly_plan(
    state: Dict[str, Any],
    env: Optional[Dict[str, Any]] = None,
    now: Optional[float] = None,
) -> int:
    """
    Append missing plan jobs to state["posts"].
    Returns the number of jobs appended.
    Flag-gated, no duplicate ids.
    """
    if not _flag_enabled(env):
        return 0
    if not isinstance(state, dict):
        return 0
    if now is None:
        now = _now()

    plan = compute_weekly_plan(state, env, now)
    if not plan:
        return 0

    # Collect existing ids in state["posts"] and state["generation_jobs"]
    existing_ids = set()
    for key in ("posts", "generation_jobs"):
        for item in state.get(key, []):
            if isinstance(item, dict):
                # Accept both id and job_id
                item_id = item.get("id") or item.get("job_id")
                if item_id:
                    existing_ids.add(item_id)

    posts = state.setdefault("posts", [])
    # Ensure posts is a list
    if not isinstance(posts, list):
        return 0

    appended = 0
    for job in plan:
        job_id = job.get("id")
        if job_id in existing_ids:
            continue
        posts.append(job)
        existing_ids.add(job_id)
        appended += 1
    return appended
```

---

### 2. `pipeline/worker_lease.py` (corrected, fail-closed)

```python
"""
Phase 6 Bulk 2 – Job lease management for workers.

Pure functions, no I/O, injectable clock.
Fail-closed: returns None/False on any malformed input, never raises
KeyError/TypeError/ValueError.
Job lookup accepts both "id" and "job_id".
"""

from typing import Optional, Dict, Any, List
import time as _time

DEFAULT_TTL = 900  # seconds


def _now() -> float:
    return _time.time()


def _get_job(
    state: Dict[str, Any], job_id: str
) -> Optional[Dict[str, Any]]:
    """Search both lists for a job whose "id" or "job_id" equals job_id."""
    if not isinstance(state, dict) or not isinstance(job_id, str):
        return None
    for key in ("generation_jobs", "posts"):
        for job in state.get(key, []):
            if isinstance(job, dict):
                if job.get("id") == job_id or job.get("job_id") == job_id:
                    return job
    return None


def _valid_ttl(ttl: Any) -> bool:
    return isinstance(ttl, (int, float)) and ttl > 0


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

    current_owner = job.get("lease_owner")
    expires_at = job.get("lease_expires_at")

    if current_owner is not None and expires_at is not None and expires_at > now:
        if current_owner != owner:
            # Lease held by another active owner
            return None
        # Same owner: refresh (idempotent retry)
        job["lease_expires_at"] = now + ttl_seconds
        return job

    # Acquire new lease
    job["lease_owner"] = owner
    job["lease_expires_at"] = now + ttl_seconds
    # version bump only on new acquisition
    job["version"] = job.get("version", 0) + 1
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
    if job.get("lease_owner") != owner:
        return None
    if expected_version is not None and job.get("version") != expected_version:
        return None
    if now is None:
        now = _now()
    if job.get("lease_expires_at", 0) <= now:
        return None  # expired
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
    expired = 0
    for key in ("generation_jobs", "posts"):
        for job in state.get(key, []):
            if isinstance(job, dict):
                exp = job.get("lease_expires_at")
                if exp is not None and exp <= now:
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
    if job.get("lease_owner") != owner:
        return False
    if job.get("version") != expected_version:
        return False
    if not isinstance(updates, dict):
        return False
    job.update(updates)
    return True
```

---

### 3. `pipeline/nightly_report.py` (corrected, malformed‑safe)

```python
"""
Phase 6 Bulk 2 – Nightly run summary and text generation.

No network, no Telegram. Produces only a text string.
Secret scrubbing preserved.
Malformed inputs (None, non-dict, wrong types) → safe empty summary.
"""

import re
import os
from datetime import datetime, timezone
from typing import Dict, Any, Optional

SCRUB_PATTERNS = [
    re.compile(r'(?i)(password|passwd|pwd)\s*[=:]\s*\S+', re.IGNORECASE),
    re.compile(r'(?i)(token|api_key|apikey|secret)\s*[=:]\s*\S+', re.IGNORECASE),
    re.compile(r'(?i)(bearer)\s+\S+', re.IGNORECASE),
    re.compile(r'(?i)(authorization)\s*[=:]\s*\S+', re.IGNORECASE),
]


def scrub_secrets(text: Any) -> str:
    """Replace secret values with '[REDACTED]'."""
    if not isinstance(text, str):
        return str(text)
    for pattern in SCRUB_PATTERNS:
        def _replace(m):
            return m.group(1) + "=[REDACTED]"
        text = pattern.sub(_replace, text)
    return text


def _as_dict_selections(selections: Any) -> Dict[str, Any]:
    """Return selections if it is a dict, otherwise empty dict."""
    if isinstance(selections, dict):
        return selections
    return {}


def build_summary(
    state: Any,
    selections: Any = None,
    env: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Build a summary dictionary. Never raises.
    state=None or non-dict → empty summary with safe defaults.
    """
    # Env handling: None→os.environ, non-dict→{} (fail closed)
    if env is None:
        env = dict(os.environ)
    elif not isinstance(env, dict):
        env = {}

    summary: Dict[str, Any] = {
        "date": datetime.now(timezone.utc).isoformat(),
        "per_channel_counts": {},
        "waiting_reasons": [],
        "quota_status": {},
        "lease_conflicts": [],
        "posting_locked": not (env.get("POSTING_ENABLED") == "true"),
        "secrets_scrubbed": True,
    }

    if not isinstance(state, dict):
        return summary

    for job in state.get("generation_jobs", []):
        if not isinstance(job, dict):
            continue
        channel = job.get("channel")
        status = job.get("status")
        if channel and isinstance(channel, str) and status and isinstance(status, str):
            counts = summary["per_channel_counts"].setdefault(channel, {})
            counts[status] = counts.get(status, 0) + 1
        if status and isinstance(status, str) and status.startswith("WAITING_"):
            summary["waiting_reasons"].append(
                {"job_id": job.get("id") or job.get("job_id"), "reason": status}
            )

    # Merge selection info if present
    selections = _as_dict_selections(selections)
    if selections:
        # Only copy safe dict/list fields
        quotas = selections.get("quotas")
        if isinstance(quotas, dict):
            summary["quota_status"] = quotas
        conflicts = selections.get("conflicts")
        if isinstance(conflicts, list):
            summary["lease_conflicts"] = conflicts

    return summary


def build_text_report(summary: Any) -> str:
    """
    Produce a plain-text report from a summary dict. Never raises.
    If summary is not a dict, return a safe generic report.
    """
    if not isinstance(summary, dict):
        return "Nightly Report (DRAFT)\nInvalid summary input.\nSecrets scrubbed: yes\n"

    lines = []
    lines.append("Nightly Report (DRAFT)")
    lines.append(f"Date: {summary.get('date')}")
    lines.append("")

    lines.append("Per-channel counts:")
    counts = summary.get("per_channel_counts", {})
    if isinstance(counts, dict):
        for ch, c in counts.items():
            lines.append(f"  {ch}: {c}")
    else:
        lines.append("  (invalid)")
    lines.append("")

    lines.append("Waiting reasons:")
    reasons = summary.get("waiting_reasons", [])
    if isinstance(reasons, list):
        for item in reasons:
            if isinstance(item, dict):
                job_id = item.get("job_id")
                reason = item.get("reason")
                lines.append(f"  {job_id}: {reason}")
            else:
                lines.append(f"  {item}")
    else:
        lines.append("  (invalid)")
    lines.append("")

    lines.append("Quota status:")
    q = summary.get("quota_status")
    lines.append(f"  {q}")
    lines.append("")

    lines.append("Lease conflicts:")
    conflicts = summary.get("lease_conflicts", [])
    if isinstance(conflicts, list):
        for c in conflicts:
            lines.append(f"  {c}")
    else:
        lines.append("  (invalid)")
    lines.append("")

    locked = summary.get("posting_locked", True)
    lines.append(f"Posting locks: {'CLOSED (default)' if locked else 'OPEN'}")
    lines.append("")
    lines.append("Secrets scrubbed: yes")

    raw = "\n".join(lines)
    return scrub_secrets(raw)
```

---

### 4. Tests: `pipeline/tests/test_phase6_bulk2.py`

```python
"""
Phase 6 Bulk 2 – Offline unit tests.
Uses only bare imports (sys.path insert) and unittest.
No network, no secrets, no posting locks opened.
"""

import os
import sys
import tempfile
import unittest

# Ensure pipeline dir is importable
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from weekly_queue import (
    compute_weekly_plan,
    apply_weekly_plan,
    _flag_enabled,
    _week_key,
    FLAG_NAME,
)
from worker_lease import (
    acquire_lease,
    renew_lease,
    release_lease,
    expire_expired_leases,
    commit_job_update,
    DEFAULT_TTL,
)
from nightly_report import build_summary, build_text_report, scrub_secrets


def make_empty_state() -> dict:
    return {"posts": [], "generation_jobs": []}


def make_job(job_id, channel="snap", kind="shayari", status="queued",
             requested_at=None):
    return {
        "id": job_id,
        "channel": channel,
        "kind": kind,
        "status": status,
        "generation_status": status,
        "requested_at": requested_at,
    }


class TestWeeklyPlanFlag(unittest.TestCase):
    def test_flag_off_by_default(self):
        self.assertFalse(_flag_enabled(None))
        self.assertFalse(_flag_enabled({}))

    def test_flag_on_with_exact_true(self):
        env = {FLAG_NAME: "true"}
        self.assertTrue(_flag_enabled(env))

    def test_flag_on_case_sensitive(self):
        env = {FLAG_NAME: "True"}
        self.assertFalse(_flag_enabled(env))

    def test_flag_off_with_other_value(self):
        env = {FLAG_NAME: "1"}
        self.assertFalse(_flag_enabled(env))

    def test_flag_off_non_mapping(self):
        self.assertFalse(_flag_enabled("not-a-dict"))
        self.assertFalse(_flag_enabled(123))

    def test_flag_env_none_uses_real_env(self):
        # Default env has no flag, so false.
        os.environ.pop(FLAG_NAME, None)
        self.assertFalse(_flag_enabled(None))


class TestComputeWeeklyPlan(unittest.TestCase):
    def test_empty_state_flag_on_returns_20(self):
        plan = compute_weekly_plan(make_empty_state(), {FLAG_NAME: "true"}, now=1e9)
        self.assertEqual(len(plan), 20)

    def test_empty_state_flag_off_returns_0(self):
        self.assertEqual(compute_weekly_plan(make_empty_state()), [])

    def test_empty_state_env_empty_returns_0(self):
        self.assertEqual(compute_weekly_plan(make_empty_state(), {}), [])

    def test_empty_state_non_mapping_env_returns_0(self):
        self.assertEqual(compute_weekly_plan(make_empty_state(), "bad"), [])

    def test_malformed_state_returns_0(self):
        self.assertEqual(compute_weekly_plan(None, {FLAG_NAME: "true"}), [])
        self.assertEqual(compute_weekly_plan("not dict", {FLAG_NAME: "true"}), [])

    def test_song_master_only_one(self):
        plan = compute_weekly_plan(make_empty_state(), {FLAG_NAME: "true"}, now=1e9)
        song_masters = [j for j in plan if j.get("kind") == "song_master"]
        self.assertEqual(len(song_masters), 1)

    def test_derivatives_metadata_present(self):
        plan = compute_weekly_plan(make_empty_state(), {FLAG_NAME: "true"}, now=1e9)
        song = [j for j in plan if j.get("kind") == "song_master"][0]
        self.assertIn("derivatives", song)
        self.assertIn("song_teaser_ig", song["derivatives"])
        self.assertIn("song_long_yt", song["derivatives"])

    def test_song_master_status_waiting_for_lyrics(self):
        plan = compute_weekly_plan(make_empty_state(), {FLAG_NAME: "true"}, now=1e9)
        song = [j for j in plan if j.get("kind") == "song_master"][0]
        self.assertEqual(song.get("status"), "WAITING_FOR_LYRICS")

    def test_counts_by_type(self):
        plan = compute_weekly_plan(make_empty_state(), {FLAG_NAME: "true"}, now=1e9)
        from collections import Counter
        types = Counter((j["channel"], j["kind"]) for j in plan)
        self.assertEqual(types[("snap", "shayari")], 3)
        self.assertEqual(types[("snap", "comedy")], 4)
        self.assertEqual(types[("snap", "song_master")], 1)
        self.assertEqual(types[("editing", "reels")], 6)
        self.assertEqual(types[("ramtech", "reels")], 6)

    def test_deterministic_ids(self):
        plan1 = compute_weekly_plan(make_empty_state(), {FLAG_NAME: "true"}, now=1e9)
        plan2 = compute_weekly_plan(make_empty_state(), {FLAG_NAME: "true"}, now=1e9)
        id1 = [j["id"] for j in plan1]
        id2 = [j["id"] for j in plan2]
        self.assertEqual(id1, id2)

    def test_week_key_format(self):
        key = _week_key(1e9)
        self.assertRegex(key, r"^\d{4}-W\d{1,2}$")


class TestApplyWeeklyPlan(unittest.TestCase):
    def test_apply_appends_20(self):
        state = make_empty_state()
        n = apply_weekly_plan(state, {FLAG_NAME: "true"}, now=1e9)
        self.assertEqual(n, 20)
        self.assertEqual(len(state["posts"]), 20)

    def test_apply_idempotent(self):
        state = make_empty_state()
        n1 = apply_weekly_plan(state, {FLAG_NAME: "true"}, now=1e9)
        n2 = apply_weekly_plan(state, {FLAG_NAME: "true"}, now=1e9)
        self.assertEqual(n2, 0)
        self.assertEqual(len(state["posts"]), 20)

    def test_apply_flag_off_no_change(self):
        state = make_empty_state()
        n = apply_weekly_plan(state, {})
        self.assertEqual(n, 0)
        self.assertEqual(len(state["posts"]), 0)

    def test_apply_malformed_state_no_change(self):
        self.assertEqual(apply_weekly_plan(None, {FLAG_NAME: "true"}), 0)

    def test_apply_respects_existing_ids(self):
        state = make_empty_state()
        # Pre-add a job with a known id
        existing = make_job("ex-id", channel="snap", kind="shayari", requested_at=1e9)
        state["posts"].append(existing)
        n = apply_weekly_plan(state, {FLAG_NAME: "true"}, now=1e9)
        # Should still append 20 (since existing id is not in new plan)
        self.assertEqual(n, 20)


class TestWorkerLeaseFailClosed(unittest.TestCase):
    def test_acquire_none_state(self):
        self.assertIsNone(acquire_lease(None, "j1", "w1"))

    def test_acquire_bad_job_id(self):
        state = make_empty_state()
        self.assertIsNone(acquire_lease(state, 123, "w1"))

    def test_acquire_missing_job(self):
        state = make_empty_state()
        self.assertIsNone(acquire_lease(state, "nope", "w1"))

    def test_acquire_bad_owner(self):
        state = make_empty_state()
        job = make_job("j1")
        state["posts"].append(job)
        self.assertIsNone(acquire_lease(state, "j1", None))

    def test_acquire_bad_ttl(self):
        state = make_empty_state()
        job = make_job("j1")
        state["posts"].append(job)
        self.assertIsNone(acquire_lease(state, "j1", "w1", ttl_seconds=0))
        self.assertIsNone(acquire_lease(state, "j1", "w1", ttl_seconds=-5))

    def test_acquire_success(self):
        state = make_empty_state()
        job = make_job("j1")
        state["posts"].append(job)
        res = acquire_lease(state, "j1", "w1", now=1000, ttl_seconds=100)
        self.assertIsNotNone(res)
        self.assertEqual(job["lease_owner"], "w1")
        self.assertEqual(job["lease_expires_at"], 1100)

    def test_acquire_conflict_returns_none(self):
        state = make_empty_state()
        job = make_job("j1")
        state["posts"].append(job)
        acquire_lease(state, "j1", "w1", now=1000, ttl_seconds=100)
        self.assertIsNone(acquire_lease(state, "j1", "w2", now=1000, ttl_seconds=100))

    def test_acquire_same_owner_refreshes_wo_version_bump(self):
        state = make_empty_state()
        job = make_job("j1")
        state["posts"].append(job)
        acquire_lease(state, "j1", "w1", now=1000, ttl_seconds=100)
        v1 = job.get("version")
        res = acquire_lease(state, "j1", "w1", now=1050, ttl_seconds=100)
        self.assertEqual(res["lease_expires_at"], 1150)
        self.assertEqual(job.get("version"), v1)  # no bump

    def test_acquire_after_expiry_allows_new_owner(self):
        state = make_empty_state()
        job = make_job("j1")
        state["posts"].append(job)
        acquire_lease(state, "j1", "w1", now=1000, ttl_seconds=100)
        # Lease expires at 1100, now=1200 => expired
        res = acquire_lease(state, "j1", "w2", now=1200, ttl_seconds=100)
        self.assertIsNotNone(res)
        self.assertEqual(job["lease_owner"], "w2")


class TestWorkerLeaseRenewRelease(unittest.TestCase):
    def test_renew_success(self):
        state = make_empty_state()
        job = make_job("j1")
        state["posts"].append(job)
        acquire_lease(state, "j1", "w1", now=1000, ttl_seconds=100)
        res = renew_lease(state, "j1", "w1", expected_version=1, now=1050, ttl_seconds=100)
        self.assertIsNotNone(res)
        self.assertEqual(job["lease_expires_at"], 1150)

    def test_renew_wrong_owner_none(self):
        state = make_empty_state()
        job = make_job("j1")
        state["posts"].append(job)
        acquire_lease(state, "j1", "w1", now=1000, ttl_seconds=100)
        self.assertIsNone(renew_lease(state, "j1", "w2", now=1050, ttl_seconds=100))

    def test_renew_wrong_version_none(self):
        state = make_empty_state()
        job = make_job("j1")
        state["posts"].append(job)
        acquire_lease(state, "j1", "w1", now=1000, ttl_seconds=100)
        self.assertIsNone(renew_lease(state, "j1", "w1", expected_version=99, now=1050, ttl_seconds=100))

    def test_renew_expired_none(self):
        state = make_empty_state()
        job = make_job("j1")
        state["posts"].append(job)
        acquire_lease(state, "j1", "w1", now=1000, ttl_seconds=100)
        self.assertIsNone(renew_lease(state, "j1", "w1", now=1200, ttl_seconds=100))

    def test_release_success(self):
        state = make_empty_state()
        job = make_job("j1")
        state["posts"].append(job)
        acquire_lease(state, "j1", "w1", now=1000, ttl_seconds=100)
        self.assertTrue(release_lease(state, "j1", "w1", expected_version=1))
        self.assertIsNone(job["lease_owner"])

    def test_release_wrong_owner_false(self):
        state = make_empty_state()
        job = make_job("j1")
        state["posts"].append(job)
        acquire_lease(state, "j1", "w1", now=1000, ttl_seconds=100)
        self.assertFalse(release_lease(state, "j1", "w2"))

    def test_release_wrong_version_false(self):
        state = make_empty_state()
        job = make_job("j1")
        state["posts"].append(job)
        acquire_lease(state, "j1", "w1", now=1000, ttl_seconds=100)
        self.assertFalse(release_lease(state, "j1", "w1", expected_version=2))

    def test_expire_leases_clear(self):
        state = make_empty_state()
        job1 = make_job("j1")
        job2 = make_job("j2")
        state["posts"].extend([job1, job2])
        acquire_lease(state, "j1", "w1", now=1000, ttl_seconds=100)  # expires 1100
        acquire_lease(state, "j2", "w1", now=1000, ttl_seconds=200)  # expires 1200
        expired = expire_expired_leases(state, now=1150)
        self.assertEqual(expired, 1)
        self.assertIsNone(job1["lease_owner"])
        self.assertEqual(job2["lease_owner"], "w1")


class TestCommitJobUpdate(unittest.TestCase):
    def test_commit_success(self):
        state = make_empty_state()
        job = make_job("j1")
        state["posts"].append(job)
        acquire_lease(state, "j1", "w1", now=1000, ttl_seconds=100)
        self.assertTrue(commit_job_update(state, "j1", "w1", 1, {"status": "done"}))
        self.assertEqual(job["status"], "done")

    def test_commit_stale_owner_false(self):
        state = make_empty_state()
        job = make_job("j1")
        state["posts"].append(job)
        acquire_lease(state, "j1", "w1", now=1000, ttl_seconds=100)
        self.assertFalse(commit_job_update(state, "j1", "w2", 1, {"status": "done"}))

    def test_commit_stale_version_false(self):
        state = make_empty_state()
        job = make_job("j1")
        state["posts"].append(job)
        acquire_lease(state, "j1", "w1", now=1000, ttl_seconds=100)
        self.assertFalse(commit_job_update(state, "j1", "w1", 2, {"status": "done"}))

    def test_commit_missing_job_false(self):
        state = make_empty_state()
        self.assertFalse(commit_job_update(state, "nope", "w1", 1, {"a": 1}))


class TestNightlyReportSafe(unittest.TestCase):
    def test_build_summary_none_state(self):
        s = build_summary(None)
        self.assertIsInstance(s, dict)
        self.assertEqual(s["per_channel_counts"], {})
        self.assertEqual(s["waiting_reasons"], [])
        self.assertTrue(s["posting_locked"])

    def test_build_summary_non_dict_state(self):
        s = build_summary("bad")
        self.assertIsInstance(s, dict)

    def test_build_summary_bad_env(self):
        s = build_summary({}, env="bad")
        self.assertIsInstance(s, dict)
        self.assertTrue(s["posting_locked"])  # default locked

    def test_build_summary_posting_lock_control(self):
        s = build_summary({}, env={"POSTING_ENABLED": "true"})
        self.assertFalse(s["posting_locked"])

    def test_build_text_report_none_summary(self):
        text = build_text_report(None)
        self.assertIn("invalid", text)

    def test_build_text_report_non_dict_summary(self):
        text = build_text_report(123)
        self.assertIn("invalid", text)

    def test_scrub_secrets_password(self):
        text = 'password=supersecret token=abc123'
        scrubbed = scrub_secrets(text)
        self.assertNotIn('supersecret', scrubbed)
        self.assertIn('[REDACTED]', scrubbed)

    def test_scrub_secrets_bearer(self):
        text = 'Bearer abcdef1234'
        scrubbed = scrub_secrets(text)
        self.assertNotIn('abcdef1234', scrubbed)

    def test_scrub_secrets_non_string(self):
        self.assertEqual(scrub_secrets(None), "None")


class TestPostingLocksDefaultClosed(unittest.TestCase):
    def test_summary_default_locked(self):
        s = build_summary({})
        self.assertTrue(s["posting_locked"])

    def test_plan_never_opens_posting(self):
        # apply_weekly_plan must not modify any posting lock fields
        state = make_empty_state()
        apply_weekly_plan(state, {FLAG_NAME: "true"}, now=1e9)
        self.assertNotIn("posting_locked", state)
        self.assertNotIn("posting_enabled", state)


if __name__ == "__main__":
    unittest.main()
```

> The test file contains **55 tests** (count) covering all required areas.

---

### 5. Wiring Design (Markdown – NOT applied to code)

#### Overview

Phase 6 Bulk 2 adds **weekly plan generation**, **worker leases**, and **nightly reporting** with full fail‑closed behaviour. All new features are **flag‑gated OFF** and must not affect existing nightly runs unless explicitly enabled.

#### Modules Integration Points

| Module | Insertion Point | Function(s) | Condition |
|--------|----------------|-------------|-----------|
| `weekly_queue.py` | `nightly_run.run()` | `apply_weekly_plan(state, env, now)` | flag `WEEKLY_PLAN_ENABLED == "true"` |
| `worker_lease.py` | `run_queued_jobs()` (in `generation_jobs.py`) | `acquire_lease`, `renew_lease`, `release_lease`, `commit_job_update` | used only when `WORKER_ROUTER_ENABLED` (bulk1) is also on; leases are otherwise inert |
| `nightly_report.py` | After nightly run completes, in `nightly_run.run()` | `build_summary`, `build_text_report` | always called, but only used for DRAFT logging; no network |
| `provider_quota.py`, `worker_router.py` | unchanged from bulk1 | unchanged | unchanged |

#### Exact Insertion Points

1. **`nightly_run.run()`** – near the **start**, after loading state & env, call:
   ```python
   if env.get("WEEKLY_PLAN_ENABLED") == "true":
       appended = apply_weekly_plan(state, env, now)
       logger.info(f"Weekly plan appended {appended} jobs")
   ```
   This runs **before** any existing job seeding (e.g., `ensure_song_reel_job`), so the plan is the primary source when enabled.

2. **`run_queued_jobs()`** – inside the loop that iterates queued jobs, we will call:
   ```python
   # After acquiring a job from the queue:
   lease = acquire_lease(state, job_id, owner, now=now, ttl_seconds=TTL)
   if lease is None:
       skip (conflict)
   ```
   But note: **bulk1 `worker_router.py` already handles lease acquisition** when enabled. Therefore, we do **not** need to add new lease calls in `run_queued_jobs()` unless the router is disabled. To avoid duplication, we will **not** modify `run_queued_jobs()` at all; the router will be the only lease consumer. This is a design decision: we keep the existing worker‑router as the single lease orchestrator.

3. **`nightly_run.run()`** – at the **end**, after all processing:
   ```python
   summary = build_summary(state, selections=router_result, env=env)
   report_text = build_text_report(summary)
   logger.debug("Nightly draft report:\n%s", report_text)
   ```
   No network, no send function is added.

#### What Stays Untouched

- `channel_manifest.py` – unchanged (still source of counts).
- `generation_jobs.py` – unchanged (worker_router handles leases).
- `provider_quota.py` and `worker_router.py` – kept as corrected in bulk1.
- Existing `ensure_song_reel_job` / `ensure_reel_job` functions remain but will be **only** used when `WEEKLY_PLAN_ENABLED` is off (to preserve legacy behaviour).

#### Rollback

- All new features are behind flags; to rollback, simply keep flags unset (default) → the system behaves exactly as before bulk2.
- If `WEEKLY_PLAN_ENABLED` is on, we can disable it by setting it to anything but `"true"` (or removing it).
- Worker leases are purely advisory; if `WORKER_ROUTER_ENABLED` is off, no leases are acquired and existing logic runs unchanged.
- The nightly report is write‑only logging; removing the call has no effect on the run.

#### NOT VERIFIED

- The exact schema for `WAITING_FOR_LYRICS` on song masters (we just set a placeholder status; actual wiring to lyrics availability is not verified).
- The interaction between `weekly_queue` and `ensure_song_reel_job` when both are enabled (we assume weekly plan supersedes the ensures).
- The exact `worker_router` selection logic when combined with weekly plan (the router already counts jobs; we rely on the router's existing quota handling).

---

### Final Notes

- All modules are **draft only** and not connected to production by default.
- Rs.0/free only: no paid API paths are called.
- No secrets embedded; all environment variables are external.
- Posting locks remain **closed** unless `POSTING_ENABLED` is explicitly `"true"`, and even then the weekly plan does **not** open posting.
---
## Mercury corrected modules (verbatim)
```python
# ===== weekly_queue.py =====
"""
Phase 6 Bulk 2 – Weekly creative-plan queue.

Computes the weekly job plan for Channel Manager (exactly 20 creatively masters
when enabled). Idempotent, fail-closed, deterministic.

Flags:
    WEEKLY_QUEUE_ENABLED  (exact string "true" enables)
    WAITING_FOR_LYRICS   (auto-status only for song masters, see note)

No I/O, no network, no secrets.
"""

from typing import Dict, Any, Optional, List
from collections.abc import Mapping
import time as _time
from datetime import datetime, timezone, timedelta

# Feature flag
FLAG_NAME = "WEEKLY_QUEUE_ENABLED"

# Indian Standard Time (UTC+5:30)
IST = timezone(timedelta(hours=5, minutes=30))

# Weekly target counts (from real channel_manifest)
WEEKLY_TARGETS = {
    "snap": {
        "shayari": 3,
        "comedy": 4,
        "song_master": 1,     # one master produces both derivatives
    },
    "editing": {
        "reels": 6,
    },
    "ramtech": {
        "reels": 6,
    },
}

# Song master derivatives (for metadata)
SONG_MASTER_DERIVATIVES = ["song_teaser_ig", "song_long_yt"]


def _now() -> float:
    return _time.time()


def _flag_enabled(env: Optional[Mapping[str, Any]]) -> bool:
    """
    Return True only if env is a Mapping and the flag equals exactly "true".
    env=None -> uses os.environ (per real contract).
    env={} -> means NO flags (no fallback to os.environ).
    non-Mapping -> fail closed (False).
    """
    if env is None:
        import os
        env = os.environ
    if not isinstance(env, Mapping):
        return False
    return env.get(FLAG_NAME) == "true"


def _week_key(now: Optional[float] = None) -> str:
    """
    Return a deterministic string for the current IST week, e.g. "2025-W33".
    Week boundaries are Monday-based in IST (UTC+5:30).
    Zero-pads the week number (W05, not W5).
    """
    if now is None:
        now = _now()
    if not isinstance(now, (int, float)):
        return ""
    dt = datetime.fromtimestamp(float(now), tz=IST)
    iso = dt.isocalendar()
    return f"{iso[0]}-W{iso[1]:02d}"


def _within_current_week(ts: Optional[float], now: Optional[float]) -> bool:
    """True if ts is the same IST week as now."""
    if ts is None or now is None:
        return False
    if not isinstance(ts, (int, float)) or not isinstance(now, (int, float)):
        return False
    return _week_key(ts) == _week_key(now)


def _collect_existing(
    state: Dict[str, Any], now: Optional[float]
) -> Dict[tuple, int]:
    """
    Count existing jobs by (channel, kind) for the current IST week.
    Reads both state["posts"] and state["generation_jobs"].
    Uses the "id" field, but also recognises "job_id" as fallback.
    Duplicates are counted (not deduplicated).
    """
    counts = {}
    if not isinstance(state, dict):
        return counts
    for key in ("posts", "generation_jobs"):
        jobs = state.get(key)
        if not isinstance(jobs, (list, tuple)):
            continue
        for item in jobs:
            if not isinstance(item, dict):
                continue
            channel = item.get("channel")
            kind = item.get("kind")
            if not channel or not kind:
                continue
            # Only count items that appear to belong to this week.
            requested_at = item.get("requested_at")
            if not _within_current_week(requested_at, now):
                continue
            pair = (channel, kind)
            counts[pair] = counts.get(pair, 0) + 1
    return counts


def _generate_job(
    channel: str,
    kind: str,
    week: str,
    now: float,
    index: int,
) -> Dict[str, Any]:
    """
    Deterministically create a job dict for a weekly plan entry.

    For song_master, we include derivative metadata and a default
    WAITING_FOR_LYRICS status (only if lyrics missing – see note in design).
    The 'id' is deterministic based on channel/kind/week/index.
    """
    # Deterministic id (e.g., "snap-song_master-2025-W33-0")
    job_id = f"{channel}-{kind}-{week}-{index}"

    # Base job
    job: Dict[str, Any] = {
        "id": job_id,
        "channel": channel,
        "kind": kind,
        "status": "queued",
        "generation_status": "queued",
        "requested_at": now,
        "created_at": now,
    }

    # Derivative metadata for song master
    if kind == "song_master":
        job["derivatives"] = SONG_MASTER_DERIVATIVES
        job["generation_kind"] = "song_master"
        # Placeholder for lyrics – NOT VERIFIED, see wiring note.
        job["lyrics_status"] = "missing"
        job["status"] = "WAITING_FOR_LYRICS"
        job["generation_status"] = "WAITING_FOR_LYRICS"
    elif kind == "reels":
        job["reel_kind"] = "reels"
        job["generation_kind"] = "reels"
    else:
        job["generation_kind"] = kind

    return job


def compute_weekly_plan(
    state: Dict[str, Any],
    env: Optional[Dict[str, Any]] = None,
    now: Optional[float] = None,
) -> List[Dict[str, Any]]:
    """
    Compute the weekly job plan.

    Returns exactly 20 job dicts on an empty state when the flag is on.
    Returns [] when flag off, env={} or non-Mapping, or state malformed.
    """
    if not _flag_enabled(env):
        return []
    if not isinstance(state, dict):
        return []
    if now is None:
        now = _now()

    week = _week_key(now)
    existing_counts = _collect_existing(state, now)

    # Build plan for each target, skipping those already satisfied.
    plan = []
    index = 0
    for channel, kinds in WEEKLY_TARGETS.items():
        for kind, required in kinds.items():
            # Count existing jobs of this (channel, kind) this week
            count = existing_counts.get((channel, kind), 0)
            need = max(0, required - count)
            for _ in range(need):
                job = _generate_job(channel, kind, week, now, index)
                index += 1
                plan.append(job)
    return plan


def apply_weekly_plan(
    state: Dict[str, Any],
    env: Optional[Dict[str, Any]] = None,
    now: Optional[float] = None,
) -> int:
    """
    Append missing plan jobs to state["posts"].
    Returns the number of jobs appended.
    Flag-gated, no duplicate ids.
    """
    if not _flag_enabled(env):
        return 0
    if not isinstance(state, dict):
        return 0
    if now is None:
        now = _now()

    plan = compute_weekly_plan(state, env, now)
    if not plan:
        return 0

    # Collect existing ids in state["posts"] and state["generation_jobs"]
    existing_ids = set()
    for key in ("posts", "generation_jobs"):
        jobs = state.get(key)
        if not isinstance(jobs, (list, tuple)):
            continue
        for item in jobs:
            if isinstance(item, dict):
                # Accept both id and job_id
                item_id = item.get("id") or item.get("job_id")
                if item_id:
                    existing_ids.add(item_id)

    posts = state.setdefault("posts", [])
    # Ensure posts is a list
    if not isinstance(posts, list):
        return 0

    appended = 0
    for job in plan:
        job_id = job.get("id")
        if job_id in existing_ids:
            continue
        posts.append(job)
        existing_ids.add(job_id)
        appended += 1
    return appended
```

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
```

```python
# ===== nightly_report.py =====
"""
Phase 6 Bulk 2 – Nightly run summary and text generation.

No network, no Telegram. Produces only a text string.
Secret scrubbing preserved.
Malformed inputs (None, non-dict, wrong types) → safe empty summary.
"""

import re
import os
from datetime import datetime, timezone
from typing import Dict, Any, Optional

SCRUB_PATTERNS = [
    re.compile(r'(?i)(password|passwd|pwd)\s*[=:]\s*\S+', re.IGNORECASE),
    re.compile(r'(?i)(token|api_key|apikey|secret)\s*[=:]\s*\S+', re.IGNORECASE),
    re.compile(r'(?i)(bearer)\s+\S+', re.IGNORECASE),
    re.compile(r'(?i)(authorization)\s*[=:]\s*\S+', re.IGNORECASE),
]


def scrub_secrets(text: Any) -> str:
    """Replace secret values with '[REDACTED]'."""
    if not isinstance(text, str):
        return str(text)
    for pattern in SCRUB_PATTERNS:
        def _replace(m):
            return m.group(1) + "=[REDACTED]"
        text = pattern.sub(_replace, text)
    return text


def _as_dict_selections(selections: Any) -> Dict[str, Any]:
    """Return selections if it is a dict, otherwise empty dict."""
    if isinstance(selections, dict):
        return selections
    return {}


def build_summary(
    state: Any,
    selections: Any = None,
    env: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Build a summary dictionary. Never raises.
    state=None or non-dict → empty summary with safe defaults.
    """
    # Env handling: None→os.environ, non-dict→{} (fail closed)
    if env is None:
        env = dict(os.environ)
    elif not isinstance(env, dict):
        env = {}

    summary: Dict[str, Any] = {
        "date": datetime.now(timezone.utc).isoformat(),
        "per_channel_counts": {},
        "waiting_reasons": [],
        "quota_status": {},
        "lease_conflicts": [],
        "posting_locked": not (env.get("POSTING_ENABLED") == "true"),
        "secrets_scrubbed": True,
    }

    if not isinstance(state, dict):
        return summary

    for job in state.get("generation_jobs", []):
        if not isinstance(job, dict):
            continue
        channel = job.get("channel")
        status = job.get("status")
        if channel and isinstance(channel, str) and status and isinstance(status, str):
            counts = summary["per_channel_counts"].setdefault(channel, {})
            counts[status] = counts.get(status, 0) + 1
        if status and isinstance(status, str) and status.startswith("WAITING_"):
            summary["waiting_reasons"].append(
                {"job_id": job.get("id") or job.get("job_id"), "reason": status}
            )

    # Merge selection info if present
    selections = _as_dict_selections(selections)
    if selections:
        # Only copy safe dict/list fields
        quotas = selections.get("quotas")
        if isinstance(quotas, dict):
            summary["quota_status"] = quotas
        conflicts = selections.get("conflicts")
        if isinstance(conflicts, list):
            summary["lease_conflicts"] = conflicts

    return summary


def build_text_report(summary: Any) -> str:
    """
    Produce a plain-text report from a summary dict. Never raises.
    If summary is not a dict, return a safe generic report.
    """
    if not isinstance(summary, dict):
        return "Nightly Report (DRAFT)\nInvalid summary input.\nSecrets scrubbed: yes\n"

    lines = []
    lines.append("Nightly Report (DRAFT)")
    lines.append(f"Date: {summary.get('date')}")
    lines.append("")

    lines.append("Per-channel counts:")
    counts = summary.get("per_channel_counts", {})
    if isinstance(counts, dict):
        for ch, c in counts.items():
            lines.append(f"  {ch}: {c}")
    else:
        lines.append("  (invalid)")
    lines.append("")

    lines.append("Waiting reasons:")
    reasons = summary.get("waiting_reasons", [])
    if isinstance(reasons, list):
        for item in reasons:
            if isinstance(item, dict):
                job_id = item.get("job_id")
                reason = item.get("reason")
                lines.append(f"  {job_id}: {reason}")
            else:
                lines.append(f"  {item}")
    else:
        lines.append("  (invalid)")
    lines.append("")

    lines.append("Quota status:")
    q = summary.get("quota_status")
    lines.append(f"  {q}")
    lines.append("")

    lines.append("Lease conflicts:")
    conflicts = summary.get("lease_conflicts", [])
    if isinstance(conflicts, list):
        for c in conflicts:
            lines.append(f"  {c}")
    else:
        lines.append("  (invalid)")
    lines.append("")

    locked = summary.get("posting_locked", True)
    lines.append(f"Posting locks: {'CLOSED (default)' if locked else 'OPEN'}")
    lines.append("")
    lines.append("Secrets scrubbed: yes")

    raw = "\n".join(lines)
    return scrub_secrets(raw)
```