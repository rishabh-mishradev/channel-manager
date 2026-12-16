# Raat ka kaam jaanch + Baithak checklist — 16 Dec 2026
Rishabh order 11:11 IST: "sare channel ka raat wala kaam check kar lo,
apni taraf ka sara kaam complete kar lo, uske baad main baithak lagaunga."
Ye jaanch sirf padh/verify hai — koi naya package, micro-cycle, post,
push, deploy nahi hua. Commit-ready kaam alag chal raha hai.

## Ek line ka sach
Teeno channel ka raat ka kaam **code + script/plan** hai, **live asal
video nahi**. Ek hi rukawat: Batch28 + Phase A–F + Cycle52–136 +
Chotu fix GitHub par nahi hai (main abhi dcb7622). Push bina nightly
naya code chala hi nahi sakta, isliye koi live proof abhi mumkin nahi.
Posting taale band: POSTING_ENABLED=false, POSTING_NOT_BEFORE=2026-12-17.

## Channel-wise jaanch

### SnapBakchod — sabse aage, proof phir bhi baaki
- Bana (script/plan): ChatGPT Package 01–18 complete (136 reel
  Package 17 tak, Package 18 correction ke saath) — ye ChatGPT chat
  mein hain, repo/app mein ingest NAHI hue, system khud nahi uthayega.
- Bana (code): snap_engine (last-60 cooldown), photo_post poori chain
  (Cycle52–56), gaana chain (Kaggle→HF, teaser+long dual upload),
  posting dispatcher suraksha (Cycle57–136 ke zyadatar fix isi
  posting/approval/sync suraksha par hain).
- Asal media (file saboot, aaj ffprobe se jaancha):
  - output/output_proof_15dec/render/ teaser MP4 1080x1920, 29.71s,
    9,940,612 bytes; long MP4 1920x1080, 59.13s, 22,752,163 bytes.
    Dono asal code se render hue, par photo Pollinations draft
    (watermark) thi, quality gate `preview-blocked-quality` sahi
    band raha (docs/OUTPUT-PROOF-15DEC.md). Post-ready NAHI.
  - output/kaggle_ace/ teeno MP3 take asal hain: har ek 60.0s,
    1,441,196 bytes. Take1 Rishabh ko sahi laga tha.
- Adhura: asal photo (Cloudflare FLUX.2) live kabhi bani nahi;
  vocal/alignment jaanch live run mein baaki; MP4/MP3 Approval mein
  live kabhi chala/baja nahi.

### FrameWala — kagaz par taiyaar, media 0
- Bana (script/plan): Package 1–16 complete (reel+photo+song plan
  har ek mein) — ChatGPT chat mein, ingest nahi hue.
- Bana (code): framewala_variety + effect registry 18 effect
  (Phase A), 50-cooldown ledger (Phase B), channel production plan
  6/week (Phase D). Sachhi seema code mein likhi hai: effect abhi
  `blueprint_only` hai, renderer har effect ko alag ffmpeg filter
  se nahi chalata.
- Asal media: raat ka koi naya FrameWala MP4/photo NAHI. Purana
  output/batch_week1/editing_reel.mp4 13 Dec ka hai, raat ka nahi.
  YouTube channel framewala.editing@gmail.com par abhi bana bhi nahi
  (Rishabh ka step).

### RamTech Labs — plan sabse zyada, video sabse peeche
- Bana (script/plan): 17 kits complete (Client Delivery se
  International Client Expansion tak) — ChatGPT chat mein, ingest nahi.
- Bana (code): ramtech_p0 privacy gate, WEEKLY_TOPICS, production
  plan 6/week (Phase D); concept HOLD — asal screenshot bina READY
  nahi, ye code ka niyam hai.
- Asal media: raat ka koi RamTech video NAHI. Purane
  batch_week1/ramtech_demo.mp4 + ramtech_tech.mp4 13 Dec ke hain.

### Teeno ke liye saanjha raat ka kaam
- Batch28 (retention curve, best-time, visual-review, rights
  hash-chain, photo-post renderer, BGM/cover/thumbnail, TTS
  fail-closed) + Phase A–F + Cycle52–136: sab VM code mein lage,
  tests pass ke report docs/ mein hain (108 Mercury cycle report
  file). Ye sab suraksha/wiring hai, output nahi — micro-fix ko
  output kehna galat hoga.
- Chotu: worker live hai (bina login 401 = auth gate kaam kar raha),
  Backend URL default fix code mein lag gaya, deploy push ke baad.
- Packages ingest: NAHI hue. ChatGPT chat se system kuch nahi
  uthata; ingest alag kaam hai, baithak ke baad ka.

## Percentage (andaaza hai, measurement nahi — basis ke saath)
- Code/wiring: ~85–90% (pipeline, queue, render, Approval, locks,
  Chotu worker sab code mein; bacha push/deploy/live jaanch).
- Asal output jo Rishabh dekh kar pass kare: ~45–55% se upar nahi,
  woh bhi Snap ki wajah se (render MP4 + MP3 file saboot).
  FrameWala/RamTech ka live video output abhi 0%.
- Rishabh ke level (real-life photo har line, painting nahi, awaaz
  sar-sar nahi, impress kare): wahan pakka daava mumkin nahi jab
  tak asal photo route se ek photo live aakar woh khud na dekhe.

## checklist-ops failure (16 Dec, GitHub Actions) — proof rokta hai?
- Workflow kya hai: .github/workflows/checklist-ops.yml — keep-alive,
  IG token jaanch, subah alert. Posting yahan kabhi nahi hota.
- Sabse sambhav wajah (log dekha nahi, code+secret list se andaaza):
  secret preflight mein META_TOKEN_ISSUED_AT lazmi hai, aur 16 Dec
  11:04 IST jaanchi 23 secret naamon ki list mein ye naam NAHI tha.
  Preflight fail = run shuru mein hi laal (21s mein khatm hona isi
  se milta hai).
- Proof rokta hai? NAHI. Nightly/deploy/tests alag workflow hain;
  3 proof ispar atke nahi. Asar sirf itna: IG token jaanch/alert
  nahi chal raha.
- Fix (baithak mein 1 minute, optional): GitHub Secrets mein
  META_TOKEN_ISSUED_AT naam se token jaari hone ki tareekh daalo.
  Value chat mein kabhi nahi, seedha GitHub par.

## Baithak checklist — Rishabh ke exact steps, kram se
Har step: PASS dikhe toh aage, FAIL dikhe toh wahi ruk kar screenshot
Muse ko — Mercury sirf wahi ek fix karega, naya cycle nahi.

1. **Push** (commit-ready taiyaar hone par, exact PowerShell commands
   Muse dega). PASS: push bina error khatm. FAIL: error ka
   screenshot, aage mat badho.
2. **Actions green check**: GitHub → Actions. PASS: tests +
   deploy-channel-manager + deploy-chotu-worker teeno green.
   FAIL: jo laal hai uska naam/screenshot Muse ko.
3. **(Saath mein, optional)** Supabase SQL editor mein schema.sql ek
   baar + signup OFF jaanch; GitHub Secrets mein META_TOKEN_ISSUED_AT.
   Ye proof blocker nahi, atko mat ispar.
4. **App login**: channel-manager-rishabh.pages.dev kholo, owner
   email se login pakka. PASS: app khule, sync ho. FAIL: login
   error screenshot.
5. **Photo job**: ek post (caption/title wala) par "Photo Post
   banao" tap. PASS: job queue mein dikhe. FAIL: button hi na dikhe
   = deploy purana hai, step 2 par wapas.
6. **Gaana job**: gaana post par lyrics ke saath "Gaana video banao".
   Lyrics exact: "Abhi shok ke liye likhta hu / Kabhi jarurat ban
   jayegi / Aaj lafzon mein bayaan karta hoon, / Kal yehi mohabbat
   ban jayegi". PASS: job queue mein. FAIL: lyrics bina job =
   WAITING_FOR_LYRICS atka rahega, dobara lyrics ke saath dalo.
7. **Nightly dispatch**: GitHub Actions → nightly-channel-loop →
   Run workflow (branch main, channel snap). PASS: run chale aur
   green khatm ho (samay lagega, Kaggle gaana sabse dheema).
   FAIL: laal step ka naam/screenshot.
8. **Approval jaanch** (app refresh/Sync ke baad):
   - Photo dikhe + SHA likha ho, photo real-life lage, watermark
     na ho = Proof 1 PASS. Draft/watermark/painting = FAIL.
   - MP4 play dabane par chale = aadha Proof 2 PASS. Sirf thumbnail
     /kala player = FAIL.
   - MP3 play par baje, shabd saaf = Proof 2 PASS. Awaaz na aaye
     ya shabd bigde = FAIL, wahi fix hoga.
9. **Chotu sawal**: app mein Chotu se ek mushkil sawal. PASS: jawab
   likha aaye + awaaz bole. FAIL: 401/login error = owner email se
   login nahi hai; khaali jawab = screenshot Muse ko. = Proof 3.
10. **Posting**: kuch post NAHI karna — 17 Dec + final OK tak band,
    baithak mein bhi nahi.

## Muse ki taraf se complete / baaki
- Complete: raat ke kaam ki jaanch (ye report), 3-proof taiyaari
  report, Chotu URL fix code mein, checklist-ops wajah pata.
- Alag agent kar raha hai: commit-ready (bundle + push commands).
- Baaki (baithak ke baad): packages ingest, FrameWala YouTube
  channel (Rishabh), Kaggle auto-close wiring jaanch, vocal/
  alignment live nateeja.
