"""Teeno IG channel token ki umar/refresh alag-alag — generic ek-token
raaste ke upar. Token kabhi print/result/error mein nahi."""
import os
import tempfile
from collections.abc import Mapping
from datetime import datetime

try:
    from meta_token_refresh import refresh_due, refresh_token, _valid_secret
except ImportError:  # package import
    from pipeline.meta_token_refresh import (refresh_due, refresh_token,
                                           _valid_secret)

CHANNELS = ("snap", "ramtech", "editing")

_MISSING = object()


def _ch(channel):
    if not isinstance(channel, str) or channel not in CHANNELS:
        return None
    return channel


def _env_get(env, key):
    """Safe env.get that never raises."""
    try:
        return env.get(key)
    except Exception:
        return _MISSING


def _issued(env, channel):
    per = _env_get(env, f"META_TOKEN_ISSUED_AT_{channel.upper()}")
    if per is _MISSING:
        return _MISSING, None
    if per is not None:
        return per, "per-channel"
    gen = _env_get(env, "META_TOKEN_ISSUED_AT")
    if gen is _MISSING:
        return _MISSING, None
    if gen is not None:
        return gen, "generic-fallback"
    return None, None


def _valid_issued(issued):
    """Validate issued_at as a parseable ISO date/datetime string."""
    if isinstance(issued, bool) or not isinstance(issued, str):
        return False
    if not _valid_secret(issued):
        return False
    s = issued.strip()
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        datetime.fromisoformat(s)
    except (ValueError, TypeError):
        return False
    return True


def channel_status(env=None, now=None):
    if env is None:
        env = os.environ
    if not isinstance(env, Mapping):
        return {"ok": False, "error": "env malformed", "channels": {}}
    out = {}
    valid_tokens = {}
    for ch in CHANNELS:
        token = _env_get(env, f"IG_TOKEN_{ch.upper()}")
        present = _valid_secret(token) if token is not _MISSING else False
        issued, source = _issued(env, ch)
        row = {"channel": ch, "token_present": present,
               "issued_source": source, "due": False, "expired": False,
               "age_days": None, "days_left": None, "ok": False,
               "action": "", "error": None}
        if token is _MISSING:
            row["error"] = "env access failed"
            row["action"] = "env jaancho"
        elif not present:
            row["error"] = f"IG_TOKEN_{ch.upper()} missing/invalid"
            row["action"] = "GitHub Secret jaancho"
        elif issued is _MISSING:
            row["error"] = "env access failed"
            row["action"] = "env jaancho"
        elif issued is None:
            row["error"] = f"META_TOKEN_ISSUED_AT_{ch.upper()} missing"
            row["action"] = "issued date secret set karo, umar pata nahi"
        elif not _valid_issued(issued):
            row["error"] = "issued date invalid"
            row["action"] = "issued date sudhaaro"
        else:
            try:
                st = refresh_due(issued, now)
                row.update(due=st["due"], expired=st["expired"],
                           age_days=st["age_days"], days_left=st["days_left"],
                           action=st["action"])
                if st["expired"]:
                    row["error"] = "token expired"
                    row["action"] = "owner re-login karo"
                else:
                    row["ok"] = True
            except Exception:
                row["error"] = "issued date invalid"
                row["action"] = "issued date sudhaaro"
        # Collect every present valid token regardless of row ok — so an
        # expired/misconfigured channel sharing a token is still flagged.
        if token is not _MISSING and _valid_secret(token):
            valid_tokens.setdefault(token, []).append(ch)
        out[ch] = row
    for token, channels in valid_tokens.items():
        if len(channels) > 1:
            for ch in channels:
                out[ch]["ok"] = False
                out[ch]["error"] = "duplicate token across channels"
                out[ch]["action"] = "token alag-alag set karo"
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
        # due/expired barkarar: expired ab ok=False hai, par refresh_all
        # ki expired/due suchi inhi field se banti hai (purana behaviour).
        return {"ok": False, "channel": ch, "refreshed": False,
                "due": st["due"], "expired": st["expired"],
                "error": st["error"], "action": st["action"]}
    if st["expired"] or not st["due"]:
        return {"ok": True, "channel": ch, "refreshed": False, **st}
    issued, source = _issued(env, ch)
    if issued is _MISSING:
        return {"ok": False, "channel": ch, "refreshed": False,
                "error": "env access failed", "action": "env jaancho"}
    token = _env_get(env, f"IG_TOKEN_{ch.upper()}")
    if token is _MISSING or not _valid_secret(token):
        return {"ok": False, "channel": ch, "refreshed": False,
                "error": "env access failed", "action": "env jaancho"}
    sub = {"IG_ACCESS_TOKEN": token, "META_TOKEN_ISSUED_AT": issued}
    for k in ("META_LOGIN_TYPE", "META_APP_ID", "META_APP_SECRET"):
        v = _env_get(env, k)
        if v is not _MISSING and v is not None:
            sub[k] = v
    try:
        r = refresh_token(sub, opener=opener, now=now)
    except Exception:
        return {"ok": False, "channel": ch, "refreshed": False,
                "error": "refresh fail", "action": "refresh dobara try karo"}
    if not isinstance(r, dict) or not r.get("ok"):
        return {"ok": False, "channel": ch, "refreshed": False,
                "error": "refresh fail", "action": "refresh dobara try karo"}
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
    if not isinstance(result, dict):
        raise ValueError("result must be a dict")
    if result.get("channel") != ch:
        raise ValueError("channel mismatch")
    if result.get("ok") is not True:
        raise ValueError("result not ok")
    if result.get("refreshed") is not True:
        raise ValueError("result not refreshed")
    if "_new_token" not in result or "issued_at" not in result:
        raise ValueError("missing token or issued_at")
    token, issued = result["_new_token"], result["issued_at"]
    if not _valid_secret(token) or not _valid_issued(issued):
        raise ValueError("token/issued_at invalid")
    if not isinstance(path, (str, bytes)):
        raise ValueError("path invalid")
    if isinstance(path, bytes):
        path = os.fsdecode(path)
    if os.path.isdir(path):
        raise ValueError("path must not be a directory")
    if os.path.islink(path):
        raise ValueError("path must not be a symlink")
    if os.path.exists(path):
        st = os.stat(path)
        if st.st_nlink > 1:
            raise ValueError("path must not be hardlinked")
    dirname = os.path.dirname(os.path.abspath(path))
    fd, tmp_path = tempfile.mkstemp(dir=dirname, prefix=".ig_token_",
                                     suffix=".tmp")
    try:
        if hasattr(os, "fchmod"):
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(f"IG_TOKEN_{ch.upper()}={token}\n")
            f.write(f"META_TOKEN_ISSUED_AT_{ch.upper()}={issued}\n")
            f.flush()
            if hasattr(os, "fsync"):
                os.fsync(f.fileno())
        os.rename(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass  # C49:CLEANUP
        raise
    return path


def secret_update_plan(results):
    names = []
    if isinstance(results, dict):
        items = results.get("results", results)
        if isinstance(items, dict):
            for ch in CHANNELS:
                r = items.get(ch)
                if isinstance(r, dict) and r.get("refreshed") is True:
                    ch_field = r.get("channel")
                    if ch_field is not None and ch_field != ch:
                        continue
                    names.append(f"IG_TOKEN_{ch.upper()}")
                    names.append(f"META_TOKEN_ISSUED_AT_{ch.upper()}")
    return names


def summary_status(env=None, now=None, opener=None):
    """C39: nightly summary ka ek pakka raasta — warning/refresh sach.

    - warning_15d: refresh-due se 15 din pehle (days_left<=30,
      kyunki due expiry se 15 din pehle padta hai), expired/due par,
      AUR jab umar pata
      hi nahi (token/issued missing-invalid, duplicate) tab bhi —
      "pata nahi" chup-chaap theek nahi mana jayega.
    - refresh sirf META_TOKEN_REFRESH_ENABLED=true (auto-opt-in) par;
      warna manual, koi network call nahi. Workflow default false hai.
    - Summary mein token value kabhi nahi — sirf secret NAAM
      (secret_update_names), badalna haath se gh CLI se hota hai.
    - live_verified hamesha False yahan se: asal token umar aur
      secret-write live jaanch bina NOT VERIFIED hai, code daava
      nahi karega.
    """
    if env is None:
        env = os.environ
    if not isinstance(env, Mapping):
        env = {}
    st = channel_status(env, now)
    channels = {}
    for ch, row in (st.get("channels") or {}).items():
        if not isinstance(row, dict):
            continue
        dl = row.get("days_left")
        channels[str(ch)] = {
            k: row.get(k) for k in (
                "token_present", "due", "expired", "ok", "error",
                "action", "age_days", "days_left", "issued_source")}
        channels[str(ch)]["warning_15d"] = bool(
            row.get("expired") or row.get("due")
            or row.get("ok") is not True
            or (isinstance(dl, (int, float))
                and not isinstance(dl, bool) and dl <= 30))
    auto = str(_env_get(env, "META_TOKEN_REFRESH_ENABLED") or ""
               ).strip().lower() == "true" \
        if _env_get(env, "META_TOKEN_REFRESH_ENABLED") is not _MISSING \
        else False
    out = {"meta_token_status": {
        "ok": st.get("ok") is True,
        "refresh_mode": "auto-opt-in" if auto else "manual",
        "secret_write": "manual-gh-cli",
        "live_verified": False,
        "live_note": "NOT VERIFIED (live): asal token umar aur "
                     "GitHub Secret badlaav repo/code se pakka nahi; "
                     "owner jaanch par hi pakka hoga",
        "channels": channels}}
    if auto:
        ref = refresh_all(env, opener=opener, now=now)
        out["meta_token_refresh"] = {
            "ok": ref.get("ok") is True,
            "refreshed": ref.get("refreshed"),
            "due": ref.get("due"),
            "expired": ref.get("expired"),
            "secret_update_names": secret_update_plan(ref)}
    return out
