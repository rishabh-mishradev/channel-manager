"""Phase 0/1 — ek hi sach: channel manifest, SHA approval, novelty gate, quota router.

Posting niyam (Rishabh asal): 16 Dec 2026 tak band, 16 ke baad
(17 Dec se) sirf uske final OK (POSTING_ENABLED=true) par chalu.
Quota khatm = WAIT/BLOCKED, paid fallback kabhi nahi, nakli result nahi.
"""
import datetime, hashlib, json, os

MANIFEST = {
    "version": 1,
    "posting": {"enabled_default": False, "not_before": "2026-12-17",
                "rule": "16 Dec tak band, 16 ke baad final OK par chalu"},
    "weekly": {"short_masters": 20, "long_song": 1},
    "channels": {
        "snap": {"name": "SnapBakchod", "handle": "@snapbakchod",
                 "weekly": {"shayari": 3, "comedy": 4, "song_teaser_ig": 1,
                            "song_long_yt": 1}, "jobs_per_night": 3},
        "editing": {"name": "FrameWala", "handle": "@framewala.editing",
                    "weekly": {"reels": 6}, "jobs_per_night": 2},
        "ramtech": {"name": "RamTech Labs", "handle": "@ramtechlabs",
                    "weekly": {"reels": 6}, "jobs_per_night": 2},
    },
    "novelty_cooldown": 60,
    "quota": {  # free routes; khatm = wait, paid kabhi nahi
        "song": ["kaggle", "hf_zerogpu"],
        "image": ["cloudflare_flux", "zhipu"],
        "script": ["groq", "gemini", "nvidia", "local"],
        "voice": ["edge_tts"],
    },
}
CHANNELS = tuple(MANIFEST["channels"])

def weekly_counts():
    """Manifest ek sach: channel weekly jod = kul short + long."""
    short = long_ = 0
    for ch in MANIFEST["channels"].values():
        for k, v in ch["weekly"].items():
            if k == "song_long_yt":
                long_ += v
            else:
                short += v
    return {"short_masters": short, "long_song": long_}

def load_manifest():
    return json.loads(json.dumps(MANIFEST))

def posting_allowed(today=None, env=None):
    env = os.environ if env is None else env
    if str(env.get("POSTING_ENABLED", "false")).strip().lower() != "true":
        return False, "final OK nahi (POSTING_ENABLED=false) — band"
    # HARD BLOCK: env tareekh peeche karke taala nahi khulega.
    # Manifest floor pakka; env sirf aage badha sakta hai.
    floor = datetime.date.fromisoformat(MANIFEST["posting"]["not_before"])
    nb = env.get("POSTING_NOT_BEFORE") or MANIFEST["posting"]["not_before"]
    try:
        gate = max(floor, datetime.date.fromisoformat(str(nb)))
    except ValueError:
        return False, "POSTING_NOT_BEFORE galat — suraksha ke liye band"
    today = today or datetime.date.today()
    if today < gate:
        return False, f"16 Dec tak band hai; {gate} se pehle post nahi"
    return True, "posting chalu (final OK mil gaya)"

# --- SHA approval fingerprint (exact file/caption/destination) ---
_APPROVAL_FIELDS = ("title", "script", "caption", "description",
                    "media_url", "video_url", "audio_url",
                    "channel", "platform", "scheduleDate", "scheduleTime")

def approval_sha(post, media_bytes=None):
    h = hashlib.sha256()
    for k in _APPROVAL_FIELDS:
        h.update(str(post.get(k) or "").encode()); h.update(b"\0")
    if media_bytes:
        h.update(hashlib.sha256(media_bytes).digest())
    return "sha256-" + h.hexdigest()

def approval_valid(post, media_bytes=None):
    fp = post.get("approval_fingerprint") or ""
    if not fp:
        return {"ok": False, "wajah": "approval fingerprint nahi hai"}
    if fp.startswith("sha256-"):
        ok = fp == approval_sha(post, media_bytes)
    else:  # purana FNV (app) — peeche ki sangatata
        import ramtech_p0
        ok = fp == ramtech_p0.approval_fingerprint(post)
    return {"ok": ok, "wajah": "" if ok else
            "approve ke baad badlav — dobara approval chahiye"}

# --- Novelty gate (last-60, channel alag) ---
def _sig(*parts):
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:16]

def novelty_gate(state, channel, script="", visual="", audio="", hook=""):
    if channel not in CHANNELS:
        return {"ok": False, "wajah": f"channel galat: {channel}"}
    filled = {k: _sig(v) for k, v in
              (("script", script), ("visual", visual),
               ("audio", audio), ("hook", hook)) if v}
    if not filled:
        return {"ok": False, "wajah": "NOVELTY_CHECK_BLOCKED — kuch jaanchne ko nahi",
                "status": "blocked"}
    led = [e for e in state.get("noveltyLedger", [])
           if e.get("channel") == channel][-MANIFEST["novelty_cooldown"]:]
    for e in led:
        if any(e.get(k + "_sig") == v for k, v in filled.items()):
            return {"ok": False, "wajah": "last-60 novelty repeat",
                    "status": "blocked", "sig": filled}
    return {"ok": True, "sig": filled}

def novelty_record(state, channel, job_id="", **kw):
    r = novelty_gate(state, channel, **kw)
    led = state.setdefault("noveltyLedger", [])
    led.append({"channel": channel, "job_id": job_id,
                **{k + "_sig": v for k, v in r.get("sig", {}).items()}})
    del led[:-2000]
    return r

# --- Quota router: free route chuno, khatm = WAIT (paid kabhi nahi) ---
def quota_route(kind, available=None):
    """available: {route: bool}. Pehla khula free route, warna WAIT."""
    routes = MANIFEST["quota"].get(kind, [])
    available = available or {}
    for r in routes:
        if available.get(r, True):
            return {"status": "ready", "route": r}
    return {"status": ("waiting_for_free_gpu" if kind == "song"
                       else "waiting_for_free_quota"), "route": None,
            "wajah": "free quota khatm — wait karo, paid fallback nahi"}

# --- Quota states (schema check se milte hue) ---
JOB_STATES = ("queued", "running", "rendered", "uploaded", "done",
              "blocked", "waiting_for_free_quota", "waiting_for_free_gpu")

# --- Asset registry: exact file SHA, cross-channel duplicate band ---
def asset_sha(data):
    if isinstance(data, str):
        data = data.encode()
    return "sha256-" + hashlib.sha256(data or b"").hexdigest()

def asset_check(state, sha, job_id=""):
    """Wahi exact file dusre job/channel par = blocked."""
    for e in state.get("assetRegistry", []):
        if e.get("sha") == sha and e.get("job_id") != job_id:
            return {"ok": False, "status": "blocked",
                    "wajah": f"exact asset repeat (pehle job {e.get('job_id')}, "
                             f"channel {e.get('channel')})"}
    return {"ok": True}

def asset_register(state, sha, channel, job_id=""):
    r = asset_check(state, sha, job_id)
    if r["ok"]:
        reg = state.setdefault("assetRegistry", [])
        if not any(e.get("sha") == sha for e in reg):
            reg.append({"sha": sha, "channel": channel, "job_id": job_id})
            del reg[:-5000]
    return r

def nightly_quota(env=None):
    env = env or {}
    per = {ch: int(env.get(f"{ch.upper()}_JOBS_PER_NIGHT")
                   or MANIFEST["channels"][ch]["jobs_per_night"])
           for ch in CHANNELS}
    total = int(env.get("GENERATION_JOBS_LIMIT") or sum(per.values()))
    return {"per_channel": per, "total": total, "song_cap": 1}
