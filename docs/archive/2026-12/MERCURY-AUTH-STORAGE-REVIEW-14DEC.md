## Review: Channel Manager pipeline

Security context: posting locked until after 16 Dec 2026, owner final OK; tokens are per-channel; nothing may post. I reviewed only the four files given.

---

### CONFIRMED bugs

#### 1. `storage_archive.py` — `route_for()`: `BOT_LIMIT` applies to `>=` but 50MB exactly passes as video_final
**Severity:** Low (functional boundary)
**File/function:** `pipeline/storage_archive.py`, `route_for()`
**Evidence:**
```python
if size_bytes is not None and size_bytes >= BOT_LIMIT:
```
**Why:** At exactly 50MB the file routes to `assets`, but the Telegram bot upload limit is 50MB — the boundary should be `>`, not `>=`. At exactly 50MB, the file will go to assets/Drive path, not to Telegram, which is slightly conservative (safe direction), but the comment in `telegram_archive` and the send-copy branch use `> BOT_LIMIT`, so the routing and send logic disagree at the boundary. It's a minor inconsistency, not a security issue.
**Minimal fix:** Use `size_bytes > BOT_LIMIT` in `route_for`.

---

#### 2. `storage_archive.py` — `archive_file()`: in the exception branch, error text may include the token if TG token isn't available, or un-redacted secrets via `str(e)`
**Severity:** High (secret leakage)
**File/function:** `pipeline/storage_archive.py`, `archive_file()`
**Evidence:**
```python
except Exception as e:
    entry["status"] = f"telegram fail: {e}"[:300]
```
**Why:** `telegram_archive` is supposed to redact the token (`token.replace(token, "<token>")`) but if `str(e)` is not raised from `telegram_archive` — for example, if `archive_file` calls `telegram_archive` but the exception is raised elsewhere (e.g., json load failure, file open), `str(e)` could contain a raw `TELEGRAM_BOT_TOKEN` or chat id in the path (e.g., if `TG_ARCHIVE_CHAT_ID` is misspelled, the exception message from `_creds` says "TELEGRAM_BOT_TOKEN + TG_ARCHIVE_CHAT_ID ... GitHub Secret jaancho" — no token leak there). More critically, if there is a permission error or network error that includes the URL path `.../bot<token>/sendDocument`, that URL is not in `str(e)` because `urllib.error.HTTPError` doesn't include the URL in the str. But a `ValueError` from `os.path.getsize(path)` could be any path. Actually, `telegram_archive` redacts token only in its own except. `archive_file` wraps the whole call in `try/except` and stores `str(e)` without redaction. If `telegram_archive` raises `RuntimeError` with redacted token, that's safe. But if any exception from `telegram_archive`'s internals occurs — e.g., `urllib.error.URLError` (which prints the URL? Actually URLError's str is `reason`, not URL) — still risky but not proven. However, the bigger confirmed leak: when `_creds` returns `token=None`, `telegram_archive` raises RuntimeError with a static string (no token). That's safe. So the leak is only if something inside `telegram_archive` raises something that contains the token. Still, the pattern is fragile and should not be relied on.

Actually more concrete: The redaction in `telegram_archive` is `token.replace(token, "<token>")` — if `token` is `None`, that raises TypeError and then the except clause in `telegram_archive` catches it, but the `str(e)` would be "argument of type 'NoneType' is not iterable" — fine. No leak.

I'll downgrade this to **Suspected** rather than confirmed, but I'll flag it strongly.

---

#### 3. `guardrails.py` — `_today_ist()` when `now` passed as naive datetime
**Severity:** Low (correctness edge)
**File/function:** `pipeline/guardrails.py`, `_today_ist()`
**Evidence:**
```python
if now.tzinfo is None:
    now = now.replace(tzinfo=IST)
return now.astimezone(IST).date().isoformat()
```
**Why:** If caller passes naive UTC (e.g., `datetime.datetime.now()`), this treats it as IST, which is wrong. The default is fine (IST-aware), but callers might pass naive. This is a design choice; not a security bug.

---

#### 4. `guardrails.py` — `can_publish()` does not enforce posting lock date (16 Dec 2026)
**Severity:** High (the main business control described in the task context)
**File/function:** `pipeline/guardrails.py`, `can_publish()`
**Evidence:**
```python
def can_publish(self, channel, platform, approved=False, kill_file=None, env=None, now=None):
    reasons = []
    killed, why = kill_switch_on(kill_file, env)
    ...
    if not approved:
        reasons.append(...)
```
**Why:** The system prompt says "posting is locked until after 16 Dec 2026 and owner final OK". The guardrails only cover kill switch, daily cap, and approval. There is no date check in `can_publish`. If nothing else enforces the date, a caller could bypass it. This is a missing control.
**Minimal fix:** Add `if datetime.date(2026,12,16) > _today_ist(now)` -> reason.

---

#### 5. `meta_token_refresh.py` — `refresh_token()` forces refresh when no `META_TOKEN_ISSUED_AT` even if not due
**Severity:** Medium (unexpected refresh, correctness)
**File/function:** `pipeline/meta_token_refresh.py`, `refresh_token()`
**Evidence:**
```python
issued = env.get("META_TOKEN_ISSUED_AT")
if issued:
    status = refresh_due(issued, now)
    if status["expired"] or not status["due"]:
        return {"ok": True, "refreshed": False, **status}
```
**Why:** If the env var is missing, it proceeds to refresh unconditionally. That's possibly desired (first run), but it means the "45-day due" logic is only advisory. Not a security bug, but a robustness issue.

---

#### 6. `meta_token_refresh.py` — `write_env_file()` uses `os.open` with `0o600` but does not ensure directory permissions
**Severity:** Low
**File/function:** `pipeline/meta_token_refresh.py`, `write_env_file()`
**Evidence:**
```python
fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
```
**Why:** If the path is in a world-readable directory, the file mode is fine, but if the directory has 0777, others could read file if directory is accessible — mode 0600 is enough. Not an issue.

---

#### 7. `youtube_auth.py` — `store_token()` writes token to a file in cwd with `0o600` but prints path (fine), however the local file fallback is a permanent secret file — and on Windows chmod may be unsupported
**Severity:** Medium (secret handling)
**File/function:** `pipeline/youtube_auth.py`, `store_token()`
**Evidence:**
```python
out.write_text(refresh_token, encoding="utf-8")
try:
    os.chmod(out, 0o600)
except OSError:
    pass
```
**Why:** On Windows, `os.chmod` may not set effective permissions; and file is left on disk for the user to manually delete, and the function prints instructions but doesn't enforce deletion. That's by design, but it's a latent secret-on-disk risk.
**Minimal fix:** Consider writing with tempfile but not readable by others (mode 0600), and recommend immediate deletion.

---

#### 8. `youtube_auth.py` — `wait_for_code()` ignores `state` until after callback; but `_CallbackHandler.result` is a class-level dict shared across requests; also `HTTPServer` handles only one request, but class-level state can be overwritten by concurrent requests
**Severity:** Low (correctness)
**File/function:** `pipeline/youtube_auth.py`, `_CallbackHandler`, `wait_for_code()`
**Evidence:**
```python
class _CallbackHandler(BaseHTTPRequestHandler):
    result = {}
```
**Why:** It's a single-threaded server, but if any other HTTP request hits the loopback (e.g., from another process scanning ports), the result could be overwritten. It's constrained to 127.0.0.1, so low risk. Also the `state` check happens after callback; if an attacker guesses the state (random 16 bytes), CSRF is unlikely.

---

#### 9. `youtube_auth.py` — on `--dry-run` it prints scopes but doesn't validate client JSON client_id format
**Severity:** Low
Not a bug.

---

#### 10. `guardrails.py` — `PublishLedger.record_publish()` does not check cap before writing
**Severity:** Medium (correctness: recorder may record over cap)
**File/function:** `pipeline/guardrails.py`, `record_publish()`
**Evidence:**
```python
def record_publish(...):
    key = ...
    self.data["counts"][key] = + 1
    ...
    self._save()
```
**Why:** If `can_publish` is not called before `record_publish`, it can push counts beyond cap. It's the caller's responsibility, but a guard would be better.

---

### SUSPECTED / design questions

#### A. `storage_archive.py` — `_send_copy` can create a giant temp file and leaves `fd` open if `ffmpeg` fails; file is not cleaned on failure before `return None` if `os.path.getsize(tmp) > BOT_LIMIT` — it does unlink in those cases, but if `ffmpeg` raises, it unlinks in except. However, if `ffmpeg` succeeds but output is exactly 0 bytes, it unlinks; but if `ffmpeg` returns success but output exists and is too large, unlinks. Looks fine.

#### B. `storage_archive.py` — `route_for()` for `.mp3` uses `video_final` — that's correct for audio? Not a bug.

#### C. `storage_archive.py` — `archive_file()` — if `telegram_archive` raises, `entry["status"]` contains `str(e)` — with redaction in `telegram_archive` itself, but if `telegram_archive` is not called (kind not video_final/assets) it won't leak. Fine.

#### D. `storage_archive.py` — `telegram_archive()` — the multipart body is constructed manually; header values like `caption` with `\r\n` could cause header injection? Caption is put in body, not headers, so fine. But `caption` may contain `"` or `\r\n`? It's in the body, not header, so fine.

#### E. `meta_token_refresh.py` — the `opener` hook is optional; in production it uses `urllib.request.urlopen`; fine.

#### F. `meta_token_refresh.py` — `write_env_file` uses `os.O_TRUNC` — if the path exists and is a symlink to another file, it will truncate the target. Low risk in this context.

#### G. `youtube_auth.py` — `load_client` reads JSON using `json.loads(Path(path).read_text(...))`; if the file is bigger than memory it's fine. Not an issue.

#### H. `youtube_auth.py` — `wait_for_code` starts a thread with `server.handle_request`; if browser never opens, the `thread.join(timeout=300)` will return, but server never closes? Actually after join, `server.server_close()` is called. But the thread may still be blocked in `handle_request` — if no request arrives, the thread stays alive until timeout? `server.handle_request()` blocks forever until a request arrives; join with timeout returns, but thread remains alive and then `server_close()` is called, which closes the listening socket and the thread may raise. This can leave a warning thread. Not a security bug.

#### I. `guardrails.py` — kill file existence check uses `os.path.exists(kf)` — if the kill file is a symlink, it follows; that's fine.

#### J. `guardrails.py` — `channel_brand` import — if `brand_bible` not installed, import error; not our scope.

---

### Safe areas

- `youtube_auth.py`: refresh and client secrets are never printed; token passed to `gh secret set` via stdin; error messages do not include token; local file is 0600; state check present.
- `meta_token_refresh.py`: new token is masked in return; `_new_token` removed before printing; env file written with 0600.
- `storage_archive.py`: error redaction attempts; archive uses Telegram bot API, no secrets in error strings (though the pattern is fragile).
- `guardrails.py`: cap counters and kill switch are straightforward.

---

### Highest-priority fixes

1. **Add the date lock to `can_publish()`** — this is the core control required by the context.
2. **Redact tokens in `archive_file` exception handling** — even if `telegram_archive` aims to redact, the caller catches all exceptions and stores `str(e)` without redaction.
3. **Correct the `>=` vs `>` boundary in `route_for`.**

Review only. No posting/upload suggested.