# Mercury Phase 3 Bulk 2 — 15 Dec 2026 (DRAFT, NOT APPLIED)
Source: docs/CHATGPT-PHASE3-BULK-15DEC.md sections 8/9/11 + bulk1 gaps. Scope: lifecycle/reservations, Supabase persistence/CAS design+draft, legacy backfill dry-run, canon-text storage, state normalization. No pipeline apply, no live Supabase/migration/network/post/deploy/push/secrets. Posting locks band; nothing before 17 Dec 2026 IST + Rishabh final OK.

## Muse verification (separate from Mercury output)
- Mercury rounds: bulk ek saath length par kata (0 chars); phir 3 hisse A lifecycle / B persistence / C migration. Corrected round full-file bhi length kata; chhota patch round aaya.
- Mercury chook jo probe mein pakdi aur Muse splice se sudhaari (isolated /tmp/p3b2 mein, asal pipeline nahi):
  1. Lifecycle: khaali state {} block ho raha tha (missing keys) -> setdefault []; channel validation gayab -> snap/editing/ramtech check; commit retry idempotent nahi tha -> GENERATED+same sha duplicate ok.
  2. Persistence: relative import flat pipeline par toot-ta -> try/except fallback.
  3. Migration: VAL_CHANNELS typo NameError; non-dict entry par crash; event key "type" lifecycle ke "event_type" se alag -> event_type.
  4. Mercury design jawab contradictory tha (canon text store + original never stored ek saath) — reject. Normalization snippet mein migrate()/_rebase_state signature invent kiya — reject, sahi snippet neeche Muse ka hai.
- Offline probes (Muse ke, Mercury tests aaye hi nahi): lifecycle 22/22 PASS, persistence 10/10 PASS, migration 13/13 PASS. Fake CAS client: retry success, persistent conflict HOLD, read-after-write mismatch BLOCK, rebase union merge mein novelty append nahi khoya.
- Asal code se verify: supabase_sync CAS pehle se laga hai (PATCH updated_at token, 3 retry, SupabaseConflictError); asal gap ye hai ki noveltyLedger entries mein id nahi, isliye CAS takkar par _rebase_state fresh jeet-ta aur local novelty append kho jata — merge_novelty_keys isiliye hai. app.js migrate() whitelist hai: noveltyEvents/noveltyReservations add kiye bina load par ud jayenge. schema.sql mein novelty table nahi hai.
- Naming: state keys camelCase noveltyEvents/noveltyReservations (bulk1 ka novelty_events snake_case rename).

## Canon-text storage faisla (Muse, Mercury design reject karke)
Raw canon script/hook text store NAHI hoga. Candidate/record ke saath sirf: token-shingle hash set (k=3, cap 256 hash, har hash 8 hex truncated sha256) + MinHash signature (64 x uint32, bulk1 novelty_fingerprints.minhash_signature). Isse Jaccard near-duplicate asal gate mein chalega (bulk1 NO_TEXT kami band), RamTech ka masked-only niyam nahi tootega, size bounded rahega (~2-3 KB/entry worst). Exact fingerprint full SHA256 alag rahega. Shingle hash se asal shabd wapas nahi bante. Ye bulk1 registry facade mein candidate() ke _fp ke saath jodna apply-batch ka kaam hai, is draft mein code nahi hai — NOT DONE saaf likha hai.

## Sahi normalization patch (Muse, asal app.js/supabase_sync ke hisaab se)
app.js seed(): noveltyLedger:[] ke saath noveltyEvents:[], noveltyReservations:[] jodo.
app.js migrate() return object mein: noveltyLedger:_objs(d.noveltyLedger), noveltyEvents:_objs(d.noveltyEvents), noveltyReservations:_objs(d.noveltyReservations),
deploy/app.js mein bilkul wahi (dono file abhi identical hain).
supabase_sync._rebase_state(base,local,fresh,notes) module function hai; generic loop se pehle:
    from novelty_persistence import merge_novelty_keys  # flat import pattern asal file jaisa rakho
    merged_novelty = merge_novelty_keys(base, local, fresh, notes)
    result.update(merged_novelty)  # aur loop mein ye 3 key skip karo
merge_novelty_keys malformed par ValueError deta hai — caller ko use SupabaseConflictError/HOLD mein badalna hoga, chup-chaap fresh nahi jeetna chahiye. Ye wiring apply-batch mein test ke saath hogi.

## Apply-ready hai ya nahi — NAHI, abhi nahi
- Teeno module draft hain, asal pipeline mein jude nahi; generation_jobs/nightly caller integration nahi hai (reserve generation se pehle, commit baad mein — bulk 3).
- Canon shingle/minhash storage candidate/record mein wired nahi (upar faisla hai, code nahi).
- SQL draft hai, live migration Rishabh ka SQL-editor kadam hai; RPC sketch hai, asal function nahi.
- app.js/supabase_sync normalization patch laga nahi.
- Bulk1 facade (fingerprints/similarity/registry) bhi abhi draft hai; bulk2 usi par khada hai.
Agla hissa (bulk 3): generation/RamTech integration ek canonical gate, shingle storage wiring, dashboard/reporting, fault injection, acceptance/rollback.

---

## pipeline/novelty_lifecycle.py (draft, probe-pass)

```python
# pipeline/novelty_lifecycle.py
"""
DRAFT implementation of novelty lifecycle management.
"""
from datetime import datetime, timedelta, timezone
import re
import uuid
from typing import Any, Dict, List, Optional, Set, Tuple

STATES: Tuple[str, ...] = (
    "CANDIDATE", "CHECKING", "BLOCKED", "HOLD", "RESERVED",
    "GENERATING", "GENERATED", "FAILED", "EXPIRED", "RELEASED",
    "APPROVAL_PENDING", "APPROVED", "REJECTED", "PUBLISHED",
    "RECHECK_REQUIRED",
)

TRANSITIONS: Dict[str, Set[str]] = {
    "CANDIDATE": {"CHECKING", "HOLD"},
    "CHECKING": {"RESERVED", "BLOCKED", "HOLD", "RECHECK_REQUIRED"},
    "BLOCKED": set(),
    "HOLD": {"CHECKING", "CANDIDATE", "RELEASED"},
    "RESERVED": {"GENERATING", "RELEASED", "EXPIRED", "HOLD", "BLOCKED"},
    "GENERATING": {"GENERATED", "FAILED", "RELEASED", "EXPIRED", "HOLD"},
    "GENERATED": {"APPROVAL_PENDING", "RELEASED", "FAILED", "HOLD"},
    "FAILED": set(),
    "EXPIRED": set(),
    "RELEASED": set(),
    "APPROVAL_PENDING": {"APPROVED", "REJECTED", "RECHECK_REQUIRED", "HOLD"},
    "APPROVED": {"PUBLISHED", "RELEASED", "HOLD"},
    "REJECTED": {"CANDIDATE", "PUBLISHED"},
    "PUBLISHED": set(),
    "RECHECK_REQUIRED": {"CHECKING", "CANDIDATE", "HOLD"},
}

def validate_transition(old: str, new: str) -> bool:
    return old in TRANSITIONS and new in TRANSITIONS[old]

def _parse_iso(s: str) -> datetime:
    s = s.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)

def _format_iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()

def _blocked(verdict: str, message: str) -> Dict[str, Any]:
    return {"ok": False, "status": "blocked", "verdict": verdict, "message": message}

def _validate_state_for_mutation(state: Dict[str, Any]) -> bool:
    if not isinstance(state, dict):
        return False
    for key in ("noveltyReservations", "noveltyEvents"):
        if key not in state:
            state[key] = []  # Muse splice: missing key = empty, malformed blocks
        if not isinstance(state[key], list):
            return False
        for item in state[key]:
            if not isinstance(item, dict):
                return False
    return True

def _find_reservation(state: Dict[str, Any], reservation_id: str) -> Optional[Dict[str, Any]]:
    for r in state.get("noveltyReservations", []):
        if r.get("reservation_id") == reservation_id:
            return r
    return None

def _is_active(r: Dict[str, Any], now_iso: str) -> bool:
    if r.get("status") not in ("RESERVED", "GENERATING"):
        return False
    try:
        return _parse_iso(r["expires_at"]) > _parse_iso(now_iso)
    except Exception:
        return False

def _available_values(fp: Dict[str, Any]) -> Set[str]:
    vals = set()
    for item in fp.values():
        if isinstance(item, dict) and item.get("value") != "NOT_AVAILABLE":
            vals.add(item["value"])
    return vals

def _append_event(
    state: Dict[str, Any],
    event_type: str,
    channel: str,
    job_id: str,
    reservation_id: Optional[str] = None,
    creative_id: Optional[str] = None,
    reason: Optional[str] = None,
    now_iso: str = "",
    idempotency_key: Optional[str] = None,
) -> Dict[str, Any]:
    events = state["noveltyEvents"]
    for ev in events:
        if ev.get("idempotency_key") == idempotency_key:
            return ev

    seq = max((int(ev.get("seq", 0)) for ev in events), default=0) + 1
    prior_event_id = events[-1]["event_id"] if events else None
    new_event = {
        "seq": seq,
        "event_id": uuid.uuid4().hex,
        "event_type": event_type,
        "channel": channel,
        "job_id": job_id,
        "reservation_id": reservation_id,
        "creative_id": creative_id,
        "reason": reason,
        "timestamp": now_iso,
        "idempotency_key": idempotency_key,
        "prior_event_id": prior_event_id,
    }
    events.append(new_event)
    return new_event

def reserve(
    state: Dict[str, Any],
    channel: str,
    job_id: str,
    candidate_fp: Dict[str, Any],
    now_iso: str,
    ttl_seconds: int = 3600,
    lease_owner: str = "nightly",
) -> Dict[str, Any]:
    # Basic validation
    if channel not in ("snap", "editing", "ramtech") or not isinstance(job_id, str) or not job_id:  # Muse splice
        return _blocked("NOVELTY_CHECK_BLOCKED", "channel/job_id must be non-empty strings")
    if not isinstance(candidate_fp, dict) or not _available_values(candidate_fp):
        return _blocked("NOVELTY_CHECK_BLOCKED", "candidate_fp must be dict with >=1 available fingerprint value")
    if not _validate_state_for_mutation(state):
        return _blocked("NOVELTY_CHECK_BLOCKED", "malformed state: noveltyReservations/noveltyEvents must be lists of dicts")

    reservations = state["noveltyReservations"]

    # Idempotent active reservation same job+channel
    for r in reservations:
        if r.get("job_id") == job_id and r.get("channel") == channel and _is_active(r, now_iso):
            return {"ok": True, "duplicate": True, "reservation": r}

    # Conflict: same channel, different job, shared available fingerprint value
    cand_vals = _available_values(candidate_fp)
    for r in reservations:
        if (r.get("channel") == channel and r.get("job_id") != job_id and _is_active(r, now_iso)):
            other_vals = _available_values(r.get("candidate_fingerprint", {}))
            if cand_vals & other_vals:
                return _blocked("NOVELTY_RESERVED_CONFLICT", "active reservation conflict on shared fingerprint value")

    # Create reservation
    reservation_id = uuid.uuid4().hex
    creative_id = uuid.uuid4().hex
    new_r = {
        "reservation_id": reservation_id,
        "creative_id": creative_id,
        "job_id": job_id,
        "channel": channel,
        "candidate_fingerprint": candidate_fp,
        "status": "RESERVED",
        "created_at": now_iso,
        "expires_at": _format_iso(_parse_iso(now_iso) + timedelta(seconds=ttl_seconds)),
        "lease_owner": lease_owner,
        "lease_version": 1,
        "policy_version": "novelty-v1",
    }
    reservations.append(new_r)
    _append_event(state, "NOVELTY_RESERVED", channel, job_id,
                  reservation_id=reservation_id, creative_id=creative_id,
                  now_iso=now_iso, idempotency_key=f"{reservation_id}:NOVELTY_RESERVED")
    return {"ok": True, "reservation": new_r}

def start_generation(
    state: Dict[str, Any],
    reservation_id: str,
    lease_version: int,
    now_iso: str,
) -> Dict[str, Any]:
    if not _validate_state_for_mutation(state):
        return _blocked("MALFORMED_STATE", "malformed state")
    r = _find_reservation(state, reservation_id)
    if r is None:
        return _blocked("RESERVATION_NOT_FOUND", "reservation not found")
    if r.get("status") != "RESERVED":
        return _blocked("INVALID_STATUS", f"status is {r.get('status')}, expected RESERVED")
    if r.get("lease_version") != int(lease_version):
        return _blocked("LEASE_VERSION_MISMATCH", "lease_version mismatch")
    try:
        if _parse_iso(r["expires_at"]) <= _parse_iso(now_iso):
            return _blocked("RESERVATION_EXPIRED", "reservation expired")
    except Exception:
        return _blocked("MALFORMED_RESERVATION", "invalid expires_at")
    r["status"] = "GENERATING"
    _append_event(state, "GENERATION_STARTED", r["channel"], r["job_id"],
                  reservation_id=reservation_id, creative_id=r.get("creative_id"),
                  now_iso=now_iso, idempotency_key=f"{reservation_id}:GENERATION_STARTED")
    return {"ok": True, "reservation": r}

def commit_generated(
    state: Dict[str, Any],
    reservation_id: str,
    lease_version: int,
    asset_sha: str,
    now_iso: str,
) -> Dict[str, Any]:
    if not _validate_state_for_mutation(state):
        return _blocked("MALFORMED_STATE", "malformed state")
    r = _find_reservation(state, reservation_id)
    if r is None:
        return _blocked("RESERVATION_NOT_FOUND", "reservation not found")
    if r.get("status") == "GENERATED" and r.get("asset_sha") == asset_sha:
        return {"ok": True, "duplicate": True, "reservation": r}  # Muse splice: idempotent retry
    if r.get("status") not in ("GENERATING", "RESERVED"):
        return _blocked("INVALID_STATUS", f"status is {r.get('status')}, expected GENERATING or RESERVED")
    if r.get("lease_version") != int(lease_version):
        return _blocked("LEASE_VERSION_MISMATCH", "lease_version mismatch")
    if not re.fullmatch(r"sha256-[0-9a-f]{64}", asset_sha):
        return _blocked("INVALID_ASSET_SHA", "asset_sha must match ^sha256-[0-9a-f]{64}$")
    r["status"] = "GENERATED"
    r["asset_sha"] = asset_sha
    _append_event(state, "GENERATION_SUCCEEDED", r["channel"], r["job_id"],
                  reservation_id=reservation_id, creative_id=r.get("creative_id"),
                  now_iso=now_iso, idempotency_key=f"{reservation_id}:GENERATION_SUCCEEDED")
    return {"ok": True, "reservation": r}

def release(state: Dict[str, Any], reservation_id: str, reason: Optional[str], now_iso: str) -> Dict[str, Any]:
    if not _validate_state_for_mutation(state):
        return _blocked("MALFORMED_STATE", "malformed state")
    r = _find_reservation(state, reservation_id)
    if r is None:
        return _blocked("RESERVATION_NOT_FOUND", "reservation not found")
    if r.get("status") == "RELEASED":
        return {"ok": True, "duplicate": True, "reservation": r}
    if r.get("status") not in ("RESERVED", "GENERATING"):
        return _blocked("INVALID_STATUS", f"cannot release from status {r.get('status')}")
    r["status"] = "RELEASED"
    _append_event(state, "RESERVATION_RELEASED", r["channel"], r["job_id"],
                  reservation_id=reservation_id, creative_id=r.get("creative_id"),
                  reason=reason, now_iso=now_iso,
                  idempotency_key=f"{reservation_id}:RESERVATION_RELEASED")
    return {"ok": True, "reservation": r}

def expire(state: Dict[str, Any], now_iso: str) -> Dict[str, Any]:
    if not _validate_state_for_mutation(state):
        return _blocked("MALFORMED_STATE", "malformed state")
    count = 0
    for r in state["noveltyReservations"]:
        if r.get("status") in ("RESERVED", "GENERATING"):
            try:
                if _parse_iso(r["expires_at"]) <= _parse_iso(now_iso):
                    r["status"] = "EXPIRED"
                    _append_event(state, "EXPIRED", r["channel"], r["job_id"],
                                  reservation_id=r["reservation_id"], creative_id=r.get("creative_id"),
                                  now_iso=now_iso, idempotency_key=f"{r['reservation_id']}:EXPIRED")
                    count += 1
            except Exception:
                return _blocked("MALFORMED_RESERVATION", "invalid expires_at")
    return {"ok": True, "count": count}

```

---

## pipeline/novelty_persistence.py (draft, probe-pass, SQL draft andar)

```python
# pipeline/novelty_persistence.py
"""Persistence utilities for novelty tracking with Supabase-style CAS."""

import copy
from typing import Any, Dict, List

try:
    from .novelty_lifecycle import reserve
except ImportError:
    from novelty_lifecycle import reserve  # Muse splice: flat pipeline import


# ---------------------------------------------------------------------------
# Merge helpers
# ---------------------------------------------------------------------------

TERMINAL_STATUSES = {"RELEASED", "EXPIRED", "GENERATED", "FAILED"}


def _get_required_list(state: dict, key: str) -> list:
    """Return the list for `key`; raise ValueError if present but not a list."""
    if key not in state:
        return []
    val = state[key]
    if not isinstance(val, list):
        raise ValueError(f"'{key}' must be a list, got {type(val).__name__}")
    return val


def _merge_events(base: list, local: list, fresh: list) -> list:
    """Union by event_id; entries without event_id kept, deduped exact."""
    # Collect by id, tracking (seq, source_rank, entry)
    by_id: Dict[Any, tuple] = {}
    no_id: List[dict] = []

    for rank, src in enumerate((base, local, fresh)):
        for ev in src:
            eid = ev.get("event_id")
            if eid is None:
                no_id.append(ev)
                continue
            seq = ev.get("seq", float("-inf"))
            prev = by_id.get(eid)
            if prev is None or (seq, rank) > (prev[0], prev[1]):
                by_id[eid] = (seq, rank, ev)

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
    a_term = a.get("status") in TERMINAL_STATUSES
    b_term = b.get("status") in TERMINAL_STATUSES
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
            rid = res.get("reservation_id")
            if rid is None:
                continue
            existing = by_id.get(rid)
            if existing is None:
                by_id[rid] = res
                continue

            # Prefer new over existing
            if _reservation_prefers(res, existing):
                by_id[rid] = res
                notes.append(
                    f"noveltyReservations {rid}: replaced {existing.get('status')} -> {res.get('status')}"
                )
            elif not _reservation_prefers(existing, res):
                # tie on status and lease_version
                if src_name == "fresh":
                    by_id[rid] = res
                    notes.append(f"noveltyReservations {rid}: tie resolved from fresh")

    return list(by_id.values())


def _merge_ledger(base: list, local: list, fresh: list) -> list:
    """Union by (channel, job_id, sorted *_sig items); missing job_id kept, deduped exact."""
    # Entries with job_id: use highest source rank (0=base,1=local,2=fresh)
    by_key: Dict[tuple, tuple] = {}
    no_job: List[dict] = []

    for rank, src in enumerate((base, local, fresh)):
        for entry in src:
            if "job_id" not in entry:
                no_job.append(entry)
                continue
            channel = entry.get("channel", "")
            job_id = entry["job_id"]
            sig_items = tuple(sorted((k, v) for k, v in entry.items() if k.endswith("_sig")))
            key = (channel, job_id, sig_items)
            prev = by_key.get(key)
            if prev is None or rank >= prev[0]:
                by_key[key] = (rank, entry)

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
    # Fail closed on malformed input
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

def reserve_with_cas(
    client,
    channel: str,
    job_id: str,
    candidate_fp: str,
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
    for attempt in range(1, max_attempts + 1):
        # 1. Fetch
        try:
            state = client.fetch()
        except Exception as exc:
            return {
                "ok": False,
                "status": "block",
                "verdict": "NOVELTY_CHECK_BLOCKED",
                "wajah": f"fetch failed: {exc}",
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
                "wajah": f"reserve computation failed: {exc}",
                "attempts": attempt,
            }

        # 3. If reserve declined, return as-is without upsert
        if not r.get("ok"):
            return r

        # 4. Upsert with conflict detection
        try:
            client.upsert(work)
        except Exception as exc:
            if type(exc).__name__ == "SupabaseConflictError":
                continue  # retry
            return {
                "ok": False,
                "status": "block",
                "verdict": "NOVELTY_CHECK_BLOCKED",
                "wajah": f"unexpected upsert error: {exc}",
                "attempts": attempt,
            }

        # 5. Read-after-write verification
        try:
            state2 = client.fetch()
        except Exception as exc:
            return {
                "ok": False,
                "status": "block",
                "verdict": "NOVELTY_CHECK_BLOCKED",
                "wajah": f"read-after-write fetch failed: {exc}",
                "attempts": attempt,
            }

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

        reservations = state2.get("noveltyReservations", [])
        if not any(
            isinstance(x, dict) and x.get("reservation_id") == rid for x in reservations
        ):
            return {
                "ok": False,
                "status": "block",
                "verdict": "NOVELTY_CHECK_BLOCKED",
                "wajah": "read-after-write mismatch",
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


# ---------------------------------------------------------------------------
# SQL DRAFT (comment block, additive, NOT to run)
# ---------------------------------------------------------------------------
"""
-- novel_events
create table public.novelty_events (
    seq bigint generated always as identity,
    event_id uuid primary key,
    creative_id uuid,
    channel text check (channel in ('channel_a', 'channel_b')),
    event_type text check (event_type in ('new', 'reserved', 'generated', 'released', 'failed', 'expired')),
    job_id text,
    reservation_id uuid,
    candidate_fingerprint jsonb,
    prior_event_id uuid,
    idempotency_key text unique,
    reason_code text,
    created_at timestamptz default now(),
    user_id uuid
);

-- novelty_reservations
create table public.novelty_reservations (
    reservation_id uuid primary key,
    creative_id uuid,
    channel text check (channel in ('channel_a', 'channel_b')),
    job_id text,
    fingerprint_hash text,
    status text check (status in ('RESERVED', 'GENERATING', 'RELEASED', 'EXPIRED', 'GENERATED', 'FAILED')),
    lease_owner text,
    lease_version int default 0,
    expires_at timestamptz,
    created_at timestamptz default now(),
    user_id uuid
);

-- partial unique index (enforces single active reservation per channel+fingerprint)
create unique index ux_novelty_res_ch_fp
    on public.novelty_reservations (channel, fingerprint_hash)
    where status in ('RESERVED', 'GENERATING');

-- RLS (ownership via user_id)
alter table public.novelty_events enable row level security;
alter table public.novelty_reservations enable row level security;

create policy owner_select_events on public.novelty_events
    for select to authenticated using (auth.uid() = user_id);
create policy owner_insert_events on public.novelty_events
    for insert to authenticated with check (auth.uid() = user_id);
create policy owner_select_res on public.novelty_reservations
    for select to authenticated using (auth.uid() = user_id);
create policy owner_insert_res on public.novelty_reservations
    for insert to authenticated with check (auth.uid() = user_id);

-- grants
grant select, insert on public.novelty_events to authenticated;
grant select, insert on public.novelty_reservations to authenticated;
grant all privileges on all tables in schema public to service_role;

-- revoke destructive ops from authenticated
revoke update, delete on public.novelty_events from authenticated;
revoke update, delete on public.novelty_reservations from authenticated;

-- RPC sketch
create function public.reserve_novelty(...)
returns jsonb
language plpgsql
as $$
begin
    -- 1. Attempt to insert into novelty_reservations
    --    (channel, fingerprint_hash, status='RESERVED')
    --    with on_conflict on (channel, fingerprint_hash) where status in (...)
    -- 2. If conflict, escalate lease_version under lease_owner guard.
    -- 3. Record event in novelty_events.
end;
$$;
"""

```

---

## pipeline/novelty_migration.py (draft, probe-pass)

```python
# pipeline/novelty_migration.py
"""
Owner-controlled novelty-ledger migration toolkit.

This module is **owner controlled only** – it is meant to be invoked by
project leads and never by regular service paths.  It deliberately refuses to
invent source text or evidence; every migrated event is stamped
`LEGACY_UNVERIFIED`.
"""

import copy
import uuid
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

NAMESPACE_MIGRATION = uuid.UUID("9c4b7a60-8d4e-11ee-a6a0-0aa5899e3f1a")

VALID_CHANNELS = frozenset({"snap", "editing", "ramtech"})

SIG_FIELDS = (
    "script_sig",
    "visual_sig",
    "audio_sig",
    "hook_sig",
    "topic_sig",
    "demo_sig",
    "cta_sig",
)

# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------


def _entry_sigs(entry: Dict[str, Any]) -> Tuple[Tuple[str, str], ...]:
    """Canonical ordered tuple of ``(field, value)`` sig pairs."""
    if not isinstance(entry, dict):  # Muse splice: non-dict entry crash rok
        return ()
    out = []
    for field in SIG_FIELDS:
        value = entry.get(field)
        if isinstance(value, str) and value.strip():
            out.append((field, value.strip()))
    return tuple(sorted(out))


def _entry_sig_map(entry: Dict[str, Any]) -> Dict[str, str]:
    """Plain dict mapping sig-field -> value (used for legible reporting)."""
    return dict(_entry_sigs(entry))


def _is_valid_channel(channel: Any) -> bool:
    return isinstance(channel, str) and channel in VALID_CHANNELS


def _is_invalid(entry: Any) -> bool:
    """True if entry cannot be processed at all (shape/channel/sig sanity)."""
    if not isinstance(entry, dict):
        return True
    if not _is_valid_channel(entry.get("channel")):
        return True
    if not _entry_sigs(entry):
        return True
    return False


def _event_id(channel: str, job_id: str, sig_set: Any) -> str:
    """Deterministic uuid5 for an event (import or conflict)."""
    raw = f"{channel}:{job_id}:" + ",".join(
        f"{k}={v}" for k, v in sorted(sig_set)
    )
    return str(uuid.uuid5(NAMESPACE_MIGRATION, raw))


# ---------------------------------------------------------------------------
# dry_run
# ---------------------------------------------------------------------------


def dry_run(state: Dict[str, Any], baseline_sha: str = "") -> Dict[str, Any]:
    """
    Produce a migration report **without mutating** ``state``.

    Counters and event proposals reflect the final would-be application.
    This function never touches the caller’s objects (deep-copy inside).
    """

    s = copy.deepcopy(state)

    report: Dict[str, Any] = {
        "source_record_count": 0,
        "imported_record_count": 0,
        "duplicate_record_count": 0,
        "invalid_record_count": 0,
        "unrecoverable_record_count": 0,
        "legacy_ramtech_count": 0,
        "conflicted_record_count": 0,
        "unmatched_asset_count": 0,
        "already_migrated_count": 0,
        "proposed_events": [],
        "baseline_sha": baseline_sha,
        "notes": [],
    }

    # ---- collect source rows -------------------------------------------------
    sources = []
    novelty_ledger = s.get("noveltyLedger") or []
    ramtech_ledger = s.get("ramtechLedger") or []

    for idx, ent in enumerate(novelty_ledger):
        sources.append((ent, "noveltyLedger", idx))
    report["legacy_ramtech_count"] = len(ramtech_ledger)
    for idx, ent in enumerate(ramtech_ledger):
        sources.append((ent, "ramtechLedger", idx))

    report["source_record_count"] = len(sources)

    # ---- existing event index -------------------------------------------------
    existing_events = s.get("noveltyEvents") or []
    existing_by_idem = {}
    for ev in existing_events:
        if isinstance(ev, dict) and ev.get("idempotency_key"):
            existing_by_idem[ev["idempotency_key"]] = ev

    seq_offset = max(
        (int(ev.get("seq", 0)) for ev in existing_events if isinstance(ev, dict)),
        default=-1,
    ) + 1

    # ---- generation_jobs asset index ------------------------------------------
    jobs_ids = None
    generation_jobs = s.get("generation_jobs")
    if isinstance(generation_jobs, list):
        jobs_ids = set()
        for job in generation_jobs:
            if not isinstance(job, dict):
                continue
            if "id" in job:
                jobs_ids.add(str(job["id"]))
            elif "job_id" in job:
                jobs_ids.add(str(job["job_id"]))

    if jobs_ids is None:
        report["notes"].append("NOT_VERIFIED")

    # ---- group entries by (channel, job_id) ------------------------------------
    # key -> list[(sig_set, entry, source_name, source_idx)]
    groups: Dict[Tuple[str, str], List[Any]] = {}

    for entry, src_name, src_idx in sources:
        if _is_invalid(entry):
            report["invalid_record_count"] += 1
            if not _entry_sigs(entry):
                report["unrecoverable_record_count"] += 1
            continue

        channel = entry["channel"]
        job_id = entry.get("job_id")
        if not isinstance(job_id, str) or not job_id:
            report["invalid_record_count"] += 1
            report["unrecoverable_record_count"] += 1
            continue

        key = (channel, job_id)
        sig_set = frozenset(_entry_sigs(entry))
        groups.setdefault(key, []).append((sig_set, entry, src_name, src_idx))

    # ---- process groups ---------------------------------------------------------
    proposed: List[Dict[str, Any]] = []

    # Sort for deterministic output even when source lists are unordered.
    for key in sorted(groups):
        channel, job_id = key
        idem_import = f"migration:{channel}:{job_id}"
        idem_conflict = f"migration-conflict:{channel}:{job_id}"

        # Skip entirely if an identical import key already made it.
        # (also covers idem_import collisions across sources)
        if idem_import in existing_by_idem:
            report["already_migrated_count"] += len(groups[key])
            continue

        first_sig_set = None
        seen_sig_sets = set()
        first_entry_of_group = groups[key][0][1]

        for sig_set, entry, _src, _idx in groups[key]:
            if first_sig_set is None:
                first_sig_set = sig_set
                first_entry_of_group = entry

            if sig_set not in seen_sig_sets:
                seen_sig_sets.add(sig_set)

                if sig_set == first_sig_set:
                    # ---- normal import candidate ----
                    proposed.append(
                        {
                            "event_type": "MIGRATION_IMPORTED",  # Muse splice: lifecycle key
                            "event_id": _event_id(channel, job_id, sig_set),
                            "idempotency_key": idem_import,
                            "channel": channel,
                            "job_id": job_id,
                            "fingerprint_version": "fp-legacy-v0",
                            "legacy_sigs": _entry_sig_map(entry),
                            "evidence": "LEGACY_UNVERIFIED",
                            "seq": seq_offset,
                        }
                    )
                    seq_offset += 1
                    report["imported_record_count"] += 1
                else:
                    # ---- conflict: same key, different sig set ----
                    proposed.append(
                        {
                            "event_type": "MIGRATION_CONFLICT",
                            "event_id": _event_id(channel, job_id, sig_set),
                            "idempotency_key": idem_conflict,
                            "channel": channel,
                            "job_id": job_id,
                            "fingerprint_version": "fp-legacy-v0",
                            "legacy_sigs": _entry_sig_map(first_entry_of_group),
                            "conflicting_sigs": _entry_sig_map(entry),
                            "evidence": "LEGACY_UNVERIFIED",
                            "seq": seq_offset,
                        }
                    )
                    seq_offset += 1
                    report["conflicted_record_count"] += 1
            else:
                report["duplicate_record_count"] += 1

    report["proposed_events"] = proposed

    # ---- unmatched asset count (import candidates only) -------------------------
    if jobs_ids is not None:
        unmatched = 0
        for ev in proposed:
            if ev.get("event_type") == "MIGRATION_CONFLICT":
                continue
            jid = ev.get("job_id")
            if jid is not None and jid not in jobs_ids:
                unmatched += 1
        report["unmatched_asset_count"] = unmatched

    return report


# ---------------------------------------------------------------------------
# apply_migration
# ---------------------------------------------------------------------------


def apply_migration(state: Dict[str, Any], report: Dict[str, Any]) -> Dict[str, Any]:
    """
    Owner-controlled application of a migration report.

    Appends ``report["proposed_events"]`` to ``state["noveltyEvents"]``,
    skipping events whose ``idempotency_key`` already exists.  The legacy
    ``noveltyLedger`` and ``ramtechLedger`` collections are preserved as-is.

    Returns ``{"ok": bool, "appended": int}``.
    """
    if not isinstance(report, dict) or not isinstance(report.get("proposed_events"), list):
        return {"ok": False, "appended": 0}

    state.setdefault("noveltyEvents", [])

    existing_keys = set()
    for ev in state["noveltyEvents"]:
        if isinstance(ev, dict) and ev.get("idempotency_key"):
            existing_keys.add(ev["idempotency_key"])

    appended = 0
    for ev in report["proposed_events"]:
        if not isinstance(ev, dict):
            continue
        key = ev.get("idempotency_key")
        if key and key in existing_keys:
            continue
        state["noveltyEvents"].append(copy.deepcopy(ev))
        if key:
            existing_keys.add(key)
        appended += 1

    return {"ok": True, "appended": appended}

```
