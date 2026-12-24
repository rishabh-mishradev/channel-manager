# Mercury draft — posting.py yt_access_token/yt_analytics/ig_insights/wiring_status gate (15 Dec 2026, 06:55 IST jaanch)

Status: DRAFT apply-ready, asal pipeline mein apply NAHI hua. Kuch post nahi hua, posting taale band.
Mercury kul 25,712 token (draft 9,853 + corrected 15,859).
Gap: chaaron bina gate ke the — opener non-callable (0/False) par asal network fallback, blank/whitespace env secret pass, opener exception/API error mein secret leak (IG token URL query mein jaata hai), non-dict response crash, blank/int access_token success, analytics mein galat date/error-payload par khaali rows success-jaisa, column/row malformed crash ya chup-chaap truncate, media_id path-injection ("123/../me"), error-payload par khaali data success-jaisa, wiring_status mein state non-dict crash aur whitespace secret present ginna.
Probe (asal posting.py copy par splice, stub opener, network zero): pehla draft 73/73 PASS, par review mein 6 chook — fromisoformat "20261201"/"2026-W01-1" bhi leta tha, isdigit Arabic/superscript digit leta tha, {"rows":123} par len() crash, row/column content mein access token leak, scrub tuple/dict-key chhodta tha, padded env secret redact nahi hota tha. Corrected draft 73/73 + extra 15/15 PASS.
Apply karte waqt: helpers _posting_* naye hain, kisi pichhle draft par nirbhar nahi. Agla gap: posting.py ke bache _request/_pending_block/posting_gate wrapper, phir posting.py poora gate-covered hoga.

```python
def _posting_redact(text, secrets):
    if not isinstance(text, str):
        return text
    for s in secrets:
        if s:
            text = text.replace(s, "[REDACTED]")
    return text

def _posting_env_nonempty(name):
    v = os.environ.get(name)
    if v is None:
        return None
    v = v.strip()
    return v if v else None

def _posting_all_secrets():
    secrets = []
    def add(v):
        if v is None:
            return
        stripped = v.strip() if isinstance(v, str) else v
        if stripped:
            secrets.append(stripped)
            if v != stripped:
                secrets.append(v)
    for c in CHANNELS:
        for prefix in ("YT_REFRESH_", "IG_TOKEN_"):
            add(os.environ.get(prefix + c.upper()))
    for name in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "YOUTUBE_API_KEY"):
        add(os.environ.get(name))
    return secrets

def _posting_scrub(obj, secrets):
    if isinstance(obj, dict):
        result = {}
        for k, v in obj.items():
            if k == "access_token":
                continue
            if isinstance(k, str):
                k = _posting_redact(k, secrets)
            result[k] = _posting_scrub(v, secrets)
        return result
    if isinstance(obj, list):
        return [_posting_scrub(item, secrets) for item in obj]
    if isinstance(obj, tuple):
        return [_posting_scrub(item, secrets) for item in obj]
    if isinstance(obj, str):
        return _posting_redact(obj, secrets)
    return obj

def _posting_valid_date_string(s):
    if not isinstance(s, str) or len(s) != 10:
        return False
    if s[4] != '-' or s[7] != '-':
        return False
    try:
        datetime.date.fromisoformat(s)
        return True
    except ValueError:
        return False

def yt_access_token(channel, opener=None):
    _check_channel(channel)
    if opener is not None and not callable(opener):
        return {"error": "opener callable nahi hai"}
    refresh = _posting_env_nonempty(f"YT_REFRESH_{channel.upper()}")
    cid = _posting_env_nonempty("GOOGLE_CLIENT_ID")
    secret = _posting_env_nonempty("GOOGLE_CLIENT_SECRET")
    if not (refresh and cid and secret):
        missing = []
        if not refresh:
            missing.append(f"YT_REFRESH_{channel.upper()}")
        if not cid:
            missing.append("GOOGLE_CLIENT_ID")
        if not secret:
            missing.append("GOOGLE_CLIENT_SECRET")
        return {"error": "/".join(missing) + " nahi — GitHub Secrets jaancho"}
    call = opener or _request
    secrets = [refresh, cid, secret] + _posting_all_secrets()
    try:
        d = call("https://oauth2.googleapis.com/token", data={
            "client_id": cid,
            "client_secret": secret,
            "refresh_token": refresh,
            "grant_type": "refresh_token",
        })
    except Exception as e:
        return {"error": _posting_redact(str(e), secrets)}
    if not isinstance(d, dict):
        return {"error": "YouTube token response galat hai"}
    tok = d.get("access_token")
    if not isinstance(tok, str) or not tok.strip():
        return {"error": "YouTube token refresh fail — dobara Allow karna pad sakta hai"}
    return {"access_token": tok.strip()}

def yt_analytics(channel, start, end, opener=None):
    _check_channel(channel)
    if not _posting_valid_date_string(start) or not _posting_valid_date_string(end):
        return {"source": "youtube-analytics-api", "channel": channel,
                "error": "start/end YYYY-MM-DD mein hona chahiye"}
    try:
        start_d = datetime.date.fromisoformat(start)
        end_d = datetime.date.fromisoformat(end)
    except ValueError:
        return {"source": "youtube-analytics-api", "channel": channel,
                "error": "start/end YYYY-MM-DD mein hona chahiye"}
    if start_d > end_d:
        return {"source": "youtube-analytics-api", "channel": channel,
                "error": "start end se baad nahi ho sakta"}
    if opener is not None and not callable(opener):
        return {"source": "youtube-analytics-api", "channel": channel,
                "error": "opener callable nahi hai"}
    tok = yt_access_token(channel, opener=opener)
    if "error" in tok:
        return {"source": "youtube-analytics-api", "channel": channel, **tok}
    q = urllib.parse.urlencode({
        "ids": "channel==MINE",
        "startDate": start,
        "endDate": end,
        "metrics": "views,estimatedMinutesWatched,averageViewPercentage,likes,comments,shares,subscribersGained",
        "dimensions": "video",
        "sort": "-views",
        "maxResults": 25,
    })
    call = opener or _request
    secrets = _posting_all_secrets() + [tok["access_token"]]
    try:
        d = call(f"https://youtubeanalytics.googleapis.com/v2/reports?{q}",
                 headers={"Authorization": f"Bearer {tok['access_token']}"})
    except Exception as e:
        return {"source": "youtube-analytics-api", "channel": channel,
                "error": _posting_redact(str(e), secrets)}
    if not isinstance(d, dict):
        return {"source": "youtube-analytics-api", "channel": channel,
                "error": "analytics response galat hai"}
    if "error" in d:
        return {"source": "youtube-analytics-api", "channel": channel,
                "error": _posting_redact(str(d["error"]), secrets)}
    has_cols = "columnHeaders" in d
    has_rows = "rows" in d
    cols = d.get("columnHeaders") if has_cols else None
    rows = d.get("rows") if has_rows else None
    if cols is not None and not isinstance(cols, list):
        return {"source": "youtube-analytics-api", "channel": channel,
                "error": "columnHeaders/rows list honi chahiye"}
    if rows is not None and not isinstance(rows, list):
        return {"source": "youtube-analytics-api", "channel": channel,
                "error": "columnHeaders/rows list honi chahiye"}
    if not has_cols and not has_rows:
        cols, rows = [], []
    elif not has_cols:
        if rows is not None and len(rows) > 0:
            return {"source": "youtube-analytics-api", "channel": channel,
                    "error": "rows hain par columnHeaders nahi"}
        cols = []
    elif not has_rows:
        if cols is not None and len(cols) > 0:
            return {"source": "youtube-analytics-api", "channel": channel,
                    "error": "columnHeaders hain par rows nahi"}
        rows = []
    if not isinstance(cols, list) or not isinstance(rows, list):
        return {"source": "youtube-analytics-api", "channel": channel,
                "error": "columnHeaders/rows list honi chahiye"}
    col_names = []
    for col in cols:
        if not isinstance(col, dict) or not isinstance(col.get("name"), str) or not col["name"].strip():
            return {"source": "youtube-analytics-api", "channel": channel,
                    "error": "columnHeaders galat hain"}
        name = col["name"].strip()
        if name in col_names:
            return {"source": "youtube-analytics-api", "channel": channel,
                    "error": "duplicate column name"}
        col_names.append(name)
    ncols = len(col_names)
    for row in rows:
        if not isinstance(row, (list, tuple)):
            return {"source": "youtube-analytics-api", "channel": channel,
                    "error": "row list/tuple honi chahiye"}
        if len(row) != ncols:
            return {"source": "youtube-analytics-api", "channel": channel,
                    "error": "row length column count se match nahi karti"}
        for val in row:
            if not isinstance(val, (str, int, float, bool, type(None))):
                return {"source": "youtube-analytics-api", "channel": channel,
                        "error": "row mein gair-mannzoor value"}
            if isinstance(val, float) and not val == val:  # NaN check
                return {"source": "youtube-analytics-api", "channel": channel,
                        "error": "NaN float"}
            if isinstance(val, float) and val in (float("inf"), float("-inf")):
                return {"source": "youtube-analytics-api", "channel": channel,
                        "error": "infinite float"}
    scrubbed_col_names = [_posting_redact(name, secrets) for name in col_names]
    parsed_rows = []
    for row in rows:
        parsed = {}
        for name, val in zip(scrubbed_col_names, row):
            if isinstance(val, str):
                val = _posting_redact(val, secrets)
            parsed[name] = val
        parsed_rows.append(parsed)
    return {"source": "youtube-analytics-api", "channel": channel,
            "rows": parsed_rows,
            "note": "data 48-72 ghante peeche rehta hai"}

def ig_insights(channel, media_id=None, opener=None):
    _check_channel(channel)
    if media_id is not None:
        if (not isinstance(media_id, str) or media_id == ''
                or not all('0' <= ch <= '9' for ch in media_id)):
            return {"source": "instagram-graph-api", "channel": channel,
                    "error": "media_id sirf digits ka string hona chahiye"}
    token = _posting_env_nonempty(f"IG_TOKEN_{channel.upper()}")
    if not token:
        return {"source": "instagram-graph-api", "channel": channel,
                "error": f"IG_TOKEN_{channel.upper()} nahi — GitHub Secrets jaancho"}
    if opener is not None and not callable(opener):
        return {"source": "instagram-graph-api", "channel": channel,
                "error": "opener callable nahi hai"}
    call = opener or _request
    secrets = _posting_all_secrets() + [token]
    if media_id:
        q = urllib.parse.urlencode({
            "metric": "views,reach,saved,shares,likes,comments",
            "access_token": token,
        })
        url = f"{GRAPH}/{media_id}/insights?{q}"
    else:
        uid = IG_USER_ID[channel]
        q = urllib.parse.urlencode({
            "fields": "id,caption,media_type,timestamp,permalink",
            "limit": 25,
            "access_token": token,
        })
        url = f"{GRAPH}/{uid}/media?{q}"
    try:
        d = call(url)
    except Exception as e:
        return {"source": "instagram-graph-api", "channel": channel,
                "error": _posting_redact(str(e), secrets)}
    if not isinstance(d, dict):
        return {"source": "instagram-graph-api", "channel": channel,
                "error": "Instagram API response galat hai"}
    if "error" in d:
        return {"source": "instagram-graph-api", "channel": channel,
                "error": _posting_redact(str(d["error"]), secrets)}
    data = d.get("data", [])
    if not isinstance(data, list):
        return {"source": "instagram-graph-api", "channel": channel,
                "error": "data list honi chahiye"}
    for item in data:
        if not isinstance(item, dict):
            return {"source": "instagram-graph-api", "channel": channel,
                    "error": "data mein saare items dict hone chahiye"}
    scrubbed = _posting_scrub(data, secrets)
    if media_id:
        return {"source": "instagram-graph-api", "channel": channel, "data": scrubbed}
    return {"source": "instagram-graph-api", "channel": channel, "media": scrubbed}

def wiring_status(state=None):
    names = ([f"YT_REFRESH_{c.upper()}" for c in CHANNELS]
             + ["GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "YOUTUBE_API_KEY"]
             + [f"IG_TOKEN_{c.upper()}" for c in CHANNELS])
    secrets_present = {}
    for n in names:
        v = os.environ.get(n)
        secrets_present[n] = bool(v and v.strip())
    if state is not None and not isinstance(state, dict):
        return {"secrets_present": secrets_present, "posting_allowed": False,
                "gate_note": "state dict nahi hai"}
    allowed = False
    why = "gate fail"
    try:
        result = posting_gate(state=state)
        if (isinstance(result, tuple) and len(result) == 2
                and isinstance(result[0], bool) and isinstance(result[1], str)):
            allowed, why = result
        else:
            why = "gate ne galat output diya"
    except Exception as e:
        secrets = _posting_all_secrets()
        why = "gate exception: " + _posting_redact(str(e), secrets)
    allowed = True if allowed is True else False
    return {"secrets_present": secrets_present, "posting_allowed": allowed, "gate_note": why}
```
