# Mercury draft — nightly_report hardening (15 Dec 2026)

Status: DRAFT ONLY. Asal pipeline apply NAHI kiya. Posting taale band, kuch post/deploy/push/network/secrets/migration nahi.

## Gap (probe se sabit, asal code par)
`pipeline/nightly_report.py` (Phase 6, flag `NIGHTLY_REPORT_ENABLED` exact "true" par nightly_run summary mein text report judta hai):
1. `build_summary({"generation_jobs":123},env={})` TypeError crash — docstring "Never raises" jhootha. Float/object par bhi.
2. Secret leak: `{"token": "SECRET123"}`, `{'api_key': 'SECRET123'}`, dict input, URL userinfo, `ya29.` — sab unscrubbed nikal jaate the.
3. Quotas/conflicts BY REFERENCE copy (caller mutation summary badal deta tha) aur report `{'groq':{'api_key':'SECRET123'}}` verbatim chhaap kar "Secrets scrubbed: yes" bolta tha.
4. Newline injection: channel/job-id mein `\nPosting locks: OPEN` jhoothi report line bana deta tha.
5. Dishonest lock: sirf `POSTING_ENABLED=true` par report "OPEN" — owner `postingFinalOk` strict True aur 2026-12-17 IST floor / `POSTING_NOT_BEFORE` ignore.
6. Date UTC thi, owner IST — aadhi raat ke aas-paas galat din.
7. Waiting sirf `WAITING_` prefix; `WaitingForLyrics`/`waiting_for_lyrics` miss.

## Mercury rounds (low, max 65536, ek-ek call)
- Round 1 (56,963 token): apne 47 test mein 45 PASS, Muse probe 33/38 — quoted JSON/dict-repr secret ab bhi leak, `Authorization: Basic` leak, 500 bade job par report 217,044 char.
- Corrected round (19,215 token): 55 test mein 51 PASS, Muse probe 13/14 — cap marker `__other__` se channel/status cap+1 (51/21), `Authorization:` colon `=` ban gaya, report cap note samet 20,039.
- Muse splice (3 chhote sudhaar): SECRET_KEY_RE separator capture karke preserve; `__other__` ke liye cap ke andar slot reserve (kul ginati phir bhi poori, 200/200); report truncation note cap ke andar.

## Test (offline asal run, /tmp copy)
- Mercury test file splice ke baad: **55/55 PASS**.
- Muse extra probe: **20/20 PASS** — saare leak style, no-false-redact ("token economy is great"), big report exactly 20,000 cap, count 500 preserved, channels capped 50, lock matrix, IST date, existing contract.
- Maujooda `test_phase6_apply_batch_15dec` spliced module ke saath: **8/8 PASS**.

## Behaviour jo badlega (owner ko batana)
- Report date ab IST (+05:30).
- "Posting locks: OPEN" ab tabhi jab POSTING_ENABLED exact true + postingFinalOk strict True + IST date >= max(2026-12-17, valid POSTING_NOT_BEFORE); warna CLOSED + wajah list (`posting_lock_reasons` additive key). Malformed/blank POSTING_NOT_BEFORE = band (fail closed).
- Waiting ginati case-insensitive "waiting" prefix se badhegi (sahi ginati).
- Badi list/field cap + truncation note; channel/status overflow `__other__` bucket mein, kul ginati surakshit.

## Apply-ready
Haan, draft ke roop mein — shart: asal file dobara padh kar poori replacement splice, test file `pipeline/tests/` mein, poori Python+JS suite, phir laptop copy/commit/Rishabh push/CI. Live nightly report (flag ON asal run) NOT VERIFIED.

## Replacement: pipeline/nightly_report.py
```python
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
```

## Test: pipeline/tests/test_nightly_report_hardening_15dec.py
```python
# ===== test_nightly_report_hardening_15dec.py =====
import unittest
import os
import sys
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.dirname(__file__))
import nightly_report as nr


class TestScrubSecrets(unittest.TestCase):
    def test_scrub_secrets_json_style(self):
        result = nr.scrub_secrets('{"token": "SECRET123"}')
        self.assertNotIn('SECRET123', result)
        self.assertIn('[REDACTED]', result)
        self.assertIn('"token"', result)  # key preserved

    def test_scrub_secrets_dict_repr_style(self):
        result = nr.scrub_secrets("{'api_key': 'SECRET123'}")
        self.assertNotIn('SECRET123', result)
        self.assertIn('[REDACTED]', result)
        self.assertIn("'api_key'", result)

    def test_scrub_secrets_quoted_key_no_space(self):
        result = nr.scrub_secrets('"refresh_token":"SECRET123"')
        self.assertNotIn('SECRET123', result)
        self.assertIn('[REDACTED]', result)
        self.assertIn('"refresh_token"', result)

    def test_scrub_secrets_quoted_key_unquoted_value(self):
        result = nr.scrub_secrets('"token"=SECRET123')
        self.assertNotIn('SECRET123', result)
        self.assertIn('[REDACTED]', result)
        self.assertIn('"token"', result)

    def test_scrub_secrets_dict_input(self):
        result = nr.scrub_secrets({"token": "SECRET123"})
        self.assertNotIn('SECRET123', result)
        self.assertIn('[REDACTED]', result)

    def test_scrub_secrets_url_userinfo(self):
        result = nr.scrub_secrets('https://u:FAKEsecret123@host/x')
        self.assertNotIn('SECRET123', result)
        self.assertIn('[REDACTED]', result)

    def test_scrub_secrets_token_prefix(self):
        result = nr.scrub_secrets('ya29.abc123')
        self.assertNotIn('ya29.abc123', result)
        self.assertIn('[REDACTED]', result)

    def test_scrub_secrets_bearer(self):
        result = nr.scrub_secrets('Bearer abc123')
        self.assertNotIn('abc123', result)
        self.assertIn('[REDACTED]', result)

    def test_scrub_secrets_key_value(self):
        result = nr.scrub_secrets('token=SECRET123')
        self.assertNotIn('SECRET123', result)
        self.assertIn('[REDACTED]', result)

    def test_scrub_secrets_no_false_redact(self):
        result = nr.scrub_secrets('token economy is great')
        self.assertEqual(result, 'token economy is great')

    def test_scrub_secrets_no_false_redact_job_id(self):
        result = nr.scrub_secrets('waiting_for_lyrics')
        self.assertEqual(result, 'waiting_for_lyrics')

    def test_scrub_secrets_password_variants(self):
        result = nr.scrub_secrets('password=hunter2 passwd=hunter3 pwd=hunter4')
        self.assertNotIn('hunter2', result)
        self.assertNotIn('hunter3', result)
        self.assertNotIn('hunter4', result)

    def test_scrub_secrets_authorization_basic(self):
        result = nr.scrub_secrets('Authorization: Basic SECRET123')
        self.assertNotIn('SECRET123', result)
        self.assertIn('[REDACTED]', result)
        self.assertIn('Authorization:', result)

    def test_scrub_secrets_authorization_bearer(self):
        result = nr.scrub_secrets('Authorization: Bearer SECRET123')
        self.assertNotIn('SECRET123', result)
        self.assertIn('[REDACTED]', result)
        self.assertIn('Authorization:', result)

    def test_scrub_secrets_authorization_no_scheme(self):
        result = nr.scrub_secrets('Authorization: SECRET123')
        self.assertNotIn('SECRET123', result)
        self.assertIn('[REDACTED]', result)


class TestBuildSummary(unittest.TestCase):
    def test_existing_contract(self):
        state = {
            "generation_jobs": [
                {"channel": "snap", "generation_status": "WAITING_FOR_LYRICS", "id": "job1"},
            ]
        }
        summary = nr.build_summary(state, env={})
        self.assertEqual(summary["per_channel_counts"]["snap"]["WAITING_FOR_LYRICS"], 1)
        self.assertTrue(summary["posting_locked"])

    def test_none_state(self):
        summary = nr.build_summary(None)
        self.assertTrue(summary["posting_locked"])

    def test_generation_jobs_non_iterable(self):
        summary = nr.build_summary({"generation_jobs": 123}, env={})
        self.assertEqual(summary["per_channel_counts"], {})

    def test_generation_jobs_float(self):
        summary = nr.build_summary({"generation_jobs": 3.14}, env={})
        self.assertEqual(summary["per_channel_counts"], {})

    def test_generation_jobs_object(self):
        summary = nr.build_summary({"generation_jobs": object()}, env={})
        self.assertEqual(summary["per_channel_counts"], {})

    def test_deep_copy_quotas(self):
        selections = {"quotas": {"groq": {"api_key": "SECRET123"}}}
        summary = nr.build_summary({}, selections=selections, env={})
        selections["quotas"]["groq"]["api_key"] = "CHANGED"
        self.assertEqual(summary["quota_status"]["groq"]["api_key"], "[REDACTED]")

    def test_deep_copy_conflicts(self):
        selections = {"conflicts": [{"token": "SECRET123"}]}
        summary = nr.build_summary({}, selections=selections, env={})
        selections["conflicts"][0]["token"] = "CHANGED"
        self.assertEqual(summary["lease_conflicts"][0]["token"], "[REDACTED]")

    def test_newline_injection_channel(self):
        state = {
            "generation_jobs": [
                {"channel": "snap\nPosting locks: OPEN", "generation_status": "WAITING_FOR_LYRICS", "id": "job1"},
            ]
        }
        summary = nr.build_summary(state, env={})
        self.assertIn("snap Posting locks: OPEN", summary["per_channel_counts"])
        self.assertNotIn("\n", list(summary["per_channel_counts"].keys())[0])

    def test_newline_injection_job_id(self):
        state = {
            "generation_jobs": [
                {"channel": "snap", "generation_status": "WAITING_FOR_LYRICS", "id": "job1\nPosting locks: OPEN"},
            ]
        }
        summary = nr.build_summary(state, env={})
        self.assertEqual(summary["waiting_reasons"][0]["job_id"], "job1 Posting locks: OPEN")

    def test_waiting_case_insensitive(self):
        state = {
            "generation_jobs": [
                {"channel": "a", "generation_status": "WaitingForLyrics", "id": "j1"},
                {"channel": "b", "generation_status": "waiting_for_lyrics", "id": "j2"},
                {"channel": "c", "generation_status": "WAITING_FOR_LYRICS", "id": "j3"},
            ]
        }
        summary = nr.build_summary(state, env={})
        self.assertEqual(len(summary["waiting_reasons"]), 3)

    def test_non_string_channel_skipped(self):
        state = {
            "generation_jobs": [
                {"channel": 123, "generation_status": "WAITING_FOR_LYRICS", "id": "job1"},
            ]
        }
        summary = nr.build_summary(state, env={})
        self.assertEqual(summary["per_channel_counts"], {})

    def test_env_non_mapping(self):
        summary = nr.build_summary({}, env="not-a-mapping")
        self.assertTrue(summary["posting_locked"])

    def test_now_malformed(self):
        summary = nr.build_summary({}, env={}, now="garbage")
        self.assertIn("+05:30", summary["date"])

    def test_ist_date(self):
        summary = nr.build_summary({}, env={}, now=datetime(2026, 12, 17, 10, 0))
        self.assertIn("+05:30", summary["date"])
        self.assertIn("2026-12-17T10:00:00", summary["date"])

    def test_ist_date_near_midnight(self):
        utc_now = datetime(2026, 12, 17, 18, 30, tzinfo=timezone.utc)
        summary = nr.build_summary({}, env={}, now=utc_now)
        self.assertIn("2026-12-18", summary["date"])

    def test_posting_lock_env_true_alone(self):
        summary = nr.build_summary(None, env={"POSTING_ENABLED": "true"})
        self.assertTrue(summary["posting_locked"])

    def test_posting_lock_final_ok_before_floor(self):
        state = {"postingFinalOk": True}
        env = {"POSTING_ENABLED": "true"}
        now = datetime(2026, 12, 16, 10, 0)
        summary = nr.build_summary(state, env=env, now=now)
        self.assertTrue(summary["posting_locked"])

    def test_posting_lock_final_ok_after_floor(self):
        state = {"postingFinalOk": True}
        env = {"POSTING_ENABLED": "true"}
        now = datetime(2026, 12, 18, 10, 0)
        summary = nr.build_summary(state, env=env, now=now)
        self.assertFalse(summary["posting_locked"])

    def test_posting_lock_malformed_not_before(self):
        state = {"postingFinalOk": True}
        env = {"POSTING_ENABLED": "true", "POSTING_NOT_BEFORE": "garbage"}
        now = datetime(2026, 12, 18, 10, 0)
        summary = nr.build_summary(state, env=env, now=now)
        self.assertTrue(summary["posting_locked"])

    def test_posting_lock_strict_true(self):
        state = {"postingFinalOk": 1}
        env = {"POSTING_ENABLED": "true"}
        now = datetime(2026, 12, 18, 10, 0)
        summary = nr.build_summary(state, env=env, now=now)
        self.assertTrue(summary["posting_locked"])

    def test_posting_lock_not_before_earlier_than_floor(self):
        state = {"postingFinalOk": True}
        env = {"POSTING_ENABLED": "true", "POSTING_NOT_BEFORE": "2026-12-10"}
        now = datetime(2026, 12, 15, 10, 0)
        summary = nr.build_summary(state, env=env, now=now)
        self.assertTrue(summary["posting_locked"])

    def test_posting_lock_not_before_later_than_floor(self):
        state = {"postingFinalOk": True}
        env = {"POSTING_ENABLED": "true", "POSTING_NOT_BEFORE": "2026-12-20"}
        now = datetime(2026, 12, 19, 10, 0)
        summary = nr.build_summary(state, env=env, now=now)
        self.assertTrue(summary["posting_locked"])

    def test_posting_lock_after_not_before(self):
        state = {"postingFinalOk": True}
        env = {"POSTING_ENABLED": "true", "POSTING_NOT_BEFORE": "2026-12-20"}
        now = datetime(2026, 12, 21, 10, 0)
        summary = nr.build_summary(state, env=env, now=now)
        self.assertFalse(summary["posting_locked"])

    def test_posting_lock_reasons_present(self):
        summary = nr.build_summary(None, env={})
        self.assertIsInstance(summary["posting_lock_reasons"], list)
        self.assertTrue(len(summary["posting_lock_reasons"]) > 0)

    def test_waiting_reasons_capped(self):
        # 500 waiting jobs, each with long id/status
        jobs = []
        for i in range(500):
            jobs.append({
                "channel": "ch",
                "generation_status": "WAITING_FOR_LYRICS" + "x" * 5000,
                "id": "job" + "y" * 5000 + str(i),
            })
        state = {"generation_jobs": jobs}
        summary = nr.build_summary(state, env={})
        self.assertLessEqual(len(summary["waiting_reasons"]), nr.MAX_WAITING_REASONS)
        self.assertEqual(summary["waiting_reasons_truncated"], 500 - nr.MAX_WAITING_REASONS)
        # per_channel_counts must reflect all 500 jobs
        total = sum(summary["per_channel_counts"]["ch"].values())
        self.assertEqual(total, 500)

    def test_per_channel_counts_capped(self):
        # 100 distinct channels, each with 1 job
        jobs = []
        for i in range(100):
            jobs.append({
                "channel": f"channel_{i}",
                "generation_status": "WAITING_FOR_LYRICS",
                "id": f"job_{i}",
            })
        state = {"generation_jobs": jobs}
        summary = nr.build_summary(state, env={})
        self.assertLessEqual(len(summary["per_channel_counts"]), nr.MAX_CHANNELS)
        self.assertGreater(summary["per_channel_counts_truncated"]["channels"], 0)

    def test_per_channel_statuses_capped(self):
        # 1 channel, 50 distinct statuses
        jobs = []
        for i in range(50):
            jobs.append({
                "channel": "ch",
                "generation_status": f"STATUS_{i}",
                "id": f"job_{i}",
            })
        state = {"generation_jobs": jobs}
        summary = nr.build_summary(state, env={})
        self.assertLessEqual(len(summary["per_channel_counts"]["ch"]), nr.MAX_STATUSES_PER_CHANNEL)
        self.assertGreater(summary["per_channel_counts_truncated"]["statuses"], 0)


class TestBuildTextReport(unittest.TestCase):
    def test_report_contains_waiting(self):
        state = {
            "generation_jobs": [
                {"channel": "snap", "generation_status": "WAITING_FOR_LYRICS", "id": "job1"},
            ]
        }
        summary = nr.build_summary(state, env={})
        report = nr.build_text_report(summary)
        self.assertIn("WAITING_FOR_LYRICS", report)

    def test_report_malformed_summary(self):
        report = nr.build_text_report("not-a-dict")
        self.assertIn("Invalid summary", report)

    def test_report_locked_zero(self):
        summary = {"posting_locked": 0}
        report = nr.build_text_report(summary)
        self.assertIn("CLOSED", report)
        self.assertNotIn("OPEN", report)

    def test_report_locked_false_string(self):
        summary = {"posting_locked": "false"}
        report = nr.build_text_report(summary)
        self.assertIn("CLOSED", report)
        self.assertNotIn("OPEN", report)

    def test_report_locked_exactly_false(self):
        summary = {"posting_locked": False}
        report = nr.build_text_report(summary)
        self.assertIn("OPEN", report)

    def test_report_secrets_scrubbed(self):
        summary = {
            "quota_status": {"groq": {"api_key": "SECRET123"}},
            "lease_conflicts": [{"token": "SECRET123"}],
        }
        report = nr.build_text_report(summary)
        self.assertNotIn("SECRET123", report)
        self.assertIn("Secrets scrubbed: yes", report)

    def test_report_newline_injection(self):
        summary = {
            "per_channel_counts": {"snap\nPosting locks: OPEN": {"WAITING_FOR_LYRICS": 1}},
        }
        report = nr.build_text_report(summary)
        self.assertNotIn("\nPosting locks: OPEN", report)

    def test_report_truncation(self):
        long_string = "x" * 1000
        summary = {"date": long_string}
        report = nr.build_text_report(summary)
        self.assertIn("TRUNCATED", report)

    def test_report_counts_non_dict(self):
        summary = {"per_channel_counts": "not-a-dict"}
        report = nr.build_text_report(summary)
        self.assertIn("(invalid)", report)

    def test_report_reasons_non_list(self):
        summary = {"waiting_reasons": "not-a-list"}
        report = nr.build_text_report(summary)
        self.assertIn("(invalid)", report)

    def test_report_lock_reasons(self):
        summary = {
            "posting_locked": True,
            "posting_lock_reasons": ["POSTING_ENABLED != 'true'", "postingFinalOk not strictly True"],
        }
        report = nr.build_text_report(summary)
        self.assertIn("POSTING_ENABLED != 'true'", report)
        self.assertIn("postingFinalOk not strictly True", report)

    def test_report_quota_non_dict(self):
        summary = {"quota_status": "not-a-dict"}
        report = nr.build_text_report(summary)
        self.assertIn("not-a-dict", report)

    def test_report_total_length_capped(self):
        # 500 waiting jobs with long ids/statuses
        jobs = []
        for i in range(500):
            jobs.append({
                "channel": "ch",
                "generation_status": "WAITING_FOR_LYRICS" + "x" * 5000,
                "id": "job" + "y" * 5000 + str(i),
            })
        state = {"generation_jobs": jobs}
        summary = nr.build_summary(state, env={})
        report = nr.build_text_report(summary)
        self.assertLessEqual(len(report), nr.MAX_REPORT_LENGTH + 100)  # small tolerance
        self.assertIn("TRUNCATED", report)


if __name__ == "__main__":
    unittest.main()
```

## Agla gap
Apply lane (ye + pichle draft) ya agla untouched gap (novelty_lifecycle / song_asset_linkage / archive_manifest).
