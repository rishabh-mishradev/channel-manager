# Mercury review — generation_jobs/song_video fresh (15 Dec 01:00 IST, 40,046 token)

Verified by Muse in code:
- TRUE (H1): novelty_gate (generation_jobs.py:783) and ramtech_p0.gate (:823) run outside any try/except in run_queued_jobs — one malformed item / gate crash aborts the whole nightly batch, other channels never run.
- TRUE (M2, wording corrected): _lines(item) defaults limit=6 (:74, :449) and the song branch passes those same <=6 lines to song_video.render_song_outputs (:469); _segments_for divides the FULL audio duration by len(lines), so a >6-line song's long 16:9 video shows only the first 6 lyric lines stretched over the whole song — later lines never appear. Content-incomplete, gate still passes.
- TRUE (L2): job_kind free-text heuristic (:68-71) still maps any title/topic/script containing song/gaana/lyrics to kind=song when no explicit kind is set.
- HALF (H2): gate-closed posting_plans does call yt_upload/ig_post_reel (dry-run payload path), but posting.py posters themselves re-check posting_gate/pending-block before any network (verified 00:55 review) — no bypass as wired; safety is delegated, not self-contained in generation_jobs.
- WRONG (M1): temp-host failure does NOT fall through to the placeholder-URL poster — the host branch is an elif in the same chain; on failure entry["instagram"] stays blocked and media_url="" only skips the inner poster call. Blocked reason is preserved.
- HALF (L1): unknown-channel job occupies an enumerate idx slot toward total limit, but _channel_run is only incremented after channel validation, so per-channel quota is not consumed.
Nothing posted; posting locks untouched.

---

Below is the review of `pipeline/generation_jobs.py` and `pipeline/song_video.py`. Findings are ranked by severity. Only what is visible in the shown code is used; behavior of unseen imported modules is evaluated only by how these files call them.

---

## High severity

### H1. Unhandled exceptions in the per-job loop abort the entire nightly run
`pipeline/generation_jobs.py:783` and `:821-836`

In `run_queued_jobs`, the novelty gate and the RamTech gate run **outside any try/except**:

- `:783`: `_nov = _cm.novelty_gate(state, _ch, **_nov_cand)` then `:784`: `if not _nov["ok"]:` — if `novelty_gate` raises (corrupt history in state, transient DB/supabase error, unexpected key shape, `_nov` missing `"ok"`), the exception propagates out of `run_queued_jobs`. Nothing else in the queue runs, no per-item `apply_job_result` is written, and the caller's nightly loop hard-crashes.
- `:823`: `_g = _rp.gate(item)` for a `ramtech` item has the same lack of protection. One malformed RamTech item kills the whole run.

This is the most serious crash path in these files: it is not scoped to the item (so one bad item blocks all other channels in the same run), and it does not leave the failing item in `blocked` — it just disappears from processing.

### H2. Gate-closed path still invokes the real poster functions
`pipeline/generation_jobs.py:1267-1275` (YouTube), `:1323-1327` (Instagram)

When `allowed` is `False` (i.e. `posting.posting_gate` blocked the run), the code still executes:

- `:1267-1275`: `entry["youtube"] = _call_poster(yt, channel, title, description, tags, video_url=media_url or None, video_path=yt_path, privacy="private", today=today, state=state)`
- `:1323-1327`: `entry["instagram"] = _call_poster(ig, channel, media_url or "https://example.invalid/reel.mp4", caption, today=today, state=state)`

`_recheck` (`:1236-1237`) passes unconditionally when `not allowed`, so neither branch is skipped by local code. The only guards are inside the unseen `posting.yt_upload` / `posting.ig_post_reel`. If any poster implementation — a test stub, an older function, or a future change in `posting.py` — does not independently re-check `POSTING_ENABLED`, the 17-Dec-2026 not-before floor, and the final-OK requirement, the post is **published despite a closed gate**. This file does not enforce any of those three conditions itself; it ships the data and the `state` to the poster. To make the gate self-contained here, the `_call_poster` calls should be guarded by `if allowed:` (or the whole poster branch should live behind it). As written, the safety property is entirely delegated to an out-of-scope module.

---

## Medium severity

### M1. Temp-host failure is erased and replaced by a post attempt with a placeholder URL
`pipeline/generation_jobs.py:1306-1327`

When the Instagram temp-host step fails:

- `:1306-1311` sets `entry["instagram"] = {"status": "blocked", "error": "temp host (Litterbox) fail ..."}` and zeroes `media_url`.
- Then `:1312` `if media_url:` is false (media_url is now empty), so the flow falls through to `:1323` `elif "instagram" in plats:`, which calls `ig_post_reel(channel, media_url or "https://example.invalid/reel.mp4", ...)`.

That second call overwrites `entry["instagram"]` with the result of a real poster attempt against `https://example.invalid/reel.mp4`. Consequences:

- The blocked reason (temp host failure) is lost from the plan.
- A bogus network call is made.
- If the poster returns a dict without `error`/`dry_run`/`status:"blocked"`, the post is treated as a success candidate at `:1333-1336`; the `media_id` guard in `_save_publish_result` (`:1067`) prevents an actual duplicate save, but the plan/ledger state is misleading.

### M2. Song-video long MP4 is rendered with only the first 6 lyric lines
`pipeline/generation_jobs.py:449`, `:463`, `:469`

In `_run_reel`, `lines = _lines(item)` uses the default `limit=6` (`:449`). For the `song` branch, `job["lines"] = lines` (`:469`) passes those same 6 lines into `song_video.render_song_outputs`. In `song_video.py`, `_segments_for(lines, audio_dur, window_sec)` (`:170-183`) divides the full audio duration by `len(lines)`; for the long video the window is the full song, but only 6 segments are produced. For a multi-verse song, roughly 80% of the audio plays with lyric overlays that stop at line 6 (the rest of the screen keeps the background only). The full song is still encoded and the gate still passes — the output is not a false “done”, but it is materially incomplete content.

### M3. Unrestricted https download in `_download_media`
`pipeline/generation_jobs.py:1028-1054`

Only a `https://` prefix is checked (`:1032`). There is no allowlist/domain check, no redirect validation, and `urllib.request.urlopen` follows redirects. If a post's `media_url` is attacker-controlled (state compromised, a malicious post record), the runner will fetch arbitrary internal HTTPS endpoints. The bytes are then hashed/approved and used in publish flows. For a private VPC this is a blind SSRF surface.

---

## Low severity

### L1. Per-channel quota consumed before channel validation
`pipeline/generation_jobs.py:723-724` vs `:753-760`

The channel-limit test at `:723` uses `_per_channel.get(_ch, 2)` with the default for unknown channels; the channel-name rejection happens later at `:753`. An unknown channel job consumes one of the day's slots, then gets blocked — starving legitimate jobs in a mixed batch.

### L2. `job_kind` over-classifies text as `song`
`pipeline/generation_jobs.py:68-71`

Any `title`/`topic`/`script` containing the substring “song”, “gaana”, or “lyrics” maps to kind `song`. A promotional reel about a song will be routed into `_run_song`, then blocked at `:184-186` because it has no lyrics/lines. High false-block rate for normal reel content.

### L3. Duplicate-post window in `_save_publish_result`
`pipeline/generation_jobs.py:1076-1086`

`posted_urls`, `status="POSTED"`, and `posted_at` are written before the ledger entry (`:1081-1086`). A crash between `:1079` and `:1085` leaves the post URL persisted but no ledger entry. The next `posting_plans` call will still find `posted_urls[platform]` via `_already_posted` (`:1094-1096`) so the *in-memory* state is safe; the risk is only if the caller persists state between those two writes. Narrow, but worth noting.

### L4. Unused/leaked temp files on non-allowed runs
`pipeline/generation_jobs.py:1250`, `:1343-1347`

`yt_tmp` is cleaned only inside `if allowed:` (`:1343`). In a dry-run (gate closed) that downloads media, the result files are left behind.

---

## Gates that are correct (brief)

- `_done` requires a real, non-empty file (`:97-99`) — no false `done`.
- Song and reel outputs require `ffprobe` acceptance (`generation_jobs.py:205-213`, `:510-518`, `song_video.py:251-254`) — no false pass on filename/size only.
- Upload failure (or a long-MP4 upload failure) downgrades `done` → `rendered` (`:635`, `:673`) — no “uploaded” claim without a URL.
- Fingerprint gate requires `sha256-` prefix before anything else (`:1167-1174`) — missing/FNV fingerprint is blocked even in dry-run.
- `_already_posted` blocks re-publish to a platform already in the ledger (`:1217-1224`).
- `_recheck` re-hashes exact bytes before each delivery (`:1239-1248`) — a changed file blocks that platform.
- Asset-registry failure forces `blocked`, not `done` (`:949-955`) — fail-closed.
- `run_job`’s `media_url`/`media_path` objective `upload_status` are only set after a genuine uploader URL is returned (`:613-620`).

---

## Ranking summary

1. **H1** — whole-run abort from unhandled per-item exceptions (crash path, silent loss of batch).
2. **H2** — closed gate still hands real media + state to poster functions; gate enforcement is not self-contained (posting byPass risk).
3. **M1** — host-failure blocking result overwritten; placeholder-URL poster call (false-pass/log loss).
4. **M2** — long song video renders only 6 lyrics for a full-length song (content incompleteness).
5. **M3** — unbounded https download (SSRF surface).
6. **L1–L4** — quota starvation, kind misclassification, narrow duplicate-post window, temp-file leaks.
