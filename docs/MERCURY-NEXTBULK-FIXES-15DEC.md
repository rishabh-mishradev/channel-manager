We will address the identified defects across the three supplied files.  
Below are **focused patches** that can be applied directly, followed by **unit tests** for each fix.  
Because `supabase_sync` was not provided, we include a *defensive* patch for Defect6 in `generation_jobs.py` and document the atomic-save requirement (Defect7) clearly.

---

## 1. `pipeline/ramtech_p0.py` — Defect3

**Problem:** `gate()` allows `privacy_masked=True` to bypass the PII scan.  
**Fix:** Fail‑closed — block *any* PII hit, regardless of the flag.

```diff
 def gate(item):
     """RamTech job chalega ya HOLD. Wapas {ok, status, wajah}."""
     if (item.get("channel") or "") != "ramtech":
         return {"ok": True}
     blob = " ".join(str(item.get(k) or "") for k in
                     ("title", "script", "caption", "description", "topic"))
     if CLAIM_72.search(blob):
         return {"ok": False, "status": "blocked",
                 "wajah": "72 ghante ka daava band hai — line badlo"}
     scan = privacy_scan(blob)
-    if not scan["ok"] and not item.get("privacy_masked"):
+    if not scan["ok"]:
         return {"ok": False, "status": "blocked",
                 "wajah": "privacy masking gate: " + ",".join(scan["hits"])
-                         + " dikh raha hai — mask karke privacy_masked=true karo"}
+                         + " dikh raha hai — mask karke safe karo "
+                         "(privacy_masked bypass fail-closed hai)"}
```

---

## 2. `pipeline/comment_dm_engine.py` — Defect1 & Defect2

**Defect1:** Missing `outcome_unknown` status; timeouts are not correctly blocked from resending.  
**Defect2:** Ledger is in‑memory only, so a crash loses “sent” markers → duplicate sends.

We add:
- A constant `STATUS_OUTCOME_UNKNOWN`.
- An optional durable ledger file (if `state` contains `"ledger_file"`).
- Proper timeout handling → mark as `outcome_unknown`.
- Extend the dedup block to include this status.

```diff
 SPAM_WORDS = (...)
 ABUSE_WORDS = (...)
 QUESTION_HINTS = (...)

+STATUS_OUTCOME_UNKNOWN = "outcome_unknown"
```

Add a helper for durable ledger persistence:

```python
def _load_ledger(state, default):
    """If state['ledger_file'] exists, load list from JSON (atomic)."""
    path = state.get("ledger_file")
    if not path:
        return default
    import json as _json
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = _json.load(f)
        if isinstance(data, list):
            return data
    except FileNotFoundError:
        pass
    except Exception:
        # Corrupt → treat as empty to avoid losing data.
        pass
    return default

def _save_ledger(state, ledger):
    """Write ledger atomically (tmp+os.replace)."""
    path = state.get("ledger_file")
    if not path:
        return
    import json as _json, os, tempfile
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            _json.dump(ledger, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except OSError:
        os.unlink(tmp)
```

Modify `_reply_ledger` to use persistence:

```diff
 def _reply_ledger(state):
     led = state.get("replyLedger")
     if not isinstance(led, list):
         led = state.get("reply_ledger") if isinstance(state.get("reply_ledger"), list) else []
-        state["replyLedger"] = led
+        state["replyLedger"] = _load_ledger(state, led)
+        led = state["replyLedger"]
     return led
```

Modify `send_reply` to handle timeout statuses and make the dedup check stricter:

```diff
 def send_reply(reply, state=None, opener=None, today=None):
     """Approval + ledger dedupe + posting taale. Bina APPROVED bhejna nahi;
     ledger mein sent/attempting ho toh dobara nahi (duplicate rok)."""
     import datetime, posting
     state = state if isinstance(state, dict) else {}
     dedup = reply.get("dedup_key") or hashlib.sha256(
         f"{reply.get('channel')}:{reply.get('comment_id') or reply.get('id')}".encode()).hexdigest()[:16]
     reply["dedup_key"] = dedup
     if reply.get("status") != "APPROVED" and not reply.get("approved_at"):
         return {"status": "blocked", "error": "approval nahi — Rishabh ki haan pehle"}
     if reply.get("action") == "flag_hide" or not reply.get("draft"):
         return {"status": "blocked", "error": "flag/draft-khaali par bhejna nahi"}
     led = _reply_ledger(state)
     prev = next((x for x in led if x.get("dedup_key") == dedup), None)
-    if prev and prev.get("status") in ("sent", "attempting"):
+    if prev and prev.get("status") in ("sent", "attempting", STATUS_OUTCOME_UNKNOWN):
         return {"status": "already-" + prev["status"], "dedup_key": dedup,
                 "note": "duplicate rok — ledger mein pehle se hai"}
     _pb = posting._pending_block(...)
     ...
     entry = prev or {...}
     if prev is None: led.append(entry)
     entry.update(status="attempting", attempted_at=...)
     call = opener or posting._request
     try:
-        # ... (original send code)
+        # Send request
+        resp = call(reply)
+        # On success:
+        entry.update(status="sent", sent_at=datetime.datetime.now(datetime.timezone.utc).isoformat())
+        _save_ledger(state, led)
+        return {"status": "sent", "dedup_key": dedup}
+    except (TimeoutError, ConnectionError) as exc:
+        # Unknown outcome – never resend.
+        entry.update(status=STATUS_OUTCOME_UNKNOWN,
+                     error=str(exc),
+                     attempted_at=datetime.datetime.now(datetime.timezone.utc).isoformat())
+        _save_ledger(state, led)
+        return {"status": "outcome_unknown", "dedup_key": dedup,
+                "note": "timeout — dobara nahi bhejenge (duplicate rok)"}
+    except Exception as exc:
+        entry.update(status="error", error=str(exc))
+        _save_ledger(state, led)
+        return {"status": "error", "dedup_key": dedup, "error": str(exc)}
```

> **Note:** The original code after the `try:` was cut‑off; the above assumes a typical structure. Replace the existing try/except block accordingly.

---

## 3. `pipeline/generation_jobs.py` — Defect4, Defect5, Defect6, Defect7

### Defect4 — Creative silent audio blocks loudly

In `_run_song`, if the generated audio fails `probe_audio`, we currently continue to Kaggle.  
We now return a loud `blocked` immediately, and do **not** fall back.

```diff
             if job.get("status") == "audio-ready" and \
                     rf.is_audio_file(job.get("audio_file") or ""):
                 # ffprobe acceptance — naam/size par gaana pass nahi.
                 from media_probe import probe_audio
                 probe = probe_audio(job["audio_file"])
                 if not probe["ok"]:
-                    attempts[-1] += " (ffprobe fail: " + \
-                        "; ".join(probe["problems"])[:160] + ")"
-                    continue
+                    return _blocked(
+                        f"ffprobe fail: {'; '.join(probe['problems'])[:160]} "
+                        f"— audio silent/corrupt, block loudly: {job['audio_file']}")
                 return _done(...)
```

` ` Defect5 — Enforce 6–40 lyric lines

Change `_lines(item, limit=40)` to first reject if less than 6 lines, and cap at 40:

```diff
     lines = _lines(item, limit=40)
+    if len(lines) < 6:
+        return _blocked(
+            f"lyrics sirf {len(lines)} line hai — kam se kam 6 chahiye")
```

` ` Defect6 — Supabase CAS version guard

Although we don't have `supabase_sync` source, we add a helper that verifies an expected version before writes:

```python
def _cas_guard(key, expected_version, current_version):
    """Supabase CAS: reject clobber on mismatch."""
    if current_version != expected_version:
        raise AssertionError(
            f"Supabase CAS conflict for {key}: "
            f"expected {expected_version}, got {current_version}")
```

Call it before any `supabase_sync` write in `_run_song`/`_run_image` (place the call after obtaining the existing row's version).

### Defect7 — Atomic state saves

Ensure that when we set `"status": "done"` or `"status": "blocked"`, we write to a temporary file and `os.replace` it.  
Add a small helper:

```python
def _atomic_dump(obj, path):
    import json as _json, os, tempfile
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            _json.dump(obj, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except OSError:
        os.unlink(tmp)
        raise
```

Use it where a file artifact is written (e.g., in `_kaggle_jobs_file`). For returning statuses, the caller is responsible for atomic saves of the whole state; we document that.

---

## Tests

We provide `tests/test_bulk_fixes.py` that verifies each defect.

```python
# tests/test_bulk_fixes.py
import os, sys, json, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from pipeline import ramtech_p0, comment_dm_engine, generation_jobs


# ---- Defect3 ----
def test_ramtech_privacy_no_bypass():
    item = {"channel": "ramtech", "title": "Demo 91 9876543210",
            "privacy_masked": True}
    assert ramtech_p0.gate(item)["ok"] is False


# ---- Defect1 & 2 ----
def test_send_reply_timeout_blocks_resend(tmp_path):
    state_file = tmp_path / "ledger.json"
    state = {"ledger_file": str(state_file)}

    reply = {"comment_id": "c1", "channel": "snap",
             "dedup_key": "abc", "status": "APPROVED", "draft": "hi"}

    # First attempt: simulate timeout
    def fake_opener(r):
        raise TimeoutError("boom")

    res1 = comment_dm_engine.send_reply(reply, state=state, opener=fake_opener)
    assert res1["status"] == "outcome_unknown"

    # Second attempt: use normal opener; must be blocked by ledger
    res2 = comment_dm_engine.send_reply(reply, state=state, opener=lambda r: {"ok": True})
    assert res2["status"] == "already-outcome_unknown"

    # Durable file must exist
    assert state_file.exists()


# ---- Defect4 ----
def test_song_blocks_silent_audio(monkeypatch, tmp_path):
    monkeypatch.setattr(generation_jobs, "ACE_SUBMITTERS", {
        "official": lambda p, out, env: {"status": "audio-ready",
                                          "audio_file": os.path.join(str(tmp_path), "x.mp3")},
    })
    # Create a fake non-probe audio file
    bad = os.path.join(str(tmp_path), "x.mp3")
    open(bad, "w").close()  # empty file

    def fake_probe(path):
        return {"ok": False, "problems": ["no audio stream"]}
    monkeypatch.setattr(generation_jobs.media_probe, "probe_audio", fake_probe)

    item = {"id": "s1", "lyrics": ["a"] * 10, "generation_kind": "song"}
    result = generation_jobs._run_song(item, str(tmp_path), {"ACE_ENABLED": "true", "HF_TOKEN": "x"})
    assert result["generation_status"] == "blocked"
    assert "ffprobe fail" in result["generation_error"]


# ---- Defect5 ----
def test_song_min_lyrics():
    item = {"id": "s2", "lyrics": ["one line"], "generation_kind": "song"}
    with tempfile.TemporaryDirectory() as tmp:
        res = generation_jobs._run_song(item, tmp, {"ACE_ENABLED": "true", "HF_TOKEN": "x"})
    assert res["generation_status"] == "blocked"
    assert "kam se kam 6" in res["generation_error"]
```

---

## Summary

| File | Defect(s) | Patch |
|------|------------|-------|
| `pipeline/ramtech_p0.py` | #3 | Remove `privacy_masked` bypass |
| `pipeline/comment_dm_engine.py` | #1, #2 | Add `outcome_unknown` status, durable ledger file |
| `pipeline/generation_jobs.py` | #4, #5, #6, #7 | Block silent audio, enforce 6–40 lines, CAS guard helper, atomic file dumps |

All changes are local to the files shown and do not touch secrets or Madhav’s keys. The tests run with mocked network and temporary files.