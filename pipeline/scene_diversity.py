"""Generation-se-pehle alag-pan (run #78 design jad, 24 Dec 2026).

Kamzori ye thi: novelty/similarity jaanch generation ke BAAD hoti
thi, aur scene chunaav fixed tha (har kind ke 4 scene, har job
wahi kram) — same cheez bankar phasti thi, quota jal jata tha.
Ab generation se PEHLE har job ka scene/angle/composition history
se alag chuna jata hai: pichhle saare items (cross-channel bhi)
ke scene_signature ledger se takraav rok kar, seed/scene rotation
pakka. Baad wali similarity jaanch sakht barkarar hai — ye uski
jagah nahi, usse pehle ki rok hai.
"""
import hashlib

# Har channel/kind ke apne pool — jagah, composition, roshni, rang,
# prop. Sanyog hazaaron mein; history mein jo aa chuka woh nahi.
_POOLS = {
    "snap": {
        "location": ("concrete river steps in a small town",
                     "plain rooftop with water tank behind",
                     "village road with fields beside",
                     "small room near a window",
                     "hostel corridor in daytime",
                     "college building steps",
                     "tea stall bench by the road",
                     "park bench under a big tree",
                     "bus stop shelter in morning",
                     "courtyard of an old house"),
        "composition": ("medium shot at eye level",
                        "medium shot, subject centred",
                        "close shot at eye level",
                        "medium shot, slightly high angle",
                        "medium shot from the side",
                        "wide shot with subject left of frame"),
        "light": ("soft morning light", "bright midday light",
                  "warm late-afternoon light", "even daylight",
                  "overcast soft light"),
        "wardrobe": ("plain charcoal t-shirt", "blue buttoned shirt",
                     "navy hoodie", "dark kurta", "checked shirt",
                     "plain white shirt"),
        "prop": ("cup of chai beside him", "open notebook in hand",
                 "empty chair beside him", "bicycle leaning nearby",
                 "stack of books nearby", "paper envelope in hand"),
    },
    "editing": {
        "location": ("colourful wall in a street",
                     "old city lane with shopfronts",
                     "riverbank with rocky shore",
                     "night market with warm lights",
                     "garden with marigold flowers",
                     "mountain horizon under open sky",
                     "workshop with clay pots",
                     "rooftops under orange sky"),
        "composition": ("medium shot at eye level",
                        "wide shot, subject centred",
                        "close shot with detail filling frame",
                        "slightly high angle wide shot",
                        "low angle looking up",
                        "subject right of frame, space left"),
        "light": ("golden hour light", "bright midday light",
                  "soft morning light", "even daylight",
                  "warm evening light"),
        "wardrobe": ("natural colours", "warm tones", "cool tones",
                     "high contrast colours"),
        "prop": ("clear foreground subject", "layered depth",
                 "leading lines in frame", "reflections in frame"),
    },
    "ramtech": {
        "location": ("small shop counter", "cafe table corner",
                     "clinic reception desk", "salon chair area",
                     "garage workbench", "kirana store aisle",
                     "coaching classroom desk", "guest house lobby"),
        "composition": ("medium shot at eye level",
                        "wide shot of the workspace",
                        "close shot of hands and counter",
                        "slightly high angle"),
        "light": ("bright daylight", "warm indoor light",
                  "soft morning light", "even daylight"),
        "wardrobe": ("everyday work clothes", "plain shirt",
                     "apron over shirt"),
        "prop": ("phone on the counter", "register notebook open",
                 "calculator beside", "QR stand on counter"),
    },
}
_POOLS["song"] = _POOLS["snap"]
_POOLS["shayari"] = _POOLS["snap"]
_POOLS["bakchodi"] = _POOLS["snap"]


def _norm_sig(sig):
    """Channel prefix hata kar sanyog — cross-channel takkar (B3).
    Purani signature 'snap|loc|...' aur nayi 'loc|...' ek kasauti."""
    parts = str(sig or "").split("|")
    if len(parts) >= 6 and parts[0] in (
            "snap", "editing", "ramtech", "song", "shayari",
            "bakchodi"):
        parts = parts[1:]
    return "|".join(parts)


def _history_signatures(state):
    """Saare channel ke pichhle scene signature — cross-channel
    takkar bhi generation se pehle rukegi. Posts/jobs se sirf
    aakhiri 500 signature padho (state size/yaad seema, B3)."""
    sigs = set()
    if not isinstance(state, dict):
        return sigs
    for entry in (state.get("sceneDiversityLedger") or [])[-500:]:
        if isinstance(entry, dict) and entry.get("signature"):
            sigs.add(_norm_sig(entry["signature"]))
        elif isinstance(entry, str):
            sigs.add(_norm_sig(entry))
    for coll in ("posts", "generation_jobs"):
        items = state.get(coll) or []
        for item in items[-500:] if isinstance(items, list) else []:
            if isinstance(item, dict) and item.get("scene_signature"):
                sigs.add(_norm_sig(item["scene_signature"]))
    return sigs


def _existing_for_job(state, job_id, pools):
    """B1: wahi job dobara prepare/resume ho toh wahi sanyog —
    naya suffix pass photo ko dobara nahi banwayega, ledger
    entry bhi ek hi rahegi."""
    if not isinstance(state, dict) or not str(job_id or ""):
        return None
    for entry in reversed(state.get("sceneDiversityLedger") or []):
        if not isinstance(entry, dict):
            continue
        if str(entry.get("job_id") or "") != str(job_id):
            continue
        sig = str(entry.get("signature") or "")
        parts = _norm_sig(sig).split("|")
        dims = list(pools.items())
        if len(parts) < len(dims):
            return None
        picks = {name: parts[i] for i, (name, _v) in enumerate(dims)}
        return sig, picks
    return None


def pick_scene_diversity(state, channel, kind, job_id, topic="",
                         attempt=0, reserve=True):
    """History se alag scene sanyog chuno, ledger mein reserve karo.

    Deterministic shuruaat (job+topic hash), phir kram se aage —
    jo sanyog history mein hai woh kabhi nahi milega jab tak pool
    khatm na ho; pool khatm ho toh sabse purana dohraav seed badal
    kar (signature mein seed salt, photo phir bhi alag banegi).
    """
    key = str(kind or channel or "snap").lower()
    pools = _POOLS.get(key) or _POOLS.get(
        str(channel or "").lower()) or _POOLS["snap"]
    dims = list(pools.items())
    total = 1
    for _name, values in dims:
        total *= len(values)
    start = int(hashlib.sha256(
        f"{job_id}|{topic}|{attempt}".encode()).hexdigest()[:10],
        16) % total
    # B1: novelty-regen (attempt>0) par purana sanyog wahi takraav
    # dohraayega — naya sanyog chahiye. Wahi attempt resume par
    # wahi sanyog (pass photo dobara nahi).
    _prev_attempt = None
    if isinstance(state, dict):
        for _e in reversed(state.get("sceneDiversityLedger") or []):
            if isinstance(_e, dict) and str(
                    _e.get("job_id") or "") == str(job_id):
                _prev_attempt = _e.get("attempt", 0)
                break
    existing = (_existing_for_job(state, job_id, pools)
                if _prev_attempt in (None, attempt) else None)
    if existing is not None:
        signature, picks = existing
        suffix = (f"Scene setting: {picks['location']}, "
                  f"{picks['composition']}, {picks['light']}, "
                  f"{picks['wardrobe']}, {picks['prop']}. "
                  "This exact setting is chosen fresh for this job; "
                  "do not reuse a previous scene composition.")
        return {"signature": signature, "picks": picks,
                "prompt_suffix": suffix,
                "seed_salt": hashlib.sha256(
                    signature.encode()).hexdigest()[:12],
                "reused": True}
    seen = _history_signatures(state)
    chosen = None
    for step in range(total):
        n = (start + step) % total
        picks = {}
        m = n
        for name, values in dims:
            picks[name] = values[m % len(values)]
            m //= len(values)
        signature = "|".join(
            [picks[name] for name, _ in dims])
        if signature not in seen:
            chosen = (signature, picks)
            break
    if chosen is None:  # pool khatm: seed salt se photo alag pakki
        n = start
        picks = {}
        m = n
        for name, values in dims:
            picks[name] = values[m % len(values)]
            m //= len(values)
        signature = "|".join(
            [picks[name] for name, _ in dims]
            + [f"seed-{job_id}-{attempt}"])
        chosen = (signature, picks)
    signature, picks = chosen
    suffix = (f"Scene setting: {picks['location']}, "
              f"{picks['composition']}, {picks['light']}, "
              f"{picks['wardrobe']}, {picks['prop']}. "
              "This exact setting is chosen fresh for this job; "
              "do not reuse a previous scene composition.")
    seed_salt = hashlib.sha256(signature.encode()).hexdigest()[:12]
    if reserve and isinstance(state, dict):
        ledger = state.setdefault("sceneDiversityLedger", [])
        if isinstance(ledger, list):
            ledger.append({"signature": signature,
                           "channel": str(channel or key),
                           "job_id": str(job_id or ""),
                           "attempt": attempt})
            del ledger[:-500]  # aakhiri 500 yaad, state phule nahi
    return {"signature": signature, "picks": picks,
            "prompt_suffix": suffix, "seed_salt": seed_salt,
            "reserved": bool(reserve), "attempt": attempt,
            "channel": str(channel or key), "kind": key,
            "job_id": str(job_id or "")}


def commit_scene_diversity(state, div):
    """B1: combination tabhi reserve jab job asal chala aur photo/
    render raaste tak pahuncha. Skip/block/quota-wait par ledger
    entry 0. Wahi job+attempt dobara commit = ek hi entry."""
    if not isinstance(state, dict) or not isinstance(div, dict):
        return False
    sig = str(div.get("signature") or "")
    if not sig:
        return False
    ledger = state.setdefault("sceneDiversityLedger", [])
    if not isinstance(ledger, list):
        return False
    for e in ledger:
        if isinstance(e, dict) and e.get("signature") == sig \
                and str(e.get("job_id") or "") == str(
                    div.get("job_id") or ""):
            return True
    ledger.append({"signature": sig,
                   "channel": str(div.get("channel") or ""),
                   "job_id": str(div.get("job_id") or ""),
                   "attempt": div.get("attempt", 0)})
    del ledger[:-500]
    return True
