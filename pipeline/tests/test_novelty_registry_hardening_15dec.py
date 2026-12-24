# pipeline/tests/test_novelty_registry_hardening_15dec.py
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import unittest
from novelty_registry import (
    gate, record, _last60, candidate, _sig, _canon,
    CHANNELS, COOLDOWN, MAX_LEGACY_LEDGER,
    strip_canon_fp, _validate_ledger, _legacy_match,
)

def _fresh_state():
    return {"noveltyLedger": [], "noveltyEvents": []}

def _state_with_events(events):
    return {"noveltyLedger": [], "noveltyEvents": list(events)}

class TestForgedCandidateBag(unittest.TestCase):
    def test_forged_bag_sig_blocked_no_mutation(self):
        st = _fresh_state()
        r = record(st, "snap", script="asal script", hook="asal hook",
                   candidate_bag=candidate(script="alag", hook="alag"))
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "NOVELTY_CHECK_BLOCKED")
        self.assertEqual(st, _fresh_state())

    def test_forged_bag_fp_value_blocked(self):
        st = _fresh_state()
        bag = candidate(script="asal")
        bag["_fp"]["script_fingerprint"]["value"] = "0" * 64
        r = record(st, "snap", script="asal", candidate_bag=bag)
        self.assertFalse(r["ok"])
        self.assertEqual(st, _fresh_state())

    def test_legit_ramtech_extra_sigs_allowed(self):
        st = _fresh_state()
        bag = candidate(script="asal")
        bag["topic_sig"] = "a" * 16
        bag["demo_sig"] = "b" * 16
        bag["cta_sig"] = "c" * 16
        r = record(st, "snap", script="asal", candidate_bag=bag)
        self.assertTrue(r["ok"], r)
        self.assertEqual(len(st["noveltyEvents"]), 1)
        entry = st["noveltyLedger"][0]
        self.assertEqual(entry["topic_sig"], "a" * 16)
        self.assertEqual(entry["demo_sig"], "b" * 16)
        self.assertEqual(entry["cta_sig"], "c" * 16)

    def test_bag_extra_sig_invalid_format_blocked(self):
        st = _fresh_state()
        bag = candidate(script="asal")
        bag["topic_sig"] = "nothex"
        r = record(st, "snap", script="asal", candidate_bag=bag)
        self.assertFalse(r["ok"])
        self.assertEqual(st, _fresh_state())

    def test_bag_shingle_hashes_allowed(self):
        st = _fresh_state()
        bag = candidate(script="asal")
        bag["_fp"]["script_fingerprint"]["shingle_hashes"] = ["ab" * 4]
        r = record(st, "snap", script="asal", candidate_bag=bag)
        self.assertTrue(r["ok"], r)

    def test_bag_shingle_hashes_invalid_blocked(self):
        st = _fresh_state()
        bag = candidate(script="asal")
        bag["_fp"]["script_fingerprint"]["shingle_hashes"] = ["nothex"]
        r = record(st, "snap", script="asal", candidate_bag=bag)
        self.assertFalse(r["ok"])
        self.assertEqual(st, _fresh_state())

    def test_bag_canon_not_trusted_blocked(self):
        st = _fresh_state()
        bag = candidate(script="asal")
        bag["_fp"]["script_canon"] = "forged"
        r = record(st, "snap", script="asal", candidate_bag=bag)
        self.assertFalse(r["ok"])
        self.assertEqual(st, _fresh_state())

    def test_legit_bag_canon_allowed(self):
        st = _fresh_state()
        bag = candidate(script="asal", hook="asal hook", topic="asal topic")
        r = record(st, "snap", script="asal", hook="asal hook", topic="asal topic",
                   candidate_bag=bag)
        self.assertTrue(r["ok"], r)
        self.assertEqual(len(st["noveltyEvents"]), 1)
        entry = st["noveltyLedger"][0]
        # canon should NOT be persisted
        self.assertNotIn("script_canon", entry["_fp"])
        self.assertNotIn("hook_canon", entry["_fp"])
        self.assertNotIn("topic_canon", entry["_fp"])

    def test_non_dict_bag_blocked(self):
        st = _fresh_state()
        r = record(st, "snap", script="asal", candidate_bag="junk")
        self.assertFalse(r["ok"])
        self.assertEqual(st, _fresh_state())

    def test_non_dict_bag_fp_blocked(self):
        st = _fresh_state()
        r = record(st, "snap", script="asal", candidate_bag={"_fp": "junk"})
        self.assertFalse(r["ok"])
        self.assertEqual(st, _fresh_state())

    def test_unknown_bag_key_blocked(self):
        st = _fresh_state()
        r = record(st, "snap", script="asal", candidate_bag={"evil": 1})
        self.assertFalse(r["ok"])
        self.assertEqual(st, _fresh_state())

class TestMalformedLedger(unittest.TestCase):
    def test_ledger_fp_junk_blocked(self):
        st = _fresh_state()
        st["noveltyLedger"].append({"channel": "snap", "_fp": "junk"})
        r = gate(st, "snap", script="new")
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "NOVELTY_CHECK_BLOCKED")
        r2 = record(st, "snap", script="new", job_id="j1")
        self.assertFalse(r2["ok"])
        self.assertEqual(st["noveltyEvents"], [])

    def test_ledger_fp_int_blocked(self):
        st = _fresh_state()
        st["noveltyLedger"].append({"channel": "snap", "_fp": 123})
        r = gate(st, "snap", script="new")
        self.assertFalse(r["ok"])
        r2 = record(st, "snap", script="new", job_id="j1")
        self.assertFalse(r2["ok"])
        self.assertEqual(st["noveltyEvents"], [])

    def test_ledger_empty_sig_blocked(self):
        st = _fresh_state()
        st["noveltyLedger"].append({"channel": "snap", "script_sig": ""})
        r = gate(st, "snap", script="new")
        self.assertFalse(r["ok"])
        r2 = record(st, "snap", script="new", job_id="j1")
        self.assertFalse(r2["ok"])
        self.assertEqual(st["noveltyEvents"], [])

    def test_ledger_seq_bool_blocked(self):
        st = _fresh_state()
        st["noveltyLedger"].append({"channel": "snap", "_fp": {"script_fingerprint": {"value": "x"}}, "seq": True})
        r = gate(st, "snap", script="new")
        self.assertFalse(r["ok"])

    def test_ledger_no_sig_no_fp_blocked(self):
        st = _fresh_state()
        st["noveltyLedger"].append({"channel": "snap"})
        r = gate(st, "snap", script="new")
        self.assertFalse(r["ok"])

    def test_posts_123_gate_blocked(self):
        st = _fresh_state()
        st["posts"] = 123
        r = gate(st, "snap", script="new")
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "NOVELTY_CHECK_BLOCKED")

    def test_events_junk_record_blocked(self):
        st = _fresh_state()
        st["noveltyEvents"] = ["junk"]
        r = record(st, "snap", script="new", job_id="j1")
        self.assertFalse(r["ok"])
        self.assertEqual(st["noveltyEvents"], ["junk"])

    def test_ledger_junk_record_blocked(self):
        st = _fresh_state()
        st["noveltyLedger"] = ["junk"]
        r = record(st, "snap", script="new", job_id="j1")
        self.assertFalse(r["ok"])
        self.assertEqual(st["noveltyLedger"], ["junk"])

    def test_generation_jobs_junk_gate_blocked(self):
        st = _fresh_state()
        st["generation_jobs"] = [123]
        r = gate(st, "snap", script="new")
        self.assertFalse(r["ok"])

class TestSeqCollision(unittest.TestCase):
    def test_seq_from_max_existing_plus_one(self):
        st = _fresh_state()
        st["noveltyEvents"].append({"event_id": "e1", "seq": 999})
        r = record(st, "snap", script="new", job_id="j1")
        self.assertTrue(r["ok"], r)
        self.assertEqual(st["noveltyEvents"][1]["seq"], 1000)
        self.assertEqual(st["noveltyLedger"][0]["seq"], 1000)

    def test_seq_malformed_blocked_before_mutation(self):
        st = _fresh_state()
        st["noveltyEvents"].append({"event_id": "e1", "seq": "bad"})
        r = record(st, "snap", script="new", job_id="j1")
        self.assertFalse(r["ok"])
        self.assertEqual(len(st["noveltyEvents"]), 1)
        self.assertEqual(st["noveltyLedger"], [])

    def test_prior_event_id_from_last_valid_event(self):
        st = _fresh_state()
        st["noveltyEvents"].append({"event_id": "e1", "seq": 1})
        r = record(st, "snap", script="new", job_id="j1")
        self.assertTrue(r["ok"], r)
        self.assertEqual(st["noveltyEvents"][1]["prior_event_id"], "e1")

class TestWhitespaceInvisible(unittest.TestCase):
    def test_visual_whitespace_only_na(self):
        cand = candidate(visual="   ")
        self.assertEqual(cand["_fp"]["visual_fingerprint"]["value"], "NOT_AVAILABLE")

    def test_audio_invisible_only_na(self):
        cand = candidate(audio="\u200b")
        self.assertEqual(cand["_fp"]["audio_fingerprint"]["value"], "NOT_AVAILABLE")

    def test_visual_whitespace_gate_insufficient(self):
        st = _fresh_state()
        r = gate(st, "snap", script="new", visual="   ")
        self.assertTrue(r["ok"], r)

class TestKindMasterIdValidation(unittest.TestCase):
    def test_kind_int_blocked(self):
        st = _fresh_state()
        r = gate(st, "snap", script="new", kind=123)
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "NOVELTY_CHECK_BLOCKED")

    def test_master_id_int_blocked(self):
        st = _fresh_state()
        r = gate(st, "snap", script="new", master_id=123)
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "NOVELTY_CHECK_BLOCKED")

    def test_master_id_list_blocked(self):
        st = _fresh_state()
        r = gate(st, "snap", script="new", master_id=["x"])
        self.assertFalse(r["ok"])

    def test_control_char_in_kind_blocked(self):
        st = _fresh_state()
        r = gate(st, "snap", script="new", kind="bad\x00")
        self.assertFalse(r["ok"])

    def test_bidi_char_in_job_id_blocked(self):
        st = _fresh_state()
        r = record(st, "snap", script="new", job_id="bad\u202e")
        self.assertFalse(r["ok"])
        self.assertEqual(st["noveltyEvents"], [])

    def test_devanagari_zwj_script_ok(self):
        st = _fresh_state()
        r = gate(st, "snap", script="नमस्ते\u200dदुनिया")
        self.assertTrue(r["ok"], r)

class TestDuplicateJobShortcut(unittest.TestCase):
    def test_duplicate_shortcut_validates_ledger_first(self):
        st = _fresh_state()
        st["noveltyLedger"].append({"channel": "snap", "_fp": "junk"})
        r = record(st, "snap", job_id="dup", script="x")
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "NOVELTY_CHECK_BLOCKED")

    def test_duplicate_retry_valid_ledger_idempotent(self):
        # 24 Dec A38 sakhti (timeout ke peeche chhupa fail):
        # idempotent retry sirf WAHI content par hai; same
        # job_id par alag script blocked hai, duplicate ok nahi.
        st = _fresh_state()
        r1 = record(st, "snap", job_id="same", script="content")
        self.assertTrue(r1["ok"])
        r2 = record(st, "snap", job_id="same", script="content")
        self.assertTrue(r2.get("duplicate", False))
        self.assertEqual(len(st["noveltyEvents"]), 1)
        self.assertEqual(len(st["noveltyLedger"]), 1)
        r3 = record(st, "snap", job_id="same", script="different")
        self.assertFalse(r3["ok"])
        self.assertEqual(len(st["noveltyEvents"]), 1)
        self.assertEqual(len(st["noveltyLedger"]), 1)

class TestLegacyMatchCaseInsensitive(unittest.TestCase):
    def test_uppercase_sig_matches_repeat(self):
        st = _fresh_state()
        sig = _sig("hello world").upper()
        st["noveltyLedger"].append({
            "channel": "snap", "job_id": "legacy1",
            "script_sig": sig, "creative_id": "crlegacy"
        })
        r = gate(st, "snap", script="hello world")
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "EXACT_DUPLICATE")

class TestAtomicRecord(unittest.TestCase):
    def test_blocked_bag_leaves_state_identical(self):
        st = _fresh_state()
        before = dict(st)
        bag = candidate(script="asal")
        bag["_fp"]["script_fingerprint"]["value"] = "0" * 64
        r = record(st, "snap", script="asal", candidate_bag=bag)
        self.assertFalse(r["ok"])
        self.assertEqual(st, before)

    def test_blocked_ledger_leaves_state_identical(self):
        st = _fresh_state()
        st["noveltyLedger"].append({"channel": "snap", "_fp": "junk"})
        before = dict(st)
        r = record(st, "snap", script="new", job_id="j1")
        self.assertFalse(r["ok"])
        self.assertEqual(st, before)

    def test_derivative_does_not_consume_ledger_slot(self):
        st = _fresh_state()
        r = record(st, "snap", job_id="orig", script="original", kind="song")
        self.assertTrue(r["ok"])
        r = record(st, "snap", job_id="deriv", script="remix", kind="remix",
                   master_id=st["noveltyEvents"][-1]["creative_id"])
        self.assertTrue(r["ok"])
        self.assertNotIn("deriv", [e["job_id"] for e in st["noveltyLedger"]])
        self.assertEqual(len(st["noveltyEvents"]), 2)

    def test_ledger_cap_preserved(self):
        # 24 Dec: pehle 2100 sequential record chalata tha — har
        # record poora ledger validate karta hai, isliye test
        # O(n^2) hokar 280s timeout paar kar gaya (asal cap
        # parkhna maksad tha, raftaar nahi). Ab ledger asal
        # entry shape (candidate sig/fp, canon store nahi hota)
        # se cap tak bhara jata hai, phir 100 asal record cap
        # paar karte hain: ledger cap par hi rahe, sabse purane
        # trim hon, naye maujood hon, events poore ginein.
        import copy
        st = _fresh_state()
        r = record(st, "snap", job_id="job0", script="script 0")
        self.assertTrue(r["ok"], r)
        tmpl = st["noveltyLedger"][0]
        led = []
        for i in range(MAX_LEGACY_LEDGER):
            e = copy.deepcopy(tmpl)
            e["job_id"] = f"job{i}"
            e["seq"] = i + 1
            cand = candidate(script=f"script {i}")
            e["script_sig"] = cand["script_sig"]
            e["_fp"] = {k: v for k, v in cand["_fp"].items()
                        if not k.endswith("_canon")}
            led.append(e)
        st = {"noveltyLedger": led, "noveltyEvents": [
            {"event_id": f"e{i}", "seq": i + 1}
            for i in range(MAX_LEGACY_LEDGER)]}
        for i in range(MAX_LEGACY_LEDGER, MAX_LEGACY_LEDGER + 100):
            r = record(st, "snap", job_id=f"job{i}",
                       script=f"script {i}")
            self.assertTrue(r["ok"], r)
        self.assertEqual(len(st["noveltyLedger"]), MAX_LEGACY_LEDGER)
        self.assertEqual(len(st["noveltyEvents"]),
                         MAX_LEGACY_LEDGER + 100)
        job_ids = [e["job_id"] for e in st["noveltyLedger"]]
        self.assertEqual(job_ids[0], "job100")
        self.assertEqual(job_ids[-1],
                         f"job{MAX_LEGACY_LEDGER + 99}")

class TestSecretHygiene(unittest.TestCase):
    def test_blocked_reason_detail_no_echo(self):
        st = _fresh_state()
        r = record(st, "snap", script="secret script", job_id="secretjob",
                   candidate_bag={"evil": "secretbag"})
        self.assertFalse(r["ok"])
        self.assertNotIn("secret script", str(r))
        self.assertNotIn("secretjob", str(r))
        self.assertNotIn("secretbag", str(r))

    def test_blocked_wajah_no_echo(self):
        st = _fresh_state()
        r = record(st, "snap", script="secret script", job_id="secretjob",
                   candidate_bag={"evil": "secretbag"})
        self.assertFalse(r["ok"])
        self.assertNotIn("secret script", r.get("wajah", ""))
        self.assertNotIn("secretjob", r.get("wajah", ""))
        self.assertNotIn("secretbag", r.get("wajah", ""))

class TestPreservedBehaviours(unittest.TestCase):
    def test_snap_script_only_ok(self):
        st = _fresh_state()
        r = gate(st, "snap", script="some script")
        self.assertTrue(r["ok"])
        self.assertEqual(r["verdict"], "DISTINCT")

    def test_ramtech_topic_only_ok(self):
        st = _fresh_state()
        r = gate(st, "ramtech", topic="topic only")
        self.assertTrue(r["ok"])

    def test_ramtech_hook_only_ok(self):
        st = _fresh_state()
        r = gate(st, "ramtech", hook="hook only")
        self.assertTrue(r["ok"])

    def test_ramtech_script_only_ok(self):
        st = _fresh_state()
        r = gate(st, "ramtech", script="script only")
        self.assertTrue(r["ok"])

    def test_ramtech_visual_only_blocked(self):
        st = _fresh_state()
        r = gate(st, "ramtech", visual="visual only")
        self.assertFalse(r["ok"])

    def test_channel_independence(self):
        st = _fresh_state()
        record(st, "snap", script="scriptA")
        r = gate(st, "editing", script="scriptA")
        self.assertTrue(r["ok"])

    def test_legacy_sig_repeat_blocked(self):
        st = _fresh_state()
        sig = _sig("hello world")
        st["noveltyLedger"].append({
            "channel": "snap", "job_id": "legacy1",
            "script_sig": sig, "creative_id": "crlegacy"
        })
        r = gate(st, "snap", script="hello world")
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "EXACT_DUPLICATE")

    def test_61_records_last60_excludes_oldest(self):
        st = _fresh_state()
        for i in range(61):
            r = record(st, "snap", job_id=f"job{i}", script=f"script {i}")
            self.assertTrue(r["ok"], r)
        last60 = _last60(st, "snap")
        self.assertEqual(len(last60), 60)
        self.assertNotIn("job0", [e["job_id"] for e in last60])
        self.assertIn("job60", [e["job_id"] for e in last60])
        self.assertEqual(len(st["noveltyEvents"]), 61)

    def test_visual_64_hex_asset_kind(self):
        sha = "a" * 64
        cand = candidate(visual=sha)
        fp = cand["_fp"]["visual_fingerprint"]
        self.assertEqual(fp["kind"], "asset")
        self.assertEqual(fp["value"], sha.lower())

    def test_hindi_canon(self):
        text = "नमस्ते\u200bदुनिया"
        self.assertEqual(_canon(text), "नमस्ते दुनिया")
        self.assertEqual(len(_sig(text)), 16)

    def test_reserve_release_fail_closed(self):
        from novelty_registry import reserve_candidate, release_reservation
        st = _fresh_state()
        r = reserve_candidate(st, "snap", script="x")
        self.assertFalse(r["ok"])
        r = release_reservation(st, "rid")
        self.assertFalse(r["ok"])

    def test_strip_canon_fp(self):
        fp = {"script_fingerprint": {"value": "x"}, "script_canon": "y"}
        stripped = strip_canon_fp(fp)
        self.assertNotIn("script_canon", stripped)
        self.assertIn("script_fingerprint", stripped)

class TestApplyLaneFixes(unittest.TestCase):
    """15 Dec apply-lane jaanch mein mile chhed."""

    def test_any_sig_field_must_be_16hex(self):
        # Jaana-pehchana field hi nahi — har *_sig lazmi 16-hex.
        st = _fresh_state()
        st["noveltyLedger"].append({"channel": "snap", "title_sig": "",
                                    "_fp": {"script_fingerprint":
                                            {"value": "x"}}})
        self.assertFalse(gate(st, "snap", script="new")["ok"])
        self.assertFalse(record(st, "snap", script="new",
                                job_id="j1")["ok"])
        self.assertEqual(st["noveltyEvents"], [])

    def test_bag_sig_for_absent_dimension_blocked(self):
        # Script khaali, bag mein forged script_sig — ledger poison.
        st = _fresh_state()
        bag = candidate(hook="asal hook")
        bag["script_sig"] = "a" * 16
        r = record(st, "snap", hook="asal hook", candidate_bag=bag)
        self.assertFalse(r["ok"])
        self.assertEqual(st, _fresh_state())

    def test_bag_forged_structure_fp_sanitized_not_stored(self):
        # Non-primary dim mismatch block nahi (legit reserve/commit
        # subset-kwargs flow), par forged value store kabhi nahi —
        # gate roop hi ledger/event mein jata hai.
        st = _fresh_state()
        bag = candidate(script="asal")
        bag["_fp"]["structure_fingerprint"] = {"value": "0" * 64,
                                               "version": "fp-v1"}
        bag["_fp"]["topic_fingerprint"] = {"value": "1" * 64,
                                           "version": "fp-v1"}
        r = record(st, "snap", script="asal", candidate_bag=bag)
        self.assertTrue(r["ok"], r)
        entry = st["noveltyLedger"][0]
        self.assertIsNone(entry["_fp"]["structure_fingerprint"])
        self.assertNotEqual(entry["_fp"]["topic_fingerprint"]["value"],
                            "1" * 64)
        self.assertNotIn("0" * 64, str(st))

    def test_bag_unknown_fingerprint_dim_blocked(self):
        st = _fresh_state()
        bag = candidate(script="asal")
        bag["_fp"]["evil_fingerprint"] = {"value": "0" * 64}
        r = record(st, "snap", script="asal", candidate_bag=bag)
        self.assertFalse(r["ok"])
        self.assertEqual(st, _fresh_state())

    def test_legit_minhash_bag_and_ledger_ok(self):
        # attach_shingles wala asal bag: minhash sahit record ho,
        # phir wahi ledger agli gate ko blocked na kare.
        st = _fresh_state()
        bag = candidate(script="asal script yahan", hook="asal hook")
        bag["_fp"]["script_fingerprint"]["minhash"] = [7] * 64
        r = record(st, "snap", script="asal script yahan",
                   hook="asal hook", candidate_bag=bag)
        self.assertTrue(r["ok"], r)
        r2 = gate(st, "snap", script="bilkul alag script", hook="alag")
        self.assertTrue(r2["ok"], r2)

    def test_ramtech_hook_sig_algorithm_allowed_forged_blocked(self):
        # Asal RamTech bag: hook_sig ramtech algorithm se, gate sig se
        # alag — record hona chahiye; forged hook_sig band.
        import hashlib
        def ramtech_sig(t):
            t = "".join(t.lower().split())
            return hashlib.sha256(f"{len(t)}|{t}".encode()).hexdigest()[:16]
        st = _fresh_state()
        bag = candidate(script="crm topic", topic="crm topic",
                        hook="hook words", kind="ramtech")
        bag["hook_sig"] = ramtech_sig("hook words")
        bag["topic_sig"] = ramtech_sig("crm topic")
        r = record(st, "ramtech", script="crm topic", topic="crm topic",
                   hook="hook words", kind="ramtech", candidate_bag=bag)
        self.assertTrue(r["ok"], r)
        st2 = _fresh_state()
        bag2 = candidate(script="crm topic", topic="crm topic",
                         hook="hook words", kind="ramtech")
        bag2["hook_sig"] = "f" * 16
        r2 = record(st2, "ramtech", script="crm topic", topic="crm topic",
                    hook="hook words", kind="ramtech", candidate_bag=bag2)
        self.assertFalse(r2["ok"])
        self.assertEqual(st2, _fresh_state())

    def test_minhash_garbage_blocked(self):
        st = _fresh_state()
        bag = candidate(script="asal")
        bag["_fp"]["script_fingerprint"]["minhash"] = ["junk"]
        r = record(st, "snap", script="asal", candidate_bag=bag)
        self.assertFalse(r["ok"])
        self.assertEqual(st, _fresh_state())

if __name__ == "__main__":
    unittest.main()
