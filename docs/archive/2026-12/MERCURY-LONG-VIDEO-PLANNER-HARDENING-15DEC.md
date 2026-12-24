# Mercury draft — long_video_planner hardening (15 Dec 2026)

Status: DRAFT ONLY, asal pipeline apply NAHI. Naya cycle: 9th unapplied draft (8 pehle + ye).
Mercury: low, max 65536, ek-ek call, 2 round kul 47,264 token (R1 17,077 + R2 30,187).
R1 overlay 7/11 (3 FAIL + 1 ERROR OverflowError), R2 corrected overlay 11/11 PASS;
maujooda test_long_planner_refill_15dec overlay par bhi PASS (kul 12/12).

## Gap (probe se sabit, repeat nahi)
`pipeline/long_video_planner.py` par dedicated semantic hardening pehle nahi tha
(sirf refill/original draft the).
- Evil Mapping (state/item/env `.get` raise) par RuntimeError crash, exception text leak.
- 4 bina-id duplicate item `existing_regular=4` — nakli monthly target bhar jata tha.
- `REGULAR_PER_CHANNEL=100` tamper par `total_missing=304`.
- apply mein append fail par 2 post jud kar crash — partial state.
- now year 0001 par month_key `"1-01"` malformed.
- id type confusion: `1`/`"1"` dedupe, `True` alag count.

## Behaviour owner/apply lane ko batana hai
- Bina valid id wala item monthly existing NAHI gina jayega (legacy no-status + valid id ab bhi count).
- Bool id invalid; int/str id ek hi string key se dedupe.
- Internal constants private immutable; public tamper beasar, total hamesha 16.
- now year 2000-2100 ke bahar malformed_or_naive_now, month_key hamesha YYYY-MM zero-padded.
- apply append fail par rollback, applied False reason append_failed, posts unchanged.
- Evil state/env error plan, evil item skip, exception text kahin echo nahi.
- Flag exact "true" hi, publishing_permission hamesha False, posting taale band.

## NOT VERIFIED
Asal Supabase state shape, Windows laptop, live nightly caller, owner long distribution faisla.
Kuch post/push/deploy/network nahi.

## Hardened module (draft)
```python
# long_video_planner.py
"""Monthly long-video planner (pure, offline).

Owner target: 4 regular long videos per channel per IST month
(snap/editing/ramtech = 12) plus 4 special/maha long videos = 16.
This module only plans. It never grants publishing permission and it
never invents a topic, script, source or rights claim.
"""
from __future__ import annotations

import calendar
import os
import re
from collections.abc import Mapping, MutableMapping
from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30), "Asia/Kolkata")
CHANNELS = ("snap", "editing", "ramtech")
# Public constants kept for backward compatibility but never used internally.
REGULAR_PER_CHANNEL = 4
SPECIAL_TOTAL = 4
TOTAL_SLOTS = 16
FLAG = "LONG_VIDEO_PLANNER_ENABLED"

# Private immutable values used by all internal logic.
_REGULAR_PER_CHANNEL = 4
_SPECIAL_TOTAL = 4
_TOTAL_SLOTS = 16

_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_SLOT_RE = re.compile(
    r"^long-plan-(?P<month>\d{4}-(?:0[1-9]|1[0-2]))-"
    r"(?P<channel>snap|editing|ramtech)-(?P<type>regular|special)-(?P<index>[1-9]\d*)$"
)
_INACTIVE = {
    "deleted", "rejected", "cancelled", "canceled", "archived",
    "failed", "blocked", "qa_failed", "qafailed",
}
_ACTIVE = {
    "idea", "script", "making", "ready", "approved", "posted",
    "analysed", "analyzed", "improve", "queued", "waiting",
    "waiting_for_topic_and_rights", "waiting_for_lyrics",
    "waiting_for_vocal_review", "waiting_for_lyric_alignment",
    "waiting_for_free_quota", "preview-ready", "preview_ready",
    "done", "generated", "uploaded",
}
_SONG_VALUES = {
    "song", "song_master", "song_long_yt", "song_reel", "song_video",
    "gaana", "gaana_video",
}
_LONG_VALUES = {"long", "long_video", "youtube_long", "song_long_yt"}
_SPECIAL_VALUES = {"special", "maha", "monthly_special", "special_long"}


def _safe_get(mapping, key, default=None):
    """Return mapping[key] or default, never raising."""
    try:
        return mapping.get(key, default)
    except Exception:
        return default


def _clean(value):
    return value.strip().lower() if isinstance(value, str) else ""


def _env(env):
    if env is None:
        return os.environ
    if isinstance(env, Mapping):
        # Verify that .get works (some evil mappings may raise).
        try:
            _ = env.get(FLAG)
            return env
        except Exception:
            return None
    return None


def _enabled(env):
    env = _env(env)
    if env is None:
        return False
    return _safe_get(env, FLAG) == "true"


def _coerce_now(now):
    """Return aware IST datetime, or None for naive/malformed input."""
    if now is None:
        return datetime.now(IST)
    if isinstance(now, bool):
        return None
    if isinstance(now, datetime):
        if now.tzinfo is None or now.tzinfo.utcoffset(now) is None:
            return None
        # Year range check BEFORE astimezone (avoids OverflowError for
        # extreme years like 1 or 9999).
        if now.year < 2000 or now.year > 2100:
            return None
        try:
            return now.astimezone(IST)
        except Exception:
            return None
    if isinstance(now, date):
        if now.year < 2000 or now.year > 2100:
            return None
        return datetime(now.year, now.month, now.day, tzinfo=IST)
    if isinstance(now, str):
        text = now.strip()
        if not text:
            return None
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
        if parsed.tzinfo is None or parsed.tzinfo.utcoffset(parsed) is None:
            return None
        if parsed.year < 2000 or parsed.year > 2100:
            return None
        try:
            return parsed.astimezone(IST)
        except Exception:
            return None
    return None


def _parse_month_key(value):
    if isinstance(value, bool) or not isinstance(value, str):
        return None
    text = value.strip()
    return text if _MONTH_RE.fullmatch(text) else None


def _parse_date_value(value):
    """Parse one date field. Naive datetimes are unknown, not IST/UTC."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
            return None
        if value.year < 2000 or value.year > 2100:
            return None
        try:
            return value.astimezone(IST).date()
        except Exception:
            return None
    if isinstance(value, date):
        if value.year < 2000 or value.year > 2100:
            return None
        return value
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        try:
            d = date.fromisoformat(text)
        except ValueError:
            return None
        if d.year < 2000 or d.year > 2100:
            return None
        return d
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.tzinfo.utcoffset(parsed) is None:
        return None
    if parsed.year < 2000 or parsed.year > 2100:
        return None
    try:
        return parsed.astimezone(IST).date()
    except Exception:
        return None


def _item_month(item):
    """One month only, by fixed precedence.

    month_key -> scheduleDate -> requested_at -> created.
    If a higher-precedence field is present but invalid, the month is
    unknown; a lower field must not silently fill the target month.
    """
    if _safe_get(item, "month_key") not in (None, ""):
        return _parse_month_key(_safe_get(item, "month_key"))
    for field in ("scheduleDate", "requested_at", "created"):
        value = _safe_get(item, field)
        if value in (None, ""):
            continue
        parsed = _parse_date_value(value)
        return parsed.strftime("%Y-%m") if parsed else None
    return None


def _structured_values(item):
    return {
        _clean(_safe_get(item, field))
        for field in ("format", "kind", "generation_kind", "reel_kind", "slot_type")
    } - {""}


def _is_song(item):
    return bool(_structured_values(item) & _SONG_VALUES)


def _is_special(item):
    values = _structured_values(item)
    return bool(values & _SPECIAL_VALUES) or _is_song(item)


def _is_long(item):
    values = _structured_values(item)
    return bool(values & _LONG_VALUES) or _is_song(item) or bool(
        values & _SPECIAL_VALUES
    )


def _statuses(item):
    return {
        _clean(_safe_get(item, field))
        for field in ("status", "generation_status")
    } - {""}


def _counts_as_filled(item):
    statuses = _statuses(item)
    if statuses & _INACTIVE:
        return False
    # Legacy items without a status still represent existing work.
    return not statuses or bool(statuses & _ACTIVE)


def _slot_identity(item):
    for field in ("slot_id", "id"):
        value = _safe_get(item, field)
        if not isinstance(value, str):
            continue
        match = _SLOT_RE.fullmatch(value.strip())
        if match:
            return {
                "month_key": match.group("month"),
                "channel": match.group("channel"),
                "type": match.group("type"),
                "index": int(match.group("index")),
            }
    return None


def _iter_items(state):
    """Yield items that are mappings, skipping bool ids.

    Items with no id (None) are yielded but will be excluded from
    existing-slot counting by the caller.
    """
    seen_ids = set()
    for list_name in ("posts", "generation_jobs", "generationQueue", "weekly_queue"):
        values = _safe_get(state, list_name)
        if not isinstance(values, list):
            continue
        for item in values:
            if not isinstance(item, Mapping):
                continue
            item_id = _safe_get(item, "id")
            if isinstance(item_id, bool):
                continue  # bool ids are invalid, skip entirely
            if item_id is not None:
                key = str(item_id)
                if key in seen_ids:
                    continue
                seen_ids.add(key)
            yield item


def _reserved_ids(state):
    """Every id/slot_id string in any queue, regardless of status.

    A blocked/failed/manual item still owns its id: a refill must take a
    fresh slot index, never reuse (duplicate) the taken id.
    """
    reserved = set()
    for list_name in ("posts", "generation_jobs", "generationQueue", "weekly_queue"):
        values = _safe_get(state, list_name)
        if not isinstance(values, list):
            continue
        for item in values:
            if not isinstance(item, Mapping):
                continue
            for field in ("id", "slot_id"):
                value = _safe_get(item, field)
                if value is None or isinstance(value, bool):
                    continue
                key = value.strip() if isinstance(value, str) else str(value)
                if key:
                    reserved.add(key)
    return reserved


def _special_assignment(month_key):
    """Deterministic suggestion for *new* special slots only."""
    year, month = map(int, month_key.split("-"))
    base = (year * 12 + month) % len(CHANNELS)
    return {
        index: CHANNELS[(base + index - 1) % len(CHANNELS)]
        for index in range(1, _SPECIAL_TOTAL + 1)
    }


def _due_date(month_key, slot_type, index):
    year, month = map(int, month_key.split("-"))
    days = calendar.monthrange(year, month)[1]
    if slot_type == "regular":
        day = min(index * 7, days)
    else:
        day = min(3 + (index - 1) * 7, days)
    return f"{year:04d}-{month:02d}-{day:02d}"


def _slot_id(month_key, channel, slot_type, index):
    return f"long-plan-{month_key}-{channel}-{slot_type}-{index}"


def _empty_plan(now_dt, env, error):
    return {
        "month_key": now_dt.strftime("%Y-%m") if now_dt else None,
        "enabled": _enabled(env),
        "error": error,
        "channels": {},
        "total_slots": _TOTAL_SLOTS,
        "total_existing": 0,
        "total_missing": _TOTAL_SLOTS,
        "special_existing": 0,
        "special_missing": _SPECIAL_TOTAL,
        "special_assignment": {},
        "warnings": [error],
        "publishing_permission": False,
    }


def monthly_long_plan(state, now=None, env=None):
    """Read-only monthly plan. Malformed input fails closed."""
    now_dt = _coerce_now(now)
    if now_dt is None:
        return _empty_plan(None, env, "malformed_or_naive_now")
    if not isinstance(state, Mapping):
        return _empty_plan(now_dt, env, "malformed_state")
    if _env(env) is None:
        return _empty_plan(now_dt, env, "malformed_env")

    # Verify state is safe to read (some mappings raise on .get).
    try:
        _ = state.get("posts")
    except Exception:
        return _empty_plan(now_dt, env, "malformed_state")

    month_key = now_dt.strftime("%Y-%m")
    reserved_ids = _reserved_ids(state)
    assignment = _special_assignment(month_key)
    channels = {
        channel: {
            "regular_target": _REGULAR_PER_CHANNEL,
            "assigned_special": sum(1 for ch in assignment.values() if ch == channel),
            "existing_regular": 0,
            "existing_special": 0,
            "unknown_month": 0,
            "all_time_long": 0,
            "over_regular": 0,
            "over_special_assigned": 0,
            "missing_regular": _REGULAR_PER_CHANNEL,
            "missing_special_assigned": 0,
            "slots": [],
        }
        for channel in CHANNELS
    }
    occupied = {channel: {"regular": set(), "special": set()} for channel in CHANNELS}
    unslotted = {channel: {"regular": [], "special": []} for channel in CHANNELS}

    for item in _iter_items(state):
        # Items without a valid id (None or bool) must not fill monthly target.
        item_id = _safe_get(item, "id")
        has_valid_id = item_id is not None and not isinstance(item_id, bool)

        channel = _clean(_safe_get(item, "channel"))
        if channel not in CHANNELS or not _is_long(item):
            continue
        if not _counts_as_filled(item):
            continue
        channels[channel]["all_time_long"] += 1
        item_month = _item_month(item)
        if item_month is None:
            channels[channel]["unknown_month"] += 1
            continue
        if item_month != month_key:
            continue
        if not has_valid_id:
            # No valid id: do not count as existing, do not occupy slots.
            continue
        slot_type = "special" if _is_special(item) else "regular"
        channels[channel][f"existing_{slot_type}"] += 1
        identity = _slot_identity(item)
        if (
            identity
            and identity["month_key"] == month_key
            and identity["channel"] == channel
            and identity["type"] == slot_type
            and 1 <= identity["index"] <= (
                _REGULAR_PER_CHANNEL if slot_type == "regular" else _SPECIAL_TOTAL
            )
        ):
            occupied[channel][slot_type].add(identity["index"])
        else:
            unslotted[channel][slot_type].append(item)

    # Existing work without slot identity fills the first free slots.
    for channel in CHANNELS:
        for slot_type in ("regular", "special"):
            limit = _REGULAR_PER_CHANNEL if slot_type == "regular" else _SPECIAL_TOTAL
            for _item in unslotted[channel][slot_type]:
                for index in range(1, limit + 1):
                    if index not in occupied[channel][slot_type]:
                        occupied[channel][slot_type].add(index)
                        break

    special_existing = sum(channels[ch]["existing_special"] for ch in CHANNELS)
    special_missing_global = max(0, _SPECIAL_TOTAL - special_existing)

    # New special slots are suggested only up to the global shortage.
    # Existing special work on an unassigned channel still counts.
    # A suggested slot_id must never collide with a reserved id/slot_id
    # (blocked/failed/manual holder) or an occupied index.
    suggested_special = []
    suggested_ids = set()

    def _try_special(index, channel):
        slot_id = _slot_id(month_key, channel, "special", index)
        if slot_id in reserved_ids or slot_id in suggested_ids:
            return False
        if index in occupied[channel]["special"]:
            return False
        suggested_special.append((index, channel))
        suggested_ids.add(slot_id)
        return True

    for index in range(1, _SPECIAL_TOTAL + 1):
        if len(suggested_special) >= special_missing_global:
            break
        _try_special(index, assignment[index])
    if len(suggested_special) < special_missing_global:
        for index in range(1, _SPECIAL_TOTAL + 1):
            if len(suggested_special) >= special_missing_global:
                break
            for channel in CHANNELS:
                if _try_special(index, channel):
                    break
    index = _SPECIAL_TOTAL + 1
    while len(suggested_special) < special_missing_global:
        for channel in CHANNELS:
            if len(suggested_special) >= special_missing_global:
                break
            _try_special(index, channel)
        index += 1

    total_missing = special_missing_global
    for channel in CHANNELS:
        data = channels[channel]
        data["missing_regular"] = max(
            0, _REGULAR_PER_CHANNEL - data["existing_regular"]
        )
        data["over_regular"] = max(
            0, data["existing_regular"] - _REGULAR_PER_CHANNEL
        )
        data["missing_special_assigned"] = sum(
            1 for _index, ch in suggested_special if ch == channel
        )
        data["over_special_assigned"] = max(
            0, data["existing_special"] - data["assigned_special"]
        )
        total_missing += data["missing_regular"]

        # Missing regular slots take the smallest indices whose slot_id
        # is not reserved (blocked/manual holder keeps its id; refill
        # moves to a fresh index, e.g. blocked 1 -> 2,3,4,5).
        missing_indices = []
        index = 1
        while len(missing_indices) < data["missing_regular"]:
            slot_id = _slot_id(month_key, channel, "regular", index)
            if slot_id not in reserved_ids and index not in occupied[channel]["regular"]:
                missing_indices.append(index)
            index += 1
        for index in sorted(set(occupied[channel]["regular"]) | set(missing_indices)):
            filled = index in occupied[channel]["regular"]
            data["slots"].append({
                "slot_id": _slot_id(month_key, channel, "regular", index),
                "channel": channel,
                "type": "regular",
                "index": index,
                "status": "filled" if filled else "missing",
                "planning_due_date": _due_date(month_key, "regular", index),
                "publishing_permission": False,
            })
        for index, suggested_channel in suggested_special:
            if suggested_channel != channel:
                continue
            data["slots"].append({
                "slot_id": _slot_id(month_key, channel, "special", index),
                "channel": channel,
                "type": "special",
                "index": index,
                "status": "missing",
                "assignment": "deterministic_suggestion_owner_may_override",
                "planning_due_date": _due_date(month_key, "special", index),
                "publishing_permission": False,
            })

    total_existing = sum(
        channels[ch]["existing_regular"] + channels[ch]["existing_special"]
        for ch in CHANNELS
    )
    return {
        "month_key": month_key,
        "enabled": _enabled(env),
        "channels": channels,
        "total_slots": _TOTAL_SLOTS,
        "total_existing": total_existing,
        "total_missing": total_missing,
        "special_existing": special_existing,
        "special_missing": special_missing_global,
        "special_assignment": {
            str(index): channel for index, channel in assignment.items()
        },
        "suggested_special_slots": [
            {"index": index, "channel": channel}
            for index, channel in suggested_special
        ],
        "unknown_month": {
            channel: channels[channel]["unknown_month"] for channel in CHANNELS
        },
        "warnings": [
            "Weekly song long counted toward special total: owner decision pending, NOT VERIFIED.",
            "Special channel assignment is a deterministic suggestion, not owner approval.",
            "Planning items grant no publishing permission.",
        ],
        "publishing_permission": False,
    }


def _planning_post(slot, month_key, now_dt):
    return {
        "id": slot["slot_id"],
        "slot_id": slot["slot_id"],
        "channel": slot["channel"],
        "platform": "youtube",
        "format": "long",
        "kind": "monthly_special" if slot["type"] == "special" else "long",
        "slot_type": slot["type"],
        "slot_index": slot["index"],
        "month_key": month_key,
        "title": "",
        "script": "",
        "description": "",
        "caption": "",
        "source": "",
        "musicSource": "",
        "rights": "",
        "status": "waiting_for_topic_and_rights",
        "generation_status": "not_queued",
        "scheduleDate": None,
        "scheduleTime": None,
        "planning_due_date": slot["planning_due_date"],
        "topic_source": "owner_or_research_acceptance_required",
        "topic_suggestions": [],
        "script_outline_status": "not_started",
        "source_rights_status": "not_started",
        "chapters": [],
        "chapters_status": "pending",
        "thumbnail_options_required": 3,
        "thumbnail_options_status": "pending",
        "seo_pack_status": "pending",
        "pin_comment_status": "pending",
        "retention_review_status": "pending",
        "views": None,
        "likes": None,
        "comments": None,
        "shares": None,
        "saves": None,
        "retention": None,
        "analysisNote": "Monthly long planning slot; topic/rights acceptance required.",
        "created": now_dt.isoformat(),
        "publishing_permission": False,
    }


def apply_monthly_long_plan(state, now=None, env=None):
    """Add missing planning posts only when the exact flag is true."""
    now_dt = _coerce_now(now)
    if now_dt is None:
        return {"applied": False, "reason": "malformed_or_naive_now", "added": []}
    if not isinstance(state, MutableMapping):
        return {"applied": False, "reason": "malformed_state", "added": []}
    if _env(env) is None:
        return {"applied": False, "reason": "malformed_env", "added": []}
    if not _enabled(env):
        return {"applied": False, "reason": "flag_off", "added": []}

    plan = monthly_long_plan(state, now=now_dt, env=env)
    if "error" in plan:
        return {"applied": False, "reason": plan["error"], "added": []}
    posts = _safe_get(state, "posts")
    if posts is None:
        posts = []
        state["posts"] = posts
    if not isinstance(posts, list):
        return {"applied": False, "reason": "malformed_posts", "added": []}

    existing_ids = _reserved_ids(state)
    new_posts = []
    added_ids = []
    for channel in CHANNELS:
        for slot in plan["channels"][channel]["slots"]:
            if slot["status"] != "missing" or slot["slot_id"] in existing_ids:
                continue
            new_posts.append(_planning_post(slot, plan["month_key"], now_dt))
            existing_ids.add(slot["slot_id"])
            added_ids.append(slot["slot_id"])

    if not new_posts:
        return {
            "applied": False,
            "reason": "already_complete",
            "added": [],
            "month_key": plan["month_key"],
            "publishing_permission": False,
        }

    # Atomic-ish append: roll back on any failure.
    original_len = len(posts)
    try:
        for post in new_posts:
            posts.append(post)
    except Exception:
        # Roll back any partial additions.
        try:
            del posts[original_len:]
        except Exception:
            pass
        return {"applied": False, "reason": "append_failed", "added": []}

    return {
        "applied": True,
        "reason": "ok",
        "added": added_ids,
        "month_key": plan["month_key"],
        "publishing_permission": False,
    }


def monthly_long_report(state, now=None, env=None):
    plan = monthly_long_plan(state, now=now, env=env)
    if "error" in plan:
        return f"Monthly long plan: ERROR {plan['error']}"
    lines = [
        f"Monthly long plan {plan['month_key']} (IST)",
        f"Enabled: {plan['enabled']}",
        f"Existing: {plan['total_existing']}/{plan['total_slots']}; "
        f"missing: {plan['total_missing']}",
        f"Special: {plan['special_existing']}/{_SPECIAL_TOTAL}; "
        f"missing: {plan['special_missing']}",
    ]
    for channel in CHANNELS:
        data = plan["channels"][channel]
        lines.append(
            f"{channel}: regular {data['existing_regular']}/"
            f"{data['regular_target']}, special existing "
            f"{data['existing_special']} (assigned {data['assigned_special']}), "
            f"unknown month {data['unknown_month']}, "
            f"over regular {data['over_regular']}"
        )
    lines.extend(f"WARNING: {warning}" for warning in plan["warnings"])
    return "\n".join(lines)
```

## Test (draft, pipeline/tests/test_long_video_planner_hardening_15dec.py)
```python
# test_long_video_planner.py
import sys
import os
import unittest
from datetime import datetime, timezone, timedelta

# Insert pipeline directory (parent of tests/) into sys.path.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import long_video_planner as lvp

IST = timezone(timedelta(hours=5, minutes=30))


class TestMonthlyLongPlan(unittest.TestCase):

    def setUp(self):
        self.env = {lvp.FLAG: "true"}
        self.now = datetime(2026, 12, 15, 10, 0, tzinfo=IST)
        self.month_key = "2026-12"

    def test_basic_plan(self):
        state = {}
        plan = lvp.monthly_long_plan(state, now=self.now, env=self.env)
        self.assertNotIn("error", plan)
        self.assertEqual(plan["month_key"], self.month_key)
        self.assertEqual(plan["total_slots"], 16)
        self.assertEqual(plan["total_missing"], 16)
        self.assertFalse(plan["publishing_permission"])

    def test_evil_state_get_raises(self):
        class EvilMapping(dict):
            def get(self, key, default=None):
                raise RuntimeError("boom")
        state = EvilMapping()
        plan = lvp.monthly_long_plan(state, now=self.now, env=self.env)
        self.assertIn("error", plan)
        self.assertEqual(plan["error"], "malformed_state")
        self.assertNotIn("boom", str(plan))

    def test_evil_item_get_raises(self):
        class EvilItem(dict):
            def get(self, key, default=None):
                raise RuntimeError("item boom")
        state = {"posts": [EvilItem()]}
        plan = lvp.monthly_long_plan(state, now=self.now, env=self.env)
        # Evil item should be skipped, plan still valid.
        self.assertNotIn("error", plan)
        self.assertEqual(plan["total_missing"], 16)

    def test_duplicate_no_id_items_not_existing(self):
        item = {"channel": "snap", "format": "long", "status": "idea",
                "month_key": self.month_key}
        state = {"posts": [item, item, item, item]}
        plan = lvp.monthly_long_plan(state, now=self.now, env=self.env)
        self.assertEqual(plan["channels"]["snap"]["existing_regular"], 0)
        self.assertEqual(plan["channels"]["snap"]["all_time_long"], 4)
        self.assertEqual(plan["total_existing"], 0)

    def test_legacy_no_status_with_id_counts(self):
        item = {"id": "abc", "channel": "snap", "format": "long",
                "month_key": self.month_key}
        state = {"posts": [item]}
        plan = lvp.monthly_long_plan(state, now=self.now, env=self.env)
        self.assertEqual(plan["channels"]["snap"]["existing_regular"], 1)
        self.assertEqual(plan["total_existing"], 1)

    def test_public_constant_tamper_ignored(self):
        lvp.REGULAR_PER_CHANNEL = 100
        lvp.SPECIAL_TOTAL = 100
        try:
            state = {}
            plan = lvp.monthly_long_plan(state, now=self.now, env=self.env)
            self.assertEqual(plan["total_slots"], 16)
            self.assertEqual(plan["total_missing"], 16)
            self.assertEqual(plan["channels"]["snap"]["regular_target"], 4)
        finally:
            lvp.REGULAR_PER_CHANNEL = 4
            lvp.SPECIAL_TOTAL = 4

    def test_apply_atomic_on_append_failure(self):
        class ExplodingList(list):
            def append(self, item):
                if len(self) >= 2:
                    raise RuntimeError("append failed")
                super().append(item)
        state = {"posts": ExplodingList()}
        result = lvp.apply_monthly_long_plan(state, now=self.now, env=self.env)
        self.assertFalse(result["applied"])
        self.assertEqual(result["reason"], "append_failed")
        self.assertEqual(len(state["posts"]), 0)  # rolled back

    def test_absurd_year_rejected(self):
        bad_now = datetime(1, 1, 1, tzinfo=IST)
        plan = lvp.monthly_long_plan({}, now=bad_now, env=self.env)
        self.assertIn("error", plan)
        self.assertEqual(plan["error"], "malformed_or_naive_now")

    def test_bool_id_not_counted(self):
        state = {"posts": [{"id": True, "channel": "snap", "format": "long",
                            "month_key": self.month_key}]}
        plan = lvp.monthly_long_plan(state, now=self.now, env=self.env)
        self.assertEqual(plan["channels"]["snap"]["existing_regular"], 0)
        self.assertEqual(plan["total_existing"], 0)

    def test_int_str_id_dedupe(self):
        state = {"posts": [
            {"id": 1, "channel": "snap", "format": "long",
             "month_key": self.month_key},
            {"id": "1", "channel": "snap", "format": "long",
             "month_key": self.month_key},
            {"id": True, "channel": "snap", "format": "long",
             "month_key": self.month_key},
        ]}
        plan = lvp.monthly_long_plan(state, now=self.now, env=self.env)
        self.assertEqual(plan["channels"]["snap"]["existing_regular"], 1)

    def test_hindi_preserved(self):
        item = {"id": "hindi", "channel": "snap", "format": "long",
                "title": "हिन्दी", "month_key": self.month_key}
        state = {"posts": [item]}
        plan = lvp.monthly_long_plan(state, now=self.now, env=self.env)
        self.assertEqual(plan["channels"]["snap"]["existing_regular"], 1)
        # Hindi text preserved in state
        self.assertEqual(state["posts"][0]["title"], "हिन्दी")


if __name__ == "__main__":
    unittest.main()
```
