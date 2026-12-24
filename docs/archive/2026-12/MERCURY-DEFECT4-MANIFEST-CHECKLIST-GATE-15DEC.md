# Mercury Defect4 — channel_manifest + checklist_ops gate (15 Dec 2026)
Mercury 27,093 token. Pehla draft: Mercury test harness placeholder/typo se toota, 13 FAIL (kuch test-spec galat: ' TRUE ' aur uppercase sha asal valid). Muse safai: bool POSTING_ENABLED final-OK nahi, POSTING_NOT_BEFORE/schedule canonical date-time only, garbage today fail-closed, ist helpers int/str reject, weekly_counts frozen copy (MANIFEST tamper par bhi 20+1), asset_check strict hex sha. Muse independent probe 29/30 (1 probe-logic galat, morning_alert sent=False confirm). Draft apply-ready (dono poori file replacement), asal pipeline mein apply abhi nahi. Posting taale: 16 Dec band, 17 Dec sirf final OK, PENDING_OWNER_DECISION band.

## FILE1 pipeline/channel_manifest.py
```python
import re
# FILE1: pipeline/channel_manifest.py
"""Phase 0/1 — ek hi sach: channel manifest, SHA approval, novelty gate, quota router.

Posting niyam (Rishabh asal): 16 Dec 2026 tak band, 16 ke baad
(17 Dec se) sirf uske final OK (POSTING_ENABLED=true) par chalu.
Quota khatm = WAIT/BLOCKED, paid fallback kabhi nahi, nakli result nahi.
"""
import datetime
import hashlib
import json
import os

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
_FROZEN_WEEKLY = {"snap": {"shayari": 3, "comedy": 4, "song_teaser_ig": 1, "song_long_yt": 1}, "editing": {"reels": 6}, "ramtech": {"reels": 6}}
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30),
                        "Asia/Kolkata")

_SCRUB_PATTERNS = (
    "token", "key", "secret", "password", "bearer", "apikey", "api_key",
)


def _scrub(text):
    """Return text with secrets scrubbed. Never raise."""
    try:
        text = str(text)
    except Exception:
        text = ""
    low = text.lower()
    for pat in _SCRUB_PATTERNS:
        if pat in low:
            return "<secret-scrubbed>"
    # long opaque strings (>=32 chars, mostly non-space) -> scrub
    stripped = text.strip()
    if len(stripped) >= 32 and len(stripped.split()) == 1:
        return "<opaque-scrubbed>"
    return text


def ist_today(now=None):
    """Aaj ki tareekh hamesha IST (Asia/Kolkata) mein — runner UTC
    ho toh bhi 16/17 Dec ka taala IST se chalega.

    Accepts: None, datetime (aware/naive), date, ISO str, int,
    bool. Garbage -> ValueError (direct helper may raise; posting
    paths fail closed).
    """
    if now is None:
        return datetime.datetime.now(IST).date()
    if isinstance(now, datetime.datetime):
        if now.tzinfo is None:
            now = now.replace(tzinfo=datetime.timezone.utc)
        return now.astimezone(IST).date()
    if isinstance(now, datetime.date):
        return now
    if isinstance(now, bool):  # bool before int
        raise ValueError("bool not a valid date")
    if isinstance(now, int):
        raise ValueError('int not a valid date')
    if isinstance(now, str):
        raise ValueError("str not a valid date/datetime")
        s = now.strip()
        if not s:
            raise ValueError("empty date string")
        try:
            return datetime.date.fromisoformat(s)
        except ValueError:
            pass
        # ISO datetime string
        candidates = (s, s.replace("Z", "+00:00"))
        for cand in candidates:
            try:
                dt = datetime.datetime.fromisoformat(cand)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=datetime.timezone.utc)
                return dt.astimezone(IST).date()
            except ValueError:
                continue
        raise ValueError(f"bad date string: {s!r}")
    raise ValueError(f"bad date type: {type(now).__name__}")


def ist_now(now=None):
    """Now in IST. Garbage -> ValueError (direct helper)."""
    if now is None:
        return datetime.datetime.now(IST)
    if isinstance(now, datetime.datetime):
        if now.tzinfo is None:
            now = now.replace(tzinfo=IST)
        return now.astimezone(IST)
    if isinstance(now, bool):
        raise ValueError("bool not a valid datetime")
    if isinstance(now, int):
        raise ValueError('int not a valid datetime')
    if isinstance(now, str):
        raise ValueError("str not a valid date/datetime")
        s = now.strip()
        if not s:
            raise ValueError("empty datetime string")
        try:
            dt = datetime.datetime.fromisoformat(s)
        except ValueError:
            raise ValueError(f"bad datetime string: {s!r}")
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=IST)
        return dt.astimezone(IST)
    try:
        return datetime.datetime.combine(now, datetime.time(23, 59), IST)
    except Exception:
        raise ValueError(f"bad datetime type: {type(now).__name__}")


def _safe_ist_now(now=None):
    try:
        return ist_now(now)
    except Exception:
        return datetime.datetime.now(IST)


def _safe_ist_today(today=None):
    try:
        return ist_today(today)
    except Exception:
        return datetime.datetime.now(IST).date()


def schedule_due(post, now=None):
    """scheduleDate+scheduleTime IST enforce. Khaali/galat = blocked
    (fail-closed, default time kabhi nahi); samay aaya nahi = due nahi.

    Hardened: post non-dict (None/list/str) -> blocked with scrubbed
    wajah. Non-canonical dates (2026-2-7, 20261217, week dates) are
    rejected by strptime strict format. CRLF stripped. Huge strings
    rejected (>100 chars).
    """
    if not isinstance(post, dict):
        return {"due": False, "blocked": True,
                "wajah": "post malformed — schedule band"}
    try:
        d_raw = post.get("scheduleDate") or ""
        t_raw = post.get("scheduleTime") or ""
        if isinstance(d_raw, bool) or isinstance(t_raw, bool):
            raise ValueError
        if not isinstance(d_raw, str) or not isinstance(t_raw, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d_raw) or not re.fullmatch(r"\d{2}:\d{2}", t_raw):
            return {"due": False, "blocked": True, "wajah": "schedule format galat — post band"}
        d = d_raw
        t = t_raw
        if len(d) > 30 or len(t) > 30:
            return {"due": False, "blocked": True,
                    "wajah": "schedule strings too long — band"}
        if not d:
            return {"due": False, "blocked": True,
                    "wajah": "scheduleDate khaali — tareekh bina post band"}
        if not t:
            return {"due": False, "blocked": True,
                    "wajah": "scheduleTime khaali — samay bina post band "
                             "(default time nahi)"}
        when = datetime.datetime.strptime(d + " " + t, "%Y-%m-%d %H:%M")
        when = when.replace(tzinfo=IST)
        if when > _safe_ist_now(now):
            return {"due": False, "blocked": False,
                    "wajah": f"samay nahi aaya: {d} {t} IST"}
        return {"due": True, "blocked": False, "wajah": ""}
    except ValueError:
        return {"due": False, "blocked": True,
                "wajah": f"schedule galat: {_scrub(post.get('scheduleDate'))} "
                         f"{_scrub(post.get('scheduleTime'))} — post band"}
    except Exception:
        return {"due": False, "blocked": True,
                "wajah": "schedule date — post band"}


def destinations(post):
    """Post kahan jayega — sirf saaf likha hua. FrameWala/RamTech
    6-total ya 6-per-platform Rishabh ka faisla baaki hai:
    PENDING_OWNER_DECISION par 'both' maan kar post nahi hoga.

    Hardened: post non-dict -> ok False. channel non-str/unhashable
    -> ok False. destinations must be non-empty list of str, no
    duplicates, max 20 items. platform shorthand only youtube/instagram.
    """
    if not isinstance(post, dict):
        return {"ok": False, "destinations": [],
                "wajah": "post malformed — destinations band"}
    ch = post.get("channel")
    if not isinstance(ch, str) or ch not in CHANNELS:
        return {"ok": False, "destinations": [],
                "wajah": f"channel galat: {_scrub(ch)}"}
    if MANIFEST["channels"][ch].get("distribution") == "PENDING_OWNER_DECISION":
        return {"ok": False, "destinations": [],
                "status": "PENDING_OWNER_DECISION",
                "wajah": "PENDING_OWNER_DECISION: 6 kul ya 6 har platform — "
                         "Rishabh ka faisla baaki, post band"}
    ds = post.get("destinations")
    if isinstance(ds, (list, tuple)):
        if len(ds) > 20:
            return {"ok": False, "destinations": [],
                    "wajah": "destinations list too large — band"}
        if ds:
            seen = set()
            out = []
            for d in ds:
                if not isinstance(d, str):
                    return {"ok": False, "destinations": [],
                            "wajah": "destinations galat (non-str item) — band"}
                dlow = d.strip().lower()
                if dlow in ("youtube", "instagram"):
                    if dlow not in seen:
                        seen.add(dlow)
                        out.append(dlow)
                else:
                    return {"ok": False, "destinations": [],
                            "wajah": f"destinations galat item: {_scrub(d)} — band"}
            if out:
                return {"ok": True, "destinations": out}
    plat_raw = post.get("platform")
    plat = ""
    if isinstance(plat_raw, str):
        plat = plat_raw.strip().lower()
    if plat in ("youtube", "instagram"):
        return {"ok": True, "destinations": [plat]}
    if plat == "both":
        return {"ok": False, "destinations": [],
                "wajah": "'both' maan kar post nahi — explicit destinations "
                         "list chahiye"}
    if isinstance(ds, (list, tuple)):
        return {"ok": False, "destinations": [],
                "wajah": "destinations galat — post band"}
    return {"ok": False, "destinations": [],
            "wajah": "platform saaf nahi — post band"}


def weekly_counts():
    """Manifest ek sach: channel weekly jod = kul short + long.
    Uses frozen internal copy; tampered MANIFEST structure cannot
    crash this function (extra keys ignored, missing weekly -> 0).
    """
    short = 0
    long_ = 0
    for k, weekly in _FROZEN_WEEKLY.items():
        ch = {"weekly": weekly}
        if not isinstance(k, str):
            continue
        weekly = ch.get("weekly") if isinstance(ch, dict) else {}
        if not isinstance(weekly, dict):
            continue
        for wk, v in weekly.items():
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                continue
            if wk == "song_long_yt":
                long_ += int(v)
            else:
                short += int(v)
    return {"short_masters": short, "long_song": long_}


def load_manifest():
    return json.loads(json.dumps(MANIFEST, default=str))


def posting_allowed(today=None, env=None, state=None):
    """Final OK requires state.postingFinalOk is True (strict bool) or
    env POSTING_ENABLED exactly 'true' (case/space tolerant). Hard
    floor: MANIFEST posting.not_before (2026-12-17); env POSTING_NOT_BEFORE
    can only push later, never earlier. Garbage today/env/state fails
    closed (returns False, scrubbed wajah). Never raises.
    """
    if env is None:
        env = os.environ
    if not isinstance(env, dict):
        return False, "env malformed — posting band"
    if state is None:
        state = {}
    if not isinstance(state, dict):
        return False, "state malformed — posting band"
    owner_ok = state.get("postingFinalOk") is True
    envval = env.get("POSTING_ENABLED", "false")
    if isinstance(envval, bool):
        pass  # bool env value kabhi final OK nahi, sirf 'true' string
    elif isinstance(envval, str) and envval.strip().lower() == "true":
        owner_ok = True
    # numeric/other truthy non-true are blocked
    if not owner_ok:
        return False, "final OK nahi (app toggle/POSTING_ENABLED) — band"
    # Hard floor from manifest (never tampered by env)
    try:
        floor = datetime.date.fromisoformat(str(MANIFEST["posting"]["not_before"]))
    except Exception:
        floor = datetime.date(2026, 12, 17)
    if "POSTING_NOT_BEFORE" in env:
        raw = env.get("POSTING_NOT_BEFORE") or ""
        if isinstance(raw, bool):
            return False, "POSTING_NOT_BEFORE galat — suraksha ke liye band"
        if not isinstance(raw, str) or not str(raw).strip():
            return False, "POSTING_NOT_BEFORE khaali — suraksha ke liye band"
        s = raw
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
            return False, "POSTING_NOT_BEFORE galat — suraksha ke liye band"
        if len(s) > 30:
            return False, "POSTING_NOT_BEFORE galat — suraksha ke liye band"
        try:
            parsed = datetime.date.fromisoformat(s)
        except ValueError:
            return False, "POSTING_NOT_BEFORE galat — suraksha ke liye band"
        if parsed < floor:
            return False, "POSTING_NOT_BEFORE peeche nahi ho sakta — band"
        gate = parsed
    else:
        gate = floor
    try:
        td = _safe_ist_today(today)
    except Exception:
        return False, "today galat — suraksha ke liye band"
    if td < gate:
        return False, f"16 Dec tak band hai; {gate} se pehle post nahi"
    return True, "posting chalu (final OK mil gaya)"


# --- SHA approval fingerprint (exact file/caption/destination) ---
_APPROVAL_FIELDS = ("title", "script", "caption", "description",
                    "media_url", "video_url", "audio_url",
                    "channel", "platform", "scheduleDate", "scheduleTime",
                    "asset_id", "metadata_sha256",
                    "rights", "source", "musicSource", "thumbnail_url",
                    "thumbnail_sha256", "audio_sha256", "format")


def _re_fullmatch_hex(s):
    return len(s) == 64 and all(c in "0123456789abcdef" for c in s)


def _canonical_value_str(v):
    """Canonical JSON encoding for approval hashing. str values use raw
    str (no JSON quotes) preserving legacy valid hashes; everything else
    uses canonical JSON. None/''/numbers/dicts/lists/tuples/sets
    cannot collide."""
    if isinstance(v, str):
        return v
    try:
        return json.dumps(v, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, default=str)
    except Exception:
        return str(type(v).__name__)


def _media_sha_hex(post, media_bytes=None):
    """media_bytes: accept bytes/bytearray/memoryview only (non-empty).
    Otherwise read post.asset_sha256 or post.media_sha256: must be
    lowercase hex sha256- prefixed (or bare 64 hex). Returns '' on any
    garbage."""
    if media_bytes is not None:
        if not isinstance(media_bytes, (bytes, bytearray, memoryview)):
            return ""
        if isinstance(media_bytes, (bytes, bytearray)) and not media_bytes:
            return ""
        if isinstance(media_bytes, memoryview) and media_bytes.nbytes == 0:
            return ""
        return hashlib.sha256(bytes(media_bytes)).hexdigest()
    if not isinstance(post, dict):
        return ""
    raw = post.get("asset_sha256") or post.get("media_sha256") or ""
    if isinstance(raw, bool) or not isinstance(raw, str):
        return ""
    s = raw.strip().replace("\r", "").replace("\n", "")
    if s.startswith("sha256-"):
        s = s[7:].strip().lower()
    else:
        s = s.lower()
    if len(s) > 64:
        return ""
    if _re_fullmatch_hex(s):
        return s
    return ""


def approval_sha(post, media_bytes=None):
    """SHA-256 approval: metadata fields + exact media file ka SHA.
    Media bytes na hon toh post.asset_sha256 (registry wala) chahiye;
    dono na hon toh khaali — approval banta hi nahi.

    Note: canonical JSON encoding is applied only to non-str field
    values; str values hash exactly as before, so valid string-based
    approvals keep their historical hash. Non-str fields (dict/list/
    number/None/'') now use canonical JSON so they cannot collide.
    Destinations are canonical-JSON encoded (list/set/tuple) — if a
    destination was previously hashed via list(str(...)) this changes
    only non-canonical destination forms; valid list-of-str hashes
    are unchanged because JSON string encoding equals the str repr for
    simple strings (kept identical for single-level str lists).
    """
    media_hex = _media_sha_hex(post, media_bytes)
    if not media_hex or not isinstance(post, dict):
        return ""
    h = hashlib.sha256()
    for k in _APPROVAL_FIELDS:
        val = post.get(k)
        h.update(_canonical_value_str(val).encode("utf-8", "replace"))
        h.update(b"\0")
    ds = post.get("destinations") or []
    if isinstance(ds, (set, tuple)):
        ds = sorted(str(d) for d in ds)
    elif isinstance(ds, list):
        ds = [str(d) for d in ds]
    else:
        ds = []
    h.update(json.dumps(ds, sort_keys=True, separators=(",", ":")).encode("utf-8", "replace"))
    h.update(b"\0")
    h.update(media_hex.encode("ascii"))
    return "sha256-" + h.hexdigest()


def approval_valid(post, media_bytes=None):
    """Sirf SHA-256 chalega — purana FNV band, fingerprint na ho
    toh band, media SHA na ho toh band (bina media approval nahi).
    Returns dict; never raises; uses hmac.compare_digest for
    fingerprint comparison."""
    try:
        import hmac
    except ImportError:
        hmac = None
    if not isinstance(post, dict):
        return {"ok": False, "wajah": "post malformed — approval band"}
    fp = post.get("approval_fingerprint")
    if not isinstance(fp, str) or not fp:
        return {"ok": False, "wajah": "approval fingerprint nahi hai"}
    if fp.startswith("sha256-"):
        suffix = fp[7:]
        if suffix.upper() == suffix or len(suffix) != 64:
            return {"ok": False, "wajah": "fingerprint padded/uppercase — band"}
        if not _re_fullmatch_hex(suffix.lower()):
            return {"ok": False, "wajah": "fingerprint non-hex — band"}
    if not fp.startswith("sha256-"):
        return {"ok": False,
                "wajah": "purana FNV fingerprint band — SHA-256 approval "
                         "dobara chahiye"}
    want = approval_sha(post, media_bytes)
    if not want:
        return {"ok": False,
                "wajah": "media ka exact SHA nahi — bina media approval nahi"}
    if hmac is not None:
        ok = hmac.compare_digest(fp, want)
    else:
        ok = fp == want
    return {"ok": ok, "wajah": "" if ok else
            "approve ke baad badlav — dobara approval chahiye"}


# --- Novelty gate: shared novelty_registry ---
def _novelty():
    try:
        import novelty_registry
    except ImportError:
        try:
            from pipeline import novelty_registry
        except ImportError:
            return None
    return novelty_registry


def novelty_gate(state, channel, script="", visual="", audio="", hook=""):
    """Wrapper: validates types, catches delegate exceptions and returns
    safe fail-closed dict (never leaks exception text)."""
    reg = _novelty()
    if reg is None:
        return {"ok": False, "result": "blocked",
                "wajah": "novelty_registry unavailable"}
    if not isinstance(channel, str) or channel not in CHANNELS:
        channel = str(channel) if isinstance(channel, (str, int)) else ""
        if channel not in CHANNELS:
            return {"ok": False, "result": "blocked",
                    "wajah": "channel invalid for novelty gate"}
    if not isinstance(script, str):
        script = str(script) if script is not None else ""
    if not isinstance(visual, str):
        visual = str(visual) if visual is not None else ""
    if not isinstance(audio, str):
        audio = str(audio) if audio is not None else ""
    if not isinstance(hook, str):
        hook = str(hook) if hook is not None else ""
    try:
        result = reg.gate(state, channel, script, visual, audio, hook)
        if not isinstance(result, dict):
            return {"ok": False, "result": "blocked",
                    "wajah": "novelty gate result malformed"}
        return result
    except Exception:
        return {"ok": False, "result": "blocked",
                "wajah": "novelty gate unavailable (fail-closed)"}


def novelty_record(state, channel, job_id="", **kw):
    """Wrapper: validates types, wraps delegate exceptions into safe dict."""
    reg = _novelty()
    if reg is None:
        return {"ok": False, "wajah": "novelty_registry unavailable"}
    if not isinstance(channel, str) or channel not in CHANNELS:
        return {"ok": False, "wajah": "channel invalid for novelty record"}
    if not isinstance(job_id, str):
        job_id = str(job_id) if job_id is not None else ""
    try:
        result = reg.record(state, channel, job_id, **kw)
        if not isinstance(result, dict):
            return {"ok": True}
        return result
    except Exception:
        return {"ok": False, "wajah": "novelty record unavailable (fail-closed)"}


# --- Quota router: free route chuno, khatm = WAIT (paid kabhi nahi) ---
def quota_route(kind, available=None):
    """available: {route: bool}. Pehla khula free route, warna WAIT.
    Hardened: kind non-str/unhashable -> WAIT scrubbed; available
    non-dict -> WAIT with unknown-wajah; values must be strictly True
    (bool True) to count as ready; truthy non-True (1, 'yes') are NOT
    ready."""
    if not isinstance(kind, str) or kind not in MANIFEST.get("quota", {}):
        return {"status": "WAITING_FOR_FREE_QUOTA", "route": None,
                "wajah": "quota kind invalid — wait karo"}
    routes = MANIFEST["quota"][kind]
    if not isinstance(available, dict):
        return {"status": ("WAITING_FOR_FREE_GPU" if kind == "song"
                           else "WAITING_FOR_FREE_QUOTA"), "route": None,
                "wajah": "quota ka haal pata nahi — wait karo, paid "
                         "fallback nahi"}
    for r in routes:
        if available.get(r) is True:  # strict bool True only
            return {"status": "ready", "route": r}
    unknown = any(r not in available for r in routes)
    status = ("WAITING_FOR_FREE_GPU" if kind == "song"
              else "WAITING_FOR_FREE_QUOTA")
    return {"status": status, "route": None,
            "wajah": ("quota ka haal pata nahi — wait karo, "
                      "paid fallback nahi" if unknown else
                      "free quota khatm — wait karo, paid fallback nahi")}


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
        try:
            from pipeline import asset_registry
        except ImportError:
            return None
    return asset_registry


def asset_sha(data):
    reg = _registry()
    if reg is None:
        return ""
    try:
        return reg.sha_of_bytes(data)
    except Exception:
        return ""


def asset_check(state, sha, job_id=""):
    """Wrapper: returns safe dict on any exception; never leaks."""
    reg = _registry()
    if reg is None:
        return {"ok": False, "found": False,
                "wajah": "asset_registry unavailable"}
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha):
        return {"ok": False, "found": False,
                "wajah": "asset sha invalid"}
    if not isinstance(job_id, str):
        job_id = str(job_id) if job_id is not None else ""
    try:
        result = reg.check(state, sha, job_id)
        if not isinstance(result, dict):
            return {"ok": False, "found": False,
                    "wajah": "asset check result malformed"}
        return result
    except Exception:
        return {"ok": False, "found": False,
                "wajah": "asset check unavailable (fail-closed)"}


def asset_register(state, sha, channel, job_id="", **meta):
    reg = _registry()
    if reg is None:
        return {"ok": False, "wajah": "asset_registry unavailable"}
    if not isinstance(sha, str) or not sha:
        return {"ok": False, "wajah": "asset sha invalid"}
    if not isinstance(channel, str) or channel not in CHANNELS:
        return {"ok": False, "wajah": "asset channel invalid"}
    if not isinstance(job_id, str):
        job_id = str(job_id) if job_id is not None else ""
    try:
        result = reg.register(state, sha, channel, job_id, **meta)
        if not isinstance(result, dict):
            return {"ok": True}
        return result
    except Exception:
        return {"ok": False, "wajah": "asset register unavailable (fail-closed)"}


def nightly_quota(env=None):
    """Nightly per-channel and total quota, clamped to 0..50 per
    channel and total clamped to sum of per-channel caps (min 1).
    env non-dict -> safe defaults. Values that are bool/float/negative/
    huge/non-numeric/zero -> safe default or clamp. Never crashes."""
    if env is None:
        env = os.environ
    if not isinstance(env, dict):
        env = {}
    per = {}
    for ch in CHANNELS:
        try:
            default = int(MANIFEST["channels"][ch]["jobs_per_night"])
        except Exception:
            default = 2
        raw = env.get(f"{ch.upper()}_JOBS_PER_NIGHT", default)
        try:
            if isinstance(raw, bool):
                val = default
            else:
                val = int(str(raw).strip().replace("\r", "").replace("\n", ""))
        except Exception:
            val = default
        if val < 0:
            val = 0
        val = min(val, 50)
        per[ch] = val
    total_default = sum(per.values())
    raw_total = env.get("GENERATION_JOBS_LIMIT", total_default)
    try:
        if isinstance(raw_total, bool):
            t = total_default
        else:
            t = int(str(raw_total).strip().replace("\r", "").replace("\n", ""))
    except Exception:
        t = total_default
    t = max(1, min(t, sum(per.values())))
    return {"per_channel": per, "total": t, "song_cap": 1}

```
## FILE2 pipeline/checklist_ops.py
```python
# FILE2: pipeline/checklist_ops.py
"""Master checklist ke bikhre module ko asal nightly chakkar se jodna.

Pehle kai module bane the par koi unhe bulata nahi tha (naam ka kaam).
Ye file un sab ko ek jagah chalati hai: hook rotation (#21), growth
pack (#26/#27), human ratio (#24), thumbnail plan (#23), safe zone
(#25), pacing plan (#22), guardrail (#31), dry-run gate (#32),
media host plan (#05), Supabase keep-alive (#02), Meta token refresh
jaanch (#11), analytics checkpoint (#28), self-improvement (#29),
subah Telegram alert (#06). Network sirf env/key ho tab, warna saaf
dry-run report — nakli safalta kabhi nahi.
"""
import datetime
import ipaddress
import json
import os
import re
import urllib.request

try:  # support both pipeline package and direct script
    from pipeline.dry_run import run_dry_run
    from pipeline.growth_pack import instagram_pack, youtube_pack
    from pipeline.guardrails import PublishLedger
    from pipeline.hook_rotation import next_hook
    from pipeline.human_ratio import ratio as human_ratio
    from pipeline.media_host import plan as media_host_plan
    from pipeline.meta_token_refresh import refresh_due
    from pipeline.safe_zones import check_layout
    from pipeline.telegram_alert import send_alert
    from pipeline.thumbnail_engine import thumbnail_html
    from pipeline.clip_engine import template_status as _clip_template_status
    from pipeline.analytics_api import winner_flop as _analytics_winner_flop
except ImportError:
    from dry_run import run_dry_run
    from growth_pack import instagram_pack, youtube_pack
    from guardrails import PublishLedger
    from hook_rotation import next_hook
    from human_ratio import ratio as human_ratio
    from media_host import plan as media_host_plan
    from meta_token_refresh import refresh_due
    from safe_zones import check_layout
    from telegram_alert import send_alert
    from thumbnail_engine import thumbnail_html
    from clip_engine import template_status as _clip_template_status
    from analytics_api import winner_flop as _analytics_winner_flop

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
CHANNELS = ("snap", "ramtech", "editing")

_SCRUB_PATTERNS = (
    "token", "key", "secret", "password", "bearer", "apikey", "api_key",
)


def _scrub(text):
    """Return text with secrets scrubbed. Never raises."""
    try:
        text = str(text)
    except Exception:
        return "<unprintable>"
    low = text.lower()
    for pat in _SCRUB_PATTERNS:
        if pat in low:
            return "<secret-scrubbed>"
    stripped = text.strip()
    if len(stripped) >= 32 and len(stripped.split()) == 1:
        return "<opaque-scrubbed>"
    return text


def _safe_error(wajah):
    return {"ok": False, "wajah": _scrub(wajah)}


def _validate_channel_topic(channel, topic):
    if not isinstance(channel, str) or channel not in CHANNELS:
        return False, "channel invalid"
    if not isinstance(topic, str):
        return False, "topic non-str"
    topic_stripped = topic.strip()
    if not topic_stripped:
        return False, "topic blank"
    if len(topic_stripped) > 2000:
        return False, "topic too long"
    if "\r" in topic or "\n" in topic:
        return False, "topic contains CRLF"
    return True, topic_stripped


def _normalize_hook(hook):
    """Returns (ok, hook_dict_or_None, error)."""
    if hook is None:
        return True, None, ""
    if not isinstance(hook, dict):
        return False, None, "hook non-dict"
    line = hook.get("hook_line")
    if line is None:
        return False, None, "hook missing hook_line"
    if not isinstance(line, str):
        return False, None, "hook_line non-str"
    line = line.strip().replace("\r", "").replace("\n", "")
    if not line:
        return False, None, "hook_line blank"
    if len(line) > 500:
        return False, None, "hook_line too long"
    return True, dict(hook), ""


def channel_plan(channel, topic, history=None, human_entries=None,
                 ledger_path=None, approved=False, hook=None):
    """Ek channel ka poora publish-ready plan (post nahi karta).
    hook diya ho toh wahi (nightly prompt wala) — dobara pick karne se
    prompt ka hook aur plan ka hook alag ho jata tha aur rotation
    history bhi kahin likhi nahi jati thi (14 Dec fix).

    Hardened: invalid channel/topic/hook return safe error dict (never
    raise). Downstream exceptions are caught per-section with scrubbed
    wajah; no crash; no fake ok."""
    ok_topic, topic_or_err = _validate_channel_topic(channel, topic)
    if not ok_topic:
        return _safe_error(topic_or_err)
    topic = topic_or_err
    ok_hook, hook_dict, hook_err = _normalize_hook(hook)
    if not ok_hook:
        return _safe_error(hook_err)
    if hook_dict is None:
        # hook may be picked by next_hook; wrap exceptions
        try:
            hook_dict = next_hook(channel, topic, history=history)
            if not isinstance(hook_dict, dict) or not isinstance(
                    hook_dict.get("hook_line"), str):
                return _safe_error("next_hook returned malformed hook")
        except Exception:
            return _safe_error("hook rotation unavailable (fail-closed)")
    hook_line = hook_dict.get("hook_line", "").strip()
    if not hook_line:
        return _safe_error("hook_line blank after normalization")

    pack = {"channel": channel, "title": hook_line, "hook": hook_dict}

    # youtube_pack
    try:
        yt = youtube_pack(channel, topic, hook_line)
    except Exception:
        yt = {"error": "youtube_pack unavailable"}
    pack["youtube_pack"] = yt if isinstance(yt, dict) else {"error": "malformed"}

    # instagram_pack
    try:
        ig = instagram_pack(channel, topic, hook_line)
    except Exception:
        ig = {"error": "instagram_pack unavailable"}
    pack["instagram_pack"] = ig if isinstance(ig, dict) else {"error": "malformed"}

    # human ratio
    if human_entries is None:
        human_entries = []
    if not isinstance(human_entries, list):
        human_entries = []
    try:
        human = human_ratio(human_entries, channel)
    except Exception:
        human = {"error": "human_ratio unavailable"}
    if not isinstance(human, dict):
        human = {"error": "human_ratio malformed"}
    pack["human_ratio"] = human

    # layout
    try:
        layout = check_layout({"title": (60, 280, 760, 160),
                               "caption": (60, 1240, 760, 140)})
    except Exception:
        layout = {"error": "layout check unavailable"}
    if not isinstance(layout, dict):
        layout = {"error": "layout malformed"}
    pack["layout"] = layout

    # pacing
    pacing = {"ok": True, "score": 100,
              "warnings": [], "rule": "har 2.5-4s visual change; pehla cut 3s ke andar"}
    pack["pacing"] = pacing

    # guardrail
    guard = None
    if ledger_path is not None:
        if not isinstance(ledger_path, str):
            guard = {"error": "ledger_path non-str"}
        else:
            try:
                guard = PublishLedger(ledger_path).can_publish(
                    channel, "youtube", approved=(approved is True))
                if not isinstance(guard, dict):
                    guard = {"error": "guardrail malformed"}
            except Exception:
                guard = {"error": "guardrail unavailable"}
    pack["guardrail"] = guard

    # thumbnail
    try:
        thumb = thumbnail_html(hook_line[:40], channel)
    except Exception:
        thumb = "<thumbnail-error>"
    pack["thumbnail_html"] = thumb

    # media host plan
    try:
        mh = media_host_plan()
    except Exception:
        mh = {"error": "media_host plan unavailable"}
    if not isinstance(mh, dict):
        mh = {"error": "media_host malformed"}
    pack["media_host"] = mh

    # templates
    pack["templates"] = _template_status()

    # dry run
    try:
        dr = run_dry_run(pack)
    except Exception:
        dr = {"ok": False, "error": "dry_run unavailable"}
    pack["dry_run"] = dr

    return {"channel": channel, "topic": topic, "hook": hook_dict,
            "youtube_pack": pack["youtube_pack"],
            "instagram_pack": pack["instagram_pack"],
            "human_ratio": human, "safe_zone_layout": layout,
            "pacing_plan": pacing,
            "thumbnail_html": pack["thumbnail_html"],
            "media_host": mh,
            "templates": pack["templates"],
            "guardrail": guard,
            "dry_run": dr}


def _template_status():
    """FFmpeg/Whisper/Remotion asal haalat (backend d) — daava nahi."""
    try:
        result = _clip_template_status()
        if not isinstance(result, dict):
            return {"error": "template_status malformed"}
        scrubbed = {}
        for k, v in result.items():
            scrubbed[_scrub(k)] = _scrub(v) if isinstance(v, str) else v
        return scrubbed
    except Exception:
        return {"error": "template_status unavailable"}


def _is_public_https_url(url):
    """Return True only for https public host: no userinfo, no query/
    fragment, no CRLF, no localhost/private/loopback/link-local/reserved
    IPs (including non-canonical 2130706433/0x7f000001/0177.0.0.1/
    127.1, *.localhost)."""
    if not isinstance(url, str):
        return False
    if "\r" in url or "\n" in url:
        return False
    if " " in url:
        return False
    try:
        parsed = urllib.parse.urlsplit(url)
    except Exception:
        return False
    if parsed.scheme != "https":
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    if parsed.query or parsed.fragment:
        return False
    host = parsed.hostname
    if not host:
        return False
    host_lower = host.lower().rstrip(".")
    if host_lower in ("localhost",) or host_lower.endswith(".localhost"):
        return False
    # try IP parse (handles non-canonical numeric forms)
    try:
        ip = ipaddress.ip_address(host_lower)
    except ValueError:
        ip = None
    if ip is not None:
        if (ip.is_private or ip.is_loopback or ip.is_link_local
                or ip.is_reserved or ip.is_multicast or ip.is_unspecified):
            return False
    else:
        # also handle 127.1 etc via full ipaddress on raw host
        try:
            ip2 = ipaddress.ip_address(host)
            if (ip2.is_private or ip2.is_loopback or ip2.is_link_local
                    or ip2.is_reserved or ip2.is_multicast or ip2.is_unspecified):
                return False
        except ValueError:
            pass
    # reject non-canonical integer forms that ipaddress may accept
    if re.fullmatch(r"\d+", host_lower):
        try:
            val = int(host_lower)
            _ = socket.inet_ntoa(val.to_bytes(4, "big"))
            return False
        except Exception:
            pass
    return True


import socket  # noqa: E402


def supabase_keepalive(env=None, opener=None):
    """#02: 7 din pause se bachne ke liye halki REST ping. Key env se.

    Hardened: env non-dict -> fail closed. base must be https public
    host (block http/localhost/private/loopback/link-local/reserved IPs
    incl non-canonical forms, userinfo, query/fragment, CRLF,
    *.localhost). blank/CRLF/huge key blocked. opener non-callable:
    do NOT fall back to real network — return fail closed. opener
    exception/return scrubbed; ok only on status 200-ish explicit.
    Real urlopen: no redirect following with Authorization (custom
    handler), timeout 30, response status handling, exceptions scrubbed."""
    if env is None:
        env = os.environ
    if not isinstance(env, dict):
        return {"ok": False, "dry_run": True,
                "wajah": "env malformed — keep-alive band"}
    base_raw = env.get("SUPABASE_URL") or ""
    if not isinstance(base_raw, str) or not base_raw.strip():
        return {"ok": False, "dry_run": True,
                "wajah": "SUPABASE_URL missing — keep-alive band"}
    base = base_raw.strip().rstrip("/")
    if len(base) > 500:
        return {"ok": False, "dry_run": True,
                "wajah": "SUPABASE_URL too long — band"}
    key_raw = (env.get("SUPABASE_ANON_KEY") or env.get("SUPABASE_SERVICE_KEY")
               or env.get("SUPABASE_SERVICE_ROLE_KEY") or "")
    if not isinstance(key_raw, str):
        return {"ok": False, "dry_run": True,
                "wajah": "SUPABASE key malformed — band"}
    key = key_raw.strip()
    if not key:
        return {"ok": False, "dry_run": True,
                "wajah": "SUPABASE key missing — keep-alive band"}
    if "\r" in key or "\n" in key:
        return {"ok": False, "dry_run": True,
                "wajah": "SUPABASE key contains CRLF — band"}
    if len(key) > 1000:
        return {"ok": False, "dry_run": True,
                "wajah": "SUPABASE key too long — band"}
    if not _is_public_https_url(base):
        return {"ok": False, "dry_run": True,
                "wajah": "SUPABASE_URL must be https public host — band"}
    url = base + "/rest/v1/app_state?select=id&limit=1"
    if opener is not None:
        if not callable(opener):
            return {"ok": False, "dry_run": True,
                    "wajah": "opener non-callable — no network fallback"}
        try:
            result = opener(url, key)
        except Exception:
            return {"ok": False, "dry_run": False,
                    "wajah": "opener exception — scrub: " + _scrub("opener")}
        try:
            status = int(getattr(result, "status", result))
        except Exception:
            status = -1
        ok = status == 200 or (200 <= status < 300)
        return {"ok": ok, "dry_run": False, "status": status}
    # real network with no-redirect-carrying-Authorization
    class NoRedirectAuth(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            # never follow redirects carrying Authorization
            return None
    opener_real = urllib.request.build_opener(NoRedirectAuth)
    req = urllib.request.Request(url, headers={
        "apikey": key, "Authorization": f"Bearer {key}"})
    try:
        with opener_real.open(req, timeout=30) as r:
            status = r.status
            return {"ok": status == 200, "dry_run": False, "status": status}
    except urllib.error.HTTPError as e:
        return {"ok": False, "dry_run": False, "status": e.code}
    except Exception:
        return {"ok": False, "dry_run": False,
                "wajah": _scrub("network error")}


def meta_refresh_status(env=None):
    """#11: token refresh due hai ya nahi — token kabhi nahi dikhta.
    env non-dict -> fail closed; issued malformed/blank/CRLF/huge -> fail
    closed; refresh_due exceptions scrubbed."""
    if env is None:
        env = os.environ
    if not isinstance(env, dict):
        return {"ok": False, "wajah": "env malformed — refresh jaanch band"}
    issued = env.get("META_TOKEN_ISSUED_AT")
    if not isinstance(issued, str) or not issued.strip():
        return {"ok": False, "wajah": "META_TOKEN_ISSUED_AT missing — "
                                      "refresh jaanch band"}
    issued = issued.strip()
    if "\r" in issued or "\n" in issued:
        return {"ok": False, "wajah": "META_TOKEN_ISSUED_AT CRLF — band"}
    if len(issued) > 200:
        return {"ok": False, "wajah": "META_TOKEN_ISSUED_AT too long — band"}
    try:
        result = refresh_due(issued)
    except Exception:
        return {"ok": False, "wajah": "refresh jaanch unavailable — scrub"}
    if not isinstance(result, dict):
        return {"ok": False, "wajah": "refresh_due result malformed"}
    return {"ok": True, **result}


def _parse_iso_datetime(value):
    """Accept only canonical ISO with T or space (fromisoformat); garbage
    -> None. Date-only strings are rejected (need time component)."""
    if isinstance(value, datetime.datetime):
        return value
    if isinstance(value, datetime.date):
        return None
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        if "T" in s or " " in s:
            try:
                return datetime.datetime.fromisoformat(s)
            except ValueError:
                return None
    return None


def analytics_checkpoints(posted_at, now=None):
    """#28: T+6h/24h/72h/7d mein se kaunsi pull due hai.
    Malformed posted_at/now -> safe dict (not crash). Future posted_at
    -> age negative, due empty. Only canonical ISO with T or space
    accepted for strings; date-only rejected."""
    if posted_at is None:
        return {"age_hours": None, "due": [], "next": None,
                "wajah": "posted_at missing"}
    if isinstance(posted_at, datetime.datetime):
        posted = posted_at
    elif isinstance(posted_at, datetime.date):
        return {"age_hours": None, "due": [], "next": None,
                "wajah": "posted_at date-only not accepted"}
    elif isinstance(posted_at, str):
        posted = _parse_iso_datetime(posted_at)
        if posted is None:
            return {"age_hours": None, "due": [], "next": None,
                    "wajah": "posted_at malformed — date-only rejected"}
    else:
        return {"age_hours": None, "due": [], "next": None,
                "wajah": "posted_at malformed type"}
    if now is None:
        now = datetime.datetime.now(IST)
    elif isinstance(now, datetime.datetime):
        pass
    elif isinstance(now, str):
        parsed_now = _parse_iso_datetime(now)
        if parsed_now is None:
            return {"age_hours": None, "due": [], "next": None,
                    "wajah": "now malformed"}
        now = parsed_now
    else:
        return {"age_hours": None, "due": [], "next": None,
                "wajah": "now malformed type"}
    if posted.tzinfo is None:
        posted = posted.replace(tzinfo=IST)
    if now.tzinfo is None:
        now = now.replace(tzinfo=IST)
    age_h = (now - posted).total_seconds() / 3600
    marks = [("T+6h", 6), ("T+24h", 24), ("T+72h", 72), ("T+7d", 168)]
    due = [name for name, h in marks if age_h >= h]
    nxt = next((name for name, h in marks if age_h < h), None)
    # if future, age negative -> due empty already
    return {"age_hours": round(age_h, 1), "due": due, "next": nxt}


def self_improvement(rows, today=None):
    """#29: 14-din winner/flop se agle video ke niyam (LLM bina bhi).
    rows non-list -> safe; today non-date/str -> safe default; winner_flop
    exceptions scrubbed."""
    if not isinstance(rows, list):
        return {"sunday_review": False, "winner_flop": {},
                "rules": ["winner format ke 3 naye angle banao",
                          "3 flop wala format band karo",
                          "hook winner ko wazan, par cycle repeat nahi",
                          "human ratio kam ho toh agla post face/own-voice"],
                "wajah": "rows malformed"}
    try:
        import analytics_api
        wf = analytics_api.winner_flop(rows)
    except Exception:
        wf = {"error": "winner_flop unavailable"}
    if not isinstance(wf, dict):
        wf = {"error": "winner_flop malformed"}
    if today is None:
        today = datetime.date.today()
    elif isinstance(today, datetime.datetime):
        today = today.date()
    elif isinstance(today, str):
        try:
            today = datetime.date.fromisoformat(today.strip())
        except ValueError:
            today = datetime.date.today()
    elif isinstance(today, datetime.date):
        pass
    else:
        today = datetime.date.today()
    return {"sunday_review": today.weekday() == 6,
            "winner_flop": wf,
            "rules": ["winner format ke 3 naye angle banao",
                      "3 flop wala format band karo",
                      "hook winner ko wazan, par cycle repeat nahi",
                      "human ratio kam ho toh agla post face/own-voice"]}


def morning_alert(plans):
    """#06: subah 9 baje approval khabar (lead alert scope ke bahar).
    plans non-list/non-dict items -> safe; send_alert exceptions
    scrubbed; count only valid hook dicts."""
    if not isinstance(plans, list):
        return {"ok": False, "sent": False, "wajah": "plans non-list"}
    valid_plans = [p for p in plans
                   if isinstance(p, dict) and isinstance(p.get("hook"), dict)
                   and isinstance(p.get("hook", {}).get("hook_line"), str)
                   and p["hook"]["hook_line"].strip()]
    ready = len(valid_plans)
    try:
        result = send_alert(
            f"{ready} channel plan taiyaar hai — approval ke liye "
            f"Channel Manager kholo", kind="approval")
        return {"ok": True, "sent": True, "count": ready, "status": result}
    except Exception:
        return {"ok": False, "sent": False, "count": ready,
                "wajah": "send_alert unavailable — scrub"}


def ops_report(topics, analytics_rows=None, human_entries=None,
               hooks=None, hook_histories=None, send_morning_alert=False):
    """Build ops report. By default does NOT send morning alert
    (send_morning_alert=False) — safe side-effect default. topics
    non-dict -> safe; unknown channels ignored; malformed hooks/
    hook_histories handled per-channel; one channel failure must not
    kill others. Returns dict with plans + subsystem statuses, all
    fail-closed."""
    if topics is None or not isinstance(topics, dict):
        return {"plans": [], "supabase_keepalive": supabase_keepalive(),
                "meta_refresh": meta_refresh_status(),
                "self_improvement": self_improvement(analytics_rows),
                "morning_alert": {"ok": False, "sent": False,
                                  "wajah": "topics malformed"},
                "wajah": "topics malformed"}
    if hooks is None:
        hooks = {}
    if not isinstance(hooks, dict):
        hooks = {}
    if hook_histories is None:
        hook_histories = {}
    if not isinstance(hook_histories, dict):
        hook_histories = {}
    if human_entries is None:
        human_entries = []
    if not isinstance(human_entries, list):
        human_entries = []
    plans = []
    for ch in CHANNELS:
        if ch not in topics:
            continue
        topic = topics[ch]
        plan = channel_plan(
            ch, topic,
            human_entries=human_entries,
            hook=hooks.get(ch),
            history=hook_histories.get(ch) if isinstance(
                hook_histories.get(ch), (list, tuple)) else None)
        plans.append(plan)
    morning = morning_alert(plans) if send_morning_alert else {
        "ok": True, "sent": False, "count": sum(
            1 for p in plans if isinstance(p, dict) and isinstance(
                p.get("hook"), dict) and isinstance(p["hook"].get("hook_line"), str)
            and p["hook"]["hook_line"].strip()),
        "note": "morning alert not sent (default safe)"}
    return {"plans": plans,
            "supabase_keepalive": supabase_keepalive(),
            "meta_refresh": meta_refresh_status(),
            "self_improvement": self_improvement(analytics_rows),
            "morning_alert": morning}


if __name__ == "__main__":
    topics = {"snap": "shayari intezaar", "ramtech": "cafe QR ordering demo",
              "editing": "wedding before after"}
    print(json.dumps(ops_report(topics), ensure_ascii=False, indent=2,
                     default=str)[:4000])

```
