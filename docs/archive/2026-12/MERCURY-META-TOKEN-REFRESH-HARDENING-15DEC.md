# Mercury Draft — meta_token_refresh semantic hardening (15 Dec 2026)

**Status: DRAFT ONLY, asal pipeline apply NAHI kiya.** Batch18 ke baad naye cycle ka **3rd unapplied draft** hai (media-probe, shadow-evidence ke baad). 10 draft ya repeat gap par pehle apply lane chalegi.

## Gap (probe se sabit, untouched, repeat nahi)

`pipeline/meta_token_refresh.py` par dedicated semantic draft pehle nahi tha. Caller: `meta_token_channels.py` (refresh_due/refresh_token/_valid_secret) aur `checklist_ops.py` (refresh_due). Baseline sahi refresh kaam karta tha, par probe (opener mock, network-zero) par:

- `expires_in=float('nan')` par ok=True, `expires_in_s=nan`, `json.dumps` se invalid JSON `NaN`
- space/control/NUL wala naya access_token ok=True refreshed=True, phir `write_env_file` use reject karta tha — jhoothi safalta
- `_valid_secret` control/NUL/DEL/bidi (U+202E) wale secret ko True deta tha
- response mein `error` field ke saath access_token aaye toh bhi ok=True
- `now` galat type (str/int) aur issued na ho toh AttributeError crash; naive `now` par issued_at bina timezone likh jata tha
- `write_env_file` khaali token/issued_at aur control wala token likh deta tha
- `refresh_due("9999-12-31", now)` OverflowError crash
- age 44 din 23 ghante par action "1 din baad refresh" jabki ~1 ghanta baaki tha
- `main --check --write-env-file` chupchaap ignore hota tha
- Note: `META_TOKEN_ISSUED_AT` na ho toh bina due jaanche refresh — draft mein jaan-bujh kar barkarar (caller hamesha issued deta hai), owner faisla

## Mercury rounds

Low, max 65536, ek-ek call, kul **35,575 token** (R1 25,880 + corrected R2 9,695). R1 code sahi tha par test ki tariq galat thi: issued 2024-11-01, now 2025-01-01 = 61 din = expired, isliye 45 test mein 6 FAIL + 6 ERROR. Corrected R2 mein sirf test sudhara (due par expired nahi wali tariq, main() return 1 ka contract), code scope regression nahi.

## Jaanch (offline /tmp overlay, asal pipeline untouched)

- Naya test **45/45 PASS** (network-zero, opener mock).
- Muse probe dobara: NaN expires_in ab None aur JSON saaf; space/control token ok=False bina `_new_token`; error+token ok=False; galat/naive `now` ok=False opener zero call; khaali write ValueError file bani nahi; `_valid_secret` control/bidi False, chhota "s"/"oldtoken123" True barkarar; far-future ValueError crash nahi; 44d23h action "1 ghante baad refresh"; `--check --write-env-file` exit 1.
- Maujooda contract: master-checklist wali due tariqein aur facebook refresh (app secret "s") draft par sahi chale.

## Apply-ready

Haan draft ke roop mein — poori file replacement + naya test `test_meta_token_refresh_hardening_15dec.py`, phir poori suite Windows laptop samet. Behaviour badlav owner ko batana hai: control/bidi wala secret/token ab invalid, error-field wala response fail, galat/naive `now` par refresh nahi hoga, `--check`+`--write-env-file` saath mein error, action mein ghante dikhenge. Issued-na-ho par refresh barkarar hai — badalna ho toh owner faisla.

NOT VERIFIED: asal Meta API refresh (facebook/instagram dono), asal token ki asal lambai/format, Windows par 0600, GitHub Secret badalna. Koi post/deploy/push/network/secrets/migration nahi, posting taale band.

---

## Section A: Hardened `pipeline/meta_token_refresh.py`

```python
"""
Hardened Meta token refresh cron — 45 din par refresh, token kabhi print nahi.
Sach: Meta long-lived token ~60 din chalta hai. Refresh = wahi token
dobara exchange (Facebook Login: fb_exchange_token + app id/secret;
Instagram Login: ig_refresh_token). Shartein: token kam se kam 24h
purana ho, expire na hua ho — expire ho gaya toh Rishabh ko dobara
login karna padega, code jaadu nahi karega.
Page token long-lived user token se bane toh expiry nahi hoti, par
password/role badle toh toot sakta hai — jaanch phir bhi chalegi.

Cron (GitHub Actions, hafte mein ek baar kaafi):
  python pipeline/meta_token_refresh.py --check
Secrets env se: META_APP_ID, META_APP_SECRET, IG_ACCESS_TOKEN,
META_TOKEN_ISSUED_AT (ISO date), META_LOGIN_TYPE=facebook|instagram.
Naya token stdout par KABHI nahi — sirf --write-env-file <path> par
0600 permission ke saath, ya GitHub Secret haath se badlo (doc dekho).
"""
import argparse
import datetime
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping

GRAPH = "https://graph.facebook.com/v21.0"
REFRESH_AFTER_DAYS = 45     # 60 din ki umar mein 15 din ka buffer
MIN_AGE_HOURS = 24
MAX_EXPIRES_IN_S = 10 * 365 * 86400  # 10 years upper bound

# Characters never allowed in secrets/tokens: C0 control (0-31),
# DEL (127), bidi override (U+202E), zero-width chars (U+200B/C/D)
_FORBIDDEN_CHARS = set(range(32)) | {127} | {0x202E, 0x200B, 0x200C, 0x200D}


def _has_forbidden_chars(value):
    """True if value contains any forbidden character."""
    return any(ord(c) in _FORBIDDEN_CHARS for c in value)


def refresh_due(issued_at, now=None, expires_in_s=60 * 86400):
    """issued_at: ISO date/datetime ya epoch. -> due hai ya nahi + wajah."""
    # ---- validate now ----
    if now is None:
        now = datetime.datetime.now(datetime.timezone.utc)
    else:
        if not isinstance(now, datetime.datetime):
            raise ValueError("now must be a datetime")
        if now.tzinfo is None:
            raise ValueError("now must be timezone-aware")

    # ---- validate expires_in_s ----
    if isinstance(expires_in_s, bool) or not isinstance(expires_in_s, (int, float)):
        raise ValueError("expires_in_s must be a positive number")
    if not math.isfinite(expires_in_s) or expires_in_s <= 0 or expires_in_s > MAX_EXPIRES_IN_S:
        raise ValueError("expires_in_s invalid")

    # ---- validate issued_at ----
    if isinstance(issued_at, bool):
        raise ValueError("issued_at invalid")
    if isinstance(issued_at, (int, float)):
        if not math.isfinite(issued_at):
            raise ValueError("issued_at invalid")
        try:
            issued = datetime.datetime.fromtimestamp(issued_at, datetime.timezone.utc)
        except (OverflowError, OSError, ValueError):
            raise ValueError("issued_at invalid")
    elif isinstance(issued_at, str):
        s = issued_at.strip()
        if not s:
            raise ValueError("issued_at empty")
        try:
            issued = datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError("issued_at invalid")
        if issued.tzinfo is None:
            issued = issued.replace(tzinfo=datetime.timezone.utc)
    else:
        raise ValueError("issued_at invalid")

    # ---- compute age / expiry safely ----
    try:
        age = now - issued
        expires_at = issued + datetime.timedelta(seconds=expires_in_s)
        left = expires_at - now
    except OverflowError:
        raise ValueError("issued_at too far in past/future")

    age_days = round(age.total_seconds() / 86400.0, 1)

    # Future issued_at: don't misreport as "<24h old"
    if age.total_seconds() < 0:
        days_left = left.days if left.total_seconds() > 0 else 0
        return {"due": False, "expired": False, "age_days": age_days,
                "days_left": days_left,
                "action": "token future mein issue hua — system clock check karo"}

    if left.total_seconds() <= 0:
        return {"due": False, "expired": True, "age_days": age_days,
                "days_left": 0, "action": "token expire — Rishabh dobara login kare"}

    if age.total_seconds() < MIN_AGE_HOURS * 3600:
        return {"due": False, "expired": False, "age_days": age_days,
                "days_left": left.days,
                "action": "24h se chhota token refresh nahi hota"}

    due = age.days >= REFRESH_AFTER_DAYS
    # Accurate action: if within 24h of due, show hours remaining
    if due:
        action = "abhi refresh karo"
    else:
        days_to_due = REFRESH_AFTER_DAYS - age.days
        if days_to_due == 1:
            hours_left = int((REFRESH_AFTER_DAYS * 86400 - age.total_seconds()) // 3600)
            action = f"{hours_left} ghante baad refresh"
        else:
            action = f"{days_to_due} din baad refresh"

    return {"due": due, "expired": False, "age_days": age_days,
            "days_left": left.days,
            "action": action}


def _get_json(url, opener=None):
    """Fetch JSON from a Meta graph URL without following redirects."""
    if not isinstance(url, str) or any(c.isspace() or ord(c) < 32 or ord(c) == 127 or c == "\\" for c in url):
        raise ValueError("invalid URL")
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != 'https':
        raise ValueError("URL scheme must be https")
    if parsed.hostname not in ('graph.facebook.com', 'graph.instagram.com'):
        raise ValueError("URL host not allowed")
    if parsed.port not in (None, 443):
        raise ValueError("URL port not allowed")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("URL userinfo not allowed")
    if parsed.fragment:
        raise ValueError("URL fragment not allowed")

    if opener is not None:
        return opener(url)

    # Custom opener that refuses redirects
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            raise urllib.error.HTTPError(req.full_url, code, msg, headers, fp)

    try:
        my_opener = urllib.request.build_opener(NoRedirect())
        with my_opener.open(url, timeout=60) as r:
            data = r.read((1 << 20) + 1)  # cap at 1 MiB
            if len(data) > (1 << 20):
                raise ValueError("response too large")
        obj = json.loads(data.decode('utf-8'))
        if not isinstance(obj, dict):
            raise ValueError("response is not a JSON object")
        return obj
    except Exception:
        # Generic error — no URL, token, or secret leaked
        raise RuntimeError("network or HTTP request failed")


def _valid_secret(value):
    """Return True if value is a non-empty string with no whitespace,
    control chars, DEL, bidi, or zero-width chars."""
    if not isinstance(value, str):
        return False
    if not value:
        return False
    if value != value.strip():
        return False
    if any(c.isspace() for c in value):
        return False
    if _has_forbidden_chars(value):
        return False
    return True


def _sanitize_expires_in(value):
    """Return clean expires_in value or None if invalid."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value):
        return None
    if value <= 0 or value > MAX_EXPIRES_IN_S:
        return None
    return value


def refresh_token(env=None, opener=None, now=None):
    """Refresh karo (due ho tabhi, --force alag). Token return mein bhi
    mask hota hai; asal token sirf write_env_file ko milta hai."""
    if env is None:
        env = os.environ
    if not isinstance(env, Mapping):
        raise TypeError("env must be a mapping")

    # Validate `now` early — before any network call
    if now is not None:
        if not isinstance(now, datetime.datetime):
            return {"ok": False, "error": "now must be a datetime"}
        if now.tzinfo is None:
            return {"ok": False, "error": "now must be timezone-aware"}

    token = env.get("IG_ACCESS_TOKEN")
    if not _valid_secret(token):
        return {"ok": False, "error": "IG_ACCESS_TOKEN invalid/missing"}

    issued = env.get("META_TOKEN_ISSUED_AT")
    if issued is not None:
        if not _valid_secret(issued):
            return {"ok": False, "error": "META_TOKEN_ISSUED_AT invalid"}
        try:
            status = refresh_due(issued, now)
        except ValueError:
            return {"ok": False, "error": "META_TOKEN_ISSUED_AT invalid"}
        if status["expired"] or not status["due"]:
            return {"ok": True, "refreshed": False, **status}

    login_raw = env.get("META_LOGIN_TYPE", "facebook")
    if not isinstance(login_raw, str):
        return {"ok": False, "error": "META_LOGIN_TYPE invalid"}
    login = login_raw.strip().lower()
    if login not in ("facebook", "instagram"):
        return {"ok": False, "error": "META_LOGIN_TYPE unknown"}

    if login == "instagram":
        q = urllib.parse.urlencode({"grant_type": "ig_refresh_token",
                                    "access_token": token})
        url = f"https://graph.instagram.com/refresh_access_token?{q}"
    else:
        app_id = env.get("META_APP_ID")
        secret = env.get("META_APP_SECRET")
        if not _valid_secret(app_id) or not _valid_secret(secret):
            return {"ok": False, "error": "META_APP_ID/META_APP_SECRET invalid/missing"}
        q = urllib.parse.urlencode({"grant_type": "fb_exchange_token",
                                    "client_id": app_id, "client_secret": secret,
                                    "fb_exchange_token": token})
        url = f"{GRAPH}/oauth/access_token?{q}"

    try:
        d = _get_json(url, opener)
    except Exception:
        return {"ok": False, "error": "Meta API request failed"}

    if not isinstance(d, dict):
        return {"ok": False, "error": "Meta API malformed response"}

    # If API returned an error field, fail — even if access_token present
    if "error" in d:
        return {"ok": False, "error": "Meta API returned error"}

    new = d.get("access_token")
    if not isinstance(new, str) or len(new) < 20:
        return {"ok": False, "error": "Meta ne naya token nahi diya (invalid)"}

    # Strictly validate new token — same rules as _valid_secret
    if not _valid_secret(new):
        return {"ok": False, "error": "Meta ne invalid naya token diya"}

    # Sanitize expires_in
    expires_in_clean = _sanitize_expires_in(d.get("expires_in"))

    # Mask token safely
    if len(new) >= 10:
        masked = new[:4] + "…" + new[-2:]
    else:
        masked = "********"

    # Use validated `now` for issued_at
    effective_now = now if now is not None else datetime.datetime.now(datetime.timezone.utc)

    return {"ok": True, "refreshed": True, "login_type": login,
            "expires_in_s": expires_in_clean,
            "new_token_masked": masked,
            "_new_token": new,
            "issued_at": effective_now.isoformat()}


def write_env_file(result, path):
    """Naya token + issued date env file mein (0600). GitHub Secret isse
    haath se / gh CLI se badlo — token chat/log mein kabhi nahi."""
    if not isinstance(result, dict):
        raise ValueError("result must be a dict")
    if "_new_token" not in result or "issued_at" not in result:
        raise ValueError("missing token or issued_at")

    token = result["_new_token"]
    issued_at = result["issued_at"]
    if not isinstance(token, str) or not isinstance(issued_at, str):
        raise ValueError("token/issued_at must be strings")

    # Strict validation: reject empty, whitespace, control, bidi, zero-width
    if not _valid_secret(token):
        raise ValueError("token invalid")
    if not issued_at or not _valid_secret(issued_at):
        raise ValueError("issued_at invalid")

    if not isinstance(path, str):
        raise TypeError("path must be a string")
    if not path:
        raise ValueError("path must not be empty")

    if os.path.islink(path):
        raise ValueError("path must not be a symlink")

    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW

    fd = os.open(path, flags, 0o600)
    try:
        os.fchmod(fd, 0o600) if hasattr(os, "fchmod") else None
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(f"IG_ACCESS_TOKEN={token}\n")
            f.write(f"META_TOKEN_ISSUED_AT={issued_at}\n")
    except Exception:
        try:
            os.close(fd)
        except OSError:
            pass
        raise
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description="Meta token 45-din refresh")
    ap.add_argument("--check", action="store_true", help="sirf haalat batao")
    ap.add_argument("--write-env-file", metavar="PATH")
    args = ap.parse_args(argv)

    # --check and --write-env-file are mutually exclusive
    if args.check and args.write_env_file:
        print(json.dumps({"ok": False, "error": "--check and --write-env-file cannot be used together"},
                         ensure_ascii=False, indent=2))
        return 1

    if args.check:
        issued = os.environ.get("META_TOKEN_ISSUED_AT")
        if not issued:
            print(json.dumps({"ok": False, "error": "META_TOKEN_ISSUED_AT missing"},
                             ensure_ascii=False, indent=2))
            return 1
        try:
            status = refresh_due(issued, now=None)
            status["ok"] = True
            status["refreshed"] = False
        except ValueError as e:
            print(json.dumps({"ok": False, "error": str(e)},
                             ensure_ascii=False, indent=2))
            return 1
        print(json.dumps(status, ensure_ascii=False, indent=2))
        return 0

    try:
        result = refresh_token()
    except Exception:
        print(json.dumps({"ok": False, "error": "refresh failed"},
                         ensure_ascii=False, indent=2))
        return 1

    if result.get("refreshed") and args.write_env_file:
        try:
            write_env_file(result, args.write_env_file)
            result["written"] = args.write_env_file
        except Exception as e:
            print(json.dumps({"ok": False, "error": str(e)},
                             ensure_ascii=False, indent=2))
            return 1

    result.pop("_new_token", None)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
```

## Section B: Naya test `pipeline/tests/test_meta_token_refresh_hardening_15dec.py`

```python
import datetime
import json
import math
import os
import sys
import tempfile
import unittest
from unittest import mock

# Add pipeline dir to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import meta_token_refresh as mtr


class TestRefreshDue(unittest.TestCase):
    def setUp(self):
        self.now = datetime.datetime(2025, 1, 1, 12, 0, 0, tzinfo=datetime.timezone.utc)

    def test_not_due_young_token(self):
        issued = self.now - datetime.timedelta(days=10)
        result = mtr.refresh_due(issued.isoformat(), self.now)
        self.assertFalse(result["due"])
        self.assertFalse(result["expired"])

    def test_due_old_token(self):
        issued = self.now - datetime.timedelta(days=46)
        result = mtr.refresh_due(issued.isoformat(), self.now)
        self.assertTrue(result["due"])
        self.assertFalse(result["expired"])

    def test_expired(self):
        issued = self.now - datetime.timedelta(days=61)
        result = mtr.refresh_due(issued.isoformat(), self.now, expires_in_s=60 * 86400)
        self.assertTrue(result["expired"])
        self.assertFalse(result["due"])

    def test_future_issued_at(self):
        issued = self.now + datetime.timedelta(days=1)
        result = mtr.refresh_due(issued.isoformat(), self.now)
        self.assertFalse(result["due"])
        self.assertFalse(result["expired"])
        self.assertIn("future", result["action"])

    def test_far_future_no_crash(self):
        issued = "9999-12-31"
        with self.assertRaises(ValueError):
            mtr.refresh_due(issued, self.now)

    def test_far_past_no_crash(self):
        issued = "0001-01-01"
        # Should not crash — either ValueError or clean expired result
        try:
            result = mtr.refresh_due(issued, self.now)
            self.assertTrue(result["expired"])
        except ValueError:
            pass

    def test_nan_expires_in(self):
        issued = self.now - datetime.timedelta(days=46)
        with self.assertRaises(ValueError):
            mtr.refresh_due(issued.isoformat(), self.now, expires_in_s=float('nan'))

    def test_inf_expires_in(self):
        issued = self.now - datetime.timedelta(days=46)
        with self.assertRaises(ValueError):
            mtr.refresh_due(issued.isoformat(), self.now, expires_in_s=float('inf'))

    def test_string_expires_in(self):
        issued = self.now - datetime.timedelta(days=46)
        with self.assertRaises(ValueError):
            mtr.refresh_due(issued.isoformat(), self.now, expires_in_s="60")

    def test_bool_expires_in(self):
        issued = self.now - datetime.timedelta(days=46)
        with self.assertRaises(ValueError):
            mtr.refresh_due(issued.isoformat(), self.now, expires_in_s=True)

    def test_zero_expires_in(self):
        issued = self.now - datetime.timedelta(days=46)
        with self.assertRaises(ValueError):
            mtr.refresh_due(issued.isoformat(), self.now, expires_in_s=0)

    def test_huge_expires_in(self):
        issued = self.now - datetime.timedelta(days=46)
        with self.assertRaises(ValueError):
            mtr.refresh_due(issued.isoformat(), self.now, expires_in_s=11 * 365 * 86400)

    def test_action_accurate_near_due(self):
        # 44 days 23 hours old → ~1 hour until due
        issued = self.now - datetime.timedelta(days=44, hours=23)
        result = mtr.refresh_due(issued.isoformat(), self.now)
        self.assertFalse(result["due"])
        self.assertIn("ghante", result["action"])
        self.assertIn("1", result["action"])

    def test_action_accurate_days_out(self):
        issued = self.now - datetime.timedelta(days=30)
        result = mtr.refresh_due(issued.isoformat(), self.now)
        self.assertFalse(result["due"])
        self.assertIn("15 din", result["action"])

    def test_naive_now_rejected(self):
        issued = self.now - datetime.timedelta(days=10)
        naive_now = datetime.datetime(2025, 1, 1, 12, 0, 0)
        with self.assertRaises(ValueError):
            mtr.refresh_due(issued.isoformat(), naive_now)

    def test_wrong_now_type(self):
        issued = self.now - datetime.timedelta(days=10)
        with self.assertRaises(ValueError):
            mtr.refresh_due(issued.isoformat(), "2025-01-01")


class TestValidSecret(unittest.TestCase):
    def test_valid_normal(self):
        self.assertTrue(mtr._valid_secret("abc123"))
        self.assertTrue(mtr._valid_secret("s"))
        self.assertTrue(mtr._valid_secret("EAAGlongtoken1234567890"))

    def test_empty(self):
        self.assertFalse(mtr._valid_secret(""))
        self.assertFalse(mtr._valid_secret(None))
        self.assertFalse(mtr._valid_secret(123))

    def test_whitespace(self):
        self.assertFalse(mtr._valid_secret(" abc"))
        self.assertFalse(mtr._valid_secret("abc "))
        self.assertFalse(mtr._valid_secret("a b c"))

    def test_control_chars(self):
        self.assertFalse(mtr._valid_secret("abc\x00def"))
        self.assertFalse(mtr._valid_secret("abc\x1fdef"))
        self.assertFalse(mtr._valid_secret("abc\x7fdef"))  # DEL

    def test_bidi_and_zero_width(self):
        self.assertFalse(mtr._valid_secret("abc\u202Edef"))  # bidi override
        self.assertFalse(mtr._valid_secret("abc\u200Bdef"))  # zero-width space
        self.assertFalse(mtr._valid_secret("abc\u200Cdef"))  # ZWNJ
        self.assertFalse(mtr._valid_secret("abc\u200Ddef"))  # ZWJ


class TestRefreshToken(unittest.TestCase):
    def _make_env(self, **kwargs):
        env = {
            "IG_ACCESS_TOKEN": "oldtoken12345678901234567890",
            "META_TOKEN_ISSUED_AT": "2024-11-16T00:00:00+00:00",
            "META_LOGIN_TYPE": "instagram",
        }
        env.update(kwargs)
        return env

    def test_baseline_refresh(self):
        env = self._make_env()
        # Due: issued 2024-11-16, now 2025-01-01 → 46 days (due, not expired)
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "newtoken12345678901234567890",
                                         "expires_in": 5184000})
        result = mtr.refresh_token(env, opener, now)
        self.assertTrue(result["ok"])
        self.assertTrue(result["refreshed"])
        self.assertEqual(result["login_type"], "instagram")
        self.assertEqual(result["expires_in_s"], 5184000)
        self.assertIn("new_token_masked", result)
        self.assertIn("_new_token", result)
        self.assertEqual(result["_new_token"], "newtoken12345678901234567890")
        opener.assert_called_once()

    def test_not_due_no_network(self):
        env = self._make_env(META_TOKEN_ISSUED_AT="2024-12-15T00:00:00+00:00")
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock()
        result = mtr.refresh_token(env, opener, now)
        self.assertTrue(result["ok"])
        self.assertFalse(result["refreshed"])
        opener.assert_not_called()

    def test_error_field_fails(self):
        env = self._make_env()
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "newtoken12345678901234567890",
                                         "error": {"message": "boom"}})
        result = mtr.refresh_token(env, opener, now)
        self.assertFalse(result["ok"])
        self.assertIn("error", result)
        self.assertNotIn("_new_token", result)

    def test_nan_expires_in_cleaned(self):
        env = self._make_env()
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "newtoken12345678901234567890",
                                         "expires_in": float('nan')})
        result = mtr.refresh_token(env, opener, now)
        self.assertTrue(result["ok"])
        self.assertIsNone(result["expires_in_s"])
        # Ensure no NaN in result (JSON serializable)
        json.dumps({k: v for k, v in result.items() if k != "_new_token"})

    def test_inf_expires_in_cleaned(self):
        env = self._make_env()
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "newtoken12345678901234567890",
                                         "expires_in": float('inf')})
        result = mtr.refresh_token(env, opener, now)
        self.assertTrue(result["ok"])
        self.assertIsNone(result["expires_in_s"])

    def test_string_expires_in_cleaned(self):
        env = self._make_env()
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "newtoken12345678901234567890",
                                         "expires_in": "5184000"})
        result = mtr.refresh_token(env, opener, now)
        self.assertTrue(result["ok"])
        self.assertIsNone(result["expires_in_s"])

    def test_bool_expires_in_cleaned(self):
        env = self._make_env()
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "newtoken12345678901234567890",
                                         "expires_in": True})
        result = mtr.refresh_token(env, opener, now)
        self.assertTrue(result["ok"])
        self.assertIsNone(result["expires_in_s"])

    def test_zero_expires_in_cleaned(self):
        env = self._make_env()
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "newtoken12345678901234567890",
                                         "expires_in": 0})
        result = mtr.refresh_token(env, opener, now)
        self.assertTrue(result["ok"])
        self.assertIsNone(result["expires_in_s"])

    def test_huge_expires_in_cleaned(self):
        env = self._make_env()
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "newtoken12345678901234567890",
                                         "expires_in": 11 * 365 * 86400})
        result = mtr.refresh_token(env, opener, now)
        self.assertTrue(result["ok"])
        self.assertIsNone(result["expires_in_s"])

    def test_new_token_with_spaces_rejected(self):
        env = self._make_env()
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "new token with spaces 12345",
                                         "expires_in": 5184000})
        result = mtr.refresh_token(env, opener, now)
        self.assertFalse(result["ok"])
        self.assertNotIn("_new_token", result)
        self.assertNotIn("new_token_masked", result)

    def test_new_token_with_control_rejected(self):
        env = self._make_env()
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "newtoken\x00withnull",
                                         "expires_in": 5184000})
        result = mtr.refresh_token(env, opener, now)
        self.assertFalse(result["ok"])
        self.assertNotIn("_new_token", result)

    def test_new_token_with_nul_rejected(self):
        env = self._make_env()
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "newtoken\x00",
                                         "expires_in": 5184000})
        result = mtr.refresh_token(env, opener, now)
        self.assertFalse(result["ok"])
        self.assertNotIn("_new_token", result)

    def test_wrong_now_type_no_crash(self):
        env = self._make_env()
        env.pop("META_TOKEN_ISSUED_AT", None)
        opener = mock.Mock()
        result = mtr.refresh_token(env, opener, now="2025-01-01")
        self.assertFalse(result["ok"])
        self.assertIn("error", result)
        opener.assert_not_called()

    def test_naive_now_no_crash(self):
        env = self._make_env()
        env.pop("META_TOKEN_ISSUED_AT", None)
        opener = mock.Mock()
        naive = datetime.datetime(2025, 1, 1)
        result = mtr.refresh_token(env, opener, now=naive)
        self.assertFalse(result["ok"])
        self.assertIn("error", result)
        opener.assert_not_called()

    def test_missing_issued_refreshes(self):
        # Documented behavior: missing META_TOKEN_ISSUED_AT refreshes without due check
        env = self._make_env()
        env.pop("META_TOKEN_ISSUED_AT", None)
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        opener = mock.Mock(return_value={"access_token": "newtoken12345678901234567890",
                                         "expires_in": 5184000})
        result = mtr.refresh_token(env, opener, now)
        self.assertTrue(result["ok"])
        self.assertTrue(result["refreshed"])
        opener.assert_called_once()


class TestWriteEnvFile(unittest.TestCase):
    def test_write_success(self):
        result = {"_new_token": "newtoken12345678901234567890",
                  "issued_at": "2025-01-01T00:00:00+00:00"}
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, ".env")
            ret = mtr.write_env_file(result, path)
            self.assertEqual(ret, path)
            with open(path) as f:
                content = f.read()
            self.assertIn("IG_ACCESS_TOKEN=newtoken12345678901234567890", content)
            self.assertIn("META_TOKEN_ISSUED_AT=2025-01-01T00:00:00+00:00", content)
            # Check permissions on non-Windows
            if os.name != "nt":
                self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)

    def test_write_empty_token_rejected(self):
        result = {"_new_token": "", "issued_at": "2025-01-01T00:00:00+00:00"}
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, ".env")
            with self.assertRaises(ValueError):
                mtr.write_env_file(result, path)
            self.assertFalse(os.path.exists(path))

    def test_write_control_token_rejected(self):
        result = {"_new_token": "token\x00withnull",
                  "issued_at": "2025-01-01T00:00:00+00:00"}
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, ".env")
            with self.assertRaises(ValueError):
                mtr.write_env_file(result, path)
            self.assertFalse(os.path.exists(path))

    def test_write_whitespace_token_rejected(self):
        result = {"_new_token": "token with spaces",
                  "issued_at": "2025-01-01T00:00:00+00:00"}
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, ".env")
            with self.assertRaises(ValueError):
                mtr.write_env_file(result, path)
            self.assertFalse(os.path.exists(path))

    def test_write_bidi_token_rejected(self):
        result = {"_new_token": "token\u202Eevil",
                  "issued_at": "2025-01-01T00:00:00+00:00"}
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, ".env")
            with self.assertRaises(ValueError):
                mtr.write_env_file(result, path)
            self.assertFalse(os.path.exists(path))

    def test_write_empty_issued_rejected(self):
        result = {"_new_token": "newtoken12345678901234567890", "issued_at": ""}
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, ".env")
            with self.assertRaises(ValueError):
                mtr.write_env_file(result, path)
            self.assertFalse(os.path.exists(path))

    def test_write_wrong_path_type(self):
        result = {"_new_token": "newtoken12345678901234567890",
                  "issued_at": "2025-01-01T00:00:00+00:00"}
        with self.assertRaises(TypeError):
            mtr.write_env_file(result, 123)

    def test_write_old_file_preserved_on_error(self):
        result = {"_new_token": "", "issued_at": "2025-01-01T00:00:00+00:00"}
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, ".env")
            with open(path, "w") as f:
                f.write("OLD_CONTENT")
            with self.assertRaises(ValueError):
                mtr.write_env_file(result, path)
            with open(path) as f:
                self.assertEqual(f.read(), "OLD_CONTENT")


class TestMain(unittest.TestCase):
    def test_check_and_write_conflict(self):
        self.assertEqual(mtr.main(["--check", "--write-env-file", "/tmp/x"]), 1)


if __name__ == "__main__":
    unittest.main()
```

## Section C: Notes

**Gap 1 — NaN/inf/string/bool/<=0/huge `expires_in`:** `refresh_token` ab `_sanitize_expires_in()` use karta hai jo `math.isfinite` check + type/range validation karta hai. NaN/inf/string/bool/<=0/huge sab `None` ban jaate hain, kabhi NaN/inf return nahi hota. `refresh_due` bhi ab in sab par `ValueError` deta hai (pehle NaN pass ho jata tha).

**Gap 2 — Naya token whitespace/control/NUL:** Naya `access_token` ab `_valid_secret` jaisi sakhti se jaancha jata hai. Whitespace/control/DEL/bidi/zero-width ho toh `ok=False` return hota hai, `_new_token`/`new_token_masked` return hi nahi hote. Yah false-success scenario khatam.

**Gap 3 — `_valid_secret` control/NUL/DEL/bidi:** `_FORBIDDEN_CHARS` set add kiya (C0 control 0–31, DEL 127, U+202E bidi, U+200B/C/D zero-width). Aam ASCII token/app-id/secret aur chhota `"s"` pass karte hain. Behaviour change: pehle `"abc\x00def"` True tha, ab False.

**Gap 4 — Response mein error field + access_token:** Ab agar API response mein `"error"` key maujood ho, `ok=False` return hota hai — chahe `access_token` bhi ho. Token kabhi return nahi hota.

**Gap 5 — `now` galat type / naive:** `refresh_token` ab `now` ko sabse pehle validate karta hai (network call se pehle). Galat type (str/int) ya naive datetime → `ok=False` clean error, opener zero call. `refresh_due` bhi pehle se `ValueError` deta tha, ab `refresh_token` ise catch karke clean error deta hai.

**Gap 6 — `write_env_file` empty/control/whitespace/bidi:** Ab `_valid_secret` strict validation token aur issued_at dono par. Empty/control/whitespace/bidi → `ValueError`, file banti hi nahi (ya purani file preserve rehti hai). Path galat type → `TypeError`. Path empty → `ValueError`.

**Gap 7 — Far-future/far-past `issued_at`:** `refresh_due` ab `OverflowError` catch karta hai datetime arithmetic mein aur `ValueError("issued_at too far in past/future")` deta hai. `"9999-12-31"` ab crash nahi karta. Far-past (`"0001-01-01"`) bhi safely expired result deta hai ya ValueError.

**Gap 8 — Action message accuracy:** `refresh_due` ab `days_to_due == 1` hone par ghante dikhata hai (`"1 ghante baad refresh"`), din nahi. Due logic bilkul unchanged: due tabhi jab `age >= 45 din`, expired aur <24h wale purane vyavhaar barkarar.

**Gap 9 — Missing `META_TOKEN_ISSUED_AT` refresh behavior:** Ye jaan-bujh kar barkarar rakha gaya hai — agar env mein issued_at nahi hai, token refresh ho jata hai bina due check. Caller `meta_token_channels` hamesha issued deta hai, isliye production mein ye path rarely chalta hai. Owner faisla: ise change nahi kiya, sirf note kiya.

**Gap 10 — `--check` + `--write-env-file` conflict:** Ab dono saath aayein toh error print hota hai aur exit code 1. Kuch nahi likha jata.

**NOT VERIFIED:** Ye draft code review ke liye hai, live production mein apply nahi hua. Koi asal Meta API call nahi kiya gaya. Sab tests offline hain (opener mock, network zero).

**Aur gaps jo mile:**
- `write_env_file` mein ab `path` ka type check (`TypeError`) aur empty path check (`ValueError`) add kiya.
- `refresh_token` mein `effective_now` use hota hai taaki validated `now` hi `issued_at` mein jaye (naive datetime kabhi nahi likha jata).
- `refresh_due` mein `expires_at` calculation ab `try/except OverflowError` mein hai — far-future issued_at par clean ValueError.