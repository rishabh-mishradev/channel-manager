# human_ratio.py
"""
#24 Human ratio tracker — channel poora AI/faceless na lage.

Har post par nishan: face (Rishabh camera par), own_voice (uski
awaaz), own_work (uska asal kaam/demo/edit), ai_only.
Target brand_bible se (default 30% human chhua hua post, rolling
14 din). Kam ho toh agla slot human wala pakka — hisaab code kare,
yaad par na chhode.
"""
import datetime
import json
import math
import os
import tempfile
from fractions import Fraction

from brand_bible import channel_brand

HUMAN_KINDS = ("face", "own_voice", "own_work")
ALL_KINDS = HUMAN_KINDS + ("ai_only",)
_VALID_CHANNELS = ("snap", "ramtech", "editing")
_MAX_ENTRIES = 10000
_MAX_DAYS = 366
_MAX_LOG_SIZE = 5 * 1024 * 1024
_MAX_TITLE_LEN = 200


def _day(d):
    if isinstance(d, datetime.datetime):
        return d.date()
    if isinstance(d, datetime.date):
        return d
    if isinstance(d, str):
        if len(d) != 10:
            raise ValueError("date sirf YYYY-MM-DD format mein honi chahiye")
        try:
            return datetime.date.fromisoformat(d)
        except ValueError:
            raise ValueError("date invalid calendar date hai")
    raise ValueError("date date/datetime ya YYYY-MM-DD string honi chahiye")


def _ensure_channel(channel):
    if type(channel) is not str or channel not in _VALID_CHANNELS:
        raise ValueError("channel galat hai — sirf snap/ramtech/editing chalega")
    return channel


def _ensure_days(days):
    if isinstance(days, bool) or type(days) is not int:
        raise ValueError("days sirf int hona chahiye")
    if not 1 <= days <= _MAX_DAYS:
        raise ValueError(f"days 1 se {_MAX_DAYS} ke beech hona chahiye")
    return days


def _ensure_entries(entries):
    if not isinstance(entries, (list, tuple)):
        raise ValueError("entries list/tuple honi chahiye")
    if len(entries) > _MAX_ENTRIES:
        raise ValueError(f"entries {_MAX_ENTRIES} se zyada nahi ho sakti")
    return list(entries)


def _ensure_kinds(kinds):
    if not isinstance(kinds, (list, tuple)):
        raise ValueError("kinds list/tuple hona chahiye")
    if len(kinds) == 0:
        raise ValueError("kinds khaali nahi ho sakta")
    clean = []
    for k in kinds:
        if type(k) is not str or k not in ALL_KINDS:
            raise ValueError(f"kind galat hai: {k!r}")
        if k not in clean:
            clean.append(k)
    if "ai_only" in clean and any(k != "ai_only" for k in clean):
        raise ValueError("ai_only dusre kinds ke saath nahi ho sakta")
    return clean


def _ensure_entry(entry):
    if not isinstance(entry, dict):
        raise ValueError("entry dict honi chahiye")
    channel = entry.get("channel")
    if channel is None:
        raise ValueError("entry mein channel missing hai")
    _ensure_channel(channel)
    date = entry.get("date")
    if date is None:
        raise ValueError("entry mein date missing hai")
    e_day = _day(date)
    kinds = entry.get("kinds")
    if kinds is None:
        raise ValueError("entry mein kinds missing hai")
    clean_kinds = _ensure_kinds(kinds)
    title = entry.get("title", "")
    if title is None:
        title = ""
    if type(title) is not str:
        raise ValueError("title string hona chahiye")
    if len(title) > _MAX_TITLE_LEN:
        raise ValueError(f"title {_MAX_TITLE_LEN} akshar se zyada nahi ho sakta")
    if any(ord(ch) < 32 for ch in title):
        raise ValueError("title mein control characters nahi ho sakte")
    return {"channel": channel, "date": e_day, "kinds": clean_kinds, "title": title}


def _ensure_today(today):
    if today is None:
        return datetime.date.today()
    return _day(today)


def _ensure_target(target):
    if isinstance(target, bool) or not isinstance(target, (int, float)):
        raise ValueError("target finite number hona chahiye")
    if not math.isfinite(target):
        raise ValueError("target finite hona chahiye")
    if not 0 < target <= 1:
        raise ValueError("target 0 se bada aur 1 se chhota ya barabar hona chahiye")
    return float(target)


def _dedup_entries(entries):
    """Return list of entries with canonical duplicates removed.

    Canonical identity: (channel, date, title, frozenset(kinds)).
    """
    seen = set()
    result = []
    for e in entries:
        key = (e["channel"], e["date"], e["title"], frozenset(e["kinds"]))
        if key not in seen:
            seen.add(key)
            result.append(e)
    return result


def _compute_need(human_count, post_count, target):
    """Return minimal non-negative integer need or None if impossible."""
    if post_count == 0:
        # Khaali window: pehla post human ho tabhi ratio banta hai —
        # next_slot_must_be_human ke saath needed=0 virodh tha.
        return 1
    target_frac = Fraction(str(target))
    if target_frac == 1:
        if human_count >= post_count:
            return 0
        return None
    # Solve (H + n) / (P + n) >= T
    # n >= (T*P - H) / (1 - T)
    numerator = target_frac * post_count - human_count
    if numerator <= 0:
        return 0
    denominator = 1 - target_frac
    need_frac = numerator / denominator
    # ceil of Fraction
    need = (need_frac.numerator + need_frac.denominator - 1) // need_frac.denominator
    return need


def ratio(entries, channel, days=14, today=None):
    """entries: [{channel,date,kinds:[...]}] -> rolling ratio report."""
    _ensure_channel(channel)
    delta = _ensure_days(days)
    today_d = _ensure_today(today)
    start = today_d - datetime.timedelta(days=delta - 1)
    raw_entries = _ensure_entries(entries)

    cleaned_all = []
    for e in raw_entries:
        cleaned = _ensure_entry(e)
        if cleaned["channel"] == channel and cleaned["date"] > today_d:
            raise ValueError("future date entry nahi ho sakti")
        cleaned_all.append(cleaned)

    mine = [e for e in cleaned_all
            if e["channel"] == channel and start <= e["date"] <= today_d]
    mine = _dedup_entries(mine)

    human = [e for e in mine if any(k in HUMAN_KINDS for k in e["kinds"])]
    target = _ensure_target(channel_brand(channel).get("human_target_ratio", 0.3))
    r = len(human) / len(mine) if mine else 0.0

    need = _compute_need(len(human), len(mine), target)

    if not mine:
        note = "data nahi — pehla post human wala rakho"
    elif need is None:
        note = "target is window mein poora nahi ho sakta — human posts badhao ya target kam karo"
    elif r >= target:
        note = "theek hai"
    else:
        note = f"ratio kam hai — agle {need} post face/own-voice/own-work wale rakho"

    return {"channel": channel, "days": delta, "posts": len(mine),
            "human_posts": len(human), "ratio": round(r, 3), "target": target,
            "ok": bool(mine) and r >= target,
            "next_slot_must_be_human": (not mine) or r < target,
            "human_posts_needed": need,
            "note": note}


class HumanLog:
    def __init__(self, path):
        self.path = path
        self._load()

    def _load(self):
        if not os.path.exists(self.path):
            self.entries = []
            return

        if os.path.islink(self.path):
            raise ValueError("log file symlink nahi ho sakti")

        if not os.path.isfile(self.path):
            raise ValueError("path ek file hona chahiye")

        size = os.path.getsize(self.path)
        if size > _MAX_LOG_SIZE:
            raise ValueError("log file bahut badi hai")

        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, UnicodeDecodeError, OSError):
            raise ValueError("log file corrupt hai")

        if not isinstance(data, list):
            raise ValueError("log file list honi chahiye")
        if len(data) > _MAX_ENTRIES:
            raise ValueError("log mein bahut zyada entries hain")

        cleaned = []
        for e in data:
            cleaned.append(_ensure_entry(e))
        self.entries = cleaned

    def add(self, channel, kinds, date=None, title=""):
        _ensure_channel(channel)
        clean_kinds = _ensure_kinds(kinds)
        if date is None:
            e_day = datetime.date.today()
        else:
            e_day = _day(date)
        if e_day > datetime.date.today():
            raise ValueError("future date add nahi ho sakti")

        if title is None:
            title = ""
        if type(title) is not str:
            raise ValueError("title string hona chahiye")
        if len(title) > _MAX_TITLE_LEN:
            raise ValueError(f"title {_MAX_TITLE_LEN} akshar se zyada nahi ho sakta")
        if any(ord(ch) < 32 for ch in title):
            raise ValueError("title mein control characters nahi ho sakte")

        title_str = str(title)

        # Duplicate check: kinds order doesn't matter.
        for existing in self.entries:
            if (existing["channel"] == channel
                    and existing["date"] == e_day
                    and existing["title"] == title_str
                    and frozenset(existing["kinds"]) == frozenset(clean_kinds)):
                raise ValueError("duplicate entry add nahi ho sakti")

        new_entry = {
            "channel": channel,
            "date": e_day,
            "kinds": list(clean_kinds),
            "title": title_str,
        }
        new_entries = self.entries + [new_entry]

        # Ensure parent directory exists before attempting write.
        parent = os.path.dirname(os.path.abspath(self.path))
        if not os.path.isdir(parent):
            raise ValueError("parent directory maujood nahi hai")

        serializable = [{
            "channel": x["channel"],
            "date": x["date"].isoformat(),
            "kinds": list(x["kinds"]),
            "title": x["title"],
        } for x in new_entries]

        fd, tmp_path = tempfile.mkstemp(dir=parent, prefix=".human_log_", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(serializable, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, self.path)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass  # C49:CLEANUP
            raise

        # Only update memory after successful disk write.
        self.entries = new_entries

        return {
            "channel": channel,
            "kinds": list(clean_kinds),
            "title": title_str,
            "date": e_day.isoformat(),
        }

    def report(self, channel, days=14, today=None):
        return ratio(self.entries, channel, days, today)
