# Mercury Cycle123 — casMergeIdList id laundering (16 Dec 2026, 09:55 IST run)

## Pichhle 5 min (09:50–09:55 IST)
Mercury+Muse Cycle122 (mergePostingLedger laundering) 09:50 run se
09:54 IST (doc mtime) band hua; uske baad koi worker active nahi tha.
ChatGPT: kuch nahi — package-band aadesh + cloud-browser sign-in par
Package 16/18 + RamTech kit verify pending, duplicate nahi bheja,
aakhiri activity 02:40 IST. Copilot: koi naya output nahi (aakhiri
15 Dec 18:13 UTC), laptop par Rishabh chalata hai.
Isliye is run ne Cycle123 chalaya.

## Bug (node + python saboot)
CAS three-way id-list merge pehchan `String(item.id)` / `str(id)` se
banata tha:
- JS: fresh `id=["p1"]` + `generation_status="done"` asal local
  `id="p1"` post mein merge hokar nightly field ghusa deta tha
- `id=123` asal `id="123"` se takrata tha, local item dab jata tha
- do alag object id dono `"[object Object]"` bankar takrate the
- Python: `123`/`"123"` aur `True`/`"True"` takra kar local dabata tha
- `jobSide` dedupe bhi `String(j.id)` — malformed job asal job block
  kar sakta tha

## Mercury audit
1,783 completion token (pehli 800-token call reasoning mein khaali
gayi), **APPROVE-WITH-TWEAKS**: malformed delete no-op rakho, no-id
equality deep ho (casEq / `==` pehle se hai), JS/Python non-empty
string check ek jaisa.

## Fix (app.js + deploy/app.js identical, pipeline/supabase_sync.py)
Merge pehchan sirf non-empty string id (asal id hamesha uid/cleanId
string). Malformed id = no-id item: jaisa hai waisa bacha, na merge,
na kisi ko dabaye, na dabe; delete sirf asal string id par.
`casIsIdList`/`_is_id_list` gate routing waisa hi — ek malformed id
par poori list whole-key local-wins par nahi girti. `jobSide` dedupe
sirf asal string id par, malformed job bacha par block nahi karta.
Normal all-string-id list ka vyavhaar byte-identical.

## Test
`pipeline/tests/test_cycle123_idlist_laundering_16dec.py` —
ALL PASS 34/34 (Python + dono JS copy + identical).
Cycle101–123 regression ALL PASS, supabase CAS/sync test PASS,
node --check OK.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
