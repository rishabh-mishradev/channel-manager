# Apply batch 3 — posting-side gates (15 Dec 2026, VM copy)

Pehle batch: `APPLY-BATCH-15DEC.md`, `APPLY-BATCH2-DEFECT4-15DEC.md`.
Laptop repo chhua nahi; koi asal network/post/deploy/push/secrets nahi.
Posting taale band: `POSTING_ENABLED=false` default, 17 Dec 2026 se
pehle kuch nahi, uske baad bhi sirf Rishabh ke final OK par.

## Asal pipeline mein applied (ek-ek splice + test)
- `pipeline/posting.py` (463 -> 1686 line):
  - wrapper gate: `posting_gate`/`_pending_block`/`_check_channel`/
    `_request` + `_gate_*`/`_req_*` helpers, top par `import re, ipaddress`.
  - raw gate: `_NoRedirect`/`_raw_request`/`_range_next` + `_raw_*`
    helpers/constants (https/public host, header/body/response cap).
  - yt_upload gate: `_yt_init_session`/`_yt_send_bytes`/`yt_upload`.
    Draft ka purana `yt_access_token` aur `_range_next` NAHI liya —
    token/raw draft ke naye version barkarar (overlap sudhaar).
  - ig gate: `_ig_token`/`_ig_wait_finished`/`_ig_publish`/
    `ig_post_reel` + `_ig_sanitize_status`/`_ig_validate_url`/
    `_ig_validate_poll`; phir `ig_post_reel_resumable`.
  - token/analytics/insights gate: `_posting_*` helpers,
    `yt_access_token`/`yt_analytics`/`ig_insights`/`wiring_status`.
- `pipeline/generation_jobs.py`: `posting_plans` hardened version
  (ledger/approval/recheck/host/download contract barkarar, malformed
  state/poster/host/download block, secret redact, partial status).
- `pipeline/meta_token_refresh.py`: poori hardened file
  (`--check` bina issued date network nahi karta).
- `pipeline/youtube_auth.py`: poori hardened file (interface/constants
  current se mile hue verify kiye).
- `pipeline/media_host.py`: poori hardened file (interface/constants
  current se mile hue verify kiye).

## Draft/test ki kamiyaan jo splice par sudhaari
1. yt_upload draft mein purana `yt_access_token`/`_range_next` tha —
   skip kiya, warna token/raw gate ulta ho jata.
2. `ig_insights` blank/whitespace token `_ig_token` se pass ho raha
   tha — `_ig_token` ab strip karke blank par `None` deta hai.
3. `test_posting.py` media_id `"m1"` asal IG id jaisa nahi tha —
   digits wala `"12345"` kiya (code ki injection jaanch nahi ghatai).
4. `test_master_checklist.py` fixtures: IG user id `"123"` aur naya
   token 11 char — asal-jaisi lambi id/token kiye (code nahi ghataaya).

## Tests (offline, sab asal run)
- Naya `pipeline/tests/test_posting_apply_batch3_15dec.py`: **27/27 PASS**
  (taale: final OK nahi / 16 Dec / truthy finalOk band; yt/ig/resumable
  dry-run opener-transport zero; malformed tags/js-url/private-url/
  caption block; _request/_raw_request http/private/method/CRLF block;
  range; blank token/media-id injection/basic date; posting_plans
  dry-run download/ig zero; media/meta/ytauth gate).
- `test_posting.py` 18/18, `test_backend_def.py` 30/30,
  `test_upload_telegram_broll.py` 12/12, `test_analytics_reply_p0.py`
  PASS, `test_final_closure.py` PASS, `test_phase13r_closure.py` PASS,
  `test_security_14dec.py` PASS, `test_generate_lifecycle.py` 11/11,
  `test_defect_apply_batch_15dec.py` 19/19,
  `test_defect4_apply_batch2_15dec.py` 17/17,
  `test_master_checklist.py` 18/18, `test_manual_dependency.py` PASS,
  `test_tab_qa_backend.py` 47/47, `test_working_reel_proof.py` 5/5.
- Duplicate top-level def: paanchon badli files mein koi nahi.

## Ab bhi draft / baaki
- Is batch ke listed posting-side drafts mein se koi draft nahi bacha —
  sab splice ho gaye (yt_upload draft ke 2 purane function jaanboojh
  kar nahi liye, upar wajah hai).
- Defect 6 Supabase CAS: ab bhi draft, caller integration adhoora.
- Baaki `MERCURY-DEFECT4-*-GATE` drafts (analytics/guardrails,
  supabase-storage, asset-kaggle, nightly, brand/formats, manifest/
  checklist, commentdm, growth, effect/framewala, safezones/pacing,
  novelty/trends, broll_mockup, p0/real-photo): draft hi hain.
- Phase 2/3 runtime: nahi. Laptop push/CI: nahi hua.

## Laptop copy list (is batch se)
`pipeline/posting.py`, `pipeline/generation_jobs.py`,
`pipeline/meta_token_refresh.py`, `pipeline/youtube_auth.py`,
`pipeline/media_host.py`,
`pipeline/tests/test_posting_apply_batch3_15dec.py`,
`pipeline/tests/test_posting.py`,
`pipeline/tests/test_master_checklist.py`
(+ batch 1/2 ki files agar abhi tak copy nahi hui).
Phir laptop par upar wale tests, Rishabh ke naam commit, Rishabh khud
push, exact-SHA CI. Posting 17 Dec 2026 se pehle nahi, tab bhi final
OK par hi.
