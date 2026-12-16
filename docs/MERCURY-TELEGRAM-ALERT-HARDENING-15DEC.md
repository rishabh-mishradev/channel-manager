# MERCURY — telegram_alert semantic hardening (15 Dec 2026)

Draft only — asal pipeline apply **nahi** kiya. Unapplied draft gin-ti: ye 9va hai (8 pehle + ye); 10 par ya repeat gap par pehle apply lane chalegi.

## Gap (probe se sabit, untouched, repeat nahi)
`pipeline/telegram_alert.py`:
- `_is_valid_token` unicode digit/akshar wala token accept (Arabic-Indic digits, `é` wala secret hissa); `_is_valid_chat_id` `'0'`, `'-0'`, unicode digit accept.
- Token/chat_id ke aage-peeche space par gate pass, par URL mein space wala token aur payload mein space wala chat_id jata tha — asal call fail.
- Outgoing text mein token/chat_id verbatim bhej diya jata tha; bidi control (U+202E) barkarar — spoofing.
- Dry-run payload mein asal chat_id wapas (log leak).
- `_truncate` 5000 char ko ~2061 par kaat deta tha, Telegram seema 4096 hai — jaankari bekaar khoti thi.
- JSON `ok=False error_code=429` par retry nahi (sirf HTTPError 429 par tha).
- env Mapping jiska `.get` exception de — `send_alert` crash, jabki vaada hai kabhi nahi uthta.
- Lone surrogate text dry-run payload mein rehta tha, json encode crash karta.

## Mercury rounds (low, max 65536, ek-ek call, kul 61,247 token)
- R1 (42,402): module sahi; 41 test mein 7 fail — 6 test-ummeed galat (`result.get("ok")` banam asal `result["result"]["ok"]`), Muse test-splice se theek; 1 asal chook retry_after cap.
- Corrected R2 (18,845): retry_after 30 par clamp (999 -> 30, galat -> 5), HTTP Retry-After par bhi wahi niyam; test ummeed sahi.

## Jaanch (offline /tmp overlay, network-zero, asal pipeline untouched)
- Naya test **41/41 PASS**.
- Probe dobara sahi: unicode token/chat reject, `'1'` valid, canonical strip URL/payload, text se token/chat redact + bidi saaf, dry payload `<chat-id-redacted>`, truncate theek 4096 (emoji samet), bad env dry-run crash nahi, surrogate saaf, HTTP 429 clamp sleep 30 + ek retry, kind galat -> info, ok=1 error + token redact.

## Apply-ready
Poori file replacement + naya test `pipeline/tests/test_telegram_alert_hardening_15dec.py`, phir poori suite laptop samet. Dhyaan: dry-run payload chat_id ab redacted hai — koi caller/test asal chat_id dry payload se padhta ho toh apply lane mein jaanchna hai (nightly summary sirf dry_run/error leta hai).

## Behaviour badlav owner ko batana hai
- Unicode/0 chat-id aur unicode token ab dry-run (galat maana jayega).
- Space wala token/chat_id canonical hokar chalega.
- Text mein token/chat_id dikhe toh redact hokar jayega; bidi/zero-width saaf.
- Lamba alert ab 4096 tak jayega (pehle ~2061 par kat-ta tha).
- 429 par retry_after 30s tak clamp, ek retry JSON jawab par bhi.
Live Telegram **NOT VERIFIED**. Kuch post/deploy/push/network/secrets/migration nahi, posting taale band.

## Poori nayi file — pipeline/telegram_alert.py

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
    0x200C,  # ZERO WIDTH NON-JOINER
    0x200D,  # ZERO WIDTH JOINER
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
        pass
    return retry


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

```

## Naya test — pipeline/tests/test_telegram_alert_hardening_15dec.py

```python
"""Hardening tests for telegram_alert.py (16 Dec)."""
import unittest
import os
import json
import urllib.error
import telegram_alert as ta


class TestTokenValidation(unittest.TestCase):
    def test_valid_token_accepted(self):
        self.assertTrue(ta._is_valid_token("123456789:AA-fake-token_1234567890abcd"))

    def test_unicode_digits_rejected(self):
        self.assertFalse(ta._is_valid_token("١٢٣٤٥:AAEfake-token_1234567890abcd"))

    def test_non_ascii_secret_rejected(self):
        self.assertFalse(ta._is_valid_token("123456789:AAEfake-tokén_1234567890abcd"))

    def test_missing_colon_rejected(self):
        self.assertFalse(ta._is_valid_token("123456789AAEfake-token_1234567890abcd"))

    def test_short_left_rejected(self):
        self.assertFalse(ta._is_valid_token("1234:AAEfake-token_1234567890abcd"))

    def test_short_right_rejected(self):
        self.assertFalse(ta._is_valid_token("123456789:AAEfake-token_1234"))


class TestChatIdValidation(unittest.TestCase):
    def test_valid_chat_ids_accepted(self):
        self.assertTrue(ta._is_valid_chat_id("1"))
        self.assertTrue(ta._is_valid_chat_id("123"))
        self.assertTrue(ta._is_valid_chat_id("-123"))

    def test_zero_rejected(self):
        self.assertFalse(ta._is_valid_chat_id("0"))
        self.assertFalse(ta._is_valid_chat_id("-0"))

    def test_unicode_digits_rejected(self):
        self.assertFalse(ta._is_valid_chat_id("١٢٣"))

    def test_empty_rejected(self):
        self.assertFalse(ta._is_valid_chat_id(""))
        self.assertFalse(ta._is_valid_chat_id("   "))

    def test_too_long_rejected(self):
        self.assertFalse(ta._is_valid_chat_id("123456789012345678901"))


class TestCanonicalForm(unittest.TestCase):
    def setUp(self):
        self.token = "123456789:AA-fake-token_1234567890abcd"
        self.chat_id = "123"
        self.env = {
            "TELEGRAM_ALERTS_ENABLED": "true",
            "TELEGRAM_BOT_TOKEN": self.token,
            "TELEGRAM_CHAT_ID": self.chat_id,
        }

    def test_spaces_around_token_and_chat_id_stripped(self):
        env = dict(self.env)
        env["TELEGRAM_BOT_TOKEN"] = f"  {self.token}  "
        env["TELEGRAM_CHAT_ID"] = f"  {self.chat_id}  "

        calls = []

        def fake_opener(url, payload):
            calls.append((url, payload))
            return {"ok": True, "result": {"message_id": 1}}

        result = ta.send_alert("test", env=env, opener=fake_opener)
        self.assertTrue(result["result"]["ok"])
        url, payload = calls[0]
        self.assertIn(f"bot{self.token}", url)
        self.assertNotIn(" ", url)
        self.assertEqual(payload["chat_id"], self.chat_id)


class TestRedaction(unittest.TestCase):
    def setUp(self):
        self.token = "123456789:AA-fake-token_1234567890abcd"
        self.chat_id = "123"
        self.env = {
            "TELEGRAM_ALERTS_ENABLED": "true",
            "TELEGRAM_BOT_TOKEN": self.token,
            "TELEGRAM_CHAT_ID": self.chat_id,
        }

    def test_token_and_chat_id_redacted_from_text(self):
        text = f"token={self.token} chat={self.chat_id}"
        calls = []

        def fake_opener(url, payload):
            calls.append(payload)
            return {"ok": True, "result": {"message_id": 1}}

        ta.send_alert(text, env=self.env, opener=fake_opener)
        payload = calls[0]
        self.assertNotIn(self.token, payload["text"])
        self.assertNotIn(self.chat_id, payload["text"])
        self.assertIn("<token-redacted>", payload["text"])
        self.assertIn("<chat-id-redacted>", payload["text"])

    def test_bidi_control_removed(self):
        text = "hello\u202Eworld"
        calls = []

        def fake_opener(url, payload):
            calls.append(payload)
            return {"ok": True, "result": {"message_id": 1}}

        ta.send_alert(text, env=self.env, opener=fake_opener)
        payload = calls[0]
        self.assertNotIn("\u202E", payload["text"])
        self.assertIn("hello", payload["text"])
        self.assertIn("world", payload["text"])

    def test_zero_width_removed(self):
        text = "hello\u200Bworld"
        calls = []

        def fake_opener(url, payload):
            calls.append(payload)
            return {"ok": True, "result": {"message_id": 1}}

        ta.send_alert(text, env=self.env, opener=fake_opener)
        payload = calls[0]
        self.assertNotIn("\u200B", payload["text"])

    def test_clean_text_direct(self):
        self.assertEqual(ta._clean_text("a\u202Eb\u200Bc"), "abc")
        self.assertEqual(ta._clean_text("a\ud800b"), "ab")


class TestDryRunPayload(unittest.TestCase):
    def setUp(self):
        self.token = "123456789:AA-fake-token_1234567890abcd"
        self.chat_id = "123"
        self.env = {
            "TELEGRAM_ALERTS_ENABLED": "false",
            "TELEGRAM_BOT_TOKEN": self.token,
            "TELEGRAM_CHAT_ID": self.chat_id,
        }

    def test_dry_run_payload_redacts_chat_id(self):
        result = ta.send_alert("test", env=self.env)
        self.assertTrue(result["dry_run"])
        self.assertNotEqual(result["payload"]["chat_id"], self.chat_id)
        self.assertIn("redact", result["payload"]["chat_id"])

    def test_dry_run_payload_text_redacted(self):
        result = ta.send_alert(f"token={self.token}", env=self.env)
        self.assertTrue(result["dry_run"])
        self.assertNotIn(self.token, result["payload"]["text"])


class TestTruncation(unittest.TestCase):
    def test_uses_full_limit(self):
        text = "a" * 5000
        truncated = ta._truncate(text)
        self.assertLessEqual(len(truncated), ta._MAX_TEXT)
        self.assertGreater(len(truncated), 4000)

    def test_includes_suffix(self):
        text = "a" * 5000
        truncated = ta._truncate(text)
        self.assertTrue(truncated.endswith("…[kata gaya]"))

    def test_short_text_not_truncated(self):
        text = "hello"
        self.assertEqual(ta._truncate(text), text)

    def test_surrogate_pair_not_split(self):
        emoji = "\U0001F600"
        text = emoji * 5000
        truncated = ta._truncate(text)
        if truncated:
            self.assertFalse(0xD800 <= ord(truncated[-1]) <= 0xDBFF)


class TestJson429Retry(unittest.TestCase):
    def setUp(self):
        self.env = {
            "TELEGRAM_ALERTS_ENABLED": "true",
            "TELEGRAM_BOT_TOKEN": "123456789:AA-fake-token_1234567890abcd",
            "TELEGRAM_CHAT_ID": "123",
        }

    def test_json_429_retries_once(self):
        calls = []

        def fake_opener(url, payload):
            calls.append(1)
            if len(calls) == 1:
                return {"ok": False, "error_code": 429,
                        "description": "Too Many Requests",
                        "parameters": {"retry_after": 1}}
            return {"ok": True, "result": {"message_id": 1}}

        slept = []

        def fake_sleep(seconds):
            slept.append(seconds)

        result = ta.send_alert("test", env=self.env, opener=fake_opener,
                               sleep=fake_sleep)
        self.assertTrue(result["result"]["ok"])
        self.assertEqual(len(calls), 2)
        self.assertEqual(slept, [1])

    def test_json_429_retry_after_capped_at_30(self):
        calls = []

        def fake_opener(url, payload):
            calls.append(1)
            if len(calls) == 1:
                return {"ok": False, "error_code": 429,
                        "parameters": {"retry_after": 999}}
            return {"ok": True, "result": {"message_id": 1}}

        slept = []

        def fake_sleep(seconds):
            slept.append(seconds)

        result = ta.send_alert("test", env=self.env, opener=fake_opener,
                               sleep=fake_sleep)
        self.assertTrue(result["result"]["ok"])
        self.assertEqual(slept, [30])

    def test_json_429_invalid_retry_after_defaults_5(self):
        calls = []

        def fake_opener(url, payload):
            calls.append(1)
            if len(calls) == 1:
                return {"ok": False, "error_code": 429,
                        "parameters": {"retry_after": "abc"}}
            return {"ok": True, "result": {"message_id": 1}}

        slept = []

        def fake_sleep(seconds):
            slept.append(seconds)

        result = ta.send_alert("test", env=self.env, opener=fake_opener,
                               sleep=fake_sleep)
        self.assertTrue(result["result"]["ok"])
        self.assertEqual(slept, [5])

    def test_json_429_twice_fails(self):
        calls = []

        def fake_opener(url, payload):
            calls.append(1)
            return {"ok": False, "error_code": 429,
                    "parameters": {"retry_after": 1}}

        slept = []

        def fake_sleep(seconds):
            slept.append(seconds)

        result = ta.send_alert("test", env=self.env, opener=fake_opener,
                               sleep=fake_sleep)
        self.assertFalse(result["dry_run"])
        self.assertIn("error", result)
        self.assertEqual(len(calls), 2)


class TestEnvSafety(unittest.TestCase):
    class BadMapping(dict):
        def get(self, key, default=None):
            raise RuntimeError("boom")

    def test_send_alert_env_get_raises_no_crash(self):
        result = ta.send_alert("test", env=self.BadMapping())
        self.assertTrue(result["dry_run"])
        self.assertIn("wajah", result)

    def test_alert_gate_env_get_raises_no_crash(self):
        ok, msg = ta.alert_gate(self.BadMapping())
        self.assertFalse(ok)

    def test_non_mapping_env_returns_dry_run(self):
        result = ta.send_alert("test", env="not-a-mapping")
        self.assertTrue(result["dry_run"])


class TestLoneSurrogate(unittest.TestCase):
    def setUp(self):
        self.env = {
            "TELEGRAM_ALERTS_ENABLED": "true",
            "TELEGRAM_BOT_TOKEN": "123456789:AA-fake-token_1234567890abcd",
            "TELEGRAM_CHAT_ID": "123",
        }

    def test_lone_surrogate_cleaned_from_sent_text(self):
        calls = []

        def fake_opener(url, payload):
            calls.append(payload)
            return {"ok": True, "result": {"message_id": 1}}

        result = ta.send_alert("hello\ud800world", env=self.env,
                               opener=fake_opener)
        self.assertTrue(result["result"]["ok"])
        payload = calls[0]
        self.assertNotIn("\ud800", payload["text"])
        json.dumps(payload)

    def test_lone_surrogate_cleaned_from_dry_run(self):
        env = dict(self.env)
        env["TELEGRAM_ALERTS_ENABLED"] = "false"
        result = ta.send_alert("hello\ud800world", env=env)
        self.assertTrue(result["dry_run"])
        json.dumps(result["payload"])


class TestExistingBehavior(unittest.TestCase):
    def setUp(self):
        self.token = "123456789:AA-fake-token_1234567890abcd"
        self.chat_id = "123"
        self.env = {
            "TELEGRAM_ALERTS_ENABLED": "true",
            "TELEGRAM_BOT_TOKEN": self.token,
            "TELEGRAM_CHAT_ID": self.chat_id,
        }

    def test_invalid_kind_defaults_info(self):
        calls = []

        def fake_opener(url, payload):
            calls.append(payload)
            return {"ok": True, "result": {"message_id": 1}}

        ta.send_alert("test", kind="bogus", env=self.env, opener=fake_opener)
        self.assertIn("[Channel Manager:info]", calls[0]["text"])

    def test_ok_one_not_bool_is_error_and_token_redacted(self):
        def fake_opener(url, payload):
            return {"ok": 1, "description": "bad"}

        result = ta.send_alert("test", env=self.env, opener=fake_opener)
        self.assertFalse(result["dry_run"])
        self.assertIn("error", result)
        self.assertNotIn(self.token, result["error"])

    def test_http_429_retries_once(self):
        calls = []

        def fake_opener(url, payload):
            calls.append(1)
            if len(calls) == 1:
                raise urllib.error.HTTPError(
                    url, 429, "Too Many Requests", {}, None)
            return {"ok": True, "result": {"message_id": 1}}

        slept = []

        def fake_sleep(seconds):
            slept.append(seconds)

        result = ta.send_alert("test", env=self.env, opener=fake_opener,
                               sleep=fake_sleep)
        self.assertTrue(result["result"]["ok"])
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(slept), 1)

    def test_redirect_blocked(self):
        def fake_opener(url, payload):
            raise urllib.error.HTTPError(
                url, 302, "Found", {}, None)

        result = ta.send_alert("test", env=self.env, opener=fake_opener)
        self.assertFalse(result["dry_run"])
        self.assertIn("302", result["error"])

    def test_text_truncated_to_limit(self):
        calls = []

        def fake_opener(url, payload):
            calls.append(payload)
            return {"ok": True, "result": {"message_id": 1}}

        long_text = "x" * 5000
        ta.send_alert(long_text, env=self.env, opener=fake_opener)
        payload = calls[0]
        self.assertLessEqual(len(payload["text"]), ta._MAX_TEXT)

    def test_env_none_uses_os_environ(self):
        old = dict(os.environ)
        try:
            os.environ["TELEGRAM_ALERTS_ENABLED"] = "true"
            os.environ["TELEGRAM_BOT_TOKEN"] = self.token
            os.environ["TELEGRAM_CHAT_ID"] = self.chat_id

            calls = []

            def fake_opener(url, payload):
                calls.append(payload)
                return {"ok": True, "result": {"message_id": 1}}

            result = ta.send_alert("test", opener=fake_opener)
            self.assertTrue(result["result"]["ok"])
            self.assertEqual(len(calls), 1)
        finally:
            os.environ.clear()
            os.environ.update(old)

    def test_dry_run_default_when_disabled(self):
        env = dict(self.env)
        env["TELEGRAM_ALERTS_ENABLED"] = "false"
        result = ta.send_alert("test", env=env)
        self.assertTrue(result["dry_run"])
        self.assertIn("payload", result)

    def test_alert_gate_valid_env(self):
        ok, msg = ta.alert_gate(self.env)
        self.assertTrue(ok)
        self.assertEqual(msg, "alert chalu hai")

    def test_alert_gate_missing_token(self):
        env = dict(self.env)
        del env["TELEGRAM_BOT_TOKEN"]
        ok, msg = ta.alert_gate(env)
        self.assertFalse(ok)

    def test_alert_gate_missing_chat_id(self):
        env = dict(self.env)
        del env["TELEGRAM_CHAT_ID"]
        ok, msg = ta.alert_gate(env)
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
```
