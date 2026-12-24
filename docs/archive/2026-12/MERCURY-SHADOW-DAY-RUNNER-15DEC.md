# Mercury shadow day_runner wiring draft — 15 Dec 2026

## Gap (asal code se verify)
`pipeline/shadow_run.py` harness batch14 mein jud gaya, par caller
`day_runner` wiring nahi thi: nightly sirf metadata, verdict hamesha
NOT_EXECUTED. 7-din jaanch ko asal `state["generation_jobs"]` se
chalane ka raasta hi nahi tha.

## Mercury rounds (low, 65536, ek-ek call)
- Round1 12,471 token: chook — `generationJobs`/`weeklyPlan` invent
  state key (asal `generation_jobs`, weeklyPlan key hai hi nahi),
  slot counter har call par badhta tha (nondeterministic, apna test
  fail), purane posts ko blocked jhooth, `date.today()` local IST
  nahi, history fail chup-chaap.
- Corrected round 31,967 token REJECT: `shadow_runner` invent module
  import, tests chal hi nahi sake.
- Final neeche Muse splice hai, Mercury ka nahi — saaf likha hai.

## Draft module `pipeline/shadow_day_runner.py`
- `build_day_runner(state, start_date)`: generation_jobs map_job se,
  bina-job scheduled/approved post waiting, purana published ginati
  mein nahi, id dedupe, scheduleDate se din, bina-date deterministic
  slot, window-bahar bahar, baant ek baar lookup wahi.
- `run_shadow_plan(state, env, start_date)`: flag exact "1" bina
  NOT_EXECUTED, malformed FAIL/warning, history fail warning ke saath,
  posting_attempts 0, publishing_permission False.
- `owner_report_text(report)`: Hinglish saar.

## Test
/tmp copy splice, py_compile OK, probe **10/10 PASS** network guard
ke saath (flag off, khaali PASS nahi, malformed, deterministic date/
slot, dedupe, posted FAIL, owner text).

## Apply-ready?
Haan draft ke roop mein, shart ke saath: batch15 ke baad asal file
dobara padh kar splice + poori suite + nightly mein flag-OFF metadata
ki jagah run_shadow_plan jodna (flag ON par bhi posting nahi).
Asal 7-din run NOT EXECUTED; per-channel ginati owner faisla baaki.
Kuch post/deploy/push/network/secrets nahi, taale band.

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""shadow_day_runner.py — Phase 9 shadow harness ki caller wiring (draft).

state["generation_jobs"] (+ bina-job wale scheduled/approved posts) ko
7 din mein deterministic baant kar run_shadow ko deta hai. Asal
generation/posting/network/file/secret kuch nahi. Jo bana nahi woh
waiting hi rahega — nakli ready kabhi nahi. publishing_permission
hamesha False; flag SHADOW_RUN_ENABLED exact "1" bina NOT_EXECUTED.
"""
import datetime
import os
from collections.abc import Mapping

try:
    from .shadow_run import (run_shadow, map_job, history_from_state,
                             shadow_enabled)
    from .channel_manifest import ist_today
except ImportError:  # flat pipeline usage
    from shadow_run import (run_shadow, map_job, history_from_state,
                            shadow_enabled)
    from channel_manifest import ist_today

_POST_WAIT_STATUSES = {"scheduled", "approved", "queued", "ready"}


def _parse_date(value):
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    if isinstance(value, str):
        try:
            return datetime.date.fromisoformat(value.strip()[:10])
        except ValueError:
            return None
    return None


def _collect(state):
    """(jobs, bina-job posts) — id dedupe, malformed skip ginati ke saath."""
    jobs, skipped = [], 0
    raw = state.get("generation_jobs")
    for j in raw if isinstance(raw, list) else []:
        if isinstance(j, dict):
            jobs.append(j)
        else:
            skipped += 1
    job_post_ids = {str(j.get("post_id")) for j in jobs
                    if j.get("post_id") is not None}
    job_ids = {str(j.get("id")) for j in jobs if j.get("id") is not None}
    posts = []
    raw_posts = state.get("posts")
    for p in raw_posts if isinstance(raw_posts, list) else []:
        if not isinstance(p, dict):
            skipped += 1
            continue
        status = str(p.get("status") or "").strip().lower()
        if status not in _POST_WAIT_STATUSES:
            continue  # purana published/draft shadow ginati mein nahi
        pid = str(p.get("id")) if p.get("id") is not None else None
        if pid is not None and (pid in job_post_ids or pid in job_ids):
            continue  # job hi uski asal sthiti hai
        posts.append(p)
    return jobs, posts, skipped


def _post_item(post):
    return {"channel": post.get("channel"),
            "kind": "long_song" if str(post.get("kind") or "").strip().lower()
                    in ("long_song", "song_long", "song_long_yt") else "short",
            "status": "waiting",
            "script": post.get("script") if isinstance(
                post.get("script"), str) else "",
            "visual": post.get("visual") if isinstance(
                post.get("visual"), str) else "",
            "audio": post.get("audio") if isinstance(
                post.get("audio"), str) else "",
            "photo_shas": [], "media_sha": None, "quota_used": None}


def build_day_runner(state, start_date=None):
    """Deterministic day_runner: baant ek baar, lookup har call par wahi."""
    if not isinstance(state, Mapping):
        state = {}
    start = _parse_date(start_date) or ist_today()
    jobs, posts, _skipped = _collect(state)
    entries = [(j, map_job(j)) for j in jobs] + \
              [(p, _post_item(p)) for p in posts]
    buckets = [[] for _ in range(7)]
    slot = 0
    for raw, item in entries:
        d = _parse_date(raw.get("scheduleDate") or raw.get("date"))
        offset = (d - start).days if d is not None else None
        if offset is not None and 0 <= offset < 7:
            buckets[offset].append(item)
        elif offset is not None:
            continue  # 7-din window ke bahar — ginati mein nahi
        else:
            buckets[slot % 7].append(item)
            slot += 1

    def day_runner(i, iso_date):
        if isinstance(i, int) and not isinstance(i, bool) and 0 <= i < 7:
            return [dict(x) for x in buckets[i]]
        return []

    return day_runner


def run_shadow_plan(state, env=None, start_date=None):
    """Flag ON par hi 7-din jaanch; warna NOT_EXECUTED imaandari se."""
    if env is None:
        env = os.environ
    base = {"verdict": "NOT_EXECUTED", "days": [], "totals": {},
            "repeats": [], "problems": [], "warnings": [],
            "posting_attempts": 0, "publishing_permission": False}
    if not shadow_enabled(env):
        base["problems"] = ['SHADOW_RUN_ENABLED exact "1" nahi — '
                            "asal 7-din run NOT EXECUTED"]
        return base
    if not isinstance(state, Mapping):
        base["verdict"] = "FAIL"
        base["problems"] = ["state dict nahi — shadow jaanch nahi ho sakti"]
        return base
    start = _parse_date(start_date) or ist_today()
    warnings = []
    _jobs, _posts, skipped = _collect(state)
    if skipped:
        warnings.append(f"{skipped} malformed entry chhodi gayi")
    try:
        history = history_from_state(state)
    except Exception as e:  # noqa: BLE001
        history = []
        warnings.append("history nahi mili (%s) — history-repeat "
                        "jaanch kamzor hai" % type(e).__name__)
    report = run_shadow(7, build_day_runner(state, start), history=history,
                        env=env, state=state, start_date=start.isoformat())
    report["warnings"] = list(report.get("warnings") or []) + warnings
    report["publishing_permission"] = False
    report["posting_attempts"] = 0
    return report


def owner_report_text(report):
    if not isinstance(report, Mapping):
        return "Shadow report malformed — verdict NOT VERIFIED, kuch post nahi hua."
    verdict = report.get("verdict") or "NOT VERIFIED"
    totals = report.get("totals") if isinstance(
        report.get("totals"), Mapping) else {}
    lines = [f"7-din shadow jaanch: {verdict}",
             f"Short {totals.get('short', 0)}/20, long song "
             f"{totals.get('long_song', 0)}/1, repeat "
             f"{len(report.get('repeats') or [])}, posting 0."]
    for p in (report.get("problems") or [])[:5]:
        lines.append("Dikkat: " + str(p)[:200])
    lines.append("Kuch post nahi hua, taale band hain.")
    return "\n".join(lines)
```

## Probe
```python
import socket
socket.socket = lambda *a, **k: (_ for _ in ()).throw(AssertionError("network"))
from shadow_day_runner import build_day_runner, run_shadow_plan, owner_report_text
ON = {"SHADOW_RUN_ENABLED": "1"}
# flag off
r = run_shadow_plan({}, env={}); assert r["verdict"] == "NOT_EXECUTED" and not r["publishing_permission"]
# khaali state PASS nahi
r = run_shadow_plan({}, env=ON, start_date="2026-12-15"); assert r["verdict"] != "PASS", r
# malformed
r = run_shadow_plan("x", env=ON); assert r["verdict"] == "FAIL"
r = run_shadow_plan({"generation_jobs": [1, None], "posts": "x"}, env=ON, start_date="2026-12-15")
assert r["verdict"] != "PASS" and any("malformed" in w for w in r["warnings"]), r
# deterministic + date baant + window bahar
jobs = [{"id": str(i), "channel": "snap", "kind": "short", "generation_status": "queued",
         "scheduleDate": "2026-12-16", "script": f"s{i}", "visual": f"v{i}", "audio": f"a{i}"} for i in range(3)]
jobs.append({"id": "out", "channel": "snap", "kind": "short", "generation_status": "queued",
             "scheduleDate": "2027-01-01", "script": "x", "visual": "y", "audio": "z"})
dr = build_day_runner({"generation_jobs": jobs}, "2026-12-15")
assert len(dr(1, "2026-12-16")) == 3 and dr(1, "2026-12-16") == dr(1, "2026-12-16")
assert sum(len(dr(i, "")) for i in range(7)) == 3
# bina-date slot deterministic
dr2 = build_day_runner({"generation_jobs": [{"id": str(i), "channel": "snap", "kind": "short",
    "generation_status": "queued", "script": str(i)} for i in range(14)]}, "2026-12-15")
assert [len(dr2(i, "")) for i in range(7)] == [2]*7
assert dr2(0, "") == dr2(0, "")
# purana published post ginati mein nahi, scheduled bina-job waiting, job wala post dedupe
st = {"generation_jobs": [{"id": "j1", "post_id": "p1", "channel": "snap", "kind": "short",
        "generation_status": "done", "script": "s", "visual": "v", "audio": "a"}],
      "posts": [{"id": "p1", "channel": "snap", "status": "scheduled"},
                {"id": "p2", "channel": "snap", "status": "posted"},
                {"id": "p3", "channel": "ramtech", "status": "approved", "script": "t"}]}
dr3 = build_day_runner(st, "2026-12-15")
items = [x for i in range(7) for x in dr3(i, "")]
assert len(items) == 2, items
assert sorted(x["status"] for x in items) == ["ready", "waiting"]
# posted job FAIL (nakli chhupana nahi)
r = run_shadow_plan({"generation_jobs": [{"id": "j", "channel": "snap", "kind": "short",
    "generation_status": "posted", "script": "s", "visual": "v", "audio": "a"}]},
    env=ON, start_date="2026-12-15")
assert r["verdict"] == "FAIL" and r["posting_attempts"] == 0, r
# owner text
assert "kuch post nahi" in owner_report_text(r).lower()
assert "NOT VERIFIED" in owner_report_text(None)
print("PROBE 10/10 PASS")
```
