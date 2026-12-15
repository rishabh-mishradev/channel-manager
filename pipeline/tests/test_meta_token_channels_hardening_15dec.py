"""Offline hardening tests for meta_token_channels — 15 Dec 2026."""
import os
import stat
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from meta_token_channels import (
    CHANNELS, channel_status, refresh_channel, refresh_all,
    write_channel_env_file, secret_update_plan,
)

NOW = datetime(2025, 1, 15, 12, 0, 0, tzinfo=timezone.utc)

# Fake token must be at least 20 chars — refresh_token rejects shorter tokens.
FAKE_TOKEN = "naya-token-1234567890"


def make_env(**overrides):
    # Token expiry = 60 days. snap issued 50d ago → DUE (not expired).
    # ramtech/editing issued 1d ago → FRESH.
    env = {
        "IG_TOKEN_SNAP": "SNAPTOKEN123",
        "IG_TOKEN_RAMTECH": "RAMTECHTOKEN456",
        "IG_TOKEN_EDITING": "EDITINGTOKEN789",
        "META_TOKEN_ISSUED_AT_SNAP": (NOW - timedelta(days=50)).isoformat(),
        "META_TOKEN_ISSUED_AT_RAMTECH": (NOW - timedelta(days=1)).isoformat(),
        "META_TOKEN_ISSUED_AT_EDITING": (NOW - timedelta(days=1)).isoformat(),
        "META_LOGIN_TYPE": "instagram",
    }
    env.update(overrides)
    return env


class MockOpener:
    def __init__(self, access_token=FAKE_TOKEN, expires_in=3600):
        self.access_token = access_token
        self.expires_in = expires_in
        self.calls = 0

    def __call__(self, *args, **kwargs):
        self.calls += 1
        return {"access_token": self.access_token, "expires_in": self.expires_in}


def _ok_result(ch="snap", token=FAKE_TOKEN, issued=None):
    if issued is None:
        issued = (NOW - timedelta(days=1)).isoformat()
    return {
        "channel": ch,
        "ok": True,
        "refreshed": True,
        "_new_token": token,
        "issued_at": issued,
    }


class TestExistingBehaviour(unittest.TestCase):
    """Regression: existing public API behaviour must keep passing."""

    def test_channel_status_due_snap_fresh_others(self):
        env = make_env()
        st = channel_status(env, NOW)
        self.assertTrue(st["ok"])
        self.assertTrue(st["channels"]["snap"]["due"])
        self.assertFalse(st["channels"]["ramtech"]["due"])
        self.assertFalse(st["channels"]["editing"]["due"])

    def test_channel_status_no_token_in_json(self):
        import json
        env = make_env()
        st = channel_status(env, NOW)
        blob = json.dumps(st)
        self.assertNotIn("SNAPTOKEN123", blob)
        self.assertNotIn("RAMTECHTOKEN456", blob)
        self.assertNotIn("EDITINGTOKEN789", blob)

    def test_refresh_all_only_snap_one_call(self):
        env = make_env()
        opener = MockOpener()
        result = refresh_all(env, opener, NOW)
        self.assertTrue(result["ok"])
        self.assertEqual(result["refreshed"], ["snap"])
        self.assertEqual(opener.calls, 1)

    def test_secret_update_plan_no_token_value(self):
        env = make_env()
        opener = MockOpener()
        result = refresh_all(env, opener, NOW)
        plan = secret_update_plan(result)
        self.assertEqual(plan, ["IG_TOKEN_SNAP", "META_TOKEN_ISSUED_AT_SNAP"])
        self.assertNotIn("SNAPTOKEN123", str(plan))

    def test_write_channel_env_file_existing(self):
        env = make_env()
        opener = MockOpener()
        result = refresh_all(env, opener, NOW)
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            write_channel_env_file(result["results"]["snap"], "snap", path)
            with open(path, encoding="utf-8") as f:
                content = f.read()
            self.assertTrue(content.startswith("IG_TOKEN_SNAP="))
            if os.name != "nt":  # Windows par 0600 mode nahi banta
                mode = stat.S_IMODE(os.stat(path).st_mode)
                self.assertEqual(mode, 0o600)

    def test_channel_status_invalid_env(self):
        st = channel_status("not-a-mapping", NOW)
        self.assertFalse(st["ok"])
        self.assertEqual(st["error"], "env malformed")


class TestExpiredTokens(unittest.TestCase):
    """Gap 1: expired must be not-ok, no refresh attempt."""

    def _expired_env(self):
        return make_env(
            META_TOKEN_ISSUED_AT_SNAP=(NOW - timedelta(days=100)).isoformat(),
            META_TOKEN_ISSUED_AT_RAMTECH=(NOW - timedelta(days=100)).isoformat(),
            META_TOKEN_ISSUED_AT_EDITING=(NOW - timedelta(days=100)).isoformat(),
        )

    def test_channel_status_expired_not_ok(self):
        st = channel_status(self._expired_env(), NOW)
        self.assertFalse(st["ok"])
        for ch in CHANNELS:
            row = st["channels"][ch]
            self.assertFalse(row["ok"])
            self.assertTrue(row["expired"])
            self.assertIsNotNone(row["error"])
            self.assertNotEqual(row["action"], "")

    def test_refresh_all_expired_no_refresh(self):
        opener = MockOpener()
        result = refresh_all(self._expired_env(), opener, NOW)
        self.assertFalse(result["ok"])
        self.assertEqual(result["refreshed"], [])
        self.assertEqual(opener.calls, 0)
        for ch in CHANNELS:
            self.assertIn(ch, result["errors"])

    def test_refresh_channel_expired(self):
        opener = MockOpener()
        result = refresh_channel("snap", self._expired_env(), opener, NOW)
        self.assertFalse(result["ok"])
        self.assertFalse(result["refreshed"])
        self.assertEqual(opener.calls, 0)


class TestWriteChannelEnvFileValidation(unittest.TestCase):
    """Gap 2: channel mismatch / not-ok / not-refreshed must raise."""

    def test_channel_mismatch_raises(self):
        result = _ok_result(ch="snap")
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "ramtech", path)

    def test_result_not_ok_raises(self):
        result = _ok_result()
        result["ok"] = False
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "snap", path)

    def test_result_not_refreshed_raises(self):
        result = _ok_result()
        result["refreshed"] = False
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "snap", path)

    def test_missing_new_token_raises(self):
        result = _ok_result()
        del result["_new_token"]
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "snap", path)


class TestIssuedAtValidation(unittest.TestCase):
    """Gap 3: issued_at must parse as valid ISO date/datetime."""

    def test_garbage_issued_at_raises(self):
        result = _ok_result(issued="not-a-date")
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "snap", path)

    def test_bool_issued_at_raises(self):
        result = _ok_result(issued=True)
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "snap", path)

    def test_control_char_issued_at_raises(self):
        result = _ok_result(issued="2025-01-14\x00")
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "snap", path)

    def test_valid_iso_date_accepted(self):
        result = _ok_result(issued="2025-01-14")
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            write_channel_env_file(result, "snap", path)
            with open(path, encoding="utf-8") as f:
                content = f.read()
            self.assertIn("IG_TOKEN_SNAP=naya-token-1234567890", content)
            self.assertIn("META_TOKEN_ISSUED_AT_SNAP=2025-01-14", content)

    def test_valid_datetime_with_tz_accepted(self):
        result = _ok_result(issued="2025-01-14T12:00:00+05:30")
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            write_channel_env_file(result, "snap", path)
            with open(path, encoding="utf-8") as f:
                content = f.read()
            self.assertIn("META_TOKEN_ISSUED_AT_SNAP=2025-01-14T12:00:00+05:30",
                          content)

    def test_valid_iso_with_z_accepted(self):
        result = _ok_result(issued="2025-01-14T12:00:00Z")
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            write_channel_env_file(result, "snap", path)
            with open(path, encoding="utf-8") as f:
                content = f.read()
            self.assertIn("META_TOKEN_ISSUED_AT_SNAP=2025-01-14T12:00:00Z",
                          content)


class TestWritePathSafety(unittest.TestCase):
    """Gap 4: hardlink / symlink / directory / non-str path refused."""

    def test_hardlink_refused_victim_unchanged(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            victim = os.path.join(tmpdir, "victim.env")
            with open(victim, "w", encoding="utf-8") as f:
                f.write("ORIGINAL\n")
            link = os.path.join(tmpdir, "link.env")
            os.link(victim, link)
            result = _ok_result()
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "snap", link)
            with open(victim, encoding="utf-8") as f:
                self.assertEqual(f.read(), "ORIGINAL\n")

    def test_symlink_refused_victim_unchanged(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            victim = os.path.join(tmpdir, "victim.env")
            with open(victim, "w", encoding="utf-8") as f:
                f.write("ORIGINAL\n")
            link = os.path.join(tmpdir, "link.env")
            os.symlink(victim, link)
            result = _ok_result()
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "snap", link)
            with open(victim, encoding="utf-8") as f:
                self.assertEqual(f.read(), "ORIGINAL\n")

    def test_directory_path_raises(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            result = _ok_result()
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "snap", tmpdir)

    def test_non_str_path_raises(self):
        result = _ok_result()
        with self.assertRaises(ValueError):
            write_channel_env_file(result, "snap", 12345)

    def test_bytes_path_accepted(self):
        result = _ok_result()
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            write_channel_env_file(result, "snap", os.fsencode(path))
            self.assertTrue(os.path.exists(path))


class TestSecretUpdatePlan(unittest.TestCase):
    """Gap 5: only True counts; channel mismatch skipped."""

    def test_string_false_not_counted(self):
        results = {"results": {"snap": {"refreshed": "false"}}}
        self.assertEqual(secret_update_plan(results), [])

    def test_int_one_not_counted(self):
        results = {"results": {"snap": {"refreshed": 1}}}
        self.assertEqual(secret_update_plan(results), [])

    def test_channel_mismatch_skipped(self):
        results = {"results": {
            "snap": {"refreshed": True, "channel": "ramtech"}
        }}
        self.assertEqual(secret_update_plan(results), [])

    def test_valid_refreshed_counts(self):
        results = {"results": {
            "snap": {"refreshed": True, "channel": "snap"}
        }}
        self.assertEqual(secret_update_plan(results),
                         ["IG_TOKEN_SNAP", "META_TOKEN_ISSUED_AT_SNAP"])


class TestEnvAccessFailure(unittest.TestCase):
    """Gap 6: env.get raises → fail closed, no exception, no leak."""

    class RaisingMapping(dict):
        def get(self, key, default=None):
            raise RuntimeError("boom")

    def test_channel_status_fails_closed(self):
        st = channel_status(self.RaisingMapping(), NOW)
        self.assertFalse(st["ok"])
        for ch in CHANNELS:
            row = st["channels"][ch]
            self.assertFalse(row["ok"])
            self.assertIsNotNone(row["error"])
            self.assertNotIn("SNAPTOKEN123", str(row))

    def test_refresh_all_fails_closed(self):
        opener = MockOpener()
        result = refresh_all(self.RaisingMapping(), opener, NOW)
        self.assertFalse(result["ok"])
        self.assertEqual(result["refreshed"], [])
        self.assertEqual(opener.calls, 0)
        for ch in CHANNELS:
            self.assertIn(ch, result["errors"])

    def test_refresh_channel_fails_closed(self):
        opener = MockOpener()
        result = refresh_channel("snap", self.RaisingMapping(), opener, NOW)
        self.assertFalse(result["ok"])
        self.assertFalse(result["refreshed"])
        self.assertEqual(opener.calls, 0)


class TestDuplicateTokenDetection(unittest.TestCase):
    """Gap 7: duplicate valid tokens flagged per affected channel."""

    def test_duplicate_two_channels_flagged(self):
        env = make_env(IG_TOKEN_RAMTECH="SNAPTOKEN123")
        st = channel_status(env, NOW)
        self.assertFalse(st["ok"])
        self.assertFalse(st["channels"]["snap"]["ok"])
        self.assertFalse(st["channels"]["ramtech"]["ok"])
        self.assertTrue(st["channels"]["editing"]["ok"])
        self.assertIn("duplicate", st["channels"]["snap"]["error"])
        self.assertIn("duplicate", st["channels"]["ramtech"]["error"])

    def test_duplicate_all_channels_flagged(self):
        env = make_env(
            IG_TOKEN_RAMTECH="SNAPTOKEN123",
            IG_TOKEN_EDITING="SNAPTOKEN123",
        )
        st = channel_status(env, NOW)
        self.assertFalse(st["ok"])
        for ch in CHANNELS:
            self.assertFalse(st["channels"][ch]["ok"])
            self.assertIn("duplicate", st["channels"][ch]["error"])

    def test_unique_tokens_ok(self):
        st = channel_status(make_env(), NOW)
        self.assertTrue(st["ok"])

    def test_refresh_all_duplicate_no_refresh(self):
        env = make_env(IG_TOKEN_RAMTECH="SNAPTOKEN123")
        opener = MockOpener()
        result = refresh_all(env, opener, NOW)
        self.assertFalse(result["ok"])
        self.assertEqual(result["refreshed"], [])
        self.assertEqual(opener.calls, 0)

    def test_duplicate_error_contains_no_token(self):
        env = make_env(IG_TOKEN_RAMTECH="SNAPTOKEN123")
        st = channel_status(env, NOW)
        blob = str(st)
        self.assertNotIn("SNAPTOKEN123", blob)

    def test_duplicate_with_expired_channel_flagged(self):
        # snap is due (ok); ramtech is expired but shares snap's token.
        # Duplicate detection must catch this even though ramtech is not ok.
        env = make_env(
            IG_TOKEN_RAMTECH="SNAPTOKEN123",
            META_TOKEN_ISSUED_AT_RAMTECH=(
                NOW - timedelta(days=100)).isoformat(),
        )
        st = channel_status(env, NOW)
        self.assertFalse(st["ok"])
        self.assertFalse(st["channels"]["snap"]["ok"])
        self.assertIn("duplicate", st["channels"]["snap"]["error"])
        self.assertFalse(st["channels"]["ramtech"]["ok"])
        self.assertIn("duplicate", st["channels"]["ramtech"]["error"])
        self.assertTrue(st["channels"]["editing"]["ok"])


class TestRefreshErrorSanitization(unittest.TestCase):
    """Gap 8: refresh_token error text never echoed."""

    @patch("meta_token_channels.refresh_token")
    def test_refresh_error_sanitized(self, mock_refresh_token):
        mock_refresh_token.return_value = {
            "ok": False, "error": "boom SNAPTOKEN123 boom"
        }
        # snap must be DUE (50d) so refresh is actually attempted.
        env = make_env(
            META_TOKEN_ISSUED_AT_SNAP=(NOW - timedelta(days=50)).isoformat(),
        )
        result = refresh_channel("snap", env, MockOpener(), NOW)
        self.assertFalse(result["ok"])
        self.assertNotIn("SNAPTOKEN123", result["error"])
        self.assertEqual(result["error"], "refresh fail")

    @patch("meta_token_channels.refresh_token")
    def test_refresh_exception_sanitized(self, mock_refresh_token):
        mock_refresh_token.side_effect = RuntimeError("boom SNAPTOKEN123 boom")
        env = make_env(
            META_TOKEN_ISSUED_AT_SNAP=(NOW - timedelta(days=50)).isoformat(),
        )
        result = refresh_channel("snap", env, MockOpener(), NOW)
        self.assertFalse(result["ok"])
        self.assertNotIn("SNAPTOKEN123", result["error"])
        self.assertEqual(result["error"], "refresh fail")

    @patch("meta_token_channels.refresh_token")
    def test_refresh_non_dict_result_sanitized(self, mock_refresh_token):
        mock_refresh_token.return_value = "garbage"
        env = make_env(
            META_TOKEN_ISSUED_AT_SNAP=(NOW - timedelta(days=50)).isoformat(),
        )
        result = refresh_channel("snap", env, MockOpener(), NOW)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "refresh fail")


class TestAtomicWrite(unittest.TestCase):
    """Gap 9: atomic write, 0600, no partial file on validation failure."""

    def test_content_and_mode(self):
        result = _ok_result()
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            write_channel_env_file(result, "snap", path)
            with open(path, encoding="utf-8") as f:
                content = f.read()
            self.assertTrue(content.startswith("IG_TOKEN_SNAP=naya-token-1234567890\n"))
            self.assertIn("META_TOKEN_ISSUED_AT_SNAP=", content)
            if os.name != "nt":  # Windows par 0600 mode nahi banta
                mode = stat.S_IMODE(os.stat(path).st_mode)
                self.assertEqual(mode, 0o600)

    def test_no_file_created_on_validation_failure(self):
        result = _ok_result(issued="not-a-date")
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "snap", path)
            self.assertFalse(os.path.exists(path))

    def test_existing_file_preserved_on_validation_failure(self):
        result = _ok_result(issued="not-a-date")
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            with open(path, "w", encoding="utf-8") as f:
                f.write("OLD CONTENT\n")
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "snap", path)
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), "OLD CONTENT\n")

    def test_error_message_no_token_leak(self):
        result = _ok_result(token="SUPE" "RSECRETTOKEN", issued="not-a-date")
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            with self.assertRaises(ValueError) as ctx:
                write_channel_env_file(result, "snap", path)
            self.assertNotIn("SUPERSECRETTOKEN", str(ctx.exception))


class TestGenericFallback(unittest.TestCase):
    """Generic META_TOKEN_ISSUED_AT fallback still works."""

    def _generic_env(self):
        # 50d → due (not expired) so ok=True and refresh is attempted.
        return make_env(
            META_TOKEN_ISSUED_AT_SNAP=None,
            META_TOKEN_ISSUED_AT_RAMTECH=None,
            META_TOKEN_ISSUED_AT_EDITING=None,
            META_TOKEN_ISSUED_AT=(NOW - timedelta(days=50)).isoformat(),
        )

    def test_channel_status_generic_fallback(self):
        st = channel_status(self._generic_env(), NOW)
        self.assertTrue(st["ok"])
        for ch in CHANNELS:
            self.assertEqual(st["channels"][ch]["issued_source"],
                             "generic-fallback")

    def test_refresh_channel_generic_fallback(self):
        opener = MockOpener()
        result = refresh_channel("snap", self._generic_env(), opener, NOW)
        self.assertTrue(result["ok"])
        self.assertTrue(result["refreshed"])
        self.assertEqual(result["issued_source"], "generic-fallback")


class TestRefreshChannelNotDue(unittest.TestCase):
    """Fresh token → ok=True, refreshed=False, no opener call."""

    def test_not_due(self):
        env = make_env()
        opener = MockOpener()
        result = refresh_channel("ramtech", env, opener, NOW)
        self.assertTrue(result["ok"])
        self.assertFalse(result["refreshed"])
        self.assertEqual(opener.calls, 0)


if __name__ == "__main__":
    unittest.main()
