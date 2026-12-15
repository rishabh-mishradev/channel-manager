# pipeline/official_trends.py
"""Trend/research — sirf official raasta, bot scroll/scrape BAN.

Audit ka sahi point: asli IG/YT account par browser bot chalana
shadowban/ban ka risk hai. Isliye:
- Google Trends RSS (bina key, official feed)
- YouTube Data API search.list (YT_API_KEY env ho toh; official)
- Rishabh ke khud save kiye viral reel link/notes (saved_links.json)

Safety choices:
- Network responses capped; YouTube queries capped at 500 chars (fail closed).
- Google Trends titles are stripped, blank ones skipped, long ones truncated.
- saved_links: path must be str/os.PathLike; symlinks rejected; only simple
  scalar values are kept, string values truncated, total items capped.
"""
import json, os, re, urllib.parse, urllib.request, xml.etree.ElementTree as ET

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
    for item in root.iter("item"):
        title = item.findtext("title")
        if title:
            title = title.strip()
            if not title:
                continue
            if len(title) > MAX_TREND_TITLE_LEN:
                title = title[:MAX_TREND_TITLE_LEN]
            out.append({"source": "google-trends-rss", "topic": title})
            if len(out) >= limit:
                break
    return out


# --- draft splice: official_trends additions/replacement ---
SEARCH_QUOTA_COST = 100
VIDEOS_LIST_QUOTA_COST = 1
YOUTUBE_VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"
_VIDEO_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")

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
        return int(value) if value.isdigit() else None
    if isinstance(value, int) and value >= 0:
        return value
    return None

def _parse_duration(duration):
    """ISO8601 P#DT#H#M#S / PT#H#M#S -> seconds; khaali/garbage None."""
    if not isinstance(duration, str):
        return None
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", duration)
    if not m or all(g is None for g in m.groups()):
        return None
    d, h, mi, s = (int(g or 0) for g in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s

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
        vid = (i.get("id") or {}).get("videoId") if isinstance(i.get("id"), dict) else None
        vid = vid if isinstance(vid, str) and _VIDEO_ID_RE.fullmatch(vid) else None
        if vid is not None:
            if vid in seen:
                continue
            seen.add(vid)
        cid = snip.get("channelId")
        pub = snip.get("publishedAt")
        desc = snip.get("description")
        out.append({"source": "youtube-data-api", "topic": title, "title": title,
            "channel": chan,
            "channel_id": cid if isinstance(cid, str) and cid.strip() else None,
            "video_id": vid,
            "published_at": pub if isinstance(pub, str) and pub.strip() else None,
            "description": desc[:500] if isinstance(desc, str) else None,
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
    for x in data:
        if not isinstance(x, dict):
            continue
        item = {"source": "rishabh-saved"}
        # Only keep simple scalar values; drop nested structures and non-string keys.
        for k, v in x.items():
            if not isinstance(k, str) or k == "source":
                continue
            if isinstance(v, (str, int, float, bool)) or v is None:
                if isinstance(v, str):
                    if len(v) > MAX_SAVED_VALUE_LEN:
                        v = v[:MAX_SAVED_VALUE_LEN]
                item[k] = v
        out.append(item)
        if len(out) >= MAX_SAVED_ITEMS:
            break
    return out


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
        qlist = list(queries)[:10]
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
