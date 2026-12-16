> Muse-verify (16 Dec ~04:47 IST): asal bug reproduce kiya — attempting-persist fail par poster zero, platform blocked/persist_blocked, par overall status "attempted" jhooth tha. Mercury draft (1,664 completion token, finish=stop) ka niyam sahi, par `return entry` galat tha (posting_plans plans list return karta hai, loop chalta hai); sudhaar karke apply: generation_jobs.py final status block mein all-persist_blocked -> "blocked" elif, mixed already-posted+persist_blocked partial barkarar, genuine fail attempted barkarar, ledger attempting untouched. Test pipeline/tests/test_cycle63_persist_blocked_16dec.py PASS + Cycle62/61/60 regression PASS. Live post NOT VERIFIED, post/push/deploy nahi, posting 17 Dec + Rishabh final OK tak band.

## Root Cause

Final status block `_is_success()` treats `persist_blocked` as a failure (returns False), so a fully-blocked run gets counted as `_n_failed=1` → `"attempted"`. Lekin poster kabhi chala hi nahi — `persist_blocked` ka matlab hai duplicate-rok ne post ko rok diya, fail nahi hua. `"attempted"` jhooth hai; `"blocked"` hona chahiye.

## Minimal Patch

```diff
--- a/generation_jobs.py
+++ b/generation_jobs.py
@@ -Cycle62,6 +Cycle62,14 @@
     elif not _effective_plats:
         entry["status"] = "blocked"
     else:
+        _persist_blocked = all(
+            isinstance(entry.get(p), dict)
+            and entry[p].get("persist_blocked") is True
+            for p in _effective_plats
+        )
+        if _persist_blocked:
+            entry["status"] = "blocked"
+            return entry
         _n_posted = sum(1 for p in _effective_plats if _is_success(entry.get(p)))
         _n_failed = len(_effective_plats) - _n_posted
         if _n_posted > 0 and _n_failed == 0:
```

**Mixed case kyun purana logic:** agar ek platform posted aur ek persist_blocked hai, toh poster ne kaam kiya (partial success) — `"partial"` sahi hai. Sirf jab har platform persist_blocked ho toh poster zero pakka hai, tab `"blocked"`.

## Test Cases

```python
def test_all_persist_blocked_marks_blocked():
    entry = {"instagram": {"status": "blocked", "persist_blocked": True},
             "yt": {"status": "blocked", "persist_blocked": True}}
    # assert entry["status"] == "blocked"

def test_mixed_posted_and_persist_blocked_keeps_partial():
    entry = {"instagram": {"status": "posted"},
             "yt": {"status": "blocked", "persist_blocked": True}}
    # assert entry["status"] == "partial"

def test_genuine_fail_still_attempted():
    entry = {"instagram": {"status": "failed", "error": "auth"}}
    # assert entry["status"] == "attempted"

def test_dry_run_unchanged():
    # allowed=False → entry["status"] == "dry-run"

def test_no_effective_platforms_blocked():
    # _effective_plats=[] → entry["status"] == "blocked"

def test_all_posted_success():
    entry = {"instagram": {"status": "posted"}}
    # assert entry["status"] == "posted"

def test_yt_only_persist_blocked_blocked():
    entry = {"yt": {"status": "blocked", "persist_blocked": True}}
    # assert entry["status"] == "blocked"
```