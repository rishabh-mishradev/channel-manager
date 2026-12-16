# Mercury Phase 6 Bulk 3 — 15 Dec 2026 (DRAFT, NOT APPLIED)
Scope: real-shape existing detection + nightly wiring design +
schema/app WAITING_FOR_LYRICS draft. Asal pipeline apply NAHI.
Koi live provider/Supabase/Telegram/workflow/network/post/deploy/push/
secrets nahi, flags OFF, posting locks band, Rs.0 only.

## Muse verification (Mercury output se alag)
- Asal anchors verify: nightly ensure_song_reel_job/ensure_reel_job item
  generation_kind/reel_kind + requested_at date-string; app ISO datetime;
  schema generation_jobs check constraint mein WAITING_FOR_LYRICS NAHI;
  supabase_sync.lifecycle_of aur app.js genLifecycle mein bhi nahi
  (NOT VERIFIED wiring, design neeche hai).
- Mercury round1 33,001 token length par kata (test adhoora).
  Probes: empty 20, real shayari 19, real song 19, ISO 19, old 20,
  blocked 20, dup-id 19, malformed safe — PASS. Chook: flag
  case-insensitive, apply generation_jobs mein (posts contract toota).
- Corrected round 17,990 token complete; dono sudhaar PASS.
  Chook: derivatives metadata ke andar, schema draft galat table/column.
- Micro round: schema sudhaar sahi; derivatives wala hissa invent
  function tha, reject; Muse ne isolated splice mein derivatives
  top-level kiya (1 jagah).
- Final isolated test 10/10 PASS (empty20, flag exact, real shayari/song,
  ISO, old, blocked, dup, apply idempotent+derivatives+WAITING,
  IST Monday boundary). Network import nahi, network zero.
- APPLY-READY: weekly_queue module haan (draft ke roop mein);
  wiring/schema/app sirf design draft, apply-batch mein lagega,
  schema migration Rishabh ke SQL-editor kadam se, NOT EXECUTED.
- Agla hissa: apply-batch (module + nightly anchor + ALLOWED skip +
  lifecycle/app label) phir exact-SHA CI; schema migration uske baad.

---
## Corrected weekly_queue.py (Mercury + Muse derivatives splice)
```python
"""
pipeline/weekly_queue.py
Weekly queue planner — Phase 6 Bulk 3.

Contract (Bulk 2 + Bulk 3):
  - FLAG_NAME = "WEEKLY_QUEUE_ENABLED"; only exact lowercase "true" enables
    (case-sensitive; "True"/"TRUE"/" TRUE " all rejected).
  - env None -> os.environ; env={} -> no flag; non-Mapping -> fail-closed ([]).
  - IST (UTC+5:30) ISO week key zero-padded "2026-W51".
  - WEEKLY_TARGETS: snap shayari 3, comedy 4, song_master 1; editing reels 6;
    ramtech reels 6 (total 20).
  - Song derivatives metadata ["song_teaser_ig","song_long_yt"] are attached to
    song_master jobs, NOT separate jobs.
  - Deterministic job ids. compute_weekly_plan / apply_weekly_plan are pure;
    apply_weekly_plan is idempotent (no duplicate ids).
  - Malformed state []/0 -> empty plan. No I/O, no network.

Bulk 3 fixes:
  - _collect_existing handles real item shapes:
      {"id":..., "channel":"snap", "generation_kind":"song_reel",
       "reel_kind":"song", "requested_at":"2026-12-15"}
      {"generation_kind":"reel", "reel_kind":"shayari",
       "requested_at":"2026-12-15"}
      + legacy bulk2 shape {"kind":..., "requested_at": <float>}
  - requested_at accepted as: float epoch, "YYYY-MM-DD" date-string (IST calendar),
    ISO datetime string (Z or +05:30).
  - Invalid/missing/bool/NaN requested_at -> item skipped, no crash.
  - Unknown/missing channel -> item skipped (unless inferable).
  - Same id in posts and generation_jobs counted once (dedupe by id).
  - Blocked/failed/error/retry status items are NOT counted as existing.
    queued/running/done/rendered/uploaded/WAITING_* are counted.
    generation_status wins over status.
  - _generate_job emits real shape with correct generation_kind/reel_kind,
    IST date-string requested_at, and legacy "kind" for compatibility.
  - Song master jobs carry WAITING_FOR_LYRICS status; no lyric lookup in compute.
  - apply_weekly_plan appends to state["posts"] (bulk2 contract; ensure_*
    also seed posts). Idempotent via id dedupe across posts + generation_jobs.
"""

import os
import math
import datetime
from collections.abc import Mapping

# ---------------------------------------------------------------------------
# Public constants
# ---------------------------------------------------------------------------

FLAG_NAME = "WEEKLY_QUEUE_ENABLED"

WEEKLY_TARGETS = {
    "snap": {"shayari": 3, "comedy": 4, "song_master": 1},
    "editing": {"reels": 6},
    "ramtech": {"reels": 6},
}

SONG_DERIVATIVES = ["song_teaser_ig", "song_long_yt"]

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

_IST_TZ = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
_SUFFIX_LIST_NAMES = ("posts", "generation_jobs")
_BLOCKED_STATUSES = frozenset({"blocked", "failed", "error", "retry"})


def _ist_now(now):
    """Return a timezone-aware IST datetime from any accepted 'now' form."""
    if now is None:
        now = datetime.datetime.now(datetime.timezone.utc)
    if isinstance(now, (int, float)) and not isinstance(now, bool):
        now = datetime.datetime.fromtimestamp(now, tz=datetime.timezone.utc)
    elif isinstance(now, datetime.datetime):
        if now.tzinfo is None:
            now = now.replace(tzinfo=datetime.timezone.utc)
    else:
        now = datetime.datetime.now(datetime.timezone.utc)
    return now.astimezone(_IST_TZ)


def _iso_week_key(ist_dt):
    """Return zero-padded ISO week key, e.g. '2026-W51'."""
    year, week, _ = ist_dt.isocalendar()
    return f"{year}-W{week:02d}"


def _week_key_from_date_str(date_str):
    """Given 'YYYY-MM-DD' (IST calendar date) return ISO week key."""
    dt = datetime.datetime.strptime(date_str, "%Y-%m-%d")
    dt = dt.replace(tzinfo=_IST_TZ)
    return _iso_week_key(dt)


def _parse_requested_at(value):
    """
    Parse requested_at into an IST date string 'YYYY-MM-DD'.
    Returns (date_str, is_valid). On invalid input returns (None, False).

    Accepts:
      - int/float epoch (seconds since Unix epoch)
      - "YYYY-MM-DD" string (treated as IST calendar date)
      - ISO datetime string: "2026-12-15T10:00:00.000Z" or "+05:30" offset
    Rejects: None, bool, NaN, inf, unparseable strings.
    """
    if value is None or isinstance(value, bool):
        return None, False
    if isinstance(value, (int, float)):
        if math.isnan(value) or math.isinf(value):
            return None, False
        try:
            dt = datetime.datetime.fromtimestamp(value, tz=datetime.timezone.utc)
        except (OverflowError, ValueError, OSError):
            return None, False
        ist_dt = dt.astimezone(_IST_TZ)
        return ist_dt.strftime("%Y-%m-%d"), True
    if isinstance(value, str):
        s = value.strip()
        # "YYYY-MM-DD" -> IST calendar date
        try:
            datetime.datetime.strptime(s, "%Y-%m-%d")
            return s, True
        except ValueError:
            pass
        # ISO datetime string
        try:
            iso_s = s.replace("Z", "+00:00")
            dt = datetime.datetime.fromisoformat(iso_s)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=datetime.timezone.utc)
            ist_dt = dt.astimezone(_IST_TZ)
            return ist_dt.strftime("%Y-%m-%d"), True
        except ValueError:
            return None, False
    return None, False


def _status_allowed(status):
    """Return True if item status counts as existing (not blocked/failed)."""
    if status is None:
        return True
    if not isinstance(status, str):
        return True
    if status.lower() in _BLOCKED_STATUSES:
        return False
    return True


def _get_str_lower(value):
    return value.lower() if isinstance(value, str) else None


def _classify_item(item):
    """
    Map an item to a bucket key (channel, kind).
    Returns None if not classifiable.

    Mapping rules:
      snap + reel_kind shayari -> ('snap','shayari')
      snap + reel_kind bakchodi/comedy -> ('snap','comedy')
      snap + (reel_kind song OR generation_kind song_reel/song_video/
               gaana_video/song/song_master) -> ('snap','song_master')
      editing + (reel_kind editing OR generation_kind reel) -> ('editing','reels')
      ramtech + (reel_kind ramtech OR generation_kind reel) -> ('ramtech','reels')
      Legacy bulk2 "kind" field also accepted.
      Channel may be inferred from kind/reel_kind when missing.
    """
    if not isinstance(item, Mapping):
        return None

    channel = _get_str_lower(item.get("channel"))
    generation_kind = _get_str_lower(item.get("generation_kind"))
    reel_kind = _get_str_lower(item.get("reel_kind"))
    kind = _get_str_lower(item.get("kind"))

    # Infer channel from reel_kind / generation_kind / kind if absent
    if channel is None:
        if reel_kind in ("shayari", "bakchodi", "comedy", "song", "song_reel"):
            channel = "snap"
        elif generation_kind in ("song_reel", "song_video", "gaana_video",
                                 "song", "song_master"):
            channel = "snap"
        elif kind in ("shayari", "comedy", "song_master", "song", "bakchodi"):
            channel = "snap"
        elif reel_kind == "editing":
            channel = "editing"
        elif reel_kind == "ramtech":
            channel = "ramtech"
        elif kind in ("editing", "ramtech"):
            channel = kind
        else:
            return None

    # --- snap ---
    if channel == "snap":
        if reel_kind == "shayari" or kind == "shayari":
            return ("snap", "shayari")
        if reel_kind in ("bakchodi", "comedy") or kind in ("bakchodi", "comedy"):
            return ("snap", "comedy")
        song_kinds = {"song", "song_reel", "song_video",
                      "gaana_video", "song_master"}
        if reel_kind in song_kinds or generation_kind in song_kinds or kind in song_kinds:
            return ("snap", "song_master")
        return None

    # --- editing ---
    if channel == "editing":
        if (reel_kind == "editing" or generation_kind == "reel"
                or kind in ("reels", "reel", "editing")):
            return ("editing", "reels")
        return None

    # --- ramtech ---
    if channel == "ramtech":
        if (reel_kind == "ramtech" or generation_kind == "reel"
                or kind in ("reels", "reel", "ramtech")):
            return ("ramtech", "reels")
        return None

    return None


def _collect_existing(state, ist_now):
    """
    Count items per bucket that exist within the current IST week.

    Returns dict {(channel, kind): count}.
    Idempotent dedupe via item id across posts + generation_jobs.
    Items with blocked/failed/error/retry status are ignored.
    Items with invalid/missing requested_at are ignored.
    """
    buckets = {}
    seen_ids = set()

    if not isinstance(state, Mapping):
        return buckets

    current_week = _iso_week_key(ist_now)

    for list_name in _SUFFIX_LIST_NAMES:
        lst = state.get(list_name)
        if not isinstance(lst, list):
            continue
        for item in lst:
            if not isinstance(item, Mapping):
                continue

            item_id = item.get("id")

            # status: generation_status first, then status
            status = item.get("generation_status")
            if status is None:
                status = item.get("status")
            if not _status_allowed(status):
                continue

            # dedupe by id
            if item_id is not None:
                if item_id in seen_ids:
                    continue
                seen_ids.add(item_id)

            # parse + validate requested_at
            date_str, valid = _parse_requested_at(item.get("requested_at"))
            if not valid:
                continue

            # week filter
            if _week_key_from_date_str(date_str) != current_week:
                continue

            bucket = _classify_item(item)
            if bucket is None:
                continue

            buckets[bucket] = buckets.get(bucket, 0) + 1

    return buckets


def _generate_job(channel, kind, week_key, date_str, slot):
    """
    Create a job dict in real (bulk3) shape.
    Includes legacy 'kind' field and 'status' for compatibility.
    Song master jobs start with WAITING_FOR_LYRICS.
    """
    base_id = f"{channel}-{kind}-{week_key}-{slot}"

    if channel == "snap" and kind == "shayari":
        generation_kind, reel_kind, kind_field = "reel", "shayari", "shayari"
        job_status = "queued"
        derivatives = []
    elif channel == "snap" and kind == "comedy":
        generation_kind, reel_kind, kind_field = "reel", "bakchodi", "comedy"
        job_status = "queued"
        derivatives = []
    elif channel == "snap" and kind == "song_master":
        generation_kind, reel_kind, kind_field = "song_reel", "song", "song_master"
        job_status = "WAITING_FOR_LYRICS"
        derivatives = list(SONG_DERIVATIVES)
    elif channel == "editing" and kind == "reels":
        generation_kind, reel_kind, kind_field = "reel", "editing", "reels"
        job_status = "queued"
        derivatives = []
    elif channel == "ramtech" and kind == "reels":
        generation_kind, reel_kind, kind_field = "reel", "ramtech", "reels"
        job_status = "queued"
        derivatives = []
    else:
        raise ValueError(f"Unknown job kind: {channel}/{kind}")

    return {
        "id": base_id,
        "channel": channel,
        "generation_kind": generation_kind,
        "reel_kind": reel_kind,
        "kind": kind_field,                      # legacy compatibility
        "requested_at": date_str,                # IST date-string
        "week_key": week_key,
        "status": job_status,                    # legacy compatibility
        "generation_status": job_status,
        "derivatives": derivatives,
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def compute_weekly_plan(state, env=None, now=None):
    """
    Compute the weekly plan list of job dicts.

    - state must be a Mapping; malformed state []/0/None -> [].
    - env must be a Mapping; env=None -> os.environ; non-Mapping -> fail-closed.
    - Flag must be exactly lowercase "true" (case-sensitive; "True"/"TRUE" rejected).
    - now is an optional UTC datetime, float epoch, or none (uses current time).
    """
    if not isinstance(state, Mapping):
        return []

    if env is None:
        env = os.environ
    if not isinstance(env, Mapping):
        return []

    flag_value = env.get(FLAG_NAME, "")
    if not isinstance(flag_value, str) or flag_value != "true":
        return []

    ist_now = _ist_now(now)
    week_key = _iso_week_key(ist_now)
    date_str = ist_now.strftime("%Y-%m-%d")

    existing = _collect_existing(state, ist_now)

    plan = []
    for channel, kinds in WEEKLY_TARGETS.items():
        for kind, target in kinds.items():
            existing_count = existing.get((channel, kind), 0)
            needed = target - existing_count
            for slot in range(max(0, needed)):
                plan.append(_generate_job(channel, kind, week_key,
                                          date_str, slot))
    return plan


def apply_weekly_plan(state, env=None, now=None):
    """
    Apply the weekly plan into state['posts'] (bulk2 contract — ensure_*
    functions also seed posts).
    Returns the number of jobs actually added (0 if already present).
    Idempotent: calling twice on the same state adds nothing the second time.
    Malformed state ([], 0, None, non-Mapping) -> 0, no crash.
    If state['posts'] is missing/not a list, a new list is created
    (only when state is a Mapping).
    """
    if not isinstance(state, Mapping):
        return 0

    plan = compute_weekly_plan(state, env, now)
    if not plan:
        return 0

    existing_ids = set()
    for list_name in _SUFFIX_LIST_NAMES:
        lst = state.get(list_name)
        if isinstance(lst, list):
            for item in lst:
                if isinstance(item, Mapping):
                    iid = item.get("id")
                    if iid is not None:
                        existing_ids.add(iid)

    posts = state.get("posts")
    if not isinstance(posts, list):
        posts = []
        state["posts"] = posts

    added = 0
    for job in plan:
        if job["id"] not in existing_ids:
            posts.append(job)
            existing_ids.add(job["id"])
            added += 1
    return added

```

---
## Wiring design (Mercury verbatim, schema hissa neeche supersede)
# Weekly Queue Phase 6 Bulk 3 — Wiring Design

## (a) `nightly_run.run(env, pack, client, ...)` ordering

```
state = load_state(...)

# 1. apply_weekly_plan FIRST — seeds state["posts"]
if env.get(WEEKLY_QUEUE_ENABLED) == "true":        # exact lowercase
    apply_weekly_plan(state, env)

# 2. ensure_* SECOND — sees apply-seeded posts, dedupes by id
if env.get("ENSURE_REEL_JOB") == "true":
    ensure_song_reel_job(state, env, client)
    ensure_reel_job(state, env, client)

# 3. dispatch
run_queued_jobs(state, out_dir, env, runners, uploader, on_status)
```

**Collision avoidance (takkar-bachaav):**
- `apply_weekly_plan` dedupes against `posts ∪ generation_jobs` → its jobs enter first, ids recorded.
- `ensure_*` must check existing ids in `posts` before inserting (same rule); because apply runs first, ensure_* never duplicates apply's jobs.
- Both write to `state["posts"]` → single source of truth.

## (b) `run_queued_jobs` status handling

- Add `WAITING_FOR_LYRICS` to the ALLOWED status set (so jobs are recognized as valid).
- **Explicit skip guard**: if `generation_status == "WAITING_FOR_LYRICS"` → log + continue; **no runner dispatch**.

## (c) `schema.sql` — additive migration draft

```sql
-- DRAFT — NOT EXECUTED
ALTER TABLE generation_status
ADD CONSTRAINT chk_generation_status_waiting_lyrics
CHECK (status IN ('queued','running','done','failed','blocked','rendered',
                  'uploaded','error','retry','WAITING_FOR_LYRICS'));
```

- Additive only; NULL passes CHECK; no backfill.

## (d) Lifecycle UI

- `supabase_sync.lifecycle_of`: straight **pass-through** for `WAITING_FOR_LYRICS` (no translation).
- `app.js` `genLifecycle`: render label **"WaitingForLyrics"** for `WAITING_FOR_LYRICS`; **resume button hidden** for this status.

## Rollback flag

- `ROLLBACK_WEEKLY_QUEUE = false` — **OFF**.

## Verification

- **NOT VERIFIED** — design only, no tests executed.
- No network calls, secrets, or posting in this draft; all feature flags OFF.
---
## Schema sudhaar (Mercury micro round)
## 2. Generation jobs constraint — migration (NOT EXECUTED)

```sql
-- NOT EXECUTED – review before running

-- Drop existing constraint if present (idempotent)
ALTER TABLE public.generation_jobs
    DROP CONSTRAINT IF EXISTS generation_jobs_generation_status_check;

-- Re-add with all existing values plus 'WAITING_FOR_LYRICS'
ALTER TABLE public.generation_jobs
    ADD CONSTRAINT generation_jobs_generation_status_check
    CHECK (generation_status IN (
        'queued',
        'running',
        'rendered',
        'uploaded',
        'done',
        'blocked',
        'WAITING_FOR_FREE_QUOTA',
        'WAITING_FOR_FREE_GPU',
        'waiting_for_free_quota',
        'waiting_for_free_gpu',
        'WAITING_FOR_LYRICS'
    ));
```

**Note:** Do not execute in production without verifying current data compatibility. The `DROP ... IF EXISTS` makes it safe to re-run.