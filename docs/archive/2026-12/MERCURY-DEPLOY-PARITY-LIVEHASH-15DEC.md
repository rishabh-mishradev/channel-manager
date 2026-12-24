# Mercury deploy parity + live exact-hash draft (15 Dec 2026)

Gap asal code se verify: root `app.js/index.html/styles.css/sw.js` aur `deploy/` copy abhi same hain, par `.github/workflows/deploy-pages.yml` parity jaanch nahi karta. Push root file badle aur deploy copy purani reh jaye to deploy purana code jayega, aur live jaanch sirf `grep mediaPlayerHTML` hai jo purane code mein bhi milta hai — jhootha hara tick. Live jaanch exact hash nahi milati, sirf `sleep 10` race hai, HTTP status jaanch nahi, `styles.css/sw.js` live jaanch nahi.

Mercury low ek-ek call do round (4,832 + 16,651 token): round1 chook `manifest.json` invent (asal `deploy/manifest.webmanifest` hai), token Pages jaanch gayab, account env gayab, root gayab par skip fail-open. Corrected round REJECT: project naam `my-project` invent, paths gayab, root→deploy `cp` sync parity chhupata hai, token jaanch galat endpoint + 404 allow, rollback placeholder jhootha "restored". Final Muse splice hai, Mercury ka nahi — saaf likha hai.

## Sudhri workflow (apply samay asal file dobara padh kar splice)

```yaml
name: deploy-channel-manager
on:
  push:
    branches: [main]
    paths: ["deploy/**", "app.js", "index.html", "styles.css", "sw.js"]
  workflow_dispatch:
permissions:
  contents: read
concurrency:
  group: deploy-channel-manager
  cancel-in-progress: false
jobs:
  deploy:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    steps:
      - uses: actions/checkout@v4
        with:
          persist-credentials: false
      - name: Root aur deploy copy parity jaanch
        run: |
          set -euo pipefail
          for f in app.js index.html styles.css sw.js; do
            test -f "$f" || { echo "::error::Root file gayab: $f"; exit 1; }
            test -f "deploy/$f" || { echo "::error::Deploy copy gayab: deploy/$f"; exit 1; }
            cmp -s "$f" "deploy/$f" || { echo "::error::Parity mismatch: $f aur deploy/$f alag hain, deploy copy sudhaaro"; exit 1; }
          done
          echo "Parity sahi hai"
      - name: Cloudflare token Pages permission jaanch
        env:
          CLOUDFLARE_API_TOKEN: ${{ secrets.CLOUDFLARE_API_TOKEN }}
          CLOUDFLARE_ACCOUNT_ID: ${{ secrets.CLOUDFLARE_ACCOUNT_ID }}
        run: |
          code=$(curl -s -o /tmp/cf.json -w "%{http_code}" -H "Authorization: Bearer $CLOUDFLARE_API_TOKEN" "https://api.cloudflare.com/client/v4/accounts/$CLOUDFLARE_ACCOUNT_ID/pages/projects/channel-manager-rishabh")
          echo "Pages project jaanch HTTP $code"
          if [ "$code" != "200" ]; then echo "::error::Cloudflare token ko Pages permission nahi hai (HTTP $code)"; exit 1; fi
      - name: Cloudflare Pages deploy
        env:
          CLOUDFLARE_API_TOKEN: ${{ secrets.CLOUDFLARE_API_TOKEN }}
          CLOUDFLARE_ACCOUNT_ID: ${{ secrets.CLOUDFLARE_ACCOUNT_ID }}
        run: npx --yes wrangler@4 pages deploy deploy --project-name=channel-manager-rishabh --branch=main
      - name: Live app exact hash saboot jaanch
        run: |
          set -euo pipefail
          for f in app.js styles.css sw.js; do
            expected=$(sha256sum "deploy/$f" | awk '{print $1}')
            ok=0
            for attempt in 1 2 3 4 5 6; do
              code=$(curl -s -o /tmp/live_file -w "%{http_code}" "https://channel-manager-rishabh.pages.dev/$f?cb=$GITHUB_SHA") || code=000
              if [ "$code" = "200" ]; then
                live=$(sha256sum /tmp/live_file | awk '{print $1}')
                if [ "$live" = "$expected" ]; then echo "Live $f hash mil gaya"; ok=1; break; fi
                echo "Live $f hash abhi purana hai, koshish $attempt"
              else
                echo "Live $f HTTP $code, koshish $attempt"
              fi
              sleep 10
            done
            if [ "$ok" != "1" ]; then echo "::error::Live $f deploy copy se nahi mila"; exit 1; fi
          done
          echo "index.html live hash NOT VERIFIED: Cloudflare HTML badal sakta hai, parity jaanch deploy se pehle ho chuki hai"
```

## Guard test `pipeline/tests/test_deploy_parity_guard.py` (stdlib only)

Asal workflow padhta hai, comment line hata kar jaanchta hai (comment-bypass nahi chalta): parity `cmp`, root/deploy fail-closed, token jaanch asal project endpoint, account env, exact hash deploy copy se, retry, HTTP 200 jaanch, `manifest.json` invent nahi, root→deploy `cp` sync nahi, `mediaPlayerHTML` grep saboot nahi, permissions/concurrency/timeout.

## Jaanch sach

/tmp copy par guard **14/14 PASS**, YAML parse OK. Purani asal workflow par guard **4/14, exit 1** — khaali hara nahi deta. Asal pipeline apply nahi kiya (Phase 9 apply batch chal raha hai), koi deploy/network/post/push/secrets/migration nahi, posting taale band.

## Apply-ready

Haan draft ke roop mein, shart Phase 9 batch ke baad asal workflow dobara padh kar splice + guard test repo mein + poori suite. NOT VERIFIED: asal Cloudflare deploy par live hash milan (deploy chalaya nahi), index.html live hash. Rollback: parity/live-hash step hatao, purana grep saboot wapas — par woh jhootha hara deta tha, isliye rollback sirf majboori mein.

Agla gap: media+audio novelty / Phase 7-8 bache apply lane, ya agla untouched gap.
