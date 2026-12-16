# Code Review: Channel Manager (index.html, sw.js, manifest, 5 test suites)

Reviewed scope: all provided files. `app.js` is referenced by tests but not provided, so anything depending on its internal logic is clearly marked.

---

## CONFIRMED FINDINGS

### C1 — HIGH: Posting-lock test is a double false-pass
**File:** `tests/tab-qa-frontend.test.js` — final block (after the `(async () => {…})()` IIFE, last ~8 lines):
```js
const appSrc=require('fs').readFileSync(__dirname+'/../app.js','utf8');
console.assert(appSrc.includes('backendStatusCard')&&appSrc.includes('actions/workflows/nightly.yml')&&appSrc.includes('16 Dec 2026 tak band'),'pipeline status card');
console.log('PASS pipeline status/trigger card + posting taala dikhta hai');
```
**Why it is a false-pass:**
1. `console.assert` in Node logs to stderr but does **not** throw and does **not** set `process.exitCode`. The suite exits `0` and prints `PASS` even if every asserted condition is false.
2. The assertions are **substring-presence** checks on source text. `'16 Dec 2026 tak band'` could live in a comment, a toast string, or dead code and still satisfy the test. Nothing verifies that the date gate actually blocks `approvePost`/`movePost`/`stepPost`, that the UI hides/withholds unlock actions before the date, or that owner-final-OK is consulted.

**Exact fix:** Replace with a real behavioral test in the `vm` harness used by the rest of the file:
- Stub `Date.now()` (or a module-level clock) to `2026-12-15T23:59:59Z` and to `2026-12-17T00:00:00Z`.
- Seed a `READY` post with media + `asset_sha256` (so the media gate passes).
- Call `win.approvePost(id)` / `win.movePost(id,"APPROVED")` at both clocks. Assert `status` stays `"READY"` before the date (and before owner OK) and only transitions after both conditions.
- Also assert the rendering path (`renderApproval`/`renderAll`) does not expose a post/approve control pre-date.
- Use `assert.ok(...)` inside the existing `check(...)` queue, never `console.assert`.

---

### C2 — HIGH: `tests/quality100.test.js` security block (lines 76–90) is a grep, not a test
All "Suraksha" assertions are string-presence checks that cannot fail for behavioral defects:
```js
t("madhav rok",/madhav/i.test(js)&&/delete/i.test(js));
t("key chhupao",/key/i.test(js));
t("service_role rok",js.includes("service_role"));
t("bina haan post rok",/haan/i.test(js));
t("escape html",/escape|textContent/.test(js));
```
**Why false-pass:** A build where `madhav` and `delete` appear only in unrelated comments/toasts passes. `js.includes("service_role")` even *requires* the secret string to appear in the app (likely in warning copy), so the test would fail if the app correctly eliminated it entirely — and it proves nothing about prevention. `escape|textContent` is satisfied by a single `textContent =` assignment anywhere.

**Exact fix:** Delete these checks, or convert each to behavioral assertions using the same harness as `mercury-bughunt.test.js` (e.g., `t.botAnswer("Madhav delete kar do")` → assert `RUKO` + queue unchanged; attempt to leak a key into chat/localStorage → assert clean; attempt `alert(1)`-style payloads through queue/flags → assert sanitized output). The existing B3/B4 suites already do this correctly; quality100 duplicates them ineffectively.

---

### C3 — MEDIUM/HIGH: Service worker can serve stale pre-lock `app.js` offline; no runtime freshness guard
**File:** `sw.js`
```js
const CACHE="mgmt-v18";
...
self.addEventListener("install",e=>{self.skipWaiting();e.waitUntil(caches.open(CACHE).then(c=>c.addAll(FILES)).catch(()=>{}));});
...
self.addEventListener("fetch",e=>{ ... e.respondWith(fetch(e.request)...catch(()=>caches.match(e.request))); });
```
**Why confirmed:** The cache name is a **manually maintained constant**; there is no fingerprint/version marker tied to a build. Fetch is network-first with cache fallback for both navigations and subresources, so:
- A user who opens the PWA **offline** after the deploy gets the old `index.html` → old `app.js` from the previous cache generation indefinitely.
- Nothing verifies the served `app.js` is the current build. The lock (and any UI reflecting it) can therefore present stale/unlocked state offline, exactly the threat-model scenario.
- `activate` deletes old caches only when the new SW actually installs, which requires an online visit — so the stale path persists until then.

**Exact fix:**
1. Derive the cache key from a build artifact, e.g. `const CACHE = "mgmt-" + BUILD_ID;` with `BUILD_ID` injected at build time (or read from a `/version.json` fetched during install). Never hand-bump a constant.
2. Add a runtime staleness check on navigation: in the `fetch` handler for `mode==="navigate"`, after a successful network fetch, compare a header/body marker (e.g., `X-App-Version` or the `CACHE` string embedded in `app.js`) against the cached copy; on mismatch, call `self.registration.update()` and/or purge the old cache immediately.
3. Optionally add an update banner: listen for `controllerchange` in `app.js` and prompt reload — `index.html` currently registers the SW with a bare `.register('/sw.js')` and no update lifecycle handling, so a running tab never learns a new SW exists.

---

### C4 — MEDIUM: No CSP anywhere in the HTML; reliance on invisible server headers
**File:** `index.html` (head, `<meta charset="UTF-8">` … no CSP meta; inline `<script>` blocks at ~line 22 and ~line 148)
**Why confirmed:** Within the provided artifacts there is **zero** Content-Security-Policy (no `<meta http-equiv>`), and the page ships two inline scripts. If the deployed server does not set CSP headers (not shown in scope), any successful XSS in `app.js` (e.g., via `innerHTML` sinks fed by Supabase data or CSV import) runs with full origin privilege, including access to `localStorage` credentials and the `fetch` path used by sync. The threat model lists XSS/CSP; the mitigation is absent from the client files.

**Exact fix:**
- Add a strict CSP meta (and ideally enforce via server headers): `default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; media-src 'self' https:; connect-src 'self' https://*.supabase.co https://*.openrouter.ai https://api.groq.com https://generativelanguage.googleapis.com;` — the `'unsafe-inline'` is required only until the two inline `<script>` blocks are moved into `app.js`; do that move, then switch to `script-src 'self'`.
- Re-verify the format/media guards in `app.js` escape attribute values (`"`, `'`, `\``) before injecting into `innerHTML` (see S1 below — not confirmable from provided files).

---

### C5 — MEDIUM: No test coverage for the primary threat (date-gated frontend lock)
**Files:** all five test suites.
**Evidence of absence:**
- No test anywhere stubs a clock to just before/after `2026-12-16` and asserts approve/post behavior changes. (C1’s existing check is the only mention of “16 Dec 2026”, and it is the broken substring test.)
- No test simulates an offline stale `app.js` (old SW cache) and asserts the UI cannot expose unlock controls.
- No test exercises `syncNow`/sync when the backend refuses posting (negative backend gate), asserting the frontend stays locked.
**Why confirmed:** Coverage is enumerated and this scenario is simply not present; the closest is `B2` (conflict) and `B6`/`6` (media/SHA gates), which are unrelated to the date/owner conditions.

**Exact fix:** Add a dedicated suite (or extend `tab-qa-frontend.test.js`) that:
- Injects a controllable clock into `sandbox` (e.g., replace `Date` with a stub).
- Runs `approvePost`, `movePost`, `stepPost`, `renderApproval` at `2026-12-15` and `2026-12-17`, asserting lock vs. unlock.
- Verifies owner-final-OK state (a flag like `nightlyPosting.posting_allowed` or equivalent) is required in addition to the date.
- Verifies SW cache contains a current-version `app.js` after update and that an offline fetch of `/` returns the new build.

---

## SPECULATIVE FINDINGS

### S1 — Medium: Attribute breakout in `mediaPlayerHTML` / URL sinks
`tests/tab-qa-frontend.test.js` asserts `mediaPlayerHTML` rejects `"javascript:alert(1)"`, but never tests quote/attribute breakout payloads (e.g., `video_url: '" onerror="alert(1)'` or `"><script>`). If `app.js` injects these URLs into `innerHTML` without HTML-escaping, stored XSS via Supabase/CSV data is possible. **Cannot be confirmed without `app.js`** — but the test suite’s failure to probe escaping leaves the sink unverified.

### S2 — Low/Medium: `stepPost` trusts local `posted_url`/`posted_at` strings
In `tab-qa-frontend.test.js`, `stepPost` transitions `APPROVED → POSTED` merely because `posted_url` and `posted_at` are non-empty strings. That means the frontend accepts locally-injectable fields as “backend proof.” If `app.js` does no additional verification, a user (or XSS) could mark posts POSTED without backend confirmation. The stated backend gate may enforce on its side, but the client-side trust boundary is weak, and **no test covers the denial case** (backend not confirming → frontend stays APPROVED).

### S3 — Low: `chotu.test.js` rollback/persistence assertions never read back from `localStorage`
Tests mutate the in-memory db via `getDb()` and call `save()`, but then continue operating on the same in-memory object; a buggy `save` that silently drops fields wouldn’t be detected. The `health rollback` test re-checks `posts[0].views` on the same object. A serialization/deserialization round-trip is never verified.

### S4 — Low: `auth-refresh` stub accepts any POST 201
`fetchStub` returns `{ok:true,status:201,json:async()=>[]}` for *any* POST, so the tests never verify the correct resource (`/rest/v1/app_state`), correct body, or server-side merge semantics. Merge/conflict behavior is only indirectly covered by B2 with a hand-built future timestamp.

---

## Residual risk statement (for decision-making)
The provider-gated enforcement (“backend karega”) is the only verified barrier against early posting. The frontend’s date/owner lock is neither implemented-visible, the functionally tested; combined with C3 (stale offline `app.js`) and C1 (false-pass test), the highest real-world risk is a user or stale PWA presenting an unlocked post/approve UI before 16 Dec 2026, leading to a confusing (but backend-rejected) submission attempt. Fix C1+C3 first; then add S1/S2 hardening.