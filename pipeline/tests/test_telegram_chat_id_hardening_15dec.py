"""Semantic hardening tests for telegram_chat_id.py (15-Dec-2026, corrected).

Har gap ka test + purane sahi vyavhaar ke regression tests.
Network kabhi nahi — opener mock use hota hai.
"""
import json
import os
import sys
import unittest
import urllib.error
from unittest.mock import patch

# pipeline dir ko sys.path mein jodo (pipeline. prefix nahi)
_PIPELINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PIPELINE_DIR not in sys.path:
    sys.path.insert(0, _PIPELINE_DIR)

import telegram_chat_id as tg


def _mk_chat(chat_id, type_="private", username="", first_name="", title=""):
    chat = {"id": chat_id, "type": type_}
    if username:
        chat["username"] = username
    if first_name:
        chat["first_name"] = first_name
    if title:
        chat["title"] = title
    return chat


def _mk_update(chat, date=100, key="message"):
    return {key: {"chat": chat, "date": date}}


class TestChatIdCanonical(unittest.TestCase):
    """Gap #1: chat_id 0 reject, abs > 1e18 reject, bool reject."""

    def test_zero_rejected(self):
        self.assertIsNone(tg._canonical_chat_id(0))
        self.assertIsNone(tg._canonical_chat_id("0"))
        self.assertIsNone(tg._canonical_chat_id("-0"))
        self.assertIsNone(tg._canonical_chat_id(0.0))

    def test_huge_int_rejected(self):
        self.assertIsNone(tg._canonical_chat_id(10**40))
        self.assertIsNone(tg._canonical_chat_id(-(10**40)))
        self.assertIsNone(tg._canonical_chat_id(10**18 + 1))
        self.assertIsNone(tg._canonical_chat_id(-(10**18 + 1)))

    def test_boundary_accepted(self):
        self.assertEqual(tg._canonical_chat_id(10**18), 10**18)
        self.assertEqual(tg._canonical_chat_id(-(10**18)), -(10**18))

    def test_bool_rejected(self):
        self.assertIsNone(tg._canonical_chat_id(True))
        self.assertIsNone(tg._canonical_chat_id(False))

    def test_negative_channel_id_valid(self):
        # -100999 valid (channel id)
        self.assertEqual(tg._canonical_chat_id(-100999), -100999)
        self.assertEqual(tg._canonical_chat_id("-100999"), -100999)


class TestNameCleaning(unittest.TestCase):
    """Gap #2: control chars/newline/bidi kabhi output mein nahi."""

    def test_newline_in_first_name_replaced(self):
        chat = _mk_chat(1, first_name="Abc\nTELEGRAM_CHAT_ID=999 [private] fake")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertEqual(len(result), 1)
        self.assertNotIn("\n", result[0]["name"])
        self.assertNotIn("TELEGRAM_CHAT_ID=", result[0]["name"].upper())
        # newline space se replace hua
        self.assertIn(" ", result[0]["name"])

    def test_telegram_chat_id_pattern_neutralized_case_insensitive(self):
        # lowercase pattern bhi neutralize hona chahiye
        chat = _mk_chat(52, first_name="telegram_chat_id=123")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertNotIn("TELEGRAM_CHAT_ID=", result[0]["name"].upper())

    def test_telegram_chat_id_pattern_neutralized_multiple(self):
        chat = _mk_chat(53, first_name="TELEGRAM_CHAT_ID=1 TELEGRAM_CHAT_ID=2")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertNotIn("TELEGRAM_CHAT_ID=", result[0]["name"].upper())

    def test_telegram_chat_id_pattern_neutralized_in_title(self):
        chat = _mk_chat(55, title="Title TELEGRAM_CHAT_ID=999", type_="channel")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertNotIn("TELEGRAM_CHAT_ID=", result[0]["name"].upper())

    def test_bidi_in_username_replaced(self):
        chat = _mk_chat(2, username="evil\u202Euser")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertEqual(len(result), 1)
        self.assertNotIn("\u202E", result[0]["username"])

    def test_control_chars_removed(self):
        chat = _mk_chat(3, first_name="Bad\x00\x01\x7fName")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertEqual(len(result), 1)
        self.assertNotIn("\x00", result[0]["name"])
        self.assertNotIn("\x01", result[0]["name"])
        self.assertNotIn("\x7f", result[0]["name"])

    def test_invalid_username_empty_but_chat_kept(self):
        # digit se start -> invalid username -> "" but chat still present
        chat = _mk_chat(4, username="123abc")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["username"], "")
        self.assertEqual(result[0]["chat_id"], 4)

    def test_short_username_empty(self):
        # "ab" (2 chars) Telegram rules (min 5) ke hisaab se invalid -> ""
        chat = _mk_chat(54, username="ab")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertEqual(result[0]["username"], "")
        self.assertEqual(result[0]["chat_id"], 54)

    def test_valid_username_kept(self):
        chat = _mk_chat(5, username="rishabh_123")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertEqual(result[0]["username"], "rishabh_123")

    def test_title_cleaned_too(self):
        chat = _mk_chat(6, title="Title\nWith Newline", type_="channel")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertNotIn("\n", result[0]["name"])


class TestTypeValidation(unittest.TestCase):
    """Gap #3: unknown type -> "?", --private-only safe."""

    def test_unknown_type_becomes_question(self):
        chat = _mk_chat(7, type_="private-evil")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertEqual(result[0]["type"], "?")

    def test_known_types_kept(self):
        for t in tg.VALID_TYPES:
            chat = _mk_chat(100, type_=t)
            result = tg.extract_chats([_mk_update(chat)])
            self.assertEqual(result[0]["type"], t)

    def test_private_only_excludes_unknown(self):
        chats = [
            _mk_update(_mk_chat(1, type_="private")),
            _mk_update(_mk_chat(2, type_="private-evil")),
            _mk_update(_mk_chat(3, type_="channel")),
        ]
        result = tg.extract_chats(chats)
        private_only = [c for c in result if c["type"] == "private"]
        self.assertEqual([c["chat_id"] for c in private_only], [1])

    def test_private_only_filter_in_main(self):
        # main() ke --private-only path ka test
        import io
        def fake_opener(url):
            return {"ok": True, "result": [
                _mk_update(_mk_chat(1, type_="private")),
                _mk_update(_mk_chat(2, type_="private-evil")),
                _mk_update(_mk_chat(3, type_="channel")),
            ]}
        buf = io.StringIO()
        with patch("sys.stdout", buf):
            rc = tg.main(["--private-only", "--json"], opener=fake_opener,
                         env={"TELEGRAM_BOT_TOKEN": "12345:AA-fake-IJKLMNOPQRSTUVWXYZabcdefghij"})
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual([c["chat_id"] for c in data["chats"]], [1])


class TestDateValidation(unittest.TestCase):
    """Gap #4: date range sane."""

    def test_negative_huge_date_fallback_zero(self):
        chat = _mk_chat(10)
        result = tg.extract_chats([_mk_update(chat, date=-999999999999)])
        self.assertEqual(result[0]["last_date"], 0)

    def test_future_huge_date_fallback_zero(self):
        chat = _mk_chat(11)
        result = tg.extract_chats([_mk_update(chat, date=99999999999999999)])
        self.assertEqual(result[0]["last_date"], 0)

    def test_string_date_capped(self):
        chat = _mk_chat(12)
        result = tg.extract_chats([_mk_update(chat, date="99999999999999999")])
        self.assertEqual(result[0]["last_date"], 0)

    def test_valid_dates_kept(self):
        chat = _mk_chat(13)
        result = tg.extract_chats([_mk_update(chat, date=1_000_000_000)])
        self.assertEqual(result[0]["last_date"], 1_000_000_000)

    def test_sort_still_correct(self):
        chats = [
            _mk_update(_mk_chat(1), date=100),
            _mk_update(_mk_chat(2), date=200),
            _mk_update(_mk_chat(3), date=50),
        ]
        result = tg.extract_chats(chats)
        self.assertEqual([c["chat_id"] for c in result], [2, 1, 3])


class TestTokenValidation(unittest.TestCase):
    """Gap #5: token ASCII only."""

    def test_unicode_digits_rejected(self):
        # Devanagari digits
        self.assertFalse(tg._is_valid_token("१२३४५:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghij"))

    def test_unicode_alnum_rejected(self):
        # Devanagari akshar
        self.assertFalse(tg._is_valid_token("12345:अआइईउऊऋऌऍऎएऐऑऒओऔकखगघ"))

    def test_ascii_token_accepted(self):
        self.assertTrue(tg._is_valid_token("12345:AA-fake-IJKLMNOPQRSTUVWXYZabcdefghij"))

    def test_ascii_token_with_dash_underscore(self):
        self.assertTrue(tg._is_valid_token("12345:ABCDEFGHIJKLMNOPQRSTUVWXYZabc-def_ghi"))

    def test_token_short_rejected(self):
        self.assertFalse(tg._is_valid_token("1234:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghij"))

    def test_token_no_colon_rejected(self):
        self.assertFalse(tg._is_valid_token("12345ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghij"))


class TestRegression(unittest.TestCase):
    """Purane sahi vyavhaar."""

    def test_dedupe_latest_wins(self):
        chats = [
            _mk_update(_mk_chat(1, first_name="Old"), date=100),
            _mk_update(_mk_chat(1, first_name="New"), date=200),
        ]
        result = tg.extract_chats(chats)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["name"], "New")
        self.assertEqual(result[0]["last_date"], 200)

    def test_callback_query_processed(self):
        upd = {"callback_query": {"message": {
            "chat": _mk_chat(20), "date": 300}, "date": 400}}
        result = tg.extract_chats([upd])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["chat_id"], 20)
        self.assertEqual(result[0]["last_date"], 300)  # message date first

    def test_callback_query_fallback_to_cb_date(self):
        upd = {"callback_query": {"message": {
            "chat": _mk_chat(21)}, "date": 400}}
        result = tg.extract_chats([upd])
        self.assertEqual(result[0]["last_date"], 400)

    def test_edited_channel_post_processed(self):
        chat = _mk_chat(-100999, type_="channel", title="Chan")
        result = tg.extract_chats([_mk_update(chat, key="edited_channel_post")])
        self.assertEqual(result[0]["chat_id"], -100999)

    def test_my_chat_member_processed(self):
        chat = _mk_chat(30, type_="group", title="Grp")
        result = tg.extract_chats([_mk_update(chat, key="my_chat_member")])
        self.assertEqual(result[0]["chat_id"], 30)

    def test_malformed_skipped(self):
        updates = [
            None,
            "not dict",
            {"message": None},
            {"message": {"chat": None}},
            {"message": {"chat": {"id": "abc"}}},
            {"message": {"chat": {"id": 1}}},  # valid
        ]
        result = tg.extract_chats(updates)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["chat_id"], 1)

    def test_name_precedence_title_first(self):
        chat = _mk_chat(40, type_="channel", title="Title", first_name="First",
                        username="user")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertEqual(result[0]["name"], "Title")

    def test_username_fallback_when_no_name(self):
        chat = _mk_chat(41, username="someuser")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertEqual(result[0]["name"], "someuser")

    def test_sort_deterministic(self):
        chats = [
            _mk_update(_mk_chat(5), date=100),
            _mk_update(_mk_chat(1), date=100),
            _mk_update(_mk_chat(3), date=100),
        ]
        result = tg.extract_chats(chats)
        self.assertEqual([c["chat_id"] for c in result], [1, 3, 5])


class TestFetchChats(unittest.TestCase):
    """fetch_chats error paths + token redaction."""

    def test_invalid_token_returns_error(self):
        chats, err = tg.fetch_chats("bad_token")
        self.assertIsNone(chats)
        self.assertIsNotNone(err)
        self.assertNotIn("bad_token", err)

    def test_network_error_redacts_token(self):
        token = "1234567:-fake-IJKLMNOPQRSTUVWXYZabcdefghij"

        def bad_opener(url):
            raise ConnectionError(f"failed to connect to {url}")
        chats, err = tg.fetch_chats(token, opener=bad_opener)
        self.assertIsNone(chats)
        self.assertNotIn(token, err)
        self.assertIn("<token-redacted>", err)

    def test_http_error_no_token_leak(self):
        token = "1234567:-fake-IJKLMNOPQRSTUVWXYZabcdefghij"

        def http_opener(url):
            raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)
        chats, err = tg.fetch_chats(token, opener=http_opener)
        self.assertIsNone(chats)
        self.assertNotIn(token, err)
        self.assertIn("HTTP 401", err)  # asal HTTP path, NameError nahi

    def test_response_too_large(self):
        token = "1234567:-fake-IJKLMNOPQRSTUVWXYZabcdefghij"

        def raise_opener(url):
            raise ValueError("response too large")
        chats, err = tg.fetch_chats(token, opener=raise_opener)
        self.assertIsNone(chats)
        self.assertIn("network fail", err)

    def test_success_path(self):
        token = "1234567:-fake-IJKLMNOPQRSTUVWXYZabcdefghij"

        def ok_opener(url):
            return {"ok": True, "result": [
                _mk_update(_mk_chat(1, first_name="Test"))
            ]}
        chats, err = tg.fetch_chats(token, opener=ok_opener)
        self.assertIsNone(err)
        self.assertEqual(len(chats), 1)
        self.assertEqual(chats[0]["chat_id"], 1)


class TestMainOutput(unittest.TestCase):
    def test_main_json_output(self):
        import io
        token = "1234567:-fake-IJKLMNOPQRSTUVWXYZabcdefghij"

        def ok_opener(url):
            return {"ok": True, "result": [
                _mk_update(_mk_chat(1, first_name="Test"))
            ]}
        buf = io.StringIO()
        with patch("sys.stdout", buf):
            rc = tg.main(["--json"], opener=ok_opener,
                         env={"TELEGRAM_BOT_TOKEN": token})
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["chats"][0]["chat_id"], 1)

    def test_main_plain_output_no_token(self):
        import io
        token = "1234567:-fake-IJKLMNOPQRSTUVWXYZabcdefghij"

        def ok_opener(url):
            return {"ok": True, "result": [
                _mk_update(_mk_chat(1, first_name="Test"))
            ]}
        buf = io.StringIO()
        with patch("sys.stdout", buf):
            rc = tg.main([], opener=ok_opener,
                         env={"TELEGRAM_BOT_TOKEN": token})
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertNotIn(token, out)
        self.assertIn("TELEGRAM_CHAT_ID=1", out)

    def test_main_no_chats_returns_1(self):
        import io
        token = "1234567:-fake-IJKLMNOPQRSTUVWXYZabcdefghij"

        def empty_opener(url):
            return {"ok": True, "result": []}
        buf = io.StringIO()
        with patch("sys.stderr", buf):
            rc = tg.main([], opener=empty_opener,
                         env={"TELEGRAM_BOT_TOKEN": token})
        self.assertEqual(rc, 1)


class TestApplyCorrections(unittest.TestCase):
    """Apply lane mein mili chook: string seema, C1/ZW, error safaai."""

    def test_string_boundary_matches_int(self):
        self.assertEqual(tg._canonical_chat_id(str(10**18)), 10**18)
        self.assertEqual(tg._canonical_chat_id(str(-(10**18))), -(10**18))
        self.assertIsNone(tg._canonical_chat_id(str(10**18 + 1)))

    def test_c1_and_zero_width_removed(self):
        chat = _mk_chat(60, first_name="A\x85B\u200bC\ufeffD")
        result = tg.extract_chats([_mk_update(chat)])
        for ch in ("\x85", "\u200b", "\ufeff"):
            self.assertNotIn(ch, result[0]["name"])

    def test_date_string_edges(self):
        self.assertIsNone(tg._valid_date("--5"))
        self.assertIsNone(tg._valid_date("9" * 5000))
        self.assertEqual(tg._valid_date("2000000000"), 2_000_000_000)
        self.assertIsNone(tg._valid_date("-1"))

    def test_error_description_cannot_forge_line(self):
        token = "1234567:-fake-IJKLMNOPQRSTUVWXYZabcdefghij"

        def opener(url):
            return {"ok": False,
                    "description": "bura\nTELEGRAM_CHAT_ID=999 [private] fake"}
        chats, err = tg.fetch_chats(token, opener=opener)
        self.assertIsNone(chats)
        self.assertNotIn("\nTELEGRAM_CHAT_ID=", err)
        self.assertNotIn("TELEGRAM_CHAT_ID=", err.upper())

    def test_response_too_large_real_opener_path(self):
        token = "1234567:-fake-IJKLMNOPQRSTUVWXYZabcdefghij"

        class FakeResp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n):
                return b"x" * n

        class FakeOpener:
            def open(self, url, timeout=None):
                return FakeResp()

        with patch.object(tg, "_build_opener", return_value=FakeOpener()):
            chats, err = tg.fetch_chats(token)
        self.assertIsNone(chats)
        self.assertIn("response too large", err)
        self.assertNotIn(token, err)


if __name__ == "__main__":
    unittest.main()
