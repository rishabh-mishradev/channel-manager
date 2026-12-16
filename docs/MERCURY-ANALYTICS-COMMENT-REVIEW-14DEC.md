## CONFIRMED Bugs

### 1. HIGH — Per-media Instagram insights failure silently adds zero-filled rows (fail-open)

**File/function:** `analytics_api.py` → `instagram_channel_analytics`

```python
try:
    ins = call(f"https://graph.facebook.com/v21.0/{m['id']}/insights?{iq}")
    vals = {x.get("name"): ((x.get("values") or [{}])[0].get("value", 0))
            for x in ins.get("data", [])}
except Exception as e:
    vals = {}; m = {**m, "insights_error": str(e)[:200]}
rows.append({**m, **vals, "channel": channel})
```

**Why it breaks:** If the insights call fails, the media row is still appended with `vals = {}`, so every metric becomes `0`. `normalize_rows()` then converts it into a real-looking row with zero views/likes/shares. That row will be sorted to the bottom and treated as a flop, and `winner_flop()` may use it as actionable data. This violates the “failures must fail closed, never silently succeed” requirement and corrupts analytics.

**Minimal fix:** Skip the media or raise a channel-level error when an insight call fails:

```python
except Exception as e:
    raise RuntimeError(f"media {m.get('id')} insights failed: {e}")
```

or at minimum:

```python
except Exception as e:
    continue
```

and record `insights_failures += 1` so the channel result is marked incomplete.

---

### 2. MEDIUM — `validate_public_url()` accepts missing/empty Content-Type

**File/function:** `media_host.py` → `validate_public_url()`

```python
if ctype and not ctype.startswith("video/"):
    problems.append(f"content-type video nahi: {ctype}")
```

The module docstring says the rule is: `HEAD par 200 + content-type video/*`. With the current check, if the server returns no `Content-Type` header (or an empty one), `ctype` is falsy and no problem is recorded. A URL that passes only because `Content-Type` is missing will later fail in Meta’s fetcher, causing the publishing step to fail after work was already committed.

**Minimal fix:**

```python
if not ctype.startswith("video/"):
    problems.append(f"content-type video nahi: {ctype!r}")
```

---

### 3. MEDIUM — Global `IG_ACCESS_TOKEN` fallback can mix channel data

**File/function:** `analytics_api.py` → `_ig_env()`

```python
token = (os.environ.get(f"IG_TOKEN_{channel.upper()}")
         or os.environ.get("IG_ACCESS_TOKEN"))
```

**Why it breaks:** The project is explicitly moving to per-channel tokens (`IG_TOKEN_SNAP`, `IG_TOKEN_RAMTECH`, `IG_TOKEN_EDITING`). If a per-channel token is missing but a legacy global `IG_ACCESS_TOKEN` exists, all channels will silently use that same token. Analytics will then fetch media/insights from the same Instagram account for every channel, and rows will be labelled with the wrong channel. Any downstream owner/winner analysis will be wrong and can cause cross-channel decisions.

**Minimal fix:** Remove the global fallback:

```python
token = os.environ.get(f"IG_TOKEN_{channel.upper()}")
if not token:
    return None, None
```

and let callers return a clear “token missing” error.

---

### 4. LOW — `watch_time_hours` treats a genuine `0` as missing

**File/function:** `analytics_api.py` → `normalize_rows()`

```python
"watch_time_hours": n("watch_time_hours") or
    (n("estimatedMinutesWatched") / 60 if r.get("estimatedMinutesWatched") is not None else 0),
```

If `watch_time_hours` is genuinely `0.0` but `estimatedMinutesWatched` is also `0`, the `or` falls through and computes `0 / 60 = 0`. This is harmless for a zero, but if `n("watch_time_hours")` ever returns `0` because the field is missing, it will then incorrectly fall back to `estimatedMinutesWatched`, which could be a non-zero value that should have been ignored.

**Minimal fix:**

```python
wt = n("watch_time_hours")
if wt:
    wt = n("watch_time_hours")
elif r.get("estimatedMinutesWatched") is not None:
    wt = n("estimatedMinutesWatched") / 60
else:
    wt = 0
```

---

### 5. LOW — Dead bypass/placeholder code inside `send_reply()`

**File/function:** `comment_dm_engine.py` → `send_reply()`

```python
d = call("https://www.googleapis.com/youtube/v3/comments?part=snippet",
         data=None, headers={"Authorization": f"Bearer {tok['access_token']}",
                             "Content-Type": "application/json"},
         method="POST") if False else None
```

This line does nothing (`if False else None`). It is dead code, but it creates confusion: a reader may believe the real YouTube POST goes through `call`. The actual YouTube POST uses direct `urllib` on the next lines. Remove the dead line to avoid bypass-looking code being mistakenly trusted or shipped.

---

## DESIGN QUESTIONS

### D1. `pull_all_channels()` swallows per-channel errors and returns “partial success”

```python
try: yt = youtube_channel_analytics(...)
except Exception as e: yt = {"channel": ch, "error": str(e)[:300], "rows": []}
try: ig = instagram_channel_analytics(...)
except Exception as e: ig = {"channel": ch, "error": str(e)[:300], "rows": []}
```

This fail-closed approach is good in the sense that rows are not faked, but callers receive a normal-looking result with error strings embedded in the channel block. If a downstream worker ignores `"error"` and only consumes `"rows"`, it can still continue with incomplete data. Consider adding a top-level `"partial": True` or raising a unified error when any channel fails.

### D2. `fetch_ig_comments()` still reads legacy global token

```python
token = os.environ.get("IG_ACCESS_TOKEN")
```

This is inconsistent with the new per-channel token scheme. If `IG_ACCESS_TOKEN` is removed, this function will fail even when per-channel tokens are configured. Decide whether it is still supported.

### D3. `winner_flop()` uses score only, not error/quality metadata

`normalize_rows()` computes a single numeric score, and `winner_flop()` returns the top/bottom 3 purely by score. If a row reached the list through a previously failed, patched path, it may still be treated as a flop. Consider excluding rows that carry `"insights_error"` or other failure metadata.

---

## Verdict — Top 5 Fixes in Priority Order

1. **Block zero-filled Instagram insight rows** in `instagram_channel_analytics()` — failure must not become a legitimate flop.
2. **Enforce `Content-Type: video/*`** in `validate_public_url()` — missing header must be a rejection.
3. **Remove the global `IG_ACCESS_TOKEN` fallback** in `_ig_env()` — one token must never serve multiple channels.
4. **Make `pull_all_channels()` explicitly partial-failure-aware** — do not let callers mistake incomplete channel data for complete data.
5. **Clean up dead `if False else None` call** in `send_reply()` and fix the `watch_time_hours` zero-fallback logic.