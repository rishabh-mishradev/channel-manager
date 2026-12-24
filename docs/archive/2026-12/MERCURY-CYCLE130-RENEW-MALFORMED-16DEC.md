# Mercury Cycle130 — renew_signed_urls malformed (16 Dec 2026, 10:30 IST run)

## Pichhle 5 min (10:25–10:30 IST)
- **Mercury+Muse:** Cycle129 10:28 IST band (resume_waiting malformed
  id, 9/9 PASS, regression 101–129 PASS). Lane khaali — is run ne
  Cycle130 chalaya (neeche).
- **ChatGPT:** kuch nahi; teeno Think lane ~02:40 IST se
  cloud-browser sign-in par atki (Package 16/18 + RamTech kit verify
  pending), duplicate nahi bheja. Rishabh login chahiye.
- **Copilot:** koi naya output nahi (aakhiri nishaan 15 Dec 18:13 UTC
  COPILOT-CONTINUE-15DEC.md), laptop par Rishabh chalata hai.
- **Muse (alag se):** upar wala Mercury cycle chalana, fix lagana,
  test/regression — iske alawa koi alag kaam nahi.

## Bug (python saboot)
`renew_signed_urls` mein:
- `media_bucket=["b"]`, `media_path=["a.mp4"]` → `str()` laundering,
  signer ko `("['b']", "['a.mp4']")` gaya, `renewed=1`, galat path ka
  signed URL asal `media_url` par likh gaya, expiry 7 din aage.
- `within_hours="48"`/None → TypeError crash; `now="2026-12-16"` →
  AttributeError crash.
- `within_hours=True` chup-chaap 1 ghanta; bada negative expired URL
  ka renew bina failure band kar deta tha.

## Mercury audit
3,810 completion token, **APPROVE**. Caveat apnayi: aware non-UTC
`now` ko UTC mein badla. Silent-clamp/logging wali salah note ki,
counter (`skipped_no_path`) pehle se return hota hai.

## Fix (pipeline/supabase_sync.py)
Bucket/path sirf asal string, warna no-path skip (signer nahi, item
untouched). `now` sirf datetime, warna abhi ka UTC; aware → UTC.
`within_hours` sirf int/float (bool nahi, finite), warna default 48,
range clamp [0, 720]. Normal renew/cache/player-field barkarar.

## Test
`pipeline/tests/test_cycle130_renew_malformed_16dec.py` 14/14 PASS.
Cycle101–130 regression PASS (30 file; Cycle100 Node failure purana,
alag). Purane renew test bhi PASS: security-14dec, nightly-hardening
64 test OK.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
