"""#21 12-hook rotation system — ek hi hook andaaz baar-baar nahi.

12 hook type, har channel ke liye usi ki bhasha mein template.
Rotation niyam: cycle ke andar koi hook repeat nahi (12 ke 12 use
hone ke baad hi naya cycle), pichhle 3 hook naye cycle ki shuruaat
mein bhi nahi aayenge. Analytics winner hook ko cycle ke andar
pehle la sakta hai, par repeat phir bhi nahi — jeet ka matlab
usi andaaz par naya angle, copy nahi.

HookState file handling:
- corrupt JSON -> ValueError, no silent reset.
- Existing file symlink -> ValueError, read/write refused.
- Write is atomic (tempfile + os.replace), history capped at last 200.
- Channel keys are canonicalized (stripped) everywhere.
- Topic control characters (bidi/zero-width) are cleaned.
- File size is checked; too large -> ValueError.
"""
import json, math, os, random, tempfile

HOOKS = [
    ("sawaal", "Sawaal se shuruaat"),
    ("ulta_sach", "Ulta sach pehle 2 second mein"),
    ("galti", "Galti jo sab karte hain"),
    ("pehle_baad", "Pehle-baad ka farak"),
    ("ek_shabd_rukna", "Ek shabd par rukna, phir baat"),
    ("number", "Number wala sach (asal number hi)"),
    ("kahani", "Chhoti kahani se shuruaat"),
    ("challenge", "Challenge / dare andaaz"),
    ("myth_buster", "Myth-buster: jo sab maante hain woh galat"),
    ("pov", "POV: dekhne wale ki nazar se"),
    ("secret_tip", "Ek chhoti setting/tip jo kaam badal de"),
    ("emotional_line", "Dil wali pehli line"),
]
HOOK_IDS = [h[0] for h in HOOKS]

TEMPLATES = {
    "snap": {
        "sawaal": "{topic} — kabhi tumhare saath hua hai?",
        "ulta_sach": "Sach ye hai, {topic} mein jeet usi ki hoti hai jo rukta nahi",
        "galti": "Sabse badi galti? {topic} ko halke mein lena",
        "pehle_baad": "Pehle {topic} bojh lagta tha, ab wahi taakat hai",
        "ek_shabd_rukna": "Intezaar… {topic} ki asal kahani yahi se shuru hoti hai",
        "number": "3 baatein jo {topic} ne sikha di",
        "kahani": "Ek raat, {topic}, aur ek faisla jo sab badal gaya",
        "challenge": "7 din {topic} par khade raho, phir dekho",
        "myth_buster": "Log kehte hain {topic} aasaan hai — jhooth hai",
        "pov": "POV: tum, {topic}, aur khaali kamra",
        "secret_tip": "Ek chhoti si aadat, {topic} ka poora khel badal degi",
        "emotional_line": "Dil ab bhi wahi atka hai — {topic}",
    },
    "ramtech": {
        "sawaal": "Aapke business mein {topic} ab bhi haath se hota hai?",
        "ulta_sach": "Website mehngi nahi hoti, {topic} ka nuksaan mehnga padta hai",
        "galti": "Ye galti roz hoti hai — {topic} mein parchi wala hisaab",
        "pehle_baad": "Pehle {topic} mein bheed aur galti, ab ek tap mein saaf",
        "ek_shabd_rukna": "Ek tap… aur {topic} ka kaam khatm",
        "number": "3 jagah jahan {topic} aapka paisa kha raha hai",
        "kahani": "Ek dukaan, {topic} ki pareshani, aur ek chhota system",
        "challenge": "{topic} ka starter setup — demo dekho kaise",
        "myth_buster": "Myth: {topic} ke liye bada software chahiye — nahi chahiye",
        "pov": "Customer ki nazar se {topic}: bina intezaar, seedha kaam",
        "secret_tip": "Ek setting on karo, {topic} ki aadhi galti khatm",
        "emotional_line": "Mehnat aapki, system hamara — {topic} aasaan ho jayega",
    },
    "editing": {
        "sawaal": "Raw shot dekh kar lagega ye {topic} ban sakta hai?",
        "ulta_sach": "Camera nahi, {topic} mein edit jeetata hai",
        "galti": "3 galtiyan jo {topic} ko pheeka kar deti hain",
        "pehle_baad": "Pehle pheeka, baad mein {topic} chamakta hua",
        "ek_shabd_rukna": "Ruko… ab dekho {topic} ka asal rang",
        "number": "Ek setting, {topic} mein poora farak",
        "kahani": "Ek shaam, ek shot, aur {topic} ki kahani",
        "challenge": "Beat par cut — {topic} ko taal par nachao",
        "myth_buster": "Myth: {topic} ke liye mehnga camera chahiye — galat",
        "pov": "Dulhan ki nazar se {topic} ka pal",
        "secret_tip": "Ye ek slider, {topic} ki jaan hai",
        "emotional_line": "Pal beet jata hai, {topic} use rok leta hai",
    },
}

MAX_HISTORY = 500
MAX_CHANNEL_HISTORY = 200
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB

# Unicode control characters to remove from topics
_TOPIC_CONTROL_CHARS = {
    '\u202e',  # RIGHT-TO-LEFT OVERRIDE
    '\u200b', '\u200c', '\u200d', '\u200e', '\u200f',  # zero-width
    '\ufeff',  # BOM
}

def _clean_control(text):
    return "".join(" " if ord(ch) < 32 or ord(ch) == 127 else ch for ch in text)

def _clean_topic_controls(topic):
    return "".join(ch for ch in topic if ch not in _TOPIC_CONTROL_CHARS)

def _validate_channel(channel):
    if not isinstance(channel, str) or not channel.strip():
        raise ValueError(f"channel galat: {channel!r}")
    channel = channel.strip()
    if channel not in TEMPLATES:
        raise ValueError(f"channel galat: {channel}")
    return channel

def _validate_topic(topic):
    if not isinstance(topic, str):
        raise TypeError("topic string hona chahiye")
    # First remove ASCII control chars (replace with space)
    topic = _clean_control(topic)
    # Then remove bidi/zero-width controls
    topic = _clean_topic_controls(topic)
    topic = topic.strip()
    if not topic:
        raise ValueError("topic blank hai")
    if len(topic) > 500:
        raise ValueError("topic 500 chars se bada hai")
    return topic

def _validate_seed(seed):
    if seed is None:
        return None
    if isinstance(seed, bool):
        raise TypeError("seed bool nahi ho sakta")
    if not isinstance(seed, (str, int)):
        raise TypeError("seed string ya integer hona chahiye")
    if isinstance(seed, int) and abs(seed) > 2 ** 63:
        raise ValueError("seed bahut bada hai")
    if isinstance(seed, str) and len(seed) > 10000:
        raise ValueError("seed string bahut lambi hai")
    return seed

def _normalize_history(history):
    if history is None:
        return []
    if not isinstance(history, list):
        raise TypeError("history list hona chahiye")
    out = []
    for h in history:
        if isinstance(h, str):
            h = h.strip()
            if h in HOOK_IDS:
                out.append(h)
    # Keep only the last MAX_HISTORY entries
    return out[-MAX_HISTORY:]

def _normalize_scores(analytics):
    if analytics is None or not isinstance(analytics, dict):
        return {}
    out = {}
    for hid, score in analytics.items():
        if hid not in HOOK_IDS:
            continue
        if isinstance(score, bool):
            s = 1.0 if score else 0.0
        elif isinstance(score, str):
            try:
                s = float(score.strip())
            except ValueError:
                s = 0.0
        elif isinstance(score, (int, float)):
            s = score
        else:
            s = 0.0
        if isinstance(s, float) and (math.isnan(s) or math.isinf(s)):
            s = 0.0
        out[hid] = max(0.0, min(float(s), 1e9))
    return out

def _derive_cycle(history):
    """Return the list of hooks already used in the current cycle.

    The cycle is derived from the history by walking backwards. If the
    last element repeats an element 12 positions earlier, that last element
    is the start of a new cycle (so only it is used). Otherwise, we take the
    longest suffix with no duplicates, but if that suffix has length 12, the
    cycle is full and we return an empty list (new cycle).
    """
    n = len(history)
    if n == 0:
        return []
    # Special case: last element is the first of a new cycle
    if n >= 13 and history[-1] == history[-13]:
        return [history[-1]]
    # General case: longest suffix with no duplicates, capped at 12
    seen = set()
    cycle = []
    for h in reversed(history):
        if h in seen:
            break
        seen.add(h)
        cycle.append(h)
        if len(cycle) == 12:
            break
    cycle.reverse()
    if len(cycle) == 12:
        return []  # full cycle -> new cycle starts
    return cycle

def next_hook(channel, topic, history=None, analytics=None, seed=None):
    """history: pichhle hook id ki list (purana->naya). Analytics:
    {hook_id: score} — winner cycle mein pehle, repeat kabhi nahi."""
    channel = _validate_channel(channel)
    topic = _validate_topic(topic)
    history = _normalize_history(history)
    analytics = _normalize_scores(analytics)
    seed = _validate_seed(seed)

    used_in_cycle = _derive_cycle(history)
    recent = history[-3:]
    pool = [h for h in HOOK_IDS if h not in used_in_cycle]
    fresh = [h for h in pool if h not in recent] or pool
    rng = random.Random(seed if seed is not None else f"{channel}:{topic}:{len(history)}")
    if analytics and rng.random() > 0.3:
        hook = max(fresh, key=lambda h: analytics.get(h, 0))
    else:
        hook = rng.choice(fresh)
    label = dict(HOOKS)[hook]
    return {"channel": channel, "hook_id": hook, "hook_label": label,
            "hook_line": TEMPLATES[channel][hook].format(topic=topic),
            "cycle_used": len(set(used_in_cycle)) + 1, "cycle_total": len(HOOK_IDS),
            "repeat_blocked": sorted(set(used_in_cycle))}

def _write_atomic(path, data):
    d = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".hook_state_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        # Re-check symlink before replace
        if os.path.islink(path):
            raise ValueError("symlink path allow nahi hai")
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass  # C49:CLEANUP
        raise

class HookState:
    """JSON file mein rotation history (Supabase/app se sync ho sakta hai).

    Corrupt JSON -> ValueError, no silent reset. Non-dict root -> ValueError.
    Channel value non-list -> skip. Non-str entries -> dropped.
    Channel keys are canonicalized (stripped) and merged.
    """

    def __init__(self, path):
        if not isinstance(path, str) or not path.strip():
            raise TypeError("path string hona chahiye")
        if os.path.islink(path):
            raise ValueError("symlink path allow nahi hai")
        if os.path.exists(path):
            if not os.path.isfile(path):
                raise ValueError("path regular file nahi hai")
            if os.path.getsize(path) > MAX_FILE_SIZE:
                raise ValueError("HookState file bahut badi hai")
            try:
                with open(path, encoding="utf-8") as f:
                    raw = json.load(f)
            except json.JSONDecodeError:
                raise ValueError("HookState JSON corrupt hai")
            if not isinstance(raw, dict):
                raise ValueError("HookState JSON root dict nahi hai")
            # Clean and canonicalize data
            cleaned = {}
            for ch, hist in raw.items():
                if not isinstance(ch, str):
                    continue
                try:
                    canon = _validate_channel(ch)
                except ValueError:
                    continue
                if not isinstance(hist, list):
                    continue
                norm = []
                for h in hist:
                    if isinstance(h, str):
                        h = h.strip()
                        if h in HOOK_IDS:
                            norm.append(h)
                norm = norm[-MAX_CHANNEL_HISTORY:]
                if canon in cleaned:
                    merged = cleaned[canon] + norm
                    cleaned[canon] = merged[-MAX_CHANNEL_HISTORY:]
                else:
                    cleaned[canon] = norm
            self.data = cleaned
            # If we removed anything, rewrite the file
            if cleaned != raw:
                _write_atomic(path, cleaned)
        else:
            self.data = {}
        self.path = path

    def pick(self, channel, topic, analytics=None, seed=None):
        channel = _validate_channel(channel)
        hist = self.data.get(channel, [])
        r = next_hook(channel, topic, hist, analytics, seed)
        new_hist = hist + [r["hook_id"]]
        new_hist = new_hist[-MAX_CHANNEL_HISTORY:]
        new_data = dict(self.data)
        new_data[channel] = new_hist
        # Write first, then update memory (rollback on failure)
        _write_atomic(self.path, new_data)
        self.data = new_data
        return r
