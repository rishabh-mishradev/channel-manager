# Code Review: Channel Manager — Findings

Scope: files provided. I could not see `pipeline/checklist_ops.py`, `pipeline/nightly_run.py`, `pipeline/media_probe.py`, `app.js`, or `pipeline/reel_factory.py`, so anything behaviour-gated in those files is flagged as SPECULATIVE where relevant.

## CONFIRMED findings

### C1. RLS “legacy” select policy allows *any* authenticated user to read Rishabh's full app_state row
- **Severity:** High (data exposure, contradicts “owner-only”).
- **File:** `schema.sql`
- **Area:** `own row select` policy on `public.app_state`.
- **Code:**
  ```sql
  create policy "own row select" on public.app_state
    for select to authenticated
    using (id = auth.uid()::text or id = 'rishabh');
  ```
- **Trigger:** Any authenticated Supabase user (including a newly signed-up account) issues `select * from app_state` → the legacy row with `id='rishabh'` is returned. If `app_state.data` contains access tokens, refresh tokens, or channel credentials (typical for this kind of manager), that is a direct leak.
- **Fix:** Do not grant global read on the legacy row to all `authenticated`. Restrict legacy migration reads to a single fixed account (e.g., `auth.uid()::text = 'the-specific-rishabh-auth-uid'`), or require a separate migration-only app role. Remove the clause entirely once migration is confirmed (the SQL comment already notes this; the gap is that it currently applies to *all* authenticated users).

### C2. Posting-gate constant differs between workflows (16 vs 17 Dec)
- **Severity:** Medium (gate inconsistency; potential premature/incorrect unlock depending on comparison semantics).
- **Files:** `.github/workflows/checklist-ops.yml` vs `.github/workflows/nightly.yml`
- **Code:**
  - checklist-ops: `POSTING_NOT_BEFORE: "2026-12-16"`
  - nightly: `POSTING_NOT_BEFORE: "2026-12-17"`
- **Trigger:** If any posting/publishing path compares with `>=` (i.e., `now >= NOT_BEFORE`), checklist-ops's gate opens on 16 Dec, earlier than nightly's 17 Dec. If the intended unlock is “after 16 Dec” (i.e., 17 Dec onward), then `2026-12-16` is wrong (or vice-versa). The comments in nightly (“16 tak band, 16 ke baad final OK”) and the value `2026-12-17` are self-contradictory for an inclusive gate.
- **Fix:** Make the gate a single source of truth (one constant/env across all workflows) and define the comparison semantics explicitly (`>`, `>=`). Verify the actual predicate in `checklist_ops.py` and `nightly_run.py`; align both constants to the same date and operator.

### C3. deploy-pages has no concurrency control — race on rapid pushes
- **Severity:** Low.
- **File:** `.github/workflows/deploy-pages.yml`
- **Area:** workflow-level `on`, jobs.
- **Evidence:** No `concurrency:` block exists (unlike `ace-song.yml` and `nightly.yml`).
- **Trigger:** Two commits pushed seconds apart (or one push + a manual `workflow_dispatch`) start parallel deploy jobs against the same Cloudflare Pages project; the later/slower deploy may overwrite the newer artifact or fail/leave inconsistent live app.
- **Fix:** Add:
  ```yaml
  concurrency:
    group: deploy-pages
    cancel-in-progress: false
  ```
  (or `true` if the latest build should win).

### C4. ace-song inline Python: missing nil-guard can crash on unexpected `ace_submit` result
- **Severity:** Low (workflow fails loudly; no data loss).
- **File:** `.github/workflows/ace-song.yml`, step “ACE-Step generation”.
- **Code:**
  ```python
  job = rf.ace_submit(payload, "output/ace_step_test")
  err = str(job.get("error") or job.get("generation_status") or "")
  ...
  sys.exit(0 if job["status"] == "audio-ready" else 1)
  ```
- **Trigger:** If `rf.ace_submit` returns `None` or a dict lacking `status` (e.g., a network exception swallowed by `reel_factory`), `job.get(...)` raises `AttributeError` / `job["status"]` raises `KeyError`, producing a confusing failure instead of a clean error summary.
- **Fix:** Add explicit checks, e.g.:
  ```python
  if not isinstance(job, dict) or "status" not in job:
      print(json.dumps({"error": "ace_submit returned unexpected", "job_repr": repr(job)[:500]}))
      sys.exit(1)
  ```

### C5. tests.yml triggers on every push/PR to all branches — unbounded runner spend
- **Severity:** Low (cost/“unintended” trigger).
- **File:** `.github/workflows/tests.yml`
- **Code:**
  ```yaml
  on:
    push:
    pull_request:
    workflow_dispatch:
  ```
- **Trigger:** Every push on any branch/PR runs the full offline suite (20-minute timeout) → consumes private-repo free minutes even for trivial changes to docs, README, or non-code files.
- **Fix:** Restrict to relevant paths and/or branches, e.g.:
  ```yaml
  push:
    paths- ["pipeline/**", "tests/**", "app.js", "index.html", "styles.css", "sw.js"]
  ```
  Keep `pull_request` if branch-protection checks are desired, but consider `paths` there too.

## SPECULATIVE findings (require files not provided)

### S1. `nightly-summary.json` may be printed on failure — verify it cannot contain secret material
- **File:** `.github/workflows/nightly.yml`, step “MP4 saboot jaanch”.
- **Code:**
  ```bash
  if ! python3 pipeline/media_probe.py; then
    cat nightly-summary.json || true
    exit 1
  fi
  ```
- **Risk:** If `nightly_run.py` writes any env-derived secret (e.g., `HF_TOKEN`, `GOOGLE_CLIENT_SECRET`, or raw Space error bodies that echo Authorization headers) into `nightly-summary.json`, this `cat` exposes it in workflow logs.
- **Action:** Inspect `nightly_run.py`'s summary-writing code and ensure only non-secret fields (status, ids, byte counts, error categories) are included; ideally scrub error strings before writing.

### S2. App-side posting gate unchanged in this review
- `app.js` is not in the provided files; the only visible locks are the env vars `POSTING_ENABLED=false` + `POSTING_NOT_BEFORE=2026-12-16/17` in the two workflows. Those are correctly set for all reviewed workflows. The actual posting path (if any) in `nightly_run.py`/`checklist_ops.py` must independently enforce both conditions — cannot be verified from the files shown.

## Confirmations (locks correctly enforced where visible)

- **No posting/publishing path visible in the reviewed workflows bypasses the gate.** `ace-song.yml` only uploads an artifact; `deploy-pages.yml` only deploys a static site; `tests.yml` runs offline tests; `checklist-ops.yml` and `nightly.yml` both set `POSTING_ENABLED=false` and a `POSTING_NOT_BEFORE` date. No workflow posts to YouTube/Instagram/Telegram directly.
- **Secrets are passed only via GitHub Actions `secrets.*`** and consumed from env vars; no secret value is echoed or logged in the reviewed YAML or Python files. `telegram_chat_id.py` explicitly redacts tokens in exceptions.
- **Concurrency duplicates properly handled for `ace-song` and `nightly`** via `concurrency:` groups with `cancel-in-progress: false` (prevents quota-doubling runs).
- **Schema/RLS for `generation_jobs` and `asset_registry`** is owner-scoped (`owner_id = auth.uid()`) with correct grants/revokes; `asset_registry` is append-only (no update/delete grants) and checks SHA-256 format.

## Prioritised fix list

1. **Fix C1** — restrict `app_state` legacy-row select to the single real owner account (or remove once migration complete). Highest security priority.
2. **Fix C2** — unify `POSTING_NOT_BEFORE` across `checklist-ops.yml` and `nightly.yml` and verify comparison semantics in the Python checkers; ensure both gates open at the same instant.
3. **Fix C4** — guard `rf.ace_submit` result in `ace-song.yml` to avoid confusing crashes.
4. **Fix C3** — add `concurrency` to `deploy-pages.yml`.
5. **Fix C5** — restrict `tests.yml` triggers to relevant paths/branches.
6. **Verify S1** — ensure `nightly-summary.json` never contains token/secret material before it is `cat`-ed on failure.