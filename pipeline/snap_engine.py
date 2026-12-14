"""SnapBakchod engine (ChatGPT plan amal, 14 Dec).

Visual modes alag-alag: real photo (shayari/song — painting BAN
barkarar), 2D comedy, two-character dialogue, typography, shayari,
song. Comedy engines alag. No-repeat: last 60 ka script/visual/audio
signature dobara nahi. Capacity: Snap 8 short/week (3 shayari+4 comedy+1 teaser) + 1 long/week.
System hi banata hai, haath se reel nahi.
"""
import hashlib, json, time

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

def signatures(plan):
    """Script/visual/audio alag signature — teeno par no-repeat."""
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

def _candidate(seed, counter, kind=None, topic=""):
    h = hashlib.sha256(f"{seed}|snap|{counter}".encode()).digest()
    plan = {axis: vals[h[i] % len(vals)]
            for i, (axis, vals) in enumerate(AXES.items())}
    forced = MODE_FOR_KIND.get(kind)
    if forced:
        plan["visual_mode"] = forced
    plan["topic"] = topic
    plan.update(signatures(plan))
    plan["combo_key"] = hashlib.sha256(json.dumps(
        {k: plan[k] for k in AXES}, sort_keys=True).encode()).hexdigest()[:16]
    return plan

def pick_plan(history=None, seed="", kind=None, topic=""):
    """Last-60 script/visual/audio signature repeat band."""
    history = [x for x in (history or []) if isinstance(x, dict)][-COOLDOWN:]
    banned = {x.get(k) for x in history
              for k in ("script_sig", "visual_sig", "audio_sig", "combo_key")}
    # Mode rotation: sabse kam use mode aage (kind force ho toh wahi).
    for counter in range(20000):
        plan = _candidate(seed or "snap", counter, kind, topic)
        if not ({plan["script_sig"], plan["visual_sig"],
                 plan["audio_sig"], plan["combo_key"]} & banned):
            plan["cooldown_ok"] = True
            return plan
    raise RuntimeError("snap cooldown mein plan nahi mila")

def append_history(state, plan):
    hist = state.setdefault("snapHistory", [])
    entry = {k: plan.get(k) for k in
             tuple(AXES) + ("script_sig", "visual_sig", "audio_sig",
                            "combo_key", "topic")}
    entry["at"] = int(time.time())
    hist.append(entry)
    del hist[:-1000]
    return entry

def weekly_capacity():
    """Snap 8 short + 1 long/week -> roz ka hisaab (nightly limit)."""
    per_night = -(-WEEKLY_REELS // 7)  # ceil = 3
    return {"reels_per_week": WEEKLY_REELS, "long_per_week": WEEKLY_LONG,
            "reels_per_night": per_night,
            "long_per_night": 1}  # long sirf ek raat, baaki raat 0

def nightly_limits(env=None):
    """Nightly limit redesign: channel-quota based, env override.
    Snap manifest jobs_per_night (8 short/week), baaki channel 2-2, kul seema alag.
    Gaana cap quota ki wajah se 1 hi rahega."""
    env = env or {}
    cap = weekly_capacity()
    def _int(name, default):
        try:
            return max(0, int(env.get(name) or default))
        except ValueError:
            return default
    _mq = {}
    try:
        import channel_manifest as _cm2
        _mq = _cm2.nightly_quota(env)["per_channel"]
    except Exception:
        pass
    per_channel = {
        "snap": _int("SNAP_JOBS_PER_NIGHT", _mq.get("snap", cap["reels_per_night"])),
        "editing": _int("EDITING_JOBS_PER_NIGHT", _mq.get("editing", 2)),
        "ramtech": _int("RAMTECH_JOBS_PER_NIGHT", _mq.get("ramtech", 2)),
    }
    total = _int("GENERATION_JOBS_LIMIT", sum(per_channel.values()))
    if env.get("GENERATION_JOBS_LIMIT"):
        # Kul seema saaf set ho toh channel seema usse neeche na roke
        # (test/manual run), channel env alag se diya ho toh wahi.
        for ch, name in (("snap", "SNAP_JOBS_PER_NIGHT"),
                         ("editing", "EDITING_JOBS_PER_NIGHT"),
                         ("ramtech", "RAMTECH_JOBS_PER_NIGHT")):
            if not env.get(name):
                per_channel[ch] = total
    return {"per_channel": per_channel, "total": total,
            "song_cap": _int("ACE_SONGS_PER_NIGHT", 1),
            "weekly": cap}
