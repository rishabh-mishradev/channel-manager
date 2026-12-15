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
    if not isinstance(env, collections.abc.Mapping):
        return False
    u = env.get("KAGGLE_USERNAME")
    k = env.get("KAGGLE_KEY")
    return _valid_username(u) and _valid_key(k)


def _auth(env):
    if not isinstance(env, collections.abc.Mapping):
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
    if not isinstance(env, collections.abc.Mapping):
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
    os.makedirs(out_dir, exist_ok=True)
    if os.path.islink(out_dir):
        raise RuntimeError("out_dir symlink nahi ho sakta")

    blobs = []  # (name, data) outer + inner ace_out.zip
    def _collect(zf):
        infos = zf.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            raise RuntimeError("zip mein bahut zyada entries hain")
        if sum(i.file_size for i in infos) > MAX_TOTAL_UNCOMPRESSED:
            raise RuntimeError("zip bahut bada hai (uncompressed)")
        for info in infos:
            name = info.filename
            if not isinstance(name, str) or not name:
                continue
            if "\x00" in name:
                raise RuntimeError("zip entry name mein null byte hai")
            blobs.append((name, zf.read(info)))
    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
            _collect(z)
            for name, data in list(blobs):
                if name.endswith("ace_out.zip"):
                    with zipfile.ZipFile(io.BytesIO(data)) as iz:
                        _collect(iz)
                    break
    except zipfile.BadZipFile:
        raise RuntimeError("zip file kharab hai")

    manifest = None
    members = {}
    for name, data in blobs:
        if name.endswith("manifest.json"):
            try:
                manifest = json.loads(data.decode("utf-8"))
            except Exception:
                raise RuntimeError("manifest JSON nahi hai")
        elif name.lower().endswith((".wav", ".mp3")):
            members.setdefault(name, data)
    if not isinstance(manifest, dict):
        raise RuntimeError("Kaggle output mein manifest.json nahi")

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
            # Purana asal manifest file naam nahi deta tha: sirf ek WAV
            # ho tabhi wahi, zyada hon toh first-WAV guess band.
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
            matches = [j for j in jobs if isinstance(j, dict)
                       and str(j.get("id")) == str(job_id)]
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
        if ".." in norm.split("/"):
            raise RuntimeError(f"unsafe artifact path: {artifact_path!r}")
        if norm in members:
            return norm
        suffix = [n for n in members if n.endswith("/" + norm)]
        if len(suffix) == 1:
            return suffix[0]
        base = os.path.basename(norm)
        cands = [n for n in members if os.path.basename(n) == base]
        if len(cands) == 1:
            return cands[0]
        raise RuntimeError(f"artifact {artifact_path!r} exact zip member nahi mila")

    paths, used_names = [], set()
    for artifact in files:
        if not isinstance(artifact, dict):
            raise RuntimeError("file entry must be a dict")
        member = _find(artifact.get("file"))
        data = members[member]
        hint = artifact.get("bytes")
        if hint is not None and len(data) != hint:
            raise RuntimeError(f"artifact {artifact.get('file')!r} size mismatch")
        base = os.path.basename(member)
        if base in used_names:
            raise RuntimeError(f"duplicate basename: {base}")
        if len(data) <= 10000:
            raise RuntimeError(f"artifact {base} too small")
        if member.lower().endswith(".wav") and not (
                data[:4] == b"RIFF" and data[8:12] == b"WAVE"):
            raise RuntimeError(f"artifact {base} RIFF/WAVE nahi hai")
        final = os.path.join(out_dir, base)
        fd, tmp = tempfile.mkstemp(dir=out_dir, prefix=".wav_tmp_", suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            os.replace(tmp, final)
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise RuntimeError("WAV likhne mein fail")
        used_names.add(base)
        paths.append(final)

    manifest_path = os.path.join(out_dir, "manifest.json")
    fd, tmp = tempfile.mkstemp(dir=out_dir, prefix=".manifest_tmp_", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(json.dumps(manifest, ensure_ascii=False).encode())
        os.replace(tmp, manifest_path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise RuntimeError("manifest likhne mein fail")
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
                             out_dir, job_id=job.get("id"))
    except Exception as e:
        # redact secrets from exception text
        msg = _cap_text(str(e))
        for secret in (env.get("KAGGLE_KEY"), env.get("KAGGLE_USERNAME")):
            if secret:
                msg = msg.replace(str(secret), "[REDACTED]")
        return {"status": "error", "error": f"Kaggle API: {msg}"}
