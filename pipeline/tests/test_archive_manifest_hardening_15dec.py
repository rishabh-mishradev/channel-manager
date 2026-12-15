import os, sys, json, math, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import archive_manifest as AM
from datetime import datetime, timezone, timedelta

NOW = datetime(2026, 12, 15, tzinfo=timezone.utc)
OLD = (NOW - timedelta(days=365 * 3)).isoformat()
SHA = "a" * 64

class TestArchiveHardening(unittest.TestCase):
    def test_spoof_master_never_cleanup(self):
        plan = AM.retention_plan([{"file": "m.mp4", "retention_class": "send_copy",
                                   "status": "", "archived_at": OLD}], now=NOW)
        self.assertEqual(plan[0]["decision"], "keep_master")
        self.assertEqual(plan[0]["retention_class"], "master")
    def test_legit_send_copy_and_manual(self):
        plan = AM.retention_plan([
            {"file": "s.mp4", "status": "send-copy", "archived_at": OLD},
            {"file": "h.mp4", "status": "haath se daalo", "archived_at": OLD},
            {"file": "t.txt", "kind": "text", "archived_at": OLD}], now=NOW)
        self.assertEqual([p["decision"] for p in plan],
                         ["cleanup_candidate", "keep_master", "cleanup_candidate"])
    def test_years_invalid_safe_default(self):
        e = [{"file": "s.mp4", "status": "send-copy",
              "archived_at": (NOW - timedelta(days=30)).isoformat()}]
        for bad in (-1, "2", math.nan, math.inf, 10**9, 0, 101, True):
            self.assertEqual(AM.retention_plan(e, now=NOW, years=bad)[0]["decision"], "keep", bad)
    def test_now_garbage_raises(self):
        with self.assertRaises(RuntimeError): AM.retention_plan([], now="x")
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "f.txt"); open(p, "w").write("x")
            with self.assertRaises(RuntimeError): AM.enrich_entry({}, p, now="2026-01-01")
    def test_entries_not_list_one_malformed(self):
        self.assertEqual(AM.verify_manifest("abc"), [{"file": None, "state": "malformed_entry"}])
        self.assertEqual(len(AM.retention_plan("abc", now=NOW)), 1)
    def test_traversal_absolute_symlink_nul(self):
        with tempfile.TemporaryDirectory() as td:
            base = os.path.join(td, "base"); os.mkdir(base)
            secret = os.path.join(td, "secret.txt"); open(secret, "w").write("s")
            os.symlink(secret, os.path.join(base, "link.txt"))
            for name in ("../secret.txt", secret, "link.txt", "a\x00b"):
                st = AM.verify_manifest([{"file": name, "sha256": SHA}], base_dir=base)
                self.assertEqual(st[0]["state"], "path_outside_base", name)
            st = AM.verify_manifest([{"file": "x.txt", "sha256": SHA}], base_dir=123)
            self.assertEqual(st[0]["state"], "path_outside_base")
    def test_sha_states(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "f.txt"); open(p, "wb").write(b"hello")
            real = AM.sha256_file(p)
            st = AM.verify_manifest([{"file": "f.txt", "sha256": real.upper()}], base_dir=td)
            self.assertEqual(st[0]["state"], "local_sha_match")
            st = AM.verify_manifest([{"file": "f.txt", "sha256": "notasha"}], base_dir=td)
            self.assertEqual(st[0]["state"], "unverifiable_malformed")
            st = AM.verify_manifest([{"file": "f.txt"}], base_dir=td)
            self.assertEqual(st[0]["state"], "unverifiable_legacy")
        cases = [({"file": "a.mp4", "sha256": SHA, "telegram_message_id": 1}, "telegram_archived"),
                 ({"file": "a.mp4", "telegram_message_id": 1}, "telegram_archived_legacy"),
                 ({"file": "a.mp4", "sha256": 123, "telegram_message_id": 1}, "telegram_archived_malformed"),
                 ({"file": "a.mp4", "sha256": "zz"}, "unverifiable_malformed"),
                 ({"file": "a.mp4"}, "unverifiable_legacy"),
                 ({"file": "a.mp4", "sha256": SHA}, "missing_local")]
        for entry, want in cases:
            self.assertEqual(AM.verify_manifest([entry])[0]["state"], want, entry)
    def test_append_validation_and_duplicates(self):
        with tempfile.TemporaryDirectory() as td:
            mp = os.path.join(td, "manifest.json")
            _, added = AM.append_entry(mp, {"file": "a.mp4", "kind": "video"})
            self.assertTrue(added)
            _, added = AM.append_entry(mp, {"file": "a.mp4", "kind": "video"})  # bina-sha dup
            self.assertFalse(added)
            _, added = AM.append_entry(mp, {"file": "a.mp4", "kind": "video", "sha256": SHA})  # upgrade
            self.assertTrue(added)
            _, added = AM.append_entry(mp, {"file": "b.mp4", "kind": "video", "sha256": SHA.upper()})
            self.assertFalse(added)  # wahi sha
            for bad in ({"file": "../../etc/passwd"}, {"file": "a.mp4", "sha256": 123},
                        {"file": "a.mp4", "kind": 5}, "notdict"):
                with self.assertRaises(RuntimeError): AM.append_entry(mp, bad)
    def test_enrich_and_summary(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "f.txt"); open(p, "wb").write(b"hello")
            e = AM.enrich_entry({"file": "f.txt", "kind": "text"}, p, now=NOW)
            self.assertEqual(e["retention_class"], "text"); self.assertEqual(len(e["sha256"]), 64)
            with self.assertRaises(RuntimeError): AM.sha256_file(os.path.join(td, "nope"))
        s = AM.summary([{"file": "a.mp4", "sha256": "zz"}, {"file": "b.mp4"},
                        {"file": "c.mp4", "status": "haath se daalo"}], now=NOW)
        self.assertEqual(s["kul"], 3); self.assertEqual(s["unverifiable"], 2)
        self.assertEqual(s["manual_baaki"], 1)

if __name__ == "__main__":
    unittest.main()
