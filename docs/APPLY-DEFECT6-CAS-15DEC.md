# Defect 6 Supabase CAS — caller-samet applied (15 Dec 2026, VM copy)

Pehle: `APPLY-BATCH-15DEC.md`, `APPLY-BATCH4-DATA-NIGHTLY-15DEC.md`
(dono mein CAS draft tha, caller integration adhoora). Mercury drafts
`MERCURY-CAS-ATOMIC-15DEC.md` + `MERCURY-DEFECT6-INTEGRATION-*`
padhe, andha nahi lagaya. Laptop repo chhua nahi; koi asal
Supabase/network/post/deploy/push/secrets nahi; batch-6 files
(reel/song/edge/remotion/telegram) chhui nahi. Posting taale band:
17 Dec 2026 se pehle kuch nahi, tab bhi sirf Rishabh ke final OK par.

## CAS sach mein laga hai ya nahi — haan, asal atomic CAS
- Schema jaanch: `app_state(id text PK, data jsonb, updated_at
  timestamptz not null)` — version column/RPC nahi hai, par zaroorat
  bhi nahi padi: PostgREST PATCH
  `app_state?id=eq.<pinned>&updated_at=eq.<padha-token>` Postgres
  mein ek hi atomic `UPDATE ... WHERE id AND updated_at=token` hai.
  Ye read-compare-ordinary-upsert NAHI hai; blind
  `merge-duplicates` POST hat gaya.
- Token kamzori aur ilaaj: `updated_at` timestamp hai, version
  counter nahi. App millisecond (`toISOString()`) likhta hai;
  nightly ab microsecond precision + fetched token se sakht aage +
  millisecond par khatm-na-hone wala token likhta hai, taaki ek hi
  pal ki app likhai se token takkar vyavhaar mein na ho. Bachi
  saidhantik kami: koi writer jaan-boojh kar purana token wapas
  likh de toh CAS use nahi pakdega — version column + trigger/RPC
  hi iska poora ilaaj hai, woh schema migration Rishabh ka
  SQL-editor kadam hai, abhi nahi hua, zabardasti nahi lagaya.
- Row-pinning/cache: `_resolve_row` ab `_fetched_updated_at` +
  `_row_exists` cache karta hai; conflict par row dobara chuni nahi
  jati, wahi pinned id re-fetch hoti hai.
- Conflict raasta: zero-row PATCH = doosra writer. Pinned re-fetch
  → three-way rebase (`_rebase_state`) → retry, zyada se zyada 3
  retry, phir `SupabaseConflictError` (RuntimeError subclass, purane
  caller waise hi chalein). Andha overwrite kabhi nahi.
- Rebase niyam: `postingFinalOk` hamesha fresh (owner toggle,
  nightly taala kabhi nahi kholta); id-list (posts/generation_jobs/
  replies/ledgers) item+field-wise merge — alag field dono bachein,
  ek field takraye toh fresh + note; `usage` delta merge;
  `nightly*` takkar par local; baaki takkar par fresh + note;
  delete-vs-edit par edit bache; fresh `generationQueue`
  `generation_jobs` mein fold (Mercury draft use drop karta tha —
  app ki queue kho sakti thi, sudhaara). Caller ka state dict
  rebased roop mein wahin sync hota hai.
- Row na ho: insert-if-absent (`ignore-duplicates` +
  representation); race insert par wahi rebase raasta, doosri row
  kuchli nahi jati. Row delete ho jaye: conflict error, chup-chaap
  dobara nahi banti. Malformed jawab: fail-closed RuntimeError.

## Caller integration (verify kiya)
- `nightly_run` seedha upsert (merge ke baad + aakhir mein): final
  upsert ka `cas_retries`/`rebase_notes` ab summary
  `supabase` mein dikhta hai; conflict error summary mein
  `SupabaseConflictError` naam se aayega.
- `on_status=lambda st: client.upsert(st)` (generation_jobs):
  exception wahan pehle se nigla jata hai; ab conflict andar hi
  rebase-retry se sulajhta hai, status persist khoya nahi.
- Reply `persist=client.upsert` (comment_dm_engine): attempting
  persist conflict-rebase se safal ho toh hi network send; persist
  fail = send nahi (batch-1 niyam barkarar).

## Files badli (VM copy)
- `pipeline/supabase_sync.py`: `SupabaseConflictError`,
  `_parse_ts`, `_cas_now_iso`, `_merge_usage`, `_merge_id_list`,
  `_rebase_state`, row-pinning cache, CAS `upsert`,
  `_refetch_pinned`, `_parse_rows`.
- `pipeline/nightly_run.py`: final upsert CAS nateeja summary mein.
- Naya `pipeline/tests/test_supabase_cas_15dec.py` (23 test).
- Fixture sudhaar (sakhti ghataayi nahi, asal PostgREST jawab):
  `test_frontend_backend_milan.py` opener,
  `test_tab_qa_backend.py` opener + blind-upsert check CAS check
  bana, `test_data_apply_batch4_15dec.py` CAS-absent check ulta.

## Tests (offline, sab asal run)
- Naya CAS fault-injection **23/23 PASS**: CAS filter token, cache
  pin, microsecond token, conflict rebase (postingFinalOk/post
  field/usage/queue), same-field takkar, persistent conflict
  bounded 1+3 + data surakshit, row-delete, insert-if-absent,
  race-insert, reply persist, on_status baar-baar, malformed
  fail-closed, unknown/nightly takkar.
- Regression sab PASS: milan 15/15, tab-qa 47/47, batch4 25/25,
  batch1 19/19, batch3 27/27, batch5 36/36, backend-abc, backend-def,
  lifecycle 11/11, master-checklist, analytics-reply,
  asset-registry-supabase, manual-dependency, security, final,
  phase13r. Duplicate top-level def koi nahi.

## Bachi kami (sach)
- App (`app.js`/`deploy/app.js`) ab bhi blind upsert karta hai: ye
  CAS nightly ko app ka data kuchalne se rokta hai, app ko nightly
  ka data kuchalne se nahi. Ilaaj: app-side CAS ya version
  column/RPC — schema migration + app badlav, Rishabh ke kadam/
  faisle ke saath, is lane mein nahi kiya.
- Asal Supabase par live jaanch nahi hui (offline fake PostgREST
  hi saboot hai); laptop copy/commit/push/CI baaki hai — ye
  "done" nahi hai.

## Laptop copy list (is lane se)
`pipeline/supabase_sync.py`, `pipeline/nightly_run.py`,
`pipeline/tests/test_supabase_cas_15dec.py`,
`pipeline/tests/test_frontend_backend_milan.py`,
`pipeline/tests/test_tab_qa_backend.py`,
`pipeline/tests/test_data_apply_batch4_15dec.py`
(+ batch 1–5 files agar copy nahi hui). Phir laptop tests, Rishabh
ke naam commit, Rishabh khud push, exact-SHA CI.
