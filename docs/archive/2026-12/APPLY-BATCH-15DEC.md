# Apply batch 15 Dec 2026 (VM copy, laptop repo untouched)

## Inventory sach
- `docs/MERCURY-*15DEC*.md`: 115 files. Corrected/duplicate rounds ek fix ginne par ~75 alag vishay. Zyadaatar sirf draft hain, asal pipeline mein jude nahi the.
- Is batch se pehle applied sirf guardrails atomic `_save` tha (VM copy).

## Is batch mein asal pipeline mein applied (verify karke, andha nahi)
Order ChatGPT Next Bulk ke hisaab se:
1. **Defect 1+2** `pipeline/comment_dm_engine.py` + `pipeline/nightly_run.py`: timeout/5xx/reset = `outcome_unknown`, retry band (`already-outcome_unknown`); 4xx = `failed` retryable. `persist(state)` network se pehle `attempting` par, phir nateeje par; persist fail = network call nahi. Nightly `client.upsert` persist ke roop mein jud gaya.
2. **Defect 7** `pipeline/guardrails.py`: corrupt ledger fail-closed (quarantine `.corrupt.<ts>.bak`, `can_publish` false, `record_publish` raise, ginati zero reset nahi); unique tmp (`mkstemp`) + cleanup; save fail par memory rollback. Purana atomic `os.replace` barkarar.
3. **Defect 3** `pipeline/ramtech_p0.py`: `privacy_masked=True` flag akela bypass nahi — asal text mein PII = blocked; scan fields badhe (hook_line/cta/thumbnail_title/on_screen_text/lyrics/lines/visual_prompt/image_prompt), channel normalize.
4. **Defect 5** `pipeline/generation_jobs.py`: `_run_song` `limit=40` hata, `_run_reel` song lines `limit=6` hata — dono `limit=None`, long video mein har line. Teaser `song_video._segments_for` pehle se 30s window kata hai, chhua nahi.

## Tests (offline, network nahi, posting taale code mein band)
- Naya `pipeline/tests/test_defect_apply_batch_15dec.py`: **19/19 PASS** (gate test mein mock, asal locks untouched).
- `test_analytics_reply_p0.py` PASS, `test_posting.py` 18/18 PASS, `test_song_two_mp4.py` exit 0.
- `test_ramtech_p0.py` pehle FAIL hua kyunki purana test hi `privacy_masked` bypass ko sahi maan raha tha; test sudhaara (flag+asal PII blocked, masked text pass), ab PASS.

## Ab bhi sirf draft (applied NAHI)
- **Defect 6 Supabase CAS**: drafts (`MERCURY-DEFECT6-*`, `MERCURY-CAS-ATOMIC-15DEC.md`) — caller integration/row-pinning adhoora, is batch mein nahi lagaya. Exact kami: asal `supabase_sync.py` mein CAS/`SupabaseConflictError` nahi, caller rebase integration verify nahi hua.
- **Defect 4 creative/silent audio**: kai apply-ready-looking drafts (media_probe/dry_run/concat/loudnorm/run_*/thumbnail/image/reel/song/caption) — is batch mein nahi lage, agla batch yahi hona chahiye, ek-ek karke asal code splice + test ke saath.
- Baaki saare `MERCURY-DEFECT4-*-GATE-15DEC.md` hardening drafts (posting/ig/yt/token/media_host/analytics/supabase-storage/asset-kaggle/nightly/brand/formats/broll/clip/manifest/checklist/commentdm/growth/effect/framewala/safezones/pacing/novelty/trends): draft hi hain.
- Phase 2/3 bulk: assignment/draft star par, runtime nahi.

## Laptop par le jaane ka exact next step
1. VM se ye 6 files laptop repo `channel-manager/pipeline/` mein copy karo: `comment_dm_engine.py`, `nightly_run.py`, `guardrails.py`, `ramtech_p0.py`, `generation_jobs.py`, `tests/test_defect_apply_batch_15dec.py` (+ sudhra `tests/test_ramtech_p0.py`).
2. Laptop par `python pipeline/tests/test_defect_apply_batch_15dec.py` chalao.
3. Rishabh ke naam commit, Rishabh khud `git push`, phir exact-SHA CI dekho.
4. Posting taale band rakho: 17 Dec 2026 se pehle kuch nahi, uske baad bhi sirf final OK par.
