# ChatGPT Phase 3 Bulk Assignment — 15 Dec 2026

Source: https://chatgpt.com/c/6b20d825-9598-83ec-92eb-86f80bda7a6b (Think mode, complete single response)

PHASE 3 — NOVELTY LEDGER

Mercury Master Implementation Assignment Single consolidated brief

Project: Channel Manager — SnapBakchod, RamTech Labs, FrameWala  
Repository: rishabh-mishradev/channel-manager  
Workstream: Phase 3 — Canonical Novelty Ledger, Similarity Engine, Lifecycle Reservations and Auditability.

1. Assignment status and verified baseline

Current verified GitHub baseline

1896f990

Full SHA: 1896f9902602930a19cdef396c4ebeb4d7dea708

main is currently at this commit. Its parent is a76cf37456929a1ff4697a1e28e38a97c7661988.

Repository visibility: Public

Branch protection: Disabled, as returned by the current repository branch metadata.

Previous Phase 3 baseline: 1896f990 — confirmed.

The following have been verified in the repository:

- pipeline/novelty_registry.py — _canon, _sig, candidate, gate, record exist
- pipeline/channel_manifest.py — Shared novelty wrappers and cooldown 60
- pipeline/p0_amal.py — Shared novelty wrappers
- pipeline/generation_jobs.py — Candidate novelty gate and post-generation record calls
- pipeline/ramtech_p0.py — Separate RamTech topic/hook/demo/CTA ledger helpers
- pipeline/supabase_sync.py — app_state JSON state persistence and load-boundary handling
- app.js — noveltyLedger included in application state
- deploy/app.js — Parallel application copy
- pipeline/tests/ — Existing novelty regression and Phase 1.3R closure tests

Important existing weaknesses:

- The current general registry compares exact signatures, not explainable similarity.
- The existing four general dimensions are script, visual, audio and hook.
- RamTech retains its own topic/hook/demo/CTA logic, creating overlapping implementations.
- The general registry uses a truncated 16-character SHA-256 signature.
- Lifecycle reservation is not implemented as an authoritative atomic operation.
- record() modifies in-memory state. That is not proof of persistent atomic recording.
- The general registry truncates stored history at 2,000 records, which can destroy historical audit information.
- The current application state has a noveltyLedger JSON array, but a dedicated authoritative ledger table has NOT VERIFIED.
- Similarity thresholds, feature extraction quality and cross-job concurrency behaviour have NOT VERIFIED.
- The actual complete caller coverage across every creative-generation route has NOT VERIFIED.
- The existing RamTech implementation also contains _ledger(), ledger_check() and ledger_record(). Its migration behaviour and side effects must be examined before replacement; do not assume they can safely be removed simply because tests exist.

Source of truth: Current main at the SHA above. Historical chat summaries are not a substitute for inspecting this baseline.

2. Mission and expected final architecture

Mercury must implement Phase 3 on top of the already-applied earlier work. Do not repeat the previous four applied batches or rewrite their unrelated fixes.

The intended architecture:

Creative candidate → Canonical feature extraction → Fingerprint engine → Exact and similarity search → Novelty verdict → Explainable HOLD/BLOCK or Atomic reservation → CAS succeeds? If no, reload and re-evaluate. If yes, generation → Real output verified? If no, reservation released or expired. If yes, persist creative record → Approval fingerprint → Owner approves → Published lifecycle event → Canonical last-60 history → Audit dashboard.

The system must have one canonical novelty authority for all three channels:

- SnapBakchod (snap)
- FrameWala (editing)
- RamTech Labs (ramtech)

There must be no parallel implementation that can declare a candidate novel while the canonical registry rejects it.

The weekly target remains 20 short masters and one full song. The short master and its platform-specific distribution copies must not be counted as independent creative ideas.

Critical distinction: Novelty is a creative-content protection mechanism. It is not a publishing permission mechanism. Passing novelty must never bypass owner approval, destination approval, the date lock or posting-disabled controls.

3. Mercury audit-first requirement

Implementation shuru karne se pehle current main ke upar complete inventory nikalo.

3.1 Exact files and functions

Inspect the complete content and call graph of:

- pipeline/novelty_registry.py — Every function; signature generation, normalization, gate, record, truncation
- pipeline/channel_manifest.py — _novelty, novelty_gate, novelty_record, MANIFEST
- pipeline/p0_amal.py — novelty_check, novelty_record, legacy compatibility
- pipeline/generation_jobs.py — Job selection, _nov_cand, pre-generation and post-generation checks
- pipeline/ramtech_p0.py — _ledger, _sig, ledger_check, ledger_record, gate, weekly_seed
- pipeline/supabase_sync.py — app_state load/save, serialization, conflict behaviour
- pipeline/nightly_run.py — Job scheduling, retry, reservation ownership and result persistence
- pipeline/asset_registry.py — Asset identity, job IDs and artifact references
- pipeline/tests/ — Existing tests that depend on old signature formats or old ledger behaviours
- app.js — State defaults, normalization, persistence, novelty UI
- deploy/app.js — Whether it matches application implementation
- schema.sql — Existing tables, primary keys, indexes, RLS and policies
- index.html — Dashboard navigation and component mounting
- styles.css — Existing visual system

Also discover all call sites with repository-wide searches for:

noveltyLedger  
ramtechLedger  
novelty_gate  
novelty_record  
novelty_check  
ledger_check  
ledger_record  
novelty_registry

Search additional spellings and indirect imports where required.

3.2 Audit deliverable

Produce PHASE3_CURRENT_STATE_AUDIT.md containing:

- Current SHA and audit timestamp.
- Exact files and functions inspected.
- All candidate-generation entry points.
- All reservation/record/persistence paths.
- Current ledger migration logic.
- All UI display paths.
- All missing integrations.
- Every old test that will need compatibility treatment.
- Exact risks and evidence.

Every finding must be labelled: VERIFIED, NOT VERIFIED, FAIL, or DESIGN PROPOSAL.

Do not invent a function, caller or table name. If a proposed integration point does not exist, report it and identify the nearest verified alternative.

4. Canonical novelty data model

Create a single authoritative model. The final choice of exact table names and migration mechanism must be based on existing schema.sql and supabase_sync.py, but the following logical entities are mandatory.

4.1 Creative identity

Every creative master must have:

- creative_id — Immutable UUID
- channel — snap, editing, ramtech
- master_id — Original creative master
- job_id — Generation job reference
- creative_type — Reel, short, song, teaser, long song
- topic — Main subject
- script_fingerprint — Script identity
- hook_fingerprint — Hook identity
- visual_fingerprint — Visual identity
- audio_fingerprint — Audio identity
- structure_fingerprint — Narrative/structural identity
- metadata_fingerprint — Relevant creative metadata
- created_at — UTC timestamp
- created_by — System/user identity where supported
- status — Current lifecycle state
- schema_version — Fingerprint schema version

creative_id must not change when an asset is rendered again, resized, or exported for a second destination.

Platform derivatives must point to their master rather than becoming separate ideas.

4.2 Canonical event ledger

Design append-only event history.

Suggested logical table: novelty_events

Required fields:

event_id, creative_id, channel, event_type, event_version, job_id, reservation_id, candidate_fingerprint, prior_event_id, reason_code, reason_detail, actor_type, actor_id, created_at, payload_version

Allowed event types:

CANDIDATE_CREATED, NOVELTY_CHECKED, NOVELTY_RESERVED, GENERATION_STARTED, GENERATION_SUCCEEDED, GENERATION_FAILED, RESERVATION_RELEASED, RESERVATION_EXPIRED, OWNER_APPROVED, OWNER_REJECTED, ASSET_CHANGED, PUBLISHED, ARCHIVED, MIGRATION_IMPORTED, MIGRATION_CONFLICT

Additional events may be added with documented semantics.

Never silently edit a historical event to represent a newer state. Append a compensating event.

4.3 Current-state projection

A separate indexed projection or current reservation table may be used for fast lookup.

Suggested logical entities: novelty_creatives, novelty_events, novelty_reservations.

The projection is reconstructable from authoritative events, or protected by an explicit reconciliation mechanism.

The implementation must explain how it prevents the event ledger and projection from diverging.

Do not add three tables blindly if the current schema already has a suitable structure. Explain the mapping and verify it.

4.4 No destructive history

The existing 2,000-entry trimming behaviour must not be carried forward into the canonical historical ledger.

Keep full audit history. Retain only the required last-60 active comparison window for the fast novelty gate.

Historical archival is acceptable only when history remains recoverable and the last-60 result is unchanged.

5. Fingerprint and normalization engine

This is the central engineering part of Phase 3.

Implement deterministic fingerprints with explicit versions.

5.1 Canonical text normalizer

Build a single versioned function, conceptually: canonicalize_text(text, version)

Requirements:

- Unicode normalization using NFKC.
- Unicode case folding.
- Normalize repeated whitespace.
- Standardize punctuation without destroying meaningful linguistic structure.
- Normalize equivalent Hindi/English punctuation where safe.
- Remove purely decorative formatting.
- Keep negation, numbers, meaningful names and important semantic tokens.
- Do not automatically translate Hindi into English.
- Preserve original text separately.
- Handle empty input and malformed input safely.
- Do not aggressively remove stop words. Words such as nahi, mat, never, without and not can reverse meaning.

5.2 Fingerprint dimensions

Use separate deterministic fingerprints:

- Script — Verbatim or nearly identical script
- Hook — Opening line and hook pattern
- Topic — Subject overlap
- Structure — Same storytelling or instructional sequence
- Visual — Reused shot/scene composition
- Audio — Reused voice/music/beat structure
- Metadata — Repeated title/caption/CTA combination

For the three channel identities, fingerprint extraction must respect the actual creative type.

Example:

- SnapBakchod: Shayari, comedy, situation, original songs and teasers.
- FrameWala: Editing tutorials, transitions, before/after demonstrations and visual editing techniques.
- RamTech Labs: Business software demonstrations, UI workflows and explanatory business-focused reels.

Do not force every type to have all seven dimensions populated.

Missing dimensions must be marked NOT_AVAILABLE, not silently treated as unique.

5.3 Fingerprint algorithms

At minimum implement:

- Full SHA-256 of canonical content for exact identity.
- Token shingles for text similarity.
- A deterministic MinHash or equivalent overlap representation where justified.
- A separate structural fingerprint for ordered narrative/scene patterns.
- A visual hash for actual rendered assets or extracted frames, only where reliable image data is available.
- An audio fingerprint for actual audio artifacts, not merely file names.

All algorithms must be versioned:

fingerprint_schema_version, normalizer_version, text_similarity_version, visual_fingerprint_version, audio_fingerprint_version

Never silently reinterpret an older fingerprint with newer rules.

5.4 Content identity versus file identity

These are different:

- Creative fingerprint identifies the idea/content.
- Asset SHA-256 identifies the exact output file.
- Approval fingerprint identifies the exact approved metadata and asset.

A resized 9:16 teaser and a 16:9 full song may have different asset hashes while belonging to the same creative master.

The weekly song and its teaser must not count as two independent song concepts.

6. Similarity and duplicate verdict engine

Exact matching is necessary but insufficient.

Create an explainable similarity engine that gives a structured result.

Suggested verdicts:

EXACT_DUPLICATE, NEAR_DUPLICATE, STRUCTURAL_DUPLICATE, VISUAL_REUSE, AUDIO_REUSE, TOPIC_OVERLAP, DISTINCT, INSUFFICIENT_DATA, NOVELTY_CHECK_BLOCKED

6.1 Similarity scoring

Proposed initial scoring model:

- Script similarity — 25%
- Hook similarity — 20%
- Topic similarity — 15%
- Structure similarity — 15%
- Visual similarity — 10%
- Audio similarity — 10%
- Metadata similarity — 5%
- Total — 100%

These are initial DESIGN PROPOSAL weights, not verified performance thresholds.

Do not treat every weighted score as sufficient by itself.

Apply hard rules:

- Exact script fingerprint match: block.
- Exact creative-master match: block.
- Same audio file reused intentionally for a song teaser: allow only as a linked derivative, not as a fresh creative master.
- Different script but repeated opening hook: flag for review according to configured threshold.
- Same tutorial workflow with superficial wording changes: structural review.
- Same topic with genuinely different teaching or creative treatment: it may be accepted.
- Missing core data: INSUFFICIENT_DATA or NOVELTY_CHECK_BLOCKED, never DISTINCT.

6.2 Initial threshold configuration

Use a centrally configured, versioned policy, not numbers scattered in different files.

Suggested initial bands:

- 0.90–1.00 — Automatic near-duplicate block
- 0.80–0.89 — Owner review / HOLD
- 0.65–0.79 — Warning and explanation
- Below 0.65 — Eligible for distinct verdict, subject to hard rules

These thresholds require offline evaluation on representative examples before use.

A score alone must not override exact duplicates, deliberate derivatives, missing-data gates or privacy checks.

6.3 Explainability

Every verdict must return:

{
  "verdict": "NEAR_DUPLICATE",
  "allowed": false,
  "candidate_id": "candidate-id",
  "matched_creative_id": "existing-id",
  "channel": "snap",
  "similarity": 0.87,
  "dimension_scores": {
    "script": 0.94,
    "hook": 0.93,
    "topic": 0.81,
    "structure": 0.70
  },
  "reasons": [
    "Opening hook strongly overlaps",
    "Script structure is substantially repeated"
  ],
  "policy_version": "novelty-v1",
  "fingerprint_version": "fp-v1"
}

The numeric values above are illustrative, not real repository results.

Provide enough evidence for Rishabh to understand why something was blocked, without displaying unnecessary private historical content.

Do not send entire historical scripts to the browser solely to render similarity explanations.

7. Last-60 canonical novelty policy

This is a mandatory invariant.

7.1 What counts as last 60?

For each channel separately:

- SnapBakchod: last 60 eligible creative masters.
- FrameWala: last 60 eligible creative masters.
- RamTech Labs: last 60 eligible creative masters.

The histories must never be combined into one 60-item window.

The order must use a stable, persisted sequence or authoritative event ordering, not array position or unsorted timestamps.

A creative enters the comparison history when its lifecycle reaches the defined novelty-committed stage. The recommended stage is successful generation with a verified real output, followed by retention through approval and publication.

Pending reservations must be compared separately, even if they are not yet among the last 60.

A failed generation must not permanently consume one of the 60 creative slots.

Published and approved masters must not disappear because of dashboard filtering, a migration or a failed nightly run.

7.2 Multiple dimensions within last 60

For a candidate, compare: Script, Hook, Topic, Structure, Visual, Audio, Metadata.

Return the exact matching historical creative and the dimension that caused the match.

A match in one channel must not automatically reject the same content in another channel because cross-channel identity rules have not been approved.

Keep cross-channel similarity visible as an optional advisory, not an automatic block, unless the owner explicitly approves a cross-channel policy.

7.3 Canonical history tests

Test the following:

- New candidate passes on an empty valid ledger.
- Same candidate fails after registration.
- Oldest candidate falls out of the last-60 comparison window after 60 newer committed masters.
- The historical event remains in the audit store after it falls out of the comparison window.
- A pending reservation prevents a simultaneous duplicate.
- Failed generation does not displace a committed creative.
- Each channel has an independent last-60 history.
- A derivative does not incorrectly consume another creative slot.

8. Creative lifecycle and reservation management

One of the biggest missing capabilities is lifecycle-aware novelty protection.

Checking novelty before generation and recording afterward is vulnerable to concurrent jobs.

Introduce a reservation workflow.

8.1 Required lifecycle

CANDIDATE, CHECKING, BLOCKED, HOLD, RESERVED, GENERATING, GENERATED, FAILED, EXPIRED, RELEASED, APPROVAL_PENDING, APPROVED, REJECTED, PUBLISHED, RECHECK_REQUIRED

Transitions include Duplicate, Insufficient evidence, Novelty clear, Real asset verified, Generation failure, Timeout, Cancelled, Asset changed, Fingerprint changed.

8.2 Reservation semantics

Before expensive generation:

- Build candidate fingerprints.
- Check exact duplicates.
- Run similarity checks.
- Check existing active reservations.
- Atomically reserve the creative identity.
- Persist reservation.
- Only then allow generation to start.

Each reservation requires:

reservation_id, creative_id, job_id, channel, candidate_fingerprint, status, created_at, expires_at, lease_owner, lease_version, policy_version

An active reservation must expire safely. Do not expire reservations merely because a browser reloads or a dashboard is temporarily offline.

A retry of the same job_id must be idempotent.

Two simultaneous jobs attempting the same creative must not both receive a valid reservation.

8.3 Reservation release

Release only when:

- The job was explicitly cancelled.
- The generation failed definitively.
- The reservation expired under a validated lease policy.
- The owner rejects a candidate and policy requires release.

Append a release event with its reason.

If generation succeeds but the asset is missing, zero-byte or corrupted, keep the job blocked and do not commit the creative as successful.

8.4 Asset verification

Reuse the existing real-artifact verification approach, but do not confuse file existence with a complete media verification.

Check:

- File exists.
- File size is greater than zero.
- Actual media can be decoded.
- Expected duration and dimensions are valid.
- Audio exists where required.
- The artifact SHA-256 is computed from actual bytes.
- The app Approval player can actually play the resulting MP4.
- The actual MP3 plays for song generation.

A passing unit test is not equivalent to these real-artifact checks.

9. Atomic persistence and Supabase CAS

Critical gate

The new registry cannot rely on an in-memory Python list as the final authority.

9.1 Storage audit

Inspect:

- schema.sql.
- Existing app_state table structure.
- pipeline/supabase_sync.py.
- load_state and save_state equivalents actually present.
- Any existing generation-job persistence.
- Any existing database row-version or update mechanism.

The current repository confirms noveltyLedger in application state and references app_state JSON persistence. A dedicated novelty table is NOT VERIFIED.

9.2 Persistence requirements

The authoritative storage must enforce:

- Unique reservation identity.
- Unique idempotency key for event creation.
- Atomic reservation of a candidate.
- Compare-and-swap on row or aggregate version.
- Atomic append of lifecycle events.
- Consistent projection update.
- Read-after-write verification.
- Recoverability after interrupted requests.

Preferred approach: a database transaction or Supabase RPC implementing all related changes atomically.

If the existing project cannot support an RPC, the proposed replacement must explain how uniqueness and concurrency safety will be enforced using available database operations.

Do not claim CAS when the code merely performs read, Python comparison and ordinary upsert.

9.3 CAS conflict behaviour

When another worker changes the novelty state:

READ VERSION N → COMPUTE VERDICT → ATTEMPT CAS N -> N+1 → success: reservation accepted; conflict: reload authoritative state, recompute similarity, retry within bounded limit; persistent conflict: HOLD.

Mandatory properties:

- Never overwrite newer ledger state with an older snapshot.
- Never append duplicate events after retry.
- Never silently drop a reservation on conflict.
- Never report a successful reservation if storage acknowledgement is missing.
- Never allow a stale cache to authorise generation.
- Never automatically resolve ambiguous conflicts by choosing the latest local state.

Suggested retry policy: up to three bounded attempts, followed by a visible NOVELTY_CAS_CONFLICT HOLD.

This attempt count is a design proposal and may be configured centrally.

9.4 Persistence fault handling

All these conditions must fail closed:

- Supabase unavailable — NOVELTY_CHECK_BLOCKED
- Database timeout — HOLD
- Schema missing — BLOCK
- Row-version mismatch — Reload and re-evaluate
- Unique reservation conflict — Re-evaluate candidate
- Malformed event — BLOCK and alert
- Partial projection failure — Roll back transaction
- Stale snapshot — Reject write
- Unknown database response — BLOCK
- Read-after-write mismatch — BLOCK

Do not fall back to an empty in-memory ledger to make generation succeed.

10. Integration points: one gate, every creative route

Mercury must identify actual callers before integration. The following are mandatory integration targets based on the verified repository paths.

10.1 pipeline/novelty_registry.py

Refactor into a compatibility facade or canonical service:

canonicalize_text, fingerprint_candidate, compare_candidate, check_novelty, reserve_candidate, commit_generated_creative, release_reservation, expire_reservations, rebuild_projection

These are proposed function names, not existing verified functions.

The existing _canon, _sig, candidate, gate, record must be preserved only as compatibility wrappers where necessary. They must not maintain a second independent ledger.

10.2 pipeline/channel_manifest.py

Keep the manifest as the owner of central policy.

It should expose consistent novelty policy configuration:

novelty_cooldown = 60, novelty_similarity_policy, novelty_schema_version, novelty_reservation_ttl, novelty_required_dimensions, novelty_cross_channel_policy

Do not duplicate thresholds inside ramtech_p0.py, p0_amal.py and generation_jobs.py.

10.3 pipeline/p0_amal.py

Convert its wrappers to call the canonical service.

Existing consumers should continue receiving compatible responses during transition, but all new responses should include:

verdict, allowed, reason_code, candidate_id, matched_creative_id, dimension_scores, policy_version

10.4 pipeline/generation_jobs.py

Required flow:

Before generation: Identify channel. Identify master/derivative relationship. Extract creative features. Check novelty. Reserve atomically. Stop on any unresolved novelty result.

After generation: Validate real output. Compute asset SHA. Verify actual artifact. Persist generated creative lifecycle event. Confirm reservation is committed. Persist its canonical history reference.

Do not reserve a candidate and then accidentally leave it active forever when the renderer crashes.

Do not generate first and rely on the subsequent record() call to discover duplicates.

10.5 pipeline/ramtech_p0.py

Remove its authority over the novelty ledger.

Preserve unrelated RamTech safety controls:

- Privacy scanning.
- Sensitive-data masking.
- Real-demo/screenshot requirements.
- No false 72-hour claims.
- Existing content-specific safety checks.

Replace its duplicate novelty helpers with calls into the canonical service.

The old ramtechLedger must be handled by an explicit migration, not silently discarded or recreated.

10.6 pipeline/nightly_run.py

Check its actual retry and job-resume paths.

Ensure:

- Retry uses the same idempotency identity.
- Expired reservations are handled safely.
- A second nightly run cannot create a duplicate reservation.
- No worker skips novelty because an earlier step already checked it.
- Generation waits when the novelty storage is not available.

10.7 app.js and deploy/app.js

The UI must never create an independent novelty verdict in JavaScript.

The backend/database authoritative result determines the verdict.

Both application copies must be kept consistent through the established build/deploy process, without deploying anything during this assignment.

10.8 Approval and publishing

Before approval:

- Verify the creative fingerprint has not changed.
- Verify asset SHA.
- Verify reservation/creative identity.
- Verify the current novelty verdict.

Before publishing:

- Verify the existing exact-file approval fingerprint.
- Verify per-destination owner approval.
- Verify all established posting locks.

A novelty pass must never imply approval.

11. Backfill and migration

Do not replace the existing ledger with a new empty table.

Build a migration that preserves all available historical evidence.

11.1 Sources

At minimum inspect:

- noveltyLedger in application state.
- Legacy ramtechLedger.
- Existing creative and generation jobs.
- Posts and their channel identifiers.
- Asset registry.
- Existing generated artifacts where metadata is recoverable.
- Any existing historical publication records.
- Existing local JSON export/import format.

11.2 Migration rules

- Take a logical snapshot of existing ledger data.
- Record the source version and baseline SHA.
- Validate every entry.
- Normalize historical channel identifiers.
- Convert legacy RamTech entries into canonical records.
- Preserve job IDs and existing timestamps where available.
- Mark unknown fields explicitly.
- Generate fingerprints for recoverable original content.
- Never invent text or creative history for an entry that has only a hash.
- Mark entries with incomplete evidence LEGACY_UNVERIFIED.
- Detect duplicate historical IDs.
- Record conflicts instead of silently selecting a winner.
- Preserve source references in migration events.
- Make migration idempotent.

11.3 Legacy fingerprint migration

The old truncated signatures must not be interpreted as full SHA-256 fingerprints.

Record their algorithm/version accurately.

If original source content is unavailable:

- Preserve the old signature.
- Preserve its source algorithm.
- Mark it as a legacy fingerprint.
- Do not claim it can support semantic comparison.
- Maintain appropriate exact-match protection where possible.

11.4 Migration verification

Provide reconciliation reports:

source_record_count, imported_record_count, duplicate_record_count, invalid_record_count, unrecoverable_record_count, legacy_ramtech_count, conflicted_record_count, unmatched_asset_count

All source records must be accounted for.

No record may be silently lost.

11.5 Dry-run migration

Mandatory first.

The dry-run mode must:

- Read the old state.
- Build proposed events/projections.
- Produce counts.
- Produce conflicts.
- Perform no database writes.
- Perform no media changes.
- Perform no publishing or generation.

Actual migration execution must remain an owner-controlled operation. Mercury must prepare the migration and proof, not execute it against live production data without explicit authorization.

12. Owner dashboard and novelty reporting

The dashboard must make the system understandable to Rishabh without requiring him to inspect raw database records.

12.1 New dashboard section

Suggested name: Creative Novelty & History

Illustrative dashboard design — not live repository data

60 SnapBakchod history; 60 FrameWala history; 60 RamTech history.

Example candidate verdict: SnapBakchod · Candidate 104 — HOLD. Opening hook and narrative structure overlap with a historical creative. Script overlap 94%; Hook overlap 91%; Structure overlap 72%.

Illustrative numbers only. Actual scores must come from verified comparison output.

12.2 Per-channel reporting

Each channel should show:

- Last-60 history coverage.
- Number of active reservations.
- Exact duplicates blocked.
- Near duplicates held.
- Candidates cleared.
- Generation failures.
- Expired reservations.
- Persistence conflicts.
- Legacy/unverified history.
- Recheck-required creatives.

12.3 Candidate explanation

On opening a candidate, show:

- Verdict.
- Matched creative.
- Similarity dimensions.
- Why it matched.
- Whether the match is exact or approximate.
- Suggested revision guidance.
- Whether human review is necessary.
- Policy version.

Give Rishabh a way to reject or revise candidates.

Do not offer a generic Override button that bypasses the entire gate.

12.4 Override governance

Owner override must be explicit, narrowly scoped and auditable.

Where policy permits an exception:

- Record the exact candidate.
- Record the matched historical creative.
- Require a reason.
- Record the owner identity and timestamp.
- Keep the original verdict.
- Create an exception event.
- Recheck all unrelated requirements.

An override must not clear a privacy violation, missing storage, corrupt ledger, invalid asset or posting restriction.

12.5 Exportable report

Provide an exportable CSV/JSON report containing fingerprints, verdicts, timestamps, lifecycle states and IDs.

Do not export private scripts, source media, credentials or unnecessary personal data by default.

13. Privacy and operational safety

Phase 3 must preserve all the existing project guardrails.

13.1 Channel separation

Keep independent channel histories, metadata, approval state and creative identities.

Do not accidentally expose one channel's unpublished creative to another channel's dashboard.

13.2 RamTech privacy

Existing privacy scanning must remain active.

Sensitive information detected in business screenshots or scripts must not be copied into novelty event payloads.

Store only the necessary fingerprint and masked explanation.

Never store: Passwords, API keys, OTPs, Customer phone numbers unnecessarily, Payment identifiers, Private customer records, Raw session cookies, Authentication headers.

13.3 Supabase security

Verify:

- RLS enabled where appropriate.
- Authenticated ownership checks.
- No public unrestricted read access to creative history.
- Service-role credentials are server-only.
- Browser never receives service-role secrets.
- SQL migration does not weaken existing policies.
- No raw private content in application logs.

13.4 Operational rules

- ₹0/free stack only.
- No cards.
- No paid fallbacks.
- No hidden metered-service dependencies.
- Quota exhaustion means WAIT/BLOCKED.
- No fake novelty pass.
- No fabricated historical entries.
- No silent failure.
- No posting side effects from novelty operations.

14. Offline test and fault-injection suite

Mercury must implement a full isolated test suite. Existing test files must be reviewed, not blindly overwritten.

Suggested files, subject to verified repository structure:

pipeline/tests/test_novelty_fingerprints.py  
pipeline/tests/test_novelty_similarity.py  
pipeline/tests/test_novelty_last60.py  
pipeline/tests/test_novelty_reservations.py  
pipeline/tests/test_novelty_lifecycle.py  
pipeline/tests/test_novelty_persistence.py  
pipeline/tests/test_novelty_cas.py  
pipeline/tests/test_novelty_migration.py  
pipeline/tests/test_novelty_privacy.py  
pipeline/tests/test_novelty_integration.py  
pipeline/tests/test_novelty_dashboard_contract.py  
pipeline/tests/test_novelty_fault_injection.py

These are proposed additions.

14.1 Fingerprint tests

Test: Identical Hindi text with different whitespace; Case differences; Unicode normalization differences; Hindi and English punctuation; Repeated words; Number changes; Negation changes; Different script with same hook; Different wording with same structure; Missing features; Invalid Unicode input; Stable output across multiple runs.

14.2 Similarity tests

Prepare labelled fixtures:

- Identical script — Exact duplicate
- Same script with formatting changes — Exact/canonical duplicate
- Same hook, same story — Near duplicate
- Same topic, completely different teaching — Potentially distinct
- Same tutorial sequence with synonyms — Structural duplicate
- Same audio file, independent visual treatment — Audio reuse warning/policy decision
- Same song teaser as linked derivative — Allowed as derivative
- Empty script and absent metadata — Block
- Different channels, identical concept — Cross-channel advisory unless policy says otherwise

Test score explanations and ensure every verdict is reproducible.

14.3 Reservation concurrency tests

Simulate multiple independent workers.

Test:

- Two jobs reserve the exact same candidate concurrently.
- Two jobs reserve near-identical candidates concurrently.
- Same job retries the same reservation request.
- One worker crashes after reservation.
- Reservation expires and another job attempts the candidate.
- Stale lease owner attempts to commit.
- Two jobs attempt a different creative for the same channel.
- One reservation releases while another remains active.

Exactly one authorised reservation may succeed for a conflicting creative identity.

14.4 Database fault injection

Simulate: Supabase timeout; HTTP 500; Connection loss after transaction commit; Connection loss before commit; Duplicate event insert; Stale CAS version; Two simultaneous CAS writers; Malformed JSON response; Missing table; Missing column; RLS rejection; Partial transaction failure; Read-after-write disagreement.

A timeout after an unknown transaction outcome must trigger idempotent reconciliation, not an unsafe blind retry or assumed failure.

14.5 Lifecycle tests

Test every legal transition and reject illegal transitions.

Examples:

- Candidate cannot become published without generation, approval and publishing controls.
- Failed generation cannot enter committed last-60 history.
- Released reservation cannot later commit without acquiring a valid new reservation.
- Changed asset invalidates dependent approval.
- Duplicate retry cannot generate a duplicate event.
- Published records remain protected from historical deletion.
- A derivative cannot become an independent master accidentally.

14.6 Migration tests

Test: Old schema; Legacy RamTech records; Duplicate legacy entries; Missing timestamps; Corrupt entries; Incomplete fingerprints; Unknown channels; Re-running migration; Mixed old and new entries; Failed migration halfway through; Rollback from a staging snapshot.

14.7 Network isolation

Offline test suite must use mocks/local fixtures only.

Verify zero external calls to: YouTube, Instagram, Publishing routes, Supabase production, Paid AI services, External image/audio generation, Any customer-facing communications.

A read-only repository inspection is permitted. Do not use live accounts for test fixtures.

14.8 Mandatory regression

Preserve and rerun relevant previous tests:

- Phase 1.2 novelty missing-ledger blocking.
- Phase 1.3 shared novelty registry.
- Phase 1.3R novelty fallback blocking.
- RamTech legacy ledger migration tests.
- Generation-job gate tests.
- Posting dry-run and network-zero tests.
- Asset approval fingerprint invalidation.
- Previously applied Batch 1–5 regression coverage where applicable.

A test passing only because the code contains an expected string is not functional proof. Require behavioural tests.

15. Integration and acceptance gates

Phase 3 is not accepted merely because Mercury created files or reported green tests.

Use these gates in order.

- P3-A Audit — Exact current-state inventory and caller graph
- P3-B Fingerprints — Deterministic, versioned features
- P3-C Similarity — Explainable verdicts with labelled fixtures
- P3-D Last-60 — Correct separate histories and derivative handling
- P3-E Reservations — Concurrent duplicate prevention
- P3-F Lifecycle — Correct transitions and recovery
- P3-G Persistence — Atomic durable event and projection writes
- P3-H Migration — Dry-run reconciliation and idempotence
- P3-I Integration — Every actual creative route uses canonical gate
- P3-J Dashboard — Owner-readable evidence and export
- P3-K Safety — Privacy and posting invariants preserved
- P3-L CI — Exact commit SHA has full required CI proof
- P3-M Real-artifact verification — App Approval playback and song MP3 verification retained

15.1 Last-60 acceptance

For each of the three channels independently:

- Commit at least 61 test creatives.
- Confirm the latest 60 are the active comparison window.
- Confirm the oldest is no longer a comparison match solely due to last-60 expiry.
- Confirm historical data remains retained.
- Confirm pending reservations still block conflicts.
- Confirm channel history is not mixed.

15.2 Exact duplicate acceptance

Submit an identical candidate twice. First valid candidate reserves successfully. Second candidate receives a deterministic blocking verdict. No second generation job starts.

15.3 Similarity acceptance

Submit a synonym-rewritten copy with the same hook and story. Confirm the similarity engine identifies overlap. Return a matched creative ID. Return explanation and dimension scores. Do not rely on hardcoded sample answers.

15.4 Persistence acceptance

Simulate concurrent database writers. Verify one transaction loses CAS safely. Verify no event is silently lost. Verify no stale state overwrites current state. Verify restart can recover the authoritative history.

15.5 Real application acceptance

A final proof bundle must demonstrate:

- A genuinely generated new creative is checked.
- The check produces a persisted reservation.
- Real generation completes.
- The output is verified.
- The creative's lifecycle event persists.
- The dashboard shows its actual novelty result.
- A duplicate is blocked.
- The app Approval screen still plays the MP4.
- The song artifact remains actually playable as MP3.

For the previous first reel, previous ACE/Kaggle take and long-song/teaser renderer tests, retain their historical evidence without claiming that those proofs establish the newly implemented Phase 3.

16. Regression and hard safety invariants

The following must remain unchanged throughout Phase 3.

Posting permission: LOCKED

POSTING_ENABLED=false

The current posting date floor remains 17 December 2026 IST or later.

Even after that date, only Rishabh's final OK plus individual destination approval may permit publishing.

Publishing network calls: Zero calls in Phase 3 tests.

Owner approval: Every destination separately approved.

Paid service fallback: Prohibited.

Secrets: Never request, display or expose.

Additional regression conditions:

- Madhav's keys and accounts remain untouched.
- Channel-specific account credentials remain separate.
- YouTube and Instagram must continue using their established official posting paths only.
- No fabricated post IDs, comments, engagement numbers or successful upload states.
- No automatic publishing or scheduling as a side effect of a novelty reservation.
- No weakening of RamTech privacy controls.
- No relaxation of posting dates or approvals.
- Existing manual final approvals remain mandatory.

17. Required operational deliverables and file discipline

Mercury must submit a complete implementation bundle, not just a Python module.

Suggested logical structure:

docs/
  PHASE3_CURRENT_STATE_AUDIT.md
  PHASE3_ARCHITECTURE.md
  PHASE3_MIGRATION_PLAN.md
  PHASE3_ACCEPTANCE_REPORT.md
  PHASE3_ROLLBACK_PLAN.md

pipeline/
  novelty_registry.py
  novelty_fingerprints.py          [proposed]
  novelty_similarity.py            [proposed]
  novelty_lifecycle.py              [proposed]
  novelty_persistence.py            [proposed]
  novelty_migration.py               [proposed]
  tests/
    test_novelty_fingerprints.py
    test_novelty_similarity.py
    test_novelty_last60.py
    test_novelty_reservations.py
    test_novelty_lifecycle.py
    test_novelty_persistence.py
    test_novelty_cas.py
    test_novelty_migration.py
    test_novelty_privacy.py
    test_novelty_integration.py
    test_novelty_fault_injection.py

schema.sql                           [only if migration required]
app.js                                [if dashboard integration required]
deploy/app.js                         [if corresponding app change required]

This is a proposed structure, not a verified directory inventory. Use the existing project conventions and avoid unnecessary new modules.

Implementation quality

Every changed file must be accompanied by: Purpose; Why it changed; Callers affected; Compatibility impact; Test coverage; Failure handling; Security implications; Rollback method.

Do not copy a replacement implementation into multiple locations without a reliable source-of-truth mechanism.

Do not perform giant unreviewable replacement scripts. Review the diff in manageable, logically separated groups.

Do not silently change the public application behaviour simply to satisfy a test.

18. Rollback strategy

Create rollback before considering the implementation complete.

Stage A — application rollback

Keep the earlier working application behaviour recoverable.

A feature flag may disable the new similarity engine, but must not disable existing exact duplicate protection.

When the new ledger service is unavailable: Do not claim novelty clearance. Return NOVELTY_CHECK_BLOCKED. Pause creative generation. Keep existing approved media and owner approval records intact.

Stage B — migration rollback

Before migration, preserve a verified snapshot containing: Previous ledger state; Legacy RamTech state; Relevant schema version; Migration identifiers; Record counts; Current main SHA; Timestamp.

Do not delete the old records during rollout.

If migration reconciliation fails, retain the previous authoritative snapshot and block activation of the new registry.

Stage C — database rollback

Use additive migrations wherever possible.

Do not drop existing columns/tables or remove historical records as part of the initial Phase 3 rollout.

If the new schema fails, stop writes to the new projection, preserve the event data and restore a consistent state from the verified snapshot or transaction history.

Stage D — application and dashboard rollback

If dashboard rendering fails, the generation gate must remain on the server side.

A broken dashboard must not cause automatic novelty clearance.

Stage E — rollback acceptance

Test: New service unavailable; New schema unavailable; Projection corrupted; Old app deployed against the new schema; New app deployed against legacy state; Migration interrupted; Database restored from snapshot.

Every case must produce a visible blocked/hold condition rather than silent success.

19. DO NOT TOUCH / NEVER DO

These are non-negotiable boundaries for Mercury.

- Git — Push, merge, rebase main, force-push or rewrite production history
- Deployment — Cloudflare Pages deploy or production release
- Publishing — YouTube upload, Instagram upload, post or comment reply
- Scheduling — Enable or execute a real post schedule
- Secrets — Ask for, print, copy or commit secrets
- Accounts — Modify Madhav's keys, accounts or credentials
- Billing — Introduce paid APIs, trials requiring a card or paid fallback
- Database — Destructive migration, unapproved production migration or data deletion
- Approval — Bypass owner or destination-specific approval
- Posting lock — Change POSTING_ENABLED=false or weaken the date floor
- Creative history — Reset, silently truncate or fabricate novelty history
- Privacy — Store unmasked sensitive RamTech customer data
- Tests — Use production accounts or real publishing calls

19.1 Roles

Mercury: Audit, implement, test, document and produce evidence.

Muse: Independently inspect Mercury's output, verify changes and apply approved batches through the VM workflow.

Rishabh: Retains ownership of approvals, migration authorization, posting permissions and final operational decisions.

Neither Mercury's implementation completion nor Muse's application of files means the system is accepted.

19.2 No premature Phase unlock

Phase 3 may be considered implementation-complete only after all required gates pass.

It does not automatically unlock Phase 2 analytics runtime, Phase 3 production runtime, nightly autonomous execution or publishing.

Exact-SHA CI evidence remains mandatory. The previous Phase 1.3R acceptance concern remains separate and must not be silently relabelled as passed.

20. Mercury final report format

Mercury must return one consolidated report in the following format.

PHASE 3 — FINAL IMPLEMENTATION REPORT

A. Baseline

Starting main SHA:  
Final implementation SHA:  
Branch:  
Files changed:  
New files:  
Migrations prepared:  
Current repository status:

B. Audit findings

Verified existing architecture:  
Confirmed gaps:  
NOT VERIFIED items:  
Existing compatibility dependencies:

C. Implementation

Canonical registry:  
Fingerprint engine:  
Similarity engine:  
Last-60 history:  
Lifecycle:  
Reservations:  
CAS:  
Persistence:  
Migration:  
Dashboard:  
Channel-specific integration:

D. Test evidence

Total tests:  
Passed:  
Failed:  
Skipped:  
Fault injection:  
Offline/network-zero proof:  
Concurrency proof:  
Migration proof:  
Regression proof:

E. Real-artifact proof

Candidate creation:  
Reservation persistence:  
Generation:  
Actual MP4:  
Approval screen playback:  
Actual song MP3 playback:  
Duplicate rejection:  
Evidence references:

F. Security and guardrails

Secrets exposure: NONE / ISSUE  
RamTech privacy: PASS / FAIL  
Posting locks: PASS / FAIL  
Owner approvals: PASS / FAIL  
Paid fallback: NONE / ISSUE  
External network activity: VERIFIED ZERO / NOT VERIFIED

G. CI

Exact SHA:  
Workflow IDs:  
Jobs:  
Artifacts:  
Status checks:  
Missing evidence:

H. Rollback

Snapshot reference:  
Procedure:  
Tested:  
Recovery result:

I. Final verdict

ACCEPTED / NOT ACCEPTED / PARTIAL  
Failed gates:  
Remaining blockers:  
Next required owner decision:

Every claim must point to an actual file, test, run, artifact or reproducible result.

A test summary without exact commit identity is not sufficient.

A green test report without application playback proof is not sufficient for actual media acceptance.

A similarity result based solely on hardcoded examples is not sufficient.

A local in-memory ledger is not sufficient as authoritative persistence.

A draft migration is not a completed migration.

21. Execution order — mandatory

Mercury must execute this assignment in the following order, without repeatedly stopping for approval on ordinary engineering decisions.

1. Baseline audit and call graph — Audit report
2. Data model and migration design — Architecture/schema proposal
3. Fingerprints and canonicalization — Deterministic engine
4. Similarity and explainability — Verdict engine
5. Last-60 canonical registry — Independent channel histories
6. Lifecycle and reservations — Atomic reservation system
7. Supabase persistence and CAS — Durable authoritative ledger
8. Legacy backfill — Dry-run reconciliation
9. Generation and RamTech integration — Single canonical gate
10. Dashboard and reports — Owner-visible novelty section
11. Fault injection and regression — Complete offline test evidence
12. Acceptance and rollback — Final evidence bundle

If a real architectural blocker appears, Mercury must document its evidence and propose the smallest safe alternative. It must not pretend the gate passed.

Final acceptance decision

My acceptance conditions are:

- One authoritative novelty ledger.
- Three independent last-60 histories.
- Explainable exact and near-duplicate detection.
- Atomic lifecycle reservations.
- CAS-protected durable persistence.
- Full historical migration accounting.
- All actual generation routes connected.
- Dashboard with meaningful explanations.
- Privacy and operational safety preserved.
- Offline fault-injection suite passed.
- Exact-SHA CI proof available.
- Genuine media playback retained.

Current status: PHASE 3 IMPLEMENTATION NOT YET VERIFIED.

The current repository inspection establishes the baseline and existing architecture, not completion of this assignment. No files have been modified, no database migration has been executed, and no production operation has been performed.

Mercury must treat this as one complete bulk assignment. No repeated CONTINUE handoffs.

[PHASE3 BULK COMPLETE]
