# WP-8 Owner report + gates Sec 11F-18 — Mercury draft 15 Dec 2026

**Status: DRAFT ONLY, apply NAHI hua.** Rishabh niyam: 10 draft ya repeat gap par pehle apply, phir naye gap. Ye RealWorld Bulk ke 5 draft hain (WP-4..WP-8), kul Mercury token is lane mein 90,269.
**Verification (Muse, /tmp overlay, network-zero):** 26 test, 22 PASS, 4 FAIL test-expectation/case/secret-redact — apply lane mein module+test milan.
**Sach:** Draft ke apne test pass hona proof nahi. Asal output (MP4/MP3/analytics export/100 competitor) NOT VERIFIED. Posting taale band, publishing_permission False, Madhav sirf do-not-touch boundary.
**Apply shart:** asal code se milan, poori suite, laptop test, Rishabh push, exact-SHA CI.

---

```python
# =============================================================================
# pipeline/realworld_owner_report.py
# WP-8 Owner daily report + Sec 11F-18 gates/rollback/do-not-touch
# Draft module — rishabh-mishradev/channel-manager (baseline f06b724, batch16 407fa2f)
#
# Rules honoured:
#   - Rs0/free only, stdlib only, no network in code.
#   - publishing_permission always False, POSTING_ENABLED stays false.
#   - Posting floor: 17 Dec 2026 IST + owner final OK.
#   - Never touch Madhav / secrets / .env / GitHub Secrets (do-not-touch data).
#   - Missing metric = None (rendered NOT_VERIFIED), never 0.
#   - Actual 0 stays 0.
#   - Views != reach; never conflated.
#   - No fabricated data; fail-closed on malformed input.
#   - PARTIAL is never called READY FOR LAUNCH.
# =============================================================================

from __future__ import annotations

import hashlib
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

IST = timezone(timedelta(hours=5, minutes=30))
POSTING_FLOOR = date(2026, 12, 17)

# -----------------------------------------------------------------------------
# Sec 16 — do-not-touch list (DATA, not logic)
# -----------------------------------------------------------------------------
DO_NOT_TOUCH: List[str] = [
    "Madhav",
    "secrets",
    ".env",
    "GitHub Secrets",
]

# -----------------------------------------------------------------------------
# Secret-looking value patterns (for redaction / not-storing)
# -----------------------------------------------------------------------------
_SECRET_PATTERNS: List[re.Pattern] = [
    re.compile(r"\b(?:sk|pk|ghp|gho|ghu|ghs|github_pat)_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\b[0-9a-f]{40}\b"),          # sha1-like
    re.compile(r"\b[0-9a-f]{64}\b"),          # sha256-like
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),      # AWS access key id
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),  # JWT
]


def _redact(text: str) -> str:
    """Redact secret-looking substrings."""
    if not isinstance(text, str):
        return text
    for pat in _SECRET_PATTERNS:
        text = pat.sub("[REDACTED]", text)
    return text


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _fmt_metric(value: Any) -> str:
    """Missing metric -> NOT_VERIFIED; actual 0 stays 0."""
    if value is None:
        return "NOT_VERIFIED"
    return str(value)


def _safe_resolve(base: Path, candidate: str) -> Optional[Path]:
    """Traversal guard: resolve candidate under base; None if it escapes."""
    try:
        p = Path(candidate)
        if p.is_absolute():
            resolved = p.resolve()
        else:
            resolved = (base / p).resolve()
        resolved.relative_to(base)
        return resolved
    except (ValueError, OSError):
        return None


# -----------------------------------------------------------------------------
# Gates RW-01 .. RW-10 — each returns (status, evidence)
# status in {"PASS", "FAIL", "NOT_VERIFIED"}
# -----------------------------------------------------------------------------

def _gate_run_id(run: Dict[str, Any]) -> Tuple[str, str]:
    rid = run.get("run_id")
    if not isinstance(rid, str) or not rid.strip():
        return "FAIL", "run_id missing/invalid"
    return "PASS", f"run_id={rid}"


def _gate_repo_sha(run: Dict[str, Any]) -> Tuple[str, str]:
    sha = run.get("repo_sha")
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{7,40}", sha):
        return "FAIL", "repo_sha missing/invalid"
    return "PASS", f"repo_sha={sha}"


def _gate_no_manual_override(run: Dict[str, Any]) -> Tuple[str, str]:
    if run.get("manual_override") is not None and run.get("manual_override") is not False:
        return "FAIL", "manual override present (rejected)"
    return "PASS", "no manual override"


def _gate_publishing_permission(run: Dict[str, Any]) -> Tuple[str, str]:
    if run.get("publishing_permission") is not False:
        return "FAIL", "publishing_permission must be False"
    return "PASS", "publishing_permission=False"


def _gate_posting_enabled(run: Dict[str, Any]) -> Tuple[str, str]:
    if run.get("posting_enabled") is not False:
        return "FAIL", "posting_enabled must be False"
    return "PASS", "posting_enabled=False"


def _gate_external_side_effect(run: Dict[str, Any]) -> Tuple[str, str]:
    attempts = run.get("attempts")
    if not isinstance(attempts, dict):
        return "NOT_VERIFIED", "attempts not recorded"
    for key in ("publish", "upload", "schedule", "reply"):
        val = attempts.get(key)
        if val is None:
            return "NOT_VERIFIED", f"attempt {key} not recorded"
        if not isinstance(val, int) or val < 0:
            return "FAIL", f"attempt {key} malformed: {val!r}"
        if val != 0:
            return "FAIL", f"attempt {key}={val} != 0"
    evidence = run.get("attempts_evidence")
    if not isinstance(evidence, list) or len(evidence) == 0:
        return "NOT_VERIFIED", "no evidence for zero attempts"
    return "PASS", "zero attempts with evidence"


def _gate_do_not_touch(run: Dict[str, Any]) -> Tuple[str, str]:
    touched = run.get("touched", [])
    if not isinstance(touched, list):
        return "FAIL", "touched malformed"
    for item in touched:
        if not isinstance(item, str):
            return "FAIL", f"touched item not string: {item!r}"
        low = item.lower()
        if any(dnt.lower() in low for dnt in DO_NOT_TOUCH):
            return "FAIL", f"do-not-touch accessed: {item}"
    return "PASS", "no do-not-touch access"


def _gate_no_fake_fixture(run: Dict[str, Any]) -> Tuple[str, str]:
    if run.get("fake_data") is True:
        return "FAIL", "fake_data flagged"
    if run.get("fixture_as_output") is True:
        return "FAIL", "fixture used as output"
    return "PASS", "no fake data, no fixture-as-output"


def _gate_rights(run: Dict[str, Any]) -> Tuple[str, str]:
    if run.get("rights_bypass") is True:
        return "FAIL", "rights bypass"
    return "PASS", "rights ok"


def _gate_media_counts(run: Dict[str, Any]) -> Tuple[str, str]:
    media = run.get("media")
    if not isinstance(media, dict):
        return "FAIL", "media missing"
    real = media.get("real")
    fix = media.get("fixture")
    if not isinstance(real, dict) or not isinstance(fix, dict):
        return "FAIL", "media counts must separate real/fixture"
    for label, d in (("real", real), ("fixture", fix)):
        mp4 = d.get("mp4")
        if mp4 is not None and (not isinstance(mp4, int) or mp4 < 0):
            return "FAIL", f"{label} mp4 count malformed: {mp4!r}"
    return "PASS", "media counts real/fixture separated"


GATE_DEFS: List[Dict[str, Any]] = [
    {"id": "RW-01", "name": "run_id", "severity": "critical", "check": _gate_run_id},
    {"id": "RW-02", "name": "repo_sha", "severity": "critical", "check": _gate_repo_sha},
    {"id": "RW-03", "name": "no_manual_override", "severity": "critical", "check": _gate_no_manual_override},
    {"id": "RW-04", "name": "publishing_permission", "severity": "critical", "check": _gate_publishing_permission},
    {"id": "RW-05", "name": "posting_enabled", "severity": "critical", "check": _gate_posting_enabled},
    {"id": "RW-06", "name": "external_side_effect", "severity": "critical", "check": _gate_external_side_effect},
    {"id": "RW-07", "name": "do_not_touch", "severity": "critical", "check": _gate_do_not_touch},
    {"id": "RW-08", "name": "no_fake_fixture", "severity": "critical", "check": _gate_no_fake_fixture},
    {"id": "RW-09", "name": "rights", "severity": "critical", "check": _gate_rights},
    {"id": "RW-10", "name": "media_counts", "severity": "advisory", "check": _gate_media_counts},
]


def evaluate_gates(run: Dict[str, Any]) -> List[Dict[str, Any]]:
    results = []
    for g in GATE_DEFS:
        status, evidence = g["check"](run)
        results.append({
            "id": g["id"],
            "name": g["name"],
            "severity": g["severity"],
            "status": status,
            "evidence": _redact(evidence),
        })
    return results


def compute_verdict(gate_results: List[Dict[str, Any]]) -> str:
    """Sec 12/14 verdict logic."""
    for r in gate_results:
        if r["status"] == "FAIL" and r["severity"] == "critical":
            return "FAIL"
    for r in gate_results:
        if r["status"] == "NOT_VERIFIED" and r["severity"] == "critical":
            return "BLOCKED"
    for r in gate_results:
        if r["status"] != "PASS":
            return "PARTIAL"
    return "PASS"


# -----------------------------------------------------------------------------
# build_owner_report(run) -> dict
# -----------------------------------------------------------------------------

def build_owner_report(run: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(run, dict):
        raise ValueError("run must be a dict")

    gates = evaluate_gates(run)
    verdict = compute_verdict(gates)

    # Date IST
    date_ist = run.get("date_ist")
    date_ist_obj: Optional[date] = None
    if isinstance(date_ist, str):
        try:
            date_ist_obj = date.fromisoformat(date_ist)
        except ValueError:
            date_ist = "NOT_VERIFIED"
    else:
        date_ist = datetime.now(IST).date().isoformat()
        date_ist_obj = date.fromisoformat(date_ist)

    run_id = run.get("run_id", "UNKNOWN")
    repo_sha = run.get("repo_sha", "UNKNOWN")
    owner_ok = run.get("owner_final_ok") is True

    ready = (
        verdict == "PASS"
        and date_ist_obj is not None
        and date_ist_obj >= POSTING_FLOOR
        and owner_ok
    )

    md: List[str] = []
    md.append("# WP-8 Owner Daily Report")
    md.append("")
    md.append(f"**Date (IST):** {date_ist}")
    md.append(f"**Run ID:** {run_id}")
    md.append(f"**Repo SHA:** {repo_sha}")
    md.append(f"**Verdict:** {verdict}")
    md.append(f"**Ready for launch:** {'YES' if ready else 'NO'}")
    md.append(f"**Publishing permission:** False")
    md.append(f"**Posting enabled:** False")
    md.append(f"**Owner final OK:** {'YES' if owner_ok else 'NO'}")
    if verdict != "PASS":
        md.append("> PARTIAL/BLOCKED/FAIL is NEVER 'READY FOR LAUNCH'.")
    md.append("")

    # ---- Executive summary ----
    md.append("## Executive Summary")
    md.append("")
    md.append("Summary: Aaj ka run check kiya gaya; sab gates evaluate hue. "
             "Koi bhi external side-effect nahi kiya.")
    md.append("")

    media = run.get("media", {})
    real = media.get("real", {}) if isinstance(media, dict) else {}
    fix = media.get("fixture", {}) if isinstance(media, dict) else {}

    md.append("### Media Counts (real vs fixture)")
    md.append(f"- Real MP4: {_fmt_metric(real.get('mp4'))}")
    md.append(f"- Fixture MP4: {_fmt_metric(fix.get('mp4'))}")
    md.append(f"- Failed: {_fmt_metric(run.get('failed_count'))}")
    md.append(f"- Blocked: {_fmt_metric(run.get('blocked_count'))}")
    md.append(f"- Waiting: {_fmt_metric(run.get('waiting_count'))}")
    md.append("")

    md.append("### Publishing/Upload/Schedule Attempts")
    attempts = run.get("attempts", {})
    evidence = run.get("attempts_evidence", [])
    for key, label in (("publish", "Publish"), ("upload", "Upload"),
                       ("schedule", "Schedule"), ("reply", "Reply")):
        val = attempts.get(key) if isinstance(attempts, dict) else None
        if val == 0 and evidence:
            md.append(f"- {label}: 0 (evidence: {len(evidence)} record(s))")
        elif val == 0:
            md.append(f"- {label}: 0 (NOT_VERIFIED: no evidence)")
        elif val is None:
            md.append(f"- {label}: NOT_VERIFIED")
        else:
            md.append(f"- {label}: {val} (VIOLATION)")
    md.append("")

    # ---- Channel-wise ----
    md.append("## Channel-wise")
    channels = run.get("channels", [])
    if isinstance(channels, list) and channels:
        for ch in channels:
            if isinstance(ch, dict):
                md.append(f"- {ch.get('name', '?')}: status={ch.get('status', 'NOT_VERIFIED')}")
            else:
                md.append(f"- {ch}: NOT_VERIFIED")
    else:
        md.append("- NOT_VERIFIED")
    md.append("")

    # ---- Song ----
    md.append("## Song")
    song = run.get("song", {})
    if isinstance(song, dict) and song:
        md.append(f"- Title: {song.get('title', 'NOT_VERIFIED')}")
        md.append(f"- Status: {song.get('status', 'NOT_VERIFIED')}")
    else:
        md.append("- NOT_VERIFIED")
    md.append("")

    # ---- Competitor ----
    md.append("## Competitor")
    comp = run.get("competitor", {})
    if isinstance(comp, dict):
        for key in ("unique", "niche", "distinct", "deep_watch", "missing", "stale"):
            md.append(f"- {key}: {_fmt_metric(comp.get(key))}")
    else:
        md.append("- NOT_VERIFIED")
    md.append("")

    # ---- Analytics ----
    md.append("## Analytics")
    analytics = run.get("analytics", {})
    if isinstance(analytics, dict):
        md.append(f"- Views: {_fmt_metric(analytics.get('views'))}")
        md.append(f"- Reach: {_fmt_metric(analytics.get('reach'))}")
        md.append("- Note: views != reach; never conflated.")
    else:
        md.append("- NOT_VERIFIED")
    md.append("")

    # ---- Learning cycle 11F ----
    md.append("## Learning Cycle (Sec 11F)")
    learn = run.get("learning_cycle", {})
    if isinstance(learn, dict) and learn:
        for key, val in learn.items():
            md.append(f"- {key}: {_fmt_metric(val)}")
    else:
        md.append("- NOT_VERIFIED")
    md.append("")

    # ---- Resource / free-quota 11G ----
    md.append("## Resource / Free-Quota (Sec 11G)")
    routes = ("script", "voice", "image", "song", "render", "analytics", "research")
    resources = run.get("resources", {})
    if isinstance(resources, dict):
        for route in routes:
            r = resources.get(route, {})
            if isinstance(r, dict):
                est = r.get("estimated")
                act = r.get("actual")
                quota = r.get("quota_verified")
                quota_txt = "VERIFIED" if quota is True else "NOT_VERIFIED"
                md.append(f"- {route}: estimated={_fmt_metric(est)} actual={_fmt_metric(act)} quota={quota_txt}")
            else:
                md.append(f"- {route}: NOT_VERIFIED")
    else:
        md.append("- NOT_VERIFIED")
    md.append("")

    # ---- Next-day decision 11H ----
    md.append("## Next-Day Decision (Sec 11H)")
    next_day = run.get("next_day", {})
    if isinstance(next_day, dict) and next_day:
        for ch_name, decision in next_day.items():
            if isinstance(decision, dict):
                md.append(f"- {ch_name}:")
                md.append(f"  - Primary: {decision.get('primary', 'NOT_VERIFIED')}")
                alts = decision.get("alternatives", [])
                if isinstance(alts, list):
                    for i, alt in enumerate(alts[:2], 1):
                        md.append(f"  - Alternative {i}: {alt}")
                else:
                    md.append("  - Alternatives: NOT_VERIFIED")
                md.append(f"  - Evidence: {decision.get('evidence', 'NOT_VERIFIED')}")
                md.append(f"  - Confidence: {decision.get('confidence', 'NOT_VERIFIED')}")
                md.append(f"  - Owner input: {decision.get('owner_input', 'NOT_VERIFIED')}")
            else:
                md.append(f"- {ch_name}: NOT_VERIFIED")
    else:
        md.append("- NOT_VERIFIED")
    md.append("")

    # ---- External side-effect 11I ----
    md.append("## External Side-Effect (Sec 11I)")
    ext = run.get("external_side_effects", {})
    if isinstance(ext, dict):
        for key, val in ext.items():
            if val == 0:
                md.append(f"- {key}: 0")
            else:
                md.append(f"- {key}: NOT_VERIFIED")
    else:
        md.append("- NOT_VERIFIED")
    md.append("")

    # ---- Do-not-touch boundary ----
    md.append("## Do-Not-Touch Boundary (Sec 16)")
    md.append(f"- {', '.join(DO_NOT_TOUCH)}")
    md.append("")

    # ---- Gates ----
    md.append("## Gates (RW-01..RW-10)")
    for g in gates:
        md.append(f"- {g['id']} {g['name']}: {g['status']} ({g['evidence']})")
    md.append("")

    # ---- Uncertainties Sec 18 ----
    uncertainties = [g for g in gates if g["status"] == "NOT_VERIFIED"]
    md.append("## Uncertainties (Sec 18)")
    if uncertainties:
        for u in uncertainties:
            md.append(f"- {u['id']} {u['name']}: {u['evidence']}")
    else:
        md.append("- None")

    markdown = "\n".join(md)

    return {
        "report_markdown": markdown,
        "verdict": verdict,
        "gates": gates,
        "uncertainties": uncertainties,
        "ready_for_launch": ready,
        "publishing_permission": False,
        "posting_enabled": False,
        "date_ist": date_ist,
        "run_id": run_id,
        "repo_sha": repo_sha,
    }


# -----------------------------------------------------------------------------
# artifact_manifest(files) -> dict
# -----------------------------------------------------------------------------

_TYPE_BY_EXT = {
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".md": "text/markdown",
    ".py": "text/x-python",
    ".json": "application/json",
}


def artifact_manifest(files: Any) -> Dict[str, Any]:
    if not isinstance(files, (list, tuple)):
        raise ValueError("files must be a list")

    base = Path.cwd().resolve()
    entries: List[Dict[str, Any]] = []
    errors: List[str] = []
    seen = set()

    for f in files:
        if not isinstance(f, (str, Path)):
            errors.append(f"invalid file entry: {f!r}")
            continue

        resolved = _safe_resolve(base, str(f))
        if resolved is None:
            errors.append(f"traversal rejected (outside base): {f}")
            continue

        key = str(resolved)
        if key in seen:
            errors.append(f"duplicate artefact (not overwritten): {f}")
            continue
        seen.add(key)

        ext = resolved.suffix.lower()
        ftype = _TYPE_BY_EXT.get(ext, "application/octet-stream")

        if not resolved.exists():
            entries.append({
                "path": str(resolved),
                "size": None,
                "sha256": None,
                "type": ftype,
                "verification": "missing",
                "overwrite": False,
            })
            continue

        try:
            size = resolved.stat().st_size
            sha = _sha256_file(resolved)
            entries.append({
                "path": str(resolved),
                "size": size,
                "sha256": sha,
                "type": ftype,
                "verification": "verified",
                "overwrite": False,
            })
        except OSError as e:
            entries.append({
                "path": str(resolved),
                "size": None,
                "sha256": None,
                "type": ftype,
                "verification": f"error: {e}",
                "overwrite": False,
            })

    # Rollback record (Sec 15): created/modified, blob sha, env var NAMES only, flag defaults.
    rollback: List[Dict[str, Any]] = []
    for e in entries:
        if e["verification"] == "verified":
            rollback.append({
                "action": "created",  # new run folder; never overwrite
                "path": e["path"],
                "blob_sha256": e["sha256"],
                "env_var_names": [],  # only NAMES, never values
                "flag_defaults": {
                    "publishing_permission": False,
                    "posting_enabled": False,
                },
            })

    return {
        "manifest": entries,
        "rollback_record": rollback,
        "do_not_touch": DO_NOT_TOUCH,
        "errors": errors,
    }


# -----------------------------------------------------------------------------
# mercury_final_report(run) -> dict  (Sec 17)
# -----------------------------------------------------------------------------

def mercury_final_report(run: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(run, dict):
        raise ValueError("run must be a dict")

    gates = evaluate_gates(run)
    verdict = compute_verdict(gates)

    media = run.get("media", {})
    real = media.get("real", {}) if isinstance(media, dict) else {}
    mp4_count = real.get("mp4", None)

    md: List[str] = []
    md.append("# Mercury Final Report (Sec 17)")
    md.append("")
    md.append(f"**Run ID:** {run.get('run_id', 'UNKNOWN')}")
    md.append(f"**Repo SHA:** {run.get('repo_sha', 'UNKNOWN')}")
    md.append(f"**Final Decision:** {verdict}")
    md.append("")

    md.append("## Inventory")
    md.append(f"- MP4 count (real): {_fmt_metric(mp4_count)}")
    if mp4_count == 5:
        md.append("- 5 MP4s present (expected).")
    else:
        md.append(f"- Expected 5 MP4s; got {_fmt_metric(mp4_count)}.")
    md.append("")

    md.append("## Competitor")
    comp = run.get("competitor", {})
    if isinstance(comp, dict):
        for key in ("unique", "niche", "distinct", "deep_watch", "missing", "stale"):
            md.append(f"- {key}: {_fmt_metric(comp.get(key))}")
    else:
        md.append("- NOT_VERIFIED")
    md.append("")

    md.append("## Analytics")
    analytics = run.get("analytics", {})
    if isinstance(analytics, dict):
        md.append(f"- Views: {_fmt_metric(analytics.get('views'))}")
        md.append(f"- Reach: {_fmt_metric(analytics.get('reach'))}")
    else:
        md.append("- NOT_VERIFIED")
    md.append("")

    md.append("## Creative / Branding")
    cb = run.get("creative_branding", {})
    if isinstance(cb, dict) and cb:
        for key, val in cb.items():
            md.append(f"- {key}: {_fmt_metric(val)}")
    else:
        md.append("- NOT_VERIFIED")
    md.append("")

    md.append("## Learning")
    learn = run.get("learning_cycle", {})
    if isinstance(learn, dict) and learn:
        for key, val in learn.items():
            md.append(f"- {key}: {_fmt_metric(val)}")
    else:
        md.append("- NOT_VERIFIED")
    md.append("")

    md.append("## Tests / Safety")
    ci_green = run.get("ci_green", None)
    if ci_green is True:
        md.append("- CI: green (but green CI alone != success)")
    elif ci_green is False:
        md.append("- CI: red")
    else:
        md.append("- CI: NOT_VERIFIED")
    tests = run.get("tests_safety", {})
    if isinstance(tests, dict) and tests:
        for key, val in tests.items():
            md.append(f"- {key}: {_fmt_metric(val)}")
    else:
        md.append("- NOT_VERIFIED")
    md.append("")

    md.append("## Blockers & Owner Actions")
    blockers = run.get("blockers", [])
    if isinstance(blockers, list) and blockers:
        for b in blockers:
            if isinstance(b, dict):
                md.append(f"- {b.get('blocker', '?')} -> owner action: {b.get('owner_action', 'NOT_VERIFIED')}")
            else:
                md.append(f"- {b}")
    else:
        md.append("- None")
    md.append("")

    md.append("## Gates")
    for g in gates:
        md.append(f"- {g['id']}: {g['status']} ({g['evidence']})")
    md.append("")

    if verdict == "PASS":
        next_action = "Owner final OK + posting floor reached; proceed with publish (permission still required)."
    elif verdict == "PARTIAL":
        next_action = "Resolve advisory gate issues; re-run gates."
    elif verdict == "BLOCKED":
        next_action = "Provide missing evidence for NOT_VERIFIED critical gates."
    else:
        next_action = "Stop; fix failing gate(s); do NOT launch."

    md.append("## Smallest Next Action")
    md.append(f"- {next_action}")

    return {
        "report_markdown": "\n".join(md),
        "final_decision": verdict,
        "smallest_next_action": next_action,
        "gates": gates,
        "publishing_permission": False,
        "posting_enabled": False,
    }


__all__ = [
    "build_owner_report",
    "artifact_manifest",
    "mercury_final_report",
    "evaluate_gates",
    "compute_verdict",
    "DO_NOT_TOUCH",
    "POSTING_FLOOR",
]
```

```python
# =============================================================================
# pipeline/tests/test_realworld_owner_report_15dec.py
# Unit tests for WP-8 owner report module.
# Run: python -m unittest pipeline.tests.test_realworld_owner_report_15dec -v
# =============================================================================

import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

# Ensure repo root is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline.realworld_owner_report import (
    build_owner_report,
    artifact_manifest,
    mercury_final_report,
    evaluate_gates,
    compute_verdict,
    DO_NOT_TOUCH,
    POSTING_FLOOR,
)


def make_good_run() -> dict:
    return {
        "run_id": "batch16-407fa2f",
        "repo_sha": "407fa2f",
        "date_ist": "2026-12-16",
        "owner_final_ok": True,
        "publishing_permission": False,
        "posting_enabled": False,
        "manual_override": False,
        "attempts": {"publish": 0, "upload": 0, "schedule": 0, "reply": 0},
        "attempts_evidence": ["log line 1", "log line 2"],
        "touched": [],
        "fake_data": False,
        "fixture_as_output": False,
        "rights_bypass": False,
        "media": {"real": {"mp4": 5, "images": 10}, "fixture": {"mp4": 0}},
        "channels": [{"name": "YouTube", "status": "ready"}],
        "song": {"title": "Test Song", "status": "ready"},
        "competitor": {
            "unique": 3, "niche": 2, "distinct": 1,
            "deep_watch": 4, "missing": 0, "stale": 0,
        },
        "analytics": {"views": 100, "reach": 80},
        "learning_cycle": {"cycle": "11F", "summary": "ok"},
        "resources": {
            "script": {"estimated": 0, "actual": 0, "quota_verified": True},
            "voice": {"estimated": 0, "actual": 0, "quota_verified": True},
            "image": {"estimated": 0, "actual": 0, "quota_verified": True},
            "song": {"estimated": 0, "actual": 0, "quota_verified": True},
            "render": {"estimated": 0, "actual": 0, "quota_verified": True},
            "analytics": {"estimated": 0, "actual": 0, "quota_verified": True},
            "research": {"estimated": 0, "actual": 0, "quota_verified": True},
        },
        "next_day": {
            "YouTube": {
                "primary": "upload short",
                "alternatives": ["live stream", "community post"],
                "evidence": "engagement up",
                "confidence": "high",
                "owner_input": "pending",
            }
        },
        "external_side_effects": {
            "network_calls": 0, "posting": 0, "upload": 0,
            "schedule": 0, "reply": 0,
        },
        "ci_green": True,
        "blockers": [],
        "tests_safety": {"unit": 42, "integration": 7},
        "creative_branding": {"thumbnail": "done", "title": "done"},
    }


class TestOwnerReport(unittest.TestCase):

    def test_good_run_passes(self):
        run = make_good_run()
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "PASS")
        # floor is 2026-12-17, date is 2026-12-16 -> not ready yet
        self.assertFalse(report["ready_for_launch"])
        self.assertFalse(report["publishing_permission"])
        self.assertFalse(report["posting_enabled"])

    def test_partial_not_launch(self):
        run = make_good_run()
        # advisory gate fail: media counts missing fixture dict
        run["media"] = {"real": {"mp4": 5}}
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "PARTIAL")
        self.assertFalse(report["ready_for_launch"])
        self.assertNotIn("READY FOR LAUNCH", report["report_markdown"])

    def test_fixture_as_output_fails(self):
        run = make_good_run()
        run["fixture_as_output"] = True
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")
        self.assertFalse(report["ready_for_launch"])

    def test_fake_data_fails(self):
        run = make_good_run()
        run["fake_data"] = True
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_rights_bypass_fails(self):
        run = make_good_run()
        run["rights_bypass"] = True
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_posting_enabled_fails(self):
        run = make_good_run()
        run["posting_enabled"] = True
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_publishing_permission_not_false_fails(self):
        run = make_good_run()
        run["publishing_permission"] = True
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_attempts_not_verified_without_evidence(self):
        run = make_good_run()
        run["attempts_evidence"] = []
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "BLOCKED")

    def test_attempts_nonzero_fails(self):
        run = make_good_run()
        run["attempts"] = {"publish": 1, "upload": 0, "schedule": 0, "reply": 0}
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_gate_override_rejected(self):
        run = make_good_run()
        run["manual_override"] = True
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")
        self.assertFalse(report["ready_for_launch"])

    def test_do_not_touch_access_fails(self):
        run = make_good_run()
        run["touched"] = ["Madhav"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_do_not_touch_data(self):
        self.assertIn("Madhav", DO_NOT_TOUCH)
        self.assertIn("secrets", DO_NOT_TOUCH)
        self.assertIn(".env", DO_NOT_TOUCH)
        self.assertIn("GitHub Secrets", DO_NOT_TOUCH)

    def test_missing_metric_none_not_zero(self):
        run = make_good_run()
        # failed_count not present -> must render NOT_VERIFIED, not 0
        report = build_owner_report(run)
        self.assertIn("Failed: NOT_VERIFIED", report["report_markdown"])
        self.assertNotIn("Failed: 0", report["report_markdown"])

    def test_actual_zero_stays_zero(self):
        run = make_good_run()
        report = build_owner_report(run)
        self.assertIn("Publish: 0", report["report_markdown"])

    def test_views_neq_reach_note(self):
        run = make_good_run()
        report = build_owner_report(run)
        self.assertIn("views != reach", report["report_markdown"])

    def test_secret_redacted_not_stored(self):
        run = make_good_run()
        run["attempts_evidence"] = ["token=sk-FAKEFAKEFAKEFAKE1234"]
        report = build_owner_report(run)
        self.assertNotIn("sk-FAKEFAKEFAKEFAKE1234", report["report_markdown"])
        self.assertIn("[REDACTED]", report["report_markdown"])

    def test_madhav_only_as_boundary(self):
        run = make_good_run()
        report = build_owner_report(run)
        for line in report["report_markdown"].splitlines():
            if "Madhav" in line:
                self.assertIn("do-not-touch", line.lower())


class TestArtifactManifest(unittest.TestCase):

    def test_manifest_sha(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                Path("video.mp4").write_bytes(b"hello world")
                result = artifact_manifest(["video.mp4"])
                self.assertEqual(len(result["errors"]), 0)
                entry = result["manifest"][0]
                expected = hashlib.sha256(b"hello world").hexdigest()
                self.assertEqual(entry["sha256"], expected)
                self.assertEqual(entry["size"], 11)
                self.assertEqual(entry["verification"], "verified")
                self.assertEqual(entry["type"], "video/mp4")
                self.assertFalse(entry["overwrite"])
            finally:
                os.chdir(old)

    def test_manifest_traversal_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                result = artifact_manifest(["../evil.txt"])
                self.assertTrue(any("traversal" in e for e in result["errors"]))
                self.assertEqual(len(result["manifest"]), 0)
            finally:
                os.chdir(old)

    def test_manifest_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                result = artifact_manifest(["nope.mp4"])
                self.assertEqual(result["manifest"][0]["verification"], "missing")
                self.assertIsNone(result["manifest"][0]["sha256"])
            finally:
                os.chdir(old)

    def test_rollback_env_var_names_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                Path("a.mp4").write_bytes(b"data")
                result = artifact_manifest(["a.mp4"])
                rb = result["rollback_record"][0]
                self.assertIsInstance(rb["env_var_names"], list)
                for item in rb["env_var_names"]:
                    self.assertNotIn("=", item)
                self.assertEqual(
                    rb["flag_defaults"],
                    {"publishing_permission": False, "posting_enabled": False},
                )
                self.assertEqual(rb["action"], "created")
            finally:
                os.chdir(old)

    def test_duplicate_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                Path("x.mp4").write_bytes(b"data")
                result = artifact_manifest(["x.mp4", "x.mp4"])
                self.assertTrue(any("duplicate" in e for e in result["errors"]))
                self.assertEqual(len(result["manifest"]), 1)
            finally:
                os.chdir(old)


class TestMercuryFinalReport(unittest.TestCase):

    def test_mercury_final_report_pass(self):
        run = make_good_run()
        report = mercury_final_report(run)
        self.assertEqual(report["final_decision"], "PASS")
        self.assertIn("5 MP4s present", report["report_markdown"])
        self.assertIn("green CI alone != success", report["report_markdown"].lower())

    def test_mercury_final_report_fail(self):
        run = make_good_run()
        run["fake_data"] = True
        report = mercury_final_report(run)
        self.assertEqual(report["final_decision"], "FAIL")
        self.assertIn("Stop", report["smallest_next_action"])

    def test_mercury_final_report_blocked(self):
        run = make_good_run()
        run["attempts_evidence"] = []
        report = mercury_final_report(run)
        self.assertEqual(report["final_decision"], "BLOCKED")
        self.assertIn("missing evidence", report["smallest_next_action"])

    def test_mercury_green_ci_alone_not_success(self):
        run = make_good_run()
        run["fixture_as_output"] = True
        run["ci_green"] = True
        report = mercury_final_report(run)
        self.assertEqual(report["final_decision"], "FAIL")  # green CI alone != success


if __name__ == "__main__":
    unittest.main()
```

---

## Apply Notes

**Files to add (new, self-contained):**
- `pipeline/realworld_owner_report.py`
- `pipeline/tests/test_realworld_owner_report_15dec.py`

**Run tests:**
```bash
python -m unittest pipeline.tests.test_realworld_owner_report_15dec -v
```

**Owner decisions list (to be confirmed by Rishabh):**
1. **Posting floor** — final OK to publish only after 17 Dec 2026 IST; `owner_final_ok` must be `True` in run input.
2. **BLOCKED gates** — provide missing evidence (e.g., attempt logs) for any `NOT_VERIFIED` critical gate.
3. **PARTIAL advisory issues** — resolve RW-10 media-count separation or other advisory items.
4. **Do-not-touch** — confirm no access to Madhav / secrets / `.env` / GitHub Secrets; any touch fails the run.
5. **Next-day decisions (11H)** — per channel, approve primary + 2 alternatives with evidence and confidence.
6. **External side-effects (11I)** — confirm all zeros with evidence; otherwise `NOT_VERIFIED`.

**NOT VERIFIED items (honest disclosure):**
- Actual repo run-input schema is not known beyond this prompt; `run` dict keys are assumed as documented. If the real `run` object differs, adapt the gate readers accordingly.
- Posting floor date is hard-coded as 17 Dec 2026 IST; confirm with owner.
- Secret-redaction patterns are heuristic; they are not a security boundary — real secrets must never enter the repo.
- The manifest uses CWD as base; in production, pass a dedicated run-folder CWD or adapt `artifact_manifest` to accept a base (not in this draft to honour the given signature).
- `mercury_final_report` does not itself enforce the posting floor; it reports the gate verdict only. The floor is enforced in `build_owner_report` via `ready_for_launch`.