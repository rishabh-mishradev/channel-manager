"""Teeno IG channel token ki umar/refresh alag-alag — generic ek-token
raaste ke upar. Token kabhi print/result/error mein nahi."""
import os
from collections.abc import Mapping
try:
    from meta_token_refresh import refresh_due, refresh_token, _valid_secret
except ImportError:  # package import
    from pipeline.meta_token_refresh import (refresh_due, refresh_token,
                                           _valid_secret)

CHANNELS = ("snap", "ramtech", "editing")

def _ch(channel):
    if not isinstance(channel, str) or channel not in CHANNELS:
        return None
    return channel

def _issued(env, channel):
    per = env.get(f"META_TOKEN_ISSUED_AT_{channel.upper()}")
    if per is not None:
        return per, "per-channel"
    gen = env.get("META_TOKEN_ISSUED_AT")
    if gen is not None:
        return gen, "generic-fallback"
    return None, None

def channel_status(env=None, now=None):
    if env is None:
        env = os.environ
    if not isinstance(env, Mapping):
        return {"ok": False, "error": "env malformed", "channels": {}}
    out = {}
    for ch in CHANNELS:
        token = env.get(f"IG_TOKEN_{ch.upper()}")
        present = _valid_secret(token)
        issued, source = _issued(env, ch)
        row = {"channel": ch, "token_present": present,
               "issued_source": source, "due": False, "expired": False,
               "age_days": None, "days_left": None, "ok": False,
               "action": "", "error": None}
        if not present:
            row["error"] = f"IG_TOKEN_{ch.upper()} missing/invalid"
            row["action"] = "GitHub Secret jaancho"
        elif issued is None:
            row["error"] = f"META_TOKEN_ISSUED_AT_{ch.upper()} missing"
            row["action"] = "issued date secret set karo, umar pata nahi"
        elif not _valid_secret(issued):
            row["error"] = "issued date invalid"
            row["action"] = "issued date sudhaaro"
        else:
            try:
                st = refresh_due(issued, now)
                row.update(due=st["due"], expired=st["expired"],
                           age_days=st["age_days"], days_left=st["days_left"],
                           action=st["action"], ok=True)
            except Exception:
                row["error"] = "issued date invalid"
                row["action"] = "issued date sudhaaro"
        out[ch] = row
    return {"ok": all(r["ok"] for r in out.values()), "channels": out}

def refresh_channel(channel, env=None, opener=None, now=None):
    ch = _ch(channel)
    if ch is None:
        return {"ok": False, "error": "channel galat"}
    if env is None:
        env = os.environ
    if not isinstance(env, Mapping):
        return {"ok": False, "channel": ch, "error": "env malformed"}
    st = channel_status(env, now)["channels"][ch]
    if not st["ok"]:
        return {"ok": False, "channel": ch, "refreshed": False,
                "error": st["error"], "action": st["action"]}
    if st["expired"] or not st["due"]:
        return {"ok": True, "channel": ch, "refreshed": False, **st}
    issued, source = _issued(env, ch)
    sub = {"IG_ACCESS_TOKEN": env.get(f"IG_TOKEN_{ch.upper()}"),
           "META_TOKEN_ISSUED_AT": issued}
    for k in ("META_LOGIN_TYPE", "META_APP_ID", "META_APP_SECRET"):
        if env.get(k) is not None:
            sub[k] = env.get(k)
    try:
        r = refresh_token(sub, opener=opener, now=now)
    except Exception:
        return {"ok": False, "channel": ch, "refreshed": False,
                "error": "refresh fail"}
    if not isinstance(r, dict) or not r.get("ok"):
        return {"ok": False, "channel": ch, "refreshed": False,
                "error": (r or {}).get("error", "refresh fail")}
    return {"channel": ch, "issued_source": source, **r}

def refresh_all(env=None, opener=None, now=None):
    results, refreshed, due, expired, errors = {}, [], [], [], {}
    for ch in CHANNELS:
        r = refresh_channel(ch, env=env, opener=opener, now=now)
        results[ch] = r
        if r.get("refreshed"):
            refreshed.append(ch)
        if r.get("due"):
            due.append(ch)
        if r.get("expired"):
            expired.append(ch)
        if not r.get("ok"):
            errors[ch] = r.get("error", "fail")
    return {"ok": not errors, "refreshed": refreshed, "due": due,
            "expired": expired, "errors": errors, "results": results}

def write_channel_env_file(result, channel, path):
    ch = _ch(channel)
    if ch is None:
        raise ValueError("channel galat")
    if not isinstance(result, dict) or "_new_token" not in result \
            or "issued_at" not in result:
        raise ValueError("missing token or issued_at")
    token, issued = result["_new_token"], result["issued_at"]
    if not _valid_secret(token) or not _valid_secret(issued):
        raise ValueError("token/issued_at invalid")
    if os.path.islink(path):
        raise ValueError("path must not be a symlink")
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(path, flags, 0o600)
    try:
        os.fchmod(fd, 0o600) if hasattr(os, "fchmod") else None
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(f"IG_TOKEN_{ch.upper()}={token}\n")
            f.write(f"META_TOKEN_ISSUED_AT_{ch.upper()}={issued}\n")
    except Exception:
        try:
            os.close(fd)
        except OSError:
            pass
        raise
    return path

def secret_update_plan(results):
    names = []
    if isinstance(results, dict):
        items = results.get("results", results)
        if isinstance(items, dict):
            for ch in CHANNELS:
                r = items.get(ch)
                if isinstance(r, dict) and r.get("refreshed"):
                    names.append(f"IG_TOKEN_{ch.upper()}")
                    names.append(f"META_TOKEN_ISSUED_AT_{ch.upper()}")
    return names
