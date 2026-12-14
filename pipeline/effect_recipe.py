"""FrameWala Effect Recipe Engine (ChatGPT plan amal, 14 Dec).

Har category mein 1000+ combo: effect x transition x thumbnail x
song_mood x hook x pacing. Last-60 cooldown per category — pichhli
60 reel (usi category) ka combo dobara nahi. Persistent history
state["framewalaHistory"] mein rehti hai; performance snapshots
state["framewalaSnapshots"] mein, achha chalne wala style zyada
chuna jata hai. System hi banata hai, haath se reel nahi.
"""
import hashlib, itertools, json, time

CATEGORIES = ["animation_2d", "lyric_typography", "pencil_art",
              "portrait_edit", "wedding_cinematic", "haldi_edit",
              "color_grade", "vn_template", "before_after", "party_edit"]

AXES = {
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
COOLDOWN = 60  # FrameWala bhi last-60 (Phase 1.2)

def combo_count():
    n = 1
    for v in AXES.values():
        n *= len(v)
    return n  # per category

def recipe_key(r):
    return hashlib.sha256(json.dumps(
        {k: r.get(k) for k in ("category",) + tuple(AXES)},
        sort_keys=True).encode()).hexdigest()[:16]

def _candidate(category, seed, counter):
    h = hashlib.sha256(f"{seed}|{category}|{counter}".encode()).digest()
    r = {"category": category}
    for i, (axis, vals) in enumerate(AXES.items()):
        r[axis] = vals[h[i] % len(vals)]
    r["combo_key"] = recipe_key(r)
    return r

def pick_recipe(history=None, category=None, seed="", snapshots=None):
    """History: recipe dicts (persistent). Last-60 per category
    cooldown + sabse kam use category + performance score."""
    history = [h for h in (history or []) if isinstance(h, dict)]
    if category is None:
        counts = {c: sum(1 for h in history
                          if h.get("category") == c or h.get("style") == c)
                  for c in CATEGORIES}
        scores = category_scores(snapshots)
        category = sorted(CATEGORIES, key=lambda c: (
            counts[c] - scores.get(c, 0),
            hashlib.sha256((seed + c).encode()).hexdigest()))[0]
    recent = [h for h in history
              if (h.get("category") or h.get("style")) == category][-COOLDOWN:]
    banned = {h.get("combo_key") for h in recent}
    for counter in range(10000):
        r = _candidate(category, seed or "framewala", counter)
        if r["combo_key"] not in banned:
            r["cooldown_ok"] = True
            return r
    raise RuntimeError("recipe cooldown mein combo nahi mila")

def trend_blueprint(trend):
    """Trend text se recipe blueprint — reference pattern, copy nahi."""
    t = (trend or "").lower()
    table = [("haldi", "haldi_edit"), ("wedding", "wedding_cinematic"),
             ("shaadi", "wedding_cinematic"), ("pencil", "pencil_art"),
             ("sketch", "pencil_art"), ("lyric", "lyric_typography"),
             ("animation", "animation_2d"), ("anime", "animation_2d"),
             ("party", "party_edit"), ("birthday", "party_edit"),
             ("portrait", "portrait_edit"), ("grade", "color_grade"),
             ("lut", "color_grade"), ("template", "vn_template"),
             ("vn", "vn_template")]
    cat = next((c for k, c in table if k in t), "before_after")
    r = pick_recipe([], category=cat, seed="trend:" + t[:80])
    r["trend"] = trend
    r["blueprint"] = (f"{cat}: {r['effect']} + {r['transition']}, "
                      f"thumbnail {r['thumbnail']}, song {r['song_mood']}, "
                      f"hook {r['hook']}, pacing {r['pacing']}")
    return r

def record_snapshot(state, recipe, metrics):
    """Performance snapshot persistent — views/likes/shares/retention."""
    snaps = state.setdefault("framewalaSnapshots", [])
    snap = {"combo_key": recipe.get("combo_key"),
            "category": recipe.get("category") or recipe.get("style"),
            "views": int(metrics.get("views") or 0),
            "likes": int(metrics.get("likes") or 0),
            "shares": int(metrics.get("shares") or 0),
            "retention": float(metrics.get("retention") or 0),
            "at": int(time.time())}
    snaps.append(snap)
    del snaps[:-500]
    return snap

def category_scores(snapshots):
    """Snapshot se category score 0..3 — achha style aage badhe."""
    agg = {}
    for s in snapshots or []:
        if isinstance(s, dict) and s.get("category"):
            a = agg.setdefault(s["category"], [0, 0])
            a[0] += s.get("views", 0) + 10 * s.get("shares", 0)
            a[1] += 1
    return {c: min(3.0, (v[0] / max(1, v[1])) / 1000.0)
            for c, v in agg.items()}

def append_history(state, recipe):
    hist = state.setdefault("framewalaHistory", [])
    entry = {k: recipe.get(k) for k in
             ("category", "combo_key") + tuple(AXES)}
    entry["style"] = recipe.get("category")
    entry["at"] = int(time.time())
    hist.append(entry)
    del hist[:-1000]
    return entry
