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

    def test_keepalive_inet_aton_blocked(self):
        for bad in ("https://0177.0.0.1", "https://0x7f000001",
                    "https://127.1", "https://100.64.0.1",
                    "https://example.com/../admin",
                    "https://example.com/%2e%2e/admin",
                    "https://example.com%2eevil.com",
                    "https://example.com:80"):
            r = ops.supabase_keepalive(
                env={"SUPABASE_URL": bad, "SUPABASE_ANON_KEY": "k"},
                opener=lambda url, key: 200)
            self.assertTrue(r["dry_run"] and not r["ok"], bad)
        # valid stays valid
        r = ops.supabase_keepalive(
            env={"SUPABASE_URL": "https://xyz.supabase.co",
                 "SUPABASE_ANON_KEY": "k"},
            opener=lambda url, key: 200)
        self.assertTrue(r["ok"])

    def test_keepalive_status_strict_int(self):
        for bad_status in (200.9, "200", True, 199, 300, None):
            r = ops.supabase_keepalive(
                env={"SUPABASE_URL": "https://x.supabase.co",
                     "SUPABASE_ANON_KEY": "k"},
                opener=lambda url, key: bad_status)
            self.assertFalse(r["ok"], repr(bad_status))

    def test_scrub_extra_patterns(self):
        self.assertEqual(ops._scrub("ya29.abc123"), "<secret-scrubbed>")
        self.assertEqual(
            ops._scrub("Authorization: Basic dXNlcjpwYXNz"),
            "<secret-scrubbed>")
        self.assertEqual(ops._scrub("ghp_abcdefghijklmnop"), "<secret-scrubbed>")
        self.assertEqual(ops._scrub("xoxb-1234567890"), "<secret-scrubbed>")  # secret-scan:ignore-line
        self.assertEqual(ops._scrub("sk-abcdefghijklmnopqrst"), "<secret-scrubbed>")  # secret-scan:ignore-line
        self.assertEqual(ops._scrub("123456789:AAH4xT0kEnVaLuE"),
                         "<secret-scrubbed>")
        self.assertEqual(ops._scrub("eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abc"),
                         "<secret-scrubbed>")
        # Hinglish untouched
        self.assertEqual(ops._scrub("ye bahut badhiya idea hai"), "ye bahut badhiya idea hai")

    def test_normalize_hook_filters(self):
        ok, hook, err = ops._normalize_hook({
            "hook_line": "  Hello\nWorld  ",
            "api_key": "secret123",
            "nested": {"a": 1},
            "created_at": "2026-01-01",
            "notes": "my token is abc",
        })
        self.assertTrue(ok)
        self.assertEqual(hook["hook_line"], "Hello World")
        self.assertNotIn("api_key", hook)
        self.assertNotIn("nested", hook)
        self.assertIn("created_at", hook)
        self.assertNotIn("notes", hook)

    def test_validate_topic_control_bidi_secret(self):
        self.assertFalse(ops._validate_channel_topic("snap", "a\x00b")[0])
        self.assertFalse(ops._validate_channel_topic("snap", "a\u202eb")[0])
        self.assertFalse(ops._validate_channel_topic("snap", "token abc")[0])
        self.assertTrue(ops._validate_channel_topic("snap", "shayari intezaar")[0])

    def test_morning_alert_zero_ready(self):
        r = ops.morning_alert([])
        self.assertTrue(r["ok"] and not r["sent"] and r["count"] == 0)
        self.assertIn("wajah", r)

    def test_morning_alert_dedupe_and_scrub(self):
        plans = [
            {"channel": "snap", "hook": {"hook_line": "same"}},
            {"channel": "snap", "hook": {"hook_line": "same"}},
            {"channel": "ramtech", "hook": {"hook_line": "same"}},
        ]
        # monkeypatch send_alert to capture call
        calls = []
        orig = ops.send_alert
        ops.send_alert = lambda msg, kind="approval": (calls.append((msg, kind)), {"ok": True, "token": "leak"})[1]
        try:
            r = ops.morning_alert(plans)
        finally:
            ops.send_alert = orig
        self.assertEqual(r["count"], 2)
        self.assertTrue(r["sent"])
        self.assertEqual(r["status"], {"ok": True})
        self.assertNotIn("token", r["status"])

    def test_ops_report_no_network_by_default(self):
        r = ops.ops_report({"snap": "a", "ramtech": "b", "editing": "c"})
        self.assertEqual(len(r["plans"]), 3)
        self.assertTrue(r["morning_alert"]["dry_run"])
        self.assertTrue(r["supabase_keepalive"]["dry_run"])
        self.assertFalse(r["supabase_keepalive"]["ok"])
        self.assertIn("allow_network=False", r["supabase_keepalive"]["wajah"])

    def test_ops_report_malformed_topics_no_network(self):
        r = ops.ops_report(None)
        self.assertTrue(r["supabase_keepalive"]["dry_run"])
        self.assertFalse(r["supabase_keepalive"]["ok"])

    def test_self_improvement_ist_default(self):
        r = ops.self_improvement([])
        self.assertIn("sunday_review", r)
        self.assertIn("winner_flop", r)
        self.assertIn("rules", r)
        # today default should be IST date
        ist_today = datetime.datetime.now(ops.IST).date()
        self.assertEqual(r["sunday_review"], ist_today.weekday() == 6)

    def test_self_improvement_malformed_today_wajah(self):
        r = ops.self_improvement([], today="not-a-date")
        self.assertIn("wajah", r)
        self.assertIn("IST", r["wajah"])

    def test_self_improvement_rows_tuple(self):
        r = ops.self_improvement(("a", "b"))
        self.assertIn("sunday_review", r)
        self.assertNotIn("wajah", r)

    def test_analytics_checkpoint_rounding(self):
        now = datetime.datetime(2026, 12, 14, 9, tzinfo=ops.IST)
        r = ops.analytics_checkpoints("2026-12-13T09:00:00+05:30", now=now)
        self.assertEqual(r["due"], ["T+6h", "T+24h"])
        self.assertEqual(r["next"], "T+72h")
        self.assertEqual(r["age_hours"], 24.0)

    def test_template_status_deep_scrub(self):
        # monkeypatch _clip_template_status
        orig = ops._clip_template_status
        ops._clip_template_status = lambda: {
            "ok": True,
            "nested": {"token": "abc123", "list": ["fine", "key=secret"]},
        }
        try:
            r = ops._template_status()
        finally:
            ops._clip_template_status = orig
        # Deep scrub should replace secret values anywhere in the structure.
        # The key 'token' itself may be scrubbed; we only assert no secret values survive.
        self.assertNotIn("abc123", str(r))
        self.assertNotIn("key=secret", str(r))
        self.assertIn("<secret-scrubbed>", str(r))
        self.assertIn("fine", str(r))

    def test_meta_refresh_per_channel_guard(self):
        # monkeypatch _meta_channels to return malformed rows
        orig = ops._meta_channels
        ops._meta_channels = lambda env, now=None: {
            "ok": True,
            "channels": {"snap": {"due": True, "expired": False},
                         "ramtech": "garbage"},
        }
        try:
            r = ops.meta_refresh_status(
                env={"IG_TOKEN_SNAP": "x", "IG_TOKEN_RAMTECH": "y"})
        finally:
            ops._meta_channels = orig
        self.assertTrue(r["ok"])
        self.assertTrue(r["due"])
        self.assertIn("ramtech", r["channels"])
        self.assertFalse(r["channels"]["ramtech"]["due"])

    def test_channel_plan_human_entries_tuple_and_ledger_blank(self):
        p = ops.channel_plan("snap", "topic", human_entries=("a", "b"),
                             ledger_path="")
        self.assertIn("human_ratio", p)
        self.assertEqual(p["guardrail"]["error"], "ledger_path blank or non-str")


if __name__ == "__main__":
    unittest.main()
