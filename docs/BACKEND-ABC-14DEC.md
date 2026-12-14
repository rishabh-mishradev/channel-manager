# Backend a–c jaanch + fix (14 Dec 2026)

Scope: (a) prompt engine dedupe/hook rotation ki asal wiring
nightly/generation mein, (b) ACE worker song job ka asal raasta/gate,
(c) FLUX thumbnail engine wiring. `app.js` haath nahi lagaya.
Posting ke dono taale (`POSTING_ENABLED=false`,
`POSTING_NOT_BEFORE=2026-12-16`) waise ke waise hain.

## Jaanch mein mila sach (fix se pehle ka saboot)

1. **Prompt/hook har raat wahi.** Topic pakka, seed topic+channel se
   pakka, hook history kabhi pass hi nahi hoti thi
   (`checklist_ops.ops_report` → `next_hook(history=None)`, seed bhi
   pakka) aur `prompt_history.json` CI runner par persist nahi hoti
   (commit wapas nahi jata). Chalakar dekha: do raat prompt hash
   `193c6490…` dono baar, hook `pov` dono baar. History mil bhi jaye
   toh `generate()` wahi prompt warning ke saath wapas deta tha aur
   nightly use phir bhi bhej deta tha. IDEA post ka title
   `topic | channel` pakka tha — pehli raat ke baad naya post judta
   hi nahi tha.
2. **ACE song job aadha juda tha.** Sirf official Space (fallback
   Spaces sirf haath wale ace-song workflow mein), lyrics na hon toh
   chup-chaap purana pakka gaana gayega (`current_lyrics()` fallback),
   lyrics 6 line par kat jate the, aur gate env dict padhta tha jabki
   `ace_submit` `os.environ` — env alag ho toh "ACE-Step fail:
   dry-run" jaisi galat wajah (chalakar pakda). Download asal audio
   hai ya error page, ye jaanch hi nahi thi. Nightly dispatch par
   queued song + alag ACE step dono chal kar quota dugna jal sakta
   tha (sirf note mein chetaavni thi). Ek raat mein 3 gaane bhi queue
   ho sakte the — ZeroGPU quota ~5 min/roz par doosra marega aur
   nightly timeout mein state sync bhi atak sakta tha.
3. **FLUX thumbnail juda hi nahi tha.** `thumbnail_engine.ab_variants`
   ko nightly/generation mein koi bulata hi nahi tha (sirf test +
   checklist mein HTML string). Queue mein `kind=thumbnail` seedha
   `image` ban jata tha — 768x1344 portrait photo, bina text, 1280x720
   thumbnail nahi. `thumbnail_url` state tak jaane ka raasta bhi
   nahi tha (`apply_job_result` sirf `media_url` likhta tha).

## Kya fix/juda (asal code)

### (a) Dedupe + hook rotation
- `nightly_run` ab Supabase state **pehle** padhta hai,
  `supabase_sync.extract_histories(state)` se prompt-hash + hook
  history nikaal kar `nightly_pack.build_pack(history, hook_history)`
  ko deta hai. Pack apni updated `promptHistory`/`hookHistory` laata
  hai; merge use state mein likhta hai — top-level
  `nightlyPromptHistory`/`nightlyHookHistory` ke saath har prompt ke
  andar bhi copy, kyunki app ka `migrate()` top-level naye field uda
  deta hai par `nightlyPrompts` ke object rakhta hai. Matlab history
  app sync ke baad bhi bachi rehti hai (test se pakka).
- Har channel ka hook `hook_rotation.next_hook` se history ke saath
  chuna jata hai aur prompt ke andar jata hai (hash bhi badalta hai);
  checklist plan wahi hook reuse karta hai, dobara pick nahi.
- Seed mein tareekh hai; repeat hash par engine LLM call se **pehle**
  seed badal-badal kar naya combo dhoondhta hai (40 koshish). Saare
  combo khatm hon tabhi `repeat_90d` + warning — sach chhupa nahi.
- IDEA post: title hook line se, dedupe prompt hash se (purane pack
  par purana title-dedupe). Har raat naya IDEA post judta hai.
- Generation queue tak bhi: `run_queued_jobs` state ki history har
  job ko deta hai; reel script dedupe+hook ke saath banti hai, aur
  nightly IDEA post ka title hi hook line hai toh script usi par.
- Generation se pehle pehla upsert: lamba job timeout par bhi aaj ke
  prompt + history state mein bach jate hain.

### (b) ACE song job
- Raasta: `ACE_ROUTE=auto` (nightly mein set) — official Space,
  fail ho toh fallback Spaces (`ace_kaggle/ace_spaces`). Quota
  khatm wali galti par fallback **nahi** chalta (quota caller-wise
  ek hi hai). `official`/`fallback` alag se bhi maang sakte ho.
- Gate: `ACE_ENABLED` + `HF_TOKEN` (ya saaf `ACE_ANONYMOUS`), aur
  **lyrics gate** — job ke lyrics/lines/script ya `ACE_LYRICS` na ho
  toh blocked + wajah, purana gaana dobara nahi gayega. Lyrics ab
  40 line tak (6 par katna band); `bpm`/`duration`/`style` job se.
- Ek hi env har jagah: `ace_submit`/`ace_payload`/`current_lyrics`/
  `submit_with_fallback` ab `env=` lete hain — gate aur andar ka
  raasta alag env nahi padhenge.
- Audio jaanch: download MP3/WAV/OGG/FLAC magic + ≥10KB na ho toh
  error, `done` nahi (error page `.mp3` nahi banega).
- Ek raat ek gaana (`ACE_SONGS_PER_NIGHT=1` nightly mein); baaki
  song job `queued` rehte hain wajah ke saath.
- Nightly ka alag ACE step ab khud skip hota hai jab queued song
  job usi run mein chal chuka ho (summary jaanch kar) — quota dugna
  nahi jalega.
- Fail/quota par `ace-kaggle-jobs.json` artifact mein taiyaar milta
  hai (Kaggle notebook wala shape).

### (c) FLUX thumbnail
- `kind=thumbnail` ab alag runner hai: 1280x720 background +
  `thumbnail_engine` Pillow text A/B/C variant, main variant C
  (photo+strip) artifact, baaki variant bhi saath.
- FLUX background sirf photo-quality route (Cloudflare FLUX /
  Zhipu, 1280x720 maang kar) aur **sirf Snap par** — RamTech/
  Editing par AI background niyam se band hai; wahan `bg_path` mein
  asal screenshot/before-after do toh variant C usi par, warna
  brand-rang Pillow variant aur note mein wajah saaf.
- FLUX key na ho toh A/B Pillow thumbnail banta hai par route
  `pillow-thumbnail-engine (FLUX nahi chala)` likhta hai — jhootha
  FLUX daava nahi. `require_flux=true` ho toh blocked + wajah.
- Nightly wiring: `THUMBNAIL_NIGHTLY=true` (workflow mein set) par
  har nightly prompt ka thumbnail banta hai, Supabase Storage upload
  hokar `thumbnail_url` prompt + IDEA post mein jata hai; upload
  fail ho toh URL khaali + wajah, file artifact mein.
- Job nateeja state tak: `thumbnail_url`/`audio_url`/`video_url`
  kind ke hisaab se, route + note `analysisNote` mein bhi.

## Test saboot
- Naya `pipeline/tests/test_backend_abc_14dec.py`: **17/17 pass** —
  dedupe retry, hook prompt/hash mein, 4 raat prompt/hook repeat
  nahi + har raat 3 IDEA post + app-migrate ke baad history wapas,
  nightly state-pehle, ACE lyrics gate (quota nahi jala), env ek,
  official→fallback, quota par fallback band + Kaggle file, nakli
  audio done nahi, ek-raat-ek-gaana cap, thumbnail kind alag,
  Pillow fallback note, require_flux blocked, RamTech par FLUX band
  (key hone par bhi call nahi), Snap FLUX 1280x720 variant C,
  thumbnail_url state tak, nightly thumbnail gate.
- Purani suite: tab-qa-backend 47/47, checklist-ops 5/5,
  audit-automation 5/5, master-checklist+reel-factory+brain-telegram
  +posting+real-photo 59/59, ace-kaggle 7/7.
- Bina secret asal smoke: pack bana (3 prompt, teeno naya hash/hook),
  sync saaf skip wajah ke saath, teeno thumbnail artifact mein
  (Pillow route, FLUX key nahi — note saaf), exit theek.
- `nightly.yml` YAML parse pass; dono posting taale band mile.

## Seema — jo asal nahi ho sakta / abhi baaki hai
1. **Asal FLUX thumbnail aur asal ACE gaana live nahi jaancha gaya**
   — is VM par Cloudflare/HF key nahi hai (key GitHub Secrets mein
   hai). Raasta code+nakli-route test se pakka hai; pehla asal saboot
   agle nightly run / ace-song Run par milega. FLUX.2 klein 1280x720
   na de toh schnell square fallback variant C mein crop hoga; Zhipu
   1280x720 size na maane toh woh route fail likh kar Pillow par
   aayega — dono haal mein jhootha daava nahi banega.
2. **Supabase secrets bina dedupe/rotation raat-dar-raat nahi
   chalega** — history tab sirf pack artifact/repo-file mein rehti
   hai, agla CI run use nahi dekhta. Pack ke `historyNote` mein ye
   saaf likhta hai. `SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY`
   GitHub Secrets mein dalte hi ye apne aap pakka ho jayega.
3. **Kaggle worker haath ka hai** — notebook/GPU Kaggle account par
   hai, yahan se asal mein nahi chal sakta. Backend sirf taiyaar
   `ace-kaggle-jobs.json` deta hai; chalana Rishabh ko hoga.
4. **Analytics se winner-hook wazan abhi band hai** — YouTube API
   rows mein `hook_id` aata hi nahi, bina data ke nakli score nahi
   banaya. Rows mein hook_id aane lage toh wazan apne aap chalega.
5. **Topic ab bhi teen pakke hain** (`nightly_pack.TOPICS`) — hook,
   mood, camera rotate hote hain, topic trend se nahi chuna jata.
   Trend topic bina jaanch ke lene se brand se bahar ki baat aa
   sakti hai; ye alag faisla hai.
6. **App manual import (pack file) purana raasta hai** — app.js
   pack ki `promptHistory` nahi padhta aur IDEA title
   `topic | channel` se dedupe karta hai, isliye haath se import
   par history/title backend se alag chal sakta hai. Supabase wala
   raasta hi pakka hai; app.js is kaam ke scope mein nahi tha.
7. **YouTube par thumbnail lagana (`thumbnails.set`) posting mein
   abhi nahi hai** — thumbnail banta hai, state/artifact mein hai,
   par upload ke saath YT par chipkana baaki hai (posting taale
   16 Dec tak band hain, asal test uske baad hi hoga).
8. Ek hi din nightly dobara chalao toh history aage badh chuki
   hogi — repeat nahi hoga, par doosra pack/IDEA post bhi jud
   jayega. Same-day idempotency abhi nahi hai.
