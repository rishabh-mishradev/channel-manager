# ACE-Step asal gaana — saare free bina-card raaste (14 Dec 2026 jaanch)

## Sach pehle
Abhi tak asal gaya gaana **ek bhi nahi bana**. Official HF Space par
anonymous try fail hue (Space error null / ZeroGPU quota khatm).
Token GitHub Secret mein hai, yahan nahi — isliye yahan se asal
generation test ho hi nahi sakta tha, aur quota jalakar dobara anonymous
try karna bhi sahi nahi tha. Neeche har raasta jaanch ke saath hai.

## Raaste, kram se

### 1. GitHub workflow `ace-song` (mukya, token wala) — taiyaar hai
Repo > Actions > **ace-song** > Run workflow. HF_TOKEN Secret se aata
hai. ZeroGPU free account quota **~5 min GPU/roz** (anonymous ~2 min),
24 ghante mein reset. Hafte ke 1 gaane ke liye kaafi, par ek fail =
us din ka quota gaya. 14 Dec sudhaar: khaali BPM/duration par crash
band, ek samay par ek hi run (concurrency), secret khaali ho toh saaf
error ke saath rukna, route choice (official/fallback), step summary.

### 2. Kaggle (batch/backup, sabse bada free raasta) — is folder mein taiyaar
- Phone-verified free account: **GPU T4 x2 (16 GB har card), ~30
  GPU-ghante/hafte**, session 12 ghante tak, **card nahi**.
- `ace_kaggle.ipynb` Kaggle par upload karke chalao (Settings >
  Accelerator > GPU T4 x2, Internet ON). Script notebook ke andar hi
  hai. Pehli baar model ~9–10 GB download, phir ek session mein saare
  take. Aakhir mein `ace_out.zip` download.
- Wahi notebook **Colab free** par bhi chalega (T4 kabhi-kabhi milta
  hai, limit published nahi, session band ho sakta hai — backup hi rakho).
- Kaggle 24×7 API nahi hai: notebook haath se chalana padta hai.
  **Band khud hota hai, insaan par nahi:** generation par 45-min
  hard timeout (`--max-seconds 2700` + cell `timeout 3000`, fail
  ho tab bhi Run All aage badhta hai), zip ke baad akhiri
  AUTO-BAND cell 60s mein kernel shutdown + `os._exit(0)` se
  session band kar deta hai. `ace_out.zip` Output mein rehta hai,
  band ke baad bhi download hota hai.
- T4 par flash-attn/vLLM nahi chalta; script PyTorch (`pt`) backend +
  1.7B LM use karta hai, jo 16 GB mein aaram se aata hai.

### 3. Doosre HF Spaces (fallback) — `ace_spaces.py`
14 Dec ko live `/gradio_api/info` se jaancha (quota nahi jala):
| Space | Endpoint | Params | vocal_language |
|---|---|---|---|
| Earthaioa/openvoicelabs | `/generate_song` | 7 | hai |
| Johnblick187/tk-ace-step | `/compose` | 16 | hai (model `turbo` chuna, quota-bachat) |
| Yfc-daniel/Ace-Step-1.5-Demo | `/generate` | 10 | **nahi** — Hindi ke liye aakhri |
**Quota Space-wise nahi, caller-wise hai** — doosra Space quota nahi
badhaata. Fayda: official Space down/bhara ho toh ye chal sakte hain,
API saada hai. Ye teesre paksh ke Spaces hain, kabhi bhi band ho sakte
hain; lyrics wahan jaate hain, private data kabhi nahi. Workflow mein
route=`fallback` chunne se yehi client chalta hai; quota-khatm error
par baaki Spaces try nahi karta.

### 4. acemusic.ai (haath se, system mein nahi judega)
Official site: ACE-Step v1.5 generations free, sign-in pakka, download
milta hai; par hosted **API paid hai** ($0.12/gaana se, credit pack
$10 se) — bina-card niyam par system ke liye OUT. Haath se ek gaana
banana ho toh browser mein chal sakta hai, automation nahi.

### OUT raaste (card maangte hain)
Modal, Cloudflare R2, Replicate/fal jaise paid API — no-card niyam.

## Files
- `ace_kaggle.ipynb` — Kaggle/Colab notebook (script andar bandha hai;
  script badlo toh notebook dobara banao)
- `ace_kaggle_generate.py` — asal script (`--dry-run`, `--check`,
  `--jobs jobs.json`); GPU bina generation ka jhootha daava nahi karta
- `jobs.example.json` — 3 take: Roman hi, Devanagari hi, Roman seed 42
- `ace_spaces.py` — doosre Spaces ka fallback client (dry-run default)
- `test_ace_kaggle.py` — 7 test, bina GPU/network/quota

## Jaanch jo yahan hui (proof)
- 7/7 test pass; `--dry-run` aur `--check` chale (yahan GPU nahi hai,
  script ne saaf mana kiya — jhootha pass nahi).
- Teeno fallback Spaces ke endpoint/params live mile (upar table).
- Workflow YAML parse OK; khaali-input crash pehle reproduce, phir fix
  ke baad payload bpm 84 / duration 60 sahi aaya.
- **Baaki jaanch sirf asal run par hogi:** GitHub workflow ek baar
  (token wahan hai) ya Kaggle notebook ek session. Usse pehle "gaana
  ban gaya" koi nahi kahega.
