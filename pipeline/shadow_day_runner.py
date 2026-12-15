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
            # Asal sha saboot ho toh wahi le jao; na ho toh khaali —
            # harness FAIL dega, nakli sha kabhi nahi banega.
            "photo_shas": [s for s in post.get("photo_shas") or []
                           if isinstance(s, str)]
            if isinstance(post.get("photo_shas"), list) else [],
            "media_sha": post.get("media_sha")
            if isinstance(post.get("media_sha"), str) else None,
            "quota_used": post.get("quota_used")
            if isinstance(post.get("quota_used"), dict) else None}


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
