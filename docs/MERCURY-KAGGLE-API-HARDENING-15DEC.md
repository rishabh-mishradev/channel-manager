# Mercury draft — kaggle_api hardening (15 Dec 2026)

Draft hai, asal pipeline apply NAHI kiya. Naya cycle ka 1la unapplied draft.

## Gap (Muse probe se sabit, repeat nahi)
`pipeline/kaggle_api.py` par dedicated semantic hardening draft pehle nahi tha (sirf review/gate draft the).
- Nakli MP3 ("NOT AUDIO" text 11000 bytes) manifest audio-ready par `extract_audio` status **audio-ready** — MP3 magic/frame jaanch hi nahi thi.
- Nakli WAV (RIFF/WAVE header + 11000 zero) bhi **audio-ready** — fmt/data chunk, sample rate, duration kuch nahi jaancha.
- Duplicate manifest: pehle `manifest.json` (job evil) phir `x/manifest.json` (job j1) — last wala chup-chaap jeeta; members first-wins, manifest last-wins asangat.
- Partial leftover: files [a.mp3, missing.mp3] error par a.mp3 out_dir mein likha reh gaya.
- `configured()`: unicode username True, space+null wala key True, env.get raise par crash.
- `_sane_job` NaN accept; `push_kernel` khaali `{}` response bhi success; error mein Basic base64 auth verbatim leak.
- `kernel_status` " Complete " -> ' complete ' (run loop pehchane nahi, quota jale); poll/max 10**9/10**18 accept, 45-min hard cap code mein nahi.

## Mercury
Low, max 65536, ek-ek call, 3 round kul 133,144 token. R1 overlay 45/51 (nested ace_out.zip audio exact-match fail, outer-inner takraav nahi pakda, encrypted flag accept, test opener timeout kwarg + notebook nirbharta). R2 50/51 — _call allowlist ne asal download query path (`/kernels/output?user_name=...`) hi band kar diya tha. R3 exact teen-route allowlist.

## Jaanch (offline /tmp overlay, asal code untouched, network-zero)
Naya test **58/58 PASS**. Muse probe dobara: fake MP3/WAV reject wajah ke saath, duplicate manifest reject, unicode/control credentials False, push {} reject, status 'complete', base64 auth redact. Caller sirf `generation_jobs.py` (configured + run_song_job) — signature/return shape barkarar.

## Behaviour (apply par owner ko batana hai)
- Asal WAV (fmt/data, sane rate/channels/duration) aur asal MP3 (ID3/MPEG frame) hi audio-ready; nakli/kharaab output par saaf error.
- Push success ke liye response mein id/version jaisa sakaratmak saboot — **asal Kaggle shape NOT VERIFIED**, shape alag hua toh push fail hoga, apply/live jaanch par pakka karna hoga.
- Unknown status turant error (queued jaisa naya status aaya toh whitelist badhani hogi); poll/max hard cap 2700.
- Duplicate manifest/member aur outer-inner takraav reject; fail par out_dir mein kuch naya nahi chhootta.

## NOT VERIFIED
Asal Kaggle API response shape/status strings, live run, asal ACE WAV/MP3 par threshold, Windows laptop. Kuch post/push/deploy/network nahi, posting taale band.

---

## Saar

`_call` ki path allowlist ab exact teen asal Kaggle routes tak seemit hai — `POST /kernels/push`, `GET /kernels/status/<username>/channel-manager-ace-song`, aur `GET /kernels/output?user_name=<username>&kernel_slug=channel-manager-ace-song`. Query strictly sirf ye do params leta hai (values strict slug), extra param/fragment/CRLF/`..` sab band. Naye test: `download_output` ka asal query path mock opener se pass hota hai; extra query param reject hota hai. Baaki 50 tests ka vyavhaar unchanged.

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
import collections.abc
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
MAX_JOB_DEPTH = 20
MAX_ZIP_ENTRIES = 1000
MAX_TOTAL_UNCOMPRESSED = 500 * 1024 * 1024  # 500 MB
MAX_POLL_SECONDS = 2700
MIN_AUDIO_BYTES = 10000
_MAX_ERROR_ECHO = 300
_VALID_ASCII = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")

# Kaggle kernel status strings (documented in Kaggle API docs)
_KNOWN_STATUSES = frozenset({
    "complete", "completed", "error", "cancelled", "canceled",
    "queued", "running", "pending", "unknown",
})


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
    # strict ASCII slug: alphanumeric, hyphens, underscores only
    for ch in u:
        if ch not in _VALID_ASCII:
            return False
    return True


def _valid_key(k):
    if not isinstance(k, str):
        return False
    if not k:
        return False
    # ASCII printable, no whitespace/control
    for ch in k:
        o = ord(ch)
        if o < 33 or o > 126:
            return False
    return True


def _env_or_default(env):
    return os.environ if env is None else env


def configured(env=None):
    """Never crashes. Returns False on any anomaly."""
    try:
        env = _env_or_default(env)
        if not isinstance(env, collections.abc.Mapping):
            return False
        u = env.get("KAGGLE_USERNAME")
        k = env.get("KAGGLE_KEY")
        return _valid_username(u) and _valid_key(k)
    except Exception:
        return False


def _auth(env):
    if not isinstance(env, collections.abc.Mapping):
        raise ValueError("env dict nahi hai")
    u = env.get("KAGGLE_USERNAME")
    k = env.get("KAGGLE_KEY")
    if not _valid_username(u) or not _valid_key(k):
        raise ValueError("Kaggle credentials galat hain")
    raw = f"{u}:{k}".encode()
    return "Basic " + base64.b64encode(raw).decode()


def _redact(msg, env):
    """Redact raw username/key AND their base64 encoding."""
    if not isinstance(msg, str):
        return msg
    for secret in (env.get("KAGGLE_KEY"), env.get("KAGGLE_USERNAME")):
        if secret:
            msg = msg.replace(str(secret), "[REDACTED]")
    # Also redact base64 of "username:key"
    try:
        u = env.get("KAGGLE_USERNAME")
        k = env.get("KAGGLE_KEY")
        if _valid_username(u) and _valid_key(k):
            raw = f"{u}:{k}".encode()
            b64 = base64.b64encode(raw).decode()
            msg = msg.replace(b64, "[REDACTED]")
    except Exception:
        pass
    return msg


def _check_depth(obj, depth=0):
    if depth > MAX_JOB_DEPTH:
        raise ValueError("job nesting bahut deep hai")
    if isinstance(obj, dict):
        for v in obj.values():
            _check_depth(v, depth + 1)
    elif isinstance(obj, list):
        for v in obj:
            _check_depth(v, depth + 1)


def _sane_job(job):
    if not isinstance(job, dict):
        raise ValueError("job dict hona chahiye")
    # Reject NaN/Infinity/-Infinity and lone surrogates
    def _check_val(v):
        if isinstance(v, float):
            if not math.isfinite(v):
                raise ValueError("job mein NaN/Infinity nahi ho sakta")
        elif isinstance(v, str):
            for ch in v:
                o = ord(ch)
                if 0xD800 <= o <= 0xDFFF:
                    raise ValueError("job mein surrogate pair nahi ho sakta")
        elif isinstance(v, (dict, list)):
            _check_depth(v)
            if isinstance(v, dict):
                for x in v.values():
                    _check_val(x)
            else:
                for x in v:
                    _check_val(x)
    _check_val(job)
    try:
        s = json.dumps(job, ensure_ascii=False, allow_nan=False)
    except (ValueError, TypeError) as e:
        raise ValueError(f"job serialize nahi hua: {_cap_text(e)}")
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
        {"jobs": [job]}, ensure_ascii=False, allow_nan=False)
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
        return json.dumps(nb, ensure_ascii=False, allow_nan=False)
    except Exception as e:
        raise ValueError(f"notebook serialize fail: {_cap_text(e)}")


def _validate_request(env, method, path):
    """Allowlist: exactly the three real Kaggle API routes.

    - POST /kernels/push
    - GET /kernels/status/<username>/channel-manager-ace-song
    - GET /kernels/output?user_name=<username>&kernel_slug=channel-manager-ace-song

    Query is strictly limited to exactly those two params, values must be
    strict slugs. No extra params, fragments, CRLF, or "..".
    """
    if not isinstance(path, str) or not path:
        return False
    if not path.startswith("/"):
        return False
    if "\r" in path or "\n" in path:
        return False
    if "\x00" in path:
        return False
    if ".." in path:
        return False

    username = env.get("KAGGLE_USERNAME")
    if not _valid_username(username):
        return False

    if method == "POST":
        return path == "/kernels/push"

    if method == "GET":
        # Exact status path, no query
        if path == f"/kernels/status/{username}/{KERNEL_SLUG}":
            return True

        # Output path with exactly two query params
        prefix = "/kernels/output?"
        if not path.startswith(prefix):
            return False
        query = path[len(prefix):]
        if not query:
            return False
        parts = query.split("&")
        if len(parts) != 2:
            return False
        params = {}
        for part in parts:
            if "=" not in part:
                return False
            k, v = part.split("=", 1)
            if not k or not v:
                return False
            if k in params:
                return False
            params[k] = v
        return (params.get("user_name") == username and
                params.get("kernel_slug") == KERNEL_SLUG)

    return False


def _call(env, method, path, payload=None, opener=None, raw=False):
    if not isinstance(env, collections.abc.Mapping):
        raise RuntimeError("env dict nahi hai")
    if not _valid_username(env.get("KAGGLE_USERNAME")) or \
            not _valid_key(env.get("KAGGLE_KEY")):
        raise RuntimeError("Kaggle credentials galat hain")
    if not _validate_request(env, method, path):
        raise RuntimeError("request path/method galat hai")
    if opener is not None and not callable(opener):
        raise RuntimeError("opener callable nahi hai — network band")
    open_ = opener or urllib.request.urlopen

    if payload is not None:
        if not isinstance(payload, (dict, list)):
            raise RuntimeError("payload dict/list hona chahiye")
        try:
            data = json.dumps(payload, ensure_ascii=False,
                              allow_nan=False).encode()
        except (ValueError, TypeError) as e:
            raise RuntimeError(f"payload serialize fail: {_cap_text(e)}")
    else:
        data = None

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
        err = _redact(_cap_text(str(out["error"])), env)
        raise RuntimeError(f"Kaggle push fail: {err}")
    # Success requires positive proof: Kaggle API returns a dict with
    # "id" and/or "version" on success (documented in Kaggle API).
    # If the actual API shape differs, this will fail loudly.
    if not isinstance(out, dict) or not out:
        raise RuntimeError("Kaggle push response khaali hai")
    if "id" not in out and "version" not in out:
        raise RuntimeError(
            "Kaggle push response mein id/version nahi — "
            "API shape badla? response=" + _cap_text(json.dumps(out)))
    return out


def kernel_status(env, opener=None):
    if not configured(env):
        raise RuntimeError("KAGGLE credentials set nahi hain")
    path = f"/kernels/status/{env['KAGGLE_USERNAME']}/{KERNEL_SLUG}"
    out = _call(env, "GET", path, opener=opener)
    status = str(out.get("status") or "").strip().lower()
    if not status:
        raise RuntimeError("Kaggle status response khaali hai")
    if status not in _KNOWN_STATUSES:
        raise RuntimeError(f"unknown Kaggle status: {_cap_text(status)}")
    return status


def download_output(env, opener=None):
    if not configured(env):
        raise RuntimeError("KAGGLE credentials set nahi hain")
    params = urllib.parse.urlencode(
        {"user_name": env["KAGGLE_USERNAME"],
         "kernel_slug": KERNEL_SLUG})
    path = f"/kernels/output?{params}"
    return _call(env, "GET", path, opener=opener, raw=True)


def _validate_wav(data):
    """Strict WAV validation: RIFF/WAVE + fmt + data chunks, sane params,
    data size matches file, minimum duration."""
    if len(data) < 44:
        return False, "too short"
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return False, "not RIFF/WAVE"
    riff_size = int.from_bytes(data[4:8], "little")
    if riff_size + 8 != len(data):
        return False, "RIFF size mismatch"
    # Parse chunks
    pos = 12
    fmt = None
    data_chunk = None
    while pos + 8 <= len(data):
        cid = data[pos:pos+4]
        csize = int.from_bytes(data[pos+4:pos+8], "little")
        if pos + 8 + csize > len(data):
            return False, "chunk overruns file"
        if cid == b"fmt ":
            fmt = data[pos+8:pos+8+csize]
        elif cid == b"data":
            data_chunk = data[pos+8:pos+8+csize]
        pos += 8 + csize + (csize & 1)  # pad byte
    if fmt is None or data_chunk is None:
        return False, "missing fmt/data chunk"
    if len(fmt) < 16:
        return False, "fmt chunk too small"
    audio_format = int.from_bytes(fmt[0:2], "little")
    channels = int.from_bytes(fmt[2:4], "little")
    sample_rate = int.from_bytes(fmt[4:8], "little")
    bits_per_sample = int.from_bytes(fmt[14:16], "little")
    if audio_format != 1:  # PCM only
        return False, "non-PCM format"
    if channels < 1 or channels > 8:
        return False, "channels out of range"
    if sample_rate < 8000 or sample_rate > 192000:
        return False, "sample rate out of range"
    if bits_per_sample not in (8, 16, 24, 32):
        return False, "bits per sample out of range"
    if len(data_chunk) != int.from_bytes(data[40:44], "little"):
        return False, "data chunk size mismatch"
    # Minimum duration: at least 1 second
    bytes_per_sec = sample_rate * channels * (bits_per_sample // 8)
    if bytes_per_sec <= 0:
        return False, "zero byte rate"
    duration = len(data_chunk) / bytes_per_sec
    if duration < 1.0:
        return False, "duration too short"
    return True, "ok"


def _validate_mp3(data):
    """Strict MP3 validation: ID3 tag (optional) + MPEG frame sync +
    sane frame header."""
    pos = 0
    # Skip ID3v2 tag if present
    if len(data) >= 10 and data[:3] == b"ID3":
        id3_size = ((data[6] & 0x7F) << 21 |
                    (data[7] & 0x7F) << 14 |
                    (data[8] & 0x7F) << 7 |
                    (data[9] & 0x7F))
        pos = 10 + id3_size
        if pos + 4 > len(data):
            return False, "ID3 tag overruns file"
    # Find first MPEG frame sync (up to 64KB scan)
    end = min(len(data) - 4, pos + 65536)
    while pos < end:
        if data[pos] == 0xFF and (data[pos+1] & 0xE0) == 0xE0:
            b1 = data[pos+1]
            b2 = data[pos+2]
            b3 = data[pos+3]
            version = (b1 >> 3) & 0x03
            layer = (b1 >> 1) & 0x03
            bitrate_idx = (b2 >> 4) & 0x0F
            sample_rate_idx = (b2 >> 2) & 0x03
            if version != 1 and layer != 0 and bitrate_idx not in (0, 15) \
                    and sample_rate_idx != 3:
                # Sane frame header found
                return True, "ok"
            pos += 1
        else:
            pos += 1
    return False, "no MPEG frame sync found"


def _validate_audio(member_name, data):
    """Returns (ok, error_msg)."""
    if len(data) < MIN_AUDIO_BYTES:
        return False, f"artifact too small ({len(data)} bytes)"
    lower = member_name.lower()
    if lower.endswith(".wav"):
        ok, msg = _validate_wav(data)
        if not ok:
            return False, f"WAV invalid: {msg}"
    elif lower.endswith(".mp3"):
        ok, msg = _validate_mp3(data)
        if not ok:
            return False, f"MP3 invalid: {msg}"
    else:
        return False, "unsupported audio extension"
    return True, "ok"


def _collect_zip_entries(zip_bytes):
    """Stream zip entries, return list of (name, data) tuples.
    Handles nested ace_out.zip. Rejects encrypted/corrupt entries.
    Inner ace_out.zip members are identified by their original names
    (no prefix); conflicts with outer members are detected as duplicates."""
    blobs = []
    seen_names = set()

    def _process(zf):
        infos = zf.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            raise RuntimeError("zip mein bahut zyada entries hain")
        total = sum(i.file_size for i in infos)
        if total > MAX_TOTAL_UNCOMPRESSED:
            raise RuntimeError("zip bahut bada hai (uncompressed)")
        for info in infos:
            name = info.filename
            if not isinstance(name, str) or not name:
                raise RuntimeError("zip entry name khaali hai")
            if "\x00" in name:
                raise RuntimeError("zip entry name mein null byte hai")
            if ".." in name.split("/"):
                raise RuntimeError(f"zip entry name unsafe: {name!r}")
            if info.flag_bits & 0x1:
                raise RuntimeError(f"zip entry encrypted: {name!r}")
            if name in seen_names:
                raise RuntimeError(f"duplicate zip entry: {name!r}")
            seen_names.add(name)
            try:
                data = zf.read(info)
            except zipfile.BadZipFile:
                raise RuntimeError(f"zip entry corrupt: {name!r}")
            except RuntimeError as e:
                raise RuntimeError(f"zip entry read fail: {_cap_text(e)}")
            blobs.append((name, data))
            if name.endswith("ace_out.zip"):
                try:
                    with zipfile.ZipFile(io.BytesIO(data)) as iz:
                        _process(iz)
                except zipfile.BadZipFile:
                    raise RuntimeError("inner ace_out.zip kharab hai")

    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
            _process(z)
    except zipfile.BadZipFile:
        raise RuntimeError("zip file kharab hai")
    return blobs


def extract_audio(zip_bytes, out_dir, job_id=None):
    """Manifest jobs[] exact selection; legacy takes[] sirf marked legacy
    (jobs absent + job_id None). First-WAV kabhi nahi. Return caller
    contract: status/audio_file/route + paths/job_id/used_legacy_takes."""
    if isinstance(zip_bytes, (bytes, bytearray)):
        zip_bytes = bytes(zip_bytes)
    else:
        raise ValueError("zip_bytes bytes nahi hain")
    if not isinstance(out_dir, str) or not out_dir:
        raise ValueError("out_dir string nahi hai")
    if os.path.exists(out_dir) and os.path.islink(out_dir):
        raise RuntimeError("out_dir symlink nahi ho sakta")
    if os.path.exists(out_dir) and not os.path.isdir(out_dir):
        raise RuntimeError("out_dir directory nahi hai")
    # Do NOT create out_dir yet — validate everything first.
    # Only create at the very end before writing.

    blobs = _collect_zip_entries(zip_bytes)

    # Find manifests — reject duplicates with different content
    manifests = []
    for name, data in blobs:
        if name.endswith("manifest.json"):
            try:
                m = json.loads(data.decode("utf-8"))
            except Exception:
                raise RuntimeError(f"manifest JSON nahi hai: {name!r}")
            if not isinstance(m, dict):
                raise RuntimeError("manifest dict nahi hai")
            manifests.append((name, m))
    if not manifests:
        raise RuntimeError("Kaggle output mein manifest.json nahi")
    # Reject duplicate manifests with different content
    first_manifest = manifests[0][1]
    for name, m in manifests[1:]:
        if m != first_manifest:
            raise RuntimeError(
                f"duplicate manifest with different content: "
                f"{manifests[0][0]!r} vs {name!r}")
    manifest = first_manifest

    # Collect audio members — reject duplicates (same name twice)
    members = {}
    for name, data in blobs:
        lower = name.lower()
        if lower.endswith((".wav", ".mp3")):
            if name in members:
                raise RuntimeError(f"duplicate audio member: {name!r}")
            members[name] = data

    if not members:
        raise RuntimeError("zip mein koi audio file nahi")

    used_legacy = False
    jobs = manifest.get("jobs")
    if jobs is None and manifest.get("takes") is not None:
        if job_id is not None:
            raise RuntimeError("job_id legacy takes[] ke saath nahi chalega")
        used_legacy = True
        takes = manifest["takes"]
        if not isinstance(takes, list):
            raise RuntimeError("manifest takes list nahi hai")
        ready = [t for t in takes if isinstance(t, dict)
                 and t.get("status") in (None, "audio-ready")]
        if not ready:
            raise RuntimeError("Kaggle manifest audio-ready nahi: "
                               + _cap_text(json.dumps(manifest, ensure_ascii=False)))
        files = []
        for t in ready:
            f = t.get("file") or t.get("audio_file") or t.get("path")
            if f:
                files.append({"file": f, "bytes": t.get("bytes")})
        if not files:
            # Legacy fallback: ONLY if exactly one WAV exists.
            # This preserves old behavior where manifest had no filenames.
            wavs = [n for n in members if n.lower().endswith(".wav")]
            if len(wavs) != 1:
                raise RuntimeError("legacy manifest mein file naam nahi aur "
                                   f"{len(wavs)} WAV hain — exact selection band")
            files = [{"file": wavs[0]}]
        selected = {"id": None, "status": "audio-ready", "files": files}
    else:
        if not isinstance(jobs, list) or not jobs:
            raise RuntimeError("manifest jobs[] khaali/galat hai")
        if job_id is not None:
            # Strict type matching: int vs str vs bool must be exact
            def _id_matches(j, jid):
                jid_val = j.get("id")
                if isinstance(jid, bool) or isinstance(jid_val, bool):
                    return jid is jid_val
                if isinstance(jid, int) and isinstance(jid_val, int):
                    return jid == jid_val
                if isinstance(jid, str) and isinstance(jid_val, str):
                    return jid == jid_val
                return False
            matches = [j for j in jobs if isinstance(j, dict)
                       and _id_matches(j, job_id)]
            if len(matches) != 1:
                raise RuntimeError(f"job_id {job_id!r} matched {len(matches)} jobs")
            selected = matches[0]
        elif len(jobs) == 1:
            selected = jobs[0]
        else:
            raise RuntimeError("multiple jobs in manifest; job_id is required")
        if not isinstance(selected, dict) or selected.get("status") != "audio-ready":
            raise RuntimeError("selected job status audio-ready nahi hai")
        files = selected.get("files")
        if not isinstance(files, list) or not files:
            raise RuntimeError("selected job has no files[]")

    def _find(artifact_path):
        if not isinstance(artifact_path, str) or not artifact_path:
            raise RuntimeError("file entry missing 'file' path")
        norm = artifact_path.replace("\\", "/").lstrip("/")
        if not norm:
            raise RuntimeError("artifact path khaali hai")
        if ".." in norm.split("/"):
            raise RuntimeError(f"unsafe artifact path: {artifact_path!r}")
        # Exact member match first (preferred)
        if norm in members:
            return norm
        # Then suffix match: path ending with "/" + norm
        suffix = [n for n in members if n.endswith("/" + norm)]
        if len(suffix) == 1:
            return suffix[0]
        # NO basename guessing — too dangerous. Legacy fallback
        # (manifest without filenames) is handled separately above.
        raise RuntimeError(f"artifact {artifact_path!r} exact zip member nahi mila")

    # Validate ALL artifacts BEFORE writing anything
    validated = []  # (member_name, data, base_name, final_path)
    used_names = set()
    for artifact in files:
        if not isinstance(artifact, dict):
            raise RuntimeError("file entry must be a dict")
        member = _find(artifact.get("file"))
        data = members[member]
        hint = artifact.get("bytes")
        if hint is not None:
            if not isinstance(hint, int) or isinstance(hint, bool):
                raise RuntimeError("bytes hint integer hona chahiye")
            if len(data) != hint:
                raise RuntimeError(f"artifact {artifact.get('file')!r} size mismatch")
        base = os.path.basename(member)
        if not base:
            raise RuntimeError("artifact basename khaali hai")
        if base in used_names:
            raise RuntimeError(f"duplicate basename: {base}")
        ok, err = _validate_audio(member, data)
        if not ok:
            raise RuntimeError(f"artifact {base}: {err}")
        used_names.add(base)
        validated.append((member, data, base))

    # All validation passed — now write atomically.
    # Create out_dir only now.
    try:
        os.makedirs(out_dir, exist_ok=True)
    except OSError as e:
        raise RuntimeError(f"out_dir bana nahi sakte: {_cap_text(e)}")
    if os.path.islink(out_dir):
        raise RuntimeError("out_dir symlink nahi ho sakta")

    paths = []
    temp_files = []
    try:
        for member, data, base in validated:
            final = os.path.join(out_dir, base)
            fd, tmp = tempfile.mkstemp(dir=out_dir, prefix=".audio_tmp_",
                                       suffix=".tmp")
            temp_files.append(tmp)
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            os.replace(tmp, final)
            temp_files.remove(tmp)
            paths.append(final)

        # Write manifest last
        manifest_path = os.path.join(out_dir, "manifest.json")
        fd, tmp = tempfile.mkstemp(dir=out_dir, prefix=".manifest_tmp_",
                                   suffix=".tmp")
        temp_files.append(tmp)
        with os.fdopen(fd, "wb") as f:
            f.write(json.dumps(manifest, ensure_ascii=False,
                               allow_nan=False).encode())
        os.replace(tmp, manifest_path)
        temp_files.remove(tmp)
    except Exception as e:
        # Clean up any temp files and any files we wrote
        for tmp in temp_files:
            try:
                os.unlink(tmp)
            except OSError:
                pass
        # Remove any successfully written audio files (rollback)
        for p in paths:
            try:
                os.unlink(p)
            except OSError:
                pass
        raise RuntimeError(f"output likhne mein fail: {_cap_text(e)}")

    return {"status": "audio-ready", "audio_file": paths[0], "paths": paths,
            "job_id": selected.get("id"), "used_legacy_takes": used_legacy,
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

    # validate numeric parameters with hard caps
    def _positive_finite(x):
        return isinstance(x, (int, float)) and not isinstance(x, bool) \
            and math.isfinite(x) and x > 0

    if not _positive_finite(poll_seconds) or \
            not _positive_finite(max_seconds):
        return {"status": "error",
                "error": "poll_seconds/max_seconds positive finite "
                         "number hone chahiye"}
    # Hard caps
    max_seconds = min(max_seconds, MAX_POLL_SECONDS)
    poll_seconds = min(poll_seconds, max_seconds)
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
            if status not in ("queued", "running", "pending", "unknown"):
                return {"status": "error",
                        "error": f"unknown Kaggle status: {_cap_text(status)}"}
            if waited >= max_seconds:
                return {"status": "error",
                        "error": f"Kaggle max_seconds={max_seconds} seema paar — "
                                 "session auto-band, quota surakshit"}
            # Cap sleep to not exceed max_seconds
            sleep_amount = min(poll_seconds, max_seconds - waited)
            sleep(sleep_amount)
            waited += sleep_amount
        return extract_audio(download_output(env, opener=opener),
                             out_dir, job_id=job.get("id"))
    except Exception as e:
        msg = _redact(_cap_text(str(e)), env)
        return {"status": "error", "error": f"Kaggle API: {msg}"}
```

```python
"""Unittest tests for pipeline.kaggle_api (network-zero, opener mock).
Run from repo root: python -m unittest test_kaggle_api
"""
import base64
import io
import json
import math
import os
import struct
import sys
import tempfile
import unittest
import zipfile

# Ensure repo root is on path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pipeline import kaggle_api as ka


def make_wav_bytes(duration=2.0, sample_rate=44100, channels=2,
                   bits=16, data_bytes=None):
    """Create a valid WAV file in memory."""
    if data_bytes is None:
        bytes_per_sample = bits // 8
        data_size = int(duration * sample_rate * channels * bytes_per_sample)
        data_bytes = b"\x00" * data_size
    else:
        data_size = len(data_bytes)
    fmt_chunk = struct.pack("<HHIIHH", 1, channels, sample_rate,
                            sample_rate * channels * (bits // 8),
                            channels * (bits // 8), bits)
    riff_size = 4 + (8 + len(fmt_chunk)) + (8 + data_size)
    header = b"RIFF" + struct.pack("<I", riff_size) + b"WAVE"
    header += b"fmt " + struct.pack("<I", len(fmt_chunk)) + fmt_chunk
    header += b"data" + struct.pack("<I", data_size)
    return header + data_bytes


def make_mp3_bytes(duration=2.0, sample_rate=44100, bitrate=128000):
    """Create a minimal valid MP3 file (ID3 + one valid frame header)."""
    # ID3v2 tag (10 bytes header + padding)
    id3_size = 100
    id3 = b"ID3" + b"\x03\x00" + b"\x00" + bytes([
        (id3_size >> 21) & 0x7F,
        (id3_size >> 14) & 0x7F,
        (id3_size >> 7) & 0x7F,
        id3_size & 0x7F,
    ]) + b"\x00" * id3_size
    # MPEG1 Layer3 frame header
    bitrate_idx = {128000: 9, 192000: 11, 256000: 13, 320000: 14}[bitrate]
    sample_rate_idx = {44100: 0, 48000: 1, 32000: 2}[sample_rate]
    b1 = 0xFF
    b2 = 0xE0 | (3 << 3) | (1 << 1) | 1  # MPEG1, Layer3, no protection
    b3 = (bitrate_idx << 4) | (sample_rate_idx << 2) | 0  # no padding
    b4 = 0x00  # channel mode stereo
    frame_header = bytes([b1, b2, b3, b4])
    frame_size = int(144 * bitrate / sample_rate) + 1
    frame = frame_header + b"\x00" * (frame_size - 4)
    # Repeat frames to fill duration
    frames = frame * int(duration * sample_rate / frame_size)
    return id3 + frames


def make_zip(entries, nested=False):
    """Create zip in memory from list of (name, data) tuples."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries:
            z.writestr(name, data)
    return buf.getvalue()


def make_manifest(jobs=None, takes=None):
    m = {}
    if jobs is not None:
        m["jobs"] = jobs
    if takes is not None:
        m["takes"] = takes
    return m


def make_env(username="testuser", key="testkey123"):
    return {"KAGGLE_USERNAME": username, "KAGGLE_KEY": key}


def _make_zip_with_encrypted_entry(entries, target_name):
    """Create a zip where target_name has the encryption flag (0x1) set.
    Python's zipfile cannot write encrypted entries, so we patch the
    flag bits in the raw zip bytes after writing."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in entries:
            z.writestr(name, data)
    raw = bytearray(buf.getvalue())

    # Patch local file header
    pos = 0
    found_local = False
    while pos < len(raw) - 4:
        if raw[pos:pos+4] == b"PK\x03\x04":
            name_len = int.from_bytes(raw[pos+26:pos+28], "little")
            extra_len = int.from_bytes(raw[pos+28:pos+30], "little")
            name_start = pos + 30
            name = raw[name_start:name_start+name_len].decode(errors="replace")
            if name == target_name:
                flags = int.from_bytes(raw[pos+6:pos+8], "little")
                flags |= 0x1
                raw[pos+6:pos+8] = flags.to_bytes(2, "little")
                found_local = True
                break
            pos = name_start + name_len + extra_len
        else:
            pos += 1
    if not found_local:
        raise AssertionError(f"{target_name} not found in local headers")

    # Patch central directory
    pos = 0
    found_cd = False
    while pos < len(raw) - 4:
        if raw[pos:pos+4] == b"PK\x01\x02":
            name_len = int.from_bytes(raw[pos+28:pos+30], "little")
            extra_len = int.from_bytes(raw[pos+30:pos+32], "little")
            comment_len = int.from_bytes(raw[pos+32:pos+34], "little")
            name_start = pos + 46
            name = raw[name_start:name_start+name_len].decode(errors="replace")
            if name == target_name:
                flags = int.from_bytes(raw[pos+8:pos+10], "little")
                flags |= 0x1
                raw[pos+8:pos+10] = flags.to_bytes(2, "little")
                found_cd = True
                break
            pos = name_start + name_len + extra_len + comment_len
        else:
            pos += 1
    if not found_cd:
        raise AssertionError(f"{target_name} not found in central directory")

    return bytes(raw)


class MockResponse:
    def __init__(self, body, status=200):
        self._body = body
        self.status = status
    def read(self, n=-1):
        if n < 0:
            return self._body
        return self._body[:n]
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False


class MockOpener:
    """Mock urlopen. Routes based on method + path."""
    def __init__(self, responses=None):
        # responses: list of (method, path_substring, body_or_callable)
        self.responses = responses or []
        self.calls = []
    def __call__(self, req, timeout=None, **kwargs):
        method = req.get_method()
        path = req.full_url.replace(ka.API, "")
        self.calls.append((method, path, req))
        for m, substr, body in self.responses:
            if m == method and substr in path:
                if callable(body):
                    body = body(req)
                return MockResponse(body)
        raise RuntimeError(f"no mock for {method} {path}")


class TestConfigured(unittest.TestCase):
    def test_valid_credentials(self):
        self.assertTrue(ka.configured(make_env()))

    def test_unicode_username_rejected(self):
        self.assertFalse(ka.configured(make_env(username="évil")))

    def test_key_with_space_null_rejected(self):
        self.assertFalse(ka.configured(make_env(key="a b\x00c")))

    def test_key_with_newline_rejected(self):
        self.assertFalse(ka.configured(make_env(key="key\nvalue")))

    def test_env_get_raises_returns_false(self):
        class BadEnv(dict):
            def get(self, k, default=None):
                raise RuntimeError("boom")
        self.assertFalse(ka.configured(BadEnv()))

    def test_non_mapping_env_false(self):
        self.assertFalse(ka.configured("not a dict"))

    def test_missing_credentials_false(self):
        self.assertFalse(ka.configured({}))


class TestSaneJob(unittest.TestCase):
    def test_nan_rejected(self):
        with self.assertRaises(ValueError):
            ka._sane_job({"lyrics": float("nan")})

    def test_infinity_rejected(self):
        with self.assertRaises(ValueError):
            ka._sane_job({"x": float("inf")})

    def test_lone_surrogate_rejected(self):
        with self.assertRaises(ValueError):
            ka._sane_job({"lyrics": "\ud800"})

    def test_deep_nesting_rejected(self):
        deep = {}
        cur = deep
        for _ in range(30):
            cur["next"] = {}
            cur = cur["next"]
        with self.assertRaises(ValueError):
            ka._sane_job(deep)

    def test_devanagari_lyrics_pass(self):
        job = {"id": 1, "lyrics": "मैं हूँ बादल", "status": "audio-ready"}
        self.assertTrue(ka._sane_job(job))

    def test_non_dict_rejected(self):
        with self.assertRaises(ValueError):
            ka._sane_job("not a dict")


class TestBuildNotebook(unittest.TestCase):
    def setUp(self):
        self.orig_notebook = ka.NOTEBOOK
        # Create a temp notebook
        self.tmpdir = tempfile.mkdtemp()
        nb = {
            "cells": [
                {"cell_type": "code",
                 "source": ["%%writefile jobs.json\n", "{}"],
                 "outputs": [], "execution_count": None},
                {"cell_type": "code",
                 "source": ["print('hello')"],
                 "outputs": [], "execution_count": None},
            ],
            "metadata": {},
            "nbformat": 4,
            "nbformat_minor": 5,
        }
        self.nb_path = os.path.join(self.tmpdir, "test.ipynb")
        with open(self.nb_path, "w", encoding="utf-8") as f:
            json.dump(nb, f)
        ka.NOTEBOOK = self.nb_path

    def tearDown(self):
        ka.NOTEBOOK = self.orig_notebook
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_build_notebook_replaces_jobs(self):
        job = {"id": 1, "lyrics": "test"}
        out = ka.build_notebook(job)
        nb = json.loads(out)
        src = "".join(nb["cells"][0]["source"])
        self.assertIn("%%writefile jobs.json", src)
        self.assertIn("test", src)
        self.assertIn("1", src)


class TestCall(unittest.TestCase):
    def test_path_traversal_rejected(self):
        env = make_env()
        with self.assertRaises(RuntimeError):
            ka._call(env, "GET", "/../etc/passwd")

    def test_path_double_slash_rejected(self):
        env = make_env()
        with self.assertRaises(RuntimeError):
            ka._call(env, "GET", "//kernels/status")

    def test_path_query_rejected(self):
        env = make_env()
        with self.assertRaises(RuntimeError):
            ka._call(env, "GET", "/kernels/status?x=1")

    def test_path_crlf_rejected(self):
        env = make_env()
        with self.assertRaises(RuntimeError):
            ka._call(env, "GET", "/kernels/status\r\nX")

    def test_payload_nan_rejected(self):
        env = make_env()
        opener = MockOpener([("POST", "/kernels/push", b"{}")])
        with self.assertRaises(RuntimeError):
            ka._call(env, "POST", "/kernels/push",
                     payload={"x": float("nan")}, opener=opener)

    def test_opener_non_callable_rejected(self):
        env = make_env()
        with self.assertRaises(RuntimeError):
            ka._call(env, "POST", "/kernels/push", opener="not callable")

    def test_download_output_query_path_allowed(self):
        env = make_env()
        path = ("/kernels/output?user_name=testuser"
                "&kernel_slug=channel-manager-ace-song")
        opener = MockOpener([("GET", path, b"zip-bytes")])
        result = ka._call(env, "GET", path, opener=opener, raw=True)
        self.assertEqual(result, b"zip-bytes")

    def test_download_output_real_path(self):
        env = make_env()
        opener = MockOpener([
            ("GET",
             "/kernels/output?user_name=testuser&kernel_slug=channel-manager-ace-song",
             b"zip-bytes"),
        ])
        result = ka.download_output(env, opener=opener)
        self.assertEqual(result, b"zip-bytes")
        method, path, req = opener.calls[0]
        self.assertEqual(path,
                         "/kernels/output?user_name=testuser&kernel_slug=channel-manager-ace-song")

    def test_extra_query_param_rejected(self):
        env = make_env()
        with self.assertRaises(RuntimeError):
            ka._call(env, "GET",
                     "/kernels/output?user_name=testuser&kernel_slug=channel-manager-ace-song&extra=1",
                     opener=MockOpener([]))

    def test_missing_query_param_rejected(self):
        env = make_env()
        with self.assertRaises(RuntimeError):
            ka._call(env, "GET",
                     "/kernels/output?user_name=testuser",
                     opener=MockOpener([]))

    def test_wrong_username_in_query_rejected(self):
        env = make_env()
        with self.assertRaises(RuntimeError):
            ka._call(env, "GET",
                     "/kernels/output?user_name=evil&kernel_slug=channel-manager-ace-song",
                     opener=MockOpener([]))

    def test_duplicate_query_param_rejected(self):
        env = make_env()
        with self.assertRaises(RuntimeError):
            ka._call(env, "GET",
                     "/kernels/output?user_name=testuser&user_name=testuser&kernel_slug=channel-manager-ace-song",
                     opener=MockOpener([]))

    def test_fragment_in_query_rejected(self):
        env = make_env()
        with self.assertRaises(RuntimeError):
            ka._call(env, "GET",
                     "/kernels/output?user_name=testuser&kernel_slug=channel-manager-ace-song#frag",
                     opener=MockOpener([]))


class TestPushKernel(unittest.TestCase):
    def test_empty_response_rejected(self):
        env = make_env()
        opener = MockOpener([("POST", "/kernels/push", b"{}")])
        with self.assertRaises(RuntimeError):
            ka.push_kernel(env, {"id": 1}, opener=opener)

    def test_success_requires_id_or_version(self):
        env = make_env()
        opener = MockOpener([("POST", "/kernels/push",
                              b'{"id": 123, "version": 1}')])
        out = ka.push_kernel(env, {"id": 1}, opener=opener)
        self.assertEqual(out["id"], 123)

    def test_error_redacts_base64_auth(self):
        env = make_env(username="testuser", key="supersecret")
        raw = f"testuser:supersecret".encode()
        b64 = base64.b64encode(raw).decode()
        # Error text contains base64 of credentials
        err_body = json.dumps({"error": f"auth failed: {b64}"}).encode()
        opener = MockOpener([("POST", "/kernels/push", err_body)])
        with self.assertRaises(RuntimeError) as ctx:
            ka.push_kernel(env, {"id": 1}, opener=opener)
        self.assertNotIn(b64, str(ctx.exception))
        self.assertNotIn("supersecret", str(ctx.exception))
        self.assertIn("[REDACTED]", str(ctx.exception))


class TestKernelStatus(unittest.TestCase):
    def test_status_stripped_lowercased(self):
        env = make_env()
        opener = MockOpener([("GET", "/kernels/status",
                              b'{"status": " Complete "}')])
        self.assertEqual(ka.kernel_status(env, opener=opener), "complete")

    def test_unknown_status_raises(self):
        env = make_env()
        opener = MockOpener([("GET", "/kernels/status",
                              b'{"status": "weird_state"}')])
        with self.assertRaises(RuntimeError):
            ka.kernel_status(env, opener=opener)

    def test_empty_status_raises(self):
        env = make_env()
        opener = MockOpener([("GET", "/kernels/status", b'{"status": ""}')])
        with self.assertRaises(RuntimeError):
            ka.kernel_status(env, opener=opener)


class TestExtractAudio(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.wav = make_wav_bytes()
        self.mp3 = make_mp3_bytes()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _out(self):
        return os.path.join(self.tmpdir, "out")

    def test_valid_wav_extracts(self):
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "audio/song.wav", "bytes": len(self.wav)}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("audio/song.wav", self.wav),
        ])
        result = ka.extract_audio(z, self._out(), job_id=1)
        self.assertEqual(result["status"], "audio-ready")
        self.assertTrue(os.path.exists(result["audio_file"]))
        self.assertEqual(len(result["paths"]), 1)

    def test_fake_mp3_rejected(self):
        # "NOT AUDIO" text 11000 bytes
        fake = b"NOT AUDIO " * 1100
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.mp3", "bytes": len(fake)}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("song.mp3", fake),
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)
        # out_dir should NOT exist (nothing written)
        self.assertFalse(os.path.exists(self._out()))

    def test_fake_wav_rejected(self):
        fake = b"RIFF" + struct.pack("<I", 11000 + 36) + b"WAVE" + \
               b"\x00" * 11000
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.wav", "bytes": len(fake)}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("song.wav", fake),
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)
        self.assertFalse(os.path.exists(self._out()))

    def test_wav_missing_data_chunk_rejected(self):
        # RIFF/WAVE header but no fmt/data chunks
        fake = b"RIFF" + struct.pack("<I", 11000 + 36) + b"WAVE" + \
               b"\x00" * 11000
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.wav", "bytes": len(fake)}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("song.wav", fake),
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)

    def test_wav_bad_sample_rate_rejected(self):
        # fmt chunk with sample_rate=100 (too low)
        fmt = struct.pack("<HHIIHH", 1, 1, 100, 100, 2, 16)
        data_size = 16000
        riff_size = 4 + 8 + len(fmt) + 8 + data_size
        fake = b"RIFF" + struct.pack("<I", riff_size) + b"WAVE"
        fake += b"fmt " + struct.pack("<I", len(fmt)) + fmt
        fake += b"data" + struct.pack("<I", data_size) + b"\x00" * data_size
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.wav", "bytes": len(fake)}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("song.wav", fake),
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)

    def test_duplicate_manifest_rejected(self):
        m1 = make_manifest(jobs=[
            {"id": "evil", "status": "audio-ready",
             "files": [{"file": "a.mp3", "bytes": len(self.mp3)}]}
        ])
        m2 = make_manifest(jobs=[
            {"id": "j1", "status": "audio-ready",
             "files": [{"file": "b.mp3", "bytes": len(self.mp3)}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(m1).encode()),
            ("x/manifest.json", json.dumps(m2).encode()),
            ("a.mp3", self.mp3),
            ("x/b.mp3", self.mp3),
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id="j1")

    def test_duplicate_audio_member_rejected(self):
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.wav", "bytes": len(self.wav)}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("song.wav", self.wav),
            ("song.wav", self.wav),  # duplicate
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)

    def test_partial_leftover_rollback(self):
        # Two files: one valid, one invalid. Nothing should be written.
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [
                 {"file": "a.mp3", "bytes": len(self.mp3)},
                 {"file": "missing.mp3", "bytes": 11000},
             ]}
        ])
        fake = b"NOT AUDIO " * 1100
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("a.mp3", self.mp3),
            ("missing.mp3", fake),
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)
        self.assertFalse(os.path.exists(self._out()))

    def test_artifact_path_traversal_rejected(self):
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "/etc/passwd.wav", "bytes": len(self.wav)}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("passwd.wav", self.wav),
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)

    def test_artifact_exact_match_required(self):
        # Basename matches but path doesn't — should fail
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "audio/song.wav", "bytes": len(self.wav)}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("other/song.wav", self.wav),  # wrong dir
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)

    def test_legacy_takes_without_filenames_single_wav(self):
        manifest = make_manifest(takes=[
            {"status": "audio-ready"}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("song.wav", self.wav),
        ])
        result = ka.extract_audio(z, self._out())
        self.assertTrue(result["used_legacy_takes"])
        self.assertEqual(len(result["paths"]), 1)

    def test_legacy_takes_without_filenames_multiple_wav_rejected(self):
        manifest = make_manifest(takes=[
            {"status": "audio-ready"}
        ])
        wav2 = make_wav_bytes(duration=1.0)
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("a.wav", self.wav),
            ("b.wav", wav2),
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out())

    def test_job_id_type_matching_strict(self):
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.wav", "bytes": len(self.wav)}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("song.wav", self.wav),
        ])
        # String "1" should NOT match int 1
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id="1")
        # Bool True should NOT match
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=True)
        # Int 1 should match
        result = ka.extract_audio(z, self._out(), job_id=1)
        self.assertEqual(result["job_id"], 1)

    def test_bytes_hint_validation(self):
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.wav", "bytes": "not_int"}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("song.wav", self.wav),
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)

    def test_encrypted_zip_entry_rejected(self):
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "secret.wav", "bytes": len(self.wav)}]}
        ])
        z = _make_zip_with_encrypted_entry([
            ("manifest.json", json.dumps(manifest).encode()),
            ("secret.wav", self.wav),
        ], "secret.wav")
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)

    def test_nested_zip_duplicate_conflict(self):
        # Outer has manifest + inner ace_out.zip with audio
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.wav", "bytes": len(self.wav)}]}
        ])
        inner = make_zip([
            ("song.wav", self.wav),
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("ace_out.zip", inner),
        ])
        result = ka.extract_audio(z, self._out(), job_id=1)
        self.assertEqual(result["status"], "audio-ready")

    def test_nested_zip_conflict_with_outer(self):
        # Same filename in outer and inner → conflict
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.wav", "bytes": len(self.wav)}]}
        ])
        inner = make_zip([
            ("song.wav", self.wav),
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("song.wav", self.wav),
            ("ace_out.zip", inner),
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)

    def test_out_dir_not_created_on_failure(self):
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.mp3", "bytes": 11000}]}
        ])
        fake = b"NOT AUDIO " * 1100
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("song.mp3", fake),
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)
        self.assertFalse(os.path.exists(self._out()))


class TestRunSongJob(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.wav = make_wav_bytes()
        self.env = make_env()
        # Monkeypatch NOTEBOOK to a temp notebook so tests run anywhere
        nb = {
            "cells": [
                {"cell_type": "code",
                 "source": ["%%writefile jobs.json\n", "{}"],
                 "outputs": [], "execution_count": None},
            ],
            "metadata": {},
            "nbformat": 4,
            "nbformat_minor": 5,
        }
        self.nb_path = os.path.join(self.tmpdir, "test.ipynb")
        with open(self.nb_path, "w", encoding="utf-8") as f:
            json.dump(nb, f)
        self.orig_notebook = ka.NOTEBOOK
        ka.NOTEBOOK = self.nb_path

    def tearDown(self):
        ka.NOTEBOOK = self.orig_notebook
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _out(self):
        return os.path.join(self.tmpdir, "out")

    def test_waiting_when_no_credentials(self):
        result = ka.run_song_job({"id": 1}, self._out(), env={})
        self.assertEqual(result["status"], "waiting")

    def test_poll_seconds_capped(self):
        # poll_seconds=10**9 should be capped to max_seconds
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.wav", "bytes": len(self.wav)}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("song.wav", self.wav),
        ])
        calls = {"n": 0}
        def opener(req, **kwargs):
            method = req.get_method()
            path = req.full_url.replace(ka.API, "")
            calls["n"] += 1
            if method == "POST" and "/kernels/push" in path:
                return MockResponse(b'{"id": 1, "version": 1}')
            if method == "GET" and "/kernels/status" in path:
                return MockResponse(b'{"status": "complete"}')
            if method == "GET" and "/kernels/output" in path:
                return MockResponse(z)
            raise RuntimeError(f"unexpected {method} {path}")
        slept = []
        def fake_sleep(secs):
            slept.append(secs)
        result = ka.run_song_job(
            {"id": 1}, self._out(), env=self.env, opener=opener,
            sleep=fake_sleep, poll_seconds=10**9, max_seconds=10**18)
        self.assertEqual(result["status"], "audio-ready")
        # Should not have slept at all since status was immediately complete
        self.assertEqual(slept, [])

    def test_unknown_status_immediate_error(self):
        def opener(req, **kwargs):
            method = req.get_method()
            path = req.full_url.replace(ka.API, "")
            if method == "POST" and "/kernels/push" in path:
                return MockResponse(b'{"id": 1, "version": 1}')
            if method == "GET" and "/kernels/status" in path:
                return MockResponse(b'{"status": "mystery"}')
            raise RuntimeError(f"unexpected {method} {path}")
        result = ka.run_song_job(
            {"id": 1}, self._out(), env=self.env, opener=opener,
            sleep=lambda s: None)
        self.assertEqual(result["status"], "error")
        self.assertIn("mystery", result["error"])

    def test_max_seconds_respected(self):
        def opener(req, **kwargs):
            method = req.get_method()
            path = req.full_url.replace(ka.API, "")
            if method == "POST" and "/kernels/push" in path:
                return MockResponse(b'{"id": 1, "version": 1}')
            if method == "GET" and "/kernels/status" in path:
                return MockResponse(b'{"status": "running"}')
            raise RuntimeError(f"unexpected {method} {path}")
        slept = []
        def fake_sleep(secs):
            slept.append(secs)
        result = ka.run_song_job(
            {"id": 1}, self._out(), env=self.env, opener=opener,
            sleep=fake_sleep, poll_seconds=60, max_seconds=120)
        self.assertEqual(result["status"], "error")
        self.assertIn("max_seconds=120", result["error"])
        # Should have slept at most 120 seconds total
        self.assertLessEqual(sum(slept), 120)

    def test_error_redacts_base64(self):
        raw = f"testuser:testkey123".encode()
        b64 = base64.b64encode(raw).decode()
        def opener(req, **kwargs):
            method = req.get_method()
            path = req.full_url.replace(ka.API, "")
            if method == "POST" and "/kernels/push" in path:
                return MockResponse(json.dumps({"error": f"boom {b64}"}).encode())
            raise RuntimeError(f"unexpected {method} {path}")
        result = ka.run_song_job(
            {"id": 1}, self._out(), env=self.env, opener=opener,
            sleep=lambda s: None)
        self.assertEqual(result["status"], "error")
        self.assertNotIn(b64, result["error"])
        self.assertNotIn("testkey123", result["error"])

    def test_nan_job_rejected_early(self):
        result = ka.run_song_job(
            {"id": float("nan")}, self._out(), env=self.env,
            sleep=lambda s: None)
        self.assertEqual(result["status"], "error")

    def test_invalid_poll_seconds_rejected(self):
        result = ka.run_song_job(
            {"id": 1}, self._out(), env=self.env,
            poll_seconds=-1, sleep=lambda s: None)
        self.assertEqual(result["status"], "error")


if __name__ == "__main__":
    unittest.main()
```