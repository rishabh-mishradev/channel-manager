# Mercury draft — app.js MED-10/11, LOW-13–16 fixes (15 Dec 2026)

Gap: docs/MERCURY-APPJS-REVIEW-15DEC.md ke bache point; asal app.js mein verify kiya — importMetrics sirf title match, queueGeneration terminal job par duplicate, ensureToken(force) refresh se pehle expiresAt:0 likhta tha, mgmtSyncBackup ek slot, saveAuth/setBaseline/setBaseSnap/setSyncState/saveFlags safeSet fail chup-chaap, 7 form double-submit bina guard.

Mercury: round1 (saare 6) length par kata (29,604 token, jawab 273 char). Round A MED-10/11/LOW-13 (21,006 token, probe hissa kata), round B LOW-14/15 (20,864 token, LOW-15 beech mein kata), corrected round C LOW-15/16 asal code ke saath (2,718 token, poora). Chook pakdi: MED-11 mein opts.regenerate truthy (sakht !==true kiya), MED-10 channel sirf code match (CHANNELS naam match joda, publish_time sirf ISO date par), LOW-15 mein boolean return gayab + setBaseSnap choota, LOW-16 sync handler release turant hone se double-click phir bhi chal sakta tha (600ms release delay), form stub par dataset crash (defensive guard), seoForm async wrapper se handler defer (sync wrapper kiya). Final patches Muse splice hain, Mercury dhaanche par.

## Patches (app.js, deploy/app.js par wahi dohrana)
1. MED-10: CSV_HEADER_MAP mein channel/platform; importMetrics candidates -> channel (code ya CHANNELS naam)/platform/publish ISO-date se disambiguate; ambiguous row skip + toast ginati; seen Set se ek post ek import mein ek baar.
2. MED-11: queueGeneration mein Uploaded/Generated/Ready terminal dedupe; naya job sirf opts.regenerate===true par. QAFailed/Blocked terminal nahi — dobara banana allowed hai.
3. LOW-13: refreshAuth(force) parameter, force par early-return bypass; ensureToken expiresAt:0 kabhi nahi likhta — purana auth refresh fail par barkarar.
4. LOW-14: pushSyncBackup(side,data) helper — mgmtSyncBackup latest object compat + mgmtSyncBackupRing zyada se zyada 3 copy; quota fail par sabse purani gira kar retry, phir false (sync kabhi nahi rukta). Dono backup jagah helper se.
5. LOW-15: saveAuth/setBaseline/setBaseSnap/setSyncState/saveFlags safeSet + boolean return + fail par console.warn (dohra toast nahi).
6. LOW-16: _guardForm/_releaseForm — postForm/replyForm/trendForm/shayariForm/cloudForm/seoForm sync guard + 600ms release delay, cloudLoginForm async finally release; submit button disable; dataset na ho toh guard allow (crash nahi).

## Jaanch
/tmp copy splice, node --check SYNTAX_OK, offline probe 24/24 PASS (MED-10 channel-naam/ambiguous-skip/date, MED-11 Ready/regenerate sakhti, LOW-13 marker, LOW-14 ring/quota, LOW-15 boolean, LOW-16 guard/delay/wiring). Patched copy par JS suite: app-cas 10/10, auth-refresh 6/6, chotu 24/24, mercury-bughunt 18/18, quality100 110/110, tab-qa-frontend 28/28 PASS; generate-lifecycle 5/6 — ye fail patched copy aur asal app.js dono par hai (parallel apply batch ke naye QAFailed lifecycle se test purana pada hai, is draft se sambandh nahi). Asal pipeline apply nahi kiya (Phase 3 apply batch chal raha hai, app.js saath badal raha hai), browser load jaanch apply ke baad hogi.

Apply-ready: haan draft ke roop mein, shart — apply samay asal file dobara padh kar splice + deploy/app.js dohrana + JS suite chalana. Note: ring mein poori db ki 3 copy storage quota dabaa sakti hai; quota fail par helper khud purani gira deta hai.
Agla gap: app.js review ke speculative S1–S5 jaanch, ya SEV+MED/LOW dono draft ka apply lane.
