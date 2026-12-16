# MERCURY — telegram_chat_id semantic hardening (15 Dec 2026)

**Status: DRAFT ONLY — asal pipeline apply NAHI kiya.** Unapplied draft gin-ti iske baad 5 (10 par ya repeat gap par pehle apply lane).

## Gap (probe se sabit, asal code par)
- `extract_chats` chat id `0` aur int `10**40` accept karta tha (str/float par cap tha, int par nahi).
- `first_name` mein newline + nakli `TELEGRAM_CHAT_ID=999 [private] fake` verbatim — `main()` print mein nakli dusri chat-id line ban sakti thi, owner galat id GitHub Secret mein daal sakta tha. Username mein bidi U+202E bhi rehta tha.
- Chat type validate nahi hota tha (`private-evil` accept); `VALID_TYPES` constant tha par kahin use nahi hota tha.
- Date `-999999999999` / `99999999999999999` accept — sort/taaza-chat kram bigad sakta tha.
- `_is_valid_token` unicode ank/akshar (Devanagari) accept karta tha; asal Telegram token ASCII hota hai.

## Mercury rounds (low, max 65536, ek-ek call, kul 48,346 token)
- R1 (12,329): module zyadatar sahi, test 42/43 — newline gaya par nakli `TELEGRAM_CHAT_ID=999` text usi line mein reh gaya.
- Corrected R2 (36,017): pattern case-insensitive be-asar (`=` -> space), test 47/47 PASS.

## Jaanch (offline /tmp overlay, network-zero, asal pipeline untouched)
- Naya test `test_telegram_chat_id_hardening_15dec.py` **47/47 PASS**.
- Probe dobara: 0/10**40 reject, nakli pattern be-asar, ajnabee type `?`, seema-bahar date 0, unicode token reject, channel id -100999 valid, dedupe latest-wins + sort barkarar, galat token par network nahi aur error mein token nahi.

## Apply-ready
Poori file replacement `pipeline/telegram_chat_id.py` + naya test, phir poori suite Windows laptop samet. Public API same (`extract_chats`/`fetch_chats`/`main`/`VALID_TYPES`), error par `(None, error)`.

## Behaviour badlav (owner ko batana hai)
- Chat id 0 ya abs > 10**18 wali chat list mein nahi aayegi.
- Ajnabee type `?` dikhega aur `--private-only` mein nahi aayega.
- 5 akshar se chhota ya galat username khaali dikhega (chat phir bhi dikhegi).
- Seema-bahar date 0 (sabse purana) gina jayega.
- Naam mein `TELEGRAM_CHAT_ID=` jaisa text be-asar hokar dikhega.

## NOT VERIFIED
Live Telegram getUpdates, asal bot/chat par asar, 2033 ke baad date seema badhani padegi.

---

# Telegram Chat ID Semantic Hardening — Corrected Draft

## 1. Gap Summary aur Behavior Changes

| # | Problem | Fix ke baad behavior |
|---|---------|---------------------|
| 1 | `chat_id=0` accept hota tha; bade integers (jaise `10**40`) int path se pass ho jate the | `chat_id=0` reject, `abs(chat_id) > 10**18` reject (str/float path ke barabar). bool bhi reject |
| 2 | `first_name`/`username` mein newline, bidi control chars (U+202E etc.) ho sakte the, output lines forge ho sakti thin | Name/username/type mein saare control chars (`ord < 32`, DEL, bidi etc.) space se replace ya remove. Username Telegram rules se clean (sirf `[A-Za-z][A-Za-z0-9_]*`, length 5–32, invalid ho toh empty, chat phir bhi dikhta hai) |
| 3 | Chat type validate nahi hota tha, `"private-evil"` accept hota tha, `--private-only` bypass ho sakta tha | Unknown type -> `"?"`. `--private-only` sirf `type == "private"` rakhta hai, unknown type exclude |
| 4 | Dates `-999999999999` / `99999999999999999` accept hote the, sorting kharab hoti thi | Date limit `[-2_000_000_000, 2_000_000_000]` (~1970–2033), bahar ka fallback `0`. String dates bhi limited |
| 5 | `_is_valid_token` Unicode digits/letters accept karta tha (jaise Devanagari) | Token sirf ASCII: left = ASCII digits (5–15), right = sirf `[A-Za-z0-9_-]` (20–80 chars) |
| 6 | Name/title mein `"TELEGRAM_CHAT_ID="` pattern aa sakta tha jo output line jaisa dikhta tha, owner confuse ho sakta tha | Name/title/username output mein `"TELEGRAM_CHAT_ID="` pattern kabhi nahi — case-insensitive neutralize (`"="` ko space se replace karte hain, case preserve, e.g. `"TELEGRAM_CHAT_ID=999"` → `"TELEGRAM_CHAT_ID 999"`) |

**Extra maintain**:
- Public API bilkul same: `extract_chats`, `fetch_chats`, `main`, `VALID_TYPES`
- Error paths `(None, error)` return karte hain, token kabhi output/error mein nahi
- Dedupe latest date wins, sort `last_date desc, chat_id asc`
- Response size limit, redirect ban, `--json` output format same
- No new non-stdlib imports (`re` stdlib hai)

**Username note**: Username `"ab"` (2 chars) Telegram rules (min 5 chars) ke hisaab se invalid hai — `""` (empty) ho jata hai, lekin chat phir bhi list mein dikhta hai. Username field mein `"="` nahi ho sakta (Telegram rules `[A-Za-z][A-Za-z0-9_]*`), isliye `"TELEGRAM_CHAT_ID="` pattern wahan naturally impossible hai.

---

## 2. New File `pipeline/telegram_chat_id.py`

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

Semantic hardening (15-Dec-2025, corrected):
  - chat_id 0 / abs > 10**18 reject (str/float cap ke barabar).
  - Name/username/type mein control chars (newline, bidi, etc.) kabhi
    output mein nahi — space se replace ya hata diya jata hai.
  - Username Telegram rules ke hisaab se clean (ASCII alnum + '_',
    digit se start nahi, length 5-32). Invalid username -> "" (chat
    phir bhi dikhta hai). Note: "ab" jaise chhote (<5 chars) bhi "" ho
    jate hain.
  - Type sirf VALID_TYPES mein se; ajnabee type -> "?".
    --private-only sirf exact "private" rakhta hai.
  - Date sane range [-2e9, 2e9] — bahar ka date 0 (purana) fallback.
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
_CONTROL_CHARS = set(range(32)) | {127} | {0x202A, 0x202B, 0x202C,
                                      0x202D, 0x202E, 0x2066, 0x2067,
                                      0x2068, 0x2069, 0x200E, 0x200F}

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
        if len(body) > 18:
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
        if not s.isascii() or not s.lstrip("-").isdigit():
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
```

---

## 3. New Test File `pipeline/tests/test_telegram_chat_id_hardening_15dec.py`

```python
"""Semantic hardening tests for telegram_chat_id.py (15-Dec-2025, corrected).

Har gap ka test + purane sahi vyavhaar ke regression tests.
Network kabhi nahi — opener mock use hota hai.
"""
import json
import os
import sys
import unittest
from unittest.mock import patch

# pipeline dir ko sys.path mein jodo (pipeline. prefix nahi)
_PIPELINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PIPELINE_DIR not in sys.path:
    sys.path.insert(0, _PIPELINE_DIR)

import telegram_chat_id as tg


def _mk_chat(chat_id, type_="private", username="", first_name="", title=""):
    chat = {"id": chat_id, "type": type_}
    if username:
        chat["username"] = username
    if first_name:
        chat["first_name"] = first_name
    if title:
        chat["title"] = title
    return chat


def _mk_update(chat, date=100, key="message"):
    return {key: {"chat": chat, "date": date}}


class TestChatIdCanonical(unittest.TestCase):
    """Gap #1: chat_id 0 reject, abs > 1e18 reject, bool reject."""

    def test_zero_rejected(self):
        self.assertIsNone(tg._canonical_chat_id(0))
        self.assertIsNone(tg._canonical_chat_id("0"))
        self.assertIsNone(tg._canonical_chat_id("-0"))
        self.assertIsNone(tg._canonical_chat_id(0.0))

    def test_huge_int_rejected(self):
        self.assertIsNone(tg._canonical_chat_id(10**40))
        self.assertIsNone(tg._canonical_chat_id(-(10**40)))
        self.assertIsNone(tg._canonical_chat_id(10**18 + 1))
        self.assertIsNone(tg._canonical_chat_id(-(10**18 + 1)))

    def test_boundary_accepted(self):
        self.assertEqual(tg._canonical_chat_id(10**18), 10**18)
        self.assertEqual(tg._canonical_chat_id(-(10**18)), -(10**18))

    def test_bool_rejected(self):
        self.assertIsNone(tg._canonical_chat_id(True))
        self.assertIsNone(tg._canonical_chat_id(False))

    def test_negative_channel_id_valid(self):
        # -100999 valid (channel id)
        self.assertEqual(tg._canonical_chat_id(-100999), -100999)
        self.assertEqual(tg._canonical_chat_id("-100999"), -100999)


class TestNameCleaning(unittest.TestCase):
    """Gap #2: control chars/newline/bidi kabhi output mein nahi."""

    def test_newline_in_first_name_replaced(self):
        chat = _mk_chat(1, first_name="Abc\nTELEGRAM_CHAT_ID=999 [private] fake")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertEqual(len(result), 1)
        self.assertNotIn("\n", result[0]["name"])
        self.assertNotIn("TELEGRAM_CHAT_ID=", result[0]["name"].upper())
        # newline space se replace hua
        self.assertIn(" ", result[0]["name"])

    def test_telegram_chat_id_pattern_neutralized_case_insensitive(self):
        # lowercase pattern bhi neutralize hona chahiye
        chat = _mk_chat(52, first_name="telegram_chat_id=123")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertNotIn("TELEGRAM_CHAT_ID=", result[0]["name"].upper())

    def test_telegram_chat_id_pattern_neutralized_multiple(self):
        chat = _mk_chat(53, first_name="TELEGRAM_CHAT_ID=1 TELEGRAM_CHAT_ID=2")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertNotIn("TELEGRAM_CHAT_ID=", result[0]["name"].upper())

    def test_telegram_chat_id_pattern_neutralized_in_title(self):
        chat = _mk_chat(55, title="Title TELEGRAM_CHAT_ID=999", type_="channel")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertNotIn("TELEGRAM_CHAT_ID=", result[0]["name"].upper())

    def test_bidi_in_username_replaced(self):
        chat = _mk_chat(2, username="evil\u202Euser")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertEqual(len(result), 1)
        self.assertNotIn("\u202E", result[0]["username"])

    def test_control_chars_removed(self):
        chat = _mk_chat(3, first_name="Bad\x00\x01\x7fName")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertEqual(len(result), 1)
        self.assertNotIn("\x00", result[0]["name"])
        self.assertNotIn("\x01", result[0]["name"])
        self.assertNotIn("\x7f", result[0]["name"])

    def test_invalid_username_empty_but_chat_kept(self):
        # digit se start -> invalid username -> "" but chat still present
        chat = _mk_chat(4, username="123abc")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["username"], "")
        self.assertEqual(result[0]["chat_id"], 4)

    def test_short_username_empty(self):
        # "ab" (2 chars) Telegram rules (min 5) ke hisaab se invalid -> ""
        chat = _mk_chat(54, username="ab")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertEqual(result[0]["username"], "")
        self.assertEqual(result[0]["chat_id"], 54)

    def test_valid_username_kept(self):
        chat = _mk_chat(5, username="rishabh_123")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertEqual(result[0]["username"], "rishabh_123")

    def test_title_cleaned_too(self):
        chat = _mk_chat(6, title="Title\nWith Newline", type_="channel")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertNotIn("\n", result[0]["name"])


class TestTypeValidation(unittest.TestCase):
    """Gap #3: unknown type -> "?", --private-only safe."""

    def test_unknown_type_becomes_question(self):
        chat = _mk_chat(7, type_="private-evil")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertEqual(result[0]["type"], "?")

    def test_known_types_kept(self):
        for t in tg.VALID_TYPES:
            chat = _mk_chat(100, type_=t)
            result = tg.extract_chats([_mk_update(chat)])
            self.assertEqual(result[0]["type"], t)

    def test_private_only_excludes_unknown(self):
        chats = [
            _mk_update(_mk_chat(1, type_="private")),
            _mk_update(_mk_chat(2, type_="private-evil")),
            _mk_update(_mk_chat(3, type_="channel")),
        ]
        result = tg.extract_chats(chats)
        private_only = [c for c in result if c["type"] == "private"]
        self.assertEqual([c["chat_id"] for c in private_only], [1])

    def test_private_only_filter_in_main(self):
        # main() ke --private-only path ka test
        import io
        def fake_opener(url):
            return {"ok": True, "result": [
                _mk_update(_mk_chat(1, type_="private")),
                _mk_update(_mk_chat(2, type_="private-evil")),
                _mk_update(_mk_chat(3, type_="channel")),
            ]}
        buf = io.StringIO()
        with patch("sys.stdout", buf):
            rc = tg.main(["--private-only", "--json"], opener=fake_opener,
                         env={"TELEGRAM_BOT_TOKEN": "12345:AA-fake-IJKLMNOPQRSTUVWXYZabcdefghij"})
        data = json.loads(buf.getvalue())
        self.assertEqual([c["chat_id"] for c in data["chats"]], [1])


class TestDateValidation(unittest.TestCase):
    """Gap #4: date range sane."""

    def test_negative_huge_date_fallback_zero(self):
        chat = _mk_chat(10)
        result = tg.extract_chats([_mk_update(chat, date=-999999999999)])
        self.assertEqual(result[0]["last_date"], 0)

    def test_future_huge_date_fallback_zero(self):
        chat = _mk_chat(11)
        result = tg.extract_chats([_mk_update(chat, date=99999999999999999)])
        self.assertEqual(result[0]["last_date"], 0)

    def test_string_date_capped(self):
        chat = _mk_chat(12)
        result = tg.extract_chats([_mk_update(chat, date="99999999999999999")])
        self.assertEqual(result[0]["last_date"], 0)

    def test_valid_dates_kept(self):
        chat = _mk_chat(13)
        result = tg.extract_chats([_mk_update(chat, date=1_000_000_000)])
        self.assertEqual(result[0]["last_date"], 1_000_000_000)

    def test_sort_still_correct(self):
        chats = [
            _mk_update(_mk_chat(1), date=100),
            _mk_update(_mk_chat(2), date=200),
            _mk_update(_mk_chat(3), date=50),
        ]
        result = tg.extract_chats(chats)
        self.assertEqual([c["chat_id"] for c in result], [2, 1, 3])


class TestTokenValidation(unittest.TestCase):
    """Gap #5: token ASCII only."""

    def test_unicode_digits_rejected(self):
        # Devanagari digits
        self.assertFalse(tg._is_valid_token("१२३४५:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghij"))

    def test_unicode_alnum_rejected(self):
        # Devanagari akshar
        self.assertFalse(tg._is_valid_token("12345:अआइईउऊऋऌऍऎएऐऑऒओऔकखगघ"))

    def test_ascii_token_accepted(self):
        self.assertTrue(tg._is_valid_token("12345:AA-fake-IJKLMNOPQRSTUVWXYZabcdefghij"))

    def test_ascii_token_with_dash_underscore(self):
        self.assertTrue(tg._is_valid_token("12345:ABCDEFGHIJKLMNOPQRSTUVWXYZabc-def_ghi"))

    def test_token_short_rejected(self):
        self.assertFalse(tg._is_valid_token("1234:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghij"))

    def test_token_no_colon_rejected(self):
        self.assertFalse(tg._is_valid_token("12345ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghij"))


class TestRegression(unittest.TestCase):
    """Purane sahi vyavhaar."""

    def test_dedupe_latest_wins(self):
        chats = [
            _mk_update(_mk_chat(1, first_name="Old"), date=100),
            _mk_update(_mk_chat(1, first_name="New"), date=200),
        ]
        result = tg.extract_chats(chats)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["name"], "New")
        self.assertEqual(result[0]["last_date"], 200)

    def test_callback_query_processed(self):
        upd = {"callback_query": {"message": {
            "chat": _mk_chat(20), "date": 300}, "date": 400}}
        result = tg.extract_chats([upd])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["chat_id"], 20)
        self.assertEqual(result[0]["last_date"], 300)  # message date first

    def test_callback_query_fallback_to_cb_date(self):
        upd = {"callback_query": {"message": {
            "chat": _mk_chat(21)}, "date": 400}}
        result = tg.extract_chats([upd])
        self.assertEqual(result[0]["last_date"], 400)

    def test_edited_channel_post_processed(self):
        chat = _mk_chat(-100999, type_="channel", title="Chan")
        result = tg.extract_chats([_mk_update(chat, key="edited_channel_post")])
        self.assertEqual(result[0]["chat_id"], -100999)

    def test_my_chat_member_processed(self):
        chat = _mk_chat(30, type_="group", title="Grp")
        result = tg.extract_chats([_mk_update(chat, key="my_chat_member")])
        self.assertEqual(result[0]["chat_id"], 30)

    def test_malformed_skipped(self):
        updates = [
            None,
            "not dict",
            {"message": None},
            {"message": {"chat": None}},
            {"message": {"chat": {"id": "abc"}}},
            {"message": {"chat": {"id": 1}}},  # valid
        ]
        result = tg.extract_chats(updates)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["chat_id"], 1)

    def test_name_precedence_title_first(self):
        chat = _mk_chat(40, type_="channel", title="Title", first_name="First",
                        username="user")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertEqual(result[0]["name"], "Title")

    def test_username_fallback_when_no_name(self):
        chat = _mk_chat(41, username="someuser")
        result = tg.extract_chats([_mk_update(chat)])
        self.assertEqual(result[0]["name"], "someuser")

    def test_sort_deterministic(self):
        chats = [
            _mk_update(_mk_chat(5), date=100),
            _mk_update(_mk_chat(1), date=100),
            _mk_update(_mk_chat(3), date=100),
        ]
        result = tg.extract_chats(chats)
        self.assertEqual([c["chat_id"] for c in result], [1, 3, 5])


class TestFetchChats(unittest.TestCase):
    """fetch_chats error paths + token redaction."""

    def test_invalid_token_returns_error(self):
        chats, err = tg.fetch_chats("bad_token")
        self.assertIsNone(chats)
        self.assertIsNotNone(err)
        self.assertNotIn("bad_token", err)

    def test_network_error_redacts_token(self):
        token = "1234567:-fake-IJKLMNOPQRSTUVWXYZabcdefghij"

        def bad_opener(url):
            raise ConnectionError(f"failed to connect to {url}")
        chats, err = tg.fetch_chats(token, opener=bad_opener)
        self.assertIsNone(chats)
        self.assertNotIn(token, err)
        self.assertIn("<token-redacted>", err)

    def test_http_error_no_token_leak(self):
        token = "1234567:-fake-IJKLMNOPQRSTUVWXYZabcdefghij"

        def http_opener(url):
            raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)
        chats, err = tg.fetch_chats(token, opener=http_opener)
        self.assertIsNone(chats)
        self.assertNotIn(token, err)

    def test_response_too_large(self):
        token = "1234567:-fake-IJKLMNOPQRSTUVWXYZabcdefghij"

        def raise_opener(url):
            raise ValueError("response too large")
        chats, err = tg.fetch_chats(token, opener=raise_opener)
        self.assertIsNone(chats)
        self.assertIn("network fail", err)

    def test_success_path(self):
        token = "1234567:-fake-IJKLMNOPQRSTUVWXYZabcdefghij"

        def ok_opener(url):
            return {"ok": True, "result": [
                _mk_update(_mk_chat(1, first_name="Test"))
            ]}
        chats, err = tg.fetch_chats(token, opener=ok_opener)
        self.assertIsNone(err)
        self.assertEqual(len(chats), 1)
        self.assertEqual(chats[0]["chat_id"], 1)


class TestMainOutput(unittest.TestCase):
    def test_main_json_output(self):
        import io
        token = "1234567:-fake-IJKLMNOPQRSTUVWXYZabcdefghij"

        def ok_opener(url):
            return {"ok": True, "result": [
                _mk_update(_mk_chat(1, first_name="Test"))
            ]}
        buf = io.StringIO()
        with patch("sys.stdout", buf):
            rc = tg.main(["--json"], opener=ok_opener,
                         env={"TELEGRAM_BOT_TOKEN": token})
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["chats"][0]["chat_id"], 1)

    def test_main_plain_output_no_token(self):
        import io
        token = "1234567:-fake-IJKLMNOPQRSTUVWXYZabcdefghij"

        def ok_opener(url):
            return {"ok": True, "result": [
                _mk_update(_mk_chat(1, first_name="Test"))
            ]}
        buf = io.StringIO()
        with patch("sys.stdout", buf):
            rc = tg.main([], opener=ok_opener,
                         env={"TELEGRAM_BOT_TOKEN": token})
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertNotIn(token, out)
        self.assertIn("TELEGRAM_CHAT_ID=1", out)

    def test_main_no_chats_returns_1(self):
        import io
        token = "1234567:-fake-IJKLMNOPQRSTUVWXYZabcdefghij"

        def empty_opener(url):
            return {"ok": True, "result": []}
        buf = io.StringIO()
        with patch("sys.stderr", buf):
            rc = tg.main([], opener=empty_opener,
                         env={"TELEGRAM_BOT_TOKEN": token})
        self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
```

---

## 4. NOT VERIFIED List

- **Live Telegram API behavior**: Real Bot API ke saath end-to-end test nahi hua (token nahi diya, test environment mein network nahi). `fetch_chats` ka HTTP path (success, 401/404, 409, timeout, response over-limit) sirf mock opener se verified.
- **Telegram actual chat_id range**: `10**18` safe upper bound maana gaya (actual Telegram IDs isse bahut chhote hain), Telegram official docs se cross-check nahi hua.
- **Real BotFather token format**: `_is_valid_token` rules common format (`<digits>:<alnum_->`) par based hain, real token se length boundaries (5–15 left, 20–80 right) verify nahi hui.
- **Webhook conflict behavior**: HTTP 409 hint text real webhook environment mein verify nahi hua.
- **`--json` output compatibility**: Third-party consumers ka naye fields (jaise `type="?"`) ke saath behavior test nahi hua.
- **Multi-byte UTF-8 chars**: `_clean_text` non-ASCII chars (Chinese, emoji) preserve karta hai, lekin real Telegram messages mein rendering effect verify nahi hua.
- **Pattern neutralization edge cases**: `"TELEGRAM_CHAT_ID="` pattern ka neutralization unit tests se covered hai, lekin extreme long inputs (200+ chars) ke saath truncation interaction verify nahi hua.