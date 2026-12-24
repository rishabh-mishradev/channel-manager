# Channel Manager

Sirf teen YouTube channel aur teen Instagram page ka manager:
**SnapBakchod, RamTech Labs, FrameWala.**
FrameWala teesre channel ka FINAL naam hai (Instagram: `@framewala.editing`;
andar ka purana id `editing` data/history na tootne ke liye barkarar hai).

RamTech **channel ka content** yahan hai; RamTech/Papa ke **leads ka data**
yahan nahi hai — unke dashboard alag hain. Dono baatein alag hain, takraav nahi.

## Asal sthiti — 24 Dec 2026 (honest status, complete ka daava NAHI)

- **Posting band hai.** Do taale lage hain: har workflow mein
  `POSTING_ENABLED=false` aur app Final OK. Asal post sirf owner ke
  final OK par hoga. Is README ke likhne tak koi post is system se nahi gaya.
  Schedule-off hai: kisi workflow mein cron nahi.
- **Gaana proof baaki hai.** Nayi lyric → ACE → vocal/alignment →
  per-line photo → teaser+long MP4 Approval mein chalna + MP3 bajna
  owner ki asal jaanch se pass hona baaki hai (live run owner ki
  haan par). Pronunciation anjaan shabd app mein approve hota hai.
- **NOT VERIFIED (live):** Supabase schema applied/signup-off,
  Meta token issued date — `docs/SCHEMA-STATUS.md` dekho.
- **System complete-working ghoshit NAHI hai.** Code, pipeline aur tests bane
  hain aur kuch asal reel/gaana output bana hai, lekin poora chakkar
  (generation → Approval mein asal MP4/MP3 chalna → posting → analysis)
  owner ki asal jaanch se pass hona baaki hai. Green test ya code ka hona
  hi saboot nahi mana jayega.
- **App:** web app (PWA) — Cloudflare Pages par live aur Supabase login/sync
  phone+laptop par pakka hua tha (14 Dec 2026 ki jaanch,
  `docs/MASTER-CHECKLIST-STATUS.md`). Is task mein live site dobara verify
  NAHI hui (koi deploy/push nahi kiya gaya). Netlify par deploy NAHI karna —
  credits khatm hain.
- **Hafte ka lakshya** (`pipeline/channel_manifest.py` ek sach):
  kul **20 short master + 1 long gaana**. Purana "24 post" wala hisaab
  superseded hai.
- **Sync:** Supabase `app_state` par CAS (compare-and-swap) likhai hai —
  dono taraf ek saath badlaav ho toh takraav pakda jata hai, chup-chaap
  "naya jeetega" wala purana daava ab sahi nahi hai. Phir bhi backup
  export/import rakha hai; sync ka asal do-device test owner ke saath baaki hai.

## Kya karta hai (aur kya abhi nahi)

- **Aaj / Channels / Schedule** — teenon channel alag content, schedule aur
  analysis ke saath; agle 7 din ka calendar. Auto-post code bana hai par
  upar wale do taalon se band hai — "khud post ho jata hai" abhi sach nahi.
- **Content Pipeline** — idea → script → banana → ready → approved → posted →
  analysis → sudhaar ke stage app mein hain; asal banana pipeline
  (`pipeline/`) aur nightly workflow se hota hai. Har stage har channel par
  end-to-end owner-test se pass nahi hai.
- **Approval Inbox** — READY content par Approve / Badlo / Roko.
  Rights wala nishan (green/yellow/red) owner/system dwara lagaya gaya
  flag hai; **red par approve band** hai. Yeh copyright ki automatic
  pehchan NAHI hai — rights ka faisla owner ka hai.
- **Reply** — comment/DM ke jawab ke draft bante hain; bhejna owner ki
  haan se. Asal comment par bhejna abhi posting taalon ke peeche hai.
- **Analysis** — views/like/comment/share/save aur jo retention data
  platform asal mein de, wahi dikhta hai. "Pehle 3 second retention"
  har platform par guaranteed NAHI hai; na mile toh woh khana khaali/
  manual rahega, nakli number nahi banega.
- **Shayari Bank** — SnapBakchod ki shayari ka bank; reel pipeline se
  banti hai aur Approval se guzregi. "Ek click mein pakki reel" ka
  daava nahi hai — photo/awaaz quality gate fail ho toh reel rukegi.
- **Trend** — har channel ke trend note/score aur official raaston se
  trend jaankari; bot se scroll/scrape kabhi nahi. Poora auto trend
  dhoondhna abhi baaki hai.
- **AI raaste** — har kaam ke ek se zyada free raaste rakhe hain (quota
  khatm = wait/blocked, paid fallback kabhi nahi), par koi free service
  kabhi bhi badal/band ho sakti hai — "dependency bilkul nahi" sach nahi.
  Edge TTS ek unofficial free service hai; band ho toh doosra voice
  raasta lagega. Whisper lyrics sun kar likhta hai, asal lyrics se
  milan owner ko karna hoga.

## Chalana / jaanch

- App ke files: `index.html`, `styles.css`, `app.js`, `boot.js`,
  `manifest.webmanifest`, `sw.js`; deploy copy `deploy/` mein (dono
  ek jaise rehne chahiye, tests jaanchte hain).
- Pipeline: `pipeline/` (Python 3.12, workflows mein pin hai);
  render deps `requirements-render.txt` mein pin hain, ffmpeg/ffprobe
  system dep hai jo nightly workflow khud install karke jaanchta hai.
- Tests: `node tests/<file>.test.js` aur
  `cd pipeline && python3 -m unittest discover -s tests`.
  Test pass hona owner ki asal jaanch ka badal nahi hai.

## Sample output (repo mein maujood, quality ka daava nahi)

- `output/system_v1/` — SnapBakchod/RamTech/FrameWala sample reel.
- `output/system_v3/` — comedy, shayari aur Tirchi Tirchi reel.
  Tirchi Tirchi owner ka apna gaana hai; phir bhi kisi bhi gaane ko
  post karne se pehle rights owner khud pakka karega (red flag wali
  post approve nahi hogi).
- `output/batch1/` — pehla batch, pack `output/batch1/BATCH1-PACK.md`.

## Baaki hai

- Owner ki asal jaanch: Approval mein asal MP4 chalna + asal MP3 bajna,
  phir final OK par hi pehli posting (17 Dec 2026 se pehle bilkul nahi).
- Poora auto chakkar (banana → post → analysis → sudhaar) asal post par
  sabit karna; long video (mahine mein 4/channel) ka pipeline.
- Profile photo/bio/banner lagana owner ke OK par; Pixabay key baaki
  (rate-limit) — uske bina reel rukti nahi, fallback hai.
