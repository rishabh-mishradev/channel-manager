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
import hashlib, json, os, random, urllib.request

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

try:
    from brand_bible import load_bible as _load_bible
    BRAND_BIBLE = {k: {"tone": v["tone"], "visual": v["visual"], "cta": v["cta"],
                       "forbidden": v["forbidden"]}
                   for k, v in _load_bible()["channels"].items()}
except Exception:
    BRAND_BIBLE = _FALLBACK_BRAND_BIBLE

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

def _hash(text):
    return hashlib.sha256(text.strip().lower().encode()).hexdigest()[:16]

def analytics_weight(analytics):
    """Pichhle 14 din: winner format ko zyada wazan, flop ko kam."""
    if not analytics:
        return "analytics abhi nahi — pehle hafte ka data aate hi seekhega"
    best = max(analytics, key=lambda a: (a.get("views", 0) + 20 * a.get("shares", 0)
                                         + 20 * a.get("saves", 0)))
    return f"winner DNA: {best.get('title','?')} ({best.get('views',0)} views) — usi hook andaaz par naya angle"

def local_generate(channel, topic, analytics=None, history=None, seed=None,
                   hook=None):
    """hook: hook_rotation.next_hook() ka nateeja (dict) ya hook_line
    string. Hook prompt + hash dono mein jata hai — rotation badla toh
    prompt bhi asal mein badla, sirf naam ka hook nahi (14 Dec fix:
    pehle hook rotation nightly prompt se juda hi nahi tha aur seed
    topic+channel pakka hone se har raat wahi combo/hash banta tha)."""
    if channel not in BRAND_BIBLE:
        raise ValueError(f"channel galat: {channel}")
    rng = random.Random(seed if seed is not None else _hash(topic + channel))
    b, blocks = BRAND_BIBLE[channel], BLOCKS[channel]
    combo = {k: rng.choice(v) for k, v in blocks.items()}
    hook_line = hook.get("hook_line") if isinstance(hook, dict) else hook
    hook_id = hook.get("hook_id") if isinstance(hook, dict) else None
    hook_part = (f"Hook line (pehli line yahi andaaz): {hook_line}. "
                 if hook_line else f"Hook: {combo['hook']}. ")
    prompt = (f"[{channel}] Topic: {topic}. {hook_part}Mood: {combo['mood']}. "
              f"Camera: {combo['camera']}. Visual niyam: {b['visual']}. "
              f"Tone: {b['tone']}. CTA: {b['cta']}. BAN: {', '.join(b['forbidden'])}.")
    h = _hash(prompt)
    repeat = h in (history or [])
    out = {"channel": channel, "topic": topic, "prompt": prompt, "hash": h,
           "repeat_90d": repeat, "source": "local-dynamic-engine",
           "combo": combo,
           "analytics_note": analytics_weight(analytics or []),
           "visual_rule": b["visual"], "forbidden": b["forbidden"]}
    if hook_line:
        out["hook_line"] = hook_line
    if hook_id:
        out["hook_id"] = hook_id
    return out

def _openai_chat(url, key, model, prompt):
    req = urllib.request.Request(url, data=json.dumps(
        {"model": model, "messages": [{"role": "user", "content": prompt}]}).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())["choices"][0]["message"]["content"]

def _llm(prompt):
    """Chotu ka dimaag: Groq -> Gemini -> NVIDIA Nemotron fallback.
    Ek fail ho toh agla; key env se, code mein kabhi nahi. Madhav ki
    keys alag hain — yahan sirf channel-manager wali keys aati hain."""
    errors = []
    groq = os.environ.get("GROQ_API_KEY")
    if groq:
        try:
            return "groq", _openai_chat("https://api.groq.com/openai/v1/chat/completions",
                groq, os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b"), prompt)
        except Exception as e:
            errors.append(f"groq: {e}")
    gem = os.environ.get("GEMINI_API_KEY")
    if gem:
        try:
            model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
            req = urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                data=json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode(),
                headers={"Content-Type": "application/json", "x-goog-api-key": gem})
            with urllib.request.urlopen(req, timeout=60) as r:
                d = json.loads(r.read())
                return "gemini", d["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            errors.append(f"gemini: {e}")
    nv = os.environ.get("NVIDIA_API_KEY")
    if nv:
        try:
            return "nvidia-nemotron", _openai_chat(
                "https://integrate.api.nvidia.com/v1/chat/completions", nv,
                os.environ.get("NVIDIA_MODEL", "nvidia/nemotron-3-super-120b-a12b"), prompt)
        except Exception as e:
            errors.append(f"nvidia: {e}")
    raise RuntimeError("koi LLM key kaam nahi ki: " + ("; ".join(errors) or "GROQ/GEMINI/NVIDIA key env mein nahi"))

def generate(channel, topic, analytics=None, history=None, seed=None,
             use_llm=True, hook=None, max_attempts=40):
    """Dedupe asal mein: hash history mein ho toh seed badal-badal kar
    naya combo dhoondho (LLM call se PEHLE, quota ek hi baar jale).
    Pehle repeat par wahi prompt warning ke saath wapas jata tha aur
    nightly use phir bhi bhej deta tha. Saare combo khatm ho jayein
    tabhi repeat_90d=True + warning milega — woh sach hai, chhupa nahi."""
    history = list(history or [])
    base = None
    for attempt in range(max(1, max_attempts)):
        s = seed if attempt == 0 else f"{seed if seed is not None else topic + channel}#{attempt}"
        cand = local_generate(channel, topic, analytics, history, s,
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
            base.update(source="local-dynamic-engine", llm_error=str(e))
    return base

if __name__ == "__main__":
    import sys
    print(json.dumps(generate(sys.argv[1], " ".join(sys.argv[2:]) or "naya topic"),
                     ensure_ascii=False, indent=2))
