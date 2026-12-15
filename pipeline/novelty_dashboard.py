# pipeline/novelty_dashboard.py
import csv
import hashlib
import io
import json
import re
import uuid
from datetime import datetime, timedelta, timezone

_ALLOWED_EVENT_TYPES = {
    "CANDIDATE_CREATED", "NOVELTY_CHECKED", "NOVELTY_RESERVED",
    "GENERATION_STARTED", "GENERATION_SUCCEEDED", "GENERATION_FAILED",
    "RESERVATION_RELEASED", "RESERVATION_EXPIRED", "OWNER_APPROVED",
    "OWNER_REJECTED", "ASSET_CHANGED", "PUBLISHED", "ARCHIVED",
    "MIGRATION_IMPORTED", "MIGRATION_CONFLICT", "OWNER_OVERRIDE",
}
_BLOCKED_CODES = {
    "PRIVACY", "CORRUPT_LEDGER", "POSTING_LOCK", "INVALID_ASSET",
    "NOVELTY_CHECK_BLOCKED",
}
_ACTIVE_STATUSES = ("RESERVED", "GENERATING")
_POSITIVE_TYPES = ("NOVELTY_CHECKED", "NOVELTY_RESERVED", "GENERATION_SUCCEEDED")
_WINDOW = timedelta(minutes=60)

_CHANNEL_RE = re.compile(r'^[A-Za-z0-9_-]{1,64}$')


def _parse_dt(s):
    if s is None or isinstance(s, datetime):
        return s
    if not isinstance(s, str):
        return None
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d


def _validate_state(state):
    if not isinstance(state, dict):
        return "state must be a dict"
    for key in ("noveltyEvents", "noveltyReservations", "noveltyLedger"):
        if key not in state:
            continue
        val = state[key]
        if not isinstance(val, list):
            return f"{key} must be a list"
        for i, item in enumerate(val):
            if not isinstance(item, dict):
                return f"{key}[{i}] is not a dict"
    for i, ev in enumerate(state.get("noveltyEvents", [])):
        if not isinstance(ev.get("event_type"), str) or not isinstance(ev.get("channel"), str):
            return f"noveltyEvents[{i}] event_type/channel must be strings"
    for i, r in enumerate(state.get("noveltyReservations", [])):
        if not isinstance(r.get("reservation_id"), str) or not isinstance(r.get("status"), str) or not isinstance(r.get("channel"), str):
            return f"noveltyReservations[{i}] reservation_id/status/channel must be strings"
    for i, le in enumerate(state.get("noveltyLedger", [])):
        if not isinstance(le.get("channel"), str):
            return f"noveltyLedger[{i}] channel must be a string"
    return None


def _empty_stats():
    return {
        "last60_coverage": 0,
        "active_reservations": 0,
        "exact_blocked": 0,
        "near_held": 0,
        "cleared": 0,
        "generation_failures": 0,
        "expired_reservations": 0,
        "cas_conflicts": 0,
        "legacy_unverified": 0,
        "recheck_required": 0,
    }


def _reason_tokens(rc):
    """Return set of uppercase tokens from a reason code."""
    if not isinstance(rc, str):
        return set()
    return set(re.split(r'[^A-Za-z0-9]+', rc.upper()))


def _is_valid_channel(ch):
    return isinstance(ch, str) and bool(_CHANNEL_RE.match(ch))


def _has_valid_fingerprint(le):
    fp = le.get("_fp")
    if not isinstance(fp, dict):
        return False
    for src, _ in _FP_FIELDS:
        sub = fp.get(src)
        if isinstance(sub, dict) and isinstance(sub.get("value"), str):
            return True
    return False


def report(state, now_iso=None):
    now = now_iso if now_iso is not None else datetime.now(timezone.utc)
    now = _parse_dt(now)
    if now is None:
        now = datetime.now(timezone.utc)
    err = _validate_state(state)
    if err:
        return {
            "ok": False, "status": "blocked", "reason": err,
            "generated_at": now.isoformat(),
        }

    events = state.get("noveltyEvents", [])
    reservations = state.get("noveltyReservations", [])
    ledger = state.get("noveltyLedger", [])

    channels = {"snap", "editing", "ramtech"}
    # Validate all event/reservation/ledger channels for type (already done in _validate_state)
    # Add valid channels only
    for ev in events:
        ch = ev.get("channel")
        if _is_valid_channel(ch):
            channels.add(ch)
    for r in reservations:
        ch = r.get("channel")
        if _is_valid_channel(ch):
            channels.add(ch)
    for le in ledger:
        ch = le.get("channel")
        if _is_valid_channel(ch):
            channels.add(ch)

    out = {}
    for ch in sorted(channels):
        st = _empty_stats()
        for ev in events:
            if ev.get("channel") != ch:
                continue
            et = ev.get("event_type").upper()
            rc = ev.get("reason_code") or ""
            tokens = _reason_tokens(rc)
            if et == "GENERATION_FAILED":
                st["generation_failures"] += 1
            elif et == "RESERVATION_EXPIRED":
                st["expired_reservations"] += 1

            if "CAS" in tokens or "CONFLICT" in tokens:
                st["cas_conflicts"] += 1
            if "RECHECK" in tokens:
                st["recheck_required"] += 1

            if et == "NOVELTY_CHECKED":
                if "EXACT" in tokens and "NOT" not in tokens:
                    st["exact_blocked"] += 1
                elif "NEAR" in tokens:
                    st["near_held"] += 1
                elif not tokens or "CLEAR" in tokens:
                    st["cleared"] += 1
            elif et == "NOVELTY_RESERVED":
                if "NEAR" in tokens:
                    st["near_held"] += 1

        for r in reservations:
            if r.get("channel") == ch and r.get("status").upper() in _ACTIVE_STATUSES:
                st["active_reservations"] += 1

        for le in ledger:
            if le.get("channel") != ch:
                continue
            st["last60_coverage"] += 1
            if not _has_valid_fingerprint(le):
                st["legacy_unverified"] += 1

        if st["last60_coverage"] > 60:
            st["last60_coverage"] = 60
        out[ch] = st

    return {"ok": True, "channels": out, "generated_at": now.isoformat()}


def _summary_hi(verdict, allowed):
    if allowed:
        return "Clear hai — generate kar sakte ho."
    if verdict in ("EXACT", "EXACT_BLOCK", "DUPLICATE"):
        return "Exact match mila — same creative block kiya."
    if verdict in ("NEAR", "NEAR_HOLD", "NEAR_DUPLICATE"):
        return "Near duplicate hai — hold rakha."
    if verdict == "HOLD":
        return "Hold hai — review chahiye."
    return "Block hua — reason check karo."


def candidate_explanation(verdict):
    if not isinstance(verdict, dict):
        verdict = {
            "verdict": "INVALID", "allowed": False, "matched_creative_id": None,
            "similarity": 0.0, "dimension_scores": {},
            "reasons": ["no verdict data"], "policy_version": "unknown",
        }
    v = str(verdict.get("verdict", "UNKNOWN")).upper()
    allowed_raw = verdict.get("allowed")
    verdict_str = str(verdict.get("verdict", "")).upper()
    allow_verdicts = {"ALLOW", "CLEAR", "GENERATE", "DISTINCT", "TOPIC_OVERLAP"}  # apply splice: asal similarity/registry verdict
    allowed = (allowed_raw is True) and (verdict_str in allow_verdicts)

    mcid = verdict.get("matched_creative_id")
    if not isinstance(mcid, str):
        mcid = None

    dims = verdict.get("dimension_scores")
    if not isinstance(dims, dict):
        dims = {}
    clean_dims = {}
    for k, val in dims.items():
        if isinstance(val, dict):  # apply splice: similarity ka {score,...} roop
            val = val.get("score")
        if isinstance(k, str) and isinstance(val, (int, float)) and not isinstance(val, bool):
            if 0.0 <= val <= 1.0:
                clean_dims[k] = val
    dims = clean_dims

    reasons = verdict.get("reasons")
    if not isinstance(reasons, list):
        reasons = []
    clean_reasons = [r for r in reasons if isinstance(r, str)]
    # cap length and count
    clean_reasons = [r[:200] for r in clean_reasons][:20]

    sim = verdict.get("similarity")
    if isinstance(sim, bool) or not isinstance(sim, (int, float)):
        sim = None
    elif not (0.0 <= sim <= 1.0):
        sim = None
    if sim is None and dims:
        vals = [x for x in dims.values() if isinstance(x, (int, float)) and not isinstance(x, bool)]
        if vals:
            sim = max(vals)

    policy = verdict.get("policy_version")
    if not isinstance(policy, str):
        policy = "unknown"
    policy = policy[:100]

    return {
        "verdict": v,
        "allowed": allowed,
        "matched_creative_id": mcid,
        "similarity": sim,
        "dimension_scores": dict(dims),
        "reasons": clean_reasons,
        "policy_version": policy,
        "summary_hi": _summary_hi(v, allowed),
    }


def _normalize_blocked_code(brc):
    """Return (is_blocked, normalized_str)."""
    if brc is None:
        return False, ""
    if not isinstance(brc, str):
        # non-string non-empty => blocked
        if brc:
            return True, ""
        return False, ""
    s = brc.strip().upper().replace('-', '_').replace(' ', '_')
    if not s:
        return False, ""
    # check if any token (split by '_') is a blocked code, or whole string equals
    tokens = s.split('_')
    if any(t in _BLOCKED_CODES for t in tokens) or s in _BLOCKED_CODES:
        return True, s
    return False, s


def record_override(state, candidate_id, matched_creative_id, reason, owner_id,
                    now_iso, blocked_reason_code=""):
    err = _validate_state(state)
    if err:
        return {"ok": False, "status": "blocked", "reason": err}
    if not isinstance(candidate_id, str) or not candidate_id.strip():
        return {"ok": False, "status": "blocked", "reason": "candidate_id required"}
    candidate_id = candidate_id.strip()
    if not isinstance(reason, str) or not reason.strip():
        return {"ok": False, "status": "blocked", "reason": "reason required"}
    reason = reason.strip()[:500]
    if not isinstance(owner_id, str) or not owner_id.strip():
        return {"ok": False, "status": "blocked", "reason": "owner_id required"}
    owner_id = owner_id.strip()

    is_blocked, brc_norm = _normalize_blocked_code(blocked_reason_code)
    if is_blocked:
        return {"ok": False, "status": "blocked",
                "reason": f"override cannot clear {brc_norm or blocked_reason_code}"}

    ts = _parse_dt(now_iso)
    if ts is None:
        return {"ok": False, "status": "blocked", "reason": "now_iso invalid"}

    # find candidate in ledger
    ch = ""
    found = False
    for le in state.get("noveltyLedger", []):
        if le.get("candidate_id") == candidate_id or le.get("creative_id") == candidate_id:
            found = True
            ch = le.get("channel") or ""
            break
    if not found:
        return {"ok": False, "status": "blocked", "reason": "candidate not in ledger"}
    if not isinstance(ch, str) or not ch:
        return {"ok": False, "status": "blocked", "reason": "ledger channel invalid"}

    events = state.get("noveltyEvents")
    if events is None:
        events = []
        state["noveltyEvents"] = events

    key = hashlib.sha256(
        f"override|{candidate_id}|{matched_creative_id}|{owner_id}|{reason}|{brc_norm}|{ch}".encode()
    ).hexdigest()[:32]
    ev = {
        "event_id": uuid.uuid4().hex,
        "creative_id": candidate_id,
        "channel": ch,
        "event_type": "OWNER_OVERRIDE",
        "job_id": "",
        "reservation_id": "",
        "reason_code": brc_norm or "OWNER_OVERRIDE",
        "created_at": ts.isoformat(),
        "idempotency_key": key,
        "payload": {
            "owner_id": owner_id,
            "matched_creative_id": matched_creative_id,
            "blocked_reason_code": brc_norm,
            "reason": reason,
        },
    }
    for _e in events:
        if isinstance(_e, dict) and _e.get("idempotency_key") == key:
            return {"ok": True, "status": "recorded", "duplicate": True,
                    "event_id": _e.get("event_id"), "idempotency_key": key}
    events.append(ev)
    return {"ok": True, "status": "recorded", "event_id": ev["event_id"],
            "idempotency_key": key}


_FP_FIELDS = (
    ("script_fingerprint", "script_fingerprint_value"),
    ("hook_fingerprint", "hook_fingerprint_value"),
    ("topic_fingerprint", "topic_fingerprint_value"),
    ("metadata_fingerprint", "metadata_fingerprint_value"),
    ("visual_fingerprint", "visual_fingerprint_value"),
    ("audio_fingerprint", "audio_fingerprint_value"),
    ("structure_fingerprint", "structure_fingerprint_value"),
)


def _safe_seq(seq):
    if isinstance(seq, int) and not isinstance(seq, bool) and seq >= 0:
        return seq
    return ""


def _sanitize_cell(value):
    """Escape CSV formula injection."""
    if isinstance(value, str):
        # Strip leading spaces to check for dangerous char
        stripped = value.lstrip()
        if stripped and stripped[0] in ('=', '+', '-', '@', '\t', '\r'):
            return "'" + value
        return value
    return value


def _safe_ledger_row(le):
    row = {}
    for k in ("channel", "job_id", "creative_id", "kind", "candidate_id"):
        row[k] = le.get(k) if isinstance(le.get(k), str) else ""
    row["seq"] = _safe_seq(le.get("seq"))
    for k in ("script_sig", "hook_sig", "visual_sig", "audio_sig"):
        row[k] = le.get(k) if isinstance(le.get(k), str) else ""
    fp = le.get("_fp")
    if isinstance(fp, dict):
        for src, dst in _FP_FIELDS:
            sub = fp.get(src)
            if isinstance(sub, dict) and isinstance(sub.get("value"), str):
                row[dst] = sub["value"]
        sc = fp.get("script_fingerprint") or {}
        hashes = sc.get("shingle_hashes")
        row["shingle_hash_count"] = len(hashes) if isinstance(hashes, list) else 0
    else:
        row["shingle_hash_count"] = 0
    row["verdict"] = None
    row["record_type"] = "ledger"
    return row


def _safe_event_row(ev):
    row = {}
    for k in ("event_id", "creative_id", "channel", "job_id", "event_type",
              "reservation_id", "reason_code", "created_at", "idempotency_key"):
        row[k] = ev.get(k) if isinstance(ev.get(k), str) else ""
    row["verdict"] = ev.get("event_type", "")
    row["record_type"] = "event"
    for k in ("kind", "candidate_id", "seq", "script_sig", "hook_sig",
              "visual_sig", "audio_sig", "script_fingerprint_value",
              "hook_fingerprint_value", "topic_fingerprint_value",
              "metadata_fingerprint_value", "visual_fingerprint_value",
              "audio_fingerprint_value", "structure_fingerprint_value",
              "shingle_hash_count"):
        row[k] = ""
    return row


_CSV_COLS = [
    "record_type", "channel", "job_id", "creative_id", "kind", "candidate_id",
    "seq", "event_type", "reason_code", "created_at", "reservation_id",
    "script_sig", "hook_sig", "visual_sig", "audio_sig",
    "script_fingerprint_value", "hook_fingerprint_value",
    "topic_fingerprint_value", "metadata_fingerprint_value",
    "visual_fingerprint_value", "audio_fingerprint_value",
    "structure_fingerprint_value", "shingle_hash_count", "verdict",
]


def export_json(state):
    err = _validate_state(state)
    if err:
        return json.dumps({"ok": False, "status": "blocked", "reason": err})
    ledger_rows = [_safe_ledger_row(x) for x in state.get("noveltyLedger", [])]
    event_rows = [_safe_event_row(x) for x in state.get("noveltyEvents", [])]
    return json.dumps({"ledger": ledger_rows, "events": event_rows}, indent=2)


def export_csv(state):
    err = _validate_state(state)
    if err:
        return "# blocked\n" + json.dumps(
            {"ok": False, "status": "blocked", "reason": err}
        )
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(_CSV_COLS)
    for le in state.get("noveltyLedger", []):
        row = _safe_ledger_row(le)
        w.writerow([_sanitize_cell(row.get(c, "")) for c in _CSV_COLS])
    for ev in state.get("noveltyEvents", []):
        row = _safe_event_row(ev)
        w.writerow([_sanitize_cell(row.get(c, "")) for c in _CSV_COLS])
    return out.getvalue()
