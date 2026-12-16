# Mercury Defect-4 gate draft — dynamic_prompt_engine.py + hook_rotation.py (15 Dec 2026, 07:55 IST jaanch)

Dono poori file replacement draft. Asal pipeline mein apply abhi NAHI hua.
Probe: Muse ke 46 case asal copy par PASS (3-channel happy local/generate/hook, repeat detect, channel/topic/seed/history/hook strict, max_attempts/use_llm strict, analytics malformed+secret scrub, bad Gemini model par key leak nahi, hook cycle 12 unique + recent-3 avoidance, HookState atomic/symlink/corrupt/cap-200/failed-pick-unchanged).
Mercury chook: pehla draft probe 37/46 (CRLF/history-str par sanitize, max_attempts clamp, corrupt HookState silent reset); corrected round ke baad 46/46 PASS. Kul 53,248 token (33,582 + 19,666).
Agla gap: brand_bible/channel_formats.

## dynamic_prompt_engine.py

```python
"""Dynamic Prompt Engine — 10,000 static prompt list NAHI.

Har channel ka Brand Bible + modular blocks + pichhle 14 din ke analytics
+ 90 din anti-repeat. Groq/Gemini key env mein ho toh LLM se script/prompt
banta hai; key na ho toh local combinatorial engine chalta hai (nakli
quota/number kahin nahi — jo chala wahi likha jata hai).

Channel format niyam (audit 13 Dec 2026, sahi point):
- SnapBakchod: har line ki ekdum real-life photo, subject kuch bhi ho (painting/anime/cartoon BAN).
- RamTech: painting/generic slideshow BAN — asal software demo/screen-record.
- Editing: fake AI demo BAN — asal before/after split-screen.
"""
import hashlib, json, math, os, random, re, urllib.error, urllib.parse
import urllib.request

_FALLBACK_BRAND_BIBLE = {
    "snap": {"tone": "dil se, naram polite, relatable student-life bakchodi",
             "visual": "har line ki ekdum real-life photo — asal insaan/janwar/ped-paudhe/car/bus, painting/anime/cartoon BAN",
             "cta": "Follow karo, roz nayi reel",
             "forbidden": ["painting style", "anime/cartoon/illustration/CGI", "wahi photo baar-baar", "sar-sar background", "rough awaaz"]},
    "ramtech": {"tone": "professional, naram samjhane wali Hinglish",
                "visual": "ASAL software demo — screen recording / UI mockup, painting BAN",
                "cta": "Comment DEMO",
                "forbidden": ["AI painting", "generic slideshow", "nakli number/rate"]},
    "editing": {"tone": "visual proof pehle, baat baad mein",
                "visual": "ASAL before/after split-screen + settings card, fake AI demo BAN",
                "cta": "Comment EDIT",
                "forbidden": ["fake AI image par editing demo", "personal photo bina haan"]},
}


def _build_brand_bible():
    """Brand Bible load: koi bhi malformed cheez ho toh fallback bible."""
    try:
        from brand_bible import load_bible as _load_bible
        raw = _load_bible()
        channels = raw.get("channels") if isinstance(raw, dict) else None
        if not isinstance(channels, dict):
            return dict(_FALLBACK_BRAND_BIBLE)
        result = {}
        for cname, cdata in channels.items():
            if not isinstance(cname, str) or not isinstance(cdata, dict):
                continue
            tone = cdata.get("tone")
            visual = cdata.get("visual")
            cta = cdata.get("cta")
            forbidden = cdata.get("forbidden")
            if not all(isinstance(x, str) for x in (tone, visual, cta)):
                continue
            if not isinstance(forbidden, list):
                continue
            if not all(isinstance(x, str) for x in forbidden):
                continue
            result[cname] = {"tone": tone, "visual": visual, "cta": cta,
                             "forbidden": forbidden}
        return result or dict(_FALLBACK_BRAND_BIBLE)
    except Exception:
        return dict(_FALLBACK_BRAND_BIBLE)


BRAND_BIBLE = _build_brand_bible()

BLOCKS = {
    "snap": {"hook": ["Pehli line mein dil wali baat", "Sawaal se shuruaat",
                      "Ulta sach pehle 2 second mein", "Ek shabd par rukna"],
             "mood": ["intezaar", "yaad", "muskurahat", "hostel raat", "baarish"],
             "camera": ["dheema zoom", "photo par halka Ken Burns movement", "ek line shabd-dar-shabd"]},
    "ramtech": {"hook": ["Dukaan wale ki asal pareshani pehle", "Pehle-baad ka farak",
                         "Ek tap mein kaam", "Galti jo roz hoti hai"],
                "mood": ["cafe", "hotel", "lab", "dukaan", "clinic"],
                "camera": ["screen-record kadam-dar-kadam", "UI par zoom", "before/after dashboard"]},
    "editing": {"hook": ["Raw shot pehle, phir jaadu", "3 galtiyan", "Ek setting se farak",
                         "Beat par cut"],
                "mood": ["wedding", "portrait natural", "shaam ki roshni", "function"],
                "camera": ["split-screen slider", "flash cut + hero shot", "settings overlay"]},
}


def _clean_control(text):
    return "".join(" " if ord(ch) < 32 or ord(ch) == 127 else ch for ch in text)


def _validate_channel(channel):
    if not isinstance(channel, str) or not channel.strip():
        raise ValueError(f"channel galat: {channel!r}")
    channel = channel.strip()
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
    return [h for h in history if isinstance(h, str)]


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


_MAX_METRIC = 1_000_000_000


def _metric(value, name):
    if isinstance(value, bool):
        raise TypeError(f"{name} bool nahi ho sakta")
    if isinstance(value, str):
        value = value.strip()
        if not value:
            raise ValueError(f"{name} empty number hai")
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
            views = _metric(row.get("views", 0), "views")
            shares = _metric(row.get("shares", 0), "shares")
            saves = _metric(row.get("saves", 0), "saves")
        except (TypeError, ValueError):
            continue
        out.append({"views": views, "shares": shares, "saves": saves,
                    "title": _sanitize_title(row.get("title"))})
    return out


_SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_-]{8,}"),
    re.compile(r"AIza[A-Za-z0-9_-]{8,}"),
    re.compile(r"ghp_[A-Za-z0-9]{8,}"),
    re.compile(r"Bearer\s+\S+", re.IGNORECASE),
    re.compile(r"(?:api[_-]?key|authorization|token)\s*[:=]\s*\S+",
               re.IGNORECASE),
]


def _scrub_secrets(text):
    if not isinstance(text, str):
        return ""
    for pat in _SECRET_PATTERNS:
        text = pat.sub("[REDACTED]", text)
    return text


def _hash(text):
    if not isinstance(text, str):
        raise TypeError("hash input string hona chahiye")
    return hashlib.sha256(text.strip().lower().encode()).hexdigest()[:16]


def analytics_weight(analytics):
    """Pichhle 14 din: winner format ko zyada wazan, flop ko kam."""
    try:
        analytics = _safe_analytics(analytics)
    except (TypeError, ValueError):
        analytics = []
    if not analytics:
        return "analytics abhi nahi — pehle hafte ka data aate hi seekhega"
    best = max(analytics, key=lambda a: (a.get("views", 0) + 20 * a.get("shares", 0)
                                         + 20 * a.get("saves", 0)))
    title = _scrub_secrets(str(best.get("title") or "?"))
    return f"winner DNA: {title} ({best.get('views', 0)} views) — usi hook andaaz par naya angle"


def local_generate(channel, topic, analytics=None, history=None, seed=None,
                   hook=None):
    """hook: hook_rotation.next_hook() ka nateeja (dict) ya hook_line
    string. Hook prompt + hash dono mein jata hai — rotation badla toh
    prompt bhi asal mein badla, sirf naam ka hook nahi (14 Dec fix:
    pehle hook rotation nightly prompt se juda hi nahi tha aur seed
    topic+channel pakka hone se har raat wahi combo/hash banta tha)."""
    channel = _validate_channel(channel)
    topic = _validate_topic(topic)
    seed = _validate_seed(seed)
    hist = _normalize_history(history)
    ana = _safe_analytics(analytics)
    hook_line, hook_id = _validate_hook(hook)

    rng = random.Random(seed if seed is not None else _hash(topic + channel))
    b, blocks = BRAND_BIBLE[channel], BLOCKS[channel]
    combo = {k: rng.choice(v) for k, v in blocks.items()}
    hook_part = (f"Hook line (pehli line yahi andaaz): {hook_line}. "
                 if hook_line else f"Hook: {combo['hook']}. ")
    prompt = (f"[{channel}] Topic: {topic}. {hook_part}Mood: {combo['mood']}. "
              f"Camera: {combo['camera']}. Visual niyam: {b['visual']}. "
              f"Tone: {b['tone']}. CTA: {b['cta']}. BAN: {', '.join(b['forbidden'])}.")
    h = _hash(prompt)
    repeat = h in hist
    out = {"channel": channel, "topic": topic, "prompt": prompt, "hash": h,
           "repeat_90d": repeat, "source": "local-dynamic-engine",
           "combo": combo,
           "analytics_note": analytics_weight(ana),
           "visual_rule": b["visual"], "forbidden": b["forbidden"]}
    if hook_line:
        out["hook_line"] = hook_line
    if hook_id:
        out["hook_id"] = hook_id
    return out


_MAX_BODY = 1024 * 1024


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


urllib.request.install_opener(
    urllib.request.build_opener(_AuthSafeRedirectHandler()))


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
    with urllib.request.urlopen(req, timeout=60) as r:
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
    text = message.get("content")
    if not isinstance(text, str):
        raise RuntimeError("LLM content string nahi hai")
    return text


def _gemini_generate(prompt):
    model = _resolve_model("GEMINI_MODEL", "gemini-2.5-flash",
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
    with urllib.request.urlopen(req, timeout=60) as r:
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
    part = parts[0]
    if not isinstance(part, dict):
        raise RuntimeError("Gemini part dict nahi hai")
    text = part.get("text")
    if not isinstance(text, str):
        raise RuntimeError("Gemini text string nahi hai")
    return text


def _llm(prompt):
    """Chotu ka dimaag: Groq -> Gemini -> NVIDIA Nemotron fallback.
    Ek fail ho toh agla; key env se, code mein kabhi nahi. Madhav ki
    keys alag hain — yahan sirf channel-manager wali keys aati hain."""
    errors = []
    groq_key = _env_value("GROQ_API_KEY")
    if groq_key:
        try:
            model = _resolve_model("GROQ_MODEL", "openai/gpt-oss-120b",
                                   _OPENAI_LIKE_MODEL_RE, "GROQ_MODEL")
            return "groq", _openai_chat(
                "https://api.groq.com/openai/v1/chat/completions",
                groq_key, model, prompt)
        except Exception as e:
            errors.append("groq: " + _scrub_secrets(str(e)))

    gem_key = _env_value("GEMINI_API_KEY")
    if gem_key:
        try:
            return "gemini", _gemini_generate(prompt)
        except Exception as e:
            errors.append("gemini: " + _scrub_secrets(str(e)))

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

    raise RuntimeError("koi LLM key kaam nahi ki: "
                       + ("; ".join(errors)
                          or "GROQ/GEMINI/NVIDIA key env mein nahi"))


def generate(channel, topic, analytics=None, history=None, seed=None,
             use_llm=True, hook=None, max_attempts=40):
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

    history_list = _normalize_history(history)
    analytics_clean = _safe_analytics(analytics)

    base = None
    for attempt in range(max_attempts):
        s = seed if attempt == 0 else f"{seed if seed is not None else topic + channel}#{attempt}"
        cand = local_generate(channel, topic, analytics_clean, history_list, s,
                              hook=hook)
        cand["dedupe_attempts"] = attempt + 1
        base = cand
        if not cand["repeat_90d"]:
            break

    if base["repeat_90d"]:
        base["warning"] = ("90 din mein repeat — saare combo history mein "
                           "hain, topic badlo")
        return base

    if use_llm:
        try:
            src, text = _llm(base["prompt"] +
                             "\nIs par 30 second ki Hinglish reel script do: hook, beech, CTA. "
                             "Visual niyam aur BAN list ka palan pakka.")
            base.update(source=src, script=text)
        except Exception as e:
            base.update(source="local-dynamic-engine",
                        llm_error=_scrub_secrets(str(e)))
    return base


if __name__ == "__main__":
    import sys
    print(json.dumps(generate(sys.argv[1], " ".join(sys.argv[2:]) or "naya topic"),
                     ensure_ascii=False, indent=2))
```

## hook_rotation.py

```python
"""#21 12-hook rotation system — ek hi hook andaaz baar-baar nahi.

12 hook type, har channel ke liye usi ki bhasha mein template.
Rotation niyam: cycle ke andar koi hook repeat nahi (12 ke 12 use
hone ke baad hi naya cycle), pichhle 3 hook naye cycle ki shuruaat
mein bhi nahi aayenge. Analytics winner hook ko cycle ke andar
pehle la sakta hai, par repeat phir bhi nahi — jeet ka matlab
usi andaaz par naya angle, copy nahi.

HookState file handling:
- corrupt JSON -> ValueError, no silent reset.
- Existing file symlink -> ValueError, read/write refused.
- Write is atomic (tempfile + os.replace), history capped at last 200.
"""
import json, math, os, random, tempfile

HOOKS = [
    ("sawaal", "Sawaal se shuruaat"),
    ("ulta_sach", "Ulta sach pehle 2 second mein"),
    ("galti", "Galti jo sab karte hain"),
    ("pehle_baad", "Pehle-baad ka farak"),
    ("ek_shabd_rukna", "Ek shabd par rukna, phir baat"),
    ("number", "Number wala sach (asal number hi)"),
    ("kahani", "Chhoti kahani se shuruaat"),
    ("challenge", "Challenge / dare andaaz"),
    ("myth_buster", "Myth-buster: jo sab maante hain woh galat"),
    ("pov", "POV: dekhne wale ki nazar se"),
    ("secret_tip", "Ek chhoti setting/tip jo kaam badal de"),
    ("emotional_line", "Dil wali pehli line"),
]
HOOK_IDS = [h[0] for h in HOOKS]

TEMPLATES = {
    "snap": {
        "sawaal": "{topic} — kabhi tumhare saath hua hai?",
        "ulta_sach": "Sach ye hai, {topic} mein jeet usi ki hoti hai jo rukta nahi",
        "galti": "Sabse badi galti? {topic} ko halke mein lena",
        "pehle_baad": "Pehle {topic} bojh lagta tha, ab wahi taakat hai",
        "ek_shabd_rukna": "Intezaar… {topic} ki asal kahani yahi se shuru hoti hai",
        "number": "3 baatein jo {topic} ne sikha di",
        "kahani": "Ek raat, {topic}, aur ek faisla jo sab badal gaya",
        "challenge": "7 din {topic} par khade raho, phir dekho",
        "myth_buster": "Log kehte hain {topic} aasaan hai — jhooth hai",
        "pov": "POV: tum, {topic}, aur khaali kamra",
        "secret_tip": "Ek chhoti si aadat, {topic} ka poora khel badal degi",
        "emotional_line": "Dil ab bhi wahi atka hai — {topic}",
    },
    "ramtech": {
        "sawaal": "Aapke business mein {topic} ab bhi haath se hota hai?",
        "ulta_sach": "Website mehngi nahi hoti, {topic} ka nuksaan mehnga padta hai",
        "galti": "Ye galti roz hoti hai — {topic} mein parchi wala hisaab",
        "pehle_baad": "Pehle {topic} mein bheed aur galti, ab ek tap mein saaf",
        "ek_shabd_rukna": "Ek tap… aur {topic} ka kaam khatm",
        "number": "3 jagah jahan {topic} aapka paisa kha raha hai",
        "kahani": "Ek dukaan, {topic} ki pareshani, aur ek chhota system",
        "challenge": "{topic} ka starter setup — demo dekho kaise",
        "myth_buster": "Myth: {topic} ke liye bada software chahiye — nahi chahiye",
        "pov": "Customer ki nazar se {topic}: bina intezaar, seedha kaam",
        "secret_tip": "Ek setting on karo, {topic} ki aadhi galti khatm",
        "emotional_line": "Mehnat aapki, system hamara — {topic} aasaan ho jayega",
    },
    "editing": {
        "sawaal": "Raw shot dekh kar lagega ye {topic} ban sakta hai?",
        "ulta_sach": "Camera nahi, {topic} mein edit jeetata hai",
        "galti": "3 galtiyan jo {topic} ko pheeka kar deti hain",
        "pehle_baad": "Pehle pheeka, baad mein {topic} chamakta hua",
        "ek_shabd_rukna": "Ruko… ab dekho {topic} ka asal rang",
        "number": "Ek setting, {topic} mein poora farak",
        "kahani": "Ek shaam, ek shot, aur {topic} ki kahani",
        "challenge": "Beat par cut — {topic} ko taal par nachao",
        "myth_buster": "Myth: {topic} ke liye mehnga camera chahiye — galat",
        "pov": "Dulhan ki nazar se {topic} ka pal",
        "secret_tip": "Ye ek slider, {topic} ki jaan hai",
        "emotional_line": "Pal beet jata hai, {topic} use rok leta hai",
    },
}


def _clean_control(text):
    return "".join(" " if ord(ch) < 32 or ord(ch) == 127 else ch for ch in text)


def _validate_channel(channel):
    if not isinstance(channel, str) or not channel.strip():
        raise ValueError(f"channel galat: {channel!r}")
    channel = channel.strip()
    if channel not in TEMPLATES:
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
    return [h for h in history if isinstance(h, str) and h in HOOK_IDS]


def _normalize_scores(analytics):
    if analytics is None or not isinstance(analytics, dict):
        return {}
    out = {}
    for hid, score in analytics.items():
        if hid not in HOOK_IDS:
            continue
        if isinstance(score, bool):
            s = 1.0 if score else 0.0
        elif isinstance(score, str):
            try:
                s = float(score.strip())
            except ValueError:
                s = 0.0
        elif isinstance(score, (int, float)):
            s = score
        else:
            s = 0.0
        if isinstance(s, float) and (math.isnan(s) or math.isinf(s)):
            s = 0.0
        out[hid] = max(0.0, min(float(s), 1e9))
    return out


def next_hook(channel, topic, history=None, analytics=None, seed=None):
    """history: pichhle hook id ki list (purana->naya). Analytics:
    {hook_id: score} — winner cycle mein pehle, repeat kabhi nahi."""
    channel = _validate_channel(channel)
    topic = _validate_topic(topic)
    history = _normalize_history(history)
    analytics = _normalize_scores(analytics)
    seed = _validate_seed(seed)

    used_in_cycle = []
    for h in reversed(history):
        if h in used_in_cycle:
            break
        used_in_cycle.append(h)
    if len(set(used_in_cycle)) >= len(HOOK_IDS):
        used_in_cycle = []
    recent = history[-3:]
    pool = [h for h in HOOK_IDS if h not in used_in_cycle]
    fresh = [h for h in pool if h not in recent] or pool
    rng = random.Random(seed if seed is not None else f"{channel}:{topic}:{len(history)}")
    if analytics and rng.random() > 0.3:
        hook = max(fresh, key=lambda h: analytics.get(h, 0))
    else:
        hook = rng.choice(fresh)
    label = dict(HOOKS)[hook]
    return {"channel": channel, "hook_id": hook, "hook_label": label,
            "hook_line": TEMPLATES[channel][hook].format(topic=topic),
            "cycle_used": len(set(used_in_cycle)) + 1, "cycle_total": len(HOOK_IDS),
            "repeat_blocked": sorted(set(used_in_cycle))}


def _write_atomic(path, data):
    d = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".hook_state_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class HookState:
    """JSON file mein rotation history (Supabase/app se sync ho sakta hai).

    Corrupt JSON -> ValueError, no silent reset. Non-dict root -> ValueError.
    Channel value non-list -> skip. Non-str entries -> dropped.
    """

    def __init__(self, path):
        if not isinstance(path, str) or not path.strip():
            raise TypeError("path string hona chahiye")
        if os.path.islink(path):
            raise ValueError("symlink path allow nahi hai")
        self.path = path
        self.data = {}
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f:
                    raw = json.load(f)
            except json.JSONDecodeError:
                raise ValueError("HookState JSON corrupt hai")
            if not isinstance(raw, dict):
                raise ValueError("HookState JSON root dict nahi hai")
            for ch, hist in raw.items():
                if isinstance(ch, str) and isinstance(hist, list):
                    self.data[ch] = (
                        [h for h in hist if isinstance(h, str)][-200:]
                    )

    def pick(self, channel, topic, analytics=None, seed=None):
        r = next_hook(channel, topic, self.data.get(channel, []), analytics, seed)
        hist = self.data.setdefault(channel, [])
        hist.append(r["hook_id"])
        self.data[channel] = hist[-200:]
        _write_atomic(self.path, self.data)
        return r
```
