# Mercury draft — human_ratio hardening (15 Dec 2026)

**Status:** draft save hai, asal pipeline apply **nahi** kiya. Posting taale band, kuch post/deploy/push/network/secrets/migration nahi.

## Gap (asal code par probe se sabit)

`pipeline/human_ratio.py` pehle se kuch hardened tha (channel/days/kinds/title/target/log validation), par ye chook bachi thi:

1. **Duplicate ginati se jhootha pass:** `ratio()` ek hi entry baar-baar ginta tha. Ek `face` entry x10 + 1 `ai_only` => posts 11, ratio 0.909, `ok=True`. Ek human post copy karke 30% target jhootha pass ho jata tha. `HumanLog.add` exact duplicate rokta tha, par state se aaye duplicate `ratio()` nahi rokta tha.
2. **Kinds-order duplicate:** `add(["face","own_voice"])` ke baad `add(["own_voice","face"])` same date/title dusri entry ban jati thi.
3. **Save-fail par memory-disk alag:** `add()` pehle `self.entries` badalta tha, phir disk likhta tha. Save fail (path directory) par exception aaya par nayi entry memory mein reh gayi — disk par gayi hi nahi, retry par duplicate bhi lagta.
4. **Need cap jhooth:** `human_posts_needed` 51 par cap tha. 1000 `ai_only`, target 0.3 par asal need 429 hai, report 51 bolta tha aur note bhi "agle 51 post" kehta tha.
5. **Future entry chup gayab:** sirf future-dated face entry par posts 0, note "data nahi" — galat data dikhta hi nahi tha.

## Mercury rounds (low, max 65536, ek-ek call)

- Round 1: 13,409 token. Module probe sab pass (dup posts 2, need 429, future ValueError, kinds-order dup blocked, save-fail rollback entries 1), test 20/21. Chook: dusre channel ki future entry bhi report gira deti thi; ek test galat tha (add duplicate rokta hai, test dusra add kar raha tha).
- Corrected round: 21,413 token. Future ValueError sirf mange gaye channel par; test file mein haath se duplicate likh kar load-report jaanch. Kul **34,822 token**.

## Sudhaar (draft mein)

- `ratio()` canonical duplicate ek hi ginta hai: pehchan (channel, date, title, kinds-set). Alag title ya alag kinds-set = alag post (maujooda test wala same-date own_voice + face dono ginte hain).
- `human_posts_needed` exact Fraction hisaab, cap nahi. target=1 aur posts>human ho toh `None` + note mein saaf ki is window mein target poora nahi ho sakta.
- Mange gaye channel ki future entry par `ValueError`; dusre channel ki entry ignore, malformed par fail-closed pehle jaisa. Window se purani entry pehle ki tarah bahar.
- `HumanLog.add` kinds-order duplicate bhi rokta hai; disk likhne ke baad hi memory badalti hai, save-fail par `self.entries` pehle jaisi.
- API aur return key same; baaki validation jaisi thi waisi.

## Test (offline asal run, /tmp overlay, network-zero)

- Naya hardening test **22/22 PASS**.
- Overlay (poori pipeline copy + draft module): hardening + master_checklist + checklist_ops **45/45 PASS**; batch5 script **36/36 PASS**.
- Probe: duplicate x10 ab posts 2 ratio 0.5; need 429; future ValueError; dusre channel future ignore posts 0; kinds-order dup blocked; save-fail entries rollback.

## Behaviour badlav owner ko batana hai

- Duplicate entry ab ek hi ginegi — purana ratio gir sakta hai agar state mein duplicate bhare hain (wahi sach hai).
- Mange gaye channel ki future entry par report error degi, chup nahi rahegi.
- `human_posts_needed` ab asal bada number dikhayega (51 cap gaya); target=1 par `None` aayega.

## Apply-ready

Haan, draft ke roop mein — shart: asal file dobara padh kar poori replacement splice, nayi test file `pipeline/tests/` mein, poori suite Windows laptop samet, phir laptop copy/commit/push/CI. Live human-log data par ratio **NOT VERIFIED**.

**Agla gap:** apply lane (pichle saare draft), ya agla untouched gap (growth_pack / channel_formats / brand_bible hardening).

## Draft module — pipeline/human_ratio.py (poori replacement)

```python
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
        return 0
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
                pass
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
```

## Draft test — pipeline/tests/test_human_ratio_hardening_15dec.py

```python
# test_human_ratio_hardening_15dec.py
import datetime
import json
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

from human_ratio import HumanLog, ratio, HUMAN_KINDS, ALL_KINDS


class TestRatioDedup(unittest.TestCase):
    def setUp(self):
        self.today = datetime.date(2026, 12, 15)
        self.channel = "snap"

    def test_ratio_deduplicates_identical_entries(self):
        # 10 copies of same face entry + 1 ai_only
        entries = []
        face_entry = {
            "channel": self.channel,
            "date": "2026-12-14",
            "kinds": ["face"],
            "title": "same",
        }
        for _ in range(10):
            entries.append(face_entry)
        entries.append({
            "channel": self.channel,
            "date": "2026-12-14",
            "kinds": ["ai_only"],
            "title": "ai",
        })
        result = ratio(entries, self.channel, today=self.today)
        self.assertEqual(result["posts"], 2)
        self.assertEqual(result["human_posts"], 1)
        self.assertEqual(result["ratio"], 0.5)
        self.assertTrue(result["ok"])

    def test_ratio_kinds_order_duplicate_counts_once(self):
        entries = [
            {"channel": self.channel, "date": "2026-12-14",
             "kinds": ["face", "own_voice"], "title": "post"},
            {"channel": self.channel, "date": "2026-12-14",
             "kinds": ["own_voice", "face"], "title": "post"},
        ]
        result = ratio(entries, self.channel, today=self.today)
        self.assertEqual(result["posts"], 1)
        self.assertEqual(result["human_posts"], 1)

    def test_ratio_different_kinds_sets_are_separate(self):
        entries = [
            {"channel": self.channel, "date": "2026-12-14",
             "kinds": ["own_voice"], "title": ""},
            {"channel": self.channel, "date": "2026-12-14",
             "kinds": ["face"], "title": ""},
        ]
        result = ratio(entries, self.channel, today=self.today)
        self.assertEqual(result["posts"], 2)
        self.assertEqual(result["human_posts"], 2)


class TestHumanLogAdd(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.log_path = os.path.join(self.temp_dir, "log.json")
        self.log = HumanLog(self.log_path)
        self.channel = "ramtech"
        self.date = "2026-12-13"  # fixed past date

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_add_rejects_kinds_order_duplicate(self):
        self.log.add(self.channel, ["face", "own_voice"], date=self.date, title="x")
        with self.assertRaises(ValueError):
            self.log.add(self.channel, ["own_voice", "face"], date=self.date, title="x")

    def test_add_exact_duplicate_still_rejected(self):
        self.log.add(self.channel, ["face"], date=self.date, title="x")
        with self.assertRaises(ValueError):
            self.log.add(self.channel, ["face"], date=self.date, title="x")

    def test_add_rollback_on_save_failure(self):
        # Add one valid entry first
        self.log.add(self.channel, ["face"], date=self.date, title="first")
        original_entries = list(self.log.entries)

        # Remove the parent directory to force write failure
        shutil.rmtree(self.temp_dir)
        with self.assertRaises(ValueError):
            self.log.add(self.channel, ["face"], date=self.date, title="second")

        # Memory must be unchanged
        self.assertEqual(self.log.entries, original_entries)

    def test_add_saves_to_disk_and_memory(self):
        self.log.add(self.channel, ["own_voice"], date=self.date, title="hello")
        with open(self.log_path, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["title"], "hello")
        self.assertEqual(len(self.log.entries), 1)


class TestNeedCalculation(unittest.TestCase):
    def setUp(self):
        self.today = datetime.date(2026, 12, 15)
        self.channel = "snap"

    def test_need_exact_no_cap(self):
        entries = [
            {"channel": self.channel, "date": "2026-12-14",
             "kinds": ["ai_only"], "title": f"ai{i}"}
            for i in range(1000)
        ]
        with patch("human_ratio.channel_brand", return_value={"human_target_ratio": 0.3}):
            result = ratio(entries, self.channel, today=self.today)
        self.assertEqual(result["human_posts_needed"], 429)
        self.assertIn("429", result["note"])

    def test_need_none_when_target_one_impossible(self):
        entries = [
            {"channel": self.channel, "date": "2026-12-14",
             "kinds": ["ai_only"], "title": "ai"}
        ]
        with patch("human_ratio.channel_brand", return_value={"human_target_ratio": 1.0}):
            result = ratio(entries, self.channel, today=self.today)
        self.assertIsNone(result["human_posts_needed"])
        self.assertIn("poora nahi ho sakta", result["note"])

    def test_need_zero_when_ratio_meets_target(self):
        entries = [
            {"channel": self.channel, "date": "2026-12-14",
             "kinds": ["face"], "title": "f"},
            {"channel": self.channel, "date": "2026-12-14",
             "kinds": ["ai_only"], "title": "a"},
        ]
        result = ratio(entries, self.channel, today=self.today)
        self.assertEqual(result["human_posts_needed"], 0)
        self.assertEqual(result["ok"], True)


class TestFutureAndWindow(unittest.TestCase):
    def setUp(self):
        self.today = datetime.date(2026, 12, 15)
        self.channel = "editing"

    def test_ratio_raises_on_future_date(self):
        entries = [
            {"channel": self.channel, "date": "2026-12-16",
             "kinds": ["face"], "title": "future"}
        ]
        with self.assertRaises(ValueError):
            ratio(entries, self.channel, today=self.today)

    def test_ratio_ignores_future_entries_from_other_channels(self):
        entries = [
            {"channel": "snap", "date": "2026-12-16",
             "kinds": ["face"], "title": "future-other"},
            {"channel": self.channel, "date": "2026-12-14",
             "kinds": ["face"], "title": "current"},
        ]
        result = ratio(entries, self.channel, today=self.today)
        self.assertEqual(result["posts"], 1)
        self.assertEqual(result["human_posts"], 1)

    def test_ratio_ignores_old_and_other_channel_entries(self):
        entries = [
            {"channel": self.channel, "date": "2026-11-01",
             "kinds": ["face"], "title": "old"},
            {"channel": "snap", "date": "2026-12-14",
             "kinds": ["face"], "title": "other"},
            {"channel": self.channel, "date": "2026-12-14",
             "kinds": ["face"], "title": "current"},
        ]
        result = ratio(entries, self.channel, today=self.today)
        self.assertEqual(result["posts"], 1)
        self.assertEqual(result["human_posts"], 1)


class TestRegressionValidations(unittest.TestCase):
    def setUp(self):
        self.today = datetime.date(2026, 12, 15)
        self.channel = "snap"

    def test_invalid_channel(self):
        with self.assertRaises(ValueError):
            ratio([], "invalid", today=self.today)

    def test_invalid_days(self):
        with self.assertRaises(ValueError):
            ratio([], self.channel, days=0, today=self.today)

    def test_invalid_kinds(self):
        entries = [{"channel": self.channel, "date": "2026-12-14",
                    "kinds": ["bogus"], "title": "x"}]
        with self.assertRaises(ValueError):
            ratio(entries, self.channel, today=self.today)

    def test_invalid_title_type(self):
        entries = [{"channel": self.channel, "date": "2026-12-14",
                    "kinds": ["face"], "title": 123}]
        with self.assertRaises(ValueError):
            ratio(entries, self.channel, today=self.today)

    def test_invalid_date_format(self):
        entries = [{"channel": self.channel, "date": "14-12-2026",
                    "kinds": ["face"], "title": "x"}]
        with self.assertRaises(ValueError):
            ratio(entries, self.channel, today=self.today)

    def test_invalid_target(self):
        with patch("human_ratio.channel_brand", return_value={"human_target_ratio": 0}):
            with self.assertRaises(ValueError):
                ratio([], self.channel, today=self.today)

    def test_humanlog_symlink_rejected(self):
        temp_dir = tempfile.mkdtemp()
        try:
            target = os.path.join(temp_dir, "target.json")
            link = os.path.join(temp_dir, "link.json")
            with open(target, "w") as f:
                json.dump([], f)
            os.symlink(target, link)
            with self.assertRaises(ValueError):
                HumanLog(link)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_humanlog_corrupt_rejected(self):
        temp_dir = tempfile.mkdtemp()
        try:
            path = os.path.join(temp_dir, "log.json")
            with open(path, "w") as f:
                f.write("{not json")
            with self.assertRaises(ValueError):
                HumanLog(path)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)


class TestHumanLogReport(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.log_path = os.path.join(self.temp_dir, "log.json")
        self.log = HumanLog(self.log_path)
        self.channel = "snap"
        self.today = datetime.date(2026, 12, 15)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_report_deduplicates_log_file_duplicates(self):
        # Manually write duplicate entries to the log file
        entries = [
            {"channel": self.channel, "date": "2026-12-13",
             "kinds": ["face"], "title": "same"},
            {"channel": self.channel, "date": "2026-12-13",
             "kinds": ["face"], "title": "same"},
        ]
        with open(self.log_path, "w", encoding="utf-8") as f:
            json.dump(entries, f)
        log = HumanLog(self.log_path)
        result = log.report(self.channel, today=self.today)
        self.assertEqual(result["posts"], 1)
        self.assertEqual(result["human_posts"], 1)


if __name__ == "__main__":
    unittest.main()
```
