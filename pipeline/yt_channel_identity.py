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
