# Mercury competitor-stats enrichment draft — 15 Dec 2026

**Status: DRAFT, apply nahi. Posting taale band, kuch post/deploy/push/network nahi.**

## Gap (probe se sabit)
- `official_trends.youtube_search()` sirf `{source, topic, channel}` deta tha — `videoId/channelId/publishedAt/description` gir jaata tha, `videos.list` stats (views/likes/comments/duration) kabhi aata hi nahi tha. Competitor ranking views/age/duration par andha tha.
- `analytics_learning.competitor_inputs()` sirf `title` padhta tha, `collect()` `topic` deta hai — probe: `competitor_inputs(search_rows) == []`. Saara competitor data learning se bahar tha.
- `research_improvement._sanitize_competitor_row` pehle se enriched shape leta hai; sirf producer + adapter peeche the.

## Mercury rounds (low, max 65536, ek-ek call)
- Round 1: 10,332 token. Apne test 13/13 PASS, par Muse probe mein contract regression: whitespace query `[]`, blank key par request, search-fail/bad-shape par raise ki jagah error-entry, item/snippet kharab chup-chaap skip, `_parse_duration("PT")==0`, competitor mein int title `"123"` ban gaya, 200-char video_id pass, `quota_estimate(0)` raise.
- Corrected round: 8,447 token, **REJECT scope-regression** — poora module invent, `_request(url, timeout)` signature badla, `enrich_videos/dedupe_videos/merge_stats` invent, `collect/saved_links/google_trends` gayab.
- Final: Muse splice (round-1 khayal + saari chook band), /tmp prototype probe **27/27 PASS** network-zero (mock `_request`).

## Kya banta hai
- `youtube_search(query, limit=10, *, with_stats=True)`: purana positional contract barkarar; row mein `topic+title, channel, channel_id, video_id, published_at, description(≤500), views/likes/comments/duration_seconds/stats_error`. Duplicate video_id pehla hi; invalid video_id wali row bachi, stats None.
- Ek `videos.list` call (≤50 id, part=statistics,contentDetails); hidden likes = None, asal `"0"` = 0, missing = None (nakli zero nahi). Stats fail ho toh search rows bachein, `stats_error` sanitized.
- Search-fail/bad-JSON/bad-shape/item-kharab: purana contract — RuntimeError raise (`collect()` pakadta hai). Whitespace query ValueError, blank key skip-entry.
- `quota_estimate(n, with_stats)`: search 100 + videos.list 1 unit/query estimate; 0 valid; note mein NOT VERIFIED.
- `competitor_inputs`: title-or-topic, likes/comments/video_id/channel_id/duration/description pass, non-str title skip, id regex/cap jaanch, `IDEA_ONLY` + `publishing_permission=False` barkarar.

## Splice code — official_trends.py (youtube_search replace + helpers)
```python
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
```

## Splice code — analytics_learning.py (competitor_inputs replace)
```python
# --- draft splice: analytics_learning.competitor_inputs replacement ---
import re as _re
_COMP_VIDEO_ID_RE = _re.compile(r"[A-Za-z0-9_-]{1,64}\Z")

def competitor_inputs(collect_output):
    """official_trends.collect() output -> learning input; missing=None."""
    out = []
    for item in collect_output or []:
        if not isinstance(item, dict) or item.get("error"):
            continue
        raw_title = item.get("title") or item.get("topic")
        if not isinstance(raw_title, str) or not raw_title.strip():
            continue
        vid = item.get("video_id") or item.get("videoId")
        vid = vid if isinstance(vid, str) and _COMP_VIDEO_ID_RE.fullmatch(vid) else None
        cid = item.get("channel_id") or item.get("channelId")
        cid = cid if isinstance(cid, str) and cid.strip() and len(cid) <= 64 else None
        dur = item.get("duration_seconds")
        dur = dur if isinstance(dur, int) and not isinstance(dur, bool) and dur >= 0 else None
        desc = item.get("description")
        out.append({
            "source": str(item.get("source") or "unknown")[:40],
            "title": raw_title[:300],
            "channel": str(item.get("channel") or "")[:120],
            "views": _num(item.get("views"), "count", [], "views"),
            "likes": _num(item.get("likes"), "count", [], "likes"),
            "comments": _num(item.get("comments"), "count", [], "comments"),
            "video_id": vid, "channel_id": cid, "duration_seconds": dur,
            "description": desc[:500] if isinstance(desc, str) else "",
            "published_at": item.get("published_at") or item.get("date"),
            "technique_only": True,
            "copy_risk": "title/script copy mat karo, sirf technique seekho",
            "status": "IDEA_ONLY", "publishing_permission": False})
    return out
```

## Apply order (push ke baad, alag lane)
1. `official_trends.py` mein purana `youtube_search` hata kar upar wala + constants/helpers; `collect()` signature na badle.
2. `analytics_learning.py` mein `competitor_inputs` replace.
3. Naya test file: probe ke 27 case unittest mein (mock `_request` URL-substring, dummy key, offline).
4. Poori Python suite + nightly_pack/research caller jaanch; `trends` pack size badhega (description) — state size jaanch.

## NOT VERIFIED / owner faisla
- Asal YouTube API jawab/quota units live NOT VERIFIED (network nahi chalaya); quota estimate sirf hisaab hai.
- 100 competitor video ke liye pagination/multiple query chahiye — is draft mein nahi; roz kitni query (quota kharcha) owner faisla. `collect()` abhi 3 query × 10 = 30 video tak.
- Description state mein rakhna hai ya nahi (size/privacy) owner faisla; cap 500 rakha hai.
- Stats purane ho sakte hain; freshness stamp (`fetched_at`) agla gap ho sakta hai.
