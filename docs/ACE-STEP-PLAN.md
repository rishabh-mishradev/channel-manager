# ACE-Step Song Plan (13 Dec 2026 jaanch)

## Sahi daave
- ACE-Step 1.5 asal open-source hai (ACE Studio + StepFun), MIT license, commercial use allowed model card ke hisaab se.
- 50+ languages, Hindi listed hai, 48kHz stereo, 10 sec–10 min, cover/repaint/vocal-to-BGM/BPM/key control.
- Base/Turbo <4GB VRAM (2B DiT, LM bina/lite), XL ko 12GB+ (offload) / 20GB recommended.
- Hindi sabse mazboot languages mein nahi hai (English/Chinese/Japanese/Korean/Spanish aage) — pronunciation test zaroori, Devanagari + language=hi try karna.

## Galat / card wale daave
- Modal $30 free credit: card/payment method mandatory, bina card sirf ~$1-5. Rishabh ke no-card rule par OUT.
- Cloudflare R2 10GB free: enable karne par payment method/card mandatory. OUT (pehle se rejected tha).
- Vercel/Next.js alag frontend ki zaroorat nahi — hamara web app pehle se hai.

## Free GPU raaste (bina card)
1. HF Spaces ZeroGPU: free account 5 min GPU/day, bina login 2 min. Apna Space host karne ko account 30 din purana + verified email, max 2 Space. Test 13 Dec: bina token public ACE-Step Space par error aaya — Rishabh ke free HF account token se chalega.
2. Kaggle: ~30 GPU ghante/hafte, 2x T4 16GB, phone verify, card nahi. Batch generation ke liye sabse bada free raasta, par 24x7 web API nahi — notebook session hai.
3. Colab free: T4 kabhi-kabhi, limit published nahi, session band ho jata hai. Backup/test ke liye.
4. Rishabh ka laptop: agar GPU 4GB+ VRAM hai toh base model local chal sakta hai; CPU par bahut dheema.

## Hamare system mein integration
- Web app mein Song tab: lyrics voice/text -> Gemini/Groq formatter ([Verse]/[Chorus], style tags, BPM) -> ACE-Step job queue.
- Job chalane ke raaste order: HF ZeroGPU (roz ke 1 gaane ke liye kaafi, 5 min quota mein kai take) -> Kaggle batch (hafte ke gaane ek session mein) -> Colab backup.
- Rishabh ki awaaz: ACE-Step uski awaaz clone nahi karta. Do raaste: (a) lyrics se AI awaaz mein gaya gaana, (b) uski voice note par Vocal2BGM/cover se accompaniment — awaaz uski, instrument AI ka. Dono test karne hain.
- Teesra raasta (Kimi sifarish, 13 Dec shaam): ACE-Step gaana -> Demucs vocal/music alag -> RVC/Applio se AI awaaz Rishabh ki awaaz mein -> mix. Kaggle/Colab free. Pehle Vocal2BGM ka nateeja, phir ye.
- Phatna/crackle seekh (V10-V12, 13 Dec): asal voice note mein mic phata tha (2,013 jhatke); tukdon wala autotune + noise filter/saturation use badha rahe the. Niyam: pehle phatne wale hisse repair, phir halka sur sudhaar, bhejne se pehle jhatke naap kar 0 pakka.
- Storage: private YouTube godam (final design), R2 nahi, Papa B2 nahi.
- Polish: ffmpeg loudness normalize pipeline mein pehle se hai.
- Har hafte 1 song ke hisaab se free quota kaafi hai; 24x7 heavy traffic wala daava hamare liye zaroori hi nahi.

## Kimi recipe — jaanchi hui (13 Dec 2026 shaam, Track 2 pasand aaya)
- Model: ACE-Step 1.5 Turbo (`acestep-v15-turbo`, guidance-distilled, 8 steps pakka) — SAHI.
- `thinking: true` — SAHI, asal setting hai: 5Hz LM planner Chain-of-Thought se BPM/key/language/lyrics blueprint banata hai. LM initialize hona zaroori; chhote GPU (≤6GB) par band ho sakta hai.
- `vocal_language: "hi"` — SAHI parameter, Hindi code hai. Roman Hinglish lyrics [Verse]/[Chorus]/[Outro] tags ke saath Kimi ke Track 2 mein chale; Devanagari test ab bhi baaki.
- `bpm: 84` — SAHI range (30–300), sad ballad ke liye theek.
- `steps: 8` — SAHI, turbo ka default/sweet spot.
- `shift: 3.0` — **28 Dec 2026 jad mili:** turbo ka documented shift 3.0 hai, par GenerationParams ka default 1.0 (base/SFT ke liye) hai aur turbo par khud sudharta NAHI. HF raaston par 3.0 ja raha tha, Kaggle primary par shift jaata hi nahi tha — gaana galat timestep schedule par ban raha tha. Ab har raaste par shift=3.0 pakka, galat shift job load/contract par hi rukta hai.
- Caption seema 512 akshar (documented), lyrics 4096 — frozen caption 524 thi, vocal tail kat jata tha; ab dedupe karke 449, seema paar par quota se pehle saaf rukawat.
- `lm_temperature: 0.7` (consistency range 0.7–0.85 ka neeche sira), `use_cot_caption: false` (frozen caption LM har take dobara nahi likhega; LM blueprint/metas phir bhi banayega).
- `guidance_scale: 7` — **Turbo par IGNORED hai** (CFG distilled, guidance >1 warning ke saath ignore). 7 base/sft ka default hai. Recipe mein likhna galat nahi par asar zero; quality ka asal kaam thinking + style prompt + seed ne kiya. Base/sft par 7 chalega, steps 30–60.
- Style prompt pakka: "Emotional Indian Punjabi-Hindi romantic sad acoustic ballad, soulful male vocal, soft acoustic guitar, warm piano, subtle tabla, mellow strings, intimate studio mix" — sad romantic gaano ka default preset; mood badle toh style badle, ek preset par chipakna nahi.

## Dono route toggle design (app Song tab)
- **Route A — Hugging Face Space (roz ka raasta):** Official Space `ACE-Music/Ace-Step-v1.5` ZeroGPU par hai (dusre Space usi ko reference karte hain, jaanch 13 Dec). App backend `@gradio/client` + Rishabh ka free HF token se call karega. Free quota ~5 min GPU/roz (login ke saath), hafte ke 1 gaane ke kai take ke liye kaafi. Queue/cold-start lag sakta hai, 24×7 heavy traffic ka daava nahi.
- **Route B — Kaggle (heavy/batch raasta):** Official repo Kaggle free T4 notebook mein, built-in API server + `cloudflared` tunnel URL app settings mein paste. ~30 GPU ghante/hafte, phone verify, card nahi. Limit: notebook ON karna padta hai jab gaane banane hon, session max ~12 ghante, URL har session badlega.
- **Toggle:** Song tab mein Route A / Route B switch. Default A; quota khatm ya batch ho toh B. Dono par wahi recipe (upar wali) chalegi, token/URL sirf app settings mein, code mein kabhi nahi.
- Bina token test: anonymous ZeroGPU quota bahut kam (~2 min) aur 13 Dec ko bina token public Space par error aaya tha; aaj official Space page kholne par 429 (rate limit) mila. Imaandar sthiti: **bina token bharosa-mand test nahi hota** — Rishabh ka free HF token hi pakka raasta hai.

## Agla kadam
1. Rishabh free HF account banaye (card nahi), token secure raaste se app settings mein.
2. Uske lyrics par 3 take test: Devanagari hi, Roman Hinglish, Vocal2BGM uski awaaz par. Pura pack taiyaar hai: `docs/ACE-HINDI-TEST-PACK.md` (lyrics dono script, style, jaanch niyam) — token milte hi chalega, taiyaari baaki nahi.
3. Jo take sabse achha, wahi weekly song pipeline pakki.
