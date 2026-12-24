# pipeline/novelty_persistence.py
"""Persistence utilities for novelty tracking with Supabase-style CAS."""

import copy
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

try:
    from .novelty_lifecycle import reserve
except ImportError:
    from novelty_lifecycle import reserve  # Muse splice: flat pipeline import


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------

TERMINAL_STATUSES = {"RELEASED", "EXPIRED", "GENERATED", "FAILED"}

def _fetch_fresh(client):
    """Read-after-write asal fresh padho (A4) — cache wala fetch
    purana state dikha kar jhootha verify kar deta tha. Purane
    fake client (bina fresh arg) par saaf fallback."""
    try:
        return client.fetch(fresh=True)
    except TypeError:
        return client.fetch()




def _raise_invalid(field: str, expected: str, got: Any) -> None:
    raise ValueError(f"'{field}' {expected}, got {type(got).__name__}")


def _validate_dict(value: Any, field: str) -> dict:
    if not isinstance(value, dict):
        _raise_invalid(field, "must be a dict", value)
    return value


def _validate_nonempty_str(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        _raise_invalid(field, "must be a non-empty string", value)
    return value


def _validate_int_ge0(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        _raise_invalid(field, "must be an int >= 0", value)
    return value


def _validate_sig_str(value: Any, field: str) -> str:
    if not isinstance(value, str):
        _raise_invalid(field, "must be a string", value)
    return value


def _get_required_list(state: dict, key: str) -> list:
    """Return the list for `key`; raise ValueError if present but not a list."""
    if key not in state:
        return []
    val = state[key]
    if not isinstance(val, list):
        raise ValueError(f"'{key}' must be a list, got {type(val).__name__}")
    return val


def _parse_iso_utc(value: Any) -> Optional[datetime]:
    """Parse ISO 8601 string to timezone-aware UTC datetime. Returns None on failure.

    Naive datetimes are treated as UTC.
    """
    if not isinstance(value, str):
        return None
    try:
        if value.endswith("Z") or value.endswith("z"):
            value = value[:-1] + "+00:00"
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


# ---------------------------------------------------------------------------
# Secret redaction
# ---------------------------------------------------------------------------

def _redact(text: str) -> str:
    """Redact common secret patterns and truncate to keep messages short."""
    if not isinstance(text, str):
        text = str(text)
    text = re.sub(r"(?i)(authorization|auth)\s*[:=]\s*[^\n]*", r"\1=<redacted>", text)
    text = re.sub(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]+", "Bearer <redacted>", text)
    text = re.sub(
        r"(?i)(token|key|secret|password|apikey|api_key)\s*[:=]\s*[^\s&]+",
        r"\1=<redacted>",
        text,
    )
    if len(text) > 200:
        text = text[:197] + "..."
    return text


# ---------------------------------------------------------------------------
# Merge helpers
# ---------------------------------------------------------------------------

def _merge_events(base: list, local: list, fresh: list) -> list:
    """Union by event_id; entries without event_id kept, deduped exact."""
    by_id: Dict[Any, tuple] = {}
    no_id: List[dict] = []

    for rank, src in enumerate((base, local, fresh)):
        for ev in src:
            if not isinstance(ev, dict):
                raise ValueError(
                    f"noveltyEvents entry must be a dict, got {type(ev).__name__}"
                )
            eid = ev.get("event_id")
            if eid is None:
                no_id.append(copy.deepcopy(ev))
                continue
            _validate_nonempty_str(eid, "noveltyEvents.event_id")
            if "seq" in ev:
                seq = _validate_int_ge0(ev["seq"], "noveltyEvents.seq")
            else:
                seq = float("-inf")
            prev = by_id.get(eid)
            if prev is None or (seq, rank) > (prev[0], prev[1]):
                by_id[eid] = (seq, rank, copy.deepcopy(ev))

    merged = [v[2] for v in by_id.values()]

    # Dedupe no_id entries (exact dict equality)
    seen = set()
    for ev in no_id:
        key = tuple(sorted((k, repr(v)) for k, v in ev.items()))
        if key not in seen:
            seen.add(key)
            merged.append(ev)

    # Order: seq, then event_id
    merged.sort(key=lambda e: (e.get("seq", float("inf")), e.get("event_id", "")))
    return merged


def _reservation_prefers(a: dict, b: dict) -> bool:
    """True if `a` should replace `b` by terminal status or lease_version."""
    a_status = a.get("status", "")
    b_status = b.get("status", "")
    a_term = isinstance(a_status, str) and a_status.upper() in TERMINAL_STATUSES
    b_term = isinstance(b_status, str) and b_status.upper() in TERMINAL_STATUSES
    if a_term != b_term:
        return a_term
    a_lv = a.get("lease_version", -1)
    b_lv = b.get("lease_version", -1)
    if a_lv != b_lv:
        return a_lv > b_lv
    return False


def _merge_reservations(base: list, local: list, fresh: list, notes: list) -> list:
    """Union by reservation_id; terminal beats non-terminal, then higher lease_version, tie fresh."""
    by_id: Dict[Any, dict] = {}

    for src_name, src in (("base", base), ("local", local), ("fresh", fresh)):
        for res in src:
            if not isinstance(res, dict):
                raise ValueError(
                    f"noveltyReservations entry must be a dict, got {type(res).__name__}"
                )
            rid = res.get("reservation_id")
            if rid is None:
                raise ValueError("noveltyReservations.reservation_id is required")
            _validate_nonempty_str(rid, "noveltyReservations.reservation_id")
            if "lease_version" in res:
                _validate_int_ge0(res["lease_version"], "noveltyReservations.lease_version")
            if "status" in res and not isinstance(res["status"], str):
                raise ValueError("noveltyReservations.status must be a string")

            res_copy = copy.deepcopy(res)
            existing = by_id.get(rid)
            if existing is None:
                by_id[rid] = res_copy
                continue

            if _reservation_prefers(res_copy, existing):
                by_id[rid] = res_copy
                notes.append(
                    f"noveltyReservations {rid}: replaced {existing.get('status')} -> {res_copy.get('status')}"
                )
            elif not _reservation_prefers(existing, res_copy):
                if src_name == "fresh":
                    by_id[rid] = res_copy
                    notes.append(f"noveltyReservations {rid}: tie resolved from fresh")

    return list(by_id.values())


def _merge_ledger(base: list, local: list, fresh: list) -> list:
    """Union by (channel, job_id, sorted *_sig items); missing job_id kept, deduped exact."""
    by_key: Dict[tuple, tuple] = {}
    no_job: List[dict] = []

    for rank, src in enumerate((base, local, fresh)):
        for entry in src:
            if not isinstance(entry, dict):
                raise ValueError(
                    f"noveltyLedger entry must be a dict, got {type(entry).__name__}"
                )
            for k, v in entry.items():
                if k.endswith("_sig"):
                    _validate_sig_str(v, f"noveltyLedger.{k}")

            if "job_id" not in entry:
                no_job.append(copy.deepcopy(entry))
                continue

            job_id = _validate_nonempty_str(entry["job_id"], "noveltyLedger.job_id")
            if "channel" in entry:
                channel = _validate_nonempty_str(entry["channel"], "noveltyLedger.channel")
            else:
                channel = ""

            sig_items = tuple(sorted((k, v) for k, v in entry.items() if k.endswith("_sig")))
            key = (channel, job_id, sig_items)
            prev = by_key.get(key)
            if prev is None or rank >= prev[0]:
                by_key[key] = (rank, copy.deepcopy(entry))

    merged = [v[1] for v in by_key.values()]

    # Dedupe no_job entries (exact dict equality)
    seen = set()
    for entry in no_job:
        key = tuple(sorted((k, repr(v)) for k, v in entry.items()))
        if key not in seen:
            seen.add(key)
            merged.append(entry)

    return merged


def merge_novelty_keys(base: dict, local: dict, fresh: dict, notes: list) -> dict:
    """
    Merge novelty-specific keys across base, local, and fresh states.

    Returns dict with keys 'noveltyLedger', 'noveltyEvents', 'noveltyReservations'.
    Raises ValueError if any of these keys is present but not a list.
    """
    if not isinstance(base, dict) or not isinstance(local, dict) or not isinstance(fresh, dict):
        raise ValueError("base, local, fresh must be dicts")
    if not isinstance(notes, list):
        raise ValueError("notes must be a list")

    b_events = _get_required_list(base, "noveltyEvents")
    l_events = _get_required_list(local, "noveltyEvents")
    f_events = _get_required_list(fresh, "noveltyEvents")

    b_res = _get_required_list(base, "noveltyReservations")
    l_res = _get_required_list(local, "noveltyReservations")
    f_res = _get_required_list(fresh, "noveltyReservations")

    b_led = _get_required_list(base, "noveltyLedger")
    l_led = _get_required_list(local, "noveltyLedger")
    f_led = _get_required_list(fresh, "noveltyLedger")

    return {
        "noveltyEvents": _merge_events(b_events, l_events, f_events),
        "noveltyReservations": _merge_reservations(b_res, l_res, f_res, notes),
        "noveltyLedger": _merge_ledger(b_led, l_led, f_led),
    }


# ---------------------------------------------------------------------------
# CAS wrapper
# ---------------------------------------------------------------------------

def _verify_reservation(state2: Any, rid: str, reservation: dict, now_iso: str, lease_owner: str) -> Optional[str]:
    """Verify read-after-write state. Returns None on success, or error message."""
    if not isinstance(state2, dict):
        return "read-after-write state is not a dict"
    reservations = state2.get("noveltyReservations")
    if not isinstance(reservations, list):
        return "noveltyReservations is not a list"
    matches = [x for x in reservations if isinstance(x, dict) and x.get("reservation_id") == rid]
    if len(matches) != 1:
        return f"read-after-write: expected 1 reservation, found {len(matches)}"
    match = matches[0]
    if match.get("status") != "RESERVED":
        return f"read-after-write: unexpected status {match.get('status')!r}"
    if match.get("lease_owner") != lease_owner:
        return "read-after-write: lease_owner mismatch"
    if match.get("job_id") != reservation.get("job_id"):
        return "read-after-write: job_id mismatch"
    if match.get("channel") != reservation.get("channel"):
        return "read-after-write: channel mismatch"
    expires_at = match.get("expires_at")
    expires_dt = _parse_iso_utc(expires_at)
    now_dt = _parse_iso_utc(now_iso)
    if expires_dt is None or now_dt is None or expires_dt <= now_dt:
        return "read-after-write: expires_at not in future"
    return None


def reserve_with_cas(
    client,
    channel: str,
    job_id: str,
    candidate_fp: dict,
    now_iso: str,
    ttl_seconds: int = 3600,
    lease_owner: str = "nightly",
    max_attempts: int = 3,
) -> dict:
    """
    CAS loop around novelty_lifecycle.reserve().

    client must expose fetch() -> dict and upsert(state). Conflicts are caught
    by exception class name (SupabaseConflictError). All other errors block.
    """
    if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or not (1 <= max_attempts <= 10):
        return {
            "ok": False,
            "status": "block",
            "verdict": "NOVELTY_CHECK_BLOCKED",
            "wajah": "max_attempts must be an int between 1 and 10",
            "attempts": 0,
        }
    if not isinstance(candidate_fp, dict):
        return {
            "ok": False,
            "status": "block",
            "verdict": "NOVELTY_CHECK_BLOCKED",
            "wajah": "candidate_fp must be a dict",
            "attempts": 0,
        }
    if not isinstance(now_iso, str) or _parse_iso_utc(now_iso) is None:
        return {
            "ok": False,
            "status": "block",
            "verdict": "NOVELTY_CHECK_BLOCKED",
            "wajah": "now_iso must be a valid ISO 8601 string",
            "attempts": 0,
        }

    for attempt in range(1, max_attempts + 1):
        # 1. Fetch
        try:
            state = client.fetch()
        except Exception as exc:
            return {
                "ok": False,
                "status": "block",
                "verdict": "NOVELTY_CHECK_BLOCKED",
                "wajah": f"fetch failed: {_redact(str(exc))}",
                "attempts": attempt,
            }
        if not isinstance(state, dict):
            return {
                "ok": False,
                "status": "block",
                "verdict": "NOVELTY_CHECK_BLOCKED",
                "wajah": "fetch did not return dict",
                "attempts": attempt,
            }

        # 2. Compute work (deep copy)
        work = copy.deepcopy(state)
        try:
            r = reserve(
                work,
                channel=channel,
                job_id=job_id,
                candidate_fp=candidate_fp,
                now_iso=now_iso,
                ttl_seconds=ttl_seconds,
                lease_owner=lease_owner,
            )
        except Exception as exc:
            return {
                "ok": False,
                "status": "block",
                "verdict": "NOVELTY_CHECK_BLOCKED",
                "wajah": f"reserve computation failed: {_redact(str(exc))}",
                "attempts": attempt,
            }

        if not isinstance(r, dict):
            return {
                "ok": False,
                "status": "block",
                "verdict": "NOVELTY_CHECK_BLOCKED",
                "wajah": "reserve returned non-dict",
                "attempts": attempt,
            }
        # 3. If reserve declined, return as-is without upsert
        if not r.get("ok"):
            return r

        reservation = r.get("reservation") or {}
        rid = reservation.get("reservation_id")
        if rid is None:
            return {
                "ok": False,
                "status": "block",
                "verdict": "NOVELTY_CHECK_BLOCKED",
                "wajah": "reservation missing id",
                "attempts": attempt,
            }

        # 4. Duplicate: skip upsert, verify existing reservation
        if r.get("duplicate"):
            try:
                state2 = _fetch_fresh(client)
            except Exception as exc:
                return {
                    "ok": False,
                    "status": "block",
                    "verdict": "NOVELTY_CHECK_BLOCKED",
                    "wajah": f"read-after-write fetch failed: {_redact(str(exc))}",
                    "attempts": attempt,
                }
            err = _verify_reservation(state2, rid, reservation, now_iso, lease_owner)
            if err is not None:
                return {
                    "ok": False,
                    "status": "block",
                    "verdict": "NOVELTY_CHECK_BLOCKED",
                    "wajah": err,
                    "attempts": attempt,
                }
            return {"ok": True, "reservation": reservation, "attempts": attempt, "duplicate": True}

        # 5. Upsert with conflict detection
        try:
            client.upsert(work)
        except Exception as exc:
            if type(exc).__name__ == "SupabaseConflictError":
                continue  # retry
            return {
                "ok": False,
                "status": "block",
                "verdict": "NOVELTY_CHECK_BLOCKED",
                "wajah": f"unexpected upsert error: {_redact(str(exc))}",
                "attempts": attempt,
            }

        # 6. Read-after-write verification
        try:
            state2 = _fetch_fresh(client)
        except Exception as exc:
            return {
                "ok": False,
                "status": "block",
                "verdict": "NOVELTY_CHECK_BLOCKED",
                "wajah": f"read-after-write fetch failed: {_redact(str(exc))}",
                "attempts": attempt,
            }

        err = _verify_reservation(state2, rid, reservation, now_iso, lease_owner)
        if err is not None:
            return {
                "ok": False,
                "status": "block",
                "verdict": "NOVELTY_CHECK_BLOCKED",
                "wajah": err,
                "attempts": attempt,
            }

        return {"ok": True, "reservation": reservation, "attempts": attempt}

    return {
        "ok": False,
        "status": "hold",
        "verdict": "NOVELTY_CAS_CONFLICT",
        "wajah": "max attempts reached",
        "attempts": max_attempts,
    }
