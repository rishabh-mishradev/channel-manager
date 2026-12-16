# Mercury Defect6 integration corrected round-3 — 15 Dec 2026 ~03:15 IST

Prompt: sirf _rebase_state, caller6 helpers (_merge_usage/_merge_list) dobara nahi likhne, poori key classification (19 overlay + postingFinalOk/generationQueue fresh-wins + usage/posts/generation_jobs merge + unknown ValueError). Mercury: 4,845 token (prompt 662 + completion 4,183, reasoning 2,292), finish=stop.

## Muse verification (asal run)
- 9/9 test PASS: overlay changed/absent, framewalaHistory/snapHistory/noveltyLedger no-raise, postingFinalOk fresh-wins (False bhi, absent bhi), generationQueue local se nahi aata, usage delta 10+(3-1)=12, posts id-merge, unknown changed ValueError/unchanged fresh, deepcopy, khaali inputs = {}.
- Chook 1 (integration): helpers ko base.get("usage") bina default — None jaata hai; asal caller6 _merge_usage set(local) par TypeError crash (probe se pakka). .get(key, {}) aur .get(key, []) chahiye.
- Chook 2: generationQueue fresh mein ho toh result mein reh jata hai (probe) — asal merge_pack_into_state use pop karta hai (supabase_sync.py:724), rebase ko bhi hamesha drop karna chahiye, fresh-wins nahi.
- Stub _merge_list local-only naye item drop karta hai — stub sirf standalone test ke liye hai, production mein caller6 asal helpers hi jayenge.
- Kuch apply/post nahi hua, posting taale band.

```python
import copy

# Stub helpers for standalone runs (won't override existing real ones)
if '_merge_usage' not in globals():
    def _merge_usage(base, local, fresh):
        base = base or {}
        local = local or {}
        fresh = fresh or {}
        result = copy.deepcopy(fresh)
        for name, local_info in local.items():
            base_info = base.get(name, {})
            calls = local_info.get('calls', 0) - base_info.get('calls', 0)
            if name in result:
                result[name]['calls'] = result[name].get('calls', 0) + calls
                result[name]['last'] = local_info.get('last', result[name].get('last'))
            else:
                result[name] = {'calls': calls, 'last': local_info.get('last')}
        return result

if '_merge_list' not in globals():
    def _merge_list(base, local, fresh, notes):
        base = base or []
        local = local or []
        fresh = fresh or []
        result = copy.deepcopy(fresh)
        local_by_id = {e['id']: e for e in local if 'id' in e}
        base_by_id = {e['id']: e for e in base if 'id' in e}
        for idx, item in enumerate(result):
            if 'id' in item and item['id'] in local_by_id:
                merged = copy.deepcopy(item)
                merged.update(local_by_id[item['id']])
                result[idx] = merged
        return result

OVERLAY_KEYS = {
    'updatedAt', 'trends', 'nightlyAnalytics', 'replies', 'nightlyReplyDrafts',
    'nightlyWinnerFlop', 'nightlyPosting', 'nightlyPackBuilt', 'nightlyPrompts',
    'nightlyPromptHistory', 'nightlyHookHistory', 'nightlyPostingPlans',
    'postingLedger', 'replyLedger', 'noveltyLedger', 'assetRegistry',
    'framewalaHistory', 'framewalaSnapshots', 'snapHistory'
}

FRESH_WINS_KEYS = {'postingFinalOk', 'generationQueue'}

def _rebase_state(base, local, fresh, notes):
    """
    Rebase local state on top of fresh state, using base to detect changes.

    Key classification:
    - overlay_keys: local wins only if changed vs base, else keep fresh.
    - fresh_wins_keys: always keep fresh value; never take from local.
    - usage, posts, generation_jobs: merged via helpers.
    - any other key that changed between base and local -> ValueError.
    """
    result = {}

    # overlay keys
    for key in OVERLAY_KEYS:
        if key in local and (key not in base or local[key] != base[key]):
            result[key] = copy.deepcopy(local[key])
        elif key in fresh:
            result[key] = copy.deepcopy(fresh[key])

    # fresh_wins keys
    for key in FRESH_WINS_KEYS:
        if key in fresh:
            result[key] = copy.deepcopy(fresh[key])
        # If fresh lacks it, intentionally do NOT add from local.

    # usage merge
    if 'usage' in base or 'usage' in local or 'usage' in fresh:
        result['usage'] = _merge_usage(
            base.get('usage'), local.get('usage'), fresh.get('usage')
        )

    # posts & generation_jobs (list merges)
    for key in ('posts', 'generation_jobs'):
        if key in base or key in local or key in fresh:
            result[key] = _merge_list(
                base.get(key), local.get(key), fresh.get(key), notes
            )

    # Handle unknown keys: raise if changed, else keep fresh
    known_keys = OVERLAY_KEYS | FRESH_WINS_KEYS | {'usage', 'posts', 'generation_jobs'}
    # Detect any change in unknown keys
    for key in set(base.keys()) | set(local.keys()):
        if key in known_keys:
            continue
        # If key present in both and equal -> no change.
        # If key in one but not the other -> change.
        # If key in both but different -> change.
        if key in base and key in local:
            if base[key] != local[key]:
                raise ValueError(f"Unexpected change to key '{key}'")
        elif key in base or key in local:
            raise ValueError(f"Unexpected change to key '{key}'")

    # For unknown keys that are unchanged, keep fresh value if present and not already copied
    for key, val in fresh.items():
        if key not in known_keys and key not in result:
            result[key] = copy.deepcopy(val)

    return result


# ---- Tests ----
def test_overlay_changed_wins():
    base = {}
    local = {'updatedAt': 'new'}
    fresh = {'updatedAt': 'old'}
    r = _rebase_state(base, local, fresh, None)
    assert r['updatedAt'] == 'new', r
    # absence in local keeps fresh
    r2 = _rebase_state({}, {}, {'trends': 'x'}, None)
    assert r2.get('trends') == 'x', r2

def test_unknown_keys_no_raise():
    base = {}
    local = {'framewalaHistory': 'change', 'snapHistory': 's', 'noveltyLedger': 'n'}
    fresh = {}
    # should not raise
    r = _rebase_state(base, local, fresh, None)
    assert r['framewalaHistory'] == 'change', r
    assert r['snapHistory'] == 's', r
    assert r['noveltyLedger'] == 'n', r

def test_postingFinalOk_fresh_wins():
    # local True + fresh False -> False
    r = _rebase_state({}, {'postingFinalOk': True}, {'postingFinalOk': False}, None)
    assert r['postingFinalOk'] is False, r
    # local True + fresh absent -> absent
    r2 = _rebase_state({}, {'postingFinalOk': True}, {}, None)
    assert 'postingFinalOk' not in r2, r2

def test_generationQueue_never_appears():
    r = _rebase_state({}, {'generationQueue': ['x']}, {}, None)
    assert 'generationQueue' not in r, r

def test_usage_merge():
    base = {'usage': {'a': {'calls': 1, 'last': 't1'}}}
    local = {'usage': {'a': {'calls': 3, 'last': 't2'}}}
    fresh = {'usage': {'a': {'calls': 10, 'last': 't0'}}}
    r = _rebase_state(base, local, fresh, None)
    assert r['usage']['a']['calls'] == 12, r  # 10 + (3-1)
    assert r['usage']['a']['last'] == 't2', r

def test_posts_merge():
    base = {'posts': [{'id': 1, 'title': 'base'}]}
    local = {'posts': [{'id': 1, 'title': 'local'}]}
    fresh = {'posts': [{'id': 1, 'title': 'fresh', 'extra': 1}]}
    r = _rebase_state(base, local, fresh, None)
    assert r['posts'][0]['title'] == 'local', r
    assert r['posts'][0]['extra'] == 1, r

def test_unknown_key_changed_raises():
    try:
        _rebase_state({'foo': 1}, {'foo': 2}, {}, None)
        assert False, "should raise"
    except ValueError:
        pass
    # unchanged keeps fresh
    r = _rebase_state({'foo': 1}, {'foo': 1}, {'foo': 99}, None)
    assert r['foo'] == 99, r

def test_deepcopy():
    loc = {'updatedAt': {'x': 1}}
    r = _rebase_state({}, loc, {}, None)
    r['updatedAt']['x'] = 2
    assert loc['updatedAt']['x'] == 1, loc

def test_empty_inputs_produce_empty():
    r = _rebase_state({}, {}, {}, None)
    assert r == {}, r

if __name__ == '__main__':
    for name in sorted(k for k in globals() if k.startswith('test_')):
        globals()[name]()
        print(name, 'PASS')
```