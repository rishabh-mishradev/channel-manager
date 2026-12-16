# Mercury Cycle115 — authCfg laundering (16 Dec 2026, 09:15 IST run)

## Pichhle 5 min (09:10–09:15 IST)
Mercury+Muse Cycle114 (health snapshot) 09:10 run se 09:13:46 IST band
hua; uske baad koi worker active nahi tha (active subagent khaali).
ChatGPT: kuch nahi — package-band aadesh + cloud-browser sign-in par
Package 16/18 + RamTech kit verify pending, duplicate nahi bheja,
aakhiri activity 02:40 IST. Copilot: koi naya output nahi, laptop par
Rishabh chalata hai, seedha route nahi.

## Bug (node saboot)
`authCfg` stored JSON jaisa hai waisa lautata tha:
`access_token=["nakli-token"]` truthy hokar `"Bearer "+token` =
"Bearer nakli-token" (credential String-laundering), `expiresAt=
"9999999999999"` string coercion se `>Date.now()+60000` hamesha sach —
refresh kabhi nahi, `user_id=["evil-row"]` String() se cloud row id,
`access_token={}` par "login hai" + Bearer [object Object]. Writer
(saveAuth, ekmatra) hamesha plain object + string token/email/user_id
+ number expiresAt likhta hai.

## Mercury audit
3,592 completion token, High, **APPROVE-WITH-TWEAKS**: expiresAt upar
ki hadd (2100 = 4102444800000) li, token trim nahi (writer trim nahi
karta). Uska "null par cloudRowId crash" daava galat tha — reader
`authCfg()||{}` / `authCfg()&&...` pehle se null sambhalte hain, isliye
logged-out = null semantics barkarar, normalized-empty nahi liya.

## Fix (app.js + deploy/app.js identical)
Plain object hi chalega; access_token/refresh_token/email/user_id sirf
non-empty (whitespace-only nahi) asal string, warna ""; expiresAt sirf
finite number 0<exp<4102444800000, warna 0 (refresh majboor); ajnabi
key bahar. Sirf refresh asal ho toh woh bachta hai (renew chalega).
Normal saveAuth shape jaisa tha waisa.

## Test
`pipeline/tests/test_cycle115_authcfg_laundering_16dec.py` — ALL PASS
29/29 (dono copy + identical; asal authCfg node mein: normal, array/
object/number/whitespace token, string/saal-2999/negative expiresAt,
sirf-refresh, ajnabi key, top-level array/string, kharab JSON, kuch
stored nahi). Cycle101–114 regression ALL PASS, node --check OK.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
