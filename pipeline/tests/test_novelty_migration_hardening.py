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
