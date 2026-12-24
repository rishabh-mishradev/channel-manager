# APPLY BATCH 17 — 10 Mercury draft asal code mein jude (15 Dec 2026)

Rishabh niyam: 10 draft ho gaye, pehle apply, phir naye gap. Laptop copy/commit/push is lane mein NAHI hua. Posting taale band (`POSTING_ENABLED: "false"`, 17 Dec 2026 IST floor + final OK).

## Test (poori suite, VM, offline)
- Python **119/119 file PASS** (parallel run mein 3 fail: realworld_analytics import-path asal bug sudhra; laneE + song_two_mp4 sequential dobara PASS — parallel timeout tha)
- JS **12/12 file PASS**, `app.js`/`deploy/app.js` byte-identical
- Secret scan `tools/secret_scan.py --root .` exit 0 (WP8 test ke nakli secret fixture FAKE + todi hui literal se badle, draft doc mein bhi FAKE)

## Kya juda (10 draft)
1. **WP4 Analytics** — naya `pipeline/realworld_analytics.py` + test: strict CSV (missing=None, asal 0=0, views≠reach), 28/90 din, LOW_SAMPLE/DATA_NOT_PROVIDED, winner/flop, IDEA_ONLY experiments. Wrong-channel record ab ValueError (chupchaap filter nahi).
2. **WP5 Creative QA** — naya `pipeline/realworld_creative_qa.py` + test: hook 3 variant, 9 vertical + 3 song horizontal thumbnail manifest, retention 3 alag evidence, BGM seed. Asal thumbnail_engine/safe_zones API se milan; BGM similarity function na ho toh FAIL (NOT VERIFIED, fail-closed); manifest mein `rendering_verified: False`.
3. **WP6 Brand Setup** — naya `pipeline/realworld_brand_setup.py` + test: maujooda profile/banner/poster/highlight assets dims+sha verify, bios parse, IG spec handle/link NOT_VERIFIED, owner approval hamesha. Asal `docs/profile-drafts/` assets validate OK.
4. **WP7 Learning Cycle** — naya `pipeline/realworld_learning_cycle.py` + test: corrected-round status gate (COMPLETED/STOPPED_BY_BUDGET/BLOCKED), NaN/inf budget BLOCKED, forbidden imports nahi. **Seema: ye sirf status gate hai — asal learning cycle/tomorrow-plan/analytics logic apply NAHI hua.**
5. **WP8 Owner Report** — naya `pipeline/realworld_owner_report.py` + test: owner report, RW-01..10 gates, PARTIAL≠launch-ready, secret redact (`sk-` samet), PASS par bhi publish nahi kehta. Nightly mein wire nahi (caller draft mein tha hi nahi).
6. **Real-photo hardening** — `pipeline/real_photo_rules.py` poori replacement + test: homoglyph/leet/chipka/Devanagari painting bypass band, Indian paramparik style block, drawing room/animated conversation/madhubani print saree pass. Seema: style-maujoodgi ab bhi lazmi nahi.
7. **FrameWala variety** — `framewala_variety.py` replacement (10 style × 6 line-variant, purana combo hash barkarar), `effect_recipe.pick_recipe` key-only history band, `reel_factory` fallback `job["variety"]` reuse, `append_history` mein `line_variant` store (asal caller se 60 no-repeat). Nayi Hinglish lines quality owner jaanch baaki.
8. **Official trends** — `official_trends.py` replacement: saved_links allowlist, secret/PII/javascript/NaN drop, asal 0 barkarar, dedupe+bidi saaf, channel/date validation, duplicate query quota nahi jalati.
9. **Snap engine** — `snap_engine.py` replacement + test: comedy ko shayari/song mode nahi, kind="snap" chalta hai, snap_plan mein kind field, topic canonical, cooldown 48 par RuntimeError.
10. **P0 Amal** — `p0_amal.py` replacement + test: teaser max_sec sakht, sha 64-hex, schedule sakht HH:MM, visual channel-kind matrix, alias canonical.

## Files (laptop copy ke liye)
Naye module: realworld_analytics, realworld_creative_qa, realworld_brand_setup, realworld_learning_cycle, realworld_owner_report (pipeline/).
Badle: real_photo_rules, framewala_variety, effect_recipe, reel_factory, official_trends, snap_engine, p0_amal (pipeline/).
Naye test: test_realworld_analytics_15dec, test_realworld_creative_qa_15dec, test_realworld_brand_setup_15dec, test_realworld_learning_cycle_15dec, test_realworld_owner_report_15dec, test_real_photo_hardening_15dec, test_framewala_variety_hardening_15dec, test_official_trends_hardening_15dec, test_snap_engine_hardening_15dec, test_p0_amal_hardening_15dec (pipeline/tests/).
Ye report. Draft docs repo mein nahi jate (pichla pattern).

## Baaki / NOT VERIFIED
- Laptop copy/test/commit, Rishabh push, exact-SHA CI — agla kadam.
- Asal output proof nahi: analytics export, 100 competitor dataset, real thumbnail render/platform spec, BGM audio similarity, learning cycle asal plan, live Trends/YouTube API/quota, asal reel/photo quality — sab NOT VERIFIED.
- Owner faisle: FrameWala naam banam 'Editing Channel' brand_bible drift, RamTech contact route, nayi FrameWala lines quality, saved_links allowlist se bahar ke field drop honge.
- Koi deploy/post/push/laptop/migration/network/secrets nahi hua.
