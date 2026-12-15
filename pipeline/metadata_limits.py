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
