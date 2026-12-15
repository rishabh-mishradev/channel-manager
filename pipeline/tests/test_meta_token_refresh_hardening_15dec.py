import datetime
import json
import math
import os
import sys
import tempfile
import unittest
from unittest import mock

# Add pipeline dir to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import meta_token_refresh as mtr


class TestRefreshDue(unittest.TestCase):
    def setUp(self):
        self.now = datetime.datetime(2025, 1, 1, 12, 0, 0, tzinfo=datetime.timezone.utc)

    def test_not_due_young_token(self):
        issued = self.now - datetime.timedelta(days=10)
        result = mtr.refresh_due(issued.isoformat(), self.now)
        self.assertFalse(result["due"])
        self.assertFalse(result["expired"])

    def test_due_old_token(self):
        issued = self.now - datetime.timedelta(days=46)
        result = mtr.refresh_due(issued.isoformat(), self.now)
        self.assertTrue(result["due"])
        self.assertFalse(result["expired"])

    def test_expired(self):
        issued = self.now - datetime.timedelta(days=61)
        result = mtr.refresh_due(issued.isoformat(), self.now, expires_in_s=60 * 86400)
        self.assertTrue(result["expired"])
        self.assertFalse(result["due"])

    def test_future_issued_at(self):
        issued = self.now + datetime.timedelta(days=1)
        result = mtr.refresh_due(issued.isoformat(), self.now)
        self.assertFalse(result["due"])
        self.assertFalse(result["expired"])
        self.assertIn("future", result["action"])

    def test_far_future_no_crash(self):
        issued = "9999-12-31"
        with self.assertRaises(ValueError):
            mtr.refresh_due(issued, self.now)

    def test_far_past_no_crash(self):
        issued = "0001-01-01"
        # Should not crash — either ValueError or clean expired result
        try:
            result = mtr.refresh_due(issued, self.now)
            self.assertTrue(result["expired"])
        except ValueError:
            pass

    def test_nan_expires_in(self):
        issued = self.now - datetime.timedelta(days=46)
        with self.assertRaises(ValueError):
            mtr.refresh_due(issued.isoformat(), self.now, expires_in_s=float('nan'))

    def test_inf_expires_in(self):
        issued = self.now - datetime.timedelta(days=46)
        with self.assertRaises(ValueError):
            mtr.refresh_due(issued.isoformat(), self.now, expires_in_s=float('inf'))

    def test_string_expires_in(self):
        issued = self.now - datetime.timedelta(days=46)
        with self.assertRaises(ValueError):
            mtr.refresh_due(issued.isoformat(), self.now, expires_in_s="60")

    def test_bool_expires_in(self):
        issued = self.now - datetime.timedelta(days=46)
        with self.assertRaises(ValueError):
            mtr.refresh_due(issued.isoformat(), self.now, expires_in_s=True)

    def test_zero_expires_in(self):
        issued = self.now - datetime.timedelta(days=46)
        with self.assertRaises(ValueError):
            mtr.refresh_due(issued.isoformat(), self.now, expires_in_s=0)

    def test_huge_expires_in(self):
        issued = self.now - datetime.timedelta(days=46)
        with self.assertRaises(ValueError):
            mtr.refresh_due(issued.isoformat(), self.now, expires_in_s=11 * 365 * 86400)

    def test_action_accurate_near_due(self):
        # 44 days 23 hours old → ~1 hour until due
        issued = self.now - datetime.timedelta(days=44, hours=23)
        result = mtr.refresh_due(issued.isoformat(), self.now)
        self.assertFalse(result["due"])
        self.assertIn("ghante", result["action"])
        self.assertIn("1", result["action"])

    def test_action_accurate_days_out(self):
        issued = self.now - datetime.timedelta(days=30)
        result = mtr.refresh_due(issued.isoformat(), self.now)
        self.assertFalse(result["due"])
        self.assertIn("15 din", result["action"])

    def test_naive_now_rejected(self):
        issued = self.now - datetime.timedelta(days=10)
        naive_now = datetime.datetime(2025, 1, 1, 12, 0, 0)
        with self.assertRaises(ValueError):
            mtr.refresh_due(issued.isoformat(), naive_now)

    def test_wrong_now_type(self):
        issued = self.now - datetime.timedelta(days=10)
        with self.assertRaises(ValueError):
            mtr.refresh_due(issued.isoformat(), "2025-01-01")


class TestValidSecret(unittest.TestCase):
    def test_valid_normal(self):
        self.assertTrue(mtr._valid_secret("abc123"))
        self.assertTrue(mtr._valid_secret("s"))
        self.assertTrue(mtr._valid_secret("EAAGlongtoken1234567890"))

    def test_empty(self):
        self.assertFalse(mtr._valid_secret(""))
        self.assertFalse(mtr._valid_secret(None))
        self.assertFalse(mtr._valid_secret(123))

    def test_whitespace(self):
        self.assertFalse(mtr._valid_secret(" abc"))
        self.assertFalse(mtr._valid_secret("abc "))
        self.assertFalse(mtr._valid_secret("a b c"))

    def test_control_chars(self):
        self.assertFalse(mtr._valid_secret("abc\x00def"))
        self.assertFalse(mtr._valid_secret("abc\x1fdef"))
        self.assertFalse(mtr._valid_secret("abc\x7fdef"))  # DEL

    def test_bidi_and_zero_width(self):
        self.assertFalse(mtr._valid_secret("abc\u202Edef"))  # bidi override
        self.assertFalse(mtr._valid_secret("abc\u200Bdef"))  # zero-width space
        self.assertFalse(mtr._valid_secret("abc\u200Cdef"))  # ZWNJ
        self.assertFalse(mtr._valid_secret("abc\u200Ddef"))  # ZWJ


class TestRefreshToken(unittest.TestCase):
    def _make_env(self, **kwargs):
        env = {
            "IG_ACCESS_TOKEN": "oldtoken12345678901234567890",
            "META_TOKEN_ISSUED_AT": "2024-11-16T00:00:00+00:00",
            "META_LOGIN_TYPE": "instagram",
        }
        env.update(kwargs)
        return env

    def test_baseline_refresh(self):
        env = self._make_env()
        # Due: issued 2024-11-16, now 2025-01-01 → 46 days (due, not expired)
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "newtoken12345678901234567890",
                                         "expires_in": 5184000})
        result = mtr.refresh_token(env, opener, now)
        self.assertTrue(result["ok"])
        self.assertTrue(result["refreshed"])
        self.assertEqual(result["login_type"], "instagram")
        self.assertEqual(result["expires_in_s"], 5184000)
        self.assertIn("new_token_masked", result)
        self.assertIn("_new_token", result)
        self.assertEqual(result["_new_token"], "newtoken12345678901234567890")
        opener.assert_called_once()

    def test_not_due_no_network(self):
        env = self._make_env(META_TOKEN_ISSUED_AT="2024-12-15T00:00:00+00:00")
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock()
        result = mtr.refresh_token(env, opener, now)
        self.assertTrue(result["ok"])
        self.assertFalse(result["refreshed"])
        opener.assert_not_called()

    def test_error_field_fails(self):
        env = self._make_env()
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "newtoken12345678901234567890",
                                         "error": {"message": "boom"}})
        result = mtr.refresh_token(env, opener, now)
        self.assertFalse(result["ok"])
        self.assertIn("error", result)
        self.assertNotIn("_new_token", result)

    def test_nan_expires_in_cleaned(self):
        env = self._make_env()
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "newtoken12345678901234567890",
                                         "expires_in": float('nan')})
        result = mtr.refresh_token(env, opener, now)
        self.assertTrue(result["ok"])
        self.assertIsNone(result["expires_in_s"])
        # Ensure no NaN in result (JSON serializable)
        json.dumps({k: v for k, v in result.items() if k != "_new_token"})

    def test_inf_expires_in_cleaned(self):
        env = self._make_env()
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "newtoken12345678901234567890",
                                         "expires_in": float('inf')})
        result = mtr.refresh_token(env, opener, now)
        self.assertTrue(result["ok"])
        self.assertIsNone(result["expires_in_s"])

    def test_string_expires_in_cleaned(self):
        env = self._make_env()
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "newtoken12345678901234567890",
                                         "expires_in": "5184000"})
        result = mtr.refresh_token(env, opener, now)
        self.assertTrue(result["ok"])
        self.assertIsNone(result["expires_in_s"])

    def test_bool_expires_in_cleaned(self):
        env = self._make_env()
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "newtoken12345678901234567890",
                                         "expires_in": True})
        result = mtr.refresh_token(env, opener, now)
        self.assertTrue(result["ok"])
        self.assertIsNone(result["expires_in_s"])

    def test_zero_expires_in_cleaned(self):
        env = self._make_env()
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "newtoken12345678901234567890",
                                         "expires_in": 0})
        result = mtr.refresh_token(env, opener, now)
        self.assertTrue(result["ok"])
        self.assertIsNone(result["expires_in_s"])

    def test_huge_expires_in_cleaned(self):
        env = self._make_env()
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "newtoken12345678901234567890",
                                         "expires_in": 11 * 365 * 86400})
        result = mtr.refresh_token(env, opener, now)
        self.assertTrue(result["ok"])
        self.assertIsNone(result["expires_in_s"])

    def test_new_token_with_spaces_rejected(self):
        env = self._make_env()
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "new token with spaces 12345",
                                         "expires_in": 5184000})
        result = mtr.refresh_token(env, opener, now)
        self.assertFalse(result["ok"])
        self.assertNotIn("_new_token", result)
        self.assertNotIn("new_token_masked", result)

    def test_new_token_with_control_rejected(self):
        env = self._make_env()
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "newtoken\x00withnull",
                                         "expires_in": 5184000})
        result = mtr.refresh_token(env, opener, now)
        self.assertFalse(result["ok"])
        self.assertNotIn("_new_token", result)

    def test_new_token_with_nul_rejected(self):
        env = self._make_env()
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "newtoken\x00",
                                         "expires_in": 5184000})
        result = mtr.refresh_token(env, opener, now)
        self.assertFalse(result["ok"])
        self.assertNotIn("_new_token", result)

    def test_wrong_now_type_no_crash(self):
        env = self._make_env()
        env.pop("META_TOKEN_ISSUED_AT", None)
        opener = mock.Mock()
        result = mtr.refresh_token(env, opener, now="2025-01-01")
        self.assertFalse(result["ok"])
        self.assertIn("error", result)
        opener.assert_not_called()

    def test_naive_now_no_crash(self):
        env = self._make_env()
        env.pop("META_TOKEN_ISSUED_AT", None)
        opener = mock.Mock()
        naive = datetime.datetime(2025, 1, 1)
        result = mtr.refresh_token(env, opener, now=naive)
        self.assertFalse(result["ok"])
        self.assertIn("error", result)
        opener.assert_not_called()

    def test_missing_issued_refreshes(self):
        # Documented behavior: missing META_TOKEN_ISSUED_AT refreshes without due check
        env = self._make_env()
        env.pop("META_TOKEN_ISSUED_AT", None)
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "newtoken12345678901234567890",
                                         "expires_in": 5184000})
        result = mtr.refresh_token(env, opener, now)
        self.assertTrue(result["ok"])
        self.assertTrue(result["refreshed"])
        opener.assert_called_once()


class TestWriteEnvFile(unittest.TestCase):
    def test_write_success(self):
        result = {"_new_token": "newtoken12345678901234567890",
                  "issued_at": "2025-01-01T00:00:00+00:00"}
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, ".env")
            ret = mtr.write_env_file(result, path)
            self.assertEqual(ret, path)
            with open(path) as f:
                content = f.read()
            self.assertIn("IG_ACCESS_TOKEN=newtoken12345678901234567890", content)
            self.assertIn("META_TOKEN_ISSUED_AT=2025-01-01T00:00:00+00:00", content)
            # Check permissions on non-Windows
            if os.name != "nt":
                self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)

    def test_write_empty_token_rejected(self):
        result = {"_new_token": "", "issued_at": "2025-01-01T00:00:00+00:00"}
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, ".env")
            with self.assertRaises(ValueError):
                mtr.write_env_file(result, path)
            self.assertFalse(os.path.exists(path))

    def test_write_control_token_rejected(self):
        result = {"_new_token": "token\x00withnull",
                  "issued_at": "2025-01-01T00:00:00+00:00"}
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, ".env")
            with self.assertRaises(ValueError):
                mtr.write_env_file(result, path)
            self.assertFalse(os.path.exists(path))

    def test_write_whitespace_token_rejected(self):
        result = {"_new_token": "token with spaces",
                  "issued_at": "2025-01-01T00:00:00+00:00"}
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, ".env")
            with self.assertRaises(ValueError):
                mtr.write_env_file(result, path)
            self.assertFalse(os.path.exists(path))

    def test_write_bidi_token_rejected(self):
        result = {"_new_token": "token\u202Eevil",
                  "issued_at": "2025-01-01T00:00:00+00:00"}
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, ".env")
            with self.assertRaises(ValueError):
                mtr.write_env_file(result, path)
            self.assertFalse(os.path.exists(path))

    def test_write_empty_issued_rejected(self):
        result = {"_new_token": "newtoken12345678901234567890", "issued_at": ""}
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, ".env")
            with self.assertRaises(ValueError):
                mtr.write_env_file(result, path)
            self.assertFalse(os.path.exists(path))

    def test_write_wrong_path_type(self):
        result = {"_new_token": "newtoken12345678901234567890",
                  "issued_at": "2025-01-01T00:00:00+00:00"}
        with self.assertRaises(TypeError):
            mtr.write_env_file(result, 123)

    def test_write_old_file_preserved_on_error(self):
        result = {"_new_token": "", "issued_at": "2025-01-01T00:00:00+00:00"}
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, ".env")
            with open(path, "w") as f:
                f.write("OLD_CONTENT")
            with self.assertRaises(ValueError):
                mtr.write_env_file(result, path)
            with open(path) as f:
                self.assertEqual(f.read(), "OLD_CONTENT")


class TestMain(unittest.TestCase):
    def test_check_and_write_conflict(self):
        self.assertEqual(mtr.main(["--check", "--write-env-file", "/tmp/x"]), 1)


if __name__ == "__main__":
    unittest.main()
