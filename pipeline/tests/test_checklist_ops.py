"""checklist_ops wiring jaanch — module naam ke nahi, chalte hain."""
import datetime, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import checklist_ops as ops


class OpsTest(unittest.TestCase):
    def test_channel_plan_sab_hisse(self):
        p = ops.channel_plan("snap", "shayari intezaar")
        self.assertTrue(p["hook"]["hook_line"])
        self.assertTrue(p["youtube_pack"]["pinned_comment"])
        self.assertTrue(p["instagram_pack"]["hashtags"])
        self.assertTrue(p["safe_zone_layout"]["ok"])
        self.assertIn("cold DM BAN", p["instagram_pack"]["auto_dm_rule"])
        # media nahi = dry-run imaandari se FAIL, nakli pass nahi
        self.assertFalse(p["dry_run"]["ok"])

    def test_keepalive_bina_secret_dry(self):
        r = ops.supabase_keepalive(env={})
        self.assertTrue(r["dry_run"] and not r["ok"])
        r = ops.supabase_keepalive(
            env={"SUPABASE_URL": "https://x.supabase.co",
                 "SUPABASE_ANON_KEY": "k"},
            opener=lambda url, key: 200)
        self.assertTrue(r["ok"] and r["status"] == 200)

    def test_meta_refresh_bina_tareekh(self):
        self.assertFalse(ops.meta_refresh_status(env={})["ok"])
        r = ops.meta_refresh_status(env={"META_TOKEN_ISSUED_AT": "2026-12-13"})
        self.assertTrue(r["ok"] and not r["expired"])

    def test_analytics_checkpoint(self):
        now = datetime.datetime(2026, 12, 14, 9, tzinfo=ops.IST)
        r = ops.analytics_checkpoints("2026-12-13T09:00:00+05:30", now=now)
        self.assertEqual(r["due"], ["T+6h", "T+24h"])
        self.assertEqual(r["next"], "T+72h")

    def test_ops_report_teen_channel(self):
        r = ops.ops_report({"snap": "a", "ramtech": "b", "editing": "c"})
        self.assertEqual(len(r["plans"]), 3)
        self.assertTrue(r["morning_alert"]["dry_run"])


if __name__ == "__main__":
    unittest.main()
