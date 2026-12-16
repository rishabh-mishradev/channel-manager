# Mercury Phase 7 Bulk1 — Approval & Publishing core (15 Dec 2026)

Draft hai, asal pipeline apply NAHI kiya (Phase 5 apply batch chal raha hai). Kuch post/upload/schedule/deploy/push/network nahi hua, posting taale band.

## Saar / sach
- ChatGPT Phase 7 assignment ka PDF padha; PDF mein sirf prompts aaye, ChatGPT ke jawab collapsed/khaali the. Isliye Phase 7 ka saar prompt se liya: Approval player asal MP4/MP3, per-destination owner approval, exact-file fingerprint, schedule IST, official YouTube/Instagram routes, duplicate rok, comment/DM approval, failure/retry/reconciliation, offline tests network-zero, acceptance/rollback.
- Mercury round1 (8,884 token): approval_core draft + 21 test, apne test 21/21 PASS. Chook asal code se pakdi: (1) fingerprint twin galat — 20 ki jagah extra fields (asset_sha256/approval_status/approved_at/status), NUL join ulta (har field ke baad NUL chahiye), media sha sirf media_sha256 se (app.js asset_sha256 pehle, sha256- prefix strip); (2) kill switch `pipeline.guardrails` galat import + call hi nahi = fail-open; (3) duplicate guard publish_decision mein juda nahi; (4) schedule_ist ulta — due samay (dt<=now) ko "not due yet" block, future ko allow.
- Mercury corrected round (4,980 token) REJECT: poora API badal diya (dataclass, naye naam), exact-file/per-destination/schedule/reconcile/comment gate scope ghata diya, apna duplicate test fail. Sirf fingerprint sudhaar ka vichaar liya.
- Final code Muse splice hai (round1 par upar ke 4 sudhaar), /tmp isolated copy mein stub guardrails/posting ke saath jaancha.

## Jaanch (offline, asal run, network guard ke saath)
- Known-vector asal app.js formula se: khaali 20 fields + destinations=[] + media "a"*64 = sha256-f7dfc6f682b9c4e6ad63ed4a4fd84d61178164841052596ac901a4317c6443db — PASS.
- Probe PASS: sha256- prefix/media fallback, status badalne se fingerprint nahi badalta, all-ok allowed+dry_run True, outcome_unknown duplicate decision mein block, kill switch block, dusre destination ki approval nahi chalti, stale approval, 16 Dec schedule block, future not-due, postingFinalOk=1 (int) reject.
- Mercury ke purane test suite mein 1 test (test_fingerprint_bad_media_sha) ab fail hoga kyunki woh purane galat vyavhaar par tha — app.js mein asset_sha256 valid ho toh media_sha256 kharab hone par bhi fingerprint banta hai. Apply samay test sudhaarna hoga.

## Apply-ready hai ya nahi — shart ke saath haan, draft ke roop mein
- Per-destination approval record ka shape naya hai: post.approval_records {"snap:youtube": {"approved": true, "fingerprint": "..."}}. app.js mein abhi ek hi approval_fingerprint hai — apply batch mein app.js + deploy/app.js dono mein per-destination record likhna hoga, warna backend hamesha "no prior approval" dega.
- publishLedger state key naya hai; supabase rebase/merge mein iska union-merge jodna hoga (attempting/outcome_unknown kabhi ghate nahi).
- Caller wiring implemented nahi: nightly/posting plan ko publish_decision se guzaarna, yt_upload/ig_post_reel se pehle attempting persist, outcome par ledger update — ye apply batch ka kaam hai.
- Approval player MP4/MP3 asal chalna, official route asal upload, reconciliation asal saboot — sab NOT VERIFIED, 17 Dec 2026 IST + Rishabh final OK se pehle hoga bhi nahi.
- Schedule bahut purana (due beet gaya) abhi allowed hai; kitni der baad stale maanein ye owner faisla hai.

## approval_core.py (splice-sudhaara draft)
```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
approval_core.py — Phase 7: Approval & Publishing core logic (DRAFT ONLY)

This module is a DRAFT implementation. It performs NO network calls, NO real
uploads, NO scheduling. It only computes decisions and fingerprints offline.

All functions are pure or use only the `state` dict passed in. The
`dry_run` flag is ALWAYS True in this draft. No pipeline/ prefix is used in
imports per repo convention. No pytest, plain python3.
"""

import hashlib
import json
import os
from datetime import datetime, timedelta, timezone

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


def _js_string(v):
    """JS String(v||'') — None/0/False/'' all become ''."""
    if v is None or v == 0 or v is False:
        return ""
    return str(v)


def _js_json(destinations):
    """JSON.stringify with compact separators and ensure_ascii=False (JS default
    is ensure_ascii=True but we follow the spec: separators=(",",":"),
    ensure_ascii=False — this is a documented deviation we mark as NOT VERIFIED
    against actual JS runtime behavior; we reproduce what we believe matches."""
    return json.dumps(destinations, separators=(",", ":"), ensure_ascii=False)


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
    try:
        if path is None:
            return {
                "ok": False,
                "wajah": "path None",
                "sha256_hex": None,
                "size_bytes": None,
            }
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
        with open(path, "rb") as f:
            while True:
                chunk = f.read(65536)
                if not chunk:
                    break
                h.update(chunk)
        # we don't fail if size==0 here because we want to allow empty? spec says fail
        # Already handled above.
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
    """
    media_sha = ""
    for _k in ("asset_sha256", "media_sha256"):
        _v = post.get(_k)
        if isinstance(_v, str):
            _v = _v.strip().lower()
            if _v.startswith("sha256-"):
                _v = _v[7:]
            if len(_v) == 64 and all(c in "0123456789abcdef" for c in _v):
                media_sha = _v
                break
    if not media_sha:
        return ""

    base = "".join(_js_string(post.get(f)) + "\x00" for f in FIELDS_FOR_FINGERPRINT)
    try:
        dest_json = _js_json(post.get("destinations") or [])
    except Exception:
        dest_json = "[]"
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
    if isinstance(destination, (tuple, list)):
        ch, pl = destination
        dest = {"channel": ch, "platform": pl}
    else:
        dest = dict(destination)
        ch = dest.get("channel")
        pl = dest.get("platform")
    if not ch or not pl:
        return {"ok": False, "wajah": "bad destination", "fingerprint": "", "approved": False, "destination": dest}

    fp = approval_fingerprint(post)
    if not fp:
        return {"ok": False, "wajah": "no valid media sha / fingerprint", "fingerprint": fp, "approved": False, "destination": dest}

    # check if there is an existing approval record in post? Not persisted here.
    # We simulate by post.get("approval_records") or {}.

    records = post.get("approval_records") or {}
    rec = records.get(f"{ch}:{pl}") or {}

    if rec.get("approved") is not True:
        return {"ok": True, "wajah": "no prior approval", "fingerprint": fp, "approved": False, "destination": dest}

    # stale if fingerprint mismatch
    if rec.get("fingerprint") != fp:
        return {"ok": False, "wajah": "stale approval", "fingerprint": fp, "approved": False, "destination": dest}

    return {"ok": True, "wajah": "fresh", "fingerprint": fp, "approved": True, "destination": dest}


# ---------------------------------------------------------------------------
# 4. schedule_ist
# ---------------------------------------------------------------------------
def schedule_ist(post, now=None):
    """Parse scheduleDate + scheduleTime in IST.

    Return {ok: bool, wajah: str, due_dt: datetime|None}

    Rules:
      - Both fields must be present and non-empty.
      - date format YYYY-MM-DD, time HH:MM or HH:MM:SS
      - naive time treated as IST (attach IST tz)
      - If now is None → use datetime.now(IST)
      - If scheduled < 17 Dec 2026 IST → fail-closed "before 17 Dec 2026"
      - If scheduled > now → fail-closed "not due yet" (due = samay aa gaya)
      - Any malformed → fail-closed
    """
    if now is None:
        now = datetime.now(IST)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=IST)

    d = post.get("scheduleDate") or ""
    t = post.get("scheduleTime") or ""
    if not d or not t:
        return {"ok": False, "wajah": "schedule incomplete", "due_dt": None}

    try:
        dt = datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=IST)
        # time may include seconds
        if t.count(":") == 1:
            tt = datetime.strptime(t, "%H:%M").time()
        elif t.count(":") == 2:
            tt = datetime.strptime(t, "%H:%M:%S").time()
        else:
            return {"ok": False, "wajah": "bad time format", "due_dt": None}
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
    # dry-run always
    dry_run = True

    # destination normalization
    if isinstance(destination, (tuple, list)):
        dest = {"channel": destination[0], "platform": destination[1]}
    else:
        dest = dict(destination)

    channel_name = dest.get("channel")
    platform = dest.get("platform")
    if not channel_name or not platform:
        return {"allowed": False, "wajah": "bad destination", "dry_run": dry_run}

    # rights red block
    if (post.get("rights") or "").lower() == "red":
        return {"allowed": False, "wajah": "rights red", "dry_run": dry_run}

    try:
        from guardrails import kill_switch_on
        _ks_on, _ks_wajah = kill_switch_on(env=env if isinstance(env, dict) else None)
    except Exception:
        return {"allowed": False, "wajah": "kill switch jaanch fail (fail-closed)", "dry_run": dry_run}
    if _ks_on:
        return {"allowed": False, "wajah": "kill switch on", "dry_run": dry_run}

    # POSTING_ENABLED
    penv = env.get("POSTING_ENABLED") if isinstance(env, dict) else None
    if penv is None:
        penv = os.environ.get("POSTING_ENABLED", "false")
    if str(penv).lower() != "true":
        return {"allowed": False, "wajah": "POSTING_ENABLED not true", "dry_run": dry_run}

    # state.postingFinalOk strict True
    st_state = state.get("postingFinalOk") if isinstance(state, dict) else None
    if st_state is not True:
        return {"allowed": False, "wajah": "postingFinalOk not True", "dry_run": dry_run}

    # posting_gate
    try:
        from posting import posting_gate
        gate_ok, gate_wajah = posting_gate(today=(now.date().isoformat() if hasattr(now, "date") else now), state=state)
    except Exception:
        gate_ok, gate_wajah = False, "posting_gate error"
    if not gate_ok:
        return {"allowed": False, "wajah": f"posting_gate: {gate_wajah}", "dry_run": dry_run}

    # schedule
    sch = schedule_ist(post, now=now)
    if not sch["ok"]:
        return {"allowed": False, "wajah": sch["wajah"], "dry_run": dry_run}

    # per-destination approval
    per = per_destination_approval(post, dest)
    if not per["ok"] or not per["approved"]:
        return {"allowed": False, "wajah": per["wajah"] or "not approved", "dry_run": dry_run}

    _ledger = state.get("publishLedger") if isinstance(state, dict) else None
    _dup = duplicate_check(post, dest, state, ledger=_ledger if isinstance(_ledger, dict) else {})
    if not _dup.get("allowed", False):
        return {"allowed": False, "wajah": "duplicate: " + str(_dup.get("wajah", "")), "dry_run": dry_run}

    return {"allowed": True, "wajah": "ok", "dry_run": dry_run}


# ---------------------------------------------------------------------------
# 6. duplicate guard
# ---------------------------------------------------------------------------
def dedup_key(post, destination):
    ch = destination["channel"] if isinstance(destination, dict) else destination[0]
    pl = destination["platform"] if isinstance(destination, dict) else destination[1]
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
        ledger = state.get("ledger") or {} if isinstance(state, dict) else {}
    rec = ledger.get(key)
    if not rec:
        return {"allowed": True, "wajah": "new", "key": key}
    status = rec.get("status")
    if status in ("attempting", "posted", "outcome_unknown"):
        return {"allowed": False, "wajah": f"duplicate {status}", "key": key}
    if status == "failed_retryable":
        attempts = rec.get("attempts", 0)
        if attempts >= MAX_ATTEMPTS:
            return {"allowed": False, "wajah": "max attempts", "key": key}
        return {"allowed": True, "wajah": "retryable", "key": key}
    # unknown status → fail-closed
    return {"allowed": False, "wajah": "unknown ledger status", "key": key}


# ---------------------------------------------------------------------------
# 7. reconciliation: outcome_unknown
# ---------------------------------------------------------------------------
def reconcile_outcome_unknown(record, posted_url=None):
    """
    record: a ledger entry with status outcome_unknown.
    If posted_url is set and non-empty → mark posted.
    Else → status = 'owner_review'.

    Returns new status.
    """
    if not isinstance(record, dict):
        return "owner_review"
    cur = record.get("status")
    if cur != "outcome_unknown":
        return cur
    if posted_url and isinstance(posted_url, str) and len(posted_url.strip()) > 0:
        return "posted"
    return "owner_review"


# ---------------------------------------------------------------------------
# 8. comment/DM approval gate
# ---------------------------------------------------------------------------
def reply_fingerprint(reply_text, comment_id):
    """fingerprint reply text + comment_id. Missing → ""."""
    if not reply_text or not comment_id:
        return ""
    raw = f"{reply_text}\x00{comment_id}"
    return "sha256-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def comment_dm_approval_gate(reply_text, comment_id, approval_state):
    """
    approval_state: dict with key = reply_fingerprint, value = {"approved": bool}
    Returns (allowed, wajah).
    """
    fp = reply_fingerprint(reply_text, comment_id)
    if not fp:
        return False, "missing text/id"
    rec = approval_state.get(fp)
    if not rec or rec.get("approved") is not True:
        return False, "not approved"
    return True, "ok"


# ---------------------------------------------------------------------------
# convenience for patch notes reference
# ---------------------------------------------------------------------------
def __dummy():
    pass
```

## Mercury patch notes (round1, jaanch ke baad padho)


### Wiring into existing code

1. **pipeline/posting.py** — `posting_gate` already exists. We do NOT modify it.
   Calls from `publish_decision` will invoke it if the current pipeline is imported.
   In our draft we import from `posting` without `pipeline.` prefix as specified.

2. **generation_jobs / nightly** — new module `approval_core.py` will be imported
   at top of the job runner, and `publish_decision(post, destination, state,
   env, now)` will be called before any posting is attempted. The `dry_run`
   flag remains True so nothing is uploaded.

3. **app.js Approval player** — for MP4/MP3 previews:
   - Must have `thumbnail_url` and `thumbnail_sha256` set to avoid broken playback.
   - For MP4: app must ensure `format=="mp4"` and the video URL is accessible to
     the browser. We cannot verify CORS headers from here → **NOT VERIFIED**.
   - For MP3: audio element, but `media_sha256` must exist and `audio_sha256`
     should be set — if missing, fingerprint becomes empty and approval blocks.

4. **Rollback**:
   - The ledger files written by `PublishLedger` can be reverted by a snapshot.
   - `approval_core.py` is new; removing imports reverts to current behavior.
   - No existing files are modified except adding the import. So rollback is:
     delete the import and the new file. The ledger from the new functions
     will be separate (key `approval_ledger`) so it won't pollute old data.

### Verification notes

- The JS `JSON.stringify` behavior for `ensure_ascii` is **NOT VERIFIED** — we
  followed the spec as written.
- `kill_switch_on` is imported but never actually forced to True in tests.

---

[PHASE7 BULK1 DRAFT COMPLETE]
```
