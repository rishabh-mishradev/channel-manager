"""Telegram alert — approval/error khabar Rishabh tak.

Dry-run default: TELEGRAM_ALERTS_ENABLED=true + TELEGRAM_BOT_TOKEN +
TELEGRAM_CHAT_ID teeno hon tabhi asal message jata hai; warna network
call bilkul nahi, payload wapas milta hai jaanch ke liye.
Chat ID paane ka raasta: bot ko "hi" bhejo (ho chuka hai), phir
getUpdates se chat id nikal kar GitHub Secret TELEGRAM_CHAT_ID mein
daalo — value code/chat mein kabhi nahi.
Madhav alert bot alag hai, ye Channel Manager bot hai — untouched.

14 Dec sudhaar (backend e): pehle network fail par exception upar
phat-ta tha (nightly ruk sakta tha) aur error mein token wala URL aa
sakta tha. Ab: fail = {dry_run: False, error: wajah} token-redact ke
saath, 429 par ek baar ruk kar dobara, text 4096 seema ke andar kata.
Alert kabhi main kaam nahi rokega.

15 Dec hardening: token/chat_id sirf ASCII, canonical (strip) roop har
jagah; text se token/chat_id redact aur bidi/zero-width saaf; dry-run
payload chat_id redacted; truncation poori 4096 seema use karta hai;
JSON 429 par bhi retry; env .get fail ho toh dry-run; lone surrogate
saaf.

16 Dec retry_after clamp: JSON 429 parameters.retry_after=999 par pehle
sleep(5) hota tha — ab 30 par clamp (999->30, 0/negative/galat->5).
HTTP Retry-After par bhi wahi niyam.
"""
import json
import os
import time
import urllib.error
from collections.abc import Mapping
import urllib.request

_MAX_TEXT = 4096          # Telegram sendMessage seema
_MAX_READ = 64 * 1024    # response read cap
_SUFFIX = "…[kata gaya]"

_ASCII_DIGITS = set("0123456789")
_ASCII_ALNUM = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789")

_BIDI_CONTROLS = frozenset({
    0x061C,  # ARABIC LETTER MARK
    0x200E, 0x200F,  # LRM, RLM
    0x202A, 0x202B, 0x202C, 0x202D, 0x202E,  # embeddings/overrides/pop
    0x2066, 0x2067, 0x2068, 0x2069,  # isolates
})

_ZERO_WIDTH = frozenset({
    0x200B,  # ZERO WIDTH SPACE
    # 0x200C ZWNJ / 0x200D ZWJ NAHI hataye: Devanagari conjunct aur
    # emoji sequence ki shaping inhi se banti hai (apply-lane sudhaar).
    0x2060,  # WORD JOINER
    0xFEFF,  # ZERO WIDTH NO-BREAK SPACE
})


def _env(env):
    # Mapping check: non-mapping -> fail-closed dry-run (koi crash nahi)
    if env is None:
        return os.environ
    if not isinstance(env, Mapping):
        return {}
    return env


def _env_get(env, key, default=None):
    """Safe env access: .get exception ho toh default."""
    try:
        return env.get(key, default)
    except Exception:
        return default


def _is_valid_token(token):
    if not isinstance(token, str):
        return False
    token = token.strip()
    if not token:
        return False
    if ":" not in token:
        return False
    left, right = token.split(":", 1)
    # left must be ASCII digits, length 5..15
    if not left or not all(c in _ASCII_DIGITS for c in left):
        return False
    if not (5 <= len(left) <= 15):
        return False
    # right allowed chars [A-Za-z0-9_-], length 20..80
    if not right or not (20 <= len(right) <= 80):
        return False
    if not all(c in _ASCII_ALNUM or c in "_-" for c in right):
        return False
    return True


def _is_valid_chat_id(chat_id):
    if not isinstance(chat_id, str):
        return False
    chat_id = chat_id.strip()
    if not chat_id:
        return False
    if chat_id.startswith("-"):
        body = chat_id[1:]
        if not body:
            return False
    else:
        body = chat_id
    if not body or not all(c in _ASCII_DIGITS for c in body):
        return False
    body = body.lstrip("0") or "0"
    if body == "0":
        return False
    if len(body) > 18:
        return False
    return True


def _safe_kind(kind):
    if kind not in ("approval", "error", "info"):
        return "info"
    return kind


def _clean_text(text):
    try:
        out = str(text)
    except Exception:
        try:
            out = repr(text)
        except Exception:
            out = "<unprintable>"
    # Control, bidi, zero-width hatao; newline/tab rahne do
    filtered = []
    for ch in out:
        cp = ord(ch)
        if ch == "\n" or ch == "\t":
            filtered.append(ch)
        elif cp < 32 or (0x7F <= cp <= 0x9F):
            continue
        elif cp in _BIDI_CONTROLS or cp in _ZERO_WIDTH:
            continue
        else:
            filtered.append(ch)
    out = "".join(filtered)
    # Lone surrogate saaf karo (valid UTF-8 banao)
    out = out.encode("utf-8", errors="ignore").decode("utf-8", errors="ignore")
    return out


def _truncate(s):
    if len(s) <= _MAX_TEXT:
        return s
    max_body = _MAX_TEXT - len(_SUFFIX)
    cut = s[:max_body]
    # Surrogate pair na toote
    if cut and 0xD800 <= ord(cut[-1]) <= 0xDBFF:
        cut = cut[:-1]
    return cut + _SUFFIX


def _redact(text, token, chat_id):
    out = str(text)
    if token:
        out = out.replace(token, "<token-redacted>")
    if chat_id:
        out = out.replace(chat_id, "<chat-id-redacted>")
    return out


def _cap(text, n=200):
    out = str(text)
    if len(out) > n:
        out = out[:n] + "…"
    return out


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Redirects mana: HTTPError 3xx fail banega
        raise urllib.error.HTTPError(
            req.full_url, code, f"redirect not allowed: {newurl}", headers, fp)


def _build_opener():
    return urllib.request.build_opener(_NoRedirectHandler())


def _retry_after(value, sleep):
    """retry_after parse karo, cap 1..30, default 5, phir sleep."""
    retry = 5
    try:
        if value is not None:
            ra_int = int(str(value).strip())
            if ra_int >= 1:
                retry = min(ra_int, 30)
    except Exception:
        retry = 5
    try:
        sleep(retry)
    except Exception:
        pass  # C49:PROCESS-WAIT
    return retry


# C38: bahar-send ki ek soochi — docs/OUTBOUND-SENDS.md isi se
# milti hai, summary/docs jhooth nahi bolenge. Posting taale se
# bahar wale send yahan saaf dikhte hain, chhupe nahi.
OUTBOUND_SENDS = (
    {"name": "telegram_alert", "module": "telegram_alert.send_alert",
     "gate": "TELEGRAM_ALERTS_ENABLED=true + token/chat",
     "posting_lock": False},
    {"name": "telegram_archive",
     "module": "storage_archive.telegram_archive",
     "gate": "TELEGRAM_BOT_TOKEN + TG_ARCHIVE_CHAT_ID secret",
     "posting_lock": False},
    {"name": "posting", "module": "posting.post_approved_item",
     "gate": "POSTING_ENABLED + Final OK + per-post APPROVED",
     "posting_lock": True},
    {"name": "comment_dm_reply",
     "module": "comment_dm_engine.send_reply",
     "gate": "posting taala + APPROVED reply + kill-switch",
     "posting_lock": True},
)


def alert_gate(env=None):
    env = _env(env)
    enabled = _env_get(env, "TELEGRAM_ALERTS_ENABLED", "false")
    if not isinstance(enabled, str):
        return False, "TELEGRAM_ALERTS_ENABLED galat hai — dry-run"
    if enabled.strip().lower() != "true":
        return False, "TELEGRAM_ALERTS_ENABLED=false — dry-run"
    token = _env_get(env, "TELEGRAM_BOT_TOKEN")
    if not _is_valid_token(token):
        return False, "TELEGRAM_BOT_TOKEN env mein nahi / galat — dry-run"
    chat_id = _env_get(env, "TELEGRAM_CHAT_ID")
    if not _is_valid_chat_id(chat_id):
        return False, (
            "TELEGRAM_CHAT_ID env mein nahi / galat — dry-run "
            "(bot ko hi bhej kar getUpdates se lo)")
    return True, "alert chalu hai"


def send_alert(text, kind="info", env=None, opener=None, sleep=time.sleep):
    """kind: approval | error | info. Dry-run mein payload dict wapas.
    opener(url, payload_dict)->dict test ke liye; asal mein urllib.
    Kabhi nahi uthta — har input pe dict deta hai."""
    env = _env(env)
    kind = _safe_kind(kind)
    text = _clean_text(text)

    # Canonical (strip) token / chat_id
    token = _env_get(env, "TELEGRAM_BOT_TOKEN", "")
    if not isinstance(token, str):
        token = ""
    token = token.strip()

    chat_id = _env_get(env, "TELEGRAM_CHAT_ID", "<chat-id>")
    if not isinstance(chat_id, str):
        chat_id = "<chat-id>"
    chat_id = chat_id.strip()

    # Text se token/chat_id redact
    text = _redact(text, token, chat_id)
    full = _truncate(f"[Channel Manager:{kind}] {text}")

    # Asal payload (sahi canonical chat_id)
    payload = {"chat_id": chat_id, "text": full}
    # Dry-run payload (redacted chat_id)
    dry_payload = {"chat_id": "<chat-id-redacted>", "text": full}

    ok, wajah = alert_gate(env)
    if not ok:
        return {"dry_run": True, "wajah": wajah, "payload": dry_payload}

    def _once():
        if opener is not None:
            result = opener(
                f"https://api.telegram.org/bot{token}/sendMessage", payload)
            # opener result dict hona chahiye; nahi to fail
            if not isinstance(result, dict):
                raise ValueError("opener returned non-dict")
            return result
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"})
        with _build_opener().open(req, timeout=30) as r:
            raw = r.read(_MAX_READ + 1)
            if len(raw) > _MAX_READ:
                raise ValueError("response too large")
            return json.loads(raw)

    last_error = "unknown"
    for koshish in (1, 2):
        try:
            result = _once()
        except urllib.error.HTTPError as e:
            code = e.code
            if code == 429 and koshish == 1:
                last_error = "429 (HTTP)"
                try:
                    ra = e.headers.get("Retry-After")
                except Exception:
                    ra = None
                _retry_after(ra, sleep)
                continue
            cleaned = _redact(f"Telegram HTTP {code} — alert nahi gaya "
                              "(token/chat-id jaancho)", token, chat_id)
            return {"dry_run": False, "error": cleaned}
        except Exception as e:
            last_error = _redact(str(e), token, chat_id)
            return {"dry_run": False,
                    "error": f"Telegram alert fail: {_cap(last_error)}"}

        if not isinstance(result, dict):
            return {"dry_run": False,
                    "error": "Telegram ne galat jawab diya (dict nahi)"}

        if result.get("ok") is not True:
            if result.get("error_code") == 429 and koshish == 1:
                last_error = "429 (JSON)"
                params = result.get("parameters")
                retry_after = None
                if isinstance(params, dict):
                    retry_after = params.get("retry_after")
                _retry_after(retry_after, sleep)
                continue
            desc = _redact(result.get("description", "?"), token, chat_id)
            return {"dry_run": False,
                    "error": f"Telegram ne mana kiya: {_cap(desc)}"}

        return {"dry_run": False, "result": result}

    return {"dry_run": False,
            "error": "Telegram 429 — alert nahi gaya " + last_error}


if __name__ == "__main__":
    import sys
    print(json.dumps(send_alert(" ".join(sys.argv[1:]) or "test alert"),
                     ensure_ascii=False, indent=2))

