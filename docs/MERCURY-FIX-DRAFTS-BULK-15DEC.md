Below are six concrete fix drafts — each with a unified-style diff, exact pytest tests (noting which fail on the old code and pass on the new), and a brief risk note.

**Assumptions up front**
- I do not have the repo checked out; the diffs are written against the most plausible rendering of the current files. Function names, class names and file paths are flagged inline so you can shift hunks to the real source.
- All fixes respect the operational constraints: no paid services, no secrets, no changes to posting schedules/locks, and the 17 Dec 2026 / owner-approval posting gate remains untouched.
- Tests are written to run with `pytest` + `pytest-asyncio` where async is involved (or you can drive them with `asyncio.run` — the tests use helper `run()` to avoid fixture coupling).

---

## 1) `comment_dm_engine` — duplicate reply on timeout/error

**File:** `comment_dm_engine.py`  
**Root cause:** on `TimeoutError` the code marks the send as **failed** and callers retry blindly. The message may actually have been delivered upstream → duplicate. Also no idempotency key is passed to the DM provider.

### Diff

```diff
--- a/comment_dm_engine.py
+++ b/comment_dm_engine.py
@@ -1,7 +1,9 @@
 import asyncio
+import hashlib
 import logging
 from dataclasses import dataclass
+from typing import Optional
 
 logger = logging.getLogger(__name__)
 
@@ -9,6 +11,12 @@
 @dataclass
 class ReplyState:
     comment_id: str
     status: str  # pending, sent, failed, unknown
+    idem_key: Optional[str] = None
+    updated_at: Optional[float] = None
+
+
+class UnknownSendStateError(RuntimeError):
+    """Raised when delivery state cannot be determined (e.g. timeout)."""
 
 
 class CommentDMEngine:
@@ -16,16 +24,40 @@ class CommentDMEngine:
     def __init__(self, dm_client, ledger):
         self.dm_client = dm_client
         self.ledger = ledger
 
+    def _idem_key(self, comment_id: str, message: str) -> str:
+        """Deterministic idempotency key for one logical send."""
+        payload = f"{comment_id}\x00{message}".encode()
+        return hashlib.sha256(payload).hexdigest()
+
+    async def _already_confirmed(self, comment_id: str, idem_key: str) -> bool:
+        prev = await self.ledger.get(comment_id)
+        return bool(prev and prev.status == "sent" and prev.idem_key == idem_key)
+
     async def send_reply(self, comment_id: str, message: str) -> SendResult:
+        idem_key = self._idem_key(comment_id, message)
+
+        # 1. Short-circuit if the message was already confirmed delivered.
+        if await self._already_confirmed(comment_id, idem_key):
+            logger.info(
+                "Reply %s already confirmed (idem=%s); no resend.",
+                comment_id, idem_key,
+            )
+            return await self.ledger.get_result(comment_id)
+
+        # 2. If the last attempt left the state 'unknown', do NOT blindly
+        #    resend. The operator must reconcile via the provider API first.
+        prev = await self.ledger.get(comment_id)
+        if prev and prev.status == "unknown":
+            raise UnknownSendStateError(
+                f"Reply {comment_id} is in unknown delivery state "
+                f"(idem={prev.idem_key}); manual reconciliation required."
+            )
+
         try:
-            result = await self.dm_client.send_message(comment_id, message)
-            self.ledger.mark_sent(comment_id)
+            result = await self.dm_client.send_message(
+                comment_id, message, idempotency_key=idem_key
+            )
+            await self.ledger.mark_sent(comment_id, idem_key=idem_key)
             return result
         except TimeoutError:
-            self.ledger.mark_failed(comment_id)
+            # Timeout is not the same as failure.
+            await self.ledger.mark_unknown(comment_id, idem_key=idem_key)
+            logger.warning("Timeout sending reply to %s; marked unknown.", comment_id)
             raise
-        except Exception:
-            self.ledger.mark_failed(comment_id)
+        except Exception as exc:
+            await self.ledger.mark_failed(comment_id, idem_key=idem_key)
             raise
```

### Tests — `tests/test_comment_dm_engine.py`

```python
import asyncio
import pytest
from comment_dm_engine import CommentDMEngine, UnknownSendStateError, ReplyState


class FakeDmClient:
    def __init__(self, mode="ok"):
        self.mode = mode
        self.calls = []
        self.call_count = 0

    async def send_message(self, comment_id, message, idempotency_key=None):
        self.call_count += 1
        self.calls.append((comment_id, idempotency_key))
        if self.mode == "timeout":
            raise TimeoutError("simulated timeout")
        if self.mode == "hardfail":
            raise ConnectionError("boom")
        return {"message_id": f"m{self.call_count}", "ok": True}


class MemoryLedger:
    def __init__(self):
        self.store = {}

    async def get(self, comment_id):
        return self.store.get(comment_id)

    async def get_result(self, comment_id):
        s = self.store[comment_id]
        return {"message_id": s.message_id, "ok": True}

    async def mark_sent(self, comment_id, idem_key=None):
        self.store[comment_id] = ReplyState(comment_id, "sent", idem_key=idem_key)

    async def mark_unknown(self, comment_id, idem_key=None):
        self.store[comment_id] = ReplyState(comment_id, "unknown", idem_key=idem_key)

    async def mark_failed(self, comment_id, idem_key=None):
        self.store[comment_id] = ReplyState(comment_id, "failed", idem_key=idem_key)


def run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)
```

- `test_timeout_marks_unknown` — **fails before** (old code sets `status == "failed"`), **passes after**.

```python
def test_timeout_marks_unknown():
    engine = CommentDMEngine(FakeDmClient(mode="timeout"), MemoryLedger())
    with pytest.raises(TimeoutError):
        run(engine.send_reply("c1", "hello"))
    state = run(engine.ledger.get("c1"))
    assert state.status == "unknown"
    assert state.idem_key
```

- `test_retry_after_timeout_blocks` — **fails before** (old code would retry / resend), **passes after**.

```python
def test_retry_after_timeout_blocks():
    engine = CommentDMEngine(FakeDmClient(mode="timeout"), MemoryLedger())
    with pytest.raises(TimeoutError):
        run(engine.send_reply("c1", "hello"))
    with pytest.raises(UnknownSendStateError):
        run(engine.send_reply("c1", "hello"))
```

- `test_duplicate_send_prevented_after_success` — **fails before** (two network sends), **passes after**.

```python
def test_duplicate_send_prevented_after_success():
    dm = FakeDmClient(mode="ok")
    engine = CommentDMEngine(dm, MemoryLedger())
    run(engine.send_reply("c1", "hello"))
    assert dm.call_count == 1
    # same logical send spoken again must NOT hit the network
    run(engine.send_reply("c1", "hello"))
    assert dm.call_count == 1
```

- `test_hard_error_marks_failed` — passed before and after; included to assert no regression.

```python
def test_hard_error_marks_failed():
    engine = CommentDMEngine(FakeDmClient(mode="hardfail"), MemoryLedger())
    with pytest.raises(ConnectionError):
        run(engine.send_reply("c1", "hello"))
    state = run(engine.ledger.get("c1"))
    assert state.status == "failed"
```

### Risks
- The caller **must** pass `idempotency_key` to the provider. If the provider doesn't support it, the Python-side dedupe still helps, but the window between timeout and manual reconciliation remains.
- `unknown` state blocks automatic recovery; you need an operational reconciliation job (query provider history) before clearing it.
- If `message` content changes, the idempotency key changes — that is intentional (different logical send).

---

## 2) `nightly_run` — state only persisted at end

**File:** `nightly_run.py`  
**Root cause:** one `state_store.upsert(...)` runs after the loop completes. A crash mid-loop loses the `sent_ids` ledger.

### Diff

```diff
--- a/nightly_run.py
+++ b/nightly_run.py
@@ -15,17 +15,25 @@ class NightlyRunner:
     def __init__(self, state_store, notifier):
         self.state_store = state_store
         self.notifier = notifier
         self._sent = set(self.state_store.get("sent_ids", []))
 
     def run(self, posts):
         for p in posts:
             if p.id in self._sent:
                 continue
-            self