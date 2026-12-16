# Phase A-C — Effect Registry, 50-Cooldown Ledger, UI/Manifest Sync (16 Dec 2026)

ChatGPT plan ke Phase A-C asal code mein lage. Push/deploy/post kuch nahi.
Posting taale band barkarar: `POSTING_ENABLED: "false"`,
`POSTING_NOT_BEFORE: "2026-12-17"`, manifest `enabled_default: False`.

## Phase A — Effect registry
- Naya `pipeline/effect_registry.py`: 18 effect (10 style + 8 recipe),
  asal suchi `framewala_variety.STYLES` aur `effect_recipe.AXES` se banti
  hai — nakli naam invent nahi, registry code se alag ho hi nahi sakti.
- Sachhi seema: effect abhi blueprint/topic star par hai, renderer har
  effect ko alag ffmpeg filter se nahi chalata. Har entry mein
  `renderer: "blueprint_only"` saaf likha hai.

## Phase B — 50-cooldown ledger
- `state["effectCooldownLedger"]`: har istemal seq/at/style/combo/job ke
  saath darj, cap 1000. Kharab/ajnabee entry fail-closed (ValueError).
- `pick_effect` / `blocked_effect_ids` / `cooldown_status`: pichhli 50
  entry wala effect dobara nahi jab tak koi aur khula hai. Recipe effect
  sirf 8 hain, sab band hon toh sabse purana istemal wala
  `cooldown_relaxed: True` ke saath — deadlock nahi, sach chhupa nahi.
- Wiring: `framewala_variety.pick_next(..., effect_ledger=)` band effect
  ko chhodkar recipe chunta hai (`effect_cooldown_ok` nishan ke saath);
  `reel_factory` job se ledger deta hai; `generation_jobs` done FrameWala
  job par ledger mein effect darj karta hai.
- Combo-level last-60 cooldown (`effect_recipe`) aur novelty last-60
  dono pehle jaise barkarar.
- `supabase_sync` CAS rebase mein ledger union-merge (seq kram), taaki
  takkar mein entry khoye nahi aur band effect dobara na chale.

## Phase C — UI/manifest sync
- `channel_manifest.MANIFEST["effect_registry"]` = version 1,
  cooldown_window 50, ledger_key, source; `effect_registry_snapshot()`
  registry + ledger haal ek JSON roop mein deta hai.
- `app.js` + `deploy/app.js` dono mein `EFFECT_REGISTRY` (wahi 18 entry,
  byte-barabar JSON), `EFFECT_COOLDOWN_WINDOW = 50`,
  `effectCooldownStatus(ledger)` helper, seed + migrate mein
  `effectCooldownLedger` bacha rehta hai.

## Test (sab PASS)
- `pipeline/tests/test_effect_registry_cooldown_16dec.py` — registry asal
  suchi se, ledger 50-window, relaxed sach, pick_next enforcement,
  manifest/UI sync byte-milan.
- `tests/effect-registry-sync-16dec.test.js` — 25 PASS.
- Purane sambandhit: effect_recipe, framewala_variety, phase01 manifest,
  effect/framewala/channel-manifest hardening — PASS.
- Secret scan poora repo exit 0. JS syntax dono file OK.

## NOT VERIFIED
- Asal nightly run mein ledger bharna (push ke baad hi chalega).
- Effect ka asal renderer filter (abhi blueprint_only — ye agla kaam hai,
  is phase mein daava nahi kiya gaya).
- Windows laptop / CI / live Supabase sync.
- Note: `app.js`/`deploy/app.js` mein parallel lane ka rightsJournal
  badlaav abhi sirf app.js mein hai (mera badlaav dono mein barabar hai);
  mirror barabari us lane ke poora hone par aayegi.
