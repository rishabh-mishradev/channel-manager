"""FrameWala Effect Recipe Engine (hardened).

Category mein 1000+ combo: effect x transition x thumbnail x
song_mood x hook x pacing. Last-60 cooldown per category — pichhli
60 reel (usi category) ka combo dobara nahi. Persistent history
state["framewalaHistory"] mein rehti hai; performance snapshots
state["framewalaSnapshots"] mein, achha chalne wala style zyada
chuna jata hai. System hi banata hai, haath se reel nahi.

Hardening fixes:
- strict history/recipe/snapshot validation (allowlists, full axes,
  combo_key consistency, no unknown keys)
- line_variant allowed in recipe/history, validated int 0..5
- secret scrubbing for trend_blueprint (colon/equals, tokens, URL userinfo)
- bidi/invisible control stripping (keeps Devanagari + ZWJ)
- no fake zeros for missing metrics
- per-snapshot score cap and combo_key dedupe in category_scores
- duplicate source detection in validate_recipe_manifest
- safe handling of evil inputs (always ValueError or problems list)
"""
import hashlib, json, math, re, time, os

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

# Allowed keys
# framewala_variety ka full pick dict bhi history entry banta hai
# (label/reference/lines/line_variants) — asal caller shape, validated
_HISTORY_ALLOWED = set(_AXES.keys()) | {"category", "style", "combo_key",
                                         "recipe", "line_variant", "at",
                                         "cooldown_ok", "unique",
                                         "trend", "blueprint",
                                         "label", "reference",
                                         "lines", "line_variants"}
_RECIPE_ALLOWED = set(_AXES.keys()) | {"category", "style", "combo_key",
                                       "cooldown_ok", "unique",
                                       "trend", "blueprint",
                                       "line_variant"}
_SNAPSHOT_ALLOWED = {"combo_key", "category", "views", "likes", "shares",
                      "retention", "at"}
_ASSET_ALLOWED = {"path", "file", "role"}
_ROLE_RE = re.compile(r'^[a-zA-Z][a-zA-Z0-9_]{0,19}$')

# Bidi / invisible control characters (excluding ZWJ U+200D)
_BIDI_CONTROLS = {
    0x200B, 0x200C, 0x200E, 0x200F, 0x202A, 0x202B,
    0x202C, 0x202D, 0x202E, 0x2066, 0x2067, 0x2068,
    0x2069, 0xFEFF,
}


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


def _safe_get(d, key, default=None):
    try:
        return d.get(key, default)
    except Exception:
        raise ValueError("Invalid dict access")


def _safe_contains(d, key):
    try:
        return key in d
    except Exception:
        raise ValueError("Invalid dict membership")


def _safe_keys(d):
    try:
        return list(d.keys())
    except Exception:
        raise ValueError("Invalid dict iteration")


def _reject_unknown(d, allowed, context):
    for k in _safe_keys(d):
        if not _is_str(k) or k not in allowed:
            raise ValueError(f"Unknown {context} key: {k!r}")


def _validate_meta_keys(d, context):
    """Validate cooldown_ok/unique (bool) and trend/blueprint (string)."""
    for key in ("cooldown_ok", "unique"):
        if _safe_contains(d, key):
            val = _safe_get(d, key)
            if type(val) is not bool:
                raise ValueError(f"{context} {key} must be bool")
    for key in ("trend", "blueprint"):
        if _safe_contains(d, key):
            val = _safe_get(d, key)
            _check_str(val, f"{context} {key}", 500, allow_empty=True)
            # reject bidi/invisible controls
            if any(ord(ch) in _BIDI_CONTROLS for ch in val):
                raise ValueError(f"{context} {key} contains bidi/invisible controls")


def _validate_line_variant(d, context):
    """line_variant must be int (not bool) in [0, 5] when present."""
    if _safe_contains(d, "line_variant"):
        val = _safe_get(d, "line_variant")
        if isinstance(val, bool) or not isinstance(val, int) or not 0 <= val < 6:
            raise ValueError(f"{context} line_variant must be int in [0,5]")


def _validate_pick_fields(entry):
    """framewala_variety pick ke label/reference/lines/line_variants
    bounded + safe hon — unknown-key sakhti barkarar, asal caller chale."""
    for key in ("label", "reference"):
        if _safe_contains(entry, key):
            val = _safe_get(entry, key)
            _check_str(val, f"history {key}", 100, allow_empty=True)
            if any(ord(ch) in _BIDI_CONTROLS for ch in val):
                raise ValueError(f"history {key} contains bidi/invisible controls")
    if _safe_contains(entry, "lines"):
        lines = _safe_get(entry, "lines")
        if not isinstance(lines, (list, tuple)) or len(lines) > 20:
            raise ValueError("history lines must be list of <=20 strings")
        for line in lines:
            _check_str(line, "history line", 500, allow_empty=True)
    if _safe_contains(entry, "line_variants"):
        variants = _safe_get(entry, "line_variants")
        if not isinstance(variants, (list, tuple)) or len(variants) > 10:
            raise ValueError("history line_variants must be list of <=10")
        for variant in variants:
            if not isinstance(variant, (list, tuple)) or len(variant) > 20:
                raise ValueError("history line_variant entry must be list of <=20")
            for line in variant:
                _check_str(line, "history line_variant line", 500,
                           allow_empty=True)


def _parse_history_entry(entry):
    """Return (kind, style, combo_key, axes, recomputed)."""
    if _is_str(entry):
        if entry in _CATEGORIES:
            return ('style', entry, None, None, None)
        if _valid_hex(entry):
            return ('key', None, entry, None, None)
        raise ValueError("Invalid history string entry")
    if not isinstance(entry, dict):
        raise ValueError("Invalid history entry")

    _reject_unknown(entry, _HISTORY_ALLOWED, "history")
    _validate_meta_keys(entry, "history")
    _validate_line_variant(entry, "history")
    _validate_pick_fields(entry)

    style = _safe_get(entry, 'style')
    cat = _safe_get(entry, 'category')
    if style is not None and cat is not None and style != cat:
        raise ValueError("category and style disagree")
    chosen = style if style is not None else cat
    if chosen is not None and chosen not in _CATEGORIES:
        raise ValueError("Unknown category/style")

    ck = _safe_get(entry, 'combo_key')
    if ck is not None and not _valid_hex(ck):
        raise ValueError("Invalid combo_key")

    axes = {}
    for axis in _AXES:
        if _safe_contains(entry, axis):
            val = _safe_get(entry, axis)
            if val not in _AXES[axis]:
                raise ValueError(f"Invalid {axis}")
            axes[axis] = val

    # nested recipe
    nested = _safe_get(entry, 'recipe')
    if nested is not None:
        if not isinstance(nested, dict):
            raise ValueError("recipe must be a dict")
        _reject_unknown(nested, _HISTORY_ALLOWED, "nested recipe")
        _validate_meta_keys(nested, "nested recipe")
        _validate_line_variant(nested, "nested recipe")
        nstyle = _safe_get(nested, 'style')
        ncat = _safe_get(nested, 'category')
        if nstyle is not None and ncat is not None and nstyle != ncat:
            raise ValueError("Nested category/style disagree")
        nchosen = nstyle if nstyle is not None else ncat
        if nchosen is not None and nchosen not in _CATEGORIES:
            raise ValueError("Unknown nested category/style")
        if chosen is not None and nchosen is not None and chosen != nchosen:
            raise ValueError("Nested category disagrees with top-level")
        if chosen is None and nchosen is not None:
            chosen = nchosen
        naxes = {}
        for axis in _AXES:
            if _safe_contains(nested, axis):
                val = _safe_get(nested, axis)
                if val not in _AXES[axis]:
                    raise ValueError(f"Invalid nested {axis}")
                naxes[axis] = val
        for axis, val in naxes.items():
            if axis in axes and axes[axis] != val:
                raise ValueError("Nested axis disagrees with top-level")
            axes.setdefault(axis, val)
        nck = _safe_get(nested, 'combo_key')
        if nck is not None:
            if not _valid_hex(nck):
                raise ValueError("Invalid nested combo_key")
            if ck is not None and nck != ck:
                raise ValueError("Nested combo_key mismatch")
            if ck is None:
                ck = nck

    if axes:
        if len(axes) != len(_AXES):
            raise ValueError("Partial axes not allowed")
        if chosen is None:
            raise ValueError("Axes present without category/style")
        candidate = {"category": chosen}
        candidate.update(axes)
        recomputed = recipe_key(candidate)
        if ck is not None and recomputed != ck:
            raise ValueError("combo_key does not match recomputed")
        if ck is None:
            ck = recomputed
    else:
        recomputed = None
        if chosen is None and ck is None:
            raise ValueError("History dict missing category/style and combo_key")

    return ('dict', chosen, ck, axes, recomputed)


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
    _reject_unknown(recipe, _RECIPE_ALLOWED, "recipe")
    _validate_meta_keys(recipe, "recipe")
    _validate_line_variant(recipe, "recipe")

    style = _safe_get(recipe, 'style')
    cat = _safe_get(recipe, 'category')
    if style is not None and cat is not None and style != cat:
        raise ValueError("category and style disagree")
    chosen = style if style is not None else cat
    if chosen not in _CATEGORIES:
        raise ValueError("Unknown category/style")

    ck = _safe_get(recipe, 'combo_key')
    if ck is not None and not _valid_hex(ck):
        raise ValueError("Invalid combo_key")

    axes = {}
    for axis in _AXES:
        if _safe_contains(recipe, axis):
            val = _safe_get(recipe, axis)
            if val not in _AXES[axis]:
                raise ValueError(f"Invalid {axis}")
            axes[axis] = val

    if ck is not None and len(axes) != len(_AXES):
        raise ValueError("combo_key requires all six axes")

    if require_all_axes:
        if len(axes) != len(_AXES):
            raise ValueError("all six axes required")
        if ck is None:
            raise ValueError("combo_key required")

    recomputed = None
    if len(axes) == len(_AXES):
        candidate = {"category": chosen}
        candidate.update(axes)
        recomputed = recipe_key(candidate)
        if ck is not None and recomputed != ck:
            raise ValueError("combo_key does not match recomputed")

    return chosen, ck, axes, recomputed


def combo_count():
    n = 1
    for v in _AXES.values():
        n *= len(v)
    return n


def recipe_key(r):
    if not isinstance(r, dict):
        raise ValueError("recipe must be dict")
    _reject_unknown(r, _RECIPE_ALLOWED, "recipe")
    style = _safe_get(r, 'style')
    cat = _safe_get(r, 'category')
    if style is not None and cat is not None and style != cat:
        raise ValueError("category and style disagree")
    chosen = style if style is not None else cat
    if chosen not in _CATEGORIES:
        raise ValueError("invalid category")
    data = {"category": chosen}
    for axis in _AXES:
        if not _safe_contains(r, axis):
            raise ValueError(f"missing {axis}")
        val = _safe_get(r, axis)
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
        if kind == 'key':
            belongs = True
        elif kind == 'style':
            belongs = (style == category)
        elif kind == 'dict':
            belongs = (style == category)
        else:
            belongs = False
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
            if ck is not None:
                banned.add(ck)

    seed_eff = seed or "framewala"
    for counter in range(10000):
        r = _candidate(category, seed_eff, counter)
        if r["combo_key"] not in banned:
            r["cooldown_ok"] = True
            r["unique"] = True
            return r
    raise RuntimeError("recipe cooldown mein combo nahi mila")


def _scrub_secrets(text):
    # colon and equals forms
    text = re.sub(r'(?i)(api_key|apikey|secret|password|token|access_token)\s*[:=]\s*\S+',
                  r'\1: [redacted]', text)
    # bearer
    text = re.sub(r'(?i)\bbearer\s+\S+', 'bearer [redacted]', text)
    # common token prefixes — replace whole token
    text = re.sub(r'\b(?:ghp_|gsk_|AIza|sk-|xoxb-|xoxp-)\S+',
                  '[redacted]', text)
    # telegram bot tokens (digits:alphanum)
    text = re.sub(r'\b\d{6,10}:[A-Za-z0-9_-]{20,}\b', '[redacted]', text)
    # URL userinfo
    text = re.sub(r'(?i)(https?://)[^/\s:@]+:[^/\s@]+@',
                  r'\1[redacted]@', text)
    return text


def _strip_invisible(text):
    # remove bidi and zero-width except U+200D (ZWJ)
    out = []
    for ch in text:
        o = ord(ch)
        if o in (0x200B, 0x200C, 0x200E, 0x200F, 0x202A, 0x202B,
                 0x202C, 0x202D, 0x202E, 0x2066, 0x2067, 0x2068,
                 0x2069, 0xFEFF):
            continue
        out.append(ch)
    return ''.join(out)


def trend_blueprint(trend):
    _check_str(trend, "trend", 200, allow_empty=False, blank_ok=False)
    scrubbed = _scrub_secrets(trend)
    scrubbed = _strip_invisible(scrubbed)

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

    tokens = re.findall(r'[a-z0-9]+', scrubbed.lower())

    keyword_positions = []
    for i, token in enumerate(tokens):
        if token in keyword_map:
            keyword_positions.append((i, token, keyword_map[token]))

    negator_positions = [i for i, token in enumerate(tokens)
                         if token in negators_pre | negators_post | {negator_na}]

    negated_keyword_indices = set()

    for idx in negator_positions:
        neg_word = tokens[idx]
        target = None
        if neg_word in negators_pre:
            for j in range(idx + 1, min(idx + 3, len(tokens))):
                if j in [k for k, _, _ in keyword_positions]:
                    target = j
                    break
        elif neg_word in negators_post:
            for j in range(idx - 1, max(idx - 3, -1), -1):
                if j in [k for k, _, _ in keyword_positions]:
                    target = j
                    break
        elif neg_word == negator_na:
            prev_found = None
            for j in range(idx - 1, max(idx - 3, -1), -1):
                if j in [k for k, _, _ in keyword_positions]:
                    prev_found = j
                    break
            if prev_found is not None:
                target = prev_found
            else:
                for j in range(idx + 1, min(idx + 3, len(tokens))):
                    if j in [k for k, _, _ in keyword_positions]:
                        target = j
                        break
        if target is not None:
            negated_keyword_indices.add(target)

    cat = "before_after"
    for idx, word, category in sorted(keyword_positions, key=lambda x: x[0]):
        if idx not in negated_keyword_indices:
            cat = category
            break

    r = pick_recipe([], category=cat, seed="trend:" + scrubbed[:80])
    r["trend"] = scrubbed
    r["blueprint"] = f"{cat}: {r['effect']} + {r['transition']}, thumbnail {r['thumbnail']}, song {r['song_mood']}, hook {r['hook']}, pacing {r['pacing']}"
    return r


def _normalize_metric_value(value, name, is_retention=False):
    if value is None:
        return None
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


def _validate_snapshot_entry(s):
    if not isinstance(s, dict):
        raise ValueError("snapshot entry must be dict")
    _reject_unknown(s, _SNAPSHOT_ALLOWED, "snapshot")
    ck = _safe_get(s, 'combo_key')
    if not _valid_hex(ck):
        raise ValueError("Invalid snapshot combo_key")
    cat = _safe_get(s, 'category')
    if cat not in _CATEGORIES:
        raise ValueError("Unknown snapshot category")
    views = _safe_get(s, 'views')
    likes = _safe_get(s, 'likes')
    shares = _safe_get(s, 'shares')
    retention = _safe_get(s, 'retention')
    at = _safe_get(s, 'at')
    if views is not None:
        if type(views) is not int or isinstance(views, bool) or views < 0 or views > 10**12:
            raise ValueError("Invalid views")
    if likes is not None:
        if type(likes) is not int or isinstance(likes, bool) or likes < 0 or likes > 10**12:
            raise ValueError("Invalid likes")
    if shares is not None:
        if type(shares) is not int or isinstance(shares, bool) or shares < 0 or shares > 10**12:
            raise ValueError("Invalid shares")
    if retention is not None:
        if (type(retention) not in (int, float)) or isinstance(retention, bool) or not math.isfinite(float(retention)) or not (0.0 <= float(retention) <= 1.0):
            raise ValueError("Invalid retention")
    if at is not None:
        if type(at) is not int or isinstance(at, bool):
            raise ValueError("Invalid at timestamp")
    if views is not None:
        if likes is not None and likes > views:
            raise ValueError("likes cannot exceed views")
        if shares is not None and shares > views:
            raise ValueError("shares cannot exceed views")


def record_snapshot(state, recipe, metrics):
    if not isinstance(state, dict):
        raise ValueError("state must be dict")
    if _safe_contains(state, "framewalaSnapshots"):
        if not isinstance(state["framewalaSnapshots"], list):
            raise ValueError("framewalaSnapshots must be list")
        for s in state["framewalaSnapshots"]:
            _validate_snapshot_entry(s)

    cat, ck, _axes, _rc = _validate_recipe(recipe, require_all_axes=True)

    if not isinstance(metrics, dict):
        raise ValueError("metrics must be dict")
    _reject_unknown(metrics, {"views", "likes", "shares", "retention"}, "metrics")

    views = _normalize_metric_value(_safe_get(metrics, 'views'), "views")
    likes = _normalize_metric_value(_safe_get(metrics, 'likes'), "likes")
    shares = _normalize_metric_value(_safe_get(metrics, 'shares'), "shares")
    retention = _normalize_metric_value(_safe_get(metrics, 'retention'), "retention", is_retention=True)

    if views is not None:
        if likes is not None and likes > views:
            raise ValueError("likes cannot exceed views")
        if shares is not None and shares > views:
            raise ValueError("shares cannot exceed views")

    snap = {
        "combo_key": ck,
        "category": cat,
        "views": views,
        "likes": likes,
        "shares": shares,
        "retention": retention,
        "at": int(time.time()),
    }
    if not _safe_contains(state, "framewalaSnapshots"):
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
    for s in snapshots:
        _validate_snapshot_entry(s)

    agg = {}
    seen = {}
    for s in snapshots:
        cat = s["category"]
        ck = s["combo_key"]
        views = s.get("views")
        shares = s.get("shares")
        if views is None or shares is None:
            continue  # missing metric -> excluded
        if cat not in seen:
            seen[cat] = set()
        if ck in seen[cat]:
            continue  # duplicate combo_key
        seen[cat].add(ck)
        # per-snapshot contribution capped at 1.0
        contrib = min(1.0, (views + 10 * shares) / 10000.0)
        agg[cat] = agg.get(cat, 0.0) + contrib
    return {c: min(3.0, v) for c, v in agg.items()}


def append_history(state, recipe):
    if not isinstance(state, dict):
        raise ValueError("state must be dict")
    if _safe_contains(state, "framewalaHistory"):
        if not isinstance(state["framewalaHistory"], list):
            raise ValueError("framewalaHistory must be list")
        for h in state["framewalaHistory"]:
            _parse_history_entry(h)

    cat, ck, axes, rc = _validate_recipe(recipe, require_all_axes=True)
    lv = _safe_get(recipe, "line_variant")
    if lv is not None and (isinstance(lv, bool)
                           or not isinstance(lv, int) or not 0 <= lv < 6):
        raise ValueError("line_variant galat hai")
    entry = {"category": cat, "combo_key": ck}
    entry.update({axis: axes[axis] for axis in _AXES})
    entry["style"] = cat
    if lv is not None:
        entry["line_variant"] = lv
    # preserve validated trend/blueprint strings (scrubbed — raw
    # secret recipe se state history mein na jaye)
    for key in ("trend", "blueprint"):
        if _safe_contains(recipe, key):
            entry[key] = _strip_invisible(
                _scrub_secrets(_safe_get(recipe, key)))
    entry["at"] = int(time.time())
    if not _safe_contains(state, "framewalaHistory"):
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
    if isinstance(source_assets, (str, os.PathLike)):
        source_assets = [source_assets]
    if not isinstance(source_assets, (list, tuple)) or not source_assets:
        problems.append("source_assets khaali hai — asal input lazmi hai")
    else:
        if len(source_assets) > 10:
            problems.append("source_assets count 10 se zyada hai")
        seen_paths = set()
        seen_inodes = set()
        seen_roles = set()
        for i, asset in enumerate(source_assets):
            if isinstance(asset, dict):
                try:
                    _reject_unknown(asset, _ASSET_ALLOWED, "asset")
                    path = asset.get("path") or asset.get("file")
                    role = asset.get("role") or f"source{i + 1}"
                except Exception as e:
                    problems.append(f"source {i}: {e}")
                    continue
            else:
                path, role = asset, f"source{i + 1}"
            if not isinstance(path, str) or not path:
                problems.append(f"source {i}: path galat hai")
                continue
            if not isinstance(role, str) or not _ROLE_RE.match(role):
                problems.append(f"source {i}: role galat hai")
                continue
            if role in seen_roles:
                problems.append(f"source {i}: duplicate role {role!r}")
                continue
            seen_roles.add(role)
            if os.path.islink(path):
                problems.append(f"source {i}: symlink allowed nahi hai")
                continue
            if not os.path.isfile(path):
                problems.append(f"source {i}: asal file nahi hai")
                continue
            try:
                real = os.path.realpath(path)
                st = os.stat(path)
            except OSError:
                problems.append(f"source {i}: file padhi nahi gayi")
                continue
            if real in seen_paths:
                problems.append(f"source {i}: duplicate source path")
                continue
            seen_paths.add(real)
            inode = (st.st_dev, st.st_ino)
            if inode in seen_inodes:
                problems.append(f"source {i}: duplicate file (hardlink)")
                continue
            seen_inodes.add(inode)
            if st.st_size <= 0:
                problems.append(f"source {i}: file khaali hai")
                continue
            assets.append({"role": role, "path": real, "bytes": st.st_size})

    applied = []
    if not problems and axes:
        applied = [f"{axis}={axes[axis]}" for axis in _AXES if axis in axes]
    return {"ok": not problems, "recipe_key": key, "combo_key": ck,
            "category": chosen, "source_assets": assets,
            "applied_effects": applied, "problems": problems}
