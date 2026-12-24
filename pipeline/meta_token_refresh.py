"""
Meta token refresh — 45 din par refresh, token kabhi print nahi.
Sach: Meta long-lived token ~60 din chalta hai. Refresh = wahi token
dobara exchange (Facebook Login: fb_exchange_token + app id/secret;
Instagram Login: ig_refresh_token). Shartein: token kam se kam 24h
purana ho, expire na hua ho — expire ho gaya toh Rishabh ko dobara
login karna padega, code jaadu nahi karega.
Page token long-lived user token se bane toh expiry nahi hoti, par
password/role badle toh toot sakta hai — jaanch phir bhi chalegi.

Run #79 sach: is repo mein koi refresh cron/schedule NAHI hai
(schedule-off niyam). Refresh abhi manual hai:
  python pipeline/meta_token_refresh.py --check
Nightly summary ka `meta_token_status` har channel ka due/expired/
issued-date-missing sach dikhata hai; auto-refresh nahi hota.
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
import tempfile
import threading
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


_WRITE_LOCK = threading.Lock()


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

    # Run79b: poora sequence (temp likho -> fsync -> os.replace)
    # ek lock ke andar; aadhi file kabhi dikhe nahi, do writer takrayen nahi.
    with _WRITE_LOCK:
        directory = os.path.dirname(os.path.abspath(path))
        fd, tmp = tempfile.mkstemp(dir=directory, prefix=".meta-token-")
        try:
            os.fchmod(fd, 0o600) if hasattr(os, "fchmod") else None
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(f"IG_ACCESS_TOKEN={token}\n")
                f.write(f"META_TOKEN_ISSUED_AT={issued_at}\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
            tmp = None
        finally:
            if tmp is not None:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass  # C49:CLEANUP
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
