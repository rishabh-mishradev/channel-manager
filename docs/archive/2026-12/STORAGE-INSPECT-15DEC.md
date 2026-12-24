# Channel Manager storage inspect — 15 Dec 2026

Code aur docs padh kar jaancha gaya (`app.js`, `sw.js`, `schema.sql`,
`pipeline/storage_archive.py`, `pipeline/media_host.py`, `pipeline/posting.py`,
`.github/workflows/`, `docs/TAB-FOLLOWUP-13DEC.md`, `docs/CHOTU-CAPABILITY-15DEC.md`).
Jo live jaancha nahi gaya, woh **NOT VERIFIED** likha hai. Koi secret value yahan nahi hai.

## Ek line mein sach

Storage **ek jagah nahi, baanti hui hai** — text/data Supabase mein, app Cloudflare
Pages par, video ka master Telegram/Drive par (design pakka, archive abhi band),
post hone ke baad YouTube/Instagram apni copy khud rakhte hain. Chotu ko LLM ke
liye **phone par space zaroori nahi hai** — cloud LLM raaste mein model unke server
par rehta hai, phone par sirf sawal-jawab ka text aata-jata hai.

---

## 1. LLM kya hai, Chotu mein kyun lagane ki baat ho rahi hai

**LLM = Large Language Model.** Ye woh "dimaag" hai jo bhasha samajhta aur
bolta hai — jaise ChatGPT ke peeche wala model, Groq par chalne wala Llama,
Gemini. Abhi Chotu LLM nahi hai: woh niyam-wala sahayak hai (`botAnswer()`
keyword pehchanta hai). Isliye woh sirf wahi jawab de sakta hai jo pehle se
likhe hain; naya/gehra sawal aaye toh queue mein daal deta hai.

LLM judne se Chotu:
- Koi bhi sawal apne shabdon mein samjhega, Hinglish mein jawab dega.
- App ka data (approval, schedule, analysis, competitor notes) padh kar
  salah dega — "kal kya banau, kyun" jaisa jawab bana sakega.
- Script, hook, caption, reply draft khud likhega.
- Awaaz ke saath jude toh bol kar bhi jawab dega (awaaz alag hissa hai,
  LLM sirf dimaag hai).

**Seema bhi saaf:** LLM kabhi-kabhi galat baat bhi bol sakta hai. Isliye
Chotu ke purane niyam (suraksha rok, approval, posting taale) LLM ke upar
rahenge — LLM salah dega, faisla aur khatarnak kaam niyam + tumhari haan se hoga.

## 2. Chotu ke LLM ko space kahan se milega — do raaste

### Raasta A: Cloud LLM (sifaris yahi hai)
Model Groq/Gemini/NVIDIA ke server par chalta hai. Phone/laptop par
**model ka koi space nahi lagta** — sirf sawal ka text jata hai, jawab ka
text aata hai (KB mein). Keys pehle se hain, GitHub Secrets / backend mein
rahenge, browser mein kabhi nahi (`app.js` mein ye niyam pehle se hai:
purani browser AI key boot par saaf hoti hai).
- Faida: sabse taqatwar dimaag, phone halka, battery bachi, turant jawab.
- Seema: internet chahiye; free quota khatm ho toh rukega (bill nahi aayega,
  no-card niyam); sawal ke saath jo data bhejenge wahi bahar jayega — isliye
  sirf zaroori evidence pack bhejna hai, poora data nahi.

### Raasta B: Local LLM / WebLLM (ChatGPT ne ye sujhaya tha)
Model ki file phone/laptop ke browser cache mein download hoti hai aur
wahi chalti hai. Space asal mein lagta hai:
- Chhota model (1B) ≈ 0.5–1 GB, beech wala (3B) ≈ 2 GB, bada (7–8B) ≈ 4–5 GB
  (andaaz, model par nirbhar).
- RAM bhi chahiye; phone par dheema chalega, battery khayega, Hindi/Hinglish
  quality chhote model ki kamzor hogi.
- Faida: bina internet, quota nahi, data bahar nahi jata.
- Seema: pehli baar GB download (mobile data!), browser cache saaf ho toh
  dobara download, phone garam/dheema.

**Faisla saaf:** Chotu ko space ki **zaroorat nahi hai** agar cloud raasta
chale — aur wahi sahi hai. Local LLM baad mein chhota optional backup ban
sakta hai, pehle nahi. Abhi haalat: `aiRouterAsk()` queue mein sawal daalta
hai, backend juda nahi, nightly pack mein `aiAnswers` banane wala code abhi
nahi hai — yehi asli khaali jagah hai, space nahi.

## 3. Storage kahan-kahan lagi hai (inspect ka nateeja)

| Jagah | Kya rehta hai | Kitna | Haalat |
|---|---|---|---|
| **Cloudflare Pages** (`channel-manager-rishabh`) | App ki files (HTML/JS/CSS/icon) — sirf app, data nahi | deploy folder ≈ 484 KB | Live, deploy pass |
| **Phone/laptop browser** (localStorage + PWA cache) | App ka data copy (`mgmtAppV1`), queue, AI queue, flags, sync baseline; PWA cache mein app files | localStorage browser seema ≈ 5–10 MB; cache < 1 MB | Chalta hai; queue/AI-queue sirf usi device par, sync nahi |
| **Supabase** (Mumbai project) | `app_state` (poora app data JSON), `generation_jobs`, `asset_registry` (sha256 + jaankari, video nahi); schema mein `media-temp` private bucket bhi hai | Free DB ≈ 500 MB (text ke liye bahut hai) | Login+sync phone-laptop pakka; bucket/`generation_jobs` live **NOT VERIFIED** |
| **GitHub repo** `rishabh-mishradev/channel-manager` | Code + docs. Video/audio `.gitignore` mein band — repo mein nahi jate | Code kuch MB | Abhi temporary public (kaam ke baad private karna hai) |
| **GitHub Actions artifact** | Raat ko bani video/gaana ki asthaayi copy | **14 din** mein khud mit jati hai | Nightly/ACE workflow mein laga hai |
| **Telegram private channel** (design) | Video/gaana master, document mode, bina compression | Bot se upload 50 MB/file tak; bada ho toh halki copy yahan, master Drive par | Code tayyar, `ARCHIVE_ENABLED=false` — **abhi band**, archive channel jodna baaki |
| **Google Drive / MEGA** (design) | Assets (thumbnail/logo/LUT) + 50 MB se badi/long file ka master | Drive free 15 GB | Design pakka, jodna baaki — **NOT VERIFIED** |
| **YouTube private godam** (purana design) | Sirf preview/analysis copy, master nahi | — | Ab sirf preview; ToS/inactive risk ki chetaavni docs mein hai |
| **YouTube / Instagram** (post ke baad) | Post hui video ki unki apni copy, hamesha ke liye unke server par | Unka kharcha, hamara space nahi | Posting abhi band (17 Dec 2026 + final OK) |
| **Kaggle / Hugging Face** | Gaana banne ke waqt ki asthaayi jagah (model + output) | Session khatm = saaf | Gaana bana tha; model har session dobara download hota hai |
| **Laptop** | Repo ki copy + Downloads mein gaana zip | — | Niyam: asal storage laptop par **nahi** (512 GB bharne ka darr); sirf kaam ki copy |
| **VM (Muse ki machine)** | Jaanch ke liye bani purani video/photo | `output/` ≈ 772 MB pada hai | Ye sirf jaanch ka kachra hai, system ki storage nahi; saaf hona chahiye |

**Band raaste (jaan-bujh kar):** Cloudflare R2 (card maangta hai), Papa ka B2
(sirf Papa ka), Netlify (credits khatm, istemal band).

## 4. Video bane toh kahan jayegi — seedha Insta/YouTube nahi

Asal raasta ye hai, beech mein tumhari haan hai:

1. **Banti hai** raat ke kaam (GitHub Actions) ya pipeline mein — file wahi
   asthaayi jagah par rehti hai, artifact copy 14 din.
2. **Approval mein aati hai** — tum app mein video chala kar dekhte ho,
   haan/na karte ho. Bina haan aage kuch nahi.
3. **Archive** (jab chalu hoga): master Telegram (≤50 MB) ya Drive (badi file)
   par surakshit — taaki platform se kuch ho bhi jaye toh asal file bachi rahe.
4. **Post** (17 Dec 2026 ke baad, final OK par hi):
   - YouTube: file ke bytes seedha resumable upload se jate hain.
   - Instagram: Meta ko public link chahiye hota hai, isliye asthaayi link
     (Litterbox 72 ghante / Supabase signed URL) banta hai; post hote hi
     us link ka kaam khatm. Facebook-Login raasta ho toh bytes seedha Meta ko.
5. Post ke baad video YouTube/Instagram ke server par rehti hai — hamara
   space nahi khaati. Master copy archive mein 2 saal ke niyam se rehti hai,
   phir purana saaf.

**Size ka andaaz:** ek reel ≈ 5–9 MB (asal bani reel 8.5 MB thi). Hafte ke
20 short + 1 gaana ≈ 130–250 MB. Saal bhar ≈ 7–13 GB — isliye Drive 15 GB
akele kaafi nahi padega; Telegram archive (bina seema jaisa) + 2 saal saaf
wala niyam hi asal sahara hai. Ye andaaz hai, asal size quality par nirbhar.

## 5. Kya baaki hai (sach, chhupa nahi)

- Archive abhi **band** hai (`ARCHIVE_ENABLED=false`) — Telegram archive
  channel + Drive jodna baaki. Tab tak bani video sirf artifact (14 din) aur
  jaanch wali jagah par hai — **master surakshit nahi hai, ye sabse badi kami hai.**
- Supabase `media-temp` bucket aur `generation_jobs` table live hain ya nahi,
  **NOT VERIFIED** — schema mein hain, live jaanch baaki.
- Chotu ka LLM abhi juda nahi — backend/`aiAnswers` wala hissa banana hai.
  Space ki dikkat nahi hai, code ki hai.
- VM par 772 MB purani jaanch video padi hai — saaf karni hai (tumhari haan se).
- Repo abhi temporary public hai — joint kaam khatm hote hi private karna hai.
