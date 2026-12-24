# ANTIGRAVITY PROMPT — Channel Manager Output Proof (15 Dec 2026)

> Bhai, ye poora prompt ek hi baar mein Antigravity ko de do. Laptop par channel-manager folder khol kar ye paste karna hai. Baar-baar chhote sawal mat poochna — free quota hafte ka hai, kam hai, isliye ek bada kaam ek hi baar mein diya hai.

---

Bhai, main Rishabh hoon. Tum Google Antigravity ho — tum sirf gyaan dene wale chat nahi ho, tum laptop par asal kaam karne wale agent ho: files padh sakte ho, code badal sakte ho, terminal chala sakte ho, test chala sakte ho, browser mein app khol kar khud dekh sakte ho. Isiliye tumhe ye kaam de raha hoon. **Baat zyada nahi, result dikhao.**

Tum abhi mere laptop ke **channel-manager** folder mein kaam karoge. Yahi mera project hai. Repository: https://github.com/rishabh-mishradev/channel-manager (abhi jaanch ke liye public hai, kaam khatm hote hi private ho jayegi).

## PEHLA STEP — GitHub se connect karo, abhi, baad wala chakkar nahi

Sabse pehle, koi aur kaam shuru karne se pehle, **abhi GitHub se connect karo aur connect karke dikhao:**

1. Laptop ke channel-manager folder ka git remote check karo — woh `rishabh-mishradev/channel-manager` hi hona chahiye. Na ho toh sahi repo se jodo.
2. GitHub login/connection ki haalat jaancho. Login chahiye toh mujhe exact ek step batao (main khud login karunga, password/token tumhe kabhi nahi dunga — maango bhi mat).
3. Connect ho jaye toh saboot do: repo ka naam, current branch, latest commit, aur `git status` ki haalat. Ye saboot dikhaye bina aage mat badho.
4. Connect mein atko toh exact wajah aur mera ek step batao — "baad mein kar lenge" wala chakkar bilkul nahi chalega. Pehle connect, phir kaam.

Dhyaan rahe: connect karna matlab sirf repo se judna aur haalat dekhna hai. Push, deploy ya workflow run meri haan bina ab bhi nahi hoga (sakht niyam neeche hai).

## Tumhara ek hi bada kaam — OUTPUT PROOF

Mere system ka code lagbhag 80–85% taiyaar hai, lekin **asal output sirf 35–45% hai — yahi asal kami hai.** Test pass hona, code hona, hara tick — ye result nahi hai. Tumhe output ko aage badhana hai, teen saboot ke saath:

1. **Asal video Approval mein chale** — system se bani MP4 app ke Approval screen mein khule aur play ho. Browser mein khud khol kar dekho, screenshot ya recording saboot ke roop mein do.
2. **Gaana MP3 baje** — asal gaaya hua gaana bane ya maujood asal take app mein play ho, shabd samajh aayein. Sirf music bed ko gaana mat bolo.
3. **Chotu jawab de** — app ke andar Chotu ek mushkil sawal ka asal jawab de, likha hua aur awaaz ke saath. Rule-based ghisa-pita jawab nahi, asal data/AI wala jawab.

Jo saboot is laptop se ho sakta hai, woh karke dikhao. Jo nahi ho sakta (jaise koi cheez sirf GitHub Secrets ya mere account se hogi), wahan ruk kar exact ek step batao jo mujhe ya Muse ko karna hai — andaza mat lagao, ghumao mat.

## Quota ka niyam — quality par kharch karo, barbaad mat karo

- Tumhara free quota hafte ka hai, kam hai. Ek din mein phoonk diya toh hafte bhar rukoge.
- Isliye: pehle chhota sa plan banao, phir ek hi mission par kaam karo. Poora repo baar-baar mat padho, sirf kaam ki files padho.
- Parallel agents / swarm mat chalao, quota jaldi jalega. Ek agent, seedha kaam.
- Har step ke baad saboot rakho (test output, screenshot, file ka size) taaki kaam dobara na karna pade.
- Agar quota khatm hone wala ho ya rukna pade, toh exact batao kahan ruke, kya ho gaya, kya bacha — taaki Muse wahi se kaam utha le, shuru se nahi.

## Project kya hai — poori jaankari

Mere teen channel hain, har ek ka YouTube aur Instagram:

1. **SnapBakchod** — comedy, shayari, gaana. Shayari lagbhag har 2 din, comedy baaki din, hafte mein 1 poora gaana mere apne lyrics par. Poora gaana sirf YouTube par, teaser sirf Instagram par, gaane ka short YouTube par nahi.
2. **RamTech Labs** — mera aur mere bhai ka web/app studio. Professional, naram Hinglish. Navy `#0b1020`, teal `#35d0ba`, safed. Asal screen-recording saboot, koi jhootha client/result/price/testimonial nahi, privacy masking zaroori.
3. **FrameWala** — video editing channel. Naam FINAL hai (15 Dec 2026): YouTube channel ka naam **FrameWala**, Instagram `framewala.editing`. Us email par YouTube channel abhi bana nahi hai — woh banana mera step hai. Andar ka purana id `editing` sirf data/history na toote isliye hai, dikhne wala naam har jagah FrameWala hai. Har reel alag, repeat kam se kam 50 ke baad, behtar last-60 check. Technique seekho, kisi ka script/character/template/watermark/audio copy mat karo.

**Channel Manager** ek web app hai jo teeno channel manage karegi. Final machine: video khud bane, meri final haan ke baad khud upload ho, khud analyse kare, competitor dekhe, seekhe, agli video behtar bane. Roz kuch naya apne aap bane, raat bhar seekhe, kal ki planning khud kare. Koi content repeat na ho — photo, video, script, hook, kuch bhi nahi, teeno channel mein bhi nahi. Posting, comment reply, thumbnail, hook, retention sab manage ho. Shorts subscribers ke liye, lambi videos monetisation ke liye.

**Hafte ka target: 20 short + 1 poora gaana.** Bantwara: FrameWala 6, RamTech 6, SnapBakchod 8 (3 shayari + 4 comedy + 1 gaane ka teaser), 1 poora gaana alag.

Meri shayari (exact shabd, badlo mat): "Mohabbat ka khy kasur tha jalim / Galtiya toh humse hui thi / Tune hi bana diya ishq ko qaatil / Warna saanson mein bas tu hi thi bas tu hi thi"

Mere gaane ke lyrics (exact shabd): "Abhi shok ke liye likhta hu / Kabhi jarurat ban jayegi / Aaj lafzon mein bayaan karta hoon, / Kal yehi mohabbat ban jayegi"

## Abhi ki haalat — kya ho gaya, kya atka hai

- App Cloudflare Pages par live hai: https://channel-manager-rishabh.pages.dev — phone-laptop login/sync chalta hai. Data Supabase (Mumbai) mein hai, owner-only.
- Pipeline GitHub Actions par nightly chalti hai: 100 se zyada module — novelty ledger (last-60 no-repeat, photo/video/audio fingerprint), creative engines, song factory, quota workers, approval/publishing, analytics learning, competitor research, shadow run.
- Video aise banti hai: script/hook → har line ki photo (Cloudflare FLUX.2 / Zhipu) → awaaz (Edge TTS) → captions (Whisper) → render (Remotion/ffmpeg) → quality gate → Approval mein main dekhta hoon → haan bolun tabhi post ki taiyaari. Video tabhi READY jab cloud bucket mein asal file ka size/SHA-256 read-back mil jaye, approval ka pakka record bane, rights saaf hon.
- Gaana ACE-Step 1.5 se banta hai (HuggingFace free + Kaggle T4, hafte 30 ghante free, koi card nahi). Kaggle par pehla gaana ban chuka hai, pehla take sahi laga tha, shabd poori tarah saaf nahi the. Model har session dobara download hota hai, fatafat ka vaada mat karo.
- Chotu app ke andar ka assistant hai, app ki jaan/co-pilot banna hai. Abhi rule-based jawab + bade sawal cloud queue se nightly tak jaate hain (Groq 120b → Gemini 2.5 Flash → NVIDIA Nemotron), awaaz browser speech se hai. Asal mushkil sawal ka jawab abhi saabit baaki hai.
- Pehli asal reel 14 Dec ko READY hui thi aur app mein chali thi, pehla gaana bhi bana tha — par naye code ke baad asal output dobara saabit karna baaki hai. Yahi tumhara kaam hai.
- Master video ka pakka archive (Telegram/Drive) abhi band hai — sabse badi storage kami. Bani video abhi GitHub Actions artifact (14 din) aur private bucket signed link se Approval mein aati hai.

## Kaun sa AI kya kar raha hai — tumhari jagah

Team ab sirf chaar ki hai: **Antigravity + Mercury + ChatGPT + Muse.** Claude hata diya gaya hai — woh sirf gyaan deta tha, bana nahi sakta tha, isliye output proof ka uska kaam ab tumhara hai. Koi khaali nahi baithega, ek kaam khatm toh turant dusra. Muse sabko coordinate karta hai.

- **Muse:** coordinator/applier — draft asal code mein jodta hai, jaanchta hai, laptop copy/test/commit, push mujhse karwata hai.
- **Mercury:** bulk draft likhta hai (28 Dec 2026 ko khatm, token use-it-or-lose-it). 10 draft hote hi pehle apply, phir naye gap.
- **ChatGPT:** Think mode mein asal output proof ke chhote kaam khud karke deta hai.
- **Tum (Antigravity):** output proof ke malik — laptop par asal kaam karne wale. App chalao, Approval mein video chalao, gaana bajao, Chotu se jawab dilwao, bug mile toh code sudhaaro aur test chala kar saboot do. Output ki kamiyan dhoondhna, scorecard par pass/fail jaanchna aur sudhaarna — ye sab ab tumhara kaam hai, kisi aur ka intezaar mat karo. Tumse gyaan nahi, result chahiye.

## Sakht niyam — ye kabhi nahi tootenge

1. **Posting bilkul nahi.** 17 December 2026 se pehle kuch post nahi hoga, 16 ko bhi nahi, 17 ke baad bhi sirf meri final haan par. Taale band hain: `POSTING_ENABLED=false`, 17 Dec floor, har destination alag approval. Inhe kholna, badalna ya bypass karna mana hai. Test/approval/schedule ho jana post ki ijaazat nahi hai.
2. **Secrets mat maango, mat padho.** Keys/password/token chat mein kabhi nahi. `.env` file mat kholo. Secret ke sirf naam se baat karo (jaise GROQ_API_KEY), value kabhi nahi. Jo kaam secret ke bina nahi ho sakta, woh saaf batao, maango mat.
3. **Push/deploy/workflow meri haan bina nahi.** Git push, deploy, GitHub workflow run — ye sab main ya Muse karega. Tum local kaam karo, badlav batao, commit karna ho toh pehle poochho. Folder mein dusre AI ke uncommitted badlav ho sakte hain — unhe overwrite, revert ya delete mat karo, pehle `git status` dekho.
4. **Storage:** phone par kuch nahi, laptop par is app ki storage nahi — video/model laptop par mat rakho, sab cloud par rahega. Laptop 512 GB hai, mere 1000 kaam hain. Jaanch ke liye bani file ko jaanch hi bolo, asal output mat bolo, aur kaam ke baad saaf batao kya kahan rakha.
5. **Paisa:** mere paas credit card nahi hai. Sirf free, bina card wale raaste. Limit khatm toh kaam ruke, bill kabhi na aaye. Netlify credits bilkul istemal nahi honge.
6. **Madhav alag hai:** Madhav mera alag voice assistant hai. Uski keys/accounts/Gmail ko haath nahi lagana. Channel Manager ki keys alag hain, apne naam ki.
7. **Jhooth nahi:** jo saabit nahi hua, saaf bolo saabit nahi hua. System khud banaye — haath se video/gaana/photo bana kar system ki taakat ka jhootha saboot mat do. Kami mile toh system mein sudhaaro.
8. **Official raasta hi:** posting sirf official API se, password bot/watermark shortcut nahi. Pixabay key park hai, peeche mat latko. Ek hi file baar-baar download mat karo.

## Quality ka level — sabse upar ka

- Video dekh kar log impress hon, judein, channel badhe. Blank/sirf-text/low-quality cartoon reel reject. AI/faceless lage toh fail.
- **Photo asal photo, painting nahi.** Har line ki alag high-quality photo, lyrics photo ke andar, ek line ek baar mein, real-life natural. Stock band. Asal photo raasta Cloudflare FLUX.2 aur Zhipu; Pollinations/OVH sirf draft, unki reel gate rokega.
- Shayari: ek line word-by-word, peeche photo, pace sahi, sar-sar nahi, awaaz dil se boli lage script padhti hui nahi.
- Gaana: asal gaaya lage, autotune/instrument sunai de, crackling na ho, shabd pehli baar mein samajh aayein, sur mein ho. Poora gaana matlab kam se kam 2 minute — 60 second ka tukda gaana nahi.
- Chehra kabhi na kate, ek jaisi photo paas-paas na aayein, transition poori video mein rahe. Pehle 3 second mein hook ho. Photo mein plastic chehra, galat ungli/haath, tutta text — ek frame mein bhi ho toh fail.

## Kaam ka tareeka

1. Pehle GitHub se connect karke dikhao (upar wala pehla step), `git status` aur folder ki haalat dekho, phir chhota plan batao — phir seedha kaam shuru karo, plan par atke mat raho.
2. App local chala kar ya live app khol kar Approval, Chotu, gaana — teeno saboot ek-ek karke jaancho. Jo chale uska screenshot/recording saboot do, jo na chale uski asal wajah code mein dhoondho aur sudhaaro.
3. Code badlo toh sambandhit test chalao aur output dikhao. Test tod kar gate dheela mat karo.
4. Permission maangne wala mode rakho — terminal ke khatarnak command (delete, push, deploy) bina poochhe mat chalao.
5. Jo faisla mera hai (jaise gaana pehle HF ya Kaggle, Chotu backend deploy, shadow run kab shuru), woh khud mat badlo — alag se poochho.

## Report ka format — aakhir mein yahi do

- **KYA KIYA:** point mein, kya badla, kaunsi file.
- **SABOOT:** video chala ya nahi (screenshot/recording), gaana baja ya nahi, Chotu ka jawab kya aaya, test kitne pass.
- **KYA NAHI HUA:** saaf-saaf, wajah ke saath. Saabit nahi hua toh wahi likho.
- **RISHABH KA EK STEP:** agar kuch mere ya Muse ke bina atka hai toh sirf woh ek step, exact kya karna hai.

Ek line ki report nahi chalegi, aur lambi kahani bhi nahi — brief, point mein, saboot ke saath.

Jawab ke aakhir mein marker lagao: [ANTIGRAVITY WORK COMPLETE]
