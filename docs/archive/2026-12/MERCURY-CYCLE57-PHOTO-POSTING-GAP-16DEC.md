# Mercury Cycle57 — photo_post approval->posting gap (16 Dec 2026 ~04:14 IST)

> Muse-verify: Mercury ke UNKNOWN asal code se suljhe — pipeline/posting.py (1964 line) mein kind-dispatcher hai hi nahi; sirf yt_upload (video, line 1138), ig_post_reel (media_type REELS + video_url, line 1551/1581), ig_post_reel_resumable (1632), yt_set_thumbnail hai. IG photo (image_url container) wala function maujood nahi — photo_post approval ke baad post karne ka raasta code mein hai hi nahi, ye pakka gap hai. Mercury ki ek baat sudhaari: caption title nahi hai — caption alag field hai (caption->title sirf fallback). Verdict NOT-READY sahi; posting 17 Dec + Rishabh final OK tak band, isliye ye gap abhi blocking nahi, par OK se pehle IG photo function + kind-dispatcher banana padega. Cycle56 SHA test 9/9 PASS (pipeline/tests/test_cycle56_photo_sha_16dec.py), Gap3 code-level band, live run NOT VERIFIED.

**1. Approval ke baad photo_post ka raasta**

- **Pakke gaps:**
  - `pipeline/posting.py` mein `photo_post` ka koi handling nahi hai. Sirf thumbnail JPEG check (line ~1043) mein "photo" aata hai — iska matlab posting layer ko pata hi nahi ki photo_post ko kaise process karna hai.
  - `POSTING_ENABLED=false` hai, toh abhi koi post hoga hi nahi.
  - `pipeline/approval_core.py` mein `photo_post`/`media_type`/`image_url` kuch nahi mila — approval se posting tak ka interface gap hai.
  - Cycle56 test mein fake uploader tha, live run NOT VERIFIED — asal Instagram/YouTube API call ka koi proof nahi.

- **UNKNOWN (check karna hai):**
  - `pipeline/posting.py` mein job type decide karne wala dispatcher/switch kahan hai? (check: posting.py ka main function jo job kind padhta hai)
  - `render_photo_post` ka JPG output posting layer tak kaise pahunchega? (check: posting.py ka job fetch logic — kya wo generation_jobs se file path/bytes nikaalta hai?)
  - `media_sha256`/`asset_sha256` posting.py mein use hote hain? (check: posting.py ki media upload/verification logic)
  - Instagram/YouTube ke API credentials aur rate limits kahan configure hain? (check: environment variables ya config file)

**2. Instagram/YouTube ke liye posting layer requirements (design level)**

- **Instagram photo post:** JPG file + caption (jo title hai) + sha256 hash (verification ke liye). Posting layer ko `photo_post` kind recognize karna hoga aur in fields ko use karna hoga.
- **YouTube community/shorts:** Community post ke liye same image + caption kaafi hai. Shorts ke liye video chahiye hoga — lekin sirf photo hai, toh shorts UNKNOWN hai (kyunki video generation ka koi fact nahi).
- **UNKNOWN:** Instagram/YouTube API endpoints, media upload format (multipart?), aur kaise posting.py decide karega ki photo_post Instagram jaana hai ya YouTube (config/flag?).

**3. Agla sabse chhota kadam (bina posting khole, bina deploy kiye)**

- Ek regression test likho jo assert kare ki `pipeline/posting.py` mein `photo_post` string nahi hai — taaki gap documented rahe aur future mein koi galti se add na kare.
- Ya, ek test jo verify kare ki `generation_jobs` item (apply_job_result ke baad) mein `title`, `media_sha256`, aur `asset_sha256` teeno present hain — taaki jab posting kholein, sab data ready ho. (Cycle56 mein SHA verify hua, lekin title ka explicit check nahi tha.)

**4. Final Verdict**

- **NOT-READY.** Wajah: posting layer (`posting.py`) mein `photo_post` ka koi support nahi hai aur `POSTING_ENABLED=false` hai — toh approval ke baad photo_post post nahi ho payega. (Code-level generation chain ready hai, sirf posting missing hai.)