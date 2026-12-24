# Mercury Defect6 caller round-6 — 15 Dec 2026 ~02:55 IST

Prompt: round-5 ke 3 FAIL + fresh-deleted/ghost-usage/stub chook bandh kar, sirf code. Mercury: 14,527 token (prompt 3,346 + completion 11,181, reasoning 7,806), finish=stop, 351 line.

## Muse verification (asal test run)
- 13/13 test PASS (PYTHONPATH=pipeline, asal supabase_sync import + stub class inject): pichle 9 sudhre hue + naye usage-base-only-ghost, fresh-deleted-unchanged-dropped, fresh-deleted-changed-kept+note, success-single-attempt.
- _upsert_with_retry ab ek hi pehli call try ke andar: success=1 attempt, defer conflict=1 attempt+deferred record, strict conflict=rebase+doosri call, doosra conflict raise. Extra probe: strict 1-conflict par merged upsert safal (attempts=2).
- Bachi chook (integration, draft ke bahar): (1) asal supabase_sync mein SupabaseConflictError/CAS abhi hai hi nahi — upsert abhi bhi resolution=merge-duplicates hai, isliye caller6 tabhi chalega jab round-2 CAS draft saath apply ho; stub sirf test ke liye hai, production mein woh stub block nahi jaana chahiye. (2) Asal fetch _fetched_data=None par _resolve_row dobara chalata hai — env row na ho toh pick_state_row doosri row chun sakta hai, isliye cache-invalidate ke saath state_id/row_source pin karna hoga. (3) Asal upsert _fetched_data update nahi karta, safal retry ke baad cache purana rehta hai. (4) _rebase_state hamesha usage/posts/generation_jobs khaali key jod deta hai chahe teeno state mein hon hi na — harmless par shape badalta hai.
- Kuch apply/post nahi hua, posting taale band.

```python
import copy
import supabase_sync

# Test stub: define SupabaseConflictError if missing in supabase_sync
if not hasattr(supabase_sync, "SupabaseConflictError"):
    class SupabaseConflictError(Exception):
        pass
    supabase_sync.SupabaseConflictError = SupabaseConflictError


def _rebase_state(base, local, fresh, notes):
    result = copy.deepcopy(fresh)
    overlay_keys = {
        "updatedAt", "trends", "nightlyAnalytics", "replies",
        "nightlyReplyDrafts", "nightlyWinnerFlop", "nightlyPosting",
        "nightlyPackBuilt", "nightlyPrompts", "nightlyPromptHistory",
        "nightlyHookHistory",
    }
    known_keys = overlay_keys | {"posts", "generation_jobs", "usage"}

    for key in known_keys | set(base) | set(local):
        if key in overlay_keys:
            if key in local and (key not in base or local[key] != base[key]):
                result[key] = copy.deepcopy(local[key])
            elif key not in local:
                pass  # absence never deletes, fresh value survives
        elif key == "usage":
            result["usage"] = _merge_usage(base.get("usage", {}),
                                            local.get("usage", {}),
                                            fresh.get("usage", {}))
        elif key in ("posts", "generation_jobs"):
            result[key] = _merge_list(base.get(key, []),
                                      local.get(key, []),
                                      fresh.get(key, []),
                                      notes)
        else:
            in_base = key in base
            in_local = key in local
            if in_base != in_local or (in_base and in_local and base[key] != local[key]):
                raise ValueError(f"unknown key changed: {key}")

    return result


def _merge_usage(base, local, fresh):
    result = copy.deepcopy(fresh)
    all_names = set(local) | set(fresh)  # exclude names only in base
    for name in all_names:
        b = base.get(name, {})
        l = local.get(name, {})
        f = fresh.get(name, {})
        b_calls = b.get("calls", 0)
        l_calls = l.get("calls", 0)
        f_calls = f.get("calls", 0)
        if name in local and (name not in base or l_calls != b_calls):
            calls = f_calls + max(0, l_calls - b_calls)
        else:
            calls = f_calls
        last_candidates = []
        if name in fresh:
            last_candidates.append(f.get("last", ""))
        if l.get("last"):
            last_candidates.append(l["last"])
        # never take last from base
        last = max(last_candidates) if last_candidates else ""
        result[name] = {"calls": calls, "last": last}
    return result


def _merge_list(base, local, fresh, notes):
    base_by_id = {item["id"]: item for item in base if "id" in item}
    local_by_id = {item["id"]: item for item in local if "id" in item}
    fresh_by_id = {item["id"]: item for item in fresh if "id" in item}

    result = []
    seen_ids = set()

    for fresh_item in fresh:
        fid = fresh_item.get("id")
        if fid is None:
            result.append(copy.deepcopy(fresh_item))
            continue
        seen_ids.add(fid)
        if fid not in base_by_id and fid not in local_by_id:
            result.append(copy.deepcopy(fresh_item))
            continue
        if fid in base_by_id and fid in local_by_id:
            base_item = base_by_id[fid]
            local_item = local_by_id[fid]
            merged = copy.deepcopy(fresh_item)
            for key in set(base_item) | set(local_item):
                if key == "id":
                    continue
                if key in base_item and key not in local_item:
                    merged.pop(key, None)  # deletion
                elif key in local_item and (key not in base_item or local_item[key] != base_item[key]):
                    merged[key] = copy.deepcopy(local_item[key])
            result.append(merged)
            continue
        if fid in local_by_id and fid not in base_by_id:
            local_item = local_by_id[fid]
            merged = copy.deepcopy(fresh_item)
            for key in local_item:
                if key == "id":
                    continue
                if key in merged and merged[key] != local_item[key]:
                    notes.append(f"{fid}: conflict on {key}, keeping fresh")
                elif key not in merged:
                    merged[key] = copy.deepcopy(local_item[key])
            result.append(merged)
            continue
        if fid in base_by_id and fid not in local_by_id:
            base_item = base_by_id[fid]
            if fresh_item == base_item:
                continue  # local deletion confirmed
            else:
                notes.append(f"{fid}: local deleted but fresh changed -> keep fresh")
                result.append(copy.deepcopy(fresh_item))
            continue

    # Handle fresh-deleted items: in base and local but absent from fresh
    both_ids = set(base_by_id.keys()) & set(local_by_id.keys())
    fresh_deleted_ids = both_ids - set(fresh_by_id.keys())
    for fid in fresh_deleted_ids:
        if fid in seen_ids:
            continue
        local_item = local_by_id[fid]
        base_item = base_by_id[fid]
        if local_item == base_item:
            # deletion confirmed, drop
            seen_ids.add(fid)
            continue
        else:
            result.append(copy.deepcopy(local_item))
            notes.append(f"post {fid}: fresh deleted, local changed -> keep local")
            seen_ids.add(fid)

    # Add remaining local items (new or not seen yet)
    for local_item in local:
        lid = local_item.get("id")
        if lid is None:
            if any(local_item == x for x in base + fresh):
                continue
            result.append(copy.deepcopy(local_item))
            continue
        if lid in seen_ids:
            continue
        result.append(copy.deepcopy(local_item))

    return result


def _upsert_with_retry(client, base, local, stage, summary, defer=False):
    try:
        client.upsert(local)
    except supabase_sync.SupabaseConflictError:
        if defer:
            summary.setdefault("deferred_upserts", []).append(stage)
            return local, base
        # strict mode: invalidate cache, fetch fresh, rebase, retry once
        client._fetched_data = None
        fresh = client.fetch()
        notes = []
        merged = _rebase_state(base, local, fresh, notes)
        if notes:
            summary.setdefault("rebase_notes", []).extend(notes)
        client.upsert(merged)  # second attempt, may raise conflict
        return merged, copy.deepcopy(merged)
    return local, copy.deepcopy(local)


class FakeClient:
    def __init__(self, data, conflicts=0):
        self._server_data = copy.deepcopy(data)
        self._fetched_data = None
        self.conflicts = conflicts
        self.upsert_attempts = 0
        self.last_upserted = None

    def fetch(self):
        return copy.deepcopy(self._server_data)

    def upsert(self, payload):
        self.upsert_attempts += 1
        self.last_upserted = copy.deepcopy(payload)
        if self.conflicts > 0:
            self.conflicts -= 1
            raise supabase_sync.SupabaseConflictError("conflict")
        self._server_data = copy.deepcopy(payload)
        self._fetched_data = None


def test_overlay_absence_keeps_fresh():
    base = {"trends": 1}
    local = {}
    fresh = {"trends": 99}
    result = _rebase_state(base, local, fresh, [])
    assert result["trends"] == 99


def test_overlay_changed_wins_and_unchanged_keeps_fresh():
    base = {"trends": 1}
    local = {"trends": 2}
    fresh = {"trends": 99}
    result = _rebase_state(base, local, fresh, [])
    assert result["trends"] == 2

    local = {"trends": 1}
    result = _rebase_state(base, local, fresh, [])
    assert result["trends"] == 99


def test_usage_delta():
    base = {"usage": {"a": {"calls": 2, "last": "t1"},
                      "b": {"calls": 5, "last": "t1"}}}
    local = {"usage": {"a": {"calls": 5, "last": "t3"},
                       "c": {"calls": 3, "last": "t2"}}}
    fresh = {"usage": {"a": {"calls": 10, "last": "t2"},
                       "b": {"calls": 5, "last": "t1"}}}
    r = _rebase_state(base, local, fresh, [])
    assert r["usage"]["a"] == {"calls": 13, "last": "t3"}
    assert r["usage"]["b"] == {"calls": 5, "last": "t1"}
    assert r["usage"]["c"] == {"calls": 3, "last": "t2"}


def test_usage_base_only_name_not_ghost():
    base = {"usage": {"ghost": {"calls": 5, "last": "t0"}}}
    local = {"usage": {}}
    fresh = {"usage": {}}
    r = _rebase_state(base, local, fresh, [])
    assert "ghost" not in r["usage"]


def test_list_field_change_deletion_fresh_survives():
    base = {"posts": [{"id": 1, "a": 1, "b": 2, "x": 10}]}
    local = {"posts": [{"id": 1, "a": 1, "x": 99}]}  # b deleted, x changed
    fresh = {"posts": [{"id": 1, "a": 1, "b": 2, "x": 10, "y": 7}]}
    r = _rebase_state(base, local, fresh, [])
    item = r["posts"][0]
    assert item["id"] == 1
    assert "b" not in item  # local deletion wins
    assert item["x"] == 99  # local change wins
    assert item["y"] == 7  # fresh field survives


def test_both_sides_new_conflict_keeps_fresh_note():
    base = {"posts": []}
    local = {"posts": [{"id": 1, "a": 2, "b": 3}]}
    fresh = {"posts": [{"id": 1, "a": 1, "c": 4}]}
    notes = []
    r = _rebase_state(base, local, fresh, notes)
    item = r["posts"][0]
    assert item["a"] == 1  # fresh wins
    assert item["b"] == 3  # local-only field added
    assert item["c"] == 4
    assert any("1" in n and "a" in n for n in notes)


def test_local_deletion_vs_remote_change():
    base = {"posts": [{"id": 1, "a": 1}]}
    local = {"posts": []}
    fresh = {"posts": [{"id": 1, "a": 2}]}
    notes = []
    r = _rebase_state(base, local, fresh, notes)
    assert len(r["posts"]) == 1
    assert r["posts"][0]["a"] == 2
    assert notes


def test_fresh_deleted_local_same_as_base_dropped():
    base = {"posts": [{"id": 1, "a": 1}]}
    local = {"posts": [{"id": 1, "a": 1}]}
    fresh = {"posts": []}
    notes = []
    r = _rebase_state(base, local, fresh, notes)
    assert len(r["posts"]) == 0
    assert notes == []


def test_fresh_deleted_local_changed_kept_note():
    base = {"posts": [{"id": 1, "a": 1}]}
    local = {"posts": [{"id": 1, "a": 2}]}
    fresh = {"posts": []}
    notes = []
    r = _rebase_state(base, local, fresh, notes)
    assert len(r["posts"]) == 1
    assert r["posts"][0] == {"id": 1, "a": 2}
    assert any("1" in n and "fresh deleted" in n for n in notes)


def test_defer_tries_first_then_defers():
    data = {"posts": [], "trends": 1}
    client = FakeClient(data, conflicts=2)
    base = {"posts": []}
    local = {"posts": [], "trends": 2}
    summary = {}
    result, returned_base = _upsert_with_retry(client, base, local, "stage1", summary, defer=True)
    assert client.upsert_attempts == 1
    assert "stage1" in summary["deferred_upserts"]
    assert result == local
    assert returned_base == base


def test_success_single_attempt():
    data = {"posts": [], "trends": 1}
    client = FakeClient(data, conflicts=0)
    base = {"posts": []}
    local = {"posts": [], "trends": 2}
    summary = {}
    result, returned_base = _upsert_with_retry(client, base, local, "stage0", summary)
    assert client.upsert_attempts == 1
    assert result == local
    assert returned_base == local


def test_strict_retry_rebases_and_second_conflict_raises():
    data = {"posts": [], "trends": 1}
    client = FakeClient(data, conflicts=2)
    base = {"posts": []}
    local = {"posts": [], "trends": 2}
    summary = {}
    raised = False
    try:
        _upsert_with_retry(client, base, local, "stage2", summary, defer=False)
    except supabase_sync.SupabaseConflictError:
        raised = True
    assert raised
    assert client.upsert_attempts == 2
    assert "rebase_notes" not in summary


def test_unknown_key_changed_raises():
    base = {"mystery": 1}
    local = {"mystery": 2}
    fresh = {"mystery": 1}
    try:
        _rebase_state(base, local, fresh, [])
        assert False
    except ValueError as e:
        assert "mystery" in str(e)


def run_all_tests():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("all tests passed")


if __name__ == "__main__":
    run_all_tests()
```
