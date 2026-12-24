# Mercury Defect6 integration corrected (15 Dec 03:05 IST jaanch)

Mercury draft, apply NAHI hua. Posting taale band.

# Defect6 CAS+caller integration — 4 chook sudhaar

Ni Chee draft par muse ne jo 4 chook pakdi hain, unka apply-ready diff + pass hone wale tests. Har fix ka base = draft ka `_upsert_with_retry` + `run()` + test file.

---

## CHOOK 1 — base update phenkna (caller side)

### (a) Corrected diff hunk

```diff
--- a/pipeline/nightly_run.py
+++ b/pipeline/nightly_run.py
@@ -217,7 +226,10 @@
     # Pehla upsert generation se pehle: lamba ACE/render timeout par
     # bhi aaj ke prompt + dedupe/hook history state mein bach jayein,
     # warna agle raat wahi prompt/hook phir banta.
-    state, _ = _upsert_with_retry(
-        client, base_state, state, "pre_gen", summary, defer=False)
+    state, base_state = _upsert_with_retry(
+        client, base_state, state, "pre_gen", summary, defer=False,
+        summary_path=summary_path)
+    base_box = [base_state]
@@ -234,7 +246,11 @@
-    jobs = generation_jobs.run_queued_jobs(
-        state, out_dir, env=env, runners=runners, uploader=uploader,
-        on_status=lambda st: _upsert_with_retry(
-            client, base_state, st, "on_status", summary, defer=True))
+    jobs = generation_jobs.run_queued_jobs(
+        state, out_dir, env=env, runners=runners, uploader=uploader,
+        on_status=_make_on_status(client, base_box, summary,
+                                  summary_path=summary_path))
@@ -250,7 +266,11 @@
-        extra = generation_jobs.run_queued_jobs(
-            state, out_dir, env=env, runners=runners,
-            uploader=uploader, limit=1,
-            on_status=lambda st: _upsert_with_retry(
-                client, base_state, st, "on_status", summary, defer=True))
+        extra = generation_jobs.run_queued_jobs(
+            state, out_dir, env=env, runners=runners,
+            uploader=uploader, limit=1,
+            on_status=_make_on_status(client, base_box, summary,
+                                      summary_path=summary_path))
@@ -313,7 +333,9 @@
-    state, _ = _upsert_with_retry(
-        client, base_state, state, "final", summary, defer=False)
+    state, base_state = _upsert_with_retry(
+        client, base_box[0], state, "final", summary, defer=False,
+        summary_path=summary_path)
@@ -322,6 +343,16 @@
 def _write(path, data):
     if path:
         with open(path, "w", encoding="utf-8") as f:
             json.dump(data, f, ensure_ascii=False, indent=2)
 
 
+def _make_on_status(client, base_state_ref, summary, summary_path=None):
+    """Caller-side callback: upsert with retry, live base box update karo."""
+    def on_status(st):
+        new_state, new_base = _upsert_with_retry(
+            client, base_state_ref[0], st, "on_status", summary,
+            defer=True, summary_path=summary_path)
+        base_state_ref[0] = new_base
+        return new_state
+    return on_status
+
+
 def _rebase_state(base, local, fresh, notes):
```

### (b) Test code

```python
def test_pregen_conflict_then_final_uses_updated_base():
    # Pre-gen conflict ke baad fresh writer overlay badalta hai;
    # final write ko us fresh badlav ko overwrite nahi karna chahiye.
    client = FakeClient({"trends": 1, "posts": [],
                         "generation_jobs": []}, conflicts=1)

    base = {"trends": 1, "posts": [], "generation_jobs": []}
    pre_local = {"trends": 2, "posts": [], "generation_jobs": []}
    summary = {}

    # Pre-gen: pehli attempt conflict, retry success
    merged, new_base = nightly_run._upsert_with_retry(
        client, base, pre_local, "pre_gen", summary, defer=False)

    assert client.upsert_attempts == 2
    assert merged["trends"] == 2
    assert new_base["trends"] == 2
    assert client.last_upserted["trends"] == 2

    # Fresh writer server par trends badal deta hai pre-gen ke baad
    client._server_data = {"trends": 99, "posts": [],
                           "generation_jobs": []}
    client.conflicts = 1

    # Final local ne trends ko aur nahi badala (pre-gen jaisa hi hai)
    final_local = {"trends": 2, "posts": [], "generation_jobs": []}

    merged_final, _ = nightly_run._upsert_with_retry(
        client, new_base, final_local, "final", summary, defer=False)

    # Updated base (2) se delta nahi banta -> fresh 99 bachta hai
    assert merged_final["trends"] == 99
    assert client.last_upserted["trends"] == 99
```

### (c) Ek line mein kyun sahi hai
Har upsert ke baad jo naya base return hota hai use caller `base_state`/`base_box` mein adopt karta hai, isliye final rebase fresh writer ke overlay change ko stale base se compare karke galat overwrite nahi karta.

---

## CHOOK 2 — overlay_keys mein asal keys gayab

### (a) Corrected diff hunk

```diff
--- a/pipeline/nightly_run.py
+++ b/pipeline/nightly_run.py
@@ -348,6 +348,11 @@
     overlay_keys = {
         "updatedAt", "trends", "nightlyAnalytics", "replies",
         "nightlyReplyDrafts", "nightlyWinnerFlop", "nightlyPosting",
         "nightlyPackBuilt", "nightlyPrompts", "nightlyPromptHistory",
         "nightlyHookHistory",
+        "nightlyPostingPlans",   # nightly_run.py:287
+        "postingLedger",         # generation_jobs.py:1016
+        "replyLedger",           # comment_dm_engine.py:194
+        "noveltyLedger",         # ramtech_p0.py:78
+        "assetRegistry",         # asset pipeline
     }
```

### (b) Test code

```python
def test_rebase_overlay_nightly_posting_plans():
    base = {"nightlyPostingPlans": {"p": 1}}
    local = {"nightlyPostingPlans": {"p": 2}}
    fresh = {"nightlyPostingPlans": {"p": 9},
             "posts": [], "generation_jobs": []}
    result = nightly_run._rebase_state(base, local, fresh, [])
    assert result["nightlyPostingPlans"] == {"p": 2}


def test_rebase_overlay_posting_ledger():
    base = {"postingLedger": ["a"]}
    local = {"postingLedger": ["a", "b"]}
    fresh = {"postingLedger": ["a"],
             "posts": [], "generation_jobs": []}
    result = nightly_run._rebase_state(base, local, fresh, [])
    assert result["postingLedger"] == ["a", "b"]


def test_rebase_overlay_reply_ledger():
    base = {"replyLedger": {"count": 1}}
    local = {"replyLedger": {"count": 2}}
    fresh = {"replyLedger": {"count": 9},
             "posts": [], "generation_jobs": []}
    result = nightly_run._rebase_state(base, local, fresh, [])
    assert result["replyLedger"] == {"count": 2}


def test_rebase_overlay_novelty_ledger():
    base = {"noveltyLedger": ["x"]}
    local = {"noveltyLedger": ["x", "y"]}
    fresh = {"noveltyLedger": ["x"],
             "posts": [], "generation_jobs": []}
    result = nightly_run._rebase_state(base, local, fresh, [])
    assert result["noveltyLedger"] == ["x", "y"]


def test_rebase_overlay_asset_registry():
    base = {"assetRegistry": {"asset1": "v1"}}
    local = {"assetRegistry": {"asset1": "v1", "asset2": "v2"}}
    fresh = {"assetRegistry": {"asset1": "v1"},
             "posts": [], "generation_jobs": []}
    result = nightly_run._rebase_state(base, local, fresh, [])
    assert result["assetRegistry"] == {
        "asset1": "v1", "asset2": "v2"}
```

### (c) Ek line mein kyun sahi hai
Pipeline/app ke likhe hue asal state keys ab `overlay_keys` mein hain, isliye final upsert par conflict aane par `unknown key changed` ValueError nahi aayega aur retry hoga.

---

## CHOOK 3 — dusra conflict par summary file nahi likhi jati

### (a) Corrected diff hunk

```diff
--- a/pipeline/nightly_run.py
+++ b/pipeline/nightly_run.py
@@ -366,7 +371,8 @@
-def _upsert_with_retry(client, base, local, stage, summary, defer=False):
+def _upsert_with_retry(client, base, local, stage, summary, defer=False,
+                       summary_path=None):
     import copy
 
     conflicts = summary.setdefault("supabase_conflicts", [])
@@ -378,7 +384,9 @@
         try:
             client.upsert(merged)
         except supabase_sync.SupabaseConflictError:
             conflicts.append(
                 {"where": stage, "action": "second-conflict-raised"})
+            if summary_path:
+                _write(summary_path, summary)
             raise
```

### (b) Test code

```python
def test_second_conflict_writes_summary():
    import tempfile
    import os
    tmpdir = tempfile.mkdtemp()
    summary_path = os.path.join(tmpdir, "summary.json")

    client = FakeClient({"trends": 99}, conflicts=2)
    summary = {}
    raised = False
    try:
        nightly_run._upsert_with_retry(
            client, {"trends": 1}, {"trends": 2},
            "final", summary, defer=False, summary_path=summary_path)
    except supabase_sync.SupabaseConflictError:
        raised = True

    assert raised
    assert os.path.exists(summary_path)
    with open(summary_path) as f:
        data = json.load(f)
    actions = [x["action"] for x in data.get("supabase_conflicts", [])]
    assert "second-conflict-raised" in actions
```

### (c) Ek line mein kyun sahi hai
Second-conflict path par `_write(summary_path, summary)` raise se pehle chal jata hai, isliye risk-list ka 'summary note' daava ab sach hai.

---

## CHOOK 4 — test_cas_success mock vs assertion mismatch

### (a) Corrected diff hunk (test file ke andar)

```diff
--- a/pipeline/tests/test_defect6_cas_integration.py
+++ b/pipeline/tests/test_defect6_cas_integration.py
@@ -103,7 +103,7 @@
 def test_cas_success_updates_cache_and_token():
     row = {
         "id": "abc",
         "data": {"a": 1},
         "updated_at": "2025-01-01T00:00:00.100000Z",
     }
-    new_row = {
-        "id": "abc",
-        "data": {"a": 2},
-        "updated_at": "2025-01-02T00:00:00.200000+00:00",
-    }
+    first_result = {
+        "id": "abc",
+        "data": {"a": 2},
+        "updated_at": "2025-01-02T00:00:00.200000+00:00",
+    }
+    second_result = {
+        "id": "abc",
+        "data": {"a": 3},
+        "updated_at": "2025-01-03T00:00:00.300000+00:00",
+    }
     opener = FakeOpener([
         ("GET", env_get_url("abc"), (200, json.dumps([row]))),
-        ("PATCH", patch_url("abc", row["updated_at"]),
-         (200, json.dumps([new_row]))),
-        ("PATCH", patch_url("abc", new_row["updated_at"]),
-         (200, json.dumps([new_row]))),
+        ("PATCH", patch_url("abc", row["updated_at"]),
+         (200, json.dumps([first_result]))),
+        ("PATCH", patch_url("abc", first_result["updated_at"]),
+         (200, json.dumps([second_result]))),
     ])
     st = make_state(opener)
     st.row_source = "env"
     st.state_id = "abc"
 
     r1 = st.upsert({"a": 2})
     assert r1["ok"] is True
-    assert st._fetched_data == {"a": 2}
-    assert st._fetched_updated_at == new_row["updated_at"]
+    # Server returned representation hi cache banta hai
+    assert st._fetched_data == {"a": 2}
+    assert st._fetched_updated_at == first_result["updated_at"]
     assert st._row_exists is True
 
     r2 = st.upsert({"a": 3})
     assert r2["ok"] is True
-    assert st._fetched_data == {"a": 3}
-    assert st._fetched_updated_at == new_row["updated_at"]
+    assert st._fetched_data == {"a": 3}
+    assert st._fetched_updated_at == second_result["updated_at"]
 
     opener.assert_done()
```

### (b) Test code (pura corrected version)

```python
def test_cas_success_updates_cache_and_token():
    row = {
        "id": "abc",
        "data": {"a": 1},
        "updated_at": "2025-01-01T00:00:00.100000Z",
    }
    first_result = {
        "id": "abc",
        "data": {"a": 2},
        "updated_at": "2025-01-02T00:00:00.200000+00:00",
    }
    second_result = {
        "id": "abc",
        "data": {"a": 3},
        "updated_at": "2025-01-03T00:00:00.300000+00:00",
    }
    opener = FakeOpener([
        ("GET", env_get_url("abc"), (200, json.dumps([row]))),
        ("PATCH", patch_url("abc", row["updated_at"]),
         (200, json.dumps([first_result]))),
        ("PATCH", patch_url("abc", first_result["updated_at"]),
         (200, json.dumps([second_result]))),
    ])
    st = make_state(opener)
    st.row_source = "env"
    st.state_id = "abc"

    r1 = st.upsert({"a": 2})
    assert r1["ok"] is True
    # Server returned representation hi cache banta hai
    assert st._fetched_data == {"a": 2}
    assert st._fetched_updated_at == first_result["updated_at"]
    assert st._row_exists is True

    r2 = st.upsert({"a": 3})
    assert r2["ok"] is True
    assert st._fetched_data == {"a": 3}
    assert st._fetched_updated_at == second_result["updated_at"]

    opener.assert_done()
```

### (c) Ek line mein kyun sahi hai
Asal vyavhaar ye hai ki server apna returned representation bhejta hai aur wahi cache banta hai — ab mock bhi wahi represent karta hai jo assertion maangta hai, isliye test apne hi mock se fail nahi hoga.

---

## Baaki hui risk list (imandar)

1. **Deferred on_status writes**: Agar generation ke dauran koi status upsert conflict kare to wo sirf `supabase_conflicts` mein record hota hai — actual state change tab tak lost rehta hai jab tak final upsert nahi hota. Agar process final se pehle crash kare, to woh status update kabhi persist nahi hoga.
2. **Overlay conflict semantics**: Jab local aur fresh dono ne same overlay key badali ho, to `_rebase_state` hamesha local ko prefer karta hai. Do writers ka concurrent same-key update data loss kar sakta hai — ye carefully chosen tradeoff hai, fully resolved nahi.
3. **Force-refetch boundary**: Conflict ke baad sirf resolved row id hi query hota hai. Agar woh row beech mein delete ho jaye, to agla upsert POST ban jata hai, aur simultaneous insert confuse conflict de sakta hai.
4. **Unknown key fail-closed**: Naya app-side key agar `overlay_keys` mein add nahi hua to run fail hoga. Ye by design hai, lekin naya key introduce karte waqt discipline chahiye.
5. **No atomicity across upserts**: Pre-gen, on_status, final — in sabke beech crash hone par partial state write ho sakta hai (pehle wale saved, baad wale nahi). Koi transaction boundary nahi hai.
6. **Performance contention**: Har job status ab PATCH + updated_at filter karta hai. High-frequency writers par conflict rate aur retry load badh sakta hai.

**Posting taale band hain — kuch post nahi hoga.**