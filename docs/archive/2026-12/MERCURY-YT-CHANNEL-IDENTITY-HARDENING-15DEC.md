# Mercury draft — yt_channel_identity hardening (15 Dec 2026)

**Status:** Draft, asal pipeline mein apply NAHI kiya. Apply lane mein poori file replacement + nayi test file + poori suite (Windows laptop samet) + laptop copy/commit/push/CI shart hai.

## Gap (probe se sabit, asal code par)
- `verify_granted_scopes`: extra khatarnak scope (`auth/youtube` full) par `ok=True`; tuple granted par saare missing; list item mein space-joined scope missing.
- `parse_channels_response`: error payload + items par ok; galat `kind` ok; khaali title ok; title mein newline spoof ("Posting locks: OPEN") aur bidi U+202E waisa hi return.
- `identity_decision`: channel list (unhashable) par TypeError crash; parsed title gayab phir bhi `store_and_record`.
- `issued_record`: `now_iso="kal"` aur saal 9999 future accept; title/scope mein `ya29.` secret record mein; required scope khaali phir bhi record; channel list crash.
- `fetch_my_channel`: HTTP 500 + valid JSON par `ok=True` (status check gayab). Token CRLF rok, size cap, no-redirect sahi the, barkarar.

## Mercury rounds (low, ek-ek call)
- Round 1: 32,320 token. Test 52/52 PASS, Muse probe 25/26 (issued_record extra scope chook), batch15 overlay 59/59 PASS.
- Corrected round: 13,123 token. Sirf extra-scope ValueError + test sys.path bootstrap + naya test; module diff sirf 2 line.
- Final: naya test **53/53 PASS** (seedha `python3 pipeline/tests/...` se), batch15 laneA overlay **59/59 PASS**, Muse probe extra-scope PASS, network-zero (fake opener).

## Behaviour badlav (owner ko batana hai)
- Extra scope (required 4 se zyada) ab token store rokega — Google agar kabhi extra scope de toh login dobara karna hoga.
- Khaali title wala channel identity fail hoga; title se newline/control/bidi saaf hoga.
- `issued_record` ab asal ISO timezone-wala time maangega, 1 din se zyada future reject, secret-jaisi cheez title/scope mein reject, required scope missing/extra reject.
- HTTP status 200 na ho toh identity fail (status attribute gayab fake opener par purana vyavhaar).

## NOT VERIFIED
- Live Google channels.list jawab (kind/title asal roop) — asal login par hi pata chalega.
- Caller `youtube_auth.py` ke saath asal OAuth flow.

## Sudhri file — pipeline/yt_channel_identity.py (poori replacement)

```python
"""YouTube channel identity verification helpers (stdlib only)."""

import datetime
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

# Control characters and bidi override/embedding/isolate characters
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")

# Patterns that indicate secrets; never allow these in records
_SECRET_PATTERNS = (
    re.compile(r"ya29\.[A-Za-z0-9_-]+"),
    re.compile(r"Bearer\s+\S+", re.IGNORECASE),
    re.compile(r"api_key=\S+", re.IGNORECASE),
)


def _contains_secret(text):
    """Return True if text looks like it contains a secret."""
    return any(p.search(text) for p in _SECRET_PATTERNS)


def _clean_text(text):
    """Remove control characters and bidi overrides, then strip."""
    return _CONTROL_RE.sub("", text).strip()


def verify_granted_scopes(granted):
    """Check granted scopes against required set.

    Returns dict with keys: ok, missing, extra.
    """
    required_set = set(REQUIRED_SCOPES)

    if granted is None:
        return {"ok": False, "missing": sorted(required_set), "extra": []}

    if isinstance(granted, str):
        scopes = granted.split()
    elif isinstance(granted, (list, tuple)):
        # Accept lists and tuples; split space-joined items
        scopes = []
        for item in granted:
            if not isinstance(item, str):
                return {"ok": False, "missing": sorted(required_set), "extra": []}
            scopes.extend(item.split())
    else:
        # Malformed type (e.g. dict, bool, int)
        return {"ok": False, "missing": sorted(required_set), "extra": []}

    scopes = [s for s in scopes if s]
    present = set(scopes)
    missing = sorted(required_set - present)
    extra = sorted(present - required_set)
    # Fail closed: any extra scope is unacceptable
    ok = not missing and not extra
    return {"ok": ok, "missing": missing, "extra": extra}


def parse_channels_response(data):
    """Parse YouTube channels.list JSON.

    Returns dict with keys: ok, channel_id, title, reason.
    """
    if not isinstance(data, dict):
        return {"ok": False, "channel_id": None, "title": None,
                "reason": "invalid response"}

    # Error payload takes precedence even if items exist
    if "error" in data:
        return {"ok": False, "channel_id": None, "title": None,
                "reason": "api error"}

    # If kind is present, it must be the channels list kind
    kind = data.get("kind")
    if kind is not None and kind != "youtube#channelListResponse":
        return {"ok": False, "channel_id": None, "title": None,
                "reason": "unexpected kind"}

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

    # Strip control characters and surrounding whitespace
    title = _clean_text(title)
    if not title:
        return {"ok": False, "channel_id": None, "title": None,
                "reason": "empty title"}

    title = title[:200]
    return {"ok": True, "channel_id": cid, "title": title, "reason": ""}


def identity_decision(channel, parsed, expected_channel_id=None, owner_confirmed=False):
    """Decide whether to store token.

    Returns dict with keys: ok, action, reason.
    """
    if not isinstance(channel, str) or channel not in VALID_CHANNELS:
        return {"ok": False, "action": "abort", "reason": "unknown channel"}

    if not isinstance(parsed, dict) or parsed.get("ok") is not True:
        return {"ok": False, "action": "abort",
                "reason": "identity check failed"}
    if not isinstance(parsed.get("channel_id"), str) or not CHANNEL_ID_RE.match(parsed["channel_id"]):
        return {"ok": False, "action": "abort",
                "reason": "identity check failed"}

    # Parsed title must be a non-empty string
    title = parsed.get("title")
    if not isinstance(title, str) or not title.strip():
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
    if not isinstance(channel, str) or channel not in VALID_CHANNELS:
        raise ValueError("invalid channel")

    if not isinstance(channel_id, str) or not CHANNEL_ID_RE.match(channel_id):
        raise ValueError("invalid channel id")

    # Strict ISO-8601 parsing with timezone; reject far-future timestamps
    if not isinstance(now_iso, str):
        raise ValueError("invalid time")
    try:
        dt = datetime.datetime.fromisoformat(now_iso.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("invalid time") from None
    if dt.tzinfo is None:
        raise ValueError("invalid time: timezone required")
    now = datetime.datetime.now(datetime.timezone.utc)
    if dt > now + datetime.timedelta(days=1):
        raise ValueError("invalid time: too far in future")

    if not isinstance(title, str):
        raise ValueError("invalid title")
    title = _clean_text(title)
    if not title:
        raise ValueError("invalid title")
    if _contains_secret(title):
        raise ValueError("title contains secret material")

    # Normalize scopes; require all required scopes and forbid secrets
    if isinstance(granted_scopes, str):
        raw_scopes = granted_scopes.split()
    elif isinstance(granted_scopes, (list, tuple)):
        raw_scopes = []
        for item in granted_scopes:
            if not isinstance(item, str):
                raise ValueError("invalid scopes")
            raw_scopes.extend(item.split())
    else:
        raise ValueError("invalid scopes")

    scopes = sorted(set(s for s in raw_scopes if s))
    required_set = set(REQUIRED_SCOPES)
    if not required_set.issubset(set(scopes)):
        raise ValueError("missing required scopes")
    if set(scopes) - required_set:
        raise ValueError("extra scopes not allowed")
    if any(_contains_secret(s) for s in scopes):
        raise ValueError("scopes contain secret material")

    return {
        "channel": channel,
        "secret_name": f"YT_REFRESH_{channel.upper()}",
        "channel_id": channel_id,
        "title": title[:200],
        "scopes": scopes,
        "issued_at": dt.isoformat(),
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

        # Reject non-200 responses when status is available
        status = getattr(resp, "status", None)
        if status is not None and status != 200:
            return {"ok": False, "channel_id": None, "title": None,
                    "reason": "http error"}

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

## Nayi test file — pipeline/tests/test_yt_channel_identity_hardening_15dec.py

```python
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
```
