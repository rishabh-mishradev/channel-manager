# Generation-First Jaanch — 16 Dec 2026

Rishabh ka sakht order (11:30 IST): Channel Manager ka asal kaam
generation hai — har channel ke liye alag video/image generation system
khud kare, hafte mein RamTech 6, FrameWala 6, SnapBakchod baaki
(3 shayari + 4 comedy + 1 song long, usi long se short Instagram ke
liye), trending niche videos/channels dekh kar copy+improvement.
Temporary khush karne wala kaam nahi.

Ye report code padh kar likhi hai, file:line saboot ke saath.
**Live proof abhi bhi 0 hai** — code GitHub par push nahi hua
(main dcb7622), isliye nightly naya code chala hi nahi sakta.
Draft photo ko photo nahi bola gaya hai kahin.

---

## 1. Sabse bada sach — quota kagaz par tha, ab fix hai

Weekly quota code mein asal tha:
`pipeline/weekly_queue.py:55-59` — snap {shayari 3, comedy 4,
song_master 1}, editing {reels 6}, ramtech {reels 6}.
`apply_weekly_plan` nightly mein juda tha
(`pipeline/nightly_run.py:626`), **lekin `WEEKLY_QUEUE_ENABLED`
flag nightly workflow mein tha hi nahi** — matlab har raat seed
0, quota sirf kagaz. Yahi sabse badi generation rukawat thi.

**Fix (is jaanch mein):**
- `.github/workflows/nightly.yml` — `WEEKLY_QUEUE_ENABLED: "true"`
  + `RESEARCH_LOOP_ENABLED: "1"` joda. Posting taale waise ke
  waise band (`POSTING_ENABLED=false`, `POSTING_NOT_BEFORE=2026-12-17`).
- Seed ke saath **asal rotating topic** joda
  (`weekly_queue.py` `_SEED_TOPICS`): har channel/kind ke 6 topic,
  hafte+slot se ghumte hain. Pehle seed mein sirf placeholder
  script tha.
- **Placeholder script render band** (`generation_jobs.py`
  `_run_reel`): `seed_placeholder` / "SEED PENDING" lines kabhi
  render nahi hongi — lines khaali karke `script_lines` topic se
  asal script banata hai (dynamic engine, Groq→Gemini,
  `dynamic_prompt_engine.py:685`). Pehle flag on karte hi
  placeholder hi video ban jata — ye dusri chhupi rukawat thi.

Nightly seema: kul 7 job/raat (`GENERATION_JOBS_LIMIT`),
per-channel 2/raat default (`generation_jobs.py:2185`) — hafte
mein 14/channel tak, 6 ke quota ke liye kaafi. Song cap 1/raat.

## 2. Channel-wise generation chain

### SnapBakchod — chain sabse poori, live proof baaki
- **Image:** per-line asal photo, Cloudflare FLUX.2 → Zhipu
  (`gen_images.py:680,707,843`); Pollinations/OVH draft route
  `REEL_FACTORY_DRAFT_ROUTES=1` bina band (`gen_images.py:760`),
  nightly mein ye env nahi hai — draft photo reel mein ghus hi
  nahi sakti, gate rokta hai (`reel_factory.py:1505` backgrounds,
  snap par photo na mile toh `SnapPhotoUnavailable`).
- **Video:** `_run_reel` (`generation_jobs.py:1067`) →
  `script_lines` (`reel_factory.py:675`, snap_engine plan +
  dynamic engine) → `render_with_meta` (`reel_factory.py:3112`)
  → quality gate → upload → Approval. Local render saboot hai
  (teaser 29.71s + long 59.13s) par draft photo par gate ne roka
  tha — sahi roka.
- **Script:** topic/hook se dynamic engine asal script banata hai;
  LLM fail ho toh local fallback lines hain
  (`reel_factory.py:761`) — **ye repeat ka khatra hai**, fallback
  wahi 4 line har baar. Novelty gate duplicate rokta hai, par
  fallback par video rukegi, nayi nahi banegi.
- **Generation % (andaaza, basis upar): code-chain ~70%,
  live output 0%.** Push ke baad pehli raat se shayari/comedy
  seed → script → per-line photo (CF key chale toh) → MP4
  Approval tak ka raasta asal hai. CF/Zhipu live kabhi chala
  nahi — wahi pehla proof hai.

### FrameWala (editing) — quota seed hoga, render atka hai
- Script/variety asal hai: `framewala_variety.pick_next` har reel
  unique style/effect (`reel_factory.py:728`), weekly 6 seed ab
  topic ke saath aayenge.
- **Lekin render hamesha blocked hai:** `backgrounds()`
  (`reel_factory.py:1536`) asal before/after photo jodi maangta
  hai (`EDITING_BEFORE_AFTER_DIR` / `inputs/editing`), na mile
  toh `ValueError` — nightly runner par aisi koi input photo hai
  hi nahi. Effect registry bhi `renderer="blueprint_only"` hai
  (`effect_registry.py:54`) — renderer asal filter nahi chalata.
- Ye gate jaan-boojh kar lagaya gaya tha (nakli mockup band),
  isliye chup-chaap dheela nahi kiya. **Rishabh ka faisla
  chahiye:** (a) system AI photo bana kar usi par asal edit
  filter laga kar before/after dikhaye (generation asal hoga,
  photo AI ki hogi — label saaf rahe), ya (b) Rishabh asal
  before/after photo de. (a) bina FrameWala ke 6/week kabhi
  nahi banenge.
- **Generation %: code-chain ~35%, live 0%.**
- **18 Dec update:** weekly FrameWala format jobs now use the AI-photo edit
  renderer and the rendered-effect ledger described in
  `PHASE-ABC-EFFECT-REGISTRY-16DEC.md`. The previous before/after-folder
  blocker and decision request describe the 16 Dec state, not the current
  code. A live generation and Approval review are still not verified.

### RamTech — concept HOLD, generation jaan-boojh kar band
- Weekly 6 topic seed asal hai (`ramtech_p0.py:270,279`), par
  sab `generation_status="hold"`, `concept_only=True`.
- Gate (`ramtech_p0.py:152,205`): asal screenshot/screen-record
  file item mein na ho toh HOLD — "mockup sirf CONCEPT hai".
  Nightly state ke item mein local file path ho hi nahi sakta,
  matlab **RamTech video nightly mein kabhi ban hi nahi sakta**
  is gate ke saath. Drawn mockup scene code mein hai
  (`reel_factory.py:982,1530`) par gate use READY nahi hone deta.
- Ye bhi purana faisla hai (asal demo bina READY nahi), dheela
  nahi kiya. **Rishabh ka faisla chahiye:** (a) demo sites ke
  asal screenshot system khud le (headless browser, cloud mein)
  aur wahi gate pass kare — asal generation ka raasta yahi hai;
  ya (b) mockup video ko "concept demo" label ke saath allow
  karo. Bina faisle RamTech 6/week kagaz rahega.
- **Generation %: code-chain ~30%, live 0%.**

## 3. Snap song chain — kahan tuti hai

Chain code mein poori judi hai:
lyrics → `_run_song` (`generation_jobs.py:362`, Kaggle pehle →
HF official → HF fallback, `ACE_ROUTE=auto`) → audio QA →
vocal+alignment jaanch (`generation_jobs.py:229`, Whisper Groq
route `whisper_captions.py:397`) → `song_video.render_song_outputs`
(`song_video.py:1108`, per-line photo + long 1920×1080 + teaser
1080×1920, dono ffprobe) → photo/derivative/acceptance gate →
dual upload → Approval mein teaser+long+MP3.

Tuti hui jagah:
1. **Lyrics har hafte Rishabh ko dene hain.** Weekly song seed
   `ACE_LYRICS` env maangta hai (`nightly_run.py:303`), nightly
   workflow mein ye env nahi — seed `WAITING_FOR_LYRICS` par
   rukta hai. App se "Gaana video banao" lyrics ke saath queue
   karna hi asal raasta hai. System khud lyrics nahi likhta —
   ye Rishabh ke shabd wala niyam hai, sahi hai.
2. **Vocal/alignment gate sakht hai:** gaana ban bhi jaye toh
   Whisper transcription par shabd saaf na milein toh
   `WAITING_FOR_VOCAL_REVIEW` — video nahi banega. Kaggle take1
   mein "shok→shook" hua tha, ye gate wahi pakdega. Gate sahi
   hai, par pehla live gaana yahin atke toh hairani nahi.
3. Kaggle route `KAGGLE_USERNAME/KAGGLE_KEY` secret par hai
   (`kaggle_api.py:83`) — secret GitHub mein hain (11:04 jaanch),
   par nightly se Kaggle kabhi chala nahi, auto-close bhi
   verify nahi.

## 4. Trending — asal kya hai, naam kya hai

Asal hai:
- `official_trends.collect()` (`official_trends.py:634`): Google
  Trends RSS + YouTube Data API search (3 niche query: hindi
  shayari reel / cafe qr ordering / wedding editing reel,
  views/stats ke saath) + competitor watchlist
  (playlistItems, 1 unit/channel).
- **Is jaanch ka fix:** pehle collect prompts ke BAAD chalta tha,
  trending sirf pack mein padta tha, script hamesha fixed topic
  ("shayari intezaar" aadi, `nightly_pack.py:56`) se banta tha.
  Ab trending pehle collect hota hai, har row par `niche_channel`
  tag lagta hai (`official_trends.py` collect), aur usi niche ki
  sabse zyada dekhi gayi trending video ka title us channel ka
  topic banta hai (`nightly_pack.py` build_pack) — dynamic
  engine us par apna script banata hai, dedupe history ke saath.
  Copy nahi, usi vishay par apna version — yahi copy+improvement
  ka asal matlab hai jo code kar sakta hai.
- Research loop ab nightly mein on hai (`RESEARCH_LOOP_ENABLED=1`):
  analytics dashboard + research briefs (`nightly_pack.py:345`).

Naam hi hai / band hai:
- **Competitor watchlist band hai:** `COMPETITOR_CHANNEL_IDS`
  env nightly mein set nahi — koi competitor channel asal mein
  dekha nahi ja raha. Rishabh ko har niche ke 3-5 channel ID
  dene honge, tabhi ye chalega.
- System video **dekhta** nahi hai — title/views/description
  padhta hai. Frame-by-frame samajhna, hook ka pehla 2 second
  naapna — ye code mein nahi hai, jhooth nahi bolenge.
- Apne channel ki analytics se seekhna tabhi hoga jab asal
  video post hokar views aayenge — abhi data hi nahi hai.

**Trending %: code-chain ~40%, live saboot 0** (YouTube API
nightly mein chala hai ya nahi, push ke baad pehle run se pata
chalega).

## 5. Push ke baad kya chalega, kya nahi

Chalega (pehli raat se, key/quota sahi rahe toh):
- Weekly seed: Snap 8 + FrameWala 6 + RamTech 6 job state mein.
- Snap shayari/comedy: topic → asal script → per-line photo
  (Cloudflare) → MP4 → Approval. Photo route fail ho toh job
  saaf wajah ke saath rukega, draft photo nahi ghusega.
- Nightly prompt trending title se banega.
- App se queue kiya photo_post / song_reel (lyrics ke saath).
- Chotu live jawab (backend URL default fix zip mein hai).

Nahi chalega (faisla/input baaki):
- FrameWala video — before/after input ya AI-photo-edit faisla.
- RamTech video — asal screenshot route ya concept-label faisla.
- Weekly gaana khud — lyrics Rishabh/app se hi aayenge.
- Competitor watch — channel ID list baaki.
- Posting — 17 Dec + Rishabh final OK tak band, taale lage hain.

## 6. Is jaanch mein badli files + test

- `.github/workflows/nightly.yml` — weekly + research flag on.
- `pipeline/weekly_queue.py` — seed topic rotation.
- `pipeline/generation_jobs.py` — placeholder render band.
- `pipeline/official_trends.py` — niche_channel tag.
- `pipeline/nightly_pack.py` — trending-first topic feed.
- `pipeline/tests/test_generation_first_16dec.py` — naya test.

Test: naye 5 + weekly 29 = 34 pass; nightly pack/workflow/
phase6 = 89 pass. Koi post/push/deploy nahi kiya.

**Dhyaan:** overlay zip (`channel-manager-overlay-16dec.zip`)
is fix se PEHLE bani thi — push se pehle zip dobara banani hogi
taaki ye 6 file bhi jaayein, warna weekly flag phir kagaz rahega.

## Cadence sudhaar (Rishabh, 16 Dec 11:38 IST)
- RamTech: total hafte mein 6 video — har din ek, ek din chhutti (Ravivaar rest).
- FrameWala: total hafte mein 6 video — har din ek, Ravivaar rest.
- SnapBakchod: har din ek short (7/week: 3 shayari Som/Budh/Shukra + 4 comedy Mangal/Guru/Shani/Ravi) aur Ravivaar ko short ke saath song long video bhi extra.
- Kul short masters 19/week (7+6+6) + 1 song long; song teaser long se nikla derivative hai, alag short master nahi.
- Seed job mein scheduled_weekday/scheduled_day aata hai. Posting taale band: POSTING_ENABLED=false, POSTING_NOT_BEFORE=2026-12-17.

## Rishabh faisla 16 Dec 11:45 IST — FrameWala variety + RamTech occupation

- FrameWala sirf before/after nahi: Package 1-16 vishay (portrait grade,
  bicycle crop, architecture perspective, night-market low-light, monsoon
  B&W, sprinter panning, macro marigold, Narmada panorama, thali white
  balance, Bhopal HDR, Bee Falls ND, Hanle Milky Way, potter flash, CPL
  glass bangles, aperture Old Delhi, kite silhouette) + AI photo par asal
  edit filter wala before/after = 17 format, har din alag, hafta+slot
  rotation, repeat nahi. Asal before/after jodi mile toh wahi pehle;
  na mile toh AI photo sirf photo-quality route (Cloudflare/Zhipu) se,
  draft route band, phir asal Pillow edit filter.
- RamTech: asal services (docs/HISAAB-PLAN.md, demo mirror
  ramtechlabs-demo.surge.sh) — websites, apps, online store, QR ordering,
  booking, billing/POS, CRM/admin, lab/clinic software, landing page,
  WhatsApp automation, logo/brand, NFC review card, SEO/Google profile,
  maintenance. Har din alag occupation (kirana, cafe, clinic, salon,
  coaching, garage, kapda dukaan, guest house, lab, restaurant aadi 18
  rotation) + service + asal problem. Asal screenshot na ho toh saaf
  "concept demo" label ke saath video chalega; bina label mockup HOLD.
  Jhootha client/result/price nahi.
