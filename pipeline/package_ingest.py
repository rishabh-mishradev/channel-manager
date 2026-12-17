"""
pipeline/package_ingest.py
ChatGPT packages (FrameWala 1-16, SnapBakchod 01-18, RamTech 17 kits)
ko system-layak structured roop mein ingest karna (17 Dec 2026).

Sach pehle: packages scripts/plans hain, asal media nahi. Ye module
unhe Channel Manager ki maujooda queue (weekly_queue) ke job shape
mein badalta hai taaki system khud utha sake — naya parallel system
nahi banta, duplicate nahi banta.

Contract:
  - FLAG_NAME = "PACKAGE_INGEST_ENABLED"; sirf exact lowercase "true"
    par ingest/release chalega. Flag band = state bilkul untouched
    (proof path par koi asar nahi, ye side kaam hai).
  - Entry format (pipeline/packages/*.json, list of dict):
      package_id  : "framewala-01" jaisa sthir id (repeat-ingest rok)
      channel     : snap|snapbakchod|editing|framewala|ramtech|ramtechlabs
      kind        : shayari|comedy|song_master (snap),
                    reels (editing/ramtech)
      topic       : vishay (no-repeat ledger se takrayega)
      hook        : pehli hook line
      script      : asal script — str ya lines ki list
      caption     : post caption (<=500 akshar)
      tags        : tag list (<=30, har tag <=60 akshar)
      title       : optional; na ho toh hook se banta hai
      format / occupation / service / problem : optional, channel
                    ke hisaab se job mein aage jata hai
  - Validation fail-closed: bidi/control akshar, secret-jaisi string,
    di hui purani shayari ("Mohabbat ka khy kasur tha jalim..."),
    khaali/lamba field — entry reject, wajah summary mein.
  - No-repeat: topic weekly_queue.used_topic_keys(state) (posts/jobs
    + usedSeedTopics ledger) se exact ya near-duplicate (>=0.85
    jaccard) ho toh reject. Accepted topic usi ledger mein likhta
    hai (record_used_topics), package_id state["packageLedger"] mein.
  - Cadence: job agle cadence din par lagta hai (weekly_queue
    WEEKLY_CADENCE_DAYS — Snap shayari Som/Budh/Shukra, comedy
    Mangal/Guru/Ravi, song Shanivaar, FrameWala/RamTech Som-Shani).
    Aaj cadence din ho toh queued, warna waiting +
    scheduled_date; release_due_package_jobs() din aane par queued
    karta hai. Ek din mein ek channel/kind ka ek hi package job
    queue hota hai (roz kul 3 wali cadence tootti nahi) — baaki
    agle cadence dinon par bante hain.
  - Job shape weekly_queue._generate_job jaisa hi hai, farq:
    seed_placeholder=False (asal script hai), package_source=True,
    lines/hook_line/caption/tags saath. Generation runner use waisa
    hi uthayega jaisa manual job ko.
  - Posting se koi lena-dena nahi: ye sirf queue mein lagata hai,
    approve/post Rishabh ki haan bina kabhi nahi.
"""

import datetime
import json
import os
import re
import unicodedata
from collections.abc import Mapping

import weekly_queue

FLAG_NAME = "PACKAGE_INGEST_ENABLED"

_CHANNEL_ALIASES = {
    "snap": "snap", "snapbakchod": "snap",
    "editing": "editing", "framewala": "editing",
    "ramtech": "ramtech", "ramtechlabs": "ramtech",
}
_KINDS = {
    "snap": {"shayari", "comedy", "song_master"},
    "editing": {"reels"},
    "ramtech": {"reels"},
}
_REEL_KIND = {
    ("snap", "shayari"): ("reel", "shayari"),
    ("snap", "comedy"): ("reel", "bakchodi"),
    ("snap", "song_master"): ("song_reel", "song"),
    ("editing", "reels"): ("reel", "editing"),
    ("ramtech", "reels"): ("reel", "ramtech"),
}
_DAY_NAMES = ("somvaar", "mangalvaar", "budhvaar", "guruvaar",
              "shukravaar", "shanivaar", "ravivaar")
_IST_TZ = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

_LIMITS = {"topic": 200, "hook": 200, "caption": 500, "title": 150,
           "script": 4000, "line": 300}
_SECRET_RE = re.compile(
    r"(api[_-]?key|secret|password|passwd|bearer\s|sk-[a-z0-9]|"
    r"ghp_[a-z0-9]|xox[bap]-|-----begin)", re.IGNORECASE)
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,60}$")


def _has_bidi_or_control(s):
    for ch in s:
        if unicodedata.category(ch) in ("Cc", "Cf") and ch not in "\n\t":
            return True
    return False


def _clean(value, limit):
    """Saaf string ya None (type/lambai/bidi/secret par fail)."""
    if not isinstance(value, str):
        return None
    text = " ".join(value.strip().split())
    if not text or len(text) > limit:
        return None
    if _has_bidi_or_control(text) or _SECRET_RE.search(text):
        return None
    return text


def _script_lines(value):
    """Script str ya list -> saaf lines list ya None."""
    if isinstance(value, str):
        raw = [ln for ln in value.splitlines() if ln.strip()]
        if len(raw) <= 1 and value.strip():
            raw = [value.strip()]
    elif isinstance(value, list):
        raw = value
    else:
        return None
    if not raw or len(raw) > 40:
        return None
    lines = []
    total = 0
    for ln in raw:
        clean = _clean(ln, _LIMITS["line"])
        if clean is None:
            return None
        lines.append(clean)
        total += len(clean)
    if total > _LIMITS["script"]:
        return None
    return lines


def validate_package_entry(entry):
    """Ek entry jaancho. (clean_dict | None, [wajah...]) lautaao.

    Clean dict mein channel canonical (editing/ramtech/snap) hota hai.
    """
    errors = []
    if not isinstance(entry, Mapping):
        return None, ["entry dict nahi hai"]
    pid = entry.get("package_id")
    if not isinstance(pid, str) or not _ID_RE.match(pid.strip().lower()):
        errors.append("package_id galat hai (chhote akshar/ank/-/_ )")
        pid = None
    else:
        pid = pid.strip().lower()
    channel_raw = entry.get("channel")
    channel = _CHANNEL_ALIASES.get(
        channel_raw.strip().lower()) if isinstance(channel_raw, str) \
        else None
    if channel is None:
        errors.append(f"channel ajnabee hai: {channel_raw!r}")
    kind_raw = entry.get("kind")
    kind = kind_raw.strip().lower() if isinstance(kind_raw, str) else None
    if channel is not None and kind not in _KINDS[channel]:
        errors.append(f"kind {kind!r} channel {channel} ke liye nahi hai")
        kind = None
    topic = _clean(entry.get("topic"), _LIMITS["topic"])
    if topic is None:
        errors.append("topic khaali/lamba/asaaf hai")
    hook = _clean(entry.get("hook"), _LIMITS["hook"])
    if hook is None:
        errors.append("hook khaali/lamba/asaaf hai")
    caption = _clean(entry.get("caption"), _LIMITS["caption"])
    if caption is None:
        errors.append("caption khaali/lamba (>500)/asaaf hai")
    lines = _script_lines(entry.get("script"))
    if lines is None:
        errors.append("script khaali/lamba/asaaf hai")
    title = entry.get("title")
    if title is not None:
        title = _clean(title, _LIMITS["title"])
        if title is None:
            errors.append("title lamba/asaaf hai")
    tags_raw = entry.get("tags")
    tags = []
    if not isinstance(tags_raw, list) or not tags_raw \
            or len(tags_raw) > 30:
        errors.append("tags list khaali ya 30 se zyada hai")
    else:
        for tag in tags_raw:
            clean_tag = _clean(tag, 60)
            if clean_tag is None:
                errors.append(f"tag asaaf hai: {tag!r}")
                break
            tags.append(clean_tag.lstrip("#"))
    # Di hui purani shayari kabhi dobara nahi (used ho chuki hai).
    joined = " ".join(x for x in [topic, hook] + (lines or []) if x)
    if weekly_queue.GIVEN_SHAYARI_FIRST_LINE.lower() in joined.lower():
        errors.append("di hui purani shayari hai — repeat band hai")
    if errors:
        return None, errors
    clean = {
        "package_id": pid, "channel": channel, "kind": kind,
        "topic": topic, "hook": hook, "caption": caption,
        "lines": lines, "tags": tags,
        "title": title or hook[:_LIMITS["title"]],
    }
    for opt in ("format", "format_label", "occupation", "service",
                "problem"):
        val = _clean(entry.get(opt), 200)
        if val:
            clean[opt] = val
    if channel == "editing":
        clean.setdefault("visual_source", "ai_photo_edit_filter")
    if channel == "ramtech":
        # Jhootha client/result nahi — concept demo label saaf rahe.
        clean["visual_source"] = "concept_demo"
        clean["concept_label"] = "concept demo"
        clean["concept_only"] = True
    return clean, []


def _ist_today(now):
    if now is None:
        return datetime.datetime.now(_IST_TZ).date()
    if isinstance(now, datetime.datetime):
        if now.tzinfo is None:
            return now.date()
        return now.astimezone(_IST_TZ).date()
    if isinstance(now, datetime.date):
        return now
    return None


def _next_cadence_dates(channel, kind, start, count, taken):
    """start se aage ke cadence din, taken dates chhod kar."""
    days = weekly_queue.WEEKLY_CADENCE_DAYS[f"{channel}/{kind}"]
    out = []
    day = start
    while len(out) < count and (day - start).days < 370:
        if day.weekday() in days and day.isoformat() not in taken:
            out.append(day)
        day += datetime.timedelta(days=1)
    return out


def _existing_package_ids(state):
    ids = set()
    for list_name in ("posts", "generation_jobs"):
        lst = state.get(list_name)
        if isinstance(lst, list):
            for item in lst:
                if isinstance(item, Mapping):
                    pid = item.get("package_id")
                    if isinstance(pid, str):
                        ids.add(pid)
    ledger = state.get("packageLedger")
    if isinstance(ledger, list):
        for entry in ledger:
            if isinstance(entry, Mapping) \
                    and isinstance(entry.get("package_id"), str):
                ids.add(entry["package_id"])
    return ids


def _taken_dates(state, channel, kind):
    """Is channel/kind ke pehle se lage package job ki tareekhein —
    ek din ek hi, cadence tootti nahi."""
    taken = set()
    for list_name in ("posts", "generation_jobs"):
        lst = state.get(list_name)
        if not isinstance(lst, list):
            continue
        for item in lst:
            if not isinstance(item, Mapping):
                continue
            if item.get("package_source") is not True:
                continue
            if item.get("channel") != channel \
                    or item.get("kind") != kind:
                continue
            if item.get("generation_status") in (
                    "blocked", "failed", "error"):
                continue
            date = item.get("scheduled_date")
            if isinstance(date, str):
                taken.add(date)
    return taken


def ingest_packages(state, entries, env=None, now=None):
    """Entries ko queue jobs bana kar state['posts'] mein lagao.

    Summary dict lautaata hai: accepted/rejected ginati + har reject
    ki wajah. Flag band ya malformed input par state untouched.
    """
    summary = {"enabled": False, "accepted": 0, "rejected": []}
    _env = os.environ if env is None else env
    if not isinstance(_env, Mapping) or _env.get(FLAG_NAME) != "true":
        return summary
    summary["enabled"] = True
    if not isinstance(state, dict) or not isinstance(entries, list):
        summary["rejected"].append(
            {"package_id": None, "wajah": "state/entries malformed"})
        return summary
    today = _ist_today(now)
    if today is None:
        summary["rejected"].append(
            {"package_id": None, "wajah": "now malformed"})
        return summary
    posts = state.get("posts")
    if posts is None:
        posts = state["posts"] = []
    if not isinstance(posts, list):
        summary["rejected"].append(
            {"package_id": None, "wajah": "posts list nahi hai"})
        return summary

    used_keys = weekly_queue.used_topic_keys(state)
    known_ids = _existing_package_ids(state)
    accepted_jobs = []
    # Pehle validate + dedupe, phir cadence din baanto — taaki ek
    # batch ke andar bhi repeat na ghuse.
    clean_entries = []
    for entry in entries:
        clean, errors = validate_package_entry(entry)
        pid = entry.get("package_id") if isinstance(entry, Mapping) \
            else None
        if clean is None:
            summary["rejected"].append(
                {"package_id": pid, "wajah": "; ".join(errors)})
            continue
        if clean["package_id"] in known_ids:
            summary["rejected"].append(
                {"package_id": clean["package_id"],
                 "wajah": "package pehle se ingest hai (repeat band)"})
            continue
        topic_key = weekly_queue._topic_key(clean["topic"])
        if topic_key in used_keys or weekly_queue._is_near_duplicate(
                clean["topic"], used_keys):
            summary["rejected"].append(
                {"package_id": clean["package_id"],
                 "wajah": "topic pehle istemal ho chuka hai "
                          "(no-repeat ledger)"})
            continue
        known_ids.add(clean["package_id"])
        used_keys.add(topic_key)
        clean_entries.append(clean)

    by_bucket = {}
    for clean in clean_entries:
        by_bucket.setdefault((clean["channel"], clean["kind"]),
                             []).append(clean)
    for (channel, kind), bucket in by_bucket.items():
        taken = _taken_dates(state, channel, kind)
        dates = _next_cadence_dates(channel, kind, today,
                                    len(bucket), taken)
        for clean, date in zip(bucket, dates):
            generation_kind, reel_kind = _REEL_KIND[(channel, kind)]
            is_today = date == today
            job = {
                "id": f"pkg-{clean['package_id']}",
                "package_id": clean["package_id"],
                "package_source": True,
                "seed_placeholder": False,
                "title": clean["title"],
                "topic": clean["topic"],
                "used_topic_key": weekly_queue._topic_key(
                    clean["topic"]),
                "script": "\n".join(clean["lines"]),
                "lines": clean["lines"],
                "hook_line": clean["hook"],
                "caption": clean["caption"],
                "tags": clean["tags"],
                "channel": channel,
                "generation_kind": generation_kind,
                "reel_kind": reel_kind,
                "kind": kind,
                "requested_at": today.isoformat(),
                "scheduled_date": date.isoformat(),
                "scheduled_weekday": date.weekday(),
                "scheduled_day": _DAY_NAMES[date.weekday()],
                "week_key": f"{date.isocalendar()[0]}-W"
                            f"{date.isocalendar()[1]:02d}",
                "status": "queued" if is_today else "waiting",
                "generation_status": "queued" if is_today else "waiting",
                "derivatives": [],
            }
            if kind == "song_master":
                job["derivatives"] = ["song_teaser_ig", "song_long_yt"]
                job["outputs"] = ["song_long_yt", "song_teaser_ig"]
                job["destinations"] = ["youtube", "instagram"]
                if not is_today:
                    job["generation_status"] = "WAITING_FOR_LYRICS"
                    job["status"] = "WAITING_FOR_LYRICS"
            for opt in ("format", "format_label", "occupation",
                        "service", "problem", "visual_source",
                        "concept_label", "concept_only"):
                if opt in clean:
                    job[opt] = clean[opt]
            posts.append(job)
            accepted_jobs.append(job)

    if accepted_jobs:
        ledger = state.get("packageLedger")
        if not isinstance(ledger, list):
            ledger = state["packageLedger"] = []
        for job in accepted_jobs:
            ledger.append({
                "package_id": job["package_id"],
                "channel": job["channel"], "kind": job["kind"],
                "topic": job["topic"],
                "scheduled_date": job["scheduled_date"],
                "ingested_at": today.isoformat(),
            })
        if len(ledger) > 6000:
            del ledger[:-6000]
        weekly_queue.record_used_topics(
            state, accepted_jobs,
            datetime.datetime(today.year, today.month, today.day,
                              tzinfo=_IST_TZ))
    summary["accepted"] = len(accepted_jobs)
    summary["accepted_ids"] = [j["package_id"] for j in accepted_jobs]
    return summary


def release_due_package_jobs(state, env=None, now=None):
    """Din aa gaya ho toh waiting package job ko queued karo.

    Sirf package_source job, sirf scheduled_date <= aaj (IST).
    Song master WAITING_FOR_LYRICS par rehta hai jab tak lyrics
    asal mein na hon — package script hi lyrics hai, isiliye din
    aane par queued hota hai. Lautaata hai kitne release hue.
    """
    _env = os.environ if env is None else env
    if not isinstance(_env, Mapping) or _env.get(FLAG_NAME) != "true":
        return 0
    if not isinstance(state, dict):
        return 0
    today = _ist_today(now)
    if today is None:
        return 0
    released = 0
    for list_name in ("posts", "generation_jobs"):
        lst = state.get(list_name)
        if not isinstance(lst, list):
            continue
        for item in lst:
            if not isinstance(item, dict):
                continue
            if item.get("package_source") is not True:
                continue
            if item.get("generation_status") not in (
                    "waiting", "WAITING_FOR_LYRICS"):
                continue
            date = item.get("scheduled_date")
            if not isinstance(date, str) or date > today.isoformat():
                continue
            item["generation_status"] = "queued"
            item["status"] = "queued"
            released += 1
    return released


def load_package_files(directory):
    """pipeline/packages/*.json padho — har file entries ki list.

    Malformed file chup-chaap nahi nigalta: (entries, errors) deta
    hai taaki summary mein dikhe. Directory na ho toh khaali.
    """
    entries, errors = [], []
    if not isinstance(directory, str) or not os.path.isdir(directory):
        return entries, errors
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".json"):
            continue
        path = os.path.join(directory, name)
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{name}: {type(exc).__name__}")
            continue
        if isinstance(data, dict) and isinstance(
                data.get("entries"), list):
            data = data["entries"]
        if not isinstance(data, list):
            errors.append(f"{name}: list nahi hai")
            continue
        entries.extend(data)
    return entries, errors


def apply_package_ingest(state, env=None, now=None, directory=None):
    """Nightly anchor: files padho, ingest karo, due release karo.

    Flag band par kuch nahi hota. Summary nightly summary mein
    jayega — accepted/rejected saaf dikhega, jhootha pass nahi.
    """
    _env = os.environ if env is None else env
    if not isinstance(_env, Mapping) or _env.get(FLAG_NAME) != "true":
        return {"enabled": False, "accepted": 0, "released": 0}
    if directory is None:
        directory = os.path.join(os.path.dirname(
            os.path.abspath(__file__)), "packages")
    entries, errors = load_package_files(directory)
    summary = ingest_packages(state, entries, _env, now)
    summary["released"] = release_due_package_jobs(state, _env, now)
    if errors:
        summary["file_errors"] = errors
    return summary
