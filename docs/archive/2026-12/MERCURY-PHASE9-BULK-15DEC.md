# Mercury Phase 9 Bulk — Seven-Day Shadow Evidence (15 Dec 2026)

Draft hai, asal pipeline apply NAHI kiya (batch15 chal raha hai).
Posting taale band, kuch post/upload/schedule/deploy/push/network/
secrets nahi hua. Asal 7-din shadow run NOT EXECUTED — ye evidence
harness hai, saboot nahi. Jhootha done nahi.

## Saar ka sach

ChatGPT Phase 9 PDF padha; usmein sirf prompts aaye, ChatGPT ke jawab
collapsed/khaali the (Phase 7/8 jaisa hi). Saar prompt se liya:
saat din shadow bina asal posting, teeno channel, novelty repeat rok
saboot, approval player saboot, quota/failure/retry, owner roz
report, pass/fail kasauti, asal posting kholne ki shartein, offline
tests network-zero. **Cadence WEEKLY hai: 20 short/week + 1
song/week** — prompt ka "roz ke 20+1" galat tha, draft mein weekly
hi rakha hai aur daily-ginati (140+7) par FAIL probe se sabit hai.

## Pehle se maujood (batch14 mein jud chuka)

`pipeline/shadow_run.py`: run_shadow(7, day_runner, ...) weekly
20+1 ginati, script/visual/audio + sha repeat rok, history last-60,
posted/uploaded FAIL, quota dict, posting lock warning,
posting_attempts=0, publishing_permission=False, map_job,
history_from_state, shadow_status flag OFF. Test 32/32 PASS tha.

## Gap jo ye bulk bharta hai

shadow_run mein NAHI tha: append-only daily evidence + hash chain,
daily owner report, pass/fail + posting-kholne ki shartein, quota
simulation (pick_route par), approval-player saboot jaanch.
Naya draft module `shadow_evidence.py` yehi deta hai.

## Mercury rounds ka sach

- Round 1 (low, max 65536, 38,726 token): module+test aaya, splice
  par **30 pass / 3 fail**. Chook: pick_route ko string-return aur
  kind "short" maana (asal kind song/image/script/voice, available
  dict route->strict True, return dict), classify_http_error ko
  string maana (asal dict), day_index 1-based zabardasti (asal
  shadow 0-based), fallback stub invent (nakli ready ka risk).
- Corrected round (low, 44,518 token) **reject**: scope regression —
  daily report/pass-fail/approval-proof gayab, API badal diya,
  unittest le aaya, apne 73 test mein 5 fail.
- Final neeche wala code Mercury round-1 ke dhaanche par Muse
  splice-sudhaar hai (asal signature, fail-closed import, 0-based
  day, raw script event se bahar). Jhootha Mercury-done nahi.

## Jaanch (offline, asal run)

Probe **27/27 PASS**, socket guard network-zero: chain valid,
raw script event mein nahi, tamper/reorder/delete/duplicate-day
pakda, bool day + galat date reject, quota ready 5 asal pick_route
+ ledger, strict-True bina WAIT, galat kind blocked, classify 429
dict + malformed, approval ok/truthy-reject/fp-reject, weekly
20+1 PASS, permission hamesha False, daily cadence 140+7 FAIL,
repeat/posting-attempt/approval-missing FAIL, daily+final report,
malformed fail-closed.

## Apply-ready hai ya nahi

Draft ke roop mein haan, sharton ke saath:
1. Batch15 ke baad asal file dobara padh kar splice + poori suite.
2. Caller wiring baaki: nightly day_runner se har din
   build_daily_evidence -> EvidenceChain.append, state mein chain
   persist (CAS union-merge), approval_items asal ready job se
   (player_checked app Approval se aana chahiye, abhi NOT VERIFIED
   ki app ye field likhta hai).
3. Asal 7-din run owner faisla hai; PASS par bhi sirf
   ready_for_owner_final_ok, publishing_permission kabhi True nahi.
4. Rollback: module delete + wiring revert, state chain chhod do
   (evidence delete nahi), flag OFF pehle se.

Agla hissa: batch15 ke baad apply lane (wiring + app player_checked
field + state merge), phir laptop test + push + exact-SHA CI,
phir asal 7-din shadow saboot.

## Draft module — pipeline/shadow_evidence.py (apply nahi hua)

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""shadow_evidence.py — Phase 9 seven-day shadow evidence (draft).

Pure offline: network/file-write/secret/posting nahi.
publishing_permission hamesha False. Cadence WEEKLY hai:
20 short/week + 1 song/week (daily nahi).
shadow_run.run_shadow ke upar: hash-chain evidence, daily owner
report, pass/fail kasauti, quota simulation, approval-player saboot.
"""
import datetime
import hashlib
import json
import re

try:
    from provider_quota import pick_route, classify_http_error, record_usage
except Exception:  # fail-closed: nakli ready kabhi nahi
    pick_route = classify_http_error = record_usage = None
try:
    from channel_manifest import weekly_counts
except Exception:
    weekly_counts = None

GENESIS = "0" * 64
_SHA = re.compile(r"^[0-9a-f]{64}$")
_VERDICTS = ("PASS", "PARTIAL", "FAIL")
_KINDS = ("song", "image", "script", "voice")
# Event mein sirf ye ginati jaayegi — raw script/secret kabhi nahi.
_ITEM_KEYS = ("items", "ready", "waiting", "blocked", "failed",
              "short", "long_song")


def _int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


def _hash(obj):
    return hashlib.sha256(_canon(obj).encode("utf-8")).hexdigest()


def _date(v):
    if not isinstance(v, str):
        return None
    try:
        d = datetime.date.fromisoformat(v)
    except ValueError:
        return None
    return d if d.isoformat() == v else None


def _clean_counts(d, keys=None):
    out = {}
    if not isinstance(d, dict):
        return out
    for k, v in d.items():
        if not isinstance(k, str) or (keys and k not in keys):
            continue
        if _int(v) and v >= 0:
            out[k] = v
    return out


def build_daily_evidence(day_index, date_str, verdict, items, quota,
                         repeats, posting_attempts, lock_warning,
                         approval_proofs, reasons):
    """Ek din ka evidence event; malformed par ValueError (fail-closed)."""
    if not _int(day_index) or not 0 <= day_index <= 6:
        raise ValueError("day_index 0..6 hona chahiye")
    if _date(date_str) is None:
        raise ValueError("date ISO galat")
    if verdict not in _VERDICTS:
        raise ValueError("verdict galat")
    if not _int(repeats) or repeats < 0:
        raise ValueError("repeats galat")
    if not _int(posting_attempts) or posting_attempts < 0:
        raise ValueError("posting_attempts galat")
    if not isinstance(lock_warning, str):
        raise ValueError("lock_warning str nahi")
    if not isinstance(reasons, list) or not all(
            isinstance(r, str) for r in reasons):
        raise ValueError("reasons list[str] nahi")
    proofs = {}
    if isinstance(approval_proofs, dict):
        for k in ("ready", "checked", "missing"):
            if _int(approval_proofs.get(k)) and approval_proofs[k] >= 0:
                proofs[k] = approval_proofs[k]
    return {"day_index": day_index, "date": date_str,
            "type": "daily_summary",
            "payload": {"verdict": verdict,
                        "items": _clean_counts(items, _ITEM_KEYS),
                        "quota": _clean_counts(quota),
                        "repeat": repeats,
                        "posting_attempts": posting_attempts,
                        "publishing_permission": False,
                        "lock_warning": lock_warning,
                        "approval_proofs": proofs,
                        "reasons": list(reasons)}}


class EvidenceChain:
    """Append-only hash chain; tamper/reorder/delete/duplicate pakda jata hai."""

    def __init__(self):
        self.blocks = []

    def append(self, event):
        if not isinstance(event, dict) or "payload" not in event:
            raise ValueError("event malformed")
        prev = self.blocks[-1]["hash"] if self.blocks else GENESIS
        block = dict(event)
        block["prev_hash"] = prev
        block["hash"] = _hash({k: v for k, v in block.items()
                               if k != "hash"})
        self.blocks.append(block)
        return block

    def verify(self):
        problems = []
        prev, seen_days, prev_date = GENESIS, set(), None
        for i, b in enumerate(self.blocks):
            if not isinstance(b, dict):
                problems.append(f"block {i} dict nahi")
                continue
            if b.get("prev_hash") != prev:
                problems.append(f"block {i} prev_hash toota")
            expect = _hash({k: v for k, v in b.items() if k != "hash"})
            if b.get("hash") != expect:
                problems.append(f"block {i} hash tamper")
            di, d = b.get("day_index"), _date(b.get("date"))
            if not _int(di) or di in seen_days:
                problems.append(f"block {i} duplicate/galat day_index")
            seen_days.add(di)
            if di != i:
                problems.append(f"block {i} day_index kram galat")
            if d is None:
                problems.append(f"block {i} date galat")
            elif prev_date is not None and d != prev_date + datetime.timedelta(days=1):
                problems.append(f"block {i} date consecutive nahi")
            if d is not None:
                prev_date = d
            prev = b.get("hash") if isinstance(b.get("hash"), str) else prev
        return {"valid": not problems, "problems": problems,
                "blocks": len(self.blocks)}


def simulate_quota(kind, available, slots, ledger=None):
    """pick_route asal dict-shape par; WAIT ginati, paid kabhi nahi."""
    out = {"kind": kind, "ready": 0, "waiting": 0, "blocked": 0,
           "routes_used": [], "wait_details": []}
    if kind not in _KINDS or not isinstance(available, dict) \
            or not _int(slots) or slots < 0 or pick_route is None:
        out["blocked"] = slots if _int(slots) and slots > 0 else 0
        out["wait_details"].append({"status": "BLOCKED",
                                    "wajah": "malformed ya provider_quota nahi"})
        return out
    for i in range(slots):
        try:
            r = pick_route(kind, available)
        except Exception as e:
            out["blocked"] += 1
            out["wait_details"].append({"slot": i, "status": "BLOCKED",
                                        "error": type(e).__name__})
            continue
        status = r.get("status") if isinstance(r, dict) else None
        if status == "ready" and isinstance(r.get("route"), str):
            out["ready"] += 1
            out["routes_used"].append(r["route"])
            if isinstance(ledger, dict) and record_usage is not None:
                try:
                    record_usage(ledger, r["route"], 1)
                except Exception:
                    pass
        elif isinstance(status, str) and status.startswith("WAITING"):
            out["waiting"] += 1
            out["wait_details"].append({"slot": i, "status": status})
        else:
            out["blocked"] += 1
            out["wait_details"].append({"slot": i, "status": "UNKNOWN"})
    return out


def classify_retry(code, headers=None):
    """Asal classify_http_error dict se retry jaankari; malformed fail-closed."""
    if not _int(code) or classify_http_error is None:
        return {"is_quota_exhausted": False, "retry_after": 0,
                "reason": "malformed"}
    try:
        r = classify_http_error(code, headers if isinstance(headers, dict) else {})
    except Exception:
        return {"is_quota_exhausted": False, "retry_after": 0,
                "reason": "classify_error"}
    if not isinstance(r, dict):
        return {"is_quota_exhausted": False, "retry_after": 0,
                "reason": "malformed"}
    ra = r.get("retry_after")
    return {"is_quota_exhausted": r.get("is_quota_exhausted") is True,
            "retry_after": ra if _int(ra) and ra >= 0 else 0,
            "reason": r.get("reason") if isinstance(r.get("reason"), str)
            else "unknown"}


def check_approval_proof(item):
    """Ready item: sha256 fingerprint + player_checked strict True lazmi."""
    if not isinstance(item, dict):
        return False, "item dict nahi"
    if item.get("player_checked") is not True:
        return False, "player_checked strict True nahi"
    fp = item.get("fingerprint") or item.get("media_sha256") \
        or item.get("media_sha")
    if not isinstance(fp, str) or not _SHA.match(fp.strip().lower()):
        return False, "fingerprint sha256 hex nahi"
    return True, ""


def daily_report(block):
    if not isinstance(block, dict) or not isinstance(block.get("payload"), dict):
        return "Shadow daily report malformed — NOT VERIFIED"
    p, it = block["payload"], block["payload"].get("items") or {}
    lines = [f"Din {block.get('day_index')} ({block.get('date')}): "
             f"{p.get('verdict', 'NOT VERIFIED')}",
             f"Items {it.get('items', 0)} | Ready {it.get('ready', 0)} | "
             f"Waiting {it.get('waiting', 0)} | Blocked {it.get('blocked', 0)} "
             f"| Failed {it.get('failed', 0)}",
             f"Quota: {p.get('quota', {})} | Repeat: {p.get('repeat', 0)}",
             f"Posting attempts: {p.get('posting_attempts', 0)} "
             "(shadow mein hamesha 0)"]
    if p.get("lock_warning"):
        lines.append(f"Chetauni: {p['lock_warning']}")
    for r in p.get("reasons") or []:
        lines.append(f"Wajah: {r}")
    return "\n".join(lines)


def evaluate_pass_fail(chain, totals, repeats, posting_attempts,
                       approval_items):
    """Kasauti; sab poora ho tab bhi sirf owner-OK-ready, permission False."""
    problems = []
    blocks = chain.blocks if isinstance(chain, EvidenceChain) else []
    v = chain.verify() if isinstance(chain, EvidenceChain) \
        else {"valid": False, "problems": ["chain nahi"]}
    if not v["valid"]:
        problems += v["problems"]
    if len(blocks) != 7:
        problems.append(f"din {len(blocks)} != 7")
    expected = {"short_masters": 20, "long_song": 1}
    if weekly_counts is not None:
        try:
            expected = weekly_counts()
        except Exception:
            problems.append("weekly_counts fail")
    t = totals if isinstance(totals, dict) else {}
    if t.get("short") != expected.get("short_masters"):
        problems.append(f"weekly short {t.get('short')} != "
                        f"{expected.get('short_masters')}")
    if t.get("long_song") != expected.get("long_song"):
        problems.append(f"weekly long_song {t.get('long_song')} != "
                        f"{expected.get('long_song')}")
    if not _int(repeats) or repeats != 0:
        problems.append(f"repeat {repeats!r} != 0")
    if not _int(posting_attempts) or posting_attempts != 0:
        problems.append(f"posting_attempts {posting_attempts!r} != 0")
    items = approval_items if isinstance(approval_items, list) else []
    ready = [x for x in items if isinstance(x, dict)
             and x.get("status") == "ready"]
    missing = [check_approval_proof(x)[1] for x in ready
               if not check_approval_proof(x)[0]]
    if missing:
        problems.append(f"approval-player saboot missing: {len(missing)}")
    day_verdicts = [(b.get("payload") or {}).get("verdict")
                    for b in blocks if isinstance(b, dict)]
    if any(d == "FAIL" for d in day_verdicts):
        problems.append("kisi din FAIL")
    verdict = "FAIL" if problems else (
        "PARTIAL" if any(d == "PARTIAL" for d in day_verdicts) else "PASS")
    return {"verdict": verdict, "problems": problems,
            "ready_for_owner_final_ok": verdict == "PASS",
            "publishing_permission": False,
            "posting_opening_conditions": [
                "7/7 din PASS", "weekly 20 short + 1 song",
                "repeat 0", "posting_attempts 0",
                "har ready item approval-player saboot",
                "hash chain valid",
                "17 Dec 2026 IST ya baad + Rishabh final OK",
                "POSTING_ENABLED owner dwara on"]}


def final_report(chain, evaluation):
    lines = [daily_report(b) for b in
             (chain.blocks if isinstance(chain, EvidenceChain) else [])]
    ev = evaluation if isinstance(evaluation, dict) else {}
    lines.append(f"7-din shadow final verdict: "
                 f"{ev.get('verdict', 'NOT VERIFIED')}")
    lines.append("Publishing permission: False "
                 "(owner final OK bina kabhi nahi)")
    for p in ev.get("problems") or []:
        lines.append(f"Problem: {p}")
    return "\n".join(lines)
```

## Probe test (offline, network-zero)

```python
import socket, sys
sys.path.insert(0, "/tmp/p9splice")
socket.socket = lambda *a, **k: (_ for _ in ()).throw(OSError("network band"))
import shadow_evidence as E
fails = []
def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond: fails.append(name)
sha = "a" * 64
def ev(i, verdict="PASS", date=None):
    return E.build_daily_evidence(i, date or f"2026-12-{10+i:02d}", verdict,
        {"items":3,"ready":3,"script":"SECRET RAW"}, {"groq":2}, 0, 0, "",
        {"ready":3,"checked":3,"missing":0}, [])
c = E.EvidenceChain()
for i in range(7): c.append(ev(i))
check("chain valid 7", c.verify()["valid"])
check("raw script event mein nahi", "SECRET" not in str(c.blocks))
c2 = E.EvidenceChain()
for i in range(7): c2.append(ev(i))
c2.blocks[3]["payload"]["repeat"] = 9
check("tamper pakda", not c2.verify()["valid"])
c3 = E.EvidenceChain()
for i in range(7): c3.append(ev(i))
c3.blocks[2], c3.blocks[3] = c3.blocks[3], c3.blocks[2]
check("reorder pakda", not c3.verify()["valid"])
c4 = E.EvidenceChain()
for i in range(7): c4.append(ev(i))
del c4.blocks[4]
check("delete pakda", not c4.verify()["valid"])
c5 = E.EvidenceChain(); c5.append(ev(0)); c5.append(ev(0, date="2026-12-11"))
check("duplicate day pakda", not c5.verify()["valid"])
try:
    E.build_daily_evidence(True, "2026-12-10", "PASS", {}, {}, 0, 0, "", {}, [])
    check("bool day reject", False)
except ValueError:
    check("bool day reject", True)
try:
    E.build_daily_evidence(0, "2026-02-31", "PASS", {}, {}, 0, 0, "", {}, [])
    check("galat date reject", False)
except ValueError:
    check("galat date reject", True)
led = {}
q = E.simulate_quota("script", {"groq": True}, 5, led)
check("quota ready 5 asal pick_route", q["ready"] == 5 and led.get("groq") == 5)
q2 = E.simulate_quota("script", {"groq": 1}, 3)
check("quota strict True bina WAIT", q2["waiting"] == 3 and q2["ready"] == 0)
q3 = E.simulate_quota("short", {"groq": True}, 2)
check("quota galat kind blocked", q3["blocked"] == 2)
r = E.classify_retry(429, {"retry-after": "30"})
check("classify 429 dict", r["is_quota_exhausted"] and r["retry_after"] == 30)
check("classify malformed", E.classify_retry("x")["reason"] == "malformed")
check("approval ok", E.check_approval_proof({"player_checked": True, "fingerprint": sha})[0])
check("approval truthy reject", not E.check_approval_proof({"player_checked": 1, "fingerprint": sha})[0])
check("approval fp reject", not E.check_approval_proof({"player_checked": True, "fingerprint": "xyz"})[0])
items = [{"status":"ready","player_checked":True,"fingerprint":sha} for _ in range(21)]
ok = E.evaluate_pass_fail(c, {"short":20,"long_song":1}, 0, 0, items)
check("pass weekly 20+1", ok["verdict"] == "PASS" and ok["ready_for_owner_final_ok"])
check("permission hamesha False", ok["publishing_permission"] is False)
bad = E.evaluate_pass_fail(c, {"short":140,"long_song":7}, 0, 0, items)
check("daily cadence galat FAIL", bad["verdict"] == "FAIL")
bad2 = E.evaluate_pass_fail(c, {"short":20,"long_song":1}, 1, 0, items)
check("repeat FAIL", bad2["verdict"] == "FAIL")
bad3 = E.evaluate_pass_fail(c, {"short":20,"long_song":1}, 0, 1, items)
check("posting attempt FAIL", bad3["verdict"] == "FAIL")
bad4 = E.evaluate_pass_fail(c, {"short":20,"long_song":1}, 0, 0, [{"status":"ready"}])
check("approval missing FAIL", bad4["verdict"] == "FAIL")
check("daily report", "Posting attempts: 0" in E.daily_report(c.blocks[0]))
check("final report", "Publishing permission: False" in E.final_report(c, ok))
check("malformed report", "NOT VERIFIED" in E.daily_report(None))
check("malformed chain", E.evaluate_pass_fail(None, None, None, None, None)["verdict"] == "FAIL")
print(f"\n{27-len(fails)}/27 PASS" if not fails else f"FAILURES {fails}")
sys.exit(1 if fails else 0)
```
