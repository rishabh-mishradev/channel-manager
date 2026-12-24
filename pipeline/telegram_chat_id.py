"""TELEGRAM_CHAT_ID nikalne ka surakshit tool — token kabhi print nahi.

C46: OPERATOR CLI — caller-0 jaan-boojh kar (docs/OPERATOR-TOOLS.md).
Pipeline ise import nahi karta; Rishabh haath se chalata hai.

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

Semantic hardening (15-Dec-2026, corrected):
  - chat_id 0 / abs > 10**18 reject (str/float cap ke barabar).
  - Name/username/type mein control chars (newline, bidi, etc.) kabhi
    output mein nahi — space se replace ya hata diya jata hai.
  - Username Telegram rules ke hisaab se clean (ASCII alnum + '_',
    digit se start nahi, length 5-32). Invalid username -> "" (chat
    phir bhi dikhta hai). Note: "ab" jaise chhote (<5 chars) bhi "" ho
    jate hain.
  - Type sirf VALID_TYPES mein se; ajnabee type -> "?".
    --private-only sirf exact "private" rakhta hai.
  - Date sane range [0, 2e9] — bahar ka date 0 (purana) fallback.
  - Token sirf ASCII: left = ASCII digits (5-15), right = [A-Za-z0-9_-].
  - Name/title/username output mein "TELEGRAM_CHAT_ID=" pattern kabhi
    nahi — case-insensitive neutralize ("=" ko space se replace karte
    hain, case preserve, e.g. "TELEGRAM_CHAT_ID=999" ->
    "TELEGRAM_CHAT_ID 999").
"""
from collections.abc import Mapping
import argparse
import json
import math
import os
import re
import sys
import urllib.error
import urllib.request

API = "https://api.telegram.org"
_MAX_READ = 64 * 1024

VALID_TYPES = ("private", "group", "supergroup", "channel")

# Chat ID ka absolute upper bound (Telegram real IDs isse bahut chhote hain).
_MAX_CHAT_ID_ABS = 10**18

# Date range: 1970-01-01 se 2033-05-18 tak (Unix 0 se 2e9).
_MIN_DATE = 0
_MAX_DATE = 2_000_000_000

# Control chars jo output mein kabhi nahi aane chahiye.
# ord < 32 (incl newline/CR/tab), DEL (127), aur bidi/format chars.
_CONTROL_CHARS = (set(range(32)) | set(range(127, 160))
                  | {0x200B, 0x200E, 0x200F, 0x202A, 0x202B, 0x202C,
                     0x202D, 0x202E, 0x2060, 0x2066, 0x2067, 0x2068,
                     0x2069, 0xFEFF})

# "TELEGRAM_CHAT_ID=" pattern — output mein kabhi nahi aana chahiye.
# Case-insensitive neutralize: "=" ko space se replace karte hain.
_SECRET_PATTERN = re.compile(r'(?i)TELEGRAM_CHAT_ID=')


def _redact(text, token):
    out = str(text)
    if token:
        out = out.replace(token, "<token-redacted>")
    return out


def _neutralize_secret(text):
    """'TELEGRAM_CHAT_ID=' pattern ko be-asar karo (case-insensitive).
    '=' ko space se replace karte hain, case preserve karte hue."""
    return _SECRET_PATTERN.sub(lambda m: m.group(0)[:-1] + ' ', text)


def _clean_text(value, limit=200, replace_with_space=True):
    """Control chars hatao/space karo. String nahi toh str() try karo."""
    if isinstance(value, str):
        out = value
    else:
        try:
            out = str(value)
        except Exception:
            out = "<unprintable>"
    chars = []
    for ch in out:
        o = ord(ch)
        if o in _CONTROL_CHARS:
            if replace_with_space:
                chars.append(" ")
            # else: skip entirely
        else:
            chars.append(ch)
    out = "".join(chars)
    # TELEGRAM_CHAT_ID= pattern ko be-asar karo (case-insensitive)
    out = _neutralize_secret(out)
    # Multiple spaces collapse nahi karte (determinism ke liye simple).
    if len(out) > limit:
        out = out[:limit] + "…"
    return out


def _clean_username(value):
    """Telegram username rules: [A-Za-z][A-Za-z0-9_]*, length 5-32.
    Invalid -> "" (chat phir bhi dikhta hai). Note: "ab" jaise
    chhote (<5 chars) bhi "" ho jate hain."""
    if not isinstance(value, str):
        return ""
    s = value.strip()
    if not s:
        return ""
    if len(s) < 5 or len(s) > 32:
        return ""
    if not (s[0].isascii() and s[0].isalpha()):
        return ""
    for ch in s:
        if not (ch.isascii() and (ch.isalnum() or ch == "_")):
            return ""
    return s


def _canonical_chat_id(value):
    """bool reject; int/str/float se safe int (abs <= 10**18, != 0).
    Nahi to None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        n = value
        if n == 0 or abs(n) > _MAX_CHAT_ID_ABS:
            return None
        return n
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
        if not body or not body.isascii() or not body.isdigit():
            return None
        body = body.lstrip("0") or "0"
        if len(body) > 19:  # 10**18 khud 19 ank ka hai
            return None
        try:
            n = sign * int(body)
        except Exception:
            return None
        if n == 0 or abs(n) > _MAX_CHAT_ID_ABS:
            return None
        return n
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        if not value.is_integer():
            return None
        try:
            n = int(value)
        except Exception:
            return None
        if n == 0 or abs(n) > _MAX_CHAT_ID_ABS:
            return None
        return n
    return None


def _valid_date(value):
    """Int/float/str se sane date. Bahar ya invalid -> None (caller 0 use
    karega). bool reject."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        n = value
    elif isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        if not value.is_integer():
            return None
        n = int(value)
    elif isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        body = s[1:] if s.startswith("-") else s
        if not body or len(body) > 10 or not body.isascii() \
                or not body.isdigit():
            return None
        try:
            n = int(s)
        except Exception:
            return None
    else:
        return None
    if n < _MIN_DATE or n > _MAX_DATE:
        return None
    return n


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
    username = _clean_username(chat.get("username"))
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
    name = _clean_text(name_raw)
    type_raw = chat.get("type")
    if isinstance(type_raw, str) and type_raw in VALID_TYPES:
        chat_type = type_raw
    else:
        chat_type = "?"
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
    """Token sirf ASCII: left = ASCII digits (5-15), right = [A-Za-z0-9_-]
    (20-80). Unicode digit/alnum reject."""
    if not isinstance(token, str):
        return False
    token = token.strip()
    if not token:
        return False
    if ":" not in token:
        return False
    left, right = token.split(":", 1)
    # left must be ASCII digits, length 5..15
    if not left or not left.isascii() or not left.isdigit():
        return False
    if not (5 <= len(left) <= 15):
        return False
    # right allowed chars [A-Za-z0-9_-], length 20..80
    if not right or not (20 <= len(right) <= 80):
        return False
    for ch in right:
        if not (ch.isascii() and (ch.isalnum() or ch in '_-')):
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
        return None, f"network fail: {_clean_text(_redact(e, token))}"
    if not isinstance(data, dict):
        return None, "Telegram jawab dict nahi hai."
    if data.get("ok") is not True:
        desc = _clean_text(_redact(data.get("description", "?"), token))
        return None, f"Telegram jawab ok nahi: {desc}"
    result = data.get("result")
    if not isinstance(result, list):
        return None, "Telegram result list nahi hai."
    return extract_chats(result), None


def main(argv=None, opener=None, env=None):
    if env is None:
        env = os.environ
    if not isinstance(env, Mapping):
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
