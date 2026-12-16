# Mercury Cycle114 — health snapshot laundering (16 Dec 2026, 09:10 IST run)

## Bug (node saboot)
`loadHealthSnapshot` sirf `s&&s.db&&Array.isArray(s.fixes)` jaanchta
tha: `db=[]`/`db="nakli"` truthy hokar pass, `fixes=[123,{}]` ginati
badhate, `when={}` confirm mein "[object Object]", `fixes=[]` par bhi
rollback data badal deta tha (writer hamesha fixes>=1, plain db,
string when likhta hai). Khaali `db={}` par migrate khaali data deta
— rollback se asal data ud sakta tha.

## Mercury audit
1,400 completion token, **APPROVE-WITH-TWEAKS**: plain-object s/db,
fixes sirf non-empty asal string (trim-jaanch), kam se kam 1, when
sirf string warna placeholder, queue/aiQueue sirf array par, ajnabi
top-level key bahar. Muse sudhaar: db mein posts/reels array zaroori.

## Fix (app.js + deploy/app.js identical)
Normalized {when,fixes,db,queue,aiQueue} hi lautta hai; nakli shape
par null (rollback "snapshot hai hi nahi" bolega, data nahi badlega).
Normal snapshot jaisa tha waisa.

## Test
`pipeline/tests/test_cycle114_health_snapshot_laundering_16dec.py` —
ALL PASS 33/33 (dono copy + identical; asal loadHealthSnapshot node
mein: normal, db array/string/khaali/posts-string, reels, fixes
khaali/nakli/mixed, when object, queue nakli, ajnabi key, top-level
array, kharab JSON, kuch stored nahi). Cycle101–113 regression ALL
PASS, node --check OK.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
ChatGPT: 4 baje ke baad package-band aadesh se ruka, cloud-browser
sign-in par Package 16/18 + RamTech kit verify pending (duplicate nahi
bheja, login Rishabh ke bina nahi); koi active subagent/browser lane
nahi, aakhiri activity 02:40 IST. Copilot: koi naya output nahi,
laptop par Rishabh chalata hai.
