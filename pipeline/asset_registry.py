"""Phase 1.3 — permanent exact-asset registry (ek hi jagah).

Append-only: entry kabhi badli/miti nahi, wahi SHA dobara register
= purani entry hi sach. Exact file bytes ka SHA-256 hi pehchan hai;
URL/job-id hash kabhi nahi. DB table schema.sql mein hai
(public.asset_registry, update/delete revoke) — yahan state wala
registry + DB row ka shape ek saath rehta hai taaki dono milein.
"""
import datetime, hashlib, json

CHANNELS = ("snap", "editing", "ramtech")
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30),
                        "Asia/Kolkata")
_META_KEYS = ("content_type", "source", "rights", "media_ref",
              "thumbnail_sha", "audio_sha")


def _hex_ok(s):
    return len(s) == 64 and all(c in "0123456789abcdef" for c in s)


def sha_of_bytes(data):
    if isinstance(data, str):
        data = data.encode()
    return "sha256-" + hashlib.sha256(data or b"").hexdigest()


def sha_of_file(path):
    """Exact file bytes ka SHA; file na ho/khaali ho toh khaali —
    caller blocked karega, URL hash fallback kabhi nahi."""
    try:
        h = hashlib.sha256()
        total = 0
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk); total += len(chunk)
        return "sha256-" + h.hexdigest() if total else ""
    except (OSError, TypeError):
        return ""


def metadata_sha(meta):
    """Canonical metadata hash — key order se farak nahi padta."""
    canon = {k: str((meta or {}).get(k) or "") for k in _META_KEYS}
    return "sha256-" + hashlib.sha256(
        json.dumps(canon, sort_keys=True).encode()).hexdigest()


def check(state, sha, job_id=""):
    """Wahi exact file dusre job/channel par = blocked."""
    reg = state.get("assetRegistry") if isinstance(state, dict) else None
    if not isinstance(reg, list):
        return {"ok": False, "status": "blocked",
                "wajah": "asset registry nahi mila — register band"}
    for e in reg:
        if isinstance(e, dict) and e.get("sha") == sha \
                and e.get("job_id") != job_id:
            return {"ok": False, "status": "blocked",
                    "wajah": f"exact asset repeat (pehle job "
                             f"{e.get('job_id')}, channel "
                             f"{e.get('channel')})"}
    return {"ok": True}


def register(state, sha, channel, job_id="", **meta):
    if channel not in CHANNELS:
        return {"ok": False, "status": "blocked",
                "wajah": f"channel galat: {channel}"}
    if not (isinstance(sha, str) and sha.startswith("sha256-")
            and _hex_ok(sha[7:])):
        return {"ok": False, "status": "blocked",
                "wajah": "asset SHA-256 sahi nahi — register band"}
    if isinstance(state, dict) and "assetRegistry" not in state:
        state["assetRegistry"] = []
    r = check(state, sha, job_id)
    if not r["ok"]:
        return r
    reg = state.setdefault("assetRegistry", [])
    existing = next((e for e in reg if e.get("sha") == sha), None)
    if existing is None:
        entry = {"asset_id": "asset-" + sha[7:23], "sha": sha,
                 "channel": channel, "job_id": job_id,
                 "registered_at": datetime.datetime.now(IST).isoformat(),
                 "metadata_sha": metadata_sha(meta),
                 **{k: meta[k] for k in _META_KEYS if meta.get(k)}}
        reg.append(entry)  # append-only, purani entry kabhi nahi mit-ti
        r["entry"] = entry
    else:
        r["entry"] = existing
    return r


def db_row(entry):
    """schema.sql public.asset_registry wali row ka shape."""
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


# --- Supabase public.asset_registry wiring (14 Dec raat) ---
# Pehle db_row() sirf shape tha, table se juda nahi tha (ChatGPT P0.4).
# Ab asal insert/select yahi hai: service_role se POST
# resolution=ignore-duplicates (append-only, unique sha256), duplicate
# par GET karke jaancho — wahi job ho toh purani entry sach, dusra
# job/channel ho toh blocked. Table na bani ho (schema.sql Rishabh ko
# SQL editor mein chalana hai) toh saaf error, jhootha ok kabhi nahi.
import os, urllib.parse, urllib.request, urllib.error

def _remote_cfg(env=None):
    env = env if env is not None else os.environ
    url = (env.get("SUPABASE_URL") or "").strip().rstrip("/")
    key = ((env.get("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
           or (env.get("SUPABASE_SERVICE_KEY") or "").strip())
    return url, key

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
    if not row["sha256"] or row["channel"] not in CHANNELS:
        return {"ok": False, "status": "blocked",
                "error": "asset row adhoori (sha/channel) — insert band"}
    op = opener or _default_opener
    headers = {"apikey": key, "Authorization": f"Bearer {key}",
               "Content-Type": "application/json",
               "Prefer": "resolution=ignore-duplicates,"
                         "return=representation"}
    status, text = op("POST", f"{url}/rest/v1/asset_registry",
                      headers, json.dumps(row).encode())
    if status in (200, 201):
        try:
            got = json.loads(text or "[]")
        except ValueError:
            got = []
        if got:
            return {"ok": True, "status": "inserted",
                    "asset_id": row["asset_id"]}
        # Duplicate sha — purani entry padh kar jaancho
        q = urllib.parse.urlencode(
            {"sha256": f"eq.{row['sha256']}", "select": "*"})
        s2, t2 = op("GET", f"{url}/rest/v1/asset_registry?{q}",
                    {k: v for k, v in headers.items()
                     if k != "Prefer"}, None)
        if s2 != 200:
            return {"ok": False, "status": "error",
                    "error": f"asset_registry duplicate jaanch fail "
                             f"HTTP {s2}: {t2[:160]}"}
        rows = json.loads(t2 or "[]")
        old = rows[0] if rows else {}
        if old.get("job_id") == row["job_id"] and \
                old.get("channel") == row["channel"]:
            return {"ok": True, "status": "existing",
                    "asset_id": old.get("asset_id")}
        return {"ok": False, "status": "blocked",
                "error": f"exact asset repeat DB mein (pehle job "
                         f"{old.get('job_id')}, channel "
                         f"{old.get('channel')})"}
    return {"ok": False, "status": "error",
            "error": f"asset_registry insert fail HTTP {status} "
                     f"(schema.sql chalaya?): {text[:160]}"}

def sync_state_remote(state, env=None, opener=None):
    """state.assetRegistry ki saari entry DB mein (idempotent).
    Nightly yahi bulata hai; table na ho toh errors mein saaf wajah,
    state wala registry phir bhi sach rehta hai — daava nahi badhta."""
    reg = (state or {}).get("assetRegistry")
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
            out["errors"].append(r.get("error") or r.get("status"))
    return out
