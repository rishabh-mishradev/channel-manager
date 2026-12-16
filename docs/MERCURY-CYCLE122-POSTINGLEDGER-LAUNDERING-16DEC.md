# Mercury Cycle122 — mergePostingLedger laundering (16 Dec 2026, 09:50 IST run)

## Pichhle 5 min (09:45–09:50 IST)
Mercury+Muse Cycle121 (jwtSub laundering) 09:45 run se 09:43 IST
(doc mtime) band hua; uske baad koi worker active nahi tha.
ChatGPT: kuch nahi — package-band aadesh + cloud-browser sign-in
par Package 16/18 + RamTech kit verify pending, duplicate nahi
bheja, aakhiri activity 02:40 IST. Copilot: koi naya output nahi
(aakhiri 15 Dec 18:13 UTC), laptop par Rishabh chalata hai.
Isliye is run ne Cycle122 chalaya.

## Bug (node saboot)
JS `mergePostingLedger` (CAS rebase union-merge, duplicate-post
guard) bina jaanch entry rakhta tha, jabki Python backend
`merge_posting_ledger` pehle se sakht hai:
- `post_id=["p1"]` + `status=["posted"]` asal posted entry bankar
  asal `failed` entry ko hara deta tha
- `post_id=123` / `{}` chal jata tha
- `status="toString"` / `"constructor"` prototype se `in` pass,
  rank function, entry ban jati thi
- `posted_url=["https://x"]` truthy hokar tie-break jeet jata tha

## Mercury audit
692 completion token, **APPROVE-WITH-TWEAKS**: hasOwnProperty
`.call` se, platform exact match (Python strip nahi karta).
Ek aur jad test mein mili jo audit se chhooti: 
`hasOwnProperty.call(RANK, ["posted"])` array ko "posted" coerce
karke true deta hai — isliye status par `typeof==="string"` bhi.

## Fix (app.js + deploy/app.js identical)
Python ka aaina: plain non-array object; post_id sirf non-empty
string (trim karke rakha); platform strict; status string +
LEDGER_RANK ki apni property; nakli posted_url (non-string /
non-https) `""` par entry bachi (duplicate guard kamzor nahi);
missing/khaali url untouched. Rank/tie-break vyavhaar wahi.

## Test
`pipeline/tests/test_cycle122_postingledger_laundering_16dec.py` —
ALL PASS 39/39 (dono copy + identical). Cycle101–122 regression
ALL PASS, node --check OK. Note: purana test_cycle100 extraction
regex drift se fail hai (`_cleanCounter is not defined`) — is
cycle se sambandh nahi, pehle ke runs bhi 101 se gin-te the.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
