## Patch — `pipeline/supabase_sync.py`

```diff
--- a/pipeline/supabase_sync.py
+++ b/pipeline/supabase_sync.py
@@ -134,6 +134,7 @@ class SupabaseState:
         self.state_id = explicit or None
         self.row_source = "env" if explicit else None
         self._fetched_data = None
+        self._fetched_updated_at = None
         self.opener = opener or _default_opener
 
@@ -165,10 +166,13 @@ class SupabaseState:
             data = rows[0].get("data") if rows else None
             self._fetched_data = data if isinstance(data, dict) else {}
+            self._fetched_updated_at = rows[0].get("updated_at") if rows else None
             return
         rows = self._get_rows(
             {"select": "id,data,updated_at",
              "order": "updated_at.desc"})
         self.state_id, self.row_source, data = pick_state_row(rows)
         self._fetched_data = data if isinstance(data, dict) else {}
+        picked = next((r for r in rows
+                       if str(r.get("id") or "").strip() == self.state_id),
+                      None)
+        self._fetched_updated_at = picked.get("updated_at") if picked else None
 
@@ -189,20 +193,46 @@ class SupabaseState:
     def upsert(self, state):
         # Bina fetch ke bhi galat row par nahi: pehle row pakki karo.
         self._resolve_row()
+        now = _now_iso()
         body = json.dumps(
             {"id": self.state_id, "data": state,
-             "updated_at": _now_iso()}).encode()
+             "updated_at": now}).encode()
+        if self._fetched_updated_at is None:
+            # Pehli baar: row abhi nahi hai — INSERT karo.
+            status, text = self.opener(
+                "POST", f"{self.url}/rest/v1/app_state",
+                self._headers({"Prefer": "resolution=merge-duplicates,"
+                                         "return=minimal"}), body)
+            if status not in (200, 201, 204):
+                raise RuntimeError(redact(
+                    f"app_state likhna fail HTTP {status}: {text[:200]}",
+                    self.env))
+            self._fetched_data = copy.deepcopy(state)
+            self._fetched_updated_at = now
+            return {"ok": True, "status": status}
+        # Compare-and-swap: sirf tabhi PATCH jab updated_at abhi bhi
+        # wahi ho jo humne padha tha.
+        qid = urllib.parse.quote(str(self.state_id), safe="")
+        qts = urllib.parse.quote(str(self._fetched_updated_at), safe="")
+        url = (f"{self.url}/rest/v1/app_state"
+               f"?id=eq.{qid}&updated_at=eq.{qts}")
         status, text = self.opener(
-            "POST", f"{self.url}/rest/v1/app_state",
-            self._headers({"Prefer": "resolution=merge-duplicates,"
-                                     "return=minimal"}), body)
-        if status not in (200, 201, 204):
+            "PATCH", url,
+            self._headers({"Prefer": "return=representation"}), body)
+        if status != 200:
             raise RuntimeError(redact(
                 f"app_state likhna fail HTTP {status}: {text[:200]}",
                 self.env))
+        rows = json.loads(text or "[]")
+        if not rows:
+            raise RuntimeError(redact(
+                "app_state conflict: updated_at dosre writer ne badal diya — "
+                "dobara koshish karo", self.env))
+        new_row = rows[0]
+        self._fetched_data = (
+            new_row.get("data") if isinstance(new_row.get("data"), dict)
+            else copy.deepcopy(state))
+        self._fetched_updated_at = new_row.get("updated_at") or now
         return {"ok": True, "status": status}
```

## Caller requirements (Task 1)

- Callers **must** catch `RuntimeError`. A message containing `"conflict"` means another writer changed `updated_at` between read and write — retry by re-calling `fetch()`/`upsert()` (or re-create the state object).
- If the row was deleted out-of-band, `upsert` still raises `RuntimeError` (conflict, zero rows) — it will **not** silently re-create a legacy row.
- First-write path is unchanged externally: `upsert({...})` on an empty `app_state` still returns `{"ok": True}` and performs a `POST`.

## Task 2 — `pipeline/guardrails.py` audit

`PublishLedger._save` (approx. lines 68–78) is **already atomic**:

1. Writes to a temp file in the same directory;  
2. `f.flush()` + `os.fsync(f.fileno())`;  
3. `os.replace(tmp, self.path)` — atomic on POSIX and Windows.

No redundant change proposed. Remaining real flaws:

- **Fixed temp name** `.{basename}.tmp` — two concurrent `record_publish` calls can collide/overwrite each other's temp file; `os.replace` still wins for one of them, but the other may fail or lose data. This is the only truly unsafe aspect.
- **Corrupt-file load**: `__init__` does `json.load(f)` with no `try/except`; a half-written/corrupt ledger legacy will crash startup, not fall back to empty state.

## Tests — `pipeline/test_supabase_cas.py`

```python
import json
import unittest
import urllib.parse

from pipeline.supabase_sync import SupabaseState, LEGACY_STATE_ID

ENV = {
    "SUPABASE_URL": "https://db.supabase.co",
    "SUPABASE_SERVICE_ROLE_KEY": "k",
}


class FakeOpener:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, headers, body))
        resp = self.responses.pop(0)
        if callable(resp):
            return resp(method, url, headers, body)
        return resp


class SupabaseStateCASTest(unittest.TestCase):
    def test_cas_success_updates_timestamp_second_upsert_ok(self):
        def get_resp(method, url, headers, body):
            return 200, json.dumps([{
                "id": "aaaaaaaa-bbbb-cccc-dddd-eeeeffff0000",
                "data": {},
                "updated_at": "2025-01-01T00:00:00Z",
            }])

        def patch1(method, url, headers, body):
            self.assertIn("updated_at=eq.2025-01-01T00%3A00%3A00Z", url)
            return 200, json.dumps([{
                "id": "aaaaaaaa-bbbb-cccc-dddd-eeeeffff0000",
                "data": {"a": 1},
                "updated_at": "2025-01-01T00:00:01Z",
            }])

        def patch2(method, url, headers, body):
            self.assertIn("updated_at=eq.2025-01-01T00%3A00%3A01Z", url)
            return 200, json.dumps([{
                "id": "aaaaaaaa-bbbb-cccc-dddd-eeeeffff0000",
                "data": {"b": 2},
                "updated_at": "2025-01-01T00:00:02Z",
            }])

        opener = FakeOpener([get_resp, patch1, patch2])
        st = SupabaseState(env=ENV, opener=opener)
        self.assertTrue(st.upsert({"a": 1})["ok"])
        self.assertTrue(st.upsert({"b": 2})["ok"])
        self.assertEqual([c[0] for c in opener.calls],
                         ["GET", "PATCH", "PATCH"])

    def test_cas_conflict_raises_runtime_error(self):
        def get_resp(method, url, headers, body):
            return 200, json.dumps([{
                "id": "aaaaaaaa-bbbb-cccc-dddd-eeeeffff0000",
                "data": {},
                "updated_at": "2025-01-01T00:00:00Z",
            }])

        def patch_conflict(method, url, headers, body):
            return 200, "[]"

        opener = FakeOpener([get_resp, patch_conflict])
        st = SupabaseState(env=ENV, opener=opener)
        with self.assertRaises(RuntimeError) as ctx:
            st.upsert({"a": 1})
        self.assertIn("conflict", str(ctx.exception).lower())

    def test_first_write_inserts_then_next_patches(self):
        captured = {}

        def get_empty(method, url, headers, body):
            return 200, "[]"

        def post_resp(method, url, headers, body):
            payload = json.loads(body.decode())
            captured["ts"] = payload["updated_at"]
            self.assertEqual(payload["id"], LEGACY_STATE_ID)
            return 201, ""

        def patch_resp(method, url, headers, body):
            qts = urllib.parse.quote(captured["ts"], safe="")
            self.assertIn(f"updated_at=eq.{qts}", url)
            return 200, json.dumps([{
                "id": LEGACY_STATE_ID,
                "data": {"x": 2},
                "updated_at": "2025-01-01T00:00:05Z",
            }])

        opener = FakeOpener([get_empty, post_resp, patch_resp])
        st = SupabaseState(env=ENV, opener=opener)
        self.assertTrue(st.upsert({"x": 1})["ok"])
        self.assertTrue(st.upsert({"x": 2})["ok"])
        self.assertEqual([c[0] for c in opener.calls],
                         ["GET", "POST", "PATCH"])


if __name__ == "__main__":
    unittest.main()
```

## Could not verify

- Exact PostgREST empty-result response for `PATCH … return=representation` (expected `200` + `[]`); if your server returns `204`, add `status == 204` to the conflict branch.
- `LEGACY_STATE_ID` and `_UUID_RE` exact values (tests use the real imported constant, so they run against the real module).
- Live `updated_at` format — I assume `_now_iso()` produces `…Z`; URL-encoding is `safe=""` so any `+`/`:` is handled.