# Audit par kaam — 13 Dec 2026 (rudhra-studio-audit)

## Jo sahi tha, system mein lag gaya
1. **App manual tracker thi** — sahi. Nakli quota bar hata, asal API ginati lagi
   (sirf asli call par badhti hai). Groq→Gemini asal AI client laga: reply draft
   aur SEO/dynamic prompt key dalte hi AI se, bina key template backup aur app
   saaf bolti hai. Analytics CSV/JSON import (official export) laga, haath wala
   sirf backup. Note: pipeline app ke bahar reel pehle se bana rahi thi
   (batch_week1 aadi) — audit ne sirf HTML padha, woh hissa chhoota tha.
2. **Format niyam** — painting/AI visual sirf SnapBakchod; RamTech asal software
   demo; Editing asal before/after split-screen. App pipeline form banned
   format rokta hai, `pipeline/channel_formats.py` mein dono ffmpeg template
   test ke saath bane.
3. **Bot se reel dekhna BAN** — official raasta: Google Trends RSS (live test
   pass), YouTube Data API, khud save kiye link (`pipeline/official_trends.py`).
   GitHub Actions nightly workflow taiyaar (`.github/workflows/nightly.yml`) —
   Rishabh ke private GitHub repo + secrets lagte hi chalega.
4. **Dynamic Prompt Engine** — Brand Bible + modular blocks + 14-din analytics
   wazan + 90-din anti-repeat (`pipeline/dynamic_prompt_engine.py`), Groq/Gemini
   key ho toh LLM script, na ho toh local engine. 10,000 static list nahi.

## Storage — Rishabh ka faisla badla NAHI, salah taiyaar hai
Private YouTube godam Rishabh ka apna faisla tha. Audit ki chetaavni sahi hai:
YouTube compress karta hai (master wapas nahi), script/PSD/stem nahi rakhta,
ToS + inactive-account risk hai. Isliye `pipeline/storage_archive.py` mein
hybrid raasta taiyaar hai: text→Supabase, final video→private Telegram
(document mode), assets→Drive, code→GitHub private, private YouTube sirf
preview/analysis copy. **Final badlaav Rishabh ki haan ke baad hi hoga.**
Papa ka B2 bilkul alag, kabhi nahi chhua jayega.

## Audit ki galat / purani baatein (saboot ke saath)
- **Telegram bot 2GB/file — galat.** Cloud Bot API upload 50MB, download 20MB.
  2GB sirf local Bot API server ya khud app se bhejne par milta hai.
- **YouTube unverified upload private lock — purana.** Nov 2026 se ye rok hati
  batayi jati hai; upload ka alag bucket hai (100/day), 10,000 unit baaki
  calls ke liye. Phir bhi hum approval gate rakhenge — pehle private/schedule,
  Rishabh ki haan par public.
- **Instagram 100 post/day — pakka nahi.** Meta ke page 100 aur 50 dono kehte
  hain; asal limit `content_publishing_limit` endpoint se jaanch kar chalenge.
  Hamari zaroorat roz kuch post hai, limit se bahut neeche.
- **GitHub Actions "unlimited render" — private repo par galat.** Free plan
  private repo 2,000 Linux minute/mahina; bhaari render gin kar chalega,
  limit par rukega, charge kabhi nahi (card hai hi nahi).
- **RamTech rate (₹3,000/₹5,000…)** audit ne site se liye — hamare pakke
  ₹2,499 starter hisaab se alag hain, bina Rishabh ki haan ke rate nahi badla.
- Remotion/Vercel/Edge-TTS "sab free" par license/ToS shartein hain — abhi
  ffmpeg + apna pipeline hi rakha hai, andha bharosa nahi.

## Abhi baaki (imaandari se, nakli daava nahi)
- App AI chalane ke liye Groq/Gemini free key Settings mein (Rishabh ka kadam).
- GitHub private repo + secrets tab nightly cron 24×7 chalega.
- YouTube/Instagram official connect (OAuth) baaki — tab tak ek-click post.
- ACE-Step Hindi test HF token par baaki.
- Storage hybrid par Rishabh ki haan baaki.
