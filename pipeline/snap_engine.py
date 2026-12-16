"""SnapBakchod engine (ChatGPT plan amal, 14 Dec).

Visual modes alag-alag: real photo (shayari/song — painting BAN
barkarar), 2D comedy, two-character dialogue, typography, shayari,
song. Comedy engines alag. No-repeat: last 60 ka script/visual/audio
signature dobara nahi. Capacity: Snap 7 short/week (har din ek: 3 shayari+4 comedy) + 1 song long/week (Sunday short ke saath extra).
System hi banata hai, haath se reel nahi.
"""
from collections.abc import Mapping
import hashlib, json, time, copy
import unicodedata

VISUAL_MODES = ["real_photo", "animation_2d", "two_character",
                "typography", "shayari_photo", "song_video"]
COMEDY_ENGINES = ["student_life", "hostel", "exam_panic", "dost_bakchodi",
                  "ghar_wale", "paisa_tension", "phone_addiction",
                  "teacher_mimicry"]
AXES = {
    "visual_mode": VISUAL_MODES,
    "comedy_engine": COMEDY_ENGINES,
    "hook": ["ruk_jao", "ye_kya_hua", "sach_batao", "sirf_3_second",
             "relatable_hai", "aakhir_tak_dekho"],
    "audio_mood": ["phonk", "sad_ballad", "upbeat_pop", "lofi",
                   "dhol_beat", "piano_soft", "comedy_sting"],
    "thumbnail": ["big_word", "face_closeup", "split_frame",
                  "bold_border", "arrow_point", "text_only"],
    "pacing": ["fast_beat", "slow_hold", "word_by_word", "drop_sync"],
}
COOLDOWN = 60
try:
    import channel_manifest as _cm
    _sw = _cm.MANIFEST["channels"]["snap"]["weekly"]
    WEEKLY_REELS = sum(v for k, v in _sw.items() if k != "song_long_yt")
    WEEKLY_LONG = _sw["song_long_yt"]
except Exception:
    WEEKLY_REELS, WEEKLY_LONG = 8, 1

# Shayari/song hamesha asal photo (Rishabh niyam); 2D sirf comedy.
MODE_FOR_KIND = {"shayari": "shayari_photo", "song": "song_video",
                 "bakchodi": None, "comedy": None}

_FROZEN_AXES = {k: tuple(v) for k, v in AXES.items()}
_FROZEN_MODE = dict(MODE_FOR_KIND)

# Comedy-type kinds (including "snap" generic) get only these 4 visual modes.
_COMEDY_VISUAL_MODES = ("real_photo", "animation_2d", "two_character",
                        "typography")

# Valid kinds for snap channel.
_VALID_KINDS = frozenset(("shayari", "song", "comedy", "bakchodi", "snap"))

# Topic max length after canonicalization.
_MAX_TOPIC_LEN = 5000


def _canonical_topic(topic):
    """Canonicalize topic: NFKC, casefold, strip format/control chars,
    punctuation -> space, collapse spaces. Keeps letters/digits from
    all scripts (no transliteration)."""
    if topic is None:
        return ""
    s = unicodedata.normalize("NFKC", str(topic))
    s = s.casefold()
    out = []
    for ch in s:
        cat = unicodedata.category(ch)
        if cat in ("Cf", "Cc", "Cs"):
            continue
        if cat.startswith("P"):
            out.append(" ")
        else:
            out.append(ch)
    return " ".join("".join(out).split())


def _normalize_kind(kind):
    """Normalize kind: NFKC, strip, casefold; validate allowed values."""
    if kind is None:
        return None
    if not isinstance(kind, str):
        raise ValueError("kind must be a string or None")
    k = unicodedata.normalize("NFKC", kind).strip().casefold()
    if k in _VALID_KINDS:
        return k
    raise ValueError(f"unknown kind: {kind!r}")


def signatures(plan):
    """Script/visual/audio alag signature — teeno par no-repeat.
    Kind-aware: shayari/song script_sig uses kind, not comedy_engine.
    Topic is canonicalized before hashing."""
    if not isinstance(plan, dict):
        raise ValueError("plan must be a dict")

    # Validate kind if present (None is allowed).
    kind = plan.get("kind")
    if kind is not None:
        kind = _normalize_kind(kind)

    def h(*vals):
        parts = []
        for v in vals:
            if v is None:
                s = ""
            else:
                s = str(v).strip().casefold()
            parts.append(f"{len(s)}:{s}")
        return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]

    # For shayari/song, script identity depends on kind + topic, NOT comedy_engine.
    if kind in ("shayari", "song"):
        script_engine = kind
    else:
        script_engine = plan.get("comedy_engine")

    topic = _canonical_topic(plan.get("topic"))

    return {
        "script_sig": h(script_engine, plan.get("hook"), topic),
        "visual_sig": h(plan.get("visual_mode"), plan.get("thumbnail"),
                        plan.get("pacing")),
        "audio_sig": h(plan.get("audio_mood"), plan.get("pacing"),
                       plan.get("hook")),
    }


def _legacy_signatures(plan):
    """Batch-5 se pehle wala sig hash — purani persisted snapHistory
    se repeat pakadne ke liye (naya hash purane record se match
    nahi karega, isliye candidate ka legacy sig bhi jaanchte hain)."""
    def h(*vals):
        return hashlib.sha256("|".join(map(str, vals)).encode()).hexdigest()[:16]
    return {
        "script_sig": h(plan.get("comedy_engine"), plan.get("hook"),
                        plan.get("topic", "")),
        "visual_sig": h(plan.get("visual_mode"), plan.get("thumbnail"),
                        plan.get("pacing")),
        "audio_sig": h(plan.get("audio_mood"), plan.get("pacing"),
                       plan.get("hook")),
    }


def _is_valid_history_entry(entry):
    """Check if a history entry carries meaningful no-repeat info.
    Stored sigs must be 16-char hex (strip+casefold); axes must be in
    allowed sets; topic must be str/None. Junk entries return False."""
    if not isinstance(entry, dict):
        return False

    # Validate kind if present.
    kind = entry.get("kind")
    if kind is not None:
        if not isinstance(kind, str):
            return False
        try:
            _normalize_kind(kind)
        except ValueError:
            return False

    # Check stored signatures: must be 16-char hex (strip+casefold).
    sig_ok = False
    for k in ("script_sig", "visual_sig", "audio_sig", "combo_key"):
        v = entry.get(k)
        if v is not None:
            if not isinstance(v, str):
                return False
            s = v.strip().casefold()
            if len(s) != 16:
                return False
            try:
                int(s, 16)
            except ValueError:
                return False
            sig_ok = True

    # Check axes: values must be in allowed sets.
    axis_ok = False
    for axis, allowed in _FROZEN_AXES.items():
        v = entry.get(axis)
        if v is not None:
            if v not in allowed:
                return False
            axis_ok = True

    # Check topic: must be str or None.
    topic = entry.get("topic")
    if topic is not None and not isinstance(topic, str):
        return False

    return sig_ok or axis_ok


def _candidate(seed, counter, kind=None, topic=""):
    h = hashlib.sha256(f"{seed}|snap|{counter}".encode()).digest()
    plan = {axis: vals[h[i] % len(vals)]
            for i, (axis, vals) in enumerate(_FROZEN_AXES.items())}
    forced = _FROZEN_MODE.get(kind)
    if forced:
        plan["visual_mode"] = forced
    elif kind in ("comedy", "bakchodi", "snap"):
        plan["visual_mode"] = _COMEDY_VISUAL_MODES[
            h[0] % len(_COMEDY_VISUAL_MODES)]
    if kind is not None:
        plan["kind"] = kind
    plan["topic"] = topic
    plan.update(signatures(plan))
    plan["combo_key"] = hashlib.sha256(json.dumps(
        {k: plan[k] for k in _FROZEN_AXES}, sort_keys=True).encode()).hexdigest()[:16]
    return plan


def pick_plan(history=None, seed="", kind=None, topic=""):
    """Last-60 script/visual/audio signature repeat band."""
    if seed is None:
        seed = "snap"
    elif not isinstance(seed, str):
        raise ValueError("seed must be a string or None")
    if topic is None:
        topic = ""
    elif not isinstance(topic, str):
        raise ValueError("topic must be a string or None")
    topic = _canonical_topic(topic)
    if len(topic) > _MAX_TOPIC_LEN:
        raise ValueError(f"topic too long (max {_MAX_TOPIC_LEN} chars)")
    norm_kind = _normalize_kind(kind)

    if history is None:
        history = []
    elif not isinstance(history, list):
        raise ValueError("history must be a list or None")

    # Filter to valid entries, take last COOLDOWN valid ones.
    valid_history = [x for x in history if _is_valid_history_entry(x)]
    filtered = valid_history[-COOLDOWN:]

    banned = set()
    for x in filtered:
        # Stored sigs (normalized).
        for k in ("script_sig", "visual_sig", "audio_sig", "combo_key"):
            v = x.get(k)
            if isinstance(v, str):
                banned.add(v.strip().casefold())

        # Recompute new sigs from stored axes/topic/kind.
        entry_plan = {k: x.get(k) for k in _FROZEN_AXES}
        entry_plan["topic"] = x.get("topic", "")
        if "kind" in x:
            entry_plan["kind"] = x["kind"]
        new_sigs = signatures(entry_plan)
        banned.update(new_sigs.values())

        # Legacy sigs.
        legacy_sigs = _legacy_signatures(entry_plan)
        banned.update(legacy_sigs.values())

    for counter in range(20000):
        plan = _candidate(seed, counter, norm_kind, topic)
        _leg = _legacy_signatures(plan)
        if not ({plan["script_sig"], plan["visual_sig"],
                 plan["audio_sig"], plan["combo_key"],
                 _leg["script_sig"], _leg["visual_sig"],
                 _leg["audio_sig"]} & banned):
            plan["cooldown_ok"] = True
            return plan
    raise RuntimeError("snap cooldown mein plan nahi mila")


def append_history(state, plan):
    if not isinstance(state, dict):
        raise ValueError("state must be a dict")
    if not isinstance(plan, dict):
        raise ValueError("plan must be a dict")

    # Validate axes: all 6 present with allowed values.
    for axis, allowed in _FROZEN_AXES.items():
        val = plan.get(axis)
        if val not in allowed:
            raise ValueError(f"plan missing or invalid axis: {axis}")

    # Validate topic.
    topic = plan.get("topic")
    if topic is None:
        topic = ""
    elif not isinstance(topic, str):
        raise ValueError("topic must be a string or None")
    topic = _canonical_topic(topic)

    # Validate kind.
    kind = plan.get("kind")
    if kind is not None:
        kind = _normalize_kind(kind)

    # Recompute signatures from axes (don't trust plan's sigs).
    plan_copy = {k: plan[k] for k in _FROZEN_AXES}
    plan_copy["topic"] = topic
    if kind is not None:
        plan_copy["kind"] = kind
    sigs = signatures(plan_copy)

    hist = state.get("snapHistory")
    if hist is None:
        hist = []
        state["snapHistory"] = hist
    elif not isinstance(hist, list):
        raise ValueError("snapHistory must be a list")

    entry = {k: plan[k] for k in _FROZEN_AXES}
    entry["topic"] = topic
    if kind is not None:
        entry["kind"] = kind
    entry.update(sigs)
    entry["combo_key"] = hashlib.sha256(json.dumps(
        {k: entry[k] for k in _FROZEN_AXES}, sort_keys=True).encode()).hexdigest()[:16]
    entry["at"] = int(time.time())
    hist.append(copy.deepcopy(entry))
    del hist[:-1000]
    return entry


def weekly_capacity():
    """Snap 8 short + 1 long/week -> roz ka hisaab (nightly limit)."""
    per_night = -(-WEEKLY_REELS // 7)  # ceil = 3
    return {"reels_per_week": WEEKLY_REELS, "long_per_week": WEEKLY_LONG,
            "reels_per_night": per_night,
            "long_per_night": 1}  # long sirf ek raat, baaki raat 0


def _parse_env_int(env, name, default):
    """Parse env int: int/digit-str only; bool/float/garbage/negative -> default; clamp 50."""
    val = env.get(name)
    if val is None:
        return default
    if isinstance(val, bool):
        return default
    if isinstance(val, int):
        n = val
    elif isinstance(val, str):
        if val.strip().isdigit():
            n = int(val)
        else:
            return default
    else:
        return default
    if n < 0:
        return default
    return min(n, 50)


def nightly_limits(env=None):
    """Nightly limit redesign: channel-quota based, env override.
    Snap manifest jobs_per_night (8 short/week), baaki channel 2-2, kul seema alag.
    Gaana cap quota ki wajah se 1 hi rahega."""
    if env is None:
        env = {}
    elif not isinstance(env, Mapping):
        raise ValueError("env must be a dict or None")

    cap = weekly_capacity()
    # Base per-channel from manifest if available, else fallback defaults 3/2/2
    try:
        import channel_manifest as _cm2
        _mq = _cm2.nightly_quota(env)["per_channel"]
        base = (int(_mq.get("snap", 3)), int(_mq.get("editing", 2)),
                int(_mq.get("ramtech", 2)))
    except Exception:
        base = (3, 2, 2)

    per_channel = {
        "snap": _parse_env_int(env, "SNAP_JOBS_PER_NIGHT", base[0]),
        "editing": _parse_env_int(env, "EDITING_JOBS_PER_NIGHT", base[1]),
        "ramtech": _parse_env_int(env, "RAMTECH_JOBS_PER_NIGHT", base[2]),
    }
    total_default = sum(per_channel.values())
    total = _parse_env_int(env, "GENERATION_JOBS_LIMIT", total_default)

    if env.get("GENERATION_JOBS_LIMIT") is not None:
        for ch, name in (("snap", "SNAP_JOBS_PER_NIGHT"),
                         ("editing", "EDITING_JOBS_PER_NIGHT"),
                         ("ramtech", "RAMTECH_JOBS_PER_NIGHT")):
            if env.get(name) is None:
                per_channel[ch] = total

    for ch in per_channel:
        per_channel[ch] = min(per_channel[ch], 50)
    total = min(total, 50)

    song_cap = _parse_env_int(env, "ACE_SONGS_PER_NIGHT", 1)
    song_cap = min(song_cap, 1)

    return {"per_channel": per_channel, "total": total,
            "song_cap": song_cap, "weekly": cap}
