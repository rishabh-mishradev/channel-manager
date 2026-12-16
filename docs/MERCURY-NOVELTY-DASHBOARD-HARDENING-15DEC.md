# Mercury novelty_dashboard hardening draft — 15 Dec 2026

Asal pipeline apply NAHI kiya. Draft hai, apply lane mein splice hoga.

## Gap (probe se sabit, asal code par)
- `candidate_explanation`: `allowed="false"` string par allowed True + "Clear hai" summary EXACT_BLOCK par bhi; verdict ALLOW + allowed=False par bhi True. similarity NaN/inf/True/"0.9"/5 pass-through, dimension_scores bool/NaN rakhe, similarity True derive, reasons nested dict rakhe.
- `record_override`: blocked code bypass — "privacy ", " PRIVACY", "PRIVACY_BLOCK", "posting-lock", 123, ["PRIVACY"] sab recorded. Unknown candidate channel "" ke saath recorded, owner_id="  " accept, bad now_iso chup-chaap now se badla, idempotency key blocked code ignore (NEAR ke baad EXACT duplicate).
- `report`: substring ginati — NOT_EXACT_CLEAR exact_blocked, CASUAL cas_conflicts. Lowercase event_type/status miss. `_fp={}` verified gin liya (legacy_unverified 0). Channel "snap\nPosting locks: OPEN" spoof channel banata tha. int channel/event_type validation pass.
- `export_csv`: formula injection — =cmd/@SUM/+2+2/-2+2/=HYPERLINK raw. seq=True export.

## Mercury rounds (low, ek-ek call)
- Round 1 (14,875 token): poora module + test. Module Muse probe 16/16 PASS, maujooda dashboard test 15/15 PASS. Test file mein sys.path insert gayab (ModuleNotFoundError).
- Corrected round sirf test file (7,064 token): path theek, par 28 mein 2 FAIL + 1 ERROR test-galti se — NOT_EXACT_CLEAR ka CLEAR token ginati 2 (module sahi), blocked-format test valid khaali state par blocked ummeed, return mein payload invent (payload event mein hai). Muse test-splice 3 sudhaar.

## Final design
- allowed True sirf allowed exactly True + allow verdict dono; takraav/malformed = False. similarity finite non-bool 0..1 warna None, dims sirf valid, reasons sirf str cap ke saath.
- Blocked code normalize (strip/upper/-_ ), token-segment match, non-str blocked. Candidate ledger mein hona zaroori, channel wahi se. owner/candidate/reason strip non-empty. now_iso valid zaroori, silent now band. Idempotency key mein blocked code + channel. Blocked = state unchanged.
- Report token-based reason ginati, event/status case-insensitive, _fp bina fingerprint value = legacy_unverified, channel naam ^[A-Za-z0-9_-]{1,64}$ warna row channel-creation se bahar, type validation sakht.
- CSV formula cell par single-quote prefix, seq exact int>=0 warna khaali.

## Test (offline /tmp overlay, network-zero)
- Naya hardening test 28/28 PASS, maujooda dashboard 15/15, fingerprints 21/21, registry 13/13, similarity 9/9, schedule-resume 2/2 PASS.
- Fault-injection 9/10: duplicate-idempotency test unknown candidate "cand1" par override karta hai, strict niyam se blocked — apply par us fixture mein ledger row jodna hoga.

## Behaviour badlav owner ko batana hai
- Unknown candidate override ab BLOCKED (pehle channel "" event banta tha).
- Bad/missing now_iso override BLOCKED (pehle chup-chaap abhi ka samay).
- Malformed type wali state report/export mein blocked (pehle chup ignore).
- NOT_EXACT_CLEAR cleared ginega, exact nahi.

## Apply-ready
Haan draft ke roop mein — poori file replacement + naya test file + fault-injection fixture sudhaar + poori suite Windows laptop samet. Live dashboard NOT VERIFIED. Kuch post/deploy/push/network/secrets/migration nahi, posting taale band.

## pipeline/novelty_dashboard.py (draft replacement)
```python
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
    allow_verdicts = {"ALLOW", "CLEAR", "GENERATE"}
    allowed = (allowed_raw is True) and (verdict_str in allow_verdicts)

    mcid = verdict.get("matched_creative_id")
    if not isinstance(mcid, str):
        mcid = None

    dims = verdict.get("dimension_scores")
    if not isinstance(dims, dict):
        dims = {}
    clean_dims = {}
    for k, val in dims.items():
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
```

## pipeline/tests/test_novelty_dashboard_hardening.py (naya)
```python
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import unittest
import json
import re
from datetime import datetime, timezone
from novelty_dashboard import (
    report, candidate_explanation, record_override, export_csv, export_json,
    _validate_state, _BLOCKED_CODES
)


class TestCandidateExplanationHardening(unittest.TestCase):
    def test_allowed_requires_true_and_allow_verdict(self):
        # allowed=True but verdict not allow => False
        v = {"verdict": "EXACT_BLOCK", "allowed": True}
        res = candidate_explanation(v)
        self.assertFalse(res["allowed"])
        # allowed="false" string => False
        v = {"verdict": "ALLOW", "allowed": "false"}
        res = candidate_explanation(v)
        self.assertFalse(res["allowed"])
        # allowed=True and ALLOW => True
        v = {"verdict": "ALLOW", "allowed": True}
        res = candidate_explanation(v)
        self.assertTrue(res["allowed"])

    def test_similarity_strict(self):
        # NaN -> None
        v = {"verdict": "ALLOW", "allowed": True, "similarity": float('nan')}
        self.assertIsNone(candidate_explanation(v)["similarity"])
        # inf -> None
        v["similarity"] = float('inf')
        self.assertIsNone(candidate_explanation(v)["similarity"])
        # True -> None
        v["similarity"] = True
        self.assertIsNone(candidate_explanation(v)["similarity"])
        # "0.9" -> None
        v["similarity"] = "0.9"
        self.assertIsNone(candidate_explanation(v)["similarity"])
        # 5 -> None
        v["similarity"] = 5
        self.assertIsNone(candidate_explanation(v)["similarity"])
        # 0.5 -> 0.5
        v["similarity"] = 0.5
        self.assertEqual(candidate_explanation(v)["similarity"], 0.5)

    def test_dimension_scores_filtered(self):
        dims = {
            "a": 0.5,
            "b": True,
            "c": float('nan'),
            "d": 2,
            "e": "0.1",
            123: 0.3,
        }
        v = {"verdict": "ALLOW", "allowed": True, "dimension_scores": dims}
        res = candidate_explanation(v)
        self.assertEqual(res["dimension_scores"], {"a": 0.5})

    def test_reasons_only_strings_capped(self):
        reasons = ["ok", 123, None, {"x": 1}, "a" * 500]
        v = {"verdict": "ALLOW", "allowed": True, "reasons": reasons}
        res = candidate_explanation(v)
        self.assertTrue(all(isinstance(r, str) for r in res["reasons"]))
        self.assertLessEqual(len(res["reasons"]), 20)
        self.assertTrue(all(len(r) <= 200 for r in res["reasons"]))

    def test_matched_creative_id_str_or_none(self):
        v = {"verdict": "ALLOW", "allowed": True, "matched_creative_id": 123}
        self.assertIsNone(candidate_explanation(v)["matched_creative_id"])
        v["matched_creative_id"] = "abc"
        self.assertEqual(candidate_explanation(v)["matched_creative_id"], "abc")

    def test_policy_version_capped(self):
        v = {"verdict": "ALLOW", "allowed": True, "policy_version": "x" * 500}
        self.assertLessEqual(len(candidate_explanation(v)["policy_version"]), 100)


class TestRecordOverrideHardening(unittest.TestCase):
    def _base_state(self):
        return {
            "noveltyEvents": [],
            "noveltyReservations": [],
            "noveltyLedger": [
                {"channel": "snap", "candidate_id": "c1", "creative_id": "cr1"}
            ],
        }

    def test_blocked_code_normalization(self):
        state = self._base_state()
        # "privacy " -> blocked
        res = record_override(state, "c1", "cr1", "reason", "owner", "2024-01-01T00:00:00Z", "privacy ")
        self.assertEqual(res["status"], "blocked")
        # " PRIVACY" -> blocked
        res = record_override(state, "c1", "cr1", "reason", "owner", "2024-01-01T00:00:00Z", " PRIVACY")
        self.assertEqual(res["status"], "blocked")
        # "PRIVACY_BLOCK" -> blocked (token PRIVACY)
        res = record_override(state, "c1", "cr1", "reason", "owner", "2024-01-01T00:00:00Z", "PRIVACY_BLOCK")
        self.assertEqual(res["status"], "blocked")
        # "posting-lock" -> blocked (POSTING_LOCK)
        res = record_override(state, "c1", "cr1", "reason", "owner", "2024-01-01T00:00:00Z", "posting-lock")
        self.assertEqual(res["status"], "blocked")
        # 123 -> blocked
        res = record_override(state, "c1", "cr1", "reason", "owner", "2024-01-01T00:00:00Z", 123)
        self.assertEqual(res["status"], "blocked")
        # ["PRIVACY"] -> blocked
        res = record_override(state, "c1", "cr1", "reason", "owner", "2024-01-01T00:00:00Z", ["PRIVACY"])
        self.assertEqual(res["status"], "blocked")

    def test_candidate_must_exist_in_ledger(self):
        state = self._base_state()
        res = record_override(state, "nonexistent", "cr1", "reason", "owner", "2024-01-01T00:00:00Z")
        self.assertEqual(res["status"], "blocked")

    def test_channel_must_be_nonempty_str(self):
        state = self._base_state()
        state["noveltyLedger"][0]["channel"] = ""
        res = record_override(state, "c1", "cr1", "reason", "owner", "2024-01-01T00:00:00Z")
        self.assertEqual(res["status"], "blocked")

    def test_owner_candidate_strip(self):
        state = self._base_state()
        res = record_override(state, " c1 ", "cr1", " reason ", " owner ", "2024-01-01T00:00:00Z")
        self.assertEqual(res["status"], "recorded")
        self.assertEqual(state["noveltyEvents"][-1]["payload"]["owner_id"], "owner")
        self.assertEqual(state["noveltyEvents"][-1]["payload"]["matched_creative_id"], "cr1")

    def test_now_iso_required_valid(self):
        state = self._base_state()
        res = record_override(state, "c1", "cr1", "reason", "owner", "not-a-date")
        self.assertEqual(res["status"], "blocked")
        res = record_override(state, "c1", "cr1", "reason", "owner", None)
        self.assertEqual(res["status"], "blocked")

    def test_idempotency_key_includes_blocked_code_and_channel(self):
        state = self._base_state()
        res1 = record_override(state, "c1", "cr1", "reason", "owner", "2024-01-01T00:00:00Z", "OWNER_OVERRIDE")
        res2 = record_override(state, "c1", "cr1", "reason", "owner", "2024-01-01T00:00:00Z", "OWNER_OVERRIDE")
        self.assertTrue(res2["duplicate"])
        self.assertEqual(res1["event_id"], res2["event_id"])
        # Different blocked code should produce different key
        res3 = record_override(state, "c1", "cr1", "reason", "owner", "2024-01-01T00:00:00Z", "OTHER")
        self.assertNotEqual(res1["idempotency_key"], res3["idempotency_key"])

    def test_blocked_state_unchanged(self):
        state = self._base_state()
        import copy
        before = copy.deepcopy(state)
        record_override(state, "c1", "cr1", "reason", "owner", "bad-date")
        self.assertEqual(state, before)


class TestReportHardening(unittest.TestCase):
    def _base_state(self):
        return {
            "noveltyEvents": [],
            "noveltyReservations": [],
            "noveltyLedger": [],
        }

    def test_reason_token_matching(self):
        state = self._base_state()
        state["noveltyEvents"] = [
            {"channel": "snap", "event_type": "NOVELTY_CHECKED", "reason_code": "NOT_EXACT_CLEAR"},
            {"channel": "snap", "event_type": "NOVELTY_CHECKED", "reason_code": "CASUAL_RECHECKED_NEAR"},
            {"channel": "snap", "event_type": "NOVELTY_CHECKED", "reason_code": "EXACT"},
            {"channel": "snap", "event_type": "NOVELTY_CHECKED", "reason_code": "CLEAR"},
        ]
        res = report(state)
        snap = res["channels"]["snap"]
        self.assertEqual(snap["exact_blocked"], 1)  # only EXACT
        self.assertEqual(snap["cleared"], 2)  # NOT_EXACT_CLEAR + CLEAR tokens
        self.assertEqual(snap["cas_conflicts"], 0)  # CASUAL not counted
        self.assertEqual(snap["recheck_required"], 0)  # RECHECKED not counted

    def test_event_type_case_insensitive(self):
        state = self._base_state()
        state["noveltyEvents"] = [
            {"channel": "snap", "event_type": "generation_failed", "reason_code": ""},
            {"channel": "snap", "event_type": "NOVELTY_CHECKED", "reason_code": "NEAR"},
        ]
        res = report(state)
        snap = res["channels"]["snap"]
        self.assertEqual(snap["generation_failures"], 1)
        self.assertEqual(snap["near_held"], 1)

    def test_legacy_unverified_when_no_fingerprint(self):
        state = self._base_state()
        state["noveltyLedger"] = [
            {"channel": "ramtech", "_fp": {}},
            {"channel": "ramtech", "_fp": {"script_fingerprint": {"value": "abc"}}},
        ]
        res = report(state)
        self.assertEqual(res["channels"]["ramtech"]["legacy_unverified"], 1)

    def test_channel_validation(self):
        state = self._base_state()
        state["noveltyEvents"] = [
            {"channel": "snap\nPosting locks: OPEN", "event_type": "NOVELTY_CHECKED", "reason_code": ""},
            {"channel": "valid_channel", "event_type": "NOVELTY_CHECKED", "reason_code": ""},
        ]
        res = report(state)
        self.assertIn("snap", res["channels"])
        self.assertNotIn("snap\nPosting locks: OPEN", res["channels"])
        self.assertIn("valid_channel", res["channels"])

    def test_non_string_channel_blocks(self):
        state = self._base_state()
        state["noveltyEvents"] = [
            {"channel": 123, "event_type": "NOVELTY_CHECKED", "reason_code": ""},
        ]
        res = report(state)
        self.assertFalse(res["ok"])

    def test_default_channels_always_present(self):
        state = self._base_state()
        res = report(state)
        self.assertIn("snap", res["channels"])
        self.assertIn("editing", res["channels"])
        self.assertIn("ramtech", res["channels"])

    def test_last60_cap(self):
        state = self._base_state()
        state["noveltyLedger"] = [{"channel": "snap"} for _ in range(70)]
        res = report(state)
        self.assertEqual(res["channels"]["snap"]["last60_coverage"], 60)


class TestExportHardening(unittest.TestCase):
    def _base_state(self):
        return {
            "noveltyEvents": [],
            "noveltyReservations": [],
            "noveltyLedger": [
                {"channel": "snap", "seq": True, "creative_id": "=cmd|' /C calc'!A0"},
            ],
        }

    def test_csv_formula_injection_escaped(self):
        state = self._base_state()
        csv_out = export_csv(state)
        self.assertIn("'=cmd|' /C calc'!A0", csv_out)
        self.assertNotIn("\n=cmd", csv_out)

    def test_seq_bool_exported_as_empty(self):
        state = self._base_state()
        json_out = json.loads(export_json(state))
        self.assertEqual(json_out["ledger"][0]["seq"], "")
        csv_out = export_csv(state)
        # find seq column value
        lines = csv_out.strip().split('\n')
        header = lines[0].split(',')
        seq_idx = header.index("seq")
        row = lines[1].split(',')
        self.assertEqual(row[seq_idx], "")

    def test_seq_int_exported(self):
        state = self._base_state()
        state["noveltyLedger"][0]["seq"] = 5
        json_out = json.loads(export_json(state))
        self.assertEqual(json_out["ledger"][0]["seq"], 5)

    def test_blocked_format(self):
        state = {"noveltyEvents": "malformed"}
        csv_out = export_csv(state)
        self.assertTrue(csv_out.startswith("# blocked\n"))
        json_out = export_json(state)
        self.assertIn('"status": "blocked"', json_out)


class TestValidateStateStricter(unittest.TestCase):
    def test_event_type_channel_must_be_str(self):
        state = {"noveltyEvents": [{"event_type": 1, "channel": "snap"}]}
        self.assertIsNotNone(_validate_state(state))
        state = {"noveltyEvents": [{"event_type": "X", "channel": 1}]}
        self.assertIsNotNone(_validate_state(state))

    def test_reservation_fields_must_be_str(self):
        state = {"noveltyReservations": [{"reservation_id": 1, "status": "RESERVED", "channel": "snap"}]}
        self.assertIsNotNone(_validate_state(state))

    def test_ledger_channel_must_be_str(self):
        state = {"noveltyLedger": [{"channel": 1}]}
        self.assertIsNotNone(_validate_state(state))

    def test_valid_state_passes(self):
        state = {
            "noveltyEvents": [{"event_type": "X", "channel": "snap"}],
            "noveltyReservations": [{"reservation_id": "r", "status": "RESERVED", "channel": "snap"}],
            "noveltyLedger": [{"channel": "snap"}],
        }
        self.assertIsNone(_validate_state(state))


if __name__ == "__main__":
    unittest.main()
```
