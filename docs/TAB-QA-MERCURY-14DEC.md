# Asal Tab QA 6 bug — Mercury review + grep verify (14 Dec 2026, dusra round)

> **Scope:** Sirf ye report update hui hai, code nahi badla (dusre agent fix kar rahe hain).
> **Snapshot samay:** 14 Dec 2026 **05:03:47 IST** — `app.js` 2738 line, md5
> `d549b4d0e0c99f97998b32698a005f82`; `sw.js` 26 line, md5 `8d24604833d2977b6cce7528c68081c0`;
> `.github/workflows/nightly.yml` md5 `2caeca66a79069d5ed5b60645333ac5c`.
> Snapshot `/tmp` mein copy karke jaanch usi par hui, taaki live badlaav beech mein na aaye.
> **Pehle / ab ka haal:** Pehle wali report (neeche) ke samay `app.js` 2573 line tha aur
> asal Tab QA text repo mein nahi mila tha, isliye woh jaanch B1–B6 par hui thi.
> Ab asal 6 bug ki list mil gayi hai aur snapshot mein dusre agent ke fix pehle se lage
> hue mile (file 05:02 IST ke aas-paas badli thi). Review khatm hone tak (05:04 IST)
> live `app.js`/`sw.js`/`nightly.yml` ke md5 snapshot wale hi rahe — beech mein aur
> badlaav nahi aaya. Saare `app.js:line` neeche **snapshot** ke hain.
> **Tareeka:** Mercury (mercury-3, Inception connector helper) ko 6 bug + chhote point
> aur sambandhit code hisse line-number ke saath ek prompt mein bheje. Phir Mercury ka
> **har daava khud grep + snapshot par `node tests/tab-qa-frontend.test.js` (15/15 pass)**
> se verify kiya. Jo galat/adhura nikla, woh alag se kaata hai (section ke aakhir mein).

## Ek nazar mein faisla (asal 6 bug)

- **4 fix pakke:** Bug 1 (toast/SEO sach), Bug 3 (sw.js cache), Bug 5 (CSV), Bug 6
  (media player + approve sach) — ek-ek chhota kinara neeche likha hai.
- **2 adhure, aur dono ka jad ek hi jagah hai — backend/pipeline taraf:**
  Bug 2 mein Actions→Supabase code ban gaya hai par **row-id takraav** hai
  (app user-id row, nightly `rishabh` row), isliye pack app ko dikhega hi nahi;
  Bug 4 mein JS ke teeno raaste band hain par **Python merge mein format guard nahi hai**.
- Chhote point: logout cache saaf ✅, typos/spacing ✅ (test pass), `id=eq.rishabh`
  app taraf gaya ✅ par pipeline taraf wahi purana naam ab bhi hai ⚠️ (Bug 2 wala hi takraav).

---

## 1) Asal 6 bug — ek-ek faisla, saboot ke saath

### Bug 1. Misleading "generation shuru" toast + SEO hardcoded — ✅ FIX
- Toast ab sach bolta hai: `app.js:868` "Queue mein gaya (generation_status: queued) —
  generation abhi shuru nahi hua, nightly/backend job uthayega tab banega".
  Queue asal mein banti hai: post par `generation_status:"queued"` + `requested_at`
  (`app.js:861`), aur `db.generation_jobs` mein alag entry (`app.js:864-866`),
  jo migrate mein bhi bachi rehti hai (`app.js:187`).
- SEO hardcoded template ab chhupa nahi hai: heading mein "(template draft)"
  (`app.js:841`), neeche saaf line "Ye hardcoded template draft hai, AI nahi"
  (`app.js:842`), toast bhi wahi (`app.js:852`). Nightly pack mein asal dynamic
  title/description/caption ho toh wahi use hota hai (`app.js:837-840`) aur label
  "(nightly dynamic data)" ho jata hai.
- Chhota kinara: nightly dynamic data use hone par bhi pipeline item ka `source`
  "Generation + SEO (template draft)" hi likha jata hai (`app.js:860`) — label
  purana reh jata hai, kaam par asar nahi.

### Bug 2. nightly-pack.json manual upload → Actions seedha Supabase — ⚠️ ADHURA (sabse bada bacha hua)
Jo ban gaya:
- `pipeline/nightly_run.py` pack bana kar `supabase_sync.SupabaseState` se
  `app_state` padhta, merge karta aur upsert karta hai; `nightly.yml` mein
  `SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY` secrets env mein diye gaye hain.
  Artifact `nightly-pack.json` fallback ke roop mein ab bhi upload hota hai.
- Secret na ho toh run fail nahi hota — summary mein saaf wajah likh kar skip,
  tab manual import hi raasta hai.

Jo abhi bhi toota hai — **row-id takraav**:
- App ab user-id wali row par padhta/likhta hai: `cloudRowId()` (`app.js:613-614`)
  login ke `user_id`/JWT `sub` se banta hai, `id=eq.<rowId>` (`app.js:761`),
  push bhi usi row par. Purani `rishabh` row sirf tab padhi jati hai jab
  user-id row **khaali** ho (`app.js:772-776` legacy migration).
- Pipeline ab bhi purani row par hai: `pipeline/supabase_sync.py` mein
  `STATE_ID = "rishabh"`, env `SUPABASE_STATE_ID` se badal sakta hai par
  **`nightly.yml` mein woh env diya hi nahi gaya** (grep se pakka).
- Nateeja: pehli baar user row khaali ho toh legacy data dikh sakta hai, par
  ek baar app ne user-id row par sync kar diya toh uske baad nightly jo
  `rishabh` row mein likhega woh **app ko dikhega hi nahi**, aur app ke
  `generation_status:"queued"` job (user-id row mein) **nightly ko milenge hi nahi**.
  Matlab automation ka code hai, par dono taraf alag-alag almari mein likh rahe hain.
- Ek aur seema: GitHub par `SUPABASE_URL`/`SUPABASE_SERVICE_ROLE_KEY` secret asal
  mein bane hain ya nahi, ye is jaanch se sabit nahi hota (repo/code se pata nahi
  chalta). Secret na hon toh haal purana wala hi hai — manual upload.
- Chhota farq: Python merge (`merge_pack_into_state`) prompt se post banate samay
  `description`/`caption`/media field khaali chhod deta hai, jabki app ka manual
  import woh bhi lata hai (`app.js:690-695`) — seedha-Supabase raaste se SEO
  description/caption pipeline post mein nahi aayega.

### Bug 3. sw.js cross-origin/error cache, origin + r.ok missing — ✅ FIX
`sw.js` ab 26 line ka hai: `cacheable = r => !!r && r.ok && r.type==="basic"`
(`sw.js:10`), same-origin ke bahar ka GET handler chhoota hi nahi (`sw.js:14` —
Supabase/auth/API seedha net se), navigate aur normal GET dono mein cache se
pehle `cacheable(r)` jaanch (`sw.js:17,23`), cache version `mgmt-v14` badha hua.
Bacha kinara: install mein `c.addAll(FILES).catch(()=>{})` ab bhi hai (`sw.js:8`) —
ek file missing ho toh SW bina cache install ho jayega aur offline chup-chaap
tootega. Ye asal bug se alag chhota risk hai.

### Bug 4. Format guard bypass (SEO/Trend/nightly import) — ⚠️ ADHURA (JS band, Python khula)
- JS taraf ek hi darwaza hai: `addPipelineItem` (`app.js:162-169`) pehle
  `formatViolation` jaanchta hai, banned format ho toh null + wajah wala toast.
  Teeno purane bypass ab isi se jaate hain — Trend `app.js:548`, SEO `app.js:858`,
  nightly manual import `app.js:696` (blocked ginati + wajah toast mein bhi aati
  hai, `app.js:697-700`). Snapshot test mein painting trend, cartoon SEO aur
  anime nightly — teeno roke gaye, pass.
- **Python taraf guard nahi hai:** `pipeline/supabase_sync.py` ka
  `merge_pack_into_state` prompt ko seedha `posts.append(...)` kar deta hai —
  channel ki jaanch hai, par banned shabd (painting/anime/cartoon) ki koi
  jaanch nahi (poori file mein format/banned grep khaali). Matlab Bug 2 wala
  seedha-Supabase raasta chalu hote hi banned format wala nightly idea bina
  roke pipeline mein aa sakega — JS guard ka bypass backend se khula hai.
- Dusra kinara: backup import / cloud sync se aaya data `migrate()` se seedha
  `db.posts` banta hai, wahan bhi `formatViolation` nahi chalta (grep: guard sirf
  `addPipelineItem` aur nightly toast mein hai). Ye apna hi data hai, isliye
  risk kam hai, par "har push guard se" wala daava is raaste par sach nahi.

### Bug 5. CSV split(",") + YouTube Studio headers — ✅ FIX
- Asal parser hai: `parseCSV` (`app.js:416-434`) quoted comma, `""` escaped
  quote, CRLF, BOM, quoted newline sab sambhalta hai; `split(",")` sirf
  delimiter pehchanne ke liye bacha hai (`app.js:419-420`, tab/semicolon bhi
  pehchanta hai).
- `CSV_HEADER_MAP` (`app.js:436-448`) mein YouTube Studio ke asal header hain:
  "Video title", "Watch time (hours)", "Average percentage viewed (%)",
  "Impressions click-through rate (%)", "Subscribers gained/lost",
  "Estimated revenue (USD)" aadi; purane chhote header bhi chalte hain.
  Number saaf karne mein comma/%/₹/$ hat-ta hai (`app.js:455-456`), "Total"
  wali row chhod di jati hai, aur "Title | Channel" SEO suffix wala match bhi
  hai (`app.js:463-466`). Snapshot test: quoted comma + Studio headers pass,
  purane headers bhi pass.

### Bug 6. Approval media player nahi, approve sirf local POSTED — ✅ FIX (kinara bacha)
- Player hai: `mediaPlayerHTML` (`app.js:140-145`) video par `<video controls>`
  (poster ke saath), audio par `<audio controls>`, thumbnail par image, generic
  media par link, aur media na ho toh saaf khaali-haal wala sandesh. Approval
  card mein ye render hota hai (`app.js:339`). Media URL `safeMediaUrl`
  (`app.js:131-132`) se jaati hai — `javascript:` jaisi URL player mein nahi
  jayegi (test pass). Backend se aaye media/generation/posted field migrate
  mein bache rehte hain (`app.js:121-125`).
- Approve sach hai: `markApproved` (`app.js:352-353`) sirf `APPROVED` +
  `approved_at` + `posting_status:"pending_backend"` lagata hai; toast saaf
  bolta hai "post abhi nahi hua, posting backend karega" (`app.js:357`).
  Haath se POSTED band hai — `stepPost` (`app.js:315`) aur `movePost`
  (`app.js:360`) dono `posted_url`/`posted_at` bina POSTED rok dete hain.
  Bina media approve par warning-confirm hai (`app.js:314,355`).
- Bache kinare: `movePost(id,'APPROVED')` (`app.js:358-362`) aur Chotu ki
  approval walk (`app.js:2516` ke aas-paas `markApproved`) mein bina-media
  warning-confirm **nahi** hai — wahan bina dekhe approve ho sakta hai.
  POSTED phir bhi nahi hoga, isliye ye chhota kinara hai, asal bug fix hai.

### Chhote point — typos / logout cache / id=eq.rishabh
- **Typos/spacing:** snapshot test "#7 spacing typos gayab" pass hai; grep mein
  purani spacing galti nahi mili. ✅
- **Logout cache:** logout par confirm ke baad local data ki saari key
  (`mgmtAuth`, `mgmtAppV1`, sync baseline/backup, queue aadi, `app.js:728-731`)
  aur SW cache (`caches.keys()` se sab delete, `app.js:732-733`) saaf hota hai,
  screen par seed data aa jata hai, cloud setting (URL/anon) bachi rehti hai.
  Server logout `scope=local` hai (`app.js:724`) — dusre device band nahi hote. ✅
  Kinara: jo kaam cloud sync nahi hua woh logout par ud sakta hai — confirm
  sandesh mein ye saaf likha hai (`app.js:722`), isliye chhupa risk nahi.
- **id=eq.rishabh:** app taraf hardcoded gaya — row id user-id se banta hai
  (`app.js:610-614`), `rishabh` sirf legacy migration ke liye bacha hai.
  Par pipeline taraf `STATE_ID="rishabh"` ab bhi waisa hi hai aur
  `nightly.yml` mein `SUPABASE_STATE_ID` nahi hai — yahi Bug 2 ka takraav hai. ⚠️

## 2) Bache hue risk, kram se (meri raay, grep saboot ke saath)

1. **Row-id takraav (Bug 2)** — `SUPABASE_STATE_ID` ko app ke user-id ke barabar
   karke `nightly.yml` mein dena, ya pipeline ko user-id row dhoondhna sikhana.
   Iske bina seedha-Supabase wala poora kaam app ko dikhega hi nahi.
2. **Python format guard (Bug 4)** — `merge_pack_into_state` mein wahi banned
   jaanch jo JS `formatViolation` karta hai, warna backend raasta guard bypass hai.
3. **GitHub secrets ki pushti (Bug 2)** — `SUPABASE_URL` +
   `SUPABASE_SERVICE_ROLE_KEY` secret bane hain ya nahi; na hon toh manual
   upload hi chalega, summary mein wajah dikhegi.
4. **Python merge mein description/caption/media** — app import ke barabar laana.
5. Chhote kinare: `movePost`/approval-walk mein bina-media confirm, sw.js
   install `addAll` ka chup catch, SEO source label.

## 3) Mercury ke galat/adhure daave — saaf kaate gaye

Mercury ke 6 mein se 4 faisle (Bug 1, 3, 5, 6 fix; Bug 2, 4 adhure) grep se sahi
nikle, par ye baatein galat ya adhuri thi — report mein inpar bharosa nahi kiya:

1. **"Manual upload ka raasta removed ho gaya" — galat.** Manual import UI ab bhi
   hai (`app.js:683` nightlyPackFile, `index.html:227`), artifact fallback bhi
   hai, aur secret na hon toh manual hi ekmatra raasta hai. Raasta hata nahi,
   uske upar automation juda hai.
2. **Bug 6 ko "complete fix" bola, kinara miss kiya.** `movePost('APPROVED')` aur
   approval walk mein bina-media confirm nahi hai — Mercury ne sirf
   `approvePost` dekha.
3. **migrate/import guard bypass par jawab hi nahi diya**, halanki prompt mein
   khaas puchha tha. Grep se pakka: `formatViolation` sirf `addPipelineItem`
   aur nightly toast mein chalta hai.
4. **Typos mein attribute-spacing ko bug bataya** (`class="meta"style=` jaisi
   jagah) — ye valid HTML hai aur asal spacing-typo test pass hai; ye woh
   typo bug nahi tha.
5. **Legacy-read nuance miss kiya:** user row khaali ho toh app `rishabh` row
   ek baar padh leta hai — takraav "kabhi nahi dikhega" nahi, "pehle sync ke
   baad nahi dikhega" hai. Upar waisa hi likha hai.

## 4) Mercury token hisaab is round ka (helper ka diya hua)

| Call | Kaam | Prompt token | Completion token | Kul |
|---|---|---|---|---|
| Ping | `MERCURY OK` jaanch (jawab khaali, reasoning mein token gaye) | 9 | 47 | 56 |
| Review | Asal 6 bug + chhote point, code hisse line-number ke saath | 12,136 | 4,564 | 16,700 |
| **Is round ka kul** | | **12,145** | **4,611** | **16,756** |

Pehle round ka hisaab neeche wali purani report mein hai (kul 1,04,324 token).
Dono round mila kar 1,21,080 token. Mercury free token 28 Dec 2026 ko khatm
hote hain; bacha balance helper nahi batata, Inception dashboard se pata chalega.

---
---

# Tab QA report ki jaanch — Mercury + khud grep verify (14 Dec 2026)

> **Scope:** Sirf ye report likhi gayi hai, code nahi badla (dusre agent fix kar rahe hain).
> **Snapshot:** `app.js` 2573 line, md5 `955684f56b63d1a6bc50eb3e26ddcb7a`;
> `sw.js` 15 line; `.github/workflows/nightly.yml` waisa hi jaisa review ke samay tha.
> Report likhte-likhte live `app.js` badal gaya tha (dusre agent ka kaam, naya md5
> `d549b4d0e0c99f97998b32698a005f82`) — isliye neeche ke saare `app.js:line` **snapshot**
> ke hain. Live code mein line aage-peeche ho sakti hai, function ka naam pakad kar dhoondhna.
> **Tareeka:** Mercury (mercury-3) ko 4 bade prompt bheje — app.js 3 hisso mein
> (1–900, 901–1750, 1751–2573, line-number ke saath), chautha pipeline modules ki
> list + `nightly.yml` + `sw.js`. Phir Mercury ka **har daava khud grep/node test se
> verify** kiya. Jo galat nikla, neeche alag section mein saaf kaata hai.

## Ek zaroori baat pehle — Tab QA ka asal text repo mein nahi hai

Tab ki QA report ka poora text is workspace mein kahin save nahi mila (docs, tests,
pipeline, memory — sab dhoondha). "6 bug" ki jo ekmatra list repo mein hai woh
`docs/MERCURY-BUGHUNT-13DEC.md` ke 6 P1 bug (B1–B6) hain. Is jaanch mein wahi 6 bug
liye gaye hain. Agar Tab ke 6 bug in se alag the, toh unka text milte hi ye jaanch
unpar dobara chalani hogi — tab tak is report ko B1–B6 + 0% wale daave ki jaanch samjho.

## Ek nazar mein faisla

- **6 bug mein se 4 poori tarah fix, 1 fix (chhota kinara bacha), 1 adhura (B2 sync).**
  Koi bug aisa nahi jo bilkul jaisa-ka-taisa khada ho.
- **0% wala daava app.js ke liye SAHI hai, pipeline ke liye GALAT hai.** app.js mein
  video/song/image generation, auto-posting, analytics API ka asal code nahi hai —
  sirf routing table, metadata, manual entry aur status-jawab hain. Pipeline mein
  paanchon ka asal code hai, par har ek key/token/taale ke peeche hai (neeche hisaab).
- **QA ne chhoda hua sabse bada risk `sw.js` hai** — woh har GET jawab bina `r.ok`
  jaanche cache karta hai, galti wala jawab aur cross-origin (Supabase) jawab bhi.

---

## 1) 6 bug — ek-ek faisla, saboot ke saath

### B1. Har action ke baad dashboard number 0 — ✅ FIX HO GAYA
Number ab HTML mein asal value ke saath banta hai: `app.js:169`
`data-count="${n}">${n}</span>`, channel card par `app.js:191-193` bhi waisa hi.
`countUp()` ab bhi sirf pehli baar chalta hai (`app.js:797` `_enhancedOnce` guard,
`app.js:800` call), par `renderAll()` ke baad value pehle se sahi dikhti hai —
"0 par atka" wala asal bug nahi bacha. Sirf dobara animation nahi chalta, woh bug nahi.

### B2. Cloud sync schema takraav + last-write-wins — ⚠️ ADHURA FIX (sabse bada bacha hua)
Jo theek ho gaya:
- Login ab hai: `app.js:576` cloudLoginForm, `refreshAuth`/`ensureToken` — purana
  "login hai hi nahi, sync chalega hi nahi" wala daava ab galat hai.
- Takraav par haari copy backup mein jaati hai: `app.js:634` `mgmtSyncBackup`,
  baseline `mgmtSyncBaseline` se dono-taraf-badlaav pakda jata hai.

Jo abhi bhi khatra hai:
- **Asal merge nahi hai** — ab bhi poori row ek POST mein overwrite hoti hai
  (`data:db` payload, syncOnce ke andar). Latest-wins hai, conflict UI nahi.
- **Queue/AI-queue/flags sync mein jaate hi nahi** — payload sirf `db` hai,
  `_queue/_aiQueue/_flags` sirf export/import mein hain (`app.js:662,670`).
  Matlab phone-laptop par Chotu ki queue alag-alag rahegi, jabki toast kehta hai
  "phone-laptop ek hi data hai" — ye daava queue ke liye jhootha hai.
- `mgmtSyncBackup` ka **restore raasta kahin nahi** — backup localStorage mein
  pada rahega, Rishabh use wapas la hi nahi sakta. Data "surakshit" par unreachable.

### B3. Import/sync id se XSS — ✅ FIX HO GAYA
`app.js:85` `cleanId()` regex `^[A-Za-z0-9_-]{1,64}$`; reply `app.js:127`,
trend `app.js:130`, shayari `app.js:132`, post `app.js:113` — sab id isse saaf
hoti hai. Queue `app.js:829` aur AI-queue `app.js:1400` bhi `cleanId` se jaati hai,
import `saveQueue`/`saveAIQueue` se save hota hai (`app.js:670`), aur
`data-done-queue="${esc(item.id)}"` escaped hai. Purana
`x');alert(1);//` wala raasta band hai.

### B4. "Madhav band karo" queue mein + chhota password AI queue mein — ✅ FIX (kinara bacha)
`madhavGuard` (`app.js:1345` ke aas-paas) ka regex `(band|rok|hatao|khatm)\s+(karo|…)`
"madhav band karo" pakadta hai — node test se pakka. `secretGuard` ab
"mera password hai abc123" bhi pakadta hai (node test: true), aur
"password bhool gaya" / "password kaise badlun" nahi rokta (node test: false) —
matlab baat-cheet band nahi hoti, asal value rukti hai.
**Bacha kinara:** typo wale roop "band karko" / "bandkaro" regex se nahi pakde
jaate (node test: false) — woh queue mein ja sakte hain. Ye naya chhota risk hai,
asal B4 fix hai.

### B5. Sawal par queue "ho gaya" mark — ✅ FIX HO GAYA
`queueDoneCommand` (`app.js:2012-2024`) pehle sawal jaanchta hai: `?` ho ya
`kya|kitne|kaun|baaki hai` jaisi boli ho toh `return null`; bina
"ho gaya/done kar/complete kar" ke bhi null. `markQueueDone` (`app.js:2025`)
cmd null ho toh saaf bolta hai "Mark nahi kiya — sawal par main kaam done nahi
karta". "aaj sab ho gaya" mein queue/kaam shabd nahi, isliye `{all:true}` nahi banta.

### B6. Approval walk beech mein status badli reel approve — ✅ FIX HO GAYA
`approvalWalkReply` (`app.js:2339`) mein `p.status!=="READY"` ki jaanch hai —
status badla ho toh "RUKO — ab Ready nahi hai, tumhari haan/na uspar nahi lagayi"
bolkar kuch approve nahi karta. Rights-red bhi walk mein roka gaya hai.

### B7 (list ke just baad wala, jaanch mein aa gaya) — ⚠️ aadha fix
Do rollback hain aur dono ka haal alag hai:
- Health wala `doHealthRollback` (`app.js:1751`) fix hai — rollback ke baad
  snapshot key delete ho jaati hai, dusri baar ulta nahi hota.
- **Flags wala `rollbackLast` (`app.js:1541`) abhi bhi waisa hi hai** — woh
  `d.log[0]` uthata hai, aur `setFeature` (`app.js:1527`) rollback ko bhi log
  mein unshift karta hai. Matlab dusri baar rollback dabane par woh rollback-entry
  ko hi ulta kar dega — itihaas mein peeche nahi jayega. Ye abhi bhi bug hai.

---

## 2) 0% wala daava — app.js ke liye sahi, pipeline ke liye galat

### app.js (2573 line) — daava SAHI
Poori file mein `fetch(` sirf 5 jagah hai: Supabase auth (`app.js:511,589`),
sync REST (`app.js:609,612`), aur backend AI router (`app.js:1434`, sirf sawal
bhejta hai, key backend ke paas). Video/song/image generation, auto-posting ya
analytics API ka koi call kahin nahi:
- Video/image: sirf `AI_ROUTING` table ki entry (`app.js:74-76`) — naam hai, code nahi.
- Song: sirf `musicSource` metadata aur Chotu ka status-jawab; woh khud bolta hai
  "asal gaya gaana abhi ek bhi nahi bana".
- Auto-posting: schedule field + stage badlaav hai; `postGuard` ulta rokta hai —
  "Main khud post/upload nahi karta".
- Analytics: manual/CSV entry + local hisaab (`importMetrics`, `verdict`) — bahar
  ki API hit nahi hoti. Nakli quota bar bhi hata hua hai, app saaf bolti hai
  provider ki asal limit uske paas nahi.

Matlab Tab ka "app.js mein ye sab 0%" kehna is file ke liye sach hai. Galti sirf
itni hogi agar isse poore system par laga diya jaye.

### pipeline/ (51 Python module) — daava GALAT, par har cheez taale/key ke peeche
| Cheez | Asal code? | Saboot | Chalne ke liye kya chahiye / taala |
|---|---|---|---|
| Video | Haan | `reel_factory.py` render/ffmpeg (1408, 1434), `clip_engine.py` ken_burns_clip | Local ffmpeg + background photo; reel queue `QUEUE` se |
| Song | Haan, par gaana abhi bana nahi | `reel_factory.ace_submit` (`reel_factory.py:312`) ACE-Step HF Space route; `make_voice_song_v9–v12.py` local voice-song scripts | ACE ko `HF_TOKEN` chahiye, sirf `workflow_dispatch` par chalta hai (`nightly.yml`), `continue-on-error` — abhi tak ek bhi asal gaya gaana ready nahi |
| Image | Haan | `gen_images.py` ROUTES (`gen_images.py:112-113`): cloudflare → zhipu → pollinations → ovh, `generate()` (`gen_images.py:128`) | Cloudflare ko account id + token, Zhipu ko `ZHIPU_API_KEY` (secret abhi banana baaki, nightly comment mein saaf likha hai); key na ho toh agla route/fallback |
| Auto-post | Haan, do taale lage | `posting.py` `posting_gate` (`posting.py:29`), `yt_upload` resumable + `_yt_send_bytes` (`posting.py:128,185`), `ig_post_reel` (`posting.py:266`) | `POSTING_ENABLED=false` + `POSTING_NOT_BEFORE=2026-12-16` dono taale (`nightly.yml` env); YT refresh token + IG token secrets chahiye; 16 Dec ke baad bhi Rishabh ke final OK bina chalu nahi |
| Analytics | Haan, asal API code hai | `analytics_api.pull_all` (`analytics_api.py:137`) → YT Analytics v2 (`analytics_api.py:48,82`), IG insights/limit/media (`analytics_api.py:61,68,98`); `nightly_pack.py:37` ise chalata hai | YT OAuth owner token + IG token/uid secret live data ke liye baaki; token na ho toh har hissa saaf skip, nakli number nahi. CSV import app mein backup raasta hai |

Sach ek line mein: **app tracker hai, pipeline engine hai — dono jude hain nightly
pack ke raaste, par engine ki chaabiyan (token/secret) aur posting ke taale abhi
Rishabh ke haath mein hain.** "0%" sirf app.js par sach hai, system par nahi;
aur "sab chalu hai" bhi sach nahi — gaana ek bhi nahi bana, posting band hai,
live analytics token ke bina skip hota hai.

---

## 3) QA ne chhoda hua bug/risk (Mercury ne pakda, grep se pakka)

1. **`sw.js` har GET cache karta hai, galti wala jawab bhi (sabse bada).**
   Fetch handler bina `r.ok` jaanche `caches.put` karta hai — 404/500 bhi cache
   hoga aur offline mein wahi milega. Origin ki jaanch bhi nahi, toh Supabase
   jaise cross-origin GET jawab bhi cache ho sakte hain (purana sync data
   offline mein sach lag sakta hai). Install mein `c.addAll(FILES).catch(()=>{})`
   hai — ek file missing ho toh SW bina cache ke install ho jayega, offline tootega.
2. **`movePost` mein rights-red guard nahi** (`app.js:298`). `approvePost` aur
   `stepPost` (`app.js:261`) red-rights rokta hai, par `movePost(id,'APPROVED')`
   seedha status badal deta hai. UI button sirf SCRIPT/IDEA bhejta hai, isliye
   aaj ke UI se raasta band hai — par function khula hai, kal koi naya button
   ya Chotu command ise bulaye toh red-rights reel approve ho sakti hai.
3. **Flags rollback dusri baar ulta** — upar B7 mein, `app.js:1541`.
4. **`mgmtSyncBackup` ka restore nahi** — upar B2 mein.
5. **nightly mein `TELEGRAM_ALERTS_ENABLED=false`** — raat ka kaam fail ho toh
   Rishabh ko khabar nahi jayegi, sab chup-chaap chalega/fail hoga. Ye jaan-bujh
   kar band hai (chat-id secret baaki), par risk ke roop mein likha rahe.
6. **madhavGuard typo kinara** — "band karko/bandkaro" nahi pakda jata (B4).

Fix ka kram (meri raay): pehle `sw.js` `r.ok` + sirf apne origin ki cache,
phir B2 mein queue sync ya toast ka daava sach karna + backup restore,
phir `movePost` guard, phir flags rollback, baaki kinare baad mein.

---

## 4) Mercury ke galat daave — saaf kaate gaye

Mercury ka kaam kaafi sahi tha, par ye daave grep/node test mein galat nikle —
report mein inpar bharosa nahi kiya gaya:

1. **Badge "jhootha fix" wala daava galat.** Mercury ne kaha health-check badge
   ki ginati "sahi ki" bolta hai par badge update nahi karta (`app.js:1920-1925`).
   Sach: wahi code `renderQueue()` bulata hai, aur `renderQueue` badge ka
   `textContent` set karta hai (`app.js:847` ke aas-paas, `badge.textContent = total || ""`).
   Badge asal mein update hota hai.
2. **B7 "fix ho gaya" aadha galat.** Mercury ne `doHealthRollback` dekh kar B7
   fix bol diya, par asal B7 flags wale `rollbackLast` ka tha jo abhi bhi
   `log[0]` uthata hai. Do alag rollback hain — Mercury ne galat wala pakda.
3. **secretGuard "password hai" bina value ke bhi rokega — galat.** Node test:
   `"password hai"` → false, `"password bhool gaya"` → false. Sirf asal value
   ke saath rukta hai.
4. **Analytics "CSV mode mein hai, asal API band hai" — adhura/galat.**
   `pull_all` asal YT/IG API call karta hai aur nightly use chalata hai; band
   sirf token ki kami se hai, code CSV-only nahi hai.
5. **Pehle hisse ke jawab mein aage ke line number andaze se diye** —
   `madhavGuard` ko 1164, `markQueueDone` ko 1807, `approvalWalkReply` ko 2119
   bataya; asal line 1345, 2025, 2339 hain. Chunk ke bahar ka daava Mercury
   andaze se bhar deta hai — isliye har line khud jaanchi gayi.
6. **Aakhri priority wala prompt Mercury ne mana kar diya** ("code nahi diya,
   saboot nahi") halanki nateeje prompt mein hi diye the — woh call bekaar gaya,
   fix ka kram upar meri apni raay hai, Mercury ki nahi.

## 5) Mercury token hisaab (helper ka diya hua)

| Call | Kaam | Prompt token | Completion token | Kul |
|---|---|---|---|---|
| Ping | `MERCURY OK` jaanch | 11 | 51 | 62 |
| Review 1 | app.js 1–900 + 6 bug | 24,084 | 7,519 | 31,603 |
| Review 2 | app.js 901–1750 + 6 bug | 25,430 | 1,802 | 27,232 |
| Review 3 | app.js 1751–2573 + 6 bug | 23,118 | 7,865 | 30,983 |
| Review 4 | pipeline list + nightly.yml + sw.js | 7,359 | 5,229 | 12,588 |
| Review 5 | priority kram (mana kar diya) | 401 | 1,455 | 1,856 |
| **Kul** | | **80,403** | **23,921** | **1,04,324** |

Mercury ke free token 28 Dec 2026 ko khatm hote hain (connector doc ke hisaab se);
bacha balance API helper nahi batata, woh Inception dashboard se hi pata chalega.
