# Mercury draft — novelty_migration hardening (15 Dec 2026)

Status: DRAFT ONLY. Asal pipeline apply NAHI kiya. Posting locks band, kuch post/push/deploy/network/secrets/migration nahi.

## Gap (asal code probe se sabit)
- `dry_run([])` crash; `noveltyLedger="abc"` akshar-akshar 3 invalid gin-ta tha; `ramtechLedger="abc"` legacy count 3 jhootha.
- Existing `seq="x"` crash, `seq=True` seq 2 de deta tha; unhashable `idempotency_key` crash.
- `job_id="  "` whitespace-only import ho jata tha; `baseline_sha=123` jaisa-t-aisa report mein.
- Ek hi (channel,job) ke 2+ conflict ek hi `migration-conflict:...` idempotency key share karte the — apply dusra conflict chup-chaap gira deta tha, phir bhi `ok=True`. Purani conflict key maujood hone par bhi conflict dobara propose hota tha.
- `apply_migration`: state list / noveltyEvents string crash; bina idempotency_key event har re-apply par dobara judta tha; malformed event (channel="evil") accept.

## Mercury rounds (low, max 65536, ek call)
- Round 1: 37,508 token (reasoning 24,097), full module + test file. Koi corrected round nahi laga — Muse probe mein sirf ek ginati-umeed ka farak mila (malformed ledger container: source_record_count=0, invalid=1; ye sahi fail-closed vyavhaar mana gaya, code nahi badla).
- Note: dry_run report mein additive `ok` field judta hai; valid event_id/seq/counts purane jaise (event_id stability probe PASS).

## Test (offline /tmp overlay, network-zero)
- Mercury naya test: 53/53 PASS
- Muse probe: 16/17 PASS (1 ginati-umeed farak upar), asal repeat/conflict/atomicity sab PASS
- Maujooda novelty overlay: dashboard 15/15, fault-injection 10/10, fingerprints 21/21, registry 13/13, similarity 9/9 PASS
- Caller: pipeline mein novelty_migration ka koi caller nahi mila — owner-controlled toolkit hai, live migration NOT VERIFIED.

## Apply-ready
Haan draft ke roop mein — poori file replacement `pipeline/novelty_migration.py` + naya test `pipeline/tests/test_novelty_migration_hardening.py`, phir poori suite Windows laptop samet + laptop copy/commit/push/CI. Behaviour badlav owner ko batana hai: malformed proposed event par poora apply rukega (atomic, aadha nahi judega), har conflict ki alag idempotency key hogi, whitespace job_id invalid hoga.

## Draft module

```python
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
```

## Draft test

```python
# pipeline/tests/test_novelty_migration_hardening.py
import os
import sys
import copy
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from novelty_migration import (
    NAMESPACE_MIGRATION,
    VALID_CHANNELS,
    SIG_FIELDS,
    dry_run,
    apply_migration,
    _event_id,
    _entry_sigs,
    _entry_sig_map,
    _is_valid_channel,
    _is_invalid,
)


class TestNoveltyMigrationHardening(unittest.TestCase):

    def _make_state(self, **overrides):
        state = {
            "noveltyLedger": [],
            "ramtechLedger": [],
            "noveltyEvents": [],
            "generation_jobs": [],
        }
        state.update(overrides)
        return state

    def _make_entry(self, channel="snap", job_id="job1", script_sig="sigA", **extra):
        entry = {"channel": channel, "job_id": job_id, "script_sig": script_sig}
        entry.update(extra)
        return entry

    def _make_import_event(self, channel="snap", job_id="job1", sig="sigA", seq=0, key=None, event_id=None):
        sig_set = frozenset([("script_sig", sig)])
        return {
            "event_type": "MIGRATION_IMPORTED",
            "event_id": event_id or _event_id(channel, job_id, sig_set),
            "idempotency_key": key or f"migration:{channel}:{job_id}",
            "channel": channel,
            "job_id": job_id,
            "fingerprint_version": "fp-legacy-v0",
            "legacy_sigs": {"script_sig": sig},
            "evidence": "LEGACY_UNVERIFIED",
            "seq": seq,
        }

    # ---- Valid import ----

    def test_valid_import(self):
        state = self._make_state(
            noveltyLedger=[self._make_entry()],
            generation_jobs=[{"id": "job1"}],
        )
        report = dry_run(state)
        self.assertTrue(report["ok"])
        self.assertEqual(report["source_record_count"], 1)
        self.assertEqual(report["imported_record_count"], 1)
        self.assertEqual(len(report["proposed_events"]), 1)
        ev = report["proposed_events"][0]
        self.assertEqual(ev["event_type"], "MIGRATION_IMPORTED")
        self.assertEqual(ev["channel"], "snap")
        self.assertEqual(ev["job_id"], "job1")
        self.assertEqual(ev["evidence"], "LEGACY_UNVERIFIED")
        self.assertEqual(ev["seq"], 0)
        self.assertEqual(ev["idempotency_key"], "migration:snap:job1")
        self.assertEqual(ev["legacy_sigs"], {"script_sig": "sigA"})
        self.assertEqual(ev["event_id"], _event_id("snap", "job1", frozenset([("script_sig", "sigA")])))

    # ---- Duplicate ----

    def test_duplicate_same_sig(self):
        state = self._make_state(
            noveltyLedger=[
                self._make_entry(),
                self._make_entry(),
            ],
        )
        report = dry_run(state)
        self.assertEqual(report["imported_record_count"], 1)
        self.assertEqual(report["duplicate_record_count"], 1)
        self.assertEqual(len(report["proposed_events"]), 1)

    # ---- Conflict ----

    def test_conflict_different_sig(self):
        state = self._make_state(
            noveltyLedger=[
                self._make_entry(script_sig="sigA"),
                self._make_entry(script_sig="sigB"),
            ],
        )
        report = dry_run(state)
        self.assertEqual(report["imported_record_count"], 1)
        self.assertEqual(report["conflicted_record_count"], 1)
        self.assertEqual(len(report["proposed_events"]), 2)
        conflict_ev = report["proposed_events"][1]
        self.assertEqual(conflict_ev["event_type"], "MIGRATION_CONFLICT")
        self.assertEqual(conflict_ev["conflicting_sigs"], {"script_sig": "sigB"})
        self.assertEqual(conflict_ev["legacy_sigs"], {"script_sig": "sigA"})
        self.assertNotEqual(conflict_ev["idempotency_key"], "migration-conflict:snap:job1")
        self.assertTrue(conflict_ev["idempotency_key"].startswith("migration-conflict:"))

    # ---- Multiple conflicts ----

    def test_multiple_conflicts_unique_keys(self):
        state = self._make_state(
            noveltyLedger=[
                self._make_entry(script_sig="sigA"),
                self._make_entry(script_sig="sigB"),
                self._make_entry(script_sig="sigC"),
            ],
        )
        report = dry_run(state)
        self.assertEqual(report["imported_record_count"], 1)
        self.assertEqual(report["conflicted_record_count"], 2)
        self.assertEqual(len(report["proposed_events"]), 3)
        keys = [ev["idempotency_key"] for ev in report["proposed_events"]]
        self.assertEqual(len(set(keys)), 3, "All idempotency keys must be unique")

    # ---- Already migrated ----

    def test_already_migrated(self):
        state = self._make_state(
            noveltyLedger=[self._make_entry()],
            noveltyEvents=[self._make_import_event()],
        )
        report = dry_run(state)
        self.assertEqual(report["already_migrated_count"], 1)
        self.assertEqual(report["imported_record_count"], 0)
        self.assertEqual(len(report["proposed_events"]), 0)

    # ---- Unmatched ----

    def test_unmatched_asset(self):
        state = self._make_state(
            noveltyLedger=[self._make_entry(job_id="job_unknown")],
            generation_jobs=[{"id": "job1"}],
        )
        report = dry_run(state)
        self.assertEqual(report["unmatched_asset_count"], 1)

    # ---- Dry-run no mutation ----

    def test_dry_run_no_mutation(self):
        state = self._make_state(
            noveltyLedger=[self._make_entry()],
            generation_jobs=[{"id": "job1"}],
        )
        original = copy.deepcopy(state)
        dry_run(state)
        self.assertEqual(state, original)

    # ---- Re-apply idempotent ----

    def test_reapply_idempotent(self):
        state = self._make_state(
            noveltyLedger=[self._make_entry()],
            generation_jobs=[{"id": "job1"}],
        )
        report = dry_run(state)
        result1 = apply_migration(state, report)
        self.assertTrue(result1["ok"])
        self.assertEqual(result1["appended"], 1)
        result2 = apply_migration(state, report)
        self.assertTrue(result2["ok"])
        self.assertEqual(result2["appended"], 0)
        self.assertEqual(len(state["noveltyEvents"]), 1)

    # ---- State non-dict ----

    def test_dry_run_state_not_dict(self):
        report = dry_run(None)
        self.assertFalse(report["ok"])
        self.assertIn("STATE_NOT_DICT", report["notes"])
        self.assertEqual(report["proposed_events"], [])
        self.assertEqual(report["source_record_count"], 0)

    def test_dry_run_state_string(self):
        report = dry_run("notadict")
        self.assertFalse(report["ok"])
        self.assertIn("STATE_NOT_DICT", report["notes"])

    def test_apply_state_not_dict(self):
        result = apply_migration(None, {"proposed_events": []})
        self.assertFalse(result["ok"])
        self.assertEqual(result["appended"], 0)

    # ---- Non-list ledgers ----

    def test_dry_run_novelty_ledger_not_list(self):
        state = self._make_state(noveltyLedger="abc")
        report = dry_run(state)
        self.assertEqual(report["invalid_record_count"], 1)
        self.assertEqual(report["unrecoverable_record_count"], 1)
        self.assertIn("NOVELTY_LEDGER_NOT_LIST", report["notes"])
        self.assertEqual(report["source_record_count"], 0)
        self.assertEqual(report["proposed_events"], [])

    def test_dry_run_novelty_ledger_dict(self):
        state = self._make_state(noveltyLedger={"key": "value"})
        report = dry_run(state)
        self.assertEqual(report["invalid_record_count"], 1)
        self.assertEqual(report["unrecoverable_record_count"], 1)
        self.assertIn("NOVELTY_LEDGER_NOT_LIST", report["notes"])

    def test_dry_run_ramtech_ledger_not_list(self):
        state = self._make_state(ramtechLedger="abc")
        report = dry_run(state)
        self.assertEqual(report["invalid_record_count"], 1)
        self.assertEqual(report["unrecoverable_record_count"], 1)
        self.assertIn("RAMTECH_LEDGER_NOT_LIST", report["notes"])
        self.assertEqual(report["legacy_ramtech_count"], 0)

    # ---- noveltyEvents non-list ----

    def test_dry_run_novelty_events_not_list(self):
        state = self._make_state(noveltyEvents="notalist")
        report = dry_run(state)
        self.assertIn("NOVELTY_EVENTS_NOT_LIST", report["notes"])
        self.assertEqual(report["proposed_events"], [])

    def test_apply_novelty_events_not_list(self):
        state = self._make_state(noveltyEvents="notalist")
        result = apply_migration(state, {"proposed_events": []})
        self.assertFalse(result["ok"])
        self.assertEqual(result["appended"], 0)

    def test_apply_novelty_events_none(self):
        state = self._make_state(noveltyEvents=None)
        result = apply_migration(state, {"proposed_events": []})
        self.assertFalse(result["ok"])
        self.assertEqual(result["appended"], 0)

    # ---- Existing seq edge cases ----

    def test_existing_seq_edge_cases(self):
        state = self._make_state(
            noveltyLedger=[self._make_entry()],
            noveltyEvents=[
                {"seq": "x", "idempotency_key": "k1"},
                {"seq": True, "idempotency_key": "k2"},
                {"seq": 1.5, "idempotency_key": "k3"},
                {"seq": -1, "idempotency_key": "k4"},
                {"seq": 5, "idempotency_key": "k5"},
            ],
        )
        report = dry_run(state)
        ev = report["proposed_events"][0]
        self.assertEqual(ev["seq"], 6)

    def test_existing_seq_missing_defaults_zero(self):
        state = self._make_state(
            noveltyLedger=[self._make_entry()],
            noveltyEvents=[{"idempotency_key": "k1"}],
        )
        report = dry_run(state)
        ev = report["proposed_events"][0]
        self.assertEqual(ev["seq"], 1)

    # ---- idempotency_key unhashable ----

    def test_unhashable_idempotency_key(self):
        state = self._make_state(
            noveltyLedger=[self._make_entry()],
            noveltyEvents=[
                {"idempotency_key": ["unhashable"], "seq": 0},
            ],
        )
        report = dry_run(state)
        self.assertEqual(report["imported_record_count"], 1)

    # ---- baseline_sha non-str ----

    def test_baseline_sha_non_str(self):
        state = self._make_state()
        report = dry_run(state, baseline_sha=123)
        self.assertEqual(report["baseline_sha"], "")
        self.assertIn("BASELINE_SHA_NON_STR_COERCED", report["notes"])

    # ---- job_id whitespace-only ----

    def test_job_id_whitespace_only(self):
        state = self._make_state(
            noveltyLedger=[self._make_entry(job_id="   ")],
        )
        report = dry_run(state)
        self.assertEqual(report["invalid_record_count"], 1)
        self.assertEqual(report["unrecoverable_record_count"], 1)
        self.assertEqual(report["imported_record_count"], 0)

    def test_job_id_stripped(self):
        state = self._make_state(
            noveltyLedger=[self._make_entry(job_id="  job1  ")],
            generation_jobs=[{"id": "job1"}],
        )
        report = dry_run(state)
        self.assertEqual(report["imported_record_count"], 1)
        self.assertEqual(report["proposed_events"][0]["job_id"], "job1")

    def test_job_id_non_string(self):
        state = self._make_state(
            noveltyLedger=[self._make_entry(job_id=123)],
        )
        report = dry_run(state)
        self.assertEqual(report["invalid_record_count"], 1)
        self.assertEqual(report["unrecoverable_record_count"], 1)
        self.assertEqual(report["imported_record_count"], 0)

    # ---- Channel invalid ----

    def test_invalid_channel(self):
        state = self._make_state(
            noveltyLedger=[self._make_entry(channel="invalid")],
        )
        report = dry_run(state)
        self.assertEqual(report["invalid_record_count"], 1)
        self.assertEqual(report["unrecoverable_record_count"], 0)
        self.assertEqual(report["imported_record_count"], 0)

    def test_channel_non_string(self):
        state = self._make_state(
            noveltyLedger=[self._make_entry(channel=123)],
        )
        report = dry_run(state)
        self.assertEqual(report["invalid_record_count"], 1)
        self.assertEqual(report["imported_record_count"], 0)

    # ---- Old-style conflict key ----

    def test_old_style_conflict_key_present(self):
        event_id = _event_id("snap", "job1", frozenset([("script_sig", "sigB")]))
        state = self._make_state(
            noveltyLedger=[
                self._make_entry(script_sig="sigA"),
                self._make_entry(script_sig="sigB"),
            ],
            noveltyEvents=[{
                "event_type": "MIGRATION_CONFLICT",
                "event_id": event_id,
                "idempotency_key": "migration-conflict:snap:job1",
                "channel": "snap",
                "job_id": "job1",
                "fingerprint_version": "fp-legacy-v0",
                "legacy_sigs": {"script_sig": "sigA"},
                "conflicting_sigs": {"script_sig": "sigB"},
                "evidence": "LEGACY_UNVERIFIED",
                "seq": 0,
            }],
        )
        report = dry_run(state)
        self.assertEqual(report["imported_record_count"], 1)
        self.assertEqual(report["conflicted_record_count"], 0)
        self.assertEqual(report["already_migrated_count"], 1)
        self.assertEqual(len(report["proposed_events"]), 1)

    def test_old_style_conflict_key_different_event(self):
        state = self._make_state(
            noveltyLedger=[
                self._make_entry(script_sig="sigA"),
                self._make_entry(script_sig="sigB"),
            ],
            noveltyEvents=[{
                "event_type": "MIGRATION_CONFLICT",
                "event_id": "some-other-event-id",
                "idempotency_key": "migration-conflict:snap:job1",
                "channel": "snap",
                "job_id": "job1",
                "fingerprint_version": "fp-legacy-v0",
                "legacy_sigs": {"script_sig": "sigA"},
                "conflicting_sigs": {"script_sig": "sigC"},
                "evidence": "LEGACY_UNVERIFIED",
                "seq": 0,
            }],
        )
        report = dry_run(state)
        self.assertEqual(report["conflicted_record_count"], 1)
        self.assertEqual(len(report["proposed_events"]), 2)

    def test_old_style_conflict_key_no_event_id(self):
        state = self._make_state(
            noveltyLedger=[
                self._make_entry(script_sig="sigA"),
                self._make_entry(script_sig="sigB"),
            ],
            noveltyEvents=[{
                "event_type": "MIGRATION_CONFLICT",
                "idempotency_key": "migration-conflict:snap:job1",
                "channel": "snap",
                "job_id": "job1",
                "fingerprint_version": "fp-legacy-v0",
                "legacy_sigs": {"script_sig": "sigA"},
                "conflicting_sigs": {"script_sig": "sigB"},
                "evidence": "LEGACY_UNVERIFIED",
                "seq": 0,
            }],
        )
        report = dry_run(state)
        # Cannot determine if this conflict was recorded; skip to be safe.
        self.assertEqual(report["conflicted_record_count"], 0)
        self.assertEqual(report["already_migrated_count"], 1)

    # ---- apply_migration validation ----

    def test_apply_report_not_dict(self):
        state = self._make_state()
        result = apply_migration(state, "notadict")
        self.assertFalse(result["ok"])
        self.assertEqual(result["appended"], 0)

    def test_apply_proposed_events_not_list(self):
        state = self._make_state()
        result = apply_migration(state, {"proposed_events": "notalist"})
        self.assertFalse(result["ok"])
        self.assertEqual(result["appended"], 0)

    def test_apply_malformed_proposed_event(self):
        state = self._make_state()
        report = {"proposed_events": [{"event_type": "BAD"}]}
        result = apply_migration(state, report)
        self.assertFalse(result["ok"])
        self.assertEqual(result["appended"], 0)
        self.assertEqual(state["noveltyEvents"], [], "State must be untouched")

    def test_apply_missing_job_id(self):
        state = self._make_state()
        report = {"proposed_events": [{
            "event_type": "MIGRATION_IMPORTED",
            "event_id": "e1",
            "idempotency_key": "k1",
            "channel": "snap",
            "legacy_sigs": {"script_sig": "sigA"},
            "evidence": "LEGACY_UNVERIFIED",
            "seq": 0,
        }]}
        result = apply_migration(state, report)
        self.assertFalse(result["ok"])
        self.assertEqual(result["appended"], 0)
        self.assertEqual(state["noveltyEvents"], [])

    def test_apply_missing_evidence(self):
        state = self._make_state()
        report = {"proposed_events": [{
            "event_type": "MIGRATION_IMPORTED",
            "event_id": "e1",
            "idempotency_key": "k1",
            "channel": "snap",
            "job_id": "job1",
            "legacy_sigs": {"script_sig": "sigA"},
            "seq": 0,
        }]}
        result = apply_migration(state, report)
        self.assertFalse(result["ok"])
        self.assertEqual(result["appended"], 0)

    def test_apply_missing_legacy_sigs(self):
        state = self._make_state()
        report = {"proposed_events": [{
            "event_type": "MIGRATION_IMPORTED",
            "event_id": "e1",
            "idempotency_key": "k1",
            "channel": "snap",
            "job_id": "job1",
            "evidence": "LEGACY_UNVERIFIED",
            "seq": 0,
        }]}
        result = apply_migration(state, report)
        self.assertFalse(result["ok"])
        self.assertEqual(result["appended"], 0)

    def test_apply_bad_channel(self):
        state = self._make_state()
        report = {"proposed_events": [{
            "event_type": "MIGRATION_IMPORTED",
            "event_id": "e1",
            "idempotency_key": "k1",
            "channel": "bad",
            "job_id": "job1",
            "legacy_sigs": {"script_sig": "sigA"},
            "evidence": "LEGACY_UNVERIFIED",
            "seq": 0,
        }]}
        result = apply_migration(state, report)
        self.assertFalse(result["ok"])
        self.assertEqual(result["appended"], 0)

    def test_apply_missing_idempotency_key(self):
        state = self._make_state()
        report = {"proposed_events": [{
            "event_type": "MIGRATION_IMPORTED",
            "event_id": "e1",
            "channel": "snap",
            "job_id": "job1",
            "legacy_sigs": {"script_sig": "sigA"},
            "evidence": "LEGACY_UNVERIFIED",
            "seq": 0,
        }]}
        result = apply_migration(state, report)
        self.assertFalse(result["ok"])
        self.assertEqual(result["appended"], 0)

    def test_apply_invalid_seq(self):
        state = self._make_state()
        report = {"proposed_events": [{
            "event_type": "MIGRATION_IMPORTED",
            "event_id": "e1",
            "idempotency_key": "k1",
            "channel": "snap",
            "job_id": "job1",
            "legacy_sigs": {"script_sig": "sigA"},
            "evidence": "LEGACY_UNVERIFIED",
            "seq": "x",
        }]}
        result = apply_migration(state, report)
        self.assertFalse(result["ok"])
        self.assertEqual(result["appended"], 0)

    def test_apply_conflict_missing_conflicting_sigs(self):
        state = self._make_state()
        report = {"proposed_events": [{
            "event_type": "MIGRATION_CONFLICT",
            "event_id": "e1",
            "idempotency_key": "k1",
            "channel": "snap",
            "job_id": "job1",
            "legacy_sigs": {"script_sig": "sigA"},
            "evidence": "LEGACY_UNVERIFIED",
            "seq": 0,
        }]}
        result = apply_migration(state, report)
        self.assertFalse(result["ok"])
        self.assertEqual(result["appended"], 0)

    def test_apply_duplicate_keys_within_report(self):
        state = self._make_state()
        ev = self._make_import_event()
        report = {"proposed_events": [ev, copy.deepcopy(ev)]}
        result = apply_migration(state, report)
        self.assertTrue(result["ok"])
        self.assertEqual(result["appended"], 1)
        self.assertEqual(len(state["noveltyEvents"]), 1)

    def test_apply_existing_malformed_events(self):
        state = self._make_state(
            noveltyEvents=["malformed", {"idempotency_key": "k1"}],
        )
        ev = self._make_import_event(key="k2")
        report = {"proposed_events": [ev]}
        result = apply_migration(state, report)
        self.assertTrue(result["ok"])
        self.assertEqual(result["appended"], 1)
        self.assertEqual(len(state["noveltyEvents"]), 3)

    def test_apply_atomic_on_validation_failure(self):
        state = self._make_state()
        good_ev = self._make_import_event()
        bad_ev = {"event_type": "BAD"}
        report = {"proposed_events": [good_ev, bad_ev]}
        result = apply_migration(state, report)
        self.assertFalse(result["ok"])
        self.assertEqual(result["appended"], 0)
        self.assertEqual(state["noveltyEvents"], [], "State must be untouched")

    # ---- Sig case sensitivity ----

    def test_sig_case_sensitive(self):
        state = self._make_state(
            noveltyLedger=[
                self._make_entry(script_sig="ABC"),
                self._make_entry(script_sig="abc"),
            ],
        )
        report = dry_run(state)
        self.assertEqual(report["imported_record_count"], 1)
        self.assertEqual(report["conflicted_record_count"], 1)

    def test_sig_whitespace_stripped(self):
        state = self._make_state(
            noveltyLedger=[
                self._make_entry(script_sig="  sigA  "),
            ],
        )
        report = dry_run(state)
        self.assertEqual(report["imported_record_count"], 1)
        self.assertEqual(report["proposed_events"][0]["legacy_sigs"], {"script_sig": "sigA"})

    # ---- generation_jobs bool ids ----

    def test_generation_jobs_bool_ids(self):
        state = self._make_state(
            noveltyLedger=[self._make_entry(job_id="job1")],
            generation_jobs=[{"id": True}, {"id": "job1"}],
        )
        report = dry_run(state)
        self.assertEqual(report["unmatched_asset_count"], 0)

    def test_generation_jobs_bool_ids_only(self):
        state = self._make_state(
            noveltyLedger=[self._make_entry(job_id="job1")],
            generation_jobs=[{"id": True}],
        )
        report = dry_run(state)
        self.assertEqual(report["unmatched_asset_count"], 1)

    def test_generation_jobs_float_id_ignored(self):
        state = self._make_state(
            noveltyLedger=[self._make_entry(job_id="job1")],
            generation_jobs=[{"id": 1.5}],
        )
        report = dry_run(state)
        self.assertEqual(report["unmatched_asset_count"], 1)

    # ---- Malformed existing events in dry_run ----

    def test_dry_run_malformed_existing_events_note(self):
        state = self._make_state(
            noveltyLedger=[self._make_entry()],
            noveltyEvents=["malformed", {"idempotency_key": "k1"}],
        )
        report = dry_run(state)
        self.assertIn("MALFORMED_EXISTING_EVENT_IGNORED", report["notes"])
        self.assertEqual(report["imported_record_count"], 1)

    # ---- Non-dict entries in ledgers ----

    def test_non_dict_entry_in_ledger(self):
        state = self._make_state(
            noveltyLedger=["notadict"],
        )
        report = dry_run(state)
        self.assertEqual(report["invalid_record_count"], 1)
        self.assertEqual(report["unrecoverable_record_count"], 1)
        self.assertEqual(report["imported_record_count"], 0)

    def test_entry_without_sigs(self):
        state = self._make_state(
            noveltyLedger=[{"channel": "snap", "job_id": "job1"}],
        )
        report = dry_run(state)
        self.assertEqual(report["invalid_record_count"], 1)
        self.assertEqual(report["unrecoverable_record_count"], 1)
        self.assertEqual(report["imported_record_count"], 0)

    # ---- Constants preserved ----

    def test_constants(self):
        self.assertEqual(str(NAMESPACE_MIGRATION), "9c4b7a60-8d4e-11ee-a6a0-0aa5899e3f1a")
        self.assertEqual(VALID_CHANNELS, frozenset({"snap", "editing", "ramtech"}))
        self.assertIn("script_sig", SIG_FIELDS)
        self.assertIn("visual_sig", SIG_FIELDS)
        self.assertIn("audio_sig", SIG_FIELDS)
        self.assertIn("hook_sig", SIG_FIELDS)
        self.assertIn("topic_sig", SIG_FIELDS)
        self.assertIn("demo_sig", SIG_FIELDS)
        self.assertIn("cta_sig", SIG_FIELDS)

    # ---- Legacy ledgers preserved ----

    def test_legacy_ledgers_preserved(self):
        state = self._make_state(
            noveltyLedger=[self._make_entry()],
            ramtechLedger=[self._make_entry(channel="ramtech")],
        )
        report = dry_run(state)
        result = apply_migration(state, report)
        self.assertTrue(result["ok"])
        self.assertEqual(len(state["noveltyLedger"]), 1)
        self.assertEqual(len(state["ramtechLedger"]), 1)

    # ---- ramtech source counting ----

    def test_ramtech_source_counted(self):
        state = self._make_state(
            ramtechLedger=[self._make_entry(channel="ramtech")],
        )
        report = dry_run(state)
        self.assertEqual(report["legacy_ramtech_count"], 1)
        self.assertEqual(report["source_record_count"], 1)
        self.assertEqual(report["imported_record_count"], 1)
        self.assertEqual(report["proposed_events"][0]["channel"], "ramtech")


if __name__ == "__main__":
    unittest.main()
```
