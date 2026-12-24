# Mercury Cycle111 — feature flags laundering (16 Dec 2026, 08:55 IST run)

## Bug (grep saboot)
`sanitizeFlags` mein `!!` laundering tha: import/localStorage se
`kill="false"` (string) ya `["false"]` kill switch CHALU kar deta
tha, flag `animation="false"` feature chalu rakhta tha, log
`from="false"` rollback ko ON par le jata tha (kill rollback bhi),
`when=["16 Dec"]`/`by={}` String() se "16 Dec"/"[object Object]"
ban jate the, array-form `flags=[]`/`log=[[]]` pass ho jate the.
Writer (setFeature/setKill) hamesha asal boolean/string likhta hai.

## Mercury audit
2,284 completion token, **APPROVE-WITH-TWEAKS**: strict boolean,
plain-object guard (array/null alag), kill malformed par OFF hi
fail-safe, readers (isFeatureOn/rollbackLast) surakshit. Tweak
liya: purana numeric `0` OFF barkarar — drop hota toh default-ON
flip ho jata. String "false" parse nahi kiya (Mercury: dropping
safer, dikhne wala vyavhaar waisa hi).

## Fix (app.js + deploy/app.js identical)
`kill===true` sirf; flags plain-object, sirf boolean rakho
(`0`→false), baaki drop; log plain-object entry, when/by sirf
string, from/to `===true`. Normal data jaisa tha waisa.

## Test
`pipeline/tests/test_cycle111_flags_laundering_16dec.py` — ALL PASS
23/23 (dono copy + identical; asal sanitizeFlags node mein: normal,
kill string/array, flag string/0/array-form, log from-to/when-by,
array entry, ajnabi key). Cycle101–110 regression ALL PASS,
node --check OK. (Cycle100 test harness `_cleanCounter` stub
missing se pehle se toota hai — is badlaav se sambandh nahi.)

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
ChatGPT lane cloud-browser sign-in par atki (Package 16/18 + RamTech
kit verify pending, duplicate nahi bheja — login Rishabh ke bina nahi
hoga; is run mein koi active subagent nahi, aakhiri activity 02:40
IST); Copilot ka aakhiri nishaan 15 Dec 18:13 UTC COPILOT-CONTINUE
doc, laptop par Rishabh chalata hai — is run mein koi naya Copilot
output nahi.
