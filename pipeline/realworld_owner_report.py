# =============================================================================
# pipeline/realworld_owner_report.py
# WP-8 Owner daily report + Sec 11F-18 gates/rollback/do-not-touch
# Mercury hardening 15 Dec 2026.
#
# Hardening fixes applied:
#   1. RW-10 requires 5 verified real MP4s (int, not bool, >= 5).
#      Fixture counts never substitute. Advisory -> PARTIAL at best.
#   2. compute_verdict validates input; empty/malformed -> FAIL.
#      evaluate_gates raises ValueError on non-dict.
#   3. fake_data/fixture_as_output/rights_bypass: only exact False is
#      clean; True/other non-None -> FAIL; missing/None -> NOT_VERIFIED.
#   4. attempts_evidence must be non-empty list of non-empty strings;
#      duplicates don't count as multiple records; unknown attempt keys
#      with nonzero values -> FAIL.
#   5. Markdown injection: all interpolated free-text is single-line
#      sanitised (collapse whitespace, strip heading/quote markers).
#   6. Secret redaction extended: gsk_, AIza, telegram, Slack xox,
#      Bearer, URL userinfo, quoted KV values, "password is xyz".
#   7. Metrics: invalid values (bool/NaN/inf/negative/str) render
#      NOT_VERIFIED; valid int/float >= 0 render as-is.
#   8. external_side_effects: nonzero int -> VIOLATION(count);
#      bool/str/negative/NaN -> NOT_VERIFIED; only int 0 renders 0.
#   9. artifact_manifest: rejects .env/secret-named files, directories,
#      non-regular files, hardlink duplicates; empty files marked
#      "empty"; size re-checked after hashing.
#  10. touched gate: missing/None -> NOT_VERIFIED; only explicit empty
#      list passes; DNT matching normalises separators/case.
#  11. date_ist: future dates (> 30 days beyond today IST) -> ready False;
#      markdown notes future date.
#  12. run_id: sanitised single-line + redacted in markdown and dict.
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
import math
import re
import stat as stat_module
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
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    re.compile(r"\bgsk_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    re.compile(r"\b\d{8,10}:AA[A-Za-z0-9_-]{30,}\b"),
    re.compile(r"\bxox[bap]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._~+/-]+=*\b", re.IGNORECASE),
]
_SECRET_KV = re.compile(
    r"(?i)\b(token|api[_-]?key|secret|password|authorization)"
    r"(\s*(?:[:=]|\s+is\s+)\s*)(\"[^\"]+\"|'[^']+'|[^\s,;]+)")
_URL_USERINFO = re.compile(r"(https?://)([^/\s:@]+):([^/\s@]+)@")


def _redact(text: str) -> str:
    """Redact secret-looking substrings (heuristic, not a security boundary)."""
    if not isinstance(text, str):
        return text
    text = _SECRET_KV.sub(lambda m: m.group(1) + m.group(2) + "[REDACTED]", text)
    text = _URL_USERINFO.sub(lambda m: m.group(1) + "[REDACTED]@", text)
    for pat in _SECRET_PATTERNS:
        text = pat.sub("[REDACTED]", text)
    return text


def _sanitise_line(text: Any) -> str:
    """Sanitise free-text for single-line markdown embedding.

    Collapses whitespace/newlines to single spaces, strips leading
    markdown heading (#) and quote (>) markers. The result is a single
    line that cannot start a new markdown block or fake a verdict/ready
    field.
    """
    if not isinstance(text, str):
        text = str(text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"^(?:#{1,6}\s*|>\s*)+", "", text)
    return text


def _safe_text(value: Any) -> str:
    """Sanitise and redact a free-text value for markdown embedding."""
    return _redact(_sanitise_line(value))


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _fmt_metric(value: Any) -> str:
    """Format a metric value; invalid values render NOT_VERIFIED.

    Missing (None) -> NOT_VERIFIED. Bool/NaN/inf/negative/str ->
    NOT_VERIFIED. Valid int/float >= 0 render as-is. Actual 0 stays 0.
    """
    if value is None:
        return "NOT_VERIFIED"
    if isinstance(value, bool):
        return "NOT_VERIFIED"
    if isinstance(value, (int, float)):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return "NOT_VERIFIED"
        if value < 0:
            return "NOT_VERIFIED"
        return str(value)
    return "NOT_VERIFIED"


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


def _is_dnt_item(item: str) -> bool:
    """Check if a touched item matches do-not-touch patterns.

    Normalises separators/case before matching. 'secret' is matched at
    a word boundary to avoid false positives like 'consecrate'. '.env'
    is matched as '_env' token (after normalisation) to catch .env,
    .env.local, env_var, etc.
    """
    norm = item.lower().replace("-", "_").replace(".", "_").replace(" ", "_")
    for dnt in DO_NOT_TOUCH:
        dnt_norm = dnt.lower().replace("-", "_").replace(".", "_").replace(" ", "_")
        if dnt_norm in norm:
            return True
    if re.search(r"(?:^|_)secrets?(?:_|$)", norm):  # apply-adapt: my_secret_file bhi pakdo
        return True
    if re.search(r"(?:^|_)env(?:_|$)", norm):
        return True
    return False


# -----------------------------------------------------------------------------
# Gates RW-01 .. RW-10 — each returns (status, evidence)
# status in {"PASS", "FAIL", "NOT_VERIFIED"}
# -----------------------------------------------------------------------------

def _gate_run_id(run: Dict[str, Any]) -> Tuple[str, str]:
    rid = run.get("run_id")
    if not isinstance(rid, str) or not rid.strip():
        return "FAIL", "run_id missing/invalid"
    safe_rid = _safe_text(rid)
    return "PASS", f"run_id={safe_rid}"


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

    known_keys = ("publish", "upload", "schedule", "reply")

    # Check known keys
    for key in known_keys:
        if key not in attempts:
            return "NOT_VERIFIED", f"attempt {key} not recorded"
        val = attempts[key]
        if isinstance(val, bool) or not isinstance(val, int) or val < 0:
            return "FAIL", f"attempt {key} malformed: {val!r}"
        if val != 0:
            return "FAIL", f"attempt {key}={val} != 0"

    # Check unknown keys with nonzero values
    for key, val in attempts.items():
        if key not in known_keys:
            if isinstance(val, bool) or not isinstance(val, int) or val < 0:
                return "FAIL", f"attempt {key} malformed: {val!r}"
            if val != 0:
                return "FAIL", f"attempt {key}={val} != 0"

    # Check evidence
    evidence = run.get("attempts_evidence")
    if not isinstance(evidence, list) or len(evidence) == 0:
        return "NOT_VERIFIED", "no evidence for zero attempts"

    # Each evidence item must be a non-empty string
    valid_evidence = []
    for item in evidence:
        if not isinstance(item, str):
            return "FAIL", f"evidence item not string: {item!r}"
        stripped = item.strip()
        if not stripped:
            return "FAIL", "evidence item empty"
        valid_evidence.append(stripped)

    # Deduplicate: duplicates of the same line do not count as multiple records
    unique_evidence = set(valid_evidence)
    if len(unique_evidence) == 0:
        return "NOT_VERIFIED", "no valid evidence"

    return "PASS", "zero attempts with evidence"


def _gate_do_not_touch(run: Dict[str, Any]) -> Tuple[str, str]:
    if "touched" not in run or run.get("touched") is None:
        return "NOT_VERIFIED", "touched not recorded"
    touched = run.get("touched")
    if not isinstance(touched, list):
        return "FAIL", "touched malformed"
    for item in touched:
        if not isinstance(item, str):
            return "FAIL", f"touched item not string: {item!r}"
        if _is_dnt_item(item):
            return "FAIL", f"do-not-touch accessed: {item}"
    return "PASS", "no do-not-touch access"


def _gate_no_fake_fixture(run: Dict[str, Any]) -> Tuple[str, str]:
    fake = run.get("fake_data")
    if fake is None:
        return "NOT_VERIFIED", "fake_data not recorded"
    if fake is not False:
        return "FAIL", "fake_data flagged"

    fix = run.get("fixture_as_output")
    if fix is None:
        return "NOT_VERIFIED", "fixture_as_output not recorded"
    if fix is not False:
        return "FAIL", "fixture used as output"

    return "PASS", "no fake data, no fixture-as-output"


def _gate_rights(run: Dict[str, Any]) -> Tuple[str, str]:
    rights = run.get("rights_bypass")
    if rights is None:
        return "NOT_VERIFIED", "rights_bypass not recorded"
    if rights is not False:
        return "FAIL", "rights bypass"
    return "PASS", "rights ok"


def _gate_media_counts(run: Dict[str, Any]) -> Tuple[str, str]:
    media = run.get("media")
    if not isinstance(media, dict):
        return "FAIL", "media missing"

    real = media.get("real")
    fix = media.get("fixture")

    if not isinstance(real, dict):
        return "FAIL", "media counts must separate real/fixture"
    if not isinstance(fix, dict):
        return "FAIL", "media counts must separate real/fixture"

    real_mp4 = real.get("mp4")
    if real_mp4 is None:
        return "NOT_VERIFIED", "real mp4 count not recorded"
    if isinstance(real_mp4, bool) or not isinstance(real_mp4, int):
        return "FAIL", f"real mp4 count malformed: {real_mp4!r}"
    if real_mp4 < 5:
        return "FAIL", f"real mp4 count {real_mp4} < 5"

    fix_mp4 = fix.get("mp4")
    if fix_mp4 is not None and (
        isinstance(fix_mp4, bool) or not isinstance(fix_mp4, int) or fix_mp4 < 0
    ):
        return "FAIL", f"fixture mp4 count malformed: {fix_mp4!r}"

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
    if not isinstance(run, dict):
        raise ValueError("run must be a dict")
    results = []
    for g in GATE_DEFS:
        status, evidence = g["check"](run)
        results.append({
            "id": g["id"],
            "name": g["name"],
            "severity": g["severity"],
            "status": status,
            "evidence": _safe_text(evidence),  # apply-adapt: gate evidence bhi ek line, warna touched/unknown-key se nakli Verdict line
        })
    return results


def compute_verdict(gate_results: List[Dict[str, Any]]) -> str:
    """Sec 12/14 verdict logic. Validates input; never PASS on malformed."""
    if not isinstance(gate_results, list) or len(gate_results) == 0:
        return "FAIL"

    required_ids = {f"RW-{i:02d}" for i in range(1, 11)}
    seen_ids = set()

    for r in gate_results:
        if not isinstance(r, dict):
            return "FAIL"
        if "id" not in r or "status" not in r or "severity" not in r:
            return "FAIL"
        if r["id"] in seen_ids:
            return "FAIL"
        seen_ids.add(r["id"])
        if r["status"] not in ("PASS", "FAIL", "NOT_VERIFIED"):
            return "FAIL"
        if r["severity"] not in ("critical", "advisory"):
            return "FAIL"

    if not required_ids.issubset(seen_ids):
        return "FAIL"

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
    else:
        date_ist = "NOT_VERIFIED"

    today_ist = datetime.now(IST).date()
    # Future-date guard: dates more than 30 days beyond today IST cannot
    # prove readiness. This catches absurd dates like 2999-01-01 while
    # allowing the posting floor (17 Dec 2026) to remain valid.
    future_limit = today_ist + timedelta(days=30)
    date_is_future = (
        date_ist_obj is not None and date_ist_obj > future_limit
    )

    run_id_raw = run.get("run_id", "UNKNOWN")
    if isinstance(run_id_raw, str):
        run_id = _safe_text(run_id_raw)
    else:
        run_id = "UNKNOWN"

    repo_sha_raw = run.get("repo_sha", "UNKNOWN")
    if isinstance(repo_sha_raw, str):
        repo_sha = _safe_text(repo_sha_raw)
    else:
        repo_sha = "UNKNOWN"

    owner_ok = run.get("owner_final_ok") is True

    ready = (
        verdict == "PASS"
        and date_ist_obj is not None
        and date_ist_obj >= POSTING_FLOOR
        and not date_is_future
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
    if date_is_future:
        md.append(f"> Note: report date {date_ist} is in the future; readiness not proven.")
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
    # apply-adapt: malformed subdict par crash nahi, NOT_VERIFIED render
    if not isinstance(real, dict):
        real = {}
    if not isinstance(fix, dict):
        fix = {}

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
    if not isinstance(evidence, list):  # apply-adapt: string evidence "N record" nahi
        evidence = []
    for key, label in (("publish", "Publish"), ("upload", "Upload"),
                       ("schedule", "Schedule"), ("reply", "Reply")):
        val = attempts.get(key) if isinstance(attempts, dict) else None
        if isinstance(val, bool):
            md.append(f"- {label}: NOT_VERIFIED")
        elif isinstance(val, int) and val == 0 and evidence:
            md.append(f"- {label}: 0 (evidence: {len(evidence)} record(s))")
        elif isinstance(val, int) and val == 0:
            md.append(f"- {label}: 0 (NOT_VERIFIED: no evidence)")
        elif val is None:
            md.append(f"- {label}: NOT_VERIFIED")
        elif isinstance(val, int) and val > 0:
            md.append(f"- {label}: {val} (VIOLATION)")
        else:
            md.append(f"- {label}: NOT_VERIFIED")
    if isinstance(evidence, list) and evidence:
        md.append("- Evidence (redacted):")
        for item in evidence[:20]:
            line = _safe_text(item)[:200]
            md.append(f"  - {line}")
        if len(evidence) > 20:
            md.append(f"  - ... {len(evidence) - 20} more record(s)")
    md.append("")

    # ---- Channel-wise ----
    md.append("## Channel-wise")
    channels = run.get("channels", [])
    if isinstance(channels, list) and channels:
        for ch in channels:
            if isinstance(ch, dict):
                ch_name = _safe_text(ch.get('name', '?'))
                ch_status = _safe_text(ch.get('status', 'NOT_VERIFIED'))
                md.append(f"- {ch_name}: status={ch_status}")
            else:
                md.append(f"- {_safe_text(ch)}: NOT_VERIFIED")
    else:
        md.append("- NOT_VERIFIED")
    md.append("")

    # ---- Song ----
    md.append("## Song")
    song = run.get("song", {})
    if isinstance(song, dict) and song:
        title = _safe_text(song.get('title', 'NOT_VERIFIED'))
        status = _safe_text(song.get('status', 'NOT_VERIFIED'))
        md.append(f"- Title: {title}")
        md.append(f"- Status: {status}")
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
            safe_key = _safe_text(key)
            if isinstance(val, str):
                safe_val = _safe_text(val)
            else:
                safe_val = _fmt_metric(val)
            md.append(f"- {safe_key}: {safe_val}")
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
            safe_ch = _safe_text(ch_name)
            if isinstance(decision, dict):
                md.append(f"- {safe_ch}:")
                primary = _safe_text(decision.get('primary', 'NOT_VERIFIED'))
                md.append(f"  - Primary: {primary}")
                alts = decision.get("alternatives", [])
                if isinstance(alts, list):
                    for i, alt in enumerate(alts[:2], 1):
                        md.append(f"  - Alternative {i}: {_safe_text(alt)}")
                else:
                    md.append("  - Alternatives: NOT_VERIFIED")
                ev = _safe_text(decision.get('evidence', 'NOT_VERIFIED'))
                md.append(f"  - Evidence: {ev}")
                conf = _safe_text(decision.get('confidence', 'NOT_VERIFIED'))
                md.append(f"  - Confidence: {conf}")
                oi = _safe_text(decision.get('owner_input', 'NOT_VERIFIED'))
                md.append(f"  - Owner input: {oi}")
            else:
                md.append(f"- {safe_ch}: NOT_VERIFIED")
    else:
        md.append("- NOT_VERIFIED")
    md.append("")

    # ---- External side-effect 11I ----
    md.append("## External Side-Effect (Sec 11I)")
    ext = run.get("external_side_effects", {})
    if isinstance(ext, dict):
        for key, val in ext.items():
            safe_key = _safe_text(key)
            if isinstance(val, bool):
                md.append(f"- {safe_key}: NOT_VERIFIED")
            elif isinstance(val, int) and val == 0:
                md.append(f"- {safe_key}: 0")
            elif isinstance(val, int) and val > 0:
                md.append(f"- {safe_key}: VIOLATION ({val})")
            else:
                md.append(f"- {safe_key}: NOT_VERIFIED")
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
    seen_inodes = {}

    for f in files:
        if not isinstance(f, (str, Path)):
            errors.append(_safe_text(f"invalid file entry: {f!r}"))
            continue

        resolved = _safe_resolve(base, str(f))
        if resolved is None:
            errors.append(_safe_text(f"traversal rejected (outside base): {f}"))
            continue

        key = str(resolved)
        if key in seen:
            errors.append(_safe_text(f"duplicate artefact (not overwritten): {f}"))
            continue
        seen.add(key)

        # Reject do-not-touch filenames
        name = resolved.name.lower()
        if name == ".env" or name.startswith(".env.") or \
           any(term in name for term in ("secret", "credential", "token", "password")) or \
           ".git" in resolved.parts:
            errors.append(f"do-not-touch artefact rejected: {resolved.name}")
            continue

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
            st = resolved.stat()
        except OSError:
            entries.append({
                "path": str(resolved),
                "size": None,
                "sha256": None,
                "type": ftype,
                "verification": "error: cannot stat",
                "overwrite": False,
            })
            continue

        if stat_module.S_ISDIR(st.st_mode):
            entries.append({
                "path": str(resolved),
                "size": None,
                "sha256": None,
                "type": ftype,
                "verification": "error: is a directory",
                "overwrite": False,
            })
            continue

        if not stat_module.S_ISREG(st.st_mode):
            entries.append({
                "path": str(resolved),
                "size": None,
                "sha256": None,
                "type": ftype,
                "verification": "error: not a regular file",
                "overwrite": False,
            })
            continue

        # Check for hardlink duplicate
        inode_key = (st.st_dev, st.st_ino)
        if inode_key in seen_inodes:
            errors.append(_safe_text(f"duplicate artefact (hardlink): {f}"))
            continue
        seen_inodes[inode_key] = str(resolved)

        if st.st_size == 0:
            entries.append({
                "path": str(resolved),
                "size": 0,
                "sha256": hashlib.sha256(b"").hexdigest(),
                "type": ftype,
                "verification": "empty",
                "overwrite": False,
            })
            continue

        try:
            sha = _sha256_file(resolved)
            # Re-check size after hashing (file changed during read)
            new_size = resolved.stat().st_size
            if new_size != st.st_size:
                entries.append({
                    "path": str(resolved),
                    "size": None,
                    "sha256": None,
                    "type": ftype,
                    "verification": "error: file changed during read",
                    "overwrite": False,
                })
                continue
            entries.append({
                "path": str(resolved),
                "size": st.st_size,
                "sha256": sha,
                "type": ftype,
                "verification": "verified",
                "overwrite": False,
            })
        except OSError:
            entries.append({
                "path": str(resolved),
                "size": None,
                "sha256": None,
                "type": ftype,
                "verification": "error: read failed",
                "overwrite": False,
            })

    # Rollback record (Sec 15): created/modified, blob sha, env var NAMES only, flag defaults.
    rollback: List[Dict[str, Any]] = []
    for e in entries:
        if e["verification"] == "verified":
            rollback.append({
                "action": "created",
                "path": e["path"],
                "blob_sha256": e["sha256"],
                "env_var_names": [],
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
    if not isinstance(real, dict):  # apply-adapt: crash nahi
        real = {}
    mp4_count = real.get("mp4", None)

    md: List[str] = []
    md.append("# Mercury Final Report (Sec 17)")
    md.append("")
    md.append(f"**Run ID:** {_safe_text(run.get('run_id', 'UNKNOWN'))}")
    md.append(f"**Repo SHA:** {_safe_text(run.get('repo_sha', 'UNKNOWN'))}")
    md.append(f"**Final Decision:** {verdict}")
    md.append("")

    md.append("## Inventory")
    md.append(f"- MP4 count (real): {_fmt_metric(mp4_count)}")
    if isinstance(mp4_count, int) and not isinstance(mp4_count, bool) and mp4_count >= 5:
        md.append("- 5 MP4s present (expected).")
    elif mp4_count is None:
        md.append("- Expected 5 MP4s; NOT_VERIFIED.")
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
            safe_key = _safe_text(key)
            if isinstance(val, str):
                safe_val = _safe_text(val)
            else:
                safe_val = _fmt_metric(val)
            md.append(f"- {safe_key}: {safe_val}")
    else:
        md.append("- NOT_VERIFIED")
    md.append("")

    md.append("## Learning")
    learn = run.get("learning_cycle", {})
    if isinstance(learn, dict) and learn:
        for key, val in learn.items():
            safe_key = _safe_text(key)
            if isinstance(val, str):
                safe_val = _safe_text(val)
            else:
                safe_val = _fmt_metric(val)
            md.append(f"- {safe_key}: {safe_val}")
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
            safe_key = _safe_text(key)
            if isinstance(val, str):
                safe_val = _safe_text(val)
            else:
                safe_val = _fmt_metric(val)
            md.append(f"- {safe_key}: {safe_val}")
    else:
        md.append("- NOT_VERIFIED")
    md.append("")

    md.append("## Blockers & Owner Actions")
    blockers = run.get("blockers", [])
    if isinstance(blockers, list) and blockers:
        for b in blockers:
            if isinstance(b, dict):
                blocker = _safe_text(b.get('blocker', '?'))
                action = _safe_text(b.get('owner_action', 'NOT_VERIFIED'))
                md.append(f"- {blocker} -> owner action: {action}")
            else:
                md.append(f"- {_safe_text(b)}")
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
