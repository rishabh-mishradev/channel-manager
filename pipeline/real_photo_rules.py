"""Real-life photo niyam — Rishabh pakka (14 Dec 2026).

Painting jaisi bilkul nahi. Asal ladka/ladki, aadmi/aurat, janwar,
ped-paudhe, car/bus — subject kuch bhi ho, har generated image ekdum
real-life camera photo jaisi hogi. Painting/anime/cartoon/illustration/
CGI/digital-art maangne wala prompt generation se pehle REJECT hoga.

Ye ek hi sach hai: gen_images, reel_factory, channel_formats sab yahi
padhte hain, taaki ek jagah badlaav aur dusri jagah purana niyam na rahe.
"""
import re

REAL_LIFE_STYLE = (
    # 14 Dec jad: Flux negative prompt samajhta NAHI — "not painting,
    # not anime, not cartoon" likhne se wohi shabd model ko painting/
    # anime ki taraf kheench lete the. Isliye style sirf POSITIVE hai:
    # normal candid phone photo, din ki roshni, aam log, aam jagah.
    "real-life photograph of the exact subject, an ordinary candid "
    "snapshot shot on a smartphone in natural daylight, unposed, "
    "ordinary real people with natural skin texture and imperfect "
    "everyday faces, sharp focus, normal true-to-life colours, "
    "real surface texture (skin and hair, fur or feathers, leaves "
    "and bark, metal, glass and road, whichever the subject has), "
    "every person fully clothed in modest everyday dress with "
    "shoulders and torso covered, only the people described "
    "in the scene appear, vertical photo, "
    "no text, no watermark, no logo"
)
# purana naam, taaki purane import na tootein
PHOTO_STYLE = REAL_LIFE_STYLE

# Positive roop mein maange gaye ye style kabhi generate nahi honge.
BANNED_STYLES = (
    "painting", "painterly", "watercolor", "watercolour", "oil painting",
    "brushwork", "brush strokes", "illustration", "illustrated",
    "anime", "cartoon", "cgi", "3d render", "digital art",
    "fantasy art", "storybook", "comic book", "sketch", "drawing",
    "drawn scene", "drawn-fallback", "stock photo", "stock_photo",
)

# "not a painting" / "painting BAN" jaisi manahi wali baat positive
# maang nahi hai — jaanch se pehle use hata do.
_NEGATED = re.compile(
    r"\b(?:not|no|never|without)\s+(?:a\s+|an\s+)?"
    r"(?:painting|painterly|watercolou?r|oil painting|brushwork|"
    r"brush strokes|illustration|illustrated|anime|cartoon|cgi|"
    r"3d render|digital art|fantasy art|storybook|comic book|"
    r"sketch|drawing|stock photo)\b"
    r"|\b(?:painting|anime|cartoon|illustration|cgi|digital art|"
    r"stock photo|stock_photo)\s*(?:style\s*)?(?:ban|banned|band)\b",
    re.IGNORECASE)


def banned_style_in(text):
    """Text mein positive banned style mile toh uska naam, warna None."""
    cleaned = _NEGATED.sub(" ", str(text or ""))
    low = cleaned.lower()
    for style in BANNED_STYLES:
        if re.search(r"\b" + re.escape(style) + r"\b", low):
            return style
    return None


def validate_real_photo_prompt(prompt):
    """Banned style maanga gaya ho toh generation se pehle reject."""
    bad = banned_style_in(prompt)
    if bad:
        raise ValueError(
            f"'{bad}' style BAN hai — har image ekdum real-life photo "
            "hogi (asal insaan/janwar/ped-paudhe/car/bus, kuch bhi ho)")
    return prompt


def ensure_real_photo_prompt(scene):
    """Scene ko pakka real-life photo prompt banao.

    Banned style wala scene reject; style pehle se laga ho toh dobara
    nahi chipkega."""
    scene = str(scene or "").strip().rstrip(",")
    if not scene:
        raise ValueError("scene khaali hai — real photo kiski banegi?")
    validate_real_photo_prompt(scene)
    if "real-life photograph" in scene.lower():
        return scene
    return f"{scene}, {REAL_LIFE_STYLE}"
