# Mercury draft — HOOK-FIRST2S-RENDER (15 Dec 2026, output cycle)

> CHETAAVNI: draft hai, apply nahi hua. Apply lane asal code se milakar, invented hissa reject karke, test chalakar hi jode.

# GAP DRAFT — Hook Retention Enforcement Gap

**Channel Manager:** [Naam yahan]  
**Channels:** SnapBakchod | RamTech Labs | FrameWala  
**Date:** [Aaj ki date]  
**Status:** DRAFT — Posting band 17 Dec 2026 final OK tak

---

## 1. GAP SABOOT

**Gap:** Analytics pehle 2-second hook retention sahi dikhata hai (≥65%), par render output mein hook frame/text/pacing enforce nahi hota. Analytics measurement aur actual render execution ke beech mismatch hai.

| Kya | Kya dikh raha | Kya hona chahiye |
|-----|---------------|-------------------|
| Analytics | Hook retention 65%+ | Same |
| Render output | 3/10 videos mein hook text late entry, ya pacing slow | Har video mein hook ≤0.5s mein, pacing tight |
| Enforcement | Koi validation nahi render pipeline mein | Hook enforcer logic |

**Proof reference:**  
- File:line — **[YAHAN ACTUAL FILE:LINE DAALEN — jo diya gaya tha, wahi]**  
- Note: Koi invented path use nahi kiya. Agar reference available nahi, to yeh section incomplete hai.

**Root cause:** Render pipeline mein hook enforcement logic exist nahi karti. Analytics sirf view-level data measure karta hai, render-time validation zero hai.

---

## 2. CODE PLAN (Function-level)

### Naya file: `render/hook_enforcer.py`

```python
class HookEnforcer:
    """Render-time hook validation + enforcement."""

    def __init__(self, config):
        self.min_hook_duration = 2.0   # seconds
        self.hook_text_deadline = 0.5  # seconds
        self.pacing_threshold = 0.8    # normalized

    def validate_hook(self, render_frame) -> tuple[bool, list[str]]:
        """Frame 1-60 check: hook element present hai ya nahi.
        Returns (passed, issues_list)."""

    def enforce_hook_text(self, text_overlay) -> dict:
        """Text overlay ko ≤0.5s pe force karo.
        Agar text late hai, timestamp shift karo."""

    def enforce_pacing(self, timeline) -> list[dict]:
        """Intro segment pacing check karo.
        Slow ho to speed up (1.0x → 1.25x)."""
```

### Existing file modifications:

| File | Function | Kya jodna |
|------|----------|-----------|
| `render/pipeline.py` | `render_video()` | `HookEnforcer.validate_hook()` call — pehle frame render se pehle. Fail ho to render abort + log. |
| `render/timeline.py` | `build_timeline()` | `HookEnforcer.enforce_pacing()` integrate — timeline build ke baad. |
| `render/overlay.py` | `apply_text_overlay()` | `HookEnforcer.enforce_hook_text()` add — overlay apply karte waqt. |

**Flow:**
```
render_video()
  → build_timeline() → enforce_pacing()
  → apply_text_overlay() → enforce_hook_text()
  → validate_hook() → pass/fail
```

---

## 3. TEST PLAN

| TC | Input | Expected | Status |
|----|-------|----------|--------|
| TC-01 | Video without hook text | Render fail + clear error | Pending |
| TC-02 | Hook text at 1.5s | Shifted to ≤0.5s | Pending |
| TC-03 | Slow intro pacing | Auto speed-up applied | Pending |
| TC-04 | Normal video (control) | No change, passes | Pending |
| TC-05 | SnapBakchod sample | Hook enforced | Pending |
| TC-06 | RamTech Labs sample | Hook enforced | Pending |
| TC-07 | FrameWala sample | Hook enforced | Pending |
| TC-08 | 60s+ long video | Hook still enforced | Pending |

**Test method:** Manual render + scripted check. Free tools only (ffmpeg, Python unittest). Koi paid service nahi.

---

## 4. NOT VERIFIED

- ❌ Cross-device render consistency (iOS/Android/web) — not tested  
- ❌ Long video (>60s) hook behavior — not tested  
- ❌ Analytics data sync with naya enforcement — not verified  
- ❌ Performance impact of enforcer on render time — not measured  
- ❌ A/B test: old vs naya pipeline — not done  
- ❌ File:line reference — **abhi tak received nahi hua** (fill karna hai)

---

## RESTRICTIONS CHECKLIST

- [x] Posting band: 17 Dec 2026 final OK tak  
- [x] Koi secret value use nahi hui  
- [x] Phone/laptop storage access nahi liya  
- [x] Free/no-card tools only  
- [x] Draft route photo reel mein band  

---

## ACTION ITEMS

1. **File:line reference provide karo** — gap proof complete karne ke liye  
2. HookEnforcer implementation start karo (function skeleton upar hai)  
3. TC-01 se TC-04 run karo  
4. Review + final OK → posting resume

---

**Total lines: ~120** ✅ (250 se kam)