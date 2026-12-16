# Mercury Defect6 CAS integration draft (15 Dec 03:00 IST jaanch)

Mercury draft, apply NAHI hua. Posting taale band.

### 1) `pipeline/supabase_sync.py` patch

```diff
--- a/pipeline/supabase_sync.py
+++ b/pipeline/supabase_sync.py
@@ -42,6 +42,10 @@
 _UUID_RE = re.compile(
     r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
     r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
 
+
+class SupabaseConflictError(Exception):
+    """Row update ho chuka hai (updated_at badla) — CAS conflict.
+    Caller ko fresh state se re-merge karna chahiye, stale write NAHI."""
+
 
 def _now_iso(now=None):
     if now:
         return now
     return datetime.datetime.now(datetime.timezone.utc).isoformat(
-        timespec="seconds").replace("+00:00", "Z")
+        timespec="microseconds").replace("+00:00", "Z")
@@ -163,7 +167,9 @@ class SupabaseState:
         self.state_id = explicit or None
         self.row_source = "env" if explicit else None
         self._fetched_data = None
+        self._fetched_updated_at = None
+        self._row_exists = None
         self.opener = opener or _default_opener
@@ -186,7 +192,7 @@ class SupabaseState:
-    def _resolve_row(self):
+    def _resolve_row(self, force=False):
         """Sahi row pakki karo (ek hi baar network). Env row ho toh wahi
         padho; warna service role se saari rows list karke pick_state_row.
         Padhha data cache mein rehta hai taaki fetch dobara na mare."""
-        if self._fetched_data is not None:
+        if not force and self._fetched_data is not None:
             return
-        if self.row_source == "env":
+        if self.state_id is not None:
             rows = self._get_rows(
                 {"id": f"eq.{self.state_id}",
                  "select": "id,data,updated_at"})
+            self._row_exists = bool(rows)
+            self._fetched_updated_at = (
+                rows[0].get("updated_at") if rows else None)
             data = rows[0].get("data") if rows else None
             self._fetched_data = data if isinstance(data, dict) else {}
             return
         rows = self._get_rows(
             {"select": "id,data,updated_at",
              "order": "updated_at.desc"})
         self.state_id, self.row_source, data = pick_state_row(rows)
+        chosen = next((r for r in rows
+                       if str(r.get("id") or "").strip() == self.state_id),
+                      None)
+        if self.row_source == "legacy-fallback-new":
+            chosen = None
+        self._row_exists = chosen is not None
+        self._fetched_updated_at = chosen.get("updated_at") if chosen else None
         self._fetched_data = data if isinstance(data, dict) else {}
@@ -222,25 +266,100 @@ class SupabaseState:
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
+        # Bina fetch ke bhi galat row par nahi: pehle row pakki karo.
+        self._resolve_row()
+
+        # Alias nahi: caller state mutate kare toh cache wahi — deep copy.
+        write_state = copy.deepcopy(state)
+        sent_updated_at = _now_iso()
+
+        if self._row_exists:
+            # Maujood row -> conditional PATCH updated_at par (CAS).
+            old_updated_at = self._fetched_updated_at
+            if not old_updated_at:
+                raise SupabaseConflictError(
+                    f"Row {self.state_id} exists but updated_at missing")
+
+            body = json.dumps(
+                {"data": write_state, "updated_at": sent_updated_at}).encode()
+            q_id = urllib.parse.quote(self.state_id, safe="")
+            q_updated = urllib.parse.quote(old_updated_at, safe="")
+            url = (f"{self.url}/rest/v1/app_state"
+                   f"?id=eq.{q_id}&updated_at=eq.{q_updated}")
+            status, text = self.opener(
+                "PATCH", url,
+                self._headers({"Prefer": "return=representation"}),
+                body)
+            if status != 200:
+                raise RuntimeError(redact(
+                    f"app_state likhna fail HTTP {status}: {text[:200]}",
+                    self.env))
+
+            rows = json.loads(text or "[]")
+            if not rows:
+                # Conflict: updated_at match 0 rows — stale write nahi.
+                raise SupabaseConflictError(
+                    f"CAS conflict on row {self.state_id}: "
+                    f"updated_at {old_updated_at} kisi aur writer ne badla")
+
+            new_updated_at = rows[0].get("updated_at") or sent_updated_at
+            stored = rows[0].get("data") if isinstance(
+                rows[0].get("data"), dict) else write_state
+            self._fetched_data = copy.deepcopy(stored)
+            self._fetched_updated_at = new_updated_at
+            self._row_exists = True
+            return {"ok": True, "status": status}
+
+        # Row abhi nahi hai -> POST ignore-duplicates (pehli baar).
+        body = json.dumps(
+            {"id": self.state_id, "data": write_state,
+             "updated_at": sent_updated_at}).encode()
+        status, text = self.opener(
+            "POST", f"{self.url}/rest/v1/app_state",
+            self._headers({"Prefer": "resolution=ignore-duplicates,"
+                                     "return=representation"}),
+            body)
+        if status not in (200, 201, 204):
+            raise RuntimeError(redact(
+                f"app_state likhna fail HTTP {status}: {text[:200]}",
+                self.env))
+
+        rows = json.loads(text or "[]")
+        if len(rows) == 1:
+            # Insert ho gaya — naya updated_at store karo.
+            new_updated_at = rows[0].get("updated_at") or sent_updated_at
+            stored = rows[0].get("data") if isinstance(
+                rows[0].get("data"), dict) else write_state
+            self._fetched_data = copy.deepcopy(stored)
+            self._fetched_updated_at = new_updated_at
+            self._row_exists = True
+            return {"ok": True, "status": status}
+
+        if not rows:
+            # Duplicate ignore ho gaya (kisi aur ne bana di) — conflict.
+            raise SupabaseConflictError(
+                f"Row {self.state_id} POST ke beech a gayi: "
+                f"ignore-duplicates se 0 rows — naya state chahiye")
+
+        raise RuntimeError(redact(
+            f"Unexpected POST representation count: {len(rows)}",
+            self.env))
```

---

### 2) `pipeline/nightly_run.py` patch

```diff
--- a/pipeline/nightly_run.py
+++ b/pipeline/nightly_run.py
@@ -155,7 +157,9 @@
         out_dir="output/generation", pack_path="nightly-pack.json",
         summary_path="nightly-summary.json", thumbnail_runner=None):
     env = env if env is not None else os.environ
     client = client or supabase_sync.SupabaseState(env=env)
     state = None
+    base_state = None
+    import copy
     if pack is None:
         from nightly_pack import build_pack
         if client.ready:
             state = client.fetch()
+            base_state = copy.deepcopy(state)
             hashes, hooks = supabase_sync.extract_histories(state)
             pack = build_pack(history=hashes, hook_history=hooks,
                               history_source="supabase-state",
                               posts=state.get("posts"))
@@ -201,7 +207,8 @@
     if state is None:
         state = client.fetch()
+        base_state = copy.deepcopy(state)
     summary["thumbnails"] = _nightly_thumbnails(
         pack, env, client.upload_media, out_dir,
         runner=thumbnail_runner)
@@ -217,7 +226,9 @@
     # Pehla upsert generation se pehle: lamba ACE/render timeout par
     # bhi aaj ke prompt + dedupe/hook history state mein bach jayein,
     # warna agle raat wahi prompt/hook phir banta.
-    client.upsert(state)
+    state, _ = _upsert_with_retry(
+        client, base_state, state, "pre_gen", summary, defer=False)
@@ -234,7 +245,9 @@
     jobs = generation_jobs.run_queued_jobs(
         state, out_dir, env=env, runners=runners, uploader=uploader,
-        on_status=lambda st: client.upsert(st))
+        on_status=lambda st: _upsert_with_retry(
+            client, base_state, st, "on_status", summary, defer=True))
@@ -250,7 +263,9 @@
         extra = generation_jobs.run_queued_jobs(
             state, out_dir, env=env, runners=runners,
             uploader=uploader, limit=1,
-            on_status=lambda st: client.upsert(st))
+            on_status=lambda st: _upsert_with_retry(
+                client, base_state, st, "on_status", summary, defer=True))
@@ -313,7 +330,9 @@
-    client.upsert(state)
+    state, _ = _upsert_with_retry(
+        client, base_state, state, "final", summary, defer=False)
     summary["supabase"] = {"synced": True, "state_id": client.state_id,
                            "state_row_source": client.row_source,
                            "updated_at": state.get("updatedAt")}
@@ -322,6 +343,130 @@
 def _write(path, data):
     if path:
         with open(path, "w", encoding="utf-8") as f:
             json.dump(data, f, ensure_ascii=False, indent=2)
 
 
+def _rebase_state(base, local, fresh, notes):
+    import copy
+
+    result = copy.deepcopy(fresh)
+    overlay_keys = {
+        "updatedAt", "trends", "nightlyAnalytics", "replies",
+        "nightlyReplyDrafts", "nightlyWinnerFlop", "nightlyPosting",
+        "nightlyPackBuilt", "nightlyPrompts", "nightlyPromptHistory",
+        "nightlyHookHistory",
+    }
+    known_keys = overlay_keys | {"posts", "generation_jobs", "usage"}
+
+    for key in known_keys | set(base) | set(local):
+        if key in overlay_keys:
+            if key in local and (key not in base or local[key] != base[key]):
+                result[key] = copy.deepcopy(local[key])
+            elif key not in local:
+                pass  # absence never deletes, fresh value survives
+        elif key == "usage":
+            if key in base or key in local or key in fresh:
+                result["usage"] = _merge_usage(
+                    base.get("usage", {}),
+                    local.get("usage", {}),
+                    fresh.get("usage", {}))
+        elif key in ("posts", "generation_jobs"):
+            if key in base or key in local or key in fresh:
+                result[key] = _merge_list(
+                    base.get(key, []),
+                    local.get(key, []),
+                    fresh.get(key, []),
+                    notes)
+        else:
+            in_base = key in base
+            in_local = key in local
+            if in_base != in_local or (
+                    in_base and in_local and base[key] != local[key]):
+                raise ValueError(f"unknown key changed: {key}")
+
+    return result
+
+
+def _merge_usage(base, local, fresh):
+    import copy
+
+    result = copy.deepcopy(fresh)
+    all_names = set(local) | set(fresh)  # exclude names only in base
+    for name in all_names:
+        b = base.get(name, {})
+        l = local.get(name, {})
+        f = fresh.get(name, {})
+        b_calls = b.get("calls", 0)
+        l_calls = l.get("calls", 0)
+        f_calls = f.get("calls", 0)
+        if name in local and (name not in base or l_calls != b_calls):
+            calls = f_calls + max(0, l_calls - b_calls)
+        else:
+            calls = f_calls
+        last_candidates = []
+        if name in fresh:
+            last_candidates.append(f.get("last", ""))
+        if l.get("last"):
+            last_candidates.append(l["last"])
+        # never take last from base
+        last = max(last_candidates) if last_candidates else ""
+        result[name] = {"calls": calls, "last": last}
+    return result
+
+
+def _merge_list(base, local, fresh, notes):
+    import copy
+
+    base_by_id = {item["id"]: item for item in base if "id" in item}
+    local_by_id = {item["id"]: item for item in local if "id" in item}
+    fresh_by_id = {item["id"]: item for item in fresh if "id" in item}
+
+    result = []
+    seen_ids = set()
+
+    for fresh_item in fresh:
+        fid = fresh_item.get("id")
+        if fid is None:
+            result.append(copy.deepcopy(fresh_item))
+            continue
+        seen_ids.add(fid)
+
+        if fid not in base_by_id and fid not in local_by_id:
+            result.append(copy.deepcopy(fresh_item))
+            continue
+
+        if fid in base_by_id and fid in local_by_id:
+            base_item = base_by_id[fid]
+            local_item = local_by_id[fid]
+            merged = copy.deepcopy(fresh_item)
+            for key in set(base_item) | set(local_item):
+                if key == "id":
+                    continue
+                if key in base_item and key not in local_item:
+                    merged.pop(key, None)  # deletion
+                elif key in local_item and (
+                        key not in base_item or local_item[key] != base_item[key]):
+                    merged[key] = copy.deepcopy(local_item[key])
+            result.append(merged)
+            continue
+
+        if fid in local_by_id and fid not in base_by_id:
+            local_item = local_by_id[fid]
+            merged = copy.deepcopy(fresh_item)
+            for key in local_item:
+                if key == "id":
+                    continue
+                if key in merged and merged[key] != local_item[key]:
+                    notes.append(f"{fid}: conflict on {key}, keeping fresh")
+                elif key not in merged:
+                    merged[key] = copy.deepcopy(local_item[key])
+            result.append(merged)
+            continue
+
+        if fid in base_by_id and fid not in local_by_id:
+            base_item = base_by_id[fid]
+            if fresh_item == base_item:
+                continue  # local deletion confirmed
+            notes.append(f"{fid}: local deleted but fresh changed -> keep fresh")
+            result.append(copy.deepcopy(fresh_item))
+            continue
+
+    # Handle fresh-deleted items: in base and local but absent from fresh.
+    both_ids = set(base_by_id.keys()) & set(local_by_id.keys())
+    fresh_deleted_ids = both_ids - set(fresh_by_id.keys())
+    for fid in fresh_deleted_ids:
+        if fid in seen_ids:
+            continue
+        local_item = local_by_id[fid]
+        base_item = base_by_id[fid]
+        if local_item == base_item:
+            # deletion confirmed, drop
+            seen_ids.add(fid)
+            continue
+        result.append(copy.deepcopy(local_item))
+        notes.append(f"post {fid}: fresh deleted, local changed -> keep local")
+        seen_ids.add(fid)
+
+    # Add remaining local items (new or not seen yet).
+    for local_item in local:
+        lid = local_item.get("id")
+        if lid is None:
+            if any(local_item == x for x in base + fresh):
+                continue
+            result.append(copy.deepcopy(local_item))
+            continue
+        if lid in seen_ids:
+            continue
+        result.append(copy.deepcopy(local_item))
+
+    return result
+
+
+def _upsert_with_retry(client, base, local, stage, summary, defer=False):
+    import copy
+
+    conflicts = summary.setdefault("supabase_conflicts", [])
+    try:
+        client.upsert(local)
+    except supabase_sync.SupabaseConflictError:
+        if defer:
+            conflicts.append({"where": stage, "action": "deferred"})
+            return local, copy.deepcopy(base)
+
+        conflicts.append({"where": stage, "action": "rebased-retry"})
+        client._fetched_data = None
+        fresh = client.fetch()
+        notes = []
+        merged = _rebase_state(base, local, fresh, notes)
+        if notes:
+            summary.setdefault("rebase_notes", []).extend(notes)
+
+        try:
+            client.upsert(merged)
+        except supabase_sync.SupabaseConflictError:
+            conflicts.append(
+                {"where": stage, "action": "second-conflict-raised"})
+            raise
+
+        return merged, copy.deepcopy(merged)
+
+    return local, copy.deepcopy(local)
+
+
 if __name__ == "__main__":
     result = run()
     print(json.dumps(result, ensure_ascii=False, indent=2))
```

---

### 3) `pipeline/tests/test_defect6_cas_integration.py`

```python
"""Defect 6 CAS integration — standalone plain-assert tests, no network."""
import copy
import json
import urllib.parse

import supabase_sync
import nightly_run

URL = "https://db.supabase.co"
ENV = {
    "SUPABASE_URL": URL,
    "SUPABASE_SERVICE_ROLE_KEY": "test-key",
}


def q(s):
    return urllib.parse.quote(s, safe="")


def list_url():
    return (f"{URL}/rest/v1/app_state"
            f"?select=id%2Cdata%2Cupdated_at&order=updated_at.desc")


def env_get_url(row_id):
    return (f"{URL}/rest/v1/app_state"
            f"?id=eq.{q(row_id)}"
            f"&select=id%2Cdata%2Cupdated_at")


def patch_url(row_id, updated_at):
    return (f"{URL}/rest/v1/app_state"
            f"?id=eq.{q(row_id)}&updated_at=eq.{q(updated_at)}")


def post_url():
    return f"{URL}/rest/v1/app_state"


class FakeOpener:
    def __init__(self, sequence):
        self.seq = list(sequence)
        self.calls = []

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url))
        if not self.seq:
            raise AssertionError(f"unexpected call: {method} {url}")
        exp_method, exp_url, resp = self.seq.pop(0)
        if method != exp_method:
            raise AssertionError(f"method {method} != expected {exp_method}")
        if url != exp_url:
            raise AssertionError(
                f"url mismatch:\n  got  {url}\n  want {exp_url}")
        return resp

    def assert_done(self):
        if self.seq:
            raise AssertionError(f"unconsumed responses: {self.seq}")


class FakeClient:
    def __init__(self, server_data, conflicts=0):
        self._server_data = copy.deepcopy(server_data)
        self._fetched_data = None
        self.conflicts = conflicts
        self.upsert_attempts = 0
        self.last_upserted = None

    def fetch(self):
        return copy.deepcopy(self._server_data)

    def upsert(self, payload):
        self.upsert_attempts += 1
        if self.conflicts > 0:
            self.conflicts -= 1
            raise supabase_sync.SupabaseConflictError("conflict")
        self._server_data = copy.deepcopy(payload)
        self._fetched_data = None
        self.last_upserted = copy.deepcopy(payload)


def make_state(opener):
    return supabase_sync.SupabaseState(env=ENV, opener=opener)


def test_now_iso_has_microseconds():
    ts = supabase_sync._now_iso()
    assert ts.endswith("Z")
    assert "." in ts
    assert len(ts.split(".")[-1].rstrip("Z")) == 6


def test_mock_now_iso_differs_same_second():
    original = supabase_sync._now_iso
    tokens = [
        "2025-01-01T00:00:00.123456Z",
        "2025-01-01T00:00:00.654321Z",
    ]
    try:
        supabase_sync._now_iso = lambda: tokens.pop(0)
        one = supabase_sync._now_iso()
        two = supabase_sync._now_iso()
    finally:
        supabase_sync._now_iso = original
    assert one != two
    assert one[:19] == two[:19]


def test_quote_plus_in_updated_at():
    url = patch_url("abc", "2025-01-01T00:00:00.123456+00:00")
    assert "%2B" in url
    assert " " not in url
    assert "updated_at=eq.2025-01-01T00%3A00%3A00.123456%2B00%3A00" in url


def test_cas_success_updates_cache_and_token():
    row = {
        "id": "abc",
        "data": {"a": 1},
        "updated_at": "2025-01-01T00:00:00.100000Z",
    }
    new_row = {
        "id": "abc",
        "data": {"a": 2},
        "updated_at": "2025-01-02T00:00:00.200000+00:00",
    }
    opener = FakeOpener([
        ("GET", env_get_url("abc"), (200, json.dumps([row]))),
        ("PATCH", patch_url("abc", row["updated_at"]),
         (200, json.dumps([new_row]))),
        ("PATCH", patch_url("abc", new_row["updated_at"]),
         (200, json.dumps([new_row]))),
    ])
    st = make_state(opener)
    st.row_source = "env"
    st.state_id = "abc"

    r1 = st.upsert({"a": 2})
    assert r1["ok"] is True
    assert st._fetched_data == {"a": 2}
    assert st._fetched_updated_at == new_row["updated_at"]
    assert st._row_exists is True

    r2 = st.upsert({"a": 3})
    assert r2["ok"] is True
    assert st._fetched_data == {"a": 3}
    assert st._fetched_updated_at == new_row["updated_at"]

    opener.assert_done()


def test_conflict_stale_token_raises():
    row = {
        "id": "abc",
        "data": {},
        "updated_at": "2025-01-01T00:00:00Z",
    }
    opener = FakeOpener([
        ("GET", env_get_url("abc"), (200, json.dumps([row]))),
        ("PATCH", patch_url("abc", row["updated_at"]), (200, "[]")),
    ])
    st = make_state(opener)
    st.row_source = "env"
    st.state_id = "abc"

    raised = False
    try:
        st.upsert({"should": "not clobber"})
    except supabase_sync.SupabaseConflictError:
        raised = True

    assert raised
    patch_calls = [c for c in opener.calls if c[0] == "PATCH"]
    get_calls = [c for c in opener.calls if c[0] == "GET"]
    assert len(patch_calls) == 1
    assert len(get_calls) == 1
    opener.assert_done()


def test_first_write_post_ignore_duplicates_zero_rows_conflict():
    opener = FakeOpener([
        ("GET", list_url(), (200, "[]")),
        ("POST", post_url(), (201, "[]")),
    ])
    st = make_state(opener)

    raised = False
    try:
        st.upsert({"first": True})
    except supabase_sync.SupabaseConflictError:
        raised = True

    assert raised
    opener.assert_done()


def test_force_refetch_stays_pinned():
    uuid_a = "11111111-1111-1111-1111-111111111111"
    uuid_b = "22222222-2222-2222-2222-222222222222"
    row_a = {
        "id": uuid_a,
        "data": {"a": 1},
        "updated_at": "2025-03-01T00:00:00Z",
    }
    row_b = {
        "id": uuid_b,
        "data": {"b": 2},
        "updated_at": "2025-03-02T00:00:00Z",
    }
    opener = FakeOpener([
        ("GET", list_url(), (200, json.dumps([row_a, row_b]))),
        ("GET", env_get_url(uuid_b), (200, json.dumps([row_b]))),
    ])
    st = make_state(opener)

    first = st.fetch()
    assert first == {"b": 2}
    assert st.state_id == uuid_b
    assert st._fetched_updated_at == row_b["updated_at"]

    st._fetched_data = None
    second = st.fetch()
    assert second == {"b": 2}
    assert st.state_id == uuid_b

    opener.assert_done()


def test_rebase_empty_key_absence():
    result = nightly_run._rebase_state({}, {}, {}, [])
    assert isinstance(result, dict)
    assert "usage" not in result
    assert "posts" not in result
    assert "generation_jobs" not in result


def test_defer_single_attempt():
    client = FakeClient({"trends": 1}, conflicts=5)
    summary = {}
    base = {"trends": 1}
    local = {"trends": 2}

    result, _ = nightly_run._upsert_with_retry(
        client, base, local, "on_status", summary, defer=True)

    assert client.upsert_attempts == 1
    assert result == local
    assert summary["supabase_conflicts"] == [
        {"where": "on_status", "action": "deferred"}]


def test_strict_retry_rebinds():
    fresh = {"trends": 99, "posts": [], "generation_jobs": []}
    client = FakeClient(fresh, conflicts=1)
    summary = {}
    base = {"trends": 1}
    local = {"trends": 2}

    result, _ = nightly_run._upsert_with_retry(
        client, base, local, "final", summary, defer=False)

    assert client.upsert_attempts == 2
    assert result == {"trends": 2, "posts": [], "generation_jobs": []}
    assert client.last_upserted == result
    actions = [x["action"] for x in summary["supabase_conflicts"]]
    assert "rebased-retry" in actions


def test_strict_second_conflict_raises():
    client = FakeClient({"trends": 99}, conflicts=2)
    summary = {}
    raised = False
    try:
        nightly_run._upsert_with_retry(
            client, {"trends": 1}, {"trends": 2},
            "final", summary, defer=False)
    except supabase_sync.SupabaseConflictError:
        raised = True

    assert raised
    assert client.upsert_attempts == 2
    actions = [x["action"] for x in summary["supabase_conflicts"]]
    assert "second-conflict-raised" in actions


def run_all_tests():
    tests = [(name, fn) for name, fn in sorted(globals().items())
             if name.startswith("test_") and callable(fn)]
    failures = []
    for name, fn in tests:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            failures.append((name, exc))
            print(f"FAIL {name}: {exc!r}")
    print(f"PASS {len(tests) - len(failures)}/{len(tests)}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    run_all_tests()
```

---

### 4) Risk list

- **Concurrent writer behavior changes**: rows are no longer written with `merge-duplicates`; a stale writer now gets `SupabaseConflictError` instead of silently clobbering remote changes. This is intentional, but downstream code must retry/rebase as wired in `nightly_run.py`.
- **Deferred `on_status` writes**: generation job status updates that hit a CAS conflict are recorded and not retried inside the generation loop. Final upsert retries once with rebase; if that also conflicts, the run fails loudly with a summary conflict note.
- **Rebase key allowlist**: only known state keys are merged; an unknown key changed locally raises `ValueError`. This prevents accidental data loss but may cause a failed run if a new app-side key is introduced without updating `overlay_keys`.
- **Force-refetch pinning**: after a conflict, the client queries only the already-resolved row id. If that row was deleted, the next upsert becomes a first-write POST; a simultaneous concurrent create will then surface as a conflict.
- **No posting gates touched**: all changes are limited to state sync/conflict handling; no posting/locking code is modified or triggered.