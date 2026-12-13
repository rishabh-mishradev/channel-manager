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
                     "retention": num("retention", "average percentage viewed")})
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

def instagram_insights(media_id, metrics="views,reach,saved,shares,likes,comments"):
    token = os.environ.get("IG_ACCESS_TOKEN")
    if not token:
        return {"source": "instagram-graph-api", "error": "IG_ACCESS_TOKEN nahi — CSV/manual chalega, token baaki"}
    q = urllib.parse.urlencode({"metric": metrics, "access_token": token})
    return {"source": "instagram-graph-api",
            "data": _get(f"https://graph.facebook.com/v21.0/{media_id}/insights?{q}").get("data", [])}

def instagram_publishing_limit():
    token, uid = os.environ.get("IG_ACCESS_TOKEN"), os.environ.get("IG_USER_ID")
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
    token, uid = os.environ.get("IG_ACCESS_TOKEN"), os.environ.get("IG_USER_ID")
    if not token or not uid:
        return {"source": "instagram-graph-api",
                "error": "IG_ACCESS_TOKEN/IG_USER_ID nahi — Meta app/token Rishabh ka (#10/#11)"}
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
        row = {"platform": platform, "id": r.get("video") or r.get("id") or "",
               "title": r.get("title") or r.get("caption") or "",
               "views": views, "likes": n("likes"), "comments": n("comments"),
               "shares": n("shares"), "saves": n("saves", "saved"),
               "retention": n("retention", "averageViewPercentage")}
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

def pull_all(days=14, opener=None):
    """Ek call mein sab: YT din + YT video + IG limit + IG media.
    Token na ho toh har hissa saaf skip, nakli number kabhi nahi."""
    import datetime
    end = datetime.date.today(); start = end - datetime.timedelta(days=days)
    return {"range": [str(start), str(end)],
            "youtube_daily": youtube_analytics(str(start), str(end)),
            "youtube_videos": youtube_video_analytics(str(start), str(end), opener=opener),
            "instagram_limit": instagram_publishing_limit(),
            "instagram_media": instagram_media_list(opener=opener)}

if __name__ == "__main__":
    print(json.dumps(pull_all(), ensure_ascii=False, indent=2))
