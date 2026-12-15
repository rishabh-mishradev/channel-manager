# pipeline/novelty_migration.py
"""
Owner-controlled novelty-ledger migration toolkit.

This module is **owner controlled only** – it is meant to be invoked by
project leads and never by regular service paths.  It deliberately refuses to
invent source text or evidence; every migrated event is stamped
`LEGACY_UNVERIFIED`.
"""

import copy
import uuid
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

NAMESPACE_MIGRATION = uuid.UUID("9c4b7a60-8d4e-11ee-a6a0-0aa5899e3f1a")

VALID_CHANNELS = frozenset({"snap", "editing", "ramtech"})

SIG_FIELDS = (
    "script_sig",
    "visual_sig",
    "audio_sig",
    "hook_sig",
    "topic_sig",
    "demo_sig",
    "cta_sig",
)

# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------


def _entry_sigs(entry: Dict[str, Any]) -> Tuple[Tuple[str, str], ...]:
    """Canonical ordered tuple of ``(field, value)`` sig pairs."""
    if not isinstance(entry, dict):  # Muse splice: non-dict entry crash rok
        return ()
    out = []
    for field in SIG_FIELDS:
        value = entry.get(field)
        if isinstance(value, str) and value.strip():
            out.append((field, value.strip()))
    return tuple(sorted(out))


def _entry_sig_map(entry: Dict[str, Any]) -> Dict[str, str]:
    """Plain dict mapping sig-field -> value (used for legible reporting)."""
    return dict(_entry_sigs(entry))


def _is_valid_channel(channel: Any) -> bool:
    return isinstance(channel, str) and channel in VALID_CHANNELS


def _is_invalid(entry: Any) -> bool:
    """True if entry cannot be processed at all (shape/channel/sig sanity)."""
    if not isinstance(entry, dict):
        return True
    if not _is_valid_channel(entry.get("channel")):
        return True
    if not _entry_sigs(entry):
        return True
    return False


def _event_id(channel: str, job_id: str, sig_set: Any) -> str:
    """Deterministic uuid5 for an event (import or conflict)."""
    raw = f"{channel}:{job_id}:" + ",".join(
        f"{k}={v}" for k, v in sorted(sig_set)
    )
    return str(uuid.uuid5(NAMESPACE_MIGRATION, raw))


# ---------------------------------------------------------------------------
# dry_run
# ---------------------------------------------------------------------------


def dry_run(state: Dict[str, Any], baseline_sha: str = "") -> Dict[str, Any]:
    """
    Produce a migration report **without mutating** ``state``.

    Counters and event proposals reflect the final would-be application.
    This function never touches the caller’s objects (deep-copy inside).
    """

    s = copy.deepcopy(state)

    report: Dict[str, Any] = {
        "source_record_count": 0,
        "imported_record_count": 0,
        "duplicate_record_count": 0,
        "invalid_record_count": 0,
        "unrecoverable_record_count": 0,
        "legacy_ramtech_count": 0,
        "conflicted_record_count": 0,
        "unmatched_asset_count": 0,
        "already_migrated_count": 0,
        "proposed_events": [],
        "baseline_sha": baseline_sha,
        "notes": [],
    }

    # ---- collect source rows -------------------------------------------------
    sources = []
    novelty_ledger = s.get("noveltyLedger") or []
    ramtech_ledger = s.get("ramtechLedger") or []

    for idx, ent in enumerate(novelty_ledger):
        sources.append((ent, "noveltyLedger", idx))
    report["legacy_ramtech_count"] = len(ramtech_ledger)
    for idx, ent in enumerate(ramtech_ledger):
        sources.append((ent, "ramtechLedger", idx))

    report["source_record_count"] = len(sources)

    # ---- existing event index -------------------------------------------------
    existing_events = s.get("noveltyEvents") or []
    existing_by_idem = {}
    for ev in existing_events:
        if isinstance(ev, dict) and ev.get("idempotency_key"):
            existing_by_idem[ev["idempotency_key"]] = ev

    seq_offset = max(
        (int(ev.get("seq", 0)) for ev in existing_events if isinstance(ev, dict)),
        default=-1,
    ) + 1

    # ---- generation_jobs asset index ------------------------------------------
    jobs_ids = None
    generation_jobs = s.get("generation_jobs")
    if isinstance(generation_jobs, list):
        jobs_ids = set()
        for job in generation_jobs:
            if not isinstance(job, dict):
                continue
            if "id" in job:
                jobs_ids.add(str(job["id"]))
            elif "job_id" in job:
                jobs_ids.add(str(job["job_id"]))

    if jobs_ids is None:
        report["notes"].append("NOT_VERIFIED")

    # ---- group entries by (channel, job_id) ------------------------------------
    # key -> list[(sig_set, entry, source_name, source_idx)]
    groups: Dict[Tuple[str, str], List[Any]] = {}

    for entry, src_name, src_idx in sources:
        if _is_invalid(entry):
            report["invalid_record_count"] += 1
            if not _entry_sigs(entry):
                report["unrecoverable_record_count"] += 1
            continue

        channel = entry["channel"]
        job_id = entry.get("job_id")
        if not isinstance(job_id, str) or not job_id:
            report["invalid_record_count"] += 1
            report["unrecoverable_record_count"] += 1
            continue

        key = (channel, job_id)
        sig_set = frozenset(_entry_sigs(entry))
        groups.setdefault(key, []).append((sig_set, entry, src_name, src_idx))

    # ---- process groups ---------------------------------------------------------
    proposed: List[Dict[str, Any]] = []

    # Sort for deterministic output even when source lists are unordered.
    for key in sorted(groups):
        channel, job_id = key
        idem_import = f"migration:{channel}:{job_id}"
        idem_conflict = f"migration-conflict:{channel}:{job_id}"

        # Skip entirely if an identical import key already made it.
        # (also covers idem_import collisions across sources)
        if idem_import in existing_by_idem:
            report["already_migrated_count"] += len(groups[key])
            continue

        first_sig_set = None
        seen_sig_sets = set()
        first_entry_of_group = groups[key][0][1]

        for sig_set, entry, _src, _idx in groups[key]:
            if first_sig_set is None:
                first_sig_set = sig_set
                first_entry_of_group = entry

            if sig_set not in seen_sig_sets:
                seen_sig_sets.add(sig_set)

                if sig_set == first_sig_set:
                    # ---- normal import candidate ----
                    proposed.append(
                        {
                            "event_type": "MIGRATION_IMPORTED",  # Muse splice: lifecycle key
                            "event_id": _event_id(channel, job_id, sig_set),
                            "idempotency_key": idem_import,
                            "channel": channel,
                            "job_id": job_id,
                            "fingerprint_version": "fp-legacy-v0",
                            "legacy_sigs": _entry_sig_map(entry),
                            "evidence": "LEGACY_UNVERIFIED",
                            "seq": seq_offset,
                        }
                    )
                    seq_offset += 1
                    report["imported_record_count"] += 1
                else:
                    # ---- conflict: same key, different sig set ----
                    proposed.append(
                        {
                            "event_type": "MIGRATION_CONFLICT",
                            "event_id": _event_id(channel, job_id, sig_set),
                            "idempotency_key": idem_conflict,
                            "channel": channel,
                            "job_id": job_id,
                            "fingerprint_version": "fp-legacy-v0",
                            "legacy_sigs": _entry_sig_map(first_entry_of_group),
                            "conflicting_sigs": _entry_sig_map(entry),
                            "evidence": "LEGACY_UNVERIFIED",
                            "seq": seq_offset,
                        }
                    )
                    seq_offset += 1
                    report["conflicted_record_count"] += 1
            else:
                report["duplicate_record_count"] += 1

    report["proposed_events"] = proposed

    # ---- unmatched asset count (import candidates only) -------------------------
    if jobs_ids is not None:
        unmatched = 0
        for ev in proposed:
            if ev.get("event_type") == "MIGRATION_CONFLICT":
                continue
            jid = ev.get("job_id")
            if jid is not None and jid not in jobs_ids:
                unmatched += 1
        report["unmatched_asset_count"] = unmatched

    return report


# ---------------------------------------------------------------------------
# apply_migration
# ---------------------------------------------------------------------------


def apply_migration(state: Dict[str, Any], report: Dict[str, Any]) -> Dict[str, Any]:
    """
    Owner-controlled application of a migration report.

    Appends ``report["proposed_events"]`` to ``state["noveltyEvents"]``,
    skipping events whose ``idempotency_key`` already exists.  The legacy
    ``noveltyLedger`` and ``ramtechLedger`` collections are preserved as-is.

    Returns ``{"ok": bool, "appended": int}``.
    """
    if not isinstance(report, dict) or not isinstance(report.get("proposed_events"), list):
        return {"ok": False, "appended": 0}

    state.setdefault("noveltyEvents", [])

    existing_keys = set()
    for ev in state["noveltyEvents"]:
        if isinstance(ev, dict) and ev.get("idempotency_key"):
            existing_keys.add(ev["idempotency_key"])

    appended = 0
    for ev in report["proposed_events"]:
        if not isinstance(ev, dict):
            continue
        key = ev.get("idempotency_key")
        if key and key in existing_keys:
            continue
        state["noveltyEvents"].append(copy.deepcopy(ev))
        if key:
            existing_keys.add(key)
        appended += 1

    return {"ok": True, "appended": appended}

