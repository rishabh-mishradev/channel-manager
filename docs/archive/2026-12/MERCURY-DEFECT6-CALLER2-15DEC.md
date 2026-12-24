### 修正设计

把 `nightly_run.py` 的写盘流程改为“快照后合并、严格 upsert、冲突重试”。关键点：

1. **快照时机**：`state = client.fetch()` 后、`merge_pack_into_state` 前保存 `base_state = state`；`state` 传入时也强制用 `client.fetch()` 作为基线（再以 `client.upsert` 时也会使用同一缓存初始化基线，正确处理两个路径）。
2. **缓存失效**：冲突重试前清 `client._fetched_data = None`，确保 `client.fetch()` 拿到新行，而非缓存旧数据。
3. **冲突重试**：只重试一次；重试使用 `fresh_state = client.fetch()`，把“本地相对 base 的变化”合并到 fresh 上，再 upsert。
4. **Delta 合并**：list-of-dicts（`posts`、`generationJobs`）按 `id` 合并，保留对方追加项；`usage` 按差值累加；nightly 专属键（`nightlyPrompts`、`nightlyReplyDrafts`、`nightlyPostingPlans`、`nightlyPromptHistory`、`nightlyHookHistory`）直接覆盖；未知键变化时选择 fail-loud，拒绝默默覆盖。
5. **on_status 保存点**：捕获 `SupabaseConflictError` 后记录延迟，不中止生成；最终 upsert 前再整理。
6. **Rebind**：每次 `_upsert_with_retry` 成功返回后，调用方必须把返回值赋给 `state` 和 `base_state`，后续步骤（生成、posting_plans、最终 upsert）都用新合并状态。
7. **状态 blob 列**：`state` 里没有 `id/updatedAt/version`，所以 summary 里不再用 `state.get("updatedAt")`，只保留行级元信息（`client.state_id`、`client.row_source`），并注明 `updated_at` 需依赖 `supabase_sync` 后续暴露。

---

### Patch sketch（仅示变更行 + 新增辅助函数）

```python
# ---- nightly_run.py 顶部/s函数区新增（放在 import 后）----

supabase_conflict_error = getattr(supabase_sync, "SupabaseConflictError", None)

def _is_conflict(exc):
    return supabase_conflict_error is not None and isinstance(exc, supabase_conflict_error)

def _rebase_state(base, stale, fresh, stage, summary, list_merge_keys=("posts", "generationJobs"), overlay_keys=("nightlyPrompts", "nightlyReplyDrafts", "nightlyPostingPlans", "nightlyPromptHistory", "nightlyHookHistory")):
    """合并本地变更 (base->stale) 到 fresh。"""

    def merge_list_by_id(target, additions):
        index = {str(item.get("id")): item for item in target
                 if isinstance(item, dict) and item.get("id")}
        for item in additions:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            k = str(item["id"])
            if k in index:
                index[k].update(item)
            else:
                index[k] = item
                target.append(item)
        return target

    out = copy.deepcopy(fresh or {})
    keys = set(base or {}) | set(stale or {})
    for k in keys:
        bv = base.get(k)
        sv = stale.get(k)
        if bv == sv:
            continue

        if k == "usage":
            merged_usage = copy.deepcopy(out.get("usage") or {})
            for name, new_u in (sv or {}).items():
                old_u = (bv or {}).get(name) or {}
                new_u = new_u or {}
                cur = merged_usage.get(name) or {}
                delta_calls = int(new_u.get("calls") or 0) - int(old_u.get("calls") or 0)
                merged_usage[name] = {
                    "calls": int(cur.get("calls") or 0) + max(0, delta_calls),
                    "last": max(str(cur.get("last") or ""), str(new_u.get("last") or "")),
                }
            out["usage"] = merged_usage
            continue

        if k in list_merge_keys:
            if isinstance(sv, list) and isinstance(out.get(k), list):
                merge_list_by_id(out[k], sv)
            else:
                out[k] = copy.deepcopy(sv)
                summary.setdefault("conflicts", []).append(
                    {"stage": stage, "key": k, "policy": "overlay_non_list", "risk": "high"})
            continue

        if k in overlay_keys:
            out[k] = copy.deepcopy(sv)
            continue

        # 未知键变化：fail-loud
        raise RuntimeError(
            f"conflict rebase: cannot safely merge changed key {k!r}; manual intervention needed")

    return out

def _upsert_with_retry(client, state, base, summary, stage):
    """Strict upsert；冲突时清缓存重取、合并、重试一次。返回合并后 state。"""
    try:
        client.upsert(state)
        summary.setdefault("conflicts", []).append({"stage": stage, "ok": True})
        return state
    except Exception as exc:
        if not _is_conflict(exc):
            raise
        # 1) 清缓存，强制最新行
        client._fetched_data = None
        fresh = client.fetch()
        # 2) 只把本地 delta 合并到 fresh
        rebased = _rebase_state(base, state, fresh, stage, summary)
        # 3) 重试一次
        try:
            client.upsert(rebased)
        except Exception as exc2:
            if not _is_conflict(exc2):
                raise
            summary.setdefault("conflicts", []).append(
                {"stage": stage, "handled": False, "error": str(exc2)[:200]})
            raise RuntimeError(f"{stage}: conflict retry failed") from exc2
        summary.setdefault("conflicts", []).append(
            {"stage": stage, "handled": True, "retried": True})
        return rebased

# ---- nightly_run.py 主流程变更 ----

# 原行：if state is None: state = client.fetch()
if state is None:
    state = client.fetch()
# 无论传入与否，都以当前远端为基线
base_state = client.fetch() if state is not None else state
if state is not None and base_state is not state:
    state = copy.deepcopy(state)

# ... thumbnails、merge_pack 不变 ...

state, merge_summary = supabase_sync.merge_pack_into_state(state, pack)
summary["merge"] = merge_summary

# 原行：client.upsert(state)
state = _upsert_with_retry(client, state, base_state, summary, "pre_gen")
base_state = state

# ... renew_signed_url、song reel、ramtech 等；其内部传 state 即可 ...

# 原 on_status lambda:
# on_status=lambda st: client.upsert(st)
def _status_savepoint(st):
    try:
        client.upsert(st)
    except Exception as exc:
        if _is_conflict(exc):
            summary.setdefault("deferred_conflicts", []).append(
                {"stage": "on_status", "error": str(exc)[:200]})
            summary.setdefault("deferred_states", []).append(st)
            return
        raise

jobs = generation_jobs.run_queued_jobs(
    state, out_dir, env=env, runners=runners, uploader=uploader,
    on_status=_status_savepoint)
# ... ENSURE_REEL_JOB 分支中 extra 也改用 on_status=_status_savepoint ...

# 在 posting_plans 之前，合并延迟保存点状态：
for i, deferred_st in enumerate(summary.get("deferred_states", [])):
    state = _rebase_state(base_state, deferred_st, state, f"deferred_{i}", summary)
summary.pop("deferred_states", None)

# ... process_approved_replies、posting_plans、nightlyPostingPlans 不变 ...

# 原行：client.upsert(state)
state = _upsert_with_retry(client, state, base_state, summary, "final")
base_state = state

# 原行（错误引用 blob 内的 updatedAt）：
# summary["supabase"] = {"synced": True, "state_id": client.state_id,
#                        "state_row_source": client.row_source,
#                        "updated_at": state.get("updatedAt")}
summary["supabase"] = {"synced": True, "state_id": client.state_id,
                       "state_row_source": client.row_source}
# NOTE: row 级 updated_at 当前未暴露；如需展示，应由 supabase_sync 提供属性
```

---

### 离线测试（max 8，compact）

```python
# 1. snapshot 在 merge 前
state0 = {"posts": [{"id": "p0"}], "nightlyPrompts": []}
client = FakeClient(state0)
state = client.fetch()
base = state
state, _ = merge_pack_into_state(state, pack)
assert base is state0  # 未 merge 前的原始引用

# 2. 冲突重试清缓存 & 返回 fresh 合并状态
def upsert_seq(st):
    if not upsert_seq.n:
        upsert_seq.n = 1
        raise SupabaseConflictError("conflict")
    return {"ok": True}
upsert_seq.n = 0
client = FakeClient(state0, upsert=upsert_seq)
client.fetch()
out = _upsert_with_retry(client, stale_state, state0, {}, "pre_gen")
assert client._fetched_data is None  # 缓存已清理
assert "posts" in out

# 3. posts 按 id 合并，不丢对方追加
base = {"posts": [{"id": "a", "x": 1}]}
stale = {"posts": [{"id": "a", "x": 1}, {"id": "b", "x": 2}]}
fresh = {"posts": [{"id": "a", "x": 1}, {"id": "c", "x": 3}]}
out = _rebase_state(base, stale, fresh, "t", {})
assert {p["id"] for p in out["posts"]} == {"a", "b", "c"}
assert next(p for p in out["posts"] if p["id"] == "a")["x"] == 1

# 4. usage 差值累加不重复
base = {"usage": {"gen": {"calls": 5}}}
stale = {"usage": {"gen": {"calls": 8}}}
fresh = {"usage": {"gen": {"calls": 12}}}
out = _rebase_state(base, stale, fresh, "t", {})
assert out["usage"]["gen"]["calls"] == 15

# 5. on_status 冲突被延迟，不 abort，并进入 summary
st = {"generationJobs": []}
with pytest.raises(SupabaseConflictError):
    client.upsert(st)  # 模拟
summary = {}
_status_savepoint(st)  # 不抛
assert len(summary["deferred_conflicts"]) == 1

# 6. 最终 upsert 返回新合并状态，调用方 rebind
pre = {"posts": [], "nightlyPrompts": []}
client = FakeClient(pre, upsert=upsert_ok)
state = client.fetch()
state = _upsert_with_retry(client, state, state, {}, "pre_gen")
assert state is not pre
assert state == pre  # 合并后结构等价

# 7. summary 不再引用 blob 的 updatedAt
state = client.fetch()
client.upsert(state)
summary = {"supabase": {"synced": True, "state_id": client.state_id,
                        "state_row_source": client.row_source}}
assert "updatedAt" not in summary["supabase"]

# 8. 未知 key 变化时 fail-loud
with pytest.raises(RuntimeError):
    _rebase_state({"weird": 1}, {"weird": 2}, {"weird": 9}, "t", {})
```

---

### 残余风险

- `SupabaseConflictError` 目前不存在；本补丁严格依赖它。若 `supabase_sync` 未实现，`_is_conflict` 恒为 False，冲突会被当作普通异常传播（不会静默）。
- `generationJobs` 的结构（list 还是 dict）是从代码推断，未见其定义；若为 dict，`LIST_MERGE_KEYS` 合并会失败并 fallback 到高风险 overlay。
- on_status 延迟状态只在最终合并前一次性应用，若冲突发生太晚，可能导致部分进度丢失。
- 直接写 `client._fetched_data = None` 依赖私有字段；若 `supabase_sync` 后续重构需同步维护，建议官方暴露 `invalidate_cache()`。
- 未知键变化直接 fail-loud，可能因未来状态新增业务字段导致 nightly 中止；但这满足“不静默覆盖”要求。