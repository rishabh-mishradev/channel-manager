# Apply Batch25 — 15 Dec 2026

10 Mercury draft asal code se verify karke jude; invented/galti wala hissa saboot ke saath reject. Laptop/push/deploy/post kuch nahi. Posting taale band (`POSTING_ENABLED: "false"`, `POSTING_NOT_BEFORE: "2026-12-17"`).

## Kya juda
1. **Image relevance + photo-vs-cartoon** — `real_photo_rules.validate_real_photo_image()` flat-cartoon/solid reject (uniq≤32 aur flat≥0.90), fail-closed; `gen_images` mein prompt validation asal call, subject-lock prompt, image gate har route + `generate()` mein, gate-fail par agla route, sidecar `image_gate`.
2. **Reel motion + Ken Burns** — smoothstep easing asal ffmpeg expression mein, reel zoom 1.0→1.14 margin-bounded pan, supersample 1620×2880, clip focal-point/easing/zoom 18%, transitions dissolve (song/shayari) / smoothleft-right (baaki), word-fade smoothstep.
3. **Song-video motion** — `fadeblack`→`dissolve`, xfade validation, diagonal pan, asal lyric alignment wiring (`_aligned_segments`, timing_source sachha — nakli ALIGNED ab gate fail).
4. **Thumbnail visual** — adaptive stroke, upper-third crop bias, flat-bg gate (<64 rang reject), safe-zone box asal ink se.
5. **SW cache** — CACHE v20, precache fail par throw, offline 503, put-fail catch, no-cache revalidate, runtime cache sirf shell.
6. **Wrangler** — sirf sachhe comment (6 secret naam, reject wajah); config 4 key wahi.
7. **Render deps** — pin barkarar, Python 3.12/ffmpeg sach header mein; placeholder hash reject.
8. **README** — FrameWala final, complete-working daava nahi, 20 short + 1 gaana, taale, purane jhoothe daave hate.

## Reject (saboot ke saath, kuch)
CLIP semantic (deps nahi, fail-open, galat threshold), negative_prompt field (unverified), character-seed regex, jitter shake, fadeblack har dusri line, parallax (asset nahi), wrangler [vars]/workers_dev=false/nodejs_compat/env (worker post nahi karta, CSP workers.dev), SW no-store/SKIP_WAITING/version.json, Python 3.11 girana, network TTS smoke.

## Suite
Python **186/186 file PASS** (4 parallel timeout sequential PASS; 2 flat-fixture test photo-texture karke PASS), JS **20/20 PASS**, secret scan **exit 0**, app/sw/index mirror byte-identical, taale band.

## NOT VERIFIED
Semantic relevance (manga subject photo mein hai ya nahi — vision route nahi), live FLUX/Zhipu generation, asal phone par motion/photo feel, face-not-cut asal photo par, SW lifecycle asal browser, wrangler deploy dry-run, Copilot laptop song_video copy merge, asal ACE+alignment render.
