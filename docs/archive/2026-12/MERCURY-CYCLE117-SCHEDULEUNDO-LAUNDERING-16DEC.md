# Mercury Cycle117 — schedule-undo laundering (16 Dec 2026, 09:25 IST run)

## Pichhle 5 min (09:20–09:25 IST)
Mercury+Muse Cycle116 (aiBackendCfg laundering) 09:20 run se ~09:23 IST
band hua; uske baad koi worker active nahi tha (active subagent khaali).
ChatGPT: kuch nahi — 4 baje ke baad package-band aadesh + cloud-browser
sign-in par Package 16/18 + RamTech kit verify pending, duplicate nahi
bheja, aakhiri activity 02:40 IST. Copilot: koi naya output nahi (aakhiri
15 Dec 18:13 UTC COPILOT-CONTINUE doc), laptop par Rishabh chalata hai,
seedha route nahi. Isliye is run ne Cycle117 chalaya.

## Bug (node saboot)
`loadScheduleUndo` stored `mgmtScheduleUndo` jaisa hai waisa lautata tha:
- `prevDate:{evil:1}, prevTime:["23:59"]` par undo object/array seedha
  `post.scheduleDate/scheduleTime` mein daal deta tha, `save()` ke saath
  db mein ghus jata tha.
- `changes:[null,{valid}]` par `doScheduleUndo` `a.id` par crash —
  record kabhi saaf nahi, undo hamesha atka.
- `changes:[1,"x",null]` bhi laut-ta tha, confirm prompt jhoothi ginati
  ("3 tareekh wapas") dikhata tha.
Writer (applyFillDays, ekmatra) hamesha
`{when,changes:[{id,date,prevDate,prevTime}]}` string shape likhta hai.

## Mercury audit
2,938 completion token, **APPROVE**: koi asal writer entry nahi giregi,
readers (doScheduleUndo, featureIntent ginati) surakshit, malformed entry
girana sahi hai (blank karne se asal purani tareekh andaze se mit-ti).

## Fix (app.js + deploy/app.js identical)
`loadScheduleUndo` hi badla: plain object + changes array; entry sirf
tab chalegi jab id non-empty string, date asal YYYY-MM-DD
(`_cleanScheduleDate` se mel), prevDate/prevTime khaali ya asal
date/time (`_cleanScheduleTime` se mel); ajnabi key bahar; kept khaali
ho toh null. Writer aur doScheduleUndo chhue nahi.

## Test
`pipeline/tests/test_cycle117_scheduleundo_laundering_16dec.py` — ALL
PASS 41/41 (dono copy + identical; asal function node mein: normal
record, object/array laundering, null+valid, junk-only, array id,
30 Feb, 24:00, ajnabi key, top-level array, kharab JSON, evil undo db
chhua nahi, normal undo tareekh wapas + record saaf).
Cycle101–116 regression ALL PASS, node --check OK. (Cycle100 test
pehle se toota hai — node extraction error, is change se sambandh
nahi; pichhle runs bhi regression 101 se gin-te the.)

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
