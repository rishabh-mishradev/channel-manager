# Channel Manager v2

Sirf teen YouTube channel aur teen Instagram page ka manager:
**SnapBakchod, RamTech Labs, FrameWala.** RamTech/Papa ke leads ka data yahan
nahi hai — unke dashboard pehle se alag hain, ek aur dashboard nahi chahiye.
Baaki duniya se is app ko koi matlab nahi.

**Laptop band ho toh phone se kaam na ruke** — web app (PWA), koi install
nahi, phone browser aur laptop dono par chalta hai.

## Kya karta hai
- **Aaj (Dashboard)** — aaj ke post, approval, reply aur analysis baaki kitne; hafte ka lakshya 24 post (SnapBakchod 10 + RamTech 7 + FrameWala 7)
- **Channels** — teenon channel alag-alag: har channel ka apna content, apna schedule (YouTube har din ya 2 din mein ek, Instagram daily reel), apna analysis
- **Schedule** — agle 7 din ka post calendar; auto-post permission tak ek click, permission ke baad khud post
- **Content Pipeline** — har channel ke liye alag content dhoondhna/idea → script → banana → ready → approved → posted → analysis → sudhaar; title, YouTube description, Instagram caption sab ek jagah, ek click mein copy
- **Approval Inbox** — READY content par Approve / Badlo / Roko; 🔴 rights wali post band
- **Reply** — har channel/page ke comment/DM ka jawab draft, bhejna haan se
- **Analysis** — har post ke views, like, comment, share, save, pehle 3 second retention; salah apne aap (hook kamzor, winner par 3 naye angle, 3 flop format band)
- **Shayari Bank** — SnapBakchod ke liye, ek click mein reel
- **AI Routing** — har kaam ke 3 free raaste, kisi ek AI par dependency nahi
- **Offline-first** — net na ho toh bhi sab chalta hai; backup export/import

## Kahan chalega / phone se kaise khulega
1. Is folder ko free static hosting par daalo — **Netlify Drop / Cloudflare Pages** (card nahi).
2. Link phone browser mein kholo → "Add to Home Screen" — app jaisa icon.
3. Wahi link laptop par bhi khulega.

## Cloud sync (laptop band, phone se kaam jaari)
Abhi data har device par alag save hota hai. Dono par wahi data chahiye toh:
1. Free **Supabase** project banao (card nahi).
2. `schema.sql` wahan SQL editor mein chalao.
3. App ke **Settings** mein Supabase URL + anon key daalo (key sirf device mein).
4. Sync dabao — naya data jeetega, offline kaam net aate hi sync hoga.

## Baaki hai (agle version)
- Supabase login aur asal cloud par live test
- Content asal mein banana (local pipeline) aur auto-post permission ke baad poora auto chakkar: banana → post → analysis → sudhaar
- Trend/content apne aap dhoondhna har channel ke liye alag
- Madhav Studio connect — awaaz se "aaj kitni post gayi, views kitne hue?"

## Files
`index.html` • `styles.css` • `app.js` • `manifest.webmanifest` • `sw.js` •
`schema.sql` • `docs/mercury-spec.md` • `docs/mercury-review.md`

## Raat ka kaam — 12/13 Dec 2026
- **Local reel pipeline** `pipeline/make_reel.py` — shayari/text reel 1080x1920 Full HD, line-by-line animation, bina AI limit. Music file do toh lagega, nahi toh post par library music.
- **SnapBakchod pehla batch** `output/batch1/` — 7 reel taiyaar (5 text render + 2 face script), title/description/caption/schedule `BATCH1-PACK.md` mein. Shayari DRAFT hai, Rishabh apni se badal sakta hai.
- **Reply auto-draft** — comment/DM aate hi template dimaag se draft (price/booking/negative/collab/spam/praise), bhejna haan se.
- **Trend tab** — har channel alag trend note, score, ek click mein pipeline idea.

## System v3 — 13 Dec 2026
- **Generation + SEO tab** — teenon channel ki generation recipe, ek click SEO pack (title/description/caption/hashtag), pipeline mein seedha.
- **Sample reel** `output/system_v1/` — SnapBakchod shayari, RamTech map demo, FrameWala before-after. Full HD.
- Chakkar pakka: research → script → generation → approval → ek-click post → roz analysis → sudhaar (3 flop band, winner 3 angle).

- **SnapBakchod content mix (13 Dec sudhaar):** personal space hai — comedy, situation, gaana (Tirchi Tirchi), shayari. Sirf shayari nahi; hafte ka mix: 3 comedy/situation, 2 face, 1 gaana, 1 shayari.

## System v3 — 13 Dec 2026 (awaaz sudhaar + Tirchi reel)
- **Awaaz ka naya raasta:** Edge neural Hindi (Madhur ladka / Swara ladki) —
  `pipeline/edge_tts_tunnel.py` proxy surang se chalti hai, Google TTS se kahin
  natural. Lehja rate/pitch se (comedy tez/ruk-ruk, shayari dheemi -18%).
- **Comedy V3** `output/system_v3/snapbakchod_comedy_v3.mp4` — visual V2 wala hi
  (theek tha), awaaz Madhur + mummy wali line Swara mein.
- **Shayari V3** `output/system_v3/snapbakchod_shayari_v3.mp4` — SAAF background
  (gehri gradient + sunehri rekha, koi stock photo/ajeeb mahaul nahi), dheemi
  dil-se awaaz. Rishabh feedback: V2 shayari bakwaas thi, awaaz/feel gayab.
- **Tirchi Tirchi anime gaana-reel** `output/system_v3/tirchi_tirchi_anime_reel.mp4`
  — asal gaana @snapbakchod YouTube se (pehle 30s hook), 8 AI anime shot ek hi
  character jodi, lyrics shabd-dar-shabd (Whisper se sune, asal lyrics se sudhaar
  sakte hain), beat cut + light leak.
- **Web app sthiti:** app bani hui hai, local serve jaanch pass (sab file 200).
  Deploy pack taiyaar: `deploy/` folder + `channel-manager-deploy.zip`.
  Link ke liye ek kadam baaki: Netlify Drop / Cloudflare Pages par login karke
  zip/folder daalna (card nahi) — phir wahi link phone+laptop, Add to Home Screen.
