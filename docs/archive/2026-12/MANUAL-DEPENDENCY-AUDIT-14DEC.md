# Manual-dependency audit — 14 Dec 2026

Rishabh ka sawaal: "tu thodi rahega hamesha — Channel Manager mein
kya hai jo band karna/khud karna sunishchit karega?" Ye audit woh
sab kaam hai jo Muse/Rishabh haath se kar raha tha jo system ko
khud karna chahiye. Har ek ka nateeja: FIX (system khud karega),
OWNER (faisla sirf Rishabh ka, jaan-boojh kar), ya EK-BAAR (setup
ek baar, phir khud).

## FIX ho gaya is round mein
1. **Kaggle notebook haath se import + Run All + zip download** →
   `pipeline/kaggle_api.py`: system Kaggle API se notebook push
   (GPU+internet), status poll, output download, manifest
   audio-ready jaanch khud karta hai. Session band notebook ke
   AUTO-BAND cell + 45-min hard timeout par (pehle round).
   EK-BAAR baaki: Kaggle API token → GitHub Secrets
   `KAGGLE_USERNAME` + `KAGGLE_KEY`. Tab tak job
   WAITING_FOR_FREE_GPU, nakli gaana nahi.
2. **ACE_ENABLED haath se kholna** → khatm. Queue mein gaana job
   hi kaafi; sirf `ACE_ENABLED=false` kill-switch hai. HF token
   na ho toh seedha Kaggle, blocked nahi.
3. **Final OK ke liye GitHub secret badalna** → app mein
   "Final OK" toggle (`state.postingFinalOk`). Tareekh ka hard
   floor (17 Dec) toggle par bhi laagu — 16 Dec se pehle koi
   raasta posting nahi kholta.
4. **Analytics token naam mismatch** (code `IG_ACCESS_TOKEN`
   dhoondhta tha, secret `IG_TOKEN_SNAP` hai — isliye manual CSV
   par girta tha) → asal secret naam + posting.py ke verified
   IG user-id map se uid khud.

## OWNER ke faisle (system jaan-boojh kar nahi karega)
- Har post ka exact-file approval (SHA) — Rishabh.
- Final OK toggle dabana — Rishabh (kab chalu karna hai).
- FrameWala/RamTech 6 kul ya 6 har platform — faisla baaki,
  tab tak posting band (PENDING_OWNER_DECISION).
- Gaane ke lyrics/shayari ke shabd — Rishabh ke apne.
- Profile photo/banner apply — final OK ke baad.

## EK-BAAR setup baaki (phir khud chalega)
- Kaggle API token secret (upar #1).
- Supabase `schema.sql` ek baar SQL editor mein (generation_jobs,
  asset_registry table) — DDL ka koi free API raasta nahi;
  table na ho toh ledger saaf fail hota hai, jhootha pass nahi.
- ZHIPU_API_KEY / PIXABAY_API_KEY secret (parked, Rishabh ka
  faisla) — bina inke Cloudflare photo route chal raha hai.
- YouTube OAuth Testing→Production jaanch (refresh token 7 din
  mein expire ho sakta hai) — ek baar console mein.
- IG long-lived token refresh: `meta_token_refresh.py` jaanch
  karta hai; naya token GitHub Secret mein haath se badalna
  padta hai (secret likhne ka API token browser mein nahi
  rakhte — suraksha). Expiry se pehle alert aata hai.
- Repo abhi public hai (ChatGPT jaanch ke liye) — kaam khatm
  hote hi private karna Muse ki zimmedari, vaada pakka.
- Code badlav laptop se `git push` Rishabh karta hai (SSH par
  GitHub credential nahi) — ye Channel Manager ka nahi, banane
  ke chakkar ka kaam hai; system chalne ke liye push nahi
  chahiye, nightly schedule khud chalta hai.

## Khud chalne wala chakkar (pehle se)
- Nightly 02:00 IST: trends, script, reel render, novelty
  last-60 gate, Supabase sync, approval queue, Telegram alert.
- Subah 09:00 checklist-ops: approval alert + keep-alive.
- Posting: taale khule + approval SHA mile toh khud, har
  delivery se pehle exact bytes dobara hash.
- Quota khatm = WAITING_FOR_FREE_GPU/QUOTA, paid fallback kabhi
  nahi, agle chakkar mein khud retry.

## Phase list — kitna baaki hai (ChatGPT review se confirm)
ChatGPT ka master plan: Phase 0 baseline/safety, 1 manifest/
schedule, 2 trends/analytics, 3 novelty ledger, 4 creative
engines/renderers, 5 song factory, 6 quota-aware workers,
7 approval/publishing, 8 analytics learning, 9 seven-day
shadow run.
Haalat 14 Dec raat: 0/1 ke baad 1.1, 1.2, 1.3, 1.3R sudhaar
chakkar chale — ChatGPT har baar kami nikaal kar Phase 2 roke
hue hai. Asal mein 3/5/6/7 ke bade hisse (novelty gate, Kaggle
gaana asal bana, quota waiting, SHA approval) pehle hi ban
chuke hain, isliye bacha hua asal kaam:
1. **1.3R acceptance** — ChatGPT ki aakhiri kami list pass +
   CI green ek hi SHA par. (Chal raha hai.)
2. **Phase 2** — trends/analytics read-only (6 channel×platform).
3. **Phase 4 gehrai** — asal style-specific renderer (abhi
   effect-recipe metadata hai, har style ka asal render nahi).
4. **Phase 8** — analytics se seekh (winner/flop, 24h/72h/7d).
5. **Phase 9** — 7 din shadow run (bina post kiye poora chakkar),
   phir Rishabh ka final OK aur asal posting.
Matlab: neev + gaana + reel + taale ban chuke; baaki jaanch
pass, trends/analytics, renderer gehrai, seekh, aur 7-din
shadow saboot. Posting 16 Dec ke baad bhi sirf final OK par.
