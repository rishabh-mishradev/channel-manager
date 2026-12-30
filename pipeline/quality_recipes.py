"""Per-channel quality recipes + 26 Dec reference levels.

Ek jagah har channel/format ka pakka recipe:
- script formula (hook, scene, punchline, CTA, negative)
- photo prompt suffix (composition, camera, lens, light, mood, character)
- voice / caption / thumbnail rules
- reference levels from the 26 Dec owner brief (with what was opened)

Photo suffix yahan sirf safe photographic shabd rakhta hai — real-photo
gate (real_photo_rules) waisa hi sakht rehta hai. Song ka per-line
painting plan alag hai (owner ka 'Khat' level); usko default photo
route par nahi bheja jata jab tak painting route live verify na ho.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

try:
    from real_photo_rules import (banned_style_in,
                                  ensure_real_photo_prompt,
                                  sanitize_banned_style)
except ImportError:  # pragma: no cover - package import
    from .real_photo_rules import (banned_style_in,
                                   ensure_real_photo_prompt,
                                   sanitize_banned_style)

CHANNELS = ("snap", "ramtech", "editing")

CHANNEL_RECIPES: Dict[str, Dict[str, Any]] = {
    "snap": {
        "name": "SnapBakchod",
        "identity": "Relatable Hindi comedy + shayari + weekly long song; real scene, natural tone, last line sawal/tag.",
        "script_structure": (
            "0-2s pehla frame + hook line; 2-8s asli specific scene; "
            "8-15s reversal/punchline; aakhri line sawal ya tag. "
            "Generic gyaan, ghisi line aur repeat hook band."
        ),
        "hook_rule": "Pehle 2 second mein scene + hook dikhna chahiye; ek frame par ek main baat.",
        "visual": (
            "Real-life candid Indian everyday scene, ek asli jaisa insaan, "
            "natural roshni, chehra frame ke andar, background saaf; "
            "overlay ke liye ek taraf khaali jagah."
        ),
        # 30 Dec jad: photo model ko Hinglish visual samajh nahi aata
        # tha aur teeno channel ek jaisi photo dete the. Photo prompt
        # ke liye alag English pehchan (jagah/rang/composition) lazmi.
        "photo_identity": (
            "SnapBakchod look: warm Indian home/hostel colours, "
            "off-centre, clean side space."
        ),
        "photo_composition": (
            "Composition: ordinary Indian person, real home/hostel "
            "moment, medium shot, eye-level 35mm, warm daylight, "
            "face sharp in frame."
        ),
        "visual_negative_extra": "no corporate office, no shop counter",
        "negative": [
            "blank or text-only frame",
            "cartoon/anime/AI-faceless look",
            "third-quality low-grade image",
            "photo-zoom ko video kehna",
            "galat spelling ya shabd repeat",
            "robot ya do awaazein",
            "unnecessary caption",
        ],
        "voice": "Ek natural Hinglish awaaz: comedy Madhur (-4%), shayari Swara (-8%/+2Hz), Kuch Nahi Hua jaisi ek hi awaaz.",
        "caption": "Exact bole shabd, sahi spelling, repeat nahi, ek jagah sthir, word-by-word awaaz se mila hua.",
        "thumbnail": "Pehla frame hi thumbnail: bada saaf Hindi/Hinglish word + asli chehra, gaali/spam nahi.",
        "video_motion": (
            "Asal character camera ke saamne bolta-hilta dikhe: natural "
            "haath ke ishaare, chehre ke expression badalte hue, ek "
            "continuous real-life shot; photo-zoom, slideshow ya "
            "static photo par camera ghumana kabhi nahi."
        ),
        "reference": "Owner Pucchi formula: asli scene, natural tone, sawal wala ant; DcxSO0sBUcF kinetic text level.",
    },
    "ramtech": {
        "name": "RamTech Labs",
        "identity": "Web/app studio funnel: ek unique tech problem, asli system/demo proof, soft polite Hinglish explainer.",
        "script_structure": (
            "0-2s ek occupation ka unique dard; 2-8s manual kaam ka asar; "
            "8-15s system demo/proof (concept ho toh 'concept demo' label); "
            "aakhri line ek shabd comment keyword. Fake client/price/result band."
        ),
        "hook_rule": "Pehle 2 second mein occupation + dard ya daam ka farak; brand intro opener band.",
        "visual": (
            "Asli Indian chhote business ka kaamkaj (dukaan/cafe/clinic/garage), "
            "owner ya customer frame mein, phone/counter prop, saaf daylight, "
            "professional safai; demo/mockup par concept label."
        ),
        "photo_identity": (
            "RamTech look: chhote business ki tidy workplace, "
            "owner/customer at counter, cool teal-neutral daylight."
        ),
        "photo_composition": (
            "Composition: chhote business workplace, owner/customer "
            "clear, phone/counter prop, medium shot, eye-level "
            "35mm, clean daylight."
        ),
        "visual_negative_extra": (
            "no bedroom, no hostel room, no readable screen text"),
        "negative": [
            "generic brand intro",
            "services list bina dard",
            "fake client testimonial ya jhootha result",
            "members program ka jhootha daava",
            "cartoon/faceless low-grade visual",
            "do awaazein ya robot voice",
        ],
        "voice": "Soft polite Hinglish explainer — dheema, saaf, ek hi awaaz (hi-IN-MadhurNeural).",
        "caption": "Pehli line dard ya farak, dusri line single-word keyword CTA, phir niche hashtags.",
        "thumbnail": "Pehla frame mein dard ka bada saaf shabd + asli kaam ki jhalak; A/B variants.",
        "video_motion": (
            "Asal kaam ki motion: haath phone/screen par tap-scroll "
            "karta dikhe, system ka result screen par badalta dikhe, "
            "owner/customer ki asal reaction; static poster ya "
            "slideshow kabhi nahi, concept ho toh label saaf dikhe."
        ),
        "reference": "Dg1UBFjIu_f (saaf explainer + polite voice), Dfzyvg6Mkxf + DgFmaSWCdC9 (system/map demo level).",
    },
    "editing": {
        "name": "FrameWala",
        "identity": "Editing channel: har reel nayi editing technique/format; before/after sirf ek format (17 mein se ek).",
        "script_structure": (
            "0-2s raw/before shot ya technique hook; 2-8s ek clear editing step; "
            "8-15s after/result; aakhri line apni photo bhejo CTA. "
            "Har reel nayi technique; same format 50-60 reel se pehle repeat nahi."
        ),
        "hook_rule": "Pehle 2 second mein before/raw ya naya effect dikhe; sirf text hook nahi.",
        "visual": (
            "Ek saaf asli subject, strong depth, natural colour, "
            "clean background, before/after ke liye frame ready; "
            "video ka motion asal Pillow effect se banta hai, sirf photo-zoom nahi."
        ),
        "photo_identity": (
            "FrameWala look: hero subject, strong depth, clean "
            "colour-accurate background, generous headroom."
        ),
        "photo_composition": (
            "Composition: clear real subject, strong depth, clean "
            "background, medium/wide shot, eye-level 35mm, "
            "true-to-life colour."
        ),
        "visual_negative_extra": (
            "no split screen, no collage, no editor interface"),
        "negative": [
            "sirf before/after har baar",
            "same effect 50 reel se pehle repeat",
            "drawn/mockup fallback",
            "draft route photo",
            "unnecessary sticker/caption",
        ],
        "voice": "Ek saaf Hinglish awaaz (hi-IN-SwaraNeural), editing pace ke saath.",
        "caption": "Chhota exact caption, editing step ke shabd, repeat nahi.",
        "thumbnail": "Half-before/half-after ya effect ka ek clear frame; format ke hisaab se naya pattern.",
        "video_motion": (
            "Edit ki motion hi hero hai: raw shot se graded/result "
            "shot tak saaf transition (slider wipe, beat cut ya "
            "speed ramp), pehle 2 second mein farak dikhe; sirf "
            "photo-zoom kabhi nahi."
        ),
        "reference": "Reference profiles ke 26 played reels + 17-format rotation + 50-reel rendered effect cooldown.",
    },
}

# Kind-specific overrides (script + photo suffix)
KIND_RECIPES: Dict[str, Dict[str, Any]] = {
    "shayari": {
        "channel": "snap",
        "script_structure": (
            "Mushaira/kinetic stage tone: 4-6 chhoti line, sirf Devanagari, "
            "pehli line strongest hook, beech mein pause, aakhri line sawal/sher."
        ),
        "visual_suffix": (
            "Composition: person aside, empty wall/sky opposite, "
            "35mm, face sharp."
        ),
        "caption": "Devanagari subtitle strip, sabse mazboot line caption mein, ek jagah sthir.",
    },
    "bakchodi": {
        "channel": "snap",
        "script_structure": (
            "Situation pehle, phir ek ulta punchline, aakhir mein sawal/tag; "
            "asli hostel/college/ghar ka specific pal, generic gyaan nahi."
        ),
        "visual_suffix": (
            "Composition: Indian college student in real hostel/college/"
            "home setting, medium shot, face/hands in frame, eye-level "
            "35mm, bright daylight, candid funny moment."
        ),
    },
    "comedy": {"channel": "snap"},
    "snap": {"channel": "snap"},
    "song": {
        "channel": "snap",
        "script_structure": (
            "Owner ke exact lyrics kabhi nahi badalte; line-by-line visual, "
            "word-by-word lyric timing, chorus se teaser Short."
        ),
        "visual_suffix": (
            "Composition: window light, subject lower third, open space "
            "above for lyric overlay, 50mm, eye-level, face in frame."
        ),
    },
    "ramtech": {
        "channel": "ramtech",
        "script_structure": CHANNEL_RECIPES["ramtech"]["script_structure"],
        "visual_suffix": (
            "Composition: chhote business workplace, owner/customer clear, "
            "phone/counter prop, medium shot, eye-level 35mm, daylight."
        ),
    },
    "editing": {
        "channel": "editing",
        "script_structure": CHANNEL_RECIPES["editing"]["script_structure"],
        "visual_suffix": (
            "Composition: clear real subject, strong depth, clean "
            "background, medium/wide shot, eye-level 35mm, true colour."
        ),
    },
}
KIND_RECIPES["shayari"]["visual_suffix"] = (
    KIND_RECIPES["shayari"]["visual_suffix"])
KIND_RECIPES["bakchodi"]["script_structure"] = (
    KIND_RECIPES["bakchodi"]["script_structure"])

# Owner brief 26 Dec: Snap comedy face/edit style kinetic poster.
SNAP_KINETIC_POSTER = {
    "reference": "DcxSO0sBUcF",
    "duration_sec": 17.6,
    "rules": [
        "warm plain wall, speaker ek taraf",
        "dusri taraf bade word-by-word kinetic text ke liye khaali jagah",
        "beech mein full-screen laal/cream graphic card",
        "aakhir mein ek vishaal shabd",
        "sticker/decoration nahi, sound sirf voiceover",
        "edit reference ke barabar ya upar, kabhi kam nahi",
    ],
}

# Owner brief 26 Dec: song video 'Khat' + anime love-story level.
SONG_PAINTING_PLAN = {
    "reference": "DfaSdEHTgqp",
    "secondary_reference": "DgdQoFKO7HN",
    "rules": [
        "har lyric line ki apni painting-style image (living Indian miniature style)",
        "haath-likhe style ke lyrics image ke andar, exact word-by-word timing",
        "consistent characters har scene mein (character sheet lock)",
        "per-line painting + short clip movement; stock photo + chipka caption reject",
        "teaser Short sabse mazboot chorus hisse se",
    ],
    "status": "recipe_ready_default_photo_route_not_switched_until_live_proof",
}


# 30 Dec jad (photo pehchan): channel naam ke alias aur format-naam
# pehle chup-chaap "snap" ban jate the — RamTech/FrameWala ki photo
# Snap pehchan ke saath banti thi. Ab alias/format sahi channel par
# jayega aur anjaana explicit channel/kind fail-closed hoga; galat
# pehchan wali photo banne se rukna behtar hai.
_CHANNEL_ALIASES = {
    "snap": "snap", "snapbakchod": "snap", "snap_bakchod": "snap",
    "ramtech": "ramtech", "ramtechlabs": "ramtech",
    "ramtech_labs": "ramtech", "ram_tech": "ramtech",
    "editing": "editing", "framewala": "editing",
    "frame_wala": "editing", "framewala_editing": "editing",
}
# Brand-bible format -> channel (format hi kind bankar aata hai).
_FORMAT_CHANNELS = {
    "comedy": "snap", "situation": "snap", "song": "snap",
    "shayari": "snap", "student_life": "snap", "bakchodi": "snap",
    "ui_demo": "ramtech", "screen_record": "ramtech",
    "dashboard": "ramtech", "motion_graphics": "ramtech",
    "concept_demo": "ramtech", "occupation_problem": "ramtech",
    "portrait_grade": "editing", "bicycle_crop": "editing",
    "architecture_perspective": "editing",
    "night_market_low_light": "editing", "monsoon_bw": "editing",
    "sprinter_panning": "editing", "macro_marigold": "editing",
    "narmada_panorama": "editing", "thali_white_balance": "editing",
    "bhopal_hdr": "editing", "bee_falls_nd": "editing",
    "hanle_milky_way": "editing", "potter_flash": "editing",
    "cpl_glass_bangles": "editing", "aperture_old_delhi": "editing",
    "kite_silhouette": "editing", "ai_before_after": "editing",
}
# Har photo/video prompt ka visual negative hissa. Provider
# (Cloudflare FLUX / Agnes OpenAI-compatible) alag negative_prompt
# field nahi leta, isliye negative asal prompt ke andar "no ..."
# roop mein jayega — yahi ek raasta hai jo model tak sach mein
# pahunchta hai. Script wali BAN list (Hinglish) photo model ke
# liye bekaar thi aur kabhi jaati bhi nahi thi (negative_list ka
# koi caller hi nahi tha).
# Banned style shabd (cartoon/anime/painting) negative mein bhi
# model prompt mein nahi jate — system ka purana invariant hai
# (run79/reel_factory test), asal-photo guard hi unka ilaaj hai.
_VISUAL_NEGATIVE_COMMON = (
    "no blank frame, no extra or fused fingers, no cropped face")


def _norm_key(value: Optional[str]) -> str:
    return str(value or "").strip().lower().replace("-", "_").replace(
        " ", "_")


def channel_for_kind(kind: Optional[str], channel: Optional[str] = None) -> str:
    ch = _norm_key(channel)
    if ch:
        if ch in _CHANNEL_ALIASES:
            return _CHANNEL_ALIASES[ch]
        raise ValueError(f"unknown channel: {channel!r}")
    k = _norm_key(kind)
    if not k:
        return "snap"
    if k in _CHANNEL_ALIASES:
        return _CHANNEL_ALIASES[k]
    if k in KIND_RECIPES and KIND_RECIPES[k].get("channel") in CHANNELS:
        return str(KIND_RECIPES[k]["channel"])
    if k in _FORMAT_CHANNELS:
        return _FORMAT_CHANNELS[k]
    if k == "long_video":
        # Teeno channel par hai — channel bina pehchan pakki nahi.
        raise ValueError("long_video ke liye channel lazmi hai")
    raise ValueError(f"unknown kind/format: {kind!r}")


def visual_negative_clause(channel: Optional[str] = None,
                           kind: Optional[str] = None) -> str:
    """Photo/video model tak jaane wala asal visual negative."""
    ch = channel_for_kind(kind, channel)
    extra = str(CHANNEL_RECIPES[ch].get("visual_negative_extra") or "")
    clause = _VISUAL_NEGATIVE_COMMON
    if extra:
        clause += ", " + extra
    return clause


def visual_suffix(channel: Optional[str], kind: Optional[str] = None) -> str:
    """Safe photographic suffix: composition + channel pehchan +
    visual negative — teeno har photo prompt mein pakke."""
    ch = channel_for_kind(kind, channel)
    k = _norm_key(kind)
    if k in KIND_RECIPES and KIND_RECIPES[k].get("visual_suffix"):
        base = str(KIND_RECIPES[k]["visual_suffix"])
    else:
        base = str(CHANNEL_RECIPES[ch]["photo_composition"])
    identity = str(CHANNEL_RECIPES[ch]["photo_identity"])
    suffix = (base.rstrip(".") + ". " + identity
              + " Avoid: " + visual_negative_clause(ch) + ".")
    if banned_style_in(suffix) is not None:
        raise ValueError("recipe suffix has banned style")
    return suffix


def video_prompt_suffix(channel: Optional[str] = None,
                        kind: Optional[str] = None) -> str:
    """Direct-video prompt ka suffix: pehchan + asal motion +
    visual negative. Pehle video prompt sirf topic/title tha —
    na pehchan, na negative, na motion nirdesh."""
    ch = channel_for_kind(kind, channel)
    identity = str(CHANNEL_RECIPES[ch]["photo_identity"])
    return (
        identity + " Real moving people and camera motion, natural "
        "expressions, one continuous scene, vertical 9:16. Avoid: "
        + visual_negative_clause(ch)
        + ", no frozen photo, no slideshow, no morphing face.")


def apply_photo_recipe(scene: str, channel: Optional[str] = None,
                       kind: Optional[str] = None) -> str:
    """Scene + channel recipe suffix -> strict real-photo prompt."""
    if not isinstance(scene, str) or not scene.strip():
        raise ValueError("scene must be a non-empty string")
    suffix = visual_suffix(channel, kind)
    if banned_style_in(suffix) is not None:
        raise ValueError("recipe suffix has banned style")
    joined = scene.strip().rstrip(".") + ". " + suffix
    return ensure_real_photo_prompt(joined)


def recipe_photo_suffix(channel: Optional[str] = None,
                        kind: Optional[str] = None) -> str:
    """Suffix only (for code that already calls ensure_real_photo_prompt)."""
    suffix = visual_suffix(channel, kind)
    if banned_style_in(suffix) is not None:
        raise ValueError("recipe suffix has banned style")
    return suffix


def script_brief(channel: Optional[str], kind: Optional[str] = None) -> str:
    ch = channel_for_kind(kind, channel)
    base = CHANNEL_RECIPES[ch]
    parts = [str(base["script_structure"])]
    k = str(kind or "").strip().lower()
    if k in KIND_RECIPES and KIND_RECIPES[k].get("script_structure"):
        _override = str(KIND_RECIPES[k]["script_structure"])
        if _override and _override != parts[0]:
            parts.append(_override)
    parts.append("Hook: " + str(base["hook_rule"]))
    parts.append("Voice: " + str(base["voice"]))
    parts.append("Caption: " + str(base["caption"]))
    parts.append("BAN: " + ", ".join(str(x) for x in base["negative"]))
    return " | ".join(parts)


def negative_list(channel: Optional[str], kind: Optional[str] = None) -> List[str]:
    ch = channel_for_kind(kind, channel)
    # Script BAN + asal visual negative dono; pehle kind wala hissa
    # wahi list dobara jodta tha (mara hua code) aur visual
    # negative kahin tha hi nahi.
    out = list(CHANNEL_RECIPES[ch]["negative"])
    for item in visual_negative_clause(ch).split(", "):
        item = item.strip()
        if item and item not in out:
            out.append(item)
    return out


# Video prompt ki jad (30 Dec): pehle video_prompt kahin banta hi
# nahi tha — Agnes lane ko khaali topic/title milta tha, na motion
# ki bhasha, na channel pehchan. Ab har video prompt yahin se:
# scene + channel ki asal motion + real-life guard, teeno alag.
_VIDEO_GUARD = (
    "Vertical 9:16 real-life video, natural daylight, realistic "
    "human motion and expressions, smooth continuous camera, "
    "no text, no caption, no watermark, no slideshow, "
    "no static photo zoom.")


def video_prompt(channel: Optional[str] = None,
                 kind: Optional[str] = None,
                 scene: str = "") -> str:
    """Channel-pehchan wala asal-motion video prompt.

    Scene khaali ho toh ValueError (khaali topic par video nahi
    banegi). Banned style shabd scene mein ho toh sanitize hokar
    asal scene banta hai — model tak cartoon/painting maang
    kabhi nahi jati, gate dheela nahi hota."""
    if not isinstance(scene, str) or not scene.strip():
        raise ValueError("video scene khaali hai")
    ch = channel_for_kind(kind, channel)
    clean = sanitize_banned_style(scene.strip())[:600]
    motion = str(CHANNEL_RECIPES[ch]["video_motion"])
    prompt = f"{clean}. {motion} {_VIDEO_GUARD}"
    if banned_style_in(prompt) is not None:
        raise ValueError("video prompt mein banned style reh gaya")
    return prompt


# Script pehchan gate (30 Dec): LLM script pehle bina pehchan
# jaanch ke pass ho jati thi — RamTech par comedy, Snap par sales
# pitch, hook teesri line mein, sab chal jata tha. Rule sirf
# pakki galti rokein, asal sahi script na ruke:
# - 3-8 line, pehli line hook (chhoti, 2 second mein boli jaye)
# - dusre channel ka CTA/vishay ghusa ho toh rok
# - channel ka apna CTA aakhri line mein ho
# - generic opener ("aaj hum baat karenge") rok
# Shayari/song is gate se bahar hain (Devanagari/owner-lyrics
# gate alag sakht hai).
_GENERIC_OPENERS = (
    "aaj hum baat karenge", "namaskar doston", "hello doston",
    "welcome to my channel", "welcome back", "like share subscribe",
    "like, share", "aaj ke video mein", "aaj ki video mein",
)
# Dusre channel ki pehchan wale shabd-samooh (ghulna = rok)
_CONTAMINATION = {
    "snap": ("comment demo", "comment edit", "website banwa",
             "demo free", "apni photo bhejo", "photo bhejo, aisa edit",
             "quotation", "price list"),
    "ramtech": ("comment edit", "apni photo bhejo",
                "shayari suno", "bakchodi pakki", "tag karo us dost"),
    "editing": ("comment demo", "website banwa", "demo free",
                "shayari suno", "bakchodi pakki"),
}
# Aakhri line mein channel ka apna CTA (koi ek sanket kaafi)
_CTA_SANKET = {
    "snap": ("?", "tag", "tumhare", "tum ", "comment mein batao",
             "follow", "batao", "hua hai"),
    "ramtech": ("demo", "comment", "website", "whatsapp",
                "ramtech"),
    "editing": ("photo bhejo", "edit", "try karo", "comment",
                "bhejo"),
}


def script_identity_check(channel: Optional[str],
                          kind: Optional[str],
                          script: str):
    """(ok, reasons) — LLM script channel pehchan par khari hai?

    Reasons Hinglish mein hain taaki correction-retry prompt mein
    jyon-ke-tyon ja sakein."""
    ch = channel_for_kind(kind, channel)
    k = str(kind or "").strip().lower()
    if k in ("shayari", "song", "song_master"):
        return True, []
    if not isinstance(script, str) or not script.strip():
        return False, ["script khaali hai"]
    lines = [ln.strip(" -*#`0123456789.)") for ln in
             script.splitlines() if ln.strip(" -*#`")]
    lines = [ln for ln in lines if ln]
    reasons: List[str] = []
    if len(lines) < 3:
        reasons.append(f"script {len(lines)} line ki hai, 3-5 line chahiye")
        return False, reasons
    if len(lines) > 8:
        reasons.append(f"script {len(lines)} line ki hai, 8 se zyada nahi")
    first = lines[0].lower()
    if len(lines[0].split()) > 12:
        reasons.append(
            "pehli line hook hai — 12 shabd se chhoti rakho, "
            "pehle 2 second mein boli jaye")
    for opener in _GENERIC_OPENERS:
        if opener in first:
            reasons.append(
                f"generic opener band hai: '{opener}' — seedha "
                "scene/dard se shuru karo")
            break
    whole = " ".join(lines).lower()
    for bad in _CONTAMINATION[ch]:
        if bad in whole:
            reasons.append(
                f"dusre channel ki pehchan ghusi hai: '{bad}' — "
                f"ye {CHANNEL_RECIPES[ch]['name']} ki reel hai")
    last = lines[-1].lower()
    if not any(s in last for s in _CTA_SANKET[ch]):
        reasons.append(
            "aakhri line mein channel ka CTA nahi hai: "
            + str(CHANNEL_RECIPES[ch]["caption"]))
    return (not reasons), reasons


def song_painting_prompt(idx: int, line: str,
                         character_lock: Optional[str] = None) -> str:
    """Per-line painting prompt recipe (Khat level). Separate from the
    strict real-photo prompt gate; use only when painting route is enabled."""
    if not isinstance(idx, int) or isinstance(idx, bool) or idx < 0:
        raise ValueError("idx must be non-negative int")
    if not isinstance(line, str) or not line.strip():
        raise ValueError("line must be non-empty string")
    lock = character_lock or (
        "same young Indian man and woman in every frame: same face, same "
        "hair, same simple clothes, consistent proportions")
    return (
        "Living Indian miniature painting, handmade gouache and gold leaf "
        "texture, warm natural pigments, soft aged paper grain, one clear "
        f"story moment: {line.strip()}. {lock}. Composition places the "
        "scene in the upper two thirds with a calm darker band below for "
        "handwritten Devanagari lyric lettering; no modern objects, no "
        "photographic look, no watermark, vertical 9:16. Scene number "
        f"{idx + 1} of the same story."
    )


# 26 Dec references: what was actually opened by the agent.
# opened_text_only = public page text/description fetched, video/frames
# were not played. video_watched is False everywhere (no browser player).
REFERENCE_LEVELS: List[Dict[str, Any]] = [
    {
        "id": "DfaSdEHTgqp",
        "url": "https://www.instagram.com/reel/DfaSdEHTgqp/",
        "channel": "snap",
        "format": "song_long",
        "opened_text_only": True,
        "video_watched": False,
        "page_note": "Public page text mila: 'living Indian miniature painting', per-frame Gemini, clips Google Flow, Hindi lyrics, paper flowers/blue house/letter story.",
        "owner_brief": "Khat song reel: har lyric line ki apni painting-style image, haath-likhe style ke lyrics painting ke andar.",
        "lessons": [
            "per-line painting image",
            "lyrics image ke andar hand-lettered",
            "story motif recurring (paper flower/letter/blue house)",
            "word-by-word lyric timing",
        ],
        "applied_to": "SONG_PAINTING_PLAN + song_painting_prompt (recipe ready; default photo route live proof pending)",
    },
    {
        "id": "DgdQoFKO7HN",
        "url": "https://www.instagram.com/reel/DgdQoFKO7HN/",
        "channel": "snap",
        "format": "song_long",
        "opened_text_only": True,
        "video_watched": False,
        "page_note": "Public page text mila: hand-drawn lyric video, 2 characters, red poppy, 8 shot prompts, AI image -> 5-second clip, word-by-word Hindi lyrics, light leaks at cuts, stars in opening sky.",
        "owner_brief": "Anime-style love-story song: AI images se short clips, consistent characters, word-by-word lyrics.",
        "lessons": [
            "character sheet lock",
            "per-shot 5-second clip movement",
            "light leak/hold transitions on cuts",
            "teaser sabse mazboot shot se",
        ],
        "applied_to": "SONG_PAINTING_PLAN + recipe channels (clip/movement target, live route pending)",
    },
    {
        "id": "DcxSO0sBUcF",
        "url": "https://www.instagram.com/reel/DcxSO0sBUcF/",
        "channel": "snap",
        "format": "kinetic_comedy",
        "opened_text_only": True,
        "video_watched": False,
        "page_note": "Page khula par text/caption 'Good things take time. Don't rush the process. Patience...' mila; owner ke bataye layout se match nahi kiya — frames/video nahi dekhe.",
        "owner_brief": "17.6s: saadi garam deewar, speaker ek taraf, dusri taraf bade word-by-word kinetic text, beech mein full-screen laal/cream graphic card, aakhir mein vishaal ek shabd, sticker nahi, sound sirf voiceover.",
        "lessons": [
            "one-side speaker, one-side kinetic text",
            "red/cream full-screen card at midpoint",
            "giant final word",
            "voiceover only, no stickers",
        ],
        "applied_to": "SNAP_KINETIC_POSTER recipe (render layout switch live proof pending)",
    },
    {
        "id": "Dg1UBFjIu_f",
        "url": "https://www.instagram.com/reel/Dg1UBFjIu_f/",
        "channel": "ramtech",
        "format": "explainer",
        "opened_text_only": True,
        "video_watched": False,
        "page_note": "Page khula (Small Creator Community); text mein sirf 'Original audio', alt text illustration/clipboard/poster; video frames nahi dekhe.",
        "owner_brief": "Simple animated explainer, lovely/polite voice: saaf background, mostly static sticker character, popping prop cards, Roman-Hindi captions highlighted shabdon ke saath, soft polite Hinglish voice.",
        "lessons": [
            "clean background",
            "prop cards pop on beat",
            "highlighted Roman-Hindi captions",
            "soft polite Hinglish voice",
        ],
        "applied_to": "RamTech recipe: clean workplace photo composition + polite voice rule + single keyword caption",
    },
    {
        "id": "Dfzyvg6Mkxf",
        "url": "https://www.instagram.com/reel/Dfzyvg6Mkxf/",
        "channel": "ramtech",
        "format": "faceless_demo",
        "opened_text_only": True,
        "video_watched": False,
        "page_note": "Page khula (princegupta.ai): text mein Paper Billions cartoon money channel, faceless, 3-step Claude workflow; video frames nahi dekhe.",
        "owner_brief": "Faceless motion-graphics, word-by-word captions, template/design quality hi farak hai. RamTech system-demo format ke liye, Snap ke liye nahi.",
        "lessons": [
            "motion-graphics demo polish",
            "word-by-word captions",
            "system demo only, not Snap comedy",
        ],
        "applied_to": "RamTech recipe: system/demo proof rule + clean background/negative list",
    },
    {
        "id": "DgFmaSWCdC9",
        "url": "https://www.instagram.com/reel/DgFmaSWCdC9/",
        "channel": "ramtech",
        "format": "system_map_demo",
        "opened_text_only": True,
        "video_watched": False,
        "page_note": "Page khula (skilltreeos): text 'YouTube channel run by 41 AI agents, on one page', groups ideas/scripts/thumbnails/editing/shorts/publishing/sponsors; alt graphic poster/map; video frames nahi dekhe.",
        "owner_brief": "Animated map/infographic, AI agents system demo — RamTech demo format ke liye, Snap ke liye nahi.",
        "lessons": [
            "one-page system map clarity",
            "grouped labels on a single clean diagram",
            "no fake claims; concept demo label",
        ],
        "applied_to": "RamTech recipe: system/demo proof + clean composition (map visual renderer live proof pending)",
    },
]

OWNER_REFERENCES = [
    {
        "id": "pucchi",
        "channel": "snap",
        "source": "owner brief 26 Dec",
        "rules": [
            "asal character bolta-hilta dikhe, photo-zoom nahi",
            "natural comedy tone",
            "word-by-word glow captions ek jagah sthir",
            "meme sounds",
            "alag professional transitions",
            "chhota gol logo top-left (pink bow + neon ring), @SnapBakchod",
            "formula: asli scene, natural tone, last mein sawal; 1000+ views",
        ],
    },
    {
        "id": "kuch_nahi_hua",
        "channel": "snap",
        "source": "owner brief 26 Dec",
        "rules": ["ek hi natural ladke ki awaaz throughout, do awaazein nahi"],
    },
    {
        "id": "owner_song_lyrics",
        "channel": "snap",
        "source": "owner brief 26 Dec",
        "exact_lyrics": [
            "Abhi shok ke liye likhta hu",
            "Kabhi jarurat ban jayegi",
            "Aaj lafzon mein bayaan karta hoon,",
            "Kal yehi mohabbat ban jayegi",
        ],
        "rules": ["lyrics owner ke exact shabd, kabhi badle nahi"],
    },
]


def reference_summary() -> Dict[str, Any]:
    return {
        "videos_watched": 0,
        "opened_text_only": sum(
            1 for r in REFERENCE_LEVELS if r.get("opened_text_only")),
        "total_links": len(REFERENCE_LEVELS),
        "note": "Public page text mila; video/frames player mein nahi dekhe. Visual-only details owner brief se hain.",
        "links": list(REFERENCE_LEVELS),
        "owner_references": list(OWNER_REFERENCES),
    }
