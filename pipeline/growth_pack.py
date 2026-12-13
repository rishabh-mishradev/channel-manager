"""#26/#27 YT + IG growth checklist automation — code pack generator.

API connect hone par yahi pack seedha upload payload banega; tab tak
copy-paste pack. Niyam pakke:
- Auto-DM sirf comment ke jawab mein (private reply), cold DM kabhi nahi
- Location sirf wahi jo Rishabh de, nakli location nahi
- Number/rate sirf jo diye jayein, nakli daava nahi
- Funnel: Short -> long video -> playlist -> comment keyword
"""
from brand_bible import channel_brand

def _chapters(segments):
    """segments: [{start_s,title}] -> description chapters (0:00 se shuru)."""
    if not segments:
        return []
    segs = sorted(segments, key=lambda s: s["start_s"])
    if segs[0]["start_s"] != 0:
        segs = [{"start_s": 0, "title": "Shuruaat"}] + segs
    out = []
    for s in segs:
        m, sec = divmod(int(s["start_s"]), 60)
        out.append(f"{m}:{sec:02d} {s['title']}")
    return out

def youtube_pack(channel, topic, hook_line, segments=None, long_video_title=None,
                 playlist=None, keywords=None):
    b = channel_brand(channel)
    kw = keywords or [topic, b["name"], "hindi", "hinglish"]
    titles = [hook_line[:95],
              f"{topic} — poori baat aasaan bhasha mein"[:95],
              f"{b['name']}: {topic}"[:95]]
    chapters = _chapters(segments or [])
    funnel = (f"Poora video dekho: {long_video_title}" if long_video_title
              else "Channel par poora video jald — subscribe karke rakho")
    desc_lines = [hook_line, "", funnel]
    if playlist:
        desc_lines.append(f"Playlist: {playlist}")
    if chapters:
        desc_lines += ["", "Chapters:"] + chapters
    desc_lines += ["", b["cta"], "", " ".join("#" + k.replace(" ", "") for k in kw[:5])]
    pinned = (f"{b['cta']} — main khud jawab dunga. "
              f"{'Poora video upar description mein hai.' if long_video_title else 'Agla video kis topic par? Comment karo.'}")
    return {"platform": "youtube", "channel": channel, "titles": titles,
            "description": "\n".join(desc_lines), "tags": kw[:15],
            "chapters": chapters, "pinned_comment": pinned,
            "playlist": playlist, "funnel_next": long_video_title,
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

def instagram_pack(channel, topic, hook_line, location_id=None, location_name=None,
                   cover_text=None):
    b = channel_brand(channel)
    tiers = HASHTAG_TIERS[channel]
    tags = tiers["bade"] + tiers["beech"] + tiers["chhote"]
    keyword = b.get("comment_keyword")
    caption_lines = [hook_line, ""]
    if keyword:
        caption_lines.append(f"Comment mein {keyword} likho — main wahi se jawab bhejunga")
    else:
        caption_lines.append(b["cta"])
    caption_lines += ["", " ".join(tags)]
    return {"platform": "instagram", "channel": channel,
            "caption": "\n".join(caption_lines), "hashtags": tags,
            "cover_text": cover_text or hook_line[:40],
            "alt_text": f"{b['name']} reel: {topic}. {hook_line}",
            "location_id": location_id,
            "location_note": (f"location: {location_name}" if location_id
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
    if not keyword_seen:
        raise ValueError("keyword wala comment nahi — pehle comment jawab do")
    return {"method": "POST", "url": f"https://graph.facebook.com/v21.0/{ig_user_id}/messages",
            "json": {"recipient": {"comment_id": comment_id},
                     "message": {"text": text}},
            "note": "ye private reply hai, comment ke jawab mein hi jayega"}
