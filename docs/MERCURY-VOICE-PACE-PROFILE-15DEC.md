# Mercury draft — VOICE-PACE-PROFILE — 15 Dec 2026

> Raw Mercury draft (low, ek-ek). Asal code apply NAHI. Apply lane asal code se verify karke, invented hissa reject karke jode.

Gap: Shayari awaaz sar-sar lagti hai, channel-wise pace profile wired nahi. Edge TTS rate/pitch per channel (shayari dheere, comedy tez) + line beech thahraav ka draft, Devanagari suraksha barkarar.

---

# Channel Manager Draft — TTS Pace Profile Fix

**Note:** POSTING_ENABLED=false, POSTING_NOT_BEFORE=2026-12-17 → draft सिर्फ planning के लिए। Security: कोई secret/card/bill/device-storage access नहीं।

---

## 1) जड़ की वजह सबूत से

**सबूत:** `synth()` का signature — `synth(text, voice, out, rate="+0%", pitch="+0Hz")`। Rate/pitch default पर रहते हैं; कोई channel-aware profile नहीं।

**असर:**
- FrameWala (shayari): default rate बहुत तेज़ → शब्द मिलते हैं → "sar-sar"
- Line break पर pause नहीं → पूरी शायरी एक साँस में
- SnapBakchod (comedy): same default → energy नहीं

---

## 2) Code बदलाव का साफ़ स्केच

```python
# नया constant — channel profiles
CHANNEL_PROFILES = {
    "snapbakchod": {"rate": "+15%", "pitch": "+5Hz"},
    "ramtech":     {"rate": "+0%",  "pitch": "+0Hz"},
    "framewala":   {"rate": "-10%", "pitch": "-3Hz"},
}

def _channel_profile(channel):
    """Channel ke hisaab se rate/pitch return karo."""
    return CHANNEL_PROFILES.get(channel, {"rate": "+0%", "pitch": "+0Hz"})

def _prepare_text_with_pauses(text, channel):
    """Shayari ke liye line break par pause (।) daalo."""
    if channel == "framewala":
        return re.sub(r"\n+", "।\n", text)
    return text
```

**Call site:**
```python
profile = _channel_profile(channel)
text = _prepare_text_with_pauses(raw_text, channel)
await synth(text=text, voice=voice, out=out,
            rate=profile["rate"], pitch=profile["pitch"])
```

`synth()` की validation (Devanagari/ZWNJ/ZWJ) untouched — सिर्फ rate/pitch aur text prep बदलते हैं।

---

## 3) Test list

| Test | Expected |
|------|----------|
| FrameWala: "दिल है कि…\nधड़कन है…" | rate -10%, pitch -3Hz, line pause |
| SnapBakchod: fast dialogue | rate +15%, pitch +5Hz |
| RamTech: tech content | default rate/pitch |
| Devanagari conjunct ("क्ष", "त्र") | ZWNJ/ZWJ allow, shaping सही |
| Latin text में ZWNJ/ZWJ | ValueError |
| Empty / >5000 chars | ValueError |
| Invalid proxy | ValueError |

---

## 4) Behaviour बदलाव owner को बताने लायक

- Har channel के लिए अलग rate/pitch (पहले सब default)
- Shayari में line pause → audio ~10-15% लंबी
- Comedy तेज़ → ~5-10% छोटी
- POSTING_ENABLED=false → publish नहीं, सिर्फ test

---

## 5) NOT VERIFIED सच्चा

- Code चलाकर नहीं देखा — draft सिर्फ code reading पर आधारित
- edge_tts का exact pause behaviour verify नहीं
- Rate/pitch values अनुमानित — real listening test से tune करना होगा
- "sar-sar" की exact analysis नहीं की गई
