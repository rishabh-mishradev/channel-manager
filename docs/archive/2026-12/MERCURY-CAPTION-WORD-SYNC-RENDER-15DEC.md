# Mercury draft — CAPTION-WORD-SYNC-RENDER (15 Dec 2026, output cycle)

> CHETAAVNI: draft hai, apply nahi hua. Apply lane asal code se milakar, invented hissa reject karke, test chalakar hi jode.

# Channel Manager Draft — Gap Analysis

**Date:** 16 Dec 2026  
**Channels:** SnapBakchod | RamTech Labs | FrameWala  
**Status:** DRAFT — posting band 17 Dec 2026 se final OK tak

---

## 1. Gap Saboot

**File:** `reel_factory.py`  
**Line:** 775  
**Gap:** Word caption timing sync — estimated vs asal voice sync mismatch. Sar-sar pace (fast-paced editing) ke chalte captions voice se pehle/baad mein dikhte hain. Render QA gap bhi hai — output render ke baad sync verify nahi hota.

**Observed behavior:**
- Caption estimated duration = voice segment duration se chhota/lamba
- Fast cuts mein caption swap voice ke mid-sentence mein ho jata hai
- Render output mein QA check missing — no post-render sync validation

---

## 2. Code Plan (function-level)

`reel_factory.py` mein ye changes propose hain:

### 2.1 `estimate_caption_duration()` — line ~775 ke around
- **Current:** static estimate (shayad character count based)
- **Fix:** voice segment ke actual duration se caption duration derive karo
- **Logic:** `caption_duration = voice_segment_end - voice_segment_start`
- **Edge case:** agar voice segment absent → fallback to character-based estimate

### 2.2 `sync_captions_to_audio()` — naya function
- Input: caption list + audio track timeline
- Output: adjusted caption timestamps
- Check: har caption ka start/end voice segment ke andar hona chahiye
- Agar overlap → caption ko compress/split karo

### 2.3 `render_qa_check()` — naya function
- Render ke baad run hoga
- Video frame timestamps vs caption timestamps verify karo
- Mismatch > 150ms → flag as FAIL
- Output: QA report (pass/fail + mismatch offsets)

---

## 3. Test Plan

| Test ID | Scenario | Expected |
|----------|----------|----------|
| T1 | Normal voice segment, 1 caption | Caption duration = voice duration |
| T2 | Fast-paced cut (sar-sar) | Caption swap voice end ke baad |
| T3 | No audio track | Fallback estimate, no crash |
| T4 | Voice segment 2x caption text | Caption split into 2 parts |
| T5 | Render QA — forced mismatch | QA report flags FAIL |
| T6 | Render QA — correct sync | QA report PASS |

**Manual test:** 3 channels par 1 test reel each — voice-over ke saath captions manually verify karo.

---

## 4. NOT VERIFIED (kya rahega)

- ❌ Real device rendering (phone/tablet) — storage access band hai, device par render test nahi ho payega
- ❌ Long-form reels (>60s) — abhi sirf short clips test kiye jayenge
- ❌ Multi-language voice sync — sirf Hindi/English test hoga
- ❌ Instagram/YouTube final delivery pipeline — platform-specific render settings verify nahi hue

---

## 5. Niyam Compliance Check

| Niyam | Status |
|--------|--------|
| Posting band 17 Dec 2026 se | ✅ Draft mein noted |
| Koi secret value nahi | ✅ Code plan mein koi hardcoded secret nahi |
| Phone/laptop storage nahi | ✅ Test plan mein device storage access nahi |
| Free/no-card only | ✅ Koi paid tool/service reference nahi |
| Draft route photo reel mein band | ✅ Sirf video reel gap covered |

---

**Next step:** Code review → fix implement → T1-T6 test → QA pass → final OK → posting resume.

**Draft ends here.** Approval chahiye.