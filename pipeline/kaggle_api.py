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
import base64, io, json, os, time, urllib.request, zipfile

API = "https://www.kaggle.com/api/v1"
KERNEL_SLUG = "channel-manager-ace-song"
NOTEBOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "ace_kaggle", "ace_kaggle.ipynb")


def configured(env=None):
    env = os.environ if env is None else env
    return bool(str(env.get("KAGGLE_USERNAME") or "").strip()
                and str(env.get("KAGGLE_KEY") or "").strip())


def _auth(env):
    raw = f"{env['KAGGLE_USERNAME']}:{env['KAGGLE_KEY']}".encode()
    return "Basic " + base64.b64encode(raw).decode()


def build_notebook(job):
    """Repo notebook ki copy, jobs cell is job ke lyrics se badla hua.
    Baaki cells (script, generation, zip, AUTO-BAND) waisi ki waisi."""
    with open(NOTEBOOK, encoding="utf-8") as f:
        nb = json.load(f)
    jobs_src = "%%writefile jobs.json\n" + json.dumps(
        {"jobs": [job]}, ensure_ascii=False)
    replaced = False
    for cell in nb.get("cells", []):
        src = "".join(cell.get("source", []))
        if cell.get("cell_type") == "code" and \
                src.startswith("%%writefile jobs.json"):
            cell["source"] = jobs_src.splitlines(keepends=True)
            cell["outputs"] = []
            cell["execution_count"] = None
            replaced = True
    if not replaced:
        raise ValueError("notebook mein jobs.json cell nahi mila")
    return json.dumps(nb, ensure_ascii=False)


def _call(env, method, path, payload=None, opener=None, raw=False):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        API + path, data=data, method=method,
        headers={"Authorization": _auth(env),
                 "Content-Type": "application/json"})
    open_ = opener or urllib.request.urlopen
    with open_(req, timeout=120) as resp:
        body = resp.read()
    return body if raw else json.loads(body.decode("utf-8") or "{}")


def push_kernel(env, job, opener=None):
    """Notebook Kaggle par bhej kar run shuru karo (GPU T4, internet)."""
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
        raise RuntimeError(f"Kaggle push fail: {out['error']}")
    return out


def kernel_status(env, opener=None):
    path = f"/kernels/status/{env['KAGGLE_USERNAME']}/{KERNEL_SLUG}"
    return str(_call(env, "GET", path, opener=opener)
               .get("status") or "").lower()


def download_output(env, opener=None):
    path = (f"/kernels/output?user_name={env['KAGGLE_USERNAME']}"
            f"&kernel_slug={KERNEL_SLUG}")
    return _call(env, "GET", path, opener=opener, raw=True)


def extract_audio(zip_bytes, out_dir):
    """Output zip se ace_out.zip/manifest/WAV — audio-ready pakka ho
    tabhi raasta do, warna wajah ke saath fail (nakli pass nahi)."""
    os.makedirs(out_dir, exist_ok=True)
    manifest, wavs = None, {}
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        names = z.namelist()
        inner = [n for n in names if n.endswith("ace_out.zip")]
        blobs = [(n, z.read(n)) for n in names]
        if inner:  # notebook ka zip output zip ke andar hota hai
            with zipfile.ZipFile(io.BytesIO(z.read(inner[0]))) as iz:
                blobs += [(n, iz.read(n)) for n in iz.namelist()]
    for name, data in blobs:
        if name.endswith("manifest.json"):
            manifest = json.loads(data.decode("utf-8"))
        elif name.lower().endswith(".wav") and len(data) > 10000:
            wavs[os.path.basename(name)] = data
    if not manifest:
        raise RuntimeError("Kaggle output mein manifest.json nahi")
    ready = [t for t in manifest.get("takes", [])
             if t.get("status") == "audio-ready"]
    if not ready or not wavs:
        raise RuntimeError(
            "Kaggle manifest audio-ready nahi: "
            + json.dumps(manifest)[:200])
    name, data = next(iter(wavs.items()))
    path = os.path.join(out_dir, name)
    with open(path, "wb") as f:
        f.write(data)
    with open(os.path.join(out_dir, "manifest.json"), "wb") as f:
        f.write(json.dumps(manifest, ensure_ascii=False).encode())
    return {"status": "audio-ready", "audio_file": path,
            "route": "kaggle-api", "manifest": manifest}


def run_song_job(job, out_dir, env=None, opener=None, sleep=time.sleep,
                 poll_seconds=60, max_seconds=2700):
    """Poora chakkar khud: push -> poll -> download -> jaanch.
    45 minute hard seema (notebook timeout se mili hui)."""
    env = os.environ if env is None else env
    if not configured(env):
        return {"status": "waiting",
                "error": "KAGGLE_USERNAME/KAGGLE_KEY GitHub Secret "
                         "nahi — ek baar Kaggle API token bana kar "
                         "secret dalo, phir gaana khud chalega"}
    try:
        push_kernel(env, job, opener=opener)
        waited = 0
        while True:
            status = kernel_status(env, opener=opener)
            if status in ("complete", "completed"):
                break
            if status in ("error", "cancelled", "canceled"):
                return {"status": "error",
                        "error": f"Kaggle run {status}"}
            if waited >= max_seconds:
                return {"status": "error",
                        "error": "Kaggle 45 minute seema paar — "
                                 "session auto-band, quota surakshit"}
            sleep(poll_seconds)
            waited += poll_seconds
        return extract_audio(download_output(env, opener=opener),
                             out_dir)
    except Exception as e:  # wajah saaf, nakli gaana kabhi nahi
        return {"status": "error", "error": f"Kaggle API: {e}"}
