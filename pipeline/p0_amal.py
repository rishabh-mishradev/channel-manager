"""ChatGPT P0 amal (14 Dec): ek jagah pakke niyam.
- Long gaana 16:9 YouTube, IG teaser alag 9:16 (ek file dono nahi)
- Novelty ledger last-60 har channel alag
- Analytics channel-isolated (dusre channel ki row ghusegi nahi)
- Schedule ek hi source: post.scheduleDate/Time
- Visual conflict: 2D sirf snap comedy, shayari/gaana asal photo
"""
import hashlib, json, unicodedata
from datetime import date as _date

COOLDOWN = 60

_SONG_LONG = {"platform": "youtube", "w": 1920, "h": 1080, "aspect": "16:9", "kind": "song_long"}
_SONG_TEASER = {"platform": "instagram", "w": 1080, "h": 1920, "aspect": "9:16", "kind": "song_teaser", "max_sec": 30, "derivative": True}

_KNOWN_CHANNELS = {"snap", "ramtech", "framewala"}
_KNOWN_KINDS = {"bakchodi", "comedy", "reel", "shayari", "song", "song-reel", "song-long", "song-teaser", "thumbnail", "template", "broll", "mockup"}
_KNOWN_MODES = {"real-photo", "real", "shayari-photo", "song-video", "screen-recording", "motion-graphic", "mockup", "photo", "video"}
_PAINTING_LIKE_MODES = {"painting", "anime", "cartoon", "illustration", "cgi", "digital-art", "sketch", "drawing", "watercolor", "stock-photo", "drawn", "drawn-fallback"}


def song_outputs():
    return {"long": dict(_SONG_LONG), "teaser": dict(_SONG_TEASER)}


def validate_song_output_pair(long_meta: dict, teaser_meta: dict) -> dict:
    """
    Strict contract check for p0 song_outputs() pair.

    Long:  platform=youtube, w=1920, h=1080, aspect=16:9, kind=song_long
    Teaser: platform=instagram, w=1080, h=1920, aspect=9:16,
            kind=song_teaser, max_sec=30, derivative=True
    Same sha across both => reject.
    Returns {"ok": bool, "problems": [str, ...]}
    """
    problems = []

    if not isinstance(long_meta, dict) or not isinstance(teaser_meta, dict):
        return {"ok": False, "problems": ["metas must be dicts"]}

    L = long_meta
    T = teaser_meta

    # --- L (long)
    if L.get("platform") != "youtube":
        problems.append("long: platform must be youtube")
    if L.get("w") != 1920 or L.get("h") != 1080:
        problems.append(f"long: dims must be 1920x1080 got {L.get('w')}x{L.get('h')}")
    if L.get("aspect") != "16:9":
        problems.append(f"long: aspect must be 16:9 got {L.get('aspect')}")
    if L.get("kind") != "song_long":
        problems.append(f"long: kind must be song_long got {L.get('kind')}")

    # --- T (teaser)
    if T.get("platform") != "instagram":
        problems.append("teaser: platform must be instagram")
    if T.get("w") != 1080 or T.get("h") != 1920:
        problems.append(f"teaser: dims must be 1080x1920 got {T.get('w')}x{T.get('h')}")
    if T.get("aspect") != "9:16":
        problems.append(f"teaser: aspect must be 9:16 got {T.get('aspect')}")
    if T.get("kind") != "song_teaser":
        problems.append(f"teaser: kind must be song_teaser got {T.get('kind')}")
    if int(T.get("max_sec") or 0) > 30:
        problems.append(f"teaser: max_sec >30 got {T.get('max_sec')}")
    if T.get("derivative") is not True:
        problems.append("teaser: derivative flag must be True")

    # --- same sha reject
    sha_keys = ("sha256", "sha", "media_sha")
    lhs = next((L.get(k) for k in sha_keys if L.get(k)), None)
    rhs = next((T.get(k) for k in sha_keys if T.get(k)), None)
    if lhs and rhs and lhs == rhs:
        problems.append("long and teaser share same sha")

    return {"ok": not problems, "problems": problems}



def sig(*parts):
    chunks = []
    for p in parts:
        if p is None:
            body = b'N'
        elif p is True:
            body = b'T'
        elif p is False:
            body = b'F'
        elif isinstance(p, int):
            body = b'I' + str(p).encode('ascii')
        elif isinstance(p, float):
            if p != p or p == float('inf') or p == float('-inf'):
                raise ValueError('invalid float')
            body = b'D' + repr(p).encode('ascii')
        elif isinstance(p, str):
            body = b'S' + p.encode('utf-8')
        else:
            raise TypeError('unsupported type')
        chunks.append(len(body).to_bytes(8, 'big') + body)
    msg = b''.join(chunks)
    return hashlib.sha256(msg).hexdigest()[:16]


def _cm():
    try:
        import channel_manifest
    except ImportError:
        from pipeline import channel_manifest
    return channel_manifest


def _require_str(value, allow_none=False):
    if allow_none and value is None:
        return ""
    if not isinstance(value, str):
        raise TypeError("expected string")
    return value


def novelty_check(state, channel, script="", visual="", audio="", hook=""):
    if not isinstance(state, dict):
        raise TypeError("state must be a dict")
    channel = _require_str(channel)
    channel = channel.strip().lower()
    if not channel:
        raise ValueError("channel must be non-empty")
    script = _require_str(script, allow_none=True)
    visual = _require_str(visual, allow_none=True)
    audio = _require_str(audio, allow_none=True)
    hook = _require_str(hook, allow_none=True)
    try:
        cm = _cm()
    except (ImportError, ModuleNotFoundError):
        raise RuntimeError("channel_manifest unavailable")
    return cm.novelty_gate(state, channel, script=script, visual=visual, audio=audio, hook=hook)


def novelty_record(state, channel, script="", visual="", audio="", hook="", job_id=""):
    if not isinstance(state, dict):
        raise TypeError("state must be a dict")
    channel = _require_str(channel)
    channel = channel.strip().lower()
    if not channel:
        raise ValueError("channel must be non-empty")
    script = _require_str(script, allow_none=True)
    visual = _require_str(visual, allow_none=True)
    audio = _require_str(audio, allow_none=True)
    hook = _require_str(hook, allow_none=True)
    job_id = _require_str(job_id, allow_none=True)
    try:
        cm = _cm()
    except (ImportError, ModuleNotFoundError):
        raise RuntimeError("channel_manifest unavailable")
    return cm.novelty_record(state, channel, job_id=job_id, script=script, visual=visual, audio=audio, hook=hook)


def isolated_rows(rows, channel):
    if not isinstance(rows, (list, tuple)):
        raise TypeError("rows must be a list or tuple")
    channel = _require_str(channel)
    channel = channel.strip().lower()
    if not channel:
        raise ValueError("channel must be non-empty")
    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        rc = r.get("channel")
        if isinstance(rc, str) and rc.strip().lower() == channel:
            out.append(dict(r))
    return out


def _normalize_token(s):
    if not isinstance(s, str):
        return ""
    s = unicodedata.normalize("NFKC", s)
    s = s.strip().lower()
    s = s.replace("_", "-").replace(" ", "-")
    out = []
    prev_hyphen = False
    for ch in s:
        if ch == "-":
            if not prev_hyphen:
                out.append(ch)
            prev_hyphen = True
        else:
            out.append(ch)
            prev_hyphen = False
    return "".join(out).strip("-")


def schedule_of(post):
    if not isinstance(post, dict):
        raise TypeError("post must be a dict")
    raw_date = post.get("scheduleDate")
    raw_time = post.get("scheduleTime")
    if raw_date is None:
        date_str = ""
    elif not isinstance(raw_date, str):
        raise TypeError("scheduleDate must be a string")
    else:
        date_str = raw_date.strip()
    if raw_time is None:
        time_str = ""
    elif not isinstance(raw_time, str):
        raise TypeError("scheduleTime must be a string")
    else:
        time_str = raw_time.strip()
    if date_str:
        if len(date_str) != 10 or date_str.count("-") != 2:
            raise ValueError("invalid date")
        try:
            y, m, d = (int(part) for part in date_str.split("-"))
            _date(y, m, d)
        except (ValueError, TypeError):
            raise ValueError("invalid date")
    if time_str:
        if len(time_str) != 5 or ":" not in time_str:
            raise ValueError("invalid time")
        try:
            hh, mm = (int(part) for part in time_str.split(":"))
        except (ValueError, TypeError):
            raise ValueError("invalid time")
        if not (0 <= hh <= 23 and 0 <= mm <= 59):
            raise ValueError("invalid time")
    return {"date": date_str, "time": time_str}


def visual_allowed(channel, kind, mode):
    channel = _normalize_token(channel)
    kind = _normalize_token(kind)
    mode = _normalize_token(mode)
    if not channel or not kind or not mode:
        return False
    if channel not in _KNOWN_CHANNELS:
        return False
    if mode in _PAINTING_LIKE_MODES:
        return False
    if mode in ("2d", "two-character", "typography"):
        return channel == "snap" and kind in ("bakchodi", "comedy", "reel")
    if kind in ("shayari", "song", "song-reel", "song-long", "song-teaser"):
        if mode in ("real-photo", "shayari-photo", "song-video", "real"):
            return True
        return False
    if kind in _KNOWN_KINDS and mode in _KNOWN_MODES:
        return True
    return False
