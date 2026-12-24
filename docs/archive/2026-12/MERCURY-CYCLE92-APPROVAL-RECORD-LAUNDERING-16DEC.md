# Mercury Cycle92 — approval_records + destinations laundering (16 Dec 2026, 07:15 IST run)

## Bug (node reproduce)
Cycle91 ne `_cleanPost` SHA laundering band kiya, par do jagah bachi thi:
1. `cleanApprovalRecords` ka `String(r.fingerprint||"")` stored
   `fingerprint:[fp]` ko asal approved record bana deta tha —
   `refreshApprovalStatus` bina human re-approval APPROVED +
   `pending_backend` kar sakta tha.
2. `_cleanPost` destinations filter `["youtube",123,null]`/`"youtube"`
   (non-array) ko `["youtube"]` bana deta tha — Cycle83/89 ka
   fail-closed fingerprint normal, purana approval wapas zinda.
Saath mein: khali-fp rejected record cleaning mein ud jata tha
("roka gaya" ki jagah "approval baaki"), timestamp array String()
se string ban jata tha.

## Mercury audit
5520 completion token; record-fp laundering **high severity confirm**,
destinations par sentinel salah. Muse ne do sudhaar rakhe: absent/
null/khaali destinations par sentinel nahi (legacy platform fallback
barkarar — Mercury wala wahan todta), timestamp non-string par null
ki jagah `""` (shape barkarar).

## Fix (app.js + deploy/app.js identical)
- `cleanApprovalRecords`: sirf asal string fingerprint; khali fp sirf
  `approved:false` par bache; timestamp sirf string warna `""`.
- `_cleanDestinations(v)`: absent/null -> `[]`; sirf
  youtube/instagram wali list byte-identical; baaki present malformed
  (non-array, galat item, sparse hole) -> BOM+NUL sentinel
  (`approvalFingerprint` "", `postDestinations` koi destination nahi).
- Cycle91 test harness extract mein `_cleanDestinations` joda.

## Test
`pipeline/tests/test_cycle92_approval_record_laundering_16dec.py` —
ALL PASS (dono copy, 23-23 case). Cycle80–92 regression PASS,
node --check OK, app.js == deploy/app.js.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
