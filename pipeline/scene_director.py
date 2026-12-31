"""Script-grounded scene director (1 Jan 2027, permanent quality fix).

Pehle har line ki photo fixed 4-scene rotation se banti thi aur script
line sirf "Scene meaning: ..." ke roop mein jodi jaati thi — video mein
kuch aur hi dikh jata tha. Ab line ke shabdon se hi scenario, jagah,
vyakti, mood aur prop nikalta hai, taaki photo wahi dikhaye jo script
kehti hai. Kuch bhi match na ho to None (purana rotation fallback).

Pure text mapping — koi network/quota nahi.
"""
import re

# Jagah/scenario: (keywords, scene phrase). Pehla match jeetta hai.
_SETTINGS = (
    (("baarish", "barsaat", "बारिश", "बरसात", "rain", "rimjhim", "boond",
      "बूंद", "badal", "बादल", "monsoon"),
     "on a quiet street in light rain, wet road, an open umbrella "
     "beside, grey sky"),
    (("raat", "रात", "night", "chand", "चाँद", "चांद", "sitara", "सितारा",
      "nind", "नींद", "moonlit"),
     "in a small room at night, warm lamp light, moonlit window, quiet "
     "shadows"),
    (("station", "स्टेशन", "platform", "प्लेटफॉर्म", "train", "ट्रेन",
      "rail", "रेल"),
     "at a small Indian railway platform in daytime, a train standing "
     "on the track behind"),
    (("chai", "चाय", "tea", "coffee", "कॉफी", "cutting", "kettle"),
     "at a roadside tea stall in daytime, a glass cup of cutting chai on "
     "the bench beside, kettle steaming"),
    (("hostel", "हॉस्टल", "college", "कॉलेज", "exam", "परीक्षा", "semester",
      "attendance", "student", "छात्र"),
     "in a simple hostel room in daytime, open books and notes on the "
     "desk, steel mug of chai beside"),
    (("office", "ऑफिस", "boss", "salary", "नौकरी", "meeting", "target",
      "deadline", "laptop", "इंटरव्यू", "interview"),
     "at a small office desk in daytime, laptop and files on the desk, "
     "plain partition behind"),
    (("dukaan", "दुकान", "shop", "customer", "ग्राहक", "grahak", "udhaar",
      "उधार", "kirana", "किराना", "bill", "बिल"),
     "at a small Indian shop counter in daytime, shelves of goods behind, "
     "a phone lying on the counter"),
    (("mandir", "मंदिर", "puja", "पूजा", "diya", "दीया", "bhagwan", "भगवान",
      "temple", "aarti", "आरती"),
     "near a small home prayer corner in daytime, a lit diya and marigold "
     "flowers on a wooden shelf"),
    (("pahad", "पहाड़", "pahadi", "mountain", "hill", "manali", "hillside"),
     "on a winding hillside road in bright daylight, green valley and "
     "hills behind"),
    (("nadi", "नदी", "samundar", "समुंदर", "beach", "sea", "kinara",
      "किनारा", "river"),
     "on concrete river steps in a small town in bright daylight, plain "
     "railing and trees behind"),
    (("sadak", "सड़क", "road", "bike", "बाइक", "scooter", "स्कूटर",
      "gaadi", "गाड़ी", "highway"),
     "on a small-town road in daytime, a parked scooter beside, shops and "
     "trees behind"),
    (("phone", "मोबाइल", "mobile", "call", "कॉल", "message", "चैट", "chat",
      "whatsapp", "notification"),
     "at a small wooden table in daytime, a phone lying face up on the "
     "table, window light behind"),
    (("khat", "खत", "चिट्ठी", "chitthi", "letter", "envelope", "लिख"),
     "at a small wooden table near a window in daytime, a paper letter "
     "and envelope on the table, pen beside"),
    (("kitaab", "किताब", "book", "notebook", "कॉपी", "कलम", "pen", "पढ़"),
     "at a study table in daytime, an open notebook and books on the "
     "table, window light behind"),
    (("bazar", "बाजार", "market", "bheed", "भीड़", "city", "शहर", "sheher",
      "metro", "local"),
     "in a busy small-town market street in daytime, shopfronts and mild "
     "crowd behind"),
    (("cafe", "कैफे", "coffee house", "date", "mohabbat", "मोहब्बत", "ishq",
      "इश्क़", "pyaar", "प्यार", "love"),
     "at a small cafe table by the window in daytime, two cups of coffee "
     "on the table"),
    (("birthday", "बर्थडे", "cake", "festival", "त्योहार", "diwali",
      "दिवाली", "holi", "होली", "eid", "ईद"),
     "in a decorated room in daytime, a small cake and streamers on the "
     "wall in the background"),
    (("cricket", "क्रिकेट", "match", "बल्ला", "bat", "ball", "खेल", "khel"),
     "on a small-town ground in daytime, a cricket bat and ball lying "
     "beside, open field behind"),
    (("ghar", "घर", "maa", "माँ", "मां", "mother", "amma", "अम्मा", "home",
      "kamra", "कमरा", "room", "family", "परिवार"),
     "in a simple Indian home living room in daytime, an old sofa and "
     "family photos on the wall, open window with daylight"),
    (("khet", "खेत", "gaon", "गाँव", "village", "field", "fasal", "फसल"),
     "in a small Indian village in bright daylight, open fields and a "
     "mud house behind"),
)

# Mood/expression
_MOODS = (
    (("udaas", "उदास", "sad", "dard", "दर्द", "aansu", "आँसू", "ansu",
      "tanha", "तनहा", "akela", "अकेला", "toota", "टूटा", "alone",
      "tut", "रोना", "rota"),
     "sad moist eyes"),
    (("khushi", "खुशी", "hasi", "हँसी", "hans", "laugh", "muskura",
      "मुस्कुरा", "smile", "khush", "खुश"),
     "gentle smile"),
    (("gussa", "गुस्सा", "angry", "nafrat", "नफरत", "ladai", "लड़ाई"),
     "tense face"),
    (("umeed", "उम्मीद", "hope", "sapna", "सपना", "jeet", "जीत", "himmat",
      "हिम्मत"),
     "hopeful expression"),
    (("pyaar", "प्यार", "mohabbat", "मोहब्बत", "ishq", "इश्क़", "love",
      "yaad", "याद", "dil", "दिल"),
     "soft thoughtful expression"),
)

# Person (script mein kaun hai)
_PERSONS = (
    (("maa", "माँ", "मां", "mother", "amma", "अम्मा", "mummy"),
     "an Indian mother in her forties in a simple cotton saree"),
    (("papa", "पापा", "father", "पिता", "abbu", "अब्बू", "dad"),
     "an ordinary Indian father in his fifties wearing a plain shirt"),
    (("bachcha", "बच्चा", "bacha", "child", "beta", "बेटा", "beti", "बेटी",
      "kid"),
     "an ordinary Indian child in a plain t-shirt"),
    (("ladki", "लड़की", "larki", "girl", "woman", "she", "महिला", "biwi",
      "बीवी", "wife", "dulhan", "दुल्हन"),
     "an ordinary young Indian woman in a green salwar kameez with "
     "dupatta"),
    (("dost", "दोस्त", "friends", "yaar", "यार", "dono", "दोनों"),
     "two ordinary young Indian friends in plain shirts"),
)

_DEFAULT_PERSON = {
    "song": "a young Indian man in a blue shirt and jeans, short black "
            "hair, stubble",
    "shayari": "a young Indian man in a blue shirt and jeans, short black "
               "hair, stubble",
    "bakchodi": "an Indian college student in a navy hoodie, short black "
                "hair",
    "snap": "an Indian college student in a navy hoodie, short black "
            "hair",
    "ramtech": "an Indian shop owner in a plain shirt, short black hair",
}

_ACTIONS = (
    (("baitha", "बैठा", "baithi", "sitting", "baithe"),
     "sitting"),
    (("khada", "खड़ा", "khadi", "standing", "khade"),
     "standing"),
    (("chalta", "चलता", "walking", "chalte", "ja raha", "ja rahi"),
     "walking slowly"),
)

_WORD_RE = re.compile(r"[a-z]+|[\u0900-\u097f]+")


def _words(text):
    return set(_WORD_RE.findall(str(text or "").lower()))


def _match(line, table):
    """Pehla table entry jiska koi keyword line ke shabdon mein ho."""
    words = _words(line)
    raw = str(line or "").lower()
    for keys, value in table:
        for k in keys:
            # ASCII short keys word-boundary par; Devanagari/multi-char
            # substr par (word tokenizer Devanagari ko alag nahi todta).
            if k.isascii():
                if k in words:
                    return value
            elif k in raw:
                return value
    return None


def direct(kind, line, context=None):
    """Script line se real-photo scene phrase banao, ya None.

    context (optional dict): {"topic":..., "title":...} — line mein
    kuch na mile toh topic/title se scenario/mood liya jata hai.
    """
    if not isinstance(line, str) or not line.strip():
        return None
    if kind not in _DEFAULT_PERSON:
        return None
    text = line.strip()
    ctx_text = ""
    if isinstance(context, dict):
        ctx_text = " ".join(
            str(context.get(k) or "") for k in ("topic", "title"))
    setting = _match(text, _SETTINGS)
    mood = _match(text, _MOODS)
    person = _match(text, _PERSONS)
    action = _match(text, _ACTIONS)
    from_context = False
    if setting is None and ctx_text:
        setting = _match(ctx_text, _SETTINGS)
        from_context = setting is not None
    if setting is None and person is None:
        return None
    if setting is None and mood is None and not from_context:
        return None
    if mood is None and ctx_text:
        mood = _match(ctx_text, _MOODS)
    if mood is None:
        mood = "calm thoughtful expression"
    if person is None:
        person = _DEFAULT_PERSON[kind]
    setting = setting or (
        "in a simple Indian home living room in daytime, an old sofa and "
        "an open window with daylight")
    parts = [person]
    if action:
        parts.append(action)
    parts.append(setting)
    parts.append(mood)
    suffix = ", hands out of frame"
    scene = ", ".join(parts) + suffix
    if len(scene) > 210:
        # "hands out of frame" kabhi na kate; upar ka hissa poore shabd
        # par kaato (aadha shabd prompt mein nahi jayega).
        prefix = ", ".join(parts)
        prefix = prefix[:max(20, 210 - len(suffix))]
        if " " in prefix:
            prefix = prefix.rsplit(" ", 1)[0]
        scene = prefix.rstrip(", ") + suffix
    return scene
