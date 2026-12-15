#!/usr/bin/env python3
"""Guardrails hardening (15 Dec Mercury draft, asal code par splice).

Malformed counts key broken/quarantine (cap reset nahi), kill galat type
fail-closed, concurrent lock, title redact. Network/post bilkul nahi.
Chalao: python3 -m unittest pipeline.tests.test_guardrails_hardening_15dec
ya seedha ye file (pipeline folder sys.path mein khud judta hai).
"""
import datetime
import glob
import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import guardrails as g  # noqa: E402

NOW = datetime.datetime(2026, 12, 20, 10, tzinfo=g.IST)


def led(data):
    fd, p = tempfile.mkstemp(suffix=".json")
    os.write(fd, json.dumps(data).encode())
    os.close(fd)
    return g.PublishLedger(p), p


class TestGuardrailsHardening(unittest.TestCase):
    def test_malformed_keys_broken(self):
        for k in ["2026-12-20:snap:youtube ", "2026-12-20:SNAP:youtube",
                  "2026-12-20:snap:youtube:extra", "junk",
                  "2026-13-40:snap:youtube", "2026-02-30:snap:youtube"]:
            l, p = led({"counts": {k: 99}, "log": []})
            self.assertTrue(l.broken, k)
            self.assertEqual(l.count_today("snap", "youtube", NOW), g.SENTINEL)
            self.assertFalse(
                l.can_publish("snap", "youtube", approved=True,
                              env={}, now=NOW)["ok"], k)
            # cap reset nahi: asal file quarantine mein gayi, nayi khaali
            # ledger chupke se nahi bani
            self.assertFalse(os.path.exists(p), k)
            self.assertTrue(glob.glob(p + ".corrupt.*.bak"), k)

    def test_valid_ledger_cap(self):
        l, p = led({"counts": {"2026-12-20:snap:youtube": 2},
                    "log": [{"date_ist": "2026-12-20", "channel": "snap",
                             "platform": "youtube", "title": "hi"}]})
        self.assertFalse(l.broken)
        self.assertFalse(l.can_publish("snap", "youtube", approved=True,
                                       env={}, now=NOW)["ok"])

    def test_kill_file_bad_type(self):
        self.assertTrue(g.kill_switch_on(kill_file=123, env={})[0])
        self.assertTrue(g.kill_switch_on(kill_file=["x"], env={})[0])
        self.assertTrue(g.kill_switch_on(env={"PUBLISH_KILL_FILE": ["x"]})[0])
        self.assertTrue(g.kill_switch_on(env=123)[0])  # env galat type bhi band
        self.assertFalse(g.kill_switch_on(env={})[0])

    def test_concurrent_no_lost(self):
        l1, p = led({"counts": {}, "log": []})
        l2 = g.PublishLedger(p)
        l1.record_publish("snap", "youtube", "a", NOW)
        l2.record_publish("snap", "youtube", "b", NOW)
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        self.assertEqual(d["counts"]["2026-12-20:snap:youtube"], 2)
        self.assertEqual(len(d["log"]), 2)
        self.assertFalse(os.path.exists(p + ".lock"))

    def test_title_scrub(self):
        l, p = led({"counts": {}, "log": []})
        l.record_publish("snap", "youtube",
                         "mail a@b.com phone +919876543210 token "
                         + "A" * 45 + " \u202eevil", NOW)
        with open(p, encoding="utf-8") as f:
            t = json.load(f)["log"][0]["title"]
        self.assertNotIn("a@b.com", t)
        self.assertNotIn("9876543210", t)
        self.assertNotIn("A" * 45, t)
        self.assertNotIn("\u202e", t)

    def test_normal_title_bacha(self):
        l, p = led({"counts": {}, "log": []})
        l.record_publish("snap", "youtube", "Shayari reel — intezaar 2026", NOW)
        with open(p, encoding="utf-8") as f:
            t = json.load(f)["log"][0]["title"]
        self.assertEqual(t, "Shayari reel — intezaar 2026")

    def test_log_junk_broken(self):
        l, p = led({"counts": {}, "log": [{"x": "y" * 1000}]})
        self.assertTrue(l.broken)
        l, p = led({"counts": {}, "log": [
            {"date_ist": "2026-13-01", "channel": "snap",
             "platform": "youtube", "title": "x"}]})
        self.assertTrue(l.broken)

    def test_unhashable_no_crash(self):
        l, p = led({"counts": {}, "log": []})
        self.assertEqual(l.count_today(["snap"], "youtube", NOW), g.SENTINEL)
        self.assertFalse(l.can_publish(["snap"], "youtube", approved=True,
                                       env={}, now=NOW)["ok"])
        # platform unhashable par bhi crash nahi (draft mein dc.get crash tha)
        self.assertFalse(l.can_publish("snap", ["youtube"], approved=True,
                                       env={}, now=NOW)["ok"])

    def test_lock_released_on_corrupt_reload(self):
        l, p = led({"counts": {}, "log": []})
        with open(p, "w", encoding="utf-8") as f:
            f.write("{corrupt")
        with self.assertRaises(Exception):
            l.record_publish("snap", "youtube", "x", NOW)
        self.assertFalse(os.path.exists(p + ".lock"))

    def test_fresh_lock_timeout_fail_closed(self):
        l, p = led({"counts": {}, "log": []})
        with open(p + ".lock", "w", encoding="utf-8") as f:
            f.write("99999")
        old = g.LOCK_TIMEOUT
        g.LOCK_TIMEOUT = 0.2
        try:
            with self.assertRaises(RuntimeError):
                l.record_publish("snap", "youtube", "x", NOW)
        finally:
            g.LOCK_TIMEOUT = old
            os.unlink(p + ".lock")

    def test_stale_lock_tootta_hai(self):
        l, p = led({"counts": {}, "log": []})
        with open(p + ".lock", "w", encoding="utf-8") as f:
            f.write("99999")
        purana = time.time() - g.LOCK_STALE_AFTER - 10
        os.utime(p + ".lock", (purana, purana))
        self.assertEqual(l.record_publish("snap", "youtube", "x", NOW), 1)
        self.assertFalse(os.path.exists(p + ".lock"))

    def test_nayi_directory_mein_pehla_record(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "naya", "ledger.json")
            l = g.PublishLedger(p)
            self.assertEqual(l.record_publish("snap", "youtube", "x", NOW), 1)
            self.assertEqual(
                g.PublishLedger(p).count_today("snap", "youtube", NOW), 1)

    def test_cap_se_upar_bhi_sach_record(self):
        # semantics nahi badla: record sach likhta hai, rok can_publish ki hai
        l, p = led({"counts": {"2026-12-20:snap:youtube": 5}, "log": []})
        self.assertEqual(l.record_publish("snap", "youtube", "x", NOW), 6)


if __name__ == "__main__":
    unittest.main()
