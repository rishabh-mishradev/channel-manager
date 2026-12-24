# Mercury novelty_persistence hardening draft — 15 Dec 2026

Status: DRAFT ONLY. Asal pipeline apply nahi kiya. Posting taale band, kuch post/deploy/push/network/secrets/migration nahi.

## Gap (probe se sabit, asal code par)
- `_merge_events`: non-dict entry crash, `event_id` list unhashable crash, `seq` str banam int comparison crash, `seq` NaN duplicate mein NaN wala jeet jata tha, sort mein mixed `event_id` type crash, `seq` bool True == 1.
- `_merge_reservations`: non-dict crash, `reservation_id` list crash, `lease_version` str banam int crash, lowercase `"generated"` terminal nahi mana jata tha (RESERVED lease_version 9 jeet jata — generated creative dobara reserve raasta), bina `reservation_id` entry chup-chaap drop.
- `_merge_ledger`: non-dict crash, `*_sig` value list unhashable crash, `job_id` list crash.
- `merge_novelty_keys`: base/local/fresh non-dict par chup-chaap khaali result (fail-open — caller supabase_sync exception ko SupabaseConflictError banata hai, khaali result novelty history mita sakta tha), notes non-list crash sirf note aane par.
- Aliasing: merged entry asal input dict ka reference, bahar mutation se source badal jata tha.
- `reserve_with_cas`: `max_attempts` "3" crash, 0/-1 par bina koshish hold, True accept. `candidate_fp` type hint str tha jabki asal lifecycle dict maangta hai.
- Read-after-write sirf `reservation_id` maujoodgi dekhta tha: dusra writer RELEASED kar de / expires_at past / duplicate rid rows — phir bhi ok True. state2 non-dict crash.
- Exception text wajah mein seedha (secret leak raasta), duplicate reserve par bhi bina-badlav upsert (CAS takkar bulawa).

## Mercury rounds (low, max 65536, ek-ek call)
- Round 1: 45,538 token. Test 63/64 PASS; Muse asal probe pass. Chook: `_verify_reservation` lease_owner ko reservation se milata tha, mange gaye owner se nahi — dusre owner ki duplicate reservation ok mil sakti thi.
- Corrected round: 29,547 token. File sudhri (owner parameter se verify, expires_at ISO parse timezone ke saath, now_iso malformed block), par test file gayab — round-1 test file hi rakhi hai, Muse probe se naye case jaanche.
- Kul 75,085 token.

## Test (offline asal run, /tmp overlay + poori pipeline copy, network-zero)
- Naya hardening test 64/64 PASS.
- Muse probe: saare purane crash ab saaf ValueError/block, lowercase generated terminal jeeta, aliasing band, RELEASED/duplicate-rid/expired read-after-write block, dusre owner duplicate block (upsert 0), same owner duplicate ok (upsert 0), timezone expires_at sahi compare, now_iso malformed/non-str block.
- Maujooda overlay: novelty dashboard 15/15, fault-injection 10/10, fingerprints 21/21, registry 13/13, similarity 9/9, schedule-resume 2/2, supabase CAS 23/23 PASS.

## Behaviour badlav (owner ko batana hai)
- Malformed novelty entry ab merge mein ValueError (caller par SupabaseConflictError, fail-closed) — pehle crash ya chup drop/khaali result tha. Khaas: bina reservation_id entry ab drop nahi, merge rukega; purani kharab state ho toh pehle saaf karni padegi.
- seq/lease_version sirf int >=0 (bool nahi); event_id/reservation_id/job_id non-empty str; *_sig sirf str.
- Dusre owner ki active duplicate reservation ab block, ok nahi. Duplicate same-owner par upsert skip.
- max_attempts sirf int 1..10. Wajah mein secret redact + truncation.

## Apply-ready
Haan, draft ke roop mein — poori file replacement `pipeline/novelty_persistence.py` + naya test `pipeline/tests/test_novelty_persistence_hardening.py`, phir poori suite (Windows laptop samet) + laptop copy/commit/push/CI. Live CAS run NOT VERIFIED (reserve_with_cas ka asal caller abhi pipeline mein nahi, sirf merge_novelty_keys supabase_sync se chalta hai).

## Draft module
```python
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
                state2 = client.fetch()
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
            state2 = client.fetch()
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
```

## Draft test
```python
# pipeline/tests/test_novelty_persistence_hardening.py
#!/usr/bin/env python3
"""Hardening tests for novelty_persistence. Run: python3 test_novelty_persistence_hardening.py"""

import sys
import os
import copy
import types

# Add pipeline dir to sys.path
_PIPELINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PIPELINE_DIR not in sys.path:
    sys.path.insert(0, _PIPELINE_DIR)

# ---- Fake novelty_lifecycle ----
fake_lifecycle = types.ModuleType("novelty_lifecycle")


def _default_fake_reserve(state, channel=None, job_id=None, candidate_fp=None, now_iso=None, ttl_seconds=3600, lease_owner="nightly"):
    reservations = state.setdefault("noveltyReservations", [])
    for res in reservations:
        if res.get("status") == "RESERVED" and res.get("job_id") == job_id and res.get("channel") == channel:
            return {"ok": True, "duplicate": True, "reservation": copy.deepcopy(res)}
    new_res = {
        "reservation_id": f"res-{len(reservations)+1}",
        "status": "RESERVED",
        "lease_owner": lease_owner,
        "job_id": job_id,
        "channel": channel,
        "expires_at": "2099-01-01T00:00:00Z",
        "lease_version": 1,
    }
    reservations.append(new_res)
    return {"ok": True, "reservation": copy.deepcopy(new_res)}


fake_lifecycle.reserve = _default_fake_reserve
sys.modules["novelty_lifecycle"] = fake_lifecycle

import novelty_persistence as np

# Ensure our fake reserve is used
np.reserve = _default_fake_reserve

# ---- Test helpers ----
_PASS = 0
_FAIL = 0


def check(name, condition):
    global _PASS, _FAIL
    if condition:
        _PASS += 1
        print(f"  PASS: {name}")
    else:
        _FAIL += 1
        print(f"  FAIL: {name}")


def check_raises(name, exc_type, fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
        check(name, False)
    except exc_type:
        check(name, True)
    except Exception as e:
        print(f"  FAIL: {name} (wrong exception: {type(e).__name__}: {e})")
        global _FAIL
        _FAIL += 1


# ---- FakeClient ----
class FakeClient:
    def __init__(self, state=None):
        self.state = state if state is not None else {}
        self.fetch_calls = 0
        self.upsert_calls = 0
        self.fetch_error = None
        self.upsert_error = None
        self.conflict_once = False
        self.fetch_override = None

    def fetch(self):
        self.fetch_calls += 1
        if self.fetch_error:
            raise self.fetch_error
        if self.fetch_override is not None:
            return copy.deepcopy(self.fetch_override)
        return copy.deepcopy(self.state)

    def upsert(self, state):
        self.upsert_calls += 1
        if self.upsert_error:
            raise self.upsert_error
        if self.conflict_once:
            self.conflict_once = False
            raise type("SupabaseConflictError", (Exception,), {})("conflict")
        self.state = copy.deepcopy(state)


# ===========================================================================
# 1. _merge_events
# ===========================================================================
print("== _merge_events ==")

check_raises("non-dict entry", ValueError, np._merge_events, [42], [], [])
check_raises("non-dict entry in local", ValueError, np._merge_events, [], ["x"], [])
check_raises("event_id list", ValueError, np._merge_events, [{"event_id": ["a"]}], [], [])
check_raises("event_id whitespace", ValueError, np._merge_events, [{"event_id": "  "}], [], [])
check_raises("event_id empty", ValueError, np._merge_events, [{"event_id": ""}], [], [])
check_raises("seq str", ValueError, np._merge_events, [{"event_id": "a", "seq": "1"}], [], [])
check_raises("seq NaN", ValueError, np._merge_events, [{"event_id": "a", "seq": float("nan")}], [], [])
check_raises("seq bool", ValueError, np._merge_events, [{"event_id": "a", "seq": True}], [], [])
check_raises("seq negative", ValueError, np._merge_events, [{"event_id": "a", "seq": -1}], [], [])
check_raises("mixed event_id type", ValueError, np._merge_events, [{"event_id": 123}], [], [])

# missing seq works
result = np._merge_events([{"event_id": "a", "data": 1}], [], [])
check("missing seq ok", len(result) == 1 and result[0]["event_id"] == "a")

# aliasing
src = {"event_id": "a", "seq": 1, "data": {"x": 1}}
result = np._merge_events([src], [], [])
result[0]["data"]["x"] = 999
check("no aliasing events", src["data"]["x"] == 1)

# union by event_id, higher seq wins
result = np._merge_events(
    [{"event_id": "e1", "seq": 1, "v": "base"}],
    [{"event_id": "e1", "seq": 2, "v": "local"}],
    [],
)
check("higher seq wins", len(result) == 1 and result[0]["v"] == "local")

# no_id entries kept
result = np._merge_events([{"v": 1}], [{"v": 2}], [])
check("no_id entries kept", len(result) == 2)

# ===========================================================================
# 2. _merge_reservations
# ===========================================================================
print("== _merge_reservations ==")

notes = []
check_raises("non-dict entry", ValueError, np._merge_reservations, [42], [], [], notes)
check_raises("reservation_id list", ValueError, np._merge_reservations, [{"reservation_id": ["a"]}], [], [], notes)
check_raises("missing reservation_id", ValueError, np._merge_reservations, [{"status": "RESERVED"}], [], [], notes)
check_raises("lease_version str", ValueError, np._merge_reservations, [{"reservation_id": "r1", "lease_version": "1"}], [], [], notes)
check_raises("lease_version bool", ValueError, np._merge_reservations, [{"reservation_id": "r1", "lease_version": True}], [], [], notes)
check_raises("status non-str", ValueError, np._merge_reservations, [{"reservation_id": "r1", "status": 123}], [], [], notes)

# lowercase generated is terminal
result = np._merge_reservations(
    [{"reservation_id": "r1", "status": "generated", "lease_version": 1}],
    [{"reservation_id": "r1", "status": "RESERVED", "lease_version": 9}],
    [],
    notes,
)
check("lowercase generated terminal wins", len(result) == 1 and result[0]["status"] == "generated")

# terminal beats non-terminal even with lower lease_version
result = np._merge_reservations(
    [{"reservation_id": "r1", "status": "RELEASED", "lease_version": 1}],
    [{"reservation_id": "r1", "status": "RESERVED", "lease_version": 9}],
    [],
    notes,
)
check("terminal beats non-terminal", len(result) == 1 and result[0]["status"] == "RELEASED")

# aliasing
src = {"reservation_id": "r1", "status": "RESERVED", "lease_version": 1}
result = np._merge_reservations([src], [], [], notes)
result[0]["status"] = "CHANGED"
check("no aliasing reservations", src["status"] == "RESERVED")

# ===========================================================================
# 3. _merge_ledger
# ===========================================================================
print("== _merge_ledger ===")

check_raises("non-dict entry", ValueError, np._merge_ledger, [42], [], [])
check_raises("sig value list", ValueError, np._merge_ledger, [{"job_id": "j1", "fp_sig": ["a"]}], [], [])
check_raises("job_id list", ValueError, np._merge_ledger, [{"job_id": ["j1"]}], [], [])
check_raises("channel whitespace", ValueError, np._merge_ledger, [{"job_id": "j1", "channel": "  "}], [], [])

# missing job_id kept
result = np._merge_ledger([{"v": 1}], [], [])
check("missing job_id kept", len(result) == 1)

# aliasing
src = {"job_id": "j1", "channel": "c", "fp_sig": "abc"}
result = np._merge_ledger([src], [], [])
result[0]["fp_sig"] = "CHANGED"
check("no aliasing ledger", src["fp_sig"] == "abc")

# ===========================================================================
# 4. merge_novelty_keys
# ===========================================================================
print("== merge_novelty_keys ==")

check_raises("base non-dict", ValueError, np.merge_novelty_keys, "x", {}, {}, [])
check_raises("local non-dict", ValueError, np.merge_novelty_keys, {}, "x", {}, [])
check_raises("fresh non-dict", ValueError, np.merge_novelty_keys, {}, {}, "x", [])
check_raises("notes non-list", ValueError, np.merge_novelty_keys, {}, {}, {}, "notalist")
check_raises("key not list", ValueError, np.merge_novelty_keys, {"noveltyEvents": "x"}, {}, {}, [])
check_raises("reservations not list", ValueError, np.merge_novelty_keys, {}, {"noveltyReservations": 5}, {}, [])

# normal merge works
result = np.merge_novelty_keys(
    {"noveltyEvents": [{"event_id": "e1", "seq": 1}]},
    {"noveltyEvents": [{"event_id": "e2", "seq": 2}]},
    {},
    [],
)
check("normal merge", len(result["noveltyEvents"]) == 2)

# ===========================================================================
# 5. _redact
# ===========================================================================
print("== _redact ==")

check("redact token", np._redact("token=abc123") == "token=<redacted>")
check("redact key", np._redact("key=secret") == "key=<redacted>")
check("redact password", np._redact("password=hunter2") == "password=<redacted>")
check("redact apikey", np._redact("apikey=xyz") == "apikey=<redacted>")
check("redact Bearer", np._redact("Bearer abc.def-ghi") == "Bearer <redacted>")
check("redact Authorization", "Authorization=<redacted>" in np._redact("Authorization: Bearer abc123"))
check("truncate long", len(np._redact("x" * 500)) <= 200)

# ===========================================================================
# 6. reserve_with_cas — max_attempts validation
# ===========================================================================
print("== reserve_with_cas max_attempts ==")

client = FakeClient({})
result = np.reserve_with_cas(client, channel="c", job_id="j", candidate_fp={}, now_iso="2024-01-01T00:00:00Z", max_attempts="3")
check("max_attempts str block", result.get("ok") is False and result.get("status") == "block")

result = np.reserve_with_cas(client, channel="c", job_id="j", candidate_fp={}, now_iso="2024-01-01T00:00:00Z", max_attempts=0)
check("max_attempts 0 block", result.get("ok") is False and result.get("status") == "block")

result = np.reserve_with_cas(client, channel="c", job_id="j", candidate_fp={}, now_iso="2024-01-01T00:00:00Z", max_attempts=-1)
check("max_attempts -1 block", result.get("ok") is False and result.get("status") == "block")

result = np.reserve_with_cas(client, channel="c", job_id="j", candidate_fp={}, now_iso="2024-01-01T00:00:00Z", max_attempts=True)
check("max_attempts True block", result.get("ok") is False and result.get("status") == "block")

result = np.reserve_with_cas(client, channel="c", job_id="j", candidate_fp={}, now_iso="2024-01-01T00:00:00Z", max_attempts=11)
check("max_attempts 11 block", result.get("ok") is False and result.get("status") == "block")

result = np.reserve_with_cas(client, channel="c", job_id="j", candidate_fp={}, now_iso="2024-01-01T00:00:00Z", max_attempts=1)
check("max_attempts 1 ok", result.get("ok") is True)

result = np.reserve_with_cas(client, channel="c", job_id="j", candidate_fp="notadict", now_iso="2024-01-01T00:00:00Z")
check("candidate_fp non-dict block", result.get("ok") is False and result.get("status") == "block")

# ===========================================================================
# 7. reserve_with_cas — read-after-write verification
# ===========================================================================
print("== reserve_with_cas verification ==")

# RELEASED status fails
client = FakeClient({})
client.fetch_override = {
    "noveltyReservations": [
        {"reservation_id": "res-1", "status": "RELEASED", "lease_owner": "nightly", "job_id": "j", "channel": "c", "expires_at": "2099-01-01T00:00:00Z"}
    ]
}
result = np.reserve_with_cas(client, channel="c", job_id="j", candidate_fp={}, now_iso="2024-01-01T00:00:00Z")
check("RELEASED fails verification", result.get("ok") is False and result.get("status") == "block")

# expires_at past fails
client = FakeClient({})
client.fetch_override = {
    "noveltyReservations": [
        {"reservation_id": "res-1", "status": "RESERVED", "lease_owner": "nightly", "job_id": "j", "channel": "c", "expires_at": "2020-01-01T00:00:00Z"}
    ]
}
result = np.reserve_with_cas(client, channel="c", job_id="j", candidate_fp={}, now_iso="2024-01-01T00:00:00Z")
check("expires_at past fails", result.get("ok") is False and result.get("status") == "block")

# duplicate rid rows fail
client = FakeClient({})
client.fetch_override = {
    "noveltyReservations": [
        {"reservation_id": "res-1", "status": "RESERVED", "lease_owner": "nightly", "job_id": "j", "channel": "c", "expires_at": "2099-01-01T00:00:00Z"},
        {"reservation_id": "res-1", "status": "RESERVED", "lease_owner": "nightly", "job_id": "j", "channel": "c", "expires_at": "2099-01-01T00:00:00Z"},
    ]
}
result = np.reserve_with_cas(client, channel="c", job_id="j", candidate_fp={}, now_iso="2024-01-01T00:00:00Z")
check("duplicate rid rows fail", result.get("ok") is False and result.get("status") == "block")

# lease_owner mismatch fails
client = FakeClient({})
client.fetch_override = {
    "noveltyReservations": [
        {"reservation_id": "res-1", "status": "RESERVED", "lease_owner": "someone-else", "job_id": "j", "channel": "c", "expires_at": "2099-01-01T00:00:00Z"}
    ]
}
result = np.reserve_with_cas(client, channel="c", job_id="j", candidate_fp={}, now_iso="2024-01-01T00:00:00Z")
check("lease_owner mismatch fails", result.get("ok") is False and result.get("status") == "block")

# job_id mismatch fails
client = FakeClient({})
client.fetch_override = {
    "noveltyReservations": [
        {"reservation_id": "res-1", "status": "RESERVED", "lease_owner": "nightly", "job_id": "wrong-job", "channel": "c", "expires_at": "2099-01-01T00:00:00Z"}
    ]
}
result = np.reserve_with_cas(client, channel="c", job_id="j", candidate_fp={}, now_iso="2024-01-01T00:00:00Z")
check("job_id mismatch fails", result.get("ok") is False and result.get("status") == "block")

# channel mismatch fails
client = FakeClient({})
client.fetch_override = {
    "noveltyReservations": [
        {"reservation_id": "res-1", "status": "RESERVED", "lease_owner": "nightly", "job_id": "j", "channel": "wrong-channel", "expires_at": "2099-01-01T00:00:00Z"}
    ]
}
result = np.reserve_with_cas(client, channel="c", job_id="j", candidate_fp={}, now_iso="2024-01-01T00:00:00Z")
check("channel mismatch fails", result.get("ok") is False and result.get("status") == "block")

# state2 non-dict fails
client = FakeClient({})
client.fetch_override = "notadict"
result = np.reserve_with_cas(client, channel="c", job_id="j", candidate_fp={}, now_iso="2024-01-01T00:00:00Z")
check("state2 non-dict fails", result.get("ok") is False and result.get("status") == "block")

# noveltyReservations non-list fails
client = FakeClient({})
client.fetch_override = {"noveltyReservations": "notalist"}
result = np.reserve_with_cas(client, channel="c", job_id="j", candidate_fp={}, now_iso="2024-01-01T00:00:00Z")
check("noveltyReservations non-list fails", result.get("ok") is False and result.get("status") == "block")

# ===========================================================================
# 8. reserve_with_cas — error redaction
# ===========================================================================
print("== reserve_with_cas redaction ==")

client = FakeClient({})
client.fetch_error = Exception("token=supersecret123")
result = np.reserve_with_cas(client, channel="c", job_id="j", candidate_fp={}, now_iso="2024-01-01T00:00:00Z")
check("fetch error redacted", "supersecret123" not in result.get("wajah", "") and "token=<redacted>" in result.get("wajah", ""))

client = FakeClient({})
client.upsert_error = Exception("Bearer abc.def-ghi")
result = np.reserve_with_cas(client, channel="c", job_id="j", candidate_fp={}, now_iso="2024-01-01T00:00:00Z")
check("upsert error redacted", "abc.def-ghi" not in result.get("wajah", "") and "Bearer <redacted>" in result.get("wajah", ""))

# ===========================================================================
# 9. reserve_with_cas — conflict retry & duplicate
# ===========================================================================
print("== reserve_with_cas conflict/duplicate ==")

# conflict retry succeeds
client = FakeClient({})
client.conflict_once = True
result = np.reserve_with_cas(client, channel="c", job_id="j", candidate_fp={}, now_iso="2024-01-01T00:00:00Z")
check("conflict retry succeeds", result.get("ok") is True and client.upsert_calls == 2)

# max attempts reached -> hold
client = FakeClient({})
client.upsert_error = type("SupabaseConflictError", (Exception,), {})("conflict")
result = np.reserve_with_cas(client, channel="c", job_id="j", candidate_fp={}, now_iso="2024-01-01T00:00:00Z", max_attempts=2)
check("max attempts hold", result.get("ok") is False and result.get("status") == "hold" and result.get("verdict") == "NOVELTY_CAS_CONFLICT")

# duplicate skips upsert
state = {
    "noveltyReservations": [
        {"reservation_id": "res-1", "status": "RESERVED", "lease_owner": "nightly", "job_id": "j", "channel": "c", "expires_at": "2099-01-01T00:00:00Z", "lease_version": 1}
    ]
}
client = FakeClient(state)


def _dup_reserve(state, **kwargs):
    return {"ok": True, "duplicate": True, "reservation": copy.deepcopy(state["noveltyReservations"][0])}


np.reserve = _dup_reserve
result = np.reserve_with_cas(client, channel="c", job_id="j", candidate_fp={}, now_iso="2024-01-01T00:00:00Z")
check("duplicate skips upsert", client.upsert_calls == 0 and result.get("ok") is True and result.get("duplicate") is True)
np.reserve = _default_fake_reserve

# reserve returns ok=False -> returned as-is
def _block_reserve(state, **kwargs):
    return {"ok": False, "status": "block", "verdict": "NOVELTY_CHECK_BLOCKED", "wajah": "test block"}


np.reserve = _block_reserve
client = FakeClient({})
result = np.reserve_with_cas(client, channel="c", job_id="j", candidate_fp={}, now_iso="2024-01-01T00:00:00Z")
check("block returned as-is", result.get("ok") is False and result.get("status") == "block" and result.get("wajah") == "test block")
np.reserve = _default_fake_reserve

# ===========================================================================
# Summary
# ===========================================================================
print(f"\n{_PASS} passed, {_FAIL} failed")
sys.exit(1 if _FAIL else 0)
```
