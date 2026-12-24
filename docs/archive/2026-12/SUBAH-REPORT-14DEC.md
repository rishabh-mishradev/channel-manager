# Subah report — 14 Dec 2026 (raat bhar ka kaam)
Kuch post nahi hua. 16 Dec taala pakka. Madhav untouched, Netlify credits nahi.

## Ho gaya
1. **NVIDIA Nemotron wiring** — Chotu ka dimaag ab Groq → Gemini →
   NVIDIA Nemotron (fallback chain, ek fail toh agla).
   `pipeline/dynamic_prompt_engine.py`, model env `NVIDIA_MODEL`
   (default nemotron-3-super-120b-a12b). nightly.yml mein
   `NVIDIA_API_KEY` secret env joda.
2. **Telegram alert dry-run** — `pipeline/telegram_alert.py`.
   Default band; `TELEGRAM_ALERTS_ENABLED=true` + bot token +
   `TELEGRAM_CHAT_ID` teeno hon tabhi message jayega.
3. **Profile drafts** — `docs/profile-drafts/` mein teeno channel ke
   1080x1080 profile PNG + bio/about drafts (PROFILE-DRAFTS.md).
   Lagana Rishabh ke OK ke baad.
4. **Kaam list update** — docs/RISHABH-KAAM-LIST.md status section.
5. **Tests sab pass** — pipeline naye 6/6, posting 14/14, quality
   110/110, Chotu 24/24, bughunt 18/18, auth-refresh 6/6.
   Laptop par bhi naye tests pass.
6. **Laptop commit** `4a598b6` (Rishabh ke naam) — push Rishabh ko
   VS Code terminal se: `cd $env:USERPROFILE\channel-manager; git push`

## Bacha hai
- Pixabay key — rate-limit, kal try (login bana hai).
- `TELEGRAM_CHAT_ID` GitHub Secret — bot ko "hi" ho chuka, getUpdates
  se nikal kar secret mein daalna hai, phir alerts on.
- Profile photo/bio lagana — drafts taiyaar, haan chahiye.
- YT upload media-bytes — asal posting (16 ke baad final OK) par.
- NVIDIA key expiry Dec 2027 — saal mein ek baar renew.

## Reel queue — system ne banayi (14 Dec raat, Muse haath se NAHI)
- `pipeline/reel_factory.py` naya: queue se khud script (Chotu dimaag
  Groq→Gemini→Nemotron, na mile toh local fallback) + render 1080x1920.
- 5 preview reel `output/reel_queue_14dec/` mein: snap-song, snap-shayari
  (Rishabh ke shabd exact), snap-bakchodi, framewala-editing, ramtech-reel.
  Har ek 12 sec, manifest.json saath.
- Song: ACE-Step 1.5 Turbo recipe (bpm 84, hi, thinking) job file
  `ace-song-job.json` dry-run taiyaar. Asal gaya gaana HF Space se aayega —
  HF_TOKEN GitHub Secret mein hai, `ACE_ENABLED=true` karne par job jayegi
  (quota ~5 min GPU/roz). Preview abhi halki music-bed par hai, imaandaar
  seema yahi hai — gaana generate hone ka jhootha daava nahi.
- Tab list match: API key browser se bahar ✅, hybrid storage ✅, analytics
  official ✅, channel-alag clip niyam ✅ (RamTech painting BAN, Editing
  before/after), Whisper caption/loudnorm code mein ✅. Wan/Pexels/Remotion
  wali adhuri baatein docs/TAB-FOLLOWUP-13DEC.md ke hisaab se roki hui.
- Post: 16 Dec taala pakka, kuch post nahi hua. Final OK ke baad hi chalu.

## Reel queue v2 — v1 bar par fail tha, factory sudhaari (14 Dec)
- **V1 imaandaar hisaab:** `output/reel_queue_14dec/` ki 5 reel blank
  gradient + static poori line + 220Hz sine drone thi — Rishabh ke bar
  (blank/text-only reject) par FAIL. "Word-by-word" daava code mein tha,
  render mein nahi. V1 tulna ke liye waisa hi rakha hai.
- **Factory sudhaar (`pipeline/reel_factory.py`, system khud banata hai):**
  Snap = 1 hero painting/reel `gen_images` router se (local Pollinations,
  cache `assets/*-hero.jpg`, per-line crop/pan/grade alag, route-logo
  crop); RamTech = code-drawn shop+phone motion-graphics (painting BAN
  barkarar); FrameWala = code-drawn before/after split (slider + Roshni/
  Rang/Safai panel, nakli AI photo nahi). Asal shabd-dar-shabd reveal
  (current shabd sunehra, pace line ki lambai se), Ken Burns zoom/pan,
  lineon ke beech fadeblack crossfade, poore channel naam
  (SnapBakchod/RamTech Labs/FrameWala), safe-zone text, dark scrim.
  Audio: sine drone hata — chord-progression pad+bass+arpeggio music-bed.
  **Quality gate:** background detail metric (v1 blank 0.94, threshold
  1.6) + word-timing + safe-zone pass ho tabhi `preview-ready`.
- **V2 nateeja (`output/reel_queue_14dec_v2/`, manifest saath):**
  snap-song 12.1s, snap-shayari 15.6s, framewala-editing 11.3s,
  ramtech-reel 11.65s — chaaron `preview-ready`, mid-frame khud dekhe
  (painting/scene + shabd reveal saaf). **snap-bakchodi 14.25s
  `preview-blocked-quality`** — hero painting andheri/smooth hai, detail
  0.86–1.34 gate se neeche; frame dikhne mein theek hai par gate pass
  nahi, isliye ready NAHI kaha gaya. Ujli hero dobara laakar rerender
  baaki hai.
- **Seemaein:** gaya gaana abhi nahi — song preview chord music-bed par
  hai, ACE-Step job dry-run hi hai; awaaz/voice-over nahi; Pixabay key
  abhi baaki; Pollinations kabhi 402/500 deta hai (factory mein 1 retry
  joda). Kuch post nahi hua — 16 Dec taala + final OK barkarar.
  "Ready to post" daava nahi hai, ye preview hain.

## Reel queue v2 — final jaanch (14 Dec ~04:35 IST)
- 5 reel system (pipeline/reel_factory.py) se render, 1080x1920, shabd-dar-shabd:
  snap-song 12.1s (Rishabh ke lyrics exact, hero painting),
  snap-shayari 15.6s (Rishabh ki shayari exact, hero painting),
  snap-bakchodi 14.25s, framewala-editing 11.3s (before/after),
  ramtech-reel 11.65s (motion-graphics, painting BAN).
  Folder: output/reel_queue_14dec_v2/, manifest.json saath.
- Quality gate: song/shayari/editing/ramtech preview-ready;
  bakchodi manifest mein preview-blocked-quality (background detail
  kam naapa gaya) — sudhaar baaki, ready ka jhootha daava nahi.
- ACE-Step: anonymous asal attempt 14 Dec fail (Space error: null,
  ace-song-job.json mein exact error). Gaana generate NAHI hua,
  song reel abhi music-bed preview hai. Token route nightly.yml mein
  ACE step jod diya (HF_TOKEN GitHub Secret, ACE_ENABLED=true, ek
  attempt, artifact ace-song) — laptop git push ke baad chalega.
  ACE audio aate hi reel_factory use reel mein khud lagayega
  (audio_path mux + purana audio-ready reuse, quota dobara nahi).
- Tab checklist match: docs/MASTER-CHECKLIST-STATUS.md ke 14 Dec
  section mein — account/key kaam sab ho gaye, baaki sirf Pixabay
  key, TELEGRAM_CHAT_ID secret, profile photo/bio OK, YT media-bytes
  asal posting par. Galat point: Vercel MUST, local PC storage,
  lead alert.
- Post: kuch post NAHI hua. POSTING_ENABLED=false +
  POSTING_NOT_BEFORE=2026-12-16, 16 ke baad bhi final OK bina nahi.
