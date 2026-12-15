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
    if not isinstance(entry, dict):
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


def _is_valid_seq(value: Any) -> bool:
    """True if value is a non-negative int (and not a bool)."""
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _is_valid_idem_key(value: Any) -> bool:
    """True if value is a non-empty string usable as an idempotency key."""
    return isinstance(value, str) and bool(value)


# ---------------------------------------------------------------------------
# dry_run
# ---------------------------------------------------------------------------


def dry_run(state: Dict[str, Any], baseline_sha: str = "") -> Dict[str, Any]:
    """
    Produce a migration report **without mutating** ``state``.

    Counters and event proposals reflect the final would-be application.
    This function never touches the caller’s objects (deep-copy inside).
    """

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
        "baseline_sha": "",
        "notes": [],
        "ok": True,
    }

    if not isinstance(state, dict):
        report["ok"] = False
        report["notes"].append("STATE_NOT_DICT")
        return report

    # baseline_sha coercion
    if not isinstance(baseline_sha, str):
        report["notes"].append("BASELINE_SHA_NON_STR_COERCED")
        baseline_sha = ""
    report["baseline_sha"] = baseline_sha

    s = copy.deepcopy(state)

    # ---- collect source rows -------------------------------------------------
    sources = []
    novelty_ledger = s.get("noveltyLedger")
    ramtech_ledger = s.get("ramtechLedger")

    if novelty_ledger is None:
        novelty_ledger = []
    elif not isinstance(novelty_ledger, list):
        report["invalid_record_count"] += 1
        report["unrecoverable_record_count"] += 1
        report["notes"].append("NOVELTY_LEDGER_NOT_LIST")
        novelty_ledger = []

    if ramtech_ledger is None:
        ramtech_ledger = []
    elif not isinstance(ramtech_ledger, list):
        report["invalid_record_count"] += 1
        report["unrecoverable_record_count"] += 1
        report["notes"].append("RAMTECH_LEDGER_NOT_LIST")
        ramtech_ledger = []

    for idx, ent in enumerate(novelty_ledger):
        sources.append((ent, "noveltyLedger", idx))
    report["legacy_ramtech_count"] = len(ramtech_ledger)
    for idx, ent in enumerate(ramtech_ledger):
        sources.append((ent, "ramtechLedger", idx))

    report["source_record_count"] = len(sources)

    # ---- existing event index -------------------------------------------------
    existing_events = s.get("noveltyEvents")
    if existing_events is None:
        existing_events = []
    elif not isinstance(existing_events, list):
        report["notes"].append("NOVELTY_EVENTS_NOT_LIST")
        existing_events = []

    existing_by_idem = {}
    existing_by_event_id = {}
    for ev in existing_events:
        if not isinstance(ev, dict):
            report["notes"].append("MALFORMED_EXISTING_EVENT_IGNORED")
            continue
        key = ev.get("idempotency_key")
        if _is_valid_idem_key(key):
            existing_by_idem[key] = ev
        eid = ev.get("event_id")
        if isinstance(eid, str) and eid:
            existing_by_event_id[eid] = ev

    # Compute seq_offset safely (ignore malformed/non-int/negative seqs)
    valid_seqs = []
    for ev in existing_events:
        if not isinstance(ev, dict):
            continue
        seq_val = ev.get("seq", 0)
        if _is_valid_seq(seq_val):
            valid_seqs.append(seq_val)
    seq_offset = max(valid_seqs, default=-1) + 1

    # ---- generation_jobs asset index ------------------------------------------
    jobs_ids = None
    generation_jobs = s.get("generation_jobs")
    if isinstance(generation_jobs, list):
        jobs_ids = set()
        for job in generation_jobs:
            if not isinstance(job, dict):
                continue
            if "id" in job:
                jid = job["id"]
                if isinstance(jid, (str, int)) and not isinstance(jid, bool):
                    jobs_ids.add(str(jid))
            elif "job_id" in job:
                jid = job["job_id"]
                if isinstance(jid, (str, int)) and not isinstance(jid, bool):
                    jobs_ids.add(str(jid))

    if jobs_ids is None:
        report["notes"].append("NOT_VERIFIED")

    # ---- group entries by (channel, job_id) ------------------------------------
    groups: Dict[Tuple[str, str], List[Any]] = {}

    for entry, src_name, src_idx in sources:
        if _is_invalid(entry):
            report["invalid_record_count"] += 1
            if not _entry_sigs(entry):
                report["unrecoverable_record_count"] += 1
            continue

        channel = entry["channel"]
        job_id_raw = entry.get("job_id")
        if not isinstance(job_id_raw, str):
            report["invalid_record_count"] += 1
            report["unrecoverable_record_count"] += 1
            continue
        job_id = job_id_raw.strip()
        if not job_id:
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

        # Skip entirely if an identical import key already made it.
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
                    event_id = _event_id(channel, job_id, sig_set)
                    proposed.append(
                        {
                            "event_type": "MIGRATION_IMPORTED",
                            "event_id": event_id,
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
                    event_id = _event_id(channel, job_id, sig_set)
                    idem_conflict = f"migration-conflict:{event_id}"

                    # Skip if this specific conflict was already recorded
                    # (matches by event_id, covering both old-style and new-style keys)
                    if event_id in existing_by_event_id:
                        report["already_migrated_count"] += 1
                        continue

                    # Old-style conflict key present but event_id mismatch:
                    # a different conflict was recorded for this group; still propose ours.
                    old_style_key = f"migration-conflict:{channel}:{job_id}"
                    if old_style_key in existing_by_idem:
                        old_ev = existing_by_idem[old_style_key]
                        old_eid = old_ev.get("event_id")
                        if not isinstance(old_eid, str) or not old_eid:
                            # Cannot determine if this conflict was recorded; skip to be safe.
                            report["already_migrated_count"] += 1
                            continue

                    proposed.append(
                        {
                            "event_type": "MIGRATION_CONFLICT",
                            "event_id": event_id,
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
    if not isinstance(state, dict):
        return {"ok": False, "appended": 0}

    if not isinstance(report, dict) or not isinstance(report.get("proposed_events"), list):
        return {"ok": False, "appended": 0}

    # ---- Validate ALL proposed events before mutating (atomic) ----
    validated_events = []
    seen_keys = set()

    for ev in report["proposed_events"]:
        if not isinstance(ev, dict):
            return {"ok": False, "appended": 0}

        event_type = ev.get("event_type")
        if event_type not in ("MIGRATION_IMPORTED", "MIGRATION_CONFLICT"):
            return {"ok": False, "appended": 0}

        channel = ev.get("channel")
        if not _is_valid_channel(channel):
            return {"ok": False, "appended": 0}

        job_id = ev.get("job_id")
        if not isinstance(job_id, str) or not job_id.strip():
            return {"ok": False, "appended": 0}

        event_id = ev.get("event_id")
        if not isinstance(event_id, str) or not event_id:
            return {"ok": False, "appended": 0}

        idem_key = ev.get("idempotency_key")
        if not _is_valid_idem_key(idem_key):
            return {"ok": False, "appended": 0}

        evidence = ev.get("evidence")
        if not isinstance(evidence, str) or not evidence:
            return {"ok": False, "appended": 0}

        legacy_sigs = ev.get("legacy_sigs")
        if not isinstance(legacy_sigs, dict) or not legacy_sigs:
            return {"ok": False, "appended": 0}

        if event_type == "MIGRATION_CONFLICT":
            conflicting_sigs = ev.get("conflicting_sigs")
            if not isinstance(conflicting_sigs, dict) or not conflicting_sigs:
                return {"ok": False, "appended": 0}

        seq = ev.get("seq")
        if not _is_valid_seq(seq):
            return {"ok": False, "appended": 0}

        # Deduplicate by idempotency_key within report (append once)
        if idem_key not in seen_keys:
            seen_keys.add(idem_key)
            validated_events.append(ev)

    # ---- Check noveltyEvents ----
    if "noveltyEvents" in state:
        if not isinstance(state["noveltyEvents"], list):
            return {"ok": False, "appended": 0}
    else:
        state["noveltyEvents"] = []

    # ---- Build existing keys (skip malformed entries) ----
    existing_keys = set()
    for ev in state["noveltyEvents"]:
        if not isinstance(ev, dict):
            continue
        key = ev.get("idempotency_key")
        if _is_valid_idem_key(key):
            existing_keys.add(key)

    # ---- Append validated events ----
    appended = 0
    for ev in validated_events:
        key = ev["idempotency_key"]
        if key in existing_keys:
            continue
        state["noveltyEvents"].append(copy.deepcopy(ev))
        existing_keys.add(key)
        appended += 1

    return {"ok": True, "appended": appended}
