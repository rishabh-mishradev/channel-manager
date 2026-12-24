## CONFIRMED BUGS

### 1. Missing `assetRegistry` is silently initialized empty — fail-open approval/asset-registry bypass
Files: `asset_registry.py` `register()`; `supabase_sync.py` `normalize_generation_jobs()`

```python
# asset_registry.py
if isinstance(state, dict) and "assetRegistry" not in state:
    state["assetRegistry"] = []
r = check(state, sha, job_id)
```

```python
# supabase_sync.py
if "assetRegistry" not in state:
    state["assetRegistry"] = []
```

`check()` is the only fail-closed guard for a missing/corrupt asset registry, but both call sites create an empty list before checking. A state that lost `assetRegistry` (older Supabase row, omitted field, accidental delete) is treated as “clean registry with no assets,” so new assets are approved and/or registered. Worse, `upsert()` then writes the empty registry back to Supabase, persisting the loss.

Minimal fix: never auto-initialize the registry. Leave `assetRegistry` absent; `check()` must see a non-list/non-dict and block. Normalization should not fabricate the field.

---

### 2. `app_state` upsert unconditionally overwrites the whole row — no newer-state guard
File: `supabase_sync.py` `SupabaseState.upsert()`

```python
body = json.dumps(
    {"id": self.state_id, "data": state,
     "updated_at": _now_iso()}).encode()
status, text = self.opener(
    "POST", f"{self.url}/rest/v1/app_state",
    self._headers({"Prefer": "resolution=merge-duplicates,"
                             "return=minimal"}), body)
```

The module reads state once via `fetch()`, merges the pack, then writes the entire `data` blob with a fresh `updated_at`. There is no compare-and-swap, no base-`updated_at` precondition, and no conflict detection. If another process/newer row updates the Supabase row between fetch and upsert, its data is silently overwritten. If the initial fetch was missing a field (e.g. `assetRegistry` not selected), that field is permanently lost.

Minimal fix: write through a guarded RPC/transaction like `UPDATE ... WHERE id=$1 AND updated_at <= $base`; if zero rows are affected, abort the sync and surface the conflict. At minimum, re-fetch before write and verify the base `updated_at` has not moved.

---

### 3. `renew_signed_urls` overwrites unrelated thumbnail/audio/video fields with the main media URL
File: `supabase_sync.py` `renew_signed_urls()`

```python
if got.get("url"):
    item["media_url"] = got["url"]
    # Kind wala player field bhi wahi purana signed URL
    # rakhta tha — use bhi badlo warna player expire hoga.
    for _f in ("video_url", "audio_url", "thumbnail_url"):
        if item.get(_f) and "token=" in str(item[_f]):
            item[_f] = got["url"]
```

A post can have distinct `media_url`, `thumbnail_url`, and `audio_url`/`video_url` pointing to different object paths. This loop renews the one `(bucket, path)` and then overwrites every other URL field containing `token=` with that same new URL. Example: renewing `media_path="video/a.mp4"` will replace `thumbnail_url="images/t.jpg?token=..."` with the video URL. That is data corruption of content/thumbnail pointers.

Minimal fix: only update the field whose corresponding object path is the one being renewed. Store per-field paths, or parse the URL query/path and compare it with the renewed object path before replacing. Do not blanket-replace all token-bearing URL fields.

---

### 4. Asset duplicate check ignores channel when `job_id` is equal/empty
File: `asset_registry.py` `check()`

```python
if isinstance(e, dict) and e.get("sha") == sha \
        and e.get("job_id") != job_id:
```

The docstring/comment says “Wahi exact file dusre job/channel par = blocked”, but the implementation only blocks when the `job_id` differs. If the same (or empty) `job_id` is used for two different channels, the exact same asset is allowed on the second channel. With `job_id=""`, this is effectively no cross-channel protection at all.

Minimal fix:

```python
if isinstance(e, dict) and e.get("sha") == sha and (
        e.get("job_id") != job_id or e.get("channel") != channel):
```

---

### 5. Silent exception swallowing in metrics application
File: `supabase_sync.py` `merge_pack_into_state()`

```python
try:
    from analytics_api import apply_metrics_to_posts
    apply_metrics_to_posts(
        st, (pack["analytics"] or {}).get("metrics_by_post_id"))
except Exception:
    pass
```

Any failure in `apply_metrics_to_posts` is completely swallowed. The state may be partially mutated, and neither the caller nor the nightly summary receives an error. This violates the “no silent exception swallowing” requirement.

Minimal fix: catch only expected, specific exceptions; record the failure in the returned summary; avoid partial mutation or make the apply step atomic.

---

## SUSPECTED BUGS

### 6. `pick_state_row` can select another user’s state when multiple UUID rows exist
File: `supabase_sync.py` `pick_state_row()`

```python
user_rows = [r for r in by_newest
             if _UUID_RE.match(str(r["id"]).strip())]
for row in user_rows:
    if _row_has_data(row):
        return str(row["id"]).strip(), "user-id", row["data"]
```

If `SUPABASE_STATE_ROW_ID` is not set, this takes the newest UUID-shaped row with data, globally. In a multi-user Supabase project, that can silently load a different user’s entire state into the nightly run and later write over it. This is a wrong-user/wrong-channel mixing risk.

Minimal fix: require an explicit row id or an authenticated identity for backend writes; do not infer “current user” from global newest row.

---

### 7. Automatic “READY” transition may bypass owner final-OK approval
File: `supabase_sync.py` `apply_job_result()`

```python
if status == "done" and _kind not in ("thumbnail", "image") \
        and (...) and item.get("status") in ("IDEA", "SCRIPT",
                                               "MAKING", ""):
    item["status"] = "READY"
    item["generation_lifecycle"] = "ready"
```

There is no owner-approval flag or hard-block date check here. If the app treats `READY` as “approved to post once the date gate opens,” this auto-transition is an approval bypass. It depends on app behavior, but the module itself never checks the 2026-12-16 hard-block or owner final OK.

Minimal fix: require an explicit `owner_approved` / `approved_at` field before setting `READY`; otherwise leave the post at `MAKING` or a pending-approval status.

---

### 8. Novelty ledger corruption detection only catches non-dict entries
File: `novelty_registry.py` `gate()`

```python
if any(not isinstance(e, dict) for e in state["noveltyLedger"]):
    return {"ok": False, "status": "blocked",
            "wajah": "NOVELTY_CHECK_BLOCKED — ledger kharab hai"}
```

A malformed dict entry such as `{"channel": "snap", "job_id": "x"}` passes this check and will never match any signature, weakening the “missing/corrupt ledger must block” requirement. Corruption is only detected for non-dict entries, not for entries missing required signature fields.

Minimal fix: validate every ledger entry has the expected string signature keys before allowing the gate to pass.

---

### 9. `record()` and `register()` are not atomic — race can allow duplicates
Files: `novelty_registry.py` `record()`; `asset_registry.py` `register()`

```python
# novelty_registry.py
r = gate(state, channel, **kw)
if not r["ok"]:
    return r
led = state["noveltyLedger"]
...
led.append({...})
```

Both novelty and asset checks are “check then append” with no lock or transaction. Two concurrent jobs that pass the check before either insert completes will both be allowed and both recorded. For a nightly single-process pipeline this may not trigger, but the idempotency requirement is not guaranteed by the code.