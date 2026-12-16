# Mercury draft — hook_rotation hardening (15 Dec 2026)

**Status: DRAFT, asal pipeline apply NAHI hua.** Posting taale band, kuch post/deploy/push/network/secrets/migration nahi.

## Gap (asal code probe se sabit)
- `HookState.pick(' snap ')` alag history key — wahi hook turant repeat (`galti`, `galti`).
- Cycle logic galat: history = 12 hook + pehla dobara (naya cycle shuru) par used reset, `cycle_used=1`, `repeat_blocked=[]` — naye cycle ka pehla hook pool se bahar hi nahi tha.
- Write fail par in-memory history badal jaati thi (state diverge).
- `HookState(directory)` par `IsADirectoryError` crash-type.
- Padded history entry `' sawaal '` drop — repeat ka raasta.
- Load par unknown channel/non-hook entry bache rehte, file size unbounded.
- Topic ka bidi/zero-width (U+202E aadi) `hook_line` mein jaata tha.
- `_write_atomic` mein fsync nahi, history/analytics cap nahi.

## Mercury rounds (low, max 65536, ek-ek call)
- Round 1 (36,329 token): poora module, test file gayab. Probe: whitespace-channel repeat band, cycle13 `cycle_used=2` + `repeat_blocked=['sawaal']`, cycle12 recent-3 blocked, padded history pehchana, directory `ValueError`, write-fail rollback `{}`, bidi saaf, 24-pick simulation cycle-repeat nahi, HOOKS/TEMPLATES asal se byte-same.
- Corrected round (5,220 token, sirf test file): **REJECT** — `HookState(dict)` invent API, 25/25 ERROR. Final test file Muse splice hai, module Mercury ka jaisa aaya waisa.

## Test (offline /tmp overlay, network-zero)
- Naya test **22/22 PASS** (socket guard ke saath bhi).
- Maujooda overlay: `test_master_checklist`, `test_backend_abc_14dec`, `test_data_apply_batch4_15dec` PASS (hook rotation + galat channel band samet).

## Behaviour badlav (owner ko batana hai)
- Channel canonical: `' snap '` = `'snap'` history; load par padded key merge, unknown channel drop.
- Padded history entry strip karke pehchana jayega.
- Topic ke bidi/zero-width character saaf (reject nahi).
- 10MB se badi state file `ValueError` (silent reset kabhi nahi); history cap 500, channel cap 200.
- Write fail par memory rollback; directory/FIFO path `ValueError`.

## Apply-ready
Haan, draft ke roop mein — poori file replacement `pipeline/hook_rotation.py` + naya test `pipeline/tests/test_hook_rotation_hardening_15dec.py`, phir poori suite Windows laptop samet + laptop copy/commit/push/CI. Live nightly hook rotation NOT VERIFIED.

## Draft module — pipeline/hook_rotation.py (poori replacement)
```python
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
            pass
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
```

## Draft test — pipeline/tests/test_hook_rotation_hardening_15dec.py (Muse splice)
```python
import json, math, os, tempfile, unittest
import hook_rotation as H

class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(); self.p = os.path.join(self.d.name, "s.json")
    def tearDown(self): self.d.cleanup()
    def test_ws_channel_no_repeat(self):
        st = H.HookState(self.p)
        r1 = st.pick("snap", "mohabbat", seed=1); r2 = st.pick(" snap ", "mohabbat", seed=1)
        self.assertNotEqual(r1["hook_id"], r2["hook_id"]); self.assertEqual(list(st.data), ["snap"])
    def test_load_merge_canonical(self):
        json.dump({" snap ": [" sawaal ", "junk"], "ajnabee": ["galti"], "snap": ["galti"]}, open(self.p, "w"))
        self.assertEqual(H.HookState(self.p).data, {"snap": ["sawaal", "galti"]})
    def test_cycle13(self):
        r = H.next_hook("snap", "x", history=H.HOOK_IDS + [H.HOOK_IDS[0]], seed=2)
        self.assertEqual(r["cycle_used"], 2); self.assertEqual(r["repeat_blocked"], ["sawaal"])
        self.assertNotEqual(r["hook_id"], "sawaal")
    def test_cycle12_fresh(self):
        r = H.next_hook("snap", "x", history=H.HOOK_IDS[:], seed=2)
        self.assertEqual(r["cycle_used"], 1); self.assertEqual(r["repeat_blocked"], [])
        self.assertNotIn(r["hook_id"], H.HOOK_IDS[-3:])
    def test_padded_history(self):
        r = H.next_hook("snap", "x", history=[" sawaal "], seed=1)
        self.assertEqual(r["repeat_blocked"], ["sawaal"]); self.assertNotEqual(r["hook_id"], "sawaal")
    def test_directory_valueerror(self):
        with self.assertRaises(ValueError): H.HookState(self.d.name)
    def test_write_fail_rollback(self):
        st = H.HookState(os.path.join(self.d.name, "no", "s.json"))
        with self.assertRaises(OSError): st.pick("snap", "x", seed=1)
        self.assertEqual(st.data, {})
    def test_bidi_cleaned(self):
        r = H.next_hook("snap", "a\u202eb", seed=1)
        self.assertNotIn("\u202e", r["hook_line"])
    def test_twelve_distinct(self):
        st = H.HookState(self.p); got = [st.pick("snap", "t%d" % i, seed=i)["hook_id"] for i in range(12)]
        self.assertEqual(len(set(got)), 12)
    def test_corrupt(self):
        open(self.p, "w").write("{bad")
        with self.assertRaises(ValueError): H.HookState(self.p)
    def test_symlink(self):
        open(self.p, "w").write("{}"); link = os.path.join(self.d.name, "l.json"); os.symlink(self.p, link)
        with self.assertRaises(ValueError): H.HookState(link)
    def test_bad_channel(self):
        with self.assertRaises(ValueError): H.next_hook("ajnabee", "x")
    def test_bad_topic(self):
        with self.assertRaises((TypeError, ValueError)): H.next_hook("snap", "  ")
    def test_bad_seed(self):
        with self.assertRaises(TypeError): H.next_hook("snap", "x", seed=True)
    def test_analytics_garbage(self):
        r = H.next_hook("snap", "x", analytics={"sawaal": math.nan, "galti": math.inf, "kahani": True, "pov": "3"}, seed=1)
        self.assertIn(r["hook_id"], H.HOOK_IDS)
    def test_deterministic(self):
        a = H.next_hook("snap", "x", history=["galti"], seed=7); b = H.next_hook("snap", "x", history=["galti"], seed=7)
        self.assertEqual(a, b)
    def test_no_repeat_in_cycle(self):
        h = []
        for i in range(12):
            r = H.next_hook("ramtech", "billing", history=h, seed=i)
            self.assertNotIn(r["hook_id"], h); h.append(r["hook_id"])
    def test_recent3_blocked_new_cycle(self):
        r = H.next_hook("editing", "wedding", history=H.HOOK_IDS[:], seed=3)
        self.assertNotIn(r["hook_id"], H.HOOK_IDS[-3:])
    def test_history_cap_entries(self):
        json.dump({"snap": ["sawaal"] * 500}, open(self.p, "w"))
        self.assertLessEqual(len(H.HookState(self.p).data["snap"]), 200)
    def test_unknown_history_dropped(self):
        r = H.next_hook("snap", "x", history=["junk", 123, None], seed=1)
        self.assertEqual(r["cycle_used"], 1)
    def test_templates_all_channels(self):
        for ch in ("snap", "ramtech", "editing"):
            r = H.next_hook(ch, "topic", seed=1); self.assertIn("topic", r["hook_line"])
    def test_persist_roundtrip(self):
        st = H.HookState(self.p); r = st.pick("snap", "x", seed=1)
        self.assertEqual(H.HookState(self.p).data["snap"], [r["hook_id"]])

if __name__ == "__main__":
    unittest.main()
```
