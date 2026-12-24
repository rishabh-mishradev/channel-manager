# Mercury weekly-queue refill slot-collision draft — 15 Dec 2026

Status: DRAFT, asal pipeline apply NAHI. Posting taale band, kuch post/deploy/push/network/secrets/migration nahi.

## Gap (probe se sabit, duplicate nahi)
- `weekly_queue.apply_weekly_plan` 20 seed karta hai. Ek seeded job `blocked` ho jaye toh `compute_weekly_plan` replacement deta hai par id wahi purani (`snap-shayari-2026-W51-0`); apply saare existing ids (blocked samet) se dedupe karke **0 add** karta hai — weekly target kabhi refill nahi hota, har raat wahi kami.
- Manual existing item ki id seeded slot-0 wali ho + ek aur manual (count 2/3) toh plan phir slot-0, apply chhod deta hai, kul **19/20**.
- Item id unhashable (list/dict) ho toh `_collect_existing` + `apply_weekly_plan` **TypeError crash** (nightly mein weekly_queue_error bankar poori queue rukti hai).

## Mercury rounds (low, max 65536, ek-ek call)
- Round 1 (13,598 token): code saaf aaya — `_collect_all_ids` reserve set + sabse chhota free slot + unhashable skip. Muse probe 13/13 PASS, diff sirf 3 jagah (neeche). Par Mercury ke apne test 17 mein 4 FAIL (slot-1 ki galat ummeed, kul plan 18 ki jagah 1 ginna) — test ki galti, code ki nahi.
- Corrected round (28,326 token, sirf test file): **REJECT** — `weekly_queue.reset()` invent kar diya jo hai hi nahi, 19/19 ERROR.
- Final test file Muse splice hai (probe par aadharit), neeche poori di hai.

## Sudhaar ka niyam
- Count pehle jaisa: sirf valid, non-blocked, current-week items; unhashable-id item count nahi (malformed), id=None count hota hai, int id dedupe.
- Slot allocation: sabse chhota slot >=0 jiska generated id state ke kisi existing id (posts+generation_jobs, blocked/failed/other-week samet) aur usi plan ke ids se na takraye. Blocked slot0 ka refill slot3 (slot1/2 maujood), woh bhi blocked toh slot4. Deterministic, idempotent (refill baad apply=0).
- Flag exact "true", IST week, targets 3/4/1/6/6, song WAITING_FOR_LYRICS+derivatives — purana contract barkarar.

## Test (offline asal run, /tmp copy)
- Nayi test file 16/16 PASS + maujooda phase6 batch11 test 8/8 PASS (kul 24/24, /tmp pipeline copy par; pehla app.js-missing error /tmp layout ka tha, code ka nahi).
- Network-zero socket-guard refill probe PASS.

## Apply-ready?
Haan, draft ke roop mein — shart: asal `pipeline/weekly_queue.py` dobara padh kar function-level splice (diff neeche), test file `pipeline/tests/test_weekly_queue_refill_15dec.py` rakho, poori suite chalao. Ek vyavhaar note owner ke liye: refill job ki id slot number aage badhegi (slot3, slot4...) — purani blocked id kabhi reuse nahi hogi, yahi sahi hai taaki ledger/novelty mein takraav na ho. Live nightly par WEEKLY_QUEUE_ENABLED flag abhi band hai, asal refill NOT VERIFIED.

## Diff (asal file -> draft)
```diff
--- /home/hatch/workspace/management_app/pipeline/weekly_queue.py	2026-12-15 07:16:45.673444620 +0000
+++ /tmp/wq/weekly_queue.py	2026-12-15 08:40:34.826166087 +0000
@@ -220,6 +220,33 @@
     return None
 
 
+def _collect_all_ids(state):
+    """
+    Return a set of all hashable IDs found in posts and generation_jobs.
+    Unhashable IDs (e.g. lists) are ignored (not added, no crash).
+    """
+    ids = set()
+    if not isinstance(state, Mapping):
+        return ids
+    for list_name in _SUFFIX_LIST_NAMES:
+        lst = state.get(list_name)
+        if not isinstance(lst, list):
+            continue
+        for item in lst:
+            if not isinstance(item, Mapping):
+                continue
+            item_id = item.get("id")
+            if item_id is None:
+                continue
+            try:
+                # Test hashability
+                hash(item_id)
+            except TypeError:
+                continue  # unhashable -> ignore
+            ids.add(item_id)
+    return ids
+
+
 def _collect_existing(state, ist_now):
     """
     Count items per bucket that exist within the current IST week.
@@ -228,6 +255,7 @@
     Idempotent dedupe via item id across posts + generation_jobs.
     Items with blocked/failed/error/retry status are ignored.
     Items with invalid/missing requested_at are ignored.
+    Items with unhashable ids are ignored (not counted, no crash).
     """
     buckets = {}
     seen_ids = set()
@@ -254,11 +282,15 @@
             if not _status_allowed(status):
                 continue
 
-            # dedupe by id
+            # dedupe by id (skip unhashable ids)
             if item_id is not None:
-                if item_id in seen_ids:
+                try:
+                    if item_id in seen_ids:
+                        continue
+                    seen_ids.add(item_id)
+                except TypeError:
+                    # unhashable id -> treat as malformed, skip item
                     continue
-                seen_ids.add(item_id)
 
             # parse + validate requested_at
             date_str, valid = _parse_requested_at(item.get("requested_at"))
@@ -335,6 +367,10 @@
     - env must be a Mapping; env=None -> os.environ; non-Mapping -> fail-closed.
     - Flag must be exactly lowercase "true" (case-sensitive; "True"/"TRUE" rejected).
     - now is an optional UTC datetime, float epoch, or none (uses current time).
+
+    Slot allocation: for each bucket, the smallest slot >= 0 whose generated ID
+    is not already present in state (posts + generation_jobs, any status/week)
+    and not already used earlier in this plan is selected.
     """
     if not isinstance(state, Mapping):
         return []
@@ -353,15 +389,26 @@
     date_str = ist_now.strftime("%Y-%m-%d")
 
     existing = _collect_existing(state, ist_now)
+    reserved_ids = _collect_all_ids(state)
 
     plan = []
+    plan_ids = set()
     for channel, kinds in WEEKLY_TARGETS.items():
         for kind, target in kinds.items():
             existing_count = existing.get((channel, kind), 0)
             needed = target - existing_count
-            for slot in range(max(0, needed)):
-                plan.append(_generate_job(channel, kind, week_key,
-                                          date_str, slot))
+            if needed <= 0:
+                continue
+            slot = 0
+            generated = 0
+            while generated < needed:
+                candidate_id = f"{channel}-{kind}-{week_key}-{slot}"
+                if candidate_id not in reserved_ids and candidate_id not in plan_ids:
+                    plan.append(_generate_job(channel, kind, week_key,
+                                              date_str, slot))
+                    plan_ids.add(candidate_id)
+                    generated += 1
+                slot += 1
     return plan
 
 
@@ -389,8 +436,13 @@
             for item in lst:
                 if isinstance(item, Mapping):
                     iid = item.get("id")
-                    if iid is not None:
-                        existing_ids.add(iid)
+                    if iid is None:
+                        continue
+                    try:
+                        hash(iid)
+                    except TypeError:
+                        continue  # unhashable -> ignore
+                    existing_ids.add(iid)
 
     posts = state.get("posts")
     if not isinstance(posts, list):
@@ -404,4 +456,3 @@
             existing_ids.add(job["id"])
             added += 1
     return added
-
```

## Test file (Muse splice)
```python
import datetime
import unittest

import weekly_queue as w

ENV = {"WEEKLY_QUEUE_ENABLED": "true"}
NOW = datetime.datetime(2026, 12, 15, 10, 0, tzinfo=datetime.timezone.utc)


def shayari_plan(state):
    return [j for j in w.compute_weekly_plan(state, ENV, NOW)
            if j["channel"] == "snap" and j["kind"] == "shayari"]


def manual(iid, status="done", when="2026-12-15"):
    item = {"channel": "snap", "reel_kind": "shayari",
            "requested_at": when, "generation_status": status}
    if iid is not Ellipsis:
        item["id"] = iid
    return item


class WeeklyQueueRefillTests(unittest.TestCase):
    def seeded(self):
        state = {"posts": [], "generation_jobs": []}
        self.assertEqual(w.apply_weekly_plan(state, ENV, NOW), 20)
        return state

    def test_seed_20(self):
        self.assertEqual(len(self.seeded()["posts"]), 20)

    def test_idempotent(self):
        state = self.seeded()
        self.assertEqual(w.apply_weekly_plan(state, ENV, NOW), 0)
        self.assertEqual(w.compute_weekly_plan(state, ENV, NOW), [])

    def test_blocked_refill_slot3(self):
        state = self.seeded()
        for p in state["posts"]:
            if p["id"] == "snap-shayari-2026-W51-0":
                p["generation_status"] = "blocked"
        self.assertEqual([j["id"] for j in shayari_plan(state)],
                         ["snap-shayari-2026-W51-3"])
        self.assertEqual(w.apply_weekly_plan(state, ENV, NOW), 1)
        self.assertEqual(w.apply_weekly_plan(state, ENV, NOW), 0)

    def test_refill_blocked_then_slot4(self):
        state = self.seeded()
        for p in state["posts"]:
            if p["id"] in ("snap-shayari-2026-W51-0",):
                p["generation_status"] = "blocked"
        w.apply_weekly_plan(state, ENV, NOW)
        for p in state["posts"]:
            if p["id"] == "snap-shayari-2026-W51-3":
                p["generation_status"] = "failed"
        self.assertEqual([j["id"] for j in shayari_plan(state)],
                         ["snap-shayari-2026-W51-4"])

    def test_failed_error_retry_refill(self):
        for status in ("failed", "error", "retry"):
            state = self.seeded()
            for p in state["posts"]:
                if p["id"] == "editing-reels-2026-W51-0":
                    p["generation_status"] = status
            plan = [j["id"] for j in w.compute_weekly_plan(state, ENV, NOW)]
            self.assertEqual(plan, ["editing-reels-2026-W51-6"], status)

    def test_manual_slot0_collision(self):
        state = {"posts": [manual("snap-shayari-2026-W51-0"), manual("m2")],
                 "generation_jobs": []}
        self.assertEqual([j["id"] for j in shayari_plan(state)],
                         ["snap-shayari-2026-W51-1"])
        self.assertEqual(w.apply_weekly_plan(state, ENV, NOW), 18)
        self.assertEqual(len(state["posts"]), 20)

    def test_manual_count(self):
        state = {"posts": [manual("a"), manual("b")], "generation_jobs": []}
        self.assertEqual(len(w.compute_weekly_plan(state, ENV, NOW)), 18)
        self.assertEqual(len(shayari_plan(state)), 1)

    def test_unhashable_id_no_crash_not_counted(self):
        state = {"posts": [manual(["x"])],
                 "generation_jobs": [{"id": {"a": 1}}]}
        self.assertEqual(w.apply_weekly_plan(state, ENV, NOW), 20)

    def test_int_id_dedupe_and_none_id_counts(self):
        state = {"posts": [manual(7), manual(7), manual(Ellipsis)],
                 "generation_jobs": []}
        self.assertEqual(len(shayari_plan(state)), 1)

    def test_other_week_id_reserved(self):
        state = {"posts": [manual("snap-shayari-2026-W51-0",
                                   when="2026-12-07")],
                 "generation_jobs": []}
        self.assertEqual([j["id"] for j in shayari_plan(state)],
                         ["snap-shayari-2026-W51-1",
                          "snap-shayari-2026-W51-2",
                          "snap-shayari-2026-W51-3"])

    def test_generation_jobs_blocked_id_reserved(self):
        state = {"posts": [],
                 "generation_jobs": [manual("snap-shayari-2026-W51-0",
                                            status="blocked")]}
        self.assertEqual([j["id"] for j in shayari_plan(state)],
                         ["snap-shayari-2026-W51-1",
                          "snap-shayari-2026-W51-2",
                          "snap-shayari-2026-W51-3"])

    def test_flag_exact_true_only(self):
        for flag in ("True", "TRUE", " true", ""):
            self.assertEqual(w.compute_weekly_plan(
                {"posts": []}, {"WEEKLY_QUEUE_ENABLED": flag}, NOW), [])

    def test_song_waiting_derivatives(self):
        song = [j for j in w.compute_weekly_plan({"posts": []}, ENV, NOW)
                if j["kind"] == "song_master"][0]
        self.assertEqual(song["generation_status"], "WAITING_FOR_LYRICS")
        self.assertEqual(song["derivatives"],
                         ["song_teaser_ig", "song_long_yt"])

    def test_over_target_no_plan(self):
        state = {"posts": [manual(str(i)) for i in range(5)],
                 "generation_jobs": []}
        self.assertEqual(shayari_plan(state), [])

    def test_plan_ids_unique(self):
        plan = w.compute_weekly_plan({"posts": []}, ENV, NOW)
        self.assertEqual(len({j["id"] for j in plan}), 20)

    def test_targets_shape(self):
        plan = w.compute_weekly_plan({"posts": []}, ENV, NOW)
        kinds = {}
        for j in plan:
            kinds[(j["channel"], j["kind"])] = \
                kinds.get((j["channel"], j["kind"]), 0) + 1
        self.assertEqual(kinds, {("snap", "shayari"): 3,
                                 ("snap", "comedy"): 4,
                                 ("snap", "song_master"): 1,
                                 ("editing", "reels"): 6,
                                 ("ramtech", "reels"): 6})


if __name__ == "__main__":
    unittest.main()
```

## Agla gap
Apply lane (component-novelty + BGM seed + crash-loop + thumbnail + competitor-stats + ye refill) ya agla untouched gap — jaise long_video_planner mein bhi yahi slot-id takraav hai ya nahi, woh jaanch bachi hai.
