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
                  used_fingerprints=None):
    """Template family chuno; fingerprint repeat ho toh agli."""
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
        return {"style_template_family": fam.get("family"),
                "style_template_rules": str(fam.get("rules") or "")[:600],
                "style_fingerprint": fingerprint,
                "style_no_repeat": profile.get("no_repeat_rules") or {},
                "style_profile_channel": profile.get("channel"),
                "style_profile_reels": len(profile.get("reels") or []),
                **style_detail(channel, week_key, slot, topic)}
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


def style_detail(channel, week_key, slot, topic=""):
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
        detail["style_family_tareeka"] = str(
            fam.get("tareeka") or "")[:600]
        for key in ("hook", "cta", "font", "audio", "palette",
                    "transition", "script", "sach", "galti"):
            if fam.get(key):
                detail[f"style_family_{key}"] = fam[key]
    if profile.get("prompt_template"):
        detail["style_prompt_template"] = str(
            profile["prompt_template"])[:600]
    if profile.get("caption_tareeka"):
        detail["style_caption_tareeka"] = str(
            profile["caption_tareeka"])[:300]
    method = profile.get("common_method") or {}
    if method.get("render_specs"):
        detail["style_render_specs"] = method["render_specs"]
    if method.get("method_not_copy"):
        detail["style_method_not_copy"] = str(
            method["method_not_copy"])[:400]
    sig = _effect_signature(channel, profile, week_key, slot, topic)
    if sig:
        detail["style_effect_signature"] = sig
        detail["style_effect_cooldown"] = 60
    return detail
