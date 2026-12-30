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
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import tempfile

API = "https://www.kaggle.com/api/v1"
# Official SDK (kaggle 2.2.5/kagglesdk) prod RPC base. Push www par
# chalta hai; status/output RPC www par 404 de toh isi par fallback.
API_RPC_FALLBACK = "https://api.kaggle.com/v1"
KERNEL_SLUG = "channel-manager-ace-song"
# Asal status/output raasta REST GET nahi hai: GET
# /kernels/status/<user>/<slug> live mein HTTP 404 HTML home page
# deta hai (16 Dec version 8 push success ke baad). Official SDK
# POST RPC use karta hai:
#   kernels.KernelsApiService/GetKernelSessionStatus
#   kernels.KernelsApiService/ListKernelSessionOutput
# body {userName, kernelSlug, versionLabel:"v<N>"}.
STATUS_RPC_PATH = "/kernels.KernelsApiService/GetKernelSessionStatus"
OUTPUT_RPC_PATH = "/kernels.KernelsApiService/ListKernelSessionOutput"
# Signed output URL sirf in hosts se, bina Authorization header ke.
# 16 Dec live: gaana 17 min chala, output signed URL host
# www.kaggleusercontent.com tha — allowlist mein na hone se download
# ruka, gaana haath se gaya. Exact host hi joda hai, wildcard nahi
# (Mercury audit: *.kaggleusercontent.com zyada khula hoga).
_SIGNED_URL_HOSTS = ("storage.googleapis.com",
                     "www.kaggleusercontent.com")
# Output mein model/cache ki sainkadon files hoti hain (16 Dec live:
# gaana queued->running gaya, phir 200-file cap par fail). Cap sirf
# WANTED files (ace_out.zip/manifest/audio) par hai, kul list par
# nahi — selective scan, baaki ignore. Page cap metadata scan ki
# seema hai.
_MAX_WANTED_FILES = 20
_MAX_OUTPUT_PAGES = 50
NOTEBOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "ace_kaggle", "ace_kaggle.ipynb")

MAX_RAW_RESPONSE = 64 * 1024 * 1024  # 64 MB
# Output-pipe jaanch 28 Dec: signed ace_out.zip par 64MB cap
# best-of batch ko maar sakta tha — 8 take x 76s s16 stereo
# 48kHz WAV ~117MB raw, deflate ke baad bhi ~100MB. Sahi gaana
# "output file bahut badi hai" par gum hota. Signed download
# (allowlisted host, auth header nahi) ki alag seema 256MB;
# uncompressed kul cap 500MB barkarar, API raw cap waisa hi.
MAX_SIGNED_DOWNLOAD = 256 * 1024 * 1024  # 256 MB
MAX_JSON_RESPONSE = 2 * 1024 * 1024  # 2 MB
MAX_JOB_JSON = 200_000
# Repaint job mein asal gaana src_audio_b64 bankar jaata hai
# (<=700KB mp3 -> <=~933k base64 akshar). Sirf usi job ko
# itni chhoot, hard ceiling ke saath — aam job ki seema wahi.
MAX_REPAINT_JOB_JSON = 1_200_000
MAX_JOB_DEPTH = 20
MAX_ZIP_ENTRIES = 1000
MAX_TOTAL_UNCOMPRESSED = 500 * 1024 * 1024  # 500 MB
MAX_POLL_SECONDS = 2100  # C20: notebook timeout 2250s ke andar
# Run #89 jad: queued (kabhi start hi nahi) aur running ek hi
# 2100s budget khaate the — dono attempt 35-35 min queue mein,
# fallback ne bachaya. Queued ko chhota budget, running ko
# poora max_seconds. Env KAGGLE_QUEUE_MAX_SECONDS se badal
# sakte ho, hard cap 900 (typo se 2100 wapas na khule).
QUEUE_MAX_SECONDS = 600
QUEUE_HARD_CAP_SECONDS = 900
# Guarantee-C (28 Dec): queue-dead yaad PER-KERNEL hai (username+
# slug) — ek account/kernel ki mari queue doosre account ke push
# ko nahi rokegi, aur check-existing ke baad hi push roka jayega
# (maujooda kernel baad mein complete ho gaya ho toh uska output
# queue-dead yaad ke peeche chhupna nahi chahiye).
_QUEUE_DEAD = {}  # kernel_key -> (until_monotonic, version)


def _kernel_key(env):
    user = ""
    if isinstance(env, collections.abc.Mapping):
        user = str(env.get("KAGGLE_USERNAME") or "").strip().lower()
    return f"{user or 'unknown'}/{KERNEL_SLUG}"


def _reset_queue_dead():
    _QUEUE_DEAD.clear()


def _mark_queue_dead(kernel_version=None, ttl=3600.0, env=None):
    _QUEUE_DEAD[_kernel_key(env)] = (
        time.monotonic() + ttl, kernel_version)


def _queue_dead_entry(env):
    """(active, version) is kernel ke liye; bypass env par band."""
    if isinstance(env, collections.abc.Mapping) and str(
            env.get("KAGGLE_QUEUE_DEAD_BYPASS") or ""
    ).strip().lower() in ("1", "true", "yes"):
        return False, None
    until, version = _QUEUE_DEAD.get(_kernel_key(env), (0.0, None))
    return time.monotonic() < until, version


def _queue_dead_active(env):
    return _queue_dead_entry(env)[0]
MIN_AUDIO_BYTES = 10000
_MAX_ERROR_ECHO = 300
_VALID_ASCII = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")

# Kaggle kernel status strings (documented in Kaggle API docs)
_KNOWN_STATUSES = frozenset({
    "complete", "completed", "error", "cancelled", "canceled",
    "queued", "running", "pending", "waiting", "unknown",
    "cancel_requested", "cancel_acknowledged", "new_script",
})
# KernelWorkerStatus enum (kagglesdk): JSON mein naam ya number,
# dono aa sakte hain — dono pakdo.
_STATUS_BY_ENUM = {0: "queued", 1: "running", 2: "complete",
                   3: "error", 4: "cancel_requested",
                   5: "cancel_acknowledged", 6: "new_script"}
# Non-terminal: GPU/session ka intezaar ya asal run — poll jaari rakho,
# har poll log mein dikhe (16 Dec: chup-chaap 45 min poll + step kill
# par log mein kuch nahi tha, asal haal masked tha).
_NON_TERMINAL_STATUSES = frozenset({
    "queued", "running", "pending", "waiting", "unknown",
    "cancel_requested", "new_script",
})
# Guarantee-C (28 Dec): seen_running sirf "running" naam par tha —
# Kaggle/SDK roop badle (in_progress/executing/started...) toh
# chalta kernel queued samajh kar queue-budget par kaat diya jata
# aur queue-dead bhi lag jata tha. Naam canonical roop mein badlo,
# phir started kasauti ek jagah. cancel_requested bhi started hai
# (session tha tabhi cancel maanga gaya) — queue-dead nahi lagega.
_STATUS_ALIASES = {
    "in_progress": "running", "in-progress": "running",
    "inprogress": "running", "executing": "running",
    "started": "running", "processing": "running",
    "active": "running", "run": "running",
    "kernel_running": "running", "session_running": "running",
    "in_queue": "queued", "in-queue": "queued", "queue": "queued",
    "scheduled": "queued", "created": "queued",
    "succeeded": "complete", "success": "complete",
    "finished": "complete", "done": "complete",
    "failed": "error", "failure": "error",
}
_STARTED_STATUSES = frozenset({"running", "cancel_requested"})


def _is_started_status(status):
    return status in _STARTED_STATUSES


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
        pass  # C49:PARSE-GUARD
    return msg


def _sane_job(job):
    if not isinstance(job, dict):
        raise ValueError("job dict hona chahiye")
    # Iterative walk: NaN/Infinity, lone surrogates, depth — recursion
    # se pehle depth pakda jata hai (gehra nesting RecursionError nahi).
    stack = [(job, 0)]
    while stack:
        v, depth = stack.pop()
        if depth > MAX_JOB_DEPTH:
            raise ValueError("job nesting bahut deep hai")
        if isinstance(v, float):
            if not math.isfinite(v):
                raise ValueError("job mein NaN/Infinity nahi ho sakta")
        elif isinstance(v, str):
            for ch in v:
                if 0xD800 <= ord(ch) <= 0xDFFF:
                    raise ValueError("job mein surrogate pair nahi ho sakta")
        elif isinstance(v, dict):
            for key, x in v.items():
                stack.append((key, depth + 1))
                stack.append((x, depth + 1))
        elif isinstance(v, list):
            for x in v:
                stack.append((x, depth + 1))
    try:
        s = json.dumps(job, ensure_ascii=False, allow_nan=False)
    except (ValueError, TypeError) as e:
        raise ValueError(f"job serialize nahi hua: {_cap_text(e)}")
    _cap = MAX_JOB_JSON
    if job.get("task_type") == "repaint" and isinstance(
            job.get("src_audio_b64"), str) and len(
            job["src_audio_b64"]) <= 1_000_000:
        _cap = MAX_REPAINT_JOB_JSON
    if len(s) > _cap:
        raise ValueError("job bahut bada hai")
    return True


def build_notebook(job, env=None):
    """Repo notebook ki copy, jobs cell is job ke lyrics se badla hua.
    Configured model-cache dataset ko mount path se jodo; baaki cells
    (script, generation, zip, AUTO-BAND) waisi ki waisi."""
    _batch = job.get("batch_jobs") if isinstance(job, dict) else None
    if isinstance(_batch, list) and _batch:
        for _j in _batch:
            _sane_job(_j)
        _all_jobs = list(_batch)
    else:
        _sane_job(job)
        _all_jobs = [job]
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

    # Repaint best-of-3 mein src audio har job mein dohrane se
    # notebook 3 guna phool jata — ek hi shared src upar rakho,
    # kernel load_jobs use har repaint job mein jod dega.
    _jobs_out = [dict(j) if isinstance(j, dict) else j
                 for j in _all_jobs]
    _shared_src = None
    for _j in _jobs_out:
        if isinstance(_j, dict) and _j.get("task_type") == \
                "repaint" and _j.get("src_audio_b64"):
            if _shared_src is None:
                _shared_src = {
                    "b64": _j["src_audio_b64"],
                    "sha256": _j.get("src_audio_sha256")}
            if _j["src_audio_b64"] == _shared_src["b64"]:
                _j.pop("src_audio_b64", None)
    _jobs_doc = {"jobs": _jobs_out}
    if _shared_src is not None:
        _jobs_doc["src_audio"] = _shared_src
    jobs_src = "%%writefile jobs.json\n" + json.dumps(
        _jobs_doc, ensure_ascii=False, allow_nan=False)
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
    resolved_env = _env_or_default(env)
    sources = dataset_data_sources(resolved_env)
    require_cache = (
        isinstance(resolved_env, collections.abc.Mapping)
        and str(
            resolved_env.get("ACE_REQUIRE_MODEL_CACHE") or ""
        ).strip().lower() == "true")
    if sources or require_cache:
        setup_lines = ["import os\n"]
    else:
        setup_lines = []
    if sources:
        dataset_name = sources[0].split("/", 1)[1]
        cache_dir = "/kaggle/input/" + dataset_name
        setup_lines.extend([
            f"ACE_MODEL_CACHE_DIR = {json.dumps(cache_dir)}\n",
            "if not os.path.isdir(ACE_MODEL_CACHE_DIR):\n",
            "    raise RuntimeError('configured ACE model-cache dataset "
            "mount missing; refusing 9-10GB redownload')\n",
            "os.environ['ACE_MODEL_CACHE_DIR'] = ACE_MODEL_CACHE_DIR\n",
            "print('ACE model cache dataset attached')\n"])
    if require_cache:
        setup_lines.append("os.environ['ACE_REQUIRE_MODEL_CACHE'] = 'true'\n")
    if setup_lines:
        setup = "".join(setup_lines)
        index = next(
            i for i, cell in enumerate(cells)
            if isinstance(cell, dict)
            and cell.get("cell_type") == "code"
            and isinstance(cell.get("source"), list)
            and "".join(str(x) for x in cell["source"])
            == jobs_src)
        cells.insert(index + 1, {
            "cell_type": "code", "execution_count": None,
            "metadata": {}, "outputs": [],
            "source": setup.splitlines(keepends=True)})
    try:
        return json.dumps(nb, ensure_ascii=False, allow_nan=False)
    except Exception as e:
        raise ValueError(f"notebook serialize fail: {_cap_text(e)}")


def _validate_request(env, method, path):
    """Allowlist: exactly teen asal Kaggle routes, sab POST.

    - POST /kernels/push
    - POST /kernels.KernelsApiService/GetKernelSessionStatus
    - POST /kernels.KernelsApiService/ListKernelSessionOutput

    Purana GET /kernels/status/<user>/<slug> aur GET
    /kernels/output?... asal API mein hai hi nahi — live mein
    404 HTML home page mila (16 Dec, version 8). Query/fragment/
    CRLF/".." sab band.
    """
    if not isinstance(path, str) or not path:
        return False
    if not path.startswith("/"):
        return False
    if any(c in path for c in ("\r", "\n", "\x00", "?", "#")):
        return False
    if ".." in path:
        return False
    if not _valid_username(env.get("KAGGLE_USERNAME")):
        return False
    if method != "POST":
        return False
    return path in ("/kernels/push", STATUS_RPC_PATH, OUTPUT_RPC_PATH)

def _call(env, method, path, payload=None, opener=None, raw=False,
          base=None):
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

    if base is not None and base not in (API, API_RPC_FALLBACK):
        raise RuntimeError("request base galat hai")
    req = urllib.request.Request(
        (base or API) + path, data=data, method=method,
        headers={"Authorization": _auth(env),
                 "Content-Type": "application/json"})

    limit = MAX_RAW_RESPONSE if raw else MAX_JSON_RESPONSE
    try:
        with open_(req, timeout=120) as resp:
            body = resp.read(limit + 1)
    except urllib.error.HTTPError as e:
        # Kaggle ki asal wajah body mein hoti hai (GPU quota khatm,
        # phone verify nahi, slug takraav) — pehle sirf "HTTP Error
        # 403" dikhta tha aur wajah masked thi (16 Dec nightly #26:
        # "kaggle: error", jad pata hi nahi chali). Body ka chhota
        # hissa redacted karke error mein rakho.
        detail = ""
        try:
            detail = e.read(2048).decode("utf-8", "replace").strip()
        except Exception:
            detail = ""
        msg = f"HTTP {e.code}"
        if detail:
            msg += ": " + _cap_text(detail, 400)
        raise RuntimeError(_redact(msg, env))
    except Exception as e:
        raise RuntimeError("network error: " + _redact(_cap_text(e), env))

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


def dataset_data_sources(env):
    """Batch26 lane A: ACE model dataset cache (opt-in).

    Env ACE_MODEL_DATASET_SLUG set ho tabhi dataset source judta hai;
    set na ho toh [] — purana raasta (notebook khud download karega),
    auto-band bilkul waisa hi. Slug asal Kaggle dataset slug form
    "owner/dataset-name" hai (string list). Mercury draft ka
    {datasetId, datasetVersionId} object form asal API se verify nahi
    hua — reject, invent nahi kiya. Set par galat form ho toh
    fail-closed RuntimeError (chup-chaap purana raasta nahi, typo
    chhupna nahi chahiye; nakli gaana bhi nahi). Ye secret nahi hai.
    build_notebook() mounted dataset root ko ACE_MODEL_CACHE_DIR se jodta
    hai; ace_kaggle_generate cache completeness verify karke checkpoint
    directories symlink karta hai. Managed workflow ka require-cache flag
    absent cache par fail-fast karta hai."""
    env = _env_or_default(env)
    if not isinstance(env, collections.abc.Mapping):
        return []
    try:
        slug = env.get("ACE_MODEL_DATASET_SLUG")
    except Exception:
        return []
    if slug is None or (isinstance(slug, str) and not slug.strip()):
        return []
    if not isinstance(slug, str):
        raise RuntimeError("ACE_MODEL_DATASET_SLUG string hona chahiye")
    slug = slug.strip()
    parts = slug.split("/")
    if len(parts) != 2 or not all(
            part and all(ch in _VALID_ASCII for ch in part)
            for part in parts):
        raise RuntimeError(
            "ACE_MODEL_DATASET_SLUG 'owner/dataset-name' form mein "
            "hona chahiye")
    return [slug]


def push_kernel(env, job, opener=None):
    """Notebook Kaggle par bhej kar run shuru karo (GPU T4, internet)."""
    _sane_job(job)
    if not configured(env):
        raise RuntimeError("KAGGLE credentials set nahi hain")
    payload = {
        "slug": f"{env['KAGGLE_USERNAME']}/{KERNEL_SLUG}",
        "newTitle": "Channel Manager ACE Song",
        "text": build_notebook(job, env=env),
        "language": "python", "kernelType": "notebook",
        "isPrivate": True, "enableGpu": True, "enableInternet": True,
        "datasetDataSources": dataset_data_sources(env),
        "competitionDataSources": [],
        "kernelDataSources": [], "categoryIds": [],
    }
    out = _call(env, "POST", "/kernels/push", payload, opener=opener)
    if not isinstance(out, dict) or not out:
        raise RuntimeError("Kaggle push response khaali hai")
    if out.get("error"):
        err = _redact(_cap_text(str(out["error"])), env)
        raise RuntimeError(f"Kaggle push fail: {err}")
    # Success ka positive saboot chahiye. Asal Kaggle push response
    # (16 Dec 2026 live): {"versionNumber": 7, "error": ""} — error
    # khaali matlab success, aur version "versionNumber" mein aata
    # hai, "version"/"id" mein nahi. Purana parser sirf id/version
    # dhoondhta tha, isliye safal push (kernel version 7 ban gaya,
    # run shuru) ko fail maan liya gaya aur gaana wahi ruk gaya —
    # quota jala, output kabhi check hi nahi hua. Ab teeno shape
    # chalte hain; khaali error akela saboot NAHI hai.
    if push_version(out) is None and not _push_id(out):
        raise RuntimeError(
            "Kaggle push response mein versionNumber/version/id ka "
            "sahi saboot nahi — API shape badla? response="
            + _cap_text(_redact(json.dumps(out), env)))
    return out


def push_version(out):
    """Push response se kernel version number (int > 0) ya None.
    Asal shape versionNumber hai; purana version bhi chalta hai.
    Bool/float-fraction/0/negative saboot nahi hain."""
    if not isinstance(out, dict):
        return None
    for key in ("versionNumber", "version"):
        v = out.get(key)
        if isinstance(v, bool):
            continue
        if isinstance(v, int) and v > 0:
            return v
        if isinstance(v, str) and v.strip().isdigit() \
                and int(v.strip()) > 0:
            return int(v.strip())
    return None


def _push_id(out):
    v = out.get("id") if isinstance(out, dict) else None
    if isinstance(v, bool):
        return False
    if isinstance(v, int):
        return v > 0
    return isinstance(v, str) and bool(v.strip())


def _rpc_payload(env, version=None, page_token=None):
    payload = {"userName": env["KAGGLE_USERNAME"],
               "kernelSlug": KERNEL_SLUG}
    if version is not None:
        # API versionLabel "v<N>" maangta hai, bare number par 404
        # (official kaggle CLI _kernel_version_label).
        if isinstance(version, bool) or not isinstance(version, int) \
                or version <= 0:
            raise RuntimeError("kernel version positive int hona chahiye")
        payload["versionLabel"] = f"v{version}"
    if page_token:
        payload["pageToken"] = page_token
    return payload


def _rpc_call(env, path, payload, opener=None):
    """RPC POST www par; 404 mile toh official SDK base
    api.kaggle.com/v1 par ek baar fallback. Dono par 404 = asal
    error saaf dikhega, HTML home page status nahi banega."""
    try:
        return _call(env, "POST", path, payload, opener=opener)
    except RuntimeError as e:
        if not str(e).startswith("HTTP 404"):
            raise
        return _call(env, "POST", path, payload, opener=opener,
                     base=API_RPC_FALLBACK)


def kernel_status_detail(env, opener=None, version=None):
    """Status + asal detail (failureMessage). RPC raasta hai,
    purana GET path 404 HTML deta tha. Status naam ya enum
    number dono chalega."""
    if not configured(env):
        raise RuntimeError("KAGGLE credentials set nahi hain")
    out = _rpc_call(env, STATUS_RPC_PATH,
                    _rpc_payload(env, version=version), opener=opener)
    if not isinstance(out, dict):
        raise RuntimeError("Kaggle status response dict nahi hai")
    # Kaggle's proto3 RPC omits default enum QUEUED=0 and the empty
    # failureMessage field. Only failureMessage is authoritative when
    # status itself is absent; generic wrapper message/error fields must
    # not turn an otherwise pollable response into a terminal failure.
    failure_detail = ""
    for key in ("failureMessage", "failure_message"):
        val = out.get(key)
        if isinstance(val, str) and val.strip():
            failure_detail = _redact(_cap_text(val.strip(), 500), env)
            break
    diagnostic_detail = ""
    for key in ("message", "error"):
        val = out.get(key)
        if isinstance(val, str) and val.strip():
            diagnostic_detail = _redact(_cap_text(val.strip(), 500), env)
            break
    raw_status = out.get("status")
    inferred_default = False
    if isinstance(raw_status, bool):
        status = ""
    elif isinstance(raw_status, int):
        status = _STATUS_BY_ENUM.get(raw_status, "")
        if not status:
            raise RuntimeError(
                f"unknown Kaggle status: {raw_status}")
    else:
        status = str(raw_status or "").strip().lower()
        # Enum naam kabhi KernelWorkerStatus.COMPLETE roop mein
        status = status.rsplit(".", 1)[-1]
        status = _STATUS_ALIASES.get(status, status)
    if not status:
        # Missing status + missing failureMessage is proto3 default
        # QUEUED, even if a generic message/error field exists. Keep
        # polling until an explicit status or a real failureMessage.
        inferred_default = True
        status = "error" if failure_detail else "queued"
        detail = failure_detail
    else:
        # For explicit terminal statuses preserve the best provider
        # diagnostic, preferring the structured failureMessage.
        detail = failure_detail or diagnostic_detail
    if status not in _KNOWN_STATUSES:
        raise RuntimeError(f"unknown Kaggle status: {_cap_text(status)}")
    if status == "cancel_acknowledged":
        status = "cancelled"
    return {"status": status, "detail": detail,
            "inferred_default": inferred_default}


def kernel_status(env, opener=None, version=None):
    return kernel_status_detail(env, opener=opener,
                                version=version)["status"]


def _download_signed(url, opener=None):
    """Signed output URL se file — Authorization header KABHI nahi
    (credential leak band), sirf https + allowlisted host, size cap.
    Redirect opener par nirbhar hai; host jaanch pehle hoti hai."""
    if not isinstance(url, str) or not url:
        raise RuntimeError("output file url khaali hai")
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    try:
        port = parsed.port
    except ValueError:
        port = -1
    if parsed.scheme != "https" or parsed.username or parsed.password \
            or port not in (None, 443) or not (
            host in _SIGNED_URL_HOSTS or host.endswith(".kaggle.com")
            or host == "kaggle.com"):
        raise RuntimeError(
            f"output signed url host allowlist mein nahi: {host!r}")
    if opener is not None and not callable(opener):
        raise RuntimeError("opener callable nahi hai — network band")
    open_ = opener or urllib.request.urlopen
    req = urllib.request.Request(url, method="GET")
    try:
        with open_(req, timeout=300) as resp:
            body = resp.read(MAX_SIGNED_DOWNLOAD + 1)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: output download fail")
    except Exception as e:
        raise RuntimeError("network error: " + _cap_text(e))
    if len(body) > MAX_SIGNED_DOWNLOAD:
        raise RuntimeError("output file bahut badi hai")
    return body


def download_output(env, opener=None, version=None):
    """ListKernelSessionOutput RPC se files list, phir signed URL
    se download. Return zip bytes (extract_audio ka purana
    contract): ace_out.zip mile toh wahi seedha; warna
    manifest.json + audio files ka zip bana kar. Cap breach par
    hard fail — aadha gaana ready kabhi nahi."""
    if not configured(env):
        raise RuntimeError("KAGGLE credentials set nahi hain")
    # Selective scan: output mein model/cache ki sainkadon files
    # hoti hain — kul count par cap fail gaana maar deta tha (16 Dec
    # live). Sirf wanted collect karo, baaki ignore; ace_out.zip
    # milte hi turant download, aage scan band.
    wanted = []
    seen = set()
    skipped = 0
    scanned = 0
    overflow = False
    page_token = None
    pages_done = False
    notebook_log_tail = ""
    for _page in range(_MAX_OUTPUT_PAGES):
        payload = _rpc_payload(env, version=version,
                               page_token=page_token)
        payload["pageSize"] = 100
        out = _rpc_call(env, OUTPUT_RPC_PATH, payload, opener=opener)
        if not isinstance(out, dict):
            raise RuntimeError("Kaggle output response dict nahi hai")
        # Kaggle ListKernelSessionOutput also returns the notebook session
        # log. Preserve its tail: when a completed kernel has zero output
        # files, this is the only place the actual notebook traceback lives.
        raw_log = out.get("log")
        if isinstance(raw_log, str) and raw_log.strip():
            notebook_log_tail = _redact(raw_log[-1800:].strip(), env)
        elif raw_log:
            notebook_log_tail = _redact(
                _cap_text(json.dumps(raw_log, ensure_ascii=False), 1800), env)
        page_files = out.get("files") or []
        if not isinstance(page_files, list):
            raise RuntimeError("Kaggle output files list nahi hai")
        for item in page_files:
            scanned += 1
            if not isinstance(item, dict):
                skipped += 1
                continue
            name = item.get("fileName") or item.get("file_name") or ""
            url = item.get("url") or ""
            if not isinstance(name, str) or not name or "\x00" in name:
                skipped += 1
                continue
            norm = name.replace("\\", "/").lstrip("/")
            is_ace = (norm == "ace_out.zip"
                      or norm.endswith("/ace_out.zip"))
            is_wanted = (is_ace or norm.endswith("manifest.json")
                         or norm.lower().endswith((".wav", ".mp3")))
            if not is_wanted:
                skipped += 1
                continue
            if ".." in norm.split("/"):
                raise RuntimeError(f"output fileName unsafe: {name!r}")
            if is_ace:
                # ace_out.zip hi poora packet hai (manifest+audio
                # andar) — sirf wahi download, baaki quota bachaao.
                print(f"[kaggle] output scan: {scanned} files, "
                      f"{skipped} skip, ace_out.zip mila")
                return _download_signed(url, opener=opener)
            if norm in seen:
                raise RuntimeError(f"duplicate output file: {norm!r}")
            seen.add(norm)
            if len(wanted) >= _MAX_WANTED_FILES:
                # Wanted overflow par scan jaari — ace_out.zip aage
                # mil sakta hai, wahi asal packet hai.
                overflow = True
                continue
            wanted.append((norm, url))
        page_token = out.get("nextPageToken") or out.get("next_page_token")
        if not page_token:
            pages_done = True
            break
    print(f"[kaggle] output scan: {scanned} files, {skipped} skip, "
          f"{len(wanted)} wanted")
    if not wanted:
        detail = (
            "Kaggle output mein ace_out.zip/manifest.json nahi "
            f"({scanned} files scan, {skipped} skip"
            + ("" if pages_done else ", pagination cap khatm") + ")")
        if notebook_log_tail:
            detail += " | Kaggle notebook log (tail): " + notebook_log_tail
        raise RuntimeError(detail)
    if overflow:
        raise RuntimeError(
            f"wanted output files cap ({_MAX_WANTED_FILES}) se "
            "zyada — hard fail")
    if not any(n.endswith("manifest.json") for n, _ in wanted):
        raise RuntimeError(
            "Kaggle output mein ace_out.zip/manifest.json nahi: "
            + ", ".join(n for n, _ in wanted[:10]))
    buf = io.BytesIO()
    total = 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for norm, url in wanted:
            data = _download_signed(url, opener=opener)
            total += len(data)
            if total > MAX_SIGNED_DOWNLOAD:
                raise RuntimeError("output kul size cap se bada — hard fail")
            z.writestr(norm, data)
    return buf.getvalue()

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
            if fmt is not None:
                return False, "duplicate fmt chunk"
            fmt = data[pos+8:pos+8+csize]
        elif cid == b"data":
            if data_chunk is not None:
                return False, "duplicate data chunk"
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
    if audio_format == 0xFFFE and len(fmt) >= 40:  # WAVE_FORMAT_EXTENSIBLE
        audio_format = int.from_bytes(fmt[24:26], "little")
    if audio_format not in (1, 3):  # PCM ya IEEE float
        return False, "non-PCM format"
    if channels < 1 or channels > 8:
        return False, "channels out of range"
    if sample_rate < 8000 or sample_rate > 192000:
        return False, "sample rate out of range"
    if bits_per_sample not in (8, 16, 24, 32):
        return False, "bits per sample out of range"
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
    budget = {"entries": 0, "bytes": 0}

    def _process(zf, depth=0):
        if depth > 2:
            raise RuntimeError("ace_out.zip nesting bahut gehri hai")
        infos = zf.infolist()
        budget["entries"] += len(infos)
        budget["bytes"] += sum(i.file_size for i in infos)
        if budget["entries"] > MAX_ZIP_ENTRIES:
            raise RuntimeError("zip mein bahut zyada entries hain")
        if budget["bytes"] > MAX_TOTAL_UNCOMPRESSED:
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
                        _process(iz, depth + 1)
                except zipfile.BadZipFile:
                    raise RuntimeError("inner ace_out.zip kharab hai")

    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
            _process(z)
    except zipfile.BadZipFile:
        raise RuntimeError("zip file kharab hai")
    return blobs


def extract_audio(zip_bytes, out_dir, job_id=None,
                  expected_lyrics_sha256=None, expected_seed=None):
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
            _merr = selected.get("error") if isinstance(selected, dict) else None
            raise RuntimeError(
                "selected job status audio-ready nahi hai"
                + (f": {str(_merr)[:300]}" if _merr else ""))
        files = selected.get("files")
        if not isinstance(files, list) or not files:
            raise RuntimeError("selected job has no files[]")
        # C14: purana audio naye lyrics/seed par nahi uthega —
        # manifest ka lyrics-sha/seed expected se milna lazmi.
        if expected_lyrics_sha256 is not None and \
                selected.get("lyrics_sha256") != expected_lyrics_sha256:
            raise RuntimeError(
                "manifest lyrics_sha256 milan fail — purana audio "
                "naye lyrics par reject")
        if expected_seed is not None and \
                selected.get("seed") != expected_seed:
            raise RuntimeError(
                "manifest seed milan fail — purana audio reject")

    def _find(artifact_path, hint=None):
        if not isinstance(artifact_path, str) or not artifact_path:
            raise RuntimeError("file entry missing 'file' path")
        slashed = artifact_path.replace("\\", "/")
        norm = slashed.lstrip("/")
        if not norm:
            raise RuntimeError("artifact path khaali hai")
        if ".." in norm.split("/"):
            raise RuntimeError(f"unsafe artifact path: {artifact_path!r}")
        # Absolute path sirf jaane-pehchane ACE output root ke andar
        # manzoor hai (/etc/passwd.wav jaisa path kabhi nahi), aur
        # neeche wala dheela fallback bhi sirf usi par chalega —
        # relative galat-dir path par exact-match wali sakhti barkarar.
        ace_absolute = slashed.startswith(
            ("/kaggle/working/ace_out/", "/content/ace_out/"))
        if slashed.startswith("/") and not ace_absolute:
            raise RuntimeError(f"unsafe artifact path: {artifact_path!r}")
        # Live jad (16 Dec raat): gaana complete, ace_out.zip download
        # hua, par manifest mein Kaggle ka absolute path tha
        # (/kaggle/working/ace_out/<job>/x.wav) aur zip member chhota
        # (<job>/x.wav ya x.wav) — exact match fail, MP4 nahi bana.
        # Isliye fallback chain, har kadam par UNIQUE hona shart hai;
        # ambiguous ho toh hard fail, galat take kabhi nahi.
        if norm in members:
            return norm
        # Member manifest se lamba ho (ace_out/ prefix) — hamesha ok.
        suffix = [n for n in members if n.endswith("/" + norm)]
        if len(suffix) == 1:
            print(f"[kaggle] zip member suffix match: "
                  f"{artifact_path!r} -> {suffix[0]!r}")
            return suffix[0]
        if not ace_absolute:
            raise RuntimeError(
                f"artifact {artifact_path!r} exact zip member nahi mila")
        # Absolute Kaggle path, chhota member: member manifest ka
        # suffix ho toh wahi.
        suffix = [n for n in members if norm.endswith("/" + n)]
        if len(suffix) == 1:
            print(f"[kaggle] zip member suffix match: "
                  f"{artifact_path!r} -> {suffix[0]!r}")
            return suffix[0]
        base = norm.rsplit("/", 1)[-1]
        same_base = [n for n in members
                     if n.rsplit("/", 1)[-1] == base]
        if len(same_base) == 1:
            print(f"[kaggle] zip member basename match: "
                  f"{artifact_path!r} -> {same_base[0]!r}")
            return same_base[0]
        if len(same_base) > 1 and isinstance(hint, int) \
                and not isinstance(hint, bool):
            sized = [n for n in same_base if len(members[n]) == hint]
            if len(sized) == 1:
                print(f"[kaggle] zip member basename+bytes match: "
                      f"{artifact_path!r} -> {sized[0]!r}")
                return sized[0]
        # Aakhri raasta: zip mein kul ek hi wav hai toh wahi gaana
        # hai (bytes hint ki jaanch neeche phir bhi hogi).
        wavs = [n for n in members if n.lower().endswith(".wav")]
        if len(wavs) == 1 and base.lower().endswith(".wav"):
            print(f"[kaggle] zip mein ek hi wav, wahi uthaya: "
                  f"{artifact_path!r} -> {wavs[0]!r}")
            return wavs[0]
        raise RuntimeError(
            f"artifact {artifact_path!r} zip member nahi mila; "
            f"zip audio members: {sorted(members)[:20]!r}")

    # Validate ALL artifacts BEFORE writing anything
    validated = []  # (member_name, data, base_name, final_path)
    used_names = set()
    for artifact in files:
        if not isinstance(artifact, dict):
            raise RuntimeError("file entry must be a dict")
        member = _find(artifact.get("file"), artifact.get("bytes"))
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
        _fsha = artifact.get("sha256")
        if _fsha is not None:
            import hashlib as _hl14
            if _hl14.sha256(data).hexdigest() != str(_fsha).lower():
                raise RuntimeError(
                    f"artifact {base}: sha256 milan fail")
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
    backups = {}  # final -> backup path ya None (purani file na thi)
    try:
        for member, data, base in validated + [(None, None, "manifest.json")]:
            final = os.path.join(out_dir, base)
            if os.path.exists(final):
                fd, bak = tempfile.mkstemp(dir=out_dir,
                                           prefix=".audio_bak_", suffix=".tmp")
                with os.fdopen(fd, "wb") as bf, open(final, "rb") as sf:
                    bf.write(sf.read())
                backups[final] = bak
            else:
                backups[final] = None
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
                pass  # C49:CLEANUP
        # Rollback: nayi files hatao, purani backup se wapas rakho
        for final, bak in backups.items():
            try:
                if bak is not None:
                    os.replace(bak, final)
                elif final in paths or os.path.basename(final) == "manifest.json":
                    if os.path.exists(final):
                        os.unlink(final)
            except OSError:
                pass  # C49:CLEANUP
        raise RuntimeError(f"output likhne mein fail: {_cap_text(e)}")
    for bak in backups.values():
        if bak is not None:
            try:
                os.unlink(bak)
            except OSError:
                pass  # C49:CLEANUP

    return {"status": "audio-ready", "audio_file": paths[0], "paths": paths,
            "job_id": selected.get("id"), "used_legacy_takes": used_legacy,
            "route": "kaggle-api", "manifest": manifest,
            # C21: cache hit/miss summary tak sach pahunche.
            "model_cache": manifest.get("model_cache", "unknown"),
            "seed": selected.get("seed"),
            "lyrics_sha256": selected.get("lyrics_sha256")}


def _retry_readonly(fn, sleep, label, tries=3):
    """Status/download jaise read-only call par chhoti retry —
    ek network hiccup par poora gaana fail + HF quota jalna band.
    Push par KABHI nahi: push dobara = dusra run = dugna GPU quota.
    Backoff poll budget se alag hai, kul ~20s."""
    last = None
    for attempt in range(tries):
        try:
            return fn()
        except Exception as e:
            last = e
            # Pakki galti (unknown status, credentials) dobara try
            # karne se nahi sudhregi — sirf network/HTTP hiccup retry.
            if str(e).startswith(("unknown Kaggle status",
                                  "Kaggle status response",
                                  "Kaggle credentials",
                                  "request path")):
                raise
            if attempt + 1 < tries:
                wait = 5 * (attempt + 1)
                print(f"[kaggle] {label} try {attempt + 1} fail "
                      f"({_cap_text(str(e), 160)}) — {wait}s baad "
                      "dobara (read-only, quota nahi jalta)",
                      flush=True)
                sleep(wait)
    raise last


def _output_error_wajah(env, opener, sleep, version=None):
    """Kernel error par isi pushed version ke output/manifest se wajah nikaalo.
    Sirf wajah ke liye hai — is raaste se audio kabhi ready nahi hota.
    Na mile toh ''."""
    try:
        blobs = _collect_zip_entries(
            _retry_readonly(
                lambda: download_output(env, opener=opener, version=version),
                sleep, "output-download"))
    except Exception:
        return ""
    for name, data in blobs:
        if not name.endswith("manifest.json"):
            continue
        try:
            manifest = json.loads(data.decode("utf-8"))
        except Exception:
            continue
        if not isinstance(manifest, dict):
            continue
        if isinstance(manifest.get("error"), str) and \
                manifest["error"].strip():
            return _redact(_cap_text(manifest["error"].strip(), 400),
                           env)
        for entry in manifest.get("jobs") or []:
            if isinstance(entry, dict) and \
                    isinstance(entry.get("error"), str) and \
                    entry["error"].strip():
                return _redact(
                    _cap_text(entry["error"].strip(), 400), env)
    return ""


def check_existing_kernel_output(job_id, out_dir, env=None, opener=None,
                                 sleep=time.sleep, poll_seconds=60,
                                 max_seconds=2100, expected_version=None,
                                 batch_jobs=None,
                                 expected_lyrics_sha256=None):
    """Bina naya push kiye maujooda kernel run ka output check karo.

    16 Dec 2026: push asal mein safal tha (kernel version 7 ban gaya)
    par parser mismatch se code ne fail maan liya — run Kaggle par
    chalta raha, output kabhi download nahi hua. Ye raasta wahi
    output bina dusra push/GPU quota jalaye uthata hai: status poll,
    complete par output zip, extract_audio exact job_id match ke
    saath (manifest job id + audio jaanch — purana/galat gaana
    kabhi ready nahi hoga).

    Kaggle RPC version_label (v<N>) accept karta hai. Jab expected_version
    maloom ho, status aur output dono usi pushed version par pin karo;
    manifest job_id exact match doosri raksha hai.

    Return: audio-ready dict (extract_audio wala + reused_existing)
    ya {"status": "error", "existing_state": ...} jahan state hai
    mismatch (output is job ka nahi/corrupt), error (run fail),
    running_timeout (budget khatm, run ab bhi chal raha hai —
    is par dusra push MAT karo), network."""
    env = _env_or_default(env)
    if not configured(env):
        return {"status": "error", "existing_state": "network",
                "error": "KAGGLE credentials set nahi hain"}
    if not callable(sleep):
        return {"status": "error", "existing_state": "network",
                "error": "sleep callable nahi hai"}

    def _positive_finite(x):
        return isinstance(x, (int, float)) and not isinstance(x, bool) \
            and math.isfinite(x) and x > 0

    if not _positive_finite(poll_seconds) or \
            not _positive_finite(max_seconds):
        return {"status": "error", "existing_state": "network",
                "error": "poll_seconds/max_seconds positive finite "
                         "number hone chahiye"}
    max_seconds = min(max_seconds, MAX_POLL_SECONDS)
    _qraw = env.get("KAGGLE_QUEUE_MAX_SECONDS") if isinstance(
        env, collections.abc.Mapping) else None
    try:
        queue_max = min(float(_qraw), float(QUEUE_HARD_CAP_SECONDS)) \
            if _qraw not in (None, "") else float(QUEUE_MAX_SECONDS)
        if queue_max <= 0:
            queue_max = float(QUEUE_MAX_SECONDS)
    except (TypeError, ValueError):
        queue_max = float(QUEUE_MAX_SECONDS)
    queue_max = min(queue_max, max_seconds)
    poll_seconds = min(poll_seconds, max_seconds)
    ver_note = (f" expected_version={expected_version}"
                if expected_version is not None else "")
    print(f"[kaggle] existing kernel output check job={job_id}"
          f"{ver_note} — naya push nahi, quota nahi jalega",
          flush=True)
    waited = 0
    _t0 = time.monotonic()
    seen_running = False
    try:
        while True:
            waited = max(waited, time.monotonic() - _t0)
            info = _retry_readonly(
                lambda: kernel_status_detail(
                    env, opener=opener, version=expected_version),
                sleep, "status")
            status, detail = info["status"], info["detail"]
            if _is_started_status(status):
                seen_running = True
            _deadline = max_seconds if seen_running else queue_max
            line = (f"[kaggle] existing job={job_id} status={status} "
                    f"waited={waited:.0f}s/{max_seconds:.0f}s")
            if info.get("inferred_default"):
                line += " (khaali response = proto default QUEUED)"
            if detail:
                line += f" detail={detail}"
            print(line, flush=True)
            if status in ("complete", "completed"):
                break
            if status in ("error", "cancelled", "canceled"):
                wajah = f"Kaggle existing run {_cap_text(status)}"
                if detail:
                    wajah += f": {detail}"
                manifest_wajah = _output_error_wajah(
                    env, opener, sleep, version=expected_version)
                if manifest_wajah:
                    wajah += f" | notebook: {manifest_wajah}"
                return {"status": "error", "existing_state": "error",
                        "error": wajah, "kaggle_status": status}
            if status not in _NON_TERMINAL_STATUSES:
                return {"status": "error", "existing_state": "error",
                        "error": f"unknown Kaggle status: "
                                 f"{_cap_text(status)}"}
            if waited >= _deadline:
                if not seen_running:
                    _mark_queue_dead(expected_version, env=env)
                return {"status": "error",
                        "existing_state": ("running_timeout"
                                           if seen_running
                                           else "queued_timeout"),
                        "kaggle_status": status,
                        "kernel_version": expected_version,
                        "error": f"existing kernel run ab bhi "
                                 f"{status} hai, poll budget "
                                 f"{_deadline:.0f}s khatm — dusra "
                                 "push mat karo, fallback chalao"}
            sleep_amount = min(poll_seconds, _deadline - waited)
            sleep(sleep_amount)
            waited += sleep_amount
        zip_bytes = _retry_readonly(
            lambda: download_output(
                env, opener=opener, version=expected_version),
            sleep, "output-download")
        if isinstance(batch_jobs, list) and batch_jobs:
            # Best-of-N batch: manifest mein ids {base}-s1..sN hain,
            # base job_id se exact match kabhi nahi hota — sab takes
            # reuse karo, warna existing output chhod kar naya batch
            # push hota (quota dugna).
            result = _extract_batch_takes(
                zip_bytes, out_dir, batch_jobs, expected_lyrics_sha256,
                env, expected_version, job_id)
        else:
            result = extract_audio(zip_bytes, out_dir, job_id=job_id)
        if result.get("status") == "audio-ready":
            result["reused_existing"] = True
            if expected_version is not None:
                result["kernel_version"] = expected_version
            print(f"[kaggle] existing output job={job_id} audio-ready "
                  "mil gaya — naya push nahi hua", flush=True)
        return result
    except Exception as e:
        # Manifest mismatch / corrupt audio / network — sab par
        # caller chahe toh naya push kar sakta hai; galat gaana
        # yahan se kabhi ready nahi hota.
        msg = _redact(_cap_text(str(e)), env)
        state = "network" if "network" in msg or "HTTP" in msg \
            else "mismatch"
        return {"status": "error", "existing_state": state,
                "error": f"existing output check: {msg}"}


def _extract_batch_takes(zip_bytes, out_dir, batch_jobs, lyrics_sha256,
                         env, kernel_version, base_job_id):
    """Best-of-N batch zip se har take alag folder mein extract karo.

    extract_audio audio ko out_dir root mein basename par likhta hai.
    Do takes ka basename same ho (fixed-name model) toh doosra take
    pehle ko overwrite kar deta tha — best-of-N mein wahi ek audio N
    baar jaancha jata tha aur manifest.json bhi last take ka bachta
    tha. Alag folder se har take ka audio + manifest (seed/lyrics_sha
    saboot) alag rehta hai.
    """
    takes = []
    for _bi, _bj in enumerate(batch_jobs):
        _take_dir = os.path.join(out_dir, f"take-{_bi + 1}")
        try:
            _t = extract_audio(
                zip_bytes, _take_dir, job_id=_bj["id"],
                expected_lyrics_sha256=lyrics_sha256,
                expected_seed=_bj.get("seed"))
        except Exception as e2:
            _t = {"status": "error",
                  "error": _redact(_cap_text(str(e2)), env),
                  "job_id": _bj["id"]}
        if isinstance(_t, dict):
            _t = dict(_t)
            _t["seed"] = _bj.get("seed")
            if kernel_version is not None:
                _t["kernel_version"] = kernel_version
        takes.append(_t)
    ok_takes = [t for t in takes
                if isinstance(t, dict)
                and t.get("status") == "audio-ready"]
    if not ok_takes:
        out = {"status": "error", "job_id": base_job_id,
               "takes": takes,
               "error": "batch ki koi take audio-ready nahi: "
                        + "; ".join(
                            _cap_text(str(t.get("error")
                                          if isinstance(t, dict) else t),
                                      160) for t in takes)[:400]}
        if kernel_version is not None:
            out["kernel_version"] = kernel_version
        return out
    out = {"status": "audio-ready",
           "job_id": base_job_id,
           "audio_file": ok_takes[0].get("audio_file"),
           "audio_bytes": ok_takes[0].get("audio_bytes"),
           "seed": ok_takes[0].get("seed"),
           "takes": takes, "ok_count": len(ok_takes)}
    if kernel_version is not None:
        out["kernel_version"] = kernel_version
    return out


def run_song_job(job, out_dir, env=None, opener=None, sleep=time.sleep,
                 poll_seconds=60, max_seconds=2100, expected_version=None):
    """Poora chakkar khud: push -> poll -> download -> jaanch.
    Notebook timeout 2250s ke andar poll budget (C20)."""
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

    # Best-of-N seeds (run #87 jad): ek hi Kaggle job mein 2-8 alag
    # seed, ek hi recipe; output se har take alag extract hota hai.
    batch_jobs = None
    _raw_seeds = job.get("batch_seeds") if isinstance(job, dict) else None
    if _raw_seeds is not None:
        if (not isinstance(_raw_seeds, list)
                or not (2 <= len(_raw_seeds) <= 8)
                or any(isinstance(s, bool) or not isinstance(s, int)
                       or not (0 <= s <= 2147483647) for s in _raw_seeds)
                or len(set(_raw_seeds)) != len(_raw_seeds)):
            return {"status": "error",
                    "error": "batch_seeds 2-8 alag valid int seeds "
                             "hone chahiye"}
        base_id = _cap_text(str(job.get("id") or "ace-song"), 50)
        base = {k: v for k, v in job.items() if k != "batch_seeds"}
        batch_jobs = []
        for _i, _s in enumerate(_raw_seeds):
            _bj = dict(base)
            _bj["id"] = f"{base_id}-s{_i + 1}"
            _bj["seed"] = _s
            try:
                _sane_job(_bj)
            except ValueError as e:
                return {"status": "error", "error": _cap_text(str(e))}
            batch_jobs.append(_bj)
        job = dict(base, id=base_id, seed=_raw_seeds[0],
                   batch_jobs=batch_jobs)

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
    # Caller (nightly step) apna poll budget env se bandh sakta hai —
    # step timeout se bada poll matlab step beech mein kill, output
    # download hi nahi, log khaali (16 Dec rukawat). Galat value
    # chup-chaap ignore nahi, saaf error.
    if isinstance(env, collections.abc.Mapping):
        raw_cap = env.get("KAGGLE_POLL_MAX_SECONDS")
        if raw_cap is not None and str(raw_cap).strip() != "":
            try:
                cap = float(raw_cap)
            except (TypeError, ValueError):
                cap = None
            if cap is None or not _positive_finite(cap):
                return {"status": "error",
                        "error": "KAGGLE_POLL_MAX_SECONDS positive "
                                 "number hona chahiye, mila: "
                                 f"{_cap_text(str(raw_cap), 60)!r}"}
            max_seconds = min(max_seconds, cap)
    # Push ke turant baad status purane version ka dikh sakta hai
    # (Kaggle status race) — pehle error dikhte hi turant fail ho
    # jata tha, naya run chalta rehta aur output kabhi download
    # nahi hota tha (16 Dec nightly #26: kul 92s, "kaggle: error").
    # Grace ke andar error/cancelled = purana status maan kar poll
    # jaari; grace ke baad bhi error = asal fail. Env se badal
    # sakte ho, galat value saaf error (chup-chaap ignore nahi).
    grace_seconds = 45.0  # C20: turant-fail 60s andar wajah ke saath ruke
    if isinstance(env, collections.abc.Mapping):
        raw_grace = env.get("KAGGLE_STATUS_GRACE_SECONDS")
        if raw_grace is not None and str(raw_grace).strip() != "":
            try:
                grace = float(raw_grace)
            except (TypeError, ValueError):
                grace = None
            if grace is None or not math.isfinite(grace) or grace < 0:
                return {"status": "error",
                        "error": "KAGGLE_STATUS_GRACE_SECONDS 0 ya "
                                 "positive number hona chahiye, mila: "
                                 f"{_cap_text(str(raw_grace), 60)!r}"}
            grace_seconds = min(grace, 900.0)
    queue_max = float(QUEUE_MAX_SECONDS)
    if isinstance(env, collections.abc.Mapping):
        raw_q = env.get("KAGGLE_QUEUE_MAX_SECONDS")
        if raw_q is not None and str(raw_q).strip() != "":
            try:
                qv = float(raw_q)
            except (TypeError, ValueError):
                qv = None
            if qv is None or not _positive_finite(qv):
                return {"status": "error",
                        "error": "KAGGLE_QUEUE_MAX_SECONDS positive "
                                 "number hona chahiye, mila: "
                                 f"{_cap_text(str(raw_q), 60)!r}"}
            queue_max = min(qv, float(QUEUE_HARD_CAP_SECONDS))
    queue_max = min(queue_max, max_seconds)
    poll_seconds = min(poll_seconds, max_seconds)
    if not callable(sleep):
        return {"status": "error",
                "error": "sleep callable nahi hai"}

    job_id = _cap_text(str(job.get("id") or "ace-song"), 80)
    _lyr_sha = __import__("hashlib").sha256(
        str(job.get("lyrics") or "").encode("utf-8")
    ).hexdigest() if job.get("lyrics") else None
    # Opt-in: pehle maujooda kernel output check karo (bina push).
    # 16 Dec version 7 wala haal — push safal tha par code fail maan
    # baitha, run Kaggle par chalta raha. KAGGLE_CHECK_EXISTING_FIRST=1
    # par wahi output uth jayega, GPU quota dobara nahi jalega.
    # Default band: aam raat mein purana output uthane ka khatra nahi
    # (manifest job_id exact match raksha hai, phir bhi opt-in hi).
    _t_overall = time.monotonic()
    if isinstance(env, collections.abc.Mapping) and str(
            env.get("KAGGLE_CHECK_EXISTING_FIRST") or "").strip().lower() \
            in ("1", "true", "yes"):
        # Queue-dead wahi kernel/version ho toh check-existing ko
        # chhota budget: complete ho gaya ho toh output uth jayega,
        # ab bhi queued ho toh poora queue budget dobara nahi jalega.
        _qd_pre, _qd_pre_ver = _queue_dead_entry(env)
        _existing_budget = max_seconds
        if _qd_pre and (expected_version is None
                        or expected_version == _qd_pre_ver):
            _existing_budget = min(max_seconds, 180.0)
        existing = check_existing_kernel_output(
            job.get("id"), out_dir, env=env, opener=opener,
            sleep=sleep, poll_seconds=poll_seconds,
            max_seconds=_existing_budget,
            expected_version=expected_version,
            batch_jobs=batch_jobs, expected_lyrics_sha256=_lyr_sha)
        if existing.get("status") == "audio-ready":
            # Guarantee3-route: pushed flag — quota ledger asal
            # push gine, check-existing output dobara na gine.
            existing["pushed"] = False
            return existing
        if existing.get("existing_state") in (
                "running_timeout", "queued_timeout"):
            # Run ab bhi chal raha hai — dusra push = dusra run =
            # dugna quota. Yahi rukna sahi hai.
            existing["pushed"] = False
            return existing
        print(f"[kaggle] job={job_id} existing output nahi mila "
              f"({existing.get('existing_state')}: "
              f"{_cap_text(str(existing.get('error')), 160)}) — "
              "naya push chalega", flush=True)
        # Guarantee-C: kul poll budget ek hi hai — check-existing
        # mein gaya samay naye push ke budget se katega, warna
        # worst-case 2x2100s deadline reserve ko jhootha karta tha.
        _spent = time.monotonic() - _t_overall
        if _spent > 0:
            max_seconds = max_seconds - _spent
            if max_seconds < 60:
                return {"status": "error", "job_id": job_id,
                        "pushed": False,
                        "existing_state": "queued_timeout",
                        "error": "Kaggle kul poll budget check-"
                                 "existing mein khatm — naya push "
                                 "is run mein nahi, fallback chalao"}
            queue_max = min(queue_max, max_seconds)
            poll_seconds = min(poll_seconds, max_seconds)
    # Queue-dead yaad CHECK-EXISTING KE BAAD (Guarantee-C): pichhla
    # attempt queued timeout par gaya toh dusra push bhi queue hi
    # khayega (run #89), par maujooda kernel baad mein complete ho
    # gaya ho toh uska output pehle uthna chahiye — pehle ye check
    # check-existing ko bhi rok deta tha. Per-kernel yaad hai.
    _qd_active, _qd_version = _queue_dead_entry(env)
    if _qd_active:
        return {"status": "error", "job_id": job_id,
                "pushed": False,
                "error": "Kaggle queue poll budget pehle attempt "
                         "mein khatm (kernel start hi nahi hua) — "
                         "queue-dead yaad se dusra push roka, "
                         "fallback chalao",
                "existing_state": "queued_timeout",
                "queue_dead_cached": True,
                "kaggle_status": "queued",
                "kernel_version": _qd_version}
    try:
        push_out = push_kernel(env, job, opener=opener)
        kernel_version = push_version(push_out)
        if kernel_version is None:
            # Audit 19 Dec: None par poll purane version ka
            # status/output utha sakta tha -- saaf error.
            return {"status": "error", "job_id": job_id,
                    "pushed": True,
                    "error": "kaggle push version nahi mila -- "
                             "purana output nahi uthayenge"}
        print(f"[kaggle] job={job_id} notebook push ho gaya "
              f"kernel_version={kernel_version} — "
              f"poll har {poll_seconds:.0f}s, budget {max_seconds:.0f}s",
              flush=True)
        waited = 0
        _t0 = time.monotonic()
        seen_running = False
        last_status, last_detail = "", ""
        while True:
            # Wall-clock budget: status call ka samay bhi ginna hai,
            # sirf sleep nahi (17 Dec gali: 2400s budget asal mein
            # usse kahin zyada jata tha, step kill hota tha).
            waited = max(waited, time.monotonic() - _t0)
            info = _retry_readonly(
                lambda: kernel_status_detail(
                    env, opener=opener, version=kernel_version),
                sleep, "status")
            status, detail = info["status"], info["detail"]
            last_status, last_detail = status, detail
            if _is_started_status(status):
                seen_running = True
            _deadline = max_seconds if seen_running else queue_max
            # Har poll log mein: waiting/queued/running asal haal
            # dikhe, session atka hai ya chal raha hai saaf pata chale.
            line = (f"[kaggle] job={job_id} status={status} "
                    f"waited={waited:.0f}s/{_deadline:.0f}s")
            if info.get("inferred_default"):
                line += " (khaali response = proto default QUEUED)"
            if detail:
                line += f" detail={detail}"
            print(line, flush=True)
            if status in ("complete", "completed"):
                break
            if status in ("error", "cancelled", "canceled"):
                if waited < grace_seconds and waited < _deadline:
                    # Purane version ka status race ho sakta hai —
                    # naya run shuru ho raha hai, turant fail karke
                    # uska output phenkna hi dhoka tha. Poll jaari.
                    print(f"[kaggle] job={job_id} status={status} "
                          f"grace {grace_seconds:.0f}s ke andar hai — "
                          "purana version race maan kar poll jaari",
                          flush=True)
                else:
                    wajah = f"Kaggle run {_cap_text(status)}"
                    if detail:
                        wajah += f": {detail}"
                    # Asal wajah notebook ke manifest mein hoti hai
                    # (model download/init/generation error) — output
                    # se nikaal kar dikhao, warna sirf "run error"
                    # dikhta tha aur jad kabhi pata nahi chalti thi.
                    manifest_wajah = _output_error_wajah(
                        env, opener, sleep, version=kernel_version)
                    if manifest_wajah:
                        wajah += f" | notebook: {manifest_wajah}"
                    return {"status": "error", "error": wajah,
                            "pushed": True,
                            "kaggle_status": status,
                            "kernel_version": kernel_version}
            elif status not in _NON_TERMINAL_STATUSES:
                return {"status": "error", "pushed": True,
                        "error": f"unknown Kaggle status: {_cap_text(status)}"}
            if waited >= _deadline:
                if seen_running:
                    wajah = (f"Kaggle poll budget max_seconds="
                             f"{max_seconds:.0f} khatm, "
                             f"aakhri status={last_status} — session "
                             "Kaggle par ab bhi chal sakta hai par "
                             "output is run mein download nahi hoga; "
                             "KAGGLE_POLL_MAX_SECONDS / step timeout "
                             "badhao ya notebook error dekho")
                    _estate = "running_timeout"
                else:
                    wajah = (f"Kaggle queue poll budget "
                             f"queue_max_seconds={queue_max:.0f} "
                             f"khatm, kernel start hi nahi hua, "
                             f"aakhri status={last_status} — fallback "
                             "chalao, queue mein aur samay nahi")
                    _estate = "queued_timeout"
                    _mark_queue_dead(kernel_version, env=env)
                if last_detail:
                    wajah += f" | detail={last_detail}"
                return {"status": "error", "error": wajah,
                        "pushed": True,
                        "existing_state": _estate,
                        "kaggle_status": last_status,
                        "seen_running": seen_running,
                        "waited_seconds": waited,
                        "kernel_version": kernel_version}
            sleep_amount = min(poll_seconds, _deadline - waited)
            sleep(sleep_amount)
            waited += sleep_amount
        print(f"[kaggle] job={job_id} complete — output download "
              f"({waited:.0f}s poll ke baad)", flush=True)
        zip_bytes = _retry_readonly(
            lambda: download_output(
                env, opener=opener, version=kernel_version),
            sleep, "output-download")
        if batch_jobs:
            _batch = _extract_batch_takes(
                zip_bytes, out_dir, batch_jobs, _lyr_sha, env,
                kernel_version, job_id)
            if isinstance(_batch, dict):
                _batch["pushed"] = True
            return _batch
        result = extract_audio(
            zip_bytes,
            out_dir, job_id=job.get("id"),
            expected_lyrics_sha256=_lyr_sha,
            expected_seed=job.get("seed"))
        result["kernel_version"] = kernel_version
        result["pushed"] = True
        return result
    except Exception as e:
        msg = _redact(_cap_text(str(e)), env)
        # Push ke baad bhi exception aa sakta hai — push land hua
        # ya nahi anjaan, quota ginati mein 1 conservative gino.
        return {"status": "error", "pushed": True,
                "error": f"Kaggle API: {msg}"}

