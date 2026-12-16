## Fixes Summary

1. Added missing overlay keys: `framewalaHistory`, `framewalaSnapshots`, `snapHistory`
2. Removed `postingFinalOk` from overlay; placed in new fresh-wins set
3. Added `paused`, `shayari`, `generationQueue` to fresh-wins set

---

## channel_manager.py (corrected)

```python
"""Channel state rebase for Supabase CAS conflict resolution."""

import copy

from supabase_sync import SupabaseConflictError

# ---------------------------------------------------------------------------
# Key classification
# ---------------------------------------------------------------------------

# Local changes (base -> local) override fresh.
OVERLAY_KEYS = {
    "updatedAt",
    "trends",
    "nightlyAnalytics",
    "replies",
    "nightlyReplyDrafts",
    "nightlyWinnerFlop",
    "nightlyPosting",
    "nightlyPackBuilt",
    "nightlyPrompts",
    "nightlyPromptHistory",
    "nightlyHookHistory",
    "nightlyPostingPlans",
    "postingLedger",
    "replyLedger",
    "noveltyLedger",
    "assetRegistry",
    # Fix 1: missing overlay keys
    "framewalaHistory",        # effect_recipe.py:117 setdefault
    "framewalaSnapshots",      # effect_recipe.py:93
    "snapHistory",             # snap_engine.py:81
}

# Per-name {calls, last} delta merge.
LIST_MERGE_KEYS = {"posts", "generation_jobs"}

# Owner/app-only: fresh always wins; never touched by local.
# Fix 2 & 3: postingFinalOk, paused, shayari, generationQueue
FRESH_WINS_KEYS = {
    "postingFinalOk",
    "paused",
    "shayari",
    "generationQueue",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _index_by_name(items):
    return {item["name"]: item for item in items} if items else {}


def _list_merge(base_val, local_val, fresh_val):
    """Apply per-name {calls,last} delta onto fresh."""
    base_idx = _index_by_name(base_val)
    local_idx = _index_by_name(local_val)
    result = copy.deepcopy(fresh_val or [])
    result_idx = _index_by_name(result)

    for name, local_item in local_idx.items():
        base_item = base_idx.get(name)
        if base_item is None:
            # Local-added item.
            if name in result_idx:
                cur = result_idx[name]
                cur["calls"] = cur.get("calls", 0) + local_item.get("calls", 0)
                if "last" in local_item:
                    cur["last"] = local_item["last"]
            else:
                result_idx[name] = copy.deepcopy(local_item)
            continue

        delta = {}
        if (
            "calls" in local_item
            and "calls" in base_item
            and isinstance(local_item["calls"], (int, float))
            and isinstance(base_item["calls"], (int, float))
        ):
            delta["calls"] = local_item["calls"] - base_item["calls"]
        if "last" in local_item and "last" in base_item:
            delta["last"] = local_item["last"]

        cur = result_idx.get(name)
        if cur is None:
            result_idx[name] = copy.deepcopy(local_item)
            cur = result_idx[name]
        if "calls" in delta:
            cur["calls"] = cur.get("calls", 0) + delta["calls"]
        if "last" in delta:
            cur["last"] = delta["last"]

    return list(result_idx.values())


# ---------------------------------------------------------------------------
# Rebase entry point
# ---------------------------------------------------------------------------

def rebase_channel_state(base, local, fresh):
    """Rebase local changes (base -> local) onto fresh remote state.

    - Overlay keys: local wins if base != local; local deletion removes key.
    - List-merge keys: per-name {calls,last} delta applied onto fresh.
    - Fresh-wins keys: always from fresh; absent in fresh => absent in result.
    - Unknown key: raise SupabaseConflictError.
    """
    if base is None:
        base = {}
    if local is None:
        local = {}
    if fresh is None:
        fresh = {}

    all_keys = set(base) | set(local) | set(fresh)
    unknown = all_keys - OVERLAY_KEYS - LIST_MERGE_KEYS - FRESH_WINS_KEYS
    if unknown:
        raise SupabaseConflictError(
            "Unknown channel keys: %s" % ", ".join(sorted(unknown))
        )

    result = {}

    # 1. Fresh-wins keys.
    for k in FRESH_WINS_KEYS:
        if k in fresh:
            result[k] = fresh[k]

    # 2. Overlay keys.
    for k in OVERLAY_KEYS:
        if k in local:
            if k in base and base[k] == local[k]:
                # Unchanged locally -> follow fresh.
                if k in fresh:
                    result[k] = fresh[k]
            else:
                # Changed / newly added locally -> local wins.
                result[k] = local[k]
        else:
            if k in base:
                # Local deletion -> deleted.
                continue
            if k in fresh:
                result[k] = fresh[k]

    # 3. List-merge keys.
    for k in LIST_MERGE_KEYS:
        if k in fresh or k in local:
            result[k] = _list_merge(base.get(k), local.get(k), fresh.get(k))

    return result
```

---

## test_channel_manager.py (plain asserts)

```python
"""Plain-assert tests for rebase_channel_state."""

import sys
import types

# Stub supabase_sync before importing channel_manager.
_fake = types.ModuleType("supabase_sync")


class SupabaseConflictError(Exception):
    pass


_fake.SupabaseConflictError = SupabaseConflictError
sys.modules["supabase_sync"] = _fake

from channel_manager import (
    rebase_channel_state,
    OVERLAY_KEYS,
    FRESH_WINS_KEYS,
    LIST_MERGE_KEYS,
)


def _rebase(base, local, fresh):
    return rebase_channel_state(base, local, fresh)


# --- (a) framewalaHistory / snapHistory overlay change ----------------------

def test_framewala_history_overlay():
    result = _rebase(
        {"framewalaHistory": "old"},
        {"framewalaHistory": "local-history"},
        {"framewalaHistory": "fresh-history"},
    )
    assert result["framewalaHistory"] == "local-history"


def test_snap_history_overlay():
    result = _rebase(
        {"snapHistory": "old"},
        {"snapHistory": "local-snap"},
        {"snapHistory": "fresh-snap"},
    )
    assert result["snapHistory"] == "local-snap"


# --- (b) postingFinalOk local True + fresh False => False -------------------

def test_posting_final_ok_local_true_fresh_false():
    result = _rebase(
        {"postingFinalOk": False},
        {"postingFinalOk": True},
        {"postingFinalOk": False},
    )
    assert result.get("postingFinalOk") is False


# --- (c) postingFinalOk local False + fresh True => True -------------------

def test_posting_final_ok_local_false_fresh_true():
    result = _rebase(
        {"postingFinalOk": False},
        {"postingFinalOk": False},
        {"postingFinalOk": True},
    )
    assert result.get("postingFinalOk") is True


# --- (d) postingFinalOk fresh missing + local True => result missing --------

def test_posting_final_ok_fresh_missing():
    result = _rebase(
        {},
        {"postingFinalOk": True},
        {},
    )
    assert "postingFinalOk" not in result


# --- (e) paused / shayari fresh-wins --------------------------------------

def test_paused_fresh_wins():
    result = _rebase(
        {"paused": False},
        {"paused": True},
        {"paused": False},
    )
    assert result.get("paused") is False


def test_shayari_fresh_wins():
    result = _rebase(
        {"shayari": ["old"]},
        {"shayari": ["local"]},
        {"shayari": ["fresh"]},
    )
    assert result.get("shayari") == ["fresh"]


# --- (f) unknown key -> ValueError / SupabaseConflictError ------------------

def test_unknown_key_raises():
    try:
        _rebase({"mystery": 1}, {}, {})
    except SupabaseConflictError:
        return
    assert False, "expected SupabaseConflictError"


# --- Bonus: overlay deletion + unchanged-follows-fresh + list merge --------

def test_overlay_unchanged_follows_fresh():
    result = _rebase(
        {"trends": "old"},
        {"trends": "old"},
        {"trends": "new"},
    )
    assert result["trends"] == "new"


def test_overlay_deletion_removes_key():
    result = _rebase(
        {"replies": ["a"]},
        {},
        {"replies": ["a"]},
    )
    assert "replies" not in result


def test_list_merge_delta():
    base = {"posts": [{"name": "A", "calls": 5, "last": 100}]}
    local = {"posts": [{"name": "A", "calls": 8, "last": 200}]}
    fresh = {"posts": [{"name": "A", "calls": 50, "last": 90}]}
    result = _rebase(base, local, fresh)
    posts = result["posts"]
    assert len(posts) == 1
    assert posts[0]["name"] == "A"
    assert posts[0]["calls"] == 53  # 50 + (8 - 5)
    assert posts[0]["last"] == 200


# --- Runner ----------------------------------------------------------------

if __name__ == "__main__":
    tests = sorted(
        v
        for k, v in globals().items()
        if k.startswith("test_") and callable(v)
    )
    for t in tests:
        t()
        print("PASS", t.__name__)
    print("All tests passed.")
```