# Mercury draft — posting.py yt_upload gate (15 Dec 2026, 06:40 IST jaanch)

Status: DRAFT apply-ready, asal pipeline mein apply NAHI hua. Kuch post nahi hua, posting taale band.
Mercury kul 23,604 token (pehla 18,511 + corrected 5,093).
Probe (asal posting.py copy par splice, stub transport/opener, network zero): pehla draft 28/31 — tags string char-split, dry-run mein javascript/http video_url bina error. Corrected round ke baad 31/31 PASS: dry happy bina network, khaali/int title, tags string/desc malformed, chunk_size bool/float/str/None/0/negative/non-multiple, directory/zero-byte path, js/http URL dry mein bhi block, privacy case, pending-block mein galat privacy leak nahi, token opener exception secret-leak nahi + non-dict/blank/non-str token, allowed happy video_id, http session Location block, bina id/list body/range-beyond-size fake success nahi, malformed transport crash nahi, detail secret redact, https URL session-only saaf note, progress exception safe.
Apply karte waqt: neeche ke 4 helper + corrected yt_upload ek saath badlo; _check_channel/_pending_block/posting_gate/_request/_raw_request/constants wahi rahenge.

```python
def yt_access_token(channel, opener=None):
    """Refresh token se naya access token. Secret na ho toh saaf error."""
    _check_channel(channel)
    refresh = os.environ.get(f"YT_REFRESH_{channel.upper()}")
    cid, secret = os.environ.get("GOOGLE_CLIENT_ID"), os.environ.get("GOOGLE_CLIENT_SECRET")
    if not (refresh and cid and secret):
        return {"error": f"YT_REFRESH_{channel.upper()}/GOOGLE_CLIENT_ID/SECRET nahi — GitHub Secrets jaancho"}
    call = opener or _request
    try:
        d = call("https://oauth2.googleapis.com/token", data={
            "client_id": cid, "client_secret": secret,
            "refresh_token": refresh, "grant_type": "refresh_token"})
    except Exception:
        return {"error": "YouTube token refresh call fail (opener exception)"}
    if not isinstance(d, dict):
        return {"error": "YouTube token refresh fail — malformed response"}
    tok = d.get("access_token")
    if not isinstance(tok, str) or not tok.strip():
        return {"error": "YouTube token refresh fail — dobara Allow karna pad sakta hai"}
    return {"access_token": tok}


def _range_next(headers, fallback):
    """308 ke Range: bytes=0-N se agla offset N+1; header na ho toh fallback."""
    rng = (headers or {}).get("range", "")
    if not isinstance(rng, str):
        return fallback
    try:
        val = int(rng.rsplit("-", 1)[1]) + 1
        return val if val >= 0 else fallback
    except (ValueError, IndexError):
        return fallback


def _yt_init_session(access_token, payload, size, mime, transport):
    """Session POST. Sirf https absolute session accept; transport galti par
    detail mein token kabhi nahi."""
    if not isinstance(access_token, str) or not access_token.strip():
        return None, {"error": "access_token khaali — token pehle lo"}
    headers = {"Authorization": f"Bearer {access_token}",
               "Content-Type": "application/json; charset=UTF-8",
               "X-Upload-Content-Type": mime}
    if size is not None:
        headers["X-Upload-Content-Length"] = str(size)
    try:
        res = transport("POST", YT_UPLOAD_URL, headers, json.dumps(payload).encode())
    except Exception:
        return None, {"error": "YouTube upload session init transport fail"}
    if not isinstance(res, tuple) or len(res) < 3:
        return None, {"error": "YouTube upload session init malformed return"}
    status, hdrs, body = res
    hdrs = hdrs or {}
    if not isinstance(hdrs, dict):
        return None, {"error": "YouTube upload session init malformed headers"}
    if body is None:
        body = b""
    elif isinstance(body, str):
        body = body.encode()
    session = hdrs.get("location") if isinstance(hdrs.get("location"), str) else ""
    if status not in (200, 201) or not session:
        msg = f"YouTube upload session nahi bana (HTTP {status})"
        if body:
            txt = body[:300].decode("utf-8", "replace")
            low = txt.lower()
            if "token" in low or "secret" in low or "authorization" in low:
                msg += " — detail suppress (sensitive)"
            else:
                msg += f" — {txt}"
        return None, {"error": msg}
    if not session.startswith("https://"):
        return None, {"error": "YouTube upload session URL https nahi hai"}
    return session, None


def _yt_send_bytes(session, path, size, transport, chunk_size, max_retries,
                   sleep, progress=None):
    """Chunk-by-chunk PUT; beech mein toote toh status poochh kar wahi
    se aage (poori file dobara nahi). Ant mein video id wala jawab."""
    if not (isinstance(session, str) and session.startswith("https://")):
        return None, {"error": "na-manzoor upload session"}
    offset, tries = 0, 0

    def _norm_body(b):
        if b is None:
            return b""
        if isinstance(b, str):
            return b.encode()
        return b

    def _finalize(raw):
        try:
            v = json.loads(_norm_body(raw) or b"{}")
        except ValueError:
            return None, {"error": "upload poora hua par jawab kharab"}
        if not isinstance(v, dict):
            return None, {"error": "upload poora hua par non-dict jawab"}
        if not v.get("id"):
            return None, {"error": "upload poora hua par video id gayab"}
        return v, None

    try:
        fobj = open(path, "rb")
    except OSError:
        return None, {"error": f"video file nahi khuli: {path}"}
    with fobj:
        while offset < size:
            try:
                fobj.seek(offset)
                chunk = fobj.read(min(chunk_size, size - offset))
            except OSError:
                return None, {"error": "file padhne mein fail"}
            if not chunk:
                return None, {"error": "file beech mein chhoti ho gayi",
                              "uploaded_bytes": offset, "total_bytes": size}
            end = offset + len(chunk) - 1
            try:
                status, hdrs, body = transport(
                    "PUT", session,
                    {"Content-Length": str(len(chunk)),
                     "Content-Range": f"bytes {offset}-{end}/{size}"}, chunk)
            except OSError:
                status, hdrs, body = 0, {}, b""
            if not isinstance(status, int):
                status, hdrs, body = 0, {}, b""
            hdrs = hdrs if isinstance(hdrs, dict) else {}
            body = _norm_body(body)
            if status in (200, 201):
                return _finalize(body)
            if status == 308:
                offset = _range_next(hdrs, end + 1)
                if offset > size:
                    offset = size
                tries = 0
                if progress:
                    try:
                        progress(offset, size)
                    except Exception:
                        pass
                if offset >= size:
                    try:
                        q_status, q_hdrs, q_body = transport(
                            "PUT", session,
                            {"Content-Length": "0",
                             "Content-Range": f"bytes */{size}"}, b"")
                    except OSError:
                        return None, {"error": "upload ka final jawab nahi mila"}
                    q_hdrs = q_hdrs if isinstance(q_hdrs, dict) else {}
                    if q_status in (200, 201):
                        return _finalize(_norm_body(q_body))
                    if q_status == 308:
                        off2 = _range_next(q_hdrs, offset)
                        if off2 >= size:
                            return None, {"error": "server ne completion confirm nahi kiya"}
                        offset = min(off2, size)
                    else:
                        return None, {"error": f"upload ka final jawab nahi mila (HTTP {q_status})"}
                continue
            if status == 404:
                return None, {"error": "upload session khatm ho gaya (404) — "
                                       "naya upload shuru karo"}
            if status not in _RETRY_STATUS and status != 0:
                msg = f"YouTube upload fail (HTTP {status})"
                if body:
                    txt = body[:300].decode("utf-8", "replace")
                    low = txt.lower()
                    if "token" in low or "secret" in low or "authorization" in low:
                        msg += " — detail suppress (sensitive)"
                    else:
                        msg += f" — {txt}"
                return None, {"error": msg}
            tries += 1
            if tries > max_retries:
                return None, {"error": f"YouTube upload {max_retries} koshish "
                                       f"ke baad bhi atka (HTTP {status or 'network'})",
                              "uploaded_bytes": offset, "total_bytes": size}
            try:
                sleep(min(2 ** tries, 30))
            except Exception:
                pass
            try:
                q_status, q_hdrs, q_body = transport(
                    "PUT", session,
                    {"Content-Length": "0",
                     "Content-Range": f"bytes */{size}"}, b"")
            except OSError:
                continue
            q_hdrs = q_hdrs if isinstance(q_hdrs, dict) else {}
            if q_status in (200, 201):
                return _finalize(_norm_body(q_body))
            if q_status == 308:
                offset = _range_next(q_hdrs, offset)
                if offset > size:
                    offset = size
    return None, {"error": "upload adhura reh gaya — final jawab nahi mila"}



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

    # --- programmer galtiyan (ValueError) ---
    if privacy not in ("private", "unlisted", "public"):
        raise ValueError(f"privacy {privacy!r} galat")
    if isinstance(chunk_size, bool) or not isinstance(chunk_size, int) \
            or chunk_size <= 0 or chunk_size % (256 * 1024):
        raise ValueError("chunk_size 256 KiB ka gunaank hona chahiye")

    # --- data galtiyan (dict error) ---
    if not isinstance(title, str) or not title.strip():
        return {"error": "title string hona chahiye aur khaali nahi"}
    if description is not None and not isinstance(description, str):
        return {"error": "description string hona chahiye"}
    if tags is None:
        tags = []
    elif isinstance(tags, str) or isinstance(tags, (bytes, bytearray)) \
            or isinstance(tags, dict):
        return {"error": "tags list hona chahiye"}
    else:
        try:
            tags = list(tags)
        except TypeError:
            return {"error": "tags list hona chahiye"}
    for t in tags:
        if not isinstance(t, str):
            return {"error": "har tag string hona chahiye"}
    if isinstance(max_retries, bool) or not isinstance(max_retries, int) \
            or max_retries < 0:
        return {"error": "max_retries non-negative integer hona chahiye"}
    if not callable(sleep):
        return {"error": "sleep callable hona chahiye"}
    if progress is not None and not callable(progress):
        return {"error": "progress callable hona chahiye"}

    # video_url validation posting_gate se pehle — dry-run mein bhi saaf error
    if video_url is not None and video_path is None:
        if not isinstance(video_url, str) or not video_url.startswith("https://"):
            return {"error": "video_url https absolute hona chahiye"}

    # --- video path flags (acha waisa hi) ---
    video_problem = None
    size = None
    if video_path is not None:
        if not isinstance(video_path, str):
            video_problem = "video_path string hona chahiye"
        elif os.path.isdir(video_path):
            video_problem = f"video_path directory hai — file chahiye: {video_path}"
        elif not os.path.isfile(video_path):
            video_problem = f"video file nahi mili: {video_path}"
        else:
            try:
                size = os.path.getsize(video_path)
            except OSError:
                video_problem = f"video file size nahi mila: {video_path}"
            if video_problem is None and size == 0:
                video_problem = f"video file khaali hai: {video_path}"

    payload = {"snippet": {"title": title[:100],
                           "description": description or "",
                           "tags": tags, "categoryId": "22"},
               "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}}

    pb = _pending_block(channel, "youtube")
    if pb:
        pb["payload"] = payload
        if video_problem:
            pb["note"] = (pb.get("note") or "") + " | " + video_problem
        return pb

    allowed, why = posting_gate(today=today, state=state)
    if not allowed:
        out = {"dry_run": True, "platform": "youtube", "channel": channel,
                "payload": payload, "video_url": video_url,
                "video_path": video_path, "video_bytes": size,
                "upload_plan": "resumable: POST session -> PUT chunks "
                               f"({chunk_size} bytes) -> video id",
                "note": why}
        if video_problem:
            out["note"] += " | " + video_problem
        return out

    if video_problem:
        return {"error": video_problem}

    if video_path is None:
        tok = yt_access_token(channel, opener=opener)
        if "error" in tok:
            return tok
        session, err = _yt_init_session(tok["access_token"], payload, None,
                                        "video/mp4", transport or _raw_request)
        if err:
            return err
        return {"dry_run": False, "platform": "youtube", "channel": channel,
                "upload_session": session, "video_url": video_url,
                "note": "session ban gaya — bytes yahan download nahi hote; "
                        "media bytes bhejo (URI log mat karo)"}

    mime = (mimetypes.guess_type(video_path)[0] if video_path else None) or "video/mp4"
    tok = yt_access_token(channel, opener=opener)
    if "error" in tok:
        return tok
    session, err = _yt_init_session(tok["access_token"], payload, size, mime,
                                    transport or _raw_request)
    if err:
        return err
    video, err = _yt_send_bytes(session, video_path, size,
                                transport or _raw_request, chunk_size,
                                max_retries, sleep, progress)
    if err:
        return {"dry_run": False, "platform": "youtube", "channel": channel, **err}
    if not isinstance(video, dict) or not video.get("id"):
        return {"dry_run": False, "platform": "youtube", "channel": channel,
                "error": "video id nahi mila"}
    return {"dry_run": False, "platform": "youtube", "channel": channel,
            "video_id": video["id"], "privacy": privacy,
            "video_bytes": size,
            "url": f"https://youtu.be/{video['id']}"}
```
