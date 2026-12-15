# Apply batch 8 — Phase 3 splice (15 Dec 2026, VM copy)

Pehle: `MERCURY-PHASE3-APPLY-PLAN-15DEC.md`, bulk1/2/3,
`APPLY-BATCH7-15DEC.md` padhe. Plan order: draft camelCase sweep
pehle, phir 8 module, phir 5 patch, RamTech per-field `_sig`
wiring. Laptop repo chhua nahi; koi live Supabase/network/post/
deploy/push/secrets nahi. SQL live nahi chala. Posting taale
band: 17 Dec 2026 se pehle kuch nahi, tab bhi final OK par.

## Asal pipeline mein applied (verify karke, andha nahi)

8 naye module: `novelty_fingerprints`, `novelty_similarity`,
`novelty_registry` (facade, purana candidate/gate/record API),
`novelty_lifecycle`, `novelty_persistence`, `novelty_migration`
(dry-run hi, apply_migration khud nahi chalaya),
`novelty_integration`, `novelty_dashboard`.

5 patch:
1. Facade `candidate_bag` + state key `novelty_events` →
   `noveltyEvents` sweep (SQL table naam snake hi rahe).
   Shingle/minhash `_fp` stored entry tak; raw script store nahi.
2. `channel_manifest.novelty_gate` rich field forward
   (topic/title/caption/cta/kind/master_id/derivative_of);
   `novelty_record` malformed delegate ab `ok: False`
   (purana FAIL-OPEN `ok: True` gaya).
3. `generation_jobs`: RamTech privacy gate pehle, phir
   `reserve_before_generation` (gate+near-dup+reservation),
   done par `commit_after_generation` — record fail visible
   blocked, swallow nahi; fail/blocked par release, waiting par
   reservation rakha. Alag `_rp2.ledger_record` call hata —
   ek canonical gate.
4. `ramtech_p0.ledger_check/record` lazy delegate;
   `gate()`/`weekly_seed`/`_sig`/`_sig_legacy` untouched.
   Per-field wiring: topic/hook/demo/cta har field ka alag
   `_sig` + `_sig_legacy` compare, entry mein per-field sig
   stored, `ramtechLedger` merge barkarar.
5. `app.js` + `deploy/app.js` seed/migrate mein
   `noveltyEvents`/`noveltyReservations` (dono identical).
   Dashboard display-only, JS verdict nahi.

Saath mein bulk2 wiring: `supabase_sync._rebase_state` novelty
keys union-merge (`merge_novelty_keys`), malformed par
`SupabaseConflictError` — fresh chup-chaap nahi jeet-ta,
`postingFinalOk` fresh wala barkarar.

SQL: `docs/PHASE3-SQL-DRAFT-15DEC.sql` — draft ke galat channel
(`channel_a/b`), event type, saari-table grant aur aadha RPC
sudhaare. Live nahi chala; code abhi state JSON par hai, table
padhta/likhta nahi.

## Draft kamiyaan jo splice par sudhaari
1. RamTech script-only gate primary fail hota — script
   topic-fallback (purana caller contract), visual-only ab bhi
   blocked. Draft test expectation asal contract se sudhaari.
2. Record missing ledger khud bana deta tha (fail-open) —
   batch-5 fail-closed niyam wapas. `noveltyEvents` malformed
   bhi blocked.
3. Hook exact repeat `_fp` wale entry par nikal jata tha —
   legacy sig match har entry par (purana any-field niyam).
   Khaali candidate status `blocked` (verdict INSUFFICIENT_DATA).
4. Reserve gate ko sirf script/visual/audio/hook ja raha tha —
   topic/title/caption/cta/kind/master forward.
5. RamTech integration fp-value compare karta tha (kabhi match
   nahi) — per-field `_sig`/`_sig_legacy` wiring, purana
   `{ok, wajah, sig}` contract aur duplicate-job niyam barkarar.
6. Release wala hissa `st == "done"` block ke andar tha —
   bahar nikala, fail par sach mein release.
7. Bulk1 test package-import (`pipeline.`) — flat import +
   sys.path, asal test pattern.
8. Phase11 source-string test naye strict reserve jaanch par
   sudhaara, sakhti nahi ghataayi.

## Tests (offline, sab asal run)
- Naya `pipeline/tests/test_apply_batch8_15dec.py`: **10/10 PASS**
  (61-entry last-60 + history trim nahi, camelCase+bag shingle,
  reservation conflict/idempotent/release, 20-thread concurrency
  ek winner, RamTech legacy per-field, manifest fail-closed,
  supabase novelty merge+malformed conflict, generation
  commit+repeat blocked, fail release, app seed keys).
- Novelty test: fingerprints 21, similarity 9, registry 13,
  dashboard 15, fault-injection 10 — sab PASS.
- Poori suite `pipeline/tests/test_*.py` (54 files): phase11/
  phase13 pehle fail hue, upar ke sudhaar ke baad dobara PASS;
  `test_song_two_mp4` suite 120s timeout par kata, alag chalaya
  toh PASS. Baaki sab PASS, batch 1–7 sahit.
- Duplicate top-level def koi nahi. State-key grep
  `"novelty_events"` pipeline/app mein 0 (sirf naye test ka
  assert hai).

## Bacha / NOT VERIFIED (sach)
- SQL migration live nahi — Rishabh ka SQL-editor kadam, backup
  ke baad. Table banne par bhi code tab tak JSON par rahega jab
  tak table wiring na ho; RPC abhi sketch hi hai.
- Live Supabase CAS/migration jaanch nahi, asal MP4/MP3 proof
  nahi, laptop push/CI nahi — Phase 3 accepted nahi hai.
- Dashboard app UI mein display section nahi joda (sirf
  seed/migrate + backend report module); override UI reason
  input ke saath baaki.
- Migration dry-run asal state par nahi chalaya (probe test
  mein hi); legacy backfill activation Rishabh ke haan par.

## Laptop copy list (is batch se)
`pipeline/novelty_fingerprints.py`, `pipeline/novelty_similarity.py`,
`pipeline/novelty_registry.py`, `pipeline/novelty_lifecycle.py`,
`pipeline/novelty_persistence.py`, `pipeline/novelty_migration.py`,
`pipeline/novelty_integration.py`, `pipeline/novelty_dashboard.py`,
`pipeline/channel_manifest.py`, `pipeline/generation_jobs.py`,
`pipeline/ramtech_p0.py`, `pipeline/supabase_sync.py`,
`app.js`, `deploy/app.js`,
`pipeline/tests/test_apply_batch8_15dec.py`,
`pipeline/tests/test_novelty_fingerprints.py`,
`pipeline/tests/test_novelty_similarity.py`,
`pipeline/tests/test_novelty_registry.py`,
`pipeline/tests/test_novelty_dashboard.py`,
`pipeline/tests/test_novelty_fault_injection.py`,
`pipeline/tests/test_phase11_review.py`,
`docs/PHASE3-SQL-DRAFT-15DEC.sql`
(+ batch 1–7 files agar copy nahi hui).
Phir laptop tests, Rishabh ke naam commit, Rishabh khud push,
exact-SHA CI.

## Rishabh ka kadam
1. Laptop copy + tests ke baad git push (main bolunga tab).
2. Supabase SQL editor mein `PHASE3-SQL-DRAFT-15DEC.sql`
   backup ke baad khud chalana — jab main bolun, abhi nahi,
   kyunki code abhi table use nahi karta.
