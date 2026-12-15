# Apply batch 4 — data/nightly-side gates (15 Dec 2026, VM copy)

Pehle batch: `APPLY-BATCH-15DEC.md`, `APPLY-BATCH2-DEFECT4-15DEC.md`,
`APPLY-BATCH3-POSTING-15DEC.md`. Laptop repo chhua nahi; koi network/
post/deploy/push/secrets nahi; naye Mercury draft nahi bane. Posting
taale band: 17 Dec 2026 se pehle kuch nahi, uske baad bhi sirf
Rishabh ke final OK par.

## Asal pipeline mein applied (ek-ek splice + verify)
- `pipeline/analytics_api.py` (304 -> 779 line): hardened poori file
  (CSV/date/metrics/id jaanch, token redact, redirect band).
- `pipeline/guardrails.py` (110 -> 303): hardened file + batch-1
  corrupt fix merge (neeche). Atomic `mkstemp`+fsync+`os.replace`
  barkarar.
- `pipeline/supabase_sync.py` (1057 -> 1323): hardened file, par
  Defect 6 CAS NAHI lagaya (neeche exact kami).
- `pipeline/storage_archive.py` (201 -> 435): hardened poori file.
- `pipeline/asset_registry.py` (202 -> 424): hardened poori file.
- `pipeline/kaggle_api.py` (161 -> 424): hardened poori file
  (zip/WAV/manifest sakht jaanch).
- `pipeline/nightly_run.py` (332 -> 466): hardened file + batch-1
  persist wiring wapas (neeche).
- `pipeline/nightly_pack.py` (143 -> 422): hardened poori file.
- `pipeline/dynamic_prompt_engine.py` (172 -> 509): hardened poori file.
- `pipeline/hook_rotation.py` (115 -> 231): hardened poori file.
- Saare 10 files ke top-level naam + function signature + literal
  constant purane code se mile hue verify kiye; duplicate top-level
  def koi nahi.

## Draft ki kamiyaan jo splice par sudhaari (andha nahi lagaya)
1. Drafts subah ke the, batch-1 se pehle ke: `guardrails` draft mein
   corrupt-quarantine + `corrupt` flag gayab tha — `_mark_broken()`
   se quarantine (`.corrupt.<ts>.bak`) + `corrupt`/`broken` dono
   flag jode, `record_publish` par `RuntimeError` (purana contract).
2. `nightly_run` draft mein batch-1 ka `persist=client.upsert`
   gayab tha (duplicate reply ka khatra wapas aa jata) — wapas lagaya.
3. `asset_registry`/`kaggle_api`/`nightly_run`/`storage_archive`
   draft `env` ko sirf `dict` maante the — asal `os.environ`
   (`os._Environ`) par toot-te. `collections.abc.Mapping` kiya
   (import bhi joda, pehle koshish mein import chook gaya tha,
   test ne pakda).
4. `supabase_sync._safe_path_component` legit object path
   `generation/p1/reel.mp4` ko slash par rok raha tha — segment-wise
   jaanch ki (traversal `..`/khaali segment/backslash band, bucket
   par slash alag se band).
5. `supabase_sync._validate_url_host` DNS `getaddrinfo` karta tha —
   offline/fake host par sab band, TOCTOU bhi. Syntax + IP-literal
   private/reserved jaanch ki, DNS hataaya.
6. `test_manual_dependency.py` ka WAV fixture asal WAV nahi tha
   (`WAVE` header gayab) — fixture asal header wala kiya, code ki
   sakhti nahi ghataayi.

## Defect 6 Supabase CAS — exact kami (zabardasti NAHI lagaya)
- Asal `supabase_sync.py` mein ab bhi CAS/`SupabaseConflictError`
  nahi hai; upsert ab bhi blind hai, concurrent state clobber ka
  khatra barkarar hai.
- Drafts (`MERCURY-DEFECT6-*`, `MERCURY-CAS-ATOMIC-15DEC.md`) mein
  rebase logic probe-pass hai, par caller integration adhoora hai:
  row-pinning/cache ke saath CAS caller (`nightly_run` upsert,
  `on_status`, reply persist) verify nahi hua.
- Agla kadam: CAS ko alag batch mein caller-samet splice + conflict
  fault-injection test, tabhi lagega.

## Tests (offline, sab asal run)
- Naya `pipeline/tests/test_data_apply_batch4_15dec.py`: **25/25 PASS**
  (analytics date/CSV, guardrails truthy/unknown/corrupt-quarantine,
  supabase private-host/object-path/traversal/CAS-absent, storage,
  asset/kaggle env, nightly thumb/persist, nightly_pack, dynamic/hook).
- `test_defect_apply_batch_15dec.py` 19/19,
  `test_defect4_apply_batch2_15dec.py` 17/17,
  `test_posting_apply_batch3_15dec.py` 27/27,
  `test_analytics_reply_p0.py` PASS,
  `test_asset_registry_supabase.py` PASS,
  `test_master_checklist.py` 18/18, `test_backend_abc_14dec.py` 17/17,
  `test_backend_def.py` 30/30, `test_generate_lifecycle.py` 11/11,
  `test_manual_dependency.py` PASS, `test_security_14dec.py` PASS,
  `test_tab_qa_backend.py` 47/47, `test_final_closure.py` PASS,
  `test_phase13r_closure.py` PASS.
- Beech mein asal regression mile (upar 3-5) aur theek hue; antim
  run mein upar wale sab pass.

## Ab bhi draft / baaki
- Defect 6 Supabase CAS: draft, caller integration adhoora (upar).
- Baaki `MERCURY-DEFECT4-*-GATE` drafts (brand/formats, manifest/
  checklist, commentdm, growth, effect/framewala, safezones/pacing,
  novelty/trends, broll_mockup, p0/real-photo): draft hi hain.
- Phase 2/3 runtime: nahi. Laptop push/CI: nahi hua.

## Laptop copy list (is batch se)
`pipeline/analytics_api.py`, `pipeline/guardrails.py`,
`pipeline/supabase_sync.py`, `pipeline/storage_archive.py`,
`pipeline/asset_registry.py`, `pipeline/kaggle_api.py`,
`pipeline/nightly_run.py`, `pipeline/nightly_pack.py`,
`pipeline/dynamic_prompt_engine.py`, `pipeline/hook_rotation.py`,
`pipeline/tests/test_data_apply_batch4_15dec.py`,
`pipeline/tests/test_manual_dependency.py`
(+ batch 1/2/3 ki files agar abhi tak copy nahi hui).
Phir laptop par upar wale tests, Rishabh ke naam commit, Rishabh khud
push, exact-SHA CI. Posting 17 Dec 2026 se pehle nahi, tab bhi final
OK par hi.
