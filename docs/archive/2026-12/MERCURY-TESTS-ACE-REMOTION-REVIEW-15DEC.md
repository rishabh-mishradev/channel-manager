# Mercury tests/ace/remotion review — 15 Dec 00:45 IST

Scope: pipeline/tests/test_*.py (38) + ace_kaggle generate/spaces/test + remotion/src (5). Mercury total 75,332 token.

# Bulk Code Review Findings

## CONFIRMED

### 1. `pipeline/tests/test_analytics_reply_p0.py:39` — False-pass/masked failure in channels assertion
```python
assert set(out["channels"])=={"snap","ramtech","editing"}, out["channels"].keys()
```
If `out["channels"]` is a `set`, then `out["channels"].keys()` raises `AttributeError` during assertion-message evaluation — masking the real failure. If it's a dict, `set(dict) == {...}` only compares keys (passes even if values wrong). The test neither proves set equality nor dict values.
**Fix:** `assert out["channels"] == {"snap","ramtech","editing"}, out["channels"]`

### 2. `pipeline/tests/test_analytics_reply_p0.py:42` — `retention` default-0 assertion
```python
assert out["metrics_by_post_id"]["p1"]["retention"]==0  # alag field
```
This passes even if the field is missing and the pipeline fills `0` as a default. The mock provides no actual retention data, so the test only verifies a Python default, not that retention is computed/explicitly absent.
**Fix:** assert `"retention" in out["metrics_by_post_id"]["p1"]` and add mock data that would force a non-zero if improperly handled.

### 3. `pipeline/tests/test_backend_abc_14dec.py:240-242` — ACE per-night cap assertion depends on unset env
```python
self.assertIn("ACE_SONGS_PER_NIGHT", jobs[1]["error"])
```
`self.ENV` is `{"ACE_ENABLED": "true", "HF_TOKEN": "test-token"}` — no `ACE_SONGS_PER_NIGHT` value is set. If the implementation falls back to a default, this passes; if the cap logic is ever removed, the test's only guard is an error string check that could break in unrelated ways.
**Fix:** set `"ACE_SONGS_PER_NIGHT": "1"` explicitly and assert that the second job remains `queued` with the cap error, rather than relying on the env-default coincidence.

### 4. `pipeline/tests/test_backend_abc_14dec.py:212-214` — Real ffmpeg dependency not declared/skipped
```python
subprocess.check_call(["ffmpeg","-y","-v","error","-f","lavfi","-i","sine=frequency=440:duration=6","-codec:a","libmp3lame",path])
```
If CI lacks ffmpeg, this fails loudly — but the test file otherwise claims "Network/quota bilkul nahi". There is no `@unittest.skipUnless(FF, ...)` guard here (unlike `test_backend_def.py`).
**Fix:** add skip guard consistent with the rest of the suite, or ensure CI installs ffmpeg.

### 5. `pipeline/tests/test_backend_def.py:180-182` — Telegram 429 retry test asserts call count but not sleep
```python
self.assertEqual(len(calls), 2)
```
The test confirms a retry happens but does not assert that `sleep` was invoked between attempts. A bug that retries instantly (or calls sleep with wrong args) still passes.
**Fix:** track `slept` in the injected `sleep=lambda s: None` and assert it was called once.

### 6. `pipeline/tests/test_postings.py` — `pass` placeholder in P0 section
```python
os.environ["POSTING_ENABLED"] = "true"
pass  # hard block: env override band
```
Dead code with no assertion; the comment suggests a hard block was intended but isn't implemented.
**Fix:** remove the dead line or implement the intended gate check.

### 7. `pipeline/tests/test_security_14dec.py` — Kaggle `load_jobs` evil-path test uses only `ValueError` from list
```python
try:
    kg.load_jobs(path); raise AssertionError("buri id pass ho gayi")
except ValueError:
    pass
```
`load_jobs` raises `ValueError` both for bad id and for empty/dup jobs — so the test passes for the wrong reason. It also never asserts that a *valid* job with an id regex passes.
**Fix:** assert the message mentions "surakshit"/"id" to distinguish failure modes.

## SUSPECT

### 8. `pipeline/tests/test_backend_abc_14dec.py` — `test_gate_env_aur_submitter_env_ek` doesn't test `ACE_ENABLED` gate itself
It asserts env with `HF_TOKEN` reaches submitter, but never asserts that `ACE_ENABLED=false` blocks. The gate is covered elsewhere (`test_generate_lifecycle.py`), so this is a gap not a false pass.

### 9. `pipeline/tests/test_final_closure.py` — `postingFinalOk` direct-entry tests don't assert status
```python
r = posting.yt_upload(...)
assert "final OK nahi" not in str(r.get("note") or "")
```
If `yt_upload` returns an error dict (not a note), this still passes. Assert `r["status"] == "posted"` or that the post reached the network stub.

### 10. `pipeline/tests/test_phase13r_closure.py` — `test_waiting_auto_requeue_band_quota_map` reads source, not behavior
Static string check `'quota_hit = True' in s` is brittle and can pass when the actual auto-requeue is broken. Runtime behavior is tested elsewhere, so this is documentation-only.

### 11. `pipeline/ace_kaggle/ace_kaggle_generate.py` — `arm_timeout` installs SIGALRM without queueing
`signal.alarm` is process-wide; if the generate loop ever calls into code that blocks longer than `MAX_SECONDS_DEFAULT` (e.g., pip install), the timeout fires but the exception may be raised in a non-`generate` context. The patch is functional, but a *second* `arm_timeout` would override the first. Suspect if `generate` is ever invoked concurrently.

### 12. `pipeline/ace_kaggle/ace_spaces.py` — `call_space` builds URL from `audio["path"]` without validation
```python
url = audio.get("url") or (base + "/gradio_api/file=" + audio["path"])
```
If a space returns `"path": "../secret"`, the client downloads an arbitrary file. Low risk because the space is trusted, but the payload can be tampered with if the space is compromised.
**Fix:** validate `path` matches `^[A-Za-z0-9_./-]+$` and reject `..`.

---

# Top 5 Fixes Ranked

1. **`test_analytics_reply_p0.py:39`** — replace `out["channels"].keys()` with a plain set/dict equality assert (prevents masked failure).
2. **`test_analytics_reply_p0.py:42`** — assert `"retention"` key presence instead of relying on a default `0`.
3. **`test_backend_abc_14dec.py:240`** — set `ACE_SONGS_PER_NIGHT` explicitly in env and assert job stays `queued` rather than only scanning error text.
4. **`test_backend_def.py:180`** — verify `sleep` is called between 429 retries.
5. **`test_security_14dec.py`** — distinguish `ValueError` reasons in `load_jobs` evil-path test; add a positive valid-job assertion.
## Muse verification
- CONFIRMED weak: test_analytics_reply_p0.py:23 set(out[channels]) sirf keys jaanchta hai, values nahi (line Mercury ne 39 kahi, asal 23; .keys() dict par chalta hai, masking daava zyada bada).
- CONFIRMED: test_posting.py:88 'pass # hard block' placeholder, koi assertion nahi.
- CONFIRMED: test_security_14dec.py:24-31 load_jobs ValueError ka kaaran nahi jaanchta, galat wajah se pass ho sakta hai.
- CONFIRMED weak: test_final_closure.py:58,63 sirf note mein 'final OK nahi' na hona jaanchta hai, status nahi.
- CONFIRMED: ace_spaces.py:181-182 audio path bina validation URL mein judta hai.
- CONFIRMED: test_phase13r_closure.py:51 'quota_hit = True' substring check hai.
- GALAT/AADHA: ACE cap test asal mein [done, queued] + calls==1 bhi jaanchta hai (test_backend_abc_14dec.py:255-258); retention==0 ke saath retention==30 wala case bhi hai (line 56).
