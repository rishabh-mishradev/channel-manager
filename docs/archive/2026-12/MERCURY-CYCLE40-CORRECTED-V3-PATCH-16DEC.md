# Cycle40 — Mercury, 16 Dec 2026 ~02:37 IST (is run ne khaali Mercury ko Cycle39 ke baad diya; 13,220 completion token)
# ⚠️ SIRF DRAFT — APPLY NAHI HUA. POSTING_ENABLED=false, 17 Dec + owner final OK se pehle kuch post nahi.

## 0. Verdict + Bug Table

**Verdict:** Cycle38 ka design direction sahi tha, par Cycle39 ke 8 apply-blocking bugs ko fix karte hue v3 draft tayyar hai — sirf draft, apply nahi hua.

| Bug | v3 mein kya badla | Fact |
|-----|-------------------|------|
| B1 | `_KIND_ALIASES` mein `"photo_post": "photo_post"` add kiya | 1, 2 |
| B2 | `_run_image` / `_blocked` ke asal return shapes ke hisaab se handling; `render_photo_post` result ko `generation_status`/`file` mein map kiya | 3, 6 |
| B3 | `channel_formats` ka import `_run_photo_post` ke andar lazy kiya | 6 |
| B4 | `_run_photo_post` sirf `_run_image` ke `done` ke baad chalta hai; early return nahi | 3, 4 |
| B5 | Tests asal return shapes par based hain; count explicitly likha | 3, 6 |
| B6 | Sahi variable names: `caption`, `channel`, `source_prompt`, `novelty_hash` | 6, 9 |
| B7 | `run_job` mein optional `state=None` param add; `run_queued_jobs` se pass | 4, 5 |
| B8 | `sync_state_remote` ko `generation_jobs` mein use nahi karte | 8 |

---

## 1. Exact Patch

### 1.1 `generation_jobs.py` — `_KIND_ALIASES` (line ~46)

**Before:**
```python
_KIND_ALIASES = {
    "song": "song", "gaana": "song", "audio": "song", "ace": "song",
    "image": "image", "photo": "image", "tasveer": "image",
    "thumbnail": "thumbnail", "thumb": "thumbnail",
    "reel": "reel", "video": "reel", "short": "reel",
    "song_reel": "reel", "song_video": "reel", "gaana_video": "reel",
    "template": "template", "before_after": "template", "caption": "template",
    "word_caption": "template", "hook_card": "template", "ken_burns": "template",
    "remotion": "template",
}
```

**After:**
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

### 1.2 `generation_jobs.py` — naya `_run_photo_post` function

`_run_image` ke baad add karo:

```python
def _run_photo_post(item, out_dir, env, state=None):
    """Photo-post runner: pehle base image generate karo, phir render_photo_post."""
    # Lazy import — circular import se bachav
    from channel_formats import render_photo_post

    caption = item.get("caption")
    if caption is None:
        return _blocked("missing caption")

    channel = item.get("channel")
    if not channel:
        return _blocked("missing channel")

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

    if render_result.get("status") != "ok":
        reason = render_result.get("reason") or "photo_post rejected"
        return _blocked(reason)

    output_path = render_result.get("output_path")
    if not output_path:
        return _blocked("photo_post returned no output_path")

    novelty_hash = render_result.get("novelty_hash")
    if novelty_hash and state is not None:
        seen_hashes.append(novelty_hash)

    return {"generation_status": "done", "file": output_path}
```

### 1.3 `generation_jobs.py` — `run_job` signature + logic (line ~1521)

**Before:**
```python
def run_job(item, out_dir, env=None, runners=None, uploader=None):
    kind = job_kind(item)
    runner = runners[kind]
    result = runner(item, out_dir, env)
    ...
```

**After:**
```python
def run_job(item, out_dir, env=None, runners=None, uploader=None, state=None):
    kind = job_kind(item)
    if kind is None:
        return _blocked("unknown job kind")

    if kind == "photo_post":
        result = _run_photo_post(item, out_dir, env, state=state)
    else:
        runner = runners[kind]
        result = runner(item, out_dir, env)
    ...
```

### 1.4 `generation_jobs.py` — `run_queued_jobs` call (line ~2435)

**Before:**
```python
result = run_job(run_item, job_dir, env=env, runners=runners, uploader=uploader)
```

**After:**
```python
result = run_job(run_item, job_dir, env=env, runners=runners, uploader=uploader, state=state)
```

---

## 2. Tests

File: `test_cycle40_v3.py`

```python
import inspect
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


# B5: done shape
def test_run_photo_post_done_shape():
    item = {"id": "1", "channel": "test", "caption": "hello"}
    with patch.object(gj, "_run_image", return_value={
        "generation_status": "done", "file": "/tmp/base.jpg"
    }), patch("channel_formats.render_photo_post", return_value={
        "status": "ok", "output_path": "/tmp/out.jpg", "novelty_hash": "c" * 64
    }):
        result = gj._run_photo_post(item, "/tmp/out", None, state={})
    assert result["generation_status"] == "done"
    assert result["file"] == "/tmp/out.jpg"


# B6: fail-closed missing caption
def test_run_photo_post_missing_caption_fail_closed():
    item = {"id": "1", "channel": "test"}
    result = gj._run_photo_post(item, "/tmp/out", None, state={})
    assert result["generation_status"] == "blocked"


# B7: state param contract
def test_run_job_passes_state_to_photo_post():
    item = {"id": "1", "channel": "test", "caption": "hello", "type": "photo_post"}
    state = {}
    with patch.object(gj, "_run_photo_post", return_value={
        "generation_status": "done", "file": "/tmp/out.jpg"
    }) as mock_pp:
        result = gj.run_job(item, "/tmp/out", state=state)
    mock_pp.assert_called_once_with(item, "/tmp/out", None, state=state)
    assert result["generation_status"] == "done"


# B8: sync_state_remote use nahi
def test_generation_jobs_does_not_use_sync_state_remote():
    source = inspect.getsource(gj)
    assert "sync_state_remote" not in source


# Extra: journal append only on success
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


# Extra: duplicate par append nahi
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
```

**Test count:** 10 tests (8 required B1–B8 + 2 extra journal tests).

---

## 3. Apply Checklist

| Step | Action | Verify Command | Expected |
|------|--------|----------------|----------|
| 1 | Backup `generation_jobs.py` | `cp generation_jobs.py generation_jobs.py.bak` | File copy |
| 2 | Patch `_KIND_ALIASES` | `grep -n "photo_post" generation_jobs.py` | Line with `"photo_post": "photo_post"` |
| 3 | Add `_run_photo_post` | `grep -n "def _run_photo_post" generation_jobs.py` | Function defined |
| 4 | Patch `run_job` signature | `grep -n "def run_job" generation_jobs.py` | `state=None` in signature |
| 5 | Patch `run_queued_jobs` call | `grep -n "run_job(run_item" generation_jobs.py` | `state=state` present |
| 6 | Run tests | `pytest test_cycle40_v3.py -q` | 10 passed |
| 7 | Confirm no `sync_state_remote` | `grep -n "sync_state_remote" generation_jobs.py` | No output |
| 8 | Confirm POSTING_ENABLED=false | `grep -rn "POSTING_ENABLED" .` | `false` everywhere |
| 9 | Owner final OK | — | Manual approval |

---

## 4. UNKNOWN List

- `_done` return mein `generation_status`/`file` ke alawa exact keys.
- `_run_image` ke andar exact Cloudflare/Zhipu route details.
- Item mein `caption` field ka exact production source.
- `channel_formats` import graph — kya woh `generation_jobs` import karta hai.
- `POSTING_ENABLED` ka exact config file path.
- Test runner / framework version.
- `runners` dict ka default value jab `None` ho.

---

## 5. Summary Table

| File | Change | Bug Fix |
|------|--------|---------|
| `generation_jobs.py` | `_KIND_ALIASES` + `photo_post` | B1 |
| `generation_jobs.py` | `_run_photo_post` naya function | B2, B3, B4, B6 |
| `generation_jobs.py` | `run_job` + `state=None` | B7 |
| `generation_jobs.py` | `run_queued_jobs` call update | B7 |
| `test_cycle40_v3.py` | 10 regression tests | B1–B8 + extra |

---

Draft complete. Apply nahi hua. Owner final OK ka wait. POSTING_ENABLED=false hamesha.