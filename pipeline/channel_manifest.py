import re
from collections.abc import Mapping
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
    "weekly": {"short_masters": 18, "long_song": 1},  # Snap 6 short + FrameWala 6 + RamTech 6 + Shanivaar song long/IG short (16 Dec cadence)
    "channels": {
        "snap": {"name": "SnapBakchod", "handle": "@snapbakchod",
                 "weekly": {"shayari": 3, "comedy": 3, "song_teaser_ig": 1,
                            "song_long_yt": 1}, "jobs_per_night": 1},
        # Faisla 15 Dec 2026: FrameWala final; har channel 6 video/week
        # HAR platform par alag (YouTube 6 + Instagram 6 = 12 post,
        # 6 master). Quota block hata diya gaya hai.
        "editing": {"name": "FrameWala", "handle": "@framewala.editing",
                    "weekly": {"reels": 6, "reels_per_platform": 6},
                    "jobs_per_night": 1,
                    "distribution": "per_platform_separate"},
        "ramtech": {"name": "RamTech Labs", "handle": "@ramtechlabs",
                    "weekly": {"reels": 6, "reels_per_platform": 6},
                    "jobs_per_night": 1,
                    "distribution": "per_platform_separate"},
    },
    "novelty_cooldown": 60,
    # Phase A-C (18 Dec 2026): rendered effect registry + 50-cooldown ledger.
    # Asal suchi pipeline/effect_registry.py se banti hai; yahan sirf
    # version/window/ledger-key ka sach hai taaki UI/manifest sync rahe.
    "effect_registry": {"version": 2, "cooldown_window": 50,
                        "ledger_key": "effectCooldownLedger",
                        "source": "pipeline/effect_registry.py"},
    # Phase D-F (16 Dec 2026): channel production + performance
    # learning + 10 sample/channel proof. Asal code
    # pipeline/phase_df.py; flag PHASE_DF_ENABLED exact "true"
    # bina nightly mein band. Sample saboot plan-star ka hai,
    # asal media saboot nahi.
    "phase_df": {"version": 1, "flag": "PHASE_DF_ENABLED",
                 "samples_per_channel": 10,
                 "learning_key": "performanceLearning",
                 "source": "pipeline/phase_df.py"},
    "quota": {  # free routes; khatm = wait, paid kabhi nahi
        # 16 Dec 2026: HF ZeroGPU pool exhausted. Re-enable only after
        # verified quota reset; current selectable free route is Kaggle.
        "song": ["kaggle"],
        "image": ["cloudflare_flux", "agnes"],  # CF -> Agnes backup
        "script": ["gemini", "groq", "nvidia", "gemini-hard", "local"],
        "voice": ["edge_tts"],
    },
}
CHANNELS = tuple(MANIFEST["channels"])
# Snap: 6 short (3 shayari+3 comedy) + Shanivaar song long; IG short long se
# nikla derivative hai, alag short master nahi. Baaki 6-6, Sunday rest.
_FROZEN_WEEKLY = {"snap": {"shayari": 3, "comedy": 3, "song_long_yt": 1}, "editing": {"reels": 6}, "ramtech": {"reels": 6}}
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

    Accepts: None, datetime (aware/naive), date. Garbage -> ValueError
    (direct helper may raise; posting paths fail closed).
    """
    if now is None:
        return datetime.datetime.now(IST).date()
    if isinstance(now, datetime.datetime):
        if now.tzinfo is None:
            now = now.replace(tzinfo=IST)
        return now.astimezone(IST).date()
    if isinstance(now, datetime.date):
        return now
    if isinstance(now, bool):  # bool before int
        raise ValueError("bool not a valid date")
    if isinstance(now, int):
        raise ValueError('int not a valid date')
    if isinstance(now, str):
        raise ValueError("str not a valid date/datetime")
    raise ValueError(f"bad date type: {type(now).__name__}")


def ist_now(now=None):
    """Now in IST. Garbage -> ValueError (direct helper)."""
    if now is None:
        return datetime.datetime.now(IST)
    if isinstance(now, datetime.datetime):
        if now.tzinfo is None:
            now = now.replace(tzinfo=IST)
        return now.astimezone(IST)
    if isinstance(now, datetime.date) and not isinstance(now, datetime.datetime):
        raise ValueError("date not a valid datetime")
    if isinstance(now, bool):
        raise ValueError("bool not a valid datetime")
    if isinstance(now, int):
        raise ValueError('int not a valid datetime')
    if isinstance(now, str):
        raise ValueError("str not a valid date/datetime")
    raise ValueError(f"bad datetime type: {type(now).__name__}")


def schedule_due(post, now=None):
    """scheduleDate+scheduleTime IST enforce. Khaali/galat = blocked
    (fail-closed, default time kabhi nahi); samay aaya nahi = due nahi.

    Hardened: post non-dict (None/list/str) -> blocked with scrubbed
    wajah. Non-canonical dates (2026-2-7, 20261217, week dates) are
    rejected by strptime strict format. CRLF stripped. Huge strings
    rejected (>100 chars). Garbage now -> blocked (fail-closed).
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
            return {"due": False, "blocked": True, "wajah": "scheduleTime/schedule format galat — post band"}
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
        try:
            now_ist = ist_now(now)
        except Exception:
            return {"due": False, "blocked": True,
                    "wajah": "now galat — schedule band"}
        if when > now_ist:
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
    """Post kahan jayega — sirf saaf likha hua. Faisla 15 Dec 2026:
    FrameWala/RamTech har platform par 6/week alag; quota block nahi.
    Phir bhi 'both' maan kar post nahi hoga — explicit destinations
    ya ek platform saaf likhna hoga (suraksha).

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
            if wk == "reels_per_platform":
                continue  # wahi 6 master, har platform par alag post
            if wk == "song_long_yt":
                long_ += int(v)
            else:
                short += int(v)
    return {"short_masters": short, "long_song": long_}


def load_manifest():
    return json.loads(json.dumps(MANIFEST, default=str))


def effect_registry_snapshot(state=None):
    """Phase C sync: registry + ledger haal, effect_registry se.
    Module na mile toh fail-closed khaali snapshot (nakli suchi nahi)."""
    try:
        try:
            import effect_registry
        except ImportError:
            from pipeline import effect_registry
        return effect_registry.sync_snapshot(state)
    except Exception:
        return {"version": 2, "cooldown_window": 50,
                "ledger_key": "effectCooldownLedger", "effects": [],
                "rendered_effects_per_format": 1024,
                "rendered_effect_pool_size": 17408,
                "ledger": {"window": 50, "total_recorded": 0,
                           "recent_effect_ids": [],
                           "blocked_effect_ids": [],
                           "recent_rendered_signatures": [],
                           "rendered_effects_per_format": 1024,
                           "rendered_effect_pool_size": 17408,
                           "available_recipe_effect_ids": [],
                           "available_style_effect_ids": []}}


def posting_allowed(today=None, env=None, state=None):
    """Ek canonical posting taala (posting_lock) — Run #79.

    Kill switch, POSTING_ENABLED exactly 'true' (case-insensitive, no
    trim), state.postingFinalOk strict True, date floor (manifest
    2026-12-17; env sirf aage badha sakti hai). Fail-closed, never raises.
    """
    if env is None:
        env = os.environ
    if state is None:
        state = {}
    try:
        import posting_lock
        allowed, why = posting_lock.evaluate(today=today, state=state,
                                             env=env)
    except Exception:
        return False, "posting lock jaanch fail (fail-closed)"
    return bool(allowed is True), str(why)


# --- SHA approval fingerprint (exact file/caption/destination) ---
_APPROVAL_FIELDS = ("title", "script", "caption", "description",
                    "media_url", "video_url", "audio_url",
                    "channel", "platform", "scheduleDate", "scheduleTime",
                    "asset_id", "metadata_sha256",
                    "rights", "source", "musicSource", "thumbnail_url",
                    "thumbnail_sha256", "audio_sha256", "format",
                    # Cycle79 (16 Dec): kind badal kar photo_post ko
                    # reel banana approval se nahi pakda jata tha.
                    "generation_kind", "reel_kind", "kind",
                    # Cycle80 (16 Dec): _resolve_yt_privacy teeno
                    # fallback field padhta hai — private approve
                    # karke public karna approval se nahi pakda
                    # jata tha.
                    "youtube_privacy", "privacy", "visibility",
                    # Cycle81 (16 Dec): thumbnail_path poster ko
                    # jata hai par fingerprint mein nahi tha —
                    # approve hua thumbnail badal sakta tha.
                    "thumbnail_path")


def _re_fullmatch_hex(s):
    return len(s) == 64 and all(c in "0123456789abcdef" for c in s)



# Cycle88 (16 Dec): JS Number::toString canonical — pehle python
# json.dumps 1.0->"1.0", 1e16->"1e+16", 1e-05 jaisa likhta tha jabki
# app.js JSON.stringify 1.0->"1", 1e16 fixed, 0.00001 deta hai; isse
# title=1.0 vs 1 python mein alag / JS mein ek fingerprint, aur string
# "1.0" python mein fail-closed / JS mein hash hoti thi. Ab dono python
# twin JS-canonical encoder use karte hain; normal all-string post ka
# fingerprint bilkul barkarar. Unsafe int (|v|>2^53-1) _approval_
# field_safe mein fail-closed (Mercury Cycle88 shart) — float-round
# karne se 9007199254740993=...992 collision banta.
_JS_MAX_SAFE_INT = 2 ** 53 - 1


def _js_number_str(x):
    """ECMA Number::toString (JSON.stringify number wala roop)."""
    if x == 0:
        return "0"
    sign = "-" if x < 0 else ""
    s = repr(abs(float(x)))
    if "e" in s or "E" in s:
        mant, _, exp = s.replace("E", "e").partition("e")
        exp = int(exp)
        digits = mant.replace(".", "").lstrip("0")
        n = exp + 1  # decimal point digits ke shuru se kitna aage
    else:
        int_part, _, frac_part = s.partition(".")
        if int_part.strip("0"):
            digits = (int_part + frac_part).lstrip("0")
            n = len(int_part.lstrip("0"))
        else:
            zeros = len(frac_part) - len(frac_part.lstrip("0"))
            digits = frac_part.lstrip("0")
            n = -zeros
    digits = digits.rstrip("0") or "0"
    k = len(digits)
    if k <= n <= 21:
        return sign + digits + "0" * (n - k)
    if 0 < n <= 21:
        return sign + digits[:n] + "." + digits[n:]
    if -6 < n <= 0:
        return sign + "0." + "0" * (-n) + digits
    mant = digits if k == 1 else digits[0] + "." + digits[1:]
    e = n - 1
    return sign + mant + "e" + ("+" if e >= 0 else "-") + str(abs(e))


def _js_quote(s):
    out = json.dumps(s, ensure_ascii=False)
    # JS JSON.stringify lone surrogate ko \udXXX escape karta hai
    return "".join(
        ("\\u%04x" % ord(c)) if 0xD800 <= ord(c) <= 0xDFFF else c
        for c in out)


def _js_canonical(v):
    """Canonical JSON, app.js _approvalCanon twin. Non-finite float /
    non-JSON type par ValueError (caller fail-closed / not-ambiguous
    tay karta hai). Dict key JS sort (UTF-16 code unit) order mein."""
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        if abs(v) <= _JS_MAX_SAFE_INT:
            return str(v)
        return _js_number_str(float(v))  # JS JSON.parse rounding twin
    if isinstance(v, float):
        if v != v or v in (float("inf"), float("-inf")):
            raise ValueError("non-finite")
        return _js_number_str(v)
    if isinstance(v, str):
        return _js_quote(v)
    if isinstance(v, (list, tuple)):
        return "[" + ",".join(_js_canonical(i) for i in v) + "]"
    if isinstance(v, Mapping):
        keys = sorted(v.keys(),
                      key=lambda k: k.encode("utf-16-be", "surrogatepass"))
        return "{" + ",".join(
            _js_quote(k) + ":" + _js_canonical(v[k]) for k in keys) + "}"
    raise ValueError("non-JSON type")


def _reject_json_constant(name):
    raise ValueError(name)


def _canonical_value_str(v):
    """Canonical JSON encoding for approval hashing. str values use raw
    str (no JSON quotes) preserving legacy valid hashes; everything else
    uses canonical JSON. None/''/numbers/dicts/lists/tuples/sets
    cannot collide."""
    if isinstance(v, str):
        return v
    try:
        return _js_canonical(v)
    except Exception:
        return str(type(v).__name__)


def _media_sha_hex(post, media_bytes=None):
    """media_bytes: accept bytes/bytearray/memoryview only (non-empty).
    Otherwise read post.asset_sha256 or post.media_sha256: must be
    lowercase hex sha256- prefixed (or bare 64 hex). Returns '' on any
    garbage."""
    if isinstance(post, dict):
        # Cycle82 (16 Dec): asset_sha256 aur media_sha256 dono maujood
        # hon toh barabar+valid hona zaroori — alag/invalid jodi par
        # fail-closed "". Pehle asset jeet-ta tha: media_sha256 tamper
        # fingerprint mein dikhta hi nahi tha, aur asset garbage +
        # media valid par approval_core fingerprint bana deta tha jabki
        # yahan "" aata tha (twin inconsistency).
        _pair = []  # dict-guard neeche raw se pehle bhi hai
        for _k in ("asset_sha256", "media_sha256"):
            _v = post.get(_k)
            if _v is None or _v == "":
                continue
            if isinstance(_v, bool) or not isinstance(_v, str):
                return ""
            # Cycle84 (16 Dec): embedded \r\n strip band — approval_core/app.js twin, andar whitespace fail-closed.
            _n = _v.strip().lower()
            if _n.startswith("sha256-"):
                _n = _n[7:].strip()
            if not _re_fullmatch_hex(_n):
                return ""
            _pair.append(_n)
        if len(_pair) == 2 and _pair[0] != _pair[1]:
            return ""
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
    # Cycle84 (16 Dec): approval_core twin — pehle lowercase (uppercase
    # SHA256- prefix bhi valid), embedded whitespace fail-closed.
    s = raw.strip().lower()
    if s.startswith("sha256-"):
        s = s[7:].strip()
    if len(s) > 64:
        return ""
    if _re_fullmatch_hex(s):
        return s
    return ""


def _ambiguous_field_str(v):
    """approval_core._ambiguous_field_str twin (batch16): str jo
    canonical-JSON non-str se takraye (None vs "null", 123 vs "123")
    ya NUL rakhe — fingerprint collision ka raasta, fail-closed."""
    if "\x00" in v:
        return True
    try:
        # Cycle88: "Infinity"/"NaN" JSON.parse reject karta hai —
        # python json.loads default mein maan leta tha, isliye woh
        # string python mein fail-closed / JS mein hash hoti thi.
        parsed = json.loads(v, parse_constant=_reject_json_constant)
    except Exception:
        return False
    if isinstance(parsed, str):
        return False
    try:
        return _js_canonical(parsed) == v
    except Exception:
        # 1e400 jaisa overflow: JS canon null-sentinel, string se
        # takrata nahi — hash hoga, fail-closed nahi (app.js twin).
        return False


def _approval_field_safe(v, _depth=0):
    """Cycle86 (16 Dec): fingerprint field sirf JSON-allowlist type
    (str/None/bool/int/finite-float/list/tuple/str-key Mapping),
    depth<=32, lone surrogate nahi. Baaki sab (non-str dict key,
    set/frozenset, bytes, complex, NaN/Inf, circular/deep) fail-
    closed — pehle approval_core in par hash bana deta tha jabki
    channel_manifest "" deta tha, aur set/frozenset repr order
    nondeterministic tha. Dono python twin bilkul ek jaisa."""
    if _depth > 32:
        return False
    if v is None or isinstance(v, bool):
        return True
    if isinstance(v, str):
        try:
            v.encode("utf-8")
            return True
        except UnicodeEncodeError:
            return False
    if isinstance(v, int):
        # Cycle88: unsafe int JS mein exact nahi — fail-closed
        return abs(v) <= _JS_MAX_SAFE_INT
    if isinstance(v, float):
        return v == v and v not in (float("inf"), float("-inf"))
    if isinstance(v, Mapping):
        for k, val in v.items():
            if not isinstance(k, str) or not _approval_field_safe(k):
                return False
            if not _approval_field_safe(val, _depth + 1):
                return False
        return True
    if isinstance(v, (list, tuple)):
        return all(_approval_field_safe(item, _depth + 1) for item in v)
    return False



_SIGNED_URL_FIELDS = ("media_url", "video_url", "audio_url", "thumbnail_url")
def _fp_url_value(field, v):
    """Signed URL renewal approval stale karta tha (17 Dec gali):
    /object/sign/ wale URL ka token query fingerprint se bahar —
    bucket/path + media SHA hi pehchan hai, token nahi."""
    if field in _SIGNED_URL_FIELDS and isinstance(v, str) \
            and "/object/sign/" in v:
        return v.split("?", 1)[0].split("#", 1)[0]
    return v


# 24 Dec jad-fix: app.js approvalFingerprint 19 Dec SEV-2 se resolved
# (postMedia) video/audio/thumb/generic bhi hash karta hai, par python
# twin mein woh chaar segment the hi nahi — app se approve hua post
# backend approval_valid mein hamesha stale dikhta tha. Ab dono python
# twin post-carried media se wahi resolved chaar value banate hain
# (safeMediaUrl/postMedia ka post-only roop; job-derived URL app mein
# hi rehta hai, sync par post media_url mein aana chahiye).
_SAFE_MEDIA_RE = re.compile(
    r"^(?:https://|blob:|/(?!/)|[\w.-]+/[\w./-]*$)", re.I | re.ASCII)
_UNSAFE_MEDIA_RE = re.compile(r"[\s\x00-\x1f\"'<>\\]")


def _safe_media_url(u):
    if not isinstance(u, str):
        return ""
    v = u.strip()
    if _UNSAFE_MEDIA_RE.search(v):
        return ""
    return v if _SAFE_MEDIA_RE.search(v) else ""


def _resolved_media_values(post):
    def so(k):
        s = post.get("song_outputs")
        o = s.get(k) if isinstance(s, dict) else None
        return _safe_media_url(o.get("media_url")) \
            if isinstance(o, dict) else ""
    media = _safe_media_url(post.get("media_url"))
    video = _safe_media_url(post.get("video_url")) or so("long") \
        or so("teaser")
    audio = _safe_media_url(post.get("audio_url")) or so("mp3")
    thumb = _safe_media_url(post.get("thumbnail_url"))
    generic = media if not video and not audio else ""
    if not video and re.search(r"\.(mp4|webm|mov)(\?|#|$)",
                               media, re.I):
        video = media
    if not audio and re.search(r"\.(mp3|m4a|ogg|wav)(\?|#|$)",
                               media, re.I):
        audio = media
    return [_fp_url_value("video_url", video),
            _fp_url_value("audio_url", audio),
            _fp_url_value("thumbnail_url", thumb),
            _fp_url_value("media_url", generic)]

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
    # Ambiguous-field guard (approval_core wala): aisi string jo
    # non-string canonical JSON se takraye, approval banta hi nahi.
    for k in _APPROVAL_FIELDS:
        val = post.get(k)
        if isinstance(val, str) and _ambiguous_field_str(val):
            return ""
        if not _approval_field_safe(val):
            return ""
    _resolved = _resolved_media_values(post)
    if any(_ambiguous_field_str(v) or not _approval_field_safe(v)
           for v in _resolved):
        return ""
    h = hashlib.sha256()
    for k in _APPROVAL_FIELDS:
        val = post.get(k)
        h.update(_canonical_value_str(_fp_url_value(k, val)).encode("utf-8", "replace"))
        h.update(b"\0")
    for v in _resolved:
        h.update(_canonical_value_str(v).encode("utf-8", "replace"))
        h.update(b"\0")
    ds = post.get("destinations")
    if ds is None:
        ds = []
    if isinstance(ds, (set, frozenset, tuple, list)):
        # Non-str destination str() se string se takra sakta hai
        # (123 vs "123") aur NUL wala bhi — fail-closed.
        if any(not isinstance(d, str) or "\x00" in d for d in ds):
            return ""
        # Cycle85 (16 Dec): frozenset bhi canonical sort (approval_core twin)
        ds = sorted(ds) if isinstance(ds, (set, frozenset, tuple)) else list(ds)
        # Cycle86: safe-check normalized list par — set destinations
        # (Cycle85) band na hon, surrogate destination fail-closed.
        if not _approval_field_safe(ds):
            return ""
    else:
        return ""
    # Cycle85: ensure_ascii=False — app.js JSON.stringify/approval_core
    # twin; non-ASCII destination par escaped hash alag banta tha.
    h.update(json.dumps(ds, sort_keys=True, separators=(",", ":"),
                        ensure_ascii=False).encode("utf-8", "replace"))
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
        if any(c.isupper() for c in suffix) or len(suffix) != 64:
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


def novelty_gate(state, channel, script="", visual="", audio="", hook="",
                 topic="", title="", caption="", cta="", kind="",
                 master_id="", derivative_of="", self_job_id="",
                 self_post_id=""):
    """Wrapper: validates types, catches delegate exceptions and returns
    safe fail-closed dict (never leaks exception text). Non-str non-None
    content -> blocked; None -> ''. Channel must be exact str in
    CHANNELS."""
    reg = _novelty()
    if reg is None:
        return {"ok": False, "result": "blocked",
                "wajah": "novelty_registry unavailable"}
    if not isinstance(channel, str) or channel not in CHANNELS:
        return {"ok": False, "result": "blocked",
                "wajah": "channel invalid for novelty gate"}
    for _name, _val in (("script", script), ("visual", visual),
                        ("audio", audio), ("hook", hook),
                        ("topic", topic), ("title", title),
                        ("caption", caption), ("cta", cta),
                        ("kind", kind), ("master_id", master_id),
                        ("derivative_of", derivative_of),
                        ("self_job_id", self_job_id),
                        ("self_post_id", self_post_id)):
        if _val is not None and not isinstance(_val, str):
            return {"ok": False, "result": "blocked",
                    "wajah": f"{_name} invalid for novelty gate"}
    _extra = {}
    # Run #72: self ids aage badhao — bina inke wrapper raaste par
    # old-week stale skip aur self-skip chal hi nahi sakte the.
    for _k, _v in (("topic", topic), ("title", title),
                   ("caption", caption), ("cta", cta), ("kind", kind),
                   ("master_id", master_id),
                   ("derivative_of", derivative_of),
                   ("self_job_id", self_job_id),
                   ("self_post_id", self_post_id)):
        _extra[_k] = _v if _v is not None else ""
    script = script if script is not None else ""
    visual = visual if visual is not None else ""
    audio = audio if audio is not None else ""
    hook = hook if hook is not None else ""
    try:
        result = reg.gate(state, channel, script, visual, audio, hook,
                          **_extra)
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
            return {"ok": False,
                    "wajah": "novelty record result malformed "
                             "(fail-closed)"}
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
            return {"ok": False, "wajah": "asset register result malformed"}
        return result
    except Exception:
        return {"ok": False, "wajah": "asset register unavailable (fail-closed)"}


def nightly_quota(env=None):
    """Nightly per-channel and total quota, clamped to 0..50 per
    channel and total clamped to sum of per-channel caps (min 0).
    env non-dict -> safe defaults. Values that are bool/float/negative/
    huge/non-numeric/zero -> safe default or clamp. Never crashes."""
    if env is None:
        env = os.environ
    if not isinstance(env, Mapping):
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
    t = max(0, min(t, sum(per.values())))
    return {"per_channel": per, "total": t, "song_cap": 1}


def re_fullmatch_hex(s):
    return _re_fullmatch_hex(s)

