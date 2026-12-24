# Mercury Defect-4 gate draft — telegram_alert.py + telegram_chat_id.py (15 Dec 2026)

Status: **apply-ready draft, asal pipeline mein apply NAHI** (apply worker alag chal raha hai). Posting taale band, kuch post/deploy/push nahi hua. Madhav alert bot untouched — ye Channel Manager bot hai.

## Kya band hua
- telegram_alert: env non-Mapping/non-str values par crash band (fail-closed dry-run); token/chat-id canonical jaanch (chat-id digits, optional `-`); kind whitelist (approval/error/info, injection coerce info); text non-str/control/NUL safe, 4096 truncation; opener result `ok is True` na ho toh fake-success band; description/exception mein token **aur chat-id** redact; 429 par Retry-After (1..30s cap) ek retry, sleep exception par bhi alert crash nahi; asal urllib redirect-refuse + 64KiB response cap + JSON fail = error dict; `send_alert` kabhi raise nahi karta.
- telegram_chat_id: extract_chats malformed updates par crash band (non-list/dict, bool id, str/NaN date, non-str name), dedupe latest-date, callback message-date, deterministic sort; fetch token shape jaanch bina echo, data/result malformed = error, description/exception token-redact, redirect-refuse + 64KiB cap, 401/404/409 hints barkarar; main exit code 0/1/2 aur --json/--private-only barkarar.

## Mercury rounds + Muse jaanch (sach)
- Kul **22,184 Mercury token** (8,713 + corrected 13,471).
- Pehla draft probe **29/46 FAIL**: CRITICAL chook — token validator `isalnum()` asli bot token ke `-`/`_` ko reject kar raha tha (har asal alert dry-run ho jata); callback date galat jagah se liya tha. Corrected round ke baad Muse independent probe **46/46 PASS**.
- Repo tests draft copy par: `test_upload_telegram_broll` **12/12 OK**. `test_brain_telegram` 5/6 aur `test_backend_def.Telegram` mein fail sirf fixture ke nakli chhote token (`123:abc`, `SECRETTOKEN`, `t`) par — strict shape jaanch unhe dry-run karti hai.

## Apply notes (zaroori)
1. Test fixtures asal-shape token se badlo (digits:20+ charset `A-Za-z0-9_-`), jaanch mat ghatao.
2. `test_brain_telegram.test_enabled_sends` `urllib.request.urlopen` patch karta hai; naya code `_build_opener().open` use karta hai — fixture mein `_build_opener` patch karo, warna valid token par asal network ja sakta hai.
3. Dono file poori replacement hain; public naam/signature/CLI barkarar.

## telegram_alert.py (poori file replacement)
```python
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
import urllib.request

_MAX_TEXT = 4096          # Telegram sendMessage seema
_MAX_READ = 64 * 1024    # response read cap


def _env(env):
    # Mapping check: non-mapping -> fail-closed dry-run (koi crash nahi)
    if env is None:
        return os.environ
    if not isinstance(env, dict):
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
```

## telegram_chat_id.py (poori file replacement)
```python
"""TELEGRAM_CHAT_ID nikalne ka surakshit tool — token kabhi print nahi.

Raasta (Rishabh ke liye):
  1. Telegram mein Channel Manager bot ko /start ya "hi" bhejo.
  2. Token sirf env se do (command-line par kabhi nahi — shell history /
     process list mein dikh jata hai):
       TELEGRAM_BOT_TOKEN=<bot-token> python3 pipeline/telegram_chat_id.py
     GitHub Actions mein yahi token Secret se env mein aata hai.
  3. Jo chat id mile, use GitHub Secret TELEGRAM_CHAT_ID mein daalo.
     Chat mein / code mein value mat chipkao.

Suraksha: token sirf request URL ke andar jata hai; output, error aur
exception — kahin print nahi hota (error mein URL aa jaye toh redact).
getUpdates padhna hi hai, offset nahi bhejte — matlab updates "confirm"
nahi hote, bot ka koi message khaaya nahi jata. Webhook laga ho toh
getUpdates khaali aayega; ye tool webhook hatata NAHI (woh Rishabh ka
faisla hai), sirf bata deta hai.
"""
import argparse
import json
import math
import os
import sys
import urllib.error
import urllib.request

API = "https://api.telegram.org"
_MAX_READ = 64 * 1024

VALID_TYPES = ("private", "group", "supergroup", "channel")


def _redact(text, token):
    out = str(text)
    if token:
        out = out.replace(token, "<token-redacted>")
    return out


def _safe_str(value, limit=200):
    if isinstance(value, str):
        out = value
    else:
        try:
            out = str(value)
        except Exception:
            out = "<unprintable>"
    out = "".join(ch if (ch == "\n" or ch == "\t" or ord(ch) >= 32)
                   else "" for ch in out)
    if len(out) > limit:
        out = out[:limit] + "…"
    return out


def _canonical_chat_id(value):
    """bool reject; int canonical; str/float se safe int; nahi to None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        if s.startswith("-"):
            body = s[1:]
            sign = -1
        else:
            body = s
            sign = 1
        if not body or not body.isdigit():
            return None
        body = body.lstrip("0") or "0"
        if len(body) > 18:
            return None
        try:
            return sign * int(body)
        except Exception:
            return None
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        if not value.is_integer():
            return None
        try:
            n = int(value)
        except Exception:
            return None
        if abs(n) > 10**18:
            return None
        return n
    return None


def _valid_date(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        if not value.is_integer():
            return None
        return int(value)
    if isinstance(value, str):
        if not value.strip():
            return None
        if not value.strip("-").isdigit():
            return None
        try:
            return int(value.strip())
        except Exception:
            return None
    return None


def _extract_from_node(upd, key, chats):
    try:
        node = upd.get(key)
    except Exception:
        node = None
    if not isinstance(node, dict):
        return
    try:
        chat = node.get("chat")
    except Exception:
        chat = None
    if not isinstance(chat, dict):
        return
    chat_id = _canonical_chat_id(chat.get("id"))
    if chat_id is None:
        return
    date = _valid_date(node.get("date"))
    if date is None:
        date = 0
    username_raw = chat.get("username")
    username = _safe_str(username_raw) if username_raw is not None else ""
    title_raw = chat.get("title")
    first_raw = chat.get("first_name")
    if isinstance(title_raw, str) and title_raw.strip():
        name_raw = title_raw
    elif isinstance(first_raw, str) and first_raw.strip():
        name_raw = first_raw
    elif username:
        name_raw = username
    else:
        name_raw = ""
    name = _safe_str(name_raw)
    type_raw = chat.get("type")
    chat_type = _safe_str(type_raw) if type_raw is not None else "?"
    prev = chats.get(chat_id)
    if prev is None or date >= prev["last_date"]:
        chats[chat_id] = {
            "chat_id": chat_id,
            "type": chat_type,
            "name": name,
            "username": username,
            "last_date": date,
        }


def extract_chats(updates):
    """getUpdates ke result[] se chat list — har chat ek baar, sabse
    taaza message pehle. Pure function, network nahi (test aasan).
    Kabhi nahi girti: malformed updates skip, valid keep, dedupe
    latest date wins, callback_query preserve if pehle se nahi."""
    chat_dict = {}
    if not isinstance(updates, list):
        return []
    for upd in updates:
        if not isinstance(upd, dict):
            continue
        for key in ("message", "edited_message", "channel_post",
                    "edited_channel_post", "my_chat_member", "chat_member"):
            _extract_from_node(upd, key, chat_dict)
        # callback_query — treat as message node (date from message first, then cb date)
        try:
            cb = upd.get("callback_query")
        except Exception:
            cb = None
        if isinstance(cb, dict):
            try:
                msg = cb.get("message")
            except Exception:
                msg = None
            if isinstance(msg, dict):
                # Ensure date fallback: use message date first, then cb date, else 0
                if msg.get("date") is None and cb.get("date") is not None:
                    msg = dict(msg)  # shallow copy to avoid mutation
                    msg["date"] = cb["date"]
                _extract_from_node({"message": msg}, "message", chat_dict)
    # sort: last_date desc, phir chat_id asc (determinism)
    chat_list = list(chat_dict.values())
    chat_list.sort(key=lambda c: (-c["last_date"], c["chat_id"]))
    return chat_list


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


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(
            req.full_url, code, f"redirect not allowed: {newurl}", headers, fp)


def _build_opener():
    return urllib.request.build_opener(_NoRedirectHandler())


def fetch_chats(token, opener=None):
    """(chats, error) — error mein token kabhi nahi."""
    if not _is_valid_token(token):
        return None, (
            "TELEGRAM_BOT_TOKEN env mein nahi / galat hai. Token command "
            "par mat likho; env se do:\n"
            "  TELEGRAM_BOT_TOKEN=<bot-token> "
            "python3 pipeline/telegram_chat_id.py")
    token = token.strip()
    url = f"{API}/bot{token}/getUpdates?limit=100"
    try:
        if opener is not None:
            data = opener(url)
        else:
            with _build_opener().open(url, timeout=30) as r:
                raw = r.read(_MAX_READ + 1)
                if len(raw) > _MAX_READ:
                    raise ValueError("response too large")
                data = json.loads(raw)
    except urllib.error.HTTPError as e:
        code = e.code
        if code in (401, 404):
            hint = "token galat lagta hai (BotFather se dobara jaancho)"
        elif code == 409:
            hint = "webhook laga ho toh getUpdates band rehta hai"
        else:
            hint = "Telegram ne mana kiya"
        return None, f"Telegram HTTP {code} — {hint}. Token print nahi kiya gaya."
    except Exception as e:
        return None, f"network fail: {_redact(e, token)}"
    if not isinstance(data, dict):
        return None, "Telegram jawab dict nahi hai."
    if data.get("ok") is not True:
        desc = _redact(data.get("description", "?"), token)
        if len(desc) > 200:
            desc = desc[:200] + "…"
        return None, f"Telegram jawab ok nahi: {desc}"
    result = data.get("result")
    if not isinstance(result, list):
        return None, "Telegram result list nahi hai."
    return extract_chats(result), None


def main(argv=None, opener=None, env=None):
    if env is None:
        env = os.environ
    if not isinstance(env, dict):
        env = {}
    ap = argparse.ArgumentParser(
        description="Bot ko message bhej chuke chats ki id nikalo "
                    "(token env TELEGRAM_BOT_TOKEN se, print kabhi nahi)")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--private-only", action="store_true",
                    help="sirf private chat (Rishabh ki apni) dikhao")
    args = ap.parse_args(argv)
    chats, error = fetch_chats(env.get("TELEGRAM_BOT_TOKEN"), opener=opener)
    if error:
        print(error, file=sys.stderr)
        return 2
    if args.private_only:
        chats = [c for c in chats if c.get("type") == "private"]
    if not chats:
        print("Koi chat nahi mili. Pehle Telegram mein bot ko /start ya "
              "'hi' bhejo, phir ye dobara chalao.\n"
              "(Webhook laga ho toh bhi khaali aata hai — ye tool webhook "
              "nahi hatata.)", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({"chats": chats}, ensure_ascii=False, indent=2))
    else:
        for c in chats:
            name = c.get("name", "")
            username = c.get("username", "")
            who = name + (f" (@{username})" if username else "")
            print(f"TELEGRAM_CHAT_ID={c['chat_id']}  "
                  f"[{c.get('type', '?')}] {who}")
        print("\nUpar wali id GitHub Secret TELEGRAM_CHAT_ID mein daalo. "
              "Token kahin print nahi hua.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```
