# Mercury Cycle121 — jwtSub laundering (16 Dec 2026, 09:45 IST run)

## Pichhle 5 min (09:40–09:45 IST)
Mercury+Muse Cycle120 (mgmtSyncBaseline/mgmtSyncBase laundering)
09:40 run se 09:43 IST (doc mtime) band hua; uske baad koi worker
active nahi tha. ChatGPT: kuch nahi — 4 baje ke baad package-band
aadesh + cloud-browser sign-in par Package 16/18 + RamTech kit
verify pending, duplicate nahi bheja, aakhiri activity 02:40 IST.
Copilot: koi naya output nahi (aakhiri 15 Dec 18:13 UTC), laptop
par Rishabh chalata hai, seedha route nahi. Isliye is run ne
Cycle121 chalaya.

## Bug (node saboot)
`jwtSub` JWT payload ka `sub` bina jaanch lautata tha, aur
`cloudRowId` use String() karke cloud row id banata tha:
- `{"sub":["evil-row"]}` → row `evil-row`; `["a","b"]` → `a,b`
- `{"sub":{"a":1}}` → row `[object Object]`; `123` → `123`
- `{"sub":"  "}` → khaali-space row (asal data wali row chhoot jati)
- Payload khud JSON string `"str"` ho toh `.sub` =
  String.prototype.sub function, row mein function ka source ghus
  jata tha.
Asal Supabase sub hamesha saaf UUID string hai.

## Mercury audit
1,500 completion token, **APPROVE-WITH-TWEAKS**: sub trim karke
lautao (UUID mein space hota nahi), null payload spasht band;
koi asal record nahi girta, dono call site (cloudRowId, saveAuth)
surakshit — authCfg user_id pehle se saaf string hi deta hai.

## Fix (app.js + deploy/app.js identical)
`jwtSub`: payload plain non-array object + sub string ho tabhi
trim karke, warna `""` — khaali matlab maujooda legacy-row safe
raasta. Writer/call-site chhua nahi.

## Test
`pipeline/tests/test_cycle121_jwtsub_laundering_16dec.py` — ALL
PASS 37/37 (dono copy + identical; asal UUID bacha, trim, array/
object/number/bool/khaali/space/gayab sub, string/number/null/
array payload, junk token sab band). Cycle101–120 regression ALL
PASS, node --check OK.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
