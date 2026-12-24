# MERCURY novelty_integration hardening draft — 15 Dec 2026

**Status: DRAFT ONLY, asal pipeline apply NAHI. Posting taale band.**

## Gap (probe se sabit, asal code par)
- `near_duplicate_check` crash: state/candidate_bag/_fp non-dict AttributeError; shingle unhashable TypeError.
- Fail-open DISTINCT: ledger non-dict entry chup filter, same-channel entry bina _fp/bina *_sig skip -> allowed True.
- channel list chup DISTINCT; build_candidate non-dict item crash, khaali channel accept.
- `shingle_hashes(123)`/`minhash_list(123)` crash; attach int demo join crash, int script khaali-value dim; attach non-dict bag crash.
- reserve: non-dict state crash; **expired reservation (2020) already=True** bina expiry jaanch.
- commit non-dict state crash; ramtech check non-dict state ValueError raise; record `state["noveltyLedger"]` KeyError raasta.
- `_coerce_str` circular dict repr leak; exception message mein raw str(e) leak.

## Mercury rounds (low, max 65536, ek-ek call)
- Round 1 (70,139 token): finish=length, 10,447 char par file beech mein kati — REJECT.
- Corrected round (15,708 token): **REJECT scope-regression** — invent `token_shingles` module import, FIELD_MAP ko key-dict samjha, attach mein raw text `value` store (privacy leak), verdict EXACT/NEAR + policy v1 invent, reservations dict shape invent, gate kwargs invent, ramtech sig shape invent.
- Final Muse splice: asal file par targeted guard patch (neeche diff), Mercury ke fail-closed khayal par.

## Test (offline /tmp overlay, network-zero)
- Naya `test_novelty_integration_hardening.py` **8/8 PASS** (malformed block, empty DISTINCT, helper no-crash, attach coerce, build guard, expired-reservation naya reserve + commit + near-dup block, ramtech fresh record + repeat block).
- Overlay maujooda: dashboard 15/15, fault-injection 10/10, fingerprints 21/21, registry 13/13, similarity 9/9, schedule-resume 2/2 PASS. apply_batch8 overlay mein app.js path na milne se nahi chala (fixture path, code fail nahi).
- Note: commit record ke liye caller `candidate_kwargs` deta hai (generation_jobs asal caller) — bina kwargs record INSUFFICIENT_DATA blocked, ye asal vyavhaar hai.

## Behaviour badlav (owner ko batana)
- Malformed same-channel history ab BLOCK (pehle DISTINCT allowed).
- Expired/missing-expiry reservation already nahi milega, naya reserve hoga.
- build_candidate/attach kharab input par ValueError (reserve use pakad kar blocked deta hai).
- Error message generic, raw exception nahi.

## Apply-ready
Haan draft ke roop mein — neeche diff asal file par lagao, test file `pipeline/tests/` mein rakho (sys.path wala hissa asal test convention se milao), poori suite + laptop/push/CI. Live reserve/commit run NOT VERIFIED.

## Splice diff
```diff
--- /home/hatch/workspace/management_app/pipeline/novelty_integration.py	2026-12-15 06:32:38.341809945 +0000
+++ /tmp/ni/pipe/novelty_integration.py	2026-12-15 09:30:33.200130851 +0000
@@ -7,6 +7,7 @@
 import hashlib
 import json
 import uuid
+from datetime import datetime, timezone
 
 # ----------------------------------------------------------------------
 # Lazy imports (mockable in tests)
@@ -111,7 +112,7 @@
 
 def shingle_hashes(canon_text):
     """Sorted unique 8-hex truncated sha256 of token-shingles. Cap 256."""
-    if not canon_text:
+    if not isinstance(canon_text, str) or not canon_text:
         return []
     try:
         from novelty_fingerprints import token_shingles
@@ -132,7 +133,7 @@
 
 def minhash_list(canon_text):
     """List of 64 uint32 from minhash_signature."""
-    if not canon_text:
+    if not isinstance(canon_text, str) or not canon_text:
         return [0] * MINHASH_COUNT
     try:
         from novelty_fingerprints import minhash_signature
@@ -147,7 +148,8 @@
         return 0.0
     if not a_hashes or not b_hashes:
         return 0.0
-    sa, sb = set(a_hashes), set(b_hashes)
+    sa = {x for x in a_hashes if isinstance(x, str)}
+    sb = {x for x in b_hashes if isinstance(x, str)}
     inter = len(sa & sb)
     union = len(sa | sb)
     if union == 0:
@@ -165,11 +167,13 @@
     if isinstance(v, str):
         return v
     if isinstance(v, (list, tuple)):
-        return " ".join(str(x) for x in v)
+        return " ".join(str(x) for x in v if isinstance(x, (str, int, float)))[:4000]
+    if isinstance(v, (int, float)) and not isinstance(v, bool):
+        return str(v)
     try:
-        return json.dumps(v, sort_keys=True, ensure_ascii=False)
+        return json.dumps(v, sort_keys=True, ensure_ascii=False)[:4000]
     except Exception:
-        return str(v)
+        return ""
 
 
 def _structure_list(it):
@@ -211,9 +215,15 @@
     Attach shingle hashes + minhash to _fp dims (script_fingerprint/hook_fingerprint,
     plus topic_fingerprint/metadata_fingerprint for RamTech). Never stores raw text.
     """
+    if not isinstance(candidate_bag, dict):
+        raise ValueError("candidate_bag must be dict")
     fp = candidate_bag.get("_fp")
     if not isinstance(fp, dict):
         raise ValueError("candidate_bag missing _fp dict")
+    script, hook = _coerce_str(script), _coerce_str(hook)
+    topic = _coerce_str(topic) if topic is not None else None
+    demo = _coerce_str(demo) if demo is not None else None
+    cta = _coerce_str(cta) if cta is not None else None
 
     def _store(dim_name, text):
         if not text:
@@ -259,6 +269,10 @@
     Build candidate bag using the same field mapping as generation_jobs.
     RamTech additionally maps topic / demo / cta into topic/metadata/cta dims.
     """
+    if not isinstance(item, dict):
+        raise ValueError("item must be dict")
+    if not isinstance(channel, str) or not channel.strip():
+        raise ValueError("channel must be non-empty str")
     script = FIELD_MAP["script"](item)
     visual = FIELD_MAP["visual"](item)
     audio = FIELD_MAP["audio"](item)
@@ -290,16 +304,33 @@
 
 
 def near_duplicate_check(candidate_bag, state, channel):
+    if not isinstance(state, dict) or not isinstance(candidate_bag, dict):
+        return dict(_BLOCK_VERDICT)
+    if not isinstance(channel, str) or not channel.strip():
+        return dict(_BLOCK_VERDICT)
+    if not isinstance(candidate_bag.get("_fp"), dict):
+        return dict(_BLOCK_VERDICT)
     ledger = state.get("noveltyLedger")
     if not isinstance(ledger, list):
         return dict(_BLOCK_VERDICT)
+    if any(not isinstance(e, dict) for e in ledger):
+        return dict(_BLOCK_VERDICT)
 
-    entries = [e for e in ledger if isinstance(e, dict) and e.get("channel") == channel]
+    entries = [e for e in ledger if e.get("channel") == channel]
+    for e in entries:
+        if "_fp" in e and not isinstance(e.get("_fp"), dict):
+            return dict(_BLOCK_VERDICT)
+        if "_fp" not in e and not any(k.endswith("_sig") for k in e):
+            return dict(_BLOCK_VERDICT)
     last60 = entries[-60:] if len(entries) > 60 else entries
 
     cand_fp = candidate_bag.get("_fp", {})
-    cand_script_h = cand_fp.get("script_fingerprint", {}).get("shingle_hashes", []) or []
-    cand_hook_h = cand_fp.get("hook_fingerprint", {}).get("shingle_hashes", []) or []
+    def _hashes(dim):
+        d = cand_fp.get(dim + "_fingerprint")
+        h = d.get("shingle_hashes") if isinstance(d, dict) else None
+        return [x for x in h if isinstance(x, str)] if isinstance(h, list) else []
+    cand_script_h = _hashes("script")
+    cand_hook_h = _hashes("hook")
     cand_script_val = _dim_value(cand_fp, "script")
     cand_hook_val = _dim_value(cand_fp, "hook")
     cand_visual_val = _dim_value(cand_fp, "visual")
@@ -341,12 +372,12 @@
             e_script = e_fp.get("script_fingerprint")
             e_hook = e_fp.get("hook_fingerprint")
             if isinstance(e_script, dict):
-                e_script_h = e_script.get("shingle_hashes", []) or []
+                e_script_h = [x for x in (e_script.get("shingle_hashes") or []) if isinstance(x, str)] if isinstance(e_script.get("shingle_hashes"), list) else []
                 e_exact_map["script"] = e_script.get("value")
             elif isinstance(e_script, str):
                 e_exact_map["script"] = e_script
             if isinstance(e_hook, dict):
-                e_hook_h = e_hook.get("shingle_hashes", []) or []
+                e_hook_h = [x for x in (e_hook.get("shingle_hashes") or []) if isinstance(x, str)] if isinstance(e_hook.get("shingle_hashes"), list) else []
                 e_exact_map["hook"] = e_hook.get("value")
             elif isinstance(e_hook, str):
                 e_exact_map["hook"] = e_hook
@@ -440,6 +471,8 @@
 # Reservation lifecycle wrappers
 # ----------------------------------------------------------------------
 def _reservation_status(state, reservation_id):
+    if not isinstance(state, dict):
+        return None
     reservs = state.get("noveltyReservations")
     if not isinstance(reservs, list):
         return None
@@ -449,14 +482,36 @@
     return None
 
 
+def _not_expired(expires_at, now_iso):
+    try:
+        exp = datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
+        now = datetime.fromisoformat(str(now_iso).replace("Z", "+00:00"))
+        if exp.tzinfo is None:
+            exp = exp.replace(tzinfo=timezone.utc)
+        if now.tzinfo is None:
+            now = now.replace(tzinfo=timezone.utc)
+        return exp > now
+    except Exception:
+        return False
+
+
 def reserve_before_generation(state, item, channel, job_id, now_iso):
+    if not isinstance(state, dict) or not isinstance(item, dict):
+        return {"ok": False, "status": "blocked", "verdict": "error",
+                "message": "malformed reserve input"}
+    if not isinstance(channel, str) or not channel.strip() \
+            or not isinstance(job_id, str) or not job_id.strip():
+        return {"ok": False, "status": "blocked", "verdict": "error",
+                "message": "malformed reserve input"}
     # Idempotent same-job retry: look for active reservation first.
     reservs = state.get("noveltyReservations")
     if isinstance(reservs, list):
         for r in reservs:
             if (isinstance(r, dict) and r.get("job_id") == job_id
                     and r.get("channel") == channel
-                    and r.get("status") in ("RESERVED", "GENERATING")):
+                    and r.get("status") in ("RESERVED", "GENERATING")
+                    and r.get("reservation_id")
+                    and _not_expired(r.get("expires_at"), now_iso)):
                 return {"ok": True,
                         "reservation_id": r.get("reservation_id"),
                         "lease_version": r.get("lease_version"),
@@ -468,7 +523,7 @@
         cand = build_candidate(item, channel)
     except Exception as e:
         return {"ok": False, "status": "blocked", "verdict": "error",
-                "message": f"build_candidate: {e}"}
+                "message": "build_candidate failed"}
 
     # ---------- canonical gate ----------
     script = FIELD_MAP["script"](item)
@@ -486,7 +541,7 @@
             master_id=str(master_id or ""))
     except Exception as e:
         return {"ok": False, "status": "blocked", "verdict": "error",
-                "message": f"gate exception: {e}"}
+                "message": "gate failed"}
     if not isinstance(gate_res, dict) or not gate_res.get("ok", False):
         return {"ok": False, "status": "blocked", "verdict": "error",
                 "message": "gate returned non-ok"}
@@ -508,7 +563,7 @@
         res = _get_lifecycle_reserve()(state, channel, job_id, cand.get("_fp"), now_iso)
     except Exception as e:
         return {"ok": False, "status": "blocked", "verdict": "error",
-                "message": f"reserve exception: {e}"}
+                "message": "reserve failed"}
     if not res.get("ok"):
         return res
 
@@ -523,6 +578,9 @@
 
 def commit_after_generation(state, reservation_id, lease_version, asset_sha,
                             now_iso, channel, job_id, candidate_bag, candidate_kwargs=None):  # Muse splice bulk3
+    if not isinstance(state, dict):
+        return {"ok": False, "status": "blocked", "phase": "commit",
+                "reason": "malformed state"}
     # 1) lifecycle commit
     try:
         commit_res = _get_lifecycle_commit()(state, reservation_id, lease_version,
@@ -531,7 +589,7 @@
         if _reservation_status(state, reservation_id) in ("RESERVED", "GENERATING"):
             _safe_release(state, reservation_id, "commit_exception", now_iso)
         return {"ok": False, "status": "blocked", "phase": "commit",
-                "reason": f"commit exception: {e}"}
+                "reason": "commit failed"}
     if not isinstance(commit_res, dict) or not commit_res.get("ok"):
         if _reservation_status(state, reservation_id) in ("RESERVED", "GENERATING"):
             _safe_release(state, reservation_id, "commit_failed", now_iso)
@@ -544,7 +602,7 @@
     except Exception as e:
         # Asset exists; do NOT release. Allow caller to retry record idempotently.
         return {"ok": False, "status": "blocked", "phase": "record",
-                "reason": f"record exception: {e}", "reservation_id": reservation_id}
+                "reason": "record failed", "reservation_id": reservation_id}
 
     if not isinstance(rec, dict) or not rec.get("ok", False):
         return {"ok": False, "status": "blocked", "phase": "record",
@@ -557,8 +615,8 @@
 def release_on_failure(state, reservation_id, reason, now_iso):
     try:
         return _get_lifecycle_release()(state, reservation_id, reason, now_iso)
-    except Exception as e:
-        return {"ok": False, "status": "blocked", "reason": str(e)}
+    except Exception:
+        return {"ok": False, "status": "blocked", "reason": "release failed"}
 
 
 def _safe_release(state, reservation_id, reason, now_iso):
@@ -584,8 +642,15 @@
     """Purana ramtech ledger_check contract: {ok, wajah, sig}.
     Per-field _sig + _sig_legacy compare (purana persisted repeat
     pakda jayega), phir canonical gate + near-duplicate."""
+    if not isinstance(state, dict):
+        return {"ok": False, "wajah": "malformed state", "sig": {},
+                "verdict": "NOVELTY_CHECK_BLOCKED", "allowed": False}
     _rp = _ramtech_sig_helpers()
-    led = _rp._ledger(state)  # ramtechLedger merge + validate (ValueError)
+    try:
+        led = _rp._ledger(state)  # ramtechLedger merge + validate (ValueError)
+    except Exception:
+        return {"ok": False, "wajah": "malformed ledger", "sig": {},
+                "verdict": "NOVELTY_CHECK_BLOCKED", "allowed": False}
     cand = {"topic_sig": _rp._sig(topic), "hook_sig": _rp._sig(hook),
             "demo_sig": _rp._sig(demo), "cta_sig": _rp._sig(cta)}
     legacy = {"topic_sig": _rp._sig_legacy(topic),
@@ -612,7 +677,7 @@
             state, "ramtech", topic or "", demo or "", "", hook or "",
             topic=topic or "", cta=cta or "", kind="ramtech")
     except Exception as e:
-        return {"ok": False, "wajah": f"novelty gate error: {e}",
+        return {"ok": False, "wajah": "novelty gate error",
                 "sig": cand, "verdict": "NOVELTY_CHECK_BLOCKED",
                 "allowed": False}
     if not isinstance(gate_res, dict) or not gate_res.get("ok"):
@@ -637,7 +702,7 @@
     r = ramtech_ledger_check(state, topic, hook, demo, cta)
     if not r["ok"]:
         return r
-    led = state["noveltyLedger"]
+    led = state.get("noveltyLedger") if isinstance(state.get("noveltyLedger"), list) else []
     jid = _rp._norm(job_id)
     if jid and any(isinstance(e, dict) and e.get("job_id") == jid
                    for e in led):
@@ -656,7 +721,7 @@
             script=topic or "", topic=topic or "", hook=hook or "",
             visual=demo or "", cta=cta or "", kind="ramtech")
     except Exception as e:
-        return {"ok": False, "wajah": f"novelty record error: {e}",
+        return {"ok": False, "wajah": "novelty record error",
                 "sig": r["sig"]}
     if not isinstance(rec, dict) or not rec.get("ok"):
         return {"ok": False,
```

## Test file
```python
import os, socket, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
socket.socket.connect = lambda *a, **k: (_ for _ in ()).throw(OSError("net"))
import novelty_integration as N

class T(unittest.TestCase):
    def test_nd_malformed_blocked(self):
        for bag, st, ch in [({}, "x", "snap"), ("x", {"noveltyLedger": []}, "snap"),
                            ({"_fp": "x"}, {"noveltyLedger": []}, "snap"),
                            ({"_fp": {}}, {"noveltyLedger": []}, ["snap"]),
                            ({"_fp": {}}, {"noveltyLedger": ["junk"]}, "snap"),
                            ({"_fp": {}}, {"noveltyLedger": [{"channel": "snap"}]}, "snap"),
                            ({"_fp": {}}, {"noveltyLedger": [{"channel": "snap", "_fp": "x"}]}, "snap")]:
            self.assertFalse(N.near_duplicate_check(bag, st, ch)["allowed"])
    def test_nd_empty_distinct(self):
        r = N.near_duplicate_check({"_fp": {}}, {"noveltyLedger": []}, "snap")
        self.assertTrue(r["allowed"]); self.assertEqual(r["verdict"], "DISTINCT")
        self.assertEqual(r["policy_version"], "novelty-v1")
    def test_helpers_no_crash(self):
        self.assertEqual(N.shingle_hashes(123), []); self.assertEqual(len(N.minhash_list(123)), 64)
        self.assertEqual(N.shingle_jaccard([["a"]], [["a"]]), 0.0)
        d = {}; d["self"] = d; self.assertEqual(N._coerce_str(d), "")
    def test_attach_coerce(self):
        bag = N.attach_shingles({"_fp": {}}, 123, None, demo=456)
        self.assertIn("script_fingerprint", bag["_fp"])
        with self.assertRaises(ValueError): N.attach_shingles("x", "a", "b")
    def test_build_guards(self):
        with self.assertRaises(ValueError): N.build_candidate("x", "snap")
        with self.assertRaises(ValueError): N.build_candidate({}, "")
        cand = N.build_candidate({"script": "hello world foo bar baz", "hook_line": "hi there you"}, "snap")
        self.assertIn("_fp", cand)
    def test_reserve_commit_happy_and_expired(self):
        st = {"noveltyLedger": [], "noveltyReservations": [
            {"job_id": "old", "channel": "snap", "status": "RESERVED",
             "reservation_id": "r-old", "lease_version": 1,
             "expires_at": "2020-01-01T00:00:00Z"}]}
        r = N.reserve_before_generation(st, {"script": "brand new moonlight river shayari lines",
            "hook_line": "chaandni raat"}, "snap", "old", "2026-12-15T00:00:00Z")
        self.assertTrue(r["ok"]); self.assertNotEqual(r["reservation_id"], "r-old")
        c = N.commit_after_generation(st, r["reservation_id"], r["lease_version"],
            "sha256-" + "b" * 64, "2026-12-15T01:00:00Z", "snap", "old", r["candidate"], candidate_kwargs={"script": "brand new moonlight river shayari lines", "hook": "chaandni raat"})
        self.assertTrue(c["ok"])
        nd = N.near_duplicate_check(r["candidate"], st, "snap")
        self.assertFalse(nd["allowed"])
    def test_reserve_malformed(self):
        self.assertFalse(N.reserve_before_generation("x", {}, "snap", "j", "2026-12-15T00:00:00Z")["ok"])
        self.assertFalse(N.commit_after_generation("x", "r", 1, "a"*64,
            "2026-12-15T00:00:00Z", "snap", "j", {})["ok"])
    def test_ramtech(self):
        self.assertFalse(N.ramtech_ledger_check("x", topic="hi")["ok"])
        st = {}
        self.assertTrue(N.ramtech_ledger_record(st, topic="crm demo topic",
            hook="hook words", job_id="rj1")["ok"])
        self.assertFalse(N.ramtech_ledger_check(st, topic="crm demo topic")["ok"])

if __name__ == "__main__":
    unittest.main()
```
