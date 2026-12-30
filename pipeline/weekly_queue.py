"""
pipeline/weekly_queue.py
Weekly queue planner — Phase 6 Bulk 3 (hardened).

Contract (Bulk 2 + Bulk 3 + hardening):
  - FLAG_NAME = "WEEKLY_QUEUE_ENABLED"; only exact lowercase "true" enables
    (case-sensitive; "True"/"TRUE"/" TRUE " all rejected).
  - env None -> os.environ; env={} -> no flag; non-Mapping -> fail-closed ([]).
  - IST (UTC+5:30) ISO week key zero-padded "2026-W51".
  - WEEKLY_TARGETS and SONG_DERIVATIVES are public read-only snapshots; internal
    canonical targets are private and immutable.
  - Song derivatives metadata ["song_teaser_ig","song_long_yt"] are attached to
    song_master jobs, NOT separate jobs.
  - Har seed job mein non-empty script/title hota hai, par woh saaf
    SEED PENDING placeholder hai (seed_placeholder=True) — asal
    shayari/comedy/lyrics hone ka daava nahi. Title/script channel +
    kind + week_key + slot se deterministic aur repeat-free hain;
    "editing" ka display naam final FrameWala hai. Purane (pehle se
    maujood) posts backfill/overwrite NAHI hote.
  - DIN-WISE SEED (Rishabh, 16 Dec 13:11 IST): compute/apply sirf AAJ
    (IST weekday) ke cadence slot seed karte hain — hafta bhar ke 20
    ek saath kabhi nahi. Cadence (Rishabh, 16 Dec 13:15 IST):
    Som-Shukra roz kul 3 (RamTech + FrameWala + Snap short);
    Shanivaar kul 4 (RamTech + FrameWala + Snap song long YouTube
    + usi song se Snap Instagram short; Snap YouTube short NAHI);
    Ravivaar sirf Snap short (RamTech/FrameWala chhutti, hafte
    mein 6-6 pure). apply purane whole-week seed ke
    doosre-din wale queued job park (waiting) kar deta hai aur unke
    din par wapas queued karta hai, taaki backlog ek raat mein 7 MP4
    na banaye. Manual/test-reel job (seed_placeholder nahi) untouched.
  - SEEN TOPIC (16 Dec): shayari/comedy topic state ke maujood
    posts/jobs ke topic + state["usedSeedTopics"] ledger se takra kar
    chuna jata hai — istemal ho chuka vishay dobara seed nahi hota;
    apply naye topic ledger mein likhta hai (state Supabase mein
    persist hota hai). Di hui purani shayari seed mein kabhi nahi.
  - Deterministic job ids. compute_weekly_plan pure hai;
    apply_weekly_plan idempotent (no duplicate ids).
  - Malformed state []/0 -> empty plan. No I/O, no network.
  - Hardening:
      * Items without a valid id (non-empty str without whitespace/control/bidi,
        or int not bool) are never counted as existing.
      * Status must be a non-empty string from a whitelist (queued/running/done/
        rendered/uploaded/WAITING_*); blocked/failed/error/retry are excluded.
        Unknown non-empty statuses do NOT count. generation_status overrides
        status unless blank.
      * Dedupe by id only among items that are in the current week and pass
        status/date filters; all valid ids are reserved for slot allocation.
      * requested_at must be a strict zero-padded YYYY-MM-DD real date (or
        epoch/ISO datetime); future dates (after IST today) do not count.
      * Channel/kind fields are stripped/lowered; bidi/control characters are
        rejected (any field containing them makes the item unclassifiable).
      * All external lookups (env/state) are exception-safe; invalid now values
        (bool/NaN/inf/huge/str) fail-closed to []/0.
      * apply_weekly_plan never replaces non-list 'posts' and never crashes on
        immutable mappings; returns 0 in those cases.
"""

import os
import math
import re
import datetime
import unicodedata
from collections.abc import Mapping

# ---------------------------------------------------------------------------
# Public constants (read-only snapshots)
# ---------------------------------------------------------------------------

FLAG_NAME = "WEEKLY_QUEUE_ENABLED"

# Internal canonical targets (immutable by convention, never exposed)
# Cadence (Rishabh, 16 Dec 13:15 IST, purana 11:38 wala sudhra):
# Som-Shukra roz kul 3 (RamTech + FrameWala + Snap short);
# Shanivaar kul 4 (RamTech + FrameWala + Snap song long YouTube +
# usi song se Snap Instagram short derivative; Snap YouTube short
# us din NAHI); Ravivaar sirf Snap short (RamTech/FrameWala
# chhutti). Hafte mein: Snap short 6 (3 shayari + 3 comedy) +
# song long 1 (+IG short derivative), FrameWala 6, RamTech 6.
_WEEKLY_TARGETS = {
    "snap": {"shayari": 3, "comedy": 3, "song_master": 1,
             "photo_post": 2},
    "editing": {"reels": 6, "photo_post": 2},
    "ramtech": {"reels": 6, "photo_post": 2},
}

# Din-wise cadence: weekday 0=Somvaar ... 6=Ravivaar. Slot kram se
# din milta hai. Shanivaar (5) song din hai, Snap short nahi;
# Ravivaar (6) sirf Snap comedy short, baaki chhutti.
_CADENCE_DAYS = {
    ("snap", "shayari"): (0, 2, 4),
    ("snap", "comedy"): (1, 3, 6),
    ("snap", "song_master"): (5,),
    ("editing", "reels"): (0, 1, 2, 3, 4, 5),
    ("ramtech", "reels"): (0, 1, 2, 3, 4, 5),
    # Instagram post cadence (18 Dec, Copilot kami): har channel
    # hafte 2 post, alag-alag din taaki ek din bojh na pade.
    ("snap", "photo_post"): (1, 4),
    ("editing", "photo_post"): (2, 5),
    ("ramtech", "photo_post"): (0, 3),
}
_DAY_NAMES = ("somvaar", "mangalvaar", "budhvaar", "guruvaar",
              "shukravaar", "shanivaar", "ravivaar")
WEEKLY_CADENCE_DAYS = {f"{c}/{k}": list(v)
                       for (c, k), v in _CADENCE_DAYS.items()}

_SONG_DERIVATIVES = ("song_teaser_ig", "song_long_yt")

# Public copies – tampering with these does NOT affect planning.
WEEKLY_TARGETS = {k: dict(v) for k, v in _WEEKLY_TARGETS.items()}
SONG_DERIVATIVES = list(_SONG_DERIVATIVES)

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

_IST_TZ = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
_SUFFIX_LIST_NAMES = ("posts", "generation_jobs")
_BLOCKED_STATUSES = frozenset({"blocked", "failed", "error", "retry"})
# Real status shapes (verified vs app.js STAGES + generation_jobs allowed set,
# 15 Dec apply): bare "waiting", "generated", and editorial MAKING/READY/
# APPROVED/POSTED/ANALYSED/IMPROVE posts are existing content. IDEA/SCRIPT
# are not counted (generation still needed); QA_FAILED is not counted.
_GOOD_STATUSES = frozenset({
    "queued", "running", "done", "rendered", "uploaded",
    "waiting", "generated", "making", "ready", "approved",
    "posted", "analysed", "improve",
})


def _safe_get(mapping, key, default=None):
    """Return mapping[key] or default if key missing or mapping.get raises."""
    try:
        return mapping.get(key, default)
    except Exception:
        return default


def _has_bidi_or_control(s):
    """Return True if s contains any bidi, control, or zero-width character."""
    for ch in s:
        cat = unicodedata.category(ch)
        if cat.startswith('C') or cat in ('Zl', 'Zp'):
            return True
    return False


def _is_valid_id(item_id):
    """
    Return True if item_id is a valid id:
      - int (not bool)
      - str that after stripping is non-empty and contains no whitespace,
        control, or bidi characters.
    """
    if isinstance(item_id, bool):
        return False
    if isinstance(item_id, int):
        return True
    if isinstance(item_id, str):
        s = item_id.strip()
        if not s:
            return False
        for ch in s:
            if ch.isspace():
                return False
            cat = unicodedata.category(ch)
            if cat.startswith('C') or cat in ('Zl', 'Zp'):
                return False
        return True
    return False


def _clean_str(value):
    """Strip, lowercase, and reject whitespace/control/bidi; return None if invalid."""
    if not isinstance(value, str):
        return None
    s = value.strip().lower()
    if not s:
        return None
    for ch in s:
        if ch.isspace():
            return None
        cat = unicodedata.category(ch)
        if cat.startswith('C') or cat in ('Zl', 'Zp'):
            return None
    return s


def _ist_now(now):
    """
    Return an IST-aware datetime for a valid 'now' input, else None.
    Valid: None (current time), datetime (aware or naive UTC), int/float epoch
    (not bool, not NaN/inf, within range).
    """
    if now is None:
        return datetime.datetime.now(datetime.timezone.utc).astimezone(_IST_TZ)
    if isinstance(now, bool):
        return None
    if isinstance(now, datetime.datetime):
        dt = now
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return dt.astimezone(_IST_TZ)
    if isinstance(now, (int, float)):
        if math.isnan(now) or math.isinf(now):
            return None
        try:
            dt = datetime.datetime.fromtimestamp(now, tz=datetime.timezone.utc)
        except (OverflowError, ValueError, OSError):
            return None
        return dt.astimezone(_IST_TZ)
    return None


def _iso_week_key(ist_dt):
    """Return zero-padded ISO week key, e.g. '2026-W51'."""
    year, week, _ = ist_dt.isocalendar()
    return f"{year}-W{week:02d}"


_WEEK_KEY_RE = re.compile(r"^(20\d{2})-W(\d{2})$")
_WEEK_IN_ID_RE = re.compile(r"(?<![0-9A-Za-z])(20\d{2}-W\d{2})(?![0-9])")


def parse_week_key(value):
    """Valid ISO week key -> (year, week), warna None.

    Takkar hole (21 Dec): har jagah apna `!= current` tha, isliye
    malformed week_key ("garbage"/"2026-W99") bhi "purana hafta"
    ban kar job hamesha ke liye park/skip kar deta tha, aur aane
    wala hafta bhi purana kahlata tha. Ab ek hi shared kasauti:
    sirf asal ISO hafta (W53 sirf jab saal mein ho) hi hafta hai.
    """
    if not isinstance(value, str):
        return None
    m = _WEEK_KEY_RE.match(value.strip())
    if not m:
        return None
    year, week = int(m.group(1)), int(m.group(2))
    try:
        datetime.date.fromisocalendar(year, week, 1)
    except ValueError:
        return None
    return (year, week)


def item_week_key(item):
    """Item ka hafta: valid week_key pehle, warna id mein bandha
    hafta. Dono na milein/malformed hon toh "" (anjaan — purana
    kabhi nahi maana jayega). week_key jeet-ta hai kyunki requeue
    par woh badalta hai, id purana reh sakta hai."""
    if not isinstance(item, dict):
        return ""
    wk = item.get("week_key")
    if parse_week_key(wk) is not None:
        return wk.strip()
    m = _WEEK_IN_ID_RE.search(str(item.get("id") or ""))
    if m and parse_week_key(m.group(1)) is not None:
        return m.group(1)
    return ""


def week_relation(item, current_week):
    """'old' | 'current' | 'future' | 'unknown' — shared predicate.

    Old sirf sakhti se pehle wala asal hafta hai. Future purana
    nahi hai (park/skip alag wajah se ho sakta hai, par "dobara
    generate nahi hoga" wala purana-hukm us par nahi lagega).
    Malformed/anjaan hafta bhi old nahi — weekday aadi aam
    niyam chalenge, job hamesha ke liye band nahi hoga."""
    mine = parse_week_key(item_week_key(item))
    cur = parse_week_key(current_week)
    if mine is None or cur is None:
        return "unknown"
    if mine < cur:
        return "old"
    if mine > cur:
        return "future"
    return "current"


def is_old_week_item(item, current_week):
    return week_relation(item, current_week) == "old"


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
      - "YYYY-MM-DD" string (strict, zero-padded, real date, no bidi/control)
      - ISO datetime string: "2026-12-15T10:00:00.000Z" or "+05:30" offset
    Rejects: None, bool, NaN, inf, unparseable strings, bidi/control.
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
        # Reject bidi/control characters
        if _has_bidi_or_control(s):
            return None, False
        # Strict date-only format
        if len(s) == 10 and s[4] == '-' and s[7] == '-':
            try:
                datetime.datetime.strptime(s, "%Y-%m-%d")
                return s, True
            except ValueError:
                pass  # C49:PARSE-GUARD
        # ISO datetime string: strict zero-padded date + 'T' separator only
        # (fromisoformat alone would accept "20261215" / "2026-W51-2").
        if not (len(s) > 11 and s[4] == '-' and s[7] == '-'
                and s[10] == 'T' and s[:10].replace('-', '').isdigit()):
            return None, False
        try:
            iso_s = s[:-1] + "+00:00" if s.endswith("Z") else s
            dt = datetime.datetime.fromisoformat(iso_s)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=datetime.timezone.utc)
            ist_dt = dt.astimezone(_IST_TZ)
            return ist_dt.strftime("%Y-%m-%d"), True
        except ValueError:
            return None, False
    return None, False


def _status_allowed(status):
    """
    Return True if status is a non-empty string that is in the whitelist
    (queued/running/done/rendered/uploaded/WAITING_*) and not blocked.
    """
    if not isinstance(status, str):
        return False
    s = status.strip().lower()
    if not s:
        return False
    if s in _BLOCKED_STATUSES:
        return False
    if s in _GOOD_STATUSES or s.startswith("waiting_"):
        return True
    return False


def _get_effective_status(item):
    """Return generation_status if non-empty string, else status."""
    gen = _safe_get(item, "generation_status")
    if isinstance(gen, str) and gen.strip():
        return gen
    return _safe_get(item, "status")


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
      All string fields are stripped/lowered; bidi/control rejected.
    """
    if not isinstance(item, Mapping):
        return None

    # Raw values – reject if any contains bidi/control/zero-width
    raw_channel = _safe_get(item, "channel")
    raw_generation_kind = _safe_get(item, "generation_kind")
    raw_reel_kind = _safe_get(item, "reel_kind")
    raw_kind = _safe_get(item, "kind")

    for raw in (raw_channel, raw_generation_kind, raw_reel_kind, raw_kind):
        if isinstance(raw, str) and _has_bidi_or_control(raw):
            return None

    channel = _clean_str(raw_channel)
    generation_kind = _clean_str(raw_generation_kind)
    reel_kind = _clean_str(raw_reel_kind)
    kind = _clean_str(raw_kind)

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

    if generation_kind == "photo_post" or kind == "photo_post":
        return (channel, "photo_post") if channel in (
            "snap", "editing", "ramtech") else None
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


def _collect_all_ids(state):
    """
    Return a set of all valid ids found in posts and generation_jobs.
    Invalid/unhashable ids are ignored (not added, no crash).
    """
    ids = set()
    if not isinstance(state, Mapping):
        return ids
    for list_name in _SUFFIX_LIST_NAMES:
        lst = state.get(list_name)  # direct access – exceptions propagate
        if not isinstance(lst, list):
            continue
        for item in lst:
            if not isinstance(item, Mapping):
                continue
            item_id = _safe_get(item, "id")
            if not _is_valid_id(item_id):
                continue
            # Normalize string ids by stripping
            if isinstance(item_id, str):
                item_id = item_id.strip()
            try:
                hash(item_id)
            except TypeError:
                continue
            ids.add(item_id)
    return ids


def _collect_existing(state, ist_now):
    """
    Count items per bucket that exist within the current IST week and are not
    future-dated. Only items with valid ids and allowed statuses count.
    Dedupe by id among counted items.

    Returns dict {(channel, kind): count}.
    """
    buckets = {}
    seen_ids = set()

    if not isinstance(state, Mapping):
        return buckets

    current_week = _iso_week_key(ist_now)
    today_str = ist_now.strftime("%Y-%m-%d")

    for list_name in _SUFFIX_LIST_NAMES:
        lst = state.get(list_name)  # direct access – exceptions propagate
        if not isinstance(lst, list):
            continue
        for item in lst:
            if not isinstance(item, Mapping):
                continue

            item_id = _safe_get(item, "id")
            if not _is_valid_id(item_id):
                continue
            if isinstance(item_id, str):
                item_id = item_id.strip()

            # Status check
            status = _get_effective_status(item)
            if not _status_allowed(status):
                continue

            # Parse requested_at
            date_str, valid = _parse_requested_at(_safe_get(item, "requested_at"))
            if not valid:
                continue

            # Week filter
            if _week_key_from_date_str(date_str) != current_week:
                continue

            # Future-dated items do not count
            if date_str > today_str:
                continue

            # Dedupe by id among counted items only: an unclassifiable
            # first occurrence must not block a classifiable duplicate.
            if item_id in seen_ids:
                continue
            bucket = _classify_item(item)
            if bucket is None:
                continue
            seen_ids.add(item_id)

            buckets[bucket] = buckets.get(bucket, 0) + 1

    return buckets


def _collect_existing_ids(state, ist_now):
    """_collect_existing wale niyam se ginne gaye item ke id —
    aaj ka slot pehle se seed hai ya nahi, ye id se pakka ho
    (sirf ginti se pichhle din chootne par refill ban jata tha)."""
    ids = set()
    if not isinstance(state, Mapping):
        return ids
    current_week = _iso_week_key(ist_now)
    today_str = ist_now.strftime("%Y-%m-%d")
    for list_name in _SUFFIX_LIST_NAMES:
        lst = state.get(list_name)
        if not isinstance(lst, list):
            continue
        for item in lst:
            if not isinstance(item, Mapping):
                continue
            item_id = _safe_get(item, "id")
            if not _is_valid_id(item_id):
                continue
            if isinstance(item_id, str):
                item_id = item_id.strip()
            if not _status_allowed(_get_effective_status(item)):
                continue
            date_str, valid = _parse_requested_at(
                _safe_get(item, "requested_at"))
            if not valid or date_str > today_str:
                continue
            if _week_key_from_date_str(date_str) != current_week:
                continue
            if _classify_item(item) is None:
                continue
            ids.add(item_id)
    return ids


def _collect_today_buckets(state, ist_now):
    """Aaj ke din ka kaam pehle se hai wale bucket.

    Slot-din sach (25 Dec loophole): pehle hafte ki kul ginti
    (existing_count > slot) aaj ka faisla karti thi — Somvaar
    ek manual extra job ban jaye toh Mangalvaar ka cadence slot
    hi choot jata tha, halanki Mangalvaar ka kaam tha hi nahi.
    Ab din se faisla: scheduled_weekday pakka ho toh wahi din,
    warna requested_at ka din. Sirf aaj wala item aaj rokega."""
    buckets = set()
    if not isinstance(state, Mapping):
        return buckets
    current_week = _iso_week_key(ist_now)
    today_str = ist_now.strftime("%Y-%m-%d")
    today_wd = ist_now.weekday()
    for list_name in _SUFFIX_LIST_NAMES:
        lst = state.get(list_name)
        if not isinstance(lst, list):
            continue
        for item in lst:
            if not isinstance(item, Mapping):
                continue
            if not _is_valid_id(_safe_get(item, "id")):
                continue
            if not _status_allowed(_get_effective_status(item)):
                continue
            date_str, valid = _parse_requested_at(
                _safe_get(item, "requested_at"))
            if not valid or date_str > today_str:
                continue
            if _week_key_from_date_str(date_str) != current_week:
                continue
            bucket = _classify_item(item)
            if bucket is None:
                continue
            wd = _safe_get(item, "scheduled_weekday")
            if isinstance(wd, int) and not isinstance(wd, bool) \
                    and 0 <= wd <= 6:
                if wd != today_wd:
                    continue
            elif date_str != today_str:
                continue
            buckets.add(bucket)
    return buckets


# Display naam (brand_bible/channel_manifest se verified, 15 Dec):
# "editing" internal key hai, final display naam FrameWala hai.
_SEED_DISPLAY = {
    ("snap", "shayari"): ("SnapBakchod", "shayari"),
    ("snap", "comedy"): ("SnapBakchod", "comedy"),
    ("snap", "song_master"): ("SnapBakchod", "gaana"),
    ("editing", "reels"): ("FrameWala", "reels"),
    ("ramtech", "reels"): ("RamTech Labs", "reels"),
    ("snap", "photo_post"): ("SnapBakchod", "post"),
    ("editing", "photo_post"): ("FrameWala", "post"),
    ("ramtech", "photo_post"): ("RamTech Labs", "post"),
}

# Generation-first (16 Dec): seed ke saath asal rotating topic bhi jaye,
# taaki runner placeholder script render na kare — topic se dynamic
# engine asal script banaye. Hafte+slot se topic ghumta hai, repeat nahi.
# Shayari/comedy vishay bade pool se ghumte hain aur seen-ledger se
# takra kar chune jate hain — di hui purani shayari ("Mohabbat ka
# khy kasur tha jalim...") is pool mein NAHI hai, woh istemal ho
# chuki hai, dobara seed nahi hogi.
GIVEN_SHAYARI_FIRST_LINE = "Mohabbat ka khy kasur tha jalim"
_SEED_TOPICS = {
    ("snap", "shayari"): (
        "intezaar aur adhoori mohabbat", "baarish mein purani yaad",
        "dooriyan aur khamoshi", "pehli mulaqat ki kasak",
        "bichhadne ke baad ki raat", "umeed jo tooti nahi",
        "purani chat padh kar muskurana", "station par aakhri alvida",
        "chaand dekh kar uski yaad", "bina kahe sab keh dena",
        "khidki se aati hawa aur uska naam", "adhura khat jo bheja nahi",
        "mohalle ki gali aur pehla ishq", "raat bhar jaagti aankhein",
        "waqt ke saath badalte log", "maa ki dua aur door sheher",
        "khud se kiya waada", "tooti hui umeed par phir bharosa",
        "purani tasveer mein chhupa kal", "sannata jo bolta hai",
        "aankhon mein chhupa dard", "laut aane ki aas"),
    ("snap", "comedy"): (
        "exam se pehle wali raat", "hostel ka khana aur dost",
        "online class mein neend", "ghar par rishtedaar ka sawal",
        "phone battery aur charger ki ladai", "group project ka bojh",
        "subah alarm aur paanch minute aur", "mess ki daal aur shikayat",
        "dost ka udhaar aur gayab hona", "attendance ke liye bhaagdaud",
        "mummy ka phone aur khana khaya sawal",
        "bus mein seat ki jung", "wifi band aur ghar mein hungama",
        "shaadi mein khana aur photo ki line",
        "cricket match aur padhai ka bahana",
        "nayi shirt aur dost ki taang khinchai",
        "auto wale se kiraya molbhaav", "bijli gayi aur mohalla jaag gaya",
        "result wale din ka darr", "dost ki bike aur petrol ka hisaab",
        "online order aur galat size", "ghar ki safai mein purani cheezein"),
    ("snap", "song_master"): ("Rishabh ke asal lyrics wala gaana",),
    ("editing", "reels"): (
        "portrait photo colour grade before after",
        "night photo low light edit before after",
        "monsoon photo black and white edit",
        "architecture photo perspective correction",
        "macro photo detail enhancement edit",
        "street photo cinematic grade before after"),
    ("ramtech", "reels"): (
        "cafe QR ordering demo", "billing POS demo",
        "chhote business ki website demo", "customer follow-up CRM demo",
        "clinic appointment demo", "guest house booking demo"),
    ("snap", "photo_post"): (
        "student life ki chhoti jeet", "dost ke saath chai aur baatein",
        "purani gali nayi yaad", "exam ke baad ki rahat",
        "baarish wala din aur khidki", "ghar ki yaad door sheher mein"),
    ("editing", "photo_post"): (
        "photo edit pehle aur baad ka farak",
        "rang sudhaar ki chhoti trick",
        "raat ki photo saaf karne ka tareeka",
        "portrait light sudhaar example",
        "purani photo nayi jaan edit",
        "mobile photo professional look trick"),
    ("ramtech", "photo_post"): (
        "chhote business ke liye QR ordering fayda",
        "billing software se samay bachat",
        "website se graahak bharosa",
        "appointment system clinic ke liye",
        "customer follow-up bhoolna band",
        "online booking guest house ke liye"),
}

# Channel-wise hashtag pool: caption/tags khud bharein, jhootha
# viral vaada nahi, niche ke asal shabd.
_CHANNEL_HASHTAGS = {
    "snap": ("#SnapBakchod", "#shayari", "#studentlife",
             "#hindi", "#relatable"),
    "editing": ("#FrameWala", "#photoediting", "#beforeafter",
                "#mobilephotography", "#editingtips"),
    "ramtech": ("#RamTechLabs", "#smallbusiness", "#website",
                "#digitalindia", "#businesstips"),
}


def _auto_metadata(channel, kind, topic):
    """Title/description/caption/hashtags khud bharo (18 Dec).

    Topic se banta hai, har channel ki bhasha alag. RamTech par
    concept demo label saaf rahega, jhootha client/price nahi."""
    tags = list(_CHANNEL_HASHTAGS.get(channel, ()))
    # 20 Dec Approval shikayat: caption mein topic/prompt/situation
    # verbatim ghus raha tha ("skin-tone... edit", "problem: ...").
    # Caption insaani hoga, topic kabhi seedha nahi.
    _cap = {
        "snap": "Dil ki baat, seedhe shabdon mein",
        "editing": "Ek edit, poora farak — apni photo bhejo, reel banao",
        "ramtech": "Chhote business ke liye aasaan digital hal — concept demo",
    }.get(channel, "Nayi reel, dekho aur batao kaisi lagi")
    caption = _cap + " " + " ".join(tags)
    return {"caption": caption,
            "description": _cap,
            "hashtags": tags,
            "tags": [t.lstrip("#") for t in tags]}

# Rishabh faisla 16 Dec 11:45 IST:
# FrameWala sirf before/after nahi — Package 1-16 ke vishay + AI photo
# par asal edit filter wala before/after ek format ke roop mein.
# Har din alag format, hafta+slot se ghumta hai, repeat nahi.
FRAMEWALA_FORMATS = (
    ("portrait_grade", "Portrait grade",
     "AI portrait photo par skin-tone aur colour grade edit"),
    ("bicycle_crop", "Bicycle crop",
     "AI bicycle photo par sahi crop aur composition edit"),
    ("architecture_perspective", "Architecture perspective",
     "AI building photo par perspective correction edit"),
    ("night_market_low_light", "Night-market low-light",
     "AI night market photo par low-light roshni sudhaar edit"),
    ("monsoon_bw", "Monsoon black and white",
     "AI monsoon photo par black and white edit"),
    ("sprinter_panning", "Sprinter panning",
     "AI sprinter photo par panning motion blur edit"),
    ("macro_marigold", "Macro marigold",
     "AI marigold macro photo par detail aur sharpness edit"),
    ("narmada_panorama", "Narmada panorama",
     "AI river panorama photo par wide crop aur grade edit"),
    ("thali_white_balance", "Thali white balance",
     "AI thali photo par white balance sudhaar edit"),
    ("bhopal_hdr", "Bhopal HDR",
     "AI city photo par HDR roshni santulan edit"),
    ("bee_falls_nd", "Bee Falls ND",
     "AI waterfall photo par ND long-exposure jaisa smooth edit"),
    ("hanle_milky_way", "Hanle Milky Way",
     "AI night sky photo par Milky Way contrast edit"),
    ("potter_flash", "Potter off-camera flash",
     "AI potter photo par off-camera flash jaisi roshni edit"),
    ("cpl_glass_bangles", "CPL glass bangles",
     "AI glass bangles photo par CPL reflection kam karne wala edit"),
    ("aperture_old_delhi", "Aperture Old Delhi",
     "AI Old Delhi gali photo par aperture depth-of-field edit"),
    ("kite_silhouette", "Kite silhouette Ahmedabad",
     "AI kite photo par silhouette contrast edit"),
    ("ai_before_after", "AI photo before/after",
     "AI se bani photo par asal edit filter se before/after"),
)

# RamTech asal services (docs/HISAAB-PLAN.md, ramtechlabs-demo mirror se):
# websites, apps, online store, QR ordering, booking, billing/POS,
# CRM/admin, lab/clinic software, landing page, WhatsApp automation,
# logo/brand, NFC review card, SEO/Google profile, maintenance.
# Site: ramtechlabs-demo.surge.sh (demo mirror). Har din alag
# occupation + service + asal problem; jhootha client/result/price nahi.
RAMTECH_ROTATION = (
    ("kirana dukaan", "billing/POS aur online store",
     "udhaar aur stock ka hisaab copy mein uljha rehta hai"),
    ("cafe", "QR ordering",
     "rush mein order lene aur table tak pahunchane mein deri hoti hai"),
    ("clinic", "clinic appointment software",
     "phone par appointment aur patient ki baari sambhalna mushkil hai"),
    ("salon", "booking aur WhatsApp automation",
     "booking aur reminder phone par hi atke rehte hain"),
    ("coaching", "website aur CRM/admin panel",
     "enquiry aur fees follow-up kagaz par bikhra rehta hai"),
    ("garage", "website aur WhatsApp automation",
     "gaadi ready hone ki khabar aur estimate graahak tak der se jata hai"),
    ("kapda dukaan", "online store aur website",
     "naye design graahak ko ghar baithe dikhte hi nahi"),
    ("guest house", "booking system",
     "kamra khaali hai ya bhara, ye phone kiye bina pata nahi chalta"),
    ("pathology lab", "lab/clinic software",
     "report taiyaar hone ki khabar patient ko samay par nahi milti"),
    ("restaurant", "QR ordering aur billing/POS",
     "order, bill aur table ka hisaab alag-alag jagah bikhra hai"),
    ("mithaas dukaan", "NFC review card aur SEO/Google profile",
     "khush graahak bhi Google par review dena bhool jata hai"),
    ("hardware dukaan", "billing/POS aur CRM/admin panel",
     "purane graahak ka udhaar aur rate yaad rakhna mushkil hai"),
    ("boutique", "logo/brand aur online store",
     "achha kaam hai par pehchan aur online dikhai kam hai"),
    ("mobile repair dukaan", "CRM/admin panel aur WhatsApp automation",
     "repair status poochhne ke phone din bhar aate rehte hain"),
    ("school", "website aur landing page",
     "admission ki jaankari parents ko ek jagah nahi milti"),
    ("wedding car rental", "booking system aur website",
     "taareekh par gaadi uplabdh hai ya nahi, ye saaf nahi hota"),
    ("gym", "CRM/admin panel aur WhatsApp automation",
     "member ki fees aur renewal ka follow-up choot jata hai"),
    ("chhota business", "website aur maintenance",
     "website hai par purani jaankari aur toote page graahak bhaga dete hain"),
)


def _rotation_index(week_key, slot, total):
    """Hafta+slot se ghumta index — ek hafte ke 6 slot alag, agla
    hafta wahi se aage jahan pichhla chhoda tha (repeat nahi)."""
    try:
        year = int(week_key[:4]); week = int(week_key[-2:])
    except (TypeError, ValueError):
        year, week = 0, 0
    return ((year * 53 + week) * 6 + slot) % total


def _topic_key(text):
    """Topic ka tulna-roop: chhota, zyada space hata kar."""
    if not isinstance(text, str):
        return ""
    return " ".join(text.strip().lower().split())


def used_topic_keys(state):
    """State mein istemal ho chuke topic ke key — maujood posts/jobs
    ke topic + usedSeedTopics ledger (apply wahi likhta hai, state
    Supabase mein persist hota hai). Di hui purani shayari ki pehli
    line bhi seen hai, woh kabhi seed topic/script nahi banegi."""
    keys = {_topic_key(GIVEN_SHAYARI_FIRST_LINE)}
    if not isinstance(state, Mapping):
        return keys
    for list_name in _SUFFIX_LIST_NAMES:
        lst = _safe_get(state, list_name)
        if not isinstance(lst, list):
            continue
        for item in lst:
            if isinstance(item, Mapping):
                key = _topic_key(_safe_get(item, "topic"))
                if key:
                    keys.add(key)
    ledger = _safe_get(state, "usedSeedTopics")
    if isinstance(ledger, list):
        for entry in ledger:
            if isinstance(entry, Mapping):
                key = _topic_key(_safe_get(entry, "topic"))
            else:
                key = _topic_key(entry)
            if key:
                keys.add(key)
    return keys


def used_style_signatures(state, channel, window=60):
    """Pichhli `window` reel ke effect signature (channel-wise).

    Effect cooldown ki jad (30 Dec): style_effect_cooldown=60
    ghoshit tha par ledger kahin padha hi nahi jata tha, isliye
    wahi effect combination dobara aa sakta tha. Ab state ke
    posts/jobs se asal signature uthte hain aur pick_template
    unhe dohrata nahi."""
    sigs = []
    if not isinstance(state, Mapping):
        return sigs
    for container in ("posts", "generation_jobs"):
        items = _safe_get(state, container)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, Mapping):
                continue
            if str(_safe_get(item, "channel") or "").strip().lower() \
                    != channel:
                continue
            sig = _safe_get(item, "style_effect_signature")
            if isinstance(sig, str) and sig.strip():
                sigs.append(sig.strip())
    return sigs[-window:]


def pick_seed_topic(channel, kind, week_key, slot, used_keys=None):
    """Pool se pehla topic jo seen nahi hai; shuruaat hafta+slot se
    ghumti hai taaki kram har hafte wahi na rahe. Pool khatm ho toh
    ghumta topic hi milega (pool bada hai, ledger cap ke andar ye
    haal der se aayega)."""
    topics = _SEED_TOPICS.get((channel, kind)) or ("",)
    start = _rotation_index(week_key, slot, len(topics)) \
        if len(topics) > 1 else 0
    # Snap pool bada hai: hafta*slot ghumav se aage badho, warna
    # har hafte wahi pehle topic seen-check se guzrenge (theek hai,
    # par kram predictable hoga).
    if (channel, kind) in (("snap", "shayari"), ("snap", "comedy")):
        try:
            week = int(week_key[-2:])
        except (TypeError, ValueError):
            week = 0
        start = (week * 3 + slot) % len(topics)
    used = used_keys or set()
    for step in range(len(topics)):
        topic = topics[(start + step) % len(topics)]
        if _topic_key(topic) not in used \
                and not _is_near_duplicate(topic, used):
            return topic
    # Pool khatm: chup-chaap repeat NAHI — hafta-ankit naya angle.
    base = topics[start]
    variant = f"{base} — naya angle {week_key}"
    n = 2
    while _topic_key(variant) in used:
        variant = f"{base} — naya angle {week_key} #{n}"
        n += 1
    return variant


def _is_near_duplicate(topic, used_keys):
    """Token-jaccard >=0.85 = same-type repeat (exact match se aage).
    Used set bada ho toh bhi nightly ek baar ka kaam hai; sirf
    lambai-milta-julta hissa compare hota hai."""
    words = set(_topic_key(topic).split())
    if len(words) < 3:
        return False
    for key in used_keys:
        other = set(key.split())
        if len(other) < 3:
            continue
        if abs(len(other) - len(words)) > 2:
            continue
        union = words | other
        if union and len(words & other) / len(union) >= 0.85:
            return True
    return False


def _seed_script_title(channel, kind, week_key, slot):
    """Seed ke liye (script, title) placeholder — asal content NAHI.

    Draft ka `_clean_str(script)` reject: woh spaces wala script None
    kar deta aur display naam lowercase kar deta. Yahan inputs sirf
    internal constants + validated week_key/slot hain; koi nakli
    shayari/comedy/lyrics nahi banti, script saaf kehta hai ki asal
    script abhi pending hai. week_key + slot har title/script ko
    hafte ke andar aur hafton ke beech repeat-free rakhte hain.
    """
    display = _SEED_DISPLAY.get((channel, kind))
    if display is None:
        raise ValueError(f"Unknown job kind: {channel}/{kind}")
    if isinstance(slot, bool) or not isinstance(slot, int) or slot < 0:
        raise ValueError("slot must be a non-negative int (not bool)")
    if (not isinstance(week_key, str) or len(week_key) != 8
            or not week_key[:4].isdigit() or week_key[4:6] != "-W"
            or not week_key[6:].isdigit()
            or _has_bidi_or_control(week_key)):
        raise ValueError(f"invalid week_key: {week_key!r}")
    channel_name, kind_label = display
    title = f"[Seed] {channel_name} {kind_label} {week_key} #{slot + 1}"
    if kind == "song_master":
        pending = ("Rishabh ke asal lyrics ka intezaar hai "
                   "(WAITING_FOR_LYRICS); ye placeholder lyrics nahi hai")
    else:
        pending = (f"asal {kind_label} script abhi bana nahi hai; "
                   "ye placeholder asal content nahi hai")
    script = (f"SEED PENDING — {pending} "
              f"({channel_name}, {week_key}, slot {slot + 1}). "
              "Generation/posting se pehle asal script yahan aayegi.")
    return script, title


def _photo_post_prompt(channel, topic):
    """Photo-post prompt channel pehchan ke saath (30 Dec).

    Pehle teeno channel ko ek jaisa generic prompt milta tha.
    Ab quality_recipes ka channel suffix + real-photo gate;
    recipe na mile toh purana surakshit prompt (generation
    rukegi nahi, pehchan ka jhootha daava bhi nahi)."""
    try:
        from quality_recipes import apply_photo_recipe
        from real_photo_rules import sanitize_banned_style
        scene = ("ordinary Indian everyday scene, "
                 + sanitize_banned_style(str(topic or "")))
        return apply_photo_recipe(scene, channel)
    except Exception:
        return (f"real-life natural photo, {topic}, "
                "no text, no caption, no watermark, "
                "anatomically correct hands and face")


def _generate_job(channel, kind, week_key, date_str, slot,
                  weekday=None, topic=None, used_keys=None,
                  used_signatures=None):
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
        derivatives = list(_SONG_DERIVATIVES)
    elif channel == "editing" and kind == "reels":
        generation_kind, reel_kind, kind_field = "reel", "editing", "reels"
        job_status = "queued"
        derivatives = []
    elif channel == "ramtech" and kind == "reels":
        generation_kind, reel_kind, kind_field = "reel", "ramtech", "reels"
        job_status = "queued"
        derivatives = []
    elif kind == "photo_post" and channel in (
            "snap", "editing", "ramtech"):
        generation_kind, reel_kind, kind_field = (
            "photo_post", "photo_post", "photo_post")
        job_status = "queued"
        derivatives = []
    else:
        raise ValueError(f"Unknown job kind: {channel}/{kind}")

    script, title = _seed_script_title(channel, kind, week_key, slot)
    if topic is None:
        topic = pick_seed_topic(channel, kind, week_key, slot)
    extra = {}
    _used = used_keys or set()
    if (channel, kind) == ("editing", "reels"):
        # Rotation aage badhao jab tak topic ledger mein na ho —
        # pehle har ~3 hafte exact topic repeat hota tha.
        _start = _rotation_index(week_key, slot, len(FRAMEWALA_FORMATS))
        fmt_id = fmt_label = fmt_topic = None
        for _step in range(len(FRAMEWALA_FORMATS)):
            fmt_id, fmt_label, fmt_topic = FRAMEWALA_FORMATS[
                (_start + _step) % len(FRAMEWALA_FORMATS)]
            if _topic_key(fmt_topic) not in _used:
                break
        else:
            fmt_topic = f"{fmt_topic} — naya angle {week_key}"
        topic = fmt_topic
        extra = {"format": fmt_id, "format_label": fmt_label,
                 "visual_source": "ai_photo_edit_filter"}
    elif (channel, kind) == ("ramtech", "reels"):
        _start = _rotation_index(week_key, slot, len(RAMTECH_ROTATION))
        occupation = service = problem = None
        for _step in range(len(RAMTECH_ROTATION)):
            occupation, service, problem = RAMTECH_ROTATION[
                (_start + _step) % len(RAMTECH_ROTATION)]
            _cand = (f"{occupation} ke liye {service} — "
                     f"problem: {problem}")
            if _topic_key(_cand) not in _used:
                break
        topic = (f"{occupation} ke liye {service} — "
                 f"problem: {problem}")
        if _topic_key(topic) in _used:
            topic = f"{topic} — naya angle {week_key}"
        extra = {"occupation": occupation, "service": service,
                 "problem": problem,
                 "visual_source": "concept_demo",
                 "concept_label": "concept demo",
                 "concept_only": True}
    # Style-profile template family ghume (18 Dec ingest):
    # har channel apni family, hafta+slot se rotation, fingerprint
    # no-repeat ledger ke liye job ke saath jayega.
    try:
        import style_profiles as _sp
        _tpl = _sp.pick_template(
            channel, week_key, slot, topic=topic,
            used_signatures=used_signatures)
        if _tpl:
            extra = {**extra, **_tpl}
    except Exception:
        pass  # C49:OPTIONAL-IMPORT
    _days = _CADENCE_DAYS.get((channel, kind), (0,))
    # Slot-din sach (25 Dec loophole): slot sirf cadence ke andar
    # din deta hai. Refill/novelty slot cadence se bahar hota hai
    # (slot>=len(_days), novelty mein 996 tak) — pehle
    # _days[slot % len] use ghuma kar galat din bana deta tha
    # (Budhvaar ka refill Somvaar ka job ban kar park ho jata).
    # Cadence-bahar slot ka din date_str se aayega; explicit
    # weekday (compute_weekly_plan aaj ka din deta hai) sabse upar.
    if isinstance(weekday, int) and not isinstance(weekday, bool) \
            and 0 <= weekday <= 6:
        _weekday = weekday
    elif slot < len(_days):
        _weekday = _days[slot]
    else:
        try:
            _weekday = datetime.date.fromisoformat(
                str(date_str)[:10]).weekday()
        except (TypeError, ValueError):
            _weekday = _days[slot % len(_days)]
    return {
        "scheduled_weekday": _weekday,
        "scheduled_day": _DAY_NAMES[_weekday],
        "id": base_id,
        "title": title,
        "topic": topic,
        "used_topic_key": _topic_key(topic),
        "script": script,
        "seed_placeholder": True,
        "channel": channel,
        "generation_kind": generation_kind,
        "reel_kind": reel_kind,
        "kind": kind_field,                      # legacy compatibility
        "requested_at": date_str,                # IST date-string
        **_auto_metadata(channel, kind, topic),
        **({"image_prompt": _photo_post_prompt(channel, topic),
            "destinations": ["instagram"],
            "platform": "instagram"}
           if kind == "photo_post" else
           {"destinations": ["youtube", "instagram"]}),
        "platform": ("instagram" if kind == "photo_post"
                     else "youtube"),
        "week_key": week_key,
        "status": job_status,                    # legacy compatibility
        "generation_status": job_status,
        "derivatives": derivatives,
        # Shanivaar song din kul 4 video: ye ek master job se
        # YouTube long + Instagram short, saath RamTech/FrameWala
        # short. Snap YouTube short us din nahi banta.
        **({"outputs": ["song_long_yt", "song_teaser_ig"],
            "destinations": ["youtube", "instagram"]}
           if kind == "song_master" else {}),
        **extra,
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def plan_report(state, env=None, now=None):
    """A55: plan fail silent [] nahi — wajah ke saath report."""
    try:
        plan = compute_weekly_plan(state, env, now)
        return {"plan": plan, "error": "", "reason_code": ""}
    except Exception as e:
        return {"plan": [],
                "error": f"{type(e).__name__}: {e}"[:300],
                "reason_code": "WEEKLY_PLAN_FAIL"}


def compute_weekly_plan(state, env=None, now=None):
    """
    Compute the weekly plan list of job dicts.

    - state must be a Mapping; malformed state []/0/None -> [].
    - env must be a Mapping; env=None -> os.environ; non-Mapping -> fail-closed.
    - Flag must be exactly lowercase "true" (case-sensitive; "True"/"TRUE" rejected).
    - now is an optional UTC datetime, float epoch, or none (uses current time).
      Invalid now values -> [].
    - Slot allocation: for each bucket, the smallest slot >= 0 whose generated ID
      is not already present in state (posts + generation_jobs, any status/week)
      and not already used earlier in this plan is selected.
    """
    try:
        if not isinstance(state, Mapping):
            return []

        if env is None:
            env = os.environ
        if not isinstance(env, Mapping):
            return []

        flag_value = env.get(FLAG_NAME, "")  # direct access – exceptions propagate
        if not isinstance(flag_value, str) or flag_value != "true":
            return []

        ist_now = _ist_now(now)
        if ist_now is None:
            return []

        week_key = _iso_week_key(ist_now)
        date_str = ist_now.strftime("%Y-%m-%d")

        existing_ids = _collect_existing_ids(state, ist_now)
        today_buckets = _collect_today_buckets(state, ist_now)
        reserved_ids = _collect_all_ids(state)
        used_keys = used_topic_keys(state)

        # DIN FILTER (16 Dec 13:11): sirf aaj ke IST weekday ka
        # cadence slot. Pehle poora hafta (20 job) ek saath queued
        # ho jata tha aur generation seema (snap3+editing2+ramtech2)
        # ek raat mein 7 MP4 bana deti thi, RamTech kataar mein
        # sabse peeche reh kar kabhi banta hi nahi tha.
        today_weekday = ist_now.weekday()
        plan = []
        plan_ids = set()
        for channel, kinds in _WEEKLY_TARGETS.items():
            for kind, target in kinds.items():
                days = _CADENCE_DAYS.get((channel, kind), ())
                if today_weekday not in days:
                    continue  # aaj is bucket ki chhutti / din nahi
                slot = days.index(today_weekday)
                candidate_id = f"{channel}-{kind}-{week_key}-{slot}"
                if candidate_id in existing_ids:
                    continue  # aaj ka slot pehle se seed hai
                if candidate_id not in reserved_ids \
                        and (channel, kind) in today_buckets:
                    continue  # aaj ka kaam pehle se hai (roz 1);
                    # pichhle din ka extra aaj nahi rokega
                if candidate_id in reserved_ids \
                        or candidate_id in plan_ids:
                    # Refill pehle se ginna gaya hai toh dobara nahi.
                    _prefix = f"{channel}-{kind}-{week_key}-"
                    if any(isinstance(i, str)
                           and i.startswith(_prefix)
                           and i[len(_prefix):].isdigit()
                           and int(i[len(_prefix):]) >= target
                           for i in existing_ids):
                        continue
                    # Aaj ka slot blocked/failed ya manual id se
                    # takraya hai: refill slot target ke baad se,
                    # par scheduled din aaj hi rahega.
                    # A55: din mein refill <=1/bucket — har run
                    # naya seed nahi banega.
                    _rlog = state.get("weeklyRefillLog") \
                        if isinstance(state, Mapping) else None
                    _rkey = f"{date_str}:{channel}:{kind}"
                    if isinstance(_rlog, dict) and int(
                            _rlog.get(_rkey) or 0) >= 3:
                        continue
                    if isinstance(state, dict):
                        if not isinstance(
                                state.get("weeklyRefillLog"), dict):
                            state["weeklyRefillLog"] = {}
                        state["weeklyRefillLog"][_rkey] = int(
                            state["weeklyRefillLog"].get(_rkey) or 0) + 1
                        # purane din saaf (state phule nahi)
                        for _k in list(state["weeklyRefillLog"]):
                            if not _k.startswith(date_str):
                                del state["weeklyRefillLog"][_k]
                    refill = target
                    while (f"{channel}-{kind}-{week_key}-{refill}"
                           in reserved_ids
                           or f"{channel}-{kind}-{week_key}-{refill}"
                           in plan_ids):
                        refill += 1
                    slot = refill
                    candidate_id = f"{channel}-{kind}-{week_key}-{slot}"
                topic = pick_seed_topic(channel, kind, week_key,
                                        slot, used_keys)
                _sigs = used_style_signatures(state, channel)
                _sigs += [j["style_effect_signature"] for j in plan
                          if j.get("channel") == channel
                          and j.get("style_effect_signature")]
                job = _generate_job(channel, kind, week_key, date_str,
                                    slot, weekday=today_weekday,
                                    topic=topic, used_keys=used_keys,
                                    used_signatures=_sigs)
                plan.append(job)
                plan_ids.add(candidate_id)
                used_keys.add(_topic_key(job["topic"]))
        return plan
    except Exception as e:
        # A55/A59: silent [] band — wajah state summary mein
        if isinstance(state, dict):
            state["weeklyPlanError"] = (
                f"{type(e).__name__}: {e}")[:300]
        return []


def _park_offday_seed_jobs(state, ist_now):
    """Purane whole-week seed ka backlog din-wise karo.

    Weekly seed job (seed_placeholder) jo aaj ke weekday ka nahi hai
    aur queued hai -> waiting park (generation use uthayega nahi).
    Park kiya job apne din (usi hafte) par wapas queued. Manual /
    test-reel job (seed_placeholder nahi) aur WAITING_FOR_LYRICS
    song untouched. Parked purane hafte ka job waiting hi rahega —
    stale kaam dobara generate nahi hoga."""
    today_weekday = ist_now.weekday()
    week_key = _iso_week_key(ist_now)
    for list_name in _SUFFIX_LIST_NAMES:
        lst = state.get(list_name)
        if not isinstance(lst, list):
            continue
        for item in lst:
            if not isinstance(item, dict):
                continue
            # Run #68 jad: purane hafte ka job seed_placeholder False
            # hone ke baad bhi queued reh kar quota/deadline kha raha
            # tha. Week park ab har item par hai, seed flag par nahi.
            # Purane hafte ka seed backlog aaj ke real kaam se
            # slot/quota na khaye (shared week_relation kasauti).
            # Legacy entries mein scheduled_weekday missing ho tab
            # bhi park honge. Aane wala hafta purana NAHI hai: woh
            # tentative park hoga aur apne hafte mein unpark hoga.
            # Malformed/anjaan hafta park nahi karega.
            _rel = week_relation(item, week_key)
            # A56: apna hafta aa gaya aur deferred park hai toh
            # unpark — manual job bhi (sirf seed nahi).
            _wd = item.get("scheduled_weekday")
            _wd_ok = (isinstance(_wd, bool) or not isinstance(_wd, int)
                      or not 0 <= _wd <= 6 or _wd == today_weekday
                      or item.get("seed_placeholder") is not True)
            if _rel == "current" and _wd_ok and item.get(
                    "deferred_seed") is True and str(
                    item.get("generation_status") or "") == "waiting":
                item["generation_status"] = "queued"
                item["status"] = "queued"
                item["deferred_seed"] = False
                item.pop("deferred_reason", None)
                continue
            if _rel in ("old", "future"):
                item_week = item_week_key(item)
                _status = str(item.get("generation_status") or "")
                if _status == "queued":
                    item["generation_status"] = "waiting"
                    item["status"] = "waiting"
                    item["deferred_seed"] = True
                    item["deferred_reason"] = (
                        f"purana hafta seed ({item_week}) — aaj ke "
                        "kaam ke liye nahi, dobara generate nahi hoga"
                        if _rel == "old" else
                        f"aane wala hafta seed ({item_week}) — "
                        "apne hafte tak tentative park")
                continue
            if item.get("seed_placeholder") is not True:
                continue
            weekday = item.get("scheduled_weekday")
            if isinstance(weekday, bool) \
                    or not isinstance(weekday, int) \
                    or not 0 <= weekday <= 6:
                continue
            status = item.get("generation_status")
            if status == "queued" and weekday != today_weekday:
                item["generation_status"] = "waiting"
                item["status"] = "waiting"
                item["deferred_seed"] = True
                item["deferred_reason"] = (
                    f"din-wise seed: ye {_DAY_NAMES[weekday]} ka kaam "
                    "hai, aaj nahi chalega")
            elif status == "waiting" \
                    and item.get("deferred_seed") is True \
                    and weekday == today_weekday \
                    and item_week_key(item) == week_key:
                item["generation_status"] = "queued"
                item["status"] = "queued"
                item["deferred_seed"] = False
                item.pop("deferred_reason", None)


def _record_used_topics(state, jobs, ist_now):
    """Naye seed topic state ledger mein — Supabase state ke saath
    persist hoga, agle din seen-check wahi padhega."""
    if not jobs:
        return
    ledger = state.get("usedSeedTopics")
    if not isinstance(ledger, list):
        ledger = []
        try:
            state["usedSeedTopics"] = ledger
        except Exception:
            return
    known = set()
    for entry in ledger:
        if isinstance(entry, Mapping):
            known.add(_topic_key(_safe_get(entry, "topic")))
        else:
            known.add(_topic_key(entry))
    for job in jobs:
        key = _topic_key(job.get("topic"))
        if key and key not in known:
            ledger.append({
                "topic": job.get("topic"),
                "channel": job.get("channel"),
                "kind": job.get("kind"),
                "week_key": job.get("week_key"),
                "scheduled_day": job.get("scheduled_day"),
                "seeded_at": ist_now.strftime("%Y-%m-%d"),
            })
            known.add(key)
    # 10-saal no-repeat: cap 500 (~25 hafte) bahut kam tha.
    # 6000 cap + purani entries compact (sirf topic/channel) taaki
    # state JSON phule nahi; seen-check ko sirf topic chahiye.
    if len(ledger) > 6000:
        del ledger[:-6000]
    for entry in ledger[:-500]:
        if isinstance(entry, dict) and len(entry) > 2:
            keep = {k: entry[k] for k in ("topic", "channel")
                    if k in entry}
            entry.clear()
            entry.update(keep)


# Test-reel/manual seed bhi wahi ledger istemal kare.
record_used_topics = _record_used_topics


def cadence_summary(state, env=None, now=None):
    """Aaj + is hafte ka cadence hisaab (saboot/log ke liye).
    FINAL cadence: Som-Shukra roz 3, Shanivaar 4 (song long +
    IG short derivative), Ravivaar sirf Snap comedy short.
    Kuch seed nahi karta, sirf ginati deta hai."""
    ist_now = _ist_now(now)
    if ist_now is None or not isinstance(state, Mapping):
        return {"status": "invalid_input"}
    _env = os.environ if env is None else env
    flag_on = isinstance(_env, Mapping) \
        and _env.get(FLAG_NAME, "") == "true"
    weekday = ist_now.weekday()
    today_slots = []
    for (channel, kind), days in sorted(_CADENCE_DAYS.items()):
        if weekday in days:
            today_slots.append(f"{channel}/{kind}")
    existing = _collect_existing(state, ist_now)
    week = {}
    for (channel, kind), days in sorted(_CADENCE_DAYS.items()):
        week[f"{channel}/{kind}"] = {
            "target": len(days),
            "existing": existing.get((channel, kind), 0),
            "days": [_DAY_NAMES[d] for d in days]}
    _video_slots = [x for x in today_slots
                    if not x.endswith("/photo_post")]
    _post_slots = [x for x in today_slots
                   if x.endswith("/photo_post")]
    total_today = len(_video_slots) + (1 if weekday == 5 else 0)
    return {
        "status": "ok" if flag_on else "flag_off",
        "flag": FLAG_NAME, "flag_on": flag_on,
        "date_ist": ist_now.strftime("%Y-%m-%d"),
        "weekday": _DAY_NAMES[weekday],
        "week_key": _iso_week_key(ist_now),
        "today_slots": today_slots,
        "today_total_videos": total_today,
        "today_total_posts": len(_post_slots),
        "today_note": ("Shanivaar: song long + usi se IG short, "
                       "Snap YT short nahi" if weekday == 5 else
                       "Ravivaar: sirf Snap comedy short"
                       if weekday == 6 else "roz kul 3 video"),
        "week": week,
        "used_topics_ledger": len(used_topic_keys(state)),
        # A56: purane parked alag ginati, aaj ke kaam mein nahi
        "old_parked": sum(
            1 for _ln in _SUFFIX_LIST_NAMES
            for _it in (state.get(_ln) or [])
            if isinstance(_it, Mapping)
            and _it.get("deferred_seed") is True
            and week_relation(_it, _iso_week_key(ist_now)) == "old"),
        "weekly_plan_error": str(
            state.get("weeklyPlanError") or "")
        if isinstance(state, Mapping) else "",
    }


def apply_weekly_plan(state, env=None, now=None):
    """
    Apply the weekly plan into state['posts'] (bulk2 contract — ensure_*
    functions also seed posts).
    Returns the number of jobs actually added (0 if already present).
    Idempotent: calling twice on the same state adds nothing the second time.
    Malformed state ([], 0, None, non-Mapping) -> 0, no crash.
    If state['posts'] exists and is not a list -> return 0 without modifying.
    If state is immutable and cannot be assigned -> return 0.
    """
    try:
        if not isinstance(state, Mapping):
            return 0

        # Flag/now pehle jaancho: flag band ho toh state bilkul
        # untouched (park bhi nahi).
        _env = os.environ if env is None else env
        if not isinstance(_env, Mapping) \
                or _env.get(FLAG_NAME, "") != "true":
            return 0
        ist_now = _ist_now(now)
        if ist_now is None:
            return 0

        # Check if 'posts' exists and is not a list -> do not mutate
        posts = state.get("posts")  # direct access – exceptions propagate
        if posts is not None and not isinstance(posts, list):
            return 0

        # Backlog din-wise park/re-queue plan khaali ho tab bhi —
        # purane 20 queued seed aaj ke 3 ke alawa nahi chalenge.
        _park_offday_seed_jobs(state, ist_now)
        try:
            state["weeklyQueueSummary"] = cadence_summary(
                state, env, now)
        except Exception:
            pass  # C49:BEST-EFFORT-SYNC

        plan = compute_weekly_plan(state, env, now)
        if not plan:
            return 0

        existing_ids = set()
        for list_name in _SUFFIX_LIST_NAMES:
            lst = state.get(list_name)  # direct access – exceptions propagate
            if isinstance(lst, list):
                for item in lst:
                    if isinstance(item, Mapping):
                        iid = _safe_get(item, "id")
                        if not _is_valid_id(iid):
                            continue
                        if isinstance(iid, str):
                            iid = iid.strip()
                        try:
                            hash(iid)
                        except TypeError:
                            continue
                        existing_ids.add(iid)

        # If posts is missing, try to create it; if immutable, catch and return 0
        if posts is None:
            try:
                state["posts"] = []
                posts = state["posts"]
            except Exception:
                return 0

        added = 0
        added_jobs = []
        for job in plan:
            if job["id"] not in existing_ids:
                posts.append(job)
                existing_ids.add(job["id"])
                added += 1
                added_jobs.append(job)
        _record_used_topics(state, added_jobs, ist_now)
        return added
    except Exception as e:
        if isinstance(state, dict):
            state["weeklyPlanError"] = (
                f"{type(e).__name__}: {e}")[:300]
        return 0

