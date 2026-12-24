# Mercury — supabase-sync hardening draft (15 Dec 2026, naya cycle draft 2/10)

Gap: `pipeline/supabase_sync.py` par dedicated semantic hardening pehle nahi tha (sirf review draft the). Asal pipeline apply **nahi** kiya. Ab 2 unapplied draft hain (1 pehle posting + ye); 10 wala limit nahi aaya, repeat gap nahi.

## Probe se sabit chook (asal code, offline)
- `_validate_url_host`: hex `0x7f000001`, decimal `2130706433`, octal `0177.0.0.1` IP roop True; IPv6-mapped `[::ffff:127.0.0.1]` True; port 99999/0 True.
- `redact`: DATABASE_URL/SESSION_COOKIE/AUTH/PRIVATE naam wali env value, `api_key:` value, gsk_ token, URL userinfo, JWT leak.
- `_merge_usage`: base 10, local 0, fresh 5 par calls=-5; bool calls gin liya.
- `merge_posting_ledger`: `javascript:` posted_url barkarar; post_id list/bool accept.
- `_safe_path_component`: `%2e%2e/secret`, `?`/`#`/bidi path True. `_safe_filename_component`: bidi/`..`/`.env` True. `_safe_json_string`: bidi/zero-width barkarar.
- `pick_state_row`: updated_at string sort — +05:30 wali purani row asal nayi Z row se upar chuni gayi.

## Mercury
low, max 65536, ek call, kul 22,058 token. Draft ke function asal file copy (/tmp overlay) mein splice karke jaanche — pehle splice mein `_SENSITIVE_ENV_SUBSTRINGS` constant chhoota tha (draft block mein hai, apply lane saath rakhe).

## Jaanch (offline overlay, asal code untouched, network-zero)
- Naya draft test 29/29 PASS; Muse probe dobara 10/10 saaf (asal supabase.co signed URL pass, Devanagari ZWJ barkarar).
- Maujooda `test_supabase_cas_15dec` overlay par 23/23 PASS.

## Apply note
- `_SENSITIVE_ENV_SUBSTRINGS` constant function ke saath lazmi; DSN/BEARER/SESSION segment ismein nahi — apply lane chahe toh jode, gate dheela na kare.
- Behaviour: numeric-IP roop/port sakht, ledger nakli URL/post_id reject, usage negative clamp, row chunav timezone-aware.

## NOT VERIFIED
Asal Supabase live fetch/upsert/signed URL, Windows laptop, asal env naam. Kuch post/push/deploy/network nahi, posting taale band (`POSTING_ENABLED: "false"`, `POSTING_NOT_BEFORE: "2026-12-17"`).

---

## Hardening draft — `pipeline/supabase_sync.py`

Neeche sirf badle hue functions hain. Signatures asal hain, baaki file chhuī nahi gayi. Har function copy-paste layak hai.

---

### 1. `_validate_url_host`

```python
def _validate_url_host(url, env=None):
    """https + saaf host jaanch, DNS nahi (offline/TOCTOU se bacho).

    IP-literal host private/reserved ho toh band; naam wala host
    syntax se jaancha jata hai, asal connection urllib karega.
    Hex/decimal/octal IPv4 roop, IPv6-mapped loopback, galat port
    sab yahin band hote hain.
    """
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return False
    if parsed.scheme != "https" or parsed.username or parsed.password:
        return False
    # Port validation: 0 aur 65535 se upar band
    try:
        port = parsed.port
    except ValueError:
        return False
    if port is not None and (port < 1 or port > 65535):
        return False

    host = (parsed.hostname or "").lower().rstrip(".")
    if not host or host in ("localhost", "localhost.localdomain") \
            or host.endswith(".localhost") or host.endswith(".local"):
        return False
    if any(c in host for c in " \t\r\n\x00_"):
        return False

    # Numeric IP roop normalise karo (hex/decimal/octal, IPv4 shorthand)
    addr = _normalize_ip_literal(host)
    if addr is None:
        # DNS naam: label-level validation
        if ".." in host or host.startswith("-") or host.endswith("-"):
            return False
        for label in host.split("."):
            if not label or len(label) > 63:
                return False
            if not re.fullmatch(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?", label):
                return False
        return True

    # IPv6-mapped IPv4 ko IPv4 jaisa treat karo
    if addr.version == 6 and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return _is_public_ip(addr)
```

Helper (module-level, naya chhota function — `_validate_url_host` ke saath rakho):

```python
def _normalize_ip_literal(host):
    """Hex/decimal/octal IPv4 roop aur IPv4 shorthand ko
    ipaddress object mein badalne ki koshish. Nahi ban paya -> None."""
    # Direct parse
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        pass

    # Dotted octal/hex components
    if re.fullmatch(r"[0-9a-fA-F.xX]+", host) and "." in host:
        parts = host.split(".")
        if len(parts) == 4:
            nums = []
            ok = True
            for p in parts:
                try:
                    if re.fullmatch(r"0[xX][0-9a-fA-F]+", p):
                        nums.append(int(p, 16))
                    elif len(p) > 1 and p.startswith("0") \
                            and re.fullmatch(r"0[0-7]+", p):
                        nums.append(int(p, 8))
                    elif re.fullmatch(r"[0-9]+", p):
                        nums.append(int(p, 10))
                    else:
                        ok = False
                        break
                except ValueError:
                    ok = False
                    break
            if ok and all(0 <= n <= 255 for n in nums):
                try:
                    return ipaddress.ip_address(
                        ".".join(str(n) for n in nums))
                except ValueError:
                    pass

    # Single integer forms
    for pattern, base in ((r"0[xX][0-9a-fA-F]+", 16),
                          (r"[0-9]+", 10),
                          (r"0[0-7]+", 8)):
        if re.fullmatch(pattern, host):
            try:
                val = int(host, base)
                if 0 <= val <= 0xFFFFFFFF:
                    return ipaddress.ip_address(val)
            except ValueError:
                pass
    return None
```

---

### 2. `_secret_values` aur `redact`

```python
_SENSITIVE_ENV_SUBSTRINGS = (
    "KEY", "SECRET", "TOKEN", "PASSWORD",
    "AUTH", "COOKIE", "PRIVATE", "CREDENTIAL", "DATABASE_URL",
)


def _secret_values(env=None):
    env = env if env is not None else os.environ
    vals = set()
    for k, v in env.items():
        upper = k.upper()
        if any(t in upper for t in _SENSITIVE_ENV_SUBSTRINGS):
            if v:
                vals.add(str(v))
    return vals


def redact(text, env=None):
    """Kisi bhi error/log text se secret value hata do (belt + braces)."""
    _, key, _ = config(env)
    out = str(text)
    if key:
        out = out.replace(key, "<redacted>")
    for secret in _secret_values(env):
        if secret and secret != key:
            out = out.replace(secret, "<redacted>")
    # scrub common token query params
    out = re.sub(r"([?&](?:token|apikey|access_token|sig)=)[^&\s]+",
                 r"\1<redacted>", out)
    # Bearer/ApiKey headers in text
    out = re.sub(r"(?i)(bearer|apikey)\s+[A-Za-z0-9._~+/-]+",
                 r"\1 <redacted>", out)
    # api_key: <value> / password=... style
    out = re.sub(
        r"(?i)(api[_-]?key|apikey|access[_-]?token|auth[_-]?token"
        r"|secret|password)\s*[:=]\s*\S+",
        r"\1=<redacted>", out)
    # gsk_ / ghp_ prefixes (test mein prefix jod kar bana)
    out = re.sub(r"(?:gsk_|ghp_)[A-Za-z0-9._-]+", "<redacted>", out)
    # URL userinfo
    out = re.sub(r"(?i)([a-z][a-z0-9+.-]*://)[^/\s@]+@",
                 r"\1<redacted>@", out)
    # JWT
    out = re.sub(
        r"eyJ[A-Za-z0-9_-]*\.[A-Za-z0-9_-]*\.[A-Za-z0-9_-]*",
        "<redacted>", out)
    return out
```

---

### 3. `_merge_usage`

```python
def _merge_usage(base, local, fresh):
    """usage calls delta merge: fresh + (local - base), last max.
    calls kabhi negative nahi hota; bool/float/garbage 0 mana jata hai."""
    base = base if isinstance(base, dict) else {}
    local = local if isinstance(local, dict) else {}
    fresh = fresh if isinstance(fresh, dict) else {}
    result = copy.deepcopy(fresh)

    def _int_calls(value):
        if isinstance(value, bool):
            return 0
        if isinstance(value, int):
            return max(0, value)
        try:
            value = int(value)
        except (TypeError, ValueError):
            return 0
        return max(0, value)

    for name, info in local.items():
        if not isinstance(info, dict):
            continue
        base_info = base.get(name) if isinstance(base.get(name), dict) else {}
        try:
            delta = _int_calls(info.get("calls")) - _int_calls(
                base_info.get("calls"))
        except (TypeError, ValueError):
            delta = 0
        cur = result.get(name) if isinstance(result.get(name), dict) else {}
        cur_calls = _int_calls(cur.get("calls"))
        calls = max(0, cur_calls + delta)
        last = max(str(cur.get("last") or ""), str(info.get("last") or ""))
        result[name] = {**cur, "calls": calls, "last": last or cur.get("last")}
    return result
```

---

### 4. `merge_posting_ledger`

```python
def merge_posting_ledger(*lists):
    """postingLedger union-merge: rank posted > outcome_unknown >
    attempting > failed > blocked — attempting/outcome_unknown
    kabhi ghate nahi, duplicate post ka darwaza band rahe.
    Unsafe posted_url (javascript:, non-https, private host) wali
    entry drop hoti hai; post_id sirf non-empty string ho sakta hai."""
    m = {}

    def _safe_posted_url(value):
        if value is None:
            return True
        if not isinstance(value, str) or not value:
            return False
        if not value.startswith("https://"):
            return False
        return _validate_url_host(value)

    for lst in lists:
        for e in lst if isinstance(lst, list) else []:
            if not isinstance(e, dict):
                continue
            pid, plat, st = e.get("post_id"), e.get("platform"), e.get("status")
            if not isinstance(pid, str) or not pid.strip():
                continue
            if plat not in ("youtube", "instagram") or st not in _LEDGER_RANK:
                continue
            if not _safe_posted_url(e.get("posted_url")):
                continue
            k = (str(pid), plat)
            cur = m.get(k)
            if cur is None or _LEDGER_RANK[st] > _LEDGER_RANK[cur["status"]] or (
                    _LEDGER_RANK[st] == _LEDGER_RANK[cur["status"]]
                    and not cur.get("posted_url") and e.get("posted_url")):
                m[k] = copy.deepcopy(e)
    return list(m.values())
```

---

### 5. `_safe_path_component`

```python
def _safe_path_component(path):
    """Object path: slash wale segment chalenge, traversal nahi.
    Percent-encoding, query/fragment, bidi/format control chars band."""
    if not isinstance(path, str) or not path or len(path) > 1024:
        return False
    if "\\" in path or path.startswith("/") or path.endswith("/"):
        return False
    if any(c in path for c in ("\n", "\r", "\x00")):
        return False
    if "%" in path or "?" in path or "#" in path:
        return False
    dangerous = set(map(ord, "\u202a\u202b\u202c\u202d\u202e"
                            "\u2066\u2067\u2068\u2069"
                            "\u200e\u200f\u200b\u061c\ufeff"))
    if any(ord(ch) in dangerous for ch in path):
        return False
    return all(seg not in ("", ".", "..") for seg in path.split("/"))
```

---

### 6. `_safe_filename_component`

```python
def _safe_filename_component(name):
    """Reject CRLF, null, path separators, length cap, hidden files,
    bidi/format controls. Devanagari ZWJ (U+200D) allowed."""
    if not isinstance(name, str) or not name:
        return False
    if any(c in name for c in ("\n", "\r", "\x00", "/", "\\")):
        return False
    if len(name) > 255:
        return False
    if name in (".", "..") or name.startswith("."):
        return False
    dangerous = set(map(ord, "\u202a\u202b\u202c\u202d\u202e"
                            "\u2066\u2067\u2068\u2069"
                            "\u200e\u200f\u200b\u061c\ufeff"))
    if any(ord(ch) in dangerous for ch in name):
        return False
    return True
```

---

### 7. `_safe_json_string`

```python
def _safe_json_string(value, max_len=200000):
    """Coerce to string, remove control chars and bidi/format controls.
    Devanagari ZWJ (U+200D) aur aam Hindi/English text barkarar."""
    if not isinstance(value, str):
        value = str(value)
    if len(value) > max_len:
        value = value[:max_len]
    dangerous = set(map(ord, "\u202a\u202b\u202c\u202d\u202e"
                            "\u2066\u2067\u2068\u2069"
                            "\u200e\u200f\u200b\u061c\ufeff"))
    out = []
    for ch in value:
        code = ord(ch)
        if code < 32 and ch not in ("\t", "\n", "\r"):
            continue
        if 127 <= code <= 159:
            continue
        if code in dangerous:
            continue
        out.append(ch)
    return "".join(out)
```

---

### 8. `pick_state_row`

```python
def pick_state_row(rows):
    """app_state rows mein se sahi row chuno -> (row_id, source, data).
    Niyam: data wali user row pehle, legacy baad mein, ajnabi row
    kabhi nahi. updated_at timezone-aware compare hota hai; malformed
    updated_at ko sabse purana mana jata hai (fail-safe)."""
    rows = [r for r in (rows or [])
            if isinstance(r, dict) and str(r.get("id") or "").strip()]

    def _ts_key(r):
        ts = _parse_ts(r.get("updated_at"))
        if ts is None:
            return datetime.datetime.min.replace(tzinfo=datetime.timezone.utc)
        return ts

    by_newest = sorted(rows, key=_ts_key, reverse=True)
    user_rows = [r for r in by_newest
                 if _UUID_RE.match(str(r["id"]).strip())]
    for row in user_rows:                    # data wali user row pehle
        if _row_has_data(row):
            return str(row["id"]).strip(), "user-id", row["data"]
    legacy = next((r for r in by_newest
                   if str(r["id"]).strip() == LEGACY_STATE_ID), None)
    if legacy is not None and _row_has_data(legacy):
        return LEGACY_STATE_ID, "legacy", legacy["data"]
    if user_rows:                            # khaali user row hi hai
        return str(user_rows[0]["id"]).strip(), "user-id", {}
    if legacy is not None:
        return LEGACY_STATE_ID, "legacy", {}
    return LEGACY_STATE_ID, "legacy-fallback-new", {}
```

---

## Offline unittest file

`test_supabase_sync_hardening.py`

```python
import os
import sys
import unittest

# pipeline dir se import
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import supabase_sync as s


class TestValidateUrlHost(unittest.TestCase):
    def test_valid_supabase_url(self):
        self.assertTrue(s._validate_url_host("https://abc123.supabase.co"))
        self.assertTrue(s._validate_url_host(
            "https://abc123.supabase.co/rest/v1/rpc?apikey=x"))

    def test_loopback_forms_rejected(self):
        for bad in (
            "https://0x7f000001/",
            "https://2130706433/",
            "https://0177.0.0.1/",
            "https://127.0.0.1/",
            "https://[::ffff:127.0.0.1]/",
            "https://[::1]/",
        ):
            self.assertFalse(s._validate_url_host(bad), bad)

    def test_private_and_reserved_rejected(self):
        for bad in (
            "https://10.0.0.1/",
            "https://192.168.1.1/",
            "https://169.254.169.254/",
            "https://localhost/",
            "https://foo.local/",
        ):
            self.assertFalse(s._validate_url_host(bad), bad)

    def test_bad_port_rejected(self):
        self.assertFalse(s._validate_url_host("https://example.com:99999/"))
        self.assertFalse(s._validate_url_host("https://example.com:0/"))
        self.assertFalse(s._validate_url_host("https://example.com:abc/"))

    def test_userinfo_rejected(self):
        self.assertFalse(s._validate_url_host("https://user:pass@example.com/"))


class TestRedact(unittest.TestCase):
    def setUp(self):
        self.env = {
            "DATABASE_URL": "postgres://u:p@db.example.com/db",
            "SESSION_COOKIE": "session_cookie_val",
            "MY_AUTH": "my_auth_val",
            "PRIVATE_THING": "private_thing_val",
            "SUPABASE_URL": "https://abc.supabase.co",
            "SUPABASE_SERVICE_ROLE_KEY": "service_key_val",
        }

    def test_env_secret_names_redacted(self):
        text = "db=postgres://u:p@db.example.com/db cookie=session_cookie_val auth=my_auth_val priv=private_thing_val"
        out = s.redact(text, self.env)
        self.assertNotIn("session_cookie_val", out)
        self.assertNotIn("my_auth_val", out)
        self.assertNotIn("private_thing_val", out)
        self.assertNotIn("postgres://u:p@db.example.com/db", out)

    def test_api_key_pattern(self):
        out = s.redact("api_key: sk_live_abc123", self.env)
        self.assertNotIn("sk_live_abc123", out)
        self.assertIn("<redacted>", out)

    def test_gsk_token(self):
        token = "gsk_" + "a" * 24
        out = s.redact("token=" + token, self.env)
        self.assertNotIn(token, out)

    def test_url_userinfo(self):
        out = s.redact("see https://user:pass@example.com/x", self.env)
        self.assertNotIn("user:pass", out)
        self.assertIn("<redacted>@", out)

    def test_jwt(self):
        jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"
        out = s.redact("jwt=" + jwt, self.env)
        self.assertNotIn(jwt, out)

    def test_hindi_english_text_untouched(self):
        text = "नमस्ते दुनिया! Something went wrong with row id 42."
        out = s.redact(text, self.env)
        self.assertIn("नमस्ते दुनिया!", out)
        self.assertIn("Something went wrong with row id 42.", out)


class TestMergeUsage(unittest.TestCase):
    def test_negative_calls_clamped(self):
        base = {"x": {"calls": 10, "last": "2026-01-01T00:00:00Z"}}
        local = {"x": {"calls": 0, "last": "2026-01-02T00:00:00Z"}}
        fresh = {"x": {"calls": 5, "last": "2026-01-03T00:00:00Z"}}
        out = s._merge_usage(base, local, fresh)
        self.assertEqual(out["x"]["calls"], 0)

    def test_bool_calls_ignored(self):
        base = {"x": {"calls": 1}}
        local = {"x": {"calls": True}}
        fresh = {"x": {"calls": 2}}
        out = s._merge_usage(base, local, fresh)
        self.assertEqual(out["x"]["calls"], 1)

    def test_normal_merge(self):
        base = {"x": {"calls": 5, "last": "2026-01-01T00:00:00Z"}}
        local = {"x": {"calls": 7, "last": "2026-01-02T00:00:00Z"}}
        fresh = {"x": {"calls": 3, "last": "2026-01-03T00:00:00Z"}}
        out = s._merge_usage(base, local, fresh)
        self.assertEqual(out["x"]["calls"], 5)
        self.assertEqual(out["x"]["last"], "2026-01-03T00:00:00Z")


class TestMergePostingLedger(unittest.TestCase):
    def test_javascript_posted_url_dropped(self):
        entries = [{
            "post_id": "p1", "platform": "youtube", "status": "posted",
            "posted_url": "javascript:alert(1)",
        }]
        out = s.merge_posting_ledger(entries)
        self.assertEqual(out, [])

    def test_post_id_list_or_bool_dropped(self):
        for bad_pid in (["a"], True, 123):
            entries = [{
                "post_id": bad_pid, "platform": "youtube",
                "status": "posted", "posted_url": "https://example.com",
            }]
            out = s.merge_posting_ledger(entries)
            self.assertEqual(out, [])

    def test_valid_entry_kept(self):
        entries = [{
            "post_id": "p1", "platform": "youtube", "status": "posted",
            "posted_url": "https://example.com/watch?v=1",
        }]
        out = s.merge_posting_ledger(entries)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["post_id"], "p1")


class TestSafePathComponent(unittest.TestCase):
    def test_traversal_forms_rejected(self):
        for bad in (
            "%2e%2e/secret",
            "a/b?x=1",
            "a/b#c",
            "a/\u202e/secret",
            "..",
            "a/../b",
        ):
            self.assertFalse(s._safe_path_component(bad), bad)

    def test_valid_path_allowed(self):
        self.assertTrue(s._safe_path_component("a/b/c"))
        self.assertTrue(s._safe_path_component("folder/file.txt"))


class TestSafeFilenameComponent(unittest.TestCase):
    def test_bidi_and_hidden_rejected(self):
        for bad in ("\u202eabc", "..", ".env", "a/b", "a\\b"):
            self.assertFalse(s._safe_filename_component(bad), bad)

    def test_devanagari_zwj_allowed(self):
        name = "क\u200dष"  # Devanagari ZWJ
        self.assertTrue(s._safe_filename_component(name))

    def test_normal_name_allowed(self):
        self.assertTrue(s._safe_filename_component("video_2026.mp4"))


class TestSafeJsonString(unittest.TestCase):
    def test_bidi_and_zero_width_removed(self):
        self.assertNotIn("\u202e", s._safe_json_string("a\u202eb"))
        self.assertNotIn("\u200b", s._safe_json_string("a\u200bb"))

    def test_devanagari_zwj_kept(self):
        text = "क\u200dष"
        self.assertEqual(s._safe_json_string(text), text)

    def test_hindi_text_kept(self):
        text = "नमस्ते दुनिया"
        self.assertEqual(s._safe_json_string(text), text)


class TestPickStateRow(unittest.TestCase):
    def test_timezone_aware_sort(self):
        rows = [
            {"id": "11111111-1111-1111-1111-111111111111",
             "updated_at": "2026-12-15T10:00:00+05:30",  # 04:30Z
             "data": {"a": 1}},
            {"id": "22222222-2222-2222-2222-222222222222",
             "updated_at": "2026-12-15T06:00:00Z",  # 06:00Z, asal nayi
             "data": {"b": 2}},
        ]
        row_id, source, data = s.pick_state_row(rows)
        self.assertEqual(row_id, "22222222-2222-2222-2222-222222222222")
        self.assertEqual(source, "user-id")
        self.assertEqual(data, {"b": 2})

    def test_malformed_updated_at_does_not_crash(self):
        rows = [
            {"id": "11111111-1111-1111-1111-111111111111",
             "updated_at": "garbage", "data": {"a": 1}},
            {"id": "22222222-2222-2222-2222-222222222222",
             "updated_at": "2026-12-15T06:00:00Z", "data": {"b": 2}},
        ]
        row_id, _, data = s.pick_state_row(rows)
        self.assertEqual(row_id, "22222222-2222-2222-2222-222222222222")
        self.assertEqual(data, {"b": 2})

    def test_data_user_row_before_legacy(self):
        rows = [
            {"id": "rishabh", "updated_at": "2026-12-15T06:00:00Z",
             "data": {"legacy": True}},
            {"id": "11111111-1111-1111-1111-111111111111",
             "updated_at": "2026-12-14T06:00:00Z",
             "data": {"user": True}},
        ]
        row_id, source, data = s.pick_state_row(rows)
        self.assertEqual(source, "user-id")
        self.assertEqual(data, {"user": True})

    def test_unknown_row_never_picked(self):
        rows = [
            {"id": "unknown-row", "updated_at": "2026-12-15T06:00:00Z",
             "data": {"x": 1}},
        ]
        row_id, source, data = s.pick_state_row(rows)
        self.assertEqual(row_id, "rishabh")
        self.assertEqual(source, "legacy-fallback-new")
        self.assertEqual(data, {})


if __name__ == "__main__":
    unittest.main()
```

---

## Behaviour changes (owner ko batana)

1. `_validate_url_host` ab hex/decimal/octal IPv4 roop, IPv6-mapped loopback, port `0`/`>65535`, aur invalid port syntax ko band karta hai. DNS naam ab label-level validation se guzarta hai (leading/trailing hyphen, 63-char label limit).
2. `redact` ab `DATABASE_URL`, `SESSION_COOKIE`, `MY_AUTH`, `PRIVATE_THING` jaise env naam ke values bhi hata hai. `api_key: <value>`, `gsk_`/`ghp_` tokens, URL userinfo, aur JWT pattern bhi scrub hote hain.
3. `_merge_usage` ab `calls` kabhi negative nahi hota; bool/float/garbage calls ko `0` mana jata hai.
4. `merge_posting_ledger` ab unsafe `posted_url` (`javascript:`, non-https, private host) wali entries drop karta hai. `post_id` sirf non-empty string accept hota hai — list/bool/int reject.
5. `_safe_path_component` ab percent-encoding (`%2e%2e`), `?`, `#`, aur bidi/format control chars reject karta hai.
6. `_safe_filename_component` ab `.`/`..`/hidden files (`.env`) aur bidi/format controls reject karta hai. Devanagari ZWJ (U+200D) allowed hai.
7. `_safe_json_string` ab bidi/format controls (U+202E, U+200B, etc.) hata deta hai; Devanagari ZWJ aur aam Hindi/English text barkarar rehta hai.
8. `pick_state_row` ab `updated_at` ko timezone-aware datetime se compare karta hai. Malformed `updated_at` ko sabse purana mana jata hai (crash/fail-open nahi).

---

## NOT VERIFIED

- Ye draft **run nahi kiya gaya**. Asal code par apply karke `pytest`/`unittest` chalana zaroori hai.
- `_normalize_ip_literal` ke edge cases (e.g. `127.1` shorthand, `0x7f.0.0.1`) asal Python version par test karna chahiye.
- `redact` ke regex Hindi/English error text ko na bigadein, ye alag se verify karo.
- `merge_posting_ledger` mein `posted_url` ke liye `_validate_url_host` use ho raha hai — agar koi valid use-case non-public `posted_url` rakhta hai, toh wo ab drop hoga.