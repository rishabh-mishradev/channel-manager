# ACE-Step integration — sach (14 Dec 2026, Rishabh ke sawal par jaanch)

## Sawal
Tab ne jo ACE-Step song generation bataya tha, woh Channel Manager
mein dala hai ya nahi?

## Sach, teen hisso mein
1. **Pipeline mein JUDA hai (sirf plan nahi).**
   `pipeline/reel_factory.py`: `ace_payload()` (recipe: acestep-v15-turbo,
   thinking, vocal_language hi, bpm 84, steps 8), `ace_gradio_data()`
   (Space ke 54 inputs sahi kram mein), `_ace_call()` (HF Space
   ACE-Music/Ace-Step-v1.5 queue raasta), `ace_submit()` (audio download
   karke save, fail par exact error job file mein). Song reel mein
   audio-ready ho toh wahi gaya gaana reel mein lagta hai.
   GitHub workflow `.github/workflows/ace-song.yml` (haath se Run) aur
   nightly ka ACE step — HF_TOKEN GitHub Secret se, browser/code mein nahi.
2. **Asal gaya gaana abhi ek bhi NAHI bana.**
   Ab tak sirf dry-run job aur 2 anonymous try hue, dono fail:
   ek "Space error event: null", dusra "exceeded your ZeroGPU runs
   limit" (bina token quota). Preview song reel halki music-bed par hai.
   Gaana banne ka daava jhooth hoga.
3. **App/Chotu mein ACE ka naam hi nahi tha** — Chotu purani
   "voice do / Suno" wali baat bolta tha. Ye kami thi.

## 14 Dec ko jo joda/theek kiya
- `current_lyrics()`: naye lyrics `ACE_LYRICS` env / workflow input se
  aayenge, code mein bandhe nahi rahe. ace-song workflow mein lyrics
  input joda (khaali = Rishabh ke diye hue lyrics).
- Nightly ACE step par quota guard: sirf haath se Run workflow par
  chalega — roz schedule par wahi gaana dobara bana kar HF quota
  jalna band.
- App/Chotu: `ansGaana()` ab ACE-Step ka sach bolta hai (juda hai,
  gaana abhi nahi bana), AI router list mein ACE-Step entry.
  `app.js` + `deploy/app.js` dono, syntax jaanch pass.
- Tests: `AceIntegration14Dec` 5 naye test. Poora reel_factory
  **24/24 pass**, Chotu **24/24 pass**, dry-run job status `dry-run`
  (network nahi gaya).

## Pehla asal gaana kaise banega (ek kadam)
Laptop se push ke baad GitHub repo > Actions > **ace-song** >
Run workflow (lyrics khaali chhodo = "Abhi shok ke liye likhta hu"
wala gaana). HF_TOKEN pehle se GitHub Secret mein hai. Run ke neeche
`ace-song` artifact mein audio milega. Quota ~5 min GPU/roz free —
hafte ke 1 gaane ke liye kaafi, roz chalana nahi.
