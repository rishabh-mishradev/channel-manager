"""C30: ek hi _scrub sach — pehle 9 module mein alag-alag
_scrub copy thi, niyam ek jagah sudharta tha, baaki purane
reh jaate the. Ab saari copy yahin hain, profile ke naam se;
har module sirf alias rakhta hai (_scrub = partial(scrub,
profile=...)), taaki purane caller/test bina badle chalein
aur vyavhaar har profile ka bilkul pehle jaisa rahe.
Naya scrub niyam sirf yahan judega.
"""
import math
import re
from functools import partial  # noqa: F401  (alias banane ke liye re-export)

# Bearer ka ek hi roop har profile mein (25 Dec loophole): pehle
# comment/dry_run/pack sirf "Bearer <token>" (bada B, space, lamba
# token) pakadte the — "bearer x", "Bearer: x", 'Bearer="x"' aur
# chhota token nikal jata tha, media profile mein Bearer tha hi
# nahi. Ab case/colon/barabar/quote/tab sab ek canonical regex se.
BEARER_RE = re.compile(
    r"(?i)\bbearer(?:\s*[:=]\s*|\s+)[\"']?[^\s\"',;\]]+[\"']?")

# --- manifest / checklist: poora text hi scrub (wajah field) ---
MANIFEST_SCRUB_PATTERNS = (
    "token", "key", "secret", "password", "bearer", "apikey", "api_key",
)
CHECKLIST_SCRUB_PATTERNS = MANIFEST_SCRUB_PATTERNS + (
    "ya29.", "authorization", "ghp_", "github_pat_",
    "xoxb-", "xoxa-", "xoxp-", "xoxr-", "xoxs-",
)
CHECKLIST_SCRUB_REGEX = (
    re.compile(r"\bbasic\s+[A-Za-z0-9+/=]{8,}", re.IGNORECASE),
    re.compile(r"\bbearer\s+[A-Za-z0-9._-]{8,}", re.IGNORECASE),
    re.compile(r"\bsk-[A-Za-z0-9_-]{8,}"),
    re.compile(r"\d{5,}:[A-Za-z0-9_-]{10,}"),  # telegram bot token
    re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"),  # JWT
)


def _whole_text(text, patterns, regexes=(), unprintable=""):
    try:
        text = str(text)
    except Exception:
        return unprintable
    low = text.lower()
    for pat in patterns:
        if pat in low:
            return "<secret-scrubbed>"
    for regex in regexes:
        if regex.search(text):
            return "<secret-scrubbed>"
    stripped = text.strip()
    if len(stripped) >= 32 and len(stripped.split()) == 1:
        return "<opaque-scrubbed>"
    return text


# --- dynamic_prompt_engine / chotu base patterns ---
DYNAMIC_SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_-]{8,}"),
    re.compile(r"AIza[A-Za-z0-9_-]{8,}"),
    re.compile(r"ghp_[A-Za-z0-9]{8,}"),
    re.compile(r"gsk_[A-Za-z0-9]{8,}"),
    re.compile(r"nvapi-[A-Za-z0-9_-]{8,}"),
    BEARER_RE,
    re.compile(r"(?:api[_-]?key|authorization|token)\s*[:=]\s*\S+",
               re.IGNORECASE),
    re.compile(r"\d{8,10}:[A-Za-z0-9_-]{35}"),
    re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"),
    re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\d{3}[\s.-]?\d{3}[\s.-]?\d{4}|[6-9]\d{4}[\s.-]?\d{5})"),
]


def scrub_secrets(text):
    """dynamic_prompt_engine wala _scrub_secrets, ek jagah."""
    if not isinstance(text, str):
        return ""
    for pat in DYNAMIC_SECRET_PATTERNS:
        text = pat.sub("[REDACTED]", text)
    return text


# --- chotu: phone/email + labelled/token ---
_CHOTU_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# Bharatiya mobile (spaced bhi) ya +91 wala; tareekh (2026-12-15) nahi kategi
_CHOTU_PHONE_RE = re.compile(
    r"(?<!\w)(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\w)"
    r"|(?<!\w)\+\d{1,3}[\s-]\d{6,}(?!\w)")
_CHOTU_LABELLED_RE = re.compile(
    r'(?i)(\b(?:password|passwd|pwd|secret|token|key|api[_-]?key|'
    r'access[_-]?key|private[_-]?key)\s*[:=]\s*)([^\s,;]+)')
# Space-wali labelled value: label ke baad digit-mix value redact;
# sirf akshar wala aam shabd ("password bhool gaya") nahi katega.
_CHOTU_LABELLED_SPACE_RE = re.compile(
    r'(?i)(\b(?:password|passwd|pwd|secret|token|key|api[_ -]?key|'
    r'access[_ -]?key|private[_ -]?key)\s+(?:(?:hai|is)\s+)?["\']?)'
    r'((?=[A-Za-z0-9@#$%^&*._+\-]*\d)'
    r'[A-Za-z0-9][A-Za-z0-9@#$%^&*._+\-]{2,})')
_CHOTU_TOKEN_RE = re.compile(r'\b(?![0-9a-fA-F]+\b)[A-Za-z0-9_-]{20,}\b')


def _chotu(text):
    if not isinstance(text, str):
        return text
    text = _CHOTU_EMAIL_RE.sub("[email]", text)
    text = _CHOTU_PHONE_RE.sub("[phone]", text)
    text = scrub_secrets(text)
    text = _CHOTU_LABELLED_RE.sub(r'\1[redacted]', text)
    text = _CHOTU_LABELLED_SPACE_RE.sub(r'\1[redacted]', text)
    text = _CHOTU_TOKEN_RE.sub("[redacted]", text)
    return text


# --- comment_dm / dry_run: error-message scrub ---
def _comment(s):
    if not isinstance(s, str):
        s = str(s)
    s = re.sub(r"\b(access_token|access-token|oauth_token|client_secret|api_key|apikey)=[^&\s\"']+",
               r"\1=[SCRUBBED]", s, flags=re.I)
    s = BEARER_RE.sub("Bearer [SCRUBBED]", s)
    s = re.sub(r"([?&](?:token|key|secret|sig)=)[^&\s\"']+",
               r"\1[SCRUBBED]", s, flags=re.I)
    s = re.sub(r"gsk_[A-Za-z0-9]{4,}", "[SCRUBBED]", s)
    s = re.sub(r"AIza[A-Za-z0-9_-]{4,}", "[SCRUBBED]", s)
    s = re.sub(r"ghp_[A-Za-z0-9]{3,}", "[SCRUBBED]", s)
    s = re.sub(r"https?://[^/\s:@]+:[^/\s@]+@", "https://[SCRUBBED]@", s)
    s = re.sub(r"\b(api_key|apikey|client_secret|token|key|secret|sig):\s*[^,\s\"']+",
               r"\1: [SCRUBBED]", s, flags=re.I)
    return s


def _dry_run(s):
    if not isinstance(s, str):
        s = str(s)
    s = re.sub(r"(access_token|access-token|oauth_token|client_secret|api_key|apikey)=[^&\s\"']+", r"\1=[SCRUBBED]", s, flags=re.I)
    s = BEARER_RE.sub("Bearer [SCRUBBED]", s)
    s = re.sub(r"([?&](?:token|key|secret|sig)=)[^&\s\"']+", r"\1[SCRUBBED]", s, flags=re.I)
    s = re.sub(r"ghp_[A-Za-z0-9]+", "ghp_[SCRUBBED]", s)
    s = re.sub(r"gsk_[A-Za-z0-9]+", "gsk_[SCRUBBED]", s)
    s = re.sub(r"AIza[0-9A-Za-z_-]{20,}", "AIza[SCRUBBED]", s)
    s = re.sub(r"\b\d{6,10}:[A-Za-z0-9_-]{20,}\b", "[SCRUBBED]", s)
    s = re.sub(r"(https?://)[^/\s:@]+:[^/\s@]+@", r"\1[SCRUBBED]:[SCRUBBED]@", s)
    s = re.sub(r"(api_key|apikey|access_token|client_secret)\s*:\s*\S+", r"\1: [SCRUBBED]", s, flags=re.I)
    return s


# --- media_probe: safe echo (bidi/control/cap) ---
_MEDIA_MAX_STR_LEN = 200
_MEDIA_SECRET_RE = re.compile("|".join((
    r"gsk_[A-Za-z0-9_\-]{4,}",
    r"ghp_[A-Za-z0-9_\-]{4,}",
    r"AIza[A-Za-z0-9_\-]{4,}",
    r"sk-[A-Za-z0-9_\-]{4,}",
    r"api_key[:=][^\s,;\"']{4,}",
    r"token[:=][^\s,;\"']{4,}",
    r"https?://[^/\s:@]+:[^/\s@]+@",
    r"(?:t\.me|telegram\.org)/[A-Za-z0-9_\-]{4,}",
    r"\bbearer(?:\s*[:=]\s*|\s+)[\"']?[^\s\"',;\]]+[\"']?",
)), re.IGNORECASE)
_MEDIA_BIDI_RE = re.compile(
    r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\u00ad\u061c]")
_MEDIA_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _media(value):
    if not isinstance(value, str):
        return value
    s = _MEDIA_SECRET_RE.sub("[REDACTED]", value)
    s = _MEDIA_BIDI_RE.sub("", s)
    s = _MEDIA_CTRL_RE.sub("", s)
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > _MEDIA_MAX_STR_LEN:
        s = s[:_MEDIA_MAX_STR_LEN] + "..."
    return s


# --- remotion_render: subprocess output tail ---
_REMOTION_SECRET_WORDS = (
    "token", "secret", "password", "api_key", "apikey", "authorization",
    "groq", "aws_access_key", "supabase_service_role", "database_url",
    "session_cookie", "private_key", "bearer", "auth",
    "credential", "credentials", "dsn", "pat", "cookie", "session",
    "private", "access_key", "service_role", "connection_string",
)
REMOTION_SECRET_ASSIGN_RE = re.compile(
    r"(?i)\b(" + "|".join(
        re.escape(w).replace("\\_", "[_-]?") for w in _REMOTION_SECRET_WORDS
    ) + r")\b([=:])(\S*)")
# Spaced form ("token: value"); Bearer <t> is handled by the Bearer
# rule below so its exact redacted shape stays.
REMOTION_SECRET_ASSIGN_SPACED_RE = re.compile(
    r"(?i)\b(" + "|".join(
        re.escape(w).replace("\\_", "[_-]?") for w in _REMOTION_SECRET_WORDS
    ) + r")\b\s*([=:])[ \t]+(?![Bb]earer\b)(\S+)")
REMOTION_API_KEY_RE = re.compile(r"\b(gsk_|ghp_|AIza)[A-Za-z0-9_-]{10,}")


def _remotion(text):
    if not text:
        return ""
    # Bearer pehle: warna assign regex "Bearer: tok" ko
    # "Bearer:[REDACTED]" bana deta aur canonical regex usi
    # redacted roop ko dobara kha kar "]" chhod deta tha.
    text = BEARER_RE.sub("Bearer [REDACTED]", text)
    text = REMOTION_SECRET_ASSIGN_SPACED_RE.sub(
        lambda m: m.group(1) + m.group(2) + "[REDACTED]", text)
    text = REMOTION_SECRET_ASSIGN_RE.sub(
        lambda m: m.group(1) + m.group(2) + "[REDACTED]", text)
    text = re.sub(r"\bgsk_[A-Za-z0-9_-]{10,}\b", "gsk_[REDACTED]", text)
    text = re.sub(r"\bghp_[A-Za-z0-9]{36,}\b", "ghp_[REDACTED]", text)
    text = re.sub(r"\bAIza[A-Za-z0-9_-]{20,}\b", "AIza[REDACTED]", text)
    text = re.sub(r"(?i)([a-z][a-z0-9+.-]*://)[^/@\s]+@", r"\1[REDACTED]@", text)
    return text[-400:]


# --- nightly_pack: recursive pack scrub ---
PACK_SCRUB_PATTERNS = [
    re.compile(r'(?i)(api[_-]?key|token|password|secret|credential|auth)\s*=\s*["\']?[^\s"\'&]+'),
    re.compile(r'\bgh[pousr]_[A-Za-z0-9]{4,}\b'),
    re.compile(r'\bgsk_[A-Za-z0-9]{4,}\b'),
    re.compile(r'\bAIza[0-9A-Za-z_-]{4,}\b'),
    re.compile(r'[a-zA-Z][a-zA-Z0-9+.-]*://[^/\s:@]+:[^/\s@]+@'),
    BEARER_RE,
]


def clean_text(s):
    """Remove bidi/zero-width/control chars, keep \\n/\\t and ZWJ."""
    out = []
    for c in s:
        o = ord(c)
        if o == 10 or o == 9:
            out.append(c)
        elif o < 32 or o == 127 or 0xD800 <= o <= 0xDFFF:
            continue
        elif o in (0x200B, 0x200C, 0xFEFF):
            continue
        elif 0x202A <= o <= 0x202E or 0x2066 <= o <= 0x2069:
            continue
        else:
            out.append(c)
    return ''.join(out)


def scrub_string_patterns(text):
    for pat in PACK_SCRUB_PATTERNS:
        text = pat.sub("[redacted]", text)
    return text


def _pack(obj, sensitive, depth=0):
    # Antim jaanch (25 Dec, Mercury): sensitive gayab/None ho toh
    # chup-chaap [] bana kar bina scrub aage badhna fail-open tha.
    # Ab saaf fail-closed: list lazmi hai (khaali list chalegi —
    # pattern scrub phir bhi chalta hai).
    if not isinstance(sensitive, (list, tuple, set)):
        raise ValueError(
            "nightly_pack scrub: sensitive list lazmi hai (fail-closed)")
    sensitive = [s for s in sensitive if isinstance(s, str) and s]
    if depth > 12:
        return "[redacted]"
    if obj is None:
        return None
    if isinstance(obj, float):
        if not math.isfinite(obj):
            return None
        return obj
    if isinstance(obj, (bool, int)):
        return obj
    if isinstance(obj, str):
        text = clean_text(obj[:50000])
        for secret in sensitive:
            if secret in text:
                text = text.replace(secret, "[redacted]")
        return scrub_string_patterns(text)
    if isinstance(obj, (list, tuple)):
        return [_pack(item, sensitive, depth + 1) for item in obj[:5000]]
    if isinstance(obj, set):
        items = sorted(obj, key=lambda x: str(x))
        return [_pack(item, sensitive, depth + 1) for item in items[:5000]]
    if isinstance(obj, dict):
        result = {}
        count = 0
        for key, value in obj.items():
            if count >= 1000:
                break
            count += 1
            if isinstance(key, str):
                safe_key = clean_text(key)
                for secret in sensitive:
                    if secret in safe_key:
                        safe_key = safe_key.replace(secret, "[redacted]")
                safe_key = scrub_string_patterns(safe_key)
                if not safe_key:
                    safe_key = "[empty-key]"
            else:
                safe_key = _pack(key, sensitive, depth + 1)
                if not isinstance(safe_key, (str, int, float, bool)) \
                        and safe_key is not None:
                    safe_key = str(safe_key)
            if safe_key in result:
                n = 1
                while f"{safe_key}__redacted_{n}" in result:
                    n += 1
                safe_key = f"{safe_key}__redacted_{n}"
            result[safe_key] = _pack(value, sensitive, depth + 1)
        return result
    text = clean_text(str(obj)[:50000])
    for secret in sensitive:
        if secret in text:
            text = text.replace(secret, "[redacted]")
    return scrub_string_patterns(text)


_PROFILES = {
    "manifest": lambda v, kw: _whole_text(v, MANIFEST_SCRUB_PATTERNS),
    "checklist": lambda v, kw: _whole_text(
        v, CHECKLIST_SCRUB_PATTERNS, CHECKLIST_SCRUB_REGEX,
        unprintable="<unprintable>"),
    "chotu": lambda v, kw: _chotu(v),
    "comment": lambda v, kw: _comment(v),
    "dry_run": lambda v, kw: _dry_run(v),
    "media": lambda v, kw: _media(v),
    "remotion": lambda v, kw: _remotion(v),
    "nightly_pack": lambda v, kw: _pack(
        v, kw.get("sensitive"), kw.get("depth", 0)),
    "whisper": lambda v, kw: (
        v.replace(kw["secret"], "[REDACTED]")
        if kw.get("secret") and isinstance(kw["secret"], str) else v),
}


def scrub(value, *args, profile="comment", **kwargs):
    """Ek canonical scrub. Purane signature barkarar:
    _scrub(text) / _scrub(text, secret) [whisper] /
    _scrub(obj, sensitive, depth) [nightly_pack]."""
    if profile == "whisper" and args:
        kwargs.setdefault("secret", args[0])
    elif profile == "nightly_pack" and args:
        kwargs.setdefault("sensitive", args[0])
        if len(args) > 1:
            kwargs.setdefault("depth", args[1])
    elif args:
        raise TypeError(f"scrub profile {profile!r} extra arg nahi leta")
    fn = _PROFILES.get(profile)
    if fn is None:
        raise ValueError(f"anjaan scrub profile: {profile!r}")
    return fn(value, kwargs)
