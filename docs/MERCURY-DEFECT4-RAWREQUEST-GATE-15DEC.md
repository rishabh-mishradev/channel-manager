# Mercury Defect4 — posting.py _raw_request/_range_next gate (15 Dec 2026, 07:05 IST jaanch)

Gap: `_raw_request` bina jaanch ke method/url/headers/body network par bhejta tha
(http/file URL, private/non-canonical IP, localhost, header CRLF, non-dict
headers, str body), response bina cap ke `read()` (memory), network/HTTPError
exception mein session URI/token leak, status malformed pass; `_range_next`
non-dict/non-str headers par crash, `bytes=5-99`/unicode-digit/huge range
accept, malformed fallback (negative/str/bool) waisa hi wapas.

Mercury rounds: pehla draft 12,577 token — asal copy splice probe 63/70
(1.2.3.256, 08.0.0.1, public int-IP 134744072, single-label host, unicode
host, header unicode value, HTTPError read-raise secret leak). Corrected round
6,261 token interface regression le aaya (signature badla, urlopen redirect,
public IP band) — reject. Micro round 10,677 token — probe 70/70 PASS.
Kul 29,515 token. Muse ki 2 chhoti safai final code mein shamil aur dobara
probe 70/70: resp `with`+`.status` (getcode ki jagah), port-access try ke
andar, URLError bhi generic OSError (OSError subclass hai, raw leak rukta hai).

Probe (asal posting.py copy splice, stub opener, network zero): happy 308/200,
public IP pass; lowercase/CRLF method, http/file/localhost/private/metadata/
int/hex/octal/short IP, IPv6 loopback/mapped/6to4, userinfo/fragment/bad
port/space/underscore host, IP-like galat, single-label/unicode host, header
CRLF/dup/unicode, body str/int/oversize sab pre-network block, error mein
secret/url nahi; HTTPError 403/308 return, read-raise/oversize generic
OSError, URLError secret scrub, status 999 block, resp header CRLF strip;
_range_next strict bytes=0-N, baaki sab validated fallback.

Apply notes: posting.py mein `import re, ipaddress` jodna hai (wrapper-gate
draft ke saath ek hi baar); neeche ka block purane `_NoRedirect`+
`_raw_request`+`_range_next` ki jagah. Response cap 1MiB, body cap 64MiB.
Asal pipeline mein apply abhi NAHI. Kuch post nahi hua, posting taale band.

```python
import re, ipaddress

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None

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
        pass
    return out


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
```
