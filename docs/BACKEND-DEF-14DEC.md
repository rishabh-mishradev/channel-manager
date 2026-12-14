# Backend d–f jaanch + fix (14 Dec 2026)

Scope: (d) Remotion/FFmpeg/Whisper template asal wiring,
(e) Telegram archive/alert, (f) YT/IG official API + temp host posting.
**16 Dec posting taala pakka raha** — har jagah
`POSTING_ENABLED=false` + `POSTING_NOT_BEFORE=2026-12-16`, dry-run mein
network bilkul nahi (test se pakka). Kuch post nahi hua.

## Jaanch mein kya mila (pehle ki asal haalat)

- **Whisper tha hi nahi**: sirf `word_captions_ass` taiyaar timing
  maangta tha; awaaz se shabd nikalne wala code kahin nahi tha.
- **Remotion tha hi nahi**: sirf note tha, project/package kuch nahi.
- **FFmpeg template jude nahi the**: `clip_engine` (ken_burns/ASS/
  loudnorm-string) ko koi bulata nahi tha; loudnorm sirf string thi;
  before/after render clip_engine mein tha hi nahi.
- **Telegram archive chal hi nahi sakta tha**: `storage_archive`
  `TG_BOT_TOKEN/TG_ARCHIVE_CHAT_ID` maangta tha, workflow
  `TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID` deta tha, `ARCHIVE_ENABLED`
  workflow mein tha hi nahi, aur generation done par archive bulta
  nahi tha. Alert fail par exception phat-ta tha (nightly ruk sakta
  tha), error mein token wala URL aa sakta tha.
- **IG publish toot-ta**: container banate hi `media_publish` —
  Meta ke FINISHED hone ka intezaar hi nahi tha. Temp host
  (Litterbox/Supabase signed) `media_host.py` mein tha par posting
  se juda nahi tha: local file ho aur public URL na ho toh IG
  hamesha blocked. Resumable route sirf payload-plan tha.

## (d) Kya juda

- `pipeline/whisper_captions.py` (naya): Groq Whisper
  (`whisper-large-v3-turbo`, verbose_json + word timestamp,
  `GROQ_API_KEY` wahi nightly secret) pehla raasta; 25MB+ par ffmpeg
  halki copy khud; local `faster-whisper` installed ho toh dusra
  raasta; dono na hon toh saaf `{error}` — nakli timing kabhi nahi.
  `caption_video()`: shabd → ek-line ASS (overlap kata, Devanagari
  font) → burn + loudnorm -14 LUFS.
- `pipeline/clip_engine.py`: `probe`, `before_after_reel` (photo/video
  dono, BEFORE/AFTER label), `concat_clips`, `apply_loudnorm` (asal),
  `hook_card` (Hindi textfile se), `TEMPLATES` registry +
  `render_template()` + `template_status()`. Registry mein purane
  `ken_burns`, `ramtech_demo` (channel_formats) bhi.
- `remotion/` project (naya): HookCard / WordCaption / BeforeAfter,
  1080×1920, props-driven. `pipeline/remotion_render.py`: taala
  `REMOTION_ENABLED=true` + installed hona; warna dry-run plan,
  khud `npm install` kabhi nahi. Yahan `npm install` asal chala
  (45s, 178 package), par **render proof nahi mila**: pehle render
  par Chromium download is VM ke network par timeout ho gaya
  (server ne 20s data nahi diya) aur dobara koshish ki approval
  nahi mili — isliye render "ho gaya" nahi kaha jayega.
  `node_modules` saaf kar diya (123MB), `package-lock.json` hai.
- Queue wiring: `generation_jobs` kind `template`/`before_after`/
  `caption`/`hook_card`/`ken_burns`/`remotion` → registry.
  File runner par na ho toh blocked + wajah.
- `checklist_ops` report mein `templates` asal haalat.

## (e) Kya juda

- `telegram_alert.py`: fail = `{error}` token-redact ke saath,
  exception kabhi nahi; 429 par ek baar ruk kar dobara; text 4096
  seema. `nightly_run` ab summary mein `telegram_alert` hisaab deta
  hai (sync-skip par bhi) — taala band toh dry-run, network nahi.
- `storage_archive.py`: env-naam milan (`TG_*` aur `TELEGRAM_*` dono,
  archive channel alag ho toh `TG_ARCHIVE_CHAT_ID` pehle);
  `archive_status()`; 50MB+ video ki halki send-copy khud banti hai
  (caption mein saaf, master Drive/MEGA par); error token-redact.
- `generation_jobs` done file par `archive_file` (manifest hisaab
  hamesha, bhejta sirf `ARCHIVE_ENABLED=true` par).
- Workflow (nightly + checklist-ops): `TG_ARCHIVE_CHAT_ID` secret
  passthrough, `ARCHIVE_ENABLED=false`, `TELEGRAM_ALERTS_ENABLED=false`
  waise hi.

## (f) Kya juda

- `posting.ig_post_reel`: URL jaanch (https/direct .mp4/Drive-fbcdn
  ban) → container → **status_code FINISHED intezaar** (ERROR/
  EXPIRED/timeout par publish bilkul nahi) → publish. `today` param
  (16 Dec taala testable).
- `posting.ig_post_reel_resumable` (naya): container
  `upload_type=resumable` → rupload uri par bytes (offset/file_size)
  → FINISHED → publish. Sirf `IG_UPLOAD_ROUTE=resumable` par.
- `generation_jobs.posting_plans` temp-host wiring: taale khule +
  local file + public URL nahi → Litterbox 72h temp link → IG.
  Host fail toh IG blocked + wajah, YT chalta rehta hai. Dry-run
  mein host upload bilkul nahi.
- YT resumable pehle se asal tha (chunk/308/retry) — waise hi,
  privacy default `private`.
- Workflow: `IG_UPLOAD_ROUTE=video_url`, `REMOTION_ENABLED=false`,
  posting taale waise ke waise.

## Test proof

- `pipeline/tests/test_backend_def.py`: **30 pass** — asal FFmpeg
  render (before/after 1080×1920 ~6s, Hindi hook card, ken-burns,
  concat, loudnorm, caption burn), Whisper Groq stub + bina-key
  blocked, Remotion dry-run/galat composition, Telegram
  redact/429/seema/env-milan/archive stub, IG poll
  finished/error/timeout + resumable stub + 16 Dec se pehle dry,
  temp-host wiring (dry mein upload nahi, gate khula toh host→IG,
  host fail toh IG blocked/YT chalta), template queue job.
- Poori pipeline suite: **13/13 test file pass** (posting 14/14,
  tab-qa-backend 47/47 samet). `test_posting.py` stub mein
  status_code FINISHED joda (naye poll ke hisaab se).

## Seema — jo asal nahi ho sakta / abhi atka hai (sach)

1. **Remotion render proof baaki hai**: Chromium download is VM par
   timeout; laptop/GH par pehla render browser layega (~150MB).
   Ek baar haath se: `cd remotion && npm install` phir
   `REMOTION_ENABLED=true` se render. License seema pakki: free
   sirf ≤3 logo ki team (RamTech 2 bhai theek); nightly mein band
   rakha hai (GH minute + bhaari).
2. **Whisper asal Groq call yahan nahi hua** (key GitHub Secret mein
   hai, yahan nahi) — stub se wiring pakki, pehla asal saboot nightly
   ya key wale run par. Local faster-whisper installed nahi hai
   (model download bhaari, nightly mein Groq hi sahi raasta hai).
   Groq free quota khatm ho toh caption blocked + wajah milegi.
3. **Telegram asal bhej nahi hua**: `TELEGRAM_CHAT_ID` /
   `TG_ARCHIVE_CHAT_ID` secret + `TELEGRAM_ALERTS_ENABLED=true` /
   `ARCHIVE_ENABLED=true` Rishabh ke haath hai. Archive channel
   private rakho; bot ko channel admin banana padega. Bot seema
   50MB pakki — badi file ki sirf send-copy jayegi, master Drive par.
4. **IG asal post nahi hua** (taala + final OK baaki). Resumable
   route sirf Facebook Login wale Meta app mein chalta hai — app
   ka login type pakka nahi, isliye default temp-host video_url
   raasta hai. Litterbox link jiske paas hai woh dekh sakta hai —
   sirf publish hone wali reel, personal video kabhi nahi; link
   72h mein khud ud jata hai. Supabase signed URL (7 din) bhi
   video_url ban sakta hai jab media_url maujood ho.
5. **Template job ki file runner par honi chahiye**: state mein sirf
   path likhne se file nahi aati — raw/edited/video pehle usi run
   mein bane ya artifact se aaye, warna blocked + wajah.
6. GitHub par asal run abhi nahi hua — ye sab local test + stub se
   pakka hai; pehla asal saboot agle nightly run par milega.
