# Chotu — deep capabilities (13 Dec 2026, code se jaanchi hui)

## Abhi asal mein kya kar sakta hai (bina backend, app ke andar)
- App ke asal data se jawab: subah briefing, sabse zaroori kaam, aaj/agla post, approval naam ke saath, teenon channel haal + tulna, pipeline stage, analysis best/worst, shayari bank mood se, gaana hisaab, reply baaki, trend, long-video hisaab, rights laal/peela, kya kami hai, generation hisaab, AI router haal, sync haal, checklist haal, queue hisaab.
- Hinglish samajhta hai, pichhla channel/sawal session mein yaad rakhta hai ("uska kya haal" chalega).
- Data dekh kar khud salah deta hai (score ke hisaab se sabse upar wala pehle) — plus point khud jodta hai.
- Kaam/change queue mein lagata hai, duplicate rokta hai, ho gaya mark, badge se dhyaan kheenchta hai.
- Health self-check: gadbad briefing mein sabse pehle, surakshit cheez khud theek, baaki report + queue.
- Feature on/off sirf "Pakka? Haan bolo" ke baad, record + rollback, kill switch sabse upar. Code wala naya feature khud nahi badalta — queue mein Muse ke liye lagata hai (suraksha).
- Madhav delete bole toh turant rokta hai — keys Madhav ke andar hi hain.
- Cute SVG shakal, blink/blush/wave, uchhal-kood animation, approval atke toh hop + badge.
- **Extraordinary powers (13 Dec shaam, code + test se pakki):**
  - Naya feature bolo toh structured pakka plan: kya, kyun (asal data ki dikkat se), kaunsi screen, kaise chalega, suraksha, test list, mehnat, priority score (0-100). Plan preview pehle, "Haan" ke baad hi queue mein structured plan ke saath; "plan dikhao" par poora plan. Ajnabi screen par andaza nahi — imaandar likha aata hai.
  - Salah aur tez: har salah data score + wajah ke saath ("kyun pehle?" par wajah), naye score — tareekh nikli approval (100), health dikkat (96), approved rights atke (92), ready adhura description/caption (88), khaali channel pipeline (84), draft taiyaar reply (74), 3 din purana queue kaam (66), 7 din mein khaali din (58), kam retention (57), long video pipeline khaali (44), AI queue atka (36). Plus point khud jodta hai (winner/garam trend/aage channel/saaf rights — jo asal ho wahi). "Aaj ka plan" = top 3 score wale kaam + agla post + plus point.
  - Gadbad auto-fix badha: channel/status/rights case repair, string-number ko number, retention 100 par rok, na-mumkin tareekh (31 Feb) aur kharab samay saaf, platform repair, duplicate trend hatana (zyada score wala rakha), trend score 0-10, paused/flag ajnabi naam saaf, queue/AI-queue id-status repair, reply id repair, shayari mood saaf. Duplicate post/rights-red ready/khaali naam/storage bharna — sirf report, khud delete nahi. Repair se pehle snapshot, "health rollback" haan ke baad purana data wapas. Nightly pack reload par gum hona bhi theek (migrate).
  - "Meri powers" par saaf list: kar sakta / nahi kar sakta + kyun, backend sach ke saath.
  - Naye guards: key/password chat mein aaye toh turant rok (na queue, na AI, na dohrao, revoke ki salah); bina haan post/upload/reply rok; poora data delete rok (backup pehle).

## Kitni AI lagengi (bada dimaag)
3 free AI router mein: 1) Groq (tez, pehla) 2) Gemini (dusra) 3) GLM/OpenRouter (backup). Ek band/limit toh agla apne aap.
- Key browser mein NAHI — GitHub Secrets/backend mein. App mein sirf backend URL dalega.
- Backend juda ho toh mushkil sawal turant AI se; na juda ho toh sawal nightly queue mein, jawab raat ke pack se wapas. Ye sach Chotu khud batata hai, jhootha daava nahi.
- Baaki kaam ki AI alag router mein hain (tasveer Cloudflare/Zhipu/Pollinations, gaana ACE-Step HF/Kaggle, awaaz Edge) — Chotu unka hisaab batata hai, khud generate nahi karta.

## Kaam kaise karega (kram)
1. Sawal aaya → pehle local brain app data se turant jawab (0 cost, 0 wait).
2. Local se na bane → Groq → Gemini → GLM/OpenRouter (backend se).
3. Backend na ho → nightly queue → pack import par jawab.
4. Kaam/change → queue (duplicate rok) → Muse/system kare → ho gaya mark.
5. Gadbad → health check pehle pakde → surakshit khud theek → baaki queue.

## Imaandar seema
- Backend abhi juda nahi hai (Rishabh ke GitHub Secrets/keys baaki) — tab tak bada AI jawab raat ke pack se aayega, turant nahi.
- Chotu khud code nahi badalta, khud post nahi karta bina haan ke, key kabhi nahi maangta chat mein.
- Asal phone par aankh se jaanch Rishabh karega; code test pass hai (`node tests/chotu.test.js` — 24/24, IST timezone mein bhi; `node --check app.js` saaf). Test asal app.js ko stub DOM/localStorage ke saath chalata hai, app mein koi test backdoor nahi hai.
