"""supabase_sync.py hardening jaanch (15 Dec 2026, batch23).

Mercury draft test adapted: asal import pattern; ledger mein nakli
posted_url par entry drop nahi — URL saaf, entry barkarar (duplicate
guard), khaali-URL attempting entry bhi barkarar.
Network bilkul nahi, posting taale chhue nahi.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import supabase_sync as s


class TestValidateUrlHost(unittest.TestCase):
    def test_valid_supabase_url(self):
        self.assertTrue(s._validate_url_host("https://abc123.supabase.co"))
        self.assertTrue(s._validate_url_host(
            "https://abc123.supabase.co/rest/v1/rpc?apikey=x"))
        self.assertTrue(s._validate_url_host(
            "https://abc123.supabase.co/storage/v1/object/sign/"
            "bucket/a%2Fb.mp4?token=abc.def"))

    def test_loopback_roop_band(self):
        for bad in ("https://0x7f000001/", "https://2130706433/",
                    "https://0177.0.0.1/", "https://127.0.0.1/",
                    "https://[::ffff:127.0.0.1]/", "https://[::1]/",
                    "https://127.1/", "https://0x7f.1/",
                    "https://999.1.1.1/", "https://017700000001/"):
            self.assertFalse(s._validate_url_host(bad), bad)

    def test_private_reserved_band(self):
        for bad in ("https://10.0.0.1/", "https://192.168.1.1/",
                    "https://169.254.169.254/", "https://localhost/",
                    "https://foo.local/", "https://foo_localhost/"):
            self.assertFalse(s._validate_url_host(bad), bad)

    def test_bad_port_and_userinfo_band(self):
        self.assertFalse(s._validate_url_host("https://example.com:99999/"))
        self.assertFalse(s._validate_url_host("https://example.com:0/"))
        self.assertFalse(s._validate_url_host("https://example.com:abc/"))
        self.assertFalse(s._validate_url_host(
            "https://user:pass@example.com/"))
        self.assertTrue(s._validate_url_host("https://example.com:8443/"))


class TestRedact(unittest.TestCase):
    def setUp(self):
        self.env = {
            "DATABASE_URL": "postgres://u:p@db.example.com/db",
            "SESSION_COOKIE": "session_cookie_val",
            "MY_AUTH": "my_auth_val",
            "PRIVATE_THING": "private_thing_val",
            "MY_DSN": "dsn_val_xyz",
            "SESSION_ID": "session_id_val",
            "SUPABASE_URL": "https://abc.supabase.co",
            "SUPABASE_SERVICE_ROLE_KEY": "service_key_val",
        }

    def test_env_secret_names_redacted(self):
        text = ("db=postgres://u:p@db.example.com/db "
                "cookie=session_cookie_val auth=my_auth_val "
                "priv=private_thing_val dsn=dsn_val_xyz "
                "sid=session_id_val")
        out = s.redact(text, self.env)
        for leaked in ("session_cookie_val", "my_auth_val",
                       "private_thing_val", "dsn_val_xyz",
                       "session_id_val",
                       "postgres://u:p@db.example.com/db"):
            self.assertNotIn(leaked, out)

    def test_patterns_redacted(self):
        self.assertNotIn("sk_live_abc123",
                         s.redact("api_key: sk_live_abc123", self.env))
        token = "gsk_" + "a" * 24
        self.assertNotIn(token, s.redact("token=" + token, self.env))
        out = s.redact("see https://user:pass@example.com/x", self.env)
        self.assertNotIn("user:pass", out)
        self.assertIn("<redacted>@", out)
        jwt = ("eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0."
               "dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U")
        self.assertNotIn(jwt, s.redact("jwt=" + jwt, self.env))

    def test_hindi_english_untouched(self):
        out = s.redact(
            "नमस्ते दुनिया! Something went wrong with row id 42.",
            self.env)
        self.assertIn("नमस्ते दुनिया!", out)
        self.assertIn("Something went wrong with row id 42.", out)


class TestMergeUsage(unittest.TestCase):
    def test_negative_clamp_bool_ignore(self):
        out = s._merge_usage(
            {"x": {"calls": 10, "last": "2026-01-01T00:00:00Z"}},
            {"x": {"calls": 0, "last": "2026-01-02T00:00:00Z"}},
            {"x": {"calls": 5, "last": "2026-01-03T00:00:00Z"}})
        self.assertEqual(out["x"]["calls"], 0)
        out = s._merge_usage({"x": {"calls": 1}},
                             {"x": {"calls": True}},
                             {"x": {"calls": 2}})
        self.assertEqual(out["x"]["calls"], 1)

    def test_normal_merge(self):
        out = s._merge_usage(
            {"x": {"calls": 5, "last": "2026-01-01T00:00:00Z"}},
            {"x": {"calls": 7, "last": "2026-01-02T00:00:00Z"}},
            {"x": {"calls": 3, "last": "2026-01-03T00:00:00Z"}})
        self.assertEqual(out["x"]["calls"], 5)
        self.assertEqual(out["x"]["last"], "2026-01-03T00:00:00Z")


class TestMergePostingLedger(unittest.TestCase):
    def test_nakli_url_saaf_entry_barkarar(self):
        # Draft entry drop karta tha; asal mein guard bachana zaroori.
        out = s.merge_posting_ledger([{
            "post_id": "p1", "platform": "youtube", "status": "posted",
            "posted_url": "javascript:alert(1)"}])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["posted_url"], "")
        self.assertEqual(out[0]["status"], "posted")

    def test_khaali_url_attempting_barkarar(self):
        out = s.merge_posting_ledger(
            [{"post_id": "p1", "platform": "youtube",
              "status": "attempting"}],
            [{"post_id": "p2", "platform": "instagram",
              "status": "attempting", "posted_url": ""}])
        self.assertEqual(len(out), 2)

    def test_post_id_list_bool_int_drop(self):
        for bad_pid in (["a"], True, 123, "  "):
            out = s.merge_posting_ledger([{
                "post_id": bad_pid, "platform": "youtube",
                "status": "posted",
                "posted_url": "https://example.com"}])
            self.assertEqual(out, [], repr(bad_pid))

    def test_valid_entry_rank_barkarar(self):
        out = s.merge_posting_ledger(
            [{"post_id": "p1", "platform": "youtube",
              "status": "attempting"}],
            [{"post_id": "p1", "platform": "youtube",
              "status": "posted",
              "posted_url": "https://example.com/watch?v=1"}])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["status"], "posted")
        self.assertEqual(out[0]["posted_url"],
                         "https://example.com/watch?v=1")


class TestSafeComponents(unittest.TestCase):
    def test_path_traversal_roop_band(self):
        for bad in ("%2e%2e/secret", "a/b?x=1", "a/b#c",
                    "a/\u202e/secret", "..", "a/../b", "a\\b"):
            self.assertFalse(s._safe_path_component(bad), bad)
        self.assertTrue(s._safe_path_component("a/b/c"))
        self.assertTrue(s._safe_path_component("folder/file.txt"))

    def test_filename_bidi_hidden_band_zwj_ok(self):
        for bad in ("\u202eabc", "..", ".env", "a/b", "a\\b"):
            self.assertFalse(s._safe_filename_component(bad), bad)
        self.assertTrue(s._safe_filename_component("क\u200dष"))
        self.assertTrue(s._safe_filename_component("video_2026.mp4"))

    def test_json_string_bidi_hata_zwj_barkarar(self):
        self.assertNotIn("\u202e", s._safe_json_string("a\u202eb"))
        self.assertNotIn("\u200b", s._safe_json_string("a\u200bb"))
        self.assertEqual(s._safe_json_string("क\u200dष"), "क\u200dष")
        self.assertEqual(s._safe_json_string("नमस्ते दुनिया"),
                         "नमस्ते दुनिया")


class TestPickStateRow(unittest.TestCase):
    def test_timezone_aware_sort(self):
        rows = [
            {"id": "11111111-1111-1111-1111-111111111111",
             "updated_at": "2026-12-15T10:00:00+05:30",
             "data": {"a": 1}},
            {"id": "22222222-2222-2222-2222-222222222222",
             "updated_at": "2026-12-15T06:00:00Z",
             "data": {"b": 2}},
        ]
        row_id, source, data = s.pick_state_row(rows)
        self.assertEqual(row_id, "22222222-2222-2222-2222-222222222222")
        self.assertEqual((source, data), ("user-id", {"b": 2}))

    def test_malformed_updated_at_crash_nahi(self):
        rows = [
            {"id": "11111111-1111-1111-1111-111111111111",
             "updated_at": "garbage", "data": {"a": 1}},
            {"id": "22222222-2222-2222-2222-222222222222",
             "updated_at": "2026-12-15T06:00:00Z", "data": {"b": 2}},
        ]
        row_id, _, data = s.pick_state_row(rows)
        self.assertEqual(row_id, "22222222-2222-2222-2222-222222222222")
        self.assertEqual(data, {"b": 2})

    def test_data_user_row_legacy_se_pehle_unknown_kabhi_nahi(self):
        rows = [
            {"id": "rishabh", "updated_at": "2026-12-15T06:00:00Z",
             "data": {"legacy": True}},
            {"id": "11111111-1111-1111-1111-111111111111",
             "updated_at": "2026-12-14T06:00:00Z",
             "data": {"user": True}},
        ]
        _, source, data = s.pick_state_row(rows)
        self.assertEqual((source, data), ("user-id", {"user": True}))
        row_id, source, data = s.pick_state_row(
            [{"id": "unknown-row",
              "updated_at": "2026-12-15T06:00:00Z", "data": {"x": 1}}])
        self.assertEqual((row_id, source, data),
                         ("rishabh", "legacy-fallback-new", {}))


if __name__ == "__main__":
    unittest.main()
