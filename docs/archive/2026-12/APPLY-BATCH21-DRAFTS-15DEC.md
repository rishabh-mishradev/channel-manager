# Apply Batch 21 — 10 Mercury Draft (15 Dec 2026)

10 draft asal code mein jude. Laptop/push/post/deploy kuch nahi. Posting taale band
(`POSTING_ENABLED: "false"`, `POSTING_NOT_BEFORE: "2026-12-17"`).

## Kya juda

1. **kaggle_api** — asal WAV/MP3 hi audio-ready, nakli reject; duplicate manifest/member
   reject; fail par out_dir saaf; status strip/lower, unknown turant error; poll/max cap
   2700s; `_call` teen-route allowlist; error mein key+base64 auth redact.
   Push success ke liye response mein `id`/`version` saboot — asal Kaggle shape NOT VERIFIED.
2. **thumbnail_engine** — bidi/ZWSP/surrogate reject; `bg_image` sirf variant C (A/B par
   galti); bg header jaanch load se pehle, EXIF, PNG/JPEG/WebP hi; `ab_variants`
   all-or-nothing; variant B zyada-contrast text; out_dir symlink reject.
3. **comment_dm_engine** — spam/abuse keyword se pehle; khaali/invalid id `flag_hide`;
   queue 20/hour cap; send_payload sakht; rate-limit asal enforce; scrub seema ghatayi
   (`AIza…{4,}`, `ghp_…{3,}`); rate interval sabse taaza send se.
4. **provider_quota** — canonical immutable table, sirf known free route; case/space
   canonical; ledger variant key = corrupt; seema 1,000,000; 402 payment_required,
   401 auth_failed. Caller wiring ab bhi nahi — quota-raasta live nahi chalta.
5. **effect_recipe** — allowlist sakht; nested full-axes history ban; partial/nakli
   combo_key reject; trend secret scrub; missing metric None; per-snapshot cap 1.0;
   manifest same-file do role nahi. Purani bina-combo_key snapshot ValueError degi.
6. **ramtech_p0** — screenshot asal magic bytes + 50MB + symlink/secret refuse; poora
   item recursive scan (keys samet); IFSC/bank account scan; 72h/3-din sab roop band,
   aam "2 din" pass; alias par poora gate; seed rights NOT_VERIFIED, ledger pending.
7. **novelty_registry** — forged candidate_bag band; malformed fail-closed; seq max+1;
   har present `*_sig` 16-hex lazmi (khaali/garbage sig wali purani entry gate blocked
   karegi — asal Supabase state jaanch baaki); RamTech hook_sig apne algorithm se verify;
   minhash shape-jaanch ke saath allowed; store hamesha gate fp.
8. **storage_archive** — secret file upload band (creds.json/token.txt/.env.local samet,
   aam shabd band nahi); caption scrub; opener ok exactly True + message_id saboot;
   khaali file band; token/chat format; hardlink refuse; route-only entry idempotent
   nahi (ARCHIVE_ENABLED khulne par asal upload hoga). Caller RuntimeError pakadte hain.
9. **pacing** — har shot asal visual lazmi; >3s bina caption words FAIL; hook warning par
   ok nahi; caption shabd <0.08s problem; bidi/zero-width/surrogate reject, ZWJ/ZWNJ
   Devanagari barkarar.
10. **safe_zones** — named element apni zone ke bahar = wrong_zone; element >30% safe
    area reject; naam jaanch bina echo; public zone table MappingProxyType; overlay
    FIFO/symlink/distorted reject; fractional pixel outward rounding (asal thumbnail
    caller fractional box deta hai).

## Suite

- Python **155/162 file PASS** (parallel 148; 4 timeout sequential PASS — laneE,
  novelty_registry_hardening, realworld_brand_setup_hardening, song_two_mp4;
  3 fixture/import sudhaar ke baad PASS — storage_archive_hardening import header,
  backend_def asal token/chat shape, batch15_laneA pacing fixture mein caption words).
- JS **15/15 PASS**, `app.js`/`deploy/app.js` identical, secret scan guard PASS.
- Naye test: kaggle 60, thumbnail 13, comment_dm 69, provider_quota 73, effect 32,
  ramtech hardening, novelty 60, storage 55, pacing 19, safe_zones 38 — sab PASS.

## Baaki fail (is batch se sambandhit nahi, pehle se)

`test_backend_abc_14dec` (Kaggle file gayab), `test_brain_telegram` +
`test_dynamic_prompt_hardening` (LLM fallback kram), `test_generate_lifecycle`
(ACE wajah), `test_phase13r_closure` + `test_phase13r_review` (app.js
`platform:"both"`), `test_defect_apply_batch_15dec` (6 posting timeout/retry).
Ye alag lane mein dekhna hoga; CI mein ye aa sakte hain.

## NOT VERIFIED

Asal Kaggle API shape/live run, Meta/YouTube/Instagram live, asal thumbnail spec/CTR,
asal reel shot-list par pacing, IG/YT UI zone maap, Windows laptop/symlink/font,
asal Supabase novelty state mein khaali-sig entry, threshold calibration.
