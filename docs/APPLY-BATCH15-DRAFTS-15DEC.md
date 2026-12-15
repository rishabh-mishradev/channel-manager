# Apply Batch 15 — bache draft splice (15 Dec 2026)

VM copy (`~/workspace/management_app`) mein splice hua. Laptop repo
chhua NAHI, koi asal post/upload/schedule/deploy/push/network/secrets/
migration NAHI. Posting taale band (`POSTING_ENABLED: "false"`,
17 Dec 2026 IST floor, final OK lazmi). Jhootha done nahi.

## Kya splice hua (5 lane)

- **Lane A pipeline:** naye module `media_novelty`, `audio_novelty`,
  `long_video_planner`, `meta_token_channels`, `yt_channel_identity`,
  `archive_manifest`. `generation_jobs` mein media+audio perceptual
  novelty gate (done par, registry se pehle, blocked par rollback);
  `supabase_sync` mediaFingerprints union-merge fail-closed;
  `nightly_run` monthly long plan flag OFF; `checklist_ops`/`dry_run`
  pacing imaandaari (bina shot list NOT_VERIFIED, fake 100 khatm) +
  per-channel meta token status; `storage_archive` ledger
  (sha256/retention/idempotent/corrupt quarantine/atomic) +
  `manifest_verify`; `youtube_auth` channel identity jaanch
  (scope→channel→haan, abort par store nahi).
- **Lane B app.js (+deploy identical):** SEV fixes (schedule
  date/time validation, esc, corrupt quarantine, resolved-media
  fingerprint + approvalStale, Final OK 17 Dec IST se pehle refuse),
  MED-LOW (import disambiguate, terminal dedupe, refreshAuth force,
  backup rotation, safeSet, submit guard), novelty dashboard UI,
  Phase8 learning dashboard UI, secretGuard S5, backup-import safety
  (10MB cap, proto-drop, Final OK hamesha false, bina saboot
  APPROVED/POSTED gira), duplicates cross-channel.
  **Fingerprint badla:** purane approval stale dikhenge, owner ko
  batana hoga, recovery destination-wise re-approve.
- **Lane C workflows/PWA:** sab 5 workflow `permissions: contents:
  read`, concurrency, checkout persist-credentials false,
  checklist `POSTING_NOT_BEFORE` 2026-12-16 → **2026-12-17**,
  tests.yml hardening (timeout/empty-glob/SHA), deploy-pages parity
  cmp + live exact sha256 hash fail-closed, boot.js bootstrap,
  sw mgmt-v19.
- **Lane D legacy paths:** make_reel font/path sakhti,
  make_batch_week1_snap legacy_paths header, legacy_guard opt-in
  barkarar sabse upar.
- **Lane E strict CSP step-2:** 29 onclick + 3 onerror →
  data-action delegation, 17 style → CSS classes, mediaFingerprints
  seed/migrate, `_headers`+deploy strict CSP (`unsafe-inline` hata),
  index meta CSP. Mirrors byte-identical.

## Tests (sab offline, network-zero)

- Lane A naya **59/59**, Lane B naya **16/16**, Lane C guard **8/8**
  (+ mutation probe FAIL), Lane D **27/27**, Lane E strict-csp **9/9**.
- Poori suite: Python **65/65 file PASS** (phase7 test ka onerror
  assert strict-CSP roop mein sudhaara, 20/20), JS **10/10 file PASS**.
- Mirrors OK, posting locks band verify.

## Bacha kya, kyun (sach)

- **Browser load NOT VERIFIED:** strict CSP + naye UI asal browser/
  phone par nahi chale. Deploy do-kadam order ka dhyaan (step-1
  boot.js live gaya ho tab step-2 flip safe).
- **Owner faisle:** long planner flag + 4 special channel baant,
  per-channel IG token issued dates (Rishabh kadam), YT channel-id
  pehli baar confirm, purane approval re-approve, import updatedAt
  vyavhaar, media/audio threshold calibration asal media par nahi,
  purane archive manifest backfill.
- **Bacha wiring:** reel ke andar per-line PIL photo + voiceover/BGM
  gate, nightly shot list checklist tak, Phase8 asal data
  (`RESEARCH_LOOP_ENABLED` owner khole tab), archive-manifest
  append/enrich duplicate hone se wire nahi kiya.
- **Laptop copy + tests + commit (Rishabh naam) + Rishabh push +
  exact-SHA CI** baaki. Push ka ishara Muse dega, abhi nahi.

## Rishabh kadam (abhi push NAHI)

1. Abhi kuch nahi — laptop tayyar hone par Muse bolega
   "Bhai, ab git push karo".
2. Baad mein: browser/phone jaanch, upar wale owner faisle,
   per-channel token dates.

## Laptop copy list

Code naye: `pipeline/media_novelty.py`, `audio_novelty.py`,
`long_video_planner.py`, `meta_token_channels.py`,
`yt_channel_identity.py`, `archive_manifest.py`, `boot.js`,
`deploy/boot.js`.
Code badle: `pipeline/generation_jobs.py`, `supabase_sync.py`,
`nightly_run.py`, `checklist_ops.py`, `dry_run.py`,
`storage_archive.py`, `youtube_auth.py`, `make_reel.py`,
`make_batch_week1_snap.py`, `app.js`, `deploy/app.js`,
`index.html`, `deploy/index.html`, `sw.js`, `deploy/sw.js`,
`styles.css`, `deploy/styles.css`, `_headers`, `deploy/_headers`,
`.github/workflows/{checklist-ops,nightly,ace-song,tests,deploy-pages}.yml`.
Tests naye: `pipeline/tests/test_batch15_laneA_15dec.py`,
`test_batch15_laneD_15dec.py`, `tests/batch15-laneB.test.js`,
`tests/workflow-csp-deploy-guard.test.js`, `tests/strict-csp.test.js`;
badle: `tests/tab-qa-frontend.test.js`,
`pipeline/tests/test_phase7_apply_batch12_15dec.py`.
Docs: ye report. (Batch1–14 ki copy list unke report mein.)
