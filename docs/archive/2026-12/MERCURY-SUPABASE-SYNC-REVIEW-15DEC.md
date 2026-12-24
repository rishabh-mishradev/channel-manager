# Mercury review — supabase_sync.py + novelty_registry.py (15 Dec 2026, 00:50 IST jaanch)

Mercury bulk review (26,656 token), Muse ne code mein jaancha:
- **Sach (fix layak):** (1) `SupabaseState.upsert` poori `data` wholesale badalta hai, koi compare-and-swap/`updated_at` jaanch nahi — fetch aur upsert ke beech app/owner ki likhai (approval/post) chup-chaap ud sakti hai (lost update). (2) `renew_signed_urls` ek `media_path` ka renewed URL teeno token-wale field (video/audio/thumbnail) par chipka deta hai — thumbnail alag object hota hai (generation_jobs.py:431 alag upload), isliye thumbnail field video URL se bigad sakta hai. (3) `_resolve_row` mein row maujood par `data` dict na ho toh chup-chaap `{}` maan leta hai aur upsert purani row ko khaali state se overwrite kar dega — fail-closed nahi. (4) `retry_count`/`calls` non-numeric ho toh `int()` ValueError se nightly crash (fail-closed hai, par poora pipeline rukta hai).
- **Galat daava:** auto-READY approval bypass nahi hai — READY ka matlab Approval queue mein jana hai (code comment saaf hai), posting.py READY consume hi nahi karta aur `posting_gate` (17 Dec floor + POSTING_ENABLED=false + final OK) alag se har posting raaste par hai. Posting-gate bypass nahi mila.

---

**CONFIRMED BUGS**

1. **Full-state upsert clobber (lost updates)** — `pipeline/supabase_sync.py::SupabaseState.upsert`
   - Evidence:
     ```python
     self._resolve_row()
     body = json.dumps({"id": self.state_id, "data": state, "updated_at": _now_iso()})
     ... "Prefer": "resolution=merge-duplicates,return=minimal"
     ```
   - Problem: a row's `data` is replaced wholesale with the in-memory merge result. That snapshot was fetched earlier; any app write, owner approval, other-channel pack, or concurrent nightly write that lands between `fetch()` and `upsert()` is silently overwritten. This can erase posts/approvals/lifecycle states (data loss), and is exactly the "sync overwrite/clobber" class the review targets.
   - Severity: **High**.
   - Fix: add a compare-and-swap precondition: re-read `updated_at` at write time (e.g., conditional update `?id=eq.<id>&updated_at=eq.<fetched>` with retry/abort on conflict), or perform the merge inside a server-side transaction/RPC that locks the row.

2. **Signed-URL renewal clobbers unrelated player fields** — `pipeline/supabase_sync.py::renew_signed_urls`
   - Evidence:
     ```python
     for _f in ("video_url", "audio_url", "thumbnail_url"):
         if item.get(_f) and "token=" in str(item[_f]):
             item[_f] = got["url"]
     ```
   - Problem: for an item with a single `media_path`, the one renewed URL is stamped onto *all* player fields that currently hold a token URL. If a post has distinct objects (e.g., video vs thumbnail), the thumbnail/video field ends up pointing at the wrong object, breaking preview/player and silently corrupting media references.
   - Severity: **Medium**.
   - Fix: track each object’s path per field (e.g., `thumbnail_path`, `audio_path`) and renew only the field whose path matches the renewed bucket/path; otherwise leave other fields untouched.

3. **Fail-closed violation on non-dict env-row data** — `pipeline/supabase_sync.py::SupabaseState._resolve_row`
   - Evidence:
     ```python
     data = rows[0].get("data") if rows else None
     self._fetched_data = data if isinstance(data, dict) else {}
     ```
   - Problem: if the explicit env row exists but its `data` is not a dict (schema drift, corrupted payload, array), the code silently substitutes `{}` and later `upsert()` overwrites that row’s `data` with the new (mostly empty) merged state. Corrupt/malformed state is silently replaced instead of failing closed, and previous content is lost.
   - Severity: **Medium**.
   - Fix: when a row exists but `data` is not a dict, raise/abort with a descriptive error; proceed only when the row is absent (true first-create) or `data` is a dict.

4. **Auto-READY approval bypass (caller-dependent)** — `pipeline/supabase_sync.py::apply_job_result`
   - Evidence:
     ```python
     if status == "done" and _kind not in ("thumbnail","image") and (...media...) \
         and item.get("status") in ("IDEA","SCRIPT","MAKING",""):
         item["status"] = "READY"
     ```
   - Problem: any completed media generation flips the post to `READY` (approval-ready state) without any owner-final-OK / posting-lock check. With the stated context ("owner final OK required; nothing may post until 17 Dec"), if the downstream publisher treats `READY` as immediately submittable, this bypasses the required owner gate.
   - Severity: **High if publisher consumes READY; otherwise latent**. Depends on the caller/publisher behavior — explicitly flagged.
   - Fix: add an explicit approval-gate flag (e.g., `requires_owner_ok: true`) and do not transition to `READY` while the posting lock or owner approval is outstanding; only mark `generation_lifecycle`/media as complete.

5. **Crash on non-numeric counters (robustness/fail-closed gap)** — `pipeline/supabase_sync.py::find_queued_jobs` and `merge_pack_into_state`
   - Evidence:
     ```python
     int(job.get("retry_count") or 0) < 3
     int(cur.get("calls") or 0) + int(u.get("calls") or 0)
     ```
   - Problem: if stored `retry_count` or usage `calls` are non-integer strings or other types (corrupt/legacy state), `int()` raises `ValueError` and aborts the nightly. It is fail-closed (no write occurs), but the failure is opaque and stalls all processing.
   - Severity: **Low**.
   - Fix: coerce defensively (e.g., `int(...)` inside try/except → `0` / raise with clear context) so corrupt counters block or degrade explicitly instead of crashing the whole pipeline.

---

**SPECULATIVE / LOW SEVERITY**

- **Stale `_fetched_data` cache within an instance**: `SupabaseState.fetch()` / `upsert()` reuse the first fetch for the object’s lifetime; consecutive `fetch()` calls in one process return the pre-merge snapshot. Only an issue if one `SupabaseState` instance is reused across multiple pipeline cycles in a long-lived process.
- **Packet mutation of caller’s `pack`**: `merge_pack_into_state` writes `pr["prompt_history"]`, `pr["hook_history"]` and mutates prompt dicts in the input `pack` (no deepcopy). If the caller reuses the pack (artifact/log re-serialization), it observes modified history/noise. Not state damage, but a side-effect.
- **`upsert_generation_job` empty-id rows**: if a job lacks `id`, `"id": str(job.get("id") or "")` yields `""`; repeated runs append duplicate empty-id ledger rows instead of merging. Only triggers on jobs without ids.
- **Silent `analytics` swallow**: in `merge_pack_into_state`, `try: apply_metrics_to_posts(...) except Exception: pass` hides metric-application failures; could silently leave posts without metrics while summary reports success.
- **`redact()` only strips exact full key**: any error text containing a truncated/partial key or the URL-encoded variant is not scrubbed. No confirmed leak from the code paths reviewed, but the redaction safety is limited to exact string match.
- **`renew_signed_urls` retry semantics**: if the signer fails, the failed URL is left in place (correct), but the failure list is truncated at 200 chars per entry and not persisted; repeated nightly runs will retry identically and never surface a durable alert.
- **Posting lock**: these files never publish, so no direct posting-gate bypass exists here; all posting risk flows through downstream consumers of the `READY` status (see bug 4).

**Not repeated** (per instruction): `assetRegistry` silently initialized to `[]` in `normalize_generation_jobs`/`register` is already known.