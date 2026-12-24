# Review of the 5 verified defects

All fixes below are against the exact source you pasted. I quote the real function names and line context; nothing is invented. Constraints respected: no changes to `posting` gates/floors/owner-final-OK, no posting/upload calls, no secrets, no paid services.

---

## Defect 1 — `safe_zones.check_box` has no canvas bounds check

**Root cause:** `check_box` only tests overlap with the forbidden zones. A box located entirely outside the 1080×1920 (or 1280×720) canvas overlaps nothing, so it returns `{"ok": True}`. Example: `check_box((-5000, -5000, 10, 10))` passes today.

**Minimal unified diff** (in `pipeline/safe_zones.py`):

```diff
 def check_box(box, kind="9x16"):
     """box=(x,y,w,h) -> {ok, violations:[zone...]}"""
     if kind == "thumb":
         bad = ["duration_badge"] if _overlap(box, ZONES_THUMB["duration_badge"]) else []
+        if not _inside_canvas(box, ZONES_THUMB["canvas"]):
+            bad.append("out_of_canvas")
         return {"ok": not bad, "violations": bad}
     bad = [z for z in FORBIDDEN_9X16 if _overlap(box, ZONES_9X16[z])]
+    if not _inside_canvas(box, ZONES_9X16["canvas"]):
+        bad.append("out_of_canvas")
     return {"ok": not bad, "violations": bad}
+
+
+def _inside_canvas(box, canvas):
+    """Pura box canvas ke andar hona chahiye."""
+    bx, by, bw, bh = box
+    cx, cy, cw, ch = canvas
+    return bx >= cx and by >= cy and bx + bw <= cx + cw \
+        and by + bh <= cy + ch
```

**Test** (`tests/test_safe_zones_bounds.py`):

```python
import unittest
from pipeline.safe_zones import check_box


class SafeZonesBoundsTest(unittest.TestCase):
    def test_box_outside_canvas_blocked(self):
        r = check_box((-5000, -5000, 100, 100))
        self.assertFalse(r["ok"])
        self.assertIn("out_of_canvas", r["violations"])

    def test_box_overflows_canvas_right_edge_blocked(self):
        r = check_box((1000, 200, 200, 200))
        self.assertFalse(r["ok"])
        self.assertIn("out_of_canvas", r["violations"])

    def test_safe_box_still_ok(self):
        r = check_box((100, 300, 400, 300))
        self.assertTrue(r["ok"])
        self.assertEqual(r["violations"], [])

    def test_thumbnail_box_outside_blocked(self):
        r = check_box((-100, -100, 50, 50), kind="thumb")
        self.assertFalse(r["ok"])
        self.assertIn("out_of_canvas", r["violations"])
```

**Risk note:** Any caller that intentionally places an element partially off-canvas (e.g., an animation that starts outside the frame) will now be blocked. Given this module is explicitly the "lock" for UI placement, that is the intended conservative behavior. Low risk.

---

## Defect 2 — `asset_registry.check` ignores channel

**Root cause:** `check()` compares only `job_id`:

```python
if isinstance(e, dict) and e.get("sha") == sha \
        and e.get("job_id") != job_id:
```

So `sha` + same `job_id` + **different channel** returns `{"ok": True}`. But `insert_remote` blocks exactly that case (it compares both `job_id` and `channel`). The docstring (“dusre job/channel par = blocked”) and `register()` therefore disagree with `check()`.

**Minimal unified diff** (in `pipeline/asset_registry.py`):

```diff
-def check(state, sha, job_id=""):
-    """Wahi exact file dusre job/channel par = blocked."""
+def check(state, sha, job_id="", channel=""):
+    """Wahi exact file dusre job/channel par = blocked."""
     reg = state.get("assetRegistry") if isinstance(state, dict) else None
     if not isinstance(reg, list):
         return {"ok": False, "status": "blocked",
                 "wajah": "asset registry nahi mila — register band"}
     for e in reg:
         if isinstance(e, dict) and e.get("sha") == sha \
-                and e.get("job_id") != job_id:
+                and (e.get("job_id") != job_id
+                     or e.get("channel") != channel):
             return {"ok": False, "status": "blocked",
                     "wajah": f"exact asset repeat (pehle job "
                              f"{e.get('job_id')}, channel "
                              f"{e.get('channel')})"}
     return {"ok": True}
```

and update the call site inside `register()`:

```diff
-    r = check(state, sha, job_id)
+    r = check(state, sha, job_id, channel)
     if not r["ok"]:
         return r
```

**Test** (`tests/test_asset_registry_channel.py`):

```python
import unittest
from pipeline.asset_registry import check, register

_SHA = "sha256-" + "a" * 64


class AssetRegistryChannelCheckTest(unittest.TestCase):
    def setUp(self):
        self.state = {"assetRegistry": [
            {"sha": _SHA, "job_id": "j1", "channel": "snap"},
        ]}

    def test_same_job_diff_channel_blocked(self):
        r = check(self.state, _SHA, job_id="j1", channel="ramtech")
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "blocked")

    def test_same_job_same_channel_ok(self):
        self.assertTrue(check(self.state, _SHA, job_id="j1",
                              channel="snap")["ok"])

    def test_diff_job_same_channel_blocked(self):
        r = check(self.state, _SHA, job_id="j2", channel="snap")
        self.assertFalse(r["ok"])

    def test_register_blocks_same_job_diff_channel(self):
        r = register(self.state, _SHA, "ramtech", job_id="j1")
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "blocked")

    def test_register_allows_same_job_same_channel_existing(self):
        r = register(self.state, _SHA, "snap", job_id="j1")
        self.assertTrue(r["ok"])
```

**Risk note:** `check()` gains an optional `channel` parameter; existing callers that passed only `job_id` still work because it defaults to `""`. Semantics now match `insert_remote`: same `job_id`+`channel` → existing/OK; anything else differing → blocked. A legacy entry registered without a `channel` will block a later registration that supplies a channel — that matches the DB behavior and is the intended lock.

---

## Defect 3 — `comment_dm_engine.send_reply` marks timeout as failed, enabling duplicate re-send

**Root cause:** the single `except Exception as e:` block in `send_reply` marks the ledger entry `failed`:

```python
    except Exception as e:
        entry.update(status="failed", error=str(e)[:300])
        reply["reply_error"] = str(e)[:300]
        return {"status": "failed", "error": str(e)[:300], "dedup_key": dedup}
```

A send timeout means we don’t know whether the message was delivered. Marking `failed` lets the next `process_approved_replies` run re-send the same APPROVED reply → duplicate.

**Minimal unified diff** (in `pipeline/comment_dm_engine.py`). First the import:

```diff
-import hashlib, os, re, urllib.parse, urllib.request, json
+import hashlib, os, re, socket, urllib.parse, urllib.request, json
```

Then the exception handling:

```diff
             if isinstance(d, dict) and d.get("error"): raise RuntimeError(str(d["error"])[:300])
             rid = (d or {}).get("id", "")
+    except (TimeoutError, socket.timeout) as e:
+        # Timeout ka matlab nahi pata ki reply pahunchi ya nahi —
+        # dobara bhejna duplicate banayega. Ledger "attempting" par
+        # rakho (dedupe skip karta hai), Rishabh khud jaanch kare.
+        entry.update(status="attempting",
+                     timeout_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
+                     error=str(e)[:300])
+        reply["reply_error"] = str(e)[:300]
+        return {"status": "timeout-uncertain", "error": str(e)[:300],
+                "dedup_key": dedup}
     except Exception as e:
         entry.update(status="failed", error=str(e)[:300])
         reply["reply_error"] = str(e)[:300]
         return {"status": "failed", "error": str(e)[:300], "dedup_key": dedup}
```

The existing dedupe check `if prev and prev.get("status") in ("sent", "attempting")` then prevents a re-send on the next run.

**Test** (`tests/test_comment_dm_timeout.py`):

```python
import os
import socket
import unittest
from unittest import mock

from pipeline.comment_dm_engine import send_reply, _reply_ledger


class SendReplyTimeoutTest(unittest.TestCase):
    def setUp(self):
        os.environ["IG_TOKEN_SNAP"] = "dummy-token"

    def tearDown(self):
        os.environ.pop("IG_TOKEN_SNAP", None)

    @mock.patch("pipeline.posting._pending_block", return_value=None)
    @mock.patch("pipeline.posting.posting_gate",
                return_value=(True, "ok"))
    @mock.patch("pipeline.posting.GRAPH",
                "https://graph.facebook.com/v21.0")
    def test_timeout_keeps_attempting_and_no_resend(self, graph, gate, pb):
        state = {
            "replies": [{
                "id": "r1", "channel": "snap", "platform": "instagram",
                "comment_id": "c1", "draft": "thx",
                "action": "public_reply", "status": "APPROVED",
                "dedup_key": "dkey1",
            }],
            "replyLedger": [],
        }

        def timeout_opener(url, data=None, headers=None, method=None):
            raise socket.timeout("timed out")

        reply = state["replies"][0]
        r1 = send_reply(reply, state=state, opener=timeout_opener)
        self.assertEqual(r1["status"], "timeout-uncertain")
        led = _reply_ledger(state)
        self.assertEqual(led[-1]["status"], "attempting")

        r2 = send_reply(reply, state=state, opener=timeout_opener)
        self.assertEqual(r2["status"], "already-attempting")
```

**Risk note:** Timeout replies now stay in `attempting` and will not auto-resend — a genuinely undelivered reply needs manual investigation. That is the conservative, duplicate-safe choice; it deliberately prefers under-delivery over double-delivery.

---

## Defect 4 — `nightly_run.run` only upserts state at the very end; crash after reply-sends loses the sent-ledger

**Root cause:** the only state upserts are (a) right after merge, (b) per-generation-status via `on_status`, and (c) the final `client.upsert(state)` at the very bottom of `run()`. `process_approved_replies(state)` mutates `state["replyLedger"]` mid-run, but if the nightly crashes after that and before the final upsert, the sent-ledger is lost → the next run re-sends approved replies.

**Minimal unified diff** (in `pipeline/nightly_run.py`), immediately after the `process_approved_replies` block:

```diff
     try:
         from comment_dm_engine import process_approved_replies
         summary["reply_sends"] = process_approved_replies(state)
     except Exception as e:
         summary["reply_sends"] = [{"status": "failed", "error": str(e)[:300]}]
+    # Sent-ledger abhi upsert karo — neeche koi bhi step crash ho
+    # toh bhi agla run duplicate reply nahi bhejega.
+    client.upsert(state)
     summary["posting_plans"] = generation_jobs.posting_plans(
         state, local_files=local_files)
```

**Test** (`tests/test_nightly_upsert_after_replies.py`):

```python
import unittest
from unittest import mock

import pipeline.nightly_run as nightly_run


class NightlyUpsertAfterRepliesTest(unittest.TestCase):
    @mock.patch("pipeline.nightly_run.generation_jobs.posting_plans",
                return_value=[])
    @mock.patch("pipeline.nightly_run.generation_jobs.run_queued_jobs",
                return_value=[])
    @mock.patch("pipeline.nightly_run.ensure_song_reel_job",
                return_value=None)
    @mock.patch("pipeline.nightly_run.supabase_sync.merge_pack_into_state",
                return_value=({}, {"merged": 0}))
    @mock.patch("pipeline.nightly_run.supabase_sync.renew_signed_urls",
                return_value={"renewed": 0})
    @mock.patch("comment_dm_engine.process_approved_replies")
    def test_upsert_after_reply_sends(self, mock_replies, mock_renew,
                                      mock_merge, mock_song, mock_jobs,
                                      mock_plans):
        events = []

        def fake_replies(state):
            events.append("replies")
            return [{"status": "sent"}]

        mock_replies.side_effect = fake_replies

        class FakeClient:
            ready = True
            state_id = "s1"
            row_source = "test"
            upload_media = None

            def fetch(self):
                events.append("fetch")
                return {}

            def missing(self):
                return []

            def upsert(self## A) `nightly_run.py` — persist reply-sends ledger before final upsert

**Minimal diff** (insert right after `process_approved_replies` try/except):

```python
    try:
        from comment_dm_engine import process_approved_replies
        summary["reply_sends"] = process_approved_replies(state)
    except Exception as e:
        summary["reply_sends"] = [{"status": "failed", "error": str(e)[:300]}]
+    if client.ready:   # same client-ready guard as the early-return path
+        client.upsert(state)
```

The final `client.upsert(state)` is kept unchanged.

**Stdlib unittest:**

```python
import unittest
from unittest.mock import MagicMock, patch


class TestNightlyRun(unittest.TestCase):
    def test_upsert_after_reply_sends(self):
        import nightly_run as nr

        state = {}
        client = MagicMock()
        client.ready = True
        client.fetch.return_value = state
        client.upload_media = None
        client.state_id = "sid"
        client.row_source = "row"

        order = []

        def fake_upsert(_):
            order.append("upsert")

        client.upsert.side_effect = fake_upsert

        def reply_side(state):
            order.append("replies")
            state.setdefault("sent", []).append("x")
            return [{"status": "ok"}]

        with patch.object(nr, "supabase_sync") as sync, \
             patch.object(nr, "generation_jobs") as gj, \
             patch.object(nr, "asset_registry") as ar, \
             patch.object(nr, "telegram_alert") as ta, \
             patch.object(nr, "comment_dm_engine") as cm:
            sync.merge_pack_into_state.return_value = state, {}
            sync.renew_signed_urls.return_value = {"renewed": 0}
            gj.run_queued_jobs.return_value = []
            gj.posting_plans.return_value = []
            ar.sync_state_remote.return_value = {}
            ta.send_alert.return_value = {}
            cm.process_approved_replies.side_effect = reply_side

            nr.run(
                env={},
                pack={"built": True, "prompts": [],
                      "replyDrafts": [], "posting": {},
                      "historySource": "", "historyNote": "",
                      "promptHistory": [], "hookHistory": {}},
                client=client,
                out_dir="out",
                pack_path=None,
                summary_path=None,
            )

        self.assertIn("replies", order)
        self.assertGreater(order.index("upsert"), order.index("replies"))
        self.assertEqual(state.get("sent"), ["x"])
```

## B) `song_video.py` — claimed “limit=6” does not exist in the shown code

The description does not match the supplied real code. There is no `limit=6` or any hard-coded six-line cap in `song_video.py`. For the `long` spec, `_render_one` sets `window_sec = audio_dur`, and `_segments_for` then returns one segment for every line (only failing lines whose segment would be shorter than `0.4` seconds). The teaser’s 30-second window is a separate intentional behavior.

Therefore no code change is needed for “long video uses all lines”; the existing logic already does that. A unittest confirming this:

```python
import unittest

from song_video import _segments_for


class TestSegmentsForLong(unittest.TestCase):
    def test_long_includes_all_lines(self):
        lines = [f"line {i}" for i in range(10)]
        audio_dur = 100.0
        segs, total = _segments_for(lines, audio_dur, audio_dur)

        self.assertEqual(len(segs), 10)
        self.assertAlmostEqual(total, audio_dur, places=3)
```