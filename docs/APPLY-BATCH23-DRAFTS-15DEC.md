# Apply Batch23 — 10 Mercury Draft (15 Dec 2026)

10 draft asal code mein jud gaye. Laptop/push/deploy/post/network/workflow-run kuch nahi.
Posting taale band: `POSTING_ENABLED: "false"`, `POSTING_NOT_BEFORE: "2026-12-17"`.

## Kya juda
1. **posting** — thumbnail magic-bytes+extension mel, symlink/hardlink refuse, sanitize/scrub (gsk/AIza/telegram/userinfo, bidi strip ZWJ barkarar), date saal 2000–2100.
2. **supabase_sync** — numeric-IP/IPv6-mapped loopback band, port jaanch, redact zyada env-naam/token, usage negative clamp, ledger nakli URL saaf (entry barkarar, duplicate guard kamzor nahi), safe path/filename, timezone-aware row chunav.
3. **media_probe** — bahari string scrub, fps fallback, audio container allowlist+codec mel, hardlink refuse, subprocess minimal env+output cap, streams cap, validate cap/range.
4. **secret_scan** — env assignment, URL userinfo, marker comment-context, concat/backtick/Amex/sbp_, saare match, badi/binary warning; false-positive sudhaar ke baad poora repo scan exit 0.
5. **worker_lease** — evil dict/list crash band, owner sakhti (job-id space barkarar), refresh expiry peeche nahi, malformed release False, commit recursive jaanch.
6. **ace-song workflow** — lyrics cap 40 line/8000 char, summary scrub, artifact allowlist, timeout budget 4200s≤75m, timeout par agla phase nahi.
7. **deploy-chotu-worker workflow** — sirf main dispatch, lazmi secret preflight fail-closed, wrangler exact-4-key, test+scan bina deploy nahi (scan deploy-surface par; whole-repo scan ab exit 0 hai, gate badhana owner faisla).
8. **nightly workflow** — sirf main dispatch, SUPABASE preflight FAIL, numpy==1.26.4 pin (requirements-render.txt), timeout/artifact allowlist, pack error, ACE fail par run laal, probe dispatch sakht/schedule tolerant.
9. **deploy-pages workflow** — sirf main dispatch, parity saari 14 deploy file, exact allowlist, JS syntax, secret pattern badhe, token/account preflight, live CSP+nosniff jaanch.
10. **checklist-ops workflow + checklist_ops.py** — sirf main, asal secret preflight, service-role hata, report JSON artifact, nakli hara tick band.

## Suite
- Python **181/181 file PASS** (6 parallel timeout sequential PASS).
- JS **16/16 PASS**, app.js/deploy/app.js identical.
- Secret scan **exit 0** (binary-skip warning stderr par, fail nahi).

## Behaviour owner ko batana hai
- Hardlink/symlink thumbnail/media refuse; extension-content mel lazmi.
- Lyrics 40 line/8000 char se zyada par gaana shuru nahi; phase timeout par backup phase nahi chalega.
- Nightly: SUPABASE secret na ho/pack na bane/ACE fail ho toh run laal; main step 25 min cap.
- Checklist-ops: META_TOKEN_ISSUED_AT/IG token missing-expired par roz run laal (fail-closed iraada).
- Deploy dispatch sirf main se; lazmi secret missing/whitespace par fail-closed.
- Nayi fixture secret-shape FAKE bina CI laal karegi.

## NOT VERIFIED
Asal GitHub/Cloudflare run, live YT/IG/Supabase/Kaggle/HF, Windows laptop, numpy GH runner install, output layout glob mel, main step 25m paryapt, Actions/wrangler pin, stale provider secret delete, META/IG secret asal set hain ya nahi, threshold calibration.
