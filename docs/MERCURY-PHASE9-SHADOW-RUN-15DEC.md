# Mercury Phase 9 Shadow-Run Harness Draft (15 Dec 2026)

Draft hai, asal pipeline apply NAHI kiya (Phase 5 apply batch chal raha hai). Kuch post/upload/schedule/deploy/push/network nahi hua, posting taale band.

## Gap (verify kiya)
Phase 9 seven-day shadow run ka koi harness/module/test repo mein nahi tha (shadow_run naam ki koi file nahi, grep confirm). Bina iske "7 din system khud chala" ka saboot kabhi ban hi nahi sakta — 20 short + 1 long ginati, repeat rok (script/visual/audio/photo), lock band, quota, failed/blocked hisaab ek jagah jaanchne wala kuch nahi tha.

## Mercury rounds (kul ~55,342 token)
- Round 1 (32,015 token) length par khaali. Round 2 (16,310) bhi length-khaali.
- Round 3 (7,019) code aaya par chook asal code se pakdi: `weekly_counts` function ko call hi nahi kiya (`kind not in weekly_counts` crash), quota_used ko int maana (asal dict hai), script/visual/audio repeat jaanch gayab, lock ke liye invent `env.get("lock")` (asal `posting_allowed` bulaya hi nahi), date object diya ISO string ki jagah, report days int, uploaded status gayab, unhashable channel/sha par crash.
- Corrected round (32,002) length-khaali. Final code Mercury ke dhaanche par Muse splice hai, saari chook sudhaari.

## Jaanch (offline, asal run, network guard ke saath)
Probe **18/18 PASS**: perfect 7-din (20 short+1 long) PASS posting_attempts=0, 6-din FAIL, canonical repeat script FAIL, repeat photo sha FAIL, history repeat FAIL, history ke andar ka purana duplicate PASS (sirf naya takraav FAIL), posted FAIL, khaali script FAIL, unhashable channel/malformed FAIL bina crash, runner crash FAIL baaki din chale, failed item PARTIAL (PASS nahi), quota negative/bool FAIL, lock khula (POSTING_ENABLED=true+finalOk, 17 Dec) 7 warning phir bhi PASS aur posting 0, lock band par warning nahi, report text, quota jod 21.

## Apply-ready hai ya nahi — shart ke saath haan, draft ke roop mein
- Caller wiring implemented nahi: nightly ko 7 din day_runner ke roop mein chalana, asal items ko is shape (channel/kind/script/visual/audio/photo_shas/media_sha/status/quota_used) mein map karna, history last-60 novelty ledger se bharna — ye apply batch ka kaam hai.
- Asal 7-din shadow run NOT EXECUTED; ye harness hai, saboot nahi. PASS tabhi maana jayega jab asal nightly 7 din isse guzre.
- Per-channel baant (snap 8/ramtech 6/editing 6) abhi jaanchi nahi — sirf kul 20+1; FrameWala/RamTech 6-total vs 6-per-platform owner faisla baaki hai isliye per-channel sakht ginati jaan-boojh kar nahi lagayi.

## shadow_run.py (splice-sudhaara draft)
```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""shadow_run.py — Phase 9 seven-day shadow jaanch (DRAFT).
Pure offline: network/file/secret nahi, posting kabhi nahi.
day_runner injected hai; ye module sirf ginati/repeat/lock jaanchta hai.
"""
import datetime
from channel_manifest import weekly_counts, posting_allowed, CHANNELS

_KINDS = ("short", "long_song")
_STATUSES = ("ready", "waiting", "blocked", "failed")


def _canon(v):
    if not isinstance(v, str):
        return ""
    return " ".join(v.lower().split())


def _item_keys(item):
    """(script, visual, audio, shas list) canonical; malformed par khaali."""
    if not isinstance(item, dict):
        return "", "", "", []
    shas = []
    ps = item.get("photo_shas")
    if isinstance(ps, list):
        shas += [s for s in ps if isinstance(s, str) and s.strip()]
    ms = item.get("media_sha")
    if isinstance(ms, str) and ms.strip():
        shas.append(ms)
    return (_canon(item.get("script")), _canon(item.get("visual")),
            _canon(item.get("audio")), shas)


def run_shadow(days, day_runner, history=None, env=None, state=None,
               start_date=None):
    problems, warnings, repeats = [], [], []
    per_day = []
    totals = {"short": 0, "long_song": 0, "channels": {}, "status": {},
              "quota": {}}
    partial = False

    def fail(msg):
        if msg not in problems:
            problems.append(msg)

    if days != 7 or isinstance(days, bool):
        return {"verdict": "FAIL", "days": [], "totals": totals,
                "repeats": [], "problems": ["shadow run exactly 7 din ka hona chahiye"],
                "warnings": [], "posting_attempts": 0}
    if not callable(day_runner):
        return {"verdict": "FAIL", "days": [], "totals": totals,
                "repeats": [], "problems": ["day_runner callable nahi"],
                "warnings": [], "posting_attempts": 0}
    if isinstance(start_date, str):
        try:
            start = datetime.date.fromisoformat(start_date)
        except ValueError:
            start = None
    elif isinstance(start_date, datetime.date):
        start = start_date
    elif start_date is None:
        start = datetime.date.today()
    else:
        start = None
    if start is None:
        return {"verdict": "FAIL", "days": [], "totals": totals,
                "repeats": [], "problems": ["start_date galat"],
                "warnings": [], "posting_attempts": 0}

    # History seed: sirf naye item ka takraav FAIL, history ke andar ka nahi.
    seen = {"script": {}, "visual": {}, "audio": {}, "sha": {}}
    if history is not None and not isinstance(history, list):
        fail("history list nahi")
        history = []
    for h in (history or []):
        s, v, a, shas = _item_keys(h)
        for name, val in (("script", s), ("visual", v), ("audio", a)):
            if val:
                seen[name].setdefault(val, "history")
        for sha in shas:
            seen["sha"].setdefault(sha, "history")

    for i in range(7):
        day = start + datetime.timedelta(days=i)
        iso = day.isoformat()
        summary = {"day": i, "date": iso, "items": 0, "ready": 0}
        try:
            allowed, wajah = posting_allowed(day, env or {}, state or {})
        except Exception:
            allowed, wajah = False, "posting_allowed jaanch fail"
        if allowed:
            warnings.append(f"{iso}: posting lock khula mila ({wajah}) — shadow phir bhi post nahi karega")
        try:
            items = day_runner(i, iso)
        except Exception as e:
            fail(f"din {i} ({iso}) day_runner crash: {type(e).__name__}")
            per_day.append(summary)
            continue
        if not isinstance(items, list):
            fail(f"din {i} ({iso}) items list nahi")
            per_day.append(summary)
            continue
        summary["items"] = len(items)
        for item in items:
            if not isinstance(item, dict):
                fail(f"din {i}: item dict nahi")
                continue
            ch = item.get("channel")
            if not isinstance(ch, str) or ch not in CHANNELS:
                fail(f"din {i}: unknown channel {ch!r}")
                continue
            kind = item.get("kind")
            if kind not in _KINDS:
                fail(f"din {i}: unknown kind {kind!r}")
                continue
            status = item.get("status")
            if status in ("posted", "uploaded"):
                fail(f"din {i}: shadow mein {status} status — posting band honi chahiye thi")
                continue
            if status not in _STATUSES:
                fail(f"din {i}: unknown status {status!r}")
                continue
            totals[kind] += 1
            totals["channels"][ch] = totals["channels"].get(ch, 0) + 1
            totals["status"][status] = totals["status"].get(status, 0) + 1
            if status == "ready":
                summary["ready"] += 1
            if status in ("failed", "blocked"):
                partial = True
            s, v, a, shas = _item_keys(item)
            for name, val in (("script", s), ("visual", v), ("audio", a)):
                if not val:
                    fail(f"din {i}: {ch}/{kind} khaali {name}")
                elif val in seen[name]:
                    repeats.append(f"{name} repeat din {i} {ch} (pehle: {seen[name][val]})")
                else:
                    seen[name][val] = f"din {i} {ch}"
            ps = item.get("photo_shas")
            if ps is not None and not isinstance(ps, list):
                fail(f"din {i}: {ch} photo_shas list nahi")
            if isinstance(ps, list) and any(not isinstance(x, str) for x in ps):
                fail(f"din {i}: {ch} photo_shas mein non-str")
            ms = item.get("media_sha")
            if ms is not None and not isinstance(ms, str):
                fail(f"din {i}: {ch} media_sha str nahi")
            for sha in shas:
                if sha in seen["sha"]:
                    repeats.append(f"sha repeat din {i} {ch}: {sha[:12]} (pehle: {seen['sha'][sha]})")
                else:
                    seen["sha"][sha] = f"din {i} {ch}"
            quota = item.get("quota_used")
            if quota is not None:
                if not isinstance(quota, dict):
                    fail(f"din {i}: {ch} quota_used dict nahi")
                else:
                    for prov, val in quota.items():
                        if isinstance(val, bool) or not isinstance(val, int) or val < 0:
                            fail(f"din {i}: {ch} quota {prov!r} galat {val!r}")
                        else:
                            totals["quota"][prov] = totals["quota"].get(prov, 0) + val
        per_day.append(summary)

    expected = weekly_counts()
    if totals["short"] != expected.get("short_masters"):
        fail(f"short ginati {totals['short']} != manifest {expected.get('short_masters')}")
    if totals["long_song"] != expected.get("long_song"):
        fail(f"long_song ginati {totals['long_song']} != manifest {expected.get('long_song')}")
    if repeats:
        fail(f"repeat mila: {len(repeats)}")
    verdict = "FAIL" if problems else ("PARTIAL" if partial else "PASS")
    return {"verdict": verdict, "days": per_day, "totals": totals,
            "repeats": repeats, "problems": problems,
            "warnings": warnings, "posting_attempts": 0}


def shadow_report_text(report):
    if not isinstance(report, dict):
        return "Shadow report malformed — verdict NOT VERIFIED"
    t = report.get("totals") or {}
    lines = [f"7-din shadow verdict: {report.get('verdict', 'NOT VERIFIED')}",
             f"Short {t.get('short', 0)} / Long song {t.get('long_song', 0)}",
             f"Channel ginati: {t.get('channels', {})}",
             f"Status: {t.get('status', {})}  Quota: {t.get('quota', {})}",
             f"Posting attempts: {report.get('posting_attempts', 0)} (shadow mein hamesha 0)"]
    for p in report.get("problems") or []:
        lines.append(f"Problem: {p}")
    for r in report.get("repeats") or []:
        lines.append(f"Repeat: {r}")
    for w in report.get("warnings") or []:
        lines.append(f"Chetauni: {w}")
    return "\n".join(lines)
```

## Probe (offline)
```python
import sys, socket
sys.path.insert(0, "/home/hatch/workspace/management_app/pipeline")
sys.path.insert(0, "/tmp/shadow_probe")
socket.socket.connect = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("network band"))
from shadow_run import run_shadow, shadow_report_text

def mk(n, ch="snap", kind="short", status="ready"):
    return {"channel": ch, "kind": kind, "script": f"script {n}",
            "visual": f"visual {n}", "audio": f"audio {n}",
            "photo_shas": [f"p{n:063d}"], "media_sha": f"m{n:063d}",
            "status": status, "quota_used": {"groq": 1}}

def perfect(i, iso):
    # 20 short + 1 long, 7 din mein baant kar
    plan = {0: [mk(0), mk(1, "ramtech"), mk(2, "editing")],
            1: [mk(3), mk(4, "ramtech"), mk(5, "editing")],
            2: [mk(6), mk(7, "ramtech"), mk(8, "editing")],
            3: [mk(9), mk(10, "ramtech"), mk(11, "editing")],
            4: [mk(12), mk(13, "ramtech"), mk(14, "editing")],
            5: [mk(15), mk(16, "ramtech"), mk(17, "editing")],
            6: [mk(18), mk(19, "editing"), mk(20, "snap", "long_song")]}
    return plan[i]

ok = fail = 0
def check(name, cond):
    global ok, fail
    if cond: ok += 1; print("PASS", name)
    else: fail += 1; print("FAIL", name)

r = run_shadow(7, perfect, start_date="2026-12-17")
check("perfect PASS", r["verdict"] == "PASS" and r["totals"]["short"] == 20 and r["totals"]["long_song"] == 1 and r["posting_attempts"] == 0)
check("6 din FAIL", run_shadow(6, perfect)["verdict"] == "FAIL")
def rep_script(i, iso):
    items = perfect(i, iso)
    if i == 6: items[0] = dict(items[0], script="  SCRIPT   0 ")
    return items
check("repeat script canonical FAIL", run_shadow(7, rep_script, start_date="2026-12-17")["verdict"] == "FAIL")
def rep_photo(i, iso):
    items = perfect(i, iso)
    if i == 6: items[0] = dict(items[0], photo_shas=[f"p{0:063d}"])
    return items
check("repeat photo sha FAIL", run_shadow(7, rep_photo, start_date="2026-12-17")["verdict"] == "FAIL")
check("history repeat FAIL", run_shadow(7, perfect, history=[mk(0)], start_date="2026-12-17")["verdict"] == "FAIL")
check("history internal dup PASS", run_shadow(7, perfect, history=[mk(99), mk(99)], start_date="2026-12-17")["verdict"] == "PASS")
def posted(i, iso):
    items = perfect(i, iso)
    if i == 0: items[0] = dict(items[0], status="posted")
    return items
check("posted FAIL", run_shadow(7, posted, start_date="2026-12-17")["verdict"] == "FAIL")
def empty(i, iso):
    items = perfect(i, iso)
    if i == 0: items[0] = dict(items[0], script="  ")
    return items
check("khaali script FAIL", run_shadow(7, empty, start_date="2026-12-17")["verdict"] == "FAIL")
def unknown(i, iso):
    items = perfect(i, iso)
    if i == 0: items[0] = dict(items[0], channel=["snap"])
    return items
check("unknown/unhashable channel FAIL no crash", run_shadow(7, unknown, start_date="2026-12-17")["verdict"] == "FAIL")
def malformed(i, iso):
    items = perfect(i, iso)
    if i == 0: items[0] = "bakwaas"
    return items
check("malformed FAIL no crash", run_shadow(7, malformed, start_date="2026-12-17")["verdict"] == "FAIL")
def crash(i, iso):
    if i == 3: raise RuntimeError("boom")
    return perfect(i, iso)
check("runner crash FAIL baaki din", run_shadow(7, crash, start_date="2026-12-17")["verdict"] == "FAIL")
def failed_item(i, iso):
    items = perfect(i, iso)
    if i == 0: items[0] = dict(items[0], status="failed")
    return items
check("failed item PARTIAL", run_shadow(7, failed_item, start_date="2026-12-17")["verdict"] == "PARTIAL")
def badquota(i, iso):
    items = perfect(i, iso)
    if i == 0: items[0] = dict(items[0], quota_used={"groq": -1})
    return items
check("quota negative FAIL", run_shadow(7, badquota, start_date="2026-12-17")["verdict"] == "FAIL")
def boolquota(i, iso):
    items = perfect(i, iso)
    if i == 0: items[0] = dict(items[0], quota_used={"groq": True})
    return items
check("quota bool FAIL", run_shadow(7, boolquota, start_date="2026-12-17")["verdict"] == "FAIL")
r2 = run_shadow(7, perfect, env={"POSTING_ENABLED": "true"}, state={"postingFinalOk": True}, start_date="2026-12-17")
check("lock khula warning, PASS phir bhi, posting 0", r2["verdict"] == "PASS" and len(r2["warnings"]) == 7 and r2["posting_attempts"] == 0)
r3 = run_shadow(7, perfect, env={"POSTING_ENABLED": "false"}, state={}, start_date="2026-12-10")
check("lock band warning nahi", r3["warnings"] == [])
check("report text verdict", "PASS" in shadow_report_text(r) and "NOT VERIFIED" in shadow_report_text(None))
check("quota jod", r["totals"]["quota"] == {"groq": 21})
print(f"{ok}/{ok+fail} PASS")
sys.exit(1 if fail else 0)
```
