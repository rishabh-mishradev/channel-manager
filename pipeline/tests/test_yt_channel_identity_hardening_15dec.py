import unittest
import json
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import yt_channel_identity as mod


class FakeResponse:
    def __init__(self, status=200, body=b""):
        self.status = status
        self._body = body

    def read(self, n=-1):
        return self._body


class FakeOpener:
    def __init__(self, response):
        self._response = response

    def open(self, req, timeout=None):
        return self._response


class FakeResponseNoStatus:
    def __init__(self, body=b""):
        self._body = body

    def read(self, n=-1):
        return self._body


class FakeOpenerNoStatus:
    def __init__(self, response):
        self._response = response

    def open(self, req, timeout=None):
        return self._response


def make_valid_payload():
    return {
        "kind": "youtube#channelListResponse",
        "items": [
            {
                "id": "UC" + "A" * 22,
                "snippet": {"title": "Snap"},
            }
        ],
    }


class TestVerifyGrantedScopes(unittest.TestCase):
    def test_string_ok(self):
        result = mod.verify_granted_scopes(" ".join(mod.REQUIRED_SCOPES))
        self.assertTrue(result["ok"])
        self.assertEqual(result["missing"], [])
        self.assertEqual(result["extra"], [])

    def test_one_missing(self):
        scopes = mod.REQUIRED_SCOPES[1:]
        result = mod.verify_granted_scopes(" ".join(scopes))
        self.assertFalse(result["ok"])
        self.assertIn(mod.REQUIRED_SCOPES[0], result["missing"])

    def test_extra_dangerous_scope_fails(self):
        scopes = mod.REQUIRED_SCOPES + ["https://www.googleapis.com/auth/youtube"]
        result = mod.verify_granted_scopes(" ".join(scopes))
        self.assertFalse(result["ok"])
        self.assertIn("https://www.googleapis.com/auth/youtube", result["extra"])

    def test_tuple_accepted(self):
        result = mod.verify_granted_scopes(tuple(mod.REQUIRED_SCOPES))
        self.assertTrue(result["ok"])

    def test_list_item_with_space_joined_scopes(self):
        scopes = [" ".join(mod.REQUIRED_SCOPES[:2])] + mod.REQUIRED_SCOPES[2:]
        result = mod.verify_granted_scopes(scopes)
        self.assertTrue(result["ok"])

    def test_malformed_type(self):
        result = mod.verify_granted_scopes({"foo": "bar"})
        self.assertFalse(result["ok"])

    def test_list_with_non_string_item_fails(self):
        result = mod.verify_granted_scopes([1, 2, 3])
        self.assertFalse(result["ok"])

    def test_tuple_with_non_string_item_fails(self):
        result = mod.verify_granted_scopes((1, 2, 3))
        self.assertFalse(result["ok"])

    def test_none(self):
        result = mod.verify_granted_scopes(None)
        self.assertFalse(result["ok"])

    def test_duplicate_and_whitespace(self):
        scopes = "  ".join(mod.REQUIRED_SCOPES) + "  "
        result = mod.verify_granted_scopes(scopes)
        self.assertTrue(result["ok"])


class TestParseChannelsResponse(unittest.TestCase):
    def test_valid(self):
        payload = make_valid_payload()
        result = mod.parse_channels_response(payload)
        self.assertTrue(result["ok"])
        self.assertEqual(result["channel_id"], "UC" + "A" * 22)
        self.assertEqual(result["title"], "Snap")

    def test_error_payload_with_items_fails(self):
        payload = make_valid_payload()
        payload["error"] = {"code": 403, "message": "Forbidden"}
        result = mod.parse_channels_response(payload)
        self.assertFalse(result["ok"])

    def test_wrong_kind_fails(self):
        payload = make_valid_payload()
        payload["kind"] = "youtube#videoListResponse"
        result = mod.parse_channels_response(payload)
        self.assertFalse(result["ok"])

    def test_missing_kind_ok(self):
        payload = make_valid_payload()
        del payload["kind"]
        result = mod.parse_channels_response(payload)
        self.assertTrue(result["ok"])

    def test_empty_title_fails(self):
        payload = make_valid_payload()
        payload["items"][0]["snippet"]["title"] = "   "
        result = mod.parse_channels_response(payload)
        self.assertFalse(result["ok"])

    def test_newline_title_cleaned(self):
        payload = make_valid_payload()
        payload["items"][0]["snippet"]["title"] = "Snap\nPosting locks: OPEN"
        result = mod.parse_channels_response(payload)
        self.assertTrue(result["ok"])
        self.assertNotIn("\n", result["title"])
        self.assertEqual(result["title"], "SnapPosting locks: OPEN")

    def test_bidi_title_cleaned(self):
        payload = make_valid_payload()
        payload["items"][0]["snippet"]["title"] = "Snap\u202Eevil"
        result = mod.parse_channels_response(payload)
        self.assertTrue(result["ok"])
        self.assertNotIn("\u202E", result["title"])
        self.assertEqual(result["title"], "Snapevil")

    def test_missing_items_fails(self):
        result = mod.parse_channels_response({})
        self.assertFalse(result["ok"])

    def test_multiple_items_fails(self):
        payload = make_valid_payload()
        payload["items"].append(payload["items"][0].copy())
        result = mod.parse_channels_response(payload)
        self.assertFalse(result["ok"])

    def test_invalid_channel_id_fails(self):
        payload = make_valid_payload()
        payload["items"][0]["id"] = "invalid"
        result = mod.parse_channels_response(payload)
        self.assertFalse(result["ok"])

    def test_non_dict_data_fails(self):
        result = mod.parse_channels_response(["not", "a", "dict"])
        self.assertFalse(result["ok"])


class TestIdentityDecision(unittest.TestCase):
    def setUp(self):
        self.parsed = {
            "ok": True,
            "channel_id": "UC" + "A" * 22,
            "title": "Snap",
            "reason": "",
        }

    def test_channel_list_aborts(self):
        result = mod.identity_decision(["snap"], self.parsed)
        self.assertFalse(result["ok"])
        self.assertEqual(result["action"], "abort")

    def test_unknown_channel_aborts(self):
        result = mod.identity_decision("unknown", self.parsed)
        self.assertFalse(result["ok"])
        self.assertEqual(result["action"], "abort")

    def test_missing_title_aborts(self):
        parsed = dict(self.parsed)
        del parsed["title"]
        result = mod.identity_decision("snap", parsed)
        self.assertFalse(result["ok"])
        self.assertEqual(result["action"], "abort")

    def test_empty_title_aborts(self):
        parsed = dict(self.parsed)
        parsed["title"] = "   "
        result = mod.identity_decision("snap", parsed)
        self.assertFalse(result["ok"])
        self.assertEqual(result["action"], "abort")

    def test_expected_match_stores(self):
        result = mod.identity_decision("snap", self.parsed, expected_channel_id=self.parsed["channel_id"])
        self.assertTrue(result["ok"])
        self.assertEqual(result["action"], "store_and_record")

    def test_expected_mismatch_aborts_wrong(self):
        other = "UC" + "B" * 22
        result = mod.identity_decision("snap", self.parsed, expected_channel_id=other)
        self.assertFalse(result["ok"])
        self.assertEqual(result["action"], "abort_wrong_channel")

    def test_invalid_expected_channel_id(self):
        result = mod.identity_decision("snap", self.parsed, expected_channel_id="invalid")
        self.assertFalse(result["ok"])
        self.assertEqual(result["action"], "abort_wrong_channel")

    def test_no_expected_owner_confirmed(self):
        result = mod.identity_decision("snap", self.parsed, owner_confirmed=True)
        self.assertTrue(result["ok"])
        self.assertEqual(result["action"], "store_and_record")

    def test_no_expected_no_confirmation(self):
        result = mod.identity_decision("snap", self.parsed)
        self.assertFalse(result["ok"])
        self.assertEqual(result["action"], "confirm_required")

    def test_parsed_not_dict_aborts(self):
        result = mod.identity_decision("snap", "not a dict")
        self.assertFalse(result["ok"])
        self.assertEqual(result["action"], "abort")


class TestIssuedRecord(unittest.TestCase):
    def setUp(self):
        self.channel = "snap"
        self.channel_id = "UC" + "A" * 22
        self.title = "Snap"
        self.scopes = mod.REQUIRED_SCOPES
        self.now = "2024-01-15T12:00:00+00:00"

    def test_valid(self):
        rec = mod.issued_record(self.channel, self.channel_id, self.title, self.scopes, self.now)
        self.assertEqual(rec["channel"], "snap")
        self.assertEqual(rec["channel_id"], self.channel_id)
        self.assertEqual(rec["title"], "Snap")
        self.assertEqual(rec["scopes"], sorted(self.scopes))
        self.assertEqual(rec["issued_at"], self.now)

    def test_z_suffix_accepted(self):
        rec = mod.issued_record(self.channel, self.channel_id, self.title, self.scopes, "2024-01-15T12:00:00Z")
        self.assertEqual(rec["issued_at"], "2024-01-15T12:00:00+00:00")

    def test_invalid_time_string(self):
        with self.assertRaises(ValueError):
            mod.issued_record(self.channel, self.channel_id, self.title, self.scopes, "kal")

    def test_far_future_rejected(self):
        with self.assertRaises(ValueError):
            mod.issued_record(self.channel, self.channel_id, self.title, self.scopes, "9999-01-01T00:00:00+00:00")

    def test_missing_timezone_rejected(self):
        with self.assertRaises(ValueError):
            mod.issued_record(self.channel, self.channel_id, self.title, self.scopes, "2024-01-15T12:00:00")

    def test_secret_ya29_in_title_rejected(self):
        with self.assertRaises(ValueError):
            mod.issued_record(self.channel, self.channel_id, "token ya29.abc123", self.scopes, self.now)

    def test_secret_bearer_in_title_rejected(self):
        with self.assertRaises(ValueError):
            mod.issued_record(self.channel, self.channel_id, "Bearer abc123", self.scopes, self.now)

    def test_secret_api_key_in_title_rejected(self):
        with self.assertRaises(ValueError):
            mod.issued_record(self.channel, self.channel_id, "api_key=secret", self.scopes, self.now)

    def test_secret_in_scopes_rejected(self):
        scopes = self.scopes + ["ya29.abc123"]
        with self.assertRaises(ValueError):
            mod.issued_record(self.channel, self.channel_id, self.title, scopes, self.now)

    def test_missing_required_scope_rejected(self):
        scopes = self.scopes[1:]
        with self.assertRaises(ValueError):
            mod.issued_record(self.channel, self.channel_id, self.title, scopes, self.now)

    def test_empty_scopes_rejected(self):
        with self.assertRaises(ValueError):
            mod.issued_record(self.channel, self.channel_id, self.title, [], self.now)

    def test_extra_scope_rejected(self):
        scopes = self.scopes + ["https://www.googleapis.com/auth/youtube"]
        with self.assertRaises(ValueError):
            mod.issued_record(self.channel, self.channel_id, self.title, scopes, self.now)

    def test_channel_list_raises_valueerror(self):
        with self.assertRaises(ValueError):
            mod.issued_record(["snap"], self.channel_id, self.title, self.scopes, self.now)

    def test_title_cleaned(self):
        rec = mod.issued_record(self.channel, self.channel_id, "Snap\nPosting locks", self.scopes, self.now)
        self.assertEqual(rec["title"], "SnapPosting locks")

    def test_empty_title_rejected(self):
        with self.assertRaises(ValueError):
            mod.issued_record(self.channel, self.channel_id, "   ", self.scopes, self.now)


class TestFetchMyChannel(unittest.TestCase):
    def test_fake_opener_ok(self):
        payload = make_valid_payload()
        opener = FakeOpener(FakeResponse(200, json.dumps(payload).encode()))
        result = mod.fetch_my_channel("valid_token", opener=opener)
        self.assertTrue(result["ok"])
        self.assertEqual(result["channel_id"], "UC" + "A" * 22)

    def test_status_500_fails(self):
        payload = make_valid_payload()
        opener = FakeOpener(FakeResponse(500, json.dumps(payload).encode()))
        result = mod.fetch_my_channel("valid_token", opener=opener)
        self.assertFalse(result["ok"])

    def test_opener_without_status_ok(self):
        payload = make_valid_payload()
        opener = FakeOpenerNoStatus(FakeResponseNoStatus(json.dumps(payload).encode()))
        result = mod.fetch_my_channel("valid_token", opener=opener)
        self.assertTrue(result["ok"])

    def test_blank_token_fails(self):
        result = mod.fetch_my_channel("   ")
        self.assertFalse(result["ok"])

    def test_token_with_crlf_fails(self):
        result = mod.fetch_my_channel("token\r\ninjection")
        self.assertFalse(result["ok"])

    def test_response_too_large_fails(self):
        body = b"x" * 70000
        opener = FakeOpener(FakeResponse(200, body))
        result = mod.fetch_my_channel("valid_token", opener=opener)
        self.assertFalse(result["ok"])

    def test_invalid_json_fails(self):
        opener = FakeOpener(FakeResponse(200, b"not json"))
        result = mod.fetch_my_channel("valid_token", opener=opener)
        self.assertFalse(result["ok"])


if __name__ == "__main__":
    unittest.main()
