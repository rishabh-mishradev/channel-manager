# Apply Batch22 — 10 Mercury draft (15 Dec 2026)

Draft: gen-images, weekly-queue, clip-engine, nightly-pack, song-video, nightly-run, generation-jobs, reel-factory, long-video-planner, chotu-worker hardening. Sab asal code mein jude, draft ki invented/incomplete baatein real caller shapes se verify karke sudhaari gayin (weekly status whitelist, song manifest real path/prompt, caption timed-dict contract, bed_peak missing=not measured, _lines fail-closed [], _song_wait file/artifact review path, generation_jobs preview pass, chotu-worker owner email fail-closed).

## Suite
- Python 163/171 file PASS; song_two_mp4 sequential PASS (parallel timeout tha) => 164/171.
- JS 16/16 PASS (chotu-worker .mjs samet), app/deploy identical, secret scan exit 0.
- Posting taale band: POSTING_ENABLED "false", POSTING_NOT_BEFORE 2026-12-17.
- Baaki 7 fail purane, is batch se sambandhit nahi: backend_abc (Kaggle file), brain_telegram + dynamic_prompt (LLM fallback kram), defect_apply (comment-DM 6), generate_lifecycle (ACE wajah), phase13r x2 (platform both).

## Owner step / NOT VERIFIED
- Push se pehle GitHub secret CHOTU_OWNER_EMAIL set karna hai, warna Chotu instant worker 503 rahega (queue raasta barkarar).
- Asal provider/Cloudflare/Supabase/YT/IG/ffmpeg quality/Windows laptop NOT VERIFIED.
- Laptop/push/post/deploy kuch nahi kiya.
