```python
import copy

OVERLAY_KEYS = {
    "updatedAt", "trends", "nightlyAnalytics", "replies",
    "nightlyReplyDrafts", "nightlyWinnerFlop", "nightlyPosting",
    "nightlyPackBuilt", "nightlyPrompts", "nightlyPromptHistory",
    "nightlyHookHistory"
}
LIST_MERGE_KEYS = {"posts", "generation_jobs"}


def _rebase_state(base, local, fresh, notes):
    """Merge local changes onto fresh, respecting conflict rules."""
    merged = copy.deepcopy(fresh)

    # Overlay keys: local always wins; missing means delete.
    for k in OVERLAY_KEYS:
        if k in local:
            merged[k] = copy.deepcopy(local[k])
        else:
            merged.pop(k, None)

    # List merges.
    for k in LIST_MERGE_KEYS:
        base_items = base.get(k, []) if base else []
        local_items = local.get(k, []) if local else []
        fresh_items = merged.get(k, []) if merged else []

        def _id(item):
            return item.get("id")

        base_map = {_id(x): x for x in base_items if _id(x)}
        local_map = {_id(x): x for x in local_items if _id(x)}
        fresh_map = {_id(x): x for x in fresh_items if _id(x)}

        result = []
        for fitem in fresh_items:
            fid = _id(fitem)
            if fid in local_map:
                lit = local_map[fid]
                bit = base_map.get(fid, {})
                new_item = copy.deepcopy(fitem)
                for field in set(bit) | set(lit):
                    old = bit.get(field, "<missing>")
                    new = lit.get(field, "<missing>")
                    if old != new:
                        if new == "<missing>":
                            new_item.pop(field, None)
                        else:
                            new_item[field] = copy.deepcopy(new)
                result.append(new_item)
            elif fid in base_map:
                if fitem == base_map[fid]:
                    continue  # removed locally, fresh unchanged -> drop
                notes.append(f"{k} id {fid} kept (removed locally, changed remotely)")
                result.append(copy.deepcopy(fitem))
            else:
                result.append(copy.deepcopy(fitem))

        # New local ids not in fresh.
        for lid, lit in local_map.items():
            if lid not in fresh_map:
                result.append(copy.deepcopy(lit))

        merged[k] = result

    # Usage: per-name calls delta + last = max.
    if "usage" in local or "usage" in base:
        lu = local.get("usage", {}) if local else {}
        bu = base.get("usage", {}) if base else {}
        fu = merged.get("usage", {}) if merged else {}
        if not fu:
            fu = {}

        lcalls = lu.get("calls", {})
        bcalls = bu.get("calls", {})
        fcalls = fu.get("calls", {})
        for name, lval in lcalls.items():
            bval = bcalls.get(name, 0)
            fcalls[name] = fcalls.get(name, 0) + max(0, lval - bval)
        fu["calls"] = fcalls

        llast = lu.get("last", {})
        blast = bu.get("last", {})
        flast = fu.get("last", {})
        for name, lval in llast.items():
            flast[name] = max(lval, flast.get(name, 0), blast.get(name, 0))
        fu["last"] = flast
        merged["usage"] = fu

    # Unknown keys changed locally -> fail loudly.
    if base is not None:
        for key, val in local.items():
            if key in OVERLAY_KEYS or key in LIST_MERGE_KEYS or key == "usage":
                continue
            if key not in base or base[key] != val:
                raise ValueError(f"Unknown key changed locally: {key}")

    return merged


def _upsert_with_retry(client, base, local, stage, summary, defer=False):
    """Upsert with one CAS retry; defer mode records note and skips retry."""
    try:
        client.upsert(local)
        return local, copy.deepcopy(local)
    except SupabaseConflictError:
        if defer:
            summary.setdefault("conflicts", []).append(
                {"stage": stage, "deferred": True})
            return local, base

        client._fetched_data = None
        fresh = client.fetch()
        notes = []
        merged = _rebase_state(base, local, fresh, notes)
        if notes:
            summary.setdefault("conflicts", []).append(
                {"stage": stage, "notes": notes})
        client.upsert(merged)
        return merged, copy.deepcopy(merged)
```

## Tests

```python
class FakeClient:
    def __init__(self, state, conflict_once=False):
        self.state = state
        self.conflict_once = conflict_once
        self.upserts = 0
        self._fetched_data = None

    def fetch(self):
        self._fetched_data = copy.deepcopy(self.state)
        return self._fetched_data

    def upsert(self, state):
        self.upserts += 1
        if self.conflict_once and self.upserts == 1:
            self.conflict_once = False
            raise SupabaseConflictError("conflict")
        self.state = copy.deepcopy(state)
        self._fetched_data = copy.deepcopy(self.state)

# 1. overlay keys win
base = {"updatedAt": "old", "other": 1}
local = {"updatedAt": "new", "other": 1}
fresh = {"updatedAt": "remote", "other": 1}
merged = _rebase_state(base, local, fresh, [])
assert merged["updatedAt"] == "new"

# 2. list merge: removed local equal to base is dropped, new appended
base = {"posts": [{"id": 1, "a": 1}, {"id": 2, "a": 2}]}
local = {"posts": [{"id": 2, "a": 3}]}  # id 1 removed, id 2 changed
fresh = {"posts": [{"id": 1, "a": 1}, {"id": 2, "a": 2}]}
merged = _rebase_state(base, local, fresh, [])
assert len(merged["posts"]) == 1
assert merged["posts"][0] == {"id": 2, "a": 3}

# 3. usage delta and max last
base = {"usage": {"calls": {"a": 5}, "last": {"a": 100}}}
local = {"usage": {"calls": {"a": 8}, "last": {"a": 200}}}
fresh = {"usage": {"calls": {"a": 10}, "last": {"a": 150}}}
merged = _rebase_state(base, local, fresh, [])
assert merged["usage"]["calls"]["a"] == 13  # 10 + (8-5)
assert merged["usage"]["last"]["a"] == 200

# 4. unknown key raises
try:
    _rebase_state({"x": 1}, {"y": 2}, {}, [])
    assert False
except ValueError as e:
    assert "y" in str(e)

# 5. retry on conflict
client = FakeClient({"a": 1}, conflict_once=True)
base = {"a": 1}
local = {"a": 2}
summary = {}
state, new_base = _upsert_with_retry(client, base, local, "test", summary)
assert state == {"a": 2}
assert client.upserts == 2
assert new_base == {"a": 2}

# 6. defer does not retry
client = FakeClient({"a": 1}, conflict_once=True)
summary = {}
state, new_base = _upsert_with_retry(
    client, {"a": 1}, {"a": 2}, "test", summary, defer=True)
assert state == {"a": 2}
assert client.upserts == 1
assert summary["conflicts"][0]["deferred"] is True
```

## Risks

- Dependency on `SupabaseConflictError` import; if missing, nightly will crash on conflict.
- `_fetched_data` reset assumes exact attribute name; future SDK changes break.
- List merge assumes `id` key always present; items without id are dropped.
- Usage subtraction is clamped to 0; negative deltas may undercount remote usage.
- Deferred conflicts leave remote unchanged; next nightly will rebase again.
- Unknown-key detection only covers keys present in `local`, not deletions.