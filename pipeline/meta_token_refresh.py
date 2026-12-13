"""#11 Meta token refresh cron code — 45 din par refresh, token kabhi print nahi.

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
import argparse, datetime, json, os, sys, urllib.parse, urllib.request

GRAPH = "https://graph.facebook.com/v21.0"
REFRESH_AFTER_DAYS = 45     # 60 din ki umar mein 15 din ka buffer
MIN_AGE_HOURS = 24

def refresh_due(issued_at, now=None, expires_in_s=60 * 86400):
    """issued_at: ISO date/datetime ya epoch. -> due hai ya nahi + wajah."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    if isinstance(issued_at, (int, float)):
        issued = datetime.datetime.fromtimestamp(issued_at, datetime.timezone.utc)
    else:
        issued = datetime.datetime.fromisoformat(str(issued_at).replace("Z", "+00:00"))
        if issued.tzinfo is None:
            issued = issued.replace(tzinfo=datetime.timezone.utc)
    age = now - issued
    expires_at = issued + datetime.timedelta(seconds=expires_in_s)
    left = expires_at - now
    if left.total_seconds() <= 0:
        return {"due": False, "expired": True, "age_days": round(age.days, 1),
                "days_left": 0, "action": "token expire — Rishabh dobara login kare"}
    if age.total_seconds() < MIN_AGE_HOURS * 3600:
        return {"due": False, "expired": False, "age_days": round(age.days, 1),
                "days_left": left.days, "action": "24h se chhota token refresh nahi hota"}
    due = age.days >= REFRESH_AFTER_DAYS
    return {"due": due, "expired": False, "age_days": age.days,
            "days_left": left.days,
            "action": "abhi refresh karo" if due else
                      f"{REFRESH_AFTER_DAYS - age.days} din baad refresh"}

def _get_json(url, opener=None):
    if opener is not None:
        return opener(url)
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.loads(r.read())

def refresh_token(env=None, opener=None, now=None):
    """Refresh karo (due ho tabhi, --force alag). Token return mein bhi
    mask hota hai; asal token sirf write_env_file ko milta hai."""
    env = env if env is not None else os.environ
    token = env.get("IG_ACCESS_TOKEN")
    if not token:
        return {"ok": False, "error": "IG_ACCESS_TOKEN env mein nahi — Meta app/token Rishabh ka kaam (#11)"}
    issued = env.get("META_TOKEN_ISSUED_AT")
    if issued:
        status = refresh_due(issued, now)
        if status["expired"] or not status["due"]:
            return {"ok": True, "refreshed": False, **status}
    login = env.get("META_LOGIN_TYPE", "facebook")
    if login == "instagram":
        q = urllib.parse.urlencode({"grant_type": "ig_refresh_token",
                                    "access_token": token})
        url = f"https://graph.instagram.com/refresh_access_token?{q}"
    else:
        app_id, secret = env.get("META_APP_ID"), env.get("META_APP_SECRET")
        if not app_id or not secret:
            return {"ok": False, "error": "META_APP_ID/META_APP_SECRET env mein nahi"}
        q = urllib.parse.urlencode({"grant_type": "fb_exchange_token",
                                    "client_id": app_id, "client_secret": secret,
                                    "fb_exchange_token": token})
        url = f"{GRAPH}/oauth/access_token?{q}"
    d = _get_json(url, opener)
    new = d.get("access_token")
    if not new:
        return {"ok": False, "error": f"Meta ne naya token nahi diya: {str(d)[:160]}"}
    return {"ok": True, "refreshed": True, "login_type": login,
            "expires_in_s": d.get("expires_in"),
            "new_token_masked": new[:4] + "…" + new[-2:],
            "_new_token": new,  # sirf write_env_file ke liye, print kabhi nahi
            "issued_at": (now or datetime.datetime.now(datetime.timezone.utc)).isoformat()}

def write_env_file(result, path):
    """Naya token + issued date env file mein (0600). GitHub Secret isse
    haath se / gh CLI se badlo — token chat/log mein kabhi nahi."""
    if not result.get("_new_token"):
        raise ValueError("naya token hai hi nahi")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(f"IG_ACCESS_TOKEN={result['_new_token']}\n")
        f.write(f"META_TOKEN_ISSUED_AT={result['issued_at']}\n")
    return path

def main(argv=None):
    ap = argparse.ArgumentParser(description="Meta token 45-din refresh")
    ap.add_argument("--check", action="store_true", help="sirf haalat batao")
    ap.add_argument("--write-env-file", metavar="PATH")
    args = ap.parse_args(argv)
    if args.check and os.environ.get("META_TOKEN_ISSUED_AT"):
        print(json.dumps(refresh_due(os.environ["META_TOKEN_ISSUED_AT"]),
                         ensure_ascii=False, indent=2))
        return 0
    result = refresh_token()
    if result.get("refreshed") and args.write_env_file:
        write_env_file(result, args.write_env_file)
        result["written"] = args.write_env_file
    result.pop("_new_token", None)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1

if __name__ == "__main__":
    sys.exit(main())
