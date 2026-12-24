# Mercury Draft — metadata_limits semantic hardening (15 Dec 2026)

> Draft hai, asal pipeline apply NAHI kiya. Apply lane 10-draft/repeat niyam par chalegi.
> Mercury low, max 65536, ek call, 56,641 token, R1 hi sahi — corrected round nahi laga.
> Overlay jaanch (offline /tmp, asal code untouched): naya test 59/59 PASS (test import `pipeline.metadata_limits` tha, overlay mein `metadata_limits` kiya — apply lane asal test path ke hisaab se rakhe). Muse probe dobara: bidi/ZWSP/surrogate/IG-control/bidi-hashtag/emoji-duplicate/long-hashtag sab FAIL, Devanagari + emoji title + ZWJ-Devanagari + normal YT/IG PASS, 31 hashtag par clean khaali.
> NOT VERIFIED: asal YouTube/Instagram API limit vyavhaar.

---

# metadata_limits.py — Semantic Hardening Draft

## Gap Saar (Muse probe se sabit)

| # | Gap | Asar |
|---|-----|------|
| 1 | YouTube title mein bidi U+202E aur zero-width U+200B `ok=True` | Downstream render/display hijack, silent obfuscation |
| 2 | Instagram caption mein NUL/BEL control `ok=True`; caption par control jaanch hi nahi | Control injection, API reject/crash |
| 3 | Lone surrogate U+D800 title/caption `ok=True` | Downstream `json`/`encode` crash — module ka daava "crash kabhi nahi" toot-ta hai |
| 4 | Hashtag mein bidi `#tag\u202Eevil` `ok=True`, clean hashtag mein bidi | Bidi spoofing in hashtags |
| 5 | Hashtag emoji duplicate evasion: `#music🎵 #music` alag gin liye; trailing punctuation sirf `.,!?:;` kata | Duplicate hashtags post ho sakte hain |
| 6 | Provided hashtag 200 akshar lamba `ok=True`, koi lambai seema nahi | API reject, truncation risk |
| 7 | `clean` mein galat cheez bhi rehti hai (31 hashtag par `clean.hashtags` 31 ke 31) | Caller `ok` dekhta hai, par `clean` galat data le ja sakta hai |

---

## Module Code (replacement)

```python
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
```

---

## Test File (unittest, offline)

```python
import unittest

from pipeline.metadata_limits import (
    validate_youtube_metadata,
    validate_instagram_metadata,
)


class TestYouTubeMetadata(unittest.TestCase):
    """Regression + gap tests for validate_youtube_metadata."""

    # --- Regression: valid cases ---

    def test_valid_title_description_tags(self):
        res = validate_youtube_metadata("Hello World", "A description", ["tag1", "tag2"])
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean"]["title"], "Hello World")
        self.assertEqual(res["clean"]["description"], "A description")
        self.assertEqual(res["clean"]["tags"], ["tag1", "tag2"])

    def test_description_none(self):
        res = validate_youtube_metadata("Title", None, [])
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean"]["description"], "")

    def test_tags_none(self):
        res = validate_youtube_metadata("Title", "desc", None)
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean"]["tags"], [])

    def test_description_newline_allowed(self):
        res = validate_youtube_metadata("Title", "line1\nline2", [])
        self.assertTrue(res["ok"])

    # --- Regression: limits ---

    def test_title_too_long(self):
        res = validate_youtube_metadata("x" * 101, "desc", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("100" in p for p in res["problems"]))

    def test_title_empty(self):
        res = validate_youtube_metadata("   ", "desc", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("khaali" in p for p in res["problems"]))

    def test_title_angle_brackets(self):
        res = validate_youtube_metadata("a < b", "desc", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("< >" in p for p in res["problems"]))

    def test_description_too_long(self):
        res = validate_youtube_metadata("Title", "x" * 5001, [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("5000" in p for p in res["problems"]))

    def test_description_control_except_newline(self):
        res = validate_youtube_metadata("Title", "line1\x00line2", [])
        self.assertFalse(res["ok"])

    def test_tags_too_many(self):
        tags = [f"tag{i}" for i in range(101)]
        res = validate_youtube_metadata("Title", "desc", tags)
        self.assertFalse(res["ok"])
        self.assertTrue(any("100" in p for p in res["problems"]))

    def test_tags_budget_exceeded(self):
        # 10 tags × 50 chars = 500 + 9 separators = 509 > 500
        tags = ["a" * 50 for _ in range(10)]
        res = validate_youtube_metadata("Title", "desc", tags)
        self.assertFalse(res["ok"])
        self.assertTrue(any("500" in p for p in res["problems"]))

    def test_duplicate_tag(self):
        res = validate_youtube_metadata("Title", "desc", ["tag", "tag"])
        self.assertFalse(res["ok"])
        self.assertTrue(any("duplicate" in p for p in res["problems"]))

    def test_tag_with_angle_brackets(self):
        res = validate_youtube_metadata("Title", "desc", ["a<b"])
        self.assertFalse(res["ok"])

    def test_tag_not_string(self):
        res = validate_youtube_metadata("Title", "desc", [123])
        self.assertFalse(res["ok"])
        self.assertTrue(any("string" in p for p in res["problems"]))

    def test_tag_empty(self):
        res = validate_youtube_metadata("Title", "desc", [""])
        self.assertFalse(res["ok"])
        self.assertTrue(any("khaali" in p for p in res["problems"]))

    def test_title_not_string(self):
        res = validate_youtube_metadata(123, "desc", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("string" in p for p in res["problems"]))

    def test_description_not_string(self):
        res = validate_youtube_metadata("Title", 123, [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("string" in p for p in res["problems"]))

    def test_tags_not_list(self):
        res = validate_youtube_metadata("Title", "desc", "notalist")
        self.assertFalse(res["ok"])
        self.assertTrue(any("tags" in p for p in res["problems"]))

    # --- Gap 1: bidi / zero-width in title ---

    def test_title_bidi_blocked(self):
        res = validate_youtube_metadata("evil\u202Etitle", "desc", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("bidi" in p for p in res["problems"]))

    def test_title_zero_width_blocked(self):
        res = validate_youtube_metadata("evil\u200Btitle", "desc", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("zero-width" in p for p in res["problems"]))

    # --- Gap 3: lone surrogate in title ---

    def test_title_lone_surrogate_blocked(self):
        res = validate_youtube_metadata("bad\ud800title", "desc", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("surrogate" in p for p in res["problems"]))

    # --- Devanagari / emoji positive cases ---

    def test_title_devanagari_zwnj_allowed(self):
        res = validate_youtube_metadata("हिन्दी\u200cशब्द", "desc", [])
        self.assertTrue(res["ok"])

    def test_title_devanagari_zwj_allowed(self):
        res = validate_youtube_metadata("हिन्दी\u200dशब्द", "desc", [])
        self.assertTrue(res["ok"])

    def test_title_emoji_allowed(self):
        res = validate_youtube_metadata("Hello 🎵 World", "desc", [])
        self.assertTrue(res["ok"])

    def test_title_emoji_zwj_allowed(self):
        res = validate_youtube_metadata("Family 👨\u200d👩\u200d👧", "desc", [])
        self.assertTrue(res["ok"])

    def test_title_zwnj_without_devanagari_blocked(self):
        res = validate_youtube_metadata("abc\u200cdef", "desc", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("ZWNJ" in p for p in res["problems"]))

    def test_title_zwj_without_devanagari_emoji_blocked(self):
        res = validate_youtube_metadata("abc\u200ddef", "desc", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("ZWJ" in p for p in res["problems"]))

    # --- Clean empty when ok=False ---

    def test_clean_empty_when_ok_false(self):
        res = validate_youtube_metadata("valid", "desc", ["tag1", "tag2", "tag1"])
        self.assertFalse(res["ok"])
        self.assertIsNone(res["clean"]["title"])
        self.assertIsNone(res["clean"]["description"])
        self.assertEqual(res["clean"]["tags"], [])


class TestInstagramMetadata(unittest.TestCase):
    """Regression + gap tests for validate_instagram_metadata."""

    # --- Regression: valid cases ---

    def test_valid_caption_hashtags(self):
        res = validate_instagram_metadata("Hello world", ["tag1", "tag2"])
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean"]["caption"], "Hello world")
        self.assertEqual(res["clean"]["hashtags"], ["tag1", "tag2"])

    def test_hashtags_none(self):
        res = validate_instagram_metadata("Caption", None)
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean"]["hashtags"], [])

    def test_caption_newline_allowed(self):
        res = validate_instagram_metadata("line1\nline2", [])
        self.assertTrue(res["ok"])

    def test_extracted_hashtags_from_caption(self):
        res = validate_instagram_metadata("Check #hello and #world", [])
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean"]["hashtags"], ["hello", "world"])

    def test_extracted_hashtag_trailing_punctuation(self):
        res = validate_instagram_metadata("Check #hello!", [])
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean"]["hashtags"], ["hello"])

    def test_hashtag_with_hash_prefix(self):
        res = validate_instagram_metadata("Caption", ["#tag"])
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean"]["hashtags"], ["tag"])

    # --- Regression: limits ---

    def test_caption_too_long(self):
        res = validate_instagram_metadata("x" * 2201, [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("2200" in p for p in res["problems"]))

    def test_caption_empty(self):
        res = validate_instagram_metadata("   ", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("khaali" in p for p in res["problems"]))

    def test_hashtags_too_many(self):
        hashtags = [f"tag{i}" for i in range(31)]
        res = validate_instagram_metadata("Caption", hashtags)
        self.assertFalse(res["ok"])
        self.assertTrue(any("30" in p for p in res["problems"]))

    def test_hashtag_invalid_shape(self):
        res = validate_instagram_metadata("Caption", ["has space"])
        self.assertFalse(res["ok"])
        self.assertTrue(any("galat shape" in p for p in res["problems"]))

    def test_hashtag_not_list(self):
        res = validate_instagram_metadata("Caption", "notalist")
        self.assertFalse(res["ok"])
        self.assertTrue(any("hashtags" in p for p in res["problems"]))

    def test_caption_not_string(self):
        res = validate_instagram_metadata(123, [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("string" in p for p in res["problems"]))

    def test_hashtag_not_string(self):
        res = validate_instagram_metadata("Caption", [123])
        self.assertFalse(res["ok"])
        self.assertTrue(any("string" in p for p in res["problems"]))

    # --- Gap 2: control characters in caption ---

    def test_caption_control_blocked(self):
        res = validate_instagram_metadata("bad\x00caption", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("control" in p for p in res["problems"]))

    def test_caption_bel_blocked(self):
        res = validate_instagram_metadata("bad\x07caption", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("control" in p for p in res["problems"]))

    # --- Gap 1: bidi in caption ---

    def test_caption_bidi_blocked(self):
        res = validate_instagram_metadata("bad\u202Ecaption", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("bidi" in p for p in res["problems"]))

    # --- Gap 3: lone surrogate in caption ---

    def test_caption_lone_surrogate_blocked(self):
        res = validate_instagram_metadata("bad\ud800caption", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("surrogate" in p for p in res["problems"]))

    # --- Gap 4: bidi in hashtag ---

    def test_hashtag_bidi_blocked(self):
        res = validate_instagram_metadata("Caption", ["tag\u202Eevil"])
        self.assertFalse(res["ok"])
        self.assertTrue(any("galat shape" in p for p in res["problems"]))

    # --- Gap 5: emoji duplicate evasion ---

    def test_hashtag_emoji_duplicate(self):
        res = validate_instagram_metadata("Caption", ["music🎵", "music"])
        self.assertFalse(res["ok"])
        self.assertTrue(any("duplicate" in p for p in res["problems"]))

    def test_hashtag_extracted_emoji_duplicate(self):
        res = validate_instagram_metadata("Check #music🎵", ["music"])
        self.assertFalse(res["ok"])
        self.assertTrue(any("duplicate" in p for p in res["problems"]))

    def test_hashtag_trailing_punctuation_duplicate(self):
        res = validate_instagram_metadata("Caption", ["music!", "music"])
        self.assertFalse(res["ok"])
        self.assertTrue(any("duplicate" in p for p in res["problems"]))

    # --- Gap 6: hashtag length limit ---

    def test_hashtag_too_long(self):
        res = validate_instagram_metadata("Caption", ["x" * 31])
        self.assertFalse(res["ok"])
        self.assertTrue(any("30" in p for p in res["problems"]))

    def test_hashtag_extracted_too_long(self):
        caption = "#" + "x" * 31
        res = validate_instagram_metadata(caption, [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("30" in p for p in res["problems"]))

    # --- Devanagari / emoji positive cases ---

    def test_caption_devanagari_zwnj_allowed(self):
        res = validate_instagram_metadata("हिन्दी\u200cशब्द", [])
        self.assertTrue(res["ok"])

    def test_caption_emoji_allowed(self):
        res = validate_instagram_metadata("Hello 🎵 World", [])
        self.assertTrue(res["ok"])

    def test_caption_emoji_zwj_allowed(self):
        res = validate_instagram_metadata("Family 👨\u200d👩\u200d👧", [])
        self.assertTrue(res["ok"])

    def test_hashtag_emoji_allowed(self):
        res = validate_instagram_metadata("Caption", ["music🎵"])
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean"]["hashtags"], ["music🎵"])

    def test_hashtag_all_emoji_not_duplicate(self):
        res = validate_instagram_metadata("Caption", ["🎵", "🎶"])
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean"]["hashtags"], ["🎵", "🎶"])

    def test_hashtag_emoji_zwj_sequence_allowed(self):
        res = validate_instagram_metadata("Caption", ["👨\u200d👩\u200d👧"])
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean"]["hashtags"], ["👨\u200d👩\u200d👧"])

    # --- Clean empty when ok=False ---

    def test_clean_empty_when_ok_false(self):
        res = validate_instagram_metadata("Caption", ["tag1", "tag1"])
        self.assertFalse(res["ok"])
        self.assertIsNone(res["clean"]["caption"])
        self.assertEqual(res["clean"]["hashtags"], [])

    def test_clean_empty_when_hashtags_too_many(self):
        hashtags = [f"tag{i}" for i in range(31)]
        res = validate_instagram_metadata("Caption", hashtags)
        self.assertFalse(res["ok"])
        self.assertIsNone(res["clean"]["caption"])
        self.assertEqual(res["clean"]["hashtags"], [])


if __name__ == "__main__":
    unittest.main()
```

---

## Notes

### Behaviour Badlav (owner ko batana hai)

1. **`clean` ab `ok=False` par poora khaali** — pehle `clean` mein partial data rehta tha (jaise 31 hashtag par `clean.hashtags` 31 ke 31). Ab koi bhi problem mile to `clean` reset hota hai `{"title": None, "description": None, "tags": []}` / `{"caption": None, "hashtags": []}`. Wajah: fail-closed — agar caller `ok` ignore kare to `clean` kabhi dangerous/partial payload nahi le ja sakta.

2. **Instagram caption par control character jaanch** — pehle caption par koi control check nahi thi. Ab NUL/BEL/other Cc chars (newline ke alawa) block hote hain. Newline allowed hai (Instagram captions mein aam).

3. **Hashtag lambai seema (30 akshar)** — pehle koi per-hashtag limit nahi thi. Ab 30 se zyada lamba hashtag (provided ya extracted) block hota hai.

4. **Hashtag canonical duplicate detection** — pehle exact lowercase match hota tha. Ab trailing punctuation (`.,!?:;`) aur trailing emoji strip karke compare hota hai. `#music🎵` aur `#music` ab duplicate maane jayenge. All-emoji hashtags (`#🎵` vs `#🎶`) alag rehte hain.

5. **Bidi/zero-width/surrogate checks** — pehle ye characters sab jagah pass ho jate the. Ab title, description, tags, caption, hashtags — sab jagah block hote hain.

6. **ZWNJ/ZWJ conditional allowance** — pehle ye hamesha allowed the. Ab ZWNJ sirf Devanagari ke paas allowed hai; ZWJ sirf Devanagari ya emoji ke paas allowed hai. Iska matlab: Devanagari text aur emoji ZWJ sequences (jaise 👨👩👧) ab bhi chalte hain, par standalone/foreign ZWNJ/ZWJ block hote hain.

7. **`clean` ab sirf valid data rakhta hai jab `ok=True`** — pehle `clean` mein galat cheez bhi rehti thi. Ab `ok=True` ka matlab hai ki `clean` poora surakshit payload hai.

### NOT VERIFIED

- **Hashtag 30-akshar limit** Instagram ke documented limit par based hai, par actual API behavior ke against verify nahi ki gayi.
- **YouTube title 100 / description 5000 / tags 100 / 500 budget** aur **Instagram caption 2200** limits original code se aayi hain, actual API limits ke against verify nahi ki gayin.
- **Emoji ranges** (U+1F300–U+1F5FF, etc.) Unicode standard se liye gaye hain, par platform-specific rendering/acceptance verify nahi ki gayi.

### Apply Lane Dhyaan

- **Ye DRAFT hai.** Apply nahi hoga. Posting locks band rahenge, koi network/post/deploy nahi.
- Owner se behavior badlav review karayein, khaas kar `clean` reset behavior aur hashtag length limit.
- Staging environment par test karein actual API calls ke saath, phir hi production par apply karein.
- Agar actual API limits alag niklein, to `_MAX_HASHTAG_LEN` aur other constants adjust karein.