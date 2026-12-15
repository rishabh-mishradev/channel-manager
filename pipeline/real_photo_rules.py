import re
import unicodedata

REAL_LIFE_STYLE = 'real-life photograph of the exact subject, an ordinary candid snapshot shot on a smartphone in natural daylight, unposed, ordinary real people with natural skin texture and imperfect everyday faces, sharp focus, normal true-to-life colours, real surface texture (skin and hair, fur or feathers, leaves and bark, metal, glass and road, whichever the subject has), every person fully clothed in modest everyday dress with shoulders and torso covered, only the people described in the scene appear, vertical photo, no text, no watermark, no logo'
PHOTO_STYLE = REAL_LIFE_STYLE

BANNED_STYLES = (
    "painting",
    "painterly",
    "watercolor",
    "watercolour",
    "oil painting",
    "brushwork",
    "brush strokes",
    "illustration",
    "illustrated",
    "anime",
    "cartoon",
    "cgi",
    "3d render",
    "digital art",
    "fantasy art",
    "storybook",
    "comic book",
    "sketch",
    "drawing",
    "drawn scene",
    "drawn-fallback",
    "stock photo",
    "stock_photo",
)


_BANNED = [
    ("painting", "painting"),
    ("paintings", "painting"),
    ("painterly", "painterly"),
    ("watercolor", "watercolor"),
    ("watercolour", "watercolor"),
    ("water color", "watercolor"),
    ("oil painting", "oil painting"),
    ("brushwork", "brushwork"),
    ("brush strokes", "brush strokes"),
    ("illustration", "illustration"),
    ("illustrated", "illustration"),
    ("illustrative", "illustration"),
    ("illustrations", "illustration"),
    ("anime", "anime"),
    ("cartoon", "cartoon"),
    ("cartoons", "cartoon"),
    ("cartoonish", "cartoon"),
    ("animated", "cartoon"),
    ("animation", "cartoon"),
    ("cgi", "cgi"),
    ("3d render", "3d render"),
    ("digital art", "digital art"),
    ("fantasy art", "fantasy art"),
    ("storybook", "storybook"),
    ("comic book", "comic book"),
    ("sketch", "sketch"),
    ("sketchy", "sketch"),
    ("sketches", "sketch"),
    ("drawing", "drawing"),
    ("drawings", "drawing"),
    ("drawn", "drawing"),
    ("drawn scene", "drawn scene"),
    ("drawn fallback", "drawn fallback"),
    ("stock photo", "stock photo"),
]


def _make_pattern(phrase: str) -> str:
    tokens = phrase.split()
    if not tokens:
        return None
    token_patterns = []
    for token in tokens:
        token_patterns.append(r"\s*".join(re.escape(ch) for ch in token))
    return r"\b" + r"\s+".join(token_patterns) + r"\b"


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", text)
    text = text.lower()
    text = re.sub(r"[\-_]", " ", text)
    text = re.sub(r"[\u2010-\u2015]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def banned_style_in(text):
    if text is None:
        return None
    if not isinstance(text, str):
        raise TypeError("text must be a string or None")

    norm = _normalize(text)

    # Build negation patterns and remove them
    neg_patterns = []
    for phrase, _ in _BANNED:
        pat = _make_pattern(phrase)
        if pat is None:
            continue
        neg_patterns.append(r"\b(?:not|no|never|without)\s+(?:(?:a|an)\s+)?" + pat)
        neg_patterns.append(pat + r"\s+(?:ban|banned|band|nahi|mat)\b")

    if neg_patterns:
        neg_regex = re.compile("|".join(neg_patterns))
        norm = neg_regex.sub(" ", norm)
        norm = re.sub(r"\s+", " ", norm).strip()

    # Search for banned phrases, longest match first
    for phrase, canonical in sorted(_BANNED, key=lambda x: len(x[0]), reverse=True):
        pat = _make_pattern(phrase)
        if pat and re.search(pat, norm):
            return canonical

    return None


def validate_real_photo_prompt(prompt):
    if not isinstance(prompt, str):
        raise TypeError("prompt must be a string")
    if not prompt.strip():
        raise ValueError("empty prompt")
    banned = banned_style_in(prompt)
    if banned is not None:
        raise ValueError(f"banned style: {banned}")
    return prompt


def ensure_real_photo_prompt(scene):
    if not isinstance(scene, str):
        raise TypeError('scene must be a string')
    scene = scene.strip().rstrip(',').strip()
    if not scene:
        raise ValueError('scene is empty')
    for ch in scene:
        if unicodedata.category(ch) == 'Cc':
            raise ValueError('scene contains control characters')
    if len(scene) > 2000:
        raise ValueError('scene too long')
    _banned = banned_style_in(scene)
    if _banned:
        raise ValueError('banned style: ' + _banned)
    if REAL_LIFE_STYLE.lower() in scene.lower():
        return scene
    return scene + ', ' + REAL_LIFE_STYLE
