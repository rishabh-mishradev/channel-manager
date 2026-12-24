# Mercury Cycle95 — generation_jobs migrate laundering (16 Dec 2026, 07:30 IST run)

## Bug (node reproduce, asal migrate())
`_cleanPost` Cycle80–94 mein sakht ho gaya, par `migrate()` ki
generation_jobs branch mein String() laundering bacha tha:
- title=["Hello"], generation_kind=["photo_post"],
  generation_status=["ready"], generation_lifecycle=["ready"],
  route=["kaggle"] clean hokar asal ban jate the
- media_url/video_url/thumbnail_url=[url] safeMediaUrl ke String()
  se asal URL ban jata tha
- channel="evil" chup-chaap "snap"; channel=["ramtech"] array hi reh
  jata tha (CHANNELS[["ramtech"]] truthy)
- lines=[["line1"],123,null] -> ["line1","123","null"]

Asar: postMedia job media ko approvalFingerprint mein bandhta hai aur
mediaShaHex job 'ready' ko lifecycleOk (assetRegistry SHA fallback)
maanta hai — malformed job laundered media + nakli ready de sakta tha.

## Mercury audit
2756 completion token, verdict **READY** sharton ke saath: lines
malformed par sentinel list ([] nahi), generation_kind/status fallback
sirf primary absent/null/"" par, sirf generation_jobs branch,
regression test. Consumer jaanch: job channel/lines ka koi unguarded
crash wala istemal nahi mila.

## Fix (app.js + deploy/app.js identical)
- channel `_cleanChannelField` (absent -> "snap" legacy, evil/array
  sentinel), text/timestamp/route field `_cleanFpStr`, media field
  `_cleanMediaUrlField` (array sentinel; postMedia use resolved nahi
  karta), lines `_cleanJobLines` (sirf all-string list barkarar,
  malformed/sparse/non-array par sentinel list, absent par []).
- generation_kind/status: `_fpFallback` — primary malformed ho toh
  fallback nahi, sentinel; primary absent/null/"" ho tabhi kind/status.
- crash_requeue_count/retry_count raw pass-through barkarar (python
  corrupt-counter jaanch ke liye jaan-boojh kar).
- Normal all-string job byte-identical; absent field par purane default.

## Test
`pipeline/tests/test_cycle95_job_migrate_laundering_16dec.py` — ALL
PASS (dono copy 21-21). Cycle80–94 regression PASS, node --check OK,
app.js == deploy/app.js.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
