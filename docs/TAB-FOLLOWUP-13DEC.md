# Tab follow-up par kaam — 13 Dec 2026 shaam

## Lag gaya (code + test, 11/11 pass)
1. **API key browser se bahar.** App Settings ka AI-key form hata diya, purani
   browser key boot par saaf hoti hai. Groq/Gemini key sirf **GitHub Secrets**
   mein; raat ko Actions cron `pipeline/nightly_pack.py` se trend + dynamic
   prompt + analytics haalat ka `nightly-pack.json` banata hai, app Settings
   se import hota hai (pipeline idea ban jata hai). Browser mein sirf template
   backup, app saaf bolti hai. Trade-off imaandari se: turant AI draft browser
   mein nahi milega — raat ke pack ya workflow_dispatch se milega.
2. **Hybrid storage PAKKA** (Rishabh ki haan): Supabase=text/logs,
   Telegram bot=<50MB reel/song (document mode), Drive/MEGA=assets + 50MB+
   long, YouTube=sirf upload/preview. Size ke hisaab se routing code mein hai
   (`storage_archive.route_for`). Papa ka B2 bilkul alag. 2-saal niyam rahega.
   Note: bot se download limit 20MB hai — master wapas chahiye toh Telegram
   app se khud lena hoga; MTProto user-session GH Secrets mein rakhna risk hai,
   nahi rakhenge.
3. **Analytics:** shuruaat CSV import (app mein hai) + `pipeline/analytics_api.py`
   official raasta taiyaar — YouTube Analytics API (OAuth owner token,
   API key se nahi chalta, data 48-72 ghante peeche), IG Graph insights,
   `content_publishing_limit` endpoint se asal limit. Token na ho toh saaf skip.
4. **Video clips har channel alag** (`pipeline/clip_engine.py`):
   - SnapBakchod: Cloudflare FLUX scene art → Ken Burns HD clip (test pass),
     ACE-Step gaana.
   - RamTech: asal demo + motion-graphics explainer + asal B-roll
     (Pixabay pehle, Pexels key ho toh) + **1 demo = 5 angle** generator +
     mini-mockup. Painting BAN jaari. B-roll par credit/link, endorsement
     jaisa dikhana BAN, mockup par "demo/sample" saaf likhna hoga.
   - Editing: raw+edited jodi intake validator → before/after template.
5. **Editing studio:** Whisper shabd-timing → ek-line word ASS caption
   (overlap kabhi nahi), FFmpeg loudnorm −14 LUFS, channel template niyam
   code mein. Remotion abhi nahi joda — wajah neeche.

## Tab ki baaton mein adhura/galat (jaanch ke saath)
- **Wan 2.2 Kaggle par "aaram se" — adhura.** Model Apache-2.0 sahi hai, par
  official 720p ke liye 24GB VRAM chahiye; Kaggle T4 16GB hai aur 2×T4 ki
  VRAM judti nahi. Quantized/offload se chal sakta hai par dheema
  (RTX 4090 par bhi ~9 min/clip). Roz ka engine nahi — hafte ka 1-2 hero
  clip batch prayog hi rakha hai. "FastWan" naam ki pakki jaankari nahi mili.
- **Pexels API turant milega — abhi nahi.** Nov 2026 jaanch: nayi API key
  issuance paused hai. Isliye Pixabay pehla B-roll raasta rakha hai.
- **Remotion "100% free" — shart ke saath.** Free license sirf ≤3 logo ki
  team tak (RamTech 2 bhai = theek, team badhe toh license lagega). Node/
  Chromium render GH Actions ke 2,000 minute khayega — pehle ffmpeg
  template, Remotion sirf khaas motion-graphics ke liye local.
- **GitHub Secrets mein OAuth/IG token:** chalega, par token expiry/refresh
  ka dhyaan rakhna hoga (IG long-lived ~60 din). Least-scope token hi.
- **Supabase sync ka chhupa phanda (apna dimaag):** schema RLS policy
  `auth.uid() is not null` hai, par app mein login hi nahi hai — sirf anon
  key se sync nahi chalega. Login jodna baaki hai; RLS kamzor nahi karenge.
  Anon/publishable key browser mein theek hai, service_role kabhi nahi.

## Rishabh ke kadam
GitHub private repo + Secrets mein keys; Supabase project + login wala
hissa; Cloudflare image token (Madhav account se alag token); Pixabay
free key; HF token ACE-Step test ke liye; IG Professional + YT OAuth
connect. Tab tak CSV + template + local pipeline chalega, nakli daava nahi.
