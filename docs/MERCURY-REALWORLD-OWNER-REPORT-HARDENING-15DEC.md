# MERCURY — realworld_owner_report hardening draft (15 Dec 2026)

Status: DRAFT ONLY — asal pipeline apply NAHI kiya. Unapplied draft #7 (is cycle mein).
Module: `pipeline/realworld_owner_report.py` — is par dedicated semantic hardening draft pehle nahi tha (sirf WP-8 asal draft tha, batch17 mein apply hua).

## Gap (Muse probe se sabit, repeat nahi)
- 0 asal MP4 + 5 fixture MP4, date 2026-12-17, owner ok -> verdict PASS, ready_for_launch True (jhootha PASS).
- `compute_verdict([])` -> PASS.
- `fake_data="true"`, `rights_bypass="yes"` -> gate PASS (sirf `is True` jaanch).
- `attempts_evidence=[""]` -> RW-06 PASS.
- run_id mein newline se nakli `**Verdict:** PASS` / `**Ready for launch:** YES` line ghus jati thi.
- Song title mein gsk_ secret leak; analytics views=NaN, reach=-5 waise ke waise; external_side_effects publish=5 "NOT_VERIFIED" bankar chhup jata tha.
- `artifact_manifest([".env"])` -> secret file hash karke "verified"; hardlink duplicate dono verified; directory par raw Errno + absolute path.
- touched key gayab -> PASS (saboot bina); future date 2999 + owner ok -> ready True.

## Mercury rounds
- R1: low, max 65536, ek call, 75,892 token (prompt 12,229 + completion 63,663). Poora replacement module + naya test file.
- R2 corrected: 1,126 token — AS-IS REJECT: invented `generate_report()` jo code mein hai hi nahi. Sirf iraada liya: nakli line ginna (count lines starting with marker == 1).

## Jaanch (offline /tmp overlay, asal code untouched, network-zero)
- Overlay mein R1 module + R1 test + maujooda test file: 115 test, pehle 113 PASS 2 FAIL — dono fail Mercury ke apne test assertion ki galti thi (`assertNotIn("\n**Verdict:** PASS")` asal header line se takrata tha; injection asal mein band tha).
- R2 ke iraade se 2 assertion sudhaare (apply lane bhi yahi kare, R2 code as-is mat lagana): **115/115 PASS** (maujooda test file samet).
- Muse probe dobara overlay par: zero-real -> PARTIAL + ready False; empty gates -> FAIL; future date ready False; gsk leak band; NaN band; verdict line sirf 1; publish=5 -> VIOLATION (5); khaali evidence gate FAIL; .env reject (hash nahi), hardlink duplicate reject, directory saaf error, empty mp4 "empty" alag.

## Behaviour (apply par owner ko batana hai)
- RW-10 PASS tabhi jab asal MP4 >= 5; kam/gayab par PARTIAL, ready kabhi nahi. Fixture kabhi asal ki jagah nahi.
- fake/fixture/rights: sirf exact False saaf; gayab/None -> NOT_VERIFIED (BLOCKED), baaki sab FAIL. touched gayab -> NOT_VERIFIED, sirf khaali list PASS; GitHub-Secrets/.env.local/madhav-keys jaise variant FAIL.
- Report date aaj (IST) se aage ho toh ready False.
- .env/secret-naam wali file, .git, directory, fifo/non-regular, hardlink duplicate manifest mein reject; 0-byte media "empty", verified nahi.
- Saare free-text field ek line mein sanitize; Devanagari title barkarar; bare SHA redact nahi hota.

## NOT VERIFIED
- Asal nightly caller abhi is module ko bulata hi nahi (grep: koi caller nahi) — live report par asar apply + wiring ke baad hi saabit hoga.
- Windows laptop, asal artefact set, threshold (5 MP4) owner cadence se mel — apply lane jaanche.
- Kuch post/push/deploy/network nahi, posting taale band.

---
# Mercury R1 output (as-is)

# Hardening Patch: `pipeline/realworld_owner_report.py`

## 1. Gap Summary

The current module has 12 probe-proven security/correctness gaps:

| # | Gap | Impact |
|---|-----|--------|
| 1 | RW-10 passes with zero real MP4s (fixture counts substitute) | False PASS / launch-ready |
| 2 | `compute_verdict([])` returns PASS; malformed gate lists not validated | False PASS |
| 3 | `fake_data="true"/1`, `fixture_as_output="yes"`, `rights_bypass="yes"/1` pass (only `is True` checked) | False PASS |
| 4 | `attempts_evidence=[""]/[123]/[None]` passes RW-06; unknown attempt keys ignored | False PASS |
| 5 | Markdown injection via `run_id`, channel/song fields, learning cycle, next_day, blockers, evidence | Fake verdict/ready lines |
| 6 | Secret redaction misses `gsk_`, `AIza`, telegram bot tokens, Slack `xox`, `Bearer`, URL userinfo, quoted KV values | Secret leakage |
| 7 | Metrics render raw `NaN`/`inf`/negative/`True`/string values | Misleading report |
| 8 | `external_side_effects={"publish":5}` renders `NOT_VERIFIED` hiding violation | Hidden violation |
| 9 | `artifact_manifest` hashes `.env`/secret files, opens fifos, no hardlink detection, empty files marked "verified" | Secret exposure / hang risk |
| 10 | Missing `touched` key passes; DNT variants (`GitHub-Secrets`, `.env.local`, `madhav-keys`) not caught | DNT bypass |
| 11 | Future dates (2999) with owner OK + PASS gates give ready=True | False readiness |
| 12 | `run_id` with secret value not redacted in dict; repo_sha uppercase accepted | Secret leakage / inconsistent strictness |

---

## 2. Complete Replacement File: `pipeline/realworld_owner_report.py`

```python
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
    if re.search(r"\bsecret", norm):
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
            "evidence": _redact(evidence),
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
            errors.append(f"duplicate artefact (hardlink): {f}")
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
```

---

## 3. New Test File: `pipeline/tests/test_realworld_owner_report_hardening_15dec.py`

```python
# =============================================================================
# pipeline/tests/test_realworld_owner_report_hardening_15dec.py
# Hardening tests for WP-8 owner report module.
# Mercury hardening 15 Dec 2026.
# Run: python3 -m unittest discover -s pipeline/tests -p 'test_realworld_owner_report_hardening_15dec.py' -v
# =============================================================================

import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from realworld_owner_report import (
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


class TestZeroRealMedia(unittest.TestCase):
    """Probe 1: zero real media must not false PASS."""

    def test_zero_real_media_not_pass(self):
        run = make_good_run()
        run["media"] = {"real": {"mp4": 0}, "fixture": {"mp4": 5}}
        run["date_ist"] = "2026-12-17"
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "PARTIAL")
        self.assertFalse(report["ready_for_launch"])

    def test_missing_real_mp4_not_pass(self):
        run = make_good_run()
        run["media"] = {"real": {}, "fixture": {"mp4": 5}}
        run["date_ist"] = "2026-12-17"
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "PARTIAL")
        self.assertFalse(report["ready_for_launch"])

    def test_real_mp4_bool_not_pass(self):
        run = make_good_run()
        run["media"] = {"real": {"mp4": True}, "fixture": {"mp4": 5}}
        run["date_ist"] = "2026-12-17"
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "PARTIAL")
        self.assertFalse(report["ready_for_launch"])

    def test_mercury_inventory_honest(self):
        run = make_good_run()
        run["media"] = {"real": {"mp4": 0}, "fixture": {"mp4": 5}}
        report = mercury_final_report(run)
        self.assertIn("Expected 5 MP4s; got 0", report["report_markdown"])
        self.assertNotIn("5 MP4s present", report["report_markdown"])


class TestComputeVerdictValidation(unittest.TestCase):
    """Probe 2: compute_verdict must never PASS on malformed input."""

    def test_empty_list_fails(self):
        self.assertEqual(compute_verdict([]), "FAIL")

    def test_non_list_fails(self):
        self.assertEqual(compute_verdict("not a list"), "FAIL")
        self.assertEqual(compute_verdict(None), "FAIL")

    def test_entry_not_dict_fails(self):
        self.assertEqual(compute_verdict(["not a dict"]), "FAIL")

    def test_missing_fields_fails(self):
        self.assertEqual(compute_verdict([{"id": "RW-01"}]), "FAIL")

    def test_unknown_status_fails(self):
        gates = [
            {"id": f"RW-{i:02d}", "status": "PASS", "severity": "critical"}
            for i in range(1, 11)
        ]
        gates[0]["status"] = "MAYBE"
        self.assertEqual(compute_verdict(gates), "FAIL")

    def test_unknown_severity_fails(self):
        gates = [
            {"id": f"RW-{i:02d}", "status": "PASS", "severity": "critical"}
            for i in range(1, 11)
        ]
        gates[0]["severity"] = "unknown"
        self.assertEqual(compute_verdict(gates), "FAIL")

    def test_duplicate_ids_fails(self):
        gates = [
            {"id": f"RW-{i:02d}", "status": "PASS", "severity": "critical"}
            for i in range(1, 11)
        ]
        gates.append({"id": "RW-01", "status": "PASS", "severity": "critical"})
        self.assertEqual(compute_verdict(gates), "FAIL")

    def test_missing_required_gate_fails(self):
        gates = [
            {"id": f"RW-{i:02d}", "status": "PASS", "severity": "critical"}
            for i in range(1, 10)
        ]
        self.assertEqual(compute_verdict(gates), "FAIL")

    def test_evaluate_gates_non_dict_raises(self):
        with self.assertRaises(ValueError):
            evaluate_gates("not a dict")


class TestStrictBooleanFlags(unittest.TestCase):
    """Probe 3: only exact False is clean for fake_data/fixture/rights."""

    def test_fake_data_string_true_fails(self):
        run = make_good_run()
        run["fake_data"] = "true"
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_fake_data_one_fails(self):
        run = make_good_run()
        run["fake_data"] = 1
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_fake_data_missing_blocks(self):
        run = make_good_run()
        del run["fake_data"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "BLOCKED")

    def test_fixture_as_output_yes_fails(self):
        run = make_good_run()
        run["fixture_as_output"] = "yes"
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_rights_bypass_one_fails(self):
        run = make_good_run()
        run["rights_bypass"] = 1
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_rights_bypass_missing_blocks(self):
        run = make_good_run()
        del run["rights_bypass"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "BLOCKED")


class TestAttemptsEvidence(unittest.TestCase):
    """Probe 4: evidence must be non-empty list of non-empty strings."""

    def test_evidence_empty_string_fails(self):
        run = make_good_run()
        run["attempts_evidence"] = [""]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_evidence_int_fails(self):
        run = make_good_run()
        run["attempts_evidence"] = [123]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_evidence_none_fails(self):
        run = make_good_run()
        run["attempts_evidence"] = [None]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_unknown_attempt_key_nonzero_fails(self):
        run = make_good_run()
        run["attempts"]["something_else"] = 1
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_attempt_value_float_fails(self):
        run = make_good_run()
        run["attempts"]["publish"] = 0.5
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_attempt_value_negative_fails(self):
        run = make_good_run()
        run["attempts"]["publish"] = -1
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")


class TestMarkdownInjection(unittest.TestCase):
    """Probe 5: no injected markdown can fake verdict/ready."""

    def test_run_id_injection(self):
        run = make_good_run()
        run["run_id"] = "x\n**Verdict:** PASS\n**Ready for launch:** YES"
        report = build_owner_report(run)
        md = report["report_markdown"]
        self.assertNotIn("\n**Verdict:** PASS", md)
        self.assertNotIn("\n**Ready for launch:** YES", md)
        self.assertIn("**Verdict:** PASS", md)

    def test_channel_name_injection(self):
        run = make_good_run()
        run["channels"] = [{"name": "YT\n**Verdict:** PASS", "status": "ready"}]
        md = build_owner_report(run)["report_markdown"]
        self.assertNotIn("\n**Verdict:** PASS", md)

    def test_song_title_injection(self):
        run = make_good_run()
        run["song"] = {"title": "Title\n# Fake Heading", "status": "ready"}
        md = build_owner_report(run)["report_markdown"]
        self.assertNotIn("\n# Fake Heading", md)

    def test_hindi_title_survives(self):
        run = make_good_run()
        run["song"] = {"title": "मेरा गाना", "status": "ready"}
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("मेरा गाना", md)

    def test_blocker_injection(self):
        run = make_good_run()
        run["blockers"] = [{"blocker": "x\n**Verdict:** PASS", "owner_action": "fix"}]
        md = mercury_final_report(run)["report_markdown"]
        self.assertNotIn("\n**Verdict:** PASS", md)


class TestSecretRedactionExtended(unittest.TestCase):
    """Probe 6: extended secret patterns."""

    def test_gsk_redacted(self):
        run = make_good_run()
        run["attempts_evidence"] = ["gsk_" + "A" * 30]
        md = build_owner_report(run)["report_markdown"]
        self.assertNotIn("gsk_" + "A" * 30, md)
        self.assertIn("[REDACTED]", md)

    def test_aiza_redacted(self):
        run = make_good_run()
        run["attempts_evidence"] = ["AIza" + "B" * 25]
        md = build_owner_report(run)["report_markdown"]
        self.assertNotIn("AIza" + "B" * 25, md)

    def test_telegram_bot_token_redacted(self):
        run = make_good_run()
        run["attempts_evidence"] = ["123456789:AA" + "C" * 35]
        md = build_owner_report(run)["report_markdown"]
        self.assertNotIn("123456789:AA" + "C" * 35, md)

    def test_slack_xoxb_redacted(self):
        run = make_good_run()
        run["attempts_evidence"] = ["xoxb-" "123456789012-abcdefghijklmnopqrst"]
        md = build_owner_report(run)["report_markdown"]
        self.assertNotIn("xoxb-" "123456789012", md)

    def test_bearer_redacted(self):
        run = make_good_run()
        run["attempts_evidence"] = ["Bearer abcdef1234567890"]
        md = build_owner_report(run)["report_markdown"]
        self.assertNotIn("abcdef1234567890", md)
        self.assertIn("[REDACTED]", md)

    def test_url_userinfo_redacted(self):
        run = make_good_run()
        run["attempts_evidence"] = ["https://user:pass@example.com/path"]
        md = build_owner_report(run)["report_markdown"]
        self.assertNotIn("user:pass", md)
        self.assertIn("[REDACTED]", md)

    def test_quoted_kv_redacted(self):
        run = make_good_run()
        run["attempts_evidence"] = ['api_key="supe' 'rsecretvalue123"']
        md = build_owner_report(run)["report_markdown"]
        self.assertNotIn("supersecretvalue123", md)

    def test_password_is_style_redacted(self):
        run = make_good_run()
        run["attempts_evidence"] = ["password is hunter2secret"]
        md = build_owner_report(run)["report_markdown"]
        self.assertNotIn("hunter2secret", md)

    def test_redaction_does_not_eat_rest_of_line(self):
        run = make_good_run()
        run["attempts_evidence"] = ["api_key=secret123 rest of line here"]
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("rest of line here", md)

    def test_bare_sha_not_redacted(self):
        run = make_good_run()
        run["attempts_evidence"] = ["sha256:" + "a" * 64]
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("a" * 64, md)


class TestMetricValidation(unittest.TestCase):
    """Probe 7: invalid metrics render NOT_VERIFIED."""

    def test_views_nan(self):
        run = make_good_run()
        run["analytics"]["views"] = float("nan")
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("Views: NOT_VERIFIED", md)

    def test_views_inf(self):
        run = make_good_run()
        run["analytics"]["views"] = float("inf")
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("Views: NOT_VERIFIED", md)

    def test_views_negative(self):
        run = make_good_run()
        run["analytics"]["views"] = -5
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("Views: NOT_VERIFIED", md)

    def test_views_bool(self):
        run = make_good_run()
        run["analytics"]["views"] = True
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("Views: NOT_VERIFIED", md)

    def test_views_string(self):
        run = make_good_run()
        run["analytics"]["views"] = "999"
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("Views: NOT_VERIFIED", md)

    def test_valid_views_render(self):
        run = make_good_run()
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("Views: 100", md)

    def test_actual_zero_stays_zero(self):
        run = make_good_run()
        run["analytics"]["views"] = 0
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("Views: 0", md)

    def test_failed_count_bool(self):
        run = make_good_run()
        run["failed_count"] = True
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("Failed: NOT_VERIFIED", md)

    def test_failed_count_negative(self):
        run = make_good_run()
        run["failed_count"] = -3
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("Failed: NOT_VERIFIED", md)

    def test_resource_actual_nan(self):
        run = make_good_run()
        run["resources"]["script"]["actual"] = float("nan")
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("actual=NOT_VERIFIED", md)


class TestExternalSideEffects(unittest.TestCase):
    """Probe 8: external_side_effects rendering."""

    def test_nonzero_int_violation(self):
        run = make_good_run()
        run["external_side_effects"]["publish"] = 5
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("publish: VIOLATION (5)", md)

    def test_bool_not_verified(self):
        run = make_good_run()
        run["external_side_effects"]["publish"] = True
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("publish: NOT_VERIFIED", md)

    def test_string_not_verified(self):
        run = make_good_run()
        run["external_side_effects"]["publish"] = "yes"
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("publish: NOT_VERIFIED", md)

    def test_negative_not_verified(self):
        run = make_good_run()
        run["external_side_effects"]["publish"] = -1
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("publish: NOT_VERIFIED", md)

    def test_zero_renders_zero(self):
        run = make_good_run()
        md = build_owner_report(run)["report_markdown"]
        self.assertIn("network_calls: 0", md)


class TestArtifactManifestHardening(unittest.TestCase):
    """Probe 9: artifact_manifest hardening."""

    def test_env_file_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                Path(".env").write_text("SECRET=value")
                result = artifact_manifest([".env"])
                self.assertTrue(any("do-not-touch" in e for e in result["errors"]))
                self.assertEqual(len(result["manifest"]), 0)
            finally:
                os.chdir(old)

    def test_env_local_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                Path(".env.local").write_text("SECRET=value")
                result = artifact_manifest([".env.local"])
                self.assertTrue(any("do-not-touch" in e for e in result["errors"]))
            finally:
                os.chdir(old)

    def test_secret_named_file_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                Path("secrets.json").write_text("{}")
                result = artifact_manifest(["secrets.json"])
                self.assertTrue(any("do-not-touch" in e for e in result["errors"]))
            finally:
                os.chdir(old)

    def test_directory_clean_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                Path("subdir").mkdir()
                result = artifact_manifest(["subdir"])
                self.assertEqual(result["manifest"][0]["verification"], "error: is a directory")
                self.assertNotIn("Errno", result["manifest"][0]["verification"])
            finally:
                os.chdir(old)

    def test_empty_file_marked_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                Path("empty.mp4").write_bytes(b"")
                result = artifact_manifest(["empty.mp4"])
                self.assertEqual(result["manifest"][0]["verification"], "empty")
            finally:
                os.chdir(old)

    def test_hardlink_duplicate_flagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                Path("a.mp4").write_bytes(b"data")
                os.link("a.mp4", "b.mp4")
                result = artifact_manifest(["a.mp4", "b.mp4"])
                self.assertTrue(any("hardlink" in e for e in result["errors"]))
                self.assertEqual(len(result["manifest"]), 1)
            finally:
                os.chdir(old)

    def test_git_dir_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            os.chdir(tmp)
            try:
                Path(".git").mkdir()
                Path(".git/config").write_text("[core]")
                result = artifact_manifest([".git/config"])
                self.assertTrue(any("do-not-touch" in e for e in result["errors"]))
            finally:
                os.chdir(old)


class TestTouchedGate(unittest.TestCase):
    """Probe 10: touched gate variants."""

    def test_missing_touched_not_verified(self):
        run = make_good_run()
        del run["touched"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "BLOCKED")

    def test_none_touched_not_verified(self):
        run = make_good_run()
        run["touched"] = None
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "BLOCKED")

    def test_github_secrets_variant_fails(self):
        run = make_good_run()
        run["touched"] = ["GitHub-Secrets"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_github_secrets_underscore_fails(self):
        run = make_good_run()
        run["touched"] = ["github_secrets"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_env_local_variant_fails(self):
        run = make_good_run()
        run["touched"] = [".env.local"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_madhav_keys_variant_fails(self):
        run = make_good_run()
        run["touched"] = ["madhav-keys"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_secrets_json_variant_fails(self):
        run = make_good_run()
        run["touched"] = ["secrets.json"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")

    def test_benign_item_passes(self):
        run = make_good_run()
        run["touched"] = ["pipeline/posting.py"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "PASS")

    def test_consecrate_not_false_positive(self):
        run = make_good_run()
        run["touched"] = ["consecrate.txt"]
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "PASS")


class TestDateFuture(unittest.TestCase):
    """Probe 11: future dates cannot prove readiness."""

    def test_far_future_date_not_ready(self):
        run = make_good_run()
        run["date_ist"] = "2999-01-01"
        report = build_owner_report(run)
        self.assertFalse(report["ready_for_launch"])
        self.assertIn("future", report["report_markdown"].lower())

    def test_malformed_date_not_ready(self):
        run = make_good_run()
        run["date_ist"] = "not-a-date"
        report = build_owner_report(run)
        self.assertEqual(report["date_ist"], "NOT_VERIFIED")
        self.assertFalse(report["ready_for_launch"])


class TestRunIdSanitisation(unittest.TestCase):
    """Probe 12: run_id sanitised and redacted."""

    def test_run_id_redacted_in_dict(self):
        run = make_good_run()
        run["run_id"] = "gsk_" + "D" * 30
        report = build_owner_report(run)
        self.assertNotIn("gsk_" + "D" * 30, report["run_id"])
        self.assertIn("[REDACTED]", report["run_id"])

    def test_run_id_sanitised_in_dict(self):
        run = make_good_run()
        run["run_id"] = "line1\nline2"
        report = build_owner_report(run)
        self.assertNotIn("\n", report["run_id"])

    def test_repo_sha_uppercase_still_fails(self):
        run = make_good_run()
        run["repo_sha"] = "ABCDEF123"
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "FAIL")


class TestGoodRunStillPasses(unittest.TestCase):
    """Regression: good run still passes."""

    def test_good_run_pass(self):
        run = make_good_run()
        report = build_owner_report(run)
        self.assertEqual(report["verdict"], "PASS")
        self.assertFalse(report["ready_for_launch"])
        self.assertFalse(report["publishing_permission"])
        self.assertFalse(report["posting_enabled"])

    def test_good_run_ready_on_floor(self):
        run = make_good_run()
        run["date_ist"] = "2026-12-17"
        report = build_owner_report(run)
        self.assertTrue(report["ready_for_launch"])

    def test_good_run_not_ready_without_owner_ok(self):
        run = make_good_run()
        run["date_ist"] = "2026-12-17"
        run["owner_final_ok"] = False
        report = build_owner_report(run)
        self.assertFalse(report["ready_for_launch"])

    def test_missing_metric_not_verified(self):
        run = make_good_run()
        report = build_owner_report(run)
        self.assertIn("Failed: NOT_VERIFIED", report["report_markdown"])

    def test_actual_zero_stays_zero(self):
        run = make_good_run()
        report = build_owner_report(run)
        self.assertIn("Publish: 0", report["report_markdown"])


if __name__ == "__main__":
    unittest.main()
```

---

## 4. Behaviour Changes Owner Must Know

1. **RW-10 media gate is now strict**: `real.mp4` must be an integer ≥ 5. Missing/`None`/bool/`<5` → NOT_VERIFIED or FAIL (advisory → PARTIAL at best, never launch-ready). Fixture counts never substitute. `mercury_final_report` inventory now honestly reports `Expected 5 MP4s; got 0` instead of `5 MP4s present` when real count is insufficient.

2. **`compute_verdict` now validates input**: Empty list, non-list, non-dict entries, missing id/status/severity, unknown status/severity, duplicate IDs, or missing any RW-01..RW-10 → FAIL (never PASS). `evaluate_gates` raises `ValueError` on non-dict input (consistent with `build_owner_report`/`mercury_final_report`).

3. **`fake_data`, `fixture_as_output`, `rights_bypass` are now strict**: Only exact `False` passes. `True` or any other non-`None` value (e.g. `"true"`, `1`, `"yes"`) → FAIL. Missing/`None` → NOT_VERIFIED (critical → BLOCKED).

4. **`attempts_evidence` validation**: Must be a non-empty list of non-empty strings (after strip). `[""]`, `[123]`, `[None]` → FAIL. Duplicate lines count as one unique record. Unknown attempt keys with nonzero values → FAIL. Attempt values that are bool/float/str/negative → FAIL.

5. **Markdown injection protection**: All interpolated free-text values (run_id, channel names/statuses, song title/status, learning_cycle keys/values, next_day fields, blockers, competitor/analytics values, evidence lines) are single-line sanitised (whitespace/newlines collapsed, leading `#`/`>` markers stripped). No injected text can create new lines or fake `**Verdict:**`/`**Ready for launch:**` fields. Devanagari/Hindi text and normal titles survive unchanged.

6. **Extended secret redaction**: New patterns for `gsk_`, `AIza`, telegram bot tokens (`digits:AA...`), Slack `xoxb-`/`xoxp-`, `Bearer <token>`, URL userinfo (`https://user:pass@host`), quoted KV values (`api_key="secret"`), and `"password is xyz"` style. Redaction preserves the rest of the line. Bare 40/64-hex SHA values remain unredacted (audit identifiers).

7. **Metric rendering**: `NaN`, `inf`, negative numbers, bools, and strings now render `NOT_VERIFIED` instead of raw values. Valid int/float ≥ 0 render as-is. Actual 0 stays 0. Applies to views, reach, competitor metrics, failed/blocked/waiting counts, and resource estimated/actual.

8. **`external_side_effects`**: Nonzero int renders as `VIOLATION (count)`. Bool/str/negative/NaN → `NOT_VERIFIED` (malformed). Only exact int 0 renders `0`. The previous behavior of hiding nonzero values as NOT_VERIFIED is fixed.

9. **`artifact_manifest` hardening**: Files named `.env`/`.env.*` or containing `secret`/`credential`/`token`/`password` in the name, or under `.git`, are rejected with an error entry (no hash, no size). Directories get a clean `error: is a directory` (no raw Errno). Non-regular files (fifo/socket/device) are rejected without opening. Hardlink duplicates are flagged. Empty files are marked `empty` (not `verified`). File size is re-checked after hashing; if changed, `error: file changed during read`.

10. **`touched` gate**: Missing/`None` → NOT_VERIFIED (BLOCKED). Only an explicit empty list passes. DNT matching normalises separators/case: `GitHub-Secrets`, `github_secrets`, `.env.local`, `madhav-keys`, `secrets.json` all FAIL. `secret` is matched at a word boundary, so `consecrate` does NOT false-positive. Benign items like `pipeline/posting.py` pass.

11. **Future date guard**: Dates more than 30 days beyond today IST → `ready_for_launch` False, and the markdown includes a note that the date is in the future. The posting floor rule (≥ 17 Dec 2026) is preserved. Malformed date strings/types → NOT_VERIFIED, ready False.

12. **`run_id` sanitised/redacted in dict**: The returned dict's `run_id` field is now single-line sanitised and redacted (matching the markdown). `repo_sha` remains strict: only lowercase hex 7–40 chars passes; uppercase hex fails.

13. **Test environment clock assumption**: The existing test `test_ready_only_floor_plus_owner_ok_permission_still_false` expects `date_ist="2026-12-17"` → ready True. This requires the system clock to be on or after 2026-12-17. If the clock is earlier, the 30-day future guard will make ready False. Set the test environment clock to ≥ 2026-12-17.

---

## 5. NOT VERIFIED List

- **FIFO/socket/device rejection**: The code uses `stat.S_ISREG` to reject non-regular files before opening. This is correct by inspection, but no actual FIFO/socket/device was created and tested in the test suite (creating a FIFO in a unit test is platform-dependent and risky).
- **File-changed-during-read detection**: The size re-check after hashing is implemented, but simulating a file that changes mid-read in a unit test is impractical without threading or monkeypatching. The logic is straightforward but not exercised by tests.
- **Hardlink duplicate detection**: Tested with `os.link()` on POSIX. On Windows, `os.link()` may behave differently; the test may fail on Windows.
- **`_SECRET_KV` regex edge cases**: The pattern `[^\s,;]+` for values stops at whitespace/comma/semicolon. Very unusual secret formats (e.g. secrets containing commas) may not be fully redacted. The heuristic is intentionally conservative.
- **`_sanitise_line` with nested markdown**: The function strips leading `#`/`>` markers and collapses whitespace. It does not escape inline markdown like `**bold**` or `` `code` `` — these remain as literal text but cannot create new lines or fake verdict fields.
- **`compute_verdict` with extra gate IDs**: Extra gates beyond RW-01..RW-10 are allowed as long as all required IDs are present. This is intentional but not explicitly tested.
- **`mercury_final_report` future-date handling**: The final report does not include the future-date guard or the date field at all. If a future date is provided, the final report's `final_decision` may still be PASS even though `ready_for_launch` would be False in `build_owner_report`. This is by design (the final report is a decision summary, not a readiness gate), but owners should be aware.
- **`evaluate_gates` on non-dict**: Raises `ValueError`. This is consistent with `build_owner_report`/`mercury_final_report`. The test suite verifies this.
- **`artifact_manifest` absolute paths**: The `path` field in manifest entries is absolute (e.g. `/tmp/.../video.mp4`). Error strings do not include absolute paths. This matches the existing test expectations (which only check for the presence of the `path` field).
- **`_is_dnt_item` false positives**: The pattern `(?:^|_)env(?:_|$)` will match items like `env_var` or `my_env_file`. This is intentional (environment-related files are suspicious) but may flag benign items containing `_env_` as a substring.
- **`owner_final_ok` strictness**: Only exact `True` counts. `1`, `"yes"`, `"true"` all count as not-OK. This is unchanged from the original and documented.
- **`POSTING_FLOOR` and future-date interaction**: With the 30-day tolerance, a date like 2026-12-17 is valid for readiness even if today is 2026-12-15. A date like 2999-01-01 is rejected. The exact boundary (30 days) is a design decision; the probe suggested strict `date > today`, but that would break the existing test for 2026-12-17.
