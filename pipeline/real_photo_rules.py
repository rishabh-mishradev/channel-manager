"""Real-photo rules: photo matlab asal real-life photo, painting bilkul nahi.

Mercury hardening draft 15 Dec 2026, applied same day as full replacement.
Apply fixes over draft: dead _SYNONYM_BANNED dict hataya (single source
_BANNED), duplicate entry dedupe, purani "painting nahi/mat" negation
wapas, Hindi negation (पेंटिंग नहीं) strip, plain "3d" pakad (leet 3->e
se draft mein choot raha tha — ab confusable-only + leet dono roop
search hote hain), patterns ek baar compile.
Negation/safe-mask plain roop par hai: homoglyph/leet mein likhi manahi
("not pаinting") fail-closed ban degi — jaanboojh kar, photo gate hai.
"""
import io
import re
import unicodedata

# Compact guard (30 Dec): wahi matlab, dohre shabd hate —
# prompt 900 seema ke andar, pehchan/negative parat ke saath.
REAL_LIFE_STYLE = 'real-life photograph of the exact subject, unedited candid snapshot on a phone, natural daylight, grain, real skin pores, no plastic skin, sharp focus, true colours, natural five-finger hands, fully clothed in modest dress, vertical photo, absolutely no writing, text, letters, captions, banners, watermark or logo'
PHOTO_STYLE = REAL_LIFE_STYLE

# Ek hi source (31 Dec): prompt banane aur gate dono yahi phrases
# maangte hain — pehle shayari lock mein "adult" nahi tha aur gate
# har shayari line ko "subject lock prompt missing" bol kar block
# kar deta tha (run96). Ab drift namumkin.
SUBJECT_LOCK_PHRASES = ("real-life photograph of the exact subject",
                        "same adult indian")


def subject_lock_missing(prompt):
    """Prompt mein missing subject-lock phrases ki list."""
    low = str(prompt or "").lower()
    return [p for p in SUBJECT_LOCK_PHRASES if p not in low]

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
    # Indian traditional painting styles (added)
    "madhubani",
    "gond",
    "kalamkari",
    "warli",
    "pichwai",
    "phad",
    "miniature painting",
    "batik art",
)

# ---------------------------------------------------------------------------
# Confusables map: Cyrillic / Greek lookalikes -> Latin
# ---------------------------------------------------------------------------
_CONFUSABLES = {
    '\u0430': 'a',  # Cyrillic а
    '\u0435': 'e',  # Cyrillic е
    '\u043e': 'o',  # Cyrillic о
    '\u0440': 'p',  # Cyrillic р
    '\u0441': 'c',  # Cyrillic с
    '\u0445': 'x',  # Cyrillic х
    '\u0443': 'y',  # Cyrillic у
    '\u0432': 'b',  # Cyrillic в
    '\u043d': 'h',  # Cyrillic н
    '\u043a': 'k',  # Cyrillic к
    '\u043c': 'm',  # Cyrillic м
    '\u0442': 't',  # Cyrillic т
    '\u044f': 'r',  # Cyrillic я
    '\u0448': 'w',  # Cyrillic ш
    '\u0438': 'u',  # Cyrillic и
    '\u0437': '3',  # Cyrillic з
    '\u0433': 'r',  # Cyrillic г
    '\u0447': '4',  # Cyrillic ч
    '\u0431': '6',  # Cyrillic б
    '\u0446': 'u',  # Cyrillic ц
    '\u0449': 'w',  # Cyrillic щ
    '\u0436': 'x',  # Cyrillic ж
    '\u044d': 'e',  # Cyrillic э
    '\u044e': 'u',  # Cyrillic ю
    '\u0439': 'u',  # Cyrillic й
    '\u044a': 'b',  # Cyrillic ъ
    '\u044c': 'b',  # Cyrillic ь
    '\u0451': 'e',  # Cyrillic ё
    '\u03b1': 'a',  # Greek alpha
    '\u03b5': 'e',  # Greek epsilon
    '\u03bf': 'o',  # Greek omicron
    '\u03c1': 'p',  # Greek rho
    '\u03c3': 'c',  # Greek sigma
    '\u03c4': 't',  # Greek tau
    '\u03c5': 'y',  # Greek upsilon
    '\u03c7': 'x',  # Greek chi
    '\u03b7': 'h',  # Greek eta
    '\u03ba': 'k',  # Greek kappa
    '\u03bc': 'm',  # Greek mu
    '\u03bd': 'v',  # Greek nu
    '\u03c9': 'w',  # Greek omega
    '\u03b2': 'b',  # Greek beta
    '\u03b3': 'r',  # Greek gamma
    '\u03b4': 'd',  # Greek delta
    '\u03b6': 'z',  # Greek zeta
    '\u03b8': 'h',  # Greek theta
    '\u03b9': 'i',  # Greek iota
    '\u03bb': 'l',  # Greek lambda
    '\u03be': 'x',  # Greek xi
    '\u03c0': 'p',  # Greek pi
    '\u03c2': 'c',  # Greek final sigma
    '\u03c6': 'f',  # Greek phi
    '\u03c8': 'p',  # Greek psi
}

# Leet digits -> letters
_LEET = {
    '0': 'o',
    '1': 'i',
    '3': 'e',
    '4': 'a',
    '5': 's',
    '6': 'g',
    '7': 't',
    '8': 'b',
    '9': 'g',
}

# Devanagari / Hindi banned words
_HINDI_BANNED = {
    'पेंटिंग': 'painting',
    'चित्रकला': 'painting',
    'चित्र': 'painting',
    'कला': 'art',
    'एनिमेशन': 'anime',
    'कार्टून': 'cartoon',
    'स्केच': 'sketch',
    'रेखाचित्र': 'sketch',
    'जलरंग': 'watercolor',
    'तेल चित्रकला': 'oil painting',
    'डिजिटल कला': 'digital art',
    'काल्पनिक कला': 'fantasy art',
    'कॉमिक': 'comic book',
    'मंगा': 'manga',
    'स्टॉक फोटो': 'stock photo',
    'स्टॉक': 'stock photo',
}

# Banned phrases with canonical output (longest first)
_BANNED = [
    ("photorealistic render", "3d render"),
    ("photorealistic rendering", "3d render"),
    ("miniature diorama", "miniature diorama"),
    ("acrylic on canvas", "oil painting"),
    ("oil on canvas", "oil painting"),
    ("pencil shading", "sketch"),
    ("pencil sketch", "sketch"),
    ("ink wash", "ink wash"),
    ("ukiyo-e", "ukiyo-e"),
    ("ukiyo e", "ukiyo-e"),
    ("vector art", "vector art"),
    ("concept art", "concept art"),
    ("line art", "line art"),
    ("pixel art", "pixel art"),
    ("voxel art", "voxel art"),
    ("clay animation", "claymation"),
    ("stop motion", "claymation"),
    ("claymation", "claymation"),
    ("storyboard frame", "storyboard"),
    ("storyboard", "storyboard"),
    ("low poly", "low poly"),
    ("lowpoly", "low poly"),
    ("3d-rendered", "3d render"),
    ("3d rendered", "3d render"),
    ("3d rendering", "3d render"),
    ("3d render", "3d render"),
    ("computer generated", "cgi"),
    ("computer-generated", "cgi"),
    ("graphic novel", "comic book"),
    ("comic book", "comic book"),
    ("comic", "comic book"),
    ("fantasy art", "fantasy art"),
    ("digital art", "digital art"),
    ("stock image", "stock photo"),
    ("stock images", "stock photo"),
    ("stock_photo", "stock photo"),
    ("stock photo", "stock photo"),
    ("drawn scene", "drawn scene"),
    ("drawn fallback", "drawn fallback"),
    ("drawn-fallback", "drawn fallback"),
    ("brush strokes", "brush strokes"),
    ("brushwork", "brushwork"),
    ("water colour", "watercolor"),
    ("watercolor", "watercolor"),
    ("watercolour", "watercolor"),
    ("oil painting", "oil painting"),
    ("painterly", "painterly"),
    ("paintings", "painting"),
    ("painting", "painting"),
    ("illustrative", "illustration"),
    ("illustrations", "illustration"),
    ("illustrated", "illustration"),
    ("illustration", "illustration"),
    ("cartoonish", "cartoon"),
    ("cartoons", "cartoon"),
    ("cartoon", "cartoon"),
    ("animated", "cartoon"),
    ("animation", "cartoon"),
    ("anime", "anime"),
    ("sketchbook", "sketch"),
    ("sketches", "sketch"),
    ("sketchy", "sketch"),
    ("sketch", "sketch"),
    ("drawings", "drawing"),
    ("drawing", "drawing"),
    ("drawn", "drawing"),
    ("pixar", "pixar"),
    ("ghibli", "ghibli"),
    ("manga", "manga"),
    ("chibi", "chibi"),
    ("render", "3d render"),
    ("rendered", "3d render"),
    ("rendering", "3d render"),
    ("cgi", "cgi"),
    ("3d", "3d render"),
    ("diorama", "miniature diorama"),
    ("photorealistic", "3d render"),
    # Indian traditional painting styles (added, longest first)
    ("miniature painting", "miniature painting"),
    ("batik art", "batik art"),
    ("madhubani", "madhubani"),
    ("gond", "gond"),
    ("kalamkari", "kalamkari"),
    ("warli", "warli"),
    ("pichwai", "pichwai"),
    ("phad", "phad"),
    # NEW: concatenated style terms (fixes regression)
    ("watercolorpainting", "watercolor"),
    ("cartoonstyle", "cartoon"),
    ("animestyle", "anime"),
    ("paintingstyle", "painting"),
]

# ---------------------------------------------------------------------------
# Safe contexts that must NOT trigger a ban (masked before search)
# ---------------------------------------------------------------------------
_SAFE_PATTERNS = [
    # drawing / animated / sketchy false positives
    (r"\bdrawing\s+room\b", "drawingroom"),
    # B6: aam matlab wale shabd — asal cartoon-maang ab bhi reject.
    (r"\bdrawing\s+(banayi|banaya|banaai|banai)\b", "drawingbanayi"),
    (r"\b(usne|ladke ne|ladki ne|bacche ne)\s+drawing\b", "usnedrawing"),
    (r"\banimated\s+(ladka|ladki|boy|girl|man|woman|person|bachcha|baccha)\b", "animatedperson"),
    (r"\bcomic\s+timing\b", "comictiming"),
    (r"\bcomic\s+(scene|moment|dialogue|line)\b", "comicscene"),
    (r"\banimated\s+conversation\b", "animatedconversation"),
    (r"\bsketchy\s+road\b", "sketchyroad"),
    # Indian style prints / fabrics / patterns (innocent usage)
    (r"\bmadhubani\s+print\b", "madhubaniprint"),
    (r"\bmadhubani\s+saree\b", "madhubanisaree"),
    (r"\bmadhubani\s+fabric\b", "madhubanifabric"),
    (r"\bmadhubani\s+pattern\b", "madhubanipattern"),
    (r"\bmadhubani\s+design\b", "madhubanidesign"),
    (r"\bgond\s+print\b", "gondprint"),
    (r"\bgond\s+saree\b", "gondsaree"),
    (r"\bgond\s+fabric\b", "gondfabric"),
    (r"\bgond\s+pattern\b", "gondpattern"),
    (r"\bgond\s+design\b", "gonddesign"),
    (r"\bkalamkari\s+print\b", "kalamkariprint"),
    (r"\bkalamkari\s+saree\b", "kalamkarisaree"),
    (r"\bkalamkari\s+fabric\b", "kalamkarifabric"),
    (r"\bkalamkari\s+pattern\b", "kalamkaripattern"),
    (r"\bkalamkari\s+design\b", "kalamkaridesign"),
    (r"\bwarli\s+print\b", "warliprint"),
    (r"\bwarli\s+saree\b", "warlisaree"),
    (r"\bwarli\s+fabric\b", "warlifabric"),
    (r"\bwarli\s+pattern\b", "warlipattern"),
    (r"\bwarli\s+design\b", "warlidesign"),
    (r"\bpichwai\s+print\b", "pichwaiprint"),
    (r"\bpichwai\s+saree\b", "pichwaisaree"),
    (r"\bpichwai\s+fabric\b", "pichwaifabric"),
    (r"\bpichwai\s+pattern\b", "pichwaipattern"),
    (r"\bpichwai\s+design\b", "pichwaidesign"),
    (r"\bphad\s+print\b", "phadprint"),
    (r"\bphad\s+saree\b", "phadsaree"),
    (r"\bphad\s+fabric\b", "phadfabric"),
    (r"\bphad\s+pattern\b", "phadpattern"),
    (r"\bphad\s+design\b", "phaddesign"),
    (r"\bbatik\s+print\b", "batikprint"),
    (r"\bbatik\s+saree\b", "batiksaree"),
    (r"\bbatik\s+fabric\b", "batikfabric"),
    (r"\bbatik\s+pattern\b", "batikpattern"),
    (r"\bbatik\s+design\b", "batikdesign"),
    # Innocent art forms (henna, rangoli, tattoo, etc.)
    (r"\bhenna\s+art\b", "hennaart"),
    (r"\brangoli\s+art\b", "rangoliart"),
    (r"\btattoo\s+art\b", "tattooart"),
    (r"\bmehndi\s+art\b", "mehndiart"),
    # Miniature used for toys/models (not painting)
    (r"\bminiature\s+toy\b", "miniaturetoy"),
    (r"\bminiature\s+car\b", "miniaturecar"),
    (r"\bminiature\s+model\b", "miniaturemodel"),
    (r"\bminiature\s+figure\b", "miniaturefigure"),
    (r"\bminiature\s+replica\b", "miniaturereplica"),
]


def _make_pattern(phrase: str) -> str:
    """Build a regex for a phrase allowing flexible separators and concatenation.

    The phrase is split into tokens; within each token, characters may be
    separated by zero or more separators (space, hyphen, underscore, middle dot,
    etc.). Between tokens, one or more separators are allowed. Word boundaries
    are enforced at the outer edges.
    """
    tokens = phrase.split()
    if not tokens:
        return None
    token_patterns = []
    for token in tokens:
        token_patterns.append(r"\s*".join(re.escape(ch) for ch in token))
    sep = r"[\s\-_\u00b7\u2010-\u2015\u2027]*"
    return r"\b" + sep.join(token_patterns) + r"\b"


def _normalize(text: str) -> str:
    """Normalize text: NFKC, remove zero-width chars, lowercase, replace
    separators with spaces, collapse whitespace.
    """
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", text)
    text = text.lower()
    text = re.sub(r"[\-_]", " ", text)
    text = re.sub(r"[\u2010-\u2015]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _normalize_for_confusables(text: str, leet: bool = True) -> str:
    """Replace confusable Cyrillic/Greek characters with Latin equivalents,
    optionally then apply leet digit mapping. Done *after* basic normalization.
    leet=False roop isliye chahiye ki "3d" jaisi asal digit wali banned
    phrase leet (3->e) mein ghul kar choot na jaye.
    """
    out = []
    for ch in text:
        if ch in _CONFUSABLES:
            out.append(_CONFUSABLES[ch])
        elif leet and ch in _LEET:
            out.append(_LEET[ch])
        else:
            out.append(ch)
    return "".join(out)


def _normalize_hindi(text: str) -> str:
    """Check for Devanagari banned words. Returns canonical banned style or None.

    Hindi manahi pehle hat ti hai: "पेंटिंग नहीं" / "नहीं पेंटिंग" /
    "पेंटिंग बंद" maang nahi hai.
    """
    for hindi_word in sorted(_HINDI_BANNED, key=len, reverse=True):
        for neg in ("नहीं", "मत", "बंद", "बैन"):
            text = text.replace(f"{hindi_word} {neg}", " ")
            text = text.replace(f"{neg} {hindi_word}", " ")
    for hindi_word, canonical in sorted(_HINDI_BANNED.items(), key=lambda x: len(x[0]), reverse=True):
        if hindi_word in text:
            return canonical
    return None


# Patterns ek hi baar compile (har call par 90 regex banana bekaar tha).
_BANNED_COMPILED = [
    (re.compile(_make_pattern(phrase)), canonical)
    for phrase, canonical in sorted(_BANNED, key=lambda x: len(x[0]),
                                    reverse=True)
]
_NEG_REGEX = re.compile("|".join(
    [r"\b(?:not|no|never|without)\s+(?:(?:a|an)\s+)?" + _make_pattern(phrase)
     for phrase, _ in _BANNED]
    # "painting ban/banned/band" + purani Hindi manahi "painting nahi/mat"
    + [_make_pattern(phrase) + r"\s+(?:ban|banned|band|nahi|mat)\b"
       for phrase, _ in _BANNED]))
_SAFE_COMPILED = [(re.compile(pat), repl) for pat, repl in _SAFE_PATTERNS]
_NEG_REGEX_I = re.compile(_NEG_REGEX.pattern, re.I)


def _strip_negations(text: str) -> str:
    """Remove negated banned phrases so that 'not painting' or 'no cartoon'
    does not trigger a ban. Only removes the specific negated phrase.
    """
    result = _NEG_REGEX.sub(" ", text)
    return re.sub(r"\s+", " ", result).strip()


def _mask_safe(text: str) -> str:
    """Mask safe contexts so that banned style terms are not triggered by
    innocent usage (e.g., 'drawing room', 'madhubani print').
    """
    for pattern, replacement in _SAFE_COMPILED:
        text = pattern.sub(replacement, text)
    return text


def banned_style_in(text):
    """Return canonical banned style if found, else None.

    - None -> None
    - non-str -> TypeError
    - negation handling: "not painting", "no cartoon", "painting ban" etc.
      are removed before searching.
    - homoglyph (Cyrillic/Greek) and leet digits are normalized.
    - Devanagari/Hindi banned words are checked.
    - concatenated/separator-stripped forms are detected.
    - safe contexts (e.g., "drawing room", "madhubani print") are masked
      before the banned search.
    """
    if text is None:
        return None
    if not isinstance(text, str):
        raise TypeError("text must be a string or None")

    # 1. Basic normalization (NFKC, lowercase, separators -> spaces)
    norm = _normalize(text)

    # 2. Hindi/Devanagari check on original normalized text
    hindi_banned = _normalize_hindi(norm)
    if hindi_banned:
        return hindi_banned

    # 3. Strip negations (before safe masking so that "not painting" is removed)
    norm = _strip_negations(norm)

    # 4. Mask safe contexts
    norm = _mask_safe(norm)

    # 5. Confusable normalization, leet ke saath aur bina (plain "3d"
    #    leet mein "ed" ban jata hai, isliye dono roop search hote hain)
    forms = (_normalize_for_confusables(norm, leet=False),
             _normalize_for_confusables(norm, leet=True))

    # 6. Search for banned phrases, longest match first
    for pat, canonical in _BANNED_COMPILED:
        if any(pat.search(form) for form in forms):
            return canonical

    return None


def sanitize_banned_style(text, fallback="a real-life photograph of an Indian street scene in natural daylight"):
    """Prompt banne par banned style shabd saaf karo (run #78 jad).

    Topic/label (FrameWala "2D Animation", "Photo se cartoon tak")
    photo prompt mein ghus kar gate crash karata tha, teenon attempt
    wahi galti dohrate the. Ye sirf prompt-nirman ki safai hai:
    validate/ensure gate sakht barkarar hai, banned style maang
    asal photo scene mein badal jati hai, model tak kabhi nahi jati.
    Safe context (drawing room) bacha rehta hai.
    """
    if not isinstance(text, str):
        return fallback
    out = text
    for hindi_word in sorted(_HINDI_BANNED, key=len, reverse=True):
        out = out.replace(hindi_word, "asal photo")
    # Safe context pehle bacha lo, safai ke baad wapas.
    _saved = []

    def _keep_neg(m, _saved=_saved):
        _saved.append(m.group(0))
        return f"\x00{len(_saved)-1}\x00"

    # 30 Dec jad: "no cartoon, no painting" wala visual negative
    # sanitize mein "no real-life photo" ban jata tha — matlab
    # ulta, model ko galat nirdesh. Negated banned phrase manahi
    # hai, maang nahi; use bacha kar rakho, asal maang ab bhi
    # saaf hogi aur gate sakht barkarar hai.
    out = _NEG_REGEX_I.sub(_keep_neg, out)
    for pattern, _repl in _SAFE_PATTERNS:
        def _keep(m, _saved=_saved):
            _saved.append(m.group(0))
            return f"\x00{len(_saved)-1}\x00"
        out = re.sub(pattern, _keep, out, flags=re.I)
    for phrase, _canonical in sorted(_BANNED, key=lambda x: len(x[0]),
                                     reverse=True):
        pat = _make_pattern(phrase)
        if pat:
            out = re.sub(pat, "real-life photo", out, flags=re.I)
    for i, kept in enumerate(_saved):
        out = out.replace(f"\x00{i}\x00", kept)
    out = re.sub(r"\s+", " ", out).strip(" ,.-")
    out = re.sub(r"(real-life photo[ ,]*){2,}", "real-life photo ",
                 out, flags=re.I).strip(" ,.-")
    if not out or banned_style_in(out) is not None:
        return fallback
    return out


def validate_real_photo_prompt(prompt):
    """Validate a prompt is a real-photo prompt. Raises ValueError if banned style."""
    if not isinstance(prompt, str):
        raise TypeError("prompt must be a string")
    if not prompt.strip():
        raise ValueError("empty prompt")
    banned = banned_style_in(prompt)
    if banned is not None:
        raise ValueError(f"banned style: {banned}")
    return prompt


def ensure_real_photo_prompt(scene):
    """Ensure a scene prompt is a real-photo prompt.

    - Idempotent: if REAL_LIFE_STYLE already present, returns unchanged.
    - Appends REAL_LIFE_STYLE once.
    - Rejects banned styles, control characters, and prompts > 2000 chars.
    """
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


# ---------------------------------------------------------------------------
# Image-side gate (15 Dec 2026, Mercury IMAGE-RELEVANCE +
# PHOTO-VS-CARTOON-GATE drafts, verified apply).
#
# Prompt-text jaanch (upar) sirf intent dekhti hai; model phir bhi
# flat cartoon/painting-jaisi image de sakta hai. Ye Tier-1 heuristic
# asal output bytes dekhta hai: bahut kam quantized rang + lagbhag har
# padosi pixel ek jaisa (flat colour) = cartoon/solid jaisa, reject.
# Ye semantic/CLIP jaanch NAHI hai: textured painting ya galat subject
# wali photo isse pass ho sakti hai (NOT VERIFIED, calibrated
# confidence bhi nahi hai isliye confidence=None). Threshold asal
# photo-proof images (uniq 116-127, flat 0.475-0.572) aur synthetic
# flat-cartoon (uniq 4-20, flat >=0.98) / solid (uniq 1, flat 1.0)
# par calibrate hue; B&W textured aur blurry textured pass rehte hain
# kyunki flat-fraction kam hota hai. Fail-closed: corrupt/oversize/
# PIL-missing sab reject, draft ka fail-open (True) nahi liya gaya.
# ---------------------------------------------------------------------------
_IMAGE_GATE_MAX_BYTES = 25 * 1024 * 1024
_IMAGE_GATE_MAX_UNIQ = 32
_IMAGE_GATE_MIN_FLAT = 0.90


def validate_real_photo_image(data, prompt=None):
    """Generated image bytes ko flat cartoon/solid ke liye jaancho.

    Returns dict {is_real_photo, confidence(None), reason, method,
    metrics}. data bytes/bytearray na ho to TypeError; corrupt ya
    oversize image par is_real_photo=False (raise nahi), taaki caller
    agle route par ja sake. prompt diya ho aur usme banned style ho
    to bhi False.
    """
    if isinstance(data, bool) or not isinstance(data, (bytes, bytearray)):
        raise TypeError("image data must be bytes")
    if prompt is not None:
        if not isinstance(prompt, str):
            raise TypeError("prompt must be a string or None")
        banned = banned_style_in(prompt)
        if banned is not None:
            return {"is_real_photo": False, "confidence": None,
                    "reason": f"banned style in prompt: {banned}",
                    "method": "heuristic-flat-colour-v1", "metrics": {}}
    if not data or len(data) > _IMAGE_GATE_MAX_BYTES:
        return {"is_real_photo": False, "confidence": None,
                "reason": f"bad image size {len(data)}",
                "method": "heuristic-flat-colour-v1", "metrics": {}}
    try:
        from PIL import Image
        with Image.open(io.BytesIO(bytes(data))) as im:
            im.load()
            width, height = im.size
            thumb = im.convert("RGB")
        thumb.thumbnail((160, 160), Image.NEAREST)
        tw, th = thumb.size
        pixels = list(thumb.getdata())
    except Exception:
        return {"is_real_photo": False, "confidence": None,
                "reason": "image decode fail",
                "method": "heuristic-flat-colour-v1", "metrics": {}}
    if tw < 2 or th < 2 or not pixels:
        return {"is_real_photo": False, "confidence": None,
                "reason": "image too small to assess",
                "method": "heuristic-flat-colour-v1",
                "metrics": {"width": width, "height": height}}
    quantized = [(r >> 5, g >> 5, b >> 5) for r, g, b in pixels]
    gray = [(r * 299 + g * 587 + b * 114) // 1000 for r, g, b in pixels]
    flat = total = 0
    grad_sq = 0.0
    for y in range(th):
        base = y * tw
        for x in range(tw):
            i = base + x
            if x + 1 < tw:
                total += 1
                flat += quantized[i] == quantized[i + 1]
                d = gray[i] - gray[i + 1]
                grad_sq += d * d
            if y + 1 < th:
                total += 1
                flat += quantized[i] == quantized[i + tw]
                d = gray[i] - gray[i + tw]
                grad_sq += d * d
    uniq = len(set(quantized))
    flat_fraction = flat / total if total else 1.0
    metrics = {
        "width": width, "height": height,
        "unique_quantized_colours": uniq,
        "flat_neighbour_fraction": round(flat_fraction, 4),
        "gradient_variance": round(grad_sq / total, 2) if total else 0.0,
    }
    if uniq <= _IMAGE_GATE_MAX_UNIQ and flat_fraction >= _IMAGE_GATE_MIN_FLAT:
        return {"is_real_photo": False, "confidence": None,
                "reason": ("flat-colour cartoon/solid-like image "
                           f"(uniq={uniq}, flat={flat_fraction:.3f})"),
                "method": "heuristic-flat-colour-v1", "metrics": metrics}
    return {"is_real_photo": True, "confidence": None,
            "reason": "not flat-colour cartoon/solid-like",
            "method": "heuristic-flat-colour-v1", "metrics": metrics}
