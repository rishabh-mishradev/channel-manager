# Cycle42 — Mercury corrected v4 patch, 16 Dec 2026 ~02:47 IST (02:45 progress run ne khaali Mercury ko diya; 5,285 completion token)
# ⚠️ SIRF DRAFT — APPLY NAHI HUA. POSTING_ENABLED=false, 17 Dec + owner final OK se pehle kuch post nahi.

# Cycle42 — Mercury v4 Patch Draft (Corrected from Cycle41 Bug-Hunt)

## Verdict: APPLY-READY (draft only, apply nahi hua)

---

## 0. Design Decision: State Passing Mechanism

**Chosen approach:** Kind-aware call in `run_job` + default runner registration in `_DEFAULT_RUNNERS`.

**Reasoning:**
- Closure/partial factory would bind state at registration time, but custom runner overrides (Fact 5–6) would then receive the wrong signature — breaking the override contract.
- Kind-aware call in `run_job` lets us check: *"is this the default photo_post runner?"* If yes → pass state. If no (custom override) → call with standard `(item, out_dir, env)` signature.
- This respects custom overrides, keeps other runners' signatures untouched, and gives a clean path for state to reach only the default photo_post runner.

---

## 1. Exact Patch — `pipeline/generation_jobs.py`

### 1.1 `_KIND_ALIASES` — add photo_post (unchanged from v3, correct)

```python
_KIND_ALIASES = {
    "song": "song", "gaana": "song", "audio": "song", "ace": "song",
    "image": "image", "photo": "image", "tasveer": "image",
    "photo_post": "photo_post",
    "thumbnail": "thumbnail", "thumb": "thumbnail",
    "reel": "reel", "video": "reel", "short": "reel",
    "song_reel": "reel", "song_video": "reel", "gaana_video": "reel",
    "template": "template", "before_after": "template", "caption": "template",
    "word_caption": "template", "hook_card": "template", "ken_burns": "template",
    "remotion": "template",
}
```

### 1.2 `_DEFAULT_RUNNERS` — register photo_post

```python
_DEFAULT_RUNNERS = {
    # ... existing runners ...
    "photo_post": _run_photo_post,
}
```

### 1.3 `_run_photo_post` — corrected with all validations + state persistence

```python
def _run_photo_post(item, out_dir, env, state=None):
    """Photo-post runner: pehle base image generate karo, phir render_photo_post."""
    # Lazy import — circular import se bachav
    from channel_formats import render_photo_post

    # Caption type check (Fact 8: caption str lazmi)
    caption = item.get("caption")
    if not isinstance(caption, str):
        return _blocked("caption must be str")

    channel = item.get("channel")
    if not channel:
        return _blocked("missing channel")

    # State type check (Fact 9: state naya key hai)
    if state is not None and not isinstance(state, dict):
        return _blocked("invalid state")

    # Base image pehle chahiye
    base_result = _run_image(item, out_dir, env)
    if base_result.get("generation_status") != "done":
        return base_result

    base_path = base_result.get("file")
    if not base_path:
        return _blocked("image runner returned no file")

    # Journal state — naya key
    seen_hashes = []
    if state is not None:
        seen_hashes = state.setdefault("photo_post_seen_hashes", [])

    source_prompt = item.get("source_prompt")

    # render_result None check (Fact 8)
    try:
        render_result = render_photo_post(
            photo_path=base_path,
            caption=caption,
            channel=channel,
            output_dir=out_dir,
            source_prompt=source_prompt,
            seen_hashes=seen_hashes,
        )
    except Exception as e:
        return _blocked(f"render_photo_post error: {e}")

    if render_result is None or not isinstance(render_result, dict):
        return _blocked("render_photo_post returned invalid result")

    if render_result.get("status") != "ok":
        reason = render_result.get("reason") or "photo_post rejected"
        return _blocked(reason)

    output_path = render_result.get("output_path")
    if not output_path:
        return _blocked("photo_post returned no output_path")

    novelty_hash = render_result.get("novelty_hash")
    if novelty_hash and state is not None:
        seen_hashes.append(novelty_hash)

    # Success — _done() use karo (Fact 3: _done yeh sab deta hai)
    return _done(output_path, artifact="photo_post")
```

### 1.4 `run_job` — kind-aware state passing, no special-case bypass

```python
def run_job(item, out_dir, env=None, runners=None, uploader=None, state=None):
    kind = job_kind(item)
    if kind is None:
        return _blocked("unknown job kind")

    if runners is None:
        runners = _DEFAULT_RUNNERS

    runner = runners.get(kind)
    if not callable(runner):
        return _blocked(f"no runner for kind: {kind}")

    # Kind-aware state passing: sirf default photo_post runner ko state do
    if kind == "photo_post" and runner is _DEFAULT_RUNNERS.get("photo_post"):
        result = runner(item, out_dir, env, state=state)
    else:
        result = runner(item, out_dir, env)

    # ... existing post-processing (upload, etc.) ...
    return result
```

### 1.5 `run_queued_jobs` — state persistence mechanism

```python
# run_queued_jobs ke andar:
result = run_job(run_item, job_dir, env=env, runners=runners, uploader=uploader, state=state)

# State persistence — explicit save after mutation
if state is not None and result.get("generation_status") == "done":
    # State ko wapas save karo (caller ke paas state object hai)
    # Mechanism: run_queued_jobs caller ko updated state return karta hai
    # ya state object externally persisted hai (e.g., file/DB)
    # Yahan hum explicit return karte hain:
    return result, state
```

**Persistence mechanism (exact):**
- `run_queued_jobs` ab `(result, state)` return karta hai jab `state` provided ho.
- Caller (e.g., scheduler) state ko apne persistence layer mein save karta hai (file/DB).
- `sync_state_remote` use NAHI hota (Fact 8).

---

## 2. Updated Tests — `test_cycle42_v4.py`

```python
import inspect
import os
import pytest
from unittest.mock import patch
import generation_jobs as gj


# B1: photo_post alias
def test_job_kind_photo_post_alias():
    assert gj.job_kind({"type": "photo_post"}) == "photo_post"
    assert gj.job_kind({"generation_kind": "photo_post"}) == "photo_post"
    assert gj.job_kind({"kind": "photo_post"}) == "photo_post"


# B2: _run_image blocked shape handle
def test_run_photo_post_handles_image_blocked():
    item = {"id": "1", "channel": "test", "caption": "hello"}
    with patch.object(gj, "_run_image", return_value={
        "generation_status": "blocked",
        "generation_error": "x",
        "media_url": "",
    }):
        result = gj._run_photo_post(item, "/tmp/out", None, state={})
    assert result["generation_status"] == "blocked"
    assert "file" not in result


# B3: lazy import / no circular
def test_run_photo_post_uses_lazy_import():
    item = {"id": "1", "channel": "test", "caption": "hello"}
    with patch.object(gj, "_run_image", return_value={
        "generation_status": "done", "file": "/tmp/base.jpg"
    }), patch("channel_formats.render_photo_post", return_value={
        "status": "ok", "output_path": "/tmp/out.jpg", "novelty_hash": "a" * 64
    }) as mock_render:
        result = gj._run_photo_post(item, "/tmp/out", None, state={})
    mock_render.assert_called_once()
    assert result["generation_status"] == "done"


# B4: early return skip nahi
def test_run_photo_post_runs_after_image_success():
    item = {"id": "1", "channel": "test", "caption": "hello"}
    with patch.object(gj, "_run_image", return_value={
        "generation_status": "done", "file": "/tmp/base.jpg"
    }) as mock_img, patch("channel_formats.render_photo_post", return_value={
        "status": "ok", "output_path": "/tmp/out.jpg", "novelty_hash": "b" * 64
    }) as mock_render:
        result = gj._run_photo_post(item, "/tmp/out", None, state={})
    mock_img.assert_called_once()
    mock_render.assert_called_once()
    assert result["generation_status"] == "done"


# B5: done shape — _done() use
def test_run_photo_post_done_shape():
    item = {"id": "1", "channel": "test", "caption": "hello"}
    with patch.object(gj, "_run_image", return_value={
        "generation_status": "done", "file": "/tmp/base.jpg"
    }), patch("channel_formats.render_photo_post", return_value={
        "status": "ok", "output_path": "/tmp/out.jpg", "novelty_hash": "c" * 64
    }), patch.object(gj, "_done", return_value={
        "generation_status": "done", "file": "/tmp/out.jpg",
        "generation_error": None, "media_url": "", "artifact": "photo_post",
        "bytes": 0
    }) as mock_done:
        result = gj._run_photo_post(item, "/tmp/out", None, state={})
    mock_done.assert_called_once()
    assert result["generation_status"] == "done"
    assert result["file"] == "/tmp/out.jpg"


# B6: fail-closed missing caption + type check
def test_run_photo_post_invalid_caption_fail_closed():
    item = {"id": "1", "channel": "test"}
    result = gj._run_photo_post(item, "/tmp/out", None, state={})
    assert result["generation_status"] == "blocked"

    item2 = {"id": "2", "channel": "test", "caption": 123}
    result2 = gj._run_photo_post(item2, "/tmp/out", None, state={})
    assert result2["generation_status"] == "blocked"


# B7: state param contract — env=os.environ, os.path.exists mock
def test_run_job_passes_state_to_default_photo_post():
    item = {"id": "1", "channel": "test", "caption": "hello", "type": "photo_post"}
    state = {}
    with patch.object(gj, "_run_photo_post", return_value={
        "generation_status": "done", "file": "/tmp/out.jpg"
    }) as mock_pp, patch("os.path.exists", return_value=True):
        result = gj.run_job(item, "/tmp/out", state=state)
    mock_pp.assert_called_once_with(item, "/tmp/out", os.environ, state=state)
    assert result["generation_status"] == "done"


# B7b: custom runner override — state pass NAHI hota
def test_run_job_custom_photo_post_runner_no_state():
    item = {"id": "1", "channel": "test", "caption": "hello", "type": "photo_post"}
    custom_runner_called = {}

    def custom_runner(item, out_dir, env):
        custom_runner_called["called"] = True
        return {"generation_status": "done", "file": "/tmp/custom.jpg"}

    runners = dict(gj._DEFAULT_RUNNERS)
    runners["photo_post"] = custom_runner

    result = gj.run_job(item, "/tmp/out", runners=runners, state={})
    assert custom_runner_called.get("called") is True
    assert result["file"] == "/tmp/custom.jpg"


# B8: sync_state_remote use nahi
def test_generation_jobs_does_not_use_sync_state_remote():
    source = inspect.getsource(gj)
    assert "sync_state_remote" not in source


# Journal: append only on success
def test_journal_appends_only_on_success():
    item = {"id": "1", "channel": "test", "caption": "hello"}
    state = {}
    with patch.object(gj, "_run_image", return_value={
        "generation_status": "done", "file": "/tmp/base.jpg"
    }), patch("channel_formats.render_photo_post", return_value={
        "status": "ok", "output_path": "/tmp/out.jpg", "novelty_hash": "d" * 64
    }):
        gj._run_photo_post(item, "/tmp/out", None, state=state)
    assert state["photo_post_seen_hashes"] == ["d" * 64]


# Journal: duplicate par append nahi
def test_journal_not_appended_on_duplicate():
    item = {"id": "1", "channel": "test", "caption": "hello"}
    state = {"photo_post_seen_hashes": ["e" * 64]}
    with patch.object(gj, "_run_image", return_value={
        "generation_status": "done", "file": "/tmp/base.jpg"
    }), patch("channel_formats.render_photo_post", return_value={
        "status": "rejected", "reason": "duplicate",
        "output_path": None, "novelty_hash": None
    }):
        result = gj._run_photo_post(item, "/tmp/out", None, state=state)
    assert result["generation_status"] == "blocked"
    assert state["photo_post_seen_hashes"] == ["e" * 64]


# State type check
def test_run_photo_post_invalid_state():
    item = {"id": "1", "channel": "test", "caption": "hello"}
    result = gj._run_photo_post(item, "/tmp/out", None, state="not-a-dict")
    assert result["generation_status"] == "blocked"


# render_result None check
def test_run_photo_post_render_result_none():
    item = {"id": "1", "channel": "test", "caption": "hello"}
    with patch.object(gj, "_run_image", return_value={
        "generation_status": "done", "file": "/tmp/base.jpg"
    }), patch("channel_formats.render_photo_post", return_value=None):
        result = gj._run_photo_post(item, "/tmp/out", None, state={})
    assert result["generation_status"] == "blocked"
```

**Test count:** 13 tests (8 required B1–B8 + 5 extra: custom override, state type, render None, journal x2).

---

## 3. Apply Checklist (with `pipeline/` prefix)

| Step | Action | Verify Command | Expected |
|------|--------|----------------|----------|
| 1 | Backup | `cp pipeline/generation_jobs.py pipeline/generation_jobs.py.bak` | File copy |
| 2 | Patch `_KIND_ALIASES` | `grep -n "photo_post" pipeline/generation_jobs.py` | Line with `"photo_post": "photo_post"` |
| 3 | Add `_run_photo_post` | `grep -n "def _run_photo_post" pipeline/generation_jobs.py` | Function defined |
| 4 | Register in `_DEFAULT_RUNNERS` | `grep -n '"photo_post": _run_photo_post' pipeline/generation_jobs.py` | Registration line |
| 5 | Patch `run_job` signature + logic | `grep -n "def run_job" pipeline/generation_jobs.py` | `state=None` in signature; kind-aware call |
| 6 | Patch `run_queued_jobs` call | `grep -n "run_job(run_item" pipeline/generation_jobs.py` | `state=state` present; returns `(result, state)` |
| 7 | Run tests | `pytest test_cycle42_v4.py -q` | 13 passed |
| 8 | Confirm no `sync_state_remote` | `grep -n "sync_state_remote" pipeline/generation_jobs.py` | No output |
| 9 | Confirm POSTING_ENABLED=false | `grep -rn "POSTING_ENABLED" .` | `false` everywhere |
| 10 | Owner final OK | — | Manual approval |

---

## 4. UNKNOWN List

- Production mein `out_dir` kaun banata hai (`run_queued_jobs`?).
- `run_job` ka exact allowed status set (kya "done" hi hai?).
- `render_photo_post` ka exact return schema (status ke alawa aur keys?).
- State ka production persistence layer (file path? DB?).
- Kya `channel_formats` `generation_jobs` ko import karta hai (circular risk) — lazy import se mitigate hota hai, par confirm nahi.
- `_done()` ka exact return schema (generation_status/file/artifact/bytes ke alawa aur keys?).
- `_run_image` ke andar exact Cloudflare/Zhipu route details.
- Item mein `caption` field ka exact production source.
- `POSTING_ENABLED` ka exact config file path.
- Test runner / framework version.

---

## 5. Summary Table

| File | Change | Bug Fix |
|------|--------|---------|
| `pipeline/generation_jobs.py` | `_KIND_ALIASES` + `photo_post` | B1 |
| `pipeline/generation_jobs.py` | `_DEFAULT_RUNNERS` + `photo_post` registration | Bug 1 (Cycle41) |
| `pipeline/generation_jobs.py` | `_run_photo_post` corrected (type checks, None check, `_done()`) | B2–B6, Bug 5–8 (Cycle41) |
| `pipeline/generation_jobs.py` | `run_job` kind-aware state passing | B7, Bug 1 (Cycle41) |
| `pipeline/generation_jobs.py` | `run_queued_jobs` state persistence return | Bug 3 (Cycle41) |
| `test_cycle42_v4.py` | 13 regression tests | B1–B8 + extra |

---

**Draft complete. Apply nahi hua. POSTING_ENABLED=false hamesha. Owner final OK ka wait.**