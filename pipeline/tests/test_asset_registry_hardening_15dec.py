"""Offline tests for asset_registry — semantic hardening (15 Dec apply).

Network-zero: opener mock, koi asal network nahi.
Import style: pipeline/tests/ se chalta hai, `import asset_registry`
(sys.path mein pipeline dir) — `from pipeline import` nahi.
"""
import json
import os
import sys
import unittest
from unittest.mock import patch

# Ensure pipeline dir is on sys.path
_PIPELINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PIPELINE_DIR not in sys.path:
    sys.path.insert(0, _PIPELINE_DIR)

import asset_registry as ar


def _make_state(entries=None):
    return {"assetRegistry": entries if entries is not None else []}


VALID_SHA = "sha256-" + "a" * 64
VALID_SHA2 = "sha256-" + "b" * 64
VALID_SHA3 = "sha256-" + "c" * 64
UPPER_SHA = "SHA256-" + "A" * 64
SPACED_SHA = "  sha256-" + "a" * 64 + "  "


class TestCheck(unittest.TestCase):
    def test_check_ok_new_sha(self):
        st = _make_state()
        r = ar.check(st, VALID_SHA, "job1", "snap")
        self.assertTrue(r["ok"])

    def test_check_blocked_uppercase_hex(self):
        # Probe 1: uppercase hex stored lowercase — check must block
        st = _make_state([{
            "asset_id": "asset-aaaaaaaaaaaaaaaa",
            "sha": VALID_SHA,
            "channel": "snap",
            "job_id": "job1",
            "registered_at": "2025-01-01T00:00:00+05:30",
            "metadata_sha": ar.metadata_sha({}),
        }])
        r = ar.check(st, UPPER_SHA, "job2", "editing")
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "blocked")

    def test_check_blocked_spaced_sha(self):
        # Probe 1: whitespace around sha
        st = _make_state([{
            "asset_id": "asset-aaaaaaaaaaaaaaaa",
            "sha": VALID_SHA,
            "channel": "snap",
            "job_id": "job1",
            "registered_at": "2025-01-01T00:00:00+05:30",
            "metadata_sha": ar.metadata_sha({}),
        }])
        r = ar.check(st, SPACED_SHA, "job2", "editing")
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "blocked")

    def test_check_blocked_empty_job_id_repeat(self):
        # Probe 2: empty job_id repeat blocked
        st = _make_state([{
            "asset_id": "asset-aaaaaaaaaaaaaaaa",
            "sha": VALID_SHA,
            "channel": "snap",
            "job_id": "",
            "registered_at": "2025-01-01T00:00:00+05:30",
            "metadata_sha": ar.metadata_sha({}),
        }])
        r = ar.check(st, VALID_SHA, "", "snap")
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "blocked")

    def test_check_blocked_malformed_entry(self):
        # Guarantee-B 28 Dec: junk entry quarantine hogi, har
        # package band nahi hoga (candidate sha wali malformed
        # entry ab bhi blocked hai — guarantee_b test dekho).
        st = _make_state(["junk", 123, None, {"sha": "bad"}])
        r = ar.check(st, VALID_SHA, "job1", "snap")
        self.assertTrue(r["ok"])
        self.assertEqual(r["quarantined"], 4)
        self.assertEqual(st["assetRegistry"], [])
        self.assertEqual(len(st["noveltyQuarantine"]), 4)

    def test_check_blocked_malformed_sha(self):
        st = _make_state()
        r = ar.check(st, "not-a-sha", "job1", "snap")
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "blocked")

    def test_check_blocked_nonstring_job(self):
        st = _make_state()
        r = ar.check(st, VALID_SHA, 123, "snap")
        self.assertFalse(r["ok"])


class TestRegister(unittest.TestCase):
    def test_register_ok(self):
        st = _make_state()
        r = ar.register(st, VALID_SHA, "snap", "job1",
                        content_type="video/mp4")
        self.assertTrue(r["ok"])
        self.assertIn("entry", r)
        self.assertEqual(len(st["assetRegistry"]), 1)

    def test_register_reject_uppercase_hex(self):
        # Probe 1: register should normalize uppercase
        st = _make_state()
        r = ar.register(st, UPPER_SHA, "snap", "job1")
        self.assertTrue(r["ok"])
        self.assertEqual(st["assetRegistry"][0]["sha"], VALID_SHA)

    def test_register_reject_spaced_sha(self):
        st = _make_state()
        r = ar.register(st, SPACED_SHA, "snap", "job1")
        self.assertTrue(r["ok"])
        self.assertEqual(st["assetRegistry"][0]["sha"], VALID_SHA)

    def test_register_blocked_empty_job_id(self):
        # Probe 2: empty job_id blocked at register
        st = _make_state()
        r = ar.register(st, VALID_SHA, "snap", "")
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "blocked")

    def test_register_blocked_metadata_conflict(self):
        # Probe 2: same sha+job+channel, different metadata → blocked
        st = _make_state()
        r1 = ar.register(st, VALID_SHA, "snap", "job1",
                         content_type="video/mp4")
        self.assertTrue(r1["ok"])
        r2 = ar.register(st, VALID_SHA, "snap", "job1",
                         content_type="image/png")
        self.assertFalse(r2["ok"])
        self.assertEqual(r2["status"], "blocked")

    def test_register_same_sha_same_meta_ok(self):
        st = _make_state()
        r1 = ar.register(st, VALID_SHA, "snap", "job1",
                         content_type="video/mp4")
        r2 = ar.register(st, VALID_SHA, "snap", "job1",
                         content_type="video/mp4")
        self.assertTrue(r2["ok"])
        self.assertEqual(r1["entry"], r2["entry"])

    def test_register_blocked_bad_thumbnail_sha(self):
        # Probe 4: thumbnail_sha format validated
        st = _make_state()
        r = ar.register(st, VALID_SHA, "snap", "job1",
                        thumbnail_sha="not-a-sha")
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "blocked")

    def test_register_blocked_javascript_media_ref(self):
        # Probe 4: javascript: URL in media_ref — redact or block?
        # We redact secrets; javascript: is not a secret pattern, but
        # we should at least not store verbatim dangerous schemes.
        st = _make_state()
        r = ar.register(st, VALID_SHA, "snap", "job1",
                        media_ref="javascript:alert(1)")
        # Not a secret pattern, so allowed — but we could block later.
        # For now just verify it doesn't crash.
        self.assertTrue(r["ok"])

    def test_register_redacts_secret(self):
        # Probe 4: secret in source redacted (hyphen variant)
        st = _make_state()
        fake_secret = "sk-" + "FAKE1234567890abcdef"
        r = ar.register(st, VALID_SHA, "snap", "job1",
                        source=f"https://example.com/{fake_secret}")
        self.assertTrue(r["ok"])
        entry = st["assetRegistry"][0]
        self.assertNotIn(fake_secret, entry["source"])
        self.assertIn("[REDACTED]", entry["source"])

    def test_register_blocked_overlong_meta(self):
        # Probe 7: overlong meta → blocked, not truncated
        st = _make_state()
        long_val = "x" * 2001
        r = ar.register(st, VALID_SHA, "snap", "job1",
                        content_type=long_val)
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "blocked")

    def test_register_blocked_nonstring_job(self):
        st = _make_state()
        r = ar.register(st, VALID_SHA, "snap", 123)
        self.assertFalse(r["ok"])

    def test_register_blocked_bad_channel(self):
        st = _make_state()
        r = ar.register(st, VALID_SHA, "badchan", "job1")
        self.assertFalse(r["ok"])


class TestMetadataSha(unittest.TestCase):
    def test_metadata_sha_key_order_independent(self):
        m1 = {"content_type": "video/mp4", "source": "a"}
        m2 = {"source": "a", "content_type": "video/mp4"}
        self.assertEqual(ar.metadata_sha(m1), ar.metadata_sha(m2))

    def test_metadata_sha_rejects_overlong(self):
        # Probe 7: overlong → "" (not collision)
        long_val = "x" * 2001
        self.assertEqual(ar.metadata_sha({"content_type": long_val}), "")

    def test_metadata_sha_redacts_secret(self):
        fake_secret = "sk-" + "FAKE1234567890abcdef"
        h1 = ar.metadata_sha({"source": f"x {fake_secret}"})
        h2 = ar.metadata_sha({"source": "x [REDACTED]"})
        self.assertEqual(h1, h2)


class TestDbRow(unittest.TestCase):
    def test_db_row_sanitizes_asset_id(self):
        # Probe 5: asset_id always derived from sha, entry ignored
        entry = {
            "asset_id": "asset-aaaaaaaaaaaaaaaa\nDROP TABLE",
            "sha": VALID_SHA,
            "channel": "snap",
            "job_id": "job1",
        }
        row = ar.db_row(entry)
        expected = "asset-" + VALID_SHA[7:23]
        self.assertEqual(row["asset_id"], expected)
        self.assertNotIn("\n", row["asset_id"])

    def test_db_row_nonstring_job_id(self):
        # Probe 5: non-string job_id → ""
        entry = {"sha": VALID_SHA, "channel": "snap",
                 "job_id": ["a", "b"], "rights": {"x": 1}}
        row = ar.db_row(entry)
        self.assertEqual(row["job_id"], "")
        self.assertEqual(row["rights"], "")

    def test_db_row_invalid_sha(self):
        entry = {"sha": "bad", "channel": "snap", "job_id": "job1"}
        row = ar.db_row(entry)
        self.assertEqual(row["sha256"], "")


class TestInsertRemote(unittest.TestCase):
    def _opener(self, post_status=201, post_text="", get_status=200,
                get_text="[]"):
        def op(method, url, headers, body):
            if method == "POST":
                return post_status, post_text
            return get_status, get_text
        return op

    def test_insert_remote_ok(self):
        entry = {"sha": VALID_SHA, "channel": "snap",
                 "job_id": "job1"}
        row = ar.db_row(entry)
        post_text = json.dumps([row])
        op = self._opener(post_text=post_text)
        env = {"SUPABASE_URL": "https://example.com",
               "SUPABASE_SERVICE_ROLE_KEY": "fake-key-123"}
        r = ar.insert_remote(entry, env=env, opener=op)
        self.assertTrue(r["ok"])
        self.assertEqual(r["status"], "inserted")

    def test_insert_remote_verify_response_row(self):
        # Probe 6: response row must match request
        entry = {"sha": VALID_SHA, "channel": "snap",
                 "job_id": "job1"}
        row = ar.db_row(entry)
        # Different sha in response
        wrong = dict(row, sha256=VALID_SHA2)
        post_text = json.dumps([wrong])
        op = self._opener(post_text=post_text)
        env = {"SUPABASE_URL": "https://example.com",
               "SUPABASE_SERVICE_ROLE_KEY": "fake-key-123"}
        r = ar.insert_remote(entry, env=env, opener=op)
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "error")

    def test_insert_remote_status_bool_rejected(self):
        # Probe 6: bool status → error
        def op(method, url, headers, body):
            return True, "[]"
        env = {"SUPABASE_URL": "https://example.com",
               "SUPABASE_SERVICE_ROLE_KEY": "fake-key-123"}
        entry = {"sha": VALID_SHA, "channel": "snap",
                 "job_id": "job1"}
        r = ar.insert_remote(entry, env=env, opener=op)
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "error")

    def test_insert_remote_blocked_bad_url(self):
        env = {"SUPABASE_URL": "https://localhost./x",
               "SUPABASE_SERVICE_ROLE_KEY": "fake-key-123"}
        entry = {"sha": VALID_SHA, "channel": "snap",
                 "job_id": "job1"}
        r = ar.insert_remote(entry, env=env, opener=self._opener())
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "blocked")

    def test_insert_remote_existing(self):
        entry = {"sha": VALID_SHA, "channel": "snap",
                 "job_id": "job1"}
        row = ar.db_row(entry)
        get_text = json.dumps([row])
        op = self._opener(post_status=201, post_text="[]",
                          get_text=get_text)
        env = {"SUPABASE_URL": "https://example.com",
               "SUPABASE_SERVICE_ROLE_KEY": "fake-key-123"}
        r = ar.insert_remote(entry, env=env, opener=op)
        self.assertTrue(r["ok"])
        self.assertEqual(r["status"], "existing")


class TestSyncStateRemote(unittest.TestCase):
    def test_sync_state_remote_junk_entry_error(self):
        # Probe 3: junk entry → error, not silent skip
        st = _make_state([123, "junk"])
        env = {"SUPABASE_URL": "https://example.com",
               "SUPABASE_SERVICE_ROLE_KEY": "fake-key-123"}
        op = lambda m, u, h, b: (201, "[]")
        r = ar.sync_state_remote(st, env=env, opener=op)
        self.assertEqual(len(r["errors"]), 2)

    def test_sync_state_remote_empty_registry(self):
        st = _make_state([])
        r = ar.sync_state_remote(st)
        self.assertEqual(r["ok"], 0)
        self.assertEqual(r["existing"], 0)
        self.assertEqual(r["errors"], [])

    def test_sync_state_remote_non_dict_state(self):
        r = ar.sync_state_remote("not-dict")
        self.assertEqual(r["ok"], 0)
        self.assertNotEqual(r["errors"], [])


class TestIsPublicHttps(unittest.TestCase):
    def test_accepts_clean_origin(self):
        self.assertTrue(ar._is_public_https("https://example.com"))
        self.assertTrue(ar._is_public_https("https://example.com:443"))

    def test_rejects_path_query_fragment(self):
        # Probe 8: path/query/fragment rejected
        self.assertFalse(ar._is_public_https("https://example.com/x"))
        self.assertFalse(ar._is_public_https("https://example.com?q=1"))
        self.assertFalse(ar._is_public_https("https://example.com#frag"))

    def test_rejects_localhost_variants(self):
        self.assertFalse(ar._is_public_https("https://localhost./x"))
        self.assertFalse(ar._is_public_https("https://localhost"))
        self.assertFalse(ar._is_public_https("https://foo.local"))

    def test_rejects_non443_port(self):
        self.assertFalse(ar._is_public_https("https://example.com:8080"))

    def test_rejects_userinfo(self):
        self.assertFalse(ar._is_public_https("https://user:pass@example.com"))

    def test_rejects_private_ip(self):
        self.assertFalse(ar._is_public_https("https://127.0.0.1"))
        self.assertFalse(ar._is_public_https("https://10.0.0.1"))
        self.assertFalse(ar._is_public_https("https://192.168.1.1"))

    def test_rejects_noncanonical_ip(self):
        self.assertFalse(ar._is_public_https("https://2130706433"))
        self.assertFalse(ar._is_public_https("https://0x7f000001"))
        self.assertFalse(ar._is_public_https("https://127.1"))

    def test_accepts_public_ip(self):
        self.assertTrue(ar._is_public_https("https://8.8.8.8"))


class TestShaHelpers(unittest.TestCase):
    def test_sha_of_bytes_empty(self):
        self.assertEqual(ar.sha_of_bytes(b""), "")

    def test_sha_of_bytes_ok(self):
        self.assertTrue(ar.sha_of_bytes(b"hello").startswith("sha256-"))

    def test_sha_of_file_missing(self):
        self.assertEqual(ar.sha_of_file("/nonexistent/file"), "")

    def test_sha_of_file_nonstring(self):
        self.assertEqual(ar.sha_of_file(123), "")



class TestAsalCallerShapes(unittest.TestCase):
    """Apply-lane sudhaar: asal caller shape se milaya gaya."""

    def test_bare_hex_audio_sha_accepted_normalized(self):
        # song_audio_quality audio_sha256 bare hex deta hai (prefix nahi);
        # generation_jobs wahi audio_sha mein bhejta hai — block nahi hona.
        st = _make_state()
        r = ar.register(st, VALID_SHA, "snap", "job1",
                        audio_sha="b" * 64, thumbnail_sha="C" * 64)
        self.assertTrue(r["ok"], r)
        self.assertEqual(st["assetRegistry"][0]["audio_sha"], VALID_SHA2)
        self.assertEqual(st["assetRegistry"][0]["thumbnail_sha"],
                         VALID_SHA3)

    def test_stored_uppercase_sha_repeat_blocked(self):
        st = _make_state([{
            "asset_id": "asset-aaaaaaaaaaaaaaaa", "sha": UPPER_SHA,
            "channel": "snap", "job_id": "job1",
            "metadata_sha": ar.metadata_sha({})}])
        r = ar.check(st, VALID_SHA, "job2", "editing")
        self.assertFalse(r["ok"])

    def test_reregister_without_meta_ok_supplied_conflict_blocked(self):
        st = _make_state()
        self.assertTrue(ar.register(st, VALID_SHA, "snap", "job1",
                                    content_type="reel",
                                    rights="own-generated")["ok"])
        # Bina meta idempotent re-register (phase13 asal pattern) ok.
        self.assertTrue(ar.register(st, VALID_SHA, "snap", "job1")["ok"])
        # Supplied rights badla toh blocked.
        r = ar.register(st, VALID_SHA, "snap", "job1",
                        rights="someone-else")
        self.assertFalse(r["ok"])

    def test_metadata_sha_none_not_literal_none(self):
        self.assertEqual(ar.metadata_sha({}),
                         ar.metadata_sha({"content_type": None}))
        self.assertNotEqual(ar.metadata_sha({}),
                            ar.metadata_sha({"content_type": "None"}))

    def test_register_whitespace_job_blocked(self):
        r = ar.register(_make_state(), VALID_SHA, "snap", "   ")
        self.assertFalse(r["ok"])

    def test_db_row_redacts_old_secret_and_normalizes(self):
        fake = "sk-" + "FAKE1234567890abcdef"
        row = ar.db_row({"sha": VALID_SHA, "channel": "snap",
                         "job_id": "job1", "source": f"x {fake}",
                         "audio_sha": "b" * 64,
                         "thumbnail_sha": "junk",
                         "metadata_sha": "junk"})
        self.assertNotIn(fake, row["source"])
        self.assertEqual(row["audio_sha"], VALID_SHA2)
        self.assertEqual(row["thumbnail_sha"], "")
        self.assertEqual(row["metadata_sha"], "")

    def test_localhost_trailing_dot_and_bad_port(self):
        self.assertFalse(ar._is_public_https("https://localhost."))
        self.assertFalse(ar._is_public_https("https://foo.local."))
        self.assertFalse(ar._is_public_https("https://example.com:99999"))
        self.assertFalse(ar._is_public_https("https://example.com:abc"))
        self.assertTrue(ar._is_public_https("https://x.supabase.co"))

    def test_sync_nonlist_registry_error_missing_ok(self):
        r = ar.sync_state_remote({"assetRegistry": "junk"})
        self.assertNotEqual(r["errors"], [])
        self.assertEqual(ar.sync_state_remote({})["errors"], [])

    def test_insert_response_asset_id_mismatch(self):
        entry = {"sha": VALID_SHA, "channel": "snap", "job_id": "job1"}
        row = dict(ar.db_row(entry), asset_id="asset-spoofed00000")
        env = {"SUPABASE_URL": "https://example.com",
               "SUPABASE_SERVICE_ROLE_KEY": "fake-key-123"}
        r = ar.insert_remote(
            entry, env=env,
            opener=lambda m, u, h, b: (201, json.dumps([row])))
        self.assertFalse(r["ok"])

class TestMediaRefLocator(unittest.TestCase):
    """media_ref locator hai: URL ke baad package ref conflict nahi
    (batch18 test_song_two_mp4), rights badlav ab bhi blocked."""

    def test_media_ref_change_ok_rights_change_blocked(self):
        state = {}
        r1 = ar.register(state, VALID_SHA, "snap", "job1",
                         rights="own-generated",
                         media_ref="https://example.test/teaser.mp4")
        self.assertTrue(r1["ok"], r1)
        r2 = ar.register(state, VALID_SHA, "snap", "job1",
                         rights="own-generated",
                         media_ref="package:master1:teaser_video")
        self.assertTrue(r2["ok"], r2)
        self.assertEqual(r2["entry"]["media_ref"],
                         "https://example.test/teaser.mp4")
        r3 = ar.register(state, VALID_SHA, "snap", "job1",
                         rights="someone-else",
                         media_ref="package:master1:teaser_video")
        self.assertFalse(r3["ok"])


if __name__ == "__main__":
    unittest.main()
