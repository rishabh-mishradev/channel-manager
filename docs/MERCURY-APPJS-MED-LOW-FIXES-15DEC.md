# Mercury draft — app.js MED-10/11 + LOW-13–16 fixes (15 Dec 2026)

Gap: `docs/MERCURY-APPJS-REVIEW-15DEC.md` ke bache point MED-10, MED-11,
LOW-13, LOW-14, LOW-15, LOW-16 (SEV fixes pehle draft ho chuke the,
`docs/MERCURY-APPJS-SEV-FIXES-15DEC.md`). Asal code se verify: saare 6
point abhi bhi maujood the — `importMetrics` title-only match,
`queueGeneration` active list mein terminal state nahi, `ensureToken(force)`
`expiresAt:0` likhta tha, ek hi `mgmtSyncBackup` slot, `saveAuth`/
`setBaseline`/`setBaseSnap`/`setSyncState` storage fail chup, 8 form
double-submit guard bina.

Mercury: 3 round, kul ~61k token (11,222 length-khaali + 32,241 + 5,670 +
16,834). Round 1 chook: `row.channel` invent (CSV map mein channel tha hi
nahi), channel+date dono filter nahi, `rotateBackup` rotation galat
(purana backup3 bacha raha tha), form guard sync par turant re-enable,
LOW-13/15 adhoora. Round 2 reject: `p.publish_time` invent field,
`normT` recursion, LOW-13 placeholder, rotation phir galat. Round 3 core
helper sahi, par `posts`/`stripSuffix`/`showToast`/`isEligible` invent naam
aur MED-11 adhoora — Muse splice mein asal naam/anchor par sudhaara.

## Draft patches (asal anchor ke saath, /tmp splice mein prove)

- **MED-10** `CSV_HEADER_MAP` mein `"channel":"channel"`,
  `"channel name":"channel"`; naye `_metricChannel` (SnapBakchod/bakchod/
  snap → snap, RamTech → ramtech, FrameWala/editing → editing) aur
  `_metricDate` (ISO prefix ya "12 Dec 2026" → YYYY-MM-DD, junk → "").
  `importMetrics`: candidate = title ya SEO-suffix-strip title match;
  channel ho toh `x.channel` filter, date ho toh
  `_metricDate(x.posted_at||x.scheduleDate||x.created)` filter — dono
  ek saath. Exactly 1 → import; >1 → `ambiguous++` skip (pehle chup-chaap
  pehla match le leta tha); toast mein ambiguous ginati saaf.
- **MED-11** `queueGeneration` active list mein
  `Uploaded/Generated/Ready` jude; bypass sirf `opts.regenerate===true`
  par, woh bhi sirf in teeno terminal state ke liye.
- **LOW-13** module flag `forceRefresh`; `refreshAuth` early-return
  `!forceRefresh&&...`; `ensureToken(force)` ab stored `expiresAt:0`
  nahi likhta, flag set karke refresh, `finally` mein clear. Dusri-tab
  naya-token check barkarar.
- **LOW-14** `rotateBackup(side,data)`: backup2→backup3, backup→backup2,
  naya→backup; khaali slot remove, "" nahi. Dono write site
  (`backupLocal`, latest-wins wala) helper par. Logout cleanup list mein
  `mgmtSyncBackup2`,`mgmtSyncBackup3` jude.
- **LOW-15** `safeSetSilent` (bool, toast nahi — sync path spam na kare);
  `saveAuth` → `safeSet` (user-initiated, toast sahi);
  `setBaseline`/`setBaseSnap`/`setSyncState` → `safeSetSilent`.
  `saveFlags` pehle se `safeSet` tha, unchanged.
- **LOW-16** `withSubmitGuard(formId,handler)`: inFlight par dusra submit
  `preventDefault`+return, submit button disable, async promise settle
  par finish, sync par `setTimeout(finish,0)` (usi tick double-click
  ruke). Lage: postForm, replyForm, trendForm, shayariForm, cloudForm,
  cloudLoginForm, seoForm, chatForm — handler body/closing unchanged.
  Line ~2144 dynamic form excluded (static id nahi hai).

## Jaanch (offline, /tmp copy splice)

- `node --check` SYNTAX_OK.
- Muse probe **23/23 PASS**: channel naam/id/unknown, date ISO/long/junk,
  duplicate title bina saboot ambiguous, channel se disambiguate, date se
  disambiguate, SEO-suffix single, MED-11 terminal+regenerate src pin,
  `expiresAt:0` write gayab, backup rotation 3-write order, logout
  cleanup, safeSetSilent bool, saveAuth/setSyncState routing, double
  submit blocked + tick baad re-enable.
- Repo JS tests splice copy par: auth-refresh 6/6, tab-qa-frontend
  28/28 (pehle 27/28 sirf splice copy mein sw.js na hone se),
  generate-lifecycle 6/6.

## Apply-ready

Haan, draft ke roop mein. Shartein: apply samay asal `app.js` dobara padh
kar splice (Phase 3 apply batch saath chal raha hai), `deploy/app.js`
par wahi dohrana, poori JS suite chalana, browser load jaanch apply ke
baad. Dhyaan: MED-10 vyavhaar badla hai — duplicate title bina
channel/date column ke ab import nahi hoga, ambiguous skip toast aayega;
ye jaan-boojh kar hai, owner ko batana hoga.

Asal pipeline apply nahi kiya. Koi workflow run/deploy/post/push/network/
secrets nahi hue, posting taale band hain.

Agla gap: WP5-8 splice lane, ya app.js review ke bache speculative point
(S1 backend gate saboot, S2 clock-skew) — woh asal code jaanch maangte
hain, draft se nahi honge.
