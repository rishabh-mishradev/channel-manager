# Mercury Cycle90 — mediaShaHex coercion (16 Dec 2026, 07:05 IST run)

## Bug (node + python reproduce)
app.js `mediaShaHex` ka `norm=String(v||"")...` malformed SHA field ko
absent/valid maan leta tha: `asset_sha256` = `[]`, `0`, `false`, `"   "`,
`"sha256-  "`, `[SHA]` (media valid) aur `media_sha256=[]` (asset valid)
— sab par normal fingerprint hash ban jata tha. Python twins
(approval_core + channel_manifest) in sab par fail-closed `""` dete the.
App par bana approval posting lane par stale/invalid lagta, aur SHA field
ke type-tamper chhup jata.

## Mercury audit
1634 completion token, finish=stop, verdict **READY shart ke saath**:
BOM (`\ufeff`) JS trim kaat-ta hai, python strip nahi — reject karo.
Saath mein Muse ne ulta farq bhi pakda: python strip `\x1c–\x1f`/`\x85`
kaat-ta hai, JS trim nahi — woh JS trim mein jode.

## Fix (app.js + deploy/app.js identical, python unchanged)
- `norm`: undefined/null/`""` hi absent (`""`); baaki non-string,
  whitespace/prefix-only, BOM-wala string -> `null` malformed.
- Malformed par turant `""` — registry fallback bhi nahi.
- Trim python-strip jaisa (`\s` + `\x1c-\x1f` + `\x85`).
- Normal all-string fingerprint byte-identical barkarar.

## Test
`pipeline/tests/test_cycle90_media_sha_coercion_16dec.py` — ALL PASS
(JS 30 case incl. registry-fallback barkarar + malformed-no-registry,
python dono twin 25 parity case). Cycle80–89 regression PASS,
node --check OK, app.js == deploy/app.js.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
