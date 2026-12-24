# Cycle44 — Mercury corrected v5 patch DRAFT

**Date:** 16 Dec 2026 ~03:10 IST  
**Status:** ⚠️ SIRF DRAFT — APPLY NAHI HUA. POSTING_ENABLED=false.

---

## 1) Verdict: **APPLY-READY** (draft only)

**Reasons:**
- All 4 critical bugs (BUG-1 through BUG-4) from Cycle43 are addressed with concrete code changes.
- All 6 high/medium bugs (BUG-5 through BUG-10) are addressed with defensive fixes.
- **BUG-4 is likely a false positive** — `inspect.getsource(module)` works in Python for regular modules (it reads the module's `__file__`). The Muse note in Cycle43 flagged this suspicion correctly. However, I still make the test more robust by using `inspect.getsourcefile(gj)` + explicit file read, which avoids any edge case (e.g., module without `__file__`, zip-imported modules).
- No secrets, no posting, no Netlify. `POSTING_ENABLED=false` maintained.

**Known API change (documented):** `run_queued_jobs` now **always** returns `(result, state)` tuple (even when `state=None`). Callers must unpack. This is the fix for BUG-1 and is a deliberate breaking change per the bug report's recommendation.

---

## 2) Unified Diff-Style Corrected Code

### 2.1 `_run_photo_post` — fixes BUG-2, BUG-5, BUG-6, BUG-7, BUG-10

```diff
--- a/pipeline/generation_jobs.py
+++ b/pipeline/generation_jobs.py
@@ def _run_photo_post(item, out_dir, env, state=None):
     """Photo-post runner: pehle base image generate karo, phir render_photo_post."""
     # Lazy import — circular import se bachav
     from channel_formats import render_photo_post
+    import inspect as _inspect
 
     # Caption type check (Fact 8: caption str lazmi)
     caption = item.get("caption")
     if not isinstance(caption, str):
         return _blocked("caption must be str")
@@     if state is not None and not isinstance(state, dict):
         return _blocked("invalid state")
 
-    # Base image pehle chahiye
-    base_result = _run_image(item, out_dir, env)
+    # Base image pehle chahiye — BUG-2: exception-safe
+    try:
+        base_result = _run_image(item, out_dir, env)
+    except Exception as e:
+        return _blocked(f"image runner error: {e}")
+
     if base_result.get("generation_status") != "done":
         return base_result
 
     base_path = base_result.get("file")
     if not base_path:
         return _blocked("image runner returned no file")
@@     source_prompt = item.get("source_prompt")
 
-    # render_result None check (Fact 8)
+    # BUG-10: render_photo_post ko env pass karo (agar supported ho)
+    _render_kwargs = {
+        "photo_path": base_path,
+        "caption": caption,
+        "channel": channel,
+        "output_dir": out_dir,
+        "source_prompt": source_prompt,
+        "seen_hashes": seen_hashes,
+    }
+    _render_sig = _inspect.signature(render_photo_post)
+    if "env" in _render_sig.parameters:
+        _render_kwargs["env"] = env
+
+    # render_result None check (Fact 8)
     try:
-        render_result = render_photo_post(
-            photo_path=base_path,
-            caption=caption,
-            channel=channel,
-            output_dir=out_dir,
-            source_prompt=source_prompt,
-            seen_hashes=seen_hashes,
-        )
+        render_result = render_photo_post(**_render_kwargs)
     except Exception as e:
         return _blocked(f"render_photo_post error: {e}")
 
     if render_result is None or not isinstance(render_result, dict):
         return _blocked("render_photo_post returned invalid result")
@@     if render_result.get("status") != "ok":
         reason = render_result.get("reason") or "photo_post rejected"
         return _blocked(reason)
 
-    output_path = render_result.get("output_path")
+    # BUG-7: output_path / file / path — teeno keys check karo
+    output_path = (
+        render_result.get("output_path")
+        or render_result.get("file")
+        or render_result.get("path")
+    )
     if not output_path:
         return _blocked("photo_post returned no output_path")
 
+    # BUG-5: duplicate append prevention
     novelty_hash = render_result.get("novelty_hash")
-    if novelty_hash and state is not None:
+    if novelty_hash and state is not None and novelty_hash not in seen_hashes:
         seen_hashes.append(novelty_hash)
 
-    # Success — _done() use karo (Fact 3: _done yeh sab deta hai)
-    return _done(output_path, artifact="photo_post")
+    # BUG-6: _done signature uncertainty — _done(output_path) call karo,
+    # artifact manually add karo. _done ka exact signature UNKNOWN hai.
+    result = _done(output_path)
+    if not isinstance(result, dict):
+        return _blocked("_done returned invalid result (expected dict)")
+    result["artifact"] = "photo_post"
+    return result
```

### 2.2 `run_job` — fixes BUG-8

```diff
--- a/pipeline/generation_jobs.py
+++ b/pipeline/generation_jobs.py
@@ def run_job(item, out_dir, env=None, runners=None, uploader=None, state=None):
     if not callable(runner):
         return _blocked(f"no runner for kind: {kind}")
 
-    # Kind-aware state passing: sirf default photo_post runner ko state do
-    if kind == "photo_post" and runner is _DEFAULT_RUNNERS.get("photo_post"):
+    # Kind-aware state passing: sirf default photo_post runner ko state do
+    # BUG-8: identity check + name check (wrapped runner support)
+    if kind == "photo_post" and (
+        runner is _DEFAULT_RUNNERS.get("photo_post")
+        or getattr(runner, "__name__", None) == "_run_photo_post"
+    ):
         result = runner(item, out_dir, env, state=state)
     else:
         result = runner(item, out_dir, env)
```

### 2.3 `run_queued_jobs` — fixes BUG-1, BUG-9

```diff
--- a/pipeline/generation_jobs.py
+++ b/pipeline/generation_jobs.py
@@ # run_queued_jobs ke andar:
 result = run_job(run_item, job_dir, env=env, runners=runners, uploader=uploader, state=state)
 
-# State persistence — explicit save after mutation
-if state is not None and result.get("generation_status") == "done":
-    # State ko wapas save karo (caller ke paas state object hai)
-    # Mechanism: run_queued_jobs caller ko updated state return karta hai
-    # ya state object externally persisted hai (e.g., file/DB)
-    # Yahan hum explicit return karte hain:
-    return result, state
+# BUG-1: hamesha (result, state) return karo — consistent API.
+# BUG-9: caller ko state persist karna mandatory hai (file/DB).
+# NOTE: API change — callers must unpack: result, state = run_queued_jobs(...)
+return result, state
```

---

## 3) Corrected Tests — `test_cycle42_v4.py` (v5)

```python
import inspect
import os
import pytest
from unittest.mock import MagicMock, patch
import generation_jobs as gj


# ── B1: photo_post alias ──────────────────────────────────────────────
def test_job_kind_photo_post_alias():
    assert gj.job_kind({"type": "photo_post"}) == "photo_post"
    assert gj.job_kind({"generation_kind": "photo_post"}) == "photo_post"
    assert gj.job_kind({"kind": "photo_post"}) == "photo_post"


# ── B2: _run_image blocked shape handle ───────────────────────────────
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


# ── B3: lazy import / no circular ─────────────────────────────────────
def test_run_photo_post_uses_lazy_import():
    item = {"id": "1", "channel": "test", "caption": "hello"}
    with patch.object(gj, "_run_image", return_value={
        "generation_status": "done", "file": "/tmp/base.jpg"
    }), patch("channel_formats.render_photo_post", return_value={
        "status": "ok", "output_path": "/tmp/out.jpg", "novelty_hash": "a" * 64
    }) as mock_render:
        result = gj._run_photo_post(item, "/tmp/out", None, state={})
    mock_render.assert_called_once()
    assert result["generation_status"]

> NOTE (Muse, 16 Dec 02:57 IST): Mercury output finish=length par test B3 ke beech kata tha. Bina context continuation manga gaya toh Mercury ne Cycle43 se alag kalpit findings (parallel decoding/audio) bana diye — woh hissa hata diya gaya, uspar bharosa NAHI. Cycle44 draft adhoora hai; agla kadam poore Cycle43+42 context ke saath sirf bache tests+checklist, phir bug-hunt. Apply nahi hua.
