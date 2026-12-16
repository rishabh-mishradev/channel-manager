# Mercury Defect4 gate — ramtech_p0.py + snap_engine.py (15 Dec 2026)

Draft only — asal pipeline mein apply NAHI (apply worker alag chal raha hai). Posting locks band, kuch post nahi hua.

## Mercury kaam
- Pehla combined round length-truncated (20,799 token), phir alag-alag full-file draft (11,669 + 9,642), corrected micro rounds: spaced-phone PII (8,530), snap bool env (5,273 — manifest quota se bool leak bacha), bool-sanitize-before-quota (5,624). Kul 61,537 token.
- RamTech: gate non-dict/channel-missing fail-closed, 72-claim evasion (fullwidth/Devanagari/bahattar/3-din), PII spaced phone/email/UPI/GSTIN-lower/PAN/Aadhaar/card/secret-is + nested fields, real_demo exact-True only, ledger non-list ValueError (no silent reset), canonical length-prefix sig, repeat record no-append, weekly_seed malformed ValueError + repeat skip.
- Snap: signatures canonical, pick_plan kind normalize + unknown ValueError + shayari/song forced mode, history/topic/seed strict, frozen AXES, append_history non-list ValueError, nightly_limits bool/garbage default, clamp 50, song_cap kabhi >1 nahi.

## Muse verification (asal pipeline copy par)
- Independent probe 54/54 PASS (pehle 51/54: spaced phone + bool env fail; corrected rounds ke baad 54/54).
- Repo tests draft copy par: test_ramtech_p0 PASS, test_snap_engine PASS.
- Note: ramtech ledger sig canonicalization se purane sig badal sakte hain — apply se pehle persisted ledger compatibility jaanchna. gate channel-missing ab blocked hai (fail-closed) — caller jo bina channel bhejte hain woh rukenge, apply par jaanchna.

## FILE: pipeline/ramtech_p0.py (poori replacement)
```python
"""RamTech P0 (hardened):
- 72 ghante wala daava BAND (samay ka jhootha vaada nahi)
- Mockup = sirf CONCEPT, HOLD — asal screenshot/demo bina READY nahi
- Privacy masking gate: phone/email/UPI/password/GSTIN dikhe toh rok
- RamTech last-60 ledger (topic/hook/demo/CTA alag)
- Weekly 6 seed (alag topic, concept HOLD jab tak asal demo na mile)
- Approval fingerprint: approve ke baad badlav = approval bekaar
"""
import hashlib, re, unicodedata

COOLDOWN = 60

# --- normalization helpers ---
_ZERO_WIDTH = r"[\u200b-\u200f\ufeff]"
_WS = r"\s+"
_DEVANAGARI_DIGITS = str.maketrans('०१२३४५६७८९', '0123456789')

def _norm(text):
    """NFKC, zero-width removal, whitespace collapse, Devanagari digits -> ASCII."""
    if not isinstance(text, str):
        return ""
    t = unicodedata.normalize('NFKC', text)
    t = re.sub(_ZERO_WIDTH, "", t)
    t = re.sub(_WS, " ", t).strip()
    t = t.translate(_DEVANAGARI_DIGITS)
    return t

def _canon(s):
    """Canonical form for exact string comparisons (case/space/fullwidth/zero-width)."""
    return re.sub(_WS, "", _norm(s)).casefold()

def _flatten(value, depth=0):
    """Recursively yield strings from nested dict/list (bounded depth)."""
    if depth > 5:
        return
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _flatten(v, depth + 1)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _flatten(v, depth + 1)

def _nonempty_str_list(val):
    """Only non-empty string or list with at least one non-empty string."""
    if isinstance(val, str):
        return bool(val.strip())
    if isinstance(val, (list, tuple)):
        return any(isinstance(x, str) and x.strip() for x in val)
    return False

# --- anti-spectacular claims ---
# Matches 72 hours / three days etc. after normalization (fullwidth/zero-width/digits).
CLAIM_72 = re.compile(
    r"(?<![\w\d])(?:[0-9]{1,2}|seventy[- ]?two|bahattar|three)"
    r"[-.]?\s*(?:ghante|ghanta|hours?|hrs?|hour|din)(?![\w\d])",
    re.I,
)

def strip_72_claim(text):
    """72h daava hata kar imaandaar line."""
    if text is None:
        return ""
    t = _norm(str(text))
    t = CLAIM_72.sub("jaldi", t)
    return t.replace("jaldi mein site live", "site live, demo dekho") \
            .replace("jaldi mein live", "live demo dekho")

# --- PII patterns (work on normalized input) ---
_PII = [
    ("phone", re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9](?:[\s.-]?\d){9}(?!\d)")),
    ("email", re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")),
    ("upi", re.compile(r"[\w.-]+@(?:upi|ok\w+|paytm|ybl|ibl|axl)\b", re.I)),
    ("gstin", re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z]\d[A-Z\d]{2}\b", re.I)),
    ("pan", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("aadhaar", re.compile(r"\b\d{4}[ -]\d{4}[ -]\d{4}\b")),
    ("card", re.compile(r"\b(?:\d[ -]?){16}\b")),
    ("secret", re.compile(r"(password|passwd|api[_-]?key|token|otp)\s*[:=]\s*\S+", re.I)),
    ("secret_phrase", re.compile(r"\b(password|passwd|api[_-]?key|token|otp)\s+is\s+\S+", re.I)),
]

def privacy_scan(text):
    t = _norm(str(text or ""))
    hits = [name for name, rx in _PII if rx.search(t)]
    return {"ok": not hits, "hits": hits}

def mask_text(text):
    t = _norm(str(text or ""))
    for _n, rx in _PII:
        t = rx.sub("•••masked•••", t)
    return t

# --- gate ---
def gate(item):
    """RamTech job chalega ya HOLD. Wapas {ok, status, wajah}."""
    if not isinstance(item, dict):
        return {"ok": False, "status": "blocked", "wajah": "item must be dict"}

    ch = item.get("channel")
    if not isinstance(ch, str):
        return {"ok": False, "status": "blocked", "wajah": "channel missing/blank"}
    if _canon(ch) != "ramtech":
        return {"ok": True}

    _SCAN = ("title", "script", "caption", "description", "topic",
             "hook_line", "cta", "thumbnail_title", "on_screen_text",
             "lyrics", "lines", "visual_prompt", "image_prompt")

    def _field(k):
        return " ".join(_flatten(item.get(k)))

    blob = _norm(" ".join(_field(k) for k in _SCAN))
    if CLAIM_72.search(blob):
        return {"ok": False, "status": "blocked",
                "wajah": "72 ghante ka daava band hai — line badlo"}

    hits = []
    for k in _SCAN:
        r = privacy_scan(_field(k))
        hits.extend(f"{k}:{h}" for h in r["hits"])
    if hits:
        return {"ok": False, "status": "blocked",
                "wajah": "privacy masking gate: " + ",".join(hits)
                         + " dikh raha hai — asal text mask karo"}

    # real demo validation
    if item.get("real_demo") is True:
        real = True
    elif _nonempty_str_list(item.get("screenshot")) or _nonempty_str_list(item.get("screen_record")):
        real = True
    else:
        vs = item.get("visual_source")
        if isinstance(vs, str) and _canon(vs) in {"real", "screenshot", "screen_record", "live_demo"}:
            real = True
        else:
            real = False

    if not real:
        return {"ok": False, "status": "hold",
                "wajah": "mockup sirf CONCEPT hai — HOLD, asal "
                         "screenshot/screen-record mile tabhi READY"}

    return {"ok": True}

# --- signature helpers ---
def _norm_sig(s):
    """Canonical string for signatures: casefold + whitespace collapse + length-prefix."""
    t = _norm(str(s or ""))
    t = "".join(t.lower().split())  # collapse all whitespace
    return f"{len(t)}|{t}"

def _sig(*p):
    parts = (_norm_sig(x) for x in p)
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]

# --- ledger ---
def _ledger(state):
    """Validate state, merge old ramtechLedger into noveltyLedger."""
    if not isinstance(state, dict):
        raise ValueError("state must be a dict")

    if "noveltyLedger" in state and not isinstance(state["noveltyLedger"], list):
        raise ValueError("noveltyLedger must be a list")
    if "ramtechLedger" in state and not isinstance(state["ramtechLedger"], list):
        raise ValueError("ramtechLedger must be a list")

    led = state.setdefault("noveltyLedger", [])
    old = state.pop("ramtechLedger", [])
    for e in old:
        if isinstance(e, dict) and e not in led:
            led.append({"channel": "ramtech", **e})

    return [e for e in led
            if isinstance(e, dict) and _canon(e.get("channel")) == "ramtech"][-COOLDOWN:]

def ledger_check(state, topic="", hook="", demo="", cta=""):
    led = _ledger(state)
    cand = {"topic_sig": _sig(topic), "hook_sig": _sig(hook),
            "demo_sig": _sig(demo), "cta_sig": _sig(cta)}
    filled = [k for k, v in (("topic_sig", topic), ("hook_sig", hook),
              ("demo_sig", demo), ("cta_sig", cta))
              if _norm_sig(v) != "0|"]
    for e in led:
        if any(e.get(k) == cand[k] for k in filled):
            return {"ok": False, "wajah": "RamTech last-60 repeat", "sig": cand}
    return {"ok": True, "sig": cand}

def ledger_record(state, topic="", hook="", demo="", cta="", job_id=""):
    r = ledger_check(state, topic, hook, demo, cta)
    if not r["ok"]:
        return r

    led = state["noveltyLedger"]
    jid = _norm(job_id)
    if jid and any(isinstance(e, dict) and e.get("job_id") == jid for e in led):
        return r

    led.append({"channel": "ramtech", "job_id": jid, **r["sig"]})
    del led[:-2000]
    return r

# --- weekly seeds ---
WEEKLY_TOPICS = (
    ("cafe-qr", "Cafe QR ordering demo", "Comment DEMO"),
    ("billing", "Billing/POS parchi se system tak", "Comment BILLING"),
    ("website", "Chhote business ki website demo", "Comment WEBSITE"),
    ("crm", "Customer follow-up CRM demo", "Comment CRM"),
    ("clinic", "Clinic/lab appointment demo", "Comment CLINIC"),
    ("guesthouse", "Guest house booking demo", "Comment BOOKING"),
)

def weekly_seed(state, today=None):
    """Hafte ke 6 RamTech concept seed — duplicate nahi, sab HOLD
    (concept) jab tak asal demo na jude. Wapas seeded id list."""
    import datetime

    if not isinstance(state, dict):
        raise ValueError("state must be a dict")
    if "posts" in state and not isinstance(state["posts"], list):
        raise ValueError("posts must be a list")

    if today is None:
        today = datetime.date.today()
    if not isinstance(today, (datetime.date, datetime.datetime)):
        raise ValueError("today must be a date or datetime")

    iso = today.isocalendar()
    prefix = f"ramtech-{iso[0]}w{iso[1]:02d}-"
    have = {p.get("id") for p in state.get("posts") or []
            if isinstance(p, dict)}

    seeded = []
    for i, (slug, topic, cta) in enumerate(WEEKLY_TOPICS, 1):
        jid = f"{prefix}{i}-{slug}"
        if jid in have:
            continue
        chk = ledger_check(state, topic=topic, cta=cta)
        if not chk["ok"]:
            continue
        state.setdefault("posts", []).append({
            "id": jid, "channel": "ramtech",
            "platform": "PENDING_OWNER_DECISION", "destinations": [],
            "title": topic, "topic": topic, "cta": cta, "script": "",
            "description": "", "caption": "", "rights": "green",
            "status": "IDEA", "generation_status": "hold",
            "generation_kind": "reel", "reel_kind": "ramtech",
            "concept_only": True, "visual_source": "mockup_concept",
            "source": "weekly-6 seed (concept HOLD)",
            "ledger_ok": True, "requested_at": today.isoformat()})
        seeded.append(jid)
    return seeded

# --- approval (delegated, unchanged) ---
def approval_fingerprint(post, media_bytes=None):
    import channel_manifest
    return channel_manifest.approval_sha(post, media_bytes)

def approval_valid(post, media_bytes=None):
    import channel_manifest
    return channel_manifest.approval_valid(post, media_bytes)
```

## FILE: pipeline/snap_engine.py (poori replacement)
```python
"""SnapBakchod engine (ChatGPT plan amal, 14 Dec).

Visual modes alag-alag: real photo (shayari/song — painting BAN
barkarar), 2D comedy, two-character dialogue, typography, shayari,
song. Comedy engines alag. No-repeat: last 60 ka script/visual/audio
signature dobara nahi. Capacity: Snap 8 short/week (3 shayari+4 comedy+1 teaser) + 1 long/week.
System hi banata hai, haath se reel nahi.
"""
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


def _normalize_kind(kind):
    """Normalize kind: NFKC, strip, casefold; validate allowed values."""
    if kind is None:
        return None
    if not isinstance(kind, str):
        raise ValueError("kind must be a string or None")
    k = unicodedata.normalize("NFKC", kind).strip().casefold()
    if k in ("shayari", "song", "comedy", "bakchodi"):
        return k
    raise ValueError(f"unknown kind: {kind!r}")


def signatures(plan):
    """Script/visual/audio alag signature — teeno par no-repeat."""
    if not isinstance(plan, dict):
        raise ValueError("plan must be a dict")
    def h(*vals):
        parts = []
        for v in vals:
            if v is None:
                s = ""
            else:
                s = str(v).strip().casefold()
            parts.append(f"{len(s)}:{s}")
        return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]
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
            for i, (axis, vals) in enumerate(_FROZEN_AXES.items())}
    forced = _FROZEN_MODE.get(kind)
    if forced:
        plan["visual_mode"] = forced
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
    topic = ''.join(ch for ch in topic if ord(ch) >= 32 and ord(ch) != 127).strip()[:500]
    norm_kind = _normalize_kind(kind)

    if history is None:
        history = []
    elif not isinstance(history, list):
        raise ValueError("history must be a list or None")
    filtered = [x for x in history if isinstance(x, dict)][-COOLDOWN:]
    banned = {x.get(k) for x in filtered
              for k in ("script_sig", "visual_sig", "audio_sig", "combo_key")}

    for counter in range(20000):
        plan = _candidate(seed, counter, norm_kind, topic)
        if not ({plan["script_sig"], plan["visual_sig"],
                 plan["audio_sig"], plan["combo_key"]} & banned):
            plan["cooldown_ok"] = True
            return plan
    raise RuntimeError("snap cooldown mein plan nahi mila")


def append_history(state, plan):
    if not isinstance(state, dict):
        raise ValueError("state must be a dict")
    if not isinstance(plan, dict):
        raise ValueError("plan must be a dict")
    hist = state.get("snapHistory")
    if hist is None:
        hist = []
        state["snapHistory"] = hist
    elif not isinstance(hist, list):
        raise ValueError("snapHistory must be a list")
    entry = {k: plan.get(k) for k in
             tuple(_FROZEN_AXES) + ("script_sig", "visual_sig", "audio_sig",
                                    "combo_key", "topic")}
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
    elif not isinstance(env, dict):
        raise ValueError("env must be a dict or None")

    cap = weekly_capacity()
    # Base per-channel from manifest if available, else fallback defaults 3/2/2
    try:
        import channel_manifest as _cm2
        _mq = _cm2.nightly_quota({})["per_channel"]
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
