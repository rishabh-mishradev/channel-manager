```python
import copy

OVERLAY_KEYS = ['updatedAt','trends','nightlyAnalytics','replies','nightlyReplyDrafts',
                'nightlyWinnerFlop','nightlyPosting','nightlyPackBuilt',
                'nightlyPrompts','nightlyPromptHistory','nightlyHookHistory']
LIST_KEYS = ['posts','generation_jobs']
KNOWN_KEYS = set(OVERLAY_KEYS) | set(LIST_KEYS) | {'usage'}

def _is_changed(base, local, key):
    if key in local:
        return key not in base or local[key] != base[key]
    return key in base

def _merge_usage(base_usage, local_usage, fresh_usage):
    merged = {}
    for name, fval in fresh_usage.items():
        lval = local_usage.get(name)
        bval = base_usage.get(name)
        if lval is not None:
            if bval is not None:
                delta = max(0, lval.get('calls',0) - bval.get('calls',0))
            else:
                delta = lval.get('calls',0)
            merged_calls = fval.get('calls',0) + delta
            last_f = fval.get('last','')
            last_l = lval.get('last','')
            merged_last = max(last_f, last_l) if last_l else last_f
            merged[name] = {'calls': merged_calls, 'last': merged_last}
        else:
            merged[name] = copy.deepcopy(fval)
    for name, lval in local_usage.items():
        if name not in merged:
            bval = base_usage.get(name)
            delta = max(0, lval.get('calls',0) - bval.get('calls',0)) if bval is not None else lval.get('calls',0)
            merged[name] = {'calls': delta, 'last': lval.get('last','')}
    return merged

def _merge_list(base_list, local_list, fresh_list, kind, notes):
    result = {}
    ids = set(base_list.keys()) | set(local_list.keys()) | set(fresh_list.keys())
    for i in sorted(ids):
        if i in local_list:
            li = local_list[i]
            if i in base_list:
                bi = base_list[i]
                fi = fresh_list.get(i, {})
                mi = copy.deepcopy(fi)
                for k, v in li.items():
                    if k not in bi or bi[k] != v:
                        mi[k] = copy.deepcopy(v)
                result[i] = mi
            else:
                fi = fresh_list.get(i)
                if fi is not None:
                    mi = copy.deepcopy(fi)
                    for k, v in li.items():
                        if k not in mi:
                            mi[k] = copy.deepcopy(v)
                        elif mi[k] != v:
                            notes.append(f"Conflict on {kind}[{i}].{k}: keeping fresh value")
                    result[i] = mi
                else:
                    result[i] = copy.deepcopy(li)
        elif i in base_list:
            if i in fresh_list:
                if fresh_list[i] == base_list[i]:
                    continue
                result[i] = copy.deepcopy(fresh_list[i])
                notes.append(f"Deletion of {kind}[{i}] ignored due to remote change")
        else:
            result[i] = copy.deepcopy(fresh_list[i])
    return result

def _rebase_state(base, local, fresh, notes):
    changed_unknown = set()
    for k in set(base.keys()) | set(local.keys()):
        if k in KNOWN_KEYS:
            continue
        if k not in local or k not in base or local[k] != base[k]:
            changed_unknown.add(k)
    if changed_unknown:
        raise ValueError("Unknown keys changed: " + ", ".join(sorted(changed_unknown)))
    result = copy.deepcopy(fresh)
    for k in OVERLAY_KEYS:
        if _is_changed(base, local, k):
            if k in local:
                result[k] = copy.deepcopy(local[k])
            else:
                result.pop(k, None)
    result['usage'] = _merge_usage(base.get('usage',{}), local.get('usage',{}), fresh.get('usage',{}))
    for lk in LIST_KEYS:
        result[lk] = _merge_list(base.get(lk,{}), local.get(lk,{}), fresh.get(lk,{}), lk, notes)
    return result

def _upsert_with_retry(client, base, local, stage, summary, defer=False):
    if defer:
        summary.append(f"Deferred upsert for stage {stage} due to conflict")
        return local, base
    try:
        client.upsert(local)
        return local, copy.deepcopy(local)
    except supabase_sync.SupabaseConflictError:
        client._fetched_data = None
        fresh = client.fetch()
        notes = []
        merged = _rebase_state(base, local, fresh, notes)
        client.upsert(merged)
        return merged, copy.deepcopy(merged)

# ---------------- tests ----------------
class SupabaseConflictError(Exception): pass
supabase_sync.SupabaseConflictError = SupabaseConflictError

class FakeClient:
    def __init__(self, data, conflict_once=False):
        self.data = copy.deepcopy(data)
        self.conflict_once = conflict_once
    def fetch(self):
        return copy.deepcopy(self.data)
    def upsert(self, state):
        if self.conflict_once:
            self.conflict_once = False
            raise SupabaseConflictError()
        self.data = copy.deepcopy(state)

# Test 1: overlay untouched keeps fresh, touched wins
base = {'updatedAt':'old', 'trends':1}
local = {'updatedAt':'new'}
fresh = {'updatedAt':'older', 'trends':99, 'nightlyAnalytics':[1]}
notes = []
res = _rebase_state(base, local, fresh, notes)
assert res['updatedAt'] == 'new'
assert res['trends'] == 99
assert res['nightlyAnalytics'] == [1]
# local deletion of overlay key
base2 = {'replies':'x'}
local2 = {}
fresh2 = {'replies':'y'}
res2 = _rebase_state(base2, local2, fresh2, [])
assert 'replies' not in res2

# Test 2: usage per-name delta + last max
base = {'usage': {'a':{'calls':10,'last':'2024-01-01'}, 'b':{'calls':5,'last':'2024-01-02'}}}
local = {'usage': {'a':{'calls':15,'last':'2024-01-03'}, 'c':{'calls':3,'last':'2024-01-04'}}}
fresh = {'usage': {'a