# Mercury YouTube channel-identity draft — 15 Dec 2026

Status: DRAFT, asal pipeline apply NAHI kiya (Phase 8 apply batch chal raha hai). Posting taale band, kuch post/upload/deploy/push/network/secrets nahi hua.

## Gap (asal code se verify)
`pipeline/youtube_auth.py` (413 line): `exchange_code()` token response se sirf `refresh_token` leta hai — granted `scope` ignore, `access_token` discard. `main()` seedha `store_token(channel, refresh)` karta hai. Galat Gmail rokne ke liye sirf printed warning hai ("sahi Gmail chuno"). Koi `channels.list?mine=true` identity check nahi, expected channel-id milan nahi, granted-scope jaanch nahi, issued-at record nahi. Galat account login = token galat `YT_REFRESH_<CH>` secret mein, phir posting/analytics galat channel par — chup-chaap.

## Mercury rounds
- Round 1 (low, 8,082 token): module + patch sketch + 28 tests. Chook pakdi: tests/patch mein mana kiya `from pipeline import ...`; test fixture channel ID 28 akshar (regex 24 maangta hai) — asal run 4 FAIL + 1 ERROR; patch sketch mein invent context/line/TODO.
- Corrected round (low, 18,924 token): REJECT — invent function (`validate_channel_id`, `truncate_title`, `channel_matches`, module mein `exchange_code`/`store_token`), token URL query mein, scope chhota naam, identity check sirf `--expect-channel-id` dene par (default phir bhi andha).
- Final neeche Muse splice hai: fixture ID 24-akshar, plain import, aur module ki 4 kamiyaan sudhaari — (1) `parsed.ok=True` par channel_id gayab/galat ho toh owner-confirm par bhi ok mil raha tha, ab abort; `ok` exact True lazmi. (2) whitespace wala access token header mein ja sakta tha, ab bina call reject. (3) response 64KB cap asal mein oversize pakadta hai (65537 padh kar). (4) missing/extra scope sorted (stable report).

## Jaanch (offline, asal run)
- Mercury tests sudhaar ke baad: **28/28 PASS** (`python3 -m unittest`, /tmp isolated copy).
- Extra probe **8/8 PASS**: bina-id owner-confirm abort, `ok=1` abort, newline token bina-call reject, oversize fail, bool scope malformed, extra scope ok, issued record mein token key nahi, wrong channel `abort_wrong_channel`.
- Asal Google/YouTube call NOT VERIFIED (network mana tha); channels.list response shape API doc ke hisaab se maana hai.

## Apply-ready?
Draft ke roop mein haan, sharton ke saath:
1. Phase 8 apply batch ke baad asal `youtube_auth.py` dobara padh kar splice: `exchange_code` return `(refresh, access_token, granted_scope)` (asal anchor: `refresh = data.get("refresh_token")` / `_validate_refresh_token(refresh)` / `return refresh`), `main()` mein `--expect-channel-id` arg (asal args: channel, `--client`, `--dry-run`), aur `store_token` se PEHLE scope verify -> `fetch_my_channel` -> `identity_decision` -> confirm par title+id dikha kar haan -> tabhi store. Abort par kuch store nahi.
2. Pehli baar har channel ka asal channel-id Rishabh se confirm karke record karna hoga (expected id abhi kahin likha nahi hai — invent mat karo); uske baad `--expect-channel-id` sakht milan.
3. `issued_record` kahan rakhein (non-secret JSON) — apply samay faisla; record mein token kabhi nahi.
4. Laptop par asal OAuth run se identity jaanch NOT VERIFIED hai — woh Rishabh ke login wala kadam hai.

## Module draft — `pipeline/yt_channel_identity.py`
```python
"""YouTube channel identity verification helpers (stdlib only)."""

import json
import re
import urllib.request

REQUIRED_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]

VALID_CHANNELS = {"snap", "ramtech", "editing"}

CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_-]{22}$")


def verify_granted_scopes(granted):
    """Check granted scopes against required set.

    Returns dict with keys: ok, missing, extra.
    """
    required_set = set(REQUIRED_SCOPES)

    if granted is None:
        return {"ok": False, "missing": sorted(required_set), "extra": []}

    if isinstance(granted, str):
        scopes = granted.split()
    elif isinstance(granted, list):
        scopes = granted
    else:
        # Malformed type (e.g. dict, bool, int)
        return {"ok": False, "missing": sorted(required_set), "extra": []}

    # Any non-str item is malformed
    if not all(isinstance(s, str) for s in scopes):
        return {"ok": False, "missing": sorted(required_set), "extra": []}

    scopes = [s for s in scopes if s]
    present = set(scopes)
    missing = sorted(required_set - present)
    extra = sorted(present - required_set)
    ok = not missing
    return {"ok": ok, "missing": missing, "extra": extra}


def parse_channels_response(data):
    """Parse YouTube channels.list JSON.

    Returns dict with keys: ok, channel_id, title, reason.
    """
    if not isinstance(data, dict):
        return {"ok": False, "channel_id": None, "title": None,
                "reason": "invalid response"}

    items = data.get("items")
    if not isinstance(items, list):
        return {"ok": False, "channel_id": None, "title": None,
                "reason": "missing items"}

    if len(items) != 1:
        return {"ok": False, "channel_id": None, "title": None,
                "reason": "expected exactly one channel"}

    item = items[0]
    if not isinstance(item, dict):
        return {"ok": False, "channel_id": None, "title": None,
                "reason": "invalid item"}

    cid = item.get("id")
    if not isinstance(cid, str) or not CHANNEL_ID_RE.match(cid):
        return {"ok": False, "channel_id": None, "title": None,
                "reason": "invalid channel id"}

    snippet = item.get("snippet")
    if not isinstance(snippet, dict):
        return {"ok": False, "channel_id": None, "title": None,
                "reason": "missing snippet"}

    title = snippet.get("title")
    if not isinstance(title, str):
        return {"ok": False, "channel_id": None, "title": None,
                "reason": "invalid title"}

    title = title.strip()[:200]
    return {"ok": True, "channel_id": cid, "title": title, "reason": ""}


def identity_decision(channel, parsed, expected_channel_id=None, owner_confirmed=False):
    """Decide whether to store token.

    Returns dict with keys: ok, action, reason.
    """
    if channel not in VALID_CHANNELS:
        return {"ok": False, "action": "abort", "reason": "unknown channel"}

    if not isinstance(parsed, dict) or parsed.get("ok") is not True:
        return {"ok": False, "action": "abort",
                "reason": "identity check failed"}
    if not isinstance(parsed.get("channel_id"), str) or not CHANNEL_ID_RE.match(parsed["channel_id"]):
        return {"ok": False, "action": "abort",
                "reason": "identity check failed"}

    if expected_channel_id is not None:
        if not isinstance(expected_channel_id, str) or not CHANNEL_ID_RE.match(expected_channel_id):
            return {"ok": False, "action": "abort_wrong_channel",
                    "reason": "invalid expected channel id"}
        if expected_channel_id != parsed.get("channel_id"):
            return {"ok": False, "action": "abort_wrong_channel",
                    "reason": "channel id mismatch"}
        return {"ok": True, "action": "store_and_record", "reason": ""}

    # No expected id: require explicit owner confirmation (exact True)
    if owner_confirmed is True:
        return {"ok": True, "action": "store_and_record", "reason": ""}

    return {"ok": False, "action": "confirm_required",
            "reason": "owner confirmation required"}


def issued_record(channel, channel_id, title, granted_scopes, now_iso):
    """Build non-secret identity record.

    Raises ValueError on invalid channel, channel_id, or time.
    """
    if channel not in VALID_CHANNELS:
        raise ValueError("invalid channel")

    if not isinstance(channel_id, str) or not CHANNEL_ID_RE.match(channel_id):
        raise ValueError("invalid channel id")

    if not isinstance(now_iso, str) or not now_iso.strip():
        raise ValueError("invalid time")

    if not isinstance(title, str):
        title = ""

    # Normalize scopes to a sorted list of strings
    if isinstance(granted_scopes, str):
        scopes = granted_scopes.split()
    elif isinstance(granted_scopes, list):
        scopes = [s for s in granted_scopes if isinstance(s, str)]
    elif granted_scopes is None:
        scopes = []
    else:
        scopes = []

    scopes = sorted(set(scopes))

    return {
        "channel": channel,
        "secret_name": f"YT_REFRESH_{channel.upper()}",
        "channel_id": channel_id,
        "title": title.strip()[:200],
        "scopes": scopes,
        "issued_at": now_iso,
    }


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_my_channel(access_token, opener=None):
    """Call channels.list?mine=true and return parsed identity.

    Returns dict from parse_channels_response on success; on any error
    returns ok=False with reason. Never echoes the token.
    """
    if not isinstance(access_token, str) or not access_token.strip() or any(c.isspace() for c in access_token) or len(access_token) > 4096:
        return {"ok": False, "channel_id": None, "title": None,
                "reason": "invalid token"}

    url = "https://www.googleapis.com/youtube/v3/channels?part=id,snippet&mine=true"
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + access_token})

    try:
        if opener is None:
            opener = urllib.request.build_opener(_NoRedirect())
        resp = opener.open(req, timeout=30)
        data = resp.read(65537)
        if len(data) > 65536:
            return {"ok": False, "channel_id": None, "title": None, "reason": "response too large"}
        try:
            payload = json.loads(data.decode("utf-8"))
        except Exception:
            return {"ok": False, "channel_id": None, "title": None,
                    "reason": "invalid JSON"}
        return parse_channels_response(payload)
    except Exception:
        return {"ok": False, "channel_id": None, "title": None,
                "reason": "network error"}
```

## Tests draft — `pipeline/tests/test_yt_channel_identity.py`
```python
import unittest
import json
import yt_channel_identity as identity


class FakeResponse:
    def __init__(self, payload_bytes):
        self._payload = payload_bytes

    def read(self, n=-1):
        return self._payload[:n] if n >= 0 else self._payload


class FakeOpener:
    def __init__(self, response=None, error=None):
        self._response = response
        self._error = error
        self.called = False

    def open(self, req, timeout=None):
        self.called = True
        if self._error:
            raise self._error
        return self._response


class TestVerifyScopes(unittest.TestCase):
    def test_ok_all_scopes(self):
        granted = " ".join(identity.REQUIRED_SCOPES)
        result = identity.verify_granted_scopes(granted)
        self.assertTrue(result["ok"])
        self.assertEqual(result["missing"], [])
        self.assertEqual(result["extra"], [])

    def test_missing_one(self):
        granted = " ".join(identity.REQUIRED_SCOPES[1:])
        result = identity.verify_granted_scopes(granted)
        self.assertFalse(result["ok"])
        self.assertIn(identity.REQUIRED_SCOPES[0], result["missing"])

    def test_extra_scope(self):
        granted = " ".join(identity.REQUIRED_SCOPES) + " https://example.com/extra"
        result = identity.verify_granted_scopes(granted)
        self.assertTrue(result["ok"])
        self.assertIn("https://example.com/extra", result["extra"])

    def test_malformed_list_with_bool(self):
        granted = identity.REQUIRED_SCOPES + [True]
        result = identity.verify_granted_scopes(granted)
        self.assertFalse(result["ok"])

    def test_malformed_dict(self):
        result = identity.verify_granted_scopes({"scope": "x"})
        self.assertFalse(result["ok"])

    def test_none(self):
        result = identity.verify_granted_scopes(None)
        self.assertFalse(result["ok"])
        self.assertEqual(len(result["missing"]), len(identity.REQUIRED_SCOPES))


class TestParseChannels(unittest.TestCase):
    def test_ok(self):
        data = {"items": [{"id": "UCaaaaaaaaaaaaaaaaaaaaaa",
                           "snippet": {"title": "  My Channel  "}}]}
        result = identity.parse_channels_response(data)
        self.assertTrue(result["ok"])
        self.assertEqual(result["channel_id"], "UCaaaaaaaaaaaaaaaaaaaaaa")
        self.assertEqual(result["title"], "My Channel")

    def test_zero_items(self):
        result = identity.parse_channels_response({"items": []})
        self.assertFalse(result["ok"])

    def test_two_items(self):
        data = {"items": [{"id": "UCaaaaaaaaaaaaaaaaaaaaaa",
                           "snippet": {"title": "A"}},
                          {"id": "UCbbbbbbbbbbbbbbbbbbbbbb",
                           "snippet": {"title": "B"}}]}
        result = identity.parse_channels_response(data)
        self.assertFalse(result["ok"])

    def test_bad_id(self):
        data = {"items": [{"id": "not-valid", "snippet": {"title": "A"}}]}
        result = identity.parse_channels_response(data)
        self.assertFalse(result["ok"])

    def test_malformed_no_items(self):
        result = identity.parse_channels_response({})
        self.assertFalse(result["ok"])

    def test_malformed_title_non_str(self):
        data = {"items": [{"id": "UCaaaaaaaaaaaaaaaaaaaaaa",
                           "snippet": {"title": 123}}]}
        result = identity.parse_channels_response(data)
        self.assertFalse(result["ok"])

    def test_title_truncation(self):
        long_title = "x" * 300
        data = {"items": [{"id": "UCaaaaaaaaaaaaaaaaaaaaaa",
                           "snippet": {"title": long_title}}]}
        result = identity.parse_channels_response(data)
        self.assertTrue(result["ok"])
        self.assertEqual(len(result["title"]), 200)


class TestIdentityDecision(unittest.TestCase):
    def setUp(self):
        self.parsed_ok = {"ok": True, "channel_id": "UCaaaaaaaaaaaaaaaaaaaaaa",
                           "title": "Test", "reason": ""}
        self.parsed_bad = {"ok": False, "channel_id": None,
                            "title": None, "reason": "fail"}

    def test_invalid_channel(self):
        result = identity.identity_decision("unknown", self.parsed_ok)
        self.assertFalse(result["ok"])
        self.assertEqual(result["action"], "abort")

    def test_parsed_not_ok(self):
        result = identity.identity_decision("snap", self.parsed_bad)
        self.assertFalse(result["ok"])
        self.assertEqual(result["action"], "abort")

    def test_expected_match(self):
        result = identity.identity_decision(
            "snap", self.parsed_ok,
            expected_channel_id="UCaaaaaaaaaaaaaaaaaaaaaa")
        self.assertTrue(result["ok"])
        self.assertEqual(result["action"], "store_and_record")

    def test_expected_mismatch(self):
        result = identity.identity_decision(
            "snap", self.parsed_ok,
            expected_channel_id="UCbbbbbbbbbbbbbbbbbbbbbb")
        self.assertFalse(result["ok"])
        self.assertEqual(result["action"], "abort_wrong_channel")

    def test_no_expected_unconfirmed(self):
        result = identity.identity_decision("snap", self.parsed_ok)
        self.assertFalse(result["ok"])
        self.assertEqual(result["action"], "confirm_required")

    def test_no_expected_confirmed(self):
        result = identity.identity_decision("snap", self.parsed_ok,
                                            owner_confirmed=True)
        self.assertTrue(result["ok"])
        self.assertEqual(result["action"], "store_and_record")

    def test_no_expected_truthy_not_true(self):
        result = identity.identity_decision("snap", self.parsed_ok,
                                            owner_confirmed=1)
        self.assertFalse(result["ok"])
        self.assertEqual(result["action"], "confirm_required")


class TestIssuedRecord(unittest.TestCase):
    def test_record_has_no_token_keys(self):
        record = identity.issued_record(
            "ramtech", "UCaaaaaaaaaaaaaaaaaaaaaa", "Title",
            "scope1 scope2", "2025-01-01T00:00:00Z")
        self.assertNotIn("token", record)
        self.assertNotIn("refresh", record)
        self.assertNotIn("access", record)
        self.assertEqual(record["secret_name"], "YT_REFRESH_RAMTECH")
        self.assertEqual(record["scopes"], ["scope1", "scope2"])

    def test_invalid_channel_raises(self):
        with self.assertRaises(ValueError):
            identity.issued_record("bad", "UCaaaaaaaaaaaaaaaaaaaaaa",
                                   "T", "", "2025-01-01")

    def test_invalid_id_raises(self):
        with self.assertRaises(ValueError):
            identity.issued_record("snap", "bad-id", "T", "", "2025-01-01")

    def test_invalid_time_raises(self):
        with self.assertRaises(ValueError):
            identity.issued_record("snap", "UCaaaaaaaaaaaaaaaaaaaaaa",
                                   "T", "", 123)


class TestFetchMyChannel(unittest.TestCase):
    def test_success(self):
        payload = {"items": [{"id": "UCaaaaaaaaaaaaaaaaaaaaaa",
                              "snippet": {"title": "My Channel"}}]}
        resp = FakeResponse(json.dumps(payload).encode())
        opener = FakeOpener(response=resp)
        result = identity.fetch_my_channel("token123", opener=opener)
        self.assertTrue(result["ok"])
        self.assertEqual(result["channel_id"], "UCaaaaaaaaaaaaaaaaaaaaaa")
        self.assertTrue(opener.called)

    def test_network_error(self):
        opener = FakeOpener(error=RuntimeError("boom"))
        result = identity.fetch_my_channel("token123", opener=opener)
        self.assertFalse(result["ok"])
        self.assertIn("network", result["reason"])

    def test_blank_token_no_call(self):
        opener = FakeOpener()
        result = identity.fetch_my_channel("   ", opener=opener)
        self.assertFalse(result["ok"])
        self.assertFalse(opener.called)

    def test_long_token_no_call(self):
        opener = FakeOpener()
        result = identity.fetch_my_channel("t" * 5000, opener=opener)
        self.assertFalse(result["ok"])
        self.assertFalse(opener.called)


if __name__ == "__main__":
    unittest.main()
```

## Agla gap
Iska apply lane Phase 8 batch ke baad, ya agla untouched gap. Legacy archive Rishabh ka faisla, nahi chhua.
