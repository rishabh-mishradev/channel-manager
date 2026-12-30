"""Dynamic Prompt Engine — 10,000 static prompt list NAHI.

Har channel ka Brand Bible + modular blocks + pichhle 14 din ke analytics
+ 90 din anti-repeat. Groq/Gemini key env mein ho toh LLM se script/prompt
banta hai; key na ho toh local combinatorial engine chalta hai (nakli
quota/number kahin nahi — jo chala wahi likha jata hai).

Channel format niyam (audit 13 Dec 2026, sahi point):
- SnapBakchod: har line ki ekdum real-life photo, subject kuch bhi ho (painting/anime/cartoon BAN).
- RamTech: painting/generic slideshow BAN — asal software demo/screen-record, ya saaf concept demo label ke saath service/occupation/problem video (16 Dec 11:45).
- FrameWala: variety format har din alag; AI photo par asal edit filter se before/after chalega, nakli edit ka daava BAN (16 Dec 11:45).
"""
import copy
import hashlib
import itertools
import json
import math
import os
import random
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

try:
    import quality_recipes as _quality_recipes
except ImportError:  # pragma: no cover - package import
    _quality_recipes = None

_FALLBACK_BRAND_BIBLE = {
    "snap": {"vishay": "student/hostel/ghar ki relatable comedy, shayari, hafte mein ek lamba gaana; tech-demo ya editing-technique vishay kabhi nahi",
             "andaaz": "ek natural ladke ki awaaz, dost-jaisi Hinglish, setup ke baad ek ulta punchline; sales-pitch ya lecture andaaz kabhi nahi",
             "hook_tareeka": "pehle 2 second mein specific scene + hook line, pehli line chhoti; aakhir mein sawaal ya tag",
             "caption_style": "word-by-word glow caption ek jagah sthir, exact bole shabd, sahi spelling, shabd repeat nahi",
             "tone": "dil se, naram polite, relatable student-life bakchodi",
             "visual": "har line ki ekdum real-life photo — asal insaan/janwar/ped-paudhe/car/bus, painting/anime/cartoon BAN",
             "cta": "Follow karo, roz nayi reel",
             "forbidden": ["painting style", "anime/cartoon/illustration/CGI", "wahi photo baar-baar", "sar-sar background", "rough awaaz"]},
    "ramtech": {"vishay": "ek occupation ka ek unique tech problem aur uska system/demo hal; comedy/shayari ya editing-technique vishay kabhi nahi",
                "andaaz": "naram polite Hinglish explainer, dard pehle phir demo proof; bakchodi ya shayari andaaz kabhi nahi",
                "hook_tareeka": "pehle 2 second mein occupation + dard ya daam ka farak; brand intro opener kabhi nahi; aakhir mein ek shabd comment keyword",
                "caption_style": "pehli line dard/farak bade saaf shabdon mein, dusri line ek-shabd keyword CTA, mute par bhi samajh aaye",
                "tone": "professional, naram samjhane wali Hinglish",
                "visual": "ASAL software demo — screen recording, ya concept demo label ke saath service/occupation/problem samjhaya hua, painting BAN",
                "cta": "Comment DEMO",
                "forbidden": ["AI painting", "generic slideshow", "nakli number/rate"]},
    "editing": {"vishay": "har reel ek nayi editing technique/format, visual proof pehle; shayari/lyric ya tech-demo vishay kabhi nahi",
                "andaaz": "kam baat, zyada dikhawa — raw shot pehle, ek editing step, phir result; lambi bakbak kabhi nahi",
                "hook_tareeka": "pehle 2 second mein raw/before shot ya naya effect dikhe, sirf text hook kabhi nahi; aakhir mein apni photo bhejo CTA",
                "caption_style": "chhota exact caption editing step ke shabdon par, technique ka naam saaf, unnecessary sticker nahi",
                "tone": "visual proof pehle, baat baad mein",
                "visual": "har din alag format; AI photo par asal edit filter se before/after split-screen + settings card",
                "cta": "Comment EDIT",
                "forbidden": ["bina edit filter ke nakli before/after daava", "personal photo bina haan", "ek hi format baar-baar"]},
}

try:  # C30: pattern canonical secret_scrub se
    from secret_scrub import DYNAMIC_SECRET_PATTERNS as _SECRET_PATTERNS
except ImportError:
    from pipeline.secret_scrub import DYNAMIC_SECRET_PATTERNS as _SECRET_PATTERNS

_MAX_METRIC = 1_000_000_000
_MAX_BODY = 1024 * 1024
_MAX_HISTORY = 100_000
_MAX_ANALYTICS = 100_000

_ZERO_WIDTH_CHARS = {0x200B, 0x200C, 0x200D, 0xFEFF}
_BIDI_CONTROLS = {0x202A, 0x202B, 0x202C, 0x202D, 0x202E,
                  0x2066, 0x2067, 0x2068, 0x2069}


def _canonicalize(text):
    """NFKC normalize + strip zero-width and bidi controls."""
    if not isinstance(text, str):
        return text
    text = unicodedata.normalize("NFKC", text)
    return "".join(
        ch for ch in text
        if ord(ch) not in _ZERO_WIDTH_CHARS and ord(ch) not in _BIDI_CONTROLS
    )


def _hash(text):
    """Canonical hash for dedupe: NFKC + zero-width/bidi strip + strip + lower + sha256[:16]."""
    if not isinstance(text, str):
        raise TypeError("text string hona chahiye")
    text = _canonicalize(text).strip().lower()
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


try:  # C30: ek canonical scrub (secret_scrub)
    from secret_scrub import scrub_secrets as _scrub_secrets
except ImportError:
    from pipeline.secret_scrub import scrub_secrets as _scrub_secrets


def _clean_control(text):
    return "".join(" " if ord(ch) < 32 or ord(ch) == 127 else ch for ch in text)


def _validate_channel(channel):
    if not isinstance(channel, str) or not channel.strip():
        raise ValueError(f"channel galat: {channel!r}")
    channel = channel.strip().lower()
    if channel not in BRAND_BIBLE or channel not in BLOCKS:
        raise ValueError(f"channel galat: {channel}")
    return channel


def _validate_topic(topic):
    if not isinstance(topic, str):
        raise TypeError("topic string hona chahiye")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in topic):
        raise ValueError("topic control characters nahi ho sakte")
    topic = topic.strip()
    if not topic:
        raise ValueError("topic blank hai")
    if len(topic) > 500:
        raise ValueError("topic 500 chars se bada hai")
    return topic


def _validate_seed(seed):
    if seed is None:
        return None
    if isinstance(seed, bool):
        raise TypeError("seed bool nahi ho sakta")
    if not isinstance(seed, (str, int)):
        raise TypeError("seed string ya integer hona chahiye")
    if isinstance(seed, int) and abs(seed) > 2 ** 63:
        raise ValueError("seed bahut bada hai")
    if isinstance(seed, str) and len(seed) > 10000:
        raise ValueError("seed string bahut lambi hai")
    return seed


def _normalize_history(history):
    if history is None:
        return []
    if not isinstance(history, list):
        raise TypeError("history list hona chahiye")
    result = [h for h in history if isinstance(h, str)]
    if len(result) > _MAX_HISTORY:
        result = result[-_MAX_HISTORY:]
    return result


def _validate_hook(hook):
    if hook is None:
        return None, None
    if isinstance(hook, str):
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in hook):
            raise ValueError("hook_line control characters nahi ho sakte")
        line = hook.strip()
        if not line:
            raise ValueError("hook_line blank hai")
        if len(line) > 500:
            raise ValueError("hook_line 500 chars se lambi hai")
        return line, None
    if isinstance(hook, dict):
        line = hook.get("hook_line")
        hid = hook.get("hook_id")
        if line is not None:
            if not isinstance(line, str):
                raise TypeError("hook_line string hona chahiye")
            if any(ord(ch) < 32 or ord(ch) == 127 for ch in line):
                raise ValueError("hook_line control characters nahi ho sakte")
            line = line.strip()
            if not line:
                raise ValueError("hook_line blank hai")
            if len(line) > 500:
                raise ValueError("hook_line 500 chars se lambi hai")
        if hid is not None:
            if not isinstance(hid, str):
                raise TypeError("hook_id string hona chahiye")
            hid = _clean_control(hid).strip()
            if not hid:
                raise ValueError("hook_id blank hai")
            if len(hid) > 200:
                raise ValueError("hook_id 200 chars se lambi hai")
        return line, hid
    raise TypeError("hook dict ya string hona chahiye")


def _metric(value, name):
    if isinstance(value, bool):
        raise TypeError(f"{name} bool nahi ho sakta")
    if isinstance(value, str):
        value = value.strip()
        if not value:
            raise ValueError(f"{name} empty number hai")
        if "_" in value:
            raise ValueError(f"{name} underscore nahi ho sakta")
        try:
            value = float(value)
        except ValueError:
            raise ValueError(f"{name} number nahi hai")
    if isinstance(value, (int, float)):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            raise ValueError(f"{name} NaN/inf nahi ho sakta")
        if value < 0:
            return 0.0
        return min(float(value), float(_MAX_METRIC))
    raise TypeError(f"{name} numeric hona chahiye")


def _sanitize_title(title):
    if not isinstance(title, str):
        return ""
    title = _clean_control(title).strip()
    title = _scrub_secrets(title)
    return title[:512]


def _safe_analytics(analytics):
    if analytics is None:
        return []
    if not isinstance(analytics, list):
        raise TypeError("analytics list hona chahiye")
    out = []
    for row in analytics:
        if not isinstance(row, dict):
            continue
        try:
            if row.get("views") is None:
                continue
            views = _metric(row.get("views"), "views")
            # Null metric kabhi 0 nahi — missing = None bacha rahe.
            shares = _metric(row["shares"], "shares") if row.get("shares") is not None else None
            saves = _metric(row["saves"], "saves") if row.get("saves") is not None else None
            comments = _metric(row["comments"], "comments") if row.get("comments") is not None else None
        except (TypeError, ValueError):
            continue
        dur = row.get("duration_seconds")
        dur = dur if isinstance(dur, (int, float)) \
            and not isinstance(dur, bool) and math.isfinite(dur) \
            and 0 <= dur <= 315_360_000 else None
        labels = {}
        for key in ("hook", "format", "cta"):
            raw = row.get(key) or row.get(key + "_type")
            labels[key] = _scrub_secrets(_clean_control(raw)).strip()[:80] \
                if isinstance(raw, str) and raw.strip() else None
        out.append({"views": views, "shares": shares, "saves": saves,
                    "comments": comments, "duration_seconds": dur,
                    "hook": labels["hook"], "format": labels["format"],
                    "cta": labels["cta"],
                    "title": _sanitize_title(row.get("title"))})
        if len(out) >= _MAX_ANALYTICS:
            break
    return out


def _build_brand_bible():
    """Brand Bible load: koi bhi malformed cheez ho toh fallback bible."""
    try:
        from brand_bible import load_bible as _load_bible
        raw = _load_bible()
        channels = raw.get("channels") if isinstance(raw, dict) else None
        if not isinstance(channels, dict):
            return copy.deepcopy(_FALLBACK_BRAND_BIBLE)
        result = {}
        for cname, cdata in channels.items():
            if not isinstance(cname, str) or not isinstance(cdata, dict):
                continue
            tone = cdata.get("tone")
            visual = cdata.get("visual")
            cta = cdata.get("cta")
            forbidden = cdata.get("forbidden")
            if not all(isinstance(x, str) and x.strip() for x in (tone, visual, cta)):
                continue
            if any(ord(ch) < 32 or ord(ch) == 127
                   for x in (tone, visual, cta) for ch in x):
                continue
            if any(len(x) > 2000 for x in (tone, visual, cta)):
                continue
            if any(_scrub_secrets(x) != x for x in (tone, visual, cta)):
                continue
            if not isinstance(forbidden, list):
                continue
            if not all(isinstance(x, str) and x.strip() for x in forbidden):
                continue
            if any(ord(ch) < 32 or ord(ch) == 127
                   for x in forbidden for ch in x):
                continue
            if any(len(x) > 500 for x in forbidden):
                continue
            if any(_scrub_secrets(x) != x for x in forbidden):
                continue
            entry = {"tone": tone, "visual": visual, "cta": cta,
                     "forbidden": list(forbidden)}
            for _k in ("vishay", "andaaz", "hook_tareeka",
                       "caption_style"):
                _v = cdata.get(_k)
                if (isinstance(_v, str) and _v.strip()
                        and len(_v) <= 500
                        and _scrub_secrets(_v) == _v
                        and not any(ord(c) < 32 or ord(c) == 127
                                    for c in _v)):
                    entry[_k] = _v
            result[cname] = entry
        return result or copy.deepcopy(_FALLBACK_BRAND_BIBLE)
    except Exception:
        return copy.deepcopy(_FALLBACK_BRAND_BIBLE)


BRAND_BIBLE = _build_brand_bible()

BLOCKS = {
    "snap": {"hook": ["Specific scene pehli line mein, punchline baad mein",
                      "Sawaal se shuruaat, jawab ulta",
                      "Ulta sach pehle 2 second mein",
                      "Ek shabd par rukna, phir scene",
                      "Sabke saath hua pal, naam lekar",
                      "Setup seedha, aakhir mein palatvaar"],
             "mood": ["hostel raat ka khana", "exam se pehle wali raat",
                      "ghar par mummy ki daant", "dost ki udhaari",
                      "baarish mein bheega safar", "college canteen ki bheed",
                      "phone ki battery 1 percent", "subah ki alarm snooze"],
             "camera": ["character bolta-hilta, haath ke ishaare",
                        "chehre par expression badalta close shot",
                        "do doston ki asal baatcheet wala shot",
                        "ek-take rant, camera ki taraf seedha",
                        "scene ke beech se shuru, peeche ki kahani baad mein"]},
    "ramtech": {"hook": ["Occupation ka dard pehli line mein",
                         "Pehle-baad ka farak number ke saath",
                         "Ek tap mein kaam, dikha kar",
                         "Galti jo roz paisa khaati hai",
                         "Customer phone par dhoondhta hai, aap gayab",
                         "Daam ka sach, checklist ke saath"],
                "mood": ["cafe ka order rush", "hotel booking ki parchi",
                         "lab report ki deri", "dukaan ka udhaar hisaab",
                         "clinic ki appointment bheed", "garage ki job card khoj",
                         "salon ki waiting line", "kirana ka stock andaza"],
                "camera": ["screen par tap-scroll, result badalta dikhe",
                           "counter par owner-customer asal baatcheet",
                           "phone screen se dukaan tak ek shot",
                           "parchi se system tak before/after",
                           "customer ki nazar se pehla kadam"]},
    "editing": {"hook": ["Raw shot pehle, farak dusre second mein",
                         "Ek setting, poora rang badla",
                         "3 galtiyan jo photo pheeka karti hain",
                         "Beat par cut, effect taal par",
                         "Pheeka frame, phir hero shot",
                         "Slider ghuma, farak khud dekho"],
                "mood": ["wedding ka hero pal", "portrait natural roshni",
                         "shaam ki golden roshni", "function ki bheed energy",
                         "baarish ki boondein close-up", "purani gali ka rang",
                         "khet ki subah dhundh", "raat ke bazaar ki roshni"],
                "camera": ["split-screen slider wipe",
                           "beat cut + speed ramp",
                           "colour pop isolation reveal",
                           "settings overlay ke saath step reveal",
                           "raw se graded tak ek continuous transition"]},
}


def _validate_blocks(channel):
    blocks = BLOCKS.get(channel)
    if not isinstance(blocks, dict) or not blocks:
        raise ValueError(f"BLOCKS[{channel!r}] empty ya malformed hai")
    for key, values in blocks.items():
        if not isinstance(values, list) or not values:
            raise ValueError(f"BLOCKS[{channel!r}][{key!r}] empty hai")
        if not all(isinstance(v, str) and v.strip() for v in values):
            raise ValueError(f"BLOCKS[{channel!r}][{key!r}] invalid values")
    return blocks


def _style_segment(style):
    """Job ke style-profile fields -> prompt hissa (30 Dec wiring).

    Pehle style family/tareeka/caption job par chipke rehte the,
    generation padhta hi nahi tha. Ab prompt mein asal mein jate
    hain; banned style wala field yahan bhi rukta hai (doosri
    parat, JSON drift se bachaav)."""
    if not isinstance(style, dict):
        return ""
    parts = []
    for key, label, cap in (
            ("style_family", "Style family", 80),
            ("style_family_tareeka", "Family tareeka", 300),
            ("style_template_rules", "Template niyam", 300),
            ("style_caption_tareeka", "Caption tareeka", 200)):
        val = style.get(key)
        if not isinstance(val, str) or not val.strip():
            continue
        val = _scrub_secrets(_clean_control(val)).strip()[:cap]
        low = val.lower()
        if any(w in low for w in ("cartoon", "anime", "painting",
                                  "illustration")) and not any(
                n in low for n in ("kabhi nahi", "ban", "band",
                                   "not ", "no ")):
            continue
        parts.append(f"{label}: {val}")
    return (" " + ". ".join(parts) + ".") if parts else ""


def _make_prompt(channel, topic, combo, hook_line, b, kind=None,
                 style=None):
    # Pehchan prompt ki pehli satar hai (30 Dec): vishay/andaaz/
    # hook/caption brand_bible se, taaki LLM ko pata ho ye kis
    # channel ki reel hai aur dusre channel ki pehchan na ghuse.
    hook_part = (f"Hook line (pehli line yahi andaaz): {hook_line}. "
                 if hook_line else f"Hook andaaz: {combo['hook']}. ")
    base = (f"[{channel}] Topic: {topic}. "
            f"Vishay pehchan: {b.get('vishay', b['tone'])}. "
            f"Bolne ka andaaz: {b.get('andaaz', b['tone'])}. "
            f"{hook_part}"
            f"Hook niyam: {b.get('hook_tareeka', 'pehle 2 second mein hook')}. "
            f"Scene: {combo['mood']}. Camera/motion: {combo['camera']}. "
            f"Visual niyam: {b['visual']}. "
            f"Caption style: {b.get('caption_style', 'exact bole shabd')}. "
            f"CTA: {b['cta']}. BAN: {', '.join(b['forbidden'])}.")
    if _quality_recipes is not None:
        base += " Recipe: " + _quality_recipes.script_brief(channel, kind) + "."
    base += _style_segment(style)
    return base


def _history_contains(hist, h):
    h_norm = h.strip().lower()
    return any(item.strip().lower() == h_norm for item in hist)


_MAX_PROMPT_CHARS = 4000
_MAX_RESEARCH_CHARS = 1200
_MIN_PROOF_VIDEOS = 100


def _learn_from_proofs(analytics, min_videos=_MIN_PROOF_VIDEOS):
    """Asal videos ke saboot se technique — copy nahi, daava saboot bina nahi.

    min_videos (default 100) se kam valid-views rows par ready=False,
    koi pattern/CTA/duration daava nahi. Kaafi data par top-quartile
    (views se) mein sabse aam hook/format/CTA label + duration range,
    har daave ke saath evidence count; jo field data mein nahi woh
    None/khaali — invented kabhi nahi.
    """
    if isinstance(min_videos, bool) or not isinstance(min_videos, int) \
            or min_videos < 1:
        raise ValueError("min_videos positive int hona chahiye")
    try:
        rows = _safe_analytics(analytics)
    except (TypeError, ValueError):
        rows = []
    n = len(rows)
    base = {"ready": False, "n": n, "min_videos": min_videos,
            "hook_patterns": [], "best_cta": None,
            "best_duration_range": None, "confidence": "low",
            "claim_allowed": False, "technique_only": True,
            "publishing_permission": False}
    if n < min_videos:
        base["note"] = "saboot kam hai — technique daava nahi"
        return base
    ranked = sorted(rows, key=lambda r: r["views"], reverse=True)
    top = ranked[:max(1, n // 4)]

    def _common(key):
        counts = {}
        for r in top:
            if r.get(key):
                counts[r[key]] = counts.get(r[key], 0) + 1
        if not counts:
            return None, 0
        label, count = max(sorted(counts.items()), key=lambda kv: kv[1])
        return label, count

    hook_label, hook_n = _common("hook")
    format_label, format_n = _common("format")
    cta_label, cta_n = _common("cta")
    patterns = []
    if hook_label:
        patterns.append({"kind": "hook", "label": hook_label,
                         "evidence_top": hook_n, "top_n": len(top)})
    if format_label:
        patterns.append({"kind": "format", "label": format_label,
                         "evidence_top": format_n, "top_n": len(top)})
    durations = [r["duration_seconds"] for r in top
                 if r.get("duration_seconds") is not None]
    base.update({
        "ready": True, "top_n": len(top), "hook_patterns": patterns,
        "best_cta": ({"label": cta_label, "evidence_top": cta_n,
                      "top_n": len(top)} if cta_label else None),
        "best_duration_range": ((min(durations), max(durations))
                                if durations else None),
        "duration_evidence_n": len(durations),
        "confidence": "ok" if patterns or cta_label or durations else "low",
        "claim_allowed": bool(patterns or cta_label or durations),
        "note": "top-quartile technique, copy nahi"})
    return base


def _research_segment(research):
    """build_research_digest() output -> capped, scrubbed prompt hissa.

    Sirf topics/technique-sanket/notes; competitor title yahan bhi
    nahi aata. Galat shape = khaali (research optional hai)."""
    if not isinstance(research, dict):
        return ""
    parts = []

    def _texts(key, cap_items, cap_chars):
        vals = research.get(key)
        if not isinstance(vals, (list, tuple)):
            return []
        out = []
        for v in vals[:cap_items]:
            if isinstance(v, str) and v.strip():
                out.append(_scrub_secrets(_clean_control(v)).strip()
                           [:cap_chars])
        return [v for v in out if v]

    topics = _texts("topics", 5, 120)
    if topics:
        parts.append("Trending topics: " + "; ".join(topics))
    techs = research.get("competitor_techniques")
    if isinstance(techs, (list, tuple)) and techs:
        hints = []
        for t in techs[:5]:
            if not isinstance(t, dict):
                continue
            bits = []
            if t.get("hook_has_question"):
                bits.append("sawaal-hook")
            if t.get("hook_has_number"):
                bits.append("number-hook")
            for key in ("title_length_bucket", "duration_bucket"):
                v = t.get(key)
                if v in ("short", "medium", "long"):
                    bits.append(key.split("_")[0] + "=" + v)
            if bits:
                hints.append(",".join(bits))
        if hints:
            parts.append("Competitor technique (copy nahi, sirf andaaz): "
                         + "; ".join(hints))
    notes = _texts("saved_notes", 3, 120)
    if notes:
        parts.append("Saved notes: " + "; ".join(notes))
    # Analysis/learning loop: post ke baad ke directives prompt tak.
    directives = _texts("directives", 4, 160)
    if directives:
        parts.append("Seekh (pichhle posts se): "
                     + "; ".join(directives))
    if not parts:
        return ""
    return (" Research: " + ". ".join(parts) + ".")[:_MAX_RESEARCH_CHARS]


def _full_segment(research, learnings):
    segment = _research_segment(research)
    if learnings.get("claim_allowed"):
        bits = [p["kind"] + "=" + p["label"]
                for p in learnings["hook_patterns"]]
        if learnings["best_cta"]:
            bits.append("cta=" + learnings["best_cta"]["label"])
        if learnings["best_duration_range"]:
            lo, hi = learnings["best_duration_range"]
            bits.append(f"duration={lo:g}-{hi:g}s")
        segment += (" Saboot technique (n=%d, copy nahi): %s."
                    % (learnings["n"], "; ".join(bits)))[:600]
    return _scrub_secrets(segment)


def _append_capped(prompt, segment):
    """Prompt cap: brand/visual niyam kabhi na kate, research kate."""
    if not segment:
        return prompt
    room = _MAX_PROMPT_CHARS - len(prompt)
    if room <= 0:
        return prompt
    return prompt + segment[:room]


def local_generate(channel, topic, analytics=None, history=None, seed=None,
                   hook=None, research=None, kind=None, style=None):
    """hook: hook_rotation.next_hook() ka nateeja (dict) ya hook_line
    string. Hook prompt + hash dono mein jata hai — rotation badla toh
    prompt bhi asal mein badla, sirf naam ka hook nahi (14 Dec fix:
    pehle hook rotation nightly prompt se juda hi nahi tha aur seed
    topic+channel pakka hone se har raat wahi combo/hash banta tha)."""
    channel = _validate_channel(channel)
    topic = _validate_topic(topic)
    topic = _scrub_secrets(topic)
    seed = _validate_seed(seed)
    hist = _normalize_history(history)
    ana = _safe_analytics(analytics)
    hook_line, hook_id = _validate_hook(hook)
    if hook_line:
        hook_line = _scrub_secrets(hook_line)
    if hook_id:
        hook_id = _scrub_secrets(hook_id)

    _validate_blocks(channel)

    rng = random.Random(seed if seed is not None else _hash(topic + channel))
    b, blocks = BRAND_BIBLE[channel], BLOCKS[channel]
    combo = {k: rng.choice(v) for k, v in blocks.items()}
    prompt = _make_prompt(channel, topic, combo, hook_line, b, kind=kind, style=style)
    # Research loop band: digest + 100-video saboot technique prompt
    # tak, dono capped/scrubbed; saboot kam ho toh koi daava nahi.
    learnings = _learn_from_proofs(ana)
    segment = _full_segment(research, learnings)
    prompt = _append_capped(prompt, segment)
    h = _hash(prompt)
    repeat = _history_contains(hist, h)
    out = {"channel": channel, "topic": topic, "prompt": prompt, "hash": h,
           "repeat_90d": repeat, "source": "local-dynamic-engine",
           "combo": combo,
           "analytics_note": analytics_weight(ana),
           "learnings": learnings,
           "research_used": bool(_research_segment(research)),
           "visual_rule": b["visual"], "forbidden": list(b["forbidden"])}
    if hook_line:
        out["hook_line"] = hook_line
    if hook_id:
        out["hook_id"] = hook_id
    return out


def analytics_weight(analytics):
    """Pichhle 14 din: winner format ko zyada wazan, flop ko kam."""
    try:
        analytics = _safe_analytics(analytics)
    except (TypeError, ValueError):
        analytics = []
    if not analytics:
        return "analytics abhi nahi — pehle hafte ka data aate hi seekhega"
    # Null shares/saves 0 nahi: ranking views se, tie par sirf jaane
    # hue shares/saves. Kam data (n<6) par winner daava nahi.
    best = max(analytics, key=lambda a: (
        a["views"], (a["shares"] or 0) + (a["saves"] or 0)
        if a["shares"] is not None or a["saves"] is not None else -1))
    title = _scrub_secrets(str(best.get("title") or "?"))
    if len(analytics) < 6:
        return (f"provisional (n={len(analytics)}, daava nahi): {title} "
                f"({best['views']:g} views)")
    return f"winner DNA: {title} ({best['views']:g} views) — usi hook andaaz par naya angle"


class _AuthSafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Cross-host redirect block — Authorization/key leak nahi hoga."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old = urllib.parse.urlparse(req.full_url)
        new = urllib.parse.urlparse(newurl)
        if (old.scheme, old.netloc) != (new.scheme, new.netloc):
            raise urllib.error.HTTPError(
                newurl, code,
                f"cross-host redirect blocked: {old.netloc} -> {new.netloc}",
                headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_AuthSafeRedirectHandler())


def _urlopen(req, timeout=60):
    """Module-level helper so tests can monkeypatch."""
    return _OPENER.open(req, timeout=timeout)


def _read_capped(response, cap=_MAX_BODY):
    raw = response.read(cap + 1)
    if len(raw) > cap:
        raise RuntimeError("LLM response 1MB se bada hai")
    return raw


def _json_dict(raw):
    try:
        data = json.loads(raw)
    except Exception as e:
        raise RuntimeError(f"LLM ne galat JSON diya: {_scrub_secrets(str(e))}")
    if not isinstance(data, dict):
        raise RuntimeError("LLM response dict nahi hai")
    return data


_GEMINI_MODEL_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_OPENAI_LIKE_MODEL_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")


def _resolve_model(env_name, default, pattern, label):
    raw = os.environ.get(env_name)
    if raw is None:
        return default
    model = raw.strip()
    if not model:
        return default
    if not pattern.match(model):
        raise ValueError(f"{label} invalid: {model!r}")
    return model


def _env_value(name):
    val = os.environ.get(name, "")
    if not isinstance(val, str):
        return ""
    if "\r" in val or "\n" in val:
        return ""
    return val.strip()


def _openai_chat(url, key, model, prompt):
    _resolve_model("", model, _OPENAI_LIKE_MODEL_RE, "model")
    body = json.dumps(
        {"model": model, "messages": [{"role": "user", "content": prompt}]}
    ).encode()
    req = urllib.request.Request(
        url, data=body,
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {key}"})
    with _urlopen(req, timeout=60) as r:
        data = _json_dict(_read_capped(r))
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise RuntimeError("LLM response mein choices nahi")
    msg = choices[0]
    if not isinstance(msg, dict):
        raise RuntimeError("LLM choice dict nahi hai")
    message = msg.get("message")
    if not isinstance(message, dict):
        raise RuntimeError("LLM message dict nahi hai")
    content = message.get("content")
    if isinstance(content, str):
        text = content
    elif isinstance(content, list):
        texts = []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text":
                t = part.get("text")
                if isinstance(t, str):
                    texts.append(t)
        text = "\n".join(texts) if texts else None
    else:
        text = None
    if not isinstance(text, str):
        raise RuntimeError("LLM content string nahi hai")
    return text


def _gemini_generate(prompt, model_override=None):
    # B27: gemini-hard model argument se, env global nahi badalta.
    model = model_override or _resolve_model(
        "GEMINI_MODEL", "gemini-3.5-flash-lite",
        _GEMINI_MODEL_RE, "GEMINI_MODEL")
    key = _env_value("GEMINI_API_KEY")
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
           f"{model}:generateContent")
    body = json.dumps(
        {"contents": [{"parts": [{"text": prompt}]}]}
    ).encode()
    req = urllib.request.Request(
        url, data=body,
        headers={"Content-Type": "application/json",
                 "x-goog-api-key": key})
    with _urlopen(req, timeout=60) as r:
        data = _json_dict(_read_capped(r))
    candidates = data.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise RuntimeError("Gemini response mein candidates nahi")
    candidate = candidates[0]
    if not isinstance(candidate, dict):
        raise RuntimeError("Gemini candidate dict nahi hai")
    content = candidate.get("content")
    if not isinstance(content, dict):
        raise RuntimeError("Gemini content dict nahi hai")
    parts = content.get("parts")
    if not isinstance(parts, list) or not parts:
        raise RuntimeError("Gemini response mein text nahi")
    texts = []
    for part in parts:
        if not isinstance(part, dict):
            continue
        text = part.get("text")
        if isinstance(text, str) and text.strip():
            texts.append(text)
    if not texts:
        raise RuntimeError("Gemini response mein text nahi")
    return "\n".join(texts)



# 18 Dec latest text chain: Gemini primary, Groq hadd ke saath,
# NVIDIA fallback, Gemini 3.8 sirf mushkil sawal.
TEXT_CHAIN = ("gemini", "groq", "nvidia", "gemini-hard")
GROQ_RPM_CAP = 10
GROQ_DAY_CAP = 100
GROQ_TOKEN_PER_MIN = 8000
_GROQ_CALLS = []


def estimate_tokens(text):
    return max(1, (len(str(text or "")) + 3) // 4)


def chunk_prompt(prompt, max_tokens=7000):
    """Lambi script token-hadd ke tukdon mein, shabd na kate."""
    text = str(prompt or "")
    limit = max(100, int(max_tokens)) * 4
    if len(text) <= limit:
        return [text] if text else []
    chunks, cur = [], ""
    for word in text.split(" "):
        piece = word if not cur else cur + " " + word
        if len(piece) > limit and cur:
            chunks.append(cur + " ")
            cur = word
        else:
            cur = piece
    if cur:
        chunks.append(cur)
    return chunks


def _groq_allow(now=None):
    import time as _t
    now = _t.time() if now is None else now
    recent = [t for t in _GROQ_CALLS if now - t < 60]
    day = [t for t in _GROQ_CALLS if now - t < 86400]
    return len(recent) < GROQ_RPM_CAP and len(day) < GROQ_DAY_CAP


def _groq_record(now=None):
    import time as _t
    _GROQ_CALLS.append(_t.time() if now is None else now)

def _llm(prompt):
    """Chotu ka dimaag: Gemini -> Groq (tukde+hadd) -> NVIDIA -> Gemini 3.8 (18 Dec).
    Ek fail ho toh agla; key env se, code mein kabhi nahi. Madhav ki
    keys alag hain — yahan sirf channel-manager wali keys aati hain."""
    if not isinstance(prompt, str):
        raise TypeError("prompt string hona chahiye")
    if not prompt.strip():
        raise ValueError("prompt blank hai")
    if len(prompt) > 20000:
        raise ValueError("prompt 20000 chars se bada hai")
    prompt = _scrub_secrets(prompt)

    errors = []
    gem_key = _env_value("GEMINI_API_KEY")
    if gem_key:
        try:
            return "gemini", _gemini_generate(prompt)
        except Exception as e:
            errors.append("gemini: " + _scrub_secrets(str(e)))

    groq_key = _env_value("GROQ_API_KEY")
    # B28: lamba prompt tukdon mein alag chat = joda jawab kabhi
    # nahi. Ek call mein na aaye toh Groq chhodo, agla route.
    _chunks = chunk_prompt(prompt, max_tokens=7000)
    if groq_key and len(_chunks) > 1:
        errors.append("groq: prompt lamba hai, tukde-jod band — "
                      "agla route")
        groq_key = None
    _groq_shared_ok = True
    if groq_key:
        try:
            import provider_quota as _pq16a
            _groq_shared_ok = _pq16a.shared_call_allow(
                "groq", GROQ_DAY_CAP)
        except Exception:
            _groq_shared_ok = True
    if groq_key and _groq_allow() and _groq_shared_ok:
        try:
            model = _resolve_model("GROQ_MODEL", "openai/gpt-oss-120b",
                                   _OPENAI_LIKE_MODEL_RE, "GROQ_MODEL")
            _groq_record()
            try:
                import provider_quota as _pq16
                _pq16.shared_call_record("groq")
            except Exception:
                pass  # C49:OPTIONAL-IMPORT
            return "groq", _openai_chat(
                "https://api.groq.com/openai/v1/chat/completions",
                groq_key, model, _chunks[0])
        except Exception as e:
            errors.append("groq: " + _scrub_secrets(str(e)))
    elif groq_key:
        errors.append("groq: hadd khatm (10/min, 100/day ya "
                      "text+whisper kul cap)")

    nv_key = _env_value("NVIDIA_API_KEY")
    if nv_key:
        try:
            model = _resolve_model("NVIDIA_MODEL",
                                   "nvidia/nemotron-3-super-120b-a12b",
                                   _OPENAI_LIKE_MODEL_RE, "NVIDIA_MODEL")
            return "nvidia-nemotron", _openai_chat(
                "https://integrate.api.nvidia.com/v1/chat/completions",
                nv_key, model, prompt)
        except Exception as e:
            errors.append("nvidia: " + _scrub_secrets(str(e)))

    if gem_key:
        try:
            return "gemini-hard", _gemini_generate(
                prompt, model_override="gemini-3.8-flash")
        except Exception as e:
            errors.append("gemini-hard: " + _scrub_secrets(str(e)))

    raise RuntimeError("koi LLM key kaam nahi ki: "
                       + ("; ".join(errors)
                          or "GROQ/GEMINI/NVIDIA key env mein nahi"))


def _validate_llm_script(script, channel, kind=None):
    """LLM script validate karo. Returns (valid, reason).

    Run #81 jad: generate() ko kind milta hi nahi tha, prompt
    'Hinglish script do' bolta tha, LLM Roman shayari deta tha
    aur script_lines crash karke poori snap reel rok deta tha.
    Shayari ki script Devanagari hi chalegi (pronunciation gate)
    — ye jaanch yahin hai taaki correction retry yahin ho."""
    if not isinstance(script, str) or not script.strip():
        return False, "empty script"
    if len(script) > 20000:
        return False, "script bahut lamba hai"
    forbidden = BRAND_BIBLE.get(channel, {}).get("forbidden", [])
    script_lower = _canonicalize(script).lower()
    for word in forbidden:
        w = _canonicalize(word).lower()
        if w and w in script_lower:
            return False, f"forbidden content: {word}"
    if kind == "shayari":
        lines = [ln.strip(" -*#`") for ln in script.splitlines()
                 if ln.strip(" -*#`")]
        deva = [ln for ln in lines
                if any("\u0900" <= c <= "\u097f" for c in ln)]
        if len(deva) < 3:
            return False, ("roman-shayari: Devanagari line "
                           f"{len(deva)} mili, 3 chahiye")
        return True, ""
    # Pehchan gate (30 Dec): hook pehli line mein, channel ka CTA
    # aakhir mein, dusre channel ki pehchan ghusi ho toh rok.
    # Wajah correction-retry prompt mein jati hai.
    if _quality_recipes is not None:
        ok, reasons = _quality_recipes.script_identity_check(
            channel, kind, script)
        if not ok:
            return False, "; ".join(reasons)
    return True, ""


def _find_unseen_combo(channel, topic, history, hook_line, segment="",
                       kind=None, style=None):
    """Deterministically find a combo whose hash is not in history."""
    try:
        blocks = BLOCKS[channel]
    except KeyError:
        return None
    keys = list(blocks.keys())
    if not keys:
        return None
    b = BRAND_BIBLE.get(channel, {})
    for values in itertools.product(*[blocks[k] for k in keys]):
        combo = dict(zip(keys, values))
        prompt = _append_capped(
            _make_prompt(channel, topic, combo, hook_line, b, kind=kind, style=style),
            segment)
        h = _hash(prompt)
        if not _history_contains(history, h):
            return combo, prompt, h
    return None


def generate(channel, topic, analytics=None, history=None, seed=None,
             use_llm=True, hook=None, max_attempts=40, research=None,
             kind=None, style=None):
    """Dedupe asal mein: hash history mein ho toh seed badal-badal kar
    naya combo dhoondho (LLM call se PEHLE, quota ek hi baar jale).
    Pehle repeat par wahi prompt warning ke saath wapas jata tha aur
    nightly use phir bhi bhej deta tha. Saare combo khatm ho jayein
    tabhi repeat_90d=True + warning milega — woh sach hai, chhupa nahi."""
    if not isinstance(use_llm, bool):
        raise TypeError("use_llm strict bool hona chahiye")

    if isinstance(max_attempts, bool) or (
            not isinstance(max_attempts, int) and not isinstance(max_attempts, str)):
        raise TypeError("max_attempts integer hona chahiye")
    if isinstance(max_attempts, str):
        if not max_attempts.strip():
            raise TypeError("max_attempts integer hona chahiye")
        try:
            max_attempts = int(max_attempts.strip())
        except ValueError:
            raise TypeError("max_attempts integer hona chahiye")
    if max_attempts < 1 or max_attempts > 200:
        raise ValueError("max_attempts 1 se 200 ke beech hona chahiye")

    channel = _validate_channel(channel)
    topic = _validate_topic(topic)
    topic = _scrub_secrets(topic)
    _validate_blocks(channel)

    history_list = _normalize_history(history)
    analytics_clean = _safe_analytics(analytics)

    base = None
    for attempt in range(max_attempts):
        s = seed if attempt == 0 else f"{seed if seed is not None else topic + channel}#{attempt}"
        cand = local_generate(channel, topic, analytics_clean, history_list, s,
                              hook=hook, research=research, kind=kind,
                              style=style)
        cand["dedupe_attempts"] = attempt + 1
        base = cand
        if not cand["repeat_90d"]:
            break

    if base["repeat_90d"]:
        hook_line = base.get("hook_line")
        segment = _full_segment(research,
                                _learn_from_proofs(analytics_clean))
        unseen = _find_unseen_combo(channel, topic, history_list, hook_line,
                                    segment, kind=kind, style=style)
        if unseen:
            combo, prompt, h = unseen
            base["combo"] = combo
            base["prompt"] = prompt
            base["hash"] = h
            base["repeat_90d"] = False
            base["dedupe_attempts"] = max_attempts + 1
            base.pop("warning", None)
        else:
            base["warning"] = (f"max_attempts ({max_attempts}) khatm — naya combo "
                               f"nahi mila. max_attempts badhao ya topic badlo.")
            return base

    if use_llm:
        # Run #81: kind ke hisaab se script bhasha pakki. Shayari
        # = sirf Devanagari (Roman = pronunciation gate fail);
        # baaki Hinglish chalegi.
        # Har channel ki apni maang (30 Dec): pehle teeno ko ek
        # jaisi "hook, beech, CTA" maang jati thi — pehchan wahi
        # ghulti thi. Recipe prompt mein pehle se hai, dobara nahi.
        if kind == "shayari":
            _ask = ("\nIs par 30 second ki shayari script do: "
                    "4-6 line, HAR line sirf Devanagari lipi mein "
                    "(जैसे: दिल कुछ कहना चाहता है), Roman/Hinglish "
                    "ek shabd bhi nahi, numbering/label/quote nahi. "
                    "Pehli line sabse mazboot hook, aakhri line "
                    "sawaal ya sher. BAN list ka palan pakka.")
        elif channel == "snap":
            _ask = ("\nIs par 30 second ki Hinglish comedy script "
                    "do: kul 4-5 line, har line alag satar par. "
                    "Pehli line chhoti hook (12 shabd se kam) jo "
                    "specific scene khada kare, beech mein ek ulta "
                    "punchline, aakhri line sawaal ya tag. Sales "
                    "pitch, lecture, generic gyaan bilkul nahi. "
                    "Numbering/label nahi. BAN list ka palan pakka.")
        elif channel == "ramtech":
            _ask = ("\nIs par 30 second ki Hinglish explainer "
                    "script do: kul 4-5 line, har line alag satar "
                    "par. Pehli line chhoti hook (12 shabd se kam) "
                    "mein occupation ka dard, beech mein system/"
                    "demo ka hal (concept ho toh 'concept demo' "
                    "shabd saaf), aakhri line ek shabd comment "
                    "keyword CTA. Nakli number/client/result "
                    "bilkul nahi, comedy/shayari andaaz nahi. "
                    "Numbering/label nahi. BAN list ka palan pakka.")
        else:
            _ask = ("\nIs par 30 second ki Hinglish editing "
                    "script do: kul 4-5 line, har line alag satar "
                    "par. Pehli line chhoti hook (12 shabd se kam) "
                    "mein raw shot ya technique ka farak, beech "
                    "mein ek editing step, aakhri line apni photo "
                    "bhejo CTA. Shayari/lyric andaaz bilkul nahi. "
                    "Numbering/label nahi. BAN list ka palan pakka.")
        try:
            src, text = _llm(base["prompt"] + _ask)
            valid, reason = _validate_llm_script(text, channel,
                                                 kind=kind)
            if not valid:
                # Ek correction retry (hadd bandhi): wajah ke saath
                # sudhri script maango; phir bhi fail toh
                # llm_error ke saath local fallback chalega,
                # crash kabhi nahi, galat pehchan aage nahi jayegi.
                if kind == "shayari":
                    _fix = ("Neeche wali shayari ko waisi ki waisi "
                            "sirf Devanagari lipi mein likho, 4-6 "
                            "line, Roman ek shabd bhi nahi, "
                            "label/numbering nahi:\n"
                            + str(text)[:2000])
                else:
                    _fix = (base["prompt"] + _ask
                            + "\nPichhli script is wajah se ruki: "
                            + reason
                            + "\nWahi galti dohrana mat, sudhri "
                            "script do, sirf script linein, "
                            "label/numbering nahi.")
                src, text = _llm(_fix)
                valid, reason = _validate_llm_script(
                    text, channel, kind=kind)
            if not valid:
                base.update(source="local-dynamic-engine",
                            llm_error=f"script invalid: {reason}")
            else:
                base.update(source=src, script=_scrub_secrets(text))
        except Exception as e:
            base.update(source="local-dynamic-engine",
                        llm_error=_scrub_secrets(str(e)))
    return base


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("usage: python dynamic_prompt_engine.py <channel> [topic]",
              file=sys.stderr)
        sys.exit(2)
    print(json.dumps(generate(sys.argv[1], " ".join(sys.argv[2:]) or "naya topic"),
                     ensure_ascii=False, indent=2))

