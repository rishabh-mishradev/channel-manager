"""YouTube/Instagram metadata limit jaanch — silent truncation kabhi nahi.

posting.yt_upload title chup-chaap [:100] kaat deta tha, description/tags
ki limit jaanch hi nahi thi. Ye module fail-closed hai: limit paar ya
galat shape = problems, ok=False, crash kabhi nahi.
"""
import re
import unicodedata

_HASHTAG_RE = re.compile(r"(?<!\w)#([^\s#]+)")

# --- Dangerous character sets ---
_BIDI_CONTROL = frozenset(
    "\u202a\u202b\u202c\u202d\u202e"  # LRE RLE PDF LRO RLO
    "\u2066\u2067\u2068\u2069"          # LRI RLI FSI PDI
    "\u200e\u200f"                      # LRM RLM
    "\u061c"                            # ALM
)
_ZERO_WIDTH = frozenset("\u200b\ufeff")  # ZWSP, ZWNBSP/BOM

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

_EMOJI_RE = re.compile(
    r"[\U0001F300-\U0001F5FF"   # Misc symbols & pictographs
    r"\U0001F600-\U0001F64F"    # Emoticons
    r"\U0001F680-\U0001F6FF"    # Transport & map
    r"\U0001F900-\U0001F9FF"    # Supplemental symbols & pictographs
    r"\U0001FA70-\U0001FAFF"    # Symbols & pictographs extended-A
    r"\U00002600-\U000026FF"    # Misc symbols
    r"\U00002700-\U000027BF"    # Dingbats
    r"\U0001F1E6-\U0001F1FF"   # Regional indicators
    r"\U0001F3FB-\U0001F3FF"   # Skin tone modifiers
    r"\ufe0f\u20e3]"             # VS16, keycap
)

_TRAILING_EMOJI_RE = re.compile(
    r"[\U0001F300-\U0001F5FF"
    r"\U0001F600-\U0001F64F"
    r"\U0001F680-\U0001F6FF"
    r"\U0001F900-\U0001F9FF"
    r"\U0001FA70-\U0001FAFF"
    r"\U00002600-\U000026FF"
    r"\U00002700-\U000027BF"
    r"\U0001F1E6-\U0001F1FF"
    r"\U0001F3FB-\U0001F3FF"
    r"\ufe0f\u20e3\u200d]+$"    # + ZWJ for emoji sequences
)

_MAX_HASHTAG_LEN = 30  # Instagram documented limit; NOT VERIFIED vs actual API


def _dangerous_chars(s, allow_newline=False):
    """Return list of problem strings for dangerous chars in s.

    Blocks: control (Cc), bidi control, zero-width (ZWSP/BOM), lone
    surrogates, ZWNJ not adjacent to Devanagari, and ZWJ not adjacent
    to Devanagari or emoji.
    """
    problems = []
    for i, ch in enumerate(s):
        cp = ord(ch)
        if 0xD800 <= cp <= 0xDFFF:
            problems.append(f"lone surrogate U+{cp:04X}@pos{i}")
            continue
        cat = unicodedata.category(ch)
        if cat == "Cc":
            if allow_newline and ch == "\n":
                continue
            problems.append(f"control U+{cp:04X}@pos{i}")
            continue
        if ch in _BIDI_CONTROL:
            problems.append(f"bidi control U+{cp:04X}@pos{i}")
            continue
        if ch in _ZERO_WIDTH:
            problems.append(f"zero-width U+{cp:04X}@pos{i}")
            continue
        if ch in "\u200c\u200d":
            left = s[i - 1] if i > 0 else ""
            right = s[i + 1] if i + 1 < len(s) else ""
            if ch == "\u200c":  # ZWNJ: only near Devanagari
                if not (_DEVANAGARI_RE.match(left) or _DEVANAGARI_RE.match(right)):
                    problems.append(f"ZWNJ without Devanagari U+200C@pos{i}")
            else:  # ZWJ: near Devanagari or emoji
                if not (_DEVANAGARI_RE.match(left) or _DEVANAGARI_RE.match(right) or
                        _EMOJI_RE.match(left) or _EMOJI_RE.match(right)):
                    problems.append(f"ZWJ without Devanagari/emoji U+200D@pos{i}")
    return problems


def _canonical_hashtag(tag):
    """Lowercase + strip trailing punctuation/emoji for duplicate detection.

    Trailing emoji are stripped only when a non-emoji prefix exists, so
    all-emoji hashtags (e.g. "#🎵" vs "#🎶") are not conflated.
    """
    s = tag.lower()
    while True:
        prev = s
        s = s.rstrip(".,!?:;")
        m = _TRAILING_EMOJI_RE.search(s)
        if m and m.start() > 0:
            s = s[:m.start()]
        if s == prev:
            break
    return s


def validate_youtube_metadata(title, description, tags):
    problems = []
    clean = {"title": None, "description": None, "tags": []}
    if not isinstance(title, str):
        problems.append("title string hona chahiye")
    else:
        t = title.strip()
        clean["title"] = t
        if not t:
            problems.append("title khaali hai")
        if len(t) > 100:
            problems.append(f"title 100 akshar se zyada hai ({len(t)}) — kaata nahi jayega")
        if "<" in t or ">" in t:
            problems.append("title mein < > nahi chalega")
        dangerous = _dangerous_chars(t)
        if dangerous:
            problems.append("title mein dangerous char: " + "; ".join(dangerous))
    if description is None:
        clean["description"] = ""
    elif not isinstance(description, str):
        problems.append("description string ya None hona chahiye")
    else:
        clean["description"] = description
        if len(description) > 5000:
            problems.append(f"description 5000 akshar se zyada hai ({len(description)})")
        if "<" in description or ">" in description:
            problems.append("description mein < > nahi chalega")
        dangerous = _dangerous_chars(description, allow_newline=True)
        if dangerous:
            problems.append("description mein dangerous char: " + "; ".join(dangerous))
    if tags is None:
        tags = []
    if not isinstance(tags, (list, tuple)):
        problems.append("tags list/tuple/None hona chahiye")
    else:
        seen, total = set(), 0
        if len(tags) > 100:
            problems.append(f"tags 100 se zyada hain ({len(tags)})")
        for i, tag in enumerate(tags):
            if not isinstance(tag, str):
                problems.append(f"tag {i} string hona chahiye")
                continue
            s = tag.strip()
            if not s:
                problems.append(f"tag {i} khaali hai")
                continue
            bad = False
            if "<" in s or ">" in s:
                problems.append(f"tag {i} mein < > nahi chalega"); bad = True
            dangerous = _dangerous_chars(s)
            if dangerous:
                problems.append(f"tag {i} mein dangerous char: " + "; ".join(dangerous)); bad = True
            if s.lower() in seen:
                problems.append(f"duplicate tag {s!r}"); bad = True
            seen.add(s.lower())
            total += len(s) + (2 if (" " in s or "," in s) else 0)
            if not bad:
                clean["tags"].append(s)
        if tags:
            total += len(tags) - 1
        if total > 500:
            problems.append(f"tags kul 500 akshar budget se zyada hain ({total})")
    if problems:
        clean = {"title": None, "description": None, "tags": []}
    return {"ok": not problems, "problems": problems, "clean": clean}


def _extract(caption):
    out = []
    for m in _HASHTAG_RE.finditer(caption):
        tag = m.group(1).rstrip(".,!?:;")
        if tag:
            out.append(tag.lower())
    return out


def validate_instagram_metadata(caption, hashtags=None):
    problems = []
    clean = {"caption": None, "hashtags": []}
    if not isinstance(caption, str):
        problems.append("caption string hona chahiye")
    else:
        clean["caption"] = caption
        if not caption.strip():
            problems.append("caption khaali hai")
        if len(caption) > 2200:
            problems.append(f"caption 2200 akshar se zyada hai ({len(caption)})")
        dangerous = _dangerous_chars(caption, allow_newline=True)
        if dangerous:
            problems.append("caption mein dangerous char: " + "; ".join(dangerous))
    provided = []
    if hashtags is not None:
        if not isinstance(hashtags, (list, tuple)):
            problems.append("hashtags list/tuple/None hona chahiye")
        else:
            for i, h in enumerate(hashtags):
                if not isinstance(h, str):
                    problems.append(f"hashtag {i} string hona chahiye"); continue
                s = h.strip()
                if s.startswith("#"):
                    s = s[1:]
                if not s or any(c.isspace() for c in s) or "#" in s or _dangerous_chars(s):
                    problems.append(f"hashtag {i} galat shape ka hai"); continue
                provided.append(s.lower())
    extracted = _extract(caption) if isinstance(caption, str) else []
    all_tags = extracted + provided
    if len(all_tags) > 30:
        problems.append(f"hashtag kul 30 se zyada hain ({len(all_tags)})")
    seen = set()
    for h in all_tags:
        if len(h) > _MAX_HASHTAG_LEN:
            problems.append(f"hashtag #{h} {len(h)} akshar ka hai (max {_MAX_HASHTAG_LEN})")
        canon = _canonical_hashtag(h)
        if canon in seen:
            problems.append(f"duplicate hashtag #{h}")
        else:
            seen.add(canon)
            clean["hashtags"].append(h)
    if problems:
        clean = {"caption": None, "hashtags": []}
    return {"ok": not problems, "problems": problems, "clean": clean}
