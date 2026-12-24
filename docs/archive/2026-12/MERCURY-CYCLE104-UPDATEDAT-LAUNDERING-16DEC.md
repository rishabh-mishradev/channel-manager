# Mercury Cycle104 — updatedAt laundering (16 Dec 2026, 08:20 IST run)

## Bug (node reproduce, asal vyavhaar)
`migrate()` mein `updatedAt:d.updatedAt||""` raw pass-through tha —
`["2999-01-01T00:00:00.000Z"]` array zinda rehta tha: sync mein
`cloudAt>localAt` coercion se jeet, casRebase `String()` compare mein
jeet, `Date.parse(array)` se CAS token saal 2999 ka (uske baad har
token 2999 se aage), aur status ka
`db.updatedAt.slice(0,16).replace("T"," ")` crash. Number/bool par
bhi crash, `"zzz"` garbage string har ISO ghadi se badi.

## Mercury audit
2478 completion token, High severity, **APPROVE-WITH-TWEAKS**:
`""` fail-safe hai (malformed cloud + timed local = adopt nahi,
rebase token mint karega; malformed cloud + khaali local =
cloudBinaSamay adopt, maujooda no-time vyavhaar); offset wala samay
normalize karo warna `+05:00` wali purani ghadi string-compare mein
nayi Z ghadi ko hara degi; lowercase `z` bhi lo.

## Fix (app.js + deploy/app.js identical)
`_cleanUpdatedAt(v)`: sirf asal ISO string
(`YYYY-MM-DDTHH:MM:SS[.frac](Z|z|±HH:MM)`, Date.parse finite),
`toISOString()` normalize karke; baaki sab `""`. Teen jagah:
migrate, casRebase updatedAt branch (dono taraf saaf, saaf jeet),
syncOnce cloudAt/localAt (cloud data wahan raw hota hai, migrate
akela kaafi nahi tha). App ka millis-Z byte-identical, python ka
seconds-Z wahi pal `.000Z`. Bhavishya ki asal ISO ghadi (clock
skew) clamp nahi — woh laundering nahi hai.

## Test
`pipeline/tests/test_cycle104_updatedat_laundering_16dec.py` —
ALL PASS (dono copy 8-8 + identical). Cycle101/102/103 regression
PASS, node --check OK, app.js == deploy/app.js.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
ChatGPT lane cloud-browser sign-in par atki (Package 16/18 + RamTech
kit verify pending, duplicate nahi bheja — login Rishabh ke bina nahi
hoga); Copilot ka aakhiri nishaan 15 Dec COPILOT-CONTINUE doc, laptop
par Rishabh chalata hai — is run mein koi naya Copilot output nahi.
