# Mercury review — kaggle_api / nightly_run / telegram_alert (14 Dec 2026, 23:40 IST jaanch)

Mercury bulk review (15,189 token), Muse ne code mein jaancha:
- **Sach (fix layak):** (1) `run_song_job` bina `kernel_status` jaanche `push_kernel` karta hai — nightly aur ace-song workflow ke concurrency group alag hain, isliye cross-workflow duplicate Kaggle push/quota jal sakta hai. (2) `extract_audio` manifest ke audio-ready take se naam milaye bina pehla WAV utha leta hai — galat take "success" ban sakta hai.
- **Aadha sach:** final `client.upsert` fail ho toh summary file hi nahi likhti (synced:True jhooth nahi — exception upar jata hai); summary mein synced:False likhna behtar hoga.
- **Galat daava:** `process_approved_replies` posting-lock bypass nahi karta — `send_reply` andar `posting.posting_gate` + pending-block jaanchta hai. Nightly ke andar lock nahi hai par workflow concurrency group hai.
- Telegram token-redact PASS.

---

## Code Review: Channel Manager (pipeline/ files only)

---

### FILE 1: `pipeline/kaggle_api.py`

---

**FINDING 1.1 — HIGH — Infinite/duplicate push when a run is still running on Kaggle**

- **File/Function/Line:** `kaggle_api.py` → `run_song_job()` lines 142–158 (specifically line 143 `push_kernel(...)`)
- **Exact code line cited:**
  ```python
  push_kernel(env, job, opener=opener)
  ```
- **Exact failure scenario:** `run_song_job()` unconditionally calls `push_kernel()` every time it runs. If a previous run of the same kernel (`KERNEL_SLUG` = `"channel-manager-ace-song"`, under the same `KAGGLE_USERNAME`) is already in `running` / `queued` state on Kaggle (because the prior nightly was killed, or the 45-min poll window expired previously), this new push will either (a) error out, or (b) in some Kaggle states, create a duplicate queued run — burning GPU quota and causing stuck polling loops on the previous run. There is no pre-check of `kernel_status()` before pushing. When the poll hits `waited >= max_seconds` (line 152), it returns error, but the previously pushed Kaggle kernel may still be running — burning GPU and quota indefinitely (the notebook's auto-stop cell may help, but this is a best-effort cell, not enforced by this code).
- **Minimal fix sketch:**
  ```python
  # before push_kernel(...):
  cur = kernel_status(env, opener=opener)
  if cur in ("running", "queued"):
      # do NOT push a new kernel; instead continue polling the existing run
      # — or return {"status":"waiting","error":"existing run still active"}
  ```
  Or: after `push_kernel`, record the Kaggle run id, and at start of next invocation, poll for that run id first.
- **Proof test:**
  ```python
  def test_no_duplicate_push_if_already_running():
      calls = []
      def fake_status(env, opener=None):
          return "running"
      # assert push_kernel NOT called when status == running
  ```

---

**FINDING 1.2 — HIGH — Poll loop never checks `status` transitions that hang forever; `sleep()` swallows KeyboardInterrupt/system shutdown**

- **File/Function/Line:** `kaggle_api.py` → `run_song_job()` lines 145–157
- **Exact code lines cited:**
  ```python
  while True:
      status = kernel_status(env, opener=opener)
      if status in ("complete", "completed"):
          break
      ...
      sleep(poll_seconds)
      waited += poll_seconds
  ```
- **Exact failure scenario:** There is no maximum number of iterations tied to actual wall-clock or a cap on retry if `kernel_status()` unexpectedly returns `""` (empty status) repeatedly. If Kaggle returns a transient empty/None status (e.g., due to API throttling or a network glitch that doesn't raise an exception but returns `null`), this loop keeps polling for `max_seconds` (2700s) with no backoff, consuming API quota and hanging until the 45-min timeout. Also, if `sleep()` is the real `time.sleep`, a SIGINT or system shutdown cannot gracefully stop the loop;  `run_song_job` can't be cancelled without killing the process.
- **Minimal fix sketch:**
  ```python
  consecutive_empty = 0
  while True:
      status = kernel_status(env, opener=opener)
      if status in ("complete", "completed"):
          break
      if status in ("error", "cancelled", "canceled"):
          return {"status": "error", "error": f"Kaggle run {status}"}
      if not status:
          consecutive_empty += 1
          if consecutive_empty >= 3:
              return {"status": "error", "error": "Kaggle status empty repeatedly"}
      else:
          consecutive_empty = 0
      # check for shutdown event here (e.g., threading.Event)
  ```
- **Proof test:**
  ```python
  def test_poll_stops_after_repeated_empty_status():
      fake_status = lambda *a, **k: ""
      result = run_song_job(job, out_dir, sleep=lambda s: None, poll_seconds=0.01, max_seconds=1)
      assert result["status"] == "error"
  ```

---

**FINDING 1.3 — MED — `build_notebook()` writes job JSON unescaped/unsanitized directly into notebook source**

- **File/Function/Line:** `kaggle_api.py` → `build_notebook()` line 40–53
- **Exact code line cited:**
  ```python
  jobs_src = "%%writefile jobs.json\n" + json.dumps(
      {"jobs": [job]}, ensure_ascii=False)
  ```
- **Exact failure scenario:** If `job` contains a string with a newline or `"%%writefile"`-style content (e.g., a malicious/lyric text in `script` or `lines` that includes `"%%writefile"`), the notebook cell is corrupted, or in the worst case, the injected `%%writefile` could overwrite another file in the notebook's working directory, causing the run to succeed but output a bogus/empty artifact. There is no validation that `job` is a dict with expected fields, or that `job` doesn't contain `"%%writefile"`/newline-injection.
- **Minimal fix sketch:**
  ```python
  if not isinstance(job, dict):
      raise ValueError("job must be a dict")
  # sanitize: ensure no cell-marker string appears inside job values
  text = json.dumps({"jobs": [job]}, ensure_ascii=False)
  if "%%writefile" in text:
      raise ValueError("job content must not contain %%writefile")
  # Optionally: JSON-escape newlines inside the notebook cell source.
  ```
- **Proof test:**
  ```python
  def test_build_notebook_rejects_malicious_job():
      with pytest.raises(ValueError):
          build_notebook({"script": "%%writefile /tmp/pwned\n..."})
  ```

---

**FINDING 1.4 — MED — `extract_audio()` silently accepts only the first WAV; multiple WAVs or wrong audio file could be selected**

- **File/Function/Line:** `kaggle_api.py` → `extract_audio()` lines 110–129
- **Exact code line cited:**
  ```python
  name, data = next(iter(wavs.items()))
  ```
- **Exact failure scenario:** If the Kaggle output contains multiple `.wav` files (e.g., from a previous run artifact or extra debug WAVs), `extract_audio()` arbitrarily picks the first one (dict insertion order), which may be the wrong take or a partial/truncated WAV. There is no tie-break by manifest ordering, no check that the chosen WAV length matches the manifest's audio-ready take, and no validation that the WAV is valid (e.g., `wave`-module header check). This could return a "success" that is actually a wrong/empty file.
- **Minimal fix sketch:**
  ```python
  ready_takes = [t for t in manifest.get("takes", []) if t.get("status") == "audio-ready"]
  # choose WAV matching ready_takes[0]["name"] or similar manifest field;
  # FAIL LOUDLY if the chosen file doesn't parse as a valid WAV.
  ```
- **Proof test:**
  ```python
  def test_extract_audio_chooses_manifest_ready_take():
      z = build_zip_with_two_wavs()  # one good, one bogus
      out = extract_audio(z, tmpdir)
      assert out["audio_file"].endswith("good.wav")
  ```

---

**FINDING 1.5 — MED — `run_song_job()` returns `{"status": "error"}` with raw exception text that may leak secrets**

- **File/Function/Line:** `kaggle_api.py` → `run_song_job()` line 160–161
- **Exact code line cited:**
  ```python
  return {"status": "error", "error": f"Kaggle API: {e}"}
  ```
- **Exact failure scenario:** `_call()` (lines 56–65) may raise a `urllib.error.HTTPError` whose body or string representation includes parts of the URL (which contains the Kaggle username) or the `Authorization` header (base64-encoded username:key). The exception message is passed verbatim into the returned `error` dict, which is subsequently written to `nightly-summary.json` and possibly surfaced in the app. This leaks the Kaggle username (and potentially the key if an HTTP client includes headers in the error string).
- **Minimal fix sketch:**
  ```python
  except Exception as e:
      return {"status": "error",
              "error": "Kaggle API fail (wajah redact kiya)",
              "error_class": type(e).__name__}
  # But keep a redacted version with the token scrubbed, not raw str(e)
  ```
- **Proof test:**
  ```python
  def test_error_never_contains_kaggle_key():
      env = {"KAGGLE_USERNAME": "u", "KAGGLE_KEY": "SECRETKEY"}
      class Boom(Exception):
          pass
      # patch _call to raise Boom("... SECRETKEY ...")
      out = run_song_job({}, tmpdir, env=env)
      assert "SECRETKEY" not in json.dumps(out)
  ```

---
### FILE 2: `pipeline/nightly_run.py`

---

**FINDING 2.1 — HIGH — `run()` does not lock against concurrent runs; two nightlies can both seed jobs, duplicate renders, and double-push the same Kaggle kernel**

- **File/Function/Line:** `nightly_run.py` → `run()` line 154–319 (specifically line 226 `ensure_song_reel_job`, line 235 `run_queued_jobs`, line 313 `client.upsert(state)`)
- **Exact code line cited:**
  ```python
  state, merge_summary = supabase_sync.merge_pack_into_state(state, pack)
  ...
  client.upsert(state)
  ```
- **Exact failure scenario:** GitHub Actions nightly triggers at 02:00 IST, but a manual `workflow_dispatch` or a retry (e.g., due to a transient Supabase failure on the final `client.upsert(state)`) can invoke `run()` concurrently. There is no advisory lock (in Supabase or local file lock). Two concurrent runs will each call `ensure_song_reel_job` / `ensure_reel_job`, see no existing job, and seed duplicate jobs; then both will push the same Kaggle kernel (per Finding 1.1), duplicating GPU spend and producing double MP4 renders. Even worse, the last writer's `client.upsert(state)` overwrites the other run's fresh state, losing the other run's job results.
- **Minimal fix sketch:**  - Acquire a Postgres/Supabase advisory lock (or a lock-row in a `nightly_lock` table) at `run()` entry:
  ```python
  lock = client.acquire_nightly_lock(lock_id="nightly-2026-12-17")
  if not lock:
      return {"status": "skipped", "wajah": "another nightly run active"}
  try:
      ... existing body ...
  finally:
      lock.release()
  ```
  - If no lock available, short-circuit and return a `skipped` summary.
- **Proof test:**
  ```python
  def test_second_concurrent_run_is_skipped():
      with fake_lock(already_held=True):
          out = run(env={"ENSURE_REEL_JOB": "true"}, pack=pack)
          assert out["status"] == "skipped"
  ```

---

**FINDING 2.2 — HIGH — `nightly_run.run()` returns `"success"`-ish summary even when `client.upsert(state)` fails (silent success lie)**

- **File/Function/Line:** `nightly_run.py` → `run()` lines 313–318
- **Exact code line cited:**
  ```python
  client.upsert(state)
  summary["supabase"] = {"synced": True, "state_id": client.state_id, ...}
  _write(pack_path, pack)
  _write(summary_path, summary)
  return summary
  ```
- **Exact failure scenario:** `client.upsert(state)` (line 313) is called without try/except. If Supabase is temporarily down or returns a 5xx, this will raise an exception, which propagates out of `run()` and would make the GitHub Action fail (which is arguably OK). **However**, the earlier `client.upsert(state)` at line 220 also has no try/except — if it fails, `run()` aborts halfway, after jobs may have been pushed to Kaggle but before any of them are recorded in state. The summary file is never written, and the run is reported as failed by CI — but the actual generation jobs already ran. This is the opposite lie: the pipeline says "failed" while work continued. Worse, if `_write(pack_path, pack)` at line 317 raises (e.g., disk full), summary is lost and the Action fails AFTER a successful run. The summary does not reflect that the final upsert was the last authoritative step.
- **Minimal fix sketch:**
  ```python
  # wrap final upsert and summary-writing in try/except
  try:
      client.upsert(state)
      summary["supabase"] = {"synced": True, "state_id": client.state_id, ...}
  except Exception as e:
      summary["supabase"] = {"synced": False, "error": str(e)[:200]}
      # Write summary file with synced=False so the state mismatch is visible
  _write(summary_path, summary)  # do not let this fail the run
  ```
- **Proof test:**
  ```python
  def test_upsert_failure_is_recorded_in_summary():
      client.upsert = lambda st: (_ for _ in ()).throw(RuntimeError("supabase down"))
      out = run(env={}, pack=pack, client=client)
      assert out["supabase"]["synced"] is False
      assert "error" in out["supabase"]
  ```

---

**FINDING 2.3 — MED — `ensure_reel_job()` / `ensure_song_reel_job()` do not check `generation_status` of an existing job in `posts` when it's `"blocked"` — they may seed a duplicate**

- **File/Function/Line:** `nightly_run.py` → `ensure_reel_job()` lines 132–151, `ensure_song_reel_job()` lines 87–113
- **Exact code line cited:**
  ```python
  if not force and isinstance(item, dict) \
          and item.get("id") == job_id and \
          item.get("generation_status") == "done":
      return {"seeded": False, "wajah": "aaj ki test reel ban chuki hai"}
  ```
- **Exact failure scenario:** If a previous run left a `posts` entry for `test-reel-<today>` with `generation_status == "blocked"` (e.g., the render failed transiently), the next nightly will see it's not `"done"` and will seed a NEW `posts` entry with the same `id` (line 147–150 replaces the old one, which is fine), but it ALSO does not clean up the old `generation_jobs` entry for the same id. The `generation_jobs` list may then contain two entries with the same `id` (one blocked, one queued). `run_queued_jobs()` may pick the wrong one or run both, causing duplicate renders.
- **Minimal fix sketch:**
  ```python
  # Before seeding, remove ALL generation_jobs entries with same id:
  if isinstance(state.get("generation_jobs"), list):
      state["generation_jobs"] = [
          x for x in state["generation_jobs"]
          if not (isinstance(x, dict) and x.get("id") == job_id)]
  # (mirror what ensure_song_reel_job already does at lines 109–112)
  ```
- **Proof test:**
  ```python
  def test_ensure_reel_job_removes_stale_blocked_job():
      state = {"posts": [], "generation_jobs": [{"id": "test-reel-20261217", "generation_status": "blocked"}]}
      out = ensure_reel_job(state, {"ENSURE_REEL_JOB": "true"})
      assert len([j for j in state["generation_jobs"] if j["id"] == "test-reel-20261217"]) == 1
      assert state["generation_jobs"][0]["generation_status"] == "queued"
  ```

---

**FINDING 2.4 — MED — `run()` calls `process_approved_replies(state)` even when posting is locked (may send Telegram replies / DMs)**

- **File/Function/Line:** `nightly_run.py` → `run()` lines 279–283
- **Exact code line cited:**
  ```python
  from comment_dm_engine import process_approved_replies
  summary["reply_sends"] = process_approved_replies(state)
  ```
- **Exact failure scenario:** The docstring at line 18–20 says "APPROVED post ke auto-post plan — posting.py ke dono taale ... band hon toh dry-run, network bilkul nahi." However, `process_approved_replies(state)` is called unconditionally, with no check that `POSTING_ENABLED` is `"false"` or that `POSTING_NOT_BEFORE` is in the future. If `comment_dm_engine.process_approved_replies` sends Instagram DMs/YouTube replies (network) when it sees approved replies, this path could send external messages even though posting should be locked. The check must be enforced here, because this module is a caller of `process_approved_replies` and cannot assume the callee enforces the posting lock.
- **Minimal fix sketch:**
  ```python
  posting_locked = (env.get("POSTING_ENABLED", "false").lower() != "true") or \
                   (env.get("POSTING_NOT_BEFORE", "") == "2026-12-17" or
                    env.get("POSTING_NOT_BEFORE", "") > datetime.date.today().isoformat())
  if posting_locked:
      summary["reply_sends"] = [{"status": "dry_run", "note": "posting locked"}]
  else:
      summary["reply_sends"] = process_approved_replies(state)
  ```
- **Proof test:**
  ```python
  def test_reply_sends_not_called_when_posting_locked():
      calls = []
      # inject fake process_approved_replies that records calls
      out = run(env={"POSTING_ENABLED": "false"}, pack=pack, client=client, runners={...})
      assert calls == []
  ```

---

**FINDING 2.5 — MED — `nightly_run.run()` seed-forcing test reel after jobs ran can produce a race / double-run when `limit=1`**

- **File/Function/Line:** `nightly_run.py` → `run()` lines 244–256
- **Exact code line cited:**
  ```python
  extra = generation_jobs.run_queued_jobs(
      state, out_dir, env=env, runners=runners,
      uploader=uploader, limit=1, on_status=lambda st: client.upsert(st))
  ```
- **Exact failure scenario:** After forcing `ensure_reel_job`, the run calls `run_queued_jobs(state, ..., limit=1)`. If there are multiple queued jobs (e.g., the old blocked song job from a previous day, plus the new test-reel job), `limit=1` will run whichever the function considers first — not necessarily the test-reel. The summary only keeps `extra` items whose id startswith `"test-reel-"` (line 254), but if a non-test-reel job ran and succeeded, it's discarded from `jobs`, yet its side effects (e.g., posting/upload) already happened. This is a silent-success lie: the summary won't show that a song job ran, and the artifact may be uploaded to Supabase without being represented in `summary["generation_jobs"]`.
- **Minimal fix sketch:**
  ```python
  extra = generation_jobs.run_queued_jobs(...)
  jobs = jobs + extra   # include ALL extra jobs that ran
  ```
  Or better: re-fetch jobs from state after the second run.
- **Proof test:**
  ```python
  def test_second_run_jobs_are_all_recorded_in_summary():
      # force a non-test-reel queued job to exist; run with limit=1
      # Assert summary["generation_jobs"] contains that job's id
  ```

---

**FINDING 2.6 — LOW — `_nightly_thumbnails()` swallows exceptions but stores raw `str(e)` in `note`; could leak filesystem paths or secrets**

- **File/Function/Line:** `nightly_run.py` → `_nightly_thumbnails()` lines 53–58
- **Exact code line cited:**
  ```python
  r = {"channel": pr.get("channel"),
       "generation_status": "blocked", "route": "",
       "note": f"thumbnail fail: {type(e).__name__}: {e}"[:300], ...}
  ```
- **Exact failure scenario:** If `runner()` raises an exception whose string contains an absolute filesystem path (e.g., `/home/runner/work/channel-manager/...`), or, if in the future `env` were passed into the error, the secret (e.g., `SUPABASE_SERVICE_ROLE_KEY`), that string is written to `summary["thumbnails"]` and potentially to `nightly-summary.json`. This is a mild information-disclosure, not critical, but should be redacted.
- **Minimal fix sketch:**
  ```python
  note = f"thumbnail fail: {type(e).__name__}"
  # scrub any known secret values from str(e)
  safe_e = str(e)
  for key, val in env.items():
      if isinstance(val, str) and val and val in safe_e:
          safe_e = safe_e.replace(val, "<secret>")
  ```
- **Proof test:**
  ```python
  def test_thumbnail_error_note_redacts_secret():
      env = {"SECRET": "SECRET_VALUE"}
      # runner raises Exception("SECRET_VALUE")
      summary = _nightly_thumbnails(pack, env, None, tmpdir)
      assert "SECRET_VALUE" not in json.dumps(summary)
  ```

---

### FILE 3: `pipeline/telegram_alert.py`

---

**FINDING 3.1 — LOW — `send_alert()` returns `{"dry_run": True, "payload": payload}` in dry-run; the payload contains the chat ID but not the token — PASS for token, but error message on failure may leak the bot token via `opener` exceptions if `opener` is a custom callable throwing the URL**

- **File/Function/Line:** `telegram_alert.py` → `send_alert()` lines 37–81 (specifically lines 51–60)
- **Exact code line cited:**
  ```python
  def _once():
      if opener is not None:
          return opener(
              f"https://api.telegram.org/bot{token}/sendMessage", payload)
      ...
  ```
- **Exact failure scenario:** The `token` is embedded in the URL passed to `opener`. If `opener` is a custom test double (or a real network call fails), the exception from `opener(...)` may include the URL (with the token). The `except Exception as e` at line 72 redacts the token from `str(e)` via `.replace(token, "<token>")` — *but only for `str(e)`*, and only if the token string appears exactly. If urllib raises an `HTTPError` that has a `url` attribute (not in `str(e)`), the `HTTPError` branch at lines 65–71 returns `f"Telegram HTTP {e.code} ..."` without redaction, but it doesn't include the URL either. **PASS** on token redaction in this path. The only concern: if a future custom `opener` puts the token in a non-string attribute, line 74–75 does not scrub it. Verdict: PASS, but note as a low-priority hardening item.

---

**FINDING 3.2 — LOW — `alert_gate()` checks `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in env, but `send_alert()` builds the payload with `chat_id` even in dry-run — the payload's `chat_id` may be `<chat-id>` if not set — PASS, no leak.**

- **File/Function/Line:** `telegram_alert.py` → `send_alert()` line 44
- **Exact code line cited:**
  ```python
  payload = {"chat_id": env.get("TELEGRAM_CHAT_ID", "<chat-id>"),
             "text": full}
  ```
- **Exact failure scenario:** In dry-run mode, the returned payload contains the chat ID and the full text. If the payload is logged (e.g., printed by `__main__` at line 86), it exposes the chat ID — but that's not considered a secret in this codebase. The token is never included in the payload. **PASS.**

---

### Overall PASS/FAIL summary

| File | Finding | Severity | Verdict |
|------|---------|----------|---------|
| kaggle_api.py | 1.1 Duplicate push while running | HIGH | FAIL |
| kaggle_api.py | 1.2 Poll loop can hang / empty status | HIGH | FAIL |
| kaggle_api.py | 1.3 `build_notebook` injection | MED | FAIL |
| kaggle_api.py | 1.4 `extract_audio` wrong WAV | MED | FAIL |
| kaggle_api.py | 1.5 Error string leaks token | MED | FAIL |
| nightly_run.py | 2.1 No concurrency lock | HIGH | FAIL |
| nightly_run.py | 2.2 Silent success lie on upsert fail | HIGH | FAIL |
| nightly_run.py | 2.3 Duplicate job id on blocked seed | MED | FAIL |
| nightly_run.py | 2.4 `process_approved_replies` ignores posting lock | MED | FAIL |
| nightly_run.py | 2.5 Second-run jobs dropped from summary | MED | FAIL |
| nightly_run.py | 2.6 Thumbnail error note leaks path/secret | LOW | FAIL |
| telegram_alert.py | 3.1 Token redaction | LOW | PASS |
| telegram_alert.py | 3.2 Chat-ID in payload | LOW | PASS (by design) |

---

### Top-3 ranked fixes

1. **Add a concurrency lock / single-flight guard around `nightly_run.run()`** (Finding 2.1) — and by extension around `run_song_job` to avoid duplicate Kaggle pushes (Finding 1.1). Without this, the system can double-render, double-spend GPU, and corrupt state — the most damaging bug class in this review.

2. **Make `nightly_run.run()` record real synced/error state in the summary; never return a "synced: True" when `client.upsert(state)` failed** (Finding 2.2), and ensure `run()` cannot silently discard jobs that ran (Finding 2.5). Also wrap `_write` so file-write failures don't fake a failure after success.

3. **Enforce the posting lock at the `process_approved_replies` call site** (Finding 2.4) — verify `POSTING_ENABLED=false` / `POSTING_NOT_BEFORE` before ever calling anything that can send external messages, regardless of what the callee does.