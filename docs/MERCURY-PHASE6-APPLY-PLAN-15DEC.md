# Phase 6 Apply-Batch — Exact Splice Plan (15 Dec 2026, PLAN ONLY)
Asal pipeline apply NAHI hua (Phase 3 apply batch parallel). Koi live
provider/Supabase/Telegram/workflow/network/post/deploy/push/secrets
nahi, flags OFF, posting locks band (17 Dec 2026 IST + Rishabh final
OK se pehle kuch post nahi), Rs.0 only.

## Muse verification (Mercury output se alag, supersede karta hai)
- Mercury round1 12,761 token: plan bana par kamiyaan — flag check
  .lower()=="true" (exact-lowercase niyam tootta), public/app.js galat
  path, plan_hash_for/weekly_queue_applied_key invent, apply order
  bulk3 design se ulta.
- Corrected round 8,566 token: aur invent — apply_weekly_plan(env)
  signature galat (asal (state,env,now) -> int), 52 items (asal 20),
  sab WAITING (asal sirf song_master WAITING_FOR_LYRICS, baaki queued),
  skip guard shart galat, migration columns invent. REJECT.
- Neeche wala plan Mercury round1 ka dhaancha + Muse ke verified
  anchors/sudhaar hai. Asal anchors dobara jaanche:
  nightly_run run() order merge_pack -> client.upsert ->
  renew_signed_urls -> ensure_song_reel_job line318 ->
  ramtech weekly_seed -> run_queued_jobs line329;
  generation_jobs ALLOWED local set line1327, dispatch
  run_job(run_item) ~1682, result ALLOWED jaanch 1691;
  supabase_sync.lifecycle_of line1294 raw.upper() WAITING_FOR_FREE_*
  pass-through; app.js genLifecycle line165 st lowercase,
  resumeWaitingJob line414 sirf WaitingFree*, queueGeneration active
  list line433.

## Splice order
1. pipeline/weekly_queue.py — bulk3 corrected module jaisa hai
   (docs/MERCURY-PHASE6-BULK3-15DEC.md), bare import.
   provider_quota.py/worker_router.py (bulk1 corrected),
   worker_lease.py/nightly_report.py (bulk2 corrected) — file ke
   roop mein, wiring step 6 mein, flags OFF.
2. pipeline/generation_jobs.py — ALLOWED set (line1327) mein
   "WAITING_FOR_LYRICS" jodo; candidate selection mein explicit skip
   guard: generation_status ya status == "WAITING_FOR_LYRICS" ho toh
   log + continue, run_job dispatch bilkul nahi (exact selection line
   apply ke samay jaanchna, NOT VERIFIED abhi).
3. pipeline/supabase_sync.py — lifecycle_of tuple (line1297) mein
   "WAITING_FOR_LYRICS" jodo, return raw.upper() apne aap sahi.
4. app.js (repo root, deploy/app.js copy milan jaanch) —
   genLifecycle: st==="waiting_for_lyrics"||lc==="waiting_for_lyrics"
   -> "WaitingForLyrics"; queueGeneration active list (line433) mein
   "WaitingForLyrics" jodo (duplicate song job band);
   resumeWaitingJob (line414) badlav NAHI — WaitingForLyrics resume
   nahi hoga, sirf test.
5. pipeline/nightly_run.py — bare `import weekly_queue`; anchor:
   merge_pack_into_state ke baad aur pehle client.upsert se PEHLE
   summary["weekly_queue_applied"] = weekly_queue.apply_weekly_plan(state, env)
   (module khud exact "true" flag jaanchta hai, flag OFF par 0 aur
   state untouched). Wajah: seeded posts usi upsert mein persist hon,
   ensure_song_reel_job (line318) seeded posts dekh kar duplicate na
   banaye, run_queued_jobs (line329) queued jobs usi run mein utha
   sake, song_master WAITING skip guard se rukega.
6. provider_quota/worker_router/worker_lease/nightly_report wiring —
   run_queued_jobs candidate loop ke aas-paas aur nightly summary ke
   ant mein, har call apne flag exact "true" ke andar, default OFF,
   flag OFF par zero behaviour change. Exact call signature apply ke
   samay bulk1/2 doc se jaanchna (NOT VERIFIED abhi).

## Tests (pipeline/tests/test_phase6_apply_batch_15dec.py, bare import, pytest nahi)
- Flag exact: "true" on; "True"/"TRUE"/"1"/absent off.
- Empty state plan exactly 20 (snap 3+4+1, editing 6, ramtech 6),
  derivatives top-level, dusri apply 0 idempotent.
- WAITING_FOR_LYRICS ALLOWED mein; skip guard par runner zero call.
- Nightly flag OFF: apply 0, summary/state pehle jaisa.
- lifecycle_of("waiting_for_lyrics") == "WAITING_FOR_LYRICS".
- app.js label + active list (source jaanch + JS logic probe).
- Network-zero: socket/urllib patch karke fail, sab offline.
- Regression: batch1-5, tab-qa, master-checklist, lifecycle,
  posting 18/18, frontend milan.

## Schema migration (alag kadam, NOT EXECUTED)
Order: code splice flag OFF -> Rishabh SQL-editor migration
(bulk3 corrected DDL, generation_jobs constraint mein
WAITING_FOR_LYRICS) -> tabhi WEEKLY_QUEUE_ENABLED=true.
Wajah: flag pehle on ho toh WAITING job ledger upsert constraint
par fail karega.

## Rollback
Flag OFF sabse pehle; phir nightly anchor, generation guard,
lifecycle, app label, module files revert. Seeded jobs state mein
rahenge — flag OFF naye seed rokta hai, purane delete nahi karta;
cleanup owner-approved alag kadam.

## Agla kadam
Phase 3 apply batch khatm hote hi ye plan apply-batch mein lagega,
phir tests + exact-SHA CI (laptop push Rishabh khud), schema
migration uske baad Rishabh ke haath.
