# #05 IG media host + #11 Meta token refresh — tay raasta (13 Dec 2026)

Code: `pipeline/media_host.py`, `pipeline/meta_token_refresh.py`

## #05 Public temp media host
Meta IG container ko ya toh public `video_url` chahiye (Meta khud
fetch karta hai), ya Facebook Login wale app mein resumable upload
(bytes seedha `rupload.facebook.com` ko, public host hi nahi).

Tay kram (`media_host.plan()`):
1. **Resumable upload** — Meta app Facebook Login wala bane toh yahi
   pehla raasta. Host, expiry, link tootne ka jhanjhat nahi.
2. **Litterbox temp host** — bina account/card, 1h/12h/24h/72h direct
   link. Publish `FINISHED` hote hi kaam khatm, file khud ud jayegi.
   Sirf wahi reel dalo jo publish hone wali hai (link jiske paas hai
   woh dekh sakta hai — personal/private video kabhi nahi).
3. **Supabase Storage signed URL** — project (#02) bane tab. Bucket
   private, signed link umar kam se kam 2 ghante, publish ke baad delete.
4. tmpfiles jaisi temp host — sirf backup.

BAN: Cloudflare R2 (card maangta hai), Papa ka B2 (sirf Papa ka),
Google Drive share link (direct video URL nahi, Meta fetch fail),
fbcdn link. URL jaanch `validate_public_url()` se: https, direct
.mp4/.mov, HEAD 200, content-type video/*.

Flow: container banao → `status_code` FINISHED ka intezaar (URL tab
tak zinda rahe) → `media_publish`. Container 24 ghante mein expire.

## #11 Token refresh (manual — koi cron nahi, C39 24 Dec 2026)
Long-lived token ~60 din. Code 45 din par refresh-due maanta hai
(expiry se 15 din buffer), 24h se chhota token refresh nahi hota,
expire ho gaya toh Rishabh ko dobara login karna padega.

**NOT VERIFIED (live):** asal token kab issue hua, GitHub Secrets
mein `META_TOKEN_ISSUED_AT*` set hai ya nahi, aur secret-write ka
asal raasta kabhi live parkha nahi gaya. Code/test sirf raasta
parkhte hain, live umar nahi. Saboot ki ek jagah
`docs/SCHEMA-STATUS.md` hai.

Raasta jo code mein pakka hai (`meta_token_channels.summary_status`,
nightly summary mein):
- `warning_15d` refresh-due se 15 din pehle bajta hai
  (days_left <= 30), expired/due par bhi, aur jab token/issued-date
  missing-invalid ho tab bhi — "umar pata nahi" chup nahi rehta.
- Refresh sirf `META_TOKEN_REFRESH_ENABLED=true` (auto-opt-in) par;
  nightly workflow mein ye `"false"` hai, koi schedule/cron nahi hai
  (schedule-off niyam). Manual chalana ho toh:
  `python pipeline/meta_token_refresh.py --check`
- Naya token summary/log/chat mein kabhi nahi aata — summary mein
  sirf secret **naam** (`secret_update_names`) aate hain. GitHub
  Secret badalna haath se `gh secret set` se hoga; PAT dena hai ya
  nahi, ye Rishabh ka faisla hai, code khud secret nahi badalta.

Secrets (GitHub Secrets / env, code mein kabhi nahi):
`META_APP_ID`, `META_APP_SECRET`, `IG_TOKEN_SNAP` /
`IG_TOKEN_RAMTECH` / `IG_TOKEN_EDITING` (generic raaste par
`IG_ACCESS_TOKEN`), `META_TOKEN_ISSUED_AT` ya per-channel
`META_TOKEN_ISSUED_AT_SNAP` aadi (ISO date),
`META_LOGIN_TYPE=facebook|instagram`.

Page token long-lived user token se bane toh expiry nahi hoti, par
password/role badle toh toot sakta hai — jaanch phir bhi chalegi.
