# pipeline/novelty_persistence.py
"""Persistence utilities for novelty tracking with Supabase-style CAS."""

import copy
from typing import Any, Dict, List

try:
    from .novelty_lifecycle import reserve
except ImportError:
    from novelty_lifecycle import reserve  # Muse splice: flat pipeline import


# ---------------------------------------------------------------------------
# Merge helpers
# ---------------------------------------------------------------------------

TERMINAL_STATUSES = {"RELEASED", "EXPIRED", "GENERATED", "FAILED"}


def _get_required_list(state: dict, key: str) -> list:
    """Return the list for `key`; raise ValueError if present but not a list."""
    if key not in state:
        return []
    val = state[key]
    if not isinstance(val, list):
        raise ValueError(f"'{key}' must be a list, got {type(val).__name__}")
    return val


def _merge_events(base: list, local: list, fresh: list) -> list:
    """Union by event_id; entries without event_id kept, deduped exact."""
    # Collect by id, tracking (seq, source_rank, entry)
    by_id: Dict[Any, tuple] = {}
    no_id: List[dict] = []

    for rank, src in enumerate((base, local, fresh)):
        for ev in src:
            eid = ev.get("event_id")
            if eid is None:
                no_id.append(ev)
                continue
            seq = ev.get("seq", float("-inf"))
            prev = by_id.get(eid)
            if prev is None or (seq, rank) > (prev[0], prev[1]):
                by_id[eid] = (seq, rank, ev)

    merged = [v[2] for v in by_id.values()]

    # Dedupe no_id entries (exact dict equality)
    seen = set()
    for ev in no_id:
        key = tuple(sorted((k, repr(v)) for k, v in ev.items()))
        if key not in seen:
            seen.add(key)
            merged.append(ev)

    # Order: seq, then event_id
    merged.sort(key=lambda e: (e.get("seq", float("inf")), e.get("event_id", "")))
    return merged


def _reservation_prefers(a: dict, b: dict) -> bool:
    """True if `a` should replace `b` by terminal status or lease_version."""
    a_term = a.get("status") in TERMINAL_STATUSES
    b_term = b.get("status") in TERMINAL_STATUSES
    if a_term != b_term:
        return a_term
    a_lv = a.get("lease_version", -1)
    b_lv = b.get("lease_version", -1)
    if a_lv != b_lv:
        return a_lv > b_lv
    return False


def _merge_reservations(base: list, local: list, fresh: list, notes: list) -> list:
    """Union by reservation_id; terminal beats non-terminal, then higher lease_version, tie fresh."""
    by_id: Dict[Any, dict] = {}

    for src_name, src in (("base", base), ("local", local), ("fresh", fresh)):
        for res in src:
            rid = res.get("reservation_id")
            if rid is None:
                continue
            existing = by_id.get(rid)
            if existing is None:
                by_id[rid] = res
                continue

            # Prefer new over existing
            if _reservation_prefers(res, existing):
                by_id[rid] = res
                notes.append(
                    f"noveltyReservations {rid}: replaced {existing.get('status')} -> {res.get('status')}"
                )
            elif not _reservation_prefers(existing, res):
                # tie on status and lease_version
                if src_name == "fresh":
                    by_id[rid] = res
                    notes.append(f"noveltyReservations {rid}: tie resolved from fresh")

    return list(by_id.values())


def _merge_ledger(base: list, local: list, fresh: list) -> list:
    """Union by (channel, job_id, sorted *_sig items); missing job_id kept, deduped exact."""
    # Entries with job_id: use highest source rank (0=base,1=local,2=fresh)
    by_key: Dict[tuple, tuple] = {}
    no_job: List[dict] = []

    for rank, src in enumerate((base, local, fresh)):
        for entry in src:
            if "job_id" not in entry:
                no_job.append(entry)
                continue
            channel = entry.get("channel", "")
            job_id = entry["job_id"]
            sig_items = tuple(sorted((k, v) for k, v in entry.items() if k.endswith("_sig")))
            key = (channel, job_id, sig_items)
            prev = by_key.get(key)
            if prev is None or rank >= prev[0]:
                by_key[key] = (rank, entry)

    merged = [v[1] for v in by_key.values()]

    # Dedupe no_job entries (exact dict equality)
    seen = set()
    for entry in no_job:
        key = tuple(sorted((k, repr(v)) for k, v in entry.items()))
        if key not in seen:
            seen.add(key)
            merged.append(entry)

    return merged


def merge_novelty_keys(base: dict, local: dict, fresh: dict, notes: list) -> dict:
    """
    Merge novelty-specific keys across base, local, and fresh states.

    Returns dict with keys 'noveltyLedger', 'noveltyEvents', 'noveltyReservations'.
    Raises ValueError if any of these keys is present but not a list.
    """
    # Fail closed on malformed input
    b_events = _get_required_list(base, "noveltyEvents")
    l_events = _get_required_list(local, "noveltyEvents")
    f_events = _get_required_list(fresh, "noveltyEvents")

    b_res = _get_required_list(base, "noveltyReservations")
    l_res = _get_required_list(local, "noveltyReservations")
    f_res = _get_required_list(fresh, "noveltyReservations")

    b_led = _get_required_list(base, "noveltyLedger")
    l_led = _get_required_list(local, "noveltyLedger")
    f_led = _get_required_list(fresh, "noveltyLedger")

    return {
        "noveltyEvents": _merge_events(b_events, l_events, f_events),
        "noveltyReservations": _merge_reservations(b_res, l_res, f_res, notes),
        "noveltyLedger": _merge_ledger(b_led, l_led, f_led),
    }


# ---------------------------------------------------------------------------
# CAS wrapper
# ---------------------------------------------------------------------------

def reserve_with_cas(
    client,
    channel: str,
    job_id: str,
    candidate_fp: str,
    now_iso: str,
    ttl_seconds: int = 3600,
    lease_owner: str = "nightly",
    max_attempts: int = 3,
) -> dict:
    """
    CAS loop around novelty_lifecycle.reserve().

    client must expose fetch() -> dict and upsert(state). Conflicts are caught
    by exception class name (SupabaseConflictError). All other errors block.
    """
    for attempt in range(1, max_attempts + 1):
        # 1. Fetch
        try:
            state = client.fetch()
        except Exception as exc:
            return {
                "ok": False,
                "status": "block",
                "verdict": "NOVELTY_CHECK_BLOCKED",
                "wajah": f"fetch failed: {exc}",
                "attempts": attempt,
            }
        if not isinstance(state, dict):
            return {
                "ok": False,
                "status": "block",
                "verdict": "NOVELTY_CHECK_BLOCKED",
                "wajah": "fetch did not return dict",
                "attempts": attempt,
            }

        # 2. Compute work (deep copy)
        work = copy.deepcopy(state)
        try:
            r = reserve(
                work,
                channel=channel,
                job_id=job_id,
                candidate_fp=candidate_fp,
                now_iso=now_iso,
                ttl_seconds=ttl_seconds,
                lease_owner=lease_owner,
            )
        except Exception as exc:
            return {
                "ok": False,
                "status": "block",
                "verdict": "NOVELTY_CHECK_BLOCKED",
                "wajah": f"reserve computation failed: {exc}",
                "attempts": attempt,
            }

        # 3. If reserve declined, return as-is without upsert
        if not r.get("ok"):
            return r

        # 4. Upsert with conflict detection
        try:
            client.upsert(work)
        except Exception as exc:
            if type(exc).__name__ == "SupabaseConflictError":
                continue  # retry
            return {
                "ok": False,
                "status": "block",
                "verdict": "NOVELTY_CHECK_BLOCKED",
                "wajah": f"unexpected upsert error: {exc}",
                "attempts": attempt,
            }

        # 5. Read-after-write verification
        try:
            state2 = client.fetch()
        except Exception as exc:
            return {
                "ok": False,
                "status": "block",
                "verdict": "NOVELTY_CHECK_BLOCKED",
                "wajah": f"read-after-write fetch failed: {exc}",
                "attempts": attempt,
            }

        reservation = r.get("reservation") or {}
        rid = reservation.get("reservation_id")
        if rid is None:
            return {
                "ok": False,
                "status": "block",
                "verdict": "NOVELTY_CHECK_BLOCKED",
                "wajah": "reservation missing id",
                "attempts": attempt,
            }

        reservations = state2.get("noveltyReservations", [])
        if not any(
            isinstance(x, dict) and x.get("reservation_id") == rid for x in reservations
        ):
            return {
                "ok": False,
                "status": "block",
                "verdict": "NOVELTY_CHECK_BLOCKED",
                "wajah": "read-after-write mismatch",
                "attempts": attempt,
            }

        return {"ok": True, "reservation": reservation, "attempts": attempt}

    return {
        "ok": False,
        "status": "hold",
        "verdict": "NOVELTY_CAS_CONFLICT",
        "wajah": "max attempts reached",
        "attempts": max_attempts,
    }


# ---------------------------------------------------------------------------
# SQL DRAFT: docs/PHASE3-SQL-DRAFT-15DEC.sql mein hai (additive,
# live NAHI chala — Rishabh SQL editor mein khud chalayega).
# Code abhi state JSON par hai, table padhta/likhta nahi.
