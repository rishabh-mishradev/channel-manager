# Mercury Cycle106 — usage ginati laundering (16 Dec 2026, 08:30 IST run)

## Bug (grep saboot)
`migrate()` usage raw pass karta tha
(`typeof d.usage==="object"` — array bhi pass): array form par
`countUse` ke named prop `JSON.stringify` mein ud jate the, ginati
chup-chaap kho jati thi. `calls:["999"]`/`"999"`/`true`/`-5`/`1.5`
zinda sync hote the aur `countUse` ka `u.calls++` corrupt ko asal
ginati bana deta tha (`["999"]++` → 1000). `last:["..."]`/`123`
quota screen crash karta tha (`slice` array deta hai, `.replace`
undefined), `last:"zzz"` har max-merge jeet jata tha.
`casMergeUsage` `Number(info.calls)` se wahi laundering karta tha,
delta negative bhi ja sakta tha.

## Mercury audit
3,290 completion token, **APPROVE-WITH-TWEAKS**: malformed entry
drop karo (zero wala nakli entry asal local ginati ko delta se kaat
sakta hai), string `"999"` → 0 python `_merge_usage` ke `int()` se
jaan-boojh kar sakht divergence comment mein likho (asal lekhak
hamesha number likhte hain), `last` normalization wahi pal hai par
stored bytes badalte hain — saare compare `_cleanUpdatedAt` se hi
hote hain. Epoch `last` kabhi likha nahi gaya, isliye accept nahi.

## Fix (app.js + deploy/app.js identical)
`_cleanUsage(v)`: plain-object hi, array/string/null → `{}`;
malformed entry drop; `calls` sirf asal int≥0, baaki 0; `last`
`_cleanUpdatedAt` (asal ISO hi, +00:00 → Z); extra field barkarar;
`__proto__`/`constructor`/`prototype` key drop. `casMergeUsage`
bhi strict: `Number()` coercion band, delta clamp ≥0, `last` saaf
ISO ka max, fresh side bhi `_cleanUsage` se guzarta hai. Normal
`{calls:5,last:"...T01:02:03.000Z"}` byte-identical.

## Test
`pipeline/tests/test_cycle106_usage_laundering_16dec.py` —
ALL PASS (dono copy 12-12 + identical). Cycle101–105 regression
PASS, node --check OK, app.js == deploy/app.js.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
ChatGPT lane cloud-browser sign-in par atki (Package 16/18 + RamTech
kit verify pending, duplicate nahi bheja — login Rishabh ke bina nahi
hoga); Copilot ka aakhiri nishaan 15 Dec 18:13 UTC COPILOT-CONTINUE
doc, laptop par Rishabh chalata hai — is run mein koi naya Copilot
output nahi.
