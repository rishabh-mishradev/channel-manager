# Code Review: app.js (Channel Manager)

Reviewed 3023 lines. Verified against the stated threat model: posting-gate (Dec 2026 + final-OK), XSS/unescaped HTML, sync data-loss, approval fingerprint integrity, double-submit, localStorage quota/corruption, and crash on malformed data.

---

## CONFIRMED FINDINGS (provable from this file)

### SEV-1 — XSS via unescaped `scheduleDate` / `scheduleTime` in `innerHTML`
**Location:** `postLine()` (used by `renderDashboard`, `renderChannels`, `renderSchedule`, `renderPipeline`, `renderApproval`), plus direct interpolation in `renderApproval` and the kanban card.

```js
const postLine = p => `<b>${esc(p.title)}</b> — ${CHANNELS[p.channel].name} • ${PLATFORM_HI[p.platform]||""}${p.scheduleDate?` • ${p.scheduleDate} ${p.scheduleTime||""}`:""} • ${STAGE_HI[p.status]}`;
```

`p.title`, `p.script`, `p.description`, `p.caption`, `p.analysisNote`, `p.author`, `p.text`, `p.draft`, `p.media_*` are escaped everywhere I traced. But `scheduleDate` / `scheduleTime` are **not** passed through `esc()`, and `_cleanPost()` merely does `String(x.scheduleDate||"")` with no format validation. `migrate()` does not sanitize either. The only place they are validated is `healthCheck()`, which runs at boot and may clear them — but only if auto-fix is on, and a crafted row can be re-injected at any later sync/import.  
**Trigger:** A cloud-synced post (or a hand-crafted backup import) with `scheduleDate: "<img src=x onerror=alert(document.domain)>"`. Opening Dashboard / Pipeline / Approval renders the payload unescaped → script execution in the app origin.  
**Fix:** Escape at render sites, and validate `^\d{4}-\d{2}-\d{2}$` / `^([01]\d|2[0-3]):[0-5]\d$` inside `_cleanPost()` and `migrate()`, dropping invalid values.
**Severity: High** (requires ability to write one row to Supabase `app_state` or trick user into importing a crafted file — both plausible given the app’s sync/import model).

### SEV-2 — Approval fingerprint does not bind to the media actually played
**Location:** `approvalFingerprint()` + `hasMedia()` / `postMedia()`.

```js
const fields=[p.title,p.script, ..., p.media_url,p.video_url,p.audio_url, ..., p.thumbnail_url, ...];
```
`postMedia()` supplies media from `db.generation_jobs` when the post’s own `media_url/video_url/audio_url/thumbnail_url` are empty. `hasMedia()` therefore returns `true` for a post whose only media lives in a job, but `approvalFingerprint()` hashes the post’s *empty* URL fields. The fingerprint then doesn’t bind the displayed/approved media to the approval.

**Trigger:** A post whose generation job completed (media in job queue) but whose post record was never updated with `media_url` — a normal partial-sync situation. `markApproved()` succeeds, but the stored fingerprint cannot be verified against any concrete media URL server-side.
**Fix:** Materialize the job-derived URLs into the post record before computing the fingerprint, or include the resolved job’s `id`/media fields in the fingerprint input.
**Severity: High** — undermines the “approval binds to exact SHA-256” invariant.

### SEV-3 — Approval fingerprint can go stale after approval; no invalidation path
**Location:** `markApproved()`, `window.approvePost`, `window.movePost`, `window.stepPost`.

The fingerprint is a hash of mutable fields (`title`, `script`, `description`, `caption`, `rights`, `source`, `scheduleDate/Time`, URLs, …). After approval, nothing clears `approval_fingerprint`/`approval_status` when those fields change (e.g., user edits the title in the UI, or a sync replaces the media URL). If the backend trusts the stored digest without re-hashing the *current* media/content, a post can be posted against a fingerprint of older content.
**Fix:** Add a post-approval mutation guard that resets `approval_status`/`approval_fingerprint` when any fingerprinted field is edited or when media changes; or have the backend recompute the SHA from the live asset on every posting attempt (recommended, and likely already intended).
**Severity: High** (integrity of the approval gate).

### SEV-4 — Boot-time localStorage corruption silently resets data to `seed()`
**Location:** app startup:

```js
try { const _raw=localStorage.getItem("mgmtAppV1"); db = migrate(JSON.parse(_raw)); ... }
catch { db = seed(); }
```

If `mgmtAppV1` contains truncated/partial JSON (crash mid-write, out-of-quota partial write, manual tinkering), the catch discards the original string permanently. Every later `save()` overwrites storage with the fresh seed. No quarantine, no backup, no diagnostic.
**Fix:** In `catch`, stash the raw string into `mgmtCorruptBackup`, toast, and attempt a salvage parse (e.g., `JSON.parse` at a truncated boundary).
**Severity: High** (data loss with no recovery path).

### SEV-5 — Sync conflict resolution trusts client clocks and only keeps one “losing” backup
**Location:** `syncOnce()`:

```js
const localChanged=!baseline||baseline.local!==localAt;
const cloudChanged=!baseline||baseline.cloud!==cloudAt;
if(localChanged&&cloudChanged){ ... save losing side to mgmtSyncBackup ... }
if(cloudAt>localAt||cloudBinaSamay){ db=migrate(cloudData); ... }
```

* `updatedAt` is set by `save()` using `new Date().toISOString()` — the device clock. A device with a fast clock (or a manipulated clock) wins even if its content is older, and *newer* local work is discarded (only moved to the single `mgmtSyncBackup` slot).
* `mgmtSyncBackup` holds exactly one snapshot — the next conflict overwrites it. If you have multiple devices and successive conflicts, earlier losing copies are lost.
* On first-ever sync, `baseline` is null, so the conflict branch always fires, but the code still unconditionally takes the newer side. If cloud has any timestamp (even an old seed), it overwrites richer local work; the local copy is merely stored in backup.

**Fix:** Use a server-assigned monotonic revision (e.g., read the row’s `updated_at` back after write and use that for comparisons; or maintain a per-device change counter). Keep a small ring buffer of conflict backups, not one.
**Severity: High** (data-loss path, documented in the app but still destructive).

### SEV-6 — Unescaped channel key in `nightlyAnalyticsCard()`
**Location:**

```js
${a.channels?Object.entries(a.channels).map(([ch,v])=>part(ch+" YouTube",v.youtube)+...).join("")
```

`part(label, v)` interpolates `label` into HTML without `esc()`. The keys of `a.channels` come from synced/imported `nightlyAnalytics` data, which is untrusted (cloud row or nightly-pack JSON). A malicious `channels` key (`"<img src=x onerror=...>"`) executes when the Analysis tab renders.
**Fix:** `part(esc(label), v)`.
**Severity: Medium** (requires crafting the cloud `nightlyAnalytics` object).

### MED-7 — `mediaShaHex()` fallback to `assetRegistry` can bind the fingerprint to stale media
**Location:**

```js
const hit=[...reg].reverse().find(e=>e&&(e.job_id===p.id||e.post_id===p.id));
```

This picks the *latest* registry entry for the post/job regardless of whether the post’s current `media_url`/`generation_lifecycle` changed. If `asset_sha256` is absent on the post (e.g., after a media URL swap) the fingerprint silently reverts to the old asset’s digest.
**Fix:** Only use registry fallback when the post’s own media fields match the registry entry’s URL/expiry; otherwise return `""` and block approval.
**Severity: Medium.**

### MED-8 — No post-approval mutation guard (see SEV-3) also allows re-approval after edits
`window.approvePost` recomputes a fresh fingerprint and overwrites the old one even if the content changed post-approval. If the workflow intends “approval is the immutable final OK for this exact content”, approval should be blocked when a fingerprint already exists and differs from the recomputed one, unless explicitly re-approved.
**Severity: Medium.**

### MED-9 — Corrupted cloud row can wipe local state
`syncOnce()` adopts `cloudData` whenever `cloudAt > localAt`, then `db=migrate(cloudData)`. If the cloud row’s `data` is valid JSON but degenerate (e.g., a seed written by a broken device, or `{"posts":[]}` with a fresh timestamp), the local app is replaced by the empty seed and immediately pushed back to cloud — destroying the real data. There is no sanity check (e.g., minimum content, shape, or a “is this a seed?” heuristic) before adoption.
**Fix:** Validate payload richness (posts count, non-seed marker) before accepting cloud as truth; keep the local copy in the backup slot.
**Severity: Medium-High.**

### MED-10 — `importMetrics()` matches on title only; duplicate titles cause wrong metrics
Candidates are matched by exact title (with one SEO-suffix fallback). Two posts with the same title (allowed by the model, explicitly encouraged via “naya angle” clones) will both receive the same CSV numbers.
**Fix:** Match by title + channel + publish date when available.
**Severity: Low-Medium.**

### MED-11 — `queueGeneration()` allows re-enqueueing completed jobs
The active-job dedupe list is `["Queued","Running","Rendered","WaitingFreeGPU","WaitingFreeQuota"]`. A job in `Uploaded`/`Generated`/`Ready` is not “active”, so clicking “Reel banao” again enqueues a duplicate job for the same content.
**Fix:** Treat `Uploaded`/`Generated` as terminal for dedupe unless an explicit “regenerate” intent is confirmed.
**Severity: Low-Medium.**

### LOW-12 — `togglePostingFinalOk()` has no client-side date guard
**Location:**

```js
function togglePostingFinalOk(){ const on=db.postingFinalOk!==true;
 if(on && !confirm("Final OK dein? 16 Dec 2026 ke baad approved post khud post honge.")) return;
 db.postingFinalOk=on; save(); renderAll(); ... }
```

The toggle can be set to ON before 2026-12-16. This is safe *only if* the backend enforces the floor (the comment asserts it does). If the backend check is missing/buggy, this UI would silently permit early posting. Recommend the frontend also refuse to enable before the date (belt-and-suspenders).
**Severity: Low** (defense-in-depth gap, not exploitable from this file alone).

### LOW-13 — `ensureToken(force)` mutates stored `expiresAt:0` before refresh succeeds
If the refresh then fails on a flaky network, the auth state is left expired and the user must re-login even though the old token was still valid. Minor UX annoyance.
**Fix:** Only flip the expiry after the refresh returns a new token.
**Severity: Low.**

### LOW-14 — Single backup slot `mgmtSyncBackup` is overwritten on each conflict
Only the most recent losing side survives. After N conflicting merges, N−1 older copies are gone.
**Severity: Low** (by design, but worth calling out).

### LOW-15 — `saveAuth`, `setBaseline`, `setSyncState`, `saveFlags` ignore `safeSet` failures
Quota errors in these paths are silently swallowed (except `save()` and `safeSet`’s own toast). Auth not persisted → refresh loop; baseline not persisted → phantom conflicts on next sync.
**Severity: Low.**

### LOW-16 — Form double-submit (Enter / double-click) is not disabled
`postForm`, `trendForm`, `shayariForm`, `replyForm`, `cloudForm`, `seoForm` can each be submitted twice in rapid succession, creating duplicate entries/duplicate sync writes (sync is single-flight, but form entries are not deduped).
**Severity: Low.**

---

## SPECULATIVE FINDINGS (plausible, cannot be proven from this file alone)

- **S1 — Backend timestamp/date enforcement is the entire security boundary for the posting gate.** If the backend (GitHub Actions/nightly) doesn’t hard-fail before 2026-12-16 or when `postingFinalOk !== true`, the gate is open. This file cannot be used to post by itself (verified), but the app’s stated guarantee rests entirely on code not shown here.
- **S2 — Clock-skew based conflict ordering** can cause a stale but newer-timestamped device to win (SEV-5); if any device is offline for a long time with the clock ahead, all later syncs clobber newer work.
- **S3 — `serviceWorker` (sw.js) is registered from the same origin; a compromised or cache-poisoned `sw.js` could intercept/tamper all requests, including sync/auth. Out of scope for this file but part of the overall security surface.
- **S4 — The public `anon` Supabase key and login form mean any user with valid Supabase credentials can read/write their own `app_state` row; the app assumes a single-owner row model. A shared account across devices with two live editors will exhibit last-write-wins data loss on every concurrent edit.
- **S5 — `secretGuard()` regexes may false-positive on ordinary dialogue (e.g., “mera token badalna hai”), blocking Chatot actions; conversely, a more cleverly formatted secret could slip through (e.g., split across lines), though the app never sends chat content anywhere except its own local queue/backend endpoint.

---

## VERIFIED CORRECT (gates that cannot be bypassed from this file)

1. **No client-side posting path exists.** There is no call to any YouTube/Instagram upload API anywhere. `stepPost()` and `movePost()` refuse to set `POSTED` unless the post already carries `posted_url`/`posted_at` (backend confirmation). The only writers are: localStorage, the Supabase `app_state` table, and the AI backend endpoint (which sends only the chat question). The “posting gate” therefore cannot be bypassed from this file; it is enforced by the backend, which is outside this review.
2. **Central format guard is enforced on every pipeline insertion.** `addPipelineItem()` / `guardPush` is the only entry to `db.posts` (plus `_cleanPost` at migrate time). `trendToPipeline`, `useShayari`, `seoToPipeline`, nightly-pack import, and `markWinner` all route through it. `formatViolation()` correctly treats banned-word *mentions of the rule* as non-violations (e.g., “painting BAN hai” passes).
3. **ID/path sanitization is consistently applied at ingestion.** `cleanId` (regex `^[A-Za-z0-9_-]{1,64}$`), `cleanBucket`, `cleanObjectPath`, `safeMediaUrl` block `javascript:`, `data:`, protocol-relative `//`, quotes, whitespace, and `../` traversal from entering `onclick` handlers and `src`/`href` attributes. All inline `onclick` handlers interpolate IDs that passed `cleanId`.
4. **Approval is blocked without media and without a valid 64-hex SHA.** `markApproved()` returns false when `hasMedia(p)` is false or `mediaShaHex()` is empty; red-rights posts are blocked in `stepPost`, `movePost`, `approvePost`, and the approval-walk bot.
5. **Queue / reply / sync double-submit guards are correctly single-flight/deduplicated.** `queueGeneration` skips active jobs of the same post+kind; `approveReply` checks `replyLedger` for sent/attempting keys; `addToQueue` dedupes by normalized text; `syncNow` returns a shared promise; `refreshAuth` is single-flight; refresh-token rotation is handled with a “still mine?” check and `scope=local` logout.
6. **Malformed data handling is generally robust.** `migrate()` normalizes unknown channels to `snap`, coerces status/rights/platform to allowed enums, defaults numeric fields, and filters non-object array entries. `parseCSV()` handles BOM, quoted commas/CRLF, and escaped quotes. `sanitizeQueue/sanitizeFlags/sanitizeAIQueue` guard all custom localStorage JSON.
7. **Toast/chat output uses `textContent`, not HTML** (`toast()`, `chatAdd()`), preventing chat-based injection.
8. **Quota failures in `save()` / `safeSet()` are caught and surfaced** (toast) rather than thrown.
9. **Login/logout cycles properly gate in-flight work**: `sessionGen` increments on logout and every async sync/refresh checks it before applying results.
10. **The PWA/install path has no data interactions** (pure UI).

---

## Suggested Fix Priority

1. Escape `scheduleDate`/`scheduleTime` at every render point; validate format in `_cleanPost`/`migrate` (SEV-1).
2. Make `approvalFingerprint` include the *resolved* media (job-derived URLs) and invalidate on post-approval edits (SEV-2/3, MED-8).
3. Quarantine corrupt `mgmtAppV1` at boot instead of silently seeding (SEV-4).
4. Replace `updatedAt` timestamp ordering with a server-revision/change-counter; keep multiple conflict backups (SEV-5, MED-9).
5. Escape the `nightlyAnalytics` channel keys (SEV-6) and add the same for any other data-derived labels.
6. Add frontend date guard on `togglePostingFinalOk` (defense-in-depth, LOW-12).
7. Terminal-state dedupe in `queueGeneration`; disable double-submit on forms (MED-11, LOW-16).