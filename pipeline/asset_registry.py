"""Phase 1.3 — permanent exact-asset registry (ek hi jagah).

Append-only: entry kabhi badli/miti nahi, wahi SHA dobara register
= purani entry hi sach. Exact file bytes ka SHA-256 hi pehchan hai;
URL/job-id hash kabhi nahi. DB table schema.sql mein hai
(public.asset_registry, update/delete revoke) — yahan state wala
registry + DB row ka shape ek saath rehta hai taaki dono milein.
"""
import datetime, hashlib, json, os
import collections.abc
import ipaddress
import urllib.parse
import urllib.request
import urllib.error
import re

CHANNELS = ("snap", "editing", "ramtech")
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30),
                        "Asia/Kolkata")
_META_KEYS = ("content_type", "source", "rights", "media_ref",
              "thumbnail_sha", "audio_sha")

_MAX_META_VAL = 2000
_MAX_ERROR_TEXT = 300


def _hex_ok(s):
    return len(s) == 64 and all(c in "0123456789abcdef" for c in s)


def _cap_text(t, limit=_MAX_ERROR_TEXT):
    if not isinstance(t, str):
        try:
            t = str(t)
        except Exception:
            t = ""
    return t[:limit]


def _valid_sha(s):
    return isinstance(s, str) and s.startswith("sha256-") and _hex_ok(s[7:])


def sha_of_bytes(data):
    if not isinstance(data, (bytes, str)):
        return ""
    if isinstance(data, str):
        data = data.encode()
    if not data:
        return ""
    return "sha256-" + hashlib.sha256(data).hexdigest()


def sha_of_file(path):
    """Exact file bytes ka SHA; file na ho/khaali ho toh khaali —
    caller blocked karega, URL hash fallback kabhi nahi."""
    if not isinstance(path, str):
        return ""
    try:
        if os.path.isdir(path):
            return ""
        h = hashlib.sha256()
        total = 0
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
                total += len(chunk)
        return "sha256-" + h.hexdigest() if total else ""
    except (OSError, TypeError, ValueError):
        return ""


def metadata_sha(meta):
    """Canonical metadata hash — key order se farak nahi padta."""
    if not isinstance(meta, dict):
        meta = {}
    canon = {}
    for k in _META_KEYS:
        v = meta.get(k)
        if not isinstance(v, str):
            try:
                v = str(v) if v is not None else ""
            except Exception:
                v = ""
        canon[k] = v[:_MAX_META_VAL]
    return "sha256-" + hashlib.sha256(
        json.dumps(canon, sort_keys=True).encode()).hexdigest()


def check(state, sha, job_id="", channel=None):
    """Wahi exact file dusre job/channel par = blocked."""
    if not isinstance(state, dict):
        return {"ok": False, "status": "blocked",
                "wajah": "asset registry nahi mila — register band"}
    if not isinstance(sha, str) or not isinstance(job_id, str):
        return {"ok": False, "status": "blocked",
                "wajah": "asset SHA/job id galat — register band"}
    reg = state.get("assetRegistry")
    if not isinstance(reg, list):
        return {"ok": False, "status": "blocked",
                "wajah": "asset registry nahi mila — register band"}
    for e in reg:
        if not isinstance(e, dict):
            continue
        if e.get("sha") != sha:
            continue
        # If sha matches, check if it's the same job/channel.
        if (e.get("job_id") != job_id
                or (channel is not None and e.get("channel") != channel)):
            return {"ok": False, "status": "blocked",
                    "wajah": f"exact asset repeat (pehle job "
                             f"{_cap_text(e.get('job_id'))}, channel "
                             f"{_cap_text(e.get('channel'))})"}
    return {"ok": True}


def register(state, sha, channel, job_id="", **meta):
    if channel not in CHANNELS:
        return {"ok": False, "status": "blocked",
                "wajah": f"channel galat: {_cap_text(channel)}"}
    if not _valid_sha(sha):
        return {"ok": False, "status": "blocked",
                "wajah": "asset SHA-256 sahi nahi — register band"}
    if not isinstance(job_id, str):
        return {"ok": False, "status": "blocked",
                "wajah": "job_id string hona chahiye"}
    if not isinstance(state, dict):
        return {"ok": False, "status": "blocked",
                "wajah": "state dict nahi hai — register band"}
    if "assetRegistry" not in state:
        state["assetRegistry"] = []
    r = check(state, sha, job_id, channel=channel)
    if not r["ok"]:
        return r
    reg = state["assetRegistry"]

    # Cap and stringify meta values.
    clean_meta = {}
    for k in _META_KEYS:
        if k in meta:
            v = meta[k]
            if not isinstance(v, str):
                try:
                    v = str(v)
                except Exception:
                    v = ""
            clean_meta[k] = v[:_MAX_META_VAL]

    existing = next((e for e in reg
                     if isinstance(e, dict) and e.get("sha") == sha),
                    None)
    if existing is None:
        entry = {"asset_id": "asset-" + sha[7:23], "sha": sha,
                 "channel": channel, "job_id": job_id,
                 "registered_at": datetime.datetime.now(IST).isoformat(),
                 "metadata_sha": metadata_sha(clean_meta),
                 **clean_meta}
        reg.append(entry)
        r["entry"] = entry
    else:
        r["entry"] = existing
    return r


def db_row(entry):
    """schema.sql public.asset_registry wali row ka shape.
    If entry is not a dict, return a safe empty row."""
    if not isinstance(entry, dict):
        entry = {}
    return {"asset_id": entry.get("asset_id") or
            "asset-" + str(entry.get("sha") or "")[7:23],
            "sha256": entry.get("sha") or "",
            "channel": entry.get("channel") or "",
            "job_id": entry.get("job_id") or "",
            "content_type": entry.get("content_type") or "",
            "source": entry.get("source") or "",
            "rights": entry.get("rights") or "",
            "media_ref": entry.get("media_ref") or "",
            "thumbnail_sha": entry.get("thumbnail_sha") or "",
            "audio_sha": entry.get("audio_sha") or "",
            "metadata_sha": entry.get("metadata_sha") or ""}


def _remote_cfg(env=None):
    if env is None:
        env = os.environ
    if not isinstance(env, collections.abc.Mapping):
        return "", ""
    url_raw = env.get("SUPABASE_URL")
    key_raw = env.get("SUPABASE_SERVICE_ROLE_KEY") or env.get(
        "SUPABASE_SERVICE_KEY")
    url = url_raw if isinstance(url_raw, str) else ""
    key = key_raw if isinstance(key_raw, str) else ""
    return url.strip().rstrip("/"), key.strip()


def _is_noncanonical_ip(host):
    """Return True if host is a numeric IP representation that is not a
    canonical public dotted-quad (i.e., potentially obfuscated form)."""
    # single integer like "2130706433"
    if host.isdigit():
        return True
    # hex integer like "0x7f000001"
    if re.fullmatch(r'0[xX][0-9a-fA-F]+', host):
        return True
    # split by dots
    parts = host.split('.')
    if not parts:
        return False
    # all parts must be numeric (digits) to be suspicious
    if all(p.isdigit() for p in parts):
        if len(parts) != 4:
            # e.g., 127.1, 127.0.1
            return True
        # exactly 4 parts; check for leading zeros (octal)
        for p in parts:
            if len(p) > 1 and p[0] == '0':
                return True
        # canonical dotted quad, but we need to check if it's a valid IP
        try:
            ipaddress.ip_address(host)
        except ValueError:
            # invalid, e.g., out-of-range octet
            return True
        # valid canonical dotted quad; allowed later if public
        return False
    # hex dotted like "0x7f.0x0.0x0.0x1"
    if re.fullmatch(r'(0[xX][0-9a-fA-F]+\.)+0[xX][0-9a-fA-F]+', host):
        return True
    return False


def _is_public_https(url):
    if not isinstance(url, str) or not url:
        return False
    try:
        parts = urllib.parse.urlparse(url)
    except ValueError:
        return False
    if parts.scheme != "https":
        return False
    if parts.username is not None or parts.password is not None:
        return False
    host = parts.hostname
    if not host:
        return False
    host = host.lower()
    if host == "localhost" or host.endswith((".local", ".localhost")):
        return False
    # Reject control/space
    if any(c.isspace() or ord(c) < 33 or ord(c) > 126 for c in host):
        return False
    # Block non-canonical numeric IP forms
    if _is_noncanonical_ip(host):
        return False
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        # hostname: allowed if basic characters look sane
        return True
    else:
        if (addr.is_private or addr.is_loopback or addr.is_link_local
                or addr.is_reserved or addr.is_multicast
                or addr.is_unspecified):
            return False
        return True


def _redact(msg, secret):
    """Replace occurrences of secret (e.g., service key) with [REDACTED]."""
    if not isinstance(msg, str) or not secret:
        return msg
    return msg.replace(secret, "[REDACTED]")


def _default_opener(method, url, headers, body):
    req = urllib.request.Request(url, data=body, headers=headers,
                                 method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def insert_remote(entry, env=None, opener=None):
    """Ek entry public.asset_registry mein. -> {ok, status, ...}"""
    url, key = _remote_cfg(env)
    if not url or not key:
        return {"ok": False, "status": "skipped",
                "error": "SUPABASE_URL/SERVICE_ROLE secret nahi — "
                         "asset registry sirf state mein hai"}
    row = db_row(entry)
    if not _valid_sha(row["sha256"]) or row["channel"] not in CHANNELS:
        return {"ok": False, "status": "blocked",
                "error": "asset row adhoori (sha/channel) — insert band"}
    if not _is_public_https(url):
        return {"ok": False, "status": "blocked",
                "error": "SUPABASE_URL sahi nahi (https public host "
                         "chahiye) — insert band"}
    if opener is not None and not callable(opener):
        return {"ok": False, "status": "error",
                "error": "opener callable nahi hai — network band"}
    op = opener or _default_opener
    headers = {"apikey": key, "Authorization": f"Bearer {key}",
               "Content-Type": "application/json",
               "Prefer": "resolution=ignore-duplicates,"
                         "return=representation"}
    body = json.dumps(row).encode()
    try:
        status, text = op("POST", f"{url}/rest/v1/asset_registry",
                          headers, body)
    except Exception as e:
        msg = _cap_text(f"opener POST exception: {e}")
        msg = _redact(msg, key)
        return {"ok": False, "status": "error", "error": msg}

    if not isinstance(status, int):
        try:
            status = int(status)
        except Exception:
            return {"ok": False, "status": "error",
                    "error": "response status galat hai"}

    if isinstance(text, bytes):
        text = text.decode("utf-8", "replace")
    elif not isinstance(text, str):
        text = str(text)

    if status not in (200, 201):
        msg = _cap_text(
            f"asset_registry insert fail HTTP {status} "
            f"(schema.sql chalaya?): {text}")
        msg = _redact(msg, key)
        return {"ok": False, "status": "error", "error": msg}

    # Parse JSON response
    try:
        if text.strip():
            got = json.loads(text)
        else:
            got = []
    except ValueError:
        return {"ok": False, "status": "error",
                "error": "asset_registry insert response JSON nahi hai"}
    if not isinstance(got, list):
        return {"ok": False, "status": "error",
                "error": "asset_registry insert response list nahi hai"}

    if got:
        return {"ok": True, "status": "inserted",
                "asset_id": row["asset_id"]}

    # Duplicate sha — verify old entry
    q = urllib.parse.urlencode(
        {"sha256": f"eq.{row['sha256']}", "select": "*"})
    get_headers = {k: v for k, v in headers.items()
                   if k != "Prefer"}
    try:
        s2, t2 = op("GET", f"{url}/rest/v1/asset_registry?{q}",
                     get_headers, None)
    except Exception as e:
        msg = _cap_text(f"opener GET exception: {e}")
        msg = _redact(msg, key)
        return {"ok": False, "status": "error", "error": msg}

    if not isinstance(s2, int):
        try:
            s2 = int(s2)
        except Exception:
            return {"ok": False, "status": "error",
                    "error": "duplicate GET status galat hai"}
    if isinstance(t2, bytes):
        t2 = t2.decode("utf-8", "replace")
    elif not isinstance(t2, str):
        t2 = str(t2)

    if s2 != 200:
        msg = _cap_text(
            f"asset_registry duplicate jaanch fail HTTP {s2}: {t2}")
        msg = _redact(msg, key)
        return {"ok": False, "status": "error", "error": msg}
    try:
        rows = json.loads(t2 or "[]")
    except ValueError:
        return {"ok": False, "status": "error",
                "error": "asset_registry duplicate response JSON nahi hai"}
    if not isinstance(rows, list):
        return {"ok": False, "status": "error",
                "error": "asset_registry duplicate response list nahi hai"}
    old = rows[0] if rows and isinstance(rows[0], dict) else {}
    if old.get("job_id") == row["job_id"] and \
            old.get("channel") == row["channel"]:
        return {"ok": True, "status": "existing",
                "asset_id": old.get("asset_id")}
    msg = _cap_text(
        f"exact asset repeat DB mein (pehle job "
        f"{old.get('job_id')}, channel "
        f"{old.get('channel')})")
    msg = _redact(msg, key)
    return {"ok": False, "status": "blocked", "error": msg}


def sync_state_remote(state, env=None, opener=None):
    """state.assetRegistry ki saari entry DB mein (idempotent).
    Nightly yahi bulata hai; table na ho toh errors mein saaf wajah,
    state wala registry phir bhi sach rehta hai — daava nahi badhta."""
    if not isinstance(state, dict):
        return {"ok": 0, "existing": 0, "errors": []}
    reg = state.get("assetRegistry")
    if not isinstance(reg, list) or not reg:
        return {"ok": 0, "existing": 0, "errors": []}
    out = {"ok": 0, "existing": 0, "errors": []}
    for e in reg:
        if not isinstance(e, dict):
            continue
        r = insert_remote(e, env=env, opener=opener)
        if r.get("ok") and r.get("status") == "inserted":
            out["ok"] += 1
        elif r.get("ok"):
            out["existing"] += 1
        else:
            err = r.get("error") or r.get("status") or "unknown"
            out["errors"].append(_cap_text(str(err)))
    return out
