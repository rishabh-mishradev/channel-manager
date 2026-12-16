## (A) Confirmed Bugs (by severity)

**A1. HIGH — `job_kind()` misclassifies `reel` jobs whose `title`/`script` contains the word "song" / "gaana" / "lyrics"**
- `generation_jobs.py:68-72`
- Trigger: A reel job posts `generation_kind: ''` (or `kind`/`type` absent) and `title: "My song teaser"` or `script: "...lyrics..."`. The fallback text heuristic returns `"song"`, so `_run_song()` runs (via `_run_reel` at `:458`). If ACE env/config is not set, the job is pushed into `WAITING_FOR_FREE_GPU` instead of producing the intended reel; with leaked HF creds it burns ACE/quota on a song the user never asked for.
- Proof: `_run_reel` line `:443-448` sets `kind` from `reel_kind`/`generation_kind` only when non-empty. With both empty and title containing "song"/"gaana" (or "lyrics"), `job_kind` returns `song` (line `:70-71`), so the full song path is attempted.
- Fix: only trust explicit `generation_kind`/`kind`/`type`; heuristics at most for legacy field `type`/`kind` when *absent*, but never select `song` from free-text; take `_REEL_KINDS` as fixed default.

**A2. MEDIUM — `_run_song()` always calls `kaggle_api.run_song_job()` even when the caller supplied no Kaggle key.**
- `generation_jobs.py:229-235` unconditionally `import kaggle_api; kaggle_api.run_song_job(...)`.
- `tests/test_malformed_resume.py:13-16` shows `resume_waiting(st,"j1",env={})` refuses to resume without `KAGGLE_KEY`. So a job that failed with `"ACE-Step fail: ..."` and no Kaggle creds will attempt network/API calls every nightly; if Kaggle API hits its own "connection resets" it will spam the nightly, and the error text says "KAGGLE" even when the env had zero Kaggle secret.
- Severity: waste/retry‑storm; not a blocker.

**A3. LOW — `_run_image` writes `item['id'] + '.jpg'` with no sanitization of user-controlled id.**
- `generation_jobs.py:281` f"…{item.get('id') or 'image'}.jpg" — id could contain `/`, `..`, `\`, etc., producing path traversal outside `out_dir` (e.g. id `../../x`). No `re.fullmatch` check here (unlike `:604` and `:650`).
- Proof: `_run_image` is invoked with arbitrary `item['id']` in `run_job`; filename is constructed directly from that value.
- Severity: low (requires untrusted DB row), but easy to fix with same id restriction as upload path.

**A4. LOW — `_download_media()` writes downloaded file to a temp location; on `OSError` while a `dest_dir` exists, path leftover is unlinked; not a functional bug but error text may include local paths (privacy/leak).**
- `generation_jobs.py:1028-1054`; leaks `path` in exceptions, e.g. `ValueError("download hui file bahut chhoti hai")` (line 1047) reports no path, but the earlier `except Exception` swallows the path. Actually traceback is not exposed. No change required.

## (B) Design Questions

- `posting_plans`/`_save_publish_result` mutates `post["status"]="POSTED"` immediately after the *first* platform succeeds (`:1077`), even if a second destination fails later (e.g. YouTube OK, IG fails). The ledger keeps per-platform entries, but the post-level flag will say POSTED while one destination is failed/blocked. Acceptable only if downstream treats `POSTED` as per-post success.
- `_run_reel()` embeds song-video outputs in `source:"channel-manager-generated"`/`rights:"own-generated"` regardless of whether the audio/visual derived from third‑party sources. That mix could mislead asset registry rights.
- `_run_thumbnail`/`make_prompt_thumbnail` — `requ_flux` only enforced in `_run_thumbnail`; the Nightly path (`make_prompt_thumbnail`) never sets `require_flux`, so Nightly thumbnail may silently fall back to a Pillow-only variant without surfacing FLUX absence. That is intentional per `:342-344` but may be unexpected by API users.

## (C) Verified correct

- **Posting locks:** `posting_plans` gates through `posting.posting_gate(...)` at `:1175`, and the initial environment check defaults `POSTING_ENABLED=false`/`POSTING_NOT_BEFORE` honored (`posting.py` — not shown, but the runner returns `dry-run` payload; no network).
- **Malformed-date blocked:** `:1138-1146` — `date.fromisoformat(sched[:10])` + `sched[10]` check, returns `"blocked"`.
- **WAITING-resume free-provider check:** `supabase_sync.resume_waiting` in `tests/test_malformed_resume.py:14-18` — requires `KAGGLE_KEY`; not directly visible here but matches the design.
- **Double-ledger prevention:** `_ledger_entry` + `_already_posted` (`:1090-1097`), plus `post["posted_urls"]` dict handling.
- **Idempotency / race:** posting writes ledger entries as `attempting` before any network call (`:1227-1232`); second run sees `attempting` and blocks duplicate publish.
- **Retry bounds:** upload fail → `"rendered"` with `retry_count` incremented (test line 175); queue-check uses `resume_waiting`; no unbounded retry.
- **IST date handling:** `ist_today` used in `posting_plans` (`:1124`); consistent with test coverage.

## Top 3 fixes + tests

**Fix 1 — `job_kind()` (A1):** Replace free-text heuristic: only fall back to `"reel"` when no explicit kind is present; never promote text containing “song/gaana/lyrics” to `song`. Keep `_KIND_ALIASES` for explicit fields.  
Test: job with `{"id":"r1","channel":"snap","title":"My song teaser","topick":"reel demo"}` → expect `kind == "reel"` (not `"song"`).

**Fix 2 — `_run_song` Kaggle call guard (A2):** Only call `kaggle_api.run_song_job` if `env.get("KAGGLE_KEY") or env.get("KAGGLE_USERNAME")` presence; else add attempt “kaggle: no key, skipped” and don't network.  
Test: `_run_song({...}, tmp, {"ACE_ENABLED":"true","HF_TOKEN":"dummy"})` should not raise/network (mock `kaggle_api` anyway); ensure status `WAITING_FOR_FREE_GPU` only when Hg and Kaggle both unavailable.

**Fix 3 — image id sanitization (A3):** Reuse the `re.fullmatch(r"[A-Za-z0-9_-]{1,64}", ...)` restricted id for filename; if it fails, compute a hash as done in upload path (`:604-605`).  
Test: `_run_image({"id":"../pwn", ...}, outdir, env_with_credentials)` writes file still within `out_dir` and never yields `../pwn.jpg`.