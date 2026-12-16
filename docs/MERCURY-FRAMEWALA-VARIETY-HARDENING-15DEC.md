# MERCURY FRAMEWALA-VARIETY HARDENING — 15 Dec 2026 (draft, apply NAHI)

Gap (probe sabit, RealWorld WP4-8 + real-photo ke baad agla untouched): (1) key-only history par `pick_next` wahi style+combo_key repeat deta tha (portrait_edit d9b3b752398765b0, unique=False par caller reel_factory unique check nahi karta) — jad effect_recipe mein kind='key' recent/banned mein aata hi nahi tha aur framewala used_keys mein style-key/recipe-key mile hue the. (2) Har style ki fallback lines fix 4, chakkar 10 — dynamic engine fail par har 10vi reel wahi script, owner niyam (repeat 50+ ke baad, last-60) ke khilaf.

Mercury rounds (low, max 65536, ek-ek call): R1 72,355 token khaali (reasoning budget, 0 char), R2 35,946 (module sahi, patch adhoora + test chook), R3 corrected 6,122 (pick_recipe sahi, test invented import — Muse test-splice se theek). Kul 114,423 token.

Muse overlay jaanch (/tmp, asal pipeline apply nahi): key-only ab alag combo ac87ecdabe03b5f1 unique True; 60 lagatar pick combo+line-set repeat 0; malformed ValueError; purane history roop theek; maujooda test_framewala_variety + test_effect_recipe overlay PASS; compat — 10 style naam/label/effect/thumbnail/song_mood/reference/lines aur combo_key hash purane se same (fixture 6292f0d232ffede6), variant0=purani lines, kul 60 line-set sab alag.

Behaviour badlav owner ko batana hai: har style ke 6 line-variant (nayi Hinglish lines Mercury ki likhi, quality owner jaanch baaki); pick mein line_variant aayega; 60 ke baad line-set repeat sambhav (60 hi set hain); key-only history mein style/lines pehchan nahi hoti — combo bachta hai par style/lines repeat ho sakte hain, isliye asal history dict roop mein store karna apply lane mein verify karna hai. reel_factory fallback dobara pick karta hai — neeche snippet se job["variety"] reuse karna hai.
NOT VERIFIED: nayi lines ki quality/awaaz, asal reel par asar, caller history asal roop.

Apply-ready: haan draft ke roop mein — framewala_variety poori replacement + effect_recipe pick_recipe replacement + reel_factory snippet + naya test, phir poori suite. Ye is batch ka 7th unapplied draft hai (RealWorld WP4-8 = 5, real-photo = 6th); 10 par ya repeat par ruk kar apply lane.

---

## framewala_variety.py (poori replacement)

```python
"""FrameWala variety engine — har reel unique (Rishabh brief).

Sirf before-after ki bandish khatm. Har reel ka editing style, effect,
thumbnail pattern, song mood aur reference pattern alag hoga; history
mein jo combo ban chuka hai woh repeat nahi hoga (dedupe). System
khud chunta hai — haath se reel nahi banti.
"""
import copy, hashlib, json, re, time

# Internal canonical copy (tamper-proof)
_STYLES = [
    {
        "style": "animation_2d", "label": "2D Animation",
        "effect": "frame_by_frame_pop", "thumbnail": "bold_character_cutout",
        "song_mood": "upbeat_pop_beat", "reference": "beat_drop_character_intro",
        "lines": ["Photo se animation tak", "Har frame haath ka kamaal",
                  "2D mein jaan aa gayi", "Apni photo bhejo, reel banao"],
        "line_variants": [
            ["Photo se animation tak", "Har frame haath ka kamaal",
             "2D mein jaan aa gayi", "Apni photo bhejo, reel banao"],
            ["Photo hilne lagi, jaise film ho", "Har frame mein mehnat dikhti hai",
             "Animation ka magic, bas ek click par", "Bhejo apni photo, dekho kamaal"],
            ["2D animation, asli jadoo", "Photo ban gayi moving picture",
             "Har movement mein hai story", "Try karo, khud dekho"],
            ["Static photo, ab chalegi", "Frame by frame, sab kuch naya",
             "Animation artist ka kaam, ab aapke liye", "Photo bhejo, animation pao"],
            ["Photo se cartoon tak ka safar", "Har frame mein jaan hai",
             "2D ka jadoo, ab aapke liye", "Apni photo bhejo, dekho kya banta hai"],
            ["Animation ka naya andaaz", "Photo ko banao moving art",
             "Har frame ek nayi kahani", "Bhejo photo, pao magic"],
        ],
    },
    {
        "style": "lyric_typography", "label": "Lyric Typography",
        "effect": "kinetic_word_pop", "thumbnail": "big_word_stack",
        "song_mood": "sad_romantic_ballad", "reference": "word_by_word_lyric_reveal",
        "lines": ["Har shabd beat par", "Lyrics jo dikhe bhi, sune bhi",
                  "Typography hi hero hai", "Apna gaana bhejo, reel banao"],
        "line_variants": [
            ["Har shabd beat par", "Lyrics jo dikhe bhi, sune bhi",
             "Typography hi hero hai", "Apna gaana bhejo, reel banao"],
            ["Shabd naachte hain beat par", "Har lyric ek visual hai",
             "Typo ka kamaal, gaane ke saath", "Gaana bhejo, dekho magic"],
            ["Word by word, beat by beat", "Lyrics ab screen par zinda",
             "Har line ek art piece", "Apna gaana bhejo, dekho"],
            ["Typo dance karta hai", "Har shabd ka apna style",
             "Gaane ke saath typography", "Bhejo gaana, pao naya andaaz"],
            ["Lyrics ka naya roop", "Shabd bante hain visuals",
             "Beat ke saath har word pop", "Apna gaana bhejo, dekho"],
            ["Har shabd ek star", "Typography ka magic, gaane ke saath",
             "Lyrics ab screen par jeete hain", "Gaana bhejo, reel banao"],
        ],
    },
    {
        "style": "pencil_art", "label": "Pencil Art",
        "effect": "sketch_stroke_reveal", "thumbnail": "half_sketch_half_photo",
        "song_mood": "soft_piano", "reference": "pencil_stroke_timelapse",
        "lines": ["Photo pencil mein badli", "Har line ek kahani",
                  "Sketch se asal tak", "Apni photo bhejo, reel banao"],
        "line_variants": [
            ["Photo pencil mein badli", "Har line ek kahani",
             "Sketch se asal tak", "Apni photo bhejo, reel banao"],
            ["Pencil se bana portrait", "Har stroke mein hai jaan",
             "Sketch ka naya andaaz", "Photo bhejo, sketch pao"],
            ["Photo se sketch tak ka safar", "Har line ek ehsaas",
             "Pencil art ka magic", "Apni photo bhejo, dekho"],
            ["Sketch mein chhupi hai asliyat", "Har line perfect",
             "Pencil se bana kamaal", "Photo bhejo, sketch dekho"],
            ["Asal photo, pencil sketch", "Har detail qaid hai",
             "Art ka naya level", "Apni photo bhejo, dekho"],
            ["Pencil ki kahani", "Har stroke mein emotion",
             "Sketch art, ek alag duniya", "Photo bhejo, art pao"],
        ],
    },
    {
        "style": "portrait_edit", "label": "Portrait Edit",
        "effect": "glow_skin_tone_grade", "thumbnail": "face_closeup_glow",
        "song_mood": "dreamy_slow_beat", "reference": "portrait_glow_transition",
        "lines": ["Portrait mein naya glow", "Skin tone, roshni, sab perfect",
                  "Ek edit, poora farak", "Apni photo bhejo, reel banao"],
        "line_variants": [
            ["Portrait mein naya glow", "Skin tone, roshni, sab perfect",
             "Ek edit, poora farak", "Apni photo bhejo, reel banao"],
            ["Face ka naya glow", "Har detail perfect",
             "Portrait edit ka magic", "Photo bhejo, glow pao"],
            ["Roshni, skin tone, sab set", "Portrait ab lagta hai pro",
             "Ek edit mein poora change", "Apni photo bhejo, dekho"],
            ["Glow up, portrait edition", "Har feature highlight",
             "Edit ka kamaal, face par", "Photo bhejo, glow dekho"],
            ["Portrait mein jaan aa gayi", "Skin tone perfect, roshni soft",
             "Har detail polished", "Apni photo bhejo, dekho"],
            ["Face ka naya level", "Portrait edit, pro finish",
             "Har photo ban sakti hai perfect", "Photo bhejo, edit pao"],
        ],
    },
    {
        "style": "wedding_cinematic", "label": "Wedding Cinematic",
        "effect": "slow_motion_film_grain", "thumbnail": "couple_golden_frame",
        "song_mood": "wedding_instrumental", "reference": "cinematic_slow_entry",
        "lines": ["Shaadi ka cinematic pal", "Slow motion, golden roshni",
                  "Film jaisi yaadein", "Apni wedding clip bhejo"],
        "line_variants": [
            ["Shaadi ka cinematic pal", "Slow motion, golden roshni",
             "Film jaisi yaadein", "Apni wedding clip bhejo"],
            ["Wedding ka film jaisa moment", "Har frame mein pyaar",
             "Cinematic slow motion", "Apni wedding clip bhejo, dekho"],
            ["Shaadi ki kahani, film style", "Golden hour, perfect shot",
             "Har pal cinematic", "Wedding clip bhejo, pao magic"],
            ["Pyaar ka cinematic edit", "Slow motion mein ehsaas",
             "Film jaisi wedding", "Apni wedding clip bhejo"],
            ["Wedding day, film jaisa", "Har moment golden",
             "Cinematic touch, har frame mein", "Clip bhejo, dekho kamaal"],
            ["Shaadi ka naya andaaz", "Film style mein yaadein",
             "Har shot perfect", "Apni wedding clip bhejo"],
        ],
    },
    {
        "style": "haldi_edit", "label": "Haldi Edit",
        "effect": "yellow_splash_beat_cut", "thumbnail": "haldi_yellow_burst",
        "song_mood": "haldi_dhol_beat", "reference": "haldi_color_splash_cuts",
        "lines": ["Haldi ka peela rang", "Beat par har cut",
                  "Masti full, edit full", "Apni haldi clip bhejo"],
        "line_variants": [
            ["Haldi ka peela rang", "Beat par har cut",
             "Masti full, edit full", "Apni haldi clip bhejo"],
            ["Peela rang, full masti", "Beat par har moment",
             "Haldi edit, sabse fun", "Apni haldi clip bhejo"],
            ["Haldi ka rang, beat ka josh", "Har cut perfect",
             "Masti aur edit, dono full", "Clip bhejo, dekho"],
            ["Peela rang, dhol ki dhun", "Beat par har shot",
             "Haldi celebration, edit ke saath", "Apni haldi clip bhejo"],
            ["Haldi ki mehendi, edit ka kamaal", "Har moment colorful",
             "Beat sync, full masti", "Clip bhejo, dekho"],
            ["Peela rang, sab kuch bright", "Haldi edit, full energy",
             "Har cut beat par", "Apni haldi clip bhejo"],
        ],
    },
    {
        "style": "color_grade", "label": "Color Grade",
        "effect": "lut_swipe_grade", "thumbnail": "grade_swatch_strip",
        "song_mood": "lofi_chill", "reference": "lut_before_after_swipe",
        "lines": ["Ek grade, naya mood", "Rang bolte hain",
                  "LUT ka kamaal dekho", "Apni clip bhejo, reel banao"],
        "line_variants": [
            ["Ek grade, naya mood", "Rang bolte hain",
             "LUT ka kamaal dekho", "Apni clip bhejo, reel banao"],
            ["Color grade, naya feel", "Har rang ek kahani",
             "LUT magic, clip par", "Apni clip bhejo, dekho"],
            ["Rangon ka khel", "Grade se badla mood",
             "Har frame cinematic", "Clip bhejo, grade pao"],
            ["Color grading ka jadoo", "Ek LUT, poora change",
             "Rang bolte hain, suno", "Apni clip bhejo, dekho"],
            ["Naya mood, naye rang", "Grade perfect, vibe set",
             "Har clip ban sakti hai cinematic", "Clip bhejo, grade dekho"],
            ["Rangon se kahani", "LUT ka magic, har clip par",
             "Color grade, pro touch", "Apni clip bhejo, dekho"],
        ],
    },
    {
        "style": "vn_template", "label": "VN Template",
        "effect": "template_beat_sync", "thumbnail": "template_grid_preview",
        "song_mood": "trending_reel_audio", "reference": "vn_template_beat_sync",
        "lines": ["Template ready hai", "Beat sync perfect",
                  "Photo daalo, reel taiyaar", "Apni photo bhejo, reel banao"],
        "line_variants": [
            ["Template ready hai", "Beat sync perfect",
             "Photo daalo, reel taiyaar", "Apni photo bhejo, reel banao"],
            ["VN template, ready to use", "Beat sync, perfect match",
             "Photo daalo, magic ho jayega", "Apni photo bhejo, dekho"],
            ["Template ka naya collection", "Har beat par perfect cut",
             "Photo daalo, reel banao", "Bhejo photo, pao reel"],
            ["Ready template, zero effort", "Beat sync automatic",
             "Photo daalo, bas", "Apni photo bhejo, dekho"],
            ["Template mein hai sab kuch", "Beat, cuts, effects",
             "Photo daalo, reel taiyaar", "Bhejo photo, pao reel"],
            ["VN template, viral ready", "Har beat par perfect",
             "Photo daalo, dekho kamaal", "Apni photo bhejo, dekho"],
        ],
    },
    {
        "style": "party_edit", "label": "Party Edit",
        "effect": "confetti_beat_burst", "thumbnail": "party_neon_frame",
        "song_mood": "party_dj_beat", "reference": "party_drop_cuts",
        "lines": ["Party ka full dhamaka", "Beat par confetti barsa",
                  "Har pal celebration", "Apni party clip bhejo"],
        "line_variants": [
            ["Party ka full dhamaka", "Beat par confetti barsa",
             "Har pal celebration", "Apni party clip bhejo"],
            ["Party edit, full energy", "Beat par har cut",
             "Confetti aur lights", "Apni party clip bhejo"],
            ["Dhamaka, beat par", "Har moment celebration",
             "Party edit, sabse fun", "Clip bhejo, dekho"],
            ["Party vibe, edit ke saath", "Beat drop, confetti burst",
             "Har pal full masti", "Apni party clip bhejo"],
            ["Celebration mode on", "Beat par har shot",
             "Party edit, full color", "Clip bhejo, dekho"],
            ["Party ka jadoo", "Beat sync, confetti rain",
             "Har moment epic", "Apni party clip bhejo"],
        ],
    },
    {
        "style": "before_after", "label": "Before After",
        "effect": "slider_split_reveal", "thumbnail": "split_before_after",
        "song_mood": "phonk_beat", "reference": "slider_reveal_drop",
        "lines": ["Ye thi raw photo", "Ye hai edited wali",
                  "Farak sirf ek click ka hai", "Apni photo bhejo, reel banao"],
        "line_variants": [
            ["Ye thi raw photo", "Ye hai edited wali",
             "Farak sirf ek click ka hai", "Apni photo bhejo, reel banao"],
            ["Before vs after, asli farak", "Ek click, poora change",
             "Raw se edited tak", "Photo bhejo, dekho"],
            ["Pehle aur baad ka kamaal", "Ek edit, naya look",
             "Farak dikhega, yakeen karo", "Apni photo bhejo, dekho"],
            ["Raw photo, edited magic", "Farak sirf ek edit ka",
             "Before after, asli transformation", "Photo bhejo, dekho"],
            ["Ye thi asli", "Ye hai edited",
             "Farak dekh kar yakeen karo", "Apni photo bhejo, dekho"],
            ["Before after ka jadoo", "Ek click, poora transformation",
             "Raw se pro tak", "Photo bhejo, dekho kamaal"],
        ],
    },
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
_NUM_VARIANTS = 6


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
    """Return (kind, style, combo_key, axes, recomputed, line_variant)."""
    if _is_str(entry):
        if entry in _VALID_STYLE_NAMES:
            return ('style', entry, None, None, None, None)
        if _valid_hex(entry):
            return ('key', None, entry, None, None, None)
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
        lv = entry.get('line_variant')
        if lv is not None:
            if not isinstance(lv, int) or isinstance(lv, bool) or not (0 <= lv < _NUM_VARIANTS):
                raise ValueError("Invalid line_variant")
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
        return ('dict', chosen, ck, axes, recomputed, lv)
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
    required = ("style", "effect", "thumbnail", "song_mood", "reference")
    for k in required:
        if k not in pick:
            raise ValueError(f"missing {k}")
    data = {k: pick[k] for k in required}
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:16]


def _pick_line_variant(style_name, parsed_history, seed):
    counts = [0] * _NUM_VARIANTS
    for kind, style, _ck, _axes, _rc, lv in parsed_history:
        if kind == 'dict' and style == style_name:
            if lv is not None:
                counts[lv] += 1
            else:
                counts[0] += 1
        elif kind == 'style' and style == style_name:
            counts[0] += 1
    min_count = min(counts)
    candidates = [i for i, c in enumerate(counts) if c == min_count]
    h = hashlib.sha256(f"{seed}|{style_name}".encode()).hexdigest()
    idx = int(h[:8], 16) % len(candidates)
    return candidates[idx]


def pick_next(history=None, seed=""):
    _check_str(seed, "seed", 200, allow_empty=True)
    parsed_history = _validate_history(history)

    used_recipe_keys = set()
    used_style_keys = set()
    used_line_sets = set()
    used_styles = []

    for kind, style, ck, axes, recomputed, lv in parsed_history:
        if kind == 'key':
            used_recipe_keys.add(ck)
        elif kind == 'dict':
            if style is not None:
                used_styles.append(style)
                used_style_keys.add(combo_key(_STYLE_BY_NAME[style]))
                if lv is not None:
                    used_line_sets.add((style, lv))
                else:
                    used_line_sets.add((style, 0))
            if recomputed is not None:
                used_recipe_keys.add(recomputed)
            elif ck is not None:
                used_recipe_keys.add(ck)
        elif kind == 'style':
            used_styles.append(style)
            used_style_keys.add(combo_key(_STYLE_BY_NAME[style]))
            used_line_sets.add((style, 0))

    fresh = [s for s in _STYLES if combo_key(s) not in used_style_keys]
    pool = fresh or list(_STYLES)

    def rank(s):
        tie = hashlib.sha256((seed + s["style"]).encode()).hexdigest()
        return (used_styles.count(s["style"]), tie)

    selected = sorted(pool, key=rank)[0]
    pick = copy.deepcopy(selected)

    variant_idx = _pick_line_variant(selected["style"], parsed_history, seed)
    pick["line_variant"] = variant_idx
    pick["lines"] = list(selected["line_variants"][variant_idx])

    try:
        import effect_recipe
        recipe = effect_recipe.pick_recipe(history, category=pick["style"], seed=seed)
        pick.update({k: recipe[k] for k in (
            "effect", "transition", "thumbnail", "song_mood", "hook", "pacing")})
        pick["recipe"] = recipe
        pick["combo_key"] = recipe["combo_key"]
    except (ImportError, ModuleNotFoundError):
        pick["combo_key"] = combo_key(pick)

    combo_is_new = pick["combo_key"] not in used_recipe_keys
    line_set_is_new = (pick["style"], variant_idx) not in used_line_sets
    pick["unique"] = combo_is_new and line_set_is_new
    return pick
```

## effect_recipe.py — pick_recipe poora replacement (corrected round)

```python
def pick_recipe(history=None, category=None, seed="", snapshots=None):
    _check_str(seed, "seed", 200, allow_empty=True)
    if category is not None and category not in _CATEGORIES:
        raise ValueError("unknown category")
    scores = category_scores(snapshots)
    parsed_hist = _validate_history(history)

    counts = {c: 0 for c in _CATEGORIES}
    for kind, style, _ck, _axes, _rc in parsed_hist:
        if kind == 'style':
            counts[style] += 1
        elif kind == 'dict' and style is not None:
            counts[style] += 1

    if category is None:
        category = sorted(_CATEGORIES, key=lambda c: (
            counts[c] - scores.get(c, 0),
            hashlib.sha256((seed + c).encode()).hexdigest()))[0]

    recent = []
    for kind, style, ck, axes, recomputed in parsed_hist:
        # Include style/dict entries that match the category, and always include key-only entries.
        if kind == 'key':
            belongs = True
        elif kind == 'style':
            belongs = (style == category)
        elif kind == 'dict':
            belongs = (style == category)
        else:
            belongs = False  # unknown kind, ignore
        if belongs:
            recent.append((kind, style, ck, axes, recomputed))
            if len(recent) > _COOLDOWN:
                recent.pop(0)

    banned = set()
    for kind, _style, ck, _axes, recomputed in recent:
        if kind == 'dict':
            if recomputed is not None:
                banned.add(recomputed)
            elif ck is not None:
                banned.add(ck)
        elif kind == 'key':
            # For key-only history, ban the combo_key directly.
            if ck is not None:
                banned.add(ck)
        # style entries are not directly banned (they are category-level)

    seed_eff = seed or "framewala"
    for counter in range(10000):
        r = _candidate(category, seed_eff, counter)
        if r["combo_key"] not in banned:
            r["cooldown_ok"] = True
            r["unique"] = True
            return r
    raise RuntimeError("recipe cooldown mein combo nahi mila")
```

## reel_factory.py — fallback snippet (targeted)

```python
    if kind == "editing":
        pick = job.get("variety")
        if not pick:
            import framewala_variety
            pick = framewala_variety.pick_next(
                job.get("variety_history"), seed=job.get("id", ""))
            job["variety"] = pick
        return list(pick["lines"]), f"framewala-variety:{pick['style']}"
```

## pipeline/tests/test_framewala_variety_hardening_15dec.py (Muse test-splice, Mercury test chook sudhaari)

```python
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import framewala_variety as fv
import effect_recipe as er

# key-only history: wahi combo repeat nahi
p1 = fv.pick_next([], seed="s1")
p2 = fv.pick_next([p1["combo_key"]], seed="s1")
assert p2["combo_key"] != p1["combo_key"] and p2["unique"] is True

# 60 lagatar pick: combo aur line-set repeat 0
hist, combos, lines = [], set(), set()
for i in range(60):
    p = fv.pick_next(hist, seed="fixed")
    assert p["combo_key"] not in combos, i
    assert tuple(p["lines"]) not in lines, i
    assert p["unique"] is True
    combos.add(p["combo_key"]); lines.add(tuple(p["lines"])); hist.append(p)

# purane history roop crash nahi
assert fv.pick_next(["animation_2d"], seed="t")["style"]
assert fv.pick_next([{"style": "animation_2d", "combo_key": "a" * 16}], seed="t")["style"]

# deterministic
assert fv.pick_next([], seed="x") == fv.pick_next([], seed="x")

# malformed fail-closed
for bad in ([12345], ["nope"], [{"style": "unknown"}],
            [{"style": "animation_2d", "combo_key": "xyz"}],
            [{"style": "animation_2d", "line_variant": 99}]):
    try:
        fv.pick_next(bad); raise SystemExit(f"malformed pass {bad}")
    except ValueError:
        pass

# compat: purana combo_key hash aur variant0 = purani lines
assert fv.combo_key(fv.STYLES[0]) == "6292f0d232ffede6"
for s in fv.STYLES:
    assert len(s["line_variants"]) == 6 and s["line_variants"][0] == s["lines"]
print("framewala variety hardening PASS")
```
