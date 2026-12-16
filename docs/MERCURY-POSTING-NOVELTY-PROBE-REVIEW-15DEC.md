# Mercury review — posting/novelty/media_probe (15 Dec 00:55 IST, 17,480 token)

Verified by Muse: posting_gate delegates to channel_manifest.posting_allowed which enforces final-OK + 17 Dec floor max(env) — no bypass, delegation only. _request() has no URLError/HTTPError handling (crash path). ig_post_reel_resumable reads whole video into RAM. validate_public_url is called before gate but with opener=None, so no network in blocked/dry-run path — Mercury network claim does not hold as called.

# Code Review: Channel Manager posting pipeline

I reviewed the three files as shown. Below are findings ranked by severity, with line citations. I did not invent behavior from `channel_manifest` or `media_host` — those are out of scope, but their role is called out where the shown code depends on them.

---

## Findings

### 1. HIGH — Hard posting gate is not enforced anywhere in these files; everything delegates to an unseen module
**`pipeline/posting.py:29-33`, `201-214`, `330-340`, `382-391`**

- `posting_gate()` is a thin wrapper:
  ```python
  def posting_gate(today=None, state=None):
      import channel_manifest
      return channel_manifest.posting_allowed(today=today, state=state)
  ```
- No check of `POSTING_ENABLED`, `POSTING_NOT_BEFORE`, or any “final-OK” token appears anywhere in this file. The docstring (lines 6-8) claims those are the two locks, but the code never reads those env vars. All enforcement is inside `channel_manifest.posting_allowed`.
- If that module is misconfigured, returns `ok=True` by default, or is swapped for a permissive version, the gate collapses silently. The `_pending_block()` pre-check (lines 36-46) only consults `channel_manifest.destinations()`, which is a different, non-date channel.
- **Action required**: the manifest must be reviewed as the single security boundary. Nothing in these files can independently block a post.

### 2. HIGH — Network failures in `_request()` are unhandled → crash/crash paths
**`pipeline/posting.py:54-63`**

```python
def _request(url, data=None, headers=None, method=None):
    ...
    with urllib.request.urlopen(req, timeout=120) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}
```

- `urlopen` raises `urllib.error.URLError` (DNS/connection/timeout) and `HTTPError` for 4xx/5xx. Neither is caught here.
- This propagates to:
  - `yt_analytics` (lines 261-263) — a read-only analytics call can crash the whole job on a flaky network.
  - `ig_post_reel` container creation (line 350), `_ig_wait_finished` (line 286), `_ig_publish` (line 303), and `ig_post_reel_resumable` (line 398) — a network blip kills the process instead of returning a structured error.
- Compare with `_raw_request()` (lines 95-106) which correctly converts HTTP errors to status codes; `_request()` does not follow the same pattern.
- **Fix**: wrap `urlopen` and return `{"error": ...}` / parse `HTTPError` body.

### 3. MEDIUM — Full file read into memory in resumable IG upload
**`pipeline/posting.py:407-408`**

```python
with open(video_path, "rb") as f:
    data = f.read()
```

- The file is loaded entirely into RAM for the rupload PUT. For 1080×1920 mp4 files (often hundreds of MB), this can OOM the runner/container — a crash path.
- The YouTube path (`_yt_send_bytes`, lines 138-147) correctly streams chunk-by-chunk; IG should do the same.

### 4. MEDIUM — URL validation may hit the network even when the gate blocks (dry-run promise violated)
**`pipeline/posting.py:328-340`**

```python
from media_host import validate_public_url
url_check = validate_public_url(video_url)
allowed, why = posting_gate(today=today, state=state)
if not allowed:
    return {"dry_run": True, ..., "url_ok": url_check["ok"], ...}
```

- `validate_public_url()` is called **before** the gate check and regardless of gate state. If that function performs HTTP HEAD / GET (typical for URL validation), then a blocked run still performs network I/O — contradicting the file header “Dry-run mein network call bilkul nahi” (line 9). Also, the result is included in the blocked payload, so the caller can infer internal network behavior.
- **Fix**: move the gate check before `validate_public_url`, or make the validator pure-local.

### 5. MEDIUM — `_ig_wait_finished()` has no exception handling; poll timeout ignores sleep duration
**`pipeline/posting.py:276-299`**

```python
d = call(f"{GRAPH}/{container_id}?{q}")   # URLError propagates, crashes
...
sleep(poll_interval)
waited += poll_interval
```

- A `URLError` from `call` (which is `_request`) aborts the whole function instead of returning an error entry.
- The timeout accounting only adds `poll_interval` after each `sleep`, so the actual elapsed time can exceed `poll_timeout` by up to `poll_interval` per iteration (and much more if the network is slow).
- Consider wrapping each poll in try/except and basing timeout on `time.monotonic()`.

### 6. LOW — `_range_next()` fallback can silently regress progress on missing Range header
**`pipeline/posting.py:109-115`, `155-159`**

```python
def _range_next(headers, fallback):
    rng = (headers or {}).get("range", "")
    try:
        return int(rng.rsplit("-", 1)[1]) + 1
    except (ValueError, IndexError):
        return fallback
```

- If the server returns 308 without a `Range` header (non-compliant but possible), the fallback is `end + 1`, which assumes the entire chunk was accepted. If only part of the chunk was stored, bytes are resent but not lost — not data loss, but potentially repeated work, and worst case repeated 308s until `max_retries` is hit (line 167-171). Low impact.

### 7. LOW — `yt_upload()` ignores `video_url` entirely on the live path
**`pipeline/posting.py:190-248`**

- `video_url` is only surfaced in dry-run payloads (line 219) and never used after the gate. If callers pass both `video_url` and `video_path`, only `video_path` drives the upload (lines 224-248). This is likely intended (the docstring says `video_path` absent means “runner sends bytes”), but it means the function has two unrelated contracts that are easy to confuse.

### 8. LOW — `probe_media()` accepts a duration of 0 from malformed format metadata, but still fails
**`pipeline/media_probe.py:37-40`, `86-89`**

- `float(fmt.get("duration") or 0)` → `0` on missing/parse-failure, so a file with no duration will fail the 3–180s check — correct direction. No false-pass here. Good.

---

## Gate verification (as far as the shown code proves)

- **The date + final-OK gate appears to block correctly *if* `channel_manifest.posting_allowed` correctly enforces the date and final-OK flag.** In every live path (`yt_upload`, `ig_post_reel`, `ig_post_reel_resumable`), if `posting_gate()` returns `allowed=False`, the function returns a `dry_run: True` payload before any token exchange, network call, or file upload (lines 217-223, 331-340, 383-391). That ordering is correct.
- The `_pending_block()` pre-check (lines 36-46) also correctly returns a `blocked` status before any work if the manifest says the destination is not yet approved.
- **I found no direct bypass inside the shown code**: there is no code path that skips `posting_gate()` before performing the actual post.
- **However, the gate is not independently enforceable here.** It is a single delegation point (finding #1). The manifest must be audited; the env-var names `POSTING_ENABLED` / `POSTING_NOT_BEFORE` do not appear anywhere in these files, so the “final-OK” logic is entirely in `channel_manifest`, which was not provided for review.

---

## Summary table

| # | Severity | File:Line | Issue |
|---|----------|-----------|-------|
| 1 | High | posting.py:29-33 | Gate fully delegated to unshown `channel_manifest`; no env/final-OK check visible here |
| 2 | High | posting.py:54-63 | `_request()` unhandled `URLError`/`HTTPError` → crashes in analytics + IG flows |
| 3 | Medium | posting.py:407-408 | Full-file read into RAM in IG resumable upload → OOM risk |
| 4 | Medium | posting.py:328-340 | URL validation runs before gate; possible network I/O while blocked |
| 5 | Medium | posting.py:276-299 | Poll loop unhandled exceptions; timeout overrun |
| 6 | Low | posting.py:109-115 | `_range_next` fallback can assume progress that didn’t happen |
| 7 | Low | posting.py:190-248 | `video_url` ignored on live path; dual-contract API |
| 8 | Low | media_probe.py:37-40 | Duration=0 on missing metadata; fails safely (no false-pass) |

The code is well-structured overall: dry-run returns are consistently early, secrets are not logged, and the YouTube resumable upload retry logic is sound. The biggest risk is that the entire posting gate is a single black-box delegation to `channel_manifest` — that file must be treated as the critical security boundary and audited separately.