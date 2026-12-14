# Generate button + lifecycle + ChatGPT P0 — 14 Dec 2026

## App ke andar Generate (asal job queue)
- Har Pipeline post par **Reel banao / Gaana banao / Thumbnail banao**
  button: `queueGeneration(postId, kind)` ek hi raasta. Duplicate
  active job (Queued/Running/Rendered, wahi post+kind) dobara nahi.
- Gaana lyrics bina queue nahi jata (script ki 2+ line ya prompt).
  SEO wala raasta bhi isi queue se jata hai; generic SEO line script
  mein nahi jati, backend asal script banata hai.
- Login ho toh queue turant cloud sync; toast mein sach: Queued matlab
  abhi bana nahi, nightly/backend banayega.
- Lifecycle har jagah ek naam: **Queued → Running → Rendered (file
  bani, upload baaki) → Uploaded (cloud par) → Ready (Approval
  player) / Blocked (wajah)**. Backend status queued/running/
  rendered/done/blocked; done+media+post READY = Ready.
- Approval player: post par media na ho par jude job par ho toh wahi
  video/audio chalta hai, download link ke saath.

## Backend lifecycle
- Job shuru hote hi `running` + `started_at` state mein, nightly
  turant upsert karta hai (app mein Running dikhega).
- Crash/timeout par atka `running` (started_at 3 ghante se purana ya
  hai hi nahi) dobara queue.
- Upload fail = `rendered` (done nahi), `retry_count` badhta hai,
  agla nightly retry (3 tak), post READY nahi hota.
- Thumbnail/photo done par post READY nahi hota — sirf asal
  video/audio par READY.

## ChatGPT P0 fix
1. **Fonts**: workflow `fonts-noto-core + fonts-noto-extra +
   fonts-dejavu-core` bina `|| true` ke install, phir Pillow se
   SERIF/SANS/SANS_R/Devanagari asal load jaanch — fail toh step fail.
   Local saboot: chaaro font load, family Noto Serif/Sans/Devanagari.
2. **Edge TTS pin**: runner par edge-tts/websockets tha hi nahi —
   awaaz chup-chaap fail hoti thi (stderr DEVNULL). Ab
   `requirements-render.txt`: edge-tts==7.4.2, websockets==17.4,
   pillow==10.2.0. Tunnel stderr ab error mein dikhta hai.
   Voice validation: naam/rate/pitch format + bani awaaz ki lambai
   (0.4–20s) aur peak (khamoshi nahi) jaanch.
3. **SUPABASE_SERVICE_KEY khaali override**: workflow secret na ho
   toh env mein `""` aata tha, `setdefault` use badalta nahi tha —
   signed URL bina wajah fail. Fix: khaali ho toh ROLE key lagegi
   (supabase_sync + media_host + checklist_ops), workflow se khaali
   line hati. Test ke saath pakka.
4. **Rendered/Uploaded/READY alag + retry**: upar lifecycle dekho.
5. **Sakht ffprobe acceptance** (`pipeline/media_probe.py`): file
   >10KB, 3–180s, h264 1080x1920 yuv420p, fps 24–60, aac audio.
   Reel render ke baad yahi gate, workflow dispatch gate bhi yahi —
   sirf MP4 milna saboot nahi. Asal saboot: purani shayari reel
   PASS (1080x1920 h264/aac 12s fps30 yuv420p).

## Gaana / thumbnail / image route jaanch (local, quota nahi jala)
- ACE gaana: ACE_ENABLED/HF_TOKEN na ho toh blocked + saaf wajah,
  jhootha done nahi. Asal gaya gaana abhi bhi GitHub ace-song/
  nightly run par hi saboot hoga (HF quota ~5 min/roz).
- Thumbnail: bina key Pillow A/B/C variant asal banta hai, route mein
  saaf "FLUX nahi chala". Snap par FLUX key ho toh asal photo bg.
- Image: photo-quality key na ho toh blocked + wajah, painting
  draft route niyam se band.

## Test saboot
- JS: auth 6/6, chotu 24/24, generate-lifecycle 5/5,
  mercury-bughunt 18/18, quality 110/110, tab-qa 28/28.
- Python pipeline: 15/15 file pass, generate-lifecycle+P0 10/10.
- Posting dono taale band, kuch post nahi hua, paisa nahi laga.
