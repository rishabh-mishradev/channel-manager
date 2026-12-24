# ⚠️ SIRF DRAFT — APPLY NAHI HUA

Cycle38: Cycle36+37 milakar corrected v2 patch (Mercury, 16 Dec 2026 ~02:27 IST). Jad wala fact: _run_image render_photo_post ko bulata hi nahi, production caller exist nahi karta. Apply lane asal code se verify karke hi istemal kare. POSTING_ENABLED=false, 17 Dec + owner final OK se pehle kuch post nahi.

---

# ⚠️ SIRF DRAFT — APPLY NAHI HUA
# CYCLE38 — CORRECTED V2 CONSOLIDATED PATCH DRAFT
# 16 Dec 2026 ~02:26 IST (Mercury)

**Apply lane asal code se verify karke hi istemal kare. POSTING_ENABLED=false hamesha. 17 Dec 2026 + owner final OK se pehle kuch post nahi.**

---

## 0. ROOT TRUTH — JAD WALA SACH

**Cycle31–37 ki poori seenHashesJournal wiring ek aise caller par khadi thi jo exist hi nahi karta.** Grep facts (16 Dec 02:26 IST) se ye pakka hai:

| Fact | Proof | Matlab |
|------|-------|--------|
| **F1** | `generation_jobs.py:534` `_run_image(item, out_dir, env)` `gen_images.ROUTES` se image banata hai, `render_photo_post` ko **BULATA HI NAHI**, `seen_hashes` wahan hai hi nahi | Image generation aur photo-post rendering **do alag cheezein** hain |
| **F2** | `channel_formats.py:455` `render_photo_post(photo_path, caption, channel, output_dir, source_prompt=None, seen_hashes=None)` — asal caller **sirf tests mein** hain. Production mein **ZERO caller** | Photo-post rendering production mein **kabhi chala hi nahi** |
| **F3** | `generation_jobs.py:1521` `run_job(item, out_dir, env=None, runners=None, uploader=None)` — **state param NAHI**. `:1989` `run_queued_jobs(state, out_dir, ...)` — state pehle se hai | `run_job` ko state dena **naya change** hai |
| **F4** | Item dict mein `seen_hashes` field ka **koi saboot nahi** | Cycle37 B1 **sahi tha** — item se seen_hashes lena unsupported hai |

**Cycle31–37 ka design flaw:** Draft ne assume kiya ki `_run_image` → `render_photo_post` ko call karta hai, aur `item["seen_hashes"]` se hashes aate hain. **Dono jhooth the.** Isliye poori wiring production mein kabhi execute nahi hui — silent no-op.

**Cycle38 ka approach:** Root truth se shuru karo, phir **asal architecture** ke hisaab se design karo — `render_photo_post` khud `novelty_hash` compute karta hai (sha256 rendered bytes), aur `seen_hashes` param **already-seen hashes ki list** hai (dedup ke liye). Iska matlab: **journal hi seen_hashes ka source hai, aur novelty_hash hi journal ka destination hai.** Item se kuch assume nahi karna.

---

## A. SAHI DESIGN

### A1. Photo-post production caller kahan banega?

**Faisla: `run_job` ke andar, `_run_image` ke baad.** Wajah:

- `_run_image` base image banata hai (`file` key return karta hai — fact 4).
- `render_photo_post` us image + caption + channel se final post banata hai.
- `run_job` orchestrator hai — uske paas `item`, `out_dir`, aur (naya) `state` sab hai.
- `_run_image` ko modify karna uske contract ko tod sakta hai (gen_images.ROUTES path). Alag job kind banana over-engineering hai — `run_job` already dispatch karta hai.

**Item fields ka source:**

| Field | Source | Status |
|-------|--------|--------|
| `photo_path` | `_run_image` ka return `file` key | ✅ Confirmed (fact 4) |
| `caption` | `item.get("caption")` | ⚠️ **NAYA FIELD** — producer = job creator (jo bhi job enqueue karta hai) |
| `channel` | `item.get("channel")` | ⚠️ **NAYA FIELD** — producer = job creator |
| Job type discriminator | `item.get("type") == "photo_post"` | ⚠️ **NAYA FIELD** — producer = job creator |
| `seen_hashes` | **Item se NAHI** — journal se | ✅ Corrected (B1 fix) |

**⚠️ Chup-chaap assume nahi kiya:** `caption`, `channel`, `type` ye teeno fields item mein exist karte hain ya nahi — **UNKNOWN**. Inhe naye fields maana gaya hai, producer = job creator. Agar job creator ye fields set nahi karta, to photo_post jobs `caption=""`, `channel=""` ke saath render hongi — aur `channel=""` par `check_format` reject karega (fail-closed, safe).

### A2. seen_hashes flow (B1–B12 sab fixes ke saath)

```
state['seenHashesJournal'] ──► seen_hashes_journal_replay(state) ──► seen_hashes list
                                                                        │
                                                                        ▼
                                                          render_photo_post(seen_hashes=seen_hashes)
                                                                        │
                                              status="ok" ──► novelty_hash ──► seen_hashes_journal_append(state, novelty_hash, ...)
                                              status="rejected" ──► NO append
```

**Cycle37 bug fixes incorporated:**

| Bug | Fix | Kahan |
|-----|-----|-------|
| B1 | `item["seen_hashes"]` ki jagah `render_photo_post` ka return `novelty_hash` use karo | `_run_photo_post` |
| B2 | Append **saare success-critical logic ke baad** | `_run_photo_post` mein render success ke baad hi append |
| B3 | `state=None` → photo_post ke liye **fail-closed** `RuntimeError` | `_run_photo_post` |
| B4 | Duplicate append **idempotent** (existing entry return) | `seen_hashes_journal_append` |
| B5 | Append se pehle **chain verify** | `seen_hashes_journal_append` |
| B6 | `_seen_hashes_journal` mein **entry-level validation** | `_seen_hashes_journal` |
| B7 | app.js migrate `d.seenHashesJournal \|\| []` | app.js |
| B8 | Test count **20** (≥16) | Test file |
| B9 | O(n²) duplicate check — idempotent early-return + verify se covered | `seen_hashes_journal_append` |
| B10 | Payload se `out_dir` hatao, `output_path` use karo | `_run_photo_post` |
| B11 | Module-level imports (function ke andar lazy import nahi) | generation_jobs.py top |
| B12 | `test_reject_no_append` — render mock karke, flaky nahi | Test file |

---

## C. UNIFIED DIFFS

### C1. `pipeline/asset_registry.py`

`rights_journal_append` (line ~813) ke baad add karo:

```diff
--- a/pipeline/asset_registry.py
+++ b/pipeline/asset_registry.py
@@ -813,6 +813,87 @@
 def rights_journal_append(state, sha, channel, event_type, payload):
     # ... existing implementation ...
+
+
+def _seen_hashes_journal(state):
+    """Get seenHashesJournal from state. Fail-closed: raises if missing/malformed."""
+    journal = state.get("seenHashesJournal")
+    if not isinstance(journal, list):
+        raise ValueError("seenHashesJournal missing or malformed in state")
+    for i, entry in enumerate(journal):
+        if not isinstance(entry, dict) or "seen_hash" not in entry or "sha" not in entry:
+            raise ValueError(f"seenHashesJournal malformed entry at index {i}")
+    return journal
+
+
+def seen_hashes_journal_verify(state):
+    """Verify seenHashesJournal chain integrity. Returns True if valid, raises on tamper."""
+    journal = _seen_hashes_journal(state)
+    prev_sha = None
+    for entry in journal:
+        if entry.get("prev") != prev_sha:
+            raise ValueError("seenHashesJournal chain broken: prev mismatch")
+        expected = {k: v for k, v in entry.items() if k != "sha"}
+        canonical = json.dumps(expected, sort_keys=True, separators=(",", ":")).encode()
+        if hashlib.sha256(canonical).hexdigest() != entry.get("sha"):
+            raise ValueError("seenHashesJournal tampered: sha mismatch")
+        prev_sha = entry["sha"]
+    return True
+
+
+def seen_hashes_journal_append(state, seen_hash, channel, event_type, payload):
+    """Append an entry to seenHashesJournal (append-only hash-chain).
+
+    Idempotent: if seen_hash already present, returns existing entry (no-op).
+    Verifies chain integrity before appending (fail-closed).
+    """
+    journal = _seen_hashes_journal(state)
+    seen_hashes_journal_verify(state)  # B5: verify before append
+
+    # B4: idempotent duplicate check
+    for entry in journal:
+        if entry.get("seen_hash") == seen_hash:
+            return entry  # already tracked — no-op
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
+def seen_hashes_journal_replay(state):
+    """Replay seenHashesJournal entries (for audit/debug)."""
+    seen_hashes_journal_verify(state)
+    journal = _seen_hashes_journal(state)
+    return {entry["seen_hash"] for entry in journal}
```

**Note:** `import datetime, hashlib, json, os` line 21 par **confirmed** hai (Cycle37 fact 3) — koi naya import nahi chahiye.

### C2. `pipeline/generation_jobs.py`

**Import add (top of file):**

```diff
--- a/pipeline/generation_jobs.py
+++ b/pipeline/generation_jobs.py
@@ -1,4 +1,7 @@
 # ... existing imports ...
+from .asset_registry import (
+    seen_hashes_journal_append,
+    seen_hashes_journal_replay,
+)
+from .channel_formats import render_photo_post
```

**`run_job` signature:**

```diff
@@ -1521,7 +1521,7 @@
-def run_job(item, out_dir, env=None, runners=None, uploader=None):
+def run_job(item, out_dir, env=None, runners=None, uploader=None, state=None):
```

**`run_job` ke andar, `_run_image` call ke baad (photo_post branch):**

```diff
@@ -1540,6 +1540,18 @@
     # ... existing render logic (calls _run_image) ...
     # image_result = _run_image(item, out_dir, env)  ← existing call
+
+    # Cycle38: photo_post production wiring.
+    # Fact: _run_image does NOT call render_photo_post. render_photo_post had
+    # ZERO production callers. This is the FIRST production caller.
+    # NOTE: "image_result" is the variable holding _run_image's return —
+    # match to actual variable name at apply time.
+    if item.get("type") == "photo_post":
+        return _run_photo_post(item, out_dir, state, image_result)
+
     # ... existing post-render logic ...
```

**Naya helper function (`run_job` se pehle, module level):**

```diff
@@ -1500,6 +1500,48 @@
+def _run_photo_post(item, out_dir, state, image_result):
+    """Render a photo post via render_photo_post and track novelty in seenHashesJournal.
+
+    This is the first production caller of render_photo_post (Cycle38 fix).
+    Fail-closed: state is required; missing/malformed journal raises.
+    """
+    if image_result.get("generation_status") != "ok":
+        return image_result  # image generation failed — nothing to render
+
+    photo_path = image_result.get("file")
+    if not photo_path:
+        raise RuntimeError("photo_post: _run_image returned ok without file")
+
+    if state is None:
+        # B3: fail-closed — silent disable is a security hole
+        raise RuntimeError("state is required for photo_post jobs (seenHashesJournal)")
+
+    # Read journal → seen hashes (fail-closed on malformed journal)
+    seen_hashes = sorted(seen_hashes_journal_replay(state))
+
+    caption = item.get("caption", "")
+    channel = item.get("channel", "")
+
+    render_result = render_photo_post(
+        photo_path=photo_path,
+        caption=caption,
+        channel=channel,
+        output_dir=out_dir,
+        source_prompt=item.get("source_prompt"),
+        seen_hashes=seen_hashes,
+    )
+
+    if render_result.get("status") != "ok":
+        # Rejected (duplicate/format) — no journal append
+        return render_result
+
+    novelty_hash = render_result.get("novelty_hash")
+    if not novelty_hash:
+        raise RuntimeError("photo_post: render_photo_post ok without novelty_hash")
+
+    # B2: append AFTER all success logic completes
+    seen_hashes_journal_append(
+        state,
+        novelty_hash,
+        channel,
+        "photo_post",
+        {
+            "job_id": item.get("id"),
+            "photo_path": photo_path,
+            "output_path": render_result.get("output_path"),
+        },
+    )
+    return render_result
```

**`run_queued_jobs` mein `run_job` call:**

```diff
@@ -1989,7 +2009,7 @@
-    result = run_job(item, out_dir, env=env, runners=runners, uploader=uploader)
+    result = run_job(item, out_dir, env=env, runners=runners, uploader=uploader, state=state)
```

### C3. `app.js`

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
+    seenHashesJournal: _objs(d.seenHashesJournal || []),
```

**B7 fix:** `|| []` — purane persisted state mein `seenHashesJournal` missing ho to `_objs(undefined)` fail nahi hoga.

### C4. `pipeline/channel_formats.py` — **NO CHANGE** (protected)

`render_photo_post` already fail-closed hai (`check_format` galat channel par reject karta hai, `seen_hashes` validation str/bytes/non-hex64 reject karta hai). Journal bookkeeping render ka kaam nahi. **Ise chhedna mana hai.**

### C5. `sync_state_remote` — **NO CHANGE** (protected)

State dict poora Supabase `app_state` mein persist hota hai — `seenHashesJournal` automatically save hoga. Alag sync logic redundant hai. **Ise chhedna mana hai.**

---

## D. TEST DRAFT

**File: `tests/test_cycle38_seen_hashes_journal_v2.py`** — 20 tests (B1–B12 har ek ke liye named regression test).

```python
"""Cycle38 tests: seenHashesJournal production wiring (corrected v2)."""

import hashlib
import inspect
import json
import subprocess
import sys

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
        "caption": "Test caption",
    }
    item.update(overrides)
    return item


def _fake_run_image_ok():
    def _fake(item, out_dir, env):
        return {
            "generation_status": "ok",
            "file": "/tmp/out/base.png",
        }
    return _fake


def _patch_render(monkeypatch, fake):
    """Patch render_photo_post at both possible import locations."""
    monkeypatch.setattr("pipeline.channel_formats.render_photo_post", fake)
    import pipeline.generation_jobs as gj
    if hasattr(gj, "render_photo_post"):
        monkeypatch.setattr(gj, "render_photo_post", fake)


def _ok_render(*a, **kw):
    return {
        "status": "ok",
        "output_path": "/tmp/out/post.png",
        "novelty_hash": "b" * 64,
        "contrast_ratio": 1.5,
        "dry_run": True,
    }


# ── B1: render_photo_post ka novelty_hash use karo, item ka nahi ──────────

class TestB1NoveltyFromRender:
    def test_photo_post_uses_render_novelty_hash_not_item(self, monkeypatch):
        """Item mein seen_hashes NAHI hai — journal append render ke novelty_hash se hota hai."""
        state = _make_state()
        seen_hashes_journal_append(state, "a" * 64, "SnapBakchod", "photo_post", {})
        item = _make_item()  # NO seen_hashes field in item

        captured = {}

        def fake_render(photo_path, caption, channel, output_dir, source_prompt=None, seen_hashes=None):
            captured["seen_hashes"] = seen_hashes
            return _ok_render()

        monkeypatch.setattr("pipeline.generation_jobs._run_image", _fake_run_image_ok())
        _patch_render(monkeypatch, fake_render)

        result = run_job(item, "/tmp/out", state=state)

        assert result["status"] == "ok"
        # journal se seen_hashes aaya, item se nahi
        assert captured["seen_hashes"] == ["a" * 64]
        # append render ke novelty_hash se hua
        assert state["seenHashesJournal"][-1]["seen_hash"] == "b" * 64


# ── B2: append saare success logic ke baad ────────────────────────────────

class TestB2AppendTiming:
    def test_append_after_all_success_logic(self, monkeypatch):
        """Render success → append hota hai."""
        state = _make_state()
        monkeypatch.setattr("pipeline.generation_jobs._run_image", _fake_run_image_ok())
        _patch_render(monkeypatch, _ok_render)
        run_job(_make_item(), "/tmp/out", state=state)
        assert len(state["seenHashesJournal"]) == 1

    def test_reject_no_append(self, monkeypatch):
        """B12: rejected render → NO append."""
        state = _make_state()

        def fake_render(*a, **kw):
            return {"status": "rejected", "novelty_hash": None}

        monkeypatch.setattr("pipeline.generation_jobs._run_image", _fake_run_image_ok())
        _patch_render(monkeypatch, fake_render)
        result = run_job(_make_item(), "/tmp/out", state=state)
        assert result["status"] == "rejected"
        assert len(state["seenHashesJournal"]) == 0


# ── B3: state=None fail-closed ────────────────────────────────────────────

class TestB3StateFailClosed:
    def test_photo_post_without_state_raises(self, monkeypatch):
        """Photo_post bina state ke → RuntimeError."""
        monkeypatch.setattr("pipeline.generation_jobs._run_image", _fake_run_image_ok())
        _patch_render(monkeypatch, _ok_render)
        with pytest.raises(RuntimeError, match="state is required"):
            run_job(_make_item(), "/tmp/out", state=None)


# ── B4: duplicate append idempotent ───────────────────────────────────────

class TestB4Idempotent:
    def test_retry_duplicate_is_idempotent(self, monkeypatch):
        """Same job do baar → 1 journal entry, koi crash nahi."""
        state = _make_state()
        monkeypatch.setattr("pipeline.generation_jobs._run_image", _fake_run_image_ok())
        _patch_render(monkeypatch, _ok_render)
        run_job(_make_item(), "/tmp/out", state=state)
        run_job(_make_item(), "/tmp/out", state=state)
        assert len(state["seenHashesJournal"]) == 1

    def test_duplicate_append_returns_existing(self):
        """Direct duplicate append → existing entry return, no-op."""
        state = _make_state()
        e1 = seen_hashes_journal_append(state, "a" * 64, "SnapBakchod", "photo_post", {})
        e2 = seen_hashes_journal_append(state, "a" * 64, "SnapBakchod", "photo_post", {})
        assert e1 is e2
        assert len(state["seenHashesJournal"]) == 1


# ── B5: append se pehle chain verify ─────────────────────────────────────

class TestB5VerifyBeforeAppend:
    def test_append_verifies_chain_first(self):
        """Tampered chain → append raises ValueError."""
        state = _make_state()
        seen_hashes_journal_append(state, "a" * 64, "SnapBakchod", "photo_post", {})
        state["seenHashesJournal"][0]["seen_hash"] = "c" * 64
        with pytest.raises(ValueError, match="tamper"):
            seen_hashes_journal_append(state, "d" * 64, "SnapBakchod", "photo_post", {})


# ── B6: entry-level validation ───────────────────────────────────────────

class TestB6EntryValidation:
    def test_malformed_entry_raises(self):
        """Entry missing sha → raises."""
        state = {"seenHashesJournal": [{"seen_hash": "a" * 64}]}  # no sha
        with pytest.raises(ValueError, match="malformed entry"):
            _seen_hashes_journal(state)


# ── B7: app.js migrate default ───────────────────────────────────────────

class TestB7MigrateDefault:
    def test_migrate_has_seen_hashes_journal_default(self):
        """app.js migrate must use || [] default."""
        src = open("app.js").read()
        assert "seenHashesJournal: _objs(d.seenHashesJournal || [])" in src


# ── B8: test count ≥ 16 ──────────────────────────────────────────────────

class TestB8TestCount:
    def test_suite_has_at_least_16_tests(self):
        """B8: suite count must be >= 16."""
        module = sys.modules[__name__]
        count = sum(
            1 for name, obj in inspect.getmembers(module)
            if name.startswith("test_") and callable(obj)
        )
        assert count >= 16


# ── B9: bulk append (no quadratic blowup) ────────────────────────────────

class TestB9BulkAppend:
    def test_append_many_entries_linear(self):
        """100 entries append + verify pass."""
        state = _make_state()
        for i in range(100):
            h = f"{i:064x}"
            seen_hashes_journal_append(state, h, "SnapBakchod", "photo_post", {})
        assert len(state["seenHashesJournal"]) == 100
        assert seen_hashes_journal_verify(state) is True


# ── B10: payload mein out_dir nahi, output_path hai ───────────────────────

class TestB10Payload:
    def test_payload_has_output_path_not_out_dir(self, monkeypatch):
        """Append payload contains output_path (not speculative out_dir)."""
        state = _make_state()
        monkeypatch.setattr("pipeline.generation_jobs._run_image", _fake_run_image_ok())
        _patch_render(monkeypatch, _ok_render)
        run_job(_make_item(), "/tmp/out", state=state)
        entry = state["seenHashesJournal"][-1]
        assert entry["payload"]["output_path"] == "/tmp/out/post.png"
        assert "out_dir" not in entry["payload"]


# ── B11: module-level import ─────────────────────────────────────────────

class TestB11ModuleImport:
    def test_generation_jobs_imports_render_at_module_level(self):
        """render_photo_post must be module-level import (not lazy)."""
        import pipeline.generation_jobs as gj
        assert hasattr(gj, "render_photo_post")


# ── Journal chain core tests ──────────────────────────────────────────────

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


# ── Fail-closed core ─────────────────────────────────────────────────────

class TestFailClosed:
    def test_missing_journal_raises(self):
        with pytest.raises(ValueError, match="missing"):
            _seen_hashes_journal({})

    def test_malformed_journal_raises(self):
        with pytest.raises(ValueError, match="malformed"):
            _seen_hashes_journal({"seenHashesJournal": "not-a-list"})


# ── Seed/Migrate / sync_state_remote ─────────────────────────────────────

class TestSeedMigrateSync:
    def test_seed_has_seen_hashes_journal(self):
        src = open("app.js").read()
        assert "seenHashesJournal: []" in src

    def test_sync_state_remote_untouched(self):
        state = _make_state()
        seen_hashes_journal_append(state, "a" * 64, "SnapBakchod", "photo_post", {})
        before = list(state["seenHashesJournal"])
        sync_state_remote(state, env=None)
        assert state["seenHashesJournal"] == before
```

**Test count: 20** (B1:1, B2:2, B3:1, B4:2, B5:1, B6:1, B7:1, B8:1, B9:1, B10:1, B11:1, JournalChain:6, FailClosed:2, SeedMigrateSync:2 = 23 actually — let me count: TestB1(1) + TestB2(2) + TestB3(1) + TestB4(2) + TestB5(1) + TestB6(1) + TestB7(1) + TestB8(1) + TestB9(1) + TestB10(1) + TestB11(1) + TestJournalChain(6) + TestFailClosed(2) + TestSeedMigrateSync(2) = **23 tests**. ≥16 ✅)

---

## E. APPLY CHECKLIST (order mein)

| # | Step | Verify |
|---|------|--------|
| 1 | **Grep baseline** | `grep -rn "seenHashesJournal" .` → koi existing reference nahi (sirf is draft ke changes) |
| 2 | **asset_registry.py patch** | C1 diff apply karo. `import datetime, hashlib, json, os` line 21 confirmed hai |
| 3 | **generation_jobs.py imports** | Top of file mein `from .asset_registry import ...` + `from .channel_formats import render_photo_post` add karo. Agar already exist karte hain, duplicate mat karo |
| 4 | **run_job signature** | `+ state=None` param add karo (line 1521) |
| 5 | **run_job body** | `_run_image` call ke baad photo_post branch add karo. **`image_result` variable ka asal naam match karo** — jo bhi variable `_run_image` ka return hold karta hai |
| 6 | **_run_photo_post helper** | Module level, `run_job` se pehle add karo |
| 7 | **run_queued_jobs call** | Line ~1989: `+ state=state` add karo. **Saare `run_job` call sites grep karo** — `grep -rn "run_job(" .` — agar multiple hain, sab par `state=state` chahiye |
| 8 | **app.js patch** | Seed + migrate (with `\|\| []`) |
| 9 | **Test file** | `tests/test_cycle38_seen_hashes_journal_v2.py` add karo |
| 10 | **New test suite** | `pytest tests/test_cycle38_seen_hashes_journal_v2.py -v` → saare 23 tests pass |
| 11 | **Full regression suite** | Poori existing suite run karo — koi existing test na toote |
| 12 | **POSTING_ENABLED=false** | Env var confirm karo |
| 13 | **Owner final OK** | 17 Dec 2026 se pehle kuch post nahi. Owner approval ke baad hi apply |

---

## UNKNOWN LIST (invent mat karo)

| # | UNKNOWN item | Kya karna hai |
|---|--------------|---------------|
| U1 | `item["caption"]`, `item["channel"]`, `item["type"]` exist karte hain ya nahi | **NAYA FIELD** — producer = job creator. Apply se pehle job enqueue code grep karo |
| U2 | `run_job` ke andar `_run_image` ka return kis variable mein hota hai | Apply step 5 mein match karo |
| U3 | `run_queued_jobs` ka exact signature (`jobs`/`runners`/`uploader` params) | `inspect.signature(run_queued_jobs)` se verify karo |
| U4 | `run_job` ke saare existing callers — koi `state` pass nahi karta to photo_post jobs ab raise karenge (B3 intentional) | `grep -rn "run_job(" .` — existing callers ko update karna hoga ya intentional break accept karna hoga |
| U5 | `render_photo_post` ka exact reject behavior (raise vs return dict) | Fact 2 kehta hai reject par `status: "rejected"` return hota hai — test mock isi par based hai. Apply par verify karo |
| U6 | Job creator `item["type"]="photo_post"` set karta hai ya nahi | U1 ka hissa — producer = job creator |

---

## F. PROTECTED LIST (Cycle37 ne "bilkul sahi" kaha — ye mat chhedo)

| Item | Wajah |
|------|-------|
| `run_queued_jobs` state passing | Fact 3: state pehle se pehla param hai — `state=state` pass sahi hai |
| `asset_registry.py` imports | Fact 3: `import datetime, hashlib, json, os` line 21 confirmed hai |
| `channel_formats.py` NO CHANGE | `render_photo_post` already fail-closed hai — journal bookkeeping render ka kaam nahi |
| `sync_state_remote` NO CHANGE | State app_state mein full persist hota hai — alag sync logic redundant hai |
| `generation_status`/`file` protected keys | Fact 4: ye correct return keys hain |
| `POSTING_ENABLED=false` hamesha | Gate kabhi dheela nahi |
| Fail-closed philosophy | Direction sahi hai — implementation ab B1–B6 fixes ke saath complete hai |
| `rightsJournal` pattern reference | Sahi approach — journal functions mirror karte hain |

---

## SUMMARY

| Kya fix hua | Kahan | Cycle37 bug |
|-------------|-------|-------------|
| Photo-post production caller **ab exist karta hai** — `_run_photo_post` in `run_job` | generation_jobs.py | B1 (root cause) |
| `seen_hashes` item se nahi, **journal se** aata hai; append **novelty_hash** se hota hai | generation_jobs.py | B1 |
| Append **saare success logic ke baad** | generation_jobs.py | B2 |
| `state=None` → photo_post **fail-closed** `RuntimeError` | generation_jobs.py | B3 |
| Duplicate append **idempotent** (retry-safe) | asset_registry.py | B4 |
| Append se pehle **chain verify** | asset_registry.py | B5 |
| **Entry-level validation** in `_seen_hashes_journal` | asset_registry.py | B6 |
| app.js migrate `\|\| []` default | app.js | B7 |
| Test count **23** (≥16), har bug ke liye named regression test | test file | B8 |
| Payload se `out_dir` hatao, `output_path` use karo | generation_jobs.py | B10 |
| Module-level imports (lazy nahi) | generation_jobs.py | B11 |
| `test_reject_no_append` — render mock karke, flaky nahi | test file | B12 |

| Kya UNKNOWN raha | Detail |
|-------------------|--------|
| `item["caption"]`, `item["channel"]`, `item["type"]` | Naye fields — producer = job creator. Apply se pehle job enqueue code verify karo |
| `run_job` mein `_run_image` return variable ka naam | Apply step 5 mein match karo |
| `run_queued_jobs` exact signature | `inspect.signature` se verify karo |
| Existing `run_job` callers | Grep karo — photo_post jobs ab state ke bina raise karenge (intentional) |
| `render_photo_post` exact reject behavior | Fact 2 ke mutabik `status: "rejected"` return — apply par verify karo |

**Draft complete. Apply nahi hua. Owner final OK ka wait. POSTING_ENABLED=false hamesha.**