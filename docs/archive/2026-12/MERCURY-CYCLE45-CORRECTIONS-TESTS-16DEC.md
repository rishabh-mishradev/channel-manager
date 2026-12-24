# Mercury Cycle45 — Cycle44 corrections + tests B3 onward + checklist (16 Dec 2026 ~03:01 IST)

> Muse ne asal code facts (generation_jobs.py/channel_formats.py signatures) dekar karwaya. Draft hai, apply nahi hua, Muse-verify baaki.

## 1) CORRECTIONS

Every assumption in the Cycle44 draft that contradicts the actual facts:

1. **`_done` call** — Draft calls `_done(output_path)` then manually adds `result["artifact"] = "photo_post"`. Actual fact: `_done(path, artifact, extra=None)` — artifact is **REQUIRED positional**. Corrected line:
```python
return _done(output_path, "photo_post")
```

2. **`run_job` state parameter** — Draft's `run_job` signature includes `state=None` and passes it to the runner. Actual fact: `run_job(item, out_dir, env=None, runners=None, uploader=None)` — **NO state parameter**. Corrected: remove state from `run_job` entirely; `_run_photo_post` must receive state via a different mechanism (e.g., closure or partial) or the design must change.

3. **`run_queued_jobs` return type** — Draft changes it to always return `(result, state)`. Actual fact: signature is `run_queued_jobs(state, out_dir, env=None, runners=None, uploader=None, limit=None, on_status=None)` — state is **FIRST positional arg**, and the draft's proposed return change is not verified against actual behavior. Corrected: keep existing return behavior UNLESS verified; mark UNKNOWN.

4. **`render_photo_post` env kwarg** — Draft conditionally passes `env=env` via `inspect.signature`. Actual fact: `render_photo_post(photo_path, caption, channel, output_dir, source_prompt=None, seen_hashes=None)` — **NO env parameter**. Corrected: remove the env-inspection logic entirely; call with only the documented params.

5. **`_run_photo_post` signature** — Draft uses `(item, out_dir, env, state=None)`. Actual fact: no `_run_photo_post` exists yet, so signature is free — but since `run_job` has no state param, state must come from elsewhere (e.g., closure). Mark as design decision; do not claim run_job passes it.

## 2) TESTS (from B3 onward, max 8)

```python
# ── B3: _done called with artifact positional ─────────────────────────
def test_run_photo_post_done_called_with_artifact(tmp_path):
    item = {"id": "1", "channel": "test", "caption": "hello"}
    base = tmp_path / "base.jpg"
    base.write_bytes(b"fakeimage")
    out = tmp_path / "out.jpg"
    out.write_bytes(b"fakerender")
    with patch.object(gj, "_run_image", return_value={
        "generation_status": "done", "file": str(base)
    }), patch("channel_formats.render_photo_post", return_value={
        "status": "ok", "output_path": str(out), "novelty_hash": "a" * 64
    }), patch.object(gj, "_done", wraps=gj._done) as mock_done:
        result = gj._run_photo_post(item, str(tmp_path), None, state={})
    mock_done.assert_called_once_with(str(out), "photo_post")
    assert result["generation_status"] == "done"
    assert result["artifact"] == "photo_post"
    assert result["file"] == str(out)
    assert result["bytes"] == len(b"fakerender")


# ── B4: render_photo_post called WITHOUT env ──────────────────────────
def test_run_photo_post_render_no_env_kwarg(tmp_path):
    item = {"id": "1", "channel": "test", "caption": "hello"}
    base = tmp_path / "base.jpg"
    base.write_bytes(b"fakeimage")
    out = tmp_path / "out.jpg"
    out.write_bytes(b"fakerender")
    with patch.object(gj, "_run_image", return_value={
        "generation_status": "done", "file": str(base)
    }), patch("channel_formats.render_photo_post", return_value={
        "status": "ok", "output_path": str(out)
    }) as mock_render:
        gj._run_photo_post(item, str(tmp_path), None, state={})
    mock_render.assert_called_once()
    _, kwargs = mock_render.call_args
    assert "env" not in kwargs
    assert kwargs["photo_path"] == str(base)
    assert kwargs["caption"] == "hello"
    assert kwargs["channel"] == "test"
    assert kwargs["output_dir"] == str(tmp_path)


# ── B5: run_job has NO state parameter ───────────────────────────────
def test_run_job_signature_no_state():
    import inspect
    sig = inspect.signature(gj.run_job)
    assert "state" not in sig.parameters
    assert list(sig.parameters) == ["item", "out_dir", "env", "runners", "uploader"]


# ── B6: run_queued_jobs state is first positional ────────────────────
def test_run_queued_jobs_state_first_arg():
    import inspect
    sig = inspect.signature(gj.run_queued_jobs)
    params = list(sig.parameters)
    assert params[0] == "state"
    assert params[1] == "out_dir"


# ── B7: _done returns blocked for non-existent file ───────────────────
def test_done_blocked_on_missing_file(tmp_path):
    result = gj._done(str(tmp_path / "nope.jpg"), "photo_post")
    assert result["generation_status"] == "blocked"
    assert "file" not in result
    assert result["media_url"] == ""


# ── B8: _run_photo_post propagates _done blocked ─────────────────────
def test_run_photo_post_blocked_when_done_file_missing(tmp_path):
    item = {"id": "1", "channel": "test", "caption": "hello"}
    base = tmp_path / "base.jpg"
    base.write_bytes(b"fakeimage")
    missing = tmp_path / "missing.jpg"
    with patch.object(gj, "_run_image", return_value={
        "generation_status": "done", "file": str(base)
    }), patch("channel_formats.render_photo_post", return_value={
        "status": "ok", "output_path": str(missing)
    }):
        result = gj._run_photo_post(item, str(tmp_path), None, state={})
    assert result["generation_status"] == "blocked"
    assert "file" not in result


# ── B9: render_photo_post error → blocked ────────────────────────────
def test_run_photo_post_render_exception_blocked(tmp_path):
    item = {"id": "1", "channel": "test", "caption": "hello"}
    base = tmp_path / "base.jpg"
    base.write_bytes(b"fakeimage")
    with patch.object(gj, "_run_image", return_value={
        "generation_status": "done", "file": str(base)
    }), patch("channel_formats.render_photo_post", side_effect=RuntimeError("boom")):
        result = gj._run_photo_post(item, str(tmp_path), None, state={})
    assert result["generation_status"] == "blocked"
    assert "boom" in result["generation_error"]


# ── B10: _run_image exception → blocked ──────────────────────────────
def test_run_photo_post_image_exception_blocked(tmp_path):
    item = {"id": "1", "channel": "test", "caption": "hello"}
    with patch.object(gj, "_run_image", side_effect=RuntimeError("api down")):
        result = gj._run_photo_post(item, str(tmp_path), None, state={})
    assert result["generation_status"] == "blocked"
    assert "api down" in result["generation_error"]
```

## 3) APPLY CHECKLIST

Ordered, exact anchors — mark UNKNOWN where not verified:

1. **`pipeline/generation_jobs.py` — `_run_photo_post` definition** — Verify no existing function with this name exists (actual fact says none exists). If it does, anchor line for insertion after `_done` definition. **UNKNOWN: exact line number.**
2. **`pipeline/generation_jobs.py` — `_DEFAULT_RUNNERS` dict** — Verify `photo_post` key registration. Anchor: the dict literal. **UNKNOWN: exact line.**
3. **`pipeline/generation_jobs.py` — `run_job` function** — Verify current signature has NO state param (actual fact). Do NOT add state. Anchor: `def run_job(` line.
4. **`pipeline/generation_jobs.py` — `run_queued_jobs` function** — Verify state is first positional arg. Do NOT change return type without Muse verification of existing callers. Anchor: `def run_queued_jobs(` line.
5. **`pipeline/generation_jobs.py` — `_done` function** — Verify artifact is required positional. Anchor: `def _done(` line.
6. **`pipeline/channel_formats.py` — `render_photo_post` signature** — Verify NO env parameter. Anchor: `def render_photo_post(` line.
7. **`tests/test_generation_jobs.py` (or existing test file)** — Verify B1/B2 exist. Append B3–B10. Anchor: end of file.
8. **Run full pytest suite** — Ensure no existing tests break due to `_run_photo_post` addition. **UNKNOWN: existing test count and coverage.**
9. **Check `run_queued_jobs` callers** — Ensure state-first-arg change (if any) doesn't break callers. **UNKNOWN: caller locations.**

VERDICT: NOT-READY — the Cycle44 draft contradicts verified facts (state in run_job, env in render_photo_post, _done artifact positional) and requires design decisions on state flow that are unresolved.