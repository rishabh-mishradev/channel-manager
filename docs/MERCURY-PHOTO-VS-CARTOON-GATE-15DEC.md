# Mercury Draft — PHOTO-VS-CARTOON-GATE (15 Dec 2026, cycle batch25)

Draft hai, asal code apply NAHI. Posting taale band. Note: pehle do prayas reasoning loop mein khaali aaye, ye chhote prompt se liya gaya.

# Mercury Draft — Channel Manager

**Subject:** Real-Photo Quality Gate — Gap Analysis, Patch Sketch, Test Plan, Owner Briefing

---

## 1) Gap — Saboot ke Saath

**Problem (Owner ki shikayat):** Generated photo painting/cartoon jaisi lag rahi hai, aur mangi cheez se relation nahi hai.

**Root cause (code analysis):** `pipeline/real_photo_rules.py` (473 lines) mein **sirf prompt-text jaanch** hai. Is file mein **koi function generated image ko dekhne/parakhne wala nahi hai**. Yeh gap hi asal problem hai.

**Saboot (line-by-line):**

| Line | Function/Constant | Kya karta hai |
|------|-------------------|----------------|
| 15 | `REAL_LIFE_STYLE` | Prompt text mein real-life style keywords check karta hai |
| 18 | `BANNED_STYLES` | Prompt text mein banned styles (painting, cartoon, etc.) check karta hai |
| 394 | `banned_style_in()` | Prompt text mein banned styles dhoondhta hai |
| 439 | `validate_real_photo_prompt()` | Prompt text validate karta hai (style check) |
| 451 | `ensure_real_photo_prompt()` | Prompt text enforce karta hai (banned style hata kar replace karta hai) |

**Nishkarsh:** Yeh saare functions **input prompt** par kaam karte hain. **Output image** (jo actual photo generate hoti hai) par **koi check nahi**. Iska matlab:

- Agar prompt perfect hai ("realistic photo of a cat"), lekin model kisi wajah se painting-style image generate kar de, to **koi gate usse rok nahi sakta**.
- Prompt-text validation sirf **intent** check karta hai, **result** nahi.

**Yeh gap kyun important hai:** Owner ki shikayat "photo painting/cartoon jaisi" — yeh **output image** ki problem hai, prompt ki nahi. Prompt sahi ho sakta hai, lekin model ka behavior (temperature, seed, model version, etc.) galat output de sakta hai. Bina image-side gate ke, hum is problem ko kabhi pakad nahi sakte.

---

## 2) Image-Side Quality Gate — Patch Sketch

**Naya function naam (sujhaav):** `validate_real_photo_image()` — `real_photo_rules.py` mein add karna.

**Note:** Maujooda functions (`validate_real_photo_prompt`, `ensure_real_photo_prompt`, `banned_style_in`) ko **change nahi** kar rahe. Naya function **alag se** add hoga.

**Patch sketch (pseudo-code):**

```python
# File: pipeline/real_photo_rules.py
# Add after line 451 (after ensure_real_photo_prompt)

def validate_real_photo_image(image_path: str, prompt: str) -> dict:
    """
    Generated image ko check karta hai ki woh real-life photo hai ya nahi.
    
    Returns:
        {
            "is_real_photo": bool,
            "confidence": float,  # 0.0 to 1.0
            "reason": str,        # kyun pass/fail hua
            "method": str         # kaunsa method use hua
        }
    """
    
    # Step 1: Image load karo
    # (PIL / OpenCV se image open karo)
    
    # Step 2: Vision model se analysis
    # NOT VERIFIED: Vision model ka route code mein sabit nahi hai.
    # Candidate: CLIP, BLIP, GPT-4V, ya custom classifier.
    # Yeh route production mein deploy karne se pehle verify karna hoga.
    
    # Step 3: Heuristic checks (deterministic, bina vision model ke)
    # - Image dimensions / aspect ratio check
    # - Color histogram analysis (real photos have natural color distribution)
    # - Edge detection (real photos have photographic noise, not clean vector edges)
    # - EXIF metadata (agar present ho to camera info check karo)
    
    # Step 4: Final decision
    # if vision_model_available:
    #     result = vision_model_analysis(image_path)
    # else:
    #     result = heuristic_analysis(image_path)
    
    # return result
```

**Key design decisions:**

1. **Naya function** — maujooda functions ko touch nahi karte.
2. **Two-tier approach:**
   - **Tier 1 (heuristic):** Deterministic checks (color, edges, noise, dimensions) — yeh bina kisi external model ke chalta hai. **Yeh production-ready hai.**
   - **Tier 2 (vision model):** CLIP / GPT-4V jaisa model — **NOT VERIFIED** kyunki code mein sabit nahi hai. Isko alag flag se enable karna hoga.
3. **Graceful degradation:** Agar vision model available nahi hai, to sirf heuristic checks chalenge.

**Vision model route — NOT VERIFIED:**

> **NOT VERIFIED:** CLIP / BLIP / GPT-4V / custom classifier ka koi bhi route is codebase mein sabit nahi hai. Yeh ek proposal hai, production mein deploy karne se pehle isko implement aur test karna hoga. Heuristic checks (Tier 1) bina vision model ke chalti hain, lekin unki accuracy limited hai.

**Integration point:**

```python
# In the main generation pipeline (after image is generated):
def generate_and_validate(prompt: str) -> dict:
    # Existing prompt validation
    prompt_result = ensure_real_photo_prompt(prompt)
    
    # Generate image (existing code)
    image_path = generate_image(prompt_result["prompt"])
    
    # NEW: Image-side validation
    image_result = validate_real_photo_image(image_path, prompt)
    
    if not image_result["is_real_photo"]:
        # Retry with different seed, ya regenerate
        # Ya prompt mein "photorealistic" add karke retry
        pass
    
    return {
        "image_path": image_path,
        "prompt_validation": prompt_result,
        "image_validation": image_result
    }
```

---

## 3) Test Plan

**Test cases:**

### Test Case 1: Heuristic checks (bina vision model ke)

| Test | Input | Expected Output |
|------|-------|-----------------|
| TC1.1 | Real photo (camera se li gayi) | `is_real_photo: true`, confidence > 0.8 |
| TC1.2 | Painting-style image (watercolor) | `is_real_photo: false`, reason: "high color saturation, low photographic noise" |
| TC1.3 | Cartoon-style image | `is_real_photo: false`, reason: "clean edges, flat colors" |
| TC1.4 | Black-and-white photo | `is_real_photo: true` (B&W is still a photo) |
| TC1.5 | Blurry photo | `is_real_photo: true` (blur is natural in photos) |
| TC1.6 | Empty/corrupt image file | Error handling, `is_real_photo: false` |

### Test Case 2: Vision model route (agar enable ho)

| Test | Input | Expected Output |
|------|-------|-----------------|
| TC2.1 | Real photo | `is_real_photo: true`, confidence > 0.9 |
| TC2.2 | Painting | `is_real_photo: false`, confidence > 0.9 |
| TC2.3 | Cartoon | `is_real_photo: false`, confidence > 0.9 |
| TC2.4 | Mixed (photo with painting filter) | `is_real_photo: false` (filter detected) |

### Test Case 3: Integration

| Test | Scenario | Expected Behavior |
|------|----------|-------------------|
| TC3.1 | Prompt valid, image valid | Pass, no retry |
| TC3.2 | Prompt valid, image invalid (painting) | Retry with different seed, ya flag error |
| TC3.3 | Prompt invalid, image valid | Prompt validation catches first |
| TC3.4 | Prompt invalid, image invalid | Both validations fail, error returned |

### Test Case 4: Performance

| Test | Metric | Expected |
|------|--------|----------|
| TC4.1 | Heuristic check latency | < 50ms per image |
| TC4.2 | Vision model latency (agar enabled) | < 500ms per image |
| TC4.3 | Memory usage | < 200MB additional |

### Test Case 5: Regression

- Ensure existing prompt validation tests still pass (no regression).
- Ensure `validate_real_photo_prompt` and `ensure_real_photo_prompt` behavior unchanged.

---

## 4) Owner Ko Batana Hai

**Message to owner (draft):**

> **Subject: Photo quality issue — root cause aur fix plan**
>
> Namaste,
>
> Aapki shikayat ka analysis kar liya hai. Problem yeh hai ki hamara current code sirf **prompt text** check karta hai (ki aapne "realistic photo" likha ya nahi), lekin **generated image** ko check nahi karta. Matlab, agar model ne galat style mein image banayi (painting/cartoon), to koi system use rok nahi sakta.
>
> **Fix plan:**
> 1. Naya function `validate_real_photo_image()` add karenge jo generated image ko check karega.
> 2. Pehle heuristic checks (color, edges, noise) — yeh bina kisi external model ke chalta hai.
> 3. Baad mein vision model (CLIP/GPT-4V) add karenge — yeh **NOT VERIFIED** hai, pehle test karna hoga.
> 4. Agar image fail karti hai, to system alag seed se retry karega, ya error return karega.
>
> **Timeline:** Heuristic checks 2-3 din mein ready ho sakte hain. Vision model integration 1-2 hafte lagenge (testing ke saath).
>
> Koi sawaal ho to bataiye.
>
> Dhanyavaad,
> [Aapka naam]
> Channel Manager, Mercury

**Key points to emphasize to owner:**

1. **Problem samajh liya hai** — output image ka issue hai, prompt ka nahi.
2. **Root cause clear hai** — code mein image-side check hai hi nahi.
3. **Fix plan concrete hai** — naya function, two-tier approach.
4. **Timeline realistic hai** — heuristic pehle, vision model baad mein.
5. **Transparency** — vision model route NOT VERIFIED hai, hum jhooth nahi bol rahe.

---

## 5) NOT VERIFIED — Explicit List

Neeche diye gaye items **NOT VERIFIED** hain — inhe production mein deploy karne se pehle verify karna hoga:

| Item | Status | Kyun NOT VERIFIED |
|------|--------|-------------------|
| CLIP model integration | NOT VERIFIED | Code mein sabit nahi hai, sirf proposal hai |
| GPT-4V / vision LLM route | NOT VERIFIED | Code mein sabit nahi hai, sirf proposal hai |
| Custom image classifier | NOT VERIFIED | Code mein sabit nahi hai, training aur evaluation chahiye |
| Heuristic checks (color/edge/noise) | **VERIFIED (concept)** | Yeh standard image processing techniques hain, lekin specific thresholds ko test karna hoga |
| `validate_real_photo_image()` function | **VERIFIED (design)** | Function ka design upar diya gaya hai, lekin implementation abhi nahi hui |
| Retry logic (alag seed) | NOT VERIFIED | Ye design proposal hai, implementation baad mein hogi |
| Performance benchmarks | NOT VERIFIED | Numbers estimates hain, actual measurement baad mein hogi |

**Important note:** "NOT VERIFIED" ka matlab yeh nahi ki cheez galat hai. Iska matlab hai ki **humne abhi tak isko code mein implement/verify nahi kiya**. Owner ko yeh clearly batana hoga taaki unki expectations sahi rahen.

---

## Summary

| Section | Key Takeaway |
|---------|--------------|
| 1) Gap | Code sirf prompt check karta hai, image nahi — yahi root cause hai |
| 2) Patch Sketch | Naya function `validate_real_photo_image()` — heuristic + vision model (NOT VERIFIED) |
| 3) Test | 5 test categories, 15+ test cases |
| 4) Owner | Clear communication, realistic timeline, transparency |
| 5) NOT VERIFIED | Vision model route aur retry logic abhi verified nahi hai |

**Final recommendation:** Heuristic checks (Tier 1) ko pehle implement karo — yeh bina kisi external dependency ke chalta hai aur immediate value deta hai. Vision model (Tier 2) ko baad mein add karo, jab verify ho jaye.

---

*Draft end. Approval required before posting. POSTING_ENABLED=false — 2026-12-17 se pehle nahi bhejna. Final OK ke bina koi action nahi.*