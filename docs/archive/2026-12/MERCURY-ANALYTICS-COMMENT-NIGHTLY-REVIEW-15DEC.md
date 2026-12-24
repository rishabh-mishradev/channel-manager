# Mercury review — analytics_api/comment_dm_engine/nightly_run (15 Dec 01:15 IST, 25,936 token)

## Muse verification (code mein jaancha)
- VERIFIED (sabse bada): comment_dm_engine.send_reply timeout/error par ledger entry "failed" kar deta hai — API ne asal mein reply bhej diya ho aur jawab raste mein atka ho, toh agla run dobara bhejega (duplicate reply). nightly_run mein process_approved_replies ke baad state upsert sirf aakhir mein hai, beech crash par sent-ledger kho jayega. Abhi posting_gate dry-run hai, isliye risk taala khulne ke baad ka hai.
- VERIFIED: analytics_api._ig_env aur comment_dm_engine.fetch_recent_comments dono global IG_ACCESS_TOKEN/IG_USER_ID par girte hain — per-channel secret na ho toh dusre account ka data is channel ke naam par aa sakta hai. fetch_ig_comments sirf global token jaanta hai.
- VERIFIED: rate_rule (60s/20-per-hour) sirf ek string hai, process_approved_replies bina throttle saare APPROVED ek saath bhejta hai.
- AADHA: instagram insights fail par insights_error row mein likhta hai (poori chuppi nahi), par normalize ke baad views/likes 0 ban jate hain — flop ranking bigad sakti hai, backoff nahi hai.
- AADHA/GALAT: ensure_reel_job queued/running par dobara seed karta hai par posts mein same-id purani entry hata deta hai, isliye posts mein duplicate nahi; generation_jobs container ki purani entry bachi rehti hai. private_reply ka Graph API daava code se verify nahi hua.
- Posting/upload bypass is batch mein nahi mila, secret hardcode nahi, shell nahi.

---
# Code Review Findings

Scope: `pipeline/analytics_api.py`, `pipeline/comment_dm_engine.py`, `pipeline/nightly_run.py`. Posting context: 3 channels (snap/ramtech/editing), `POSTING_ENABLED=false`, floor 17 Dec — so nothing should e/out. `posting.py` was not provided; where a finding depends on its gate behavior I say so explicitly.

---

## 1. `analytics_api.py`

**F-1 — Medium — Wrong-account pairing in `_ig_env()` (lines 65–73)**
`token` falls back to the **global** `IG_ACCESS_TOKEN` (line 66); `uid` falls back to the **global** `IG_USER_ID` (line 67) before `posting.IG_USER_ID.get(channel)`. If `IG_TOKEN_SNAP` is unset but a global IG token/uid exists for a different account, every fall — `instagram_publishing_limit()` (line 84), `instagram_media_list()` (line 111), `instagram_channel_analytics()` (line 190) — will query/read **the wrong account’s quota and media**. Trigger: env contains `IG_ACCESS_TOKEN` + `IG_USER_ID` from a stale/other account, per-channel secrets not set. Impact: analytics rows labeled e.g. `snap` are actually another brand’s data → wrong winner/flop, wrong publishing-limit check; downstream posting-plan decisions poisoned. The module header correctly says isolation is intended, but the fallback breaks it.

**F-2 — Low — `instagram_channel_analytics()` line 194: hard `posting.IG_USER_ID[channel]`**
Direct dict indexing — `KeyError` if `channel` not in map (contrast with safe `.get` in `_ig_env`). Trigger: any caller passing `"foo"`. Caught by `pull_all_channels`’s try/except (line 280), so no crash in the production loop, but the function itself is fragile and the error is silently downgraded to a generic `"error"` string.

**F-3 — Low — `youtube_analytics()` / `youtube_video_analytics()` don’t bind to a channel (lines 51, 100)**
`ids=channel==MINE` + whatever `YT_OAUTH_ACCESS_TOKEN` is in env. If that token belongs to a different account than the 3 managed channels, data is fetched from the wrong channel but returned without any channel tag (used `pull_all` / `nightly_pack`). The per-channel path `youtube_channel_analytics` is fine; these legacy functions remain importable and are used in tests, but as public API they can silently label foreign data.

**F-4 — Medium — Per-media insight burst with zero backoff and silent zero-fill (lines 200–209)**
For every media in the list (default `limit=25`) a separate `/insights` call fires: up to 3×25=75 insight calls + 3 list calls per nightly run. On any failure (line 207) `vals={}` is silently used and the row still gets normalized — a failed insight becomes `views=0`, `likes=0`, etc. Trigger: IG rate-limit (429) or temporary API error mid-run. Impact: false “flop” ranking (and false “winner” if the competing rows also fail), quota burn, and no retry/backoff.

**F-5 — Low — `apply_metrics_to_posts` mutates status POSTED→ANALYSED (line 268)**
Any post with `status=="POSTED"` is silently flipped once metrics arrive. Trigger: normal nightly analytics run. Impact: downstream code relying on `POSTED` to mean “actually uploaded” (dedupe, re-post guards, UI) will see the state as ANALYSED — could cause a future auto-post/re-post decision to believe the post was never final. Not a bypass today, but a data-semantics hazard.

**F-6 — Info (not a bug)** `winner_flop` correctly refuses claims with `<6` rows (lines 160–162). `parse_csv_metrics` handles `ValueError` on malformed numbers. Good.

---

## 2. `comment_dm_engine.py`

**F-7 — High — At-least-once duplicate reply on timeout/error (lines 224–263)**
Ledger entry is set to `"attempting"` (**before** the HTTP call). If the call times out (e.g. `urllib` `timeout=60` at line 244, or IG `_request` timeout) *after* the API processed the write, the exception path (line 260) marks it `"failed"` — the actual reply was sent. Next run sees no “sent/attempting” and sends again → **duplicate reply**. Applies to both the YouTube branch (lines 239–245) and the Instagram branches (lines 249–257). The module’s own promise (“duplicate rok”, line 6 docstring, line 199) is violated. Trigger: any packet loss/timeout on the send. Impact: spam/duplicate comment replies on the target account.

**F-8 — Medium — Global-token fallback fetches *another account’s* comments (lines 95, 119, 124)**
`fetch_ig_comments` uses only global `IG_ACCESS_TOKEN` (line 95). `fetch_recent_comments` prefers `IG_TOKEN_<SUFFIX>` but falls back to global `IG_ACCESS_TOKEN` (line 119) and global `IG_USER_ID` (line 124). If per-channel secrets aren’t all provisioned, comments are fetched from the wrong account but **labeled** with the requested channel name. Trigger: `IG_TOKEN_SNAP` unset, global token present. Impact: nightly drafts get built from foreign comments; once approval/reply is enabled, replies could go to the wrong account/brand. The comment header says “apne hi account ke taaza comment” — that invariant is not enforced.

**F-9 — Medium — No rate limiting enforced; 60s/20-per-hour is cosmetic (lines 75–76, 197–267, 269–274)**
`build_queue`/`send_reply`/`process_approved_replies` never throttle. If 10+ replies are APPROVED, they all fire in one tight loop (nightly run line 281). Trigger: several approved drafts in state. Impact: rate-limit bans, spam flags on Instagram/YouTube, quota overshoot — directly contradicts the documented “raftaar seema”.

**F-10 — Medium — “Private reply” plumbing is suspect (lines 249–254)**
Instagram Graph has no private reply to a comment; sending to `{uid}/messages` with `recipient={"comment_id": ...}` is not a valid comment-reply path — likely a 400/unsupported error, or if it’s accepted by the API as a DM, it could send a direct message to the wrong person (recipient semantics mismatch). Either way, the action desired in the docstring (“DM sirf is comment ke jawab mein”) isn’t what the code does. Impact: either constant failures (and after F-7, possible retry-burst) or unintended private-message delivery once posting unlocks.

**F-11 — Low — `build_queue` dedupe collapses empty comment IDs (line 51)**
`dedup_key = sha256(f"{channel}:{cid}")` — if `cid == ""` (missing id), all such comments share one key → all but the first are skipped. Trigger: comment payload missing `id`. Impact: silent drop of replies (minor data loss), bypasses the design intent. Not exercised in the happy path.

---

## 3. `nightly_run.py`

**F-12 — High — Reply-send happens before the final state persistence; crash loses the sent-ledger (lines 281 vs 313)**
`process_approved_replies(state)` (line 281) performs sends and mutates `state` ledger entries. The **final** `client.upsert(state)` is at line 313. If the process crashes between the two (OOM, workflow kill, timeout), the “sent/attempting” markers are lost → next run sees `APPROVED` again → duplicate replies (compounds F-7). Also the first upsert (line 220) happens pre-generation, so the sent-ledger is definitely not durable until the very end. No periodic flush after replies.

**F-13 — Medium — `ensure_reel_job` only guards `done`, not `queued`/`running` (lines 132–150)**
The loop skips seeding only if the item exists with `generation_status == "done"` (and not `force`). If a previous run left the test-reel job `queued`/`running` (timeout, restart), this function prepends a *fresh* identical post/job with the same id (lines 147–150) → two jobs with same `test-reel-YYYYMMDD`. `run_queued_jobs` will then execute both → duplicate render/quota, two posting plans. Note: `ensure_song_reel_job` (lines 89–93) handles this correctly; the test-reel path is inconsistent.

**F-14 — Low — `jobs` iteration assumes `generation_status` key always present (line 258)**
`j["generation_status"]` will KeyError if any returned job dict lacks the key (malformed generation result). Caught nowhere in that loop → crash the whole nightly after generation. Realistic only under a bad runner result, but cheap to default.

**F-15 — Info (good)** No shell execution, no subprocess, no dynamic code construction, no hardcoded secrets found anywhere in these three files. `THUMBNAIL_NIGHTLY` gate, artifact fallback path, and missing-secret behavior are safe. `send_reply` does call `posting.posting_gate` (line 220) and `posting._pending_block` (line 214) — *assuming those honor `POSTING_ENABLED=false`* (not inspectable here), no send bypass exists in this module.

**F-16 — Info (good)** `summary["secrets_present"]` only logs booleans (lines 191–193), not values. Telegram alerts send only counts/plans.

---

## Wiring (production callers vs test-only)

**Production entry point for the nightly suite:**
- `.github/workflows/nightly.yml` line 121 → `python pipeline/nightly_run.py` → `nightly_run.run()` (the `__main__` at line 328).

`nightly_run.run()` in production calls:
- `supabase_sync.SupabaseState` (fetch/upsert/merge/renew) — provided secrets.
- `nightly_pack.build_pack` → which imports **`analytics_api.pull_all`/`winner_flop`** (nightly_pack.py lines 25–26) and **`comment_dm_engine.nightly_reply_drafts`** (line 26). So both reviewed modules are genuinely production-called.
- `generation_jobs.run_queued_jobs` / `posting_plans` (generation+planning; the actual render/posting business logic lives in `generation_jobs.py`, not reviewed here).
- `comment_dm_engine.process_approved_replies` (line 281) → `send_reply` → `posting._request` / raw urllib POSTs (currently gated to dry-run if the lock is honored).
- `telegram_alert.send_alert` (production notifications).

**Test-wired only (not in the nightly path):**
- `analytics_api.parse_csv_metrics`, `youtube_analytics`, `youtube_video_analytics`, `instagram_media_list`, `normalize_rows`, `winner_flop`, `pull_all` — imported by `tests/test_master_checklist.py`, `tests/test_tab_followup.py`, `tests/test_analytics_reply_p0.py`.
- `comment_dm_engine.classify/draft_reply/build_queue/send_payload/fetch_ig_comments` — tests/test_master_checklist.py, test_analytics_reply_p0.py.
- `nightly_run.ensure_reel_job / _nightly_thumbnails / run` — `tests/test_working_reel_proof.py`, `tests/test_song_video.py`, `tests/test_tab_qa_backend.py`, `tests/test_backend_abc_14dec.py`.
- `analytics_api` is also pulled transitively by production `checklist_ops.py` (line 116) and `supabase_sync.py` (line 655) — so it is not test-only in general.

---

## Priority order
1. **F-7 / F-12** (duplicate sends; crash windows) — fix by marking ledger durable *before* send + idempotency key with API response, and flush state immediately after reply batch.
2. **F-1 / F-8** (wrong-account data/token fallback) — remove global fallbacks; fail loudly instead.
3. **F-9** (rate limiting) — enforce the documented 60s/20-per-hour.
4. **F-4 / F-13** (quota/duplicate jobs) — backoff and queued/running guard.
5. **F-5 / F-10 / F-3 / F-2 / F-11 / F-14** — hardening.

No upload/posting bypass was found in these three files themselves — everything send-side is routed through `posting.posting_gate`/`_pending_block` (subject to `posting.py` behavior, which was not part of this review).