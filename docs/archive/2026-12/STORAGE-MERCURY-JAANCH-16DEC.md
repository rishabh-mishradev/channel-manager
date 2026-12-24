# Storage + Mercury jaanch — 16 Dec 2026 (code + file naap, andaaza nahi)

## 1. Generate hua media kahan-kahan store hota hai

### A. GitHub Actions artifact (cloud, khud saaf hota hai)
- `nightly.yml` mein `generation-media` artifact: `output/generation/**` ke MP4/MP3/WAV/JPG/PNG/JSON.
- **retention-days: 14** workflow mein saaf likha hai (default 90 nahi) — 14 din baad GitHub khud delete kar deta hai. `nightly-pack`, `ace-song`, `checklist-report` sab par 14 din.
- Aaj ke saboot: nightly #14 generation-media 166 MB, #15 36.6 MB, #16 109 KB.
- Actions runner ki apni disk run khatm hote hi khatm — wahan kuch nahi bachta.

### B. Supabase bucket `media-temp` (cloud, asal Approval raasta)
- `supabase_sync.upload_media` generated file private bucket `media-temp` mein `generation/<job-id>/<file>` path par daalta hai, remote size read-back verify karke **signed URL 7 din** (604800s) deta hai. `media_expires_at` bhi +7 din likha jata hai.
- Signed URL khatm hone ke paas (48 ghante ke andar) nightly `renew_signed_urls` naya URL bana deta hai — file bucket mein rehti hai, sirf link naya hota hai.
- **Bucket se delete karne ka code NAHI hai** — na publish ke baad, na expiry par. `media_host.py` ke note mein "publish ke baad delete" likha hai par woh sirf note hai, code nahi. Matlab bucket mein file jama hoti rahegi jab tak haath se ya naya cleanup code na bane.
- Bucket ka asal size yahan se naap nahi sakta (service key GitHub secret mein hai, VM par nahi) — ye andaza nahi dunga.

### C. Supabase `app_state` JSON (cloud)
- Media file nahi, sirf uska record: `media_url`, `media_bucket`, `media_path`, `media_expires_at`, SHA, status. File bucket mein, pata JSON mein.

### D. VM workspace (meri machine, khud saaf NAHI hota)
- `management_app/output/` — **809 MB, 721 files** (system_v1–v12, batch_week1, reel_queue, shayari_v2, kaggle_ace MP3 aadi). Ye test/proof render hain, koi auto-cleanup nahi.
- `channel-manager-push/` — 45 MB (Snap reel 25 MB + 720p 3.4 MB, FrameWala 8.6 MB + 720p 2.1 MB, overlay zip 5.2 MB).
- `quality_proof_16dec/` — ~1 MB frame tasveerein.
- `.gitignore` mein `output/`, `*.mp4`, `*.mp3`, `*.zip` hai — ye sab repo/GitHub mein nahi jata.

### E. Laptop Downloads
- `generation-media (1).zip` 174 MB (nightly #14, download se aaya; ek copy Recycle Bin mein gayi thi), purani `generation-media.zip` 25 MB (14 Dec). Laptop par bhi koi auto-cleanup nahi — haath se hatana hoga. Channel Manager ka asal kaam laptop par storage nahi leta (sirf ye test download hain).

## 2. Banne ke baad clear hoga ya nahi — test ke dauraan vyavastha

- **Artifact:** haan, 14 din mein khud saaf. Pakka.
- **Supabase bucket:** nahi — delete code hai hi nahi. `archive_manifest.py` / `storage_archive.py` mein retention sirf **plan** banta hai, file delete nahi hoti ("Delete kuch nahi karta — retention sirf plan hai" code mein likha hai).
- **VM output (809 MB) aur laptop zip:** nahi — haath se saaf karna hoga, Rishabh ki haan se.
- **Separate jagah:** aadhi hai. Test media artifact + VM output mein hai, asal Approval media Supabase bucket mein — lekin bucket ek hi hai (`media-temp`), test aur asal channel media ke alag bucket/folder nahi hain; path mein job-id hai isliye pehchan sakte hain, par alag vyavastha nahi bani. Posting ke baad asal channel par video chala jayega, bucket wali copy phir bhi wahi rahegi jab tak cleanup na bane.
- **Salah (karna baaki hai):** publish ke baad bucket file delete ya archive, test ke liye alag prefix/bucket, VM output ki ek baar safai Rishabh ki haan se.

## 3. Mercury ka use — aaj ka sach

- **Aaj subah tak Mercury khoob chala:** raat bhar Cycle29 se **Cycle136** tak (aakhri 11:00 IST run, 877 token, APPROVE). Usse pehle Batch28/Phase A–F ke draft bhi Mercury ke the.
- **11:03 IST ke baad band hai** — Rishabh ka apna order: "aaj sirf 3 live proof, naye package aur micro-cycle band, Mercury sirf proof atke wahi fix kare." Uske baad ke saare proof-fix (env wiring, sync 400, ACE, visual review, cadence, FrameWala quality) **Muse ne khud kiye, Mercury nahi chala** — har 5-minute jaanch mein "Mercury naya cycle nahi (band, sahi)" record hai.
- **Token haal:** Mercury 28 Dec 2026 ko band ho raha hai (Inception shutdown), ~100M token use-it-or-lose-it record mein hai. Aaj ke cycle chhote the (877–16k token prati cycle). Exact bacha hua balance yahan se naap nahi sakta — woh Mercury account mein dikhega.
- Matlab: Mercury ka use **hua hai, bahut hua hai**, par 11:03 ke order ke baad jaan-boojh kar roka gaya hai taaki kaam proof par rahe, cycle par nahi. Rishabh bole toh Mercury ko proof-fix par phir laga sakte hain — 28 Dec se pehle uske token kaam mein lana hi samajhdari hai.
