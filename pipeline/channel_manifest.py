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
                    "weekly": {"reels": 6}, "jobs_per_night": 2,
                    "distribution": "PENDING_OWNER_DECISION"},
        "ramtech": {"name": "RamTech Labs", "handle": "@ramtechlabs",
                    "weekly": {"reels": 6}, "jobs_per_night": 2,
                    "distribution": "PENDING_OWNER_DECISION"},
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
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30),
                        "Asia/Kolkata")

def ist_today(now=None):
    """Aaj ki tareekh hamesha IST (Asia/Kolkata) mein — runner UTC
    ho toh bhi 16/17 Dec ka taala IST se chalega."""
    if now is None:
        return datetime.datetime.now(IST).date()
    if isinstance(now, datetime.datetime):
        if now.tzinfo is None:
            now = now.replace(tzinfo=datetime.timezone.utc)
        return now.astimezone(IST).date()
    return now

def ist_now(now=None):
    if now is None: return datetime.datetime.now(IST)
    if isinstance(now, datetime.datetime):
        if now.tzinfo is None: now=now.replace(tzinfo=IST)
        return now.astimezone(IST)
    # sirf tareekh di = din ka aakhir (purane date-only test/caller)
    return datetime.datetime.combine(now, datetime.time(23,59), IST)

def schedule_due(post, now=None):
    """scheduleDate+scheduleTime IST enforce. Khaali/galat = blocked
    (fail-closed, default time kabhi nahi); samay aaya nahi = due nahi."""
    d=str(post.get("scheduleDate") or "").strip()
    t=str(post.get("scheduleTime") or "").strip()
    if not d: return {"due":False,"blocked":True,"wajah":"scheduleDate khaali — tareekh bina post band"}
    if not t: return {"due":False,"blocked":True,"wajah":"scheduleTime khaali — samay bina post band (default time nahi)"}
    try:
        when=datetime.datetime.strptime(d+" "+t,"%Y-%m-%d %H:%M").replace(tzinfo=IST)
    except ValueError:
        return {"due":False,"blocked":True,"wajah":f"schedule galat: {d} {t} — post band"}
    if when>ist_now(now):
        return {"due":False,"blocked":False,"wajah":f"samay nahi aaya: {d} {t} IST"}
    return {"due":True,"blocked":False,"wajah":""}

def destinations(post):
    """Post kahan jayega — sirf saaf likha hua. FrameWala/RamTech
    6-total ya 6-per-platform Rishabh ka faisla baaki hai:
    PENDING_OWNER_DECISION par 'both' maan kar post nahi hoga.
    Explicit destinations list (owner-approved) hi chalegi."""
    ch = post.get("channel")
    if ch not in CHANNELS:
        return {"ok": False, "destinations": [],
                "wajah": f"channel galat: {ch}"}
    if MANIFEST["channels"][ch].get("distribution") == \
            "PENDING_OWNER_DECISION":
        # Unconditional: explicit destinations/platform bhi taala
        # nahi kholega — faisla manifest mein likha jayega tabhi.
        return {"ok": False, "destinations": [],
                "status": "PENDING_OWNER_DECISION",
                "wajah": "PENDING_OWNER_DECISION: 6 kul ya 6 har "
                         "platform — Rishabh ka faisla baaki, "
                         "post band"}
    ds = post.get("destinations")
    if isinstance(ds, (list, tuple)) and ds:
        ds = [str(d).strip().lower() for d in ds]
        if all(d in ("youtube", "instagram") for d in ds):
            return {"ok": True, "destinations": list(dict.fromkeys(ds))}
        return {"ok": False, "destinations": [],
                "wajah": "destinations galat — post band"}
    plat = str(post.get("platform") or "").strip().lower()
    if plat in ("youtube", "instagram"):
        return {"ok": True, "destinations": [plat]}
    if plat == "both":
        return {"ok": False, "destinations": [],
                "wajah": "'both' maan kar post nahi — explicit "
                         "destinations list chahiye"}
    return {"ok": False, "destinations": [],
            "wajah": "platform saaf nahi — post band"}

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

def posting_allowed(today=None, env=None, state=None):
    env = os.environ if env is None else env
    # Final OK do raaste se: env POSTING_ENABLED=true, ya app mein
    # Rishabh ka apna toggle state.postingFinalOk (manual-dependency
    # audit: GitHub secret haath se badalna khatm). Tareekh ka hard
    # floor dono par laagu — app toggle bhi 16 Dec se pehle nahi.
    owner_ok = bool(state and state.get("postingFinalOk") is True)
    if not owner_ok and str(env.get("POSTING_ENABLED", "false")) \
            .strip().lower() != "true":
        return False, "final OK nahi (app toggle/POSTING_ENABLED) — band"
    # HARD BLOCK: env tareekh peeche karke taala nahi khulega.
    # Manifest floor pakka; env sirf aage badha sakta hai.
    floor = datetime.date.fromisoformat(MANIFEST["posting"]["not_before"])
    if "POSTING_NOT_BEFORE" in env and not str(
            env.get("POSTING_NOT_BEFORE") or "").strip():
        return False, "POSTING_NOT_BEFORE khaali — suraksha ke liye band"
    nb = env.get("POSTING_NOT_BEFORE") or MANIFEST["posting"]["not_before"]
    try:
        gate = max(floor, datetime.date.fromisoformat(str(nb)))
    except ValueError:
        return False, "POSTING_NOT_BEFORE galat — suraksha ke liye band"
    today = ist_today(today)
    if today < gate:
        return False, f"16 Dec tak band hai; {gate} se pehle post nahi"
    return True, "posting chalu (final OK mil gaya)"

# --- SHA approval fingerprint (exact file/caption/destination) ---
_APPROVAL_FIELDS = ("title", "script", "caption", "description",
                    "media_url", "video_url", "audio_url",
                    "channel", "platform", "scheduleDate", "scheduleTime",
                    "asset_id", "metadata_sha256",
                    "rights", "source", "musicSource", "thumbnail_url",
                    "thumbnail_sha256", "audio_sha256", "format")

def _media_sha_hex(post, media_bytes=None):
    if media_bytes:
        return hashlib.sha256(media_bytes).hexdigest()
    raw = str(post.get("asset_sha256") or post.get("media_sha256")
              or "").strip().lower().removeprefix("sha256-")
    return raw if re_fullmatch_hex(raw) else ""

def re_fullmatch_hex(s):
    return len(s) == 64 and all(c in "0123456789abcdef" for c in s)

def approval_sha(post, media_bytes=None):
    """SHA-256 approval: metadata fields + exact media file ka SHA.
    Media bytes na hon toh post.asset_sha256 (registry wala) chahiye;
    dono na hon toh khaali — approval banta hi nahi."""
    media_hex = _media_sha_hex(post, media_bytes)
    if not media_hex:
        return ""
    h = hashlib.sha256()
    for k in _APPROVAL_FIELDS:
        h.update(str(post.get(k) or "").encode()); h.update(b"\0")
    h.update(json.dumps(post.get("destinations") or [],
                        sort_keys=True, separators=(",", ":")).encode()); h.update(b"\0")
    h.update(media_hex.encode())
    return "sha256-" + h.hexdigest()

def approval_valid(post, media_bytes=None):
    """Sirf SHA-256 chalega — purana FNV band, fingerprint na ho
    toh band, media SHA na ho toh band (bina media approval nahi)."""
    fp = str(post.get("approval_fingerprint") or "")
    if not fp:
        return {"ok": False, "wajah": "approval fingerprint nahi hai"}
    if not fp.startswith("sha256-"):
        return {"ok": False,
                "wajah": "purana FNV fingerprint band — SHA-256 "
                         "approval dobara chahiye"}
    want = approval_sha(post, media_bytes)
    if not want:
        return {"ok": False,
                "wajah": "media ka exact SHA nahi — bina media "
                         "approval nahi"}
    ok = fp == want
    return {"ok": ok, "wajah": "" if ok else
            "approve ke baad badlav — dobara approval chahiye"}

# --- Novelty gate: shared novelty_registry ---
def _novelty():
    try:
        import novelty_registry
    except ImportError:
        from pipeline import novelty_registry
    return novelty_registry
def novelty_gate(state, channel, script="", visual="", audio="", hook=""):
    return _novelty().gate(state, channel, script, visual, audio, hook)
def novelty_record(state, channel, job_id="", **kw):
    return _novelty().record(state, channel, job_id, **kw)

# --- Quota router: free route chuno, khatm = WAIT (paid kabhi nahi) ---
def quota_route(kind, available=None):
    """available: {route: bool}. Pehla khula free route, warna WAIT."""
    routes = MANIFEST["quota"].get(kind, [])
    available = available or {}
    for r in routes:
        if available.get(r) is True:  # sirf pakka khula route
            return {"status": "ready", "route": r}
    unknown = (not routes) or any(r not in available for r in routes)
    return {"status": ("WAITING_FOR_FREE_GPU" if kind == "song"
                       else "WAITING_FOR_FREE_QUOTA"), "route": None,
            "wajah": ("quota ka haal pata nahi — wait karo, "
                      "paid fallback nahi" if unknown else
                      "free quota khatm — wait karo, "
                      "paid fallback nahi")}

# --- Quota states (schema check se milte hue) ---
WAITING_FOR_FREE_GPU = "WAITING_FOR_FREE_GPU"
WAITING_FOR_FREE_QUOTA = "WAITING_FOR_FREE_QUOTA"
JOB_STATES = ("queued", "running", "rendered", "uploaded", "done",
              "blocked", WAITING_FOR_FREE_QUOTA, WAITING_FOR_FREE_GPU,
              "waiting_for_free_quota", "waiting_for_free_gpu")

# --- Asset registry: asal implementation asset_registry.py ---
def _registry():
    try:
        import asset_registry
    except ImportError:
        from pipeline import asset_registry
    return asset_registry

def asset_sha(data):
    return _registry().sha_of_bytes(data)

def asset_check(state, sha, job_id=""):
    return _registry().check(state, sha, job_id)

def asset_register(state, sha, channel, job_id="", **meta):
    return _registry().register(state, sha, channel, job_id, **meta)

def nightly_quota(env=None):
    env = env or {}
    per = {ch: int(env.get(f"{ch.upper()}_JOBS_PER_NIGHT")
                   or MANIFEST["channels"][ch]["jobs_per_night"])
           for ch in CHANNELS}
    total = int(env.get("GENERATION_JOBS_LIMIT") or sum(per.values()))
    return {"per_channel": per, "total": total, "song_cap": 1}
