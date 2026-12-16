"""FrameWala Effect Registry + 50-cooldown ledger (Phase A-C, 16 Dec 2026).

Phase A — registry: asal effects ka ek hi sach. Style effects
framewala_variety.STYLES se, recipe effects effect_recipe.AXES se
bante hain — yahan nakli naam invent nahi hote, isliye registry
kabhi asal code se alag nahi ho sakti. Sachhi seema: effect abhi
blueprint/topic star par hai, renderer har effect ko alag ffmpeg
filter se nahi chalata — har entry mein renderer="blueprint_only"
saaf likha hai, jhootha daava nahi.

Phase B — 50-cooldown ledger: state["effectCooldownLedger"] mein
har istemal hua effect seq ke saath darj hota hai. Pichhli 50
entry mein aaya effect dobara nahi chuna jayega jab tak koi aur
effect uplabdh hai. Recipe effects sirf 8 hain, isliye 50 ke
andar sab band ho jayein toh sabse purana (least-recently-used)
effect cooldown_relaxed=True ke saath chuna jata hai — deadlock
nahi, aur sach chhupaya bhi nahi jata. Combo-level last-60
cooldown effect_recipe mein pehle jaisa barkarar hai.

Phase C — UI/manifest sync: registry_snapshot() ek hi JSON-roop
hai jo channel_manifest aur app.js (EFFECT_REGISTRY) dono se
milta hai; test teeno ko barabar rakhta hai.
"""
import hashlib
import time

REGISTRY_VERSION = 1
COOLDOWN_WINDOW = 50
LEDGER_KEY = "effectCooldownLedger"
_LEDGER_CAP = 1000
_ENTRY_KEYS = {"effect_id", "style", "combo_key", "job_id", "seq", "at"}


def _label(effect_id):
    return effect_id.replace("_", " ").title()


def _build_registry():
    try:
        import framewala_variety
        import effect_recipe
    except ImportError:  # package roop se import ho toh
        from pipeline import framewala_variety, effect_recipe
    entries = []
    seen = set()
    for style in framewala_variety.STYLES:
        eid = style["effect"]
        if eid in seen:
            raise ValueError(f"duplicate effect id: {eid}")
        seen.add(eid)
        entries.append({
            "id": eid, "label": _label(eid), "kind": "style",
            "style": style["style"], "source": "framewala_variety",
            "renderer": "blueprint_only",
        })
    for eid in effect_recipe.AXES["effect"]:
        if eid in seen:
            raise ValueError(f"duplicate effect id: {eid}")
        seen.add(eid)
        entries.append({
            "id": eid, "label": _label(eid), "kind": "recipe",
            "style": None, "source": "effect_recipe",
            "renderer": "blueprint_only",
        })
    return entries


def list_effects(kind=None):
    """Registry ki copy; kind 'style'/'recipe' se chhant sakte ho."""
    if kind is not None and kind not in ("style", "recipe"):
        raise ValueError("kind sirf 'style' ya 'recipe' ho sakta hai")
    return [dict(e) for e in _build_registry()
            if kind is None or e["kind"] == kind]


def effect_ids(kind=None):
    return [e["id"] for e in list_effects(kind)]


def get_effect(effect_id):
    for entry in _build_registry():
        if entry["id"] == effect_id:
            return dict(entry)
    return None


def registry_snapshot():
    """UI/manifest sync ka ek hi roop (JSON-serializable)."""
    return {
        "version": REGISTRY_VERSION,
        "cooldown_window": COOLDOWN_WINDOW,
        "ledger_key": LEDGER_KEY,
        "effects": list_effects(),
    }


# --- Phase B: 50-cooldown ledger -------------------------------------

def _validate_ledger(state):
    if not isinstance(state, dict):
        raise ValueError("state must be dict")
    ledger = state.get(LEDGER_KEY)
    if ledger is None:
        return []
    if not isinstance(ledger, list) or len(ledger) > 5000:
        raise ValueError(f"{LEDGER_KEY} must be list of <=5000")
    known = set(effect_ids())
    for entry in ledger:
        if not isinstance(entry, dict):
            raise ValueError("ledger entry must be dict")
        if set(entry) - _ENTRY_KEYS:
            raise ValueError("ledger entry mein ajnabee key hai")
        if entry.get("effect_id") not in known:
            raise ValueError("ledger entry ka effect registry mein nahi")
        seq = entry.get("seq")
        if seq is not None and (isinstance(seq, bool)
                                 or not isinstance(seq, int) or seq < 0):
            raise ValueError("ledger seq galat hai")
    return ledger


def record_effect_use(state, effect_id, style=None, combo_key=None,
                      job_id=None, at=None):
    """Effect ka istemal ledger mein darj karo; entry wapas do."""
    ledger = _validate_ledger(state)
    if get_effect(effect_id) is None:
        raise ValueError(f"unknown effect: {effect_id!r}")
    for name, val in (("style", style), ("combo_key", combo_key),
                      ("job_id", job_id)):
        if val is not None and (not isinstance(val, str) or len(val) > 200):
            raise ValueError(f"{name} galat hai")
    seq = max([e.get("seq") or 0 for e in ledger], default=0) + 1
    entry = {"effect_id": effect_id, "style": style,
             "combo_key": combo_key, "job_id": job_id,
             "seq": seq, "at": int(at if at is not None else time.time())}
    if LEDGER_KEY not in state:
        state[LEDGER_KEY] = []
    state[LEDGER_KEY].append(entry)
    del state[LEDGER_KEY][:-_LEDGER_CAP]
    return dict(entry)


def recent_effect_ids(state, window=COOLDOWN_WINDOW):
    """Pichhli `window` ledger entry ke effect id (kram barkarar)."""
    if isinstance(window, bool) or not isinstance(window, int) \
            or not 1 <= window <= 5000:
        raise ValueError("window 1..5000 hona chahiye")
    ledger = _validate_ledger(state)
    return [e["effect_id"] for e in ledger[-window:]]


def blocked_effect_ids(state, window=COOLDOWN_WINDOW):
    return sorted(set(recent_effect_ids(state, window)))


def available_effect_ids(state, kind="recipe", window=COOLDOWN_WINDOW):
    blocked = set(blocked_effect_ids(state, window))
    return [eid for eid in effect_ids(kind) if eid not in blocked]


def pick_effect(state, kind="recipe", seed=""):
    """Cooldown se bahar ka effect chuno.

    Pichhli 50 entry wala effect tabhi chalega jab us kind ka har
    effect band ho — tab sabse purana istemal wala, aur
    cooldown_relaxed=True saaf bataya jayega.
    """
    if not isinstance(seed, str) or len(seed) > 200:
        raise ValueError("seed galat hai")
    available = available_effect_ids(state, kind)
    if available:
        ranked = sorted(available, key=lambda eid: hashlib.sha256(
            f"{seed}|{kind}|{eid}".encode()).hexdigest())
        return {"effect_id": ranked[0], "kind": kind,
                "cooldown_ok": True, "cooldown_relaxed": False}
    ledger = _validate_ledger(state)
    last_seen = {}
    for idx, entry in enumerate(ledger):
        last_seen[entry["effect_id"]] = idx
    candidates = effect_ids(kind)
    oldest = min(candidates, key=lambda eid: (
        last_seen.get(eid, -1),
        hashlib.sha256(f"{seed}|{kind}|{eid}".encode()).hexdigest()))
    return {"effect_id": oldest, "kind": kind,
            "cooldown_ok": False, "cooldown_relaxed": True}


def cooldown_status(state):
    """UI/report ke liye sachha haal — kuch chhupaya nahi."""
    ledger = _validate_ledger(state)
    return {
        "window": COOLDOWN_WINDOW,
        "total_recorded": len(ledger),
        "recent_effect_ids": recent_effect_ids(state),
        "blocked_effect_ids": blocked_effect_ids(state),
        "available_recipe_effect_ids": available_effect_ids(state, "recipe"),
        "available_style_effect_ids": available_effect_ids(state, "style"),
    }


def sync_snapshot(state=None):
    """Registry + ledger haal ek saath (manifest/UI sync)."""
    snap = registry_snapshot()
    snap["ledger"] = cooldown_status(state if state is not None else {})
    return snap
