# Chotu ki asal capability — 15 Dec 2026 jaanch

Code padh kar jaancha gaya: `app.js` (3703 line, `deploy/app.js` bilkul ek jaisa),
`index.html`, `pipeline/dynamic_prompt_engine.py`, `tests/chotu.test.js`.
Har daave ke saath file/function ka saboot hai. Jhootha daava nahi.

## Ek line mein sach

Chotu **asal AI nahi hai** — woh app ke andar ka Hinglish niyam-wala sahayak hai:
app ke asal data (posts/replies/trends/shayari/queue) ko padh kar jawab, salah aur
kuch surakshit kaam khud karta hai. Bada AI (Groq/Gemini) uske paas **abhi juda
nahi hai** — mushkil sawal queue mein jata hai. Pipeline mein alag se "Chotu ka
dimaag" naam ka LLM raasta hai, woh script banane ke kaam aata hai, chat ke nahi.

## Kya asal mein chalta hai (saboot ke saath)

### 1. Chat aur pehchan
- Chat panel + uchhal-kood wala button + badge: `index.html:255-299`, `toggleChat()` app.js:3644.
  Badge = approval + reply + queue pending ginati (`renderQueue()` app.js:1946).
- Hinglish sawal pehchanna: `botAnswer()` app.js:3494 — keyword/intent match, koi LLM nahi.
  Pichhla channel/sawal session mein yaad (`chatCtx` app.js:1943), follow-up "uska agla"
  jaisi baat samajhta hai.
- 11 tayyar chip button (Briefing, Sabse zaroori, Aaj ka post, Approval, Channel haal,
  Agla post, Queue, Health check, AI router, Features, Salah) — `index.html:289-299`.
- **Awaaz nahi hai** — na bolna, na sunna. Sirf type karna hai. (Code mein speech/mic kuch nahi.)

### 2. Asal data se jawab (number hawa se nahi)
- `stats()` app.js:2018 — ready, reply pending, aaj/kal ke post, analysis baaki,
  winner (views>=1000), flop (flops>=3), bina tareekh, rights red/yellow, ruke channel,
  shayari bank, trend score, queue, kul views — sab `db` se.
- Jawab wale function: briefing `ansBriefing` (2142), sabse zaroori `ansPriority` (2156),
  aaj ka plan `ansDayPlan` (2166), kyun pehle `ansWhyFirst` (2186), aaj/kal/agla post
  (2193/2202/2211), approval (2220), stage list (2226), 7 din schedule (2231),
  channel ka poora haal (2241), teenon ki tulna (2266), pipeline (2275), analysis (2281),
  shayari (2294), gaana (2306), reply (2313), trend (2319), long video (2325),
  rights (2332), adhura kaam (2339), generation (2348), AI haal (2354), sync (2361),
  checklist (2368), queue (2382), post khojna `ansSearchPost` (2414).
- **Seema:** jawab utna hi sach hai jitna data app mein bhara hai. Views/retention
  khaali ho toh analysis salah kamzor hogi — Chotu number invent nahi karta.

### 3. Khud salah (score ke saath)
- `adviceScored()` app.js:2041 — har dikkat ko 0-100 score, wajah ke saath.
  Udaaharan: tareekh nikli approval 100, aaj ka approval atka 100, ready reel 90,
  rights atke 92, aaj schedule khaali 85, channel pipeline khaali 84, atka kaam 82,
  rights red 80, backup purana 62-78, duplicate 64, flop format 60, retention kam 57,
  winner par naya angle 55, garam trend 45, long video khaali 44, shayari bank kam 40.
- `plusPoint()` app.js:2128 — jo achha chal raha hai woh ek line; kuch na ho toh khaali,
  jhoothi taareef nahi.
- Ye **niyam-wali salah hai, seekhne wali nahi** — Chotu khud competitor nahi dekhta,
  khud naya niyam nahi seekhta. Trend data app mein pehle se pada ho tabhi bolega.

### 4. Asal kaam jo khud karta hai (haan ke baad, record/undo ke saath)
- **Queue:** kaam likho toh queue mein lagata hai, duplicate rokta hai, "1 number kaam
  ho gaya" se mark karta hai — `addToQueue` (3098), `markQueueDone` (3134).
  Queue sirf usi device ke localStorage mein hai (`mgmtWorkQueue`), cloud sync nahi.
- **Approval ek-ek karke:** `startApprovalWalk`/`approvalWalkReply` (3460/3465) —
  har reel par alag haan/na/agla; rights red par haan bhi nahi chalegi; media/SHA
  na ho toh approve band (`markApproved` fail toh RUKO). Post khud nahi karta.
- **Khaali din bharna:** `emptyDayPlan`/`applyFillDays` (3382/3416) — bina-tareekh
  wali reel ko khaali din deta hai, haan ke baad hi, "schedule wapas lo" undo ke saath.
  Sirf tareekh lagti hai, post nahi hota.
- **Feature on/off:** 6 feature (animation, alert badge, backend AI, health auto-fix,
  trend tab, shayari tab) — `FEATURES` app.js:2600. Haan ke baad hi badalta hai,
  record + rollback + kill switch (`setFeature` 2637, `setKill` 2645, `rollbackLast` 2651).
- **Naya feature plan:** `buildFeaturePlan` (2701) — kya/kyun/screen/mehnat/priority/
  test ka pakka plan bana kar queue mein lagata hai Muse ke liye. **Khud code nahi badalta.**
- **Health jaanch + surakshit repair:** `healthCheck` app.js:2885 — app khulte hi chalta hai
  (boot par `healthCheck(true)`), kharab id/stage/rights/tareekh/number/duplicate trend
  jaisi surakshit cheez khud theek karta hai, snapshot rakhta hai, "health rollback" se
  wapas. Jo andaze se badalna pade woh report karta hai, badalta nahi.
- **Atka kaam / takraav / duplicate / title-hook / quota / backup yaad:**
  `findStuck` (3170), `findConflicts` (3208), `findDuplicates` (3250),
  `titleCheck` (3294), `ansQuota` (3343), `ansBackup` (3370) — sab asal data naap kar.

### 5. Suraksha rok (sabse upar, hamesha)
- Key/password chat mein aaye toh turant rok, na queue na AI na dohrao — `secretGuard` (2460).
- Madhav delete/uninstall ki baat rok — `madhavGuard` (2446).
- Bina haan post/upload/reply ki baat rok — `postGuard` (2480).
- Poora data mitaane ki baat rok, pehle backup — `destructiveGuard` (2492).
- Chotu khud post/upload/reply/delete **nahi** karta. Posting taale uske haath mein nahi hain.

## Kya sirf code hai / band hai / juda nahi hai

1. **Bada AI chat mein juda NAHI hai.** `aiRouterAsk()` app.js:2534 mein backend
   endpoint ka raasta bana hai, par backend abhi hai hi nahi — Settings mein URL
   daalna padega aur woh server banana padega. Abhi mushkil sawal AI queue
   (localStorage `mgmtAIQueue`) mein jata hai.
2. **Nightly pack se AI jawab aana bhi abhi adhoora hai.** App mein
   `applyNightlyAIAnswers()` (2569) pack ke `aiAnswers` padh sakta hai, par
   pipeline/workflow mein `aiAnswers` banane wala code **hai hi nahi**
   (poori repo mein sirf app.js mein mila). Matlab queue wale sawal ka jawab
   abhi kahin se nahi aayega — ye sabse badi khaali jagah hai.
3. **Pipeline wala "Chotu ka dimaag" alag hai.** `pipeline/dynamic_prompt_engine.py:418`
   `_llm()` — Groq -> Gemini -> NVIDIA Nemotron, key env/GitHub Secrets se.
   Ye nightly pack aur reel factory mein script/prompt banata hai
   (`nightly_pack.py:331`, `reel_factory.py:695`, comment draft `comment_dm_engine.py:253`).
   Chat wala Chotu isse seedha baat nahi karta.
4. **Feature flag default chalu hain** (`isFeatureOn` app.js:2624 — default on,
   kill switch sabse upar). Backend AI flag chalu hone se bhi kuch nahi hota
   jab tak backend URL na ho.
5. **Queue/AI queue/flags device-local hain** — phone-laptop ke beech sync nahi hote.
   App ka asal data (posts aadi) Supabase sync hota hai, Chotu ki queue nahi.

## Test saboot

- `tests/chotu.test.js` aaj chalaya: **24/24 PASS** (asal app.js ko stub ke saath
  chala kar — briefing, queue, health, feature haan/rollback, boot repair aadi).
- `tests/quality100.test.js` mein bhi Chotu ke function (findStuck, findConflicts,
  findDuplicates, titleCheck, ansQuota, ansBackup, emptyDayPlan) jaanche jaate hain.
- **NOT VERIFIED:** phone/browser par asal chat chalana is jaanch mein nahi hua
  (strict CSP ke baad browser load alag se baaki hai). Backend AI, nightly
  aiAnswers, awaaz — ye teenon abhi hai hi nahi, isliye verified bhi nahi.

## Chotu kya NAHI kar sakta (saaf list)

- Khud video/gaana/photo nahi banata — woh pipeline ka kaam hai, Chotu sirf haal batata hai.
- Khud post/upload/reply/comment nahi bhejta — haan tumhari, posting backend ki.
- Competitor video nahi dekhta, internet nahi chalata, naya trend khud nahi laata.
- Khud seekhta nahi — salah pakke niyamo se hai, data badle toh salah badlegi, niyam nahi.
- Khud code nahi badalta — naya feature plan bana kar queue lagata hai.
- Awaaz se baat nahi karta.
- Bade AI se turant jawab nahi deta — backend bane tabhi hoga.

## Agla kadam (capability badhani ho toh kram)

1. Nightly pack mein `aiAnswers` banana (pipeline) — queue wale sawal ka jawab
   raat ko aane lagega, bina backend banaye.
2. Backend endpoint (free raasta) — turant AI jawab, key server par.
3. Chotu queue ko app data ke saath sync karna — phone-laptop ek hisaab.
4. Browser/phone par asal chat jaanch (strict CSP ke baad).
