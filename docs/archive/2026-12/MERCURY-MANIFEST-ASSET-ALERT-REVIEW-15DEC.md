Verdict: the core posting gate in `channel_manifest.posting_allowed` is genuinely correct — it statically derives a floor of `2026-12-17` from the manifest, takes the `max()` with any `POSTING_NOT_BEFORE` env override, blocks on empty/invalid `POSTING_NOT_BEFORE`, and requires either `state["postingFinalOk"] is True` or `POSTING_ENABLED=true`. No bypass via env or state can push the date earlier than the manifest floor. I found real bugs elsewhere, most importantly a non-atomic ledger write that can reset the daily cap and a crash in `nightly_quota`.

---

### Finding 1 — Daily-cap ledger write is non-atomic: crash/corruption resets an, allowing cap bypass
**File:** `pipeline/guardrails.py`  
**Function:** `PublishLedger._save` / `PublishLedger.record_publish`  
**Line evidence:**  
- `guardrails.py:40-42` (`_save` writes directly to `self.path` with `json.dump`)  
- `guardrails.py:59-64` (`record_publish` increments and calls `_save`)

```python
def _save(self):
    with open(self.path, "w", encoding="utf-8") as f:
        json.dump(self.data, f, ensure_ascii=False, indent=2)
```

**Severity:** High — a crash mid-write (or a partially written file on restart) corrupts or empties the JSON, so `count_today` returns 0 and the daily cap gate is reset to zero, letting more posts through than intended. This is a fail-open path for the publish cap.

**Minimal fix (write temp + atomic rename):**

```python
def _save(self):
    tmp = self.path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(self.data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, self.path)
```

---

### Finding 2 — `nightly_quota` crashes on malformed env integers → nightly aborts
**File:** `pipeline/channel_manifest.py`  
**Function:** `nightly_quota`  
**Line evidence:** `channel_manifest.py:252-255`

```python
per = {ch: int(env.get(f"{ch.upper()}_JOBS_PER_NIGHT")
               or MANIFEST["channels"][ch]["jobs_per_night"])
       for ch in CHANNELS}
total = int(env.get("GENERATION_JOBS_LIMIT") or sum(per.values()))
```

**Severity:** Medium — if any of `SNAP_JOBS_PER_NIGHT`, `EDITING_JOBS_PER_NIGHT`, `RAMTECH_JOBS_PER_NIGHT`, `GENERATION_JOBS_LIMIT` is set to a non-integer string (e.g. `"abc"`, `"3.5"`), `int()` raises `ValueError` and the whole nightly crashes. This is a crash-on-malformed-input bug.

**Minimal fix:**

```python
def _env_int(env, key, default):
    raw = (env.get(key) or "").strip()
    try:
        return int(raw) if raw else default
    except (TypeError, ValueError):
        return default

per = {ch: _env_int(env, f"{ch.upper()}_JOBS_PER_NIGHT",
                     MANIFEST["channels"][ch]["jobs_per_night"])
       for ch in CHANNELS}
total = _env_int(env, "GENERATION_JOBS_LIMIT", sum(per.values()))
```

---

### Finding 3 — `ist_today`/`ist_now` pass through malformed `now`; `posting_allowed` can crash on a string date
**File:** `pipeline/channel_manifest.py`  
**Function:** `ist_today`, `ist_now`, `posting_allowed`  
**Line evidence:**  
- `channel_manifest.py:46` → `return now` when `now` is not `datetime.datetime`  
- `channel_manifest.py:141-142` → `today = ist_today(today); if today < gate`

If a caller passes an ISO string such as `"2026-12-17"` as `today`, `ist_today` returns the raw string; then `today < gate` compares `str < datetime.date` → `TypeError` (or returns garbage if the comparison somehow succeeds). Same for `ist_now` at `channel_manifest.py:54`