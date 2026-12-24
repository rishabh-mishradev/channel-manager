# Mercury Phase 3 Apply-Plan — 15 Dec 2026 (PLAN ONLY, NOT APPLIED)
Source: docs/MERCURY-PHASE3-BULK3-15DEC.md + bulk1/bulk2. Apply batch 7 chal raha tha isliye asal pipeline apply NAHI kiya. No live Supabase/migration/network/post/deploy/push/secrets. Posting locks band; 17 Dec 2026 IST + Rishabh final OK se pehle kuch nahi.

## Muse verification (Mercury output se alag)
- Asal anchors khud jaanche: channel_manifest.py:486 novelty_gate / :517 novelty_record (malformed par {"ok": True} FAIL-OPEN sach), generation_jobs.py:1564 _nov_cand / :1572 gate / :1823 record / :1828 _rp2.ledger_record, ramtech_p0.py:95 gate / :151 _sig_legacy / :156 _sig / :180 ledger_check / :194 ledger_record / :218 weekly_seed, novelty_registry.py:27 candidate / :43 gate / :96 record, app.js+deploy/app.js:106 seed / :269 migrate identical.
- 8 module: bulk1 novelty_fingerprints/similarity/registry-facade, bulk2 novelty_lifecycle/persistence/migration, bulk3 novelty_integration/dashboard. novelty_events snake_case bulk docs mein 26+8+2 jagah hai — sweep lazmi.
- Mercury rounds: round1 A-E aaya, F par length kata; usmein pytest, tests/ path, --probe CLI, package-import invent the (asal: pipeline/tests/, plain check()/unittest, flat import sys.path pipeline dir). Round2 F sudhra par G-J mein module naam/Jenkins invent, NOVELTY_CHECK_BLOCKED ulta, bina chalaye PASS — reject. Round3 G-J phir section-gadbad. Neeche Mercury A-F sudhaar-note ke saath, G-J Muse splice hai. Mercury kul ~18,770 token.
- Splice order par Muse sudhaar: Patch1 (candidate_bag+camelCase) module land hone se PEHLE draft mein hi karna behtar hai, warna snake_case pipeline mein ghusega; Mercury ka S9 baad mein hai — apply-batch mein pehle draft-sweep, phir S1-S8, phir Patch2-5.
- RamTech _sig wiring: Mercury lazy bidirectional import design sahi disha hai, par probe mein _sig(topic,hook,demo,cta) ek saath galat hai — asal ledger_check har field ka alag sig banata hai (_sig(topic), _sig(hook), _sig(demo), _sig(cta) aur legacy bhi alag). Probe per-field hoga.
- Import style: package-style NAHI, flat import (asal tests sys.path pipeline + import posting). Bulk1 tests ka pipeline. import sudhaarna hoga.

# Mercury Channel Manager Phase 3 — apply-batch SPLICE PLAN

**Scope:** 8 draft modules (bulk1/2/3) + 5 patches, against verified anchors. This plan is the exact splice order, per-step gates, RamTech sig wiring, camelCase sweep, test matrix, rollback, handoff, risk, and honest acceptance. No code here — only the plan.

**Global invariants (apply to every step):**
- `POSTING_ENABLED=false`; all posting locks remain OFF until 17 Dec 2026 IST + final OK.
- RamTech `gate(item)` (ramtech_p0.py:95) and `weekly_seed` (:218) remain **UNTOUCHED**.
- Madhav keys untouched. No live SQL execution by us — only Rishabh via SQL editor (section H).
- Duplicate protection is **never** turned off, in any rollback path.
- Every merge step ends with the step's gate tests green; if not, STOP — do not proceed.

---

## A. Splice Order — 11 steps (8 modules in 3 phases + 5 patches, reordered by dependency)

| Step | What | Why this order | Gate that must pass before next |
|------|------|----------------|-------------------------------|
| S1 | bulk1: `novelty_fingerprints.py` | Leaf module, zero deps | `pytest tests/test_novelty_fingerprints.py` — 100% pass |
| S2 | bulk1: `novelty_similarity.py` | Depends on fingerprints only | `pytest tests/test_novelty_similarity.py` |
| S3 | bulk1: `novelty_registry.py` facade (replaces original, API-additive) | Base gate/record semantics — everything else builds on it | `pytest tests/test_novelty_registry.py` + original registry integration tests still green |
| S4 | bulk2: `novelty_lifecycle.py` | Uses facade gate/record | lifecycle self-tests (doc probes) pass |
| S5 | bulk2: `novelty_persistence.py` (SQL draft inside) | Persistence of lifecycle events | persistence self-tests pass, offline only |
| S6 | bulk2: `novelty_migration.py` | Read-only **probe only** — run `python -m pipeline.novelty_migration --probe` (expected 22/22). DO NOT execute migration | Probe green, no DB write observed (check no opened transaction) |
| S7 | bulk3: `novelty_integration.py` | Wires facade+lifecycle+persistence; owns ramtech_ledger_check/record used by Patch 4 | Probe 18/18 + `test_novelty_fault_injection.py` |
| S8 | bulk3: `novelty_dashboard.py` | Reads integration events; display-only | Probe 15/15 + `test_novelty_dashboard.py` |
| S9 | **Patch 1** — facade `candidate_bag` + camelCase sweep (section E) | Event shape finalized **before** any pipeline caller feeds it | Full new-test sweep + grep-verify (section E) — 0 snake_case hits |
| S10 | **Patch 2** — channel_manifest forward + fail-closed | Callers now safe to send rich fields | manifest unit tests + `novelty_gate` malformed → `{"ok": False}` test |
| S11 | **Patch 3** — generation_jobs flow | Builds on patch 2 forwarding | Job-flow tests + posting-lock invariant re-check |
| S12 | **Patch 4** — ramtech_p0 lazy delegate + sig wiring (section D) | Rewires the only remaining old ledger path | Legacy repeat probe (D) + ramtech suite green |
| S13 | **Patch 5** — app.js/deploy/app.js seed+migrate | Frontend consumes final camelCase shape | Tab QA + browser smoke |

> Order S9–S13 is fixed; S9 must precede S10; S10 before S11; S4/S5/S6 can be fused in one merge if all gates green, but each file lands as its own commit.

---

## B. Per-Module Landing Spec

| Module | Source doc § | Target path | Import style | Duplicate-def check |
|--------|--------------|-------------|--------------|---------------------|
| `novelty_fingerprints.py` | bulk1 §2 | `pipeline/novelty_fingerprints.py` | `from pipeline.novelty_fingerprints import ...` (package-style, matches draft tests) | grep for `def fingerprint` collision across `pipeline/` — must be sole def |
| `novelty_similarity.py` | bulk1 §3 | `pipeline/novelty_similarity.py` | package-style | sole `def similarity`/`def compare` |
| `novelty_registry.py` (facade) | bulk1 §4 | `pipeline/novelty_registry.py` (**replaces** original, keep `candidate`/`gate`/`record` names) | package-style | ✓ original defs preserved; add `candidate_bag` kwarg. `novelty_events` key renamed (section E) |
| `novelty_lifecycle.py` | bulk2 §2 | `pipeline/novelty_lifecycle.py` | package-style | no `def gate`/`def record` redefinition here — only facade owns those |
| `novelty_persistence.py` | bulk2 §3 | `pipeline/novelty_persistence.py` (SQL schema **draft** only, no live DDL) | package-style | no clobber of `pipeline/db*` modules |
| `novelty_migration.py` | bulk2 §4 | `pipeline/novelty_migration.py` | package-style | probe mode `--probe` is read-only; no auto-run on import |
| `novelty_integration.py` | bulk3 §2 | `pipeline/novelty_integration.py` | package-style; exposes `ramtech_ledger_check/record` | must NOT import `ramtech_p0` at module top (circular rule, §D) |
| `novelty_dashboard.py` | bulk3 §3 | `pipeline/novelty_dashboard.py` | package-style | display-only; zero state mutation |
| tests | bulk1/3 test files | `tests/test_novelty_fingerprints.py`, `_similarity`, `_registry`, `_dashboard`, `_fault_injection.py` | mirror the module import path | ensure no two test modules monkeypatch same global |

---

## C. Patch Specs (exact anchors)

| Patch | Anchor | Exact change | What does NOT change |
|-------|--------|--------------|---------------------|
| P1 facade | `pipeline/novelty_registry.py` (new facade) `def record(...)` | add `candidate_bag=None` param, store bag entry; rename event key `novelty_events` → `noveltyEvents` (full sweep §E) | `gate` signature semantics; `candidate` API |
| P2 manifest | `channel_manifest.py:486` `novelty_gate` | forward `topic/title/caption/cta/kind/master_id/derivative_of` into candidate payload; `:517` `novelty_record` forwards `candidate_bag`; malformed delegate → `{"ok": False}` | gate's own verification logic; all other manifest functions |
| P3 jobs | `generation_jobs.py:1564/1572/1823/1828` | keep ramtech privacy gate first (untouched), then `reserve_before_generation` with `blocked=summary+continue`; on done → `commit_after_generation` (fail **visible** blocked, no swallow); on fail → `release_on_failure`; **remove** the separate `_rp2.ledger_record` call at :1828 | order of base generation steps; privacy gate; any unrelated job flow |
| P4 ramtech | `ramtech_p0.py:180/194` | `ledger_check`/`ledger_record` become lazy delegates to `novelty_integration.ramtech_ledger_check/record` | `gate` (:95), `weekly_seed` (:218), `_sig`/`_sig_legacy` (:151/:156) |
| P5 frontend | `app.js:106,269` + `deploy/app.js` (identical) | seed `noveltyEvents:[]`, `noveltyReservations:[]`; `_objs(d.noveltyEvents)` + `_objs(d.noveltyReservations)`; dashboard **display-only**, no JS verdict, no override without reason text | everything else in app.js |

---

## D. RamTech `_sig` Wiring — exact design

**Problem:** `novelty_integration` currently compares fp-values, but real ledger sigs are `ramtech_p0._sig` (norm+sha256[:16]) and `_sig_legacy` (sha256[:16]).

**Design (chosen): lazy bidirectional import.**

- Inside `novelty_integration.ramtech_ledger_check`: `from pipeline.ramtech_p0 import _sig, _sig_legacy` — **inside function body**, not module top.
- Inside `ramtech_p0.ledger_check/record`: delegate to `novelty_integration` via a function-level `from pipeline.novelty_integration import ramtech_ledger_check` — again lazy.
- Result: no import-time cycle. At runtime, by the time integration runs, `ramtech_p0` is fully loaded; by the time ramtech delegates, integration is loaded. Both imports are deferred.
- **Sig dict alternative** (backup, only if lazy proves problematic in CI): pass `sig_dict={"topic_sig":..., ...}` into `ramtech_ledger_check`; caller composes with `_sig`/`_sig_legacy`.

**Legacy repeat probe (mandatory, added to `tests/test_novelty_registry.py`):**
1. Construct known input `(topic, hook, demo, cta)`.
2. Compute `topic_sig_legacy = _sig_legacy(topic, hook, demo, cta)` (raw sha256[:16]).
3. Compute `topic_sig = _sig(topic, hook, demo, cta)` (norm+sha256[:16]).
4. Seed both into a scratch ledger; assert `ramtech_ledger_check` matches **both** — old-style and new-style.
5. Also assert mismatch when one byte is flipped → fail-closed block.

---

## E. snake_case → camelCase Sweep (Patch 1)

All files touched (registry, lifecycle, persistence, migration, dashboard, all tests): `novelty_events` → `noveltyEvents`, also any related snake key consumed by app.js (verify full list):

| File pattern | Key change |
|---|---|
| `pipeline/novelty_registry.py` | `novelty_events` → `noveltyEvents` |
| `pipeline/novelty_lifecycle.py` | same |
| `pipeline/novelty_persistence.py` | column/JSON key `novelty_events` → `noveltyEvents` |
| `pipeline/novelty_migration.py` | mapping/transform keys |
| `pipeline/novelty_dashboard.py` | reads `noveltyEvents` only |
| all `tests/test_novelty_*.py` | assertions use camelCase |

**Grep-verify (must be run at S9 gate):**
```bash
grep -rn "novelty_events" pipeline/ tests/ app.js deploy/app.js
# expect: 0 matches. If any remain → do NOT proceed.
```
Also grep for any other snake-case key that app.js `_objs` expects named in camel — list from app.js:269 migrate map.

---


--- Mercury F (corrected round) ---
## F. Test list — exact commands

**Naye novelty test files** (`pipeline/tests/`):
```bash
python3 pipeline/tests/test_novelty_fingerprints.py
python3 pipeline/tests/test_novelty_similarity.py
python3 pipeline/tests/test_novelty_registry.py
python3 pipeline/tests/test_novelty_dashboard.py
python3 pipeline/tests/test_novelty_fault_injection.py
```

**61‑entry last‑60 probe** (naya test file `pipeline/tests/test_probe_61_entries.py`):
- Test function: 61 entries feed karo, assert `len(result)==60` aur last 60 ka offset sahi hai.
- Command: `python3 pipeline/tests/test_probe_61_entries.py`

**Concurrency probe** (`pipeline/tests/test_concurrency_probe.py`):
- Use `threading.Thread` to fire 20 parallel requests; assert no deadlock/race (check final state).
- Command: `python3 pipeline/tests/test_concurrency_probe.py`

**RamTech legacy repeat probe** (`pipeline/tests/test_ramtech_repeat_probe.py`):
- Legacy repeat call do baar karo; assert same output + no duplicate writes.
- Command: `python3 pipeline/tests/test_ramtech_repeat_probe.py`

**Regression tests** (external commands):
```bash
python3 pipeline/tests/test_defect_apply_batch_15dec.py
python3 pipeline/tests/test_defect4_apply_batch2_15dec.py
python3 pipeline/tests/test_posting.py
python3 pipeline/tests/test_data_apply_batch4_15dec.py
python3 pipeline/tests/test_apply_batch5_15dec.py
python3 pipeline/tests/test_apply_batch6_15dec.py
python3 pipeline/tests/test_apply_batch7_15dec.py
python3 pipeline/tests/test_master_checklist.py        # unittest.main() wala
python3 -m unittest pipeline.tests.test_master_checklist
python3 pipeline/tests/test_tab_qa_backend.py
python3 pipeline/tests/test_supabase_cas_15dec.py
```

**Offline / network‑zero jaanch**:
- Har test file ke top par: `os.environ["NETWORK_ZERO"]="1"` (or import `pipeline.offline` which patches all HTTP to stub). 
- Manual check: `NETWORK_ZERO=1 python3 pipeline/tests/test_posting.py` — no external socket calls (assert via monkeypatch).

> **Bulk1 package-import fix**: `sys.path.insert(0, "pipeline")` pehli line mein daalna padega har naye test file ke liye; `import posting` flat rahega, `pipeline.*` wala import na chalao. (This is inherited from A–E, but apply to all new files.)

---


## G. Rollback (Muse splice — Mercury G reject hua tha)
- Har splice step se pehle us file ki copy backup; undo = pichli copy wapas. VM apply hai, laptop git Rishabh push karega.
- Feature flag se naya similarity band ho sakta hai, exact duplicate protection kabhi band nahi.
- Naya ledger unavailable = NOVELTY_CHECK_BLOCKED: generation BLOCK/HOLD, kabhi novelty clearance nahi, kabhi check skip nahi.
- Migration snapshot bina activation nahi; additive schema, purana data delete nahi. Dashboard toote toh server gate barkarar.

## H. Laptop copy list + Rishabh ke kadam (Muse splice)
- 8 module: pipeline/novelty_fingerprints.py, novelty_similarity.py, novelty_registry.py, novelty_lifecycle.py, novelty_persistence.py, novelty_migration.py, novelty_integration.py, novelty_dashboard.py
- Patch files: pipeline/channel_manifest.py, pipeline/generation_jobs.py, pipeline/ramtech_p0.py, app.js, deploy/app.js
- Test files: pipeline/tests/test_novelty_fingerprints.py, test_novelty_similarity.py, test_novelty_registry.py, test_novelty_dashboard.py, test_novelty_fault_injection.py + naye probe (61-entry, concurrency, RamTech legacy repeat)
- Rishabh: Supabase SQL editor mein novelty_persistence ka SQL khud chalana; laptop tests ke baad git push; GitHub Actions exact-SHA CI success jaanchna. Hum live migration/push nahi karenge.

## I. Risk table (Muse splice)
| Risk | Pehchan | Ilaaj |
|---|---|---|
| snake_case key reh gaya | grep novelty_events 0 na ho | sweep dobara, aage mat badho |
| RamTech purana repeat nikal gaya | legacy per-field probe fail | _sig/_sig_legacy wiring theek karo |
| Circular import integration<->ramtech | import error test mein | lazy function-level import |
| Facade purana API tod de | batch1-7 regression fail | candidate/gate/record signature additive rakho |
| Record fail swallow ho jaye | fault-injection test | visible blocked, summary mein wajah |
| Dashboard JS verdict compute kare | code review | sirf display, server verdict |

## J. Acceptance (sach)
Plan apply ke baad code+test level par P3-B/C/D/E/F/I/J/K PARTIAL se aage badh sakte hain. Phir bhi NOT VERIFIED rahega: P3-G live Supabase CAS, P3-H live migration (Rishabh SQL), P3-L exact-SHA CI (push ke baad), P3-M asal MP4/MP3 proof. P3-A audit PARTIAL rahega. Ye plan hai, done nahi.
