"""FrameWala rendered-effect registry + 50-reel cooldown ledger.

Recipe effects are rendered through Pillow. Each format/family/intensity
signature is recorded, while style ideas without a renderer remain
explicitly marked blueprint_only. The 8 families x 128 intensity values
provide 1,024 signatures and support the strict 50-output cooldown.
"""
import hashlib
import time

REGISTRY_VERSION = 2
COOLDOWN_WINDOW = 50
LEDGER_KEY = "effectCooldownLedger"
_LEDGER_CAP = 1000
_RENDER_VARIANTS = 128
_RENDER_SIGNATURE_PREFIX = "render:v1:"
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
            "renderer": "pillow",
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
        "rendered_effects_per_format": len(effect_ids("recipe"))
        * _RENDER_VARIANTS,
        "rendered_effect_pool_size": (
            len(_render_format_ids()) * len(effect_ids("recipe"))
            * _RENDER_VARIANTS),
        "effects": list_effects(),
    }


# --- Phase B: 50-cooldown ledger -------------------------------------

def _render_format_ids():
    try:
        import weekly_queue
    except ImportError:
        from pipeline import weekly_queue
    return {entry[0] for entry in weekly_queue.FRAMEWALA_FORMATS}


def pick_rendered_effect(state, format_id, seed=""):
    """Pick a rendered signature not used by the last 50 reel outputs."""
    if not isinstance(seed, str) or len(seed) > 200:
        raise ValueError("seed galat hai")
    if not isinstance(format_id, str) or format_id not in _render_format_ids():
        raise ValueError("unknown FrameWala format")

    ledger = _validate_ledger(state)
    recent = {
        entry["combo_key"] for entry in ledger[-COOLDOWN_WINDOW:]
        if isinstance(entry.get("combo_key"), str)
        and entry["combo_key"].startswith(_RENDER_SIGNATURE_PREFIX)
    }
    candidates = [
        {
            "effect_id": effect_id,
            "format": format_id,
            "variant": variant,
            "signature": (
                f"{_RENDER_SIGNATURE_PREFIX}{format_id}:"
                f"{effect_id}:{variant:03d}"),
            "renderer": "pillow",
        }
        for effect_id in effect_ids("recipe")
        for variant in range(_RENDER_VARIANTS)
    ]
    available = [item for item in candidates
                 if item["signature"] not in recent]
    if not available:
        raise RuntimeError(
            "50-reel effect cooldown cannot be met for this format")
    available.sort(key=lambda item: hashlib.sha256(
        f"{seed}|{item['signature']}".encode("utf-8")).hexdigest())
    return dict(available[0])


def record_rendered_effect(state, rendered_effect, job_id=None, at=None):
    """Record the exact rendered signature once the reel succeeds."""
    if not isinstance(rendered_effect, dict):
        raise ValueError("rendered_effect must be a dict")
    effect_id = rendered_effect.get("effect_id")
    format_id = rendered_effect.get("format")
    variant = rendered_effect.get("variant")
    expected = (
        f"{_RENDER_SIGNATURE_PREFIX}{format_id}:"
        f"{effect_id}:{variant:03d}"
        if isinstance(variant, int) and not isinstance(variant, bool)
        else None)
    if (format_id not in _render_format_ids()
            or effect_id not in effect_ids("recipe")
            or variant not in range(_RENDER_VARIANTS)
            or rendered_effect.get("signature") != expected
            or rendered_effect.get("renderer") != "pillow"):
        raise ValueError("rendered_effect signature is malformed")
    return record_effect_use(
        state, effect_id, style=format_id,
        combo_key=rendered_effect["signature"],
        job_id=job_id, at=at)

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
    recent = ledger[-COOLDOWN_WINDOW:]
    rendered_signatures = [
        entry["combo_key"] for entry in recent
        if isinstance(entry.get("combo_key"), str)
        and entry["combo_key"].startswith(_RENDER_SIGNATURE_PREFIX)
    ]
    return {
        "window": COOLDOWN_WINDOW,
        "total_recorded": len(ledger),
        "recent_effect_ids": recent_effect_ids(state),
        "blocked_effect_ids": blocked_effect_ids(state),
        "recent_rendered_signatures": rendered_signatures,
        "rendered_effects_per_format": len(effect_ids("recipe"))
        * _RENDER_VARIANTS,
        "rendered_effect_pool_size": (
            len(_render_format_ids()) * len(effect_ids("recipe"))
            * _RENDER_VARIANTS),
        "available_recipe_effect_ids": (
            effect_ids("recipe") if rendered_signatures
            else available_effect_ids(state, "recipe")),
        "available_style_effect_ids": available_effect_ids(state, "style"),
    }


def sync_snapshot(state=None):
    """Registry + ledger haal ek saath (manifest/UI sync)."""
    snap = registry_snapshot()
    snap["ledger"] = cooldown_status(state if state is not None else {})
    return snap
