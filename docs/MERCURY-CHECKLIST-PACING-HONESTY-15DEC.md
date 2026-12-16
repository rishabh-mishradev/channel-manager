# Mercury pacing honesty draft — checklist fake score 100 rok

Draft hai, asal pipeline apply NAHI kiya (Phase 8 apply batch chal raha hai). Kuch post/deploy/push/network/secrets/migration nahi, posting taale band.

## Gap asal code se verify

- `pipeline/checklist_ops.py:180` `channel_plan()` pacing hardcoded `{"ok": True, "score": 100, "warnings": []}` deta tha.
- Probe: `channel_plan("snap", "intezaar shayari")` bina shot list/media ke `pacing_plan score=100` aur dry-run pacing check PASS aaya.
- Asal analyzer `pipeline/pacing.py:analyze_pacing(shots, duration=None)` maujood hai, par checklist use bulata hi nahi tha.
- `pipeline/dry_run.py` pacing gayab ho toh check hi nahi banata tha; warnings malformed par surakshit jaanch nahi thi.

## Mercury rounds

- Round 1 low + max 65536, ek call: 19,457 token. Core disha sahi, chook pakdi — channel `ch1` invent, `ops_report` topics/results shape invent, history/ledger/approved/hook variable invent, `channel_plan` return pack galat, dry-run `pacing_pass` key invent, pytest, naya secret-regex system.
- Corrected round low + max 65536, ek call: 12,001 token, REJECT — asal `analyze_pacing` ko 4-shot/duration-field wale nakli analyzer se badal diya, `channel_plan` history ko shots bana diya, `ops_report` placeholders, nayi `checklist_ops()` function invent, imports galat.
- Final neeche wala draft Mercury ke core par Muse splice hai, asal file dobara padh kar. Jhootha Mercury-done nahi.

## Design

- `channel_plan(..., pacing_shots=None, pacing_duration=None)`: shots milein toh asal `analyze_pacing`; na milein toh `ok=False, score=None, status="NOT_VERIFIED"`.
- Malformed shots/duration/analyzer jawab fail-closed `status="ERROR"`, exception text leak nahi.
- Analyzer jawab sakht validate: ok asal bool, score finite 0..100 (bool nahi), warnings list-of-strings, ok=True par score kam se kam 70.
- `ops_report(..., pacing_shots_by_channel=None, pacing_duration_by_channel=None)`: per-channel asal shots; malformed mapping par har plan pacing ERROR, dusre hisse nahi girte.
- `dry_run`: pacing gayab/malformed/score None/69/warnings galat sab pacing check FAIL; sirf asal ok+score 70..100+warnings sahi par PASS.
- Backward compatible: nightly bina shots chalega, par pacing imaandari se NOT VERIFIED dikhega, fake 100 nahi.

## Patch — pipeline/checklist_ops.py

```diff
--- pipeline/checklist_ops.py	2026-12-15 05:59:20.463061588 +0000
+++ b/pipeline/checklist_ops.py	2026-12-15 07:45:20.449629047 +0000
@@ -31,6 +31,7 @@
     from pipeline.thumbnail_engine import thumbnail_html
     from pipeline.clip_engine import template_status as _clip_template_status
     from pipeline.analytics_api import winner_flop as _analytics_winner_flop
+    from pipeline.pacing import analyze_pacing
 except ImportError:
     from dry_run import run_dry_run
     from growth_pack import instagram_pack, youtube_pack
@@ -44,6 +45,7 @@
     from thumbnail_engine import thumbnail_html
     from clip_engine import template_status as _clip_template_status
     from analytics_api import winner_flop as _analytics_winner_flop
+    from pacing import analyze_pacing
 
 IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
 CHANNELS = ("snap", "ramtech", "editing")
@@ -107,8 +109,47 @@
     return True, dict(hook), ""
 
 
+_PACING_RULE = "har 2.5-4s visual change; pehla cut 3s ke andar"
+
+
+def _pacing_plan(pacing_shots, pacing_duration=None):
+    """Asal shot list par hi pacing score; bina shots NOT VERIFIED."""
+    if pacing_shots is None:
+        return {"ok": False, "score": None, "status": "NOT_VERIFIED",
+                "warnings": ["shot list nahi mili — pacing jaanch nahi hui"],
+                "rule": _PACING_RULE}
+    try:
+        result = analyze_pacing(pacing_shots, duration=pacing_duration)
+    except Exception:
+        return {"ok": False, "score": None, "status": "ERROR",
+                "warnings": ["pacing jaanch fail — shot list/duration theek karo"],
+                "rule": _PACING_RULE}
+    if not isinstance(result, dict):
+        return {"ok": False, "score": None, "status": "ERROR",
+                "warnings": ["pacing analyzer ka jawab malformed hai"],
+                "rule": _PACING_RULE}
+    score = result.get("score")
+    warnings = result.get("warnings")
+    valid = (type(result.get("ok")) is bool
+             and type(score) in (int, float)
+             and score == score and score not in (float("inf"), float("-inf"))
+             and 0 <= score <= 100
+             and isinstance(warnings, list)
+             and all(isinstance(w, str) for w in warnings)
+             and (result.get("ok") is not True or score >= 70))
+    if not valid:
+        return {"ok": False, "score": None, "status": "ERROR",
+                "warnings": ["pacing analyzer ka jawab malformed hai"],
+                "rule": _PACING_RULE}
+    pacing = dict(result)
+    pacing["status"] = "VERIFIED" if pacing["ok"] else "FAILED"
+    pacing["rule"] = _PACING_RULE
+    return pacing
+
+
 def channel_plan(channel, topic, history=None, human_entries=None,
-                 ledger_path=None, approved=False, hook=None):
+                 ledger_path=None, approved=False, hook=None,
+                 pacing_shots=None, pacing_duration=None):
     """Ek channel ka poora publish-ready plan (post nahi karta).
     hook diya ho toh wahi (nightly prompt wala) — dobara pick karne se
     prompt ka hook aur plan ka hook alag ho jata tha aur rotation
@@ -176,9 +217,8 @@
         layout = {"error": "layout malformed"}
     pack["layout"] = layout
 
-    # pacing
-    pacing = {"ok": True, "score": 100,
-              "warnings": [], "rule": "har 2.5-4s visual change; pehla cut 3s ke andar"}
+    # pacing — asal shot list bina score invent nahi hoga
+    pacing = _pacing_plan(pacing_shots, pacing_duration)
     pack["pacing"] = pacing
 
     # guardrail
@@ -536,7 +576,9 @@
 
 
 def ops_report(topics, analytics_rows=None, human_entries=None,
-               hooks=None, hook_histories=None, send_morning_alert=False):
+               hooks=None, hook_histories=None, send_morning_alert=False,
+               pacing_shots_by_channel=None,
+               pacing_duration_by_channel=None):
     """Build ops report. By default does NOT send morning alert
     (send_morning_alert=False) — safe side-effect default. topics
     non-dict -> safe; unknown channels ignored; malformed hooks/
@@ -567,12 +609,21 @@
         if ch not in topics:
             continue
         topic = topics[ch]
+        shots = (pacing_shots_by_channel.get(ch)
+                 if isinstance(pacing_shots_by_channel, Mapping)
+                 else "__malformed_pacing_mapping__"
+                 if pacing_shots_by_channel is not None else None)
+        duration = (pacing_duration_by_channel.get(ch)
+                    if isinstance(pacing_duration_by_channel, Mapping)
+                    else "__malformed_pacing_mapping__"
+                    if pacing_duration_by_channel is not None else None)
         plan = channel_plan(
             ch, topic,
             human_entries=human_entries,
             hook=hooks.get(ch),
             history=hook_histories.get(ch) if isinstance(
-                hook_histories.get(ch), (list, tuple)) else None)
+                hook_histories.get(ch), (list, tuple)) else None,
+            pacing_shots=shots, pacing_duration=duration)
         plans.append(plan)
     morning = morning_alert(plans) if send_morning_alert else {
         "ok": True, "sent": False, "count": sum(
```

## Patch — pipeline/dry_run.py

```diff
--- pipeline/dry_run.py	2026-12-15 05:57:33.672935151 +0000
+++ b/pipeline/dry_run.py	2026-12-15 07:45:20.450112651 +0000
@@ -282,12 +282,25 @@
             "IG par private reel nahi — container bana kar publish mat karo / test account")
 
     pacing = pack.get("pacing")
-    if pacing is not None:
-        if isinstance(pacing, dict):
-            add("pacing", pacing.get("ok") is True,
-                f"score {pacing.get('score')}; " + "; ".join(map(str, pacing.get("warnings", []))))
-        else:
-            add("pacing", False, "pacing dict nahi hai")
+    if pacing is None:
+        add("pacing", False, "pacing jaanch gayab hai — NOT VERIFIED")
+    elif isinstance(pacing, dict):
+        score = pacing.get("score")
+        warnings = pacing.get("warnings", [])
+        valid = (pacing.get("ok") is True
+                 and type(score) in (int, float)
+                 and score == score
+                 and score not in (float("inf"), float("-inf"))
+                 and 70 <= score <= 100
+                 and isinstance(warnings, list)
+                 and all(isinstance(w, str) for w in warnings))
+        detail_warnings = ("; ".join(warnings)
+                           if isinstance(warnings, list)
+                           and all(isinstance(w, str) for w in warnings)
+                           else "warnings malformed")
+        add("pacing", valid, f"score {score}; {detail_warnings}")
+    else:
+        add("pacing", False, "pacing dict nahi hai")
 
     layout = pack.get("layout")
     if layout is not None:
```

## Nayi test file — pipeline/tests/test_checklist_pacing_honesty.py

```python
"""Pacing fake-pass rok — bina shot list score 100 kabhi nahi."""
import os, socket, sys, unittest
from unittest.mock import patch
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import checklist_ops as ops
from dry_run import run_dry_run

GOOD=[{"start":i*3,"end":i*3+3,"visual":v} for i,v in enumerate("abcd")]
BAD=[{"start":i*3,"end":i*3+3,"visual":"a"} for i in range(4)]

def pacing_check(result):
    return next(c for c in result["checks"] if c["check"]=="pacing")

class PacingHonestyTest(unittest.TestCase):
    def test_bina_shots_not_verified(self):
        p=ops.channel_plan("snap","shayari intezaar")
        self.assertFalse(p["pacing_plan"]["ok"])
        self.assertIsNone(p["pacing_plan"]["score"])
        self.assertEqual(p["pacing_plan"]["status"],"NOT_VERIFIED")
        self.assertFalse(pacing_check(p["dry_run"])["ok"])

    def test_achhi_shots_asal_pass(self):
        p=ops.channel_plan("snap","shayari intezaar",pacing_shots=GOOD)
        self.assertTrue(p["pacing_plan"]["ok"])
        self.assertEqual(p["pacing_plan"]["score"],100)
        self.assertTrue(pacing_check(p["dry_run"])["ok"])

    def test_repeat_shots_fail(self):
        p=ops.channel_plan("editing","wedding",pacing_shots=BAD)
        self.assertFalse(p["pacing_plan"]["ok"])
        self.assertEqual(p["pacing_plan"]["status"],"FAILED")
        self.assertFalse(pacing_check(p["dry_run"])["ok"])

    def test_malformed_fail_closed(self):
        for shots,dur in [("bad",None),([{"start":"x","end":3}],None),(GOOD,-1),([],None)]:
            p=ops.channel_plan("ramtech","demo",pacing_shots=shots,pacing_duration=dur)
            self.assertFalse(p["pacing_plan"]["ok"])
            self.assertFalse(pacing_check(p["dry_run"])["ok"])

    def test_analyzer_malformed_fail_closed(self):
        with patch.object(ops,"analyze_pacing",return_value={"ok":True,"score":True,"warnings":[]}):
            p=ops.channel_plan("snap","x",pacing_shots=GOOD)
        self.assertFalse(p["pacing_plan"]["ok"])
        self.assertIsNone(p["pacing_plan"]["score"])

    def test_ops_report_per_channel(self):
        r=ops.ops_report({"snap":"a","ramtech":"b","editing":"c"},
                         pacing_shots_by_channel={"snap":GOOD,"editing":BAD})
        plans={p["channel"]:p for p in r["plans"]}
        self.assertTrue(plans["snap"]["pacing_plan"]["ok"])
        self.assertEqual(plans["ramtech"]["pacing_plan"]["status"],"NOT_VERIFIED")
        self.assertFalse(plans["editing"]["pacing_plan"]["ok"])

    def test_ops_report_malformed_mapping(self):
        r=ops.ops_report({"snap":"a","ramtech":"b"},pacing_shots_by_channel="bad")
        self.assertEqual(len(r["plans"]),2)
        self.assertTrue(all(not p["pacing_plan"]["ok"] for p in r["plans"]))

    def test_dry_run_missing_and_malformed(self):
        self.assertFalse(pacing_check(run_dry_run({"channel":"snap"}))["ok"])
        for pacing in [{"ok":True,"score":None,"warnings":[]},
                       {"ok":True,"score":100,"warnings":"bad"},
                       {"ok":True,"score":100,"warnings":[1]},
                       {"ok":True,"score":69,"warnings":[]}]:
            self.assertFalse(pacing_check(run_dry_run({"channel":"snap","pacing":pacing}))["ok"])

    def test_network_zero_pacing_hissa(self):
        with patch.object(socket,"socket",side_effect=AssertionError("network")):
            self.assertTrue(ops._pacing_plan(GOOD)["ok"])
            self.assertTrue(pacing_check(run_dry_run(
                {"channel":"snap","pacing":{"ok":True,"score":100,"warnings":[]}}))["ok"])

if __name__=="__main__":
    unittest.main()
```

## Jaanch sach

- `/tmp/pacing_probe` copy par splice karke offline chalaya: nayi test **9/9 PASS**, purani `test_checklist_ops.py` **5/5 PASS**.
- Network-zero probe pacing/dry-run hisse par socket guard ke saath PASS.
- Asal pipeline apply nahi; Phase 8 batch ke baad asal file dobara padh kar splice + poori suite lazmi.

## Apply-ready

Haan, draft ke roop mein shart ke saath: Phase 8 apply ke baad `checklist_ops.py`/`dry_run.py` dobara padho (parallel badlav ho sakta hai), patch lagao, nayi test jodo, `python3 pipeline/tests/test_checklist_pacing_honesty.py` + checklist/master/dry-run sambandhit suite chalao. Nightly asal shot list kahan se aayegi ye wiring alag kaam hai — tab tak NOT VERIFIED sahi vyavhaar hai, use pass mat banao.

## Rollback

Teen file ka patch ulta karo / test file hatao. Koi data/schema/posting badlav nahi.

## NOT VERIFIED

- Nightly/generation asal shot list supply nahi karta; wiring baaki.
- Asal reel par pacing score ki quality calibration is draft mein nahi.
- Poori suite apply ke baad hi chalegi; abhi sirf copy-probe saboot hai.

## Agla gap

Nightly/generation se asal shot list checklist tak pahunchana, ya agla untouched gap.
