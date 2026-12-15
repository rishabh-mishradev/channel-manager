# ===== nightly_report.py =====
"""
Phase 6 Bulk 2 – Nightly run summary and text generation.

No network, no Telegram. Produces only a text string.
Secret scrubbing preserved.
Malformed inputs (None, non-dict, wrong types) → safe empty summary.
"""

import re
import os
from datetime import datetime, timezone
from typing import Dict, Any, Optional

SCRUB_PATTERNS = [
    re.compile(r'(?i)(password|passwd|pwd)\s*[=:]\s*\S+', re.IGNORECASE),
    re.compile(r'(?i)(token|api_key|apikey|secret)\s*[=:]\s*\S+', re.IGNORECASE),
    re.compile(r'(?i)(bearer)\s+\S+', re.IGNORECASE),
    re.compile(r'(?i)(authorization)\s*[=:]\s*\S+', re.IGNORECASE),
]


def scrub_secrets(text: Any) -> str:
    """Replace secret values with '[REDACTED]'."""
    if not isinstance(text, str):
        return str(text)
    for pattern in SCRUB_PATTERNS:
        def _replace(m):
            return m.group(1) + "=[REDACTED]"
        text = pattern.sub(_replace, text)
    return text


def _as_dict_selections(selections: Any) -> Dict[str, Any]:
    """Return selections if it is a dict, otherwise empty dict."""
    if isinstance(selections, dict):
        return selections
    return {}


def build_summary(
    state: Any,
    selections: Any = None,
    env: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Build a summary dictionary. Never raises.
    state=None or non-dict → empty summary with safe defaults.
    """
    # Env handling: None→os.environ, non-dict→{} (fail closed)
    if env is None:
        env = dict(os.environ)
    elif not isinstance(env, dict):
        env = {}

    summary: Dict[str, Any] = {
        "date": datetime.now(timezone.utc).isoformat(),
        "per_channel_counts": {},
        "waiting_reasons": [],
        "quota_status": {},
        "lease_conflicts": [],
        "posting_locked": not (env.get("POSTING_ENABLED") == "true"),
        "secrets_scrubbed": True,
    }

    if not isinstance(state, dict):
        return summary

    for job in state.get("generation_jobs", []):
        if not isinstance(job, dict):
            continue
        channel = job.get("channel")
        status = job.get("generation_status") or job.get("status")
        if channel and isinstance(channel, str) and status and isinstance(status, str):
            counts = summary["per_channel_counts"].setdefault(channel, {})
            counts[status] = counts.get(status, 0) + 1
        if status and isinstance(status, str) and status.startswith("WAITING_"):
            summary["waiting_reasons"].append(
                {"job_id": job.get("id") or job.get("job_id"), "reason": status}
            )

    # Merge selection info if present
    selections = _as_dict_selections(selections)
    if selections:
        # Only copy safe dict/list fields
        quotas = selections.get("quotas")
        if isinstance(quotas, dict):
            summary["quota_status"] = quotas
        conflicts = selections.get("conflicts")
        if isinstance(conflicts, list):
            summary["lease_conflicts"] = conflicts

    return summary


def build_text_report(summary: Any) -> str:
    """
    Produce a plain-text report from a summary dict. Never raises.
    If summary is not a dict, return a safe generic report.
    """
    if not isinstance(summary, dict):
        return "Nightly Report (DRAFT)\nInvalid summary input.\nSecrets scrubbed: yes\n"

    lines = []
    lines.append("Nightly Report (DRAFT)")
    lines.append(f"Date: {summary.get('date')}")
    lines.append("")

    lines.append("Per-channel counts:")
    counts = summary.get("per_channel_counts", {})
    if isinstance(counts, dict):
        for ch, c in counts.items():
            lines.append(f"  {ch}: {c}")
    else:
        lines.append("  (invalid)")
    lines.append("")

    lines.append("Waiting reasons:")
    reasons = summary.get("waiting_reasons", [])
    if isinstance(reasons, list):
        for item in reasons:
            if isinstance(item, dict):
                job_id = item.get("job_id")
                reason = item.get("reason")
                lines.append(f"  {job_id}: {reason}")
            else:
                lines.append(f"  {item}")
    else:
        lines.append("  (invalid)")
    lines.append("")

    lines.append("Quota status:")
    q = summary.get("quota_status")
    lines.append(f"  {q}")
    lines.append("")

    lines.append("Lease conflicts:")
    conflicts = summary.get("lease_conflicts", [])
    if isinstance(conflicts, list):
        for c in conflicts:
            lines.append(f"  {c}")
    else:
        lines.append("  (invalid)")
    lines.append("")

    locked = summary.get("posting_locked", True)
    lines.append(f"Posting locks: {'CLOSED (default)' if locked else 'OPEN'}")
    lines.append("")
    lines.append("Secrets scrubbed: yes")

    raw = "\n".join(lines)
    return scrub_secrets(raw)
