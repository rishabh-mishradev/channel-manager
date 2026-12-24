# Fix 15 Dec 2026 — checklist-ops env + CSP workers.dev + FrameWala brand

Scope sirf: `.github/workflows/checklist-ops.yml`, `_headers`,
`pipeline/brand_bible.json`, ye doc. Posting kuch nahi khula.

## 1) checklist-ops.yml
- Step env mein 6 secret pass (sab `${{ secrets.X }}` placeholder,
  value kahin hardcode nahi): `IG_TOKEN_SNAP`, `IG_TOKEN_RAMTECH`,
  `IG_TOKEN_EDITING`, `META_APP_ID`, `META_APP_SECRET`,
  `SUPABASE_SERVICE_ROLE_KEY`.
- Wajah: `checklist_ops.py` `IG_TOKEN_<CH>` aur
  `SUPABASE_SERVICE_ROLE_KEY` fallback padhta hai;
  `meta_token_refresh.py` `META_APP_ID`/`META_APP_SECRET` padhta hai.
  Bina env pass kiye token jaanch khaali chalti thi.
- Cron pakka (UTC → IST +5:30): `30 3 * * *` = 09:00 IST roz;
  `0 18 * * 0` = Sunday 23:30 IST. `workflow_dispatch` bhi hai.
- Posting locks BAND hi hain: `POSTING_ENABLED=false`,
  `POSTING_NOT_BEFORE=2026-12-17`, `TELEGRAM_ALERTS_ENABLED=false`,
  `ARCHIVE_ENABLED=false`. `permissions: contents: read` hi hai.
- Dhyaan: `META_APP_ID`/`META_APP_SECRET` GitHub Secrets mein hain ya
  nahi, ye yahan se pakka nahi — na hon toh env khaali aayega aur
  token-refresh jaanch skip/fail-soft hogi; Rishabh ko secret dalna
  pad sakta hai. IG token + service-role secret pehle se daley hue
  maane gaye hain (nightly.yml wahi naam use karta hai).

## 2) _headers CSP
- `connect-src` mein `https://*.workers.dev` joda (Chotu backend
  Cloudflare Worker). Sirf https, sirf connect-src.
- Suraksha: `script-src 'self'`, `default-src 'self'`,
  `object-src 'none'`, `frame-ancestors 'none'` waise ke waise —
  worker se script/img/frame kuch nahi khula.
- RISK (Mercury review ne bhi uthaya): `*.workers.dev` wildcard bada
  hai — koi bhi worker subdomain connect ho sakta hai. TODO: Chotu
  backend ka exact host pakka hote hi wildcard hata kar sirf wahi
  host rakho (jaise `https://<chotu>.<account>.workers.dev`).

## 3) brand_bible.json
- `channels.editing.name`: "Editing Channel" → "FrameWala"
- `channels.editing.handle`: null → "@framewala.editing"
- `updated`: 2026-12-15. Baaki sab field bilkul waisa hi
  (deep-compare se proof: sirf ye 3 field badle).

## Mercury bulk review (mercury.py, mercury-3, 2906 tokens)
- Verdict: GO, blocking issue koi nahi.
- Cron IST conversion sahi; secrets placeholder sahi;
  `contents: read` se write access nahi.
- CSP wildcard risk uthaya — upar TODO mein darj; exact host milte
  hi tang karna hai.
- Service-role + IG token ek ops job mein = halka least-privilege
  risk; job sirf jaanch karta hai, posting band hai, isliye abhi
  chalega. Alag environment/secret scope baad ka optional sudhaar.

## Validation proof (15 Dec 2026, local)
- Saare 5 workflow YAML parse PASS (PyYAML).
- checklist-ops: cron dono exact, 6 env placeholder exact,
  chaaro lock band, hardcode secret 0 — PASS.
- _headers: workers.dev sirf connect-src mein 1 baar, https hi,
  script/default/object/frame-ancestors band — PASS.
- brand_bible.json parse PASS; FrameWala + @framewala.editing;
  Snap/RamTech handle unchanged — PASS.
- Ye local validation hai; GitHub par asal run/deploy abhi nahi hua.
