# Mercury Defect4 — meta_token_refresh.py gate (15 Dec 2026, 07:10 IST jaanch)

Gap: refresh_due bool/NaN/huge epoch, galat string crash, future date ko
"<24h" batana, age.days truncation; _get_json redirect follow (token query
mein leak), bina cap read, exception mein token/secret-wala URL, koi bhi
host; refresh_token unknown login type par chup-chaap facebook, error mein
str(d) se secret echo, chhota token mask se lagbhag pura leak, malformed
expires_in pass, opener exception propagate; write_env_file symlink follow,
purani file 0644 hi rehna, token/issued newline se env injection;
main --check bina META_TOKEN_ISSUED_AT ke asal refresh/network kar deta tha.

Mercury rounds: pehla draft 13,942 token — probe 68/69 (non-str URL par
AttributeError). Micro round 4,321 token interface tod gaya (opener callable
ki jagah OpenerDirector maanga, `from e` chain leak) — reject. Muse ki
2 chhoti safai (URL type/whitespace/backslash guard, read cap+1 oversize
error) ke baad probe 69/69 PASS. Kul 18,263 token.

Probe (candidate module import, stub opener, network zero): 24h/45d/60d
boundary, fractional age, future date, bool/NaN/inf/huge/galat issued,
naive now, malformed expires; https+exact graph host hi, http/evil/
userinfo/port/fragment/file/non-str pre-network block; refresh happy/mask,
blank/CRLF token, unknown login, galat issued, non-dict/short/secret-echo
response, opener raise generic, malformed expires_in; env-file 0600,
purani file tightened, symlink refuse, newline injection block;
--check bina date network nahi, galat date par traceback nahi.

Apply notes: neeche ka block pipeline/meta_token_refresh.py ki poori jagah
(interface wahi). Asal pipeline mein apply abhi NAHI. Kuch post nahi hua,
posting taale band.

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

    age = now - issued
    expires_at = issued + datetime.timedelta(seconds=expires_in_s)
    left = expires_at - now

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
    return {"due": due, "expired": False, "age_days": age_days,
            "days_left": left.days,
            "action": "abhi refresh karo" if due else
                      f"{REFRESH_AFTER_DAYS - age.days} din baad refresh"}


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
    """Return True if value is a non-empty string with no whitespace."""
    if not isinstance(value, str):
        return False
    if value != value.strip():
        return False
    if not value:
        return False
    if any(c.isspace() for c in value):
        return False
    return True


def refresh_token(env=None, opener=None, now=None):
    """Refresh karo (due ho tabhi, --force alag). Token return mein bhi
    mask hota hai; asal token sirf write_env_file ko milta hai."""
    if env is None:
        env = os.environ
    if not isinstance(env, Mapping):
        raise TypeError("env must be a mapping")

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

    new = d.get("access_token")
    if not isinstance(new, str) or len(new) < 20:
        return {"ok": False, "error": "Meta ne naya token nahi diya (invalid)"}

    # Sanitize expires_in
    expires_in = d.get("expires_in")
    if expires_in is None:
        expires_in_clean = None
    elif isinstance(expires_in, bool) or not isinstance(expires_in, (int, float)):
        expires_in_clean = None
    elif expires_in <= 0 or expires_in > MAX_EXPIRES_IN_S:
        expires_in_clean = None
    else:
        expires_in_clean = expires_in

    # Mask token safely
    if len(new) >= 10:
        masked = new[:4] + "…" + new[-2:]
    else:
        masked = "********"

    return {"ok": True, "refreshed": True, "login_type": login,
            "expires_in_s": expires_in_clean,
            "new_token_masked": masked,
            "_new_token": new,
            "issued_at": (now or datetime.datetime.now(datetime.timezone.utc)).isoformat()}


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
    if any(c.isspace() for c in token) or any(c.isspace() for c in issued_at):
        raise ValueError("token/issued_at must not contain whitespace")

    if os.path.islink(path):
        raise ValueError("path must not be a symlink")

    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW

    fd = os.open(path, flags, 0o600)
    try:
        os.fchmod(fd, 0o600)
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
