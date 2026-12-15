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
    current_env = env if isinstance(env, dict) else (
        dict(os.environ) if env is None else {})
    if current_env.get(FLAG_NAME, "false") != "true":
        return [], [], {"disabled": True}

    if not isinstance(state, dict):
        return [], [], {"error": "invalid_state"}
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
        if not isinstance(job, dict):
            continue
        # Asal shape: id + generation_status (legacy job_id/status bhi)
        _st = job.get("generation_status") or job.get("status")
        if _st == "queued":
            _jid = job.get("id") or job.get("job_id")
            if not isinstance(_jid, str) or not _jid:
                skipped.append({"job_id": None, "reason": "missing_job_id"})
                continue
            queued.append(job)
    queued.sort(key=lambda job: job.get("id") or job.get("job_id") or "")

    for job in queued:
        job_id = job.get("id") or job.get("job_id")
        channel = job.get("channel")
        kind = job.get("generation_kind") or job.get("kind", "")
        job_type = job.get("reel_kind") or job.get("type", "")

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
            _leased = acquire_lease(state, job_id, candidate_workers[0],
                                    now=current_time)
        except ValueError as exc:
            conflicts.append({"job_id": job_id, "reason": str(exc)})
            continue
        if _leased is None:  # lease fail = select nahi (fail-closed)
            conflicts.append({"job_id": job_id, "reason": "lease_failed"})
            continue

        selected.append(job)
        usage[channel] = usage.get(channel, 0) + 1
        if is_song:
            song_used += 1

    # WAITING_* jobs are reported as skipped, though they are not dropped.
    for job in state.get("generation_jobs", []):
        if isinstance(job, dict):
            _st = job.get("generation_status") or job.get("status")
            if isinstance(_st, str) and _st.startswith("WAITING_"):
                skipped.append({"job_id": job.get("id") or job.get("job_id"),
                                "reason": _st})

    meta = {
        "quotas": quota,
        "usage": usage,
        "conflicts": conflicts,
    }
    return selected, skipped, meta
