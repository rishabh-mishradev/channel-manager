# Tab QA Backend — Bug 2 + generation wiring (14 Dec 2026)

Scope pakka: sirf `pipeline/`, `.github/workflows/`, `schema.sql`, ye
report. `app.js`/`index.html`/`sw.js` haath nahi lagaya (dusra agent
wahan hai) — app.js sirf padha structure samajhne ke liye.

## Kya juda (asal code, kagaz nahi)

### 1. Bug 2 khatm — nightly seedha Supabase mein
- `pipeline/supabase_sync.py` (naya): `SUPABASE_URL` +
  `SUPABASE_SERVICE_ROLE_KEY` env se (purana naam
  `SUPABASE_SERVICE_KEY`, jo `media_host.py` mein tha, woh bhi chalta
  hai) `app_state` row `id='rishabh'` padhta/likhta hai — wahi row jo
  app ka `syncOnce()` padhta hai.
- Merge bilkul app ke manual import jaisa: `pack.prompts →
  nightlyPrompts`, `replyDrafts → nightlyReplyDrafts`, `usage` jod
  kar, har prompt ka IDEA post (title pehle se ho toh duplicate nahi),
  trends app-shape mein dedupe karke, `updatedAt` aage — app khulte
  hi sync se naya data, **nightly-pack.json haath se import khatm**.
- Secret na ho toh saaf skip + wajah summary mein, artifact fallback
  bana hai. Anon key se likhne ki koshish nahi (RLS owner-only hai,
  jhootha "sync ho gaya" nahi banega). Service key kabhi print/log
  nahi hoti (`redact()` bhi hai, test se pakka).
- `pipeline/nightly_run.py` (naya): poora chakkar — pack → state
  padho → merge → queued job → posting plan → Supabase upsert →
  `nightly-pack.json` + `nightly-summary.json` artifact.
- `.github/workflows/nightly.yml`: `nightly_run.py` chalata hai,
  Supabase secrets env mein, render deps (`pillow numpy`) install,
  generation media artifact, concurrency taala, timeout 45 min.
  **Dono posting taale waise ke waise**: `POSTING_ENABLED=false` +
  `POSTING_NOT_BEFORE=2026-12-16`.

### 2. Generation jobs
- State ke `posts` / `generationQueue` / `generation_jobs` mein
  `generation_status='queued'` wale item nightly uthata hai
  (`pipeline/generation_jobs.py`, ek raat mein 3 tak,
  `GENERATION_JOBS_LIMIT`).
- Kind ke hisaab se asal pipeline: `song` → ACE-Step
  (`reel_factory.ace_submit`, HF_TOKEN GitHub Secret), `image` →
  `gen_images` **sirf photo-quality route** (Cloudflare/Zhipu —
  painting wale Pollinations/OVH yahan band), `reel` (default) →
  `reel_factory.render_with_meta` (per-line photo + quality gate).
- Nateeja state mein wapas: `generation_status` (`done`/`blocked`),
  `media_url`, `generation_error`, `generated_at` + post ke
  `analysisNote` mein ek saaf line. Done file Supabase Storage
  private bucket `media-temp` mein jaakar 7-din signed URL banti hai;
  upload fail ho toh `media_url` khaali + wajah, file artifact mein.
- Jo na chale woh `blocked` + wajah (key nahi, ACE band, quality
  gate, ajnabee kind) — jhootha done kabhi nahi. Seema se zyada job
  `queued` hi rehte hain wajah ke saath.
- `generation_jobs` ledger table mein bhi har job ka hisaab likhta
  hai (table na bani ho toh wajah summary mein, sync nahi rukta).

### 3. Video/song/image/auto-post/analytics wiring
- Analytics (`analytics_api`) + comment draft (`comment_dm_engine`)
  pehle se nightly pack mein jude the — waise hi hain.
- `posting.py` ab pack mein `wiring_status` deta hai aur nightly
  APPROVED post ke liye auto-post plan chalata hai — taale band hon
  toh dry-run payload, **network bilkul nahi** (test mein boom opener
  se pakka). Taale khule hon tab bhi media bytes/URL na ho toh
  `blocked`, post nahi hota. YouTube privacy default `private`.
- Reel/image/song upar wale generation jobs se jude; ACE ka haath
  wala `ace-song`/dispatch step waise hi hai (note workflow mein:
  queue mein song job ho toh dispatch se quota dugna jalega).

### 4. Schema
- `schema.sql` poora idempotent (dobara chalane par error nahi),
  `generation_jobs` table + index, dono table par RLS owner-only
  (kamzor nahi kiya), private `media-temp` bucket `on conflict do
  nothing`.

## Test proof
- `pipeline/tests/test_tab_qa_backend.py`: **36 pass, 0 fail** —
  merge logic, queued uthana, blocked wajah (song/image/kind/quality),
  done + media_url, upload-fail par jhootha URL nahi, dry-run network
  nahi, secret print nahi, skip raasta, workflow/schema static jaanch.
- Poori pipeline suite: saare 10 test file pass (posting 14/14 samet).
- Bina secret ke asal smoke run: pack bana (3 prompt), sync saaf skip
  wajah ke saath, exit 0, artifact file bani.

## Kya ab bhi atka hai (sach, chhupa nahi)
1. **GitHub Secrets dalne baaki hain**: `SUPABASE_URL` +
   `SUPABASE_SERVICE_ROLE_KEY` (Supabase dashboard → Settings → API →
   service_role). Jab tak nahi, nightly artifact par rahega aur
   manual import chalega — code taiyaar hai, chaabi Rishabh ke haath.
   Service key kabhi app/chat/browser mein mat daalna.
2. **`schema.sql` Supabase SQL editor mein ek baar chalana hai**
   (generation_jobs table + media-temp bucket ke liye). Na chalaya toh
   bhi app_state sync chalega, sirf ledger/media URL atkege — wajah
   summary mein dikhegi.
3. **App-side seema (dusre agent ka kaam)**: app ka `migrate()` /
   `_cleanPost()` abhi `generation_status`/`media_url` aur
   `nightlyAnalytics` jaise naye field nahi rakhta — app sync ke baad
   ye field state se ud sakte hain. Isiliye nateeja `analysisNote`
   line mein bhi likha hai jo aaj pakka dikhega. App mein ye field
   judte hi poora hisaab dikhne lagega. AI queue / kaam queue abhi
   sirf localStorage mein hai, `app_state` mein nahi — backend use
   dekh hi nahi sakta; queued job `posts`/`generationQueue` mein
   rakhna hoga.
4. **Asal GitHub run abhi nahi hua** — ye sab local test + smoke se
   pakka hai. Pehla asal saboot agle nightly run (02:00 IST) ya haath
   se Run workflow par milega, secrets dalne ke baad.
5. Image job ke liye Cloudflare key nightly mein pehle se env mein
   hai; Zhipu secret abhi banana baaki hai (purani jaanch). Song job
   HF quota khata hai (~5 min/roz) — isliye ek raat 3 job ki seema.
6. Reel job ki per-line photo abhi kind ke hisaab se banti hai
   (`reel_factory.line_prompt`), custom script ke hisaab se nahi —
   purani seema, is kaam mein nahi chhedi.
