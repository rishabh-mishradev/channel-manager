# Mercury checklist_ops hardening draft — 15 Dec 2026

**Apply NAHI hua.** Asal pipeline untouched. Draft /tmp overlay mein jaancha gaya.

## Gap (probe se sabit, asal code par)
- `_is_public_https_url` docstring daava karta tha non-canonical IP band hain, par `https://0177.0.0.1`, `https://0x7f000001`, `https://127.1` teeno True (inet_aton loopback SSRF), `https://100.64.0.1` (CGNAT, is_global False) True, base path `/../admin` aur `/%2e%2e/admin` True, host mein `%` True.
- `_scrub` bypass: `ya29.abc123`, `Authorization: Basic ...` saaf nikal jaate the.
- `_normalize_hook` extra field (api_key/nested token) retain karta tha aur returned hook_line normalize nahi hoti thi (space/newline ke saath) — channel_plan ka youtube_pack 'unavailable' ho jaata tha.
- `_validate_channel_topic` NUL/bidi-override (U+202E)/secret-topic accept karta tha.
- `morning_alert` ready=0 par bhi bhejta tha, raw send_alert status (token samet) return karta tha, duplicate plan gin-ta tha.
- `ops_report` hamesha `supabase_keepalive()` = asal network call karta tha, malformed topics aur default dry-run par bhi.
- `supabase_keepalive` opener status float 200.9 / string '200' ok maan-ta tha.
- `self_improvement` today system-local date (IST nahi), rows tuple reject.
- `analytics_checkpoints` age 5.96h round hokar 6.0 dikhta tha par due khaali.
- `_template_status` nested value scrub nahi hoti thi; secret-like key ke neeche plain value (abc123) bach jaati thi.
- `meta_refresh_status` per-channel row non-dict ho toh crash ka raasta.
- `channel_plan` human_entries tuple chup-chaap [], blank ledger_path PublishLedger('') crash-scrub.

## Mercury rounds (low, max 65536, ek-ek call)
- Round 1: 46,667 token, poori file + test. Module Muse probe **40/40 PASS**; apne test 16/18 (telegram chhota token pattern, template deep-scrub key ummeed).
- Corrected round: 7,575 token, test sudhaar sahi, par module patch mein pattern `{35}` invent (asal `{30,}`) — Muse splice se `{10,}` kiya.
- Muse splice ek aur: `_deep_scrub` mein secret-like key ke neeche ki value bhi `<secret-scrubbed>` (corrected test ne asal hole pakda).

## Test (offline /tmp overlay, network mock/zero)
- Naya `test_checklist_ops_hardening_15dec.py` **18/18 PASS**
- Maujooda overlay: checklist_ops 5/5, master_checklist 18/18, apply_batch5 36/36, batch15_laneA 59/59 PASS
- Muse probe 40/40 (SSRF block/allow, scrub, hook, topic, morning, ops network, opener, age, plan)

## Apply-ready shartein
- Poori file replacement + naya test file + poori suite (Windows laptop samet) + laptop copy/commit/push/CI.
- **Caller badlav zaroori:** `ops_report` naya kwarg `allow_network=False` default hai — nightly keepalive chahiye toh `pipeline/nightly_pack.py` ke `ops_report(...)` call mein `allow_network=True` jodna hoga, warna keepalive band rahega (fail-closed, par #02 pause-suraksha rukegi). Owner ko batana hai.
- Behaviour badlav: morning_alert ready=0 par nahi bhejega; hook extra/secret field girenge; topic control/bidi/secret reject; base URL path/port sakht (sirf '' ya '/', port None/443).
- Live keepalive/Telegram **NOT VERIFIED** (network mock tha).

## Agla gap
Apply lane (pichle saare draft + ye) ya agla untouched gap (channel_formats render side: label unused, hardlink out=input alias, silent reel).

## Draft module — pipeline/checklist_ops.py (poori file)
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

Hardened: SSRF via inet_aton forms blocked, deep secret scrub, hook
normalization, per-channel meta guard, IST default dates, allow_network
gate on ops_report.
"""
from collections.abc import Mapping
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
    from pipeline.meta_token_channels import channel_status as _meta_channels
    from pipeline.safe_zones import check_layout
    from pipeline.telegram_alert import send_alert
    from pipeline.thumbnail_engine import thumbnail_html
    from pipeline.clip_engine import template_status as _clip_template_status
    from pipeline.analytics_api import winner_flop as _analytics_winner_flop
    from pipeline.pacing import analyze_pacing
except ImportError:
    from dry_run import run_dry_run
    from growth_pack import instagram_pack, youtube_pack
    from guardrails import PublishLedger
    from hook_rotation import next_hook
    from human_ratio import ratio as human_ratio
    from media_host import plan as media_host_plan
    from meta_token_refresh import refresh_due
    from meta_token_channels import channel_status as _meta_channels
    from safe_zones import check_layout
    from telegram_alert import send_alert
    from thumbnail_engine import thumbnail_html
    from clip_engine import template_status as _clip_template_status
    from analytics_api import winner_flop as _analytics_winner_flop
    from pacing import analyze_pacing

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
CHANNELS = ("snap", "ramtech", "editing")

_SCRUB_PATTERNS = (
    "token", "key", "secret", "password", "bearer", "apikey", "api_key",
    "ya29.", "authorization", "ghp_", "github_pat_",
    "xoxb-", "xoxa-", "xoxp-", "xoxr-", "xoxs-",
)

_SCRUB_REGEX_PATTERNS = (
    re.compile(r"\bbasic\s+[A-Za-z0-9+/=]{8,}", re.IGNORECASE),
    re.compile(r"\bbearer\s+[A-Za-z0-9._-]{8,}", re.IGNORECASE),
    re.compile(r"\bsk-[A-Za-z0-9_-]{8,}"),
    re.compile(r"\d{5,}:[A-Za-z0-9_-]{10,}"),  # telegram bot token
    re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"),  # JWT
)

_HOOK_ALLOWLIST = frozenset({
    "hook_line", "channel", "topic", "created_at", "updated_at",
    "rotation_count", "source", "notes", "id", "title",
})

_CONTROL_CHARS = frozenset(chr(i) for i in range(32)) | frozenset({chr(127)})
_BIDI_CONTROLS = frozenset({
    "\u202a", "\u202b", "\u202c", "\u202d", "\u202e",
    "\u2066", "\u2067", "\u2068", "\u2069",
    "\u200e", "\u200f",
})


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
    for regex in _SCRUB_REGEX_PATTERNS:
        if regex.search(text):
            return "<secret-scrubbed>"
    stripped = text.strip()
    if len(stripped) >= 32 and len(stripped.split()) == 1:
        return "<opaque-scrubbed>"
    return text


def _is_secret_like(key):
    """True if key name looks secret-like."""
    low = str(key).lower()
    for pat in _SCRUB_PATTERNS:
        if pat in low:
            return True
    for regex in _SCRUB_REGEX_PATTERNS:
        if regex.search(str(key)):
            return True
    return False


def _is_secret_like_value(value):
    """True if string value contains secret patterns (no opaque check)."""
    if value is None or not isinstance(value, str):
        return False
    low = value.lower()
    for pat in _SCRUB_PATTERNS:
        if pat in low:
            return True
    for regex in _SCRUB_REGEX_PATTERNS:
        if regex.search(value):
            return True
    return False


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
    if any(c in _CONTROL_CHARS for c in topic_stripped):
        return False, "topic contains control characters"
    if any(c in _BIDI_CONTROLS for c in topic_stripped):
        return False, "topic contains bidi override"
    if _is_secret_like_value(topic_stripped):
        return False, "topic contains secret-like content"
    return True, topic_stripped


def _normalize_hook(hook):
    """Returns (ok, hook_dict_or_None, error).

    Only allowlisted hook keys survive; hook_line normalized (strip,
    CRLF->space, collapse spaces); nested dict/list dropped; secret-like
    keys/values dropped.
    """
    if hook is None:
        return True, None, ""
    if not isinstance(hook, dict):
        return False, None, "hook non-dict"
    line = hook.get("hook_line")
    if line is None:
        return False, None, "hook missing hook_line"
    if not isinstance(line, str):
        return False, None, "hook_line non-str"
    line = re.sub(r"\s+", " ",
                  line.replace("\r", " ").replace("\n", " ")).strip()
    if not line:
        return False, None, "hook_line blank"
    if len(line) > 500:
        return False, None, "hook_line too long"
    normalized = {"hook_line": line}
    for k, v in hook.items():
        if k == "hook_line" or k not in _HOOK_ALLOWLIST:
            continue
        if isinstance(v, (str, int, float, bool)) or v is None:
            if not _is_secret_like(k) and not _is_secret_like_value(v):
                normalized[k] = v
    return True, normalized, ""


_PACING_RULE = "har 2.5-4s visual change; pehla cut 3s ke andar"


def _pacing_plan(pacing_shots, pacing_duration=None):
    """Asal shot list par hi pacing score; bina shots NOT VERIFIED."""
    if pacing_shots is None:
        return {"ok": False, "score": None, "status": "NOT_VERIFIED",
                "warnings": ["shot list nahi mili — pacing jaanch nahi hui"],
                "rule": _PACING_RULE}
    try:
        result = analyze_pacing(pacing_shots, duration=pacing_duration)
    except Exception:
        return {"ok": False, "score": None, "status": "ERROR",
                "warnings": ["pacing jaanch fail — shot list/duration theek karo"],
                "rule": _PACING_RULE}
    if not isinstance(result, dict):
        return {"ok": False, "score": None, "status": "ERROR",
                "warnings": ["pacing analyzer ka jawab malformed hai"],
                "rule": _PACING_RULE}
    score = result.get("score")
    warnings = result.get("warnings")
    valid = (type(result.get("ok")) is bool
             and type(score) in (int, float)
             and score == score and score not in (float("inf"), float("-inf"))
             and 0 <= score <= 100
             and isinstance(warnings, list)
             and all(isinstance(w, str) for w in warnings)
             and (result.get("ok") is not True or score >= 70))
    if not valid:
        return {"ok": False, "score": None, "status": "ERROR",
                "warnings": ["pacing analyzer ka jawab malformed hai"],
                "rule": _PACING_RULE}
    pacing = dict(result)
    pacing["status"] = "VERIFIED" if pacing["ok"] else "FAILED"
    pacing["rule"] = _PACING_RULE
    return pacing


def channel_plan(channel, topic, history=None, human_entries=None,
                 ledger_path=None, approved=False, hook=None,
                 pacing_shots=None, pacing_duration=None):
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
            ok_norm, hook_dict, hook_err = _normalize_hook(hook_dict)
            if not ok_norm:
                return _safe_error(hook_err)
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
    if not isinstance(human_entries, (list, tuple)):
        human_entries = []
    if isinstance(human_entries, tuple):
        human_entries = list(human_entries)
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

    # pacing — asal shot list bina score invent nahi hoga
    pacing = _pacing_plan(pacing_shots, pacing_duration)
    pack["pacing"] = pacing

    # guardrail
    guard = None
    if ledger_path is not None:
        if not isinstance(ledger_path, str) or not ledger_path.strip():
            guard = {"error": "ledger_path blank or non-str"}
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


def _deep_scrub(value, depth=0, max_depth=5, max_items=100):
    """Deep-scrub strings in nested structures; cap depth/size."""
    if depth > max_depth:
        return "<max-depth-exceeded>"
    if isinstance(value, str):
        return _scrub(value)
    if isinstance(value, dict):
        if len(value) > max_items:
            return {"error": "template_status too large"}
        result = {}
        for k, v in value.items():
            scrubbed_key = _scrub(str(k))
            # secret-like key ke neeche ki value bhi secret hai,
            # chahe woh plain dikhe (abc123)
            result[scrubbed_key] = (
                "<secret-scrubbed>" if scrubbed_key != str(k)
                else _deep_scrub(v, depth + 1, max_depth, max_items))
        return result
    if isinstance(value, (list, tuple)):
        if len(value) > max_items:
            return ["<too-large>"]
        return [_deep_scrub(v, depth + 1, max_depth, max_items)
                for v in value]
    return value


def _template_status():
    """FFmpeg/Whisper/Remotion asal haalat (backend d) — daava nahi."""
    try:
        result = _clip_template_status()
        if not isinstance(result, dict):
            return {"error": "template_status malformed"}
        return _deep_scrub(result)
    except Exception:
        return {"error": "template_status unavailable"}


def _looks_like_inet_aton(host):
    """True if host looks like an inet_aton-style numeric address
    (1-4 numeric parts, hex 0x, octal leading 0, single integer)."""
    parts = host.split(".")
    if not 1 <= len(parts) <= 4:
        return False
    for part in parts:
        if not part:
            return False
        if part.startswith("0x") or part.startswith("0X"):
            try:
                int(part[2:], 16)
            except ValueError:
                return False
        elif part.startswith("0") and len(part) > 1:
            try:
                int(part, 8)
            except ValueError:
                return False
        elif not part.isdigit():
            return False
    return True


def _is_public_https_url(url):
    """Return True only for https public host: no userinfo, no query/
    fragment, no CRLF, no localhost/private/loopback/link-local/reserved
    IPs (including non-canonical 2130706433/0x7f000001/0177.0.0.1/
    127.1, *.localhost), no inet_aton-style numeric hosts, no % in host,
    base path empty or single / only, port None or 443."""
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
    # base path must be empty or single / only
    if parsed.path not in ("", "/"):
        return False
    # port must be None or 443
    try:
        port = parsed.port
    except ValueError:
        return False
    if port is not None and port != 443:
        return False
    host = parsed.hostname
    if not host:
        return False
    # reject % in host
    if "%" in host:
        return False
    host_lower = host.lower().rstrip(".")
    if host_lower in ("localhost",) or host_lower.endswith(".localhost"):
        return False
    # reject inet_aton-style numeric hosts
    if _looks_like_inet_aton(host_lower):
        return False
    # try IP parse
    try:
        ip = ipaddress.ip_address(host_lower)
    except ValueError:
        ip = None
    if ip is not None:
        if not ip.is_global:
            return False
    else:
        try:
            ip2 = ipaddress.ip_address(host)
            if not ip2.is_global:
                return False
        except ValueError:
            pass
    return True


def supabase_keepalive(env=None, opener=None):
    """#02: 7 din pause se bachne ke liye halki REST ping. Key env se.

    Hardened: env non-dict -> fail closed. base must be https public
    host (block http/localhost/private/loopback/link-local/reserved IPs
    incl non-canonical forms, userinfo, query/fragment, CRLF,
    *.localhost, inet_aton forms, % in host, non-empty base path,
    non-443 port). blank/CRLF/huge key blocked. opener non-callable:
    do NOT fall back to real network — return fail closed. opener
    exception/return scrubbed; ok only on exact int (not bool) status
    200-299. Real urlopen: no redirect following with Authorization
    (custom handler), timeout 30, response status handling, exceptions
    scrubbed."""
    if env is None:
        env = os.environ
    if not isinstance(env, Mapping):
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
        raw_status = getattr(result, "status", result)
        if isinstance(raw_status, bool):
            status = -1
            ok = False
        elif isinstance(raw_status, int) and 200 <= raw_status <= 299:
            status = raw_status
            ok = True
        elif isinstance(raw_status, int):
            status = raw_status
            ok = False
        else:
            status = -1
            ok = False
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
            if isinstance(status, bool):
                return {"ok": False, "dry_run": False, "status": -1}
            if isinstance(status, int) and 200 <= status <= 299:
                return {"ok": True, "dry_run": False, "status": status}
            return {"ok": False, "dry_run": False, "status": status}
    except urllib.error.HTTPError as e:
        return {"ok": False, "dry_run": False, "status": e.code}
    except Exception:
        return {"ok": False, "dry_run": False,
                "wajah": _scrub("network error")}


def meta_refresh_status(env=None):
    """#11: token refresh due hai ya nahi — token kabhi nahi dikhta.
    env non-dict -> fail closed; issued malformed/blank/CRLF/huge -> fail
    closed; refresh_due exceptions scrubbed; per-channel rows guarded
    against non-dict values."""
    if env is None:
        env = os.environ
    if not isinstance(env, Mapping):
        return {"ok": False, "wajah": "env malformed — refresh jaanch band"}
    # batch15 per-channel: koi bhi IG_TOKEN_<CH>/issued_<CH> ho toh
    # teeno channel ki alag haalat hi sach hai (token value kabhi nahi)
    if any(env.get(f"IG_TOKEN_{c.upper()}") is not None
           or env.get(f"META_TOKEN_ISSUED_AT_{c.upper()}") is not None
           for c in CHANNELS):
        try:
            _cs = _meta_channels(env)
        except Exception:
            return {"ok": False,
                    "wajah": "per-channel refresh jaanch unavailable — scrub"}
        _rows = _cs.get("channels") or {}
        if not isinstance(_rows, dict):
            _rows = {}
        safe_rows = {}
        for k, v in _rows.items():
            if isinstance(v, dict):
                safe_rows[k] = v
            else:
                safe_rows[k] = {"ok": False, "due": False,
                                "expired": False,
                                "wajah": "malformed channel row"}
        _rows = safe_rows
        return {"ok": _cs.get("ok") is True,
                "due": any(r.get("due") for r in _rows.values()),
                "expired": any(r.get("expired") for r in _rows.values()),
                "channels": _rows}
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
    accepted for strings; date-only rejected. Age rounded to 2 decimals."""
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
    return {"age_hours": round(age_h, 2), "due": due, "next": nxt}


def self_improvement(rows, today=None):
    """#29: 14-din winner/flop se agle video ke niyam (LLM bina bhi).
    rows non-list/tuple -> safe; today non-date/str -> safe default (IST);
    winner_flop exceptions scrubbed; malformed today adds wajah."""
    if not isinstance(rows, (list, tuple)):
        return {"sunday_review": False, "winner_flop": {},
                "rules": ["winner format ke 3 naye angle banao",
                          "3 flop wala format band karo",
                          "hook winner ko wazan, par cycle repeat nahi",
                          "human ratio kam ho toh agla post face/own-voice"],
                "wajah": "rows malformed"}
    if isinstance(rows, tuple):
        rows = list(rows)
    wajah = None
    try:
        import analytics_api
        wf = analytics_api.winner_flop(rows)
    except Exception:
        wf = {"error": "winner_flop unavailable"}
    if not isinstance(wf, dict):
        wf = {"error": "winner_flop malformed"}
    if today is None:
        today = datetime.datetime.now(IST).date()
    elif isinstance(today, datetime.datetime):
        today = today.date()
    elif isinstance(today, str):
        try:
            today = datetime.date.fromisoformat(today.strip())
        except ValueError:
            today = datetime.datetime.now(IST).date()
            wajah = "today malformed — IST default used"
    elif isinstance(today, datetime.date):
        pass
    else:
        today = datetime.datetime.now(IST).date()
        wajah = "today malformed type — IST default used"
    result = {"sunday_review": today.weekday() == 6,
              "winner_flop": wf,
              "rules": ["winner format ke 3 naye angle banao",
                        "3 flop wala format band karo",
                        "hook winner ko wazan, par cycle repeat nahi",
                        "human ratio kam ho toh agla post face/own-voice"]}
    if wajah:
        result["wajah"] = wajah
    return result


def morning_alert(plans):
    """#06: subah 9 baje approval khabar (lead alert scope ke bahar).
    plans non-list/non-dict items -> safe; send_alert exceptions
    scrubbed; count only valid hook dicts; dedupe by (channel, hook_line);
    ready==0 -> no send; status scrubbed summary only (never raw)."""
    if not isinstance(plans, list):
        return {"ok": False, "sent": False, "wajah": "plans non-list"}
    valid_plans = []
    seen = set()
    for p in plans:
        if not isinstance(p, dict):
            continue
        hook = p.get("hook")
        if not isinstance(hook, dict):
            continue
        hook_line = hook.get("hook_line")
        if not isinstance(hook_line, str) or not hook_line.strip():
            continue
        channel = p.get("channel", "")
        key = (channel, hook_line.strip())
        if key in seen:
            continue
        seen.add(key)
        valid_plans.append(p)
    ready = len(valid_plans)
    if ready == 0:
        return {"ok": True, "sent": False, "count": 0,
                "wajah": "no ready plans — alert not sent"}
    try:
        result = send_alert(
            f"{ready} channel plan taiyaar hai — approval ke liye "
            f"Channel Manager kholo", kind="approval")
        if isinstance(result, dict):
            status = {"ok": result.get("ok") is True}
        else:
            status = {"ok": True}
        return {"ok": True, "sent": True, "count": ready, "status": status}
    except Exception:
        return {"ok": False, "sent": False, "count": ready,
                "wajah": "send_alert unavailable — scrub"}


def _keepalive_entry(allow_network):
    """Return supabase keepalive entry; no network unless allow_network."""
    if allow_network:
        return supabase_keepalive()
    return {"ok": False, "dry_run": True,
            "wajah": "network band (allow_network=False)"}


def ops_report(topics, analytics_rows=None, human_entries=None,
               hooks=None, hook_histories=None, send_morning_alert=False,
               pacing_shots_by_channel=None,
               pacing_duration_by_channel=None,
               allow_network=False):
    """Build ops report. By default does NOT send morning alert
    (send_morning_alert=False) — safe side-effect default. topics
    non-dict -> safe; unknown channels ignored; malformed hooks/
    hook_histories handled per-channel; one channel failure must not
    kill others. Returns dict with plans + subsystem statuses, all
    fail-closed. allow_network=False (default) blocks supabase
    keepalive network calls."""
    if topics is None or not isinstance(topics, dict):
        return {"plans": [], "supabase_keepalive": _keepalive_entry(
                    allow_network),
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
    if not isinstance(human_entries, (list, tuple)):
        human_entries = []
    if isinstance(human_entries, tuple):
        human_entries = list(human_entries)
    plans = []
    for ch in CHANNELS:
        if ch not in topics:
            continue
        topic = topics[ch]
        shots = (pacing_shots_by_channel.get(ch)
                 if isinstance(pacing_shots_by_channel, Mapping)
                 else "__malformed_pacing_mapping__"
                 if pacing_shots_by_channel is not None else None)
        duration = (pacing_duration_by_channel.get(ch)
                    if isinstance(pacing_duration_by_channel, Mapping)
                    else "__malformed_pacing_mapping__"
                    if pacing_duration_by_channel is not None else None)
        plan = channel_plan(
            ch, topic,
            human_entries=human_entries,
            hook=hooks.get(ch),
            history=hook_histories.get(ch) if isinstance(
                hook_histories.get(ch), (list, tuple)) else None,
            pacing_shots=shots, pacing_duration=duration)
        plans.append(plan)
    morning = morning_alert(plans) if send_morning_alert else {
        "ok": True, "sent": False, "count": sum(
            1 for p in plans if isinstance(p, dict) and isinstance(
                p.get("hook"), dict) and isinstance(p["hook"].get("hook_line"), str)
            and p["hook"]["hook_line"].strip()),
        "dry_run": True,
        "note": "morning alert not sent (default safe)"}
    return {"plans": plans,
            "supabase_keepalive": _keepalive_entry(allow_network),
            "meta_refresh": meta_refresh_status(),
            "self_improvement": self_improvement(analytics_rows),
            "morning_alert": morning}


if __name__ == "__main__":
    topics = {"snap": "shayari intezaar", "ramtech": "cafe QR ordering demo",
              "editing": "wedding before after"}
    print(json.dumps(ops_report(topics), ensure_ascii=False, indent=2,
                     default=str)[:4000])
```

## Draft test — pipeline/tests/test_checklist_ops_hardening_15dec.py
```python
"""checklist_ops wiring jaanch — module naam ke nahi, chalte hain."""
import datetime, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import checklist_ops as ops


class OpsTest(unittest.TestCase):
    def test_channel_plan_sab_hisse(self):
        p = ops.channel_plan("snap", "shayari intezaar")
        self.assertTrue(p["hook"]["hook_line"])
        self.assertTrue(p["youtube_pack"]["pinned_comment"])
        self.assertTrue(p["instagram_pack"]["hashtags"])
        self.assertTrue(p["safe_zone_layout"]["ok"])
        self.assertIn("cold DM BAN", p["instagram_pack"]["auto_dm_rule"])
        # media nahi = dry-run imaandari se FAIL, nakli pass nahi
        self.assertFalse(p["dry_run"]["ok"])

    def test_keepalive_bina_secret_dry(self):
        r = ops.supabase_keepalive(env={})
        self.assertTrue(r["dry_run"] and not r["ok"])
        r = ops.supabase_keepalive(
            env={"SUPABASE_URL": "https://x.supabase.co",
                 "SUPABASE_ANON_KEY": "k"},
            opener=lambda url, key: 200)
        self.assertTrue(r["ok"] and r["status"] == 200)

    def test_keepalive_inet_aton_blocked(self):
        for bad in ("https://0177.0.0.1", "https://0x7f000001",
                    "https://127.1", "https://100.64.0.1",
                    "https://example.com/../admin",
                    "https://example.com/%2e%2e/admin",
                    "https://example.com%2eevil.com",
                    "https://example.com:80"):
            r = ops.supabase_keepalive(
                env={"SUPABASE_URL": bad, "SUPABASE_ANON_KEY": "k"},
                opener=lambda url, key: 200)
            self.assertTrue(r["dry_run"] and not r["ok"], bad)
        # valid stays valid
        r = ops.supabase_keepalive(
            env={"SUPABASE_URL": "https://xyz.supabase.co",
                 "SUPABASE_ANON_KEY": "k"},
            opener=lambda url, key: 200)
        self.assertTrue(r["ok"])

    def test_keepalive_status_strict_int(self):
        for bad_status in (200.9, "200", True, 199, 300, None):
            r = ops.supabase_keepalive(
                env={"SUPABASE_URL": "https://x.supabase.co",
                     "SUPABASE_ANON_KEY": "k"},
                opener=lambda url, key: bad_status)
            self.assertFalse(r["ok"], repr(bad_status))

    def test_scrub_extra_patterns(self):
        self.assertEqual(ops._scrub("ya29.abc123"), "<secret-scrubbed>")
        self.assertEqual(
            ops._scrub("Authorization: Basic dXNlcjpwYXNz"),
            "<secret-scrubbed>")
        self.assertEqual(ops._scrub("ghp_abcdefghijklmnop"), "<secret-scrubbed>")
        self.assertEqual(ops._scrub("xoxb-1234567890"), "<secret-scrubbed>")  # secret-scan:ignore-line
        self.assertEqual(ops._scrub("sk-abcdefghijklmnopqrst"), "<secret-scrubbed>")  # secret-scan:ignore-line
        self.assertEqual(ops._scrub("123456789:AAH4xT0kEnVaLuE"),
                         "<secret-scrubbed>")
        self.assertEqual(ops._scrub("eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abc"),
                         "<secret-scrubbed>")
        # Hinglish untouched
        self.assertEqual(ops._scrub("ye bahut badhiya idea hai"), "ye bahut badhiya idea hai")

    def test_normalize_hook_filters(self):
        ok, hook, err = ops._normalize_hook({
            "hook_line": "  Hello\nWorld  ",
            "api_key": "secret123",
            "nested": {"a": 1},
            "created_at": "2026-01-01",
            "notes": "my token is abc",
        })
        self.assertTrue(ok)
        self.assertEqual(hook["hook_line"], "Hello World")
        self.assertNotIn("api_key", hook)
        self.assertNotIn("nested", hook)
        self.assertIn("created_at", hook)
        self.assertNotIn("notes", hook)

    def test_validate_topic_control_bidi_secret(self):
        self.assertFalse(ops._validate_channel_topic("snap", "a\x00b")[0])
        self.assertFalse(ops._validate_channel_topic("snap", "a\u202eb")[0])
        self.assertFalse(ops._validate_channel_topic("snap", "token abc")[0])
        self.assertTrue(ops._validate_channel_topic("snap", "shayari intezaar")[0])

    def test_morning_alert_zero_ready(self):
        r = ops.morning_alert([])
        self.assertTrue(r["ok"] and not r["sent"] and r["count"] == 0)
        self.assertIn("wajah", r)

    def test_morning_alert_dedupe_and_scrub(self):
        plans = [
            {"channel": "snap", "hook": {"hook_line": "same"}},
            {"channel": "snap", "hook": {"hook_line": "same"}},
            {"channel": "ramtech", "hook": {"hook_line": "same"}},
        ]
        # monkeypatch send_alert to capture call
        calls = []
        orig = ops.send_alert
        ops.send_alert = lambda msg, kind="approval": (calls.append((msg, kind)), {"ok": True, "token": "leak"})[1]
        try:
            r = ops.morning_alert(plans)
        finally:
            ops.send_alert = orig
        self.assertEqual(r["count"], 2)
        self.assertTrue(r["sent"])
        self.assertEqual(r["status"], {"ok": True})
        self.assertNotIn("token", r["status"])

    def test_ops_report_no_network_by_default(self):
        r = ops.ops_report({"snap": "a", "ramtech": "b", "editing": "c"})
        self.assertEqual(len(r["plans"]), 3)
        self.assertTrue(r["morning_alert"]["dry_run"])
        self.assertTrue(r["supabase_keepalive"]["dry_run"])
        self.assertFalse(r["supabase_keepalive"]["ok"])
        self.assertIn("allow_network=False", r["supabase_keepalive"]["wajah"])

    def test_ops_report_malformed_topics_no_network(self):
        r = ops.ops_report(None)
        self.assertTrue(r["supabase_keepalive"]["dry_run"])
        self.assertFalse(r["supabase_keepalive"]["ok"])

    def test_self_improvement_ist_default(self):
        r = ops.self_improvement([])
        self.assertIn("sunday_review", r)
        self.assertIn("winner_flop", r)
        self.assertIn("rules", r)
        # today default should be IST date
        ist_today = datetime.datetime.now(ops.IST).date()
        self.assertEqual(r["sunday_review"], ist_today.weekday() == 6)

    def test_self_improvement_malformed_today_wajah(self):
        r = ops.self_improvement([], today="not-a-date")
        self.assertIn("wajah", r)
        self.assertIn("IST", r["wajah"])

    def test_self_improvement_rows_tuple(self):
        r = ops.self_improvement(("a", "b"))
        self.assertIn("sunday_review", r)
        self.assertNotIn("wajah", r)

    def test_analytics_checkpoint_rounding(self):
        now = datetime.datetime(2026, 12, 14, 9, tzinfo=ops.IST)
        r = ops.analytics_checkpoints("2026-12-13T09:00:00+05:30", now=now)
        self.assertEqual(r["due"], ["T+6h", "T+24h"])
        self.assertEqual(r["next"], "T+72h")
        self.assertEqual(r["age_hours"], 24.0)

    def test_template_status_deep_scrub(self):
        # monkeypatch _clip_template_status
        orig = ops._clip_template_status
        ops._clip_template_status = lambda: {
            "ok": True,
            "nested": {"token": "abc123", "list": ["fine", "key=secret"]},
        }
        try:
            r = ops._template_status()
        finally:
            ops._clip_template_status = orig
        # Deep scrub should replace secret values anywhere in the structure.
        # The key 'token' itself may be scrubbed; we only assert no secret values survive.
        self.assertNotIn("abc123", str(r))
        self.assertNotIn("key=secret", str(r))
        self.assertIn("<secret-scrubbed>", str(r))
        self.assertIn("fine", str(r))

    def test_meta_refresh_per_channel_guard(self):
        # monkeypatch _meta_channels to return malformed rows
        orig = ops._meta_channels
        ops._meta_channels = lambda env: {
            "ok": True,
            "channels": {"snap": {"due": True, "expired": False},
                         "ramtech": "garbage"},
        }
        try:
            r = ops.meta_refresh_status(
                env={"IG_TOKEN_SNAP": "x", "IG_TOKEN_RAMTECH": "y"})
        finally:
            ops._meta_channels = orig
        self.assertTrue(r["ok"])
        self.assertTrue(r["due"])
        self.assertIn("ramtech", r["channels"])
        self.assertFalse(r["channels"]["ramtech"]["due"])

    def test_channel_plan_human_entries_tuple_and_ledger_blank(self):
        p = ops.channel_plan("snap", "topic", human_entries=("a", "b"),
                             ledger_path="")
        self.assertIn("human_ratio", p)
        self.assertEqual(p["guardrail"]["error"], "ledger_path blank or non-str")


if __name__ == "__main__":
    unittest.main()
```
