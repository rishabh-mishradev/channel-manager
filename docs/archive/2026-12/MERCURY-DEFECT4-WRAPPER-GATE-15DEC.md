# Mercury Defect4 — posting.py wrapper gate (15 Dec 2026, 07:00 IST jaanch)

Gap: `posting_gate`/`_pending_block`/`_check_channel`/`_request` bina fail-closed
normalization ke the — manifest `allowed=1/"yes"` truthy pass, `ok=1` par pending
taala khulna, wajah/error mein secret leak, `_request` par http/file:// URL,
private/non-canonical IP, header CRLF, non-dict JSON, bina-cap response,
redirect par Authorization cross-host jaana.

Mercury rounds: pehla draft length-khaali (20,821 token), dusra 16,517 token —
asal copy splice probe 48/58 (expanded IPv6 loopback, mapped-hex, localhost.
trailing-dot, space host, galat port, method non-str crash, colon/JSON secret
leak). Corrected full round length-khaali (34,684), chhota round length-khaali
(23,884), phir 7,321 token par pieces aaye — probe 29/36 (JSON/quoted redact,
non-canonical IP return-ignore, space host bache). Micro round pehle 503, retry
10,593 token — final splice probe 36/36 PASS. Kul ~113,820 token.

Apply notes: posting.py ke top par `import re, ipaddress` jodna hai (abhi nahi
hai); neeche CHANNELS line duplicate hai (hata sakte ho); `_req_validate_method`
_Request ke baad defined hai (runtime lookup, chalta hai). Asal pipeline mein
apply abhi NAHI. Kuch post nahi hua, posting taale band.

```python
CHANNELS = ("snap", "ramtech", "editing")

# ---------- private helpers ----------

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
        pass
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


def posting_gate(today=None, state=None):
    if state is not None and not isinstance(state, dict):
        return (False, "state invalid")
    if today is not None and isinstance(today, (int, float, list, dict, bool)):
        return (False, "today invalid")
    try:
        import channel_manifest
        res = channel_manifest.posting_allowed(today=today, state=state)
    except Exception:
        return (False, "manifest error")
    if not isinstance(res, (tuple, list)) or len(res) != 2:
        return (False, "manifest bad return")
    allowed, wajah = res
    clean = _gate_sanitize_wajah(wajah)
    if allowed is True:
        return (True, clean)
    return (False, clean)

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
```
