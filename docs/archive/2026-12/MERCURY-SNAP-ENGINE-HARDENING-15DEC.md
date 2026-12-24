# Mercury draft — snap_engine hardening (15 Dec 2026)

**Status: DRAFT, apply NAHI kiya.** Unapplied draft gin-ti: RealWorld WP4–8 (5) + real-photo + framewala-variety + official-trends + ye = **9**. Ek aur draft (10) ya repeat gap aate hi pehle apply lane chalegi (Rishabh niyam).

## Gap (probe se sabit, repeat nahi)
- kind comedy/bakchodi par visual_mode shayari_photo/song_video bhi aata tha (50 seed, saare 6 mode).
- kind="snap" par ValueError, jabki reel_factory KNOWN_KINDS mein "snap" hai aur snap channel par pick_plan(kind=kind) call hota hai.
- Topic canonical nahi: "exam panic" / double-space / "!" / zero-width / fullwidth / hyphen / bidi — sabke script_sig alag, wahi topic repeat.
- Stored sig uppercase ho toh wahi plan dobara; 60 junk dict asal entry ko last-60 se bahar dhakel dete the.
- append_history forged/khaali plan (None sigs) le leta tha.
- Shayari/song script_sig comedy_engine par nirbhar: wahi topic, alag engine = repeat pakda nahi.
- Topic 500 char par kat-ta tha, uske baad ka farak gayab.

## Mercury rounds (low, max 65536, ek-ek call, kul 72,289 token)
- R1 (44,210): module zyadatar sahi, 9 nayi jaanch PASS; chook — test_60 same-topic par namumkin (comedy script combo 8x6=48), junk sig "zz" valid gin kar pushout, signatures galat kind chupchaap.
- Corrected (28,079): teeno chook theek.

## Test (offline /tmp overlay, network-zero, asal pipeline untouched)
- Naya test 15/15 PASS, purana test_snap_engine PASS.
- Probe: junk pushout band, comedy mode sirf 4, snap kind chalta hai.

## Apply-ready
Poori file replacement (neeche) + naya test `pipeline/tests/test_snap_engine_hardening_15dec.py`, phir poori suite Windows laptop samet. Dhyaan: reel_factory snap_plan mein ab "kind" field aayega; append_history kind store karega; generation_jobs ka append try/except mein hai, galat plan par history nahi badlegi.

## Behaviour badlav (owner ko batana hai)
- Comedy/bakchodi/snap reel ko shayari_photo/song_video mode nahi milega.
- Plan ka topic canonical roop mein store hoga (chhote akshar, punctuation hata) — job ka asal topic nahi badalta.
- Ek hi topic par comedy script cooldown 48 par atak sakta hai: RuntimeError, chupchaap repeat nahi.
- Topic 5000 char se bada ValueError.
- Purani history: stored sig + axes se recompute + legacy, teeno se match; purane hash seedhe match nahi honge par recompute pakdega.
- Live reel par asar NOT VERIFIED.

## Draft module — pipeline/snap_engine.py (poori replacement)
```python
"""SnapBakchod engine (ChatGPT plan amal, 14 Dec).

Visual modes alag-alag: real photo (shayari/song — painting BAN
barkarar), 2D comedy, two-character dialogue, typography, shayari,
song. Comedy engines alag. No-repeat: last 60 ka script/visual/audio
signature dobara nahi. Capacity: Snap 8 short/week (3 shayari+4 comedy+1 teaser) + 1 long/week.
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
```

## Draft test — pipeline/tests/test_snap_engine_hardening_15dec.py
```python
"""Tests for snap_engine hardening."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import snap_engine as se
import hashlib, json


def test_comedy_modes():
    """Bug 1: comedy/bakchodi should only get 4 non-shayari/song modes."""
    comedy_modes = {"real_photo", "animation_2d", "two_character", "typography"}
    for kind in ("comedy", "bakchodi"):
        for i in range(50):
            plan = se.pick_plan(seed=f"test_comedy_{kind}_{i}", kind=kind)
            assert plan["visual_mode"] in comedy_modes, \
                f"{kind} got {plan['visual_mode']}"
    print("PASS: comedy/bakchodi modes restricted")


def test_snap_kind():
    """Bug 2: kind='snap' should work with 4 comedy modes."""
    comedy_modes = {"real_photo", "animation_2d", "two_character", "typography"}
    for i in range(50):
        plan = se.pick_plan(seed=f"test_snap_{i}", kind="snap")
        assert plan["visual_mode"] in comedy_modes, \
            f"snap got {plan['visual_mode']}"
    for bad in ("editing", "ramtech"):
        try:
            se.pick_plan(seed="test", kind=bad)
            assert False, f"kind={bad} should raise ValueError"
        except ValueError:
            pass
    print("PASS: snap kind works, editing/ramtech rejected")


def test_topic_canonical():
    """Bug 3: canonical topics produce same signatures."""
    variants = [
        "exam panic",
        "exam  panic",
        "exam panic!",
        "\u200bexam panic\u200b",
        "\ufeffexam panic\ufeff",
        "ＥＸＡＭ panic",
        "exam-panic",
        "\u202eexam panic\u202c",
    ]
    sigs = set()
    for t in variants:
        plan = se.pick_plan(seed="test_topic", kind="comedy", topic=t)
        sigs.add(plan["script_sig"])
    assert len(sigs) == 1, f"expected same sig, got {len(sigs)} different"

    # Devanagari letters preserved, danda -> space.
    plan = se.pick_plan(seed="test_deva", kind="comedy",
                        topic="क्या।हुआ")
    assert plan["topic"] == "क्या हुआ", \
        f"Devanagari/danda handling wrong: {plan['topic']!r}"
    print("PASS: topic canonicalization")


def test_history_sig_normalization():
    """Bug 4: stored uppercase sigs should block repeats."""
    plan = se.pick_plan(seed="test_case", kind="comedy", topic="topic1")
    state = {}
    entry = {k: plan[k] for k in se._FROZEN_AXES}
    entry["topic"] = plan["topic"]
    entry["kind"] = plan.get("kind")
    entry["script_sig"] = plan["script_sig"].upper()
    entry["visual_sig"] = plan["visual_sig"].upper()
    entry["audio_sig"] = plan["audio_sig"].upper()
    entry["combo_key"] = plan["combo_key"].upper()
    state["snapHistory"] = [entry]
    plan2 = se.pick_plan(history=state["snapHistory"], seed="test_case",
                          kind="comedy", topic="topic1")
    assert plan2["combo_key"] != plan["combo_key"], \
        "uppercase stored sig did not block repeat"
    print("PASS: stored sig normalization")


def test_valid_history_filtering():
    """Bug 5: 60 junk entries should not push out valid ones."""
    junk = [{"garbage": i, "foo": "bar"} for i in range(60)]
    plan = se.pick_plan(seed="test_junk", kind="comedy", topic="topic_junk")
    entry = {k: plan[k] for k in se._FROZEN_AXES}
    entry["topic"] = plan["topic"]
    entry["kind"] = plan.get("kind")
    entry["script_sig"] = plan["script_sig"]
    entry["visual_sig"] = plan["visual_sig"]
    entry["audio_sig"] = plan["audio_sig"]
    entry["combo_key"] = plan["combo_key"]
    history = [entry] + junk
    plan2 = se.pick_plan(history=history, seed="test_junk",
                          kind="comedy", topic="topic_junk")
    assert plan2["combo_key"] != plan["combo_key"], \
        "junk entries pushed valid entry out of cooldown window"
    print("PASS: valid history filtering")


def test_junk_sig_pushout():
    """Junk entries with bad sigs/axes should not push out valid ones."""
    plan = se.pick_plan(seed="test_junk_sig", kind="comedy", topic="topic_junk")
    entry = {k: plan[k] for k in se._FROZEN_AXES}
    entry["topic"] = plan["topic"]
    entry["kind"] = plan.get("kind")
    entry["script_sig"] = plan["script_sig"]
    entry["visual_sig"] = plan["visual_sig"]
    entry["audio_sig"] = plan["audio_sig"]
    entry["combo_key"] = plan["combo_key"]

    # Junk entries with bad sigs and bad axes.
    junk = [{"script_sig": "zz", "visual_mode": "bogus",
             "thumbnail": "x", "pacing": "y"} for _ in range(60)]

    history = [entry] + junk
    plan2 = se.pick_plan(history=history, seed="test_junk_sig",
                          kind="comedy", topic="topic_junk")
    assert plan2["combo_key"] != plan["combo_key"], \
        "junk sig entries pushed valid entry out of cooldown window"
    print("PASS: junk sig pushout blocked")


def test_signatures_invalid_kind():
    """signatures() should reject invalid kinds."""
    plan = {axis: se.AXES[axis][0] for axis in se.AXES}
    plan["kind"] = "editing"
    try:
        se.signatures(plan)
        assert False, "should raise ValueError for invalid kind"
    except ValueError:
        pass

    # None kind should work.
    plan["kind"] = None
    sigs = se.signatures(plan)
    assert "script_sig" in sigs
    print("PASS: signatures validates kind")


def test_append_history_validation():
    """Bug 6: append_history should validate and recompute sigs."""
    state = {}
    try:
        se.append_history(state, {"visual_mode": "real_photo"})
        assert False, "should raise ValueError for missing axes"
    except ValueError:
        pass
    assert "snapHistory" not in state, "state should not be modified"

    plan = {axis: se.AXES[axis][0] for axis in se.AXES}
    plan["visual_mode"] = "invalid_mode"
    try:
        se.append_history(state, plan)
        assert False, "should raise ValueError for bad axis value"
    except ValueError:
        pass

    plan = se.pick_plan(seed="test_append", kind="comedy", topic="topic_append")
    plan["script_sig"] = "forged_sig"
    plan["combo_key"] = "forged_combo"
    entry = se.append_history(state, plan)
    assert entry["script_sig"] != "forged_sig", \
        "append_history should recompute sigs"
    assert entry["combo_key"] != "forged_combo", \
        "append_history should recompute combo_key"
    recomputed = se.signatures(plan)
    assert entry["script_sig"] == recomputed["script_sig"]
    assert entry["visual_sig"] == recomputed["visual_sig"]
    assert entry["audio_sig"] == recomputed["audio_sig"]
    assert entry.get("kind") == "comedy"
    print("PASS: append_history validation and recomputation")


def test_shayari_song_script_sig():
    """Bug 7: shayari/song script_sig should not depend on comedy_engine."""
    p1 = se.pick_plan(seed="test_shayari_1", kind="shayari", topic="dil")
    p2 = se.pick_plan(seed="test_shayari_2", kind="shayari", topic="dil")
    p1["hook"] = "ruk_jao"
    p2["hook"] = "ruk_jao"
    p1["comedy_engine"] = "student_life"
    p2["comedy_engine"] = "hostel"
    s1 = se.signatures(p1)
    s2 = se.signatures(p2)
    assert s1["script_sig"] == s2["script_sig"], \
        "shayari script_sig should not depend on comedy_engine"

    # Comedy should still depend on comedy_engine.
    p3 = se.pick_plan(seed="test_comedy_sig_1", kind="comedy", topic="exam")
    p4 = se.pick_plan(seed="test_comedy_sig_2", kind="comedy", topic="exam")
    p3["hook"] = "ruk_jao"
    p4["hook"] = "ruk_jao"
    p3["comedy_engine"] = "student_life"
    p4["comedy_engine"] = "hostel"
    s3 = se.signatures(p3)
    s4 = se.signatures(p4)
    assert s3["script_sig"] != s4["script_sig"], \
        "comedy script_sig should depend on comedy_engine"
    print("PASS: shayari/song script_sig kind-aware")


def test_backward_compat_history():
    """Bug 8: old stored history should still block repeats."""
    plan = se.pick_plan(seed="test_old", kind=None, topic="old_topic")
    old_entry = {k: plan[k] for k in se._FROZEN_AXES}
    old_entry["topic"] = plan["topic"]
    old_entry["script_sig"] = plan["script_sig"]
    old_entry["visual_sig"] = plan["visual_sig"]
    old_entry["audio_sig"] = plan["audio_sig"]
    old_entry["combo_key"] = plan["combo_key"]
    old_entry.pop("kind", None)
    plan2 = se.pick_plan(history=[old_entry], seed="test_old",
                          kind=None, topic="old_topic")
    assert plan2["combo_key"] != plan["combo_key"], \
        "old history entry did not block repeat"
    print("PASS: backward compat with old history")


def test_topic_length_cap():
    """Bug 9: topic cap increased to 5000, longer raises ValueError."""
    long_topic = "a" * 5000
    plan = se.pick_plan(seed="test_long", kind="comedy", topic=long_topic)
    assert plan["topic"] == long_topic
    try:
        se.pick_plan(seed="test_long", kind="comedy", topic="a" * 5001)
        assert False, "should raise ValueError for topic > 5000 chars"
    except ValueError:
        pass
    print("PASS: topic length cap")


def test_60_no_repeat():
    """Old behavior: last 60 plans don't repeat.
    Note: ek hi topic par comedy script cooldown 48 par atak sakta hai
    (8 comedy_engine x 6 hook = 48 unique script_sig), RuntimeError
    aayega. Isliye har plan ka seed aur topic alag rakha gaya hai."""
    state = {"snapHistory": []}
    combo_keys = []
    for i in range(65):
        plan = se.pick_plan(history=state["snapHistory"],
                            seed=f"snap-{i}",
                            kind="comedy", topic=f"topic-{i}")
        combo_keys.append(plan["combo_key"])
        se.append_history(state, plan)
    assert len(set(combo_keys[:60])) == 60, \
        "first 60 plans should be unique"
    assert combo_keys[60] != combo_keys[0], \
        "plan 61 should not equal plan 1 (still in window)"
    print("PASS: 60 no-repeat")


def test_shayari_song_mode():
    """Old behavior: shayari->shayari_photo, song->song_video."""
    for i in range(20):
        plan = se.pick_plan(seed=f"test_shayari_mode_{i}",
                            kind="shayari", topic="dil")
        assert plan["visual_mode"] == "shayari_photo"
        plan = se.pick_plan(seed=f"test_song_mode_{i}",
                            kind="song", topic="gaana")
        assert plan["visual_mode"] == "song_video"
    print("PASS: shayari/song modes forced")


def test_nightly_total_7():
    """Old behavior: nightly total is 7 (3+2+2)."""
    limits = se.nightly_limits({})
    assert limits["total"] == 7, \
        f"expected total 7, got {limits['total']}"
    assert limits["per_channel"]["snap"] == 3
    assert limits["per_channel"]["editing"] == 2
    assert limits["per_channel"]["ramtech"] == 2
    print("PASS: nightly total 7")


def test_append_combo_match():
    """Old behavior: append_history stores matching combo_key."""
    plan = se.pick_plan(seed="test_append_combo", kind="comedy",
                        topic="topic_combo")
    state = {}
    entry = se.append_history(state, plan)
    expected = hashlib.sha256(json.dumps(
        {k: plan[k] for k in se._FROZEN_AXES}, sort_keys=True).encode()
    ).hexdigest()[:16]
    assert entry["combo_key"] == expected
    assert entry["combo_key"] == plan["combo_key"]
    print("PASS: append combo match")


def main():
    test_comedy_modes()
    test_snap_kind()
    test_topic_canonical()
    test_history_sig_normalization()
    test_valid_history_filtering()
    test_junk_sig_pushout()
    test_signatures_invalid_kind()
    test_append_history_validation()
    test_shayari_song_script_sig()
    test_backward_compat_history()
    test_topic_length_cap()
    test_60_no_repeat()
    test_shayari_song_mode()
    test_nightly_total_7()
    test_append_combo_match()
    print("ALL TESTS PASS")


if __name__ == "__main__":
    main()
```
