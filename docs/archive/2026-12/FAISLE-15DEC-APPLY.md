# Faisle apply — 15 Dec 2026

Rishabh ke pakke faisle, code mein lag gaye:

1. **Teesra channel FrameWala final** — manifest/brand/app mein wahi naam.
2. **6 video/week har channel, har platform alag** — FrameWala aur RamTech:
   YouTube 6 + Instagram 6 (6 master, 12 platform post).
   `PENDING_OWNER_DECISION` quota block hata diya. Explicit destination
   phir bhi lazmi hai, 'both' maan kar post nahi hoga.
   RamTech weekly seed ab 6 topic x 2 platform = 12 alag seed deta hai.
3. **Gaana: Kaggle pehle, HuggingFace backup** — `SONG_PROVIDER_ORDER`,
   `generation_jobs._run_song` (auto = Kaggle -> HF official -> HF fallback)
   aur `ace-song` workflow teeno mein yahi kram. Explicit route par sirf wahi.
4. **Chotu instant: Cloudflare Worker deploy** — `worker/chotu-worker.js`
   (NVIDIA -> Groq -> Gemini, Supabase login lazmi, CORS sirf app origin,
   key sirf Worker secrets) + `.github/workflows/deploy-chotu-worker.yml`
   (push par deploy, GitHub secrets se Worker secrets). App Worker ko
   Supabase access token bhejti hai. Deploy ke baad wrangler output wala
   workers.dev URL Settings > AI backend mein daalna hai (key kabhi nahi).

Posting taale waisi hi band hain: 17 Dec 2026 se pehle kuch nahi,
final OK bina kuch nahi. Netlify credit kahin nahi laga.

Tab ko jawab: FrameWala final; 6 per platform separate; Kaggle primary
HF backup; Chotu Worker deploy haan. Baaki check Rishabh ke haath:
push, Google OAuth Production jaanch, Supabase public sign-up off jaanch.
