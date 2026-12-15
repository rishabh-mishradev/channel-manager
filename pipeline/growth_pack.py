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

_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")
_FULLWIDTH_DIGITS = str.maketrans("０１２３４５６７８９", "0123456789")


def _ensure_channel(channel):
    if type(channel) is not str or channel not in _VALID_CHANNELS:
        raise ValueError("channel galat hai — sirf snap/ramtech/editing chalega")
    return channel


def _ensure_text(value, field, max_len, allow_newline=False):
    if type(value) is not str:
        raise ValueError(f"{field} string hona chahiye")
    if not value.strip():
        raise ValueError(f"{field} khaali nahi ho sakta")
    if len(value) > max_len:
        raise ValueError(f"{field} {max_len} akshar se zyada nahi ho sakta")
    if _CTRL_RE.search(value):
        raise ValueError(f"{field} mein control characters nahi ho sakte")
    if not allow_newline and "\n" in value:
        raise ValueError(f"{field} ek line mein hona chahiye")
    return value


def _ensure_clean_hash(value, field):
    if type(value) is not str or not value.strip():
        raise ValueError(f"{field} khaali nahi ho sakta")
    if len(value) > _MAX_KW_LEN:
        raise ValueError(f"{field} {_MAX_KW_LEN} akshar se zyada nahi ho sakta")
    if _CTRL_RE.search(value) or "\n" in value:
        raise ValueError(f"{field} mein control characters/CRLF nahi ho sakte")
    cleaned = value.lstrip("#").strip().replace(" ", "").replace("\t", "")
    if not cleaned:
        raise ValueError(f"{field} sirf hashtag nahi ho sakta")
    return cleaned


def _clean_keywords(keywords, topic, brand_name):
    raw = []
    if keywords is None:
        raw = [topic, brand_name, "hindi", "hinglish"]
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
    return cleaned[:_MAX_KW_TAGS]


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
    """segments: [{start_s,title}] -> description chapters (0:00 se shuru)."""
    if not segments:
        return []
    segs = sorted(segments, key=lambda s: s["start_s"])
    if segs[0]["start_s"] != 0:
        segs = [{"start_s": 0, "title": "Shuruaat"}] + segs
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
        loc_id = str(location_id)
    elif isinstance(location_id, str):
        if not location_id or not location_id.isdigit():
            raise ValueError("location_id sirf digit string honi chahiye")
        loc_id = location_id
    else:
        raise ValueError("location_id digit string ya positive int hona chahiye")

    loc_name = _ensure_text(location_name, "location_name", 100)
    return loc_id, loc_name


def _ensure_positive_id(value, field):
    if isinstance(value, int) and not isinstance(value, bool):
        if value <= 0:
            raise ValueError(f"{field} positive int hona chahiye")
        return str(value)
    if isinstance(value, str):
        if not value or not value.isdigit():
            raise ValueError(f"{field} sirf digit string honi chahiye")
        return value
    raise ValueError(f"{field} digit string ya positive int hona chahiye")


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

    titles = [hook_line[:95],
              f"{topic} — poori baat aasaan bhasha mein"[:95],
              f"{name}: {topic}"[:95]]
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

    return {"method": "POST", "url": f"https://graph.facebook.com/v21.0/{ig_id}/messages",
            "json": {"recipient": {"comment_id": cmt_id},
                     "message": {"text": msg}},
            "note": "ye private reply hai, comment ke jawab mein hi jayega"}
