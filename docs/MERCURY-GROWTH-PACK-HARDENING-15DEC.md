# Mercury growth_pack hardening draft — 15 Dec 2026

Asal pipeline apply NAHI kiya. Draft hai, apply lane mein splice hoga.

## Gap (probe se sabit, asal code par)
- Chapters invalid: 1 segment par `['0:00 A']`, 0/2/4s close chapters, float 0.9/1.1 se duplicate `0:00` chapter — YouTube chapters enable hi nahi honge.
- Tags kul budget: 15 keyword x50 = 765 char, YouTube tags kul 500 budget se zyada.
- Keyword punctuation/bidi/secret: `hello-world!`, `a/b`, `<script>`, `foo,bar`, U+202E, `api_key=...` sab tag ban jate the.
- `private_reply_payload` text `allow_newline=True` par `_CTRL_RE` newline bhi rokta tha — multi-line DM hamesha fail; phone/URL text accept tha.
- ID: location `000123` leading zero aur 5000-digit id accept.
- Title hook 95 char par beech shabd mein kat jata tha; bidi hook accept.

## Mercury rounds (low, ek-ek call)
- Round 1 (38,174 token): module + 65 test; chook Muse probe mein — lamba topic (200 char valid) default keyword 50-cap todta tha (4 test ERROR), Devanagari keyword `शायरी` reject.
- Corrected (15,477 token): module theek (default keyword topic shabdon se, Devanagari matra allow), par test file pytest invent + chhoti — REJECT, round-1 test rakhi.
- Muse test splice: budget test keyword 55 char tha, per-tag cap 50 se takraya — `x*45` -> `x*40`.

## Test (offline /tmp overlay, network-zero)
- Naya hardening test **65/65 PASS**; batch5 overlay **36/36 PASS**; network-zero probe PASS.
- Maujooda master_checklist 1 ERROR overlay mein: 2-segment fixture `yp["chapters"][0]` expect karta hai, naye niyam mein <3 chapter par chapters [] — apply par fixture 3 segment karna ya assert badalna shart hai.

## Behaviour badlav owner ko batana hai
- Chapters tabhi jab >=3, pehla 0:00, har gap >=10s; warna chapters [] aur description mein Chapters section nahi. Fractional start_s reject.
- Tags kul 500 budget ke andar, bahar wala poora tag chhootta hai (aadha nahi kat-ta); tag sirf akshar/ank/underscore (Devanagari samet), punctuation/bidi/secret reject.
- DM text multi-line chalega; phone/URL/secret pattern reject.
- ID canonical digit, leading zero reject, cap 32 digit.
- Title shabd-seema par katega, duplicate title dedupe.
- Live YouTube/Instagram pack upload NOT VERIFIED.

## Apply shart
Poori file replacement + naya test file `pipeline/tests/` mein + master_checklist fixture sudhaar + poori suite Windows laptop samet + laptop copy/commit/push/CI.

## Final module (pipeline/growth_pack.py replacement)

```python
# growth_pack.py
"""#26/#27 YT + IG growth checklist automation — code pack generator.

API connect hone par yahi pack seedha upload payload banega; tab tak
copy-paste pack. Niyam pakke:
- Auto-DM sirf comment ke jawab mein (private reply), cold DM kabhi nahi
- Location sirf wahi jo Rishabh de, nakli location nahi
- Number/rate sirf jo diye jayein, nakli daava nahi
- Funnel: Short -> long video -> playlist -> comment keyword
"""
import math
import re
import unicodedata

from brand_bible import channel_brand

_VALID_CHANNELS = ("snap", "ramtech", "editing")
_MAX_KW_TAGS = 15
_MAX_KW_LEN = 50
_MAX_CAP = 50
_MAX_TOPIC = 200
_MAX_HOOK = 500
_MAX_TITLE_LEN = 200
_MAX_COVER_LEN = 60
_MAX_ALT_LEN = 500
_MAX_DM_TEXT = 1000
_MAX_SEG_TITLE = 100
_MAX_SEG_START = 86400
_MAX_ID_LEN = 32
_YT_TAG_BUDGET = 500

_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")
_CTRL_RE_NONL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_BIDI_RE = re.compile(r"[\u202a-\u202e\u2066-\u2069]")
_SECRET_PATTERNS = [
    re.compile(r"(?i)api[_-]?key\s*=\s*\S+"),
    re.compile(r"(?i)secret\s*=\s*\S+"),
    re.compile(r"(?i)password\s*=\s*\S+"),
    re.compile(r"(?i)token\s*=\s*\S+"),
    re.compile(r"(?i)bearer\s+\S+"),
]
_PHONE_RE = re.compile(r"(?<!\d)\+?\d[\d\s\-()]{6,}\d(?!\d)")
_URL_RE = re.compile(r"(?i)\bhttps?://\S+|www\.\S+")
_FULLWIDTH_DIGITS = str.maketrans("０１２３４５６７８９", "0123456789")


def _is_allowed_tag_char(ch):
    """Allow letters (incl. Devanagari), digits, underscore, and combining marks."""
    if ch == "_":
        return True
    cat = unicodedata.category(ch)
    return cat.startswith("L") or cat.startswith("N") or cat.startswith("M")


def _ensure_channel(channel):
    if type(channel) is not str or channel not in _VALID_CHANNELS:
        raise ValueError("channel galat hai — sirf snap/ramtech/editing chalega")
    return channel


def _has_secret_pattern(value):
    for pat in _SECRET_PATTERNS:
        if pat.search(value):
            return True
    return False


def _ensure_text(value, field, max_len, allow_newline=False):
    if type(value) is not str:
        raise ValueError(f"{field} string hona chahiye")
    if not value.strip():
        raise ValueError(f"{field} khaali nahi ho sakta")
    if len(value) > max_len:
        raise ValueError(f"{field} {max_len} akshar se zyada nahi ho sakta")
    if allow_newline:
        if _CTRL_RE_NONL.search(value):
            raise ValueError(f"{field} mein control characters nahi ho sakte")
    else:
        if _CTRL_RE.search(value):
            raise ValueError(f"{field} mein control characters nahi ho sakte")
        if "\n" in value:
            raise ValueError(f"{field} ek line mein hona chahiye")
    if _BIDI_RE.search(value):
        raise ValueError(f"{field} mein bidi characters nahi ho sakte")
    if _has_secret_pattern(value):
        raise ValueError(f"{field} mein secret pattern nahi ho sakta")
    return value


def _ensure_clean_hash(value, field):
    if type(value) is not str or not value.strip():
        raise ValueError(f"{field} khaali nahi ho sakta")
    if len(value) > _MAX_KW_LEN:
        raise ValueError(f"{field} {_MAX_KW_LEN} akshar se zyada nahi ho sakta")
    if _CTRL_RE.search(value) or "\n" in value:
        raise ValueError(f"{field} mein control characters/CRLF nahi ho sakte")
    if _BIDI_RE.search(value):
        raise ValueError(f"{field} mein bidi characters nahi ho sakte")
    if _has_secret_pattern(value):
        raise ValueError(f"{field} mein secret pattern nahi ho sakta")
    cleaned = value.lstrip("#").strip().replace(" ", "").replace("\t", "")
    if not cleaned:
        raise ValueError(f"{field} sirf hashtag nahi ho sakta")
    for ch in cleaned:
        if not _is_allowed_tag_char(ch):
            raise ValueError(f"{field} mein sirf akshar/ank/underscore/matra ho sakte hain")
    return cleaned


def _default_keywords_from_topic(topic):
    """Split topic into clean words (each <=50, only allowed chars)."""
    words = topic.split()
    result = []
    seen = set()
    for w in words:
        if len(w) > _MAX_KW_LEN:
            w = w[:_MAX_KW_LEN]
        try:
            k = _ensure_clean_hash(w, "keyword")
        except ValueError:
            continue
        if k.lower() not in seen:
            seen.add(k.lower())
            result.append(k)
    return result


def _clean_keywords(keywords, topic, brand_name):
    raw = []
    if keywords is None:
        raw = _default_keywords_from_topic(topic) + [brand_name, "hindi", "hinglish"]
    elif isinstance(keywords, (list, tuple)):
        raw = list(keywords)
    else:
        raise ValueError("keywords list/tuple hona chahiye, akeli string nahi")

    cleaned = []
    seen = set()
    for item in raw:
        k = _ensure_clean_hash(item, "keyword")
        if k.lower() in seen:
            continue
        seen.add(k.lower())
        cleaned.append(k)

    # YouTube tag budget (500 chars including commas) — poore tag chhodo
    result = []
    total_len = 0
    for k in cleaned[:_MAX_KW_TAGS]:
        add_len = len(k) + (1 if result else 0)
        if total_len + add_len > _YT_TAG_BUDGET:
            break
        total_len += add_len
        result.append(k)
    return result


def _ensure_segments(segments):
    if segments is None:
        return []
    if not isinstance(segments, list):
        raise ValueError("segments list hona chahiye")
    if len(segments) > _MAX_CAP:
        raise ValueError(f"segments {_MAX_CAP} se zyada nahi ho sakte")

    clean = []
    prev_start = None
    for idx, seg in enumerate(segments):
        if not isinstance(seg, dict):
            raise ValueError(f"segment {idx} dict hona chahiye")
        start = seg.get("start_s")
        if isinstance(start, bool) or not isinstance(start, (int, float)):
            raise ValueError(f"segment {idx} ka start_s number hona chahiye")
        if not math.isfinite(start):
            raise ValueError(f"segment {idx} ka start_s finite hona chahiye")
        if start < 0:
            raise ValueError(f"segment {idx} ka start_s negative nahi ho sakta")
        if start > _MAX_SEG_START:
            raise ValueError(f"segment {idx} ka start_s 86400 se zyada nahi ho sakta")
        if not float(start).is_integer():
            raise ValueError(f"segment {idx} ka start_s integer hona chahiye (fractional reject)")
        start = int(start)
        title = _ensure_text(seg.get("title", ""), f"segment {idx} title", _MAX_SEG_TITLE)
        if prev_start is not None and start < prev_start:
            raise ValueError("segments start_s ke hisaab se badhte hue hone chahiye")
        if start == prev_start:
            raise ValueError("segments duplicate start_s nahi ho sakte")
        prev_start = start
        clean.append({"start_s": start, "title": title})
    return clean


def _format_chapter_time(start_s):
    total = int(start_s)
    hours, rem = divmod(total, 3600)
    minutes, sec = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{sec:02d}"
    return f"{minutes}:{sec:02d}"


def _chapters(segments):
    """segments: [{start_s,title}] -> description chapters (0:00 se shuru).
    YouTube chapters sirf tab jab >=3 chapters, pehla 0:00, har gap >=10s."""
    if not segments:
        return []
    segs = sorted(segments, key=lambda s: s["start_s"])
    if segs[0]["start_s"] != 0:
        segs = [{"start_s": 0, "title": "Shuruaat"}] + segs
    if len(segs) < 3:
        return []
    for i in range(1, len(segs)):
        if segs[i]["start_s"] - segs[i - 1]["start_s"] < 10:
            return []
    out = []
    for s in segs:
        out.append(f"{_format_chapter_time(s['start_s'])} {s['title']}")
    return out


def _ensure_optional_text(value, field, max_len):
    if value is None:
        return None
    return _ensure_text(value, field, max_len)


def _ensure_optional_title(value, field):
    if value is None:
        return None
    return _ensure_text(value, field, _MAX_TITLE_LEN)


def _ensure_instagram_location(location_id, location_name):
    if location_id is None and location_name is None:
        return None, None
    if location_id is None or location_name is None:
        raise ValueError("location_id aur location_name dono saath de ya dono None")

    if isinstance(location_id, int) and not isinstance(location_id, bool):
        if location_id <= 0:
            raise ValueError("location_id positive int hona chahiye")
        if len(str(location_id)) > _MAX_ID_LEN:
            raise ValueError(f"location_id {_MAX_ID_LEN} digit se zyada nahi ho sakta")
        loc_id = str(location_id)
    elif isinstance(location_id, str):
        if not location_id or not location_id.isdigit():
            raise ValueError("location_id sirf digit string honi chahiye")
        if location_id == "0":
            raise ValueError("location_id positive hona chahiye")
        if len(location_id) > 1 and location_id[0] == "0":
            raise ValueError("location_id leading zero nahi ho sakta")
        if len(location_id) > _MAX_ID_LEN:
            raise ValueError(f"location_id {_MAX_ID_LEN} digit se zyada nahi ho sakta")
        loc_id = location_id
    else:
        raise ValueError("location_id digit string ya positive int hona chahiye")

    loc_name = _ensure_text(location_name, "location_name", 100)
    return loc_id, loc_name


def _ensure_positive_id(value, field):
    if isinstance(value, int) and not isinstance(value, bool):
        if value <= 0:
            raise ValueError(f"{field} positive int hona chahiye")
        if len(str(value)) > _MAX_ID_LEN:
            raise ValueError(f"{field} {_MAX_ID_LEN} digit se zyada nahi ho sakta")
        return str(value)
    if isinstance(value, str):
        if not value or not value.isdigit():
            raise ValueError(f"{field} sirf digit string honi chahiye")
        if value == "0":
            raise ValueError(f"{field} positive hona chahiye")
        if len(value) > 1 and value[0] == "0":
            raise ValueError(f"{field} leading zero nahi ho sakta")
        if len(value) > _MAX_ID_LEN:
            raise ValueError(f"{field} {_MAX_ID_LEN} digit se zyada nahi ho sakta")
        return value
    raise ValueError(f"{field} digit string ya positive int hona chahiye")


def _truncate_at_word_boundary(text, max_len):
    """Truncate text at word boundary, not mid-word."""
    if len(text) <= max_len:
        return text
    cut = text[:max_len]
    last_space = cut.rfind(" ")
    if last_space > 0:
        return cut[:last_space].rstrip()
    return cut.rstrip()


def youtube_pack(channel, topic, hook_line, segments=None, long_video_title=None,
                 playlist=None, keywords=None):
    ch = _ensure_channel(channel)
    b = channel_brand(ch)
    if type(b) is not dict:
        raise ValueError("brand data invalid hai")
    name = b.get("name")
    cta = b.get("cta")
    ckw = b.get("comment_keyword")
    if type(name) is not str or not name.strip() or len(name) > 200:
        raise ValueError("brand name invalid hai")
    if type(cta) is not str or not cta.strip():
        raise ValueError("brand cta invalid hai")
    if ckw is not None and (type(ckw) is not str or not ckw.strip()):
        raise ValueError("brand comment_keyword invalid hai")

    _ensure_text(topic, "topic", _MAX_TOPIC)
    _ensure_text(hook_line, "hook_line", _MAX_HOOK)
    clean_segments = _ensure_segments(segments)
    long_title = _ensure_optional_title(long_video_title, "long_video_title")
    playlist_clean = _ensure_optional_title(playlist, "playlist")
    kw = _clean_keywords(keywords, topic, name)
    desc_tags = ["#" + k for k in kw[:_MAX_KW_TAGS]]

    # Titles: word-boundary truncation + dedupe
    titles_raw = [hook_line,
                  f"{topic} — poori baat aasaan bhasha mein",
                  f"{name}: {topic}"]
    titles = []
    seen_titles = set()
    for t in titles_raw:
        t_cut = _truncate_at_word_boundary(t, 95)
        if t_cut.lower() not in seen_titles:
            seen_titles.add(t_cut.lower())
            titles.append(t_cut)

    chapters = _chapters(clean_segments)
    funnel = (f"Poora video dekho: {long_title}" if long_title
              else "Channel par poora video jald — subscribe karke rakho")
    desc_lines = [hook_line, "", funnel]
    if playlist_clean:
        desc_lines.append(f"Playlist: {playlist_clean}")
    if chapters:
        desc_lines += ["", "Chapters:"] + chapters
    desc_lines += ["", cta, "", " ".join(desc_tags[:5])]
    pinned = (f"{cta} — main khud jawab dunga. "
              f"{'Poora video upar description mein hai.' if long_title else 'Agla video kis topic par? Comment karo.'}")

    tags_copy = list(kw)
    chapters_copy = list(chapters)
    return {"platform": "youtube", "channel": ch, "titles": titles,
            "description": "\n".join(desc_lines), "tags": tags_copy,
            "chapters": chapters_copy, "pinned_comment": pinned,
            "playlist": playlist_clean, "funnel_next": long_title,
            "checklist": ["title 95 akshar ke andar", "pehli 2 line mein hook+funnel",
                          "chapters 0:00 se", "pinned comment post ke turant baad",
                          "playlist mein dalo", "end screen: long video",
                          "thumbnail A/B variant chuna", "comment ka jawab pehle ghante mein"]}


HASHTAG_TIERS = {
    "snap": {"bade": ["#shayari", "#hindi", "#reels"], "beech": ["#studentlife", "#hostellife", "#dilse"],
             "chhote": ["#snapbakchod", "#gonda", "#bakchodi"]},
    "ramtech": {"bade": ["#smallbusiness", "#businessindia", "#reels"],
                "beech": ["#cafeowner", "#dukaan", "#qrcode"], "chhote": ["#ramtechlabs", "#gonda", "#lucknow"]},
    "editing": {"bade": ["#videoediting", "#weddingreel", "#reels"],
                "beech": ["#beforeafter", "#colorgrading", "#portrait"], "chhote": ["#editingreel", "#weddingindia"]},
}


def _copy_tiers(tiers):
    if not isinstance(tiers, dict):
        raise ValueError("tiers dict hona chahiye")
    result = {}
    for tier, tags in tiers.items():
        if not isinstance(tags, list):
            raise ValueError(f"tier '{tier}' ki list honi chahiye")
        result[tier] = list(tags)
    return result


def instagram_pack(channel, topic, hook_line, location_id=None, location_name=None,
                   cover_text=None):
    ch = _ensure_channel(channel)
    b = channel_brand(ch)
    if type(b) is not dict:
        raise ValueError("brand data invalid hai")
    name = b.get("name")
    cta = b.get("cta")
    ckw = b.get("comment_keyword")
    if type(name) is not str or not name.strip() or len(name) > 200:
        raise ValueError("brand name invalid hai")
    if type(cta) is not str or not cta.strip():
        raise ValueError("brand cta invalid hai")
    if ckw is not None and (type(ckw) is not str or not ckw.strip()):
        raise ValueError("brand comment_keyword invalid hai")

    _ensure_text(topic, "topic", _MAX_TOPIC)
    _ensure_text(hook_line, "hook_line", _MAX_HOOK)
    loc_id, loc_name = _ensure_instagram_location(location_id, location_name)

    if cover_text is None:
        cover_clean = hook_line[:40]
    else:
        cover_clean = _ensure_text(cover_text, "cover_text", _MAX_COVER_LEN)

    tiers = _copy_tiers(HASHTAG_TIERS[ch])
    tags = list(tiers["bade"] + tiers["beech"] + tiers["chhote"])
    keyword = ckw
    caption_lines = [hook_line, ""]
    if keyword:
        caption_lines.append(f"Comment mein {keyword} likho — main wahi se jawab bhejunga")
    else:
        caption_lines.append(cta)
    caption_lines += ["", " ".join(tags)]

    alt_text = f"{name} reel: {topic}. {hook_line}"
    if len(alt_text) > _MAX_ALT_LEN:
        alt_text = alt_text[:_MAX_ALT_LEN]

    return {"platform": "instagram", "channel": ch,
            "caption": "\n".join(caption_lines), "hashtags": tags,
            "cover_text": cover_clean,
            "alt_text": alt_text,
            "location_id": loc_id,
            "location_note": (f"location: {loc_name}" if loc_id
                              else "location nahi di gayi — nakli location nahi lagegi"),
            "auto_dm_rule": "sirf comment ke jawab mein private reply; cold DM BAN",
            "checklist": ["cover text safe-zone mein", "caption pehli line hook",
                          "hashtag 3 tier (bade/beech/chhote)", "location sirf asal ho tab",
                          "share_to_feed on", "comment keyword pin karo",
                          "pehle ghante comment jawab"]}


def private_reply_payload(ig_user_id, comment_id, text, keyword_seen=True):
    """Auto-DM ka ekmatra sahi raasta: comment ke jawab mein private reply.
    comment_id na ho toh mana — cold DM code se bhi nahi banega."""
    if not comment_id:
        raise ValueError("comment_id bina DM nahi — cold DM BAN hai")
    if keyword_seen is not True:
        raise ValueError("keyword wala comment nahi — pehle comment jawab do")

    ig_id = _ensure_positive_id(ig_user_id, "ig_user_id")
    cmt_id = _ensure_positive_id(comment_id, "comment_id")
    msg = _ensure_text(text, "text", _MAX_DM_TEXT, allow_newline=True)

    if _PHONE_RE.search(msg):
        raise ValueError("text mein phone number nahi ho sakta")
    if _URL_RE.search(msg):
        raise ValueError("text mein URL nahi ho sakta")
    if _has_secret_pattern(msg):
        raise ValueError("text mein secret pattern nahi ho sakta")

    return {"method": "POST", "url": f"https://graph.facebook.com/v21.0/{ig_id}/messages",
            "json": {"recipient": {"comment_id": cmt_id},
                     "message": {"text": msg}},
            "note": "ye private reply hai, comment ke jawab mein hi jayega"}
```

## Test file (pipeline/tests/test_growth_pack_hardening.py)

```python
"""Hardening tests for growth_pack.py — sab 8 gaps cover karte hain."""
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "pipeline"))

from growth_pack import (
    HASHTAG_TIERS,
    _MAX_ID_LEN,
    _YT_TAG_BUDGET,
    _chapters,
    _clean_keywords,
    _ensure_instagram_location,
    _ensure_positive_id,
    _ensure_segments,
    _truncate_at_word_boundary,
    instagram_pack,
    private_reply_payload,
    youtube_pack,
)

MOCK_BRAND = {
    "snap": {"name": "Snap Bakchod", "cta": "Follow @snapbakchod", "comment_keyword": "snap"},
    "ramtech": {"name": "RamTech Labs", "cta": "Visit ramtech.in", "comment_keyword": "ramtech"},
    "editing": {"name": "Editing Reel", "cta": "DM for edits", "comment_keyword": "edit"},
}


class BaseBrandTest(unittest.TestCase):
    def setUp(self):
        self.brand_patcher = patch(
            "growth_pack.channel_brand", side_effect=lambda ch: MOCK_BRAND[ch]
        )
        self.mock_brand = self.brand_patcher.start()

    def tearDown(self):
        self.brand_patcher.stop()


# ── 1. Chapters ──────────────────────────────────────────────────────────

class TestChapters(BaseBrandTest):
    def test_single_segment_returns_empty(self):
        segs = [{"start_s": 0, "title": "A"}]
        self.assertEqual(_chapters(segs), [])

    def test_close_gaps_returns_empty(self):
        segs = [
            {"start_s": 0, "title": "A"},
            {"start_s": 2, "title": "B"},
            {"start_s": 4, "title": "C"},
        ]
        self.assertEqual(_chapters(segs), [])

    def test_fractional_start_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_segments([{"start_s": 0.9, "title": "A"}])
        with self.assertRaises(ValueError):
            _ensure_segments([{"start_s": 1.1, "title": "A"}])

    def test_valid_three_chapters(self):
        segs = [
            {"start_s": 0, "title": "A"},
            {"start_s": 10, "title": "B"},
            {"start_s": 20, "title": "C"},
        ]
        chapters = _chapters(segs)
        self.assertEqual(len(chapters), 3)
        self.assertTrue(chapters[0].startswith("0:00"))

    def test_first_not_zero_prepends(self):
        segs = [
            {"start_s": 10, "title": "B"},
            {"start_s": 20, "title": "C"},
            {"start_s": 30, "title": "D"},
        ]
        chapters = _chapters(segs)
        self.assertEqual(len(chapters), 4)
        self.assertTrue(chapters[0].startswith("0:00"))
        self.assertIn("Shuruaat", chapters[0])

    def test_description_no_chapters_when_empty(self):
        result = youtube_pack(
            "snap", "topic", "hook", segments=[{"start_s": 0, "title": "A"}]
        )
        self.assertNotIn("Chapters:", result["description"])
        self.assertEqual(result["chapters"], [])

    def test_description_has_chapters_when_valid(self):
        segs = [
            {"start_s": 0, "title": "A"},
            {"start_s": 10, "title": "B"},
            {"start_s": 20, "title": "C"},
        ]
        result = youtube_pack("snap", "topic", "hook", segments=segs)
        self.assertIn("Chapters:", result["description"])
        self.assertEqual(len(result["chapters"]), 3)

    def test_float_integer_start_normalized(self):
        segs = [
            {"start_s": 0.0, "title": "A"},
            {"start_s": 10.0, "title": "B"},
            {"start_s": 20.0, "title": "C"},
        ]
        clean = _ensure_segments(segs)
        self.assertTrue(all(isinstance(s["start_s"], int) for s in clean))


# ── 2. Tags budget ───────────────────────────────────────────────────────

class TestTagsBudget(BaseBrandTest):
    def test_tags_within_budget(self):
        keywords = [f"keyword{i:03d}" + "x" * 40 for i in range(15)]
        result = youtube_pack("snap", "topic", "hook", keywords=keywords)
        tags = result["tags"]
        total_len = sum(len(t) for t in tags) + max(0, len(tags) - 1)
        self.assertLessEqual(total_len, _YT_TAG_BUDGET)

    def test_no_partial_tag(self):
        keywords = [f"keyword{i:03d}" + "x" * 40 for i in range(15)]
        result = youtube_pack("snap", "topic", "hook", keywords=keywords)
        tags = result["tags"]
        for tag in tags:
            self.assertIn(tag, keywords)

    def test_all_tags_fit_budget_kept(self):
        keywords = ["a", "b", "c", "d", "e"]
        result = youtube_pack("snap", "topic", "hook", keywords=keywords)
        self.assertEqual(result["tags"], ["a", "b", "c", "d", "e"])


# ── 3. Keyword punctuation ───────────────────────────────────────────────

class TestKeywordPunctuation(BaseBrandTest):
    def test_hyphen_exclamation_rejected(self):
        with self.assertRaises(ValueError):
            youtube_pack("snap", "topic", "hook", keywords=["hello-world!"])

    def test_slash_rejected(self):
        with self.assertRaises(ValueError):
            youtube_pack("snap", "topic", "hook", keywords=["a/b"])

    def test_html_rejected(self):
        with self.assertRaises(ValueError):
            youtube_pack("snap", "topic", "hook", keywords=["<script>"])

    def test_comma_rejected(self):
        with self.assertRaises(ValueError):
            youtube_pack("snap", "topic", "hook", keywords=["foo,bar"])

    def test_bidi_rejected(self):
        with self.assertRaises(ValueError):
            youtube_pack("snap", "topic", "hook", keywords=["\u202ehello"])

    def test_secret_pattern_rejected(self):
        with self.assertRaises(ValueError):
            youtube_pack("snap", "topic", "hook", keywords=["api_key=secret"])

    def test_devanagari_allowed(self):
        result = youtube_pack("snap", "topic", "hook", keywords=["हिन्दी"])
        self.assertIn("हिन्दी", result["tags"])

    def test_underscore_allowed(self):
        result = youtube_pack("snap", "topic", "hook", keywords=["hello_world"])
        self.assertIn("hello_world", result["tags"])


# ── 4. private_reply_payload ─────────────────────────────────────────────

class TestPrivateReplyPayload(unittest.TestCase):
    def test_multiline_allowed(self):
        result = private_reply_payload("123", "456", "Line 1\nLine 2")
        self.assertEqual(result["json"]["message"]["text"], "Line 1\nLine 2")

    def test_control_char_rejected(self):
        with self.assertRaises(ValueError):
            private_reply_payload("123", "456", "Hello\x00World")

    def test_carriage_return_rejected(self):
        with self.assertRaises(ValueError):
            private_reply_payload("123", "456", "Hello\rWorld")

    def test_phone_rejected(self):
        with self.assertRaises(ValueError):
            private_reply_payload("123", "456", "Call me at +91 98765 43210")

    def test_url_rejected(self):
        with self.assertRaises(ValueError):
            private_reply_payload("123", "456", "Check https://example.com")

    def test_www_url_rejected(self):
        with self.assertRaises(ValueError):
            private_reply_payload("123", "456", "Visit www.example.com now")

    def test_secret_rejected(self):
        with self.assertRaises(ValueError):
            private_reply_payload("123", "456", "My api_key=abc123")

    def test_no_comment_id_rejected(self):
        with self.assertRaises(ValueError):
            private_reply_payload("123", None, "Hello")

    def test_keyword_not_seen_rejected(self):
        with self.assertRaises(ValueError):
            private_reply_payload("123", "456", "Hello", keyword_seen=False)


# ── 5. IDs ───────────────────────────────────────────────────────────────

class TestIDs(unittest.TestCase):
    def test_leading_zero_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_positive_id("000123", "ig_user_id")

    def test_long_id_rejected(self):
        long_id = "9" * 5000
        with self.assertRaises(ValueError):
            _ensure_positive_id(long_id, "ig_user_id")

    def test_zero_string_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_positive_id("0", "ig_user_id")

    def test_zero_int_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_positive_id(0, "ig_user_id")

    def test_positive_int_ok(self):
        self.assertEqual(_ensure_positive_id(123, "ig_user_id"), "123")

    def test_length_cap(self):
        with self.assertRaises(ValueError):
            _ensure_positive_id("9" * 33, "ig_user_id")

    def test_location_leading_zero_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_instagram_location("000123", "Location")

    def test_location_zero_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_instagram_location("0", "Location")

    def test_location_long_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_instagram_location("9" * 33, "Location")

    def test_location_positive_int_ok(self):
        loc_id, loc_name = _ensure_instagram_location(123, "Location")
        self.assertEqual(loc_id, "123")
        self.assertEqual(loc_name, "Location")

    def test_id_cap_constant(self):
        self.assertEqual(_MAX_ID_LEN, 32)


# ── 6. Titles ────────────────────────────────────────────────────────────

class TestTitles(BaseBrandTest):
    def test_word_boundary_truncation(self):
        hook = (
            "This is a very long hook line that will definitely exceed ninety five "
            "characters and need to be truncated at a word boundary somewhere around here"
        )
        result = youtube_pack("snap", "topic", hook)
        title = result["titles"][0]
        self.assertLessEqual(len(title), 95)
        # Should not cut mid-word: last char should be a space or end of a word
        self.assertFalse(title[-1].isalnum() and len(title) == 95)

    def test_duplicate_titles_deduped(self):
        hook = "A" * 200
        topic = "A" * 200
        result = youtube_pack("snap", topic, hook)
        titles = result["titles"]
        self.assertEqual(len(titles), len(set(titles)))

    def test_short_hook_not_truncated(self):
        result = youtube_pack("snap", "topic", "Short hook")
        self.assertEqual(result["titles"][0], "Short hook")

    def test_truncate_at_word_boundary_direct(self):
        self.assertEqual(_truncate_at_word_boundary("hello world foo", 8), "hello")
        self.assertEqual(_truncate_at_word_boundary("hello world", 11), "hello world")
        self.assertEqual(_truncate_at_word_boundary("hello", 3), "hel")


# ── 7. bidi/control/secret in topic/hook/cover/alt ───────────────────────

class TestBidiControlSecret(BaseBrandTest):
    def test_topic_bidi_rejected(self):
        with self.assertRaises(ValueError):
            youtube_pack("snap", "\u202etopic", "hook")

    def test_hook_bidi_rejected(self):
        with self.assertRaises(ValueError):
            youtube_pack("snap", "topic", "\u202ehook")

    def test_hook_secret_rejected(self):
        with self.assertRaises(ValueError):
            youtube_pack("snap", "topic", "hook with api_key=secret")

    def test_topic_secret_rejected(self):
        with self.assertRaises(ValueError):
            youtube_pack("snap", "topic secret=xyz", "hook")

    def test_cover_bidi_rejected(self):
        with self.assertRaises(ValueError):
            instagram_pack("snap", "topic", "hook", cover_text="\u202ecover")

    def test_cover_secret_rejected(self):
        with self.assertRaises(ValueError):
            instagram_pack("snap", "topic", "hook", cover_text="cover api_key=x")

    def test_alt_bidi_via_topic_rejected(self):
        with self.assertRaises(ValueError):
            instagram_pack("snap", "\u202etopic", "hook")

    def test_alt_secret_via_hook_rejected(self):
        with self.assertRaises(ValueError):
            instagram_pack("snap", "topic", "hook password=secret")

    def test_control_in_topic_rejected(self):
        with self.assertRaises(ValueError):
            youtube_pack("snap", "topic\x00", "hook")


# ── 8. HASHTAG_TIERS mutation ────────────────────────────────────────────

class TestHashtagTiers(BaseBrandTest):
    def test_returned_hashtags_is_copy(self):
        original = [list(v) for v in HASHTAG_TIERS["snap"].values()]
        result = instagram_pack("snap", "topic", "hook")
        result["hashtags"].append("#hacked")
        result["hashtags"][0] = "#changed"
        current = [list(v) for v in HASHTAG_TIERS["snap"].values()]
        self.assertEqual(original, current)

    def test_module_tiers_unchanged_after_pack(self):
        before = {k: list(v) for k, v in HASHTAG_TIERS["ramtech"].items()}
        instagram_pack("ramtech", "topic", "hook")
        after = {k: list(v) for k, v in HASHTAG_TIERS["ramtech"].items()}
        self.assertEqual(before, after)


# ── Extra: _clean_keywords direct ────────────────────────────────────────

class TestCleanKeywordsDirect(unittest.TestCase):
    def test_keywords_none_defaults(self):
        result = _clean_keywords(None, "topic", "Brand")
        self.assertIsInstance(result, list)
        self.assertGreater(len(result), 0)

    def test_keywords_string_rejected(self):
        with self.assertRaises(ValueError):
            _clean_keywords("hello", "topic", "Brand")

    def test_duplicate_keywords_deduped(self):
        result = _clean_keywords(["abc", "ABC", "abc"], "topic", "Brand")
        self.assertEqual(result, ["abc"])

    def test_max_15_keywords(self):
        keywords = [f"kw{i}" for i in range(20)]
        result = _clean_keywords(keywords, "topic", "Brand")
        self.assertLessEqual(len(result), 15)


# ── Extra: _ensure_segments direct ───────────────────────────────────────

class TestEnsureSegmentsDirect(unittest.TestCase):
    def test_none_returns_empty(self):
        self.assertEqual(_ensure_segments(None), [])

    def test_not_list_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_segments("not a list")

    def test_bool_start_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_segments([{"start_s": True, "title": "A"}])

    def test_negative_start_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_segments([{"start_s": -1, "title": "A"}])

    def test_duplicate_start_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_segments(
                [{"start_s": 0, "title": "A"}, {"start_s": 0, "title": "B"}]
            )

    def test_unsorted_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_segments(
                [{"start_s": 10, "title": "B"}, {"start_s": 0, "title": "A"}]
            )

    def test_nonfinite_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_segments([{"start_s": float("inf"), "title": "A"}])
        with self.assertRaises(ValueError):
            _ensure_segments([{"start_s": float("nan"), "title": "A"}])


if __name__ == "__main__":
    unittest.main()
```
