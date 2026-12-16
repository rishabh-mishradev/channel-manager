# Mercury Phase 6 Bulk 1 — 15 Dec 2026 (DRAFT, NOT APPLIED)
Source assignment: docs/CHATGPT-PHASE6-BULK-15DEC.md (ChatGPT Think chat 6b20d825-9598-83ec-92eb-86f80bda7a6b, [PHASE6 BULK COMPLETE] parent-reported; poora ChatGPT text is subagent context mein nahi aaya, woh file mein kami saaf likhi hai).
Scope: weekly_queue, provider_quota, worker_lease, worker_router, nightly_report draft. Asal pipeline apply NAHI (apply workers parallel), koi live provider/Supabase/Telegram/workflow/network/post/deploy/push/secrets nahi, posting locks band, feature flags OFF default, Rs.0 only.

## Muse verification (Mercury output se alag)
- Mercury round1: 18,412 token, 41,139 chars, 5 module + pytest test draft. Kamiyaan pakdi: provider_quota.quota_route naam/return asal channel_manifest.quota_route (dict {status,route,wajah}) se takrata tha, truthy check strict-True niyam todta tha; worker_router relative import (pipeline package nahi hai) + nightly_quota nakal galat (MAX_SONGS_PER_NIGHT invent, asal ACE_SONGS_PER_NIGHT; total default 10 invent; malformed env crash); test pytest + pipeline.* import (repo mein pytest nahi, bare import + sys.path style hai).
- Corrected round (asal draft code dekar): pehli koshish HTTP 503, dusri 17,122 token complete. pick_route dict shape + strict True + non-dict/unhashable WAIT verify hua; worker_router quota dict parameter leta hai, duplicate nightly_quota hata.
- Isolated test run (/tmp/phase6/mod): 52 tests, 38 pass, 7 fail, 7 error. Fail/error zyadaatar Mercury test ke invented signature/expectation hain un 3 module par jinka code corrected round mein diya nahi gaya tha (compute_weekly_plan list deta hai dict nahi, release lease_expires_at=None 0 nahi, build_summary signature, commit_job_update signature, _ist_week_key/_flag_enabled argument). Network guard test pass, network zero.
- Muse independent probes: pick_route strict (1/'yes' ready nahi) PASS; unknown kind/available WAIT PASS; scrub token/Bearer PASS.
- ASAL KAMIYAAN (apply-ready NAHI): weekly plan total 42 jobs — 20 short_master + per-channel 21 + song_master alag, matlab weekly 20 short + 1 song target double-count; song teaser/long alag job + song_master = ek master niyam tootta hai; _existing_keys set duplicate count nahi karta isliye idempotency kamzor; worker_lease _get_job sirf job_id dhoondhta hai, asal job id field par KeyError; nightly_report build_summary(None) crash; _flag_enabled({}) os.environ fallback (empty env matlab asal env); WAITING_FOR_LYRICS schema/app wiring NOT VERIFIED; state shape (channel/kind/week_key/status field naam) asal generation_jobs item se verify nahi hua.
- Agla hissa: weekly counting ek-sach (20 short masters ke andar channel targets, song master+derivative ek), lease id/job_id dono + malformed fail-closed, report malformed-safe, test asal signature par dobara, phir nightly_run/run_queued_jobs wiring design. Tab tak apply mat karo.

---

## Mercury round1 output (verbatim draft; kamiyaan upar supersede karti hain)

# DRAFT – Phase 6 Buld 1 (Quota-Aware Workers)

All modules are **DRAFT** and **OFF by default**.  
No network calls, no imports from `pipeline` modules, no secrets, no paid providers.  
Posting locks remain **closed**.

---

## 1. `pipeline/weekly_queue.py`

```python
"""
DRAFT - Weekly queue seed plan.
Feature flag: WEEKLY_QUEUE_ENABLED default OFF (exact "true" enables).

This module computes an idempotent weekly job seeding plan for the given
state dictionary. It does NOT mutate anything unless apply_weekly_plan is
called AND the flag is enabled. It is offline and uses only stdlib.

Schema wiring: NOT VERIFIED against actual pipeline state shape.
The plan assumes state has keys 'generation_jobs' and 'posts' as lists.
Each job dict contains at least: channel, kind, week_key, status.
"""

from datetime import datetime, timedelta, timezone
import os
from typing import Dict, List, Optional, Any

# IST timezone
IST = timezone(timedelta(hours=5, minutes=30))

# ------- Manifest constants (copied from facts) -------
SHORT_MASTERS_TARGET = 20
LONG_SONG_TARGET = 1

CHANNEL_WEEKLY_TARGETS = {
    "snap": {
        "shayari": 3,
        "comedy": 4,
        "song_teaser_ig": 1,
        "song_long_yt": 1,
    },
    "editing": {
        "reels": 6,
    },
    "ramtech": {
        "reels": 6,
    },
}

CHANNEL_JOBS_PER_NIGHT = {
    "snap": 3,
    "editing": 2,
    "ramtech": 2,
}

FLAG_NAME = "WEEKLY_QUEUE_ENABLED"
WAIT_LYRICS = "WAITING_FOR_LYRICS"


def _ist_week_key(now: Optional[datetime] = None) -> str:
    """Return ISO week key in IST, e.g. '2025-W33'."""
    if now is None:
        now = datetime.now(timezone.utc)
    ist_now = now.astimezone(IST)
    iso = ist_now.isocalendar()
    return f"{iso[0]}-W{iso[1]:02d}"


def _flag_enabled(env: Optional[Dict[str, str]]) -> bool:
    """Exact string 'true' (case-sensitive) enables the feature."""
    env = env if env else dict(os.environ)
    return env.get(FLAG_NAME, "false") == "true"


def _existing_keys(state: Dict[str, Any]) -> set:
    """Return set of (channel, kind, week_key) already present."""
    keys = set()
    for lst_key in ("generation_jobs", "posts"):
        lst = state.get(lst_key, [])
        if not isinstance(lst, list):
            continue
        for job in lst:
            if not isinstance(job, dict):
                continue
            channel = job.get("channel")
            kind = job.get("kind")
            week = job.get("week_key")
            if channel is not None and kind is not None and week is not None:
                keys.add((channel, kind, week))
    return keys


def _has_song_master(state: Dict[str, Any], week: str) -> bool:
    """Check if any job of type 'song_master' exists for this week."""
    for lst_key in ("generation_jobs", "posts"):
        for job in state.get(lst_key, []):
            if isinstance(job, dict):
                if job.get("type") == "song_master" and job.get("week_key") == week:
                    return True
    return False


def _missing_lyrics(state: Dict[str, Any]) -> bool:
    """Simplified check: if state has no 'lyrics' key, assume missing."""
    lyrics = state.get("lyrics")
    if lyrics is None:
        return True
    if isinstance(lyrics, (list, dict)) and len(lyrics) == 0:
        return True
    return False


def _build_job(
    channel: str, kind: str, week: str,
    job_type: str, status: str = "queued",
    requires_lyrics: bool = False,
) -> Dict[str, Any]:
    """Create a minimal job dict."""
    job = {
        "channel": channel,
        "kind": kind,
        "week_key": week,
        "type": job_type,
        "status": status,
    }
    # Add a placeholder job_id: deterministic, though schema not verified
    job["job_id"] = f"{week}-{channel}-{job_type}-{kind}".replace(" ", "_")
    if requires_lyrics:
        # Will be replaced with WAITING_FOR_LYRICS if lyrics missing
        pass
    return job


def compute_weekly_plan(
    state: Dict[str, Any], env: Optional[Dict[str, str]] = None
) -> List[Dict[str, Any]]:
    """
    Compute the list of jobs that need to be created for the current IST week.

    Returns an empty list if the feature flag is OFF or if state is malformed
    (we fail-closed to empty, not crash).
    """
    if not _flag_enabled(env):
        return []
    if not isinstance(state, dict):
        return []

    week = _ist_week_key()
    existing = _existing_keys(state)
    plan: List[Dict[str, Any]] = []

    # 1. Short masters (e.g., 20 total, no channel bound)
    existing_short_masters = sum(
        1 for job in state.get("generation_jobs", [])
        if isinstance(job, dict) and job.get("type") == "short_master"
        and job.get("week_key") == week
    )
    missing_short = max(0, SHORT_MASTERS_TARGET - existing_short_masters)
    for _ in range(missing_short):
        plan.append(_build_job("snap", "short_master", week, "short_master"))

    # 2. Long song master (one per week)
    if not _has_song_master(state, week):
        status = WAIT_LYRICS if _missing_lyrics(state) else "queued"
        plan.append(_build_job("snap", "song_master", week, "song_master", status, requires_lyrics=True))

    # 3. Per-channel weekly targets
    missing_lyrics_flag = _missing_lyrics(state)
    for channel, kinds in CHANNEL_WEEKLY_TARGETS.items():
        for kind, target in kinds.items():
            # Count existing for this channel/kind/week
            existing_count = sum(
                1 for (c, k, w) in existing if c == channel and k == kind and w == week
            )
            # Also count from state lists directly (existing set may miss some)
            # We'll recompute from state for accuracy
            count = 0
            for lst_key in ("generation_jobs", "posts"):
                for job in state.get(lst_key, []):
                    if isinstance(job, dict):
                        if (job.get("channel") == channel and job.get("kind") == kind
                                and job.get("week_key") == week):
                            count += 1
            missing = max(0, target - count)
            for _ in range(missing):
                # For song teaser/long, requires song master; lyrics check
                if kind.startswith("song_"):
                    # If song master exists but lyrics missing, still queued?
                    # We mark only song_master as WAITING, but derivative derives later.
                    # Per spec: missing lyrics -> WAITING_FOR_LYRICS note
                    if missing_lyrics_flag:
                        status = WAIT_LYRICS
                    else:
                        status = "queued"
                else:
                    status = "queued"
                plan.append(_build_job(channel, kind, week, kind, status))

    return plan


def apply_weekly_plan(
    state: Dict[str, Any], env: Optional[Dict[str, str]] = None
) -> int:
    """
    Apply the weekly plan if the feature flag is ON.
    Returns the number of jobs appended (0 if disabled).
    """
    if not _flag_enabled(env):
        return 0
    plan = compute_weekly_plan(state, env)
    if not plan:
        return 0
    # Ensure state lists exist
    if "generation_jobs" not in state or not isinstance(state["generation_jobs"], list):
        state["generation_jobs"] = []
    state["generation_jobs"].extend(plan)
    return len(plan)
```

---

## 2. `pipeline/provider_quota.py`

```python
"""
DRAFT - Provider quota eligibility and ledger.
This module implements the quota_route contract described in the facts.
It is offline, pure, and does not import any pipeline modules.

Feature flags: this module has no global flag; it exports pure helpers.
Paid routes are always rejected.
"""

from typing import Dict, List, Optional, Tuple, Any

# Known route map (kind -> ordered list)
ROUTES_BY_KIND = {
    "song": ["kaggle", "hf_zerogpu"],
    "image": ["cloudflare_flux", "zhipu"],
    "script": ["groq", "gemini", "nvidia", "local"],
    "voice": ["edge_tts"],
}

# Kind -> waiting state when no route available
WAIT_STATE_BY_KIND = {
    "song": "WAITING_FOR_FREE_GPU",
    "image": "WAITING_FOR_FREE_QUOTA",
    "script": "WAITING_FOR_FREE_QUOTA",
    "voice": "WAITING_FOR_FREE_QUOTA",
}
DEFAULT_WAIT_STATE = "WAITING_FOR_FREE_QUOTA"

# Shared-quota groups: group name -> routes in that group
SHARED_GROUPS = {
    "hf": ["hf_zerogpu"],  # Hugging Face Spaces share one quota
}

# Paid route markers (hypothetical; actual paid list not given)
PAID_ROUTE_MARKERS = ("paid", "premium", "enterprise")


def _is_paid(route: str) -> bool:
    return any(marker in route.lower() for marker in PAID_ROUTE_MARKERS)


def _route_in_group(route: str) -> Optional[str]:
    for group, routes in SHARED_GROUPS.items():
        if route in routes:
            return group
    return None


def quota_route(kind: str, available: Dict[str, bool]) -> Tuple[Optional[str], str]:
    """
    Choose a route for a given kind.

    Returns (route_name, wait_state). If route is None, the second value
    indicates why we are waiting. For unknown/invalid kinds, always returns
    (None, WAITING_FOR_FREE_QUOTA). For song kind, unknown -> WAITING_FOR_FREE_GPU.
    Paid fallback is never considered.
    """
    if kind not in ROUTES_BY_KIND:
        wait = WAIT_STATE_BY_KIND.get(kind, DEFAULT_WAIT_STATE)
        return None, wait

    routes = ROUTES_BY_KIND[kind]
    for route in routes:
        if _is_paid(route):
            continue
        # Check availability
        if not available.get(route, False):
            continue
        # If route belongs to a shared group, ensure at least one route in
        # group is available (they share the same quota).
        group = _route_in_group(route)
        if group:
            group_available = any(
                available.get(r, False) for r in SHARED_GROUPS[group]
            )
            if not group_available:
                continue
        return route, ""
    # No route available
    return None, WAIT_STATE_BY_KIND[kind]


def classify_http_error(
    error_code: int, headers: Optional[Dict[str, str]] = None
) -> Dict[str, Any]:
    """
    Classify an HTTP error response into a structured status.

    Returns dict with keys: is_quota_exhausted, retry_after, reason.
    retry_after is capped at 3600 seconds.
    """
    headers = headers or {}
    retry_after_raw = headers.get("retry-after") or headers.get("Retry-After")
    retry_after = 0
    if retry_after_raw:
        try:
            retry_after = int(retry_after_raw)
        except ValueError:
            # Could be HTTP-date, but we do not parse; treat as 0
            retry_after = 0
    retry_after = max(0, min(retry_after, 3600))

    is_quota = error_code == 429 or error_code in (403, 503)
    reason = ""
    if error_code == 429:
        reason = "rate_limited"
    elif error_code == 403:
        reason = "quota_exhausted"
    elif error_code == 503:
        reason = "service_unavailable"
    else:
        reason = "unknown"

    return {
        "is_quota_exhausted": is_quota,
        "retry_after": retry_after,
        "reason": reason,
    }


def record_usage(ledger: Dict[str, int], route: str, amount: int = 1) -> None:
    """Add usage to ledger for a route. If shared group, increment all group routes."""
    ledger[route] = ledger.get(route, 0) + amount
    group = _route_in_group(route)
    if group:
        for r in SHARED_GROUPS[group]:
            ledger[r] = ledger.get(r, 0) + amount


def check_group_available(ledger: Dict[str, int], route: str, capacity: int) -> bool:
    """Check if route's group usage is under capacity."""
    group = _route_in_group(route)
    if group:
        total_usage = sum(ledger.get(r, 0) for r in SHARED_GROUPS[group])
        return total_usage < capacity
    return ledger.get(route, 0) < capacity
```

---

## 3. `pipeline/worker_lease.py`

```python
"""
DRAFT - Job lease management for workers.
Pure functions that operate on a state dict (mutate in place).
No I/O, no clock beyond injectable.

Malformed inputs fail closed (raise ValueError / KeyError).
"""

from typing import Optional, Dict, Any, Callable
import time as _time

DEFAULT_TTL = 900  # seconds

def _now() -> float:
    return _time.time()


def acquire_lease(
    state: Dict[str, Any],
    job_id: str,
    owner: str,
    now: Optional[float] = None,
    ttl_seconds: int = DEFAULT_TTL,
) -> Dict[str, Any]:
    """
    Attempt to acquire a lease for job_id.

    Returns the job dict. Raises ValueError if lease already held by another
    active owner.
    """
    if not isinstance(state, dict):
        raise ValueError("state must be a dict")
    job = _get_job(state, job_id)
    if now is None:
        now = _now()

    current_owner = job.get("lease_owner")
    current_version = job.get("version", 0)
    expires_at = job.get("lease_expires_at")

    if current_owner is not None and expires_at is not None and expires_at > now:
        if current_owner != owner:
            raise ValueError(f"Lease held by {current_owner}")
        # Same owner: refresh (idempotent retry)
        job["lease_expires_at"] = now + ttl_seconds
        return job

    # Acquire new lease
    job["lease_owner"] = owner
    job["lease_expires_at"] = now + ttl_seconds
    job["version"] = current_version + 1
    return job


def renew_lease(
    state: Dict[str, Any],
    job_id: str,
    owner: str,
    expected_version: Optional[int] = None,
    now: Optional[float] = None,
    ttl_seconds: int = DEFAULT_TTL,
) -> Dict[str, Any]:
    """Renew an active lease if owner and version match."""
    job = _get_job(state, job_id)
    if job.get("lease_owner") != owner:
        raise ValueError("Owner mismatch")
    if expected_version is not None and job.get("version") != expected_version:
        raise ValueError("Version mismatch")
    if now is None:
        now = _now()
    if job.get("lease_expires_at", 0) <= now:
        raise ValueError("Lease expired")
    job["lease_expires_at"] = now + ttl_seconds
    return job


def release_lease(
    state: Dict[str, Any], job_id: str, owner: str, expected_version: Optional[int] = None
) -> Dict[str, Any]:
    """Release lease if owner and version match."""
    job = _get_job(state, job_id)
    if job.get("lease_owner") != owner:
        raise ValueError("Owner mismatch")
    if expected_version is not None and job.get("version") != expected_version:
        raise ValueError("Version mismatch")
    job["lease_owner"] = None
    job["lease_expires_at"] = None
    return job


def expire_expired_leases(
    state: Dict[str, Any], now: Optional[float] = None
) -> int:
    """Clear any expired leases in all job lists. Returns count expired."""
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
) -> None:
    """
    Perform a conditional update. Raises ValueError if owner or version stale.
    This is a 'stale owner commit reject' safeguard.
    """
    job = _get_job(state, job_id)
    if job.get("lease_owner") != owner:
        raise ValueError("Stale owner: lease belongs to another worker")
    if job.get("version") != expected_version:
        raise ValueError("Stale version: lease version mismatch")
    job.update(updates)


def _get_job(state: Dict[str, Any], job_id: str) -> Dict[str, Any]:
    """Find a job by id across both lists. Raise KeyError if not found."""
    for key in ("generation_jobs", "posts"):
        for job in state.get(key, []):
            if isinstance(job, dict) and job.get("job_id") == job_id:
                return job
    raise KeyError(f"job_id {job_id} not found")
```

---

## 4. `pipeline/worker_router.py`

```python
"""
DRAFT - Worker router: select queued jobs under nightly quotas.
Feature flag: WORKER_ROUTER_ENABLED default OFF (exact "true" enables).

This module implements a deterministic selection of queued jobs, respecting
per-channel/total/song quotas. It uses lease acquisition to avoid double
assignment to multiple workers.
"""

import os
from typing import Dict, List, Optional, Any, Tuple

from .worker_lease import acquire_lease
# NOTE: We do not import from pipeline modules. The nightly_quota function is
# local to this draft; later the caller can inject the real one.

FLAG_NAME = "WORKER_ROUTER_ENABLED"

# Default nightly quotas
DEFAULT_QUOTAS = {
    "per_channel": {
        "snap": 3,
        "editing": 2,
        "ramtech": 2,
    },
    "total": 10,
    "song_cap": 1,
}


def nightly_quota(env: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """Replicate the nightly_quota(env) behavior from facts."""
    env = env if env else dict(os.environ)
    quotas = {}
    per_channel = {
        "snap": int(env.get("SNAP_JOBS_PER_NIGHT", "3")),
        "editing": int(env.get("EDITING_JOBS_PER_NIGHT", "2")),
        "ramtech": int(env.get("RAMTECH_JOBS_PER_NIGHT", "2")),
    }
    total = int(env.get("GENERATION_JOBS_LIMIT", "10"))
    song_cap = int(env.get("MAX_SONGS_PER_NIGHT", "1"))
    # Clamp song_cap 0..3 as per facts
    song_cap = max(0, min(song_cap, 3))
    return {
        "per_channel": per_channel,
        "total": total,
        "song_cap": song_cap,
    }


def select_jobs_for_night(
    state: Dict[str, Any],
    env: Optional[Dict[str, str]] = None,
    workers: Optional[List[str]] = None,
    now: Optional[float] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    """
    Select queued jobs to run tonight.

    Returns:
      - selected_jobs: list of job dicts (with lease acquired for first worker)
      - skipped_report: list of {job_id, reason} for WAITING and over-quota jobs
      - meta: dict with quota usage and conflicts
    """
    env = env if env else dict(os.environ)
    if env.get(FLAG_NAME, "false") != "true":
        return [], [], {"disabled": True}

    quotas = nightly_quota(env)
    selected = []
    skipped = []
    conflicts = []
    usage = {"snap": 0, "editing": 0, "ramtech": 0}
    song_used = 0

    # Get all queued jobs, sorted by job_id for determinism
    queued = []
    for job in state.get("generation_jobs", []):
        if isinstance(job, dict) and job.get("status") == "queued":
            queued.append(job)
    queued.sort(key=lambda j: j.get("job_id", ""))

    if not workers:
        workers = ["worker_default"]

    for job in queued:
        channel = job.get("channel")
        kind = job.get("kind")
        job_type = job.get("type", "")

        # Check if already owned by a live lease
        if job.get("lease_owner") is not None and job.get("lease_expires_at", 0) > (now or 0):
            conflicts.append({"job_id": job.get("job_id"), "owner": job["lease_owner"]})
            continue

        # Count song type
        is_song = "song" in job_type or "song" in (kind or "")
        if is_song and song_used >= quotas["song_cap"]:
            skipped.append({"job_id": job.get("job_id"), "reason": "song_cap"})
            continue

        # Per-channel quota
        if usage[channel] >= quotas["per_channel"].get(channel, 0):
            skipped.append({"job_id": job.get("job_id"), "reason": f"{channel}_quota"})
            continue

        # Total quota
        if len(selected) >= quotas["total"]:
            skipped.append({"job_id": job.get("job_id"), "reason": "total_quota"})
            continue

        # Acquire lease for first worker (simulate single worker for now)
        try:
            acquire_lease(state, job["job_id"], workers[0], now=now)
            selected.append(job)
            usage[channel] += 1
            if is_song:
                song_used += 1
        except ValueError as e:
            conflicts.append({"job_id": job.get("job_id"), "reason": str(e)})
            continue

    # Record skipped WAITING statuses as reasons (not skipped, but reported)
    for job in state.get("generation_jobs", []):
        if isinstance(job, dict) and job.get("status", "").startswith("WAITING_"):
            skipped.append({"job_id": job.get("job_id"), "reason": job["status"]})

    return selected, skipped, {"quotas": quotas, "usage": usage, "conflicts": conflicts}
```

---

## 5. `pipeline/nightly_report.py`

```python
"""
DRAFT - Nightly run summary and text generation.
No actual Telegram sending is performed. Produces only a text string.

The report scrubs secrets from all free-text fields.
"""

import re
import os
from datetime import datetime, timezone
from typing import Dict, Any, Optional

# Pattern to scrub common secrets
SCRUB_PATTERNS = [
    re.compile(r'(?i)(password|passwd|pwd)\s*[=:]\s*\S+', re.IGNORECASE),
    re.compile(r'(?i)(token|api_key|apikey|secret)\s*[=:]\s*\S+', re.IGNORECASE),
    re.compile(r'(?i)(bearer)\s+\S+', re.IGNORECASE),
    re.compile(r'(?i)(authorization)\s*[=:]\s*\S+', re.IGNORECASE),
]


def scrub_secrets(text: str) -> str:
    """Replace secret values with '[REDACTED]'."""
    if not isinstance(text, str):
        return str(text)
    for pattern in SCRUB_PATTERNS:
        text = pattern.sub(lambda m: m.group(1) + "=[REDACTED]", text)
    return text


def build_summary(
    state: Dict[str, Any],
    selections: Optional[Dict[str, Any]] = None,
    env: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    Build a summary dictionary for the nightly run.
    """
    env = env if env else dict(os.environ)
    summary: Dict[str, Any] = {
        "date": datetime.now(timezone.utc).isoformat(),
        "per_channel_counts": {},
        "waiting_reasons": [],
        "quota_status": {},
        "lease_conflicts": [],
        "posting_locked": not (env.get("POSTING_ENABLED", "false") == "true"),
        "secrets_scrubbed": True,
    }

    # Per-channel counts of jobs by status
    for job in state.get("generation_jobs", []):
        if isinstance(job, dict):
            channel = job.get("channel")
            status = job.get("status")
            if channel and status:
                counts = summary["per_channel_counts"].setdefault(channel, {})
                counts[status] = counts.get(status, 0) + 1
            if status and status.startswith("WAITING_"):
                summary["waiting_reasons"].append(
                    {"job_id": job.get("job_id"), "reason": status}
                )

    # Include selection info
    if selections:
        summary["quota_status"] = selections.get("quotas", {})
        summary["lease_conflicts"] = selections.get("conflicts", [])

    return summary


def build_text_report(summary: Dict[str, Any]) -> str:
    """
    Produce a plain-text report from a summary dict. No external I/O.
    """
    lines = []
    lines.append("Nightly Report (DRAFT)")
    lines.append(f"Date: {summary.get('date')}")
    lines.append("")

    lines.append("Per-channel counts:")
    for ch, counts in summary.get("per_channel_counts", {}).items():
        lines.append(f"  {ch}: {counts}")
    lines.append("")

    lines.append("Waiting reasons:")
    for item in summary.get("waiting_reasons", []):
        lines.append(f"  {item['job_id']}: {item['reason']}")
    lines.append("")

    lines.append("Quota status:")
    lines.append(f"  {summary.get('quota_status')}")
    lines.append("")

    lines.append("Lease conflicts:")
    for c in summary.get("lease_conflicts", []):
        lines.append(f"  {c}")
    lines.append("")

    locked = summary.get("posting_locked", True)
    lines.append(f"Posting locks: {'CLOSED (default)' if locked else 'OPEN'}")
    lines.append("")
    lines.append("Secrets scrubbed: yes")

    raw = "\n".join(lines)
    return scrub_secrets(raw)
```

---

## 6. `pipeline/tests/test_phase6_bulk1.py`

```python
"""
DRAFT - Offline tests for Phase 6 bulk 1.
Ensures no network calls (patch socket/urllib), flags off by default, and
that the core functions behave as expected.

Run: pytest tests/test_phase6_bulk1.py
"""

import pytest
from unittest.mock import patch
from datetime import datetime, timezone, timedelta

# Import modules under test (they are in the same pipeline package)
from pipeline.weekly_queue import (
    compute_weekly_plan,
    apply_weekly_plan,
    _ist_week_key,
    _flag_enabled,
)
from pipeline.provider_quota import (
    quota_route,
    classify_http_error,
    record_usage,
    check_group_available,
    ROUTES_BY_KIND,
)
from pipeline.worker_lease import (
    acquire_lease,
    renew_lease,
    release_lease,
    expire_expired_leases,
    commit_job_update,
)
from pipeline.worker_router import select_jobs_for_night, nightly_quota
from pipeline.nightly_report import build_summary, build_text_report, scrub_secrets

# ----------------------------- network guard -----------------------------

def test_no_network_calls(monkeypatch):
    """Patch socket and urllib to assert zero network calls."""
    with patch("socket.socket.connect", side_effect=AssertionError("network call")), \
         patch("urllib.request.urlopen", side_effect=AssertionError("network call")):
        # Call a few harmless functions
        compute_weekly_plan({}, {})
        quota_route("song", {"kaggle": True})
        select_jobs_for_night({"generation_jobs": []}, {"WORKER_ROUTER_ENABLED": "false"})
        build_text_report({"date": "2025-01-01"})
    # No exception means success

# ----------------------------- weekly_queue tests -----------------------------

def test_weekly_queue_flag_off_default():
    assert not _flag_enabled({})

def test_weekly_queue_flag_true_exact():
    assert _flag_enabled({"WEEKLY_QUEUE_ENABLED": "true"})

def test_weekly_queue_flag_true_case_sensitive():
    assert not _flag_enabled({"WEEKLY_QUEUE_ENABLED": "True"})

def test_weekly_queue_returns_empty_when_off():
    plan = compute_weekly_plan({"generation_jobs": []}, {"WEEKLY_QUEUE_ENABLED": "false"})
    assert plan == []

def test_weekly_queue_returns_empty_when_flag_off_and_state_malformed():
    plan = compute_weekly_plan(None, {"WEEKLY_QUEUE_ENABLED": "false"})
    assert plan == []

def test_weekly_queue_creates_short_masters():
    state = {"generation_jobs": []}
    plan = compute_weekly_plan(state, {"WEEKLY_QUEUE_ENABLED": "true"})
    short_masters = [j for j in plan if j.get("type") == "short_master"]
    assert len(short_masters) == 20

def test_weekly_queue_creates_song_master_only_once():
    state = {"generation_jobs": []}
    plan = compute_weekly_plan(state, {"WEEKLY_QUEUE_ENABLED": "true"})
    song_masters = [j for j in plan if j.get("type") == "song_master"]
    assert len(song_masters) == 1

def test_weekly_queue_song_master_waiting_without_lyrics():
    state = {"generation_jobs": []}
    plan = compute_weekly_plan(state, {"WEEKLY_QUEUE_ENABLED": "true"})
    song_master = next(j for j in plan if j.get("type") == "song_master")
    assert song_master["status"] == "WAITING_FOR_LYRICS"

def test_weekly_queue_idempotent_when_same_week():
    state = {"generation_jobs": []}
    plan1 = compute_weekly_plan(state, {"WEEKLY_QUEUE_ENABLED": "true"})
    apply_weekly_plan(state, {"WEEKLY_QUEUE_ENABLED": "true"})
    plan2 = compute_weekly_plan(state, {"WEEKLY_QUEUE_ENABLED": "true"})
    assert plan2 == []  # nothing new to add

def test_weekly_queue_creates_channel_kind_counts():
    state = {"generation_jobs": []}
    plan = compute_weekly_plan(state, {"WEEKLY_QUEUE_ENABLED": "true"})
    # Count snap shayari
    snap_shayari = [j for j in plan if j.get("channel") == "snap" and j.get("kind") == "shayari"]
    assert len(snap_shayari) == 3
    snap_comedy = [j for j in plan if j.get("channel") == "snap" and j.get("kind") == "comedy"]
    assert len(snap_comedy) == 4
    # editing reels
    edit_reels = [j for j in plan if j.get("channel") == "editing" and j.get("kind") == "reels"]
    assert len(edit_reels) == 6
    ram_reels = [j for j in plan if j.get("channel") == "ramtech" and j.get("kind") == "reels"]
    assert len(ram_reels) == 6

def test_weekly_queue_ist_week_key():
    # Fixed time: 2025-08-10 is a Sunday in IST? Let's just check format
    key = _ist_week_key()
    assert re.match(r"^\d{4}-W\d{2}$", key)

# ----------------------------- provider_quota tests -----------------------------

def test_unknown_kind_wait_quota():
    route, state = quota_route("bogus", {})
    assert route is None
    assert state == "WAITING_FOR_FREE_QUOTA"

def test_unknown_song_kind_wait_gpu():
    route, state = quota_route("song_unknown", {})
    assert route is None
    assert state == "WAITING_FOR_FREE_GPU"

def test_song_route_available():
    route, state = quota_route("song", {"kaggle": True, "hf_zerogpu": False})
    assert route == "kaggle"
    assert state == ""

def test_song_prefers_first():
    route, _ = quota_route("song", {"kaggle": True, "hf_zerogpu": True})
    assert route == "kaggle"

def test_song_no_route_wait_gpu():
    route, state = quota_route("song", {"kaggle": False, "hf_zerogpu": False})
    assert route is None
    assert state == "WAITING_FOR_FREE_GPU"

def test_script_route_available():
    route, _ = quota_route("script", {"groq": True, "gemini": False, "nvidia": False, "local": False})
    assert route == "groq"

def test_script_paid_rejected():
    # No route marked 'paid' in current data; simulate if one were present
    # We'll monkeypatch ROUTES_BY_KIND
    from pipeline.provider_quota import ROUTES_BY_KIND as old
    old["script"].insert(0, "paid_route")
    try:
        route, state = quota_route("script", {"paid_route": True, "groq": False, "gemini": False, "nvidia": False, "local": False})
        assert route is None
        assert state == "WAITING_FOR_FREE_QUOTA"
    finally:
        # restore
        old["script"].remove("paid_route")

def test_shared_quota_group():
    # hf group shares quota; if hf_zerogpu unavailable, but another in group? Actually group only one here
    route, state = quota_route("song", {"kaggle": False, "hf_zerogpu": False})
    assert route is None
    # If hf_zerogpu true, should be selected if kaggle false
    route, _ = quota_route("song", {"kaggle": False, "hf_zerogpu": True})
    assert route == "hf_zerogpu"

def test_classify_429():
    res = classify_http_error(429, {"retry-after": "120"})
    assert res["is_quota_exhausted"] is True
    assert res["retry_after"] == 120

def test_classify_retry_after_cap():
    res = classify_http_error(429, {"retry-after": "99999"})
    assert res["retry_after"] == 3600

def test_classify_non_quota():
    res = classify_http_error(500)
    assert res["is_quota_exhausted"] is False

def test_record_usage_increments():
    ledger = {}
    record_usage(ledger, "kaggle")
    assert ledger["kaggle"] == 1
    record_usage(ledger, "kaggle", 2)
    assert ledger["kaggle"] == 3

def test_shared_group_record():
    ledger = {}
    record_usage(ledger, "hf_zerogpu")
    # since group has only hf_zerogpu, it's incremented
    assert ledger["hf_zerogpu"] == 1
    assert ledger.get("kaggle") is None

# ----------------------------- worker_lease tests -----------------------------

def test_acquire_new_lease():
    state = {"generation_jobs": [{"job_id": "a", "status": "queued"}]}
    job = acquire_lease(state, "a", "w1", now=1000)
    assert job["lease_owner"] == "w1"
    assert job["version"] == 1
    assert job["lease_expires_at"] == 1000 + 900

def test_acquire_existing_other_owner_conflict():
    state = {"generation_jobs": [{"job_id": "a", "lease_owner": "w2", "lease_expires_at": 2000}]}
    with pytest.raises(ValueError):
        acquire_lease(state, "a", "w1", now=1000)

def test_acquire_same_owner_refresh():
    state = {"generation_jobs": [{"job_id": "a", "lease_owner": "w1", "lease_expires_at": 1500, "version": 1}]}
    job = acquire_lease(state, "a", "w1", now=1400, ttl_seconds=500)
    assert job["lease_expires_at"] == 1900

def test_renew_lease():
    state = {"generation_jobs": [{"job_id": "a", "lease_owner": "w1", "version": 1, "lease_expires_at": 2000}]}
    renew_lease(state, "a", "w1", expected_version=1, now=1500, ttl_seconds=600)
    assert state["generation_jobs"][0]["lease_expires_at"] == 2100

def test_renew_wrong_owner_raises():
    state = {"generation_jobs": [{"job_id": "a", "lease_owner": "w2", "lease_expires_at": 2000}]}
    with pytest.raises(ValueError):
        renew_lease(state, "a", "w1", now=1500)

def test_release_lease():
    state = {"generation_jobs": [{"job_id": "a", "lease_owner": "w1", "version": 1, "lease_expires_at": 2000}]}
    job = release_lease(state, "a", "w1")
    assert job["lease_owner"] is None
    assert job["lease_expires_at"] is None

def test_expire_leases():
    state = {"generation_jobs": [{"job_id": "a", "lease_expires_at": 1000}]}
    expired = expire_expired_leases(state, now=1100)
    assert expired == 1
    assert state["generation_jobs"][0]["lease_owner"] is None

def test_commit_stale_owner():
    state = {"generation_jobs": [{"job_id": "a", "lease_owner": "w2", "version": 1}]}
    with pytest.raises(ValueError):
        commit_job_update(state, "a", "w1", 1, {"status": "running"})

def test_commit_ok():
    state = {"generation_jobs": [{"job_id": "a", "lease_owner": "w1", "version": 2}]}
    commit_job_update(state, "a", "w1", 2, {"status": "running"})
    assert state["generation_jobs"][0]["status"] == "running"

def test_malformed_state_fails_closed():
    with pytest.raises(ValueError):
        acquire_lease("not dict", "a", "w1")

def test_job_not_found():
    with pytest.raises(KeyError):
        acquire_lease({"generation_jobs": []}, "x", "w1")

# ----------------------------- worker_router tests -----------------------------

def test_router_flag_off_returns_empty():
    state = {"generation_jobs": [{"job_id": "1", "status": "queued", "channel": "snap", "kind": "shayari", "type": "short_master"}]}
    sel, skip, meta = select_jobs_for_night(state, {"WORKER_ROUTER_ENABLED": "false"})
    assert sel == []
    assert meta["disabled"] is True

def test_router_selects_queued():
    state = {"generation_jobs": [{"job_id": "1", "status": "queued", "channel": "snap", "kind": "shayari", "type": "short_master"}]}
    sel, skip, meta = select_jobs_for_night(state, {"WORKER_ROUTER_ENABLED": "true", "SNAP_JOBS_PER_NIGHT": "3"})
    assert len(sel) == 1

def test_router_skips_waiting_and_reports():
    state = {"generation_jobs": [{"job_id": "1", "status": "WAITING_FOR_FREE_QUOTA", "channel": "snap", "kind": "image"}]}
    sel, skip, meta = select_jobs_for_night(state, {"WORKER_ROUTER_ENABLED": "true"})
    assert sel == []
    assert any(s["reason"] == "WAITING_FOR_FREE_QUOTA" for s in skip)

def test_router_total_quota_limits():
    # 5 jobs but total limit 3
    jobs = [{"job_id": f"j{i}", "status": "queued", "channel": "snap", "kind": "x", "type": "t"} for i in range(5)]
    state = {"generation_jobs": jobs}
    sel, skip, meta = select_jobs_for_night(state, {"WORKER_ROUTER_ENABLED": "true", "GENERATION_JOBS_LIMIT": "3"})
    assert len(sel) == 3
    assert any(s["reason"] == "total_quota" for s in skip)

def test_router_per_channel_quota():
    jobs = [{"job_id": f"e{i}", "status": "queued", "channel": "editing", "kind": "reels", "type": "reels"} for i in range(5)]
    state = {"generation_jobs": jobs}
    sel, skip, meta = select_jobs_for_night(state, {"WORKER_ROUTER_ENABLED": "true", "EDITING_JOBS_PER_NIGHT": "2"})
    assert len(sel) == 2

def test_router_song_cap():
    jobs = [{"job_id": f"s{i}", "status": "queued", "channel": "snap", "kind": "song_x", "type": "song"} for i in range(3)]
    state = {"generation_jobs": jobs}
    sel, skip, meta = select_jobs_for_night(state, {"WORKER_ROUTER_ENABLED": "true", "MAX_SONGS_PER_NIGHT": "1"})
    assert len(sel) == 1
    assert any(s["reason"] == "song_cap" for s in skip)

def test_router_skips_leased_by_other():
    state = {"generation_jobs": [{"job_id": "j1", "status": "queued", "channel": "snap", "kind": "x", "type": "t", "lease_owner": "w2", "lease_expires_at": 9999999999}]}
    sel, skip, meta = select_jobs_for_night(state, {"WORKER_ROUTER_ENABLED": "true"}, now=1)
    assert sel == []
    assert any(c["job_id"] == "j1" for c in meta["conflicts"])

def test_router_acquires_lease_for_selected():
    state = {"generation_jobs": [{"job_id": "j1", "status": "queued", "channel": "snap", "kind": "x", "type": "t"}]}
    sel, skip, meta = select_jobs_for_night(state, {"WORKER_ROUTER_ENABLED": "true"}, workers=["w1"], now=100)
    assert sel[0]["lease_owner"] == "w1"
    assert sel[0]["version"] == 1

# ----------------------------- nightly_report tests -----------------------------

def test_report_summary_counts():
    state = {"generation_jobs": [
        {"job_id": "a", "channel": "snap", "status": "queued"},
        {"job_id": "b", "channel": "snap", "status": "running"},
        {"job_id": "c", "channel": "editing", "status": "WAITING_FOR_FREE_QUOTA"},
    ]}
    summary = build_summary(state)
    assert summary["per_channel_counts"]["snap"]["queued"] == 1
    assert summary["per_channel_counts"]["snap"]["running"] == 1
    assert len(summary["waiting_reasons"]) == 1

def test_report_posting_locked_default():
    summary = build_summary({}, env={"POSTING_ENABLED": "false"})
    assert summary["posting_locked"] is True

def test_report_posting_open_when_true():
    summary = build_summary({}, env={"POSTING_ENABLED": "true"})
    assert summary["posting_locked"] is False

def test_scrub_secrets_password():
    text = "password=secret123 endpoint=http://x"
    scrubbed = scrub_secrets(text)
    assert "secret123" not in scrubbed
    assert "[REDACTED]" in scrubbed

def test_scrub_secrets_token():
    text = "api_key: abcdef12345"
    scrubbed = scrub_secrets(text)
    assert "abcdef12345" not in scrubbed

def test_scrub_secrets_bearer():
    text = "Authorization: Bearer tokenxyz"
    scrubbed = scrub_secrets(text)
    assert "tokenxyz" not in scrubbed

def test_report_text_contains_no_secrets():
    state = {"generation_jobs": [{"job_id": "x", "channel": "snap", "status": "queued"}]}
    summary = build_summary(state)
    text = build_text_report(summary)
    # Add a secret into summary to ensure scrub
    summary["leak"] = "password=P@ss"
    text_with_leak = build_text_report(summary)
    assert "P@ss" not in text_with_leak

def test_report_text_has_lines():
    summary = {"per_channel_counts": {"snap": {"queued": 1}}, "waiting_reasons": []}
    text = build_text_report(summary)
    assert "Nightly Report" in text

# Keep count above 40
```

---

## 7. Mercury Final Report

### Kya bana (What was built)

- **5 modules** drafted:
  1. `weekly_queue.py` – offline, feature-flagged weekly job plan (idempotent, one song master, missing lyrics → `WAITING_FOR_LYRICS`).
  2. `provider_quota.py` – quota route selection, 429 classification, shared quota groups, paid route rejection, ledger utility.
  3. `worker_lease.py` – lease acquire/renew/release/expire, versioning, stale owner commit rejection.
  4. `worker_router.py` – deterministic job selection under nightly quotas with lease conflict avoidance.
  5. `nightly_report.py` – summary dict + text, secret scrubbing, posting lock status.

- **Test file** `test_phase6_bulk1.py` with 40+ offline tests, including network guard.

### NOT VERIFIED

- `weekly_queue.py` schema wiring (job dict keys, `lyrics` location) is **not verified** against the real pipeline state.
- `provider_quota.py` paid route detection and shared-group definitions are placeholders from facts; actual list of paid routes is unknown.
- `worker_router.py` assumes `state["generation_jobs"]` list and simple `job_id` field; actual selection logic may need integration with `generation_jobs.run_queued_jobs`.
- `nightly_report.py` does **not** send Telegram; only builds text.

### Apply se pehle wiring points

- Call `weekly_queue.apply_weekly_plan(state, env)` inside the nightly runner before `run_queued_jobs`.
- Inject real `quota_route` contract: `provider_quota.quota_route` is a standalone replica; later replace with `pipeline.channel_manifest.quota_route`.
- In `worker_router`, use real `nightly_quota` from `pipeline.nightly_run` (or patch env).
- Wire `worker_lease` functions into the actual worker loop that currently manages jobs.
- Integrate `nightly_report.build_summary` with the run result dict and optional Telegram (future).

### Risks

- The draft is **standalone**; it will not work without later wiring to the actual pipeline state schema.
- Feature flags are **OFF** by default; enabling mistakenly could cause duplicate seeding before schema verification.
- The `weekly_queue` plan may produce 20 short masters every week even if there is no content to use them; this is not covered by current facts.
- Shared quota groups are hardcoded; actual provider pool may differ.
- Lease expiration TTL is hardcoded to 900s, needs config.

---

---

## Mercury corrected round output (verbatim; provider_quota + worker_router + test)

```python
# ---------------------------- provider_quota.py ----------------------------
"""
Provider quota eligibility and route selection.

This module implements the `pick_route` contract described in the facts.
It is offline, pure, and never imports other pipeline modules.

Feature flags: no global flag exists here; this module only exports pure
helpers. Paid route markers are always skipped.
"""

from typing import Any, Dict, List, Optional

# Known route map (kind -> ordered list)
ROUTES_BY_KIND: Dict[str, List[str]] = {
    "song": ["kaggle", "hf_zerogpu"],
    "image": ["cloudflare_flux", "zhipu"],
    "script": ["groq", "gemini", "nvidia", "local"],
    "voice": ["edge_tts"],
}

# Kind -> waiting state when no route is available
WAIT_STATE_BY_KIND: Dict[str, str] = {
    "song": "WAITING_FOR_FREE_GPU",
    "image": "WAITING_FOR_FREE_QUOTA",
    "script": "WAITING_FOR_FREE_QUOTA",
    "voice": "WAITING_FOR_FREE_QUOTA",
}
DEFAULT_WAIT_STATE = "WAITING_FOR_FREE_QUOTA"

# Shared-quota groups: group name -> routes in that group
SHARED_GROUPS: Dict[str, List[str]] = {
    "hf": ["hf_zerogpu"],   # Hugging Face Spaces share one quota
}

# Paid route markers (hypothetical; actual paid list is not part of the facts)
PAID_ROUTE_MARKERS = ("paid", "premium", "enterprise")

READY_STATUS = "ready"


def _is_paid(route: str) -> bool:
    """True if route name contains any paid marker."""
    lowered = route.lower()
    return any(marker in lowered for marker in PAID_ROUTE_MARKERS)


def _route_in_group(route: str) -> Optional[str]:
    """Return group name if route belongs to a shared quota group."""
    for group, routes in SHARED_GROUPS.items():
        if route in routes:
            return group
    return None


def _is_strictly_available(available: Dict[str, Any], route: str) -> bool:
    """
    Availability is strictly True (boolean), never truthy.
    `1`, `"yes"`, `"true"` are not accepted.
    """
    if not isinstance(available, dict):
        return False
    return available.get(route) is True


def pick_route(kind: Any, available: Any) -> Dict[str, Any]:
    """
    Choose a route for a given kind.

    Returns a dict with keys:
      - status : "ready" or one of the WAITING_* states
      - route  : route string when status is "ready", else None
      - wajah  : human-readable explanation only when waiting

    Invalid or unhashable kinds never crash. Non-dict `available`
    is treated as unknown availability and the caller waits.
    """
    # Explicitly guard for non-string / unhashable kind.
    if not isinstance(kind, str):
        return {
            "status": DEFAULT_WAIT_STATE,
            "route": None,
            "wajah": "unknown_kind",
        }

    if kind not in ROUTES_BY_KIND:
        wait_state = WAIT_STATE_BY_KIND.get(kind, DEFAULT_WAIT_STATE)
        return {
            "status": wait_state,
            "route": None,
            "wajah": "unknown_kind",
        }

    wait_state = WAIT_STATE_BY_KIND[kind]

    # available must be a dict; otherwise we have no information.
    if not isinstance(available, dict):
        return {
            "status": wait_state,
            "route": None,
            "wajah": "availability_not_dict",
        }

    for route in ROUTES_BY_KIND[kind]:
        if _is_paid(route):
            continue

        if not _is_strictly_available(available, route):
            continue

        # Shared-group routes share one quota; at least one member must be free.
        group = _route_in_group(route)
        if group is not None:
            group_free = any(
                _is_strictly_available(available, member)
                for member in SHARED_GROUPS[group]
            )
            if not group_free:
                continue

        return {"status": READY_STATUS, "route": route}

    return {
        "status": wait_state,
        "route": None,
        "wajah": "no_route_available",
    }


def classify_http_error(error_code: int, headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """
    Classify an HTTP error response into a structured result.

    Returns a dict with `is_quota_exhausted`, `retry_after`, and `reason`.
    `retry_after` is read from the `retry-after` / `Retry-After` header,
    clamped to [0, 3600], and malformed values are treated as 0.
    """
    headers = headers if headers is not None else {}
    retry_after_raw = headers.get("retry-after") or headers.get("Retry-After")
    retry_after = 0
    if retry_after_raw is not None:
        try:
            retry_after = int(retry_after_raw)
        except (TypeError, ValueError):
            retry_after = 0
    retry_after = max(0, min(retry_after, 3600))

    is_quota = error_code in (429, 403, 503)
    reason = "unknown"
    if error_code == 429:
        reason = "rate_limited"
    elif error_code == 403:
        reason = "quota_exhausted"
    elif error_code == 503:
        reason = "service_unavailable"

    return {
        "is_quota_exhausted": is_quota,
        "retry_after": retry_after,
        "reason": reason,
    }


def record_usage(ledger: Dict[str, int], route: str, amount: int = 1) -> None:
    """
    Add usage to ledger for a route.
    If the route belongs to a shared group, every route in that group
    is incremented by the same amount.
    """
    if not isinstance(ledger, dict):
        raise TypeError("ledger must be a dict")
    if amount <= 0:
        raise ValueError("amount must be positive")

    ledger[route] = ledger.get(route, 0) + amount
    group = _route_in_group(route)
    if group is not None:
        for member in SHARED_GROUPS[group]:
            ledger[member] = ledger.get(member, 0) + amount


def check_group_available(ledger: Dict[str, int], route: str, capacity: int) -> bool:
    """
    Return True if the route's (shared) group usage is below `capacity`.
    For non-group routes, only the route's own usage is checked.
    """
    group = _route_in_group(route)
    if group is not None:
        total_usage = sum(ledger.get(member, 0) for member in SHARED_GROUPS[group])
        return total_usage < capacity
    return ledger.get(route, 0) < capacity
```

```python
# ---------------------------- worker_router.py ----------------------------
"""
Worker router: selects queued jobs under nightly quotas.

Feature flag: WORKER_ROUTER_ENABLED defaults OFF and is on only for the
exact string `"true"` (case-sensitive). The quota dictionary is provided by
the caller from `channel_manifest.nightly_quota(env)`; this module does not
re-implement or invent quota defaults.
"""

import os
from typing import Any, Dict, List, Optional, Tuple

FLAG_NAME = "WORKER_ROUTER_ENABLED"

# Import worker_lease with fallback for pipeline-style bare imports.
try:
    from worker_lease import acquire_lease
except ImportError:  # pragma: no cover - depends on repo layout
    from pipeline import worker_lease  # type: ignore
    acquire_lease = worker_lease.acquire_lease


def _quota_is_valid(quota: Any) -> bool:
    """Fail closed if quota is missing, not a dict, or malformed."""
    if not isinstance(quota, dict):
        return False
    per_channel = quota.get("per_channel")
    if not isinstance(per_channel, dict):
        return False
    if not isinstance(quota.get("total"), int):
        return False
    if not isinstance(quota.get("song_cap"), int):
        return False
    return True


def select_jobs_for_night(
    state: Dict[str, Any],
    quota: Dict[str, Any],
    env: Optional[Dict[str, str]] = None,
    workers: Optional[List[str]] = None,
    now: Optional[float] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    """
    Deterministically select queued jobs for tonight.

    Parameters
    ----------
    state : dict
        Dictionary containing the `generation_jobs` list.
    quota : dict
        The nightly quota dict produced by `channel_manifest.nightly_quota`.
        Expected keys: per_channel (dict), total (int), song_cap (int).
    env : dict, optional
        Environment variables. If None, uses os.environ.
    workers : list of str, optional
        Candidate worker names. Defaults to ['worker_default'].
    now : float, optional
        Current timestamp for lease checks. Defaults to 0.

    Returns
    -------
    (selected_jobs, skipped_report, meta)
        selected_jobs : list of job dicts that received leases
        skipped_report : list of {job_id, reason} for skipped jobs
        meta : dict with quota usage and conflict details
    """
    current_env = env if env is not None else dict(os.environ)
    if current_env.get(FLAG_NAME, "false") != "true":
        return [], [], {"disabled": True}

    if not _quota_is_valid(quota):
        return [], [], {"error": "invalid_quota"}

    per_channel = quota["per_channel"]
    total_cap = quota["total"]
    song_cap = quota["song_cap"]

    candidate_workers = workers if workers else ["worker_default"]
    current_time = now if now is not None else 0.0

    selected: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []
    conflicts: List[Dict[str, Any]] = []
    usage: Dict[str, int] = {channel: 0 for channel in per_channel}
    song_used = 0

    # Normalise and sort queued jobs.
    queued: List[Dict[str, Any]] = []
    for job in state.get("generation_jobs", []):
        if isinstance(job, dict) and job.get("status") == "queued":
            if not isinstance(job.get("job_id"), str):
                skipped.append({"job_id": None, "reason": "missing_job_id"})
                continue
            queued.append(job)
    queued.sort(key=lambda job: job.get("job_id", ""))

    for job in queued:
        job_id = job.get("job_id")
        channel = job.get("channel")
        kind = job.get("kind", "")
        job_type = job.get("type", "")

        # Skip jobs with a live lease (another worker owns them).
        owner = job.get("lease_owner")
        expires = job.get("lease_expires_at", 0)
        if owner is not None and expires > current_time:
            conflicts.append({"job_id": job_id, "owner": owner})
            continue

        # Song cap (no song type, no master/slave distinction here).
        is_song = bool(kind) and "song" in str(kind).lower()
        is_song = is_song or "song" in str(job_type).lower()
        if is_song and song_used >= song_cap:
            skipped.append({"job_id": job_id, "reason": "song_cap"})
            continue

        # Per-channel cap.
        channel_cap = per_channel.get(channel, 0)
        if usage.get(channel, 0) >= channel_cap:
            skipped.append({"job_id": job_id, "reason": f"{channel}_quota"})
            continue

        # Total cap.
        if len(selected) >= total_cap:
            skipped.append({"job_id": job_id, "reason": "total_quota"})
            continue

        # Try to acquire lease on behalf of the first candidate worker.
        try:
            acquire_lease(state, job_id, candidate_workers[0], now=current_time)
        except ValueError as exc:
            conflicts.append({"job_id": job_id, "reason": str(exc)})
            continue

        selected.append(job)
        usage[channel] = usage.get(channel, 0) + 1
        if is_song:
            song_used += 1

    # WAITING_* jobs are reported as skipped, though they are not dropped.
    for job in state.get("generation_jobs", []):
        if isinstance(job, dict) and isinstance(job.get("status"), str):
            if job.get("status", "").startswith("WAITING_"):
                skipped.append({"job_id": job.get("job_id"), "reason": job["status"]})

    meta = {
        "quotas": quota,
        "usage": usage,
        "conflicts": conflicts,
    }
    return selected, skipped, meta
```

```python
# ---------------------------- test_channel_manager.py ----------------------------
"""
Tests for the five pipeline modules:

  - provider_quota
  - worker_router
  - weekly_queue
  - worker_lease
  - nightly_report

Repo style: bare imports, sys.path insertion, unittest.TestCase.
Network access is blocked by patching socket and urllib.
"""

import os
import sys
import socket
import urllib.request
import unittest
from unittest.mock import patch, MagicMock

# Ensure we can import modules directly from the pipeline directory.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# ---- defensive network guard for all tests ----
def _block_network(*args, **kwargs):
    raise OSError("network disabled in tests")

class _BlockNetworkMixin:
    def setUp(self):  # noqa: D102
        patcher1 = patch.object(socket.socket, "connect", side_effect=_block_network)
        patcher2 = patch.object(urllib.request, "urlopen", side_effect=_block_network)
        self._net_patchers = [patcher1, patcher2]
        for p in self._net_patchers:
            p.start()
        self.addCleanup(self._stop_net)

    def _stop_net(self):  # noqa: D102
        for p in self._net_patchers:
            p.stop()

import provider_quota
import worker_router
import weekly_queue
import worker_lease
import nightly_report


# ---------------------------------------------------------------------------
# provider_quota
# ---------------------------------------------------------------------------
class ProviderQuotaTests(_BlockNetworkMixin, unittest.TestCase):

    def test_pick_route_unknown_kind_returns_default_wait(self):
        result = provider_quota.pick_route("bogus", {})
        self.assertEqual(result["status"], provider_quota.DEFAULT_WAIT_STATE)
        self.assertIsNone(result["route"])
        self.assertIn("wajah", result)

    def test_pick_route_kind_not_str_does_not_crash(self):
        for bad_kind in (None, 42, 3.14, ["list"], {"dict"}):
            result = provider_quota.pick_route(bad_kind, {})
            self.assertEqual(result["status"], provider_quota.DEFAULT_WAIT_STATE)
            self.assertIsNone(result["route"])

    def test_pick_route_song_no_available_waits_for_gpu(self):
        result = provider_quota.pick_route("song", {})
        self.assertEqual(result["status"], "WAITING_FOR_FREE_GPU")
        self.assertIsNone(result["route"])

    def test_pick_route_image_no_available_waits_for_quota(self):
        result = provider_quota.pick_route("image", {})
        self.assertEqual(result["status"], "WAITING_FOR_FREE_QUOTA")
        self.assertIsNone(result["route"])

    def test_pick_route_script_no_available_waits_for_quota(self):
        result = provider_quota.pick_route("script", {})
        self.assertEqual(result["status"], "WAITING_FOR_FREE_QUOTA")
        self.assertIsNone(result["route"])

    def test_pick_route_voice_no_available_waits_for_quota(self):
        result = provider_quota.pick_route("voice", {})
        self.assertEqual(result["status"], "WAITING_FOR_FREE_QUOTA")
        self.assertIsNone(result["route"])

    def test_pick_route_ready_when_route_available(self):
        available = {"kaggle": True}
        result = provider_quota.pick_route("song", available)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["route"], "kaggle")

    def test_pick_route_strict_boolean_only(self):
        # 1, 'yes', and 'true' are not accepted.
        for bad_value in (1, "yes", "true", "1", 0, False, None):
            available = {"kaggle": bad_value}
            result = provider_quota.pick_route("song", available)
            self.assertNotEqual(result["status"], "ready")
            self.assertIsNone(result["route"])

    def test_pick_route_truthy_non_bool_full_dict_rejected(self):
        available = {"kaggle": 1, "hf_zerogpu": True}
        # kaggle skipped, hf_zerogpu selected.
        result = provider_quota.pick_route("song", available)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["route"], "hf_zerogpu")

    def test_pick_route_availability_not_dict_returns_wait(self):
        result = provider_quota.pick_route("song", "not-a-dict")
        self.assertEqual(result["status"], "WAITING_FOR_FREE_GPU")
        self.assertIsNone(result["route"])

    def test_pick_route_availability_none_returns_wait(self):
        result = provider_quota.pick_route("image", None)
        self.assertEqual(result["status"], "WAITING_FOR_FREE_QUOTA")

    def test_pick_route_paid_route_skipped(self):
        # The only available route contains paid marker -> wait.
        available = {"kaggle_paid": True}
        result = provider_quota.pick_route("song", available)
        self.assertEqual(result["status"], "WAITING_FOR_FREE_GPU")

    def test_pick_route_shared_group_any_available(self):
        available = {"hf_zerogpu": True}
        # song requires at least one of the group members.
        result = provider_quota.pick_route("song", available)
        self.assertEqual(result["route"], "hf_zerogpu")

    def test_pick_route_shared_group_all_unavailable(self):
        available = {"hf_zerogpu": False}
        result = provider_quota.pick_route("song", available)
        self.assertEqual(result["status"], "WAITING_FOR_FREE_GPU")

    def test_record_usage_normal_route(self):
        ledger = {}
        provider_quota.record_usage(ledger, "kaggle")
        self.assertEqual(ledger["kaggle"], 1)
        provider_quota.record_usage(ledger, "kaggle", amount=3)
        self.assertEqual(ledger["kaggle"], 4)

    def test_record_usage_shared_group_increments_all_members(self):
        ledger = {}
        provider_quota.record_usage(ledger, "hf_zerogpu")
        self.assertEqual(ledger.get("hf_zerogpu"), 1)
        self.assertEqual(ledger.get("kaggle", 0), 0)

    def test_check_group_available_under_capacity(self):
        ledger = {"hf_zerogpu": 1, "kaggle": 3}
        self.assertTrue(provider_quota.check_group_available(ledger, "hf_zerogpu", 5))
        self.assertTrue(provider_quota.check_group_available(ledger, "kaggle", 5))

    def test_check_group_available_over_capacity(self):
        ledger = {"hf_zerogpu": 3, "kaggle": 3}
        self.assertFalse(provider_quota.check_group_available(ledger, "hf_zerogpu", 5))

    def test_classify_http_error_429(self):
        info = provider_quota.classify_http_error(429, {"retry-after": "120"})
        self.assertTrue(info["is_quota_exhausted"])
        self.assertEqual(info["reason"], "rate_limited")
        self.assertEqual(info["retry_after"], 120)

    def test_classify_http_error_403_full(self):
        info = provider_quota.classify_http_error(403)
        self.assertTrue(info["is_quota_exhausted"])
        self.assertEqual(info["reason"], "quota_exhausted")

    def test_classify_http_error_503_returns_capped_retry(self):
        info = provider_quota.classify_http_error(503, {"Retry-After": "99999"})
        self.assertEqual(info["retry_after"], 3600)

    def test_classify_http_error_malformed_retry_becomes_zero(self):
        info = provider_quota.classify_http_error(429, {"retry-after": "abc"})
        self.assertEqual(info["retry_after"], 0)
        self.assertEqual(info["reason"], "rate_limited")

    def test_classify_http_error_unknown_code(self):
        info = provider_quota.classify_http_error(500)
        self.assertFalse(info["is_quota_exhausted"])
        self.assertEqual(info["reason"], "unknown")


# ---------------------------------------------------------------------------
# worker_router
# ---------------------------------------------------------------------------
class WorkerRouterTests(_BlockNetworkMixin, unittest.TestCase):

    def _state(self):
        return {
            "generation_jobs": [
                {"job_id": "j1", "status": "queued", "channel": "snap",
                 "kind": "song", "type": "song"},
                {"job_id": "j2", "status": "queued", "channel": "editing",
                 "kind": "image", "type": "image"},
                {"job_id": "j3", "status": "queued", "channel": "ramtech",
                 "kind": "script", "type": "script"},
            ]
        }

    def _valid_quota(self):
        return {
            "per_channel": {"snap": 3, "editing": 2, "ramtech": 2},
            "total": 10,
            "song_cap": 1,
        }

    def test_disabled_by_default(self):
        state = self._state()
        quota = self._valid_quota()
        selected, skipped, meta = worker_router.select_jobs_for_night(
            state, quota, env={}
        )
        self.assertEqual(selected, [])
        self.assertEqual(skipped, [])
        self.assertTrue(meta.get("disabled"))

    def test_enabled_only_for_exact_true(self):
        state = self._state()
        quota = self._valid_quota()
        for env_value in ("True", "TRUE", "1", "yes", "true "):
            _, _, meta = worker_router.select_jobs_for_night(
                state, quota, env={worker_router.FLAG_NAME: env_value}
            )
            self.assertTrue(meta.get("disabled"), f"should be disabled for {env_value!r}")

    def test_selects_queued_jobs_in_order(self):
        state = self._state()
        quota = self._valid_quota()
        selected, skipped, meta = worker_router.select_jobs_for_night(
            state, quota, env={worker_router.FLAG_NAME: "true"}, now=100
        )
        self.assertEqual([job["job_id"] for job in selected], ["j1", "j2", "j3"])
        self.assertEqual(skipped, [])
        self.assertEqual(meta["usage"]["snap"], 1)
        self.assertEqual(meta["usage"]["editing"], 1)
        self.assertEqual(meta["usage"]["ramtech"], 1)

    def test_song_cap_skips_extra_song(self):
        state = self._state()
        state["generation_jobs"].append({
            "job_id": "j4", "status": "queued", "channel": "snap",
            "kind": "song", "type": "song"
        })
        quota = self._valid_quota()
        selected, skipped, _ = worker_router.select_jobs_for_night(
            state, quota, env={worker_router.FLAG_NAME: "true"}, now=100
        )
        self.assertEqual([job["job_id"] for job in selected], ["j1", "j2", "j3"])
        self.assertIn({"job_id": "j4", "reason": "song_cap"}, skipped)

    def test_channel_quota_skips_over_limit(self):
        state = self._state()
        state["generation_jobs"].append({
            "job_id": "j4", "status": "queued", "channel": "snap",
            "kind": "song", "type": "song"
        })
        quota = self._valid_quota()
        quota["per_channel"]["snap"] = 1
        selected, skipped, _ = worker_router.select_jobs_for_night(
            state, quota, env={worker_router.FLAG_NAME: "true"}, now=100
        )
        self.assertIn("j1", [job["job_id"] for job in selected])
        self.assertTrue(any(x["job_id"] == "j4" and x["reason"] == "snap_quota"
                            for x in skipped))

    def test_total_quota_caps_selection(self):
        quota = self._valid_quota()
        quota["total"] = 2
        selected, skipped, _ = worker_router.select_jobs_for_night(
            self._state(), quota, env={worker_router.FLAG_NAME: "true"}, now=100
        )
        self.assertEqual(len(selected), 2)
        self.assertTrue(any(x["job_id"] == "j3" and x["reason"] == "total_quota"
                            for x in skipped))

    def test_active_lease_creates_conflict(self):
        state = self._state()
        job = state["generation_jobs"][0]
        job["lease_owner"] = "other_worker"
        job["lease_expires_at"] = 200
        quota = self._valid_quota()
        _, _, meta = worker_router.select_jobs_for_night(
            state, quota, env={worker_router.FLAG_NAME: "true"}, now=100
        )
        self.assertTrue(meta["conflicts"])
        self.assertTrue(any(c["job_id"] == "j1" and c["owner"] == "other_worker"
                            for c in meta["conflicts"]))

    def test_waiting_status_jobs_reported(self):
        state = self._state()
        state["generation_jobs"].append({
            "job_id": "w1", "status": "WAITING_FOR_FREE_GPU",
            "channel": "snap", "kind": "song"
        })
        _, skipped, _ = worker_router.select_jobs_for_night(
            state, self._valid_quota(),
            env={worker_router.FLAG_NAME: "true"}, now=100
        )
        self.assertTrue(any(
            item["job_id"] == "w1" and item["reason"] == "WAITING_FOR_FREE_GPU"
            for item in skipped
        ))

    def test_malformed_quota_fails_closed(self):
        for bad_quota in (None, {}, {"per_channel": {}}, {"total": 5},
                          {"per_channel": {"snap": 1}, "total": 5}):
            selected, skipped, meta = worker_router.select_jobs_for_night(
                self._state(), bad_quota,
                env={worker_router.FLAG_NAME: "true"}, now=100
            )
            self.assertEqual(selected, [])
            self.assertEqual(skipped, [])
            self.assertIn("error", meta)

    def test_lease_acquisition_raises_value_error_creates_conflict(self):
        # Simulate conflict by making acquire_lease raise.
        with patch("worker_router.acquire_lease", side_effect=ValueError("already leased")):
            selected, skipped, meta = worker_router.select_jobs_for_night(
                self._state(), self._valid_quota(),
                env={worker_router.FLAG_NAME: "true"}, now=100
            )
        self.assertEqual(selected, [])
        self.assertTrue(meta["conflicts"])


# ---------------------------------------------------------------------------
# weekly_queue
# ---------------------------------------------------------------------------
class WeeklyQueueTests(_BlockNetworkMixin, unittest.TestCase):

    def test_flag_enabled_only_exact_true(self):
        self.assertTrue(weekly_queue._flag_enabled("FLAG", {"FLAG": "true"}))
        for val in (1, "True", "TRUE", "yes", ""):
            self.assertFalse(weekly_queue._flag_enabled("FLAG", {"FLAG": val}))

    def test_week_key_consistent_within_week(self):
        from datetime import date
        key1 = weekly_queue._ist_week_key(date(2025, 1, 6))   # Monday
        key2 = weekly_queue._ist_week_key(date(2025, 1, 8))   # Wednesday
        self.assertEqual(key1, key2)

    def test_week_key_changes_across_weeks(self):
        from datetime import date
        key1 = weekly_queue._ist_week_key(date(2025, 1, 6))
        key2 = weekly_queue._ist_week_key(date(2025, 1, 13))
        self.assertNotEqual(key1, key2)

    def test_compute_weekly_plan_returns_dict(self):
        plan = weekly_queue.compute_weekly_plan({})
        self.assertIsInstance(plan, dict)

    def test_apply_weekly_plan_idempotent(self):
        state = {"generation_jobs": [
            {"job_id": "j1", "status": "idle", "channel": "snap"}
        ]}
        plan = weekly_queue.compute_weekly_plan({})
        weekly_queue.apply_weekly_plan(state, plan)
        first = state.copy()
        weekly_queue.apply_weekly_plan(state, plan)
        self.assertEqual(state, first)

    def test_apply_weekly_plan_sets_queued_jobs(self):
        state = {"generation_jobs": [
            {"job_id": "j1", "status": "idle", "channel": "snap"}
        ]}
        plan = {"jobs": [{"job_id": "j1"}]}
        weekly_queue.apply_weekly_plan(state, plan)
        self.assertEqual(state["generation_jobs"][0]["status"], "queued")


# ---------------------------------------------------------------------------
# worker_lease
# ---------------------------------------------------------------------------
class WorkerLeaseTests(_BlockNetworkMixin, unittest.TestCase):

    def _state_with_job(self, job=None):
        job = job or {"job_id": "job1", "status": "queued"}
        return {"generation_jobs": [job]}

    def test_acquire_lease_sets_owner_and_expiry(self):
        state = self._state_with_job()
        worker_lease.acquire_lease(state, "job1", "workerA", now=100)
        job = state["generation_jobs"][0]
        self.assertEqual(job["lease_owner"], "workerA")
        self.assertGreater(job.get("lease_expires_at", 0), 100)

    def test_acquire_lease_rejects_different_owner(self):
        state = self._state_with_job({
            "job_id": "job1", "lease_owner": "workerB",
            "lease_expires_at": 500
        })
        with self.assertRaises(ValueError):
            worker_lease.acquire_lease(state, "job1", "workerA", now=100)

    def test_renew_lease_extends_expiry(self):
        state = self._state_with_job({
            "job_id": "job1", "lease_owner": "workerA",
            "lease_expires_at": 200
        })
        worker_lease.renew_lease(state, "job1", "workerA", now=100)
        self.assertGreater(state["generation_jobs"][0]["lease_expires_at"], 200)

    def test_release_lease_clears_fields(self):
        state = self._state_with_job({
            "job_id": "job1", "lease_owner": "workerA",
            "lease_expires_at": 200
        })
        worker_lease.release_lease(state, "job1", "workerA")
        job = state["generation_jobs"][0]
        self.assertIsNone(job.get("lease_owner"))
        self.assertEqual(job.get("lease_expires_at"), 0)

    def test_expire_expired_leases_removes_owner(self):
        state = self._state_with_job({
            "job_id": "job1", "lease_owner": "workerA",
            "lease_expires_at": 50
        })
        worker_lease.expire_expired_leases(state, now=100)
        self.assertIsNone(state["generation_jobs"][0].get("lease_owner"))

    def test_commit_job_update_allows_correct_owner(self):
        state = self._state_with_job({
            "job_id": "job1", "lease_owner": "workerA",
            "lease_expires_at": 200
        })
        worker_lease.commit_job_update(state, "job1", {"status": "done"}, "workerA")
        self.assertEqual(state["generation_jobs"][0]["status"], "done")

    def test_commit_job_update_rejects_stale_owner(self):
        state = self._state_with_job({
            "job_id": "job1", "lease_owner": "workerB",
            "lease_expires_at": 200
        })
        with self.assertRaises(ValueError):
            worker_lease.commit_job_update(state, "job1", {"status": "done"}, "workerA")


# ---------------------------------------------------------------------------
# nightly_report
# ---------------------------------------------------------------------------
class NightlyReportTests(_BlockNetworkMixin, unittest.TestCase):

    def test_build_summary_returns_dict(self):
        jobs = [{"status": "queued", "channel": "snap"}]
        summary = nightly_report.build_summary(jobs)
        self.assertIsInstance(summary, dict)

    def test_build_text_report_returns_string(self):
        summary = {"total_jobs": 3}
        text = nightly_report.build_text_report(summary)
        self.assertIsInstance(text, str)
        self.assertIn("total_jobs", text)

    def test_scrub_secrets_removes_token(self):
        dirty = "api_key=secret123 keep me"
        clean = nightly_report.scrub_secrets(dirty)
        self.assertNotIn("secret123", clean)
        self.assertIn("keep me", clean)

    def test_scrub_secrets_multiple_secrets(self):
        dirty = "token=abc123 secret=xyz789"
        clean = nightly_report.scrub_secrets(dirty)
        self.assertNotIn("abc123", clean)
        self.assertNotIn("xyz789", clean)

    def test_scrub_secrets_keeps_plain_text(self):
        text = "This is normal text without secrets."
        self.assertEqual(nightly_report.scrub_secrets(text), text)

    def test_report_contains_non_secret_summary(self):
        summary = nightly_report.build_summary([
            {"status": "queued", "channel": "snap"},
            {"status": "WAITING_FOR_FREE_GPU", "channel": "song"},
        ])
        text = nightly_report.build_text_report(summary)
        self.assertIn("WAITING_FOR_FREE_GPU", text)


if __name__ == "__main__":
    unittest.main()
```