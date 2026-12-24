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

## #11 Token refresh (manual — koi cron nahi)
Long-lived token ~60 din. Code 45 din par refresh karta hai (15 din
buffer), 24h se chhota token refresh nahi hota, expire ho gaya toh
Rishabh ko dobara login karna padega. Run #79 sach: repo mein koi
refresh cron/schedule nahi hai (schedule-off niyam). Nightly summary
ka `meta_token_status` har channel ka due/expired/missing-issued-date
sach dikhata hai; refresh manual chalao.

Secrets (GitHub Secrets / env, code mein kabhi nahi):
`META_APP_ID`, `META_APP_SECRET`, `IG_ACCESS_TOKEN`, `IG_USER_ID`,
`META_TOKEN_ISSUED_AT` (ISO date), `META_LOGIN_TYPE=facebook|instagram`

GitHub Actions mein hafte mein ek baar (workflow file Rishabh ke repo
mein lagegi, #01 ke saath):
```yaml
on:
  schedule: [{cron: "0 3 * * 1"}]   # har Somvaar subah IST ke aas-paas
jobs:
  refresh:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: python pipeline/meta_token_refresh.py --check
        env:
          META_TOKEN_ISSUED_AT: ${{ secrets.META_TOKEN_ISSUED_AT }}
      - run: python pipeline/meta_token_refresh.py --write-env-file /tmp/meta.env
        env:
          META_APP_ID: ${{ secrets.META_APP_ID }}
          META_APP_SECRET: ${{ secrets.META_APP_SECRET }}
          IG_ACCESS_TOKEN: ${{ secrets.IG_ACCESS_TOKEN }}
          META_TOKEN_ISSUED_AT: ${{ secrets.META_TOKEN_ISSUED_AT }}
          META_LOGIN_TYPE: ${{ secrets.META_LOGIN_TYPE }}
      # Naya token /tmp/meta.env mein hai (0600). GitHub Secret badalna
      # haath se ya gh secret set se hoga — token log/chat mein kabhi nahi.
```
Sach ye bhi: GitHub Secret cron khud nahi badal sakta bina PAT ke;
PAT dena hai ya nahi, ye Rishabh ka faisla. Tab tak cron sirf
"refresh due hai" ki ghanti bajayega aur naya token env file mein dega.
Page token long-lived user token se bane toh expiry nahi hoti, par
password/role badle toh toot sakta hai — jaanch phir bhi chalegi.
