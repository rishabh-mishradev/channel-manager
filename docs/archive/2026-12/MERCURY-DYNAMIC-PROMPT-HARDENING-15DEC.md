# Mercury draft — dynamic_prompt_engine hardening (15 Dec 2026)

Asal pipeline apply **nahi** kiya. Draft sirf is doc mein hai.

## Gap (probe se sabit, asal code par)

- Topic/hook mein secret (`sk-...`, `token=...`) seedha prompt mein jaata tha — LLM aur output dono tak leak. `analytics_weight` winner title mein phone + `nvapi-...` leak hota tha.
- Repeat bypass: zero-width (U+200B) aur unicode composed/decomposed (`cafe`+combining vs `café`) se hash badal jaata tha; history hash uppercase ho toh repeat pakda hi nahi jaata tha.
- Aliasing: `local_generate` output ki `forbidden` list badalne se global `BRAND_BIBLE` badal jaata tha. Fallback bible shallow copy tha.
- Dedupe jhootha warning: `max_attempts=40` khatm hone par warning kehta tha "saare combo history mein hain", jabki snap combo space 60 hai aur unseen combo bacha ho sakta tha.
- LLM script validation nahi thi: khaali/whitespace script `source=groq` ke saath accept, BAN wala script (painting style) + secret script bhi accept.
- `_llm(prompt)` direct caller (comment_dm_engine) hai: non-str/blank/bahut lamba prompt aur secret prompt bina jaanch network tak jaata tha.
- Gemini sirf `parts[0]` padhta tha; OpenAI content list-of-parts reject hota tha.
- Import par `urllib.request.install_opener` global side-effect tha — poore process ka opener badal jaata tha.
- Channel `"Snap"` ValueError deta tha; `_metric("1_000")` accept hota tha; history/analytics list unbounded thi; `__main__` bina argv crash hota tha.

## Mercury rounds (low, max 65536, ek-ek call)

- Round 1: 67,177 token. **Critical chook pakdi:** `_hash` function definition hi gayab thi par `local_generate` use karta tha — har call NameError crash. Saath mein `_metric("1_000")` accept, test mein invent `patch("dynamic_prompt_engine._load_bible")` (27 ERROR), `test_main_no_argv` galat path. Test 57 mein 2 FAIL + 27 ERROR.
- Corrected round: 28,201 token. `_hash` canonical (NFKC + zero-width/bidi strip + strip/lower, ASCII hash purana wala hi — probe se compat sabit), underscore metric reject, brand-bible test nakli `brand_bible` module `sys.modules` se, main test `dpe.__file__` se. Test 57/58 — bacha 1 test-galti: `test_llm_fallback_nvidia` ka fake `_openai_chat` hamesha fail karta tha, NVIDIA bhi wahi function use karta hai isliye success kabhi mil hi nahi sakta tha.
- Muse splice sirf test file mein: fake mein nvidia URL par success. Uske baad naya test **58/58 PASS**.

## Kya bana

- Secret scrub badha: `sk-`, `AIza`, `ghp_`, `gsk_`, `nvapi-`, Bearer, `api_key/token=`, telegram bot token shape, email, phone. Topic/hook/analytics title/LLM script/`_llm` prompt sab scrub.
- Canonical hash: NFKC + zero-width/bidi strip; history compare case-insensitive + trim.
- Aliasing band: `forbidden` copy, fallback deep-copy, bible mein empty/control/secret/lambi value wala channel skip.
- Dedupe: attempts khatm hon toh `_find_unseen_combo` deterministic saare combo gin kar unseen dhoondhta hai; sach mein na mile tabhi `repeat_90d=True` + sach warning (attempts/topic badlo).
- LLM script: khaali, channel-forbidden shabdon wala, ya 20000+ chars script reject -> local fallback + `llm_error`. Achha script pass (probe sabit).
- `_llm` prompt validation network se pehle; Gemini saare text parts jodta hai; OpenAI list-of-parts support.
- `install_opener` hata; `_urlopen(req, timeout)` helper per-call opener + cross-host redirect block barkarar.
- Channel strip+lower (`"Snap"` ab chalega — behaviour badlav, owner ko batana hai); history/analytics cap 100k; usage exit 2; BLOCKS tamper par saaf ValueError.

## Test (offline asal run)

- Naya hardening test **58/58 PASS** (/tmp copy, network-zero).
- Muse independent probe PASS: secret leak band, zero-width/unicode hash ek, uppercase history repeat pakda, aliasing band, dedupe unseen combo mila, khaali/BAN script fallback, achha script pass, winner title scrub, `"Snap"` channel, phone false-positive nahi (`2026 mein 1000000 views aur 2499 wala plan` waisa ka waisa), underscore metric reject, ASCII hash compat.
- Overlay (poori pipeline copy + draft): naya test + `test_brain_telegram` **64/64 PASS**, par ek shart ke saath — neeche dekho. `test_data_apply_batch4_15dec` **25/25 PASS**.

## Apply-ready shartein

1. Poori file replacement + naya test file `pipeline/tests/test_dynamic_prompt_hardening.py` rakho.
2. **`test_brain_telegram.py` ka patch point badalna padega:** woh `dpe.urllib.request.urlopen` patch karta hai, naya `_urlopen` helper use bypass kar deta hai — overlay mein bina badle 2 test ERROR aaye aur nakli key se asal network try ho gaya (403/400/410, koi asal secret nahi gaya). Apply par dono jagah `patch.object(dpe, "_urlopen", ...)` karo, phir 64/64 PASS sabit hai.
3. Poori suite + Windows laptop copy/commit/push/CI.
4. Behaviour badlav owner ko batao: channel case-insensitive, topic/hook/title/script mein phone/email/secret scrub hoga, BAN-shabd wala LLM script reject hoga (script mein sirf "painting BAN hai" likha ho toh bhi forbidden phrase match par reject ho sakta hai — threshold asal script par NOT VERIFIED), dedupe ab unseen combo khud dhoondhega.
5. Live LLM run NOT VERIFIED (network jaanboojh kar nahi chalaya, sirf monkeypatch).

## Agla gap

Apply lane (pichle saare draft) ya agla untouched gap.

Kuch post/deploy/push/network/secrets/migration nahi hua (overlay test ki nakli-key network koshish upar saaf likhi hai), posting taale band.

---

## Draft file — pipeline/dynamic_prompt_engine.py (poori replacement)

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

_SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_-]{8,}"),
    re.compile(r"AIza[A-Za-z0-9_-]{8,}"),
    re.compile(r"ghp_[A-Za-z0-9]{8,}"),
    re.compile(r"gsk_[A-Za-z0-9]{8,}"),
    re.compile(r"nvapi-[A-Za-z0-9_-]{8,}"),
    re.compile(r"Bearer\s+\S+", re.IGNORECASE),
    re.compile(r"(?:api[_-]?key|authorization|token)\s*[:=]\s*\S+",
               re.IGNORECASE),
    re.compile(r"\d{8,10}:[A-Za-z0-9_-]{35}"),
    re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"),
    re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\d{3}[\s.-]?\d{3}[\s.-]?\d{4}|[6-9]\d{4}[\s.-]?\d{5})"),
]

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


def _scrub_secrets(text):
    if not isinstance(text, str):
        return ""
    for pat in _SECRET_PATTERNS:
        text = pat.sub("[REDACTED]", text)
    return text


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
            shares = _metric(row["shares"], "shares") if row.get("shares") is not None else 0
            saves = _metric(row["saves"], "saves") if row.get("saves") is not None else 0
        except (TypeError, ValueError):
            continue
        out.append({"views": views, "shares": shares, "saves": saves,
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
            result[cname] = {"tone": tone, "visual": visual, "cta": cta,
                             "forbidden": list(forbidden)}
        return result or copy.deepcopy(_FALLBACK_BRAND_BIBLE)
    except Exception:
        return copy.deepcopy(_FALLBACK_BRAND_BIBLE)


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


def _make_prompt(channel, topic, combo, hook_line, b):
    hook_part = (f"Hook line (pehli line yahi andaaz): {hook_line}. "
                 if hook_line else f"Hook: {combo['hook']}. ")
    return (f"[{channel}] Topic: {topic}. {hook_part}Mood: {combo['mood']}. "
            f"Camera: {combo['camera']}. Visual niyam: {b['visual']}. "
            f"Tone: {b['tone']}. CTA: {b['cta']}. BAN: {', '.join(b['forbidden'])}.")


def _history_contains(hist, h):
    h_norm = h.strip().lower()
    return any(item.strip().lower() == h_norm for item in hist)


def local_generate(channel, topic, analytics=None, history=None, seed=None,
                   hook=None):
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
    prompt = _make_prompt(channel, topic, combo, hook_line, b)
    h = _hash(prompt)
    repeat = _history_contains(hist, h)
    out = {"channel": channel, "topic": topic, "prompt": prompt, "hash": h,
           "repeat_90d": repeat, "source": "local-dynamic-engine",
           "combo": combo,
           "analytics_note": analytics_weight(ana),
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
    best = max(analytics, key=lambda a: (a.get("views", 0) + 20 * a.get("shares", 0)
                                         + 20 * a.get("saves", 0)))
    title = _scrub_secrets(str(best.get("title") or "?"))
    return f"winner DNA: {title} ({best.get('views', 0)} views) — usi hook andaaz par naya angle"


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


def _llm(prompt):
    """Chotu ka dimaag: Groq -> Gemini -> NVIDIA Nemotron fallback.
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


def _validate_llm_script(script, channel):
    """LLM script validate karo. Returns (valid, reason)."""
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
    return True, ""


def _find_unseen_combo(channel, topic, history, hook_line):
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
        prompt = _make_prompt(channel, topic, combo, hook_line, b)
        h = _hash(prompt)
        if not _history_contains(history, h):
            return combo, prompt, h
    return None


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
                              hook=hook)
        cand["dedupe_attempts"] = attempt + 1
        base = cand
        if not cand["repeat_90d"]:
            break

    if base["repeat_90d"]:
        hook_line = base.get("hook_line")
        unseen = _find_unseen_combo(channel, topic, history_list, hook_line)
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
        try:
            src, text = _llm(base["prompt"] +
                             "\nIs par 30 second ki Hinglish reel script do: hook, beech, CTA. "
                             "Visual niyam aur BAN list ka palan pakka.")
            valid, reason = _validate_llm_script(text, channel)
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

```

## Draft test — pipeline/tests/test_dynamic_prompt_hardening.py

```python
import itertools
import json
import os
import subprocess
import sys
import types
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

import dynamic_prompt_engine as dpe


class FakeResponse:
    def __init__(self, data):
        self.data = data if isinstance(data, bytes) else data.encode()
        self._pos = 0

    def read(self, n=-1):
        if n == -1:
            return self.data
        chunk = self.data[self._pos:self._pos + n]
        self._pos += len(chunk)
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _all_hashes(channel, topic, hook_line=None):
    blocks = dpe.BLOCKS[channel]
    keys = list(blocks.keys())
    b = dpe.BRAND_BIBLE[channel]
    hashes = []
    for values in itertools.product(*[blocks[k] for k in keys]):
        combo = dict(zip(keys, values))
        prompt = dpe._make_prompt(channel, topic, combo, hook_line, b)
        hashes.append(dpe._hash(prompt))
    return hashes


def _install_fake_brand_bible(data):
    """Create a fake brand_bible module in sys.modules."""
    fake_module = types.ModuleType("brand_bible")
    fake_module.load_bible = lambda: data
    sys.modules["brand_bible"] = fake_module


def _remove_fake_brand_bible():
    sys.modules.pop("brand_bible", None)


class TestLocalGenerate(unittest.TestCase):
    def test_local_generate_basic(self):
        out = dpe.local_generate("snap", "mohabbat", seed=1)
        self.assertEqual(out["channel"], "snap")
        self.assertEqual(out["topic"], "mohabbat")
        self.assertIn("Topic: mohabbat", out["prompt"])
        self.assertEqual(out["source"], "local-dynamic-engine")
        self.assertIn("combo", out)
        self.assertIn("hash", out)
        self.assertIsInstance(out["repeat_90d"], bool)

    def test_channel_case_insensitive(self):
        out = dpe.local_generate("Snap", "mohabbat", seed=1)
        self.assertEqual(out["channel"], "snap")
        out2 = dpe.local_generate("  SNAP  ", "mohabbat", seed=1)
        self.assertEqual(out2["channel"], "snap")

    def test_invalid_channel(self):
        with self.assertRaises(ValueError):
            dpe.local_generate("invalid", "topic")

    def test_topic_secret_scrubbed(self):
        out = dpe.local_generate("snap", "mera number 9876543210 hai", seed=1)
        self.assertNotIn("9876543210", out["prompt"])
        self.assertNotIn("9876543210", out["topic"])
        self.assertIn("[REDACTED]", out["prompt"])

    def test_hook_secret_scrubbed(self):
        hook = {"hook_line": "call sk-abc123def456ghi789 now", "hook_id": "1"}
        out = dpe.local_generate("snap", "topic", seed=1, hook=hook)
        self.assertNotIn("sk-abc123def456ghi789", out["prompt"])
        self.assertNotIn("sk-abc123def456ghi789", out.get("hook_line", ""))
        self.assertIn("[REDACTED]", out["prompt"])

    def test_forbidden_list_copy(self):
        out1 = dpe.local_generate("snap", "topic", seed=1)
        out1["forbidden"].append("NEW_FORBIDDEN")
        out2 = dpe.local_generate("snap", "topic", seed=1)
        self.assertNotIn("NEW_FORBIDDEN", out2["forbidden"])
        self.assertNotIn("NEW_FORBIDDEN", dpe.BRAND_BIBLE["snap"]["forbidden"])

    def test_zero_width_char_normalized(self):
        h1 = dpe._hash("cafe\u200B")
        h2 = dpe._hash("cafe")
        self.assertEqual(h1, h2)
        h3 = dpe._hash("cafe\uFEFF")
        self.assertEqual(h3, h2)

    def test_unicode_composed_decomposed(self):
        h1 = dpe._hash("cafe\u0301")
        h2 = dpe._hash("café")
        self.assertEqual(h1, h2)

    def test_bidi_control_normalized(self):
        for ch in "\u202A\u202B\u202C\u202D\u202E\u2066\u2067\u2068\u2069":
            h1 = dpe._hash("test" + ch)
            h2 = dpe._hash("test")
            self.assertEqual(h1, h2)

    def test_history_case_insensitive(self):
        out = dpe.local_generate("snap", "topic", seed=1)
        h = out["hash"].upper()
        out2 = dpe.local_generate("snap", "topic", seed=1, history=[h])
        self.assertTrue(out2["repeat_90d"])

    def test_history_whitespace_trim(self):
        out = dpe.local_generate("snap", "topic", seed=1)
        h = "  " + out["hash"] + "  "
        out2 = dpe.local_generate("snap", "topic", seed=1, history=[h])
        self.assertTrue(out2["repeat_90d"])

    def test_history_cap(self):
        big_history = [f"hash{i}" for i in range(150000)]
        hist = dpe._normalize_history(big_history)
        self.assertLessEqual(len(hist), dpe._MAX_HISTORY)

    def test_blocks_empty(self):
        original = dpe.BLOCKS["snap"]
        dpe.BLOCKS["snap"] = {}
        try:
            with self.assertRaises(ValueError):
                dpe.local_generate("snap", "topic", seed=1)
        finally:
            dpe.BLOCKS["snap"] = original

    def test_blocks_empty_list(self):
        original = dpe.BLOCKS["snap"]
        dpe.BLOCKS["snap"] = {"hook": [], "mood": ["x"], "camera": ["y"]}
        try:
            with self.assertRaises(ValueError):
                dpe.local_generate("snap", "topic", seed=1)
        finally:
            dpe.BLOCKS["snap"] = original


class TestAnalyticsWeight(unittest.TestCase):
    def test_analytics_weight_missing_views(self):
        analytics = [
            {"views": None, "shares": 100, "saves": 100, "title": "no views"},
            {"views": 10, "shares": 1, "saves": 0, "title": "low views"},
        ]
        note = dpe.analytics_weight(analytics)
        self.assertIn("low views", note)
        self.assertNotIn("no views", note)

    def test_analytics_title_secret_scrubbed(self):
        analytics = [
            {"views": 100, "shares": 5, "saves": 2,
             "title": "call 9876543210 nvapi-abc123def456"},
        ]
        note = dpe.analytics_weight(analytics)
        self.assertNotIn("9876543210", note)
        self.assertNotIn("nvapi-abc123def456", note)
        self.assertIn("[REDACTED]", note)

    def test_analytics_cap(self):
        big = [{"views": i, "shares": 0, "saves": 0, "title": f"t{i}"}
               for i in range(150000)]
        ana = dpe._safe_analytics(big)
        self.assertLessEqual(len(ana), dpe._MAX_ANALYTICS)

    def test_metric_string_rejection(self):
        for bad in ["1_000", "nan", "inf", "1e999"]:
            with self.assertRaises(ValueError):
                dpe._metric(bad, "views")

    def test_metric_negative(self):
        self.assertEqual(dpe._metric(-5, "views"), 0.0)

    def test_metric_bool_rejected(self):
        with self.assertRaises(TypeError):
            dpe._metric(True, "views")


class TestBrandBible(unittest.TestCase):
    def setUp(self):
        self._original_module = sys.modules.get("brand_bible")

    def tearDown(self):
        if self._original_module is not None:
            sys.modules["brand_bible"] = self._original_module
        else:
            sys.modules.pop("brand_bible", None)

    def test_fallback_deep_copy(self):
        result = dpe._build_brand_bible()
        result["snap"]["forbidden"].append("NEW")
        self.assertNotIn("NEW", dpe._FALLBACK_BRAND_BIBLE["snap"]["forbidden"])
        result["snap"]["tone"] = "changed"
        self.assertNotEqual("changed", dpe._FALLBACK_BRAND_BIBLE["snap"]["tone"])

    def test_brand_bible_empty_values_rejected(self):
        fake_channels = {
            "bad": {"tone": "", "visual": "x", "cta": "y", "forbidden": []},
            "good": {"tone": "t", "visual": "v", "cta": "c", "forbidden": ["f"]},
        }
        _install_fake_brand_bible({"channels": fake_channels})
        result = dpe._build_brand_bible()
        self.assertNotIn("bad", result)
        self.assertIn("good", result)

    def test_brand_bible_secret_rejected(self):
        fake_channels = {
            "bad": {"tone": "sk-abc123def456ghi789", "visual": "v",
                    "cta": "c", "forbidden": ["f"]},
        }
        _install_fake_brand_bible({"channels": fake_channels})
        result = dpe._build_brand_bible()
        self.assertNotIn("bad", result)

    def test_brand_bible_control_chars_rejected(self):
        fake_channels = {
            "bad": {"tone": "t\n", "visual": "v", "cta": "c",
                    "forbidden": ["f"]},
        }
        _install_fake_brand_bible({"channels": fake_channels})
        result = dpe._build_brand_bible()
        self.assertNotIn("bad", result)

    def test_brand_bible_long_string_rejected(self):
        fake_channels = {
            "bad": {"tone": "x" * 5000, "visual": "v", "cta": "c",
                    "forbidden": ["f"]},
        }
        _install_fake_brand_bible({"channels": fake_channels})
        result = dpe._build_brand_bible()
        self.assertNotIn("bad", result)

    def test_brand_bible_forbidden_copy(self):
        fake_channels = {
            "good": {"tone": "t", "visual": "v", "cta": "c",
                     "forbidden": ["f1", "f2"]},
        }
        _install_fake_brand_bible({"channels": fake_channels})
        result = dpe._build_brand_bible()
        result["good"]["forbidden"].append("NEW")
        self.assertNotIn("NEW", fake_channels["good"]["forbidden"])


class TestGenerate(unittest.TestCase):
    def test_generate_no_llm(self):
        out = dpe.generate("snap", "mohabbat", use_llm=False)
        self.assertEqual(out["source"], "local-dynamic-engine")
        self.assertNotIn("script", out)

    def test_generate_with_llm_success(self):
        with patch.object(dpe, "_llm",
                          return_value=("groq", "Yeh ek achhi script hai.")):
            out = dpe.generate("snap", "mohabbat", use_llm=True)
        self.assertEqual(out["source"], "groq")
        self.assertIn("script", out)
        self.assertEqual(out["script"], "Yeh ek achhi script hai.")

    def test_generate_llm_failure_fallback(self):
        with patch.object(dpe, "_llm",
                          side_effect=RuntimeError("network fail")):
            out = dpe.generate("snap", "mohabbat", use_llm=True)
        self.assertEqual(out["source"], "local-dynamic-engine")
        self.assertIn("llm_error", out)
        self.assertIn("network fail", out["llm_error"])

    def test_generate_empty_llm_script_fallback(self):
        with patch.object(dpe, "_llm", return_value=("groq", "   ")):
            out = dpe.generate("snap", "mohabbat", use_llm=True)
        self.assertEqual(out["source"], "local-dynamic-engine")
        self.assertIn("llm_error", out)
        self.assertIn("script invalid", out["llm_error"])

    def test_generate_forbidden_llm_script_rejected(self):
        with patch.object(dpe, "_llm",
                          return_value=("groq", "painting style use karo")):
            out = dpe.generate("snap", "mohabbat", use_llm=True)
        self.assertEqual(out["source"], "local-dynamic-engine")
        self.assertIn("llm_error", out)
        self.assertIn("forbidden", out["llm_error"])

    def test_generate_long_llm_script_rejected(self):
        long_script = "x" * 30000
        with patch.object(dpe, "_llm", return_value=("groq", long_script)):
            out = dpe.generate("snap", "mohabbat", use_llm=True)
        self.assertEqual(out["source"], "local-dynamic-engine")
        self.assertIn("llm_error", out)
        self.assertIn("script invalid", out["llm_error"])

    def test_generate_llm_script_secret_scrubbed(self):
        with patch.object(dpe, "_llm",
                          return_value=("groq", "call 9876543210")):
            out = dpe.generate("snap", "mohabbat", use_llm=True)
        self.assertNotIn("9876543210", out.get("script", ""))
        self.assertIn("[REDACTED]", out.get("script", ""))

    def test_dedupe_warning_truthful(self):
        hashes = _all_hashes("snap", "topic")
        out = dpe.generate("snap", "topic", history=hashes, use_llm=False,
                           max_attempts=1)
        self.assertTrue(out["repeat_90d"])
        self.assertIn("warning", out)
        self.assertNotIn("saare combo", out["warning"])
        self.assertIn("max_attempts", out["warning"])

    def test_dedupe_repeat_90d_true(self):
        hashes = _all_hashes("snap", "topic")
        out = dpe.generate("snap", "topic", history=hashes, use_llm=False,
                           max_attempts=1)
        self.assertTrue(out["repeat_90d"])

    def test_dedupe_finds_unseen_combo(self):
        hashes = _all_hashes("snap", "topic")[:-1]
        out = dpe.generate("snap", "topic", history=hashes, use_llm=False,
                           max_attempts=2)
        self.assertFalse(out["repeat_90d"])
        self.assertNotIn("warning", out)

    def test_max_attempts_validation(self):
        with self.assertRaises(ValueError):
            dpe.generate("snap", "topic", use_llm=False, max_attempts=0)
        with self.assertRaises(ValueError):
            dpe.generate("snap", "topic", use_llm=False, max_attempts=201)
        with self.assertRaises(TypeError):
            dpe.generate("snap", "topic", use_llm=False, max_attempts="abc")

    def test_use_llm_type_validation(self):
        with self.assertRaises(TypeError):
            dpe.generate("snap", "topic", use_llm="yes")


class TestLLM(unittest.TestCase):
    def test_llm_prompt_validation(self):
        with self.assertRaises(TypeError):
            dpe._llm(123)
        with self.assertRaises(ValueError):
            dpe._llm("   ")
        with self.assertRaises(ValueError):
            dpe._llm("x" * 20001)

    def test_llm_prompt_secret_scrubbed(self):
        captured = {}

        def fake_openai(url, key, model, prompt):
            captured["prompt"] = prompt
            return "script"

        original = dpe._openai_chat
        dpe._openai_chat = fake_openai
        os.environ["GROQ_API_KEY"] = "test-key"
        try:
            dpe._llm("call 9876543210 please")
            self.assertNotIn("9876543210", captured["prompt"])
            self.assertIn("[REDACTED]", captured["prompt"])
        finally:
            dpe._openai_chat = original
            del os.environ["GROQ_API_KEY"]

    def test_llm_fallback_order(self):
        os.environ["GROQ_API_KEY"] = "test-groq"
        os.environ["GEMINI_API_KEY"] = "test-gemini"
        os.environ["NVIDIA_API_KEY"] = "test-nvidia"

        original_openai = dpe._openai_chat
        original_gemini = dpe._gemini_generate

        calls = []

        def fake_openai(url, key, model, prompt):
            calls.append(("openai", url))
            raise RuntimeError("groq fail")

        def fake_gemini(prompt):
            calls.append(("gemini",))
            return "gemini script"

        dpe._openai_chat = fake_openai
        dpe._gemini_generate = fake_gemini

        try:
            src, text = dpe._llm("test prompt")
            self.assertEqual(src, "gemini")
            self.assertEqual(text, "gemini script")
            self.assertEqual(calls[0][0], "openai")
            self.assertEqual(calls[1][0], "gemini")
        finally:
            dpe._openai_chat = original_openai
            dpe._gemini_generate = original_gemini
            del os.environ["GROQ_API_KEY"]
            del os.environ["GEMINI_API_KEY"]
            del os.environ["NVIDIA_API_KEY"]

    def test_llm_fallback_nvidia(self):
        os.environ["GROQ_API_KEY"] = "test-groq"
        os.environ["GEMINI_API_KEY"] = "test-gemini"
        os.environ["NVIDIA_API_KEY"] = "test-nvidia"

        original_openai = dpe._openai_chat
        original_gemini = dpe._gemini_generate

        calls = []

        def fake_openai(url, key, model, prompt):
            calls.append(("openai", url))
            if "nvidia" in url:
                return "nvidia script"
            raise RuntimeError("fail")

        def fake_gemini(prompt):
            calls.append(("gemini",))
            raise RuntimeError("gemini fail")

        dpe._openai_chat = fake_openai
        dpe._gemini_generate = fake_gemini

        try:
            src, text = dpe._llm("test prompt")
            self.assertEqual(src, "nvidia-nemotron")
            self.assertEqual(text, "nvidia script")
            self.assertEqual(len(calls), 3)
        finally:
            dpe._openai_chat = original_openai
            dpe._gemini_generate = original_gemini
            del os.environ["GROQ_API_KEY"]
            del os.environ["GEMINI_API_KEY"]
            del os.environ["NVIDIA_API_KEY"]

    def test_llm_no_keys(self):
        for key in ["GROQ_API_KEY", "GEMINI_API_KEY", "NVIDIA_API_KEY"]:
            os.environ.pop(key, None)
        with self.assertRaises(RuntimeError):
            dpe._llm("test prompt")

    def test_gemini_multiple_parts(self):
        response_data = json.dumps({
            "candidates": [{
                "content": {
                    "parts": [
                        {"text": "part one"},
                        {"text": ""},
                        {"text": "part two"},
                    ]
                }
            }]
        }).encode()

        os.environ["GEMINI_API_KEY"] = "test-key"
        try:
            with patch.object(dpe, "_urlopen",
                              return_value=FakeResponse(response_data)):
                result = dpe._gemini_generate("test prompt")
            self.assertEqual(result, "part one\npart two")
        finally:
            del os.environ["GEMINI_API_KEY"]

    def test_openai_list_of_parts(self):
        response_data = json.dumps({
            "choices": [{
                "message": {
                    "content": [
                        {"type": "text", "text": "part one"},
                        {"type": "text", "text": "part two"},
                    ]
                }
            }]
        }).encode()

        os.environ["GROQ_API_KEY"] = "test-key"
        try:
            with patch.object(dpe, "_urlopen",
                              return_value=FakeResponse(response_data)):
                result = dpe._openai_chat(
                    "https://api.groq.com/openai/v1/chat/completions",
                    "test-key", "openai/gpt-oss-120b", "test prompt")
            self.assertEqual(result, "part one\npart two")
        finally:
            del os.environ["GROQ_API_KEY"]

    def test_response_1mb_cap(self):
        big_data = b"x" * (1024 * 1024 + 1)
        response = FakeResponse(big_data)
        with self.assertRaises(RuntimeError):
            dpe._read_capped(response)

    def test_model_env_validation(self):
        os.environ["GROQ_MODEL"] = "invalid model!"
        try:
            with self.assertRaises(ValueError):
                dpe._resolve_model("GROQ_MODEL", "openai/gpt-oss-120b",
                                   dpe._OPENAI_LIKE_MODEL_RE, "GROQ_MODEL")
        finally:
            del os.environ["GROQ_MODEL"]

    def test_gemini_model_env_validation(self):
        os.environ["GEMINI_MODEL"] = "bad model!"
        try:
            with self.assertRaises(ValueError):
                dpe._resolve_model("GEMINI_MODEL", "gemini-2.5-flash",
                                   dpe._GEMINI_MODEL_RE, "GEMINI_MODEL")
        finally:
            del os.environ["GEMINI_MODEL"]

    def test_cross_host_redirect_blocked(self):
        handler = dpe._AuthSafeRedirectHandler()
        req = urllib.request.Request("https://api.example.com/v1/chat")
        with self.assertRaises(urllib.error.HTTPError):
            handler.redirect_request(req, None, 302, "Found", {},
                                     "https://evil.com/v1/chat")

    def test_same_host_redirect_allowed(self):
        handler = dpe._AuthSafeRedirectHandler()
        req = urllib.request.Request("https://api.example.com/v1/chat")
        # Should not raise; returns super().redirect_request(...)
        try:
            handler.redirect_request(req, None, 302, "Found", {},
                                     "https://api.example.com/v2/chat")
        except urllib.error.HTTPError:
            self.fail("same-host redirect should not be blocked")


class TestMisc(unittest.TestCase):
    def test_no_install_opener_side_effect(self):
        self.assertIsNot(dpe._OPENER, urllib.request._opener)

    def test_main_no_argv(self):
        module_path = dpe.__file__
        result = subprocess.run(
            [sys.executable, module_path],
            capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage", result.stderr.lower())

    def test_scrub_secrets_various(self):
        test_cases = [
            "sk-abc123def456ghi789",
            "token=abc123def456",
            "Bearer abc123def456",
            "AIzaFAKEC123def456ghi789",  # secret-scan:ignore-line
            "ghp_abc123def456ghi789",
            "gsk_abc123def456ghi789",
            "nvapi-abc123def456ghi789",
            "123456789:FAKEefGHIjklMNOpqrSTUvwxYZabcdefghijklmno",  # secret-scan:ignore-line
            "test@example.com",
            "+91-98765-43210",
            "9876543210",
        ]
        for secret in test_cases:
            text = f"my {secret} is here"
            scrubbed = dpe._scrub_secrets(text)
            self.assertNotIn(secret, scrubbed)
            self.assertIn("[REDACTED]", scrubbed)

    def test_hash_canonical(self):
        self.assertEqual(dpe._hash("cafe\u200B"), dpe._hash("cafe"))
        self.assertEqual(dpe._hash("cafe\u0301"), dpe._hash("café"))
        self.assertEqual(dpe._hash("test\u202A"), dpe._hash("test"))

    def test_hash_non_string_raises(self):
        with self.assertRaises(TypeError):
            dpe._hash(123)

    def test_validate_topic_control_chars(self):
        with self.assertRaises(ValueError):
            dpe._validate_topic("bad\x00topic")

    def test_validate_hook_control_chars(self):
        with self.assertRaises(ValueError):
            dpe._validate_hook("bad\x00hook")

    def test_validate_seed_bool(self):
        with self.assertRaises(TypeError):
            dpe._validate_seed(True)


if __name__ == "__main__":
    unittest.main()

```
