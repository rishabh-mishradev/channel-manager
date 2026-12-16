I’ll keep this focused: a drop‑in patch sketch for `pipeline/nightly_run.py`, an explicit decision for the two `on_status` mid‑generation call sites, and offline tests that exercise the conflict path with a fake client. I’ll also list the merge assumptions I consider unverifiable from this file alone.

---

## 1. Design summary

The Defect6 CAS change means `client.upsert(state)` now raises `SupabaseConflictError` when the row was modified concurrently. The run currently treats every upsert as “fire and forget”, so a stale `state` will fail.

The patch introduces:

1. **A base snapshot** taken immediately after `merge_pack_into_state()` — i.e. just before the first upsert. Diffs are computed against this snapshot.
2. **A guarded upsert helper** that:
   - tries the original upsert;
   - on `SupabaseConflictError` does a fresh `client.fetch()`;
   - re‑merges *only this run’s touched top‑level keys* onto the fresh row;
   - retries exactly once;
   - on the second conflict either raises (strict sites) or records/defer (mid‑generation sites).

**Decision for `on_status` mid‑generation lambdas (lines ≈237 and ≈253): defer, don’t abort.**

Justification:

- The mid‑generation upserts are savepoints, not authoritative commits. The first upsert (line ≈217) already persists the prompt/hook history before heavy generation starts, so losing a mid‑run savepoint does not lose the day’s core inputs.
- Aborting on a savepoint conflict would discard an expensive, long‑running ACE/render job purely to resolve a race that the final upsert can resolve.
- Deferring with a single inline retry keeps transient races mostly healed immediately, while a genuinely pathological second conflict is recorded and propagated to the summary rather than silently lost.
- The final upsert (line ≈313) remains strict: first conflict → fresh fetch + merge → retry; second conflict → raise loudly, failing the nightly run as required.

---

## 2. Patch sketch

The helpers go near the top of the file, after the imports. Only the four call sites change.

```python
# ── new helpers ──────────────────────────────────────────────────────────

def _state_snapshot(state):
    """Deep copy so later mutation of `state` can't corrupt a base diff."""
    return json.loads(json.dumps(state, default=str))


def _overlay_run_delta(base_snapshot, fresh_state, target_state):
    """Re-apply only the top-level keys this run dirtied.

    Conservative strategy: overlay a key iff its current value differs from
    the base snapshot taken at run start. Unrelated keys (possibly written
    concurrently by another process) are preserved untouched.

    NOTE (unverifiable): arrays are treated as atomic blobs. If another
    process appends to the same array (e.g. generation_jobs) while we run,
    the overlay replaces the whole array with ours. Deep merging would
    require per-key schema knowledge we cannot guarantee here.
    """
    payload = _state_snapshot(fresh_state)
    changed = [
        k for k in target_state
        if k not in ("id", "createdAt", "updatedAt", "version")
        and base_snapshot.get(k) != target_state.get(k)
    ]
    for k in changed:
        payload[k] = _state_snapshot(target_state[k])
    return payload


def upsert_run_state(client, base_snapshot, state, label, allow_defer=False):
    """Upsert with CAS-conflict handling.

    allow_defer=True:
        first conflict -> fresh-fetch + overlay + retry once;
        second conflict -> return {"ok": False, "deferred": True}, don't raise.

    allow_defer=False:
        first conflict -> fresh-fetch + overlay + retry once;
        second conflict -> raise loudly (caller fails the run).
    """
    try:
        client.upsert(state)
        return {"ok": True, "label": label, "retried": False}
    except supabase_sync.SupabaseConflictError:
        fresh = client.fetch()          # fresh-fetch
        payload = _overlay_run_delta(base_snapshot, fresh, state)
        try:
            client.upsert(payload)
            # Keep the in-memory state aligned with what we persisted so
            # later diffing/state-ids stay coherent.
            for k, v in payload.items():
                state[k] = v
            return {"ok": True, "label": label, "retried": True}
        except supabase_sync.SupabaseConflictError as second_conflict:
            if allow_defer:
                return {
                    "ok": False,
                    "label": label,
                    "deferred": True,
                    "error": f"second conflict: {second_conflict}"[:300],
                }
            raise
```

### Call site 1 — first upsert, pre‑generation (line ≈217)

Before the upsert, capture the base snapshot. Then call the guarded version.

```python
    # (existing lines above unchanged)
    state, merge_summary = supabase_sync.merge_pack_into_state(state, pack)
    summary["merge"] = merge_summary

    # ── NEW ──
    _run_base = _state_snapshot(state)
    _pre_gen_write = upsert_run_state(
        client, _run_base, state, "pre_generation", allow_defer=False)
    summary["pre_generation_upsert"] = _pre_gen_write
    # ── /NEW ──
```

### Call sites 2 & 3 — mid‑generation `on_status` lambdas (lines ≈234 and ≈250)

Replace the inline `lambda st: client.upsert(st)` with a small closure that defers on a second conflict and records the attempt. We’ll keep a shared list of mid‑run results so the summary can surface any deferred write.

```python
    # before the first run_queued_jobs() call:
    _mid_write_results = []

    def _mid_status_cb(st, label):
        res = upsert_run_state(
            client, _run_base, st, label, allow_defer=True)
        _mid_write_results.append(res)
        return res
```

Then:

```python
    jobs = generation_jobs.run_queued_jobs(
        state, out_dir, env=env, runners=runners, uploader=uploader,
        on_status=lambda st: _mid_status_cb(st, "mid_gen_main"))
```

and

```python
        extra = generation_jobs.run_queued_jobs(
            state, out_dir, env=env, runners=runners,
            uploader=uploader, limit=1,
            on_status=lambda st: _mid_status_cb(st, "mid_gen_reel"))
```

### Call site 4 — final upsert (line ≈310)

Strict; failure after the retry should abort the run. Also fold in any deferred mid‑generation write results so the summary is honest.

```python
    # ── NEW ──
    _final_write = upsert_run_state(
        client, _run_base, state, "final", allow_defer=False)
    _mid_conflicts = [r for r in _mid_write_results if not r.get("ok")]
    if _mid_conflicts:
        summary["mid_generation_deferred_conflicts"] = _mid_conflicts
    # ── /NEW ──

    summary["supabase"] = {"synced": True, "state_id": client.state_id,
                           "state_row_source": client.row_source,
                           "updated_at": state.get("updatedAt")}
```

`POSTING_ENABLED` remains untouched — posting plans still compute dry‑run flags exactly as before; this patch only changes the Supabase write path.

---

## 3. Offline mock tests

The helpers are isolated enough to test with a fake client that keeps an in‑memory row and simulates optimistic‑locking conflicts. Save the following as `test_nightly_run_conflict.py`.

```python
import json
import sys
import types

import pytest

import supabase_sync
import nightly_run as nr

class FakeClient:
    """In-memory SupabaseState stand-in with CAS/version semantics."""

    def __init__(self, seed_row):
        self.rows = [dict(seed_row)]          # current committed row
        self.calls = []
        self.state_id = seed_row.get("id", "row-1")
        self.row_source = "seed"

    def fetch(self):
        self.calls.append(("fetch",))
        return dict(self.rows[-1])

    def upsert(self, state):
        self.calls.append(("upsert", dict(state)))
        cur = self.rows[-1]
        # simulate 0-row PATCH / ignore-duplicates POST conflict: version
        # mismatch.
        if state.get("updatedAt") != cur.get("updatedAt"):
            raise supabase_sync.SupabaseConflictError()
        next_row = dict(state)
        next_row["updatedAt"] = "next-version"
        self.rows.append(next_row)
        return {"count": 1}


def make_client_with_conflict(seed, external_edit=True):
    """Seed a fake; after first fetch, bump version to force one conflict."""
    client = FakeClient(seed)
    # simulate a concurrent write occurring between our fetch and our upsert
    if external_edit:
        bumped = dict(seed)
        bumped["updatedAt"] = "concurrent-version"
        bumped["foreign_key"] = "other-process-wrote-this"
        client.rows.append(bumped)
    return client


def build_base_and_target():
    base = {
        "id": "row-1",
        "updatedAt": "base-version",
        "generation_jobs": [],
        "server_only_field": "keep-me",
    }
    target = dict(base)
    target["generation_jobs"] = [
        {"id": "job-1", "generation_status": "done"}
    ]
    return base, target


def test_no_conflict_upsert_ok():
    seed = {"id": "row-1", "updatedAt": "base-version",
            "server_only_field": "keep-me", "generation_jobs": []}
    client = FakeClient(seed)
    base, target = build_base_and_target()
    base["id"] = seed["id"]; base["updatedAt"] = seed["updatedAt"]

    res = nr.upsert_run_state(client, base, target, "no-conflict")

    assert res["ok"] is True
    assert res["retried"] is False
    # exactly one upsert, no fetch needed
    assert [c[0] for c in client.calls] == ["upsert"]


def test_first_conflict_fresh_fetch_merge_retry():
    seed = {"id": "row-1", "updatedAt": "base-version",
            "server_only_field": "keep-me", "generation_jobs": []}
    client = make_client_with_conflict(seed)
    base, target = build_base_and_target()
    base["id"] = seed["id"]; base["updatedAt"] = seed["updatedAt"]

    res = nr.upsert_run_state(client, base, target, "retry-once")

    assert res["ok"] is True
    assert res["retried"] is True
    # fetch happened once, then second upsert
    assert [c[0] for c in client.calls] == ["upsert", "fetch", "upsert"]

    persisted = client.rows[-1]
    # our dirty key applied
    assert persisted["generation_jobs"][0]["generation_status"] == "done"
    # unrelated concurrent key preserved
    assert persisted["foreign_key"] == "other-process-wrote-this"
    # untouched field preserved
    assert persisted["server_only_field"] == "keep-me"


def test_second_conflict_strict_raises():
    seed = {"id": "row-1", "updatedAt": "base-version",
            "server_only_field": "keep-me", "generation_jobs": []}
    client = make_client_with_conflict(seed)
    # force a *second* conflict after our fresh fetch by making the fetch
    # return yet another newer version than what we'll try to upsert.
    class AlwaysConflictClient(FakeClient):
        def fetch(self):
            self.calls.append(("fetch",))
            row = dict(self.rows[-1])
            row["updatedAt"] = "even-newer"
            return row

    client = AlwaysConflictClient(seed)
    client.rows.append(dict(seed, updatedAt="concurrent-version"))
    base, target = build_base_and_target()
    base["id"] = seed["id"]; base["updatedAt"] = seed["updatedAt"]

    with pytest.raises(supabase_sync.SupabaseConflictError):
        nr.upsert_run_state(client, base, target, "strict", allow_defer=False)


def test_second_conflict_deferred_does_not_raise():
    seed = {"id": "row-1", "updatedAt": "base-version",
            "server_only_field": "keep-me", "generation_jobs": []}
    client = AlwaysConflictClient = type("AlwaysConflict", (FakeClient,), {})
    # simplest: reuse the always-conflict pattern via subclass inside test
    class ConflictClient(FakeClient):
        def fetch(self):
            self.calls.append(("fetch",))
            row = dict(self.rows[-1])
            row["updatedAt"] = "even-newer"
            return row

    client = ConflictClient(seed)
    client.rows.append(dict(seed, updatedAt="concurrent-version"))
    base, target = build_base_and_target()
    base["id"] = seed["id"]; base["updatedAt"] = seed["updatedAt"]

    res = nr.upsert_run_state(
        client, base, target, "deferred", allow_defer=True)

    assert res["ok"] is False
    assert res["deferred"] is True
    assert "second conflict" in res["error"]


def test_overlay_preserves_unrelated_remote_keys():
    seed = {"id": "row-1", "updatedAt": "base-version",
            "server_only_field": "keep-me", "generation_jobs": []}
    client = make_client_with_conflict(seed)
    base, target = build_base_and_target()
    base["id"] = seed["id"]; base["updatedAt"] = seed["updatedAt"]

    nr.upsert_run_state(client, base, target, "check-merge")

    persisted = client.rows[-1]
    assert persisted["server_only_field"] == "keep-me"
    assert persisted["foreign_key"] == "other-process-wrote-this"
    assert persisted["generation_jobs"][0]["id"] == "job-1"
```

Run with:

```bash
python -m pytest test_nightly_run_conflict.py -v
```

---

## 4. Unverifiable merge assumptions (flagged)

| # | Assumption | Why it’s unverifiable here |
|---|------------|------------------------------|
| 1 | **Top-level arrays are atomic blobs.** If a concurrent writer appends to `generation_jobs` (or replaces it) while we run, our overlay replaces the whole array with ours. | We don’t have the table/array schema or a deep‑merge contract in `nightly_run.py` alone. |
| 2 | **The base snapshot diff detects exactly “this run’s changes”.** We assume no other code path mutates the same keys between snapshot and the next upsert. | The module’s internal mutations are scattered; we snap once and trust the diff. |
| 3 | **`client.fetch()` after a conflict returns the latest committed row that our conflict detection will accept.** | Hosted Supabase read‑after‑write consistency and replication lag aren’t observable from this file. |
| 4 | **Row version/`updatedAt` semantics are consistent across the 0-row PATCH and ignore‑duplicates POST paths.** | Defect6 explicitly changed that behavior; we rely on `client.upsert` raising exactly `SupabaseConflictError` — we don’t verify the wire protocol here. |
| 5 | **`client.state_id`/`row_source` are refreshed by a successful retry.** | The summary prints them after the final upsert; if the client caches the old row id, the summary could report a stale id. No contract documents this. |

---

## 5. Summary

- **Pre‑generation upsert** → strict retry once, second conflict fails the run.
- **Mid‑generation `on_status` savepoints** → one retry, defer on a second conflict, record in summary, never abort generation.
- **Final upsert** → strict retry once, second conflict fails the run loudly.
- All changes are contained in `nightly_run.py`; `supabase_sync.py` is unchanged.
- `POSTING_ENABLED` remains `false` — posting plan computation and dry‑run flags are untouched.