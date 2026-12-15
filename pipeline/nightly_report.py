# ===== nightly_report.py =====
"""
Phase 6 Bulk 2 – Nightly run summary and text generation.

No network, no Telegram. Produces only a text string.
Secret scrubbing preserved.
Malformed inputs (None, non-dict, wrong types) → safe empty summary.
"""

import re
import os
from datetime import datetime, timezone, timedelta
from collections.abc import Mapping
from typing import Dict, Any, Optional

# ===== Constants =====

IST_TZ = timezone(timedelta(hours=5, minutes=30))
POSTING_FLOOR = datetime(2026, 12, 17, tzinfo=IST_TZ)

MAX_DEPTH = 10
MAX_ITEMS = 100
MAX_FIELD_LEN = 200
MAX_VALUE_LEN = 500

# Caps for report size
MAX_WAITING_REASONS = 100
MAX_CHANNELS = 50
MAX_STATUSES_PER_CHANNEL = 20
MAX_REPORT_LENGTH = 20000

# ===== Secret detection =====

_SECRET_KEY_NAMES = {
    'token', 'api_key', 'apikey', 'secret', 'password', 'passwd', 'pwd',
    'authorization', 'refresh_token', 'access_token', 'client_secret',
    'private_key', 'auth', 'credential', 'credentials'
}

# Allows optional quotes around the key, e.g. "token", 'api_key'
SECRET_KEY_RE = re.compile(
    r'(?i)(["\']?)(\b(?:token|api[_-]?key|apikey|secret|password|passwd|pwd|'
    r'authorization|refresh[_-]?token|access[_-]?token|client[_-]?secret|'
    r'private[_-]?key|auth|credential|credentials)\b)(["\']?)'
    r'(\s*[=:]\s*)'
    r'(?:"([^"]*)"|\'([^\']*)\'|(\S+))'
)

# Authorization header: redact the whole credential after "Authorization:"
AUTHORIZATION_RE = re.compile(r'(?i)(authorization\s*:\s*)([^\n]*)')

BEARER_RE = re.compile(r'(?i)(bearer)\s+(\S+)')
URL_USERINFO_RE = re.compile(r'(://[^:/@\s]+):([^@\s]+)@')
TOKEN_PREFIX_RE = re.compile(r'(?i)(ya29\.|ghp_|github_pat_|sk-|xoxb-|xoxp-)\S+')
CONTROL_CHARS_RE = re.compile(r'[\x00-\x1f\x7f-\x9f]')


def _is_secret_key(key: Any) -> bool:
    """Check if a key looks like a secret key name."""
    if not isinstance(key, str):
        return False
    normalized = re.sub(r'[-/_ ]', '_', key.lower())
    return normalized in _SECRET_KEY_NAMES


def _sanitize_field(value: Any, max_len: int = MAX_FIELD_LEN) -> str:
    """Sanitize a value for safe printing."""
    if not isinstance(value, str):
        value = str(value)
    value = CONTROL_CHARS_RE.sub(' ', value)
    if len(value) > max_len:
        value = value[:max_len] + '...[TRUNCATED]'
    return value


def scrub_secrets(text: Any) -> str:
    """Replace secret values with '[REDACTED]'."""
    if isinstance(text, dict):
        scrubbed = {}
        for k, v in text.items():
            if isinstance(k, str):
                sk = _sanitize_field(k, 100)
            else:
                sk = str(k)
            if _is_secret_key(k):
                scrubbed[sk] = '[REDACTED]'
            else:
                scrubbed[sk] = scrub_secrets(v) if isinstance(v, (dict, list, str)) else v
        return str(scrubbed)
    if isinstance(text, list):
        return str([scrub_secrets(item) if isinstance(item, (dict, list, str)) else item for item in text])
    if not isinstance(text, str):
        return str(text)

    # URL userinfo: https://user:pass@host -> https://user:[REDACTED]@host
    text = URL_USERINFO_RE.sub(r'\1:[REDACTED]@', text)

    # Authorization header: redact entire credential (scheme + value)
    text = AUTHORIZATION_RE.sub(r'\1[REDACTED]', text)

    # Bearer tokens (standalone)
    text = BEARER_RE.sub(r'\1 [REDACTED]', text)

    # Token prefixes
    text = TOKEN_PREFIX_RE.sub('[REDACTED]', text)

    # key=value / key: value with secret keys (including quoted keys)
    text = SECRET_KEY_RE.sub(lambda m: m.group(1) + m.group(2) + m.group(3) + m.group(4) + '[REDACTED]', text)

    return text


def _deep_scrub(value: Any, depth: int = 0) -> Any:
    """Deep-copy and scrub a value, with bounds."""
    if depth > MAX_DEPTH:
        return '[TRUNCATED: depth]'
    if isinstance(value, dict):
        result = {}
        for i, (k, v) in enumerate(value.items()):
            if i >= MAX_ITEMS:
                result['[TRUNCATED]'] = f'{len(value) - MAX_ITEMS} more items'
                break
            if _is_secret_key(k):
                result[_sanitize_field(k, 100)] = '[REDACTED]'
            else:
                sk = _sanitize_field(k, 100) if isinstance(k, str) else str(k)
                result[sk] = _deep_scrub(v, depth + 1)
        return result
    if isinstance(value, list):
        if len(value) > MAX_ITEMS:
            result = [_deep_scrub(item, depth + 1) for item in value[:MAX_ITEMS]]
            result.append(f'[TRUNCATED: {len(value) - MAX_ITEMS} more items]')
            return result
        return [_deep_scrub(item, depth + 1) for item in value]
    if isinstance(value, str):
        return scrub_secrets(_sanitize_field(value, MAX_VALUE_LEN))
    return value


def _as_dict_selections(selections: Any) -> Dict[str, Any]:
    """Return selections if it is a Mapping, otherwise empty dict."""
    if isinstance(selections, Mapping):
        return dict(selections)
    return {}


def _compute_posting_lock(state: Any, env: Mapping, now_ist: datetime) -> tuple:
    """Compute posting lock status and reasons."""
    reasons = []

    # POSTING_ENABLED must be exactly "true"
    enabled = env.get("POSTING_ENABLED")
    if enabled != "true":
        reasons.append("POSTING_ENABLED != 'true'")

    # state.postingFinalOk must be strictly True
    final_ok = False
    if isinstance(state, dict):
        final_ok = state.get("postingFinalOk") is True
    if not final_ok:
        reasons.append("postingFinalOk not strictly True")

    # Date floor
    floor = POSTING_FLOOR
    not_before = env.get("POSTING_NOT_BEFORE")
    if not_before is not None:
        if not isinstance(not_before, str) or not not_before.strip():
            reasons.append("POSTING_NOT_BEFORE malformed")
        else:
            try:
                parsed = datetime.fromisoformat(not_before.strip())
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=IST_TZ)
                if parsed > floor:
                    floor = parsed
            except ValueError:
                reasons.append("POSTING_NOT_BEFORE malformed")

    if now_ist < floor:
        reasons.append(f"before posting floor {floor.isoformat()}")

    locked = len(reasons) > 0
    return locked, reasons


def _add_channel_count(channel_counts: Dict[str, Dict[str, int]], channel: str, status: str,
                       truncated_channels: int, truncated_statuses: int) -> tuple:
    """
    Add a count to channel_counts, respecting caps.
    Returns updated (channel_counts, truncated_channels, truncated_statuses).
    """
    # Cap channels
    if channel not in channel_counts and channel != '__other__' and len(channel_counts) >= MAX_CHANNELS - 1:
        channel = '__other__'
        truncated_channels += 1

    status_map = channel_counts.setdefault(channel, {})

    # Cap statuses per channel
    if status not in status_map and status != '__other__' and len(status_map) >= MAX_STATUSES_PER_CHANNEL - 1:
        status = '__other__'
        truncated_statuses += 1

    status_map[status] = status_map.get(status, 0) + 1
    return channel_counts, truncated_channels, truncated_statuses


def build_summary(
    state: Any,
    selections: Any = None,
    env: Optional[Dict[str, Any]] = None,
    now: Any = None,
) -> Dict[str, Any]:
    """
    Build a summary dictionary. Never raises.
    state=None or non-dict → empty summary with safe defaults.
    """
    # Env handling: None→os.environ, non-Mapping→{} (fail closed)
    if env is None:
        env = dict(os.environ)
    elif not isinstance(env, Mapping):
        env = {}
    else:
        env = dict(env)

    # Clock
    if now is None:
        now_dt = datetime.now(IST_TZ)
    elif isinstance(now, datetime):
        if now.tzinfo is None:
            now_dt = now.replace(tzinfo=IST_TZ)
        else:
            now_dt = now.astimezone(IST_TZ)
    else:
        now_dt = datetime.now(IST_TZ)

    # Compute posting lock
    locked, lock_reasons = _compute_posting_lock(state, env, now_dt)

    summary: Dict[str, Any] = {
        "date": now_dt.isoformat(),
        "per_channel_counts": {},
        "waiting_reasons": [],
        "quota_status": {},
        "lease_conflicts": [],
        "posting_locked": locked,
        "posting_lock_reasons": lock_reasons,
        "secrets_scrubbed": True,
        "waiting_reasons_truncated": 0,
        "per_channel_counts_truncated": {"channels": 0, "statuses": 0},
    }

    if not isinstance(state, dict):
        return summary

    # Process generation jobs
    jobs = state.get("generation_jobs", [])
    if isinstance(jobs, (list, tuple)):
        truncated_channels = 0
        truncated_statuses = 0
        waiting_truncated = 0

        for job in jobs:
            if not isinstance(job, dict):
                continue
            channel = job.get("channel")
            status = job.get("generation_status") or job.get("status")
            if channel and isinstance(channel, str) and status and isinstance(status, str):
                ch_safe = _sanitize_field(channel, 100)
                st_safe = _sanitize_field(status, 100)
                summary["per_channel_counts"], truncated_channels, truncated_statuses = _add_channel_count(
                    summary["per_channel_counts"], ch_safe, st_safe, truncated_channels, truncated_statuses
                )
            if status and isinstance(status, str):
                st_lower = status.strip().lower()
                if st_lower.startswith("waiting"):
                    if len(summary["waiting_reasons"]) < MAX_WAITING_REASONS:
                        job_id = job.get("id") or job.get("job_id")
                        job_id_safe = _sanitize_field(job_id, 200) if job_id is not None else None
                        summary["waiting_reasons"].append(
                            {"job_id": job_id_safe, "reason": _sanitize_field(status, 200)}
                        )
                    else:
                        waiting_truncated += 1

        summary["waiting_reasons_truncated"] = waiting_truncated
        summary["per_channel_counts_truncated"] = {"channels": truncated_channels, "statuses": truncated_statuses}

    # Merge selection info if present
    selections = _as_dict_selections(selections)
    if selections:
        quotas = selections.get("quotas")
        if isinstance(quotas, dict):
            summary["quota_status"] = _deep_scrub(quotas)
        conflicts = selections.get("conflicts")
        if isinstance(conflicts, list):
            summary["lease_conflicts"] = _deep_scrub(conflicts)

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
    lines.append(f"Date: {_sanitize_field(summary.get('date'), 100)}")
    lines.append("")

    lines.append("Per-channel counts:")
    counts = summary.get("per_channel_counts", {})
    if isinstance(counts, dict):
        # Display up to MAX_CHANNELS channels, then note truncation
        channel_items = list(counts.items())
        shown_channels = channel_items[:MAX_CHANNELS]
        for ch, c in shown_channels:
            ch_safe = _sanitize_field(ch, 100)
            if isinstance(c, dict):
                # Display up to MAX_STATUSES_PER_CHANNEL statuses
                status_items = list(c.items())
                shown_statuses = status_items[:MAX_STATUSES_PER_CHANNEL]
                c_safe = {}
                for k, v in shown_statuses:
                    k_safe = _sanitize_field(k, 100)
                    c_safe[k_safe] = v
                if len(status_items) > MAX_STATUSES_PER_CHANNEL:
                    c_safe["[TRUNCATED]"] = f"{len(status_items) - MAX_STATUSES_PER_CHANNEL} more statuses"
                lines.append(f"  {ch_safe}: {c_safe}")
            else:
                lines.append(f"  {ch_safe}: {_sanitize_field(c, 100)}")
        if len(channel_items) > MAX_CHANNELS:
            lines.append(f"  [TRUNCATED] {len(channel_items) - MAX_CHANNELS} more channels")
    else:
        lines.append("  (invalid)")
    lines.append("")

    lines.append("Waiting reasons:")
    reasons = summary.get("waiting_reasons", [])
    if isinstance(reasons, list):
        for item in reasons:
            if isinstance(item, dict):
                job_id = _sanitize_field(item.get("job_id"), 200)
                reason = _sanitize_field(item.get("reason"), 200)
                lines.append(f"  {job_id}: {reason}")
            else:
                lines.append(f"  {_sanitize_field(item, 200)}")
        truncated = summary.get("waiting_reasons_truncated", 0)
        if truncated:
            lines.append(f"  [TRUNCATED] {truncated} more waiting reasons omitted")
    else:
        lines.append("  (invalid)")
    lines.append("")

    lines.append("Quota status:")
    q = summary.get("quota_status")
    if isinstance(q, dict):
        q_str = _deep_scrub(q)
        lines.append(f"  {q_str}")
    else:
        lines.append(f"  {_sanitize_field(q, 500)}")
    lines.append("")

    lines.append("Lease conflicts:")
    conflicts = summary.get("lease_conflicts", [])
    if isinstance(conflicts, list):
        for c in conflicts:
            if isinstance(c, dict):
                lines.append(f"  {_deep_scrub(c)}")
            else:
                lines.append(f"  {_sanitize_field(c, 300)}")
    else:
        lines.append("  (invalid)")
    lines.append("")

    locked = summary.get("posting_locked", True)
    if locked is False:
        lines.append("Posting locks: OPEN")
    else:
        lines.append("Posting locks: CLOSED")
        lock_reasons = summary.get("posting_lock_reasons", [])
        if isinstance(lock_reasons, list) and lock_reasons:
            for r in lock_reasons:
                lines.append(f"  - {_sanitize_field(r, 200)}")
        else:
            lines.append("  - (no reason provided)")
    lines.append("")
    lines.append("Secrets scrubbed: yes")

    raw = "\n".join(lines)
    # Final scrub pass over whole text as defence in depth
    raw = scrub_secrets(raw)

    # Enforce total report length cap
    if len(raw) > MAX_REPORT_LENGTH:
        _note = "\n...[TRUNCATED: report length exceeded]"
        raw = raw[:MAX_REPORT_LENGTH - len(_note)] + _note

    return raw
