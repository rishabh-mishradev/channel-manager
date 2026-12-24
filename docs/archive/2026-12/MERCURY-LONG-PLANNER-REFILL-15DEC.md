# Mercury long-video-planner refill slot-collision draft — 15 Dec 2026

Status: DRAFT, asal pipeline apply NAHI. Posting taale band, kuch post/deploy/push/network/secrets/migration nahi.

## Gap (probe se sabit, duplicate nahi)
Weekly-queue refill draft ke baad usi tarah ki jaanch `long_video_planner` par ki — wahi bimari mili:
- Seeded slot `blocked`/`failed` ho jaye (`long-plan-2026-12-snap-regular-1`) toh plan missing 4 dikhata hai par apply sirf **15** add karta hai; dusra apply `[]` — monthly 16 ka target kabhi refill nahi hota.
- Manual non-long item (format reel) slot id pakde ho, ya blocked special slot ho — wahi 15/16.
- Item ka `id` alag par `slot_id` slot wala ho aur blocked ho toh apply naya post usi `slot_id` se bana deta tha — **duplicate slot_id**.

## Mercury rounds (low, max 65536, ek-ek call)
- Round 1 (20,850 token): reserve-set design sahi (id+slot_id har queue/status se reserve, refill agla free index), par diff **malformed** (`patch` line 31 par fail, hunk counts galat) aur test counts galat (16 ki jagah 8).
- Corrected round (20,441 token): **REJECT** scope-regression — sirf apply ka existing_ids badla, blocked id hi dobara use (duplicate id/slot_id), refill index design gayab.
- Final Muse splice round-1 design par hai, neeche poora diff + test.

## Sudhaar ka niyam
- `_reserved_ids`: posts/generation_jobs/generationQueue/weekly_queue ke har item ka id+slot_id (str, strip, bool chhod, unhashable str() — crash nahi) reserve, status/channel/format kuch bhi ho.
- Regular missing: sabse chhota index jiska slot_id reserve na ho (blocked 1 + 0 existing -> 2,3,4,5; filled 2,3,4 + blocked 1 -> refill 5). Filled slot pehle jaise.
- Special missing: assignment preference 1..4, phir dusre channel, phir index 5+ — suggested slot_id kabhi reserve/occupied se na takraye, kul 4 special barkarar.
- Empty state bilkul pehle jaisa 16 slot; flag exact "true", publishing_permission False har jagah.

## Test (offline asal run, /tmp pipeline copy, network-zero socket guard)
- Nayi test file **16/16 PASS**: empty 16+idempotent, blocked regular 16 (2-5), manual holder, slot_id duplicate band, blocked special, saare special 1-4 reserve, filled3+blocked1 refill 5, unhashable, flag off.
- Maujooda `test_batch15_laneA_15dec.py` copy par **59 PASS, 0 FAIL** (long planner 16/idempotent/flag-off samet).

## Apply-ready?
Haan, draft ke roop mein — shart: asal `pipeline/long_video_planner.py` dobara padh kar diff splice, test file `pipeline/tests/test_long_planner_refill_15dec.py` rakho (import path pipeline hisaab se), poori suite chalao. Ek vyavhaar note owner ke liye: refill slot ka index aage badhega (5, 6...) — purani blocked id kabhi reuse nahi hogi, ledger/novelty takraav se bachav yahi hai. Live nightly par LONG_VIDEO_PLANNER_ENABLED flag abhi band hai, asal refill NOT VERIFIED.

## Diff (asal file -> draft)
```diff
--- a/pipeline/long_video_planner.py	2026-12-15 07:55:40.618978601 +0000
+++ b/pipeline/long_video_planner.py	2026-12-15 08:43:30.309867234 +0000
@@ -212,6 +212,30 @@
             yield item
 
 
+def _reserved_ids(state):
+    """Every id/slot_id string in any queue, regardless of status.
+
+    A blocked/failed/manual item still owns its id: a refill must take a
+    fresh slot index, never reuse (duplicate) the taken id.
+    """
+    reserved = set()
+    for list_name in ("posts", "generation_jobs", "generationQueue", "weekly_queue"):
+        values = state.get(list_name)
+        if not isinstance(values, list):
+            continue
+        for item in values:
+            if not isinstance(item, Mapping):
+                continue
+            for field in ("id", "slot_id"):
+                value = item.get(field)
+                if value is None or isinstance(value, bool):
+                    continue
+                key = value.strip() if isinstance(value, str) else str(value)
+                if key:
+                    reserved.add(key)
+    return reserved
+
+
 def _special_assignment(month_key):
     """Deterministic suggestion for *new* special slots only."""
     year, month = map(int, month_key.split("-"))
@@ -264,6 +288,7 @@
         return _empty_plan(now_dt, env, "malformed_env")
 
     month_key = now_dt.strftime("%Y-%m")
+    reserved_ids = _reserved_ids(state)
     assignment = _special_assignment(month_key)
     channels = {
         channel: {
@@ -328,27 +353,39 @@
 
     # New special slots are suggested only up to the global shortage.
     # Existing special work on an unassigned channel still counts.
+    # A suggested slot_id must never collide with a reserved id/slot_id
+    # (blocked/failed/manual holder) or an occupied index.
     suggested_special = []
+    suggested_ids = set()
+
+    def _try_special(index, channel):
+        slot_id = _slot_id(month_key, channel, "special", index)
+        if slot_id in reserved_ids or slot_id in suggested_ids:
+            return False
+        if index in occupied[channel]["special"]:
+            return False
+        suggested_special.append((index, channel))
+        suggested_ids.add(slot_id)
+        return True
+
     for index in range(1, SPECIAL_TOTAL + 1):
         if len(suggested_special) >= special_missing_global:
             break
-        channel = assignment[index]
-        if index not in occupied[channel]["special"]:
-            suggested_special.append((index, channel))
-    # If suggested identities were occupied by mismatched existing work,
-    # use the next free deterministic identities/channels.
+        _try_special(index, assignment[index])
     if len(suggested_special) < special_missing_global:
-        used = {index for index, _channel in suggested_special}
         for index in range(1, SPECIAL_TOTAL + 1):
             if len(suggested_special) >= special_missing_global:
                 break
-            if index in used:
-                continue
             for channel in CHANNELS:
-                if index not in occupied[channel]["special"]:
-                    suggested_special.append((index, channel))
-                    used.add(index)
+                if _try_special(index, channel):
                     break
+    index = SPECIAL_TOTAL + 1
+    while len(suggested_special) < special_missing_global:
+        for channel in CHANNELS:
+            if len(suggested_special) >= special_missing_global:
+                break
+            _try_special(index, channel)
+        index += 1
 
     total_missing = special_missing_global
     for channel in CHANNELS:
@@ -367,7 +404,17 @@
         )
         total_missing += data["missing_regular"]
 
-        for index in range(1, REGULAR_PER_CHANNEL + 1):
+        # Missing regular slots take the smallest indices whose slot_id
+        # is not reserved (blocked/manual holder keeps its id; refill
+        # moves to a fresh index, e.g. blocked 1 -> 2,3,4,5).
+        missing_indices = []
+        index = 1
+        while len(missing_indices) < data["missing_regular"]:
+            slot_id = _slot_id(month_key, channel, "regular", index)
+            if slot_id not in reserved_ids and index not in occupied[channel]["regular"]:
+                missing_indices.append(index)
+            index += 1
+        for index in sorted(set(occupied[channel]["regular"]) | set(missing_indices)):
             filled = index in occupied[channel]["regular"]
             data["slots"].append({
                 "slot_id": _slot_id(month_key, channel, "regular", index),
@@ -492,11 +539,7 @@
     if not isinstance(posts, list):
         return {"applied": False, "reason": "malformed_posts", "added": []}
 
-    existing_ids = {
-        str(item.get("id"))
-        for item in _iter_items(state)
-        if item.get("id") is not None and not isinstance(item.get("id"), bool)
-    }
+    existing_ids = _reserved_ids(state)
     added = []
     for channel in CHANNELS:
         for slot in plan["channels"][channel]["slots"]:
```

## Test file (pipeline/tests/test_long_planner_refill_15dec.py)
```python
import socket, sys
socket.socket.connect = lambda *a, **k: (_ for _ in ()).throw(AssertionError("network"))
sys.path.insert(0, "pipeline")
import long_video_planner as lvp
from datetime import datetime
NOW = datetime(2026, 12, 15, 10, tzinfo=lvp.IST); ENV = {lvp.FLAG: "true"}
n = 0
def check(name, cond, extra=""):
    global n; n += 1
    assert cond, (name, extra); print("PASS", name)
def apply(st): return lvp.apply_monthly_long_plan(st, now=NOW, env=ENV)
# empty + idempotent + publishing band
st = {"posts": []}; r = apply(st)
check("empty 16", len(r["added"]) == 16 and r["publishing_permission"] is False, r)
check("empty ids 1-4", all(f"long-plan-2026-12-{c}-regular-{i}" in r["added"] for c in lvp.CHANNELS for i in range(1,5)))
check("idempotent", apply(st)["added"] == [] and len(st["posts"]) == 16)
# blocked regular refill 2,3,4,5
st = {"posts":[{"id":"long-plan-2026-12-snap-regular-1","channel":"snap","format":"long","status":"blocked","month_key":"2026-12"}]}
r = apply(st)
check("blocked regular 16 added", len(r["added"]) == 16, r["added"])
check("refill indices 2-5", all(f"long-plan-2026-12-snap-regular-{i}" in r["added"] for i in (2,3,4,5)))
check("blocked id not reused", "long-plan-2026-12-snap-regular-1" not in r["added"])
check("blocked second apply []", apply(st)["added"] == [])
# manual non-long holder
st = {"posts":[{"id":"long-plan-2026-12-snap-regular-1","channel":"snap","format":"reel","status":"idea","month_key":"2026-12"}]}
check("manual holder 16", len(apply(st)["added"]) == 16)
# slot_id field holder: no new duplicate slot_id
st = {"posts":[{"id":"x1","slot_id":"long-plan-2026-12-snap-regular-1","channel":"snap","format":"long","status":"blocked","month_key":"2026-12"}]}
r = apply(st); new = st["posts"][1:]
check("slot_id holder 16", len(r["added"]) == 16)
check("no new dup slot_id", all(p["slot_id"] != "long-plan-2026-12-snap-regular-1" for p in new))
# blocked special refill
st = {"posts":[{"id":"long-plan-2026-12-snap-special-1","channel":"snap","format":"long","kind":"monthly_special","status":"failed","month_key":"2026-12"}]}
r = apply(st)
check("blocked special 16", len(r["added"]) == 16 and "long-plan-2026-12-snap-special-1" not in r["added"], r["added"])
check("special second []", apply(st)["added"] == [])
# all special 1-4 every channel reserved
st = {"posts":[{"id":f"long-plan-2026-12-{c}-special-{i}","channel":c,"format":"long","kind":"monthly_special","status":"blocked","month_key":"2026-12"} for c in lvp.CHANNELS for i in range(1,5)]}
check("all special reserved 16", len(apply(st)["added"]) == 16)
# filled 3 (2,3,4) + blocked 1 -> refill 5, added 13
posts = [{"id":c,"slot_id":f"long-plan-2026-12-snap-regular-{i}","channel":"snap","format":"long","status":"ready","month_key":"2026-12"} for c,i in zip("abc",[2,3,4])]
posts.append({"id":"long-plan-2026-12-snap-regular-1","channel":"snap","format":"long","status":"blocked","month_key":"2026-12"})
st = {"posts":posts}; r = apply(st)
check("filled3 blocked1 refill5", "long-plan-2026-12-snap-regular-5" in r["added"] and len(r["added"]) == 13, r["added"])
# unhashable id no crash (counts as existing long, unknown month -> 16 missing... month absent)
st = {"posts":[{"id":["a"],"channel":"snap","format":"long","status":"idea","month_key":"2026-12"}]}
check("unhashable no crash 15", len(apply(st)["added"]) == 15)
# flag off
st = {"posts":[]}
check("flag off", lvp.apply_monthly_long_plan(st, now=NOW, env={})["reason"] == "flag_off" and st["posts"] == [])
print(f"ALL {n} PASS")
```
