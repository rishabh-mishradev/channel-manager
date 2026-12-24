# Tab QA Fix — 14 Dec 2026 (point-by-point)

1. **Toast sach** — "generation shuru" jhooth gaya. Ab: "Queue mein gaya
   (generation_status: queued) — generation abhi shuru nahi hua,
   nightly/backend job uthayega tab banega". Approve bhi sirf approved_at
   likhta hai; POSTED sirf backend posted_url/posted_at par.
2. **Nightly Supabase direct** — `pipeline/supabase_sync.py` +
   `nightly_run.py`: pack seedha app_state row mein merge, manual
   nightly-pack.json import khatm. Chaabi sirf GitHub Secrets
   (`SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`) — ye do secret dalne
   baaki hain, tab tak artifact fallback + saaf skip wajah.
3. **SW cache** — sirf same-origin GET + `r.ok` + basic type cache;
   Supabase/auth/error kabhi cache nahi. Cache `mgmt-v15`.
4. **FORMAT_RULES har jagah** — central `addPipelineItem/guardedPush`
   darwaza: manual, SEO, Trend, Nightly import sab wahi se.
5. **YT CSV** — asal CSV parser (quoted comma, escaped quote, CRLF,
   tab/semicolon) + YouTube Studio headers (`Video title`,
   `Average percentage viewed (%)` aadi).
6. **Approval media player** — video/audio/thumbnail preview,
   `javascript:` URL rejected, bina media approve par warning-confirm.

## Pipeline trigger/status (app mein)
- Pipeline tab par "Backend pipeline status" card: queued/done/blocked
  ginati, posting taala (16 Dec tak band) saaf dikhta hai.
- "Sync karo" + "GitHub par abhi chalao (Run workflow)" link
  (nightly.yml workflow_dispatch). GitHub token browser mein kabhi
  nahi — isliye trigger ek click GitHub par, baaki khud (roz 02:00 IST).
- Video/song/image/post/analytics pipeline code pehle se hai
  (reel_factory, ACE-Step, gen_images photo-route, posting.py dry-run
  taale ke saath, analytics_api) — app queue/status dikhata hai,
  jhootha "ban gaya/post ho gaya" daava kahin nahi.

## Test proof (14 Dec, asal run)
- JS: auth-refresh 6/6, chotu 24/24, mercury-bughunt 18/18,
  quality 110/110, tab-qa-frontend 15/15.
- Python pipeline: 10/10 file pass (posting 14/14,
  tab-qa-backend 36/36 samet).
- Raste mein mila asal bug bhi fix: queue naam
  (generationQueue/generation_jobs) milan + duplicate job rok.

## Deploy / laptop — sach
- `deploy/` pack refresh ho gaya; push par deploy-pages workflow
  Cloudflare Pages deploy karega.
- Laptop band hai (SSH timeout) — sync/commit laptop khulte hi,
  phir Rishabh `git push`. Isliye live site par naya version abhi
  nahi gaya — daava nahi kar rahe.
- Baaki chaabi-kadam: SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY
  GitHub Secrets, schema.sql ek baar SQL editor mein,
  PIXABAY_API_KEY, TELEGRAM_CHAT_ID.

## Bache gaps band (14 Dec, dusra round)
- UX7: spacing typos (class/shabd jam, attribute spacing), logout race
  guard + cache clear, cloud row user-id + legacy migration kinare fix.
  tab-qa-frontend 28/28, JS poora set pass, SW mgmt-v16.
- RamTech FORMAT_RULES: naye 4 format (motion-graphics explainer,
  real B-roll, live demo, mockup clip) app+pipeline dono mein;
  pipeline check_format ab allowed-list pakki — ajnabee format bhi
  rukega, painting phir bhi BAN.
- Backend a-c: prompt dedupe/hook history asal wiring, ACE worker
  gate/route/audio jaanch, FLUX thumbnail runner. Report
  BACKEND-ABC-14DEC.md, test 17/17.
- Backend d-f: Whisper captions, FFmpeg templates registry,
  Remotion project (render proof baaki — Chromium timeout, dobara
  Rishabh ki haan par), Telegram archive/alert env fix, IG FINISHED
  intezaar + temp-host wiring. Report BACKEND-DEF-14DEC.md, test 30.
- Seema sach: asal FLUX/ACE/Whisper/Telegram live saboot key wale
  GitHub run par hi; Supabase secrets + laptop push Rishabh ke haath;
  posting taala 16 Dec tak band, kuch post nahi hua.
