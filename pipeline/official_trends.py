# pipeline/official_trends.py
"""Trend/research — sirf official raasta, bot scroll/scrape BAN.

Audit ka sahi point: asli IG/YT account par browser bot chalana
shadowban/ban ka risk hai. Isliye:
- Google Trends RSS (bina key, official feed)
- YouTube Data API search.list (YOUTUBE_API_KEY env ho toh, purana
  YT_API_KEY fallback; official)
- Competitor watchlist: playlistItems.list (1 unit) uploads playlist se,
  search.list (100 unit) ki jagah jahan channel pata ho
- Trends cache (17 Dec, quota barbaadi band): collect() Google Trends +
  YouTube search (100+1 unit/query) result TTL (default 20 ghante)
  cache karta hai — aaj ka data ho toh same-day rerun par dobara
  search NAHI. Cache caller state dict mein de (JSON-safe,
  persistable) ya TRENDS_CACHE_FILE env se file cache; dono na hon
  toh cache band (purana bartaav) — process cache jaan-boojh kar
  nahi, collect ek run mein ek baar chalta hai aur cross-run
  bachat state/file persistence se hi aayegi. Fresh fetch fail ho
  aur purana cache ho toh purana data
  wajah-wale marker ke saath wapas (chup-chaap khaali nahi).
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
import copy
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
PLAYLIST_ITEMS_QUOTA_COST = 1
YOUTUBE_VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"
YOUTUBE_PLAYLIST_ITEMS_URL = "https://www.googleapis.com/youtube/v3/playlistItems"
MAX_WATCHLIST_CHANNELS = 30
_PLAYLIST_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")

# Trends cache: search.list 100 unit/query hai, nightly same-day rerun
# par wahi query dobara jalana barbaadi hai. TTL 20 ghante: same-day
# rerun cache se, agli raat ka nightly (~24 ghante baad) fresh.
TRENDS_CACHE_TTL_SECONDS = 20 * 3600
_MAX_TRENDS_CACHE_FILE = 2_000_000


def _cache_ttl(ttl_seconds):
    if ttl_seconds is None:
        raw = os.environ.get("TRENDS_CACHE_TTL_SECONDS", "")
        try:
            ttl_seconds = int(str(raw).strip())
        except (TypeError, ValueError):
            ttl_seconds = TRENDS_CACHE_TTL_SECONDS
    if isinstance(ttl_seconds, bool) \
            or not isinstance(ttl_seconds, (int, float)):
        return TRENDS_CACHE_TTL_SECONDS
    return max(0, min(int(ttl_seconds), 7 * 24 * 3600))


def _cache_now(now):
    if isinstance(now, datetime.datetime):
        return now if now.tzinfo else now.replace(
            tzinfo=datetime.timezone.utc)
    return datetime.datetime.now(datetime.timezone.utc)


def _cache_entry_rows(entry):
    if isinstance(entry, dict) and isinstance(entry.get("rows"), list):
        rows = [r for r in entry["rows"] if isinstance(r, dict)]
        if rows and any(not r.get("error") for r in rows):
            return rows
    return None


def _cache_entry_fresh(entry, now, ttl):
    if ttl <= 0 or _cache_entry_rows(entry) is None:
        return False
    try:
        fetched = datetime.datetime.fromisoformat(
            str(entry.get("fetched_at", "")).replace("Z", "+00:00"))
    except ValueError:
        return False
    if fetched.tzinfo is None:
        fetched = fetched.replace(tzinfo=datetime.timezone.utc)
    age = (now - fetched).total_seconds()
    return 0 <= age < ttl


def _stale_marker(source, entry, wajah):
    return {"source": source, "status": "stale_cache_fallback",
            "cache_fetched_at": entry.get("fetched_at"),
            "error": ("fresh fetch fail (%s) — purana cache diya "
                      "gaya" % _sanitize_error(wajah))[:300]}


def _cached_fetch(cache, key, source, fetch, now, ttl):
    """TTL ke andar cache, warna fresh fetch. Fresh fail/error-only
    par purana cache wajah-marker ke saath; purana na ho toh asal
    error waisa ka waisa (nakli data kabhi nahi). Empty-but-ok
    result cache nahi hota aur stale se mask bhi nahi hota."""
    entry = cache.get(key) if isinstance(cache, dict) else None
    stale_rows = _cache_entry_rows(entry)
    if stale_rows is not None and _cache_entry_fresh(entry, now, ttl):
        return copy.deepcopy(stale_rows)
    try:
        rows = fetch()
    except Exception as exc:  # noqa: BLE001
        if stale_rows is not None:
            return copy.deepcopy(stale_rows) + [
                _stale_marker(source, entry, exc)]
        raise
    if not isinstance(rows, list):
        rows = []
    if rows and any(isinstance(r, dict) and not r.get("error")
                    for r in rows):
        if isinstance(cache, dict):
            cache[key] = {
                "fetched_at": now.isoformat(timespec="seconds"),
                "rows": copy.deepcopy(rows)}
        return rows
    if stale_rows is not None and rows and all(
            isinstance(r, dict) and r.get("error") for r in rows):
        wajah = rows[0].get("error") or "fresh data nahi mila"
        return copy.deepcopy(stale_rows) + [
            _stale_marker(source, entry, wajah)]
    return rows


def _load_cache_file(path):
    try:
        if os.path.islink(path) or not os.path.isfile(path):
            return {}
        if os.path.getsize(path) > _MAX_TRENDS_CACHE_FILE:
            return {}
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_cache_file(path, cache):
    try:
        tmp = "%s.tmp" % path
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False)
        os.replace(tmp, path)
    except (OSError, TypeError, ValueError):
        pass  # cache save fail = agla run fresh fetch, crash nahi  # C49:BEST-EFFORT-WRITE


def _youtube_api_key():
    """Asal secret naam YOUTUBE_API_KEY hai; purana YT_API_KEY fallback
    barkarar (dono set hon toh YOUTUBE_API_KEY jeetega). Khaali/space
    wali value unset maani jayegi. Value kabhi log nahi hoti."""
    for name in ("YOUTUBE_API_KEY", "YT_API_KEY"):
        v = os.environ.get(name)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def _clean_text(text):
    """Remove control and bidi characters from a string."""
    if not isinstance(text, str):
        return text
    return _CONTROL_CHARS_RE.sub('', text)


_KEY_SHAPE_RE = re.compile(
    r'(?:sk-[A-Za-z0-9_-]{8,}|AIza[A-Za-z0-9_-]{8,}|ghp_[A-Za-z0-9]{8,}'
    r'|gsk_[A-Za-z0-9]{8,}|nvapi-[A-Za-z0-9_-]{8,}'
    r'|\d{8,10}:[A-Za-z0-9_-]{35})')
_BEARER_RE = re.compile(r'(?i)\bBearer\s+\S+')


def _scrub_secrets(text):
    """Redact API keys, phone numbers, and emails from a string."""
    if not isinstance(text, str):
        return text
    text = _API_KEY_VALUE_RE.sub(r'\1[REDACTED]', text)
    text = _BEARER_RE.sub('Bearer [REDACTED]', text)
    text = _KEY_SHAPE_RE.sub('[REDACTED]', text)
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
    # Direct literal values from env (primary + purana fallback, dono
    # redact; lambi value pehle taaki substring wala aadha na bache)
    vals = []
    for name in ("YOUTUBE_API_KEY", "YT_API_KEY"):
        v = os.environ.get(name, "")
        if isinstance(v, str) and v.strip():
            vals += [v, v.strip()]
    for v in sorted(set(vals), key=len, reverse=True):
        msg = msg.replace(v, "[REDACTED]")
    return msg


def _request(url, headers=None):
    """Ek bounded retry sirf network jhatke / HTTP 503 par.
    429 (quota/rate) par retry quota aur jalayega — nahi hota.
    4xx par bhi nahi."""
    import time as _time
    import urllib.error as _uerr
    last_exc = None
    for attempt in range(2):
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
        except _uerr.HTTPError as exc:
            last_exc = exc
            if exc.code == 503 and attempt == 0:
                _time.sleep(1)
                continue
            break
        except (_uerr.URLError, TimeoutError, ConnectionError) as exc:
            last_exc = exc
            if attempt == 0:
                _time.sleep(1)
                continue
            break
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            break
    # Do not chain original exception (may contain URL with key).
    raise RuntimeError(_sanitize_error(last_exc)) from None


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


def quota_estimate(num_queries, with_stats=True, competitor_channels=0):
    """Pure estimate; NOT VERIFIED against live quota. 0 valid.
    competitor_channels: playlistItems.list route (1 unit/channel,
    stats ho toh videos.list 1 unit aur) — search.list se 100x sasta."""
    if isinstance(num_queries, bool) or not isinstance(num_queries, int) or num_queries < 0:
        raise ValueError("num_queries must be non-negative int")
    if isinstance(competitor_channels, bool) \
            or not isinstance(competitor_channels, int) \
            or competitor_channels < 0:
        raise ValueError("competitor_channels must be non-negative int")
    if not isinstance(with_stats, bool):
        raise ValueError("with_stats must be bool")
    stats_calls = (num_queries + competitor_channels) if with_stats else 0
    return {"search_calls": num_queries,
            "playlist_items_calls": competitor_channels,
            "videos_list_calls": stats_calls,
            "units": num_queries * SEARCH_QUOTA_COST
                     + competitor_channels * PLAYLIST_ITEMS_QUOTA_COST
                     + stats_calls * VIDEOS_LIST_QUOTA_COST,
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
    # Hazaaron digit wala hissa int() digit-limit par crash karega;
    # leading-zero hata kar bhi 9 digit se bada = cap se upar pakka.
    if any(g and len(g.lstrip("0")) > 9 for g in m.groups()):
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
    key = _youtube_api_key()
    if not key:
        return [{"source": "youtube-data-api",
                 "error": "YOUTUBE_API_KEY/YT_API_KEY env mein nahi — skip"}]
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
    if with_stats:
        _enrich_stats(out, key)
    return out


def _enrich_stats(out, key):
    """videos.list (1 unit) se views/likes/comments/duration bharo.
    Fail ho toh rows barkarar, stats_error mein wajah (key redact)."""
    ids = [r["video_id"] for r in out if r.get("video_id")][:50]
    if not ids:
        return out
    try:
        sq = urllib.parse.urlencode({"part": "statistics,contentDetails",
            "id": ",".join(ids), "key": key})
        sd = json.loads(_request(f"{YOUTUBE_VIDEOS_URL}?{sq}"))
        if not isinstance(sd, dict) or not isinstance(sd.get("items"), list):
            raise RuntimeError("videos.list response bad shape")
        smap = {it["id"]: it for it in sd["items"]
                if isinstance(it, dict) and isinstance(it.get("id"), str)}
        for r in out:
            it = smap.get(r.get("video_id") or "")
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
            if r.get("video_id"):
                r["stats_error"] = err
    return out


def uploads_playlist_id(channel_id):
    """UC... channel -> UU... uploads playlist (channels.list ki bhi
    zaroorat nahi, 0 unit). Galat shape = None (fail-closed)."""
    if not isinstance(channel_id, str):
        return None
    cid = channel_id.strip()
    if not cid.startswith("UC") or not _CHANNEL_ID_RE.fullmatch(cid):
        return None
    return "UU" + cid[2:]


def youtube_playlist_items(playlist_id, limit=10, *, with_stats=False):
    """playlistItems.list — 1 quota unit (search.list ke 100 ke badle).
    Row shape youtube_search jaisa hi, taaki research loop dono ko
    ek jaise padhe. Deleted/private video skip."""
    if not isinstance(playlist_id, str) \
            or not _PLAYLIST_ID_RE.fullmatch(playlist_id.strip()):
        raise ValueError("youtube_playlist_items playlist_id galat hai")
    if not isinstance(with_stats, bool):
        raise ValueError("with_stats must be bool")
    limit = _validated_limit(limit, MAX_YOUTUBE_LIMIT,
                             "youtube_playlist_items")
    key = _youtube_api_key()
    if not key:
        return [{"source": "youtube-playlist-items",
                 "error": "YOUTUBE_API_KEY/YT_API_KEY env mein nahi — skip"}]
    q = urllib.parse.urlencode({
        "part": "snippet,contentDetails",
        "playlistId": playlist_id.strip(), "maxResults": limit, "key": key})
    data = _request(f"{YOUTUBE_PLAYLIST_ITEMS_URL}?{q}")
    try:
        d = json.loads(data)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise RuntimeError(_sanitize_error(exc)) from None
    if not isinstance(d, dict) or not isinstance(d.get("items"), list):
        raise RuntimeError("youtube_playlist_items response bad shape")
    out, seen = [], set()
    for i in d["items"]:
        if not isinstance(i, dict):
            continue
        snip = i.get("snippet") if isinstance(i.get("snippet"), dict) else {}
        cd = i.get("contentDetails") \
            if isinstance(i.get("contentDetails"), dict) else {}
        title = snip.get("title")
        if not isinstance(title, str):
            continue
        title = _clean_text(title).strip()
        if not title or title in ("Deleted video", "Private video"):
            continue
        rid = snip.get("resourceId") \
            if isinstance(snip.get("resourceId"), dict) else {}
        vid = cd.get("videoId") or rid.get("videoId")
        vid = vid if isinstance(vid, str) and _VIDEO_ID_RE.fullmatch(vid) \
            else None
        if vid is None or vid in seen:
            continue
        seen.add(vid)
        chan = snip.get("videoOwnerChannelTitle") \
            or snip.get("channelTitle") or ""
        chan = _clean_text(chan).strip() if isinstance(chan, str) else ""
        cid = snip.get("videoOwnerChannelId") or snip.get("channelId")
        cid = cid.strip() if isinstance(cid, str) \
            and _CHANNEL_ID_RE.fullmatch(cid.strip()) else None
        # snippet.publishedAt = playlist mein judne ka samay;
        # asal video tareekh contentDetails.videoPublishedAt hai.
        pub = _parse_published_at(cd.get("videoPublishedAt")) \
            or _parse_published_at(snip.get("publishedAt"))
        desc = snip.get("description")
        if isinstance(desc, str):
            desc = _clean_text(_scrub_secrets(desc)).strip()
            desc = desc[:500] if desc else None
        else:
            desc = None
        out.append({"source": "youtube-playlist-items", "topic": title,
            "title": title, "channel": chan, "channel_id": cid,
            "video_id": vid, "published_at": pub, "description": desc,
            "views": None, "likes": None, "comments": None,
            "duration_seconds": None, "stats_error": None,
            "quota_cost": PLAYLIST_ITEMS_QUOTA_COST})
    if with_stats:
        _enrich_stats(out, key)
    return out


def competitor_watchlist_ids(env=None):
    """COMPETITOR_CHANNEL_IDS env (comma list, UC... id) -> saaf list.
    Galat id chup-chaap skip, dedupe, cap MAX_WATCHLIST_CHANNELS."""
    src = os.environ if env is None else env
    raw = src.get("COMPETITOR_CHANNEL_IDS", "") \
        if hasattr(src, "get") else ""
    if not isinstance(raw, str):
        return []
    out = []
    for part in raw.split(","):
        cid = part.strip()
        if uploads_playlist_id(cid) and cid not in out:
            out.append(cid)
        if len(out) >= MAX_WATCHLIST_CHANNELS:
            break
    return out


def competitor_latest(channel_ids=None, limit=5, *, with_stats=True):
    """Watchlist ke har channel ke latest uploads — playlistItems.list
    1 unit/channel (+stats ho toh videos.list 1 unit aur), search.list
    ke 100 unit ki jagah. channel_ids None = COMPETITOR_CHANNEL_IDS
    env. Ek channel fail ho toh baaki chalte hain, error row aati hai."""
    if channel_ids is None:
        channel_ids = competitor_watchlist_ids()
    if isinstance(channel_ids, str):
        channel_ids = [channel_ids]
    if not isinstance(channel_ids, (list, tuple)):
        return [{"source": "youtube-playlist-items",
                 "error": "channel_ids list hona chahiye"}]
    out = []
    seen_cid = set()
    for cid in list(channel_ids)[:MAX_WATCHLIST_CHANNELS]:
        pid = uploads_playlist_id(cid)
        if pid is None:
            out.append({"source": "youtube-playlist-items",
                        "error": "competitor channel_id galat (UC... chahiye)"})
            continue
        if cid.strip() in seen_cid:
            continue
        seen_cid.add(cid.strip())
        try:
            out += youtube_playlist_items(pid, limit=limit,
                                          with_stats=with_stats)
        except Exception as e:
            out.append({"source": "youtube-playlist-items",
                        "channel_id": cid.strip(),
                        "error": _sanitize_error(e)})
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


_ANGLE_BY_CHANNEL = {
    "snap": "usi bhaav par apni bilkul nayi rachna",
    "ramtech": "usi problem par apna asal demo angle",
    "editing": "usi technique par apni nayi photo par edit",
}
_HASHTAG_RE = re.compile(r"#[\w\u0900-\u097f]+")
_EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]")


def derived_topic(title, channel=None):
    """Competitor/trending title se apna-angle topic — title
    verbatim copy nahi. Hashtag/emoji/channel-suffix hata kar core
    bhaav + channel ka improvement angle. Khaali title = khaali."""
    if not isinstance(title, str) or not title.strip():
        return ""
    core = _EMOJI_RE.sub("", _HASHTAG_RE.sub("", title))
    core = _clean_text(_scrub_secrets(core)).strip(" |-–—")
    core = re.sub(r"\s+", " ", core)[:140].strip()
    if not core:
        return ""
    angle = _ANGLE_BY_CHANNEL.get(channel or "",
                                  "usi vishay par apna naya angle")
    return f"{core} — {angle}"[:200]


def views_per_day(row, today=None):
    """Velocity: views / umar-din. Tarih/views na ho toh None
    (nakli zero nahi)."""
    if not isinstance(row, dict):
        return None
    views = _parse_count(row.get("views"))
    pub = row.get("published_at")
    if views is None or not isinstance(pub, str) or not pub:
        return None
    try:
        pub_d = datetime.date.fromisoformat(pub[:10])
    except ValueError:
        return None
    today_d = today or datetime.date.today()
    age = max(1, (today_d - pub_d).days)
    return round(views / age, 1)


def rank_trending(rows, channel=None, used_keys=None, today=None,
                  limit=10):
    """Trending rows ko topic-candidate kram mein: velocity pehle,
    near-duplicate (token-jaccard>=0.8) aur used topic bahar,
    har candidate par derived_topic (copy nahi, improvement)."""
    used = {str(k).strip().lower() for k in (used_keys or set())}
    cands = []
    for row in rows or []:
        if not isinstance(row, dict) or row.get("error"):
            continue
        if channel and row.get("niche_channel") not in (None, channel):
            continue
        title = row.get("title") or row.get("topic")
        if not isinstance(title, str) or not title.strip():
            continue
        key = " ".join(title.strip().lower().split())
        if key in used:
            continue
        derived = derived_topic(title, channel
                                or row.get("niche_channel"))
        if not derived or " ".join(derived.lower().split()) in used:
            continue
        cands.append({
            "title": title.strip()[:200], "derived_topic": derived,
            "channel": row.get("niche_channel") or channel,
            "views": _parse_count(row.get("views")),
            "likes": _parse_count(row.get("likes")),
            "views_per_day": views_per_day(row, today),
            "published_at": row.get("published_at"),
            "video_id": row.get("video_id"),
            "channel_id": row.get("channel_id"),
            "source": row.get("source"),
            "copy_rule": "title copy nahi, derived angle hi topic"})
    cands.sort(key=lambda c: (
        -(c["views_per_day"] if c["views_per_day"] is not None else -1),
        -(c["views"] or 0)))
    out, kept_words = [], []
    for cand in cands:
        words = set(re.findall(r"[\w\u0900-\u097f]+",
                               cand["title"].lower()))
        dup = False
        for other in kept_words:
            union = words | other
            if union and len(words & other) / len(union) >= 0.8:
                dup = True
                break
        if dup:
            continue
        kept_words.append(words)
        out.append(cand)
        if len(out) >= max(1, limit):
            break
    return out


def collect(queries=("hindi shayari reel", "cafe qr ordering", "wedding editing reel"),
            competitor_ids=None, cache=None, now=None,
            ttl_seconds=None):
    """Trends collect TTL cache ke saath. cache dict caller de toh
    wahi (state mein persist karne layak, JSON-safe); na de toh
    TRENDS_CACHE_FILE env file cache; dono na hon toh cache band
    aur har collect fresh (purana bartaav barkarar).
    competitor playlistItems (1 unit) cache NAHI hota — latest
    uploads hamesha fresh, bachat search.list (100 unit) par hai."""
    now_dt = _cache_now(now)
    ttl = _cache_ttl(ttl_seconds)
    cache_file = None
    if isinstance(cache, dict):
        cache_store = cache
    elif os.environ.get("TRENDS_CACHE_FILE", "").strip():
        cache_file = os.environ["TRENDS_CACHE_FILE"].strip()
        cache_store = _load_cache_file(cache_file)
    else:
        cache_store = {}  # cache band: is call ke baad kuch nahi bachta
    out = []
    try:
        out += _cached_fetch(cache_store, "google_trends_in",
                             "google-trends-rss", google_trends_in,
                             now_dt, ttl)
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

    # Generation-first (16 Dec): har niche query apne channel se judi
    # hai — row par niche_channel tag lagega taaki nightly pack
    # trending title ko usi channel ke topic/script mein badal sake.
    _niche_by_query = {
        "hindi shayari reel": "snap",
        "cafe qr ordering": "ramtech",
        "wedding editing reel": "editing",
    }
    for q in qlist:
        if not isinstance(q, str) or not q.strip():
            out.append({"source": "youtube-data-api",
                        "error": "query not a non-empty string"})
            continue
        try:
            rows = _cached_fetch(
                cache_store,
                "youtube_search:%s" % _normalize_query(q),
                "youtube-data-api",
                lambda q=q: youtube_search(q), now_dt, ttl)
            niche = _niche_by_query.get(_normalize_query(q))
            if niche:
                for row in rows:
                    if isinstance(row, dict) and not row.get("error"):
                        row["niche_channel"] = niche
                        row["niche_query"] = q
                        row["derived_topic"] = derived_topic(
                            row.get("title") or row.get("topic"),
                            niche)
                        row["views_per_day"] = views_per_day(row)
            out += rows
        except Exception as e:
            out.append({"source": "youtube-data-api", "error": _sanitize_error(e)})

    # Competitor watchlist: env ids + auto-discovered competitor
    # ids (state se caller de) — playlistItems.list 1 unit/channel,
    # search.list kabhi nahi. Cap 30 (3 channel x 10 competitor).
    _watch = competitor_watchlist_ids()
    for _cid in competitor_ids or []:
        if isinstance(_cid, str) and uploads_playlist_id(_cid) \
                and _cid.strip() not in _watch:
            _watch.append(_cid.strip())
        if len(_watch) >= 30:
            break
    _watch = _watch[:30]
    if _watch:
        try:
            out += competitor_latest(_watch)
        except Exception as e:
            out.append({"source": "youtube-playlist-items",
                        "error": _sanitize_error(e)})

    try:
        out += saved_links()
    except Exception as e:
        out.append({"source": "rishabh-saved", "error": _sanitize_error(e)})
    if cache_file:
        _save_cache_file(cache_file, cache_store)
    return out


_DIGEST_MAX_ITEMS = 10
_DIGEST_MAX_TEXT = 160


def _digest_text(value, cap=_DIGEST_MAX_TEXT):
    if not isinstance(value, str):
        return ""
    return _clean_text(_scrub_secrets(value)).strip()[:cap]


def _digest_rows(value):
    if isinstance(value, (list, tuple)):
        return [r for r in value[:200] if isinstance(r, dict)
                and not r.get("error")]
    return []


def build_research_digest(trends=None, competitor_videos=None,
                          saved_links=None):
    """Research -> chhota digest jo dynamic prompt tak ja sake.

    Competitor se SIRF technique: title/script copy nahi — sirf
    pattern ke sanket (sawaal/number hook, title lambai bucket,
    duration bucket) + saboot (views/duration, null = None, 0 nahi).
    Trend topic aur saved note scrub + cap ke saath; saved URL
    digest mein kabhi nahi (query-string secret leak rokne ko).
    Khaali/galat input par khaali digest, crash nahi. IDEA_ONLY.
    """
    topics, seen = [], set()
    for row in _digest_rows(trends):
        topic = _digest_text(row.get("derived_topic")
                             or row.get("topic") or row.get("title"))
        if topic and topic.lower() not in seen:
            seen.add(topic.lower())
            topics.append(topic)
        if len(topics) >= _DIGEST_MAX_ITEMS:
            break
    techniques = []
    for row in _digest_rows(competitor_videos):
        title = row.get("title") or row.get("topic")
        if not isinstance(title, str) or not title.strip():
            continue
        clean_title = _clean_text(title).strip()
        dur = row.get("duration_seconds")
        dur = dur if isinstance(dur, int) and not isinstance(dur, bool) \
            and 0 <= dur <= MAX_DURATION_SECONDS else None
        techniques.append({
            "hook_has_question": "?" in clean_title,
            "hook_has_number": any(ch.isdigit() for ch in clean_title),
            "title_length_bucket": ("short" if len(clean_title) <= 40
                                    else "medium" if len(clean_title) <= 80
                                    else "long"),
            "duration_bucket": (None if dur is None else
                                "short" if dur <= 60 else
                                "medium" if dur <= 180 else "long"),
            "duration_seconds": dur,
            "views": _parse_count(row.get("views")),
            "technique_only": True})
        if len(techniques) >= _DIGEST_MAX_ITEMS:
            break
    notes, seen_notes = [], set()
    for row in _digest_rows(saved_links):
        note = _digest_text(row.get("note") or row.get("topic")
                            or row.get("title"))
        if note and note.lower() not in seen_notes:
            seen_notes.add(note.lower())
            notes.append(note)
        if len(notes) >= _DIGEST_MAX_ITEMS:
            break
    return {"topics": topics, "competitor_techniques": techniques,
            "saved_notes": notes,
            "counts": {"topics": len(topics),
                       "competitor_techniques": len(techniques),
                       "saved_notes": len(notes)},
            "technique_only": True,
            "copy_warning": "competitor title/script copy mat karo, "
                            "sirf technique seekho",
            "status": "IDEA_ONLY", "publishing_permission": False}


if __name__ == "__main__":
    print(json.dumps(collect(), ensure_ascii=False, indent=2))
