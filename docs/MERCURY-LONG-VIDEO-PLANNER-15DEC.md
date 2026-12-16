# Mercury monthly long-video planner draft — 15 Dec 2026

## Gap jo asal code se verify hua

- `docs/LONG-VIDEO-PLAN.md` aur `app.js` `LONG_PLAN`: har channel mahine mein 4 long (`snap`, `editing`, `ramtech` = 12) + 4 khaas/maha = kul 16 long/month.
- Pipeline mein monthly long planner nahi tha. `channel_manifest.MANIFEST["weekly"]` sirf `short_masters=20`, `long_song=1` rakhta hai; `weekly_queue.compute_weekly_plan` / `apply_weekly_plan` sirf haftawar 20 short + song master sambhalte hain.
- `app.js` long ginati all-time thi (`p.format==="long"`), mahina/special/due-date/idempotent seed/checklist ka pipeline hisaab nahi tha.
- Weekly song long aur monthly special overlap ho sakta hai. Is draft mein song special total mein gina gaya hai taaki double-seed na ho, par ye **owner decision pending / NOT VERIFIED** hai.

## Mercury rounds aur mode farak

- Pehli call: helper default `reasoning_effort=medium`, `max_tokens=32000`. Usage 32,413 token, reasoning 31,107, `finish=length`, jawab **0 akshar**. Medium + 32k par bhi reasoning saara budget kha gaya.
- Corrected cap call: wahi medium, `max_tokens=65536`. Usage 32,413 ke badle 28,108 token, reasoning 21,243, jawab 21,908 akshar. Draft ka dhaancha sahi tha, par apne tests **12/13 PASS, 1 FAIL**; output limit bhi todi.
- Pehle draft ki chook: `unknown_month` shape mismatch, planning post mein `month_key` nahi, `created` asal samay se, naive `now` ko UTC maana, date fields se ek item do mahine mein gin sakta tha, title/script substring se song pehchan, slot identity reconcile nahi, special channel mismatch par dobara seed, integration anchor invent.
- Corrected Mercury round: medium + 65536, usage 42,806 token, reasoning 35,683, jawab 24,059 akshar. **Reject** kiya: API/flag badal diye (`LONG_VIDEO_ENABLED`, default true), asal `posts/generation_jobs` shape ke badle invent `settings/channels/items`, channel/format/IST/checklist scope ghata diya, pytest test diye jabki repo plain unittest chala raha hai.
- Mode ka sach: low mode se galtiyan kam hone ka saaf saboot nahi mila. Medium ne behtar dhaancha diya, par 32k cap par jawab hi nahi aaya aur corrected round scope se bhatak gaya. Kaam ka setting abhi **medium + bada cap (65536)** hai, par har draft asal code se jaanchna lazmi hai. Ek samay par ek hi Mercury call chali, parallel nahi.

## Final draft sthiti

Neeche ka module Mercury ke pehle dhaanche par **Muse splice-sudhaara** hai, Mercury ka seedha apply-ready code nahi. Asal pipeline apply nahi kiya gaya kyunki Phase 6 apply batch chal raha hai.

Sudhaar: IST month, date precedence, invalid month/date unknown, structured song/long pehchan, status + generation_status, duplicate id dedupe, slot identity, global special hisaab, over-target, deterministic idempotent planning posts, injected `created`, `month_key`, checklist, metrics `None`, `publishing_permission=False`, exact flag `LONG_VIDEO_PLANNER_ENABLED=true`, malformed fail-closed.

## `pipeline/long_video_planner.py` draft

```python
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
REGULAR_PER_CHANNEL = 4
SPECIAL_TOTAL = 4
TOTAL_SLOTS = 16
FLAG = "LONG_VIDEO_PLANNER_ENABLED"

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


def _clean(value):
    return value.strip().lower() if isinstance(value, str) else ""


def _env(env):
    if env is None:
        return os.environ
    return env if isinstance(env, Mapping) else None


def _enabled(env):
    env = _env(env)
    return bool(env is not None and env.get(FLAG) == "true")


def _coerce_now(now):
    """Return aware IST datetime, or None for naive/malformed input."""
    if now is None:
        return datetime.now(IST)
    if isinstance(now, bool):
        return None
    if isinstance(now, datetime):
        if now.tzinfo is None or now.tzinfo.utcoffset(now) is None:
            return None
        return now.astimezone(IST)
    if isinstance(now, date):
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
        return parsed.astimezone(IST)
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
        return value.astimezone(IST).date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        try:
            return date.fromisoformat(text)
        except ValueError:
            return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.tzinfo.utcoffset(parsed) is None:
        return None
    return parsed.astimezone(IST).date()


def _item_month(item):
    """One month only, by fixed precedence.

    month_key -> scheduleDate -> requested_at -> created.
    If a higher-precedence field is present but invalid, the month is
    unknown; a lower field must not silently fill the target month.
    """
    if "month_key" in item and item.get("month_key") not in (None, ""):
        return _parse_month_key(item.get("month_key"))
    for field in ("scheduleDate", "requested_at", "created"):
        value = item.get(field)
        if value in (None, ""):
            continue
        parsed = _parse_date_value(value)
        return parsed.strftime("%Y-%m") if parsed else None
    return None


def _structured_values(item):
    return {
        _clean(item.get(field))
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
        _clean(item.get(field))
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
        value = item.get(field)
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
    seen_ids = set()
    for list_name in ("posts", "generation_jobs", "generationQueue", "weekly_queue"):
        values = state.get(list_name)
        if not isinstance(values, list):
            continue
        for item in values:
            if not isinstance(item, Mapping):
                continue
            item_id = item.get("id")
            if item_id is not None and not isinstance(item_id, bool):
                key = str(item_id)
                if key in seen_ids:
                    continue
                seen_ids.add(key)
            yield item


def _special_assignment(month_key):
    """Deterministic suggestion for *new* special slots only."""
    year, month = map(int, month_key.split("-"))
    base = (year * 12 + month) % len(CHANNELS)
    return {
        index: CHANNELS[(base + index - 1) % len(CHANNELS)]
        for index in range(1, SPECIAL_TOTAL + 1)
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
        "total_slots": TOTAL_SLOTS,
        "total_existing": 0,
        "total_missing": TOTAL_SLOTS,
        "special_existing": 0,
        "special_missing": SPECIAL_TOTAL,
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

    month_key = now_dt.strftime("%Y-%m")
    assignment = _special_assignment(month_key)
    channels = {
        channel: {
            "regular_target": REGULAR_PER_CHANNEL,
            "assigned_special": sum(1 for ch in assignment.values() if ch == channel),
            "existing_regular": 0,
            "existing_special": 0,
            "unknown_month": 0,
            "all_time_long": 0,
            "over_regular": 0,
            "over_special_assigned": 0,
            "missing_regular": REGULAR_PER_CHANNEL,
            "missing_special_assigned": 0,
            "slots": [],
        }
        for channel in CHANNELS
    }
    occupied = {channel: {"regular": set(), "special": set()} for channel in CHANNELS}
    unslotted = {channel: {"regular": [], "special": []} for channel in CHANNELS}

    for item in _iter_items(state):
        channel = _clean(item.get("channel"))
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
        slot_type = "special" if _is_special(item) else "regular"
        channels[channel][f"existing_{slot_type}"] += 1
        identity = _slot_identity(item)
        if (
            identity
            and identity["month_key"] == month_key
            and identity["channel"] == channel
            and identity["type"] == slot_type
            and 1 <= identity["index"] <= (
                REGULAR_PER_CHANNEL if slot_type == "regular" else SPECIAL_TOTAL
            )
        ):
            occupied[channel][slot_type].add(identity["index"])
        else:
            unslotted[channel][slot_type].append(item)

    # Existing work without slot identity fills the first free slots.
    for channel in CHANNELS:
        for slot_type in ("regular", "special"):
            limit = REGULAR_PER_CHANNEL if slot_type == "regular" else SPECIAL_TOTAL
            for _item in unslotted[channel][slot_type]:
                for index in range(1, limit + 1):
                    if index not in occupied[channel][slot_type]:
                        occupied[channel][slot_type].add(index)
                        break

    special_existing = sum(channels[ch]["existing_special"] for ch in CHANNELS)
    special_missing_global = max(0, SPECIAL_TOTAL - special_existing)

    # New special slots are suggested only up to the global shortage.
    # Existing special work on an unassigned channel still counts.
    suggested_special = []
    for index in range(1, SPECIAL_TOTAL + 1):
        if len(suggested_special) >= special_missing_global:
            break
        channel = assignment[index]
        if index not in occupied[channel]["special"]:
            suggested_special.append((index, channel))
    # If suggested identities were occupied by mismatched existing work,
    # use the next free deterministic identities/channels.
    if len(suggested_special) < special_missing_global:
        used = {index for index, _channel in suggested_special}
        for index in range(1, SPECIAL_TOTAL + 1):
            if len(suggested_special) >= special_missing_global:
                break
            if index in used:
                continue
            for channel in CHANNELS:
                if index not in occupied[channel]["special"]:
                    suggested_special.append((index, channel))
                    used.add(index)
                    break

    total_missing = special_missing_global
    for channel in CHANNELS:
        data = channels[channel]
        data["missing_regular"] = max(
            0, REGULAR_PER_CHANNEL - data["existing_regular"]
        )
        data["over_regular"] = max(
            0, data["existing_regular"] - REGULAR_PER_CHANNEL
        )
        data["missing_special_assigned"] = sum(
            1 for _index, ch in suggested_special if ch == channel
        )
        data["over_special_assigned"] = max(
            0, data["existing_special"] - data["assigned_special"]
        )
        total_missing += data["missing_regular"]

        for index in range(1, REGULAR_PER_CHANNEL + 1):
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
        "total_slots": TOTAL_SLOTS,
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
    posts = state.get("posts")
    if posts is None:
        posts = []
        state["posts"] = posts
    if not isinstance(posts, list):
        return {"applied": False, "reason": "malformed_posts", "added": []}

    existing_ids = {
        str(item.get("id"))
        for item in _iter_items(state)
        if item.get("id") is not None and not isinstance(item.get("id"), bool)
    }
    added = []
    for channel in CHANNELS:
        for slot in plan["channels"][channel]["slots"]:
            if slot["status"] != "missing" or slot["slot_id"] in existing_ids:
                continue
            posts.append(_planning_post(slot, plan["month_key"], now_dt))
            existing_ids.add(slot["slot_id"])
            added.append(slot["slot_id"])
    return {
        "applied": bool(added),
        "reason": "ok" if added else "already_complete",
        "added": added,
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
        f"Special: {plan['special_existing']}/{SPECIAL_TOTAL}; "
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

## `pipeline/tests/test_long_video_planner.py` draft

```python
import os
import socket
import unittest
from datetime import datetime, timezone
from types import MappingProxyType
from unittest import mock

from long_video_planner import (
    IST,
    apply_monthly_long_plan,
    monthly_long_plan,
    monthly_long_report,
)


class LongVideoPlannerTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 15, 12, 0, tzinfo=IST)
        self.env = {"LONG_VIDEO_PLANNER_ENABLED": "true"}

    def test_empty_month_sixteen_missing_and_apply_idempotent(self):
        state = {"posts": [], "generation_jobs": []}
        plan = monthly_long_plan(state, now=self.now, env=self.env)
        self.assertEqual(plan["total_missing"], 16)
        self.assertEqual(plan["special_missing"], 4)
        result = apply_monthly_long_plan(state, now=self.now, env=self.env)
        self.assertEqual(len(result["added"]), 16)
        self.assertEqual(len(state["posts"]), 16)
        again = apply_monthly_long_plan(state, now=self.now, env=self.env)
        self.assertEqual(again["added"], [])
        self.assertEqual(len(state["posts"]), 16)
        post = state["posts"][0]
        self.assertEqual(post["month_key"], "2026-12")
        self.assertEqual(post["created"], self.now.isoformat())
        self.assertIsNone(post["scheduleDate"])
        self.assertEqual(post["thumbnail_options_required"], 3)
        self.assertFalse(post["publishing_permission"])
        self.assertIsNone(post["views"])

    def test_month_only_unknown_and_date_precedence(self):
        state = {"posts": [
            {"id": "old", "channel": "snap", "format": "long",
             "status": "POSTED", "scheduleDate": "2026-11-10"},
            {"id": "current", "channel": "snap", "format": "long",
             "status": "READY", "month_key": "2026-12",
             "scheduleDate": "2026-11-10"},
            {"id": "bad-first", "channel": "snap", "format": "long",
             "status": "READY", "scheduleDate": "bad",
             "created": "2026-12-01"},
            {"id": "invalid-month", "channel": "snap", "format": "long",
             "status": "READY", "month_key": "2026-13",
             "created": "2026-12-01"},
        ]}
        plan = monthly_long_plan(state, now=self.now, env=self.env)
        snap = plan["channels"]["snap"]
        self.assertEqual(snap["existing_regular"], 1)
        self.assertEqual(snap["unknown_month"], 2)
        self.assertEqual(snap["all_time_long"], 4)

    def test_duplicate_inactive_and_structured_detection(self):
        state = {"posts": [
            {"id": "dup", "channel": "snap", "format": "long",
             "status": "READY", "scheduleDate": "2026-12-02"},
            {"id": "dup", "channel": "snap", "format": "long",
             "status": "READY", "scheduleDate": "2026-12-03"},
            {"id": "failed", "channel": "snap", "format": "long",
             "status": "READY", "generation_status": "failed",
             "scheduleDate": "2026-12-04"},
            {"id": "title-song", "channel": "snap", "format": "short",
             "title": "song longer", "status": "READY",
             "scheduleDate": "2026-12-05"},
        ], "generation_jobs": []}
        plan = monthly_long_plan(state, now=self.now, env=self.env)
        self.assertEqual(plan["channels"]["snap"]["existing_regular"], 1)
        self.assertEqual(plan["special_existing"], 0)

    def test_song_special_global_mismatch_and_over_target(self):
        posts = [
            {"id": f"song-{i}", "channel": "snap", "format": "long",
             "generation_kind": "song_master", "status": "queued",
             "requested_at": f"2026-12-{i:02d}"}
            for i in range(1, 5)
        ] + [
            {"id": f"reg-{i}", "channel": "editing", "format": "long",
             "status": "READY", "scheduleDate": "2026-12-10"}
            for i in range(6)
        ]
        plan = monthly_long_plan({"posts": posts}, now=self.now, env=self.env)
        self.assertEqual(plan["special_existing"], 4)
        self.assertEqual(plan["special_missing"], 0)
        self.assertEqual(plan["channels"]["editing"]["over_regular"], 2)
        self.assertEqual(plan["channels"]["editing"]["missing_regular"], 0)

    def test_slot_identity_reconciled(self):
        state = {"posts": [{
            "id": "long-plan-2026-12-snap-regular-4",
            "channel": "snap", "format": "long", "status": "IDEA",
            "month_key": "2026-12",
        }]}
        plan = monthly_long_plan(state, now=self.now, env=self.env)
        slots = {
            slot["index"]: slot["status"]
            for slot in plan["channels"]["snap"]["slots"]
            if slot["type"] == "regular"
        }
        self.assertEqual(slots[4], "filled")
        self.assertEqual(slots[1], "missing")

    def test_flag_env_and_malformed_fail_closed(self):
        state = {"posts": []}
        self.assertEqual(
            apply_monthly_long_plan(state, now=self.now, env={})["reason"],
            "flag_off",
        )
        with mock.patch.dict(os.environ, {"LONG_VIDEO_PLANNER_ENABLED": "true"}):
            self.assertTrue(monthly_long_plan(state, now=self.now)["enabled"])
        self.assertEqual(
            monthly_long_plan(state, now=datetime(2026, 12, 15))["error"],
            "malformed_or_naive_now",
        )
        self.assertEqual(
            monthly_long_plan([], now=self.now, env=self.env)["error"],
            "malformed_state",
        )
        self.assertEqual(
            apply_monthly_long_plan(
                MappingProxyType({"posts": []}), now=self.now, env=self.env
            )["reason"],
            "malformed_state",
        )

    def test_ist_boundary_and_february(self):
        plan = monthly_long_plan(
            {"posts": []},
            now=datetime(2026, 12, 31, 18, 30, tzinfo=timezone.utc),
            env=self.env,
        )
        self.assertEqual(plan["month_key"], "2027-01")
        feb = monthly_long_plan(
            {"posts": []},
            now=datetime(2024, 2, 15, tzinfo=IST),
            env=self.env,
        )
        due = [
            slot["planning_due_date"]
            for slot in feb["channels"]["snap"]["slots"]
            if slot["type"] == "regular" and slot["index"] == 4
        ]
        self.assertEqual(due, ["2024-02-28"])

    def test_report_env_and_network_zero(self):
        with mock.patch.object(socket, "socket", side_effect=AssertionError):
            report = monthly_long_report(
                {"posts": []}, now=self.now, env=self.env
            )
        self.assertIn("Enabled: True", report)
        self.assertIn("2026-12", report)


if __name__ == "__main__":
    unittest.main()
```

## Jaanch

- Isolated `/tmp` copy par `py_compile` PASS.
- Final tests **8/8 PASS**, network-zero socket guard ke saath.
- Extra probes PASS: past-month apply 16 phir 0, exact flag ke alawa sab `flag_off`, malformed posts par mutation nahi, posts/generation_jobs duplicate id ek baar, ek special mismatch par global missing 3 aur kul missing 15.
- Asal pipeline, app, nightly, Supabase ya live data par apply/test nahi hua.

## Apply-ready hai ya nahi

**Draft ke roop mein haan, sharton ke saath. Seedha apply-ready nahi.**

Apply lane mein lazmi:
1. Phase 6 batch ke baad asal files dobara padh kar splice; module aur test pipeline mein rakho.
2. `nightly_run.py` mein `weekly_queue.apply_weekly_plan` ke baad, generation/posting se pehle planner call jodo; flag default OFF rakho. Exact nightly anchor apply samay verify karo.
3. `channel_manifest.MANIFEST["weekly"]` ke saath monthly target ka ek sach tay karo; weekly 20+1 aur monthly 16 ka sambandh owner se pakka karo.
4. `app.js` `LONG_PLAN` aur all-time long ginati ko month-scoped report se badlo. `_cleanPost` abhi planner fields gira sakta hai, status ko `IDEA`, rights ko `yellow`, metrics `None` ko `0`, `scheduleDate=None` ko khaali string bana sakta hai; whitelist/preserve patch aur `deploy/app.js` dohrana lazmi hai.
5. Supabase sync/rebase mein planner fields aur `month_key` preserve hon, ye verify karo; abhi NOT VERIFIED hai.
6. Owner faisla: weekly song long monthly special mein gina jaye ya alag; 4 special kis channel ko milein; topic pools/research acceptance ka raasta.
7. Poori Python/JS suite, browser dashboard jaanch, laptop copy/tests/commit, Rishabh push, exact-SHA CI.

## Rollback

Flag OFF karte hi naye planning posts band. Code call hata kar module/test revert karo. Pehle se bane planning posts apne aap delete mat karo; owner dekh kar hataye, kyunki unmein topic/rights ka kaam jud sakta hai.

## NOT VERIFIED

- Weekly song = monthly special niyam owner-approved nahi hai.
- Special channel assignment deterministic sujhaav hai, owner approval nahi.
- App/Supabase planner fields preserve karenge ya nahi, apply lane mein verify karna hai.
- Asal topic, script, shoot/screen-record, editing, thumbnail 3 option, SEO, pin comment aur retention loop is planner se nahi bante; ye sirf slot/checklist banata hai.
- Kuch post/upload/schedule/deploy/push/network/secrets/migration nahi hua. Posting taale band hain.

## Agla gap

Phase 6 apply ke baad is planner ka apply lane, ya agla untouched gap. Legacy archive nahi chhua gaya.
