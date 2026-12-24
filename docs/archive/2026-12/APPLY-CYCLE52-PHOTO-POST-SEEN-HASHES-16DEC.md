# Cycle52 apply — photo-post seen-hashes persistence (16 Dec 2026 ~03:45 IST)

> 03:40 IST 5-min progress check: Mercury Cycle52 (03:38) v12 draft ke
> baad loop todha gaya — ek aur corrected draft NAHI. Draft ke A+B+C
> asal code mein apply, Muse-verify ki 2 kami sudhaar kar, aur draft
> mein missing Python `_rebase_state` union-merge bhi juda.

## UNKNOWN tay (asal code padhkar)
1. **Photo file path:** `_run_image` (generation_jobs.py:534) photo
   `out_dir/<safe_id>.<ext>` par likhta hai aur
   `_done(path, basename, {"route": name})` deta hai — result mein
   `file` = pura path, `artifact` = basename,
   `generation_status: "done"`. Kalpit `photo_path` field kahin nahi.
2. **seen_hashes source:** `_run_image(item, out_dir, env)` aur
   `run_job(item, out_dir, env)` ke paas state NAHI hai;
   `run_queued_jobs(state, ...)` ke paas hai. Isliye persisted
   `state["photoPostSeenHashes"]` runner tak state-wale star se hi
   jayega (item copy mein inject ya run_queued_jobs mein render
   call) — runner ke andar state invent nahi hoga.
3. **Renderer caller:** `render_photo_post` (channel_formats.py:455)
   ka production caller abhi bhi NAHI hai, sirf tests hain;
   `dry_run: True` hamesha. `_DEFAULT_RUNNERS` mein photo_post kind
   nahi hai.

## Apply hua
- `app.js` + `deploy/app.js` (byte-identical): `migrate` mein
  `photoPostSeenHashes` sanitize (64-hex lowercase, dedupe, cap
  1000); `casRebase` mein skip + union-merge, teeno taraf absent
  ho toh key nahi judti.
- `pipeline/supabase_sync.py`:
  - `apply_job_result`: sirf `done` + 64-hex lowercase string
    `novelty_hash` par append; key absent → nayi list; list →
    dedupe+cap1000 (andar ki galat entry saaf); present-malformed
    (None/string/dict) → haath nahi; non-string novelty → ignore,
    crash nahi.
  - `_rebase_state`: union-merge, malformed → SupabaseConflictError
    fail-closed (mediaFingerprints pattern). Ye draft mein tha hi
    nahi — bina iske CAS takkar mein hash kho sakta tha.

## Test
- `pipeline/tests/test_apply_cycle52_photo_post_seen_hashes_16dec.py`
  — 19/19 PASS.
- `tests/cycle52-photo-post-seen-hashes.test.js` — migrate/casRebase.
- `tests/app-cas.test.js` — 10/10 PASS (regression nahi).

## Baaki (agla kadam, draft nahi)
1. Photo-post runner wiring: `run_queued_jobs` star par
   `state["photoPostSeenHashes"]` lekar `render_photo_post(photo_path=
   result["file"], caption, channel, out_dir, seen_hashes=...)`
   call, `status:"ok"` par `novelty_hash` result mein jodkar
   `apply_job_result` tak — tabhi upar wala append asal mein chalega.
   Caption/channel item fields aur kind naam (`photo_post` vs
   `image`+format) pehle tay karna hai.
2. Laptop copy/commit/push (Batch28 ke saath hi baaki hai).
3. Kuch post/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
