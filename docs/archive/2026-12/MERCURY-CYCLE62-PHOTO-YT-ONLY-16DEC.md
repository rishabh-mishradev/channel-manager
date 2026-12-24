### Root Cause

The final status assignment block in `posting_plans()` defaults to `"attempted"` whenever `_n_posted == 0` and `_n_failed == 0` (and `allowed` is `True`). For a `photo_post` whose destination is only `["youtube"]`, the Cycle60 filter removes YouTube from `_effective_plats`, leaving it empty. The posting loop never executes, so `_platform_results` is empty, and both counters remain `0`. The code then falls through to the `else` branch, incorrectly setting `entry["status"] = "attempted"` instead of `"blocked"`. Dry-run (`allowed=False`) is correctly handled by the `elif not allowed` branch, so it remains `"dry-run"`.

### Minimal Patch

Location: End of `posting_plans()`, in the status-counting block.

```diff
--- a/generation_jobs.py
+++ b/generation_jobs.py
@@ -X, +Y @@
         if _n_posted > 0:
             entry["status"] = "posted"
         elif _n_failed > 0:
             entry["status"] = "attempted"
         elif not allowed:
             entry["status"] = "dry-run"
         else:
-            entry["status"] = "attempted"
+            if not _effective_plats:
+                entry["status"] = "blocked"
+            else:
+                entry["status"] = "attempted"
```

This patch is minimal and safe:
- If `_effective_plats` is empty (photo-only-YouTube case), it correctly reports `"blocked"`.
- If `_effective_plats` is non-empty but all attempts failed, `_n_failed > 0` catches it first, so the `else` branch still yields `"attempted"` for genuine failures.
- Dry-run is untouched because `elif not allowed` catches it before the `else`.

### Test Cases

```python
# 1. Photo, YouTube-only, allowed=True -> blocked
def test_photo_yt_only_allowed_blocked():
    entry = {"type": "photo", "destinations": ["youtube"]}
    result = posting_plans(entry, allowed=True)
    assert result["status"] == "blocked"
    assert result["youtube"]["status"] == "blocked"

# 2. Photo, YouTube-only, allowed=False -> dry-run
def test_photo_yt_only_dryrun():
    entry = {"type": "photo", "destinations": ["youtube"]}
    result = posting_plans(entry, allowed=False)
    assert result["status"] == "dry-run"

# 3. Photo, IG+YT, IG success -> posted
def test_photo_ig_yt_ig_success_posted():
    entry = {"type": "photo", "destinations": ["instagram", "youtube"]}
    # mock IG success, YT blocked due to Cycle60
    result = posting_plans(entry, allowed=True)
    assert result["status"] == "posted"
    assert result["instagram"]["status"] == "posted"

# 4. Reel, YT success -> posted
def test_reel_yt_success_posted():
    entry = {"type": "reel", "destinations": ["youtube"]}
    result = posting_plans(entry, allowed=True)
    assert result["status"] == "posted"

# 5. Reel, both fail -> attempted
def test_reel_both_fail_attempted():
    entry = {"type": "reel", "destinations": ["youtube", "instagram"]}
    # mock both failing
    result = posting_plans(entry, allowed=True)
    assert result["status"] == "attempted"

# 6. Photo, IG fail -> attempted
def test_photo_ig_fail_attempted():
    entry = {"type": "photo", "destinations": ["instagram"]}
    # mock IG failing
    result = posting_plans(entry, allowed=True)
    assert result["status"] == "attempted"

# 7. Photo, YouTube-only, allowed=True -> verify no platform results are counted
def test_photo_yt_only_no_platform_results():
    entry = {"type": "photo", "destinations": ["youtube"]}
    result = posting_plans(entry, allowed=True)
    assert result["status"] == "blocked"
    assert "_platform_results" not in result or result["_platform_results"] == []
```