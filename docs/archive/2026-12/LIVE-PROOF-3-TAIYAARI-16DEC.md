# 3 Live Proof taiyaari — 16 Dec 2026 (Rishabh faisla 11:03 IST)
Naye package/micro-cycle band. Mercury sirf proof atke wahi fix kare.

## Sabse bada sach (teeno proof par)
- VM workspace git repo hi nahi hai; Batch28 + Phase A–F + Cycle52–135 + aaj ka Chotu fix GitHub par NAHI hai. GitHub main purana (dcb7622) hai — usmein photo_post chain/button nahi hai.
- Isliye pehla kadam ek hi hai: laptop par code copy + commit + push (Rishabh). Push par tests + deploy-channel-manager (app.js badla hai) apne aap chalenge. Uske baad hi nightly dispatch naye code par chalega.
- Supabase `generation_jobs` TABLE proof ka blocker NAHI hai: asal queue `app_state` JSON ke `data.generation_jobs` mein hai (schema.sql:54-59), table sirf ledger hai, na ho toh error summary mein aata hai, sync nahi rukta (supabase_sync.py upsert_generation_job). Schema chalana phir bhi baithak mein kar lo, par proof uspar atka nahi.
- Posting taale band: POSTING_ENABLED=false, POSTING_NOT_BEFORE=2026-12-17 (nightly.yml).

## Proof 1 — Asal photo Approval mein
Pakka hai:
- Workflow: `.github/workflows/nightly.yml` (schedule 02:00 IST + workflow_dispatch, sirf main). Env mein CLOUDFLARE_ACCOUNT_ID/API_TOKEN, ZHIPU_API_KEY, SUPABASE secrets wired; POSTING band.
- Photo route: `pipeline/gen_images.py` ROUTES cloudflare (FLUX.2 klein-4b, fallback flux-1-schnell) → zhipu → pollinations/ovh sirf REEL_FACTORY_DRAFT_ROUTES=1 par (nightly mein set nahi = draft band). Real-photo gate + provenance sidecar.
- Chain: app "Photo Post banao" button (app.js:1095) → queueGeneration photo_post (caption guard) → sync app_state → nightly run_queued_jobs → `_run_photo_post` (generation_jobs.py:676) → _run_image → render_photo_post 1080x1350 JPEG (channel_formats.py:455) → upload Supabase bucket media-temp (bucket na ho toh service_role khud banata hai, supabase_sync.py:1152) signed URL 7 din → apply_job_result post par media_url+SHA → Approval mediaPlayerHTML img preview + SHA (app.js:673).
Atka hai:
- Push (upar). ZHIPU_API_KEY secret parked hai (docs/MANUAL-DEPENDENCY-AUDIT-14DEC.md:44) — Cloudflare primary kaafi hai, Zhipu sirf backup.
- Photo job ka auto-seed NAHI hai (seed sirf reel + song ka hai). Queue job app button se dalega — kisi post par caption/title hona chahiye.
Agla step: push (Rishabh) → app mein ek post par "Photo Post banao" (Rishabh, 1 tap) → GitHub Actions nightly Run workflow (Rishabh/Muse browser se) → app Sync/refresh, Approval mein photo+SHA dikhe toh proof.

## Proof 2 — Asal MP4 Approval mein chale + asal MP3 baje
Pakka hai:
- Reel: workflow_dispatch par ENSURE_REEL_JOB=true, queue khaali ho toh ensure_reel_job test-reel seed (channel choice snap/editing/ramtech), run_queued_jobs render, ffprobe saboot gate har run par (nightly.yml:186), upload signed URL, video_url post par, Approval `<video controls>` (app.js:669), player_checked asal play par hi.
- Gaana: app "Gaana video banao" button (song_reel, lyrics prompt) → _run_song Kaggle pehle → HF backup (generation_jobs.py:362), audio QA + probe, audio_url, Approval `<audio controls>` (app.js:670). Song outputs teaser+long MP4 dual upload bhi wired.
- 15 Dec local render saboot: teaser 29.71s + long 59.13s MP4 bane, par Pollinations draft photo watermark, gate preview-blocked-quality (docs/OUTPUT-PROOF-15DEC.md) — live proof nahi.
Atka hai:
- Push (upar). Nightly mein ACE_LYRICS env NAHI hai, isliye weekly song seed hamesha WAITING_FOR_LYRICS rahega; MP3 ke liye app se song_reel job lyrics ke saath queue karna hoga. ace-song.yml manual workflow sirf artifact deta hai, Approval mein nahi jata — woh proof ka raasta nahi.
- Kaggle/HF quota + vocal/alignment jaanch live run mein hi pata chalegi; fail ho toh Mercury sirf wahi fix karega.
Agla step: push → app mein gaana post par lyrics ke saath "Gaana video banao" + ek reel job (ya dispatch seed) → nightly Run workflow (channel snap) → Approval mein MP4 play + MP3 play, dono ka player_checked.

## Proof 3 — Chotu live jawab
Pakka hai:
- Worker LIVE jaancha 16 Dec: bina login POST par HTTP 401 {"error":"login lazmi hai (owner)"} — matlab worker chalu hai, CHOTU_OWNER_EMAIL set hai (na hota toh 503), auth gate kaam kar raha hai. CORS sirf app origin, secrets worker mein (deploy-chotu-worker.yml).
- App: aiRouterAsk fetch + Bearer Supabase token + evidence saar (app.js:3523), feature flag ai_backend default ON, CSP connect-src *.workers.dev allowed.
Atka tha, fix ho gaya (code, deploy baaki):
- Backend URL default khaali tha, har device par form bharna padta tha. Fix: kuch stored na ho toh default https://channel-manager-chotu.rishabhmishwork.workers.dev, form se khaali save = opt-out barkarar (app.js + deploy/app.js identical). Test test_cycle116 updated, ALL PASS (dono copy).
Agla step: push+deploy (Rishabh push, deploy apne aap) → app mein login haal mein Chotu se mushkil sawal (Rishabh) → jawab + awaaz aaye toh proof. Login owner email se hi hoga, warna worker 401 dega — ye suraksha hai, bug nahi.

## Rishabh ki ek baithak (sab step ek saath)
1. Laptop par VM code copy + commit + `git push` (exact commands Muse dega). Actions mein tests + deploy green dekho.
2. (Saath mein) Supabase SQL editor mein schema.sql ek baar chalao + signup OFF jaancho — proof blocker nahi, par baaki kaam hai.
3. App kholo, login pakka karo. Ek post par "Photo Post banao", gaana post par lyrics ke saath "Gaana video banao" dabao. Sync ho jane do.
4. GitHub Actions → nightly-channel-loop → Run workflow (main, channel snap).
5. Run khatm ho toh app refresh/Sync: Approval mein photo, MP4 play, MP3 play jaancho.
6. Chotu se ek mushkil sawal puchho, jawab+awaaz jaancho.
Jo atke, wahi ek fix Mercury ko — naya cycle nahi.
