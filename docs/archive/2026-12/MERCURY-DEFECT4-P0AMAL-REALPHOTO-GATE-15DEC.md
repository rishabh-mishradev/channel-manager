# Mercury Defect-4 gate draft — p0_amal.py + real_photo_rules.py (15 Dec 2026)

Status: APPLY-READY draft (dono poori file replacement). Asal pipeline mein apply NAHI hua — apply batch dusra worker kar raha hai. Posting taale band, kuch post nahi hua.

## Gap jo band hua
- p0_amal: sig ambiguity/type confusion (a|b+c == a+b|c, 1=="1", None=="None"), novelty delegation bina validation, isolated_rows non-dict crash + channel case + row mutation leak, schedule_of invalid/non-canonical date-time accept + value echo, visual_allowed case/fullwidth/underscore evasion + unknown channel/kind/mode fail-open + painting mode framewala par pass.
- real_photo_rules: banned-style evasion (fullwidth, zero-width, paint-ing, paint ing, p a i n t i n g, digital-art, oil-painting, water color, plurals, animated/cartoonish/illustrative/sketchy/drawn), Hindi negation false-reject (painting nahi/ban hai), validate/ensure non-str/empty/control/huge, ensure phrase-only par full style gayab, error mein prompt echo risk.

## Mercury rounds + Muse jaanch
- Kul 78,335 Mercury token (bulk 5,548; corrected full-file 15,495 length-truncated reject; micro 6,418 length-khaali; micro retry 16,055; banned micro 16,124 length-khaali; banned retry 18,695).
- Pehla draft probe 92/98 — chook: sig ambiguity/type, paint-ing, "painting ban hai", REAL_LIFE_STYLE invented text (asal exact text restore kiya), ensure idempotent fail.
- Micro fixes splice ke baad 96/98, banned round ke baad 97/98, Muse ki safai (negation regex whitespace, dead helper hataaye, ensure error mein style naam) ke baad **98/98 PASS**.
- Repo ke asal tests draft modules par: test_real_photo_rules 8/8 OK, test_p0_amal test_all PASS.
- Apply note: dono file poori replacement hain, koi naya import nahi (stdlib hashlib/re/unicodedata/copy/datetime). novelty delegation channel_manifest par hi hai. sig ka hash badal gaya hai (length+type tag) — purane saved sig se match nahi karega; novelty ledger channel_manifest ka hai, p0 sig kahin persist hota ho toh apply se pehle jaancho.

## FILE: pipeline/p0_amal.py
```python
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
_SONG_TEASER = {"platform": "instagram", "w": 1080, "h": 1920, "aspect": "9:16", "kind": "song_teaser", "max_sec": 30}

_KNOWN_CHANNELS = {"snap", "ramtech", "framewala"}
_KNOWN_KINDS = {"bakchodi", "comedy", "reel", "shayari", "song", "song-reel", "song-long", "song-teaser", "thumbnail", "template", "broll", "mockup"}
_KNOWN_MODES = {"real-photo", "real", "shayari-photo", "song-video", "screen-recording", "motion-graphic", "mockup", "photo", "video"}
_PAINTING_LIKE_MODES = {"painting", "anime", "cartoon", "illustration", "cgi", "digital-art", "sketch", "drawing", "watercolor", "stock-photo", "drawn", "drawn-fallback"}


def song_outputs():
    return {"long": dict(_SONG_LONG), "teaser": dict(_SONG_TEASER)}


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
```

## FILE: pipeline/real_photo_rules.py
```python
import re
import unicodedata

REAL_LIFE_STYLE = 'real-life photograph of the exact subject, an ordinary candid snapshot shot on a smartphone in natural daylight, unposed, ordinary real people with natural skin texture and imperfect everyday faces, sharp focus, normal true-to-life colours, real surface texture (skin and hair, fur or feathers, leaves and bark, metal, glass and road, whichever the subject has), every person fully clothed in modest everyday dress with shoulders and torso covered, only the people described in the scene appear, vertical photo, no text, no watermark, no logo'
PHOTO_STYLE = REAL_LIFE_STYLE

BANNED_STYLES = (
    "painting",
    "painterly",
    "watercolor",
    "watercolour",
    "oil painting",
    "brushwork",
    "brush strokes",
    "illustration",
    "illustrated",
    "anime",
    "cartoon",
    "cgi",
    "3d render",
    "digital art",
    "fantasy art",
    "storybook",
    "comic book",
    "sketch",
    "drawing",
    "drawn scene",
    "drawn-fallback",
    "stock photo",
    "stock_photo",
)


_BANNED = [
    ("painting", "painting"),
    ("paintings", "painting"),
    ("painterly", "painterly"),
    ("watercolor", "watercolor"),
    ("watercolour", "watercolor"),
    ("water color", "watercolor"),
    ("oil painting", "oil painting"),
    ("brushwork", "brushwork"),
    ("brush strokes", "brush strokes"),
    ("illustration", "illustration"),
    ("illustrated", "illustration"),
    ("illustrative", "illustration"),
    ("illustrations", "illustration"),
    ("anime", "anime"),
    ("cartoon", "cartoon"),
    ("cartoons", "cartoon"),
    ("cartoonish", "cartoon"),
    ("animated", "cartoon"),
    ("animation", "cartoon"),
    ("cgi", "cgi"),
    ("3d render", "3d render"),
    ("digital art", "digital art"),
    ("fantasy art", "fantasy art"),
    ("storybook", "storybook"),
    ("comic book", "comic book"),
    ("sketch", "sketch"),
    ("sketchy", "sketch"),
    ("sketches", "sketch"),
    ("drawing", "drawing"),
    ("drawings", "drawing"),
    ("drawn", "drawing"),
    ("drawn scene", "drawn scene"),
    ("drawn fallback", "drawn fallback"),
    ("stock photo", "stock photo"),
]


def _make_pattern(phrase: str) -> str:
    tokens = phrase.split()
    if not tokens:
        return None
    token_patterns = []
    for token in tokens:
        token_patterns.append(r"\s*".join(re.escape(ch) for ch in token))
    return r"\b" + r"\s+".join(token_patterns) + r"\b"


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", text)
    text = text.lower()
    text = re.sub(r"[\-_]", " ", text)
    text = re.sub(r"[\u2010-\u2015]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def banned_style_in(text):
    if text is None:
        return None
    if not isinstance(text, str):
        raise TypeError("text must be a string or None")

    norm = _normalize(text)

    # Build negation patterns and remove them
    neg_patterns = []
    for phrase, _ in _BANNED:
        pat = _make_pattern(phrase)
        if pat is None:
            continue
        neg_patterns.append(r"\b(?:not|no|never|without)\s+(?:(?:a|an)\s+)?" + pat)
        neg_patterns.append(pat + r"\s+(?:ban|banned|band|nahi|mat)\b")

    if neg_patterns:
        neg_regex = re.compile("|".join(neg_patterns))
        norm = neg_regex.sub(" ", norm)
        norm = re.sub(r"\s+", " ", norm).strip()

    # Search for banned phrases, longest match first
    for phrase, canonical in sorted(_BANNED, key=lambda x: len(x[0]), reverse=True):
        pat = _make_pattern(phrase)
        if pat and re.search(pat, norm):
            return canonical

    return None


def validate_real_photo_prompt(prompt):
    if not isinstance(prompt, str):
        raise TypeError("prompt must be a string")
    if not prompt.strip():
        raise ValueError("empty prompt")
    banned = banned_style_in(prompt)
    if banned is not None:
        raise ValueError(f"banned style: {banned}")
    return prompt


def ensure_real_photo_prompt(scene):
    if not isinstance(scene, str):
        raise TypeError('scene must be a string')
    scene = scene.strip().rstrip(',').strip()
    if not scene:
        raise ValueError('scene is empty')
    for ch in scene:
        if unicodedata.category(ch) == 'Cc':
            raise ValueError('scene contains control characters')
    if len(scene) > 2000:
        raise ValueError('scene too long')
    _banned = banned_style_in(scene)
    if _banned:
        raise ValueError('banned style: ' + _banned)
    if REAL_LIFE_STYLE.lower() in scene.lower():
        return scene
    return scene + ', ' + REAL_LIFE_STYLE
```
