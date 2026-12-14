# Rajesh Bhai / Tab points — ek-ek jaanch (14 Dec 2026 raat)
Sach wala hisaab. "Juda" = code chal raha hai; "live baaki" = token/account
ke baad asal data aayega. Jhootha daava kahin nahi.

| Point | Haalat | Saboot / seema |
|---|---|---|
| ACE-Step song generation | JUDA, asal gaana baaki | `reel_factory.ace_submit` HF Space `/generation_wrapper`, recipe turbo/thinking/hi/bpm84/steps8; `.github/workflows/ace-song.yml` + nightly manual step, HF_TOKEN GitHub Secret. Abhi tak audio-ready ek bhi nahi (dry-run/error job file sach likhti hai) — pehla gaana Actions run se |
| Per-line painting, stock band (Snap) | JUDA | `backgrounds()` har line alag painting `gen_images` router Cloudflare FLUX -> Zhipu -> Pollinations; stock code Snap raaste mein nahi. Seema: CF/Zhipu key local nahi, Pollinations 402/500 aaya tha — tab hero/drawn fallback, label mein saaf likha jata hai |
| RamTech real demo | JUDA (14 Dec sudhaar) | `inputs/ramtech/` ya `RAMTECH_SCREENSHOTS_DIR` mein asal screenshot daalo toh wahi background; painting BAN `check_format` se pakka. Screenshot na ho toh drawn MOCKUP label ke saath — asal demo ka daava nahi |
| Editing before/after | JUDA (14 Dec sudhaar) | `inputs/editing/before-1.jpg`+`after-1.jpg` jodi se asal split-screen; na ho toh drawn MOCKUP label |
| Bot scroll band, official API | JUDA | `official_trends.py` Google Trends RSS + YouTube Data API + saved links; scrape/selenium code kahin nahi; nightly cron GitHub Actions |
| Dynamic prompt engine | JUDA (14 Dec sudhaar) | Brand Bible + 14-din analytics rows + 90-din anti-repeat hash (`prompt_history.json`) nightly se jud gaya; LLM Groq->Gemini->NVIDIA, key na ho toh local engine, source saaf likha |
| Hybrid storage | JUDA, Drive haath se | Supabase text/logs (app sync live), Telegram bot <50MB archive code + `archive_file` manifest har render par, >50MB Drive/MEGA route, YouTube sirf upload/preview, Papa B2 kabhi nahi. Drive bot-API nahi hai — wahan haath se, status mein saaf |
| Quota asal | JUDA | Nakli bar hata; nightly asal API ginati (Groq/Gemini/NVIDIA) pack se app mein jud kar badhti hai (overwrite band 14 Dec). Provider limit app ke paas nahi — woh daava nahi |
| Reply AI | JUDA (14 Dec sudhaar) | Nightly ab asal IG comment official Graph API se laakar AI draft (Groq->Gemini->NVIDIA) banata hai, template sirf backup, spam/abuse flag, bhejna haan ke baad. Token na ho toh replyStatus mein saaf error, khaali list ka jhooth nahi |
| Analytics API | JUDA (14 Dec sudhaar) | Nightly `pull_all`: YT daily + per-video + IG limit + IG media + winner/flop; token na ho toh har hissa saaf skip, nakli number nahi. YT OAuth token / IG user-id secret live data ke liye baaki |

## Rajesh ke galat/adhure point (pehle se pakde hue)
- Telegram bot 2GB/file galat — bot upload 50MB, download 20MB.
- Vercel zaroori nahi — Netlify/Cloudflare par hai, card kahin nahi.
- Modal/R2 card wale — bahar hi hain, sahi pakda tha unhone.
- Guidance scale 7 Turbo par ignore hota hai — recipe mein bharosa usi par nahi.

## Baaki asal kaam (Rishabh/account)
1. GitHub Actions ace-song run — pehla asal gaya gaana.
2. Cloudflare image token secret pakka — per-line painting tez/badi.
3. RamTech asal screenshot + Editing asal before/after jodi inputs mein.
4. YT OAuth analytics token + IG user-id secret — live analytics/comment.
5. ARCHIVE_ENABLED + Telegram archive chat — final reel archive chalu.
