"""Hardening tests for telegram_alert.py (16 Dec)."""
import unittest
import os
import sys
import json
import urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import telegram_alert as ta


class TestTokenValidation(unittest.TestCase):
    def test_valid_token_accepted(self):
        self.assertTrue(ta._is_valid_token("123456789:AA-fake-token_1234567890abcd"))

    def test_unicode_digits_rejected(self):
        self.assertFalse(ta._is_valid_token("١٢٣٤٥:AAEfake-token_1234567890abcd"))

    def test_non_ascii_secret_rejected(self):
        self.assertFalse(ta._is_valid_token("123456789:AAEfake-tokén_1234567890abcd"))

    def test_missing_colon_rejected(self):
        self.assertFalse(ta._is_valid_token("123456789AAEfake-token_1234567890abcd"))

    def test_short_left_rejected(self):
        self.assertFalse(ta._is_valid_token("1234:AAEfake-token_1234567890abcd"))

    def test_short_right_rejected(self):
        self.assertFalse(ta._is_valid_token("123456789:AAEfake-token_1234"))


class TestChatIdValidation(unittest.TestCase):
    def test_valid_chat_ids_accepted(self):
        self.assertTrue(ta._is_valid_chat_id("1"))
        self.assertTrue(ta._is_valid_chat_id("123"))
        self.assertTrue(ta._is_valid_chat_id("-123"))

    def test_zero_rejected(self):
        self.assertFalse(ta._is_valid_chat_id("0"))
        self.assertFalse(ta._is_valid_chat_id("-0"))

    def test_unicode_digits_rejected(self):
        self.assertFalse(ta._is_valid_chat_id("١٢٣"))

    def test_empty_rejected(self):
        self.assertFalse(ta._is_valid_chat_id(""))
        self.assertFalse(ta._is_valid_chat_id("   "))

    def test_too_long_rejected(self):
        self.assertFalse(ta._is_valid_chat_id("123456789012345678901"))


class TestCanonicalForm(unittest.TestCase):
    def setUp(self):
        self.token = "123456789:AA-fake-token_1234567890abcd"
        self.chat_id = "123"
        self.env = {
            "TELEGRAM_ALERTS_ENABLED": "true",
            "TELEGRAM_BOT_TOKEN": self.token,
            "TELEGRAM_CHAT_ID": self.chat_id,
        }

    def test_spaces_around_token_and_chat_id_stripped(self):
        env = dict(self.env)
        env["TELEGRAM_BOT_TOKEN"] = f"  {self.token}  "
        env["TELEGRAM_CHAT_ID"] = f"  {self.chat_id}  "

        calls = []

        def fake_opener(url, payload):
            calls.append((url, payload))
            return {"ok": True, "result": {"message_id": 1}}

        result = ta.send_alert("test", env=env, opener=fake_opener)
        self.assertTrue(result["result"]["ok"])
        url, payload = calls[0]
        self.assertIn(f"bot{self.token}", url)
        self.assertNotIn(" ", url)
        self.assertEqual(payload["chat_id"], self.chat_id)


class TestRedaction(unittest.TestCase):
    def setUp(self):
        self.token = "123456789:AA-fake-token_1234567890abcd"
        self.chat_id = "123"
        self.env = {
            "TELEGRAM_ALERTS_ENABLED": "true",
            "TELEGRAM_BOT_TOKEN": self.token,
            "TELEGRAM_CHAT_ID": self.chat_id,
        }

    def test_token_and_chat_id_redacted_from_text(self):
        text = f"token={self.token} chat={self.chat_id}"
        calls = []

        def fake_opener(url, payload):
            calls.append(payload)
            return {"ok": True, "result": {"message_id": 1}}

        ta.send_alert(text, env=self.env, opener=fake_opener)
        payload = calls[0]
        self.assertNotIn(self.token, payload["text"])
        self.assertNotIn(self.chat_id, payload["text"])
        self.assertIn("<token-redacted>", payload["text"])
        self.assertIn("<chat-id-redacted>", payload["text"])

    def test_bidi_control_removed(self):
        text = "hello\u202Eworld"
        calls = []

        def fake_opener(url, payload):
            calls.append(payload)
            return {"ok": True, "result": {"message_id": 1}}

        ta.send_alert(text, env=self.env, opener=fake_opener)
        payload = calls[0]
        self.assertNotIn("\u202E", payload["text"])
        self.assertIn("hello", payload["text"])
        self.assertIn("world", payload["text"])

    def test_zero_width_removed(self):
        text = "hello\u200Bworld"
        calls = []

        def fake_opener(url, payload):
            calls.append(payload)
            return {"ok": True, "result": {"message_id": 1}}

        ta.send_alert(text, env=self.env, opener=fake_opener)
        payload = calls[0]
        self.assertNotIn("\u200B", payload["text"])

    def test_clean_text_direct(self):
        self.assertEqual(ta._clean_text("a\u202Eb\u200Bc"), "abc")
        self.assertEqual(ta._clean_text("a\ud800b"), "ab")

    def test_zwj_zwnj_preserved_for_devanagari(self):
        # Apply-lane sudhaar: ZWNJ/ZWJ shaping ke liye barkarar
        self.assertEqual(ta._clean_text("क्\u200dष"), "क्\u200dष")
        self.assertEqual(ta._clean_text("a\u200cb"), "a\u200cb")


class TestDryRunPayload(unittest.TestCase):
    def setUp(self):
        self.token = "123456789:AA-fake-token_1234567890abcd"
        self.chat_id = "123"
        self.env = {
            "TELEGRAM_ALERTS_ENABLED": "false",
            "TELEGRAM_BOT_TOKEN": self.token,
            "TELEGRAM_CHAT_ID": self.chat_id,
        }

    def test_dry_run_payload_redacts_chat_id(self):
        result = ta.send_alert("test", env=self.env)
        self.assertTrue(result["dry_run"])
        self.assertNotEqual(result["payload"]["chat_id"], self.chat_id)
        self.assertIn("redact", result["payload"]["chat_id"])

    def test_dry_run_payload_text_redacted(self):
        result = ta.send_alert(f"token={self.token}", env=self.env)
        self.assertTrue(result["dry_run"])
        self.assertNotIn(self.token, result["payload"]["text"])


class TestTruncation(unittest.TestCase):
    def test_uses_full_limit(self):
        text = "a" * 5000
        truncated = ta._truncate(text)
        self.assertLessEqual(len(truncated), ta._MAX_TEXT)
        self.assertGreater(len(truncated), 4000)

    def test_includes_suffix(self):
        text = "a" * 5000
        truncated = ta._truncate(text)
        self.assertTrue(truncated.endswith("…[kata gaya]"))

    def test_short_text_not_truncated(self):
        text = "hello"
        self.assertEqual(ta._truncate(text), text)

    def test_surrogate_pair_not_split(self):
        emoji = "\U0001F600"
        text = emoji * 5000
        truncated = ta._truncate(text)
        if truncated:
            self.assertFalse(0xD800 <= ord(truncated[-1]) <= 0xDBFF)


class TestJson429Retry(unittest.TestCase):
    def setUp(self):
        self.env = {
            "TELEGRAM_ALERTS_ENABLED": "true",
            "TELEGRAM_BOT_TOKEN": "123456789:AA-fake-token_1234567890abcd",
            "TELEGRAM_CHAT_ID": "123",
        }

    def test_json_429_retries_once(self):
        calls = []

        def fake_opener(url, payload):
            calls.append(1)
            if len(calls) == 1:
                return {"ok": False, "error_code": 429,
                        "description": "Too Many Requests",
                        "parameters": {"retry_after": 1}}
            return {"ok": True, "result": {"message_id": 1}}

        slept = []

        def fake_sleep(seconds):
            slept.append(seconds)

        result = ta.send_alert("test", env=self.env, opener=fake_opener,
                               sleep=fake_sleep)
        self.assertTrue(result["result"]["ok"])
        self.assertEqual(len(calls), 2)
        self.assertEqual(slept, [1])

    def test_json_429_retry_after_capped_at_30(self):
        calls = []

        def fake_opener(url, payload):
            calls.append(1)
            if len(calls) == 1:
                return {"ok": False, "error_code": 429,
                        "parameters": {"retry_after": 999}}
            return {"ok": True, "result": {"message_id": 1}}

        slept = []

        def fake_sleep(seconds):
            slept.append(seconds)

        result = ta.send_alert("test", env=self.env, opener=fake_opener,
                               sleep=fake_sleep)
        self.assertTrue(result["result"]["ok"])
        self.assertEqual(slept, [30])

    def test_json_429_invalid_retry_after_defaults_5(self):
        calls = []

        def fake_opener(url, payload):
            calls.append(1)
            if len(calls) == 1:
                return {"ok": False, "error_code": 429,
                        "parameters": {"retry_after": "abc"}}
            return {"ok": True, "result": {"message_id": 1}}

        slept = []

        def fake_sleep(seconds):
            slept.append(seconds)

        result = ta.send_alert("test", env=self.env, opener=fake_opener,
                               sleep=fake_sleep)
        self.assertTrue(result["result"]["ok"])
        self.assertEqual(slept, [5])

    def test_json_429_twice_fails(self):
        calls = []

        def fake_opener(url, payload):
            calls.append(1)
            return {"ok": False, "error_code": 429,
                    "parameters": {"retry_after": 1}}

        slept = []

        def fake_sleep(seconds):
            slept.append(seconds)

        result = ta.send_alert("test", env=self.env, opener=fake_opener,
                               sleep=fake_sleep)
        self.assertFalse(result["dry_run"])
        self.assertIn("error", result)
        self.assertEqual(len(calls), 2)


class TestEnvSafety(unittest.TestCase):
    class BadMapping(dict):
        def get(self, key, default=None):
            raise RuntimeError("boom")

    def test_send_alert_env_get_raises_no_crash(self):
        result = ta.send_alert("test", env=self.BadMapping())
        self.assertTrue(result["dry_run"])
        self.assertIn("wajah", result)

    def test_alert_gate_env_get_raises_no_crash(self):
        ok, msg = ta.alert_gate(self.BadMapping())
        self.assertFalse(ok)

    def test_non_mapping_env_returns_dry_run(self):
        result = ta.send_alert("test", env="not-a-mapping")
        self.assertTrue(result["dry_run"])


class TestLoneSurrogate(unittest.TestCase):
    def setUp(self):
        self.env = {
            "TELEGRAM_ALERTS_ENABLED": "true",
            "TELEGRAM_BOT_TOKEN": "123456789:AA-fake-token_1234567890abcd",
            "TELEGRAM_CHAT_ID": "123",
        }

    def test_lone_surrogate_cleaned_from_sent_text(self):
        calls = []

        def fake_opener(url, payload):
            calls.append(payload)
            return {"ok": True, "result": {"message_id": 1}}

        result = ta.send_alert("hello\ud800world", env=self.env,
                               opener=fake_opener)
        self.assertTrue(result["result"]["ok"])
        payload = calls[0]
        self.assertNotIn("\ud800", payload["text"])
        json.dumps(payload)

    def test_lone_surrogate_cleaned_from_dry_run(self):
        env = dict(self.env)
        env["TELEGRAM_ALERTS_ENABLED"] = "false"
        result = ta.send_alert("hello\ud800world", env=env)
        self.assertTrue(result["dry_run"])
        json.dumps(result["payload"])


class TestExistingBehavior(unittest.TestCase):
    def setUp(self):
        self.token = "123456789:AA-fake-token_1234567890abcd"
        self.chat_id = "123"
        self.env = {
            "TELEGRAM_ALERTS_ENABLED": "true",
            "TELEGRAM_BOT_TOKEN": self.token,
            "TELEGRAM_CHAT_ID": self.chat_id,
        }

    def test_invalid_kind_defaults_info(self):
        calls = []

        def fake_opener(url, payload):
            calls.append(payload)
            return {"ok": True, "result": {"message_id": 1}}

        ta.send_alert("test", kind="bogus", env=self.env, opener=fake_opener)
        self.assertIn("[Channel Manager:info]", calls[0]["text"])

    def test_ok_one_not_bool_is_error_and_token_redacted(self):
        def fake_opener(url, payload):
            return {"ok": 1, "description": "bad"}

        result = ta.send_alert("test", env=self.env, opener=fake_opener)
        self.assertFalse(result["dry_run"])
        self.assertIn("error", result)
        self.assertNotIn(self.token, result["error"])

    def test_http_429_retries_once(self):
        calls = []

        def fake_opener(url, payload):
            calls.append(1)
            if len(calls) == 1:
                raise urllib.error.HTTPError(
                    url, 429, "Too Many Requests", {}, None)
            return {"ok": True, "result": {"message_id": 1}}

        slept = []

        def fake_sleep(seconds):
            slept.append(seconds)

        result = ta.send_alert("test", env=self.env, opener=fake_opener,
                               sleep=fake_sleep)
        self.assertTrue(result["result"]["ok"])
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(slept), 1)

    def test_redirect_blocked(self):
        def fake_opener(url, payload):
            raise urllib.error.HTTPError(
                url, 302, "Found", {}, None)

        result = ta.send_alert("test", env=self.env, opener=fake_opener)
        self.assertFalse(result["dry_run"])
        self.assertIn("302", result["error"])

    def test_text_truncated_to_limit(self):
        calls = []

        def fake_opener(url, payload):
            calls.append(payload)
            return {"ok": True, "result": {"message_id": 1}}

        long_text = "x" * 5000
        ta.send_alert(long_text, env=self.env, opener=fake_opener)
        payload = calls[0]
        self.assertLessEqual(len(payload["text"]), ta._MAX_TEXT)

    def test_env_none_uses_os_environ(self):
        old = dict(os.environ)
        try:
            os.environ["TELEGRAM_ALERTS_ENABLED"] = "true"
            os.environ["TELEGRAM_BOT_TOKEN"] = self.token
            os.environ["TELEGRAM_CHAT_ID"] = self.chat_id

            calls = []

            def fake_opener(url, payload):
                calls.append(payload)
                return {"ok": True, "result": {"message_id": 1}}

            result = ta.send_alert("test", opener=fake_opener)
            self.assertTrue(result["result"]["ok"])
            self.assertEqual(len(calls), 1)
        finally:
            os.environ.clear()
            os.environ.update(old)

    def test_dry_run_default_when_disabled(self):
        env = dict(self.env)
        env["TELEGRAM_ALERTS_ENABLED"] = "false"
        result = ta.send_alert("test", env=env)
        self.assertTrue(result["dry_run"])
        self.assertIn("payload", result)

    def test_alert_gate_valid_env(self):
        ok, msg = ta.alert_gate(self.env)
        self.assertTrue(ok)
        self.assertEqual(msg, "alert chalu hai")

    def test_alert_gate_missing_token(self):
        env = dict(self.env)
        del env["TELEGRAM_BOT_TOKEN"]
        ok, msg = ta.alert_gate(env)
        self.assertFalse(ok)

    def test_alert_gate_missing_chat_id(self):
        env = dict(self.env)
        del env["TELEGRAM_CHAT_ID"]
        ok, msg = ta.alert_gate(env)
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
