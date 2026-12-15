#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""shadow_day_runner.py — Phase 9 shadow harness ki caller wiring (hardened).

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
- warnings cap/summary: har kism ke sirf pehle 2 example, baaki kul
  ginati wali ek summary line (20 duplicate = 20 line nahi).
"""
import datetime
import os
import re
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
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATETIME_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d{1,6})?)?"
    r"(Z|[+-]\d{2}:?\d{2})?$")
_WARNING_EXAMPLES_PER_KIND = 2


def _parse_date(value):
    """Sakht ISO date (YYYY-MM-DD) ya valid datetime hi date deta hai."""
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    if isinstance(value, str):
        s = value.strip()
        # fromisoformat akela "20261215"/week-date bhi maan leta hai —
        # sakht shape pehle, phir asal calendar jaanch.
        try:
            if _DATE_RE.match(s):
                return datetime.date.fromisoformat(s)
            if _DATETIME_RE.match(s):
                return datetime.datetime.fromisoformat(
                    s.replace("Z", "+00:00")).date()
        except ValueError:
            return None
    return None


def _normalize_id(value):
    """str-normalize id; bool/None/khaali/non-scalar → None (malformed)."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return None


def _short(value):
    """Warning mein ghusne wala value: ek line, cap ke saath."""
    return str(value).replace("\r", " ").replace("\n", " ")[:80]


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
    if isinstance(item, tuple):
        return tuple(_deep_copy_item(v) for v in item)
    return item


def _collect(state):
    """(jobs, posts, skipped, warnings) — id dedupe, malformed skip.

    - id str-normalize (int 5 == str "5"); bool id malformed.
    - duplicate id → pehla rakho, baaki drop + warning.
    - bina-id items ginati se bahar + warning (fake PASS rokne ke liye).
    - malformed scheduleDate (maujood par galat) → bahar + warning.
    """
    jobs, skipped = [], 0
    warn_counts, warn_examples, warn_order = {}, {}, []

    def warn(kind, msg):
        if kind not in warn_counts:
            warn_counts[kind] = 0
            warn_examples[kind] = []
            warn_order.append(kind)
        warn_counts[kind] += 1
        if len(warn_examples[kind]) < _WARNING_EXAMPLES_PER_KIND:
            warn_examples[kind].append(msg)

    seen_job_ids = set()
    raw = state.get("generation_jobs")
    for j in raw if isinstance(raw, list) else []:
        if not isinstance(j, dict):
            skipped += 1
            continue
        jid = _normalize_id(j.get("id"))
        if jid is None:
            skipped += 1
            warn("bina id / malformed id job",
                 "bina id / malformed id wala job ginati mein nahi")
            continue
        if jid in seen_job_ids:
            skipped += 1
            warn("duplicate job", f"duplicate job id {_short(jid)} chhoda gaya")
            continue
        date_val = j.get("scheduleDate") or j.get("date")
        if date_val:
            if _parse_date(date_val) is None:
                skipped += 1
                warn("malformed scheduleDate job",
                     f"malformed scheduleDate {_short(repr(date_val))} "
                     "wala job chhoda gaya")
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
            warn("bina id / malformed id post",
                 "bina id / malformed id wala post ginati mein nahi")
            continue
        if pid in seen_post_ids:
            skipped += 1
            warn("duplicate post", f"duplicate post id {_short(pid)} chhoda gaya")
            continue
        date_val = p.get("scheduleDate") or p.get("date")
        if date_val:
            if _parse_date(date_val) is None:
                skipped += 1
                warn("malformed date post",
                     f"malformed date {_short(repr(date_val))} "
                     "wala post chhoda gaya")
                continue
        seen_post_ids.add(pid)
        if pid in job_post_ids or pid in job_ids:
            continue  # job hi uski asal sthiti hai
        posts.append(p)

    warnings = []
    for kind in warn_order:
        warnings.extend(warn_examples[kind])
        extra = warn_counts[kind] - len(warn_examples[kind])
        if extra:
            warnings.append(
                f"... aur {extra} {kind} warning chhodi gayi "
                f"(kul {warn_counts[kind]})")
    # Bina-warning wali malformed entry (non-dict) ki ek summary line;
    # warned wali dobara nahi gin-te (double-count nahi).
    unwarned = skipped - sum(warn_counts.values())
    if unwarned > 0:
        warnings.append(f"{unwarned} malformed entry chhodi gayi")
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

    _jobs, _posts, _skipped, collect_warnings = _collect(state)
    warnings.extend(collect_warnings)

    try:
        history = history_from_state(state)
    except Exception as e:  # noqa: BLE001
        history = []
        warnings.append("history nahi mili (%s) — history-repeat "
                        "jaanch kamzor hai" % type(e).__name__)

    report = run_shadow(7, build_day_runner(state, start), history=history,
                        env=env, state=state, start_date=start.isoformat())
    _rw = report.get("warnings")
    report["warnings"] = (list(_rw) if isinstance(_rw, (list, tuple))
                          else []) + warnings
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
    problems = report.get("problems")
    if not isinstance(problems, (list, tuple)):
        problems = []
    for p in problems[:5]:
        lines.append("Dikkat: " + str(p).replace("\r", " ")
                     .replace("\n", " ")[:200])
    lines.append("Kuch post nahi hua, taale band hain.")
    return "\n".join(lines)
