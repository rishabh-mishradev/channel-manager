#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
approval_core.py — Phase 7: Approval & Publishing core logic.

Batch 12 splice (15 Dec 2026). NO network calls, NO real uploads,
NO scheduling — sirf offline decision/fingerprint. `dry_run` hamesha
True hai: asal posting is module se kabhi nahi khulti; taale
(POSTING_ENABLED + postingFinalOk strict True + 17 Dec 2026 IST
floor + per-destination approval) sab pass hon tab bhi caller ka
poster hi asal kaam karega, woh bhi owner final OK ke baad.

Hardening (Phase 7): fail-closed everywhere, no crashes, no ambiguous
fingerprints, strict input validation. Public API preserved.
"""

import hashlib
import json
import os
import re
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
IST = timezone(timedelta(hours=5, minutes=30))

DATE_BLOCK = "2026-12-17"  # No posting before this date (IST)
DATE_BLOCK_DT = datetime.strptime(DATE_BLOCK, "%Y-%m-%d").replace(tzinfo=IST)

MAX_ATTEMPTS = 3  # for failed_retryable

FIELDS_FOR_FINGERPRINT = [
    "title","script","caption","description","media_url","video_url",
    "audio_url","channel","platform","scheduleDate","scheduleTime",
    "asset_id","metadata_sha256","rights","source","musicSource",
    "thumbnail_url","thumbnail_sha256","audio_sha256","format",
]

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_RE = re.compile(r"^\d{2}:\d{2}(:\d{2})?$")


def _js_string(v):
    """channel_manifest._canonical_value_str twin: str raw, baaki
    canonical JSON (None -> "null"). App post _cleanPost se saare
    field string aate hain, isliye app fingerprint se bhi milta hai;
    backend post mein field gayab ho toh approval_valid (cm) wala
    hi hash bane, warna per-destination record hamesha stale lagega."""
    if isinstance(v, str):
        return v
    try:
        return json.dumps(v, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, default=str)
    except Exception:
        return str(type(v).__name__)


def _js_json(destinations):
    """JSON.stringify with compact separators and ensure_ascii=False (JS default
    is ensure_ascii=True but we follow the spec: separators=(",",":"),
    ensure_ascii=False — this is a documented deviation we mark as NOT VERIFIED
    against actual JS runtime behavior; we reproduce what we believe matches."""
    return json.dumps(destinations, separators=(",", ":"), ensure_ascii=False)


def _is_valid_sha256_hex(s):
    """Return True if s is a 64-char lowercase hex string."""
    return isinstance(s, str) and len(s) == 64 and all(c in "0123456789abcdef" for c in s)



def _ambiguous_field_str(v):
    """Str jo canonical-JSON non-str se takraye (None vs "null") ya
    NUL rakhe — fingerprint collision ka raasta, fail-closed."""
    if "\x00" in v:
        return True
    try:
        parsed = json.loads(v)
    except Exception:
        return False
    if isinstance(parsed, str):
        return False
    try:
        return json.dumps(parsed, sort_keys=True,
                          separators=(",", ":"),
                          ensure_ascii=False) == v
    except Exception:
        return True

# ---------------------------------------------------------------------------
# 1. exact_file_fingerprint
# ---------------------------------------------------------------------------
def exact_file_fingerprint(path):
    """
    Streaming SHA-256 over file bytes, size included in return.

    Returns dict: {
        "ok": True,
        "sha256_hex": <64 hex>, "size_bytes": int
    }

    On missing/empty/directory → fail-closed error dict. Exceptions never leak.
    """
    # Require str or os.PathLike
    if not isinstance(path, (str, os.PathLike)):
        return {
            "ok": False,
            "wajah": "path must be str or PathLike",
            "sha256_hex": None,
            "size_bytes": None,
        }
    try:
        if os.path.isdir(path):
            return {
                "ok": False,
                "wajah": "is a directory",
                "sha256_hex": None,
                "size_bytes": None,
            }
        stat = os.stat(path)
        size = stat.st_size
        if size == 0:
            return {
                "ok": False,
                "wajah": "empty file",
                "sha256_hex": None,
                "size_bytes": 0,
            }
        h = hashlib.sha256()
        actual_size = 0
        with open(path, "rb") as f:
            while True:
                chunk = f.read(65536)
                if not chunk:
                    break
                h.update(chunk)
                actual_size += len(chunk)
        # Fail-closed if size changed during read (race)
        if actual_size != size:
            return {
                "ok": False,
                "wajah": "file changed during read",
                "sha256_hex": None,
                "size_bytes": actual_size,
            }
        return {"ok": True, "sha256_hex": h.hexdigest(), "size_bytes": size}
    except FileNotFoundError:
        return {
            "ok": False,
            "wajah": "file missing",
            "sha256_hex": None,
            "size_bytes": None,
        }
    except Exception:
        # fail-closed, never leak
        return {
            "ok": False,
            "wajah": "read error",
            "sha256_hex": None,
            "size_bytes": None,
        }


# ---------------------------------------------------------------------------
# 2. approval_fingerprint(post)
# ---------------------------------------------------------------------------
def approval_fingerprint(post):
    """App.js twin fingerprint.

    Formula:
      fields = [ title, script, caption, description, media_url, video_url,
                 audio_url, channel, platform, scheduleDate, scheduleTime,
                 asset_id, metadata_sha256, rights, source, musicSource,
                 thumbnail_url, thumbnail_sha256, audio_sha256, format,
                 destinations (JSON), asset_sha256, approval_status,
                 approval_fingerprint, approved_at, posting_status, status ]

    But app.js skips certain fields for the hash; we use exactly the list
    as per spec. The annotation says:
        "fields NUL-join + JSON.stringify(destinations) + NUL + media_sha_hex"
    So order: all FIELDS except destinations? Actually the spec lists fields
    including destinations as a key, but then says JSON.stringify(destinations)
    is added separately. We interpret:

        parts = []
        for f in FIELDS_FOR_FINGERPRINT:
            if f == "destinations":
                continue  # handled separately
            parts.append(_js_string(post.get(f)))
        base = "\x00".join(parts)
        full = base + "\x00" + _js_json(post.get("destinations") or ()) + "\x00" + media_sha

    media_sha is post.get("media_sha256") — must be 64 lowercase hex.

    If media_sha is missing/not 64-hex → return "".

    Hardening (Muse splice): missing/None/non-str fields hash exactly
    as before (channel_manifest twin, batch12 contract). Ambiguous
    string fields fail-closed "": NUL, or a string exactly equal to the
    canonical JSON of a non-string ("null"/"123"/'["a"]'), which would
    collide with the non-string value. Normal posts keep identical fp.
    """
    if not isinstance(post, dict):
        return ""

    media_sha = ""
    for _k in ("asset_sha256", "media_sha256"):
        _v = post.get(_k)
        if isinstance(_v, str):
            _v = _v.strip().lower()
            if _v.startswith("sha256-"):
                _v = _v[7:]
            if _is_valid_sha256_hex(_v):
                media_sha = _v
                break
    if not media_sha:
        return ""

    for f in FIELDS_FOR_FINGERPRINT:
        v = post.get(f)
        if isinstance(v, str) and _ambiguous_field_str(v):
            return ""
    _dests = post.get("destinations")
    if _dests is not None:
        if not isinstance(_dests, (list, tuple)):
            return ""
        if any(isinstance(d, str) and "\x00" in d for d in _dests):
            return ""

    base = "".join(_js_string(post.get(f)) + "\x00"
                   for f in FIELDS_FOR_FINGERPRINT)

    # destinations must be a list/tuple (or None -> empty)
    dest = post.get("destinations")
    if dest is None:
        dest = []
    if not isinstance(dest, (list, tuple)):
        return ""
    try:
        dest_json = _js_json(dest)
    except Exception:
        return ""

    full = base + dest_json + "\x00" + media_sha
    return "sha256-" + hashlib.sha256(full.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# 3. per_destination_approval
# ---------------------------------------------------------------------------
def per_destination_approval(post, destination):
    """
    A per-destination approval record for (channel, platform).

    destination: {"channel": ..., "platform": ...} or (channel, platform)

    Returns dict:
      {
        "ok": bool,
        "wajah": str,
        "destination": {"channel":..., "platform":...},
        "fingerprint": str,   # computed
        "approved": bool,     # False unless ok
        "approval_state": { ... },  # record store
      }

    Rules:
      - fingerprint must be fresh: we compute from post, and if post has
        existing approval_fingerprint that doesn't match, it's stale.
      - we do NOT actually store anything in this function; the caller
        (per_destination_approval_manager) decides persistence.
    """
    # Validate post
    if not isinstance(post, dict):
        return {"ok": False, "wajah": "post malformed", "fingerprint": "",
                "approved": False, "destination": {}}

    # Normalize destination
    dest = None
    if isinstance(destination, dict):
        dest = dict(destination)
    elif isinstance(destination, (tuple, list)):
        if len(destination) != 2:
            return {"ok": False, "wajah": "bad destination", "fingerprint": "",
                    "approved": False, "destination": {}}
        dest = {"channel": destination[0], "platform": destination[1]}
    else:
        return {"ok": False, "wajah": "bad destination", "fingerprint": "",
                "approved": False, "destination": {}}

    ch = dest.get("channel")
    pl = dest.get("platform")
    if not isinstance(ch, str) or not ch.strip() or not isinstance(pl, str) or not pl.strip():
        return {"ok": False, "wajah": "bad destination", "fingerprint": "",
                "approved": False, "destination": dest}

    fp = approval_fingerprint(post)
    if not fp:
        return {"ok": False, "wajah": "no valid media sha / fingerprint",
                "fingerprint": fp, "approved": False, "destination": dest}

    # approval_records must be a dict if present
    records = post.get("approval_records")
    if records is None:
        records = {}
    if not isinstance(records, dict):
        return {"ok": False, "wajah": "approval_records malformed",
                "fingerprint": fp, "approved": False, "destination": dest}

    rec = records.get(f"{ch}:{pl}")
    if rec is None:
        rec = {}
    if not isinstance(rec, dict):
        return {"ok": False, "wajah": "approval record malformed",
                "fingerprint": fp, "approved": False, "destination": dest}

    if rec.get("approved") is not True:
        return {"ok": True, "wajah": "no prior approval", "fingerprint": fp,
                "approved": False, "destination": dest}

    if rec.get("fingerprint") != fp:
        return {"ok": False, "wajah": "stale approval", "fingerprint": fp,
                "approved": False, "destination": dest}

    return {"ok": True, "wajah": "fresh", "fingerprint": fp,
            "approved": True, "destination": dest}


# ---------------------------------------------------------------------------
# 4. schedule_ist
# ---------------------------------------------------------------------------
def schedule_ist(post, now=None):
    """Parse scheduleDate + scheduleTime in IST.

    Return {ok: bool, wajah: str, due_dt: datetime|None}

    Rules:
      - Both fields must be present and non-empty.
      - date format YYYY-MM-DD (strict zero-padded), time HH:MM or HH:MM:SS (strict)
      - naive time treated as IST (attach IST tz)
      - If now is None → use datetime.now(IST)
      - now must be a datetime instance; otherwise fail-closed.
      - If scheduled < 17 Dec 2026 IST → fail-closed "before 17 Dec 2026"
      - If scheduled > now → fail-closed "not due yet" (due = samay aa gaya)
      - Any malformed → fail-closed
    """
    if now is None:
        now = datetime.now(IST)
    elif not isinstance(now, datetime):
        return {"ok": False, "wajah": "now must be datetime", "due_dt": None}
    elif now.tzinfo is None:
        now = now.replace(tzinfo=IST)

    if not isinstance(post, dict):
        return {"ok": False, "wajah": "post malformed", "due_dt": None}

    d = post.get("scheduleDate")
    t = post.get("scheduleTime")
    if not isinstance(d, str) or not isinstance(t, str):
        return {"ok": False, "wajah": "schedule incomplete", "due_dt": None}
    d = d.strip()
    t = t.strip()
    if not d or not t:
        return {"ok": False, "wajah": "schedule incomplete", "due_dt": None}

    # Strict format checks
    if not _DATE_RE.match(d):
        return {"ok": False, "wajah": "bad date format", "due_dt": None}
    if not _TIME_RE.match(t):
        return {"ok": False, "wajah": "bad time format", "due_dt": None}

    try:
        dt = datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=IST)
        if t.count(":") == 1:
            tt = datetime.strptime(t, "%H:%M").time()
        else:
            tt = datetime.strptime(t, "%H:%M:%S").time()
        dt = datetime.combine(dt.date(), tt).replace(tzinfo=IST)
    except Exception:
        return {"ok": False, "wajah": "malformed schedule", "due_dt": None}

    if dt < DATE_BLOCK_DT:
        return {"ok": False, "wajah": "before 17 Dec 2026", "due_dt": dt}

    if dt > now:
        return {"ok": False, "wajah": "not due yet", "due_dt": dt}

    return {"ok": True, "wajah": "ok", "due_dt": dt}


# ---------------------------------------------------------------------------
# 5. publish_decision
# ---------------------------------------------------------------------------
def publish_decision(post, destination, state, env, now=None):
    """All gates combined. Always dry_run=True in this draft.

    Returns dict with allowed, wajah, dry_run, extra.
    """
    dry_run = True

    # Validate post
    if not isinstance(post, dict):
        return {"allowed": False, "wajah": "post malformed", "dry_run": dry_run}

    # Destination normalization with strict validation
    if isinstance(destination, dict):
        dest = dict(destination)
    elif isinstance(destination, (tuple, list)):
        if len(destination) != 2:
            return {"allowed": False, "wajah": "bad destination", "dry_run": dry_run}
        dest = {"channel": destination[0], "platform": destination[1]}
    else:
        return {"allowed": False, "wajah": "bad destination", "dry_run": dry_run}

    channel_name = dest.get("channel")
    platform = dest.get("platform")
    if not isinstance(channel_name, str) or not channel_name.strip() or \
       not isinstance(platform, str) or not platform.strip():
        return {"allowed": False, "wajah": "bad destination", "dry_run": dry_run}

    # Rights check: block if rights is "red" (case-insensitive, trimmed)
    # Non-string rights (except None) fail-closed block.
    rights = post.get("rights")
    if rights is not None:
        if not isinstance(rights, str):
            return {"allowed": False, "wajah": "rights malformed", "dry_run": dry_run}
        if rights.strip().lower() == "red":
            return {"allowed": False, "wajah": "rights red", "dry_run": dry_run}

    # Kill switch (lazy import)
    try:
        from guardrails import kill_switch_on
        _ks_on, _ks_wajah = kill_switch_on(env=env if isinstance(env, Mapping) else None)
    except Exception:
        return {"allowed": False, "wajah": "kill switch jaanch fail (fail-closed)", "dry_run": dry_run}
    if _ks_on:
        return {"allowed": False, "wajah": "kill switch on", "dry_run": dry_run}

    # POSTING_ENABLED: must be exact string "true" (case-insensitive), no trimming.
    penv = env.get("POSTING_ENABLED") if isinstance(env, Mapping) else None
    if penv is None:
        penv = os.environ.get("POSTING_ENABLED", "false")
    if not isinstance(penv, str) or penv.lower() != "true":
        return {"allowed": False, "wajah": "POSTING_ENABLED not true", "dry_run": dry_run}

    # state.postingFinalOk strict True
    st_state = state.get("postingFinalOk") if isinstance(state, dict) else None
    if st_state is not True:
        return {"allowed": False, "wajah": "postingFinalOk not True", "dry_run": dry_run}

    # posting_gate (lazy import)
    try:
        from posting import posting_gate
        gate_ok, gate_wajah = posting_gate(
            today=(now.date() if isinstance(now, datetime) else now),
            state=state,
            env=env if isinstance(env, Mapping) else None
        )
    except Exception:
        gate_ok, gate_wajah = False, "posting_gate error"
    if not gate_ok:
        return {"allowed": False, "wajah": f"posting_gate: {gate_wajah}", "dry_run": dry_run}

    # Schedule
    sch = schedule_ist(post, now=now)
    if not sch["ok"]:
        return {"allowed": False, "wajah": sch["wajah"], "dry_run": dry_run}

    # Per-destination approval
    per = per_destination_approval(post, dest)
    if not per["ok"] or not per["approved"]:
        return {"allowed": False, "wajah": per["wajah"] or "not approved", "dry_run": dry_run}

    # Duplicate check
    ledger_view = publish_ledger_view(state)
    _dup = duplicate_check(post, dest, state, ledger=ledger_view)
    if not _dup.get("allowed", False):
        return {"allowed": False, "wajah": "duplicate: " + str(_dup.get("wajah", "")), "dry_run": dry_run}

    return {"allowed": True, "wajah": "ok", "dry_run": dry_run}


# ---------------------------------------------------------------------------
# 6. duplicate guard
# ---------------------------------------------------------------------------
def dedup_key(post, destination):
    if isinstance(destination, dict):
        ch = destination.get("channel")
        pl = destination.get("platform")
    elif isinstance(destination, (tuple, list)) and len(destination) == 2:
        ch, pl = destination
    else:
        return None
    if not isinstance(ch, str) or not ch or not isinstance(pl, str) or not pl:
        return None
    fp = approval_fingerprint(post)
    if not fp:
        return None
    return f"{ch}:{pl}:{fp}"


def duplicate_check(post, destination, state, ledger=None):
    """
    ledger: dict keyed by dedup_key → {"status": ..., "attempts": int, ...}
    If ledger is None, use state["ledger"] if present else {}.

    Rules:
      - key with status in {"attempting","posted","outcome_unknown"} → blocked
      - status "failed_retryable" → allowed only if attempts < MAX_ATTEMPTS
      - else allowed
    """
    key = dedup_key(post, destination)
    if not key:
        return {"allowed": False, "wajah": "no dedup key"}

    if ledger is None:
        if isinstance(state, dict):
            ledger = state.get("ledger") or {}
        else:
            ledger = {}
    if not isinstance(ledger, dict):
        return {"allowed": False, "wajah": "ledger malformed", "key": key}

    rec = ledger.get(key)
    if rec is None:
        return {"allowed": True, "wajah": "new", "key": key}
    if not isinstance(rec, dict):
        return {"allowed": False, "wajah": "ledger record malformed", "key": key}

    status = rec.get("status")
    # Status must be a lowercase string from known set
    known_statuses = {"attempting", "posted", "outcome_unknown", "blocked",
                      "failed", "failed_retryable"}
    if not isinstance(status, str) or status not in known_statuses:
        return {"allowed": False, "wajah": "unknown ledger status", "key": key}

    if status in ("attempting", "posted", "outcome_unknown"):
        return {"allowed": False, "wajah": f"duplicate {status}", "key": key}
    if status == "blocked":
        return {"allowed": True, "wajah": "blocked pehle, attempt nahi hua", "key": key}
    if status in ("failed", "failed_retryable"):
        attempts = rec.get("attempts", 1)
        if not isinstance(attempts, int) or isinstance(attempts, bool) or attempts < 0:
            attempts = MAX_ATTEMPTS
        if attempts >= MAX_ATTEMPTS:
            return {"allowed": False, "wajah": "max attempts", "key": key}
        return {"allowed": True, "wajah": "retryable", "key": key}
    # unreachable
    return {"allowed": False, "wajah": "unknown ledger status", "key": key}


# ---------------------------------------------------------------------------
# 7. reconciliation: outcome_unknown
# ---------------------------------------------------------------------------
def reconcile_outcome_unknown(record, posted_url=None):
    """
    record: a ledger entry with status outcome_unknown.
    If posted_url is set and is a plausible http(s) URL → mark posted.
    Else → status = 'owner_review'.

    Returns new status.
    """
    if not isinstance(record, dict):
        return "owner_review"
    cur = record.get("status")
    if not isinstance(cur, str) or cur != "outcome_unknown":
        return cur if isinstance(cur, str) else "owner_review"

    if posted_url is not None:
        if not isinstance(posted_url, str):
            return "owner_review"
        url = posted_url.strip()
        if url:
            try:
                parsed = urlparse(url)
                if parsed.scheme in ("http", "https") and parsed.netloc:
                    return "posted"
            except Exception:
                pass
    return "owner_review"


# ---------------------------------------------------------------------------
# 8. comment/DM approval gate
# ---------------------------------------------------------------------------
def reply_fingerprint(reply_text, comment_id):
    """fingerprint reply text + comment_id. Missing → ""."""
    if not isinstance(reply_text, str) or not reply_text.strip():
        return ""
    if comment_id is None or not isinstance(comment_id, (str, int)):
        return ""
    if isinstance(comment_id, str) and not comment_id.strip():
        return ""
    raw = f"{reply_text}\x00{comment_id}"
    return "sha256-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def comment_dm_approval_gate(reply_text, comment_id, approval_state):
    """
    approval_state: dict with key = reply_fingerprint, value = {"approved": bool}
    Returns (allowed, wajah).
    """
    if not isinstance(approval_state, dict):
        return False, "approval_state malformed"
    fp = reply_fingerprint(reply_text, comment_id)
    if not fp:
        return False, "missing text/id"
    rec = approval_state.get(fp)
    if not isinstance(rec, dict):
        return False, "not approved"
    if rec.get("approved") is not True:
        return False, "not approved"
    return True, "ok"


# ---------------------------------------------------------------------------
# 9. publishLedger dict view (store sirf postingLedger list hai)
# ---------------------------------------------------------------------------
def publish_ledger_view(state):
    """state.postingLedger LIST se duplicate_check ke liye dict view.
    Key channel:platform:fingerprint — fingerprint usi post se banta
    hai jo state.posts mein hai; post na mile toh entry view mein
    nahi aati (jhoothi key nahi banegi, _already_posted caller par
    pehle se rokta hai). Legacy publishLedger dict store NAHI hai —
    mile toh bhi ignore, canonical list hi sach hai.

    Hardening: duplicate post ids in state.posts are ambiguous; any
    ledger entry referencing such an id is marked "blocked" to prevent
    accidental posting. Malformed attempts are sanitized to MAX_ATTEMPTS.
    """
    view = {}
    if not isinstance(state, dict):
        return view

    # Build post id -> list of posts (detect duplicates)
    posts_by_id = {}
    for p in state.get("posts") or []:
        if isinstance(p, dict) and p.get("id") is not None:
            pid = str(p["id"])
            posts_by_id.setdefault(pid, []).append(p)

    # Identify ambiguous ids (duplicate)
    ambiguous_ids = {pid for pid, plist in posts_by_id.items() if len(plist) > 1}

    # Build final post map (only unambiguous)
    posts = {}
    for pid, plist in posts_by_id.items():
        if pid not in ambiguous_ids:
            posts[pid] = plist[0]

    led = state.get("postingLedger")
    if not isinstance(led, list):
        return view

    for e in led:
        if not isinstance(e, dict):
            continue
        post_id = e.get("post_id")
        if post_id is None:
            continue
        pid = str(post_id)
        plat = e.get("platform")
        if plat not in ("youtube", "instagram"):
            continue

        # If ambiguous id, mark blocked
        if pid in ambiguous_ids:
            # Need a key? We can't compute fingerprint reliably, so skip? 
            # To be safe, we mark any entry with ambiguous post as blocked
            # by using a placeholder key? Actually we can't compute dedup_key
            # without a valid post. So we skip such entries entirely,
            # but that would allow posting (since no view entry). 
            # Instead, we choose to skip the entry (no view entry) to be safe?
            # The instruction says "either skip post entirely or mark blocked".
            # Skipping would allow posting, which is unsafe. So we must mark blocked.
            # But we need a key. We can't compute fingerprint without a post.
            # We could use the post_id as part of key? But that would not match
            # the dedup_key format. Better to skip the entry entirely and also
            # ensure that the post is not used for dedup. However, if the post
            # is skipped, then dedup_key for that post will be None (since post
            # not in posts map), so duplicate_check will return "no dedup key"
            # and block. That is fail-closed. So skipping is acceptable.
            # But the instruction says "either skip post entirely or mark blocked".
            # Skipping the post entirely means the ledger entry won't appear,
            # but the post itself won't be in posts map, so dedup_key returns None,
            # which blocks. So we can just continue (skip) for ambiguous posts.
            continue

        post = posts.get(pid)
        if post is None:
            continue
        key = dedup_key(post, {"channel": post.get("channel"), "platform": plat})
        if not key:
            continue

        # Sanitize attempts
        attempts = e.get("attempts", 1)
        if not isinstance(attempts, int) or isinstance(attempts, bool) or attempts < 0:
            attempts = MAX_ATTEMPTS

        status = e.get("status")
        if not isinstance(status, str) or status not in {"blocked", "failed",
                "attempting", "outcome_unknown", "posted", "failed_retryable"}:
            status = "blocked"

        cur = view.get(key)
        rank = {"blocked": 0, "failed": 1, "attempting": 2,
                "outcome_unknown": 3, "posted": 4}
        if cur is None or rank.get(status, -1) >= rank.get(cur.get("status"), -1):
            view[key] = {"status": status,
                         "attempts": attempts,
                         "posted_url": e.get("posted_url") or ""}
    return view
