## Corrected patch draft

### Fix 1 — `pipeline/comment_dm_engine.py`

Add imports for timeout classification at top:

```diff
 import hashlib, os, re, urllib.parse, urllib.request, json
+import socket
+import urllib.error
```

Add helper + rewrite `send_reply`, and thread `persist` through `process_approved_replies`:

```diff
-def send_reply(reply, state=None, opener=None, today=None):
-    """Approval + ledger dedupe + posting taale. Bina APPROVED bhejna nahi;
-    ledger mein sent/attempting ho toh dobara nahi (duplicate rok)."""
+def _is_outcome_unknown(e):
+    """Timeout / URLError / HTTP 5xx → nateeja anjaan (retry-band).
+    Definite 4xx/API error = failed (retryable)."""
+    if isinstance(e, (TimeoutError, socket.timeout)):
+        return True
+    if isinstance(e, urllib.error.HTTPError):
+        return e.code >= 500
+    if isinstance(e, urllib.error.URLError):
+        reason = getattr(e, "reason", None)
+        if isinstance(reason, (TimeoutError, socket.timeout)):
+            return True
+    if hasattr(e, "code") and isinstance(getattr(e, "code"), int):
+        return e.code >= 500
+    return False
+
+
+def send_reply(reply, state=None, opener=None, today=None, persist=None):
+    """Approval + ledger dedupe + posting taale. Bina APPROVED bhejna nahi;
+    ledger mein sent/attempting/outcome_unknown ho toh dobara nahi.
+    persist(state) har state change ke turant baad bulaya jata hai
+    (Supabase upsert). Persist-attempting fail ho toh network call nahi."""
     import datetime, posting
     state = state if isinstance(state, dict) else {}
     dedup = reply.get("dedup_key") or hashlib.sha256(
         f"{reply.get('channel')}:{reply.get('comment_id') or reply.get('id')}".encode()).hexdigest()[:16]
@@
     if reply.get("action") == "flag_hide" or not reply.get("draft"):
         return {"status": "blocked", "error": "flag/draft-khaali par bhejna nahi"}
     led = _reply_ledger(state)
     prev = next((x for x in led if x.get("dedup_key") == dedup), None)
-    if prev and prev.get("status") in ("sent", "attempting"):
+    if prev and prev.get("status") in ("sent", "attempting", "outcome_unknown"):
         return {"status": "already-" + prev["status"], "dedup_key": dedup,
                 "note": "duplicate rok — ledger mein pehle se hai"}
     _pb = posting._pending_block(
         reply.get("channel"),
         "youtube" if reply.get("platform") == "youtube" else "instagram")
@@
     entry = prev or {"dedup_key": dedup, "comment_id": reply.get("comment_id") or reply.get("id"),
                      "channel": reply.get("channel"), "platform": reply.get("platform", "instagram")}
     if prev is None: led.append(entry)
     entry.update(status="attempting",
                  attempted_at=datetime.datetime.now(datetime.timezone.utc).isoformat())
+    # 1) Persist attempting PEHLE network se pehle — fail ho toh bhejna band
+    if persist is not None:
+        try:
+            persist(state)
+        except Exception as pe:
+            entry.update(status="failed", error=f"persist-attempting fail: {pe}"[:300])
+            reply["reply_error"] = entry["error"]
+            return {"status": "failed", "error": entry["error"],
+                    "dedup_key": dedup}
     call = opener or posting._request
     try:
         if reply.get("platform") == "youtube":
             tok = posting.yt_access_token(reply["channel"], opener=opener)
             if "error" in tok: raise RuntimeError(tok["error"])
-            d = call("https://www.googleapis.com/youtube/v3/comments?part=snippet",
-                     data=None, headers={"Authorization": f"Bearer {tok['access_token']}",
-                                         "Content-Type": "application/json"},
-                     method="POST") if False else None
             # _request form-encoded hai; YT JSON ke liye seedha urllib
             import urllib.request as _u
             req = _u.Request("https://www.googleapis.com/youtube/v3/comments?part=snippet",
                 data=json.dumps({"snippet": {"parentId": entry["comment_id"],
                     "textOriginal": reply["draft"]}}).encode(),
                 headers={"Authorization": f"Bearer {tok['access_token']}",
                          "Content-Type": "application/json"}, method="POST")
             with _u.urlopen(req, timeout=60) as r: d = json.loads(r.read() or b"{}")
             rid = d.get("id", "")
@@
             if isinstance(d, dict) and d.get("error"): raise RuntimeError(str(d["error"])[:300])
             rid = (d or {}).get("id", "")
     except Exception as e:
-        entry.update(status="failed", error=str(e)[:300])
+        status = "outcome_unknown" if _is_outcome_unknown(e) else "failed"
+        entry.update(status=status, error=str(e)[:300])
         reply["reply_error"] = str(e)[:300]
-        return {"status": "failed", "error": str(e)[:300], "dedup_key": dedup}
+        if persist is not None:
+            try:
+                persist(state)
+            except Exception as pe:
+                entry.setdefault("persist_error", str(pe)[:200])
+        return {"status": status, "error": str(e)[:300], "dedup_key": dedup}
     now = datetime.datetime.now(datetime.timezone.utc).isoformat()
     entry.update(status="sent", sent_at=now, reply_id=str(rid))
     reply.update(status="SENT", sent_at=now, reply_id=str(rid))
+    if persist is not None:
+        try:
+            persist(state)
+        except Exception as pe:
+            entry["persist_error"] = str(pe)[:200]
     return {"status": "sent", "sent_at": now, "reply_id": str(rid), "dedup_key": dedup}
 
-def process_approved_replies(state, opener=None, today=None):
+def process_approved_replies(state, opener=None, today=None, persist=None):
     out = []
     for r in state.get("replies") or []:
         if isinstance(r, dict) and (r.get("status") == "APPROVED" or r.get("approved_at")) \
                 and r.get("status") != "SENT":
-            out.append({"id": r.get("id"), **send_reply(r, state=state, opener=opener, today=today)})
+            out.append({"id": r.get("id"), **send_reply(
+                r, state=state, opener=opener, today=today, persist=persist)})
     return out
```

---

### Fix 2 — `pipeline/nightly_run.py`

Wire the real Supabase upsert through `process_approved_replies`:

```diff
     try:
         from comment_dm_engine import process_approved_replies
-        summary["reply_sends"] = process_approved_replies(state)
+        summary["reply_sends"] = process_approved_replies(state, persist=client.upsert)
     except Exception as e:
         summary["reply_sends"] = [{"status": "failed", "error": str(e)[:300]}]
```

---

## Edge cases covered

- **Timeout / URLError / HTTP 5xx** → awaiting status `outcome_unknown`; the dedup gate now blocks retry (`already-outcome_unknown`), preventing duplicate comment replies.
- **Definite 4xx / API error** → status `failed`, retryable (ledger allows a later retry).
- **Persist-before-fails** → network call is never made; ledger entry becomes `failed` with an explanatory error.
- **Persist-after-sent fails** → outcome stays `sent` (correct — send succeeded) and `persist_error` is recorded; final `client.upsert()` in `run()` retries anyway.
- **`process_approved_replies`** now accepts and forwards the `persist` callback; nightly passes the real `client.upsert` bound method.

---

## unittest tests

```python
import os
import socket
import unittest
from unittest.mock import patch

import comment_dm_engine as dm


def _make_reply(**overrides):
    r = {
        "id": "r1", "comment_id": "c1", "channel": "ramtech",
        "platform": "instagram", "action": "public_reply",
        "draft": "Hello!", "status": "APPROVED",
        "approved_at": "2025-01-01T00:00:00Z",
        "dedup_key": "dup1",
    }
    r.update(overrides)
    return r


class SendReplyOutcomeTests(unittest.TestCase):
    def setUp(self):
        os.environ["IG_TOKEN_RAMTECH"] = "fake-token"

    def _call(self, reply, state, opener, persist=None):
        with patch.object(dm.posting, "_pending_block", return_value=None), \
             patch.object(dm.posting, "posting_gate", return_value=(True, None)):
            return dm.send_reply(reply, state=state, opener=opener, persist=persist)

    def test_timeout_maps_outcome_unknown_and_blocks_retry(self):
        reply = _make_reply()
        state = {"replies": [reply], "replyLedger": []}

        def boom(*a, **kw):
            raise socket.timeout("timeout")

        res = self._call(reply, state, boom)
        self.assertEqual(res["status"], "outcome_unknown")
        self.assertEqual(state["replyLedger"][0]["status"], "outcome_unknown")

        res2 = self._call(reply, state, boom)
        self.assertTrue(res2["status"].startswith("already-"))

    def test_http_5xx_maps_outcome_unknown(self):
        class _HTTPErr(Exception):
            def __init__(self, code):
                self.code = code

        reply = _make_reply()
        state = {"replies": [reply], "replyLedger": []}
        opener = lambda *a, **kw: (_ for _ in ()).throw(_HTTPErr(503))
        res = self._call(reply, state, opener)
        self.assertEqual(res["status"], "outcome_unknown")
        self.assertEqual(state["replyLedger"][0]["status"], "outcome_unknown")

    def test_http_4xx_maps_failed_retryable(self):
        class _HTTPErr(Exception):
            def __init__(self, code):
                self.code = code

        reply = _make_reply()
        state = {"replies": [reply], "replyLedger": []}
        opener = lambda *a, **kw: (_ for _ in ()).throw(_HTTPErr(400))
        res = self._call(reply, state, opener)
        self.assertEqual(res["status"], "failed")
        self.assertEqual(state["replyLedger"][0]["status"], "failed")


class PersistWiringTests(unittest.TestCase):
    def setUp(self):
        os.environ["IG_TOKEN_RAMTECH"] = "fake-token"

    def test_persist_before_fail_no_send(self):
        reply = _make_reply()
        state = {"replies": [reply], "replyLedger": []}
        called = []

        def bad_persist(s):
            raise RuntimeError("db down")

        def opener(*a, **kw):
            called.append(True)
            return {"id": "x"}

        res = dm.send_reply(reply, state=state, opener=opener, persist=bad_persist)
        self.assertEqual(res["status"], "failed")
        self.assertIn("persist-attempting fail", res["error"])
        self.assertEqual(called, [])  # network never touched

    def test_sent_persists_attempting_then_sent(self):
        reply = _make_reply()
        state = {"replies": [reply], "replyLedger": []}
        seen = []

        def persist(s):
            seen.append(s["replyLedger"][0]["status"])

        def opener(url, data=None, **kw):
            return {"id": "ig123"}

        res = dm.send_reply(reply, state=state, opener=opener, persist=persist)
        self.assertEqual(res["status"], "sent")
        self.assertEqual(seen, ["attempting", "sent"])
        self.assertEqual(state["replyLedger"][0]["status"], "sent")
        self.assertEqual(res["reply_id"], "ig123")


class ProcessApprovedPersistTests(unittest.TestCase):
    def setUp(self):
        os.environ["IG_TOKEN_RAMTECH"] = "fake-token"

    def test_persist_passed_through(self):
        reply = _make_reply()
        state = {"replies": [reply], "replyLedger": []}
        persists = []

        def persist(s):
            persists.append(s)

        def opener(url, data=None, **kw):
            return {"id": "z9"}

        with patch.object(dm.posting, "_pending_block", return_value=None), \
             patch.object(dm.posting, "posting_gate", return_value=(True, None)):
            out = dm.process_approved_replies(state, opener=opener, persist=persist)
        self.assertEqual(out[0]["status"], "sent")
        self.assertGreaterEqual(len(persists), 2)


if __name__ == "__main__":
    unittest.main()
```