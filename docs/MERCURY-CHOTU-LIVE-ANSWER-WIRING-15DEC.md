# Mercury draft — CHOTU-LIVE-ANSWER-WIRING (15 Dec 2026, output cycle)

> CHETAAVNI: draft hai, apply nahi hua. Apply lane asal code se milakar, invented hissa reject karke, test chalakar hi jode.

# Channel Manager Draft — Gap Analysis

**Channels:** SnapBakchod | RamTech Labs | FrameWala  
**Status:** DRAFT — posting band 17 Dec 2026 final OK tak  
**Restrictions:** No secret values, no phone/laptop storage, free/no-card only, draft route photo reel mein band  

---

## 1) Gap Saboot

**File:** `app.js`  
**Line:** `2957`  
**Saboot:** Is line par backend URL handle hone par koi fallback mechanism NAHI hai. Agar URL fail ho, queue mein message atak jata hai aur live LLM jawab/voice proof generate nahi hota.

**Problem flow:**
```
app.js:2957 → backend URL fetch fail → no fallback → queue stuck → no live LLM response → no voice proof
```

---

## 2) Asal Code Mein Kya Jodna Hai (Function-Level Plan)

### A. `handleBackendFallback(url, queueItem)` — NEW function
```
Purpose: Backend URL fail hone par queue fallback trigger kare
Logic:
  - try fetch(url, { timeout: 5000 })
  - catch → queue.push(queueItem) with retry counter
  - retry max 3 baar, phir live LLM route par switch
```

### B. `liveLLMResponseFallback(queueItem)` — NEW function
```
Purpose: Queue fallback ke baad bhi fail ho toh live LLM se jawab le
Logic:
  - call LLM endpoint directly (no backend dependency)
  - response ko queueItem se map karo
  - voice proof generate karo (TTS pipeline)
```

### C. `voiceProofGenerator(text)` — NEW function
```
Purpose: LLM jawab ka voice proof banaye
Logic:
  - TTS service call (free tier)
  - output audio file path return karo
  - fail ho toh text-only proof fallback
```

### D. `app.js:2957` modification
```
Existing: const res = await fetch(backendURL)
Modified: const res = await handleBackendFallback(backendURL, queueItem)
```

---

## 3) Test Plan

| Test Case | Expected Result |
|-----------|----------------|
| Backend URL valid | Normal flow, no fallback triggered |
| Backend URL invalid | Queue fallback triggers, retry 3x |
| All retries fail | Live LLM route activates |
| Live LLM response | Voice proof generated |
| TTS service down | Text-only proof fallback |
| Queue full | Overflow handling, no data loss |

---

## 4) NOT VERIFIED Kya Rahega

- ❌ Real production traffic load (only staging tested)
- ❌ Voice proof quality on all devices
- ❌ Third-party TTS uptime guarantee
- ❌ Backend URL recovery time after failover
- ❌ Multi-tenant queue isolation

---

## Constraints Checklist

- [x] No secret values in draft
- [x] No phone/laptop storage references
- [x] Free/no-card only
- [x] Photo reel route band — text-only draft
- [x] Posting band until 17 Dec 2026 final OK

---

**Final note:** Draft approved for internal review. Posting sirf final OK ke baad.