# Mercury Cycle91 — _cleanPost SHA laundering (16 Dec 2026, 07:10 IST run)

## Bug (node reproduce)
Cycle90 ne `mediaShaHex` fail-closed kiya, par `migrate()` har stored
post ko `_cleanPost` se guzarta hai aur woh
`String(x.asset_sha256||"")` (media/audio/approval_fingerprint bhi)
karta tha. Nateeja: `asset_sha256=[]`, `0`, `[SHA]` clean hokar
absent/valid ban jate aur **normal fingerprint** ban jata tha —
Cycle90 bypass. `approval_fingerprint=[fp]` string fp ban jata,
`audio_sha256=[SHA]` string SHA. `approvalStale` ka
`String(p.approval_fingerprint||"")` bhi `[fp]` ko fp barabar maanta.

## Mercury audit
3874 completion token, verdict **READY**: NUL sentinel, markApproved
guard badalna nahi (strict `!==` pehle se sahi). Muse ne ek hole
joda: sirf-NUL sentinel media absent par registry fallback se hash
bana sakta tha, isliye sentinel **BOM+NUL** (`\ufeff\0malformed-sha`)
— `mediaShaHex` BOM par malformed (registry bhi nahi),
`approvalFieldStr` NUL par fail-closed.

## Fix (app.js + deploy/app.js identical)
- `_cleanShaField(v)`: undefined/null/`""` -> `""`; string as-is;
  baaki non-string -> BOM+NUL sentinel. `asset_sha256`,
  `media_sha256`, `audio_sha256`, `approval_fingerprint` par laga.
- `approvalStale`: non-string stored (null/`""` chhod) hamesha stale.
- Normal all-string post byte-identical; registry fallback sirf asal
  absent par barkarar.

## Test
`pipeline/tests/test_cycle91_clean_sha_laundering_16dec.py` — ALL PASS
(dono copy, 23-23 case: malformed fail-closed, absent=normal, registry
barkarar, stale [fp]/0/sentinel true, null/empty/match false, sentinel
JSON round-trip). Cycle80–90 regression PASS, node --check OK,
app.js == deploy/app.js.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
