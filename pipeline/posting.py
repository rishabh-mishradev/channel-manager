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
import datetime, ipaddress, json, mimetypes, os, re, time, urllib.error, urllib.parse, urllib.request

CHANNELS = ("snap", "ramtech", "editing")
IG_USER_ID = {  # Meta app Channel Manager mein verified 14 Dec 2026
    "snap": "17841455371095260",      # @snapbakchod
    "ramtech": "17841424653340496",   # @ramtechlabs
    "editing": "17841455809090296",   # @framewala.editing
}
GRAPH = "https://graph.facebook.com/v21.0"


def _gate_sanitize_wajah(w):
    if not isinstance(w, str):
        w = ""
    w = "".join(ch for ch in w if ch >= " " and ch != "\x7f")
    if len(w) > 200:
        w = w[:200]
    return _gate_redact_secrets(w).strip()

def _gate_redact_secrets(s):
    pattern = r'(?i)(?<!\w)["\']?(?P<key>Bearer|access_token|token|api_key|apikey|client_secret|password|authorization)["\']?(?P<sep>\s*[:=]\s*|\s+)(?P<value>\S+)'
    return re.sub(pattern, r'\g<key>\g<sep>[REDACTED]', s)

def _req_sanitize_label(x):
    if not isinstance(x, str):
        return "invalid"
    y = "".join(ch for ch in x if ch >= " " and ch != "\x7f")
    if len(y) > 30:
        y = y[:30]
    return y or "invalid"

def _req_valid_header_name(name):
    if not name:
        return False
    for ch in name:
        o = ord(ch)
        if not (65 <= o <= 90 or 97 <= o <= 122 or 48 <= o <= 57
                or ch in "!#$%&'*+-.^_`|~"):
            return False
    return True

def _req_is_canonical_ipv4(host):
    parts = host.split(".")
    if len(parts) != 4:
        return False
    for p in parts:
        if not p.isdigit():
            return False
        if len(p) > 1 and p[0] == "0":
            return False
        if int(p) > 255:
            return False
    return True

def _req_private_ipv4(host):
    parts = host.split(".")
    if len(parts) != 4:
        return False
    a, b, c, d = map(int, parts)
    if a == 10:
        return True
    if a == 172 and 16 <= b <= 31:
        return True
    if a == 192 and b == 168:
        return True
    if a == 127:
        return True
    if a == 169 and b == 254:
        return True
    if a == 0:
        return True
    if a == 100 and 64 <= b <= 127:
        return True
    if a == 192 and b == 0 and c == 0:
        return True
    if a == 192 and b == 0 and c == 2:
        return True
    if a in (198, 203) and b == 18 and c == 0:
        return True
    if a == 198 and b == 51 and c == 100:
        return True
    if a == 203 and b == 0 and c == 113:
        return True
    if 224 <= a <= 255:
        return True
    return False

def _req_nonnumeric_ip(host):
    if host.isdigit():
        return True
    if host.lower().startswith("0x"):
        rem = host[2:].replace(".", "")
        if rem and all(c in "0123456789abcdefABCDEF" for c in rem):
            return True
    if all(c in "0123456789." for c in host) and "." in host:
        parts = host.split(".")
        if len(parts) == 4:
            ok = True
            for p in parts:
                if (not p.isdigit() or (len(p) > 1 and p[0] == "0")
                        or int(p) > 255):
                    ok = False
                    break
            if ok:
                return False
        return True
    return False

def _req_private_ipv6(host):
    h = host.lower()
    if h in ("::", "::1"):
        return True
    if h.startswith("fe8") or h.startswith("fe9") or h.startswith("fea") or h.startswith("feb"):
        return True
    if h.startswith("fc") or h.startswith("fd"):
        return True
    if h.startswith("ff"):
        return True
    if h.startswith("2001:db8:"):
        return True
    if h.startswith("::ffff:"):
        v4 = h.rsplit(":", 1)[1]
        if _req_is_canonical_ipv4(v4) and _req_private_ipv4(v4):
            return True
    return False

def _req_validate_url(url):
    if not isinstance(url, str):
        raise ValueError("URL must be a string")
    if any(ch.isspace() or ord(ch) < 32 for ch in url):
        raise ValueError("URL contains whitespace or control characters")
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != 'https':
        raise ValueError("Scheme must be https")
    if not parsed.hostname:
        raise ValueError("Hostname missing")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Username/password not allowed")
    if parsed.port is not None:
        try:
            port = parsed.port
        except ValueError:
            raise ValueError("Invalid port")
        if not (1 <= port <= 65535):
            raise ValueError("Port out of range")
    host = parsed.hostname.lower().rstrip('.')
    if host == 'localhost' or host.endswith('.localhost') or host.endswith('.local'):
        raise ValueError("Local host not allowed")
    if _req_nonnumeric_ip(host):
        raise ValueError("Non-canonical numeric IP")
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        pass  # C49:PARSE-GUARD
    else:
        if (addr.is_private or addr.is_loopback or addr.is_link_local or
                addr.is_reserved or addr.is_multicast or addr.is_unspecified):
            raise ValueError("Blocked IP address")
        if addr.version == 6 and addr.ipv4_mapped is not None:
            mapped = addr.ipv4_mapped
            if (mapped.is_private or mapped.is_loopback or mapped.is_link_local or
                    mapped.is_reserved or mapped.is_multicast or mapped.is_unspecified):
                raise ValueError("Blocked mapped IP address")
    return parsed

class _ReqRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self):
        self.redirect_count = 0

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _req_validate_url(newurl)
        if self.redirect_count >= 5:
            raise urllib.error.HTTPError(req.full_url, code, msg, headers, fp)
        self.redirect_count += 1
        new_req = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_req is not None:
            old_host = urllib.parse.urlparse(req.full_url).hostname.lower().rstrip('.') if req.full_url else None
            new_host = urllib.parse.urlparse(newurl).hostname.lower().rstrip('.') if newurl else None
            if old_host is not None and new_host is not None and old_host != new_host:
                new_req.remove_header("Authorization")
        return new_req

def _req_validate_method(method, data):
    if method is None:
        return None
    if not isinstance(method, str):
        raise ValueError("Invalid method")
    method = method.upper()
    if method not in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"}:
        raise ValueError("Invalid method")
    if data is not None and method in ("GET", "HEAD"):
        raise ValueError("Data not allowed with GET/HEAD")
    return method


def posting_gate(today=None, state=None, env=None):
    if state is not None and not isinstance(state, dict):
        return (False, "state invalid")
    if today is not None and isinstance(today, (int, float, list, dict, bool)):
        return (False, "today invalid")
    try:
        import channel_manifest
        res = channel_manifest.posting_allowed(today=today, state=state, env=env)
    except Exception:
        return (False, "manifest error")
    if not isinstance(res, (tuple, list)) or len(res) != 2:
        return (False, "manifest bad return")
    allowed, wajah = res
    clean = _gate_sanitize_wajah(wajah)
    if allowed is True:
        return (True, clean)
    return (False, clean)


def _poster_guard(channel, platform, item, allowed):
    """C31: har poster ke andar kill-switch + per-post approval.
    Item diya ho aur APPROVED na ho toh blocked; gate khula ho aur
    approval saboot hi na ho toh bhi blocked (fail-closed). Gate
    band + item nahi = purana dry-run plan barkarar."""
    try:
        import posting_lock
        _on, _why = posting_lock.kill_switch()
        if _on:
            return {"dry_run": True, "status": "blocked",
                    "platform": platform, "channel": channel,
                    "error": _why or "kill switch on",
                    "note": _why or "kill switch on"}
        if item is not None and not posting_lock.per_post_approved(item):
            return {"dry_run": True, "status": "blocked",
                    "platform": platform, "channel": channel,
                    "error": "not_approved: per-post APPROVED chahiye",
                    "note": "not_approved: per-post APPROVED chahiye"}
        if allowed and item is None:
            return {"dry_run": True, "status": "blocked",
                    "platform": platform, "channel": channel,
                    "error": "not_approved: approval saboot (item) "
                             "bina asal post band",
                    "note": "not_approved: approval saboot bina post band"}
    except Exception:
        return {"dry_run": True, "status": "blocked",
                "platform": platform, "channel": channel,
                "error": "posting lock jaanch fail (fail-closed)",
                "note": "posting lock jaanch fail (fail-closed)"}
    return None


def _pending_block(channel, platform):
    chan = _req_sanitize_label(channel)
    plat = _req_sanitize_label(platform)

    def blocked(w):
        cw = _gate_sanitize_wajah(w)
        return {"dry_run": True, "status": "blocked", "platform": plat,
                "channel": chan, "error": cw, "note": cw}

    if not isinstance(channel, str) or channel not in CHANNELS:
        return blocked("channel invalid")
    if platform not in ("youtube", "instagram"):
        return blocked("platform invalid")
    try:
        import channel_manifest
        d = channel_manifest.destinations({"channel": channel, "destinations": [platform]})
    except Exception:
        return blocked("destination error")
    if not isinstance(d, dict):
        return blocked("destination bad return")
    if d.get("ok") is not True:
        return blocked(d.get("wajah", "not allowed"))
    return None


def _check_channel(channel):
    if not isinstance(channel, str) or channel not in CHANNELS:
        raise ValueError("channel galat")


def _metadata_gate(platform, channel, *args):
    """metadata_limits jaanch (batch16): limit paar = error dict,
    poster/network/token zero, dry-run haal barkarar. Silent
    truncation (title[:100]) band — saaf clean value hi payload mein.
    Wapas (error_dict ya None, clean_dict)."""
    try:
        import metadata_limits as _ml
    except ImportError:
        try:
            from pipeline import metadata_limits as _ml
        except ImportError:
            return ({"dry_run": True, "platform": platform,
                     "channel": channel,
                     "error": "metadata jaanch module nahi mila — "
                              "poster band (fail-closed)"}, None)
    try:
        if platform == "youtube":
            res = _ml.validate_youtube_metadata(*args)
        else:
            res = _ml.validate_instagram_metadata(*args)
    except Exception:
        return ({"dry_run": True, "platform": platform,
                 "channel": channel,
                 "error": "metadata jaanch fail — poster band "
                          "(fail-closed)"}, None)
    if not isinstance(res, dict) or res.get("ok") is not True:
        problems = res.get("problems") if isinstance(res, dict) else None
        problems = [str(p) for p in problems] if isinstance(
            problems, list) else ["metadata galat hai"]
        return ({"dry_run": True, "platform": platform,
                 "channel": channel, "problems": problems,
                 "error": "metadata limit: " + "; ".join(problems)}, None)
    return None, res.get("clean") or {}


def _request(url, data=None, headers=None, method=None):
    _req_validate_url(url)

    if data is not None:
        if not isinstance(data, dict):
            raise ValueError("data must be dict")
        for k, v in data.items():
            if not isinstance(k, str):
                raise ValueError("bad data key")
            if not isinstance(v, (str, int, float, bool)):
                raise ValueError("bad data value")

    hdrs = {}
    if headers is not None:
        if not isinstance(headers, dict):
            raise ValueError("headers must be dict")
        if len(headers) > 50:
            raise ValueError("too many headers")
        for k, v in headers.items():
            if not isinstance(k, str) or not isinstance(v, str):
                raise ValueError("bad header")
            if not _req_valid_header_name(k):
                raise ValueError("bad header name")
            if len(k) + len(v) > 4096:
                raise ValueError("header too large")
            if any(ord(ch) < 32 or ord(ch) == 127 for ch in v):
                raise ValueError("bad header value")
            hdrs[k] = v

    method = _req_validate_method(method, data)

    body = None
    if data is not None:
        body = urllib.parse.urlencode(data).encode()
        hdrs.setdefault("Content-Type", "application/x-www-form-urlencoded")

    req = urllib.request.Request(url, data=body, headers=hdrs, method=method)
    opener = urllib.request.build_opener(_ReqRedirectHandler())

    try:
        with opener.open(req, timeout=120) as r:
            raw = r.read(2 * 1024 * 1024 + 1)
            if len(raw) > 2 * 1024 * 1024:
                raise ValueError("response too large")
            if not raw:
                return {}
            try:
                obj = json.loads(raw.decode("utf-8"))
            except ValueError:
                raise ValueError("bad response")
            if not isinstance(obj, dict):
                raise ValueError("bad response")
            return obj
    except ValueError:
        raise
    except urllib.error.HTTPError as e:
        raise ValueError(f"HTTP {e.code}")
    except urllib.error.URLError:
        raise ValueError("request failed")
    except (TimeoutError, OSError):
        raise ValueError("timeout")


# ---------------- YouTube ----------------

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

_MAX_SCRUB_DEPTH = 20

def _posting_scrub(obj, secrets, _depth=0, _seen=None):
    """Secret scrub: dict/list/tuple/set/frozenset/bytes/str.

    access_token key poori drop (asal vyavhaar); tuple list banta
    hai (asal vyavhaar); depth cap + cycle marker, crash kabhi nahi.
    """
    if _depth > _MAX_SCRUB_DEPTH:
        return "[MAX_DEPTH]"
    secrets = [s for s in (secrets or []) if s]
    if isinstance(obj, bytes):
        result = obj
        for s in secrets:
            s_bytes = s.encode("utf-8", "ignore") \
                if isinstance(s, str) else s
            if isinstance(s_bytes, (bytes, bytearray)) and s_bytes:
                result = result.replace(bytes(s_bytes), b"[REDACTED]")
        return result
    if isinstance(obj, str):
        return _posting_redact(
            obj, [s for s in secrets if isinstance(s, str)])
    if isinstance(obj, (dict, list, tuple, set, frozenset)):
        if _seen is None:
            _seen = set()
        obj_id = id(obj)
        if obj_id in _seen:
            return "[CYCLE]"
        _seen.add(obj_id)
        try:
            if isinstance(obj, dict):
                result = {}
                for k, v in obj.items():
                    if k == "access_token":
                        continue
                    if isinstance(k, str):
                        k = _posting_redact(
                            k, [s for s in secrets
                                if isinstance(s, str)])
                    result[k] = _posting_scrub(
                        v, secrets, _depth + 1, _seen)
                return result
            if isinstance(obj, (list, tuple)):
                return [_posting_scrub(item, secrets, _depth + 1, _seen)
                        for item in obj]
            scrubbed = [_posting_scrub(item, secrets, _depth + 1, _seen)
                        for item in obj]
            try:
                return type(obj)(scrubbed)
            except TypeError:
                # Scrub ke baad unhashable item (jaise list) ban gaya
                # toh set ki jagah list — crash se behtar.
                return scrubbed
        finally:
            _seen.discard(obj_id)
    return obj

def _posting_valid_date_string(s):
    """YYYY-MM-DD, saal 2000-2100 hi (9999/0001 jaisi nakli band)."""
    if not isinstance(s, str) or len(s) != 10:
        return False
    if s[4] != '-' or s[7] != '-':
        return False
    try:
        d = datetime.date.fromisoformat(s)
    except ValueError:
        return False
    return 2000 <= d.year <= 2100


def _yt_access_token(channel, opener=None):  # C34: token bahar nahi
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


YT_UPLOAD_URL = ("https://www.googleapis.com/upload/youtube/v3/videos"
                 "?uploadType=resumable&part=snippet,status")
_CHUNK = 8 * 1024 * 1024          # 256 KiB ka gunaank (Google ki shart)
_RETRY_STATUS = {408, 429, 500, 502, 503, 504}


_METHODS = frozenset(("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"))

_TOKEN_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789!#$%&'*+-.^_`|~"

_MAX_BODY = 64 * 1024 * 1024

_MAX_RESPONSE = 1024 * 1024

_MAX_RANGE = 1 << 62

def _raw_validate_method(method):
    if not isinstance(method, str) or isinstance(method, bool):
        raise ValueError("invalid method")
    if method not in _METHODS:
        raise ValueError("invalid method")
    return method

def _raw_validate_url(url):
    if not isinstance(url, str):
        raise ValueError("invalid URL")
    if '\\' in url:
        raise ValueError("invalid URL")
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in url):
        raise ValueError("invalid URL")

    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        raise ValueError("invalid URL") from None

    if parsed.scheme != 'https':
        raise ValueError("invalid URL")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("invalid URL")
    if parsed.fragment:
        raise ValueError("invalid URL")
    if not parsed.hostname:
        raise ValueError("invalid URL")

    try:
        port = parsed.port
    except Exception:
        raise ValueError("invalid URL") from None
    if port is not None and not (1 <= port <= 65535):
        raise ValueError("invalid URL")

    host = parsed.hostname
    if host.endswith('.'):
        host = host[:-1]

    if not host:
        raise ValueError("invalid URL")
    if host == "localhost" or host.endswith(".localhost"):
        raise ValueError("invalid URL")

    # IP-like detection
    def is_ip_like(h):
        if all(c.isdigit() or c == '.' for c in h) and h.replace('.', '').isdigit():
            return True
        if any(part.startswith('0x') or part.startswith('0X') for part in h.split('.')):
            return True
        return False

    if is_ip_like(host):
        m = re.fullmatch(r'(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})', host)
        if not m:
            raise ValueError("invalid URL")
        parts = m.groups()
        for p in parts:
            if len(p) > 1 and p[0] == '0':
                raise ValueError("invalid URL")
            if not (0 <= int(p) <= 255):
                raise ValueError("invalid URL")
        try:
            addr = ipaddress.IPv4Address(host)
        except Exception:
            raise ValueError("invalid URL") from None
        if _raw_is_forbidden_ip(addr):
            raise ValueError("invalid URL")
        return None

    if ':' in host:
        try:
            addr = ipaddress.ip_address(host)
        except Exception:
            raise ValueError("invalid URL") from None
        if _raw_is_forbidden_ip(addr):
            raise ValueError("invalid URL")
        return None

    if '.' not in host:
        raise ValueError("invalid URL")

    labels = host.split('.')
    for label in labels:
        if not label:
            raise ValueError("invalid URL")
        if any(not (('a' <= ch <= 'z') or ('A' <= ch <= 'Z') or ('0' <= ch <= '9') or ch == '-') for ch in label):
            raise ValueError("invalid URL")
        if label.startswith('-') or label.endswith('-'):
            raise ValueError("invalid URL")

    if labels[-1].isdigit():
        raise ValueError("invalid URL")

    return None

def _raw_parse_ipv4_noncanonical(s):
    try:
        parts = s.split(".")
        if len(parts) > 4:
            return None
        vals = []
        for p in parts:
            if not p:
                return None
            if p.startswith("0x") or p.startswith("0X"):
                base = 16
                digits = p[2:]
            elif len(p) > 1 and p.startswith("0"):
                base = 8
                digits = p
            else:
                base = 10
                digits = p
            if not digits or any(c not in "0123456789abcdefABCDEF" for c in digits):
                return None
            try:
                val = int(digits, base)
            except ValueError:
                return None
            if val < 0:
                return None
            vals.append(val)
        if len(vals) == 1:
            if vals[0] > 0xFFFFFFFF:
                return None
            n = vals[0]
        elif len(vals) == 2:
            if vals[0] > 255 or vals[1] > 0xFFFFFF:
                return None
            n = (vals[0] << 24) | vals[1]
        elif len(vals) == 3:
            if vals[0] > 255 or vals[1] > 255 or vals[2] > 0xFFFF:
                return None
            n = (vals[0] << 24) | (vals[1] << 16) | vals[2]
        elif len(vals) == 4:
            if any(v > 255 for v in vals):
                return None
            n = (vals[0] << 24) | (vals[1] << 16) | (vals[2] << 8) | vals[3]
        else:
            return None
        return n
    except Exception:
        return None

def _raw_is_forbidden_ipv4(addr):
    return (addr.is_private or addr.is_loopback or addr.is_link_local or
            addr.is_reserved or addr.is_multicast or addr.is_unspecified)

def _raw_ipv6_has_private_ipv4(addr):
    if addr.ipv4_mapped is not None:
        return _raw_is_forbidden_ipv4(addr.ipv4_mapped)
    packed = addr.packed
    if len(packed) != 16:
        return False
    first_two = (packed[0] << 8) | packed[1]
    if first_two == 0x2002:  # 6to4
        ipv4_int = int.from_bytes(packed[2:6], "big")
        ipv4 = ipaddress.IPv4Address(ipv4_int)
        return _raw_is_forbidden_ipv4(ipv4)
    first_four = int.from_bytes(packed[:4], "big")
    if first_four == 0x20010000:  # Teredo
        ipv4_int = int.from_bytes(packed[12:16], "big") ^ 0xFFFFFFFF
        ipv4 = ipaddress.IPv4Address(ipv4_int)
        return _raw_is_forbidden_ipv4(ipv4)
    return False

def _raw_is_forbidden_ip(addr):
    if isinstance(addr, ipaddress.IPv4Address):
        return _raw_is_forbidden_ipv4(addr)
    if isinstance(addr, ipaddress.IPv6Address):
        if (addr.is_private or addr.is_loopback or addr.is_link_local or
                addr.is_reserved or addr.is_multicast or addr.is_unspecified):
            return True
        return _raw_ipv6_has_private_ipv4(addr)
    return True

def _raw_validate_headers(headers):
    if headers is None:
        return None
    if not isinstance(headers, dict):
        raise ValueError("invalid headers")
    if len(headers) > 64:
        raise ValueError("invalid headers")

    seen = set()
    for k, v in headers.items():
        if not isinstance(k, str):
            raise ValueError("invalid headers")
        if not (1 <= len(k) <= 100):
            raise ValueError("invalid headers")
        if not all(c in _TOKEN_CHARS for c in k):
            raise ValueError("invalid headers")

        kl = k.lower()
        if kl in seen:
            raise ValueError("invalid headers")
        seen.add(kl)

        if not isinstance(v, str):
            raise ValueError("invalid headers")
        if len(v) > 8192:
            raise ValueError("invalid headers")
        if not all(32 <= ord(c) <= 126 for c in v):
            raise ValueError("invalid headers")

    return headers

def _raw_validate_body(body):
    if body is None:
        return None
    if isinstance(body, bytearray):
        body = bytes(body)
    elif isinstance(body, memoryview):
        body = body.tobytes()
    elif not isinstance(body, bytes):
        raise ValueError("invalid body")
    if len(body) > _MAX_BODY:
        raise ValueError("invalid body")
    return body

def _raw_process_response_headers(headers):
    if headers is None:
        return {}
    out = {}
    try:
        items = headers.items() if hasattr(headers, "items") else headers
        for k, v in items:
            if not isinstance(k, str) or not isinstance(v, str):
                continue
            v = "".join(ch for ch in v if 32 <= ord(ch) < 127)
            lk = k.lower()
            if lk not in out:
                out[lk] = v
    except Exception:
        pass  # C49:OPTIONAL-FEATURE
    return out


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _raw_request(method, url, headers=None, body=None):
    method = _raw_validate_method(method)
    _raw_validate_url(url)
    headers = _raw_validate_headers(headers)
    body = _raw_validate_body(body)

    req = urllib.request.Request(url, data=body, headers=dict(headers or {}), method=method)
    opener = urllib.request.build_opener(_NoRedirect)

    try:
        with opener.open(req, timeout=300) as resp:
            status = resp.status
            if not isinstance(status, int) or isinstance(status, bool) or not (100 <= status <= 599):
                raise OSError("request failed")
            hdrs = _raw_process_response_headers(resp.headers)
            try:
                data = resp.read(_MAX_RESPONSE + 1)
            except Exception:
                raise OSError("request failed") from None
            if not isinstance(data, bytes) or len(data) > _MAX_RESPONSE:
                raise OSError("request failed")
            return (status, hdrs, data)
    except urllib.error.HTTPError as e:
        code = e.code
        if not isinstance(code, int) or isinstance(code, bool) or not (100 <= code <= 599):
            raise OSError("request failed") from None
        hdrs = _raw_process_response_headers(e.headers)
        try:
            data = e.read(_MAX_RESPONSE + 1)
        except Exception:
            raise OSError("request failed") from None
        if not isinstance(data, bytes) or len(data) > _MAX_RESPONSE:
            raise OSError("request failed") from None
        return (code, hdrs, data)
    except Exception:
        raise OSError("request failed") from None


def _range_next(headers, fallback):
    def validate_fb(value):
        if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= _MAX_RANGE:
            return value
        return 0

    if not isinstance(headers, dict):
        return validate_fb(fallback)

    val = None
    for k, v in headers.items():
        if isinstance(k, str) and k.lower() == "range":
            val = v
            break
    if not isinstance(val, str):
        return validate_fb(fallback)

    m = re.fullmatch(r"bytes=0-([0-9]+)", val)
    if not m:
        return validate_fb(fallback)
    end_str = m.group(1)
    try:
        end = int(end_str)
    except ValueError:
        return validate_fb(fallback)
    if end > _MAX_RANGE - 1:
        return validate_fb(fallback)
    return end + 1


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
                        pass  # C49:PROGRESS-CALLBACK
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
                pass  # C49:PROCESS-WAIT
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


YT_THUMBNAIL_URL = ("https://www.googleapis.com/upload/youtube/v3/"
                    "thumbnails/set")
MAX_THUMBNAIL_BYTES = 2 * 1024 * 1024   # YouTube ki 2 MB seema
_THUMBNAIL_MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                   ".png": "image/png", ".gif": "image/gif"}
_VIDEO_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")


def _thumbnail_plan(thumbnail_path):
    """Thumbnail jaanch bina network ke: file, size (<=2MB), format.
    Wapas {status: planned|error, bytes, content_type, error?}."""
    if thumbnail_path is None:
        return None
    if not isinstance(thumbnail_path, str) or not thumbnail_path:
        return {"status": "error",
                "error": "thumbnail_path string hona chahiye"}
    ext = os.path.splitext(thumbnail_path)[1].lower()
    mime = _THUMBNAIL_MIME.get(ext)
    if mime is None:
        return {"status": "error",
                "error": "thumbnail format sirf jpg/png/gif chalega"}
    if os.path.islink(thumbnail_path):
        return {"status": "error",
                "error": "thumbnail symlink nahi ho sakta"}
    if not os.path.isfile(thumbnail_path):
        # Poora path error mein nahi — sirf basename.
        return {"status": "error",
                "error": "thumbnail file nahi mili: "
                         + os.path.basename(thumbnail_path)}
    try:
        st = os.stat(thumbnail_path)
    except OSError:
        return {"status": "error", "error": "thumbnail size nahi mila"}
    if st.st_nlink > 1:
        return {"status": "error",
                "error": "thumbnail hardlink nahi ho sakta"}
    size = st.st_size
    if size == 0:
        return {"status": "error", "error": "thumbnail file khaali hai"}
    if size > MAX_THUMBNAIL_BYTES:
        return {"status": "error", "bytes": size,
                "error": f"thumbnail 2 MB se bada hai ({size} bytes)"}
    # Extension hi kaafi nahi — asal magic bytes bhi mel khaayein.
    try:
        with open(thumbnail_path, "rb") as f:
            header = f.read(8)
    except OSError:
        return {"status": "error", "error": "thumbnail read nahi ho saka"}
    magic_ok = (
        header.startswith(b"\xff\xd8\xff") if ext in (".jpg", ".jpeg")
        else header.startswith(b"\x89PNG\r\n\x1a\n") if ext == ".png"
        else header.startswith(b"GIF8"))
    if not magic_ok:
        kind = "JPEG" if ext in (".jpg", ".jpeg") else \
            "PNG" if ext == ".png" else "GIF"
        return {"status": "error",
                "error": f"thumbnail content {kind} nahi hai"}
    return {"status": "planned", "bytes": size, "content_type": mime,
            "path": thumbnail_path}


def _yt_set_thumbnail(access_token, video_id, thumbnail_path, transport):
    """thumbnails/set asal call. Kabhi raise nahi karta — thumbnail
    fail ho toh bhi video upload safal hi rehta hai, wajah yahan aati
    hai. Token/body detail log mein kabhi nahi."""
    plan = _thumbnail_plan(thumbnail_path)
    if plan is None:
        return {"status": "skipped", "error": "thumbnail_path nahi diya"}
    if plan["status"] != "planned":
        return plan
    if not isinstance(video_id, str) or not _VIDEO_ID_RE.fullmatch(video_id):
        return {"status": "error", "error": "video_id galat hai"}
    if not isinstance(access_token, str) or not access_token.strip():
        return {"status": "error", "error": "access_token khaali hai"}
    try:
        with open(thumbnail_path, "rb") as f:
            body = f.read(MAX_THUMBNAIL_BYTES + 1)
    except OSError:
        return {"status": "error", "error": "thumbnail file nahi khuli"}
    if len(body) > MAX_THUMBNAIL_BYTES:
        return {"status": "error", "error": "thumbnail 2 MB se bada hai"}
    url = YT_THUMBNAIL_URL + "?videoId=" + urllib.parse.quote(video_id)
    headers = {"Authorization": f"Bearer {access_token}",
               "Content-Type": plan["content_type"],
               "Content-Length": str(len(body))}
    try:
        res = transport("POST", url, headers, body)
    except Exception:
        return {"status": "error",
                "error": "thumbnail upload transport fail"}
    if not isinstance(res, tuple) or len(res) < 3:
        return {"status": "error",
                "error": "thumbnail upload malformed return"}
    status, _hdrs, resp_body = res
    if status == 200:
        return {"status": "ok", "bytes": len(body),
                "content_type": plan["content_type"]}
    msg = f"thumbnail upload fail (HTTP {status})"
    if resp_body:
        txt = resp_body[:300].decode("utf-8", "replace") \
            if isinstance(resp_body, (bytes, bytearray)) \
            else str(resp_body)[:300]
        low = txt.lower()
        if any(w in low for w in ("token", "secret", "authorization")):
            msg += " — detail suppress (sensitive)"
        else:
            msg += " — " + _posting_redact(txt, [access_token])
    return {"status": "error", "error": msg}


def yt_set_thumbnail(channel, video_id, thumbnail_path, opener=None,
                     transport=None, today=None, state=None):
    """Alag se custom thumbnail lagao (thumbnails/set). Dono taale
    (POSTING_ENABLED/final OK + 17 Dec 2026) band hon toh dry-run
    plan, network bilkul nahi — token bhi nahi manga jata."""
    _check_channel(channel)
    plan = _thumbnail_plan(thumbnail_path)
    if plan is None:
        return {"error": "thumbnail_path chahiye"}
    if not isinstance(video_id, str) or not _VIDEO_ID_RE.fullmatch(video_id):
        return {"error": "video_id galat hai"}
    pb = _pending_block(channel, "youtube")
    if pb:
        pb["thumbnail"] = plan
        pb["video_id"] = video_id
        return pb
    allowed, why = posting_gate(today=today, state=state)
    if not allowed:
        return {"dry_run": True, "platform": "youtube",
                "channel": channel, "video_id": video_id,
                "thumbnail": plan, "note": why}
    if plan["status"] != "planned":
        return {"dry_run": False, "platform": "youtube",
                "channel": channel, "video_id": video_id,
                "thumbnail": plan, "error": plan["error"]}
    tok = _yt_access_token(channel, opener=opener)
    if "error" in tok:
        return {"dry_run": False, "platform": "youtube",
                "channel": channel, "video_id": video_id, **tok}
    thumb = _yt_set_thumbnail(tok["access_token"], video_id,
                              thumbnail_path, transport or _raw_request)
    out = {"dry_run": False, "platform": "youtube", "channel": channel,
           "video_id": video_id, "thumbnail": thumb}
    if thumb["status"] != "ok":
        out["error"] = thumb.get("error", "thumbnail fail")
    return out


def yt_upload(channel, title, description, tags, video_url=None,
              video_path=None, privacy="private", opener=None, transport=None,
              chunk_size=_CHUNK, max_retries=3, sleep=time.sleep,
              progress=None, today=None, state=None, thumbnail_path=None,
              item=None):
    """Resumable upload poora: session init -> media bytes chunk mein ->
    video id. Dry-run (koi bhi taala band) mein network BILKUL nahi —
    token bhi nahi manga jata, sirf payload + plan wapas milta hai.
    video_path na ho toh sirf session banta hai (runner bytes bhejega);
    session URI sensitive hai, log/chat mein kabhi nahi.
    privacy default private; public sirf gate khula ho tabhi (17 Dec
    2026 + final OK) — gate band ho toh public maanga bhi jaye toh
    payload private hi jayega. thumbnail_path diya ho toh video ke
    baad thumbnails/set; thumbnail fail = video phir bhi safal."""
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
    # YouTube tags mein '#' nahi chalta (hashtag caption ki cheez hai)
    tags = [t.replace("#", "").strip() for t in tags]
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

    # Metadata limit jaanch payload se pehle: title 100 se zyada ho
    # toh chup-chaap kaatna band, error + poster zero (batch16).
    _merr, _clean = _metadata_gate("youtube", channel,
                                   title, description, tags)
    if _merr:
        return _merr
    # Aakhri taala: gate band (17 Dec se pehle / final OK nahi) toh
    # public maanga bhi jaye toh payload private hi jayega.
    allowed, why = posting_gate(today=today, state=state)
    _guard = _poster_guard(channel, "youtube", item, allowed)
    if _guard:
        return _guard
    effective_privacy = privacy if allowed or privacy != "public" \
        else "private"
    thumb_plan = _thumbnail_plan(thumbnail_path)
    payload = {"snippet": {"title": _clean.get("title") or title.strip(),
                           "description": _clean.get("description") or "",
                           "tags": _clean.get("tags") or [],
                           "categoryId": "22"},
               "status": {"privacyStatus": effective_privacy, "selfDeclaredMadeForKids": False}}

    pb = _pending_block(channel, "youtube")
    if pb:
        pb["payload"] = payload
        if thumb_plan is not None:
            pb["thumbnail"] = thumb_plan
        if video_problem:
            pb["note"] = (pb.get("note") or "") + " | " + video_problem
        return pb

    if not allowed:
        out = {"dry_run": True, "platform": "youtube", "channel": channel,
                "payload": payload, "video_url": video_url,
                "video_path": video_path, "video_bytes": size,
                "upload_plan": "resumable: POST session -> PUT chunks "
                               f"({chunk_size} bytes) -> video id",
                "note": why}
        if thumb_plan is not None:
            out["thumbnail"] = thumb_plan
            out["upload_plan"] += " -> thumbnails/set"
        if video_problem:
            out["note"] += " | " + video_problem
        return out

    if video_problem:
        return {"error": video_problem}

    if video_path is None:
        # C35: upload_session URI credential hai — bahar return
        # band. Bytes yahin bhejne ke liye video_path lazmi hai.
        return {"dry_run": False, "platform": "youtube",
                "channel": channel,
                "error": "video_path chahiye — upload session URI "
                         "bahar nahi di jati (credential hai)"}

    mime = (mimetypes.guess_type(video_path)[0] if video_path else None) or "video/mp4"
    tok = _yt_access_token(channel, opener=opener)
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
    out = {"dry_run": False, "platform": "youtube", "channel": channel,
            "video_id": video["id"], "privacy": effective_privacy,
            "video_bytes": size,
            "url": f"https://youtu.be/{video['id']}"}
    if thumbnail_path is not None:
        # Thumbnail fail ho toh video safal hi rehta hai — wajah
        # out["thumbnail"] mein, top-level error nahi.
        out["thumbnail"] = _yt_set_thumbnail(
            tok["access_token"], video["id"], thumbnail_path,
            transport or _raw_request)
    return out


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
    tok = _yt_access_token(channel, opener=opener)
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


# ---------------- Instagram ----------------

def _ig_sanitize_status(text, token=None):
    import re
    try:
        s = str(text)
    except Exception:
        return ""
    if token and isinstance(token, str):
        s = s.replace(token, "[REDACTED]")
    # Pehchaane jaane wale secret roop (keyword ke bina bhi leak na ho):
    # gsk_/ghp_ key, Google AIza key (prefix samet), Telegram bot token.
    s = re.sub(
        r"\b(?:gsk_[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{30,}"
        r"|AIza[0-9A-Za-z_-]{35,})\b",
        "[REDACTED]", s, flags=re.IGNORECASE)
    s = re.sub(r"\b\d{8,10}:[A-Za-z0-9_-]{30,}\b", "[REDACTED]", s)
    # URL userinfo: scheme://user:pass@host
    s = re.sub(r"(?i)([a-z][a-z0-9+.-]*://)[^/@\s]+@",
               r"\1[REDACTED]@", s)
    s = re.sub(
        r"\b(?:token|access_token|secret|password|passwd|apikey|api_key)\b"
        r"\s*(?:=|:)?\s*\S+",
        "[REDACTED]", s, flags=re.IGNORECASE)
    s = re.sub(
        r"\b(?:token|access_token|secret|password|passwd|apikey|api_key)\b",
        "[REDACTED]", s, flags=re.IGNORECASE)
    # Bidi/format control hatao; Devanagari ZWJ (U+200D) aur ZWNJ
    # (U+200C) barkarar. Lone surrogate -> U+FFFD (encoding crash na ho).
    s = re.sub("[\u202a-\u202e\u2066-\u2069\u200b\u200e\u200f"
               "\u061c\ufeff]", "", s)
    s = re.sub("[\ud800-\udfff]", "\ufffd", s)
    return s[:200]

def _ig_validate_url(video_url):
    try:
        from media_host import validate_public_url
    except Exception:
        return {"ok": False, "problems": ["URL validator unavailable"]}
    try:
        result = validate_public_url(video_url)
    except Exception:
        return {"ok": False, "problems": ["URL validation failed"]}
    if not isinstance(result, dict):
        return {"ok": False, "problems": ["URL validation returned malformed result"]}
    ok = result.get("ok")
    problems = result.get("problems")
    if type(ok) is not bool:
        return {"ok": False, "problems": ["URL validation ok flag invalid"]}
    if not isinstance(problems, list) or any(not isinstance(p, str) for p in problems):
        return {"ok": False, "problems": ["URL validation problems malformed"]}
    return {"ok": ok, "problems": problems}

def _ig_validate_poll(poll_interval, poll_timeout):
    import math
    if (type(poll_interval) not in (int, float) or isinstance(poll_interval, bool)
            or not math.isfinite(poll_interval) or poll_interval <= 0):
        return "poll_interval must be a positive finite number"
    if (type(poll_timeout) not in (int, float) or isinstance(poll_timeout, bool)
            or not math.isfinite(poll_timeout) or poll_timeout < 0):
        return "poll_timeout must be a non-negative finite number"
    return None


def _ig_token(channel):
    v = os.environ.get(f"IG_TOKEN_{channel.upper()}")
    return v.strip() if isinstance(v, str) and v.strip() else None


def _ig_wait_finished(container_id, token, call, sleep, poll_interval,
                      poll_timeout):
    if not isinstance(container_id, str) or not container_id.strip():
        return False, "Invalid container_id"
    if not isinstance(token, str) or not token.strip():
        return False, "Invalid token"
    if not callable(call):
        return False, "call must be callable"
    if not callable(sleep):
        return False, "sleep must be callable"
    poll_err = _ig_validate_poll(poll_interval, poll_timeout)
    if poll_err:
        return False, poll_err

    known_codes = {"IN_PROGRESS", "FINISHED", "ERROR", "EXPIRED", "PUBLISHED"}
    waited = 0
    while True:
        q = urllib.parse.urlencode(
            {"fields": "status_code,status", "access_token": token})
        try:
            d = call(f"{GRAPH}/{container_id}?{q}")
        except Exception:
            return False, "IG container status check failed"
        if not isinstance(d, dict):
            return False, "IG container status returned malformed response"
        try:
            code = str(d.get("status_code") or "").upper()
        except Exception:
            code = ""
        if code == "FINISHED":
            return True, "FINISHED"
        if code in ("ERROR", "EXPIRED"):
            status_text = _ig_sanitize_status(d.get("status") or "", token)
            return False, f"IG container {code} — {status_text}"
        if waited >= poll_timeout:
            safe_code = code if code in known_codes else "?"
            return False, (
                f"IG container {poll_timeout}s mein FINISHED nahi hua "
                f"(aakhri status {safe_code}) — video_url zinda rakho, "
                "container 24h mein expire hota hai, phir dobara koshish karo"
            )
        try:
            sleep(poll_interval)
        except Exception:
            return False, "sleep failed during polling"
        waited += poll_interval


def _ig_publish(uid, container_id, token, call):
    if not isinstance(uid, str) or not uid.strip():
        return {"error": "Invalid IG user id"}
    if not isinstance(container_id, str) or not container_id.strip():
        return {"error": "Invalid container id"}
    if not isinstance(token, str) or not token.strip():
        return {"error": "Invalid token"}
    if not callable(call):
        return {"error": "call must be callable"}
    try:
        p = call(f"{GRAPH}/{uid}/media_publish",
                 data={"creation_id": container_id, "access_token": token})
    except Exception:
        return {"error": "IG publish request failed"}
    if not isinstance(p, dict):
        return {"error": "IG publish returned malformed response"}
    media_id = p.get("id")
    if not isinstance(media_id, str) or not media_id.strip():
        return {"error": "IG publish returned invalid media id"}
    return {"media_id": media_id}


def ig_post_reel(channel, video_url, caption, opener=None, today=None, state=None,
                 sleep=time.sleep, poll_interval=10, poll_timeout=600,
                 item=None):
    _check_channel(channel)

    # Input validation (before pending block / network)
    if opener is not None and not callable(opener):
        return {"error": "opener must be callable"}
    if caption is None:
        caption = ""
    if not isinstance(caption, str):
        return {"error": "caption must be a string"}
    _merr, _clean = _metadata_gate("instagram", channel, caption)
    if _merr:
        return _merr
    caption = _clean.get("caption") or caption
    if not isinstance(video_url, str) or not video_url.strip():
        return {"error": "video_url must be a non-empty string"}
    poll_err = _ig_validate_poll(poll_interval, poll_timeout)
    if poll_err:
        return {"error": poll_err}
    if not callable(sleep):
        return {"error": "sleep must be callable"}

    uid = IG_USER_ID.get(channel)
    if not isinstance(uid, str) or not uid.strip():
        return {"error": "IG user id missing for channel"}

    _pb = _pending_block(channel, "instagram")
    if _pb:
        _pb.update(ig_user_id=uid, container_payload={
            "media_type": "REELS", "video_url": video_url,
            "caption": caption, "share_to_feed": "true"})
        return _pb

    container = {"media_type": "REELS", "video_url": video_url,
                 "caption": caption, "share_to_feed": "true"}

    url_check = _ig_validate_url(video_url)
    allowed, why = posting_gate(today=today, state=state)
    _guard = _poster_guard(channel, "instagram", item, allowed)
    if _guard:
        return _guard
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
                         + "; ".join(url_check["problems"])}

    token = _ig_token(channel)
    if not token or not token.strip():
        return {"error": f"IG_TOKEN_{channel.upper()} nahi — GitHub Secrets jaancho"}

    call = opener if opener is not None else _request
    try:
        c = call(f"{GRAPH}/{uid}/media", data={**container, "access_token": token})
    except Exception:
        return {"error": "IG container creation request failed"}
    if not isinstance(c, dict):
        return {"error": "IG container creation returned malformed response"}
    container_id = c.get("id")
    if not isinstance(container_id, str) or not container_id.strip():
        return {"error": "IG container creation returned invalid id"}

    ok, wajah = _ig_wait_finished(container_id, token, call, sleep,
                                  poll_interval, poll_timeout)
    if not ok:
        return {"error": wajah, "container_id": container_id}

    pub = _ig_publish(uid, container_id, token, call)
    if "error" in pub:
        return pub
    return {"dry_run": False, "platform": "instagram", "channel": channel,
            "container_id": container_id, "media_id": pub["media_id"]}


def ig_post_reel_resumable(channel, video_path, caption, opener=None,
                           transport=None, today=None, state=None, sleep=time.sleep,
                           poll_interval=10, poll_timeout=600, item=None):
    """Reel (resumable upload): bytes seedha Meta rupload ko, public
    host hi nahi. Sirf Facebook Login wale Meta app mein chalta hai —
    app Instagram Login wala ho toh ye fail hoga aur video_url raasta
    (Litterbox temp host) chalega; isliye default route video_url hai,
    ye IG_UPLOAD_ROUTE=resumable par hi chunta hai.
    transport(method, url, headers, body)->(status, headers, body)."""
    _check_channel(channel)
    uid = IG_USER_ID[channel]

    # Type validation before anything else (even dry-run/pending)
    if not isinstance(caption, str):
        return {"error": "caption must be a string"}
    _merr, _clean = _metadata_gate("instagram", channel, caption)
    if _merr:
        return _merr
    caption = _clean.get("caption") or caption
    if not isinstance(video_path, str) or not video_path.strip():
        return {"error": "video_path must be a non-empty string"}

    # Validate callables and poll
    for nm, fn in (("opener", opener), ("transport", transport), ("sleep", sleep)):
        if fn is not None and not callable(fn):
            return {"error": f"{nm} must be callable or None"}
    poll_err = _ig_validate_poll(poll_interval, poll_timeout)
    if poll_err:
        return {"error": poll_err}

    # sleep=None means default time.sleep
    if sleep is None:
        sleep = time.sleep

    # Pending block (unchanged, but after type validation)
    _pb = _pending_block(channel, "instagram")
    if _pb:
        _pb.update(ig_user_id=uid, route="resumable",
                   video_path=video_path)
        return _pb

    # Determine size for dry-run reporting (file may be missing)
    size = None
    if os.path.isfile(video_path):
        try:
            size = os.path.getsize(video_path)
        except OSError:
            pass  # keep None  # C49:STAT-GUARD

    allowed, why = posting_gate(today=today, state=state)
    _guard = _poster_guard(channel, "instagram", item, allowed)
    if _guard:
        return _guard
    if not allowed:
        return {"dry_run": True, "platform": "instagram",
                "channel": channel, "ig_user_id": uid,
                "route": "resumable", "video_path": video_path,
                "video_bytes": size,
                "plan": "container upload_type=resumable -> rupload uri "
                        "par bytes (offset/file_size) -> FINISHED "
                        "intezaar -> media_publish",
                "note": why}

    # Gate open: file must exist and be non-empty
    if size is None:
        return {"error": f"video file nahi mili/khaali hai: {video_path}"}
    if size == 0:
        return {"error": f"video file khaali hai: {video_path}"}

    # Token validation (blank/whitespace/non-str)
    token = _ig_token(channel)
    if not isinstance(token, str) or not token.strip():
        return {"error": f"IG_TOKEN_{channel.upper()} nahi — GitHub Secrets jaancho"}

    call = opener or _request
    send = transport or _raw_request

    # Step 1: Create container via opener
    try:
        c = call(f"{GRAPH}/{uid}/media",
                 data={"media_type": "REELS", "upload_type": "resumable",
                       "caption": caption, "share_to_feed": "true",
                       "access_token": token})
    except Exception as e:
        msg = _ig_sanitize_status(str(e), token)
        return {"error": f"Container call exception: {msg}"}

    if not isinstance(c, dict):
        return {"error": "IG container response must be a dict"}

    cid = c.get("id")
    uri = c.get("uri")
    if not isinstance(cid, str) or not cid.strip():
        return {"error": "IG container response missing non-blank id"}
    if not isinstance(uri, str) or not uri.strip():
        return {"error": "IG container response missing non-blank uri"}

    # URI safety: https, no creds, hostname, not local/private
    try:
        from urllib.parse import urlparse
        import ipaddress
        import re
        p = urlparse(uri)
        if p.scheme != "https":
            return {"error": "rupload uri must be https"}
        if p.username is not None or p.password is not None:
            return {"error": "rupload uri must not contain credentials"}
        # Validate port (will raise ValueError if invalid)
        _ = p.port
        host = p.hostname
        if not host:
            return {"error": "rupload uri missing hostname"}
        # Normalize trailing dot
        host = host.rstrip('.')
        host_lower = host.lower()
        if host_lower == "localhost" or host_lower.endswith(".localhost") or host_lower == "localhost.localdomain":
            return {"error": "rupload uri cannot be localhost"}

        def _blocked_v4(v4):
            return (v4.is_private or v4.is_loopback or v4.is_link_local or
                    v4.is_reserved or v4.is_multicast or v4.is_unspecified)

        def _parse_ipv4_literal(s):
            parts = s.split('.')
            if len(parts) > 4:
                return None
            nums = []
            for part in parts:
                if not part:
                    return None
                base = 10
                p_part = part.lower()
                if p_part.startswith('0x'):
                    base = 16
                    part = part[2:]
                elif len(part) > 1 and part.startswith('0'):
                    base = 8
                try:
                    val = int(part, base)
                except ValueError:
                    return None
                nums.append(val)
            if len(nums) == 1:
                if nums[0] > 0xFFFFFFFF:
                    return None
                return ipaddress.IPv4Address(nums[0])
            if len(nums) == 2:
                a, b = nums
                if a > 255 or b > 0xFFFFFF:
                    return None
                return ipaddress.IPv4Address((a << 24) | b)
            if len(nums) == 3:
                a, b, c = nums
                if a > 255 or b > 255 or c > 0xFFFF:
                    return None
                return ipaddress.IPv4Address((a << 24) | (b << 16) | c)
            if len(nums) == 4:
                a, b, c, d = nums
                if any(x > 255 for x in nums):
                    return None
                return ipaddress.IPv4Address((a << 24) | (b << 16) | (c << 8) | d)
            return None

        if ':' in host:
            # IPv6 literal: must be valid and must not be local/reserved.
            try:
                candidate = host
                zone = None
                if '%' in candidate:
                    candidate, zone = candidate.split('%', 1)
                ip6 = ipaddress.IPv6Address(candidate)
            except Exception:
                return {"error": "Invalid rupload uri IPv6"}
            if zone is not None:
                return {"error": "rupload uri cannot use IPv6 zone id"}
            if (ip6.is_multicast or ip6.is_unspecified or ip6.is_loopback or
                ip6.is_link_local or ip6.is_reserved or ip6.is_private or
                ip6 in ipaddress.IPv6Network('fc00::/7') or
                ip6 in ipaddress.IPv6Network('fec0::/10')):
                return {"error": "rupload uri cannot be private/loopback/link-local/reserved/unspecified/multicast/site-local"}
            mapped = ip6.ipv4_mapped
            if mapped is not None and _blocked_v4(mapped):
                return {"error": "rupload uri cannot be private/loopback/link-local/reserved/unspecified/multicast"}
        else:
            ip = _parse_ipv4_literal(host)
            if ip is not None:
                if _blocked_v4(ip):
                    return {"error": "rupload uri cannot be private/loopback/link-local/reserved/unspecified/multicast"}
            else:
                # Could not parse; block if it looks numeric-ish
                if re.fullmatch(r'\d+(\.\d+)*', host):
                    return {"error": "rupload uri cannot be numeric IP (unparseable)"}
                if '0x' in host.lower():
                    return {"error": "rupload uri cannot be hex IP literal"}
    except Exception:
        return {"error": "Invalid rupload uri"}

    # Read file bytes
    try:
        with open(video_path, "rb") as f:
            data = f.read()
    except Exception as e:
        msg = _ig_sanitize_status(str(e), token)
        return {"error": f"File read failed: {msg}"}
    if len(data) != size:
        return {"error": "File size changed between stat and read"}

    headers = {"Authorization": f"OAuth {token}", "offset": "0",
               "file_size": str(size)}
    try:
        result = send("POST", uri, headers, data)
    except Exception as e:
        msg = _ig_sanitize_status(str(e), token)
        return {"error": f"Transport exception: {msg}", "container_id": cid}

    # Validate transport return
    if (not isinstance(result, tuple) or len(result) != 3):
        return {"error": "Transport must return (status, headers, body)", "container_id": cid}
    status, hdrs, body = result
    if not isinstance(status, int) or isinstance(status, bool):
        return {"error": "Transport status must be an int", "container_id": cid}
    if not isinstance(body, (bytes, str)):
        return {"error": "Transport body must be bytes or str", "container_id": cid}

    if status not in (200, 201):
        detail = body[:300] if isinstance(body, bytes) else body[:300]
        if isinstance(detail, bytes):
            detail = detail.decode("utf-8", "replace")
        detail = _ig_sanitize_status(detail, token)
        return {"error": f"IG rupload fail (HTTP {status})",
                "detail": detail, "container_id": cid}

    # Wait for finished
    ok, wajah = _ig_wait_finished(cid, token, call, sleep,
                                  poll_interval, poll_timeout)
    if not ok:
        return {"error": wajah, "container_id": cid}

    # Publish
    pub = _ig_publish(uid, cid, token, call)
    if "error" in pub:
        return pub

    media_id = pub.get("media_id")
    if not isinstance(media_id, str) or not media_id.strip():
        return {"error": "Publish response missing non-blank media_id", "container_id": cid}

    return {"dry_run": False, "platform": "instagram", "channel": channel,
            "route": "resumable", "container_id": cid,
            "media_id": media_id}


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



def ig_post_photo(channel, image_url, caption, opener=None, today=None,
                  state=None, sleep=time.sleep, poll_interval=10,
                  poll_timeout=600, item=None):
    """IG photo post (Cycle58, 16 Dec): ig_post_reel wala hi safety
    pattern — gate band = dry-run, network zero; token gate khulne
    ke baad hi. Container: image_url + caption (REELS nahi)."""
    _check_channel(channel)
    if opener is not None and not callable(opener):
        return {"error": "opener must be callable"}
    if caption is None:
        caption = ""
    if not isinstance(caption, str):
        return {"error": "caption must be a string"}
    _merr, _clean = _metadata_gate("instagram", channel, caption)
    if _merr:
        return _merr
    caption = _clean.get("caption") or caption
    if not isinstance(image_url, str) or not image_url.strip():
        return {"error": "image_url must be a non-empty string"}
    poll_err = _ig_validate_poll(poll_interval, poll_timeout)
    if poll_err:
        return {"error": poll_err}
    if not callable(sleep):
        return {"error": "sleep must be callable"}
    uid = IG_USER_ID.get(channel)
    if not isinstance(uid, str) or not uid.strip():
        return {"error": "IG user id missing for channel"}
    container = {"image_url": image_url, "caption": caption}
    _pb = _pending_block(channel, "instagram")
    if _pb:
        _pb.update(ig_user_id=uid, container_payload=container)
        return _pb
    url_check = _ig_validate_url(image_url)
    allowed, why = posting_gate(today=today, state=state)
    _guard = _poster_guard(channel, "instagram", item, allowed)
    if _guard:
        return _guard
    if not allowed:
        return {"dry_run": True, "platform": "instagram",
                "channel": channel, "ig_user_id": uid,
                "container_payload": container,
                "publish_payload": {"creation_id": "<container_id>"},
                "url_ok": url_check["ok"],
                "url_problems": url_check["problems"],
                "plan": "photo container -> status_code FINISHED intezaar "
                        "-> media_publish",
                "note": why}
    if not url_check["ok"]:
        return {"error": "image_url Meta ke kaam ka nahi: "
                         + "; ".join(url_check["problems"])}
    token = os.environ.get(f"IG_TOKEN_{channel.upper()}", "")
    if not token or not token.strip():
        return {"error": f"IG_TOKEN_{channel.upper()} nahi — GitHub Secrets jaancho"}
    call = opener if opener is not None else _request
    try:
        c = call(f"{GRAPH}/{uid}/media", data={**container, "access_token": token})
    except Exception:
        return {"error": "IG container creation request failed"}
    if not isinstance(c, dict):
        return {"error": "IG container creation returned malformed response"}
    container_id = c.get("id")
    if not isinstance(container_id, str) or not container_id.strip():
        return {"error": "IG container creation returned invalid id"}
    ok, wajah = _ig_wait_finished(container_id, token, call, sleep,
                                  poll_interval, poll_timeout)
    if not ok:
        return {"error": wajah, "container_id": container_id}
    pub = _ig_publish(uid, container_id, token, call)
    if "error" in pub:
        return pub
    return {"dry_run": False, "platform": "instagram", "channel": channel,
            "container_id": container_id, "media_id": pub["media_id"]}


def post_approved_item(item, opener=None, today=None, state=None):
    """Kind dispatcher (C32): photo_post -> ig_post_photo,
    reel -> ig_post_reel, video -> yt_upload. Ek hi dispatcher
    sab kind; approval/kill-switch pehle, poster ke andar bhi.
    Kabhi raise nahi — hamesha dict."""
    if not isinstance(item, dict):
        return {"error": "malformed_item: item dict chahiye"}
    kind = item.get("kind")
    if not isinstance(kind, str) or not kind:
        return {"error": "malformed_item: kind missing"}
    if kind not in ("photo_post", "reel", "video"):
        return {"error": f"unknown_kind: '{kind}'"}
    # Run #79: poster ke andar hi kill-switch aur per-post approval.
    # Taala aadha nahi khulta: bina approved item post nahi hoga.
    try:
        import posting_lock
        _ks_on, _ks_why = posting_lock.kill_switch()
        if _ks_on:
            return {"dry_run": True, "status": "blocked",
                    "error": (_ks_why or "kill switch on"),
                    "note": (_ks_why or "kill switch on")}
        if not posting_lock.per_post_approved(item):
            return {"error": "not_approved: per-post approved True ya "
                             "status APPROVED chahiye", "dry_run": True}
    except Exception:
        return {"error": "posting lock jaanch fail (fail-closed)"}
    channel = item.get("channel")
    if channel not in CHANNELS:
        return {"error": "malformed_item: channel galat"}
    media_url = item.get("media_url") or item.get("video_url")
    caption = item.get("caption") or item.get("title") or ""
    if not isinstance(caption, str):
        return {"error": "malformed_item: caption string chahiye"}
    if kind == "photo_post":
        if not isinstance(media_url, str) or not media_url.startswith("https://"):
            return {"error": "invalid_media_url: https media_url chahiye"}
        return ig_post_photo(channel, media_url, caption,
                             opener=opener, today=today, state=state,
                             item=item)
    if kind == "reel":
        if not isinstance(media_url, str) or not media_url.startswith("https://"):
            return {"error": "invalid_media_url: https media_url chahiye"}
        return ig_post_reel(channel, media_url, caption,
                            opener=opener, today=today, state=state,
                            item=item)
    # video -> YouTube (video_path lazmi asal upload par, C35)
    return yt_upload(channel, item.get("title") or caption,
                     item.get("description") or caption,
                     item.get("tags") or [],
                     video_url=media_url if isinstance(
                         media_url, str) else None,
                     video_path=item.get("video_path"),
                     opener=opener, today=today, state=state, item=item)

if __name__ == "__main__":
    print(json.dumps(wiring_status(), ensure_ascii=False, indent=2))
