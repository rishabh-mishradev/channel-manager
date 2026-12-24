import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
# test_novelty_registry.py
import unittest
from novelty_registry import (
    gate, record, _last60, candidate, _sig, _canon,
    CHANNELS, COOLDOWN, MAX_LEGACY_LEDGER
)

def _fresh_state():
    return {"noveltyLedger": [], "noveltyEvents": []}

class TestGateFailClosed(unittest.TestCase):
    def test_empty_candidate_snap(self):
        st = _fresh_state()
        r = gate(st, "snap", script="", hook="", topic="")
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "INSUFFICIENT_DATA")

    def test_empty_history_with_valid_candidate(self):
        st = _fresh_state()
        r = gate(st, "snap", script="some script")
        self.assertTrue(r["ok"])
        self.assertEqual(r["verdict"], "DISTINCT")

    def test_invalid_channel(self):
        st = _fresh_state()
        r = gate(st, "bogus")
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "NOVELTY_CHECK_BLOCKED")

class TestRecordAndWindow(unittest.TestCase):
    def test_script_only_record_61_and_oldest_out(self):
        st = _fresh_state()
        for i in range(61):
            r = record(st, "snap", job_id=f"job{i}", script=f"script {i}")
            self.assertTrue(r["ok"], r)
        led = st["noveltyLedger"]
        self.assertEqual(len(led), 61)  # still 61? actually bounded at 2000? we keep all up to 2000
        # after 61, we still have 61 because max is 2000; but we test that oldest is out? No, we haven't exceeded 2000.
        # adjust test: we can artificially set MAX_LEGACY_LEDGER small? We can't, but we can check last60 order.
        last60 = _last60(st, "snap")
        self.assertEqual(len(last60), 60)
        self.assertNotIn("job0", [e["job_id"] for e in last60])  # oldest out
        self.assertIn("job60", [e["job_id"] for e in last60])
        # history retained in events
        self.assertEqual(len(st["noveltyEvents"]), 61)

    def test_channel_independence(self):
        st = _fresh_state()
        record(st, "snap", script="scriptA")
        r = gate(st, "editing", script="scriptA")
        self.assertTrue(r["ok"])  # different channel sees no match

    def test_legacy_repeat(self):
        st = _fresh_state()
        # manually insert a legacy entry without seq and with a sig
        sig = _sig("hello world")
        st["noveltyLedger"].append({
            "channel": "snap", "job_id": "legacy1",
            "script_sig": sig, "creative_id": "crlegacy"
        })
        r = gate(st, "snap", script="hello world")
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "EXACT_DUPLICATE")

    def test_ramtech_tolerance(self):
        st = _fresh_state()
        # ramtech only requires topic OR hook
        r = gate(st, "ramtech", topic="topic only")
        self.assertTrue(r["ok"])
        r = gate(st, "ramtech", hook="hook only")
        self.assertTrue(r["ok"])
        # batch-8 splice: script topic-fallback hai — purana caller
        # contract (channel_manifest ramtech script-only ok) barkarar
        r = gate(st, "ramtech", script="script only")
        self.assertTrue(r["ok"])
        r = gate(st, "ramtech", visual="visual only")
        self.assertFalse(r["ok"])  # primary topic/hook/script nahi

    def test_derivative_no_slot(self):
        st = _fresh_state()
        # record original
        r = record(st, "snap", job_id="orig", script="original", kind="song")
        self.assertTrue(r["ok"])
        # record derivative
        r = record(st, "snap", job_id="deriv", script="remix", kind="remix",
                   master_id=st["noveltyEvents"][-1]["creative_id"])
        self.assertTrue(r["ok"])
        # derivative should NOT be in ledger
        self.assertNotIn("deriv", [e["job_id"] for e in st["noveltyLedger"]])
        self.assertEqual(len(st["noveltyEvents"]), 2)

    def test_duplicate_job_idempotent(self):
        st = _fresh_state()
        r1 = record(st, "snap", job_id="same", script="content")
        self.assertTrue(r1["ok"])
        # A38 (24 Dec): same id + alag script = blocked, duplicate
        # ok nahi. Wahi script idempotent duplicate rahega.
        r2 = record(st, "snap", job_id="same", script="different")
        self.assertFalse(r2.get("ok", True))
        r3 = record(st, "snap", job_id="same", script="content")
        self.assertTrue(r3.get("duplicate", False))
        self.assertEqual(len(st["noveltyEvents"]), 1)

class TestVisualAudioMapping(unittest.TestCase):
    def test_visual_asset(self):
        sha = "a" * 64
        cand = candidate(visual=sha)
        fp = cand["_fp"]["visual_fingerprint"]
        self.assertEqual(fp["kind"], "asset")
        self.assertEqual(fp["value"], sha.lower())

    def test_audio_text(self):
        cand = candidate(audio="some melody")
        fp = cand["_fp"]["audio_fingerprint"]
        self.assertEqual(fp["kind"], "audio_text")
        self.assertTrue(fp["value"])

    def test_empty_becomes_na(self):
        cand = candidate(visual="", audio="")
        self.assertEqual(cand["_fp"]["visual_fingerprint"]["value"], "NOT_AVAILABLE")
        self.assertEqual(cand["_fp"]["audio_fingerprint"]["value"], "NOT_AVAILABLE")

class TestHindi(unittest.TestCase):
    def test_hindi_canonicalization(self):
        # ensure Hindi characters are preserved and zero-width spaces handled
        text = "नमस्ते\u200bदुनिया"
        canon = _canon(text)
        self.assertEqual(canon, "नमस्ते दुनिया")  # zero-width becomes space
        # legacy sig should still work
        s = _sig(text)
        self.assertEqual(len(s), 16)

if __name__ == "__main__":
    unittest.main()

