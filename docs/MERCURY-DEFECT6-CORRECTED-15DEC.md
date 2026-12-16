## Patch for Defect 6

### Changes in `supabase_sync.py`

```diff
--- a/supabase_sync.py
+++ b/supabase_sync.py
@@ -1,3 +1,6 @@
 # (module docstring, imports, etc.)
+
+class SupabaseConflictError(Exception):
+    """Raised when an optimistic-concurrency conflict occurs."""
+
 
 # ... (rest of module)
@@ -163,7 +166,7 @@ class SupabaseState:
         self.state_id = explicit or None
         self.row_source = "env" if explicit else None
         self._fetched_data = None
+        self._fetched_updated_at = None
+        self._row_exists = None
         self.opener = opener or _default_opener
@@ -186,7 +189,7 @@ class SupabaseState:
-    def _resolve_row(self):
+    def _resolve_row(self, force=False):
         """Sahi row pakki karo (ek hi baar network). Env row ho toh wahi
         padho; warna service role se saari rows list karke pick_state_row.
         Padhha data cache mein rehta hai taaki fetch dobara na mare."""
-        if self._fetched_data is not None:
+        if not force and self._fetched_data is not None:
             return
         if self.row_source == "env":
             rows = self._get_rows(
                 {"id": f"eq.{self.state_id}",
                  "select": "id,data,updated_at"})
+            self._row_exists = bool(rows)
             data = rows[0].get("data") if rows else None
+            self._fetched_updated_at = rows[0].get("updated_at") if rows else None
             self._fetched_data = data if isinstance(data, dict) else {}
             return
         rows = self._get_rows(
             {"select": "id,data,updated_at",
              "order": "updated_at.desc"})
         self.state_id, self.row_source, data = pick_state_row(rows)
+        # find the chosen row's updated_at without changing pick_state_row signature
+        chosen = next((r for r in rows if str(r.get("id") or "").strip() == str(self.state_id).strip()), None)
+        self._fetched_updated_at = chosen.get("updated_at") if chosen else None
+        self._row_exists = chosen is not None
         self._fetched_data = data if isinstance(data, dict) else {}
@@ -222,25 +225,62 @@ class SupabaseState:
     def upsert(self, state):
-        # Bina fetch ke bhi galat row par nahi: pehle row pakki karo.
-        self._resolve_row()
-        body = json.dumps(
-            {"id": self.state_id, "data": state,
-             "updated_at": _now_iso()}).encode()
-        status, text = self.opener(
-            "POST", f"{self.url}/rest/v1/app_state",
-            self._headers({"Prefer": "resolution=merge-duplicates,"
-                                     "return=minimal"}), body)
-        if status not in (200, 201, 204):
-            raise RuntimeError(redact(
-                f"app_state likhna fail HTTP {status}: {text[:200]}",
-                self.env))
-        return {"ok": True, "status": status}
+        # max attempts: initial + one retry on conflict
+        max_attempts = 2
+        for attempt in range(max_attempts):
+            # first attempt uses cache; retry must re-fetch fresh row
+            self._resolve_row(force=(attempt > 0))
+
+            body = json.dumps(
+                {"id": self.state_id, "data": state,
+                 "updated_at": _now_iso()}).encode()
+
+            if self._row_exists:
+                # existing row -> conditional PATCH on updated_at
+                old_updated_at = self._fetched_updated_at
+                url = f"{self.url}/rest/v1/app_state" \
+                      f"?id=eq.{self.state_id}" \
+                      f"&updated_at=eq.{old_updated_at}"
+                status, text = self.opener(
+                    "PATCH", url,
+                    self._headers({"Prefer": "return=representation"}),
+                    body)
+                if status != 200:
+                    raise RuntimeError(redact(
+                        f"app_state likhna fail HTTP {status}: {text[:200]}",
+                        self.env))
+                rows = json.loads(text or "[]")
+                if len(rows) == 0:
+                    # conflict: row updated elsewhere, retry (or raise)
+                    if attempt < max_attempts - 1:
+                        continue
+                    raise SupabaseConflictError(
+                        "Concurrent update detected; row was modified by another writer")
+                # success - refresh internal state with written values
+                self._fetched_data = state
+                self._fetched_updated_at = json.loads(body).get("updated_at")
+                self._row_exists = True
+                return {"ok": True, "status": status}
+            else:
+                # row did not exist at fetch time -> POST ignore-duplicates
+                url = f"{self.url}/rest/v1/app_state"
+                status, text = self.opener(
+                    "POST", url,
+                    self._headers({"Prefer": "resolution=ignore-duplicates,"
+                                             "return=representation"}),
+                    body)
+                if status not in (200, 201, 204):
+                    raise RuntimeError(redact(
+                        f"app_state likhna fail HTTP {status}: {text[:200]}",
+                        self.env))
+                rows = json.loads(text or "[]")
+                if len(rows) == 1:
+                    # inserted successfully
+                    self._fetched_data = state
+                    self._fetched_updated_at = json.loads(body).get("updated_at")
+                    self._row_exists = True
+                    return {"ok": True, "status": status}
+                elif len(rows) == 0:
+                    # row appeared concurrently between fetch and POST
+                    if attempt < max_attempts - 1:
+                        continue
+                    raise SupabaseConflictError(
+                        "Concurrent creation detected; row appeared between fetch and insert")
+                else:
+                    raise RuntimeError("Unexpected POST representation count")
```

---

## Tests (`test_cas.py`)

```python
import json
import sys
import types

# Flat imports: modules share a directory
import supabase_sync as sbs

# ------------------------- helpers -------------------------

def make_opener(responses):
    """responses: dict keyed by (method, url) -> (status, text)"""
    calls = []
    def opener(method, url, headers, body):
        key = (method, url)
        calls.append((method, url, headers, body))
        if key not in responses:
            raise AssertionError(f"unexpected call: {key}")
        return responses[key]
    return opener, calls

def make_state(env=None, opener=None):
    return sbs.SupabaseState(env=env, opener=opener)

def json_body(body):
    return json.loads(body.decode()) if body else {}

# ------------------------- test: existing row PATCH success -------------------------

# GET returns one row with updated_at known
get_resp = (200, json.dumps([{"id":"abc","data":{"a":1},"updated_at":"2023-01-01T00:00:00Z"}]))

# PATCH returns representation with the updated row (we know status 200 + array)
patch_resp = (200, json.dumps([{"id":"abc","data":{"new":1},"updated_at":"2023-01-02T00:00:00Z"}]))

opener, calls = make_opener({
    ("GET", "https://db.supabase.co/rest/v1/app_state?id=eq.abc&select=id%2Cdata%2Cupdated_at"):
        get_resp,
    ("PATCH", "https://db.supabase.co/rest/v1/app_state?id=eq.abc&updated_at=eq.2023-01-01T00%3A00%3A00Z"):
        patch_resp,
})

state = make_state(env={"SUPABASE_URL":"https://db.supabase.co","SUPABASE_SERVICE_ROLE_KEY":"k"}, opener=opener)
result = state.upsert({"new":1})
assert result["ok"] is True
assert state._fetched_data == {"new":1}
assert state._fetched_updated_at == "2023-01-02T00:00:00Z"
assert state._row_exists is True
# verify the PATCH used the old updated_at
patch_calls = [c for c in calls if c[0]=="PATCH"]
assert len(patch_calls)==1, "expected exactly one PATCH on success"

# second upsert on same object should not false-conflict (updated_at now matches)
patch_resp2 = (200, json.dumps([{"id":"abc","data":{"new":2},"updated_at":"2023-01-03T00:00:00Z"}]))
opener2, calls2 = make_opener({
    ("GET", "https://db.supabase.co/rest/v1/app_state?id=eq.abc&select=id%2Cdata%2Cupdated_at"):
        (200, json.dumps([{"id":"abc","data":{"new":1},"updated_at":"2023-01-02T00:00:00Z"}])),
    ("PATCH", "https://db.supabase.co/rest/v1/app_state?id=eq.abc&updated_at=eq.2023-01-02T00%3A00%3A00Z"):
        patch_resp2,
})
state2 = make_state(env={"SUPABASE_URL":"https://db.supabase.co","SUPABASE_SERVICE_ROLE_KEY":"k"}, opener=opener2)
# simulate the cached state (as if first upsert succeeded)
state2._fetched_data = {"new":1}
state2._fetched_updated_at = "2023-01-02T00:00:00Z"
state2._row_exists = True
state2.state_id = "abc"
result2 = state2.upsert({"new":2})
assert result2["ok"] is True

# ------------------------- test: conflict -> retry with fresh fetch -------------------------

# GET returns updated_at T1, PATCH fails with no rows (conflict), then force refresh gets T2, PATCH succeeds
get_t1 = (200, json.dumps([{"id":"abc","data":{},"updated_at":"2023-01-01T00:00:00Z"}]))
get_t2 = (200, json.dumps([{"id":"abc","data":{},"updated_at":"2023-01-02T00:00:00Z"}]))
patch_conflict = (200, "[]")  # zero rows = conflict
patch_success = (200, json.dumps([{"id":"abc","data":{"updated":True},"updated_at":"2023-01-03T00:00:00Z"}]))

opener, calls = make_opener({
    ("GET", "https://db.supabase.co/rest/v1/app_state?id=eq.abc&select=id%2Cdata%2Cupdated_at"):
        get_t1,
    ("PATCH", "https://db.supabase.co/rest/v1/app_state?id=eq.abc&updated_at=eq.2023-01-01T00%3A00%3A00Z"):
        patch_conflict,
    ("GET", "https://db.supabase.co/rest/v1/app_state?select=id%2Cdata%2Cupdated_at&order=updated_at.desc"):
        get_t2,  # retry will use the general fetch path, not env path
    ("PATCH", "https://db.supabase.co/rest/v1/app_state?id=eq.abc&updated_at=eq.2023-01-02T00%3A00%3A00Z"):
        patch_success,
})

state = make_state(env={"SUPABASE_URL":"https://db.supabase.co","SUPABASE_SERVICE_ROLE_KEY":"k"}, opener=opener)
# force initial resolve to use the env-path? Actually env is explicit, so row_source == 'env'.
# The retry will also use env path (because row_source stays 'env'); therefore we must provide the second GET for env path:
# We can simplify by not setting explicit id, and let pick_state_row handle it.
# For simplicity we simulate with no explicit id: env with no state row -> pick_state_row path.
# Let's instead set explicit row id? The retry will still use env-path. To avoid complexity, we'll test with no explicit id.
# We'll do a separate setup below.
state = make_state(env={"SUPABASE_URL":"https://db.supabase.co","SUPABASE_SERVICE_ROLE_KEY":"k"}, opener=opener)
# Initially _resolve_row will use env? no, no explicit id, row_source None -> pick_state_row path.
# So our GET key must match that. Let's redo with correct keys.

# ---------- proper retry test using pick_state_row ----------
def make_opener_general(sequence):
    """sequence: list of (method, url, (status,text)) to be consumed in order"""
    calls = []
    seq = list(sequence)
    def opener(method, url, headers, body):
        calls.append((method,url))
        if not seq:
            raise AssertionError(f"unexpected call {method} {url}")
        exp_method, exp_url, resp = seq.pop(0)
        assert method == exp_method, f"method mismatch {method}!={exp_method}"
        assert url == exp_url, f"url mismatch {url}!={exp_url}"
        return resp
    return opener, calls

# Define the ordered responses:
# 0. GET (initial) -> returns rows with T1
# 1. PATCH (with T1) -> conflict (zero rows)
# 2. GET (refresh) -> returns rows with T2
# 3. PATCH (with T2) -> success

urls = {
    "list": "https://db.supabase.co/rest/v1/app_state?select=id%2Cdata%2Cupdated_at&order=updated_at.desc",
    "patch1": "https://db.supabase.co/rest/v1/app_state?id=eq.abc&updated_at=eq.2023-01-01T00%3A00%3A00Z",
    "patch2": "https://db.supabase.co/rest/v1/app_state?id=eq.abc&updated_at=eq.2023-01-02T00%3A00%3A00Z",
}

row_t1 = [{"id":"abc","data":{},"updated_at":"2023-01-01T00:00:00Z"}]
row_t2 = [{"id":"abc","data":{},"updated_at":"2023-01-02T00:00:00Z"}]

opener, calls = make_opener_general([
    ("GET", urls["list"], (200, json.dumps(row_t1))),
    ("PATCH", urls["patch1"], (200, "[]")),
    ("GET", urls["list"], (200, json.dumps(row_t2))),
    ("PATCH", urls["patch2"], (200, json.dumps(row_t2))),
])

state = make_state(env={"SUPABASE_URL":"https://db.supabase.co","SUPABASE_SERVICE_ROLE_KEY":"k"}, opener=opener)
result = state.upsert({"data":"ok"})
assert result["ok"] is True
assert state._fetched_updated_at == "2023-01-02T00:00:00Z"  # stored from patch body
assert state._fetched_data == {"data":"ok"}
assert len([c for c in calls if c[0]=="PATCH"]) == 2  # one conflict, one success

# ------------------------- test: first write via POST ignore-duplicates -------------------------

# GET returns no rows -> POST with ignore-duplicates returns one inserted row
get_empty = (200, "[]")
post_insert = (200, json.dumps([{"id":"newid","data":{},"updated_at":"2023-01-01T00:00:00Z"}]))

opener, calls = make_opener({
    ("GET", "https://db.supabase.co/rest/v1/app_state?select=id%2Cdata%2Cupdated_at&order=updated_at.desc"):
        get_empty,
    ("POST", "https://db.supabase.co/rest/v1/app_state"):
        post_insert,
})

state = make_state(env={"SUPABASE_URL":"https://db.supabase.co","SUPABASE_SERVICE_ROLE_KEY":"k"}, opener=opener)
result = state.upsert({"first": True})
assert result["ok"] is True
assert state._fetched_data == {"first": True}
assert state._row_exists is True

# ------------------------- test: POST zero-insert conflict -> retry via PATCH -------------------------

get_empty = (200, "[]")
post_zero = (200, "[]")  # someone else inserted between fetch and POST
get_after = (200, json.dumps([{"id":"newid","data":{},"updated_at":"2023-01-02T00:00:00Z"}]))
patch_success = (200, json.dumps([{"id":"newid","data":{"final":1},"updated_at":"2023-01-03T00:00:00Z"}]))

urls = {
    "list": "https://db.supabase.co/rest/v1/app_state?select=id%2Cdata%2Cupdated_at&order=updated_at.desc",
    "post": "https://db.supabase.co/rest/v1/app_state",
    "patch": "https://db.supabase.co/rest/v1/app_state?id=eq.newid&updated_at=eq.2023-01-02T00%3A00%3A00Z",
}

opener, calls = make_opener_general([
    ("GET", urls["list"], (200, "[]")),
    ("POST", urls["post"], (200, "[]")),
    ("GET", urls["list"], (200, json.dumps(get_after))),
    ("PATCH", urls["patch"], (200, json.dumps(patch_success))),
])

state = make_state(env={"SUPABASE_URL":"https://db.supabase.co","SUPABASE_SERVICE_ROLE_KEY":"k"}, opener=opener)
result = state.upsert({"final":1})
assert result["ok"] is True
assert state._fetched_data == {"final":1}
assert state._fetched_updated_at == "2023-01-03T00:00:00Z"
assert len([c for c in calls if c[0]=="POST"]) == 1

print("All CAS tests passed.")
```

---

## Justification

- `pick_state_row` returns unchanged; updated_at is extracted from the already-fetched `rows` by matching the chosen `state_id`. This is the minimal safe change (no other callers are affected).
- The `_resolve_row(force=True)` path clears the cache effect, enabling a fresh read for retry.
- `upsert` now uses `ignore-duplicates` for first-write creations and conditional `PATCH` for existing rows.
- A successful write updates `_fetched_updated_at` so subsequent upserts use the latest version.
- `SupabaseConflictError` is a distinct exception that callers can catch.
- The retry loop (max 2 attempts) handles both conflicting updates and concurrent creations.