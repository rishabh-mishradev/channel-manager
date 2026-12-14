"""FrameWala variety engine — har reel unique (Rishabh brief).

Sirf before-after ki bandish khatm. Har reel ka editing style, effect,
thumbnail pattern, song mood aur reference pattern alag hoga; history
mein jo combo ban chuka hai woh repeat nahi hoga (dedupe). System
khud chunta hai — haath se reel nahi banti.
"""
import hashlib, json

STYLES = [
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

def combo_key(pick):
    return hashlib.sha256(json.dumps(
        {k: pick[k] for k in ("style", "effect", "thumbnail",
                              "song_mood", "reference")},
        sort_keys=True).encode()).hexdigest()[:16]

def pick_next(history=None, seed=""):
    """History (combo_key ya style naam ki list) se repeat roko.
    Sabse kam use hua style pehle; tie par seed se deterministic."""
    history = list(history or [])
    used_keys = {h.get("combo_key") if isinstance(h, dict) else h
                 for h in history}
    used_styles = [h.get("style") if isinstance(h, dict) else h
                   for h in history]
    fresh = [s for s in STYLES if combo_key(s) not in used_keys]
    pool = fresh or list(STYLES)  # sab ban chuke toh naya chakkar
    def rank(s):
        tie = hashlib.sha256((seed + s["style"]).encode()).hexdigest()
        return (used_styles.count(s["style"]), tie)
    pick = dict(sorted(pool, key=rank)[0])
    try:
        import effect_recipe
        recipe = effect_recipe.pick_recipe(history, category=pick["style"],
                                           seed=seed)
        pick.update({k: recipe[k] for k in
                     ("effect", "transition", "thumbnail", "song_mood",
                      "hook", "pacing")})
        pick["recipe"] = recipe
        pick["combo_key"] = recipe["combo_key"]
    except Exception:
        pick["combo_key"] = combo_key(pick)
    pick["unique"] = pick["combo_key"] not in used_keys
    return pick
