# MERCURY OFFICIAL-TRENDS HARDENING — 15 Dec 2026 (draft, apply nahi)

## Gap (probe se sabit, untouched, repeat nahi)
- `saved_links()` koi bhi scalar key copy karta tha: `api_key`, `javascript:` URL, NaN/Infinity, phone, nakli `error` sab aage jaate the (secret/PII nightly/LLM tak, JSON tootna). Ek item 1000 key x400 char = 400013 char output, koi cap nahi.
- `google_trends_in()` duplicate title do baar, bidi U+202E barkarar.
- `youtube_search()` channelId `../../etc`, publishedAt `2999-99-99`, description mein secret/phone, title mein bidi — sab verbatim.
- `_parse_duration("P999999999D")` absurd bada, `_parse_count("9"*5000)` ValueError crash (None nahi).
- `collect()` duplicate query har baar YouTube quota (100 unit) jalati, set order nondeterministic.

## Mercury rounds (low, max 65536, ek-ek call, kul 101902 token)
- R1 (42007): module zyadatar sahi; chook — saved_links numeric value par `len(int)` crash, test mein pytest invent (yahan nahi hai).
- R2 (11224): crash theek, unittest; chook — `youtube_search` hi gayab (scope regression), competitor test 6/8 error.
- R3 (48671): youtube_search saari hardening ke saath wapas, saare public naam maujood; test mock mein galat domain (`youtube.com` banam `googleapis.com`) — Muse test-splice se theek.

## Test (offline /tmp overlay, network-zero, asal pipeline untouched)
- Naya test 25/25 PASS + maujooda competitor-stats 8/8 PASS = kul 33/33.
- Probe: saved secret/phone/javascript/error drop, views=0 barkarar; google duplicate+bidi saaf 1 row; yt channel_id/published_at None, description redacted; absurd duration/count None, asal 0 barkarar; collect duplicate query 1 hi search call.

## Behaviour badlav (owner ko batana hai)
- saved_links sirf allowlisted field rakhega; secret/PII key-value, non-http(s) URL, NaN/Infinity drop; per-item key + total char cap.
- Duplicate trend/query dedupe; bidi/control saaf; invalid channel_id/published_at None; description secret/phone/email redacted.
- Absurd duration/count None (PT24H60M60S ab bhi 90060 jod kar aata hai — seema note).

## NOT VERIFIED
Live Google Trends/YouTube API, asal quota, asal saved_links.json ka shape. Apply par poori suite + laptop.

## Draft gin-ti
RealWorld WP4-8 (5) + real-photo (1) + framewala-variety (1) + ye = **8 unapplied draft**. 10 par ya repeat gap par ruk kar apply lane.

## Replacement: pipeline/official_trends.py
```python
# pipeline/official_trends.py
"""Trend/research — sirf official raasta, bot scroll/scrape BAN.

Audit ka sahi point: asli IG/YT account par browser bot chalana
shadowban/ban ka risk hai. Isliye:
- Google Trends RSS (bina key, official feed)
- YouTube Data API search.list (YT_API_KEY env ho toh; official)
- Rishabh ke khud save kiye viral reel link/notes (saved_links.json)

Safety choices:
- Network responses capped; YouTube queries capped at 500 chars (fail closed).
- Google Trends titles are stripped, blank ones skipped, long ones truncated,
  deduplicated, and bidi/control characters removed.
- saved_links: path must be str/os.PathLike; symlinks rejected; only allowlisted
  fields are kept; secret/PII-looking keys and values are dropped; only http/https
  URLs; finite numbers only; per-item key cap and total character cap enforced.
- YouTube: channel_id shape validated; published_at validated as sane ISO8601
  (not future beyond small skew); descriptions scrubbed for secrets/phone/email;
  bidi/control characters removed from text fields; duration/count capped.
"""
import datetime
import json
import math
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

GOOGLE_TRENDS_URL = "https://trends.google.com/trending/rss?geo=IN"
YOUTUBE_SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
TIMEOUT = 30
MAX_BODY = 1_000_000          # network response cap
MAX_GOOGLE_LIMIT = 100
MAX_YOUTUBE_LIMIT = 50
MAX_SAVED_FILE = 1_000_000    # local saved_links cap
MAX_QUERY_LEN = 500
MAX_TREND_TITLE_LEN = 300
MAX_SAVED_ITEMS = 100
MAX_SAVED_VALUE_LEN = 500
MAX_SAVED_KEYS_PER_ITEM = 20
MAX_SAVED_TOTAL_CHARS = 100_000
MAX_COUNT = 10**12            # 1 trillion
MAX_DURATION_SECONDS = 315_360_000  # 10 years
MAX_PUBLISHED_SKEW = datetime.timedelta(hours=24)

_SAVED_ALLOWED_KEYS = frozenset({
    'topic', 'title', 'url', 'note', 'channel', 'platform',
    'views', 'likes', 'comments', 'shares', 'saves', 'reach',
    'duration_seconds', 'published_at',
})

_CONTROL_CHARS_RE = re.compile(
    r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f'
    r'\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]'
)
_SECRET_KEY_RE = re.compile(
    r'(?i)(api[_-]?key|secret|token|password|passwd|auth|credential|'
    r'private[_-]?key|access[_-]?key|session[_-]?id|client[_-]?secret)'
)
_PHONE_RE = re.compile(
    r'\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b'
)
_EMAIL_RE = re.compile(
    r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b'
)
_API_KEY_VALUE_RE = re.compile(
    r'(?i)(\b(?:key|api[_-]?key|token|secret)\s*[:=]\s*)\S+'
)
_URL_RE = re.compile(r'https?://\S+', re.I)

_VIDEO_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
_CHANNEL_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")

SEARCH_QUOTA_COST = 100
VIDEOS_LIST_QUOTA_COST = 1
YOUTUBE_VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"


def _clean_text(text):
    """Remove control and bidi characters from a string."""
    if not isinstance(text, str):
        return text
    return _CONTROL_CHARS_RE.sub('', text)


def _scrub_secrets(text):
    """Redact API keys, phone numbers, and emails from a string."""
    if not isinstance(text, str):
        return text
    text = _API_KEY_VALUE_RE.sub(r'\1[REDACTED]', text)
    text = _PHONE_RE.sub('[REDACTED]', text)
    text = _EMAIL_RE.sub('[REDACTED]', text)
    return text


def _validated_limit(limit, max_limit, name):
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise ValueError(f"{name} limit must be positive int")
    if limit <= 0:
        raise ValueError(f"{name} limit must be positive int")
    return min(limit, max_limit)


def _sanitize_error(exc):
    msg = str(exc)
    # URL-style: key=... and key%3D...
    msg = re.sub(r'(?i)(\bkey=)[^&\s]*', r'\1[REDACTED]', msg)
    msg = re.sub(r'(?i)key%3D[^&\s]*', 'key%3D[REDACTED]', msg)
    # JSON style: "key": "..."
    msg = re.sub(r'(?i)("key"\s*:\s*")[^"]*(")', r'\1[REDACTED]\2', msg)
    # Plain key: ...
    msg = re.sub(r'(?i)(\bkey\s*:\s*)[^\s,}]+', r'\1[REDACTED]', msg)
    # Direct literal value from env (if present)
    key = os.environ.get("YT_API_KEY", "")
    if key and key.strip():
        msg = msg.replace(key, "[REDACTED]")
    return msg


def _request(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            data = b''
            while True:
                chunk = r.read(65536)
                if not chunk:
                    break
                data += chunk
                if len(data) > MAX_BODY:
                    raise RuntimeError("response too large")
            return data
    except Exception as exc:
        # Do not chain original exception (may contain URL with key).
        raise RuntimeError(_sanitize_error(exc)) from None


def google_trends_in(limit=15):
    limit = _validated_limit(limit, MAX_GOOGLE_LIMIT, "google_trends_in")
    data = _request(GOOGLE_TRENDS_URL, {"User-Agent": "ChannelManager/1.0"})
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise RuntimeError(_sanitize_error(exc)) from None
    out = []
    seen_titles = set()
    for item in root.iter("item"):
        title = item.findtext("title")
        if title:
            title = _clean_text(title).strip()
            if not title:
                continue
            key = title.lower()
            if key in seen_titles:
                continue
            seen_titles.add(key)
            if len(title) > MAX_TREND_TITLE_LEN:
                title = title[:MAX_TREND_TITLE_LEN]
            out.append({"source": "google-trends-rss", "topic": title})
            if len(out) >= limit:
                break
    return out


def quota_estimate(num_queries, with_stats=True):
    """Pure estimate; NOT VERIFIED against live quota. 0 valid."""
    if isinstance(num_queries, bool) or not isinstance(num_queries, int) or num_queries < 0:
        raise ValueError("num_queries must be non-negative int")
    if not isinstance(with_stats, bool):
        raise ValueError("with_stats must be bool")
    return {"search_calls": num_queries,
            "videos_list_calls": num_queries if with_stats else 0,
            "units": num_queries * SEARCH_QUOTA_COST + (num_queries * VIDEOS_LIST_QUOTA_COST if with_stats else 0),
            "note": "Estimate only; NOT VERIFIED against live quota."}


def _parse_count(value):
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, str):
        if not value.isdigit():
            return None
        try:
            n = int(value)
        except ValueError:
            return None
        if n > MAX_COUNT:
            return None
        return n
    if isinstance(value, int) and value >= 0:
        return value if value <= MAX_COUNT else None
    return None


def _parse_duration(duration):
    """ISO8601 P#DT#H#M#S / PT#H#M#S -> seconds; khaali/garbage None."""
    if not isinstance(duration, str):
        return None
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", duration)
    if not m or all(g is None for g in m.groups()):
        return None
    d, h, mi, s = (int(g or 0) for g in m.groups())
    total = d * 86400 + h * 3600 + mi * 60 + s
    if total > MAX_DURATION_SECONDS:
        return None
    return total


def _parse_published_at(value):
    """Validate ISO8601 timestamp; return original string if sane, else None."""
    if not isinstance(value, str):
        return None
    v = value.strip()
    if not v:
        return None
    norm = v[:-1] + '+00:00' if v.endswith('Z') else v
    try:
        dt = datetime.datetime.fromisoformat(norm)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    now = datetime.datetime.now(datetime.timezone.utc)
    if dt > now + MAX_PUBLISHED_SKEW:
        return None
    return value


def _is_secret_key(key):
    return bool(_SECRET_KEY_RE.search(key))


def _looks_like_secret(value):
    """True if the string value itself is a secret/PII."""
    if _SECRET_KEY_RE.search(value):
        return True
    if _API_KEY_VALUE_RE.search(value):
        return True
    if _PHONE_RE.fullmatch(value.strip()):
        return True
    if _EMAIL_RE.fullmatch(value.strip()):
        return True
    return False


def _sanitize_saved_value(key, value):
    """Sanitize a single value from saved_links. Returns None to drop."""
    if isinstance(value, str):
        value = _clean_text(value).strip()
        if _looks_like_secret(value):
            return None
        value = _scrub_secrets(value)
        if not value:
            return None
        if len(value) > MAX_SAVED_VALUE_LEN:
            value = value[:MAX_SAVED_VALUE_LEN]
        return value
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float):
            if not math.isfinite(value) or value != int(value):
                return None
            value = int(value)
        if value < 0:
            return None
        if value > MAX_COUNT:
            return None
        return value
    return None


def youtube_search(query, limit=10, *, with_stats=True):
    if not isinstance(query, str) or not query.strip():
        raise ValueError("youtube_search query must be a non-empty string")
    if len(query) > MAX_QUERY_LEN:
        raise ValueError(f"youtube_search query too long (max {MAX_QUERY_LEN})")
    if not isinstance(with_stats, bool):
        raise ValueError("with_stats must be bool")
    limit = _validated_limit(limit, MAX_YOUTUBE_LIMIT, "youtube_search")
    key = os.environ.get("YT_API_KEY")
    if not key or not key.strip():
        return [{"source": "youtube-data-api", "error": "YT_API_KEY env mein nahi — skip"}]
    q = urllib.parse.urlencode({"part": "snippet", "type": "video", "q": query,
        "maxResults": limit, "regionCode": "IN", "relevanceLanguage": "hi", "key": key})
    data = _request(f"{YOUTUBE_SEARCH_URL}?{q}")
    try:
        d = json.loads(data)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise RuntimeError(_sanitize_error(exc)) from None
    if not isinstance(d, dict):
        raise RuntimeError("youtube_search response not object")
    items = d.get("items", [])
    if not isinstance(items, list):
        raise RuntimeError("youtube_search items not list")
    out, seen = [], set()
    for i in items:
        if not isinstance(i, dict):
            raise RuntimeError("youtube_search item not dict")
        snip = i.get("snippet")
        if not isinstance(snip, dict):
            raise RuntimeError("youtube_search snippet missing")
        title, chan = snip.get("title"), snip.get("channelTitle")
        if not isinstance(title, str) or not isinstance(chan, str):
            raise RuntimeError("youtube_search title/channelTitle not string")
        title = _clean_text(title).strip()
        chan = _clean_text(chan).strip()
        vid = (i.get("id") or {}).get("videoId") if isinstance(i.get("id"), dict) else None
        vid = vid if isinstance(vid, str) and _VIDEO_ID_RE.fullmatch(vid) else None
        if vid is not None:
            if vid in seen:
                continue
            seen.add(vid)
        cid = snip.get("channelId")
        if isinstance(cid, str) and _CHANNEL_ID_RE.fullmatch(cid.strip()):
            cid = cid.strip()
        else:
            cid = None
        pub = _parse_published_at(snip.get("publishedAt"))
        desc = snip.get("description")
        if isinstance(desc, str):
            desc = _scrub_secrets(desc)
            desc = _clean_text(desc).strip()
            desc = desc[:500] if desc else None
        else:
            desc = None
        out.append({"source": "youtube-data-api", "topic": title, "title": title,
            "channel": chan,
            "channel_id": cid,
            "video_id": vid,
            "published_at": pub,
            "description": desc,
            "views": None, "likes": None, "comments": None,
            "duration_seconds": None, "stats_error": None})
    ids = [r["video_id"] for r in out if r["video_id"]][:50]
    if with_stats and ids:
        try:
            sq = urllib.parse.urlencode({"part": "statistics,contentDetails",
                "id": ",".join(ids), "key": key})
            sd = json.loads(_request(f"{YOUTUBE_VIDEOS_URL}?{sq}"))
            if not isinstance(sd, dict) or not isinstance(sd.get("items"), list):
                raise RuntimeError("videos.list response bad shape")
            smap = {it["id"]: it for it in sd["items"]
                    if isinstance(it, dict) and isinstance(it.get("id"), str)}
            for r in out:
                it = smap.get(r["video_id"] or "")
                if it is None:
                    continue
                st = it.get("statistics") if isinstance(it.get("statistics"), dict) else {}
                cd = it.get("contentDetails") if isinstance(it.get("contentDetails"), dict) else {}
                r["views"] = _parse_count(st.get("viewCount"))
                r["likes"] = _parse_count(st.get("likeCount"))
                r["comments"] = _parse_count(st.get("commentCount"))
                r["duration_seconds"] = _parse_duration(cd.get("duration"))
        except Exception as exc:
            err = _sanitize_error(exc)[:300]
            for r in out:
                if r["video_id"]:
                    r["stats_error"] = err
    return out


def saved_links(path="saved_links.json"):
    # Path must be str or os.PathLike, otherwise fail closed.
    if not isinstance(path, (str, os.PathLike)):
        return []
    # Do not follow symlinks (fail closed).
    if os.path.islink(path):
        return []
    if not os.path.isfile(path):
        return []
    try:
        if os.path.getsize(path) > MAX_SAVED_FILE:
            return []
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    out = []
    total_chars = 0
    for x in data:
        if not isinstance(x, dict):
            continue
        item = {"source": "rishabh-saved"}
        item_chars = 0
        key_count = 0
        overflow = False
        for k, v in x.items():
            if not isinstance(k, str):
                continue
            if k not in _SAVED_ALLOWED_KEYS:
                continue
            if _is_secret_key(k):
                continue
            if key_count >= MAX_SAVED_KEYS_PER_ITEM:
                break
            if k == "url":
                if not isinstance(v, str):
                    continue
                v = _clean_text(v).strip()
                if not _URL_RE.fullmatch(v):
                    continue
                if len(v) > MAX_SAVED_VALUE_LEN:
                    v = v[:MAX_SAVED_VALUE_LEN]
                sv = v
            elif k == "published_at":
                sv = _parse_published_at(v)
                if sv is None:
                    continue
            elif k == "duration_seconds":
                sv = _sanitize_saved_value(k, v)
                if sv is None or sv > MAX_DURATION_SECONDS:
                    continue
            else:
                # Remaining string fields: topic, title, note, channel, platform
                sv = _sanitize_saved_value(k, v)
                if sv is None:
                    continue
            # Character accounting works for both str and int.
            sv_len = len(str(sv))
            if total_chars + item_chars + sv_len > MAX_SAVED_TOTAL_CHARS:
                overflow = True
                break
            item[k] = sv
            item_chars += sv_len
            key_count += 1
        if overflow:
            break
        out.append(item)
        total_chars += item_chars
        if len(out) >= MAX_SAVED_ITEMS:
            break
    return out


def _normalize_query(q):
    return re.sub(r'\s+', ' ', q.strip()).lower()


def collect(queries=("hindi shayari reel", "cafe qr ordering", "wedding editing reel")):
    out = []
    try:
        out += google_trends_in()
    except Exception as e:
        out.append({"source": "google-trends-rss", "error": _sanitize_error(e)})

    # Validate query container.
    if queries is None:
        qlist = []
    elif isinstance(queries, str):
        qlist = [queries]
    elif isinstance(queries, (list, tuple, set)):
        # Cap number of processed queries.
        if isinstance(queries, set):
            qlist = sorted(queries, key=lambda q: _normalize_query(q) if isinstance(q, str) else repr(q))
        else:
            qlist = list(queries)
        qlist = qlist[:10]
        # Dedupe case/space-insensitively preserving order.
        seen_q = set()
        deduped = []
        for q in qlist:
            if isinstance(q, str):
                nq = _normalize_query(q)
                if nq in seen_q:
                    continue
                seen_q.add(nq)
            deduped.append(q)
        qlist = deduped
    else:
        # dict or anything else -> error entry, do not iterate.
        out.append({"source": "youtube-data-api",
                    "error": "queries must be str or list/tuple/set"})
        qlist = []

    for q in qlist:
        if not isinstance(q, str) or not q.strip():
            out.append({"source": "youtube-data-api",
                        "error": "query not a non-empty string"})
            continue
        try:
            out += youtube_search(q)
        except Exception as e:
            out.append({"source": "youtube-data-api", "error": _sanitize_error(e)})

    try:
        out += saved_links()
    except Exception as e:
        out.append({"source": "rishabh-saved", "error": _sanitize_error(e)})
    return out


if __name__ == "__main__":
    print(json.dumps(collect(), ensure_ascii=False, indent=2))
```

## Naya test: pipeline/tests/test_official_trends_hardening_15dec.py
```python
import sys
sys.path.insert(0, 'pipeline')
import official_trends
import unittest
from unittest.mock import patch
import json
import datetime
import os
import tempfile


class TestYouTubeSearch(unittest.TestCase):
    def setUp(self):
        self.old_key = os.environ.get("YT_API_KEY")
        os.environ["YT_API_KEY"] = "test_api_key"

    def tearDown(self):
        if self.old_key is None:
            os.environ.pop("YT_API_KEY", None)
        else:
            os.environ["YT_API_KEY"] = self.old_key

    def _video_item(self, video_id, title="Test", channel="Chan", channel_id="UC123",
                    published_at="2024-01-01T00:00:00Z", description=""):
        return {
            "id": {"videoId": video_id},
            "snippet": {
                "title": title,
                "channelTitle": channel,
                "channelId": channel_id,
                "publishedAt": published_at,
                "description": description
            }
        }

    def test_blank_query_raises(self):
        with self.assertRaises(ValueError):
            official_trends.youtube_search("")
        with self.assertRaises(ValueError):
            official_trends.youtube_search("   ")

    def test_long_query_raises(self):
        with self.assertRaises(ValueError):
            official_trends.youtube_search("x" * 501)

    def test_invalid_limit_raises(self):
        with self.assertRaises(ValueError):
            official_trends.youtube_search("test", limit=0)
        with self.assertRaises(ValueError):
            official_trends.youtube_search("test", limit=True)
        with self.assertRaises(ValueError):
            official_trends.youtube_search("test", limit=10.5)

    def test_missing_api_key_no_network(self):
        os.environ.pop("YT_API_KEY", None)
        with patch.object(official_trends, '_request') as mock_req:
            result = official_trends.youtube_search("test")
            mock_req.assert_not_called()
        self.assertEqual(len(result), 1)
        self.assertIn("error", result[0])
        self.assertEqual(result[0]["source"], "youtube-data-api")

    def test_basic_search_with_stats(self):
        search_items = [self._video_item("abc123")]
        videos_items = [{
            "id": "abc123",
            "statistics": {"viewCount": "100", "likeCount": "10", "commentCount": "5"},
            "contentDetails": {"duration": "PT1M30S"}
        }]

        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": search_items}).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": videos_items}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            result = official_trends.youtube_search("test")

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["video_id"], "abc123")
        self.assertEqual(result[0]["title"], "Test")
        self.assertEqual(result[0]["channel"], "Chan")
        self.assertEqual(result[0]["channel_id"], "UC123")
        self.assertEqual(result[0]["views"], 100)
        self.assertEqual(result[0]["likes"], 10)
        self.assertEqual(result[0]["comments"], 5)
        self.assertEqual(result[0]["duration_seconds"], 90)
        self.assertIsNone(result[0]["stats_error"])

    def test_dedupe_video_id(self):
        search_items = [
            self._video_item("same_id", title="First"),
            self._video_item("same_id", title="Second")
        ]

        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": search_items}).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": []}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            result = official_trends.youtube_search("test")

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["title"], "First")

    def test_invalid_channel_id_none(self):
        search_items = [self._video_item("abc123", channel_id="not valid!")]

        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": search_items}).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": []}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            result = official_trends.youtube_search("test")

        self.assertIsNone(result[0]["channel_id"])

    def test_invalid_published_at_none(self):
        search_items = [self._video_item("abc123", published_at="not-a-date")]

        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": search_items}).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": []}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            result = official_trends.youtube_search("test")

        self.assertIsNone(result[0]["published_at"])

    def test_future_published_at_none(self):
        future = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=30)).isoformat()
        search_items = [self._video_item("abc123", published_at=future)]

        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": search_items}).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": []}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            result = official_trends.youtube_search("test")

        self.assertIsNone(result[0]["published_at"])

    def test_description_scrubbed(self):
        search_items = [self._video_item("abc123", description="Contact me@example.com or 555-123-4567")]

        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": search_items}).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": []}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            result = official_trends.youtube_search("test")

        self.assertNotIn("me@example.com", result[0]["description"])
        self.assertNotIn("555-123-4567", result[0]["description"])
        self.assertIn("[REDACTED]", result[0]["description"])

    def test_bidi_cleaned_from_title_channel(self):
        search_items = [self._video_item("abc123", title="Test\u200bVideo", channel="Chan\u202a")]

        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": search_items}).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": []}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            result = official_trends.youtube_search("test")

        self.assertEqual(result[0]["title"], "TestVideo")
        self.assertEqual(result[0]["channel"], "Chan")

    def test_stats_missing_none(self):
        search_items = [self._video_item("abc123")]
        videos_items = [{
            "id": "abc123",
            "statistics": {},
            "contentDetails": {}
        }]

        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": search_items}).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": videos_items}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            result = official_trends.youtube_search("test")

        self.assertIsNone(result[0]["views"])
        self.assertIsNone(result[0]["likes"])
        self.assertIsNone(result[0]["comments"])
        self.assertIsNone(result[0]["duration_seconds"])

    def test_stats_zero_kept(self):
        search_items = [self._video_item("abc123")]
        videos_items = [{
            "id": "abc123",
            "statistics": {"viewCount": "0", "likeCount": "0", "commentCount": "0"},
            "contentDetails": {"duration": "PT0S"}
        }]

        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": search_items}).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": videos_items}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            result = official_trends.youtube_search("test")

        self.assertEqual(result[0]["views"], 0)
        self.assertEqual(result[0]["likes"], 0)
        self.assertEqual(result[0]["comments"], 0)
        self.assertEqual(result[0]["duration_seconds"], 0)

    def test_stats_failure_keeps_rows(self):
        search_items = [self._video_item("abc123")]

        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": search_items}).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                raise RuntimeError("network error")
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            result = official_trends.youtube_search("test")

        self.assertEqual(len(result), 1)
        self.assertIsNotNone(result[0]["stats_error"])
        self.assertIsNone(result[0]["views"])
        self.assertEqual(result[0]["video_id"], "abc123")

    def test_malformed_item_raises(self):
        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": [{"not": "a dict item"}]}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            with self.assertRaises(RuntimeError):
                official_trends.youtube_search("test")

    def test_malformed_json_raises(self):
        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return b'not json'
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            with self.assertRaises(RuntimeError):
                official_trends.youtube_search("test")

    def test_missing_snippet_raises(self):
        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": [{"id": {"videoId": "x"}}]}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            with self.assertRaises(RuntimeError):
                official_trends.youtube_search("test")


class TestSavedLinks(unittest.TestCase):
    def test_drops_bad_url_keeps_item(self):
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump([{"url": "javascript:alert(1)", "title": "Good title"}], f)
            path = f.name
        try:
            result = official_trends.saved_links(path)
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0]["title"], "Good title")
            self.assertNotIn("url", result[0])
        finally:
            os.unlink(path)

    def test_drops_bad_published_at_keeps_item(self):
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump([{"published_at": "not-a-date", "title": "Good title"}], f)
            path = f.name
        try:
            result = official_trends.saved_links(path)
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0]["title"], "Good title")
            self.assertNotIn("published_at", result[0])
        finally:
            os.unlink(path)

    def test_keeps_valid_url_and_published_at(self):
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump([{
                "url": "https://example.com/video",
                "published_at": "2024-01-01T00:00:00Z",
                "title": "Good"
            }], f)
            path = f.name
        try:
            result = official_trends.saved_links(path)
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0]["url"], "https://example.com/video")
            self.assertEqual(result[0]["published_at"], "2024-01-01T00:00:00Z")
        finally:
            os.unlink(path)


class TestGoogleTrends(unittest.TestCase):
    def test_blank_and_duplicate_skipped(self):
        rss = b'''<?xml version="1.0" encoding="UTF-8"?>
        <rss><channel>
            <item><title>   </title></item>
            <item><title>Same</title></item>
            <item><title>Same</title></item>
        </channel></rss>'''
        with patch.object(official_trends, '_request', return_value=rss):
            result = official_trends.google_trends_in(limit=10)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["topic"], "Same")

    def test_blank_only_returns_empty(self):
        rss = b'''<?xml version="1.0" encoding="UTF-8"?>
        <rss><channel>
            <item><title>   </title></item>
            <item><title></title></item>
        </channel></rss>'''
        with patch.object(official_trends, '_request', return_value=rss):
            result = official_trends.google_trends_in(limit=10)
        self.assertEqual(result, [])


class TestCollect(unittest.TestCase):
    def setUp(self):
        self.old_key = os.environ.get("YT_API_KEY")
        os.environ["YT_API_KEY"] = "test_api_key"

    def tearDown(self):
        if self.old_key is None:
            os.environ.pop("YT_API_KEY", None)
        else:
            os.environ["YT_API_KEY"] = self.old_key

    def test_collect_mocks_both_endpoints(self):
        trends_rss = b'<?xml version="1.0" encoding="UTF-8"?><rss><channel><item><title>Trend</title></item></channel></rss>'
        search_response = {
            "items": [
                {
                    "id": {"videoId": "vid123"},
                    "snippet": {
                        "title": "Test Video",
                        "channelTitle": "Test Channel",
                        "channelId": "UC123",
                        "publishedAt": "2024-01-01T00:00:00Z",
                        "description": ""
                    }
                }
            ]
        }
        videos_response = {"items": []}

        def fake_request(url, headers=None):
            if 'trends.google.com' in url:
                return trends_rss
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps(search_response).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps(videos_response).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request), \
             patch.object(official_trends, 'saved_links', return_value=[]):
            result = official_trends.collect(queries=["test query"])

        sources = [r["source"] for r in result]
        self.assertIn("google-trends-rss", sources)
        self.assertIn("youtube-data-api", sources)

    def test_collect_google_blank_duplicate(self):
        trends_rss = b'''<?xml version="1.0" encoding="UTF-8"?>
        <rss><channel>
            <item><title>   </title></item>
            <item><title>Same</title></item>
            <item><title>Same</title></item>
        </channel></rss>'''
        search_response = {"items": []}

        def fake_request(url, headers=None):
            if 'trends.google.com' in url:
                return trends_rss
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps(search_response).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": []}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request), \
             patch.object(official_trends, 'saved_links', return_value=[]):
            result = official_trends.collect(queries=["test"])

        trends = [r for r in result if r["source"] == "google-trends-rss"]
        self.assertEqual(len(trends), 1)
        self.assertEqual(trends[0]["topic"], "Same")

    def test_collect_blank_query_error_row(self):
        trends_rss = b'<?xml version="1.0" encoding="UTF-8"?><rss><channel></channel></rss>'
        search_response = {"items": []}

        def fake_request(url, headers=None):
            if 'trends.google.com' in url:
                return trends_rss
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps(search_response).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": []}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request), \
             patch.object(official_trends, 'saved_links', return_value=[]):
            result = official_trends.collect(queries=[""])

        errors = [r for r in result if "error" in r]
        self.assertTrue(any(r["source"] == "youtube-data-api" for r in errors))


if __name__ == "__main__":
    unittest.main()
```
