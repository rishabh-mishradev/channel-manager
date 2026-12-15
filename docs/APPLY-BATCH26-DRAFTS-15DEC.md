# Apply Batch26 — 15 Dec 2026

10 Mercury draft asal code se verify karke jude; invented/galti wala hissa saboot ke saath reject. Laptop/push/deploy/post kuch nahi. Posting taale band (`POSTING_ENABLED: "false"`, `POSTING_NOT_BEFORE: "2026-12-17"`).

## Kya juda
1. **Provider-quota wiring (lane A)** — nightly mein image-kind quota gate: free photo key/quota na ho toh `WAITING_FOR_FREE_QUOTA` intezaar, paid fallback kabhi nahi, strict-bool availability, secret summary mein nahi. Reel/song/thumbnail dispatch untouched. Purana `test_tab_qa_backend` naye sachhe hisaab par sakht likha (3 chale + 1 waiting = 4).
2. **Kaggle model cache (lane A)** — dataset slug set ho toh `datasetDataSources` wired, unset/blank par purana raasta, galat slug fail-closed bina network, auto-band cell barkarar.
3. **Archive enable path (lane B)** — `ARCHIVE_DRY_RUN="true"` (exact string) jaanch: network/manifest zero, dry-run enabled par bhi jeet-ta hai, secret file fail-closed, dohra archive nahi, fail par sachha status READY nahi rukta. `ARCHIVE_ENABLED` workflow mein band hi hai — enable owner ka faisla.
4. **Netlify legacy guard (lane B)** — `publish="."` hata: `publish="deploy"` + ignore + jaan-bujh kar fail command, root/deploy parity byte-barabar, Cloudflare deploy untouched. Draft ka rename-to-.disabled reject (parity/allowlist toot-ta).
5. **Weekly seed content (lane C)** — har seed ko non-empty script/title, imaandaar placeholder (nakli content daava nahi), FrameWala final naam, week ke andar/baahar repeat nahi, deterministic + idempotent, purana post backfill/overwrite nahi.
6. **Song full structure (lane C)** — explicit target par section plan (mukhda/antara/chorus), teaser alag structure, BPM/variant validation. Draft ka auto-171s default **reject**: 60s ab bhi 60s, ACE contract unchanged.
7. **Analytics threshold calibration (lane D)** — per-channel threshold asal data se, kam sample par daava nahi, null metric kabhi 0 nahi (asal 0 barkarar), stale/age-unknown bahar, views/reach alag, dashboard mein thresholds.
8. **Competitor research loop (lane D)** — research digest technique-only (title copy nahi), secret scrub, caps/dedupe, 100-video saboot bina seekh ka daava nahi, digest dynamic prompt mein capped+scrubbed inject.
9. **Voice pace profile (lane E)** — Snap shayari asal pace profile + misra thahraav, synth wiring (spasht rate override), Devanagari ZWJ/ZWNJ barkarar, draft ke invented channel naam reject, FrameWala/RamTech par shayari profile nahi lagta.
10. **Prompt history growth (lane E)** — prompt hash cap 500, hook cap 60, haal ke hash barkarar (novelty suraksha kamzor nahi), junk/ajnabi entry saaf, carried fallback haal ki copy.

## Suite
Python **191/191 file PASS** (8 parallel timeout sequential PASS, jisme `test_tab_qa_backend` quota-gate hisaab sudhaar ke PASS), JS **21/21 PASS** (20 `.test.js` + 1 `.mjs`), naye lane test 15+11+17+24+29=96 PASS, secret scan **exit 0**, root/deploy mirror byte-identical, taale band.

## NOT VERIFIED
Live Kaggle dataset cache run, archive asal Telegram send (dry-run hi jaancha), Netlify asal build par ignore vyavhaar, asal analytics data par threshold, competitor research ka performance asar, awaaz pace asal sunai (listening test baaki), Windows laptop, CI exact-SHA.
