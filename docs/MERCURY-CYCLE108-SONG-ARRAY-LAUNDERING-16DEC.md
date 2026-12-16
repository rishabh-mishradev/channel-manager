# Mercury Cycle108 — song nested-object array laundering (16 Dec 2026, 08:40 IST run)

## Bug (grep saboot)
`_cleanPost` mein chhe field sirf `typeof==="object"` jaanchte the —
`song_outputs`, `song_package`, `lyrics_record`, `vocal_report`,
`alignment`, `audio_report` — array bhi pass, named prop
`JSON.stringify` sync mein ud jate the, reader ko truthy array par
`undefined` prop milta tha. Sibling `approval_pending` par
`!Array.isArray` pehle se tha, ye chhe chhoote the. Python lekhak
(`generation_jobs.py`) hamesha plain dict likhta hai.

## Mercury audit
1,151 completion token, **APPROVE**: koi legit array form nahi,
fallback `null` sahi (absent/string wala hi raasta, `{}` schema
drift chhupata), reader null pehle se jhelta hai — naya crash
raasta nahi banta.

## Fix (app.js + deploy/app.js identical)
Chhe field par `!Array.isArray` guard, malformed → `null`.
Normal dict byte-identical.

## Test
`pipeline/tests/test_cycle108_song_array_laundering_16dec.py` —
ALL PASS (dono copy + identical; guard expression asal source se
nikaal kar node mein parkha). Cycle101–107 regression PASS,
node --check OK, app.js == deploy/app.js.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
ChatGPT lane cloud-browser sign-in par atki (Package 16/18 + RamTech
kit verify pending, duplicate nahi bheja — login Rishabh ke bina nahi
hoga); Copilot ka aakhiri nishaan 15 Dec 18:13 UTC COPILOT-CONTINUE
doc, laptop par Rishabh chalata hai — is run mein koi naya Copilot
output nahi.
