"""IG/YT posting + analytics wiring — dry-run default, 16 Dec tak band.

Rishabh ka aadesh (14 Dec 2026): system sab khud kare, par 16 Dec tak
kuch post nahi; auto-posting bana ke rakho, chalu uske final OK ke baad.
Isliye do taale:
  1. POSTING_ENABLED env — default "false". Sirf "true" par asal post.
  2. POSTING_NOT_BEFORE env — default "2026-12-16". Us tareekh se pehle
     POSTING_ENABLED=true ho tab bhi post nahi.
Dry-run mein network call bilkul nahi — payload wapas milta hai jaanch ke liye.

Secrets (GitHub Actions Secrets, code mein kabhi nahi):
  YT_REFRESH_SNAP / YT_REFRESH_RAMTECH / YT_REFRESH_EDITING
  GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET / YOUTUBE_API_KEY
  IG_TOKEN_SNAP / IG_TOKEN_RAMTECH / IG_TOKEN_EDITING
IG user id secret nahi hai — Meta app mein dikhta hai, neeche map mein hai.
Token value kabhi log/print nahi hoti.
"""
import datetime, json, os, urllib.parse, urllib.request

CHANNELS = ("snap", "ramtech", "editing")
IG_USER_ID = {  # Meta app Channel Manager mein verified 14 Dec 2026
    "snap": "17841455371095260",      # @snapbakchod
    "ramtech": "17841424653340496",   # @ramtechlabs
    "editing": "17841455809090296",   # @framewala.editing
}
GRAPH = "https://graph.facebook.com/v21.0"


def posting_gate(today=None):
    """(allowed, wajah) — dono taale khule tabhi True."""
    if os.environ.get("POSTING_ENABLED", "false").strip().lower() != "true":
        return False, "POSTING_ENABLED=false — dry-run, kuch post nahi hoga"
    not_before = os.environ.get("POSTING_NOT_BEFORE", "2026-12-16")
    today = today or datetime.date.today()
    try:
        gate_date = datetime.date.fromisoformat(not_before)
    except ValueError:
        return False, f"POSTING_NOT_BEFORE galat hai ({not_before}) — suraksha ke liye band"
    if today < gate_date:
        return False, f"{gate_date} se pehle posting band hai (Rishabh ka aadesh)"
    return True, "posting chalu hai"


def _check_channel(channel):
    if channel not in CHANNELS:
        raise ValueError(f"channel {channel!r} galat — {CHANNELS} mein se chuno")


def _request(url, data=None, headers=None, method=None):
    body = None
    hdrs = dict(headers or {})
    if data is not None:
        body = urllib.parse.urlencode(data).encode()
        hdrs.setdefault("Content-Type", "application/x-www-form-urlencoded")
    req = urllib.request.Request(url, data=body, headers=hdrs, method=method)
    with urllib.request.urlopen(req, timeout=120) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


# ---------------- YouTube ----------------

def yt_access_token(channel, opener=None):
    """Refresh token se naya access token. Secret na ho toh saaf error."""
    _check_channel(channel)
    refresh = os.environ.get(f"YT_REFRESH_{channel.upper()}")
    cid, secret = os.environ.get("GOOGLE_CLIENT_ID"), os.environ.get("GOOGLE_CLIENT_SECRET")
    if not (refresh and cid and secret):
        return {"error": f"YT_REFRESH_{channel.upper()}/GOOGLE_CLIENT_ID/SECRET nahi — GitHub Secrets jaancho"}
    call = opener or _request
    d = call("https://oauth2.googleapis.com/token", data={
        "client_id": cid, "client_secret": secret,
        "refresh_token": refresh, "grant_type": "refresh_token"})
    if "access_token" not in d:
        return {"error": "YouTube token refresh fail — dobara Allow karna pad sakta hai"}
    return {"access_token": d["access_token"]}


def yt_upload(channel, title, description, tags, video_url=None, privacy="private", opener=None):
    """Video upload ka payload/init. Dry-run mein sirf payload, network nahi.
    Asal upload resumable hai — media bytes pipeline runner bhejega;
    yahan session init ka kadam hai (privacy default private, public
    Rishabh ki haan ke baad hi badlega)."""
    _check_channel(channel)
    payload = {"snippet": {"title": title[:100], "description": description,
                           "tags": list(tags or []), "categoryId": "22"},
               "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}}
    allowed, why = posting_gate()
    if not allowed:
        return {"dry_run": True, "platform": "youtube", "channel": channel,
                "payload": payload, "video_url": video_url, "note": why}
    tok = yt_access_token(channel, opener=opener)
    if "error" in tok:
        return tok
    call = opener or _request
    d = call("https://www.googleapis.com/upload/youtube/v3/videos"
             "?uploadType=resumable&part=snippet,status",
             data={"metadata": json.dumps(payload)},
             headers={"Authorization": f"Bearer {tok['access_token']}"})
    return {"dry_run": False, "platform": "youtube", "channel": channel,
            "upload_session": d, "note": "session ban gaya — media bytes bhejo"}


def yt_analytics(channel, start, end, opener=None):
    """Per-channel analytics (read-only — posting gate se band nahi)."""
    _check_channel(channel)
    tok = yt_access_token(channel, opener=opener)
    if "error" in tok:
        return {"source": "youtube-analytics-api", "channel": channel, **tok}
    q = urllib.parse.urlencode({
        "ids": "channel==MINE", "startDate": start, "endDate": end,
        "metrics": "views,estimatedMinutesWatched,averageViewPercentage,likes,comments,shares,subscribersGained",
        "dimensions": "video", "sort": "-views", "maxResults": 25})
    call = opener or _request
    d = call(f"https://youtubeanalytics.googleapis.com/v2/reports?{q}",
             headers={"Authorization": f"Bearer {tok['access_token']}"})
    cols = [c["name"] for c in d.get("columnHeaders", [])]
    return {"source": "youtube-analytics-api", "channel": channel,
            "rows": [dict(zip(cols, r)) for r in d.get("rows", [])],
            "note": "data 48-72 ghante peeche rehta hai"}


# ---------------- Instagram ----------------

def _ig_token(channel):
    return os.environ.get(f"IG_TOKEN_{channel.upper()}")


def ig_post_reel(channel, video_url, caption, opener=None):
    """Reel: container banao -> publish. Dry-run mein dono payload, network nahi.
    video_url public HTTPS hona chahiye (Meta wahi se uthata hai)."""
    _check_channel(channel)
    uid = IG_USER_ID[channel]
    container = {"media_type": "REELS", "video_url": video_url, "caption": caption}
    allowed, why = posting_gate()
    if not allowed:
        return {"dry_run": True, "platform": "instagram", "channel": channel,
                "ig_user_id": uid, "container_payload": container,
                "publish_payload": {"creation_id": "<container_id>"}, "note": why}
    token = _ig_token(channel)
    if not token:
        return {"error": f"IG_TOKEN_{channel.upper()} nahi — GitHub Secrets jaancho"}
    call = opener or _request
    c = call(f"{GRAPH}/{uid}/media", data={**container, "access_token": token})
    if "id" not in c:
        return {"error": "IG container nahi bana", "detail": c.get("error", {})}
    p = call(f"{GRAPH}/{uid}/media_publish",
             data={"creation_id": c["id"], "access_token": token})
    return {"dry_run": False, "platform": "instagram", "channel": channel,
            "container_id": c["id"], "media_id": p.get("id")}


def ig_insights(channel, media_id=None, opener=None):
    """Account/media insights (read-only — gate se band nahi)."""
    _check_channel(channel)
    token = _ig_token(channel)
    if not token:
        return {"source": "instagram-graph-api", "channel": channel,
                "error": f"IG_TOKEN_{channel.upper()} nahi — GitHub Secrets jaancho"}
    call = opener or _request
    if media_id:
        q = urllib.parse.urlencode(
            {"metric": "views,reach,saved,shares,likes,comments", "access_token": token})
        d = call(f"{GRAPH}/{media_id}/insights?{q}")
        return {"source": "instagram-graph-api", "channel": channel,
                "data": d.get("data", [])}
    uid = IG_USER_ID[channel]
    q = urllib.parse.urlencode(
        {"fields": "id,caption,media_type,timestamp,permalink", "limit": 25,
         "access_token": token})
    d = call(f"{GRAPH}/{uid}/media?{q}")
    return {"source": "instagram-graph-api", "channel": channel,
            "media": d.get("data", [])}


def wiring_status():
    """Kaunsi chaabi maujood hai (naam haan/naa — value kabhi nahi)."""
    names = ([f"YT_REFRESH_{c.upper()}" for c in CHANNELS]
             + ["GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "YOUTUBE_API_KEY"]
             + [f"IG_TOKEN_{c.upper()}" for c in CHANNELS])
    allowed, why = posting_gate()
    return {"secrets_present": {n: bool(os.environ.get(n)) for n in names},
            "posting_allowed": allowed, "gate_note": why}


if __name__ == "__main__":
    print(json.dumps(wiring_status(), ensure_ascii=False, indent=2))
