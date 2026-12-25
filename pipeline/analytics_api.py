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
ALLOWED_HOSTS = {"youtubeanalytics.googleapis.com", "graph.facebook.com",
                 "www.googleapis.com"}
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
        pass  # C49:PARSE-GUARD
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
            # Purana behaviour barkarar: score na ho toh maujood metric se
            # wahi wazan jo normalize_rows use karta hai; kuch na ho toh skip
            # (nakli zero-score nahi).
            parts = [(_num_or_none(r.get("views")), 1),
                     (_num_or_none(r.get("shares")), 20),
                     (_num_or_none(r.get("saves") if r.get("saves") is not None
                                   else r.get("saved")), 20),
                     (_num_or_none(r.get("comments")), 5)]
            present = [(v, w) for v, w in parts if v is not None]
            if not present:
                continue
            score = round(sum(v * w for v, w in present), 1)
            if not math.isfinite(score):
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
        tok = posting._yt_access_token(channel, opener=token_opener)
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
                continue  # invalid metric: nakli clamp-100 nahi, baaki raaston jaisa None/skip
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


def own_channel_metrics(opener=None, token_opener=None):
    """Kul subscriber/views/follower per channel — state.channel_metrics
    ke liye. YT: channels.list?mine=true usi refresh token se jo
    analytics use karta hai. IG: followers_count. Token/number na
    mile toh woh channel chhod do — nakli zero kabhi nahi."""
    out = {}
    for ch in CHANNELS:
        entry = {}
        try:
            import posting
            tok = posting._yt_access_token(ch, opener=token_opener)
            token = tok.get("access_token") if isinstance(tok, dict) else None
        except Exception:
            token = None
        if isinstance(token, str) and token.strip() \
                and not any(ord(c) < 32 for c in token):
            url = ("https://www.googleapis.com/youtube/v3/channels"
                   "?part=statistics,snippet&mine=true")
            try:
                d = opener(url, {"Authorization": f"Bearer {token}"}) \
                    if opener else _get(url, {"Authorization": f"Bearer {token}"})
                items = d.get("items") if isinstance(d, dict) else None
                stats = (items[0].get("statistics") or {}) \
                    if items and isinstance(items[0], dict) else {}
                if not stats.get("hiddenSubscriberCount"):
                    entry["subscribers"] = _num_or_none(
                        stats.get("subscriberCount"))
                entry["views"] = _num_or_none(stats.get("viewCount"))
                entry["videos"] = _num_or_none(stats.get("videoCount"))
                if items and isinstance(items[0], dict):
                    entry["channel_id"] = _clean_text(items[0].get("id"))
            except Exception:
                pass  # C49:OPTIONAL-FEATURE
        ig_token = _env_token(f"IG_TOKEN_{ch.upper()}")
        if ig_token:
            try:
                import posting
                uid = str(posting.IG_USER_ID[ch])
            except Exception:
                uid = ""
            if _good_id(uid):
                q = urllib.parse.urlencode(
                    {"fields": "followers_count,media_count",
                     "access_token": ig_token})
                try:
                    d = opener(f"https://graph.facebook.com/v21.0/{uid}?{q}") \
                        if opener else _get(
                            f"https://graph.facebook.com/v21.0/{uid}?{q}")
                    if isinstance(d, dict):
                        entry["ig_followers"] = _num_or_none(
                            d.get("followers_count"))
                        entry["ig_media"] = _num_or_none(d.get("media_count"))
                except Exception:
                    pass  # C49:OPTIONAL-FEATURE
        entry = {k: v for k, v in entry.items() if v is not None and v != ""}
        if entry:
            entry["updated_at"] = datetime.datetime.now(
                datetime.timezone.utc).isoformat()
            entry["source"] = "youtube-channels-list+instagram-graph"
            out[ch] = entry
    return out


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
    rows.sort(key=lambda x: -(_num_or_none(x.get("score")) if _num_or_none(x.get("score")) is not None else -1)
              if isinstance(x, dict) else 0)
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
