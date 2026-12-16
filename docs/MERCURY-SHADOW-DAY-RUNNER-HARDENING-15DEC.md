# MERCURY SHADOW-DAY-RUNNER HARDENING — 15 Dec 2026 (DRAFT, apply nahi)

## Gap (probe se sabit, repeat nahi)
`pipeline/shadow_day_runner.py` par dedicated semantic hardening draft pehle nahi tha (sirf wiring draft tha). Muse probe asal code par:
- **CRITICAL fake PASS:** 21 generation_jobs, sabka `id="SAME-ID"`, `post_id="SAME-POST"`, sirf script/visual/audio/sha alag → `run_shadow_plan` verdict **PASS**, totals short 20 + long_song 1. Ek hi asal item duplicate karke 7-din shadow PASS ban jata tha. Duplicate posts (same id) bhi baar-baar gine jate the.
- Garbage `scheduleDate` wale job round-robin 7 din mein baant diye jate the — malformed date wala item window mein ghus jata tha.
- `_parse_date("2026-12-15junk")` / `"2026-12-15T25:00"` slice(10) se valid date maan leta tha.
- `day_runner(i, iso_date)` iso_date ignore karta tha; shallow copy se `photo_shas` list shared thi.
- `owner_report_text`: verdict newline injection as-is, totals bool `True`, repeats string "abc" = 3.
- `_post_item` quota_used `{"groq": -5, "x": True}` as-is aage; garbage start_date chup-chaap aaj.

## Mercury rounds
Low, max 65536, ek call: **39,030 token** (prompt 4,082 + completion 34,948), finish stop, output 21,528 chars. R1 hi sahi nikla, corrected round nahi laga.

## Jaanch (offline /tmp overlay, network-zero, asal pipeline untouched)
- Naya test **14/14 PASS**, maujooda `test_shadow_day_runner_15dec` **1/1 PASS** (kul 15/15).
- Muse probe dobara: duplicate-id fake PASS ab **FAIL** (totals short 1), asal alag-id 20+1 **PASS barkarar**, bina-id item ginati se bahar FAIL, malformed date None, owner-report injection NOT VERIFIED/0, quota sanitize `{"y": 3}`.
- Apply lane note: duplicate warning har duplicate par ek line aati hai (20 duplicate = 20 line) aur malformed ginati mein bhi judti hai — apply par warning cap/summary karna, code ka faisla nahi badalna.
- Bina-id faisla: item ginati se **bahar** (fake PASS rokna sabse upar). Asal generation_jobs hamesha id lete hain (generation_jobs.py job banate waqt id deta hai), isliye asal raaste par asar nahi padna chahiye — apply lane asal state shape se confirm kare.

## Behaviour (apply par owner ko batana hai)
- Duplicate job/post id: pehla rakho, baaki drop + warning. Int 5 aur str "5" ek hi id; bool id malformed.
- Bina-id item shadow ginati mein nahi aayega.
- Malformed scheduleDate wala item window se bahar + warning; date bilkul na ho tabhi round-robin.
- Sakht ISO date; day_runner date mismatch par khaali; item deep copy.
- Owner report verdict allowlist, totals sakht int, repeats sirf list.
- Quota sirf sahi key + non-negative number; garbage start_date par warning.
- publishing_permission hamesha False, posting_attempts 0, flag exact "1" — barkarar.

## NOT VERIFIED
- Asal 7-din shadow run NOT EXECUTED; asal state par bina-id item hain ya nahi live jaanch nahi.
- Kuch post/push/deploy/network nahi, posting taale band (`POSTING_ENABLED: "false"`, 17 Dec 2026 IST floor).

---

## Mercury draft (jaisa aaya)

## 1. GAP SARANSH

Probe ne 10 semantic gaps dikhaye: (1) duplicate job/post id se fake PASS possible — 21 same-id jobs 7-din PASS bana dete hain; (2) garbage scheduleDate round-robin mein ghus jata hai; (3) `_parse_date` slice(10) se malformed date maan leta hai; (4) `day_runner` iso_date ignore karta hai; (5) shallow copy shared `photo_shas` list; (6) `owner_report_text` newline/bool/string injection; (7) `quota_used` bina sanitization; (8) start_date garbage chup-chaap aaj; (9) bina-id items fake PASS de sakte hain; (10) int/str id alag maane jate hain. Draft mein sab fix hain.

## 2. POORA NAYA shadow_day_runner.py

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""shadow_day_runner.py — Phase 9 shadow harness ki caller wiring (hardened draft).

state["generation_jobs"] (+ bina-job wale scheduled/approved posts) ko
7 din mein deterministic baant kar run_shadow ko deta hai. Asal
generation/posting/network/file/secret kuch nahi. Jo bana nahi woh
waiting hi rahega — nakli ready kabhi nahi. publishing_permission
hamesha False; flag SHADOW_RUN_ENABLED exact "1" bina NOT_EXECUTED.

Semantic hardening (15 Dec 2026):
- id dedupe (str-normalized, bool malformed) — fake PASS rokta hai.
- bina-id items ginati se bahar + warning.
- malformed scheduleDate (maujood par galat) item bahar + warning.
- _parse_date sakht ISO (YYYY-MM-DD) ya valid datetime.
- day_runner iso_date mismatch par khaali list.
- deep-ish copy — bahar wala badle toh andar nahi badalta.
- owner_report_text: verdict allowlist, totals sakht int, repeats list/tuple.
- quota_used: sirf str key + non-negative int/float (bool/NaN/inf nahi).
- start_date malformed → warning, aaj se shuru.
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
_VALID_VERDICTS = {"PASS", "FAIL", "PARTIAL", "NOT_EXECUTED", "NOT VERIFIED"}


def _parse_date(value):
    """Sakht ISO date (YYYY-MM-DD) ya valid datetime hi date deta hai."""
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    if isinstance(value, str):
        s = value.strip()
        try:
            return datetime.date.fromisoformat(s)
        except ValueError:
            pass
        try:
            return datetime.datetime.fromisoformat(s).date()
        except ValueError:
            return None
    return None


def _normalize_id(value):
    """str-normalize id; bool/None → None (malformed)."""
    if isinstance(value, bool) or value is None:
        return None
    return str(value)


def _sanitize_quota(q):
    """Sirf str key + non-negative int/float (bool/NaN/inf nahi)."""
    if not isinstance(q, Mapping):
        return None
    result = {}
    for k, v in q.items():
        if not isinstance(k, str):
            continue
        if isinstance(v, bool):
            continue
        if isinstance(v, (int, float)):
            if isinstance(v, float):
                if v != v or v in (float('inf'), float('-inf')):
                    continue
            if v < 0:
                continue
            result[k] = v
    return result if result else None


def _deep_copy_item(item):
    """Deep-ish copy: list/dict andar bhi copy."""
    if isinstance(item, dict):
        return {k: _deep_copy_item(v) for k, v in item.items()}
    if isinstance(item, list):
        return [_deep_copy_item(v) for v in item]
    return item


def _collect(state):
    """(jobs, posts, skipped, warnings) — id dedupe, malformed skip.

    - id str-normalize (int 5 == str "5"); bool id malformed.
    - duplicate id → pehla rakho, baaki drop + warning.
    - bina-id items ginati se bahar + warning (fake PASS rokne ke liye).
    - malformed scheduleDate (maujood par galat) → bahar + warning.
    """
    jobs, skipped = [], 0
    warnings = []
    seen_job_ids = set()
    raw = state.get("generation_jobs")
    for j in raw if isinstance(raw, list) else []:
        if not isinstance(j, dict):
            skipped += 1
            continue
        jid = _normalize_id(j.get("id"))
        if jid is None:
            skipped += 1
            warnings.append("bina id / malformed id wala job ginati mein nahi")
            continue
        if jid in seen_job_ids:
            skipped += 1
            warnings.append(f"duplicate job id {jid} chhoda gaya")
            continue
        date_val = j.get("scheduleDate") or j.get("date")
        if date_val:
            if _parse_date(date_val) is None:
                skipped += 1
                warnings.append(f"malformed scheduleDate {date_val!r} wala job chhoda gaya")
                continue
        seen_job_ids.add(jid)
        jobs.append(j)

    job_post_ids = set()
    for j in jobs:
        pid = _normalize_id(j.get("post_id"))
        if pid is not None:
            job_post_ids.add(pid)
    job_ids = seen_job_ids

    posts = []
    seen_post_ids = set()
    raw_posts = state.get("posts")
    for p in raw_posts if isinstance(raw_posts, list) else []:
        if not isinstance(p, dict):
            skipped += 1
            continue
        status = str(p.get("status") or "").strip().lower()
        if status not in _POST_WAIT_STATUSES:
            continue  # purana published/draft shadow ginati mein nahi
        pid = _normalize_id(p.get("id"))
        if pid is None:
            skipped += 1
            warnings.append("bina id / malformed id wala post ginati mein nahi")
            continue
        if pid in seen_post_ids:
            skipped += 1
            warnings.append(f"duplicate post id {pid} chhoda gaya")
            continue
        date_val = p.get("scheduleDate") or p.get("date")
        if date_val:
            if _parse_date(date_val) is None:
                skipped += 1
                warnings.append(f"malformed date {date_val!r} wala post chhoda gaya")
                continue
        seen_post_ids.add(pid)
        if pid in job_post_ids or pid in job_ids:
            continue  # job hi uski asal sthiti hai
        posts.append(p)

    return jobs, posts, skipped, warnings


def _post_item(post):
    quota = _sanitize_quota(post.get("quota_used"))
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
            # Asal sha saboot ho toh wahi le jao; na ho toh khaali —
            # harness FAIL dega, nakli sha kabhi nahi banega.
            "photo_shas": [s for s in post.get("photo_shas") or []
                           if isinstance(s, str)]
            if isinstance(post.get("photo_shas"), list) else [],
            "media_sha": post.get("media_sha")
            if isinstance(post.get("media_sha"), str) else None,
            "quota_used": quota}


def build_day_runner(state, start_date=None):
    """Deterministic day_runner: baant ek baar, lookup har call par wahi."""
    if not isinstance(state, Mapping):
        state = {}
    start = _parse_date(start_date) or ist_today()
    jobs, posts, _skipped, _warnings = _collect(state)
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
        if not (isinstance(i, int) and not isinstance(i, bool) and 0 <= i < 7):
            return []
        expected_date = start + datetime.timedelta(days=i)
        if iso_date:
            parsed = _parse_date(iso_date)
            if parsed is None or parsed != expected_date:
                return []
        return [_deep_copy_item(x) for x in buckets[i]]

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

    warnings = []
    start = _parse_date(start_date)
    if start_date is not None and start is None:
        warnings.append("start_date malformed — aaj se shuru")
        start = ist_today()
    elif start is None:
        start = ist_today()

    _jobs, _posts, skipped, collect_warnings = _collect(state)
    warnings.extend(collect_warnings)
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
    if not isinstance(verdict, str) or verdict not in _VALID_VERDICTS:
        verdict = "NOT VERIFIED"

    totals = report.get("totals") if isinstance(
        report.get("totals"), Mapping) else {}
    short_total = totals.get("short", 0)
    long_total = totals.get("long_song", 0)
    if not isinstance(short_total, int) or isinstance(short_total, bool) or short_total < 0:
        short_total = 0
    if not isinstance(long_total, int) or isinstance(long_total, bool) or long_total < 0:
        long_total = 0

    repeats = report.get("repeats")
    if not isinstance(repeats, (list, tuple)):
        repeats = []
    repeat_count = len(repeats)

    lines = [f"7-din shadow jaanch: {verdict}",
             f"Short {short_total}/20, long song "
             f"{long_total}/1, repeat "
             f"{repeat_count}, posting 0."]
    for p in (report.get("problems") or [])[:5]:
        lines.append("Dikkat: " + str(p)[:200])
    lines.append("Kuch post nahi hua, taale band hain.")
    return "\n".join(lines)
```

## 3. NAYA TEST FILE

```python
"""Shadow day runner semantic hardening tests (15 Dec 2026)."""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import unittest
from shadow_day_runner import (
    build_day_runner, run_shadow_plan, owner_report_text,
    _parse_date, _collect, _post_item,
)

ON = {"SHADOW_RUN_ENABLED": "1"}


class ShadowDayRunnerHardening(unittest.TestCase):

    def test_fake_pass_duplicate_job_ids(self):
        # 21 jobs same id/post_id, alag content — fake PASS nahi hona chahiye
        jobs = []
        for i in range(21):
            jobs.append({
                "id": "SAME-ID",
                "post_id": "SAME-POST",
                "channel": "snap",
                "kind": "short" if i < 20 else "long_song",
                "generation_status": "queued",
                "scheduleDate": "2026-12-16",
                "script": f"s{i}",
                "visual": f"v{i}",
                "audio": f"a{i}",
            })
        r = run_shadow_plan({"generation_jobs": jobs}, env=ON, start_date="2026-12-15")
        self.assertNotEqual(r["verdict"], "PASS", r)
        self.assertTrue(any("duplicate" in w.lower() for w in r["warnings"]), r["warnings"])

    def test_duplicate_posts_dedupe(self):
        posts = [{"id": "dup", "channel": "snap", "status": "scheduled",
                  "script": f"s{i}"} for i in range(3)]
        dr = build_day_runner({"posts": posts}, "2026-12-15")
        items = [x for i in range(7) for x in dr(i, "")]
        self.assertEqual(len(items), 1, items)
        r = run_shadow_plan({"posts": posts}, env=ON, start_date="2026-12-15")
        self.assertTrue(any("duplicate" in w.lower() for w in r["warnings"]), r["warnings"])

    def test_garbage_schedule_date_excluded(self):
        jobs = [
            {"id": "g1", "channel": "snap", "kind": "short",
             "generation_status": "queued", "scheduleDate": "garbage",
             "script": "s"},
            {"id": "g2", "channel": "snap", "kind": "short",
             "generation_status": "queued", "scheduleDate": "garbage",
             "script": "s"},
        ]
        dr = build_day_runner({"generation_jobs": jobs}, "2026-12-15")
        items = [x for i in range(7) for x in dr(i, "")]
        self.assertEqual(len(items), 0, items)
        r = run_shadow_plan({"generation_jobs": jobs}, env=ON, start_date="2026-12-15")
        self.assertTrue(any("malformed" in w.lower() for w in r["warnings"]), r["warnings"])

    def test_parse_date_strict(self):
        self.assertIsNone(_parse_date("2026-12-15junk"))
        self.assertIsNone(_parse_date("2026-12-15T25:00"))
        self.assertIsNotNone(_parse_date("2026-12-15"))
        self.assertIsNotNone(_parse_date("2026-12-15T10:30"))

    def test_day_runner_date_mismatch(self):
        jobs = [{"id": "j", "channel": "snap", "kind": "short",
                 "generation_status": "queued", "scheduleDate": "2026-12-16",
                 "script": "s"}]
        dr = build_day_runner({"generation_jobs": jobs}, "2026-12-15")
        self.assertEqual(len(dr(1, "2026-12-16")), 1)
        self.assertEqual(len(dr(1, "2026-12-17")), 0)
        self.assertEqual(len(dr(1, "garbage")), 0)

    def test_deep_copy(self):
        posts = [{"id": "p", "channel": "snap", "status": "scheduled",
                  "script": "s", "photo_shas": ["sha1"]}]
        dr = build_day_runner({"posts": posts}, "2026-12-15")
        items = dr(0, "")
        self.assertEqual(len(items), 1)
        items[0]["photo_shas"].append("hacked")
        items2 = dr(0, "")
        self.assertNotIn("hacked", items2[0]["photo_shas"])

    def test_owner_report_text_sanitization(self):
        # verdict newline injection
        r = {"verdict": "PASS\nDikkat: fake", "totals": {"short": 20, "long_song": 1},
             "repeats": [], "problems": []}
        text = owner_report_text(r)
        self.assertIn("NOT VERIFIED", text)
        self.assertNotIn("Dikkat: fake", text)
        # totals bool
        r2 = {"verdict": "PASS", "totals": {"short": True, "long_song": False},
               "repeats": [], "problems": []}
        text2 = owner_report_text(r2)
        self.assertIn("Short 0/20", text2)
        # repeats string
        r3 = {"verdict": "PASS", "totals": {"short": 20, "long_song": 1},
               "repeats": "abc", "problems": []}
        text3 = owner_report_text(r3)
        self.assertIn("repeat 0", text3)

    def test_quota_used_sanitization(self):
        item = _post_item({"channel": "x", "kind": "short",
                           "quota_used": {"groq": -5, "x": True, "ok": 3}})
        self.assertEqual(item["quota_used"], {"ok": 3})
        item2 = _post_item({"channel": "x", "kind": "short",
                            "quota_used": {"a": -1, "b": True}})
        self.assertIsNone(item2["quota_used"])

    def test_start_date_garbage_warning(self):
        r = run_shadow_plan({}, env=ON, start_date="garbage")
        self.assertTrue(any("start_date malformed" in w for w in r["warnings"]), r["warnings"])

    def test_no_id_items_excluded(self):
        jobs = [{"channel": "snap", "kind": "short",
                 "generation_status": "queued", "script": f"s{i}"}
                for i in range(21)]
        r = run_shadow_plan({"generation_jobs": jobs}, env=ON, start_date="2026-12-15")
        self.assertNotEqual(r["verdict"], "PASS", r)
        self.assertTrue(any("bina id" in w for w in r["warnings"]), r["warnings"])

    def test_int_str_id_same(self):
        jobs = [
            {"id": 5, "channel": "snap", "kind": "short",
             "generation_status": "queued", "script": "s1"},
            {"id": "5", "channel": "snap", "kind": "short",
             "generation_status": "queued", "script": "s2"},
        ]
        r = run_shadow_plan({"generation_jobs": jobs}, env=ON, start_date="2026-12-15")
        self.assertTrue(any("duplicate" in w.lower() for w in r["warnings"]), r["warnings"])

    def test_bool_id_malformed(self):
        jobs = [{"id": True, "channel": "snap", "kind": "short",
                 "generation_status": "queued", "script": "s"}]
        r = run_shadow_plan({"generation_jobs": jobs}, env=ON, start_date="2026-12-15")
        self.assertTrue(any("malformed" in w.lower() for w in r["warnings"]), r["warnings"])

    def test_job_post_id_collision_job_wins(self):
        st = {
            "generation_jobs": [{"id": "j1", "post_id": "p1", "channel": "snap",
                                  "kind": "short", "generation_status": "queued",
                                  "script": "s", "visual": "v", "audio": "a"}],
            "posts": [{"id": "p1", "channel": "snap", "status": "scheduled",
                        "script": "t"}],
        }
        dr = build_day_runner(st, "2026-12-15")
        items = [x for i in range(7) for x in dr(i, "")]
        self.assertEqual(len(items), 1, items)
        self.assertEqual(items[0]["script"], "s")

    def test_collect_shape(self):
        jobs, posts, skipped, warnings = _collect({
            "generation_jobs": [
                {"id": "j1", "channel": "snap", "kind": "short",
                 "generation_status": "queued", "script": "s"},
                {"id": "j1", "channel": "snap", "kind": "short",
                 "generation_status": "queued", "script": "s2"},
                {"channel": "snap", "kind": "short",
                 "generation_status": "queued", "script": "s3"},
            ],
            "posts": [],
        })
        self.assertEqual(len(jobs), 1, jobs)
        self.assertEqual(skipped, 2)
        self.assertTrue(any("duplicate" in w.lower() for w in warnings))
        self.assertTrue(any("bina id" in w for w in warnings))


if __name__ == "__main__":
    unittest.main()
```

## 4. BEHAVIOUR BADLAV

1. **`_collect` return shape**: ab `(jobs, posts, skipped, warnings)` — 3 nahi 4 values. Callers (`run_shadow_plan`, `build_day_runner`) update kiye gaye hain.
2. **id dedupe**: `int 5` aur `str "5"` ek hi maane jate hain (str-normalize). Bool id malformed — item drop + warning. Duplicate id → pehla rakho, baaki drop + warning.
3. **Bina-id items** ginati se bahar + warning (fake PASS rokne ke liye — kyunki bina-id duplicate detect nahi ho sakte).
4. **Malformed scheduleDate** (maujood par galat, e.g. `"garbage"`) → item ginati se bahar + warning. Date bilkul na ho tabhi round-robin.
5. **`_parse_date` sakht**: sirf `YYYY-MM-DD` ya valid datetime. `"2026-12-15junk"` aur `"2026-12-15T25:00"` ab `None` return karte hain.
6. **`day_runner(i, iso_date)`**: ab iso_date validate karta hai. Date mismatch ya malformed iso_date → khaali list. Empty/None iso_date → bucket return (purana behavior).
7. **Deep-ish copy**: `photo_shas` jaisi nested list/dict ab har call par copy hoti hai — bahar wala badle toh andar nahi badalta.
8. **`owner_report_text`**: verdict allowlist (`PASS/FAIL/PARTIAL/NOT_EXECUTED/NOT VERIFIED`) — newline injection block. Totals sakht int (bool nahi, negative nahi). Repeats sirf list/tuple — string ab 0 ginata hai.
9. **`quota_used` sanitization**: sirf str key + non-negative int/float. Bool/NaN/inf/negative drop. Sab invalid ho toh `None`.
10. **`start_date` malformed** → `run_shadow_plan` mein warning + aaj se shuru.

## 5. NOT VERIFIED

- `run_shadow`, `map_job`, `history_from_state`, `shadow_enabled`, `ist_today` ka asal behavior verify nahi hua (imported modules — source available nahi).
- Full integration with real large pipeline state (thousands of jobs/posts) performance-wise verify nahi hua.
- `run_shadow` ka internal `verdict`/`totals`/`repeats` logic — sirf `owner_report_text` ka sanitization tested hai.
- Deep copy ka performance impact bade states par measure nahi hua.