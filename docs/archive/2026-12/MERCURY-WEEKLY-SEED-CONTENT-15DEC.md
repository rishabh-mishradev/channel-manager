# Mercury draft — WEEKLY-SEED-CONTENT — 15 Dec 2026

> Raw Mercury draft (low, ek-ek). Asal code apply NAHI. Apply lane asal code se verify karke, invented hissa reject karke jode.

Gap: Weekly queue seed post mein script/title khaali reh sakta hai, gate ruk sakta hai. Seed bante hi channel ke hisaab se script/title bharne ka draft, repeat nahi, FrameWala final naam.

---

**1) जड़ की वजह (सबूत से)**  
- `_WEEKLY_TARGETS` में सिर्फ counts हैं (snap: shayari 3/comedy 4/song_master 1; editing: reels 6; ramtech: reels 6) — कोई script/title टेम्पलेट नहीं।  
- `apply_weekly_plan` सीड जॉब बनाता है, पर `script`/`title` फील्ड खाली छोड़ देता है।  
- डाउनस्ट्रीम गेट (posting pipeline) को non-empty script/title चाहिए; खाली होने पर गेट रुक जाता है।  
- `_GOOD_STATUSES` में script/title की validation नहीं है — खाली सीड "valid" गिना जाता है और गेट पर अटकता है।  
- Song derivatives (["song_teaser_ig","song_long_yt"]) सिर्फ metadata हैं — script/title नहीं।

**2) कोड बदलाव का स्केच (असल नाम से)**  
नया private helper `_seed_script_title(channel, kind, index, week_key)` (pipeline/weekly_queue.py में):

```python
_SEED_TEMPLATES = {
    "snap": {
        "shayari": ["Shayari #{}", "Dil se #{}", "Mausam #{}"],
        "comedy": ["Comedy clip #{}", "Haso #{}", "Mazaak #{}"],
        "song_master": ["Song master teaser #{}", "Song long #{}"],
    },
    "editing": {"reels": ["FrameWala reels #{}", "Edit magic #{}"]},
    "ramtech": {"reels": ["RamTech reels #{}", "Tech tip #{}"]},
}

def _seed_script_title(channel, kind, index, week_key):
    pool = _SEED_TEMPLATES.get(channel, {}).get(kind)
    if not pool:
        return None, None
    title = pool[index % len(pool)].format(f"{week_key}-{index}")
    script = f"Script for {title}"
    return _clean_str(script), _clean_str(title)
```

`apply_weekly_plan` में हर सीड जॉब बनाते समय:  
```python
script, title = _seed_script_title(channel, kind, idx, week_key)
job["script"] = script
job["title"] = title
```
- `week_key` IST ISO week है (जैसे "2026-W51") — हफ्ते-दर-हफ्ते repeat नहीं।  
- FrameWala = internal key `"editing"` (final display naam)।

**3) टेस्ट लिस्ट**  
- `test_seed_script_title_nonempty`: हर channel/kind के सीड को non-empty script+title मिले।  
- `test_no_repeat_within_week`: एक ही week में एक ही channel/kind में कोई duplicate title न हो।  
- `test_deterministic`: same inputs → same output।  
- `test_sanitize`: control/bidi chars reject (`_clean_str` से)।  
- `test_apply_idempotent`: `apply_weekly_plan` दोबारा चलाने पर duplicate id न बने; script/title stable।  
- `test_gate_passes`: गेट खाली फील्ड से न रुके।  
- `test_posting_lock`: POSTING_ENABLED=false, POSTING_NOT_BEFORE=2026-12-17 पर भी script/title भरना जारी रहे।

**4) बिहेवियर बदलाव (ओनर को बताने लायक)**  
- सीड अब script/title के साथ बनेंगे — गेट नहीं रुकेगा।  
- Title/script ऑटो-जनरेटेड हैं; ओनर पोस्टिंग से पहले review/edit कर सकता है।  
- FrameWala (internal `"editing"`) final नाम है।  
- Posting अब भी locked है (POSTING_ENABLED=false, POSTING_NOT_BEFORE=2026-12-17) — script/title भरना सिर्फ गेट अनब्लॉक करता है, पोस्टिंग नहीं।

**5) NOT VERIFIED (सच्चा)**  
यह स्केच है, live pipeline पर test नहीं हुआ। `_seed_script_title` और `apply_weekly_plan` बदलाव को पूरे test suite से चलाना ज़रूरी है।
