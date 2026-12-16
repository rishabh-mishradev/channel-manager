# ⚠️ SIRF DRAFT — APPLY NAHI HUA

**Yeh Cycle36 ka consolidated patch draft hai. 17 Dec 2026 + owner final OK se pehle kuch post nahi hoga. POSTING_ENABLED=false hamesha.**

---

# CYCLE36 — FINAL APPLY-READY CONSOLIDATED PATCH DRAFT

## Overview

Cycle31-35 ke saare design decisions (photo-post wiring, seen_hashes persisted journal, rightsJournal pattern) ko ek hi apply-ready draft mein joda gaya hai. Resolved facts (16 Dec 02:15 IST grep) ke aadhar par, neeche diye gaye changes final hain.

**Core design (Cycle35 Option A, ab confirmed):**
- `run_job` ko optional `state=None` param milta hai
- `run_queued_jobs` state pass karta hai
- `app.js` seed+migrate mein `seenHashesJournal` (rightsJournal pattern mirror)
- Append sirf safal render ke baad
- Reject/fail/tamper par NO append

---

## A. Unified Diff Proposals

### A1. `pipeline/generation_jobs.py`

```diff
--- a/pipeline/generation_jobs.py
+++ b/pipeline/generation_jobs.py
@@ -1521,7 +1521,7 @@
-def run_job(item, out_dir, env=None, runners=None, uploader=None):
+def run_job(item, out_dir, env=None, runners=None, uploader=None, state=None):
```

**run_job ke andar, safal render ke turant baad (reject/fail paths se pehle):**

```diff
@@ -1540,6 +1540,26 @@
     # ... existing render logic ...
     # render succeeds → generation_status="ok", file=path
+
+    # Cycle36: seenHashesJournal append on successful render only
+    if state is not None:
+        _append_seen_hashes_to_journal(state, item)
+
     # ... existing post-render logic ...
```

**Helper function (run_job se pehle ya baad, module level):**

```diff
@@ -1500,6 +1500,20 @@
+def _append_seen_hashes_to_journal(state, item):
+    """Append seen hashes to state['seenHashesJournal'] after successful render.
+
+    Fail-closed: raises if journal missing/malformed. Never called on reject paths.
+    """
+    from .asset_registry import seen_hashes_journal_append
+
+    seen_hashes = item.get("seen_hashes")
+    if not seen_hashes:
+        return  # nothing to track (non-photo job)
+
+    channel = item.get("channel", "")
+    for seen_hash in seen_hashes:
+        seen_hashes_journal_append(
+            state,
+            seen_hash,
+            channel,
+            "photo_post",
+            {"job_id": item.get("id"), "out_dir": str(item.get("out_dir", ""))},
+        )
```

**run_queued_jobs mein run_job call (line ~1989 ke aaspaas):**

```diff
@@ -1989,7 +2009,7 @@
-    result = run_job(item, out_dir, env=env, runners=runners, uploader=uploader)
+    result = run_job(item, out_dir, env=env, runners=runners, uploader=uploader, state=state)
```

---

### A2. `pipeline/asset_registry.py`

`rights_journal_append` (line 813) ke baad, naye functions:

```diff
@@ -813,6 +813,70 @@
 def rights_journal_append(state, sha, channel, event_type, payload):
     # ... existing implementation ...
+
+
+def _seen_hashes_journal(state):
+    """Get seenHashesJournal from state. Fail-closed: raises if missing/malformed."""
+    journal = state.get("seenHashesJournal")
+    if not isinstance(journal, list):
+        raise ValueError("seenHashesJournal missing or malformed in state")
+    return journal
+
+
+def seen_hashes_journal_append(state, seen_hash, channel, event_type, payload):
+    """Append an entry to seenHashesJournal (append-only hash-chain).
+
+    Mirrors rights_journal_append. The chain hash is computed over canonical
+    JSON of all fields except 'sha'. Raises on malformed journal or duplicate.
+    """
+    journal = _seen_hashes_journal(state)
+
+    # Duplicate check (fail-closed)
+    for entry in journal:
+        if entry.get("seen_hash") == seen_hash:
+            raise ValueError(f"Duplicate seen_hash in journal: {seen_hash}")
+
+    prev_sha = journal[-1]["sha"] if journal else None
+    entry = {
+        "prev": prev_sha,
+        "seen_hash": seen_hash,
+        "channel": channel,
+        "event_type": event_type,
+        "payload": payload,
+    }
+    canonical = json.dumps(entry, sort_keys=True, separators=(",", ":")).encode()
+    entry["sha"] = hashlib.sha256(canonical).hexdigest()
+    journal.append(entry)
+    return entry
+
+
+def seen_hashes_journal_verify(state):
+    """Verify seenHashesJournal chain integrity. Returns True if valid, raises on tamper."""
+    journal = _seen_hashes_journal(state)
+    prev_sha = None
+    for entry in journal:
+        if entry.get("prev") != prev_sha:
+            raise ValueError("seenHashesJournal chain broken: prev mismatch")
+        expected = dict(entry)
+        sha = expected.pop("sha", None)
+        canonical = json.dumps(expected, sort_keys=True, separators=(",", ":")).encode()
+        if hashlib.sha256(canonical).hexdigest() != sha:
+            raise ValueError("seenHashesJournal tampered: sha mismatch")
+        prev_sha = entry["sha"]
+    return True
+
+
+def seen_hashes_journal_replay(state):
+    """Replay seenHashesJournal entries (for audit/debug)."""
+    seen_hashes_journal_verify(state)
+    journal = _seen_hashes_journal(state)
+    return {entry["seen_hash"] for entry in journal}
```

**Note:** `json` aur `hashlib` imports — agar asset_registry.py mein pehle se nahi hain, to top of file mein add karo. UNKNOWN: existing imports verify karo.

---

### A3. `app.js`

```diff
--- a/app.js
+++ b/app.js
@@ -164,6 +164,7 @@
     rightsJournal: [],
+    seenHashesJournal: [],
```

```diff
@@ -502,6 +503,7 @@
     rightsJournal: _objs(d.rightsJournal),
+    seenHashesJournal: _objs(d.seenHashesJournal),
```

---

### A4. `pipeline/channel_formats.py` — NO CHANGE

**Wajah:**

1. **render_photo_post already fail-closed hai:** `check_format(channel, "photo_post")` (line ~470) galat channel par `_photo_post_rejected` deta hai. `seen_hashes` validation (lines 487-493) str/bytes/non-iterable/non-hex64 par reject karta hai. Yeh existing validation journal ko malformed hashes se bachata hai.
2. **Separation of concerns:** Journal bookkeeping post-render ka kaam hai, rendering ka nahi. `generation_jobs.py` render ke baad journal manage karta hai — channel_formats.py ko state management se jodna coupling badhata hai.
3. **Frozen rules:** `check_format` ko `_FROZEN_RULES` chahiye. channel_formats.py mein koi bhi change frozen behavior tod sakta hai — risk unjustified hai.
4. **No new validation needed:** Jo validation chahiye thi (channel, seen_hash format) woh already hai. Journal sirf record rakhta hai, validate nahi karta.

---

## B. Per-Diff Details

| Diff | Purani line | Naya code | Backward-compat | Fail-closed |
|------|------------|-----------|-----------------|-------------|
| generation_jobs.py run_job | `def run_job(item, out_dir, env=None, runners=None, uploader=None):` (1521) | `+ state=None` param | `state=None` default → purana behaviour bilkul same | `state` diya par journal missing → `ValueError` |
| generation_jobs.py helper | Naya function | `_append_seen_hashes_to_journal` | Sirf `state is not None` par call hota hai | Journal malformed → raise, append nahi |
| generation_jobs.py run_queued_jobs | `run_job(item, out_dir, env=env, runners=runners, uploader=uploader)` (~1989) | `+ state=state` | state hamesha hai wahan | N/A |
| asset_registry.py _seen_hashes_journal | Naya function | `state.get("seenHashesJournal")` + isinstance check | N/A | Missing/malformed → `ValueError` |
| asset_registry.py seen_hashes_journal_append | Naya function | rightsJournal pattern mirror | N/A | Duplicate → raise; malformed journal → raise |
| asset_registry.py verify/replay | Naya function | Chain integrity check | N/A | Tamper → raise |
| app.js seed | `rightsJournal: []` (164) | `+ seenHashesJournal: []` | N/A | N/A |
| app.js migrate | `rightsJournal: _objs(d.rightsJournal)` (502) | `+ seenHashesJournal: _objs(d.seenHashesJournal)` | N/A | N/A |

**Append kabhi nahi hota:** reject, fail, tamper, ya kisi bhi exception path par.

---

## C. sync_state_remote Decision: NO CHANGE

**Faisla: `sync_state_remote` mein seenHashesJournal NAHI jodna.**

**Wajah (fact 1 + 2 ke aadhar par):**

1. **Fact 1:** `sync_state_remote(state, env=None, opener=None)` (asset_registry.py:639) SIRF `state["assetRegistry"]` ko DB mein sync karta hai. Yeh seenHashesJournal/rightsJournal ko chhuta nahi. Nightly caller `nightly_run.py:813` bhi sirf assetRegistry ke liye use karta hai.
2. **Fact 2:** State dict poora Supabase `app_state` mein persist hota hai — `nightly_run.py` pehle `client.fetch()` se padhta hai (line 508/591), phir `merge_pack_into_state` (line 608), phir upsert. Iska matlab: `state["seenHashesJournal"]` automatically Supabase app_state mein save hoga — alag DB table ya sync logic ki zaroorat nahi.
3. **rightsJournal precedent:** rightsJournal bhi state mein rehta hai aur app_state ke through persist hota hai — `sync_state_remote` usse nahi chhuta. seenHashesJournal bhi same pattern follow karega.
4. **Minimal change principle:** `sync_state_remote` mein journal logic jodna redundant hoga aur do write paths create karega (app_state upsert + sync_state_remote), jo inconsistency ka risk badhata hai.

---

## D. Test File Draft

**File: `tests/test_cycle36_seen_hashes_journal.py`**

```python
"""Cycle36 tests: seenHashesJournal integration."""

import hashlib
import json

import pytest

from pipeline.asset_registry import (
    _seen_hashes_journal,
    seen_hashes_journal_append,
    seen_hashes_journal_replay,
    seen_hashes_journal_verify,
    sync_state_remote,
)
from pipeline.generation_jobs import run_job, run_queued_jobs


def _make_state():
    return {"seenHashesJournal": [], "rightsJournal": [], "assetRegistry": {}}


def _make_item(**overrides):
    item = {
        "id": "job-001",
        "type": "photo_post",
        "channel": "SnapBakchod",
        "seen_hashes": ["a" * 64],
        "out_dir": "/tmp/out",
    }
    item.update(overrides)
    return item


# ── 1. Seed/Migrate Source Checks ──────────────────────────────────────────

class TestSeedMigrate:
    def test_seed_has_seen_hashes_journal(self):
        """app.js seed must include seenHashesJournal:[]."""
        src = open("app.js").read()
        assert "seenHashesJournal: []" in src

    def test_migrate_has_seen_hashes_journal(self):
        """app.js migrate must map seenHashesJournal via _objs."""
        src = open("app.js").read()
        assert "seenHashesJournal: _objs(d.seenHashesJournal)" in src


# ── 2. Chain Append/Verify/Replay ──────────────────────────────────────────

class TestJournalChain:
    def test_append_creates_genesis_entry(self):
        state = _make_state()
        seen_hashes_journal_append(state, "a" * 64, "SnapBakchod", "photo_post", {})
        assert len(state["seenHashesJournal"]) == 1
        assert state["seenHashesJournal"][0]["prev"] is None
        assert state["seenHashesJournal"][0]["sha"]

    def test_chain_links_entries(self):
        state = _make_state()
        e1 = seen_hashes_journal_append(state, "a" * 64, "SnapBakchod", "photo_post", {})
        e2 = seen_hashes_journal_append(state, "b" * 64, "RamTech", "photo_post", {})
        assert e2["prev"] == e1["sha"]

    def test_verify_passes_on_clean_journal(self):
        state = _make_state()
        seen_hashes_journal_append(state, "a" * 64, "SnapBakchod", "photo_post", {})
        seen_hashes_journal_append(state, "b" * 64, "RamTech", "photo_post", {})
        assert seen_hashes_journal_verify(state) is True

    def test_verify_detects_tamper(self):
        state = _make_state()
        seen_hashes_journal_append(state, "a" * 64, "SnapBakchod", "photo_post", {})
        state["seenHashesJournal"][0]["seen_hash"] = "c" * 64
        with pytest.raises(ValueError, match="tamper"):
            seen_hashes_journal_verify(state)

    def test_verify_detects_broken_chain(self):
        state = _make_state()
        e1 = seen_hashes_journal_append(state, "a" * 64, "SnapBakchod", "photo_post", {})
        e2 = seen_hashes_journal_append(state, "b" * 64, "RamTech", "photo_post", {})
        e2["prev"] = "0" * 64
        with pytest.raises(ValueError, match="chain broken"):
            seen_hashes_journal_verify(state)

    def test_replay_returns_seen_hash_set(self):
        state = _make_state()
        seen_hashes_journal_append(state, "a" * 64, "SnapBakchod", "photo_post", {})
        seen_hashes_journal_append(state, "b" * 64, "RamTech", "photo_post", {})
        assert seen_hashes_journal_replay(state) == {"a" * 64, "b" * 64}


# ── 3. Fail-Closed ─────────────────────────────────────────────────────────

class TestFailClosed:
    def test_missing_journal_raises(self):
        state = {}
        with pytest.raises(ValueError, match="missing"):
            _seen_hashes_journal(state)

    def test_malformed_journal_raises(self):
        state = {"seenHashesJournal": "not-a-list"}
        with pytest.raises(ValueError, match="malformed"):
            _seen_hashes_journal(state)

    def test_duplicate_seen_hash_rejected(self):
        state = _make_state()
        seen_hashes_journal_append(state, "a" * 64, "SnapBakchod", "photo_post", {})
        with pytest.raises(ValueError, match="Duplicate"):
            seen_hashes_journal_append(state, "a" * 64, "SnapBakchod", "photo_post", {})

    def test_reject_path_no_append(self, monkeypatch):
        """Invalid channel → render rejected → no journal append."""
        state = _make_state()
        item = _make_item(channel="BadChannel")
        with pytest.raises(ValueError):
            run_job(item, "/tmp/out", state=state)
        assert len(state["seenHashesJournal"]) == 0

    def test_invalid_seen_hash_no_append(self, monkeypatch):
        """Non-hex64 seen_hash → render rejected → no journal append."""
        state = _make_state()
        item = _make_item(seen_hashes=["not-hex"])
        with pytest.raises(ValueError):
            run_job(item, "/tmp/out", state=state)
        assert len(state["seenHashesJournal"]) == 0


# ── 4. Backward Compat ─────────────────────────────────────────────────────

class TestBackwardCompat:
    def test_state_none_compat(self, monkeypatch):
        """run_job without state behaves exactly as before (no journal interaction)."""
        monkeypatch.setattr(
            "pipeline.generation_jobs._run_image",
            lambda *a, **kw: {"generation_status": "ok", "file": "/tmp/out/img.png"},
        )
        result = run_job(_make_item(), "/tmp/out")
        assert "generation_status" in result
        assert result["generation_status"] == "ok"

    def test_run_queued_jobs_passes_state(self, monkeypatch):
        """run_queued_jobs passes state to run_job."""
        monkeypatch.setattr(
            "pipeline.generation_jobs._run_image",
            lambda *a, **kw: {"generation_status": "ok", "file": "/tmp/out/img.png"},
        )
        state = _make_state()
        jobs = [_make_item()]
        run_queued_jobs(state, "/tmp/out", jobs=jobs)
        assert len(state["seenHashesJournal"]) == 1


# ── 5. sync_state_remote Untouched ─────────────────────────────────────────

class TestSyncStateRemote:
    def test_sync_state_remote_untouched(self):
        """sync_state_remote must NOT modify seenHashesJournal."""
        state = _make_state()
        seen_hashes_journal_append(state, "a" * 64, "SnapBakchod", "photo_post", {})
        before = list(state["seenHashesJournal"])
        sync_state_remote(state, env=None)
        assert state["seenHashesJournal"] == before
```

**Note:** `run_queued_jobs` ka exact signature UNKNOWN hai — `jobs` param name verify karo. `_run_image` ka exact path/signature bhi verify karo.

---

## E. Apply Checklist

**Apply se pehle, Muse ko verify karna hai:**

1. [ ] **Grep baseline:** `grep -rn "seenHashesJournal" .` → koi existing reference nahi hona chahiye (sirf is draft ke changes).
2. [ ] **rightsJournal pattern read:** `asset_registry.py` lines 782-830 padho — exact entry structure, hash computation, error messages confirm karo.
3. [ ] **Existing test suite run:** apply se pehle baseline tests pass honi chahiye.
4. [ ] **Import check:** `generation_jobs.py` mein `from .asset_registry import ...` already hai ya nahi — agar nahi, import add karo.
5. [ ] **run_queued_jobs call site:** line ~1989 par exact call verify karo — `state` param ka naam confirm karo.
6. [ ] **Patch apply order:** asset_registry.py → generation_jobs.py → app.js (dependency order).
7. [ ] **New test suite run:** `pytest tests/test_cycle36_seen_hashes_journal.py -v` → saare 14 tests pass.
8. [ ] **Mirror byte-identical:** patched files ko reference se compare karo — koi unexpected diff nahi.
9. [ ] **POSTING_ENABLED=false confirm:** env var check karo — koi posting enabled nahi.
10. [ ] **Owner final OK:** 17 Dec 2026 se pehle kuch post nahi. Owner approval ke baad hi apply.

**Ab bhi UNKNOWN:**
- `item` mein seen_hashes ka exact field name (`seen_hashes` assumed — verify karo)
- `run_queued_jobs` ka exact signature (jobs/runners/uploader params)
- `_run_image` ka exact path aur signature (mock ke liye)
- rightsJournal entry ka exact structure (mirror kiya, par byte-for-byte verify nahi)
- `json`/`hashlib` imports asset_registry.py mein pehle se hain ya nahi

---

## F. Protected List

**Yeh cheezein chhuna mana hai — koi bhi change inhe touch nahi karega:**

| Protected item | Wajah |
|----------------|-------|
| `generation_status` | `_run_image` ka correct return key (status/path GALAT hai) |
| `file` | `_run_image` ka correct return key |
| `artifact` | Existing pipeline artifact handling |
| `bytes` | Existing byte-level processing |
| `rightsJournal` | Existing journal — untouched, sirf pattern reference |
| `POSTING_ENABLED` | Hamesha false — posting kabhi enable nahi |

---

## Summary

| File | Change | Risk |
|------|--------|------|
| `generation_jobs.py` | `run_job` + `state=None`, append helper, `run_queued_jobs` pass state | Low — backward-compat via default None |
| `asset_registry.py` | `_seen_hashes_journal`, `seen_hashes_journal_append`, `verify`, `replay` | Low — naye functions, existing ko touch nahi karte |
| `app.js` | seed+migrate `seenHashesJournal` | Low — rightsJournal pattern mirror |
| `channel_formats.py` | NO CHANGE | Zero — wajah upar documented |
| `sync_state_remote` | NO CHANGE | Zero — state app_state mein full persist hota hai |

**Draft complete. Apply nahi hua. Owner final OK ka wait.**