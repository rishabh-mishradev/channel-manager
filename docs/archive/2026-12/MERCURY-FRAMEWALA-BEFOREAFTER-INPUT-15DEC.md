# Mercury draft — FRAMEWALA-BEFOREAFTER-INPUT (15 Dec 2026, output cycle)

> CHETAAVNI: draft hai, apply nahi hua. Apply lane asal code se milakar, invented hissa reject karke, test chalakar hi jode.

# Channel Manager Output Gap Draft

## Gap: FrameWala before_after input wiring

---

### 1) Gap Saboot

**File:** `channel_formats.py`  
**Line:** `262`  
**Format:** `editing_before_after` defined hai.

**Kya gap hai:** Format defined hai, par **asal before/after input kahan se aayega** — yeh generation caller mein wired nahi hai. Format ka template hai, par data source ka koi connection nahi. Iska matlab: generation time par yeh field empty ya undefined rahega.

**Sahi file:line:** `channel_formats.py:262` — yeh wahi hai jo diya gaya. Koi invented path nahi.

---

### 2) Asal Code Mein Kya Jodna Hai (Function-Level Plan)

**Current state:** `channel_formats.py` mein `editing_before_after` format object hai. Generation caller is format ko use karta hai, par before/after values populate nahi karta.

**Plan:**

```
1. Naya function: get_before_after_inputs()
   - Location: generation caller module (jahan pipeline call hota hai)
   - Purpose: before/after ke liye actual input source se data fetch karna
   - Source: user-uploaded media ya configured input channel (free/no-card only)
   - Return: dict { "before": <input>, "after": <input> }

2. Wiring: generation pipeline mein
   - Call get_before_after_inputs() before format apply karne se pehle
   - Result ko channel_formats.py:262 ke before_after format mein inject karo
   - Agar source empty hai → skip that format, error mat do, gracefully skip karo

3. Validation:
   - Before/after dono present hona chahiye
   - Agar ek bhi missing → format apply mat karo
   - Secret values / phone / laptop storage se koi data mat lo
```

**Important:** Koi secret value nahi. Koi phone/laptop storage access nahi. Sirf free/no-card sources.

---

### 3) Test Plan

| Test Case | Kya Check Karega | Expected Result |
|---|---|---|
| TC-1 | `get_before_after_inputs()` valid inputs deta hai | Dono before/after values return hote hain |
| TC-2 | Wiring ke baad `channel_formats.py:262` ka format populate hota hai | Output JSON mein `before_after` field filled hai |
| TC-3 | Agar before missing hai | Format skip hota hai, error nahi aata |
| TC-4 | Agar after missing hai | Format skip hota hai, error nahi aata |
| TC-5 | Dono missing | Format skip, pipeline continue |
| TC-6 | Free/no-card source se data aata hai | Verification pass |
| TC-7 | Secret value attempt | Reject hota hai |
| TC-8 | Phone/laptop storage access attempt | Reject hota hai |
| TC-9 | Draft route photo reel | Band — test nahi hoga |

---

### 4) NOT VERIFIED Kya Rahega

- **Runtime behavior:** Asal production mein generation caller ka live behavior verify nahi hua.
- **Data availability:** Kya before/after inputs actually source system mein available hain — yeh verify nahi hua.
- **Performance impact:** Naya function call ka latency impact measure nahi hua.
- **Edge case coverage:** Extreme large inputs ya malformed data ka behavior verify nahi hua.
- **Draft route photo reel:** Band hai, isliye is route ka koi test nahi hua.

---

**End Draft**