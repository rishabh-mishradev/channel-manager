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
import csv, io, json, os, urllib.parse, urllib.request

def parse_csv_metrics(text):
    """Studio/IG export CSV -> [{title,views,likes,comments,shares,saves,retention}]"""
    rows = []
    for row in csv.DictReader(io.StringIO(text)):
        low = { (k or "").strip().lower(): (v or "").strip() for k, v in row.items() }
        title = low.get("title") or low.get("video title") or low.get("caption") or ""
        if not title:
            continue
        def num(*names):
            for n in names:
                if low.get(n):
                    try: return float(low[n].replace(",", "").replace("%", ""))
                    except ValueError: pass
            return 0
        rows.append({"title": title, "views": num("views"),
                     "likes": num("likes"), "comments": num("comments"),
                     "shares": num("shares"), "saves": num("saves"),
                     # retention (pehle-3s) aur avg % viewed alag hain
                     "retention": num("retention"),
                     "avg_percentage_viewed": num(
                         "average percentage viewed (%)",
                         "average percentage viewed",
                         "avg_percentage_viewed")})
    return rows

def _get(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())

def youtube_analytics(start, end, metrics="views,estimatedMinutesWatched,likes,comments,shares,subscribersGained"):
    token = os.environ.get("YT_OAUTH_ACCESS_TOKEN")
    if not token:
        return {"source": "youtube-analytics-api", "error": "YT_OAUTH_ACCESS_TOKEN nahi — CSV import chalega, OAuth baaki"}
    q = urllib.parse.urlencode({"ids": "channel==MINE", "startDate": start,
                                "endDate": end, "metrics": metrics, "dimensions": "day", "sort": "day"})
    d = _get(f"https://youtubeanalytics.googleapis.com/v2/reports?{q}",
             {"Authorization": f"Bearer {token}"})
    cols = [c["name"] for c in d.get("columnHeaders", [])]
    return {"source": "youtube-analytics-api",
            "rows": [dict(zip(cols, r)) for r in d.get("rows", [])],
            "note": "data 48-72 ghante peeche rehta hai"}

def _ig_env(channel="snap"):
    """Token/uid asal secret naamo se (IG_TOKEN_SNAP aadi) — purane
    IG_ACCESS_TOKEN/IG_USER_ID naam par manual CSV par girna band
    (manual-dependency audit, 14 Dec). Uid posting.py ke verified
    map se."""
    token = (os.environ.get(f"IG_TOKEN_{channel.upper()}")
             or os.environ.get("IG_ACCESS_TOKEN"))
    uid = os.environ.get("IG_USER_ID")
    if not uid:
        try:
            import posting
            uid = posting.IG_USER_ID.get(channel)
        except Exception:
            uid = None
    return token, uid

def instagram_insights(media_id, metrics="views,reach,saved,shares,likes,comments"):
    token, _uid = _ig_env()
    if not token:
        return {"source": "instagram-graph-api", "error": "IG_TOKEN_SNAP secret nahi — token baaki"}
    q = urllib.parse.urlencode({"metric": metrics, "access_token": token})
    return {"source": "instagram-graph-api",
            "data": _get(f"https://graph.facebook.com/v21.0/{media_id}/insights?{q}").get("data", [])}

def instagram_publishing_limit():
    token, uid = _ig_env()
    if not token or not uid:
        return {"error": "IG token/user id nahi — limit endpoint se jaanch baaki, andaza nahi lagayenge"}
    q = urllib.parse.urlencode({"access_token": token})
    return _get(f"https://graph.facebook.com/v21.0/{uid}/content_publishing_limit?{q}")

# ---- #28 poora puller: per-video, IG media list, normalize, winner/flop ----

def youtube_video_analytics(start, end, limit=25, opener=None):
    """Har video ka hisaab (dimensions=video) — winner DNA yahi se."""
    token = os.environ.get("YT_OAUTH_ACCESS_TOKEN")
    if not token:
        return {"source": "youtube-analytics-api",
                "error": "YT_OAUTH_ACCESS_TOKEN nahi — OAuth Rishabh ka kaam (#07/#08)"}
    q = urllib.parse.urlencode({
        "ids": "channel==MINE", "startDate": start, "endDate": end,
        "metrics": "views,estimatedMinutesWatched,averageViewPercentage,likes,comments,shares,subscribersGained",
        "dimensions": "video", "sort": "-views", "maxResults": limit})
    url = f"https://youtubeanalytics.googleapis.com/v2/reports?{q}"
    d = opener(url, {"Authorization": f"Bearer {token}"}) if opener else \
        _get(url, {"Authorization": f"Bearer {token}"})
    cols = [c["name"] for c in d.get("columnHeaders", [])]
    rows = [dict(zip(cols, r)) for r in d.get("rows", [])]
    return {"source": "youtube-analytics-api", "rows": normalize_rows(rows, "youtube"),
            "note": "data 48-72 ghante peeche rehta hai"}

def instagram_media_list(limit=25, opener=None):
    """IG media list + har media ke insights ka raasta (token ho tab)."""
    token, uid = _ig_env()
    if not token or not uid:
        return {"source": "instagram-graph-api",
                "error": "IG_TOKEN_SNAP secret nahi — GitHub Secrets jaancho"}
    q = urllib.parse.urlencode({"fields": "id,caption,media_type,timestamp,permalink",
                                "limit": limit, "access_token": token})
    url = f"https://graph.facebook.com/v21.0/{uid}/media?{q}"
    d = opener(url) if opener else _get(url)
    return {"source": "instagram-graph-api", "media": d.get("data", []),
            "next": (d.get("paging") or {}).get("next")}

def normalize_rows(rows, platform):
    """Alag-alag API ke number ek hi shape mein: views/likes/comments/
    shares/saves/retention + score (shares/saves ko zyada wazan)."""
    out = []
    for r in rows or []:
        def n(*names):
            for name in names:
                if r.get(name) is not None:
                    try:
                        return float(r[name])
                    except (TypeError, ValueError):
                        pass
            return 0.0
        views = n("views", "reach")
        row = {"platform": platform, "channel": r.get("channel") or "",
               "id": r.get("video") or r.get("id") or "",
               "external_id": r.get("video") or r.get("id") or "",
               "title": r.get("title") or r.get("caption") or "",
               "views": views, "likes": n("likes"), "comments": n("comments"),
               "shares": n("shares"), "saves": n("saves", "saved"),
               "retention": n("retention"),
               "avg_percentage_viewed": n("avg_percentage_viewed",
                                           "averageViewPercentage",
                                           "average percentage viewed"),
               "watch_time_hours": n("watch_time_hours") or
                   (n("estimatedMinutesWatched") / 60 if r.get("estimatedMinutesWatched") is not None else 0),
               "subscribers": n("subscribers", "subscribersGained")}
        row["score"] = round(views + 20 * row["shares"] + 20 * row["saves"]
                             + 5 * row["comments"], 1)
        out.append(row)
    return sorted(out, key=lambda x: -x["score"])

def winner_flop(rows):
    """#29 self-improvement ka hisaab: upar ke 3 winner angle, neeche
    ke 3 flop (band karne ke liye) — kam data par daava nahi."""
    rows = normalize_rows(rows, rows[0].get("platform", "?")) if rows and "score" not in rows[0] else sorted(rows or [], key=lambda x: -x.get("score", 0))
    if len(rows) < 6:
        return {"enough_data": False, "rows": len(rows),
                "note": "6 se kam post — winner/flop ka daava nahi, data jama karo"}
    return {"enough_data": True, "winners": rows[:3], "flops": rows[-3:],
            "note": "winner ke 3 angle naye andaaz mein, flop wala andaaz 14 din band"}

CHANNELS = ("snap", "ramtech", "editing")

def youtube_channel_analytics(channel, start, end, limit=25, opener=None,
                              token_opener=None):
    """Per-channel: YT_REFRESH_<CH> exchange karke usi channel ka data."""
    import posting
    tok = posting.yt_access_token(channel, opener=token_opener)
    if "error" in tok:
        return {"source": "youtube-analytics-api", "channel": channel, **tok, "rows": []}
    q = urllib.parse.urlencode({
        "ids": "channel==MINE", "startDate": start, "endDate": end,
        "metrics": "views,estimatedMinutesWatched,averageViewPercentage,likes,comments,shares,subscribersGained",
        "dimensions": "video", "sort": "-views", "maxResults": limit})
    url = f"https://youtubeanalytics.googleapis.com/v2/reports?{q}"
    d = opener(url, {"Authorization": f"Bearer {tok['access_token']}"}) if opener else _get(url, {"Authorization": f"Bearer {tok['access_token']}"})
    cols = [c["name"] for c in d.get("columnHeaders", [])]
    raw = [dict(zip(cols, r), channel=channel) for r in d.get("rows", [])]
    return {"source": "youtube-analytics-api", "channel": channel,
            "rows": normalize_rows(raw, "youtube"),
            "note": "data 48-72 ghante peeche rehta hai"}

def instagram_channel_analytics(channel, limit=25, opener=None):
    """Per-channel IG_TOKEN_<CH> loop ka ek hissa: media + insights."""
    import posting
    token = os.environ.get(f"IG_TOKEN_{channel.upper()}")
    if not token:
        return {"source": "instagram-graph-api", "channel": channel,
                "error": f"IG_TOKEN_{channel.upper()} nahi — GitHub Secrets jaancho", "rows": []}
    uid = posting.IG_USER_ID[channel]
    call = opener or (lambda url, headers=None: _get(url, headers))
    q = urllib.parse.urlencode({"fields": "id,caption,media_type,timestamp,permalink",
                                "limit": limit, "access_token": token})
    d = call(f"https://graph.facebook.com/v21.0/{uid}/media?{q}")
    rows = []
    for m in d.get("data", []):
        iq = urllib.parse.urlencode({"metric": "views,reach,saved,shares,likes,comments",
                                     "access_token": token})
        try:
            ins = call(f"https://graph.facebook.com/v21.0/{m['id']}/insights?{iq}")
            vals = {x.get("name"): ((x.get("values") or [{}])[0].get("value", 0))
                    for x in ins.get("data", [])}
        except Exception as e:
            vals = {}; m = {**m, "insights_error": str(e)[:200]}
        rows.append({**m, **vals, "channel": channel})
    return {"source": "instagram-graph-api", "channel": channel,
            "rows": normalize_rows(rows, "instagram")}

def _external_ids(post):
    ids = {}
    for plat, keys in (("youtube", ("youtube_video_id", "yt_video_id")),
                       ("instagram", ("instagram_media_id", "ig_media_id"))):
        for k in keys:
            if post.get(k): ids[plat] = str(post[k])
    urls = post.get("posted_urls") if isinstance(post.get("posted_urls"), dict) else {}
    for plat, url in list(urls.items()) + [("youtube", post.get("posted_url") or "")]:
        u = str(url or "")
        if "youtu" in u:
            tail = u.rstrip("/").split("/")[-1].split("?")[0].split("=")[-1]
            if tail: ids.setdefault("youtube", tail)
        if "instagram.com" in u:
            parts = [x for x in u.split("/") if x]
            if parts: ids.setdefault("instagram", parts[-1])
    return ids

def map_metrics_to_posts(rows, posts):
    """Rows -> {post_id: metrics}. Pehle external id, phir ek-matra title."""
    posts = [p for p in posts or [] if isinstance(p, dict) and p.get("id")]
    by_ext, by_title = {}, {}
    for p in posts:
        for plat, ext in _external_ids(p).items():
            by_ext[(plat, ext)] = p
        by_title.setdefault(str(p.get("title") or "").strip().lower(), []).append(p)
    out = {}
    for r in rows or []:
        p = by_ext.get((r.get("platform"), str(r.get("external_id") or r.get("id") or "")))
        if p is None:
            cand = by_title.get(str(r.get("title") or "").strip().lower(), [])
            if len(cand) == 1: p = cand[0]
        if p is None: continue
        m = {k: r.get(k, 0) for k in ("views","likes","comments","shares","saves",
             "retention","avg_percentage_viewed","watch_time_hours","subscribers")}
        m.update(platform=r.get("platform"), channel=r.get("channel") or p.get("channel"),
                 external_id=str(r.get("external_id") or r.get("id") or ""))
        # dono platform aayein toh jodo, retention/avg alag rakho (max nahi, YT wala)
        prev = out.get(p["id"])
        if prev:
            for k in ("views","likes","comments","shares","saves","subscribers"):
                m[k] = (prev.get(k) or 0) + (m.get(k) or 0)
            m["retention"] = prev.get("retention") or m.get("retention") or 0
            m["avg_percentage_viewed"] = prev.get("avg_percentage_viewed") or m.get("avg_percentage_viewed") or 0
        out[p["id"]] = m
    return out

def apply_metrics_to_posts(state, metrics_by_post_id):
    n = 0
    for p in state.get("posts") or []:
        m = (metrics_by_post_id or {}).get(p.get("id")) if isinstance(p, dict) else None
        if not m: continue
        for k in ("views","likes","comments","shares","saves","retention",
                  "avg_percentage_viewed","watch_time_hours","subscribers"):
            if m.get(k) is not None: p[k] = m[k]
        p["metrics_platform"] = m.get("platform"); p["metrics_external_id"] = m.get("external_id")
        if p.get("status") == "POSTED": p["status"] = "ANALYSED"
        n += 1
    return n

def pull_all_channels(days=14, posts=None, opener=None, token_opener=None):
    """3 YT refresh exchange + 3 IG token loop, ek adapter se."""
    import datetime
    end = datetime.date.today(); start = end - datetime.timedelta(days=days)
    channels, rows = {}, []
    for ch in CHANNELS:
        try: yt = youtube_channel_analytics(ch, str(start), str(end), opener=opener, token_opener=token_opener)
        except Exception as e: yt = {"channel": ch, "error": str(e)[:300], "rows": []}
        try: ig = instagram_channel_analytics(ch, opener=opener)
        except Exception as e: ig = {"channel": ch, "error": str(e)[:300], "rows": []}
        import p0_amal as _p0
        yt["rows"]=_p0.isolated_rows(yt.get("rows",[]),ch)
        ig["rows"]=_p0.isolated_rows(ig.get("rows",[]),ch)
        channels[ch] = {"youtube": yt, "instagram": ig}
        rows += (yt.get("rows") or []) + (ig.get("rows") or [])
    rows = sorted(rows, key=lambda x: -x.get("score", 0))
    return {"range": [str(start), str(end)], "channels": channels, "rows": rows,
            "metrics_by_post_id": map_metrics_to_posts(rows, posts or []),
            "youtube_videos": {"rows": [r for r in rows if r.get("platform")=="youtube"]},
            "instagram_media": {"rows": [r for r in rows if r.get("platform")=="instagram"]}}


def pull_all(days=14, opener=None, posts=None, token_opener=None):
    """Ek call mein sab: YT din + YT video + IG limit + IG media.
    Token na ho toh har hissa saaf skip, nakli number kabhi nahi."""
    import datetime
    end = datetime.date.today(); start = end - datetime.timedelta(days=days)
    # Asal raasta per-channel adapter hai; purana ek-token wala nahi.
    return pull_all_channels(days=days, posts=posts, opener=opener,
                             token_opener=token_opener)

if __name__ == "__main__":
    print(json.dumps(pull_all(), ensure_ascii=False, indent=2))
