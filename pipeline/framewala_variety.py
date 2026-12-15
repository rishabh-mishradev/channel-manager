"""FrameWala variety engine — har reel unique (Rishabh brief).

Sirf before-after ki bandish khatm. Har reel ka editing style, effect,
thumbnail pattern, song mood aur reference pattern alag hoga; history
mein jo combo ban chuka hai woh repeat nahi hoga (dedupe). System
khud chunta hai — haath se reel nahi banti.
"""
import copy, hashlib, json, re, time

# Internal canonical copy (tamper-proof)
_STYLES = [
    {"style": "animation_2d", "label": "2D Animation",
     "effect": "frame_by_frame_pop", "thumbnail": "bold_character_cutout",
     "song_mood": "upbeat_pop_beat", "reference": "beat_drop_character_intro",
     "lines": ["Photo se animation tak", "Har frame haath ka kamaal",
               "2D mein jaan aa gayi", "Apni photo bhejo, reel banao"]},
    {"style": "lyric_typography", "label": "Lyric Typography",
     "effect": "kinetic_word_pop", "thumbnail": "big_word_stack",
     "song_mood": "sad_romantic_ballad", "reference": "word_by_word_lyric_reveal",
     "lines": ["Har shabd beat par", "Lyrics jo dikhe bhi, sune bhi",
               "Typography hi hero hai", "Apna gaana bhejo, reel banao"]},
    {"style": "pencil_art", "label": "Pencil Art",
     "effect": "sketch_stroke_reveal", "thumbnail": "half_sketch_half_photo",
     "song_mood": "soft_piano", "reference": "pencil_stroke_timelapse",
     "lines": ["Photo pencil mein badli", "Har line ek kahani",
               "Sketch se asal tak", "Apni photo bhejo, reel banao"]},
    {"style": "portrait_edit", "label": "Portrait Edit",
     "effect": "glow_skin_tone_grade", "thumbnail": "face_closeup_glow",
     "song_mood": "dreamy_slow_beat", "reference": "portrait_glow_transition",
     "lines": ["Portrait mein naya glow", "Skin tone, roshni, sab perfect",
               "Ek edit, poora farak", "Apni photo bhejo, reel banao"]},
    {"style": "wedding_cinematic", "label": "Wedding Cinematic",
     "effect": "slow_motion_film_grain", "thumbnail": "couple_golden_frame",
     "song_mood": "wedding_instrumental", "reference": "cinematic_slow_entry",
     "lines": ["Shaadi ka cinematic pal", "Slow motion, golden roshni",
               "Film jaisi yaadein", "Apni wedding clip bhejo"]},
    {"style": "haldi_edit", "label": "Haldi Edit",
     "effect": "yellow_splash_beat_cut", "thumbnail": "haldi_yellow_burst",
     "song_mood": "haldi_dhol_beat", "reference": "haldi_color_splash_cuts",
     "lines": ["Haldi ka peela rang", "Beat par har cut",
               "Masti full, edit full", "Apni haldi clip bhejo"]},
    {"style": "color_grade", "label": "Color Grade",
     "effect": "lut_swipe_grade", "thumbnail": "grade_swatch_strip",
     "song_mood": "lofi_chill", "reference": "lut_before_after_swipe",
     "lines": ["Ek grade, naya mood", "Rang bolte hain",
               "LUT ka kamaal dekho", "Apni clip bhejo, reel banao"]},
    {"style": "vn_template", "label": "VN Template",
     "effect": "template_beat_sync", "thumbnail": "template_grid_preview",
     "song_mood": "trending_reel_audio", "reference": "vn_template_beat_sync",
     "lines": ["Template ready hai", "Beat sync perfect",
               "Photo daalo, reel taiyaar", "Apni photo bhejo, reel banao"]},
    {"style": "party_edit", "label": "Party Edit",
     "effect": "confetti_beat_burst", "thumbnail": "party_neon_frame",
     "song_mood": "party_dj_beat", "reference": "party_drop_cuts",
     "lines": ["Party ka full dhamaka", "Beat par confetti barsa",
               "Har pal celebration", "Apni party clip bhejo"]},
    {"style": "before_after", "label": "Before After",
     "effect": "slider_split_reveal", "thumbnail": "split_before_after",
     "song_mood": "phonk_beat", "reference": "slider_reveal_drop",
     "lines": ["Ye thi raw photo", "Ye hai edited wali",
               "Farak sirf ek click ka hai", "Apni photo bhejo, reel banao"]},
]

# Exposed copy (public API)
STYLES = copy.deepcopy(_STYLES)

_RECIPE_AXES = {
    "effect": ["beat_pop", "zoom_punch", "glitch_cut", "smooth_slide",
               "spin_reveal", "mask_wipe", "flash_cut", "slow_push"],
    "transition": ["whip_pan", "crossfade", "match_cut", "spin_blur",
                   "slide_up", "zoom_through"],
    "thumbnail": ["big_word", "face_closeup", "split_frame",
                  "bold_border", "arrow_point", "before_after_tag"],
    "song_mood": ["phonk", "sad_ballad", "upbeat_pop", "lofi",
                  "dhol_beat", "piano_soft"],
    "hook": ["farak_dekho", "ruk_jao", "ye_kya_hua", "sirf_3_second",
             "photo_bhejo", "edit_ka_kamaal"],
    "pacing": ["fast_beat", "slow_hold", "word_by_word", "drop_sync"],
}

_VALID_STYLE_NAMES = {s["style"] for s in _STYLES}
_STYLE_BY_NAME = {s["style"]: s for s in _STYLES}


def _is_str(s):
    return type(s) is str


def _no_control(s):
    return not any(ord(c) < 32 or ord(c) == 127 for c in s)


def _check_str(s, name, maxlen, allow_empty=True, blank_ok=False):
    if not _is_str(s):
        raise ValueError(f"{name} must be a string")
    if not allow_empty and (not s or not s.strip()):
        raise ValueError(f"{name} must not be blank")
    if len(s) > maxlen:
        raise ValueError(f"{name} too long")
    if not _no_control(s):
        raise ValueError(f"{name} contains control characters")


def _valid_hex(h):
    return _is_str(h) and len(h) == 16 and all(c in '0123456789abcdef' for c in h)


def _parse_history_entry(entry):
    if _is_str(entry):
        if entry in _VALID_STYLE_NAMES:
            return ('style', entry, None, None, None)
        if _valid_hex(entry):
            return ('key', None, entry, None, None)
        raise ValueError("Invalid history string entry")
    if isinstance(entry, dict):
        for k in entry:
            if not _is_str(k):
                raise ValueError("History dict keys must be strings")
        style = entry.get('style')
        cat = entry.get('category')
        if style is not None and cat is not None and style != cat:
            raise ValueError("category and style disagree")
        chosen = style if style is not None else cat
        if chosen is not None and chosen not in _VALID_STYLE_NAMES:
            raise ValueError("Unknown category/style")
        ck = entry.get('combo_key')
        if ck is not None and not _valid_hex(ck):
            raise ValueError("Invalid combo_key")
        axes = {}
        any_axis = False
        for axis in _RECIPE_AXES:
            if axis in entry:
                any_axis = True
                val = entry[axis]
                if val not in _RECIPE_AXES[axis]:
                    raise ValueError(f"Invalid {axis}")
                axes[axis] = val
        if any_axis and chosen is None:
            raise ValueError("Axes present without category/style")
        recomputed = None
        if any_axis and chosen is not None and all(axis in axes for axis in _RECIPE_AXES):
            candidate = {"category": chosen}
            candidate.update(axes)
            recomputed = _recipe_key_from_axes(candidate)
            if ck is not None and recomputed != ck:
                raise ValueError("combo_key does not match recomputed")
        nested = entry.get('recipe')
        if nested is not None:
            if not isinstance(nested, dict):
                raise ValueError("recipe must be a dict")
            nck = nested.get('combo_key')
            if nck is not None:
                if not _valid_hex(nck):
                    raise ValueError("Invalid nested combo_key")
                if ck is not None and nck != ck:
                    raise ValueError("Nested combo_key mismatch")
        if chosen is None and ck is None:
            raise ValueError("History dict missing category/style and combo_key")
        return ('dict', chosen, ck, axes, recomputed)
    raise ValueError("Invalid history entry")


def _validate_history(history):
    if history is None:
        return []
    if not isinstance(history, (list, tuple)):
        raise ValueError("history must be list/tuple")
    if len(history) > 5000:
        raise ValueError("history too long")
    return [_parse_history_entry(e) for e in history]


def _recipe_key_from_axes(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:16]


def combo_key(pick):
    if not isinstance(pick, dict):
        raise ValueError("pick must be dict")
    style = pick.get('style')
    if style not in _VALID_STYLE_NAMES:
        raise ValueError("unknown style")
    canon = _STYLE_BY_NAME[style]
    ref = pick.get('reference')
    if ref != canon['reference']:
        raise ValueError("invalid reference")
    for axis in ("effect", "thumbnail", "song_mood"):
        val = pick.get(axis)
        if not _is_str(val):
            raise ValueError(f"missing/invalid {axis}")
        if val != canon[axis] and val not in _RECIPE_AXES[axis]:
            raise ValueError(f"invalid {axis}")
    # ensure all required keys are present
    required = ("style", "effect", "thumbnail", "song_mood", "reference")
    for k in required:
        if k not in pick:
            raise ValueError(f"missing {k}")
    data = {k: pick[k] for k in required}
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:16]


def pick_next(history=None, seed=""):
    _check_str(seed, "seed", 200, allow_empty=True)
    parsed_history = _validate_history(history)

    used_keys = set()
    used_styles = []
    for kind, style, ck, axes, recomputed in parsed_history:
        if kind == 'key':
            used_keys.add(ck)
        elif kind == 'dict':
            if style is not None:
                used_styles.append(style)
            if recomputed is not None:
                used_keys.add(recomputed)
            elif ck is not None:
                used_keys.add(ck)
        elif kind == 'style':
            used_styles.append(style)

    fresh = [s for s in _STYLES if combo_key(s) not in used_keys]
    pool = fresh or list(_STYLES)

    def rank(s):
        tie = hashlib.sha256((seed + s["style"]).encode()).hexdigest()
        return (used_styles.count(s["style"]), tie)

    selected = sorted(pool, key=rank)[0]
    pick = copy.deepcopy(selected)

    try:
        import effect_recipe
        recipe = effect_recipe.pick_recipe(history, category=pick["style"], seed=seed)
        pick.update({k: recipe[k] for k in (
            "effect", "transition", "thumbnail", "song_mood", "hook", "pacing")})
        pick["recipe"] = recipe
        pick["combo_key"] = recipe["combo_key"]
    except (ImportError, ModuleNotFoundError):
        pick["combo_key"] = combo_key(pick)

    pick["unique"] = pick["combo_key"] not in used_keys
    return pick
