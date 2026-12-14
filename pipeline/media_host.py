"""#05 IG public temp media host — Meta ko public URL chahiye, raasta tay.

Pehla raasta (sabse saaf): Facebook Login wala Meta app ho toh
resumable upload — video ke bytes seedha rupload.facebook.com ko,
public host ki zaroorat hi nahi. Instagram Login wale app mein ye
nahi chalta, wahan public video_url pakka chahiye.

Public URL ke free, no-card raaste (chhoti umar, publish ke liye hi):
1. Litterbox (catbox.moe ka temp): bina account, 1h/12h/24h/72h,
   direct link. Reel publish hote hi kaam khatm, file khud ud jayegi.
2. Supabase Storage public/signed URL: apna project (#02) bane tab —
   signed URL ki umar publish window se zyada rakho (kam se kam 2h).
3. tmpfiles jaisi temp host: sirf backup, umar chhoti, bharosa kam.
BAN: Cloudflare R2 (card maangta hai — no-card niyam), Papa ka B2
(sirf Papa ka), Google Drive share link (direct video URL nahi banta,
Meta fetch fail hota hai), fbcdn/Meta CDN link.

Niyam: URL https, direct .mp4, HEAD par 200 + content-type video/*,
koi login/cookie nahi. Container banne ke baad Meta fetch karta hai,
isliye URL publish FINISHED hone tak zinda rahe.
"""
import os, urllib.parse, urllib.request, uuid

GRAPH = "https://graph.facebook.com/v21.0"
OPTIONS = [
    {"id": "resumable", "name": "Meta resumable upload (rupload)",
     "needs": "Facebook Login wala Meta app + IG professional + token",
     "card": False, "public_url": False, "rank": 1},
    {"id": "litterbox", "name": "Litterbox temp host (72h tak)",
     "needs": "kuch nahi — bina account", "card": False,
     "public_url": True, "rank": 2},
    {"id": "supabase_signed", "name": "Supabase Storage signed/public URL",
     "needs": "Supabase project (#02) + bucket", "card": False,
     "public_url": True, "rank": 3},
    {"id": "tmpfiles", "name": "tmpfiles.org (backup hi)",
     "needs": "kuch nahi", "card": False, "public_url": True, "rank": 4},
]
BANNED = ["cloudflare_r2_card", "papa_b2", "drive_share_link", "fbcdn_link"]

def plan(login_type="facebook", supabase_ready=False):
    """Kaunsa raasta chalega — faisla code mein, andaza nahi."""
    if login_type == "facebook":
        return {"route": "resumable", "public_url_needed": False,
                "note": "bytes seedha Meta ko; host ka jhanjhat nahi"}
    if supabase_ready:
        return {"route": "supabase_signed", "public_url_needed": True,
                "note": "signed URL umar >=2h rakho, publish ke baad delete"}
    return {"route": "litterbox", "public_url_needed": True,
            "note": "24h/72h temp link; publish FINISHED ke baad kaam khatm"}

def validate_public_url(url, opener=None):
    """Meta fetch se pehle jaanch: https, direct mp4/mov, HEAD 200."""
    p = urllib.parse.urlparse(url or "")
    problems = []
    if p.scheme != "https":
        problems.append("https nahi hai")
    if not p.path.lower().endswith((".mp4", ".mov")):
        problems.append("direct .mp4/.mov link nahi lagta")
    if "drive.google" in p.netloc or "fbcdn" in p.netloc:
        problems.append("ye host Meta fetch par fail hota hai (Drive/fbcdn)")
    if problems:
        return {"ok": False, "problems": problems}
    if opener is not None:
        status, headers = opener(url)
        ctype = (headers or {}).get("Content-Type", "")
        if status != 200:
            problems.append(f"HEAD status {status}")
        if ctype and not ctype.startswith("video/"):
            problems.append(f"content-type video nahi: {ctype}")
    return {"ok": not problems, "problems": problems}

def litterbox_upload(path, retention="72h", opener=None):
    """Temp public URL banao. retention: 1h/12h/24h/72h.
    opener(url, body, headers)->text test ke liye; asal mein urllib."""
    if retention not in ("1h", "12h", "24h", "72h"):
        raise ValueError("retention sirf 1h/12h/24h/72h")
    size = os.path.getsize(path)
    if size > 300 * 1024 * 1024:
        raise ValueError("300MB se badi reel Meta bhi nahi lega — halki copy banao")
    boundary = uuid.uuid4().hex
    with open(path, "rb") as f:
        data = f.read()
    body = b""
    for name, val in (("reqtype", "fileupload"), ("time", retention)):
        body += (f"--{boundary}\r\nContent-Disposition: form-data; "
                 f"name=\"{name}\"\r\n\r\n{val}\r\n").encode()
    fname = os.path.basename(path).replace('"', "").replace("\\", "_")
    body += (f"--{boundary}\r\nContent-Disposition: form-data; "
             f'name="fileToUpload"; filename="{fname}"\r\n'
             "Content-Type: video/mp4\r\n\r\n").encode() + data
    body += f"\r\n--{boundary}--\r\n".encode()
    url = "https://litterbox.catbox.moe/resources/internals/api.php"
    headers = {"Content-Type": f"multipart/form-data; boundary={boundary}",
               "User-Agent": "channel-manager/1.0 (temp media host)"}
    if opener is not None:
        text = opener(url, body, headers)
    else:
        req = urllib.request.Request(url, data=body, headers=headers)
        with urllib.request.urlopen(req, timeout=600) as r:
            text = r.read().decode().strip()
    if not text.startswith("https://"):
        raise RuntimeError(f"Litterbox ne URL nahi diya: {text[:120]}")
    return {"url": text.strip(), "retention": retention, "route": "litterbox",
            "note": "publish FINISHED hone tak link zinda rahega, phir khud udega"}

def supabase_signed_url(object_path, expires_in=7200, env=None, opener=None):
    """Supabase Storage signed URL (service key env se, code mein nahi).
    Bucket private rakho, signed link hi bahar jaye."""
    env = env if env is not None else os.environ
    base = (env.get("SUPABASE_URL") or "").strip()
    # Khaali SUPABASE_SERVICE_KEY asal ROLE key ko na roke (P0 jad)
    key = ((env.get("SUPABASE_SERVICE_KEY") or "").strip()
           or (env.get("SUPABASE_SERVICE_ROLE_KEY") or "").strip())
    bucket = env.get("SUPABASE_MEDIA_BUCKET", "media-temp")
    import re as _re
    if not _re.fullmatch(r"[A-Za-z0-9_-]{1,64}", str(bucket or "")) \
            or not _re.fullmatch(r"[A-Za-z0-9_/-]{1,240}\.[A-Za-z0-9]{2,5}",
                                 str(object_path or "")) \
            or ".." in str(object_path):
        return {"error": "bucket/object_path surakshit nahi hai"}
    if not base or not key:
        return {"error": "SUPABASE_URL/SUPABASE_SERVICE_KEY env mein nahi — "
                         "tab tak Litterbox raasta chalega"}
    import json as _json
    import urllib.parse as _up
    url = (f"{base.rstrip('/')}/storage/v1/object/sign/{bucket}/"
           f"{_up.quote(object_path)}")
    payload = _json.dumps({"expiresIn": expires_in}).encode()
    headers = {"Authorization": f"Bearer {key}", "apikey": key,
               "Content-Type": "application/json"}
    if opener is not None:
        d = opener(url, payload, headers)
    else:
        req = urllib.request.Request(url, data=payload, headers=headers)
        with urllib.request.urlopen(req, timeout=60) as r:
            d = _json.loads(r.read())
    signed = d.get("signedURL") or d.get("signedUrl") or ""
    full = signed if signed.startswith("http") else base.rstrip("/") + "/storage/v1" + signed
    return {"url": full, "expires_in_s": expires_in, "route": "supabase_signed"}

def ig_container_payload(ig_user_id, caption, video_url=None, resumable=False,
                         cover_url=None, location_id=None, share_to_feed=True):
    """POST /{ig}/media ka payload. Resumable mein video_url nahi jata,
    jawab mein rupload uri aayega jis par bytes bhejne hain."""
    payload = {"media_type": "REELS", "caption": caption,
               "share_to_feed": str(share_to_feed).lower()}
    if resumable:
        payload["upload_type"] = "resumable"
    else:
        check = validate_public_url(video_url)
        if not check["ok"]:
            raise ValueError("video_url theek nahi: " + "; ".join(check["problems"]))
        payload["video_url"] = video_url
    if cover_url:
        payload["cover_url"] = cover_url
    if location_id:
        payload["location_id"] = location_id
    return {"method": "POST", "url": f"{GRAPH}/{ig_user_id}/media",
            "params": payload,
            "next": ("rupload uri par offset/file_size header ke saath bytes bhejo, "
                     "phir status_code FINISHED ka intezaar, phir media_publish"
                     if resumable else
                     "status_code FINISHED ka intezaar (URL tab tak zinda), "
                     "phir media_publish")}
