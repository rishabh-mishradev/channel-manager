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
"""
import json
import os
import time
import urllib.error
from collections.abc import Mapping
import urllib.request

_MAX_TEXT = 4096          # Telegram sendMessage seema
_MAX_READ = 64 * 1024    # response read cap


def _env(env):
    # Mapping check: non-mapping -> fail-closed dry-run (koi crash nahi)
    if env is None:
        return os.environ
    if not isinstance(env, Mapping):
        return {}
    return env


def _is_valid_token(token):
    if not isinstance(token, str):
        return False
    token = token.strip()
    if not token:
        return False
    if ":" not in token:
        return False
    left, right = token.split(":", 1)
    # left must be digits, length 5..15
    if not left or not left.isdigit():
        return False
    if not (5 <= len(left) <= 15):
        return False
    # right allowed chars [A-Za-z0-9_-], length 20..80
    if not right or not (20 <= len(right) <= 80):
        return False
    if not all(c.isalnum() or c in '_-' for c in right):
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
    else:
        body = chat_id
    if not body or not body.isdigit():
        return False
    body = body.lstrip("0") or "0"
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
    # NUL/control hatao, newline/tab rahne do
    out = "".join(ch if (ch == "\n" or ch == "\t" or ord(ch) >= 32)
                   else "" for ch in out)
    return out


def _truncate(s):
    if len(s) <= _MAX_TEXT:
        return s
    # Emoji/surrogate pair na toote: ceil(4096/2) chars se kata karke
    # sanitize karo, phir byte-length check karke aur katao
    cut = s[:_MAX_TEXT // 2 + 1].encode("utf-8", errors="ignore")[:_MAX_TEXT]
    try:
        return cut.decode("utf-8") + "…[kata gaya]"
    except UnicodeDecodeError:
        return cut[:-1].decode("utf-8", errors="replace") + "…[kata gaya]"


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


def alert_gate(env=None):
    env = _env(env)
    try:
        enabled = env.get("TELEGRAM_ALERTS_ENABLED", "false")
        if not isinstance(enabled, str):
            return False, "TELEGRAM_ALERTS_ENABLED galat hai — dry-run"
        if enabled.strip().lower() != "true":
            return False, "TELEGRAM_ALERTS_ENABLED=false — dry-run"
    except Exception:
        return False, "TELEGRAM_ALERTS_ENABLED galat hai — dry-run"
    token = env.get("TELEGRAM_BOT_TOKEN")
    if not _is_valid_token(token):
        return False, "TELEGRAM_BOT_TOKEN env mein nahi / galat — dry-run"
    chat_id = env.get("TELEGRAM_CHAT_ID")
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
    full = _truncate(f"[Channel Manager:{kind}] {text}")
    chat_id = env.get("TELEGRAM_CHAT_ID", "<chat-id>")
    if not isinstance(chat_id, str):
        chat_id = "<chat-id>"
    payload = {"chat_id": chat_id, "text": full}
    ok, wajah = alert_gate(env)
    token = env.get("TELEGRAM_BOT_TOKEN")
    if not ok:
        return {"dry_run": True, "wajah": wajah, "payload": payload}
    if not isinstance(token, str):
        token = ""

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
                # Retry-After header, cap 1..30s, parseable nahi to 5s
                retry = 5
                try:
                    ra = e.headers.get("Retry-After")
                    if ra is not None:
                        ra_int = int(ra.strip())
                        if 1 <= ra_int <= 30:
                            retry = ra_int
                except Exception:
                    retry = 5
                try:
                    sleep(retry)
                except Exception:
                    pass  # sleep fail bhi alert nahi rokta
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
