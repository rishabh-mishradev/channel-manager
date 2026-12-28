"""Phase 1.3 — permanent exact-asset registry (ek hi jagah).

Append-only: entry kabhi badli/miti nahi, wahi SHA dobara register
= purani entry hi sach. Exact file bytes ka SHA-256 hi pehchan hai;
URL/job-id hash kabhi nahi. DB table schema.sql mein hai
(public.asset_registry, update/delete revoke) — yahan state wala
registry + DB row ka shape ek saath rehta hai taaki dono milein.

Semantic hardening (15 Dec 2026 apply):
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


def _normalize_meta_sha(value):
    """thumbnail/audio sha ke asal do shape: "sha256-<hex>" (linkage)
    aur bare "<hex>" (song_audio_quality/song_video audio_sha256).
    Dono normalize hokar "sha256-<lower hex>"; junk -> None."""
    if not isinstance(value, str):
        return None
    v = value.strip()
    if _hex_ok(v):
        return "sha256-" + v.lower()
    return _normalize_sha(v)


def _validate_meta_value(key, value):
    """Return (clean_value, error_or_None)."""
    if value is None:
        return "", None
    if key in ("thumbnail_sha", "audio_sha"):
        if value == "":
            return "", None
        norm = _normalize_meta_sha(value)
        if norm is None:
            return None, f"{key} SHA-256 format galat hai"
        return norm, None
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
        if not isinstance(v, str):
            return False, f"{k} string nahi hai"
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
    if channel is not None and channel not in CHANNELS:
        return {"ok": False, "status": "blocked",
                "wajah": f"channel galat: {_cap_text(channel)}"}
    reg = state.get("assetRegistry")
    if not isinstance(reg, list):
        return {"ok": False, "status": "blocked",
                "wajah": "asset registry nahi mila — register band"}
    # Guarantee-B item 5: ek malformed entry har gaana/package
    # hamesha ke liye band kar deti thi, recovery ka raasta hi
    # nahi tha. Ab malformed entry noveltyQuarantine mein wajah
    # samet alag hogi (delete nahi) aur baaki jaanch chalegi —
    # par candidate ke exact sha wali ya candidate ki apni job
    # wali malformed entry quarantine nahi hogi: woh repeat
    # chhupa sakti hai, wahan fail-closed block barkarar hai.
    _bad = []
    for e in reg:
        valid, err = _valid_entry(e)
        if not valid:
            if isinstance(e, dict) and (
                    _normalize_sha(e.get("sha")) == norm_sha
                    or (job_id.strip()
                        and e.get("job_id") == job_id)):
                return {"ok": False, "status": "blocked",
                        "wajah": f"registry entry malformed: {err}"}
            _bad.append((e, err))
            continue
        if _normalize_sha(e.get("sha")) != norm_sha:
            continue
        # Same sha found — check job/channel
        e_job = e.get("job_id", "")
        e_chan = e.get("channel")
        if not job_id.strip():
            return {"ok": False, "status": "blocked",
                    "wajah": "exact asset repeat (job_id khaali hai — "
                             "pehchan nahi)"}
        if e_job != job_id or (channel is not None and e_chan != channel):
            return {"ok": False, "status": "blocked",
                    "wajah": f"exact asset repeat (pehle job "
                             f"{_cap_text(e_job)}, channel "
                             f"{_cap_text(e_chan)})"}
    if _bad:
        quar = state.get("noveltyQuarantine")
        if quar is None:
            quar = []
        if not isinstance(quar, list) \
                or len(quar) + len(_bad) > 200:
            return {"ok": False, "status": "blocked",
                    "wajah": "quarantine bhara hai — "
                             "owner_clear_quarantine chalao, "
                             "asset jaanch band"}
        _bad_ids = {id(e) for e, _err in _bad}
        state["assetRegistry"] = [e for e in reg
                                  if id(e) not in _bad_ids]
        quar.extend({"entry": e,
                     "wajah": f"asset registry entry malformed: {err}"}
                    for e, err in _bad)
        state["noveltyQuarantine"] = quar
        return {"ok": True, "quarantined": len(_bad)}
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
    if not job_id.strip():
        return {"ok": False, "status": "blocked",
                "wajah": "job_id khaali nahi ho sakta — register band"}
    if not isinstance(state, dict):
        return {"ok": False, "status": "blocked",
                "wajah": "state dict nahi hai — register band"}

    # Validate and clean meta values (state mutation se PEHLE)
    clean_meta = {}
    for k in _META_KEYS:
        if k in meta:
            clean, err = _validate_meta_value(k, meta[k])
            if err is not None:
                return {"ok": False, "status": "blocked",
                        "wajah": err}
            clean_meta[k] = clean

    if "assetRegistry" not in state:
        state["assetRegistry"] = []
    r = check(state, norm_sha, job_id, channel=channel)
    if not r["ok"]:
        return r
    reg = state["assetRegistry"]

    existing = next((e for e in reg
                     if isinstance(e, dict)
                     and _normalize_sha(e.get("sha")) == norm_sha),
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
        # Metadata conflict → blocked, chupchaap ok nahi. Conflict sirf
        # supplied key par: jo key is call mein di hi nahi, woh purani
        # entry se takraati nahi (asal idempotent re-register bina
        # meta ke bhi ok — phase13). Purani value khaali ho toh nayi
        # supplied value additive hai, purani entry hi sach rehti hai.
        for k, new_val in clean_meta.items():
            if k == "media_ref":
                # media_ref locator hai, pehchan nahi: wahi asset pehle
                # media_url se, phir song package ref se register hota
                # hai (generation_jobs -> song_asset_linkage, batch18
                # test_song_two_mp4 saboot). Alag ref conflict nahi;
                # purani entry hi sach rehti hai. Rights/source/
                # content_type/thumbnail/audio sha par conflict barkarar.
                continue
            old_raw = existing.get(k)
            if not isinstance(old_raw, str) or not old_raw:
                continue
            old_val, _err = _validate_meta_value(k, old_raw)
            if old_val is not None and old_val != new_val:
                return {"ok": False, "status": "blocked",
                        "wajah": "metadata conflict — exact asset repeat "
                                 f"par {k} badal nahi sakta"}
        if (clean_meta
                and not any(k in existing for k in _META_KEYS)
                and existing.get("metadata_sha")
                and metadata_sha(clean_meta)
                != existing.get("metadata_sha")):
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
    # Purani entry mein secret/phone verbatim ho toh DB tak na jaye;
    # thumbnail/audio bare-hex shape normalize, junk khaali.
    return {"asset_id": asset_id,
            "sha256": sha,
            "channel": channel,
            "job_id": job_id,
            "content_type": _redact_secret(
                _safe_str(entry.get("content_type"))),
            "source": _redact_secret(_safe_str(entry.get("source"))),
            "rights": _redact_secret(_safe_str(entry.get("rights"))),
            "media_ref": _redact_secret(
                _safe_str(entry.get("media_ref"))),
            "thumbnail_sha": _normalize_meta_sha(
                entry.get("thumbnail_sha")) or "",
            "audio_sha": _normalize_meta_sha(
                entry.get("audio_sha")) or "",
            "metadata_sha": _normalize_sha(
                entry.get("metadata_sha")) or ""}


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
    # Port: sirf 443 ya absent (galat port par .port ValueError deta hai)
    try:
        port = parts.port
    except ValueError:
        return False
    if port is not None and port != 443:
        return False
    host = parts.hostname
    if not host:
        return False
    host = host.lower().rstrip(".")
    if not host:
        return False
    if host == "localhost" or host.endswith((".local", ".localhost")):
        return False
    if ":" not in host and not re.fullmatch(
            r"[a-z0-9]([a-z0-9-]*[a-z0-9])?"
            r"(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*", host):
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
    if not row["job_id"].strip():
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

    if isinstance(status, bool):
        return {"ok": False, "status": "error",
                "error": "response status galat hai"}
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
        # Jad 17 Dec: table hi nahi hai (PGRST205) toh ye schema
        # missing hai, generation ki galti nahi. Alag status taaki
        # nightly har entry par 404 na dohraye aur owner step saaf
        # dikhe. State-local registry sach rehta hai.
        if status == 404 and "PGRST205" in text:
            return {"ok": False, "status": "schema_missing",
                    "error": "asset_registry table Supabase mein "
                             "nahi hai (PGRST205) — schema.sql "
                             "Supabase SQL Editor mein chalao, phir "
                             "NOTIFY pgrst, 'reload schema'; "
                             "generation state-registry se chalta "
                             "rahega, DB sync pending hai"}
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
        if ret.get("asset_id") != row["asset_id"]:
            return {"ok": False, "status": "error",
                    "error": "asset_registry insert response asset_id "
                             "mismatch"}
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

    if isinstance(s2, bool):
        return {"ok": False, "status": "error",
                "error": "duplicate GET status galat hai"}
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
    state wala registry phir bhi sach rehta hai — daava nahi badhta.
    Fail-closed: malformed entry skip nahi hoti — error count hota hai.
    """
    if not isinstance(state, dict):
        return {"ok": 0, "existing": 0,
                "errors": ["state dict nahi hai"]}
    reg = state.get("assetRegistry")
    if reg is None and "assetRegistry" not in state:
        return {"ok": 0, "existing": 0, "errors": []}
    if not isinstance(reg, list):
        return {"ok": 0, "existing": 0,
                "errors": ["assetRegistry list nahi hai"]}
    if not reg:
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
        elif r.get("status") == "schema_missing":
            # Ek baar pata chal gaya table nahi hai — baaki entry
            # par wahi 404 dohraya nahi jayega.
            out["status"] = "schema_missing"
            out["pending"] = len(reg) - out["ok"] - out["existing"]
            out["owner_step"] = (
                "Supabase SQL Editor mein schema.sql chalao, phir "
                "NOTIFY pgrst, 'reload schema'; verify: "
                "select to_regclass('public.asset_registry');")
            out["errors"].append(_cap_text(str(r.get("error"))))
            break
        else:
            err = r.get("error") or r.get("status") or "unknown"
            out["errors"].append(_cap_text(str(err)))
    return out


# ------------------------------------------------- rights evidence journal
# Batch28 (15 Dec Mercury draft, asal code se sudhra): registry mein
# rights sirf free-form label tha ('own-generated'/'green'/'yellow'),
# exact asset se bandha verifiable evidence trail kahin nahi tha.
# Draft ki invented cheezein yahan NAHI: koi public.rights_journal
# DB table nahi (schema.sql mein hai hi nahi, DDL banana invent
# hota), koi .rights.json file path nahi (storage root codebase
# mein kahin tay nahi), insert_remote par wiring nahi (woh DB sync
# hai, wahan rokne se state/DB alag ho jayenge). Asal pattern wahi
# hai jo registry khud istemal karta hai: state dict ke andar
# append-only list (state["rightsJournal"]), hash-chain ke saath.
# Sidecar yahan sirf dict shape validate hota hai — jahan se bhi
# aaye, exact sha se bandha hona lazmi; sidecar ka apna status
# daava kabhi VERIFIED nahi banata, status sirf journal replay se.
# Gate dheela nahi: 'green'/'own-generated' label ko VERIFIED
# maan-na reject hai; VERIFIED sirf explicit REVIEW event se.
# register()/approval/posting par wiring abhi NAHI — owner REVIEW
# dene wala producer/UI codebase mein hai hi nahi, bina uske
# wiring ya toh sab rok degi ya label ko sach maan legi (dono
# galat). rights_gate() taiyaar hai, wiring owner faisle par.
RIGHTS_STATUSES = ("PENDING_OWNER_REVIEW", "VERIFIED", "REJECTED")
RIGHTS_EVENTS = ("CLAIM", "REVIEW", "REJECT")
_RIGHTS_SIDECAR_KEYS = frozenset({
    "schema_version", "asset_sha256", "channel", "status",
    "rights_claim", "evidence", "journal_ref",
    "created_at_ist", "updated_at_ist"})


def _rights_sha_hex(sha):
    """Registry wala 'sha256-<hex>' ya bare hex -> lower bare hex."""
    if isinstance(sha, str) and _hex_ok(sha.strip()):
        return sha.strip().lower()
    norm = _normalize_sha(sha)
    return norm[7:] if norm else None


def _rights_text_ok(value, required=True):
    if not isinstance(value, str):
        return False
    if required and not value.strip():
        return False
    if len(value) > _MAX_META_VAL or _contains_secret(value):
        return False
    return True


def rights_sidecar_ok(sidecar, sha, channel=None):
    """Sidecar dict exact asset se bandha hai ya nahi. Fail-closed.

    True ka matlab sirf shape/binding sahi hai — rights VERIFIED
    hona journal se tay hota hai, sidecar ke status daave se nahi."""
    hexpart = _rights_sha_hex(sha)
    if hexpart is None or not isinstance(sidecar, dict):
        return False
    if set(sidecar) - _RIGHTS_SIDECAR_KEYS:
        return False
    if sidecar.get("schema_version") != 1 \
            or isinstance(sidecar.get("schema_version"), bool):
        return False
    claimed = sidecar.get("asset_sha256")
    if not isinstance(claimed, str) or not _hex_ok(claimed) \
            or claimed.lower() != hexpart:
        return False
    if sidecar.get("channel") not in CHANNELS:
        return False
    if channel is not None and sidecar.get("channel") != channel:
        return False
    if sidecar.get("status") not in RIGHTS_STATUSES:
        return False
    claim = sidecar.get("rights_claim")
    if not isinstance(claim, dict) \
            or set(claim) != {"holder", "license", "provenance"}:
        return False
    if not all(_rights_text_ok(claim[k])
               for k in ("holder", "license", "provenance")):
        return False
    evidence = sidecar.get("evidence")
    if not isinstance(evidence, list) or not 1 <= len(evidence) <= 50:
        return False
    for item in evidence:
        if not isinstance(item, dict) \
                or set(item) - {"type", "sha256", "note"}:
            return False
        if item.get("type") not in ("document", "url_ref"):
            return False
        if not _hex_ok(item.get("sha256")):
            return False
        if "note" in item and not _rights_text_ok(item["note"],
                                                  required=False):
            return False
    for opt in ("journal_ref", "created_at_ist", "updated_at_ist"):
        if opt in sidecar and not _rights_text_ok(sidecar[opt],
                                                  required=False):
            return False
    return True


def _journal_entry_hash(entry):
    canon = {k: entry.get(k) for k in
             ("journal_id", "sha", "channel", "event_type",
              "payload", "prev_journal_hash", "created_at_ist")}
    return hashlib.sha256(json.dumps(
        canon, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _rights_journal(state):
    """(entries, error): poori chain verify karke. Tamper/malformed
    kahin bhi ho toh error — aadhi chain par status nahi banta."""
    if not isinstance(state, dict):
        return None, "state dict nahi hai"
    journal = state.get("rightsJournal")
    if journal is None and "rightsJournal" not in state:
        return [], None
    if not isinstance(journal, list):
        return None, "rightsJournal list nahi hai"
    prev = ""
    for i, entry in enumerate(journal):
        if not isinstance(entry, dict):
            return None, f"journal entry {i} dict nahi hai"
        if entry.get("journal_id") != i + 1 \
                or isinstance(entry.get("journal_id"), bool):
            return None, f"journal entry {i} id kram galat hai"
        if _rights_sha_hex(entry.get("sha")) is None \
                or entry.get("channel") not in CHANNELS \
                or entry.get("event_type") not in RIGHTS_EVENTS \
                or not isinstance(entry.get("payload"), dict) \
                or not isinstance(entry.get("created_at_ist"), str):
            return None, f"journal entry {i} malformed hai"
        if entry.get("prev_journal_hash") != prev:
            return None, f"journal entry {i} prev hash mismatch (tamper?)"
        if entry.get("journal_hash") != _journal_entry_hash(entry):
            return None, f"journal entry {i} hash mismatch (tamper?)"
        prev = entry["journal_hash"]
    return journal, None


def rights_journal_append(state, sha, channel, event_type, payload):
    """Append-only event jodo. -> {ok, status/wajah, entry?, warning?}

    CLAIM: holder+license lazmi. REVIEW: outcome sirf VERIFIED
    (reject ke liye REJECT event). REJECT: reason lazmi. Secret/PII
    payload mein kabhi nahi. Purani entry kabhi badli nahi jaati."""
    hexpart = _rights_sha_hex(sha)
    if hexpart is None:
        return {"ok": False, "status": "blocked",
                "wajah": "asset SHA-256 galat — rights journal band"}
    if channel not in CHANNELS:
        return {"ok": False, "status": "blocked",
                "wajah": f"channel galat: {_cap_text(channel)}"}
    if event_type not in RIGHTS_EVENTS:
        return {"ok": False, "status": "blocked",
                "wajah": f"rights event galat: {_cap_text(event_type)}"}
    if not isinstance(payload, dict) or not payload \
            or len(payload) > 20:
        return {"ok": False, "status": "blocked",
                "wajah": "rights payload dict (1-20 key) chahiye"}
    for k, v in payload.items():
        if not isinstance(k, str) or not k.strip() \
                or not _rights_text_ok(v):
            return {"ok": False, "status": "blocked",
                    "wajah": "rights payload mein galat/secret value hai"}
    if event_type == "CLAIM" and not (
            _rights_text_ok(payload.get("holder"))
            and _rights_text_ok(payload.get("license"))):
        return {"ok": False, "status": "blocked",
                "wajah": "CLAIM mein holder+license lazmi hai"}
    if event_type == "REVIEW" and payload.get("outcome") != "VERIFIED":
        return {"ok": False, "status": "blocked",
                "wajah": "REVIEW outcome sirf VERIFIED; reject ke "
                         "liye REJECT event"}
    if event_type == "REJECT" and not _rights_text_ok(
            payload.get("reason")):
        return {"ok": False, "status": "blocked",
                "wajah": "REJECT mein reason lazmi hai"}
    journal, err = _rights_journal(state)
    if err:
        return {"ok": False, "status": "blocked",
                "wajah": f"rights journal malformed: {err}"}
    warning = ""
    if event_type == "CLAIM":
        for e in journal:
            if e["sha"] == "sha256-" + hexpart \
                    and e["channel"] == channel \
                    and e["event_type"] == "CLAIM" \
                    and e["payload"].get("holder") != payload["holder"]:
                warning = ("conflicting holder claim — status "
                           "PENDING_OWNER_REVIEW hi rahega")
    entry = {"journal_id": len(journal) + 1,
             "sha": "sha256-" + hexpart,
             "channel": channel,
             "event_type": event_type,
             "payload": dict(payload),
             "prev_journal_hash": journal[-1]["journal_hash"]
             if journal else "",
             "created_at_ist": datetime.datetime.now(IST).isoformat()}
    entry["journal_hash"] = _journal_entry_hash(entry)
    if "rightsJournal" not in state:
        state["rightsJournal"] = journal
    state["rightsJournal"].append(entry)
    out = {"ok": True, "status": "appended", "entry": entry}
    if warning:
        out["warning"] = warning
    return out


def rights_status(state, sha, channel):
    """Journal replay se status. -> {ok, status, wajah}

    Entry na ho / aakhri CLAIM = PENDING_OWNER_REVIEW (label ya
    sidecar daava kabhi VERIFIED nahi banata). Aakhri REVIEW
    (VERIFIED) = VERIFIED, aakhri REJECT = REJECTED. Malformed
    journal par ok=False aur status PENDING hi — fail-closed."""
    hexpart = _rights_sha_hex(sha)
    if hexpart is None or channel not in CHANNELS:
        return {"ok": False, "status": "PENDING_OWNER_REVIEW",
                "wajah": "sha/channel galat — rights verified nahi"}
    journal, err = _rights_journal(state)
    if err:
        return {"ok": False, "status": "PENDING_OWNER_REVIEW",
                "wajah": f"rights journal malformed: {err}"}
    mine = [e for e in journal
            if e["sha"] == "sha256-" + hexpart
            and e["channel"] == channel]
    if not mine:
        return {"ok": True, "status": "PENDING_OWNER_REVIEW",
                "wajah": "rights evidence journal mein koi entry nahi"}
    last = mine[-1]
    if last["event_type"] == "REVIEW" \
            and last["payload"].get("outcome") == "VERIFIED":
        return {"ok": True, "status": "VERIFIED",
                "wajah": "owner REVIEW event journal mein hai"}
    if last["event_type"] == "REJECT":
        return {"ok": True, "status": "REJECTED",
                "wajah": "aakhri rights event REJECT hai"}
    return {"ok": True, "status": "PENDING_OWNER_REVIEW",
            "wajah": "sirf CLAIM hai — owner review baaki hai"}


def rights_gate(state, sha, channel, sidecar=None):
    """Ok sirf jab journal se VERIFIED ho (aur sidecar diya ho toh
    woh bhi exact-asset bandha aur journal status se mel khata ho).
    Sidecar akela 'VERIFIED' likh de toh bhi band — daava saboot
    nahi hai."""
    st = rights_status(state, sha, channel)
    if not st["ok"] or st["status"] != "VERIFIED":
        return {"ok": False, "status": st["status"],
                "wajah": st["wajah"]}
    if sidecar is not None:
        if not rights_sidecar_ok(sidecar, sha, channel=channel):
            return {"ok": False, "status": st["status"],
                    "wajah": "rights sidecar exact asset se bandha "
                             "nahi / malformed hai"}
        if sidecar.get("status") != "VERIFIED":
            return {"ok": False, "status": st["status"],
                    "wajah": "sidecar status journal se mel nahi khata"}
    return {"ok": True, "status": "VERIFIED",
            "wajah": "rights journal REVIEW se verified hai"}
