# Phase D-F — Channel Production, Performance Learning, 10 Sample/Channel Proof (16 Dec 2026)

ChatGPT plan ke Phase D-F asal code mein lage. Push/deploy/post kuch nahi.
Posting taale band barkarar: `POSTING_ENABLED: "false"`,
`POSTING_NOT_BEFORE: "2026-12-17"`, manifest `enabled_default: False`.

Note: repo mein Phase D-F ka likha spec nahi mila (sirf Phase A-C
report hai) — isliye A-C ke aage ka plan asal maujooda modules se
jodkar lagaya, nakli module/daava nahi banaya.

## Phase D — Channel production
- Naya `pipeline/phase_df.py::channel_production_plan()` — teeno
  channel ka plan asal engines se: Snap `snap_engine.pick_plan`
  (last-60 cooldown), FrameWala `framewala_variety.pick_next`
  (effect 50-cooldown ledger ke saath), RamTech `WEEKLY_TOPICS` +
  `ramtech_p0.gate` privacy jaanch.
- Aakar weekly_queue ke asal target se: snap 8 (3 shayari + 4 comedy
  + 1 song), editing 6, ramtech 6 = 20. Dusra sach nahi banaya.
- Har item IDEA star par: `rights: NOT_VERIFIED`,
  `media_proof: NOT_VERIFIED`, `publishing_permission: False`,
  explicit destinations `[youtube, instagram]`, production steps
  saaf likhe. RamTech concept HOLD (asal screenshot bina READY nahi).
- `apply_production_plan()` state posts mein idempotent jodta hai.
- Asal gap mila aur jad se sudhaara: FrameWala `party_edit` style
  maujood tha par `channel_formats` allowed list mein nahi tha —
  plan wahi atakta tha. `party_edit` allowed mein joda (party
  category brief mein hai hi), banned list chhui nahi.

## Phase E — Performance learning
- `performance_learning()` asal `analytics_learning.dashboard_report`
  + `best_time.recommend_best_time` se per-channel seekh: posts,
  confidence, claim_allowed, views winner/flop threshold, best-time
  slot suggestion.
- Kam data par daava nahi: khaali data par threshold None,
  claim_allowed False, best_time ok False. Missing metric null hi
  rahega, nakli 0 nahi. Dusre channel ka data daave mein nahi ghusta.
- Kamzori par experiment IDEA_ONLY, owner approval zaroori,
  publishing_permission hamesha False.
- `apply_performance_learning()` seekh `state["performanceLearning"]`
  mein cap 20 ke saath rakhta hai.

## Phase F — 10 sample/channel proof
- `sample_proof()` har channel ke 10 sample plan (kul 30) banata hai;
  `verify_sample_proof()` fail-closed jaanch: count, unique id/combo,
  allowed format, explicit destination, posting band, IDEA star.
  Kam sample/repeat/READY daava/banned format = FAIL.
- Sachhi seema saaf likhi hai: ye SAMPLE PLAN saboot hai
  (`SAMPLE_PLAN_PROOF_PASS`), asal rendered MP4/photo, Approval
  playback ya live post saboot NAHI — `media_proof: NOT_VERIFIED`.

## Wiring
- `nightly_run.py`: weekly queue ke baad, pehle upsert se pehle
  Phase D/E — flag `PHASE_DF_ENABLED` exact `"true"` bina band,
  state untouched, summary mein `phase_df` haal.
- `channel_manifest.MANIFEST["phase_df"]`: version/flag/
  samples_per_channel/learning_key/source sync.

## Test (sab PASS)
- `pipeline/tests/test_phase_df_16dec.py` — D weekly aakar +
  idempotent apply + galat count band; E khaali data daava-nahi +
  30-post asal seekh (threshold/best-time/experiment); F 30 sample
  unique PASS + 4 fail-closed jaanch; posting taala band.
- Purane sambandhit: framewala_variety, snap_engine,
  weekly_queue_refill, effect_registry_cooldown,
  analytics_learning_hardening, channel_manifest_hardening (101/101),
  phase01_manifest, ramtech_p0, nightly_run_hardening,
  channel_formats_hardening (64, 1 skip), brand_bible_hardening.
- Secret scan poora repo exit 0.

## NOT VERIFIED
- Asal nightly run mein flag ON karke plan/seekh bharna (push ke
  baad hi chalega).
- Sample ka asal rendered MP4/photo aur Approval playback saboot.
- Asal analytics data par threshold/best-time calibration.
- Windows laptop / CI / live Supabase sync.
