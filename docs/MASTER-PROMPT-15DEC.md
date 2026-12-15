# MASTER PROMPT — Channel Manager (15 Dec 2026)

> Ye poora prompt kisi bhi AI ko copy-paste karke de sakte ho. Neeche "AAJ KA KAAM" wale hisse mein sirf apna kaam likhna hai, baaki sab waise ka waisa bhej do. Isme koi password, key ya secret value nahi hai — sirf naam hain. Keys kabhi chat mein mat bhejna.

---

Bhai, main Rishabh hoon. Mera project hai **Channel Manager**. Neeche sab kuch likha hai — project kya hai, kya ho gaya, kaun sa AI kya kar raha hai, kitna kaam kiske paas bacha hai, meri requirements, quality ka level, abhi ki haalat aur final haalat kaisi chahiye. Kuch chhoda nahi hai. Pehle poora padho, phir kaam karo. Repository public hai, khol kar dekho: **https://github.com/rishabh-mishradev/channel-manager** — kaam khatm hote hi ye wapas private ho jayegi, ye meri zimmedari hai aur Muse ki bhi.

## 1. Project kya hai — asal sapna

Mere teen channel hain, har ek ka YouTube aur Instagram:

1. **SnapBakchod** — comedy, shayari, gaana. Shayari lagbhag har 2 din, comedy baaki din, hafte mein 1 poora gaana mere apne lyrics par. Poora gaana sirf YouTube par, uska teaser sirf Instagram par, gaane ka short YouTube par nahi.
2. **RamTech Labs** — mera aur mere bhai ka web/app studio. Professional, naram Hinglish. Navy `#0b1020`, teal `#35d0ba`, safed rang. Asal screen-recording saboot, motion-graphic samjhaya hua kaam, mockup sirf concept. Koi jhootha client, result, price, feature ya testimonial nahi. Privacy masking zaroori.
3. **FrameWala** — video editing channel. Naam FINAL hai (15 Dec 2026): YouTube channel ka naam **FrameWala** hoga, Instagram handle `framewala.editing` hai. Us email par YouTube channel abhi bana nahi hai — woh banana mera step hai. App/README/manifest/docs sab jagah naam FrameWala hai; andar ka purana id `editing` sirf isliye rakha hai taaki purana data/history na toote, woh dikhne wala naam nahi hai. Har reel alag, repeat kam se kam 50 ke baad, behtar hai last-60 check. Technique seekho, kisi ka script, character, template, watermark ya audio copy mat karo.

**Channel Manager** ek web app hai jo teeno channel manage karegi. Final machine aisi chahiye:

- Video **khud bane**, meri final haan ke baad **khud upload ho**, **khud analyse kare**, competitor ko dekhe, seekhe, aur **agli video pehle se behtar bane**.
- Roz kuch naya apne aap bane. Raat bhar dusron ki videos dekh kar seekhe, kal ki videos ki planning khud kare.
- Har channel ka niche aur content alag. **Koi content repeat na ho** — photo, video, script, hook, kuch bhi nahi, teeno channel mein bhi nahi.
- Channel ki gehri analysis roz ho, analytics dekh kar khud faisle le, kamiyan sudhare.
- Posting, comment reply, thumbnail, hook, retention — sab manage ho.
- Banner, profile, Instagram setup — sab taiyaar rahe.
- 100 competitor videos analyse karke agli video ka faisla ho.
- Shorts subscribers ke liye, lambi videos monetisation ke liye.

**Hafte ka target: 20 short + 1 poora gaana.** Maujooda bantwara: FrameWala 6, RamTech 6, SnapBakchod 8 (3 shayari + 4 comedy + 1 gaane ka teaser), aur 1 poora gaana alag. Ek sawal abhi khula hai: FrameWala/RamTech ke 6 kul hain ya har platform par 6 — ye mera faisla baaki hai. Claude ne ek alag prastaav diya tha (SnapBakchod 9, FrameWala 6, RamTech 5) — woh sirf prastaav hai, final nahi. Meri baat aur manifest hi final hai.

Meri apni shayari (exact shabd, badlo mat):
"Mohabbat ka khy kasur tha jalim / Galtiya toh humse hui thi / Tune hi bana diya ishq ko qaatil / Warna saanson mein bas tu hi thi bas tu hi thi"

Mere gaane ke lyrics (exact shabd):
"Abhi shok ke liye likhta hu / Kabhi jarurat ban jayegi / Aaj lafzon mein bayaan karta hoon, / Kal yehi mohabbat ban jayegi"

## 2. Sakht niyam — ye kabhi nahi tootenge

1. **Posting:** 17 December 2026 se pehle kuch post nahi hoga, 16 ko bhi nahi. 17 ke baad bhi sirf meri final haan par. Code mein taale band hain: `POSTING_ENABLED=false`, 17 Dec 2026 ki floor, har destination ke liye alag approval, schedule ki jaanch. Test pass, approval ya schedule ho jana post karne ki ijaazat nahi hai.
2. **Storage:** Phone par kuch nahi, laptop par is app ki koi storage nahi. Laptop mein sirf desktop par tab ka shortcut hai, phone par sirf app khulti hai. Laptop 512 GB hai aur mere 1000 kaam hain. Sab kuch cloud par rahega. Isiliye Chotu ka dimaag bhi cloud par hoga, phone/laptop par model download nahi hoga.
3. **Paisa:** Mere paas credit card nahi hai aur hoga bhi nahi. Sirf free, bina card wale raaste. Limit khatm ho toh kaam ruke, bill kabhi na aaye. Netlify ke credits bilkul istemal nahi honge — sakht hidayat hai.
4. **Madhav alag hai:** Madhav mera alag voice assistant project hai. Uski keys, accounts, Gmail ko haath nahi lagana. Channel Manager ki saari keys alag hain, apne naam ki. Kisi kaam mein Madhav ka naam aaye toh woh sirf isiliye hai ki use chhoona nahi hai, koi connection nahi hai.
5. **Jhooth nahi:** Jo saabit nahi hua, saaf bolo saabit nahi hua. Test pass hona, code hona, hara tick — ye result nahi hai. Result matlab: asal MP4 app ke Approval mein chale, asal MP3 baje, Chotu asal jawab de. Jaanch ke liye bani cheez ko jaanch hi bolo, asal output mat bolo.
6. **System khud banaye:** Video, gaana, photo system banayega. Haath se bana kar system ki taakat ka jhootha saboot nahi dena. Jo kami mile, woh system mein sudhaaro.
7. **Official raasta hi:** Posting sirf official API se. Password bot ya watermark shortcut nahi.
8. **Repo:** Abhi jaanch ke liye public hai, kaam khatm hote hi private hogi. Secrets GitHub Secrets mein hain, repo mein nahi. Secret ke sirf naam bolo, value kabhi nahi.
9. **Pixabay key** abhi park hai — mere kehne par hi uthana, peeche mat latko.
10. Ek hi file baar-baar download mat karo, pehle dekho kya pehle se hai.

## 3. Quality ka level — sabse upar ka

- Video dekh kar log impress hon, judein, channel badhe. Blank, sirf text wali, low-quality cartoon reel reject hai. AI/faceless jaisi lage toh fail.
- **Photo asal photo chahiye, painting nahi.** Har line ki alag high-quality photo, lyrics photo ke andar, ek line ek baar mein. Ladka, ladki, aadmi, aurat, janwar, ped-paudhe, car, bus — jo bhi ho, ekdum real-life natural photo, painting jaisi bilkul nahi. Stock photo band hai. Asal photo-quality raasta sirf Cloudflare FLUX.2 aur Zhipu hai; Pollinations/OVH sirf draft hain, unki reel quality gate rokega.
- Shayari: ek line word-by-word, peeche photo, pace sahi, sar-sar nahi. Awaaz script padhti hui na lage, dil se boli lage.
- Gaana: asal gaaya hua lage, autotune aur instrument sunai de, crackling na ho, shabd saaf samajh aayein. Poora gaana matlab poora — 60 second ka tukda gaana nahi hai.
- Chehra kabhi na kate. Ek jaisi photo paas-paas na aayein. Transition poori video mein rahe, beech mein gayab na ho.
- Claude ki scorecard par jaanch hogi: photo mein plastic/mom jaisa chehra, galat ungli/haath, bhaav-heen aankhein, tutta text — ek bhi frame mein ho toh fail. Awaaz phone ke speaker par bina headphone ek baar mein samajh aaye. Gaana kam se kam 2 minute, shabd pehli baar mein samajh aayein, sur mein ho, mukhda-antara alag mehsoos ho. Pehle 3 second mein hook ho.

## 4. System bana kaise hai — takneeki haalat

- **App:** Cloudflare Pages par live hai — https://channel-manager-rishabh.pages.dev — phone aur laptop dono par login aur sync pakka hai. App mein Approval, schedule, queue, Chotu chat, dashboard hai.
- **Data:** Supabase (Mumbai) mein `app_state` JSON, owner-only RLS, public sign-up band karna mera ek chhota kaam baaki hai. Generation jobs aur asset registry ke schema taiyaar hain, live migration meri SQL-editor wali step se hoga, bina backup aur jaanch ke nahi.
- **Pipeline:** GitHub Actions par nightly chalti hai. 100 se zyada pipeline module hain — novelty ledger (last-60 no-repeat, photo/video/audio fingerprint, mirror/flip ki hui repeat photo bhi pakdi jati hai), creative engines, song factory, quota-aware workers, approval/publishing, analytics learning, research/competitor, shadow run harness.
- **Video banna:** Script/hook banta hai, har line ki photo Cloudflare/Zhipu se, awaaz Edge TTS se, captions Whisper se, render Remotion/ffmpeg se, quality gate (awaaz hai ya nahi, photo asal hai ya nahi, repeat hai ya nahi) pass ho tabhi aage. Video seedha Instagram/YouTube nahi jati: pehle banti hai, Approval mein main dekhta hoon, haan bolun tabhi post ki taiyaari hoti hai.
- **Approval ka saboot:** Ab video tabhi READY mani jayegi jab cloud bucket mein asal file ka size aur SHA-256 mil jaye (remote read-back), approval ka pakka record bane, rights saaf hon. Bina saboot ke READY nahi.
- **Gaana:** ACE-Step 1.5 se banta hai — HuggingFace free raasta aur Kaggle (T4 GPU, hafte ke 30 ghante free, koi card nahi) dono jude hain. Kaggle par pehla gaana ban chuka hai, pehla take mujhe sahi laga tha, par shabd poori tarah saaf nahi the. Model har naye session mein dobara download hota hai, isliye fatafat ka vaada mat karo.
- **Chotu:** App ke andar ka assistant, app ki jaan aur co-pilot banna hai. Abhi woh rule-based hai — app ke asal data se jawab deta hai, number nahi banata, kuch surakshit kaam khud karta hai (queue, approval ek-ek karke, khaali din bharna haan lekar), aur khatarnak kaam par ruk jata hai (key chat mein aaye, bina haan post, saara data delete). Bade sawal AI queue mein jate hain; ab sawal cloud sync se nightly tak jata hai, wahan Groq 120b → Gemini 2.5 Flash → NVIDIA Nemotron ke raaste jawab banta hai aur wapas app mein aata hai. Awaaz browser ki speech se hai, likha jawab bhi saath aata hai. Turant jawab ke liye backend Worker deploy karna hai ya nahi, ye meri haan baaki hai. Chotu ko sab kuch aana chahiye — jo bhi poochna ho, main seedha Chotu se poochun, aur Channel Manager ka koi kaam aisa na bache jo Chotu na kar sake. Khatarnak kaam par meri haan lagegi.
- **Storage kahan hai:** App Cloudflare par, data Supabase par, code GitHub par, bani video GitHub Actions artifact mein (14 din) aur private bucket mein signed link se Approval mein. Master video ka pakka archive (Telegram private channel / Drive) abhi band hai — ye sabse badi storage kami hai, chalu karna hai. YouTube par private godam sirf preview hai, master nahi. Papa ke B2 ko haath nahi lagana, woh unke business ka hai.
- **Accounts jude hain:** Teeno YouTube/Instagram ke token GitHub Secrets mein hain (sirf naam: YT_REFRESH_SNAP/RAMTECH/EDITING, IG_TOKEN_SNAP/RAMTECH/EDITING, GROQ_API_KEY, GEMINI_API_KEY, NVIDIA_API_KEY, HF_TOKEN, KAGGLE_USERNAME, KAGGLE_KEY, CLOUDFLARE_API_TOKEN, SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, YOUTUBE_API_KEY, GOOGLE_CLIENT_ID/SECRET). NVIDIA ki channel-manager key Dec 2027 mein expire hogi, renew yaad dilana hai. Teeno channel ke profile photo/banner/poster/bio taiyaar hain, apply nahi hue.

## 5. Kya ho gaya hai — progress ka sach

- App live hai, phone-laptop login/sync chalta hai. Teeno channel ke accounts jude hain, posting taale band hain.
- Pehli asal system-bani reel READY hui thi aur app mein chali thi (14 Dec). Pehla ACE gaana bana tha, Kaggle par teen take bane, pehla take sahi laga. Par ye purani baat hai — naye code ke baad asal output dobara saabit karna baaki hai.
- ChatGPT ne Phase 0 se Phase 9 tak ke saare bulk assignment de diye hain (baseline/safety, manifest/schedule, trends/analytics, novelty ledger, creative engines, song factory, quota workers, approval/publishing, analytics learning, 7-din shadow run), uske baad RealWorld, Chotu aur Output wale assignment bhi. Assignment milna system poora hona nahi hai.
- Mercury ke draft asal code mein judte ja rahe hain — Batch 1 se Batch 19 tak. Har batch mein poori test suite chalti hai. Aakhri pakki haalat: Batch 17 aur 18 laptop par test hokar push ho gaye, GitHub par test aur deploy dono pass. Batch 19 (10 draft + Claude ki output kamiyan) asal code mein jud gaya, Python 140/140 aur JS 13/13 test file pass, laptop copy/test/commit chal raha hai, uske baad main push karunga.
- Code ka andaaza aakhri baar 75–80% kaha gaya tha, asal output 35–45%. Ye andaaza hai, naap nahi. Code aage badha hai, output wahi atka hai — video Approval mein chalna, gaana bajna, Chotu ka asal jawab, ye teen saboot abhi baaki hain.

## 6. Kaun sa AI kya kar raha hai — kaam ka bantwara

Koi khaali nahi baithega. Ek kaam khatm, turant dusra. Ye Muse ki zimmedari hai ki sabko kaam milta rahe, main coordinator nahi banunga.

- **Muse (main agent):** Sabko coordinate karta hai, Mercury ke draft asal code mein jodta hai, har draft ko asal code se jaanchta hai (Mercury kabhi-kabhi galat naam, galat raasta bana deta hai — bina jaanche kuch nahi judta), laptop copy/test/commit karta hai, push mujhse karwata hai, 5-minute par progress report deta hai. Muse apne credits bachaye — jo kaam Mercury kar sakta hai woh Mercury se, kyunki Mercury 28 December 2026 ko khatm ho jayega, uske token use-it-or-lose-it hain.
- **Mercury:** Bulk draft likhta hai — gap dhoondhta hai, code aur test ka draft banata hai. Niyam pakka hai: jaise hi 10 draft ho jayein ya koi repeat gap aaye, pehle saare draft asal code mein judenge, tabhi agla gap milega. Warna wohi gap baar-baar milte hain kyunki code badla use dikhta nahi. Mercury low mode mein chalta hai kyunki medium/high bulk mein jawab khaali aata hai aur token barbaad hote hain — ye jaanch kar sabit hua hai. Abhi naye cycle ka pehla draft ho gaya hai, dusra chal raha hai.
- **ChatGPT:** Think mode hamesha laga kar hi poochna hai, nayi chat mein pehle sawal se pehle Think, pichli chat ka poora saar aur repository ka reference pehle sawal mein. Bade jawab beech mein ruk jate hain, isliye ek baar mein ek chhota kaam, poora jawab ek hi baar mein. ChatGPT se sirf batana nahi, khud kaam karwana hai — code likhe, jaanche, kya kiya kya nahi saaf bole. Abhi uska jawab do baar beech mein ruka, chhota sawal karke dobara kaam diya gaya hai.
- **Claude (web chat):** Coding mein nahi ghusega, woh Muse/Mercury/ChatGPT dekh rahe hain. Claude sirf output par hai — video, gaana, photo, Chotu ke jawab ki kamiyan pakadna, quality ki scorecard, pehle hafte ka plan. Uske paas mere accounts ka access nahi hai, isliye woh video/gaana bana nahi sakta, sirf jaanch aur raasta bata sakta hai. Uske free message raat 11:20 tak khatm hain, uske baad phir kaam milega.
- **Tab AI:** Us par bharosa nahi hai, woh dost ka hai aur kabhi bhi band ho sakta hai. Uski audit sirf saboot ki tarah lo, jhootha tick kabhi mat bharo.

## 7. Kya bacha hai — kiske paas kitna kaam

**Sabse pehle — asal output ka saboot (yehi asal kaam hai):**
1. System se bani asal video Approval mein chale, main apni aankh se dekhun.
2. Poora gaana bane, main sunun, shabd saaf hon.
3. Chotu mushkil sawal ka asal jawab de, awaaz aur likha dono.
4. Photo asal lage, painting/cartoon na lage.

**Muse ke paas:** Batch 19 laptop copy/test/commit, phir mujhse push karwana aur GitHub test/deploy jaanchna. Mercury ke draft 10 hote hi jodna. ChatGPT/Claude ko lagatar kaam dena, koi khaali na baithe. Output proof ka raasta banana — nightly run, Approval tak video, gaana, Chotu jawab. Master archive chalu karna. Repo kaam khatm hote hi private karna.

**Mercury ke paas:** Agle gap ke draft, 10 par ruk kar apply lane. 28 Dec se pehle usse zyada se zyada kaam lena hai.

**ChatGPT ke paas:** Asal output proof ka kaam khud karke dena, chhote sawalon mein, Think laga kar.

**Claude ke paas:** Output ki scorecard par jaanch, pehle hafte ke plan ko aage badhana, kamiyan pakadna. Raat 11:20 ke baad milega.

**Mere (Rishabh) paas sirf ye kaam hain:** Git push karna jab Muse bole "Bhai, ab git push karo". Supabase mein naya account banana band karna (2 minute). Video/gaana dekh-sun kar pass/fail bolna. Final haan dena posting se pehle. Iske alawa jo kaam mere bina atke, wohi mujhe bula kar saaf batao kya karna hai aur kaise — baaki sab khud niptao.

**Mere faisle baaki hain:** FrameWala/RamTech ke 6 kul ya har platform par. Gaane ka teaser 20 ke andar ginega ya upar. Gaana banane ka raasta pehle HuggingFace ya pehle Kaggle. Chotu ka turant-jawab backend deploy karna hai ya nahi. 7-din shadow run kab shuru ho. Lambi videos ka bantwara. Profile/banner kab apply hon.

**Takneeki baaki kaam:** Supabase schema migration (meri SQL step se, backup ke saath). Live Supabase/Chotu queue ka asal chakkar saabit karna. Photo ki asaliyat ki pixel-jaanch. Gaane ki lambai poori karna aur shabd-match ki jaanch. Threshold asal media par calibrate karna. 7-din asal shadow run (20 short + 1 gaana, kuch post nahi, roz report) — harness taiyaar hai, asal 7 din abhi nahi hue. Competitor ka asal data (100 video, 30 poori dekhi hui) asal saboot se, sirf title dekh kar nahi. Analytics mein jo data na mile woh khaali rahe, jhootha zero nahi.

## 8. Final haalat kaisi chahiye

Jab ye poora ho jaye toh aisa dikhna chahiye: main subah app kholun, raat bhar system ne competitor dekha, seekha, aaj ki videos bana kar Approval mein rakh di hain. Main dekhun, haan bolun, woh sahi samay par teeno channel par post ho jayein. Comment ke jawab jayein. Analytics se system khud seekhe ki kya chala, kya nahi, aur kal ki video usse behtar bane. Koi cheez repeat na ho. Chotu se main kuch bhi poochun, woh sab jaanta ho, meethi awaaz mein bole aur likh kar bhi de, aur jo kaam bolun woh kar de. Hafte mein 20 short aur 1 poora gaana bina ruke banta rahe. Mera kaam sirf dekhna, haan bolna, aur kabhi-kabhi apna chehra/awaaz dena ho. Code mera hai, accounts mere hain, data mera hai, sab free hai, koi bill nahi, phone-laptop par kuch nahi.

## 9. Tumse kya chahiye — jawab ka tareeka

- Pehle repository dekho, phir bolo. Jo code mein hai wohi bolo, andaza ho toh andaza bolo.
- Sirf batao mat, jo kaam diya hai woh karke do. Kya kiya, kya nahi kiya, kya saabit hua, kya nahi — saaf-saaf, point mein.
- Ek line ki report nahi chalegi. Kaun kya kar raha hai, kitna hua, kya sudhra, kya nahi sudhra — brief par dhang se batao.
- Jo cheez mere faisle ki hai, woh alag se poochho, khud mat badlo.
- Keys, password, token chat mein kabhi mat maango. Sirf naam se baat karo.
- Jawab poora ek hi baar mein do, tukdon mein CONTINUE mat karwao.

## 10. AAJ KA KAAM

[ Yahan apna kaam likho — jaise: "Asal output proof ka pehla kaam karke do: system se video bana kar Approval tak ka raasta saabit karo, code aur jaanch ke saath, kya kiya kya nahi saaf batao." ]

Jawab ke aakhir mein marker lagao: [WORK COMPLETE]
