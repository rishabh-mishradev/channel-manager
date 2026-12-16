# Mercury Cycle109 — usage array laundering (16 Dec 2026, 08:45 IST run)

## Bug (grep saboot)
Health-check repair block mein sibling `paused` par `!Array.isArray`
tha, `usage` par chhoota tha — `db.usage=[]` health pass, repair nahi.
`countUse` array par named prop (`db.usage["Groq"]={calls,last}`)
likhta tha, `JSON.stringify` save/sync mein woh ud jate the — AI
usage ginati har save par gayab, 90%-quota warning reader ko reload
ke baad kuch nahi milta tha. Migrate ka `_cleanUsage` array pehle se
reject karta tha, health raasta chhoota tha.

## Mercury audit
1,851 completion token, **APPROVE-WITH-TWEAKS**: koi legit array
form nahi (saare lekhak plain dict), health guard sahi; tweak —
`countUse` bhi khud theek kare taaki order badle toh bhi bug class
band rahe. Reader `Object.entries(db.usage||{})` {} par surakshit.

## Fix (app.js + deploy/app.js identical)
1. Health: `||Array.isArray(db.usage)` — array usage {} se repair.
2. countUse: `if(!db.usage||typeof!=="object"||Array.isArray)db.usage={}`.
Normal dict usage byte-identical, ginati barkarar.

## Test
`pipeline/tests/test_cycle109_usage_array_laundering_16dec.py` —
ALL PASS 15/15 (dono copy + identical; asal countUse source se
nikaal kar node mein: normal 5→7, array/gayab/string → {} se 2).
Cycle101–108 regression ALL PASS, node --check OK.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
ChatGPT lane cloud-browser sign-in par atki (Package 16/18 + RamTech
kit verify pending, duplicate nahi bheja — login Rishabh ke bina nahi
hoga; is run mein koi browser window khuli nahi thi); Copilot ka
aakhiri nishaan 15 Dec 18:13 UTC COPILOT-CONTINUE doc, laptop par
Rishabh chalata hai — is run mein koi naya Copilot output nahi.
