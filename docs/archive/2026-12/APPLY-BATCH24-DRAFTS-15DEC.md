# Apply Batch24 — Mercury Draft (15 Dec 2026)

Cycle ke draft (remotion-tsx, schema-sql, boot-js, deploy-headers,
styles-css, index-html, manifest-webmanifest, remotion-pkg,
generated-json, legacy-html, icon-assets) asal code se verify karke
jud gaye; invented/galti wala hissa reject. Laptop/push/deploy/post/
network/package-install kuch nahi.
Posting taale band: `POSTING_ENABLED: "false"`,
`POSTING_NOT_BEFORE: "2026-12-17"`.

## Kya juda
1. **remotion TSX** — nayi `remotion/src/textUtils.ts`: bidi/zero-width/
   BOM/lone-surrogate strip (ZWJ/ZWNJ + Devanagari conjunct barkarar),
   grapheme cap, secret-like text fallback/drop, adrishya accent par
   contrast guard, `srcOf` cap + same-src reject, `cleanWords` clamp/
   overlap drop. Chaaro TSX helper use karte hain; Root duration saaf
   shabdon se. Caps pipeline contract se mile: 120s/400 shabd/10s
   (draft ke 60s/600 reject).
2. **schema.sql** (aakhir mein idempotent Batch24 section) — bucket
   upsert `public=false` pakka; `updated_at` trigger dono table par
   CAS-safe roop mein (client token kuchla nahi jata), function
   `search_path=''`; `generation_jobs.channel` check NOT VALID;
   `asset_registry (owner_id, created_at)` index. Live chalana
   Rishabh ka Supabase kadam hai.
3. **boot.js** — `appinstalled` fallback saaf, SW relative `sw.js`,
   `closest` fallback, more-sheet focus/Escape/`aria-expanded` sync;
   index mein moreBtn/moreSheet ARIA.
4. **_headers** — CORP same-origin, host-level HSTS, app/boot/styles
   `Cache-Control: no-cache`.
5. **styles.css** — solid focus ring, input halo, 44px chat/queue
   button, slider dots gadhe, Devanagari overflow band, `ff-no-anim`
   poora band, chat panel mobile height, skip-link/noscript/
   visually-hidden saathi rule.
6. **index.html + app.js** — skip link, noscript, tab/tabpanel ARIA +
   goTab sync + keyboard pattern, live region, aria-label/autocomplete,
   file input keyboard-pahunch, band chat `inert`, bottom nav
   `aria-current`.
7. **manifest** — `dir:ltr`, related_applications band, html
   `lang="hi-Latn" dir="ltr"`; icon/CSS/MIME mel sabit.
8. **remotion package** — engines node>=18, UNLICENSED, typecheck/test
   script, lock root parity, tsconfig noEmit+noUncheckedIndexedAccess.
9. **generated-json/legacy/icon** — .gitignore generated/secret/duplicate
   guard; nightly NaN field-null; checklist morning_alert sachha
   ok/sent, guardrail fail-closed; human_ratio khaali window 1;
   icon.svg title.

## Reject (invented/galti, saboot ke saath)
- Schema Gap1/3/4/6 (auth.uid() chalta hai; session search_path persist
  nahi; legacy select migration-gated; andha policy-drop galat).
- CSP tight/COEP/HSTS preload/meta frame-ancestors, SW auto-reload,
  installBtn hidden, boot defer, aria-modal jhootha daava.
- Dark mode aadha, bg-drift band, visible scrollbar.
- Manifest crossorigin hatana, packageManager invented pin, render
  --overwrite unverified, skipLibCheck false/exactOptional.
- Generated JSON haath-edit, prompt_history ignore/format, broad
  secret*, icon gole/theme_color badlav, favicon missing daava.

## Suite
- Python **183/183 file PASS** (song_two_mp4 pehle timeout, sequential
  dobara PASS: do-MP4 render+ffprobe).
- JS **18/18 file PASS**; remotion `node --test` **29/29 PASS**.
- Secret scan **exit 0**; root/deploy mirror byte-identical
  (app/index/styles/boot/manifest/icon/_headers).

## Behaviour owner ko batana hai
- Focus ring gadha, slider dots gadhe, chat/queue button bade,
  keyboard teer-key se tab badlenge, band chat tab-order se bahar.
- Morning alert dry-run/fail sach bolega; guardrail jaanch na ho toh
  dry-run laal; `auth.json` commit nahi hogi.
- `channel-manager-live.html` tracked ho toh push se pehle
  `git rm --cached` laptop lane ka kaam hai.

## NOT VERIFIED
Asal Remotion render/tsc (node_modules nahi, install band tha),
schema live Supabase par, asal GitHub/Cloudflare run, Windows laptop,
maskable crop phone par, PNG-SVG pixel-milan.
