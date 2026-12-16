# Mercury Cycle96 — post-level status/timestamp laundering (16 Dec 2026, 07:35 IST run)

## Bug
Cycle95 ne generation_jobs band kiya, par `_cleanPost` mein post-level
String() laundering bacha tha:
- generation_status=["ready"], generation_lifecycle=["ready"],
  song_wait_status=["waiting_for_free_gpu"] asal ban jate the
- approval_status=["approved"], posting_status=["pending_backend"],
  approved_at=[timestamp] nakli approval/posting saboot
- source_type=["human_upload"] isHumanPost launder karta tha
- timestamps/artifact/error/expires bhi String() se

Asar: genLifecycle nakli "ready" par Ready deta aur mediaShaHex
lifecycleOk par assetRegistry SHA fallback bandh sakta tha — bina asal
ready hue approval fingerprint ko registry SHA mil sakta tha.

## Mercury audit
3915 completion token, high severity, verdict **READY-WITH-CONDITIONS**:
media_urls hai hi nahi, assetRegistry `_objs` se aata hai (String()
nahi), sentinel pehle se backend sync mein ja raha hai, source_type
gate-relevant hai isliye shaamil karo. Teeno shartein jaanch kar poori.

## Fix (app.js + deploy/app.js identical)
13 field + source_type ab `_cleanFpStr`: absent/null/"" par "",
asal string as-is, malformed par BOM+NUL sentinel. Normal all-string
post byte-identical. analysisNote/created/human_file_* display-only,
agle cycle ke liye chhode.

## Test
`pipeline/tests/test_cycle96_post_status_laundering_16dec.py` — ALL
PASS (dono copy 15-15, genLifecycle asal ready par Ready, dono
malformed par Ready nahi). Cycle80–95 regression PASS, node --check
OK, app.js == deploy/app.js.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
