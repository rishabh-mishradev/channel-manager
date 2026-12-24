# Mercury Phase 3 Bulk 1 — 15 Dec 2026 (DRAFT, NOT APPLIED)
Source assignment: docs/CHATGPT-PHASE3-BULK-15DEC.md (ChatGPT Think chat 6b20d825-9598-83ec-92eb-86f80bda7a6b, [PHASE3 BULK COMPLETE]).
Scope: baseline audit/call graph, data model/migration design, fingerprints/canonicalization, similarity/explainability, last-60 registry. No pipeline apply (apply batch 5 parallel), no posting/deploy/push/social/secrets/production migration. Posting locks band; nothing before 17 Dec 2026 IST + Rishabh final OK.

## Muse verification (separate from Mercury output)
- Mercury rounds: round1 truncated (length, 1738 chars); round2 complete draft but SyntaxError + Hindi combining-mark bug + empty-fingerprint/missing-dim/derivative flaws; round3 corrected files, 43 tests 9 fail+1 error; round4 truncated; round5 patch incomplete (OR primary not fixed).
- Muse splice fixes in isolated /tmp/phase3test3 only: zero-width->space, registry primary OR, empty-ledger append bug (state.get(...) or []), visual/audio NOT_AVAILABLE dict shape, derivative record ok semantics, 2 test expectation fixes.
- Isolated tests: 43/43 PASS (fingerprints+similarity+registry). Independent probes 8/8 PASS: empty blocked, record, repeat blocked, channel separate, malformed blocked, Hindi कहानी नहीं intact, channel_manifest record, p0_amal repeat blocked.
- NOT apply-ready as Phase 3: reservations stub fail-closed only; Supabase CAS/dedicated tables/migration dry-run not implemented; novelty_events state key not wired into app.js/supabase_sync normalization; registry does not store canon text so token-Jaccard near-duplicate path is NO_TEXT in real gate; legacy projection still trims at 2000 (canonical events design only); RamTech demo/cta primary handling partial; candidate_id stored in ledger entry; audit nightly/asset/app-diff corrections below supersede Mercury NOT VERIFIED claims.
- Verified audit corrections: nightly_run upserts + on_status + persist=client.upsert; asset_registry sha256- full hash, same sha diff job/channel blocked; app.js == deploy/app.js (diff -q clean); generation_jobs RamTech ledger_record unconditional on done, exceptions swallowed; channel_manifest novelty_record malformed delegate -> ok True fail-open.
- Next slice: lifecycle/reservations + Supabase persistence/CAS + legacy backfill dry-run, after apply batch 5 lands and canon-text storage + state normalization decided. Then generation/RamTech integration, dashboard, fault injection, acceptance/rollback.

---

## Mercury audit/architecture/migration design (round2, with corrections above)

# PHASE3_CURRENT_STATE_AUDIT.md

## Audit metadata

- Audit timestamp: 2026-12-15 (VM snapshot)
- ChatGPT baseline: `1896f9902602930a19cdef396c4ebeb4d7dea708` (main)
- **ACTUAL VM code differs from baseline**: later apply batches 1–5 are present in VM copy but not yet pushed to GitHub main.

---

## Baseline differences: ChatGPT `1896f990` vs ACTUAL VM code

| Area | ChatGPT baseline (declared) | ACTUAL VM code (verified) | Label |
|---|---|---|---|
| `pipeline/novelty_registry.py` | `_canon`, `_sig`, `candidate`, `gate`, `record` exist | Present. `_canon` NFKC+lower+`[^\w]`→space; `_sig` SHA-256 hexdigest `[:16]`; `record` `del led[:-2000]` | VERIFIED |
| `pipeline/channel_manifest.py` | novelty wrappers exist | `_novelty()`, `novelty_gate()`, `novelty_record()` present. Wrapper coerces non-str inputs (`str(x)`), returns `{"ok": True}` on malformed delegate `record` result; on `gate` malformed result returns blocked | VERIFIED + FAIL (malformed delegate swallowing) |
| `pipeline/p0_amal.py` | novelty wrappers exist | `novelty_check`, `novelty_record` present; `_require_str` strict; `sig` type-tagged length-prefixed SHA-256 `[:16]` | VERIFIED |
| `pipeline/ramtech_p0.py` | separate RamTech ledger helpers | `_ledger`, `_sig_legacy`, `_sig`, `ledger_check`, `ledger_record`, `gate`, `weekly_seed` present. `_ledger` merges old `ramtechLedger` into `noveltyLedger` then pops it; also `del led[:-2000]` | VERIFIED |
| `pipeline/generation_jobs.py` | candidate novelty gate + post-generation record | Gate before generation via `_cm.novelty_gate`; post-generation `p0_amal.novelty_record` in `try/except Exception: pass`; RamTech `ledger_record` separately in same swallowed `except` | VERIFIED |
| `pipeline/supabase_sync.py` | app_state JSON persistence | `SupabaseState.fetch/upsert/upsert_generation_job` present; upsert `resolution=merge-duplicates`; `pick_state_row`; no explicit novelty-specific persistence beyond whole-state upsert | VERIFIED (design gap) |
| `app.js` / `deploy/app.js` | noveltyLedger state default/normalize | Both lines 106/269 (per prompt grep) are noveltyLedger state default/normalize only; no dedicated novelty UI route/component in state file | VERIFIED |
| `schema.sql` | existing tables | `app_state`, `generation_jobs`, `asset_registry` only. **No dedicated novelty ledger table** | VERIFIED FAIL |
| `pipeline/tests/` | existing regression tests | Expected to exist in VM; listed in prompt as existing novelty regression + Phase 1.3R closure tests | NOT VERIFIED (exact test files not supplied; must run offline) |
| `pipeline/nightly_run.py` | job scheduling/retry/reservation | Not supplied in prompt. Would be call site for record/gate; NOT VERIFIED from supplied artifacts. Flag: must inspect. | NOT VERIFIED |
| `pipeline/asset_registry.py` | asset identity/job IDs | Not supplied. `asset_registry` table exists in schema.sql with checks. | NOT VERIFIED |
| `index.html` / `styles.css` | dashboard | Not supplied. No novelty table mention in prompt. | NOT VERIFIED |

**Source-of-truth note**: VM copy is ahead of ChatGPT baseline by applied batches 1–5. All code below is written against **VM actual code** (supplied). Where a function/file referenced by the ChatGPT assignment does not exist in VM, it is reported as NOT VERIFIED.

---

## Exact files/functions inspected (VM actual)

| File | Functions inspected | Verified facts |
|---|---|---|
| `pipeline/novelty_registry.py` | `_canon`, `_sig`, `candidate`, `_bad_ledger`, `gate`, `record` | All present; truncation at 16 hex; last-60 via `[-COOLDOWN:]` on channel-filtered list |
| `pipeline/channel_manifest.py` | `_novelty`, `novelty_gate`, `novelty_record`, `MANIFEST`, `CHANNELS` | `CHANNELS = ("snap","editing","ramtech")`; wrapper coerces non-str; malformed record result → `{"ok": True}` FAIL |
| `pipeline/p0_amal.py` | `novelty_check`, `novelty_record`, `isolated_rows`, `sig`, `song_outputs`, `visual_allowed`, `schedule_of` | Strict `_require_str`; legacy-safe wrapper |
| `pipeline/ramtech_p0.py` | `_norm`, `_canon`, `_flatten`, `_nonempty_str_list`, `strip_72_claim`, `privacy_scan`, `mask_text`, `gate`, `_norm_sig`, `_sig_legacy`, `_sig`, `_ledger`, `ledger_check`, `ledger_record`, `weekly_seed`, `approval_fingerprint`, `approval_valid` | All present; `del led[:-2000]`; merge/pop old `ramtechLedger`; per-channel last-60 via `_ledger` filter |
| `pipeline/supabase_sync.py` | `SupabaseState`, `fetch`, `upsert`, `upsert_generation_job`, `_get_rows`, `_resolve_row`, `pick_state_row` | Whole-state JSON blob persistence; `merge-duplicates`; no novelty-specific table sync path |
| `pipeline/generation_jobs.py` | inner gate/record excerpts | Pre-gen `novelty_gate`; post-gen `p0_amal.novelty_record`; RamTech `ledger_record`; both inside swallowed `except Exception: pass` |
| `schema.sql` | full file | Tables: `app_state`, `generation_jobs`, `asset_registry`; RLS + service_role grants; **no novelty_events** |
| `app.js` / `deploy/app.js` | (grep only) | `noveltyLedger` default/normalize lines 106/269; no separate novelty API/component visible in supplied subset |

---

## Entry points / valid paths

| # | Entry point | Call graph | Verified path |
|---|---|---|---|
| 1 | `generation_jobs` nightly → `novelty_gate` | `channel_manifest.novelty_gate` → `novelty_registry.gate` | VERIFIED (pre-generation gate) |
| 2 | post-generation → `novelty_record` | `p0_amal.novelty_record` → `channel_manifest.novelty_record` → `novelty_registry.record` | VERIFIED (inside swallowed try/except) |
| 3 | RamTech post-generation → `ledger_record` | `ramtech_p0.ledger_record` → `ledger_check` → `_ledger` | VERIFIED (separate implementation, overlapping) |
| 4 | RamTech seeds → `weekly_seed` | `ledger_check` before insert | VERIFIED |
| 5 | UI display | `app.js` noveltyLedger default/normalize only; no dedicated dashboard table | NOT VERIFIED (no UI route found in supplied subset) |
| 6 | Asset persistence | `asset_registry` table via `schema.sql`; code call sites NOT VERIFIED | NOT VERIFIED |

---

## Reservation/record/persistence paths

| Path | What really happens | Label |
|---|---|---|
| `record()` | in-memory `state["noveltyLedger"]` append; `del led[:-2000]`; returns `r` dict | VERIFIED |
| state persistence | `SupabaseState.upsert(state)` whole-JSON `merge-duplicates`; no atomicity at row level for concurrent nightly | VERIFIED |
| Truncation | hard `del led[:-2000]` in both `novelty_registry.record` and `ramtech_p0.ledger_record` | VERIFIED FAIL (destroys audit history) |
| Reservation | **none exists** — no `reservation_id`, no atomic CAS consume | VERIFIED FAIL |
| RamTech ledger merge | `_ledger` merges `ramtechLedger` → `noveltyLedger` and pops old key; `e not in led` dict equality | VERIFIED (side effect: old key removed) |
| Approval | `approval_fingerprint`/`approval_valid` delegate to `channel_manifest`; not part of novelty ledger | VERIFIED (separate) |

---

## Missing integrations / design gaps

| Gap | Evidence | Label |
|---|---|---|
| No dedicated `novelty_events` table in schema.sql | only `app_state`, `generation_jobs`, `asset_registry` | VERIFIED FAIL |
| No stable persistent ordering for last-60 | list position in JSON; `[-COOLDOWN:]` after channel filter | VERIFIED FAIL |
| No versioned fingerprints | `_canon` unversioned; no `fingerprint_schema_version`/`normalizer_version` in entries | VERIFIED FAIL |
| No similarity/explainability | exact 16-hex signature match only | VERIFIED FAIL |
| Missing-dimension semantics | `candidate` drops empty fields; gate only checks present `_sig`; **absent ≠ unique** (silent) | VERIFIED FAIL (violates NOT_AVAILABLE requirement) |
| Malformed wrapper swallowing | `channel_manifest.novelty_record` returns `{"ok": True}` if delegate result not dict; `novelty_gate` blocks on non-dict | FAIL (novelty_record) |
| Cross-channel advisory | none | VERIFIED FAIL |
| UI/audit dashboard | none found in supplied app.js subset | NOT VERIFIED |
| `nightly_run.py`/`asset_registry.py` | not supplied in VM prompt; must audit before integration | NOT VERIFIED |

---

## Existing tests compatibility (expected impact)

| Existing behavior | Will break? | Mitigation |
|---|---|---|
| `gate`/`record` return `ok`, `status`, `wajah`, `sig` | No — keep same keys in facing dict; add new explainable keys | additive only |
| `candidate()` returns `{script_sig,...}` 16-hex | Yes if fall fall back to old `_sig` | versioned legacy `fp-legacy-v0`; keep 16-hex only for legacy compatibility/state entries |
| `record()` `del led[:-2000]` | tests that expect truncation may break if we stop trimming | keep `noveltyLedger` trimmed at 2000 for state projection compatibility; full history moves to append-only `novelty_events` (separate table in next bulk) |
| `ramtech_p0._ledger` pop `ramtechLedger` | tests calling `ledger_check` after `ramtechLedger` exists still pass (merge still happens in facade) | preserve merge behavior in replacement |
| `channel_manifest.novelty_record` malformed-delegate `{"ok": True}` | test asserting `ok=True` on malformed delegate may exist; new code returns blocked | document behavior change |
| 16-hex sig `duplicate` detection | after migration, new candidates use full 64-hex; old entries still 16-hex | legacy compare via `fp-legacy-v0` map |
| `p0_amal.novelty_record` signature with `job_id` keyword | unchanged | keep wrapper exact same signature |

---

## Risks (evidence-backed)

1. **History destruction**: `del led[:-2000]` in two places deletes audit trail. Must not carry into canonical ledger. (VERIFIED)
2. **Unversioned normalization**: newer normalization could silently reinterpret old entries. (VERIFIED)
3. **No atomic reservation**: two concurrent jobs can pass gate on same in-memory list before either records; `merge-duplicates` upsert overwrites one. (DESIGN PROPOSAL: reservation CAS next bulk)
4. **Wrapper swallows malformed record**: `novelty_record` returns `ok=True` on malformed delegate result — violates fail-closed. (FAIL)
5. **RamTech dual ledger overlap**: `ledger_record` appends to same `noveltyLedger` with `topic_sig/hook_sig/demo_sig/cta_sig`; general `record` only checks `script_sig/visual_sig/audio_sig/hook_sig`, so general gate would miss RamTech topic repeats and vice versa. (VERIFIED FAIL: no canonical authority)
6. **Missing dimensional semantics**: `candidate` drops missing fields; gate only checks present keys → a candidate with empty audio passes even if audio reuse exists in history (because missing dimension is silently treated as no match). Violates NOT_AVAILABLE requirement. (VERIFIED FAIL)
7. **No cross-channel visibility**: only per-channel filter in `gate`/`_ledger`; no advisory. (VERIFIED)
8. **`_canon` `[^\w]+` → space**: strips Devanagari? No — `\w` in Python 3 unicode mode includes Devanagari letters and digits; strips punctuation only. Keeps `नहीं` and `maat` as `\w`? Hindi letters are `\w`; combining marks are not `\w` (they are `\W`? No: `\w` = alphanumeric + underscore; combining marks `\u093E` are Mn, not alphanumeric → would be destroyed). Actually Devanagari vowel sign `ा` is Mn; `\w` does not match it, so it becomes a separator → `कहानी` → `कह न` (split). **This is a real bug** in `_canon` for Hindi/Devanagari. (VERIFIED FAIL)

---

# PHASE3_ARCHITECTURE.md

## 1. Creative identity (canonical authority)

- `creative_id`: immutable UUID **v4** (stdlib `uuid.uuid4()`).
- `channel`: `snap` | `editing` | `ramtech`.
- `master_id`: UUID of original master (derivative points here).
- `job_id`: generation job reference (nullable for idea-only).
- `creative_type`: `reel` | `short` | `song` | `teaser` | `long_song` | `tutorial` | `demo` | `shayari` | `comedy` | etc. (validated set per channel in policy).
- `topic`: main subject.
- Fingerprint fields: `script_fingerprint`, `hook_fingerprint`, `visual_fingerprint`, `audio_fingerprint`, `structure_fingerprint`, `metadata_fingerprint` — each `null` or `{version, value}` object (not bare string) to preserve versioning.
- `created_at` UTC; `created_by` optional; `status` lifecycle state; `schema_version`.

Derivatives: teaser/short copies point to master via `master_id`, never counted as independent ideas.

## 2. Append-only event ledger (logical model)

**`novelty_events`** (logical; draft schema additive, no production migration in this bulk):

```
event_id UUID PK
creative_id UUID NOT NULL
channel text NOT NULL CHECK (channel in ('snap','editing','ramtech'))
event_type text NOT NULL CHECK (event_type in (...allowed...))
event_version int NOT NULL DEFAULT 1
job_id text NULL
reservation_id UUID NULL
candidate_fingerprint jsonb NOT NULL  -- {script_fp:{...}}
prior_event_id UUID NULL             -- strict append chain
reason_code text NULL
reason_detail text NULL
actor_type text NOT NULL DEFAULT 'system'
actor_id text NULL
created_at timestamptz NOT NULL DEFAULT now()
payload_version int NOT NULL DEFAULT 1
```

Allowed `event_type`s (fixed set, additive):
`CANDIDATE_CREATED, NOVELTY_CHECKED, NOVELTY_RESERVED, GENERATION_STARTED, GENERATION_SUCCEEDED, GENERATION_FAILED, RESERVATION_RELEASED, RESERVATION_EXPIRED, OWNER_APPROVED, OWNER_REJECTED, ASSET_CHANGED, PUBLISHED, ARCHIVED, MIGRATION_IMPORTED, MIGRATION_CONFLICT`.

Never edit historical event; append compensating event.

## 3. Projection / reservations

- `novelty_creatives` (projection): one row per creative master, indexed by `channel` + `created_at`; reconstructable from `novelty_events`; explicit reconciliation: on each event write, projection is updated in same transaction (next bulk with DB). 
- `novelty_reservations` (logical, next bulk): holds pending reservation with timeout; compared separately from last-60; CAS consume on `reservation_id`; fail-closed if unavailable.
- This bulk implements **in-memory state projection** compatible with current `noveltyLedger`; persistence/CAS/lifecycle reservations are **NOT DONE** here (reserved for next bulk).

## 4. Anti-divergence

- State projection is derived from event list appended in-memory. 
- No silent edits: any change = append new event `ASSET_CHANGED`/`MIGRATION_IMPORTED` etc.
- Last-60 comparison window uses **stable persisted sequence number** `seq` assigned per event (monotonic integer) — not array position; array position may shift after merge/trim, so `seq` is mandatory.

## 5. Last-60 policy

- Per channel: `snap`, `editing`, `ramtech` each have own 60-entry window.
- A creative enters when `GENERATION_SUCCEEDED` with verified real output; stays retained through approval and publication.
- Failed generation does not consume slot.
- Pending reservations compared separately (not in last-60).
- Published/approved masters never drop out of history even if outside window (full event history retained).
- Derivative (`master_id` set) never occupies a slot.

## 6. Novelty check semantics

- Verdicts: `EXACT_DUPLICATE`, `NEAR_DUPLICATE`, `STRUCTURAL_DUPLICATE`, `VISUAL_REUSE`, `AUDIO_REUSE`, `TOPIC_OVERLAP`, `DISTINCT`, `INSUFFICIENT_DATA`, `NOVELTY_CHECK_BLOCKED`.
- Hard rules override weighted score.
- Missing dimension = `NOT_AVAILABLE`, never automatically DISTINCT.
- Cross-channel similarity advisory-only (not blocking) unless owner approves policy.

---

# PHASE3_MIGRATION_PLAN.md

## 1. Non-destructive migration

- Current `noveltyLedger` entries (16-hex sigs) are kept as-is in state JSON for compatibility.
- New canonical fingerprint version `fp-v1` uses full 64-hex SHA-256.
- Dry-run reconciliation: for each existing ledger entry, compute legacy 16-hex sig from stored fields (using `_sig_legacy` + `_sig` old paths) and map to new `fingerprint_version` label; if new canon produces same content, migration can import as `MIGRATION_IMPORTED` event; if conflict, append `MIGRATION_CONFLICT` event and keep old entry visible.
- No destructive `del led[:-2000]` in canonical history. State projection still may keep bounded compatibility copy (explained below).

## 2. Additive schema.sql draft (NO production migration)

Draft SQL (additive only; not to be run now):

```sql
-- PHASE 3 DRAFT — NOT FOR PRODUCTION. Run in Supabase SQL editor only
-- after Rishabh + per-destination approval. Additive; no drop of legacy.

create table if not exists public.novelty_events (
  event_id uuid primary key default gen_random_uuid(),
  creative_id uuid not null,
  channel text not null check (channel in ('snap','editing','ramtech')),
  event_type text not null check (event_type in (
    'CANDIDATE_CREATED','NOVELTY_CHECKED','NOVELTY_RESERVED',
    'GENERATION_STARTED','GENERATION_SUCCEEDED','GENERATION_FAILED',
    'RESERVATION_RELEASED','RESERVATION_EXPIRED','OWNER_APPROVED',
    'OWNER_REJECTED','ASSET_CHANGED','PUBLISHED','ARCHIVED',
    'MIGRATION_IMPORTED','MIGRATION_CONFLICT')),
  event_version int not null default 1,
  job_id text,
  reservation_id uuid,
  candidate_fingerprint jsonb not null,
  prior_event_id uuid,
  reason_code text,
  reason_detail text,
  actor_type text not null default 'system',
  actor_id text,
  created_at timestamptz not null default now(),
  payload_version int not null default 1
);
create index if not exists novelty_events_channel_seq_idx
  on public.novelty_events (channel, created_at);

create table if not exists public.novelty_creatives (
  creative_id uuid primary key,
  channel text not null check (channel in ('snap','editing','ramtech')),
  master_id uuid,
  job_id text,
  creative_type text not null,
  topic text not null default '',
  script_fingerprint jsonb,
  hook_fingerprint jsonb,
  visual_fingerprint jsonb,
  audio_fingerprint jsonb,
  structure_fingerprint jsonb,
  metadata_fingerprint jsonb,
  created_at timestamptz not null default now(),
  status text not null default 'draft',
  schema_version int not null default 1
);
create index if not exists novelty_creatives_channel_created_idx
  on public.novelty_creatives (channel, created_at);

create table if not exists public.novelty_reservations (
  reservation_id uuid primary key default gen_random_uuid(),
  creative_id uuid not null,
  channel text not null check (channel in ('snap','editing','ramtech')),
  status text not null default 'pending'
    check (status in ('pending','held','released','expired','committed')),
  created_at timestamptz not null default now(),
  expires_at timestamptz,
  job_id text
);

alter table public.novelty_events enable row level security;
alter table public.novelty_creatives enable row level security;
alter table public.novelty_reservations enable row level security;

grant select, insert on public.novelty_events to authenticated, service_role;
grant select, insert on public.novelty_creatives to authenticated, service_role;
grant select, insert, update on public.novelty_reservations to authenticated, service_role;
revoke update, delete on public.novelty_events from authenticated, service_role;
revoke update, delete on public.novelty_creatives from authenticated, service_role;
revoke delete on public.novelty_reservations from authenticated, service_role;

create policy "own novelty events select" on public.novelty_events
  for select to authenticated using (true);
create policy "own novelty events insert" on public.novelty_events
  for insert to authenticated with check (true);
-- Note: RLS uses true because nightly uses service_role (bypass) and
-- owner-only would prevent nightly reads; refine in next bulk.
```

## 3. State projection compatibility

- `state["noveltyLedger"]` remains as current in-memory JSON array for backwards compatibility with existing gate/record tests and UI defaults.
- New `state["novelty_events"]` (list of dicts) is the canonical append-only event list in memory; `state["_novelty_last60"]` is a stable ordered queue per channel (`seq`-based) computed from events.
- `record()` keeps appending to `noveltyLedger` (as legacy) but also appends canonical events. 
- The 2000-trim applies to the legacy compatibility array only, with explicit comment that canonical events never trim.

## 4. Rollback

- Additive schema: safe to drop novel tables without touching legacy `app_state`/`generation_jobs`/`asset_registry`.
- In-memory facade: keep old `novelty_registry` file intact; new facade `novelty_registry_v2` can be swapped in by import name change only after tests pass.
- No destructive history; no change to existing `gate`/`record` return keys.

---


---

## pipeline/novelty_fingerprints.py (corrected draft, isolated-test-pass)

```python
"""Canonical fingerprints for novelty checks.

Versioned deterministic extraction. Stdlib only. No network / no secrets.

Fingerprint versions (this bulk):
- normalizer_version = "norm-v1"
- fingerprint_schema_version = "fp-v1"
- text_similarity_version = "sim-v1"
- visual_fingerprint_version = "fp-v1" (asset hash only when image data available)
- audio_fingerprint_version = "fp-v1"
- legacy 16-hex = "fp-legacy-v0" (computed for old entries)
"""
import hashlib
import re
import unicodedata

NORMALIZER_VERSION = "norm-v1"
FP_SCHEMA_VERSION = "fp-v1"
TEXT_SIMILARITY_VERSION = "sim-v1"
VISUAL_FP_VERSION = "fp-v1"
AUDIO_FP_VERSION = "fp-v1"
LEGACY_FP_VERSION = "fp-legacy-v0"

NOT_AVAILABLE = "NOT_AVAILABLE"

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\ufeff]")
_WS_RE = re.compile(r"\s+")
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_SHA256_RE = re.compile(r"^sha256-[0-9a-f]{64}$")


def _is_keep_char(ch):
    """Keep Unicode letters/marks/numbers plus space/hyphen/apostrophe."""
    if ch in (" ", "-", "'"):
        return True
    return unicodedata.category(ch).startswith(("L", "M", "N"))


def canonicalize_text(text, version=NORMALIZER_VERSION):
    """Versioned canonical text. Hindi-safe: combining marks preserved."""
    if version != NORMALIZER_VERSION:
        raise ValueError(f"unsupported normalizer version: {version}")
    if not isinstance(text, str):
        return ""
    t = unicodedata.normalize("NFKC", text)
    t = _ZERO_WIDTH_RE.sub(" ", t)
    t = t.translate(_DEVANAGARI_DIGITS)
    t = t.casefold()
    t = "".join(ch for ch in t if _is_keep_char(ch))
    t = _WS_RE.sub(" ", t)
    return t.strip()


def _stable_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def exact_fingerprint(canon_text, version=FP_SCHEMA_VERSION):
    if version != FP_SCHEMA_VERSION:
        raise ValueError(f"unsupported fingerprint schema version: {version}")
    return _stable_hash(canon_text)


def legacy_exact_fingerprint(canon_text):
    """16-hex legacy signature (backward compatible with old gate)."""
    return _stable_hash(canon_text)[:16]


def token_shingles(canon_text, n=3):
    tokens = [t for t in canon_text.split() if t]
    if len(tokens) < n:
        n = max(1, len(tokens))
    if n == 0:
        return frozenset()
    return frozenset(
        tuple(tokens[i:i + n]) for i in range(len(tokens) - n + 1)
    )


def minhash_signature(canon_text, num_hashes=64, seed=42):
    """Deterministic MinHash-style signature (SHA-256 based)."""
    shingles = token_shingles(canon_text, n=3)
    if not shingles:
        return tuple([0] * num_hashes)
    sig = []
    for i in range(num_hashes):
        best = None
        for sh in shingles:
            serialized = "\x1f".join(sh)
            h = hashlib.sha256(
                f"{seed}:{i}:".encode("utf-8") + serialized.encode("utf-8")
            ).digest()
            val = int.from_bytes(h[:4], "big")
            if best is None or val < best:
                best = val
        sig.append(best)
    return tuple(sig)


def structural_fingerprint(ordered_segments):
    """Structural fingerprint from ordered narrative/scene pattern."""
    if ordered_segments in (None, []):
        return None
    if not isinstance(ordered_segments, (list, tuple)):
        raise TypeError("ordered_segments must be list/tuple")
    parts = [canonicalize_text(seg) for seg in ordered_segments]
    return {"version": FP_SCHEMA_VERSION,
            "value": exact_fingerprint("\x1f".join(parts))}


def visual_fingerprint(asset_sha=None, frames=None):
    """Visual hash. sha256- + 64 lowercase hex required; empty => NOT_AVAILABLE."""
    if asset_sha is not None:
        if not _SHA256_RE.match(asset_sha if isinstance(asset_sha, str) else ""):
            raise ValueError("asset_sha must be 'sha256-' + 64 lowercase hex")
        return {"version": VISUAL_FP_VERSION, "value": asset_sha}
    if frames is not None:
        if not isinstance(frames, (list, tuple)):
            raise TypeError("frames must be list/tuple of bytes")
        payload = b""
        for f in frames:
            if not isinstance(f, bytes):
                raise TypeError("each frame must be bytes")
            payload += f
        if not payload:
            return {"version": VISUAL_FP_VERSION, "value": NOT_AVAILABLE}
        return {"version": VISUAL_FP_VERSION,
                "value": "sha256-" + hashlib.sha256(payload).hexdigest()}
    return {"version": VISUAL_FP_VERSION, "value": NOT_AVAILABLE}


def audio_fingerprint(audio_bytes=None, audio_sha=None):
    """Audio hash. sha256- + 64 lowercase hex required; empty bytes => NOT_AVAILABLE."""
    if audio_sha is not None:
        if not _SHA256_RE.match(audio_sha if isinstance(audio_sha, str) else ""):
            raise ValueError("audio_sha must be 'sha256-' + 64 lowercase hex")
        return {"version": AUDIO_FP_VERSION, "value": audio_sha}
    if audio_bytes is not None:
        if not isinstance(audio_bytes, bytes):
            raise TypeError("audio_bytes must be bytes or None")
        if not audio_bytes:
            return {"version": AUDIO_FP_VERSION, "value": NOT_AVAILABLE}
        return {"version": AUDIO_FP_VERSION,
                "value": "sha256-" + hashlib.sha256(audio_bytes).hexdigest()}
    return {"version": AUDIO_FP_VERSION, "value": NOT_AVAILABLE}


def metadata_fingerprint(title="", caption="", cta=""):
    parts = [canonicalize_text(x) for x in (title, caption, cta)]
    if not any(parts):
        return {"version": FP_SCHEMA_VERSION, "value": NOT_AVAILABLE}
    return {"version": FP_SCHEMA_VERSION,
            "value": exact_fingerprint("|".join(parts))}


def fingerprint_dimensions(script="", hook="", topic="", structure=None,
                           visual_asset_sha=None, visual_frames=None,
                           audio_bytes=None, audio_sha=None,
                           title="", caption="", cta=""):
    """Produce dimension fingerprints. Empty core/metadata => NOT_AVAILABLE."""
    out = {}
    for name, val in (("script", script), ("hook", hook), ("topic", topic)):
        c = canonicalize_text(val)
        if c:
            out[name + "_fingerprint"] = {
                "version": FP_SCHEMA_VERSION, "value": exact_fingerprint(c),
            }
        else:
            out[name + "_fingerprint"] = {
                "version": FP_SCHEMA_VERSION, "value": NOT_AVAILABLE,
            }
    out["metadata_fingerprint"] = metadata_fingerprint(title, caption, cta)
    out["structure_fingerprint"] = structural_fingerprint(structure)
    out["visual_fingerprint"] = visual_fingerprint(visual_asset_sha, visual_frames)
    out["audio_fingerprint"] = audio_fingerprint(audio_bytes, audio_sha)
    out["normalizer_version"] = NORMALIZER_VERSION
    out["fingerprint_schema_version"] = FP_SCHEMA_VERSION
    out["text_similarity_version"] = TEXT_SIMILARITY_VERSION
    return out

```

---

## pipeline/novelty_similarity.py (corrected draft, isolated-test-pass)

```python
# pipeline/novelty_similarity.py
"""Versioned similarity policy and explainable verdicts.

Hard rules always win; weighted score never overrides an exact duplicate,
derivative linkage, or non-available dimension.

Missing-dimension policy:
- Primary requirements per channel (fail closed if unmet):
    snap/editing   : script OR hook must be present
    ramtech        : topic OR hook must be present
- Non‑primary missing dimensions are recorded NOT_AVAILABLE and contribute 0
  weight; score denominator is fixed (sum of all weights = 1.0).
- Exposes missing_dimensions for diagnostics.
"""

VERDICTS = (
    "EXACT_DUPLICATE", "NEAR_DUPLICATE", "STRUCTURAL_DUPLICATE",
    "VISUAL_REUSE", "AUDIO_REUSE", "TOPIC_OVERLAP",
    "DISTINCT", "INSUFFICIENT_DATA", "NOVELTY_CHECK_BLOCKED",
)

POLICY_VERSION = "novelty-v1"
FP_VERSION_REF = "fp-v1"

WEIGHTS = {
    "script": 0.25,
    "hook": 0.20,
    "topic": 0.15,
    "structure": 0.15,
    "visual": 0.10,
    "audio": 0.10,
    "metadata": 0.05,
}
# sum of WEIGHTS == 1.0 (fixed denominator)

BANDS = {"block": 0.90, "hold": 0.80, "warning": 0.65}

CORE = ("script_fingerprint", "hook_fingerprint", "topic_fingerprint")

# per‑channel primary requirements: each channel must have at least one of
# the listed dimensions available
PRIMARY_BY_CHANNEL = {
    "snap": ("script_fingerprint", "hook_fingerprint"),
    "editing": ("script_fingerprint", "hook_fingerprint"),
    "ramtech": ("topic_fingerprint", "hook_fingerprint"),
}

def _dim_available(fp):
    return (isinstance(fp, dict)
            and isinstance(fp.get("value"), str)
            and fp.get("value")
            and fp["value"] != "NOT_AVAILABLE")

def _is_sha256_hex(s):
    """True if s is a 64‑character hex string (SHA‑256)."""
    return len(s) == 64 and all(c in "0123456789abcdefABCDEF" for c in s)

def dimension_similarity(cand, hist, dim):
    """Returns (score, reason, detail). score None => dimension unavailable."""
    key = dim + "_fingerprint"
    c = cand.get(key)
    h = hist.get(key)
    if not _dim_available(c):
        return None, "NOT_AVAILABLE", "candidate dimension unavailable"
    if not _dim_available(h):
        return None, "NOT_AVAILABLE", "history dimension unavailable"
    if c["value"] == h["value"]:
        return 1.0, "EXACT_MATCH", f"{dim} exact fingerprint match"
    if dim in ("script", "hook", "topic", "structure", "metadata"):
        cc = cand.get(dim + "_canon")
        hc = hist.get(dim + "_canon")
        if not isinstance(cc, str) or not isinstance(hc, str):
            return 0.0, "NO_TEXT", "no canonical text"
        cset = set(cc.split())
        hset = set(hc.split())
        if not cset or not hset:
            return 0.0, "NO_TOKENS", "empty token sets"
        inter = cset & hset
        return len(inter) / len(cset | hset), "TOKEN_JACCARD", f"{dim} token Jaccard"
    return 0.0, "NO_ALG", "no algorithm for dimension"

def _hard_rules(cand, hist):
    """Returns (rule, reason). rule in {block, hold-review, advisory-derivative}."""
    if cand.get("master_id") and hist.get("creative_id") == cand.get("master_id"):
        return "advisory-derivative", "derivative of same master"
    cs, hs = cand.get("script_fingerprint"), hist.get("script_fingerprint")
    if (_dim_available(cs) and _dim_available(hs) and cs["value"] == hs["value"]):
        return "block", "exact script fingerprint match"

    cv, hv = cand.get("visual_fingerprint"), hist.get("visual_fingerprint")
    if (_dim_available(cv) and _dim_available(hv) and cv["value"] == hv["value"]):
        return "block", "exact visual reuse"

    ca, ha = cand.get("audio_fingerprint"), hist.get("audio_fingerprint")
    if _dim_available(ca) and _dim_available(ha) and ca["value"] == ha["value"]:
        cand_kind = cand.get("kind")
        hist_kind = hist.get("kind")
        if cand_kind in ("teaser", "song_teaser") and hist_kind in ("song", "long_song"):
            if cand.get("master_id") == hist.get("creative_id"):
                return "advisory-derivative", "same audio reused for linked teaser"
            return "hold-review", "same audio reused for teaser without master link"
        return "block", "exact audio reuse"

    ch, hh = cand.get("hook_fingerprint"), hist.get("hook_fingerprint")
    if (_dim_available(ch) and _dim_available(hh)
            and ch["value"] == hh["value"]
            and _dim_available(cs) and _dim_available(hs)
            and cs["value"] != hs["value"]):
        return "hold-review", "repeated opening hook"

    cst, hst = cand.get("structure_fingerprint"), hist.get("structure_fingerprint")
    if (_dim_available(cst) and _dim_available(hst)
            and cst["value"] == hst["value"]):
        return "hold-review", "structural duplicate workflow"
    return None, None

def _collect_missing_dimensions(cand):
    """Return list of dimension names that are NOT_AVAILABLE (or missing)."""
    missing = []
    for dim in WEIGHTS:
        fp = cand.get(dim + "_fingerprint")
        if not _dim_available(fp):
            missing.append(dim)
    return missing

def _base_response(cand, hist, channel, policy_version):
    return {
        "candidate_id": cand.get("candidate_id") if isinstance(cand, dict) else None,
        "matched_creative_id": hist.get("creative_id") if isinstance(hist, dict) else None,
        "channel": channel,
        "policy_version": policy_version,
        "fingerprint_version": FP_VERSION_REF,
        "allowed": False,
        "allowed_as_derivative": False,
        "allowed_as_new_master": False,
    }

def novelty_verdict(cand, hist, channel="snap", policy_version=POLICY_VERSION):
    """Explainable verdict vs one historical creative.

    channel determines which primary dimensions are required. For snap/editing
    script OR hook must be present; for ramtech topic OR hook must be present.
    Missing non‑primary dimensions are recorded NOT_AVAILABLE, they do not block.
    """
    if not isinstance(cand, dict) or not isinstance(hist, dict):
        resp = {"verdict": "NOVELTY_CHECK_BLOCKED",
                "reason_code": "NOVELTY_CHECK_BLOCKED",
                "reason_detail": "malformed candidate/history",
                "similarity": None, "dimension_scores": {},
                "missing_dimensions": [], "reasons": ["malformed input"]}
        resp.update(_base_response(cand or {}, hist or {}, channel, policy_version))
        return resp

    # check channel‑specific primary requirements
    primary = PRIMARY_BY_CHANNEL.get(channel, ("script_fingerprint", "hook_fingerprint"))
    present = [dim for dim in primary if _dim_available(cand.get(dim))]
    if not present:
        missing_core = [dim for dim in primary if not _dim_available(cand.get(dim))]
        resp = {"verdict": "INSUFFICIENT_DATA",
                "reason_code": "INSUFFICIENT_DATA",
                "reason_detail": "missing primary dimensions: " + ",".join(missing_core),
                "similarity": None, "dimension_scores": {},
                "missing_dimensions": _collect_missing_dimensions(cand),
                "reasons": ["missing core data — not enough to judge"]}
        resp.update(_base_response(cand, hist, channel, policy_version))
        return resp

    rule, rule_reason = _hard_rules(cand, hist)
    base = _base_response(cand, hist, channel, policy_version)

    if rule == "block":
        verdict = "EXACT_DUPLICATE"
        if "visual" in rule_reason:
            verdict = "VISUAL_REUSE"
        elif "audio" in rule_reason:
            verdict = "AUDIO_REUSE"
        resp = {"verdict": verdict, "reason_code": verdict,
                "reason_detail": rule_reason, "similarity": 1.0,
                "dimension_scores": {},
                "missing_dimensions": _collect_missing_dimensions(cand),
                "reasons": [rule_reason]}
        resp.update(base)
        resp["allowed"] = False
        resp["allowed_as_derivative"] = False
        resp["allowed_as_new_master"] = False
        return resp

    if rule == "advisory-derivative":
        resp = {"verdict": "DISTINCT", "reason_code": "ADVISORY_DERIVATIVE",
                "reason_detail": rule_reason, "similarity": None,
                "dimension_scores": {},
                "missing_dimensions": _collect_missing_dimensions(cand),
                "reasons": [rule_reason],
                "allowed": False, "allowed_as_derivative": True,
                "allowed_as_new_master": False}
        resp.update(base)
        resp["allowed_as_derivative"] = True
        resp["allowed_as_new_master"] = False
        return resp

    scores = {}
    reasons = []
    weighted = 0.0
    for dim, w in WEIGHTS.items():
        sc, how, why = dimension_similarity(cand, hist, dim)
        if sc is None:
            scores[dim] = {"score": None, "status": how, "reason": why}
            continue
        scores[dim] = {"score": round(sc, 2), "status": how, "reason": why}
        weighted += w * sc
        if how == "EXACT_MATCH":
            reasons.append(why)
        elif how == "TOKEN_JACCARD" and sc >= 0.6:
            reasons.append(f"{why} ({sc:.2f})")

    similarity = weighted  # fixed denominator = 1.0

    if rule == "hold-review":
        if "structural" in rule_reason:
            verdict = "STRUCTURAL_DUPLICATE"
        elif "audio" in rule_reason:
            verdict = "AUDIO_REUSE"
        else:
            verdict = "TOPIC_OVERLAP"
        resp = {"verdict": verdict, "reason_code": verdict,
                "reason_detail": rule_reason,
                "similarity": round(similarity, 4),
                "dimension_scores": scores,
                "missing_dimensions": _collect_missing_dimensions(cand),
                "reasons": [rule_reason]}
        resp.update(base)
        resp["allowed"] = False
        resp["allowed_as_derivative"] = False
        resp["allowed_as_new_master"] = False
        return resp

    if similarity >= BANDS["block"] or similarity >= BANDS["hold"]:
        verdict = "NEAR_DUPLICATE"
    elif similarity >= BANDS["warning"]:
        verdict = "TOPIC_OVERLAP" if scores.get("topic", {}).get("score", 0) >= 0.7 \
            else "DISTINCT"
    else:
        verdict = "DISTINCT"

    resp = {"verdict": verdict, "reason_code": verdict,
            "reason_detail": "; ".join(reasons) if reasons else "no strong overlap",
            "similarity": round(similarity, 4),
            "dimension_scores": scores,
            "missing_dimensions": _collect_missing_dimensions(cand),
            "reasons": reasons}
    resp.update(base)
    if verdict in ("DISTINCT", "TOPIC_OVERLAP"):
        resp["allowed"] = True
        resp["allowed_as_new_master"] = True
        resp["allowed_as_derivative"] = False
    else:
        resp["allowed"] = False
        resp["allowed_as_new_master"] = False
        resp["allowed_as_derivative"] = False
    return resp

```

---

## pipeline/novelty_registry.py (corrected draft, isolated-test-pass)

```python
# pipeline/novelty_registry.py
"""Novelty registry — Phase 3 facade.

Preserves old public API (`_canon`, `_sig`, `candidate`, `gate`, `record`)
and adds versioned fingerprints, explainable verdicts, per-channel last-60
with stable seq ordering, fail-closed malformed handling.

Design notes:
- Canonical event history lives in state["novelty_events"] and is append-only;
  it is never trimmed. The legacy state["noveltyLedger"] array remains only
  as a bounded compatibility projection (cap MAX_LEGACY_LEDGER) — canonical
  events retain full history.
- Pending reservations are NOT implemented this bulk: the stub fails closed.
- Legacy 16-hex sig entries still block exact repeats; RamTech topic/demo/cta
  sig entries are tolerated by validation and do not corrupt the general gate.
- Derivatives recorded via `derivative_of` / `master_id` do NOT consume a
   last-60 slot: they are stored in events but not inserted into the ledger.
"""
import re
import uuid
import unicodedata

# try relative imports (package usage) then fallback to top‑level
# (flat pipeline usage)
try:
    from .novelty_fingerprints import (
        canonicalize_text, exact_fingerprint, legacy_exact_fingerprint,
        fingerprint_dimensions, NOT_AVAILABLE, NORMALIZER_VERSION, FP_SCHEMA_VERSION,
    )
    from .novelty_similarity import novelty_verdict, POLICY_VERSION, WEIGHTS
except ImportError:
    from novelty_fingerprints import (
        canonicalize_text, exact_fingerprint, legacy_exact_fingerprint,
        fingerprint_dimensions, NOT_AVAILABLE, NORMALIZER_VERSION, FP_SCHEMA_VERSION,
    )
    from novelty_similarity import novelty_verdict, POLICY_VERSION, WEIGHTS

CHANNELS = ("snap", "editing", "ramtech")
COOLDOWN = 60
MAX_LEGACY_LEDGER = 2000

_SHA256_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")

def _canon_legacy(v):
    """Legacy canonicalizer (kept only for old 16-hex sig computation)."""
    if not isinstance(v, str):
        raise TypeError("novelty input must be str")
    v = unicodedata.normalize("NFKC", v).lower()
    return re.sub(r"[^\w]+", " ", v, flags=re.UNICODE).strip()

def _canon(v):
    """New canonicalize_text (versioned, Hindi-safe)."""
    return canonicalize_text(v)

def _sig(v):
    """Legacy 16-hex signature (old behavior)."""
    return legacy_exact_fingerprint(_canon_legacy(v))

def _sig_v1(v):
    return {"version": FP_SCHEMA_VERSION,
            "value": exact_fingerprint(canonicalize_text(v))}

def _visual_audio_fp(text, kind):
    """Map non‑empty audio/visual text to a fingerprint.

    - 64‑char hex string → asset SHA fingerprint
    - otherwise → deterministic text fingerprint (kind label)
    - empty → NOT_AVAILABLE
    """
    if not text:
        return NOT_AVAILABLE
    if _SHA256_HEX_RE.match(text):
        return {"value": text.lower(), "kind": "asset", "version": FP_SCHEMA_VERSION}
    canon = canonicalize_text(text)
    return {"value": exact_fingerprint(canon), "kind": kind, "version": FP_SCHEMA_VERSION}

def candidate(script="", visual="", audio="", hook="", topic="", structure=None,
              title="", caption="", cta="", kind=""):
    """Candidate fingerprint bag: legacy sigs + full fingerprint dims."""
    for name, val in (("script", script), ("visual", visual),
                      ("audio", audio), ("hook", hook), ("topic", topic),
                      ("title", title), ("caption", caption), ("cta", cta)):
        if not isinstance(val, str):
            raise TypeError(f"{name} must be a string")
    legacy = {}
    for k, v in (("script", script), ("visual", visual), ("audio", audio),
                 ("hook", hook)):
        if _canon_legacy(v):
            legacy[k + "_sig"] = _sig(v)

    # compute standard fingerprints
    fps = fingerprint_dimensions(
        script=script, hook=hook, topic=topic, structure=structure,
        title=title, caption=caption, cta=cta,
    )

    # override visual/audio with kind‑aware mapping
    fps["visual_fingerprint"] = _visual_audio_fp(visual, "visual_text" if visual else None)
    if isinstance(fps["visual_fingerprint"], str): fps["visual_fingerprint"]={"version":FP_SCHEMA_VERSION,"value":fps["visual_fingerprint"]}
    fps["audio_fingerprint"] = _visual_audio_fp(audio, "audio_text" if audio else None)
    if isinstance(fps["audio_fingerprint"], str): fps["audio_fingerprint"]={"version":FP_SCHEMA_VERSION,"value":fps["audio_fingerprint"]}

    # RamTech fallback: if topic missing but demo/cta exists, use them as topic
    if not _dim_available(fps.get("topic_fingerprint")):
        demo_cta = (cta if cta else "") if False else ""  # placeholder
        # actually use cta and caption as topic fallback
        topic_source = topic or cta or caption or ""
        if topic_source:
            fps["topic_fingerprint"] = {"value": exact_fingerprint(canonicalize_text(topic_source)),
                                          "kind": "topic_fallback",
                                          "version": FP_SCHEMA_VERSION}
    return {**legacy, "_fp": fps, "kind": kind,
            "candidate_id": str(uuid.uuid4())}

def _dim_available(fp):
    return (isinstance(fp, dict)
            and isinstance(fp.get("value"), str)
            and fp.get("value")
            and fp["value"] != "NOT_AVAILABLE")

def _bad_ledger():
    return {
        "ok": False, "status": "blocked",
        "wajah": "NOVELTY_CHECK_BLOCKED — ledger kharab hai",
        "verdict": "NOVELTY_CHECK_BLOCKED", "allowed": False,
        "reason_code": "NOVELTY_CHECK_BLOCKED",
        "policy_version": POLICY_VERSION,
        "fingerprint_version": FP_SCHEMA_VERSION,
    }

def _validate_ledger(state):
    if not isinstance(state, dict) or not isinstance(state.get("noveltyLedger"), list):
        return False, "novelty ledger nahi mila / padha nahi gaya"
    for e in state["noveltyLedger"]:
        if not isinstance(e, dict):
            return False, "ledger entry not dict"
        ch = e.get("channel")
        if not isinstance(ch, str) or ch not in CHANNELS:
            return False, "ledger channel invalid"
        has_sig = False
        for field in ("script", "visual", "audio", "hook", "topic",
                      "demo", "cta"):
            key = field + "_sig"
            if key in e:
                has_sig = True
                if not isinstance(e[key], str):
                    return False, f"{key} not str"
        if not has_sig and "_fp" not in e:
            return False, "no sig/fp"
    return True, ""

def _last60(state, channel):
    """Return last COOLDOWN entries for channel with chronological order.

    Entries without a sequence number are legacy — they are placed before any
    entries that have a seq, preserving original array order.
    """
    led = state.get("noveltyLedger") or []
    indexed = []
    for i, e in enumerate(led):
        if isinstance(e, dict) and e.get("channel") == channel:
            seq = e.get("seq")
            has_seq = isinstance(seq, int)
            # legacy (no seq) sort first, keep original index
            sort_key = (0 if not has_seq else 1, seq if has_seq else 0, i)
            indexed.append((sort_key, e))
    indexed.sort(key=lambda x: x[0])
    return [e for _, e in indexed][-COOLDOWN:]

def _legacy_match(filled, entry):
    """True if any legacy 16-hex sig equals candidate's legacy sig."""
    for field in ("script", "hook", "visual", "audio"):
        key = field + "_sig"
        cand_sig = filled.get(key)
        if (isinstance(cand_sig, str) and isinstance(entry.get(key), str)
                and cand_sig == entry[key]):
            return True
    return False

def _channel_primary_missing(filled, channel):
    """Return list of missing primary dimensions for channel, or [] if ok."""
    primary_dims = {
        "snap": ("script_fingerprint", "hook_fingerprint"),
        "editing": ("script_fingerprint", "hook_fingerprint"),
        "ramtech": ("topic_fingerprint", "hook_fingerprint"),
    }.get(channel, ("script_fingerprint", "hook_fingerprint"))
    missing = [dim for dim in primary_dims if not _dim_available(filled["_fp"].get(dim))]
    return [] if len(missing) < len(primary_dims) else missing

def gate(state, channel, script="", visual="", audio="", hook="", topic="",
         structure=None, title="", caption="", cta="", kind="",
         master_id="", derivative_of=""):
    """Gate: old ok/status/wajah/sig + explainable verdict keys.

    Extra args:
      master_id    – creative_id of the original this is a derivative of
      derivative_of – alias for master_id (kept for clarity)
    """
    if not isinstance(channel, str) or channel not in CHANNELS:
        return {"ok": False, "status": "blocked", "wajah": "channel galat",
                "verdict": "NOVELTY_CHECK_BLOCKED", "allowed": False,
                "policy_version": POLICY_VERSION,
                "fingerprint_version": FP_SCHEMA_VERSION}
    # merge derivative_of into master_id if both given
    if derivative_of and not master_id:
        master_id = derivative_of
    try:
        filled = candidate(script, visual, audio, hook, topic, structure,
                           title, caption, cta, kind)
    except TypeError as exc:
        return {"ok": False, "status": "blocked",
                "wajah": f"NOVELTY_CHECK_BLOCKED — invalid input: {exc}",
                "verdict": "NOVELTY_CHECK_BLOCKED", "allowed": False,
                "policy_version": POLICY_VERSION,
                "fingerprint_version": FP_SCHEMA_VERSION}

    # check primary requirement for channel (fail closed)
    primary_missing = _channel_primary_missing(filled, channel)
    if primary_missing:
        return {
            "ok": False, "status": "insufficient_data",
            "wajah": "missing primary dimensions: " + ",".join(primary_missing),
            "verdict": "INSUFFICIENT_DATA", "allowed": False,
            "allowed_as_derivative": False, "allowed_as_new_master": False,
            "reason_code": "INSUFFICIENT_DATA",
            "reason_detail": "missing primary dimensions",
            "candidate_id": filled["candidate_id"],
            "matched_creative_id": None,
            "dimension_scores": {},
            "missing_dimensions": [d for d in WEIGHTS if not _dim_available(filled["_fp"].get(d + "_fingerprint"))],
            "policy_version": POLICY_VERSION,
            "fingerprint_version": FP_SCHEMA_VERSION,
        }

    ok, err = _validate_ledger(state)
    if not ok:
        return _bad_ledger()

    best = None
    for e in _last60(state, channel):
        hist_fp = e.get("_fp")
        if not hist_fp:
            if _legacy_match(filled, e):
                best = {
                    "verdict": "EXACT_DUPLICATE",
                    "allowed": False,
                    "allowed_as_derivative": False,
                    "allowed_as_new_master": False,
                    "reason_code": "EXACT_DUPLICATE",
                    "reason_detail": "legacy signature match",
                    "matched_creative_id": e.get("creative_id") or e.get("job_id"),
                    "similarity": 1.0,
                    "dimension_scores": {},
                    "missing_dimensions": [d for d in WEIGHTS if not _dim_available(filled["_fp"].get(d + "_fingerprint"))],
                    "reasons": ["legacy signature match"],
                    "policy_version": POLICY_VERSION,
                    "fingerprint_version": FP_SCHEMA_VERSION,
                }
                break
            continue
        cand_for_sim = dict(filled["_fp"])
        cand_for_sim["candidate_id"] = filled["candidate_id"]
        cand_for_sim["kind"] = kind
        if master_id:
            cand_for_sim["master_id"] = master_id
        hist_for_sim = dict(hist_fp)
        hist_for_sim["creative_id"] = e.get("creative_id") or e.get("job_id")
        hist_for_sim["master_id"] = e.get("master_id")
        hist_for_sim["kind"] = e.get("kind")
        v = novelty_verdict(cand_for_sim, hist_for_sim, channel=channel)
        if not v["allowed"]:
            best = v
            break
        if best is None or (v.get("similarity") or 0) > (best.get("similarity") or 0):
            best = v

    if best and not best["allowed"]:
        return {
            "ok": False, "status": "blocked",
            "wajah": best["reason_detail"] or "last-60 novelty repeat",
            "sig": filled,
            "verdict": best["verdict"], "allowed": False,
            "allowed_as_derivative": best.get("allowed_as_derivative", False),
            "allowed_as_new_master": best.get("allowed_as_new_master", False),
            "candidate_id": filled["candidate_id"],
            "matched_creative_id": best.get("matched_creative_id"),
            "reason_code": best["reason_code"],
            "dimension_scores": best.get("dimension_scores", {}),
            "missing_dimensions": best.get("missing_dimensions", []),
            "policy_version": POLICY_VERSION,
            "fingerprint_version": FP_SCHEMA_VERSION,
        }
    return {
        "ok": True, "status": "ok", "wajah": "",
        "sig": filled, "verdict": "DISTINCT", "allowed": True,
        "allowed_as_derivative": False,
        "allowed_as_new_master": True,
        "candidate_id": filled["candidate_id"],
        "matched_creative_id": None,
        "reason_code": "DISTINCT", "reason_detail": "",
        "dimension_scores": {},
        "missing_dimensions": [d for d in WEIGHTS if not _dim_available(filled["_fp"].get(d + "_fingerprint"))],
        "policy_version": POLICY_VERSION,
        "fingerprint_version": FP_SCHEMA_VERSION,
    }

def record(state, channel, job_id="", master_id="", derivative_of="", **kw):
    """Record a candidate as a success event (gate must pass).

    If `master_id` or `derivative_of` is provided the entry is recorded as a
    derivative and does NOT consume a slot in the last-60 window (i.e. it is
    not appended to the ledger). Duplicate job_id is checked *before* the gate
    so idempotent retries return duplicate=True.
    """
    allowed = {"script", "visual", "audio", "hook", "topic", "structure",
               "title", "caption", "cta", "kind"}
    extra = set(kw) - allowed
    if extra:
        return {"ok": False, "status": "blocked",
                "wajah": "NOVELTY_CHECK_BLOCKED — unknown kwargs",
                "verdict": "NOVELTY_CHECK_BLOCKED", "allowed": False,
                "policy_version": POLICY_VERSION,
                "fingerprint_version": FP_SCHEMA_VERSION}
    if not isinstance(job_id, str):
        return {"ok": False, "status": "blocked",
                "wajah": "NOVELTY_CHECK_BLOCKED — job_id must be str",
                "verdict": "NOVELTY_CHECK_BLOCKED", "allowed": False,
                "policy_version": POLICY_VERSION,
                "fingerprint_version": FP_SCHEMA_VERSION}

    # duplicate check before gate (idempotent retry)
    led = state.setdefault("noveltyLedger", []) if isinstance(state, dict) else []
    if job_id and any(e.get("job_id") == job_id and e.get("channel") == channel
                     for e in led):
        # return a fake “success” with duplicate=True (no gate performed)
        return {"ok": True, "status": "ok", "wajah": "",
                "verdict": "DISTINCT", "allowed": True,
                "allowed_as_derivative": False, "allowed_as_new_master": True,
                "duplicate": True, "candidate_id": None,
                "matched_creative_id": None,
                "reason_code": "DISTINCT", "reason_detail": "duplicate retry",
                "dimension_scores": {}, "missing_dimensions": [],
                "policy_version": POLICY_VERSION,
                "fingerprint_version": FP_SCHEMA_VERSION}

    # merge derivative_of into master_id
    if derivative_of and not master_id:
        master_id = derivative_of

    r = gate(state, channel, master_id=master_id, **kw)
    if not r["ok"] and not (master_id and r.get("allowed_as_derivative")):
        return r
    if master_id and r.get("allowed_as_derivative"):
        r = {**r, "ok": True, "status": "derivative"}

    state.setdefault("novelty_events", [])
    seq = len(state["novelty_events"]) + 1
    event = {
        "event_id": str(uuid.uuid4()),
        "creative_id": str(uuid.uuid4()),
        "channel": channel,
        "event_type": "GENERATION_SUCCEEDED",
        "event_version": 1,
        "job_id": job_id,
        "master_id": master_id or None,
        "candidate_fingerprint": r["sig"].get("_fp"),
        "prior_event_id": (state["novelty_events"][-1].get("event_id")
                           if state["novelty_events"] else None),
        "reason_code": "DISTINCT",
        "reason_detail": "",
        "actor_type": "system",
        "actor_id": None,
        "payload_version": 1,
        "seq": seq,
    }
    state["novelty_events"].append(event)

    # do NOT add derivative to ledger (doesn't consume slot)
    if not master_id:
        entry = {"channel": channel, "job_id": job_id, "seq": seq,
                 "creative_id": event["creative_id"], "kind": kw.get("kind", ""),
                 **{k: v for k, v in r["sig"].items() if k != "_fp"},
                 "_fp": r["sig"]["_fp"]}
        led.append(entry)
        if len(led) > MAX_LEGACY_LEDGER:
            del led[:-MAX_LEGACY_LEDGER]

    return r

def reserve_candidate(state, channel, **kw):
    """Stub: reservations are next bulk. Fails closed."""
    return {"ok": False, "status": "blocked",
            "wajah": "reservations not implemented in this bulk (next bulk)",
            "verdict": "NOVELTY_CHECK_BLOCKED", "allowed": False,
            "policy_version": POLICY_VERSION,
            "fingerprint_version": FP_SCHEMA_VERSION}

def release_reservation(state, reservation_id):
    return {"ok": False, "status": "blocked",
            "wajah": "reservations not implemented in this bulk (next bulk)"}

```

---

## pipeline/tests/test_novelty_fingerprints.py (corrected draft, isolated-test-pass)

```python
import unittest
from pipeline.novelty_fingerprints import (
    canonicalize_text, exact_fingerprint, structural_fingerprint,
    fingerprint_dimensions, NOT_AVAILABLE, FP_SCHEMA_VERSION,
)


class TestCanonicalize(unittest.TestCase):
    def test_hindi_whitespace_and_case(self):
        self.assertEqual(canonicalize_text("  कहानी   कहानी  "),
                         "कहानी कहानी")

    def test_hindi_combining_marks_preserved(self):
        self.assertEqual(canonicalize_text("कहानी"), "कहानी")
        self.assertEqual(canonicalize_text("नहीं"), "नहीं")
        self.assertIn("कहानी", canonicalize_text("यह कहानी है"))

    def test_negation_words_kept(self):
        self.assertEqual(canonicalize_text("mujhe nahi! mat karo."),
                         "mujhe nahi mat karo")

    def test_unicode_nfkc_fullwidth(self):
        self.assertEqual(canonicalize_text("ＡＢＣ"), "abc")

    def test_casefold_german(self):
        self.assertEqual(canonicalize_text("Straße"), "strasse")

    def test_numbers_kept(self):
        self.assertEqual(canonicalize_text("2 baar"), "2 baar")

    def test_names_kept(self):
        self.assertEqual(canonicalize_text("Rishabh ka"), "rishabh ka")

    def test_devanagari_digits(self):
        self.assertEqual(canonicalize_text("१२३"), "123")

    def test_zero_width_removed(self):
        self.assertEqual(canonicalize_text("a\u200bb"), "a b")

    def test_malformed_input_safe(self):
        self.assertEqual(canonicalize_text(None), "")
        self.assertEqual(canonicalize_text(123), "")

    def test_unsupported_version(self):
        with self.assertRaises(ValueError):
            canonicalize_text("x", version="nope")


class TestFingerprints(unittest.TestCase):
    def test_exact_fingerprint_stable(self):
        self.assertEqual(exact_fingerprint("abc"), exact_fingerprint("abc"))
        self.assertNotEqual(exact_fingerprint("abc"), exact_fingerprint("abd"))

    def test_structural_ordered(self):
        f1 = structural_fingerprint(["intro", "body"])
        f2 = structural_fingerprint(["body", "intro"])
        self.assertNotEqual(f1["value"], f2["value"])
        self.assertIsNone(structural_fingerprint(None))
        self.assertIsNone(structural_fingerprint([]))

    def test_empty_core_not_available(self):
        fp = fingerprint_dimensions()
        self.assertEqual(fp["script_fingerprint"]["value"], NOT_AVAILABLE)
        self.assertEqual(fp["hook_fingerprint"]["value"], NOT_AVAILABLE)
        self.assertEqual(fp["topic_fingerprint"]["value"], NOT_AVAILABLE)

    def test_empty_metadata_not_available(self):
        fp = fingerprint_dimensions(title="", caption="", cta="")
        self.assertEqual(fp["metadata_fingerprint"]["value"], NOT_AVAILABLE)
        fp2 = fingerprint_dimensions(title="abc", caption="", cta="")
        self.assertNotEqual(fp2["metadata_fingerprint"]["value"], NOT_AVAILABLE)

    def test_visual_audio_missing_not_available(self):
        fp = fingerprint_dimensions()
        self.assertEqual(fp["visual_fingerprint"]["value"], NOT_AVAILABLE)
        self.assertEqual(fp["audio_fingerprint"]["value"], NOT_AVAILABLE)

    def test_empty_frames_audio_not_available(self):
        fp = fingerprint_dimensions(visual_frames=[])
        self.assertEqual(fp["visual_fingerprint"]["value"], NOT_AVAILABLE)
        fp2 = fingerprint_dimensions(audio_bytes=b"")
        self.assertEqual(fp2["audio_fingerprint"]["value"], NOT_AVAILABLE)

    def test_visual_sha_validation(self):
        good = "sha256-" + "a" * 64
        fp = fingerprint_dimensions(visual_asset_sha=good)
        self.assertEqual(fp["visual_fingerprint"]["value"], good)
        for bad in ("sha256-ABC", "sha256-" + "A" * 64, "sha256-" + "a" * 63):
            with self.assertRaises(ValueError):
                fingerprint_dimensions(visual_asset_sha=bad)

    def test_audio_sha_validation(self):
        good = "sha256-" + "b" * 64
        fp = fingerprint_dimensions(audio_sha=good)
        self.assertEqual(fp["audio_fingerprint"]["value"], good)
        with self.assertRaises(ValueError):
            fingerprint_dimensions(audio_sha="sha256-BAD")

    def test_frames_payload_hash(self):
        fp = fingerprint_dimensions(visual_frames=[b"\x00\x01", b"\x02"])
        self.assertTrue(fp["visual_fingerprint"]["value"].startswith("sha256-"))

    def test_audio_bytes_hash(self):
        fp = fingerprint_dimensions(audio_bytes=b"\x00\x01\x02")
        self.assertTrue(fp["audio_fingerprint"]["value"].startswith("sha256-"))

```

---

## pipeline/tests/test_novelty_similarity.py (corrected draft, isolated-test-pass)

```python
# test_novelty_similarity.py
import unittest
from pipeline.novelty_similarity import (
    novelty_verdict, dimension_similarity,
    _dim_available, POLICY_VERSION, WEIGHTS, BANDS, CORE
)

def _fp(value, kind="text"):
    return {"value": value, "kind": kind, "version": "fp-v1"}

def _cand(**kw):
    # builds a candidate dict with needed fields
    base = {
        "candidate_id": "c1",
        "kind": "clip",
    }
    base.update(kw)
    return base

def _hist(**kw):
    base = {
        "creative_id": "cr-1",
        "kind": "clip",
    }
    base.update(kw)
    return base

class TestDimensionSimilarity(unittest.TestCase):
    def test_exact_match(self):
        c = {"script_fingerprint": _fp("abc")}
        h = {"script_fingerprint": _fp("abc")}
        score, how, why = dimension_similarity(c, h, "script")
        self.assertEqual(score, 1.0)
        self.assertEqual(how, "EXACT_MATCH")

    def test_missing_candidate(self):
        c = {}
        h = {"script_fingerprint": _fp("abc")}
        score, how, _ = dimension_similarity(c, h, "script")
        self.assertIsNone(score)
        self.assertEqual(how, "NOT_AVAILABLE")

    def test_token_jaccard(self):
        c = {"script_fingerprint": _fp("x"),
             "script_canon": "hello world"}
        h = {"script_fingerprint": _fp("y"),
             "script_canon": "hello there"}
        score, how, _ = dimension_similarity(c, h, "script")
        self.assertAlmostEqual(score, 1.0/3.0)  # intersection {hello} / union {hello,world,there}
        self.assertEqual(how, "TOKEN_JACCARD")

class TestNoveltyVerdict(unittest.TestCase):
    def test_malformed(self):
        v = novelty_verdict(None, None)
        self.assertEqual(v["verdict"], "NOVELTY_CHECK_BLOCKED")
        self.assertFalse(v["allowed"])

    def test_missing_primary_snap(self):
        c = _cand(script_fingerprint=None, hook_fingerprint=None)
        h = _hist()
        v = novelty_verdict(c, h, channel="snap")
        self.assertEqual(v["verdict"], "INSUFFICIENT_DATA")
        self.assertIn("script", v["missing_dimensions"])

    def test_script_only_allowed_snap(self):
        c = _cand(script_fingerprint=_fp("script1"),
                  hook_fingerprint=None,
                  topic_fingerprint=_fp("topic1"),
                  structure_fingerprint=_fp("struct1"),
                  visual_fingerprint=_fp("vis1"),
                  audio_fingerprint=_fp("aud1"),
                  metadata_fingerprint=_fp("meta1"))
        h = _hist(script_fingerprint=_fp("script2"),
                  hook_fingerprint=_fp("hook2"),
                  topic_fingerprint=_fp("topic2"),
                  structure_fingerprint=_fp("struct2"),
                  visual_fingerprint=_fp("vis2"),
                  audio_fingerprint=_fp("aud2"),
                  metadata_fingerprint=_fp("meta2"))
        v = novelty_verdict(c, h, channel="snap")
        self.assertNotEqual(v["verdict"], "INSUFFICIENT_DATA")
        self.assertTrue(v["allowed"])  # distinct, no match

    def test_derivative_advisory(self):
        c = _cand(script_fingerprint=_fp("s1"), hook_fingerprint=_fp("h1"),
                  master_id="cr-1")
        h = _hist(script_fingerprint=_fp("s2"), hook_fingerprint=_fp("h2"),
                  creative_id="cr-1")
        v = novelty_verdict(c, h, channel="snap")
        self.assertEqual(v["reason_code"], "ADVISORY_DERIVATIVE")
        self.assertTrue(v["allowed_as_derivative"])
        self.assertFalse(v["allowed_as_new_master"])

    def test_audio_teaser_hold(self):
        c = _cand(script_fingerprint=_fp("s1"), hook_fingerprint=_fp("h1"),
                  audio_fingerprint=_fp("aud1"), kind="teaser")
        h = _hist(script_fingerprint=_fp("s2"), hook_fingerprint=_fp("h2"),
                  audio_fingerprint=_fp("aud1"), kind="song")
        v = novelty_verdict(c, h, channel="snap")
        self.assertEqual(v["verdict"], "AUDIO_REUSE")
        self.assertFalse(v["allowed"])

class TestMissingDimensionsExport(unittest.TestCase):
    def test_missing_non_primary(self):
        c = _cand(script_fingerprint=_fp("s1"), hook_fingerprint=_fp("h1"),
                  topic_fingerprint=None, structure_fingerprint=None,
                  visual_fingerprint=None, audio_fingerprint=None,
                  metadata_fingerprint=None)
        h = _hist(script_fingerprint=_fp("s2"), hook_fingerprint=_fp("h2"),
                  topic_fingerprint=_fp("t2"), structure_fingerprint=_fp("st2"),
                  visual_fingerprint=_fp("v2"), audio_fingerprint=_fp("a2"),
                  metadata_fingerprint=_fp("m2"))
        v = novelty_verdict(c, h, channel="snap")
        self.assertNotEqual(v["verdict"], "INSUFFICIENT_DATA")
        for dim in ("topic","structure","visual","audio","metadata"):
            self.assertIn(dim, v["missing_dimensions"])

if __name__ == "__main__":
    unittest.main()

```

---

## pipeline/tests/test_novelty_registry.py (corrected draft, isolated-test-pass)

```python
# test_novelty_registry.py
import unittest
from pipeline.novelty_registry import (
    gate, record, _last60, candidate, _sig, _canon,
    CHANNELS, COOLDOWN, MAX_LEGACY_LEDGER
)

def _fresh_state():
    return {"noveltyLedger": [], "novelty_events": []}

class TestGateFailClosed(unittest.TestCase):
    def test_empty_candidate_snap(self):
        st = _fresh_state()
        r = gate(st, "snap", script="", hook="", topic="")
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "INSUFFICIENT_DATA")

    def test_empty_history_with_valid_candidate(self):
        st = _fresh_state()
        r = gate(st, "snap", script="some script")
        self.assertTrue(r["ok"])
        self.assertEqual(r["verdict"], "DISTINCT")

    def test_invalid_channel(self):
        st = _fresh_state()
        r = gate(st, "bogus")
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "NOVELTY_CHECK_BLOCKED")

class TestRecordAndWindow(unittest.TestCase):
    def test_script_only_record_61_and_oldest_out(self):
        st = _fresh_state()
        for i in range(61):
            r = record(st, "snap", job_id=f"job{i}", script=f"script {i}")
            self.assertTrue(r["ok"], r)
        led = st["noveltyLedger"]
        self.assertEqual(len(led), 61)  # still 61? actually bounded at 2000? we keep all up to 2000
        # after 61, we still have 61 because max is 2000; but we test that oldest is out? No, we haven't exceeded 2000.
        # adjust test: we can artificially set MAX_LEGACY_LEDGER small? We can't, but we can check last60 order.
        last60 = _last60(st, "snap")
        self.assertEqual(len(last60), 60)
        self.assertNotIn("job0", [e["job_id"] for e in last60])  # oldest out
        self.assertIn("job60", [e["job_id"] for e in last60])
        # history retained in events
        self.assertEqual(len(st["novelty_events"]), 61)

    def test_channel_independence(self):
        st = _fresh_state()
        record(st, "snap", script="scriptA")
        r = gate(st, "editing", script="scriptA")
        self.assertTrue(r["ok"])  # different channel sees no match

    def test_legacy_repeat(self):
        st = _fresh_state()
        # manually insert a legacy entry without seq and with a sig
        sig = _sig("hello world")
        st["noveltyLedger"].append({
            "channel": "snap", "job_id": "legacy1",
            "script_sig": sig, "creative_id": "crlegacy"
        })
        r = gate(st, "snap", script="hello world")
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "EXACT_DUPLICATE")

    def test_ramtech_tolerance(self):
        st = _fresh_state()
        # ramtech only requires topic OR hook
        r = gate(st, "ramtech", topic="topic only")
        self.assertTrue(r["ok"])
        r = gate(st, "ramtech", hook="hook only")
        self.assertTrue(r["ok"])
        r = gate(st, "ramtech", script="script only")
        self.assertFalse(r["ok"])  # fails because no topic/hook

    def test_derivative_no_slot(self):
        st = _fresh_state()
        # record original
        r = record(st, "snap", job_id="orig", script="original", kind="song")
        self.assertTrue(r["ok"])
        # record derivative
        r = record(st, "snap", job_id="deriv", script="remix", kind="remix",
                   master_id=st["novelty_events"][-1]["creative_id"])
        self.assertTrue(r["ok"])
        # derivative should NOT be in ledger
        self.assertNotIn("deriv", [e["job_id"] for e in st["noveltyLedger"]])
        self.assertEqual(len(st["novelty_events"]), 2)

    def test_duplicate_job_idempotent(self):
        st = _fresh_state()
        r1 = record(st, "snap", job_id="same", script="content")
        self.assertTrue(r1["ok"])
        r2 = record(st, "snap", job_id="same", script="different")
        self.assertTrue(r2.get("duplicate", False))
        self.assertEqual(len(st["novelty_events"]), 1)

class TestVisualAudioMapping(unittest.TestCase):
    def test_visual_asset(self):
        sha = "a" * 64
        cand = candidate(visual=sha)
        fp = cand["_fp"]["visual_fingerprint"]
        self.assertEqual(fp["kind"], "asset")
        self.assertEqual(fp["value"], sha.lower())

    def test_audio_text(self):
        cand = candidate(audio="some melody")
        fp = cand["_fp"]["audio_fingerprint"]
        self.assertEqual(fp["kind"], "audio_text")
        self.assertTrue(fp["value"])

    def test_empty_becomes_na(self):
        cand = candidate(visual="", audio="")
        self.assertEqual(cand["_fp"]["visual_fingerprint"]["value"], "NOT_AVAILABLE")
        self.assertEqual(cand["_fp"]["audio_fingerprint"]["value"], "NOT_AVAILABLE")

class TestHindi(unittest.TestCase):
    def test_hindi_canonicalization(self):
        # ensure Hindi characters are preserved and zero-width spaces handled
        text = "नमस्ते\u200bदुनिया"
        canon = _canon(text)
        self.assertEqual(canon, "नमस्ते दुनिया")  # zero-width becomes space
        # legacy sig should still work
        s = _sig(text)
        self.assertEqual(len(s), 16)

if __name__ == "__main__":
    unittest.main()

```
