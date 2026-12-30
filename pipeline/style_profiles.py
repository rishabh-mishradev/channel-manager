"""Style-profile ingest (18 Dec 2026, Rishabh ke diye JSON).

Teen channel ke reference-reel analysis pipeline/style_profiles/
mein hain: ramtech (14 reel), snapbakchod (19), framewala (28,
26 played). Generation inhe asal mein istemal kare:
- master_template_family hafta+slot se ghume, har channel alag
- no_repeat_rules job ke saath jayein
- fingerprint hash se same-type repeat pakda jaye
File na mile/kharab ho toh khaali jawab, generation rukegi nahi,
jhootha template nahi banega.
"""
import hashlib
import json
import os
import re

# Pehchan guard (30 Dec jad-fix): style JSON reference analysis se
# aaya tha aur generation-facing fields mein brand-bible se takra
# raha tha (Snap "2D cartoon", FrameWala lyric illustration) —
# teeno channel ek jaise lagne ki ek jad yahi thi. Ab banned
# style positive roop mein kisi generation field mein ho toh woh
# field generation tak jayegi hi nahi (fail-closed, jhootha
# template nahi banega). "kabhi nahi/BAN/not" wala ban-zikr chalega.
_BANNED_STYLE = ("cartoon", "anime", "painting", "illustration",
                 "2d animation", "lyric illustration")


def _banned_positive(text):
    low = str(text or "").lower()
    for word in _BANNED_STYLE:
        for m in re.finditer(r"(?<![\w-])" + re.escape(word) +
                             r"(?![\w-])", low):
            window = low[max(0, m.start() - 30):m.end() + 40]
            if re.search(r"\b(not|no|never|kabhi nahi|ban|band)\b",
                         window):
                continue
            return word
    return None


def _safe_field(text, cap):
    """Generation field: banned style positive ho toh khaali."""
    text = str(text or "")[:cap]
    return "" if _banned_positive(text) else text

_FILES = {"ramtech": "ramtech.json", "snap": "snapbakchod.json",
          "snapbakchod": "snapbakchod.json",
          "editing": "framewala.json", "framewala": "framewala.json"}
_CACHE = {}


def load_profile(channel):
    name = _FILES.get(str(channel or "").strip().lower())
    if not name:
        return None
    if name not in _CACHE:
        path = os.path.join(os.path.dirname(__file__),
                            "style_profiles", name)
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            _CACHE[name] = data if isinstance(data, dict) else None
        except Exception:
            _CACHE[name] = None
    return _CACHE[name]


def _rotation(week_key, slot, total):
    try:
        week = int(str(week_key)[-2:])
    except (TypeError, ValueError):
        week = 0
    return (week * 7 + int(slot)) % total if total else 0


def pick_template(channel, week_key, slot, topic="",
                  used_fingerprints=None, used_signatures=None):
    """Template family chuno; fingerprint repeat ho toh agli.

    used_signatures: pichhli 60 reel ke effect signature (ledger
    se) — wahi signature dobara nahi aayega, slot aage ghuma kar
    naya combination banega (50-60 reel effect cooldown asal
    mein, sirf ghoshna nahi)."""
    profile = load_profile(channel)
    if not profile:
        return None
    families = [f for f in profile.get("master_template_family") or []
                if isinstance(f, dict) and f.get("family")]
    if not families:
        return None
    used = set(used_fingerprints or ())
    start = _rotation(week_key, slot, len(families))
    for step in range(len(families)):
        fam = families[(start + step) % len(families)]
        raw = "|".join([str(channel), str(fam.get("family")),
                        str(topic or ""), str(week_key)])
        fingerprint = hashlib.sha256(raw.encode()).hexdigest()[:16]
        if fingerprint in used:
            continue
        detail = style_detail(channel, week_key, slot, topic,
                              used_signatures=used_signatures)
        return {"style_template_family": fam.get("family"),
                "style_template_rules": _safe_field(
                    fam.get("rules"), 600),
                "style_fingerprint": fingerprint,
                "style_no_repeat": profile.get("no_repeat_rules") or {},
                "style_profile_channel": profile.get("channel"),
                "style_profile_reels": len(profile.get("reels") or []),
                **detail}
    return None


def _effect_signature(channel, profile, week_key, slot, topic):
    """effect_bank_axes se deterministic signature; cooldown ke liye.

    Har axis ka index hash se chuna jata hai taaki combination
    (lakhon mein) har hafta/slot/topic par alag bane, repeat
    signature ledger se pakda jaye.
    """
    axes = profile.get("effect_bank_axes") or {}
    parts = []
    for name in sorted(axes):
        count = axes[name]
        if name == "note" or not isinstance(count, int) or count <= 0:
            continue
        raw = "|".join([str(channel), name, str(week_key),
                        str(slot), str(topic or "")])
        idx = int(hashlib.sha256(raw.encode()).hexdigest()[:8], 16)
        parts.append(f"{name}:{idx % count}")
    return "|".join(parts)


def style_detail(channel, week_key, slot, topic="",
                 used_signatures=None):
    """Naye detail JSON (18 Dec) ka generation detail.

    families ghumti hain, prompt_template/caption_tareeka/
    render_specs job ke saath jate hain taaki script/photo/
    caption banane wala inhe asal mein istemal kare.
    """
    profile = load_profile(channel)
    if not profile:
        return {}
    families = [f for f in profile.get("families") or []
                if isinstance(f, dict) and f.get("name")]
    detail = {}
    if families:
        start = _rotation(week_key, slot + 3, len(families))
        fam = families[start]
        detail["style_family"] = fam.get("name")
        detail["style_family_tareeka"] = _safe_field(
            fam.get("tareeka"), 600)
        for key in ("hook", "cta", "font", "audio", "palette",
                    "transition", "script", "sach", "galti"):
            if fam.get(key) and not _banned_positive(
                    str(fam[key])):
                detail[f"style_family_{key}"] = fam[key]
    _pt = _safe_field(profile.get("prompt_template"), 600)
    if _pt:
        detail["style_prompt_template"] = _pt
    _ct = _safe_field(profile.get("caption_tareeka"), 300)
    if _ct:
        detail["style_caption_tareeka"] = _ct
    method = profile.get("common_method") or {}
    if method.get("render_specs"):
        detail["style_render_specs"] = method["render_specs"]
    if method.get("method_not_copy"):
        detail["style_method_not_copy"] = str(
            method["method_not_copy"])[:400]
    sig = _effect_signature(channel, profile, week_key, slot, topic)
    _used_sig = set(used_signatures or ())
    _try = 0
    while sig and sig in _used_sig and _try < 120:
        _try += 1
        sig = _effect_signature(channel, profile, week_key,
                                slot + _try * 101, topic)
    if sig:
        detail["style_effect_signature"] = sig
        detail["style_effect_cooldown"] = 60
    return detail
