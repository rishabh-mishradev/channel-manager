# Meta token per-channel refresh draft — 15 Dec 2026

## Gap (asal code se verify)
- Teeno IG token `IG_TOKEN_SNAP/RAMTECH/EDITING` posting/analytics/comment
  engine padhte hain, par `meta_token_refresh.py` sirf ek generic
  `IG_ACCESS_TOKEN` + ek `META_TOKEN_ISSUED_AT` sambhalta hai.
  `checklist_ops.meta_refresh_status` bhi ek hi issued date dekhta hai.
- Matlab teeno token ki umar alag track nahi hoti; kaun sa expire hone
  wala hai pata nahi chalega, refresh karke sahi Secret naam par wapas
  rakhne ka raasta nahi hai.

## Mercury maximum mode ka sach
- Rate limit khulne ke baad do call, dono reasoning_effort=high,
  max_completion_tokens=32000 (helper default, isse zyada nahi):
  1. 32,055 token, reasoning 31,158, finish=length, jawab 0 akshar.
  2. Chhota prompt (6,000 token output seema) phir bhi 31,787 token,
     reasoning 31,431, finish=length, jawab 0 akshar.
- Galtiyan low mode se kam huin ya nahi: **saboot nahi, jawab hi nahi
  aaya.** High reasoning 32k ka saara budget soch mein kha jata hai.
  Kaam ka mode high + zyada max hoga, par woh per-minute output limit
  100k paar karke 429 laata hai (pehle dekha). Beech ka raasta —
  medium reasoning + 32k, ya high + chhote tukde — Rishabh/parent ka
  faisla hai, is lane ne setting nahi badli.
- Neeche ka draft **Muse splice hai, Mercury ka nahi.**

## Draft module: pipeline/meta_token_channels.py (apply nahi)
- `channel_status(env, now)`: teeno channel, token_present bool (value
  kabhi nahi), issued per-channel `META_TOKEN_ISSUED_AT_<CH>` pehle,
  generic fallback source likha hua, due/expired/age/days_left/action.
- `refresh_channel(channel, env, opener, now)`: sirf due par maujooda
  `refresh_token` ko per-channel env bana kar bulata hai; expired/fresh
  par network zero; malformed fail-closed.
- `refresh_all(env, opener, now)`: ek fail ho toh baaki chalte hain;
  summary refreshed/due/expired/errors.
- `write_channel_env_file(result, channel, path)`: sahi naam
  `IG_TOKEN_<CH>` + `META_TOKEN_ISSUED_AT_<CH>`, 0600, symlink refuse.
- `secret_update_plan(results)`: badalne wale GitHub Secret naam, value
  kabhi nahi.

## Test (offline, /tmp splice, asal run)
Probe 17/17 PASS, network zero (injected opener): snap due / ramtech
fresh / editing expired, sirf due refresh (opener 1 call), per-channel
issued generic par jeeta, generic fallback source, malformed
env/channel/issued fail-closed, ek fail par baaki chala, write naam +
0600 + symlink refuse, secret leak scan saaf.

## Patch notes (apply lane ke liye)
1. Module pipeline mein rakho, test file repo style mein badlo.
2. `checklist_ops.meta_refresh_status` ko channel_status par le jao;
   purana generic raasta tab band jab teeno per-channel issued secret
   set ho jayein (Rishabh kadam: teeno META_TOKEN_ISSUED_AT_<CH> secret).
3. Workflow env mein teeno IG_TOKEN_* + teeno issued + META_LOGIN_TYPE;
   refresh ke baad secret_update_plan ke naam gh CLI se badlo, token
   chat/log mein kabhi nahi.
4. Asal Meta refresh NOT VERIFIED (network chalaya nahi).

Apply-ready: haan draft ke roop mein, shart Phase 6 batch ke baad asal
file dobara padh kar splice + poori suite. Asal pipeline apply nahi
kiya, post/deploy/push/network/secrets/migration nahi, taale band.

## Module code

```python
"""Teeno IG channel token ki umar/refresh alag-alag — generic ek-token
raaste ke upar. Token kabhi print/result/error mein nahi."""
import os
from collections.abc import Mapping
from meta_token_refresh import refresh_due, refresh_token, _valid_secret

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
        os.fchmod(fd, 0o600)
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
```

## Probe code

```python
import datetime, json, os, stat, sys
sys.path.insert(0, "/tmp/mtc")
from meta_token_channels import *
NOW = datetime.datetime(2026, 12, 15, tzinfo=datetime.timezone.utc)
TOK = {c: f"IGQVJ{c}secretvalue1234567890" for c in CHANNELS}
env = {f"IG_TOKEN_{c.upper()}": TOK[c] for c in CHANNELS}
env.update({"META_TOKEN_ISSUED_AT_SNAP": "2026-10-20",      # 56d due
            "META_TOKEN_ISSUED_AT_RAMTECH": "2026-12-01",   # 14d fresh
            "META_TOKEN_ISSUED_AT_EDITING": "2026-09-01",   # expired
            "META_LOGIN_TYPE": "instagram"})
fails = []
def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond: fails.append(name)
st = channel_status(env, NOW)
chk("snap due", st["channels"]["snap"]["due"] is True)
chk("ramtech fresh", st["channels"]["ramtech"]["due"] is False and st["channels"]["ramtech"]["ok"])
chk("editing expired", st["channels"]["editing"]["expired"] is True)
chk("token_present bool", st["channels"]["snap"]["token_present"] is True)
calls = []
def opener(url):
    calls.append(url)
    return {"access_token": "IGQVJnewtokenvalue9876543210", "expires_in": 5184000}
allr = refresh_all(env, opener=opener, now=NOW)
chk("sirf due refresh", allr["refreshed"] == ["snap"] and len(calls) == 1)
chk("expired error list", "editing" in allr["expired"])
chk("plan naam", secret_update_plan(allr) == ["IG_TOKEN_SNAP", "META_TOKEN_ISSUED_AT_SNAP"])
blob = json.dumps({k: v for k, v in allr.items() if k != "results"}) + \
       json.dumps(channel_status(env, NOW))
chk("secret leak nahi", all(t not in blob for t in TOK.values()))
# per-channel generic par jeete
env2 = dict(env); env2["META_TOKEN_ISSUED_AT"] = "2026-12-14"
chk("per-channel jeeta", channel_status(env2, NOW)["channels"]["snap"]["due"] is True)
env3 = {f"IG_TOKEN_{c.upper()}": TOK[c] for c in CHANNELS}
env3["META_TOKEN_ISSUED_AT"] = "2026-12-01"
chk("generic fallback source", channel_status(env3, NOW)["channels"]["snap"]["issued_source"] == "generic-fallback")
chk("malformed env", channel_status("x", NOW)["ok"] is False)
chk("galat channel", refresh_channel("nope", env, opener, NOW)["ok"] is False)
env4 = dict(env); env4["META_TOKEN_ISSUED_AT_SNAP"] = "garbage"
chk("malformed issued fail-closed", channel_status(env4, NOW)["channels"]["snap"]["ok"] is False)
# ek fail baaki chale: snap+ramtech due, opener snap par fail
env5 = dict(env); env5["META_TOKEN_ISSUED_AT_RAMTECH"] = "2026-10-20"
def opener2(url):
    if TOK["snap"] in url: raise RuntimeError("boom")
    return {"access_token": "IGQVJnewtokenvalue9876543210", "expires_in": 5184000}
r5 = refresh_all(env5, opener=opener2, now=NOW)
chk("ek fail baaki chala", r5["refreshed"] == ["ramtech"] and "snap" in r5["errors"])
p = "/tmp/mtc/out.env"
write_channel_env_file(allr["results"]["snap"], "snap", p)
body = open(p).read()
chk("write naam", body.startswith("IG_TOKEN_SNAP=") and "META_TOKEN_ISSUED_AT_SNAP=" in body)
chk("write 0600", stat.S_IMODE(os.stat(p).st_mode) == 0o600)
os.symlink(p, "/tmp/mtc/link.env")
try:
    write_channel_env_file(allr["results"]["snap"], "snap", "/tmp/mtc/link.env"); chk("symlink refuse", False)
except ValueError:
    chk("symlink refuse", True)
print("FAILURES", fails)
sys.exit(1 if fails else 0)
```
