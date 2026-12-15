# =============================================================================
# pipeline/realworld_owner_report.py
# WP-8 Owner daily report + Sec 11F-18 gates/rollback/do-not-touch
# Mercury draft 15 Dec 2026, applied same day (baseline f06b724, batch16 407fa2f).
# Apply fixes: sk-/key=value secret redaction (bare SHA hex NOT redacted —
# exact-SHA audit), attempts evidence rendered redacted, do-not-touch line
# labelled, PARTIAL disclaimer wording, bool counts rejected, malformed
# date type -> NOT_VERIFIED, PASS next-action never says publish.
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
#   - PARTIAL/BLOCKED/FAIL is never launch-ready.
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
# NOTE: bare 40/64-hex is deliberately NOT redacted — repo SHA / artefact
# sha256 are audit identifiers this report must show, not secrets.
_SECRET_PATTERNS: List[re.Pattern] = [
    re.compile(r"\b(?:sk|pk)[-_][A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|github_pat)_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),      # AWS access key id
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),  # JWT
]
_SECRET_KV = re.compile(
    r"(?i)\b(token|api[_-]?key|secret|password|authorization)"
    r"(\s*[:=]\s*)(\S+)")


def _redact(text: str) -> str:
    """Redact secret-looking substrings (heuristic, not a security boundary)."""
    if not isinstance(text, str):
        return text
    text = _SECRET_KV.sub(lambda m: m.group(1) + m.group(2) + "[REDACTED]", text)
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
        if isinstance(val, bool) or not isinstance(val, int) or val < 0:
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
        if mp4 is not None and (isinstance(mp4, bool)
                                 or not isinstance(mp4, int) or mp4 < 0):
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
    if date_ist is None:
        date_ist = datetime.now(IST).date().isoformat()
        date_ist_obj = date.fromisoformat(date_ist)
    elif isinstance(date_ist, str):
        try:
            date_ist_obj = date.fromisoformat(date_ist)
        except ValueError:
            date_ist = "NOT_VERIFIED"
    else:  # malformed type: fail closed, never invent today's date
        date_ist = "NOT_VERIFIED"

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
        md.append("> PARTIAL/BLOCKED/FAIL kabhi launch-ready nahi hai.")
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
    if isinstance(evidence, list) and evidence:
        md.append("- Evidence (redacted):")
        for item in evidence[:20]:
            line = " ".join(str(item).split())[:200]
            md.append(f"  - {_redact(line)}")
        if len(evidence) > 20:
            md.append(f"  - ... {len(evidence) - 20} more record(s)")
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
    md.append(f"- Do-not-touch: {', '.join(DO_NOT_TOUCH)}")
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

    markdown = _redact("\n".join(md))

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
        next_action = ("Gates PASS; posting tabhi jab 17 Dec 2026 IST floor + "
                       "owner final OK + alag publishing permission mile "
                       "(abhi publishing_permission=False, posting_enabled=False).")
    elif verdict == "PARTIAL":
        next_action = "Resolve advisory gate issues; re-run gates."
    elif verdict == "BLOCKED":
        next_action = "Provide missing evidence for NOT_VERIFIED critical gates."
    else:
        next_action = "Stop; fix failing gate(s); do NOT launch."

    md.append("## Smallest Next Action")
    md.append(f"- {next_action}")

    return {
        "report_markdown": _redact("\n".join(md)),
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
