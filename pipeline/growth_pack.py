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
    _stop = {"ke", "ki", "ka", "mein", "par", "aur", "hai", "se",
             "ko", "video", "reel", "problem", "demo", "concept",
             "photo", "edit", "editing", "before", "after", "the",
             "for", "with", "rush"}
    words = [w for w in topic.split()
             if w.strip("—-:,.").lower() not in _stop
             and len(w.strip("—-:,. ")) >= 3][:5]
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


# ---------------------------------------------------------------------------
# Profile/banner/bio/thumbnail/SEO pack (task 5) — taiyaar raasta,
# apply Rishabh ke haath se / official API se hi hoga, yahan sirf
# pack banta hai. Jhootha daava/number/price nahi.
# ---------------------------------------------------------------------------
_PROFILE = {
    "snap": {
        "name": "SnapBakchod", "handle": "@snapbakchod",
        "yt_about": ("Hindi shayari, relatable comedy aur apne likhe "
                     "gaane — student life ki asal baatein, roz ek "
                     "short. Shayari Som/Budh/Shukra, comedy "
                     "Mangal/Guru/Ravivaar, Shanivaar gaana."),
        "ig_bio": ("Shayari | Comedy | Apne gaane\n"
                   "Student life, dil se\nRoz ek short"),
        "keywords": ["hindi shayari", "shayari shorts",
                     "relatable comedy", "student life comedy",
                     "hindi song", "sad shayari", "hostel life"],
        "highlights": ["Shayari", "Comedy", "Gaane", "Student Life"],
        "banner_text": "Shayari • Comedy • Gaane — roz ek short",
        "thumbnail_rule": ("chehra bada, 3 shabd se zyada text nahi, "
                           "asal photo, painting/cartoon nahi"),
    },
    "ramtech": {
        "name": "RamTech Labs", "handle": "@ramtechlabs",
        "yt_about": ("Chhote business ke liye website, QR ordering, "
                     "billing/POS, booking aur CRM ke asal demo — "
                     "har din alag pesha, asal problem, saaf hal. "
                     "Mockup par 'concept demo' label hamesha."),
        "ig_bio": ("Website | QR Ordering | Billing\n"
                   "Chhote business ke liye tech demo\n"
                   "Roz ek asal problem, ek hal"),
        "keywords": ["small business website", "qr ordering",
                     "billing software", "cafe qr menu",
                     "booking system", "crm for small business",
                     "dukaan software hindi"],
        "highlights": ["Website", "QR Order", "Billing", "Booking",
                       "CRM"],
        "banner_text": "Website • QR Ordering • Billing — asal demo roz",
        "thumbnail_rule": ("asal screen/demo dikhao, jhootha client/"
                           "price/result kabhi nahi, mockup par "
                           "'concept demo' saaf label"),
    },
    "editing": {
        "name": "FrameWala", "handle": "@framewala.editing",
        "yt_about": ("Photo editing ke asal edit — portrait grade, "
                     "night photo, colour sudhaar aur before/after. "
                     "Har din alag format, AI photo par asal edit "
                     "filter ka kamaal."),
        "ig_bio": ("Photo Editing | Before/After\n"
                   "Har din alag edit format\n"
                   "Asal filter, saaf farak"),
        "keywords": ["photo editing", "before after edit",
                     "portrait colour grade", "night photo edit",
                     "mobile photo editing hindi",
                     "photo edit tutorial"],
        "highlights": ["Before/After", "Portrait", "Night",
                       "Colour"],
        "banner_text": "Photo Edit • Before/After — har din alag format",
        "thumbnail_rule": ("before/after aadha-aadha saaf dikhe, "
                           "chehra na kate, 3 shabd se zyada nahi"),
    },
}


def profile_pack(channel):
    """YT+IG profile pack: naam/handle/about/bio (IG 150 akshar
    seema jaanch ke saath), banner spec, SEO keywords, highlights,
    thumbnail niyam. Apply nahi karta — publishing_permission
    False, Rishabh ke OK par hi lagega."""
    ch = _ensure_channel(channel)
    prof = dict(_PROFILE[ch])
    if len(prof["ig_bio"]) > 150:
        raise ValueError("ig_bio 150 akshar se zyada hai")
    if len(prof["yt_about"]) > 1000:
        raise ValueError("yt_about 1000 akshar se zyada hai")
    return {
        "channel": ch, "name": prof["name"],
        "handle": prof["handle"],
        "youtube": {
            "about": prof["yt_about"],
            "channel_keywords": prof["keywords"],
            "banner": {"size": "2560x1440",
                       "safe_area": "1235x338 beech mein",
                       "text": prof["banner_text"]},
            "profile_photo": "1080x1080, gol crop mein chehra/logo "
                             "beech mein",
        },
        "instagram": {
            "bio": prof["ig_bio"],
            "bio_chars": len(prof["ig_bio"]),
            "highlights": prof["highlights"],
            "profile_photo": "1080x1080, gol crop safe",
        },
        "thumbnail_rule": prof["thumbnail_rule"],
        "seo_note": ("title mein pehla keyword, description pehli "
                     "2 line mein hook+keyword, tags 500 akshar "
                     "budget ke andar (youtube_pack)"),
        "publishing_permission": False,
        "apply_note": "pack taiyaar hai, lagana Rishabh ke OK par",
    }
