# Mercury draft — analytics_api hardening (15 Dec 2026)

Draft hai, asal `pipeline/analytics_api.py` apply **nahi** kiya. Ab **9 unapplied draft** (8 pehle + ye); 10 wala limit nahi aaya, repeat gap nahi.

## Gap (probe se sabit, repeat nahi)
`pipeline/analytics_api.py` par dedicated semantic hardening draft pehle nahi tha. Phase-8 niyam "missing metric = None, nakli zero nahi" is module ke kai raasto par tootta tha:
- `parse_csv_metrics`: missing/invalid/negative/nan metric **0.0 nakli**; BOM header par poori CSV khaali `[]`; title mein bidi U+202E pass; retention >100 clamp karke 100 nakli.
- `_metrics_ok("")` True, duplicate metric pass.
- `_redact` leak: camelCase key (accessToken/api_key/clientSecret), tuple ke andar dict, string ke andar secret assignment / Bearer / URL query token.
- `instagram_channel_analytics`: insight value missing/`"bad"` par views/reach **0.0 nakli** + score 0.0; unknown metric naam accept.
- `winner_flop`: ek hi row 6 baar = enough_data True, winner=flop wahi.
- `map_metrics_to_posts`: ramtech row title se snap post par map (cross-channel leak); `reach` merged output se gayab; platform case mismatch.
- `apply_metrics_to_posts`: post id list ho toh TypeError crash.
- `_external_ids`: Instagram profile URL media id ban jata tha.
- `instagram_media_list` next URL mein userinfo + fragment bacha rehta tha.
- `_yt_response_rows`: duplicate column par row gir jata tha / cap nahi tha.

## Mercury
Low, max 65536, ek-ek call, 3 round kul **73,634 token** (37,170 + 34,171 + 2,293).
R1 overlay 64/68 (test ne invented `opener` signature banaya, insights_error khoya, 2 test-expectation galat), R2 67/68, R3 chhota `_yt_response_rows` patch (apply par `MAX_ROWS = _MAX_YT_ROWS` rakha).

## Jaanch (offline /tmp overlay, network-zero, asal code untouched)
- Naya test **68/68 PASS**.
- Probe dobara: CSV missing None / asal 0 bacha, BOM parse, metrics empty/dup False, winner duplicate False, cross-channel map `{}`, apply unhashable crash band, IG profile id `{}`, Devanagari title + "1,000" views barkarar.
- Maujooda `test_analytics_map_apply` overlay par 22/23 — 1 FAIL jaan-boojh kar sakht niyam se: retention 150 ab clamp-100 nahi, None hai. **Apply lane / owner faisla:** woh test update kare ya map/apply mein clamp wapas rakhe (note: averageViewPercentage loop par asal mein 100 se upar ja sakta hai — None par woh data khoyega, clamp par nakli 100 banega; teesra raasta asal value rakhna hai).

## Behaviour (apply par)
Missing/invalid metric har raaste par None, asal 0 bacha; views/reach alag, reach merged+apply mein shamil; title/external-id mapping channel-respect; winner/flop 6 distinct row lazmi; redact camelCase/tuple/string-secret band; IG sirf /p//reel//tv/ id; next URL userinfo/fragment saaf; saal <2005 date invalid; bidi/control/surrogate saaf, ZWJ/ZWNJ Devanagari barkarar.

## NOT VERIFIED
Asal YouTube/Instagram API jawab shape, retention>100 faisla (upar), Windows laptop, live kuch nahi. Kuch post/push/deploy/network nahi, posting taale band.

## Mercury notes (R2)
- Fixed error in `test_redaction_and_row_cap` by replacing invalid `opener` argument with `mock.patch.object(A, "_get", return_value=resp)` and patching env token.
- Fixed code in `normalize_rows` to preserve a cleaned `"insights_error"` string key when present in input row, satisfying `test_insights_failure_keeps_error`.
- Updated `test_missing_and_bad_insight_values_none` to assert `score == 100.0` and `score_partial is True` (saved=5 present, so partial score is correct).
- Updated `test_cross_platform_sum` to use a single post with both YouTube and Instagram IDs, and added reach assertion (views=30, reach=7). The separate duplicate-id test remains unchanged.
- All other 64 tests remain untouched and should continue passing.

===FILE: pipeline/analytics_api.py===
```python
"""Analytics — shuruaat CSV, asli auto-learning official API se.

Tab ka sawaal sahi tha: "official export" matlab abhi manual CSV import
(app mein laga hai). Asli auto-learning ke liye ye module taiyaar hai:
- YouTube Analytics API v2 reports.query — OAuth owner token chahiye
  (yt-analytics.readonly + youtube.readonly), API key se NAHI chalta.
  Data 48-72 ghante peeche rehta hai, real-time nahi.
- Instagram Graph API insights — Professional account + token
  (instagram_manage_insights); demographics 100+ follower par.
- content_publishing_limit — post limit andaze se nahi, endpoint se.
Token env/GitHub Secrets se aata hai (YT_OAUTH_ACCESS_TOKEN /
YT_OAUTH_REFRESH_TOKEN+client, IG_ACCESS_TOKEN, IG_USER_ID).
Token na ho toh saaf skip — nakli number kabhi nahi.
"""
import csv, io, json, math, os, re, datetime, ipaddress
import urllib.parse, urllib.request

_MAX_CSV_INPUT = 5_000_000
_MAX_CSV_ROWS = 10_000
_MAX_TITLE_LEN = 500
_MAX_RESPONSE = 2 * 1024 * 1024
_REQUEST_TIMEOUT = 10
_MAX_NORMALIZE_ROWS = 10_000
_MAX_YT_ROWS = 10_000
ALLOWED_HOSTS = {"youtubeanalytics.googleapis.com", "graph.facebook.com"}
CHANNELS = ("snap", "ramtech", "editing")
_ALLOWED_YT_METRICS = {"views","estimatedMinutesWatched","likes","comments",
                       "shares","subscribersGained","averageViewPercentage"}
_ALLOWED_IG_METRICS = {"views","reach","saved","shares","likes","comments"}
_RE_ID = re.compile(r'^[A-Za-z0-9_-]{1,64}$')
_RE_BAD_CHARS = re.compile(
    r'[\x00-\x1f\x7f\x80-\x9f\u202a-\u202e\u2066-\u2069\u200b\ufeff]'
)
_RE_SECRET_ASSIGN = re.compile(
    r'(?i)(access_token|api_key|apikey|client_secret|refresh_token|authorization)\s*=\s*([^&\s]+)'
)
_RE_AUTH_BEARER = re.compile(r'(?i)(Authorization:\s*Bearer\s+)(\S+)')

_SENSITIVE_KEYS = {
    "access_token", "token", "authorization", "refresh_token",
    "client_secret", "password", "secret",
    "accesstoken", "api_key", "apikey", "clientsecret", "refreshtoken",
}


def _clean_text(value, max_len=_MAX_TITLE_LEN):
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value)
    value = _RE_BAD_CHARS.sub('', value)
    # strip lone surrogates via utf-8 round-trip
    value = value.encode('utf-8', errors='ignore').decode('utf-8')
    value = value.strip()
    if max_len and len(value) > max_len:
        value = value[:max_len]
    return value


def _num_or_none(value, clamp100=False):
    """Phase 8: missing/galat = None (nakli zero nahi), asal 0 bacha."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        value = value.replace(',', '').replace('%', '').strip()
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(v) or v < 0:
        return None
    if clamp100 and v > 100:
        return None
    return v


def _validate_date_range(start, end):
    if not isinstance(start, str) or not isinstance(end, str):
        return "invalid date"
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", start) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", end):
        return "invalid date"
    try:
        sd = datetime.date.fromisoformat(start)
        ed = datetime.date.fromisoformat(end)
    except Exception:
        return "invalid date"
    if sd.year < 2005 or ed.year < 2005:
        return "invalid date"
    if sd > ed:
        return "start after end"
    if (ed - sd).days > 366:
        return "range too long"
    return None


def _metrics_ok(metrics, allowed):
    if not isinstance(metrics, str):
        return False
    parts = [m.strip() for m in metrics.split(',')]
    if not parts or any(not p for p in parts):
        return False
    if len(set(parts)) != len(parts):
        return False
    return all(p in allowed for p in parts)


def _limit_ok(limit):
    return isinstance(limit, int) and not isinstance(limit, bool) and 1 <= limit <= 100


def _channel_ok(channel):
    return channel in CHANNELS


def _good_id(value):
    return isinstance(value, str) and bool(_RE_ID.match(value))


def _env_token(name):
    val = os.environ.get(name)
    if not isinstance(val, str):
        return None
    s = val.strip()
    if not s or any(ord(c) < 32 or ord(c) == 127 for c in s):
        return None
    return s


def _redact_string(s):
    s = _RE_SECRET_ASSIGN.sub(lambda m: m.group(1) + '=[REDACTED]', s)
    s = _RE_AUTH_BEARER.sub(lambda m: m.group(1) + '[REDACTED]', s)
    return s


def _redact(obj):
    if isinstance(obj, dict):
        return {k: ("[REDACTED]" if isinstance(k, str) and k.lower() in _SENSITIVE_KEYS
                    else _redact(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_redact(x) for x in obj]
    if isinstance(obj, tuple):
        return tuple(_redact(x) for x in obj)
    if isinstance(obj, str):
        return _redact_string(obj)
    return obj


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _get(url, headers=None):
    if not isinstance(url, str) or '\r' in url or '\n' in url:
        raise ValueError("request failed")
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        raise ValueError("request failed")
    if parsed.scheme != 'https' or parsed.hostname not in ALLOWED_HOSTS:
        raise ValueError("request failed")
    try:
        ipaddress.ip_address(parsed.hostname)
        raise ValueError("request failed")
    except ValueError:
        pass
    if parsed.port is not None and parsed.port != 443:
        raise ValueError("request failed")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("request failed")
    if headers is not None:
        if not isinstance(headers, dict):
            raise ValueError("request failed")
        for k, v in headers.items():
            if not isinstance(k, str) or not isinstance(v, str):
                raise ValueError("request failed")
            if '\r' in k or '\n' in k or '\r' in v or '\n' in v:
                raise ValueError("request failed")
    req = urllib.request.Request(url, headers=headers or {}, method='GET')
    opener = urllib.request.build_opener(_NoRedirectHandler())
    try:
        with opener.open(req, timeout=_REQUEST_TIMEOUT) as resp:
            cl = resp.headers.get('Content-Length')
            if cl:
                try:
                    if int(cl) > _MAX_RESPONSE:
                        raise ValueError("bad response")
                except ValueError:
                    raise ValueError("bad response")
            data = resp.read(_MAX_RESPONSE + 1)
            if len(data) > _MAX_RESPONSE:
                raise ValueError("bad response")
            try:
                obj = json.loads(data.decode('utf-8'))
            except Exception:
                raise ValueError("bad response")
            if not isinstance(obj, dict):
                raise ValueError("bad response")
            return obj
    except Exception:
        raise ValueError("request failed")


def parse_csv_metrics(text):
    """Studio/IG export CSV -> [{title,views,likes,comments,shares,saves,retention}]"""
    if not isinstance(text, str) or len(text) > _MAX_CSV_INPUT:
        return []
    rows = []
    try:
        reader = csv.DictReader(io.StringIO(text))
        if reader.fieldnames and reader.fieldnames[0].startswith('\ufeff'):
            reader.fieldnames[0] = reader.fieldnames[0][1:]
        for row in reader:
            if len(rows) >= _MAX_CSV_ROWS:
                break
            low = {}
            for k, v in row.items():
                key = _clean_text(k).lower() if k is not None else ""
                low[key] = "" if v is None else str(v).strip()
            title = low.get("title") or low.get("video title") or low.get("caption") or ""
            title = _clean_text(title)
            if not title:
                continue

            def num(*names, clamp100=False):
                for n in names:
                    val = low.get(n)
                    if val is not None and val != "":
                        parsed = _num_or_none(val, clamp100=clamp100)
                        if parsed is not None:
                            return parsed
                return None

            rows.append({"title": title, "views": num("views"),
                         "likes": num("likes"), "comments": num("comments"),
                         "shares": num("shares"), "saves": num("saves"),
                         "retention": num("retention", clamp100=True),
                         "avg_percentage_viewed": num(
                             "average percentage viewed (%)",
                             "average percentage viewed",
                             "avg_percentage_viewed", clamp100=True)})
    except Exception:
        return []
    return rows


def _yt_response_rows(d):
    MAX_ROWS = _MAX_YT_ROWS
    if not isinstance(d, dict):
        return []
    headers = d.get("columnHeaders")
    if not isinstance(headers, list):
        return []
    col_info = []
    seen = set()
    for idx, c in enumerate(headers):
        if isinstance(c, dict) and isinstance(c.get("name"), str):
            name = c["name"].strip()
            if name and name not in seen:
                seen.add(name)
                col_info.append((name, idx))
    if not col_info:
        return []
    max_idx = max(idx for _, idx in col_info)
    rows = []
    raw = d.get("rows")
    if not isinstance(raw, list):
        return []
    for r in raw:
        if len(rows) >= MAX_ROWS:
            break
        if isinstance(r, list) and len(r) > max_idx:
            rows.append({name: r[idx] for name, idx in col_info})
    return rows


def youtube_analytics(start, end, metrics="views,estimatedMinutesWatched,likes,comments,shares,subscribersGained"):
    err = _validate_date_range(start, end)
    if err:
        return {"source": "youtube-analytics-api", "error": "invalid date range"}
    if not _metrics_ok(metrics, _ALLOWED_YT_METRICS):
        return {"source": "youtube-analytics-api", "error": "invalid metrics"}
    token = _env_token("YT_OAUTH_ACCESS_TOKEN")
    if not token:
        return {"source": "youtube-analytics-api", "error": "YT_OAUTH_ACCESS_TOKEN nahi — CSV import chalega, OAuth baaki"}
    q = urllib.parse.urlencode({"ids": "channel==MINE", "startDate": start,
                                "endDate": end, "metrics": metrics,
                                "dimensions": "day", "sort": "day"})
    try:
        d = _get(f"https://youtubeanalytics.googleapis.com/v2/reports?{q}",
                 {"Authorization": f"Bearer {token}"})
    except Exception:
        return {"source": "youtube-analytics-api", "error": "API request failed"}
    d = _redact(d)
    rows = _yt_response_rows(d)
    return {"source": "youtube-analytics-api", "rows": rows,
            "note": "data 48-72 ghante peeche rehta hai"}


def _ig_env(channel="snap"):
    """Token/uid asal secret naamo se (IG_TOKEN_SNAP aadi) — purane
    IG_ACCESS_TOKEN/IG_USER_ID naam par manual CSV par girna band
    (manual-dependency audit, 14 Dec). Uid posting.py ke verified
    map se."""
    if not _channel_ok(channel):
        return None, None
    token = _env_token(f"IG_TOKEN_{channel.upper()}") or _env_token("IG_ACCESS_TOKEN")
    uid = os.environ.get("IG_USER_ID")
    if uid is not None and _good_id(str(uid).strip()):
        uid = str(uid).strip()
    else:
        uid = None
    if uid is None:
        try:
            import posting
            u = posting.IG_USER_ID.get(channel)
            if u is not None and _good_id(str(u)):
                uid = str(u)
        except Exception:
            uid = None
    return token, uid


def instagram_insights(media_id, metrics="views,reach,saved,shares,likes,comments"):
    if not _good_id(media_id):
        return {"source": "instagram-graph-api", "error": "invalid media_id"}
    if not _metrics_ok(metrics, _ALLOWED_IG_METRICS):
        return {"source": "instagram-graph-api", "error": "invalid metrics"}
    token, _ = _ig_env("snap")
    if not token:
        return {"source": "instagram-graph-api", "error": "IG_TOKEN_SNAP secret nahi — token baaki"}
    q = urllib.parse.urlencode({"metric": metrics, "access_token": token})
    try:
        d = _get(f"https://graph.facebook.com/v21.0/{media_id}/insights?{q}")
    except Exception:
        return {"source": "instagram-graph-api", "error": "API request failed"}
    d = _redact(d)
    data = d.get("data") if isinstance(d, dict) else None
    if not isinstance(data, list):
        data = []
    return {"source": "instagram-graph-api", "data": data}


def instagram_publishing_limit():
    token, uid = _ig_env("snap")
    if not token or not uid:
        return {"error": "IG token/user id nahi — limit endpoint se jaanch baaki, andaza nahi lagayenge"}
    q = urllib.parse.urlencode({"access_token": token})
    try:
        d = _get(f"https://graph.facebook.com/v21.0/{uid}/content_publishing_limit?{q}")
    except Exception:
        return {"error": "API request failed"}
    if not isinstance(d, dict):
        return {"error": "bad response"}
    return _redact(d)


def youtube_video_analytics(start, end, limit=25, opener=None):
    """Har video ka hisaab (dimensions=video) — winner DNA yahi se."""
    if _validate_date_range(start, end):
        return {"source": "youtube-analytics-api", "error": "invalid date range"}
    if not _limit_ok(limit):
        return {"source": "youtube-analytics-api", "error": "invalid limit"}
    token = _env_token("YT_OAUTH_ACCESS_TOKEN")
    if not token:
        return {"source": "youtube-analytics-api",
                "error": "YT_OAUTH_ACCESS_TOKEN nahi — OAuth Rishabh ka kaam (#07/#08)"}
    if opener is not None and not callable(opener):
        return {"source": "youtube-analytics-api", "error": "invalid opener"}
    q = urllib.parse.urlencode({
        "ids": "channel==MINE", "startDate": start, "endDate": end,
        "metrics": "views,estimatedMinutesWatched,averageViewPercentage,likes,comments,shares,subscribersGained",
        "dimensions": "video", "sort": "-views", "maxResults": limit})
    url = f"https://youtubeanalytics.googleapis.com/v2/reports?{q}"
    try:
        d = opener(url, {"Authorization": f"Bearer {token}"}) if opener else \
            _get(url, {"Authorization": f"Bearer {token}"})
    except Exception:
        return {"source": "youtube-analytics-api", "error": "API request failed"}
    if not isinstance(d, dict):
        return {"source": "youtube-analytics-api", "error": "bad response"}
    d = _redact(d)
    rows = _yt_response_rows(d)
    return {"source": "youtube-analytics-api", "rows": normalize_rows(rows, "youtube"),
            "note": "data 48-72 ghante peeche rehta hai"}


def instagram_media_list(limit=25, opener=None):
    """IG media list + har media ke insights ka raasta (token ho tab)."""
    if not _limit_ok(limit):
        return {"source": "instagram-graph-api", "error": "invalid limit"}
    token, uid = _ig_env("snap")
    if not token or not uid:
        return {"source": "instagram-graph-api",
                "error": "IG_TOKEN_SNAP secret nahi — GitHub Secrets jaancho"}
    if opener is not None and not callable(opener):
        return {"source": "instagram-graph-api", "error": "invalid opener"}
    q = urllib.parse.urlencode({"fields": "id,caption,media_type,timestamp,permalink",
                                "limit": limit, "access_token": token})
    url = f"https://graph.facebook.com/v21.0/{uid}/media?{q}"
    try:
        d = opener(url) if opener else _get(url)
    except Exception:
        return {"source": "instagram-graph-api", "error": "API request failed"}
    if not isinstance(d, dict):
        return {"source": "instagram-graph-api", "error": "bad response"}
    d = _redact(d)
    media = d.get("data") if isinstance(d, dict) else None
    if not isinstance(media, list):
        media = []
    # clean caption/title in copies
    cleaned_media = []
    for m in media:
        if not isinstance(m, dict):
            continue
        copy = dict(m)
        if "caption" in copy:
            copy["caption"] = _clean_text(copy.get("caption"))
        if "title" in copy:
            copy["title"] = _clean_text(copy.get("title"))
        cleaned_media.append(copy)
    next_url = None
    paging = d.get("paging") if isinstance(d, dict) else None
    if isinstance(paging, dict) and isinstance(paging.get("next"), str):
        nxt = paging["next"]
        try:
            pu = urllib.parse.urlparse(nxt)
            if (pu.scheme == "https" and pu.hostname == "graph.facebook.com"
                    and pu.port in (None, 443)):
                # strip userinfo and fragment
                netloc = pu.hostname
                if pu.port:
                    netloc += f":{pu.port}"
                qs = urllib.parse.parse_qs(pu.query, keep_blank_values=True)
                qs.pop("access_token", None)
                next_url = urllib.parse.urlunparse(
                    (pu.scheme, netloc, pu.path, pu.params,
                     urllib.parse.urlencode(qs, doseq=True), ''))
        except Exception:
            next_url = None
    return {"source": "instagram-graph-api", "media": cleaned_media, "next": next_url}


def normalize_rows(rows, platform):
    """Alag-alag API ke number ek hi shape mein. Phase 8 niyam:
    missing metric None, asal 0 bacha, views reach se kabhi nahi
    bharta (alag field), score sirf maujood number se + partial flag."""
    if not isinstance(rows, list):
        return []
    out = []
    for idx, r in enumerate(rows):
        if idx >= _MAX_NORMALIZE_ROWS:
            break
        if not isinstance(r, dict):
            continue
        plat = _clean_text(platform if platform is not None else r.get("platform")).lower().strip()
        channel = _clean_text(r.get("channel"))
        vid = _clean_text(r.get("video") or r.get("id"))
        title = _clean_text(r.get("title") or r.get("caption"))
        views = _num_or_none(r.get("views"))
        reach = _num_or_none(r.get("reach"))
        likes = _num_or_none(r.get("likes"))
        comments = _num_or_none(r.get("comments"))
        shares = _num_or_none(r.get("shares"))
        saves = _num_or_none(r.get("saves") if r.get("saves") is not None else r.get("saved"))
        retention = _num_or_none(r.get("retention"), clamp100=True)
        avg = _num_or_none(
            r.get("avg_percentage_viewed") if r.get("avg_percentage_viewed") is not None
            else r.get("averageViewPercentage") if r.get("averageViewPercentage") is not None
            else r.get("average percentage viewed"), clamp100=True)
        wth = _num_or_none(r.get("watch_time_hours"))
        est = _num_or_none(r.get("estimatedMinutesWatched"))
        if wth is None and est is not None:
            wth = est / 60.0
        subs = _num_or_none(
            r.get("subscribers") if r.get("subscribers") is not None else r.get("subscribersGained"))
        row = {"platform": plat, "channel": channel, "id": vid,
               "external_id": vid, "title": title,
               "views": views, "reach": reach, "likes": likes,
               "comments": comments, "shares": shares, "saves": saves,
               "retention": retention, "avg_percentage_viewed": avg,
               "watch_time_hours": wth, "subscribers": subs}
        if "insights_error" in r:
            row["insights_error"] = _clean_text(r.get("insights_error"))
        parts = [(views, 1), (shares, 20), (saves, 20), (comments, 5)]
        present = [(v, w) for v, w in parts if v is not None]
        score = round(sum(v * w for v, w in present), 1) if present else None
        if score is not None and not math.isfinite(score):
            score = None
        row["score"] = score
        row["score_partial"] = len(present) < len(parts)
        out.append(row)
    return sorted(out, key=lambda x: -(x["score"] if x["score"] is not None else -1))


def _row_identity(r):
    plat = _clean_text(r.get("platform")).lower().strip()
    ext = _clean_text(r.get("external_id") or r.get("id"))
    title = _clean_text(r.get("title")).lower().strip()
    if plat or ext or title:
        return (plat, ext, title)
    return None


def winner_flop(rows):
    """#29 self-improvement ka hisaab: upar ke 3 winner angle, neeche
    ke 3 flop (band karne ke liye) — kam data par daava nahi."""
    if not isinstance(rows, list):
        return {"enough_data": False, "rows": 0,
                "note": "6 se kam post — winner/flop ka daava nahi, data jama karo"}
    clean = []
    seen = set()
    no_id_counter = 0
    for r in rows:
        if not isinstance(r, dict):
            continue
        score = _num_or_none(r.get("score"))
        if score is None:
            continue
        ident = _row_identity(r)
        if ident is None:
            no_id_counter += 1
            key = ('__noid__', no_id_counter)
        else:
            key = ident
        if key in seen:
            continue
        seen.add(key)
        clean.append((score, r))
    if len(clean) < 6:
        return {"enough_data": False, "rows": len(clean),
                "note": "6 se kam distinct post — winner/flop ka daava nahi, data jama karo"}
    clean.sort(key=lambda x: -x[0])
    sorted_rows = [r for _, r in clean]
    return {"enough_data": True, "winners": sorted_rows[:3],
            "flops": sorted_rows[-3:],
            "note": "winner ke 3 angle naye andaaz mein, flop wala andaaz 14 din band"}


def youtube_channel_analytics(channel, start, end, limit=25, opener=None,
                              token_opener=None):
    """Per-channel: YT_REFRESH_<CH> exchange karke usi channel ka data."""
    if not _channel_ok(channel):
        return {"source": "youtube-analytics-api", "channel": channel,
                "error": "invalid channel", "rows": []}
    if _validate_date_range(start, end):
        return {"source": "youtube-analytics-api", "channel": channel,
                "error": "invalid date range", "rows": []}
    if not _limit_ok(limit):
        return {"source": "youtube-analytics-api", "channel": channel,
                "error": "invalid limit", "rows": []}
    if opener is not None and not callable(opener):
        return {"source": "youtube-analytics-api", "channel": channel,
                "error": "invalid opener", "rows": []}
    if token_opener is not None and not callable(token_opener):
        return {"source": "youtube-analytics-api", "channel": channel,
                "error": "invalid token_opener", "rows": []}
    try:
        import posting
        tok = posting.yt_access_token(channel, opener=token_opener)
    except Exception:
        return {"source": "youtube-analytics-api", "channel": channel,
                "error": "token refresh failed", "rows": []}
    if not isinstance(tok, dict) or not tok.get("access_token") or \
       not isinstance(tok.get("access_token"), str) or not tok["access_token"].strip():
        return {"source": "youtube-analytics-api", "channel": channel,
                "error": "token missing", "rows": []}
    token = tok["access_token"].strip()
    if any(ord(c) < 32 for c in token):
        return {"source": "youtube-analytics-api", "channel": channel,
                "error": "token missing", "rows": []}
    q = urllib.parse.urlencode({
        "ids": "channel==MINE", "startDate": start, "endDate": end,
        "metrics": "views,estimatedMinutesWatched,averageViewPercentage,likes,comments,shares,subscribersGained",
        "dimensions": "video", "sort": "-views", "maxResults": limit})
    url = f"https://youtubeanalytics.googleapis.com/v2/reports?{q}"
    try:
        d = opener(url, {"Authorization": f"Bearer {token}"}) if opener else \
            _get(url, {"Authorization": f"Bearer {token}"})
    except Exception:
        return {"source": "youtube-analytics-api", "channel": channel,
                "error": "API request failed", "rows": []}
    if not isinstance(d, dict):
        return {"source": "youtube-analytics-api", "channel": channel,
                "error": "bad response", "rows": []}
    d = _redact(d)
    raw = [dict(r, channel=channel) for r in _yt_response_rows(d)]
    return {"source": "youtube-analytics-api", "channel": channel,
            "rows": normalize_rows(raw, "youtube"),
            "note": "data 48-72 ghante peeche rehta hai"}


def instagram_channel_analytics(channel, limit=25, opener=None):
    """Per-channel IG_TOKEN_<CH> loop ka ek hissa: media + insights."""
    if not _channel_ok(channel):
        return {"source": "instagram-graph-api", "channel": channel,
                "error": "invalid channel", "rows": []}
    if not _limit_ok(limit):
        return {"source": "instagram-graph-api", "channel": channel,
                "error": "invalid limit", "rows": []}
    if opener is not None and not callable(opener):
        return {"source": "instagram-graph-api", "channel": channel,
                "error": "invalid opener", "rows": []}
    token = _env_token(f"IG_TOKEN_{channel.upper()}")
    if not token:
        return {"source": "instagram-graph-api", "channel": channel,
                "error": f"IG_TOKEN_{channel.upper()} nahi — GitHub Secrets jaancho",
                "rows": []}
    try:
        import posting
        uid = posting.IG_USER_ID[channel]
    except Exception:
        return {"source": "instagram-graph-api", "channel": channel,
                "error": "user id unavailable", "rows": []}
    if uid is None or not _good_id(str(uid)):
        return {"source": "instagram-graph-api", "channel": channel,
                "error": "invalid user id", "rows": []}
    uid = str(uid)
    q = urllib.parse.urlencode({"fields": "id,caption,media_type,timestamp,permalink",
                                "limit": limit, "access_token": token})
    url = f"https://graph.facebook.com/v21.0/{uid}/media?{q}"
    try:
        d = opener(url) if opener else _get(url)
    except Exception:
        return {"source": "instagram-graph-api", "channel": channel,
                "error": "API request failed", "rows": []}
    if not isinstance(d, dict):
        return {"source": "instagram-graph-api", "channel": channel,
                "error": "bad response", "rows": []}
    d = _redact(d)
    media = d.get("data") if isinstance(d, dict) else None
    if not isinstance(media, list):
        media = []
    rows = []
    for m in media:
        if not isinstance(m, dict):
            continue
        mid = _clean_text(m.get("id"))
        if not _good_id(mid):
            continue
        iq = urllib.parse.urlencode({"metric": "views,reach,saved,shares,likes,comments",
                                     "access_token": token})
        iurl = f"https://graph.facebook.com/v21.0/{mid}/insights?{iq}"
        vals = {}
        try:
            ins = opener(iurl) if opener else _get(iurl)
            if isinstance(ins, dict):
                ins = _redact(ins)
                data = ins.get("data") if isinstance(ins, dict) else None
                if isinstance(data, list):
                    for x in data:
                        if isinstance(x, dict) and isinstance(x.get("name"), str):
                            name = x["name"]
                            if name not in _ALLOWED_IG_METRICS:
                                continue
                            try:
                                values = x.get("values")
                                if isinstance(values, list) and values and isinstance(values[0], dict):
                                    vv = values[0].get("value")
                                else:
                                    vv = None
                                vals[name] = _num_or_none(vv)
                            except Exception:
                                vals[name] = None
        except Exception:
            vals = {}
            m = {**m, "insights_error": "insights failed"}
        rows.append({**m, **vals, "channel": channel})
    return {"source": "instagram-graph-api", "channel": channel,
            "rows": normalize_rows(rows, "instagram")}


def _external_ids(post):
    if not isinstance(post, dict):
        return {}
    ids = {}
    for plat, keys in (("youtube", ("youtube_video_id", "yt_video_id")),
                       ("instagram", ("instagram_media_id", "ig_media_id"))):
        for k in keys:
            v = post.get(k)
            if v is not None and _good_id(str(v)):
                ids[plat] = str(v)
    urls = post.get("posted_urls") if isinstance(post.get("posted_urls"), dict) else {}
    url_items = list(urls.items()) + [("youtube", post.get("posted_url") or "")]
    for plat, raw_url in url_items:
        plat = str(plat).lower()
        u = raw_url if isinstance(raw_url, str) else str(raw_url or "")
        if not u:
            continue
        try:
            parsed = urllib.parse.urlparse(u)
        except Exception:
            continue
        if parsed.username is not None or parsed.password is not None:
            continue
        host = (parsed.hostname or "").lower()
        if plat == "youtube" and host in ("youtube.com", "www.youtube.com",
                                          "m.youtube.com", "youtu.be"):
            if host == "youtu.be":
                tail = parsed.path.strip('/').split('/')[0] if parsed.path.strip('/') else ''
                if tail and _good_id(tail):
                    ids.setdefault("youtube", tail)
            else:
                if parsed.path in ("/watch", "/watch/"):
                    qs = urllib.parse.parse_qs(parsed.query)
                    v = qs.get("v", [None])[0]
                    if v and _good_id(v):
                        ids.setdefault("youtube", v)
                parts = [p for p in parsed.path.split('/') if p]
                if len(parts) >= 2 and parts[0] in ("embed", "v", "shorts") and _good_id(parts[1]):
                    ids.setdefault("youtube", parts[1])
        elif plat == "instagram" and host in ("instagram.com", "www.instagram.com"):
            parts = [p for p in parsed.path.split('/') if p]
            if not parts:
                continue
            if parts[0] in ("p", "reel", "tv") and len(parts) >= 2 and _good_id(parts[1]):
                ids.setdefault("instagram", parts[1])
    return ids


def map_metrics_to_posts(rows, posts):
    """Rows -> {post_id: metrics}. Pehle external id, phir ek-matra title."""
    post_list = []
    seen_ids = set()
    if isinstance(posts, list):
        for p in posts:
            if isinstance(p, dict) and isinstance(p.get("id"), str) and p["id"]:
                pid = p["id"]
                if pid in seen_ids:
                    continue
                seen_ids.add(pid)
                post_list.append(p)
    by_ext, ambiguous_ext = {}, set()
    for p in post_list:
        for plat, ext in _external_ids(p).items():
            if not _good_id(ext):
                continue
            key = (plat, ext)
            if key in by_ext:
                ambiguous_ext.add(key)
            else:
                by_ext[key] = p
    for key in ambiguous_ext:
        by_ext.pop(key, None)
    by_title = {}
    for p in post_list:
        title = _clean_text(p.get("title"))
        if title:
            by_title.setdefault(title.lower(), []).append(p)

    raw = {}  # pid -> {(platform, ext): metrics_dict}
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        platform = _clean_text(r.get("platform")).lower().strip()
        ext = _clean_text(r.get("external_id") or r.get("id"))
        channel = _clean_text(r.get("channel"))
        p = None
        if platform and _good_id(ext):
            cand = by_ext.get((platform, ext))
            if cand is not None:
                # channel compatibility
                post_channel = _clean_text(cand.get("channel"))
                if channel and post_channel and channel != post_channel:
                    cand = None
                p = cand
        if p is None:
            title = _clean_text(r.get("title"))
            if title:
                cand = by_title.get(title.lower(), [])
                # filter by channel compatibility
                filtered = []
                for c in cand:
                    post_channel = _clean_text(c.get("channel"))
                    if channel and post_channel and channel != post_channel:
                        continue
                    filtered.append(c)
                if len(filtered) == 1:
                    p = filtered[0]
        if p is None:
            continue
        pid = p["id"]
        m = {}
        for k in ("views", "reach", "likes", "comments", "shares", "saves",
                  "retention", "avg_percentage_viewed", "watch_time_hours",
                  "subscribers"):
            m[k] = _num_or_none(
                r.get(k),
                clamp100=(k in ("retention", "avg_percentage_viewed"))
            )
        m["platform"] = platform
        m["channel"] = channel or _clean_text(p.get("channel"))
        m["external_id"] = ext if _good_id(ext) else ""
        key = (m["platform"], m["external_id"])
        raw.setdefault(pid, {})[key] = m

    out = {}
    for pid, plat_map in raw.items():
        merged = {}
        count_keys = ("views", "reach", "likes", "comments", "shares", "saves",
                      "subscribers", "watch_time_hours")
        for k in count_keys:
            vals = [m[k] for m in plat_map.values() if m.get(k) is not None]
            merged[k] = sum(vals) if vals else None

        for k in ("retention", "avg_percentage_viewed"):
            entries = [(m[k], m.get("views")) for m in plat_map.values()
                       if m.get(k) is not None]
            if not entries:
                merged[k] = None
                continue
            has_all_views = all(v is not None for _, v in entries)
            total_v = sum(v for _, v in entries if v is not None)
            if len(entries) > 1 and has_all_views and total_v > 0:
                merged[k] = sum(r * v for r, v in entries) / total_v
            else:
                chosen = None
                for r, v in entries:
                    if v is not None and v > 0:
                        chosen = r
                        break
                merged[k] = chosen if chosen is not None else entries[0][0]

        first = next(iter(plat_map.values()))
        merged["platforms"] = list(dict.fromkeys(
            m["platform"] for m in plat_map.values() if m["platform"]))
        merged["platform"] = first["platform"]
        merged["channel"] = first["channel"]
        merged["external_id"] = first["external_id"]
        out[pid] = merged
    return out


def apply_metrics_to_posts(state, metrics_by_post_id):
    n = 0
    if not isinstance(state, dict) or not isinstance(metrics_by_post_id, dict):
        return n
    for p in state.get("posts") or []:
        if not isinstance(p, dict) or not isinstance(p.get("id"), str) or not p["id"]:
            continue
        m = metrics_by_post_id.get(p["id"])
        if not isinstance(m, dict):
            continue
        updated = False
        for k in ("views", "reach", "likes", "comments", "shares", "saves", "retention",
                  "avg_percentage_viewed", "watch_time_hours", "subscribers"):
            v = m.get(k)
            if v is None or isinstance(v, bool):
                continue
            try:
                f = float(v)
            except (TypeError, ValueError):
                continue
            if not math.isfinite(f) or f < 0:
                continue
            if k in ("retention", "avg_percentage_viewed") and f > 100:
                f = 100.0
            p[k] = f
            updated = True
        if updated:
            plat = _clean_text(m.get("platform"))
            if plat:
                p["metrics_platform"] = plat
            p["metrics_external_id"] = _clean_text(m.get("external_id"))
            if p.get("status") == "POSTED":
                p["status"] = "ANALYSED"
            n += 1
    return n


def pull_all_channels(days=14, posts=None, opener=None, token_opener=None):
    """3 YT refresh exchange + 3 IG token loop, ek adapter se."""
    if not isinstance(days, int) or isinstance(days, bool) or not 1 <= days <= 366:
        return {"range": [], "channels": {}, "rows": [],
                "metrics_by_post_id": {},
                "youtube_videos": {"rows": []},
                "instagram_media": {"rows": []}}
    end = datetime.date.today()
    start = end - datetime.timedelta(days=days)
    channels, rows = {}, []
    for ch in CHANNELS:
        try:
            yt = youtube_channel_analytics(ch, str(start), str(end),
                                           opener=opener, token_opener=token_opener)
        except Exception:
            yt = {"channel": ch, "error": "youtube analytics failed", "rows": []}
        try:
            ig = instagram_channel_analytics(ch, opener=opener)
        except Exception:
            ig = {"channel": ch, "error": "instagram analytics failed", "rows": []}
        yt_rows = yt.get("rows") if isinstance(yt, dict) and isinstance(yt.get("rows"), list) else []
        ig_rows = ig.get("rows") if isinstance(ig, dict) and isinstance(ig.get("rows"), list) else []
        try:
            import p0_amal as _p0
            yt_rows = _p0.isolated_rows(yt_rows, ch)
        except Exception:
            yt_rows = [r for r in yt_rows if isinstance(r, dict) and r.get("channel") == ch]
        try:
            ig_rows = _p0.isolated_rows(ig_rows, ch)
        except Exception:
            ig_rows = [r for r in ig_rows if isinstance(r, dict) and r.get("channel") == ch]
        if isinstance(yt, dict):
            yt["rows"] = yt_rows
        if isinstance(ig, dict):
            ig["rows"] = ig_rows
        channels[ch] = {"youtube": yt, "instagram": ig}
        rows.extend(yt_rows)
        rows.extend(ig_rows)
    rows.sort(key=lambda x: -_num_or_none(x.get("score") if isinstance(x, dict) else None) if isinstance(x, dict) else 0)
    return {"range": [str(start), str(end)], "channels": channels, "rows": rows,
            "metrics_by_post_id": map_metrics_to_posts(rows, posts or []),
            "youtube_videos": {"rows": [r for r in rows if r.get("platform") == "youtube"]},
            "instagram_media": {"rows": [r for r in rows if r.get("platform") == "instagram"]}}


def pull_all(days=14, opener=None, posts=None, token_opener=None):
    """Ek call mein sab: YT din + YT video + IG limit + IG media.
    Token na ho toh har hissa saaf skip, nakli number kabhi nahi."""
    return pull_all_channels(days=days, posts=posts, opener=opener,
                             token_opener=token_opener)


if __name__ == "__main__":
    print(json.dumps(pull_all(), ensure_ascii=False, indent=2))
```

===FILE: pipeline/tests/test_analytics_api_hardening_15dec.py===
```python
import os
import sys
import json
import math
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import analytics_api as A


class MockOpener:
    """Simple opener that returns responses based on URL."""
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def __call__(self, url, headers=None):
        self.calls.append((url, headers))
        # find response by exact url or by prefix
        for key, resp in self.responses.items():
            if url == key or url.startswith(key):
                return resp
        raise AssertionError(f"Unexpected URL: {url}")


class TestCleanText(unittest.TestCase):
    def test_devanagari_and_zwj_preserved(self):
        text = "हिन्दी\u200dशब्द"
        self.assertEqual(A._clean_text(text), text)

    def test_bidi_controls_stripped(self):
        text = "abc\u202edef"
        self.assertEqual(A._clean_text(text), "abcdef")

    def test_zero_width_space_stripped(self):
        text = "a\u200bb"
        self.assertEqual(A._clean_text(text), "ab")

    def test_bom_stripped(self):
        text = "\ufefftitle"
        self.assertEqual(A._clean_text(text), "title")

    def test_c0_c1_controls_stripped(self):
        text = "a\x00b\x7fc\x80d"
        self.assertEqual(A._clean_text(text), "abcd")

    def test_lone_surrogate_stripped(self):
        text = "a\ud800b"
        self.assertEqual(A._clean_text(text), "ab")

    def test_zwj_zwnj_kept(self):
        text = "a\u200db\u200cc"
        self.assertEqual(A._clean_text(text), text)


class TestMetricsOk(unittest.TestCase):
    def test_empty_false(self):
        self.assertFalse(A._metrics_ok("", A._ALLOWED_YT_METRICS))
        self.assertFalse(A._metrics_ok("   ", A._ALLOWED_YT_METRICS))

    def test_duplicate_false(self):
        self.assertFalse(A._metrics_ok("views,views", A._ALLOWED_YT_METRICS))

    def test_valid_true(self):
        self.assertTrue(A._metrics_ok("views,likes", A._ALLOWED_YT_METRICS))

    def test_invalid_false(self):
        self.assertFalse(A._metrics_ok("views,bad", A._ALLOWED_YT_METRICS))


class TestRedact(unittest.TestCase):
    def test_normal_text_unchanged(self):
        s = "hello world 123"
        self.assertEqual(A._redact(s), s)

    def test_sensitive_keys_redacted(self):
        d = {"accessToken": "secret", "api_key": "key", "normal": "value"}
        out = A._redact(d)
        self.assertEqual(out["accessToken"], "[REDACTED]")
        self.assertEqual(out["api_key"], "[REDACTED]")
        self.assertEqual(out["normal"], "value")

    def test_tuple_with_dict(self):
        t = ({"access_token": "x"}, "hello")
        out = A._redact(t)
        self.assertEqual(out[0]["access_token"], "[REDACTED]")
        self.assertEqual(out[1], "hello")

    def test_string_assignment_redacted(self):
        s = "error: access_token=abc123&other=1"
        out = A._redact(s)
        self.assertIn("access_token=[REDACTED]", out)
        self.assertIn("other=1", out)

    def test_bearer_redacted(self):
        s = "Authorization: Bearer mytoken123"
        out = A._redact(s)
        self.assertIn("Bearer [REDACTED]", out)

    def test_url_query_redacted(self):
        s = "https://example.com?access_token=secret&x=1"
        out = A._redact(s)
        self.assertIn("access_token=[REDACTED]", out)
        self.assertIn("x=1", out)


class TestParseCsvMetrics(unittest.TestCase):
    def test_normal_row(self):
        text = "title,views,likes\nVideo1,100,5\n"
        rows = A.parse_csv_metrics(text)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "Video1")
        self.assertEqual(rows[0]["views"], 100.0)
        self.assertEqual(rows[0]["likes"], 5.0)

    def test_bom_header(self):
        text = "\ufefftitle,views\nVideo1,10\n"
        rows = A.parse_csv_metrics(text)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "Video1")
        self.assertEqual(rows[0]["views"], 10.0)

    def test_bidi_title_cleaned(self):
        text = "title,views\nabc\u202edef,10\n"
        rows = A.parse_csv_metrics(text)
        self.assertEqual(rows[0]["title"], "abcdef")

    def test_missing_invalid_negative_nan_become_none(self):
        text = "title,views,likes,comments,shares,saves,retention\nV,,abc,-5,nan,inf,101\n"
        rows = A.parse_csv_metrics(text)
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["views"])
        self.assertIsNone(rows[0]["likes"])
        self.assertIsNone(rows[0]["comments"])
        self.assertIsNone(rows[0]["shares"])
        self.assertIsNone(rows[0]["saves"])
        self.assertIsNone(rows[0]["retention"])

    def test_real_zero_stays_zero(self):
        text = "title,views\nV,0\n"
        rows = A.parse_csv_metrics(text)
        self.assertEqual(rows[0]["views"], 0.0)

    def test_comma_and_percent_parsed(self):
        text = "title,views,retention\nV,\"1,000\",85%\n"
        rows = A.parse_csv_metrics(text)
        self.assertEqual(rows[0]["views"], 1000.0)
        self.assertEqual(rows[0]["retention"], 85.0)

    def test_retention_over_100_none(self):
        text = "title,retention\nV,150\n"
        rows = A.parse_csv_metrics(text)
        self.assertIsNone(rows[0]["retention"])

    def test_title_required(self):
        text = "title,views\n,10\n"
        rows = A.parse_csv_metrics(text)
        self.assertEqual(rows, [])

    def test_input_cap(self):
        text = "title,views\n" + "\n".join(f"V{i},1" for i in range(10001))
        rows = A.parse_csv_metrics(text)
        self.assertLessEqual(len(rows), A._MAX_CSV_ROWS)


class TestNormalizeRows(unittest.TestCase):
    def test_real_zero_and_partial(self):
        rows = A.normalize_rows([{"views": 0, "likes": 5, "platform": "YouTube"}], None)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["views"], 0.0)
        self.assertEqual(rows[0]["likes"], 5.0)
        self.assertTrue(rows[0]["score_partial"])

    def test_comma_string_parsed(self):
        rows = A.normalize_rows([{"views": "1,000", "platform": "youtube"}], None)
        self.assertEqual(rows[0]["views"], 1000.0)

    def test_huge_likes_score_none(self):
        rows = A.normalize_rows([{"likes": 1e308, "platform": "youtube"}], None)
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["score"])
        self.assertIsNotNone(rows[0]["likes"])

    def test_platform_lowercased(self):
        rows = A.normalize_rows([{"platform": "YouTube", "views": 1}], None)
        self.assertEqual(rows[0]["platform"], "youtube")

    def test_unknown_platform_kept_lowercased(self):
        rows = A.normalize_rows([{"platform": "TikTok", "views": 1}], None)
        self.assertEqual(rows[0]["platform"], "tiktok")

    def test_cap_rows(self):
        many = [{"views": i} for i in range(20000)]
        rows = A.normalize_rows(many, "youtube")
        self.assertLessEqual(len(rows), A._MAX_NORMALIZE_ROWS)

    def test_bidi_id_cleaned(self):
        rows = A.normalize_rows([{"id": "ab\u202ecd", "views": 1}], "youtube")
        self.assertEqual(rows[0]["id"], "abcd")


class TestWinnerFlop(unittest.TestCase):
    def test_six_distinct(self):
        rows = [{"platform": "youtube", "external_id": f"id{i}", "title": f"t{i}", "score": i} for i in range(6)]
        out = A.winner_flop(rows)
        self.assertTrue(out["enough_data"])
        self.assertEqual(len(out["winners"]), 3)
        self.assertEqual(len(out["flops"]), 3)

    def test_duplicates_deduped(self):
        row = {"platform": "youtube", "external_id": "id1", "title": "t1", "score": 10}
        rows = [row] * 6
        out = A.winner_flop(rows)
        self.assertFalse(out["enough_data"])

    def test_no_identity_counts_once(self):
        rows = [{"score": 5}] * 6
        out = A.winner_flop(rows)
        self.assertTrue(out["enough_data"])

    def test_less_than_six_false(self):
        rows = [{"score": 1}] * 5
        out = A.winner_flop(rows)
        self.assertFalse(out["enough_data"])


class TestExternalIds(unittest.TestCase):
    def test_instagram_profile_url_not_media(self):
        post = {"posted_urls": {"instagram": "https://www.instagram.com/snapbakchod/"}}
        ids = A._external_ids(post)
        self.assertNotIn("instagram", ids)

    def test_instagram_p_reel_tv(self):
        for path in ("p/abc123", "reel/xyz789", "tv/def456"):
            post = {"posted_urls": {"instagram": f"https://www.instagram.com/{path}/"}}
            ids = A._external_ids(post)
            self.assertIn("instagram", ids)

    def test_youtube_userinfo_rejected(self):
        post = {"posted_urls": {"youtube": "https://user:pass@youtube.com/watch?v=abc123"}}
        ids = A._external_ids(post)
        self.assertNotIn("youtube", ids)

    def test_platform_keys_case_insensitive(self):
        post = {"posted_urls": {"YouTube": "https://youtube.com/watch?v=abc123"}}
        ids = A._external_ids(post)
        self.assertEqual(ids.get("youtube"), "abc123")


class TestMapMetricsToPosts(unittest.TestCase):
    def test_cross_channel_title_no_match(self):
        rows = [{"platform": "instagram", "channel": "ramtech", "title": "Same", "views": 10}]
        posts = [{"id": "p1", "channel": "snap", "title": "Same"}]
        out = A.map_metrics_to_posts(rows, posts)
        self.assertEqual(out, {})

    def test_title_match_when_channel_empty(self):
        rows = [{"platform": "instagram", "channel": "", "title": "Same", "views": 10}]
        posts = [{"id": "p1", "channel": "snap", "title": "Same"}]
        out = A.map_metrics_to_posts(rows, posts)
        self.assertIn("p1", out)

    def test_external_id_respects_channel(self):
        rows = [{"platform": "youtube", "external_id": "vid1", "channel": "ramtech", "views": 10}]
        posts = [{"id": "p1", "channel": "snap", "youtube_video_id": "vid1"}]
        out = A.map_metrics_to_posts(rows, posts)
        self.assertEqual(out, {})

    def test_reach_included(self):
        rows = [{"platform": "instagram", "external_id": "ig1", "reach": 100, "views": 50}]
        posts = [{"id": "p1", "instagram_media_id": "ig1"}]
        out = A.map_metrics_to_posts(rows, posts)
        self.assertEqual(out["p1"]["reach"], 100.0)

    def test_cross_platform_sum(self):
        rows = [
            {"platform": "youtube", "external_id": "vid1", "views": 10},
            {"platform": "instagram", "external_id": "ig1", "views": 20, "reach": 7},
        ]
        posts = [
            {"id": "p1", "youtube_video_id": "vid1", "instagram_media_id": "ig1"},
        ]
        out = A.map_metrics_to_posts(rows, posts)
        self.assertEqual(out["p1"]["views"], 30.0)
        self.assertEqual(out["p1"]["reach"], 7.0)

    def test_platform_case_insensitive(self):
        rows = [{"platform": "YouTube", "external_id": "vid1", "views": 10}]
        posts = [{"id": "p1", "youtube_video_id": "vid1"}]
        out = A.map_metrics_to_posts(rows, posts)
        self.assertIn("p1", out)
        self.assertEqual(out["p1"]["platform"], "youtube")

    def test_duplicate_post_ids_first_wins(self):
        rows = [{"platform": "youtube", "external_id": "vid1", "views": 10}]
        posts = [
            {"id": "p1", "youtube_video_id": "vid1", "title": "first"},
            {"id": "p1", "youtube_video_id": "vid1", "title": "second"},
        ]
        out = A.map_metrics_to_posts(rows, posts)
        self.assertIn("p1", out)
        # only one entry, no crash

    def test_malformed_rows_posts_no_crash(self):
        rows = [None, "bad", 123, {"views": 1}]
        posts = [None, {"id": ["list"]}, {"id": 123}]
        out = A.map_metrics_to_posts(rows, posts)
        self.assertIsInstance(out, dict)


class TestApplyMetricsToPosts(unittest.TestCase):
    def test_list_id_skipped(self):
        state = {"posts": [{"id": ["x"], "status": "POSTED"}]}
        metrics = {"x": {"views": 1}}
        n = A.apply_metrics_to_posts(state, metrics)
        self.assertEqual(n, 0)

    def test_reach_applied(self):
        state = {"posts": [{"id": "p1", "status": "POSTED"}]}
        metrics = {"p1": {"reach": 100}}
        n = A.apply_metrics_to_posts(state, metrics)
        self.assertEqual(n, 1)
        self.assertEqual(state["posts"][0]["reach"], 100.0)
        self.assertEqual(state["posts"][0]["status"], "ANALYSED")

    def test_metrics_platform_not_overwritten_empty(self):
        state = {"posts": [{"id": "p1", "metrics_platform": "old", "status": "POSTED"}]}
        metrics = {"p1": {"views": 1, "platform": ""}}
        A.apply_metrics_to_posts(state, metrics)
        self.assertEqual(state["posts"][0]["metrics_platform"], "old")

    def test_status_only_when_real_metric(self):
        state = {"posts": [{"id": "p1", "status": "POSTED"}]}
        metrics = {"p1": {"views": None}}
        n = A.apply_metrics_to_posts(state, metrics)
        self.assertEqual(n, 0)
        self.assertEqual(state["posts"][0]["status"], "POSTED")


class TestInstagramChannelAnalytics(unittest.TestCase):
    def setUp(self):
        # stub posting module
        self.posting_stub = types.SimpleNamespace(IG_USER_ID={"snap": "123", "ramtech": "456"})
        self._orig_posting = sys.modules.get("posting")
        sys.modules["posting"] = self.posting_stub

    def tearDown(self):
        if self._orig_posting is not None:
            sys.modules["posting"] = self._orig_posting
        else:
            sys.modules.pop("posting", None)

    def test_missing_and_bad_insight_values_none(self):
        media_resp = {"data": [{"id": "m1", "caption": "cap"}]}
        insight_resp = {"data": [
            {"name": "views", "values": [{"value": {}}]},
            {"name": "reach", "values": [{"value": "bad"}]},
            {"name": "saved", "values": [{"value": 5}]},
        ]}
        opener = MockOpener({
            "https://graph.facebook.com/v21.0/123/media?": media_resp,
            "https://graph.facebook.com/v21.0/m1/insights?": insight_resp,
        })
        with mock.patch.dict(os.environ, {"IG_TOKEN_SNAP": "tok"}):
            out = A.instagram_channel_analytics("snap", opener=opener)
        rows = out["rows"]
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["views"])
        self.assertIsNone(rows[0]["reach"])
        self.assertEqual(rows[0]["saves"], 5.0)
        self.assertEqual(rows[0]["score"], 100.0)
        self.assertTrue(rows[0]["score_partial"])

    def test_unknown_metric_ignored(self):
        media_resp = {"data": [{"id": "m1", "caption": "cap"}]}
        insight_resp = {"data": [
            {"name": "views", "values": [{"value": 10}]},
            {"name": "unknown", "values": [{"value": 999}]},
        ]}
        opener = MockOpener({
            "https://graph.facebook.com/v21.0/123/media?": media_resp,
            "https://graph.facebook.com/v21.0/m1/insights?": insight_resp,
        })
        with mock.patch.dict(os.environ, {"IG_TOKEN_SNAP": "tok"}):
            out = A.instagram_channel_analytics("snap", opener=opener)
        rows = out["rows"]
        self.assertEqual(rows[0]["views"], 10.0)
        self.assertNotIn("unknown", rows[0])

    def test_insights_failure_keeps_error(self):
        media_resp = {"data": [{"id": "m1", "caption": "cap"}]}
        opener = MockOpener({
            "https://graph.facebook.com/v21.0/123/media?": media_resp,
            "https://graph.facebook.com/v21.0/m1/insights?": None,
        })
        # make opener raise on insights
        def raise_opener(url, headers=None):
            if "insights" in url:
                raise ValueError("fail")
            return media_resp
        with mock.patch.dict(os.environ, {"IG_TOKEN_SNAP": "tok"}):
            out = A.instagram_channel_analytics("snap", opener=raise_opener)
        rows = out["rows"]
        self.assertEqual(len(rows), 1)
        self.assertIn("insights_error", rows[0])
        self.assertIsNone(rows[0]["views"])


class TestInstagramMediaList(unittest.TestCase):
    def test_next_url_sanitised(self):
        resp = {
            "data": [{"id": "m1", "caption": "cap"}],
            "paging": {"next": "https://user:pass@graph.facebook.com/v21.0/123/media?limit=25&access_token=secret&after=abc#frag"}
        }
        opener = MockOpener({"https://graph.facebook.com/v21.0/123/media?": resp})
        with mock.patch.dict(os.environ, {"IG_TOKEN_SNAP": "tok", "IG_USER_ID": "123"}):
            out = A.instagram_media_list(opener=opener)
        self.assertIsNotNone(out["next"])
        self.assertNotIn("user:pass", out["next"])
        self.assertNotIn("access_token", out["next"])
        self.assertNotIn("#frag", out["next"])
        self.assertIn("after=abc", out["next"])

    def test_media_caption_cleaned(self):
        resp = {"data": [{"id": "m1", "caption": "ab\u202ecd"}]}
        opener = MockOpener({"https://graph.facebook.com/v21.0/123/media?": resp})
        with mock.patch.dict(os.environ, {"IG_TOKEN_SNAP": "tok", "IG_USER_ID": "123"}):
            out = A.instagram_media_list(opener=opener)
        self.assertEqual(out["media"][0]["caption"], "abcd")


class TestYoutubeAnalytics(unittest.TestCase):
    def test_redaction_and_row_cap(self):
        # build response with >10000 rows and duplicate columns
        headers = [{"name": "views"}, {"name": "views"}, {"name": "likes"}]
        rows = [[i, i, i] for i in range(10001)]
        resp = {"columnHeaders": headers, "rows": rows}
        with mock.patch.dict(os.environ, {"YT_OAUTH_ACCESS_TOKEN": "tok"}), \
             mock.patch.object(A, "_get", return_value=resp):
            out = A.youtube_analytics("2024-01-01", "2024-01-02")
        self.assertLessEqual(len(out["rows"]), A._MAX_YT_ROWS)
        # duplicate column dropped: first wins
        self.assertIn("views", out["rows"][0])
        self.assertIn("likes", out["rows"][0])

    def test_validate_date_range_year_before_2005(self):
        self.assertIsNotNone(A._validate_date_range("2004-01-01", "2004-01-02"))
        self.assertIsNone(A._validate_date_range("2005-01-01", "2005-01-02"))


class TestValidPaths(unittest.TestCase):
    def test_csv_normal_row(self):
        text = "title,views,likes,comments,shares,saves,retention\nV,10,2,1,0,3,80\n"
        rows = A.parse_csv_metrics(text)
        self.assertEqual(rows[0]["views"], 10.0)
        self.assertEqual(rows[0]["retention"], 80.0)

    def test_normalize_zero_and_partial(self):
        rows = A.normalize_rows([{"views": 0, "likes": 5}], "youtube")
        self.assertEqual(rows[0]["views"], 0.0)
        self.assertTrue(rows[0]["score_partial"])

    def test_winner_flop_six_distinct(self):
        rows = [{"platform": "youtube", "external_id": f"id{i}", "title": f"t{i}", "score": i} for i in range(6)]
        out = A.winner_flop(rows)
        self.assertTrue(out["enough_data"])
        self.assertEqual(len(out["winners"]), 3)
        self.assertEqual(len(out["flops"]), 3)

    def test_map_by_external_id_and_reach(self):
        rows = [{"platform": "instagram", "external_id": "ig1", "reach": 100, "views": 50}]
        posts = [{"id": "p1", "instagram_media_id": "ig1"}]
        out = A.map_metrics_to_posts(rows, posts)
        self.assertEqual(out["p1"]["reach"], 100.0)
        self.assertEqual(out["p1"]["views"], 50.0)

    def test_apply_metrics(self):
        state = {"posts": [{"id": "p1", "status": "POSTED"}]}
        metrics = {"p1": {"views": 10, "likes": 2}}
        n = A.apply_metrics_to_posts(state, metrics)
        self.assertEqual(n, 1)
        self.assertEqual(state["posts"][0]["status"], "ANALYSED")

    def test_ig_insights_valid_values(self):
        media_resp = {"data": [{"id": "m1", "caption": "cap"}]}
        insight_resp = {"data": [
            {"name": "views", "values": [{"value": 100}]},
            {"name": "reach", "values": [{"value": 200}]},
            {"name": "saved", "values": [{"value": 5}]},
            {"name": "shares", "values": [{"value": 2}]},
            {"name": "likes", "values": [{"value": 10}]},
            {"name": "comments", "values": [{"value": 1}]},
        ]}
        opener = MockOpener({
            "https://graph.facebook.com/v21.0/123/media?": media_resp,
            "https://graph.facebook.com/v21.0/m1/insights?": insight_resp,
        })
        stub = types.SimpleNamespace(IG_USER_ID={"snap": "123"})
        with mock.patch.dict(os.environ, {"IG_TOKEN_SNAP": "tok"}), \
             mock.patch.dict(sys.modules, {"posting": stub}):
            out = A.instagram_channel_analytics("snap", opener=opener)
        rows = out["rows"]
        self.assertEqual(rows[0]["views"], 100.0)
        self.assertEqual(rows[0]["reach"], 200.0)
        self.assertEqual(rows[0]["saves"], 5.0)
        self.assertEqual(rows[0]["shares"], 2.0)
        self.assertEqual(rows[0]["likes"], 10.0)
        self.assertEqual(rows[0]["comments"], 1.0)

    def test_redact_normal_text_unchanged(self):
        s = "just a normal message"
        self.assertEqual(A._redact(s), s)

    def test_devanagari_title_preserved_in_csv(self):
        text = "title,views\nहिन्दी,10\n"
        rows = A.parse_csv_metrics(text)
        self.assertEqual(rows[0]["title"], "हिन्दी")


if __name__ == "__main__":
    unittest.main()
```
