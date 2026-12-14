"""IG/YT posting + analytics wiring — dry-run default, 16 Dec tak band.

Rishabh ka aadesh (14 Dec 2026): system sab khud kare, par 16 Dec tak
kuch post nahi; auto-posting bana ke rakho, chalu uske final OK ke baad.
Isliye do taale:
  1. POSTING_ENABLED env — default "false". Sirf "true" par asal post.
  2. POSTING_NOT_BEFORE env — default "2026-12-17" (16 tak band, 16 ke baad final OK). Us tareekh se pehle
     POSTING_ENABLED=true ho tab bhi post nahi.
Dry-run mein network call bilkul nahi — payload wapas milta hai jaanch ke liye.

Secrets (GitHub Actions Secrets, code mein kabhi nahi):
  YT_REFRESH_SNAP / YT_REFRESH_RAMTECH / YT_REFRESH_EDITING
  GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET / YOUTUBE_API_KEY
  IG_TOKEN_SNAP / IG_TOKEN_RAMTECH / IG_TOKEN_EDITING
IG user id secret nahi hai — Meta app mein dikhta hai, neeche map mein hai.
Token value kabhi log/print nahi hoti.
"""
import datetime, json, mimetypes, os, time, urllib.error, urllib.parse, urllib.request

CHANNELS = ("snap", "ramtech", "editing")
IG_USER_ID = {  # Meta app Channel Manager mein verified 14 Dec 2026
    "snap": "17841455371095260",      # @snapbakchod
    "ramtech": "17841424653340496",   # @ramtechlabs
    "editing": "17841455809090296",   # @framewala.editing
}
GRAPH = "https://graph.facebook.com/v21.0"


def posting_gate(today=None, state=None):
    """(allowed, wajah) — manifest ek source: 16 Dec tak band,
    16 ke baad sirf final OK (app toggle ya POSTING_ENABLED) par."""
    import channel_manifest
    return channel_manifest.posting_allowed(today=today, state=state)


def _pending_block(channel, platform):
    """Direct entry bhi pending taala nahi todega: FrameWala/RamTech
    distribution faisla baaki hai toh yt_upload/ig_post seedha bulane
    par bhi network zero, status blocked."""
    import channel_manifest
    d = channel_manifest.destinations(
        {"channel": channel, "destinations": [platform]})
    if d["ok"]:
        return None
    return {"dry_run": True, "status": "blocked", "platform": platform,
            "channel": channel, "error": d["wajah"], "note": d["wajah"]}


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


YT_UPLOAD_URL = ("https://www.googleapis.com/upload/youtube/v3/videos"
                 "?uploadType=resumable&part=snippet,status")
_CHUNK = 8 * 1024 * 1024          # 256 KiB ka gunaank (Google ki shart)
_RETRY_STATUS = {408, 429, 500, 502, 503, 504}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None                # 308 = "aur bytes bhejo", redirect nahi


def _raw_request(method, url, headers=None, body=None):
    """(status, headers-lower, body-bytes). HTTP error bhi jawab hai,
    exception nahi — resumable upload mein 308/4xx/5xx sab matlab rakhte hain.
    Session URI / token kabhi log nahi hota."""
    req = urllib.request.Request(url, data=body, headers=dict(headers or {}),
                                 method=method)
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=300) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, e.read()


def _range_next(headers, fallback):
    """308 ke Range: bytes=0-N se agla offset N+1; header na ho toh fallback."""
    rng = (headers or {}).get("range", "")
    try:
        return int(rng.rsplit("-", 1)[1]) + 1
    except (ValueError, IndexError):
        return fallback


def _yt_init_session(access_token, payload, size, mime, transport):
    headers = {"Authorization": f"Bearer {access_token}",
               "Content-Type": "application/json; charset=UTF-8",
               "X-Upload-Content-Type": mime}
    if size is not None:
        headers["X-Upload-Content-Length"] = str(size)
    status, hdrs, body = transport("POST", YT_UPLOAD_URL, headers,
                                   json.dumps(payload).encode())
    session = hdrs.get("location")
    if status not in (200, 201) or not session:
        return None, {"error": f"YouTube upload session nahi bana (HTTP {status})",
                      "detail": body[:300].decode("utf-8", "replace")}
    return session, None


def _yt_send_bytes(session, path, size, transport, chunk_size, max_retries,
                   sleep, progress=None):
    """Chunk-by-chunk PUT; beech mein toote toh status poochh kar wahi
    se aage (poori file dobara nahi). Ant mein video id wala jawab."""
    offset, tries = 0, 0
    with open(path, "rb") as f:
        while offset < size:
            f.seek(offset)
            chunk = f.read(min(chunk_size, size - offset))
            end = offset + len(chunk) - 1
            try:
                status, hdrs, body = transport(
                    "PUT", session,
                    {"Content-Length": str(len(chunk)),
                     "Content-Range": f"bytes {offset}-{end}/{size}"}, chunk)
            except OSError:
                status, hdrs, body = 0, {}, b""
            if status in (200, 201):
                try:
                    return json.loads(body or b"{}"), None
                except ValueError:
                    return {}, None
            if status == 308:
                offset, tries = _range_next(hdrs, end + 1), 0
                if progress:
                    progress(offset, size)
                continue
            if status == 404:
                return None, {"error": "upload session khatm ho gaya (404) — "
                                       "naya upload shuru karo"}
            if status not in _RETRY_STATUS and status != 0:
                return None, {"error": f"YouTube upload fail (HTTP {status})",
                              "detail": body[:300].decode("utf-8", "replace")}
            tries += 1
            if tries > max_retries:
                return None, {"error": f"YouTube upload {max_retries} koshish "
                                       f"ke baad bhi atka (HTTP {status or 'network'})",
                              "uploaded_bytes": offset, "total_bytes": size}
            sleep(min(2 ** tries, 30))
            # Server ke paas kitna pahuncha, poochho — phir wahi se aage.
            try:
                q_status, q_hdrs, q_body = transport(
                    "PUT", session,
                    {"Content-Length": "0",
                     "Content-Range": f"bytes */{size}"}, b"")
            except OSError:
                continue
            if q_status in (200, 201):     # asal mein poora pahunch gaya tha
                try:
                    return json.loads(q_body or b"{}"), None
                except ValueError:
                    return {}, None
            if q_status == 308:
                offset = _range_next(q_hdrs, offset)
    return {}, None


def yt_upload(channel, title, description, tags, video_url=None,
              video_path=None, privacy="private", opener=None, transport=None,
              chunk_size=_CHUNK, max_retries=3, sleep=time.sleep,
              progress=None, today=None, state=None):
    """Resumable upload poora: session init -> media bytes chunk mein ->
    video id. Dry-run (koi bhi taala band) mein network BILKUL nahi —
    token bhi nahi manga jata, sirf payload + plan wapas milta hai.
    video_path na ho toh sirf session banta hai (runner bytes bhejega);
    session URI sensitive hai, log/chat mein kabhi nahi.
    privacy default private; public Rishabh ki haan (gate) ke baad hi."""
    _check_channel(channel)
    _pb = _pending_block(channel, "youtube")
    if _pb:
        _pb["payload"] = {"snippet": {"title": (title or "")[:100]},
                          "status": {"privacyStatus": privacy}}
        return _pb
    if privacy not in ("private", "unlisted", "public"):
        raise ValueError(f"privacy {privacy!r} galat")
    if chunk_size <= 0 or chunk_size % (256 * 1024):
        raise ValueError("chunk_size 256 KiB ka gunaank hona chahiye")
    payload = {"snippet": {"title": (title or "")[:100],
                           "description": description or "",
                           "tags": list(tags or []), "categoryId": "22"},
               "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}}
    allowed, why = posting_gate(today=today, state=state)
    size = (os.path.getsize(video_path)
            if video_path and os.path.isfile(video_path) else None)
    if not allowed:
        return {"dry_run": True, "platform": "youtube", "channel": channel,
                "payload": payload, "video_url": video_url,
                "video_path": video_path, "video_bytes": size,
                "upload_plan": "resumable: POST session -> PUT chunks "
                               f"({chunk_size} bytes) -> video id",
                "note": why}
    if video_path and size is None:
        return {"error": f"video file nahi mili: {video_path}"}
    if video_path and size == 0:
        return {"error": f"video file khaali hai: {video_path}"}
    tok = yt_access_token(channel, opener=opener)
    if "error" in tok:
        return tok
    mime = (mimetypes.guess_type(video_path)[0] if video_path else None) or "video/mp4"
    session, err = _yt_init_session(tok["access_token"], payload, size, mime,
                                    transport or _raw_request)
    if err:
        return err
    if not video_path:
        return {"dry_run": False, "platform": "youtube", "channel": channel,
                "upload_session": session,
                "note": "session ban gaya — media bytes bhejo (URI log mat karo)"}
    video, err = _yt_send_bytes(session, video_path, size,
                                transport or _raw_request, chunk_size,
                                max_retries, sleep, progress)
    if err:
        return {"dry_run": False, "platform": "youtube", "channel": channel, **err}
    return {"dry_run": False, "platform": "youtube", "channel": channel,
            "video_id": video.get("id"), "privacy": privacy,
            "video_bytes": size,
            "url": (f"https://youtu.be/{video['id']}" if video.get("id") else None)}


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


def _ig_wait_finished(container_id, token, call, sleep, poll_interval,
                      poll_timeout):
    """Container status_code FINISHED ka intezaar — pehle code container
    banate hi publish kar deta tha; Meta tab tak video fetch/process
    nahi kar pata aur publish fail hota hai (14 Dec sudhaar).
    (ok, wajah) — ERROR/EXPIRED/timeout par publish bilkul nahi."""
    waited = 0
    while True:
        q = urllib.parse.urlencode(
            {"fields": "status_code,status", "access_token": token})
        d = call(f"{GRAPH}/{container_id}?{q}")
        code = str(d.get("status_code") or "").upper()
        if code == "FINISHED":
            return True, "FINISHED"
        if code in ("ERROR", "EXPIRED"):
            return False, (f"IG container {code} — "
                           f"{str(d.get('status') or '')[:200]}")
        if waited >= poll_timeout:
            return False, (f"IG container {poll_timeout}s mein FINISHED "
                           f"nahi hua (aakhri status {code or '?'}) — "
                           "video_url zinda rakho, container 24h mein "
                           "expire hota hai, phir dobara koshish karo")
        sleep(poll_interval)
        waited += poll_interval


def _ig_publish(uid, container_id, token, call):
    p = call(f"{GRAPH}/{uid}/media_publish",
             data={"creation_id": container_id, "access_token": token})
    if "id" not in p:
        return {"error": "IG publish nahi hua",
                "detail": p.get("error", {}), "container_id": container_id}
    return {"media_id": p["id"]}


def ig_post_reel(channel, video_url, caption, opener=None, today=None, state=None,
                 sleep=time.sleep, poll_interval=10, poll_timeout=600):
    """Reel (video_url raasta): container -> FINISHED intezaar -> publish.
    Dry-run (koi bhi taala band) mein payload + URL jaanch, network nahi.
    video_url public HTTPS direct .mp4 hona chahiye (Meta wahi se uthata
    hai) — temp host media_host.litterbox_upload / Supabase signed URL
    generation_jobs.posting_plans jodta hai."""
    _check_channel(channel)
    uid = IG_USER_ID[channel]
    _pb = _pending_block(channel, "instagram")
    if _pb:
        _pb.update(ig_user_id=uid, container_payload={
            "media_type": "REELS", "video_url": video_url,
            "caption": caption, "share_to_feed": "true"})
        return _pb
    container = {"media_type": "REELS", "video_url": video_url,
                 "caption": caption, "share_to_feed": "true"}
    from media_host import validate_public_url
    url_check = validate_public_url(video_url)
    allowed, why = posting_gate(today=today, state=state)
    if not allowed:
        return {"dry_run": True, "platform": "instagram",
                "channel": channel, "ig_user_id": uid,
                "container_payload": container,
                "publish_payload": {"creation_id": "<container_id>"},
                "url_ok": url_check["ok"],
                "url_problems": url_check["problems"],
                "plan": "container -> status_code FINISHED intezaar "
                        "-> media_publish (URL tab tak zinda)",
                "note": why}
    if not url_check["ok"]:
        return {"error": "video_url Meta ke kaam ka nahi: "
                         + "; ".join(url_check["problems"])
                         + " — temp host (Litterbox/Supabase signed) "
                           "se public .mp4 URL banao"}
    token = _ig_token(channel)
    if not token:
        return {"error": f"IG_TOKEN_{channel.upper()} nahi — GitHub Secrets jaancho"}
    call = opener or _request
    c = call(f"{GRAPH}/{uid}/media", data={**container, "access_token": token})
    if "id" not in c:
        return {"error": "IG container nahi bana", "detail": c.get("error", {})}
    ok, wajah = _ig_wait_finished(c["id"], token, call, sleep,
                                  poll_interval, poll_timeout)
    if not ok:
        return {"error": wajah, "container_id": c["id"]}
    pub = _ig_publish(uid, c["id"], token, call)
    if "error" in pub:
        return pub
    return {"dry_run": False, "platform": "instagram", "channel": channel,
            "container_id": c["id"], "media_id": pub["media_id"]}


def ig_post_reel_resumable(channel, video_path, caption, opener=None,
                           transport=None, today=None, state=None, sleep=time.sleep,
                           poll_interval=10, poll_timeout=600):
    """Reel (resumable raasta): bytes seedha Meta rupload ko, public
    host hi nahi. Sirf Facebook Login wale Meta app mein chalta hai —
    app Instagram Login wala ho toh ye fail hoga aur video_url raasta
    (Litterbox temp host) chalega; isliye default route video_url hai,
    ye IG_UPLOAD_ROUTE=resumable par hi chunta hai.
    transport(method, url, headers, body)->(status, headers, body)."""
    _check_channel(channel)
    uid = IG_USER_ID[channel]
    _pb = _pending_block(channel, "instagram")
    if _pb:
        _pb.update(ig_user_id=uid, route="resumable",
                   video_path=video_path)
        return _pb
    size = (os.path.getsize(video_path)
            if video_path and os.path.isfile(video_path) else None)
    allowed, why = posting_gate(today=today, state=state)
    if not allowed:
        return {"dry_run": True, "platform": "instagram",
                "channel": channel, "ig_user_id": uid,
                "route": "resumable", "video_path": video_path,
                "video_bytes": size,
                "plan": "container upload_type=resumable -> rupload uri "
                        "par bytes (offset/file_size) -> FINISHED "
                        "intezaar -> media_publish",
                "note": why}
    if not size:
        return {"error": f"video file nahi mili/khaali hai: {video_path}"}
    token = _ig_token(channel)
    if not token:
        return {"error": f"IG_TOKEN_{channel.upper()} nahi — GitHub Secrets jaancho"}
    call = opener or _request
    c = call(f"{GRAPH}/{uid}/media",
             data={"media_type": "REELS", "upload_type": "resumable",
                   "caption": caption, "share_to_feed": "true",
                   "access_token": token})
    uri = c.get("uri")
    if "id" not in c or not uri:
        return {"error": "IG resumable container nahi bana (app Facebook "
                         "Login wala hai? nahi toh video_url raasta lo)",
                "detail": c.get("error", {})}
    with open(video_path, "rb") as f:
        data = f.read()
    headers = {"Authorization": f"OAuth {token}", "offset": "0",
               "file_size": str(size)}
    send = transport or _raw_request
    status, _hdrs, body = send("POST", uri, headers, data)
    if status not in (200, 201):
        return {"error": f"IG rupload fail (HTTP {status})",
                "detail": body[:300].decode("utf-8", "replace"),
                "container_id": c["id"]}
    ok, wajah = _ig_wait_finished(c["id"], token, call, sleep,
                                  poll_interval, poll_timeout)
    if not ok:
        return {"error": wajah, "container_id": c["id"]}
    pub = _ig_publish(uid, c["id"], token, call)
    if "error" in pub:
        return pub
    return {"dry_run": False, "platform": "instagram", "channel": channel,
            "route": "resumable", "container_id": c["id"],
            "media_id": pub["media_id"]}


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


def wiring_status(state=None):
    """Kaunsi chaabi maujood hai (naam haan/naa — value kabhi nahi)."""
    names = ([f"YT_REFRESH_{c.upper()}" for c in CHANNELS]
             + ["GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "YOUTUBE_API_KEY"]
             + [f"IG_TOKEN_{c.upper()}" for c in CHANNELS])
    allowed, why = posting_gate(state=state)
    return {"secrets_present": {n: bool(os.environ.get(n)) for n in names},
            "posting_allowed": allowed, "gate_note": why}


if __name__ == "__main__":
    print(json.dumps(wiring_status(), ensure_ascii=False, indent=2))
