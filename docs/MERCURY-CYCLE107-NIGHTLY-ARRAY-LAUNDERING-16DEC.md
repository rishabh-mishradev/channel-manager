# Mercury Cycle107 — nightlyAnalytics/WinnerFlop/Posting array laundering (16 Dec 2026, 08:35 IST run)

## Bug (grep saboot)
`migrate()` mein teen field sirf `typeof==="object"` jaanchte the —
array bhi pass (`typeof []==="object"`), named prop `JSON.stringify`
sync mein ud jate the. Baaki sibling (`nightlyAnalyticsLearning`,
`nightlyResearchBriefs`, `nightlyShadowPlan`,
`nightlyRouterSelections`) par `!Array.isArray` pehle se tha, ye
teen chhoote the. Pack import aur bhi khula tha:
`if(pack.analytics) db.nightlyAnalytics=pack.analytics` — string/
array/number koi bhi truthy asal data ki jagah baith jata tha.

## Mercury audit
2,584 completion token, **APPROVE-WITH-TWEAKS** (medium): asal
lekhak (Python nightly) plain dict likhta hai, array form ka koi
legit writer/reader nahi; fallback `null` sahi (seed null, card
`!a` jaanchta hai, `{}` aadha-object deta); import par malformed
aaye toh purana asal data barkarar rakho, null se overwrite nahi;
reader card par bhi Array guard (purani corrupt row ke liye).
Nested `wf.note` array jaisi formatting baatein is cycle se bahar.

## Fix (app.js + deploy/app.js identical)
Teeno field migrate mein `!Array.isArray` guard, malformed → `null`;
pack import sirf plain object le, warna purana data barkarar;
`nightlyAnalyticsCard` mein `a` aur `wf` dono par Array guard.
Normal dict byte-identical, null null hi.

## Test
`pipeline/tests/test_cycle107_nightly_array_laundering_16dec.py` —
ALL PASS (dono copy 12-12 + identical; guard expression asal source
se nikaal kar node mein parkha). Cycle101–106 regression PASS,
node --check OK, app.js == deploy/app.js.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
ChatGPT lane cloud-browser sign-in par atki (Package 16/18 + RamTech
kit verify pending, duplicate nahi bheja — login Rishabh ke bina nahi
hoga); Copilot ka aakhiri nishaan 15 Dec 18:13 UTC COPILOT-CONTINUE
doc, laptop par Rishabh chalata hai — is run mein koi naya Copilot
output nahi.
