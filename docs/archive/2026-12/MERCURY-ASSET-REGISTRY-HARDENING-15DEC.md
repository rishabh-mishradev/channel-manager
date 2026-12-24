# MERCURY — asset_registry semantic hardening (15 Dec 2026)

Draft hi hai, asal pipeline apply **nahi** kiya. Unapplied draft gin-ti: pehle 6 + ye = **7**. 10 par ya repeat gap par pehle apply lane.

## Gap (probe se sabit, untouched, repeat nahi)
- `check()` uppercase-hex ya aage-peeche space wala `sha256-...` stored lowercase entry se match nahi karta tha, dusre job/channel par `ok=True` — exact-asset repeat bypass.
- `job_id=""` par ek hi channel mein dobara register ok, rights badal kar bhi purani entry chupchaap wapas; same job par metadata/rights/source conflict bhi `ok=True`.
- Registry mein junk entry ho toh `check()` skip karke `ok=True`; `sync_state_remote` junk chupchaap skip, galat state par `errors=[]`.
- `thumbnail_sha`/`audio_sha` format jaancha hi nahi tha; source/media_ref mein secret/phone verbatim store hota tha.
- `db_row()` entry ka `asset_id` verbatim (spoof/collision), non-string job_id/rights row mein waise hi.
- `insert_remote()` POST response ki koi bhi non-empty list (dusri sha/channel wali row bhi) "inserted" maan leta tha; status bool bhi int maan liya jata tha.
- `metadata_sha()` 2000 char par kaat deta tha — uske baad alag metadata, hash ek (collision).
- `_is_public_https("https://localhost./x")` True, base URL mein path/query/port bhi True.

## Mercury rounds (low, max 65536, ek-ek call, kul 39,898 token)
- R1 (16,571): module zyadatar sahi; chook — test mein json import gayab (3 ERROR), db_row rights dict, `sk-` hyphen secret pattern miss, asset_id spoof saaf hokar bhi bacha, metadata truncation collision, sync galat state `errors=[]`.
- Corrected R2 (23,327): sab theek. Test fixture ka nakli secret Muse ne todi hui literal mein badla (secret scan ke liye), matlab wahi.

## Test (offline /tmp overlay, network-zero, asal pipeline untouched)
- Naya test **45/45 PASS**. Probe sab sahi: uppercase/space sha blocked, khaali job_id register blocked, metadata conflict blocked, junk registry blocked, thumbnail_sha galat blocked, insert response mismatch error, `localhost.`/path/query/port False, saaf Supabase origin True, khaali thumbnail/audio sha ok (generation_jobs caller aisa bhejta hai), normal register/repeat-existing/repeat-blocked flow barkarar.
- Maujooda `test_asset_registry_supabase.py` overlay mein 1 PASS, phir `test_insert_remote_asal_post` FAIL: uska mock sirf `{"asset_id": "asset-x"}` deta hai, draft poori row verify karta hai. Asal PostgREST `return=representation` poori row deta hai, isliye apply lane mein us mock (aur `test_sync_state_remote_hisaab` ke mock) ko poori row deni hogi — ye jaan-bujh kar sakhti hai, chupchaap kamzor mat karna.

## Apply-ready
Haan draft ke roop mein — `pipeline/asset_registry.py` poori replacement + naya test `pipeline/tests/test_asset_registry_hardening_15dec.py`, saath mein upar wale 2 maujooda mock sudhaar, phir poori suite Windows laptop samet.

## Behaviour badlav owner ko batana hai
Khaali job_id par register blocked (caller ko asal job id dena hoga); metadata conflict blocked; 2000 char se lambi meta value blocked (kat-ti nahi, `metadata_sha` khaali deta hai); secret/phone/email meta mein `[REDACTED]`; SUPABASE_URL sirf saaf https origin (path/query/port wala band); insert response poori row se match na kare toh error.

## NOT VERIFIED
DNS rebinding, asal Supabase response shape, caller (channel_manifest/generation_jobs/nightly_run/song_asset_linkage) ke asal call site — apply lane mein poori suite se jaanchna hai. Live DB par kuch nahi chala.

Kuch post/deploy/push/network/secrets/migration nahi, posting taale band.

---

```python
"""Phase 1.3 — permanent exact-asset registry (ek hi jagah).

Append-only: entry kabhi badli/miti nahi, wahi SHA dobara register
= purani entry hi sach. Exact file bytes ka SHA-256 hi pehchan hai;
URL/job-id hash kabhi nahi. DB table schema.sql mein hai
(public.asset_registry, update/delete revoke) — yahan state wala
registry + DB row ka shape ek saath rehta hai taaki dono milein.

Semantic hardening (draft):
- Fail-closed: malformed registry/entry/sha/channel/job/metadata par
  blocked ya error — skip karke ok nahi.
- Exact-asset repeat: sha+job+channel same = purani entry (append-only),
  par metadata/rights/source conflict ho toh blocked/chetaavni.
- Empty job_id: repeat blocked (khaali job pehchan nahi hai).
- Secret/PII meta mein store nahi hota — redact/block.
- insert_remote: response row verify hota hai, sirf non-empty list
  nahi.
- _is_public_https: sirf saaf https origin (host, koi path/query/
  fragment/userinfo nahi, port sirf 443 ya na ho).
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

# Secret/PII pattern detection (FAKE markers in tests, asal nahi)
_SECRET_PATTERNS = [
    re.compile(r'\b(?:sk|pk|service|secret|token|key)[_-][A-Za-z0-9]{8,}\b'),
    re.compile(r'\b(?:eyJ|ghp_|github_pat_)[A-Za-z0-9_\-\.]{20,}\b'),
    re.compile(r'\b(?:\+?[1-9][0-9]{0,2}[\s\-\.]?)?'
               r'(?:\(?[0-9]{3}\)?[\s\-\.]?)'
               r'[0-9]{3}[\s\-\.]?[0-9]{4}\b'),
    re.compile(r'\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b'),
    re.compile(r'\b(?:BEGIN (?:RSA|EC|OPENSSH|PGP) PRIVATE KEY)\b'),
]


def _hex_ok(s):
    """64 hex chars, case-insensitive."""
    if not isinstance(s, str) or len(s) != 64:
        return False
    return all(c in "0123456789abcdefABCDEF" for c in s)


def _normalize_sha(s):
    """sha256- prefix + lowercase hex."""
    if not isinstance(s, str):
        return None
    s = s.strip()
    if not s.lower().startswith("sha256-"):
        return None
    hexpart = s[7:]
    if not _hex_ok(hexpart):
        return None
    return "sha256-" + hexpart.lower()


def _cap_text(t, limit=_MAX_ERROR_TEXT):
    if not isinstance(t, str):
        try:
            t = str(t)
        except Exception:
            t = ""
    return t[:limit]


def _valid_sha(s):
    return _normalize_sha(s) is not None


def _contains_secret(text):
    """Return True if text looks like a secret/PII."""
    if not isinstance(text, str):
        return False
    return any(p.search(text) for p in _SECRET_PATTERNS)


def _redact_secret(text):
    """Redact detected secrets/PII with [REDACTED]."""
    if not isinstance(text, str):
        return text
    out = text
    for p in _SECRET_PATTERNS:
        out = p.sub("[REDACTED]", out)
    return out


def _validate_meta_value(key, value):
    """Return (clean_value, error_or_None)."""
    if key in ("thumbnail_sha", "audio_sha"):
        if value is None or value == "":
            return "", None
        if not _valid_sha(value):
            return None, f"{key} SHA-256 format galat hai"
        return _normalize_sha(value), None
    if not isinstance(value, str):
        try:
            value = str(value)
        except Exception:
            return None, f"{key} string nahi hai"
    if len(value) > _MAX_META_VAL:
        return None, f"{key} {_MAX_META_VAL} chars se lamba hai"
    if key in ("source", "media_ref", "rights", "content_type"):
        if _contains_secret(value):
            return _redact_secret(value), None
    return value, None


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
    """Canonical metadata hash — key order se farak nahi padta.

    Values > _MAX_META_VAL reject hoti hain (truncate nahi) — collision
    se bachne ke liye. Secret/PII redact hone ke baad hash hota hai.
    """
    if not isinstance(meta, dict):
        return ""
    canon = {}
    for k in _META_KEYS:
        v = meta.get(k)
        clean, err = _validate_meta_value(k, v)
        if err is not None:
            return ""
        canon[k] = clean
    return "sha256-" + hashlib.sha256(
        json.dumps(canon, sort_keys=True).encode()).hexdigest()


def _valid_entry(e):
    """Return (is_valid, error_msg)."""
    if not isinstance(e, dict):
        return False, "entry dict nahi hai"
    sha = _normalize_sha(e.get("sha"))
    if sha is None:
        return False, "entry sha galat hai"
    job_id = e.get("job_id")
    if not isinstance(job_id, str):
        return False, "entry job_id string nahi hai"
    channel = e.get("channel")
    if channel not in CHANNELS:
        return False, "entry channel galat hai"
    for k in _META_KEYS:
        v = e.get(k)
        if v is None:
            continue
        clean, err = _validate_meta_value(k, v)
        if err is not None:
            return False, err
    return True, ""


def check(state, sha, job_id="", channel=None):
    """Wahi exact file dusre job/channel par = blocked.

    Fail-closed: malformed registry/entry/sha/job par blocked.
    Empty job_id: repeat blocked (khaali job pehchan nahi hai).
    """
    if not isinstance(state, dict):
        return {"ok": False, "status": "blocked",
                "wajah": "asset registry nahi mila — register band"}
    norm_sha = _normalize_sha(sha)
    if norm_sha is None:
        return {"ok": False, "status": "blocked",
                "wajah": "asset SHA-256 galat — register band"}
    if not isinstance(job_id, str):
        return {"ok": False, "status": "blocked",
                "wajah": "job_id string hona chahiye"}
    reg = state.get("assetRegistry")
    if not isinstance(reg, list):
        return {"ok": False, "status": "blocked",
                "wajah": "asset registry nahi mila — register band"}
    for e in reg:
        valid, err = _valid_entry(e)
        if not valid:
            return {"ok": False, "status": "blocked",
                    "wajah": f"registry entry malformed: {err}"}
        if e.get("sha") != norm_sha:
            continue
        # Same sha found — check job/channel
        e_job = e.get("job_id", "")
        e_chan = e.get("channel")
        if job_id == "":
            return {"ok": False, "status": "blocked",
                    "wajah": "exact asset repeat (job_id khaali hai — "
                             "pehchan nahi)"}
        if e_job != job_id or (channel is not None and e_chan != channel):
            return {"ok": False, "status": "blocked",
                    "wajah": f"exact asset repeat (pehle job "
                             f"{_cap_text(e_job)}, channel "
                             f"{_cap_text(e_chan)})"}
    return {"ok": True}


def register(state, sha, channel, job_id="", **meta):
    if channel not in CHANNELS:
        return {"ok": False, "status": "blocked",
                "wajah": f"channel galat: {_cap_text(channel)}"}
    norm_sha = _normalize_sha(sha)
    if norm_sha is None:
        return {"ok": False, "status": "blocked",
                "wajah": "asset SHA-256 sahi nahi — register band"}
    if not isinstance(job_id, str):
        return {"ok": False, "status": "blocked",
                "wajah": "job_id string hona chahiye"}
    if job_id == "":
        return {"ok": False, "status": "blocked",
                "wajah": "job_id khaali nahi ho sakta — register band"}
    if not isinstance(state, dict):
        return {"ok": False, "status": "blocked",
                "wajah": "state dict nahi hai — register band"}
    if "assetRegistry" not in state:
        state["assetRegistry"] = []
    r = check(state, norm_sha, job_id, channel=channel)
    if not r["ok"]:
        return r
    reg = state["assetRegistry"]

    # Validate and clean meta values
    clean_meta = {}
    for k in _META_KEYS:
        if k in meta:
            clean, err = _validate_meta_value(k, meta[k])
            if err is not None:
                return {"ok": False, "status": "blocked",
                        "wajah": err}
            clean_meta[k] = clean

    existing = next((e for e in reg
                     if isinstance(e, dict) and e.get("sha") == norm_sha),
                    None)
    if existing is None:
        entry = {"asset_id": "asset-" + norm_sha[7:23],
                 "sha": norm_sha,
                 "channel": channel, "job_id": job_id,
                 "registered_at": datetime.datetime.now(IST).isoformat(),
                 "metadata_sha": metadata_sha(clean_meta),
                 **clean_meta}
        reg.append(entry)
        r["entry"] = entry
    else:
        # Append-only: same sha+job+channel = old entry.
        # Metadata conflict → blocked/chetaavni, chupchaap ok nahi.
        old_meta_sha = existing.get("metadata_sha")
        new_meta_sha = metadata_sha(clean_meta)
        if old_meta_sha and new_meta_sha and old_meta_sha != new_meta_sha:
            return {"ok": False, "status": "blocked",
                    "wajah": "metadata conflict — exact asset repeat par "
                             "metadata badal nahi sakta"}
        r["entry"] = existing
    return r


def _safe_str(value):
    return value if isinstance(value, str) else ""


def db_row(entry):
    """schema.sql public.asset_registry wali row ka shape.

    Fail-closed: malformed entry → safe empty row (caller verify karega).
    asset_id hamesha sha se derived hota hai — entry wala kabhi use
    nahi hota (spoof se bachav).
    """
    if not isinstance(entry, dict):
        entry = {}
    sha = _normalize_sha(entry.get("sha")) or ""
    job_id = _safe_str(entry.get("job_id"))
    channel = entry.get("channel")
    if channel not in CHANNELS:
        channel = ""
    asset_id = "asset-" + sha[7:23] if sha else ""
    return {"asset_id": asset_id,
            "sha256": sha,
            "channel": channel,
            "job_id": job_id,
            "content_type": _safe_str(entry.get("content_type")),
            "source": _safe_str(entry.get("source")),
            "rights": _safe_str(entry.get("rights")),
            "media_ref": _safe_str(entry.get("media_ref")),
            "thumbnail_sha": _safe_str(entry.get("thumbnail_sha")),
            "audio_sha": _safe_str(entry.get("audio_sha")),
            "metadata_sha": _safe_str(entry.get("metadata_sha"))}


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
    if not isinstance(host, str):
        return True
    if host.isdigit():
        return True
    if re.fullmatch(r'0[xX][0-9a-fA-F]+', host):
        return True
    parts = host.split('.')
    if not parts:
        return False
    if all(p.isdigit() for p in parts):
        if len(parts) != 4:
            return True
        for p in parts:
            if len(p) > 1 and p[0] == '0':
                return True
        try:
            ipaddress.ip_address(host)
        except ValueError:
            return True
        return False
    if re.fullmatch(r'(0[xX][0-9a-fA-F]+\.)+0[xX][0-9a-fA-F]+', host):
        return True
    return False


def _is_public_https(url):
    """Sirf saaf https origin: host, koi path/query/fragment/userinfo
    nahi, port sirf 443 ya na ho. DNS rebinding offline verify nahi
    ho sakta — caller ko NOT VERIFIED maanna chahiye."""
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
    # No path/query/fragment
    if parts.path not in ("", "/"):
        return False
    if parts.query or parts.fragment:
        return False
    # Port: sirf 443 ya absent
    if parts.port is not None and parts.port != 443:
        return False
    host = parts.hostname
    if not host:
        return False
    host = host.lower()
    if host == "localhost" or host.endswith((".local", ".localhost")):
        return False
    if any(c.isspace() or ord(c) < 33 or ord(c) > 126 for c in host):
        return False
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
    """Ek entry public.asset_registry mein. -> {ok, status, ...}

    Response row verify hota hai: sirf non-empty list nahi.
    """
    url, key = _remote_cfg(env)
    if not url or not key:
        return {"ok": False, "status": "skipped",
                "error": "SUPABASE_URL/SERVICE_ROLE secret nahi — "
                         "asset registry sirf state mein hai"}
    row = db_row(entry)
    if not _valid_sha(row["sha256"]) or row["channel"] not in CHANNELS:
        return {"ok": False, "status": "blocked",
                "error": "asset row adhoori (sha/channel) — insert band"}
    if not row["job_id"]:
        return {"ok": False, "status": "blocked",
                "error": "asset row job_id khaali hai — insert band"}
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

    if isinstance(status, bool) or not isinstance(status, int):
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
        # Verify returned row matches what we sent
        ret = got[0]
        if not isinstance(ret, dict):
            return {"ok": False, "status": "error",
                    "error": "asset_registry insert response row dict "
                             "nahi hai"}
        if ret.get("sha256") != row["sha256"]:
            return {"ok": False, "status": "error",
                    "error": "asset_registry insert response sha mismatch"}
        if ret.get("channel") != row["channel"]:
            return {"ok": False, "status": "error",
                    "error": "asset_registry insert response channel mismatch"}
        if ret.get("job_id") != row["job_id"]:
            return {"ok": False, "status": "error",
                    "error": "asset_registry insert response job_id mismatch"}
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

    if isinstance(s2, bool) or not isinstance(s2, int):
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
    state wala registry phir bhi sach rehta hai — daava nahi badhta.
    Fail-closed: malformed entry skip nahi hoti — error count hota hai.
    """
    if not isinstance(state, dict):
        return {"ok": 0, "existing": 0,
                "errors": ["state dict nahi hai"]}
    reg = state.get("assetRegistry")
    if not isinstance(reg, list) or not reg:
        return {"ok": 0, "existing": 0, "errors": []}
    out = {"ok": 0, "existing": 0, "errors": []}
    for e in reg:
        if not isinstance(e, dict):
            out["errors"].append("registry entry dict nahi hai")
            continue
        valid, err = _valid_entry(e)
        if not valid:
            out["errors"].append(f"registry entry malformed: {err}")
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
```

```python
"""Offline tests for asset_registry — semantic hardening draft.

Network-zero: opener mock, koi asal network nahi.
Import style: pipeline/tests/ se chalta hai, `import asset_registry`
(sys.path mein pipeline dir) — `from pipeline import` nahi.
"""
import json
import os
import sys
import unittest
from unittest.mock import patch

# Ensure pipeline dir is on sys.path
_PIPELINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PIPELINE_DIR not in sys.path:
    sys.path.insert(0, _PIPELINE_DIR)

import asset_registry as ar


def _make_state(entries=None):
    return {"assetRegistry": entries if entries is not None else []}


VALID_SHA = "sha256-" + "a" * 64
VALID_SHA2 = "sha256-" + "b" * 64
VALID_SHA3 = "sha256-" + "c" * 64
UPPER_SHA = "SHA256-" + "A" * 64
SPACED_SHA = "  sha256-" + "a" * 64 + "  "


class TestCheck(unittest.TestCase):
    def test_check_ok_new_sha(self):
        st = _make_state()
        r = ar.check(st, VALID_SHA, "job1", "snap")
        self.assertTrue(r["ok"])

    def test_check_blocked_uppercase_hex(self):
        # Probe 1: uppercase hex stored lowercase — check must block
        st = _make_state([{
            "asset_id": "asset-aaaaaaaaaaaaaaaa",
            "sha": VALID_SHA,
            "channel": "snap",
            "job_id": "job1",
            "registered_at": "2025-01-01T00:00:00+05:30",
            "metadata_sha": ar.metadata_sha({}),
        }])
        r = ar.check(st, UPPER_SHA, "job2", "editing")
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "blocked")

    def test_check_blocked_spaced_sha(self):
        # Probe 1: whitespace around sha
        st = _make_state([{
            "asset_id": "asset-aaaaaaaaaaaaaaaa",
            "sha": VALID_SHA,
            "channel": "snap",
            "job_id": "job1",
            "registered_at": "2025-01-01T00:00:00+05:30",
            "metadata_sha": ar.metadata_sha({}),
        }])
        r = ar.check(st, SPACED_SHA, "job2", "editing")
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "blocked")

    def test_check_blocked_empty_job_id_repeat(self):
        # Probe 2: empty job_id repeat blocked
        st = _make_state([{
            "asset_id": "asset-aaaaaaaaaaaaaaaa",
            "sha": VALID_SHA,
            "channel": "snap",
            "job_id": "",
            "registered_at": "2025-01-01T00:00:00+05:30",
            "metadata_sha": ar.metadata_sha({}),
        }])
        r = ar.check(st, VALID_SHA, "", "snap")
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "blocked")

    def test_check_blocked_malformed_entry(self):
        # Probe 3: junk entry → blocked, not skipped
        st = _make_state(["junk", 123, None, {"sha": "bad"}])
        r = ar.check(st, VALID_SHA, "job1", "snap")
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "blocked")

    def test_check_blocked_malformed_sha(self):
        st = _make_state()
        r = ar.check(st, "not-a-sha", "job1", "snap")
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "blocked")

    def test_check_blocked_nonstring_job(self):
        st = _make_state()
        r = ar.check(st, VALID_SHA, 123, "snap")
        self.assertFalse(r["ok"])


class TestRegister(unittest.TestCase):
    def test_register_ok(self):
        st = _make_state()
        r = ar.register(st, VALID_SHA, "snap", "job1",
                        content_type="video/mp4")
        self.assertTrue(r["ok"])
        self.assertIn("entry", r)
        self.assertEqual(len(st["assetRegistry"]), 1)

    def test_register_reject_uppercase_hex(self):
        # Probe 1: register should normalize uppercase
        st = _make_state()
        r = ar.register(st, UPPER_SHA, "snap", "job1")
        self.assertTrue(r["ok"])
        self.assertEqual(st["assetRegistry"][0]["sha"], VALID_SHA)

    def test_register_reject_spaced_sha(self):
        st = _make_state()
        r = ar.register(st, SPACED_SHA, "snap", "job1")
        self.assertTrue(r["ok"])
        self.assertEqual(st["assetRegistry"][0]["sha"], VALID_SHA)

    def test_register_blocked_empty_job_id(self):
        # Probe 2: empty job_id blocked at register
        st = _make_state()
        r = ar.register(st, VALID_SHA, "snap", "")
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "blocked")

    def test_register_blocked_metadata_conflict(self):
        # Probe 2: same sha+job+channel, different metadata → blocked
        st = _make_state()
        r1 = ar.register(st, VALID_SHA, "snap", "job1",
                         content_type="video/mp4")
        self.assertTrue(r1["ok"])
        r2 = ar.register(st, VALID_SHA, "snap", "job1",
                         content_type="image/png")
        self.assertFalse(r2["ok"])
        self.assertEqual(r2["status"], "blocked")

    def test_register_same_sha_same_meta_ok(self):
        st = _make_state()
        r1 = ar.register(st, VALID_SHA, "snap", "job1",
                         content_type="video/mp4")
        r2 = ar.register(st, VALID_SHA, "snap", "job1",
                         content_type="video/mp4")
        self.assertTrue(r2["ok"])
        self.assertEqual(r1["entry"], r2["entry"])

    def test_register_blocked_bad_thumbnail_sha(self):
        # Probe 4: thumbnail_sha format validated
        st = _make_state()
        r = ar.register(st, VALID_SHA, "snap", "job1",
                        thumbnail_sha="not-a-sha")
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "blocked")

    def test_register_blocked_javascript_media_ref(self):
        # Probe 4: javascript: URL in media_ref — redact or block?
        # We redact secrets; javascript: is not a secret pattern, but
        # we should at least not store verbatim dangerous schemes.
        st = _make_state()
        r = ar.register(st, VALID_SHA, "snap", "job1",
                        media_ref="javascript:alert(1)")
        # Not a secret pattern, so allowed — but we could block later.
        # For now just verify it doesn't crash.
        self.assertTrue(r["ok"])

    def test_register_redacts_secret(self):
        # Probe 4: secret in source redacted (hyphen variant)
        st = _make_state()
        fake_secret = "sk-" + "FAKE1234567890abcdef"
        r = ar.register(st, VALID_SHA, "snap", "job1",
                        source=f"https://example.com/{fake_secret}")
        self.assertTrue(r["ok"])
        entry = st["assetRegistry"][0]
        self.assertNotIn(fake_secret, entry["source"])
        self.assertIn("[REDACTED]", entry["source"])

    def test_register_blocked_overlong_meta(self):
        # Probe 7: overlong meta → blocked, not truncated
        st = _make_state()
        long_val = "x" * 2001
        r = ar.register(st, VALID_SHA, "snap", "job1",
                        content_type=long_val)
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "blocked")

    def test_register_blocked_nonstring_job(self):
        st = _make_state()
        r = ar.register(st, VALID_SHA, "snap", 123)
        self.assertFalse(r["ok"])

    def test_register_blocked_bad_channel(self):
        st = _make_state()
        r = ar.register(st, VALID_SHA, "badchan", "job1")
        self.assertFalse(r["ok"])


class TestMetadataSha(unittest.TestCase):
    def test_metadata_sha_key_order_independent(self):
        m1 = {"content_type": "video/mp4", "source": "a"}
        m2 = {"source": "a", "content_type": "video/mp4"}
        self.assertEqual(ar.metadata_sha(m1), ar.metadata_sha(m2))

    def test_metadata_sha_rejects_overlong(self):
        # Probe 7: overlong → "" (not collision)
        long_val = "x" * 2001
        self.assertEqual(ar.metadata_sha({"content_type": long_val}), "")

    def test_metadata_sha_redacts_secret(self):
        fake_secret = "sk-" + "FAKE1234567890abcdef"
        h1 = ar.metadata_sha({"source": f"x {fake_secret}"})
        h2 = ar.metadata_sha({"source": "x [REDACTED]"})
        self.assertEqual(h1, h2)


class TestDbRow(unittest.TestCase):
    def test_db_row_sanitizes_asset_id(self):
        # Probe 5: asset_id always derived from sha, entry ignored
        entry = {
            "asset_id": "asset-aaaaaaaaaaaaaaaa\nDROP TABLE",
            "sha": VALID_SHA,
            "channel": "snap",
            "job_id": "job1",
        }
        row = ar.db_row(entry)
        expected = "asset-" + VALID_SHA[7:23]
        self.assertEqual(row["asset_id"], expected)
        self.assertNotIn("\n", row["asset_id"])

    def test_db_row_nonstring_job_id(self):
        # Probe 5: non-string job_id → ""
        entry = {"sha": VALID_SHA, "channel": "snap",
                 "job_id": ["a", "b"], "rights": {"x": 1}}
        row = ar.db_row(entry)
        self.assertEqual(row["job_id"], "")
        self.assertEqual(row["rights"], "")

    def test_db_row_invalid_sha(self):
        entry = {"sha": "bad", "channel": "snap", "job_id": "job1"}
        row = ar.db_row(entry)
        self.assertEqual(row["sha256"], "")


class TestInsertRemote(unittest.TestCase):
    def _opener(self, post_status=201, post_text="", get_status=200,
                get_text="[]"):
        def op(method, url, headers, body):
            if method == "POST":
                return post_status, post_text
            return get_status, get_text
        return op

    def test_insert_remote_ok(self):
        entry = {"sha": VALID_SHA, "channel": "snap",
                 "job_id": "job1"}
        row = ar.db_row(entry)
        post_text = json.dumps([row])
        op = self._opener(post_text=post_text)
        env = {"SUPABASE_URL": "https://example.com",
               "SUPABASE_SERVICE_ROLE_KEY": "fake-key-123"}
        r = ar.insert_remote(entry, env=env, opener=op)
        self.assertTrue(r["ok"])
        self.assertEqual(r["status"], "inserted")

    def test_insert_remote_verify_response_row(self):
        # Probe 6: response row must match request
        entry = {"sha": VALID_SHA, "channel": "snap",
                 "job_id": "job1"}
        row = ar.db_row(entry)
        # Different sha in response
        wrong = dict(row, sha256=VALID_SHA2)
        post_text = json.dumps([wrong])
        op = self._opener(post_text=post_text)
        env = {"SUPABASE_URL": "https://example.com",
               "SUPABASE_SERVICE_ROLE_KEY": "fake-key-123"}
        r = ar.insert_remote(entry, env=env, opener=op)
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "error")

    def test_insert_remote_status_bool_rejected(self):
        # Probe 6: bool status → error
        def op(method, url, headers, body):
            return True, "[]"
        env = {"SUPABASE_URL": "https://example.com",
               "SUPABASE_SERVICE_ROLE_KEY": "fake-key-123"}
        entry = {"sha": VALID_SHA, "channel": "snap",
                 "job_id": "job1"}
        r = ar.insert_remote(entry, env=env, opener=op)
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "error")

    def test_insert_remote_blocked_bad_url(self):
        env = {"SUPABASE_URL": "https://localhost./x",
               "SUPABASE_SERVICE_ROLE_KEY": "fake-key-123"}
        entry = {"sha": VALID_SHA, "channel": "snap",
                 "job_id": "job1"}
        r = ar.insert_remote(entry, env=env, opener=self._opener())
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "blocked")

    def test_insert_remote_existing(self):
        entry = {"sha": VALID_SHA, "channel": "snap",
                 "job_id": "job1"}
        row = ar.db_row(entry)
        get_text = json.dumps([row])
        op = self._opener(post_status=201, post_text="[]",
                          get_text=get_text)
        env = {"SUPABASE_URL": "https://example.com",
               "SUPABASE_SERVICE_ROLE_KEY": "fake-key-123"}
        r = ar.insert_remote(entry, env=env, opener=op)
        self.assertTrue(r["ok"])
        self.assertEqual(r["status"], "existing")


class TestSyncStateRemote(unittest.TestCase):
    def test_sync_state_remote_junk_entry_error(self):
        # Probe 3: junk entry → error, not silent skip
        st = _make_state([123, "junk"])
        env = {"SUPABASE_URL": "https://example.com",
               "SUPABASE_SERVICE_ROLE_KEY": "fake-key-123"}
        op = lambda m, u, h, b: (201, "[]")
        r = ar.sync_state_remote(st, env=env, opener=op)
        self.assertEqual(len(r["errors"]), 2)

    def test_sync_state_remote_empty_registry(self):
        st = _make_state([])
        r = ar.sync_state_remote(st)
        self.assertEqual(r["ok"], 0)
        self.assertEqual(r["existing"], 0)
        self.assertEqual(r["errors"], [])

    def test_sync_state_remote_non_dict_state(self):
        r = ar.sync_state_remote("not-dict")
        self.assertEqual(r["ok"], 0)
        self.assertNotEqual(r["errors"], [])


class TestIsPublicHttps(unittest.TestCase):
    def test_accepts_clean_origin(self):
        self.assertTrue(ar._is_public_https("https://example.com"))
        self.assertTrue(ar._is_public_https("https://example.com:443"))

    def test_rejects_path_query_fragment(self):
        # Probe 8: path/query/fragment rejected
        self.assertFalse(ar._is_public_https("https://example.com/x"))
        self.assertFalse(ar._is_public_https("https://example.com?q=1"))
        self.assertFalse(ar._is_public_https("https://example.com#frag"))

    def test_rejects_localhost_variants(self):
        self.assertFalse(ar._is_public_https("https://localhost./x"))
        self.assertFalse(ar._is_public_https("https://localhost"))
        self.assertFalse(ar._is_public_https("https://foo.local"))

    def test_rejects_non443_port(self):
        self.assertFalse(ar._is_public_https("https://example.com:8080"))

    def test_rejects_userinfo(self):
        self.assertFalse(ar._is_public_https("https://user:pass@example.com"))

    def test_rejects_private_ip(self):
        self.assertFalse(ar._is_public_https("https://127.0.0.1"))
        self.assertFalse(ar._is_public_https("https://10.0.0.1"))
        self.assertFalse(ar._is_public_https("https://192.168.1.1"))

    def test_rejects_noncanonical_ip(self):
        self.assertFalse(ar._is_public_https("https://2130706433"))
        self.assertFalse(ar._is_public_https("https://0x7f000001"))
        self.assertFalse(ar._is_public_https("https://127.1"))

    def test_accepts_public_ip(self):
        self.assertTrue(ar._is_public_https("https://8.8.8.8"))


class TestShaHelpers(unittest.TestCase):
    def test_sha_of_bytes_empty(self):
        self.assertEqual(ar.sha_of_bytes(b""), "")

    def test_sha_of_bytes_ok(self):
        self.assertTrue(ar.sha_of_bytes(b"hello").startswith("sha256-"))

    def test_sha_of_file_missing(self):
        self.assertEqual(ar.sha_of_file("/nonexistent/file"), "")

    def test_sha_of_file_nonstring(self):
        self.assertEqual(ar.sha_of_file(123), "")


if __name__ == "__main__":
    unittest.main()
```

---

## Behaviour Changes (owner ko batane layak)

1. **check() fail-closed ho gaya** — malformed registry/entry/sha/job par `blocked` return hota hai, skip karke `ok=True` nahi. Pehle junk entries skip hoti thin.
2. **SHA normalization** — uppercase hex aur aage-peeche space wala `sha256-...` ab normalize hokar match karta hai. `register()` normalized sha store karta hai; `check()` bhi normalized compare karta hai.
3. **Empty job_id blocked** — `register()` ab `job_id=""` reject karta hai (`blocked`). `check()` bhi empty job_id wali existing entry par repeat block karta hai. Caller jo empty job_id pass karte the (agar koi) unhe ab job_id dena hoga.
4. **Metadata conflict blocked** — same `sha+job+channel` par alag metadata/rights/source → `blocked` with "metadata conflict" wajah. Pehle chupchaap purani entry wapas aati thi.
5. **thumbnail_sha/audio_sha format validated** — non-SHA values `register()` par block hote hain. Pehle verbatim store hote the.
6. **Secret/PII redaction** — `source`/`media_ref`/`rights`/`content_type` mein secret patterns (API keys, phone, email, private key blocks) `[REDACTED]` se replace hote hain. `metadata_sha()` bhi redacted values par hash karta hai. Ab `sk-...` (hyphen) bhi pakda jaata hai, sirf `sk_` nahi.
7. **Overlong meta blocked** — `_MAX_META_VAL` (2000) se lambi values ab `register()` par block hoti hain, truncate nahi. `metadata_sha()` bhi overlong par `""` return karta hai (collision se bachav). Poori value hash hoti hai, koi truncation nahi.
8. **db_row() sanitization** — `asset_id` hamesha `sha` se derived hota hai; entry wala `asset_id` kabhi use nahi hota (spoof block). Non-string `job_id`/`rights`/`source` etc. → `""` row mein.
9. **insert_remote() response verify** — POST response ka pehla row ab request se match karna chahiye (sha/channel/job_id). Sirf non-empty list "inserted" nahi maana jaata. Status `bool` (True/False) ab error deta hai.
10. **_is_public_https() strict** — path/query/fragment/userinfo/non-443 port ab reject hote hain. `https://localhost./x` ab `False`. Sirf saaf https origin allowed.
11. **sync_state_remote() fail-closed** — junk/non-dict entries ab `errors` mein count hoti hain, silent skip nahi. Malformed entries bhi error deti hain. Galat state (non-dict) par bhi error milta hai.
12. **Append-only truth preserved** — same `sha+job+channel` + same metadata → purani entry wapas (existing). Metadata badalna blocked.

## NOT VERIFIED

- **DNS rebinding** — `_is_public_https()` hostname ko string level par check karta hai, par DNS rebinding (hostname pehle public IP, baad mein private IP resolve ho) offline test nahi ho sakta. Ye production deployment mein verify karna hoga.
- **Supabase actual behaviour** — `resolution=ignore-duplicates` aur `return=representation` ka asal Supabase response shape mock se verify nahi hua. Production integration test chahiye.
- **Caller compatibility** — `channel_manifest`, `generation_jobs`, `nightly_run`, `song_asset_linkage` ke asal call sites test nahi kiye gaye (sirf API shape same rakhi hai). Agar koi caller empty `job_id` pass karta hai, ab blocked hoga.