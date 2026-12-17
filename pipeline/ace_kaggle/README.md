# ACE-Step asal gaana — saare free bina-card raaste (14 Dec 2026 jaanch)

## Sach pehle
Abhi tak asal gaya gaana **ek bhi nahi bana**. Official HF Space par
anonymous try fail hue (Space error null / ZeroGPU quota khatm).
Token GitHub Secret mein hai, yahan nahi — isliye yahan se asal
generation test ho hi nahi sakta tha, aur quota jalakar dobara anonymous
try karna bhi sahi nahi tha. Neeche har raasta jaanch ke saath hai.

## Raaste, kram se

### 1. GitHub workflow `ace-song` (Kaggle primary) — taiyaar hai
Repo > Actions > **ace-song** > Run workflow. Kaggle pehla raasta hai;
Kaggle fail ho toh configured `HF_TOKEN` se neeche wale HF Spaces
backup try hote hain. Kaggle run ab bhi chal raha ho (timeout) toh
backup nahi chalta, taaki ek hi gaana do baar generate na ho.

### 2. Kaggle (batch/backup, sabse bada free raasta) — is folder mein taiyaar
- Phone-verified free account: **GPU T4 x2 (16 GB har card), ~30
  GPU-ghante/hafte**, session 12 ghante tak, **card nahi**.
- `ace_kaggle.ipynb` Kaggle par upload karke chalao (Settings >
  Accelerator > GPU T4 x2, Internet ON). Cache dataset na ho toh model
  pehli baar ~9–10 GB download; cache attached ho toh har run mein reuse.
  Ek session mein saare take banao. Aakhir mein `ace_out.zip` download.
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

### Kaggle model-cache dataset
`kaggle_api` `ACE_MODEL_DATASET_SLUG=owner/dataset-name` set hone par
Kaggle kernel se model-cache dataset attach karta hai. Dataset root mein
ye shape honi chahiye:

```text
ace-model-cache.json
checkpoints/
  acestep-v15-turbo/
  acestep-5Hz-lm-1.7B/
```

Manifest:

```json
{"schema_version":1,"complete":true,
 "models":["acestep-v15-turbo","acestep-5Hz-lm-1.7B"]}
```

Model folders khaali na hon. `ace_kaggle_generate.py` unhe model repo
ke `checkpoints` mein symlink karta hai; 9-10 GB copy nahi hoti.
Configured cache missing/adhoora ho toh run fail-fast hota hai—chup-chaap
poora model dobara download nahi. Slug set ho tabhi cache require hota
hai (`ACE_REQUIRE_MODEL_CACHE` workflow mein slug par hi true hota hai);
**slug na ho toh download allowed hai** — gaana rukega nahi, bas har naye
Kaggle session mein model phir download hoga (samay/quota zyada lagega).
Cache setup ka raasta (owner step, ek baar):
1. Kaggle par dataset banao, upar wala shape rakho (`ace-model-cache.json`
   + `checkpoints/` ke dono model folder, khaali nahi).
2. GitHub repo Settings -> Secrets and variables -> Actions -> Variables
   mein `ACE_MODEL_DATASET_SLUG` = `owner/dataset-name` set karo
   (ye variable hai, secret nahi).
3. Agla nightly run cache se chalega; slug galat/cache adhoora ho toh
   fail-fast wajah ke saath dikhega, chup-chaap download nahi hoga.
Raw Kaggle notebook mein pehle cache bina model download kar sakte ho;
baad mein dataset attach karo, `ace-model-cache.json` ho toh script khud
use dhundhegi.

### 3. Doosre HF Spaces (Kaggle backup) — `ace_spaces.py`
14 Dec ko live `/gradio_api/info` se jaancha (quota nahi jala):
| Space | Endpoint | Params | vocal_language |
|---|---|---|---|
| Earthaioa/openvoicelabs | `/generate_song` | 7 | hai |
| Johnblick187/tk-ace-step | `/compose` | 16 | hai (model `turbo` chuna, quota-bachat) |
| Yfc-daniel/Ace-Step-1.5-Demo | `/generate` | 10 | **nahi** — Hindi ke liye aakhri |
**Quota Space-wise nahi, caller-wise hai** — doosra Space quota nahi
badhaata. Fayda: official Space down/bhara ho toh ye chal sakte hain,
API saada hai. Ye teesre paksh ke Spaces hain, kabhi bhi band ho sakte
hain; lyrics wahan jaate hain, private data kabhi nahi. Kaggle fail ho
toh Channel Manager authenticated `HF_TOKEN`/`ACE_ENABLED=true` par hi
in Spaces ko backup ke taur par bulata hai; quota-khatm error par baaki
Spaces try nahi karta. Audio QA aur baaki gates dono routes par waise hi
sakht rehte hain.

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
- `test_ace_kaggle.py` — offline cache, route-shape aur timeout tests;
  bina GPU/network/quota

## Jaanch jo yahan hui (proof)
- Offline tests model-cache reuse/fail-fast cover karte hain;
  `--dry-run` aur `--check` chale (yahan GPU nahi hai, script ne saaf
  mana kiya — jhootha pass nahi).
- Teeno fallback Spaces ke endpoint/params live mile (upar table).
- Workflow YAML parse OK; khaali-input crash pehle reproduce, phir fix
  ke baad payload bpm 84 / duration 60 sahi aaya.
- **Baaki jaanch sirf asal run par hogi:** GitHub workflow ek baar
  (token wahan hai) ya Kaggle notebook ek session. Usse pehle "gaana
  ban gaya" koi nahi kahega.
