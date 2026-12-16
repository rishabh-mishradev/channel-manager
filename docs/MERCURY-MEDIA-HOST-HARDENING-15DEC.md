# MERCURY — media_host semantic hardening (15 Dec 2026)

Draft hi hai, asal pipeline apply **nahi** kiya. Unapplied draft gin-ti: pehle 5 + ye = **6**. 10 par ya repeat gap par pehle apply lane.

## Gap (probe se sabit, untouched, repeat nahi)
- `validate_public_url` ok=True deta tha: `2130706433` (integer IP=127.0.0.1), `0177.0.0.1` (octal), `0x7f000001` (hex), `100.64.0.1` (CGNAT), `224.0.0.1` (multicast), `%31%32%37.0.0.1` (percent-encoded host), `evil%2efbcdn.net` (encoded dot).
- `supabase_signed_url` jawab ka signedURL bina bucket/object milan ke maan leta tha: dusra bucket, `../other.mp4`, fragment — sab url bankar wapas.
- `ig_container_payload` caption mein 31 hashtag aur 100-digit location_id maan leta tha.

## Mercury rounds (low, max 65536, ek-ek call, kul 78,996 token)
- R1 (45,910): module zyadatar sahi, test 60/64; chook — `_parse_numeric_ip` dotted roop mein `IPv4Address(tuple)` banata tha (tuple invalid, error catch hokar None), isliye dotted numeric IP (0177.0.0.1, 0x7f.0.0.1, 127.1, 127.0.1) block nahi hue.
- Corrected R2 (33,086): sirf wahi jad theek, inet_aton arth (a.b.c mein c 16-bit, a.b mein b 24-bit), scope regression nahi (diff sirf _parse_numeric_ip).

## Test (offline /tmp overlay, network-zero, asal pipeline untouched)
- Naya test **64/64 PASS** (test import par Muse splice: sys.path insert, maujooda tests jaisa).
- Overlay maujooda: master_checklist 18/18, posting batch3 27/27, generate_lifecycle 11/11, security-14dec PASS.
- Muse probe: saare gap case block, asal public IP/IPv6/CDN ok, signed sahi bucket/path ok, dusra bucket/traversal/fragment/token-missing error, generation/seg1/file.mp4 signed ok.

## Apply-ready
Poori file replacement `pipeline/media_host.py` + naya test `pipeline/tests/test_media_host_hardening_15dec.py`, phir poori suite laptop samet.
**Apply-note (caller bug, draft se bahar):** `supabase_sync.upload_media` env2 mein `SUPABASE_MEDIA_BUCKET` set nahi karta (default media-temp) — custom bucket par signed path mismatch hokar ab error aayega; apply lane mein wahan bucket set karna hai. `renew_signed_url` pehle se set karta hai.

## Behaviour badlav (owner ko batana hai)
- Numeric IP ke saare roop (integer/octal/hex/dotted-short), percent-encoded host, CGNAT/multicast/reserved/documentation IP literal band; asal public IP aur naam wala CDN host chalega.
- SignedURL host+bucket+object path+token milan lazmi; fragment/userinfo/traversal band.
- Caption 30 se zyada hashtag band; location_id 20 digit se zyada band.
- litterbox fname bidi/control saaf, stem 80 char cap.

## NOT VERIFIED
Live Meta fetch, asal Litterbox/Supabase signed URL, public dotted-short asal resolver vyavhaar, IPv6 ke aur roop. Koi post/deploy/push/network/secrets/migration nahi, posting taale band.

## Poori replacement file — pipeline/media_host.py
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

# Numeric IP ranges jo block hain (IPv4 + IPv6)
_BLOCKED_NETWORKS = [
    ipaddress.ip_network("0.0.0.0/8"),        # "this network" / unspecified
    ipaddress.ip_network("10.0.0.0/8"),       # private
    ipaddress.ip_network("100.64.0.0/10"),    # CGNAT shared
    ipaddress.ip_network("127.0.0.0/8"),      # loopback
    ipaddress.ip_network("169.254.0.0/16"),   # link-local
    ipaddress.ip_network("172.16.0.0/12"),    # private
    ipaddress.ip_network("192.0.0.0/24"),     # IETF protocol assignments
    ipaddress.ip_network("192.0.2.0/24"),     # TEST-NET-1 documentation
    ipaddress.ip_network("192.168.0.0/16"),   # private
    ipaddress.ip_network("198.18.0.0/15"),    # benchmarking
    ipaddress.ip_network("198.51.100.0/24"),  # TEST-NET-2 documentation
    ipaddress.ip_network("203.0.113.0/24"),   # TEST-NET-3 documentation
    ipaddress.ip_network("224.0.0.0/4"),      # multicast
    ipaddress.ip_network("240.0.0.0/4"),      # reserved
    ipaddress.ip_network("255.255.255.255/32"),
    ipaddress.ip_network("::/128"),            # unspecified
    ipaddress.ip_network("::1/128"),           # loopback
    ipaddress.ip_network("fc00::/7"),          # unique local
    ipaddress.ip_network("fe80::/10"),         # link-local
    ipaddress.ip_network("ff00::/8"),          # multicast
    ipaddress.ip_network("2001:db8::/32"),     # documentation
]

_BIDI_CHARS = frozenset(
    "\u200e\u200f\u202a\u202b\u202c\u202d\u202e"
    "\u2066\u2067\u2068\u2069"
)


def _decode_host(host):
    """Percent-decode host for validation."""
    try:
        return urllib.parse.unquote(host)
    except Exception:
        return host


def _parse_numeric_ip(host):
    """Parse non-standard numeric IP forms (integer, octal, hex, dotted-short).
    Returns ipaddress.IPv4Address or None."""
    h = host.lower().strip()
    if not h:
        return None

    # Standard dotted decimal
    try:
        return ipaddress.ip_address(h)
    except ValueError:
        pass

    # Single integer form (decimal, hex, octal)
    if "." not in h:
        try:
            if h.startswith("0x"):
                n = int(h, 16)
            elif h.startswith("0o"):
                n = int(h[2:], 8)
            elif h.startswith("0") and len(h) > 1 and all(c in "01234567" for c in h):
                n = int(h, 8)
            elif h.isdigit():
                n = int(h)
            else:
                return None
            if 0 <= n <= 0xFFFFFFFF:
                return ipaddress.IPv4Address(n)
            return None
        except (ValueError, OverflowError):
            return None

    # Dotted form with possible octal/hex components
    parts = h.split(".")
    if not 2 <= len(parts) <= 4:
        return None

    try:
        nums = []
        for part in parts:
            if not part:
                return None
            if part.startswith("0x"):
                n = int(part, 16)
            elif part.startswith("0o"):
                n = int(part[2:], 8)
            elif part.startswith("0") and len(part) > 1 and all(c in "01234567" for c in part):
                n = int(part, 8)
            elif part.isdigit():
                n = int(part)
            else:
                return None
            nums.append(n)

        if len(nums) == 4:
            # Standard dotted quad: each part 0-255
            if any(n > 255 for n in nums):
                return None
            value = (nums[0] << 24) | (nums[1] << 16) | (nums[2] << 8) | nums[3]
            return ipaddress.IPv4Address(value)

        if len(nums) == 3:
            # a.b.c: c is 16-bit
            if nums[0] > 255 or nums[1] > 255 or nums[2] > 0xFFFF:
                return None
            value = (nums[0] << 24) | (nums[1] << 16) | nums[2]
            return ipaddress.IPv4Address(value)

        if len(nums) == 2:
            # a.b: b is 24-bit
            if nums[0] > 255 or nums[1] > 0xFFFFFF:
                return None
            value = (nums[0] << 24) | nums[1]
            return ipaddress.IPv4Address(value)
    except (ValueError, OverflowError, IndexError):
        return None
    return None


def _host_issues(host):
    issues = []
    if not host:
        issues.append("host nahi hai")
        return issues

    # Percent-decode for checks
    decoded_host = _decode_host(host)

    # Decoded host should not contain URL-special chars
    if any(c in decoded_host for c in "/\\?#@"):
        issues.append("host mein invalid chars hain")
        return issues

    h = decoded_host.lower().rstrip(".")
    if not h:
        issues.append("host nahi hai")
        return issues

    if h == "localhost" or h.endswith(".local"):
        issues.append("localhost/.local allowed nahi")

    forbidden_exact = ("drive.google.com", "fbcdn.net", "fbcdn.com",
                       "drive.usercontent.google.com")
    forbidden_suffix = (".drive.google.com", ".fbcdn.net", ".fbcdn.com",
                        ".drive.usercontent.google.com")
    if h in forbidden_exact or h.endswith(forbidden_suffix):
        issues.append("forbidden host")

    # Numeric IP checks
    ip = None
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        ip = _parse_numeric_ip(h)

    if ip is not None:
        blocked = False
        for net in _BLOCKED_NETWORKS:
            if ip.version == net.version and ip in net:
                blocked = True
                break
        if blocked:
            issues.append("private/loopback/link-local/reserved allowed nahi")
        elif ip.is_private or ip.is_loopback or ip.is_link_local:
            issues.append("private/loopback/link-local allowed nahi")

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

    # Bidi/control char cleanup + length cap
    cleaned_stem = []
    for ch in stem:
        if ch in '\r\n"\'\\/':
            continue
        if ord(ch) < 32 or ord(ch) == 127:
            continue
        if ch in _BIDI_CHARS:
            continue
        cleaned_stem.append(ch)
    cleaned_stem = "".join(cleaned_stem).strip()
    if len(cleaned_stem) > 80:
        cleaned_stem = cleaned_stem[:80]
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
    if p.path not in ("", "/"):
        problems.append("base path '/' hona chahiye")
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

    # Parse signedURL to determine form
    try:
        sp = urllib.parse.urlsplit(signed)
    except ValueError:
        return {"error": "signedURL galat hai"}

    if sp.fragment:
        return {"error": "signedURL fragment allowed nahi"}
    if sp.username is not None or sp.password is not None:
        return {"error": "signedURL userinfo allowed nahi"}

    if signed.startswith("https://"):
        if sp.scheme != "https":
            return {"error": "signedURL https hona chahiye"}
        if not sp.hostname or sp.hostname.lower() != base_host.lower():
            return {"error": "signedURL ka host base se alag hai"}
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

    # Re-parse full URL for path verification
    try:
        fp = urllib.parse.urlsplit(full)
    except ValueError:
        return {"error": "signedURL galat hai"}

    if fp.fragment:
        return {"error": "signedURL fragment allowed nahi"}
    if fp.username is not None or fp.password is not None:
        return {"error": "signedURL userinfo allowed nahi"}

    # Verify path: /storage/v1/object/sign/<bucket>/<object_path>
    path = fp.path
    expected_prefix = f"/storage/v1/object/sign/{bucket}/"
    if not path.startswith(expected_prefix):
        return {"error": "signedURL bucket/path mismatch hai"}

    signed_object = path[len(expected_prefix):]
    try:
        decoded_signed_object = urllib.parse.unquote(signed_object)
    except Exception:
        return {"error": "signedURL object path decode fail hua"}

    if decoded_signed_object != object_path:
        return {"error": "signedURL object path mismatch hai"}

    if ".." in signed_object or ".." in decoded_signed_object:
        return {"error": "signedURL traversal allowed nahi"}

    # Token query parameter zaroori hai
    if not fp.query:
        return {"error": "signedURL token missing hai"}
    qs = urllib.parse.parse_qs(fp.query)
    if "token" not in qs or not qs["token"] or not qs["token"][0]:
        return {"error": "signedURL token missing hai"}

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

    # Instagram limit: 30 hashtags per caption
    hashtag_count = len(re.findall(r"#\w+", caption))
    if hashtag_count > 30:
        raise ValueError("caption mein 30 se zyada hashtag allowed nahi")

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
        if len(location_id) > 20:
            raise ValueError("location_id 20 digits se zyada nahi ho sakta (Instagram location IDs chhote hote hain)")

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

## Naya test — pipeline/tests/test_media_host_hardening_15dec.py
```python
import os
import re
import tempfile
import unittest

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import media_host


class TestHostValidation(unittest.TestCase):
    """validate_public_url host jaanch — numeric IP roop, encoded bypass."""

    def _assert_blocked(self, url):
        result = media_host.validate_public_url(url)
        self.assertFalse(result["ok"], f"expected blocked: {url}")
        self.assertTrue(result["problems"], f"expected problems: {url}")

    def _assert_allowed(self, url):
        result = media_host.validate_public_url(url)
        self.assertTrue(result["ok"], f"expected allowed: {url} -> {result['problems']}")

    # --- asal public IP / naam wala host ---

    def test_public_ip_literal_allowed(self):
        self._assert_allowed("https://8.8.8.8/video.mp4")

    def test_named_host_allowed(self):
        self._assert_allowed("https://example.com/video.mp4")

    def test_litter_catbox_moe_allowed(self):
        self._assert_allowed("https://litter.catbox.moe/video.mp4")

    # --- numeric IP roop ---

    def test_integer_ip_blocked(self):
        self._assert_blocked("https://2130706433/video.mp4")  # 127.0.0.1

    def test_octal_ip_blocked(self):
        self._assert_blocked("https://0177.0.0.1/video.mp4")

    def test_octal_integer_blocked(self):
        self._assert_blocked("https://017700000001/video.mp4")  # 127.0.0.1

    def test_hex_ip_blocked(self):
        self._assert_blocked("https://0x7f000001/video.mp4")

    def test_hex_dotted_ip_blocked(self):
        self._assert_blocked("https://0x7f.0.0.1/video.mp4")

    def test_dotted_short_blocked(self):
        self._assert_blocked("https://127.1/video.mp4")  # 127.0.0.1

    def test_dotted_short_3part_blocked(self):
        self._assert_blocked("https://127.0.1/video.mp4")  # 127.0.0.1

    # --- reserved / special ranges ---

    def test_cgnat_blocked(self):
        self._assert_blocked("https://100.64.0.1/video.mp4")

    def test_multicast_blocked(self):
        self._assert_blocked("https://224.0.0.1/video.mp4")

    def test_reserved_blocked(self):
        self._assert_blocked("https://240.0.0.1/video.mp4")

    def test_unspecified_blocked(self):
        self._assert_blocked("https://0.0.0.1/video.mp4")

    def test_documentation_blocked(self):
        self._assert_blocked("https://192.0.2.1/video.mp4")

    def test_private_blocked(self):
        self._assert_blocked("https://10.0.0.1/video.mp4")

    def test_loopback_blocked(self):
        self._assert_blocked("https://127.0.0.1/video.mp4")

    def test_link_local_blocked(self):
        self._assert_blocked("https://169.254.0.1/video.mp4")

    # --- percent-encoded host ---

    def test_percent_encoded_host_blocked(self):
        self._assert_blocked("https://%31%32%37.0.0.1/video.mp4")  # 127.0.0.1

    def test_percent_encoded_loopback_blocked(self):
        self._assert_blocked("https://%31%32%37%2e%30%2e%30%2e%31/video.mp4")

    def test_percent_encoded_integer_blocked(self):
        self._assert_blocked("https://%32%31%33%30%37%30%36%34%33%33/video.mp4")  # 2130706433

    def test_private_blocked_encoded(self):
        self._assert_blocked("https://%31%30%2e%30%2e%30%2e%31/video.mp4")  # 10.0.0.1

    # --- forbidden host encoded bypass ---

    def test_encoded_dot_forbidden_bypass(self):
        self._assert_blocked("https://evil%2efbcdn.net/video.mp4")

    def test_encoded_forbidden_host(self):
        self._assert_blocked("https://%66%62%63%64%6e%2e%6e%65%74/video.mp4")  # fbcdn.net

    def test_encoded_drive_host(self):
        self._assert_blocked("https://drive%2egoogle%2ecom/video.mp4")

    # --- basic blocks ---

    def test_localhost_blocked(self):
        self._assert_blocked("https://localhost/video.mp4")

    def test_local_suffix_blocked(self):
        self._assert_blocked("https://foo.local/video.mp4")

    def test_drive_blocked(self):
        self._assert_blocked("https://drive.google.com/video.mp4")

    def test_fbcdn_blocked(self):
        self._assert_blocked("https://scontent.fbcdn.net/video.mp4")

    def test_http_blocked(self):
        self._assert_blocked("http://example.com/video.mp4")

    # --- opener mock ---

    def test_opener_content_type_video_ok(self):
        def fake_opener(url):
            return (200, {"Content-Type": "video/mp4"})

        result = media_host.validate_public_url(
            "https://example.com/v.mp4", opener=fake_opener
        )
        self.assertTrue(result["ok"])

    def test_opener_content_type_text_html_blocked(self):
        def fake_opener(url):
            return (200, {"Content-Type": "text/html"})

        result = media_host.validate_public_url(
            "https://example.com/v.mp4", opener=fake_opener
        )
        self.assertFalse(result["ok"])


class TestSupabaseSignedUrl(unittest.TestCase):
    """supabase_signed_url — signedURL verification."""

    BASE = "https://abc123.supabase.co"
    KEY = "test-service-key-123"
    BUCKET = "media-temp"
    OBJECT = "generation/seg/reel.mp4"

    def _env(self, **overrides):
        env = {
            "SUPABASE_URL": self.BASE,
            "SUPABASE_SERVICE_KEY": self.KEY,
            "SUPABASE_MEDIA_BUCKET": self.BUCKET,
        }
        env.update(overrides)
        return env

    def _opener(self, signed_url):
        def fake_opener(url, payload, headers):
            return {"signedURL": signed_url}

        return fake_opener

    def _call(self, signed_url, env=None):
        return media_host.supabase_signed_url(
            self.OBJECT,
            expires_in=7200,
            env=env or self._env(),
            opener=self._opener(signed_url),
        )

    # --- valid forms ---

    def test_valid_absolute_signed_url_ok(self):
        signed = f"{self.BASE}/storage/v1/object/sign/{self.BUCKET}/{self.OBJECT}?token=t123"
        result = self._call(signed)
        self.assertNotIn("error", result)
        self.assertEqual(result["url"], signed)

    def test_relative_object_sign_path_ok(self):
        signed = f"/object/sign/{self.BUCKET}/{self.OBJECT}?token=t123"
        result = self._call(signed)
        self.assertNotIn("error", result)
        self.assertEqual(
            result["url"],
            f"{self.BASE}/storage/v1/object/sign/{self.BUCKET}/{self.OBJECT}?token=t123",
        )

    def test_relative_storage_path_ok(self):
        signed = f"/storage/v1/object/sign/{self.BUCKET}/{self.OBJECT}?token=t123"
        result = self._call(signed)
        self.assertNotIn("error", result)

    def test_simple_object_path_ok(self):
        obj = "a.mp4"
        signed = f"{self.BASE}/storage/v1/object/sign/{self.BUCKET}/{obj}?token=t123"
        result = media_host.supabase_signed_url(
            obj, expires_in=7200, env=self._env(), opener=self._opener(signed)
        )
        self.assertNotIn("error", result)

    def test_role_key_fallback(self):
        env = {
            "SUPABASE_URL": self.BASE,
            "SUPABASE_SERVICE_ROLE_KEY": "role-key-456",
            "SUPABASE_MEDIA_BUCKET": self.BUCKET,
        }
        signed = f"{self.BASE}/storage/v1/object/sign/{self.BUCKET}/{self.OBJECT}?token=t123"
        result = self._call(signed, env=env)
        self.assertNotIn("error", result)

    # --- bucket / object mismatch ---

    def test_wrong_bucket_rejected(self):
        signed = f"{self.BASE}/storage/v1/object/sign/other-bucket/{self.OBJECT}?token=t123"
        result = self._call(signed)
        self.assertIn("error", result)

    def test_wrong_object_path_rejected(self):
        signed = f"{self.BASE}/storage/v1/object/sign/{self.BUCKET}/other.mp4?token=t123"
        result = self._call(signed)
        self.assertIn("error", result)

    def test_traversal_in_object_rejected(self):
        signed = f"{self.BASE}/storage/v1/object/sign/{self.BUCKET}/../secret.mp4?token=t123"
        result = self._call(signed)
        self.assertIn("error", result)

    def test_traversal_encoded_rejected(self):
        signed = f"{self.BASE}/storage/v1/object/sign/{self.BUCKET}/%2e%2e/secret.mp4?token=t123"
        result = self._call(signed)
        self.assertIn("error", result)

    # --- structural issues ---

    def test_fragment_rejected(self):
        signed = f"{self.BASE}/storage/v1/object/sign/{self.BUCKET}/{self.OBJECT}?token=t123#frag"
        result = self._call(signed)
        self.assertIn("error", result)

    def test_missing_token_rejected(self):
        signed = f"{self.BASE}/storage/v1/object/sign/{self.BUCKET}/{self.OBJECT}"
        result = self._call(signed)
        self.assertIn("error", result)

    def test_empty_token_rejected(self):
        signed = f"{self.BASE}/storage/v1/object/sign/{self.BUCKET}/{self.OBJECT}?token="
        result = self._call(signed)
        self.assertIn("error", result)

    def test_userinfo_rejected(self):
        signed = (
            f"https://user:pass@abc123.supabase.co/storage/v1/object/sign/"
            f"{self.BUCKET}/{self.OBJECT}?token=t123"
        )
        result = self._call(signed)
        self.assertIn("error", result)

    def test_different_host_rejected(self):
        signed = f"https://evil.example.com/storage/v1/object/sign/{self.BUCKET}/{self.OBJECT}?token=t123"
        result = self._call(signed)
        self.assertIn("error", result)

    def test_http_signed_url_rejected(self):
        signed = f"http://abc123.supabase.co/storage/v1/object/sign/{self.BUCKET}/{self.OBJECT}?token=t123"
        result = self._call(signed)
        self.assertIn("error", result)

    def test_backslash_rejected(self):
        signed = f"{self.BASE}/storage/v1/object/sign/{self.BUCKET}/{self.OBJECT}?token=t123\\evil"
        result = self._call(signed)
        self.assertIn("error", result)

    # --- env issues ---

    def test_empty_env_error(self):
        result = media_host.supabase_signed_url(
            self.OBJECT, expires_in=7200, env={}, opener=self._opener("")
        )
        self.assertIn("error", result)

    def test_missing_key_error(self):
        env = {"SUPABASE_URL": self.BASE}
        result = media_host.supabase_signed_url(
            self.OBJECT, expires_in=7200, env=env, opener=self._opener("")
        )
        self.assertIn("error", result)

    def test_expires_in_range(self):
        result = media_host.supabase_signed_url(
            self.OBJECT, expires_in=100, env=self._env(), opener=self._opener("")
        )
        self.assertIn("error", result)


class TestIgContainerPayload(unittest.TestCase):
    """ig_container_payload — caption hashtag/location_id limits."""

    def test_valid_payload(self):
        result = media_host.ig_container_payload(
            "123456789", "hello world", video_url="https://example.com/v.mp4"
        )
        self.assertEqual(result["params"]["media_type"], "REELS")
        self.assertEqual(result["params"]["video_url"], "https://example.com/v.mp4")

    def test_30_hashtags_ok(self):
        caption = " ".join(f"#tag{i}" for i in range(30))
        result = media_host.ig_container_payload(
            "123456789", caption, video_url="https://example.com/v.mp4"
        )
        self.assertNotIn("error", result)

    def test_31_hashtags_rejected(self):
        caption = " ".join(f"#tag{i}" for i in range(31))
        with self.assertRaises(ValueError):
            media_host.ig_container_payload(
                "123456789", caption, video_url="https://example.com/v.mp4"
            )

    def test_location_id_digit_limit_rejected(self):
        with self.assertRaises(ValueError):
            media_host.ig_container_payload(
                "123456789", "test", video_url="https://example.com/v.mp4",
                location_id="1" * 21,
            )

    def test_location_id_valid(self):
        result = media_host.ig_container_payload(
            "123456789", "test", video_url="https://example.com/v.mp4",
            location_id="123456789012",
        )
        self.assertEqual(result["params"]["location_id"], "123456789012")

    def test_location_id_non_digit_rejected(self):
        with self.assertRaises(ValueError):
            media_host.ig_container_payload(
                "123456789", "test", video_url="https://example.com/v.mp4",
                location_id="abc123",
            )

    def test_ig_user_id_validation(self):
        with self.assertRaises(ValueError):
            media_host.ig_container_payload(
                "123", "test", video_url="https://example.com/v.mp4"
            )

    def test_resumable_no_video_url(self):
        result = media_host.ig_container_payload(
            "123456789", "test", resumable=True
        )
        self.assertEqual(result["params"]["upload_type"], "resumable")
        self.assertNotIn("video_url", result["params"])


class TestLitterboxUpload(unittest.TestCase):
    """litterbox_upload — fname cleanup."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)

    def _make_file(self, name):
        path = os.path.join(self.tmpdir.name, name)
        with open(path, "wb") as f:
            f.write(b"test data")
        return path

    def _capture_fname(self, path):
        captured = {}

        def fake_opener(url, body, headers):
            m = re.search(rb'filename="([^"]*)"', body)
            if m:
                captured["fname"] = m.group(1).decode("utf-8", errors="replace")
            return "https://litter.catbox.moe/abc123.mp4"

        result = media_host.litterbox_upload(path, retention="72h", opener=fake_opener)
        self.assertNotIn("error", result)
        return captured.get("fname", "")

    def test_bidi_chars_removed(self):
        path = self._make_file("test\u202eevil.mp4")
        fname = self._capture_fname(path)
        self.assertNotIn("\u202e", fname)
        self.assertIn("evil", fname)

    def test_control_chars_removed(self):
        path = self._make_file("test\x01evil.mp4")
        fname = self._capture_fname(path)
        self.assertNotIn("\x01", fname)
        self.assertIn("evil", fname)

    def test_length_cap(self):
        path = self._make_file("a" * 200 + ".mp4")
        fname = self._capture_fname(path)
        # stem capped at 80 + ext
        self.assertLessEqual(len(fname), 85)
        self.assertTrue(fname.startswith("a" * 80))

    def test_empty_stem_defaults_to_reel(self):
        path = self._make_file("\x01\x02.mp4")
        fname = self._capture_fname(path)
        self.assertEqual(fname, "reel.mp4")

    def test_normal_fname_preserved(self):
        path = self._make_file("my_video.mp4")
        fname = self._capture_fname(path)
        self.assertEqual(fname, "my_video.mp4")


if __name__ == "__main__":
    unittest.main()
```
