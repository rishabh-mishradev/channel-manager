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
    from real_photo_rules import banned_style_in, ensure_real_photo_prompt
except ImportError:  # pragma: no cover - package import
    from .real_photo_rules import banned_style_in, ensure_real_photo_prompt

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
            "Composition: person one side, empty wall or sky opposite "
            "for overlay, eye-level 35mm, face sharp."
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
            "Composition: ordinary Indian college student or young person in a "
            "real everyday Indian hostel, college or home setting, medium shot, "
            "face and hands fully inside frame, eye-level 35mm lens, bright "
            "natural daylight, candid funny moment, clean uncluttered background."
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
            "Composition: cinematic natural window light, subject in lower "
            "third with open space above for lyric overlay, 50mm lens, "
            "eye-level, gentle candid mood, face fully in frame."
        ),
    },
    "ramtech": {
        "channel": "ramtech",
        "script_structure": CHANNEL_RECIPES["ramtech"]["script_structure"],
        "visual_suffix": (
            "Composition: real Indian small-business workplace with owner or "
            "customer clear in frame, phone or counter prop visible, medium "
            "shot, face and hands fully inside frame, eye-level 35mm lens, "
            "natural daylight, documentary candid mood, clean uncluttered "
            "background."
        ),
    },
    "editing": {
        "channel": "editing",
        "script_structure": CHANNEL_RECIPES["editing"]["script_structure"],
        "visual_suffix": (
            "Composition: one clear real subject with strong depth and clean "
            "background, medium or wide shot, eye-level 35mm lens, natural "
            "daylight, true-to-life colour, photo-ready for a before/after edit."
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


def channel_for_kind(kind: Optional[str], channel: Optional[str] = None) -> str:
    if channel in CHANNELS:
        return str(channel)
    k = str(kind or "").strip().lower()
    if k in KIND_RECIPES and KIND_RECIPES[k].get("channel") in CHANNELS:
        return str(KIND_RECIPES[k]["channel"])
    if k in CHANNELS:
        return k
    return "snap"


def visual_suffix(channel: Optional[str], kind: Optional[str] = None) -> str:
    """Safe photographic suffix for real-photo prompts."""
    ch = channel_for_kind(kind, channel)
    k = str(kind or "").strip().lower()
    if k in KIND_RECIPES and KIND_RECIPES[k].get("visual_suffix"):
        return str(KIND_RECIPES[k]["visual_suffix"])
    base = CHANNEL_RECIPES[ch]["visual"]
    return f"Composition: {base} Medium shot, eye-level 35mm lens, natural daylight, face sharp and fully inside frame."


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
    out = list(CHANNEL_RECIPES[ch]["negative"])
    if kind:
        extra = CHANNEL_RECIPES[ch]["negative"]
        for item in extra:
            if item not in out:
                out.append(item)
    return out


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
