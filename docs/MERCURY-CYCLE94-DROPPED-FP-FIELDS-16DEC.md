# Mercury Cycle94 — dropped fingerprint field + platform/id laundering (16 Dec 2026, 07:25 IST run)

## Bug (node reproduce)
`approvalFingerprint` asset_id/metadata_sha256/thumbnail_sha256/kind/
youtube_privacy/privacy/visibility/thumbnail_path bandhta hai (python
twins approval_core/channel_manifest bhi), par `_cleanPost` inhe copy
hi nahi karta tha — migrate par sab undefined, fingerprint bina-field
wale post ke barabar: `youtube_privacy:"private"` wala post bina-privacy
approval se mil jata tha. Saath mein:
- platform `["youtube"]`/`"evil"` -> `""` (bina-platform approval barabar)
- id `["p1"]` -> `"p1"`, media_bucket `["bkt"]` -> `"bkt"`,
  media_path `["a/v.mp4"]` -> `"a/v.mp4"` (String() identity laundering)

## Mercury audit
3786 completion token; finding **high** confirm. thumbnail_path raw
`_cleanFpStr` (cleanObjectPath normalization python parity todta),
platform sentinel consumer-safe (postDestinations includes-check,
PLATFORM_HI lookup), strict-string cleanId/bucket/path low-risk.
Field wale post ka fingerprint badlega — python parity ke liye
jaan-boojh kar, purana approval stale dikhega, dobara approve hoga.

## Fix (app.js + deploy/app.js identical)
- `_cleanPost` ab aatho field barkarar rakhta hai: text field
  `_cleanFpStr`, metadata/thumbnail SHA `_cleanShaField`; absent/null/
  khaali par `""` (purana fingerprint byte-identical), non-string par
  BOM+NUL sentinel (fail-closed).
- `_cleanPlatformField`: absent/null/khaali `""`, exact
  youtube/instagram/both barkarar, baaki sentinel; repair-path sentinel
  ko chup-chaap `""` nahi karega (NUL guard).
- `isCleanId/cleanId/cleanBucket/cleanObjectPath` sirf asal string;
  malformed id par fresh uid, bucket/path par `""`.

## Test
`pipeline/tests/test_cycle94_dropped_fp_fields_16dec.py` — ALL PASS
(dono copy). Cycle91/92/93 harness extract mein `_cleanPlatformField`
joda. Cycle80–93 regression PASS, node --check OK,
app.js == deploy/app.js.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
