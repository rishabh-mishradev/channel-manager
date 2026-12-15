"""FrameWala Effect Recipe Engine (ChatGPT plan amal, 14 Dec).

Har category mein 1000+ combo: effect x transition x thumbnail x
song_mood x hook x pacing. Last-60 cooldown per category — pichhli
60 reel (usi category) ka combo dobara nahi. Persistent history
state["framewalaHistory"] mein rehti hai; performance snapshots
state["framewalaSnapshots"] mein, achha chalne wala style zyada
chuna jata hai. System hi banata hai, haath se reel nahi.
"""
import hashlib, json, math, re, time

# Internal canonical copies (tamper-proof)
_CATEGORIES = ["animation_2d", "lyric_typography", "pencil_art",
               "portrait_edit", "wedding_cinematic", "haldi_edit",
               "color_grade", "vn_template", "before_after", "party_edit"]

_AXES = {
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
_COOLDOWN = 60

# Exposed copies (public API)
CATEGORIES = list(_CATEGORIES)
AXES = {k: list(v) for k, v in _AXES.items()}
COOLDOWN = _COOLDOWN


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
    """Return (kind, style, combo_key, axes, recomputed)."""
    if _is_str(entry):
        if entry in _CATEGORIES:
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
        if chosen is not None and chosen not in _CATEGORIES:
            raise ValueError("Unknown category/style")
        ck = entry.get('combo_key')
        if ck is not None and not _valid_hex(ck):
            raise ValueError("Invalid combo_key")
        axes = {}
        any_axis = False
        for axis in _AXES:
            if axis in entry:
                any_axis = True
                val = entry[axis]
                if val not in _AXES[axis]:
                    raise ValueError(f"Invalid {axis}")
                axes[axis] = val
        if any_axis and chosen is None:
            raise ValueError("Axes present without category/style")
        recomputed = None
        if any_axis and chosen is not None and all(axis in axes for axis in _AXES):
            candidate = {"category": chosen}
            candidate.update(axes)
            recomputed = recipe_key(candidate)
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


def _validate_recipe(recipe, require_all_axes=False):
    if not isinstance(recipe, dict):
        raise ValueError("recipe must be dict")
    for k in recipe:
        if not _is_str(k):
            raise ValueError("recipe keys must be strings")
    style = recipe.get('style')
    cat = recipe.get('category')
    if style is not None and cat is not None and style != cat:
        raise ValueError("category and style disagree")
    chosen = style if style is not None else cat
    if chosen not in _CATEGORIES:
        raise ValueError("Unknown category/style")
    ck = recipe.get('combo_key')
    if ck is not None and not _valid_hex(ck):
        raise ValueError("Invalid combo_key")
    axes = {}
    for axis in _AXES:
        if axis in recipe:
            val = recipe[axis]
            if val not in _AXES[axis]:
                raise ValueError(f"Invalid {axis}")
            axes[axis] = val
    if require_all_axes:
        if len(axes) != len(_AXES):
            raise ValueError("all six axes required")
    recomputed = None
    if len(axes) == len(_AXES):
        candidate = {"category": chosen}
        candidate.update(axes)
        recomputed = recipe_key(candidate)
        if ck is not None and recomputed != ck:
            raise ValueError("combo_key does not match recomputed")
        if require_all_axes and ck is None:
            raise ValueError("combo_key required")
    return chosen, ck, axes, recomputed


def combo_count():
    n = 1
    for v in _AXES.values():
        n *= len(v)
    return n


def recipe_key(r):
    if not isinstance(r, dict):
        raise ValueError("recipe must be dict")
    if r.get("category") not in _CATEGORIES:
        raise ValueError("invalid category")
    data = {"category": r["category"]}
    for axis in _AXES:
        val = r.get(axis)
        if val not in _AXES[axis]:
            raise ValueError(f"invalid {axis}")
        data[axis] = val
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:16]


def _candidate(category, seed, counter):
    h = hashlib.sha256(f"{seed}|{category}|{counter}".encode()).digest()
    r = {"category": category}
    for i, (axis, vals) in enumerate(_AXES.items()):
        r[axis] = vals[h[i] % len(vals)]
    r["combo_key"] = recipe_key(r)
    return r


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


def _scrub_secrets(text):
    text = re.sub(r'(token\s*=\s*)\S+', r'\1[redacted]', text, flags=re.I)
    text = re.sub(r'(api_key\s*=\s*)\S+', r'\1[redacted]', text, flags=re.I)
    text = re.sub(r'(secret\s*=\s*)\S+', r'\1[redacted]', text, flags=re.I)
    text = re.sub(r'(password\s*=\s*)\S+', r'\1[redacted]', text, flags=re.I)
    text = re.sub(r'\bbearer\s+\S+', 'bearer [redacted]', text, flags=re.I)
    return text


def trend_blueprint(trend):
    _check_str(trend, "trend", 200, allow_empty=False, blank_ok=False)
    scrubbed = _scrub_secrets(trend)

    # Keyword mapping (exact tokens, case-sensitive? assume lower as per examples)
    keyword_map = {
        "haldi": "haldi_edit",
        "wedding": "wedding_cinematic",
        "shaadi": "wedding_cinematic",
        "pencil": "pencil_art",
        "sketch": "pencil_art",
        "lyric": "lyric_typography",
        "animation": "animation_2d",
        "anime": "animation_2d",
        "party": "party_edit",
        "birthday": "party_edit",
        "portrait": "portrait_edit",
        "grade": "color_grade",
        "lut": "color_grade",
        "template": "vn_template",
        "vn": "vn_template",
    }

    negators_pre = {"no", "not", "never"}
    negators_post = {"nahi", "mat"}
    negator_na = "na"

    # Tokenize by word boundaries (alphanumeric sequences)
    tokens = re.findall(r'[a-z0-9]+', scrubbed.lower())

    # Record keyword positions
    keyword_positions = []  # list of (index, word, category)
    for i, token in enumerate(tokens):
        if token in keyword_map:
            keyword_positions.append((i, token, keyword_map[token]))

    # Record negator positions
    negator_positions = [i for i, token in enumerate(tokens) if token in negators_pre | negators_post | {negator_na}]

    negated_keyword_indices = set()

    # Process each negator
    for idx in negator_positions:
        neg_word = tokens[idx]
        target = None
        if neg_word in negators_pre:
            # Look forward within distance 2 (positions idx+1, idx+2)
            for j in range(idx+1, min(idx+3, len(tokens))):
                if j in [k for k, _, _ in keyword_positions]:
                    target = j
                    break
        elif neg_word in negators_post:
            # Look backward within distance 2 (positions idx-1, idx-2)
            for j in range(idx-1, max(idx-3, -1), -1):
                if j in [k for k, _, _ in keyword_positions]:
                    target = j
                    break
        elif neg_word == negator_na:
            # Prefer previous if exists within 2, else next
            # Check previous first
            prev_found = None
            for j in range(idx-1, max(idx-3, -1), -1):
                if j in [k for k, _, _ in keyword_positions]:
                    prev_found = j
                    break
            if prev_found is not None:
                target = prev_found
            else:
                # Check next
                for j in range(idx+1, min(idx+3, len(tokens))):
                    if j in [k for k, _, _ in keyword_positions]:
                        target = j
                        break

        if target is not None:
            negated_keyword_indices.add(target)

    # Find first non-negated keyword in token order
    cat = "before_after"
    # Sort keyword_positions by index and pick first not negated
    for idx, word, category in sorted(keyword_positions, key=lambda x: x[0]):
        if idx not in negated_keyword_indices:
            cat = category
            break

    # Build result exactly as specified
    r = pick_recipe([], category=cat, seed="trend:" + scrubbed[:80])
    r["trend"] = scrubbed
    r["blueprint"] = f"{cat}: {r['effect']} + {r['transition']}, thumbnail {r['thumbnail']}, song {r['song_mood']}, hook {r['hook']}, pacing {r['pacing']}"
    return r

def _normalize_metric_value(value, name, is_retention=False):
    if value is None:
        return 0.0 if is_retention else 0
    if is_retention:
        if type(value) in (int, float) and not isinstance(value, bool):
            val = float(value)
            if math.isfinite(val) and 0.0 <= val <= 1.0:
                return val
        raise ValueError(f"{name} must be int/float in [0,1]")
    else:
        if type(value) is int and not isinstance(value, bool):
            if 0 <= value <= 10**12:
                return value
        raise ValueError(f"{name} must be int in [0, 10^12]")


def record_snapshot(state, recipe, metrics):
    if not isinstance(state, dict):
        raise ValueError("state must be dict")
    if "framewalaSnapshots" in state:
        if not isinstance(state["framewalaSnapshots"], list):
            raise ValueError("framewalaSnapshots must be list")
        category_scores(state["framewalaSnapshots"])
    cat, ck, _axes, _rc = _validate_recipe(recipe, require_all_axes=False)

    if not isinstance(metrics, dict):
        raise ValueError("metrics must be dict")
    views = _normalize_metric_value(metrics.get("views"), "views")
    likes = _normalize_metric_value(metrics.get("likes"), "likes")
    shares = _normalize_metric_value(metrics.get("shares"), "shares")
    retention = _normalize_metric_value(metrics.get("retention"), "retention", is_retention=True)

    snap = {
        "combo_key": ck,
        "category": cat,
        "views": views,
        "likes": likes,
        "shares": shares,
        "retention": retention,
        "at": int(time.time()),
    }
    if "framewalaSnapshots" not in state:
        state["framewalaSnapshots"] = []
    state["framewalaSnapshots"].append(snap)
    del state["framewalaSnapshots"][:-500]
    return dict(snap)


def category_scores(snapshots):
    if snapshots is None:
        return {}
    if not isinstance(snapshots, (list, tuple)):
        raise ValueError("snapshots must be list/tuple")
    if len(snapshots) > 5000:
        raise ValueError("snapshots too many")
    agg = {}
    for s in snapshots:
        if not isinstance(s, dict):
            raise ValueError("snapshot entry must be dict")
        cat = s.get('category')
        if cat not in _CATEGORIES:
            raise ValueError("unknown category")
        views = s.get('views', 0)
        shares = s.get('shares', 0)
        if views is None:
            views = 0
        if shares is None:
            shares = 0
        if type(views) is not int or type(shares) is not int:
            raise ValueError("views/shares must be int")
        if isinstance(views, bool) or isinstance(shares, bool):
            raise ValueError("views/shares cannot be bool")
        if views < 0 or shares < 0 or views > 10**12 or shares > 10**12:
            raise ValueError("views/shares out of range")
        a = agg.setdefault(cat, [0, 0])
        a[0] += views + 10 * shares
        a[1] += 1
    return {c: min(3.0, (v[0] / max(1, v[1])) / 1000.0)
            for c, v in agg.items()}


def append_history(state, recipe):
    if not isinstance(state, dict):
        raise ValueError("state must be dict")
    if "framewalaHistory" in state:
        if not isinstance(state["framewalaHistory"], list):
            raise ValueError("framewalaHistory must be list")
        for h in state["framewalaHistory"]:
            if not isinstance(h, dict):
                raise ValueError("framewalaHistory entries must be dicts")
    cat, ck, axes, rc = _validate_recipe(recipe, require_all_axes=True)
    lv = recipe.get("line_variant")
    if lv is not None and (isinstance(lv, bool)
                           or not isinstance(lv, int) or not 0 <= lv < 6):
        raise ValueError("line_variant galat hai")
    entry = {"category": cat, "combo_key": ck}
    entry.update({axis: axes[axis] for axis in _AXES})
    entry["style"] = cat
    if lv is not None:
        entry["line_variant"] = lv
    entry["at"] = int(time.time())
    if "framewalaHistory" not in state:
        state["framewalaHistory"] = []
    state["framewalaHistory"].append(entry)
    del state["framewalaHistory"][:-1000]
    return dict(entry)


def validate_recipe_manifest(recipe, source_assets):
    """WP5: recipe + asal source asset ka manifest.

    recipe_key se combo_key milan lazmi; har source asal
    non-symlink regular file hona chahiye. Nakli BEFORE/AFTER
    ya sirf naam wala effect manifest nahi banega.
    Wapas {ok, recipe_key, combo_key, category, source_assets,
    applied_effects, problems}.
    """
    import os as _os
    problems = []
    chosen = ck = recomputed = None
    axes = {}
    try:
        chosen, ck, axes, recomputed = _validate_recipe(
            recipe, require_all_axes=True)
    except Exception as e:
        problems.append(f"recipe galat hai: {e}")
    key = recomputed or ck
    if key is not None and ck is not None and key != ck:
        problems.append("combo_key recipe_key se nahi milta")
    assets = []
    if isinstance(source_assets, (str, _os.PathLike)):
        source_assets = [source_assets]
    if not isinstance(source_assets, (list, tuple)) or not source_assets:
        problems.append("source_assets khaali hai — asal input lazmi hai")
    else:
        for i, asset in enumerate(source_assets):
            if isinstance(asset, dict):
                path = asset.get("path") or asset.get("file")
                role = asset.get("role") or f"source{i + 1}"
            else:
                path, role = asset, f"source{i + 1}"
            if not isinstance(path, str) or not path:
                problems.append(f"source {i}: path galat hai")
                continue
            if _os.path.islink(path) or not _os.path.isfile(path):
                problems.append(f"source {i}: asal file nahi hai")
                continue
            try:
                size = _os.path.getsize(path)
            except OSError:
                problems.append(f"source {i}: file padhi nahi gayi")
                continue
            if size <= 0:
                problems.append(f"source {i}: file khaali hai")
                continue
            assets.append({"role": str(role), "path": path, "bytes": size})
    applied = []
    if not problems and axes:
        applied = [f"{axis}={axes[axis]}" for axis in _AXES if axis in axes]
    return {"ok": not problems, "recipe_key": key, "combo_key": ck,
            "category": chosen, "source_assets": assets,
            "applied_effects": applied, "problems": problems}
