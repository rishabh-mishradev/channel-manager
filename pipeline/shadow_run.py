#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""shadow_run.py — Phase 9 seven-day shadow jaanch harness.

Pure offline: network/file/secret nahi, posting kabhi nahi.
day_runner injected hai; ye module sirf ginati/repeat/lock jaanchta hai.
Asal 7-din shadow run is module ke judne se NAHI chalta — woh alag
owner-faisla hai (SHADOW_RUN_ENABLED flag default OFF, nightly sirf
metadata likhta hai). publishing_permission hamesha False.
"""
import datetime
import os
import re
import unicodedata
from collections.abc import Mapping

try:
    from .channel_manifest import weekly_counts, posting_allowed, CHANNELS
    from .novelty_fingerprints import (canonicalize_text,
                                       exact_fingerprint,
                                       legacy_exact_fingerprint)
except ImportError:  # flat pipeline usage
    from channel_manifest import weekly_counts, posting_allowed, CHANNELS
    from novelty_fingerprints import (canonicalize_text,
                                      exact_fingerprint,
                                      legacy_exact_fingerprint)

_KINDS = ("short", "long_song")
_STATUSES = ("ready", "waiting", "blocked", "failed")
_DIMS = ("script", "visual", "audio")

# Allowed verdicts for reports
_VERDICTS = {"PASS", "PARTIAL", "FAIL", "NOT_EXECUTED", "NOT_VERIFIED"}

# Safe charset for quota provider keys
_QUOTA_KEY_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
_MAX_QUOTA = 10_000_000

# Known short kinds for map_job
_SHORT_KINDS = {
    "short", "reel", "reels", "shayari", "comedy", "editing",
    "ramtech_demo", "ramtech", "snap", "long_song",  # long_song handled separately
    # Asal weekly_queue kinds: song_master 20-short ginati ke andar hai
    # (long derivative alag song_long_yt hai), isliye short.
    "song_master", "song_reel", "bakchodi",
}
_LONG_KINDS = {"long_song", "song_long", "song_long_yt"}


def shadow_enabled(env=None):
    """Flag sirf exact '1' par ON; default OFF (research-loop jaisa)."""
    if env is None:
        env = os.environ
    if not isinstance(env, Mapping):
        return False
    return env.get("SHADOW_RUN_ENABLED") == "1"


def _canon(v):
    if not isinstance(v, str):
        return ""
    return canonicalize_text(v)


def _legacy_sig(v):
    """novelty_registry._sig jaisa legacy 16-hex (history milan ke liye)."""
    if not isinstance(v, str):
        return ""
    canon = re.sub(r"[^\w]+", " ",
                   unicodedata.normalize("NFKC", v).lower(),
                   flags=re.UNICODE).strip()
    return legacy_exact_fingerprint(canon) if canon else ""


def _valid_sig(s):
    """Valid sig: 16-hex legacy or 64-hex."""
    if not isinstance(s, str):
        return False
    s = s.strip()
    return bool(re.fullmatch(r"[0-9a-fA-F]{16}", s)) or bool(
        re.fullmatch(r"[0-9a-fA-F]{64}", s))


def _valid_fp_val(v):
    """Valid fingerprint value: 64-hex."""
    return isinstance(v, str) and bool(
        re.fullmatch(r"[0-9a-fA-F]{64}", v.strip()))


def _valid_sha(s):
    """Valid sha: 64-character string (hex or placeholder)."""
    return isinstance(s, str) and len(s) == 64


def _dim_evidence(item, name):
    """Return (keys, ok) for a dimension.

    ok=False means evidence is missing or malformed (khaali/galat).
    keys is a set of repeat-detection keys.
    """
    keys = set()
    raw = item.get(name)
    canon = _canon(raw)
    if canon:
        keys.add("raw:" + canon)
        keys.add("fp:" + exact_fingerprint(canon))
        sig = _legacy_sig(raw)
        if sig:
            keys.add("sig:" + sig)
        return keys, True

    # No raw text: check stored sig/fp
    stored_sig = item.get(name + "_sig")
    if stored_sig is not None:
        if not _valid_sig(stored_sig):
            return set(), False
        keys.add("sig:" + stored_sig.strip().lower())

    fp = item.get("_fp")
    if isinstance(fp, dict):
        dim = fp.get(name + "_fingerprint")
        if isinstance(dim, dict):
            val = dim.get("value")
            if val is not None and val != "NOT_AVAILABLE":
                if not _valid_fp_val(val):
                    return set(), False
                keys.add("fp:" + val.strip().lower())

    if not keys:
        return set(), False
    return keys, True


def _item_shas(item):
    """Return list of (field, value) for all sha candidates."""
    shas = []
    ps = item.get("photo_shas")
    if isinstance(ps, list):
        for s in ps:
            shas.append(("photo_shas", s))
    for key in ("media_sha", "media_sha256", "thumbnail_sha256",
                "audio_sha256"):
        val = item.get(key)
        if val is not None:
            shas.append((key, val))
    return shas


def _check_sha_evidence(item):
    """Return (ok, problems). ok=False if any sha invalid or none present."""
    candidates = _item_shas(item)
    if not candidates:
        return False, ["no sha evidence"]
    for field, val in candidates:
        if val is None:
            continue
        if not _valid_sha(val):
            return False, [f"{field} invalid sha {val!r}"]
    return True, []


def run_shadow(days, day_runner, history=None, env=None, state=None,
               start_date=None):
    """7 din injected day_runner se jaanch; posting_attempts hamesha 0.

    day_runner(i, iso_date) -> list[item dict] jisme channel/kind/
    script/visual/audio (ya *_sig/_fp)/photo_shas/media_sha/status/
    quota_used ho. Verdict PASS/PARTIAL/FAIL; failed/blocked item par
    zyada se zyada PARTIAL, posted/uploaded par FAIL.
    """
    problems, warnings, repeats = [], [], []
    per_day = []
    totals = {"short": 0, "long_song": 0, "channels": {}, "status": {},
              "quota": {}}
    partial = False

    def fail(msg):
        if msg not in problems:
            problems.append(msg)

    def _early(msg):
        return {"verdict": "FAIL", "days": [], "totals": totals,
                "repeats": [], "problems": [msg], "warnings": [],
                "posting_attempts": 0, "publishing_permission": False}

    # days must be exactly int 7 (not bool, not float)
    if not isinstance(days, int) or isinstance(days, bool) or days != 7:
        return _early("shadow run exactly 7 din ka hona chahiye")
    if not callable(day_runner):
        return _early("day_runner callable nahi")

    # start_date parsing with overflow guard
    if isinstance(start_date, str):
        try:
            start = datetime.date.fromisoformat(start_date)
        except ValueError:
            start = None
    elif isinstance(start_date, datetime.datetime):
        start = start_date.date()
    elif isinstance(start_date, datetime.date):
        start = start_date
    elif start_date is None:
        start = datetime.date.today()
    else:
        start = None
    if start is None:
        return _early("start_date galat")
    # Check for date overflow when adding 6 days
    try:
        last_day = start + datetime.timedelta(days=6)
    except OverflowError:
        return _early("start_date + 6 din overflow")

    # env/state must be dicts (or None); if not, fail but continue safely
    if env is not None and not isinstance(env, Mapping):
        fail("env dict nahi")
        env = {}
    if state is not None and not isinstance(state, Mapping):
        fail("state dict nahi")
        state = {}

    # History seed: malformed entries cause FAIL
    seen = {name: {} for name in _DIMS}
    seen["sha"] = {}
    if history is not None and not isinstance(history, list):
        fail("history list nahi")
        history = []
    for h in (history or []):
        if not isinstance(h, dict):
            fail("history entry dict nahi")
            continue
        for name in _DIMS:
            keys, ok = _dim_evidence(h, name)
            if not ok:
                fail(f"history entry {name} evidence galat")
            for key in keys:
                seen[name].setdefault(key, "history")
        for field, val in _item_shas(h):
            if not _valid_sha(val):
                fail(f"history entry {field} invalid sha")
            else:
                seen["sha"].setdefault(val, "history")

    for i in range(7):
        day = start + datetime.timedelta(days=i)
        iso = day.isoformat()
        summary = {"day": i, "date": iso, "items": 0, "ready": 0}
        try:
            allowed, wajah = posting_allowed(day, env or {}, state or {})
        except Exception:
            allowed, wajah = False, "posting_allowed jaanch fail"
        if allowed:
            warnings.append(
                f"{iso}: posting lock khula mila ({wajah}) — "
                "shadow phir bhi post nahi karega")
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
                fail(f"din {i}: shadow mein {status} status — "
                     "posting band honi chahiye thi")
                continue
            if status not in _STATUSES:
                fail(f"din {i}: unknown status {status!r}")
                continue

            # Posting flags / attempts
            for flag in ("posted", "uploaded", "publishing"):
                if item.get(flag):
                    fail(f"din {i}: {ch} {flag} flag truthy")
            attempts = item.get("posting_attempts")
            if attempts is not None:
                if not isinstance(attempts, int) or isinstance(attempts, bool) \
                        or attempts > 0:
                    fail(f"din {i}: {ch} posting_attempts galat {attempts!r}")

            # Sha evidence
            sha_ok, sha_problems = _check_sha_evidence(item)
            if not sha_ok:
                for p in sha_problems:
                    fail(f"din {i}: {ch} {p}")

            totals[kind] += 1
            totals["channels"][ch] = totals["channels"].get(ch, 0) + 1
            totals["status"][status] = totals["status"].get(status, 0) + 1
            if status == "ready":
                summary["ready"] += 1
            else:
                partial = True  # waiting/failed/blocked => at most PARTIAL

            # Dimension evidence
            for name in _DIMS:
                keys, ok = _dim_evidence(item, name)
                if not ok:
                    fail(f"din {i}: {ch}/{kind} khaali {name}")
                    continue
                hit = next((k for k in sorted(keys) if k in seen[name]),
                           None)
                if hit:
                    repeats.append(
                        f"{name} repeat din {i} {ch} "
                        f"(pehle: {seen[name][hit]})")
                for key in keys:
                    seen[name].setdefault(key, f"din {i} {ch}")

            # Sha repeat detection
            for field, val in _item_shas(item):
                if val is None:
                    continue
                if val in seen["sha"]:
                    repeats.append(
                        f"sha repeat din {i} {ch}: {val[:12]} "
                        f"(pehle: {seen['sha'][val]})")
                else:
                    seen["sha"][val] = f"din {i} {ch}"

            # Quota validation
            quota = item.get("quota_used")
            if quota is not None:
                if not isinstance(quota, dict):
                    fail(f"din {i}: {ch} quota_used dict nahi")
                else:
                    for prov, val in quota.items():
                        if not isinstance(prov, str) or not prov \
                                or not _QUOTA_KEY_RE.match(prov):
                            fail(f"din {i}: {ch} quota key galat {prov!r}")
                            continue
                        if isinstance(val, bool) or not isinstance(val, int) \
                                or val < 0 or val > _MAX_QUOTA:
                            fail(f"din {i}: {ch} quota {prov!r} "
                                 f"galat {val!r}")
                        else:
                            totals["quota"][prov] = (
                                totals["quota"].get(prov, 0) + val)
        per_day.append(summary)

    # Channel zero-item warnings
    for ch in CHANNELS:
        if ch not in totals["channels"]:
            warnings.append(f"channel {ch} ka koi item nahi")

    expected = weekly_counts()
    if totals["short"] != expected.get("short_masters"):
        fail(f"short ginati {totals['short']} != manifest "
             f"{expected.get('short_masters')}")
    if totals["long_song"] != expected.get("long_song"):
        fail(f"long_song ginati {totals['long_song']} != manifest "
             f"{expected.get('long_song')}")
    if repeats:
        fail(f"repeat mila: {len(repeats)}")
    verdict = "FAIL" if problems else ("PARTIAL" if partial else "PASS")
    return {"verdict": verdict, "days": per_day, "totals": totals,
            "repeats": repeats, "problems": problems,
            "warnings": warnings, "posting_attempts": 0,
            "publishing_permission": False}


def shadow_report_text(report):
    """Robust report rendering: never crashes, sanitizes lines, caps length."""
    if not isinstance(report, dict):
        return "Shadow report malformed — verdict NOT VERIFIED"

    # Verdict sanitization
    verdict = report.get("verdict", "NOT VERIFIED")
    if verdict not in _VERDICTS:
        verdict = "NOT VERIFIED"

    # Totals type-guard
    t = report.get("totals")
    if not isinstance(t, dict):
        t = {}

    lines = [f"7-din shadow verdict: {verdict}",
             f"Short {t.get('short', 0)} / Long song {t.get('long_song', 0)}",
             f"Channel ginati: {t.get('channels', {})}",
             f"Status: {t.get('status', {})}  Quota: {t.get('quota', {})}",
             f"Posting attempts: {report.get('posting_attempts', 0)} "
             "(shadow mein hamesha 0)"]

    def _safe_list(key):
        val = report.get(key)
        if not isinstance(val, list):
            return []
        return val

    for p in _safe_list("problems"):
        lines.append(f"Problem: {p}")
    for r in _safe_list("repeats"):
        lines.append(f"Repeat: {r}")
    for w in _safe_list("warnings"):
        lines.append(f"Chetauni: {w}")

    # Sanitize: strip CR/LF/control, cap line length and total lines
    MAX_LINES = 200
    MAX_LINE_LEN = 200
    clean = []
    for line in lines:
        # Remove control characters (except tab? keep simple)
        line = "".join(ch for ch in line if ord(ch) >= 32 or ch == "\t")
        line = line.strip()
        if len(line) > MAX_LINE_LEN:
            line = line[:MAX_LINE_LEN] + "..."
        clean.append(line)
        if len(clean) >= MAX_LINES:
            clean.append("... (truncated)")
            break
    return "\n".join(clean)


# --- caller wiring helpers (flag OFF par nightly sirf metadata) ---

_STATUS_MAP = {
    "done": "ready", "rendered": "ready", "ready": "ready",
    "waiting": "waiting", "queued": "waiting", "running": "waiting",
    "blocked": "blocked", "qa_failed": "blocked", "failed": "failed",
    "posted": "posted", "uploaded": "uploaded",
}


def map_job(job):
    """generation_jobs summary row -> shadow item shape.

    Row mein raw script/visual/audio NAHI hota (privacy) — snap_plan
    lines / job fields milein toh wahi; na mile toh khaali rahega aur
    harness FAIL dega. Ye jaan-boojh kar hai: saboot bina PASS nahi.
    """
    if not isinstance(job, dict):
        return {"channel": None, "kind": None, "status": None}

    # Channel: strip+lower if str else None
    ch = job.get("channel")
    if isinstance(ch, str):
        ch = ch.strip().lower()
    else:
        ch = None

    # Kind: only known short kinds map to short; unknown -> None
    kind_raw = job.get("kind")
    kind = None
    if isinstance(kind_raw, str):
        k = kind_raw.strip().lower()
        if k in _LONG_KINDS:
            kind = "long_song"
        elif k in ("photo_post", "photo-post"):
            kind = "photo_post"
        elif k in _SHORT_KINDS and k not in _LONG_KINDS:
            kind = "short"
        # else remains None

    # Status: exact waiting or waiting_for_*/waiting-* prefixes
    status_raw = job.get("generation_status") or job.get("status")
    status = None
    if isinstance(status_raw, str):
        low = status_raw.strip().lower()
        status = _STATUS_MAP.get(low)
        if status is None and (low == "waiting"
                               or low.startswith("waiting_for_")
                               or low.startswith("waiting-")):
            status = "waiting"

    plan = job.get("snap_plan") if isinstance(job.get("snap_plan"),
                                              dict) else {}
    lines = plan.get("lines") if isinstance(plan.get("lines"),
                                            list) else []
    script = job.get("script") or " ".join(
        x for x in lines if isinstance(x, str))
    photo_shas = job.get("photo_shas")
    if not isinstance(photo_shas, list):
        photo_shas = plan.get("photo_shas") \
            if isinstance(plan.get("photo_shas"), list) else []
    media_sha = job.get("media_sha") or job.get("media_sha256")
    outputs = job.get("song_outputs")
    if not media_sha and isinstance(outputs, dict):
        long_out = outputs.get("long")
        if isinstance(long_out, dict):
            media_sha = long_out.get("sha256")
    item = {
        "channel": ch,
        "kind": kind,
        "status": status,
        "script": script if isinstance(script, str) else "",
        "visual": job.get("visual") if isinstance(job.get("visual"),
                                                  str) else "",
        "audio": job.get("audio") if isinstance(job.get("audio"),
                                                str) else "",
        "photo_shas": photo_shas,
        "media_sha": media_sha if isinstance(media_sha, str) else None,
        "quota_used": job.get("quota_used")
        if isinstance(job.get("quota_used"), dict) else None,
    }
    for name in _DIMS:
        if isinstance(job.get(name + "_sig"), str):
            item[name + "_sig"] = job[name + "_sig"]
    if isinstance(job.get("_fp"), dict):
        item["_fp"] = job["_fp"]
    return item


def history_from_state(state, per_channel_cap=60):
    """state noveltyLedger se per-channel last-60 history items.

    Raw text nahi — sirf *_sig/_fp (privacy barkarar). Malformed
    state par khaali list; harness history-repeat tab nahi pakdega,
    isliye caller ko ledger sahi rakhna hoga (novelty gate fail-closed
    pehle se hai).
    """
    if not isinstance(state, dict):
        return []
    led = state.get("noveltyLedger")
    if not isinstance(led, list):
        return []
    cap = per_channel_cap if (isinstance(per_channel_cap, int)
                              and not isinstance(per_channel_cap, bool)
                              and per_channel_cap > 0) else 60
    by_channel = {}
    for i, entry in enumerate(led):
        if not isinstance(entry, dict):
            continue
        ch = entry.get("channel")
        if ch not in CHANNELS:
            continue
        seq = entry.get("seq")
        sort_key = (1, seq, i) if isinstance(seq, int) \
            and not isinstance(seq, bool) else (0, 0, i)
        by_channel.setdefault(ch, []).append((sort_key, entry))
    history = []
    for ch in CHANNELS:
        rows = sorted(by_channel.get(ch, []), key=lambda x: x[0])[-cap:]
        for _key, entry in rows:
            item = {"channel": ch}
            for name in _DIMS:
                if isinstance(entry.get(name + "_sig"), str):
                    item[name + "_sig"] = entry[name + "_sig"]
            if isinstance(entry.get("_fp"), dict):
                item["_fp"] = entry["_fp"]
            if item.keys() - {"channel"}:
                history.append(item)
    return history


def shadow_status(env=None, jobs=None):
    """Nightly metadata — asal run kabhi yahan se nahi chalta."""
    if not shadow_enabled(env):
        return {"enabled": False,
                "note": "SHADOW_RUN_ENABLED=1 par harness tayyar; "
                        "abhi band, asal 7-din run NOT EXECUTED",
                "verdict": "NOT_EXECUTED",
                "publishing_permission": False}
    # jobs must be list/tuple; anything else -> empty
    if not isinstance(jobs, (list, tuple)):
        jobs = []
    mapped = [map_job(j) for j in jobs if isinstance(j, dict)]
    return {"enabled": True,
            "note": "harness tayyar; asal 7-din run alag owner-faisla, "
                    "nightly se khud nahi chalega",
            "verdict": "NOT_EXECUTED",
            "today_items_mapped": len(mapped),
            "publishing_permission": False}
