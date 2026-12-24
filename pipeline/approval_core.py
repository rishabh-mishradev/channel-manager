#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
approval_core.py — Phase 7: Approval & Publishing core logic.

Batch 12 splice (15 Dec 2026). NO network calls, NO real uploads,
NO scheduling — sirf offline decision/fingerprint. C36: `dry_run`
sach bolta hai — taale (POSTING_ENABLED + postingFinalOk strict
True + 17 Dec 2026 IST floor + per-destination approval + schedule
+ duplicate) sab pass hon tabhi dry_run=False, warna True. Asal
posting is module se kabhi nahi khulti; caller ka poster hi asal
kaam karega, woh bhi owner final OK ke baad.

Hardening (Phase 7): fail-closed everywhere, no crashes, no ambiguous
fingerprints, strict input validation. Public API preserved.
"""

import hashlib
import json
import os
import re
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
IST = timezone(timedelta(hours=5, minutes=30))

DATE_BLOCK = "2026-12-17"  # No posting before this date (IST)
DATE_BLOCK_DT = datetime.strptime(DATE_BLOCK, "%Y-%m-%d").replace(tzinfo=IST)

MAX_ATTEMPTS = 3  # for failed_retryable

FIELDS_FOR_FINGERPRINT = [
    "title","script","caption","description","media_url","video_url",
    "audio_url","channel","platform","scheduleDate","scheduleTime",
    "asset_id","metadata_sha256","rights","source","musicSource",
    "thumbnail_url","thumbnail_sha256","audio_sha256","format",
    # Cycle79 (16 Dec): kind fingerprint mein — photo_post->reel
    # badlav approval stale karega (channel_manifest/app.js twin).
    "generation_kind","reel_kind","kind",
    # Cycle80 (16 Dec): privacy teeno fallback field fingerprint
    # mein — private->public badlav approval stale karega.
    "youtube_privacy","privacy","visibility",
    # Cycle81 (16 Dec): thumbnail_path fingerprint mein —
    # approve hua thumbnail badalna approval stale karega.
    "thumbnail_path",
]

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_RE = re.compile(r"^\d{2}:\d{2}(:\d{2})?$")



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


def _js_string(v):
    """channel_manifest._canonical_value_str twin: str raw, baaki
    canonical JSON (None -> "null"). App post _cleanPost se saare
    field string aate hain, isliye app fingerprint se bhi milta hai;
    backend post mein field gayab ho toh approval_valid (cm) wala
    hi hash bane, warna per-destination record hamesha stale lagega."""
    if isinstance(v, str):
        return v
    try:
        return _js_canonical(v)
    except Exception:
        return str(type(v).__name__)


def _js_json(destinations):
    """JSON.stringify with compact separators and ensure_ascii=False (JS default
    is ensure_ascii=True but we follow the spec: separators=(",",":"),
    ensure_ascii=False — this is a documented deviation we mark as NOT VERIFIED
    against actual JS runtime behavior; we reproduce what we believe matches."""
    return json.dumps(destinations, separators=(",", ":"), ensure_ascii=False)


def _is_valid_sha256_hex(s):
    """Return True if s is a 64-char lowercase hex string."""
    return isinstance(s, str) and len(s) == 64 and all(c in "0123456789abcdef" for c in s)



def _ambiguous_field_str(v):
    """Str jo canonical-JSON non-str se takraye (None vs "null") ya
    NUL rakhe — fingerprint collision ka raasta, fail-closed."""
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


# ---------------------------------------------------------------------------
# 1. exact_file_fingerprint
# ---------------------------------------------------------------------------
def exact_file_fingerprint(path):
    """
    Streaming SHA-256 over file bytes, size included in return.

    Returns dict: {
        "ok": True,
        "sha256_hex": <64 hex>, "size_bytes": int
    }

    On missing/empty/directory → fail-closed error dict. Exceptions never leak.
    """
    # Require str or os.PathLike
    if not isinstance(path, (str, os.PathLike)):
        return {
            "ok": False,
            "wajah": "path must be str or PathLike",
            "sha256_hex": None,
            "size_bytes": None,
        }
    try:
        if os.path.isdir(path):
            return {
                "ok": False,
                "wajah": "is a directory",
                "sha256_hex": None,
                "size_bytes": None,
            }
        stat = os.stat(path)
        size = stat.st_size
        if size == 0:
            return {
                "ok": False,
                "wajah": "empty file",
                "sha256_hex": None,
                "size_bytes": 0,
            }
        h = hashlib.sha256()
        actual_size = 0
        with open(path, "rb") as f:
            while True:
                chunk = f.read(65536)
                if not chunk:
                    break
                h.update(chunk)
                actual_size += len(chunk)
        # Fail-closed if size changed during read (race)
        if actual_size != size:
            return {
                "ok": False,
                "wajah": "file changed during read",
                "sha256_hex": None,
                "size_bytes": actual_size,
            }
        return {"ok": True, "sha256_hex": h.hexdigest(), "size_bytes": size}
    except FileNotFoundError:
        return {
            "ok": False,
            "wajah": "file missing",
            "sha256_hex": None,
            "size_bytes": None,
        }
    except Exception:
        # fail-closed, never leak
        return {
            "ok": False,
            "wajah": "read error",
            "sha256_hex": None,
            "size_bytes": None,
        }


# ---------------------------------------------------------------------------
# 2. approval_fingerprint(post)
# ---------------------------------------------------------------------------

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

def approval_fingerprint(post):
    """App.js twin fingerprint.

    Formula:
      fields = [ title, script, caption, description, media_url, video_url,
                 audio_url, channel, platform, scheduleDate, scheduleTime,
                 asset_id, metadata_sha256, rights, source, musicSource,
                 thumbnail_url, thumbnail_sha256, audio_sha256, format,
                 destinations (JSON), asset_sha256, approval_status,
                 approval_fingerprint, approved_at, posting_status, status ]

    But app.js skips certain fields for the hash; we use exactly the list
    as per spec. The annotation says:
        "fields NUL-join + JSON.stringify(destinations) + NUL + media_sha_hex"
    So order: all FIELDS except destinations? Actually the spec lists fields
    including destinations as a key, but then says JSON.stringify(destinations)
    is added separately. We interpret:

        parts = []
        for f in FIELDS_FOR_FINGERPRINT:
            if f == "destinations":
                continue  # handled separately
            parts.append(_js_string(post.get(f)))
        base = "\x00".join(parts)
        full = base + "\x00" + _js_json(post.get("destinations") or ()) + "\x00" + media_sha

    media_sha is post.get("media_sha256") — must be 64 lowercase hex.

    If media_sha is missing/not 64-hex → return "".

    Hardening (Muse splice): missing/None/non-str fields hash exactly
    as before (channel_manifest twin, batch12 contract). Ambiguous
    string fields fail-closed "": NUL, or a string exactly equal to the
    canonical JSON of a non-string ("null"/"123"/'["a"]'), which would
    collide with the non-string value. Normal posts keep identical fp.
    """
    if not isinstance(post, dict):
        return ""

    # Cycle82 (16 Dec): dono SHA field maujood hon toh barabar+valid
    # zaroori, warna fail-closed "" (channel_manifest twin). Pehle
    # invalid asset chhod kar media se fingerprint ban jata tha.
    media_sha = ""
    _pair = []
    for _k in ("asset_sha256", "media_sha256"):
        _v = post.get(_k)
        if _v is None or _v == "":
            continue
        if not isinstance(_v, str):
            return ""
        _v = _v.strip().lower()
        if _v.startswith("sha256-"):
            _v = _v[7:].strip()
        if not _is_valid_sha256_hex(_v):
            return ""
        _pair.append(_v)
    if len(_pair) == 2 and _pair[0] != _pair[1]:
        return ""
    if _pair:
        media_sha = _pair[0]
    if not media_sha:
        return ""

    for f in FIELDS_FOR_FINGERPRINT:
        v = post.get(f)
        if isinstance(v, str) and _ambiguous_field_str(v):
            return ""
        # Cycle86: non-JSON/malformed nested field fail-closed
        # (channel_manifest _approval_field_safe twin).
        if not _approval_field_safe(v):
            return ""
    _dests = post.get("destinations")
    if _dests is not None:
        if not isinstance(_dests, (list, tuple, set, frozenset)):
            return ""
        # Cycle83 (16 Dec): non-str entry bhi fail-closed
        # (channel_manifest twin) — pehle ["youtube",123] par yahan
        # fingerprint banta tha, posting lane "" deta tha.
        if any(not isinstance(d, str) or "\x00" in d for d in _dests):
            return ""

    _resolved = _resolved_media_values(post)
    if any(_ambiguous_field_str(v) or not _approval_field_safe(v)
           for v in _resolved):
        return ""
    base = "".join(_js_string(_fp_url_value(f, post.get(f))) + "\x00"
                   for f in FIELDS_FOR_FINGERPRINT)
    base += "".join(_js_string(v) + "\x00" for v in _resolved)

    # Cycle85 (16 Dec): list order barkarar (app.js JSON array twin);
    # tuple/set/frozenset backend-only unordered container hain —
    # channel_manifest twin jaisa canonical sort, warna type badalne
    # se fingerprint badal jata tha / set par yahan "" aata tha.
    dest = post.get("destinations")
    if dest is None:
        dest = []
    if isinstance(dest, (tuple, set, frozenset)):
        dest = sorted(dest)
    if not isinstance(dest, list):
        return ""
    try:
        dest_json = _js_json(dest)
    except Exception:
        return ""

    full = base + dest_json + "\x00" + media_sha
    try:
        return "sha256-" + hashlib.sha256(full.encode("utf-8")).hexdigest()
    except UnicodeEncodeError:
        # Cycle85: lone surrogate field/destination — crash nahi,
        # fail-closed "" (channel_manifest _approval_field_safe twin).
        return ""


# ---------------------------------------------------------------------------
# 3. per_destination_approval
# ---------------------------------------------------------------------------
def _approval_shape(ok, wajah, destination=None, fingerprint="",
                    approved=False, approval_state=None):
    """per_destination_approval ka ek hi return shape (har raaste par).

    Docstring mein approval_state tha par koi return use deta hi
    nahi tha -- caller shape par bharosa nahi kar sakta tha.
    approved sirf ok ke saath True hoga (fail-closed), chahe
    caller galti se approved=True bhej de. approval_state records
    ki copy hai (asli post mutate nahi hota), malformed par {}.
    """
    ok = ok is True
    return {
        "ok": ok,
        "wajah": str(wajah or ""),
        "destination": dict(destination) if isinstance(
            destination, dict) else {},
        "fingerprint": fingerprint if isinstance(
            fingerprint, str) else "",
        "approved": bool(ok and approved is True),
        "approval_state": dict(approval_state) if isinstance(
            approval_state, dict) else {},
    }


def per_destination_approval(post, destination):
    """
    A per-destination approval record for (channel, platform).

    destination: {"channel": ..., "platform": ...} or (channel, platform)

    Returns dict:
      {
        "ok": bool,
        "wajah": str,
        "destination": {"channel":..., "platform":...},
        "fingerprint": str,   # computed
        "approved": bool,     # False unless ok
        "approval_state": { ... },  # record store
      }

    Rules:
      - fingerprint must be fresh: we compute from post, and if post has
        existing approval_fingerprint that doesn't match, it's stale.
      - we do NOT actually store anything in this function; the caller
        (per_destination_approval_manager) decides persistence.
    """
    # Validate post
    if not isinstance(post, dict):
        return _approval_shape(False, "post malformed")

    # Normalize destination
    dest = None
    if isinstance(destination, dict):
        dest = dict(destination)
    elif isinstance(destination, (tuple, list)):
        if len(destination) != 2:
            return _approval_shape(False, "bad destination")
        dest = {"channel": destination[0], "platform": destination[1]}
    else:
        return _approval_shape(False, "bad destination")

    ch = dest.get("channel")
    pl = dest.get("platform")
    if not isinstance(ch, str) or not ch.strip() or not isinstance(pl, str) or not pl.strip():
        return _approval_shape(False, "bad destination", dest)

    fp = approval_fingerprint(post)
    if not fp:
        return _approval_shape(
            False, "no valid media sha / fingerprint", dest, fp)

    # approval_records must be a dict if present
    records = post.get("approval_records")
    if records is None:
        records = {}
    if not isinstance(records, dict):
        return _approval_shape(
            False, "approval_records malformed", dest, fp)

    rec = records.get(f"{ch}:{pl}")
    if rec is None:
        rec = {}
    if not isinstance(rec, dict):
        return _approval_shape(
            False, "approval record malformed", dest, fp,
            approval_state=records)

    if rec.get("approved") is not True:
        return _approval_shape(
            True, "no prior approval", dest, fp,
            approval_state=records)

    if rec.get("fingerprint") != fp:
        return _approval_shape(
            False, "stale approval", dest, fp,
            approval_state=records)

    return _approval_shape(
        True, "fresh", dest, fp, approved=True,
        approval_state=records)


# ---------------------------------------------------------------------------
# 4. schedule_ist
# ---------------------------------------------------------------------------
def schedule_ist(post, now=None):
    """Parse scheduleDate + scheduleTime in IST.

    Return {ok: bool, wajah: str, due_dt: datetime|None}

    Rules:
      - Both fields must be present and non-empty.
      - date format YYYY-MM-DD (strict zero-padded), time HH:MM or HH:MM:SS (strict)
      - naive time treated as IST (attach IST tz)
      - If now is None → use datetime.now(IST)
      - now must be a datetime instance; otherwise fail-closed.
      - If scheduled < 17 Dec 2026 IST → fail-closed "before 17 Dec 2026"
      - If scheduled > now → fail-closed "not due yet" (due = samay aa gaya)
      - Any malformed → fail-closed
    """
    if now is None:
        now = datetime.now(IST)
    elif not isinstance(now, datetime):
        return {"ok": False, "wajah": "now must be datetime", "due_dt": None}
    elif now.tzinfo is None:
        now = now.replace(tzinfo=IST)

    if not isinstance(post, dict):
        return {"ok": False, "wajah": "post malformed", "due_dt": None}

    d = post.get("scheduleDate")
    t = post.get("scheduleTime")
    if not isinstance(d, str) or not isinstance(t, str):
        return {"ok": False, "wajah": "schedule incomplete", "due_dt": None}
    d = d.strip()
    t = t.strip()
    if not d or not t:
        return {"ok": False, "wajah": "schedule incomplete", "due_dt": None}

    # Strict format checks
    if not _DATE_RE.match(d):
        return {"ok": False, "wajah": "bad date format", "due_dt": None}
    if not _TIME_RE.match(t):
        return {"ok": False, "wajah": "bad time format", "due_dt": None}

    try:
        dt = datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=IST)
        if t.count(":") == 1:
            tt = datetime.strptime(t, "%H:%M").time()
        else:
            tt = datetime.strptime(t, "%H:%M:%S").time()
        dt = datetime.combine(dt.date(), tt).replace(tzinfo=IST)
    except Exception:
        return {"ok": False, "wajah": "malformed schedule", "due_dt": None}

    if dt < DATE_BLOCK_DT:
        return {"ok": False, "wajah": "before 17 Dec 2026", "due_dt": dt}

    if dt > now:
        return {"ok": False, "wajah": "not due yet", "due_dt": dt}

    return {"ok": True, "wajah": "ok", "due_dt": dt}


# ---------------------------------------------------------------------------
# 5. publish_decision
# ---------------------------------------------------------------------------
def publish_decision(post, destination, state, env, now=None):
    """All gates combined. C36: dry_run sach bolta hai — sab
    gate khule + APPROVED tabhi dry_run=False, warna True.

    Returns dict with allowed, wajah, dry_run, extra.
    """
    dry_run = True

    # Validate post
    if not isinstance(post, dict):
        return {"allowed": False, "wajah": "post malformed", "dry_run": dry_run}

    # Destination normalization with strict validation
    if isinstance(destination, dict):
        dest = dict(destination)
    elif isinstance(destination, (tuple, list)):
        if len(destination) != 2:
            return {"allowed": False, "wajah": "bad destination", "dry_run": dry_run}
        dest = {"channel": destination[0], "platform": destination[1]}
    else:
        return {"allowed": False, "wajah": "bad destination", "dry_run": dry_run}

    channel_name = dest.get("channel")
    platform = dest.get("platform")
    if not isinstance(channel_name, str) or not channel_name.strip() or \
       not isinstance(platform, str) or not platform.strip():
        return {"allowed": False, "wajah": "bad destination", "dry_run": dry_run}

    # Rights check: block if rights is "red" (case-insensitive, trimmed)
    # Non-string rights (except None) fail-closed block.
    rights = post.get("rights")
    if rights is not None:
        if not isinstance(rights, str):
            return {"allowed": False, "wajah": "rights malformed", "dry_run": dry_run}
        if rights.strip().lower() == "red":
            return {"allowed": False, "wajah": "rights red", "dry_run": dry_run}

    # Run #79: ek canonical posting taala (posting_lock) — kill switch,
    # POSTING_ENABLED, postingFinalOk. Teen jagah teen niyam khatm.
    try:
        import posting_lock
        _lock_ok, _lock_why = posting_lock.config_lock(
            state=state,
            env=env if isinstance(env, Mapping) else None)
    except Exception:
        return {"allowed": False,
                "wajah": "posting lock jaanch fail (fail-closed)",
                "dry_run": dry_run}
    if not _lock_ok:
        return {"allowed": False, "wajah": _lock_why, "dry_run": dry_run}

    # posting_gate (lazy import)
    try:
        from posting import posting_gate
        gate_ok, gate_wajah = posting_gate(
            today=(now.date() if isinstance(now, datetime) else now),
            state=state,
            env=env if isinstance(env, Mapping) else None
        )
    except Exception:
        gate_ok, gate_wajah = False, "posting_gate error"
    if not gate_ok:
        return {"allowed": False, "wajah": f"posting_gate: {gate_wajah}", "dry_run": dry_run}

    # Schedule
    sch = schedule_ist(post, now=now)
    if not sch["ok"]:
        return {"allowed": False, "wajah": sch["wajah"], "dry_run": dry_run}

    # Per-destination approval
    per = per_destination_approval(post, dest)
    if not per["ok"] or not per["approved"]:
        return {"allowed": False, "wajah": per["wajah"] or "not approved", "dry_run": dry_run}

    # Duplicate check
    ledger_view = publish_ledger_view(state)
    _dup = duplicate_check(post, dest, state, ledger=ledger_view)
    if not _dup.get("allowed", False):
        return {"allowed": False, "wajah": "duplicate: " + str(_dup.get("wajah", "")), "dry_run": dry_run}

    return {"allowed": True, "wajah": "ok", "dry_run": False}


# ---------------------------------------------------------------------------
# 6. duplicate guard
# ---------------------------------------------------------------------------
def dedup_key(post, destination):
    if isinstance(destination, dict):
        ch = destination.get("channel")
        pl = destination.get("platform")
    elif isinstance(destination, (tuple, list)) and len(destination) == 2:
        ch, pl = destination
    else:
        return None
    if not isinstance(ch, str) or not ch or not isinstance(pl, str) or not pl:
        return None
    fp = approval_fingerprint(post)
    if not fp:
        return None
    return f"{ch}:{pl}:{fp}"


def _ambiguous_placeholder_key(post_id, platform):
    """Duplicate/orphan ledger entry ki placeholder key.

    25 Dec loophole: duplicate post-id par publish_ledger_view
    entry chhod deta tha (comment mein placeholder ki baat thi,
    code mein tha hi nahi) aur duplicate_check seedha diye gaye
    post se key banata hai — isliye posted ledger hote hue bhi
    "new" bol kar allowed mil jata tha. Ab placeholder asal mein
    banta hai aur duplicate_check use pehchanta hai."""
    return f"__ambiguous__:{post_id}:{platform}"


def duplicate_check(post, destination, state, ledger=None):
    """
    ledger: dict keyed by dedup_key → {"status": ..., "attempts": int, ...}
    If ledger is None, use state["ledger"] if present else {}.

    Rules:
      - key with status in {"attempting","posted","outcome_unknown"} → blocked
      - status "failed_retryable" → allowed only if attempts < MAX_ATTEMPTS
      - else allowed
    """
    key = dedup_key(post, destination)
    if not key:
        return {"allowed": False, "wajah": "no dedup key"}

    if ledger is None:
        if isinstance(state, dict):
            ledger = state.get("ledger") or {}
        else:
            ledger = {}
    if not isinstance(ledger, dict):
        return {"allowed": False, "wajah": "ledger malformed", "key": key}

    # Duplicate/orphan placeholder: ledger entry hai par post ki
    # pehchan pakki nahi (duplicate id / post gayab / fingerprint
    # nahi bana) — fingerprint key mile ya na mile, rok pakki.
    _plat = destination.get("platform") if isinstance(destination, dict) \
        else destination[1] if isinstance(destination, (tuple, list)) \
        and len(destination) == 2 else None
    _pid = post.get("id") if isinstance(post, dict) else None
    if _pid is not None and _ambiguous_placeholder_key(
            str(_pid), _plat) in ledger:
        return {"allowed": False,
                "wajah": "duplicate ambiguous post id", "key": key}
    # State mein wahi id ek se zyada baar: candidate teesra roop
    # ho tab bhi pehchan ambiguous hai, ledger khaali ho tab bhi.
    if _pid is not None and isinstance(state, dict) \
            and isinstance(state.get("posts"), list):
        # Ek hi id ke alag-alag roop (fingerprint alag) ambiguous
        # hain. Bilkul ek jaisi copy ambiguous nahi — wahi key,
        # ledger hi faisla karega, aur caller ka run-dedupe
        # dusri copy rokta hai (cycle75 barkarar).
        _alag = any(
            dedup_key(_p, destination) != key
            for _p in state["posts"]
            if isinstance(_p, dict)
            and _p.get("id") is not None
            and str(_p["id"]) == str(_pid))
        if _alag:
            return {"allowed": False,
                    "wajah": "duplicate ambiguous post id", "key": key}

    rec = ledger.get(key)
    if rec is None:
        return {"allowed": True, "wajah": "new", "key": key}
    if not isinstance(rec, dict):
        return {"allowed": False, "wajah": "ledger record malformed", "key": key}

    status = rec.get("status")
    # Status must be a lowercase string from known set
    known_statuses = {"attempting", "posted", "outcome_unknown", "blocked",
                      "failed", "failed_retryable"}
    if not isinstance(status, str) or status not in known_statuses:
        return {"allowed": False, "wajah": "unknown ledger status", "key": key}

    if status in ("attempting", "posted", "outcome_unknown"):
        return {"allowed": False, "wajah": f"duplicate {status}", "key": key}
    if status == "blocked":
        return {"allowed": True, "wajah": "blocked pehle, attempt nahi hua", "key": key}
    if status in ("failed", "failed_retryable"):
        attempts = rec.get("attempts", 1)
        if not isinstance(attempts, int) or isinstance(attempts, bool) or attempts < 0:
            attempts = MAX_ATTEMPTS
        if attempts >= MAX_ATTEMPTS:
            return {"allowed": False, "wajah": "max attempts", "key": key}
        return {"allowed": True, "wajah": "retryable", "key": key}
    # unreachable
    return {"allowed": False, "wajah": "unknown ledger status", "key": key}


# ---------------------------------------------------------------------------
# 7. reconciliation: outcome_unknown
# ---------------------------------------------------------------------------
def reconcile_outcome_unknown(record, posted_url=None):
    """
    record: a ledger entry with status outcome_unknown.
    If posted_url is set and is a plausible http(s) URL → mark posted.
    Else → status = 'owner_review'.

    Returns new status.
    """
    if not isinstance(record, dict):
        return "owner_review"
    cur = record.get("status")
    if not isinstance(cur, str) or cur != "outcome_unknown":
        return cur if isinstance(cur, str) else "owner_review"

    if posted_url is not None:
        if not isinstance(posted_url, str):
            return "owner_review"
        url = posted_url.strip()
        if url:
            try:
                parsed = urlparse(url)
                if parsed.scheme in ("http", "https") and parsed.netloc:
                    return "posted"
            except Exception:
                pass  # C49:PARSE-GUARD
    return "owner_review"


# ---------------------------------------------------------------------------
# 8. comment/DM approval gate
# ---------------------------------------------------------------------------
def reply_fingerprint(reply_text, comment_id):
    """fingerprint reply text + comment_id. Missing → ""."""
    if not isinstance(reply_text, str) or not reply_text.strip():
        return ""
    if comment_id is None or not isinstance(comment_id, (str, int)):
        return ""
    if isinstance(comment_id, str) and not comment_id.strip():
        return ""
    raw = f"{reply_text}\x00{comment_id}"
    return "sha256-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def comment_dm_approval_gate(reply_text, comment_id, approval_state):
    """
    approval_state: dict with key = reply_fingerprint, value = {"approved": bool}
    Returns (allowed, wajah).
    """
    if not isinstance(approval_state, dict):
        return False, "approval_state malformed"
    fp = reply_fingerprint(reply_text, comment_id)
    if not fp:
        return False, "missing text/id"
    rec = approval_state.get(fp)
    if not isinstance(rec, dict):
        return False, "not approved"
    if rec.get("approved") is not True:
        return False, "not approved"
    return True, "ok"


# ---------------------------------------------------------------------------
# 9. publishLedger dict view (store sirf postingLedger list hai)
# ---------------------------------------------------------------------------
def publish_ledger_view(state):
    """state.postingLedger LIST se duplicate_check ke liye dict view.
    Key channel:platform:fingerprint — fingerprint usi post se banta
    hai jo state.posts mein hai. Post na mile / duplicate id ho /
    fingerprint na bane toh entry gayab NAHI hoti: placeholder key
    par outcome_unknown banta hai, taaki duplicate_check usi id ke
    kisi bhi roop ko rok sake (25 Dec loophole: pehle entry chhod
    dene se posted ledger ke baad bhi "new" allowed milta tha).
    Legacy publishLedger dict store NAHI hai — mile toh bhi ignore,
    canonical list hi sach hai. Malformed attempts MAX_ATTEMPTS.
    """
    view = {}
    if not isinstance(state, dict):
        return view

    # Build post id -> list of posts (detect duplicates)
    posts_by_id = {}
    _posts = state.get("posts")
    for p in _posts if isinstance(_posts, list) else []:
        if isinstance(p, dict) and p.get("id") is not None:
            pid = str(p["id"])
            posts_by_id.setdefault(pid, []).append(p)

    # Identify ambiguous ids (duplicate)
    ambiguous_ids = {pid for pid, plist in posts_by_id.items() if len(plist) > 1}

    # Build final post map (only unambiguous)
    posts = {}
    for pid, plist in posts_by_id.items():
        if pid not in ambiguous_ids:
            posts[pid] = plist[0]

    led = state.get("postingLedger")
    if not isinstance(led, list):
        return view

    for e in led:
        if not isinstance(e, dict):
            continue
        post_id = e.get("post_id")
        if post_id is None:
            continue
        pid = str(post_id)
        plat = e.get("platform")
        if plat not in ("youtube", "instagram"):
            continue

        # Ambiguous/orphan/no-fingerprint: placeholder +
        # har candidate roop ki key, dono outcome_unknown.
        # "blocked" status yahan nahi chalega — duplicate_check
        # use "attempt nahi hua" maan kar allowed deta hai.
        def _rok(k):
            cur = view.get(k)
            if cur is None or cur.get("status") != "posted":
                view[k] = {"status": "outcome_unknown",
                           "attempts": MAX_ATTEMPTS,
                           "posted_url": e.get("posted_url") or ""}

        if pid in ambiguous_ids:
            _keys = {dedup_key(cand, {"channel": cand.get("channel"),
                                      "platform": plat})
                     for cand in posts_by_id[pid]}
            if len(_keys) != 1 or None in _keys:
                _rok(_ambiguous_placeholder_key(pid, plat))
                for ck in _keys:
                    if ck:
                        _rok(ck)
                continue
            # Ek jaisi copy: pehchan pakki, aam ledger raasta.

        post = posts.get(pid) or (
            posts_by_id[pid][0] if pid in ambiguous_ids else None)
        if post is None:
            _rok(_ambiguous_placeholder_key(pid, plat))
            continue
        key = dedup_key(post, {"channel": post.get("channel"), "platform": plat})
        if not key:
            _rok(_ambiguous_placeholder_key(pid, plat))
            continue

        # Sanitize attempts
        attempts = e.get("attempts", 1)
        if not isinstance(attempts, int) or isinstance(attempts, bool) or attempts < 0:
            attempts = MAX_ATTEMPTS

        status = e.get("status")
        if not isinstance(status, str) or status not in {"blocked", "failed",
                "attempting", "outcome_unknown", "posted", "failed_retryable"}:
            status = "blocked"

        cur = view.get(key)
        rank = {"blocked": 0, "failed": 1, "failed_retryable": 1,
                "attempting": 2, "outcome_unknown": 3, "posted": 4}
        if cur is None or rank.get(status, -1) >= rank.get(cur.get("status"), -1):
            view[key] = {"status": status,
                         "attempts": attempts,
                         "posted_url": e.get("posted_url") or ""}
    return view

