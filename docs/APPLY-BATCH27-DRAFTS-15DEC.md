# Apply Batch27 — 10 Mercury output drafts (15 Dec 2026 raat)

Har draft asal code se milaya; invented/galti wala hissa saboot ke saath
reject. Posting taale band (`POSTING_ENABLED: "false"`,
`POSTING_NOT_BEFORE: "2026-12-17"`). Laptop/push/deploy/post kuch nahi.

## Kya juda (asal gap)
1. **Nightly manual seed channel** (`pipeline/nightly_run.py`,
   `.github/workflows/nightly.yml`): seed sirf Snap hardcoded tha —
   FrameWala/RamTech manual saboot ban hi nahi sakta tha. Ab
   `ENSURE_REEL_CHANNEL` (workflow_dispatch choice snap/editing/ramtech,
   default snap = purana vyavhaar), id `test-reel-editing-YYYYMMDD`,
   reel_kind channel ke hisaab se, rights yellow, galat channel
   fail-closed (snap fallback nahi).
2. **Hook + caption pace render gate** (`pipeline/reel_factory.py`
   quality_gate): pehli awaaz offset >0.5s = "hook late" reason;
   caption 0.18s/shabd se tez = "sar-sar" reason. (word_timings hamesha
   voice window mein fit hota hai, isliye asal khatra pace hai.)
3. **Loudnorm ek sach** (`pipeline/clip_engine.py`): duplicate
   hardcoded loudnorm string hatakar `loudnorm_filter()` (-14 LUFS,
   TP -1.5) ek hi jagah se.
4. **Approval player expiry** (`app.js`+`deploy/app.js` mirror):
   signed URL expiry guzar chuki ho toh play saboot
   (player_checked) nahi gina jayega — `mediaUrlExpired()`.
5. **Chotu fail nishan** (`app.js`+`deploy/app.js`): backend fail par
   queue entry par `last_error` + `attempts` likhta hai; sawal pending
   rahega, nightly jawab dega (jhootha jawab nahi).

## Draft daave jo galat nikle (code saboot, reject)
- **Vocal alignment wiring missing** — galat: `generation_jobs.py`
  mein `whisper_captions.transcribe_words` + `song_lyric_alignment.
  align_reference_lyrics` pehle se wired, dono gate wahi set karta hai.
  Retry/DB audit trail nahi joda (invented design, quota kharch).
- **Approval player placeholder** — galat: asal media_url video/audio
  player, play capture par fingerprint-bound player_checked, error
  sandesh — sab maujood. Sirf expiry gap asal tha, woh joda.
- **FrameWala before/after input unwired** — galat:
  `EDITING_BEFORE_AFTER_DIR`/`inputs/editing` se asal jodi, na mile toh
  drawn MOCKUP label aur quality_gate preview-ready band karta hai.
- **RamTech screen-record/privacy missing** — galat: `ramtech_p0.gate`
  privacy scan + asal screenshot/screen-record lazmi, caller
  generation_jobs/nightly mein wired; `RAMTECH_SCREENSHOTS_DIR` intake
  maujood. Screen capture banana system ka kaam nahi (asal demo
  Rishabh dega) — invented capture pipeline reject.
- **Snap animation_2d banned** — galat: snap allowed list mein
  animation_2d hai (comedy ke liye), painting/cartoon banned hai.
  Script→voice→reel path generation_jobs mein maujood.
- **Hook enforcement zero** — aadha sach: pacing analyzer hook_change
  3s jaanchta tha par render quality_gate mein nahi tha; woh hissa joda.
  Invented `render/hook_enforcer.py` path reject.
- **Audio -14/-16 mix + ducking missing** — main path ek hi -14 hai,
  ducked bed reel_factory mein maujood; -16 sirf legacy opt-in
  scripts mein hai (guard band). Duplicate string wala hissa joda.
- **Caption sync QA missing** — word_timings voice window se banta
  hai; pace gate joda. Invented function naam reject.
- **ENSURE_REEL_CHANNEL missing** — sach tha, joda (upar #1).
  Draft ka JS allowlist design reject (asal Python env route).
- **Chotu backend fail = queue atak** — galat: catch mein queue
  surakshit + nightly jawab ka sandesh pehle se tha. Direct LLM
  browser route reject (key browser mein kabhi nahi). Fail-note joda.

## Test
- Naya `pipeline/tests/test_apply_batch27_15dec.py` 12/12 PASS.
- Related: working_reel_proof, song_video, reel_factory(+hardening),
  clip_engine hardening, nightly_run/workflow hardening — sab PASS.
- Poori Python suite parallel 186/192; 6 fail mein 5 parallel
  timeout the — sequential rerun sab PASS (laneE, novelty_registry,
  realworld_brand, song_factory bulk2/bulk3). Ek asal fail:
  `test_song_two_mp4` — 'exact-image visual review missing' (batch27
  ke badlaav se sambandh nahi, visual-review gate ka purana takraav;
  gate dheela nahi kiya). Kul 191/192.
- JS 20/20 PASS, app/deploy mirror byte-identical, secret scan exit 0.

## NOT VERIFIED
- Asal GitHub workflow_dispatch editing seed run (push ke baad).
- Live signed URL expiry asal Supabase URL par.
- Hook/caption threshold asal reel par calibration.
- Windows laptop, CI exact-SHA.
