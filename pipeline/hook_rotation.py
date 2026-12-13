"""#21 12-hook rotation system — ek hi hook andaaz baar-baar nahi.

12 hook type, har channel ke liye usi ki bhasha mein template.
Rotation niyam: cycle ke andar koi hook repeat nahi (12 ke 12 use
hone ke baad hi naya cycle), pichhle 3 hook naye cycle ki shuruaat
mein bhi nahi aayenge. Analytics winner hook ko cycle ke andar
pehle la sakta hai, par repeat phir bhi nahi — jeet ka matlab
usi andaaz par naya angle, copy nahi.
"""
import json, os, random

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
        "challenge": "72 ghante mein {topic} ka starter setup — dekho kaise",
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

def next_hook(channel, topic, history=None, analytics=None, seed=None):
    """history: pichhle hook id ki list (purana->naya). Analytics:
    {hook_id: score} — winner cycle mein pehle, repeat kabhi nahi."""
    if channel not in TEMPLATES:
        raise ValueError(f"channel galat: {channel}")
    history = list(history or [])
    used_in_cycle = []
    for h in reversed(history):
        if h in used_in_cycle:
            break
        used_in_cycle.append(h)
    if len(set(used_in_cycle)) >= len(HOOK_IDS):
        used_in_cycle = []
    recent = history[-3:]
    pool = [h for h in HOOK_IDS if h not in used_in_cycle]
    fresh = [h for h in pool if h not in recent] or pool
    scores = analytics or {}
    rng = random.Random(seed if seed is not None else f"{channel}:{topic}:{len(history)}")
    # Winner wazan: score zyada toh pehle, par 30% mauqa naye andaaz ko
    if scores and rng.random() > 0.3:
        hook = max(fresh, key=lambda h: scores.get(h, 0))
    else:
        hook = rng.choice(fresh)
    label = dict(HOOKS)[hook]
    return {"channel": channel, "hook_id": hook, "hook_label": label,
            "hook_line": TEMPLATES[channel][hook].format(topic=topic),
            "cycle_used": len(set(used_in_cycle)) + 1, "cycle_total": len(HOOK_IDS),
            "repeat_blocked": sorted(set(used_in_cycle))}

class HookState:
    """JSON file mein rotation history (Supabase/app se sync ho sakta hai)."""
    def __init__(self, path):
        self.path = path
        self.data = {}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                self.data = json.load(f)
    def pick(self, channel, topic, analytics=None, seed=None):
        r = next_hook(channel, topic, self.data.get(channel, []), analytics, seed)
        self.data.setdefault(channel, []).append(r["hook_id"])
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)
        return r
