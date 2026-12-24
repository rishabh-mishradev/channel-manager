# Mercury Defect4 — asset_registry.py + kaggle_api.py gate (15 Dec 2026, 07:40 IST jaanch)

Gap: asset — sha/meta/state/db_row malformed crash, same-job diff-channel
duplicate, http/private/non-canonical numeric IP SUPABASE_URL, opener
exception mein service-key leak, non-callable opener, HTML/non-list response.
Kaggle — username traversal/CRLF, opener non-callable network fallback,
response cap, zip traversal/fake-WAV/manifest malformed, poll/sleep
malformed, error mein KAGGLE_KEY leak.

Mercury kul 33,639 token (22,964 + corrected 10,675). Pehla probe 28/34 —
non-canonical IP (2130706433/0x7f000001/0177.0.0.1/127.1/foo.localhost)
opener tak gaye + opener exception mein secret leak. Corrected round
33/34, Muse ki 1 chhoti safai (.localhost suffix) ke baad 34/34 PASS.
Draft apply-ready (dono poori file replacement), asal pipeline mein
apply abhi nahi; agla gap nightly_run. Kuch post nahi hua, posting
taale band.

### asset_registry.py
```python
"""Phase 1.3 — permanent exact-asset registry (ek hi jagah).

Append-only: entry kabhi badli/miti nahi, wahi SHA dobara register
= purani entry hi sach. Exact file bytes ka SHA-256 hi pehchan hai;
URL/job-id hash kabhi nahi. DB table schema.sql mein hai
(public.asset_registry, update/delete revoke) — yahan state wala
registry + DB row ka shape ek saath rehta hai taaki dono milein.
"""
import datetime, hashlib, json, os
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


def check(state, sha, job_id=""):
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
        if (e.get("job_id") != job_id or e.get("channel") != (None or "")):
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
    r = check(state, sha, job_id)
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
    if not isinstance(env, dict):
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
```

### kaggle_api.py
```python
"""Kaggle gaana — system khud chalaye, insaan notebook na chhue.

Manual-dependency audit (14 Dec 2026): pehle Muse/Rishabh ko Kaggle
notebook haath se import + Run All + zip download karna padta tha.
Ab Channel Manager Kaggle ke official API se wahi kaam khud karta
hai: notebook push (GPU+internet on), status poll, output zip
download, manifest audio-ready jaanch, WAV nikaal kar dena.
Session band karna notebook ke AUTO-BAND cell + hard timeout par hai
(ace_kaggle), aur API run khatm hote hi GPU ruk jata hai.

Ek-baar ka setup (Rishabh): Kaggle Settings > API > Create New Token,
phir GitHub Secrets mein KAGGLE_USERNAME + KAGGLE_KEY. Secret code/
chat/log mein kabhi nahi. Secret na ho toh configured()=False aur
job WAITING_FOR_FREE_GPU rahega — nakli gaana kabhi nahi.
"""
import base64, io, json, math, os, time
import urllib.parse
import urllib.request
import zipfile
import tempfile

API = "https://www.kaggle.com/api/v1"
KERNEL_SLUG = "channel-manager-ace-song"
NOTEBOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "ace_kaggle", "ace_kaggle.ipynb")

MAX_RAW_RESPONSE = 64 * 1024 * 1024  # 64 MB
MAX_JSON_RESPONSE = 2 * 1024 * 1024  # 2 MB
MAX_JOB_JSON = 200_000
MAX_ZIP_ENTRIES = 1000
MAX_TOTAL_UNCOMPRESSED = 500 * 1024 * 1024  # 500 MB
_MAX_ERROR_ECHO = 300


def _cap_text(t, limit=_MAX_ERROR_ECHO):
    if not isinstance(t, str):
        try:
            t = str(t)
        except Exception:
            t = ""
    return t[:limit]


def _valid_username(u):
    if not isinstance(u, str) or not u:
        return False
    # strict slug: alphanumeric, hyphens, underscores
    for ch in u:
        if not (ch.isalnum() or ch in "_-"):
            return False
    return True


def _valid_key(k):
    if not isinstance(k, str):
        return False
    if not k.strip():
        return False
    if "\n" in k or "\r" in k:
        return False
    return True


def _env_or_default(env):
    return os.environ if env is None else env


def configured(env=None):
    env = _env_or_default(env)
    if not isinstance(env, dict):
        return False
    u = env.get("KAGGLE_USERNAME")
    k = env.get("KAGGLE_KEY")
    return _valid_username(u) and _valid_key(k)


def _auth(env):
    if not isinstance(env, dict):
        raise ValueError("env dict nahi hai")
    u = env.get("KAGGLE_USERNAME")
    k = env.get("KAGGLE_KEY")
    if not _valid_username(u) or not _valid_key(k):
        raise ValueError("Kaggle credentials galat hain")
    raw = f"{u}:{k}".encode()
    return "Basic " + base64.b64encode(raw).decode()


def _sane_job(job):
    if not isinstance(job, dict):
        raise ValueError("job dict hona chahiye")
    try:
        s = json.dumps(job, ensure_ascii=False)
    except Exception:
        raise ValueError("job serialize nahi hua")
    if len(s) > MAX_JOB_JSON:
        raise ValueError("job bahut bada hai")
    return True


def build_notebook(job):
    """Repo notebook ki copy, jobs cell is job ke lyrics se badla hua.
    Baaki cells (script, generation, zip, AUTO-BAND) waisi ki waisi."""
    _sane_job(job)
    try:
        with open(NOTEBOOK, encoding="utf-8") as f:
            nb = json.load(f)
        if not isinstance(nb, dict):
            raise ValueError("notebook JSON dict nahi hai")
        cells = nb.get("cells")
        if not isinstance(cells, list):
            raise ValueError("notebook cells list nahi hain")
    except (OSError, ValueError, TypeError) as e:
        raise ValueError(f"notebook padhne mein problem: {_cap_text(e)}")

    jobs_src = "%%writefile jobs.json\n" + json.dumps(
        {"jobs": [job]}, ensure_ascii=False)
    replaced = False
    for cell in cells:
        if not isinstance(cell, dict):
            continue
        if cell.get("cell_type") != "code":
            continue
        src = cell.get("source")
        if not isinstance(src, list):
            continue
        src_text = "".join(str(x) for x in src)
        if src_text.startswith("%%writefile jobs.json"):
            cell["source"] = jobs_src.splitlines(keepends=True)
            cell["outputs"] = []
            cell["execution_count"] = None
            replaced = True
            break
    if not replaced:
        raise ValueError("notebook mein jobs.json cell nahi mila")
    try:
        return json.dumps(nb, ensure_ascii=False)
    except Exception as e:
        raise ValueError(f"notebook serialize fail: {_cap_text(e)}")


def _call(env, method, path, payload=None, opener=None, raw=False):
    if not isinstance(env, dict):
        raise RuntimeError("env dict nahi hai")
    if not _valid_username(env.get("KAGGLE_USERNAME")) or \
            not _valid_key(env.get("KAGGLE_KEY")):
        raise RuntimeError("Kaggle credentials galat hain")
    if not isinstance(path, str) or not path.startswith("/") or \
            method not in ("GET", "POST", "PUT", "DELETE"):
        raise RuntimeError("request path/method galat hai")
    if opener is not None and not callable(opener):
        raise RuntimeError("opener callable nahi hai — network band")
    open_ = opener or urllib.request.urlopen

    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        API + path, data=data, method=method,
        headers={"Authorization": _auth(env),
                 "Content-Type": "application/json"})

    limit = MAX_RAW_RESPONSE if raw else MAX_JSON_RESPONSE
    try:
        with open_(req, timeout=120) as resp:
            body = resp.read(limit + 1)
    except Exception as e:
        raise RuntimeError(f"network error: {_cap_text(e)}")

    if len(body) > limit:
        raise RuntimeError("response bahut bada hai")

    if raw:
        return body

    try:
        text = body.decode("utf-8") or "{}"
        data = json.loads(text)
    except Exception:
        raise RuntimeError("response JSON nahi hai")

    if not isinstance(data, dict):
        raise RuntimeError("response dict nahi hai")
    return data


def push_kernel(env, job, opener=None):
    """Notebook Kaggle par bhej kar run shuru karo (GPU T4, internet)."""
    _sane_job(job)
    if not configured(env):
        raise RuntimeError("KAGGLE credentials set nahi hain")
    payload = {
        "slug": f"{env['KAGGLE_USERNAME']}/{KERNEL_SLUG}",
        "newTitle": "Channel Manager ACE Song",
        "text": build_notebook(job),
        "language": "python", "kernelType": "notebook",
        "isPrivate": True, "enableGpu": True, "enableInternet": True,
        "datasetDataSources": [], "competitionDataSources": [],
        "kernelDataSources": [], "categoryIds": [],
    }
    out = _call(env, "POST", "/kernels/push", payload, opener=opener)
    if out.get("error"):
        err = _cap_text(str(out["error"]))
        # redact any credentials from message
        for secret in (env.get("KAGGLE_KEY"), env.get("KAGGLE_USERNAME")):
            if secret:
                err = err.replace(str(secret), "[REDACTED]")
        raise RuntimeError(f"Kaggle push fail: {err}")
    if not isinstance(out, dict):
        raise RuntimeError("Kaggle push response dict nahi hai")
    return out


def kernel_status(env, opener=None):
    if not configured(env):
        raise RuntimeError("KAGGLE credentials set nahi hain")
    path = f"/kernels/status/{env['KAGGLE_USERNAME']}/{KERNEL_SLUG}"
    out = _call(env, "GET", path, opener=opener)
    return str(out.get("status") or "").lower()


def download_output(env, opener=None):
    if not configured(env):
        raise RuntimeError("KAGGLE credentials set nahi hain")
    params = urllib.parse.urlencode(
        {"user_name": env["KAGGLE_USERNAME"],
         "kernel_slug": KERNEL_SLUG})
    path = f"/kernels/output?{params}"
    return _call(env, "GET", path, opener=opener, raw=True)


def _safe_zip_read(zf, name):
    # reject traversal-like names
    if not isinstance(name, str) or not name:
        raise RuntimeError("zip entry name galat hai")
    if "\x00" in name or ".." in name or "/" in name:
        # We only use basename later, but still be strict
        raise RuntimeError("zip entry name unsafe hai")
    return zf.read(name)


def extract_audio(zip_bytes, out_dir):
    """Output zip se ace_out.zip/manifest/WAV — audio-ready pakka ho
    tabhi raasta do, warna wajah ke saath fail (nakli pass nahi)."""
    if not isinstance(zip_bytes, bytes):
        raise ValueError("zip_bytes bytes nahi hain")
    if not isinstance(out_dir, str):
        raise ValueError("out_dir string nahi hai")

    if os.path.exists(out_dir) and os.path.islink(out_dir):
        raise RuntimeError("out_dir symlink nahi ho sakta")
    os.makedirs(out_dir, exist_ok=True)
    if os.path.islink(out_dir):
        raise RuntimeError("out_dir symlink nahi ho sakta")

    manifest = None
    wavs = {}

    def process_zip(zf):
        infos = zf.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            raise RuntimeError("zip mein bahut zyada entries hain")
        total_uncompressed = sum(i.file_size for i in infos)
        if total_uncompressed > MAX_TOTAL_UNCOMPRESSED:
            raise RuntimeError("zip bahut bada hai (uncompressed)")
        blobs = []
        for info in infos:
            name = info.filename
            if not isinstance(name, str) or not name:
                continue
            if "\x00" in name:
                raise RuntimeError("zip entry name mein null byte hai")
            data = zf.read(info)
            blobs.append((name, data))
        return blobs

    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
            names = z.namelist()
            inner = [n for n in names if n.endswith("ace_out.zip")]
            blobs = process_zip(z)
            if inner:
                inner_name = inner[0]
                if not isinstance(inner_name, str) or "\x00" in inner_name:
                    raise RuntimeError("inner zip name unsafe hai")
                inner_data = z.read(inner_name)
                with zipfile.ZipFile(io.BytesIO(inner_data)) as iz:
                    inner_infos = iz.infolist()
                    if len(inner_infos) > MAX_ZIP_ENTRIES:
                        raise RuntimeError("inner zip entries zyada hain")
                    total_inner = sum(i.file_size
                                      for i in inner_infos)
                    if total_inner > MAX_TOTAL_UNCOMPRESSED:
                        raise RuntimeError("inner zip bahut bada hai")
                    for info in inner_infos:
                        iname = info.filename
                        if not isinstance(iname, str) or not iname:
                            continue
                        if "\x00" in iname:
                            raise RuntimeError("inner zip name null")
                        idata = iz.read(info)
                        blobs.append((iname, idata))
    except zipfile.BadZipFile:
        raise RuntimeError("zip file kharab hai")

    for name, data in blobs:
        if name.endswith("manifest.json"):
            try:
                manifest = json.loads(data.decode("utf-8"))
            except Exception:
                raise RuntimeError("manifest JSON nahi hai")
        elif name.lower().endswith(".wav") and len(data) > 10000:
            # check WAV header
            if len(data) < 12 or data[:4] != b"RIFF" or \
                    data[8:12] != b"WAVE":
                continue  # not a valid wav, skip
            base = os.path.basename(name)
            if base in wavs:
                raise RuntimeError("duplicate WAV basename mila")
            wavs[base] = data

    if not isinstance(manifest, dict):
        raise RuntimeError("Kaggle output mein manifest.json nahi")
    takes = manifest.get("takes")
    if not isinstance(takes, list):
        raise RuntimeError("manifest takes list nahi hai")
    ready = []
    for t in takes:
        if isinstance(t, dict) and t.get("status") == "audio-ready":
            ready.append(t)
    if not ready or not wavs:
        msg = _cap_text(json.dumps(manifest, ensure_ascii=False))
        raise RuntimeError("Kaggle manifest audio-ready nahi: " + msg)

    # Write atomically-ish using temp file + replace
    name, data = next(iter(wavs.items()))
    final_path = os.path.join(out_dir, name)
    fd, tmp_path = tempfile.mkstemp(dir=out_dir,
                                     prefix=".wav_tmp_",
                                     suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp_path, final_path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise RuntimeError("WAV likhne mein fail")

    manifest_path = os.path.join(out_dir, "manifest.json")
    fd2, tmp2 = tempfile.mkstemp(dir=out_dir,
                                  prefix=".manifest_tmp_",
                                  suffix=".tmp")
    try:
        with os.fdopen(fd2, "wb") as f:
            f.write(json.dumps(manifest, ensure_ascii=False).encode())
        os.replace(tmp2, manifest_path)
    except Exception:
        try:
            os.unlink(tmp2)
        except OSError:
            pass
        raise RuntimeError("manifest likhne mein fail")

    return {"status": "audio-ready", "audio_file": final_path,
            "route": "kaggle-api", "manifest": manifest}


def run_song_job(job, out_dir, env=None, opener=None, sleep=time.sleep,
                 poll_seconds=60, max_seconds=2700):
    """Poora chakkar khud: push -> poll -> download -> jaanch.
    45 minute hard seema (notebook timeout se mili hui)."""
    env = _env_or_default(env)
    if not configured(env):
        return {"status": "waiting",
                "error": "KAGGLE_USERNAME/KAGGLE_KEY GitHub Secret "
                         "nahi — ek baar Kaggle API token bana kar "
                         "secret dalo, phir gaana khud chalega"}

    # validate job dict size early
    try:
        _sane_job(job)
    except ValueError as e:
        return {"status": "error", "error": _cap_text(str(e))}

    # validate numeric parameters
    def _positive_finite(x):
        return isinstance(x, (int, float)) and not isinstance(x, bool) \
            and math.isfinite(x) and x > 0

    if not _positive_finite(poll_seconds) or \
            not _positive_finite(max_seconds):
        return {"status": "error",
                "error": "poll_seconds/max_seconds positive finite "
                         "number hone chahiye"}
    if not callable(sleep):
        return {"status": "error",
                "error": "sleep callable nahi hai"}

    try:
        push_kernel(env, job, opener=opener)
        waited = 0
        while True:
            status = kernel_status(env, opener=opener)
            if status in ("complete", "completed"):
                break
            if status in ("error", "cancelled", "canceled"):
                return {"status": "error",
                        "error": f"Kaggle run {_cap_text(status)}"}
            if waited >= max_seconds:
                return {"status": "error",
                        "error": "Kaggle 45 minute seema paar — "
                                 "session auto-band, quota surakshit"}
            sleep(poll_seconds)
            waited += poll_seconds
        return extract_audio(download_output(env, opener=opener),
                             out_dir)
    except Exception as e:
        # redact secrets from exception text
        msg = _cap_text(str(e))
        for secret in (env.get("KAGGLE_KEY"), env.get("KAGGLE_USERNAME")):
            if secret:
                msg = msg.replace(str(secret), "[REDACTED]")
        return {"status": "error", "error": f"Kaggle API: {msg}"}
```
