"""Batch26 lane B — ARCHIVE dry-run jaanch + Netlify legacy guard.

Drafts: MERCURY-ARCHIVE-ENABLE-PATH + MERCURY-NETLIFY-LEGACY-GUARD,
asal code se verify karke. ARCHIVE_ENABLED band hi rahega; dry-run
network/manifest dono zero; dohra archive nahi; fail sachha status.
Netlify publish="." khatra band, root==deploy parity, Cloudflare
deploy (wrangler pages deploy deploy) untouched.
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import storage_archive as sa

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
VALID = {"TELEGRAM_BOT_TOKEN": "123456:" + "A" * 25,
         "TG_ARCHIVE_CHAT_ID": "777777"}


def boom(url, body, headers):
    raise AssertionError("network nahi hona chahiye tha")


class DryRun(unittest.TestCase):
    def _file(self, d, name="reel.mp4", data=b"x" * 100):
        p = os.path.join(d, name)
        with open(p, "wb") as f:
            f.write(data)
        return p

    def test_dry_run_enabled_band_network_manifest_zero(self):
        with tempfile.TemporaryDirectory() as d:
            p, mf = self._file(d), os.path.join(d, "m.json")
            e = sa.archive_file(p, manifest_path=mf, opener=boom,
                                env={"ARCHIVE_DRY_RUN": "true", **VALID})
            self.assertEqual(e["master_status"], "dry-run")
            self.assertEqual(e["would_master_status"], "telegram-master")
            self.assertTrue(e["ok"] and e["non_blocking"] and e["dry_run"])
            self.assertIn("upload NAHI hua", e["status"])
            self.assertFalse(os.path.exists(mf))  # ledger nahi likha
            st = sa.archive_status({"ARCHIVE_DRY_RUN": "true", **VALID})
            self.assertTrue(st["dry_run"])
            self.assertFalse(st["enabled"])  # enable NAHI kiya

    def test_dry_run_enabled_true_par_bhi_jeet_ta_hai(self):
        with tempfile.TemporaryDirectory() as d:
            p, mf = self._file(d), os.path.join(d, "m.json")
            e = sa.archive_file(p, manifest_path=mf, opener=boom,
                                env={"ARCHIVE_ENABLED": "true",
                                     "ARCHIVE_DRY_RUN": "true", **VALID})
            self.assertEqual(e["master_status"], "dry-run")
            self.assertFalse(os.path.exists(mf))

    def test_dry_run_bool_true_nahi_chalta(self):
        # Draft ka `is True` reject: env value string hoti hai.
        with tempfile.TemporaryDirectory() as d:
            p = self._file(d)
            e = sa.archive_file(p, opener=boom,
                                env={"ARCHIVE_DRY_RUN": True, **VALID})
            self.assertEqual(e["master_status"], "route-only")
            self.assertFalse(e["ok"])  # band hai, sachha
            self.assertTrue(e["non_blocking"])

    def test_dry_run_creds_galat_sachhi_rukawat(self):
        with tempfile.TemporaryDirectory() as d:
            p = self._file(d)
            e = sa.archive_file(p, opener=boom,
                                env={"ARCHIVE_DRY_RUN": "true",
                                     "TELEGRAM_BOT_TOKEN": "leakchecktoken",
                                     "TG_ARCHIVE_CHAT_ID": "abc"})
            self.assertFalse(e["ok"])
            self.assertEqual(len(e["dry_run_problems"]), 2)
            self.assertNotIn("leakchecktoken", e["status"])  # leak nahi

    def test_dry_run_badi_file_send_copy_would(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "badi.mp4")
            with open(p, "wb") as f:
                f.truncate(sa.BOT_LIMIT + 1)  # sparse, 50MB+ seema
            e = sa.archive_file(p, opener=boom,
                                env={"ARCHIVE_DRY_RUN": "true", **VALID})
            self.assertEqual(e["kind"], "assets")
            self.assertEqual(e["would_master_status"],
                             "telegram-send-copy-master-pending")
            self.assertTrue(e["ok"])

    def test_dry_run_secret_file_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            p = self._file(d, ".env", b"SECRET=1")
            with self.assertRaises(RuntimeError):
                sa.archive_file(p, opener=boom,
                                env={"ARCHIVE_DRY_RUN": "true", **VALID})


class DohraAurFail(unittest.TestCase):
    def test_dohra_archive_nahi_dry_run_bhi_already(self):
        calls = []

        def opener(url, body, headers):
            calls.append(1)
            return {"ok": True, "result": {"message_id": 7}}

        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "reel.mp4")
            open(p, "wb").write(b"x" * 100)
            mf = os.path.join(d, "m.json")
            env = {"ARCHIVE_ENABLED": "true", **VALID}
            e1 = sa.archive_file(p, manifest_path=mf, env=env, opener=opener)
            self.assertTrue(e1["ok"])
            e2 = sa.archive_file(p, manifest_path=mf, env=env, opener=opener)
            self.assertIn("already archived", e2["status"])
            self.assertTrue(e2["ok"])
            e3 = sa.archive_file(p, manifest_path=mf, opener=boom,
                                 env={"ARCHIVE_DRY_RUN": "true", **VALID})
            self.assertIn("already archived", e3["status"])
            self.assertEqual(len(calls), 1)  # ek hi upload
            self.assertEqual(len(json.load(open(mf))), 1)

    def test_fail_sachha_status_retry_khula(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "reel.mp4")
            open(p, "wb").write(b"x" * 100)
            mf = os.path.join(d, "m.json")
            env = {"ARCHIVE_ENABLED": "true", **VALID}
            e = sa.archive_file(
                p, manifest_path=mf, env=env,
                opener=lambda u, b, h: {"ok": False,
                                        "description": "chat not found"})
            self.assertEqual(e["master_status"], "telegram-failed")
            self.assertFalse(e["ok"])
            self.assertTrue(e["non_blocking"])  # READY nahi rukega
            self.assertEqual(json.load(open(mf))[0]["master_status"],
                             "telegram-failed")
            e2 = sa.archive_file(
                p, manifest_path=mf, env=env,
                opener=lambda u, b, h: {"ok": True,
                                        "result": {"message_id": 9}})
            self.assertEqual(e2["master_status"], "telegram-master")
            self.assertEqual(len(json.load(open(mf))), 1)  # duplicate nahi

    def test_manifest_write_fail_sachha_crash_nahi(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "reel.mp4")
            open(p, "wb").write(b"x" * 100)
            mf = os.path.join(d, "nahi-hai", "m.json")
            e = sa.archive_file(
                p, manifest_path=mf,
                env={"ARCHIVE_ENABLED": "true", **VALID},
                opener=lambda u, b, h: {"ok": True,
                                        "result": {"message_id": 5}})
            self.assertEqual(e["master_status"], "telegram-master")
            self.assertEqual(e["telegram_message_id"], 5)
            self.assertIn("manifest_error", e)
            self.assertFalse(e["ok"])  # ledger fail = pura ok nahi
            self.assertTrue(e["non_blocking"])


class NetlifyGuard(unittest.TestCase):
    def test_publish_dot_band_parity_cloudflare_untouched(self):
        a = open(os.path.join(ROOT, "netlify.toml"), "rb").read()
        b = open(os.path.join(ROOT, "deploy", "netlify.toml"), "rb").read()
        self.assertEqual(a, b)  # parity jaanch (deploy guard) barkarar
        text = a.decode()
        self.assertNotIn('publish = "."', text)
        self.assertIn('publish = "deploy"', text)
        self.assertIn("exit 1", text)       # build publish se pehle ruke
        self.assertIn('ignore = "true"', text)
        wf = open(os.path.join(
            ROOT, ".github/workflows/deploy-pages.yml"), encoding="utf-8").read()
        self.assertIn("wrangler@4 pages deploy deploy", wf)
        self.assertIn("netlify.toml", wf)   # allowlist/parity mein hai

    def test_archive_enabled_workflow_mein_band_hi(self):
        for wf_name in ("nightly.yml", "checklist-ops.yml"):
            wf = open(os.path.join(
                ROOT, ".github/workflows", wf_name), encoding="utf-8").read()
            self.assertIn('ARCHIVE_ENABLED: "false"', wf)
            self.assertNotIn('ARCHIVE_ENABLED: "true"', wf)


if __name__ == "__main__":
    unittest.main()
