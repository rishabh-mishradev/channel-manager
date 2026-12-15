# pipeline/tests/test_novelty_persistence_hardening.py
# Draft (MERCURY-NOVELTY-PERSISTENCE-HARDENING-15DEC) script-style test ka
# unittest roop — wahi checks, par sys.modules fake-injection/sys.exit nahi,
# taaki poori suite ke saath surakshit chale. reserve sirf is file ke andar
# patch hota hai aur tearDown mein wapas asal ho jaata hai.
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import novelty_persistence as np


def _fake_reserve(state, channel=None, job_id=None, candidate_fp=None,
                  now_iso=None, ttl_seconds=3600, lease_owner="nightly"):
    reservations = state.setdefault("noveltyReservations", [])
    for res in reservations:
        if (res.get("status") == "RESERVED" and res.get("job_id") == job_id
                and res.get("channel") == channel):
            return {"ok": True, "duplicate": True, "reservation": copy.deepcopy(res)}
    new_res = {
        "reservation_id": "res-%d" % (len(reservations) + 1),
        "status": "RESERVED", "lease_owner": lease_owner, "job_id": job_id,
        "channel": channel, "expires_at": "2099-01-01T00:00:00Z",
        "lease_version": 1,
    }
    reservations.append(new_res)
    return {"ok": True, "reservation": copy.deepcopy(new_res)}


class FakeClient:
    def __init__(self, state=None):
        self.state = state if state is not None else {}
        self.fetch_calls = 0
        self.upsert_calls = 0
        self.fetch_error = None
        self.upsert_error = None
        self.conflict_once = False
        self.fetch_override = None

    def fetch(self):
        self.fetch_calls += 1
        if self.fetch_error:
            raise self.fetch_error
        if self.fetch_override is not None:
            return copy.deepcopy(self.fetch_override)
        return copy.deepcopy(self.state)

    def upsert(self, state):
        self.upsert_calls += 1
        if self.upsert_error:
            raise self.upsert_error
        if self.conflict_once:
            self.conflict_once = False
            raise type("SupabaseConflictError", (Exception,), {})("conflict")
        self.state = copy.deepcopy(state)


NOW = "2024-01-01T00:00:00Z"


class TestMergeEvents(unittest.TestCase):
    def test_malformed_raises(self):
        bad = [
            ([42], [], []), ([], ["x"], []),
            ([{"event_id": ["a"]}], [], []),
            ([{"event_id": "  "}], [], []),
            ([{"event_id": ""}], [], []),
            ([{"event_id": "a", "seq": "1"}], [], []),
            ([{"event_id": "a", "seq": float("nan")}], [], []),
            ([{"event_id": "a", "seq": True}], [], []),
            ([{"event_id": "a", "seq": -1}], [], []),
            ([{"event_id": 123}], [], []),
        ]
        for args in bad:
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    np._merge_events(*args)

    def test_missing_seq_ok(self):
        result = np._merge_events([{"event_id": "a", "data": 1}], [], [])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["event_id"], "a")

    def test_no_aliasing(self):
        src = {"event_id": "a", "seq": 1, "data": {"x": 1}}
        result = np._merge_events([src], [], [])
        result[0]["data"]["x"] = 999
        self.assertEqual(src["data"]["x"], 1)

    def test_higher_seq_wins(self):
        result = np._merge_events(
            [{"event_id": "e1", "seq": 1, "v": "base"}],
            [{"event_id": "e1", "seq": 2, "v": "local"}], [])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["v"], "local")

    def test_no_id_kept(self):
        self.assertEqual(len(np._merge_events([{"v": 1}], [{"v": 2}], [])), 2)


class TestMergeReservations(unittest.TestCase):
    def test_malformed_raises(self):
        bad = [
            [42], [{"reservation_id": ["a"]}], [{"status": "RESERVED"}],
            [{"reservation_id": "r1", "lease_version": "1"}],
            [{"reservation_id": "r1", "lease_version": True}],
            [{"reservation_id": "r1", "status": 123}],
        ]
        for src in bad:
            with self.subTest(src=src):
                with self.assertRaises(ValueError):
                    np._merge_reservations(src, [], [], [])

    def test_lowercase_generated_terminal_wins(self):
        result = np._merge_reservations(
            [{"reservation_id": "r1", "status": "generated", "lease_version": 1}],
            [{"reservation_id": "r1", "status": "RESERVED", "lease_version": 9}],
            [], [])
        self.assertEqual(result[0]["status"], "generated")

    def test_terminal_beats_non_terminal(self):
        result = np._merge_reservations(
            [{"reservation_id": "r1", "status": "RELEASED", "lease_version": 1}],
            [{"reservation_id": "r1", "status": "RESERVED", "lease_version": 9}],
            [], [])
        self.assertEqual(result[0]["status"], "RELEASED")

    def test_no_aliasing(self):
        src = {"reservation_id": "r1", "status": "RESERVED", "lease_version": 1}
        result = np._merge_reservations([src], [], [], [])
        result[0]["status"] = "CHANGED"
        self.assertEqual(src["status"], "RESERVED")


class TestMergeLedgerAndKeys(unittest.TestCase):
    def test_ledger_malformed_raises(self):
        bad = [[42], [{"job_id": "j1", "fp_sig": ["a"]}],
               [{"job_id": ["j1"]}], [{"job_id": "j1", "channel": "  "}]]
        for src in bad:
            with self.subTest(src=src):
                with self.assertRaises(ValueError):
                    np._merge_ledger(src, [], [])

    def test_ledger_missing_job_kept_and_no_aliasing(self):
        self.assertEqual(len(np._merge_ledger([{"v": 1}], [], [])), 1)
        src = {"job_id": "j1", "channel": "c", "fp_sig": "abc"}
        result = np._merge_ledger([src], [], [])
        result[0]["fp_sig"] = "CHANGED"
        self.assertEqual(src["fp_sig"], "abc")

    def test_keys_malformed_raises(self):
        bad = [("x", {}, {}, []), ({}, "x", {}, []), ({}, {}, "x", []),
               ({}, {}, {}, "notalist"),
               ({"noveltyEvents": "x"}, {}, {}, []),
               ({}, {"noveltyReservations": 5}, {}, [])]
        for args in bad:
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    np.merge_novelty_keys(*args)

    def test_keys_normal_merge(self):
        result = np.merge_novelty_keys(
            {"noveltyEvents": [{"event_id": "e1", "seq": 1}]},
            {"noveltyEvents": [{"event_id": "e2", "seq": 2}]}, {}, [])
        self.assertEqual(len(result["noveltyEvents"]), 2)


class TestRedact(unittest.TestCase):
    def test_redact(self):
        self.assertEqual(np._redact("token=abc123"), "token=<redacted>")
        self.assertEqual(np._redact("key=secret"), "key=<redacted>")
        self.assertEqual(np._redact("password=hunter2"), "password=<redacted>")
        self.assertEqual(np._redact("apikey=xyz"), "apikey=<redacted>")
        self.assertEqual(np._redact("Bearer abc.def-ghi"), "Bearer <redacted>")
        self.assertIn("Authorization=<redacted>",
                      np._redact("Authorization: Bearer abc123"))
        self.assertLessEqual(len(np._redact("x" * 500)), 200)


class TestReserveWithCas(unittest.TestCase):
    def setUp(self):
        self._orig_reserve = np.reserve
        np.reserve = _fake_reserve

    def tearDown(self):
        np.reserve = self._orig_reserve

    def _cas(self, client, **kw):
        kw.setdefault("channel", "c")
        kw.setdefault("job_id", "j")
        kw.setdefault("candidate_fp", {})
        kw.setdefault("now_iso", NOW)
        return np.reserve_with_cas(client, **kw)

    def test_max_attempts_validation(self):
        for bad in ("3", 0, -1, True, 11):
            with self.subTest(bad=bad):
                result = self._cas(FakeClient({}), max_attempts=bad)
                self.assertFalse(result["ok"])
                self.assertEqual(result["status"], "block")
        self.assertTrue(self._cas(FakeClient({}), max_attempts=1)["ok"])
        result = self._cas(FakeClient({}), candidate_fp="notadict")
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "block")
        for bad_now in ("garbage", 123, None):
            with self.subTest(now=bad_now):
                self.assertFalse(self._cas(FakeClient({}), now_iso=bad_now)["ok"])

    def test_read_after_write_verification(self):
        base = {"reservation_id": "res-1", "status": "RESERVED",
                "lease_owner": "nightly", "job_id": "j", "channel": "c",
                "expires_at": "2099-01-01T00:00:00Z"}
        variants = [
            [{**base, "status": "RELEASED"}],
            [{**base, "expires_at": "2020-01-01T00:00:00Z"}],
            [dict(base), dict(base)],
            [{**base, "lease_owner": "someone-else"}],
            [{**base, "job_id": "wrong-job"}],
            [{**base, "channel": "wrong-channel"}],
        ]
        for rows in variants:
            with self.subTest(rows=rows):
                client = FakeClient({})
                client.fetch_override = {"noveltyReservations": rows}
                result = self._cas(client)
                self.assertFalse(result["ok"])
                self.assertEqual(result["status"], "block")
        for override in ("notadict", {"noveltyReservations": "notalist"}):
            client = FakeClient({})
            client.fetch_override = override
            result = self._cas(client)
            self.assertFalse(result["ok"])
            self.assertEqual(result["status"], "block")

    def test_error_redaction(self):
        client = FakeClient({})
        client.fetch_error = Exception("token=supersecret123")
        result = self._cas(client)
        self.assertNotIn("supersecret123", result["wajah"])
        self.assertIn("token=<redacted>", result["wajah"])
        client = FakeClient({})
        client.upsert_error = Exception("Bearer abc.def-ghi")
        result = self._cas(client)
        self.assertNotIn("abc.def-ghi", result["wajah"])
        self.assertIn("Bearer <redacted>", result["wajah"])

    def test_conflict_retry_and_hold(self):
        client = FakeClient({})
        client.conflict_once = True
        result = self._cas(client)
        self.assertTrue(result["ok"])
        self.assertEqual(client.upsert_calls, 2)
        client = FakeClient({})
        client.upsert_error = type("SupabaseConflictError", (Exception,), {})("conflict")
        result = self._cas(client, max_attempts=2)
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "hold")
        self.assertEqual(result["verdict"], "NOVELTY_CAS_CONFLICT")

    def test_duplicate_skips_upsert_same_owner(self):
        state = {"noveltyReservations": [
            {"reservation_id": "res-1", "status": "RESERVED",
             "lease_owner": "nightly", "job_id": "j", "channel": "c",
             "expires_at": "2099-01-01T00:00:00Z", "lease_version": 1}]}
        client = FakeClient(state)
        result = self._cas(client)
        self.assertTrue(result["ok"])
        self.assertTrue(result["duplicate"])
        self.assertEqual(client.upsert_calls, 0)

    def test_duplicate_other_owner_blocked(self):
        state = {"noveltyReservations": [
            {"reservation_id": "res-1", "status": "RESERVED",
             "lease_owner": "koi-aur", "job_id": "j", "channel": "c",
             "expires_at": "2099-01-01T00:00:00Z", "lease_version": 1}]}
        client = FakeClient(state)
        result = self._cas(client)
        self.assertFalse(result["ok"])
        self.assertEqual(client.upsert_calls, 0)

    def test_block_returned_as_is(self):
        np.reserve = lambda state, **kw: {
            "ok": False, "status": "block",
            "verdict": "NOVELTY_CHECK_BLOCKED", "wajah": "test block"}
        result = self._cas(FakeClient({}))
        self.assertFalse(result["ok"])
        self.assertEqual(result["wajah"], "test block")


if __name__ == "__main__":
    unittest.main()
