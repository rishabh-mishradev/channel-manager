**Heading 1: NOT VERIFIED List Ranking (Output Blocking Priority)**  
Ranking is based on kaunsi cheez sabse pehle 1080x1920 MP4 playback + asal MP3 output ko rok rahi hai.

1. **Windows laptop / CI par Batch28** – Code push nahi hua to naya pipeline hi build nahi hoga, isliye ye sabse pehle poora output flow rokta hai.  
2. **Gemini vision live** – Agar ye synchronous call hai aur fail ho raha hai, to input processing ruk jayega aur aage ka koi bhi render/audio generate nahi hoga.  
3. **BGM mood sunaai** – MP3 output ka core hissa hai; agar audio silent/galat hai to final output invalid hai, chahe video perfect ho.  
4. **Cover frame consumer** – MP4 packaging/metadata ka hissa hai; agar consumer missing hai to render fail ho sakta hai ya video player thumbnail nahi dikhayega.  
5. **photo-post 4:5 renderer ka caller** – Main output 9:16 (1080x1920) hai, isliye 4:5 caller secondary hai; lekin agar main renderer bhi isi caller par depend karta hai to ye blocker ban jayega.  
6. **teaser asal alignment** – Teaser alag output hai, main video ko nahi rokta; sirf teaser quality issue hai.  
7. **retention curve producer + threshold** – Advisory hai, video generation ko nahi rokta; sirf scheduling quality ko impact karta hai.  
8. **best-time advisory caller/UI** – Advisory-only hai, video generation ko nahi rokta.  
9. **rights owner-review producer/DB** – Backend metadata hai, video generation ke baad ka process hai, output ko nahi rokta.  
10. **thumbnail variant novelty calibration** – Alag asset hai, video/audio output se directly juda nahi hai.

---

**Heading 2: Top-3 Blockers Wiring Draft**  

**Blocker 1: Windows laptop / CI (Batch28 deploy)**  
- **Caller:** CI pipeline trigger script (e.g., `scripts/deploy.sh` – exact path verify karo).  
- **Input shape:** Git commit SHA (string) + environment variables (API keys, paths).  
- **Fail-closed behaviour:** Agar server par current commit expected SHA se match nahi karta, to pipeline start mat karo; error throw karo.  
- **Test:** Server par `git rev-parse HEAD` chalao aur assert karo ki ye Batch28 ke expected commit ke barabar hai. Agar match hota hai, to blocker hata maana jaye.

**Blocker 2: Gemini vision live**  
- **Caller:** Jo module Gemini vision ko call karta hai (verify karo exact file path, e.g., `pipeline/vision.py` – naam invented nahi hai, verify karo).  
- **Input shape:** Image bytes (JPEG/PNG) + prompt string.  
- **Fail-closed behaviour:** Agar API timeout hota hai ya non-200 response aata hai, to exception throw karo; koi fallback/default response use mat karo.  
- **Test:** Ek known test image ke saath mock API call karo, assert karo ki response valid JSON hai aur < 5 seconds mein aata hai. Agar haan, to blocker hata maana jaye.

**Blocker 3: BGM audio verification**  
- **Caller:** Audio mixer module (verify karo exact file path, e.g., `pipeline/audio.py` – naam invented nahi hai, verify karo).  
- **Input shape:** Original MP3 path, BGM MP3 path, output MP3 path.  
- **Fail-closed behaviour:** Agar output MP3 ka duration 0 hai ya silent hai (RMS amplitude ~0), to render fail karo; BGM missing ho to bhi fail karo.  
- **Test:** `ffprobe` se output MP3 ka duration check karo, assert karo ki duration > 0 seconds hai. Agar haan, to blocker hata maana jaye.

---

**Heading 3: Retention Curve Producer – Verified Facts**  

- **YouTube Analytics API:** **HAAN, milta hai.** `metrics=audience_retention` use karke per-second absolute aur relative retention data milta hai. Ye pakka verified hai.  
- **Instagram Insights:** **NOT VERIFIED.** Public Instagram Graph API mein per-second granular retention curve nahi milta; sirf "Reels plays", "Average watch time" jaisi aggregate metrics milti hain. Isliye Instagram ke liye curve producer banane se pehle API documentation dobara check karo – invented API field mat banao.

---

**Heading 4: Agle 3 Mercury Cycle – Output-Close Kaam**  

- **Cycle 30:** Windows laptop se Batch28 code push karke CI pipeline green karo aur production build live karo.  
- **Cycle 31:** Gemini vision call ko timeout/retry logic ke saath robust banao aur live API test pass karo.  
- **Cycle 32:** BGM audio mixing ke baad `ffprobe` se duration/silence check karke 100% audio output verify karo.