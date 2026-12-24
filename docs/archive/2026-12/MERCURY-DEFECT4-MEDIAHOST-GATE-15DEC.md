# Mercury Defect4 — media_host.py gate (15 Dec 2026, 07:20 IST jaanch)

Gap: plan unknown login_type par litterbox, validate_public_url
non-str crash/userinfo/fragment/gair-443 port/localhost-private IP/
missing content-type pass/opener exception leak, litterbox dir/empty/
non-mp4/symlink/CRLF filename/response bina jaanch echo, supabase
http-private base/expires malformed/empty signed par bogus success URL/
evil-host signed, ig_container id traversal/caption-cover-location
bina jaanch.

Mercury round: 28,054 token — pehla draft probe 81/81 PASS (plan,
validate saare block + opener malformed/no-echo, litterbox file/
symlink/CRLF/response gate, supabase base/key/expires/signed-host
gate, ig payload id/caption/cover/location gate).

Apply notes: neeche ka block pipeline/media_host.py ki poori jagah
(interface wahi). Asal pipeline mein apply abhi NAHI. Kuch post nahi
hua, posting taale band. Agla gap media_probe.

```python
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
import ipaddress
import json
import os
import re
import stat
import urllib.parse
import urllib.request
import uuid
from collections.abc import Mapping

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

_VALID_VIDEO_EXTS = (".mp4", ".mov")
_VALID_IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")


def _host_issues(host):
    issues = []
    if not host:
        issues.append("host nahi hai")
        return issues
    h = host.lower().rstrip(".")
    if h == "localhost" or h.endswith(".local"):
        issues.append("localhost/.local allowed nahi")
    if h in ("drive.google.com", "fbcdn.net", "fbcdn.com", "drive.usercontent.google.com") or \
            h.endswith((".drive.google.com", ".fbcdn.net", ".fbcdn.com", ".drive.usercontent.google.com")):
        issues.append("forbidden host")
    try:
        ip = ipaddress.ip_address(h)
        if ip.is_private or ip.is_loopback or ip.is_link_local:
            issues.append("private/loopback/link-local allowed nahi")
    except ValueError:
        pass
    return issues


def _validate_url_with_exts(url, exts, opener=None):
    problems = []
    if not isinstance(url, str):
        problems.append("URL string hona chahiye")
        return {"ok": False, "problems": problems}
    if url != url.strip() or any(ch.isspace() for ch in url):
        problems.append("URL mein whitespace allowed nahi")
    u = url.strip()
    if not u:
        problems.append("URL khaali hai")
        return {"ok": False, "problems": problems}
    if "\r" in u or "\n" in u or any(ord(ch) < 32 for ch in u):
        problems.append("URL mein control chars allowed nahi")
    try:
        p = urllib.parse.urlparse(u)
    except ValueError:
        problems.append("URL parse nahi hua")
        return {"ok": False, "problems": problems}

    if p.scheme != "https":
        problems.append("https chahiye")
    if not p.hostname:
        problems.append("host nahi hai")
    else:
        if p.username is not None or p.password is not None:
            problems.append("userinfo allowed nahi")
        if p.fragment:
            problems.append("fragment allowed nahi")
        try:
            port = p.port
        except ValueError:
            problems.append("port galat hai")
        else:
            if port is not None and port != 443:
                problems.append("port sirf 443 chahiye")
        problems.extend(_host_issues(p.hostname))
    if not p.path.lower().endswith(exts):
        problems.append("path extension galat hai")

    if problems:
        return {"ok": False, "problems": problems}

    if opener is not None:
        try:
            result = opener(url)
        except Exception:
            problems.append("opener fail hua")
        else:
            if not (isinstance(result, tuple) and len(result) == 2):
                problems.append("opener result galat hai")
            else:
                status, headers = result
                if not isinstance(status, (int, bool)):
                    problems.append("status galat hai")
                elif status != 200:
                    problems.append("status 200 nahi hai")
                if not isinstance(headers, Mapping):
                    problems.append("headers galat hain")
                else:
                    ctype = None
                    for k, v in headers.items():
                        if str(k).lower() == "content-type":
                            ctype = v
                            break
                    if ctype is None:
                        problems.append("Content-Type missing hai")
                    elif not str(ctype).strip().lower().startswith("video/"):
                        problems.append("Content-Type video nahi hai")

    return {"ok": not problems, "problems": problems}


def plan(login_type="facebook", supabase_ready=False):
    """Kaunsa raasta chalega — faisla code mein, andaza nahi."""
    if not isinstance(login_type, str):
        raise ValueError("login_type string hona chahiye")
    lt = login_type.strip().lower()
    if lt not in ("facebook", "instagram"):
        raise ValueError("login_type sirf facebook/instagram")
    if not isinstance(supabase_ready, bool):
        raise ValueError("supabase_ready bool hona chahiye")

    if lt == "facebook":
        return {"route": "resumable", "public_url_needed": False,
                "note": "bytes seedha Meta ko; host ka jhanjhat nahi"}
    if supabase_ready:
        return {"route": "supabase_signed", "public_url_needed": True,
                "note": "signed URL umar >=2h rakho, publish ke baad delete"}
    return {"route": "litterbox", "public_url_needed": True,
            "note": "24h/72h temp link; publish FINISHED ke baad kaam khatm"}


def validate_public_url(url, opener=None):
    """Meta fetch se pehle jaanch: https, direct mp4/mov, HEAD 200."""
    return _validate_url_with_exts(url, _VALID_VIDEO_EXTS, opener)


def litterbox_upload(path, retention="72h", opener=None):
    """Temp public URL banao. retention: 1h/12h/24h/72h.
    opener(url, body, headers)->text test ke liye; asal mein urllib."""
    if retention not in ("1h", "12h", "24h", "72h"):
        raise ValueError("retention sirf 1h/12h/24h/72h")
    if not isinstance(path, str):
        raise ValueError("path string hona chahiye")
    if not os.path.exists(path):
        raise ValueError("file maujood nahi hai")
    if os.path.islink(path):
        raise ValueError("symlink allowed nahi")
    if not os.path.isfile(path):
        raise ValueError("regular file banao")
    mode = os.stat(path).st_mode
    if stat.S_ISFIFO(mode):
        raise ValueError("fifo allowed nahi")
    size = os.path.getsize(path)
    if size <= 0:
        raise ValueError("file khaali hai")
    if size > 300 * 1024 * 1024:
        raise ValueError("300MB se badi reel Meta bhi nahi lega — halki copy banao")

    base_name = os.path.basename(path)
    lower_name = base_name.lower()
    if not lower_name.endswith((".mp4", ".mov")):
        raise ValueError("suffix sirf .mp4/.mov")
    if "." in base_name:
        stem, _, raw_ext = base_name.rpartition(".")
        ext = "." + raw_ext.lower() if raw_ext.lower() in ("mp4", "mov") else ".mp4"
    else:
        stem, ext = base_name, ".mp4"

    cleaned_stem = []
    for ch in stem:
        if ch in '\r\n"\'\\/':
            continue
        if ord(ch) < 32 or ord(ch) == 127:
            continue
        cleaned_stem.append(ch)
    cleaned_stem = "".join(cleaned_stem).strip()
    fname = cleaned_stem + ext if cleaned_stem else "reel.mp4"

    boundary = uuid.uuid4().hex
    with open(path, "rb") as f:
        data = f.read()
    body_parts = []
    for name, val in (("reqtype", "fileupload"), ("time", retention)):
        body_parts.append(
            (f"--{boundary}\r\nContent-Disposition: form-data; "
             f'name="{name}"\r\n\r\n{val}\r\n').encode()
        )
    body_parts.append(
        (f"--{boundary}\r\nContent-Disposition: form-data; "
         f'name="fileToUpload"; filename="{fname}"\r\n'
         "Content-Type: video/mp4\r\n\r\n").encode()
    )
    body_parts.append(data)
    body_parts.append(f"\r\n--{boundary}--\r\n".encode())
    body = b"".join(body_parts)

    url = "https://litterbox.catbox.moe/resources/internals/api.php"
    headers = {"Content-Type": f"multipart/form-data; boundary={boundary}",
               "User-Agent": "channel-manager/1.0 (temp media host)"}

    if opener is not None:
        try:
            text = opener(url, body, headers)
        except Exception:
            raise RuntimeError("Litterbox upload fail hua") from None
    else:
        req = urllib.request.Request(url, data=body, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                raw = r.read(65536)
        except Exception:
            raise RuntimeError("Litterbox upload fail hua") from None
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise RuntimeError("Litterbox response decode fail hua") from None

    if not isinstance(text, str):
        raise RuntimeError("Litterbox response galat hai")
    text = text.strip()
    if "\n" in text or "\r" in text:
        raise RuntimeError("Litterbox response galat hai")
    check = validate_public_url(text)
    if not check["ok"]:
        raise RuntimeError("Litterbox ne galat URL diya")

    return {"url": text, "retention": retention, "route": "litterbox",
            "note": "publish FINISHED hone tak link zinda rahega, phir khud udega"}


def _base_url_problems(url):
    problems = []
    if not isinstance(url, str) or url != url.strip() or any(ch.isspace() for ch in url):
        problems.append("base URL galat hai")
        return problems
    if "\r" in url or "\n" in url or any(ord(ch) < 32 for ch in url):
        problems.append("base URL mein control chars allowed nahi")
    try:
        p = urllib.parse.urlsplit(url)
    except ValueError:
        problems.append("base URL parse nahi hua")
        return problems
    if p.scheme != "https":
        problems.append("base https hona chahiye")
    if not p.hostname:
        problems.append("base host chahiye")
    if p.username is not None or p.password is not None:
        problems.append("base userinfo allowed nahi")
    if p.query:
        problems.append("base query allowed nahi")
    if p.fragment:
        problems.append("base fragment allowed nahi")
    if p.hostname:
        problems.extend(_host_issues(p.hostname))
    try:
        p.port
    except ValueError:
        problems.append("base port galat hai")
    return problems


def supabase_signed_url(object_path, expires_in=7200, env=None, opener=None):
    """Supabase Storage signed URL (service key env se, code mein nahi).
    Bucket private rakho, signed link hi bahar jaye."""
    if env is None:
        env = os.environ
    if not isinstance(env, Mapping):
        return {"error": "env mapping hona chahiye"}

    if isinstance(expires_in, bool) or not isinstance(expires_in, int):
        return {"error": "expires_in integer hona chahiye"}
    if not 3600 <= expires_in <= 604800:
        return {"error": "expires_in range 3600-604800 hai"}

    base = (env.get("SUPABASE_URL") or "").strip()
    if not base or _base_url_problems(base):
        return {"error": "SUPABASE_URL galat hai"}

    key_raw = env.get("SUPABASE_SERVICE_KEY") or env.get("SUPABASE_SERVICE_ROLE_KEY") or ""
    if not isinstance(key_raw, str):
        return {"error": "service key string hona chahiye"}
    key = key_raw.strip()
    if not key:
        return {"error": "SUPABASE_SERVICE_KEY env mein nahi — tab tak Litterbox raasta chalega"}
    if any(ch.isspace() for ch in key) or "\r" in key or "\n" in key:
        return {"error": "service key mein whitespace allowed nahi"}
    if len(key) > 10000:
        return {"error": "service key bahut lambi hai"}

    bucket = env.get("SUPABASE_MEDIA_BUCKET", "media-temp")
    if not isinstance(bucket, str):
        return {"error": "bucket string hona chahiye"}
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", bucket):
        return {"error": "bucket surakshit nahi hai"}

    if not isinstance(object_path, str) or not object_path:
        return {"error": "object_path galat hai"}
    if object_path.startswith("/") or "//" in object_path or "\\" in object_path:
        return {"error": "object_path galat hai"}
    if any(ord(ch) < 32 for ch in object_path):
        return {"error": "object_path mein control chars allowed nahi"}
    if ".." in object_path:
        return {"error": "object_path mein '..' allowed nahi"}
    if not re.fullmatch(r"[A-Za-z0-9_/-]{1,240}\.[A-Za-z0-9]{2,5}", object_path):
        return {"error": "object_path format galat hai"}

    sign_url = base.rstrip("/") + "/storage/v1/object/sign/" + bucket + "/" + urllib.parse.quote(object_path, safe="/")
    payload = json.dumps({"expiresIn": expires_in}).encode()
    headers = {"Authorization": f"Bearer {key}", "apikey": key,
               "Content-Type": "application/json"}

    if opener is not None:
        try:
            d = opener(sign_url, payload, headers)
        except Exception:
            return {"error": "Supabase request fail hua"}
        if not isinstance(d, Mapping):
            return {"error": "Supabase response galat hai"}
    else:
        req = urllib.request.Request(sign_url, data=payload, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read(65536)
        except Exception:
            return {"error": "Supabase request fail hua"}
        try:
            d = json.loads(raw.decode("utf-8"))
        except Exception:
            return {"error": "Supabase response galat hai"}
        if not isinstance(d, Mapping):
            return {"error": "Supabase response galat hai"}

    signed = d.get("signedURL") or d.get("signedUrl") or ""
    if not isinstance(signed, str) or not signed.strip():
        return {"error": "signedURL missing hai"}
    signed = signed.strip()

    if any(ch.isspace() for ch in signed) or "\r" in signed or "\n" in signed or "\\" in signed:
        return {"error": "signedURL galat hai"}

    base_host = urllib.parse.urlsplit(base).hostname
    if signed.startswith("https://"):
        try:
            sp = urllib.parse.urlsplit(signed)
        except ValueError:
            return {"error": "signedURL galat hai"}
        if sp.scheme != "https":
            return {"error": "signedURL https hona chahiye"}
        if not sp.hostname or sp.hostname.lower() != base_host.lower():
            return {"error": "signedURL ka host base se alag hai"}
        if sp.username is not None or sp.password is not None:
            return {"error": "signedURL userinfo allowed nahi"}
        full = signed
    elif signed.startswith("/object/sign/"):
        if "//" in signed:
            return {"error": "signedURL galat hai"}
        full = base.rstrip("/") + "/storage/v1" + signed
    elif signed.startswith("/storage/v1/object/sign/"):
        if "//" in signed:
            return {"error": "signedURL galat hai"}
        full = base.rstrip("/") + signed
    else:
        return {"error": "signedURL format galat hai"}

    if "\\" in full or "\r" in full or "\n" in full:
        return {"error": "signedURL galat hai"}

    return {"url": full, "expires_in_s": expires_in, "route": "supabase_signed"}


def ig_container_payload(ig_user_id, caption, video_url=None, resumable=False,
                         cover_url=None, location_id=None, share_to_feed=True):
    """POST /{ig}/media ka payload. Resumable mein video_url nahi jata,
    jawab mein rupload uri aayega jis par bytes bhejne hain."""
    if not isinstance(ig_user_id, str) or not ig_user_id.isdigit() or not (5 <= len(ig_user_id) <= 30):
        raise ValueError("ig_user_id digits 5-30 hona chahiye")
    if not isinstance(caption, str):
        raise ValueError("caption string hona chahiye")
    if "\x00" in caption:
        raise ValueError("caption mein NUL allowed nahi")
    if len(caption) > 2200:
        raise ValueError("caption 2200 chars se zyada nahi ho sakta")
    if not isinstance(resumable, bool):
        raise ValueError("resumable bool hona chahiye")
    if not isinstance(share_to_feed, bool):
        raise ValueError("share_to_feed bool hona chahiye")

    if cover_url is not None:
        cover_check = _validate_url_with_exts(cover_url, _VALID_IMAGE_EXTS)
        if not cover_check["ok"]:
            raise ValueError("cover_url invalid hai")
    if location_id is not None:
        if not isinstance(location_id, str) or not location_id.isdigit():
            raise ValueError("location_id sirf digits ho sakte hain")

    if not resumable:
        if not isinstance(video_url, str):
            raise ValueError("video_url chahiye")
        video_check = validate_public_url(video_url)
        if not video_check["ok"]:
            raise ValueError("video_url invalid hai")

    payload = {"media_type": "REELS", "caption": caption,
               "share_to_feed": str(share_to_feed).lower()}
    if resumable:
        payload["upload_type"] = "resumable"
    else:
        payload["video_url"] = video_url
    if cover_url is not None:
        payload["cover_url"] = cover_url
    if location_id is not None:
        payload["location_id"] = location_id

    next_step = (
        "rupload uri par offset/file_size header ke saath bytes bhejo, "
        "phir status_code FINISHED ka intezaar, phir media_publish"
        if resumable else
        "status_code FINISHED ka intezaar (URL tab tak zinda), "
        "phir media_publish"
    )
    return {"method": "POST", "url": f"{GRAPH}/{ig_user_id}/media",
            "params": payload, "next": next_step}
```
