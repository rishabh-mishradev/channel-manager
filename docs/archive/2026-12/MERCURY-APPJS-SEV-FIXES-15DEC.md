# Mercury draft — app.js review SEV fixes (15 Dec 2026)

Gap: docs/MERCURY-APPJS-REVIEW-15DEC.md ke SEV-1/4/6, MED-7, SEV-2/3, LOW-12 fix draft kabhi bane nahi the; asal app.js mein verify kiya — postLine mein scheduleDate/Time unescaped, _cleanPost bina format jaanch, boot corrupt par seed bina quarantine, nightlyAnalyticsCard label unescaped, togglePostingFinalOk bina date guard aur 16 Dec wala purana text. SEV-5/MED-9 app-CAS lane se pehle sambhal chuka hai, duplicate nahi liya.

Mercury: round1 6,054 token, corrected round 3,326 token. Chook pakdi: round1 Date.parse se 2026-02-31 valid maan raha tha (JS rollover), approvalFingerprint camelCase galat field, postMedia {url,sha} invent (asal {video,audio,thumb,generic}), IST cutoff UTC-midnight galat, test mein sha256: colon. Corrected round bhi invent diff/crypto/require(app.js) le aaya — reject. Final patches Muse splice hain, Mercury dhaanche par.

## Patches (app.js, deploy/app.js par wahi dohrana)
1. SEV-1: _cleanScheduleDate (regex + Date.UTC round-trip, 2026-02-31 reject) + _cleanScheduleTime helpers; _cleanPost inhe use kare; postLine + dashboard next line esc().
2. SEV-6: nightlyAnalyticsCard part() label esc() dono jagah.
3. SEV-4: boot corrupt mgmtAppV1 raw mgmtCorruptBackup mein quarantine (existing overwrite nahi), console.warn, phir seed.
4. MED-7: mediaShaHex registry fallback — post par media url ho toh sirf url-match par; url na ho toh sirf ready/uploaded/rendered lifecycle par job/post id se; warna "".
5. SEV-2/3: approvalFingerprint mein postMedia resolved video/audio/thumb/generic shamil; approvalStale(p) helper; markApproved re-approve par fingerprint badla ho toh false.
6. LOW-12: togglePostingFinalOk ON 17 Dec 2026 IST se pehle refuse (en-CA Asia/Kolkata date compare), confirm/toast/UI text 16 Dec se 17 Dec sudhaara. OFF hamesha allowed.

## Jaanch
/tmp copy splice, node --check SYNTAX_OK, offline probe 12/12 PASS (valid/feb31/xss date, valid/24h time, esc pins, quarantine, approvalStale, reapprove guard, cutoff, resolved-media fp). Asal pipeline apply nahi kiya (Phase 3 apply batch chal raha hai), browser load jaanch apply ke baad hogi.

Apply-ready: haan draft ke roop mein, shart — apply samay asal file dobara padh kar splice + deploy/app.js dohrana + JS suite chalana. Fingerprint formula badla hai, purane approval_fingerprint stale dikhenge aur re-approve band hoga — apply par ye jaan-boojh kar hai, owner ko batana hoga.
Agla gap: apply plan Step 1 WP5-8 splice lane, ya app.js MED-10/11/LOW-13-16 bache point.
