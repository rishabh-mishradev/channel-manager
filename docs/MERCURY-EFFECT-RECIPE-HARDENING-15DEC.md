# Mercury draft — effect_recipe cooldown-repeat + secret-leak + fake-zero hardening (15 Dec 2026)

Apply NAHI hua. Asal pipeline untouched, posting taale band.
Ye is cycle ka 5th unapplied draft hai (4 pehle: kaggle-api, thumbnail-engine, comment-dm, provider-quota).

## Gap (probe se sabit, asal code; repeat nahi — effect_recipe par dedicated semantic hardening pehle nahi tha, sirf defect4 gate/review tha)
- Last-60 cooldown repeat: history entry `{"category":"haldi_edit","recipe":{chhe axes}}` (combo_key kahin nahi) accept hota tha par ban kuch nahi — same seed par wahi combo dobara mil gaya.
- Partial-axes history + nakli valid-hex combo_key (`effect` sirf + `0000000000000000`) accept, ban sirf nakli key par — asal combo repeat.
- trend_blueprint secret leak: `api_key: supersecretvalue` (colon wala), ghp_/gsk_/AIza token, URL userinfo `https://user:pass123@example.com/x` — sab `trend` mein verbatim. Bidi U+202E / zero-width U+200B bhi pass.
- validate_recipe_manifest nakli before/after: ek hi file dono role mein `ok=True`; role mein newline/secret-like text verbatim wapas.
- record_snapshot nakli zero: khaali metrics `{}` par views/likes/shares 0, retention 0.0 likh jata tha (missing = None niyam tootta tha); partial recipe + nakli combo_key accept; likes > views accept.
- category_scores: missing views/shares nakli 0.0 score; ek nakli snapshot views=10**12 par max score 3.0.
- append_history purani corrupt history entry (`{"category":"bogus","combo_key":"zz"}`) bina jaanche rehne deta tha; recipe_key style/category asahmati ignore karta tha.

## Mercury rounds (low, max 65536, ek-ek call, kul 123,443 token)
- R1: 25,378 token. Overlay 27 test mein 11 ERROR + 1 FAIL — allowlist `cooldown_ok` reject karta tha (pick_recipe ka apna output hi history/append/record mein fail), ghp_ prefix scrub ke baad bacha.
- R2 corrected: 21,703 token. 29 test, 2 FAIL + 1 ERROR — nested axes-only history ban nahi hua (combo_key lazmi maanga), ek test khud galat tha (valid append par ValueError maanga), trend/blueprint history mein preserve nahi hue.
- R3 corrected: 52,225 token. 29/29 PASS. Muse ne asal caller jaancha: framewala_variety recipe mein `line_variant` hota hai, allowlist use reject karta tha — generation_jobs ka append/record chup-chaap fail hota (Exception catch hai wahan).
- R4 corrected: 24,137 token. Sirf line_variant allowlist + validation (int 0..5, bool reject); R3 se diff chhota, scope regression nahi.

## Jaanch (offline /tmp overlay, network-zero, asal code untouched)
- Naya test **30/30 PASS**. Muse probe dobara: nested history ban, partial/nakli-ck/unknown-key (publish_now) reject, recipe_key asahmati reject, corrupt purani history reject, snapshot nakli-ck/likes>views reject, trend colon/ghp/gsk/AIza/userinfo/bidi/zero-width sab clean, Devanagari + ZWJ conjunct barkarar aur category sahi, manifest same-file/hardlink/bad-role `ok=False`, missing metrics snapshot mein None, missing-metric score khaali (nakli zero nahi), duplicate combo x10 score ek jitna (0.52), 50 same-category combo alag, 50 rotation mein 10 category + 50 alag key, framewala_variety asal caller append+snapshot+history-pick PASS, public CATEGORIES tamper se vyavhaar nahi badla.

## Behaviour (apply par owner ko batana hai)
- History/recipe/snapshot/metric dict allowlist sakht: unknown key reject. pick ke apne key (cooldown_ok/unique/trend/blueprint/line_variant) validated hokar chalte hain.
- History mein full axes bina combo_key chalega (key recompute hokar ban hoga); partial axes ya nakli combo_key reject.
- Missing metric hamesha None; category_scores missing-metric snapshot ko score se bahar rakhega, per-snapshot yogdaan cap 1.0, duplicate combo_key ek hi baar gina jayega. Snapshot entry mein combo_key lazmi hai — purani bina-ck entry score par ValueError degi.
- Manifest mein ek hi asal file (path ya hardlink) do role mein nahi chalegi; role chhota safe label hi.
- trend/blueprint append_history par history entry mein preserve honge (scrubbed, bounded).

## NOT VERIFIED
- Asal reel render par recipe ka asar, Windows laptop, live kuch nahi. Kuch post/push/deploy/network nahi, posting taale band.

## Final code (poora module replacement)

```python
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
_HISTORY_ALLOWED = set(_AXES.keys()) | {"category", "style", "combo_key",
                                         "recipe", "line_variant", "at",
                                         "cooldown_ok", "unique",
                                         "trend", "blueprint"}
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
    # preserve validated trend/blueprint strings
    for key in ("trend", "blueprint"):
        if _safe_contains(recipe, key):
            entry[key] = _safe_get(recipe, key)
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
```

## Naya test (pipeline/tests/test_effect_recipe_hardening_15dec.py)

```python
import os, sys, tempfile, unittest, json, math
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import effect_recipe as er


class TestEffectRecipe(unittest.TestCase):

    def test_combo_count_and_categories(self):
        self.assertGreaterEqual(er.combo_count(), 1000)
        self.assertEqual(len(er.CATEGORIES), 10)
        self.assertIn("party_edit", er.CATEGORIES)

    def test_pick_recipe_dedupe_same_category(self):
        hist, keys = [], []
        for i in range(50):
            r = er.pick_recipe(hist, category="wedding_cinematic", seed=f"r{i}")
            hist.append(r)
            keys.append(r["combo_key"])
        self.assertEqual(len(set(keys)), 50)
        r = er.pick_recipe(hist, category="wedding_cinematic", seed="r50")
        self.assertNotIn(r["combo_key"], keys[-50:])

    def test_pick_recipe_category_rotation(self):
        hist2, cats = [], []
        for i in range(50):
            r = er.pick_recipe(hist2, seed=f"s{i}")
            hist2.append(r)
            cats.append(r["category"])
        self.assertEqual(len(set(cats)), 10)
        self.assertEqual(len({h["combo_key"] for h in hist2}), 50)

    def test_trend_blueprint_haldi(self):
        b = er.trend_blueprint("haldi trending reel")
        self.assertEqual(b["category"], "haldi_edit")
        self.assertTrue(b["blueprint"])

    def test_record_snapshot_and_scores(self):
        state = {}
        hist2 = []
        for i in range(5):
            r = er.pick_recipe(hist2, seed=f"t{i}")
            hist2.append(r)
        er.append_history(state, hist2[0])
        er.record_snapshot(state, hist2[0], {"views": 5000, "shares": 20})
        self.assertTrue(state["framewalaHistory"])
        self.assertTrue(state["framewalaSnapshots"])
        scores = er.category_scores(state["framewalaSnapshots"])
        self.assertTrue(scores)
        # missing metrics become None
        snap = state["framewalaSnapshots"][0]
        self.assertIsNone(snap["likes"])
        self.assertIsNone(snap["retention"])

    def test_framewala_variety_integration(self):
        hist2 = []
        for i in range(5):
            r = er.pick_recipe(hist2, seed=f"v{i}")
            hist2.append(r)
        import framewala_variety as fv
        pick = fv.pick_next(hist2, seed="x")
        self.assertEqual(pick["recipe"]["combo_key"], pick["combo_key"])
        self.assertIn(pick["style"], er.CATEGORIES)

    def test_history_nested_recipe_bans(self):
        # nested recipe with full axes but no combo_key must ban the combo
        base = er.pick_recipe([], category="haldi_edit", seed="n1")
        nested = {k: base[k] for k in er.AXES}
        entry = {"category": "haldi_edit", "recipe": nested}
        hist = [entry]
        # same seed should not return same combo
        r = er.pick_recipe(hist, category="haldi_edit", seed="n1")
        self.assertNotEqual(r["combo_key"], base["combo_key"])

    def test_history_partial_axes_rejected(self):
        entry = {"category": "haldi_edit", "effect": "beat_pop",
                 "combo_key": "0000000000000000"}
        with self.assertRaises(ValueError):
            er._parse_history_entry(entry)

    def test_history_unknown_key_rejected(self):
        entry = {"category": "haldi_edit", "combo_key": "a" * 16,
                 "publish_now": True}
        with self.assertRaises(ValueError):
            er._parse_history_entry(entry)

    def test_history_axes_combo_mismatch_rejected(self):
        base = er.pick_recipe([], category="haldi_edit", seed="m1")
        entry = {"category": "haldi_edit", "combo_key": "0" * 16}
        entry.update({k: base[k] for k in er.AXES})
        with self.assertRaises(ValueError):
            er._parse_history_entry(entry)

    def test_trend_blueprint_secret_scrub(self):
        cases = [
            "haldi api_key: supersecretvalue",
            "haldi ghp_abc123secret",
            "haldi gsk_abc123secret",
            "haldi AIzaSyA1234567890",
            "haldi token=abc123",
            "haldi password=secret",
            "haldi bearer tok123",
            "haldi 123456789:FAKEEFGHIJKLMNOPQRSTUVWXYZabcdefghij",
            "haldi https://user:pass123@example.com/x",
        ]
        for text in cases:
            b = er.trend_blueprint(text)
            self.assertNotIn("supersecretvalue", b["trend"])
            self.assertNotIn("pass123", b["trend"])
            self.assertNotIn("ghp_", b["trend"])
            self.assertNotIn("gsk_", b["trend"])
            self.assertNotIn("AIza", b["trend"])
            self.assertNotIn("abc123", b["trend"])
            self.assertNotIn("tok123", b["trend"])
            self.assertNotIn("ABCDEFGHIJKLMNOPQRSTUVWXYZ", b["trend"])

    def test_trend_blueprint_bidi_invisible_stripped(self):
        text = "haldi \u202Etrend\u202C \u200Btest"
        b = er.trend_blueprint(text)
        self.assertNotIn("\u202E", b["trend"])
        self.assertNotIn("\u200B", b["trend"])
        # Devanagari + ZWJ preserved
        text2 = "haldi \u0915\u0943\u0937\u094D\u0923 \u200D"
        b2 = er.trend_blueprint(text2)
        self.assertIn("\u0915\u0943\u0937\u094D\u0923", b2["trend"])
        self.assertIn("\u200D", b2["trend"])

    def test_record_snapshot_requires_full_recipe(self):
        state = {}
        partial = {"category": "haldi_edit", "effect": "beat_pop",
                   "combo_key": "0" * 16}
        with self.assertRaises(ValueError):
            er.record_snapshot(state, partial, {"views": 10})

    def test_record_snapshot_rejects_unknown_metrics(self):
        state = {}
        r = er.pick_recipe([], category="haldi_edit", seed="u1")
        with self.assertRaises(ValueError):
            er.record_snapshot(state, r, {"views": 10, "bogus": 1})

    def test_record_snapshot_rejects_likes_gt_views(self):
        state = {}
        r = er.pick_recipe([], category="haldi_edit", seed="u2")
        with self.assertRaises(ValueError):
            er.record_snapshot(state, r, {"views": 10, "likes": 11})

    def test_record_snapshot_validates_existing_snapshots(self):
        state = {}
        r = er.pick_recipe([], category="haldi_edit", seed="u3")
        er.record_snapshot(state, r, {"views": 10, "shares": 1})
        # corrupt existing snapshot
        state["framewalaSnapshots"][0]["category"] = "bogus"
        with self.assertRaises(ValueError):
            er.record_snapshot(state, r, {"views": 10, "shares": 1})
        # state unchanged
        self.assertEqual(state["framewalaSnapshots"][0]["category"], "bogus")
        self.assertEqual(len(state["framewalaSnapshots"]), 1)

    def test_category_scores_missing_metrics_excluded(self):
        state = {}
        r = er.pick_recipe([], category="haldi_edit", seed="c1")
        er.record_snapshot(state, r, {"views": 5000, "shares": 20})
        # add a snapshot with missing views
        r2 = er.pick_recipe([], category="haldi_edit", seed="c2")
        er.record_snapshot(state, r2, {"shares": 5})
        scores = er.category_scores(state["framewalaSnapshots"])
        # only the first snapshot contributes
        self.assertAlmostEqual(scores["haldi_edit"], min(3.0, (5000 + 200) / 10000.0))

    def test_category_scores_single_snapshot_capped(self):
        state = {}
        r = er.pick_recipe([], category="haldi_edit", seed="c3")
        er.record_snapshot(state, r, {"views": 10**12, "shares": 10**12})
        scores = er.category_scores(state["framewalaSnapshots"])
        self.assertLess(scores["haldi_edit"], 3.0)

    def test_category_scores_duplicate_combo_not_inflate(self):
        state = {}
        r = er.pick_recipe([], category="haldi_edit", seed="c4")
        er.record_snapshot(state, r, {"views": 5000, "shares": 20})
        er.record_snapshot(state, r, {"views": 5000, "shares": 20})
        scores = er.category_scores(state["framewalaSnapshots"])
        self.assertAlmostEqual(scores["haldi_edit"], min(3.0, (5000 + 200) / 10000.0))

    def test_append_history_validates_existing(self):
        state = {}
        r = er.pick_recipe([], category="haldi_edit", seed="a1")
        er.append_history(state, r)
        state["framewalaHistory"][0]["category"] = "bogus"
        with self.assertRaises(ValueError):
            er.append_history(state, r)
        self.assertEqual(len(state["framewalaHistory"]), 1)

    def test_recipe_key_rejects_unknown_and_disagreement(self):
        r = er.pick_recipe([], category="haldi_edit", seed="k1")
        with self.assertRaises(ValueError):
            er.recipe_key({**r, "publish_now": True})
        with self.assertRaises(ValueError):
            er.recipe_key({**r, "style": "party_edit"})

    def test_validate_recipe_manifest_duplicate_source(self):
        with tempfile.NamedTemporaryFile(delete=False) as f:
            f.write(b"data")
            path = f.name
        try:
            r = er.pick_recipe([], category="haldi_edit", seed="m1")
            res = er.validate_recipe_manifest(
                r, [{"path": path, "role": "before"},
                    {"path": path, "role": "after"}])
            self.assertFalse(res["ok"])
            self.assertTrue(any("duplicate" in p for p in res["problems"]))
        finally:
            os.unlink(path)

    def test_validate_recipe_manifest_role_validation(self):
        with tempfile.NamedTemporaryFile(delete=False) as f:
            f.write(b"data")
            path = f.name
        try:
            r = er.pick_recipe([], category="haldi_edit", seed="m2")
            res = er.validate_recipe_manifest(
                r, [{"path": path, "role": "bad role\nsecret"}])
            self.assertFalse(res["ok"])
            self.assertTrue(any("role" in p for p in res["problems"]))
        finally:
            os.unlink(path)

    def test_validate_recipe_manifest_unknown_asset_key(self):
        with tempfile.NamedTemporaryFile(delete=False) as f:
            f.write(b"data")
            path = f.name
        try:
            r = er.pick_recipe([], category="haldi_edit", seed="m3")
            res = er.validate_recipe_manifest(
                r, [{"path": path, "role": "before", "evil": 1}])
            self.assertFalse(res["ok"])
            self.assertTrue(any("Unknown" in p for p in res["problems"]))
        finally:
            os.unlink(path)

    def test_validate_recipe_manifest_never_raises(self):
        # evil inputs
        class EvilDict(dict):
            def get(self, *a, **k):
                raise RuntimeError("boom")
        res = er.validate_recipe_manifest(EvilDict(), [])
        self.assertIsInstance(res, dict)
        self.assertFalse(res["ok"])

    def test_evil_inputs_raise_valueerror(self):
        class EvilDict(dict):
            def get(self, *a, **k):
                raise RuntimeError("boom")
            def keys(self):
                raise RuntimeError("boom")
            def __contains__(self, key):
                raise RuntimeError("boom")
        with self.assertRaises(ValueError):
            er._parse_history_entry(EvilDict())
        with self.assertRaises(ValueError):
            er._validate_recipe(EvilDict())
        with self.assertRaises(ValueError):
            er.recipe_key(EvilDict())
        with self.assertRaises(ValueError):
            er.record_snapshot({}, er.pick_recipe([], category="haldi_edit", seed="e1"), EvilDict())
        # evil state dict must raise ValueError
        r = er.pick_recipe([], category="haldi_edit", seed="e2")
        with self.assertRaises(ValueError):
            er.append_history(EvilDict(), r)
        with self.assertRaises(ValueError):
            er.record_snapshot(EvilDict(), r, {"views": 10})
        # valid call succeeds
        state = {}
        er.append_history(state, r)
        self.assertIn("framewalaHistory", state)

    def test_pick_recipe_unique_means_not_in_banned(self):
        hist = []
        r1 = er.pick_recipe(hist, category="haldi_edit", seed="p1")
        hist.append(r1)
        r2 = er.pick_recipe(hist, category="haldi_edit", seed="p1")
        self.assertTrue(r2["unique"])
        self.assertNotEqual(r1["combo_key"], r2["combo_key"])

    def test_recipe_allows_metadata_keys(self):
        # pick_recipe output must be accepted by append_history and record_snapshot
        r = er.pick_recipe([], category="haldi_edit", seed="meta1")
        state = {}
        er.append_history(state, r)
        er.record_snapshot(state, r, {"views": 10})
        self.assertIn("cooldown_ok", r)
        self.assertIn("unique", r)

    def test_trend_blueprint_output_accepted_by_history(self):
        b = er.trend_blueprint("haldi trending")
        state = {}
        er.append_history(state, b)
        self.assertIn("trend", state["framewalaHistory"][0])
        self.assertIn("blueprint", state["framewalaHistory"][0])

    def test_line_variant_validation(self):
        # valid: line_variant=3 passes all three paths
        r = er.pick_recipe([], category="haldi_edit", seed="lv_good")
        r["line_variant"] = 3
        state = {}
        er.append_history(state, r)
        self.assertEqual(state["framewalaHistory"][0]["line_variant"], 3)
        er.record_snapshot(state, r, {"views": 10})
        # pick_recipe history parsing accepts entry carrying line_variant
        r2 = er.pick_recipe(state["framewalaHistory"], category="haldi_edit", seed="lv_next")
        self.assertIsInstance(r2, dict)
        self.assertIn("combo_key", r2)

        # invalid values rejected by append_history and record_snapshot
        for bad in (6, True, "3"):
            r_bad = er.pick_recipe([], category="haldi_edit", seed="lv_bad")
            r_bad["line_variant"] = bad
            with self.assertRaises(ValueError):
                er.append_history({}, r_bad)
            with self.assertRaises(ValueError):
                er.record_snapshot({}, r_bad, {"views": 10})


if __name__ == "__main__":
    unittest.main()
```
