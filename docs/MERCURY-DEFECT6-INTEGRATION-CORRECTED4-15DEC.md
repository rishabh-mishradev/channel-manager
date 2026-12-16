# Mercury Defect6 integration corrected round-4 — 15 Dec 2026 ~03:20 IST

Prompt: corrected3 ki 2 bachi chook hi fix karo — (1) helpers ko None pass na ho (.get(key,{}) / .get(key,[])), strict-helper test ke saath; (2) generationQueue hamesha drop (fresh/local/both), note ke saath. Baaki classification/semantics same. Mercury: 13,491 token (prompt 2,357 + completion 11,134, reasoning 8,415), finish=stop.

## Muse verification (asal run)
- Mercury ke apne 17/17 test PASS.
- Muse ke alag strict probes 11/11 PASS: absent keys par strict helpers (None par TypeError wale) crash nahi, explicit None values par bhi crash nahi (or {} / or [] guard), generationQueue fresh/local/both teeno mein drop, postingFinalOk fresh-False wins + absent par local True taala nahi kholta, unknown changed ValueError / unchanged fresh, empty = {} koi invented key nahi, usage delta 10+(3-1)=12.
- Chhoti cosmetic baat: FRESH_WINS_KEYS mein generationQueue ab bhi hai par loop use skip karta hai — vyavhaar sahi, sirf naam bacha hai.
- Kuch apply/post nahi hua, posting taale band. ChatGPT Phase 3 novelty-ledger abhi bhi atka (koi active browser task nahi, duplicate prompt nahi bheja).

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

    def note(msg):
        if notes is not None:
            notes.append(msg)

    # overlay keys
    for key in OVERLAY_KEYS:
        if key in local and (key not in base or local[key] != base[key]):
            result[key] = copy.deepcopy(local[key])
        elif key in fresh:
            result[key] = copy.deepcopy(fresh[key])

    # fresh_wins keys (generationQueue is special: always dropped)
    for key in FRESH_WINS_KEYS:
        if key == 'generationQueue':
            continue
        if key in fresh:
            result[key] = copy.deepcopy(fresh[key])

    # generationQueue is never kept in the rebased state
    if 'generationQueue' in local or 'generationQueue' in fresh:
        note("dropped generationQueue")

    # usage merge
    if 'usage' in base or 'usage' in local or 'usage' in fresh:
        result['usage'] = _merge_usage(
            base.get('usage', {}) or {},
            local.get('usage', {}) or {},
            fresh.get('usage', {}) or {},
        )

    # posts & generation_jobs (list merges)
    for key in ('posts', 'generation_jobs'):
        if key in base or key in local or key in fresh:
            result[key] = _merge_list(
                base.get(key, []) or [],
                local.get(key, []) or [],
                fresh.get(key, []) or [],
                notes,
            )

    # Handle unknown keys: raise if changed, else keep fresh
    known_keys = OVERLAY_KEYS | FRESH_WINS_KEYS | {'usage', 'posts', 'generation_jobs'}
    for key in set(base.keys()) | set(local.keys()):
        if key in known_keys:
            continue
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
    r = _rebase_state(base, local, fresh, [])
    assert r['updatedAt'] == 'new', r
    # absence in local keeps fresh
    r2 = _rebase_state({}, {}, {'trends': 'x'}, [])
    assert r2.get('trends') == 'x', r2


def test_overlay_unchanged_local_keeps_fresh():
    base = {'trends': 'old'}
    local = {'trends': 'old'}
    fresh = {'trends': 'fresh'}
    r = _rebase_state(base, local, fresh, [])
    assert r['trends'] == 'fresh', r


def test_postingFinalOk_fresh_wins():
    r = _rebase_state({}, {'postingFinalOk': True}, {'postingFinalOk': False}, [])
    assert r['postingFinalOk'] is False, r


def test_postingFinalOk_absent_local_true_not_open():
    r = _rebase_state({}, {'postingFinalOk': True}, {}, [])
    assert 'postingFinalOk' not in r, r


def test_generationQueue_fresh_only_dropped():
    r = _rebase_state({}, {}, {'generationQueue': ['x']}, [])
    assert 'generationQueue' not in r, r


def test_generationQueue_local_only_dropped():
    r = _rebase_state({}, {'generationQueue': ['x']}, {}, [])
    assert 'generationQueue' not in r, r


def test_generationQueue_both_dropped():
    r = _rebase_state(
        {},
        {'generationQueue': ['local']},
        {'generationQueue': ['fresh']},
        [],
    )
    assert 'generationQueue' not in r, r


def test_generationQueue_note():
    notes = []
    r = _rebase_state({}, {'generationQueue': ['x']}, {}, notes)
    assert 'generationQueue' not in r, r
    assert any('generationQueue' in n for n in notes), notes


def test_usage_merge():
    base = {'usage': {'a': {'calls': 1, 'last': 't1'}}}
    local = {'usage': {'a': {'calls': 3, 'last': 't2'}}}
    fresh = {'usage': {'a': {'calls': 10, 'last': 't0'}}}
    r = _rebase_state(base, local, fresh, [])
    assert r['usage']['a']['calls'] == 12, r
    assert r['usage']['a']['last'] == 't2', r


def test_posts_merge():
    base = {'posts': [{'id': 1, 'title': 'base'}]}
    local = {'posts': [{'id': 1, 'title': 'local'}]}
    fresh = {'posts': [{'id': 1, 'title': 'fresh', 'extra': 1}]}
    r = _rebase_state(base, local, fresh, [])
    assert r['posts'][0]['title'] == 'local', r
    assert r['posts'][0]['extra'] == 1, r


def test_generation_jobs_merge():
    base = {'generation_jobs': [{'id': 1, 'status': 'old'}]}
    local = {'generation_jobs': [{'id': 1, 'status': 'new'}]}
    fresh = {'generation_jobs': [{'id': 1, 'job': 'x'}]}
    r = _rebase_state(base, local, fresh, [])
    assert r['generation_jobs'][0]['status'] == 'new', r
    assert r['generation_jobs'][0]['job'] == 'x', r


def test_unknown_key_changed_raises():
    try:
        _rebase_state({'foo': 1}, {'foo': 2}, {}, [])
        assert False, "should raise"
    except ValueError:
        pass


def test_unknown_new_local_key_raises():
    try:
        _rebase_state({}, {'foo': 2}, {}, [])
        assert False, "should raise"
    except ValueError:
        pass


def test_unknown_key_unchanged_keeps_fresh():
    r = _rebase_state({'foo': 1}, {'foo': 1}, {'foo': 99}, [])
    assert r['foo'] == 99, r


def test_deepcopy():
    loc = {'updatedAt': {'x': 1}}
    r = _rebase_state({}, loc, {}, [])
    r['updatedAt']['x'] = 2
    assert loc['updatedAt']['x'] == 1, loc

    fr = {'foo': {'x': 1}}
    r2 = _rebase_state({}, {}, fr, [])
    r2['foo']['x'] = 2
    assert fr['foo']['x'] == 1, fr


def test_empty_inputs_produce_empty():
    r = _rebase_state({}, {}, {}, [])
    assert r == {}, r


def test_strict_helpers_no_none():
    orig_usage = globals()['_merge_usage']
    orig_list = globals()['_merge_list']

    def strict_usage(base, local, fresh):
        if base is None or local is None or fresh is None:
            raise TypeError("None passed to _merge_usage")
        return copy.deepcopy(fresh)

    def strict_list(base, local, fresh, notes):
        if base is None or local is None or fresh is None:
            raise TypeError("None passed to _merge_list")
        return copy.deepcopy(fresh)

    globals()['_merge_usage'] = strict_usage
    globals()['_merge_list'] = strict_list
    try:
        # usage present in base only -> absent local/fresh must become {}
        _rebase_state({'usage': {'a': {'calls': 1}}}, {}, {}, [])
        # posts present in fresh only -> absent base/local must become []
        _rebase_state({}, {}, {'posts': [{'id': 1}]}, [])
        # generation_jobs present in base only -> absent local/fresh must become []
        _rebase_state({'generation_jobs': [{'id': 1}]}, {}, {}, [])
        # completely absent keys must not cause helper calls with None
        _rebase_state({}, {}, {}, [])
    finally:
        globals()['_merge_usage'] = orig_usage
        globals()['_merge_list'] = orig_list


if __name__ == '__main__':
    test_funcs = [
        v for k, v in sorted(globals().items())
        if k.startswith('test_') and callable(v)
    ]
    passed = 0
    total = len(test_funcs)
    for fn in test_funcs:
        try:
            fn()
            print(fn.__name__, 'PASS')
            passed += 1
        except Exception:
            import traceback
            traceback.print_exc()
            print(fn.__name__, 'FAIL')
    print(f"{passed}/{total} PASS")
```