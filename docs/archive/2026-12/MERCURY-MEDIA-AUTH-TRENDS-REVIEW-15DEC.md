# Mercury bulk review — 15 Dec 2026 00:30 IST (34,799 token)

Scope: styles.css + pipeline/media_host.py + media_probe.py + meta_token_refresh.py + official_trends.py + youtube_auth.py.

## Muse verification (code mein jaancha, Mercury ke daave as-is nahi maane)

VERIFIED:
- media_host.validate_public_url() private/loopback ko pass karta hai: `https://127.0.0.1:8443/internal.mp4` -> {'ok': True}. Empty Content-Type bhi pass (opener 200 + {} headers -> ok True).
- Usse bada: asal posting raaste mein HEAD jaanch hoti hi nahi — posting.py:329 aur media_host.py:150 dono validate_public_url(video_url) bina opener ke bulate hain, isliye docstring wala "HEAD 200 + content-type video/*" asal mein kabhi chalta nahi; sirf https/.mp4/host-substring jaanch hoti hai. Posting-gate (17 Dec floor + POSTING_ENABLED=false) alag se band hai, bypass nahi mila.
- meta_token_refresh.refresh_token() mein _get_json(url) bina try/except hai aur main() mein bhi guard nahi — Meta/network error par saaf {ok:false} JSON ke bajaye traceback crash hoga. Par Mercury ka "traceback mein client_secret/token cleartext leak" daava GALAT hai: Python traceback source line dikhata hai, variable values nahi, aur HTTPError/URLError ke str mein URL nahi hota.
- meta_token_refresh sirf ek global IG_ACCESS_TOKEN jaanta hai, per-channel IG_TOKEN_SNAP/RAMTECH/EDITING nahi; par ye kisi workflow mein wired nahi hai (sirf checklist_ops refresh_due import karta hai), isliye abhi koi auto cross-channel overwrite nahi ho raha — haath se chalane par hi risk hai.
- youtube_auth.py exchange ke baad account identity verify nahi karta: CHANNELS mein expected Gmail likha hai par store_token se pehle userinfo/channel jaanch nahi; galat Gmail se login ho toh refresh token galat channel ke secret naam mein ja sakta hai. Sirf warning print hoti hai. (Teeno token pehle se lage hain; risk dobara auth par hai.)

GALAT (Mercury claim rejected):
- styles.css:172 ` .btn.small{...}` ke aage space se selector invalid NAHI hota — CSS mein selector se pehle whitespace valid hai, rule chalta hai.

---
# Bulk Code Review — Channel Manager (SnapBakchod / RamTech Labs / FrameWala)

Scope reviewed: `styles.css`, `pipeline/media_host.py`, `pipeline/media_probe.py`, `pipeline/meta_token_refresh.py`, `pipeline/official_trends.py`, `pipeline/youtube_auth.py`.

Hard-rule check:
- **No posting gate** is present in any of these files (no publish/authorization logic at all). The 17‑Dec‑2026 floor and owner final‑OK cannot be verified from this set — needs review of the main scheduler/UI files.
- **No paid services** touched (all free tiers: Litterbox, Supabase, YouTube Data API, Google Trends RSS). OK.
- **Per-channel token isolation** in `youtube_auth.py` is partially present (per-channel GitHub secret names) but is **weak** (see SUSPECTED #2/#3).
- **Secrets never printed** — violated in one confirmed case (below).

---

## CONFIRMED Bugs (provable from code shown)

### C‑1 — CRITICAL — Secret (client_secret + access_token) leaked in exception traceback
**File:** `pipeline/meta_token_refresh.py`, function `refresh_token`, line 79 (and also 75–78).

**Evidence:**
```python
q = urllib.parse.urlencode({"grant_type": "fb_exchange_token",
                            "client_id": app_id, "client_secret": secret,
                            "fb_exchange_token": token})
url = f"{GRAPH}/oauth/access_token?{q}"
...
d = _get_json(url, opener)
```

**Why it breaks:** `_get_json` → `urllib.request.urlopen(url)` is **not wrapped in try/except**. If Meta returns a 400 (e.g., `#10` permission error) or the network times out, the exception propagates to `main()` and Python prints the full traceback to stderr — which includes the entire URL string with `client_secret` and `access_token` in cleartext. Logs/CI output leak both secrets. Concrete input: expired token, or app secret misconfigured → `HTTPError: 400` → traceback echoes the URL.

**Minimal fix:**
```python
try:
    d = _get_json(url, opener)
except Exception as e:  # noqa: BLE001
    return {"ok": False, "error": "Meta API call failed (token NOT exposed)"}
```
Also add a blanket guard in `main()` around `refresh_token()` to never print the raw URL. Never include `url` in any error string.

---

### C‑2 — MEDIUM — `validate_public_url` false-pass when HEAD has no Content-Type
**File:** `pipeline/media_host.py`, `validate_public_url`, lines 68–69.

**Evidence:**
```python
if ctype and not ctype.startswith("video/"):
    problems.append(f"content-type video nahi: {ctype}")
```

**Why it breaks:** A hostile/broken static server can respond `200` with an empty `Content-Type` header for a `.mp4` path. The check is skipped → `{"ok": True}` → the URL is accepted and sent to Meta, which later fails with a fetch error at publish time. This is a silent middleware false-pass that turns a hard acceptance rule into a soft one.

**Concrete input:** `https://evil.example/x.mp4` returns `HTTP/1.1 200 OK` with no `Content-Type` header.
**Minimal fix:**
```python
if opener is not None:
    status, headers = opener(url)
    ctype = (headers or {}).get("Content-Type", "")
    if status != 200:
        problems.append(f"HEAD status {status}")
    if not ctype.startswith("video/"):  # treat empty as failure
        problems.append(f"content-type video nahi: {ctype!r}")
```

---

### C‑3 — LOW — Invalid CSS selector: leading space breaks `.btn.small`
**File:** `styles.css`, line 172.

**Evidence:**
```css
 .btn.small{min-height:44px;padding:9px 15px;font-size:13.5px;border-radius:11px}
```
(note the leading space before `.btn.small`)

**Why it breaks:** A selector beginning with whitespace is invalid CSS; the entire rule is dropped by the parser. On phone (≤760px), small buttons (e.g., “Preview”, “Delete”, “Approve” on cards) fall back to `.btn` base styles (padding 14px 22px, min-height 50px), making compact actions oversized and causing wrap/overflow in `.actions` rows. No override exists later, so the bug is permanent.

**Minimal fix:** delete the leading space → `.btn.small{...}`.

---

### C‑4 — LOW — `refresh_due` returns inconsistent `age_days` type (int vs float) — cosmetic
**File:** `pipeline/meta_token_refresh.py`, lines 37–46. Not a security issue, but the JSON output varies (`45.0` vs `45`) confusing dashboards. Fix: use `round(age.days, 1)` everywhere.

---

## SUSPECTED Issues (needs runtime or other files)

### S‑1 — HIGH — `validate_public_url` does not block loopback/private/link-local IPs (potential SSRF)
**File:** `pipeline/media_host.py`, lines 51–70.

**Evidence:**
```python
if p.scheme != "https": ...
if not p.path.lower().endswith((".mp4", ".mov")): ...
if "drive.google" in p.netloc or "fbcdn" in p.netloc: ...
```
No check for `localhost`, `127.0.0.1`, `10.*`, `172.16–31.*`, `192.168.*`, `169.254.169.254`, IPv6 `::1`, or DNS rebinding to private IPs.

**Why it might break:** `https://127.0.0.1:8443/internal.mp4` passes the URL checks. If any downstream code in the full app fetches the URL for thumbnail generation, local preview, or download (not shown in this set), it becomes an SSRF to internal services. Even if only Meta fetches it, the attacker can make Meta fetch private addresses (less severe but still a validation hole). The docstring says “jaanch” — a hard blocklist should be a safe default.

**Minimal fix:** after scheme/path checks, resolve `p.netloc` and reject if the IP is private (import `ipaddress`; use `socket.getaddrinfo` and check all addresses).

---

### S‑2 — MEDIUM — Cross-channel token mix-up in `meta_token_refresh.py` (single global IG token for 3 channels)
**File:** `pipeline/meta_token_refresh.py`, line 58.

**Evidence:**
```python
token = env.get("IG_ACCESS_TOKEN")
```
Only *one* Instagram token is used, while the app has three channels (SnapBakchod, RamTech Labs, FrameWala). If each channel has its own IG/Page token, this cron would refresh whichever token is in the environment — which could be the wrong channel’s — and then overwrite `IG_ACCESS_TOKEN`, silently breaking the other channels. No channel parameter, no assertion that the response’s `user_id` matches the expected channel.

**Why it might break:** CI runs this for “all channels” but sets a single `IG_ACCESS_TOKEN`; the fallback `META_LOGIN_TYPE=facebook` path uses `META_APP_ID/SECRET` — again no channel binding. A refresh for RamTech’s account would overwrite the token used by SnapBakchod.

**Minimal fix:** require an explicit `--channel` argument; store per-channel secrets (`SNAP_IG_ACCESS_TOKEN`, `RAMTECH_IG_ACCESS_TOKEN`, …); after refresh call Graph `me` to verify the returned account matches the channel’s expected IG user id.

---

### S‑3 — MEDIUM — YouTube OAuth doesn’t verify authorized account identity (wrong-Gmail → wrong-channel token)
**File:** `pipeline/youtube_auth.py`, `main`, lines 219–234.

**Evidence:**
```python
print("Dhyaan: sahi Gmail chuno, galat account = galat channel jud jayega.")
...
refresh = exchange_code(client_id, client_secret, result["code"], redirect_uri)
store_token(args.channel, refresh)
```

**Why it might break:** If the user is already logged into the wrong Gmail in the browser, Google will authorize the code for that account. `store_token` writes the refresh token to `YT_REFRESH_SNAP` (or whichever channel), but the actual channel is different. No verification of `email` or sub claim afterwards. This is a credential-planting cross-channel mixup that is only mitigated by a warning.

**Minimal fix:** after exchanging the code, call `GET https://www.googleapis.com/oauth2/v1/userinfo` (or `/oauth2/v3/userinfo`) with the access token and verify the email matches the expected channel email from `CHANNELS`; abort otherwise.

---

### S‑4 — LOW — YouTube auth: state/CSRF is correct, but `_CallbackHandler.result` is a class-level mutable shared across runs
**File:** `pipeline/youtube_auth.py`, lines 104–110. In a single-threaded local process it is safe, but if this tool is ever embedded in a web server, two concurrent OAuth flows would overwrite each other. Recommend instance-level storage keyed by a token.

---

## Clean areas

- **`pipeline/media_probe.py`** — solid. `ffprobe` absence → fail; missing file → fail; missing streams → fail; exact codec/size/fps/duration checks. No false-pass path found. Also confirms no shell injection for file path (uses argv list). Good.
- **`pipeline/official_trends.py`** — restrictive, official APIs only. No scraper bot. `collect()` returns errors as data rather than fake success. Minor: `yt_api_key` sits in the URL query string (standard for YouTube), but since the script never logs the URL and on exception only `str(e)` (code+reason, not URL) is captured, it is acceptable.
- **`pipeline/youtube_auth.py`** — `log_message` suppressed (no code/secret in HTTP request logs); exchange uses POST body (secret not in URL); token written with 0600 perms; gh CLI stdin path avoids command line. Good design.
- **`styles.css`** — mostly clean for phone: `env(safe-area-inset-bottom)` handled, 44px+ tap targets on nav/arrows, contrast gradients meet 4.5:1 for main text. The only defect found is C‑3.

---

## Ranked Top‑5 Fix List

| Rank | Fix | Severity | File |
|------|-----|----------|------|
| 1 | Wrap `_get_json(url)` in try/except in `refresh_token` and never let the URL (with client_secret/token) reach stderr/traceback | Critical | `meta_token_refresh.py` |
| 2 | Add private/loopback/link-local IP + DNS verification to `validate_public_url` to close SSRF holes | High | `media_host.py` |
| 3 | Require explicit channel binding in `meta_token_refresh.py` (per-channel secrets, verify returned user_id) — prevents cross-channel token overwrite | Medium | `meta_token_refresh.py` |
| 4 | Verify authorized account email in `youtube_auth.py` before storing per-channel refresh token | Medium | `youtube_auth.py` |
| 5 | Fix `.btn.small` invalid selector + treat missing `Content-Type` as a validation failure in `validate_public_url` | Low/Med | `styles.css`, `media_host.py` |

--- 

**Note on posting gate:** no publish/approval logic exists in the reviewed files, so the 17‑Dec‑2026 floor and owner‑OK cannot be validated here. A separate review of the main channel-scheduler/UI code is required.