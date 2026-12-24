# Mercury draft — SONG-FULL-STRUCTURE — 15 Dec 2026

> Raw Mercury draft (low, ek-ek). Asal code apply NAHI. Apply lane asal code se verify karke, invented hissa reject karke jode.

Gap: Gaana default 60s hai, full song 150-180s chahiye par structure plan nahi. Lyrics section (mukhda/antara/chorus repeat) se duration plan ka draft, teaser alag, shabdon ki saafai barkarar.

---

# Channel Manager Draft — Gaana Duration GAP

**Channels:** SnapBakchod | RamTech Labs | FrameWala  
**Posting:** POSTING_ENABLED=false · POSTING_NOT_BEFORE=2026-12-17  
**Constraints:** No secrets · no card/bill route · no phone/laptop storage

---

## 1) जड़ की वजह (सबूत से)

**Saboot A — Default 60s:**  
`ace_payload_contract` mein `duration` optional hai, default 60s:  
> `"duration must be within 10..600 seconds (default 60)"`

Jab `duration` payload mein nahi hota, model 60s banata hai. Full song (150-180s) ke liye explicit `duration` chahiye.

**Saboot B — Structure plan missing:**  
`_ACE_ALLOWED_KEYS` mein `chorus_repeat` hai, lekin koi function lyrics sections (mukhda/antara/chorus) ko duration se map nahi karta. `arrange()` `__all__` mein listed hai par duration estimation se connected nahi.

**Saboot C — Teaser alag nahi:**  
Ek hi payload teaser aur full song dono ke liye use hota hai. Teaser (30-45s) aur full song (150-180s) alag structure chahiye.

---

## 2) Code Badlav Sketch (Asal Naam Se)

```python
# ── song_factory.py: arrange() — duration planning add ──
def arrange(lyrics, bpm=84, target_duration=165):
    """Lyrics sections se duration estimate karo (10..600s)."""
    seconds_per_bar = 240 / bpm  # 4/4 time
    
    # Structure: 60 bars ≈ 171s @ 84 BPM
    # Intro:4 | Mukhda:8 | Antara:16 | Chorus:8
    # Chorus_repeat:8 | Bridge:4 | Outro:4
    total_bars = 60
    return max(10, min(600, int(total_bars * seconds_per_bar)))


# ── ace_payload_contract: duration auto-set ──
# Current: duration = payload.get("duration")  → 60s default
# Proposed:
if "duration" not in payload:
    payload["duration"] = arrange(
        payload.get("lyrics", ""),
        bpm=payload.get("bpm", 84),
        target_duration=165,
    )


# ── Teaser alag payload (30-45s) ──
# teaser_payload = {
#     "model": ACE_MODEL,
#     "duration": 30,          # 30 ya 45
#     "lyrics": mukhda_only_lines,
#     "chorus_repeat": 1,      # full song mein 2
#     "bpm": 84,
# }
```

**Shabdon ki saafai:** `WORD_PRONUNCIATION` aur `LINE_PRONUNCIATION` maps **unchanged** — koi naya pronunciation add nahi.

---

## 3) Test List

| # | Input | Expected |
|---|-------|----------|
| 1 | `arrange("", bpm=84)` | 171s |
| 2 | `arrange("", bpm=120)` | 120s |
| 3 | `arrange("", bpm=40)` | 360s |
| 4 | `arrange("", bpm=240)` | 60s |
| 5 | `ace_payload_contract({})` | duration auto=171s |
| 6 | `ace_payload_contract({"duration": 30})` | pass (teaser) |
| 7 | `ace_payload_contract({"duration": 165})` | pass |
| 8 | `ace_payload_contract({"duration": True})` | reject (bool) |
| 9 | `ace_payload_contract({"duration": 5})` | reject (<10) |
| 10 | `ace_payload_contract({"duration": 601})` | reject (>600) |
| 11 | `ace_payload_contract({"chorus_repeat": 2})` | pass |
| 12 | Lyrics with control chars | reject (`_LYRICS_CONTROL_RE`) |

---

## 4) Behaviour Badlav (Owner Ko Batane Layak)

1. **Breaking:** Duration default 60s → auto-calculate (~171s @ 84 BPM). Clients jo `duration` nahi dete, unke songs lambay ho jayenge.
2. **Cost:** Lambi duration = ~2.5-3x compute/cost per song.
3. **Teaser vs full:** Ab alag-alag payload chahiye. Existing pipeline jo ek payload dono ke liye use karti hai, usme change karna padega.
4. **Posting:** POSTING_ENABLED=false — jab tak tests pass + owner approve, koi channel post nahi karega.

---

## 5) NOT VERIFIED

⚠️ **Ye draft VERIFIED nahi hai.**
- `arrange()` ka current implementation nahi dekha — sirf `__all__` mein naam hai
- `ace_payload_contract` ka full source nahi dekha — sirf validation snippets mile
- `resolve_ace_fn_index` behavior confirm nahi kiya
- Real API/device test nahi kiya
- Duration change ke side-effects (audio quality, latency) verify nahi hue

**Agla step:** Full source review → unit tests → staging deploy → owner sign-off.
