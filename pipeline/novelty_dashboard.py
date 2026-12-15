# pipeline/novelty_dashboard.py
import csv
import hashlib
import io
import json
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
        if "event_type" not in ev or "channel" not in ev:
            return f"noveltyEvents[{i}] missing event_type/channel"
    for i, r in enumerate(state.get("noveltyReservations", [])):
        if "reservation_id" not in r or "status" not in r or "channel" not in r:
            return f"noveltyReservations[{i}] missing required field"
    for i, le in enumerate(state.get("noveltyLedger", [])):
        if "channel" not in le:
            return f"noveltyLedger[{i}] missing channel"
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

    channels = {"snap", "editing", "ramtech"}  # Muse splice bulk3: teeno channel hamesha
    for ev in events:
        ch = ev.get("channel")
        if isinstance(ch, str) and ch:
            channels.add(ch)
    for r in reservations:
        ch = r.get("channel")
        if isinstance(ch, str) and ch:
            channels.add(ch)
    for le in ledger:
        ch = le.get("channel")
        if isinstance(ch, str) and ch:
            channels.add(ch)

    out = {}
    for ch in sorted(channels):
        st = _empty_stats()
        for ev in events:
            if ev.get("channel") != ch:
                continue
            et = ev.get("event_type")
            rc = str(ev.get("reason_code") or "")
            rc_u = rc.upper()
            if et == "GENERATION_FAILED":
                st["generation_failures"] += 1
            elif et == "RESERVATION_EXPIRED":
                st["expired_reservations"] += 1

            if any(m in rc_u for m in ("CAS", "CONFLICT")):
                st["cas_conflicts"] += 1
            if any(m in rc_u for m in ("RECHECK",)):
                st["recheck_required"] += 1

            if et == "NOVELTY_CHECKED":
                if any(m in rc_u for m in ("EXACT",)):
                    st["exact_blocked"] += 1
                elif any(m in rc_u for m in ("NEAR",)):
                    st["near_held"] += 1
                elif rc_u == "" or any(m in rc_u for m in ("CLEAR",)):
                    st["cleared"] += 1
            elif et == "NOVELTY_RESERVED":
                if any(m in rc_u for m in ("NEAR",)):
                    st["near_held"] += 1

            pass  # Muse splice bulk3: coverage ledger se, neeche

        for r in reservations:
            if r.get("channel") == ch and r.get("status") in _ACTIVE_STATUSES:
                st["active_reservations"] += 1

        for le in ledger:
            if le.get("channel") != ch:
                continue
            st["last60_coverage"] += 1  # Muse splice bulk3
            fp = le.get("_fp")
            if not isinstance(fp, dict):
                st["legacy_unverified"] += 1

        if st["last60_coverage"] > 60:
            st["last60_coverage"] = 60
        out[ch] = st

    return {"ok": True, "channels": out, "generated_at": now.isoformat()}  # Muse splice bulk3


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
    allowed = bool(verdict.get("allowed")) or v in ("ALLOW", "CLEAR", "GENERATE")
    mcid = verdict.get("matched_creative_id")
    dims = verdict.get("dimension_scores") or {}
    if not isinstance(dims, dict):
        dims = {}
    reasons = verdict.get("reasons") or []
    if not isinstance(reasons, list):
        reasons = ["reason data unavailable"]
    sim = verdict.get("similarity")
    if sim is None and dims:
        vals = [x for x in dims.values() if isinstance(x, (int, float))]
        if vals:
            sim = max(vals)
    policy = verdict.get("policy_version") or "unknown"
    return {
        "verdict": v,
        "allowed": allowed,
        "matched_creative_id": mcid,
        "similarity": sim,
        "dimension_scores": dict(dims),
        "reasons": list(reasons),
        "policy_version": str(policy),
        "summary_hi": _summary_hi(v, allowed),
    }


def record_override(state, candidate_id, matched_creative_id, reason, owner_id,
                    now_iso, blocked_reason_code=""):
    err = _validate_state(state)
    if err:
        return {"ok": False, "status": "blocked", "reason": err}
    if not isinstance(candidate_id, str) or not candidate_id:
        return {"ok": False, "status": "blocked", "reason": "candidate_id required"}
    if not isinstance(reason, str) or not reason.strip():
        return {"ok": False, "status": "blocked", "reason": "reason required"}
    if not isinstance(owner_id, str) or not owner_id:
        return {"ok": False, "status": "blocked", "reason": "owner_id required"}
    brc = str(blocked_reason_code or "").upper()
    if brc in _BLOCKED_CODES:
        return {"ok": False, "status": "blocked",
                "reason": f"override cannot clear {brc}"}
    ts = _parse_dt(now_iso) if now_iso else datetime.now(timezone.utc)
    if ts is None:
        ts = datetime.now(timezone.utc)

    ch = ""
    for le in state.get("noveltyLedger", []):
        if le.get("candidate_id") == candidate_id:
            ch = le.get("channel") or ""
            break

    events = state.get("noveltyEvents")
    if events is None:
        events = []
        state["noveltyEvents"] = events

    key = hashlib.sha256(
        f"override|{candidate_id}|{matched_creative_id}|{owner_id}|{reason}".encode()
    ).hexdigest()[:32]
    ev = {
        "event_id": uuid.uuid4().hex,
        "creative_id": candidate_id,
        "channel": ch,
        "event_type": "OWNER_OVERRIDE",
        "job_id": "",
        "reservation_id": "",
        "reason_code": brc or "OWNER_OVERRIDE",
        "created_at": ts.isoformat(),
        "idempotency_key": key,
        "payload": {
            "owner_id": owner_id,
            "matched_creative_id": matched_creative_id,
            "blocked_reason_code": brc,
        },
    }
    for _e in events:  # Muse splice bulk3: idempotent override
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


def _safe_ledger_row(le):
    row = {}
    for k in ("channel", "job_id", "creative_id", "kind", "candidate_id"):
        row[k] = le.get(k) if isinstance(le.get(k), str) else ""
    row["seq"] = le.get("seq") if isinstance(le.get("seq"), int) else ""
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
        w.writerow([row.get(c, "") for c in _CSV_COLS])
    for ev in state.get("noveltyEvents", []):
        row = _safe_event_row(ev)
        w.writerow([row.get(c, "") for c in _CSV_COLS])
    return out.getvalue()
