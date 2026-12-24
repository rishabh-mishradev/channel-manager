# Mercury metadata-limits draft (15 Dec 2026)

## Gap (asal code se verify)
- `posting.yt_upload` title chup-chaap `title[:100]` kaat deta tha; probe: 150-akshar title + 6000 description + kul 1240 tag akshar dry-run payload mein nikal gaya, `<tag>`/khaali tag bhi.
- Instagram caption 2200 check tha, hashtag ginati (30) check nahi tha.
- Koi purana metadata/SEO-limit draft nahi tha — duplicate nahi, legacy archive nahi chhua.

## Mercury rounds (low, max 65536, ek-ek call)
- Round1 14,560 token: module+33 test apne pass. Chook pakdi: tags=None reject (posting mein allowed), tag control character nikal jata, IG provided hashtag `#b c`/`##d` clean mein, clean mein khaali entry, test mein `pipeline.` import.
- Corrected round 4,617 token REJECT: API hi badal diya (clean_* raise wale), invalid chup-chaap filter, Devanagari hashtag reject, description `<>` jaanch gayab, caption ke andar hashtag ginati gayab.
- Final neeche Muse splice hai (round1 dhaancha + chook sudhaar), jhootha Mercury-done nahi.

## Test (offline asal run)
- /tmp splice: 9/9 PASS — Devanagari valid, lamba title kaata nahi problem, desc/angle, tags None/budget/duplicate/control, type crash nahi, IG 2200/31 hashtag/bad-shape/duplicate.
- Asal pipeline apply NAHI kiya (batch15 chal raha hai).

## Apply-ready
Haan draft ke roop mein, shart: batch15 ke baad `pipeline/metadata_limits.py` + test splice, posting.py mein payload anchor se pehle validation jodna:
```python
meta = validate_youtube_metadata(title, description, tags)
if not meta["ok"]:
    return {"error": "; ".join(meta["problems"])}
title, description, tags = meta["clean"]["title"], meta["clean"]["description"], meta["clean"]["tags"]
# aur payload mein title[:100] hata kar sirf title
```
IG poster caption check ke saath `validate_instagram_metadata` jodna. growth_pack titles pehle se 95 par kat-te hain, woh generation-side hai, is draft ka scope nahi.
Seema: tag budget conservative ginati hai (quotes+separator), asal platform ginati se thoda sakht ho sakta hai; hashtag extraction punctuation par andaaza hai.

## Module draft
```python
"""YouTube/Instagram metadata limit jaanch — silent truncation kabhi nahi.

posting.yt_upload title chup-chaap [:100] kaat deta tha, description/tags
ki limit jaanch hi nahi thi. Ye module fail-closed hai: limit paar ya
galat shape = problems, ok=False, crash kabhi nahi.
"""
import re
import unicodedata

_HASHTAG_RE = re.compile(r"(?<!\w)#([^\s#]+)")


def _control(s, allow_newline=False):
    return any(unicodedata.category(ch) == "Cc" and not (allow_newline and ch == "\n")
               for ch in s)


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
        if _control(t):
            problems.append("title mein control character hai")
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
        if _control(description, allow_newline=True):
            problems.append("description mein newline ke alawa control character hai")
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
            if _control(s):
                problems.append(f"tag {i} mein control character hai"); bad = True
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
                if not s or any(c.isspace() for c in s) or "#" in s or _control(s):
                    problems.append(f"hashtag {i} galat shape ka hai"); continue
                provided.append(s.lower())
    extracted = _extract(caption) if isinstance(caption, str) else []
    all_tags = extracted + provided
    if len(all_tags) > 30:
        problems.append(f"hashtag kul 30 se zyada hain ({len(all_tags)})")
    seen = set()
    for h in all_tags:
        if h in seen:
            problems.append(f"duplicate hashtag #{h}")
        else:
            clean["hashtags"].append(h)
        seen.add(h)
    return {"ok": not problems, "problems": problems, "clean": clean}
```

## Test draft
```python
import unittest
from metadata_limits import validate_instagram_metadata, validate_youtube_metadata

class YT(unittest.TestCase):
    def test_valid_devanagari(self):
        r = validate_youtube_metadata("शायरी दिल से", "पहली line\nदूसरी", ["shayari", "hindi reel"])
        self.assertTrue(r["ok"], r)
    def test_title_long_no_truncate(self):
        r = validate_youtube_metadata("x" * 101, "", [])
        self.assertFalse(r["ok"]); self.assertEqual(len(r["clean"]["title"]), 101)
    def test_desc_long_angle(self):
        self.assertFalse(validate_youtube_metadata("ok", "d" * 5001, [])["ok"])
        self.assertFalse(validate_youtube_metadata("ok <b>", "d", [])["ok"])
        self.assertFalse(validate_youtube_metadata("ok", "a > b", [])["ok"])
    def test_tags_none_budget_dup_control(self):
        self.assertTrue(validate_youtube_metadata("ok", None, None)["ok"])
        self.assertFalse(validate_youtube_metadata("ok", "", ["t" * 60] * 20)["ok"])
        self.assertFalse(validate_youtube_metadata("ok", "", ["Reel", "reel"])["ok"])
        r = validate_youtube_metadata("ok", "", ["a\tb", "c\x00d", "  ", "sahi"])
        self.assertFalse(r["ok"]); self.assertEqual(r["clean"]["tags"], ["sahi"])
    def test_types_no_crash(self):
        for args in [(True, "", []), ("ok", 5, []), ("ok", "", "tag"), ("ok", "", [1])]:
            self.assertFalse(validate_youtube_metadata(*args)["ok"])

class IG(unittest.TestCase):
    def test_valid(self):
        r = validate_instagram_metadata("dil se #shayari #hindi", ["#reels"])
        self.assertTrue(r["ok"], r); self.assertEqual(len(r["clean"]["hashtags"]), 3)
    def test_caption_long_and_31(self):
        self.assertFalse(validate_instagram_metadata("c" * 2201)["ok"])
        self.assertFalse(validate_instagram_metadata(" ".join("#t%d" % i for i in range(31)))["ok"])
    def test_bad_shape_dup(self):
        r = validate_instagram_metadata("hi #a #A", ["#b c", "##d", ""])
        self.assertFalse(r["ok"]); self.assertEqual(r["clean"]["hashtags"], ["a"])
    def test_types_no_crash(self):
        self.assertFalse(validate_instagram_metadata(None)["ok"])
        self.assertFalse(validate_instagram_metadata("hi", "tag")["ok"])

if __name__ == "__main__":
    unittest.main()
```

Kuch post/deploy/push/network/secrets/migration nahi hua, posting taale band hain.
Agla gap: batch15 ke baad iska apply lane, ya agla untouched gap.
