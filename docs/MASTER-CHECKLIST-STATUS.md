# Master Checklist 32-Point Status — 13 Dec 2026
Source: rudhra-master-checklist.sites.tab.bot
Mark: ✅ ho gaya (code/test) | 🟡 aadha/baaki Muse ka | 🔑 Rishabh ka kaam (account/key/haan) | ❌ galat/na-manzoor point

#01 GitHub private repo + Secrets — 🟡🔑 repo ban gaya (rishabh-mishradev/channel-manager, Private, 13 Dec); code pack taiyaar + laptop par commit e6b898b (86 files, secret scan saaf), push Rishabh ko VS Code terminal se ek command mein karna hai (SSH session mein GitHub credential nahi milta); workflow taiyaar (.github/workflows/nightly.yml), secrets dalna Rishabh ka
#02 Supabase DB + keep-alive — 🟡🔑 schema.sql taiyaar, project/login/keep-alive baaki; RLS login phanda pakda hua
#03 Vercel dashboard — ❌🟡 Rishabh ne Netlify sahi kaha; app bani hai, permanent hosting login baaki. Vercel zabardasti nahi
#04 Hybrid storage — ✅ design+routing code pakka; 🔑 Telegram/Drive/Supabase account jodna baaki. ❌ Local PC/HDD wala hissa Rishabh ke faisle ke khilaf (laptop par kuch nahi)
#05 IG public temp media host — ✅ code+doc ho gaya (media_host.py: resumable > Litterbox 72h > Supabase signed; docs/IG-MEDIA-HOST-AND-TOKEN.md); 🔑 sirf Meta app/token Rishabh ka
#06 Telegram alert bot — 🟡🔑 bot banana Rishabh ka; ❌ lead alert app scope ke bahar hai (leads ka data app mein nahi, Rishabh ka faisla) — sirf approval/error alert chalega
#07 Google Cloud + YT APIs — 🔑 Rishabh ka account setup
#08 3 YT OAuth tokens — 🔑 har channel login Rishabh ka
#09 YT phone verify — 🔑 Rishabh check kare teeno channel
#10 3 IG Professional + FB Page link — 🔑 Rishabh ka
#11 Meta app + IG token + refresh cron — ✅ refresh cron code ho gaya (meta_token_refresh.py, 45-din logic, token print kabhi nahi); 🔑 Meta app banana, token, GitHub Secrets mein dalna Rishabh ka
#12 Brand Bible JSON — ✅ ho gaya (pipeline/brand_bible.json + brand_bible.py, 3 channel; dynamic_prompt_engine yahi padhta hai)
#13 LLM router Groq→Gemini — ✅ code laga, keys GitHub Secrets mein 🔑
#14 Image router Cloudflare→Zhipu→Pollinations — ✅ code laga, Cloudflare token 🔑
#15 ACE-Step music — 🟡 recipe pakki, HF token par Hindi test baaki 🔑
#16 TTS + voice polish — ✅ Edge Hindi + voice polish/phatna-repair jaanch ke saath
#17 Whisper word captions — ✅ ek-line word caption, overlap nahi
#18 Stock B-roll + mockup — ✅ engine poora (broll_mockup.py: query plan/dedup/variant/credit + phone/browser mockup + fallback card); 🔑 Pixabay key Rishabh ki, Pexels paused
#19 Editing studio ffmpeg — ✅ template; Remotion shart ke saath baad mein; Wan Kaggle hero-clip prayog hi
#20 Dynamic prompt + 90-day dedup — ✅ engine laga
#21 12-hook rotation — ✅ ho gaya (hook_rotation.py: 12 hook x 3 channel, cycle mein repeat nahi, winner wazan)
#22 Visual anti-repetition/pacing — ✅ ho gaya (pacing.py: cuts/10s, max hold, hook-change, repeat + aHash duplicate naap)
#23 Thumbnail HTML→PNG — ✅ ho gaya (thumbnail_engine.py: HTML template + Pillow PNG 1280x720, Hinglish/Hindi font, A/B/C variant, contrast+safe-zone jaanch)
#24 Human ratio tracker — ✅ logic ho gaya (human_ratio.py: rolling 14-din ratio, target bible se); tracker UI dusre agent ke hisse mein
#25 Safe zones — ✅ ho gaya (safe_zones.py: zone lock, box/layout jaanch, ASS margin, overlay PNG)
#26 YT growth checklist — ✅ code pack ho gaya (growth_pack.py: title/desc/chapters/pinned/playlist/funnel/checklist); 🔑 asal post API connect ke baad
#27 IG growth checklist — ✅ code pack ho gaya (growth_pack.py: caption/hashtag tier/cover/alt/location, auto-DM sirf comment jawab mein guard ke saath); 🔑 asal post API connect ke baad
#28 Analytics puller — ✅ module poora (analytics_api.py: YT daily+per-video, IG media/insights/limit, normalize, winner/flop, pull_all); 🔑 token Rishabh ka
#29 Self-improvement rules — ✅ niyam laga (winner 3 angle, 3 flop band, 14-din wazan), Sunday LLM memory API ke baad
#30 Comment/DM engine — ✅ logic ho gaya (comment_dm_engine.py: classify/draft/dedup/spam-flag/official payload); 🔑 fetch/bhejna token ke baad
#31 Kill switch/approval lock — ✅ poora ho gaya (guardrails.py: kill switch env/file + daily cap IST + approval lock + ledger)
#32 Dry-run private test — ✅ script/checklist runner ho gaya (dry_run.py: ffprobe spec, pack jaanch, YT private payload, MD report); 🔑 asal private upload account connect ke baad

## Galat / adhure point (apna dimaag)
- #03 Vercel MUST galat hai — Netlify Rishabh ki pasand, hosting badli ja sakti hai
- #04 Local PC storage Rishabh ke faisle ke khilaf hai
- #06 Lead alert app scope ke bahar hai
- 10-15 saal bina toote daava zyada hai — router sahi hai par free service kabhi bhi badal sakti hai, isliye 3 raaste har kaam ke
- GitHub Actions private 2,000 min/mahina, render gin kar chalega
- Telegram bot 50MB upload / 20MB download seema hai

## Sirf Rishabh ke bache kaam (account/key/haan) — 13 Dec 2026
- #01 GitHub private repo banana + Secrets dalna (workflow taiyaar hai)
- #02 Supabase project/login (+ keep-alive); signed media URL tabhi chalega
- #03 Netlify permanent hosting login
- #06 Telegram bot banana (sirf approval/error alert; lead alert scope ke bahar)
- #07 Google Cloud + YouTube API setup
- #08 Teeno YT channel OAuth login
- #09 Teeno YT channel phone verify check
- #10 Teeno IG Professional + Facebook Page link
- #11 Meta app banana + IG token + secrets (META_APP_ID/SECRET, IG_ACCESS_TOKEN, IG_USER_ID, META_TOKEN_ISSUED_AT); GitHub Secret auto-badalne ke liye PAT dena hai ya nahi — faisla uska
- #13 Groq/Gemini keys GitHub Secrets mein
- #14 Cloudflare image token
- #15 HF token (ACE-Step Hindi test)
- #18 Pixabay API key
- Approval gate: auto-posting ki haan jab woh khud de; tab tak har publish par uski haan (guardrails.py)
- Personal photo/face wale post par har baar uski haan

## Code naksha
pipeline modules ki list: docs/PIPELINE-MODULES.md | test: cd pipeline && python3 -m unittest discover -s tests
