# Mercury Defect4 — analytics_api.py + guardrails.py gate (15 Dec 2026, 07:30 IST jaanch)

Gap: analytics — CSV non-str/nan/inf/negative, _get http/private/redirect/
bina-cap, token echo (opener exception/API payload), basic-format date,
metrics/limit/channel/media_id injection, opener non-callable par network
fallback, payload malformed crash, normalize bool/nan, winner_flop malformed,
duplicate external-id galat post map, evil-host URL id, apply nan/str metric,
pull days malformed/p0 failure. Guardrails — approved=1/"yes" pass,
unknown channel/platform/cap par unlimited, kill-switch "maybe" off,
corrupt/negative-count ledger reset hokar cap bypass, symlink ledger,
malformed now crash, predictable tmp.

Mercury kul 89,658 token (38,020 length-kata pehla + 17,216 length-khaali
guardrails + 31,080 guardrails + 3,342 corrected micro): pehla probe
33/38 — basic date 20261201 pass, approved=1/"yes" pass (2 asal chook;
reversed/limit fail probe ki calls-list wajah se the). Corrected micro
(strict date regex + approved is not True) ke baad Muse probe 38/38 PASS
(stub posting/brand_bible/p0_amal ke saath; secret leak kahin nahi).

Apply notes: neeche ke dono block pipeline/analytics_api.py aur
pipeline/guardrails.py ki poori jagah (interface wahi; guardrails mein
self.broken naya attribute). Asal pipeline mein apply abhi NAHI. Kuch
post nahi hua, posting taale band. Agla gap supabase_sync/storage_archive
dekhna hai.

### FILE: analytics_api.py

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
ALLOWED_HOSTS = {"youtubeanalytics.googleapis.com", "graph.facebook.com"}
CHANNELS = ("snap", "ramtech", "editing")
_ALLOWED_YT_METRICS = {"views","estimatedMinutesWatched","likes","comments",
                       "shares","subscribersGained","averageViewPercentage"}
_ALLOWED_IG_METRICS = {"views","reach","saved","shares","likes","comments"}
_RE_ID = re.compile(r'^[A-Za-z0-9_-]{1,64}$')


def _clean_text(value, max_len=_MAX_TITLE_LEN):
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value)
    value = re.sub(r'[\x00-\x1f\x7f]', '', value).strip()
    if max_len and len(value) > max_len:
        value = value[:max_len]
    return value


def _to_finite_nonneg(value, default=0.0, clamp100=False):
    if isinstance(value, bool):
        return default
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(v) or v < 0:
        return default
    if clamp100 and v > 100:
        v = 100.0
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
    if sd > ed:
        return "start after end"
    if (ed - sd).days > 366:
        return "range too long"
    return None


def _metrics_ok(metrics, allowed):
    if not isinstance(metrics, str):
        return False
    return all(m.strip() in allowed for m in metrics.split(',') if m.strip())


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


_SENSITIVE_KEYS = {"access_token","token","authorization","refresh_token",
                    "client_secret","password","secret"}

def _redact(obj):
    if isinstance(obj, dict):
        return {k: ("[REDACTED]" if isinstance(k, str) and k.lower() in _SENSITIVE_KEYS
                    else _redact(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_redact(x) for x in obj]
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
                    if low.get(n) is not None and low[n] != "":
                        try:
                            parsed = float(low[n].replace(",", "").replace("%", ""))
                        except ValueError:
                            continue
                        if not math.isfinite(parsed) or parsed < 0:
                            continue
                        if clamp100:
                            parsed = min(parsed, 100.0)
                        return parsed
                return 0.0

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
    cols = []
    headers = d.get("columnHeaders") if isinstance(d, dict) else None
    if isinstance(headers, list):
        for c in headers:
            if isinstance(c, dict) and isinstance(c.get("name"), str):
                cols.append(c["name"])
    rows = []
    raw = d.get("rows") if isinstance(d, dict) else None
    if isinstance(raw, list):
        for r in raw:
            if isinstance(r, list) and len(r) == len(cols):
                rows.append(dict(zip(cols, r)))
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
    next_url = None
    paging = d.get("paging") if isinstance(d, dict) else None
    if isinstance(paging, dict) and isinstance(paging.get("next"), str):
        nxt = paging["next"]
        try:
            pu = urllib.parse.urlparse(nxt)
            if (pu.scheme == "https" and pu.hostname == "graph.facebook.com"
                    and pu.port in (None, 443)):
                qs = urllib.parse.parse_qs(pu.query, keep_blank_values=True)
                qs.pop("access_token", None)
                next_url = urllib.parse.urlunparse(
                    (pu.scheme, pu.netloc, pu.path, pu.params,
                     urllib.parse.urlencode(qs, doseq=True), pu.fragment))
        except Exception:
            next_url = None
    return {"source": "instagram-graph-api", "media": media, "next": next_url}


def normalize_rows(rows, platform):
    """Alag-alag API ke number ek hi shape mein: views/likes/comments/
    shares/saves/retention + score (shares/saves ko zyada wazan)."""
    if not isinstance(rows, list):
        return []
    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        plat = _clean_text(platform if platform is not None else r.get("platform"))
        channel = _clean_text(r.get("channel"))
        vid = _clean_text(r.get("video") or r.get("id"))
        title = _clean_text(r.get("title") or r.get("caption"))
        views = _to_finite_nonneg(r.get("views") if r.get("views") is not None else r.get("reach"))
        likes = _to_finite_nonneg(r.get("likes"))
        comments = _to_finite_nonneg(r.get("comments"))
        shares = _to_finite_nonneg(r.get("shares"))
        saves = _to_finite_nonneg(r.get("saves") if r.get("saves") is not None else r.get("saved"))
        retention = _to_finite_nonneg(r.get("retention"), clamp100=True)
        avg = _to_finite_nonneg(
            r.get("avg_percentage_viewed") if r.get("avg_percentage_viewed") is not None
            else r.get("averageViewPercentage") if r.get("averageViewPercentage") is not None
            else r.get("average percentage viewed"), clamp100=True)
        wth = _to_finite_nonneg(r.get("watch_time_hours"))
        est = r.get("estimatedMinutesWatched")
        if est is not None:
            est = _to_finite_nonneg(est)
            if wth == 0 and est > 0:
                wth = est / 60.0
        subs = _to_finite_nonneg(
            r.get("subscribers") if r.get("subscribers") is not None else r.get("subscribersGained"))
        row = {"platform": plat, "channel": channel, "id": vid,
               "external_id": vid, "title": title,
               "views": views, "likes": likes, "comments": comments,
               "shares": shares, "saves": saves,
               "retention": retention, "avg_percentage_viewed": avg,
               "watch_time_hours": wth, "subscribers": subs}
        score = round(views + 20 * shares + 20 * saves + 5 * comments, 1)
        if not math.isfinite(score):
            score = 0.0
        row["score"] = score
        out.append(row)
    return sorted(out, key=lambda x: -x["score"])


def winner_flop(rows):
    """#29 self-improvement ka hisaab: upar ke 3 winner angle, neeche
    ke 3 flop (band karne ke liye) — kam data par daava nahi."""
    if not isinstance(rows, list):
        return {"enough_data": False, "rows": 0,
                "note": "6 se kam post — winner/flop ka daava nahi, data jama karo"}
    clean = []
    for r in rows:
        if isinstance(r, dict) and "score" in r:
            score = _to_finite_nonneg(r.get("score"))
            clean.append((score, r))
    if len(clean) < 6:
        plat = ""
        for r in rows:
            if isinstance(r, dict) and r.get("platform"):
                plat = r["platform"]
                break
        clean = [(r["score"], r) for r in normalize_rows(rows, plat)]
    clean.sort(key=lambda x: -x[0])
    sorted_rows = [r for _, r in clean]
    if len(sorted_rows) < 6:
        return {"enough_data": False, "rows": len(sorted_rows),
                "note": "6 se kam post — winner/flop ka daava nahi, data jama karo"}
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
                            vv = 0
                            try:
                                values = x.get("values")
                                if isinstance(values, list) and values and isinstance(values[0], dict):
                                    vv = values[0].get("value", 0)
                                vv = _to_finite_nonneg(vv)
                            except Exception:
                                vv = 0
                            vals[x["name"]] = vv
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
        u = raw_url if isinstance(raw_url, str) else str(raw_url or "")
        if not u:
            continue
        try:
            parsed = urllib.parse.urlparse(u)
        except Exception:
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
            elif _good_id(parts[-1]):
                ids.setdefault("instagram", parts[-1])
    return ids


def map_metrics_to_posts(rows, posts):
    """Rows -> {post_id: metrics}. Pehle external id, phir ek-matra title."""
    post_list = []
    if isinstance(posts, list):
        for p in posts:
            if isinstance(p, dict) and isinstance(p.get("id"), str) and p["id"]:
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
    out = {}
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        platform = _clean_text(r.get("platform"))
        ext = _clean_text(r.get("external_id") or r.get("id"))
        p = None
        if platform and _good_id(ext):
            p = by_ext.get((platform, ext))
        if p is None:
            title = _clean_text(r.get("title"))
            if title:
                cand = by_title.get(title.lower(), [])
                if len(cand) == 1:
                    p = cand[0]
        if p is None:
            continue
        m = {}
        for k in ("views", "likes", "comments", "shares", "saves",
                  "retention", "avg_percentage_viewed", "watch_time_hours",
                  "subscribers"):
            m[k] = _to_finite_nonneg(r.get(k))
        m["platform"] = platform or ""
        m["channel"] = _clean_text(r.get("channel")) or _clean_text(p.get("channel"))
        m["external_id"] = ext if _good_id(ext) else ""
        pid = p["id"]
        prev = out.get(pid)
        if prev:
            for k in ("views", "likes", "comments", "shares", "saves", "subscribers"):
                m[k] = _to_finite_nonneg(prev.get(k)) + _to_finite_nonneg(m.get(k))
            m["retention"] = prev.get("retention") or m.get("retention") or 0
            m["avg_percentage_viewed"] = prev.get("avg_percentage_viewed") or m.get("avg_percentage_viewed") or 0
        out[pid] = m
    return out


def apply_metrics_to_posts(state, metrics_by_post_id):
    n = 0
    if not isinstance(state, dict) or not isinstance(metrics_by_post_id, dict):
        return n
    for p in state.get("posts") or []:
        if not isinstance(p, dict) or not p.get("id"):
            continue
        m = metrics_by_post_id.get(p["id"])
        if not isinstance(m, dict):
            continue
        updated = False
        for k in ("views", "likes", "comments", "shares", "saves", "retention",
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
            p[k] = f
            updated = True
        if updated:
            p["metrics_platform"] = _clean_text(m.get("platform"))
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
    rows.sort(key=lambda x: -_to_finite_nonneg(x.get("score") if isinstance(x, dict) else None))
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

### FILE: guardrails.py

```python
"""#31 Daily cap + kill switch + approval lock — publish ka darwaza."""

import collections.abc
import datetime
import json
import os
import tempfile
import unicodedata

from brand_bible import channel_brand

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

VALID_CHANNELS = ("snap", "ramtech", "editing")
VALID_PLATFORMS = ("youtube", "instagram")
SENTINEL = 10**9
MAX_LOG_SIZE = 1000
MAX_TITLE_LEN = 300
MAX_FILE_SIZE = 5 * 1024 * 1024

KILL_ON_VALUES = ("1", "true", "yes", "on")


def _today_ist(now=None):
    """Return today's date in IST as ISO string.

    Naive datetimes are assumed to be IST; aware ones are converted.
    Malformed values (str, int, etc.) raise ValueError.
    """
    if now is None:
        now = datetime.datetime.now(IST)
    if not isinstance(now, datetime.datetime):
        raise ValueError("now must be a datetime instance")
    if now.tzinfo is None:
        now = now.replace(tzinfo=IST)
    return now.astimezone(IST).date().isoformat()


def kill_switch_on(kill_file=None, env=None):
    """Check whether the kill switch is active (fail-closed).

    Returns (bool, reason). If the switch is on, the reason is generic and
    does not expose the underlying file path.
    """
    if env is None:
        env = os.environ
    if not isinstance(env, collections.abc.Mapping):
        env = {}

    sw = env.get("PUBLISH_KILL_SWITCH", "")
    if isinstance(sw, str):
        stripped = sw.strip().lower()
        if stripped in KILL_ON_VALUES:
            return True, "kill switch enabled via env"
        if stripped:
            return True, "kill switch unrecognized value (fail-closed)"
    elif sw is not None and sw != "":
        return True, "kill switch unrecognized value (fail-closed)"

    kf = kill_file if kill_file is not None else env.get("PUBLISH_KILL_FILE")
    if kf is not None and isinstance(kf, str) and kf.strip():
        try:
            if os.path.exists(kf.strip()):
                return True, "kill file present"
        except Exception:
            return True, "kill file existence check failed"

    return False, ""


class PublishLedger:
    """Stores daily publish counts and log, with fail-closed validation."""

    def __init__(self, path):
        if not isinstance(path, str) or not path.strip():
            raise ValueError("path must be a non-blank string")
        self.path = path
        self.broken = False
        self.data = {"counts": {}, "log": []}

        if os.path.islink(path):
            self.broken = True
            return

        if not os.path.exists(path):
            return

        if not os.path.isfile(path):
            self.broken = True
            return

        try:
            if os.path.getsize(path) > MAX_FILE_SIZE:
                self.broken = True
                return
        except OSError:
            self.broken = True
            return

        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            self.broken = True
            return

        if not isinstance(data, dict):
            self.broken = True
            return

        counts = data.get("counts")
        log = data.get("log")

        if not isinstance(counts, dict):
            self.broken = True
            return

        for val in counts.values():
            if isinstance(val, bool) or not isinstance(val, int) or val < 0:
                self.broken = True
                return

        if not isinstance(log, list):
            self.broken = True
            return

        for entry in log:
            if not isinstance(entry, dict):
                self.broken = True
                return

        self.data = data

    def _save(self):
        """Atomically write ledger to disk.

        Uses tempfile.mkstemp + fsync + os.replace. Refuses to write
        through a symlink; cleans up temp file on failure.
        """
        if os.path.islink(self.path):
            raise PermissionError("refusing to write through symlink")

        directory = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(directory, exist_ok=True)

        fd, tmp_path = tempfile.mkstemp(
            dir=directory, prefix=".ledger-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, self.path)
        except BaseException:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise

    def count_today(self, channel, platform, now=None):
        """Return count for channel+platform today.

        Returns SENTINEL (10**9) on broken ledger, invalid channel/platform,
        malformed now, or malformed stored count. Missing key -> 0.
        """
        if self.broken:
            return SENTINEL
        if channel not in VALID_CHANNELS or platform not in VALID_PLATFORMS:
            return SENTINEL
        try:
            key = f"{_today_ist(now)}:{channel}:{platform}"
        except ValueError:
            return SENTINEL

        val = self.data["counts"].get(key)
        if val is None:
            return 0
        if isinstance(val, bool) or not isinstance(val, int) or val < 0:
            return SENTINEL
        return val

    def can_publish(self, channel, platform, approved=False, kill_file=None,
                    env=None, now=None):
        """Evaluate whether publishing is allowed (fail-closed)."""
        reasons = []

        if self.broken:
            reasons.append("ledger broken")

        killed, why = kill_switch_on(kill_file, env)
        if killed:
            reasons.append(f"kill switch active: {why}")

        if channel not in VALID_CHANNELS:
            reasons.append(f"unknown channel: {channel}")
        if platform not in VALID_PLATFORMS:
            reasons.append(f"unknown platform: {platform}")

        try:
            date_ist = _today_ist(now)
        except ValueError:
            reasons.append("invalid timestamp")
            date_ist = None

        brand = None
        try:
            brand = channel_brand(channel)
        except Exception:
            reasons.append(f"brand lookup failed for {channel}")

        cap = None
        if brand is not None and not isinstance(brand, dict):
            reasons.append(f"brand config invalid for {channel}")
            brand = None
        if brand is not None:
            dc = brand.get("daily_cap", {})
            if isinstance(dc, dict):
                cap = dc.get(platform)
            else:
                reasons.append(f"daily_cap invalid for {channel}")

        cap_valid = (
            isinstance(cap, int) and not isinstance(cap, bool) and cap >= 0
        )
        if not cap_valid:
            reasons.append(f"cap invalid for {channel}/{platform}")
            cap = None

        used = self.count_today(channel, platform, now)

        if cap_valid and used >= cap:
            reasons.append(
                f"daily cap reached: {channel}/{platform} {used}/{cap}")

        if approved is not True:
            reasons.append("approval required from Rishabh")

        return {
            "ok": not reasons,
            "reasons": reasons,
            "used_today": used,
            "cap": cap,
            "date_ist": date_ist,
        }

    def record_publish(self, channel, platform, title="", now=None):
        """Record a publish. Raises ValueError on invalid state/params.

        Atomic save; rolls back in-memory data on save failure.
        """
        if self.broken:
            raise ValueError("cannot record on broken ledger")
        if channel not in VALID_CHANNELS:
            raise ValueError(f"invalid channel: {channel}")
        if platform not in VALID_PLATFORMS:
            raise ValueError(f"invalid platform: {platform}")

        try:
            d = _today_ist(now)
        except ValueError:
            raise ValueError("invalid now parameter") from None

        if not isinstance(title, str):
            try:
                title = str(title)
            except Exception:
                title = ""
        title = "".join(ch for ch in title if unicodedata.category(ch) != "Cc")
        title = title[:MAX_TITLE_LEN]

        key = f"{d}:{channel}:{platform}"
        old_counts = dict(self.data["counts"])
        old_log = list(self.data["log"])

        old_count = old_counts.get(key, 0)
        self.data["counts"][key] = old_count + 1
        self.data["log"] = old_log + [
            {"date_ist": d, "channel": channel, "platform": platform,
             "title": title}
        ]
        if len(self.data["log"]) > MAX_LOG_SIZE:
            self.data["log"] = self.data["log"][-MAX_LOG_SIZE:]

        try:
            self._save()
        except BaseException:
            self.data["counts"] = old_counts
            self.data["log"] = old_log
            raise

        return self.data["counts"][key]
```
